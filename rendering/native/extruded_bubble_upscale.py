"""Extruded Bubble's whole-scene upscale (Docs/Guides/Upscalers_DLSS_FSR.md, Steps 3, the build plan).

The opaque scene (the kelp, the backdrop, the terrain) is drawn at a render scale of the card (``SCALE``) under the
core's scaled card (ABI 69: a surface-sized target's ``"scale"``, ``mode_program.cpp`` ``scaledSceneCard``), then
brought to the card's size in ``UPSCALED``; the specks, the glass and the near layer then draw on ``UPSCALED`` as they
draw on the scene without the upscale, and the bloom and the composite read it exactly as they read the scene. P2.3 (19
Dec): what moves on its own (the specks, the bubbles) lost its grain and ghosted through DLSS, and DLSS's current models
ignore the current-colour bias mask (the SDK guide 3.15; measured bit-identical), so it never goes through DLSS. Its switch is the
3D quality method ``render_method`` (``core.settings.scene3d_quality_features``: Native, DLSS or FSR), carried as
``scene3d_render_method`` only while not Native, so the program, settings and records without it are today's to the byte.
P4 (ABI 79): FSR is the same scaled program with FSR's step (``"fsr"`` after ``"upscale"`` in the variant). ABI 97: DLSS's
step names its model (``dlss_model``, Light by default).

P1 (19 Dec): the lift is bilinear (colour and emission), the path whose cost and placement are proven first; P2 hands
the colour to DLSS Quality's evaluate and keeps the lift for the emission (the glow is soft). Native only: the Python
renderer has no such variant.
"""
from __future__ import annotations

import functools
from typing import Any

#: DLSS Quality's render scale: two thirds of the card a side.
SCALE = (2, 3)
#: The card-sized target the bloom and the composite read: DLSS writes its colour, the lift its emission.
UPSCALED = "upscaled"
#: The scaled motion target DLSS reads (RGBA16F, its .rg in render pixels; P2.1 writes zero, P2.2 the real motion).
MOTION = "motion"
#: The presentation value of the feature (``resolved_quality_features``' ``scene3d_<feature>``).
FEATURE_KEY = "scene3d_render_method"
MODEL_KEY = "scene3d_dlss_model"


#: FSR's camera: the motion pass's projection (this frame's, jittered only in its column 2's x and y).
CAMERA = "scene_motion.shells_u_projection"


def upscale_method(parameters: Any) -> str | None:
    """The step's method the drawn snapshot's Render Method draws with ("dlss", "fsr"), or None for Native (absent:
    Native, today's program)."""
    from core.settings.scene3d_quality_features import RENDER_METHOD_UPSCALERS

    getter = getattr(parameters, "get", None)
    return RENDER_METHOD_UPSCALERS.get(getter(FEATURE_KEY, "Native")) if callable(getter) else None


def upscale_model(parameters: Any) -> str:
    """The letter of the DLSS model the drawn snapshot's step names ("": the library's own choice, or no DLSS)."""
    from core.settings.scene3d_quality_features import DLSS_MODEL, DLSS_MODEL_LETTERS

    return DLSS_MODEL_LETTERS[parameters.get(MODEL_KEY, DLSS_MODEL.off)] if upscale_method(parameters) == "dlss" else ""


def upscale_on(parameters: Any) -> bool:
    """Whether the drawn snapshot's parameters carry an upscaling Render Method (the scaled program, either method)."""
    return upscale_method(parameters) is not None


def scaled_size(width: int, height: int) -> tuple[int, int]:
    """The scaled scene's pixels for a card of ``width`` x ``height`` (the core's ``scaledSceneCard``, one rule)."""
    from rendering.native.scene_targets import scaled_scene_pixels

    return scaled_scene_pixels(width, height, SCALE)


_BLOCK = """layout(std140, binding = 0) uniform EbLift {
    vec4 u_scene_item;      // the core's: the card's scene in the target (its size, the frame the lift fills)
    vec2 u_target_px;       // the core's: the target's pixels
    vec2 u_upscale_jitter;  // the core's: the frame's NDC jitter (ABI 73: on every pass of an upscaled program)
} blk_EbLift;
"""


#: P2.2's motion block: the core's frame members, the shells' pose by its record names and its projection by its
#: setting's, each with its ``prev_`` copy (the previous accepted frame's, unjittered), and the frame's NDC jitter
#: (the core's ``u_upscale_jitter``, ABI 71). The shells' pose and lens are every scene
#: program's (one camera, ``parameter_camera``).
_MOTION_BLOCK = """layout(std140, binding = 0) uniform EbMotion {
    vec4 u_scene_item;
    vec2 u_target_px;
    mat4 shells_u_projection;
    mat4 prev_shells_u_projection;
    mat3 shells_u_world_to_view;
    mat3 prev_shells_u_world_to_view;
    vec3 shells_u_eye;
    vec3 prev_shells_u_eye;
    vec2 u_upscale_jitter;
} blk_EbMotion;
"""
#: Per render pixel p (rows up, its centre): the point the scene's depth puts on p's ray (jittered, as drawn), then
#: its pixel last frame (the previous pose and lens, unjittered) less its pixel now unjittered, in render pixels as
#: NGX and FFX read them (x right, y down). The kelp's own motion and the drifting lumps' are drawn over it
#: (``extruded_bubble_motion``).
#: Depth 1 is the water (the backdrop). Its waves and rays change shape where they are, which no motion says, and what an
#: upscaler kept of them lay as streaks in FSR's picture and a softer surface in DLSS's. Said to come from outside the frame,
#: each pixel of it is made from this frame alone, which soft water bears. The core hands neither upscaler a reactive mask,
#: whose work this is. Within three pixels of anything solid the water turns with the camera like the rest: an outline is
#: smoothed over frames from both its sides, and without the water's a thin stalk came out notched.
MOVED_GLSL = """
vec2 projected(mat4 P, vec3 v) {            // NDC of a view-space point or direction (ndc = P0 x / -z - P8)
    return vec2(P[0][0] * v.x, P[1][1] * v.y) / -v.z - vec2(P[2][0], P[2][1]);
}
vec3 rayOf(mat4 P, vec2 ndc) { return vec3((ndc.x + P[2][0]) / P[0][0], (ndc.y + P[2][1]) / P[1][1], -1.0); }
float awayOf(mat4 P, float d) { return P[3][2] / (2.0 * d - 1.0 + P[2][2]); }            // how far ahead of the eye a depth lies
// What ``p`` shows was at ``was`` for the last frame's eye: how far it has moved, in render pixels, y down.
vec4 movedFrom(mat4 before, vec3 was, vec2 p, vec2 frame, vec2 jitter) {
    vec2 then = (projected(before, was) * 0.5 + 0.5) * frame;
    vec2 now = p - jitter * 0.5 * frame;
    vec2 moved = then - now;
    return vec4(moved.x, -moved.y, 0.0, 0.0);
}
"""
_MOTION_BODY = MOVED_GLSL + """
layout(binding = 1) uniform sampler2D uDepth;
layout(location = 0) out vec4 FragColor;
bool openWater(vec2 at, vec2 held) {
    for (int i = 0; i < 9; ++i) {
        vec2 four = at + vec2(float(i % 3), float(i / 3)) * 2.0 - 2.0;
        if (any(lessThan(textureGather(uDepth, four / held, 0), vec4(1.0)))) return false;
    }
    return true;
}
void main() {
    vec2 frame = floor(blk_EbMotion.u_scene_item.zw);
    vec2 p = srpssGlFragPixel(blk_EbMotion.u_target_px);
    if (p.x >= frame.x || p.y >= frame.y) discard;
    vec2 held = vec2(textureSize(uDepth, 0));
    vec2 at = floor(srpssSceneUv(p / held) * held);
    float d = texelFetch(uDepth, ivec2(at), 0).r;
    mat4 P = blk_EbMotion.shells_u_projection;          // this frame's, jittered as the scene was drawn
    vec3 dir = rayOf(P, p / frame * 2.0 - 1.0);
    mat3 toView = blk_EbMotion.shells_u_world_to_view;
    mat3 before = blk_EbMotion.prev_shells_u_world_to_view;
    vec3 was;
    if (d >= 1.0) {
        if (openWater(at, held)) {
            FragColor = vec4(4.0 * frame, 0.0, 0.0);
            return;
        }
        was = before * (transpose(toView) * dir);
    } else {
        vec3 world = blk_EbMotion.shells_u_eye + transpose(toView) * (dir * awayOf(P, d));
        FLOES
        was = before * (world - blk_EbMotion.prev_shells_u_eye);
    }
    FragColor = movedFrom(blk_EbMotion.prev_shells_u_projection, was, p, frame, blk_EbMotion.u_upscale_jitter);
}
"""
#: Under a ceiling of ice (the packs ``eb_motion_floes``): the floes go with the stream and the camera's motion says nothing of
#: it, so their fine veins washed out and what lay under them stood in the picture for a while (26 Dec). What is solid that near
#: the surface is ice, or is drawn over this with a motion of its own.
_FLOES_MEMBERS = """    vec4 ice_drift;
    vec4 prev_ice_drift;
    vec4 ice_sheet_way;
    float backdrop_u_surface_y;
"""


def _floes_drift() -> str:
    """Where a point of the floes was: as far back along the stream as they have come since."""
    from rendering.gl_programs.extruded_bubble_ice_sheet import SHEET_DEEP

    return f"""if (world.y > blk_EbMotion.backdrop_u_surface_y - {SHEET_DEEP:.2f}) {{
            vec2 pace = blk_EbMotion.ice_sheet_way.xy, come = clockRuns(blk_EbMotion.ice_drift.xy, pace) - clockRuns(blk_EbMotion.prev_ice_drift.xy, pace);
            world.xz -= vec2(clockRound(come.x), clockRound(come.y));
        }}"""


def content_rule() -> str:
    """The scaled scene's pixels for the card's ``frame`` in GLSL: round(frame * n / d) half up, the core's
    ``scaledSceneCard`` rule (``scene_targets.scaled_scene_pixels``), in floats exact for every whole frame below 2**22
    (the quotient of two exact integers, correctly rounded, floored)."""
    n, d = SCALE
    return f"max(floor((frame * {2 * n}.0 + {d}.0) / {2 * d}.0), vec2(1.0))"


@functools.lru_cache(maxsize=1)
def jitter_members() -> tuple[tuple[str, int, int, int], ...]:
    """The upscale step's jitter entries: every scene program's own projection (floats 8 and 9, its column 2: ndc =
    P0 x / -z - P8, so minus the jitter) and lens shift (floats 0 and 1: a ray's ndc is the pixel's less it, so plus),
    named by the programs' own blocks (the probe's are not drawn into a scaled target). Raster and rays move together.
    Never read from ``shader_files``' texts: they take well over a second to make, which held the GUI thread at the mode's
    first picture (23 Dec); the test holds the two together.

    Never last frame's (``prev_``): the motion pass is drawn into a scaled target too, and with its previous projection
    jittered every motion vector carried this frame's jitter, so the upscaler read its history from a place that moved
    each frame and it never settled (22 Dec)."""
    from rendering.native.extruded_bubble_shaders import HABITAT, PROGRAMS, block_members, member_name

    names = {member_name(program, member) for program in (*PROGRAMS, HABITAT) for member in block_members(program)
             if member in ("uProjection", "uLensShift")}
    return tuple((name, 8, 9, -1) if name.endswith("_u_projection") else (name, 0, 1, 1)
                 for name in sorted(names) if not name.startswith(("probe_", "prev_")))


def shader_files() -> dict[str, str]:
    """The lift's packs: a placed triangle over the card's scene (``srpssTargetClip``, as every scene program) and a
    fragment reading the scaled scene at the same place, in the core's row order (``srpssSceneUv``). Its sizes are the
    core's (the card's ``u_scene_item``; the scaled scene's by the core's rule), never a setting: a setting computed for
    another card (a resized card before its next settings, a take redrawn larger) would lift the wrong rectangle."""
    from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL

    version = "#version 460 core\n"
    vertex = (version + SRPSS_TARGET_CLIP_VERTEX_GLSL + _BLOCK + """
void main() {
    vec2 p = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    gl_Position = srpssTargetClip(vec4(p * 2.0 - 1.0, 0.0, 1.0), blk_EbLift.u_scene_item.zw, blk_EbLift.u_target_px);
}
""")
    fragment = (version + SRPSS_TARGET_CLIP_FRAGMENT_GLSL + _BLOCK + """
layout(binding = 1) uniform sampler2D uScene;
layout(binding = 2) uniform sampler2D uEmission;
layout(binding = 3) uniform sampler2D uDepth;
layout(location = 0) out vec4 FragColor;
layout(location = 1) out vec4 Emission;
void main() {
    vec2 frame = floor(blk_EbLift.u_scene_item.zw);         // the card's scene pixels, as the core's scaled card reads them
    vec2 content = CONTENT_RULE;                            // the scaled scene's pixels: the core's rule
    vec2 p = srpssGlFragPixel(blk_EbLift.u_target_px);      // rows up from the scene's bottom, the pixel's centre
    if (p.x >= frame.x || p.y >= frame.y) discard;          // the bucket's slack
    vec2 held = vec2(textureSize(uScene, 0));
    // Never past the content's last texel centre: the bucket's slack beyond it is empty, and a bilinear tap across it
    // darkened the card's top row and right column (19 Dec, 3x sheet).
    vec2 at = srpssSceneUv(clamp(p / frame * content, vec2(0.5), content - 0.5) / held);
    FragColor = textureLod(uScene, at, 0.0);
    Emission = textureLod(uEmission, at, 0.0);
    // The card's depth (P2.3): the scene's nearest texel where this pixel's point was drawn, its unjittered place moved
    // by the frame's jitter (drawn = unjittered + jitter * content / 2, the motion pass's rule), so the occlusion edge
    // holds still under DLSS's stable colour.
    vec2 drawn = clamp(p / frame * content + blk_EbLift.u_upscale_jitter * 0.5 * content, vec2(0.5), content - 0.5);
    vec2 deep = vec2(textureSize(uDepth, 0));
    gl_FragDepth = texelFetch(uDepth, ivec2(srpssSceneUv(drawn / deep) * deep), 0).r;
}
""")
    fragment = fragment.replace("CONTENT_RULE", content_rule())
    from rendering.gl_programs.steady_clock import STEADY_CLOCK_GLSL

    # The motion pass's own vertex: the same placed triangle over its block (a pass has one block in both stages).
    motion_vertex = """
void main() {
    vec2 p = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    gl_Position = srpssTargetClip(vec4(p * 2.0 - 1.0, 0.0, 1.0), blk_EbMotion.u_scene_item.zw,
                                  blk_EbMotion.u_target_px);
}
"""
    files = {"eb_lift.vert": vertex, "eb_lift.frag": fragment}
    floes_block = _MOTION_BLOCK.replace("    vec2 u_upscale_jitter;\n", _FLOES_MEMBERS + "    vec2 u_upscale_jitter;\n")
    for name, block, drift in (("eb_motion", _MOTION_BLOCK, ""), ("eb_motion_floes", floes_block, _floes_drift())):
        files[f"{name}.vert"] = version + SRPSS_TARGET_CLIP_VERTEX_GLSL + block + motion_vertex
        files[f"{name}.frag"] = (version + SRPSS_TARGET_CLIP_FRAGMENT_GLSL + (STEADY_CLOCK_GLSL if drift else "") + block
                                 + _MOTION_BODY.replace("        FLOES\n", f"        {drift}\n" if drift else ""))
    return files


__all__ = ["CAMERA", "FEATURE_KEY", "MOTION", "MOVED_GLSL", "SCALE", "UPSCALED", "content_rule", "jitter_members", "scaled_size",
           "shader_files", "upscale_method", "upscale_on"]
