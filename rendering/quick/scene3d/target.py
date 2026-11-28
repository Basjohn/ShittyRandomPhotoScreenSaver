"""The multisampled scene target: smooth 3D edges for any pixel rect of Quick's target.

``begin`` redirects drawing into a colour+depth multisampled framebuffer that
covers ``rect`` (by default the item's pixel bounds) and offsets the viewport,
so the frame's own matrix draws exactly as it would directly. ``end`` resolves
and composites it back through the item quad; Quick's scissor, stencil (the
Visualizer card clip) and item bounds then apply as for a direct draw.

The colour attachment is a texture the composite reads directly, averaging the
samples itself: there is no resolve blit. (A ``glBlitFramebuffer`` resolve of
drawn content measured ~0.5 ms at 2560x1440 on an RTX 4090, 1 or 4 samples
alike; the shader average costs a few hundredths of that.) Bloom and motion blur
need one resolved image, so with either a resolve pass writes it first.

With motion blur the target has a second attachment, the screen motion of each
pixel's surface over the shutter (see ``motion.MotionBlur``). It is write-protected
while the scene draws; a pass that moves opens it with ``velocity_writes()``.

An **overlay** scope (``overlay=`` an opacity) is for a scene drawn over what Quick has
already drawn (a Visualizer over its card): the target clears to transparent and the
composite hands the resolved scene back as straight alpha, times the opacity, to the
caller's blend state (the Visualizer host blends straight alpha). Where nothing was drawn
the composite discards, so the card shows through untouched. Motion blur is a transition
facility and is refused in an overlay.

An overlay's alpha is coverage, so its **bloom** cannot read emitted light from alpha as an
opaque scene's does: with ``bloom`` an overlay target has a second attachment (location 1,
RGBA16F) for the light each pixel emits, written only inside ``emission_writes()`` (the
passes write ``sceneEmission(light)``, ``SCENE_EMISSION_GLSL``). The emission is blurred by the
shared bloom chain, and the composite lays the scene over what is drawn with its glow added:
premultiplied, under a blend this target sets and restores for that one draw, so the glow
brightens the backdrop exactly and never darkens it. Without emission writes nothing glows.

With ``shafts`` an overlay target also has a shaft-source attachment (location 2, R16F) for visible light
rays: the mode draws its light's source into it inside ``shaft_writes()`` (colour and emission are masked
there), hands the target a ``ShaftLight`` with ``set_shaft_light``, and ``end`` turns the source into rays
(``shafts.LightShafts``) that the composite adds in their colour. Without a ``ShaftLight`` that frame, or
without ``shafts``, the target composites exactly as before.

With ``depth_texture`` the depth attachment is a texture (DEPTH_COMPONENT32F, multisampled with the colour)
instead of a renderbuffer, so the scene's depth can be read; ``background()`` then captures, mid-scope, what has been
drawn so far as plain textures (colour averaged over samples, the nearest depth of each pixel) for later passes to
sample: transparent surfaces refracting or fading against what is actually behind them. ``background()`` works
without ``depth_texture`` too (colour only, depth reads as the far plane). Without either, nothing changes.

With ``oit`` the target holds order-independent transparency (weighted blended, McGuire and Bavoil 2013): passes
drawn inside ``transparent_writes()`` write ``sceneTransparent(premultiplied, alpha, view_depth)``
(``SCENE_OIT_GLSL``) into an RGBA16F accumulation and an R16F revealage that share the scene's depth (tested, not
written) and, with bloom, its emission (location 2, added); leaving the scope composites their weighted average over
what was drawn, per sample, premultiplied. Any number of overlapping transparent surfaces then give the same picture in
any draw order. Without ``oit`` nothing is allocated and nothing changes.

``scope`` restores Quick's framebuffers, viewport and scissor even when the
scene raises, so a consumer needs no fence change of its own (the Visualizer
fence stays as it is: modes that do not use a target pay nothing).

Allocation rounds up to 64 px and is reused while the rect fits, so a CUSTOM
resize drag does not reallocate per frame. The owner releases the target: a
transition at the host's ``park()`` after each run, a Visualizer mode when it
retires. Failed deletions keep their handles for retry.

``warm`` allocates the same textures ahead of a run, one unit per call (S10): the
target, its resolve copies, the motion-blur chain, the bloom chain. At 3840x2160 each
unit costs 1-3.5 ms of CPU; allocated at the run's first frame together they cost the
render thread 10-29 ms. Nothing is held between runs that ``park()`` does not already
release: the next transition's warm-up allocates again.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from typing import Iterator

from rendering.lazy_gl import gl_module

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.scene3d import SCENE_OUTPUT_DITHER_GLSL, Scene3DBlockLayout
from rendering.quick import gl_query

from .frame import SceneFrame, item_pixel_rect, item_quad_vertex_source, scene_output_frame
from .motion import MOTION_BLUR_PROGRAMS, MotionBlur
from .post import BLOOM_PROGRAMS, FULLSCREEN_VERTEX_SOURCE, BloomChain
from .shafts import SHAFT_PROGRAMS, SHAFT_SAMPLES_PROGRAMS, LightShafts, ShaftLight
from .uniforms import PASS_BLOCK_BINDING, PassBlocks

gl = gl_module("OpenGL.GL", __name__, "gl")

SCENE_TARGET_BUCKET = 64

# N1.6: every value the target's passes set is in one std140 pass block per program (``PassBlocks``, bound at
# PASS_BLOCK_BINDING by the resources the program lives in). Binding plan, one namespace per program: the scene (or its
# samples) 0, the glow (or the motion samples, the depth) 1, the shafts 2, the conventions block 17, the pass block 18.
# Every composite declares the one composite block; a program reads the members it uses.
SCENE_COMPOSITE_BLOCK = Scene3DBlockLayout.of("SceneComposite", (
    ("uMatrix", "mat4"),
    ("uOutputViewport", "ivec4"),   # an oriented composite: Quick's physical viewport
    ("uShaftColour", "vec3"),
    ("uBloomStrength", "float"),    # 0 without bloom
    ("uItemSize", "vec2"),
    ("uOrigin", "ivec2"),
    ("uExtent", "ivec2"),
    ("uBloomScale", "vec2"),        # 1 / allocation size: the glow covers the allocation at half size
    ("uOpacity", "float"),
    ("uHdrExposure", "float"),      # > 0: an HDR scene, tone mapped (ACES fit) at this exposure; 0: as drawn
    ("uSamples", "int"),
    ("uSceneRotation", "int"),      # an oriented composite: the scene's quarter turns
))
# The resolves and the background capture.
SCENE_RESOLVE_BLOCK = Scene3DBlockLayout.of("SceneResolve", (("uSamples", "int"), ("uHasDepth", "int")))
_COMPOSITE_BLOCK_GLSL = SCENE_COMPOSITE_BLOCK.glsl(PASS_BLOCK_BINDING)
_RESOLVE_BLOCK_GLSL = SCENE_RESOLVE_BLOCK.glsl(PASS_BLOCK_BINDING)
# The item quad every composite draws with: the composite block in both stages.
SCENE_COMPOSITE_VERTEX = item_quad_vertex_source(_COMPOSITE_BLOCK_GLSL)

# The average of a multisampled texel's samples (what a resolve blit computes); its block (with uSamples) comes first.
_RESOLVE_GLSL = """
layout(binding = 0) uniform sampler2DMS uSceneSamples;
vec4 sceneResolved(ivec2 texel) {
    vec4 sum = vec4(0.0);
    for (int i = 0; i < uSamples; ++i) sum += texelFetch(uSceneSamples, texel, i);
    return sum / float(uSamples);
}
"""

_COMPOSITE_HEADER = """#version 460 core
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 FragColor;
""" + _COMPOSITE_BLOCK_GLSL

_ORIENTED_COMPOSITE_HEADER = _COMPOSITE_HEADER + """
ivec2 sceneTexel() {
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    if (uSceneRotation != 0) {
        pixel -= uOutputViewport.xy;
        if (uSceneRotation == 1) pixel = ivec2(uOutputViewport.w - 1 - pixel.y, pixel.x);
        else if (uSceneRotation == 2) pixel = uOutputViewport.zw - ivec2(1) - pixel;
        else pixel = ivec2(pixel.y, uOutputViewport.z - 1 - pixel.x);
    }
    return pixel - uOrigin;
}
"""

# From a single-sample (or resolved) scene, with the glow added.
_COMPOSITE_FRAGMENT = _COMPOSITE_HEADER + """
layout(binding = 0) uniform sampler2D uScene;
layout(binding = 1) uniform sampler2D uBloom;
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    vec3 colour = texelFetch(uScene, texel, 0).rgb;
    if (uBloomStrength > 0.0) colour += texture(uBloom, (vec2(texel) + 0.5) * uBloomScale).rgb * uBloomStrength;
    // The target's alpha may carry emissive light for the bloom; Quick gets opaque pixels.
    FragColor = vec4(colour, 1.0);
}
"""

# Straight from the multisampled scene: resolve and composite in one pass.
_COMPOSITE_SAMPLES_FRAGMENT = _COMPOSITE_HEADER + _RESOLVE_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    FragColor = vec4(sceneResolved(texel).rgb, 1.0);
}
"""

# What an overlay pass writes to its emission output: the light, with its brightness in alpha
# (the bloom chain's bright pass scales colour to alpha's brightness).
SCENE_EMISSION_GLSL = """
vec4 sceneEmission(vec3 light) {
    return vec4(light, dot(light, vec3(0.2126, 0.7152, 0.0722)));
}
"""
# An opaque or added pass's emission output at location 1 (``emission_writes``). A program drawn into a target without
# an emission attachment (Waveform's planar reflection, the floor's pre-pass) is compiled with ``SRPSS_NO_EMISSION``
# defined: the write lands in a plain variable, so the program writes one output per attachment, as the native core
# requires; OpenGL drops a write past the attachments, so the Python renderer draws either form alike.
SCENE_EMISSION_OUTPUT_GLSL = """#ifdef SRPSS_NO_EMISSION
vec4 Emission;
#else
layout(location=1) out vec4 Emission;
#endif
"""

# What a pass drawn inside ``transparent_writes()`` writes: its premultiplied colour and coverage, weighted by depth
# so nearer surfaces count for more (McGuire and Bavoil's equation 10 on view depth, in scene units), into the
# accumulation (location 0) and revealage (location 1). Emission, when the target has it, goes to location 2.
SCENE_OIT_GLSL = """
layout(location = 0) out vec4 SceneAccum;
layout(location = 1) out vec4 SceneReveal;
void sceneTransparent(vec3 premultiplied, float alpha, float viewDepth) {
    float z = abs(viewDepth);
    float weight = clamp(10.0 / (1e-5 + pow(z / 5.0, 2.0) + pow(z / 200.0, 6.0)), 1e-2, 3e3);
    weight *= clamp(alpha * 10.0, 0.0, 1.0) + 0.01;
    // The accumulation is half float (max ~65504): a layer's weighted light stays <= 2048, so about 32 bright
    // (HDR) layers at the eye still sum finitely (unbounded, near giants overflowed to infinity / NaN).
    weight = min(weight, 2048.0 / max(1.0, max(max(premultiplied.r, premultiplied.g), premultiplied.b)));
    SceneAccum = vec4(premultiplied, alpha) * weight;
    SceneReveal = vec4(alpha);
}
"""

# Composite the transparent layer over the scene: the weighted average colour, covering 1 - revealage, premultiplied.
_OIT_RESOLVE_FRAGMENT = """#version 460 core
layout(location = 0) out vec4 FragColor;
layout(binding = 0) uniform sampler2D uAccum;
layout(binding = 1) uniform sampler2D uReveal;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    ivec2 texel = fragTexel(textureSize(uAccum, 0));   // drawn over the scene, the accumulation's size
    float coverage = 1.0 - texelFetch(uReveal, texel, 0).r;
    if (coverage <= 1.0 / 1024.0) discard;
    vec4 accum = texelFetch(uAccum, texel, 0);
    FragColor = vec4(accum.rgb / max(accum.a, 1e-5) * coverage, coverage);
}
"""
_OIT_RESOLVE_SAMPLES_FRAGMENT = """#version 460 core
layout(location = 0) out vec4 FragColor;
layout(binding = 0) uniform sampler2DMS uAccum;
layout(binding = 1) uniform sampler2DMS uReveal;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    // gl_SampleID runs this once per sample, so each sample composites its own layer.
    ivec2 texel = fragTexel(textureSize(uAccum));
    float coverage = 1.0 - texelFetch(uReveal, texel, gl_SampleID).r;
    if (coverage <= 1.0 / 1024.0) discard;
    vec4 accum = texelFetch(uAccum, texel, gl_SampleID);
    FragColor = vec4(accum.rgb / max(accum.a, 1e-5) * coverage, coverage);
}
"""
OIT_PROGRAMS = (("scene_oit_resolve", FULLSCREEN_VERTEX_SOURCE, _OIT_RESOLVE_FRAGMENT),)
OIT_SAMPLES_PROGRAMS = (("scene_oit_resolve_samples", FULLSCREEN_VERTEX_SOURCE, _OIT_RESOLVE_SAMPLES_FRAGMENT),)

# An overlay with bloom: the scene premultiplied, its glow added, for a premultiplied blend.
_OVERLAY_BLOOM_GLSL = SCENE_OUTPUT_DITHER_GLSL + """
layout(binding = 1) uniform sampler2D uBloom;
vec3 sceneToneMap(vec3 x) {
    x *= uHdrExposure;
    return clamp(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
vec4 sceneOverlayBloom(vec4 scene, ivec2 texel) {
    vec3 glow = texture(uBloom, (vec2(texel) + 0.5) * uBloomScale).rgb * uBloomStrength;
    if (scene.a <= 0.0 && max(glow.r, max(glow.g, glow.b)) < 1.0 / 512.0) discard;
    vec3 light = scene.rgb + glow;
    if (uHdrExposure > 0.0) {
        // Tone map the straight colour, so coverage at an overlay's edge is kept.
        float cover = max(scene.a, 1e-4);
        light = sceneToneMap(light / cover) * cover;
    }
    // The glow and shafts are smooth float light written to an 8-bit output: dark, slow gradients (a halo or a
    // shaft fading over hundreds of pixels) stepped into visible contour bands. Triangular dither of one output
    // step, from the exact integer hash (R-94), only where glow was added, so a pixel without glow is untouched.
    if (max(glow.r, max(glow.g, glow.b)) >= SCENE_DITHER_FLOOR) light += sceneOutputDither(texel);
    return vec4(light * uOpacity, scene.a * uOpacity);
}
"""
_COMPOSITE_OVERLAY_BLOOM_FRAGMENT = _COMPOSITE_HEADER + "layout(binding = 0) uniform sampler2D uScene;\n" + _OVERLAY_BLOOM_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    FragColor = sceneOverlayBloom(texelFetch(uScene, texel, 0), texel);
}
"""
_COMPOSITE_OVERLAY_BLOOM_SAMPLES_FRAGMENT = _COMPOSITE_HEADER + _RESOLVE_GLSL + _OVERLAY_BLOOM_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    FragColor = sceneOverlayBloom(sceneResolved(texel), texel);
}
"""

_SHAFT_GLOW = "    vec3 glow = texture(uBloom, (vec2(texel) + 0.5) * uBloomScale).rgb * uBloomStrength;\n"


def _with_shafts(fragment: str) -> str:
    """The overlay-bloom composite with light shafts added to its glow (the one transform that makes the
    shafts variants; without shafts the original programs draw, so nothing else changes)."""
    assert fragment.count(_SHAFT_GLOW) == 1 and fragment.count("vec4 sceneOverlayBloom(") == 1
    fragment = fragment.replace(
        "vec4 sceneOverlayBloom(",
        "layout(binding = 2) uniform sampler2D uShafts;     // half size, like the glow\n"
        "vec4 sceneOverlayBloom(")
    return fragment.replace(_SHAFT_GLOW, _SHAFT_GLOW
                            # Rays light the air in front of what was drawn, never the empty card around it.
                            + "    glow += texture(uShafts, (vec2(texel) + 0.5) * uBloomScale).r * uShaftColour"
                            " * scene.a;\n")


_COMPOSITE_OVERLAY_SHAFTS_FRAGMENT = _with_shafts(_COMPOSITE_OVERLAY_BLOOM_FRAGMENT)
_COMPOSITE_OVERLAY_SHAFTS_SAMPLES_FRAGMENT = _with_shafts(_COMPOSITE_OVERLAY_BLOOM_SAMPLES_FRAGMENT)

# An overlay: the resolved scene as straight alpha (its colour was blended over transparent
# black, so it is premultiplied), times the opacity; nothing drawn shows what lies below.
_OVERLAY_GLSL = """
vec4 sceneOverlay(vec4 colour) {
    if (colour.a <= 0.0) discard;
    return vec4(colour.rgb / colour.a, colour.a * uOpacity);
}
"""
_COMPOSITE_OVERLAY_FRAGMENT = _COMPOSITE_HEADER + "layout(binding = 0) uniform sampler2D uScene;\n" + _OVERLAY_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    FragColor = sceneOverlay(texelFetch(uScene, texel, 0));
}
"""
_COMPOSITE_OVERLAY_SAMPLES_FRAGMENT = _COMPOSITE_HEADER + _RESOLVE_GLSL + _OVERLAY_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;
    if (any(lessThan(texel, ivec2(0))) || any(greaterThanEqual(texel, uExtent))) discard;
    FragColor = sceneOverlay(sceneResolved(texel));
}
"""

# Generated once from the same composites: ordinary sources and keys remain byte-identical. Only an active turn
# links the oriented variant and binds its two uniforms; warm-up derives the same variant below.
_ORIENTED_COMPOSITES = {
    source: source.replace(_COMPOSITE_HEADER, _ORIENTED_COMPOSITE_HEADER).replace(
        "ivec2 texel = ivec2(gl_FragCoord.xy) - uOrigin;", "ivec2 texel = sceneTexel();")
    for source in (_COMPOSITE_FRAGMENT, _COMPOSITE_SAMPLES_FRAGMENT, _COMPOSITE_OVERLAY_FRAGMENT,
                   _COMPOSITE_OVERLAY_SAMPLES_FRAGMENT, _COMPOSITE_OVERLAY_BLOOM_FRAGMENT,
                   _COMPOSITE_OVERLAY_BLOOM_SAMPLES_FRAGMENT, _COMPOSITE_OVERLAY_SHAFTS_FRAGMENT,
                   _COMPOSITE_OVERLAY_SHAFTS_SAMPLES_FRAGMENT)
}

# What has been drawn so far, captured mid-scope for later passes: colour, and the nearest depth (window depth).
_BACKGROUND_FRAGMENT = """#version 460 core
layout(location = 0) out vec4 Colour;
layout(location = 1) out vec4 Depth;
layout(binding = 0) uniform sampler2D uColour;
layout(binding = 1) uniform sampler2D uDepth;
""" + _RESOLVE_BLOCK_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    ivec2 texel = fragTexel(textureSize(uColour, 0));   // the capture is the scene's size
    Colour = texelFetch(uColour, texel, 0);
    Depth = vec4(uHasDepth == 1 ? viewDepthFromDepthTexture(texelFetch(uDepth, texel, 0).r) : 1.0);
}
"""
_BACKGROUND_SAMPLES_FRAGMENT = """#version 460 core
layout(location = 0) out vec4 Colour;
layout(location = 1) out vec4 Depth;
layout(binding = 0) uniform sampler2DMS uColour;
layout(binding = 1) uniform sampler2DMS uDepth;
""" + _RESOLVE_BLOCK_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    ivec2 texel = fragTexel(textureSize(uColour));
    vec4 sum = vec4(0.0);
    float nearest = 1.0;
    for (int i = 0; i < uSamples; ++i) {
        sum += texelFetch(uColour, texel, i);
        if (uHasDepth == 1) nearest = min(nearest, viewDepthFromDepthTexture(texelFetch(uDepth, texel, i).r));
    }
    Colour = sum / float(uSamples);
    Depth = vec4(nearest);
}
"""
BACKGROUND_PROGRAMS = (("scene_background", FULLSCREEN_VERTEX_SOURCE, _BACKGROUND_FRAGMENT),)
BACKGROUND_SAMPLES_PROGRAMS = (("scene_background_samples", FULLSCREEN_VERTEX_SOURCE, _BACKGROUND_SAMPLES_FRAGMENT),)

# The whole allocation, resolved for the post effects (outside the rect it is cleared black).
_RESOLVE_FRAGMENT = ("#version 460 core\nlayout(location = 0) out vec4 FragColor;\n" + _RESOLVE_BLOCK_GLSL + _RESOLVE_GLSL
                     + SRPSS_CONVENTIONS_FRAGMENT_GLSL) + """
void main() {
    FragColor = sceneResolved(fragTexel(textureSize(uSceneSamples)));
}
"""

# The same, with the screen motion averaged into the second output.
_RESOLVE_MOTION_FRAGMENT = ("#version 460 core\nlayout(location = 0) out vec4 FragColor;\n"
                            "layout(location = 1) out vec4 Motion;\n" + _RESOLVE_BLOCK_GLSL + _RESOLVE_GLSL
                            + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
layout(binding = 1) uniform sampler2DMS uMotionSamples;
void main() {
    ivec2 texel = fragTexel(textureSize(uSceneSamples));
    FragColor = sceneResolved(texel);
    vec2 sum = vec2(0.0);
    for (int i = 0; i < uSamples; ++i) sum += texelFetch(uMotionSamples, texel, i).xy;
    Motion = vec4(sum / float(uSamples), 0.0, 1.0);
}
""")


def scene_target_programs(samples: int, bloom: bool, motion: bool,
                          overlay: bool = False, shafts: bool = False, *, background: bool = False,
                          oit: bool = False, hdr: bool = False, rotation: int = 0) -> tuple[tuple[str, str, str], ...]:
    """(key, vertex, fragment) of every program ``end`` draws with for this setup, for a gradual
    warm-up. Keep in step with ``end`` (the warm-up bar renders a first frame that must compile
    nothing). With ``shafts`` (an overlay's light shafts) both the frames with a light and those
    without are covered. ``background`` adds what ``background()`` captures with, ``oit`` what
    ``transparent_writes()`` resolves with, and ``hdr`` (an overlay with bloom) the composite's own
    HDR instance in place of the plain one."""
    multisampled = int(samples) > 1
    if hdr and not (overlay and bloom):
        raise ValueError("an HDR scene target tone maps in its overlay bloom composite")
    programs = [*((BACKGROUND_SAMPLES_PROGRAMS if multisampled else BACKGROUND_PROGRAMS) if background else ()),
                *((OIT_SAMPLES_PROGRAMS if multisampled else OIT_PROGRAMS) if oit else ())]
    for entry in _end_programs(multisampled, bloom, motion, overlay, shafts):
        if hdr and entry[0].startswith(("scene_overlay_bloom", "scene_overlay_shafts")):
            entry = (entry[0] + "_hdr", *entry[1:])
        # A (key, compute source) entry (the motion tile max) has no fragment to orient.
        if rotation and len(entry) == 3 and entry[2] in _ORIENTED_COMPOSITES:
            entry = (entry[0] + "_oriented", entry[1], _ORIENTED_COMPOSITES[entry[2]])
        programs.append(entry)
    return tuple(programs)


def _end_programs(multisampled: bool, bloom: bool, motion: bool, overlay: bool,
                  shafts: bool) -> tuple[tuple[str, str, str], ...]:
    if overlay and shafts:
        if motion:
            raise ValueError("an overlay scene target has no motion blur")
        programs = list(_end_programs(multisampled, bloom, False, True, False))
        programs.extend(SHAFT_SAMPLES_PROGRAMS if multisampled else SHAFT_PROGRAMS)
        programs.append(("scene_overlay_shafts_samples", SCENE_COMPOSITE_VERTEX,
                         _COMPOSITE_OVERLAY_SHAFTS_SAMPLES_FRAGMENT) if multisampled
                        else ("scene_overlay_shafts", SCENE_COMPOSITE_VERTEX, _COMPOSITE_OVERLAY_SHAFTS_FRAGMENT))
        return tuple(programs)
    if overlay:
        if motion:
            raise ValueError("an overlay scene target has no motion blur")
        if bloom:
            programs = [("scene_resolve", FULLSCREEN_VERTEX_SOURCE, _RESOLVE_FRAGMENT)] if multisampled else []
            programs.extend(BLOOM_PROGRAMS)
            programs.append(("scene_overlay_bloom_samples", SCENE_COMPOSITE_VERTEX,
                             _COMPOSITE_OVERLAY_BLOOM_SAMPLES_FRAGMENT) if multisampled
                            else ("scene_overlay_bloom", SCENE_COMPOSITE_VERTEX, _COMPOSITE_OVERLAY_BLOOM_FRAGMENT))
            return tuple(programs)
        if multisampled:
            return (("scene_overlay_samples", SCENE_COMPOSITE_VERTEX, _COMPOSITE_OVERLAY_SAMPLES_FRAGMENT),)
        return (("scene_overlay", SCENE_COMPOSITE_VERTEX, _COMPOSITE_OVERLAY_FRAGMENT),)
    if not (bloom or motion):
        if multisampled:
            return (("scene_composite_samples", SCENE_COMPOSITE_VERTEX, _COMPOSITE_SAMPLES_FRAGMENT),)
        return (("scene_composite", SCENE_COMPOSITE_VERTEX, _COMPOSITE_FRAGMENT),)
    programs: list[tuple[str, str, str]] = []
    if multisampled:
        programs.append(("scene_resolve_motion", FULLSCREEN_VERTEX_SOURCE, _RESOLVE_MOTION_FRAGMENT) if motion
                        else ("scene_resolve", FULLSCREEN_VERTEX_SOURCE, _RESOLVE_FRAGMENT))
    if motion:
        programs.extend(MOTION_BLUR_PROGRAMS)
    if bloom:
        programs.extend(BLOOM_PROGRAMS)
    programs.append(("scene_composite", SCENE_COMPOSITE_VERTEX, _COMPOSITE_FRAGMENT))
    return tuple(programs)


def warm_run_resources(target: "SceneTarget", trails, size: tuple[int, int] | None, samples: int, *,
                       motion_blur: bool = False, bloom: bool = False, with_trails: bool = False,
                       overlay: bool = False, shafts: bool = False) -> bool:
    """One step of allocating ahead what a run will allocate at its first frames, for a
    renderer whose scene draws through ``target`` at ``size`` device pixels (and ``trails``
    when on). True once nothing is left, or when the run draws without a target."""
    if size is None or not samples:
        return True
    if not target.warm(size, samples, motion_blur=motion_blur, bloom=bloom, overlay=overlay, shafts=shafts):
        return False
    return not with_trails or trails.warm(target)


# The plain textures the bloom chain samples (its source: the scene, its resolve, the emission, its resolve).
_BLOOM_SOURCE_KEYS = frozenset({"colour", "emission", "resolve_texture", "emission_resolve"})

_COMPOSITE_DEFAULTS = {"uBloomScale": (0.0, 0.0), "uBloomStrength": 0.0, "uOpacity": 0.0, "uHdrExposure": 0.0,
                       "uShaftColour": (0.0, 0.0, 0.0), "uSamples": 0}


def _composite_block(frame, rect: tuple[int, int, int, int], values: dict) -> bytes:
    """A composite's pass block: the item quad and the scene's rect from the frame (Quick's output frame for a turned
    scene, with its turn), the pass's own ``values``, and zero for what this composite does not read (the HDR
    exposure stays 0, as drawn, unless an HDR target gives one)."""
    x, y, width, height = rect
    rotation = getattr(frame, "scene_output_rotation", 0)
    return SCENE_COMPOSITE_BLOCK.pack({
        **_COMPOSITE_DEFAULTS, **values,
        "uMatrix": frame.matrix_values, "uItemSize": frame.logical_size, "uOrigin": (x, y),
        "uExtent": (width, height), "uSceneRotation": rotation,
        "uOutputViewport": frame.scene_output_viewport if rotation else (0, 0, 0, 0)})


def _blend_state() -> tuple:
    """The current blend enable, functions and equations (to hand back to the caller)."""
    return (gl_query.is_enabled(gl.GL_BLEND),
            *(gl_query.get_int(name) for name in (gl.GL_BLEND_SRC_RGB, gl.GL_BLEND_DST_RGB, gl.GL_BLEND_SRC_ALPHA,
                                                  gl.GL_BLEND_DST_ALPHA, gl.GL_BLEND_EQUATION_RGB,
                                                  gl.GL_BLEND_EQUATION_ALPHA)))


def _bucket(size: int) -> int:
    return max(SCENE_TARGET_BUCKET, -(-int(size) // SCENE_TARGET_BUCKET) * SCENE_TARGET_BUCKET)


def _new_texture(target: int, label: str) -> int:
    """Create one owned texture without changing a Quick texture-unit binding."""
    name = (ctypes.c_uint * 1)()
    gl.glCreateTextures(target, 1, name)
    texture = int(name[0])
    if not texture:
        raise RuntimeError(f"{label} texture allocation failed")
    return texture


def _new_framebuffer(label: str) -> int:
    """Create one owned framebuffer without replacing Quick's draw/read target."""
    name = (ctypes.c_uint * 1)()
    gl.glCreateFramebuffers(1, name)
    framebuffer = int(name[0])
    if not framebuffer:
        raise RuntimeError(f"{label} framebuffer allocation failed")
    return framebuffer


class SceneTarget:
    def __init__(self, label: str) -> None:
        self.label = label
        # allocated width, height, requested samples, with motion, with emission, with shafts, with a depth texture,
        # with order-independent transparency, HDR (half-float colour, background and resolve)
        self._key: tuple[int, int, int, bool, bool, bool, bool, bool, bool] | None = None
        self._exposure = 0.0
        self._samples = 0                                # samples allocated (1 = a plain texture)
        # colour / velocity: the scene's attachments (multisampled when _samples > 1);
        # resolve_*: their resolved copies for the post effects.
        self._names = {"fbo": 0, "colour": 0, "velocity": 0, "depth": 0, "resolve_fbo": 0, "resolve_texture": 0,
                       "resolve_velocity": 0, "emission": 0, "emission_resolve_fbo": 0, "emission_resolve": 0,
                       "shafts": 0, "depth_texture": 0, "background_fbo": 0, "background_colour": 0,
                       "background_depth": 0, "oit_fbo": 0, "oit_accum": 0, "oit_reveal": 0}
        self._inherited = (0, 0)
        self._scissor = False
        self._rect = (0, 0, 0, 0)
        self._overlay: float | None = None
        # The caller's blend state, kept by an overlay with bloom (the bloom chain resets blending).
        self._inherited_blend: tuple | None = None
        self._bloom = BloomChain(label)
        self._motion = MotionBlur(label)
        self._shafts = LightShafts(label)
        self._shaft_light: ShaftLight | None = None
        # The pass blocks of the target's own passes (composite, resolves, background capture); per run like the rest.
        self._blocks = PassBlocks(label)

    @property
    def has_resources(self) -> bool:
        return (any(self._names.values()) or self._bloom.has_resources or self._motion.has_resources
                or self._shafts.has_resources or self._blocks.has_resources)

    @property
    def framebuffer(self) -> int:
        """The scene's own framebuffer: the one bound for drawing inside an open scope."""
        return self._names["fbo"]

    @property
    def allocation(self) -> tuple[int, int, int] | None:
        """(width, height, samples) currently allocated, if any."""
        return None if self._key is None else (self._key[0], self._key[1], self._samples)

    @contextmanager
    def scope(self, frame: SceneFrame, samples: int, resources,
              rect: tuple[int, int, int, int] | None = None, bloom: float = 0.0,
              motion_blur: bool = False, overlay: float | None = None, shafts: bool = False,
              depth_texture: bool = False, oit: bool = False, hdr: float | None = None,
              bloom_stage: bool = False) -> Iterator[None]:
        """Draw the enclosed passes through the target; Quick's bindings come back either way.

        With ``hdr`` (an exposure, overlay with bloom only) the scene's colour, background capture and resolve are
        half-float, so light brighter than white is kept for every pass that reads it (refraction, reflection,
        bloom), and the composite tone maps it (ACES fit) once at that exposure.

        With ``bloom`` > 0 the emissive light the passes wrote into alpha glows
        (see ``post.BloomChain``); the passes must then write alpha deliberately. ``bloom_stage`` keeps that stage
        (emission, chain, and the HDR tone map) in place at strength 0, where it adds nothing: a strength that
        crosses 0 then fades to nothing instead of switching the composite path (fade, never vanish).
        With ``motion_blur`` the passes that move write their screen motion inside
        ``velocity_writes()`` (see ``motion.MotionBlur``). With ``overlay`` (an opacity)
        the scene is laid over what is already drawn (see the module notes). With ``shafts`` (an
        overlay only) the passes may draw a light's source inside ``shaft_writes()`` and hand its
        ``ShaftLight`` to ``set_shaft_light`` for visible rays.
        """
        if overlay is not None and motion_blur:
            raise ValueError(f"{self.label}: an overlay scene target has no motion blur")
        if shafts and overlay is None:
            raise ValueError(f"{self.label}: light shafts need an overlay scene target")
        staged = bloom > 0.0 or bloom_stage
        if hdr is not None and (overlay is None or not staged):
            raise ValueError(f"{self.label}: an HDR scene target tone maps in its overlay bloom composite")
        self.begin(frame, samples, rect, motion_blur, overlay=overlay,
                   emission=overlay is not None and staged, shafts=shafts, depth_texture=depth_texture,
                   oit=oit, hdr=hdr is not None, bloom=staged)
        self._exposure = 0.0 if hdr is None else max(float(hdr), 1e-3)
        try:
            yield
        except BaseException:
            self._restore_inherited(frame)
            self._restore_inherited_blend()
            raise
        self.end(frame, resources, bloom, staged)

    @contextmanager
    def emission_writes(self) -> Iterator[None]:
        """Let the enclosed passes write emitted light (location 1), added up across passes; a no-op
        without overlay bloom. (The caller's blend, captured at ``begin``, returns at ``end``.)"""
        if not self._names["emission"]:
            yield
            return
        gl.glEnablei(gl.GL_BLEND, 1)
        gl.glBlendEquationSeparatei(1, gl.GL_FUNC_ADD, gl.GL_FUNC_ADD)
        gl.glBlendFuncSeparatei(1, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE)
        gl.glColorMaski(1, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        try:
            yield
        finally:
            gl.glColorMaski(1, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)

    @contextmanager
    def shaft_writes(self) -> Iterator[None]:
        """Let the enclosed passes write only the light-shaft source (location 2; colour and emission are
        masked, the source overwritten unblended); a no-op without shafts."""
        if not self._names["shafts"]:
            yield
            return
        prior = gl_query.get_indexed_bools(gl.GL_COLOR_WRITEMASK, 1)
        blend = bool(gl.glIsEnabledi(gl.GL_BLEND, 2))
        gl.glColorMaski(0, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)
        gl.glColorMaski(1, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)
        gl.glColorMaski(2, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        gl.glDisablei(gl.GL_BLEND, 2)
        try:
            yield
        finally:
            gl.glColorMaski(2, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)
            gl.glColorMaski(1, *prior)
            gl.glColorMaski(0, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
            if blend:
                gl.glEnablei(gl.GL_BLEND, 2)

    def background(self, frame: SceneFrame, resources) -> tuple[int, int]:
        """Capture what has been drawn so far as plain textures (colour, nearest window depth; R32F, the far plane
        without a depth texture), covering the allocation, and carry on drawing into the scene exactly where it
        was: framebuffer, viewport, colour masks, blend, depth test, program and texture units 0-1 come back.
        The textures cover the whole (64 px bucketed) allocation, not the viewport: a later pass addresses them
        by its own pixel, ``gl_FragCoord.xy / allocation``, never by projected screen uv."""
        if self._key is None:
            raise RuntimeError(f"{self.label}: background() needs an open scope")
        if not self._names["background_fbo"]:
            self._allocate_background()
        width, height = self._key[0], self._key[1]
        multisampled = self._samples > 1
        key, vertex, fragment = (BACKGROUND_SAMPLES_PROGRAMS if multisampled else BACKGROUND_PROGRAMS)[0]
        program = resources.program(key, vertex, fragment)
        target = gl.GL_TEXTURE_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_2D
        binding = gl.GL_TEXTURE_BINDING_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_BINDING_2D
        prior_program = gl_query.get_int(gl.GL_CURRENT_PROGRAM)
        prior_active = gl_query.get_int(gl.GL_ACTIVE_TEXTURE)
        prior_viewport = gl_query.get_ints(gl.GL_VIEWPORT, 4)
        blend, depth_test = gl_query.is_enabled(gl.GL_BLEND), gl_query.is_enabled(gl.GL_DEPTH_TEST)
        masks = [gl_query.get_indexed_bools(gl.GL_COLOR_WRITEMASK, i) for i in range(2)]
        units = []
        for unit in range(2):
            gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
            units.append(gl_query.get_int(binding))
        try:
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._names["background_fbo"])
            gl.glViewport(0, 0, width, height)
            gl.glDisable(gl.GL_BLEND)
            gl.glDisable(gl.GL_DEPTH_TEST)
            for i in range(2):
                gl.glColorMaski(i, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
            gl.glUseProgram(program)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(target, self._names["colour"])
            gl.glActiveTexture(gl.GL_TEXTURE1)
            gl.glBindTexture(target, self._names["depth_texture"])
            with self._blocks.bound(SCENE_RESOLVE_BLOCK.pack({
                    "uSamples": self._samples if multisampled else 0,
                    "uHasDepth": 1 if self._names["depth_texture"] else 0})):
                gl.glBindVertexArray(frame.quad_vao)
                gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        finally:
            for unit in (1, 0):
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(target, units[unit])
            gl.glActiveTexture(prior_active)
            gl.glUseProgram(prior_program)
            for i in range(2):
                gl.glColorMaski(i, *masks[i])
            (gl.glEnable if blend else gl.glDisable)(gl.GL_BLEND)
            (gl.glEnable if depth_test else gl.glDisable)(gl.GL_DEPTH_TEST)
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._names["fbo"])
            gl.glViewport(*prior_viewport)
        return self._names["background_colour"], self._names["background_depth"]

    def _allocate_background(self) -> None:
        width, height = self._key[0], self._key[1]
        self._allocate_plain_texture("background_colour", width, height,
                                     gl.GL_RGBA16F if self._key[8] else gl.GL_RGBA8)
        self._allocate_plain_texture("background_depth", width, height, gl.GL_R32F)
        for key in ("background_colour", "background_depth"):
            for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
                gl.glTextureParameteri(self._names[key], parameter, gl.GL_LINEAR if key == "background_colour"
                                       else gl.GL_NEAREST)
            for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
                gl.glTextureParameteri(self._names[key], wrap, gl.GL_CLAMP_TO_EDGE)
        self._names["background_fbo"] = _new_framebuffer(f"{self.label} background")
        fbo = self._names["background_fbo"]
        gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT0, self._names["background_colour"], 0)
        gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT1, self._names["background_depth"], 0)
        gl.glNamedFramebufferDrawBuffers(fbo, 2, [gl.GL_COLOR_ATTACHMENT0, gl.GL_COLOR_ATTACHMENT1])
        if gl.glCheckNamedFramebufferStatus(fbo, gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"{self.label} background incomplete at {width}x{height}")

    @contextmanager
    def transparent_writes(self, frame: SceneFrame, resources, *, restore: bool = True) -> Iterator[None]:
        """Draw the enclosed passes as order-independent transparent surfaces (``SCENE_OIT_GLSL``): depth-tested
        against what has been drawn, never writing depth; leaving composites them over the scene. Blend, depth and
        colour-mask state come back as they were. Needs ``oit``.

        ``restore=False`` is for a caller that sets the state of its next pass itself: nothing is read back (each
        read is a driver round trip) and leaving sets a fixed state instead: blending off on these draw buffers,
        depth test on, depth writes off, draw buffer 0 written and the others masked as ``begin`` masks them."""
        if not self._names["oit_fbo"]:
            raise RuntimeError(f"{self.label}: transparent_writes() needs a scope opened with oit=True")
        indices = range(3 if self._names["emission"] else 2)
        if restore:
            saved_blend = [(gl_query.get_indexed_int(gl.GL_BLEND_SRC_RGB, i), gl_query.get_indexed_int(gl.GL_BLEND_DST_RGB, i),
                            gl_query.get_indexed_int(gl.GL_BLEND_SRC_ALPHA, i),
                            gl_query.get_indexed_int(gl.GL_BLEND_DST_ALPHA, i),
                            gl_query.get_indexed_int(gl.GL_BLEND_EQUATION_RGB, i),
                            gl_query.get_indexed_int(gl.GL_BLEND_EQUATION_ALPHA, i),
                            bool(gl.glIsEnabledi(gl.GL_BLEND, i))) for i in indices]
            saved_masks = [gl_query.get_indexed_bools(gl.GL_COLOR_WRITEMASK, i) for i in indices]
            depth_test, depth_mask = gl_query.is_enabled(gl.GL_DEPTH_TEST), gl_query.get_bool(gl.GL_DEPTH_WRITEMASK)
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._names["oit_fbo"])
        for i in indices:
            gl.glColorMaski(i, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        gl.glClearBufferfv(gl.GL_COLOR, 0, (0.0, 0.0, 0.0, 0.0))
        gl.glClearBufferfv(gl.GL_COLOR, 1, (1.0, 1.0, 1.0, 1.0))
        for i in indices:
            gl.glEnablei(gl.GL_BLEND, i)
            gl.glBlendEquationSeparatei(i, gl.GL_FUNC_ADD, gl.GL_FUNC_ADD)
        gl.glBlendFuncSeparatei(0, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE)
        gl.glBlendFuncSeparatei(1, gl.GL_ZERO, gl.GL_ONE_MINUS_SRC_COLOR, gl.GL_ZERO, gl.GL_ONE_MINUS_SRC_COLOR)
        if self._names["emission"]:
            gl.glBlendFuncSeparatei(2, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE, gl.GL_ONE)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        try:
            yield
        finally:
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._names["fbo"])
            if not restore:
                try:
                    self._resolve_transparent(frame, resources, restore=False)
                finally:
                    for i in indices:
                        gl.glDisablei(gl.GL_BLEND, i)
                    self._mask_as_begun(indices)
                    gl.glEnable(gl.GL_DEPTH_TEST)
                    gl.glDepthMask(gl.GL_FALSE)
            else:
                self._leave_transparent(frame, resources, indices, saved_blend, saved_masks, depth_test, depth_mask)

    def _leave_transparent(self, frame, resources, indices, saved_blend, saved_masks, depth_test, depth_mask) -> None:
        """Resolve, then hand back the blend, mask and depth state read at entry."""
        try:
            self._resolve_transparent(frame, resources)
        finally:
            for i, (src_rgb, dst_rgb, src_alpha, dst_alpha, eq_rgb, eq_alpha, enabled) in zip(indices, saved_blend):
                gl.glBlendFuncSeparatei(i, src_rgb, dst_rgb, src_alpha, dst_alpha)
                gl.glBlendEquationSeparatei(i, eq_rgb, eq_alpha)
                (gl.glEnablei if enabled else gl.glDisablei)(gl.GL_BLEND, i)
            for i, mask in zip(indices, saved_masks):
                gl.glColorMaski(i, *mask)
            (gl.glEnable if depth_test else gl.glDisable)(gl.GL_DEPTH_TEST)
            gl.glDepthMask(gl.GL_TRUE if depth_mask else gl.GL_FALSE)

    def _mask_as_begun(self, indices) -> None:
        """Colour masks as ``begin`` leaves them: draw buffer 0 written, the emission/velocity (1) and shaft (2)
        buffers masked when allocated (written only inside their scopes), any other written."""
        gl.glColorMaski(0, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        for i in indices:
            if i == 0:
                continue
            masked = (i == 1 and bool(self._names["velocity"] or self._names["emission"])) or (
                i == 2 and bool(self._names["shafts"]))
            value = gl.GL_FALSE if masked else gl.GL_TRUE
            gl.glColorMaski(i, value, value, value, value)

    def _resolve_transparent(self, frame: SceneFrame, resources, *, restore: bool = True) -> None:
        """Composite the accumulated transparent layer over colour (attachment 0 only), premultiplied, per sample.
        ``restore=False`` (``transparent_writes``'s): nothing read back; the program is left in use, units 0-1 are
        left without this target's textures and unit 0 active, and the caller sets the masks."""
        multisampled = self._samples > 1
        key, vertex, fragment = (OIT_SAMPLES_PROGRAMS if multisampled else OIT_PROGRAMS)[0]
        program = resources.program(key, vertex, fragment)
        target = gl.GL_TEXTURE_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_2D
        binding = gl.GL_TEXTURE_BINDING_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_BINDING_2D
        if restore:
            prior_program, prior_active = gl_query.get_int(gl.GL_CURRENT_PROGRAM), gl_query.get_int(gl.GL_ACTIVE_TEXTURE)
            units = []
            for unit in range(2):
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                units.append(gl_query.get_int(binding))
            masks = [gl_query.get_indexed_bools(gl.GL_COLOR_WRITEMASK, i) for i in range(1, 3)]
        else:
            prior_program, prior_active, units, masks = None, gl.GL_TEXTURE0, [0, 0], None
        try:
            for i in (1, 2):
                gl.glColorMaski(i, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)
            gl.glColorMaski(0, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glEnablei(gl.GL_BLEND, 0)
            gl.glBlendEquationSeparatei(0, gl.GL_FUNC_ADD, gl.GL_FUNC_ADD)
            # Overlay alpha is coverage (the layer adds its own); otherwise alpha is emitted brightness, which the
            # layer dims but never adds to.
            gl.glBlendFuncSeparatei(0, gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA,
                                    gl.GL_ONE if self._overlay is not None else gl.GL_ZERO, gl.GL_ONE_MINUS_SRC_ALPHA)
            gl.glUseProgram(program)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(target, self._names["oit_accum"])
            gl.glActiveTexture(gl.GL_TEXTURE1)
            gl.glBindTexture(target, self._names["oit_reveal"])
            gl.glBindVertexArray(frame.quad_vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        finally:
            for unit in (1, 0):
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(target, units[unit])
            gl.glActiveTexture(prior_active)
            if restore:
                gl.glUseProgram(prior_program)
                for i, mask in zip((1, 2), masks):
                    gl.glColorMaski(i, *mask)

    def set_shaft_light(self, light: ShaftLight | None) -> None:
        """This frame's light for the shafts (``None``: no rays this frame); kept until ``end``."""
        self._shaft_light = light if self._names["shafts"] else None

    @contextmanager
    def velocity_writes(self) -> Iterator[None]:
        """Let the enclosed passes write their screen motion (location 1); a no-op without motion blur."""
        if not self._names["velocity"]:
            yield
            return
        gl.glColorMaski(1, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        try:
            yield
        finally:
            gl.glColorMaski(1, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)

    def warm(self, size: tuple[int, int], samples: int, *, motion_blur: bool = False,
             bloom: bool = False, overlay: bool = False, shafts: bool = False, depth_texture: bool = False,
             background: bool = False, oit: bool = False, hdr: bool = False) -> bool:
        """Allocate ahead, one unit per call, what ``scope`` will use at ``size`` (device
        pixels) with these settings; True once all of it is allocated. ``begin`` reuses it."""
        width, height = (int(value) for value in size)
        samples, motion_blur = max(1, int(samples)), bool(motion_blur)
        emission = bool(overlay and bloom)
        shafts = bool(overlay and shafts)
        depth_texture, oit, hdr = bool(depth_texture), bool(oit), bool(hdr)
        key = self._key
        if (key is None or key[2] != samples or key[3] != motion_blur or key[4] != emission
                or key[5] != shafts or key[6] != depth_texture or key[7] != oit or key[8] != hdr
                or width > key[0] or height > key[1]):
            self.release()
            self._inherited = (gl_query.get_int(gl.GL_DRAW_FRAMEBUFFER_BINDING),
                               gl_query.get_int(gl.GL_READ_FRAMEBUFFER_BINDING))
            self._allocate(_bucket(width), _bucket(height), samples, motion_blur, emission, shafts, depth_texture, oit,
                           hdr)
            self._commit()
            return False
        allocation = (self._key[0], self._key[1])
        if not self._blocks.warm():
            return False
        if emission:
            if self._samples > 1 and not self._names["emission_resolve"]:
                self._allocate_emission_resolve()
                return False
        elif self._samples > 1 and (motion_blur or bloom) and not self._names["resolve_texture"]:
            self._allocate_resolve()
            return False
        if motion_blur and not self._motion.warm(allocation):
            return False
        if bloom and not self._bloom.warm(allocation):
            return False
        if shafts and not self._shafts.warm(allocation):
            return False
        if background and not self._names["background_fbo"]:
            self._allocate_background()
            return False
        return True

    def _commit(self) -> None:
        """Clear the new allocation once, so the driver commits its memory now and not at the
        run's first frame."""
        scissor = bool(gl.glIsEnabled(gl.GL_SCISSOR_TEST))
        clear = gl_query.get_floats(gl.GL_COLOR_CLEAR_VALUE, 4)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self._names["fbo"])
        gl.glDisable(gl.GL_SCISSOR_TEST)
        try:
            gl.glClearColor(0.0, 0.0, 0.0, 1.0)
            gl.glClearDepth(1.0)
            gl.glDepthMask(gl.GL_TRUE)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        finally:
            gl.glClearColor(*clear)
            if scissor:
                gl.glEnable(gl.GL_SCISSOR_TEST)
            gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._inherited[0])
            gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, self._inherited[1])

    def begin(self, frame: SceneFrame, samples: int, rect: tuple[int, int, int, int] | None = None,
              motion_blur: bool = False, overlay: float | None = None, emission: bool = False,
              shafts: bool = False, depth_texture: bool = False, oit: bool = False, hdr: bool = False,
              bloom: bool = False) -> None:
        x, y, width, height = tuple(int(v) for v in (rect if rect is not None else item_pixel_rect(frame)))
        if width <= 0 or height <= 0:
            raise ValueError(f"{self.label} scene target needs a positive rect, got {(x, y, width, height)}")
        samples = max(1, int(samples))
        self._inherited = (gl_query.get_int(gl.GL_DRAW_FRAMEBUFFER_BINDING),
                           gl_query.get_int(gl.GL_READ_FRAMEBUFFER_BINDING))
        self._scissor = bool(gl.glIsEnabled(gl.GL_SCISSOR_TEST))
        motion_blur, emission, shafts = bool(motion_blur), bool(emission), bool(shafts)
        depth_texture, oit, hdr = bool(depth_texture), bool(oit), bool(hdr)
        self._exposure = 0.0
        key = self._key
        if (key is None or key[2] != samples or key[3] != motion_blur or key[4] != emission
                or key[5] != shafts or key[6] != depth_texture or key[7] != oit or key[8] != hdr
                or width > key[0] or height > key[1]):
            self.release()
            self._allocate(_bucket(width), _bucket(height), samples, motion_blur, emission, shafts, depth_texture, oit,
                           hdr)
        self._rect = (x, y, width, height)
        self._overlay = None if overlay is None else max(0.0, min(1.0, float(overlay)))
        self._inherited_blend = _blend_state() if emission or shafts else None
        self._shaft_light = None
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self._names["fbo"])
        gl.glDisable(gl.GL_SCISSOR_TEST)
        clear = gl_query.get_floats(gl.GL_COLOR_CLEAR_VALUE, 4)
        try:
            # The motion attachment clears to no motion; an overlay's colour to transparent. With bloom alpha is
            # emitted light, so nothing drawn is no light: the bloom source is read bilinear, and a cleared alpha
            # of 1 would blend into the neighbouring drawn pixels as emission (the composite writes opaque alpha).
            gl.glClearColor(0.0, 0.0, 0.0, 0.0 if self._overlay is not None or bloom else 1.0)
            gl.glClearDepth(1.0)
            gl.glDepthMask(gl.GL_TRUE)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        finally:
            gl.glClearColor(*clear)
        if self._names["velocity"] or self._names["emission"]:
            # The second attachment is written only inside velocity_writes() / emission_writes().
            gl.glColorMaski(1, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)
        if self._names["shafts"]:
            gl.glColorMaski(2, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE, gl.GL_FALSE)   # only in shaft_writes()
        vx, vy, vw, vh = frame.viewport
        gl.glViewport(vx - x, vy - y, vw, vh)

    def end(self, frame: SceneFrame, resources, bloom: float = 0.0, staged: bool | None = None) -> None:
        staged = bloom > 0.0 if staged is None else staged
        # Only a turned Visualizer scene pays for its output frame; transitions and unturned scenes read one attribute.
        rotation = getattr(frame, "scene_output_rotation", 0)
        # The scene (and so the shaft source) was drawn in the oriented frame; the light's item point is in that
        # frame's coordinates, so the shafts pass reads it, while the composites place the result in the output frame.
        scene_frame = frame
        if rotation:
            frame = scene_output_frame(frame)
        x, y, width, height = self._rect
        allocated_width, allocated_height = self._key[0], self._key[1]
        multisampled = self._samples > 1
        motion = bool(self._names["velocity"])
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        if motion:
            gl.glColorMaski(1, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        scene, glow = self._names["colour"], 0
        if (staged and not self._names["emission"]) or motion:
            velocity = self._names["velocity"]
            if multisampled:
                scene, velocity = self._resolve(frame, resources)
            if motion:
                scene = self._motion.apply(scene, velocity, (allocated_width, allocated_height), resources,
                                           frame.quad_vao)
            if staged:
                glow = self._bloom.apply(scene, (allocated_width, allocated_height), resources, frame.quad_vao)
        light, self._shaft_light = self._shaft_light, None
        emitting = self._overlay is not None and bool(self._names["emission"]) and staged
        if emitting or (self._overlay is not None and light is not None):
            try:
                # The post passes overwrite their targets: no caller blending (handed back below).
                gl.glDisable(gl.GL_BLEND)
                if emitting:
                    emitted = self._resolve_emission(frame, resources) if multisampled else self._names["emission"]
                    glow = self._bloom.apply(emitted, (allocated_width, allocated_height), resources, frame.quad_vao)
                shafts = self._apply_shafts(scene_frame, resources, light) if light is not None else 0
                self._restore_inherited(frame)
                self._composite_overlay_bloom(frame, resources, glow or shafts, bloom if emitting else 0.0,
                                              shafts, light)
            finally:
                self._restore_inherited_blend()
            return
        self._restore_inherited(frame)
        if self._overlay is not None:
            key = "scene_overlay_samples" if multisampled else "scene_overlay"
            source = _COMPOSITE_OVERLAY_SAMPLES_FRAGMENT if multisampled else _COMPOSITE_OVERLAY_FRAGMENT
            if rotation:
                key, source = key + "_oriented", _ORIENTED_COMPOSITES[source]
            program = resources.program(key, SCENE_COMPOSITE_VERTEX, source)
            gl.glUseProgram(program)
            values = {"uOpacity": self._overlay, "uSamples": self._samples if multisampled else 0}
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_2D, scene)
        elif scene == self._names["colour"] and multisampled:
            key, source = "scene_composite_samples", _COMPOSITE_SAMPLES_FRAGMENT
            if rotation:
                key, source = key + "_oriented", _ORIENTED_COMPOSITES[source]
            program = resources.program(key, SCENE_COMPOSITE_VERTEX, source)
            gl.glUseProgram(program)
            values = {"uSamples": self._samples}
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, scene)
        else:
            key, source = "scene_composite", _COMPOSITE_FRAGMENT
            if rotation:
                key, source = key + "_oriented", _ORIENTED_COMPOSITES[source]
            program = resources.program(key, SCENE_COMPOSITE_VERTEX, source)
            gl.glUseProgram(program)
            values = {"uBloomScale": (1.0 / allocated_width, 1.0 / allocated_height),
                      "uBloomStrength": float(bloom) if glow else 0.0}
            gl.glActiveTexture(gl.GL_TEXTURE1)
            gl.glBindTexture(gl.GL_TEXTURE_2D, glow or scene)
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, scene)
        with self._blocks.bound(_composite_block(frame, self._rect, values)):
            gl.glBindVertexArray(frame.quad_vao)
            gl.glDrawArrays(gl.GL_TRIANGLE_STRIP, 0, 4)
        if scene == self._names["colour"] and multisampled:
            gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, 0)
        self._overlay = None

    def _resolve(self, frame: SceneFrame, resources) -> tuple[int, int]:
        """Average the samples of the whole allocation into plain textures (for the post effects).

        Returns the resolved colour and motion (0 without motion blur).
        """
        width, height = self._key[0], self._key[1]
        motion = bool(self._names["velocity"])
        if not self._names["resolve_texture"]:
            self._allocate_resolve()
        key = "scene_resolve_motion" if motion else "scene_resolve"
        program = resources.program(key, FULLSCREEN_VERTEX_SOURCE,
                                    _RESOLVE_MOTION_FRAGMENT if motion else _RESOLVE_FRAGMENT)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self._names["resolve_fbo"])
        gl.glViewport(0, 0, width, height)
        gl.glUseProgram(program)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, self._names["colour"])
        if motion:
            gl.glActiveTexture(gl.GL_TEXTURE1)
            gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, self._names["velocity"])
        with self._blocks.bound(SCENE_RESOLVE_BLOCK.pack({"uSamples": self._samples, "uHasDepth": 0})):
            gl.glBindVertexArray(frame.quad_vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        if motion:
            gl.glActiveTexture(gl.GL_TEXTURE0)
        return self._names["resolve_texture"], self._names["resolve_velocity"]

    def _apply_shafts(self, frame: SceneFrame, resources, light: ShaftLight) -> int:
        """Rays from the shaft source toward ``light`` (its item point mapped to the allocation's uv)."""
        x, y = self._rect[0], self._rect[1]
        allocated_width, allocated_height = self._key[0], self._key[1]
        m = frame.matrix_values
        ix, iy = light.item_point
        clip = [m[row] * ix + m[4 + row] * iy + m[12 + row] for row in range(4)]
        w = clip[3] if clip[3] else 1.0
        vx, vy, vw, vh = frame.viewport
        px = vx - x + (clip[0] / w + 1.0) * 0.5 * vw
        py = vy - y + (clip[1] / w + 1.0) * 0.5 * vh
        return self._shafts.apply(self._names["shafts"], self._samples, (allocated_width, allocated_height),
                                  (px / allocated_width, py / allocated_height), light.reach, resources,
                                  frame.quad_vao)

    def _composite_overlay_bloom(self, frame: SceneFrame, resources, glow: int, bloom: float, shafts: int = 0,
                                 light: ShaftLight | None = None) -> None:
        """The overlay with its glow (and any light shafts) added, premultiplied, under a blend set and
        restored here."""
        multisampled = self._samples > 1
        if shafts:
            key = "scene_overlay_shafts_samples" if multisampled else "scene_overlay_shafts"
            source = _COMPOSITE_OVERLAY_SHAFTS_SAMPLES_FRAGMENT if multisampled else _COMPOSITE_OVERLAY_SHAFTS_FRAGMENT
        else:
            key = "scene_overlay_bloom_samples" if multisampled else "scene_overlay_bloom"
            source = _COMPOSITE_OVERLAY_BLOOM_SAMPLES_FRAGMENT if multisampled else _COMPOSITE_OVERLAY_BLOOM_FRAGMENT
        # An HDR target keeps its own program instance (its warm-up key); its block carries the exposure, every other
        # target's carries 0 (as drawn).
        if self._exposure > 0.0:
            key += "_hdr"
        rotation = getattr(frame, "scene_output_rotation", 0)
        if rotation:
            key, source = key + "_oriented", _ORIENTED_COMPOSITES[source]
        program = resources.program(key, SCENE_COMPOSITE_VERTEX, source)
        gl.glUseProgram(program)
        values = {"uOpacity": self._overlay, "uBloomScale": (1.0 / self._key[0], 1.0 / self._key[1]),
                  "uBloomStrength": float(bloom), "uHdrExposure": self._exposure if self._exposure > 0.0 else 0.0,
                  "uSamples": self._samples if multisampled else 0}
        prior_unit2 = None
        if shafts:
            gl.glActiveTexture(gl.GL_TEXTURE2)
            prior_unit2 = gl_query.get_int(gl.GL_TEXTURE_BINDING_2D)
            gl.glBindTexture(gl.GL_TEXTURE_2D, shafts)
            values["uShaftColour"] = light.colour
        gl.glActiveTexture(gl.GL_TEXTURE1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, glow)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE if multisampled else gl.GL_TEXTURE_2D, self._names["colour"])
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendEquation(gl.GL_FUNC_ADD)
        gl.glBlendFuncSeparate(gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA, gl.GL_ONE, gl.GL_ONE_MINUS_SRC_ALPHA)
        try:
            with self._blocks.bound(_composite_block(frame, self._rect, values)):
                gl.glBindVertexArray(frame.quad_vao)
                gl.glDrawArrays(gl.GL_TRIANGLE_STRIP, 0, 4)
        finally:
            if multisampled:
                gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, 0)
            if prior_unit2 is not None:
                gl.glActiveTexture(gl.GL_TEXTURE2)
                gl.glBindTexture(gl.GL_TEXTURE_2D, prior_unit2)
                gl.glActiveTexture(gl.GL_TEXTURE0)
        self._overlay = None

    def _restore_inherited_blend(self) -> None:
        blend, self._inherited_blend = self._inherited_blend, None
        if blend is None:
            return
        enabled, source_rgb, destination_rgb, source_alpha, destination_alpha, equation_rgb, equation_alpha = blend
        gl.glBlendFuncSeparate(source_rgb, destination_rgb, source_alpha, destination_alpha)
        gl.glBlendEquationSeparate(equation_rgb, equation_alpha)
        (gl.glEnable if enabled else gl.glDisable)(gl.GL_BLEND)

    def _resolve_emission(self, frame: SceneFrame, resources) -> int:
        """Average the emission's samples over the whole allocation into a plain texture."""
        width, height = self._key[0], self._key[1]
        if not self._names["emission_resolve"]:
            self._allocate_emission_resolve()
        program = resources.program("scene_resolve", FULLSCREEN_VERTEX_SOURCE, _RESOLVE_FRAGMENT)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self._names["emission_resolve_fbo"])
        gl.glViewport(0, 0, width, height)
        gl.glUseProgram(program)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D_MULTISAMPLE, self._names["emission"])
        with self._blocks.bound(SCENE_RESOLVE_BLOCK.pack({"uSamples": self._samples, "uHasDepth": 0})):
            gl.glBindVertexArray(frame.quad_vao)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, 3)
        return self._names["emission_resolve"]

    def _allocate_emission_resolve(self) -> None:
        width, height = self._key[0], self._key[1]
        self._allocate_plain_texture("emission_resolve", width, height, gl.GL_RGBA16F)
        self._names["emission_resolve_fbo"] = _new_framebuffer(f"{self.label} emission resolve")
        gl.glNamedFramebufferTexture(self._names["emission_resolve_fbo"], gl.GL_COLOR_ATTACHMENT0,
                                     self._names["emission_resolve"], 0)
        if (gl.glCheckNamedFramebufferStatus(self._names["emission_resolve_fbo"], gl.GL_FRAMEBUFFER)
                != gl.GL_FRAMEBUFFER_COMPLETE):
            raise RuntimeError(f"{self.label} emission resolve incomplete at {width}x{height}")

    def _allocate_resolve(self) -> None:
        """The resolved copies the post effects read (colour, and motion with motion blur)."""
        width, height = self._key[0], self._key[1]
        motion = bool(self._names["velocity"])
        self._allocate_plain_texture("resolve_texture", width, height, gl.GL_RGBA16F if self._key[8] else gl.GL_RGBA8)
        self._names["resolve_fbo"] = _new_framebuffer(f"{self.label} scene resolve")
        gl.glNamedFramebufferTexture(self._names["resolve_fbo"], gl.GL_COLOR_ATTACHMENT0,
                                     self._names["resolve_texture"], 0)
        if motion:
            # .xy of an RGBA16F (N1.7: QRhi has no RG16F; every reader takes .xy).
            self._allocate_plain_texture("resolve_velocity", width, height, gl.GL_RGBA16F)
            gl.glNamedFramebufferTexture(self._names["resolve_fbo"], gl.GL_COLOR_ATTACHMENT1,
                                         self._names["resolve_velocity"], 0)
            gl.glNamedFramebufferDrawBuffers(self._names["resolve_fbo"], 2,
                                              [gl.GL_COLOR_ATTACHMENT0, gl.GL_COLOR_ATTACHMENT1])
        if (gl.glCheckNamedFramebufferStatus(self._names["resolve_fbo"], gl.GL_FRAMEBUFFER)
                != gl.GL_FRAMEBUFFER_COMPLETE):
            raise RuntimeError(f"{self.label} scene resolve incomplete at {width}x{height}")

    def _restore_inherited(self, frame: SceneFrame) -> None:
        if self._names["velocity"] or self._names["emission"]:
            gl.glColorMaski(1, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)   # GL's default
        if self._names["shafts"]:
            gl.glColorMaski(2, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE, gl.GL_TRUE)
        gl.glBindFramebuffer(gl.GL_DRAW_FRAMEBUFFER, self._inherited[0])
        gl.glBindFramebuffer(gl.GL_READ_FRAMEBUFFER, self._inherited[1])
        gl.glViewport(*(getattr(frame, "scene_output_viewport", None) or frame.viewport))
        if self._scissor:
            gl.glEnable(gl.GL_SCISSOR_TEST)
        else:
            gl.glDisable(gl.GL_SCISSOR_TEST)

    def _allocate_plain_texture(self, key: str, width: int, height: int, internal: int) -> None:
        """Register a plain attachment before configuring immutable storage for cleanup retry."""
        texture = _new_texture(gl.GL_TEXTURE_2D, f"{self.label} scene target")
        self._names[key] = texture
        # The bloom chain's 13-tap filter reads these with texture(): bilinear taps, and an edge that clamps so
        # light never wraps in from the opposite side. Every other plain texture is fetched by texel.
        bloom_read = key in _BLOOM_SOURCE_KEYS
        for parameter in (gl.GL_TEXTURE_MIN_FILTER, gl.GL_TEXTURE_MAG_FILTER):
            gl.glTextureParameteri(texture, parameter, gl.GL_LINEAR if bloom_read else gl.GL_NEAREST)
        if bloom_read:
            for wrap in (gl.GL_TEXTURE_WRAP_S, gl.GL_TEXTURE_WRAP_T):
                gl.glTextureParameteri(texture, wrap, gl.GL_CLAMP_TO_EDGE)
        gl.glTextureStorage2D(texture, 1, internal, width, height)

    def _allocate_attachment(self, key: str, samples: int, width: int, height: int, internal: int) -> None:
        """Register a scene attachment before its immutable storage can fail."""
        if samples > 1:
            texture = _new_texture(gl.GL_TEXTURE_2D_MULTISAMPLE, f"{self.label} scene target")
            self._names[key] = texture
            gl.glTextureStorage2DMultisample(texture, samples, internal, width, height, True)
            return
        self._allocate_plain_texture(key, width, height, internal)

    def _allocate(self, width: int, height: int, requested: int, motion_blur: bool = False,
                  emission: bool = False, shafts: bool = False, depth_texture: bool = False,
                  oit: bool = False, hdr: bool = False) -> None:
        samples = min(requested, gl_query.get_int(gl.GL_MAX_SAMPLES),
                      gl_query.get_int(gl.GL_MAX_COLOR_TEXTURE_SAMPLES))
        self._names["fbo"] = _new_framebuffer(f"{self.label} scene target")
        self._allocate_attachment("colour", samples, width, height, gl.GL_RGBA16F if hdr else gl.GL_RGBA8)
        if motion_blur:
            # RG16F stays (N1.7): widened to RGBA16F this multisampled attachment costs +127.5 MiB per 3840x2160
            # display at 4x and +255 MiB at 8x, so the native core takes it through D5.3's formats service.
            self._allocate_attachment("velocity", samples, width, height, gl.GL_RG16F)
        if emission:
            self._allocate_attachment("emission", samples, width, height, gl.GL_RGBA16F)
        if shafts:
            self._allocate_attachment("shafts", samples, width, height, gl.GL_R16F)
        if depth_texture:
            self._allocate_attachment("depth_texture", samples, width, height, gl.GL_DEPTH_COMPONENT32F)
        else:
            name = (ctypes.c_uint * 1)()
            gl.glCreateRenderbuffers(1, name)
            self._names["depth"] = int(name[0])
            if not self._names["depth"]:
                raise RuntimeError(f"{self.label} scene depth allocation failed")
            gl.glNamedRenderbufferStorageMultisample(self._names["depth"], samples if samples > 1 else 0,
                                                      gl.GL_DEPTH_COMPONENT24, width, height)
        gl.glNamedFramebufferTexture(self._names["fbo"], gl.GL_COLOR_ATTACHMENT0, self._names["colour"], 0)
        second = self._names["velocity"] or self._names["emission"]
        if second:
            gl.glNamedFramebufferTexture(self._names["fbo"], gl.GL_COLOR_ATTACHMENT1, second, 0)
        if self._names["shafts"]:
            gl.glNamedFramebufferTexture(self._names["fbo"], gl.GL_COLOR_ATTACHMENT2, self._names["shafts"], 0)
            gl.glNamedFramebufferDrawBuffers(self._names["fbo"], 3, [gl.GL_COLOR_ATTACHMENT0,
                                              gl.GL_COLOR_ATTACHMENT1 if second else gl.GL_NONE,
                                              gl.GL_COLOR_ATTACHMENT2])
        elif second:
            gl.glNamedFramebufferDrawBuffers(self._names["fbo"], 2,
                                              [gl.GL_COLOR_ATTACHMENT0, gl.GL_COLOR_ATTACHMENT1])
        if depth_texture:
            gl.glNamedFramebufferTexture(self._names["fbo"], gl.GL_DEPTH_ATTACHMENT, self._names["depth_texture"], 0)
        else:
            gl.glNamedFramebufferRenderbuffer(self._names["fbo"], gl.GL_DEPTH_ATTACHMENT,
                                               gl.GL_RENDERBUFFER, self._names["depth"])
        if (gl.glCheckNamedFramebufferStatus(self._names["fbo"], gl.GL_FRAMEBUFFER)
                != gl.GL_FRAMEBUFFER_COMPLETE):
            raise RuntimeError(f"{self.label} scene target incomplete at {width}x{height}x{samples}")
        if oit:
            self._allocate_attachment("oit_accum", samples, width, height, gl.GL_RGBA16F)
            self._allocate_attachment("oit_reveal", samples, width, height, gl.GL_R16F)
            self._names["oit_fbo"] = _new_framebuffer(f"{self.label} transparency")
            fbo = self._names["oit_fbo"]
            gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT0, self._names["oit_accum"], 0)
            gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT1, self._names["oit_reveal"], 0)
            buffers = [gl.GL_COLOR_ATTACHMENT0, gl.GL_COLOR_ATTACHMENT1]
            if self._names["emission"]:
                gl.glNamedFramebufferTexture(fbo, gl.GL_COLOR_ATTACHMENT2, self._names["emission"], 0)
                buffers.append(gl.GL_COLOR_ATTACHMENT2)
            gl.glNamedFramebufferDrawBuffers(fbo, len(buffers), buffers)
            if depth_texture:
                gl.glNamedFramebufferTexture(fbo, gl.GL_DEPTH_ATTACHMENT, self._names["depth_texture"], 0)
            else:
                gl.glNamedFramebufferRenderbuffer(fbo, gl.GL_DEPTH_ATTACHMENT, gl.GL_RENDERBUFFER, self._names["depth"])
            if gl.glCheckNamedFramebufferStatus(fbo, gl.GL_FRAMEBUFFER) != gl.GL_FRAMEBUFFER_COMPLETE:
                raise RuntimeError(f"{self.label} transparency incomplete at {width}x{height}x{samples}")
        self._key = (width, height, requested, bool(motion_blur), bool(emission), bool(shafts), bool(depth_texture),
                     bool(oit), bool(hdr))
        self._samples = max(1, samples)

    def release(self) -> None:
        errors: list[str] = []
        for chain in (self._bloom, self._motion, self._shafts, self._blocks):
            try:
                chain.release()
            except Exception as exc:
                errors.append(str(exc))
        for key, delete in (
            ("fbo", lambda name: gl.glDeleteFramebuffers(1, [name])),
            ("resolve_fbo", lambda name: gl.glDeleteFramebuffers(1, [name])),
            ("colour", lambda name: gl.glDeleteTextures([name])),
            ("velocity", lambda name: gl.glDeleteTextures([name])),
            ("depth", lambda name: gl.glDeleteRenderbuffers(1, [name])),
            ("resolve_texture", lambda name: gl.glDeleteTextures([name])),
            ("resolve_velocity", lambda name: gl.glDeleteTextures([name])),
            ("emission", lambda name: gl.glDeleteTextures([name])),
            ("emission_resolve_fbo", lambda name: gl.glDeleteFramebuffers(1, [name])),
            ("emission_resolve", lambda name: gl.glDeleteTextures([name])),
            ("shafts", lambda name: gl.glDeleteTextures([name])),
            ("depth_texture", lambda name: gl.glDeleteTextures([name])),
            ("background_fbo", lambda name: gl.glDeleteFramebuffers(1, [name])),
            ("background_colour", lambda name: gl.glDeleteTextures([name])),
            ("background_depth", lambda name: gl.glDeleteTextures([name])),
            ("oit_fbo", lambda name: gl.glDeleteFramebuffers(1, [name])),
            ("oit_accum", lambda name: gl.glDeleteTextures([name])),
            ("oit_reveal", lambda name: gl.glDeleteTextures([name])),
        ):
            name = self._names[key]
            if not name:
                continue
            try:
                delete(name)
            except Exception as exc:
                errors.append(f"{key}: {exc}")
            else:
                self._names[key] = 0
        self._key = None
        self._samples = 0
        if errors:
            raise RuntimeError(f"{self.label} scene target cleanup incomplete: {' | '.join(errors)}")
