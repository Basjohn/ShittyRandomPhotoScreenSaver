"""Extruded Bubble's drifting ice (N6.8): uneven, worn lumps that travel with the bubbles and dissolve on their way.

A lump is a ball cut by flat planes with worn edges, the loose stones' own shape (``rendering.gl_programs.stones``) with a
table of planes all round it; no point anywhere. Nothing is stored: a lump's place, size, shape and axis come from its number
and from which time it sets out, and how far it has come from the stream's own travel, so they go where the bubbles go and
turn when the stream is turned. Many are small and few large, and none grows by coming near the eye.

It is whole where it sets out. On its way its edges round off, hollows open in it and it shrinks, and it is gone before the
stream ends, each at a place of its own. It turns about one axis of its own, the large ones slowest, by an angle that is
summed step by step (Chunk Rotation), so a change of the setting never makes one jump.

They are drawn into the scene before the glass, so the bubbles bend them, and they hide and are hidden as solid things are.
Each pixel gathers the light inside along its ray (``extruded_bubble_ice_body``): clear where the ice is thin, milky where it
is thick, brightest toward the light, whose way in it measures.
"""
from __future__ import annotations

import math
import random

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.stones import stone_shape_glsl

#: The most lumps under way at once (half of them stand out of the picture), the sides and rings of one's mesh.
LUMPS, SIDES, RINGS = 52, 26, 15
LUMP_VERTICES = 6 * SIDES * RINGS
LUMP_SHAPES, LUMP_CUTS = 12, 13


def _cuts() -> list[tuple[float, float, float, float]]:
    """Every shape's planes: (normal, how far out it cuts), spread evenly over the whole ball and then shifted."""
    turn, cuts = random.Random(20261226), []
    for _shape in range(LUMP_SHAPES):
        spin = turn.uniform(0.0, math.tau)
        for k in range(LUMP_CUTS):
            up = max(-0.98, min(0.98, 1.0 - 2.0 * (k + 0.5) / LUMP_CUTS + turn.uniform(-0.13, 0.13)))
            around = spin + k * math.pi * (3.0 - math.sqrt(5.0)) + turn.uniform(-0.45, 0.45)
            flat = math.sqrt(1.0 - up * up)
            cuts.append((flat * math.cos(around), up, flat * math.sin(around), turn.uniform(0.52, 0.92)))
    return cuts


#: The block: the camera and the water by the names the record and the settings already give the other programs, and its own
#: (``ice_drift``: how far the stream has come and how long the lumps have turned, each a steady clock; ``ice_chunks``: how
#: many, quiet and loud).
_BLOCK = """
layout(std140, binding = 14) uniform EbLumps {
    mat4 specks_u_projection;
    mat3 specks_u_world_to_view;
    vec3 specks_u_eye;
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

_SHAPE_GLSL = stone_shape_glsl(_cuts(), LUMP_CUTS) + """
// How far a lump reaches along a unit direction in it: the cut ball, rounder and hollowed the further it has worn.
float lumpReach(vec3 q, int shape, float worn, float seed) {
    float reach = mix(1.0 / stoneFace(q, shape).w, 0.74, 0.55 * worn);
    float hollow = smoothstep(0.52, 0.86, skyNoise3(q * 1.9 + seed, 811u)), rough = skyNoise3(q * 4.7 + seed, 813u) - 0.5;
    return reach * (1.0 - mix(0.10, 0.46, worn) * hollow) * (1.0 + 0.10 * rough);
}
"""

LUMP_VERTEX = "#version 460 core\n" + _BLOCK + SCENE3D_WATER_GLSL + _SHAPE_GLSL + f"""
const int LUMPS = {LUMPS}, SIDES = {SIDES}, RINGS = {RINGS}, SHAPES = {LUMP_SHAPES};
""" + """
layout(location = 0) out vec3 vWorld;
layout(location = 1) out vec3 vWay;                 // which way from the lump's middle, in the lump
layout(location = 2) flat out vec4 vTurn;           // how it is turned (a quaternion)
layout(location = 3) flat out vec4 vLump;           // its half widths, how far it has worn
layout(location = 4) flat out vec4 vKind;           // its middle, its shape and seed in one
vec4 chances(int lump, int life, uint salt) {
    return vec4(skyLattice2(ivec2(lump, life), salt), skyLattice2(ivec2(lump, life), salt + 1u), skyLattice2(ivec2(lump, life), salt + 2u), skyLattice2(ivec2(lump, life), salt + 3u));
}
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
    int lump = gl_InstanceIndex;
    vWorld = vec3(0.0); vWay = vec3(0.0, 1.0, 0.0); vTurn = vec4(0.0, 0.0, 0.0, 1.0); vLump = vec4(1.0, 1.0, 1.0, 0.0); vKind = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    // How many there are goes with the passage; one more or less grows or shrinks, it never appears.
    float share = (float(lump) + 0.5) / float(LUMPS), there = smoothstep(share - 0.10, share + 0.02, mix(ice_chunks.x, ice_chunks.y, ice_now.x) * 1.02) * ice_now.w;
    if (there <= 0.0) return;
    vec3 stream = normalize(specks_u_stream_world), halves = backdrop_u_world_half;
    float whole = 2.0 * dot(abs(stream), halves);
    vec4 own = chances(lump, 0, 821u);
    float way = clockTurns(ice_drift.xy, mix(0.80, 1.0, own.x) / whole, 1024.0 * own.y), along = fract(way);
    int life = int(way);
    vec4 one = chances(lump, life, 831u), two = chances(lump, life, 841u), three = chances(lump, life, 851u);
    // Where it crosses the middle of the water; from there back to where the stream comes in.
    vec3 at = (one.xyz * 2.0 - 1.0) * halves;
    at += backdrop_u_world_center + stream * ((along - 0.5) * whole - dot(at, stream));
    // Many are small and few large. It is whole at first, and gone at a place of its own.
    float size = mix(0.26, 1.25, one.w * one.w * one.w), gone = mix(0.62, 0.97, two.x);
    float worn = smoothstep(0.25, gone, along);
    size *= there * smoothstep(0.0, 0.05, along) * sqrt(max(1.0 - smoothstep(0.35 * gone, gone, along), 0.0));
    size *= smoothstep(backdrop_u_surface_y - 1.6, backdrop_u_surface_y - 3.4, at.y);          // none stands in the sheet
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye);
    float deep = -seen.z;
    size = min(size, 0.052 * deep) * smoothstep(3.0, 6.0, deep);
    if (size < 0.01) return;
    vec3 halfs = size * vec3(1.0, mix(0.62, 0.95, two.y), mix(0.66, 1.0, two.z));
    // Its own axis, once round in 20 to 60 seconds, the large ones slowest.
    vec3 axis = normalize(three.xyz * 2.0 - 1.0 + vec3(0.01, 0.02, 0.0));
    float pace = 6.2831853 / mix(20.0, 60.0, clamp(one.w * one.w + 0.35 * (two.w - 0.5), 0.0, 1.0)), angle = 0.5 * (clockAngle(ice_drift.zw, pace) + 6.2831853 * three.w);
    vec4 turn = vec4(axis * sin(angle), cos(angle));
    int shape = min(int(own.z * float(SHAPES)), SHAPES - 1), index = gl_VertexIndex / 6;
    float seed = floor(own.w * 97.0);
    ivec2 corner = ivec2[](ivec2(0, 0), ivec2(0, 1), ivec2(1, 0), ivec2(1, 0), ivec2(0, 1), ivec2(1, 1))[gl_VertexIndex % 6];
    ivec2 node = ivec2(index % SIDES, index / SIDES) + corner;
    float round_ = 6.2831853 * float(node.x % SIDES) / float(SIDES), down = 3.14159265 * float(node.y) / float(RINGS);
    vWay = vec3(sin(down) * cos(round_), cos(down), sin(down) * sin(round_));
    vWorld = at + turned(turn, vWay * lumpReach(vWay, shape, worn, seed) * halfs);
    vTurn = turn; vLump = vec4(halfs, worn); vKind = vec4(at, float(shape) + 0.001 * seed);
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
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + ICE_BODY_GLSL + _SHAPE_GLSL + """
vec3 turned(vec4 q, vec3 v) { return v + 2.0 * cross(q.xyz, cross(q.xyz, v) + q.w * v); }
void main() {
    int shape = int(vKind.w);
    float seed = floor(fract(vKind.w) * 1000.0 + 0.5), worn = vLump.w;
    vec4 back = vec4(-vTurn.xyz, vTurn.w);
    vec3 q = normalize(vWay);
    // Which way it faces here, from how its reach changes beside this place.
    vec3 t = normalize(cross(q, abs(q.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))), b = cross(q, t);
    const float E = 0.03;
    vec3 qt = normalize(q + E * t), qb = normalize(q + E * b);
    float reach = lumpReach(q, shape, worn, seed);
    vec3 here = q * reach, own = cross(qt * lumpReach(qt, shape, worn, seed) - here, qb * lumpReach(qb, shape, worn, seed) - here);
    vec3 n = normalize(turned(vTurn, own / vLump.xyz)), ray = normalize(vWorld - uEye);
    // The ray's way through the ice, in the lump, and the light's way in to it.
    vec3 bent = refract(ray, n, 1.0 / 1.10), through = normalize(turned(back, bent) / vLump.xyz);
    float chord = max(-2.0 * dot(here, through), 0.0);
    vec3 toLight = uLightPlace.w > 0.0 ? normalize(uLightPlace.xyz - vKind.xyz) : uSunBelow, light = normalize(turned(back, toLight) / vLump.xyz);
    // How brightly the water round it is lit: the most under the gap.
    vec3 off = vKind.xyz - vec3(uLightPlace.x, backdrop_u_surface_y, uLightPlace.z);
    float bright = uLightPlace.w > 0.0 ? 0.42 + 0.95 * exp(-dot(off, off) / 260.0) : 0.80;
    vec3 white = mix(backdrop_u_sky_tint, vec3(1.0), 0.86), sun = white * bright;
    // Light that came in on the sun's side, met what is frozen into the ice, milk in the middle and veins all through it, and
    // goes on to the eye. A large lump keeps more of it than a small one.
    float thick = mix(0.85, 1.7, clamp(vLump.x, 0.0, 1.0));
    vec3 colour = vec3(0.0);
    float kept = 1.0;
    for (int i = 0; i < 4; ++i) {
        float gone = (float(i) + 0.5) / 4.0 * chord;
        vec3 inside = here + gone * through;
        float along = dot(inside, light), in_ = max(-along + sqrt(max(along * along + 0.72 - dot(inside, inside), 0.0)), 0.0);
        float cloud = skyNoise3(inside * 2.4 + seed, 817u), milk = 0.10 + 1.15 * smoothstep(0.38, 0.75, cloud) * (1.0 - 0.6 * worn);
        // Cracks that have healed: a few flat sheets right through it, which catch the light.
        float vein = 0.0;
        for (int k = 0; k < 3; ++k) {
            vec4 sheet = vec4(skyLattice2(ivec2(int(seed), k), 823u), skyLattice2(ivec2(int(seed), k), 824u), skyLattice2(ivec2(int(seed), k), 825u), skyLattice2(ivec2(int(seed), k), 826u)) * 2.0 - 1.0;
            vein += exp(-26.0 * abs(dot(inside, normalize(sheet.xyz + 0.01)) - 0.45 * sheet.w + 0.10 * (cloud - 0.5)));
        }
        float held = 1.0 - exp(-(milk + 2.6 * vein) * chord * 0.25);
        colour += iceGlows(sun, in_ * thick, gone * thick, kept * held) * 2.1;
        kept *= 1.0 - held;
    }
    // Through the clear parts the water behind it, bent, and the sun itself where the sight leads near it.
    vec3 clear = basinMedium(bent, 0.0) + sun * 0.9 * pow(max(dot(bent, toLight), 0.0), 6.0);
    colour += clear * iceThrough(chord * thick * 0.8) * kept;
    // Its skin only helps: the water mirrored along its rim, a broad soft sheen toward the sun.
    vec3 mirrored = reflect(ray, n);
    float rim = 0.03 + 0.97 * pow(1.0 - clamp(-dot(ray, n), 0.0, 1.0), 5.0);
    colour = mix(colour, basinMedium(mirrored, 0.0) * 1.2 + sun * smoothstep(-0.2, 1.0, dot(mirrored, toLight)) * 0.7, 0.8 * rim);
    float faces = clamp(0.25 + 0.75 * dot(n, toLight), 0.0, 1.0);
    colour += sun * (0.16 * faces * faces + 0.26 * pow(max(dot(mirrored, toLight), 0.0), 9.0));
    colour *= backdrop_u_surface_gain * uLightStrength;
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

__all__ = ["LUMPS", "LUMP_FRAGMENT", "LUMP_VERTEX", "LUMP_VERTICES"]
