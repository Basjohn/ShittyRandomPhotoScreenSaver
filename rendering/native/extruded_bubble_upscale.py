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

import functools
from typing import Any

#: DLSS Quality's render scale: two thirds of the card a side.
SCALE = (2, 3)
#: The card-sized target the bloom and the composite read: DLSS writes its colour, the lift its emission.
UPSCALED = "upscaled"
#: The scaled motion target DLSS reads (RGBA16F, its .rg in render pixels; P2.1 writes zero, P2.2 the real motion).
MOTION = "motion"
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


_BLOCK = """layout(std140, binding = 0) uniform EbLift {
    vec4 u_scene_item;      // the core's: the card's scene in the target (its size, the frame the lift fills)
    vec2 u_target_px;       // the core's: the target's pixels
} blk_EbLift;
"""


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
    read from the packs' blocks (the probe's are not drawn into a scaled target). Raster and rays move together."""
    import re

    from rendering.native.extruded_bubble_shaders import shader_files as scene_files

    names: set[str] = set()
    for text in scene_files().values():
        names.update(re.findall(r"\b(\w+_u_projection|\w+_u_lens_shift)\b", text))
    return tuple((name, 8, 9, -1) if name.endswith("_u_projection") else (name, 0, 1, 1)
                 for name in sorted(names) if not name.startswith("probe_"))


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
}
""")
    fragment = fragment.replace("CONTENT_RULE", content_rule())
    # P2.1: no motion yet (the step's plumbing proven first); P2.2 draws it from the scene's depth and prev_ pose.
    motion = (version + _BLOCK + """
layout(location = 0) out vec4 FragColor;
void main() {
    FragColor = vec4(0.0, 0.0, 0.0, 0.0 * blk_EbLift.u_target_px.x);
}
""")
    return {"eb_lift.vert": vertex, "eb_lift.frag": fragment, "eb_motion.frag": motion}


__all__ = ["FEATURE_KEY", "MOTION", "SCALE", "UPSCALED", "content_rule", "jitter_members", "scaled_size",
           "shader_files", "upscale_on"]
