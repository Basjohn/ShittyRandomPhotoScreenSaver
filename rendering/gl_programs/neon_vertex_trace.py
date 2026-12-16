"""Neon Lake's Vertex Trace: fronts of a chosen colour that run through the land's points in a chosen order.

Every point has a place in that order (0..1, ``basinTraceOrder``), worked out in the vertex stage from where it stands on
the bare ground, so land the music moves never changes it. The music launches a front (the frame runtime's logical tick,
``ShockwaveGridFrameRuntime``); a front is one number, how far it has run, and one for how deep its colour goes. A point
takes the colour as the front reaches it and lets go over the tail behind it. No front alive: the stage skips it all.

The orders read from the card, not from the world's axes, so they mean what they say from any camera: across the card,
up the card to where its horizon stands, out from the lake over the ground, or a fixed scatter.
"""
from __future__ import annotations

import math
from functools import lru_cache

from core.constants.neon_lake_world import DEPTH, DISTANT_CURVATURE, DISTANT_FLAT
from rendering.gl_programs.neon_lake_basin_options import BASIN_TRACE_STARTS

#: Fronts alive at once: the runtime launches none while all run (its spacing lets fewer live than this).
TRACE_FRONTS = 8
#: How far ahead of itself a front begins to colour a point (a share of the order): an edge, not a step.
TRACE_LEAD = 0.035
#: Center Out: the distance from the lake (world units) half way through the order; the horizon ends it.
TRACE_REACH = 1.1
#: The light a front adds to the bloom at its edge, through the marks and the contour lines (Spire Glow's are 1.6, 1.8),
#: and how much larger a mark stands there. Both fall away faster than the colour, so the edge is what is seen to run,
#: and with distance (world units; half at ``TRACE_NEAR``): far marks crowd together, and their lights would add up to a
#: solid block.
TRACE_LIGHT = 1.3
TRACE_MARK_GROWTH = 0.6
TRACE_NEAR = 4.0

#: The front's edge: ``trace`` is the share of the colour a point has taken, ``far`` its distance from the eye.
TRACE_EDGE_GLSL = f"""
float basinTraceEdge(float trace,float far) {{ return trace*trace/(1.0+far*far/{TRACE_NEAR * TRACE_NEAR:.4f}); }}
"""

TRACE_GLSL = f"""
uniform int uTraceCount;            // fronts alive; 0 skips the trace
uniform vec4 uTraceHeads[{TRACE_FRONTS // 4}];       // how far each front has run through the order (past 1: its tail runs out)
uniform vec4 uTraceDepths[{TRACE_FRONTS // 4}];      // how deep its colour goes (0: no front in this place)
uniform vec4 uTracePlace;           // the order, the tail's length, the horizon's height on the card (-1..1), unused
uniform vec2 uTraceCentre;          // the lake's middle on the ground
const float TRACE_LEAD = {TRACE_LEAD!r};
const float TRACE_REACH = {TRACE_REACH!r};
float basinTraceOrder(vec2 uv) {{
    int order=int(uTracePlace.x);
    if (order=={BASIN_TRACE_STARTS["Random"]}) {{
        uvec2 bits=floatBitsToUint(uv);              // the point's own place: the same scatter on every frame
        uint mixed=bits.x*0x9E3779B1u^bits.y*0x85EBCA77u;
        mixed^=mixed>>15; mixed*=0x2C1B3C6Du; mixed^=mixed>>12; mixed*=0x297A2D39u; mixed^=mixed>>15;
        return float(mixed>>8)/16777215.0;
    }}
    vec3 ground=vec3((uv.x*2.0-1.0)*uHalfWidth,-basinDistantDrop(uv),-uv.y*SHOCKWAVE_DEPTH);
    if (order=={BASIN_TRACE_STARTS["Center Out"]}) {{
        float reach=distance(ground.xz,uTraceCentre);
        return reach/(reach+TRACE_REACH);
    }}
    vec3 seen=basinViewPoint(ground);
    float depth=max(-seen.z,BASIN_NEAR);
    if (order=={BASIN_TRACE_STARTS["Left To Right"]}) return clamp(0.5+0.5*seen.x/(depth*uTan.x),0.0,1.0);
    float up=seen.z<0.0 ? clamp((seen.y/(depth*uTan.y)+1.0)/(uTracePlace.z+1.0),0.0,1.0) : 0.0;
    return order=={BASIN_TRACE_STARTS["Back To Front"]} ? 1.0-up : up;
}}
float basinTrace(vec2 uv) {{
    vec4 order=vec4(basinTraceOrder(uv));
    float most=0.0;                                 // fronts that overlap show the deeper one, never their sum
    for (int i=0;i<{TRACE_FRONTS // 4};++i) {{
        vec4 behind=uTraceHeads[i]-order;
        vec4 tail=clamp(1.0-behind/uTracePlace.y,0.0,1.0);
        vec4 depth=uTraceDepths[i]*smoothstep(-TRACE_LEAD,0.0,behind)*tail*tail;
        most=max(most,max(max(depth.x,depth.y),max(depth.z,depth.w)));
    }}
    return most;
}}
"""


def trace_horizon(view, half_width: float) -> float:
    """Where the bare ground's horizon stands on the card of ``view`` (a ``BasinView``), -1 bottom .. 1 top: the highest
    the curving ground straight ahead reaches (``basinDistantDrop``), never above the card's top."""
    return _horizon(tuple(view.eye), tuple(view.up), tuple(view.back), float(view.tan[1]), float(half_width))


@lru_cache(maxsize=8)
def _horizon(eye, up, back, tan: float, half_width: float) -> float:
    ahead = math.hypot(back[0], back[2])
    if ahead < 1e-3:                               # straight down: the card's top is as far as it sees
        return 1.0
    highest = -0.9
    for step in range(48):
        far = 0.2 * 1.12 ** step                   # to 41 world units
        x, z = eye[0] - back[0] / ahead * far, eye[2] - back[2] / ahead * far
        outside = math.hypot(*(max(-v, 0.0, v - 1.0) for v in (x / (2.0 * half_width) + 0.5, -z / DEPTH)))
        point = (x - eye[0], -DISTANT_CURVATURE * max(0.0, outside - DISTANT_FLAT) ** 2 - eye[1], z - eye[2])
        depth = -sum(a * b for a, b in zip(point, back))
        if depth > 1e-3:
            highest = max(highest, sum(a * b for a, b in zip(point, up)) / (depth * tan))
    return min(1.0, highest)


__all__ = ["TRACE_EDGE_GLSL", "TRACE_FRONTS", "TRACE_GLSL", "TRACE_LEAD", "TRACE_LIGHT", "TRACE_MARK_GROWTH", "TRACE_NEAR",
           "TRACE_REACH", "trace_horizon"]
