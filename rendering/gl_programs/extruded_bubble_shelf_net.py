"""The net of sunlight on the sunlit shelf (N4.h, Canopy Cut): one square of water surface, traced once a frame.

A sheet of surface points is carried down to the ledge, each point bent by the waves over it, and drawn there with as much
light as it brought spread over the room it lands on: where the waves gather it the sheet folds over itself and the folds
are the bright threads of a real net, joined, soft and never broken. Every wave fits the square a whole number of times,
so the square repeats without a seam; whoever reads it turns, mixes and moves it (``NET_READ_GLSL``). Two depths of water
stand in its first two channels. Vulkan only.
"""
from __future__ import annotations

import math

from rendering.gl_programs.portable import portable_family
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL

#: The target, its side, and how many world units the square covers at Caustic Size 1.
NET = "shelf_net"
NET_SIDE, NET_ACROSS = 768, 9.0
#: The sheet: rows and columns of points, and how far it reaches past the square, for what is bent in from outside.
NET_CELLS, NET_MARGIN = 224, 0.16
#: The two depths, as shares of the one at which the light is gathered most.
NET_DEPTHS = (0.62, 1.25)
#: How many waves, the times the longest and the shortest fit the square, and how strongly each gathers.
_WAVES, _LONGEST, _SHORTEST, _GATHERS = 18, 3.0, 13.0, 0.34


def _waves() -> str:
    """Each wave: whole times across x and z, how far it bends the light (squares), its phase and its pace."""
    rows = []
    for i in range(_WAVES):
        many, turn = _LONGEST * (_SHORTEST / _LONGEST) ** (i / (_WAVES - 1)), 2.39996323 * i + 0.4
        x, z = round(many * math.cos(turn)), round(many * math.sin(turn))
        k = 2.0 * math.pi * math.hypot(x, z)
        pace = (0.55 if i % 2 else -0.75) * math.sqrt(k / NET_ACROSS)
        rows.append(f"vec4({x}.0, {z}.0, {_GATHERS / k:.6f}, {pace:.4f})")
    return f"const int NET_WAVES = {_WAVES};\nconst vec4 NET_WAVE[NET_WAVES] = vec4[NET_WAVES](" + ", ".join(rows) + ");\n"


_NET_VERTEX = "#version 460 core\nuniform vec2 uSurfaceTravel;\n" + STEADY_ROUNDS_GLSL + _waves() + f"""
const int NET_CELLS = {NET_CELLS};
const float NET_MARGIN = {NET_MARGIN};
const vec2 NET_DEPTHS = vec2({NET_DEPTHS[0]}, {NET_DEPTHS[1]});
""" + """
out vec2 vFrom;
out float vDeep;
void main() {
    int row = gl_InstanceID % NET_CELLS, deep = gl_InstanceID / NET_CELLS;
    vec2 from = vec2(float(gl_VertexID >> 1), float(row + (gl_VertexID & 1))) / float(NET_CELLS) * (1.0 + 2.0 * NET_MARGIN) - NET_MARGIN;
    vec2 bent = vec2(0.0);
    for (int i = 0; i < NET_WAVES; ++i) {
        vec4 w = NET_WAVE[i];
        float at = 6.2831853 * dot(w.xy, from) + clockAngle(uSurfaceTravel, w.w * 4.0) + 2.4 * float(i);
        bent += normalize(w.xy) * w.z * cos(at);
    }
    vFrom = from;
    vDeep = float(deep);
    gl_Position = vec4((from + NET_DEPTHS[deep] * bent) * 2.0 - 1.0, 0.0, 1.0);
}
"""
_NET_FRAGMENT = f"""#version 460 core
in vec2 vFrom;
in float vDeep;
layout(location=0) out vec4 FragColor;
void main() {{
    // The room this piece of the sheet had at the surface over the room it has here.
    vec2 a = dFdx(vFrom), b = dFdy(vFrom);
    float light = min(abs(a.x * b.y - a.y * b.x) * {float(NET_SIDE ** 2):.1f}, 14.0);
    FragColor = vDeep < 0.5 ? vec4(light, 0.0, 0.0, 0.0) : vec4(0.0, light, 0.0, 0.0);
}}
"""

NET_READ_GLSL = """
uniform sampler2D uShelfNet;
// The net's light at a place of the square (1 on the whole), a look ``long_`` across (squares), read along its length.
// ``deep``: 0 the shallower water's soft cells, 1 the deeper one's threads.
float netRead(vec2 at, vec2 across, vec2 down, float deep, float soft) {
    vec2 long_ = dot(across, across) > dot(down, down) ? across : down, short_ = dot(across, across) > dot(down, down) ? down : across;
    // Its threads are drawn in triangles on whole pixels: looked at near, a look is spread over two of those round it.
    float side = float(textureSize(uShelfNet, 0).x), near_ = exp2(soft) / side, level = log2(max(max(length(short_), 0.25 * length(long_)) * side, 1.0)) + soft;
    vec2 seen = vec2(0.0);
    for (int i = 0; i < 6; ++i) {
        float turn = 2.39996323 * float(i);
        seen += textureLod(uShelfNet, at + long_ * ((float(i) + 0.5) / 6.0 - 0.5) + near_ * sqrt((float(i) + 0.5) / 6.0) * vec2(cos(turn), sin(turn)), level).rg;
    }
    return mix(seen.x, seen.y, deep) / 6.0;
}
// The same as a soft light alone, at a level so coarse that one look is enough.
float netSoft(vec2 at, float deep, float level) {
    vec2 seen = textureLod(uShelfNet, at, level).rg;
    return mix(seen.x, seen.y, deep);
}
"""


def net_vertices() -> int:
    return 2 * (NET_CELLS + 1)


def net_instances() -> int:
    return NET_CELLS * len(NET_DEPTHS)


def net_family():
    return portable_family({"net_vertex": _NET_VERTEX, "net": _NET_FRAGMENT}, (("net_vertex", ("net",)),), block="EbShelfNet", samplers={})


__all__ = ["NET", "NET_ACROSS", "NET_READ_GLSL", "NET_SIDE", "net_family", "net_instances", "net_vertices"]
