"""The sparks of Concrete Rain's lamps: over a lamp that a high note lights, a small uneven star, and round it the falling
drops that catch it.

A quad a lamp, added to the street's water and to what falling rain shows, and none while no lamp sparks. They were part of
the water's own fragment once: that made every pixel of the picture dearer (.3 ms at 4K on the 4090), whether a lamp sparked
or not."""
from __future__ import annotations

from rendering.gl_programs.concrete_street import LAMPS, STREET_GLSL, VIEW_GLSL, VIEW_MEMBERS
from rendering.gl_programs.concrete_water import SWIMS_GLSL, WATER_MEMBERS

SAMPLERS = ("uSkin", "uProgress")
#: How far from its lamp a spark is drawn, in widths of the view; how bright its rays are.
REACH, STAR = 0.09, 1.5
_HEAD = ("#version 440\n#define STREET_VOLUME\n#define LIT(i) (LAMP[i].light * u_lamp_light[i].xyz)\n"
         "layout(std140, binding = 0) uniform ConcreteSparks { mat4 uMatrix; vec2 u_resolution; " + VIEW_MEMBERS + " " + WATER_MEMBERS + " vec2 u_upscale_jitter; };\n"
         + "".join(f"layout(binding = {n + 1}) uniform sampler2D {name};\n" for n, name in enumerate(SAMPLERS))
         + f"const float REACH = {REACH!r}, STAR = {STAR!r};\n")


def vertex_text() -> str:
    """The quad of each lamp that sparks now."""
    return _HEAD + VIEW_GLSL + STREET_GLSL + SWIMS_GLSL + """
layout(location = 0) out vec2 vFrom;      // from the lamp, in widths of the view
layout(location = 1) out vec2 vPixel;      // where on the view, were nothing falling between
layout(location = 2) flat out vec4 vHue;      // the lamp's own colour, how bright it sparks
layout(location = 3) flat out vec4 vOf;      // which lamp, how far away, how large a far one is, how long the rays are
void main() {
    int i = gl_InstanceIndex; vFrom = vPixel = vec2(0.0); vHue = vOf = vec4(0.0); gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    float now = u_flare[i / 4][i % 4]; vec3 to = LAMP[i].at - u_street_eye.xyz; if (now < 0.004 || dot(to, viewRay(vec2(0.0))) < 0.3) return;
    vec3 hue = LIT(i); hue /= max(max(hue.r, max(hue.g, hue.b)), 1e-4); float far = length(to), dark = STANDING > 0.0 ? 1.0 : 0.0;      // less in the darker street, to be as small there
    vHue = vec4(hue, now * clamp(0.12 + 0.5 * LAMP[i].size * LAMP[i].size * max(LAMP[i].light.r, LAMP[i].light.b), 0.0, 1.0) * mix(1.0, 0.65, dark)); vOf = vec4(float(i), far, clamp(24.0 / far, 0.65, 0.95), mix(1.0, 0.75, dark));
    vec2 at = viewPlace(to) * u_street_size.x + 0.5 * u_street_size.xy, seen = at; for (int n = 0; n < 4; ++n) seen = at - swims(seen, texelFetch(uSkin, clamp(ivec2(seen), ivec2(0), ivec2(u_street_size.xy) - 1), 0));      // where its light is seen now, behind so much falling water
    vFrom = (vec2(gl_VertexIndex & 1, gl_VertexIndex >> 1) * 2.0 - 1.0) * REACH; vPixel = at + vFrom * u_street_size.x;
    gl_Position = uMatrix * vec4(((vPixel + seen - at) / u_street_size.xy + 0.5 * u_upscale_jitter * vec2(1.0, -1.0)) * u_resolution, 0.0, 1.0);
}
"""


def fragment_text() -> str:
    """The star, and beside it how much of its light a falling drop shows here."""
    return _HEAD + """
layout(location = 0) in vec2 vFrom;
layout(location = 1) in vec2 vPixel;
layout(location = 2) flat in vec4 vHue;
layout(location = 3) flat in vec4 vOf;
layout(location = 0) out vec4 colour;
layout(location = 1) out vec4 rain;
void main() {
    float r = length(vFrom), near_ = vOf.z, star = 0.0; if (r > REACH || texelFetch(uSkin, clamp(ivec2(vPixel), ivec2(0), ivec2(u_street_size.xy) - 1), 0).w < vOf.y - 1.0) discard;      // something stands before the lamp
    for (int k = 0; k < 3; ++k) { float turn_ = 1.45 + 1.13 * float(k) + 0.55 * sin(3.7 * vOf.x + 2.0 * float(k)), len = (k == 0 ? mix(0.0048, 0.0078, smoothstep(0.65, 0.95, near_)) : k == 1 ? 0.0056 : 0.0042) * near_ * vOf.w; vec2 way = vec2(cos(turn_), sin(turn_)); float along = abs(dot(vFrom, way)), aside = dot(vFrom, vec2(-way.y, way.x)), thin = max(0.00042, 0.6 / u_street_size.x) * (1.0 + 1.2 * exp(-along / (0.35 * len))); star += exp(-aside * aside / (thin * thin)) * exp(-along / len); }      // three thin lines through the lamp, none as long as another
    int rows = int(u_street_plan.y), bands = (int(u_street_size.y) + rows - 1) / rows; float now = vHue.w * smoothstep(1.0, 3.0, texelFetch(uProgress, ivec2(0), 0).y / float(bands));      // it fades in with the street
    colour = vec4(now * (mix(vHue.rgb, vec3(1.0), 0.35) * 2.7 * exp(-pow(r / (0.0046 * near_), 2.0)) + vHue.rgb * 0.40 * exp(-r / (0.0085 * near_)) + mix(vHue.rgb, vec3(1.0), 0.45) * STAR * star), 0.0);
    rain = vec4(now * vHue.rgb * 0.20 * exp(-pow(r / (0.034 * near_), 2.0)), 0.0);
}
"""


__all__ = ["LAMPS", "REACH", "SAMPLERS", "fragment_text", "vertex_text"]
