"""Extruded Bubble's relief tiles: the fine shape of wet stone and of a kelp blade, worked out once (N6.2).

A surface looks real by the small shapes that break its light, and noise worked out per pixel can afford neither
enough sizes of them nor a clean average from afar. The core computes two tiles when the habitat is settled (the
record's ``kelp_layout``) and the habitat's draws read them:

- **stone**: a square that repeats without a seam, ridged and cracked rock at eight sizes, with two smaller copies;
- **blade**: one kelp blade laid flat (its length across, both halves up), midrib, forward-sweeping veins, the uneven
  swellings between them and the fine net in them, with one smaller copy.

One entry makes them both: a program holds 48 passes, and this mode needs nearly all of them.

Each texel: how the surface rises (two slopes), how open it lies (the stone) or how much light comes through (the blade), and
how uneven the slopes under it were (a smaller copy is rougher, not smoother: the light its lost shapes broke).
"""
from __future__ import annotations

from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL

#: Each tile's copies, finest first: (image name, sampler name, width, height, samples a side a texel averages).
STONE = (("kelp_stone", "uKelpStone", 1024, 1024, 1), ("kelp_stone_mid", "uKelpStoneMid", 256, 256, 3),
         ("kelp_stone_far", "uKelpStoneFar", 64, 64, 6))
BLADE = (("kelp_blade", "uKelpBlade", 1024, 512, 1), ("kelp_blade_far", "uKelpBladeFar", 256, 128, 3))
RELIEF_FORMAT = "rgba16f"
#: The stone tile's side in the world, and a blade's length over its half width as its slopes are counted.
STONE_SIDE, BLADE_ASPECT = 3.2, 9.0
RELIEF_BINDING = 9               # its images stand at 9 to 13: the core keeps 17 and 18 for itself

_NOISE_GLSL = SCENE3D_SKY_GLSL + """
// Smooth noise that repeats after ``period`` cells each way.
float reliefNoise(vec2 p, ivec2 period, uint seed) {
    vec2 cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    ivec2 a = (ivec2(cell) + 64 * period) % period, b = (a + 1) % period;       // never % of a negative: it is undefined
    return mix(mix(skyLattice2(a, seed), skyLattice2(ivec2(b.x, a.y), seed), u.x),
               mix(skyLattice2(ivec2(a.x, b.y), seed), skyLattice2(b, seed), u.x), u.y);
}
float reliefNoise(vec2 p, int period, uint seed) { return reliefNoise(p, ivec2(period), seed); }
// The two nearest of one point a cell: (nearest, second) distances.
vec2 reliefCells(vec2 p, int period, uint seed) {
    ivec2 home = ivec2(floor(p));
    vec2 best = vec2(9.0);
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j), at = (c + 64 * period) % period;
        vec2 d = vec2(c) + vec2(skyLattice2(at, seed), skyLattice2(at, seed + 5u)) - p;
        float away = dot(d, d);
        if (away < best.x) best = vec2(away, best.x); else if (away < best.y) best.y = away;
    }
    return sqrt(best);
}
"""

_STONE_GLSL = """
// Rock at one place of its tile (0..1 each way), worn by water: (height in world units, how open it lies 0..1). Every
// size adds about the same slope, gentle ones: the boulders' own edges are to catch the light, the relief to break it.
vec2 reliefRock(vec2 uv) {
    vec2 q = uv + 0.034 * (vec2(reliefNoise(uv * 5.0, 5, 11u), reliefNoise(uv * 5.0 + 0.5, 5, 13u)) - 0.5)
                + 0.012 * (vec2(reliefNoise(uv * 17.0, 17, 17u), reliefNoise(uv * 17.0 + 0.5, 17, 19u)) - 0.5);
    // Rounded swellings with narrow seams between them, half as high at each finer size.
    float h = 0.0, open_ = 0.0, size = 0.052, total = 0.0;
    int f = 5;
    for (int i = 0; i < 6; ++i) {
        float n = reliefNoise(q * float(f) + float(i) * 0.37, f, 23u + uint(i));
        n = sqrt(abs(2.0 * n - 1.0) + 0.006) * 0.62 + 0.38 * n;
        h += size * n; open_ += size * n; total += size;
        size *= 0.52; f = f * 2 + (i == 1 ? 1 : 0);
    }
    // Water has drawn thin runs along the bed, strongest in bands.
    float bed = reliefNoise(vec2(q.x * 4.0, q.y * 46.0 + 18.0 * reliefNoise(q * 6.0, 6, 61u)), ivec2(4, 46), 53u);
    float band = smoothstep(0.45, 0.75, reliefNoise(q * 4.0 + 0.2, 4, 57u));
    h += 0.0016 * band * (1.0 - abs(2.0 * bed - 1.0));
    // It split once along a few lines, long worn; most of the net of cracks never opened.
    vec2 wide = reliefCells(q * 4.0, 4, 37u);
    float split = (1.0 - smoothstep(0.0, 0.040, wide.y - wide.x)) * smoothstep(0.60, 0.74, reliefNoise(q * 3.0, 3, 67u));
    h -= 0.018 * split;
    // Pits, and the grain.
    vec2 pit = reliefCells(q * 31.0, 31, 41u);
    h -= 0.010 * (1.0 - smoothstep(0.10, 0.42, pit.x)) * smoothstep(0.5, 0.75, reliefNoise(q * 9.0, 9, 71u));
    h += 0.0022 * reliefNoise(q * 230.0, 230, 47u);
    return vec2(h, clamp((open_ / total - 0.42) * 2.6, 0.0, 1.0) * (1.0 - 0.8 * split));
}
vec4 stoneRelief(vec2 uv) {
    float e = 1.0 / 1400.0;
    vec2 rise = vec2(reliefRock(uv + vec2(e, 0.0)).x - reliefRock(uv - vec2(e, 0.0)).x,
                     reliefRock(uv + vec2(0.0, e)).x - reliefRock(uv - vec2(0.0, e)).x) / (2.0 * e * """ + f"{STONE_SIDE:.2f}" + """);
    return vec4(rise, reliefRock(uv).y, 0.0);
}
"""

_BLADE_GLSL = """
// A blade at one place: ``uv.x`` along it, ``uv.y`` across both halves. (height, how much light comes through)
vec2 reliefBlade(vec2 uv) {
    float t = uv.x, v = uv.y * 2.0 - 1.0, e = abs(v), side = v < 0.0 ? 0.0 : 1.0;
    // Veins leave the midrib alternately and sweep forward, no two alike.
    float sway = reliefNoise(vec2(t * 9.0 + side * 31.0, e * 2.0 + side * 5.0), 64, 51u) - 0.5;
    float c = t * 15.0 - 2.1 * pow(e, 0.9) + 0.42 * side + 0.55 * sway, own = floor(c), at = fract(c);
    float away = min(at, 1.0 - at), vein = exp(-away * away / 0.0036) * smoothstep(1.02, 0.55, e);
    float swell = 0.35 + 1.1 * skyLattice2(ivec2(int(own) + 64, int(side)), 53u);
    float hump = pow(max(sin(3.1415927 * at), 0.0), 0.8) * swell * smoothstep(0.0, 0.30, e) * (1.0 - 0.35 * e);
    // The margin has more blade than the midrib has length: it buckles.
    float buckle = (reliefNoise(vec2(t * 23.0 + side * 41.0, 1.5 + side * 3.0), 128, 57u) - 0.5) * smoothstep(0.45, 1.0, e);
    float crease = reliefNoise(vec2(c * 5.0 + 11.0, e * 5.0 + side * 9.0), 256, 59u) - 0.5;
    float fold = reliefNoise(vec2(c * 13.0, e * 9.0 + side * 13.0), 512, 61u) - 0.5;
    vec2 net = reliefCells(vec2(c * 3.3, e * 11.0 + side * 17.0), 256, 67u);
    float mesh = smoothstep(0.0, 0.22, net.y - net.x), rib = exp(-v * v / 0.0022);
    float height = 0.042 * hump - 0.010 * vein + 0.120 * buckle + 0.008 * crease + 0.003 * fold + 0.002 * mesh - 0.030 * rib;
    // Where it is thin light comes through: in the swellings, in patches, at the margin; never through rib or vein.
    float patch_ = reliefNoise(vec2(t * 13.0 + 3.0, v * 2.3 + 20.0), 64, 71u) * 0.6 + reliefNoise(vec2(t * 37.0, v * 6.0 + 40.0), 128, 73u) * 0.4;
    float spot = smoothstep(0.62, 0.86, reliefNoise(vec2(t * 61.0 + 5.0, v * 9.0 + 60.0), 256, 79u));
    float through = 0.22 + 0.70 * smoothstep(0.30, 0.86, 0.90 * patch_ + 0.12 * hump) * (0.78 + 0.22 * hump) + 0.14 * spot * patch_
                  + 0.30 * smoothstep(0.84, 1.0, e) - 0.12 * vein;
    through *= (0.88 + 0.12 * mesh) * (0.92 + 0.16 * (crease + 0.5)) * (1.0 - 0.75 * rib);
    return vec2(height, clamp(through, 0.0, 1.5));
}
vec4 bladeRelief(vec2 uv) {
    vec2 e = vec2(1.0 / 1400.0, 1.0 / 700.0), here = reliefBlade(uv);
    // True slopes: the height counted in half widths, the blade BLADE_ASPECT of them long.
    float along = (reliefBlade(uv + vec2(e.x, 0.0)).x - reliefBlade(uv - vec2(e.x, 0.0)).x) / (2.0 * e.x);
    float over = (reliefBlade(uv + vec2(0.0, e.y)).x - reliefBlade(uv - vec2(0.0, e.y)).x) / (2.0 * e.y * 2.0);
    return vec4(along / """ + f"{BLADE_ASPECT:.1f}" + """, over, here.y, 0.0);
}
"""


def _copy(index: int, taps: int, relief: str) -> str:
    """One copy's texel in ``main``: the mean of ``taps`` by ``taps`` places under it."""
    return f"""    size = imageSize(uReliefOut{index});
    if (all(lessThan(texel, size))) {{
        vec4 sum = vec4(0.0);
        float uneven = 0.0, n = float({taps * taps});
        for (int j = 0; j < {taps}; ++j) for (int i = 0; i < {taps}; ++i) {{
            vec4 here = {relief}((vec2(texel) + (vec2(i, j) + 0.5) / float({taps})) / vec2(size));
            sum += here;
            uneven += dot(here.xy, here.xy);
        }}
        sum /= n;
        imageStore(uReliefOut{index}, texel, vec4(sum.xyz, max(uneven / n - dot(sum.xy, sum.xy), 0.0)));
    }}
"""


#: Each tile's copies, and every image the entry writes (``uReliefOut0`` and on), the widest first: it is dispatched over that.
RELIEF_TILES = {"stone": STONE, "blade": BLADE}
RELIEF_COPIES = STONE + BLADE
RELIEF_IMAGES = {name: (w, h) for name, _sampler, w, h, _taps in RELIEF_COPIES}
RELIEF_COMPUTE = ("#version 460 core\nlayout(local_size_x = 8, local_size_y = 8) in;\n"
                  + "".join(f"layout({RELIEF_FORMAT}, binding = {RELIEF_BINDING + i}) uniform writeonly image2D uReliefOut{i};\n"
                            for i in range(len(RELIEF_COPIES)))
                  + _NOISE_GLSL + _STONE_GLSL + _BLADE_GLSL
                  + "void main() {\n    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), size;\n"
                  + "".join(_copy(i, copy[4], f"{tile}Relief") for i, (tile, copy) in enumerate(
                      (tile, copy) for tile, copies in RELIEF_TILES.items() for copy in copies)) + "}\n")

#: Reading the tiles: ``footprint``: how wide a pixel is, in world units (stone) or shares of the blade's length.
STONE_GLSL = """
uniform sampler2D uKelpStone;
uniform sampler2D uKelpStoneMid;
uniform sampler2D uKelpStoneFar;
""" + f"const float STONE_SIDE = {STONE_SIDE:.2f};\n" + """
vec4 stoneTile(vec2 at, float footprint) {
    vec2 uv = at / STONE_SIDE;
    float level = log2(max(footprint / STONE_SIDE * 1024.0, 1.0)) * 0.5;          // four times smaller a copy
    vec4 near_ = textureLod(uKelpStone, uv, 0.0), mid = textureLod(uKelpStoneMid, uv, 0.0);
    if (level <= 1.0) return mix(near_, mid, level);
    return mix(mid, textureLod(uKelpStoneFar, uv, 0.0), min(level - 1.0, 1.0));
}
"""
BLADE_GLSL = """
uniform sampler2D uKelpBlade;
uniform sampler2D uKelpBladeFar;
vec4 bladeTile(vec2 uv, float footprint) {
    float level = log2(max(footprint * 1024.0, 1.0)) * 0.5;
    return mix(textureLod(uKelpBlade, uv, 0.0), textureLod(uKelpBladeFar, uv, 0.0), min(level, 1.0));
}
"""

__all__ = ["BLADE", "BLADE_GLSL", "RELIEF_COMPUTE", "RELIEF_COPIES", "RELIEF_FORMAT", "RELIEF_IMAGES", "RELIEF_TILES", "STONE", "STONE_GLSL", "STONE_SIDE"]
