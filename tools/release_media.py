"""Registry-derived release/README WebPs through production offscreen render owners.

No settings writes, runtime window, audio device, environment override or runtime
clock. The existing deterministic recorded-feature replay owns Visualizer time.
Generated files belong in an explicit release evidence directory, outside QRCs.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
import hashlib
import io
import json
import math
from pathlib import Path
import re
import random
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import usu_scenes  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOST_MAX_BYTES = 2 * 1024 ** 3 - 1
HOST_MAX_ASSETS = 1000
# WebP encoding: method 6 cost 11x the time of method 4 for 2% smaller files, and keyframes every
# 150 frames (delta frames between) roughly halved the bytes of mostly-still transition frames.
WEBP_METHOD = 4
WEBP_KEYFRAME_SPACING = 150
MANIFEST = "release_media.json"

# Operator transition showcase directive: every transition WebP is composed from the operator-owned
# Usu scenes (``tools.usu_scenes``: Windows-local, never bundled; a dark and a bright one, 20 Dec), 480 px
# wide ("480p" means the width: 854x480 was far too large), smooth. Its own ignored folder; never a
# normal GODZIP payload.
USU_SCENES = usu_scenes.scene_paths()
TRANSITION_OUTPUT = ROOT / "assets" / "webp" / "trans"
VISUALIZER_OUTPUT = ROOT / "assets" / "webp" / "viz"
#: Where a release's pictures and its text wait to be published (``Docs/Guides/Release_Draft.md``).
RELEASE_FOLDERS = ROOT / "logs" / "release_media"
TRANSITION_WIDTH = 480
# Parity (operator direction): every showcase plays at the same frame rate and its authored speed,
# so none looks faster than another. One encode at one quality: about 10 MB is a comfortable size,
# not a cap (operator, 2026-10-10: 15-20 MB is fine), so no showcase steps its quality down unless
# an explicit --max-bytes asks for a ceiling.
TRANSITION_FPS = 24
TRANSITION_QUALITY = 92
TRANSITION_QUALITY_STEPS = (92, 90, 88, 85, 82, 80)   # only under an explicit --max-bytes
TRANSITION_CAPTURE_SCALE = 2           # captured at twice the published size, then downsampled
TRANSITION_MID_HOLD_MS = 700           # the new picture rests before the run back starts
TRANSITION_LOOP_HOLD_MS = 350          # each loop end rests on the first picture (both ends meet)
# Each generation picks a dark-and-bright scene pair (either order) and the run there's seed at
# random (operator direction); the manifest records the pick, which does not stale an entry.
SHOWCASE_BLOCK_SPIN_EDGE_GLASS = ("Off", "Reflection")
# Release catalogue policy, separate from runtime transition availability.
SHOWCASE_TRANSITION_EXCLUSIONS = frozenset({
    ("warp_dissolve", "default"), ("particle", "default"), ("blinds", "flat"),
})
def scene_pairs(scenes) -> tuple[tuple[int, int], ...]:
    """Every dark-and-bright pair of the loaded scenes (``usu_scenes.contrasting_pairs``), in both orders."""
    pairs = usu_scenes.contrasting_pairs([usu_scenes.mean_luma(scene) for scene in scenes])
    return pairs + tuple((second, first) for first, second in pairs)


def pick_showcase(rng: random.Random, scenes) -> tuple[tuple[int, int], int]:
    """A random dark-and-bright (first, second) scene pair and a random seed for the run there."""
    return rng.choice(scene_pairs(scenes)), rng.randrange(1, 2 ** 31)


def transition_size(aspect: float = 16 / 9) -> tuple[int, int]:
    """The published transition size: 480 px wide, height from the composition's aspect (even)."""
    return TRANSITION_WIDTH, round(TRANSITION_WIDTH / aspect / 2) * 2


def load_scenes(paths=None) -> tuple:
    """The scenes, read once. Missing originals fail loudly: never a substitute.

    ``paths`` defaults to ``USU_SCENES`` read at call time, so the module attribute stays the one owner."""
    from PIL import Image

    if paths is None:
        paths = USU_SCENES
    missing = [str(path) for path in paths if not Path(path).is_file()] or ([] if paths else [str(usu_scenes.SCENES_DIR)])
    if missing:
        raise FileNotFoundError(f"operator Usu scene originals are missing (never substituted): {missing}")
    scenes = []
    for path in paths:
        with Image.open(path) as image:
            scenes.append(image.convert("RGB"))
    return tuple(scenes)


def fit_scene(scene, size: tuple[int, int]):
    """The scene cropped (never stretched) to the composition, keeping its aspect ratio."""
    from PIL import Image, ImageOps

    return ImageOps.fit(scene, size, Image.Resampling.LANCZOS, centering=(0.5, 0.5))


class SourceChangedError(RuntimeError):
    """A batch cannot continue with different source/recording bytes."""


@dataclass(frozen=True)
class MediaCase:
    kind: str
    identity: str
    variant: str
    label: str
    preset: int | None = None
    settings: dict | None = None
    duration_ms: int = 4000
    preset_file: str | None = None

    @property
    def key(self) -> str:
        return f"{self.kind}/{self.identity}/{self.variant}"

    @property
    def filename(self) -> str:
        return "_".join((self.kind, self.identity, self.variant)) + ".webp"


def catalogue() -> list[MediaCase]:
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    from core.settings.visualizer_presets import get_presets, get_preset_file_path
    from rendering.transition_registry import iter_transition_descriptors
    from rendering.gl_programs.blinds_options import BLINDS_STYLE_CHOICES
    from rendering.gl_programs.blockspin_options import BLOCK_SPIN_EDGE_GLASS_CHOICES

    cases = []
    durations = require_canonical_default("transitions.durations")
    for descriptor in iter_transition_descriptors():
        if not descriptor.available:
            continue
        identity = descriptor.stable_id
        variants = [("default", "Canonical", {})]
        if identity == "blinds":
            variants = [(_slug(value), value, {"blinds": {"style": value}}) for value in BLINDS_STYLE_CHOICES]
        elif identity == "block_spins":
            # Showcase the plain slab and its Reflection edge glass (with the sheen); Refraction
            # (and Both, which includes it) is not shown (operator direction 2026-10-10).
            variants = [(_slug(value), value, {"blockspin": {"edge_glass": value}})
                        for value in BLOCK_SPIN_EDGE_GLASS_CHOICES if value in SHOWCASE_BLOCK_SPIN_EDGE_GLASS]
        for variant, label, settings in variants:
            if (identity, variant) in SHOWCASE_TRANSITION_EXCLUSIONS:
                continue
            cases.append(MediaCase("transition", identity, variant, label, settings=settings,
                                   duration_ms=int(durations[descriptor.setting_name])))
    for descriptor in iter_visualizer_mode_descriptors():
        for index, preset in enumerate(get_presets(descriptor.mode_id)):
            if preset.is_custom:
                continue
            path = get_preset_file_path(descriptor.mode_id, index)
            if path is None:
                raise ValueError(f"missing authored preset path: {descriptor.mode_id}:{index}")
            cases.append(MediaCase("visualizer", descriptor.mode_id, _slug(path.stem), preset.name,
                                   preset=index, preset_file=str(path.resolve())))
    names = [case.filename for case in cases]
    if len(names) != len(set(names)):
        raise ValueError("catalogue filename collision")
    return cases


def _slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    if not result:
        raise ValueError("empty media identity")
    return result


def load_recording(path: Path, *, start_seconds: float, duration_seconds: float, data: bytes | None = None):
    from widgets.spotify_visualizer.feature_frame import FeatureClip, load_jsonl
    from tools.visualizer_replay.record import OUTPUT

    # Only canonical operator recordings are accepted; archive takes and synthetic
    # golden fixtures must not silently become release music evidence.
    if path.resolve().parent != OUTPUT.resolve() or re.search(r"_(noevents|v\d+)$", path.stem):
        raise ValueError("clip must be a canonical recording under logs/visualizer_recordings")
    clip = load_jsonl(path) if data is None else FeatureClip.from_jsonl_bytes(path.stem, data)
    if any(frame.schema_version != 2 or frame.real is None for frame in clip.frames):
        raise ValueError("release Visualizer captures require schema-2 recorded music")
    origin = clip.frames[0].timestamp_us
    stop = origin + round((start_seconds + duration_seconds) * 1e6)
    if stop > clip.frames[-1].timestamp_us:
        raise ValueError("recording is shorter than the selected interval")
    # Replay the pre-roll too: do not reset logical state at the selected passage.
    return FeatureClip(clip.name, tuple(frame for frame in clip.frames if frame.timestamp_us <= stop))


def sample_indices(clip, start_seconds: float, duration_seconds: float, fps: int) -> tuple[int, ...]:
    import bisect
    timestamps = [frame.timestamp_us for frame in clip.frames]
    origin = timestamps[0] + round(start_seconds * 1e6)
    indices = tuple(bisect.bisect_left(timestamps, origin + round(index * 1e6 / fps))
                    for index in range(max(2, round(duration_seconds * fps))))
    if any(index >= len(timestamps) or not clip.frames[index].visible for index in indices):
        raise ValueError("recording has missing/hidden frames in selected capture interval")
    return indices


def transition_spec(identity: str, duration_ms: int, settings: dict | None = None, seed: int = 713):
    """Use the complete production resolver, including non-Phase-C identities (High 3D Detail)."""
    from tools.transition_contact_sheet import production_transition_spec

    return production_transition_spec(identity, duration_ms, settings, seed)


def _look(spec) -> tuple:
    """What a viewer sees as a run's direction: its resolved direction, origin or order."""
    parameters = dict(spec.parameters)
    return spec.direction, parameters.get("order"), parameters.get("origin")


def _reads_alike(there: tuple, back: tuple) -> bool:
    """Whether the run back would read as the same motion as the run there: the same look, or two
    sweeps travelling broadly the same way (Right to Left then a diagonal from the top right)."""
    if there == back:
        return True
    from rendering.quick.transitions.directions import _DIRECTIONS

    a, b = _DIRECTIONS.get(str(there[0])), _DIRECTIONS.get(str(back[0]))
    if a is None or b is None:
        return False
    dot = (a[0] * b[0] + a[1] * b[1]) / (math.hypot(*a) * math.hypot(*b))
    return dot > 0.25


def return_seed(case: "MediaCase", duration_ms: int, seed: int, tries: int = 64) -> int:
    """A seed for the showcase's run back that reads as a different motion from the run there.

    The same direction twice in a row reads as a mistake; a transition with no direction choice
    keeps the first seed tried."""
    there = _look(transition_spec(case.identity, duration_ms, case.settings, seed))
    for candidate in range(seed + 1, seed + 1 + tries):
        if not _reads_alike(there, _look(transition_spec(case.identity, duration_ms, case.settings, candidate))):
            return candidate
    return seed + 1


def capture_transition_loop(case: "MediaCase", directory: Path, *, size: tuple[int, int], fps: int,
                            duration_ms: int, scenes, pair: tuple[int, int], seed: int) -> list[Path]:
    """One looping showcase: first -> second, a rest on the second, then second -> first in another
    direction/order. Frames sample the whole timeline at ``fps``; the encoder adds the loop's rest on
    the first picture at both ends. Both runs' endpoints must be their photographs exactly. The frames
    are the native core's, as the product draws them (``NativeTransitionCapture``)."""
    from tools.native_transition_capture import NativeTransitionCapture

    first, second = (fit_scene(scenes[index], size) for index in pair)
    directory.mkdir(parents=True, exist_ok=False)
    run_frames = max(2, round(duration_ms * fps / 1000) + 1)
    hold_frames = max(1, round(TRANSITION_MID_HOLD_MS * fps / 1000))
    frames: list[Path] = []

    def save(image) -> None:
        path = directory / f"{len(frames):06d}.png"
        image.save(path)
        frames.append(path)

    legs = ((first, second, seed), (second, first, return_seed(case, duration_ms, seed)))
    for leg, (source, destination, seed) in enumerate(legs):
        capture = NativeTransitionCapture(size[0], size[1], source=source, destination=destination)
        try:
            run = capture.production_run(case.identity, duration_ms, case.settings, seed)
            for index in range(run_frames):
                if leg and index == 0:
                    continue                      # the second run starts on the rest's last frame
                image, _ = capture.render(run, index / (run_frames - 1))
                if index in (0, run_frames - 1):
                    endpoint = capture.images[0 if index == 0 else 1]
                    if image.tobytes() != endpoint.tobytes():
                        raise RuntimeError("production transition endpoint does not match its photograph")
                save(image)
                if not leg and index == run_frames - 1:
                    for _ in range(hold_frames):
                        save(image)
        finally:
            capture.close()
    return frames


def transition_timeline_ms(duration_ms: int) -> int:
    """The looping showcase's motion timeline (both runs and the rest between them)."""
    return 2 * duration_ms + TRANSITION_MID_HOLD_MS


# Visualizer showcases sit on a plain dark grey (operator 2026-10-17): no photograph behind them, and the frames are
# cropped to what the mode actually draws over the whole run, with a slim margin.
VISUALIZER_BACKGROUND = (28, 28, 30)
VISUALIZER_CROP_MARGIN = 0.01
#: Over a wallpaper: how much of the kept frame's width or height the mode takes, whichever it fills more of.
WALLPAPER_FILL = 0.8
#: A film (``encode_film``) is dithered with this much noise, in steps of 1/255: a dark sky keeps its gradient.
FILM_GRAIN = 0.7
FILM_QUALITIES = range(60, 99)
# The card the showcase draws fills this fraction of the capture frame; the rest is room for 3D overflow.
VISUALIZER_STAGE_FRACTION = 0.7


def fit_wallpaper(path: Path, size: tuple[int, int]):
    """``path`` as the product shows a wallpaper on a display of ``size``: its decode and its Fill crop."""
    from rendering.display_modes import DisplayMode
    from rendering.image_quality import decode_image, process_image

    return process_image(decode_image(str(path)), size, DisplayMode.FILL.value, "lanczos", False)


def wallpaper_backdrop(picture, name: str):
    """The fitted wallpaper as a reflective mode samples the photograph behind its card."""
    from rendering.quick.image_state import PresentationImage
    from widgets.spotify_visualizer.backdrop import make_visualizer_backdrop

    width, height = picture.size
    return make_visualizer_backdrop(PresentationImage(
        identity=f"capture_wallpaper:{name}", source_path="", logical_size=(width, height), device_pixel_ratio=1.0,
        pixel_size=(width, height), row_stride=width * 4, rgba8=picture.convert("RGBA").tobytes()))


def showcase_presentation(mode_id: str, size: tuple[int, int], *, stage_fraction: float = VISUALIZER_STAGE_FRACTION,
                          world: tuple[float, float] | None = None, quarter_turns: int = 0,
                          shadow_color: tuple[int, int, int, int] = (0, 0, 0, 0)):
    """The presentation a Visualizer showcase is drawn through: the product's canonical card, uniformly scaled.

    A framed 3D mode's lens is authored against the canonical card height (``framed_aperture_scale``: the
    sensor height relative to ``CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE``); enlarging the card's world
    extent instead of scaling the card would reveal more of the scene than the preset's starting view frames.
    So the capture's aspect is kept by widening the extent at the canonical height, and the card grows by the
    uniform visual scale (which changes display size only), exactly as a resized product card does.
    ``stage_fraction``: how much of the frame the card fills (1: all of it, as an expanded card).
    ``world``: the extent of one saved card instead (its ``viewport_extent``), turned as that card turns its mode: the
    card then fills the frame, whose aspect must be the world's. ``shadow_color``: the card's, which Sphere's own takes.
    """
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation
    from widgets.spotify_visualizer.render_state import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    width, height = size
    baseline_height = CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[1]
    extent = (baseline_height * width / height, baseline_height) if world is None else world
    return resolve_visualizer_presentation(
        policy=get_visualizer_presentation_policy(mode_id), display_size=(width, height), viewport_extent=extent,
        uniform_visual_scale=height * (stage_fraction if world is None else 1.0) / extent[1],
        committed_outer_size=None if world is None else size, content_rotation_quarters=quarter_turns,
        border_width=0, corner_radius=0, content_inset=0,
        background_color=(0, 0, 0, 0), border_color=(0, 0, 0, 0), shadow_enabled=False,
        shadow_color=shadow_color, shadow_blur=0, shadow_offset=(0, 0), shadow_spread=0,
        shadow_extensions=(0, 0, 0, 0))


def whole_picture(size: tuple[int, int]) -> tuple[float, float]:
    """The world of a card that is the whole picture: the canonical height, as wide as the picture's shape."""
    from widgets.spotify_visualizer.render_state import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    height = float(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE[1])
    return height * size[0] / size[1], height


def showcase_snapshot(snapshot, presentation, *, backdrop=None, quality=None):
    """One replayed production snapshot as the showcase renders it: Scene3D High, the fixture backdrop for
    reflection-capable modes, the showcase presentation. Nothing else about the mode state is touched. ``quality``: the
    3D Quality fields a tool measures instead (``scene3d_detail``, ``scene3d_vrs``)."""
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    state = snapshot.logical.mode_state
    parameters = {**dict(state.parameters), "scene3d_detail": "High", **(quality or {})}
    if backdrop is not None:
        parameters["backdrop"] = backdrop
    state = replace(state, parameters=freeze_render_fields(parameters))
    return replace(snapshot, presentation=presentation, logical=replace(snapshot.logical, mode_state=state))


def _require_capture_ready(mode_id: str, snapshot, index: int) -> None:
    if mode_id != "waveform_ribbon":
        return
    from rendering.quick.visualizer.native_route import waveform_frame_ready

    if not waveform_frame_ready(snapshot):
        state = snapshot.logical.mode_state
        reason = ("history is still priming; choose a later --start-seconds"
                  if not state.ready else "the recorded framed view does not match the showcase presentation")
        raise RuntimeError(f"Waveform snapshot {index} cannot be published: {reason}")


def content_box(frames: list[Path], background, margin: float) -> tuple[int, int, int, int] | None:
    """The union over ``frames`` of the pixels that differ from ``background`` (one colour, or a picture of the
    frame's size), grown by ``margin`` of the longer side and kept inside the frame with even dimensions; ``None``
    when nothing was drawn."""
    import numpy as np
    from PIL import Image

    box = None
    for path in frames:
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
        drawn = np.abs(pixels - np.asarray(background, dtype=np.int16)).max(axis=2) > 6
        rows, columns = np.flatnonzero(drawn.any(axis=1)), np.flatnonzero(drawn.any(axis=0))
        if rows.size:
            found = (int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1)
            box = found if box is None else (min(box[0], found[0]), min(box[1], found[1]),
                                             max(box[2], found[2]), max(box[3], found[3]))
        height, width = drawn.shape
    if box is None:
        return None
    pad = round(margin * max(width, height))
    left, top = max(0, box[0] - pad), max(0, box[1] - pad)
    right, bottom = min(width, box[2] + pad), min(height, box[3] + pad)
    right -= (right - left) % 2
    bottom -= (bottom - top) % 2
    return left, top, right, bottom


def round_the_mode(box: tuple[int, int, int, int], size: tuple[int, int],
                   fill: float = WALLPAPER_FILL) -> tuple[int, int, int, int]:
    """The part of a capture over a wallpaper that is kept: the frame's own shape, ``fill`` of it taken by what the mode
    drew (``box``). Cropped to the mode, the wallpaper would only be a restless rim."""
    width, height = size
    part = min(1.0, max((box[2] - box[0]) / width, (box[3] - box[1]) / height) / fill)
    kept = tuple(min(side, round(side * part / 2) * 2) for side in size)
    left, top = (min(max(0, (box[axis] + box[axis + 2] - kept[axis]) // 2), size[axis] - kept[axis]) for axis in (0, 1))
    return left, top, left + kept[0], top + kept[1]


def usual_box(frames: list[Path], background) -> tuple[int, int, int, int] | None:
    """Where the mode stands in most of the frames: a single leap or spark does not decide how near a close-up goes."""
    import statistics

    boxes = [box for box in (content_box([path], background, 0.0) for path in frames[::4]) if box is not None]
    return tuple(round(statistics.median(box[side] for box in boxes)) for side in range(4)) if boxes else None


def close_loop(frames: list[Path], extra: int) -> list[Path]:
    """The film without its last ``extra`` frames, which it fades out over its first ones: the first frame then is the
    natural next one after the last, and playing round and round shows no jump. Light is mixed as light."""
    import numpy as np
    from PIL import Image

    if not 0 < extra <= len(frames) // 2:
        raise ValueError("a loop is closed over at most half of the film")
    kept, tail = frames[:-extra], frames[-extra:]

    def light(path: Path):
        with Image.open(path) as image:
            return (np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0) ** 2.2

    for number, (path, after) in enumerate(zip(kept, tail)):
        share = number / extra
        share = share * share * (3.0 - 2.0 * share)                      # 0 at the first frame: only its follower is seen
        mixed = (1.0 - share) * light(after) + share * light(path)
        Image.fromarray(np.rint(255.0 * mixed ** (1 / 2.2)).astype(np.uint8), "RGB").save(path)
    for path in tail:
        path.unlink()
    return kept


def frame_steps(frames) -> tuple[list[float], float]:
    """How much each picture of a film differs from the one before it (mean of 0..255), and the first from the last."""
    import numpy as np

    held = [np.asarray(frame.convert("RGB"), dtype=np.float32) for frame in frames]
    steps = [float(np.abs(after - before).mean()) for before, after in zip(held, held[1:])]
    return steps, float(np.abs(held[0] - held[-1]).mean())


def orbits(case: MediaCase) -> bool:
    """Whether the mode's camera can circle by itself (its own Auto Rotate)."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    return case.kind == "visualizer" and bool(get_visualizer_mode_descriptor(case.identity).view_auto_rotate_settings)


def orbit_options(case: MediaCase, clip, start_seconds: float, degrees_per_second: float | None,
                  swing_seconds: float | None = None) -> dict:
    """What the replay is asked for so that the camera circles from the capture's first frame on: the mode's own Auto
    Rotate, at its own speed (0) or ``degrees_per_second``; None leaves the camera where the preset put it.
    ``swing_seconds``: out and back once in that time, for a film that is played round and round; to the other side
    with ``degrees_per_second`` below zero."""
    if degrees_per_second is None:
        return {}
    if not orbits(case):
        raise ValueError(f"{case.identity} has no camera that circles")
    if degrees_per_second < 0 and not swing_seconds:
        raise ValueError("only a camera that swings (--loop-ms) can turn to the other side")
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    speed = get_visualizer_mode_descriptor(case.identity).view_auto_rotate_settings[-1]
    return {"orbit_from_us": clip.frames[0].timestamp_us + round(start_seconds * 1e6),
            **({"orbit_swing_s": math.copysign(swing_seconds, degrees_per_second)} if swing_seconds else {}),
            **({"overrides": {speed: abs(degrees_per_second)}} if degrees_per_second else {})}


@contextmanager
def replay_ground(case: MediaCase):
    """What a mode's replay needs round it: its raw-PCM bands, Extruded Bubble's drift arena in this process."""
    with ExitStack() as scope:
        if case.kind == "visualizer":
            from widgets.spotify_visualizer.feature_replay import hears_raw_bands, offline_activation_request

            if hears_raw_bands(case.identity, offline_activation_request(case.identity, case.preset or 0)["logical_kwargs"]):
                from tools.visualizer_replay.pcm_reanalysis import reanalyzed_bubble_bands

                scope.enter_context(reanalyzed_bubble_bands())
            if case.identity == "extruded_bubble":
                from tools.visualizer_replay.owner_render_parity import in_process_drift_arena

                scope.enter_context(in_process_drift_arena())
        yield


def _drawn(capture, case: MediaCase, snapshot, index: int, presentation, backdrop, size: tuple[int, int], item_rect):
    """One replayed snapshot as the native route draws it, RGBA rows from the top."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    from rendering.quick.visualizer.native_capture import CaptureIdentity

    if snapshot is None:
        raise RuntimeError(f"production replay did not publish snapshot {index}")
    reflects = get_visualizer_mode_descriptor(case.identity).backdrop_setting
    snapshot = showcase_snapshot(snapshot, presentation, backdrop=backdrop if reflects else None)
    _require_capture_ready(case.identity, snapshot, index)
    logical = snapshot.logical
    identity = CaptureIdentity(case.identity, int(logical.runtime_generation), int(logical.engine_generation),
                               int(logical.activation_id))
    return capture.capture(snapshot, identity, size, item_rect=item_rect, dpr=1.0, authority=True)


#: A look is a scene of its own when no more than this part of its picture is bare. Measured over all 79 shipped
#: presets (24 Dec): 43 scenes at 0 %, 36 bars, layers and figures at 49 % and more.
SCENE_BARE = 0.05
_PROBE_SIZE = (480, 270)


def bare_part(black, white) -> float:
    """How much of a picture is hardly drawn on: the part where more than half of what stands behind it shows, found from
    the same picture over black and over white. A dim sky or a glassy ground is drawn on; the air between bars is not."""
    import numpy as np

    behind = (np.asarray(white, dtype=np.int16)[..., :3] - np.asarray(black, dtype=np.int16)[..., :3]).max(axis=2)
    return float((behind > 127).mean())


def scene_bare(case: MediaCase, clip, start_seconds: float, duration_ms: int) -> float:
    """``bare_part`` of the look when it is the whole picture, at the start, the middle and the end of the capture:
    drawn, not declared, so an edited preset or a new mode needs no list."""
    from rendering.quick.visualizer.native_capture import NativeFrameCapture, reserve_hidden_host
    from tools.native_transition_capture import _close_host_at_exit, ensure_application
    from tools.transition_contact_sheet import fixture_images
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.backdrop import VisualizerBackdrop

    ensure_application()
    _close_host_at_exit()
    reserve_hidden_host(*_PROBE_SIZE)
    presentation = showcase_presentation(case.identity, _PROBE_SIZE, world=whole_picture(_PROBE_SIZE))
    indices = sample_indices(clip, start_seconds, duration_ms / 1000, 10)
    indices = tuple(dict.fromkeys((indices[0], indices[len(indices) // 2], indices[-1])))
    with replay_ground(case):
        snapshots = replay_clip(clip, case.identity, preset=case.preset, snapshots_at=indices,
                                viewport_extent=presentation.viewport_extent, framed_presentation=presentation)["snapshots"]
        backdrop = VisualizerBackdrop(identity="release_scene_probe", size=_PROBE_SIZE, rgba=(
            fixture_images(*_PROBE_SIZE)[0].convert("RGBA").resize(_PROBE_SIZE).tobytes()))
        drawn = []
        for stage in ((0, 0, 0), (255, 255, 255)):
            capture = NativeFrameCapture(background=stage)
            try:
                drawn.append([_drawn(capture, case, snapshots.get(index), index, presentation, backdrop, _PROBE_SIZE,
                                     (0.0, 0.0, *presentation.outer_rect[2:])).copy() for index in indices])
            finally:
                capture.close()
    return max(bare_part(black, white) for black, white in zip(*drawn))


def capture_frames(case: MediaCase, directory: Path, *, size: tuple[int, int], fps: int,
                   duration_ms: int, clip=None, start_seconds: float = 0,
                   wallpaper: Path | None = None, orbit: float | None = None,
                   world: tuple[float, float] | None = None, quarter_turns: int = 0,
                   loop_ms: int = 0, close_in: float | None = None,
                   background: tuple[int, int, int] = VISUALIZER_BACKGROUND) -> list[Path]:
    """Capture with the selected mode's workerless arena and raw-PCM replay contexts.

    ``world`` and ``quarter_turns`` (``showcase_presentation``): draw one saved card, edge to edge and uncropped.
    ``loop_ms``: so much more is drawn and faded into the beginning (``close_loop``). ``close_in``: how much of the
    frame's width or height the mode takes, 1 for all of it (``usual_box``), kept in the frame's own shape."""
    with replay_ground(case):
        return _capture_frames(case, directory, size=size, fps=fps, duration_ms=duration_ms,
                               clip=clip, start_seconds=start_seconds, wallpaper=wallpaper, orbit=orbit,
                               world=world, quarter_turns=quarter_turns, loop_ms=loop_ms, close_in=close_in,
                               background=background)


def _capture_frames(case: MediaCase, directory: Path, *, size: tuple[int, int], fps: int,
                    duration_ms: int, clip=None, start_seconds: float = 0,
                    wallpaper: Path | None = None, orbit: float | None = None,
                    world: tuple[float, float] | None = None, quarter_turns: int = 0,
                    loop_ms: int = 0, close_in: float | None = None,
                    background: tuple[int, int, int] = VISUALIZER_BACKGROUND) -> list[Path]:
    from tools.native_transition_capture import NativeTransitionCapture, _close_host_at_exit, ensure_application
    from tools.transition_contact_sheet import fixture_images
    from PIL import Image

    width, height = size
    directory.mkdir(parents=True, exist_ok=False)
    # Both are the native core's frames, as the product draws them (N5.8): a transition through the native background
    # layer, a Visualizer through the screensaver's own native route (``native_capture.NativeFrameCapture``).
    if case.kind == "transition":
        capture = NativeTransitionCapture(width, height)
    else:
        from rendering.quick.visualizer.native_capture import NativeFrameCapture, reserve_hidden_host

        ensure_application()
        _close_host_at_exit()                   # the tool runs no event loop: its kept host would hold the exit
        reserve_hidden_host(width, height)      # reserve the tool's output extent independently of screen bounds
        stage, picture = background, None
        if wallpaper is not None:
            stage = fit_wallpaper(wallpaper, size)
            picture = directory / "wallpaper.png"
            stage.save(picture)
        capture = NativeFrameCapture(background=background, picture=picture and str(picture))
    frames = []
    try:
        if case.kind == "transition":
            run = capture.production_run(case.identity, duration_ms, case.settings)
            count = max(2, round(duration_ms * fps / 1000) + 1)
            for index in range(count):
                image, _ = capture.render(run, index / (count - 1))
                if index in (0, count - 1):
                    endpoint = capture.images[0 if index == 0 else 1]
                    if image.tobytes() != endpoint.tobytes():
                        raise RuntimeError("production transition endpoint does not match its photograph")
                path = directory / f"{index:06d}.png"
                image.save(path)
                frames.append(path)
        else:
            from widgets.spotify_visualizer.backdrop import VisualizerBackdrop
            from tools.visualizer_replay.driver import replay_clip

            if clip is None:
                raise ValueError("recorded clip required for Visualizer capture")
            indices = sample_indices(clip, start_seconds, (duration_ms + loop_ms) / 1000, fps)
            presentation = showcase_presentation(case.identity, size, world=world, quarter_turns=quarter_turns)
            options = ({"viewport_extent": presentation.viewport_extent, "framed_presentation": presentation}
                       if case.identity == "waveform_ribbon" or world is not None else {})
            if quarter_turns:
                options["quarter_turns"] = quarter_turns
            options.update(orbit_options(case, clip, start_seconds, orbit, duration_ms / 1000 if loop_ms else None))
            result = replay_clip(clip, case.identity, preset=case.preset, snapshots_at=indices, **options)
            backdrop = (wallpaper_backdrop(stage, wallpaper.name) if wallpaper is not None else VisualizerBackdrop(
                identity="release_transition_fixture", size=size,
                rgba=fixture_images(width, height)[0].convert("RGBA").resize(size).tobytes()))
            # Room for 3D overflow around the card; the crop removes the rest.
            item_width, item_height = presentation.outer_rect[2:]
            # The card's item lies at the stage's top-left inset (the old GL matrix's offset), at the capture's size, on
            # whole pixels: the native route maps the item's target to the window's pixels exactly and refuses a half
            # pixel (20 Dec: 480 wide, 270 high, put the item at y 40.5 and Extruded Bubble's capture failed).
            inset = 0.0 if world is not None else (1.0 - VISUALIZER_STAGE_FRACTION) / 2.0
            item_rect = (float(round(inset * width)), float(round(inset * height)), item_width, item_height)
            for ordinal, index in enumerate(indices):
                rows = _drawn(capture, case, result["snapshots"].get(index), index, presentation, backdrop, size,
                              item_rect)
                image = Image.fromarray(rows, "RGBA")
                path = directory / f"{ordinal:06d}.png"
                image.save(path)
                frames.append(path)
            box = content_box(frames, stage, VISUALIZER_CROP_MARGIN) if world is None else None
            if box is not None and (wallpaper is not None or close_in is not None):
                box = round_the_mode(box if close_in is None else usual_box(frames, stage) or box, size,
                                     close_in or WALLPAPER_FILL)
            if box is not None:
                for path in frames:
                    with Image.open(path) as image:
                        cropped = image.crop(box)
                    cropped.save(path)
    finally:
        capture.close()
    return close_loop(frames, round(loop_ms * fps / 1000)) if loop_ms else frames


def transition_encoding_plan(width: int, fps: int) -> list[tuple[int, int, float, int]]:
    """Every transition showcase keeps one width, one frame rate and its authored speed (parity:
    some moving faster than others unnerves a viewer); under an explicit byte ceiling, a showcase
    that does not fit steps only its quality down."""
    return [(width, fps, 1.0, quality) for quality in TRANSITION_QUALITY_STEPS]


def timeline_source_indices(source_count: int, motion_ms: int, hold_ms: int, count: int) -> list[int]:
    """The source frame each of ``count`` output frames shows: a rest of ``hold_ms`` on the first
    frame, the motion spread over ``motion_ms``, a rest on the last frame.

    Rounds halves up, never to even: a 350 ms rest is exactly 10.5 frames at 30 fps, and
    ``round()`` then showed every other source frame twice (motion played at 15 fps)."""
    total = motion_ms + 2 * hold_ms
    indices = []
    for index in range(count):
        if hold_ms:
            at = max(0.0, min(motion_ms, index * total / count - hold_ms))
            position = at / motion_ms * (source_count - 1)
        else:
            position = index * (source_count - 1) / max(count - 1, 1)
        indices.append(min(source_count - 1, math.floor(position + 0.5 + 1e-9)))
    return indices


def encode_webp(frames: list[Path], output: Path, *, duration_ms: int, max_bytes: int,
                width: int, fps: int, hold_ms: int = 0, fps_steps: tuple[float, ...] = (1.0, .75, .5),
                quality: int = 92, plan: list[tuple] | None = None) -> dict:
    """Encode the lossless capture with the first (width, fps, time scale[, quality]) attempt under budget.

    Without a ``plan`` the width steps down (x0.75, x0.5) and inside each width the frame rate
    steps by ``fps_steps`` at ``quality``; a time scale below 1 plays the motion faster (holds keep
    their length); a plan step may name its own quality. All candidates come from the same lossless
    high-resolution capture."""
    from PIL import Image

    if (not frames or not 0 < duration_ms <= 60000 or not 0 <= hold_ms <= 1000 or not 50 <= quality <= 100 or not 0 < max_bytes <= HOST_MAX_BYTES
            or not 10 <= fps <= 60 or width < 160):
        raise ValueError("invalid encoding budget/dimensions/fps")
    if plan is None:
        widths = list(dict.fromkeys([width, max(160, round(width * .75)), max(160, round(width * .5))]))
        rates = list(dict.fromkeys(max(10, round(fps * step)) for step in fps_steps))
        plan = [(target, rate, 1.0) for target in widths for rate in rates]
    attempts = []
    with Image.open(frames[0]) as first:
        source_size = first.size
    for step in plan:
        target_width, rate, scale = step[:3]
        step_quality = step[3] if len(step) > 3 else quality
        if target_width < 160 or not 10 <= rate <= 60 or not 0 < scale <= 1 or not 50 <= step_quality <= 100:
            raise ValueError("invalid encoding attempt")
        target_size = (target_width, max(1, round(source_size[1] * target_width / source_size[0])))
        motion_ms = max(1, round(duration_ms * scale))
        total_duration_ms = motion_ms + 2 * hold_ms
        count = max(2, round(total_duration_ms * rate / 1000))
        images = []
        try:
            for source_index in timeline_source_indices(len(frames), motion_ms, hold_ms, count):
                with Image.open(frames[source_index]) as source:
                    image = source.convert("RGB").resize(target_size, Image.Resampling.LANCZOS)
                    image.info.clear()
                    images.append(image)
            durations = [round((i + 1) * total_duration_ms / count) - round(i * total_duration_ms / count) for i in range(count)]
            stream = io.BytesIO()
            images[0].save(stream, format="WEBP", save_all=True, append_images=images[1:],
                           duration=durations, loop=0, quality=step_quality, method=WEBP_METHOD,
                           kmin=WEBP_KEYFRAME_SPACING - 1, kmax=WEBP_KEYFRAME_SPACING,
                           exif=b"", icc_profile=b"", xmp=b"")
            data = stream.getvalue()
        finally:
            for image in images:
                image.close()
        attempts.append({"width": target_width, "fps": rate, "time_scale": scale, "quality": step_quality,
                         "bytes": len(data)})
        if len(data) <= max_bytes:
            with Image.open(io.BytesIO(data)) as encoded:
                if not encoded.is_animated or encoded.info.get("loop") != 0:
                    raise ValueError("capture encoded as a still image, not an infinite animation")
                if any(encoded.info.get(key) for key in ("exif", "icc_profile", "xmp")):
                    raise ValueError("unexpected encoded metadata")
            output.write_bytes(data)
            return {"dimensions": list(target_size), "fps": rate, "duration_ms": total_duration_ms,
                    "motion_duration_ms": motion_ms, "endpoint_hold_ms": hold_ms, "time_scale": scale,
                    "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                    "quality": step_quality, "loop": 0, "attempts": attempts}
    raise ValueError(f"media exceeds byte budget at retained quality: {attempts}")


def encode_film(frames: list[Path], output: Path, *, duration_ms: int, max_bytes: int, width: int, fps: int,
                grain: float = FILM_GRAIN) -> dict:
    """Encode a film with what ``max_bytes`` allows: the best quality of ``FILM_QUALITIES`` that fits.

    Every frame is a picture of its own: a frame that only holds what changed keeps, in a dark sky, what changed little,
    and leaves streaks. A little noise before rounding (``grain``) keeps the gradients of a dark sky."""
    import numpy as np
    from PIL import Image

    chance = np.random.default_rng(713)
    images = []
    for path in frames:
        with Image.open(path) as source:
            size = (width, max(1, round(source.height * width / source.width)))
            planes = [np.asarray(plane.convert("F").resize(size, Image.Resampling.LANCZOS), dtype=np.float32)
                      for plane in source.convert("RGB").split()]
        pixels = np.stack(planes, axis=2)
        pixels += chance.normal(0.0, grain, size=(*pixels.shape[:2], 1)).astype(np.float32)
        images.append(Image.fromarray(np.rint(np.clip(pixels, 0, 255)).astype(np.uint8), "RGB"))
    count = len(images)
    durations = [round((i + 1) * duration_ms / count) - round(i * duration_ms / count) for i in range(count)]
    attempts, best = [], None

    def encoded(quality: int) -> bytes:
        stream = io.BytesIO()
        images[0].save(stream, format="WEBP", save_all=True, append_images=images[1:], duration=durations, loop=0,
                       quality=quality, method=WEBP_METHOD, kmin=0, kmax=1, exif=b"", icc_profile=b"", xmp=b"")
        attempts.append({"width": width, "fps": fps, "time_scale": 1.0, "quality": quality, "bytes": stream.tell()})
        return stream.getvalue()

    low, high = FILM_QUALITIES[0], FILM_QUALITIES[-1]
    while low <= high:
        quality = (low + high) // 2
        data = encoded(quality)
        if len(data) <= max_bytes:
            best, low = (quality, data), quality + 1
        else:
            high = quality - 1
    if best is None:
        raise ValueError(f"the film does not fit {max_bytes} bytes at quality {FILM_QUALITIES[0]}: {attempts}")
    quality, data = best
    output.write_bytes(data)
    with Image.open(io.BytesIO(data)) as made:
        shown = []
        for number in range(made.n_frames):
            made.seek(number)
            shown.append(made.convert("RGB"))
        steps, jump = frame_steps(shown)
        if not made.is_animated or made.info.get("loop") != 0:
            raise ValueError("capture encoded as a still image, not an infinite animation")
    return {"dimensions": list(images[0].size), "fps": fps, "duration_ms": duration_ms, "motion_duration_ms": duration_ms,
            "endpoint_hold_ms": 0, "time_scale": 1.0, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "quality": quality, "loop": 0, "attempts": attempts,
            "loop_jump": round(jump, 2), "largest_step": round(max(steps), 2), "usual_step": round(sum(steps) / len(steps), 2)}


def fingerprint(case: MediaCase, provenance: dict, options: dict, clip_hash: str | None) -> str:
    payload = {"case": vars(case), "source": provenance.get("source_tree_sha256"),
               "options": options, "clip": clip_hash}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def is_current(entry: dict, digest: str, output: Path) -> bool:
    return (entry.get("fingerprint") == digest and output.is_file()
            and hashlib.sha256(output.read_bytes()).hexdigest() == entry.get("sha256"))


def output_allowed(output: Path) -> bool:
    """Outside the repository anywhere; inside it only the ignored folders that are for it, and never a root of them."""
    inside = (ROOT / ".artifacts", RELEASE_FOLDERS)
    return (output in (TRANSITION_OUTPUT, VISUALIZER_OUTPUT) or any(folder in output.parents for folder in inside)
            or output != ROOT and ROOT not in output.parents)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--kind", choices=("transition", "visualizer"))
    parser.add_argument("--id")
    parser.add_argument("--variant")
    parser.add_argument("--clip", type=Path)
    parser.add_argument("--start-seconds", type=float, default=0)
    parser.add_argument("--duration-seconds", type=float)
    parser.add_argument("--capture-width", type=int, default=1280)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--max-bytes", type=int, default=None,
                        help="optional byte ceiling (default: none for transitions, 10 MiB for Visualizers)")
    parser.add_argument("--wallpaper", type=Path,
                        help="a picture behind the Visualizer, fitted as the product fits a wallpaper (default: the "
                             "showcases' plain dark grey)")
    parser.add_argument("--orbit", type=float, nargs="?", const=0.0, metavar="DEGREES_PER_SECOND",
                        help="let the camera circle from the first frame on, by the mode's own Auto Rotate (default "
                             "speed: the mode's); only for modes that have one")
    parser.add_argument("--edge-to-edge", action="store_true",
                        help="Visualizers: the mode fills the whole picture, no frame round it")
    parser.add_argument("--fill-scenes", action="store_true",
                        help="Visualizers: --edge-to-edge for a look that is a whole scene of its own (drawn small first: "
                             "no part of it is bare); any other keeps its frame")
    parser.add_argument("--close-in", type=float, metavar="PART",
                        help="over a wallpaper: how much of the picture's width or height the mode takes (default 0.8)")
    parser.add_argument("--loop-ms", type=int, default=0,
                        help="Visualizers: draw so much more and fade it into the beginning, so that no jump shows when "
                             "the film begins again; an orbit then swings out and back once. Encoded as a film: every "
                             "frame whole, the best quality --max-bytes allows")
    args = parser.parse_args(argv)
    if ((args.edge_to_edge or args.fill_scenes or args.close_in is not None or args.loop_ms)
            and args.kind != "visualizer"):
        parser.error("--edge-to-edge, --fill-scenes, --close-in and --loop-ms are for Visualizers (--kind visualizer)")
    if args.fill_scenes and args.close_in is not None:
        parser.error("--close-in frames the mode and --fill-scenes takes the frame away: choose one")
    if args.close_in is not None and not 0.2 <= args.close_in <= 3.0:
        parser.error("--close-in is a part between 0.2 and 3")
    if args.loop_ms < 0 or args.loop_ms and args.loop_ms / 1000 > (args.duration_seconds or 4.0) / 2:
        parser.error("--loop-ms is at most half of the film")
    if args.wallpaper is not None and args.kind != "visualizer":
        parser.error("--wallpaper stands behind Visualizers only (--kind visualizer)")
    if args.wallpaper is not None and not args.wallpaper.is_file():
        parser.error(f"the wallpaper is missing (never substituted): {args.wallpaper}")
    transitions_only = args.kind == "transition"
    if args.output_dir is None and not args.list and args.kind in ("transition", "visualizer"):
        args.output_dir = TRANSITION_OUTPUT if transitions_only else VISUALIZER_OUTPUT
    from tools.run_matrix import _source_attribution
    provenance = _source_attribution() if not args.list else None
    if provenance is not None:
        provenance["captured"] = "before_catalogue"
    cases = [case for case in catalogue() if (not args.kind or args.kind == case.kind)
             and (not args.id or args.id == case.identity) and (not args.variant or args.variant == case.variant)]
    if not cases:
        parser.error("selection matched no canonical media case")
    if args.list:
        print(json.dumps([{**vars(case), "orbits": orbits(case)} for case in cases], indent=2))
        return 0
    if args.orbit is not None and not all(orbits(case) for case in cases):
        parser.error("--orbit is for Visualizers whose camera can circle by itself: "
                     + ", ".join(sorted({case.identity for case in catalogue() if orbits(case)})))
    if args.output_dir is None:
        parser.error("--output-dir is required for generation")
    if (not math.isfinite(args.start_seconds) or args.start_seconds < 0
            or args.duration_seconds is not None and (not math.isfinite(args.duration_seconds) or not 0 < args.duration_seconds <= 30)
            or not 160 <= args.width <= args.capture_width <= 3840 or not 10 <= args.fps <= 60
            or (args.max_bytes is not None and not 0 < args.max_bytes <= HOST_MAX_BYTES)):
        parser.error("invalid capture bounds")
    output = args.output_dir.resolve()
    if not output_allowed(output):
        parser.error("inside the repository captures go to assets/webp/trans (transitions), assets/webp/viz "
                     "(Visualizers), a folder under .artifacts, or a release's own folder in logs/release_media")
    if output == TRANSITION_OUTPUT and not transitions_only:
        parser.error("assets/webp/trans holds transition showcases only (--kind transition)")
    if output == VISUALIZER_OUTPUT and args.kind != "visualizer":
        parser.error("assets/webp/viz holds Visualizer showcases only (--kind visualizer)")
    scenes = None
    scene_hashes = None
    if any(case.kind == "transition" for case in cases):
        scenes = load_scenes()
        scene_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in USU_SCENES]
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / MANIFEST
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"schema_version": 1, "entries": {}}
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1 or not isinstance(manifest.get("entries"), dict):
        parser.error("unsupported media manifest")
    if len(set(manifest["entries"]) | {case.key for case in cases}) > HOST_MAX_ASSETS:
        parser.error("media selection exceeds the GitHub release asset count limit")
    if provenance["unavailable"]:
        parser.error(f"source attribution unavailable: {provenance['unavailable']}")
    failures = []
    batch_clip_hash = None
    for case_index, case in enumerate(cases):
        try:
            current_source = _source_attribution()
            current_source["captured"] = "before_capture"
            if current_source["unavailable"] or current_source.get("source_tree_sha256") != provenance.get("source_tree_sha256"):
                raise SourceChangedError(f"source unavailable/changed during catalogue generation; rerun at a stable checkpoint: {current_source['unavailable']}")
            duration_ms = round(args.duration_seconds * 1000) if args.duration_seconds else case.duration_ms
            hold_ms = TRANSITION_LOOP_HOLD_MS if case.kind == "transition" else 0
            clip = None
            clip_hash = None
            if case.kind == "visualizer":
                if args.clip is None:
                    raise ValueError("--clip canonical schema-2 recorded music is required")
                clip_bytes = args.clip.read_bytes()
                clip = load_recording(args.clip, start_seconds=args.start_seconds,
                                      duration_seconds=(duration_ms + args.loop_ms) / 1000,
                                      data=clip_bytes)
                clip_hash = hashlib.sha256(clip_bytes).hexdigest()
                if batch_clip_hash is not None and batch_clip_hash != clip_hash:
                    raise SourceChangedError("recorded clip changed between cases; rerun with stable recorded input")
                batch_clip_hash = clip_hash
            if case.kind == "transition":
                width, height = transition_size()
                capture_size = (width * TRANSITION_CAPTURE_SCALE, height * TRANSITION_CAPTURE_SCALE)
                max_bytes = args.max_bytes or HOST_MAX_BYTES
                pair, seed = pick_showcase(random.SystemRandom(), scenes)
                options = {"capture_size": list(capture_size), "width": width, "fps": TRANSITION_FPS,
                           "quality": list(TRANSITION_QUALITY_STEPS), "encoding": "parity-1",
                           "max_bytes": max_bytes, "duration_ms": duration_ms,
                           "endpoint_hold_ms": hold_ms, "mid_hold_ms": TRANSITION_MID_HOLD_MS,
                           "scene_sha256": scene_hashes}
            else:
                width, max_bytes = args.width, args.max_bytes or 10 * 1024 ** 2
                capture_size = (args.capture_width, round(args.capture_width * 9 / 16))
                options = {"capture_width": args.capture_width, "width": args.width, "fps": args.fps,
                           "max_bytes": max_bytes, "duration_ms": duration_ms, "start_seconds": args.start_seconds,
                           "endpoint_hold_ms": hold_ms}
                if args.wallpaper is not None:
                    options["wallpaper_sha256"] = hashlib.sha256(args.wallpaper.read_bytes()).hexdigest()
                for name in ("orbit", "close_in"):
                    if getattr(args, name) is not None:
                        options[name] = getattr(args, name)
                edge_to_edge = args.edge_to_edge
                if args.fill_scenes and not edge_to_edge:
                    bare = scene_bare(case, clip, args.start_seconds, duration_ms)
                    edge_to_edge = bare <= SCENE_BARE
                    print(f"{'FILLS THE PICTURE' if edge_to_edge else 'KEEPS ITS FRAME'} {case.key}: {bare:.0%} of it "
                          "is bare", flush=True)
                if edge_to_edge or args.loop_ms:
                    options.update(edge_to_edge=edge_to_edge, loop_ms=args.loop_ms)
            digest = fingerprint(case, current_source, options, clip_hash)
            entry = manifest["entries"].get(case.key, {})
            target = output / case.filename
            if target.exists() and not entry:
                raise ValueError(f"refusing to overwrite media outside manifest ownership: {target}")
            if is_current(entry, digest, target):
                print(f"CURRENT {case.key}", flush=True)
                continue
            import tempfile
            with tempfile.TemporaryDirectory(prefix="capture_", dir=output) as temporary:
                encoded = Path(temporary) / "encoded.webp"
                if case.kind == "transition":
                    frames = capture_transition_loop(case, Path(temporary) / "frames", size=capture_size,
                                                     fps=TRANSITION_FPS, duration_ms=duration_ms, scenes=scenes,
                                                     pair=pair, seed=seed)
                    # Reduce the frame rate before the size, and the size before any quality.
                    metadata = encode_webp(frames, encoded, duration_ms=transition_timeline_ms(duration_ms),
                                           max_bytes=max_bytes, width=width, fps=TRANSITION_FPS, hold_ms=hold_ms,
                                           quality=TRANSITION_QUALITY,
                                           plan=transition_encoding_plan(width, TRANSITION_FPS))
                    metadata["scene_pair"], metadata["seeds"] = list(pair), [seed, return_seed(case, duration_ms, seed)]
                else:
                    frames = capture_frames(case, Path(temporary) / "frames", size=capture_size, fps=args.fps,
                                            duration_ms=duration_ms, clip=clip, start_seconds=args.start_seconds,
                                            wallpaper=args.wallpaper, orbit=args.orbit, loop_ms=args.loop_ms,
                                            close_in=args.close_in,
                                            world=whole_picture(capture_size) if edge_to_edge else None)
                    if args.loop_ms:
                        metadata = encode_film(frames, encoded, duration_ms=duration_ms, max_bytes=max_bytes,
                                               width=width, fps=args.fps)
                    else:
                        metadata = encode_webp(frames, encoded, duration_ms=duration_ms, max_bytes=max_bytes,
                                               width=width, fps=args.fps, hold_ms=hold_ms)
                    metadata["wallpaper"] = args.wallpaper.name if args.wallpaper is not None else None
                    metadata["edge_to_edge"] = edge_to_edge
                after_source = _source_attribution()
                after_source["captured"] = "after_capture"
                if after_source["unavailable"] or after_source.get("source_tree_sha256") != current_source.get("source_tree_sha256"):
                    raise SourceChangedError("source changed during capture; artifact discarded, rerun at a stable checkpoint")
                if clip is not None and hashlib.sha256(args.clip.read_bytes()).hexdigest() != clip_hash:
                    raise SourceChangedError("recorded clip changed during capture; artifact discarded")
                target.write_bytes(encoded.read_bytes())
            manifest["entries"][case.key] = {**vars(case), **metadata, "file": case.filename,
                                             "fingerprint": digest, "source": current_source,
                                             "source_after": after_source,
                                             "clip": (str(args.clip.resolve()) if clip is not None else
                                                      "usu_scenes:" + "->".join(USU_SCENES[i].name for i in pair)
                                                      if case.kind == "transition" else None),
                                             "clip_sha256": clip_hash, "start_seconds": args.start_seconds}
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
            print(f"GENERATED {case.key}: {metadata['bytes']} bytes, {metadata['dimensions']} at {metadata['fps']} fps, "
                  f"quality {metadata['quality']}, {len(metadata['attempts'])} encoding attempts", flush=True)
        except Exception as exc:
            failure = {"case": case.key, "error": str(exc)}
            if isinstance(exc, SourceChangedError):
                failure["unattempted"] = [pending.key for pending in cases[case_index + 1:]]
            failures.append(failure)
            print(f"FAILED {case.key}: {exc}", file=sys.stderr, flush=True)
            if isinstance(exc, SourceChangedError):
                print("ABORTED remaining cases because batch inputs changed", file=sys.stderr, flush=True)
                break
    (output / "release_media_failures.json").write_text(json.dumps(failures, indent=2) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
