"""Extruded Bubble's per-layer speed on recorded music: the stream, the particles and the microbubbles (1B.10a).

Recorded takes (``logs/visualizer_recordings/*.jsonl``) are replayed back to back through one
``ExtrudedBubbleFrameRuntime`` (never reset between songs: the clock runs on across them) with the canonical
defaults, admitted by the production presentation path (``ui.studio.extruded_bubble_adapter.render_parameters``),
plus ``--set`` overrides. No renderer, no window.

``measure``: one run per configuration (``defaults``, then each Reactivity end: ``particle=[0,1]`` moves only the
quiet handle, ``particle=[1,2]`` only the loud one, and the same for the microbubbles). Per tick: the music envelope
(rms dBFS and 30-150 Hz bass dB from the capture history, ``waveform_music_response.pcm_envelope``), the passage, and
each layer's velocity in world units per second: the stream (``travel``), the particles (``particle_travel``: specks,
bands, marine snow) and the microbubbles (``microbubble_travel``: bead chains, plumes, wake fizz), each before its
calibration carry. Quiet and loud are the ticks whose rms sits in the lowest and highest fifth of all playing ticks.
Writes ``<config>.csv``, ``summary.json`` and ``<config>_layers_vs_music.png`` (0.5 s means, the envelope on top).

``digest``: the engine output a frame hands the native route, hashed per song: every program member, count and instance
stream of ``rendering.native.extruded_bubble_values.state_values``, the drift steps by named field (a checkout whose
steps carry one shared travel is read as both layers'), the knot decisions and the live drift families. Run it once
per checkout (``--root`` an extracted checkout, e.g. ``git archive``: its product packages, with this checkout's replay
harness) and compare the JSON files: equal digests are byte-identical engine output. ``--out`` lies in the evidence
layout (``tools/artifact_paths.py``); a run writes into owner scratch and publishes there when it succeeds.

    python -m tools.visualizer_replay.extruded_bubble_layer_speed measure --out DIR [--songs a b] [--seconds 120]
    python tools/visualizer_replay/extruded_bubble_layer_speed.py digest --out FILE.json [--root CHECKOUT]
        [--set extruded_bubble_drift_chains=[1,1] ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

RECORDINGS = Path("F:/Programming/Apps/ShittyRandomPhotoScreenSaver/logs/visualizer_recordings")
SONGS = ("nightsolong_acousticsoft1", "ragdoll_quiet_intro_loud_end1", "human_heavy1", "dontyouseemetrying_mixed",
         "1985_loud1", "anything_mixed2", "cindarellaman_heavy2", "growingpains_triplehitbeat",
         "samesea_sustainedchallenge")
CONFIGS = {
    "defaults": {},
    "particle_quiet0": {"extruded_bubble_particle_reactivity": [0.0, 1.0]},
    "particle_loud2": {"extruded_bubble_particle_reactivity": [1.0, 2.0]},
    "microbubble_quiet0": {"extruded_bubble_microbubble_reactivity": [0.0, 1.0]},
    "microbubble_loud2": {"extruded_bubble_microbubble_reactivity": [1.0, 2.0]},
}
LAYERS = ("stream", "particles", "microbubbles")
COLUMNS = ("t", "song", "playing", "rms_db", "bass_db", "passage", *LAYERS)
GAP = 0.5     # seconds of clock between two songs (the runtime never sees the clock go back)


#: The product's packages: ``--root`` imports them from the checkout it names (the replay harness stays this one's).
_PRODUCT_PACKAGES = frozenset({"core", "engine", "rendering", "ui", "widgets"})


def _setup(root: Path | None) -> None:
    here = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root.resolve() if root is not None else here))
    if root is not None:
        # The output check reads the visualizer registry from this checkout; the product comes from ``root``.
        for name in [name for name in sys.modules if name.split(".")[0] in _PRODUCT_PACKAGES]:
            del sys.modules[name]


def default_values(overrides: dict) -> dict:
    """Every Extruded Bubble presentation control at its canonical default, then ``overrides``."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_settings import require_mode_settings
    spec = require_mode_settings("extruded_bubble")
    values = {c.key: require_canonical_default(f"widgets.spotify_visualizer.{c.key}")
              for c in spec.presentation_controls()}
    values["scene3d_detail"] = "High"
    values.update(overrides)
    return values


def replay(songs, seconds: float, overrides: dict, on_tick) -> None:
    """Every song's first ``seconds`` back to back through one runtime; ``on_tick(song, now, frame_info, snapshot,
    parameters)`` each tick."""
    from tools.visualizer_replay.engine import ReplayBeatEngine
    from ui.studio.extruded_bubble_adapter import render_parameters
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import ExtrudedBubbleFrameRuntime, controls_from_parameters
    from widgets.spotify_visualizer.feature_frame import FeatureClip

    parameters = render_parameters(default_values(overrides))
    controls = controls_from_parameters(parameters)
    runtime = ExtrudedBubbleFrameRuntime(0x5EB0)
    offset = 0.0
    for song in songs:
        clip = FeatureClip.from_jsonl_bytes(song, (RECORDINGS / f"{song}.jsonl").read_bytes())
        engine = ReplayBeatEngine(32)
        t0 = clip.frames[0].timestamp_us / 1e6
        last = 0.0
        for frame in clip.frames:
            local = frame.timestamp_us / 1e6 - t0
            if local > seconds:
                break
            engine.accept_feature_frame(frame)
            bands = engine.get_extruded_bubble_body_bands()
            snap = runtime.advance(onsets=engine.get_onset_events(runtime.onset_serial), now_ts=offset + local,
                                   playing=bool(frame.playing), identity=(1, 1, 1), source_identity=(1, 1),
                                   body_bands=(bands.bass, bands.mid, bands.high) if bands else (0.0, 0.0, 0.0),
                                   controls=controls)
            on_tick(song, offset + local, frame, snap, parameters)
            last = local
        offset += last + GAP


# ------------------------------------------------------------------------------------------------- measure
def measure(songs, seconds: float, overrides: dict):
    import numpy as np
    from tools.visualizer_replay.waveform_music_response import pcm_envelope
    rows, state = [], {"prev": None, "spectrum": None}

    def on_tick(song, now, frame, snap, _parameters):
        rms_db = bass_db = float("nan")
        if frame.capture_history is not None:
            rms_db, bass_db, _flux, state["spectrum"] = pcm_envelope(frame.capture_history, state["spectrum"])
        travels = (float(snap.travel), float(snap.particle_travel), float(snap.microbubble_travel))
        prev = state["prev"]
        speeds = ([(b - a) / (now - prev[0]) for a, b in zip(prev[1], travels)]
                  if prev is not None and now > prev[0] else [float("nan")] * 3)
        state["prev"] = (now, travels)
        rows.append((now, songs.index(song), float(bool(frame.playing)), rms_db, bass_db, float(snap.passage),
                     *speeds))
    replay(songs, seconds, overrides, on_tick)
    return np.asarray(rows, dtype=float)


def _means(t, values, step=0.5):
    import numpy as np
    edges = np.arange(t[0], t[-1], step)
    index = np.searchsorted(t, edges)
    out = []
    for a, b in zip(index, list(index[1:]) + [len(t)]):
        chunk = values[a:b]
        chunk = chunk[np.isfinite(chunk)]
        out.append(float(chunk.mean()) if len(chunk) else float("nan"))
    return np.asarray(out)


def summarise(rows, quiet_cut: float, loud_cut: float) -> dict:
    import numpy as np
    col = {name: k for k, name in enumerate(COLUMNS)}
    playing = rows[:, col["playing"]] > 0.5
    rms = rows[:, col["rms_db"]]
    quiet = playing & (rms <= quiet_cut)
    loud = playing & (rms >= loud_cut)
    out = {"ticks": int(len(rows)), "quiet_ticks": int(quiet.sum()), "loud_ticks": int(loud.sum())}
    for layer in LAYERS:
        v = rows[:, col[layer]]
        q, l = float(np.nanmedian(v[quiet])), float(np.nanmedian(v[loud]))
        out[layer] = {"quiet": q, "loud": l, "loud_over_quiet": l / q if q > 0 else float("nan")}
    return out


def plot(rows, path: Path, title: str) -> None:
    import numpy as np
    from PIL import Image, ImageDraw
    col = {name: k for k, name in enumerate(COLUMNS)}
    t = rows[:, 0]
    panels = [("rms dBFS", _means(t, rows[:, col["rms_db"]]), (235, 235, 235)),
              ("bass dB 30-150 Hz", _means(t, rows[:, col["bass_db"]]), (200, 200, 200)),
              ("stream u/s", _means(t, rows[:, col["stream"]]), (255, 200, 90)),
              ("particles u/s", _means(t, rows[:, col["particles"]]), (110, 200, 255)),
              ("microbubbles u/s", _means(t, rows[:, col["microbubbles"]]), (130, 230, 140))]
    shared = [v for _n, v, _c in panels[2:]]
    finite = np.concatenate([v[np.isfinite(v)] for v in shared])
    speed_range = (0.0, float(np.percentile(finite, 99.5)) * 1.05 if len(finite) else 1.0)
    width, left, row_h = 2400, 150, 120
    image = Image.new("RGB", (width, 34 + row_h * len(panels)), (14, 14, 20))
    draw = ImageDraw.Draw(image)
    draw.text((10, 8), title, fill="white")
    span = max(1e-6, t[-1] - t[0])
    xs = np.arange(len(panels[0][1])) * 0.5 / span * (width - left - 10) + left
    songs = rows[:, col["song"]]
    starts = [float(t[i]) for i in range(len(t)) if i == 0 or songs[i] != songs[i - 1]]
    for row, (label, values, colour) in enumerate(panels):
        top = 34 + row * row_h
        if row >= 2:
            low, high = speed_range        # one scale for every layer: their speeds compare directly
        else:
            fin = values[np.isfinite(values)]
            low, high = (float(np.percentile(fin, 1)), float(np.percentile(fin, 99))) if len(fin) else (0.0, 1.0)
            high = high if high > low else low + 1.0
        draw.text((10, top + 4), label, fill="white")
        draw.text((10, top + 22), f"{high:.2f}", fill=(140, 140, 140))
        draw.text((10, top + row_h - 18), f"{low:.2f}", fill=(140, 140, 140))
        for start in starts:
            x = left + (width - left - 10) * (start - t[0]) / span
            draw.line((x, top, x, top + row_h - 4), fill=(70, 50, 50))
        points = [(float(x), top + 4 + (row_h - 12) * (1 - (min(high, max(low, float(v))) - low) / (high - low)))
                  for x, v in zip(xs, values) if np.isfinite(v)]
        if len(points) > 1:
            draw.line(points, fill=colour, width=2)
    image.save(path)


def run_measure(args) -> int:
    import numpy as np
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    configs = {name: CONFIGS[name] for name in (args.configs or CONFIGS)}
    results, all_rows = {}, {}
    for name, overrides in configs.items():
        rows = measure(list(args.songs), args.seconds, overrides)
        all_rows[name] = rows
        np.savetxt(out / f"{name}.csv", rows, delimiter=",", header=",".join(COLUMNS), comments="", fmt="%.6g")
    base = all_rows.get("defaults", next(iter(all_rows.values())))
    playing = base[:, 2] > 0.5
    rms = base[:, 3][playing & np.isfinite(base[:, 3])]
    quiet_cut, loud_cut = float(np.percentile(rms, 20)), float(np.percentile(rms, 80))
    for name, rows in all_rows.items():
        results[name] = {"overrides": configs[name], **summarise(rows, quiet_cut, loud_cut)}
        plot(rows, out / f"{name}_layers_vs_music.png",
             f"{name} {configs[name]}: {', '.join(args.songs)} back to back, first {args.seconds:.0f} s each")
    summary = {"songs": list(args.songs), "seconds_per_song": args.seconds, "quiet_rms_db_at_most": quiet_cut,
               "loud_rms_db_at_least": loud_cut, "units": "world units per second, before each layer's carry",
               "configs": results}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for name, result in results.items():
        print(name, " ".join(f"{layer} {result[layer]['quiet']:.3f}->{result[layer]['loud']:.3f}"
                             for layer in LAYERS))
    return 0


# -------------------------------------------------------------------------------------------------- digest
def _encode(value, sink) -> None:
    """A canonical, exact byte encoding of a value (floats by their bits)."""
    import numpy as np
    if isinstance(value, (bytes, bytearray, memoryview)):
        sink(b"B%d:" % len(value)); sink(bytes(value))
    elif isinstance(value, bool):
        sink(b"T" if value else b"F")
    elif isinstance(value, (int, np.integer)):
        sink(b"I%d;" % int(value))
    elif isinstance(value, (float, np.floating)):
        sink(b"D" + struct.pack("<d", float(value)))
    elif isinstance(value, str):
        data = value.encode("utf-8"); sink(b"S%d:" % len(data)); sink(data)
    elif isinstance(value, dict):
        sink(b"{")
        for key in sorted(value, key=str):
            _encode(str(key), sink); _encode(value[key], sink)
        sink(b"}")
    elif isinstance(value, np.ndarray):
        _encode(value.astype(value.dtype.newbyteorder("<")).tobytes(), sink); _encode(str(value.dtype), sink)
    elif isinstance(value, (list, tuple)):
        sink(b"[")
        for item in value:
            _encode(item, sink)
        sink(b"]")
    elif value is None:
        sink(b"N")
    else:
        raise TypeError(f"no canonical encoding for {type(value).__name__}")


def _steps(steps: bytes) -> list:
    """Each step by its base field names: a checkout with one shared travel gives it to both layers; one with
    per-layer travel gives (chain travel, chain speed, cloud pair) and its cloud travel and speed beside them."""
    from widgets.spotify_visualizer.extruded_bubble_drift_log import STEP_FIELDS, unpack_steps
    rows = unpack_steps(steps) if steps else []
    out = []
    for row in rows:
        named = dict(zip(STEP_FIELDS, (float(v) for v in row)))
        if "chain_travel" in named:
            named["travel"], named["speed"] = named.pop("chain_travel"), named.pop("chain_speed")
            named["travel_high"], named["travel_low"] = named.pop("cloud_travel_high"), named.pop("cloud_travel_low")
            cloud = (named.pop("cloud_travel"), named.pop("cloud_speed"))
            if cloud != (named["travel"], named["speed"]):
                named["cloud"] = cloud      # layers apart: the digest says so
        out.append(named)
    return out


def run_digest(args) -> int:
    from rendering.native.extruded_bubble_values import state_values
    from rendering.native.scene_targets import bucket_pixels
    from ui.studio.extruded_bubble_adapter import build_frame
    overrides = dict(args.set)
    width, height = 1920, 1080
    geometry = {"size": (width, height), "aperture": 1.0, "allocation": (bucket_pixels(width), bucket_pixels(height)),
                "shafts": (width // 2, height // 2)}
    per_song, total = {}, hashlib.sha256()
    state = {"song": None, "hash": None, "ticks": 0}
    snapshot_fields = ("time", "level", "flash", "stream", "stream_speed", "drift", "emission", "sustain", "travel",
                       "rays", "shimmer", "motion_phase", "passage", "chain_activity", "chain_drive", "bubbles",
                       "clusters", "wakes", "drift_knots")

    def on_tick(song, _now, _frame, snap, parameters):
        if song != state["song"]:
            if state["song"] is not None:
                per_song[state["song"]] = {"sha256": state["hash"].hexdigest(), "ticks": state["ticks"]}
            state.update(song=song, hash=hashlib.sha256(), ticks=0)
        frame = build_frame(snap, parameters)
        members, counts, streams = state_values(frame, geometry)
        families = [(f.family, f.revision, f.rebase_from, f.first_serial, f.capacity, f.geometry, f.carry)
                    for f in snap.drift_families]
        record = {"members": members, "counts": counts, "streams": streams, "steps": _steps(snap.drift_steps),
                  "families": families, "snapshot": {name: getattr(snap, name) for name in snapshot_fields}}

        def sink(data):
            state["hash"].update(data); total.update(data)
        _encode(record, sink)
        state["ticks"] += 1
    replay(list(args.songs), args.seconds, overrides, on_tick)
    per_song[state["song"]] = {"sha256": state["hash"].hexdigest(), "ticks": state["ticks"]}
    result = {"root": str(args.root or Path(__file__).resolve().parents[2]), "overrides": overrides,
              "seconds_per_song": args.seconds, "songs": per_song, "sha256": total.hexdigest()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result["sha256"], sum(s["ticks"] for s in per_song.values()), "ticks")
    return 0


def _assignment(text: str):
    key, _eq, value = text.partition("=")
    return key, json.loads(value)


def main() -> int:
    here = Path(__file__).resolve().parents[2]
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    from tools import artifact_paths, evidence_media

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("measure", "digest"))
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True,
                        help="measure: a folder; digest: a JSON file (inside .artifacts/evidence)")
    parser.add_argument("--root", type=Path, default=None, help="digest: the checkout to import the product from")
    parser.add_argument("--songs", nargs="+", default=list(SONGS))
    parser.add_argument("--seconds", type=float, default=120.0, help="seconds of each song")
    parser.add_argument("--configs", nargs="+", default=None, choices=tuple(CONFIGS))
    parser.add_argument("--set", action="append", default=[], type=_assignment, metavar="KEY=JSON")
    args = parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error("--seconds must be positive")
    # The csv, json and PNG charts are written into owner scratch and published to --out when the run succeeds.
    evidence_media.redirect_output(args, "out", "extruded_bubble_layer_speed")
    _setup(args.root)
    try:
        code = run_measure(args) if args.command == "measure" else run_digest(args)
    except BaseException:
        evidence_media.finish(1)
        raise
    return evidence_media.finish(code)


if __name__ == "__main__":
    raise SystemExit(main())
