"""Abyssal Lanterns (N4.m): chains of glowing lanterns swimming among Extruded Bubble's glass, and their light on it.

Pure text, the core's alone (no Python program draws it). One compute entry places every link of every chain from a seed
and the clock (``core.abyssal_lanterns``) into one storage buffer; two additive draws show them (what stands behind glass
before the glass, the rest after it); and the scene's own programs, in variants of their own, read the same buffer:

- the traced glass, each shell's four strongest lights chosen once in its vertex stage, as reflections that slide round
  it: a crescent on the near inner wall, a small image on the outer wall and a thin arc across from it;
- the specks and the Kelp Habitat's rock, stalks and leaves, as plain light falling on them, summed in the vertex stage.

A program without the lanterns runs the text it always ran: every piece here is put into a copy (``lit_glass`` ...).

**A chain.** Its head follows a long path up through the water with the stream, and link ``k`` is where the head was a
little earlier, so all of it is a function of colony, link and how far it has swum. A path starts and ends dark. What the
bubbles do to it is a push that depends on the place alone, so a chain bends round a bubble in its way.
"""
from __future__ import annotations

from rendering.gl_programs.scene3d import SCENE3D_HASH_GLSL

COLONIES, LINKS, LANTERNS = 6, 48, 3
LIGHTS = COLONIES * LANTERNS
#: The one buffer: a head row, each light's rows, each link's rows (vec4 each).
LIGHT_ROWS, LINK_ROWS = 4, 4
BUFFER = "lantern_rows"
BUFFER_BYTES = 16 * (1 + LIGHT_ROWS * LIGHTS + LINK_ROWS * COLONIES * LINKS)
#: The buffer's binding in every program that reads it (free of the glass's, the kelp's and the conventions' own).
LIGHT_BINDING = 20
BLOCK_BINDING = 14
#: A path's length and a chain's, world units.
PATH, CHAIN = 25.0, 7.8
#: How long a hit takes from head to tail, its rise and its tail (s): with ``core.abyssal_lanterns.HIT_LIFE``.
HIT_RUN, HIT_RISE, HIT_TAIL = 0.95, 0.045, 0.27
NEAREST_EYE = 4.6                                        # no link comes nearer to the eye

_ROWS_GLSL = f"""
const int LANTERN_COLONIES = {COLONIES}, LANTERN_LINKS = {LINKS}, LANTERNS_EACH = {LANTERNS};
const int LANTERN_LIGHTS = {LIGHTS}, LIGHT_ROWS = {LIGHT_ROWS}, LINK_ROWS = {LINK_ROWS};
const int FIRST_LIGHT = 1, FIRST_LINK = {1 + LIGHT_ROWS * LIGHTS};
"""
#: What a reader of the lights declares. Head: how many lights there are, their reach. A light: its place (world) and
#: squared soft radius; its place (view) and its radius; its light on glass; its light on everything else.
LIGHTS_GLSL = _ROWS_GLSL + f"""
layout(std430, binding = {LIGHT_BINDING}) readonly buffer EbLanternRows {{ vec4 lanternRows[]; }};
""" + """
int lanternLights() { return int(lanternRows[0].x); }
"""

_FIELDS_GLSL = """
    mat3 shells_u_world_to_view;
    vec3 shells_u_eye;
    vec3 shells_u_absorb;
    vec3 beads_u_stream_world;
    vec3 beads_u_stream_across;
    vec3 beads_u_stream_depth;
    vec4 lantern_counts;       // the bubbles in ``EbLanternGlass``, unused, how far the chains have swum, unused
    vec4 lantern_levels;       // how loud each part is held (voice, bass, highs), and the phrase
""" + "".join(f"    vec4 lantern_ages_{i};\n" for i in range(6)) + "".join(f"    vec4 lantern_hits_{i};\n" for i in range(6)) + """
    vec3 lantern_colour_0;
    float lantern_colonies;
    vec3 lantern_colour_1;
    float lantern_size;
    vec3 lantern_colour_2;
    float lantern_reach;
    vec2 lantern_glow;         // at rest, and while its part is held loud
    float lantern_on_glass;
    float lantern_in_water;
    float lantern_pulse;
    float lantern_hold;        // 1: each colony keeps its own colour
"""

PATH_GLSL = f"""
const float LANTERN_PATH = {PATH:.1f}, LANTERN_CHAIN = {CHAIN:.1f};
""" + """
float lanternRandom(int colony, int round_, uint salt) {
    return sceneRandom(uint(colony + 1) * 0x8da6b343u ^ uint(round_ + 4096) * 0xd8163841u, salt, 1401u);
}
// Where a colony's head is once it has swum ``way``; ``along``: how far up that path (0..1).
vec3 lanternPath(int colony, float way, out float along) {
    // Two that hear the same part are half a path apart: while one is dark the other is in the open.
    float start = (0.60 + 0.3819660 * float(colony % 3) + 0.5 * float(colony / 3)) * LANTERN_PATH, s = (way + start) / LANTERN_PATH;
    int round_ = int(floor(s));
    along = s - floor(s);
    float turn = 6.2831853 * (0.3819660 * float(colony) + 0.14 * lanternRandom(colony, round_, 3u) + 0.61 * float(round_ & 63));
    float away = 2.4 + 3.4 * lanternRandom(colony, round_, 5u), first = 6.2831853 * lanternRandom(colony, round_, 7u);
    float second = 6.2831853 * lanternRandom(colony, round_, 11u), wide = 0.8 + 0.7 * lanternRandom(colony, round_, 13u);
    // One lean for all of them, as the kelp and the surface have one; each a little its own.
    float lean = 0.72 + 0.30 * lanternRandom(colony, round_, 17u), deep = 0.35 * (lanternRandom(colony, round_, 19u) - 0.5);
    vec3 up = beads_u_stream_world, across = beads_u_stream_across, depth = beads_u_stream_depth;
    vec3 course = normalize(up + across * lean + depth * deep);
    float climbed = (along - 0.5) * LANTERN_PATH, bend = 6.2831853 * climbed / 9.5;
    return across * (away * cos(turn) + wide * sin(bend + first)) + depth * (away * sin(turn) + 1.1 * wide * sin(0.83 * bend + second))
         + up * 0.35 * wide * sin(1.7 * bend + second) + course * climbed;
}
// Dark where a path starts and ends, and under the surface.
float lanternShown(float along, vec3 p) {
    return smoothstep(0.02, 0.13, along) * (1.0 - smoothstep(0.86, 0.97, along)) * (1.0 - smoothstep(7.4, 8.8, p.y));
}
"""

_ENTRY = ("layout(local_size_x = " + str(LINKS) + ") in;\n" + SCENE3D_HASH_GLSL + _ROWS_GLSL
           + f"\nlayout(std140, binding = {BLOCK_BINDING}) uniform EbLanterns {{" + _FIELDS_GLSL + "};\n" + f"""
layout(std430, binding = 0) writeonly buffer EbLanternRows {{ vec4 lanternRows[]; }};
layout(std430, binding = 1) readonly buffer EbLanternGlass {{ vec4 lanternGlass[]; }};    // the bubbles large enough to matter: centre, radius
const float HIT_RUN = {HIT_RUN}, HIT_RISE = {HIT_RISE}, HIT_TAIL = {HIT_TAIL}, NEAREST_EYE = {NEAREST_EYE};
""" + PATH_GLSL + """
@GROUND@
int bubbles() { return int(lantern_counts.x); }
// Out of a ball's way: moved straight off its middle, by no more the farther it is, so nothing ever crosses over.
vec3 clearOf(vec3 p, vec3 middle, float room, float wide) {
    vec3 d = p - middle;
    float r2 = dot(d, d);
    if (r2 > 9.0 * wide * wide) return vec3(0.0);
    float r = sqrt(max(r2, 1e-6)), pushed = sqrt(r2 + room * room * exp(-r2 / (wide * wide)));
    return d / r * (pushed - r);
}
vec3 placed(int colony, float way, float room, out float shown) {
    float along;
    vec3 p = lanternPath(colony, way, along), push = vec3(0.0);
    shown = lanternShown(along, p);
    for (int i = 0; i < bubbles(); ++i) {
        vec4 b = lanternGlass[i];
        push += smoothstep(0.12, 0.35, b.w) * clearOf(p, b.xyz, 1.18 * b.w + room, 1.55 * b.w + room);
    }
    p += push;
    float lift = liftOff(p);
    p.y += lift;
    shown *= 1.0 - smoothstep(0.9, 2.6, lift);        // still under the rock: it lights as it comes clear
    return p + clearOf(p, shells_u_eye, NEAREST_EYE, 1.7 * NEAREST_EYE);
}
float hitsAt(int part, float late) {
    vec4 ages[6] = vec4[6](lantern_ages_0, lantern_ages_1, lantern_ages_2, lantern_ages_3, lantern_ages_4, lantern_ages_5);
    vec4 hits[6] = vec4[6](lantern_hits_0, lantern_hits_1, lantern_hits_2, lantern_hits_3, lantern_hits_4, lantern_hits_5);
    float sum = 0.0;
    for (int i = 0; i < 8; ++i) {
        float since = ages[2 * part + i / 4][i % 4] - late;
        if (since > 0.0) sum += hits[2 * part + i / 4][i % 4] * (1.0 - exp(-since / HIT_RISE)) * exp(-since / HIT_TAIL);
    }
    return sum;
}
vec3 colourOf(int colony) {
    vec3 own[3] = vec3[3](lantern_colour_0, lantern_colour_1, lantern_colour_2);
    if (lantern_hold > 0.5) return own[colony % 3];
    float at = float(colony % 3) + lantern_counts.z * 0.022;
    int i = int(floor(at));
    return mix(own[i % 3], own[(i + 1) % 3], smoothstep(0.25, 0.75, at - floor(at)));
}
void main() {
    int colony = int(gl_WorkGroupID.x), link = int(gl_LocalInvocationID.x), colonies = clamp(int(lantern_colonies), 0, LANTERN_COLONIES);
    int row = FIRST_LINK + LINK_ROWS * (colony * LANTERN_LINKS + link);
    // The lanterns hang in the front half, sparks strung before, between and behind them.
    int which = -1;
    for (int i = 0; i < LANTERNS_EACH; ++i)
        if (link == 5 + 9 * i + int(4.0 * lanternRandom(colony, i, 23u))) which = i;
    if (colony == 0 && link == 0) lanternRows[0] = vec4(float(colonies * LANTERNS_EACH), max(lantern_reach, 0.05), 0.0, 0.0);
    if (colony >= colonies || colony >= LANTERN_COLONIES) {                      // nothing of a frame before is left standing
        for (int i = 0; i < LINK_ROWS; ++i) lanternRows[row + i] = vec4(0.0);
        if (link < LANTERNS_EACH) for (int i = 0; i < LIGHT_ROWS; ++i) lanternRows[FIRST_LIGHT + LIGHT_ROWS * (colony * LANTERNS_EACH + link) + i] = vec4(0.0);
        return;
    }
    vec3 r = vec3(lanternRandom(colony, link, 29u), lanternRandom(colony, link, 31u), lanternRandom(colony, link, 37u));
    vec3 q = vec3(lanternRandom(colony, link, 41u), lanternRandom(colony, link, 43u), lanternRandom(colony, link, 47u));
    bool lamp = which >= 0;
    float late = float(link) / float(LANTERN_LINKS - 1);
    float way = lantern_counts.z - LANTERN_CHAIN * (late + (lamp ? 0.0 : 0.6 * (r.x - 0.5) / float(LANTERN_LINKS)));
    float size = max(lantern_size, 0.05), half_ = lamp ? 0.46 * size * (which == 2 ? 0.62 : 0.85 + 0.30 * r.y) : size * (0.028 + 0.062 * r.y * r.y * r.y);
    float shown, ahead, room = 0.45 * size;
    vec3 p = placed(colony, way, room, shown);
    // A lantern lies along the chain where it hangs.
    vec3 before = placed(colony, way + 0.25, room, ahead), after = placed(colony, way - 0.25, room, ahead);
    vec3 course = normalize(before - after + vec3(0.0, 1e-5, 0.0));
    if (!lamp) p += (q - 0.5) * vec3(0.55, 0.40, 0.55) * size * (0.35 + late);       // sparks trail looser the farther back
    // How bright: its part of the sound, held, and each hit where it has got to on its way down the chain.
    int part = colony % 3;
    float held = mix(lantern_glow.x, lantern_glow.y, lantern_levels[part]);
    float hit = lantern_pulse * hitsAt(part, HIT_RUN * late + 0.12 * float(colony / 3));
    float bright = held + (2.0 + held) * hit;
    half_ *= 1.0 + 0.22 * (1.0 - exp(-hit));                                          // and it swells a little with it
    bright = 3.8 * (1.0 - exp(-bright / 3.8)) * shown;                               // it leans on its limit, never stands at it
    bright *= lamp ? (which == 2 ? 0.8 : 1.0) : (0.35 + 0.65 * r.z) * (1.0 - 0.55 * late);
    vec3 seen = shells_u_world_to_view * (p - shells_u_eye), colour = colourOf(colony);
    float far = length(seen);
    vec3 through = exp(-shells_u_absorb * far * 0.3);
    // Behind glass, or before it: a bubble hides, bends and tints only what stands farther than it does.
    float behind = 0.0;
    for (int i = 0; i < bubbles(); ++i) {
        vec4 b = lanternGlass[i];
        vec3 c = shells_u_world_to_view * (b.xyz - shells_u_eye);
        float deep = max(-c.z, 0.1), off = length(seen.xy / max(-seen.z, 0.1) - c.xy / deep) * deep;
        behind = max(behind, smoothstep(-0.25 * b.w, 0.25 * b.w, -seen.z - deep) * (1.0 - smoothstep(1.15 * b.w, 1.5 * b.w + half_, off)));
    }
    lanternRows[row] = vec4(seen, half_ * mix(0.35, 1.0, smoothstep(0.0, 0.7, shown)));    // it grows in and shrinks away as it lights and dies
    lanternRows[row + 1] = vec4(shells_u_world_to_view * course, lamp ? 1.0 : 0.0);
    lanternRows[row + 2] = vec4(colour * bright * through, behind);
    lanternRows[row + 3] = vec4(lamp ? 2.6 * size * (0.7 + 0.3 * float(which != 2)) * (1.0 + 0.45 * (1.0 - exp(-hit))) : 0.0, lantern_in_water, bright, 0.0);
    if (!lamp) return;
    int light = FIRST_LIGHT + LIGHT_ROWS * (colony * LANTERNS_EACH + which);
    float soft = 0.6 * half_, share = which == 2 ? 0.55 : 1.0;
    lanternRows[light] = vec4(p, soft * soft);
    lanternRows[light + 1] = vec4(seen, half_);
    lanternRows[light + 2] = vec4(colour * bright * share * lantern_on_glass, 0.0);
    lanternRows[light + 3] = vec4(colour * bright * share * size * size, 0.0);
}
""")

_OPEN_GLSL = "float liftOff(vec3 p) { return 0.0; }                 // open water: nothing under it"
_GROUND_GLSL = """
// Over the rock, never through it: the rock's height taken broadly, so a chain rides over boulders without their bumps.
float liftOff(vec3 p) {
    float high = 0.0;
    for (int i = 0; i < 9; ++i) high += groundHere(p.xz + 1.1 * vec2(float(i % 3 - 1), float(i / 3 - 1))) / 9.0;
    float low = (high + 1.3 - p.y) / 0.6;
    return low > 12.0 ? 0.6 * low : 0.6 * log(1.0 + exp(low));
}
"""


def compute_texts() -> dict[str, str]:
    """The entry in open water, and over the Kelp Habitat's ground."""
    from rendering.gl_programs.extruded_bubble_habitat import GROUND_ALONE_GLSL

    return {"eb_lanterns.comp": "#version 460 core\n" + _ENTRY.replace("@GROUND@", _OPEN_GLSL),
            "eb_lanterns_ground.comp": "#version 460 core\n" + _ENTRY.replace("@GROUND@", GROUND_ALONE_GLSL + _GROUND_GLSL)}


#: The draws' own block: the camera's members as the glass names them, and which of the two passes this is.
_DRAW_BLOCK = """
layout(std140, binding = 18) uniform EbLanternDraw {
    mat4 shells_u_projection;
    float shells_u_pixel_size;
    float lantern_front;
};
"""
DRAW_VERTEX = "#version 460 core\n" + _DRAW_BLOCK + LIGHTS_GLSL + """
layout(location = 0) out vec2 vPlace;            // from the lantern's middle, along it and across (world units)
layout(location = 1) flat out vec4 vShape;       // half its length, half its width, its water's light: how wide, how strong
layout(location = 2) flat out vec4 vLight;       // its light; 1 a lantern, 0 a spark
layout(location = 3) flat out float vPixel;
void main() {
    int link = FIRST_LINK + LINK_ROWS * gl_InstanceIndex;
    vec4 at = lanternRows[link], course = lanternRows[link + 1], light = lanternRows[link + 2], water = lanternRows[link + 3];
    float share = mix(light.w, 1.0 - light.w, lantern_front), pixel = shells_u_pixel_size * max(-at.z, 0.05);
    vPlace = vec2(0.0); vShape = vec4(0.0); vLight = vec4(0.0); vPixel = 1.0;
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (at.w <= 0.0 || -at.z < 0.3 || max(light.x, max(light.y, light.z)) * share < 1e-4) return;
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    // Turned toward the eye it looks shorter, never a disc.
    vec2 way = normalize(course.xy + vec2(1e-4, 0.0));
    float long_ = at.w, wide = course.w > 0.5 ? 0.36 * long_ : long_, energy = 1.0;
    if (course.w > 0.5) long_ *= max(length(course.xy), 0.78);
    else {                                       // a spark holds a pixel, and gives up its light instead
        float kept = max(long_, 0.8 * pixel);
        energy = long_ * long_ / (kept * kept);
        long_ = wide = kept;
    }
    float reach = course.w > 0.5 ? max(water.x, long_ + 2.0 * pixel) : 3.0 * long_;
    vPlace = corner * reach;
    vShape = vec4(long_, max(wide, 0.7 * pixel), water.x, water.y);
    vLight = vec4(light.rgb * share * energy, course.w);
    vPixel = pixel;
    vec2 off = way * vPlace.x + vec2(-way.y, way.x) * vPlace.y;
    gl_Position = shells_u_projection * vec4(at.xy + off, at.z, 1.0);
}
"""
DRAW_FRAGMENT = "#version 460 core\n" + """
layout(location = 0) out vec4 FragColor;
layout(location = 1) out vec4 Emission;
""" + _DRAW_BLOCK + """
layout(location = 0) in vec2 vPlace;
layout(location = 1) flat in vec4 vShape;
layout(location = 2) flat in vec4 vLight;
layout(location = 3) flat in float vPixel;
void main() {
    vec3 body, glow;
    vec3 pale = mix(vLight.rgb, vec3(dot(vLight.rgb, vec3(0.4, 0.4, 0.2))) * vec3(1.15, 1.05, 0.9), 0.42);
    if (vLight.w < 0.5) {
        float g = exp(-1.6 * dot(vPlace, vPlace) / (vShape.x * vShape.x));
        body = pale * g * 3.4;
        glow = vLight.rgb * g * 0.7;
    } else {
        // A leaf: two arcs that meet in a point at each end.
        float t = vPlace.x / vShape.x, inner = max(1.0 - t * t, 0.0), edge = abs(vPlace.y) - vShape.y * inner;
        float slope = length(vec2(2.0 * t * vShape.y / vShape.x, 1.0)), outside = max(abs(vPlace.x) - vShape.x, 0.0);
        float off = length(vec2(max(edge / slope, 0.0), outside)), within = max(-edge / slope, 0.0) / vShape.y;
        float leaf = (1.0 - smoothstep(-0.7 * vPixel, 0.9 * vPixel + 0.03 * vShape.y, edge / slope)) * step(abs(t), 1.0);
        // Lit from inside: palest along the middle, its own colour at the skin.
        body = mix(vLight.rgb * 1.05, pale * 1.7, smoothstep(0.10, 1.0, within)) * leaf;
        // The water close round it: bright at the skin, gone within a few lengths.
        float r = length(vPlace * vec2(0.8, 1.0)), fade = clamp(1.0 - length(vPlace) / vShape.z, 0.0, 1.0), close = vShape.y;
        float round_ = (0.55 * exp(-off / (0.55 * close)) + 0.16 / (1.0 + pow(r / (1.7 * close), 2.0))) * fade * fade;
        body += vLight.rgb * round_ * vShape.w * (1.0 - 0.8 * leaf);
        glow = vLight.rgb * leaf * 0.9;
    }
    FragColor = vec4(body, 0.0);
    Emission = vec4(glow, 0.0);
}
"""

_MAIN = "void main() {"

# --- the light on glass ---------------------------------------------------------------------------------------------

#: Chosen once a shell: its four strongest lights, each counted less by the fifth, so one that takes another's place comes
#: in from nothing and the other has gone to nothing.
FALL_GLSL = """
// A light's strength at ``away`` from it: whole beside it, a sixteenth at 1.7 reaches.
float lanternFall(float away, float reach) { float x = away / reach; x = 1.0 + x * x; return 1.0 / (x * x); }
"""
CHOICE_GLSL = LIGHTS_GLSL + FALL_GLSL + """
flat out vec4 vLanternAt[4];                 // place (view), its size
flat out vec4 vLanternLight[4];              // its light on glass, its reach
void lanternsFor(vec4 ball) {
    float best[5] = float[5](0.0, 0.0, 0.0, 0.0, 0.0);
    int who[5] = int[5](-1, -1, -1, -1, -1);
    float reach = lanternRows[0].y;
    int count = min(lanternLights(), LANTERN_LIGHTS);
    for (int i = 0; i < count; ++i) {
        vec3 place = lanternRows[FIRST_LIGHT + LIGHT_ROWS * i + 1].xyz, light = lanternRows[FIRST_LIGHT + LIGHT_ROWS * i + 2].rgb;
        float strength = max(light.r, max(light.g, light.b)) * lanternFall(max(distance(place, ball.xyz) - ball.w, 0.0), reach);
        for (int j = 0; j < 5; ++j) if (strength > best[j]) {
            for (int k = 4; k > j; --k) { best[k] = best[k - 1]; who[k] = who[k - 1]; }
            best[j] = strength; who[j] = i;
            break;
        }
    }
    for (int j = 0; j < 4; ++j) {
        vLanternAt[j] = vLanternLight[j] = vec4(0.0);
        if (who[j] < 0 || best[j] < 2e-4) continue;
        int row = FIRST_LIGHT + LIGHT_ROWS * who[j];
        vLanternAt[j] = lanternRows[row + 1];
        vLanternLight[j] = vec4(lanternRows[row + 2].rgb * (1.0 - best[4] / best[j]), reach);
    }
}
"""
GLASS_GLSL = FALL_GLSL + """
flat in vec4 vLanternAt[4];
flat in vec4 vLanternLight[4];
vec3 ebLantern = vec3(0.0);
// A line across the face: ``off`` from its middle in pixels, as wide as ``wide`` and never thinner than a pixel holds,
// spread by the lens over ``soft`` and dimmer for it.
float lanternLine(float off, float wide, float soft) {
    float w = max(wide, 0.62), spread = length(vec2(w, soft));
    return exp(-off * off / (spread * spread)) * w / spread * min(wide / 0.62, 1.0);
}
// What a shell shows of the lanterns round it (view space, before its cover). The glass is thin and hollow, so a light
// beside it is seen three times: gathered along the inside of the near wall (a crescent, widest where the wall is
// nearest the light), small in the outer wall where that mirrors it to the eye, and thinner across the hollow.
vec3 lanternsOnGlass(vec3 normal, vec3 ray, vec3 point, vec4 ball, float pixels, float soft, float seed) {
    float facing = clamp(dot(normal, -ray), 0.0, 1.0), r = sqrt(max(1.0 - facing * facing, 0.0)), in_ = (1.0 - r) * pixels;
    vec3 out_ = normal + ray * facing;
    out_ /= max(length(out_), 1e-3);
    vec3 sum = vec3(0.0);
    for (int j = 0; j < 4; ++j) {
        vec3 light = vLanternLight[j].rgb;
        light = max(mix(vec3(dot(light, vec3(0.33))), light, 1.35), 0.0) * 1.7;
        float reach = vLanternLight[j].w;
        if (reach <= 0.0) continue;
        vec3 way = vLanternAt[j].xyz - ball.xyz;
        float far = length(way), gap = max(far - ball.w, 0.0);
        way /= max(far, 1e-4);
        float front = dot(way, -ray), aside = sqrt(max(1.0 - front * front, 0.0));
        vec3 side = (way + ray * front) / max(aside, 1e-3);
        float lean = clamp(dot(out_, side), -1.0, 1.0);
        // The wall takes light as it is near: the place on the rim this pixel looks along, not the shell as a whole.
        float whole = lanternFall(gap, reach), here = lanternFall(max(distance(ball.xyz + out_ * ball.w, vLanternAt[j].xyz) - 0.5 * vLanternAt[j].w, 0.0), reach);
        // Close by it lights a short piece of the rim, farther off a longer one; straight behind or before, all of it alike.
        float near_ = mix(7.0, 2.6, gap / (gap + ball.w)), beside = smoothstep(0.08, 0.45, aside);
        float lobe = mix(0.30, pow(0.5 + 0.5 * lean, near_), beside), across = mix(0.30, pow(0.5 - 0.5 * lean, 9.0), beside);
        float rim = mix(1.0, 0.22, smoothstep(0.25, 0.95, front));                 // from before the shell little of it is caught
        float uneven = 0.62 + 0.76 * skyNoise2(out_.xy * 2.6 + seed * 37.0 + 7.0 * way.xy, 1423u);
        // The skin's own thin line, then a dark gap, then the crescent: hard outside, running out inward, its horns fine.
        float skin = lanternLine(in_ - max(0.008 * pixels, 0.7), max(0.007 * pixels, 0.8), soft) * lobe;
        float edge = 0.030 * pixels + 1.2, deep = max(0.215 * pixels * pow(lobe, 0.75), 1.0), t = (in_ - edge) / deep, hard = max(0.012 * pixels, 0.8) + soft;
        float inner = t > 0.0 ? (0.30 * exp(-1.7 * t) + 0.70 * exp(-9.0 * t)) * (1.0 - smoothstep(0.75, 1.35, t)) : 1.0;
        float crescent = smoothstep(-hard, 0.25 * hard, in_ - edge) * inner * pow(lobe, 1.35) * smoothstep(5.0, 16.0, pixels);
        // A thread of it caught a second time, deeper in.
        float thread = lanternLine(in_ - edge - 0.62 * deep - 0.035 * pixels * uneven, 0.011 * pixels, soft) * pow(lobe, 3.0) * smoothstep(24.0, 60.0, pixels);
        // The outer wall's image, squeezed the nearer the rim it stands.
        vec3 mirrored = reflect(ray, normal), toward = vLanternAt[j].xyz - point;
        float gone = length(toward), apart = acos(clamp(dot(mirrored, toward / max(gone, 1e-4)), -1.0, 1.0));
        float across_ = 0.40 * vLanternAt[j].w / max(gone, 1e-3), foot = (1.7 + soft) / (max(pixels, 1.0) * max(facing, 0.2)), size = across_ * across_ + foot * foot;
        float image = exp(-apart * apart / size) * min((across_ * across_ + 0.25 * foot * foot) / size, 1.0) * (0.10 + 0.90 * pow(1.0 - facing, 2.0)) * smoothstep(3.0, 9.0, pixels);
        // Across the hollow: a thin arc in from the rim, and the rim's own faint answer.
        float arc = lanternLine((r - 0.850 + 0.02 * uneven) * pixels, 0.009 * pixels, soft) * across + 0.55 * lanternLine(in_ - max(0.012 * pixels, 0.9), 0.008 * pixels, soft) * across;
        vec3 hot = mix(light, vec3(max(light.r, max(light.g, light.b))) * vec3(1.0, 0.93, 0.82), 0.58);
        sum += (hot * skin * 2.4 + (mix(light, hot, inner * lobe) * crescent * (3.2 + 2.6 * inner * lobe * lobe) + hot * thread * 0.9) * uneven) * rim * here
             + (hot * image * 3.4 + light * arc * 0.50 * mix(1.0, 0.45, smoothstep(0.3, 0.95, front))) * whole;
        // Too small for any of that: one soft point of the light, more on its own side.
        float tiny = 1.0 - smoothstep(3.0, 9.0, pixels);
        sum += light * tiny * whole * (0.20 + 0.65 * lobe) * smoothstep(0.0, 0.9, r + 0.25);
    }
    // Many lanterns close by make it bright, never white all over.
    float top = max(sum.r, max(sum.g, sum.b));
    return sum * (3.4 * (1.0 - exp(-top / 3.4)) / max(top, 1e-4));
}
"""


def _put(text: str, old: str, new: str, count: int = 1) -> str:
    if text.count(old) != count:
        raise ValueError(f"the lanterns' light goes in {count} time(s) at: {old!r}, found {text.count(old)}")
    return text.replace(old, new)


def _wrapped(vertex: str, declares: str, after: str) -> str:
    """A vertex stage whose own main runs whole, ``after`` it unless it drew nothing."""
    return (_put(vertex, _MAIN, declares + "void ebUnlitMain() {")
            + _MAIN + "\n    ebUnlitMain();\n" + after + "}\n")


def lit_glass_vertex(vertex: str, cluster: bool) -> str:
    ball = "vBound" if cluster else "vSphere"
    return _wrapped(vertex, CHOICE_GLSL, f"""    for (int j = 0; j < 4; ++j) vLanternAt[j] = vLanternLight[j] = vec4(0.0);
    if (gl_Position.z <= gl_Position.w) lanternsFor({ball});
""")


def lit_glass_fragment(fragment: str, cluster: bool) -> str:
    """The glass's own fragment (either layer) with the lanterns' light on it: added to its light, never to its cover."""
    text = _put(fragment, _MAIN, GLASS_GLSL + _MAIN)
    soft = "0.0\n#ifdef EB_CLEAR_GLASS\n        + glassSoft\n#endif\n#ifdef NEAR_LAYER\n        + 0.35 * vLensCircle\n#endif\n        "
    haze = "\n    ebLantern *= exp(-uAbsorb * 0.5 * length({at}));\n"
    if cluster:
        text = _put(text, "    if (uDiag == 5) shaded = vec4(vec3(coverage), 1.0);\n",
                    f"    ebLantern = lanternsOnGlass(normal, ray, rayOrigin + point, tangent, localPixels, {soft}, vInfo.z);"
                    + haze.format(at="point") + "    if (uDiag == 5) shaded = vec4(vec3(coverage), 1.0);\n")
        text = _put(text, "    float alpha = shaded.a * coverage * opacity;\n",
                    "    float alpha = shaded.a * coverage * opacity;\n    ebLantern *= coverage * opacity;\n")
    else:
        bead = "    if (vExtra.y > 2.5 && vExtra.y < 3.5) {\n"
        text = _put(text, bead, f"    ebLantern = lanternsOnGlass(normalize(front - vSphere.xyz), ray, front, vSphere, pixels, {soft}, vExtra.x)"
                    " * coverage * vOpacity * vExtra.z;" + haze.format(at="front") + bead)
        for old in ("sceneTransparent(light * alpha + lit, ", "sceneTransparent(light * alpha, "):
            text = _put(text, old, old.replace("light * alpha", "light * alpha + ebLantern"))
    for old, new in (("sceneTransparent(shaded.rgb * alpha + lit, ", "sceneTransparent(shaded.rgb * alpha + lit + ebLantern, "),
                     ("sceneTransparent(shaded.rgb * alpha, ", "sceneTransparent(shaded.rgb * alpha + ebLantern, "),
                     ("(shaded.rgb * alpha + lit) * uNearGain", "(shaded.rgb * alpha + lit + ebLantern) * uNearGain"),
                     ("sceneDefocusWrite(shaded.rgb * alpha * uNearGain", "sceneDefocusWrite((shaded.rgb * alpha + ebLantern) * uNearGain")):
        text = _put(text, old, new)
    return _put(text, "vec3 emitted = ", "vec3 emitted = ebLantern * 0.22 + ", 2)


# --- the light on everything else -----------------------------------------------------------------------------------

#: Irradiance of the soft lights at a place (``lighting.SOFT_LIGHT_GLSL``'s form over the lanterns' buffer). ``wrap``: how
#: far round the light still reaches (0 a face, 1 a thing lit through from every side). Bounded: the soft radius is never 0.
IRRADIANCE_GLSL = LIGHTS_GLSL + """
vec3 lanternsAt(vec3 place, vec3 normal, float wrap) {
    vec3 sum = vec3(0.0);
    float reach = lanternRows[0].y;
    int count = min(lanternLights(), LANTERN_LIGHTS);
    for (int i = 0; i < count; ++i) {
        vec4 light = lanternRows[FIRST_LIGHT + LIGHT_ROWS * i];
        vec3 delta = light.xyz - place;
        float d2 = dot(delta, delta) + max(light.w, 1e-3), away = sqrt(d2);
        sum += lanternRows[FIRST_LIGHT + LIGHT_ROWS * i + 3].rgb * max((dot(normal, delta) / away + wrap) / (1.0 + wrap), 0.0) / d2
             * exp(-away / (1.6 * reach));
    }
    return sum / 3.14159265359;
}
"""


def lit_specks_vertex(vertex: str) -> str:
    """Specks close to a lantern shine in its colour: each takes the light where it is, a small round thing."""
    text = _put(vertex, _MAIN, IRRADIANCE_GLSL + _MAIN)
    line = "    vColour = tint * aLook.x * phase * energy * uSpecks;\n"
    return _put(text, line, line + "    vColour += lanternsAt(aPoint.xyz, vec3(0.0), 1.0) * (0.25 + aLook.x) * energy * uSpecks * 0.9;\n")


def lit_solid(vertex: str, fragment: str, kind: str) -> tuple[str, str]:
    """The habitat's rock, stalk or leaf with the lanterns' light on it, worked out at its vertices: a lantern is soft and
    never on the rock itself, so between two of them the light is all but straight."""
    normal, wrap = {"rock": ("vNormal", 0.15), "stem": ("vToward", 0.6), "leaf": ("vNormal", 1.0)}[kind]
    vertex = _wrapped(vertex, IRRADIANCE_GLSL + "out vec3 vLanternLit;\n",
                      f"    vLanternLit = lanternsAt(vWorld, {normal}, {wrap});\n")
    fragment = _put(fragment, _MAIN, "in vec3 vLanternLit;\n" + _MAIN)
    if kind == "rock":
        return vertex, _put(fragment, "habitatSolid(colour, vWorld);", "habitatSolid(colour + stone * vLanternLit * 6.0, vWorld);")
    return vertex, _put(fragment, ", vWorld, cover);", " + uKelpColour * vLanternLit * 0.55, vWorld, cover);")


__all__ = ["BUFFER", "BUFFER_BYTES", "CHAIN", "COLONIES", "DRAW_FRAGMENT", "DRAW_VERTEX", "HIT_RUN", "LANTERNS",
           "LIGHTS", "LIGHT_BINDING", "LIGHT_ROWS", "LINKS", "LINK_ROWS", "PATH", "compute_texts", "lit_glass_fragment", "lit_glass_vertex",
           "lit_solid", "lit_specks_vertex"]
