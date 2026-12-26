"""Extruded Bubble's drifting ice (N6.8): uneven, worn lumps that travel with the bubbles, leave a trail of dust in the water
and dissolve on their way.

Nothing is stored: a lump's size, pace, shape and axis come from its number, where it crosses the water from which time it
sets out, and how far it has come from the stream's own travel. So it goes where the bubbles go and turns with the stream.
Many are small and few large, the large ones slower, and none grows by coming near the eye. ``lumpPath`` is the way it goes, a
line along the stream with a slow sway across it.

**The trail.** A grain of dust is shed on the lee side and stays in the water where it was left, on ``lumpPath`` as the lump
went it; when the trail has left it behind it is shed anew. A few are drawn out along the way: water the lump has stirred.

**The shape** is a ball worn uneven: broad lobes, some hollows, no flat face and no point (``lumpReach``). It is whole where it
sets out. On its way the hollows deepen and it shrinks, and it is gone before the stream ends, each at a place of its own. It
turns about one axis of its own, the large ones slowest, by an angle that is summed step by step (Chunk Rotation), so a
change of the setting never makes one jump.

They are drawn into the scene before the glass, so the bubbles bend them, and they hide and are hidden as solid things are.
The body is clear (``extruded_bubble_ice_body``): the dark water seen through it, a few healed cracks, a wet rim.
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL

#: The most lumps under way at once (half of them stand out of the picture), the sides and rings of one's mesh, and the
#: grains of one's trail, the last of them drawn out into streaks.
LUMPS, SIDES, RINGS = 72, 40, 22
GRAINS, STREAKS = 120, 10
LUMP_VERTICES, DUST_INSTANCES = 6 * SIDES * RINGS, LUMPS * GRAINS

#: The block: the camera and the water by the names the record and the settings already give the other programs, and its own
#: (``ice_drift``: how far the stream has come and how long the lumps have turned, each a steady clock; ``ice_chunks``: how
#: many, quiet and loud).
_BLOCK = """
layout(std140, binding = 14) uniform EbLumps {
    mat4 specks_u_projection;
    mat3 specks_u_world_to_view;
    vec3 specks_u_eye;
    float specks_u_pixel;
    vec3 specks_u_stream_world;
    vec3 backdrop_u_world_center;
    vec3 backdrop_u_world_half;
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
    float backdrop_u_rays;
    float backdrop_u_ray_cut;
    vec2 backdrop_u_frame_size;
    vec2 backdrop_u_shaft_content_px;
    vec4 ice_now;
    vec4 ice_drift;
    vec4 ice_chunks;
    vec2 u_target_px;
};
#define uEye specks_u_eye
#define uLightPlace backdrop_u_light_place
#define uSunBelow backdrop_u_sun_below
#define uDeep backdrop_u_deep
#define uWater backdrop_u_water
#define uShaftColour backdrop_u_shaft_colour
#define uShaftWhite backdrop_u_shaft_white
#define uGlow backdrop_u_glow
#define uLightStrength backdrop_u_light_strength
"""

_LIGHT_GLSL = """
// The sun in the water round a place: the most under the gap.
vec3 lumpSun(vec3 at) {
    vec3 off = at - vec3(uLightPlace.x, backdrop_u_surface_y, uLightPlace.z);
    return mix(backdrop_u_sky_tint, vec3(1.0), 0.86) * (uLightPlace.w > 0.0 ? 0.34 + 0.95 * exp(-dot(off, off) / 260.0) : 0.80);
}
"""

_SHAPE_GLSL = """
vec4 chances(int lump, int life, uint salt) {
    return vec4(skyLattice2(ivec2(lump, life), salt), skyLattice2(ivec2(lump, life), salt + 1u), skyLattice2(ivec2(lump, life), salt + 2u), skyLattice2(ivec2(lump, life), salt + 3u));
}
// How far a lump reaches along a unit direction in it.
float lumpReach(vec3 q, int shape, float worn) {
    vec3 off = vec3(float(shape) * 3.7, float(shape) * 1.9, 5.3);
    float reach = 0.84 + 0.46 * (skyNoise3(q * 1.15 + off, 811u) - 0.5) + 0.20 * (skyNoise3(q * 2.3 + off, 812u) - 0.5);
    for (int k = 0; k < 5; ++k) {
        vec4 dent = chances(shape, k, 871u);
        float down = 6.2831853 * dent.x, up = dent.y * 2.0 - 1.0, flat_ = sqrt(max(1.0 - up * up, 0.0));
        reach -= mix(0.06, 0.24, dent.z) * mix(0.8, 1.7, worn) * exp(-(1.0 - dot(q, vec3(flat_ * cos(down), up, flat_ * sin(down)))) * mix(3.0, 9.0, dent.w));
    }
    return max(reach + 0.085 * (skyNoise3(q * 4.6 + off, 813u) - 0.5), 0.26);
}
"""

_PATH_GLSL = f"""
const int LUMPS = {LUMPS}, SIDES = {SIDES}, RINGS = {RINGS}, GRAINS = {GRAINS}, STREAKS = {STREAKS};
""" + """
struct Lump { vec3 entry; vec3 stream; vec3 side; vec3 deep; vec4 sway; float whole; float gone; float pace; float full; float size; float worn; float large; int life; };
// Where a lump is when it has come ``s`` units from where the stream comes in.
vec3 lumpPath(Lump one, float s) {
    return one.entry + one.stream * s + one.side * one.sway.x * sin(0.43 * s + one.sway.z) + one.deep * one.sway.y * sin(0.31 * s + one.sway.w);
}
// A lump under way (``size`` 0: none), and how far it has come.
Lump lumpUnderWay(int lump, out float come) {
    Lump one;
    // How many there are goes with the passage; one more or less grows or shrinks, it never appears.
    float share = (float(lump) + 0.5) / float(LUMPS), there = smoothstep(share - 0.10, share + 0.02, mix(ice_chunks.x, ice_chunks.y, ice_now.x) * 1.02) * ice_now.w;
    vec4 own = chances(lump, 0, 821u), kind = chances(lump, 0, 861u);
    // Many are small and few large, and the large ones are slower.
    one.large = pow(kind.x, 2.4);
    one.full = mix(0.20, 1.10, one.large);
    one.pace = mix(1.0, 0.70, sqrt(one.large)) * mix(0.92, 1.08, own.x);
    one.stream = normalize(specks_u_stream_world);
    one.side = normalize(cross(one.stream, abs(one.stream.z) < 0.9 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0)));
    one.deep = cross(one.stream, one.side);
    one.sway = vec4(mix(0.55, 0.28, one.large) * vec2(1.0, 0.7), 6.2831853 * kind.yz);
    one.whole = 2.0 * dot(abs(one.stream), backdrop_u_world_half);
    float way = clockTurns(ice_drift.xy, one.pace / one.whole, 1024.0 * own.y), along = fract(way);
    one.life = int(way);
    come = along * one.whole;
    vec4 where_ = chances(lump, one.life, 831u);
    // Where it crosses the middle of the water; from there back to where the stream comes in.
    vec3 at = (where_.xyz * 2.0 - 1.0) * backdrop_u_world_half;
    one.entry = backdrop_u_world_center + at - one.stream * (0.5 * one.whole + dot(at, one.stream));
    // It is whole at first, and gone at a place of its own.
    one.gone = mix(0.62, 0.97, where_.w);
    one.worn = smoothstep(0.15, one.gone, along);
    one.size = one.full * there * smoothstep(0.0, 0.05, along) * sqrt(max(1.0 - smoothstep(0.35 * one.gone, one.gone, along), 0.0));
    vec3 now = lumpPath(one, come);
    one.size *= smoothstep(backdrop_u_surface_y - 1.2, backdrop_u_surface_y - 2.6, now.y);      // none stands in the sheet
    float far = -(specks_u_world_to_view * (now - specks_u_eye)).z;
    one.size = min(one.size, 0.052 * far) * smoothstep(3.0, 6.0, far);
    if (there <= 0.0 || one.size < 0.01) one.size = 0.0;
    return one;
}
"""

LUMP_VERTEX = "#version 460 core\n" + _BLOCK + SCENE3D_WATER_GLSL + _SHAPE_GLSL + _PATH_GLSL + """
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vWay;                 // which way from the lump's middle, in the lump
layout(location = 2) flat out vec4 vTurn;           // how it is turned (a quaternion)
layout(location = 3) flat out vec4 vLump;           // its half widths, how far it has worn
layout(location = 4) flat out vec4 vKind;           // its middle, its shape
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
    vWorld = vec3(0.0); vWay = vec3(0.0, 1.0, 0.0); vTurn = vec4(0.0, 0.0, 0.0, 1.0); vLump = vec4(1.0, 1.0, 1.0, 0.0); vKind = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    float come;
    Lump one = lumpUnderWay(gl_InstanceIndex, come);
    if (one.size <= 0.0) return;
    vec3 at = lumpPath(one, come);
    vec4 two = chances(gl_InstanceIndex, one.life, 841u), three = chances(gl_InstanceIndex, one.life, 851u);
    vec3 halfs = one.size * vec3(1.12, mix(0.62, 0.95, two.y), mix(0.70, 1.05, two.z));
    // Its own axis, once round in 20 to 60 seconds, the large ones slowest.
    vec3 axis = normalize(three.xyz * 2.0 - 1.0 + vec3(0.01, 0.02, 0.0));
    float pace = 6.2831853 / mix(20.0, 60.0, clamp(sqrt(one.large) + 0.35 * (two.w - 0.5), 0.0, 1.0)), angle = 0.5 * (clockAngle(ice_drift.zw, pace) + 6.2831853 * three.w);
    vec4 turn = vec4(axis * sin(angle), cos(angle));
    int shape = 1 + int(two.x * 400.0), index = gl_VertexIndex / 6;
    ivec2 corner = ivec2[](ivec2(0, 0), ivec2(0, 1), ivec2(1, 0), ivec2(1, 0), ivec2(0, 1), ivec2(1, 1))[gl_VertexIndex % 6];
    ivec2 node = ivec2(index % SIDES, index / SIDES) + corner;
    float round_ = 6.2831853 * float(node.x % SIDES) / float(SIDES), down = 3.14159265 * float(node.y) / float(RINGS);
    vWay = vec3(sin(down) * cos(round_), cos(down), sin(down) * sin(round_));
    vWorld = at + turned(turn, vWay * lumpReach(vWay, shape, one.worn) * halfs);
    vTurn = turn; vLump = vec4(halfs, one.worn); vKind = vec4(at, float(shape));
    gl_Position = specks_u_projection * vec4(specks_u_world_to_view * (vWorld - specks_u_eye), 1.0);
}
"""

LUMP_FRAGMENT = "#version 460 core\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + """
layout(binding = 4) uniform sampler2D uShafts;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vWay;
layout(location = 2) flat in vec4 vTurn;
layout(location = 3) flat in vec4 vLump;
layout(location = 4) flat in vec4 vKind;
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + ICE_BODY_GLSL + _LIGHT_GLSL + _SHAPE_GLSL + """
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
    int shape = int(vKind.w + 0.5);
    float worn = vLump.w;
    vec4 back = vec4(-vTurn.xyz, vTurn.w);
    vec3 q = normalize(vWay);
    // Which way it faces here, from how its reach changes beside this place.
    vec3 t = normalize(cross(q, abs(q.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))), b = cross(q, t);
    const float E = 0.025;
    vec3 qt = normalize(q + E * t), qb = normalize(q + E * b);
    vec3 here = q * lumpReach(q, shape, worn), own = cross(qt * lumpReach(qt, shape, worn) - here, qb * lumpReach(qb, shape, worn) - here);
    if (dot(own, q) < 0.0) own = -own;
    vec3 n = normalize(turned(vTurn, own / vLump.xyz)), ray = normalize(vWorld - uEye);
    // The ray's way through the ice, in the lump, and the light's way in to it.
    vec3 bent = refract(ray, n, 1.0 / 1.12), through = normalize(turned(back, bent) / vLump.xyz);
    float chord = clamp(-2.0 * dot(here, through), 0.0, 2.2), thick = mix(0.55, 1.0, clamp(vLump.x, 0.0, 1.0));
    vec3 toLight = uLightPlace.w > 0.0 ? normalize(uLightPlace.xyz - vKind.xyz) : uSunBelow, light = normalize(turned(back, toLight) / vLump.xyz);
    vec3 toSun = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, backdrop_u_surface_y, uLightPlace.z) - uEye) : uSunBelow, sun = lumpSun(vKind.xyz);
    // Clear: the water behind it, darker and bluer for the ice before it.
    vec3 colour = basinMedium(bent, 0.0) * (0.55 + 0.45 * iceThrough(0.8 * chord * thick));
    // The light that came in on the sun's side gathers on the far one.
    float gathered = pow(max(dot(normalize(here + chord * through), -light), 0.0), 4.0);
    colour += sun * iceThrough(0.6 + 0.5 * chord) * (0.13 + 0.62 * gathered) * thick;
    // Its worn hollows, in the light that falls on them.
    float lit = 0.5 + 0.5 * dot(n, toLight);
    colour += sun * iceThrough(0.55) * 0.17 * lit * lit;
    // Cracks that have healed: sheets right through it. Each is faint, and bright in the threads where others cross it.
    vec4 lies[5];
    for (int k = 0; k < 5; ++k) { vec4 one = chances(shape, k, 881u) * 2.0 - 1.0; lies[k] = vec4(normalize(one.xyz + 0.01), sign(one.w) * mix(0.24, 0.64, abs(one.w))); }
    for (int k = 0; k < 5; ++k) {
        float meets = dot(through, lies[k].xyz), gone = (lies[k].w - dot(here, lies[k].xyz)) / (abs(meets) < 0.05 ? (meets < 0.0 ? -0.05 : 0.05) : meets);
        if (gone < 0.02 || gone > chord) continue;
        vec3 at = here + gone * through;
        float bend = 0.34 * (skyNoise3(at * 2.6 + float(shape), 819u) - 0.5), off = 9.0;
        for (int j = 0; j < 5; ++j) if (j != k) off = min(off, abs(dot(at, lies[j].xyz) - lies[j].w + bend * (j % 2 == 0 ? 1.0 : -1.0)));
        float shown = smoothstep(0.30, 0.62, skyNoise3(at * 1.9 + float(shape), 820u)) * smoothstep(0.04, 0.22, abs(meets));    // edge on it is no sheet but dots
        colour += sun * iceThrough(0.7 * gone * thick) * (iceThread(off, 0.040) * (0.25 * smoothstep(0.04, 0.22, abs(meets)) + 0.75 * shown) * 1.4 + 0.07 * shown);
    }
    // The skin, wet: the sun sent on by what is turned to it, and a thin rim, the brightest toward the light.
    float facing = clamp(-dot(ray, n), 0.0, 1.0);
    vec3 aside = n + ray * facing;
    colour += sun * iceThrough(0.15) * iceGlint(ray, 0.95 * aside, toSun) * 0.9;
    float rim = pow(1.0 - facing, 3.0), toward = 0.5 + 0.5 * dot(aside, toLight) / max(length(aside), 1e-3);
    colour += (sun * iceThrough(0.2) * (0.45 + 2.2 * toward * toward) + basinMedium(reflect(ray, n), 0.0) * 0.5) * rim;
    colour *= uLightStrength;
    // The water before it, with the light that stands in it.
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, backdrop_u_frame_size), allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / backdrop_u_frame_size, allocation, backdrop_u_shaft_content_px)).r;
    float shafts = backdrop_u_rays * (backdrop_u_ray_cut > 0.0 ? s * smoothstep(backdrop_u_ray_cut * 0.6, backdrop_u_ray_cut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
    float far = distance(vWorld, uEye);
    colour = waterMedium(colour, far * (0.05 + 0.011 * far), mix(backdrop_u_absorb, vec3(dot(backdrop_u_absorb, vec3(1.0 / 3.0))), 0.65), basinMedium(ray, shafts));
    FragColor = vec4(colour, 1.0);
    vec3 glow = max(colour - 1.1, 0.0) * 0.4;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

DUST_VERTEX = "#version 460 core\n" + _BLOCK + SCENE3D_WATER_GLSL + _LIGHT_GLSL + _SHAPE_GLSL + _PATH_GLSL + """
layout(location = 0) out vec2 vCorner;
layout(location = 1) flat out vec4 vLook;           // its light, how much of a bubble it is (0: a grain)
void main() {
    int lump = gl_InstanceIndex / GRAINS, grain = gl_InstanceIndex - lump * GRAINS;
    vCorner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0; vLook = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    float come;
    Lump one = lumpUnderWay(lump, come);
    if (one.size <= 0.0) return;
    vec4 a = chances(gl_InstanceIndex, 3, 901u), b = chances(gl_InstanceIndex, 5, 911u);
    bool streak = grain >= GRAINS - STREAKS;
    // How far behind the lump: a grain stays where it was left while the lump goes on, and is shed anew past the trail's end.
    float reach = 1.8 + 5.2 * one.full, behind = fract(a.x + clockFract(ice_drift.xy, one.pace / reach)) * reach, s = come - behind - (streak ? -0.5 : 0.45) * one.full;
    if (s < 0.2) return;
    float age = behind / reach, angle = 6.2831853 * a.y, wide = streak ? one.full * mix(0.65, 1.15, a.z) : one.full * (0.30 + 0.70 * age) * sqrt(-2.0 * log(max(a.z, 1e-4))) * 0.50;
    vec3 at = lumpPath(one, s) + (one.side * cos(angle) + one.deep * sin(angle)) * wide + vec3(0.0, 0.05 * behind, 0.0);
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye);
    float far = -seen.z, pixel = specks_u_pixel * max(far, 0.1);
    if (far < 0.5 || at.y > backdrop_u_surface_y - 0.1) return;
    float bubble = !streak && b.x > 0.90 ? 1.0 : 0.0, radius = (streak ? 0.012 : bubble > 0.5 ? mix(0.018, 0.040, b.y) : mix(0.006, 0.018, b.y * b.y)) * mix(0.8, 1.7, one.large);     // a large lump's trail is the coarser
    radius = min(radius, (bubble > 0.5 ? 0.0038 : 0.0013) * far);          // near the eye a grain stays a grain
    float drawn = max(radius, 0.75 * pixel), kept = min(radius * radius / (drawn * drawn), 1.0);
    vec2 across = vCorner * drawn * (bubble > 0.5 ? 1.0 : 2.0);
    vec3 place = seen + vec3(across, 0.0);
    if (streak) {
        vec3 along = specks_u_world_to_view * (lumpPath(one, s + 0.1) - lumpPath(one, s - 0.1));
        vec2 way = normalize(along.xy + vec2(1e-5, 0.0));
        float half_ = one.full * mix(0.6, 1.3, b.z);
        place = seen + vec3(way * vCorner.x * half_ + vec2(-way.y, way.x) * vCorner.y * drawn * 2.0, 0.0);
        kept = min(radius / drawn, 1.0);
    }
    // Shed as the lump passes, gone toward the trail's end; a lump all but melted sheds little.
    float shown = smoothstep(0.0, 0.05, age) * (1.0 - smoothstep(0.35, 1.0, age)) * smoothstep(0.0, 0.35, one.size / one.full) * smoothstep(3.0, 6.0, far);
    vec3 dim = exp(-backdrop_u_absorb * far * (0.03 + 0.005 * far));
    vLook = vec4(lumpSun(at) * dim * shown * kept * (streak ? 0.30 : bubble > 0.5 ? 0.75 : mix(1.0, 2.8, b.w)) * uLightStrength, bubble);
    gl_Position = specks_u_projection * vec4(place, 1.0);
}
"""

DUST_FRAGMENT = "#version 460 core\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + """
layout(location = 0) in vec2 vCorner;
layout(location = 1) flat in vec4 vLook;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
void main() {
    float off = length(vCorner), grain = exp(-off * off * 5.0) * (1.0 - smoothstep(0.8, 1.0, off));
    // A tiny bubble: its rim, and the light in its upper part.
    float ring = smoothstep(0.55, 0.85, off) * (1.0 - smoothstep(0.86, 1.0, off)) + 1.6 * exp(-dot(vCorner - vec2(0.3, 0.4), vCorner - vec2(0.3, 0.4)) * 22.0);
    vec3 light = vLook.rgb * mix(grain, ring, vLook.a);
    FragColor = vec4(light, 0.0);
    Emission = vec4(0.0);
}
"""

__all__ = ["DUST_FRAGMENT", "DUST_INSTANCES", "DUST_VERTEX", "LUMPS", "LUMP_FRAGMENT", "LUMP_VERTEX", "LUMP_VERTICES"]
