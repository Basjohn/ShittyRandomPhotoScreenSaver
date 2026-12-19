"""Extruded Bubble's whole-scene upscale (Docs/Guides/Upscalers_DLSS_FSR.md, Steps 3, the build plan).

The scene, its glass and its near layer are drawn at a render scale of the card (``SCALE``) under the core's scaled card
(ABI 69: a surface-sized target's ``"scale"``, ``mode_content.cpp`` ``scaledSceneCard``), then brought to the card's
size in ``UPSCALED``, which the bloom and the composite read exactly as they read the scene without it. Its switch is the
3D quality feature ``upscale`` (``core.settings.scene3d_quality_features``), carried as ``scene3d_upscale`` only while
on, so the program, settings and records without it are today's to the byte.

P1 (19 Dec): the lift is bilinear (colour and emission), the path whose cost and placement are proven first; P2 hands
the colour to DLSS Quality's evaluate and keeps the lift for the emission (the glow is soft). Native only: the Python
renderer has no such variant.
"""
from __future__ import annotations

from typing import Any

#: DLSS Quality's render scale: two thirds of the card a side.
SCALE = (2, 3)
#: The card-sized target the bloom and the composite read.
UPSCALED = "upscaled"
#: The presentation value of the feature (``resolved_quality_features``' ``scene3d_<feature>``).
FEATURE_KEY = "scene3d_upscale"


def upscale_on(parameters: Any) -> bool:
    """Whether the drawn snapshot's parameters carry the feature on (absent: off, today's program)."""
    getter = getattr(parameters, "get", None)
    return bool(getter(FEATURE_KEY, False)) if callable(getter) else False


def scaled_size(width: int, height: int) -> tuple[int, int]:
    """The scaled scene's pixels for a card of ``width`` x ``height`` (the core's ``scaledSceneCard``, one rule)."""
    from rendering.native.scene_targets import scaled_scene_pixels

    return scaled_scene_pixels(width, height, SCALE)


def settings_values(geometry: dict) -> dict[str, Any]:
    """The lift's settings: the card's scene pixels and the scaled scene's (a scaled geometry's ``card_size``)."""
    width, height = geometry["card_size"]
    sw, sh = geometry["size"]
    return {"u_lift_frame": (float(width), float(height)), "u_lift_content": (float(sw), float(sh))}


_BLOCK = """layout(std140, binding = 0) uniform EbLift {
    vec2 u_lift_frame;      // the card's scene pixels (the scene the composite reads)
    vec2 u_lift_content;    // the scaled scene's pixels (its content at its allocation's bottom left)
    vec4 u_scene_item;      // the core's: the scene's cover in the target
    vec2 u_target_px;       // the core's: the target's pixels
} blk_EbLift;
"""


def shader_files() -> dict[str, str]:
    """The lift's packs: a placed triangle over the card's scene (``srpssTargetClip``, as every scene program) and a
    fragment reading the scaled scene at the same place, in the core's row order (``srpssSceneUv``)."""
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
layout(location = 0) out vec4 FragColor;
layout(location = 1) out vec4 Emission;
void main() {
    vec2 frame = blk_EbLift.u_lift_frame;
    vec2 p = srpssGlFragPixel(blk_EbLift.u_target_px);      // rows up from the scene's bottom, the pixel's centre
    if (p.x >= frame.x || p.y >= frame.y) discard;          // the bucket's slack
    vec2 held = vec2(textureSize(uScene, 0));
    vec2 at = srpssSceneUv(p / frame * blk_EbLift.u_lift_content / held);
    FragColor = textureLod(uScene, at, 0.0);
    Emission = textureLod(uEmission, at, 0.0);
}
""")
    return {"eb_lift.vert": vertex, "eb_lift.frag": fragment}


__all__ = ["FEATURE_KEY", "SCALE", "UPSCALED", "scaled_size", "settings_values", "shader_files", "upscale_on"]
