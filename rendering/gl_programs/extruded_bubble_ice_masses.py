"""The great masses of Extruded Bubble's ice ceiling (N6.8), drawn with mesh shaders: thick melted floes that run along one way and
overlap, a few great ones, middle ones between them, small ones last (``MASSES``).

A mass hangs from the surface. Round its middle its rim swells and shrinks in lobes (``rimAt``); its underside is a belly with broad
hollows, and comes up to the rim in a round side (``massAt``). All of that is where the mesh's corners stand, no picture of it: a body
is divided the finer the larger it stands on screen. The sheet's map asks the same functions how deep the ice is (``massesHang``).
"""
from __future__ import annotations

import math
import random

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_ice_plates import _BLOCK, _SHEET_ONLY_PLACE
from rendering.gl_programs.extruded_bubble_ice_sheet import _SHEET_PLACE_GLSL, _SHEET_SEEN_GLSL, SHEET_SPAN
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL

#: The great ones, laid by hand: the middle in the square (units), which way it runs (radians; all nearly one way: from home a
#: diagonal, near on the left and far on the right), half its length and breadth, how deep it hangs.
GREAT = ((6.0, 8.0, 0.30, 8.5, 3.6, 1.35), (23.0, 12.0, 0.18, 7.5, 3.0, 0.80), (40.0, 6.0, 0.38, 7.0, 3.3, 1.15), (12.0, 24.0, 0.22, 7.2, 2.9, 0.70),
         (31.0, 27.0, 0.34, 9.0, 3.8, 1.50), (4.0, 39.0, 0.15, 6.5, 3.1, 0.95), (21.0, 41.0, 0.30, 7.8, 3.0, 1.20), (40.0, 42.0, 0.20, 6.8, 2.8, 0.65))
#: How many middle ones overlap each great one's flanks, how many lie alone, and how many small ones trail after the middle ones.
FLANKS, ALONE, SMALLS = 2, 5, 12


def _masses() -> tuple:
    turn, laid = random.Random(20261226), list(GREAT)

    def beside(mass, along, across) -> tuple:
        """A place in the square: so far along a mass and across it (its half length and breadth)."""
        x, z, way, long_, broad, _deep = mass
        u, v = along * long_, across * broad
        return (x + u * math.cos(way) - v * math.sin(way)) % SHEET_SPAN, (z + u * math.sin(way) + v * math.cos(way)) % SHEET_SPAN

    def apart(a, b) -> float:
        return math.hypot(*((a[k] - b[k] + SHEET_SPAN / 2) % SHEET_SPAN - SHEET_SPAN / 2 for k in (0, 1)))

    middles = []
    for k, great in enumerate(GREAT):
        for flank in range(FLANKS):
            side = 1 if (k + flank) % 2 else -1
            at = beside(great, turn.uniform(0.25, 0.95) * (1 if flank else -1), side * turn.uniform(0.75, 1.10))
            middles.append((*at, great[2] + turn.uniform(-0.22, 0.22), turn.uniform(2.8, 4.8), turn.uniform(1.4, 2.2), great[5] * turn.uniform(0.35, 0.75)))
    while len(middles) < FLANKS * len(GREAT) + ALONE:
        best = max(((turn.uniform(0, SHEET_SPAN), turn.uniform(0, SHEET_SPAN)) for _ in range(60)), key=lambda p: min(apart(p, o) for o in (*GREAT, *middles)))
        middles.append((*best, turn.uniform(0.05, 0.50), turn.uniform(2.2, 3.4), turn.uniform(1.1, 1.7), turn.uniform(0.25, 0.45)))
    for k in range(SMALLS):
        middle = middles[(5 * k) % len(middles)]
        at = beside(middle, 1.15 * (1 if k % 3 else -1), turn.uniform(-0.8, 0.8))
        laid.append((*at, middle[2] + turn.uniform(-0.3, 0.3), turn.uniform(1.0, 1.9), turn.uniform(0.6, 1.0), turn.uniform(0.14, 0.30)))
    return tuple(laid[:len(GREAT)] + middles + laid[len(GREAT):])


MASSES = _masses()
#: A patch of a mass: so many squares along each side; and how many patches round and from the middle to the rim at each fineness, and
#: how long half a mass is on screen (pixels) where each ends.
PATCH = 10
LEVELS = ((4, 1), (8, 2), (16, 3), (28, 5), (44, 9))
LEVEL_ENDS = (24.0, 90.0, 300.0, 900.0)
GROUPS = 9 * len(MASSES)

MASS_GLSL = f"""
const int MASSES = {len(MASSES)};
const vec4 MASS_LIES[MASSES] = vec4[]({", ".join("vec4(%.3f, %.3f, %.4f, %.4f)" % (m[0], m[1], math.cos(m[2]), math.sin(m[2])) for m in MASSES)});
const vec3 MASS_WIDE[MASSES] = vec3[]({", ".join("vec3(%.3f, %.3f, %.3f)" % m[3:6] for m in MASSES)});
const float MASS_SPAN = {SHEET_SPAN:.1f};
""" + """
// Round lobes side by side, each to its own size (0 between them, 1 at the middle of one).
float lobes(vec2 p, uint seed) {
    ivec2 home = ivec2(floor(p));
    float best = 0.0;
    for (int j = -1; j <= 1; ++j) for (int i = -1; i <= 1; ++i) {
        ivec2 c = home + ivec2(i, j);
        vec2 off = p - vec2(c) - 0.5 - 0.36 * (vec2(skyLattice2(c, seed), skyLattice2(c, seed + 1u)) * 2.0 - 1.0);
        float wide = mix(0.62, 1.02, skyLattice2(c, seed + 2u));
        best = max(best, 1.0 - dot(off, off) / (wide * wide));
    }
    return best;
}
vec2 massOwn(int mass) { return vec2(float(mass) * 17.3, float(mass) * 7.9); }
// How far the rim lies from the middle, that way round.
float rimAt(int mass, vec2 way) {
    vec3 wide = MASS_WIDE[mass];
    float ends = (mass & 1) == 0 ? 1.0 : -1.0, broad = wide.y * (1.0 + 0.30 * ends * way.x);
    float r = pow(pow(abs(way.x) / wide.x, 2.2) + pow(abs(way.y) / broad, 2.2), -1.0 / 2.2), own = min(wide.y / 1.8, 1.0);
    vec2 q = r * way + massOwn(mass);
    r *= 1.0 + 0.75 * (skyNoise2(q * 0.24 / own, 901u) - 0.5) + 0.42 * (skyNoise2(q * 0.62 / own, 902u) - 0.5);
    q = r * way + massOwn(mass);
    return max(r + own * (0.55 * sqrt(lobes(q * 0.50 / own, 903u)) + 0.36 * sqrt(lobes(q * 1.05 / own, 906u)) + 0.15 * sqrt(lobes(q * 2.6 / own, 909u)) - 0.62), 0.3 * wide.y);
}
// How deep it hangs at a place (its own units along and across), away from the rim.
float bellyAt(int mass, vec2 p) {
    vec3 wide = MASS_WIDE[mass];
    vec2 q = p + massOwn(mass);
    float slope = 1.0 + 0.30 * ((mass % 3) == 0 ? -1.0 : 1.0) * p.x / wide.x, own = min(wide.z / 0.8, 1.0), middle = 1.0 - min(length(p / wide.xy), 1.0);
    // It has frozen and melted in layers: each lies on the last in lobes, a step of its own with a round border.
    float thick = 0.10 + 0.95 * middle + 1.0 * (skyNoise2(q * vec2(0.26, 0.42), 911u) - 0.5) + 0.34 * (sqrt(lobes(q * vec2(0.40, 0.62), 912u)) - 0.6) + 0.10 * sqrt(lobes(q * 1.1, 918u));
    float steps = 3.0 * clamp(thick, 0.0, 1.0), on = fract(steps), layer = (floor(steps) + smoothstep(0.0, 0.42, on)) / 3.0;
    float deep = wide.z * slope * (0.34 + 0.72 * mix(layer, clamp(thick, 0.0, 1.0), 0.35));
    // Hollows the water has worn, their borders hanging, and small ones between them.
    deep -= own * (0.15 * lobes(q * vec2(0.85, 1.15), 913u) + 0.05 * lobes(q * 1.8, 916u) - 0.08);
    return max(deep, 0.12 * wide.z + 0.04);
}
float sideAt(int mass, vec2 way, float rim) { return min(MASS_WIDE[mass].z * mix(0.22, 0.48, skyNoise2(rim * way * 0.8 + massOwn(mass), 921u)), 0.45 * rim); }
// A place of its underside: ``round_`` it (radians), ``out_`` from the middle (0) to the rim (1). (Along, down, across.) ``inside``: how far from the rim.
const float LEVEL_PART = 0.62;                  // so much of the way out is underside, the rest its round side
vec3 massAt(int mass, float round_, float out_, out float inside) {
    vec2 way = vec2(cos(round_), sin(round_));
    float rim = rimAt(mass, way), side = sideAt(mass, way, rim), turn = 1.5707963 * clamp((out_ - LEVEL_PART) / (1.0 - LEVEL_PART), 0.0, 1.0);
    float r = out_ < LEVEL_PART ? (rim - side) * out_ / LEVEL_PART : rim - side * (1.0 - sin(turn));
    // Its side is worn too: shallow bites that lie aslant over it.
    if (turn > 0.0) r += 0.55 * side * sin(2.0 * turn) * (sqrt(lobes((rim * way + massOwn(mass)) * 1.35 + vec2(0.9, 0.6) * turn, 923u)) - 0.6);
    inside = rim - r;
    return vec3(r * way.x, -bellyAt(mass, r * way) * cos(turn), r * way.y);
}
// How deep the masses hang at a place of the square.
float massesHang(vec2 at) {
    float deep = 0.0;
    for (int m = 0; m < MASSES; ++m) {
        vec2 off = at - MASS_LIES[m].xy;
        off -= MASS_SPAN * round(off / MASS_SPAN);
        float r = length(off);
        if (r > 1.45 * MASS_WIDE[m].x + 0.6) continue;
        vec2 p = vec2(dot(off, MASS_LIES[m].zw), dot(off, vec2(-MASS_LIES[m].w, MASS_LIES[m].z))), way = p / max(r, 1e-3);
        float rim = rimAt(m, way), side = sideAt(m, way, rim), in_ = rim - r;
        if (in_ <= 0.0) continue;
        float t = 1.0 - min(in_ / side, 1.0);
        deep = max(deep, bellyAt(m, p) * sqrt(1.0 - t * t));
    }
    return deep;
}
"""

_STAGE = "#version 460 core\n#extension GL_EXT_mesh_shader : require\n" + _BLOCK + SCENE3D_SKY_GLSL + STEADY_ROUNDS_GLSL + SRPSS_TARGET_CLIP_VERTEX_GLSL + _SHEET_ONLY_PLACE + MASS_GLSL + f"""
const ivec2 LEVEL[{len(LEVELS)}] = ivec2[]({", ".join("ivec2(%d, %d)" % level for level in LEVELS)});
const float LEVEL_END[{len(LEVEL_ENDS)}] = float[]({", ".join(map(str, LEVEL_ENDS))});
const int PATCH = {PATCH};
""" + """
vec2 toWorld(vec2 v) { return v.x * vec2(SHEET_ALONG.x, -SHEET_ALONG.y) + v.y * vec2(SHEET_ALONG.y, SHEET_ALONG.x); }
struct IceMass { vec2 at; int mass; int level; };
taskPayloadSharedEXT IceMass told;
"""

#: A workgroup a mass and a repeat of the square.
MASSES_TASK = _STAGE + """
layout(local_size_x = 1) in;
bool seen(vec3 v, float radius) {
    for (int side = 0; side < 4; ++side) {
        int r = side >> 1;
        float s = (side & 1) == 0 ? 1.0 : -1.0;
        vec4 plane = vec4(specks_u_projection[0][3] + s * specks_u_projection[0][r], specks_u_projection[1][3] + s * specks_u_projection[1][r],
                          specks_u_projection[2][3] + s * specks_u_projection[2][r], specks_u_projection[3][3] + s * specks_u_projection[3][r]);
        if (dot(plane, vec4(v, 1.0)) < -radius * length(plane.xyz)) return false;
    }
    return -v.z > -radius;
}
void main() {
    int index = int(gl_WorkGroupID.x), mass = index % MASSES, around = index / MASSES;
    vec2 off = MASS_LIES[mass].xy - sheetPlace(uEye.xz) * MASS_SPAN;
    off += MASS_SPAN * (vec2(around % 3 - 1, around / 3 - 1) - round(off / MASS_SPAN));
    vec3 wide = MASS_WIDE[mass];
    vec2 place = uEye.xz + toWorld(off);
    vec3 view = specks_u_world_to_view * (vec3(place.x, uSurfaceY - 0.5 * wide.z, place.y) - uEye);
    float reach = 1.45 * wide.x + 0.8, far = length(view), pixels = wide.x / (max(far - 0.8 * wide.x, 1.0) * specks_u_pixel);
    int level = 0;
    while (level < LEVEL_END.length() && pixels >= LEVEL_END[level]) ++level;
    told.at = place; told.mass = mass; told.level = level;
    EmitMeshTasksEXT(far < 90.0 && seen(view, reach) ? uint(LEVEL[level].x * LEVEL[level].y) : 0u, 1, 1);
}
"""

MASSES_MESH = _STAGE + f"""
layout(local_size_x = 32) in;
layout(triangles, max_vertices = {(PATCH + 1) ** 2}, max_primitives = {2 * PATCH ** 2}) out;
""" + """
layout(location = 0) out vec3 vWorld[];
layout(location = 1) out vec3 vNormal[];
layout(location = 2) out vec3 vOwn[];               // its place in the mass (along, across), how far inside the rim
layout(location = 3) flat out int vMass[];
vec3 turned(vec3 v) { vec4 lies = MASS_LIES[told.mass]; v.xz = toWorld(v.x * lies.zw + v.z * vec2(-lies.w, lies.z)); return v; }
void main() {
    ivec2 form = LEVEL[told.level], patch_ = ivec2(int(gl_WorkGroupID.x) % form.x, int(gl_WorkGroupID.x) / form.x);
    int me = int(gl_LocalInvocationIndex), side = PATCH + 1;
    SetMeshOutputsEXT(uint(side * side), uint(2 * PATCH * PATCH));
    for (int v = me; v < side * side; v += 32) {
        vec2 at = (vec2(patch_) + vec2(v % side, v / side) / float(PATCH)) / vec2(form);
        float round_ = 6.2831853 * at.x, inside, none, e = 0.6 / float(PATCH * form.y), f = 3.14 / float(PATCH * form.x);
        float out_ = clamp(at.y, 0.0, 1.0), b = min(max(out_, 0.03), 1.0 - e);
        vec3 local = massAt(told.mass, round_, out_, inside);
        // Which way it faces, from the places beside it.
        vec3 along = massAt(told.mass, round_ + f, b, none) - massAt(told.mass, round_ - f, b, none), across = massAt(told.mass, round_, b + e, none) - massAt(told.mass, round_, b - e, none);
        vec3 n = cross(across, along), world = turned(local);
        n = dot(n, n) > 1e-14 ? normalize(n) : vec3(0.0, -1.0, 0.0);
        world = vec3(told.at.x + world.x, uSurfaceY + local.y, told.at.y + world.z);
        gl_MeshVerticesEXT[v].gl_Position = srpssTargetClip(specks_u_projection * vec4(specks_u_world_to_view * (world - uEye), 1.0), u_scene_item.zw, u_target_px);
        vWorld[v] = world; vNormal[v] = turned(n); vOwn[v] = vec3(local.xz, inside); vMass[v] = told.mass;
    }
    for (int t = me; t < PATCH * PATCH; t += 32) {
        uint a = uint(t / PATCH * side + t % PATCH), up = a + uint(side);
        gl_PrimitiveTriangleIndicesEXT[2 * t] = uvec3(a, a + 1u, up);
        gl_PrimitiveTriangleIndicesEXT[2 * t + 1] = uvec3(a + 1u, up + 1u, up);
    }
}
"""

MASSES_VERTEX = "#version 460 core\n" + _BLOCK + """
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vNormal;
layout(location = 2) out vec3 vOwn;
layout(location = 3) flat out int vMass;
void main() { vWorld = uEye; vNormal = vec3(0.0); vOwn = vec3(0.0); vMass = 0; gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
"""

PLAIN = False

MASSES_FRAGMENT = "#version 460 core\nlayout(early_fragment_tests) in;\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + """
layout(binding = 4) uniform sampler2D uShafts;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in vec3 vOwn;
layout(location = 3) flat in int vMass;
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _SHEET_SEEN_GLSL + MASS_GLSL + f"const bool PLAIN = {'true' if PLAIN else 'false'};\n" + """
const vec3 TAKES = vec3(1.05, 0.40, 0.19);                    // what a unit of this ice takes out of the light
void main() {
    vec3 to_ = vWorld - uEye, ray = normalize(to_), n = vNormal / max(length(vNormal), 1e-4);
    float far = length(to_), foot = far * specks_u_pixel, under = max(uSurfaceY - vWorld.y, 0.0);
    if (dot(n, ray) > 0.0) n = normalize(n - 1.02 * dot(n, ray) * ray);
    vec3 to = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - uEye) : uSunBelow, lobe = sunward(ray, to);
    vec2 on = uLightPlace.w > 0.0 ? normalize(uLightPlace.xz - vWorld.xz + 1e-4) : normalize(uSunBelow.xz + 1e-4);
    vec3 light;
    if (PLAIN) light = vec3(0.10 + 0.55 * max(dot(n, normalize(vec3(on.x, -0.35, on.y))), 0.0) + 0.18 * max(-n.y, 0.0));
    else {
        vec4 skin = skinAt(vWorld.xz, foot);
        vec3 wet = normalize(n - 0.10 * (vec3(skin.x, 0.0, skin.y) - n * dot(n, vec3(skin.x, 0.0, skin.y)))), bent = refract(ray, wet, 1.0 / 1.14);
        // The way through: up to its top, or out of its side where that is nearer.
        float level = length(bent.xz), through = max(min(under / max(bent.y, 0.05), (vOwn.z + 0.25 * MASS_WIDE[vMass].y) / max(level, 0.05)), 0.0);
        vec3 out_ = vWorld + bent * through, seen = sunward(bent, to), day = dayOver(vWorld.xz, lobe) + 0.16 * mix(uSkyTint, vec3(1.0), 0.4), there = dayOver(out_.xz, seen) + 0.16 * mix(uSkyTint, vec3(1.0), 0.4);
        float turned = 0.5 + 0.5 * dot(wet.xz, on);
        light = 0.9 * there * exp(-TAKES * (0.45 + through));
        light += day * exp(-TAKES * (0.45 + 0.9 * under)) * (1.0 - exp(-1.2 * through)) * mix(0.08, 0.75, turned * turned);
        light += mix(uSkyTint, vec3(1.0), 0.3) * vec3(0.008, 0.050, 0.092) * exp(-0.4 * under) * (0.7 + 0.6 * turned);
        light *= 0.86 + 0.16 * ice_now.x + 0.08 * ice_now.y;
    }
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, backdrop_u_frame_size), allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / backdrop_u_frame_size, allocation, backdrop_u_shaft_content_px)).r;
    float shafts = backdrop_u_rays * (backdrop_u_ray_cut > 0.0 ? s * smoothstep(backdrop_u_ray_cut * 0.6, backdrop_u_ray_cut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
    vec3 medium = mix((0.90 - 0.55 * lobe.y) * basinMedium(ray, 0.0), basinMedium(ray, shafts), mix(0.10, 1.0, smoothstep(0.24, 0.0, ray.y)));
    if (!PLAIN) light += 0.55 * medium / uSurfaceGain * (1.0 - 0.75 * lobe.y);
    float distance_ = 6.0 * smoothstep(10.0, 46.0, far) + (far * SHEET_FAR.x + far * far * SHEET_FAR.y) * max(hazeAt(vWorld.xz, far), 1.0);
    vec3 colour = waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);
    FragColor = vec4(colour, 1.0);
    vec3 glow = max(colour - 1.2, 0.0) * 0.12;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

__all__ = ["GROUPS", "MASSES", "MASSES_FRAGMENT", "MASSES_MESH", "MASSES_TASK", "MASSES_VERTEX", "MASS_GLSL"]
