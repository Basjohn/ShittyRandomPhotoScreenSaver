"""Extruded Bubble's light grid: how much of a fixed light arrives at any place in the water (N6.2).

The light comes through one broad opening in the surface, so its shadows are soft and everything in the water shares
them: the rock, the kelp and the rays themselves. A 3D image holds the share that arrives. Its columns follow the light
from where the rays meet, above the surface, down through the water; its rows go down from the surface. The habitat's
two compute entries make it with each record (``extruded_bubble_habitat``); its draws and the shaft pass read it here.
"""
from __future__ import annotations

from widgets.spotify_visualizer.extruded_bubble_geometry import WATER_SURFACE_Y

#: The counting buffer (what stands in the light) and the image (how much of it arrives).
SHADE_COUNT, SHADE = "kelp_shade_count", "kelp_shade"
#: Columns across and along, rows down.
SHADE_SIZE = (160, 160, 48)
#: How far above the surface the rays of a fixed light meet, and how wide the opening is there (world units), at
#: Opening Width 1.
PLACE_RISE, PLACE_WIDTH = 4.5, 3.6

#: Where a place in the water lies in the grid (x and y: which way from where the rays meet, finest straight down; z:
#: how deep under the surface), and back. ``place``: where the rays meet (world).
SHADE_GRID_GLSL = f"""
const ivec3 SHADE_SIZE = ivec3({SHADE_SIZE[0]}, {SHADE_SIZE[1]}, {SHADE_SIZE[2]});
const float SHADE_SURFACE = {float(WATER_SURFACE_Y):.6f};
""" + """
const float SHADE_DEEP = 17.5;      // the deepest row, under the surface
const float SHADE_TURN = 1.22;      // the widest way the columns lean (radians)
vec3 shadeAt(vec3 p, vec3 place) {
    float below = max(place.y - p.y, 0.25);
    vec2 turn = atan((p.xz - place.xz) / below) / SHADE_TURN;
    return vec3(turn * 0.5 + 0.5, (SHADE_SURFACE - p.y) / SHADE_DEEP);
}
vec3 shadePlace(vec3 at, vec3 place) {
    float below = place.y - SHADE_SURFACE + at.z * SHADE_DEEP;
    return place + vec3(tan((at.x * 2.0 - 1.0) * SHADE_TURN) * below, -below, tan((at.y * 2.0 - 1.0) * SHADE_TURN) * below);
}
"""

__all__ = ["PLACE_RISE", "PLACE_WIDTH", "SHADE", "SHADE_COUNT", "SHADE_GRID_GLSL", "SHADE_SIZE"]
