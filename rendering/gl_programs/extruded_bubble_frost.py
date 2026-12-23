"""Shell frost (N6.8): rime that creeps over Extruded Bubble's glass from the side it faces and draws back in quiet.

Pure text, the core's alone (no Python program draws it). The rime is worked out once, when it is switched on, as a map of
half a sphere (a place and the place opposite it hold the same), and every bubble reads that map through a turn of its own,
so no two neighbours show the same crystals:

- **crystals**: six-armed stars with side branches and twigs. A texel holds how far the nearest branch is (a distance stays
  sharp when a near bubble enlarges it), when the growing arm gets there, and where the star's middle lies: a star grows
  evenly by how frozen the glass is at its middle, so it stands whole at the ragged edge of the rime;
- **rime**: the mat's height, how dense its veil is, the short curled hairs in it, and a net of cells, whose lines are the
  seams of a bubble frozen all round and the threads of light on a clear one's far wall. They run smoothly and round into
  one another where they meet.

Each map has two smaller copies for bubbles that show little of it. A program without frost runs the text it always ran:
every piece here is put into a copy (``frosted_glass``), its members at the end of the glass's own block in both stages.
"""
from __future__ import annotations

from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL

#: The maps and their copies, finest first: (crystals' image, rime's image, side, how many texels of the copy before one averages).
MAP_SIDE = 2048
FROST_COPIES = (("frost_crystals", "frost_rime", MAP_SIDE), ("frost_crystals_mid", "frost_rime_mid", MAP_SIDE // 4),
                ("frost_crystals_far", "frost_rime_far", MAP_SIDE // 16))
FROST_FORMAT = "rgba8"
FROST_IMAGES = {name: (side, side) for crystals, rime, side in FROST_COPIES for name in (crystals, rime)}
#: The samplers of the glass's packs that read them, and their bindings (free of the glass's, the lanterns' and the core's).
FROST_SAMPLERS = {name: ("uF" + "".join(part.capitalize() for part in name.split("_"))[1:], 21 + i) for i, name in enumerate(FROST_IMAGES)}
#: How far a branch's distance, and a hair's, is told (radians of the glass, from inside the line to clear of it), and how far off a star's
#: middle may lie.
BRANCH_FROM, BRANCH_RANGE, HAIR_FROM, HAIR_RANGE, MIDDLE_RANGE = 0.003, 0.016, 0.002, 0.010, 0.25
#: The net of cells' distance to its nearest seam, told from below nothing (where seams meet they round into a knot), finest at a seam.
SEAM_FROM, SEAM_RANGE = 0.012, 0.112
#: How far crystals stand out past a bubble's outline, in its radii.
FROST_STANDS = 0.055

_PLACE_GLSL = f"""
const float BRANCH_FROM = {BRANCH_FROM}, BRANCH_RANGE = {BRANCH_RANGE}, HAIR_FROM = {HAIR_FROM}, HAIR_RANGE = {HAIR_RANGE};
const float MIDDLE_RANGE = {MIDDLE_RANGE}, SEAM_FROM = {SEAM_FROM}, SEAM_RANGE = {SEAM_RANGE}, FROST_STANDS = {FROST_STANDS};
""" + """
// Half a sphere (z from 0 up) laid flat on a square, and back.
vec2 frostPlace(vec3 n) {
    vec2 p = n.xy / (abs(n.x) + abs(n.y) + abs(n.z));
    return vec2(p.x + p.y, p.x - p.y) * 0.5 + 0.5;
}
vec3 frostWay(vec2 uv) {
    vec2 q = uv * 2.0 - 1.0, p = 0.5 * vec2(q.x + q.y, q.x - q.y);
    return normalize(vec3(p, 1.0 - abs(p.x) - abs(p.y)));
}
// Two ways along the glass at n, turning nowhere abruptly over the half sphere.
void frostAxes(vec3 n, out vec3 one, out vec3 two) {
    float a = 1.0 / (1.0 + n.z), b = -n.x * n.y * a;
    one = vec3(1.0 - n.x * n.x * a, b, -n.x);
    two = vec3(b, 1.0 - n.y * n.y * a, -n.y);
}
"""

_MAP_GLSL = SCENE3D_SKY_GLSL + _PLACE_GLSL + """
float chance(ivec3 c, uint salt) { return skyLattice3(c, 4100u + salt); }
// A noise that is the same at a place and at the one opposite, where the half sphere ends.
float rimeNoise(vec3 n, vec3 scale, uint seed) {
    float join = 0.5 * (1.0 - smoothstep(0.0, 0.10, n.z));
    float here = skyNoise3(n * scale + 37.0, seed);
    return join > 0.0 ? mix(here, skyNoise3(37.0 - n * scale, seed), join) : here;
}
float rimeNoise(vec3 n, float scale, uint seed) { return rimeNoise(n, vec3(scale), seed); }
// The one point of a cell of space that lies near the sphere, brought onto it. A cell and the one opposite hold opposite points.
bool pointOf(ivec3 cell, float side, uint salt, out vec3 at, out ivec3 key, out float turned) {
    turned = cell.z >= 0 ? 1.0 : -1.0;
    key = cell.z >= 0 ? cell : -cell - 1;
    if (abs(length((vec3(key) + 0.5) * side) - 1.0) > 1.37 * side) { at = vec3(0.0); return false; }      // no place in it is near enough
    vec3 p = (vec3(key) + vec3(chance(key, salt), chance(key, salt + 1u), chance(key, salt + 2u))) * side;
    float r = length(p);
    at = p / max(r, 1e-4) * turned;
    return abs(r - 1.0) < 0.5 * side;
}
vec2 nearer(vec2 a, vec2 b) { return a.x < b.x ? a : b; }
float along(vec2 p, float len) { return length(vec2(p.x - clamp(p.x, 0.0, len), p.y)); }
// Branches off a stem (or off a branch), at sixty degrees both ways, no two as long: (distance, when it is reached). ``p``: out
// along the stem, beside it. ``begins``: when the stem's foot is reached, ``pace``: how long it takes to grow a length of 1.
vec2 branches(vec2 p, float len, float wide, float count, float long_, ivec3 key, uint salt, float begins, float pace, bool twigs) {
    vec2 best = vec2(1.0, 1.0);
    int side = p.y < 0.0 ? 1 : 0;
    p.y = abs(p.y);
    float gap = len / count, first = floor((p.x - 0.57735 * p.y) / gap);
    for (int k = -1; k <= 1; ++k) {
        float i = first + float(k);
        if (i < 0.0 || i >= count) continue;
        ivec3 own = key + ivec3(int(i) * 2 + side, 7 * int(salt), 0);
        float r = chance(own, salt), x = (i + 0.55 + 0.6 * (chance(own, salt + 1u) - 0.5)) * gap, share = x / len;
        float reach = len * long_ * min(1.0, 0.2 + 3.2 * share) * (1.0 - 0.92 * share) * (0.30 + 0.70 * r);
        if (r < 0.26 || reach < wide) continue;
        vec2 q = p - vec2(x, 0.0);
        q = vec2(dot(q, vec2(0.5, 0.8660254)), dot(q, vec2(0.8660254, -0.5)));
        float thin = wide * mix(1.0, 0.45, clamp(q.x / reach, 0.0, 1.0));
        best = nearer(best, vec2(along(q, reach) - thin, begins + pace * (x + clamp(q.x, 0.0, reach))));
        if (twigs) {
            // The twigs on a branch, worked out here: a function may not call itself.
            float gap2 = 0.62 * gap, count2 = floor(reach / gap2), side2 = q.y < 0.0 ? 1.0 : 0.0;
            vec2 q2 = vec2(q.x, abs(q.y));
            float first2 = floor((q2.x - 0.57735 * q2.y) / gap2);
            for (int j = 0; j <= 1; ++j) {
                float n = first2 + float(j);
                if (n < 0.0 || n >= count2) continue;
                float r2 = chance(own + ivec3(0, int(n) * 2 + int(side2), 3), salt + 2u), x2 = (n + 0.55) * gap2;
                float reach2 = 0.42 * (reach - x2) * (0.15 + 0.85 * r2);
                if (r2 < 0.45 || reach2 < 0.6 * wide) continue;
                vec2 t = q2 - vec2(x2, 0.0);
                t = vec2(dot(t, vec2(0.5, 0.8660254)), dot(t, vec2(0.8660254, -0.5)));
                best = nearer(best, vec2(along(t, reach2) - 0.62 * wide, begins + pace * (x + x2 + clamp(t.x, 0.0, reach2))));
            }
        }
    }
    return best;
}
// One star: six arms, each its own length. ``q``: from its middle, in radians.
vec2 star(vec2 q, float len, float wide, float count, bool twigs, ivec3 key, uint salt) {
    float r = length(q);
    if (r > 1.05 * len) return vec2(1.0, 1.0);
    float a = atan(q.y, q.x) + 6.2831853 * chance(key, salt), arm = floor(a / 1.0471976 + 0.5);
    a -= arm * 1.0471976;
    ivec3 own = key + ivec3(0, 0, 64 * (1 + int(mod(arm, 6.0))));
    float reach = len * (0.28 + 0.72 * sqrt(chance(own, salt + 1u))), pace = 1.0 / len;
    vec2 p = r * vec2(cos(a), sin(a));
    vec2 stem = vec2(along(p, reach) - wide * mix(1.25, 0.5, clamp(p.x / reach, 0.0, 1.0)), pace * clamp(p.x, 0.0, reach));
    return nearer(stem, branches(p, reach, 0.72 * wide, count, 0.60, own, salt + 2u, 0.0, pace, twigs));
}
// Every star of one size near n: the nearest line, and where its star's middle is.
void stars(vec3 n, float side, float longest, float wide, float count, bool twigs, uint salt, inout vec2 best, inout vec3 middle) {
    ivec3 home = ivec3(floor(n / side));
    for (int k = -1; k <= 1; ++k) for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        vec3 at; ivec3 key; float turned;
        if (!pointOf(home + ivec3(i, j, k), side, salt, at, key, turned)) continue;
        float size = chance(key, salt + 3u), len = longest * (0.42 + 0.58 * size * size);
        if (dot(at, n) < cos(1.1 * len)) continue;
        vec3 one, two, pole = at * turned, here = n * turned;
        frostAxes(pole.z < 0.0 ? -pole : pole, one, two);
        vec2 found = star(vec2(dot(here, one), dot(here, two)), len, wide * (0.75 + 0.5 * size), count, twigs, key, salt + 4u);
        if (found.x < best.x) { best = found; middle = at; }
    }
}
// Fine needles, lying more or less along a stream that bends over the glass, a few finer ones forking off each.
float hairs(vec3 n, float side, uint salt) {
    float best = 1.0;
    ivec3 home = ivec3(floor(n / side));
    for (int k = -1; k <= 1; ++k) for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        vec3 at; ivec3 key; float turned;
        if (!pointOf(home + ivec3(i, j, k), side, salt, at, key, turned)) continue;
        vec3 one, two, pole = at * turned, here = n * turned;
        frostAxes(pole.z < 0.0 ? -pole : pole, one, two);
        float a = 7.0 * skyNoise3(pole * 1.6 + 11.0, 271u) + 1.7 * (chance(key, salt + 3u) - 0.5), r = chance(key, salt + 4u), half_ = side * mix(0.24, 0.98, r);
        vec2 q = vec2(dot(here, one), dot(here, two));
        q = vec2(cos(a) * q.x + sin(a) * q.y, cos(a) * q.y - sin(a) * q.x);
        float bend = (chance(key, salt + 5u) - 0.5) * 0.42 / half_, curl = (chance(key, salt + 6u) - 0.5) * 0.36 / (half_ * half_);
        float x = clamp(q.x, -1.1 * half_, 1.1 * half_), slope = 2.0 * bend * x + 3.0 * curl * x * x;
        q.y -= bend * x * x + curl * x * x * x;
        q.y /= sqrt(1.0 + slope * slope);
        best = min(best, along(q + vec2(half_, 0.0), 2.0 * half_) - mix(0.0005, 0.0010, r) * (1.0 - 0.5 * abs(x) / half_));
        for (int f = 0; f < 4; ++f) {
            float some = chance(key + ivec3(0, 0, 97 * (f + 1)), salt + 7u), lean = mix(0.55, 1.05, fract(some * 13.7)), beside = (f & 1) == 0 ? 1.0 : -1.0;
            vec2 t = q - vec2(half_ * (0.42 * float(f) - 0.85 + 0.35 * some), 0.0);
            t = vec2(cos(lean) * t.x + sin(lean) * t.y * beside, cos(lean) * t.y * beside - sin(lean) * t.x);
            best = min(best, along(t, half_ * (0.16 + 0.44 * some * some)) - 0.0005 * (0.6 + 0.4 * r));
        }
    }
    return best;
}
// How far the nearest seam of the net of cells is: below nothing where seams meet, for they round into one another there.
float seams(vec3 n, float side, float round_, uint salt) {
    ivec3 home = ivec3(floor(n / side));
    vec3 own = vec3(0.0), at; ivec3 key; float turned, first = 9.0, sum = 0.0;
    for (int k = -2; k <= 2; ++k) for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        if (!pointOf(home + ivec3(i, j, k), side, salt, at, key, turned)) continue;
        float away = distance(at, n);
        if (away < first) { first = away; own = at; }
    }
    for (int k = -2; k <= 2; ++k) for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        if (!pointOf(home + ivec3(i, j, k), side, salt, at, key, turned)) continue;
        vec3 way = at - own;
        float apart = length(way);
        if (apart > 1e-3) sum += exp(-dot(0.5 * (at + own) - n, way / apart) / round_);
    }
    return -round_ * log(max(sum, 1e-9));
}
"""

FROST_COMPUTE = ("#version 460 core\nlayout(local_size_x = 8, local_size_y = 8) in;\n"
                 f"layout({FROST_FORMAT}, binding = 9) uniform writeonly image2D uFrostCrystalsOut;\n"
                 f"layout({FROST_FORMAT}, binding = 10) uniform writeonly image2D uFrostRimeOut;\n" + _MAP_GLSL + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy), size = imageSize(uFrostCrystalsOut);
    vec3 n = frostWay((vec2(texel) + 0.5) / vec2(size));
    // Nothing that grew is quite straight.
    // Nothing sways where the half sphere meets itself: what lies opposite there is the same place, and would sway the other way.
    float free_ = smoothstep(0.0, 0.25, n.z);
    vec3 sway = free_ * (vec3(rimeNoise(n, 23.0, 211u), rimeNoise(n, 23.0, 213u), rimeNoise(n, 23.0, 217u)) - 0.5);
    vec3 fine = free_ * (vec3(rimeNoise(n, 90.0, 219u), rimeNoise(n, 90.0, 221u), rimeNoise(n, 90.0, 223u)) - 0.5);
    vec3 grown = normalize(n + 0.012 * sway + 0.0022 * fine);
    vec2 best = vec2(1.0, 1.0);
    vec3 middle = n;
    stars(grown, 0.200, 0.175, 0.0016, 10.0, true, 10u, best, middle);
    stars(grown, 0.090, 0.080, 0.0010, 6.0, false, 40u, best, middle);
    stars(grown, 0.048, 0.045, 0.0008, 5.0, false, 60u, best, middle);
    vec3 one, two, off = middle - n;
    frostAxes(n, one, two);
    imageStore(uFrostCrystalsOut, texel, vec4((best.x + BRANCH_FROM) / BRANCH_RANGE, best.y,
                                              0.5 + 0.5 * vec2(dot(off, one), dot(off, two)) / MIDDLE_RANGE));
    // The mat: fibres that wind about each other at three sizes, and a grain.
    vec3 wound = n + 0.030 * sway + 0.010 * fine;
    float height = 0.0;
    for (int i = 0; i < 3; ++i) {
        float ridge = 1.0 - abs(2.0 * rimeNoise(wound, 34.0 * pow(2.15, float(i)), 231u + uint(i)) - 1.0);
        height += (0.50 - 0.13 * float(i)) * ridge * ridge;
    }
    height = height * 0.76 + 0.27 * rimeNoise(n, 330.0, 241u);
    // Its veils stream one way.
    float veil = 0.46 * rimeNoise(n + 0.12 * sway, vec3(2.6, 5.2, 3.8), 251u) + 0.32 * rimeNoise(n + 0.07 * sway, vec3(6.0, 12.5, 9.0), 253u)
               + 0.22 * rimeNoise(n + 0.03 * sway, vec3(15.0, 36.0, 25.0), 255u);
    float hair = min(min(hairs(normalize(n + 0.006 * sway), 0.044, 70u), hairs(normalize(n - 0.006 * sway), 0.031, 90u)), hairs(normalize(n + 0.004 * sway), 0.021, 110u));
    vec3 slow = free_ * (vec3(rimeNoise(n, 2.9, 261u), rimeNoise(n, 2.9, 263u), rimeNoise(n, 2.9, 265u)) - 0.5);
    float seam = seams(normalize(n + 0.24 * slow), 0.36, 0.0055, 120u);
    imageStore(uFrostRimeOut, texel, vec4(clamp(height, 0.0, 1.0), clamp((veil - 0.5) * 1.7 + 0.5, 0.0, 1.0), (hair + HAIR_FROM) / HAIR_RANGE, sqrt(clamp((seam + SEAM_FROM) / SEAM_RANGE, 0.0, 1.0))));
}
""")

#: The smaller copies, each the mean of the finest under it.
FROST_COPY_COMPUTE = ("#version 460 core\nlayout(local_size_x = 8, local_size_y = 8) in;\n"
                      + "".join(f"layout({FROST_FORMAT}, binding = {9 + i}) uniform {way} image2D {name};\n" for i, (way, name) in enumerate(
                          (("readonly", "uCrystals"), ("readonly", "uRime"), ("writeonly", "uCrystalsMid"), ("writeonly", "uRimeMid"),
                           ("writeonly", "uCrystalsFar"), ("writeonly", "uRimeFar")))) + """
void main() {
    ivec2 texel = ivec2(gl_GlobalInvocationID.xy);
    vec4 crystals = vec4(0.0), rime = vec4(0.0);
    for (int j = 0; j < 4; ++j) for (int i = 0; i < 4; ++i) {
        crystals += imageLoad(uCrystals, texel * 4 + ivec2(i, j));
        rime += imageLoad(uRime, texel * 4 + ivec2(i, j));
    }
    imageStore(uCrystalsMid, texel, crystals / 16.0);
    imageStore(uRimeMid, texel, rime / 16.0);
    if (any(greaterThanEqual(texel, imageSize(uRimeFar)))) return;
    crystals = rime = vec4(0.0);
    for (int j = 0; j < 16; ++j) for (int i = 0; i < 16; ++i) {
        crystals += imageLoad(uCrystals, texel * 16 + ivec2(i, j));
        rime += imageLoad(uRime, texel * 16 + ivec2(i, j));
    }
    imageStore(uCrystalsFar, texel, crystals / 256.0);
    imageStore(uRimeFar, texel, rime / 256.0);
}
""")

#: What the glass's block is given in a program with frost, in both stages: what the music does (how far the passage opens it, how
#: loud the highs are, how far the sparkle has run); how much of the glass is frozen in quiet and when loud, how unlike the bubbles
#: are; the side it comes from (world) and how much it sparkles; its colour.
FROST_MEMBERS = ("vec4 ice_now;", "vec4 frost_share;", "vec4 frost_side;", "vec4 frost_colour;")

FROST_GLSL = _PLACE_GLSL + "".join(f"layout(binding = {binding}) uniform sampler2D {sampler};\n" for sampler, binding in FROST_SAMPLERS.values()) + f"const float FROST_TEXELS = {MAP_SIDE / 2.52:.1f};      // the finest map's texels in a radian of glass\n" + """
// How strongly the rime takes the sun and the water's light, how bright its crystals and how thick its mat are, and the threads of light.
const float RIME_SUN = 2.1, RIME_SKY = 1.15, RIME_LINE = 1.3, RIME_THICK = 1.0, RIME_THREADS = 2.8;
// What thin rime is where no light gathers in it: the blue of the water it lets through.
const vec3 RIME_HOLLOW = vec3(0.34, 0.56, 0.74);
// The blue ice scatters, whatever the water's own colour is.
const vec3 RIME_BLUE = vec3(0.43, 1.03, 1.64), RIME_PALE = vec3(0.72, 1.03, 1.24);
// The light that gathers in it.
const vec3 RIME_CYAN = vec3(0.10, 0.74, 1.0);
float frostChance(float seed, float n) { return skyLattice2(ivec2(int(seed * 8192.0 + 0.5), int(n)), 347u); }
float seamOf(float held) { return held * held * SEAM_RANGE - SEAM_FROM; }
// A bubble's own turn of the map.
mat3 frostTurn(float seed) {
    float a = 6.2831853 * frostChance(seed, 1.0), b = 6.2831853 * frostChance(seed, 2.0), c = frostChance(seed, 3.0);
    vec4 q = vec4(sqrt(1.0 - c) * vec2(sin(a), cos(a)), sqrt(c) * vec2(sin(b), cos(b)));
    vec3 u = 2.0 * q.xyz, x = q.x * u, w = q.w * u;
    float yy = q.y * u.y, zz = q.z * u.z, yz = q.y * u.z;
    return mat3(1.0 - yy - zz, x.y + w.z, x.z - w.y, x.y - w.z, 1.0 - x.x - zz, yz + w.x, x.z + w.y, yz - w.x, 1.0 - x.x - yy);
}
// What a bubble's frost is its own in: how the map lies on it, which side it grows from, how far it has come, and whether it is
// rime or (some) clear ice in plates.
struct FrostOwn { mat3 turn; vec3 side; float cut; float salt; float plates; };
FrostOwn frostSettle(float seed) {
    FrostOwn own;
    own.turn = frostTurn(seed);
    own.salt = 40.0 * frostChance(seed, 9.0);
    vec3 lean = vec3(frostChance(seed, 4.0), frostChance(seed, 5.0), frostChance(seed, 6.0)) - 0.5;
    own.side = normalize(frost_side.xyz + 0.8 * lean);
    // From all but clear to frozen all round, whatever the music's level is; none at 0, all of it at 1.
    float level = clamp(mix(frost_share.x, frost_share.y, ice_now.x), 0.0, 1.0), unlike = frost_share.z * (frostChance(seed, 7.0) - 0.5) * 3.2 * level * (1.0 - level);
    float frozen = clamp(level + unlike, 0.0, 1.0), bare = 1.0 - frozen;
    own.cut = 1.35 - 2.80 * frozen + 0.50 * pow(bare, 8.0);       // at 0 even the farthest the uneven edge reaches is short of the glass
    own.plates = step(0.76, frostChance(seed, 8.0));
    return own;
}
// How frozen the glass is at a place (0 its edge, 1 and more well inside it), the edge uneven.
float frostReach(FrostOwn own, vec3 world) {
    float uneven = 0.65 * skyNoise3(world * 2.1 + own.salt, 301u) + 0.35 * skyNoise3(world * 5.3 + own.salt, 303u) - 0.5;
    return (dot(world, own.side) - own.cut + 0.95 * uneven) / 0.62;
}
void frostTexels(vec3 m, float level, out vec4 crystals, out vec4 rime) {
    vec2 at = frostPlace(m.z < 0.0 ? -m : m);
    if (level < 1.0) {
        crystals = textureLod(uFrostCrystals, at, 0.0);
        rime = textureLod(uFrostRime, at, 0.0);
        if (level <= 0.0) return;
        crystals = mix(crystals, textureLod(uFrostCrystalsMid, at, 0.0), level);
        rime = mix(rime, textureLod(uFrostRimeMid, at, 0.0), level);
        rime.r = clamp(0.5 + (rime.r - 0.5) * (1.0 + 0.7 * level), 0.0, 1.0);        // what a smaller copy has evened out
        return;
    }
    crystals = mix(textureLod(uFrostCrystalsMid, at, 0.0), textureLod(uFrostCrystalsFar, at, 0.0), min(level - 1.0, 1.0));
    rime = mix(textureLod(uFrostRimeMid, at, 0.0), textureLod(uFrostRimeFar, at, 0.0), min(level - 1.0, 1.0));
    rime.r = clamp(0.5 + (rime.r - 0.5) * (0.7 + level), 0.0, 1.0);
}
// The rime at a place: (how much it hides, how high it stands, the lines in it, how white it is). ``reach``: how frozen the glass is
// at it and at its star's middle, and whether that star still stands where the mat has closed round it.
vec4 frostShape(FrostOwn own, vec4 crystals, vec4 rime, vec4 reach, float foot) {
    float here = reach.x, there = reach.y;
    // A line is never thinner than the pixel it falls in: far off the crystals stay, only finer ones are gone.
    float soft = max(0.6 * foot, 0.0005), grow = max(0.62 * foot - 0.0010, 0.0);
    // A young star's arms are thin, and every arm thins out toward its tip.
    float line = crystals.r * BRANCH_RANGE - BRANCH_FROM - grow + 0.0009 * (1.0 - smoothstep(0.05, 0.45, there)), hair = rime.b * HAIR_RANGE - HAIR_FROM - 0.8 * grow;
    float star = (1.0 - smoothstep(-soft, soft, line)) * smoothstep(0.0, 0.12, 1.25 * (there - 0.06) - crystals.g) * mix(1.0, reach.z, smoothstep(0.15, 0.60, there))
               * mix(0.92, 0.42, crystals.g) * (0.55 + 0.75 * rime.r);
    // Hairs lie thick in the bright veils and few in the hollows between them.
    float far_ = smoothstep(0.0012, 0.0030, foot), veil = smoothstep(0.30, 0.68, rime.g);
    float curl = (1.0 - smoothstep(-soft, soft, hair)) * smoothstep(0.0, 0.22, here + 0.40 * (rime.g - 0.5)) * min((0.14 + 0.70 * veil) * (0.55 + 0.90 * rime.r) * reach.w, 0.95) * mix(1.0, 0.18, smoothstep(0.0, 0.0012, grow));     // where a hair is under a pixel it is the mat's
    // The mat thins out along its own fibres; where it creeps on it stands up in a brow, behind that it lies in veils and hollows.
    // Near the eye it runs out softly under the crystals that reach on; farther off its torn edge is theirs.
    float grown = here + 0.40 * (rime.g - 0.5) + mix(0.20, 0.60, far_) * (rime.r - 0.5), mat_ = smoothstep(-0.02, mix(0.52, 0.26, far_), grown);
    float brow = smoothstep(0.02, 0.16, grown) * (1.0 - smoothstep(0.16, 0.50, grown));
    star *= 0.10 + 0.90 * smoothstep(0.0, 0.40, mat_);                    // none lies loose on clear glass
    star *= 1.0 - 0.80 * far_ * smoothstep(0.20, 0.55, there);            // far off a star within the mat is a speck: the mat's fibres are what is seen
    veil = mix(veil, 0.70 + 0.30 * veil, 0.60 * far_ * smoothstep(0.10, 0.60, here));     // farther off it closes over its hollows
    float dense = clamp(0.03 + 0.12 * smoothstep(0.0, 1.0, here) + 0.26 * smoothstep(1.0, 2.2, here) + 0.80 * veil + 0.38 * brow, 0.0, 0.97) * (0.62 + 0.66 * rime.r) * RIME_THICK;
    float lines = 1.0 - (1.0 - star) * (1.0 - curl), height = max(mat_ * (0.10 + 0.45 * rime.r + 0.30 * veil + 0.20 * brow), 0.40 * mat_ * rime.r + 0.75 * lines);
    return vec4(1.0 - (1.0 - mat_ * min(dense, 1.0)) * (1.0 - lines), height, lines, clamp(0.08 + 0.80 * veil * (0.25 + 1.20 * rime.r) + mix(0.50, 0.85, far_) * brow, 0.0, 1.0));
}
// Clear ice in plates: a thin haze, the seams between them white, each plate folded a little toward its seams.
vec4 platesShape(vec4 rime, float here, float foot) {
    float held = seamOf(rime.a), seam = max(held, -0.35 * held), soft = max(foot, 0.0012), grown = smoothstep(0.0, 0.5, here + 0.4 * (rime.g - 0.5));
    float line = exp(-seam * seam / (0.0014 * 0.0014 + 0.35 * soft * soft)) * smoothstep(0.74, 1.12, rime.g + 0.48 * rime.r);
    float haze = 0.14 + 0.62 * smoothstep(0.32, 0.72, rime.g) * (0.5 + 0.6 * rime.r) + 0.14 * exp(-seam / 0.034);
    return vec4(grown * (1.0 - (1.0 - haze) * (1.0 - 0.50 * line)), 0.45 * min(seam / 0.05, 1.0) + 0.25 * rime.r + 0.3 * line, line * grown, clamp(0.15 + haze + line, 0.0, 1.0));
}
vec4 frostAt(FrostOwn own, vec3 m, float level, vec4 reach, float foot) {
    vec4 crystals, rime;
    frostTexels(m, level, crystals, rime);
    vec4 rimed = own.plates < 1.0 ? frostShape(own, crystals, rime, reach, foot) : vec4(0.0);
    return own.plates > 0.0 ? mix(rimed, platesShape(rime, reach.x, foot), own.plates) : rimed;
}
// How frozen the glass is at a place and at the middle of the star it lies in, whether that star outlasts the mat's
// closing, and how bright the hairs are here.
vec4 frostReaches(FrostOwn own, vec3 world, vec3 m, float level) {
    float here = frostReach(own, world);
    if (own.plates >= 1.0) return vec4(here, 0.0, 0.0, 0.0);
    vec4 crystals, rime;
    frostTexels(m, level, crystals, rime);
    float turned = m.z < 0.0 ? -1.0 : 1.0;
    vec3 one, two;
    frostAxes(m * turned, one, two);
    vec2 off = (crystals.ba * 2.0 - 1.0) * MIDDLE_RANGE;
    vec3 middle = normalize(m * turned + one * off.x + two * off.y);
    return vec4(here, frostReach(own, (middle * turned) * own.turn), 0.80 * smoothstep(0.60, 0.74, skyNoise3(middle * 13.0 + 21.0, 307u)),
                0.16 + 1.1 * smoothstep(0.42, 0.86, skyNoise3(m * turned * 31.0 + 9.0, 311u)));
}
// How far the net's nearest thread is (the seams of the rime's cells, on the glass's far wall).
float frostThread(vec3 m, float level) {
    vec2 at = frostPlace(m.z < 0.0 ? -m : m);
    return seamOf(level < 1.0 ? mix(textureLod(uFrostRime, at, 0.0).a, textureLod(uFrostRimeMid, at, 0.0).a, level)
                              : mix(textureLod(uFrostRimeMid, at, 0.0).a, textureLod(uFrostRimeFar, at, 0.0).a, min(level - 1.0, 1.0)));
}
// The light the glass and its ice gather on the far wall, across from where it comes in: a crescent of fine threads that meet in
// bright knots, their edges parted into colours; a few faint ones reach out of it. They wander slowly and never go out.
vec3 iceThreads(FrostOwn own, vec3 world, vec3 farNormal, vec3 toLight, vec3 sun, vec3 water, float level, float foot, float pixels) {
    float across = -dot(farNormal, toLight), falls = smoothstep(-0.30, 0.75, across) * smoothstep(24.0, 70.0, pixels);
    if (falls <= 0.0) return vec3(0.0);
    float slow = 0.06 * ice_now.z;
    vec3 wander = vec3(sin(slow * 2.1 + own.salt), sin(slow * 1.7 + 1.3 * own.salt), cos(slow * 1.9 + own.salt));
    // A lens draws its threads together where it gathers the light: the net is finer there, and pulled long toward its rim.
    vec3 axis = -(uViewToWorld * toLight), m = world - axis * dot(world, axis);
    m = own.turn * normalize(world + 1.75 * m);
    m = normalize(m + 0.35 * wander + 0.055 * sin(m.yzx * 7.0 + 2.0 * wander.zxy + own.salt) + 0.020 * sin(m.zxy * 19.0 - 3.0 * wander + own.salt));
    float wide = 1.05 * foot, coarse = min(level + 0.4, 2.0);
    vec3 part = normalize(cross(m, vec3(0.62, 0.35, 0.70))) * max(0.0030, 0.9 * wide);
    vec3 away = vec3(frostThread(normalize(m - part), coarse), frostThread(m, coarse), frostThread(normalize(m + part), coarse));
    float thin = max(0.0021, wide), some = skyNoise3(m * 3.3 + 0.5 * wander + own.salt, 341u), beads = skyNoise3(m * 15.0 + own.salt, 343u);
    float knot = smoothstep(-0.0004, -0.0040, away.g), gathers = smoothstep(0.26, 0.78, across) * smoothstep(0.24, 0.60, some + 0.16 * across);
    float strong = (0.05 + 0.40 * smoothstep(0.40, 0.75, some) + 1.05 * gathers) * (0.45 + 1.10 * beads * beads), bright = max(sun.r, max(sun.g, sun.b));
    vec3 over = max(away, vec3(0.0)), core = exp(-over * over / (thin * thin)) * min(0.0062 / thin, 1.0);
    float halo = exp(-over.g / 0.016);
    // In the water's colour along a thread, white where threads meet and where the crescent is brightest.
    vec3 cyan = mix(water / max(max(water.r, max(water.g, water.b)), 1e-3), RIME_CYAN, 0.75);
    // A fainter net crosses it, moving against it.
    vec3 other = normalize(m.yzx + vec3(0.2, -0.3, 0.1) - 0.5 * wander.zxy);
    float second = 0.5 * (frostThread(normalize(other - 0.45 * part), coarse) + frostThread(normalize(other + 0.45 * part), coarse));     // twice: the map's texels would bead it
    float faint = (exp(-second * second / (thin * thin)) + 0.10 * exp(-max(second, 0.0) / 0.016)) * smoothstep(-0.0033, 0.0, second) * min(0.0062 / thin, 1.0);
    return RIME_THREADS * falls * (strong * ((mix(cyan, vec3(1.0), 0.04 + 0.14 * gathers) * bright * 0.62 + sun * 1.9 * knot * (0.3 + 0.7 * gathers)) * core + cyan * bright * halo * (0.035 + 0.13 * gathers + 0.20 * knot))
                                   + cyan * bright * ((0.10 + 0.34 * gathers) * faint * (0.25 + smoothstep(0.66, 0.36, some)) + 0.034 * gathers * (0.4 + 1.2 * beads)));
}
// Crystals that stand out from the glass where its outline is frozen: how much of a pixel just past it they cover.
float frostStands(vec3 ray, vec3 centre, float radius, vec3 extra) {
    vec3 off = ray * dot(centre, ray) - centre;
    float away = length(off) / radius - 1.0, pixels = radius / (uPixelSize * framedPixelDepth(max(-centre.z, 0.1)));
    if (extra.y > 0.5 || away > FROST_STANDS || away < -0.02 || pixels < 30.0) return 0.0;
    float seed = fract(extra.x * 17.31);                     // the glass's own (``glassStandsAt``)
    vec3 out_ = normalize(off), world = uViewToWorld * out_;
    FrostOwn own = frostSettle(seed);
    float frozen = smoothstep(0.02, 0.50, frostReach(own, world)) * (1.0 - own.plates);
    if (frozen <= 0.0) return 0.0;
    vec3 sight = -normalize(centre), across = normalize(cross(vec3(0.0, 1.0, 0.0), sight));
    float a = atan(dot(out_, cross(sight, across)), dot(out_, across)) / 6.2831853 + 0.5, foot = 1.0 / pixels, covers = 0.0;
    // In loose clumps, a few tall ones among many low ones; near the eye a bubble's outline is all but smooth.
    float clump = smoothstep(0.40, 0.72, 0.65 * skyNoise3(world * 4.1 + own.salt, 361u) + 0.35 * skyNoise3(world * 13.0 + own.salt, 367u));
    float tall = FROST_STANDS * mix(1.0, 0.22, smoothstep(300.0, 650.0, pixels)) * frozen * (0.12 + 0.88 * clump);
    int name = int(seed * 8192.0 + 0.5);
    for (int i = 0; i < 8; ++i) {
        float count = i < 3 ? 70.0 : 190.0, cell = floor(a * count) + float(i < 3 ? i - 1 : i - 5);
        ivec2 key = ivec2(int(mod(cell, count)) + (i < 3 ? 0 : 512), name);
        float size = skyLattice2(key, 351u), high = tall * (i < 3 ? 1.0 : 0.55) * (0.06 + 0.94 * size * size * size);
        float beside = (a * count - cell - skyLattice2(key, 353u)) * 6.2831853 / count - 2.6 * (skyLattice2(key, 359u) - 0.5) * away;
        float thin = max(0.0040 * (1.0 - 0.75 * clamp(away / high, 0.0, 1.0)), 0.5 * foot);
        covers = max(covers, (1.0 - smoothstep(thin - 0.5 * foot, thin + 0.5 * foot, abs(beside))) * (1.0 - smoothstep(high - foot, high + foot, away)));
    }
    return covers;
}
// The light round a place, as rough ice takes it: broad. The picture of the surroundings holds each bubble's own glint as a hot
// point (``glint_proxies``), which printed on the rime as a soft disc.
vec3 frostSky(vec3 world, vec3 water) {
    vec3 c = textureLod(uProbe, world, max(uProbeLevels - 2.4, 0.0)).rgb;
    float most = max(c.r, max(c.g, c.b)), held = 1.25 * max(water.r, max(water.g, water.b)) + 0.02;
    return c * (min(most, held) / max(most, 1e-4));
}
float frostDulls = 0.0;          // how much of the smooth glass's own glints the rime takes: ``frostOver`` says it, Lit Glass heeds it
// The frost over the glass: over what shows through it, under the light its rim takes. The near wall's in the light, the far wall's
// through the glass. ``glow``: the rim's own light, which thick rime dims.
void frostOver(inout vec3 colour, inout float alpha, inout vec3 glow, inout vec3 spark, vec3 rayView, vec3 normalView, vec3 pointView, vec3 toLight,
               float pixels, float seed) {
    FrostOwn own = frostSettle(seed);
    float facing = clamp(dot(normalView, -rayView), 0.0, 1.0), foot = 1.0 / (max(pixels, 1.0) * mix(0.35, 1.0, facing));
    float level = clamp(0.5 * log2(max(foot * FROST_TEXELS, 1.0)) - 0.20, 0.0, 2.0);
    float reaches = mix(0.45, 1.0, glassLight);              // white takes what little light there is deep down
    vec3 sun = mix(uLightColour, vec3(1.0), 0.45 * glassPale(uLightColour)) * uLightStrength * reaches;
    vec3 water = mix(uSkyTint, uShaftColour, 0.75) * reaches, white = frost_colour.rgb;
    // The far wall's, lit from outside and seen from within it: dim, in the water's colour.
    vec3 farNormal = normalize(normalView + 2.0 * facing * rayView), world = uViewToWorld * farNormal, m = own.turn * world;
    float farLevel = min(level + 0.35, 2.0);
    vec4 reach = frostReaches(own, world, m, farLevel);
    if (max(reach.x, reach.y) > -0.4) {
        vec4 far_ = frostAt(own, m, farLevel, reach, 1.6 * foot);
        vec3 around = frostSky(world, water);
        vec3 lit = white * mix(RIME_HOLLOW, vec3(1.0), far_.w) * (around * 0.85 + water * 0.10 + sun * (0.30 * smoothstep(-0.2, 1.0, dot(farNormal, toLight)) + 0.05)) * (0.6 + 0.5 * far_.y);
        lit = mix(lit, dot(lit, vec3(0.30, 0.50, 0.20)) * RIME_BLUE, 0.85);
        colour = mix(colour, glassHaze(lit, pointView), far_.x * 0.26 * smoothstep(0.10, 0.45, facing));
    }
    colour += glassHaze(iceThreads(own, world, farNormal, toLight, sun, water, farLevel, 1.3 * foot, pixels), pointView) - glassHaze(vec3(0.0), pointView);
    // Across from the light the threads are what gathers it: the smooth glass's round glint and soft smudges there give way to them.
    frostDulls = 0.88 * smoothstep(0.05, 0.55, -dot(farNormal, toLight)) * smoothstep(24.0, 70.0, pixels);
    spark *= 1.0 - frostDulls;
    glow *= 1.0 - frostDulls * smoothstep(0.03, 0.16, facing);
    world = uViewToWorld * normalView; m = own.turn * world;
    reach = frostReaches(own, world, m, level);
    if (max(reach.x, reach.y) <= -0.4) return;
    vec4 here = frostAt(own, m, level, reach, foot);
    float step_ = max(1.1 * foot, 1.3 / FROST_TEXELS);
    vec3 one = normalize(cross(m, vec3(0.31, 0.17, 0.94))), two = cross(m, one);
    float a = frostAt(own, normalize(m + one * step_), level, reach, foot).y - here.y, b = frostAt(own, normalize(m + two * step_), level, reach, foot).y - here.y;
    vec3 slope = ((one * a + two * b) * own.turn) * uViewToWorld * (mix(0.0030, 0.020, own.plates) / step_);     // map -> world -> view
    vec3 rough = normalize(normalView - slope);
    if (dot(rough, -rayView) < 0.05) rough = normalize(rough - rayView * (0.05 + dot(rough, rayView)));
    // The sunlit side bright, the hollows in the water's own blue; thin ice lets the sun through, most of it toward the light.
    // Seen at a slant there is more of it, so it covers the outline.
    float cover = 1.0 - pow(1.0 - min(here.x, 0.995), mix(1.0, 0.55, own.plates) / max(facing, mix(0.30, 0.16, own.plates)));
    float day = 0.5 + 0.5 * dot(rough, toLight), round_ = dot(normalView, toLight), open_ = mix(0.34, 1.0, clamp(here.y * 1.15, 0.0, 1.0));
    float direct = day * day * day * smoothstep(-0.50, 0.80, round_), sky_ = 0.70 + 0.30 * smoothstep(-0.70, 0.45, round_);      // turned away from the light it falls into the water's dark
    float through = pow(clamp(dot(rayView, toLight) * 0.5 + 0.5, 0.0, 1.0), 3.0) * (0.30 + 0.70 * (1.0 - facing));
    vec3 around = frostSky(uViewToWorld * rough, water);
    vec3 body = white * mix(RIME_HOLLOW, vec3(1.0), here.w) * (sun * RIME_SUN * ((0.05 + 0.95 * direct) * open_ + 0.55 * through * (0.4 + 0.6 * here.y)) + (around * 0.85 + water * 0.22) * open_ * sky_ * RIME_SKY);
    // A crystal stands clear of the mat and takes light from every side: it is always the brighter.
    vec3 clear_ = white * (sun * (0.26 + 1.15 * smoothstep(-0.70, 0.80, round_)) + around * 0.80 + water * 0.40) * (0.70 + 0.55 * here.w) * RIME_LINE;
    body = mix(body, max(clear_, body * 1.15), here.z);
    // Ice scatters blue, whatever the water's own colour is; at the rim toward the light it burns white.
    body = mix(body, dot(body, vec3(0.30, 0.50, 0.20)) * mix(RIME_BLUE, RIME_PALE, max(0.75 * here.w, here.z)), 0.85);
    float slant = (1.0 - facing) * (1.0 - facing);
    body *= 1.0 + 0.42 * smoothstep(0.0012, 0.0032, foot) * (1.0 - own.plates);      // its hollows close with the distance, and it is whiter
    body += sun * slant * (1.1 * here.y * smoothstep(0.25, 0.95, round_) + 3.4 * (0.35 + 0.65 * here.y) * pow(max(round_, 0.0), 9.0));
    // The sun's own glint breaks up in the crystals: the smooth glass's is under them.
    float gloss = pow(max(dot(rough, normalize(toLight - rayView)), 0.0), 40.0);
    body += dot(sun, vec3(0.30, 0.50, 0.20)) * vec3(0.90, 1.0, 1.08) * gloss * (0.05 + 0.35 * here.y * here.y + 1.9 * here.z * here.y + 1.6 * own.plates);
    // Grains that catch the light, a few at a time; the highs wake more of them.
    vec2 cell = frostPlace(m.z < 0.0 ? -m : m) * FROST_TEXELS * 0.62;
    float grain = skyLattice2(ivec2(cell), 331u), own_ = skyLattice2(ivec2(cell), 337u);
    vec2 off = fract(cell) - 0.5;
    float wakes = 0.5 + 0.5 * sin(6.2831853 * (own_ * 7.0 + ice_now.z * (0.5 + own_)));
    float catches = step(0.985, grain) * exp(-dot(off, off) * 14.0) * smoothstep(0.15, 0.5, cover) * (1.0 - smoothstep(0.0, 1.0, level));
    body += (sun * 2.2 + water) * catches * frost_side.w * wakes * wakes * (0.30 + 1.4 * ice_now.y) * smoothstep(-0.6, 0.6, round_);
    body = glassHaze(body, pointView);
    float kept = (1.0 - cover) * alpha, all_ = kept + cover;
    colour = (colour * kept + body * cover) / max(all_, 1e-3);
    alpha = all_;
    float under = min(1.0 - cover, 1.0 - 0.9 * smoothstep(-0.10, 0.35, reach.x) * (1.0 - own.plates));
    glow *= mix(1.0 - 0.30 * cover, under * under * under, smoothstep(0.03, 0.16, facing));   // its rim's line stays, what lies inside it is under the rime
    // No smooth glint on rough ice, however thin: the crystals have their own. Clear plates keep most of theirs.
    float dulls = mix(max(smoothstep(-0.34, 0.06, reach.x), smoothstep(0.02, 0.45, cover)), 0.5 * cover, own.plates);
    spark *= 1.0 - dulls;
    frostDulls = 1.0 - (1.0 - frostDulls) * (1.0 - dulls);
}
"""


def _put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"the frost goes in once at: {old!r}, found {text.count(old)}")
    return text.replace(old, new)


def frosted_vertex(vertex: str) -> str:
    """A clear bubble's vertex stage where the ice is on: near the eye it stays sharp and stays there. Bare glass that near
    is softened and fades out (a blurred shell reads as a smear on the lens); rime has something to be sharp about."""
    line = "    float opacity = 1.0 - smoothstep(0.78, 1.0, share);\n"
    vertex = _put(vertex, line, "    circle = min(circle, 0.25 * EB_LENS_FADE.x * maxCircle);\n" + line)
    corner = "sceneSphereClipCorner(centre, radius + blur, corner, uProjection)"      # a shell's; a formation's crystals keep to its outline
    return _put(vertex, corner, corner.replace("radius + blur", f"radius * {1.0 + FROST_STANDS} + blur")) if corner in vertex else vertex


def frosted_glass(fragment: str) -> str:
    """A clear bubble's own fragment (a shell's or a formation's) with frost on it: its functions before the clear glass, laid
    over what shows through just before the rim's light goes on top. A shell's crystals stand out past its outline too."""
    fragment = _put(fragment, "vec4 clearGlass(vec3 rayView,", FROST_GLSL + "vec4 clearGlass(vec3 rayView,")
    covers = "    float coverage = sceneSphereCoverage(ray, relative, vSphere.w, vBlur, uPixelSize);\n"
    if covers in fragment:
        fragment = _put(fragment, covers, covers + "    coverage = max(coverage, frostStands(ray, relative, vSphere.w, vExtra));\n")
    # Lit Glass lays its rim and glints on after the shading; on beads and specks, which take no frost, it stays as it is.
    for lit in ("pixels, vExtra.x, litBlur) * coverage * vOpacity\n", "localPixels, vInfo.z, litBlur) * coverage * opacity;\n"):
        if lit in fragment:
            fragment = _put(fragment, lit, lit.replace("litBlur) * ", "litBlur) * (1.0 - frostDulls) * "))
    if "(1.0 - frostDulls) * coverage" not in fragment:
        raise ValueError("Lit Glass is held back where the glass is rimed")
    line = "    glow = glow * mix(0.6, 1.0, sqrt(glassLight)) + spark * (0.30 + 0.70 * glassLight);\n"
    return _put(fragment, line, "    frostOver(colour, alpha, glow, spark, rayView, normalView, pointView, toLight, pixels, seed);\n" + line)


__all__ = ["FROST_COMPUTE", "FROST_COPIES", "FROST_COPY_COMPUTE", "FROST_FORMAT", "FROST_IMAGES", "FROST_MEMBERS", "FROST_SAMPLERS",
           "MAP_SIDE", "frosted_glass", "frosted_vertex"]
