"""Music vs Neon Lake response: the song's own envelope against what the lake, island and shore visibly do.

The Neon Lake sibling of ``waveform_music_response`` (whose ``music`` step it reuses unchanged: the recording's own
PCM envelope beside the pipeline's real-music loudness). The ``response`` step replays recorded clips through the
production runtime and draws sampled frames through the screensaver's native route in the hidden host (no shown
window; ``neon_lake_capture``), measuring per
frame, on masks taken once from the preset's own geometry:

  lake_lines   the visible line mesh over the lake: mean positive luminance above a 9 px local mean (lines and
               glints, not the mirror's broad light), 0..255;
  lake_mean    the lake's mean luminance;
  island       the island's mean luminance (land enclosed by the lake);
  shore        mean luminance within a few pixels of the lake's edge (the shoreline and its glow);
  frame_mean   the whole frame's mean luminance;
and the logical drives the renderer reads that frame: midband, beat pulse, mean bar level, live wave count, the summed
live wave strength (faded as the shader fades it), the mean Terrain Reaction lane drive and the Growth and Indents
drives (fixed scale).

    python -m tools.visualizer_replay.neon_lake_music_response music --clips a.jsonl,b.jsonl --out music.npy
    python -m tools.visualizer_replay.neon_lake_music_response response --clips a.jsonl,b.jsonl --preset 1
        --size 722x1086 --fps 15 --out p1.npy [--set shockwave_grid_key=json ...]
    python -m tools.visualizer_replay.neon_lake_music_response report --music music.npy --response main=p1.npy
        [--response branch=p1b.npy] --out <dir>
    python -m tools.visualizer_replay.neon_lake_music_response heights --clips a.jsonl,b.jsonl --preset 1
        [--start 0 --duration 30] --out <dir>

``heights`` is the land's own motion near the camera (judder): every logical frame of the take, the production
vertex surface (``basinSurface``) evaluated over a patch of ground in front of the eye, bound as the renderer binds
it; per clip the reaction's peak and trough heights and the frame-to-frame height steps (``land_height_summary``).
It is a lab probe on the basin's GLSL text (``rendering/gl_programs``) in an offscreen GL context, not the native draw.

The response pixels are real GPU output of the native core. By default the clips are replayed per song from a
fresh activation (as the capture tool does); ``--continuous`` chains them into one replay instead (one activation,
the songs back to back with ``CHAIN_GAP`` seconds between them, as a playlist plays), so whatever the drives carry
from one song into the next shows (``chain_clips``).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402
from tools import evidence_media  # noqa: E402

RESPONSE_COLUMNS = ("t", "song", "song_time", "lake_lines", "lake_mean", "island", "shore", "frame_mean",
                    "midband", "beat_pulse", "bars_mean", "waves", "wave_strength", "terrain_drive",
                    "growth_drive", "indent_drive", "hit_drive")
_LUMA = (0.2126, 0.7152, 0.0722)


def _luma(rgb):
    import numpy as np
    return rgb[..., :3].astype(np.float32) @ np.asarray(_LUMA, np.float32)


def _box_mean(values, radius):
    """Mean over a (2r+1)^2 box, edges clamped (summed-area table)."""
    import numpy as np
    padded = np.pad(values, radius + 1, mode="edge").astype(np.float64)
    table = padded.cumsum(0).cumsum(1)
    k = 2 * radius + 1
    total = table[k:, k:] - table[:-k, k:] - table[k:, :-k] + table[:-k, :-k]
    return (total / (k * k))[: values.shape[0], : values.shape[1]].astype(np.float32)


def region_masks(water):
    """Lake, island (land enclosed by the lake, per row and column) and shore band masks from a water mask."""
    import numpy as np
    # Close the land marks drawn over the mask's water (a few pixels each) and drop specks.
    water = _box_mean(water.astype(np.float32), 3) > 0.5
    rows, cols = water.shape
    enclosed_r = np.zeros_like(water)
    enclosed_c = np.zeros_like(water)
    for y in range(rows):
        xs = np.flatnonzero(water[y])
        if xs.size:
            enclosed_r[y, xs[0]:xs[-1] + 1] = True
    for x in range(cols):
        ys = np.flatnonzero(water[:, x])
        if ys.size:
            enclosed_c[ys[0]:ys[-1] + 1, x] = True
    # An island on the far shore is enclosed by the lake only across it (row-wise); the column test drops specks
    # inside open water.
    enclosed = enclosed_r & ~water & ~(enclosed_c & (_box_mean(water.astype(np.float32), 5) > 0.6))
    # The island is the largest compact enclosed blob; thin slivers along the far bank (land showing between
    # the mask's water and the far shore's fringe) are elongated and left out.
    island = np.zeros_like(water)
    best = 0
    seen = np.zeros_like(water)
    for y0, x0 in zip(*np.nonzero(enclosed)):
        if seen[y0, x0]:
            continue
        stack, members = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            members.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                v, u = y + dy, x + dx
                if 0 <= v < rows and 0 <= u < cols and enclosed[v, u] and not seen[v, u]:
                    seen[v, u] = True
                    stack.append((v, u))
        ys, xs = np.asarray(members).T
        h, w = np.ptp(ys) + 1, np.ptp(xs) + 1
        if len(members) > best and max(h, w) / min(h, w) < 4.0 and len(members) > 0.4 * h * w:
            best = len(members)
            # The island and its glow: the blob's box grown by 6 px, open water left out.
            island = np.zeros_like(water)
            island[max(0, ys.min() - 6):ys.max() + 7, max(0, xs.min() - 6):xs.max() + 7] = True
            island &= ~water
    # The shore: pixels within 3 px of both water and something else (the edge band, either side of it).
    share = _box_mean(water.astype(np.float32), 3)
    shore = (share > 0.02) & (share < 0.98)
    return water, island, shore


def water_mask(rgba):
    """Water pixels of a mask render (water drawn pure green, everything else in its own colours)."""
    rgb = rgba[..., :3].astype("int16")
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (g > 40) & (g > r + 25) & (g > b + 25)


_MASK_OVERRIDES = {
    "shockwave_grid_water_color": [0, 255, 0, 255], "shockwave_grid_water_shine": 0.0,
    "shockwave_grid_water_detail": 0.0, "shockwave_grid_water_glint": 0.0, "shockwave_grid_shore_glow": 0.0,
    "shockwave_grid_water_reflection": 0.0, "shockwave_grid_floor": 1.0, "shockwave_grid_glow": 0.0,
    "shockwave_grid_water_reaction": 0.0,
}


CHAIN_GAP = 1.0   # seconds between chained songs (a track change)


def chain_clips(clips):
    """Recorded clips back to back as one clip: each song's frames shifted to start ``CHAIN_GAP`` after the last
    one's end, its capture serials continued past the last one's (a fresh capture history, never a stale one).
    Returns the clip and, per song, (time it starts in the chain, its first and past-last frame index)."""
    from dataclasses import replace
    from widgets.spotify_visualizer.feature_frame import FeatureClip

    frames, songs, offset_us, serial_base = [], [], None, 0
    for clip in clips:
        first = clip.frames[0].timestamp_us
        if offset_us is None:
            offset_us = first
        shift = offset_us - first
        begin, top = len(frames), serial_base
        for frame in clip.frames:
            history = frame.capture_history
            if history is not None:
                history = replace(history, capture_serial=history.capture_serial + serial_base)
                top = max(top, history.capture_serial)
            frames.append(replace(frame, timestamp_us=frame.timestamp_us + shift, capture_history=history))
        songs.append(((offset_us - frames[0].timestamp_us) / 1e6, begin, len(frames)))
        offset_us = frames[-1].timestamp_us + int(CHAIN_GAP * 1e6)
        serial_base = top + 1
    return FeatureClip("_then_".join(clip.name for clip in clips), tuple(frames)), songs


def response(clips, preset, size, fps, out: Path, overrides, start=0.0, duration=None, continuous=False) -> None:
    import numpy as np
    from bisect import bisect_left
    from dataclasses import replace
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_DECAY, SHOCKWAVE_LIFETIME
    from tools.neon_lake_capture import _draw, open_capture
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_frame import load_jsonl

    width, height = size
    activation = resolve_visualizer_activation_payload(
        {"mode": "shockwave_grid", "preset_shockwave_grid": preset - 1}, mode="shockwave_grid")
    settings = {**activation.resolved_config, **overrides}
    native = open_capture((width, height), 1.0)        # one native route kept across the run's frames
    rows = []
    try:
        still = _build_spectrum_preview_snapshot(width=width, height=height, mode="shockwave_grid",
                                                 settings={**settings, **_MASK_OVERRIDES})
        rgba = _draw(native, still, width, height, (width, height))
        lake, island, shore = region_masks(water_mask(rgba))
        print(f"masks: lake {lake.sum()} px, island {island.sum()} px, shore {shore.sum()} px", flush=True)
        np.savez_compressed(out.with_suffix(".masks.npz"), lake=lake, island=island, shore=shore)
        presentation = _build_spectrum_preview_snapshot(width=width, height=height, mode="shockwave_grid",
                                                        settings=settings).presentation
        loaded = [load_jsonl(Path(path)) for path in clips]

        def sampled(clip, base=0):
            """(song times of the clip's frames, the frame indices sampled at ``fps``, offset by ``base``)."""
            times = [(f.timestamp_us - clip.frames[0].timestamp_us) / 1e6 for f in clip.frames]
            stop = times[-1] if duration is None else min(times[-1], start + duration)
            wanted = sorted({min(len(times) - 1, bisect_left(times, start + i / fps))
                             for i in range(max(1, math.ceil((stop - start) * fps)))})
            return times, [base + index for index in wanted]

        if continuous:
            chained, songs = chain_clips(loaded)
            plan = [(song, *sampled(clip, songs[song][1]), songs[song][1], songs[song][0])
                    for song, clip in enumerate(loaded)]
            result = replay_clip(chained, "shockwave_grid", settings=settings,
                                 snapshots_at=[index for entry in plan for index in entry[2]])
            results = [result] * len(loaded)
        else:
            plan, results = [], []
            for song, clip in enumerate(loaded):
                times, wanted = sampled(clip)
                plan.append((song, times, wanted, 0, None))
                results.append(replay_clip(clip, "shockwave_grid", settings=settings, snapshots_at=wanted))
        t_total = 0.0
        for (song, times, wanted, base, chain_start), result in zip(plan, results):
            if chain_start is not None:
                t_total = chain_start
            for ordinal, global_index in enumerate(wanted):
                index = global_index - base
                snapshot = replace(result["snapshots"][global_index], presentation=presentation)
                rgba = _draw(native, snapshot, width, height, (width, height))
                lum = _luma(rgba)
                lines = np.maximum(0.0, lum - _box_mean(lum, 4))
                logical = snapshot.logical
                state = logical.mode_state
                bars = list(logical.common.bars)
                count = len(bars)
                low, high = count // 4, max(count // 4 + 1, count * 3 // 5)
                midband = max(0.0, min(1.0, sum(bars[low:high]) / max(1, len(bars[low:high]))))
                live = [e for e in state.events if 0.0 <= float(e[0]) < SHOCKWAVE_LIFETIME]
                pulse = max((min(1.0, s) * math.exp(-a * 2.8) for a, _x, _z, s in live), default=0.0)
                strength = sum(s * math.exp(-a / SHOCKWAVE_DECAY) for a, _x, _z, s in live)
                rows.append((t_total + times[index], song, times[index],
                             float(lines[lake].mean()) if lake.any() else 0.0,
                             float(lum[lake].mean()) if lake.any() else 0.0,
                             float(lum[island].mean()) if island.any() else 0.0,
                             float(lum[shore].mean()) if shore.any() else 0.0,
                             float(lum.mean()), midband, pulse, sum(bars) / max(1, count), len(live), strength,
                             sum(state.terrain_bands) / len(state.terrain_bands), *state.terrain_forms))
                if ordinal % max(1, int(fps * 10)) == 0:
                    print(f"song {song} frame {ordinal + 1}/{len(wanted)} t={times[index]:.1f}s", flush=True)
            if chain_start is None:
                t_total += times[-1] + 1.0
    finally:
        native.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, np.asarray(rows, np.float64))
    print("response rows", len(rows), "->", out)


_HEIGHT_PROBE_MAIN = """
uniform vec4 uProbeUvRect;
uniform int uProbeSize;
out vec4 FragColor;
void main() {
    vec2 uv = mix(uProbeUvRect.xy, uProbeUvRect.zw, (gl_FragCoord.xy - vec2(0.5)) / float(uProbeSize - 1));
    float crest, energy;
    vec3 surface = basinSurface(uv, crest, energy);
    FragColor = vec4(surface.y, sceneHeightfieldWater(basinBase(uv)) ? 1.0 : 0.0, 0.0, 1.0);
}
"""
#: The shader-storage binding of the basin text's ``SHOCKWAVE_EVENTS`` (the one the Python renderer bound).
_EVENT_BINDING = 3
_FULLSCREEN = """#version 460 core
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""


def _basin_loose_names() -> tuple[str, ...]:
    """The basin block's members and samplers: the loose uniforms of the probe's text (``NEON_VERTEX_SOURCE``)."""
    from rendering.gl_programs.neon_lake_basin_program import NEON_BLOCK, NEON_SAMPLERS

    return tuple(name for name, _kind in NEON_BLOCK.fields) + tuple(NEON_SAMPLERS)


def _upload_probe_uniforms(gl, locations: dict, values: dict) -> None:
    """The renderer's basin values (packed into its block in the product) set as the probe's loose uniforms, by the
    block layout's names and types; sampler names take their units."""
    import numpy as np
    from rendering.gl_programs.neon_lake_basin_program import NEON_BLOCK, NEON_SAMPLERS

    for name, kind in NEON_BLOCK.fields + tuple((name, "sampler") for name in NEON_SAMPLERS):
        value, location = values.get(name), locations.get(name, -1)
        if value is None or location < 0:
            continue
        if kind in ("int", "sampler"):
            gl.glUniform1i(location, int(value))
        elif kind == "float":
            gl.glUniform1f(location, value)
        elif kind in ("vec2", "vec3", "vec4"):
            getattr(gl, f"glUniform{kind[-1]}f")(location, *value)
        elif kind == "mat4":
            gl.glUniformMatrix4fv(location, 1, gl.GL_FALSE, value)
        elif kind.startswith("float["):
            floats = np.frombuffer(value, np.float32)[0::4].copy()
            gl.glUniform1fv(location, len(floats), floats)
        elif kind.startswith("vec4["):
            floats = np.frombuffer(value, np.float32).copy()
            gl.glUniform4fv(location, len(floats) // 4, floats)
        else:
            raise TypeError(f"Neon Lake probe: no loose upload for {name} ({kind})")


class _LandHeights:
    """The production vertex surface (``basinSurface``, verbatim) evaluated over a patch of ground in front of the
    eye, bound as the renderer binds the basin (its own wave, reaction and loose-uniform code): world heights."""

    def __init__(self, parameters, size: int, reach=(0.25, 2.0), across=0.8):
        from OpenGL import GL as gl
        from rendering.gl_programs.neon_lake_basin_program import NEON_VERTEX_SOURCE, basin_view
        from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_DEPTH, SHOCKWAVE_HALF_WIDTH
        from tools.gl_reference.gl_resources import compile_program
        from tools.gl_reference.heightfield import HeightfieldTexture
        from tools.labs.neon_growth_probe import GrowthSettler, ShoreTracer
        from tools.labs.render_target import OffscreenRenderTarget

        self.gl, self.size, self.parameters = gl, int(size), parameters
        self.capture = OffscreenRenderTarget(self.size, self.size)
        terrain = parameters["shockwave_grid_terrain"]
        self.terrain = terrain
        self.texture = HeightfieldTexture("land height probe", components=2)
        self.texture.ensure(terrain["size"], terrain["data"])
        self.overlay = None
        if terrain.get("delta") is not None:
            self.overlay = HeightfieldTexture("land height probe overlay", components=1)
            self.overlay.ensure(terrain["size"], terrain["delta"])
        self.settler = GrowthSettler(grown=self.overlay is not None)
        self.tracer = ShoreTracer(grown=self.overlay is not None)
        self.events = int(gl.glGenBuffers(1))
        declarations = NEON_VERTEX_SOURCE.partition("out vec3 vWorld;")[0].replace(
            "layout(location=0) in vec2 aUv;", "")
        self.program = compile_program(_FULLSCREEN, declarations + _HEIGHT_PROBE_MAIN, label="land height probe")
        self.vao = int(gl.glGenVertexArrays(1))
        self.target = int(gl.glGenTextures(1))
        self.fbo = int(gl.glGenFramebuffers(1))
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.target)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA32F, self.size, self.size, 0, gl.GL_RGBA, gl.GL_FLOAT, None)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, self.target, 0)
        if gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError("land height probe framebuffer incomplete")
        self.view = basin_view(parameters, (0.0, 0.0, 722.0, 1086.0))
        eye, back = self.view.eye, self.view.back
        forward = (-back[0], -back[2])
        norm = math.hypot(*forward) or 1.0
        forward = (forward[0] / norm, forward[1] / norm)
        # The ground ahead of the eye: a square patch (world units) along the view's own heading, as basin uv.
        centre = (eye[0] + forward[0] * 0.5 * sum(reach), eye[2] + forward[1] * 0.5 * sum(reach))
        half = max(0.5 * (reach[1] - reach[0]), across)
        self.half_width = SHOCKWAVE_HALF_WIDTH

        def uv(x, z):
            return x / (2.0 * SHOCKWAVE_HALF_WIDTH) + 0.5, -z / SHOCKWAVE_DEPTH
        (u0, v0), (u1, v1) = uv(centre[0] - half, centre[1] + half), uv(centre[0] + half, centre[1] - half)
        self.uv_rect = (u0, v0, u1, v1)
        self.locations = None

    def _values(self, mode_state, reaction=True):
        from rendering.gl_programs.neon_lake_basin_program import NEON_DEFAULTS
        from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_EVENTS, shockwave_event_records
        from core.steady_clock import steady
        from rendering.quick.visualizer.implementations import shockwave_grid as renderer
        from rendering.quick.visualizer.implementation_values import parameter

        parameters = self.parameters
        values = dict(NEON_DEFAULTS)
        terrain = self.terrain
        values["uTerrainGrid"] = tuple(float(v) for v in terrain.get("grid", (0.0, 0.0, 1.0)))
        values["uTerrainOrigin"] = tuple(float(v) for v in terrain.get("origin_rect", (0.0, 0.0, 1.0, 1.0)))
        values["uEye"] = tuple(self.view.eye)
        values["uHalfWidth"] = self.half_width
        events = shockwave_event_records(tuple(mode_state.events), self.half_width) if reaction else []
        values["uEventCount"] = len(events)
        renderer.bind_wave(values, parameters, mode_state, self.half_width)
        renderer.bind_reaction(values, parameters, mode_state, terrain)
        if not reaction:
            values["uReaction"] = (0.0, *values["uReaction"][1:])
        values["uHorizon"] = 0.0     # the far ridge's bars are lighting only, never the land's height
        values["uTerrain"] = 0
        values["uTerrainDelta"] = 1 if self.overlay is not None else 0
        values["uGrowthSites"] = 2
        values["uShoreMap"] = 3
        values["uTerrainSize"] = int(terrain["size"])
        values["uLand"] = (float(parameter(parameters, "shockwave_grid_terrain_height")),
                           float(parameter(parameters, "shockwave_grid_terrain_detail")))
        values["uTime"] = steady(mode_state.animation_time)
        values["uWaterDetail"] = float(parameter(parameters, "shockwave_grid_water_detail"))
        records = SHOCKWAVE_EVENTS.pack(events or [{"age": 0.0, "x": 0.0, "z": 0.0, "strength": 0.0}])
        return values, records

    def heights(self, mode_state, reaction=True):
        """(heights, water mask) over the patch, ``size`` x ``size``."""
        import numpy as np
        from contextlib import ExitStack
        from rendering.quick.visualizer.implementations import shockwave_grid as renderer
        gl = self.gl
        values, records = self._values(mode_state, reaction)
        gl.glBindTextureUnit(2, self.settler.settle(self.texture, values, self.overlay))
        gl.glBindTextureUnit(3, self.tracer.trace(self.texture, values, self.overlay))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.fbo)
        gl.glViewport(0, 0, self.size, self.size)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_BLEND)
        gl.glUseProgram(self.program)
        if self.locations is None:
            names = _basin_loose_names() + ("uProbeUvRect", "uProbeSize")
            self.locations = {name: int(gl.glGetUniformLocation(self.program, name)) for name in names}
        _upload_probe_uniforms(gl, self.locations, values)
        gl.glUniform4f(self.locations["uProbeUvRect"], *self.uv_rect)
        gl.glUniform1i(self.locations["uProbeSize"], self.size)
        gl.glBindVertexArray(self.vao)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.events)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, len(records), records, gl.GL_STREAM_DRAW)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, _EVENT_BINDING, self.events)
        with ExitStack() as stack:
            stack.enter_context(self.texture.bound(0))
            if self.overlay is not None:
                stack.enter_context(self.overlay.bound(1))
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        raw = gl.glReadPixels(0, 0, self.size, self.size, gl.GL_RGBA, gl.GL_FLOAT)
        data = np.frombuffer(bytes(raw), dtype=np.float32).reshape(self.size, self.size, 4)
        return data[..., 0].copy(), data[..., 1] > 0.5

    def close(self):
        from tools.gl_reference.gl_resources import delete_program
        gl = self.gl
        self.settler.close()
        self.tracer.close()
        gl.glDeleteBuffers(1, [self.events])
        self.texture.release()
        if self.overlay is not None:
            self.overlay.release()
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glDeleteFramebuffers(1, [self.fbo])
        gl.glDeleteTextures([self.target])
        gl.glDeleteVertexArrays(1, [self.vao])
        delete_program(self.program)
        self.capture.close()


def land_height_summary(heights, rest, times) -> dict:
    """Near-camera land under the music: per point its reaction offset's peak and trough (mean over the points and
    the extremes) and the frame-to-frame height steps (world units; every logical frame of the replay)."""
    import numpy as np
    offset = heights - rest[None, :]
    steps = np.abs(np.diff(heights, axis=0))
    dt = np.diff(np.asarray(times))[:, None]
    speed = steps / np.maximum(dt, 1e-3)
    return {
        "frames": int(len(heights)), "points": int(heights.shape[1]),
        "peak_mean": float(offset.max(0).mean()), "peak_max": float(offset.max()),
        "trough_mean": float(offset.min(0).mean()), "trough_min": float(offset.min()),
        "range_mean": float((offset.max(0) - offset.min(0)).mean()),
        "step_p50": float(np.median(steps)), "step_p99": float(np.percentile(steps, 99)),
        "step_p999": float(np.percentile(steps, 99.9)), "step_max": float(steps.max()),
        # A jump: a step far above that point's own usual motion (8x its p99 step).
        "jumps": int((steps > 8.0 * np.percentile(steps, 99, axis=0)[None, :]).sum()),
        "speed_p999": float(np.percentile(speed, 99.9)), "speed_max": float(speed.max()),
    }


def heights(clips, preset, out: Path, overrides, start=0.0, duration=30.0, size=24) -> None:
    """Every logical frame of ``duration`` seconds from ``start`` of each clip (replayed from its own start), the land
    heights in front of the eye through the production surface; writes into the folder ``out`` each clip's heights
    (``heights_<clip>.npy``, frames x land points) and ``land_heights.json`` (``land_height_summary`` per clip)."""
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    disable_per_call_gl_error_checking()
    import numpy as np
    from dataclasses import replace
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_frame import FeatureClip, load_jsonl

    activation = resolve_visualizer_activation_payload(
        {"mode": "shockwave_grid", "preset_shockwave_grid": preset - 1}, mode="shockwave_grid")
    settings = {**activation.resolved_config, **overrides}
    summaries, probe = {}, None
    out.mkdir(parents=True, exist_ok=True)
    try:
        for path in clips:
            clip = load_jsonl(Path(path))
            first = clip.frames[0].timestamp_us
            clip = FeatureClip(clip.name, tuple(f for f in clip.frames
                                                if (f.timestamp_us - first) / 1e6 <= start + duration))
            result = replay_clip(clip, "shockwave_grid", settings=settings)
            series = result["logical_series"]
            times = [(f.timestamp_us - first) / 1e6 for f in clip.frames]
            if probe is None:
                probe = _LandHeights(series[-1].mode_state.parameters, size)
            rest_state = replace(series[-1].mode_state, events=(), terrain_bands=(0.0,) * 5,
                                 terrain_forms=(0.0, 0.0, 0.0))
            rest, water = probe.heights(rest_state, reaction=False)
            land = ~water.reshape(-1)
            kept = [i for i, t in enumerate(times) if t >= start]
            table = np.asarray([probe.heights(series[i].mode_state)[0].reshape(-1)[land] for i in kept])
            name = Path(path).stem
            np.save(out / f"heights_{name}.npy", table)
            summaries[name] = land_height_summary(table, rest.reshape(-1)[land], [times[i] for i in kept])
            print(name, json.dumps({k: round(v, 5) if isinstance(v, float) else v
                                    for k, v in summaries[name].items()}), flush=True)
    finally:
        if probe is not None:
            probe.close()
    (out / "land_heights.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")


def _smooth(values, width):
    import numpy as np
    if width <= 1 or len(values) < width:
        return values
    return np.convolve(values, np.ones(width) / width, mode="same")


def report(music_path: Path, responses: dict[str, Path], out: Path) -> None:
    """Per song: music (white) on top, every response file overlaid below; per-song metrics in a text file."""
    import numpy as np
    from PIL import Image, ImageDraw
    out.mkdir(parents=True, exist_ok=True)
    m = np.load(music_path)
    loaded = {name: np.load(path) for name, path in responses.items()}
    colours = [(110, 160, 255), (255, 150, 60), (120, 220, 140), (230, 110, 200)]
    col = {name: i for i, name in enumerate(RESPONSE_COLUMNS)}
    lines = []
    for song in sorted(set(m[:, 0].astype(int))):
        ms = m[m[:, 0] == song]
        series = {name: data[data[:, 1] == song] for name, data in loaded.items()}
        series = {name: rs for name, rs in series.items() if len(rs)}
        if not series:
            continue
        width, left, row_h = 1900, 130, 110
        white = (235, 235, 235)
        panels = [("loudness 3-17", [(ms[:, 1], ms[:, 5], white)]), ("rms dBFS", [(ms[:, 1], ms[:, 2], white)]),
                  ("flux", [(ms[:, 1], _smooth(ms[:, 4], 9), white)])]
        for label in ("lake_lines", "island", "shore", "lake_mean", "frame_mean", "midband", "beat_pulse",
                      "wave_strength", "terrain_drive", "growth_drive", "indent_drive", "hit_drive"):
            panels.append((label, [(rs[:, col["song_time"]], rs[:, col[label]], colours[k])
                                   for k, rs in enumerate(series.values())]))
        image = Image.new("RGB", (width, 30 + row_h * len(panels)), (14, 14, 20))
        draw = ImageDraw.Draw(image)
        draw.text((10, 8), f"song {song}: music (white) on top; response: " +
                  ", ".join(f"{n} {c}" for n, c in zip(series, colours)), fill="white")
        t_max = float(ms[-1, 1]) or 1.0
        for row, (label, traces) in enumerate(panels):
            low = float(min(np.min(v) for _t, v, _c in traces))
            high = float(max(np.max(v) for _t, v, _c in traces))
            high = high if high > low else low + 1.0
            top = 30 + row * row_h
            draw.text((10, top + 4), label, fill="white")
            draw.text((10, top + 20), f"{high:.2f}", fill=(140, 140, 140))
            draw.text((10, top + row_h - 18), f"{low:.2f}", fill=(140, 140, 140))
            for second in range(0, int(t_max) + 1, 5):
                x = left + (width - left - 10) * second / t_max
                draw.line((x, top, x, top + row_h - 4), fill=(32, 32, 42))
            for times, values, colour in traces:
                points = [(left + (width - left - 10) * float(tt) / t_max,
                           top + 4 + (row_h - 12) * (1 - (float(v) - low) / (high - low)))
                          for tt, v in zip(times, values)]
                if len(points) > 1:
                    draw.line(points, fill=colour, width=1)
        image.save(out / f"song{song}_music_vs_neon.png")
        # Metrics on 1 s means, response sampled at its own frames against the loudness at the same time.
        for name, rs in series.items():
            t = rs[:, col["song_time"]]
            loud = np.interp(t, ms[:, 1], ms[:, 5])
            seconds = np.floor(t).astype(int)
            keys = np.unique(seconds)
            loud_1s = np.array([loud[seconds == k].mean() for k in keys])
            parts = [f"song {song} {name:8s}"]
            for label in ("lake_lines", "island", "shore", "lake_mean"):
                v = rs[:, col[label]]
                v_1s = np.array([v[seconds == k].mean() for k in keys])
                corr = (float(np.corrcoef(loud_1s, v_1s)[0, 1])
                        if len(keys) > 3 and np.ptp(loud_1s) and np.ptp(v_1s) else float("nan"))
                p5, p50, p95 = np.percentile(v, [5, 50, 95])
                parts.append(f"{label} p5/50/95 {p5:6.2f}/{p50:6.2f}/{p95:6.2f} corr(loud) {corr:+.2f}")
            loud_q = np.percentile(loud, [25, 75])
            quiet_sel, loud_sel = loud <= loud_q[0], loud >= loud_q[1]
            v = rs[:, col["lake_lines"]]
            parts.append(f"lake_lines loud/quiet quartile {v[loud_sel].mean():.2f}/{v[quiet_sel].mean():.2f}")
            parts.append(f"music loudness p5/50/95 {' / '.join(f'{x:.1f}' for x in np.percentile(loud, [5, 50, 95]))}")
            lines.append("  ".join(parts))
    (out / "neon_music_vs_response.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("music")
    p.add_argument("--clips", required=True)
    p.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    p = sub.add_parser("response")
    p.add_argument("--clips", required=True)
    p.add_argument("--preset", type=int, default=1)
    p.add_argument("--size", default="722x1086")
    p.add_argument("--fps", type=float, default=15.0)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float)
    p.add_argument("--set", action="append", default=[], metavar="KEY=JSON")
    p.add_argument("--continuous", action="store_true",
                   help="one replay with the songs back to back (continuous play), not a fresh activation per song")
    p.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    p = sub.add_parser("heights", help="near-camera land heights on every logical frame (judder, peaks, troughs)")
    p.add_argument("--clips", required=True)
    p.add_argument("--preset", type=int, default=1)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=30.0)
    p.add_argument("--size", type=int, default=24, help="probe points a side over the ground ahead of the eye")
    p.add_argument("--set", action="append", default=[], metavar="KEY=JSON")
    p.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    p = sub.add_parser("report")
    p.add_argument("--music", type=Path, required=True)
    p.add_argument("--response", action="append", required=True, help="name=path.npy")
    p.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args()
    evidence_media.redirect_output(args, "out", "neon_lake_music_response")
    if args.command == "music":
        from tools.visualizer_replay.waveform_music_response import music
        music([Path(c) for c in args.clips.split(",")], args.out)
    elif args.command in ("response", "heights"):
        overrides = {}
        for item in args.set:
            key, _, value = item.partition("=")
            overrides[key] = json.loads(value)
        if args.command == "heights":
            heights(args.clips.split(","), args.preset, args.out, overrides, args.start, args.duration, args.size)
            return
        response(args.clips.split(","), args.preset, tuple(int(v) for v in args.size.split("x")), args.fps,
                 args.out, overrides, args.start, args.duration, args.continuous)
    else:
        report(args.music, dict(item.split("=", 1) for item in args.response), args.out)


if __name__ == "__main__":
    main()
    evidence_media.finish(0)
