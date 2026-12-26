"""What an upscaler is told of what moves by itself: how far each stalk and leaf of the kelp, and each drifting lump of ice,
has moved since the last frame.

``extruded_bubble_upscale``'s motion pass knows the camera alone, so to DLSS and FSR a swaying leaf stood still: what they
kept of the frames before lay where the leaf no longer was, and FSR drew its margin as teeth (22 Dec). Each text here is
the scene's own vertex text run twice, with this frame's current and with the last one's, so nothing can bend one way in
the picture and another in its motion. The valley's kelp and the sunlit shelf's both have it. Vulkan only.

A lump is a stiff body, so its text gives only where it stands and how it is turned, now and then, and one small square over
each finds its pixels by the scene's depth: no second drawing of its mesh (``lump_texts``). Told the camera's motion alone, a
lump came out soft under DLSS and FSR (26 Dec).
"""
from __future__ import annotations

import re

from rendering.gl_programs import extruded_bubble_habitat as kelp
from rendering.gl_programs.extruded_bubble_program import EB_SAMPLERS
from rendering.gl_programs.extruded_bubble_shelf import shelf_vertices
from rendering.gl_programs.portable import portable_family

MOTION_SAMPLERS = {**EB_SAMPLERS, "uSceneDepth": 4}
#: The two grounds' kelp, by their packs' names.
GROUNDS = ("kelp", "shelf")

_CURRENT = ("uniform vec2 uKelpSway;", "uniform vec3 uKelpCurrent;")
_LAST = """
uniform vec2 prev_habitat_u_kelp_sway;
uniform vec3 prev_habitat_u_kelp_current;
uniform mat4 prev_habitat_u_projection;
uniform mat3 prev_habitat_u_world_to_view;
uniform vec3 prev_habitat_u_eye;
out vec3 vClip;      // where it is drawn, and where it was (clip x, y, w)
out vec3 vWas;
void main() {
    swayNow = prev_habitat_u_kelp_sway;
    kelpNow = prev_habitat_u_kelp_current;
    kelpMain();
    vWas = (prev_habitat_u_projection * vec4(prev_habitat_u_world_to_view * (vWorld - prev_habitat_u_eye), 1.0)).xyw;
    swayNow = uKelpSway;
    kelpNow = uKelpCurrent;
    kelpMain();
    vClip = gl_Position.xyw;
}
"""


def moving(text: str) -> str:
    """A stalk's or leaf's vertex text that says where its point is and where it was. ``prev_`` members are the core's:
    last frame's values, never jittered."""
    text = re.sub(r"^out (?=\w+ v[A-Z])", "", text, flags=re.M)
    if any(text.count(one) != 1 for one in _CURRENT) or text.count("void main() {") != 1:
        raise ValueError("a kelp vertex text declares the current and its main once")
    for one in _CURRENT:
        text = text.replace(one, "")
    text = text.replace("uKelpCurrent.", "kelpNow.").replace("(uKelpSway,", "(swayNow,")
    if "uKelpCurrent" in text or "uKelpSway" in text:
        raise ValueError("the kelp's bend reads the current by its parts")
    head = "#version 460 core\n"
    return text.replace(head, f"{head}vec2 swayNow;\nvec3 kelpNow;\n" + "\n".join(_CURRENT) + "\n", 1).replace("void main() {", "void kelpMain() {") + _LAST


_MOVE_FRAGMENT = """#version 460 core
uniform sampler2D uSceneDepth;
uniform vec2 uFrameSize;
uniform vec2 u_upscale_jitter;
in vec3 vClip;
in vec3 vWas;
out vec4 FragColor;
void main() {
    // Only where it is what the scene shows. In render pixels, x right and y down, as the camera's motion beside it.
    if (gl_FragCoord.z > texelFetch(uSceneDepth, ivec2(gl_FragCoord.xy), 0).r + 2.0 * fwidth(gl_FragCoord.z) + 1e-6) discard;
    vec2 moved = (vWas.xy / vWas.z - vClip.xy / vClip.z + u_upscale_jitter) * 0.5 * uFrameSize;
    FragColor = vec4(moved.x, -moved.y, 0.0, 0.0);
}
"""


def move_family(ground: str):
    """One ground's stalks and leaves with their own motion, converted: ({key: text}, their one block)."""
    drawn = kelp.HABITAT_SOURCES if ground == "kelp" else shelf_vertices()
    texts = {f"{name}_vertex": moving(drawn[f"{name}_vertex"]) for name in ("stem", "leaf")}
    return portable_family({**texts, "move": _MOVE_FRAGMENT}, (("stem_vertex", ("move",)), ("leaf_vertex", ("move",))),
                           block="EbKelpMove", samplers=MOTION_SAMPLERS)


#: A lump's own members of the last frame, and the step's.
_LUMP_MEMBERS = """    vec4 prev_ice_now;
    vec4 prev_ice_drift;
    mat4 prev_specks_u_projection;
    mat3 prev_specks_u_world_to_view;
    vec3 prev_specks_u_eye;
    vec2 u_upscale_jitter;
    vec4 u_scene_item;
"""
#: What of the block its place and turn are worked out from: read as globals, set to one frame's values and then the other's.
_LUMP_READS = {"ice_now": "vec4", "ice_drift": "vec4", "specks_u_world_to_view": "mat3", "specks_u_eye": "vec3"}
#: How far a lump reaches at most, in its half widths (``lumpReach`` holds its planes at 1.16 and its skin adds a little).
LUMP_REACH = 1.40

_LUMP_MOVES = """
layout(location = 0) flat out vec4 vTurned;          // how it is turned, how wide, where its middle is: now, and before
layout(location = 1) flat out vec4 vWide;
layout(location = 2) flat out vec4 vAt;
layout(location = 3) flat out vec4 vTurnedWas;
layout(location = 4) flat out vec4 vWideWas;
layout(location = 5) flat out vec4 vAtWas;
void main() {
    SET_BEFORE
    lumpMain();
    vTurnedWas = vTurn; vWideWas = vLump; vAtWas = vKind;
    SET_NOW
    lumpMain();
    vTurned = vTurn; vWide = vLump; vAt = vKind;
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (vAt.w < 0.5 || vAtWas.w < 0.5) return;       // no such lump, or it has only just set out
    vec3 middle = specks_u_world_to_view * (vAt.xyz - specks_u_eye);
    float reach = REACH * max(vWide.x, max(vWide.y, vWide.z));
    vec2 low = vec2(2.0), high = vec2(-2.0);
    for (int k = 0; k < 8; ++k) {
        vec4 clip = specks_u_projection * vec4(middle + reach * (vec3(k & 1, (k >> 1) & 1, k >> 2) * 2.0 - 1.0), 1.0);
        low = min(low, clip.xy / max(clip.w, 1e-3)); high = max(high, clip.xy / max(clip.w, 1e-3));
    }
    gl_Position = vec4(mix(max(low, vec2(-1.0)), min(high, vec2(1.0)), vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1)), 0.0, 1.0);
}
"""
_LUMP_MOVE_FRAGMENT = """
layout(binding = 4) uniform sampler2D uSceneDepth;
layout(location = 0) flat in vec4 vTurned;
layout(location = 1) flat in vec4 vWide;
layout(location = 2) flat in vec4 vAt;
layout(location = 3) flat in vec4 vTurnedWas;
layout(location = 4) flat in vec4 vWideWas;
layout(location = 5) flat in vec4 vAtWas;
layout(location = 0) out vec4 FragColor;
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
    float d = texelFetch(uSceneDepth, ivec2(gl_FragCoord.xy), 0).r;
    if (d >= 1.0) discard;
    vec2 frame = floor(u_scene_item.zw), p = srpssGlFragPixel(u_target_px);
    vec3 world = specks_u_eye + transpose(specks_u_world_to_view) * (rayOf(specks_u_projection, p / frame * 2.0 - 1.0) * awayOf(specks_u_projection, d));
    // The place in the lump that the scene shows here; what lies outside it is something else.
    vec3 within = turned(vec4(-vTurned.xyz, vTurned.w), world - vAt.xyz) / vWide.xyz;
    if (dot(within, within) > REACH * REACH) discard;
    vec3 was = vAtWas.xyz + turned(vTurnedWas, within * vWideWas.xyz);
    FragColor = movedFrom(prev_specks_u_projection, prev_specks_u_world_to_view * (was - prev_specks_u_eye), p, frame, u_upscale_jitter);
}
"""


def lump_texts() -> tuple[str, str]:
    """The square over each lump, and its motion there: the scene's own vertex text (``LUMP_VERTEX``) says where it stands and
    how it is turned, run with the last frame's values and with this one's. Its block is the lumps' with those members more."""
    from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_FRAGMENT_GLSL
    from rendering.gl_programs.extruded_bubble_ice_lumps import LUMP_VERTEX
    from rendering.native.extruded_bubble_upscale import MOVED_GLSL

    end = "    vec2 u_target_px;\n};\n"
    if LUMP_VERTEX.count(end) != 1 or LUMP_VERTEX.count("void main() {") != 1:
        raise ValueError("a lump's vertex text has one block and one main")
    head, body = LUMP_VERTEX.split(end)
    head += _LUMP_MEMBERS + end
    held = {name: f"held_{name}" for name in _LUMP_READS}
    for name, own in held.items():
        body, found = re.subn(rf"\b{name}\b", own, body)
        if not found:
            raise ValueError(f"a lump's place no longer reads {name}")
    body = re.sub(r"^layout\(location = \d+\) (?:flat )?out ", "", body, flags=re.M).replace("void main() {", "void lumpMain() {")

    def values(before: str) -> str:
        return " ".join(f"{own} = {before}{name};" for name, own in held.items())

    globals_ = "".join(f"{kind} {held[name]};\n" for name, kind in _LUMP_READS.items())
    reach = f"{LUMP_REACH:.2f}"
    vertex = head + globals_ + body + _LUMP_MOVES.replace("SET_BEFORE", values("prev_")).replace("SET_NOW", values("")).replace("REACH", reach)
    return vertex, head + SRPSS_TARGET_CLIP_FRAGMENT_GLSL + MOVED_GLSL + _LUMP_MOVE_FRAGMENT.replace("REACH", reach)


__all__ = ["GROUNDS", "LUMP_REACH", "lump_texts", "move_family", "moving"]
