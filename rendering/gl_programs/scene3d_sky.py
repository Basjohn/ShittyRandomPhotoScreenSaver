"""Shared sky effects for 3D scenes: lattice noise, drifting clouds and nebulae.

Noise is value noise on the shared integer hash (``sceneRandom``), identical on every GPU and mirrored
exactly here on the CPU (checked on the GPU by ``tests/test_scene3d_sky.py``). The effects are pure
functions of a view ray and their parameters: a mode includes ``SCENE3D_SKY_GLSL`` and calls them from
its own sky shading, so they cost nothing where a mode does not call them and need no resources.

* ``skyNoise2``/``skyFbm2``, ``skyNoise3``/``skyFbm3`` -- smooth lattice noise and its octave sums, 0..1. Each
  octave is turned against the last, so the lattice's axes never line up into blocks. Noise that runs is asked for with
  its ``pace`` (its own cells a second along each axis) and a ``clock`` (``steady_clock``), never at a place that already
  holds how far it has come: each octave then asks for its own share of the way, and its lattice is 1024 cells round.
* ``skyClouds`` -- billowing clouds on a distant sky plane, down to the visible horizon: thick where drifting noise
  passes the coverage threshold, lit by how much cloud stands toward the light (two steps of it), glowing where they
  are thin before it; premultiplied colour and alpha. ``skyCloudDensity`` -- their thickness alone.
* ``skyNebula`` -- emission nebulae in regions of the sky with dark space between them: warped, billowing gas
  that burns from a rim colour to a core colour toward white at its densest, bright ridged filaments, and dust
  lanes that absorb what lies behind. Additive light plus that absorption, and how deep in a nebula the ray is
  (for a caller's denser, tinted star field there).
"""
from __future__ import annotations

import math

from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL, scene3d_random
from rendering.gl_programs.steady_clock import ROUND, STEADY_CELLS_GLSL

_MASK32 = 0xFFFFFFFF
_X, _Y, _Z = 0x8DA6B343, 0xD8163841, 0xCB1AB31F

SCENE3D_SKY_GLSL = SCENE3D_HASH_GLSL + STEADY_CELLS_GLSL + f"""
#ifndef SCENE3D_SKY_GLSL
#define SCENE3D_SKY_GLSL
const int SKY_ROUND = {ROUND};      // how many cells round the lattice of noise that runs is
""" + """
float skyLattice2(ivec2 c, uint seed) {
    return sceneRandom((uint(c.x) * 0x8da6b343u) ^ (uint(c.y) * 0xd8163841u), 0u, seed);
}
float skyLattice3(ivec3 c, uint seed) {
    return sceneRandom((uint(c.x) * 0x8da6b343u) ^ (uint(c.y) * 0xd8163841u) ^ (uint(c.z) * 0xcb1ab31fu), 1u, seed);
}
float skyNoise2(vec2 p, uint seed) {
    vec2 cell = floor(p);
    vec2 f = p - cell;
    vec2 u = f * f * (3.0 - 2.0 * f);
    ivec2 c = ivec2(cell);
    float a = skyLattice2(c, seed), b = skyLattice2(c + ivec2(1, 0), seed);
    float d = skyLattice2(c + ivec2(0, 1), seed), e = skyLattice2(c + ivec2(1, 1), seed);
    return mix(mix(a, b, u.x), mix(d, e, u.x), u.y);
}
float skyNoise3(vec3 p, uint seed) {
    vec3 cell = floor(p);
    vec3 f = p - cell;
    vec3 u = f * f * (3.0 - 2.0 * f);
    ivec3 c = ivec3(cell);
    float x00 = mix(skyLattice3(c, seed), skyLattice3(c + ivec3(1, 0, 0), seed), u.x);
    float x10 = mix(skyLattice3(c + ivec3(0, 1, 0), seed), skyLattice3(c + ivec3(1, 1, 0), seed), u.x);
    float x01 = mix(skyLattice3(c + ivec3(0, 0, 1), seed), skyLattice3(c + ivec3(1, 0, 1), seed), u.x);
    float x11 = mix(skyLattice3(c + ivec3(0, 1, 1), seed), skyLattice3(c + ivec3(1, 1, 1), seed), u.x);
    return mix(mix(x00, x10, u.y), mix(x01, x11, u.y), u.z);
}
float skyFbm2(vec2 p, int octaves, uint seed) {
    float sum = 0.0, amplitude = 0.5, total = 0.0;
    for (int i = 0; i < octaves; ++i) {
        sum += amplitude * skyNoise2(p, seed + uint(i));
        total += amplitude;
        p = mat2(0.8, 0.6, -0.6, 0.8) * p * 2.03 + vec2(17.1, 9.4);
        amplitude *= 0.5;
    }
    return sum / total;
}
float skyFbm3(vec3 p, int octaves, uint seed) {
    float sum = 0.0, amplitude = 0.5, total = 0.0;
    for (int i = 0; i < octaves; ++i) {
        sum += amplitude * skyNoise3(p, seed + uint(i));
        total += amplitude;
        p = mat3(0.00, -0.80, -0.60, 0.80, 0.36, -0.48, 0.60, -0.48, 0.64) * p * 2.03 + vec3(17.1, 9.4, 4.7);
        amplitude *= 0.5;
    }
    return sum / total;
}
// The same noise as it runs: pace, its cells a second along each axis; clock, a steady_clock's.
ivec2 skyRound(ivec2 c) { return ((c + SKY_ROUND / 2) & (SKY_ROUND - 1)) - SKY_ROUND / 2; }
ivec3 skyRound(ivec3 c) { return ((c + SKY_ROUND / 2) & (SKY_ROUND - 1)) - SKY_ROUND / 2; }
float skyNoise2(vec2 p, vec2 pace, vec2 clock, uint seed) {
    vec2 rest;
    ivec2 whole = ivec2(clockCells(clock, pace.x, rest.x), clockCells(clock, pace.y, rest.y));
    p += rest;
    vec2 cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f);
    ivec2 a = skyRound(ivec2(cell) + whole), b = skyRound(a + 1);
    return mix(mix(skyLattice2(a, seed), skyLattice2(ivec2(b.x, a.y), seed), u.x),
               mix(skyLattice2(ivec2(a.x, b.y), seed), skyLattice2(b, seed), u.x), u.y);
}
float skyNoise3(vec3 p, vec3 pace, vec2 clock, uint seed) {
    vec3 rest;
    ivec3 whole = ivec3(clockCells(clock, pace.x, rest.x), clockCells(clock, pace.y, rest.y), clockCells(clock, pace.z, rest.z));
    p += rest;
    vec3 cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f);
    ivec3 a = skyRound(ivec3(cell) + whole), b = skyRound(a + 1);
    float x00 = mix(skyLattice3(a, seed), skyLattice3(ivec3(b.x, a.y, a.z), seed), u.x);
    float x10 = mix(skyLattice3(ivec3(a.x, b.y, a.z), seed), skyLattice3(ivec3(b.x, b.y, a.z), seed), u.x);
    float x01 = mix(skyLattice3(ivec3(a.x, a.y, b.z), seed), skyLattice3(ivec3(b.x, a.y, b.z), seed), u.x);
    float x11 = mix(skyLattice3(ivec3(a.x, b.y, b.z), seed), skyLattice3(b, seed), u.x);
    return mix(mix(x00, x10, u.y), mix(x01, x11, u.y), u.z);
}
float skyFbm2(vec2 p, vec2 pace, vec2 clock, int octaves, uint seed) {
    float sum = 0.0, amplitude = 0.5, total = 0.0;
    for (int i = 0; i < octaves; ++i) {
        sum += amplitude * skyNoise2(p, pace, clock, seed + uint(i));
        total += amplitude;
        p = mat2(0.8, 0.6, -0.6, 0.8) * p * 2.03 + vec2(17.1, 9.4);
        pace = mat2(0.8, 0.6, -0.6, 0.8) * pace * 2.03;
        amplitude *= 0.5;
    }
    return sum / total;
}
float skyFbm3(vec3 p, vec3 pace, vec2 clock, int octaves, uint seed) {
    const mat3 TURN = mat3(0.00, -0.80, -0.60, 0.80, 0.36, -0.48, 0.60, -0.48, 0.64);
    float sum = 0.0, amplitude = 0.5, total = 0.0;
    for (int i = 0; i < octaves; ++i) {
        sum += amplitude * skyNoise3(p, pace, clock, seed + uint(i));
        total += amplitude;
        p = TURN * p * 2.03 + vec3(17.1, 9.4, 4.7);
        pace = TURN * pace * 2.03;
        amplitude *= 0.5;
    }
    return sum / total;
}
// How thick the clouds stand along a ray, 0..1, before their opacity. at: the place on their plane, before their
// drift (the plane's units a second, on clock); over: how far the noise there stands above the coverage's threshold. ground: the visible horizon's height as a ray's y, which clouds
// run down to where the land falls away below eye level.
float skyCloudDensity(vec3 ray, vec4 cloud, vec2 drift, vec2 clock, uint seed, int octaves, float ground, out vec2 at, out float over) {
    at = vec2(0.0);
    over = 0.0;
    float up = ray.y - min(ground, 0.0);
    if (up <= 0.005 || cloud.w <= 0.0 || cloud.x <= 0.0) return 0.0;
    // A sky plane, flattened near the horizon so far clouds stay readable instead of shrinking to specks.
    at = ray.xz / (up + 0.12) * mix(0.35, 1.6, cloud.z);
    // Their own slow swell bends them, so edges curl into billows instead of smearing along the plane.
    at += 0.8 * (vec2(skyFbm2(at * 0.8 + 3.7, 0.8 * drift, clock, 2, seed + 1u), skyFbm2(at * 0.8 + 9.2, 0.8 * drift, clock, 2, seed + 2u)) - 0.5);
    // Octave sums gather around 0.5: coverage spans the range they actually take.
    over = skyFbm2(at, drift, clock, octaves, seed) - mix(0.72, 0.32, cloud.x);
    return smoothstep(0.0, mix(0.03, 0.4, cloud.y), over) * smoothstep(0.0, 0.07, up);
}
// cloud: coverage, softness, scale, opacity (all 0..1). shade/light: the colours of their dark and lit sides. octaves:
// the detail (5 for a visible sky; 2 is enough for a reflection, which roughness blurs anyway). toLight: unit, from the
// eye. A cloud is lit by how little of it stands between a place and the light, and thin cloud before the light glows.
vec4 skyClouds(vec3 ray, vec3 toLight, vec4 cloud, vec2 drift, vec2 clock, vec3 shade, vec3 light, uint seed, int octaves, float ground) {
    vec2 at;
    float over, density = skyCloudDensity(ray, cloud, drift, clock, seed, octaves, ground, at, over);
    if (density <= 0.0) return vec4(0.0);
    vec2 toward = toLight.xz / max(length(toLight.xz), 1e-4);
    float threshold = mix(0.72, 0.32, cloud.x);
    int fewer = max(1, octaves - 2);
    float nearer = max(skyFbm2(at + 0.10 * toward, drift, clock, fewer, seed) - threshold, 0.0);
    float farther = max(skyFbm2(at + 0.28 * toward, drift, clock, fewer, seed) - threshold, 0.0);
    float lit = exp(-(8.0 * nearer + 5.0 * farther)) * (0.80 + 3.0 * max(over - nearer, 0.0));
    float before = pow(max(dot(ray, toLight), 0.0), 10.0);
    lit = clamp(lit + before * (1.0 - 0.8 * density), 0.0, 1.0);
    float alpha = density * cloud.w;
    return vec4(mix(shade, light, lit) * alpha, alpha);
}
// nebula: intensity, scale, filaments, dust (0..1). rim: the outer gas and its filaments; core: the dense heart,
// which burns toward white. focus: a unit direction the gas gathers around and thins away from (zero: anywhere).
// drift: how fast the gas streams along its own flow, in radians of sky a second (0: still), on clock. Its band keeps its place; the
// gas flows along it, the wisps slowly folding as they go, and the patches round it follow at a quarter of the pace.
// octaves: as for the clouds (5 for a visible sky). At 2 or fewer (a mirror, whose curves and ripples would draw its ropes
// out into marbled streaks) only the gas's broad body and colour are drawn: no warp, filaments or dust. Returns additive
// light (rgb) and the dust's absorption of whatever lies behind (a); region is how deep in a nebula the ray is.
vec4 skyNebula(vec3 ray, vec3 rim, vec3 core, vec4 nebula, vec3 focus, float drift, vec2 clock, uint seed, int octaves, out float region) {
    region = 0.0;
    if (nebula.x <= 0.0) return vec4(0.0);
    float detail = mix(0.9, 3.2, nebula.y);
    vec3 p = ray * detail;
    // Streams of gas with dark space between them, ragged at their edges, rather than a fill: the regions are
    // drawn out along one flowing direction (detail a third as fast along it), so the gas lies in long bands.
    vec3 flow = normalize(vec3(0.84, 0.54, 0.04));
    vec3 stream = -flow * drift * detail * 0.34;   // what a second along the drawn-out flow is in the noise's own space
    vec3 a = p - flow * dot(p, flow) * 0.66;
    float gather = 0.3 * dot(ray, focus) - 0.12 * length(focus);
    // The gas crowds along one great circle (a galactic band rising diagonally from the horizon), meandering
    // and ragged, with only sparse patches away from it, as a real night sky's nebulae lie along its plane.
    vec3 bandNormal = normalize(cross(vec3(0.200, 0.110, -0.974), vec3(-0.100, 0.000, -0.995)));
    float meander = skyFbm3(a * 0.55 + vec3(2.3, 5.1, 0.7), 0.25 * 0.55 * stream, clock, octaves <= 2 ? 1 : 3, seed + 50u) - 0.5;
    float across = dot(ray, bandNormal) + 0.8 * meander;
    float band = exp(-across * across / 0.008);
    // Layered streams: a second, thinner strand beside the main one and a faint wide veil round both, so the band
    // reads as several clouds at different depths rather than one ribbon.
    float strand2 = exp(-(across - 0.09) * (across - 0.09) / 0.003);
    float veil = exp(-across * across / 0.05);
    // Fainter streams run beside it, one after another over the sky, meandering with it, so the sky beyond the band is
    // not bare (operator, 17 Dec: it "shouldn't feel so limited in area").
    float beside = 0.5 + 0.5 * cos(6.28318531 * (1.5 * dot(ray, bandNormal) + 0.3) - 3.5 * meander);
    beside *= beside * beside;
    region = smoothstep(0.50, 0.78, skyFbm3(a * 0.62 + vec3(3.1, 7.7, 1.3), 0.25 * 0.62 * stream, clock, min(octaves, 3), seed + 40u) + gather
                                    + 0.45 * max(band, max(0.75 * strand2, 0.74 * beside)) + 0.12 * veil - 0.12);
    if (region <= 0.0) return vec4(0.0);
    // The same drawn-out space for the gas itself, so it streams in long wisps rather than round billows; a
    // warp makes the streams meander and fold.
    if (octaves <= 2) {
        float broad = smoothstep(0.32, 0.80, skyFbm3(p * 1.4, 1.4 * stream, clock, octaves, seed) * (0.35 + 0.85 * region));
        vec3 glow = mix(rim, core, smoothstep(0.30, 1.0, broad)) * broad * mix(0.85, 0.3, nebula.z);
        return vec4(glow / (1.0 + 0.6 * max(max(glow.r, glow.g), glow.b)) * nebula.x, 0.0);
    }
    vec3 fold = a * 1.2, folds = 1.2 * stream + vec3(0.0, 0.0, 0.5 * drift * detail * 0.34);     // across the flow, so the warp changes as it travels
    vec3 warp = vec3(skyNoise3(fold, folds, clock, seed + 3u), skyNoise3(fold + vec3(5.2, 1.3, 2.8), folds, clock, seed + 4u),
                     skyNoise3(fold + vec3(9.1, 4.4, 7.6), folds, clock, seed + 5u)) - 0.5;
    vec3 q = a + warp * 1.3;
    float body = smoothstep(0.32, 0.80, skyFbm3(q * 1.4, 1.4 * stream, clock, octaves, seed) * (0.35 + 0.85 * region));
    // Filaments: thin bright ridges where a second sum crosses its middle, sharper as they rise, and a finer
    // family of strands threading through them.
    float ridge = 1.0 - abs(2.0 * skyFbm3(q * 2.2 + vec3(1.7), 2.2 * stream, clock, max(1, octaves - 1), seed + 7u) - 1.0);
    // The threads lie nearer than the ropes: they stream a little faster, so the gas has depth as it moves.
    vec3 nearer = 1.3 * stream;
    float fine = 1.0 - abs(2.0 * skyFbm3(q * 4.6 + vec3(6.3), 4.6 * nearer, clock, max(1, octaves - 2), seed + 9u) - 1.0);
    // The finest wisps: hair-thin, through the brighter gas, the filament detail of a real nebula.
    float hair = 1.0 - abs(2.0 * skyFbm3(q * 9.5 + vec3(2.2, 8.1, 4.4), 9.5 * nearer, clock, 2, seed + 11u) - 1.0);
    float edge = smoothstep(0.0, 0.5, region);
    // The gas's own fill gathers round the filaments (soft ropes with dark lanes between them), not an even wash.
    float rope = 0.12 + 0.88 * pow(ridge, 5.0);
    float strand = (pow(ridge, mix(3.0, 18.0, nebula.z)) + 0.45 * pow(fine, mix(6.0, 22.0, nebula.z)) * body
                    + 0.30 * pow(hair, mix(10.0, 30.0, nebula.z)) * smoothstep(0.1, 0.6, body)) * edge;
    // Each rope glows into the gas round it, and where a strand crosses a rope in dense gas it burns: a bright knot.
    float sheath = pow(ridge, 7.0) * edge * (0.25 + 0.75 * body);
    float knot = pow(ridge * fine, 14.0) * smoothstep(0.25, 0.8, body) * edge;
    float dust = nebula.w <= 0.0 ? 0.0
               : smoothstep(0.46, 0.64, skyFbm3(q * 2.8 + vec3(4.3, 2.1, 8.8), 2.8 * stream, clock, 3, seed + 13u))
                 * nebula.w * smoothstep(0.0, 0.4, region);
    float heat = smoothstep(0.30, 1.0, body);
    // The two colours sit in different streams rather than only ringing each cloud's core.
    float hue = smoothstep(0.35, 0.65, skyNoise3(q * 0.55 + vec3(2.9), 0.55 * stream, clock, seed + 21u));
    // A third tint between the two (violet between magenta and blue, amber between gold and orange) on its own
    // slower noise, so the colour drifts along the band instead of alternating between two.
    float midTint = smoothstep(0.4, 0.7, skyNoise3(q * 0.3 + vec3(7.4), 0.3 * stream, clock, seed + 23u));
    vec3 tint = mix(mix(rim, core, clamp(0.65 * hue + 0.35 * heat, 0.0, 1.0)), 0.5 * (rim + core), 0.45 * midTint);
    vec3 light = tint * body * region * rope * mix(0.45, 0.12, nebula.z)
               + mix(tint, core, heat * 0.4) * strand * mix(0.35, 1.5, nebula.z)
               + tint * sheath * mix(0.12, 0.62, nebula.z) + mix(tint, vec3(1.0), 0.5) * knot * 1.5
               + mix(core, vec3(1.0), 0.4) * heat * heat * heat * 0.45 * rope * rope
               // The veil: faint soft light round the streams, deeper and wider than the gas itself.
               + 0.5 * (rim + core) * 0.03 * veil * smoothstep(0.3, 0.7, skyFbm3(a * 0.35 + vec3(4.1), 0.35 * stream, clock, 2, seed + 27u));
    // Highlights roll off instead of clipping into flat plateaus.
    light /= 1.0 + 0.6 * max(max(light.r, light.g), light.b);
    return vec4(light * (1.0 - dust * 0.95) * nebula.x, dust * 0.9 * min(1.0, nebula.x * 2.0));
}
#endif
"""


def _u32(value: int) -> int:
    return value & _MASK32


def _lattice2(cx: int, cy: int, seed: int) -> float:
    return scene3d_random(_u32(cx * _X) ^ _u32(cy * _Y), 0, seed)


def sky_lattice2(cx, cy, seed):
    """``skyLattice2`` of many whole cells and seeds at once (arrays), to the bit."""
    import numpy as np

    def mixed(x):
        for shift, times in ((16, 0x7FEB352D), (15, 0x846CA68B)):
            x = ((x ^ (x >> np.uint64(shift))) * np.uint64(times)) & np.uint64(_MASK32)
        return x ^ (x >> np.uint64(16))

    whole = lambda v, times: (np.asarray(v, np.int64).astype(np.uint64) & np.uint64(_MASK32)) * np.uint64(times) & np.uint64(_MASK32)
    key = whole(cx, _X) ^ whole(cy, _Y)
    inner = mixed(whole(seed, 0x85EBCA6B))
    return mixed((key * np.uint64(0x9E3779B9) & np.uint64(_MASK32)) ^ inner) / 4294967295.0


def _lattice3(cx: int, cy: int, cz: int, seed: int) -> float:
    return scene3d_random(_u32(cx * _X) ^ _u32(cy * _Y) ^ _u32(cz * _Z), 1, seed)


def _smooth(f: float) -> float:
    return f * f * (3.0 - 2.0 * f)


def _mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def sky_noise2(x: float, y: float, seed: int) -> float:
    """CPU mirror of ``skyNoise2``."""
    cx, cy = math.floor(x), math.floor(y)
    ux, uy = _smooth(x - cx), _smooth(y - cy)
    a, b = _lattice2(cx, cy, seed), _lattice2(cx + 1, cy, seed)
    d, e = _lattice2(cx, cy + 1, seed), _lattice2(cx + 1, cy + 1, seed)
    return _mix(_mix(a, b, ux), _mix(d, e, ux), uy)


def sky_noise3(x: float, y: float, z: float, seed: int) -> float:
    """CPU mirror of ``skyNoise3``."""
    cx, cy, cz = math.floor(x), math.floor(y), math.floor(z)
    ux, uy, uz = _smooth(x - cx), _smooth(y - cy), _smooth(z - cz)
    x00 = _mix(_lattice3(cx, cy, cz, seed), _lattice3(cx + 1, cy, cz, seed), ux)
    x10 = _mix(_lattice3(cx, cy + 1, cz, seed), _lattice3(cx + 1, cy + 1, cz, seed), ux)
    x01 = _mix(_lattice3(cx, cy, cz + 1, seed), _lattice3(cx + 1, cy, cz + 1, seed), ux)
    x11 = _mix(_lattice3(cx, cy + 1, cz + 1, seed), _lattice3(cx + 1, cy + 1, cz + 1, seed), ux)
    return _mix(_mix(x00, x10, uy), _mix(x01, x11, uy), uz)


def sky_fbm2(x: float, y: float, octaves: int, seed: int) -> float:
    """CPU mirror of ``skyFbm2``."""
    total = amplitude_sum = 0.0
    amplitude = 0.5
    for octave in range(octaves):
        total += amplitude * sky_noise2(x, y, seed + octave)
        amplitude_sum += amplitude
        # GLSL mat2(a, b, c, d) is column-major: columns (a, b) and (c, d).
        x, y = (0.8 * x - 0.6 * y) * 2.03 + 17.1, (0.6 * x + 0.8 * y) * 2.03 + 9.4
        amplitude *= 0.5
    return total / amplitude_sum


def sky_fbm3(x: float, y: float, z: float, octaves: int, seed: int) -> float:
    """CPU mirror of ``skyFbm3``."""
    total = amplitude_sum = 0.0
    amplitude = 0.5
    for octave in range(octaves):
        total += amplitude * sky_noise3(x, y, z, seed + octave)
        amplitude_sum += amplitude
        x, y, z = ((0.00 * x + 0.80 * y + 0.60 * z) * 2.03 + 17.1,
                   (-0.80 * x + 0.36 * y - 0.48 * z) * 2.03 + 9.4,
                   (-0.60 * x - 0.48 * y + 0.64 * z) * 2.03 + 4.7)
        amplitude *= 0.5
    return total / amplitude_sum


__all__ = ["SCENE3D_SKY_GLSL", "sky_fbm2", "sky_fbm3", "sky_lattice2", "sky_noise2", "sky_noise3"]
