"""Rendered parity of the production owner, the engine worker against in process, at non-default settings
(native core P2: the design's gate 2 "no visual change", phase-boundary audit M4).

    python tools/visualizer_replay/owner_render_parity.py --out <dir> [--modes ...] [--variants a b]
        [--sampling single product] [--seconds 5.5] [--skip-controls]

``owner_worker_gate``'s identity gate compares the logical frames the real ``QuickDisplayVisualizerOwner`` publishes
to its render bridge on the two process paths, by the digest of each frame's ``repr``, at preset 0. This gate
compares what those frames *draw*, at settings no shipped default has:

- **Non-default settings** (``nondefault_settings``): every Slider, Range, Choice, Toggle, Colour and Triangle of the
  mode's canonical spec (``visualizer_mode_settings``) moved off wherever it sits, derived from the spec (never a
  preset's or a default's value), activated as the mode's Custom preset through the host binding's own activation
  resolution. Two variants: ``a`` (37% of each admitted range, each Choice's second offer, every Toggle on) and ``b``
  (71%, each Choice's last offer, every Toggle off). The mode the script switches to is non-default the same way.
  Path, camera-position, gradient and Studio-record controls keep their resting values.
- **The script** (``parity_script``): ``owner_worker_gate.identity_script`` (play, a warm pause, a park, a mode switch
  through the owner's crossfade) with the presentation inputs the capture reads laid over it: a reflected photograph
  from the start for the reflecting modes and a held-key orbit for the 3D modes.
- **Rendered pixels** (``SceneMirror``): the production ``DisplayScene.qml``, ``QuickSceneController``,
  ``VisualizerRenderItem`` and mode render node drawn in the native core's hidden host (``expanded_visualizer_evidence.
  HiddenDisplayHost``, on the process's API: Vulkan by default, ``--api opengl`` for the fallback; the window is never
  shown or mapped). The owner's own unshown
  scene forwards the calls that decide what is drawn (the render source it binds, each presentation record it
  commits, each present request, a retained-frame drop) to that scene, which is therefore the single consumer of
  the owner's real render bridge. Every input's presentation is drawn and read back, on both paths, in the same order (a render node's GPU
  state, such as Extruded Bubble's drift solve, advances with the frames drawn), and compared over the card and the
  margin its shadow can reach; every ``FULL_EVERY``-th frame is also hashed over the whole display.

**Sampling.** The 3D modes draw through a multisampled scene target at the 3D Detail tiers that have overlay samples
(``rendering/gl_programs/scene3d.py``). Measured here (11 Nov 2026, RTX-class NVIDIA): a multisampled target is not
bit-reproducible draw to draw. The same retained snapshot drawn again in one process, in process, changes single
pixels by one 8-bit level (Neon Lake: about 1,200 of 390,931 pixels a redraw; Extruded Bubble and Voxel Sphere: one
or two pixels in a few percent of frames), with bloom off, light shafts off and a ``glFinish`` before each read alike;
with one sample per pixel every redraw is identical. So the difference is the multisampled rasterisation of the
mode's own passes on this GPU, on either process path, and no pixel oracle can be exact through it.

- ``single``: every scene target opened with one sample for the run (``single_sample_scene_targets``: the sample
  count ``SceneTarget.begin`` is given, nothing else, so every pass, program, post effect and tier property is drawn
  as the product draws it). **The gate is exact here:** every frame's pixels equal on the two paths.
- ``product``: the sampling as shipped. The pixels are **reported, not judged**: the differing frames, the most
  pixels differing in one frame and the largest level difference, worker against in process beside in process
  against itself (one repeat is one sample of the noise: a short tail can repeat exactly and then differ by a
  pixel). Everything else is still judged.

Gate (per mode, variant and sampling): the two paths drew the same number of frames over equal regions, the pixels
are equal (``single``), the logical digests are equal, the worker path stayed on the worker, and the drawn frames
changed over the run and lit the card (a blank card would be equal on any two paths). On a difference both paths'
frames of the first differing input are written beside an amplified difference map.

Controls (``--skip-controls`` omits them): the in-process run repeated (``single``: identical to itself, the
oracle's noise floor is zero), and the mode's Sliders moved a further step must change the drawn frames (the
oracle sees a Settings change; ``single`` only).

``--native`` draws the widened run set through the native route at the rig's own placement and variants a and b again
at ``overscan`` (``PLACEMENTS``: Display 1's R-63 window with the card half a device pixel off the grid, N2.8 R-217),
each frame's hash written as it is drawn; with ``--against``, every frame whose hash changed from an accepted run's
(native before against native after). Rule (a) of N2.5, the native item against the Python renderer under the
composite's tolerance, went with the Python renderer (one renderer); its tolerance (``composite_tolerance``,
``rule_a_frame``, ``RULE_A_*``) stays the shared judge of two drawn frames.

Hidden host on this machine's GPU: not physical acceptance (no real window, display timing, device or load).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import sys
import time
import weakref
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths, evidence_media  # noqa: E402

#: The rig's display (``owner_production_replay._Host``'s bounds), logical pixels.
DISPLAY = (1920, 1080)
#: Device pixels around the card that the per-frame comparison covers (its shadow and border antialiasing).
REGION_MARGIN = 64
#: Every this-many frames the whole display is hashed, not only the card's region.
FULL_EVERY = 30
#: variant: (share of each admitted range, Choice index (-1: the last), Toggle state, Colour, Triangle shares).
VARIANTS = {"a": (0.37, 1, True, [208, 96, 48, 255], [0.5, 0.3, 0.2]),
            "b": (0.71, -1, False, [48, 168, 224, 255], [0.2, 0.3, 0.5])}
SAMPLINGS = ("single", "product")
#: A drawn frame counts as lit when this share of the card's region is brighter than ``LIT_LEVEL`` (0-255).
LIT_LEVEL = 24
#: The scene commands of the owner that decide what its retained item draws; each is forwarded to the hidden scene.
FORWARDED = ("set_visualizer_render_source", "apply_visualizer_presentation", "request_visualizer_present",
             "drop_visualizer_retained_frame")


def nondefault_settings(mode: str, variant: str = "a", *, nudge: bool = False) -> dict:
    """Settings-section values moving every spec control of ``mode`` off its resting value, as its Custom preset.

    Derived from the canonical spec only. ``nudge`` moves every non-integer Slider a further 20% of its admitted
    range (the sensitivity control: a Settings change the drawn frames must show).
    """
    from core.settings.visualizer_mode_settings import (
        Choice, Colour, Range, Slider, Toggle, Triangle, require_mode_settings,
    )
    from core.settings.visualizer_presets import get_custom_preset_index

    fraction, choice_index, toggles, colour, shares = VARIANTS[variant]
    result: dict = {}
    for control in require_mode_settings(mode).controls:
        if isinstance(control, (Slider, Range)):
            high = getattr(control, "admission_high", None)
            high = control.high if high is None else high
            low = getattr(control, "admission_low", None)
            low = control.low if low is None else low
            share = fraction + (0.2 if nudge and isinstance(control, Slider) and not control.integer else 0.0)
            value = low + (high - low) * share
            if control.integer:
                value = round(value)
            result[control.key] = [value, value] if isinstance(control, Range) else value
        elif isinstance(control, Choice):
            index = min(choice_index, len(control.choices) - 1) if choice_index >= 0 else len(control.choices) - 1
            result[control.key] = index if control.indexed else control.choices[index]
        elif isinstance(control, Toggle):
            result[control.key] = bool(toggles)
        elif isinstance(control, Colour):
            result[control.key] = list(colour)
        elif isinstance(control, Triangle):
            result[control.key] = list(shares)
    result[f"preset_{mode}"] = get_custom_preset_index(mode)
    return result


def section_settings(mode: str, variant: str, *, nudge: bool = False) -> dict:
    """The rig's Settings-section overlay: ``mode`` and the mode its script switches to, both non-default."""
    from tools.visualizer_replay import owner_worker_gate as gate

    partner = gate.PARTNER.get(mode, "spectrum")
    return {**nondefault_settings(partner, variant), **nondefault_settings(mode, variant, nudge=nudge)}


def parity_script(clip_frames, mode: str) -> list:
    """``identity_script`` with the presentation inputs the capture reads: a reflected photograph from the start (a
    reflecting mode), a held-key orbit from 0.5 s to 1.2 s (a 3D mode), before the pause, the park and the switch."""
    from tools.visualizer_replay import owner_worker_gate as gate

    # The switch at 4.2 s, or 1.3 s before the end of a longer clip (a 60 s recorded take shows the mode for its whole
    # length, not its first 4.2 s); a clip of 5.5 s or less keeps 4.2 s exactly.
    span = (clip_frames[-1].timestamp_us - clip_frames[0].timestamp_us) / 1e6 if len(clip_frames) else 0.0
    script = gate.identity_script(clip_frames, mode, switch_at_s=max(4.2, span - 1.3))
    start = next(value for kind, value in script if kind == "input").timestamp_us
    out: list = [("reflect", True)] if mode in gate.REFLECTING_MODES else []
    orbit = mode in gate.VIEW_MODES
    began = ended = not orbit
    for kind, value in script:
        if kind == "input":
            elapsed = (value.timestamp_us - start) / 1e6
            if not began and elapsed >= 0.5:
                out.append(("orbit", (1.0, 0.5)))
                began = True
            if not ended and elapsed >= 1.2:
                out.append(("orbit", None))
                ended = True
        out.append((kind, value))
    return out


def scripted_runs(mode: str) -> dict:
    """``mode``'s scripted runs (``native_record_identity.SCRIPTED_RUNS``: run suffix -> script maker), each on the base
    run's Settings and drawn only when its key is named (``--runs``)."""
    from tools.visualizer_replay import native_record_identity

    return dict(native_record_identity.SCRIPTED_RUNS.get(mode, {}))


def run_script(clip_frames, mode: str, suffix: str, settings: dict) -> list:
    """The run's script: a scripted run's own (``scripted_runs``), else ``parity_script``."""
    scripted = scripted_runs(mode).get(suffix)
    return parity_script(clip_frames, mode) if scripted is None else scripted(clip_frames, mode, settings)


@contextlib.contextmanager
def native_single_sampled(mode: str):
    """The native program variant single-sampled for the block where the mode's program reads its tier's samples on the
    native side (Neon Lake's and Extruded Spectrum's ``single_sampled``); entered around the native run alone."""
    import importlib

    owner = _NATIVE_SAMPLES.get(mode)
    if owner is None:
        yield
        return
    with importlib.import_module(owner).single_sampled():
        yield


#: The native program modules whose variant reads the tier's samples (each with its ``single_sampled``).
_NATIVE_SAMPLES = {"shockwave_grid": "rendering.native.shockwave_grid_program",
                   "extruded_spectrum": "rendering.native.extruded_spectrum_program",
                   "sphere": "rendering.native.sphere_program"}


@contextlib.contextmanager
def single_sample_scene_targets():
    """Every scene target opened single-sampled, for the block: ``SceneTarget.begin`` takes one sample whatever its
    caller asks for (a tier's overlay samples, Waveform Ribbon's fixed four). Nothing else about a draw changes: the
    same passes, programs, post chain and tier. The native route's Waveform program takes the same single sample
    (``native_route.waveform_program`` reads ``waveform_plan.SCENE_SAMPLES`` when it builds): rule (a) judges a multisampled
    scene by its single-sampled form, as the transitions' (D8 point 1; the proof guide, section 3), and its 4x form by
    rule (b) (N5.4: P's first run compared the route's 4x scene with Python's single-sampled one). Extruded Bubble's
    native program variant is its tier's samples (``extruded_bubble_program.variant_of`` reads ``_scene_samples``), so
    that reads one sample too (N5.6: its first rule (a) runs compared the core's 4x scene with Python's one)."""
    from tools.gl_reference import waveform
    from tools.gl_reference.target import SceneTarget
    from rendering.quick.visualizer.implementations import extruded_bubble

    begin = SceneTarget.begin
    from rendering.quick.scene3d import waveform_plan

    samples_before = waveform_plan.SCENE_SAMPLES
    bubble_samples = extruded_bubble._scene_samples

    def single(self, frame, samples, *args, **kwargs):
        del samples
        return begin(self, frame, 1, *args, **kwargs)

    SceneTarget.begin = single
    waveform.SCENE_SAMPLES = waveform_plan.SCENE_SAMPLES = 1
    extruded_bubble._scene_samples = lambda parameters: 1
    try:
        yield
    finally:
        SceneTarget.begin = begin
        waveform.SCENE_SAMPLES = waveform_plan.SCENE_SAMPLES = samples_before
        extruded_bubble._scene_samples = bubble_samples


class _SpilledFrames:
    """A run's compressed frames, ``(shape, zlib bytes)`` by index, kept in an anonymous temporary file in the owner
    scratch instead of memory: a 60 s recorded take is 5,455 frames a path, several gigabytes compressed. The file
    goes when the list is collected or the process exits."""

    def __init__(self) -> None:
        self._file: Any = None
        self._entries: list[tuple[tuple[int, ...], int, int]] = []

    def append(self, item: tuple[tuple[int, ...], bytes]) -> None:
        import tempfile

        from tools import artifact_paths

        shape, data = item
        if self._file is None:
            folder = artifact_paths.scratch_root("owner_render_parity")
            folder.mkdir(parents=True, exist_ok=True)
            self._file = tempfile.TemporaryFile(dir=folder)
        self._file.seek(0, 2)
        self._entries.append((tuple(shape), self._file.tell(), len(data)))
        self._file.write(data)

    def __len__(self) -> int:
        return len(self._entries)

    def replace_last(self, item: tuple[tuple[int, ...], bytes]) -> None:
        """The last frame replaced (a control's changed frame), written at the file's end."""
        self._entries.pop()
        self.append(item)

    def __getitem__(self, index: int) -> tuple[tuple[int, ...], bytes]:
        shape, offset, size = self._entries[index]
        self._file.seek(offset)
        return shape, self._file.read(size)

    def __iter__(self):
        return (self[index] for index in range(len(self)))


class _LastFrame:
    """``_SpilledFrames``' interface for a run that judges nothing from pixels (``native_only``: its output is each
    frame's hash): only the latest frame is held, so no frame of the take is stored anywhere. ``on_frame`` still
    receives the frame just drawn; any other index is gone."""

    def __init__(self) -> None:
        self.count = 0
        self.last: tuple[tuple[int, ...], bytes] | None = None

    def append(self, item: tuple[tuple[int, ...], bytes]) -> None:
        self.count += 1
        self.last = item

    def __len__(self) -> int:
        return self.count

    def replace_last(self, item: tuple[tuple[int, ...], bytes]) -> None:
        self.last = item

    def __getitem__(self, index: int) -> tuple[tuple[int, ...], bytes]:
        if index != self.count - 1 or self.last is None:
            raise IndexError(f"frame {index}: this run keeps no frames but the latest")
        return self.last


class SceneMirror:
    """The owner's unshown scene, drawn: a hidden production scene that takes the owner's own scene commands.

    ``attach(runtime)`` (before the owner is built) creates the hidden host at the runtime's device pixel ratio and
    forwards ``FORWARDED`` (the render source bound, each presentation record committed, each present request, a
    retained-frame drop) from the runtime's scene controller to the hidden one (the runtime's own still runs each:
    the owner reads its drawn record back from it). ``frame(index)`` draws and reads the frame the last presentation left; the frames
    are kept compressed (``frames``) so two runs can be compared pixel by pixel afterwards.
    """

    def __init__(self) -> None:
        self.host: Any = None
        self.frames = _SpilledFrames()
        self.lit: list[float] = []
        #: The mode bound to the hidden scene's Visualizer item at each frame (None when skipped or before any
        #: activation), index-aligned with the records. Kept beside the records, never in them: the worker path
        #: binds the partner at its commit reply, not at the in-process input, so records must not carry it.
        self.modes: list[str | None] = []
        #: Whether each frame's lit share is measured (6.7 ms a frame on Bubble's card): only ``rendered_parity`` reads
        #: it, never a native or mask run (fast-proof part 2, step 2).
        self.measure_lit = True
        #: The inputs drawn (None: every one): a windowed run (``coverage_windows``) skips the drawing of the rest, while
        #: the owner's simulation ticks every input (guide section 3: never restarted at a window).
        self.draw_inputs: set | None = None
        self._region: tuple[int, int, int, int] | None = None
        self._scene: Any = None
        self._saved: dict = {}
        #: The first committed record's outer origin (display-logical): what the run's placement put the card at.
        self.first_outer_origin: tuple[float, float] | None = None
        self._rows: Any = None                           # the last drawn frame's rows, read once (``_read``)

    def attach(self, runtime: Any) -> None:
        import tools.expanded_visualizer_evidence as evidence

        scene = runtime.scene_controller
        dpr = float(runtime.window.devicePixelRatio())
        _PLACED["dpr"] = dpr                      # the owner built next places its card on this grid (card_placement)
        overscan = OVERSCAN_ROWS if _PLACED["name"] in ("overscan", "odd") else 0
        self.host = evidence.HiddenDisplayHost(DISPLAY[0], DISPLAY[1], dpr=dpr, overscan_rows=overscan)
        hidden = self.host.scene
        self._scene = scene
        mirror = self

        def forward(name: str):
            own = getattr(scene, name)
            self._saved[name] = own

            def call(*args, **kwargs):
                result = own(*args, **kwargs)
                if mirror.host is not None:
                    getattr(hidden, name)(*args, **kwargs)
                    if name == "apply_visualizer_presentation":
                        mirror._note_presentation(args[0])
                return result

            setattr(scene, name, call)

        for name in FORWARDED:
            if hasattr(scene, name):                    # a tree from before a command existed draws without it
                forward(name)

    def _note_presentation(self, presentation: Any) -> None:
        dpr = self.host.dpr
        if abs(float(presentation.dpr) - dpr) > 1e-9:
            raise RuntimeError(f"the owner resolved its card at DPR {presentation.dpr}, the hidden scene draws at {dpr}")
        x, y, width, height = presentation.outer_rect
        # The display's own place in the window (an overscan above it, ``card_placement``), logical.
        x, y = x + self.host.scene_offset[0], y + self.host.scene_offset[1]
        if self.first_outer_origin is None:
            self.first_outer_origin = tuple(float(v) for v in presentation.outer_rect[:2])
        full_w, full_h = self.host.pixels
        left = max(0, int(x * dpr) - REGION_MARGIN)
        top = max(0, int(y * dpr) - REGION_MARGIN)
        right = min(full_w, int((x + width) * dpr + 0.999) + REGION_MARGIN)
        bottom = min(full_h, int((y + height) * dpr + 0.999) + REGION_MARGIN)
        self._region = (left, top, max(1, right - left), max(1, bottom - top))

    def _settle_first_draw(self) -> None:
        """Before the frame is read: nothing to wait for on a mirror whose scene draws synchronously."""

    def _trace_edge(self, edge: str) -> None:
        """Optional diagnostic snapshot around the render and first-draw wait."""

    def _read(self, region: tuple[int, int, int, int]):
        """Top-down RGBA of ``region`` (left, top, width, height in device pixels) of the frame drawn last: the hidden
        host reads its whole target back once per frame (``HiddenDisplayHost.read``), every region is cut from it."""
        if self._rows is None:
            self._rows = self.host.read(copy=False)
        left, top, width, height = region
        return self._rows[top:top + height, left:left + width]

    def frame(self, index: int) -> dict:
        """Draw the hidden scene and record what it drew: the card's region, and the whole display when due."""
        if self.draw_inputs is not None and index not in self.draw_inputs:
            self.frames.append(((0,), b""))              # outside every window: nothing drawn, indices kept
            self.modes.append(None)
            return {"region": None, "hash": None, "skipped": True}
        host = self.host
        self._rows = None                                # the frame drawn next is read once
        self._trace_edge("before_render")
        host.render()
        self._trace_edge("after_render")
        self._settle_first_draw()
        self._trace_edge("after_wait")
        if self._region is None:
            raise RuntimeError("the owner committed no presentation record before its first frame")
        region = self._region
        pixels = self._read(region)
        raw = pixels.tobytes()
        record = {"region": list(region), "hash": hashlib.sha256(raw).hexdigest()}
        self.modes.append(self._drawing_mode())  # the mode whose frame this is: judged under its own bounds
        if self.measure_lit:
            # Any colour channel past the level (the same pixels as ``max(axis=2)``, several times sooner).
            lit = (pixels[..., 0] > LIT_LEVEL) | (pixels[..., 1] > LIT_LEVEL) | (pixels[..., 2] > LIT_LEVEL)
            self.lit.append(float(lit.mean()))
        self.frames.append((pixels.shape, zlib.compress(raw, 1)))
        if index % FULL_EVERY == 0:
            record["full"] = hashlib.sha256(self._read((0, 0, *host.pixels)).tobytes()).hexdigest()
        return record

    def _drawing_mode(self) -> str | None:
        """The mode bound to the hidden scene's Visualizer item now (None before any activation)."""
        item = getattr(self.host.scene, "_visualizer_item", None) if self.host is not None else None
        identity = getattr(item, "render_identity", None) if item is not None else None
        return None if identity is None else str(identity.mode_id)

    def close(self) -> None:
        host, self.host = self.host, None
        if host is None:
            return
        for name, own in self._saved.items():
            setattr(self._scene, name, own)
        self._saved.clear()
        self._rows = None
        host.close()


#: Where a rule (a) run puts the card (N2.8, R-217). "display": the rig's own (the owner's origin at the display's
#: corner, the window exactly the display). "overscan": Display 1's R-63 window, the display ``OVERSCAN_ROWS`` logical
#: rows down inside a taller window, and the card's authored origin half a device pixel off the grid on both axes:
#: the record's outer origin at k + 0.5 device pixels, so the scene draws the card on the nearest whole pixels and
#: every renderer must place its content with the drawn card (the native item once sat half a pixel off it, and the
#: composite's quad broke the bars along its diagonal on Vulkan).
PLACEMENTS = ("display", "overscan")
#: The placements drawn only when named (``--placements``; N5.6 "Open code"), never in the default set. Each gives the
#: owner's card ``ODD_EXTENT``: a committed viewport extent whose content item has odd device sides at 150 % (the
#: target bucketed past the item: an odd, padded target). "odd": that card at the overscan's window and half-pixel
#: origin. "turned1" to "turned3": that card at the display's own origin with the drawn mode's content turned by that
#: many quarters (the CUSTOM per-mode orientation map, as Rotate Widget Content commits it), so the oriented scene,
#: its composite and bloom and every placed pass (shafts, backdrop) are drawn through a turned card on both routes.
EXTRA_PLACEMENTS = ("odd", "turned1", "turned2", "turned3")
#: The committed physical viewport extent of the extra placements (logical): the content item 422 x 282, 633 x 423
#: device pixels at 150 % (both odd).
ODD_EXTENT = (422.0, 282.0)
OVERSCAN_ROWS = 2                       # logical rows above the display: Display 1's 3 device rows at 150 %
#: The runs of the widened set drawn at the "overscan" placement too (each a whole rule (a) run): variants a and b.
OVERSCAN_RUNS = ("", ":b")
_PLACED: dict = {"name": "display", "dpr": 1.0}


def placement_quarters(name: str) -> int:
    """The content quarter turn a placement draws at (``EXTRA_PLACEMENTS``' "turnedN"), else 0."""
    return int(name[len("turned"):]) if name.startswith("turned") else 0


def _placed_runs(mode, runs, placements, only):
    """Resolve explicit run keys while keeping the default overscan set bounded. A scripted run (``scripted_runs``, on
    the base run's Settings) is planned only where its key is named."""
    requested = set(only)
    scripted = scripted_runs(mode)
    base = dict(runs).get("")
    if base is not None:
        runs = list(runs) + [(suffix, base) for suffix in scripted if suffix not in dict(runs)]
    planned = []
    for placement in PLACEMENTS + EXTRA_PLACEMENTS:
        if placement not in placements:
            continue
        for suffix, settings in runs:
            key = f"{mode}{suffix}" if placement == "display" else f"{mode}{suffix}@{placement}"
            if suffix in scripted and key not in requested:
                continue
            if requested:
                if key not in requested:
                    continue
            elif placement != "display" and suffix not in OVERSCAN_RUNS:
                continue
            planned.append((key, suffix, settings, placement))
    missing = requested - {key for key, _, _, _ in planned}
    if missing:
        raise ValueError(f"unavailable run keys for the selected mode and placements: {', '.join(sorted(missing))}")
    return planned


@contextlib.contextmanager
def card_placement(name: str):
    """The runs inside are drawn at placement ``name`` (``PLACEMENTS``): the hidden window's overscan
    (``SceneMirror.attach``) and, for "overscan", every authored origin the host binding gives an owner
    (``set_authored_outer_origin``) moved half a device pixel past its own whole pixel on both axes, on the grid of
    the dpr the mirror attached at. The extra placements (``EXTRA_PLACEMENTS``) start every runtime controller built
    inside with ``ODD_EXTENT`` committed and, for "turnedN", every rotation-capable mode turned N quarters (its sparse
    per-mode map); "odd" also takes the overscan's window and origin. The worker's controller receives both through
    the layout-metrics forward, as it receives a CUSTOM Save's."""
    if name not in PLACEMENTS + EXTRA_PLACEMENTS:
        raise ValueError(f"unknown placement {name!r} (the placements are "
                         f"{', '.join(PLACEMENTS + EXTRA_PLACEMENTS)})")
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    authored = QuickDisplayVisualizerOwner.set_authored_outer_origin
    built = VisualizerRuntimeController.__init__
    quarters = placement_quarters(name)
    rotations = {descriptor.mode_id: quarters for descriptor in iter_visualizer_mode_descriptors()
                 if descriptor.presentation_policy.content_rotation_capable} if quarters else {}

    def placed(self, x: float, y: float) -> bool:
        dpr = float(_PLACED["dpr"])
        return authored(self, (math.floor(float(x) * dpr) + 0.5) / dpr, (math.floor(float(y) * dpr) + 0.5) / dpr)

    def committed(self, *args, **kwargs) -> None:
        built(self, *args, **kwargs)
        with self._lock:
            self._committed_viewport_extent = ODD_EXTENT
            self._committed_content_rotations = dict(rotations)

    _PLACED["name"] = name
    if name in ("overscan", "odd"):
        QuickDisplayVisualizerOwner.set_authored_outer_origin = placed
    if name in EXTRA_PLACEMENTS:
        VisualizerRuntimeController.__init__ = committed
    try:
        yield
    finally:
        QuickDisplayVisualizerOwner.set_authored_outer_origin = authored
        VisualizerRuntimeController.__init__ = built
        _PLACED["name"] = "display"


#: Rule (a)'s tolerance for a mode drawn through the composite's premultiplied surface (lead's decision, N5.1 review;
#: the per-pixel proof: .artifacts/evidence/native_core/n5_1_devcurve/20261115_rule_a_per_pixel/, D12, "Rules the
#: first product modes set"), judged pixel by pixel by the shared tolerance (``tools/pixel_tolerance.py``, D12 "The pixel
#: tolerance";
#: checkpoint audit 3 M1). The Python node rounds once, round(s8 a8 / 255 + d (1 - a8 / 255)); the native item rounds the
#: premultiplied product into its surface first, so a pixel the reference draws translucent (the mask)
#: may sit RULE_A_FILL_LEVEL off. Opaque content and the card's own background are exact. Edge pixels flip on float32
#: interpolation between the core's triangle and the Python quad (each within 4e-3 of a device pixel of its rounding
#: boundary): ties, within RULE_A_EDGE_LEVEL, at most RULE_A_EDGE_PIXELS_PER_FRAME a frame (the measured worst, 7 in one
#: frame of Spline Curve's widened run set and overscan runs on 15 Nov, times 1.5, whole pixels), each isolated or on a
#: content edge. One rule for every mode drawn through the composite, Spectrum included (lead, 15 Nov: its translucent
#: bars and glow pass through the same surface).
RULE_A_FILL_LEVEL = 1
RULE_A_EDGE_LEVEL = 3
RULE_A_EDGE_PIXELS_PER_FRAME = 10
#: Rule (a)'s scatter per mode (D12 bounds, lead's decisions 17 Nov for Bubble): pixels outside the mask exactly one
#: level off, the NativeFragmentPass two-compiler case (Python's driver-compiled composed GLSL against the qsb pack).
#: Bubble: measured worst 45 a frame on the four 60 s recorded takes (38, 36, 40 and 45; n5_1_bubble/
#: 20261117_rule_a_60s_*), 34 on the 5.5 s replay (20261117_steady_residual_classes/), times 1.5: 68 (checkpoint audit
#: 7 M3). Oscilloscope (lead's decision 21 Nov; D12 "The pixel tolerance"): its beam's one-level pixels outside the
#: mask are judged against Python's own placement variance. The Python renderer against itself, the same frames
#: drawn through the owner's window and through an item-sized window plus a margin (the rasteriser's interpolation
#: follows the viewport), differs by at most 52 such pixels a frame: 48 at 1.5 and 52 at 48/35, over 7 runs x 36
#: frames each (n5_1_oscilloscope/20261121_viewport_class_1_5/ and _48_35/, viewport_probe.py). Bound: that worst,
#: not multiplied. Every other mode admits none.
RULE_A_SCATTER_PIXELS = {"bubble": 68, "oscilloscope": 52}
#: The scatter's spread per mode (checkpoint audit 7 M1): the largest group of touching scatter pixels a frame may hold.
#: Bubble: measured largest 15 on the 5.5 s replay's 2,430 steady pixels (1,908 with no scatter neighbour; most
#: neighbours of one pixel 6; 20261117_steady_residual_classes/steady_classification.json), times 1.5: 22 (17 on the
#: four 60 s takes with ties joined, checkpoint audit 8 M1). A solid block fails, and so do ties inside one: ties join
#: the groups they touch (the 17 Nov isolation clause this replaced was retired by the lead, 21 Nov).
RULE_A_SCATTER_GROUP = {"bubble": 22}
#: The scatter's density per mode (checkpoint audit 8 M1): the most scatter and tie pixels one 16 x 16 window may hold
#: (``pixel_tolerance.SCATTER_WINDOW``). Bubble: measured worst 17 on the four 60 s recorded takes (16, 17, 16 and 17;
#: fast_proof/20261120_m2_* and 20261121_m2_*, ties joined), times 1.5 rounded up: 26.
RULE_A_SCATTER_WINDOW: dict[str, int] = {"bubble": 26}
#: A mode judged by its frame statistics instead of the classes (``pixel_tolerance`` "Statistics"): mode -> (mean
#: absolute, mean signed, share 2 to 3 levels off, share past 3), its single-sampled form against Python's.
#: Waveform Ribbon: layer P's measured worst times 1.5 (two significant figures, rounded up), within the lead's
#: provisional bound (0.16, 0.10, 3 %, 0.6 %, 22 Nov), over 35,531 judged frames of every reaction mode (one full take
#: each, display and overscan for variants a and b, coverage windows from the other two takes, late-song windows
#: included; n5_4/20261122_p_*): worst mean 0.042 and signed 0.041 (human Group Wave input 3835), 2-3 levels 0.34 %
#: (ragdoll Group Wave window, input 66), past 3 0.48 % (human Group Wave input 1255), whose 1.5 times (0.72 %) the
#: provisional 0.6 % caps. 13 frames holding a saturated square (variant b, the Python renderer's own defect too) are
#: set aside, never admitted. Each planted control fails it on almost every frame (human Frozen Past windows, 1,158
#: frames): the ribbons half a pixel right 1,153, the fog x 1.03 1,146, the bloom x 1.03 1,155, the camera x 1.05 and
#: the bloom off 1,158 (n5_4/20261122_p_control_*). Its scene's geometry is
#: placed through the core's target clip (a 64-pixel bucket) where Python's viewport places it directly, so where a
#: ribbon edge runs along a row of pixel centres the whole row flips (P, ragdoll Frozen Past, input 997: 339 pixels past
#: 3 levels and 1,142 at 2 to 3 along one near-horizontal edge, no frame offset: Python's neighbouring frames differ by
#: 129,000), and its bloom and fog round one level apart over wide soft regions (groups of 3,097 one-level pixels).
RULE_A_STATISTICS: dict[str, tuple[float, float, float, float]] = {"waveform_ribbon": (0.063, 0.062, 0.0052, 0.006)}
#: A statistical mode's classes: counted and reported, never a reason.
_COUNTED = 10 ** 9


def composite_tolerance(mode: str | None = None):
    """The composite's tolerance (``RULE_A_*``) as the shared ``pixel_tolerance.Tolerance``; ``mode`` adds its D12
    scatter (``RULE_A_SCATTER_PIXELS``), or its statistical bound (``RULE_A_STATISTICS``)."""
    from tools import pixel_tolerance

    statistics = RULE_A_STATISTICS.get(mode)
    if statistics is not None:
        return pixel_tolerance.Tolerance(f"composite (rule a, {mode}, statistical)", masked_level=RULE_A_FILL_LEVEL,
                                         scatter_pixels=_COUNTED, tie_pixels=_COUNTED, flip_pixels=_COUNTED,
                                         tie_level=RULE_A_EDGE_LEVEL, edge_class=True,
                                         scatter_cluster_pixels=_COUNTED, scatter_window_pixels=_COUNTED,
                                         statistics=pixel_tolerance.FrameStatistics(*statistics))
    scatter = RULE_A_SCATTER_PIXELS.get(mode, 0)
    return pixel_tolerance.Tolerance(f"composite (rule a, {mode})" if scatter else "composite (rule a)",
                                     masked_level=RULE_A_FILL_LEVEL, scatter_pixels=scatter,
                                     tie_pixels=RULE_A_EDGE_PIXELS_PER_FRAME, tie_level=RULE_A_EDGE_LEVEL,
                                     edge_class=True, scatter_cluster_pixels=RULE_A_SCATTER_GROUP.get(mode),
                                     scatter_window_pixels=RULE_A_SCATTER_WINDOW.get(mode))


def rule_a_frame(native, python, mask, mode: str | None = None) -> dict:
    """One frame of rule (a): the native frame against the Python frame (same shape, the channels compared) under the
    composite's tolerance, ``mask`` the pixels the Python renderer draws translucent."""
    from tools import pixel_tolerance

    return pixel_tolerance.judge(native, python, composite_tolerance(mode), mask=mask)


def rule_a_verdict(frames, mode: str | None = None) -> dict:
    """Rule (a) over the per-frame verdicts of ``rule_a_frame`` (frames that are equal may be left out): pass, the
    bound and the worst figures."""
    from tools import pixel_tolerance

    summary = pixel_tolerance.summarise(frames)
    return {"bound": composite_tolerance(mode).bound(), **summary,
            "edge_pixels_worst_frame": summary["ties_worst_frame"]}


#: ``--surface-format``: the native item's surface texels for this run (None: the route's own choice).
NATIVE_SURFACE_FORMAT: str | None = None
#: ``--native-control``: a negative control on the native frames (``shift``: one level up on every colour channel).
NATIVE_CONTROL: str | None = None
#: ``--shader-control``: the native item draws this ``native_stream_player.SHADER_CONTROLS`` pack (``native_shader_control``).
NATIVE_SHADER_CONTROL: str | None = None
#: ``--stage-control``: the module's harness control of this name held on for the run (``stage_control``; ABI 32's
#: ``card_triangle``: the mode's v_uv passes over the full triangle again, the card quad's negative control).
NATIVE_STAGE_CONTROL: str | None = None
#: ``--unprimed``: the window is not rendered before the owner exists and the route is not prepared at attach (audit
#: N29 round 2, M3: the product's unprimed path, its first frame waiting on the window's edge), a reported case, not a
#: gate.
NATIVE_UNPRIMED = False
#: ``--api``: the graphics API the native frames are drawn on. "opengl": the owner's scene in the hidden display host
#: (``NativeSceneMirror``, the native core's host on this process's OpenGL); "vulkan": the native route in the module's own hidden host (``VulkanNativeSceneMirror``;
#: ``native_only`` runs only, at the card's own placement).
NATIVE_API = "opengl"


class NativeRouteRefused(RuntimeError):
    """The parity run's native route failed its setup (the core refused the program, the bind or the window's map)
    with the window's metrics in hand: the route holds it until an input changes, which a parity run's fixed window
    never does, so the native item draws nothing for the rest of the run. Raised at the next frame
    (``refused_setup``): before, the run went on and judged every frame of a faded-out card, which took until the
    900 s timeout (N5.5, a program past the core's 16 unread record fields)."""


def refused_setup(route) -> BaseException | None:
    """The setup failure ``route`` (a ``_ParityRoute``) holds now, or None: a failure after the window's metrics were
    read (a window not there yet is not one), still latched (one the route recovered from is not one)."""
    refused = getattr(route, "refused", None)
    failure = getattr(route, "_failure", None)
    if refused is None or failure is None or failure[1] != "setup":
        return None
    return refused


class _ParityRoute:
    """``NativeVisualizerRoute`` for the parity runs. A setup failure with the window's metrics in hand is kept
    (``refused``) for ``refused_setup``."""

    @staticmethod
    def make(core, content_host, mirror):
        from rendering.quick.visualizer.native_route import NativeVisualizerRoute

        class Route(NativeVisualizerRoute):
            refused: BaseException | None = None

            def _fail(self, inputs, exc, *, stage):
                from rendering.native.spectrum import WindowNotReady

                if stage == "setup" and inputs[1] is not None and not isinstance(exc, WindowNotReady):
                    self.refused = exc
                return super()._fail(inputs, exc, stage=stage)

        route = Route(core, content_host)
        # ``warm_all``: the core's own diagnostic warm-all policy (``diagnostic_warm_all``, the cost tool's) on each
        # generic content, so no input's draw is spent building pipelines (the Vulkan compare's hashes then no longer
        # follow the pipeline cache and load). Paired pixel comparisons and the Vulkan mirror select it.
        paired_pixels = (bool(getattr(mirror, "paired_pixels", False))
                         or bool(getattr(mirror, "warm_all", False))) and not NATIVE_UNPRIMED
        if NATIVE_SURFACE_FORMAT is not None or paired_pixels:
            if NATIVE_SURFACE_FORMAT is not None:
                route.surface_format = NATIVE_SURFACE_FORMAT  # the target-format measurement (round 5)

            def checking(make, *, generic=False):  # checked on each item the route creates
                def checked(parent):
                    item = make(parent)
                    if paired_pixels and generic:
                        install = weakref.WeakMethod(item.program)
                        target = weakref.ref(item)

                        def program(*args, **kwargs):
                            result = install()(*args, **kwargs)
                            # The generic content exists only after its first program is installed. Reapply when
                            # variants/modes reinstall a program, before their first material record is published.
                            target().diagnostic_warm_all(True)
                            return result

                        item.program = program
                    if NATIVE_SURFACE_FORMAT is not None:
                        item.composite.set(surface_format=NATIVE_SURFACE_FORMAT)
                        held = item.composite.state()["config"].get("surface_format", "rgba8")
                        if held != NATIVE_SURFACE_FORMAT:
                            raise RuntimeError(f"the module draws its surface as {held}: build round 5")
                    return item
                return staticmethod(checked)

            route._core = type("Core", (), {"spectrum": checking(core.spectrum), "mode": checking(core.mode, generic=True)})()
        return route


def route_trace(route, owner) -> dict:
    """What a drawn frame stands on (R-285 diagnostic, GUI thread, read after the owner's present and the draw): the
    logical revision and timestamp of the snapshot the route holds, the core's own draw count of its bound stream, the
    bound identity's activation and the worker identity the owner has bound (None in process)."""
    snapshot = getattr(route, "_snapshot", None)
    logical = getattr(snapshot, "logical", None)
    content = getattr(route, "_content", None)
    status = None
    try:
        status = None if content is None else content.composite.content_status()
    except Exception:
        status = None
    identity = getattr(route, "_identity", None)
    return {"revision": int(getattr(snapshot, "logical_revision", 0) or 0),
            "timestamp": None if logical is None else float(getattr(logical, "logical_timestamp", 0.0) or 0.0),
            "draws": None if status is None else int(status.draws),
            "activation": None if identity is None else int(getattr(identity, "activation_id", -1)),
            "worker_identity": getattr(owner, "_worker_identity", None) if owner is not None else None,
            "published": int(getattr(route, "published", 0) or 0),
            "warm": None if status is None else {
                key: getattr(status, key) for key in (
                    "binds", "drawn_bind", "draws", "failing", "warm_build", "build_units", "warm_done",
                    "warm_pending", "warm_records", "prime_unfinished", "prime_edges", "primed",
                    "prime_waits", "prime_fallbacks")}}


class NativeSceneMirror(SceneMirror):
    """``SceneMirror`` whose hidden production scene draws through a parity route (``_ParityRoute``: the product's
    ``NativeVisualizerRoute`` with its setup refusals kept, D10 point 4): the hidden host's own frame driver records
    its window and the route is attached to its Visualizer item, as ``QuickSceneController`` attaches the product's. The
    item's own update requests are the route's takes (``VisualizerRenderItem.update``)."""

    def __init__(self, core, *, keep_frames: bool = True, paired_pixels: bool = False) -> None:
        super().__init__()
        if not keep_frames:
            self.frames = _LastFrame()
        self.core = core
        # Diagnostic pixel preparation only. Native-only and timing probes retain product warm-up scheduling.
        self.paired_pixels = bool(paired_pixels)
        self.route = None
        self.native_frames = 0
        #: Called with (input, its record, its compressed frame) as each frame is drawn (``native_only``'s hashes).
        self.on_frame = None
        self.refusals: dict[str, int] = {}
        #: The owner this mirror draws for (set by the gate's run), read only for ``trace``.
        self.owner: Any = None
        #: Per frame, what the route held and the owner had bound when it was drawn (``route_trace``): the diagnostic
        #: of a first differing frame (R-285), kept beside the records and never in them.
        self.trace: list[dict] = []
        self._trace_edges: dict[str, dict] = {}
        self._trace_warming = False

    def _trace_edge(self, edge: str) -> None:
        if not self.paired_pixels:
            return
        if edge == "before_render":
            reading = route_trace(self.route, self.owner)
            warm = reading["warm"]
            self._trace_warming = warm is None or warm["binds"] <= 0 or warm["drawn_bind"] != warm["binds"]
            if self._trace_warming:
                self._trace_edges[edge] = reading
        elif self._trace_warming:
            self._trace_edges[edge] = route_trace(self.route, self.owner)

    @property
    def native_published(self) -> int:
        return 0 if self.route is None else self.route.published

    def attach(self, runtime: Any) -> None:
        # The hidden scene's item takes the parity route instead of the product's, once.
        with product_route_withheld():
            super().attach(runtime)
            hidden = self.host.scene
            # The hidden host's own frame driver records the window's surfaces (a second one attached here recorded no
            # frame in a measured run, 19 Dec: ``20261219_parity_mirror/mirror_probe.json``).
            item = hidden._ensure_visualizer_items()
        self.route = _ParityRoute.make(self.core, item.parentItem(), self)
        item.attach_native_route(self.route)
        if not NATIVE_UNPRIMED:
            # As the product: the route is prepared at attach (``attach_native_route``) and the window renders long
            # before a Visualizer activates, so the native item has read the window's framebuffer at its own
            # synchronisation (audit N29 L1, round 2 L1) by the first input. ``--unprimed`` runs without both.
            self.route.prepare()
            self.host.render()

    #: The longest the mirror waits for the core's job thread to finish priming a build's units (R-285), seconds.
    PRIME_WAIT_S = 60.0

    def _settle_first_draw(self) -> None:
        """The core primes a build's pipeline units on its job thread; the records after the build make the units that
        are primed and draw nothing until the last is made, so how many records the first draw of a bind waited
        depended on how far the job thread had got, and under load it fell at a different input on each path
        (R-285). No record can be had by rendering the same frame again (a record is a published frame), so the
        wait is for the priming itself: after each frame of a bind that has not drawn yet, the GUI thread runs its
        own event loop (sleeping in it, re-checking every 50 ms) until no unit is queued or priming (``prime_unfinished == 0``; the end of a prime asks for the
        next record through the item's queued update, which this loop delivers), and the next input's record then
        finds every unit primed, as an unloaded run does. A bind that has drawn, a failing or an absent stream waits
        for nothing; a prime that does not end raises, naming the stream."""
        from PySide6.QtCore import QEventLoop, QTimer

        route = self.route
        content = None if route is None else getattr(route, "_content", None)
        if content is None or getattr(route, "_identity", None) is None:
            return
        end = time.monotonic() + self.PRIME_WAIT_S
        while True:
            status = content.composite.content_status()
            if (status is None or status.failing or status.binds <= 0 or status.drawn_bind == status.binds
                    or status.prime_unfinished <= 0):
                return
            if time.monotonic() >= end:
                mode = content.composite.state().get("mode") or {}
                raise RuntimeError(
                    f"the core's job thread did not finish priming the bound {route._identity.mode_id} stream within "
                    f"{self.PRIME_WAIT_S:.0f} s: binds {status.binds}, drawn_bind {status.drawn_bind}, draws "
                    f"{status.draws}, warm_pending {status.warm_pending}, prime_unfinished {status.prime_unfinished}, "
                    f"last reason {mode.get('last_reason')!r}")
            # A local loop that sleeps until its timer: processEvents(WaitForMoreEvents, 50) returns at once on
            # Qt 6.12, so it spun a whole core (audit, 12 Dec).
            loop = QEventLoop()
            QTimer.singleShot(50, loop.quit)
            loop.exec()

    def frame(self, index: int) -> dict:
        self._trace_edges = {}
        if self.route is not None and self.route.identity is not None:
            self.native_frames += 1
        record = super().frame(index)
        reading = dict(self._trace_edges.get("after_wait") or route_trace(self.route, self.owner))
        if self._trace_edges:
            reading["edges"] = dict(self._trace_edges)
        self.trace.append(reading)
        refused = refused_setup(self.route)
        if refused is not None:
            raise NativeRouteRefused(f"input {index}: the native route's setup failed ({refused}); its item draws "
                                     "nothing until an input changes, so the run stops here") from refused
        if NATIVE_CONTROL == "shift" and not record.get("skipped"):
            # The method proof's control: every native frame one level up on its colour channels.
            import numpy

            shape, data = self.frames[len(self.frames) - 1]
            pixels = numpy.frombuffer(zlib.decompress(data), dtype=numpy.uint8).reshape(shape).copy()
            pixels[..., :3] = numpy.minimum(pixels[..., :3].astype(numpy.int16) + 1, 255).astype(numpy.uint8)
            raw = pixels.tobytes()
            self.frames.replace_last((shape, zlib.compress(raw, 1)))
            record = dict(record, hash=hashlib.sha256(raw).hexdigest())
        if self.on_frame is not None:
            self.on_frame(index, record, self.frames[len(self.frames) - 1])
        item = None if self.route is None else self.route.native_item
        if _PLACED["name"] in EXTRA_PLACEMENTS and item is not None:
            # The extra placements name each refusal the native item gave (a turned or odd card the core refuses
            # draws nothing, and the judge would only see the faded card).
            state = item.state()
            reason = state.get("last_refusal")
            if reason and reason not in self.refusals:
                print(f"[PARITY] native refusal at {_PLACED['name']}, input {index}: {reason}", flush=True)
            if reason:
                self.refusals[reason] = self.refusals.get(reason, 0) + 1
        return record

    def close(self) -> None:
        for reason, frames in self.refusals.items():
            print(f"[PARITY] native refusal at {_PLACED['name']}, read after {frames} frame(s): {reason}", flush=True)
        if self.host is not None and self.route is not None:
            self.route.close()
            self.host.render()                           # Qt deletes the node: the reader goes on its thread
        super().close()


#: The Vulkan mirror's backing scene (the content host lies in it, over black).
_VULKAN_SCENE_QML = b"""import QtQuick
Rectangle {
    color: "#000000"
}
"""
#: The process's module hidden host: {"host": (key, host)}, one at a time, kept across runs (``vulkan_process`` closes it).
_VULKAN_HOSTS: dict = {}


def _close_vulkan_host() -> None:
    held = _VULKAN_HOSTS.pop("host", None)
    if held is not None and not held[1].closed:
        held[1].frames(2)
        held[1].close()


def _vulkan_hidden_host(core, pixels: tuple[int, int], dpr: float):
    """The module's hidden host of ``pixels`` device pixels at ``dpr`` (made once and kept across the runs of a process,
    as the product keeps its one)."""
    key = (int(pixels[0]), int(pixels[1]), float(dpr))
    held = _VULKAN_HOSTS.get("host")
    if held is not None and held[0] == key and not held[1].closed:
        return held[1]
    _close_vulkan_host()
    host = core.hidden_host(key[0], key[1], dpr=key[2])
    _VULKAN_HOSTS["host"] = (key, host)
    return host


@contextlib.contextmanager
def vulkan_process(core):
    """The process's Vulkan instance for a run on Vulkan (the module's own, as ``native_stream_player`` makes it); the
    kept hidden host closes before the instance is destroyed."""
    instance = core.vulkan_instance(validation=False)
    if not instance.get("ok"):
        raise RuntimeError(f"the module's Vulkan instance was not created: {instance}")
    try:
        yield
    finally:
        _close_vulkan_host()
        core.destroy_vulkan_instance()


class _VulkanHost:
    """What ``VulkanNativeSceneMirror`` draws in, in the face ``SceneMirror`` reads of ``HiddenDisplayHost`` (``dpr``,
    ``pixels``, ``scene_offset``, ``render``, ``close``): the module's own hidden host with a backing scene whose content
    item lies where the product's scene puts the Visualizer's content host, and the production native route in it
    (``NativeVisualizerRoute``, the route the product draws on Vulkan). A frame is the route's syncs of the input
    followed by hidden frames until the record draws or the stream deliberately holds its target, read back whole."""

    def __init__(self, core, dpr: float) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickItem

        from rendering.quick.visualizer.native_capture import DrawWatch, hidden_window

        self.core = core
        self.dpr = float(dpr)
        self.scene_offset = (0.0, 0.0)
        self.pixels = (round(DISPLAY[0] * self.dpr), round(DISPLAY[1] * self.dpr))
        self.host = _vulkan_hidden_host(core, self.pixels, self.dpr)
        window = hidden_window(self.host)
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(_VULKAN_SCENE_QML, QUrl())
        self.root = self.component.create()
        if self.root is None:
            raise RuntimeError(f"the Vulkan mirror's scene did not load: {self.component.errorString()}")
        self.root.setParentItem(window.contentItem())
        self.root.setWidth(float(DISPLAY[0]))
        self.root.setHeight(float(DISPLAY[1]))
        self.content = QQuickItem(self.root)
        self.route: Any = None
        self.watch = DrawWatch()
        self.armed = False                         # the watch is armed for the frame the next ``render`` draws
        self.seen = 0                              # the route's published count at the last draw
        self.rejected = 0                          # published frames the core's admission rule turned away
        self.warming = 0                           # playing records spent creating pipelines
        self.retired = 0                           # published frames whose stream retired before the core drew them
        self.published_for: Any = None             # the stream identity of the last published frame
        self.rows: Any = None                      # the last frame, top-down RGBA, ``pixels`` in size

    def open_route(self, mirror) -> None:
        """The route in the content item, prepared as the product's is at attach, and the window rendered before any
        Visualizer activates (the OpenGL mirror's primed start)."""
        route = _ParityRoute.make(self.core, self.content, mirror)
        route.late_first_frame_fades = False       # a frame is shown as it is, never faded in for a late framebuffer
        request = getattr(route, "set_update_request", None)
        if request is not None:
            request(mirror._sync)                  # what the window's edges re-run, as the item's own update is
        route.prepare()
        self.route = route
        self._frames(2)

    def _frames(self, count: int) -> None:
        from PySide6.QtCore import QCoreApplication

        QCoreApplication.processEvents()
        self.host.frames(count)

    def place(self, presentation: Any) -> None:
        """The content item at the card the scene draws (``resolve_card_drawn_rect``: where the scene puts the loader)."""
        from widgets.spotify_visualizer.presentation_geometry import resolve_card_drawn_rect

        x, y, width, height = resolve_card_drawn_rect(presentation)
        self.content.setX(float(x))
        self.content.setY(float(y))
        self.content.setWidth(float(width))
        self.content.setHeight(float(height))

    def _rejected(self, route: Any) -> bool:
        """Whether the core's admission rule rejected a frame since the watch was armed."""
        from rendering.quick.visualizer.native_capture import _source_counts

        composite = route.trace_composite
        return composite is not None and composite is self.watch._composite \
            and _source_counts(composite)[1] > self.watch._rejected

    def _warmed(self, route: Any, composite: Any, before: Any) -> bool:
        """A fresh playing record that creates pipelines holds the target, even on its last unit.
        Only the next publication advances it (mode_content.cpp, warmAsksNextRecord)."""
        from rendering.quick.visualizer.native_capture import _source_counts

        if composite is None or composite is not route.trace_composite or composite is not self.watch._composite:
            return False
        after = composite.content_status()
        if after is None or after.failing or after.warm_done <= (before.warm_done if before else 0):
            return False
        snapshot = route._snapshot
        return (snapshot is not None and snapshot.logical.playing
                and _source_counts(composite)[0] > self.watch._accepted)

    def render(self) -> None:
        import numpy
        from PySide6.QtCore import QCoreApplication

        from rendering.quick.visualizer.native_capture import CAPTURE_FRAMES

        route = self.route
        if route.published != self.seen:
            # A frame was published since the last draw: hidden frames until the core drew the record of a frame it
            # accepted after the watch was armed (a retained older record drawing does not count).
            composite = route.trace_composite
            before = composite.content_status() if composite is not None else None
            frames = 0
            while True:
                QCoreApplication.processEvents()
                self.host.frames(1)
                if self.watch.drew(route):
                    break
                if route.failed:
                    raise RuntimeError("the native route failed (its failure is logged)")
                if route.identity != self.published_for:
                    # The stream the frame was published for retired in the same input (the owner's mode switch commits
                    # after the frame's sync): nothing draws that record, and the hidden frame shows what is held.
                    self.retired += 1
                    break
                if self._warmed(route, composite, before):
                    self.warming += 1
                    break
                self.core.wait_jobs_idle(2000)
                frames += 1
                if frames >= 2 and self._rejected(route):
                    # The core's admission rule turned the published frame away (a new stream's first frame, as at
                    # the mode switch): it draws nothing for it, and the hidden frame shows what the target holds.
                    self.rejected += 1
                    break
                if frames > CAPTURE_FRAMES:
                    raise RuntimeError(f"the native record did not draw within {CAPTURE_FRAMES} hidden frames")
        else:
            self._frames(1)                        # nothing new: the retained record, drawn again
        self.seen = route.published
        self.armed = False
        self.watch.armed = False
        frame = self.host.read()
        rows = numpy.frombuffer(frame.rgba, dtype=numpy.uint8).reshape(frame.height, frame.width, 4)
        if frame.y_up_in_framebuffer:
            rows = rows[::-1]
        self.rows = numpy.ascontiguousarray(rows[:self.pixels[1], :self.pixels[0]])

    def close(self) -> None:
        import shiboken6
        from PySide6.QtCore import QCoreApplication, QEvent

        route, self.route = self.route, None
        if route is not None:
            route.close()
        root, self.root = self.root, None
        self.content = None
        if root is not None and shiboken6.isValid(root):
            root.setParentItem(None)
            root.deleteLater()
        engine, self.engine = self.engine, None
        self.component = None
        if engine is not None:
            engine.deleteLater()
        if not self.host.closed:
            self.host.frames(1)                    # the route's nodes are released by one more host frame
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()


class VulkanNativeSceneMirror(NativeSceneMirror):
    """``NativeSceneMirror`` on Vulkan (``--api vulkan``): the owner's scene commands that decide what the Visualizer
    draws (the render source it binds, each presentation record, each present request, a retained-frame drop) drive the
    production ``NativeVisualizerRoute`` in the module's own hidden host (``_VulkanHost``), each as the item's own
    update does it (a route sync at once). The hidden production scene of the OpenGL mirror draws OpenGL only
    (``HiddenDisplayHost``), so this draws the native item over a plain backing: the Visualizer's content at the card's
    place, not the card's shell or the photograph under it. The frames' hashes are the native frames' own."""

    def __init__(self, core, *, keep_frames: bool = True) -> None:
        super().__init__(core, keep_frames=keep_frames)
        #: Every generic unit is warmed by the core's diagnostic policy before its first drawn input; the product's
        #: gradual warm-up (no startup burst) is untouched, and hashes only claim determinism, never timing.
        self.warm_all = True
        self._bridge: Any = None
        self._identity: Any = None
        self._presentation: Any = None
        self._opacity = 1.0

    def attach(self, runtime: Any) -> None:
        scene = runtime.scene_controller
        dpr = float(runtime.window.devicePixelRatio())
        _PLACED["dpr"] = dpr                      # the owner built next places its card on this grid (card_placement)
        if _PLACED["name"] != "display":
            raise ValueError(f"--api vulkan draws the card at the display placement, not {_PLACED['name']!r}")
        self._scene = scene
        self.host = _VulkanHost(self.core, dpr)
        self.host.open_route(self)
        self.route = self.host.route
        mirror = self
        handlers = {"set_visualizer_render_source": self._bind, "apply_visualizer_presentation": self._apply,
                    "request_visualizer_present": self._request, "drop_visualizer_retained_frame": self._drop}
        for name, handler in handlers.items():
            if not hasattr(scene, name):
                continue
            own = getattr(scene, name)
            self._saved[name] = own

            def call(*args, _own=own, _handler=handler, **kwargs):
                result = _own(*args, **kwargs)
                if mirror.host is not None:
                    _handler(*args, **kwargs)
                return result

            setattr(scene, name, call)

    def _sync(self) -> None:
        """The item's ``update`` on the native route: the route's take, at once. The watch is armed at the first sync
        after a draw, before anything is published (``DrawWatch.arm``)."""
        host = self.host
        if host is None or host.route is None:
            return
        if not host.armed:
            host.watch.arm(host.route)
            host.armed = True
        before = host.route.published
        host.route.sync(bridge=self._bridge, identity=self._identity, presentation=self._presentation,
                        authority=False, scene_opacity=self._opacity)
        if host.route.published != before:
            host.published_for = host.route.identity     # the stream the frame just published is for

    def _bind(self, bridge: Any, identity: Any) -> None:
        if bridge is self._bridge and identity == self._identity:
            return
        self._bridge, self._identity = bridge, identity
        self._sync()

    def _apply(self, presentation: Any, *, active: bool = True) -> None:
        del active
        self._note_presentation(presentation)
        opacity = max(0.0, min(1.0, float(presentation.scene_fade)))
        opacity_changed = opacity != self._opacity
        self._opacity = opacity
        if presentation == self._presentation:
            if opacity_changed:
                self._sync()
            return
        self._presentation = presentation
        self.host.place(presentation)
        self._sync()

    def _request(self) -> None:
        self._sync()

    def _drop(self) -> None:
        if self._identity is None:
            return
        self.route.drop()
        self._sync()

    def _read(self, region: tuple[int, int, int, int]):
        left, top, width, height = region
        return self.host.rows[top:top + height, left:left + width]

    def _drawing_mode(self) -> str | None:
        return None if self._identity is None else str(self._identity.mode_id)

    def close(self) -> None:
        for reason, frames in self.refusals.items():
            print(f"[PARITY] native refusal at {_PLACED['name']}, read after {frames} frame(s): {reason}", flush=True)
        host, self.host = self.host, None
        if host is None:
            return
        if host.warming:
            print(f"[PARITY] {host.warming} playing inputs warmed pipelines and held the target", flush=True)
        if host.rejected or host.retired:
            print(f"[PARITY] the core's admission rejected {host.rejected} published frame(s) and {host.retired} "
                  "retired with their stream before a draw (a mode switch); each shows what the target held", flush=True)
        for name, own in self._saved.items():
            setattr(self._scene, name, own)
        self._saved.clear()
        host.close()


def _pixels(run: dict, index: int):
    import numpy

    shape, data = run["frames"][index]
    return numpy.frombuffer(zlib.decompress(data), dtype=numpy.uint8).reshape(shape)


#: The module ``drawn_run`` draws with when its caller passes none (``default_core``), loaded once.
_DEFAULT_CORE: list = []


def default_core():
    """The native core of ``release/native_module`` (the one renderer: the hidden scene draws the Visualizer only
    through a route). Raises ``FileNotFoundError`` when the module is not built in this checkout."""
    if not _DEFAULT_CORE:
        from rendering.native import load
        from rendering.native.loader import MODULE_NAME

        module_dir = ROOT / "release" / "native_module"
        if not (module_dir / f"{MODULE_NAME}.pyd").is_file():
            raise FileNotFoundError(f"the native core is not built in {module_dir}")
        _DEFAULT_CORE.append(load(module_dir))
    return _DEFAULT_CORE[0]


def drawn_run(mode: str, script, *, worker: bool, supervisor: Any, namespace: int | None, settings: dict,
              lit: bool = True, core=None, paired_pixels: bool = False) -> dict:
    """``owner_worker_gate.identity_run`` with the owner's scene drawn through the parity route
    (``NativeSceneMirror``; ``core`` default ``default_core()``): its report plus ``frames`` and ``lit`` (empty when
    ``lit`` is False: a run whose lit share nobody reads). The hidden scene's own item draws nothing without a route
    (the Python renderer is gone), so a plain ``SceneMirror`` would compare the card's chrome alone. An in-process run
    stands in for the worker's drift arena (``in_process_drift_arena``), as ``run_native`` does; the worker opens its
    own. ``paired_pixels`` opts into generic diagnostic warm-all preparation for paired pixel comparisons only;
    ordinary calls and native-only probes retain product preparation."""
    from tools.visualizer_replay import owner_worker_gate as gate

    mirror = NativeSceneMirror(default_core() if core is None else core, paired_pixels=paired_pixels)
    mirror.measure_lit = bool(lit)
    with contextlib.ExitStack() as stack:
        if not worker:
            # Under the label namespace the run numbers its drift revisions in (the worker run's, for a comparison).
            stack.enter_context(in_process_drift_arena(namespace or 0))
        report = gate.identity_run(mode, script, worker=worker, supervisor=supervisor, namespace=namespace,
                                   settings=settings, scene_mirror=mirror)    # the gate closes the mirror
    report["lit"] = mirror.lit
    report["modes"] = mirror.modes
    report["frames"] = mirror.frames
    report["native_published"] = mirror.native_published
    report["trace"] = mirror.trace
    return report


#: Native draws accepted as not repeating byte for byte (the operator, 30 Nov; not a defect): Extruded Bubble's speckle
#: around its bright glints and drifting clusters. Its published payloads, warm schedule, records, draws and every
#: process counter of the core are equal run to run (gate 2's probes 2-5, evidence
#: native_core/one_renderer/20261130_gate2_cause), and the GPU's output differs as speckle clusters that the scene
#: carries on from there. From the first frame either run drew with such a mode, the pixels are reported and not judged
#: (``pair_difference``'s ``accepted``), as a multisampled run's are; regions and frame counts still are.
NONREPEATING_MODES = {"extruded_bubble": "the glint speckle (operator, 30 Nov)"}


def accepted_from(*runs: dict) -> int | None:
    """The first frame any of ``runs`` (``drawn_run``'s reports) drew with a mode of ``NONREPEATING_MODES``, else
    None."""
    indices = [index for run in runs for index, mode in enumerate(run.get("modes") or ())
               if mode in NONREPEATING_MODES]
    return min(indices) if indices else None


def pair_difference(a: dict, b: dict, accepted: int | None = None) -> dict:
    """Two drawn runs, frame for frame: the first differing input, how many inputs differ, the most pixels differing
    in one of them and the largest 8-bit level difference (``None`` / 0 when every frame is equal). ``accepted``: the
    frames from this index on (``accepted_from``) are sized under ``accepted`` and not counted in ``first`` or
    ``frames``; a region that differs there still clears ``regions_equal``."""
    import numpy

    records_a, records_b = a["pixels"], b["pixels"]
    differing = [index for index, (x, y) in enumerate(zip(records_a, records_b)) if x != y]
    judged = [index for index in differing if accepted is None or index < accepted]
    result = {"first": judged[0] if judged else (None if len(records_a) == len(records_b)
                                                 else min(len(records_a), len(records_b))),
              "frames": len(judged), "max_pixels": 0, "max_level": 0, "regions_equal": True}
    if accepted is not None:
        result["accepted"] = {"from": accepted, "frames": len(differing) - len(judged), "max_pixels": 0,
                              "max_level": 0, "why": sorted(set(NONREPEATING_MODES.values()))}
    for index in differing:
        sized = result if accepted is None or index < accepted else result["accepted"]
        if records_a[index]["region"] != records_b[index]["region"]:
            result["regions_equal"] = False
            continue
        if records_a[index]["hash"] == records_b[index]["hash"]:
            continue                                        # only the whole-display hash differs: counted, not sized
        delta = numpy.abs(_pixels(a, index).astype(numpy.int16) - _pixels(b, index)).max(axis=2)
        sized["max_pixels"] = max(sized["max_pixels"], int((delta > 0).sum()))
        sized["max_level"] = max(sized["max_level"], int(delta.max()))
    return result


def still_indices(script) -> tuple[int, ...]:
    """Three inputs of ``script`` to keep stills of: early in the run, just before the mode switch, the last."""
    inputs = sum(1 for kind, _value in script if kind == "input")
    switch_at = next(i for i, (kind, _v) in enumerate(script) if kind == "mode")
    switch = sum(1 for kind, _value in script[:switch_at] if kind == "input")
    return tuple(sorted({max(0, inputs // 5), max(0, switch - 5), inputs - 1}))


def rendered_parity(mode: str, variant: str, clip_frames, supervisor: Any, *, sampling: str = "single",
                    out: Path | None = None, controls: bool = True) -> dict:
    """The owner on the engine worker against the same owner in process, at ``variant``'s non-default settings and
    ``sampling``: logical digests and drawn pixels, frame for frame. ``out``: where the stills (and, on a
    difference, both paths' frames of the first differing input and their difference map) are written."""
    if sampling not in SAMPLINGS:
        raise ValueError(f"unknown sampling {sampling!r}")
    from tools.visualizer_replay.owner_worker_gate import PARTNER

    script = parity_script(clip_frames, mode)
    settings = section_settings(mode, variant)
    with contextlib.ExitStack() as stack:
        if sampling == "single":
            stack.enter_context(single_sample_scene_targets())
            # The native programs that read their tier's samples on the native side (Neon Lake, Sphere, Extruded
            # Spectrum) single-sampled too, for the mode and the mode its script switches to: a multisampled native
            # draw does not repeat byte for byte, so the in-process repeat itself differed (gate 2, 30 Nov).
            for drawn_mode in dict.fromkeys((mode, PARTNER.get(mode, "spectrum"))):
                stack.enter_context(native_single_sampled(drawn_mode))
        worker = drawn_run(mode, script, worker=True, supervisor=supervisor, namespace=None,
                           settings=settings, paired_pixels=True)
        # The lit share is read from the worker's run alone (``verdict``), so no other run measures it.
        in_process = drawn_run(mode, script, worker=False, supervisor=None, namespace=worker["namespace"],
                               settings=settings, paired_pixels=True, lit=False)
        accepted = accepted_from(worker, in_process)        # NONREPEATING_MODES: reported from there, not judged
        paths = pair_difference(worker, in_process, accepted)
        if paths["first"] is not None:
            # R-285: the revision each path drew and the worker identity bound at the first differing frame and the
            # two before it, for the failure's report.
            at = paths["first"]
            paths["trace"] = {name: run["trace"][max(0, at - 2):at + 1] for name, run
                              in (("worker", worker), ("in_process", in_process)) if "trace" in run}
            paths["trace_from"] = max(0, at - 2)
            print(f"[PARITY] {mode} first differing input {at}: trace from {paths['trace_from']}: "
                  f"{paths['trace']}", flush=True)
        digest_difference = next((i for i, (x, y) in enumerate(zip(worker["digests"], in_process["digests"]))
                                  if x != y), None)
        drawn = worker["pixels"]
        distinct = len({record["hash"] for record in drawn})
        lit = worker["lit"]
        verdict = {
            "mode": mode, "variant": variant, "sampling": sampling, "partner": worker["final_mode"],
            "inputs": worker["inputs"], "frames_drawn": [len(drawn), len(in_process["pixels"])],
            "frames_published": [len(worker["digests"]), len(in_process["digests"])],
            "paths": paths, "first_digest_difference": digest_difference, "distinct_frames": distinct,
            "lit_share_median": round(sorted(lit)[len(lit) // 2], 4) if lit else 0.0,
            "lit_share_max": round(max(lit), 4) if lit else 0.0, "stayed_on_worker": worker["on_worker"],
            "region": drawn[0]["region"] if drawn else None,
            "stored_mb": round(sum(len(data) for _shape, data in worker["frames"]) / 1e6, 1),
            "final_mode": [worker["final_mode"], in_process["final_mode"]],
            "series": hashlib.sha256("".join(record["hash"] for record in drawn).encode()).hexdigest(),
        }
        verdict["native_drew"] = [any((row.get("draws") or 0) > 0 for row in run["trace"])
                                  for run in (worker, in_process)]
        verdict["digests_identical"] = bool(worker["digests"] and digest_difference is None
                                            and len(worker["digests"]) == len(in_process["digests"]))
        verdict["meaningful"] = bool(distinct > len(drawn) // 4 and verdict["lit_share_max"] > 0.002)
        verdict["pixels_identical"] = bool(drawn and paths["first"] is None)
        pixels_ok = verdict["pixels_identical"]
        if controls or sampling == "product":
            repeat = drawn_run(mode, script, worker=False, supervisor=None, namespace=worker["namespace"],
                               settings=settings, paired_pixels=True, lit=False)
            verdict["repeat"] = pair_difference(in_process, repeat, accepted_from(in_process, repeat))
            verdict["reproducible"] = verdict["repeat"]["first"] is None
            del repeat
        if sampling == "single":
            if controls:
                nudged = drawn_run(mode, script, worker=False, supervisor=None, namespace=worker["namespace"],
                                   settings=section_settings(mode, variant, nudge=True), paired_pixels=True,
                                   lit=False)
                verdict["nudged_frames_changed"] = pair_difference(in_process, nudged)["frames"]
                del nudged
                verdict["controls_ok"] = bool(verdict["reproducible"] and verdict["nudged_frames_changed"] > 0)
        else:
            # A multisampled target does not repeat its own draw, and one repeat is one sample of that noise (a
            # 35-frame tail can repeat exactly and then differ by one pixel): the pixels are reported beside the same
            # path's repeat and not judged here. ``single`` is the exact gate.
            verdict["pixels_judged"] = False
            pixels_ok = bool(paths["regions_equal"] and verdict["frames_drawn"][0] == verdict["frames_drawn"][1])
        verdict["identical"] = bool(pixels_ok and verdict["digests_identical"] and verdict["stayed_on_worker"]
                                    and verdict["meaningful"] and all(verdict["native_drew"])
                                    and verdict["final_mode"][0] == verdict["final_mode"][1]
                                    and verdict.get("controls_ok", True))
        if out is not None:
            _write_stills(Path(out), f"{mode}_{variant}_{sampling}", script, worker, in_process, paths)
    return verdict


def native_drawn_run(mode: str, script, *, settings: dict, core, on_frame=None, draw_inputs: set | None = None,
                     keep_frames: bool = True) -> dict:
    """``drawn_run`` in process through the parity route (``NativeSceneMirror``).
    ``on_frame``: called as each frame is drawn (``NativeSceneMirror.on_frame``); ``draw_inputs``: only these inputs are
    drawn (``SceneMirror.draw_inputs``). ``keep_frames`` False: no frame is stored (a hash-only run, ``native_only``)."""
    from tools.visualizer_replay import owner_worker_gate as gate

    mirror = (VulkanNativeSceneMirror if NATIVE_API == "vulkan" else NativeSceneMirror)(core, keep_frames=keep_frames)
    mirror.measure_lit = False                      # no native run reads it
    mirror.draw_inputs = draw_inputs
    mirror.on_frame = on_frame
    report = gate.identity_run(mode, script, worker=False, supervisor=None, namespace=None, settings=settings,
                               scene_mirror=mirror)
    report["lit"] = mirror.lit
    report["modes"] = mirror.modes
    report["frames"] = mirror.frames
    report["native_frames"] = mirror.native_frames
    report["native_published"] = mirror.native_published
    report["outer_origin"] = mirror.first_outer_origin
    return report


def changed_runs(changed: list[int]) -> list[list[int]]:
    """The changed inputs as ``[first, last]`` runs of consecutive inputs: where in the take the change lies, in a few
    numbers (the before frames are hashes, so a pixel map of the change cannot be made from them)."""
    runs: list[list[int]] = []
    for index in changed:
        if runs and index == runs[-1][1] + 1:
            runs[-1][1] = index
        else:
            runs.append([index, index])
    return runs


def native_only(core, mode: str, suffix: str, settings: dict, clip_frames, out: Path, placement: str = "display", *,
                against: dict | None = None, windows: dict | None = None) -> dict:
    """Native before against native after (the guide's section 3, an optimisation): the native run, each frame's hash
    written to the run's progress file as it is drawn, against ``against`` (an accepted run's entry with
    ``native_hashes``) when given: no tolerance, every frame whose hash changed is listed, and a different frame count
    fails. ``windows``: a ``coverage_windows`` document; only its windows (with their warm-up) are drawn, the
    simulation ticks every input, and an input outside them is hashed None on both sides."""
    script = run_script(clip_frames, mode, suffix, settings)
    switch_at = next(i for i, (kind, _v) in enumerate(script) if kind == "mode")
    switch_input = sum(1 for kind, _value in script[:switch_at] if kind == "input")
    run = f"{mode}{suffix}" if placement == "display" else f"{mode}{suffix}@{placement}"
    progress = Path(out) / f"progress_{run.replace(':', '_').replace('=', '-').replace('@', '_at_')}.jsonl"
    Path(out).mkdir(parents=True, exist_ok=True)
    progress.write_text("", encoding="utf-8")
    baseline = None if against is None else list(against.get("native_hashes") or [])
    changed: list[int] = []
    draw_inputs = None
    if windows is not None:
        from tools.visualizer_replay.coverage_windows import window_inputs

        draw_inputs = window_inputs(windows)

    def hashed(index: int, record: dict, _frame) -> None:
        line = {"input": index, "hash": record["hash"]}
        if baseline is not None and (index >= len(baseline) or baseline[index] != record["hash"]):
            changed.append(index)
            line["changed"] = True
        with progress.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(line) + "\n")

    # On Vulkan the native frames are drawn as the product draws them (its tier's samples): its multisampled frames are
    # byte-reproducible there (the guide's section 3), so nothing is single-sampled for the run.
    with contextlib.ExitStack() as scope:
        if NATIVE_API != "vulkan":
            scope.enter_context(single_sample_scene_targets())
            scope.enter_context(native_single_sampled(mode))
        scope.enter_context(card_placement(placement))
        scope.enter_context(native_shader_control(mode, NATIVE_SHADER_CONTROL, Path(out)))
        native = native_drawn_run(mode, script, settings=settings, core=core, on_frame=hashed, keep_frames=False,
                                  draw_inputs=draw_inputs)
    hashes = [entry["hash"] for entry in native["pixels"]]
    verdict = {"mode": mode, "run": run, "placement": placement, "native_only": True, "inputs": native["inputs"],
               "switch_input": switch_input, "native_frames": native["native_frames"],
               "native_published": native["native_published"], "native_hashes": hashes,
               "region": native["pixels"][0]["region"] if native["pixels"] else None, "progress": str(progress),
               "frames_drawn": [None, len(hashes)],
               "outer_origin": native["outer_origin"]}
    if baseline is not None:
        half = switch_input // 2
        verdict["against"] = {"frames": [len(baseline), len(hashes)], "changed": changed,
                              "changed_runs": changed_runs(changed),
                              "changed_halves": {"first": sum(1 for i in changed if i < half),
                                                 "second": sum(1 for i in changed if half <= i < switch_input),
                                                 "switch": sum(1 for i in changed if i >= switch_input)}}
        verdict["identical"] = not changed and len(baseline) == len(hashes)
        verdict["pass"] = verdict["identical"] and verdict["native_published"] > 0
    else:
        # Nothing was compared (audit 9 L3): never a pass or an identity, only the hashes for a later baseline.
        verdict["identical"] = verdict["pass"] = None
        verdict["compared"] = "nothing compared (no --against)"
    return verdict


#: ``--shader-control`` for a mode whose fragment packs are made per pass from texts in memory (Neon Lake's,
#: ``shockwave_grid_shaders.shader_files``): name -> (the line, which every fragment text holds exactly once, and its
#: replacement). ``level_surface``: the lake surface's colour at 99 % (a change of a level or so on every lit water pixel).
PACK_CONTROLS = {"shockwave_grid": {"level_surface": (
    "    FragColor=vec4(min(premult/max(alpha,1e-4),vec3(1.0)),alpha*distanceFade);\n",
    "    FragColor=vec4(min(premult/max(alpha,1e-4),vec3(1.0))*0.99,alpha*distanceFade);\n")}}


@contextlib.contextmanager
def _pack_control(mode: str, line: str, replacement: str, out: Path):
    """The mode's fragment packs holding ``line`` baked with ``replacement`` instead, each when the program first asks
    for it (``shockwave_grid_shaders.pack``)."""
    import probe_rings

    from rendering.native import shockwave_grid_shaders as shaders

    if mode != "shockwave_grid":
        raise ValueError(f"no pack control for {mode!r}")
    texts = {source: text for source, text in shaders.shader_files().items()
             if source.endswith(".frag") and text.count(line) == 1}
    if not texts:
        raise RuntimeError("the pack control's line is in no fragment text exactly once")
    original, baked = shaders.pack, {}

    def control(source: str) -> bytes:
        if source not in texts:
            return original(source)
        if source not in baked:
            baked[source] = probe_rings.bake(texts[source].replace(line, replacement), source,
                                             Path(out) / "work" / "control_packs")
        return baked[source]

    shaders.pack = control
    try:
        yield
    finally:
        shaders.pack = original


@contextlib.contextmanager
def native_shader_control(mode: str, name: str | None, out: Path):
    """The native item draws ``mode``'s pack baked with one line changed (``native_stream_player.SHADER_CONTROLS``):
    the route's ``mode_fragment_pack`` is the control's for ``mode`` while this holds (with ``--against``, the run
    must differ from the accepted one)."""
    if name is None:
        yield
        return
    harness = str(ROOT / "native" / "core" / "python")
    if harness not in sys.path:
        sys.path.insert(0, harness)
    pack_control = PACK_CONTROLS.get(mode, {}).get(name)
    if pack_control is not None:
        with _pack_control(mode, *pack_control, Path(out)):
            yield
        return
    from rendering.native import program_values
    from tools.visualizer_replay import native_stream_player
    from widgets.spotify_visualizer import shaders

    import probe_rings                                     # native/core/python (native_stream_player's path)

    filename, line, replacement = native_stream_player.SHADER_CONTROLS[mode][name]
    text = (Path(shaders.__file__).resolve().parent / filename).read_text(encoding="utf-8")
    if text.count(line) != 1:
        raise RuntimeError(f"{filename}: the shader control's line is not found exactly once")
    pack = probe_rings.bake(text.replace(line, replacement), filename, Path(out) / "work" / "control_packs")
    original = program_values.mode_fragment_pack
    program_values.mode_fragment_pack = lambda mode_id: pack if mode_id == mode else original(mode_id)
    try:
        yield
    finally:
        program_values.mode_fragment_pack = original


def harness_registration(mode: str):
    """A context manager under which the route draws ``mode`` for the run: ``native_record_identity.MODES[mode].
    register`` for a port the product's route does not draw yet (its registration is the port's last step, after P, T
    and C), else nothing."""
    from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS

    if mode in NATIVE_MODE_IDS:
        return contextlib.nullcontext()
    from tools.visualizer_replay import native_record_identity

    spec = native_record_identity.MODES.get(mode)
    register = None if spec is None else spec.register
    return contextlib.nullcontext() if register is None else register()


def _largest_geometry_bank() -> int:
    """The D3 bank bytes no admitted activation exceeds (``frame_capacity.geometry_bank_bytes`` at every family's
    canonical maximum): a bank larger than a session's own changes no byte the core reads."""
    from core.constants.extruded_bubble_world import SNOW_FULL, SPECKS_FULL
    from widgets.spotify_visualizer.extruded_bubble_drift_log import CHAIN_GEOMETRY_BYTES, CLOUD_GEOMETRY_BYTES
    from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAIN_PATHS

    largest = max(CHAIN_PATHS * CHAIN_GEOMETRY_BYTES, max(SNOW_FULL, SPECKS_FULL) * CLOUD_GEOMETRY_BYTES)
    return (largest + 15) // 16 * 16


#: The in-process drift arena's writer key namespace (odd and non-zero, as ``GeometryArenaWriter`` draws its own).
IN_PROCESS_WRITER_NAMESPACE = 0x5E5D_0001


@contextlib.contextmanager
def product_route_withheld():
    """While a harness builds its scene: the scene controller attaches the product's route to every Visualizer item of
    a window the process's core hosts (on either API since the one renderer); a harness that draws through its own
    route (the parity route, layer L's recording route) withholds it, so its item takes that route instead, once."""
    from rendering.quick.visualizer import native_route as route_module

    product_attach = route_module.attach_native_route
    route_module.attach_native_route = lambda _item, _content_host: None
    try:
        yield
    finally:
        route_module.attach_native_route = product_attach


@contextlib.contextmanager
def in_process_drift_arena(label_namespace: int = 0):
    """The engine worker's D3 side, in process (N5.6): the owner replay runs without a worker, so no session opened
    Extruded Bubble's geometry arena and the route names no drift family (``DriftStream.project``: every family absent,
    the drift held). For the run the harness stands in for the worker: the session's arena opened under the run's
    label namespace (0 in process; the worker run's own when an in-process run numbers its revisions as that run did,
    ``owner_worker_gate.identity_run``'s ``namespace``) as ``engine_worker_link.configure`` opens it, and each logical
    frame's new keys written by the
    worker's own ``GeometryArenaWriter`` before the route projects that frame (as ``PacketMailbox.publish`` writes them
    before the slot), the previous frame counted consumed (the in-process route takes every frame it projects).

    The writer's key namespace is the fixed ``IN_PROCESS_WRITER_NAMESPACE``, not a fresh random one: the record carries
    it in every geometry key, so two runs of one take (a coverage window against the continuous run, layer L's runs)
    hold the same record bytes only under one namespace. The route's shared projector (``schema.DRIFT``) forgets its
    streams when the arena opens and closes, as a replacement worker's new namespace makes it: another run in the same
    process starts its epochs and serials again under the same namespace."""
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from core.visualizer_engine import geometry_arena as ga
    from widgets.spotify_visualizer.extruded_bubble_drift_log import FAMILIES

    owner = schema.open_stream_arena(int(label_namespace), _largest_geometry_bank())
    try:
        writer = ga.GeometryArenaWriter(owner.name, families=FAMILIES)
        try:
            writer.namespace = IN_PROCESS_WRITER_NAMESPACE
            ga._WRITER_NAMESPACE.pack_into(writer._memory.buf, ga._WRITER_NAMESPACE_AT, writer.namespace)
            schema.DRIFT._projectors = {}
            project = schema.DriftStream.project
            sequence = [0]

            def projecting(self, logical):
                writer.before_publish(logical, sequence[0])
                sequence[0] += 1
                writer.published(sequence[0])
                return project(self, logical)

            schema.DriftStream.project = projecting
            try:
                yield writer
            finally:
                schema.DriftStream.project = project
                schema.DRIFT._projectors = {}
        finally:
            writer.close()
    finally:
        schema.close_stream_arena(owner)


def run_native(out: Path, **kwargs) -> dict:
    """``_run_native`` with ``mode`` registered on the route for the run (``harness_registration``); Extruded Bubble's
    drift geometry through the in-process arena (``in_process_drift_arena``), a fresh one for each run: a second run
    (the overscan placement, another variant) replays the take's drift from its first step, which the previous run's
    projector, writer and banks would refuse ("drift serial went backwards") or hold."""
    mode = kwargs.get("mode", "spectrum")
    if mode == "extruded_bubble":
        kwargs.setdefault("run_context", in_process_drift_arena)
    with harness_registration(mode):
        return _run_native(out, **kwargs)


def _run_native(out: Path, *, module_dir: Path, offers: bool, seconds: float = 5.5, only: tuple[str, ...] = (),
                against: Path | None = None, placements: tuple[str, ...] = PLACEMENTS, mode: str = "spectrum",
                recording: str | None = None, windows: dict | None = None, run_context=None) -> dict:
    """``native_only`` over ``mode``'s widened run set (``conventions_identity.mode_runs``; a mode of the route's
    ``NATIVE_MODE_IDS``) at the rig's own placement, and ``OVERSCAN_RUNS`` again at each other placement of
    ``placements`` (keyed ``run@placement``); the report. ``against``: an accepted report whose runs' native hashes
    each run is compared with (``against_baseline`` over the report). ``run_context``: a context manager factory
    entered around each run."""
    baseline = json.loads(Path(against).read_text(encoding="utf-8")) if against is not None else None
    import tools.expanded_visualizer_evidence as evidence
    from rendering.native import load
    from tools import conventions_identity
    from widgets.spotify_visualizer import engine_worker_link

    core = load(module_dir)
    if NATIVE_STAGE_CONTROL is not None and not core.module.stage_control(NATIVE_STAGE_CONTROL, True):
        raise ValueError(f"the module has no harness control {NATIVE_STAGE_CONTROL!r}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # ``recording``: the first ``seconds`` of one of the operator's recorded takes (logs/visualizer_recordings, read
    # only) instead of the shipped Studio clip's opening.
    clip = evidence.load_recording(recording, seconds) if recording else evidence.shipped_clip(seconds)
    from rendering.quick.visualizer.native_route import NATIVE_MODE_IDS

    if mode not in NATIVE_MODE_IDS:
        raise ValueError(f"the native route draws {sorted(NATIVE_MODE_IDS)}, not {mode!r}")
    report: dict = {"mode": mode, "offers": offers, "seconds": seconds, "display": list(DISPLAY), "clip": clip.name,
                    "clip_frames": len(clip.frames), "native_only": True, "api": NATIVE_API,
                    "stage_control": NATIVE_STAGE_CONTROL, "shader_control": NATIVE_SHADER_CONTROL, "results": {}}
    started = time.perf_counter()
    runs = conventions_identity.mode_runs(mode, offers)
    planned = _placed_runs(mode, runs, placements, only)
    run_scope = contextlib.ExitStack()
    process_scope = contextlib.ExitStack()
    if NATIVE_API == "vulkan":
        process_scope.enter_context(vulkan_process(core))
    try:
        for key, suffix, settings, placement in planned:
            run_scope.close()                  # the previous run's context (its drift arena) ends before this one's
            if run_context is not None:
                run_scope.enter_context(run_context())
            engine_worker_link.reset_run_state_for_testing()
            entry = None if baseline is None else (baseline.get("results") or {}).get(key)
            if baseline is not None and entry is None:
                raise ValueError(f"the baseline {against} has no run {key!r}")
            verdict = native_only(core, mode, suffix, settings, clip.frames, out, placement=placement,
                                  against=entry, windows=windows)
            report["results"][key] = verdict
            changed = verdict.get("against", {}).get("changed")
            print(f"[NATIVE ONLY] {key:40s} {len(verdict['native_hashes'])} frames, native "
                  f"{verdict['native_published']} published; "
                  + ("no baseline" if changed is None else
                     f"{len(changed)} frames changed {verdict['against']['changed_halves']} "
                     f"(first {changed[:10]}): {'IDENTICAL' if verdict['identical'] else 'CHANGED'}"), flush=True)
    finally:
        run_scope.close()
        process_scope.close()
        report["elapsed_s"] = round(time.perf_counter() - started, 1)
        report["identical"] = bool(report["results"]) and all(v["identical"] for v in report["results"].values())
        report["pass"] = bool(report["results"]) and all(v["pass"] for v in report["results"].values())
        if report["results"] and all(v.get("identical") is None for v in report["results"].values()):
            # A native-only run with no baseline compared nothing (audit 9 L3).
            report["identical"] = report["pass"] = None
            report["compared"] = "nothing compared (no --against)"
            print("[NATIVE ONLY] nothing compared (no --against): the hashes are kept for a later baseline", flush=True)
        if baseline is not None:
            report["against"] = {"baseline": str(against), **against_baseline(baseline, report)}
            for key, entry in report["against"]["runs"].items():
                print(f"[AGAINST] {key:40s} {'SAME' if entry['same'] else 'DIFFERENT ' + json.dumps(entry)}", flush=True)
            print(f"[AGAINST] {'SAME AS THE BASELINE' if report['against']['same'] else 'NOT THE BASELINE'}: {against}",
                  flush=True)
        (out / "native_render_parity.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


#: What a report of the retired rule (a) shares with an accepted one, run by run, when the native frames are
#: bit-identical to that run's (an accepted report of that time keeps its differences rows).
BASELINE_KEYS = ("frames_drawn", "native_frames", "differing_inputs", "differing_pixels_total", "max_level",
                 "differences")


def against_baseline(baseline: dict, report: dict) -> dict:
    """``report`` (``run_native``'s) against an accepted ``baseline`` report: per run, what differs (a run on one side
    only differs). Where both keep frame hashes, the native frames' hashes decide (``native_hashes``; whether an older
    report's Python frames moved is reported beside, ``python_same``): ``same`` is bit-identical native frames. Else
    only the keys of ``BASELINE_KEYS`` are compared, which proves equal difference rows, never equal frames (audit N29
    round 2, L8): such a run is ``difference_identical`` at best and never ``same``. ``same``: every run of both
    compared by hashes, nothing differing; ``difference_identical``: every run's differences equal, by either."""
    old, new = dict(baseline.get("results") or {}), dict(report.get("results") or {})
    runs: dict = {}
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        if a is None or b is None:
            runs[key] = {"same": False, "only_in": "this run" if a is None else "the baseline"}
            continue
        if "native_hashes" in a and "native_hashes" in b:
            changed = [i for i, (x, y) in enumerate(zip(a["native_hashes"], b["native_hashes"])) if x != y]
            if len(a["native_hashes"]) != len(b["native_hashes"]):
                changed.append("count")
            runs[key] = {"same": not changed, "by": "native_hashes", "native_changed": changed[:40],
                         "python_same": a.get("python_hashes") == b.get("python_hashes"),
                         "max_level": b.get("max_level"), "native_frames": b.get("native_frames")}
            continue
        differing = [name for name in BASELINE_KEYS
                     if name not in a or name not in b or json.loads(json.dumps(a[name])) != json.loads(json.dumps(b[name]))]
        runs[key] = {"same": False, "difference_identical": not differing, "by": "differences",
                     "differing": differing, "max_level": b.get("max_level"), "native_frames": b.get("native_frames")}
    return {"same": bool(runs) and all(entry["same"] for entry in runs.values()),
            "difference_identical": bool(runs) and all(entry.get("difference_identical", entry["same"])
                                                        for entry in runs.values()),
            "runs": runs}


def _write_stills(out: Path, name: str, script, worker: dict, in_process: dict, paths: dict) -> None:
    """One sheet per run: three of the worker path's frames side by side (half size). When the paths differ, both
    paths' frames of the first differing input and an amplified difference map as well."""
    import numpy
    from PIL import Image

    out.mkdir(parents=True, exist_ok=True)
    kept = [_pixels(worker, index) for index in still_indices(script) if index < len(worker["frames"])]
    if kept:
        height = max(frame.shape[0] for frame in kept)
        width = sum(frame.shape[1] for frame in kept)
        sheet = numpy.zeros((height, width, 3), dtype=numpy.uint8)
        x = 0
        for frame in kept:
            sheet[:frame.shape[0], x:x + frame.shape[1]] = frame[..., :3]
            x += frame.shape[1]
        Image.fromarray(sheet, "RGB").resize((max(1, width // 2), max(1, height // 2)), Image.LANCZOS).save(
            out / f"{name}.png")
    first = paths["first"]
    if first is not None and first < min(len(worker["frames"]), len(in_process["frames"])):
        a, b = _pixels(worker, first), _pixels(in_process, first)
        Image.fromarray(a[..., :3], "RGB").save(out / f"{name}_{first}_worker.png")
        Image.fromarray(b[..., :3], "RGB").save(out / f"{name}_{first}_in_process.png")
        if a.shape == b.shape:
            delta = numpy.abs(a[..., :3].astype(numpy.int16) - b[..., :3])
            Image.fromarray(numpy.clip(delta * 64, 0, 255).astype(numpy.uint8), "RGB").save(
                out / f"{name}_{first}_difference_x64.png")


def run(out: Path, *, modes=None, variants=("a", "b"), samplings=SAMPLINGS, seconds: float = 5.5,
        controls: bool = True) -> dict:
    """Every chosen mode, variant and sampling through ``rendered_parity`` on one real engine worker; the report."""
    import tools.expanded_visualizer_evidence as evidence
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import WorkerType
    from core.visualizer_engine.engine_worker import visualizer_worker_main
    from tools.visualizer_replay import owner_worker_gate as gate
    from widgets.spotify_visualizer import engine_worker_link

    chosen = list(modes or gate.modes())
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    from rendering.quick.bootstrap import active_quick_backend

    report: dict = {"modes": chosen, "variants": list(variants), "samplings": list(samplings), "seconds": seconds,
                    "display": list(DISPLAY), "graphics_api": active_quick_backend().qt_graphics_api, "results": {}}
    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, visualizer_worker_main)
    started = time.perf_counter()
    try:
        if not supervisor.start(WorkerType.VISUALIZER):
            raise RuntimeError("the engine worker did not start")
        clip = evidence.shipped_clip(seconds)
        report["clip"] = clip.name
        for mode in chosen:
            for variant in variants:
                for sampling in samplings:
                    engine_worker_link.reset_run_state_for_testing()
                    verdict = rendered_parity(mode, variant, clip.frames, supervisor, sampling=sampling, out=out,
                                              controls=controls)
                    report["results"][f"{mode}:{variant}:{sampling}"] = verdict
                    paths, repeat = verdict["paths"], verdict.get("repeat")
                    noise = "" if repeat is None else (f" repeat {repeat['frames']} frames/{repeat['max_pixels']} px/"
                                                       f"{repeat['max_level']} levels;")
                    print(f"[RENDERED] {mode:18s} {variant} {sampling:7s} -> {verdict['partner']:18s} "
                          f"{verdict['frames_drawn'][0]} frames ({verdict['distinct_frames']} distinct, lit "
                          f"{verdict['lit_share_median']}); paths {paths['frames']} frames/{paths['max_pixels']} px/"
                          f"{paths['max_level']} levels;{noise} "
                          f"{'OK' if verdict['identical'] else 'DIFFERENT: ' + json.dumps(verdict)}", flush=True)
    finally:
        supervisor.shutdown()
        report["elapsed_s"] = round(time.perf_counter() - started, 1)
        report["identical"] = bool(report["results"]) and all(v["identical"] for v in report["results"].values())
        (out / "owner_render_parity.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def vulkan_refusal(args) -> str | None:
    """Why ``--api vulkan`` cannot run ``args`` (None when it can, and always for OpenGL): Vulkan draws the native
    frames through the production route in the module's own hidden host (``VulkanNativeSceneMirror``), and the card
    stands at the display placement."""
    if args.api != "vulkan":
        return None
    if (args.native or args.native_only) and any(name != "display" for name in args.placements):
        return "--api vulkan draws the native compare's card at the display placement only (--placements display)"
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    parser.add_argument("--modes", nargs="*")
    parser.add_argument("--variants", nargs="*", default=["a", "b"], choices=sorted(VARIANTS))
    parser.add_argument("--sampling", nargs="*", default=list(SAMPLINGS), choices=SAMPLINGS)
    parser.add_argument("--seconds", type=float, default=5.5)
    parser.add_argument("--skip-controls", action="store_true")
    parser.add_argument("--native", action="store_true",
                        help="the widened run set drawn through the native route in process, single-sampled, each "
                             "frame's hash written as it is drawn (needs --module-dir); with --against, compared")
    parser.add_argument("--module-dir", type=Path, default=Path("release/native_module"))
    parser.add_argument("--offers", action="store_true",
                        help="with --native: the widened run set (both variants and every Choice offer)")
    parser.add_argument("--runs", nargs="*", default=(),
                        help="explicit run keys (<mode>[:...]); append @overscan to request any run at that placement")
    parser.add_argument("--mode", default="spectrum",
                        help="with --native: the native mode drawn (one of the route's NATIVE_MODE_IDS)")
    parser.add_argument("--surface-format", choices=("rgba8", "rgba16f"), default=None,
                        help="with --native: the native item's surface texels (default: the route's own)")
    parser.add_argument("--unprimed", action="store_true",
                        help="with --native: no render before the owner exists and no route prepare at attach (the "
                             "product's unprimed path, N29 round 2 M3; reported, not a gate)")
    parser.add_argument("--placements", nargs="+", default=None, choices=PLACEMENTS + EXTRA_PLACEMENTS,
                        help="with --native: the card's placements (display: the rig's own; overscan: Display 1's R-63 "
                             "window with the card's origin half a device pixel off the grid, variants a and b; named "
                             "only: odd, an odd-sided card at overscan, and turned1-3, that card turned; "
                             "EXTRA_PLACEMENTS). Default: display and overscan; the native compare with --api vulkan "
                             "(its default), display only")
    parser.add_argument("--against", type=Path, default=None,
                        help="with --native: an accepted native_render_parity.json; the run passes when every run's "
                             "native frames are bit-identical to it")
    parser.add_argument("--recording", default=None,
                        help="with --native: one of the operator's recorded takes (logs/visualizer_recordings/<name>"
                             ".jsonl, its first --seconds) instead of the shipped Studio clip")
    parser.add_argument("--native-only", action="store_true",
                        help="the same as --native (kept for older recipes: every --native run is native only)")
    parser.add_argument("--windows", type=Path, default=None,
                        help="with --native: a coverage_windows.json; the native run draws only its windows (with "
                             "their warm-up), the simulation ticks every input, each window reported with its position")
    parser.add_argument("--native-control", choices=("shift",), default=None,
                        help="with --native: a negative control on the native frames (shift: one level up); with "
                             "--against, every frame must change")
    parser.add_argument("--shader-control", default=None,
                        help="with --native: the native item draws a shader control (native_stream_player's "
                             "SHADER_CONTROLS, e.g. ulp_ring); with --against, the run must change")
    parser.add_argument("--stage-control", default=None,
                        help="with --native: the module's harness control of this name held on for the run "
                             "(stage_control; card_triangle: the full triangle instead of the card's quad, ABI 32)")
    parser.add_argument("--api", choices=("opengl", "vulkan"),
                        help="the graphics API the frames are drawn on (default vulkan). The worker comparison draws "
                             "in the process's own host on it. With --native: vulkan (default): the native-only "
                             "compare (--native --native-only [--against]) through the production native route in the "
                             "module's own hidden host, as the product draws it (its samples); no Python reference, "
                             "display placement only")
    parser.add_argument("--lens-shift", nargs=2, type=float, default=None, metavar=("X", "Y"),
                        help="extruded_bubble: the shafts' and backdrop's lens shift the route draws at (the owner's "
                             "LENS_SHIFT, zero in the product; N5.6's odd-target bullet)")
    args = parser.parse_args(argv)
    if args.api is None:
        # Only the native compare has an API choice. The worker comparison uses the GL owner scene.
        args.api = "vulkan"
    if args.placements is None:
        args.placements = ["display"] if args.api == "vulkan" else list(PLACEMENTS)
    refused = vulkan_refusal(args)
    if refused is not None:
        parser.error(refused)
    # The stills (contact sheets, difference maps) and the report are written into owner scratch and published to
    # ``--out`` by the evidence publisher (``tools/evidence_media.py``); stills stay PNG, lossless.
    evidence_media.redirect_output(args, "out", "owner_render_parity")
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    from rendering.quick.bootstrap import configure_quick_graphics

    native_compare = bool(args.native or args.native_only)
    if native_compare or args.api == "opengl":
        configure_quick_graphics(backend="opengl", reason="owner-render-parity")  # the native compare's process
    else:
        configure_quick_graphics(reason="owner-render-parity")        # the worker comparison: the product's default API
    if native_compare and args.api == "vulkan":
        # Qt Quick's API is the process's: the module's hidden host renders on Vulkan (its own device), while the
        # owner's unshown scene is never rendered and the bootstrap's backend stays the OpenGL one the owner replay
        # builds its scene on (nothing there draws a native route).
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
    from PySide6.QtWidgets import QApplication

    app = QApplication(["owner-render-parity"])
    if not native_compare and args.api != "opengl":
        from tools.tool_backend import start_tool_backend

        start_tool_backend()
    if args.lens_shift is not None:
        from rendering.quick.visualizer.implementations import extruded_bubble as eb_owner

        eb_owner.LENS_SHIFT = (float(args.lens_shift[0]), float(args.lens_shift[1]))
    try:
        if args.native or args.native_only:
            global NATIVE_SURFACE_FORMAT, NATIVE_UNPRIMED, NATIVE_CONTROL, NATIVE_SHADER_CONTROL
            global NATIVE_STAGE_CONTROL, NATIVE_API
            NATIVE_API = args.api
            NATIVE_SHADER_CONTROL = args.shader_control
            NATIVE_STAGE_CONTROL = args.stage_control
            NATIVE_CONTROL = args.native_control
            NATIVE_SURFACE_FORMAT = args.surface_format
            NATIVE_UNPRIMED = bool(args.unprimed)
            report = run_native(args.out, module_dir=args.module_dir.resolve(), offers=args.offers,
                                seconds=args.seconds, only=tuple(args.runs),
                                against=None if args.against is None else args.against.resolve(),
                                placements=tuple(args.placements), mode=args.mode, recording=args.recording,
                                windows=None if args.windows is None else json.loads(
                                    args.windows.read_text(encoding="utf-8")))
        else:
            report = run(args.out, modes=args.modes, variants=tuple(args.variants), samplings=tuple(args.sampling),
                         seconds=args.seconds, controls=not args.skip_controls)
    except BaseException:
        evidence_media.finish(1)                # a run that broke: its scratch is kept and its path printed
        raise
    del app
    # A run that finished is published whatever its verdict: the frames of a difference are the evidence.
    evidence_media.finish(0)
    if "against" in report:
        return 0 if report["against"]["same"] else 1
    if "pass" in report:                                  # --native: nothing compared without --against
        if report["pass"] is None:
            return 0                                      # nothing compared: neither a pass nor a failure
        return 0 if report["pass"] else 1
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
