"""N5.5's proof of the composite with light shafts (Current_Plan.md item N5.5, the shafts box; ABI 48;
``native/core/shaders/composite_overlay_shafts.frag`` and ``composite_overlay_shafts_alone.frag``).

The rays themselves are ordinary passes (Extruded Bubble's port, N5.6, drew its own as passes on exact R16F targets;
no core shafts owner exists), so only the composite's term is the core's: the shaft level read at the glow's uv, times
``u_shaft_colour`` and the scene's coverage, added into the glow before the discard, the tone map and the dither test
(``rendering/quick/scene3d/target.py`` ``_with_shafts``). This harness feeds both renderers the same inputs and judges
the composite alone:

- the scene (``shafts_scene``): an overlay's RGBA8 colour (Neon Lake's: no HDR) with an empty card past ``u_ss_edge``,
  a translucent band and a soft-edged hole (coverage falling smoothly to 0), and, with bloom, an RGBA16F emission spot;
- the rays (``shafts_rays``): one ordinary pass onto an exact R16F target of half the scene's allocation (Python's
  ``LightShafts`` level size), an exponential falloff from a source whose tail crosses the dither floor inside the card;
- the composite: bloom on (glow and shafts), bloom off (the shafts alone), rays off (the glow alone, the program
  without shafts), at every sample count of the tiers (1, 2, 4), and on an unaligned card (the allocation larger than
  the content: the glow and the shafts are read at the allocation's uv).

Python's side is ``SceneTarget.end`` itself (the light set, ``_apply_shafts`` handed the rays pass's texture), so its
binding rules (the shafts in the glow's place at strength 0 when Glow is 0) are the product's. Two judgements:

- ``emulation`` (the reference child, no module): the core's own composite text run in the same GL context on
  Python's inputs (the scene's resolve, the glow's level, the rays), each turned top row first as the core's targets
  hold them (ABI 51: one row order; ``_top_first``, a mirrored nearest blit), against Python's frame. This proves the core's shader text before any build. Its negative controls are the same text
  mutated (``CONTROLS``): the coverage factor left out (rays over the empty card), the dither keyed on the bloom alone,
  the glow and shafts read at the content's size instead of the allocation's; each must fail.
- ``native`` (each API, the built module): the core's frame against Python's (rule (a), OpenGL) and Vulkan against
  OpenGL (rule (b)), under ``FRAME_RULE``; the program's description names the shafts form and binds ``uShafts`` linear.

The quarter turn is the turned-card anchoring box's (shared, not repeated): the shafts read at ``glowUv``, the line the
Oscilloscope's and Waveform's turned rounds proved for the glow; the tests pin that the shafts shaders keep every line
of ``composite_overlay_glow.frag`` that places the texel, the glow's uv and the dither key.
"""
from __future__ import annotations

import re
import traceback
from dataclasses import dataclass
from pathlib import Path

CARD = (640, 384)                  # bucket-aligned: the allocation is the content
UNALIGNED = (600, 350)             # the allocation (640 x 384) larger than the content
SAMPLES = (1, 2, 4)                # the tiers' overlay sample counts (scene3d.py: KAK/Performance 1, Balanced 2, High 4)
FORMS = ("bloom", "alone", "rays_off")
ASPECT = CARD[0] / CARD[1]
LUMA = "vec3(0.2126, 0.7152, 0.0722)"

VALUES = {"u_ss_colour": [0.85, 0.55, 0.3, 1.0], "u_ss_edge": 0.82, "u_ss_emission": 2.5,
          "u_sr_source": [0.7, 0.75, 6.0, 1.2],          # centre (vUv), falloff, gain: the tail crosses the floor
          "u_bloom_strength": 0.8, "u_hdr_exposure": 0.0, "u_shaft_colour": [0.9, 0.75, 0.5]}

#: The composite's judgement (all four channels): exact outside the reference's translucent pixels (alpha strictly
#: between 0 and 255: the band and the hole's soft edge, where the premultiplied colour and the added light round
#: once in each renderer), one level on them. The emulation (the core's text in Python's GL context, 2026-11-29)
#: measured 0 differing pixels on every case. Measured on the built module (ABI 48 from 69baa2d5, 29 Nov 2026, this
#: machine's NVIDIA driver, Vulkan validation on; evidence native_core/n3_4/20261129_n55_shafts): rule (a) one pixel
#: one level off, on Python's translucent band (inside the mask), nothing outside it; rule (b) one opaque pixel one
#: level off in the bloom spot (green 195 against 194: the two drivers' compilers rounding a value within float error
#: of a half level, the bloom cases only), so rule (b) admits that scatter at the measured worst x 1.5 (2 pixels,
#: no tie) and rule (a) none.
FRAME_RULE_LEVEL = 1
FRAME_RULE_TIES = 0
FRAME_RULE_SCATTER = {"a": 0, "b": 2}

# ------------------------------------------------------------------------------------------------------- the shaders

SCENE_TEXT = """#version 440
// N5.5's shafts harness, the scene: an overlay's colour (RGBA8, premultiplied, alpha the coverage) with an empty card
// past u_ss_edge, a translucent band and a soft-edged hole; with EMISSION an emitted spot for the bloom.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 colour;
#ifdef EMISSION
layout(location = 1) out vec4 emission;
#endif
layout(std140, binding = 18) uniform ShaftScene {
    vec4 u_ss_colour;
    float u_ss_edge;
    float u_ss_emission;
};
void main()
{
    if (vUv.x > u_ss_edge)
        discard;
    float cover = vUv.y > 0.8 ? 0.5 : 1.0;
    vec2 hole = (vUv - vec2(0.3, 0.45)) * vec2(%(aspect).6f, 1.0);
    cover *= smoothstep(0.08, 0.16, length(hole));
    vec3 rgb = u_ss_colour.rgb * (0.25 + 0.5 * vUv.x);
    colour = vec4(rgb * cover, cover);
#ifdef EMISSION
    vec2 spot = (vUv - vec2(0.55, 0.3)) * vec2(%(aspect).6f, 1.0);
    vec3 light = vec3(0.3, 0.8, 1.0) * (u_ss_emission * (1.0 - smoothstep(0.04, 0.08, length(spot))));
    emission = vec4(light, dot(light, %(luma)s));
#else
    colour.rgb += vec3(u_ss_emission * 0.0);
#endif
}
""" % {"aspect": ASPECT, "luma": LUMA}

RAYS_TEXT = """#version 440
// N5.5's shafts harness, the rays: an ordinary pass onto an exact R16F level of half the scene's allocation.
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 light;
layout(std140, binding = 18) uniform ShaftRays {
    vec4 u_sr_source;    // the source (vUv), the falloff, the gain
};
void main()
{
    vec2 d = (vUv - u_sr_source.xy) * vec2(%(aspect).6f, 1.0);
    light = vec4(u_sr_source.w * exp(-u_sr_source.z * length(d)), 0.0, 0.0, 1.0);
}
""" % {"aspect": ASPECT}


def texts() -> dict[str, str]:
    emission = SCENE_TEXT.replace("#version 440\n", "#version 440\n#define EMISSION\n", 1)
    return {"shafts_scene": SCENE_TEXT, "shafts_scene_emission": emission, "shafts_rays": RAYS_TEXT}


BLOCKS = {"shafts_scene": "ShaftScene", "shafts_scene_emission": "ShaftScene", "shafts_rays": "ShaftRays"}


def bake(folder: Path) -> dict[str, bytes]:
    import probe_rings

    return {name: probe_rings.bake(text, f"{name}.frag", folder) for name, text in texts().items()}


def core_text(name: str) -> str:
    return (Path(__file__).resolve().parents[1] / "shaders" / name).read_text(encoding="utf-8")


#: The core shader each form draws (the rays-off program's composite is the plain overlay_glow).
CORE_SHADERS = {"bloom": "composite_overlay_shafts.frag", "alone": "composite_overlay_shafts_alone.frag",
                "rays_off": "composite_overlay_glow.frag"}

_SHAFT_LINE = "    glow += textureLod(uShafts, glowUv, 0.0).r * u_shaft_colour * scene.a;\n"
_ALONE_LINE = "    vec3 glow = textureLod(uShafts, glowUv, 0.0).r * u_shaft_colour * scene.a;\n"
_DITHER_TEST = "    if (max(smoothLight.r, max(smoothLight.g, smoothLight.b)) >= SCENE_DITHER_FLOOR)\n"
_GLOW_UV_DIVISOR = " - 0.5) / vec2(allocation);\n"


def _replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the control's anchor is not once in the text: {old!r}")
    return text.replace(old, new)


def _no_coverage(text: str) -> str:
    for line in (_SHAFT_LINE, _ALONE_LINE):
        if line in text:
            return _replace_once(text, line, line.replace(" * scene.a;", ";"))
    raise ValueError("no shafts line")


def _dither_on_bloom(text: str) -> str:
    if _SHAFT_LINE in text:
        text = _replace_once(text, _SHAFT_LINE, "    vec3 bloomOnly = glow;\n" + _SHAFT_LINE)
        return _replace_once(text, _DITHER_TEST,
                             "    if (max(bloomOnly.r, max(bloomOnly.g, bloomOnly.b)) >= SCENE_DITHER_FLOOR)\n")
    return _replace_once(text, _DITHER_TEST, "    if (false)\n")        # the shafts alone: no bloom, never dithered


def _content_uv(text: str) -> str:
    return _replace_once(text, _GLOW_UV_DIVISOR, " - 0.5) / vec2(content);\n")


#: The negative controls of the core's text: (name, the forms it applies to, the mutation).
CONTROLS = (("coverage_left_out", ("bloom", "alone"), _no_coverage),
            ("dither_on_bloom_only", ("bloom", "alone"), _dither_on_bloom),
            ("glow_at_content_size", ("bloom", "alone"), _content_uv))

# ------------------------------------------------------------------------------------------------------- the cases


@dataclass(frozen=True)
class Case:
    form: str
    samples: int = 1
    card: tuple[int, int] = CARD

    @property
    def name(self) -> str:
        aligned = "" if self.card == CARD else "_unaligned"
        return f"{self.form}_{self.samples}x{aligned}"

    @property
    def bloom(self) -> bool:
        return self.form in ("bloom", "rays_off")

    @property
    def rays(self) -> bool:
        return self.form in ("bloom", "alone")


CASES = tuple(Case(form, samples) for samples in SAMPLES for form in FORMS) + (
    Case("bloom", 1, UNALIGNED), Case("alone", 1, UNALIGNED), Case("alone", 4, UNALIGNED))


def allocation(card) -> tuple[int, int]:
    from rendering.native.scene_targets import bucket_pixels

    return bucket_pixels(card[0]), bucket_pixels(card[1])


def rays_size(card) -> tuple[int, int]:
    """Python's ``LightShafts`` level: half the scene's allocation."""
    aw, ah = allocation(card)
    return max(1, aw // 2), max(1, ah // 2)


def program(case: Case, packs: dict):
    """(passes, targets, settings) of ``case`` for the native core."""
    from rendering.native.mode import BloomStep, CompositeStep, ModePass, ModeTarget, TargetAttachment

    colour = (TargetAttachment("colour", "rgba8"),)
    if case.bloom:
        colour += (TargetAttachment("emission", "rgba16f"),)
    targets = [ModeTarget("scene", colour, samples=int(case.samples))]
    scene_pack = "shafts_scene_emission" if case.bloom else "shafts_scene"
    passes = [ModePass("draw", packs[scene_pack], "replace", target="scene")]
    if case.rays:
        targets.append(ModeTarget("rays", (TargetAttachment("light", "r16f"),), size=rays_size(case.card),
                                  allocation="exact"))
        passes.append(ModePass("rays", packs["shafts_rays"], "replace", target="rays"))
    if case.bloom:
        passes.append(BloomStep("bloom", "scene.emission"))
    passes.append(CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow" if case.bloom else None,
                                shafts="rays.light" if case.rays else None))
    return tuple(passes), tuple(targets), settings(case)


def settings(case: Case) -> dict:
    """The values the case's passes and core composite read (the core refuses a name nothing reads)."""
    names = {"u_ss_colour", "u_ss_edge", "u_ss_emission", "u_hdr_exposure"}
    if case.bloom:
        names.add("u_bloom_strength")
    if case.rays:
        names |= {"u_sr_source", "u_shaft_colour"}
    return {k: v for k, v in VALUES.items() if k in names}


# ------------------------------------------------------------------------------------------------------- std140


_STD140 = {"float": (4, 4, 1), "vec2": (8, 8, 2), "vec3": (12, 16, 3), "vec4": (16, 16, 4)}


def block_members(text: str, block: str) -> list[tuple[str, str]]:
    body = re.search(r"uniform %s \{(.*?)\};" % re.escape(block), text, re.S).group(1)
    return re.findall(r"\b(float|vec[234])\s+(\w+);", body)


def pack_block(text: str, block: str, values: dict) -> bytes:
    """``block``'s std140 bytes with ``values`` (a member left out is 0)."""
    import struct

    data = bytearray()
    for kind, name in block_members(text, block):
        size, align, count = _STD140[kind]
        data.extend(b"\0" * (-len(data) % align))
        value = values.get(name, 0.0 if count == 1 else (0.0,) * count)
        numbers = [float(value)] if count == 1 else [float(v) for v in value][:count]
        data.extend(struct.pack(f"<{count}f", *numbers))
    data.extend(b"\0" * (-len(data) % 16))
    return bytes(data)


def core_values(case: Case) -> dict:
    """The core composite block's values for Python's own textures turned top-first (``_top_first``; the surface the
    content, unturned: Python's texel x the pixel's, y counted up from the bottom)."""
    w, h = case.card
    return dict(VALUES, u_target_px=[float(w), float(h)], u_fade=1.0, u_scene_item=[0.0, 0.0, float(w), float(h)],
                u_scene_from_target_x=[1.0, 0.0, 0.0], u_scene_from_target_y=[0.0, -1.0, float(h)])

# ------------------------------------------------------------------------------------------------------- the reference


def _vertex() -> str:
    import scene_target_check as stc

    return stc.REFERENCE_VERTEX


class _Programs:
    def __init__(self) -> None:
        self.programs: dict = {}
        self.buffers: list[int] = []

    def program(self, key: str, text: str) -> int:
        from rendering.quick.render.gl_resources import compile_program

        if key not in self.programs:
            self.programs[key] = compile_program(_vertex(), text, label=f"n55 {key}")
        return self.programs[key]

    def block(self, binding: int, data: bytes) -> None:
        import ctypes

        from OpenGL import GL as gl

        name = (ctypes.c_uint * 1)()
        gl.glCreateBuffers(1, name)
        gl.glNamedBufferData(int(name[0]), len(data), data, gl.GL_STATIC_DRAW)
        self.buffers.append(int(name[0]))
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, binding, int(name[0]))

    def draw(self, key: str, text: str, block: str, values: dict, vao: int, binding: int = 18) -> None:
        from OpenGL import GL as gl

        gl.glUseProgram(self.program(key, text))
        self.block(binding, pack_block(text, block, values))
        gl.glBindVertexArray(vao)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)

    def release(self) -> None:
        from OpenGL import GL as gl

        from rendering.quick.render.gl_resources import delete_program

        for buffer in self.buffers:
            gl.glDeleteBuffers(1, [buffer])
        for program_name in self.programs.values():
            delete_program(program_name)
        self.programs, self.buffers = {}, []


def _texture(width: int, height: int, internal: int, *, linear: bool) -> tuple[int, int]:
    import ctypes

    from OpenGL import GL as gl

    names = (ctypes.c_uint * 1)()
    gl.glCreateTextures(gl.GL_TEXTURE_2D, 1, names)
    texture = int(names[0])
    for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
        gl.glTextureParameteri(texture, parameter, gl.GL_LINEAR if linear else gl.GL_NEAREST)
    for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
        gl.glTextureParameteri(texture, wrap, gl.GL_CLAMP_TO_EDGE)
    gl.glTextureStorage2D(texture, 1, internal, width, height)
    gl.glCreateFramebuffers(1, names)
    fbo = int(names[0])
    gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT0, texture, 0)
    return texture, fbo


def _frame(target, card) -> dict:
    import numpy as np
    from OpenGL import GL as gl

    w, h = card
    gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, target.fbo)
    raw = gl.glReadPixels(0, 0, w, h, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
    array = np.frombuffer(raw, np.uint8).reshape(h, w, 4)[::-1].copy()
    return {"array": array, "content": tuple(card), "size": tuple(card), "samples": 1, "format": "rgba8"}


def _clear(target, card) -> None:
    from OpenGL import GL as gl

    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, target.fbo)
    gl.glViewport(0, 0, card[0], card[1])
    gl.glDisable(gl.GL_SCISSOR_TEST)
    gl.glClearColor(0.0, 0.0, 0.0, 0.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT)
    gl.glDisable(gl.GL_BLEND)
    gl.glDisable(gl.GL_DEPTH_TEST)


def emulate(programs: _Programs, target, case: Case, text: str, key: str, inputs: dict) -> dict:
    """The core composite ``text`` drawn in this GL context over ``inputs`` (Python's textures), premultiplied onto
    the cleared target as the core's "premultiplied" blend draws it: its frame."""
    from OpenGL import GL as gl

    _clear(target, case.card)
    gl.glEnable(gl.GL_BLEND)
    gl.glBlendEquation(gl.GL_FUNC_ADD)
    gl.glBlendFuncSeparate(gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA, gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
    units = {"uScene": inputs["scene"], "uBloom": inputs.get("glow"), "uShafts": inputs.get("rays")}
    for name, texture in units.items():
        match = re.search(r"layout\(binding = (\d+)\) uniform sampler2D %s;" % name, text)
        if match:
            gl.glBindTextureUnit(int(match.group(1)), int(texture))
    gl.glUseProgram(programs.program(key, text))
    programs.block(0, pack_block(text, "SceneComposite", core_values(case)))
    gl.glBindVertexArray(target.vao)
    gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
    gl.glDisable(gl.GL_BLEND)
    gl.glFinish()
    for unit in range(4):
        gl.glBindTextureUnit(unit, 0)
    return _frame(target, case.card)


def _top_first(texture: int, *, linear: bool) -> tuple[int, int]:
    """A copy of ``texture``'s level 0 with its rows turned, top row first: the core's one row order (ABI 51), which
    the core's composite reads. A mirrored nearest blit moves every texel whole, and the composite reads the copy at
    the mirrored texel and uv, so it reads Python's own values."""
    import ctypes

    from OpenGL import GL as gl

    values = (ctypes.c_int * 1)()
    facts = []
    for parameter in (gl.GL_TEXTURE_WIDTH, gl.GL_TEXTURE_HEIGHT, gl.GL_TEXTURE_INTERNAL_FORMAT):
        gl.glGetTextureLevelParameteriv(texture, 0, parameter, values)
        facts.append(int(values[0]))
    w, h, internal = facts
    copy, fbo = _texture(w, h, internal, linear=linear)
    names = (ctypes.c_uint * 1)()
    gl.glCreateFramebuffers(1, names)
    source = int(names[0])
    gl.glNamedFramebufferTexture(source, gl.GL_COLOR_ATTACHMENT0, texture, 0)
    gl.glNamedFramebufferReadBuffer(source, gl.GL_COLOR_ATTACHMENT0)
    gl.glBlitNamedFramebuffer(source, fbo, 0, 0, w, h, 0, h, w, 0, gl.GL_COLOR_BUFFER_BIT, gl.GL_NEAREST)
    gl.glFinish()
    gl.glDeleteFramebuffers(1, [source])
    return copy, fbo


def _resolve_colour(scene) -> tuple[int, int]:
    """A multisampled scene colour averaged by a resolve blit into an allocation-sized RGBA8 texture (QRhi's resolve,
    which the core's composite reads)."""
    from OpenGL import GL as gl

    w, h = scene._key[0], scene._key[1]
    texture, fbo = _texture(w, h, gl.GL_RGBA8, linear=False)
    gl.glNamedFramebufferReadBuffer(scene._names["fbo"], gl.GL_COLOR_ATTACHMENT0)
    gl.glBlitNamedFramebuffer(scene._names["fbo"], fbo, 0, 0, w, h, 0, 0, w, h, gl.GL_COLOR_BUFFER_BIT, gl.GL_NEAREST)
    gl.glFinish()
    return texture, fbo


def reference_case(case: Case, *, controls=CONTROLS) -> dict:
    """Python's ``SceneTarget`` compositing ``case`` (its frame), then the core's composite text (and each control's
    mutation) on the same inputs: name -> frame entry, and the facts the dither case needs."""
    import numpy as np
    from types import SimpleNamespace

    from OpenGL import GL as gl

    from rendering.gl_programs.scene3d import SCENE_DITHER_STEP
    from rendering.quick.offscreen_target import OffscreenRenderTarget
    from rendering.quick.scene3d.resources import MeshResources
    from rendering.quick.scene3d.shafts import ShaftLight
    from rendering.quick.scene3d.target import SceneTarget

    import post_stage_check as psc

    w, h = case.card
    target = OffscreenRenderTarget(w, h, label="n55-shafts-reference")
    programs = _Programs()
    out: dict = {}
    owned: list[tuple[int, int]] = []
    try:
        with target.current():
            resources, scene = MeshResources("n55 shafts"), SceneTarget("n55 shafts")
            frame = SimpleNamespace(viewport=(0, 0, w, h), logical_size=(w, h),
                                    matrix_values=(2 / w, 0, 0, 0, 0, -2 / h, 0, 0, 0, 0, 1, 0, -1, 1, 0, 1),
                                    quad_vao=target.vao)
            try:
                _clear(target, case.card)
                scene.begin(frame, case.samples, (0, 0, w, h), overlay=1.0, emission=case.bloom)
                gl.glDisable(gl.GL_BLEND)
                name = "shafts_scene_emission" if case.bloom else "shafts_scene"
                if case.bloom:
                    with scene.emission_writes():
                        programs.draw(name, texts()[name], BLOCKS[name], VALUES, target.vao)
                else:
                    programs.draw(name, texts()[name], BLOCKS[name], VALUES, target.vao)
                inputs: dict = {}
                if case.rays:
                    rw, rh = rays_size(case.card)
                    rays, rays_fbo = _texture(rw, rh, gl.GL_R16F, linear=True)
                    owned.append((rays, rays_fbo))
                    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, rays_fbo)
                    gl.glViewport(0, 0, rw, rh)
                    programs.draw("shafts_rays", RAYS_TEXT, "ShaftRays", VALUES, target.vao)
                    gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, scene._names["fbo"])
                    gl.glViewport(0, 0, w, h)
                    inputs["rays"] = rays
                    scene._apply_shafts = lambda _frame, _resources, _light: rays
                    # The light's colour alone reaches the composite (its point and reach are the rays passes').
                    scene._shaft_light = ShaftLight((0.0, 0.0), 1.0, tuple(VALUES["u_shaft_colour"]))
                gl.glFinish()
                if case.bloom:
                    applied = scene._bloom.apply

                    def recorded(*args, **kwargs):
                        inputs["glow"] = applied(*args, **kwargs)
                        return inputs["glow"]

                    scene._bloom.apply = recorded
                    psc._prepare_resolves(scene)
                    psc._bloom_source_as_designed(scene)
                # Python's composite onto the cleared target (its own premultiplied blend, set and restored by end).
                scene.end(frame, resources, bloom=float(VALUES["u_bloom_strength"]) if case.bloom else 0.0)
                gl.glFinish()
                out["python"] = _frame(target, case.card)
                if case.samples > 1:
                    resolved = _resolve_colour(scene)
                    owned.append(resolved)
                    inputs["scene"] = resolved[0]
                else:
                    inputs["scene"] = scene._names["colour"]
                if case.rays:
                    # The shafts term where the frame is covered: how many covered pixels clear the dither floor on
                    # the shafts alone, and how many stay under it (the dither case's two sides).
                    rays_values = np.empty((rh, rw), np.float32)
                    gl.glGetTextureImage(inputs["rays"], 0, gl.GL_RED, gl.GL_FLOAT, rays_values.nbytes, rays_values)
                    term = np.repeat(np.repeat(rays_values, 2, 0), 2, 1)[:h, :w][::-1] * max(VALUES["u_shaft_colour"])
                    covered = out["python"]["array"][..., 3] > 0
                    out["facts"] = {"covered_over_floor": int((covered & (term >= SCENE_DITHER_STEP / 4.0)).sum()),
                                    "covered_under_floor": int((covered & (term < SCENE_DITHER_STEP / 4.0)).sum())}
                # The core's targets hold every texture top row first (ABI 51): its composite reads them so.
                for key in [key for key in ("scene", "glow", "rays") if key in inputs]:
                    turned = _top_first(int(inputs[key]), linear=key != "scene")
                    owned.append(turned)
                    inputs[key] = turned[0]
                text = core_text(CORE_SHADERS[case.form])
                out["core_text"] = emulate(programs, target, case, text, f"core {case.form}", inputs)
                for control, forms, mutate in controls:
                    if case.form in forms:
                        out[f"control_{control}"] = emulate(programs, target, case, mutate(text),
                                                            f"{control} {case.form}", inputs)
            finally:
                for texture, fbo in owned:
                    gl.glDeleteFramebuffers(1, [fbo])
                    gl.glDeleteTextures([texture])
                scene.release()
                resources.release_resources()
                programs.release()
    finally:
        target.close()
    return out

# ------------------------------------------------------------------------------------------------------- judgement


def judge(candidate: dict, reference: dict, *, python: dict | None = None, scatter: int = 0) -> dict:
    """``FRAME_RULE``: exact outside Python's translucent pixels, one level on them.

    ``python`` (the native rules): Python's frame, whose alpha (a target cleared to zero) names the translucent
    pixels, and only the colour channels are compared: a native frame is the hidden host's opaque surface read back
    (its alpha 255 everywhere, as every post-stage parity case judges ``_rgb``). Without it (the emulation, both
    frames read from targets cleared to zero) all four channels are compared and the reference's alpha is the mask."""
    from tools import pixel_tolerance as pt

    rule = pt.Tolerance("n55 shafts composite", masked_level=FRAME_RULE_LEVEL, tie_pixels=FRAME_RULE_TIES,
                        scatter_pixels=scatter)
    a, b = candidate["array"], reference["array"]
    if python is not None:
        mask = pt.translucent_by_alpha(python["array"])
        a, b = a[..., :3], b[..., :3]
    else:
        mask = pt.translucent_by_alpha(b)
    result = pt.judge(a, b, rule, mask=mask)
    import numpy as np

    delta = np.abs(a.astype(np.int32) - b.astype(np.int32)).max(axis=2)
    result["differing_pixels"] = int((delta > 0).sum())
    result["max_level"] = int(delta.max()) if delta.size else 0
    return result


def emulation_verdict(frames: dict) -> dict:
    """The core's text against Python's frame on every case (must pass), each control on every case it applies to
    (must fail on at least one: the unaligned cards for the content-size control), and the dither case's two sides."""
    verdict: dict = {"cases": {}, "controls": {}, "failed": []}
    seen: dict = {name: [] for name, _forms, _mutate in CONTROLS}
    for case_name, entries in frames.items():
        result = judge(entries["core_text"], entries["python"])
        verdict["cases"][case_name] = {k: result.get(k) for k in ("pass", "differing_pixels", "max_level", "reasons")}
        if not result["pass"]:
            verdict["failed"].append(f"{case_name}: the core's text differs from Python's ({result['reasons']})")
        for control in seen:
            entry = entries.get(f"control_{control}")
            if entry is not None and not judge(entry, entries["python"])["pass"]:
                seen[control].append(case_name)
        facts = entries.get("facts")
        if facts is not None and case_name.startswith("alone") and not (facts["covered_over_floor"]
                                                                       and facts["covered_under_floor"]):
            verdict["failed"].append(f"{case_name}: the shafts alone do not cross the dither floor ({facts})")
    import numpy as np

    for samples in SAMPLES:
        # The rays are seen: Python's frame with them differs from the same scene's glow alone on most covered pixels.
        lit, plain = frames.get(f"bloom_{samples}x"), frames.get(f"rays_off_{samples}x")
        if lit and plain:
            shown = int((np.abs(lit["python"]["array"].astype(np.int32)
                                - plain["python"]["array"].astype(np.int32)).max(axis=2) > 0).sum())
            verdict.setdefault("shafts_shown_pixels", {})[f"{samples}x"] = shown
            if shown < (CARD[0] * CARD[1]) // 4:
                verdict["failed"].append(f"{samples}x: the rays change only {shown} pixels of Python's frame")
    for control, cases in seen.items():
        verdict["controls"][control] = cases
        if not cases:
            verdict["failed"].append(f"control {control}: never caught")
    verdict["pass"] = not verdict["failed"]
    return verdict


def frames_path(out: Path, name: str) -> Path:
    path = out / "work"
    path.mkdir(parents=True, exist_ok=True)
    return path / f"shafts_{name}.npz"


def _store(out: Path, name: str, frames: dict) -> None:
    import numpy as np

    arrays = {f"{case}|{key}": entry["array"] for case, entries in frames.items()
              for key, entry in entries.items() if isinstance(entry, dict) and "array" in entry}
    np.savez_compressed(frames_path(out, name), **arrays)


def _restore(out: Path, name: str) -> dict:
    import numpy as np

    path = frames_path(out, name)
    if not path.exists():
        return {}
    data = np.load(path)
    frames: dict = {}
    for key in data.files:
        case, entry = key.split("|")
        frames.setdefault(case, {})[entry] = {"array": data[key]}
    return frames


def round_reference(out: Path) -> dict:
    """The reference child's round (offscreen OpenGL, no module): every case's Python frame and the core text's
    emulation with its controls, judged."""
    frames, errors = {}, {}
    for case in CASES:
        try:
            frames[case.name] = reference_case(case)
        except Exception:
            errors[case.name] = traceback.format_exc()
    _store(out, "reference", frames)
    verdict = emulation_verdict(frames)
    verdict["facts"] = {name: entries.get("facts") for name, entries in frames.items() if entries.get("facts")}
    if errors:
        verdict["errors"] = errors
        verdict["pass"] = False
    return verdict

# ------------------------------------------------------------------------------------------------------- native


def round_native(core, engine, app, api: str, packs: dict, out: Path) -> dict:
    """Each case's native frame (each API), the program's description of its composite, nothing left failing."""
    import post_stage_check as psc
    import scene_target_check as stc

    frames, failed, described = {}, [], {}
    host = psc._host(core, (max(c.card[0] for c in CASES), max(c.card[1] for c in CASES)))
    try:
        for case in CASES:
            passes, targets, values = program(case, packs)
            scene = stc.Scene(core, engine, host, case.card, 1.0, packs, passes=passes, targets=targets,
                              settings=values)
            try:
                textures = scene.targets(app)
                frames[case.name] = {"native": psc._entry(psc._frame(host, case.card), case.card)}
                if "rays.light" in textures:
                    frames[case.name]["rays"] = textures["rays.light"]
                state = scene.mode.state()
            finally:
                psc._close(scene, host, app)
            if state.get("content_failing"):
                failed.append(f"{case.name}: {state.get('content_failure')}")
            show = next((p for p in (state.get("program") or {}).get("passes", ()) if p.get("name") == "show"), {})
            want = {"bloom": "with_glow", "alone": "alone", "rays_off": None}[case.form]
            shafts_sampler = [s for s in show.get("samplers", ()) if s.get("name") == "uShafts"]
            described[case.name] = {"shafts": show.get("shafts"), "samplers": show.get("samplers")}
            if show.get("shafts") != want or bool(shafts_sampler) != case.rays or any(
                    s.get("filter") != "linear" for s in shafts_sampler):
                failed.append(f"{case.name}: the composite is described as {described[case.name]}")
    finally:
        host.close()
    _store(out, api, frames)
    return {"pass": not failed, "failed": failed, "described": described}


def cross_compare(out: Path, apis) -> dict:
    """Rule (a): native OpenGL against Python's frame; rule (b): native Vulkan against native OpenGL."""
    reference, opengl, vulkan = _restore(out, "reference"), _restore(out, "opengl"), _restore(out, "vulkan")
    result: dict = {"rule_a": {}, "rule_b": {}, "failed": []}
    for case in CASES:
        if "opengl" in apis:
            if case.name not in opengl or case.name not in reference:
                result["failed"].append(f"rule a: {case.name} missing")
            else:
                verdict = judge(opengl[case.name]["native"], reference[case.name]["python"],
                                python=reference[case.name]["python"], scatter=FRAME_RULE_SCATTER["a"])
                result["rule_a"][case.name] = {k: verdict.get(k) for k in ("pass", "differing_pixels", "max_level")}
                if not verdict["pass"]:
                    result["failed"].append(f"rule a: {case.name} ({verdict['reasons']})")
        if "vulkan" in apis and "opengl" in apis:
            if case.name not in vulkan or case.name not in opengl or case.name not in reference:
                result["failed"].append(f"rule b: {case.name} missing")
            else:
                verdict = judge(vulkan[case.name]["native"], opengl[case.name]["native"],
                                python=reference[case.name]["python"], scatter=FRAME_RULE_SCATTER["b"])
                result["rule_b"][case.name] = {k: verdict.get(k) for k in ("pass", "differing_pixels", "max_level")}
                if not verdict["pass"]:
                    result["failed"].append(f"rule b: {case.name} ({verdict['reasons']})")
    result["pass"] = not result["failed"]
    return result
