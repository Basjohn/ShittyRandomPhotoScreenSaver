"""Layer L of the fast long-clip proof (``Docs/Guides/Native_Parity_And_Timing_Proof.md``, section 1): per frame, does
the native path receive exactly what the Python renderer uses? CPU only, nothing is drawn.

    python tools/visualizer_replay/native_record_identity.py --mode bubble --recording <take> --seconds 60
        --out .artifacts/evidence/native_core/fast_proof/<YYYYMMDD>_<label>/ [--variant a|b]
        [--module-dir release/native_module] [--control ulp@<input> | drop@<input>]

One production owner (``owner_worker_gate.identity_run``, in process, the parity script of ``owner_render_parity``) is
ticked once over the take. Both paths read the same ticks:

- **The native path** is the product's own ``NativeVisualizerRoute``, attached to the owner's own unshown
  ``VisualizerRenderItem`` as ``QuickSceneController`` attaches it on Vulkan, so every take, record, settings change and
  card is the route's. Its core is a recording stand-in (no GPU): what reaches the core is the payload the route
  publishes (the core admits it by the slot flags, ``native/core/src/stream_source.cpp``'s rule), the settings and card
  it delivers and the target sizes it sends.
- **The Python path** is the mode's real Python renderer drawing the frame the Python node would draw (its admission
  ``render_contract.snapshot_is_render_admissible``; the same take), with its GL calls going to a recording null GL: its
  bound std140 blocks (``PassBlocks.bound``) and its buffer uploads are captured. Nothing of its arithmetic is replaced.

Each input is compared at three levels, byte for byte:

1. **record**: the native record the core holds against ``schema.encode`` of the frame the Python renderer draws (f64,
   every byte: a stale, dropped or perturbed frame shows here);
2. **settings**: each setting the route delivered against the value the Python renderer holds for that name in this
   draw (its block values, and the shared settings functions it calls), as the core's settings JSON writes it;
3. **block**: each pass's block the native module packs (GPU-free ``mode_blocks`` / ``spectrum_block``, the core's own
   packer) against the Python renderer's bound block, member by member over the bytes the shader reads (the mode's
   ``read_spans``), and each instance stream's used bytes against the Python renderer's upload.

Outside L (declared per mode, ``positional``): members that place the draw in its window or target (the quad matrix,
fragPixel's target, Spectrum's window maps), and the inherited scene opacity the Python node folds into ``u_fade`` (no
QML scene here; the tracked scene-fade box). They are layer P's: Spectrum's window maps by rule (a)'s mapping control
(Spectrum's only); every mode's positional members by rule (a)'s pixels on OpenGL (the display and overscan
placements) and by the stream player's rule (b) at the harness's one placement on Vulkan, so a Vulkan-only error at a
fractional product placement is not covered by any layer (checkpoint audit 9 L4). The coverage report names every
delivered setting the Python renderer did not hold this run (``settings_skipped``), so a port cannot hide one.

Standing controls (``--control``, ``tests/test_native_record_identity.py``): ``ulp`` (a record field one f64 ulp up),
``drop`` (a frame never reaching the core), ``setting`` (a delivered setting raised by 0.25) and ``block`` (a packed
native block member raised by 1.0), each at one input, each caught there and nowhere else.

Output (``--out``): ``native_record_identity.json`` (frames compared and expected per half, every mismatching frame with
its first differing field and both values), rewritten every ``PROGRESS_EVERY`` inputs, and ``progress.jsonl`` (one line
per mismatching frame as it happens, and a count line every ``PROGRESS_EVERY`` inputs), so a killed run keeps what it
had. Exit 0 when every expected frame was judged identical, else 1.

The cached Python reference (``--cache``, default ``auto``; ``PythonReference``): the Python renderers are frozen, so
the first run of a take, run, placement and length stores the Python side's per-input digests as it compares (no
separate pass), keyed on the files its Python draws used, the composed shaders and the harness's drawing code (``l_source_key``); every later run
drives the native side only and draws Python at the first input whose digests differ, where the compare names the
field, and stops there. A stale cache is refused warm (exit 2) and replaced by ``auto``.

A new port adds its mode to ``MODES`` (``LMode``): its renderer modules, its passes' Python labels and layouts, its
positional members, its read spans and its instance streams.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import struct
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402

#: Inputs between two progress writes (the report rewritten, a count line appended).
PROGRESS_EVERY = 250
REPORT_NAME = "native_record_identity.json"
PROGRESS_NAME = "progress.jsonl"


# ------------------------------------------------------------------------------------------------ the declarations

@dataclass(frozen=True)
class LMode:
    """One native mode's layer L declaration.

    ``python_modules``: the renderer's modules whose GL entry points the recording GL replaces (``gl``, ``gl_query``,
    ``compile_program``, ``delete_program``). ``passes``: Python ``PassBlocks`` label -> the native pass's name.
    ``layouts``: () -> {pass name: the Python packer's block layout}. ``settings_functions``: shared settings functions
    the renderer calls (module, name), whose results are part of the values it uses. ``positional``: members and settings
    outside L, with the reason. ``read_spans``: (pass, member, member bytes, decoded record, logical frame) -> the byte
    spans the shader reads (None: all). ``streams``: record field -> (its used-length field, the Python buffer's
    owner path on the renderer, the attribute naming the buffer; a stream a stand-in records needs neither: ``()``,
    ``""``). ``ulp_field``: the record field the one-ulp control perturbs (its first element).

    A pass label the renderer binds more than once a draw maps to a tuple of names in bind order; a draw that binds it
    fewer times takes the last names (a pass drawn only on some frames binds first: the Oscilloscope's graticule).
    ``stand_ins``: (renderer, recorder) -> None, called once the renderer exists: its members that would reach GL
    outside ``python_modules`` (a scene target, a stream ring) replaced by recording stand-ins, which put a stream's
    bytes in ``recorder.stream_uploads``. ``drawn``: (decoded native record) -> whether the native program draws any
    pass this frame (None: whenever shown), for a mode whose Python renderer draws nothing on some shown frames.
    ``register``: () -> a context manager registering a mode the product's route does not draw yet, for the run only
    (the port's registration is its last step). ``python``: the Python side's class in place of ``RecordingPython``
    (Waveform's: its renderer on a real offscreen context, ``WaveformPython``). ``f32_settings``: () -> the delivered
    settings the Python renderer holds only as 32-bit floats (arrays it packs once in std140 form), compared at that
    precision on both sides: the core rounds the delivered numbers to the same floats it packs."""
    mode_id: str
    python_modules: tuple[str, ...]
    passes: dict[str, str | tuple[str, ...]]
    layouts: Callable[[], dict]
    settings_functions: tuple[tuple[str, str], ...] = ()
    positional: dict[str, str] = field(default_factory=dict)
    read_spans: Callable[..., list | None] | None = None
    streams: dict[str, tuple[str, tuple[str, ...], str]] = field(default_factory=dict)
    ulp_field: str = ""
    stand_ins: Callable[[Any, Any], None] | None = None
    drawn: Callable[[dict], bool] | None = None
    register: Callable[[], Any] | None = None
    python: Callable[[Any], Any] | None = None
    f32_settings: Callable[[], frozenset] | None = None


_IMPL = "rendering.quick.visualizer.implementations"
_WINDOW = "places the draw in its window or target (layer P: rule (a)'s mapping control and pixels)"


def _spectrum_layouts() -> dict:
    from rendering.quick.visualizer.implementations.spectrum import SPECTRUM_BLOCK

    return {"spectrum": SPECTRUM_BLOCK}


def _spectrum_spans(pass_name, member, size, record, logical):
    if member == "u_time":
        # Only a flag sheet's wave reads the clock (the Python renderer writes it only then).
        from rendering.gl_programs.spectrum_options import SPECTRUM_FLAG_PATTERNS

        shown = str(logical.mode_state.parameters["spectrum_pattern_shown"])
        return [(0, size)] if shown in SPECTRUM_FLAG_PATTERNS else []
    return None


def _devcurve_layouts() -> dict:
    from rendering.quick.visualizer.implementations.devcurve import DEVCURVE_BLOCK

    return {"devcurve": DEVCURVE_BLOCK}


def _bubble_layouts() -> dict:
    from rendering.quick.visualizer.implementations import bubble_ambient_gl
    from rendering.quick.visualizer.implementations.bubble import BUBBLE_BLOCK

    return {"bubble": BUBBLE_BLOCK, "bubble_ambient_points": bubble_ambient_gl._POINT_BLOCK,
            "bubble_ambient_mask": bubble_ambient_gl._MASK_BLOCK}


def _bubble_spans(pass_name, member, size, record, logical):
    """``bubble_check``'s block-round rule: the shader reads the first ``count`` positions and extras, ``3 count`` trail
    samples, and ``u_ambient_px`` only while the ambience is on."""
    if pass_name != "bubble":
        return None
    count = int(record["u_bubble_count"])
    if member in ("u_bubbles_pos", "u_bubbles_extra"):
        return [(0, min(size, 16 * count))]
    if member == "u_bubbles_trail":
        return [(0, min(size, 16 * 3 * count))]
    if member == "u_ambient_px":
        return [(0, size)] if int(record["u_ambient_enabled"]) else []
    return None


def _oscilloscope_layouts() -> dict:
    from rendering.quick.visualizer.implementations.oscilloscope import OSC_BEAM_BLOCK, OSC_GRATICULE_BLOCK

    return {"oscilloscope_graticule": OSC_GRATICULE_BLOCK, "oscilloscope_beam": OSC_BEAM_BLOCK}


class _NullSceneTarget:
    """The Oscilloscope renderer's ``SceneTarget`` for a CPU run: its scope and emission writes do nothing (the target,
    its bloom and its composite are layer P's: the core's own steps, judged by rule (a)'s and rule (b)'s pixels)."""

    has_resources = False

    @contextlib.contextmanager
    def scope(self, *_args, **_kwargs):
        yield

    @contextlib.contextmanager
    def emission_writes(self):
        yield

    def warm(self, *_args, **_kwargs) -> bool:
        return True

    def release(self) -> None:
        pass


class _RecordingStreamRing:
    """A ``StreamRing`` for a CPU run: ``bound`` keeps the bytes the renderer uploads as the stream ``name``."""

    has_resources = False

    def __init__(self, recorder: Any, name: str) -> None:
        self._recorder = recorder
        self._name = name

    @contextlib.contextmanager
    def bound(self, _target, _binding, data, **_kwargs):
        self._recorder.stream_uploads[self._name] = bytes(data)
        yield None

    def warm(self) -> bool:
        return True

    def release(self) -> None:
        pass


def _oscilloscope_stand_ins(renderer, recorder) -> None:
    renderer._target = _NullSceneTarget()
    renderer._stream = _RecordingStreamRing(recorder, "osc_points")


@contextlib.contextmanager
def _oscilloscope_registered():
    """The route draws the Oscilloscope for this run only (``oscilloscope_check.owner``'s registration)."""
    from rendering.quick.visualizer import native_route as route

    saved = (route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS)
    route.GENERIC_MODE_SETTINGS = {**saved[0], "oscilloscope": route.OSCILLOSCOPE_SETTINGS}
    route.NATIVE_MODE_IDS = saved[1] | {"oscilloscope"}
    try:
        yield
    finally:
        route.GENERIC_MODE_SETTINGS, route.NATIVE_MODE_IDS = saved


#: Waveform's native passes by the Python pack they compare with (``PYTHON_PACK_ORDER``; the light draw packs as
#: ``ribbon``), and its stream rings' labels by the record's stream.
_WAVEFORM_PACKS = {"ribbon_light": "ribbon"}
_WAVEFORM_RINGS = {"ribbon knots": "ribbon_knots", "ribbon strand cohorts": "ribbon_cohorts",
                   "ribbon event sparks": "ribbon_bursts"}


def _waveform_layouts() -> dict:
    from rendering.quick.visualizer.implementations.waveform_ribbon import PYTHON_PACK_ORDER, pass_layout

    names = [{"ribbon": "ribbon_light"}.get(name, name) for name in PYTHON_PACK_ORDER]
    return {name: pass_layout(_WAVEFORM_PACKS.get(name, name)) for name in names}


def _waveform_spans(pass_name, member, size, record, logical):
    """The body draw reads none of the light's Pulse Rim members (its Python pack leaves them 0)."""
    if pass_name == "ribbon_body" and member in ("uPulseRim", "uPulseRimShape"):
        return []
    return None


class WaveformPython:
    """Waveform's Python side of layer L: its real renderer drawing the frame on a real offscreen OpenGL 4.6 context
    (its scene, compute, reflection and fog run as in the product; nothing is read back), with what that draw used
    captured: every block it packed (``Scene3DBlockLayout.pack``) by pass, the stream rings' and the Pulse Rim field's
    uploads by stream, the card-decided members it drew with (``SETTINGS_MEMBERS``, read from its packs) and its record
    (the frame with the framed view of the card it drew). A null GL cannot stand in for this renderer: its scene target,
    reflection and fog volumes read GL state back."""

    def __init__(self, declaration: LMode) -> None:
        self.declaration = declaration
        self._context: Any = None
        self._surface: Any = None
        self._host: Any = None
        self._target: tuple | None = None

    def _current(self, width: int, height: int) -> None:
        from OpenGL import GL as gl
        from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat

        if self._context is None:
            from rendering.quick.visualizer.render_host import QuickVisualizerRenderHost

            fmt = QSurfaceFormat()
            fmt.setRenderableType(QSurfaceFormat.OpenGL)
            fmt.setProfile(QSurfaceFormat.CoreProfile)
            fmt.setVersion(4, 6)
            self._context = QOpenGLContext()
            self._context.setFormat(fmt)
            if not self._context.create():
                raise RuntimeError("no OpenGL 4.6 context for Waveform's Python side")
            self._surface = QOffscreenSurface()
            self._surface.setFormat(fmt)
            self._surface.create()
            if not self._context.makeCurrent(self._surface):
                raise RuntimeError("Waveform's Python context is not current")
            self._host = QuickVisualizerRenderHost()
        elif not self._context.makeCurrent(self._surface):
            raise RuntimeError("Waveform's Python context is not current")
        if self._target is None or self._target[2:] != (width, height):
            self._drop_target()
            colour = gl.glGenTextures(1)
            gl.glBindTexture(gl.GL_TEXTURE_2D, colour)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, width, height, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, None)
            fbo = gl.glGenFramebuffers(1)
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo)
            gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0, gl.GL_TEXTURE_2D, colour, 0)
            self._target = (int(fbo), int(colour), width, height)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self._target[0])

    def _drop_target(self) -> None:
        if self._target is None:
            return
        from OpenGL import GL as gl

        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glDeleteFramebuffers(1, [self._target[0]])
        gl.glDeleteTextures([self._target[1]])
        self._target = None

    def draw(self, frame) -> dict:
        import dataclasses

        from OpenGL import GL as gl

        from core.visualizer_engine.waveform_native_schema import SCHEMA, SETTINGS_MEMBERS, member_name
        from rendering.gl_programs.waveform_shader_files import pass_members
        from rendering.gl_programs import scene3d
        from rendering.quick.scene3d import pulse_rim, stream
        from rendering.quick.scene3d.frame import item_pixel_rect, orient_visualizer_scene_frame
        from rendering.quick.visualizer.framed_view import framed_view_of_frame
        from rendering.quick.visualizer.implementations import waveform_ribbon as python_waveform
        from rendering.quick.visualizer.native_route import waveform_stages

        width, height = int(frame.viewport[2]), int(frame.viewport[3])
        self._current(width, height)
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        packed: list = []
        uploads: dict = {}
        drawn: list = []
        pack, bound, update = scene3d.Scene3DBlockLayout.pack, stream.StreamRing.bound, pulse_rim.PulseRimField.update
        render = python_waveform.QuickWaveformRibbonRenderer.render

        def packing(layout, values):
            block = pack(layout, values)
            packed.append((layout.name, bytes(block)))
            return block

        def binding(ring, target, index, data, **kwargs):
            if ring.label in _WAVEFORM_RINGS:
                uploads[_WAVEFORM_RINGS[ring.label]] = bytes(data)
            return bound(ring, target, index, data, **kwargs)

        def updating(field_, payload, strength):
            uploads["ribbon_pulse"] = bytes(payload or b"")
            return update(field_, payload, strength)

        def rendering(renderer, render_frame):
            drawn.append(render_frame)
            return render(renderer, render_frame)

        scene3d.Scene3DBlockLayout.pack = packing
        stream.StreamRing.bound = binding
        pulse_rim.PulseRimField.update = updating
        python_waveform.QuickWaveformRibbonRenderer.render = rendering
        try:
            self._host.render(snapshot=frame.snapshot, viewport=tuple(frame.viewport),
                              logical_size=tuple(frame.logical_size), matrix_values=tuple(frame.matrix_values))
        finally:
            scene3d.Scene3DBlockLayout.pack = pack
            stream.StreamRing.bound = bound
            pulse_rim.PulseRimField.update = update
            python_waveform.QuickWaveformRibbonRenderer.render = render
        packs = [block for block in packed if not block[0].startswith("Scene")]
        view = framed_view_of_frame(drawn[0]) if drawn else None
        if not packs or view is None:
            return {"blocks": {}, "uploads": {}, "values": {}}
        snapshot = frame.snapshot
        _x, _y, scene_w, scene_h = item_pixel_rect(orient_visualizer_scene_frame(drawn[0]))
        named = python_waveform.named_packs(packs, waveform_stages(snapshot, (int(scene_w), int(scene_h))))
        if named is None:
            raise RuntimeError(f"Waveform's Python packs are not its variant's sequence: {[p[0] for p in packs]}")
        blocks = {{"ribbon": "ribbon_light"}.get(name, name): block for name, block in named.items()}
        values: dict = {}
        owners = {member_name(pass_id, member): (pass_id, member)
                  for pass_id, members in pass_members().items() for member in members}
        for name in SETTINGS_MEMBERS:
            pass_id, member = owners[name]
            pass_name = {"ribbon": "ribbon_light"}.get(pass_id, pass_id)
            if pass_name not in blocks:
                continue
            layout = python_waveform.pass_layout(_WAVEFORM_PACKS.get(pass_name, pass_name))
            offset, glsl_type = dict(zip((f[0] for f in layout.fields), zip(layout.offsets,
                                                                             (f[1] for f in layout.fields))))[member]
            if glsl_type == "vec2":
                values[name] = list(struct.unpack_from("<2f", blocks[pass_name], offset))
            else:
                values[name] = float(struct.unpack_from("<i" if glsl_type == "int" else "<f", blocks[pass_name],
                                                        offset)[0])
        state = dataclasses.replace(snapshot.logical.mode_state, framed_view=tuple(float(v) for v in view))
        record = SCHEMA.encode(dataclasses.replace(snapshot.logical, mode_state=state))
        return {"blocks": blocks, "uploads": uploads, "values": values, "record": record,
                "scene_pixels": (int(scene_w), int(scene_h))}

    def close(self) -> None:
        if self._context is not None and self._context.makeCurrent(self._surface):
            self._drop_target()
            if self._host is not None:
                self._host.release_resources()
            self._context.doneCurrent()
        if self._surface is not None:
            self._surface.destroy()
        self._context = self._surface = self._host = None


#: Extruded Bubble's native passes by the Python program they draw (``extruded_bubble_values``): a program bound more
#: than once a frame takes its passes' names in bind order (the cube's faces, the blur's two directions).
def _eb_pass_names() -> dict[str, tuple[str, ...]]:
    from rendering.native.extruded_bubble_shaders import PROGRAMS
    from rendering.native.extruded_bubble_values import BLUR_PASSES, FACE_PASSES, PROXY_PASSES

    names = {program: (program,) for program in PROGRAMS}
    names.update({"probe_backdrop": FACE_PASSES, "proxies": PROXY_PASSES, "blur": BLUR_PASSES})
    return names


def _eb_layouts() -> dict:
    from rendering.native.extruded_bubble_shaders import block_layout

    return {name: block_layout(program) for program, passes in _eb_pass_names().items() for name in passes}


#: The instance buffers the Python renderer uploads, by the record's stream (``extruded_bubble_native_schema``).
_EB_INSTANCES = {"_shells": "shells", "_clusters": "clusters", "_proxies": "proxies", "_wakes": "wakes"}


class ExtrudedBubblePython(WaveformPython):
    """Extruded Bubble's Python side of layer L: its real renderer drawing the frame on a real offscreen OpenGL 4.6
    context (its drift compute, probe, shafts, scene target and near layer run as in the product; nothing is read
    back), with what that draw used captured: each pass block as it was bound (``_bound``), named by its program and
    bind order (``_eb_pass_names``), the values its programs held at that bind (``_Uniforms``: the value each member
    was last set to, else its block's initial value), the instance buffers' uploads by stream, and the post steps'
    own values (the scene's bloom and exposure, the near layer's radius, highlight and read level)."""

    def draw(self, frame) -> dict:
        from rendering.gl_programs.extruded_bubble_program import FULLSCREEN_BLOCK, FULLSCREEN_DEFAULTS
        from rendering.native.extruded_bubble_shaders import block_layout, member_name
        from rendering.quick.scene3d.defocus import DefocusLayer
        from rendering.quick.scene3d.target import SceneTarget
        from rendering.quick.visualizer.implementations import extruded_bubble as python_eb

        import numpy as np
        from OpenGL import GL as gl

        width, height = int(frame.viewport[2]), int(frame.viewport[3])
        self._current(width, height)
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        renderers: list = []
        binds: list = []
        uploads: dict = {}
        post: dict = {}
        Renderer = python_eb.QuickExtrudedBubbleRenderer
        render, bound, upload = Renderer.render, Renderer._bound, python_eb._Instances.upload
        scope, composite, read_size = SceneTarget.scope, DefocusLayer.composite, DefocusLayer._read_size

        def rendering(renderer, render_frame):
            renderers.append(renderer)
            return render(renderer, render_frame)

        def binding(renderer, program):
            held = renderer._uniforms._values
            binds.append((program, renderer._uniforms.packed(program),
                          {name: value for (owner, name), value in held.items() if owner == program}))
            return bound(renderer, program)

        def uploading(instances, rows):
            count = upload(instances, rows)
            uploads[id(instances)] = np.ascontiguousarray(rows[:instances.capacity], dtype=np.float32).tobytes()
            return count

        def scoping(target, *args, **kwargs):
            post["u_bloom_strength"] = float(kwargs.get("bloom", 0.0))
            post["u_hdr_exposure"] = float(kwargs["hdr"]) if kwargs.get("hdr") is not None else None
            return scope(target, *args, **kwargs)

        def compositing(layer, max_radius, highlight=0.25):
            post["u_defocus_radius"], post["u_defocus_highlight"] = float(max_radius), float(highlight)
            return composite(layer, max_radius, highlight)

        def sizing(layer, max_radius):
            found = read_size(layer, max_radius)
            post["u_defocus_level"] = int(found[0])
            return found

        Renderer.render, Renderer._bound, python_eb._Instances.upload = rendering, binding, uploading
        SceneTarget.scope, DefocusLayer.composite, DefocusLayer._read_size = scoping, compositing, sizing
        try:
            self._host.render(snapshot=frame.snapshot, viewport=tuple(frame.viewport),
                              logical_size=tuple(frame.logical_size), matrix_values=tuple(frame.matrix_values))
        finally:
            Renderer.render, Renderer._bound, python_eb._Instances.upload = render, bound, upload
            SceneTarget.scope, DefocusLayer.composite, DefocusLayer._read_size = scope, composite, read_size
        if not renderers or not binds:
            return {"blocks": {}, "uploads": {}, "values": {}}
        renderer = renderers[-1]
        keys = {int(number): key for key, number in renderer._resources._programs.items()
                if key in python_eb._BLOCKS}
        names = _eb_pass_names()
        taken: dict[str, int] = {}
        blocks: dict[str, bytes] = {}
        values: dict = {}
        for program, data, held in binds:
            key = keys[int(program)]
            at = taken.get(key, 0)
            if at >= len(names[key]):
                raise RuntimeError(f"Extruded Bubble's Python renderer bound {key!r} more than {len(names[key])} times")
            taken[key] = at + 1
            pass_name = names[key][at]
            blocks[pass_name] = data
            layout = block_layout(key)
            initial = FULLSCREEN_DEFAULTS if layout is FULLSCREEN_BLOCK else {}
            for member, kind in layout.fields:
                value = held.get(member, initial.get(member))
                if value is None:
                    count = {"vec2": 2, "vec3": 3, "vec4": 4, "mat3": 9, "mat4": 16}.get(kind, 1)
                    zero = 0 if kind in ("int", "uint", "bool") else 0.0
                    value = zero if count == 1 else (zero,) * count
                name = member_name(key, member)
                values.setdefault(name, value)                 # unscoped: the program's first pass this frame
                if len(names[key]) > 1:
                    values[f"{name}@{pass_name}"] = value      # scoped: this pass's own
        values.update({name: value for name, value in post.items() if value is not None})
        streams = {stream: uploads[id(getattr(renderer, attribute))] for attribute, stream in _EB_INSTANCES.items()
                   if id(getattr(renderer, attribute)) in uploads}
        return {"blocks": blocks, "uploads": streams, "values": values}


def _es_layouts() -> dict:
    """Every pass's block: the one program's, as the core packs it (``extruded_spectrum_shaders.native_block_layout``)."""
    from rendering.native.extruded_spectrum_shaders import PASSES, native_block_layout

    layout = native_block_layout()
    return {name: layout for name in PASSES}


def _es_spans(pass_name, member, size, record, logical):
    """Mirror Faces' crossfade blend is read only while Mirror Faces shows (``if (uMirror > 0.0)``); Python's block
    keeps the last value it set there, the native record holds 1.0 (``extruded_spectrum_values.state_values``).
    ``uBackdropMap``'s size (``.zw``: the window's viewport the wallpaper spans) is compared; its origin (``.xy``)
    is placement (Python's the target's origin in the window, the core's the viewport's), proved by P's pixels."""
    if member == "uBackdropBlend" and float(record["bars_u_mirror"]) <= 0.0:
        return []
    if member == "uBackdropMap":
        return [(8, 16)]
    return None


#: Extruded Spectrum's stream ring (``QuickExtrudedSpectrumRenderer._stream``), by the record's stream.
_ES_RING = "Quick Extruded Spectrum"


class ExtrudedSpectrumPython(WaveformPython):
    """Extruded Spectrum's Python side of layer L: its real renderer drawing the frame on a real offscreen OpenGL 4.6
    context (its scene target, mesh and wallpaper environment run as in the product; nothing is read back), with what
    that draw used captured: the values each draw packed (``pack_block`` of ``EXTRUDED_BLOCK``), the pass named by its
    ``uPass`` (``extruded_spectrum_shaders.PASSES``) and packed again into the core's block, the bars' stream upload,
    the setting-decided members it drew with, and its record (the state members it drew with, its bars and drawn 1).

    One named liberty in that record: while Mirror Faces is off (``uMirror`` 0) Python's ``uBackdropBlend`` keeps its
    last value, which no shader reads then; the record holds the native 1.0 (and the block's span is not read)."""

    def draw(self, frame) -> dict:
        from OpenGL import GL as gl

        from core.visualizer_engine import extruded_spectrum_native_schema as ess
        from rendering.gl_programs.extruded_spectrum_program import EXTRUDED_BLOCK
        from rendering.gl_programs.portable import pack_block
        from rendering.native.extruded_spectrum_shaders import PASSES, native_block_layout
        from rendering.native.extruded_spectrum_values import (
            STATE_MEMBERS, _plain, block_members, member_name, member_type)
        from rendering.quick.scene3d import stream
        from rendering.quick.visualizer.implementations import extruded_spectrum as python_es

        width, height = int(frame.viewport[2]), int(frame.viewport[3])
        self._current(width, height)
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        draws: list[dict] = []
        uploads: dict = {}
        packer, bound = python_es.pack_block, stream.StreamRing.bound

        def packing(layout, values):
            if layout is EXTRUDED_BLOCK:
                draws.append(dict(values))
            return packer(layout, values)

        def binding(ring, target, index, data, **kwargs):
            if ring.label == _ES_RING:
                uploads["bars"] = bytes(data)
            return bound(ring, target, index, data, **kwargs)

        python_es.pack_block, stream.StreamRing.bound = packing, binding
        try:
            self._host.render(snapshot=frame.snapshot, viewport=tuple(frame.viewport),
                              logical_size=tuple(frame.logical_size), matrix_values=tuple(frame.matrix_values))
        finally:
            python_es.pack_block, stream.StreamRing.bound = packer, bound
        if not draws:
            return {"blocks": {}, "uploads": {}, "values": {}}
        names = {index: name for name, index in PASSES.items()}
        native = native_block_layout()
        blocks: dict[str, bytes] = {}
        for held in draws:
            pass_index = int(held["uPass"])
            if pass_index not in names or names[pass_index] in blocks:
                raise RuntimeError(f"Extruded Spectrum's Python renderer drew pass {pass_index} unexpectedly "
                                   f"({[d['uPass'] for d in draws]})")
            blocks[names[pass_index]] = bytes(pack_block(native, held))
        held = draws[-1]
        values: dict = {}
        for member, glsl_type in block_members().items():
            if member in STATE_MEMBERS:
                continue
            value = held.get(member)
            if value is None:                    # never set (the cast shadow's): the block's zero
                base, _count = member_type(glsl_type)
                width_ = {"vec2": 2, "vec3": 3, "vec4": 4, "mat4": 16}.get(base, 1)
                zero = 0 if base in ("int", "uint", "bool") else 0.0
                value = zero if width_ == 1 else (zero,) * width_
            values[member_name(member)] = _plain(value)
        bars = uploads.get("bars", b"")
        mirror = float(held.get("uMirror", 0.0))
        state = {"uBarCount": held["uBarCount"], "uHueShift": held["uHueShift"], "uMirror": mirror,
                 "uBackdropBlend": float(held.get("uBackdropBlend", 1.0)) if mirror > 0.0 else 1.0}
        fields: dict = {}
        for name, kind, count in ess.MEMBER_ENTRIES:
            member = next(m for m in STATE_MEMBERS if member_name(m) == name)
            fields[name] = ess._numbers(name, kind, count, state[member])
        fields.update({"bars": bars, "bars_floats": len(bars) // 4, "bar_instances": int(held["uBarCount"]), "drawn": 1})
        record = ess.LAYOUT.pack(ess.SCHEMA_ID, fields)
        return {"blocks": blocks, "uploads": uploads, "values": values, "record": record}


def _sphere_layouts() -> dict:
    """Every draw pass's block: the one block of every pack, as the core packs it (``sphere_shaders``)."""
    from rendering.native.sphere_shaders import VERTEX_PACKS, native_block_layout

    layout = native_block_layout()
    return {name: layout for name in VERTEX_PACKS}


def _sphere_spans(pass_name, member, size, record, logical):
    """``uBackdropMap``'s size (``.zw``: the window's viewport the wallpaper spans) is compared; its origin is
    placement (Python's the target's origin in the window, the core's the viewport's), proved by P's pixels. Mirror
    Cubes' crossfade blend is read only while Mirror Cubes shows (``uMirror`` above 0)."""
    if member == "uBackdropMap":
        return [(8, 16)]
    if member == "uBackdropBlend" and float(record["sphere_u_mirror"]) <= 0.0:
        return []
    return None


class SpherePython(WaveformPython):
    """Sphere's Python side of layer L: its real renderer drawing the frame on a real offscreen OpenGL 4.6 context
    (its scene target, voxel mesh and wallpaper environment run as in the product; nothing is read back), with what
    each draw used captured: the hero's packed block (``Scene3DBlockLayout.pack`` of ``_SPHERE_FRAME_BLOCK``), each
    shadow layer's patch of it, and the outtake draws' ``uRenderPass`` flips, each draw packed again into the core's
    block by its pass (``sphere_shaders.VERTEX_PACKS``); the setting-decided members it drew with; and its record (the
    state members it drew with, the outtake draws seen). A shadow layer it does not draw has no values: the record
    holds zero there, as the native producer does (no pass reads them)."""

    def draw(self, frame) -> dict:
        from OpenGL import GL as gl

        from core.visualizer_engine import sphere_native_schema as sns
        from rendering.gl_programs.scene3d import Scene3DBlockLayout
        from rendering.native.sphere_shaders import native_block_layout
        from rendering.native.sphere_values import (
            CORE_FILLED, LAYERED_MEMBERS, STATE_LAYERED, STATE_MEMBERS, _plain, block_members, layer_member_name, member_name)
        from rendering.quick.visualizer.implementations import sphere_voxel as sv

        width, height = int(frame.viewport[2]), int(frame.viewport[3])
        self._current(width, height)
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        hero: list[dict] = []
        patches: list[dict] = []
        pack, patch = Scene3DBlockLayout.pack, Scene3DBlockLayout.patch

        def packing(layout, values):
            if layout is sv._SPHERE_FRAME_BLOCK:
                hero.append(dict(values))
            return pack(layout, values)

        def patching(layout, data, values):
            if layout is sv._SPHERE_FRAME_BLOCK:
                patches.append(dict(values))
            return patch(layout, data, values)

        Scene3DBlockLayout.pack, Scene3DBlockLayout.patch = packing, patching
        try:
            self._host.render(snapshot=frame.snapshot, viewport=tuple(frame.viewport),
                              logical_size=tuple(frame.logical_size), matrix_values=tuple(frame.matrix_values))
        finally:
            Scene3DBlockLayout.pack, Scene3DBlockLayout.patch = pack, patch
        if not hero:
            return {"blocks": {}, "uploads": {}, "values": {}}
        flips = [p for p in patches if set(p) == {"uRenderPass"}]
        shadows = [p for p in patches if set(p) != {"uRenderPass"}]
        if len(hero) != 1 or len(shadows) > 2 or len(flips) not in (0, 1 + len(shadows)):
            raise RuntimeError(f"Sphere's Python renderer drew unexpectedly: {len(hero)} packs, {len(shadows)} "
                               f"shadow layers, {len(flips)} outtake draws")
        drawn = {"hero": hero[0]}
        for layer, overlay in zip(("soft", "shadow")[2 - len(shadows):], shadows):
            drawn[layer] = {**hero[0], **overlay}
        native = native_block_layout()
        zero = {name: {"vec3": (0.0,) * 3, "vec2": (0.0, 0.0)}.get(kind, 0.0) for name, kind in native.fields
                if name.startswith("u_")}
        blocks: dict[str, bytes] = {}
        for layer, held in drawn.items():
            # The content fade the core fills (``sphere_values.CORE_FILLED``) is Python's, compared as a member.
            block = pack(native, {**zero, **held, **{core: held[member] for member, core in CORE_FILLED.items()}})
            blocks[layer] = block
            if flips:
                blocks[f"{layer}_out"] = block          # uRenderPass is each pack's constant, not a block member
        members = block_members()
        values: dict = {}
        for layer, held in drawn.items():
            for member in members:
                if member in STATE_MEMBERS or (layer, member) in STATE_LAYERED:
                    continue
                if member in LAYERED_MEMBERS:
                    values[layer_member_name(layer, member)] = _plain(held[member])
                elif layer == "hero":
                    values[member_name(member)] = _plain(held[member])
        state: dict = {}
        for member in STATE_MEMBERS:
            state[member_name(member)] = hero[0][member]
        for layer, member in STATE_LAYERED:
            width_ = 4 if member == "uShadowColor" else 2
            state[layer_member_name(layer, member)] = drawn[layer][member] if layer in drawn else (0.0,) * width_
        fields = {name: sns._numbers(name, kind, count, state[name]) for name, kind, count in sns.MEMBER_ENTRIES}
        fields["outtake"] = 1 if flips else 0
        fields["drawn"] = 1                              # it drew (an undrawn frame returned above)
        record = sns.LAYOUT.pack(sns.SCHEMA_ID, fields)
        return {"blocks": blocks, "uploads": {}, "values": values, "record": record}


#: Neon Lake's passes with a block, by the Python program they draw (``shockwave_grid_shaders.PASSES``) and the shafts'
#: two gathers (``LightShafts.apply``; its downsample binds none).
def _neon_pass_names() -> tuple[str, ...]:
    from rendering.native.shockwave_grid_shaders import PASSES, pass_name

    return (*(pass_name(program, variant) for program, variants in PASSES.items() for variant in variants),
            "rays_wide", "rays_fine")


def _neon_native_layout(program: str, variant: str):
    """A Neon Lake pass's native block: the Python block without the flips (each pack's constants), a marks pass's
    with the core's target pixels after it (``shockwave_grid_shaders._MARKS_MEMBERS``)."""
    from rendering.gl_programs.scene3d import Scene3DBlockLayout
    from rendering.native.shockwave_grid_shaders import MARKS, pass_name
    from rendering.native.shockwave_grid_values import VARIANT_MEMBERS, block_layout

    layout = block_layout(program)
    fields = tuple(field for field in layout.fields if field[0] not in VARIANT_MEMBERS)
    if program == "basin" and variant in MARKS:
        fields += (("u_target_px", "vec2"),)
    return Scene3DBlockLayout.of(pass_name(program, variant), fields)


def _neon_layouts() -> dict:
    from rendering.native.shockwave_grid_shaders import PASSES, pass_name
    from rendering.quick.scene3d.shafts import _GATHER_BLOCK

    layouts = {pass_name(program, variant): _neon_native_layout(program, variant)
               for program, variants in PASSES.items() for variant in variants}
    layouts.update(rays_wide=_GATHER_BLOCK, rays_fine=_GATHER_BLOCK)
    return layouts


#: (program, member) -> the program's only passes that read it (its other passes leave it unread): the shaft source's
#: spread, set by the renderer only for that draw.
_NEON_DRAW_SCOPED = {("sky", "uShaftSpread"): ("sky_shaft_source",)}


def _neon_f32_settings() -> frozenset:
    from rendering.native.shockwave_grid_values import PROGRAMS, block_members, member_name

    return frozenset(member_name(program, member) for program in PROGRAMS for member in block_members(program)
                     if member in ("uReactionLanes", "uReactionBias"))


#: Array member -> the member counting its live elements: the shaders loop to the count, and the Python renderer
#: leaves the tail as an earlier frame left it (``_set_array``) where the native side holds zeros
#: (``shockwave_grid_values``), so only the live elements are read.
_NEON_COUNTED = {"uBeatStarCells": "uBeatStarCount", "uBars": "uBarCount"}


def _neon_spans(pass_name, member, size, record, logical):
    for (program, scoped), passes in _NEON_DRAW_SCOPED.items():
        if scoped == member and pass_name.startswith(program + "_") and pass_name not in passes:
            return []
    counter = _NEON_COUNTED.get(member)
    if counter is None:
        return None
    from rendering.native.shockwave_grid_shaders import PASSES, pass_name as named
    from rendering.native.shockwave_grid_values import block_layout, member_name, member_type

    program = next(p for p, variants in PASSES.items() if pass_name in {named(p, v) for v in variants})
    count = record.get(member_name(program, counter))
    if count is None:
        return None                     # a program the renderer never fills it for: zeros on both sides, all read
    elements = member_type(dict(block_layout(program).fields)[member])[1]
    return [(0, min(size, size // elements * int(count)))]


#: Neon Lake's coverage run's live edits, by seconds into the take (on the parity script's own inputs): a full-circle
#: orbit (6 s at turn rate 1.0, 2 degrees a step at 30 steps a second), the 3D Detail tier High to Balanced, a brush
#: stroke past the grid's far edge that grows it and paints one new cell (its overlay appears), and Water Reflection 0.
NEON_COVERAGE_AT = {"orbit": 5.0, "orbit_end": 11.0, "tier": 13.0, "stroke": 16.0, "reflection": 20.0}


def _neon_stroke(terrain) -> dict:
    """A Studio brush stroke just past the grid's far edge: the grid grown to fit it (``growth_cells``,
    ``grow_heightfield``), then one new cell at its far edge raised by 0.2 (the paint), so the grid is grown."""
    import numpy as np

    from rendering.gl_programs.heightfield import normalize_heightfield
    from rendering.gl_programs.neon_terrain_extent import grow_heightfield, growth_cells

    record = normalize_heightfield(terrain)
    cells = growth_cells(record, 0.5, 1.02, 0.03)
    if not cells or not any(cells):
        raise RuntimeError(f"the coverage stroke did not grow the grid ({cells})")
    grown = grow_heightfield(record, *cells)
    size = int(grown["size"])
    heights = np.asarray(grown["heights"], dtype=float).reshape(size, size).copy()
    heights[size - 1, size // 2] += 0.2
    return normalize_heightfield({**grown, "heights": heights.ravel().tolist()})


def neon_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (``owner_render_parity.parity_script``, unchanged: it is in every P reference's key) with Neon
    Lake's coverage edits (``NEON_COVERAGE_AT``) inserted before the input at each time. The stroke paints the
    terrain the run's own activation resolves (the rig's Settings section with ``settings`` laid over it)."""
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    rig = gate.OwnerRig(mode, worker=False, settings=settings)
    terrain = gate.activation_inputs(rig.widgets, mode)["presentation_kwargs"]["shockwave_grid_terrain"]
    edits = {"orbit": ("orbit", (1.0, 0.0)), "orbit_end": ("orbit", None),
             "tier": ("present", {"scene3d_detail": "Balanced"}),
             "stroke": ("present", {"shockwave_grid_terrain": _neon_stroke(terrain)}),
             "reflection": ("present", {"shockwave_grid_water_reflection": 0.0})}
    return _with_edits(parity.parity_script(clip_frames, mode), NEON_COVERAGE_AT, edits)


def _with_edits(script: list, at: dict, edits: dict) -> list:
    """``script`` with each of ``edits`` (name -> step) inserted before the first input at or past its time in ``at``
    (name -> seconds from the take's first input). Refused when the take ends before an edit's time."""
    pending = sorted(at.items(), key=lambda item: item[1])
    start = next(value for kind, value in script if kind == "input").timestamp_us
    out: list = []
    for kind, value in script:
        if kind == "input":
            while pending and (value.timestamp_us - start) / 1e6 >= pending[0][1]:
                out.append(edits[pending.pop(0)[0]])
        out.append((kind, value))
    if pending:
        raise ValueError(f"the take is too short for the coverage edits at {[t for _n, t in pending]} s")
    return out


def _neon_setting(kind: str, value):
    """A held block value in the route's settings form (``shockwave_grid_values._plain``): numbers by the member's type,
    an array (std140 bytes or flat) as its flat numbers."""
    import numpy as np

    from rendering.native.shockwave_grid_values import _NUMBERS, _plain, member_type

    base, count = member_type(kind)
    width = _NUMBERS[base]
    integer = base in ("int", "uint", "bool")
    if value is None:
        value = 0 if integer else 0.0
        value = value if width * count == 1 else (value,) * (width * count)
    if "[" in kind:
        if isinstance(value, (bytes, bytearray)):
            value = np.frombuffer(bytes(value), dtype="<f4").reshape(count, 4)[:, :width].reshape(-1).tolist()
        flat = [v for item in value for v in (item if isinstance(item, (tuple, list)) else (item,))]
        value = tuple(float(v) for v in flat)
    elif width > 1:
        value = tuple(int(v) if integer else float(v) for v in value)
    else:
        value = int(value) if integer else float(value)
    return _plain(value)


class NeonLakePython(WaveformPython):
    """Neon Lake's Python side of layer L: its real renderer drawing the frame on a real offscreen OpenGL 4.6 context
    (its scene target, heightfields, shafts and composite run as in the product; nothing is read back), with what
    that draw used captured: each draw's program values as they were at the draw (``_draw``), named by the pass its
    flips select (``shockwave_grid_shaders.PASSES``) and packed into that pass's native block (the Python block
    without the flips, which are each pack's constants), the shafts' gathers as bound (the fine gather's reach whole:
    its native pack takes the sixteenth in its shader, an exact power of two), and the scene's bloom."""

    def draw(self, frame) -> dict:
        from rendering.gl_programs.portable import pack_block
        from rendering.gl_programs.scene3d import Scene3DBlockLayout
        from rendering.native.shockwave_grid_shaders import PASSES, RAYS_PROGRAM, pass_name
        from rendering.native.shockwave_grid_values import block_members, member_name
        from rendering.quick.scene3d.shafts import _GATHER_BLOCK, SHAFT_TAPS
        from rendering.quick.scene3d.stream import StreamRing
        from rendering.quick.scene3d.target import SceneTarget
        from rendering.quick.visualizer.implementations import shockwave_grid as python_neon

        from OpenGL import GL as gl

        width, height = int(frame.viewport[2]), int(frame.viewport[3])
        self._current(width, height)
        gl.glViewport(0, 0, width, height)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)
        draws: list = []
        gathers: list = []
        events: list = []
        post: dict = {}
        Renderer = python_neon.QuickShockwaveGridRenderer
        draw, pack, scope, bound = Renderer._draw, Scene3DBlockLayout.pack, SceneTarget.scope, StreamRing.bound

        def drawing(renderer, key, values, mode, first, count):
            draws.append((key, dict(values)))
            return draw(renderer, key, values, mode, first, count)

        def packing(layout, values):
            block = pack(layout, values)
            if layout is _GATHER_BLOCK:
                gathers.append(dict(values))
            return block

        def scoping(target, *args, **kwargs):
            post["u_bloom_strength"] = float(kwargs.get("bloom", 0.0))
            return scope(target, *args, **kwargs)

        def binding(ring, target, index, data, **kwargs):
            if ring.label == "Neon Lake":
                events.append(bytes(data))
            return bound(ring, target, index, data, **kwargs)

        Renderer._draw, Scene3DBlockLayout.pack, SceneTarget.scope, StreamRing.bound = drawing, packing, scoping, binding
        try:
            self._host.render(snapshot=frame.snapshot, viewport=tuple(frame.viewport),
                              logical_size=tuple(frame.logical_size), matrix_values=tuple(frame.matrix_values))
        finally:
            Renderer._draw, Scene3DBlockLayout.pack, SceneTarget.scope, StreamRing.bound = draw, pack, scope, bound
        if not draws:
            return {"blocks": {}, "uploads": {}, "values": {}}
        blocks: dict[str, bytes] = {}
        last: dict[str, dict] = {}
        drawn_passes: set[str] = set()
        for key, held in draws:
            flips = {member: int(held.get(member, 0)) for member in next(iter(PASSES[key].values()))}
            variant = next((v for v, constants in PASSES[key].items() if constants == flips), None)
            if variant is None:
                raise RuntimeError(f"Neon Lake's Python renderer drew {key!r} with flips no native pass has: {flips}")
            name = pass_name(key, variant)
            if name in blocks:
                raise RuntimeError(f"Neon Lake's Python renderer drew {name!r} twice in one frame")
            blocks[name] = pack_block(_neon_native_layout(key, variant), held)   # as ``_draw`` packs (unset: 0)
            last[key] = held
            drawn_passes.add(name)
        values: dict = {}
        for key, held in last.items():
            for member, kind in block_members(key).items():
                scoped = _NEON_DRAW_SCOPED.get((key, member))
                if scoped is not None and not drawn_passes & set(scoped):
                    continue                       # set by a draw this frame did not make
                values[member_name(key, member)] = _neon_setting(kind, held.get(member))
        if gathers:
            if len(gathers) != 2:
                raise RuntimeError(f"Neon Lake's shafts bound {len(gathers)} gathers, not 2")
            wide, fine = gathers
            blocks["rays_wide"] = pack(_GATHER_BLOCK, wide)
            blocks["rays_fine"] = pack(_GATHER_BLOCK, {**fine, "uReach": float(fine["uReach"]) * SHAFT_TAPS})
            values[member_name(RAYS_PROGRAM, "uReach")] = _neon_setting("float", wide["uReach"])
        values.update(post)
        values["u_hdr_exposure"] = 0.0                     # the scope takes no HDR exposure: the composite's off
        uploads = {}
        if len(events) > 1:
            raise RuntimeError(f"Neon Lake's renderer bound its events {len(events)} times in one frame")
        if events:
            uploads["events"] = events[0]
        return {"blocks": blocks, "uploads": uploads, "values": values}

MODES: dict[str, LMode] = {
    "spectrum": LMode(
        "spectrum", (f"{_IMPL}.spectrum",), {"Quick Spectrum pass blocks": "spectrum"}, _spectrum_layouts,
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW, "u_item_from_frag": _WINDOW,
                    "u_item_from_frag_x": _WINDOW, "u_item_from_frag_y": _WINDOW,
                    "u_window_from_target_x": _WINDOW, "u_window_from_target_y": _WINDOW},
        read_spans=_spectrum_spans, ulp_field="bars"),
    "devcurve": LMode(
        "devcurve", (f"{_IMPL}.devcurve",), {"Quick DevCurve pass blocks": "devcurve"}, _devcurve_layouts,
        settings_functions=((f"{_IMPL}.devcurve", "devcurve_settings_values"),),
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW}, ulp_field="u_devcurve_curve_bass"),
    "bubble": LMode(
        "bubble", (f"{_IMPL}.bubble", f"{_IMPL}.bubble_ambient_gl"),
        {"Quick Bubble pass blocks": "bubble", "Bubble ambience pass blocks": "bubble_ambient_points",
         "Bubble ambience mask pass blocks": "bubble_ambient_mask"}, _bubble_layouts,
        settings_functions=((f"{_IMPL}.bubble", "bubble_settings_values"),
                            (f"{_IMPL}.bubble", "bubble_ambient_settings_values")),
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW}, read_spans=_bubble_spans,
        streams={"ambient_points": ("ambient_point_floats", ("_ambient_renderer",), "_vbo"),
                 "ambient_occluders": ("ambient_occluder_floats", ("_ambient_renderer",), "_occluder_vbo")},
        ulp_field="u_bubbles_pos"),
    # Its passes share one ring label ("Quick Oscilloscope pass blocks"): the graticule (only when it draws), then the
    # beam. The scene target, bloom and composite are the core's own steps (stand-ins here, layer P's pixels).
    "oscilloscope": LMode(
        "oscilloscope", (f"{_IMPL}.oscilloscope", "rendering.quick.scene3d.resources"),
        {"Quick Oscilloscope pass blocks": ("oscilloscope_graticule", "oscilloscope_beam")}, _oscilloscope_layouts,
        settings_functions=((f"{_IMPL}.oscilloscope", "oscilloscope_settings_values"),),
        positional={"uMatrix": _WINDOW},
        streams={"osc_points": ("osc_point_floats", (), "")}, ulp_field="u_widen",
        stand_ins=_oscilloscope_stand_ins, drawn=lambda record: int(record["osc_segments"]) > 0,
        register=_oscilloscope_registered),
    # Every pass of the one program (its stages' passes draw nothing while off); its scene targets, bloom and composite
    # are the core's own steps (layer P's pixels). Its Python side draws for real (``WaveformPython``).
    "waveform_ribbon": LMode(
        "waveform_ribbon", (),
        {"Waveform scene packs (Scene3DBlockLayout.pack, in PYTHON_PACK_ORDER)": (
            "give_section", "give_blur", "field", "medium", "integrate", "medium_mirror", "integrate_mirror",
            "sky_mirror", "ribbon_mirror", "strays_mirror", "bursts_mirror", "sky", "floor_prepass", "floor",
            "ribbon_body", "ribbon_light", "strays", "bursts")}, _waveform_layouts, read_spans=_waveform_spans,
        # The drawn target's pixels, the core's own (Python leaves it 0: its programs read it only on the core's
        # targets, ``conventions.SRPSS_TARGET_CLIP_GLSL``): placement, proved by P's pixels.
        positional={"u_target_px": "the core's target pixels: the scene's placement in its bucket (layer P)"},
        streams={"ribbon_knots": ("ribbon_knot_floats", (), ""), "ribbon_cohorts": ("ribbon_cohort_floats", (), ""),
                 "ribbon_bursts": ("ribbon_burst_floats", (), ""), "ribbon_pulse": ("ribbon_pulse_floats", (), "")},
        ulp_field="ribbon_u_mvp", python=lambda d: WaveformPython(d)),
    # Every drawn pass of the one program (``extruded_bubble_program``): the cube's faces and glints, the shafts and
    # their blur, the scene's backdrop, specks, glass and near layer. Its drift entries, probe prefilter, capture,
    # resolve, defocus, bloom and composite are the core's own steps (layer P's pixels); the drift window travels in
    # the record (its record level) and the Python solver integrates its own copy on its GPU (P's pixels judge both).
    # Its Python side draws for real (``ExtrudedBubblePython``).
    "extruded_bubble": LMode(
        "extruded_bubble", (),
        {"Extruded Bubble pass blocks (QuickExtrudedBubbleRenderer._bound, by program and bind order)": tuple(
            name for passes in _eb_pass_names().values() for name in passes)}, _eb_layouts,
        # The drawn target's pixels, the core's own (the Python renderer sets the shafts' half size and the scene's
        # bucketed allocation there): placement, proved by P's pixels.
        positional={"u_target_px": "the core's target pixels: the pass's placement in its target (layer P)"},
        streams={stream: (f"{stream}_floats", (), "") for stream in _EB_INSTANCES.values()},
        ulp_field="backdrop_u_time", python=lambda d: ExtrudedBubblePython(d)),
    # The bars' passes of the one program (``extruded_spectrum_program``: one bar pass by the fill, the reflection,
    # the ghost), each its pack's ``uPass``. The box mesh, the wallpaper textures, the scene target and the composite
    # are the core's own (layer P's pixels). Its Python side draws for real (``ExtrudedSpectrumPython``).
    "extruded_spectrum": LMode(
        "extruded_spectrum", (),
        {"Extruded Spectrum pass blocks (pack_block of EXTRUDED_BLOCK, by uPass)": (
            "bars_opaque", "bars_translucent", "reflection", "ghost")}, _es_layouts, read_spans=_es_spans,
        # The core's placement members, and the wallpaper map's setting (its origin is Python's target origin in the
        # window, the core's the viewport its window map reads from): placement, proved by P's pixels. The map's
        # block member is compared by its size (``_es_spans``: the window's viewport; the card's was the defect).
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW, "u_window_from_target_x": _WINDOW,
                    "u_window_from_target_y": _WINDOW, "bars_u_backdrop_map": _WINDOW},
        streams={"bars": ("bars_floats", (), "")}, ulp_field="bars_u_hue_shift",
        drawn=lambda record: int(record["drawn"]) > 0,
        python=lambda d: ExtrudedSpectrumPython(d)),
    # Every pass with a block (the sky's three, the basin's five, the skyline, the shafts' two gathers), named by the
    # flips each draw sets. Its scene target, shafts downsample, bloom and composite are the core's own steps (layer
    # P's pixels). Its Python side draws for real (``NeonLakePython``).
    "shockwave_grid": LMode(
        "shockwave_grid", (),
        {"Neon Lake draws (QuickShockwaveGridRenderer._draw, named by their flips) and the shafts' gathers":
            _neon_pass_names()}, _neon_layouts,
        # Placement in the drawn target (layer P's pixels): the core's matrix and target pixels; the shafts' light in
        # the scene target's uv (the bucketed allocation, on both sides since N5.5's P); the skyline's two-pixel lift in
        # that target's clip; the marks' diameter in device pixels, by the item transform's scale (``basin_pixel_scale``
        # of the window's f32 matrix in Python, of the drawn card's in the route: the same scale to the float's rounding).
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW,
                    "uLight": "the light in the scene target's uv (its allocation): layer P",
                    "rays_u_light": "the light in the scene target's uv (its allocation): layer P",
                    "uOutlineLiftNdc": "two pixels of the drawn target's clip: layer P",
                    "skyline_u_outline_lift_ndc": "two pixels of the drawn target's clip: layer P",
                    "uPointPx": "the marks' device pixels by the item transform's scale: layer P",
                    "basin_u_point_px": "the marks' device pixels by the item transform's scale: layer P"},
        read_spans=_neon_spans, streams={"events": ("events_floats", (), "")}, ulp_field="basin_u_time",
        drawn=lambda record: int(record["drawn"]) > 0,
        python=lambda d: NeonLakePython(d), f32_settings=_neon_f32_settings),
    # Every draw of the one block (``sphere_program``: the shadow's soft layer, the shadow, the hero, each with its
    # outtake draw), each its pack's ``uRenderPass``. The voxel mesh, the wallpaper textures, the scene target, its
    # depth clears and the composite are the core's own (layer P's pixels). Its Python side draws for real
    # (``SpherePython``).
    "sphere": LMode(
        "sphere", (),
        {"Sphere draws (Scene3DBlockLayout.pack and patch of _SPHERE_FRAME_BLOCK, by layer and uRenderPass)": (
            "soft", "soft_out", "shadow", "shadow_out", "hero", "hero_out")}, _sphere_layouts,
        read_spans=_sphere_spans,
        # The core's placement members, and the wallpaper map's setting (its origin is Python's target origin in the
        # window, the core's the viewport its window map reads from): placement, proved by P's pixels. The map's
        # block member is compared by its size (``_sphere_spans``).
        positional={"uMatrix": _WINDOW, "u_target_px": _WINDOW,
                    "u_window_from_target_x": _WINDOW, "u_window_from_target_y": _WINDOW,
                    "sphere_u_backdrop_map": _WINDOW},
        ulp_field="sphere_u_rotation_phase",
        drawn=lambda record: int(record["drawn"]) > 0,
        python=lambda d: SpherePython(d)),
}


# ------------------------------------------------------------------------------------------- scripted runs

#: When a scripted wallpaper change lands, in seconds from the take's first input: after the parity script's pause
#: (1.5-2.5 s), park (3-3.5 s) and the first photograph's fade-in (2 s from its arrival), before the shipped 5.5 s
#: slice's mode switch (4.19 s).
WALLPAPER_AT = 3.6


def with_wallpaper_change(script: list, mode: str, at_s: float | None = None) -> list:
    """``script`` with the wallpaper changed to the rig's second photograph (``OwnerRig.reflect(2)``) before the first
    input at or after ``at_s`` seconds (``WALLPAPER_AT`` when None: read here, not bound as a default, so the scripted
    run's digest names it): Mirror Faces crossfades from the first. Refused for a mode that reflects no photograph, and
    for a change that would land at or after the mode switch (nothing of the mode shows it)."""
    from tools.visualizer_replay import owner_worker_gate as gate

    at_s = WALLPAPER_AT if at_s is None else float(at_s)
    if mode not in gate.REFLECTING_MODES:
        raise ValueError(f"{mode} reflects no photograph: a wallpaper change shows nothing")
    switch = next(i for i, (kind, _v) in enumerate(script) if kind == "mode")
    inputs = [(i, value) for i, (kind, value) in enumerate(script) if kind == "input"]
    t0 = inputs[0][1].timestamp_us
    at = next((i for i, value in inputs if (value.timestamp_us - t0) / 1e6 >= at_s), None)
    if at is None or at >= switch:
        raise ValueError(f"a wallpaper change at {at_s:g} s lands at or after the mode switch: nothing shows it")
    return script[:at] + [("reflect", 2)] + script[at:]


def wallpaper_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script with one wallpaper change (``with_wallpaper_change``)."""
    from tools.visualizer_replay import owner_render_parity as parity

    return with_wallpaper_change(parity.parity_script(clip_frames, mode), mode)


#: Extruded Spectrum's coverage run's live edits, by seconds into the take (on the parity script's own inputs, Mirror
#: Faces on from its first input): a wallpaper change (Mirror Faces crossfades), translucent bars (fill alpha 0.5:
#: ``bars_translucent``), edges only (fill alpha 0), nothing showing (no fill, no border: nothing drawn), the bars back,
#: then the turn and tilt at one extreme and the other.
ES_COVERAGE_AT = {"wallpaper": 4.0, "translucent": 8.0, "edges": 11.0, "nothing": 14.0, "back": 16.0,
                  "extreme": 18.0, "other_extreme": 22.0}


def es_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (unchanged: it is in every P reference's key) with Extruded Spectrum's coverage edits
    (``ES_COVERAGE_AT``), each a live Settings edit of the presentation (``present``) or the rig's second photograph
    (``reflect``). The fill keeps the run's own colour (the rig's Settings with ``settings`` over it), its alpha moved."""
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    rig = gate.OwnerRig(mode, worker=False, settings=settings)
    kwargs = gate.activation_inputs(rig.widgets, mode)["presentation_kwargs"]
    fill = [int(v) for v in kwargs["bar_fill_color"]][:3]
    border = float(kwargs.get("bar_border_opacity", 1.0))
    edits = {"wallpaper": ("reflect", 2),
             "translucent": ("present", {"bar_fill_color": [*fill, 128]}),
             "edges": ("present", {"bar_fill_color": [*fill, 0]}),
             "nothing": ("present", {"bar_border_opacity": 0.0}),
             "back": ("present", {"bar_fill_color": [*fill, 255], "bar_border_opacity": border}),
             "extreme": ("present", {"extruded_spectrum_turn": -1.0, "extruded_spectrum_tilt": 1.0}),
             "other_extreme": ("present", {"extruded_spectrum_turn": 1.0, "extruded_spectrum_tilt": 0.0})}
    return _with_edits(parity.parity_script(clip_frames, mode), ES_COVERAGE_AT, edits)


#: Sphere's coverage run's live edits, by seconds into the take (on the parity script's own inputs, Mirror Cubes on from
#: its first input): a wallpaper change (Mirror Cubes crossfades), the hard shadow (Shadow Softness 0: no soft layer),
#: the shadow off (the hero alone), the shadow back, the turn and tilt at one extreme and the other, then Scene Overflow
#: off at that extreme. Shadow Softness, Drop Shadow and Scene Overflow are logical controls, so they are Settings
#: edits (``settings``: the same-mode re-activation); the wallpaper and the view are presentation edits.
SPHERE_COVERAGE_AT = {"wallpaper": 4.0, "hard": 7.0, "shadow_off": 10.0, "back": 13.0, "extreme": 15.0,
                      "other_extreme": 19.0, "overflow_off": 23.0}


def sphere_coverage_script(clip_frames, mode: str, settings: dict) -> list:
    """The parity script (unchanged: it is in every P reference's key) with Sphere's coverage edits
    (``SPHERE_COVERAGE_AT``). The shadow comes back with the run's own softness (``settings``, the base run's)."""
    from tools.visualizer_replay import owner_render_parity as parity

    edits = {"wallpaper": ("reflect", 2),
             "hard": ("settings", {"sphere_shadow_softness": 0.0}),
             "shadow_off": ("settings", {"sphere_shadow_enabled": False}),
             "back": ("settings", {"sphere_shadow_enabled": True,
                                   "sphere_shadow_softness": float(settings["sphere_shadow_softness"])}),
             "extreme": ("present", {"sphere_turn": -1.0, "sphere_tilt": 1.0}),
             "other_extreme": ("present", {"sphere_turn": 1.0, "sphere_tilt": 0.0}),
             "overflow_off": ("settings", {"sphere_allow_overflow": False})}
    return _with_edits(parity.parity_script(clip_frames, mode), SPHERE_COVERAGE_AT, edits)


def sphere_hard_shadow_script(clip_frames, mode: str, settings: dict) -> list:
    """Sphere's third program variant for a whole take: the parity script with Shadow Softness 0 from its first input
    (the shadow drawn without its soft layer; variant a draws every layer, variant b the hero alone)."""
    from tools.visualizer_replay import owner_render_parity as parity

    return _with_edits(parity.parity_script(clip_frames, mode), {"hard": 0.0},
                       {"hard": ("settings", {"sphere_shadow_softness": 0.0})})


#: Runs of a mode that change its script, not its Settings (a run name of their own, never ``parity_script``: it is
#: hashed into every P reference's key): run key -> (clip frames, mode, settings) -> script. Their Settings are the
#: base run's (variant a).
SCRIPTED_RUNS: dict[str, dict[str, Callable[..., list]]] = {
    "shockwave_grid": {":coverage": neon_coverage_script},
    "extruded_spectrum": {":wallpaper": wallpaper_script, ":coverage": es_coverage_script},
    "sphere": {":coverage": sphere_coverage_script, ":hard_shadow": sphere_hard_shadow_script},
}


# ------------------------------------------------------------------------------------------- the recording GL

class _NullGL:
    """The Python renderers' GL module for a CPU run: constants are the real ones, every entry point does nothing and
    returns a neutral value, object names count up, and ``glBufferSubData`` keeps the bytes uploaded per buffer."""

    def __init__(self) -> None:
        from OpenGL import GL as real

        self._real = real
        self._next = 0
        self._bound: dict[int, int] = {}
        self.uploads: dict[int, bytes] = {}

    def _name(self, count=1):
        self._next += 1
        return self._next

    def __getattr__(self, name: str):
        if name.startswith("GL_"):
            return getattr(self._real, name)
        if name.startswith("glGen"):
            return self._name
        if name == "glCheckFramebufferStatus":
            return lambda *args: self._real.GL_FRAMEBUFFER_COMPLETE
        if name == "glIsProgram":
            return lambda *args: True
        return _nothing

    def glBindBuffer(self, target, buffer) -> None:
        self._bound[int(target)] = int(buffer)

    def glBufferSubData(self, target, offset, size, data) -> None:
        import numpy as np

        raw = data if isinstance(data, (bytes, bytearray)) else np.ascontiguousarray(data).tobytes()
        self.uploads[self._bound.get(int(target), 0)] = bytes(raw[:int(size)])


def _nothing(*_args, **_kwargs):
    return 0


class _NullQuery:
    """``rendering.quick.gl_query`` for a CPU run: every read is zero."""

    @staticmethod
    def get_int(*_a):
        return 0

    @staticmethod
    def get_ints(_name, count):
        return (0,) * int(count)

    @staticmethod
    def get_bool(*_a):
        return False

    @staticmethod
    def get_bools(_name, count):
        return (False,) * int(count)

    @staticmethod
    def get_float(*_a):
        return 0.0

    @staticmethod
    def get_floats(_name, count):
        return (0.0,) * int(count)

    @staticmethod
    def is_enabled(*_a):
        return False


class RecordingPython:
    """The mode's real Python renderer on the recording GL. ``draw(frame)`` returns what one draw used: its bound
    blocks by pass name (in order), its buffer uploads by stream, and the values it holds by name."""

    def __init__(self, declaration: LMode) -> None:
        from importlib import import_module

        self.declaration = declaration
        self.gl = _NullGL()
        self._modules = [import_module(name) for name in declaration.python_modules]
        self._renderer: Any = None
        self._bound: list[tuple[str, bytes]] = []
        self._settings: dict = {}
        self._capturing = False
        #: A stand-in stream's bytes of this draw, by stream (``LMode.stand_ins``).
        self.stream_uploads: dict[str, bytes] = {}
        # The shared settings functions, wrapped once: they record only inside ``draw`` (the route calls them too).
        for module_name, function_name in declaration.settings_functions:
            module = import_module(module_name)
            original = getattr(module, function_name)
            if getattr(original, "_l_wrapped", False):
                original = original._l_original

            def wrapped(*args, _original=original, **kwargs):
                result = _original(*args, **kwargs)
                if self._capturing:
                    self._settings.update(result)
                return result

            wrapped._l_wrapped = True
            wrapped._l_original = original
            setattr(module, function_name, wrapped)
            self._wrapped = getattr(self, "_wrapped", []) + [(module, function_name, original)]

    def close(self) -> None:
        for module, name, original in getattr(self, "_wrapped", []):
            setattr(module, name, original)

    @contextlib.contextmanager
    def _patched(self):
        from rendering.quick.scene3d.uniforms import PassBlocks

        saved: list = []
        for module in self._modules:
            for name, value in (("gl", self.gl), ("gl_query", _NullQuery), ("compile_program", lambda *a, **k: 1),
                                ("delete_program", _nothing)):
                if hasattr(module, name):
                    saved.append((module, name, getattr(module, name)))
                    setattr(module, name, value)
        recorder = self

        @contextlib.contextmanager
        def bound(blocks, data):
            recorder._bound.append((blocks._ring.label, bytes(data)))
            yield lambda values: recorder._bound.append((blocks._ring.label, bytes(values)))

        class_saved = {name: PassBlocks.__dict__[name] for name in ("bound", "warm", "release")}
        PassBlocks.bound = bound
        PassBlocks.warm = lambda self: True
        PassBlocks.release = lambda self: None
        try:
            yield
        finally:
            for name, value in class_saved.items():
                setattr(PassBlocks, name, value)
            for module, name, value in reversed(saved):
                setattr(module, name, value)

    def draw(self, frame) -> dict:
        from rendering.quick.visualizer.implementation_registry import resolve_quick_visualizer_renderer

        self._bound, self._settings = [], {}
        self.gl.uploads.clear()
        self.stream_uploads.clear()
        with self._patched():
            if self._renderer is None:
                self._renderer = resolve_quick_visualizer_renderer(self.declaration.mode_id)
                if self.declaration.stand_ins is not None:
                    self.declaration.stand_ins(self._renderer, self)
            self._capturing = True
            try:
                self._renderer.render(frame)
            finally:
                self._capturing = False
        blocks: dict[str, bytes] = {}
        by_label: dict[str, list[bytes]] = {}
        for label, data in self._bound:
            by_label.setdefault(label, []).append(data)
        for label, bound in by_label.items():
            names = self.declaration.passes.get(label)
            if names is None:
                raise RuntimeError(f"the Python renderer bound an undeclared pass block {label!r}")
            if isinstance(names, str):
                blocks[names] = bound[-1]                  # one pass: its last write this draw
                continue
            names = tuple(names)
            if len(bound) > len(names):
                raise RuntimeError(f"the Python renderer bound {label!r} {len(bound)} times, declared {len(names)}")
            for name, data in zip(names[len(names) - len(bound):], bound):
                blocks[name] = data
        uploads = dict(self.stream_uploads)
        for stream, (_used, path, attribute) in self.declaration.streams.items():
            if stream in uploads or not attribute:
                continue
            owner = self._renderer
            for step in path:
                owner = getattr(owner, step, None) if owner is not None else None
            buffer = getattr(owner, attribute, 0) if owner is not None else 0
            if buffer and buffer in self.gl.uploads:
                uploads[stream] = self.gl.uploads[buffer]
        values = dict(getattr(self._renderer, "_values", {}) or {})
        values.update(self._settings)
        return {"blocks": blocks, "uploads": uploads, "values": values}


# ---------------------------------------------------------------------------------------- the native stand-in

class _Composite:
    def __init__(self) -> None:
        self.visible = False

    def set(self, **kwargs) -> None:
        if "visible" in kwargs:
            self.visible = bool(kwargs["visible"])

    def place(self, geometry, origin, *, visible=True, fade_ms=0) -> None:
        self.visible = bool(visible)

    def update(self) -> None:
        pass

    def destroy(self) -> None:
        pass

    def content_status(self):
        return None


class _Item:
    """What a native item was handed (the route's deliveries): its settings, card, target sizes and program."""

    def __init__(self) -> None:
        self.composite = _Composite()
        self.settings_values: dict | None = None
        self.card_values: dict | None = None
        self.sizes: dict = {}
        self.program_args: Any = None
        self.resources: dict = {}                            # meshes and textures sent, counted by name

    # Spectrum's item
    def program(self, *args, **kwargs) -> None:
        self.program_args = (args, kwargs)
        if len(args) >= 2:                                   # a generic program carries the first settings
            self.settings_values = dict(args[1])
            for target in kwargs.get("targets") or ():
                if getattr(target, "size", None) is not None:
                    self.sizes[target.name] = tuple(int(v) for v in target.size)

    def bind(self, *args, **kwargs) -> None:
        pass

    def unbind(self) -> None:
        pass

    def present_raw(self, card) -> None:
        self.card_values = dict(card)

    def card(self, card) -> None:
        self.card_values = dict(card)

    def settings(self, values) -> None:
        self.settings_values = dict(values)

    def target_size(self, name, size) -> None:
        self.sizes[name] = tuple(int(v) for v in size)

    def image_size(self, name, size) -> None:
        self.sizes[name] = tuple(int(v) for v in size)

    def mesh(self, name, *args, **kwargs) -> None:
        self.resources[f"mesh:{name}"] = self.resources.get(f"mesh:{name}", 0) + 1

    def texture(self, name, *args, **kwargs) -> None:
        self.resources[f"texture:{name}"] = self.resources.get(f"texture:{name}", 0) + 1

    # Checkpoint audit 13 F3: the route removes another mode's meshes and textures at a program change.
    def remove_mesh(self, name) -> None:
        self.removed = getattr(self, "removed", []) + [f"mesh:{name}"]

    def remove_texture(self, name) -> None:
        self.removed = getattr(self, "removed", []) + [f"texture:{name}"]

    def on_textures_lost(self, _callback) -> None:
        pass

    def geometry_arena(self, name) -> None:              # N5.6 (D3): the stream's arena, told by its schema
        self.arena = str(name)

    def drop_retained_frame(self) -> None:
        pass

    def update(self) -> None:
        pass


class _Core:
    def __init__(self) -> None:
        self.items: list[_Item] = []

    def _make(self, _host):
        item = _Item()
        self.items.append(item)
        return item

    spectrum = _make
    mode = _make


def _route_class():
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    class Route(NativeVisualizerRoute):
        """The product's route; only the window's metrics are given (no window exists) and its edges observed."""

        metrics: tuple = ((1920.0, 1080.0), (1920, 1080))
        observer: Any = None

        def _window_metrics(self, presentation, mode_id="spectrum"):
            return self.metrics

        def bind(self, identity):
            super().bind(identity)
            writer = self._writer
            publish = writer.publish

            def recording(payload, **kwargs):
                self._last_publication = (bytes(payload), int(kwargs.get("flags", 0)))
                return publish(payload, **kwargs)

            writer.publish = recording
            self.observer.bound(identity)

        def unbind(self):
            was = self._identity
            super().unbind()
            if was is not None and self.observer is not None:
                self.observer.bound(None)

        def drop(self):
            super().drop()
            self.observer.dropped()

        def _sync(self, **kwargs):
            before = self.published
            result = super()._sync(**kwargs)
            if self.published > before:
                payload, flags = self._last_publication
                self.observer.published(self._snapshot, payload, flags)
            return result

    return Route


# ------------------------------------------------------------------------------------------------ comparisons

def _std140_sizes(layout) -> dict[str, tuple[int, int, str]]:
    """member -> (offset, bytes, glsl type) of a Python block layout."""
    from rendering.gl_programs.scene3d import _std140_type

    scalar = {"float": 4, "int": 4, "uint": 4, "bool": 4, "vec2": 8, "ivec2": 8, "uvec2": 8, "vec3": 12, "ivec3": 12,
              "uvec3": 12, "vec4": 16, "ivec4": 16, "uvec4": 16, "mat4": 64}
    members = {}
    for (name, glsl_type), offset in zip(layout.fields, layout.offsets):
        _element, count, _alignment, stride = _std140_type(glsl_type)
        members[name] = (offset, count * stride if "[" in glsl_type else scalar.get(glsl_type, 4), glsl_type)
    return members


def _word(glsl_type: str) -> str:
    base = glsl_type.split("[")[0]
    if base.startswith(("int", "ivec", "bool")):
        return "<i"
    if base.startswith(("uint", "uvec")):
        return "<I"
    return "<f"


def _first_word(a: bytes, b: bytes, lo: int, hi: int) -> int:
    for at in range(lo, hi, 4):
        if a[at:at + 4] != b[at:at + 4]:
            return at
    return lo


def _plain(value):
    from rendering.native.program_values import _plain as plain

    return plain(value)


def _differing_element(a, b):
    """(index, a, b) of the first element where two decoded record values differ (scalars: index None)."""
    if isinstance(a, (bytes, bytearray)):
        for at in range(0, max(len(a), len(b)), 4):
            if a[at:at + 4] != b[at:at + 4]:
                x = struct.unpack_from("<f", a, at)[0] if at + 4 <= len(a) else None
                y = struct.unpack_from("<f", b, at)[0] if at + 4 <= len(b) else None
                return at // 4, x, y
        return None, None, None
    if isinstance(a, (tuple, list)):
        flat_a = [v for row in a for v in (row if isinstance(row, (tuple, list)) else (row,))]
        flat_b = [v for row in b for v in (row if isinstance(row, (tuple, list)) else (row,))]
        for index, (x, y) in enumerate(zip(flat_a, flat_b)):
            if struct.pack("<d", float(x)) != struct.pack("<d", float(y)):
                return index, x, y
        return len(flat_a), None, None
    return None, a, b


class Comparator:
    """Per input: the native side (what the core holds) against the Python side (what its renderer used)."""

    def __init__(self, declaration: LMode, core: Any) -> None:
        from core.visualizer_engine.native_schema import schema_for_mode

        self.declaration = declaration
        self.core = core
        self.schema = schema_for_mode(declaration.mode_id)
        self.layouts = {name: _std140_sizes(layout) for name, layout in declaration.layouts().items()}
        self._program_cache: dict = {}
        #: What was actually compared (a run whose levels compared nothing is not a proof): frames per level, member
        #: bytes per pass, setting names, stream bytes.
        self.coverage: dict = {"record_frames": 0, "settings_frames": 0, "settings_names": set(),
                               "settings_skipped": set(),
                               "pass_frames": {}, "member_bytes": {}, "stream_frames": {}, "stream_bytes": {}}

    # ---------------------------------------------------------------------- the native module's blocks
    def native_blocks(self, record: bytes, settings: dict, card: dict, sizes: dict,
                      variant: Any = None) -> tuple[dict, dict]:
        """pass name -> block bytes (None: the pass draws nothing), and member -> source. ``variant``: the program
        variant the route built (``GENERIC_MODE_PROGRAM_VARIANTS``; None for a mode with one program)."""
        if self.core is None:
            return {}, {}
        mode = self.declaration.mode_id
        if mode == "spectrum":
            from rendering.native.program_values import mode_fragment_pack
            from rendering.quick.visualizer.implementations.spectrum import SPECTRUM_FRAME_MEMBERS

            pack = self._program_cache.setdefault("pack", mode_fragment_pack(mode))
            bare = {k: v for k, v in card.items() if k != "settings"}
            block, _facts = self.core.spectrum_block(record, bare, pack, settings)
            sources = {name: ("record" if name in SPECTRUM_FRAME_MEMBERS else
                              "settings" if name in settings else "core") for name in self.layouts["spectrum"]}
            return {"spectrum": None if block is None else bytes(block)}, sources
        from rendering.native.mode import ModePass, _card, _settings, program_json, schema_table_entry
        from rendering.native.program_values import mode_fragment_pack
        from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS, GENERIC_MODE_PROGRAMS

        key = (tuple(sorted((k, tuple(v)) for k, v in sizes.items())), variant)
        cached = self._program_cache.get(key)
        if cached is None:
            variants = GENERIC_MODE_PROGRAM_VARIANTS.get(mode)
            build = GENERIC_MODE_PROGRAMS.get(mode)
            if variants is not None:
                program = variants[1](variant)            # the route's own builder for the variant it built
            elif build is None:
                program = {"passes": [ModePass(mode, mode_fragment_pack(mode), "alpha")], "targets": [], "streams": []}
            else:
                program = build(mode_fragment_pack(mode), dict(sizes))
            declared, packs = program_json(program["passes"], program["targets"], program["streams"],
                                           program.get("buffers", ()), images=program.get("images", ()),
                                           unread=program.get("unread", ()))
            table = json.dumps(dict(schema_table_entry(self.schema)))
            cached = self._program_cache[key] = (program, declared, packs, table)
        program, declared, packs, table = cached
        target = tuple(int(v) for v in card.get("target_size") or (1, 1))
        found, facts = self.core.module.mode_blocks(table, declared, packs, _settings(settings), bytes(record),
                                                    _card(card), target)
        facts = json.loads(facts)
        decoded = self.schema.decode(record)
        blocks, sources = {}, {}
        for index, (ps, block) in enumerate(zip(program["passes"], found)):
            geometry = getattr(ps, "geometry", None)
            stream_name = getattr(geometry, "instance_from", None) if geometry is not None else None
            drawn = True
            stream = next((s for s in program["streams"] if s.name == stream_name), None) if stream_name else None
            if stream is not None:                    # else a mesh's own instances (Neon Lake's marks): always drawn
                drawn = int(decoded.get(stream.used, 0)) > 0
            counts = [getattr(geometry, "vertices", None), getattr(geometry, "instances", None)]
            counts += list(getattr(ps, "groups", None) or ())     # a compute entry's groups
            for count in counts:
                if isinstance(count, str) and count != "mesh":
                    # A count the record or the settings carry: 0 draws (or dispatches) nothing.
                    value = decoded[count] if count in decoded else settings.get(count, 0)
                    drawn = drawn and int(value) > 0
            when = getattr(ps, "when", None)
            if when:
                drawn = drawn and int(decoded[when]) > 0      # ABI 42: a record u32 at 0 skips the pass
            blocks[ps.name] = bytes(block) if drawn else None
            for member, source in (facts["passes"][index].get("sources") or {}).items():
                sources.setdefault(member, source)
        return blocks, sources

    # ------------------------------------------------------------------------------------- one input
    def compare(self, native: dict, python: dict) -> list[dict]:
        """Every difference of this input (empty: identical), first the record's, then settings, blocks, streams."""
        out: list[dict] = []
        if native["drawn"] != python["drawn"]:
            return [{"level": "drawn", "field": "frame", "native": native["drawn"], "python": python["drawn"]}]
        if not native["drawn"]:
            return []
        out += self._record(native["record"], python["record"])
        out += self._settings(native["settings"], python["values"])
        out += self._blocks(native, python)
        return out

    def coverage_report(self) -> dict:
        c = self.coverage
        return {**c, "settings_names": sorted(c["settings_names"]), "settings_skipped": sorted(c["settings_skipped"])}

    def _record(self, native: bytes, python: bytes) -> list[dict]:
        self.coverage["record_frames"] += 1
        if native == python:
            return []
        if len(native) != len(python):
            return [{"level": "record", "field": "(size)", "native": len(native), "python": len(python)}]
        a, b = self.schema.layout.unpack(native), self.schema.layout.unpack(python)
        for f in self.schema.layout.fields:
            if native[f.offset:f.offset + f.size] != python[f.offset:f.offset + f.size]:
                x, y = a[f.name], b[f.name]
                if f.kind == "f32":
                    x = bytes(native[f.offset:f.offset + f.size])
                    y = bytes(python[f.offset:f.offset + f.size])
                index, vx, vy = _differing_element(x, y)
                return [{"level": "record", "field": f.name, "element": index, "native": _show(vx),
                         "python": _show(vy)}]
        return [{"level": "record", "field": "(padding)", "native": None, "python": None}]

    def _settings(self, native: dict, python: dict) -> list[dict]:
        positional = self.declaration.positional
        out = []
        self.coverage["settings_frames"] += 1
        for name in sorted(native):
            if name in positional:
                continue
            if name not in python:
                self.coverage["settings_skipped"].add(name)      # delivered, not held by the Python renderer
                continue
            self.coverage["settings_names"].add(name)
            a = json.dumps(_setting_view(self.declaration, name, native[name]))
            b = json.dumps(_setting_view(self.declaration, name, python[name]))
            if a != b:
                out.append({"level": "settings", "field": name, "native": json.loads(a), "python": json.loads(b)})
        return out[:1] if out else []

    def _blocks(self, native: dict, python: dict) -> list[dict]:
        out = []
        native_blocks, sources = native["blocks"], native["sources"]
        if self.core is None:
            return out
        decoded = self.schema.decode(native["record"])
        logical = python["logical"]
        for name, members in self.layouts.items():
            n, p = native_blocks.get(name), python["blocks"].get(name)
            if (n is None) != (p is None):
                out.append({"level": "block", "pass": name, "field": "(pass drawn)", "native": n is not None,
                            "python": p is not None})
                continue
            if n is None:
                continue
            frames = self.coverage["pass_frames"]
            frames[name] = frames.get(name, 0) + 1
            covered = self.coverage["member_bytes"]
            for member, (offset, size, glsl_type) in members.items():
                if member in self.declaration.positional:
                    continue
                spans = self.declaration.read_spans(name, member, size, decoded, logical) \
                    if self.declaration.read_spans else None
                spans = [(0, size)] if spans is None else spans
                key = f"{name}.{member}"
                covered[key] = covered.get(key, 0) + sum(hi - lo for lo, hi in spans)
                for lo, hi in spans:
                    a, b = n[offset + lo:offset + hi], p[offset + lo:offset + hi]
                    if a != b:
                        at = _first_word(n, p, offset + lo, offset + hi)
                        fmt = _word(glsl_type)
                        value = (lambda data: struct.unpack_from(fmt, data, at)[0] if at + 4 <= len(data) else None)
                        out.append({"level": "block", "pass": name, "field": member, "element": (at - offset) // 4,
                                    "source": sources.get(member), "native": _show(value(n)),
                                    "python": _show(value(p))})
                        break
                if out and out[-1].get("pass") == name and out[-1]["field"] == member:
                    break
        for stream, (used, _path, _attribute) in self.declaration.streams.items():
            count = int(decoded[used])
            f = self.schema.layout.field(stream)
            n = bytes(native["record"][f.offset:f.offset + 4 * count])
            p = python["uploads"].get(stream)
            if count == 0 and p is None:
                continue
            c = self.coverage
            c["stream_frames"][stream] = c["stream_frames"].get(stream, 0) + 1
            c["stream_bytes"][stream] = c["stream_bytes"].get(stream, 0) + len(n)
            if p is None or n != p:
                index, x, y = _differing_element(n, p or b"")
                out.append({"level": "stream", "field": stream, "element": index, "native": _show(x),
                            "python": _show(y), "native_floats": count,
                            "python_floats": None if p is None else len(p) // 4})
        return out


def _setting_view(declaration: LMode, name: str, value):
    """A setting as the compare reads it: its plain value, at 32-bit precision where the Python renderer holds it so
    (``LMode.f32_settings``)."""
    value = _plain(value)
    if declaration.f32_settings is None or name not in declaration.f32_settings():
        return value

    def rounded(v):
        if isinstance(v, (list, tuple)):
            return [rounded(x) for x in v]
        if isinstance(v, float):
            return struct.unpack("<f", struct.pack("<f", v))[0]
        return v

    return rounded(value)


def _show(value):
    if isinstance(value, float):
        return float.hex(value) if not math.isfinite(value) else value
    return value


# ------------------------------------------------------------------------------------- the delivery stream

def _jsonable(value):
    """``value`` as plain JSON data (mappings, sequences and numpy scalars resolved; floats kept exactly)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    item = getattr(value, "item", None)
    if callable(item) and not isinstance(value, (str, bytes)):
        return _jsonable(item())
    return value


def _record_writes(writer: Any, *sinks: Any) -> None:
    """Every write ``writer`` (a ``GeometryArenaWriter``) makes is recorded with each of ``sinks`` (a
    ``DeliveryStream``, ``NativeDigests``: their ``write``) as it is made."""
    write = writer._write

    def recording(index, number, key, payload):
        done = write(index, number, key, payload)
        if done:
            for sink in sinks:
                sink.write(index, number, key, payload)
        return done

    writer._write = recording


class FirstDifference(Exception):
    """A native-only run compared as it goes (``run(expect=...)``) reached an input whose digest is not the stored
    run's: the run stops there."""

    def __init__(self, index: int, column: str) -> None:
        super().__init__(f"input {index} differs from the stored run ({column})")
        self.index, self.column = index, column


class NativeDigests:
    """A native-only layer L run's columns (``reactivity_store``): per input, the digests of the record the core holds,
    the settings JSON it is given, the card with the target sizes and the program variant, every pass's packed block
    (program order, the module's GPU-free packer) and the geometry arena writes made for the input's frame. An input
    the native path does not draw holds zeros (its arena writes are still digested: the banks follow the take).

    The native producer of ``reactivity_store``'s one digest record (side ``native``). The cached Python reference
    (``PythonReference``, side ``python``, keyed on the Python renderer's sources) is its sibling: it digests
    ``Comparator.compare``'s view of each side into columns of their own names, and only a differing input redraws
    Python, to name the field."""

    def __init__(self) -> None:
        from tools.visualizer_replay import reactivity_store

        self._store = reactivity_store
        self.columns: dict[str, list[str]] = {name: [] for name in reactivity_store.L_COLUMNS}
        self._writes: list[bytes] = []
        self.arena = False

    def write(self, family: int, bank: int, key: tuple, payload: bytes) -> None:
        self._writes.append(struct.pack("<ii", int(family), int(bank)) + json.dumps([int(v) for v in key]).encode()
                            + bytes(payload))

    def add(self, native: dict) -> None:
        from rendering.native.mode import _card
        from rendering.native.program_values import settings_json

        digest, zero = self._store.digest, self._store.ZERO
        writes, self._writes = self._writes, []
        geometry = digest(*writes) if writes else zero
        if not native["drawn"]:
            for name in ("record", "settings", "card", "blocks"):
                self.columns[name].append(zero)
        else:
            self.columns["record"].append(digest(native["record"]))
            self.columns["settings"].append(digest(settings_json(native["settings"])))
            card = native.get("card") or {}
            sizes = json.dumps(_jsonable(native.get("sizes") or {}), sort_keys=True)
            self.columns["card"].append(digest(_card(card) if card else "", sizes,
                                               json.dumps(_jsonable(native.get("variant")))))
            parts: list[bytes | str] = []
            for name, block in (native.get("blocks") or {}).items():
                parts += [name, b"\x00" if block is None else b"\x01" + bytes(block)]
            self.columns["blocks"].append(digest(*parts))
        self.columns["geometry"].append(geometry)

    def entry(self) -> dict:
        """The run's stored columns (hex); ``geometry`` only for a mode with an arena."""
        names = [n for n in self._store.L_COLUMNS if n != "geometry" or self.arena]
        return {"inputs": len(self.columns["record"]),
                "columns": {name: "".join(self.columns[name]) for name in names}}


# ------------------------------------------------------------------------------- the cached Python reference

#: Where layer L's cached Python references are kept (the drive layout's scratch, beside rule (a)'s), one
#: ``reactivity_store`` file per mode, side ``python``.
L_CACHE = Path(r"D:\Temp\Scratch\SRPSS\fast_proof\l_references")
#: The cache's digest views (``PythonReference``): a change makes every cached run stale, never misread.
L_CACHE_FORMAT = 1
CACHE_MODES = ("auto", "cold", "warm")


class CacheMiss(ValueError):
    """``cache="warm"`` with no cached Python reference of this run (none stored, or made of other run inputs)."""


#: The judge: its code shapes no cached digest's input (a change to it keeps the cache), so the closure stops there.
_JUDGE = ("Comparator", "PythonReference")
_PLAIN = (str, int, float, bool, type(None))


def _plain_view(value) -> str | None:
    """A module value as a stable text (sets sorted), or None for anything but plain data (a path, a declaration,
    a module): those are not what a digest is made of."""
    if isinstance(value, _PLAIN):
        return repr(value)
    if isinstance(value, (tuple, list)):
        items = [_plain_view(item) for item in value]
        return None if None in items else "[" + ", ".join(items) + "]"
    if isinstance(value, (set, frozenset)):
        items = [_plain_view(item) for item in value]
        return None if None in items else "{" + ", ".join(sorted(items)) + "}"
    if isinstance(value, dict):
        items = [(_plain_view(k), _plain_view(v)) for k, v in value.items()]
        return None if any(None in pair for pair in items) else "{" + ", ".join(f"{k}: {v}" for k, v in items) + "}"
    return None


def _module_closure(pieces) -> list[tuple[str, str]]:
    """Each piece's source and, transitively, this module's globals it names: a function or class by its source, plain
    data by its value (``_plain_view``: ``_NEON_COUNTED``, ``_NEON_DRAW_SCOPED``). Another module's objects are not
    followed (a repository file the Python draws read is in the drawing set), nor the judge (``_JUDGE``)."""
    import inspect
    import types

    namespace = sys.modules[__name__].__dict__

    def codes_of(obj) -> list:
        if isinstance(obj, types.FunctionType):
            return [obj.__code__]
        found = []
        for member in vars(obj).values():
            member = getattr(member, "__func__", None) or getattr(member, "fget", None) or member
            if isinstance(member, types.FunctionType):
                found.append(member.__code__)
        return found

    def names_of(code) -> set[str]:
        found = set(code.co_names)
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                found |= names_of(const)
        return found

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    todo = [(piece.__qualname__ + (f"#{index}" if piece.__name__ == "<lambda>" else ""), piece)
            for index, piece in enumerate(pieces)]
    while todo:
        name, obj = todo.pop(0)
        if name in seen:
            continue
        seen.add(name)
        out.append((name, inspect.getsource(obj)))
        referenced: set[str] = set()
        for code in codes_of(obj):
            referenced |= names_of(code)
        for other in sorted(referenced - seen):
            value = namespace.get(other)
            if isinstance(value, (types.FunctionType, type)):
                if value.__module__ == __name__ and other not in _JUDGE:
                    todo.append((other, value))
            elif other in namespace:
                text = _plain_view(value)
                if text is not None:
                    seen.add(other)
                    out.append((other, text))
    return out


def _harness_drawing() -> list[tuple[str, str]]:
    """The harness code that draws the Python side (how its frame is made, its recording GL and stand-ins), by source,
    with what it names in this module (``_module_closure``): part of what draws the reference, unlike the judge
    (``Comparator``, ``PythonReference``), whose change keeps it."""
    pieces = [IdentityMirror._python, IdentityMirror._reference_record, RecordingPython, _NullGL, _NullQuery,
              WaveformPython, ExtrudedBubblePython, NeonLakePython, _neon_native_layout, _neon_setting, ExtrudedSpectrumPython,
              SpherePython,
              _NullSceneTarget, _RecordingStreamRing, _oscilloscope_stand_ins]
    return _module_closure(pieces)


def _digest_view(mode: str) -> list[tuple[str, str]]:
    """What the mode's declaration makes the cached digests of (``PythonReference``): its read spans (which bytes of
    each block are digested), its positional members (left out), its f32 settings (the precision a setting is digested
    at), its streams and its drawn test, each with what it names in this module (``_module_closure``)."""
    declaration = MODES[mode]
    out = [("positional", _plain_view(sorted(declaration.positional))),
           ("streams", _plain_view({k: list(v) for k, v in sorted(declaration.streams.items())})),
           ("f32_settings", _plain_view(sorted(declaration.f32_settings())) if declaration.f32_settings else "None")]
    functions = [f for f in (declaration.read_spans, declaration.f32_settings, declaration.drawn) if f is not None]
    return out + [(f"{mode}.{name}", text) for name, text in _module_closure(functions)]


def l_source_key(files, mode: str) -> str | None:
    """The key a cached Python reference of ``mode`` is read under: the bytes of the repository files its Python draws
    used (``python_references.recording``, the drawing set of the runs it holds), the composed text of every shader the
    Python renderers compile, the harness's drawing code (``_harness_drawing``), the mode's digest view
    (``_digest_view``: its read spans and the like change the digests stored) and the cache's format. Never the judge's
    code. None: no recorded file, or one is gone (the cache is stale)."""
    import hashlib

    from tools.visualizer_replay import python_references

    files = sorted(files)
    drawn = python_references.drawing_digest(files) if files else None
    if drawn is None:
        return None
    key = hashlib.sha256(f"layer L python reference {L_CACHE_FORMAT}\0{drawn}\0".encode())
    for name, text in python_references._composed_shaders() + _harness_drawing() + _digest_view(mode):
        key.update(name.encode() + b"\0" + text.encode() + b"\0")
    return key.hexdigest()


def _open_cache(cache: str, mode: str, clip: Any, settings: dict, seconds: float, switch_input: int, run: str,
                placement: str, cache_dir: Path | None) -> dict:
    """The cache's state for one run: ``warm`` with its stored entry, or ``cold``. A stored document whose recorded
    sources changed is stale (``StaleStore``: refused warm, replaced cold); a warm run with no entry made of this run's
    inputs (the clip's frames, the settings, the take length) is a ``CacheMiss``."""
    from tools.visualizer_replay import python_references
    from tools.visualizer_replay import reactivity_store as rs

    file = rs.path(mode, "L", store=Path(cache_dir) if cache_dir is not None else L_CACHE)
    key = rs.run_key(clip.name, run, placement) + f"|{float(seconds):g}s"
    made_of = {"format": L_CACHE_FORMAT, "clip_digest": python_references.clip_digest(clip.frames),
               "settings": rs.digest(json.dumps(settings, sort_keys=True, default=str)),
               "seconds": float(seconds), "switch_input": int(switch_input)}
    scripted = SCRIPTED_RUNS.get(mode, {}).get(run)
    if scripted is not None:
        # A scripted run's edits are its inputs too: the script's code and data (``_module_closure``).
        made_of["script"] = rs.digest(*(part for pair in _module_closure([scripted]) for part in pair))
    from tools.visualizer_replay import owner_worker_gate as gate

    reflect = gate.rig_reflect_source(mode)
    if reflect is not None:
        made_of["rig_reflect"] = rs.digest(reflect)
    document, stale = None, None
    if file.is_file():
        document = rs.load(file)
        try:
            rs.check(document, side="python",
                     source_key=l_source_key((document.get("drawing") or {}).get("files") or (), mode))
        except rs.StaleStore as error:
            if cache == "warm":
                raise rs.StaleStore(f"{file}: the cached Python reference is stale (a recorded drawing source or "
                                    f"composed shader changed since it was stored): {error}; rerun cold") from None
            document, stale = None, str(error)
    entry = ((document or {}).get("runs") or {}).get(key)
    fits = entry is not None and entry.get("made_of") == made_of
    if cache == "warm" and not fits:
        raise CacheMiss(f"{file} holds no cached Python reference of {key}"
                        + (" made of this run's inputs" if entry is not None else "") + ": run it cold first")
    state = "warm" if cache != "cold" and fits else "cold"
    return {"state": state, "mode": mode, "file": file, "key": key, "made_of": made_of, "document": document,
            "entry": entry if state == "warm" else None, "stale": stale}


def _store_cache(cached: dict, entry: dict, files) -> int:
    """A cold run's entry put into its document (created, or a stale one replaced); the drawing set is the union of
    the document's runs', and the document rekeyed on it. The file's size in bytes."""
    from tools.visualizer_replay import reactivity_store as rs

    document = cached["document"]
    if document is None:
        document = {"format": rs.FORMAT, "mode": cached["mode"], "layer": "L", "api": None,
                    "side": "python", "digest_bytes": rs.DIGEST_BYTES, "runs": {}}
    union = sorted(set((document.get("drawing") or {}).get("files") or ()) | set(files))
    document["drawing"] = {"files": union}
    document["source_key"] = l_source_key(union, cached["mode"])
    document["runs"][cached["key"]] = dict(entry, stored=time.strftime("%Y-%m-%d %H:%M:%S"))
    return rs.save(cached["file"], document)


class PythonReference:
    """Layer L's cached Python reference of one run (``reactivity_store``'s digest record, side ``python``, keyed on
    ``l_source_key``): per input, digests of ``Comparator.compare``'s view of the Python side. A cold run (the Python
    renderer drawing every input, as ever) stores them as it compares (``add``); a warm run digests the native side the
    same way (``matches``) and redraws Python only at an input whose digests differ, where ``Comparator.compare`` names
    the field (and stays the authority: a digest difference it does not confirm is counted, not failed).

    Columns: ``record`` (the record the Python side encodes), ``settings`` (the values it holds for the settings the
    route delivered, each as ``Comparator._settings`` writes it), ``settings_names`` (which delivered names it held and
    which it did not: the ``settings_names`` table), ``blocks`` (each pass's bound block over the bytes its shader reads,
    the read spans from the Python side's own record) and ``streams`` (each stream's upload). An input the Python
    side does not draw holds zeros."""

    COLUMNS = ("record", "settings", "settings_names", "blocks", "streams")

    def __init__(self, comparator: "Comparator", entry: dict | None = None) -> None:
        from tools.visualizer_replay import reactivity_store

        self.rs = reactivity_store
        self.comparator = comparator
        self.declaration = comparator.declaration
        self.schema = comparator.schema
        self.columns: dict[str, list[str]] = {name: [] for name in self.COLUMNS}
        self.names: dict[str, dict] = {}
        if entry is not None:
            self.columns = {name: reactivity_store.split(entry["columns"][name]) for name in self.COLUMNS}
            self.names = dict(entry["settings_names"])

    # ------------------------------------------------------------------------------------ one side's view
    def _settings(self, values: dict, names) -> str:
        parts: list[str] = []
        for name in names:
            parts += [name, json.dumps(_setting_view(self.declaration, name, values[name]))]
        return self.rs.digest(*parts)

    def _blocks(self, blocks: dict, decoded: dict, logical: Any, cover: dict | None = None) -> str:
        declaration = self.declaration
        parts: list[bytes | str] = []
        for name, members in self.comparator.layouts.items():
            block = blocks.get(name)
            if block is None:
                parts += [name, b"\x00"]
                continue
            parts += [name, b"\x01"]
            if cover is not None:
                cover["pass_frames"][name] = cover["pass_frames"].get(name, 0) + 1
            for member, (offset, size, _glsl_type) in members.items():
                if member in declaration.positional:
                    continue
                spans = declaration.read_spans(name, member, size, decoded, logical) \
                    if declaration.read_spans else None
                spans = [(0, size)] if spans is None else spans
                if cover is not None:
                    key = f"{name}.{member}"
                    cover["member_bytes"][key] = cover["member_bytes"].get(key, 0) + sum(hi - lo for lo, hi in spans)
                parts.append(member)
                for lo, hi in spans:
                    parts += [struct.pack("<ii", lo, hi), block[offset + lo:offset + hi]]
        return self.rs.digest(*parts)

    def _streams(self, decoded: dict, record: bytes, uploads: dict | None, cover: dict | None = None) -> str:
        """``uploads`` None: the native side's view (each stream's used bytes of the record)."""
        parts: list[bytes | str] = []
        for stream, (used, _path, _attribute) in self.declaration.streams.items():
            count = int(decoded[used])
            if uploads is None:
                if count == 0:
                    parts += [stream, b"\x00"]
                    continue
                f = self.schema.layout.field(stream)
                data = bytes(record[f.offset:f.offset + 4 * count])
                if cover is not None:
                    cover["stream_frames"][stream] = cover["stream_frames"].get(stream, 0) + 1
                    cover["stream_bytes"][stream] = cover["stream_bytes"].get(stream, 0) + len(data)
                parts += [stream, b"\x01" + data]
                continue
            p = uploads.get(stream)
            parts += [stream, b"\x00" if count == 0 and p is None else b"\x02" if p is None else b"\x01" + bytes(p)]
        return self.rs.digest(*parts)

    # ------------------------------------------------------------------------------------------ cold
    def add(self, native: dict, python: dict) -> None:
        """One input's Python-side digests (``native``: only the names of the settings the route delivered)."""
        if not python["drawn"]:
            for name in self.COLUMNS:
                self.columns[name].append(self.rs.ZERO)
            return
        positional = self.declaration.positional
        delivered = [n for n in sorted(native.get("settings") or {}) if n not in positional] if native["drawn"] else []
        values = python["values"]
        names = {"compared": [n for n in delivered if n in values], "skipped": [n for n in delivered if n not in values]}
        names_key = self.rs.digest(json.dumps(names, sort_keys=True))
        self.names.setdefault(names_key, names)
        record = python["record"]
        decoded = self.schema.decode(record)
        self.columns["record"].append(self.rs.digest(record))
        self.columns["settings"].append(self._settings(values, names["compared"]))
        self.columns["settings_names"].append(names_key)
        self.columns["blocks"].append(self._blocks(python["blocks"], decoded, python["logical"]))
        self.columns["streams"].append(self._streams(decoded, record, python["uploads"]))

    def entry(self) -> dict:
        return {"inputs": len(self.columns["record"]),
                "columns": {name: "".join(values) for name, values in self.columns.items()},
                "settings_names": dict(self.names)}

    # ------------------------------------------------------------------------------------------ warm
    def matches(self, index: int, native: dict, logical: Any, coverage: dict) -> bool:
        """Whether the native side's view of input ``index`` is the stored Python side's; on a match the coverage the
        compare would have counted is counted (``coverage``: ``Comparator.coverage``)."""
        if index >= len(self.columns["record"]):
            return False
        stored = {name: self.columns[name][index] for name in self.COLUMNS}
        zero = self.rs.ZERO
        if not native["drawn"]:
            return stored["record"] == zero                      # undrawn on both: identical
        if stored["record"] == zero or logical is None:
            return False
        names = self.names.get(stored["settings_names"])
        settings, record = native["settings"], native["record"]
        positional = self.declaration.positional
        if names is None or {n for n in settings if n not in positional} != set(names["compared"]) | set(
                names["skipped"]):
            return False                                          # another set of delivered names: compare it live
        if self.rs.digest(record) != stored["record"] or any(n not in settings for n in names["compared"]):
            return False
        if self._settings(settings, names["compared"]) != stored["settings"]:
            return False
        decoded = self.schema.decode(record)
        cover: dict = {"pass_frames": {}, "member_bytes": {}, "stream_frames": {}, "stream_bytes": {}}
        if self._blocks(native["blocks"], decoded, logical, cover) != stored["blocks"]:
            return False
        if self._streams(decoded, record, None, cover) != stored["streams"]:
            return False
        coverage["record_frames"] += 1
        coverage["settings_frames"] += 1
        coverage["settings_names"].update(names["compared"])
        coverage["settings_skipped"].update(names["skipped"])
        for name, counted in cover.items():
            for key, value in counted.items():
                coverage[name][key] = coverage[name].get(key, 0) + value
        return True


class DeliveryStream:
    """What the product's route delivered to the native core, input by input (fast-proof part 2 step 4b): the record
    the core holds, the settings, the card and the target sizes, each written when it changes, and whether the native
    side draws. ``deliveries.jsonl`` holds one line per input; ``records.bin`` the records, each stored once per change
    (the line names its offset). A native-only player (``native_stream_player.py``) replays it on either API.

    Format 2 (a mode with a geometry arena, Extruded Bubble's drift, N5.6 D3): the header names the arena's layout and
    its writer's key namespace (``arena``: families, bank bytes, namespace), and a line's ``geometry`` lists the arena
    writes made for that input's frame before its record (``[family, bank, key words, offset, size]``, the payload at
    ``offset`` in ``geometry.bin``). A window's first line holds every bank live then."""

    def __init__(self, folder: Path, mode: str, keep: tuple[int, int] | None = None,
                 arena: dict | None = None) -> None:
        """``keep``: only the inputs in ``[start, end)`` are written (a window run), the first with its whole state.
        ``arena``: the geometry arena's layout and writer namespace (format 2; ``write`` records each write)."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lines = (self.folder / "deliveries.jsonl").open("w", encoding="utf-8")
        self._records = (self.folder / "records.bin").open("wb")
        self._geometry = (self.folder / "geometry.bin").open("wb") if arena is not None else None
        self._writes: list[tuple[int, int, tuple, bytes]] = []
        self._banks: dict[tuple[int, int], tuple[tuple, bytes]] = {}     # every bank's live key and payload
        self._started = False
        self._last: dict = {}
        self._keep = keep
        header: dict = {"mode": mode, "format": 1 if arena is None else 2, "keep": keep}
        if arena is not None:
            header["arena"] = dict(arena)
        self._lines.write(json.dumps(header) + "\n")

    def write(self, family: int, bank: int, key: tuple, payload: bytes) -> None:
        """One arena write of the coming input's frame (``GeometryArenaWriter._write``'s arguments)."""
        entry = (int(family), int(bank), tuple(int(v) for v in key), bytes(payload))
        self._writes.append(entry)
        self._banks[entry[:2]] = entry[2:]

    def _geometry_line(self) -> list:
        writes, self._writes = self._writes, []
        if not self._started:
            self._started = True
            writes = [(family, bank, key, payload) for (family, bank), (key, payload) in sorted(self._banks.items())]
        out = []
        for family, bank, key, payload in writes:
            out.append([family, bank, list(key), self._geometry.tell(), len(payload)])
            self._geometry.write(payload)
        return out

    def add(self, index: int, native: dict) -> None:
        if self._keep is not None and not self._keep[0] <= index < self._keep[1]:
            self._writes = []                    # the banks still follow every write (a window's first line)
            return
        line: dict = {"input": index, "drawn": bool(native["drawn"])}
        if self._geometry is not None:
            geometry = self._geometry_line()
            if geometry:
                line["geometry"] = geometry
        if native["drawn"]:
            record = native["record"]
            if record is not self._last.get("record_object") and record != self._last.get("record"):
                line["record"] = [self._records.tell(), len(record)]
                self._records.write(record)
                self._last["record"] = record
            self._last["record_object"] = record
            for key in ("settings", "card", "sizes"):
                value = json.loads(json.dumps(_jsonable(native.get(key) or {})))
                if value != self._last.get(key):
                    line[key] = value
                    self._last[key] = value
            if native.get("variant") is not None and native["variant"] != self._last.get("variant"):
                line["variant"] = self._last["variant"] = list(native["variant"])
        self._lines.write(json.dumps(line) + "\n")

    def close(self) -> None:
        self._lines.close()
        self._records.close()
        if self._geometry is not None:
            self._geometry.close()


# --------------------------------------------------------------------------------------------- the mirror

class IdentityMirror:
    """``owner_worker_gate.identity_run``'s scene mirror for layer L: attaches the product's route to the owner's own
    item, and at each input compares the two paths (``Comparator``)."""

    def __init__(self, declaration: LMode, core: Any, *, switch_input: int, out: Path | None,
                 controls: tuple[tuple[str, int], ...] = (), native_only: bool = False) -> None:
        self.declaration = declaration
        self.comparator = Comparator(declaration, core)
        #: ``native_only``: no Python renderer; each input's native side digested (``NativeDigests``) instead.
        self.native_only = bool(native_only)
        self.digests = NativeDigests() if native_only else None
        self.python = None if native_only else (declaration.python or RecordingPython)(declaration)
        self.switch_input = int(switch_input)
        self.out = out
        self.controls = dict((kind, at) for kind, at in controls)
        self.applied: dict[str, int] = {}
        self.route: Any = None
        self.item: Any = None
        self.index = 0
        self._core_record: bytes | None = None
        self._core_revision: Any = None
        self._python_snapshot: Any = None
        self.mismatches: list[dict] = []
        self.counts = {name: {"expected": 0, "compared": 0, "both_undrawn": 0, "mismatched": 0}
                       for name in ("first", "second", "switch")}
        self.started = time.perf_counter()
        self.route_failures = 0
        self.publications = 0
        self.refused_by_core = 0
        self.refused_by_node = 0
        #: ``DeliveryStream``: what reached the native core per input, kept for a native-only replay (step 4b).
        self.deliveries: DeliveryStream | None = None
        #: The cached Python reference (``run(cache=...)``): ``collect`` gathers a cold run's (its draws recorded by
        #: ``recorder``, a paused ``python_references.recording``), ``reference`` is a warm run's stored one.
        self.collect: PythonReference | None = None
        self.reference: PythonReference | None = None
        self.recorder: Any = None
        self.python_draws = 0
        self.redrawn: list[int] = []
        self.disagreements = 0

    # ---------------------------------------------------------------------------------- the route's edges
    def bound(self, identity) -> None:
        self._core_record = None
        self._python_snapshot = None

    def dropped(self) -> None:
        self._core_record = None
        self._python_snapshot = None

    def published(self, snapshot, payload: bytes, flags: int) -> None:
        from core.visualizer_engine import packet_abi
        from rendering.quick.visualizer.render_contract import snapshot_is_render_admissible

        self.publications += 1
        # The core's admission (stream_source.cpp): a present frame, and a playing one only from its current source.
        admitted = bool(flags & packet_abi.FLAG_PRESENT_FRAME) and (
            not flags & packet_abi.FLAG_PLAYING or bool(flags & packet_abi.FLAG_SOURCE_CURRENT))
        if admitted:
            record = payload
            at = self.controls.get("ulp")
            if at is not None and "ulp" not in self.applied and self.index >= at:
                record = self._perturbed(record)
                self.applied["ulp"] = self.index
            at = self.controls.get("drop")
            if at is not None and "drop" not in self.applied and self.index >= at:
                self.applied["drop"] = self.index         # the core never receives this frame
            else:
                self._core_record = record
        else:
            self.refused_by_core += 1
        if snapshot_is_render_admissible(snapshot):
            self._python_snapshot = snapshot
        else:
            self.refused_by_node += 1

    def _perturbed(self, record: bytes) -> bytes:
        f = self.comparator.schema.layout.field(self.declaration.ulp_field)
        out = bytearray(record)
        value = struct.unpack_from("<d", out, f.offset)[0]
        struct.pack_into("<d", out, f.offset, math.nextafter(value, math.inf))
        return bytes(out)

    # --------------------------------------------------------------------------------- identity_run's mirror
    def attach(self, runtime: Any) -> None:
        from tools.visualizer_replay.owner_render_parity import DISPLAY

        scene = runtime.scene_controller
        self.item = scene._ensure_visualizer_items()
        dpr = float(runtime.window.devicePixelRatio())
        from tools.visualizer_replay import owner_render_parity

        owner_render_parity._PLACED["dpr"] = dpr          # a half-pixel placement's grid (card_placement)
        Route = _route_class()
        self.route = Route(_Core(), self.item.parentItem())
        self.route.metrics = ((float(DISPLAY[0]), float(DISPLAY[1])), (round(DISPLAY[0] * dpr), round(DISPLAY[1] * dpr)))
        self.route.observer = self
        self.item.attach_native_route(self.route)
        self.route.prepare()

    def frame(self, index: int) -> dict:
        self.index = index
        if self.native_only:
            return self._native_frame(index)
        if self.reference is not None:
            return self._warm_frame(index)
        native, python = self._native(), self._drawn_python()
        if self.deliveries is not None:
            self.deliveries.add(index, native)
        if self.collect is not None:
            self.collect.add(native, python)
        return self._judged(index, native, python, self.comparator.compare(native, python))

    def _drawn_python(self) -> dict:
        """The Python side of this input, its draw recorded when a cold cached run records its sources."""
        self.python_draws += 1
        if self.recorder is None:
            return self._python()
        self.recorder.resume()
        try:
            return self._python()
        finally:
            self.recorder.pause()

    def _warm_frame(self, index: int) -> dict:
        """A warm cached input: the native side against the stored Python side's digests; Python is drawn only where
        they differ, and the compare names the field (the run stops there)."""
        native = self._native()
        if self.deliveries is not None:
            self.deliveries.add(index, native)
        logical = getattr(self._python_snapshot, "logical", None)
        if self.reference.matches(index, native, logical, self.comparator.coverage):
            return self._judged(index, native, None, [])
        self.redrawn.append(index)
        python = self._drawn_python()
        differences = self.comparator.compare(native, python)
        result = self._judged(index, native, python, differences)
        if differences:
            raise FirstDifference(index, differences[0]["level"])
        self.disagreements += 1             # the digests differed and the compare found nothing: it is the authority
        return result

    def _judged(self, index: int, native: dict, python: dict | None, differences: list[dict]) -> dict:
        part =("first" if index < self.switch_input // 2 else "second") if index < self.switch_input else "switch"
        counts = self.counts[part]
        counts["expected"] += 1
        if differences:
            counts["mismatched"] += 1
            entry = {"input": index, "half": part, "first": differences[0], "levels": sorted({d["level"] for d in differences}),
                     "differences": differences[:6], "native_revision": native.get("revision"),
                     "python_revision": python.get("revision")}
            self.mismatches.append(entry)
            self._progress({"mismatch": entry})
        elif native["drawn"]:
            counts["compared"] += 1
        else:
            counts["both_undrawn"] += 1
        self.index = index + 1
        if (index + 1) % PROGRESS_EVERY == 0:
            self._progress({"inputs": index + 1, "counts": self.counts, "mismatches": len(self.mismatches),
                            "elapsed_s": round(time.perf_counter() - self.started, 1)})
            self.write_report({"partial": True})
        return {"input": index, "identical": not differences}

    def _native_frame(self, index: int) -> dict:
        """A native-only input: what reached the core digested (``NativeDigests.add``), no Python renderer."""
        native = self._native()
        if self.deliveries is not None:
            self.deliveries.add(index, native)
        self.digests.add(native)
        expect = getattr(self, "expect", None)
        if expect is not None:
            # A compare against a stored run stops at its first differing input (a fail needs no more frames).
            for name, stored in expect.items():
                if index >= len(stored) or self.digests.columns[name][index] != stored[index]:
                    raise FirstDifference(index, name)
        part = ("first" if index < self.switch_input // 2 else "second") if index < self.switch_input else "switch"
        counts = self.counts[part]
        counts["expected"] += 1
        counts["compared" if native["drawn"] else "both_undrawn"] += 1
        self.index = index + 1
        if (index + 1) % PROGRESS_EVERY == 0:
            self._progress({"inputs": index + 1, "counts": self.counts,
                            "elapsed_s": round(time.perf_counter() - self.started, 1)})
        return {"input": index, "identical": True}

    def _native(self) -> dict:
        route = self.route
        mode = self.declaration.mode_id
        bound = route is not None and route.identity is not None and str(route.identity.mode_id) == mode
        content = route._content if bound else None
        item = getattr(content, "item", None)
        shown = bool(item is not None and item.composite.visible and route._placed is not None)
        if not (bound and shown and self._core_record is not None and item.settings_values is not None
                and item.card_values is not None):
            return {"drawn": False}
        if self.declaration.drawn is not None and not self.declaration.drawn(
                self.comparator.schema.decode(self._core_record)):
            return {"drawn": False}                       # shown, but the program draws no pass this frame
        settings, card = item.settings_values, item.card_values
        sizes = dict(getattr(content, "_sizes", None) or {})
        at = self.controls.get("setting")
        if at is not None and "setting" not in self.applied and self.index >= at:
            # The settings control: the first numeric delivered setting (by name) raised by 0.25 for this frame.
            name = next(n for n in sorted(settings) if isinstance(settings[n], (int, float))
                        and not isinstance(settings[n], bool) and n not in self.declaration.positional)
            settings = dict(settings, **{name: float(settings[name]) + 0.25})
            self.applied["setting"] = self.index
            self.applied["setting_name"] = name
        blocks, sources = self.comparator.native_blocks(self._core_record, settings, card, sizes,
                                                        getattr(content, "_program_variant", None))
        at = self.controls.get("block")
        if at is not None and "block" not in self.applied and self.index >= at and blocks:
            # The block control: one packed member of the first drawn pass with a float member raised by 1.0 for this
            # frame (u_dpr where the pass has it, as audit 9 ran it; else its first float member).
            def floats(name):
                return [m for m, (_o, _s, t) in self.comparator.layouts[name].items()
                        if t == "float" and m not in self.declaration.positional]

            pass_name = next(n for n, b in blocks.items() if b is not None and n in self.comparator.layouts
                             and ("u_dpr" in self.comparator.layouts[n] or floats(n)))
            members = self.comparator.layouts[pass_name]
            member = "u_dpr" if "u_dpr" in members else floats(pass_name)[0]
            offset = members[member][0]
            data = bytearray(blocks[pass_name])
            struct.pack_into("<f", data, offset, struct.unpack_from("<f", data, offset)[0] + 1.0)
            blocks = dict(blocks, **{pass_name: bytes(data)})
            self.applied["block"] = self.index
            self.applied["block_member"] = f"{pass_name}.{member}"
        revision = getattr(route._snapshot, "logical_revision", None)
        variant = getattr(content, "_program_variant", None)
        return {"drawn": True, "record": self._core_record, "settings": settings, "card": card, "blocks": blocks,
                "sources": sources, "revision": revision, "sizes": sizes,
                "variant": list(variant) if isinstance(variant, (tuple, list)) else variant}

    def _python(self) -> dict:
        import dataclasses

        from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame, scene_faded_snapshot

        item = self.item
        snapshot = self._python_snapshot
        presentation = getattr(item, "presentation", None)
        identity = getattr(item, "render_identity", None)
        if (snapshot is None or presentation is None or identity is None
                or str(identity.mode_id) != self.declaration.mode_id):
            return {"drawn": False}
        # The scene's opacity folded into the drawn content fade, as the Python node folds it at its draw
        # (``VisualizerRenderNode.render``) and the native route at its sync (R-242): a reveal's first inputs.
        snapshot = scene_faded_snapshot(snapshot, float(getattr(item, "scene_opacity", 1.0)))
        width, height = float(presentation.outer_rect[2]), float(presentation.outer_rect[3])
        if min(width, height) <= 0.0:
            return {"drawn": False}
        (window_w, window_h), pixels = self.route.metrics
        x, y = (float(v) for v in presentation.outer_rect[:2])
        matrix = tuple(struct.unpack("<16f", struct.pack(
            "<16f", 2.0 / window_w, 0.0, 0.0, 0.0, 0.0, -2.0 / window_h, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0,
            -1.0 + 2.0 * x / window_w, 1.0 - 2.0 * y / window_h, 0.0, 1.0)))
        frame = QuickVisualizerRenderFrame(snapshot=snapshot, viewport=(0, 0, int(pixels[0]), int(pixels[1])),
                                           logical_size=(width, height), matrix_values=matrix, quad_vao=1)
        drawn = self.python.draw(frame)
        if not drawn["blocks"]:
            return {"drawn": False}
        del dataclasses
        return {"drawn": True, "record": self._reference_record(snapshot), "logical": snapshot.logical,
                "revision": snapshot.logical_revision, **drawn}

    def _reference_record(self, snapshot: Any) -> bytes:
        """The Python side's record. With a geometry arena (``reference_drift``, Extruded Bubble's), its drift fields
        are projected by a drift side of its own over the same arena: the route's projector has already taken newer
        frames than the drawn snapshot's, and a projector's serial never goes back."""
        drift = getattr(self, "reference_drift", None)
        if drift is None:
            return self.comparator.schema.encode_drawn(snapshot)
        from core.visualizer_engine import extruded_bubble_native_schema as ebs

        saved, ebs.DRIFT = ebs.DRIFT, drift
        try:
            return self.comparator.schema.encode_drawn(snapshot)
        finally:
            ebs.DRIFT = saved

    def close(self) -> None:
        if self.route is not None:
            self.route_failures = int(self.route.failures)
        if self.python is not None:
            self.python.close()

    # ------------------------------------------------------------------------------------------ output
    def _progress(self, line: dict) -> None:
        if self.out is None:
            return
        with (self.out / PROGRESS_NAME).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(line, default=str) + "\n")

    def summary(self) -> dict:
        halves = {}
        for name, counts in self.counts.items():
            judged = counts["compared"] + counts["both_undrawn"]
            halves[name] = {**counts, "judged": judged}
        return {"halves": halves, "mismatching_frames": len(self.mismatches), "publications": self.publications,
                "refused_by_core": self.refused_by_core, "refused_by_node": self.refused_by_node,
                "route_failures": self.route_failures, "controls_applied": dict(self.applied),
                "coverage": self.comparator.coverage_report(),
                "elapsed_s": round(time.perf_counter() - self.started, 1)}

    def write_report(self, extra: dict) -> None:
        if self.out is None:
            return
        report = {**getattr(self, "meta", {}), **self.summary(), **extra, "mismatches": self.mismatches}
        (self.out / REPORT_NAME).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


# --------------------------------------------------------------------------------------------------- the run

def run(mode: str, *, recording: str | None = None, seconds: float = 60.0, variant: str = "a",
        out: Path | None = None, module_dir: Path | None = None,
        controls: tuple[tuple[str, int], ...] = (), deliveries: Path | None = None,
        window: tuple[int, int] | None = None, restart: bool = False, run_key: str | None = None,
        placement: str = "display", native_only: bool = False, expect: dict | None = None,
        cache: str | None = None, cache_dir: Path | None = None) -> dict:
    """Layer L of ``mode`` over a take (``recording``, its first ``seconds``; None: the shipped Studio clip, a smoke
    check only). ``module_dir``: the native module (its GPU-free block packer); None: the block level is not run.
    ``placement``: the owner's card (``owner_render_parity.card_placement``; "display" the rig's own).
    ``deliveries``: a folder the run's ``DeliveryStream`` is written to (for ``native_stream_player.py``).
    ``window``: only the inputs ``[start, end)`` are written to it; the simulation still ticks every input from the
    take's first (a window is cut from one continuous run, guide section 3). ``restart``: the coverage proof's control,
    the simulation started cold at the window's first input (the script cut there; its inputs numbered from 0).
    ``run_key``: one run of the mode's widened set (``conventions_identity.mode_runs(mode, offers=True)``'s key suffix,
    e.g. ``:osc_display=0``, a Choice offer) instead of ``variant``. ``native_only``: no Python renderer; the report's
    ``digests`` hold each input's native digests (``NativeDigests``, the stored baselines' layer L) and its
    ``identical`` is None (nothing compared here: ``reactivity_store.compare_l`` judges them). ``expect`` (native only):
    a stored run's columns (name -> per-input digests); the run stops at the first input that differs, and the report's
    ``stopped_at`` names it (None: every input matched).

    ``cache`` (the cached Python reference, ``PythonReference``; None: none): ``cold`` draws Python every input and
    stores its digests (a whole run without controls), ``warm`` reads them (refused, ``CacheMiss`` or ``StaleStore``,
    when this run's is not stored or its recorded sources changed) and stops at the first input that differs,
    ``auto`` is warm when a fresh one is stored, else cold (a stale document replaced). Kept per take, run, placement
    and seconds in ``cache_dir`` (default ``L_CACHE``); not for a window, restart or native-only run."""
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate
    from widgets.spotify_visualizer import engine_worker_link

    if mode not in MODES:
        raise ValueError(f"layer L declares {sorted(MODES)}, not {mode!r}")
    core = None
    if module_dir is not None:
        from rendering.native import load

        core = load(Path(module_dir))
    clip = evidence.load_recording(recording, seconds) if recording else evidence.shipped_clip(seconds)
    scripted = SCRIPTED_RUNS.get(mode, {}).get(run_key) if run_key is not None else None
    if run_key is None or scripted is not None:
        settings = parity.section_settings(mode, variant if run_key is None else "a")
    else:
        from tools import conventions_identity

        runs = dict(conventions_identity.mode_runs(mode, True))
        if run_key not in runs:
            raise ValueError(f"{mode} has the runs {sorted(runs) + sorted(SCRIPTED_RUNS.get(mode, {}))}, "
                             f"not {run_key!r}")
        settings = runs[run_key]
    script = scripted(clip.frames, mode, settings) if scripted is not None else parity.parity_script(clip.frames, mode)
    keep = None
    if window is not None:
        start, end = (int(v) for v in window)
        keep = (start, end)
        if restart:
            # The control: everything before the window's first input dropped, so the owner starts cold there.
            positions = [i for i, (kind, _v) in enumerate(script) if kind == "input"]
            script = script[positions[start]:]
            keep = (0, end - start)
    switch_at = next(i for i, (kind, _v) in enumerate(script) if kind == "mode")
    switch_input = sum(1 for kind, _value in script[:switch_at] if kind == "input")
    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / PROGRESS_NAME).write_text("", encoding="utf-8")
    if native_only and core is None:
        raise ValueError("a native-only run digests the module's packed blocks: it needs the native module")
    cached = None
    if cache is not None:
        if cache not in CACHE_MODES:
            raise ValueError(f"cache is one of {CACHE_MODES}, not {cache!r}")
        if native_only or window is not None or restart or core is None:
            raise ValueError("the cached Python reference is a whole run's with the block level (the native module): "
                             "not a native-only, window or restart run")
        cached = _open_cache(cache, mode, clip, settings, seconds, switch_input,
                             run_key if run_key is not None else ("" if variant == "a" else ":b"), placement, cache_dir)
    mirror = IdentityMirror(MODES[mode], core, switch_input=switch_input, out=out, controls=controls,
                            native_only=native_only)
    if expect is not None:
        if not native_only:
            raise ValueError("expect compares a native-only run's digests as it goes")
        mirror.expect = expect
    stopped = None
    mirror.meta = {"mode": mode, "variant": variant, "clip": clip.name, "seconds": seconds, "native_only": native_only,
                   "clip_frames": len(clip.frames), "switch_input": switch_input,
                   "half_inputs": {"first": [0, switch_input // 2], "second": [switch_input // 2, switch_input]},
                   "block_level": core is not None, "module": None if core is None else dict(core.info),
                   "positional": dict(MODES[mode].positional), "controls": [list(c) for c in controls]}
    if run_key is not None:
        mirror.meta["run"] = run_key
    if cached is not None:
        mirror.meta["cache"] = {"state": cached["state"], "file": str(cached["file"]), "key": cached["key"],
                                "stale_replaced": cached["stale"]}
        if cached["state"] == "warm":
            mirror.reference = PythonReference(mirror.comparator, cached["entry"])
        else:
            mirror.collect = PythonReference(mirror.comparator)
    engine_worker_link.reset_run_state_for_testing()
    register = MODES[mode].register
    try:
        with contextlib.ExitStack() as stack:
            if mirror.collect is not None:
                from tools.visualizer_replay import python_references

                mirror.recorder = stack.enter_context(python_references.recording())
                mirror.recorder.pause()                   # resumed for each Python draw only (``_drawn_python``)
            arena = None
            if mode == "extruded_bubble":
                # The worker's D3 side in process (the run has no worker): the drift families named as the product's
                # are, each write recorded with the deliveries (format 2) for the native-only player. The Python
                # side's record projects through a drift side of its own (projection only, no writes).
                from core.visualizer_engine import extruded_bubble_native_schema as ebs

                if not native_only:
                    mirror.reference_drift = type("ReferenceDrift", (ebs.DriftStream,),
                                                  {"project": ebs.DriftStream.project})()
                arena = stack.enter_context(parity.in_process_drift_arena())
            if deliveries is not None:
                layout = None if arena is None else {"families": list(arena._names), "bank_bytes": arena._bank_bytes,
                                                     "namespace": arena.namespace}
                mirror.deliveries = DeliveryStream(Path(deliveries), mode, keep=keep, arena=layout)
            if arena is not None:
                sinks = [s for s in (mirror.deliveries, mirror.digests) if s is not None]
                if mirror.digests is not None:
                    mirror.digests.arena = True
                if sinks:
                    _record_writes(arena, *sinks)
            if register is not None:
                stack.enter_context(register())
            if placement != "display":
                # The owner's card at an extra placement (``owner_render_parity.EXTRA_PLACEMENTS``: an odd-sided card,
                # turned for "turnedN"): the deliveries carry that card for the stream player, which places the item
                # at its own margin (so "odd"'s half-pixel origin and overscan window are owner_render_parity's only).
                stack.enter_context(parity.card_placement(placement))
                mirror.meta["placement"] = placement
            try:
                run_report = gate.identity_run(mode, script, worker=False, supervisor=None, namespace=None,
                                               settings=settings, scene_mirror=mirror)
            except FirstDifference as difference:
                stopped = {"input": difference.index, "column": difference.column}
                run_report = {"inputs": difference.index + 1, "final_mode": None}
    finally:
        if mirror.deliveries is not None:
            mirror.deliveries.close()
    summary = mirror.summary()
    halves = summary["halves"]
    # Expected: every input of the mode's shown span (the halves); judged: compared or undrawn on both paths.
    complete = all(halves[name]["judged"] == halves[name]["expected"] > 0 for name in ("first", "second"))
    compared = sum(halves[name]["compared"] for name in ("first", "second"))
    report = {**mirror.meta, **summary, "inputs": run_report["inputs"], "final_mode": run_report["final_mode"],
              "identical": bool(complete and not mirror.mismatches and compared > 0),
              "mismatches": mirror.mismatches}
    if native_only:
        # Nothing was compared here (the Python side was not drawn): the digests are judged against a stored run.
        report.update(identical=None, complete=bool(complete and compared > 0 and stopped is None),
                      digests=mirror.digests.entry(), stopped_at=stopped)
        report.pop("coverage", None)
    if cached is not None:
        info = dict(mirror.meta["cache"], python_draws=mirror.python_draws, redrawn_inputs=mirror.redrawn[:50],
                    redrawn=len(mirror.redrawn), disagreements=mirror.disagreements, stopped_at=stopped,
                    stored_bytes=None)
        if cached["state"] == "cold":
            if controls or stopped is not None:
                info["not_stored"] = "a run with controls perturbs the native side only, but is never a reference"
            else:
                files = mirror.recorder.files()
                if files and mirror.python_draws:
                    entry = dict(mirror.collect.entry(), made_of=cached["made_of"], wall_s=summary["elapsed_s"],
                                 clip=clip.name, seconds=seconds, switch_input=switch_input)
                    info["stored_bytes"] = _store_cache(cached, entry, files)
                    info["drawing_files"] = len(files)
                else:
                    info["not_stored"] = "no Python draw was recorded"
        report["cache"] = mirror.meta["cache"] = info
    if out is not None:
        mirror.write_report({"partial": False, "identical": report["identical"], "inputs": report["inputs"],
                             "final_mode": report["final_mode"]})
    return report


#: Where a stored-baseline run's delivery streams are written for layer P (each removed once its player ran).
SCRATCH = Path("D:/Temp/Scratch/SRPSS/reactivity_baselines")


def baseline_runs(mode: str, action: str, runs, *, out: Path, module_dir: Path, store: Path | None = None,
                  layers: tuple[str, ...] = ("L",), apis: tuple[str, ...] | None = None,
                  controls: tuple[tuple[str, int], ...] = (), shader_control: str | None = None,
                  reason: str | None = None, scratch: Path | None = None, full: bool = False) -> dict:
    """The stored reactivity baselines (``reactivity_store``) of ``runs`` (``(take, run key, seconds)``), each native
    only: layer L's digests from ``run(native_only=True)`` and, with ``"P" in layers``, its delivery stream played by
    ``native_stream_player.py --store`` per API. ``action``: ``capture`` stores them, ``compare`` judges them against
    the store (byte identity on L; P by ``reactivity_store.compare_p``). The report, rewritten after every run.

    Before anything runs, ``reactivity_store.guard`` prints the runs and their estimated minutes (the measured times
    stored with the baselines) and refuses (``Refused``) a run that cannot judge, or an invocation past ten minutes
    (or of unknown cost) without ``full``, naming the scoped command."""
    import shutil
    import subprocess

    from tools.visualizer_replay import reactivity_store as rs

    # Each mode's judged backends (``reactivity_store.P_APIS``): Extruded Bubble's OpenGL floor covers its frames.
    apis = tuple(apis) if apis else rs.P_APIS[mode]
    runs = tuple(runs)
    plan = rs.guard(mode, action, runs, layers, apis, store=store, full=full)
    print(rs.describe(plan), flush=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(scratch) if scratch is not None else SCRATCH
    report: dict = {"mode": mode, "action": action, "layers": list(layers), "apis": list(apis),
                    "estimated_s": plan["total_s"],
                    "controls": [list(c) for c in controls], "shader_control": shader_control, "runs": {}}
    started = time.perf_counter()
    l_file = rs.path(mode, "L", store=store)
    stored_l = rs.check(rs.load(l_file))["runs"] if action == "compare" and "L" in layers else {}
    for take, run_key, seconds in runs:
        key = rs.run_key(take, run_key)
        entry: dict = {"take": take, "run": run_key, "seconds": seconds}
        report["runs"][key] = entry
        folder = scratch / f"{mode}_{key.replace('|', '_').replace('=', '-')}"
        if folder.exists():
            shutil.rmtree(folder)
        wants_p = "P" in layers
        old = stored_l.get(key)
        # A compare stops at the run's first input that differs from the stored run (a pass still runs every input).
        expect = None if old is None else {name: rs.split(value) for name, value in old["columns"].items()}
        t0 = time.perf_counter()
        result = run(mode, recording=take, seconds=seconds, module_dir=module_dir, controls=controls,
                     deliveries=folder if wants_p else None, run_key=run_key, native_only=True, expect=expect)
        digests = result["digests"]
        stopped = result.get("stopped_at")
        entry["L"] = {"wall_s": round(time.perf_counter() - t0, 1), "inputs": digests["inputs"],
                      "complete": result["complete"], "switch_input": result["switch_input"],
                      "stopped_at": stopped,
                      "halves": {name: {k: h[k] for k in ("expected", "compared", "both_undrawn")}
                                 for name, h in result["halves"].items()}}
        if "L" in layers:
            if action == "capture" and not result["complete"]:
                entry["L"]["error"] = "the run did not judge every input of its shown span: not stored"
            elif action == "capture":
                stored = {**digests, "seconds": seconds, "switch_input": result["switch_input"],
                          "wall_s": entry["L"]["wall_s"],                # the measured time later plans estimate by
                          "clip_frames": result["clip_frames"],
                          "module": rs.module_identity(result["module"] or {}, module_dir)}
                entry["L"]["stored_bytes"] = rs.store_run(l_file, mode=mode, layer="L", api=None, key=key,
                                                          entry=stored, reason=reason)
            else:
                if old is None:
                    entry["L"].update({"pass": False, "error": f"{l_file.name} holds no run {key!r}"})
                else:
                    columns = {name: rs.split(value) for name, value in digests["columns"].items()}
                    against = old
                    if stopped is not None:
                        # Judged over the inputs it ran: the first differing one and the count up to it.
                        width = 2 * rs.DIGEST_BYTES * digests["inputs"]
                        against = {"inputs": digests["inputs"],
                                   "columns": {name: value[:width] for name, value in old["columns"].items()}}
                    entry["L"].update(rs.compare_l(against, columns), stored_module=old.get("module"))
                    entry["L"]["pass"] = entry["L"]["identical"] and stopped is None
            print(f"[BASELINE L] {mode} {key}: {digests['inputs']} inputs in {entry['L']['wall_s']} s; "
                  + (f"stored ({entry['L'].get('stored_bytes')} bytes in {l_file.name})" if action == "capture" else
                     f"first differing input {entry['L'].get('first_differing_input')}, "
                     f"{entry['L'].get('differing_inputs')} differing"
                     + (f" (stopped there, {stopped['column']})" if stopped else "")
                     + f": {'IDENTICAL' if entry['L'].get('pass') else 'CHANGED'}"), flush=True)
        if wants_p and stopped is not None:
            # The delivery stream ends at L's first difference: P has nothing whole to play, and the run already failed.
            entry["P"] = {"pass": False, "skipped": f"layer L stopped at input {stopped['input']}", "results": None,
                          "errors": {}, "exit_code": None}
            print(f"[BASELINE P] {mode} {key}: not played ({entry['P']['skipped']})", flush=True)
            shutil.rmtree(folder, ignore_errors=True)
        elif wants_p:
            p_out = out / f"p_{key.replace('|', '_').replace('=', '-')}"
            meta = p_out / "meta.json"
            p_out.mkdir(parents=True, exist_ok=True)
            meta.write_text(json.dumps({"seconds": seconds, "switch_input": result["switch_input"]}), encoding="utf-8")
            command = [sys.executable, str(ROOT / "tools" / "visualizer_replay" / "native_stream_player.py"),
                       "--deliveries", str(folder), "--out", str(p_out), "--apis", *apis, "--store", action,
                       "--key", key, "--module-dir", str(module_dir), "--meta", str(meta)]
            if store is not None:
                command += ["--store-dir", str(store)]
            if shader_control:
                command += ["--shader-control", shader_control]
            if reason:
                command += ["--reason", reason]
            t0 = time.perf_counter()
            proc = subprocess.run(command, capture_output=True, text=True, cwd=str(ROOT))
            (p_out / "player.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
            player = p_out / "native_stream_player.json"
            played = json.loads(player.read_text(encoding="utf-8")) if player.is_file() else {}
            entry["P"] = {"wall_s": round(time.perf_counter() - t0, 1), "exit_code": proc.returncode,
                          "results": played.get("results"),
                          "errors": {api: c.get("error") for api, c in (played.get("children") or {}).items()
                                     if c.get("error")}}
            if action == "compare":
                entry["P"]["pass"] = proc.returncode == 0 and bool(played.get("results")) and all(
                    r.get("pass") for r in played["results"].values())
            for api, r in (played.get("results") or {}).items():
                print(f"[BASELINE P] {mode} {key} {api}: {r.get('frames')} frames; "
                      + (f"stored{' with floor ' + str(r['floor_frames']) if 'floor_frames' in r else ''}"
                         if action == "capture" else
                         f"{r.get('rule')}: first differing frame {r.get('first_differing_frame')}, "
                         f"{r.get('differing_frames')} differing"
                         + (f", {r['outside_floor']} outside the floor (allowed {r['allowed']}"
                            + ("; the floor covers every frame: no judge" if r.get("vacuous") else "") + ")"
                            if "outside_floor" in r else "")
                         + f": {'PASS' if r.get('pass') else 'FAIL'}"), flush=True)
            if entry["P"]["errors"]:
                print(f"[BASELINE P] {mode} {key}: ERRORS {entry['P']['errors']}", flush=True)
            shutil.rmtree(folder, ignore_errors=True)
        (out / "reactivity_baselines.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    report["elapsed_s"] = round(time.perf_counter() - started, 1)
    if action == "compare":
        report["pass"] = bool(report["runs"]) and all(
            entry.get(layer, {}).get("pass") for entry in report["runs"].values() for layer in layers)
    else:
        # A capture stores only whole runs: every input judged, and every API's player drawn without an error.
        report["pass"] = bool(report["runs"]) and all(
            entry["L"]["complete"] and ("P" not in layers or (entry["P"]["exit_code"] == 0 and entry["P"]["results"]
                                                              and not entry["P"]["errors"]))
            for entry in report["runs"].values())
    report["sizes"] = rs.sizes(store)
    (out / "reactivity_baselines.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return report


def _control(value: str) -> tuple[str, int]:
    kind, _, at = value.partition("@")
    if kind not in ("ulp", "drop", "setting", "block") or not at.isdigit():
        raise argparse.ArgumentTypeError("a control is ulp@, drop@, setting@ or block@<input>")
    return kind, int(at)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", required=True, choices=sorted(MODES))
    parser.add_argument("--recording", default=None,
                        help="one of the operator's recorded takes (logs/visualizer_recordings/<name>.jsonl, read "
                             "only); without it the shipped Studio clip (a smoke check only)")
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--variant", default="a", choices=("a", "b"))
    parser.add_argument("--run", default=None,
                        help="one run of the mode's widened set instead of --variant: its key suffix in "
                             "tools/conventions_identity.mode_runs(mode, offers=True), e.g. ':osc_display=0', or a "
                             "scripted run of SCRIPTED_RUNS (live edits on the base Settings), e.g. "
                             "':coverage' (shockwave_grid) or ':wallpaper' (extruded_spectrum)")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    parser.add_argument("--module-dir", type=Path, default=Path("release/native_module"))
    parser.add_argument("--no-blocks", action="store_true", help="skip the block level (no native module needed)")
    parser.add_argument("--control", type=_control, action="append", default=[],
                        help="a negative control: ulp@<input> (the record's ulp field one ulp up from that input's "
                             "frame) or drop@<input> (that frame never reaches the core)")
    parser.add_argument("--deliveries", type=Path, default=None,
                        help="a folder to write the run's delivery stream to (what reached the native core per input), "
                             "for tools/visualizer_replay/native_stream_player.py")
    parser.add_argument("--placement", default="display",
                        choices=("display", "odd", "turned1", "turned2", "turned3"),
                        help="the owner's card (owner_render_parity.EXTRA_PLACEMENTS): odd, an odd-sided card; "
                             "turned1-3, that card's content turned by that many quarters")
    parser.add_argument("--store", choices=("capture", "compare"), default=None,
                        help="the stored reactivity baselines (reactivity_store.py), native only (no Python "
                             "renderer): capture stores this take's (or with --stored every accepted run's) digests, "
                             "compare judges them against the store")
    parser.add_argument("--stored", action="store_true",
                        help="with --store: every accepted run of --mode (reactivity_store.ACCEPTED) instead of the "
                             "one --recording/--run/--seconds")
    parser.add_argument("--layers", nargs="+", default=["L"], choices=("L", "P"),
                        help="with --store: L (the digests) and/or P (each run's delivery stream played by "
                             "native_stream_player.py --store on --apis)")
    parser.add_argument("--apis", nargs="+", default=None, choices=("opengl", "vulkan"),
                        help="with --store and P: the backends (default the mode's judged ones, reactivity_store.P_APIS)")
    parser.add_argument("--store-dir", type=Path, default=None,
                        help="with --store: the store's folder (default tools/baselines/reactivity)")
    parser.add_argument("--shader-control", default=None,
                        help="with --store and P: a shader control of native_stream_player.SHADER_CONTROLS drawn on "
                             "every API (ulp_ring for Bubble, ulp_water for Extruded Bubble)")
    parser.add_argument("--reason", default=None,
                        help="with --store capture: why the runs are (re-)baselined (a lead decision)")
    parser.add_argument("--full", action="store_true",
                        help="with --store: allow an invocation estimated past ten minutes (the full set, once, at the "
                             "end of an optimisation pass); without it the tool refuses and prints the scoped command")
    parser.add_argument("--scratch", type=Path, default=None,
                        help=f"with --store and P: where the delivery streams are written (default {SCRATCH})")
    parser.add_argument("--cache", choices=("auto", "cold", "warm", "off"), default="auto",
                        help="the cached Python reference (PythonReference): auto (warm when a fresh one of this take, "
                             "run, placement and seconds is stored, else cold), cold (draw Python every input and "
                             "store it), warm (read it: native only, Python redrawn at the first differing input; "
                             "refused, exit 2, when none is stored or its sources changed), off")
    parser.add_argument("--cache-dir", type=Path, default=None, help=f"the cache's folder (default {L_CACHE})")
    args = parser.parse_args(argv)
    if args.store is None and (args.stored or args.shader_control or args.reason or args.full):
        parser.error("--stored, --shader-control, --reason and --full need --store")
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["native-record-identity"])
    if args.store is not None:
        from tools.visualizer_replay import reactivity_store

        if args.stored:
            runs = reactivity_store.ACCEPTED[args.mode]
        else:
            if args.recording is None:
                parser.error("--store needs --recording (a take) or --stored")
            runs = ((args.recording, args.run or ("" if args.variant == "a" else ":b"), args.seconds),)
        try:
            report = baseline_runs(args.mode, args.store, runs, out=args.out, module_dir=args.module_dir.resolve(),
                                   store=args.store_dir, layers=tuple(args.layers),
                                   apis=tuple(args.apis) if args.apis else None, controls=tuple(args.control),
                                   shader_control=args.shader_control, reason=args.reason, scratch=args.scratch,
                                   full=args.full)
        except reactivity_store.Refused as refused:
            print(refused, flush=True)
            del app
            return 2
        print(f"[BASELINE] {args.mode} {args.store}: {len(report['runs'])} runs in {report['elapsed_s']} s; "
              + (("stored " if report["pass"] else "INCOMPLETE (a run did not judge every input or a player "
                  "failed) ") + json.dumps(report["sizes"]) if args.store == "capture" else
                 ("SAME AS THE STORE" if report["pass"] else "NOT THE STORE")), flush=True)
        del app
        return 0 if report["pass"] else 1
    if args.no_blocks and args.cache in ("cold", "warm"):
        parser.error("the cached Python reference needs the block level (no --no-blocks)")
    cache = None if args.cache == "off" or args.no_blocks else args.cache
    from tools.visualizer_replay import reactivity_store

    try:
        report = run(args.mode, recording=args.recording, seconds=args.seconds, variant=args.variant, out=args.out,
                     module_dir=None if args.no_blocks else args.module_dir.resolve(), controls=tuple(args.control),
                     deliveries=args.deliveries, run_key=args.run, placement=args.placement, cache=cache,
                     cache_dir=args.cache_dir)
    except (CacheMiss, reactivity_store.StaleStore) as refused:
        print(f"[L] refused: {refused}", flush=True)
        del app
        return 2
    info = report.get("cache")
    if info:
        print(f"[L] cache {info['state']} ({info['key']}): Python drawn at {info['python_draws']} inputs"
              + (f", redrawn at {info['redrawn_inputs'][:5]} ({info['disagreements']} without a difference)"
                 if info["state"] == "warm" else "")
              + (f"; stored ({info['stored_bytes']} bytes in {info['file']})" if info.get("stored_bytes") else "")
              + (f"; not stored: {info['not_stored']}" if info.get("not_stored") else "")
              + (f"; a stale cache replaced ({info['stale_replaced']})" if info.get("stale_replaced") else ""),
              flush=True)
    halves = report["halves"]
    for name in ("first", "second", "switch"):
        h = halves[name]
        print(f"[L] {args.mode} {name:6s}: judged {h['judged']} of {h['expected']} expected "
              f"(compared {h['compared']}, undrawn on both {h['both_undrawn']}), mismatching {h['mismatched']}",
              flush=True)
    coverage = report["coverage"]
    print(f"[L] compared: record {coverage['record_frames']} frames, settings {coverage['settings_frames']} frames over "
          f"{len(coverage['settings_names'])} names, passes {coverage['pass_frames']}, streams "
          f"{coverage['stream_frames']} ({coverage['stream_bytes']} bytes)", flush=True)
    for entry in report["mismatches"][:20]:
        print(f"[L] input {entry['input']}: {json.dumps(entry['first'], default=str)}", flush=True)
    print(f"[L] {args.mode} {report['clip']}: {'IDENTICAL' if report['identical'] else 'NOT IDENTICAL'} "
          f"({report['mismatching_frames']} mismatching frames, {report['elapsed_s']} s)", flush=True)
    del app
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
