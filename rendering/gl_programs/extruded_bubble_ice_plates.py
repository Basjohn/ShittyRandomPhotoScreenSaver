"""The bodies of Extruded Bubble's ice ceiling (N6.8), drawn with mesh shaders: broken plates frozen together, and between some of
them ridges of blocks that were pushed down.

A body is what a handful of planes leave of space (``faces``: each plane's way out and how far off it stands), its edges worn round
by a small radius. All bodies of a square of the ceiling are made once (``BODIES_COMPUTE``), into one buffer that the map of the sheet,
the task and the mesh stage and the pixels read. So the mesh gives a body's outline on few triangles, and a pixel works out the same
planes for its own face, its rim and the way of the light through it.

The square repeats, and goes with the sheet (``extruded_bubble_ice_sheet``): the closed thin ice between and behind the bodies. A
device without mesh shaders draws that alone.
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_ice_sheet import _SHEET_PLACE_GLSL, _SHEET_SEEN_GLSL, SHEET_SPAN
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_sky import SCENE3D_SKY_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import STEADY_ROUNDS_GLSL

#: The plates along the square, the blocks each has beside it at most, the planes of one body.
CELLS, BLOCKS, FACES = 13, 16, 22
#: Of a plate: its sides, its underside; the rest chip its lower edge.
SIDES = 8
#: What a body is in the buffer: where it hangs (x and z in the square, its middle's height over the water's surface, its reach; 0:
#: none), its turn (a quaternion), its half widths and how round its edges are worn, its planes.
STRIDE = 3 + FACES
BODY_COUNT = CELLS * CELLS * (1 + BLOCKS)
BODIES = "ice_bodies"
BODIES_BYTES = BODY_COUNT * STRIDE * 16
BODIES_BINDING = 20
#: Each fineness: sides one workgroup draws, rings, the workgroups that share a body, a wedge each; and how large on screen (the
#: body's reach, pixels) each ends.
LEVELS = ((8, 4, 1), (14, 6, 1), (16, 8, 2), (16, 8, 5), (16, 8, 12))
LEVEL_ENDS = (9.0, 30.0, 90.0, 260.0)
BLOCK_LEVEL = 2
MAX_VERTICES = max(1 + (s + 1) * r for s, r, _p in LEVELS)
MAX_TRIANGLES = max(s * (2 * r - 1) for s, r, _p in LEVELS)
#: The cells drawn, across and deep, and how far before the eye their middle lies (cells).
ACROSS, DEEP, AHEAD = 25, 19, 8.0
GROUPS = ACROSS * DEEP
if 1 + BLOCKS > 32 or max(p for _s, _r, p in LEVELS) + BLOCKS * LEVELS[BLOCK_LEVEL][2] > 64:
    raise ValueError("a cell's bodies are more than its task sends")

_SHAPE = f"""
const int CELLS = {CELLS}, BLOCKS = {BLOCKS}, FACES = {FACES}, SIDES = {SIDES}, STRIDE = {STRIDE};
const float SPAN = {SHEET_SPAN:.1f};
"""

BODIES_COMPUTE = "#version 460 core\nlayout(local_size_x = 1) in;\nlayout(std430, binding = 11) writeonly buffer EbIceBodies { vec4 ice_body[]; };\n" \
    "layout(std140, binding = 0) uniform BodyWork { uvec4 u_srpss_compute; };\n" + _SHAPE + SCENE3D_SKY_GLSL + """
const float CELL = SPAN / float(CELLS);
ivec2 round_(ivec2 c) { return ((c % CELLS) + CELLS) % CELLS; }
float own(ivec2 c, uint what) { return skyLattice2(round_(c), what); }
float ownAt(ivec2 c, int k, uint what) { ivec2 r = round_(c); return skyLattice2(ivec2(r.x + CELLS * r.y, k), what); }
float pairOf(ivec2 a, ivec2 b, uint what) { ivec2 p = round_(a), q = round_(b); int i = p.x + CELLS * p.y, j = q.x + CELLS * q.y; return skyLattice2(ivec2(min(i, j), max(i, j)), what); }
vec2 middle(ivec2 c) { return (vec2(c) + 0.5 + 0.28 * (vec2(own(c, 811u), own(c, 812u)) * 2.0 - 1.0)) * CELL; }
bool there(ivec2 c) { return own(c, 815u) > 0.44; }
float weight(ivec2 c) { return 2.2 * own(c, 813u); }
// How deep a plate goes: broad thick places and thin ones, and each its own.
float depth(ivec2 c) {
    vec2 m = middle(c) / SPAN * 6.2831853;
    float broad = 0.5 + 0.25 * sin(m.x + 2.0 * m.y + 0.7) + 0.25 * sin(2.0 * m.x - m.y + 2.1), a = own(c, 814u);
    return 0.10 + 0.30 * broad * broad + 0.62 * a * a * a;
}
vec4 face(vec3 n, vec3 through) { n = normalize(n); return vec4(n, dot(n, through)); }
void put(int body, vec4 at, vec4 turn, vec4 half_, vec4 faces[FACES]) {
    ice_body[body * STRIDE] = at; ice_body[body * STRIDE + 1] = turn; ice_body[body * STRIDE + 2] = half_;
    for (int k = 0; k < FACES; ++k) ice_body[body * STRIDE + 3 + k] = faces[k];
}
vec4 quat(vec3 axis, float angle) { return vec4(axis * sin(0.5 * angle), cos(0.5 * angle)); }
vec4 mul(vec4 a, vec4 b) { return vec4(a.w * b.xyz + b.w * a.xyz + cross(a.xyz, b.xyz), a.w * b.w - dot(a.xyz, b.xyz)); }
void main() {
    int cell = int(gl_WorkGroupID.x);
    ivec2 me = ivec2(cell % CELLS, cell / CELLS);
    // The borders with the plates round it, the nearest: which way each lies and how far off.
    vec2 at = middle(me);
    if (!there(me)) { for (int k = 0; k <= BLOCKS; ++k) ice_body[(cell * (1 + BLOCKS) + k) * STRIDE] = vec4(0.0); return; }
    ivec2 who[SIDES]; vec3 border[SIDES];
    for (int k = 0; k < SIDES; ++k) border[k] = vec3(1.0, 0.0, 1e6);
    for (int j = -4; j <= 4; ++j) for (int i = -4; i <= 4; ++i) {
        ivec2 c = me + ivec2(i, j);
        if ((i == 0 && j == 0) || !there(c)) continue;
        vec2 off = middle(round_(c)) + vec2(c - round_(c)) * CELL - at;
        float far = length(off), d = 0.5 * far + 0.5 * (weight(me) - weight(c)) / far;
        for (int k = 0; k < SIDES; ++k) if (d < border[k].z) {
            for (int m = SIDES - 1; m > k; --m) { border[m] = border[m - 1]; who[m] = who[m - 1]; }
            border[k] = vec3(off / far, d); who[k] = c;
            break;
        }
    }
    float deep = depth(me), up = -0.5 * deep;
    vec4 faces[FACES];
    for (int k = 0; k < SIDES; ++k) {
        // Frozen together with hardly a seam, or with a crack between them, unlike in width.
        float p = pairOf(me, who[k], 821u), gap = p < 0.45 ? -0.03 : mix(0.02, 0.24, pow((p - 0.45) / 0.55, 3.0));
        float leans = mix(0.10, 0.75, ownAt(me, k, 823u));
        faces[k] = face(vec3(border[k].xy * cos(leans), -sin(leans)).xzy, vec3(border[k].xy * (border[k].z - gap), -up).xzy);
    }
    float turn = 6.2831853 * own(me, 831u), tilt = mix(0.01, 0.13, own(me, 832u));
    faces[SIDES] = face(vec3(tilt * cos(turn), -1.0, tilt * sin(turn)), vec3(0.0, -deep - up, 0.0));
    faces[SIDES + 1] = vec4(0.0, 1.0, 0.0, 0.03 - up);
    // Its lower edge is chipped: each chip a plane laid across a piece of it.
    float reach = 0.0;
    for (int k = SIDES + 2; k < FACES; ++k) {
        float round_ = 6.2831853 * (float(k) + 0.8 * ownAt(me, k, 833u)) / float(FACES - SIDES - 2), far = 1e6;
        vec2 way = vec2(cos(round_), sin(round_)), lies = way;
        for (int m = 0; m < SIDES; ++m) {
            float along = dot(faces[m].xz, way);
            if (along > 0.05) { float t = (faces[m].w - faces[m].y * (-deep - up)) / along; if (t < far) { far = t; lies = normalize(faces[m].xz); } }
        }
        float aside = 0.7 * (ownAt(me, k, 834u) - 0.5), leans = mix(0.45, 1.25, ownAt(me, k, 835u)), a = ownAt(me, k, 836u);
        lies = mat2(cos(aside), sin(aside), -sin(aside), cos(aside)) * lies;
        vec4 chip = face(vec3(lies * cos(leans), -sin(leans)).xzy, vec3(way * far, -deep - up).xzy);
        chip.w -= deep * mix(0.05, 0.60, a * a);
        faces[k] = chip;
        reach = max(reach, far);
    }
    int first = cell * (1 + BLOCKS);
    put(first, vec4(at, up, reach + 0.4).xzyw, vec4(0.0, 0.0, 0.0, 1.0), vec4(0.6 * reach, 0.5 * deep, 0.6 * reach, 0.016), faces);
    ice_body[first * STRIDE] = vec4(0.0);                    // the masses are bodies of another make
    // Along a border where the ice was pressed blocks were pushed down between the plates.
    int pressed[2], count = 0;
    for (int k = 0; k < SIDES && count < 2; ++k) {
        ivec2 a = me, b = round_(who[k]);
        if (a.x + CELLS * a.y < b.x + CELLS * b.y && pairOf(me, who[k], 841u) > 0.95) pressed[count++] = k;
    }
    for (int i = 0; i < BLOCKS; ++i) {
        vec4 none[FACES];
        for (int k = 0; k < FACES; ++k) none[k] = vec4(0.0, 1.0, 0.0, 0.0);
        int body = first + 1 + i;
        float low = -1e6, high = 1e6;
        int side = count > 0 ? pressed[i % count] : 0;
        vec2 out_ = border[side].xy, along = vec2(-out_.y, out_.x);
        for (int m = 0; m < SIDES; ++m) if (m != side) {
            float g = dot(along, border[m].xy), room = border[m].z - dot(out_, border[m].xy) * border[side].z;
            if (g > 1e-3) high = min(high, room / g); else if (g < -1e-3) low = max(low, room / g); else if (room < 0.0) high = -1e6;
        }
        if (count == 0 || high - low < 0.5 || i > 8) { put(body, vec4(0.0), vec4(0.0, 0.0, 0.0, 1.0), vec4(1.0), none); continue; }
        float r = ownAt(me, i, 851u), size = mix(0.12, 1.05, r * r * r), n = float(BLOCKS / count);
        vec2 place = at + out_ * (border[side].z + (0.30 + 0.5 * size) * (ownAt(me, i, 852u) - 0.5)) + along * mix(low, high, clamp((float(i / count) + 0.5 + 0.9 * (ownAt(me, i, 853u) - 0.5)) / n, 0.0, 1.0));
        vec3 halfs = size * vec3(1.0, mix(0.20, 0.48, ownAt(me, i, 854u)), mix(0.55, 0.95, ownAt(me, i, 855u)));
        float yaw = 6.2831853 * ownAt(me, i, 856u), roll = 6.2831853 * ownAt(me, i, 857u), tips = mix(0.08, 0.80, ownAt(me, i, 858u));
        vec4 turned = mul(quat(vec3(cos(roll), 0.0, sin(roll)), tips), quat(vec3(0.0, 1.0, 0.0), yaw));
        float down = -0.35 * size * mix(0.2, 1.0, ownAt(me, i, 859u));
        for (int k = 0; k < FACES; ++k) {
            vec3 jit = vec3(ownAt(me, i * 32 + k, 861u), ownAt(me, i * 32 + k, 862u), ownAt(me, i * 32 + k, 863u)) - 0.5;
            float a = ownAt(me, i * 32 + k, 864u);
            vec3 way; float cut;
            if (k < 6) { way = vec3(k / 2 == 0, k / 2 == 1, k / 2 == 2) * (k % 2 == 0 ? 1.0 : -1.0) + 0.42 * jit * vec3(1.0, 0.6, 1.0); cut = mix(0.80, 1.0, a); }
            else {
                // Corners and edges knocked off, some a little and some deep.
                vec3 corner = k < 14 ? vec3((k & 1) * 2 - 1, (k & 2) - 1, ((k & 4) >> 1) - 1) : (k & 1) == 0 ? vec3((k & 2) - 1, ((k & 4) >> 1) - 1, 0.0) : vec3(0.0, (k & 2) - 1, ((k & 4) >> 1) - 1);
                way = normalize(corner / halfs + 1.1 * jit * length(1.0 / halfs)); cut = mix(0.52, 0.95, sqrt(a));
            }
            way = normalize(way);
            none[k] = vec4(way, cut * (k < 6 ? abs(dot(way, halfs * vec3(k / 2 == 0, k / 2 == 1, k / 2 == 2))) : dot(abs(way), halfs)));
        }
        bool clear = massesHang(place) + massesHang(place + vec2(0.7, 0.0)) + massesHang(place - vec2(0.7, 0.0)) + massesHang(place + vec2(0.0, 0.7)) + massesHang(place - vec2(0.0, 0.7)) <= 0.0;
        put(body, clear ? vec4(place.x, down, place.y, 1.1 * length(halfs)) : vec4(0.0), turned, vec4(halfs, 0.035 * size), none);
    }
}
"""

#: The same planes for every stage that reads a body.
_READ = "layout(std430, binding = %d) readonly buffer EbIceBodies { vec4 ice_body[]; };\n" % BODIES_BINDING + _SHAPE + """
vec3 turnedBy(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
vec4 back(vec4 q) { return vec4(-q.xyz, q.w); }
"""
#: How deep the ice hangs at a place of the square (the map's own look at the bodies: plates alone).
BODIES_DEPTH_GLSL = "layout(std430, binding = 11) readonly buffer EbIceBodies { vec4 ice_body[]; };\n" + f"const int CELLS = {CELLS}, BLOCKS = {BLOCKS}, FACES = {FACES}, STRIDE = {STRIDE};\n" + """
float platesHang(vec2 at) {
    ivec2 home = ivec2(floor(at / SPAN * float(CELLS)));
    float deep = 0.0;
    for (int j = -2; j <= 2; ++j) for (int i = -2; i <= 2; ++i) {
        ivec2 c = home + ivec2(i, j), r = ((c % CELLS) + CELLS) % CELLS;
        int first = (r.x + CELLS * r.y) * (1 + BLOCKS) * STRIDE;
        vec4 lies = ice_body[first];
        vec2 off = at - lies.xz - vec2(c - r) * SPAN / float(CELLS);
        if (dot(off, off) > lies.w * lies.w) continue;
        float low = -1e6;
        for (int k = 0; k < FACES; ++k) { vec4 f = ice_body[first + 3 + k]; low = max(low, (dot(f.xz, off) - f.w) / max(-f.y, 1e-3)); }
        deep = max(deep, -(low + lies.y));
    }
    return deep;
}
"""

_BLOCK = """
layout(std140, binding = 14) uniform EbIcePlates {
    mat4 specks_u_projection;
    mat3 specks_u_world_to_view;
    vec3 specks_u_eye;
    float specks_u_pixel;
    vec3 backdrop_u_world_center;
    vec4 backdrop_u_light_place;
    vec3 backdrop_u_sun_below;
    vec3 backdrop_u_deep;
    vec3 backdrop_u_water;
    vec3 backdrop_u_sky_tint;
    vec3 backdrop_u_shaft_colour;
    vec3 backdrop_u_absorb;
    float backdrop_u_shaft_white;
    float backdrop_u_glow;
    float backdrop_u_light_strength;
    float backdrop_u_surface_y;
    float backdrop_u_surface_gain;
    float backdrop_u_surface_sky;
    vec2 backdrop_u_surface_travel;
    float backdrop_u_rays;
    float backdrop_u_ray_cut;
    vec2 backdrop_u_frame_size;
    vec2 backdrop_u_shaft_content_px;
    vec4 ice_now;
    vec4 ice_drift;
    vec4 ice_sheet;
    vec4 ice_sheet_way;
    vec2 u_target_px;
    vec4 u_scene_item;
};
#define uEye specks_u_eye
#define uWorldCenter backdrop_u_world_center
#define uLightPlace backdrop_u_light_place
#define uSunBelow backdrop_u_sun_below
#define uDeep backdrop_u_deep
#define uWater backdrop_u_water
#define uSkyTint backdrop_u_sky_tint
#define uAbsorb backdrop_u_absorb
#define uShaftColour backdrop_u_shaft_colour
#define uShaftWhite backdrop_u_shaft_white
#define uGlow backdrop_u_glow
#define uLightStrength backdrop_u_light_strength
#define uSurfaceY backdrop_u_surface_y
#define uSurfaceGain backdrop_u_surface_gain
#define uSurfaceSky backdrop_u_surface_sky
#define uSurfaceTravel backdrop_u_surface_travel
"""
_SHEET_ONLY_PLACE = _SHEET_PLACE_GLSL[_SHEET_PLACE_GLSL.index("const float SHEET_SPAN"):_SHEET_PLACE_GLSL.index("vec4 sheetAt(")]

_TASK_TO_MESH = """
struct IceTile { vec2 shift; uint part[64]; };
taskPayloadSharedEXT IceTile tile;
"""
_FORM = f"""
const ivec3 LEVEL[{len(LEVELS)}] = ivec3[]({", ".join("ivec3(%d, %d, %d)" % level for level in LEVELS)});
const float LEVEL_END[{len(LEVEL_ENDS)}] = float[]({", ".join(map(str, LEVEL_ENDS))});
const int BLOCK_LEVEL = {BLOCK_LEVEL}, ACROSS = {ACROSS}, DEEP_CELLS = {DEEP};
const float AHEAD = {AHEAD};
""" + """
vec2 toWorld(vec2 v) { return v.x * vec2(SHEET_ALONG.x, -SHEET_ALONG.y) + v.y * vec2(SHEET_ALONG.y, SHEET_ALONG.x); }
"""
_STAGE = _BLOCK + _READ + SCENE3D_SKY_GLSL + STEADY_ROUNDS_GLSL + SRPSS_TARGET_CLIP_VERTEX_GLSL + _SHEET_ONLY_PLACE + _FORM
_MESH_HEAD = "#version 460 core\n#extension GL_EXT_mesh_shader : require\n" + _STAGE + _TASK_TO_MESH

#: A workgroup a cell: its plate and its blocks, those in view, each at the fineness its size on screen asks for; the nearest cells first.
PLATES_TASK = _MESH_HEAD + f"\nlayout(local_size_x = {1 + BLOCKS}) in;\n" + """
shared uint kept;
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
    int me = int(gl_LocalInvocationIndex);
    if (me == 0) kept = 0u;
    barrier();
    // Where the eye stands in the square, and the cells before it, the nearest first.
    vec2 eye = sheetPlace(uEye.xz) * SPAN;
    vec3 look = -vec3(specks_u_world_to_view[0][2], specks_u_world_to_view[1][2], specks_u_world_to_view[2][2]);
    vec2 ahead = vec2(dot(look.xz, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(look.xz, vec2(SHEET_ALONG.y, SHEET_ALONG.x))) + vec2(1e-5, 0.0);
    ahead /= length(ahead);
    float cellWide = SPAN / float(CELLS);
    ivec2 home = ivec2(floor(eye / cellWide + AHEAD * ahead));
    int index = int(gl_WorkGroupID.x), along = index / ACROSS - DEEP_CELLS / 2, side = index % ACROSS;
    side = (side & 1) == 0 ? side / 2 : -(side + 1) / 2;                    // from the middle out
    ivec2 cell = home + (abs(ahead.x) > abs(ahead.y) ? ivec2(ahead.x > 0.0 ? along : -along, side) : ivec2(side, ahead.y > 0.0 ? along : -along));
    ivec2 r = ((cell % CELLS) + CELLS) % CELLS;
    vec2 shift = vec2(cell - r) * cellWide - eye;
    if (me == 0) tile.shift = shift;
    int body = (r.x + CELLS * r.y) * (1 + BLOCKS) + me;
    vec4 at = ice_body[body * STRIDE];
    if (at.w > 0.0) {
        vec2 place = uEye.xz + toWorld(at.xz + shift);
        vec3 view = specks_u_world_to_view * (vec3(place.x, uSurfaceY + at.y, place.y) - uEye);
        float pixels = at.w / (max(-view.z - at.w, 0.4) * specks_u_pixel);
        if (seen(view, at.w) && pixels > 1.5) {
            int level = 0;
            while (level < LEVEL_END.length() && pixels >= LEVEL_END[level]) ++level;
            if (me > 0) level = min(level, BLOCK_LEVEL);
            uint parts = uint(LEVEL[level].z), first = atomicAdd(kept, parts);
            for (uint k = 0u; k < parts; ++k) if (first + k < 64u) tile.part[first + k] = uint(body) | uint(level) << 16 | k << 24;
        }
    }
    barrier();
    EmitMeshTasksEXT(min(kept, 64u), 1, 1);
}
"""

PLATES_MESH = _MESH_HEAD + f"""
layout(local_size_x = 32) in;
layout(triangles, max_vertices = {MAX_VERTICES}, max_primitives = {MAX_TRIANGLES}) out;
""" + """
layout(location = 0) out vec3 vWorld[];
layout(location = 1) out vec3 vLocal[];
layout(location = 2) flat out int vBody[];
// How far a body's broken edge is chipped out of its planes at a place: bays and teeth, by hand's breadths and by fingers.
vec3 chipped(vec3 p, int body, float large) {
    vec2 q = p.xz * 1.9 + float(body % 97) * 3.1 + 0.6 * p.y, r = p.zx * 5.3 + float(body % 89) * 1.7 + 2.0 * p.y;
    vec2 a = vec2(skyNoise2(q, 991u), skyNoise2(q + 31.0, 992u)) - 0.5, b = vec2(skyNoise2(r, 993u), skyNoise2(r + 17.0, 994u)) - 0.5;
    return large * vec3(0.42 * a + 0.17 * b, 0.0).xzy;
}
// How far a body reaches from its middle along a way: to the first plane, less what its worn edges have lost.
float reaches(int first, vec3 way, float worn, vec3 off) {
    float far = 1e6;
    for (int k = 0; k < FACES; ++k) { vec4 f = ice_body[first + 3 + k]; float along = dot(f.xyz, way); f.w -= dot(f.xyz, off); if (along > 1e-4) far = min(far, max(f.w, 0.02) / along); }
    for (int step_ = 0; step_ < 3; ++step_) {
        float sum = 0.0, rise = 0.0;
        for (int k = 0; k < FACES; ++k) { vec4 f = ice_body[first + 3 + k]; f.w = max(f.w - dot(f.xyz, off), 0.02); float along = dot(f.xyz, way), e = exp(min((far * along - f.w) / worn, 20.0)); sum += e; rise += along * e; }
        far -= worn * log(max(sum, 1e-6)) * sum / max(rise, 1e-4);
    }
    return far;
}
void main() {
    uint told = tile.part[gl_WorkGroupID.x];
    int body = int(told & 0xffffu), part = int(told >> 24), first = body * STRIDE, me = int(gl_LocalInvocationIndex);
    ivec3 form = LEVEL[int(told >> 16 & 0xffu)];
    int each = form.x + 1, vertices = 1 + each * form.y, triangles = form.x * (2 * form.y - 1);
    vec4 at = ice_body[first], turn = ice_body[first + 1], half_ = ice_body[first + 2];
    bool plate = body % (1 + BLOCKS) == 0;
    SetMeshOutputsEXT(uint(vertices), uint(triangles));
    for (int v = me; v < vertices; v += 32) {
        int ring = v == 0 ? 0 : 1 + (v - 1) / each, side = v == 0 ? 0 : (v - 1) % each + part * form.x;
        float down = float(ring) / float(form.y), round_ = 6.2831853 * (float(side) + 0.5 * float(ring & 1)) / float(form.x * form.z);
        // A plate's top is never seen: its rings end above its sides. They crowd where its lower edge is.
        down = plate ? 1.95 * (down + 0.10 * sin(6.2831853 * down)) : 3.14159265 * down;
        vec3 way = vec3(sin(down) * cos(round_), -cos(down), sin(down) * sin(round_)) * half_.xyz;
        way /= length(way);
        vec3 local = way * reaches(first, way, half_.w, vec3(0.0));
        local = way * reaches(first, way, half_.w, chipped(local, body, plate ? 1.0 : half_.x));
        vec3 world = turnedBy(turn, local) + vec3(at.x, uSurfaceY + at.y, at.z);
        world.xz = uEye.xz + toWorld(world.xz + tile.shift);
        world.y = min(world.y, uSurfaceY);
        gl_MeshVerticesEXT[v].gl_Position = srpssTargetClip(specks_u_projection * vec4(specks_u_world_to_view * (world - uEye), 1.0), u_scene_item.zw, u_target_px);
        vWorld[v] = world; vLocal[v] = local; vBody[v] = body;
    }
    for (int t = me; t < triangles; t += 32) {
        ivec3 corner;
        if (t < form.x) corner = ivec3(0, 1 + t, 2 + t);
        else {
            int i = t - form.x, start = 1 + (i / (2 * form.x)) * each, side = (i % (2 * form.x)) >> 1;
            corner = (i & 1) == 0 ? ivec3(start + side, start + each + side, start + side + 1) : ivec3(start + side + 1, start + each + side, start + each + side + 1);
        }
        gl_PrimitiveTriangleIndicesEXT[t] = uvec3(corner);
    }
}
"""

#: Without mesh shaders nothing is drawn: the sheet behind is whole.
PLATES_VERTEX = "#version 460 core\n" + _BLOCK + "layout(std430, binding = %d) readonly buffer EbIceBodies { vec4 ice_body[]; };\n" % BODIES_BINDING + """
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vLocal;
layout(location = 2) flat out int vBody;
void main() { vWorld = uEye; vLocal = ice_body[0].xyz; vBody = 0; gl_Position = vec4(2.0, 2.0, 2.0, 1.0); }
"""

PLATES_FRAGMENT = "#version 460 core\nlayout(early_fragment_tests) in;\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + _READ + """
layout(binding = 4) uniform sampler2D uShafts;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vLocal;
layout(location = 2) flat in int vBody;
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + _SHEET_PLACE_GLSL + ICE_BODY_GLSL + _SHEET_SEEN_GLSL + """
vec2 toWorld(vec2 v) { return v.x * vec2(SHEET_ALONG.x, -SHEET_ALONG.y) + v.y * vec2(SHEET_ALONG.y, SHEET_ALONG.x); }
vec2 toMap(vec2 v) { return vec2(dot(v, vec2(SHEET_ALONG.x, -SHEET_ALONG.y)), dot(v, vec2(SHEET_ALONG.y, SHEET_ALONG.x))); }
vec3 outOf(vec4 turn, vec3 v) { v = turnedBy(turn, v); return vec3(toWorld(v.xz), v.y).xzy; }
vec3 into(vec4 turn, vec3 v) { return turnedBy(back(turn), vec3(toMap(v.xz), v.y).xzy); }
// How far a body's broken edge is chipped out of its planes at a place: bays and teeth, by hand's breadths and by fingers.
vec3 chipped(vec3 p, int body, float large) {
    vec2 q = p.xz * 1.9 + float(body % 97) * 3.1 + 0.6 * p.y, r = p.zx * 5.3 + float(body % 89) * 1.7 + 2.0 * p.y;
    vec2 a = vec2(skyNoise2(q, 991u), skyNoise2(q + 31.0, 992u)) - 0.5, b = vec2(skyNoise2(r, 993u), skyNoise2(r + 17.0, 994u)) - 0.5;
    return large * vec3(0.42 * a + 0.17 * b, 0.0).xzy;
}
const vec3 TAKES = vec3(1.25, 0.46, 0.22);                    // what a unit of this ice takes out of the light
void main() {
    int first = vBody * STRIDE;
    vec4 turn = ice_body[first + 1], half_ = ice_body[first + 2];
    vec3 to_ = vWorld - uEye, ray = normalize(to_), p = vLocal;
    float far = length(to_), foot = far * specks_u_pixel;
    // The face it is on, worn into the next; and how near the edge between them is.
    float worn = max(half_.w, 0.7 * foot), one = -1e6, two = -1e6;
    vec3 cut = p + chipped(p, vBody, vBody % (1 + BLOCKS) == 0 ? 1.0 : half_.x);
    vec3 n = vec3(0.0), n1 = vec3(0.0), n2 = vec3(0.0);
    for (int k = 0; k < FACES; ++k) {
        vec4 f = ice_body[first + 3 + k];
        float d = dot(cut, f.xyz) - f.w, e = exp(clamp(d / worn, -30.0, 8.0));
        n += f.xyz * e;
        if (d > one) { two = one; n2 = n1; one = d; n1 = f.xyz; } else if (d > two) { two = d; n2 = f.xyz; }
    }
    n = outOf(turn, normalize(n));
    // Its skin: shallow scallops the melting water left.
    vec2 on = uLightPlace.w > 0.0 ? normalize(uLightPlace.xz - vWorld.xz + 1e-4) : normalize(uSunBelow.xz + 1e-4);
    vec2 lay = abs(n.y) > 0.45 ? vWorld.xz : abs(n.x) > abs(n.z) ? vWorld.zy : vWorld.xy;
    vec4 skin = skinAt(lay, foot), rough = skinAt(lay * 2.6 + 3.0, 2.6 * foot);
    float level = smoothstep(0.80, 0.97, abs(n.y));        // the broken sides are rough, the undersides worn smooth
    skin.xy = mix(1.5 * rough.xy + 0.5 * skin.xy, skin.xy, level);
    vec3 rises = abs(n.y) > 0.45 ? vec3(skin.x, 0.0, skin.y) : abs(n.x) > abs(n.z) ? vec3(0.0, skin.y, skin.x) : vec3(skin.xy, 0.0);
    float cups = mix(0.30, mix(0.06, 0.20, smoothstep(0.35, 0.65, iceNoise(vWorld.xz, 0.5, 965u))), level);
    vec3 wet = normalize(n - cups * (rises - n * dot(n, rises)));
    // The sight goes in and through to the far side: how long that is, and what is seen there.
    vec3 bent = refract(ray, wet, 1.0 / 1.14), along = into(turn, bent);
    float through = 1e6; vec3 leaves = vec3(0.0, 1.0, 0.0);
    for (int k = 0; k < FACES; ++k) {
        vec4 f = ice_body[first + 3 + k];
        float g = dot(along, f.xyz);
        if (g > 1e-3) { float t = max(f.w - dot(p, f.xyz), 0.0) / g; if (t < through) { through = t; leaves = f.xyz; } }
    }
    float up = max(uSurfaceY - vWorld.y, 0.0) / max(bent.y, 1e-3);
    bool above = up < through;
    if (above) through = up;
    leaves = outOf(turn, leaves);
    vec3 out_ = vWorld + bent * through, to = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - uEye) : uSunBelow, lobe = sunward(ray, to), seen = sunward(bent, to);
    float under = uSurfaceY - vWorld.y, own = skyLattice2(ivec2(vBody, 7), 971u);
    vec3 day = dayOver(vWorld.xz, lobe) + 0.16 * mix(uSkyTint, vec3(1.0), 0.4), there = dayOver(out_.xz, seen) + 0.16 * mix(uSkyTint, vec3(1.0), 0.4);
    // Through its top comes the day, through a side the light of the thin ice beside it, or the water.
    float faces = 0.5 + 0.5 * dot(leaves.xz, on), snow = mix(0.24, 1.0, own * own);
    vec3 light = (above ? there * snow * 0.85 : there * mix(0.42, 0.90, faces)) * exp(-TAKES * (0.55 + through)) * 1.4;
    // And what has spread in it: more the thinner it is over the place, and on the side of the sun.
    float turned = 0.5 + 0.5 * dot(wet.xz, on);
    light += day * exp(-TAKES * (0.45 + 1.4 * under)) * (1.0 - exp(-1.6 * through)) * mix(0.09, 0.75, turned * turned) * mix(0.6, 1.1, own);
    // Never darker than the water: a deep blue comes through everywhere.
    light += mix(uSkyTint, vec3(1.0), 0.3) * vec3(0.008, 0.050, 0.092) * exp(-0.5 * under) * (0.7 + 0.6 * turned);
    // Its edges: a hard bright line, lit from behind, broken here and there.
    float sharp = smoothstep(0.10, 0.55, 1.0 - dot(n1, n2)), wide = max(1.15 * foot, 0.006), rim = exp(-(one - two) * (one - two) / (wide * wide)) * sharp * mix(0.15, 1.0, smoothstep(0.85, 0.96, max(-n1.y, -n2.y)));
    float broken = smoothstep(0.25, 0.50, iceNoise(vWorld.xz + 0.7 * vWorld.y, 1.5, 966u)), sunny = 0.5 + 0.5 * dot(normalize(outOf(turn, n1 + n2)).xz, on);
    light += (day + 0.4) * vec3(0.66, 0.95, 1.0) * 1.7 * rim * mix(0.03, 1.0, broken) * mix(0.02, 1.6, sunny * sunny * sunny) * (vBody % (1 + BLOCKS) == 0 ? 1.0 : 0.30);
    // Short bright arcs on the scallops' sunny sides.
    float arc = exp(-skin.z / (0.012 + 0.6 * foot)) * min(1.0, 0.02 / (0.012 + 0.6 * foot)) * smoothstep(0.55, 0.98, dot(normalize(rises.xz + 1e-4), on));
    light += day * vec3(0.55, 0.92, 1.0) * 2.6 * level * arc * smoothstep(0.40, 0.70, iceNoise(vWorld.xz, 0.55, 967u)) * exp(-0.6 * under);
    // The sun through it, broken by its faces.
    if (uLightPlace.w > 0.0) { float o = 1.0 - dot(bent, normalize(vec3(uLightPlace.x, uSurfaceY, uLightPlace.z) - vWorld)); light += mix(uSkyTint, vec3(1.0), 0.75) * exp(-(TAKES + 0.3) * through) * (0.5 * exp(-o * 120.0) + 5.0 * exp(-o * 1100.0)); }
    light *= 0.86 + 0.16 * ice_now.x + 0.08 * ice_now.y;
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, backdrop_u_frame_size), allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / backdrop_u_frame_size, allocation, backdrop_u_shaft_content_px)).r;
    float shafts = backdrop_u_rays * (backdrop_u_ray_cut > 0.0 ? s * smoothstep(backdrop_u_ray_cut * 0.6, backdrop_u_ray_cut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
    vec3 medium = mix((0.90 - 0.55 * lobe.y) * basinMedium(ray, 0.0), basinMedium(ray, shafts), mix(0.10, 1.0, smoothstep(0.24, 0.0, ray.y)));
    light += 0.55 * medium / uSurfaceGain * (1.0 - 0.75 * lobe.y);
    // The farthest are lost in the water before the ceiling ends.
    float distance_ = 6.0 * smoothstep(10.0, 46.0, far) + (far * SHEET_FAR.x + far * far * SHEET_FAR.y) * max(hazeAt(vWorld.xz, far), 1.0);
    vec3 colour = waterMedium(light * uSurfaceGain, distance_, mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);
    FragColor = vec4(colour, 1.0);
    vec3 glow = max(colour - 1.2, 0.0) * 0.12;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

__all__ = ["BODIES", "BODIES_BINDING", "BODIES_BYTES", "BODIES_COMPUTE", "BODIES_DEPTH_GLSL", "CELLS", "GROUPS", "PLATES_FRAGMENT", "PLATES_MESH", "PLATES_TASK", "PLATES_VERTEX"]
