"""Neon Lake's rays, the last step of their light (``shockwave_grid_program``: ``rays_fine``).

The two gathers of ``scene3d_shafts`` carry the Sun or Moon's light out over the picture as one even glow. This step is
the second of them, and shapes what it gathered: Separate Beams part it into many thin beams, each with its own reach
and a soft end. The beams are worked out here, at the pixel they fall on, never in the source beside the light: there one
beam is a pixel or two wide, and what was drawn out of it were a dozen broad wedges.

An eclipsed Moon's leave its lit side alone (``ECLIPSE_BEAMS_GLSL``), and this step draws them in the sky alone. What of
them falls on the land and the water, or hangs in the mist before it, the ground's own surface draws
(``neon_lake_basin_program``: ``basinMoonlight``), for only it knows how far off it lies, how it leans and how its waves
break the light: added over the finished picture they lay on it like a sheet.
"""
from __future__ import annotations

from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d_shafts import SHAFT_NEAREST, SHAFT_TAPS

#: How far beams reach, in heights of the picture: those that leave the light upward, through clear air, and those that
#: come down over the land and the water, where the mist lies.
BEAM_REACH = (0.34, 1.25)
#: An eclipse's: past its dark side, and straight out of the middle of its lit edge.
ECLIPSE_REACH = (0.30, 1.20)

#: The drift goes round after so many sets (``rendering.native.shockwave_grid_values.shaft_drift``): a ring takes it at 1, 1.2,
#: 1.3, 1.4 or 1.7 times its pace, and each has then come to the first of ``rayRing``'s 1024 again.
BEAM_SETS = 10240
BEAM_NOISE_GLSL = """
// Whole-number noise: the same cell gives the same number whichever way it is reached.
float rayNoise(int cell, int when, int salt) {
    uint x = uint(cell) * 1597334677u ^ uint(when) * 3812015801u ^ uint(salt) * 2654435769u;
    x = (x ^ (x >> 16)) * 2246822519u; x = (x ^ (x >> 13)) * 3266489917u;
    return float((x ^ (x >> 16)) >> 8) / 16777215.0;
}
// One ring of soft gaps round the light, `cells` of them: angle in turns, periodic, each gap changing on its own.
// drift: how many sets of gaps have come; after 1024 the first comes again.
float rayRing(float turns, int cells, float drift, int salt) {
    float at = turns * float(cells), along = fract(at), part = smoothstep(0.0, 1.0, fract(drift));
    along = along * along * (3.0 - 2.0 * along);
    int cell = int(floor(at)), when = int(floor(drift)) & 1023, then = (when + 1) & 1023, one = (cell % cells + cells) % cells, two = (one + 1) % cells;
    vec2 now = vec2(rayNoise(one, when, salt), rayNoise(two, when, salt));
    vec2 next = vec2(rayNoise(one, then, salt), rayNoise(two, then, salt));
    vec2 both = mix(now, next, part);
    return mix(both.x, both.y, along);
}
"""
#: An eclipse's light in the picture, for the sky and for the ground alike (after ``BEAM_NOISE_GLSL``).
ECLIPSE_BEAMS_GLSL = f"""
// How much of an eclipse's light goes a way (x), and how far it carries (y, 0..1): most straight out of the middle of its lit
// edge, less with every step round from there. Past its dark side a faint rest falls on the land, and none goes up.
vec2 rayShare(vec2 along, vec4 fan) {{
    float lit = dot(along, fan.xy), out_ = smoothstep(-0.85, 0.85, lit), down = smoothstep(0.02, 0.34, along.y);
    return vec2(out_ * mix(0.80, 1.0, smoothstep(-0.55, 0.10, along.y)) + 0.19 * down * (1.0 - out_),
                max(out_ * mix(0.42, 1.0, smoothstep(-0.45, 0.10, along.y)), 0.60 * down));
}}
// Its light a way from it (heights of the picture, right and down), each beam of its own strength, width and reach, thin
// fibres in all of them. fan: ``uFan``; drift: how far they have come and gone;
// heights: pixels to a height of the picture; turned: how far the beams are turned where the ground lies nearer, in turns.
float eclipseBeams(vec2 way, vec4 fan, float drift, float heights, float turned) {{
    float far = max(length(way), 1e-5), turns = atan(way.y, way.x) / 6.28318530718 + 0.5 + turned;
    vec2 along = way / far;
    vec2 share = rayShare(along, fan);
    if (share.x <= 0.0) return 0.0;
    // Close in, the finest are thinner than a pixel and are their mean.
    float across = 6.28318530718 * far * heights;
    float broad = rayRing(turns, 53, drift, 3), slim = rayRing(turns, 139, 1.2 * drift, 71);
    float thin = mix(0.5, rayRing(turns, 337, 1.4 * drift, 137), smoothstep(1.0, 4.0, across / 337.0));
    float fine = mix(0.5, rayRing(turns, 761, 1.7 * drift, 211), smoothstep(1.0, 4.0, across / 761.0));
    float beam = pow(smoothstep(0.22, 0.84, 0.36 * broad + 0.64 * slim), 1.35), near = exp(-max(far - fan.w, 0.0) / 0.16);
    // Beside the light the air is bright between the beams too; farther out they part.
    float lit = (0.15 + 0.46 * near + 2.2 * beam * (1.0 - 0.72 * near)) * (0.36 + 0.76 * thin + 0.50 * fine);
    // The longest lie low over the land; what falls steeply on the water ends in it.
    float low = smoothstep(0.35, 0.90, abs(along.x));
    float reach = mix({ECLIPSE_REACH[0]!r}, {ECLIPSE_REACH[1]!r} * mix(0.72, 1.10, low), share.y) * (0.55 + 0.9 * broad);
    return share.x * lit * exp(-pow(max(far - fan.w, 0.0) / reach, 1.4));
}}
"""

NEON_RAYS_FRAGMENT = f"""#version 460 core
layout(location = 0) in vec2 vUv;
out vec4 FragColor;
uniform sampler2D uSource;
uniform sampler2D uStanding;  // the scene's own source: below 0 where something dark stands before the light, or before the sky
uniform vec2 uLight;          // the light, in uv (may lie outside 0..1)
uniform float uReach;         // the share of the way to the light the first gather went over
uniform float uThrow;         // how slowly the rays fall off with the way from the light
uniform vec4 uFan;            // the lit way across the picture (right, down); how far the rays keep to it; the light's radius
uniform vec3 uBeams;          // Separate Beams; how far they have come and gone; the target's height in heights of the picture
{BEAM_NOISE_GLSL}{ECLIPSE_BEAMS_GLSL}
// What of the even light the beams leave here. way: from the light, in heights of the picture.
float rayBeams(vec2 way) {{
    float far = length(way), turns = atan(way.y, way.x) / 6.28318530718 + 0.5;
    // Close in, the finest beams are thinner than a pixel and are their mean.
    float across = 6.28318530718 * far * float(textureSize(uSource, 0).y) / uBeams.z;
    float broad = rayRing(turns, 29, uBeams.y, 3), slim = mix(0.5, rayRing(turns, 127, 1.3 * uBeams.y, 71), smoothstep(1.0, 4.0, across / 127.0));
    float fine = mix(0.5, rayRing(turns, 307, 1.7 * uBeams.y, 211), smoothstep(1.0, 4.0, across / 307.0));
    float beam = smoothstep(0.22, 0.90, 0.58 * slim + 0.42 * fine) * (0.35 + 1.15 * broad);
    float down = smoothstep(-0.35, 0.45, way.y / max(far, 1e-5));
    float reach = mix({BEAM_REACH[0]!r}, {BEAM_REACH[1]!r}, down) * (0.40 + 1.05 * rayRing(turns, 61, uBeams.y, 307));
    float end = exp(-pow(max(far - uFan.w, 0.0) / reach, 1.7));
    return (0.24 + 1.9 * beam) * end;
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
    float far = max(length(way), 1e-5), beams = uBeams.x * smoothstep(0.3, 1.0, far / max(uFan.w, 1e-5));   // whole on a bright body's own face
    if (uFan.z > 0.0) light *= eclipseBeams(way, uFan, uBeams.y, size.y / uBeams.z, 0.0);
    else if (uBeams.x > 0.0) light *= mix(1.0, rayBeams(way), beams);
    FragColor = vec4(light * clamp(1.0 + textureLod(uStanding, vUv, 0.0).r, 0.0, 1.0), 0.0, 0.0, 1.0);
}}
"""

_, (NEON_RAYS_FRAGMENT,), NEON_RAYS_BLOCK = portable_program(None, (NEON_RAYS_FRAGMENT,), block="NeonRays",
                                                             samplers={"uSource": 0, "uStanding": 1})

__all__ = ["BEAM_NOISE_GLSL", "BEAM_REACH", "BEAM_SETS", "ECLIPSE_BEAMS_GLSL", "ECLIPSE_REACH", "NEON_RAYS_BLOCK", "NEON_RAYS_FRAGMENT"]
