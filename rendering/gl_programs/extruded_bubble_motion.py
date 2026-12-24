"""What an upscaler is told of the Kelp Habitat's own motion: how far each stalk and leaf has moved since the last frame.

``extruded_bubble_upscale``'s motion pass knows the camera alone, so to DLSS and FSR a swaying leaf stood still: what they
kept of the frames before lay where the leaf no longer was, and FSR drew its margin as teeth (22 Dec). Each text here is
the scene's own vertex text run twice, with this frame's current and with the last one's, so nothing can bend one way in
the picture and another in its motion. The valley's kelp and the sunlit shelf's both have it. Vulkan only.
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


__all__ = ["GROUNDS", "move_family", "moving"]
