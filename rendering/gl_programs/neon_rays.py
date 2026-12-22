"""Neon Lake's rays, the last step of their light (``shockwave_grid_program``: ``rays_fine``).

The two gathers of ``scene3d_shafts`` carry the Sun or Moon's light out over the picture as one even glow. This step is
the second of them, and shapes what it gathered: Separate Beams part it into many thin beams, each with its own reach
and a soft end, and an eclipsed Moon's leave its lit side alone. The beams are worked out here, at the pixel they fall
on, never in the source beside the light: there one beam is a pixel or two wide, and what was drawn out of it were a
dozen broad wedges.
"""
from __future__ import annotations

from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d_shafts import SHAFT_NEAREST, SHAFT_TAPS

#: How far beams reach, in heights of the picture: those that leave the light upward, through clear air, and those that
#: come down over the land and the water, where the mist lies.
BEAM_REACH = (0.34, 1.25)
#: An eclipse's: the soft fan round its lit limb, which ends before the water, and the long ones that go down and over to
#: its dark side.
ECLIPSE_REACH = (0.23, 1.12)

NEON_RAYS_FRAGMENT = f"""#version 460 core
layout(location = 0) in vec2 vUv;
out vec4 FragColor;
uniform sampler2D uSource;
uniform sampler2D uStanding;  // the scene's own source: below 0 where a dark body stands before the light
uniform vec2 uLight;          // the light, in uv (may lie outside 0..1)
uniform float uReach;         // the share of the way to the light the first gather went over
uniform float uThrow;         // how slowly the rays fall off with the way from the light
uniform vec4 uFan;            // the lit way across the picture (right, down); how far the rays keep to it; the light's radius
uniform vec3 uBeams;          // Separate Beams; how far they have come and gone; the target's height in heights of the picture
// Whole-number noise: the same cell gives the same number whichever way it is reached.
float rayNoise(int cell, int when, int salt) {{
    uint x = uint(cell) * 1597334677u ^ uint(when) * 3812015801u ^ uint(salt) * 2654435769u;
    x = (x ^ (x >> 16)) * 2246822519u; x = (x ^ (x >> 13)) * 3266489917u;
    return float((x ^ (x >> 16)) >> 8) / 16777215.0;
}}
// One ring of soft gaps round the light, `cells` of them: angle in turns, periodic, each gap changing on its own.
float rayRing(float turns, int cells, float drift, int salt) {{
    float at = turns * float(cells), along = fract(at), part = smoothstep(0.0, 1.0, fract(drift));
    along = along * along * (3.0 - 2.0 * along);
    int cell = int(floor(at)), when = int(floor(drift)), one = (cell + cells) % cells, two = (cell + 1) % cells;
    vec2 now = vec2(rayNoise(one, when, salt), rayNoise(two, when, salt));
    vec2 next = vec2(rayNoise(one, when + 1, salt), rayNoise(two, when + 1, salt));
    vec2 both = mix(now, next, part);
    return mix(both.x, both.y, along);
}}
// How far a way out of an eclipse's light is one of its long rays': down, and over to the side its light does not lie on.
float rayLong(vec2 along) {{
    vec2 over = normalize(vec2(clamp(-2.2 * uFan.x, -1.0, 1.0), 0.86));
    return smoothstep(0.64, 0.95, dot(along, over)) * smoothstep(-0.02, 0.34, along.y);
}}
// What of the even light the beams leave here. way: from the light, in heights of the picture.
float rayBeams(vec2 way) {{
    float far = length(way), turns = atan(way.y, way.x) / 6.28318530718 + 0.5;
    // Close in, the finest beams are thinner than a pixel and are their mean.
    float across = 6.28318530718 * far * float(textureSize(uSource, 0).y) / uBeams.z;
    float broad = rayRing(turns, 29, uBeams.y, 3), slim = mix(0.5, rayRing(turns, 127, 1.3 * uBeams.y, 71), smoothstep(1.0, 4.0, across / 127.0));
    float fine = mix(0.5, rayRing(turns, 307, 1.7 * uBeams.y, 211), smoothstep(1.0, 4.0, across / 307.0));
    float beam = smoothstep(0.22, 0.90, 0.58 * slim + 0.42 * fine) * (0.35 + 1.15 * broad);
    float down = smoothstep(-0.35, 0.45, way.y / max(far, 1e-5));
    float reach = mix({BEAM_REACH[0]!r}, {BEAM_REACH[1]!r}, down), carried = 1.0;
    if (uFan.z > 0.0) {{
        float over = rayLong(way / max(far, 1e-5));
        // The longest lie low over the land; what falls steeply on the water ends in it.
        float low = smoothstep(0.35, 0.90, abs(way.x) / max(far, 1e-5));
        reach = mix(reach, mix({ECLIPSE_REACH[0]!r}, {ECLIPSE_REACH[1]!r} * mix(0.72, 1.25, low), over * over), uFan.z);
        carried += uFan.z * over * 1.1 * min(far, 1.0);              // the mist they lie in thickens over the land
    }}
    reach *= 0.40 + 1.05 * rayRing(turns, 61, uBeams.y, 307);
    float end = exp(-pow(max(far - uFan.w, 0.0) / reach, 1.7));
    return (0.24 + 1.9 * beam) * end * carried;
}}
void main() {{
    // Over one step of the first gather (``fine_reach``), so every gap between its taps is filled.
    float nearer = pow(max(1.0 - uReach, {SHAFT_NEAREST}), 1.0 / {SHAFT_TAPS * SHAFT_TAPS}.0), at = 1.0, sum = 0.0, all = 0.0;
    float weight = 1.0, lighter = pow(nearer, uThrow);
    for (int i = 0; i < {SHAFT_TAPS}; ++i) {{
        sum += weight * textureLod(uSource, uLight + (vUv - uLight) * at, 0.0).r;
        all += weight;
        at *= nearer;
        weight *= lighter;
    }}
    float light = sum / all;
    vec2 size = vec2(textureSize(uSource, 0)), way = (vUv - uLight) * vec2(size.x / size.y, 1.0) * uBeams.z;
    float far = max(length(way), 1e-5);
    // An eclipsed Moon's light leaves its lit side: none from the dark one, and from its lower tip the long rays.
    if (uFan.z > 0.0) light *= mix(1.0, max(smoothstep(-0.30, 0.62, dot(way / far, uFan.xy)), rayLong(way / far)), uFan.z);
    // Whole on a bright body's own face.
    if (uBeams.x > 0.0) light *= mix(1.0, rayBeams(way), uBeams.x * smoothstep(0.3, 1.0, far / max(uFan.w, 1e-5)));
    FragColor = vec4(light * clamp(1.0 + textureLod(uStanding, vUv, 0.0).r, 0.0, 1.0), 0.0, 0.0, 1.0);
}}
"""

_, (NEON_RAYS_FRAGMENT,), NEON_RAYS_BLOCK = portable_program(None, (NEON_RAYS_FRAGMENT,), block="NeonRays",
                                                             samplers={"uSource": 0, "uStanding": 1})

__all__ = ["BEAM_REACH", "NEON_RAYS_BLOCK", "NEON_RAYS_FRAGMENT"]
