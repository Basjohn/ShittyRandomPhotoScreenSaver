"""Motion trails: faint fading outlines of where moving pieces were a moment ago.

An effect draws its pieces a few more times at earlier moments of the run (a fixed real
time apart, ``scene3d_trail_ghosts``) with its ghost variant (``scene3d_ghost_fragment``
of its motion-writing shaders): each ghost a flat silhouette whose value is its fade, the
newest brightest, MAX-blended so the newest ghost wins where they overlap. A ghost knows
where its piece is *now* and draws nothing unless the piece has moved further than the
trail's line reaches, so a still or slow piece never trails or wears a halo, while a
dense field of moving pieces (Directional Pixel Accretion) still does. An edge filter
turns the silhouettes into soft light lines that fade with the ghost's age and lays them
over the photograph *before* the pieces draw, so a piece covers its own trail: only
where it has just been shows. This module holds the edge pass and the line's reach; the native core
draws the ghosts (``rendering/quick/transitions/native_scene.py``).
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.quick.scene3d.motion import NATIVE_FRAME_GLSL
from rendering.quick.scene3d.post import FULLSCREEN_VERTEX_SOURCE


# Edges between a ghost and what lies around it, as a soft line (``scene3d_trail_line``
# either side): bright white, as strong as the step in ghost value (the newest ghost's
# outline the strongest).
_EDGE_FRAGMENT = """#version 460 core
out vec4 FragColor;
uniform sampler2D uGhosts;
uniform ivec2 uSize;
uniform float uRadius;
uniform float uStrength;
""" + NATIVE_FRAME_GLSL + """
// N5.2d: in this renderer's frame on both (motion.NATIVE_FRAME_GLSL): the clamp at its allocation's edges, then the
// native core's memory row.
float ghost(ivec2 texel) {
    return texelFetch(uGhosts, sceneMemoryTexel(clamp(texel, ivec2(0), uSize - 1), uSize), 0).r;
}
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    ivec2 pixel = sceneMemoryTexel(fragTexel(uSize), uSize);
    float here = ghost(pixel);
    float edge = 0.0;
    for (int i = 0; i < 8; ++i) {
        float angle = float(i) * 0.78539816;
        vec2 direction = vec2(cos(angle), sin(angle));
        edge = max(edge, abs(ghost(pixel + ivec2(round(direction * uRadius))) - here));
        edge = max(edge, abs(ghost(pixel + ivec2(round(direction * uRadius * 0.5))) - here) * 0.8);
    }
    FragColor = vec4(vec3(0.94, 0.97, 1.0), edge * uStrength);
}
"""

# N1.6: the edge pass's values in one std140 pass block (``portable_program``), the ghosts at unit 0.
_, (_EDGE_FRAGMENT,), _EDGE_BLOCK = portable_program(None, (_EDGE_FRAGMENT,), block="TrailEdges",
                                                     samplers={"uGhosts": 0})
TRAIL_STRENGTH = 0.6


def trail_line(height: float) -> float:
    """The trail line's reach either side of a ghost's edge, in pixels (~1/540 of the height).
    The ghost variant's own copy is ``max(1.5, uViewport.y / 540.0)``."""
    return max(1.5, float(height) / 540.0)


# (key, vertex, fragment) of the edge pass.
TRAIL_EDGES_PROGRAM = ("trail_edges", FULLSCREEN_VERTEX_SOURCE, _EDGE_FRAGMENT)
