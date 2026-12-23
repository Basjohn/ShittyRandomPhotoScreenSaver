"""The view of Concrete Rain's street, as every one of its shaders is told it: the uniform members, which way a pixel looks and
where on the view a direction lies."""
from __future__ import annotations

VERSION = "#version 440\n"
LOCAL = "layout(local_size_x = 8, local_size_y = 8) in;\n"
#: How much wider than the view the picture from under the road is.
MIRROR_WIDER = 1.15
#: Size: the view's pixels. Plan: which view (a new number starts over), rows a band, how many samples. Eye: where, and the focal length in widths. Aim: yaw,
#: pitch (down). Ground: wetness.
VIEW_MEMBERS = "vec4 u_street_size; vec4 u_street_plan; vec4 u_street_eye; vec4 u_street_aim; vec4 u_street_ground;"
BLOCK = "layout(std140, binding = 0) uniform ConcreteStreet { uvec4 u_srpss_compute; " + VIEW_MEMBERS + " };\n"
VIEW_GLSL = """
// Walls stay upright: the lens is shifted down, as an architect's is, and tips only once the eye looks well down.
float viewTip() { float p = u_street_aim.y; return p * smoothstep(0.22, 0.55, abs(p)); }
vec3 viewRay(vec2 px) {
    float tip = viewTip(); vec3 v = normalize(vec3(px.x, -px.y - tan(u_street_aim.y - tip) * u_street_eye.w, u_street_eye.w)); float c = cos(tip), s = sin(tip);
    v.yz = vec2(v.y * c - v.z * s, v.z * c + v.y * s); c = cos(u_street_aim.x); s = sin(u_street_aim.x);
    return vec3(v.x * c + v.z * s, v.y, v.z * c - v.x * s);
}
vec2 viewPlace(vec3 v) {      // where on the view a direction lies, in widths from its middle
    float c = cos(u_street_aim.x), s = sin(u_street_aim.x); v = vec3(v.x * c - v.z * s, v.y, v.z * c + v.x * s);
    float tip = viewTip(); c = cos(tip); s = sin(tip); v.yz = vec2(v.y * c + v.z * s, v.z * c - v.y * s);
    return (vec2(v.x, -v.y) / max(v.z, 1e-3) - vec2(0.0, tan(u_street_aim.y - tip))) * u_street_eye.w;
}
"""
#: The kept light's alpha: the share of ground whose mirror part the frame draws, and twice how many samples the light is worth
#: (at most ``FULL``). ``held``: both in one.
FULL = 15
LIVE_GLSL = f"""
const float FULL = {FULL}.0;
float liveOf(float a) {{ return a - 2.0 * floor(0.5 * a); }}
float worthOf(float a) {{ return floor(0.5 * a); }}
float valued(float live, float worth) {{ return clamp(live, 0.0, 1.0) + 2.0 * min(floor(worth), FULL); }}
"""
#: Three numbers of a cell's own, the same on every card.
HASH_GLSL = """
uvec3 mixed(uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
vec3 h3(ivec3 c) { return vec3(mixed(uvec3(c)) >> 8u) / 16777215.0; }
"""


__all__ = ["BLOCK", "FULL", "HASH_GLSL", "LIVE_GLSL", "LOCAL", "MIRROR_WIDER", "VERSION", "VIEW_GLSL", "VIEW_MEMBERS"]
