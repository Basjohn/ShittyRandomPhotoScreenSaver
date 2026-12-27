"""Extruded Bubble's drifting ice (N6.8): uneven, worn lumps that travel with the bubbles, leave a trail of dust in the water
and dissolve on their way.

Nothing is stored: a lump's size, pace, shape and axis come from its number, where it crosses the water from which time it
sets out, and how far it has come from the stream's own travel. So it goes where the bubbles go and turns with the stream.
Many are small and few large, the large ones slower, and none grows by coming near the eye. ``lumpPath`` is the way it goes, a
line along the stream with a slow sway across it.

**The trails** (Ice Dust). A grain of dust is shed on the lee side and stays in the water where it was left, on ``lumpPath`` as
the lump went it; when the trail has left it behind it is shed anew. They stand close behind the lump and thin out down the way,
most of them in fine streams that curl and cross (``streamAt``). The water they came through turns on for a while: eddies left to one side and the other carry the dust round (``stirred``).
Every bubble has a smaller trail behind it, on the way the stream carried it (``WAKE_VERTEX``), and tiny bubbles drift free
through all of the water, near and far.

**The water a lump moves** (``TROUGH_VERTEX``) stands behind it as a trough that winds from side to side and closes: nothing of
its own is drawn. It bends the water, the rays and the surface seen through it, never a lump or the dust, and gathers their light
at its sides.

**The shape** is a broken block whose planes have worn away into one another, no edge sharp, no face flat and no point
(``lumpReach``). It is whole where it sets out. On its way the hollows deepen and it shrinks, and it is gone before the stream
ends, each at a place of its own. It turns about one axis of its own, so that it is seen within a few seconds, the large ones
slowest, by an angle that is summed step by step (Chunk Rotation), so a change of the setting never makes one jump.

They are drawn into the scene before the glass, so the bubbles bend them, and they hide and are hidden as solid things are.
They are drawn as the sheet is: wet and clear, worn into cups, each of which bends the sight its own way through the lump and
out of its far side, into the water, the day above it or the sun. A piece as small as this takes hardly any light away
(``PALE``): it is lighter than the water behind it, its heart milk, its sides clear, its ridges and its rim thin and white, all of
it the brighter toward the sun.
"""
from __future__ import annotations

import math
from functools import lru_cache

from core.extruded_ice import MIDDLE, WAYS, WINDS
from widgets.spotify_visualizer.extruded_bubble_drift import COURSE_AXIS, COURSE_PLACES, carried
from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_ice_body import ICE_BODY_GLSL
from rendering.gl_programs.extruded_bubble_program import EB_SAMPLERS
from rendering.gl_programs.extruded_bubble_water_glsl import BASIN_MEDIUM_GLSL, SHAFT_SAMPLING_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.steady_clock import PACES

#: The most lumps under way at once (half of them stand out of the picture), the sides and rings of one's mesh, and the
#: grains of one's trail.
LUMPS, SIDES, RINGS = 72, 60, 34
GRAINS = 5200
LUMP_VERTICES, DUST_INSTANCES = 6 * SIDES * RINGS, LUMPS * GRAINS

#: The block: the camera and the water by the names the record and the settings already give the other programs, and its own
#: (``ice_drift``: how far the stream has come and how long the lumps have turned, each a steady clock; ``ice_chunks``: how
#: many, quiet and loud; ``ice_dust``: how dense the trails).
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
    vec4 ice_dust;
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
// The day in the water round a place: it comes down through the whole sheet, less of it the deeper, and more toward the sun.
vec3 iceSun(vec3 at) {
    vec3 off = at - vec3(uLightPlace.x, backdrop_u_surface_y, uLightPlace.z);
    return mix(backdrop_u_sky_tint, vec3(1.0), 0.80) * exp(-0.035 * max(backdrop_u_surface_y - at.y, 0.0)) * (uLightPlace.w > 0.0 ? 0.62 + 0.55 * exp(-dot(off, off) / 420.0) : 0.80);
}
"""

_SHAPE_GLSL = """
vec4 chances(int lump, int life, uint salt) {
    return vec4(skyLattice2(ivec2(lump, life), salt), skyLattice2(ivec2(lump, life), salt + 1u), skyLattice2(ivec2(lump, life), salt + 2u), skyLattice2(ivec2(lump, life), salt + 3u));
}
// How far a lump reaches along a unit direction in it: a broken block, its planes worn into one another, the more the further
// it has come. The planes stand all round it, each a little out of its place, so it is never long and never comes to a point.
const int PLANES = 10;
float lumpReach(vec3 q, int shape, float worn) {
    float hard = mix(5.0, 4.0, worn), sum = 0.0;
    for (int k = 0; k < PLANES; ++k) {
        vec4 own = chances(shape, k, 871u);
        float up = 1.0 - (2.0 * float(k) + 1.0) / float(PLANES), round_ = 2.3999632 * float(k) + 1.1 * own.x;
        vec3 faces = normalize(vec3(sqrt(max(1.0 - up * up, 0.0)) * vec2(cos(round_), sin(round_)), up).xzy + 0.62 * (own.yzw - 0.5));
        sum += pow(max(dot(q, faces), 0.0) / mix(0.70, 1.0, fract(own.x * 7.0 + own.w)), hard);
    }
    vec3 off = vec3(float(shape) * 3.7, float(shape) * 1.9, 5.3);
    float reach = min(pow(max(sum, 1e-6), -1.0 / hard), 1.16);
    // Hollows melt into it on its way, and its skin is never quite even.
    reach *= 1.0 - mix(0.05, 0.30, worn) * smoothstep(0.50, 0.85, skyNoise3(q * 1.5 + off, 811u)) + 0.42 * (skyNoise3(q * 2.1 + off, 812u) - 0.5) + 0.20 * (skyNoise3(q * 4.3 + off, 813u) - 0.5) + 0.014 * (skyNoise3(q * 11.0 + off, 814u) - 0.5);
    // Two bites out of it, and pits all over: no side is like another.
    for (int k = 0; k < 2; ++k) {
        vec4 own = chances(shape, k, 877u);
        reach *= 1.0 - mix(0.10, 0.32, own.w) * smoothstep(mix(0.45, 0.80, fract(own.w * 5.0)), 1.0, dot(q, normalize(own.xyz * 2.0 - 1.0 + vec3(0.01, 0.02, 0.0))));
    }
    reach *= 1.0 - mix(0.05, 0.10, worn) * smoothstep(0.52, 0.80, skyNoise3(q * 4.6 + off, 817u)) - 0.022 * smoothstep(0.60, 0.85, skyNoise3(q * 10.0 + off, 818u));
    return max(reach, 0.28);
}
"""

#: ``core.extruded_ice.own_way`` for the lumps: beside the bubbles' ways, and never in the middle.
OWN_WAY_GLSL = f"""
const float WAYS = {float(WAYS)}, WINDS = {WINDS}, MIDDLE = {MIDDLE};
""" + """
vec2 ownWay(vec2 at) {
    float out_ = sqrt(dot(at, at) + MIDDLE * MIDDLE), turn = ((at.x == 0.0 && at.y == 0.0 ? 0.0 : atan(at.y, at.x)) / 6.2831853 + WINDS * out_) * WAYS;
    float angle = ((floor(turn) + 0.5 * fract(turn) + 0.5) / WAYS - WINDS * out_) * 6.2831853;
    return out_ * vec2(cos(angle), sin(angle));
}
"""
#: How far up its way a body sets out at most where Drift goes steadily one way (units).
EASES = 9.0
#: The stream's two sides, as the bubbles have them (``stream_basis``), and Drift for what is never stored: the course's rows
#: (``DriftCourse``) and what a body of ``phase`` is carried by them (``carried``), across the stream and in depth.
DRIFT_COURSE_GLSL = f"""
layout(std430, binding = 6) readonly buffer EbIceCourse {{ vec4 iceCourse[]; }};
const int COURSE_PLACES = {COURSE_PLACES};
const float COURSE_AXIS = {COURSE_AXIS}, EASES = {EASES};
""" + """
vec3 streamSide(vec3 stream) { return dot(stream.xy, stream.xy) > 1e-12 ? normalize(cross(stream, vec3(0.0, 0.0, 1.0))) : vec3(1.0, 0.0, 0.0); }
// How far the stream has come since the course's newest place, by the clock the lumps go by.
float courseNow() { return clockRound(clockRuns(ice_drift.xy, 1.0) - iceCourse[0].x); }
mat4 courseRows(int at) { return mat4(iceCourse[1 + 4 * at], iceCourse[2 + 4 * at], iceCourse[3 + 4 * at], iceCourse[4 + 4 * at]); }
// The sums when the stream had come to ``reached`` past the newest place (below 0: before it).
mat4 courseAt(float reached) {
    if (reached >= 0.0) return courseRows(1) + (courseRows(0) - courseRows(1)) * (iceCourse[0].y > 0.0 ? clamp(reached / iceCourse[0].y, 0.0, 1.0) : 1.0);
    float place = min(-reached / iceCourse[0].z, float(COURSE_PLACES) - 1.0);
    int low = min(int(place), COURSE_PLACES - 2);
    return courseRows(1 + low) + (courseRows(2 + low) - courseRows(1 + low)) * (place - float(low));
}
vec2 carried(mat4 sums, float phase, vec2 from) {
    float lag = 0.35 * sin(phase), side = sums[0].x * cos(phase) + sums[0].y * sin(phase) + sums[0].z * cos(2.1 * phase) + sums[0].w * sin(2.1 * phase);
    side += sums[1].z + sums[2].x * cos(phase) + sums[2].y * cos(lag) - sums[2].z * sin(lag);
    float down = sums[1].x * cos(1.7 * phase) + sums[1].y * sin(1.7 * phase) + sums[1].w + sums[2].x * sin(phase) + sums[2].w * cos(lag) - sums[3].x * sin(lag);
    if (sums[3].y == 0.0 && sums[3].z == 0.0) return vec2(side, down);
    float out_ = max(length(from), COURSE_AXIS), wide = max(out_ + sums[3].z, COURSE_AXIS) / out_, angle = sums[3].y * (abs(sums[3].z) > 1e-4 ? log(wide) / sums[3].z : 1.0 / out_);
    return vec2(side, down) + (mat2(cos(angle), sin(angle), -sin(angle), cos(angle)) * wide - mat2(1.0)) * from;
}
// Where drift goes steadily one way a body sets out as far up its way as it will be taken down it in half its time, and where it
// winds outward so much nearer to the axis, so that no part of the water is left empty. ``from``: where it would set out without;
// ``born``: where the stream was then; ``lasts``: how far it comes in the body's time; ``share``: how much Drift moves it.
vec2 courseEased(vec2 from, float born, float lasts, float share) {
    mat4 goes = (courseAt(born + 0.75) - courseAt(born - 2.25)) * (0.5 * share * lasts / 3.0);
    vec2 back = goes[1].zw;
    if (goes[3].z == 0.0 && back == vec2(0.0)) return from;
    float out_ = max(length(from), COURSE_AXIS);
    return from * (out_ / (out_ + max(goes[3].z, 0.0))) - back * min(1.0, EASES / max(length(back), 1e-6));
}
"""
_PATH_GLSL = OWN_WAY_GLSL + DRIFT_COURSE_GLSL + f"""
const int LUMPS = {LUMPS}, SIDES = {SIDES}, RINGS = {RINGS}, GRAINS = {GRAINS};
const float PACES = {float(PACES)};
""" + """
struct Lump { vec3 entry; vec3 stream; vec3 side; vec3 deep; vec4 sway; float whole; float gone; float pace; float full; float size; float near; float worn; float large; int life; vec2 from; float phase; float runs; float reached; mat4 born; };
// Where a lump is when it has come ``s`` units from where the stream comes in: what Drift has made of its way until then too, so
// what it left there stays there. The large ones, slower, are carried less.
vec3 lumpPath(Lump one, float s) {
    vec2 drifts = one.pace * carried(courseAt(one.reached + s / one.runs) - one.born, one.phase, one.from);
    return one.entry + one.stream * s + one.side * (one.sway.x * sin(0.43 * s + one.sway.z) + drifts.x) + one.deep * (one.sway.y * sin(0.31 * s + one.sway.w) + drifts.y);
}
// Many are small and few large, and of any number of them the same share: sizes, lanes and places on the way are dealt out in
// turn, so the large ones never stand together.
float lumpLarge(int lump) { return pow((float(bitfieldReverse(uint(lump) * 5u + 3u) >> 8) + 0.5) / 16777216.0, 3.6); }
// A lump under way (``size`` 0: none), and how far it has come.
Lump lumpUnderWay(int lump, out float come) {
    Lump one;
    // How many there are goes with the passage; one more or less grows or shrinks, it never appears.
    float share = (float(lump) + 0.5) / float(LUMPS), there = smoothstep(share - 0.10, share + 0.02, mix(ice_chunks.x, ice_chunks.y, ice_now.x) * 1.02) * ice_now.w;
    vec4 own = chances(lump, 0, 821u), kind = chances(lump, 0, 861u);
    // The large ones are slower.
    one.large = lumpLarge(lump);
    one.full = mix(0.12, 2.10, one.large);
    one.pace = mix(1.0, 0.70, sqrt(one.large)) * mix(0.92, 1.08, own.x);
    one.stream = normalize(specks_u_stream_world);
    one.side = streamSide(one.stream);
    one.deep = cross(one.stream, one.side);
    one.sway = vec4(mix(0.55, 0.28, one.large) * vec2(1.0, 0.7), 6.2831853 * kind.yz);
    one.whole = 2.0 * dot(abs(one.stream), backdrop_u_world_half);
    float way = clockTurns(ice_drift.xy, one.pace / one.whole, 7.0 * float(lump) + 0.5385973 * float(lump) + 0.06 * own.y), along = fract(way);
    one.life = int(way);
    come = along * one.whole;
    vec4 where_ = chances(lump, one.life, 831u);
    // Where it crosses the middle of the water; from there back to where the stream comes in.
    // Each has a lane of its own, evenly spread over the water and a little otherwise each time, so no two crowd one another.
    vec3 lane = fract(vec3(0.8566749, 0.7338919, 0.6287067) * float(lump) + 0.37);
    vec3 at = (fract(lane + 0.16 * (where_.xyz - 0.5)) * 2.0 - 1.0) * backdrop_u_world_half;
    one.phase = 6.2831853 * kind.w;
    one.runs = floor(one.pace / one.whole * PACES + 0.5) / PACES * one.whole;     // its pace as the clock keeps it
    one.reached = courseNow() - come / one.runs;               // when it set out, by the course
    one.born = courseAt(one.reached);
    vec2 crosses = courseEased(ownWay(vec2(dot(at, one.side), dot(at, one.deep))), one.reached, one.whole / one.runs, one.pace);
    one.from = crosses;
    one.entry = backdrop_u_world_center + one.side * crosses.x + one.deep * crosses.y - one.stream * 0.5 * one.whole;
    // It is whole at first, and gone at a place of its own.
    one.gone = mix(0.62, 0.97, where_.w);
    one.worn = smoothstep(0.15, one.gone, along);
    one.size = one.full * there * smoothstep(0.0, 0.05, along) * sqrt(max(1.0 - smoothstep(0.35 * one.gone, one.gone, along), 0.0));
    vec3 now = lumpPath(one, come);
    one.size *= smoothstep(backdrop_u_surface_y - 1.2, backdrop_u_surface_y - 2.6, now.y);      // none stands in the sheet
    float far = -(specks_u_world_to_view * (now - specks_u_eye)).z;
    one.near = min(1.0, mix(0.030, 0.145, one.large) * far / max(one.size, 1e-3));                    // so much smaller for standing near the eye, and its trail
    one.size *= one.near * smoothstep(3.0, 6.0, far);
    if (there <= 0.0 || one.size < 0.01) one.size = 0.0;
    return one;
}
"""


def _chances(lumps, life, salt):
    """``chances`` of these lumps."""
    import numpy as np

    from rendering.gl_programs.scene3d_sky import sky_lattice2

    return sky_lattice2(lumps[..., None], life[..., None], salt + np.arange(4))


@lru_cache(maxsize=2)
def _lumps_of(along: tuple):
    """What of the lumps never changes while the stream goes this way."""
    import numpy as np

    from core.constants.extruded_bubble_world import WORLD_HALF

    from widgets.spotify_visualizer.extruded_bubble_geometry import stream_basis

    n, along = np.arange(LUMPS), np.asarray(along) / math.hypot(*along)
    side = np.asarray(stream_basis(along)[0])
    own, kind = (_chances(n, np.zeros(LUMPS, int), salt) for salt in (821, 861))
    dealt = np.array([int(f"{(5 * k + 3) & 0xFFFFFFFF:032b}"[::-1], 2) >> 8 for k in range(LUMPS)])
    large = ((dealt + 0.5) / 16777216.0) ** 3.6
    whole = 2.0 * float(np.abs(along) @ np.asarray(WORLD_HALF))
    pace = np.floor((1.0 - 0.30 * np.sqrt(large)) * (0.92 + 0.16 * own[:, 0]) / whole * PACES + 0.5) / PACES       # as the clock keeps it
    lane = (np.array([0.8566749, 0.7338919, 0.6287067]) * n[:, None] + 0.37) % 1.0
    return along, side, np.cross(along, side), whole, pace, 7.5385973 * n + 0.06 * own[:, 1], lane, large, 0.55 - 0.27 * large, math.tau * kind, (1.0 - 0.30 * np.sqrt(large)) * (0.92 + 0.16 * own[:, 0])


class LumpsUnderWay:
    """Where the lumps are when the stream has come so far, and how large: ``lumpUnderWay`` and ``lumpPath`` on the CPU, for the
    loud handle of Ice Chunks. The bubbles keep clear of the lumps when they set out. ``all_of_them``: those this handle never
    shows too (else they are left out). Where one crosses the water is reckoned once each time it sets out."""

    def __init__(self, direction, loud: float, all_of_them: bool = False) -> None:
        import numpy as np

        self.asked = (tuple(direction), loud)
        self._along, self._side, self._deep, self._whole, *each = _lumps_of(tuple(map(float, direction)))
        share, large = (np.arange(LUMPS) + 0.5) / LUMPS, each[3]
        many = (0.12 + 1.98 * large) * _eased(share - 0.10, share + 0.02, 1.02 * float(loud))
        self._which = np.arange(LUMPS) if all_of_them else np.flatnonzero(many)
        self._pace, self._begun, self._lane, _large, self._sway, self._kind, self._own = (v[self._which] for v in each)
        self._many, self.most = many[self._which], (0.030 + 0.115 * large)[self._which]   # the most of its distance each is ever seen wide
        self._axes, self._life = np.stack([self._side, self._deep, self._along]), np.empty((0, 0), np.int64)

    def _cross(self, new) -> None:
        """The lumps that have set out anew: where they cross, and where on their way they are gone."""
        import numpy as np

        from core.constants.extruded_bubble_world import WORLD_HALF

        _way, which = np.nonzero(new)
        where = _chances(self._which[which], self._life[new], 831)
        at = ((self._lane[which] + 0.16 * (where[..., :3] - 0.5)) % 1.0 * 2.0 - 1.0) * WORLD_HALF
        u, v = at @ self._side, at @ self._deep
        out = np.sqrt(u * u + v * v + MIDDLE * MIDDLE)
        turn = (np.arctan2(v, u) / math.tau + WINDS * out) * WAYS
        lie = np.floor(turn)
        angle = ((lie + 0.5 * (turn - lie) + 0.5) / WAYS - WINDS * out) * math.tau
        self._across[new], self._down[new], self._gone[new] = out * np.cos(angle), out * np.sin(angle), 0.62 + 0.35 * where[..., 3]

    def _drifted(self, course, travel, s):
        """Where they cross now that Drift has carried them (``lumpPath``): from the course as it is, also for a time to come."""
        import numpy as np

        pace = self._pace * self._whole
        born = travel - s / pace
        own, across, down = self._own, self._across, self._down
        if course.steady():
            goes = (course.at(born + 0.75, slice(6, 15)) - course.at(born - 2.25, slice(6, 15))) * (own * 0.5 * self._whole / pace / 3.0)[..., None]
            out = np.maximum(np.hypot(across, down), COURSE_AXIS)
            nearer, hold = out / (out + np.maximum(goes[..., 8], 0.0)), np.minimum(1.0, EASES / np.maximum(np.hypot(goes[..., 0], goes[..., 1]), 1e-6))
            across, down = across * nearer - goes[..., 0] * hold, down * nearer - goes[..., 1] * hold
        aside, inward = carried(course.at(travel) - course.at(born), self._kind[:, 3], across, down)
        return across + own * aside, down + own * inward

    def at(self, travel, course=None):
        """Places (each way, each lump, 3) and half widths (0: none) at one or more ways the stream has come (units). Those close
        under the surface are there too, where the shader has none. ``course``: what Drift has done (``DriftCourse``)."""
        import numpy as np

        from core.constants.extruded_bubble_world import WORLD_CENTER

        way = (np.asarray(travel, float).reshape(-1, 1) * self._pace + self._begun) % 1024.0
        life = way.astype(np.int64)
        on = way - life
        if self._life.shape != life.shape:
            self._life = np.full(life.shape, -1)
            self._across, self._down, self._gone = np.zeros((3, *life.shape))
        new = life != self._life
        if new.any():
            self._life = life
            self._cross(new)
        s = on * self._whole
        across, down = (self._across, self._down) if course is None else self._drifted(course, np.asarray(travel, float).reshape(-1, 1), s)
        aside = across + self._sway * np.sin(0.43 * s + self._kind[:, 1])
        inward = down + 0.7 * self._sway * np.sin(0.31 * s + self._kind[:, 2])
        places = np.stack([aside, inward, s - 0.5 * self._whole], -1) @ self._axes + WORLD_CENTER
        return places, self._many * _eased(0.0, 0.05, on) * np.sqrt(np.maximum(1.0 - _eased(0.35 * self._gone, self._gone, on), 0.0))


def _eased(low, high, x):
    """``smoothstep`` of arrays."""
    import numpy as np

    t = np.minimum(np.maximum((x - low) / (high - low), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


#: How long a lump's trail is.
_TRAIL_GLSL = """
float lumpTrail(Lump one) { return 9.2 * one.full; }                  // so many of its half widths: a small one's is short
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
    vec3 halfs = one.size * vec3(1.15, mix(0.72, 1.0, two.y), mix(0.75, 1.05, two.z));
    // Its own axis, a quarter round in 3 to 7 seconds, the large ones slowest.
    vec3 axis = normalize(three.xyz * 2.0 - 1.0 + vec3(0.01, 0.02, 0.0));
    float pace = 6.2831853 / mix(12.0, 28.0, clamp(sqrt(one.large) + 0.35 * (two.w - 0.5), 0.0, 1.0)), angle = 0.5 * (clockAngle(ice_drift.zw, pace) + 6.2831853 * three.w);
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

_SKIN_GLSL = """
const float SPREAD = 1.15;                                   // how bright the light that spreads in a lump is
const vec3 PALE = vec3(0.32, 0.12, 0.07);                    // what a way of 1 through a lump takes out of the light
// Cups worn into the skin, each a bowl round its own middle, that meet in ridges (how the skin rises, how near a ridge is; cells).
vec4 cups(vec3 p, uint seed) {
    ivec3 home = ivec3(floor(p));
    float best = 9.0, next = 9.0;
    vec3 rise = vec3(0.0);
    for (int k = 0; k < 27; ++k) {
        ivec3 c = home + ivec3(k % 3, (k / 3) % 3, k / 9) - 1;
        float wide = mix(0.72, 1.25, skyLattice3(c, seed + 3u));
        vec3 off = p - vec3(c) - 0.5 - 0.40 * (vec3(skyLattice3(c, seed), skyLattice3(c, seed + 1u), skyLattice3(c, seed + 2u)) * 2.0 - 1.0);
        float d = length(off) / wide;
        if (d < best) { next = best; best = d; rise = 2.0 * off / (wide * wide); } else next = min(next, d);
    }
    return vec4(rise, next - best);
}
// The skin turned by its cups: ``n`` the lump's own (world), ``rise`` theirs (world).
vec3 cupped(vec3 n, vec3 rise, float deep) { return normalize(n - deep * (rise - n * dot(n, rise))); }
// What is seen past the ice along a way: the water, the day over it, and the sun, one and the same for all of the scene.
vec3 seenPast(vec3 way, vec3 toSun, vec3 sun) {
    vec3 lobe = exp(-(1.0 - dot(way, toSun)) * vec3(5.0, 38.0, 330.0));
    return basinMedium(way, 0.0) + sun * (0.05 + 0.42 * smoothstep(-0.5, 0.8, way.y) + 0.45 * lobe.x + 1.3 * lobe.y + 4.0 * lobe.z);
}
"""

LUMP_FRAGMENT = "#version 460 core\nlayout(location = 0) out vec4 FragColor;\nlayout(location = 1) out vec4 Emission;\n" + _BLOCK + """
layout(binding = 4) uniform sampler2D uShafts;
layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vWay;
layout(location = 2) flat in vec4 vTurn;
layout(location = 3) flat in vec4 vLump;
layout(location = 4) flat in vec4 vKind;
""" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + BASIN_MEDIUM_GLSL + ICE_BODY_GLSL + _LIGHT_GLSL + _SHAPE_GLSL + _SKIN_GLSL + """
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
    vec3 toLight = uLightPlace.w > 0.0 ? normalize(uLightPlace.xyz - vKind.xyz) : uSunBelow, toSun = uLightPlace.w > 0.0 ? normalize(vec3(uLightPlace.x, backdrop_u_surface_y, uLightPlace.z) - uEye) : uSunBelow, sun = iceSun(vKind.xyz);
    // Wet, and worn into a few wide cups; what a pixel cannot hold is let go.
    float each = clamp(vLump.x / 0.42, 2.0, 3.6), keep = 1.0 - smoothstep(0.30, 0.95, length(fwidth(here)) * each);
    vec4 near_ = cups(here * each + float(shape), 821u), fine = cups(here * each * 2.3 + float(shape), 825u);
    vec3 wet = cupped(n, turned(vTurn, near_.xyz + 0.18 * fine.xyz), 0.34 * keep);
    // The sight goes in, through and out of the far side, bent by the cups of both.
    vec3 bent = refract(ray, wet, 1.0 / 1.12), through = normalize(turned(back, bent) / vLump.xyz);
    float chord = clamp(-2.0 * dot(here, through), 0.0, 2.2), thick = mix(0.75, 1.55, clamp(vLump.x / 1.4, 0.0, 1.0)), way = chord * thick;
    vec3 exit_ = here + chord * through;
    vec4 far_ = cups(exit_ * each + float(shape), 821u);
    vec3 leaves = cupped(normalize(turned(vTurn, exit_ / vLump.xyz)), turned(vTurn, far_.xyz), 0.42 * keep), out_ = refract(bent, -leaves, 1.12);
    if (dot(out_, out_) < 1e-6) out_ = reflect(bent, -leaves);
    // The day that has spread in it: the most of its light, more on the side toward the sun and
    // from above, in clouds that turn with it. Over that what one sees through it, the clearer it is the more.
    float faces = dot(n, toLight), lit = smoothstep(-0.75, 0.95, 0.70 * faces + 0.20 * n.y + 0.14 * dot(wet, toLight));
    vec3 half_ = here + 0.30 * chord * through, lobe = exp(-(1.0 - dot(ray, toSun)) * vec3(5.0, 38.0, 330.0));
    float clouds = 0.60 * skyNoise3(half_ * 1.9 + float(shape), 815u) + 0.28 * skyNoise3(half_ * 4.6 + float(shape), 816u) + 0.12 * skyNoise3(half_ * 11.0 + float(shape), 819u);
    float milk = clamp(mix(0.10, 0.60, fract(float(shape) * 0.618)) + 2.2 * (clouds - 0.5), 0.0, 1.0), thinner = way * mix(1.25, 0.75, smoothstep(0.0, 0.40, near_.w) * keep + 0.5 * (1.0 - keep));
    // A piece as small as this is pale: its way takes hardly any light out of the day, a little red, and most of what one sees is
    // the water behind it. Its heart is milk, soft and white; its thin sides are clear.
    float heart = smoothstep(0.15, 1.25, thinner) * milk;
    vec3 colour = sun * exp(-PALE * (0.25 + thinner)) * vec3(0.82, 0.93, 1.0) * (0.10 + 0.95 * heart + 0.30 * lobe.x * heart) * mix(0.18, 2.10, lit) * SPREAD;
    colour += seenPast(out_, toSun, sun) * exp(-PALE * (0.20 + way)) * mix(1.10, 0.45, heart) * mix(0.75, 1.20, lit);
    // The net the cups of its far side gather hangs in it, uneven, brightest where the sun stands behind it; and a healed crack.
    float uneven = skyNoise3(exit_ * 2.6 + float(shape), 820u), broad = mix(0.35, 2.6, uneven * uneven), ahead = 0.45 + 0.75 * smoothstep(-0.2, 0.9, dot(bent, toLight));
    float gathers = keep * (exp(-far_.w / (0.030 * broad)) + 0.32 * exp(-far_.w / (0.16 * broad))) * mix(0.30, 1.7, uneven);
    // The ridges of its near side catch the light too, thin and white.
    gathers += 0.55 * keep * exp(-near_.w / 0.028) * smoothstep(0.30, 0.75, skyNoise3(here * 2.2 + float(shape), 824u));
    float crack = abs(skyNoise3(half_ * 1.3 + float(shape), 823u) - 0.5), healed = 0.8 * exp(-crack / 0.010) + 0.35 * exp(-crack / 0.050);
    colour += sun * (gathers * ahead * 2.4 * vec3(0.88, 0.98, 1.0) + healed * vec3(0.62, 0.90, 1.0) * 0.35) * mix(0.30, 1.60, lit);
    // The sun on its wet skin, and a thin rim, the brightest toward the light.
    float facing = clamp(-dot(ray, wet), 0.0, 1.0);
    vec3 aside = wet + ray * facing;
    colour += sun * iceThrough(0.15) * iceGlint(ray, 0.95 * aside, toSun) * 1.3;
    float rim = pow(1.0 - clamp(-dot(ray, n), 0.0, 1.0), 3.5), toward = 0.5 + 0.5 * faces;
    colour += (sun * iceThrough(0.12) * (0.30 + 2.5 * toward * toward) + basinMedium(reflect(ray, n), 0.0) * 0.5) * rim;
    colour *= uLightStrength;
    // The water before it, with the light that stands in it.
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, backdrop_u_frame_size), allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / backdrop_u_frame_size, allocation, backdrop_u_shaft_content_px)).r;
    float shafts = backdrop_u_rays * (backdrop_u_ray_cut > 0.0 ? s * smoothstep(backdrop_u_ray_cut * 0.6, backdrop_u_ray_cut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
    float far = distance(vWorld, uEye);
    colour = waterMedium(colour, far * (0.045 + 0.011 * far), mix(backdrop_u_absorb, vec3(dot(backdrop_u_absorb, vec3(1.0 / 3.0))), 0.65), basinMedium(ray, shafts));
    FragColor = vec4(colour, 1.0);
    vec3 glow = max(colour - 1.2, 0.0) * 0.12;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""

#: What a grain of dust shares, a lump's and a bubble's: its size and light, and where its four corners stand.
_GRAIN_GLSL = """
layout(location = 0) out vec2 vCorner;
layout(location = 1) flat out vec4 vLook;           // its light, how much of a bubble it is (0: a grain)
// A grain at ``at``, ``age`` down its trail (0 .. 1), of a body as large as ``large`` (units), so much of it there.
void grainDrawn(vec3 at, vec4 own, float age, float large, float there) {
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye);
    float far = -seen.z, pixel = specks_u_pixel * max(far, 0.1);
    if (far < 0.5 || at.y > backdrop_u_surface_y - 0.1 || there <= 0.0) return;
    // Of every size: most are hardly there, fewer and fewer are larger, and the largest are little bubbles with a rim. Larger
    // beside a larger body, finer down the trail.
    float radius = 0.0034 * pow(1.0 - 0.998 * own.x, -0.40) * mix(0.50, 1.40, smoothstep(0.0, 0.8, large)) * mix(1.15, 0.65, age);
    radius = min(radius, min((own.x > 0.93 ? 0.0016 : 0.0012) * far, 0.004 + 0.045 * large));                                     // near the eye a grain stays a grain
    float bubble = own.x > 0.93 ? smoothstep(2.2, 4.0, radius / pixel) : 0.0;                     // too small to show a rim: a point of light
    float drawn = max(radius, 0.75 * pixel), kept = min(radius * radius / (drawn * drawn), 1.0);
    vec3 dim = exp(-backdrop_u_absorb * far * (0.03 + 0.005 * far));
    vCorner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    vLook = vec4(iceSun(at) * dim * there * kept * smoothstep(1.5, 4.0, far) * mix(mix(3.0, 9.0, own.w * own.w * own.w), 0.50, bubble) * backdrop_u_light_strength, bubble);
    // A grain is a flake: longer than wide, lying any way, where a pixel can show it. Only a little bubble is round.
    float lies = 6.2831853 * fract(own.y * 13.0 + own.w), flat_ = mix(1.0, mix(0.35, 0.85, own.z), smoothstep(1.0, 2.2, radius / pixel));
    vec2 corner = vCorner * drawn * mix(2.0, 1.0, bubble);
    if (own.x <= 0.93) corner = mat2(cos(lies), sin(lies), -sin(lies), cos(lies)) * (corner * vec2(1.0, flat_));
    gl_Position = specks_u_projection * vec4(seen + vec3(corner, 0.0), 1.0);
}
// One in ``MISTY`` is no grain but a breath of mist: the finest dust, soft, broad and faint, the broader the older.
const float MISTY = 0.07;
bool mist(vec3 at, vec4 a, vec4 own, float age, float large, float there) {
    if (fract(a.z * 37.0 + own.x * 11.0) > MISTY) return false;
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye);
    float far = -seen.z, wide = large * mix(0.14, 0.55, sqrt(age)) * mix(0.7, 1.3, own.y);
    if (far < 1.5 || at.y > backdrop_u_surface_y - wide || there <= 0.0 || wide < 2.0 * specks_u_pixel * far) return true;
    vCorner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    vLook = vec4(iceSun(at) * vec3(0.45, 0.85, 1.0) * exp(-backdrop_u_absorb * far * (0.03 + 0.005 * far)) * there * 0.10 * smoothstep(0.0, 0.08, age) * pow(1.0 - age, 1.5) * backdrop_u_light_strength, 0.0);
    gl_Position = specks_u_projection * vec4(seen + vec3(vCorner * wide, 0.0), 1.0);
    return true;
}
// The water behind a body, turning: eddies of two sizes, shed now to one side of its way and now to another, that stay in the
// water where they were left. What was shed with an eddy goes round in it, fast at first. ``s``: how far along the way (in the
// water, so an eddy never moves); ``off``: from the way; ``behind``: how long ago the body was here.
float stirRoll(int who) { return 6.2831853 * skyLattice2(ivec2(who, 7), 949u); }      // which way round its eddies leave a body
vec3 stirred(vec3 off, float s, float behind, float large, vec3 along, vec3 side, vec3 deep, int who) {
    vec3 moved = vec3(0.0);
    for (int scale = 0; scale < 2; ++scale) {
        float size = large * (scale == 0 ? 0.85 : 0.42), apart = 1.7 * size;
        int first = int(floor(s / apart - 0.5));
        for (int k = first; k < first + 2; ++k) {
            float roll = stirRoll(who) + (scale == 0 ? 0.9 : 3.0) * (skyLattice2(ivec2(k & 65535, who), 951u + uint(scale)) - 0.5), hand = (k & 1) == 0 ? 1.0 : -1.0;
            vec3 aside = side * cos(roll) + deep * sin(roll);
            vec2 v = vec2(s - (float(k) + 0.5) * apart, dot(off, aside) - 0.55 * size * hand);
            float turn = hand * (scale == 0 ? 3.4 : 2.6) * (1.0 - exp(-behind / (1.6 * large))) * exp(-dot(v, v) / (0.55 * size * size));
            vec2 went = vec2(cos(turn) * v.x - sin(turn) * v.y, sin(turn) * v.x + cos(turn) * v.y) - v;
            moved += along * went.x + aside * went.y;
        }
    }
    return moved;
}
// What a body sheds goes in fine streams, each from a place of its own round the body's lee side. They curl and cross in the
// water, more the older they are, and a stream stays where it was left. ``k``: which; the place in the body's half widths.
vec2 streamAt(int who, int k, float s, float large, float age, vec2 jitter) {
    float round_ = 2.3999632 * float(k) + stirRoll(who), out_ = mix(0.25, 1.0, skyLattice2(ivec2(who, k), 953u)), at = s / max(large, 0.05), own = 7.31 * float(k) + 3.7 * float(who & 255);
    vec2 curls = vec2(skyNoise2(vec2(at * 0.70, own), 954u), skyNoise2(vec2(at * 0.70, own), 955u)) + 0.45 * vec2(skyNoise2(vec2(at * 2.4, own), 956u), skyNoise2(vec2(at * 2.4, own), 957u)) - 0.725;
    return vec2(cos(round_), sin(round_)) * out_ * mix(0.92, 0.42, smoothstep(0.0, 0.7, age)) + curls * mix(0.25, 1.25, smoothstep(0.0, 0.5, age)) + jitter * mix(0.045, 0.13, age);
}
// How wide a trail stands ``age`` down it, a share of its body's half width: broad behind the body, drawn together after it.
float trailWide(float age) { return mix(0.55, 0.36, smoothstep(0.0, 0.6, age)); }
// How long a grain lasts, a share of the trail: many are soon gone, a few go all the way, so the trail thins as it goes.
float grainLasts(float chance) { return mix(0.09, 1.0, chance * chance * mix(1.0, chance, 0.5)); }
"""

DUST_VERTEX = "#version 460 core\n" + _BLOCK + SCENE3D_WATER_GLSL + _LIGHT_GLSL + _SHAPE_GLSL + _PATH_GLSL + _TRAIL_GLSL + _GRAIN_GLSL + """
void main() {
    int lump = gl_InstanceIndex / GRAINS, grain = gl_InstanceIndex - lump * GRAINS;
    vCorner = vec2(0.0); vLook = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    // A small lump leaves a thin trail.
    if (float(grain) > float(GRAINS) * ice_dust.x * mix(0.14, 1.0, pow(lumpLarge(lump), 0.35))) return;
    float come;
    Lump one = lumpUnderWay(lump, come);
    if (one.size <= 0.0) return;
    vec4 a = chances(gl_InstanceIndex, 3, 901u), b = chances(gl_InstanceIndex, 5, 911u);
    // How far behind the lump: a grain stays where it was left while the lump goes on, and is shed anew past the trail's end.
    float reach = lumpTrail(one), behind = fract(a.x + clockFract(ice_drift.xy, one.pace / reach)) * reach, s = come - behind - 0.55 * one.size;
    float age = behind / reach / grainLasts(a.w);
    if (s < 0.2 || age >= 1.0) return;
    float angle = 6.2831853 * a.y, wide = one.full * trailWide(behind / reach) * sqrt(-2.0 * log(max(a.z, 1e-4))) * 0.62;
    // Most of it leaves the lump in fine streams, and the eddies roll those up.
    vec2 stands = vec2(cos(angle), sin(angle)) * wide;
    if (b.z < 0.82) stands = one.full * streamAt(lump, int(b.z / 0.82 * 11.0), s, one.full, behind / reach, vec2(cos(angle), sin(angle)) * sqrt(-2.0 * log(max(a.z, 1e-4))));
    vec3 off = one.side * stands.x + one.deep * stands.y;
    // As wide as what is left of the lump, and drawn together behind it, eddies and all.
    float left = min(one.size / (one.near * one.full), 1.0) * mix(1.0, 0.72, smoothstep(0.1, 0.9, behind / reach));
    vec3 at = lumpPath(one, s) + left * (off + 0.75 * stirred(off, s, behind, one.full, one.stream, one.side, one.deep, lump)) + vec3(0.0, 0.03 * behind, 0.0);
    // Near the eye the lump is drawn smaller, and its trail with it: about the lump, so no eddy moves on its own.
    vec3 now = lumpPath(one, come), to = now + one.near * (at - now), look = normalize(to - specks_u_eye);
    // None on the lump's own face: the trail comes out from behind it.
    float beside = smoothstep(0.80, 1.25, length(cross(now - specks_u_eye, look)) / one.size);
    // As the lump wears away its trail ends sooner, and goes before it does: no trail without a head.
    float head = smoothstep(0.20, 0.80, one.size / (one.full * one.near)), there = beside * head * (1.0 - smoothstep(0.55 * head, max(head, 0.05), behind / reach)) * ice_now.w;
    if (mist(to, a, b, behind / reach, one.full * one.near, there)) return;
    grainDrawn(to, b, behind / reach, one.full * one.near, there * (1.0 - smoothstep(0.55, 1.0, age)));
}
"""

#: The tiny bubbles that drift free through all of the water, near and far, drawn before the trails.
FREE_BUBBLES = 2600
#: The bubbles' own trails: the same grains, behind each bubble along the way the stream carried it. A row a bubble in the
#: record's ``ice_wakes``: its place and radius at rest; its seed, how much of it is there, its radius as
#: drawn, and how much smaller it is drawn for standing near the eye; and how far aside Drift takes it a unit of the stream.
WAKE_GRAINS = 1800
#: The pieces of a lump's trough, along it.
TROUGH_PIECES = 28
WAKE_VERTEX = "#version 460 core\n" + _BLOCK + """
layout(std430, binding = 7) readonly buffer EbIceWakes { vec4 iceWake[]; };
""" + SCENE3D_WATER_GLSL + _LIGHT_GLSL + _GRAIN_GLSL + DRIFT_COURSE_GLSL + f"const int WAKE_GRAINS = {WAKE_GRAINS}, FREE_BUBBLES = {FREE_BUBBLES};" + """
vec4 chances(int body, int grain, uint salt) {
    return vec4(skyLattice2(ivec2(body, grain), salt), skyLattice2(ivec2(body, grain), salt + 1u), skyLattice2(ivec2(body, grain), salt + 2u), skyLattice2(ivec2(body, grain), salt + 3u));
}
// One of those that drift free: carried by the stream, the smaller the slower, round and round through the water's own box. Most
// are hardly more than a point, a few as large as a small bubble's half.
void freeBubble(int who) {
    vec4 a = chances(who, 1, 961u), b = chances(who, 2, 971u);
    if (a.w > ice_dust.x) return;
    vec3 along = normalize(specks_u_stream_world), box = 2.0 * backdrop_u_world_half, pace = along / box * mix(0.45, 0.95, b.x);
    vec3 at = fract(a.xyz + vec3(clockFract(ice_drift.xy, pace.x), clockFract(ice_drift.xy, pace.y), clockFract(ice_drift.xy, pace.z)));
    vec3 edge = smoothstep(vec3(0.0), vec3(0.06), at) * smoothstep(vec3(0.0), vec3(0.06), 1.0 - at);
    // Drift carries them too, each since it came in where it last did: the edge where it does is dark.
    vec3 since = mix(at, 1.0 - at, lessThan(pace, vec3(0.0))) / max(abs(pace), vec3(1e-4));
    float lasts = 1.0 / max(abs(pace.x), max(abs(pace.y), abs(pace.z))), born = courseNow() - min(since.x, min(since.y, since.z));
    at = backdrop_u_world_center + (at - 0.5) * box;
    vec3 aside = streamSide(along), inward = cross(along, aside);
    vec2 stood = vec2(dot(at - backdrop_u_world_center, aside), dot(at - backdrop_u_world_center, inward)), drifts = courseEased(stood, born, lasts, 1.0);
    drifts += carried(courseAt(courseNow()) - courseAt(born), 6.2831853 * a.z, drifts) - stood;
    at += aside * drifts.x + inward * drifts.y;
    at += 0.35 * vec3(skyNoise2(vec2(dot(at, along) * 0.35, float(who)), 981u), skyNoise2(vec2(dot(at, along) * 0.35, float(who)), 983u), 0.5) - 0.175;
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye);
    float far = -seen.z, pixel = specks_u_pixel * max(far, 0.1);
    if (far < 0.8 || at.y > backdrop_u_surface_y - 0.1) return;
    float radius = min(mix(0.009, 0.075, pow(b.y, 11.0)), 0.0050 * far), drawn = max(radius, 0.9 * pixel), kept = min(radius * radius / (drawn * drawn), 1.0);
    float ring = smoothstep(1.6, 3.0, radius / pixel);         // too small to show a rim: a point of light
    ring *= smoothstep(17.0, 11.0, far);
    // Near the eye they are few, large and soft, as an eye that looks into the distance sees them.
    float soft = smoothstep(6.5, 3.5, far);
    if (b.w > mix(1.0, 0.06, smoothstep(14.0, 5.5, far))) return;
    // They hang in clouds, dense here and hardly any there, and few of them shine.
    float cloud = skyNoise2(vec2(dot(at, along) * 0.16, dot(at, cross(along, vec3(0.0, 0.0, 1.0))) * 0.30 + at.z * 0.21), 985u);
    kept *= mix(0.10, 1.0, smoothstep(0.38, 0.70, cloud));
    kept *= mix(1.0, 0.30, soft); ring *= 1.0 - smoothstep(0.0, 0.30, soft);
    drawn = mix(drawn, 0.012 * far * mix(0.6, 1.5, b.z), soft);
    vCorner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    vLook = vec4(iceSun(at) * exp(-backdrop_u_absorb * far * (0.03 + 0.005 * far)) * edge.x * edge.y * edge.z * kept * smoothstep(0.8, 2.5, far) * mix(0.30 + 2.4 * b.z * b.z * b.z * b.z, 0.40, ring) * ice_now.w * backdrop_u_light_strength, ring);
    gl_Position = specks_u_projection * vec4(seen + vec3(vCorner * drawn * mix(1.8, 1.0, ring), 0.0), 1.0);
}
void main() {
    vCorner = vec2(0.0); vLook = vec4(0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (gl_InstanceIndex < FREE_BUBBLES) { freeBubble(gl_InstanceIndex); return; }
    int of = gl_InstanceIndex - FREE_BUBBLES, nth = of / WAKE_GRAINS, grain = of - nth * WAKE_GRAINS;
    vec4 body = iceWake[3 * nth], more = iceWake[3 * nth + 1];
    vec3 leans = iceWake[3 * nth + 2].xyz;
    float many = ice_dust.x * clamp(0.25 + 1.0 * body.w, 0.0, 1.0);
    if (body.w <= 0.0 || float(grain) > float(WAKE_GRAINS) * many) return;
    int who = int(more.x);
    vec4 a = chances(who, grain, 921u), b = chances(who, grain, 931u);
    // Two in five are the finest, and go no farther than the trail's first third: it is dense and fine at the bubble and thins out.
    bool close = b.y < 0.4;
    float reach = min(1.8, 6.0 * body.w) + 8.5 * body.w, goes = close ? 0.35 * reach : reach, behind = fract(a.x + clockFract(ice_drift.xy, 1.0 / goes)) * goes, age = behind / goes / (close ? 1.0 : grainLasts(a.w));
    if (age >= 1.0) return;
    if (close) b.x *= 0.80;
    vec3 along = normalize(specks_u_stream_world), side = streamSide(along), deep = cross(along, side);
    float angle = 6.2831853 * a.y, spread = sqrt(-2.0 * log(max(a.z, 1e-4)));
    vec2 stands = vec2(cos(angle), sin(angle)) * spread * 0.62 * trailWide(behind / reach);
    if (b.z < 0.82) stands = 0.85 * streamAt(who, int(b.z / 0.82 * 7.0), dot(body.xyz, along) - body.w - behind, body.w, behind / reach, vec2(cos(angle), sin(angle)) * spread);
    float out_ = length(stands);
    // From the bubble's own lee side on, never from inside it.
    float skin = sqrt(max(1.0 - out_ * out_, 0.0));
    vec3 at = body.xyz - (along + leans) * (body.w * skin + behind) + (side * stands.x + deep * stands.y) * body.w + vec3(0.0, 0.03 * behind, 0.0);
    if (more.w * distance(at, body.xyz) < more.z) return;            // the bubble has swelled over it
    at += mix(0.6, 0.25, behind / reach) * stirred(at - body.xyz + (along + leans) * dot(body.xyz - at, along), dot(at, along), behind, body.w, along, side, deep, who);     // round and smooth, it stirs less
    at = body.xyz + more.w * (at - body.xyz);
    grainDrawn(at, b, behind / reach, more.w * body.w, (1.0 - smoothstep(0.55, 1.0, age)) * more.y * ice_now.w);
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

#: A lump's trough: a strip along the way it came, turned to the eye, over the water drawn there.
TROUGH_VERTEX = "#version 460 core\n" + _BLOCK + SCENE3D_WATER_GLSL + _SHAPE_GLSL + _PATH_GLSL + _TRAIL_GLSL + f"const float PIECES = {float(TROUGH_PIECES)};" + """
layout(location = 0) out vec3 vAt;                  // how far along the way, how far to the side (units), how far down the trail (0 .. 1)
layout(location = 1) flat out vec4 vTrough;         // its lump's half width, how many pixels a unit is, how much of it there is, which way it winds
void main() {
    vAt = vec3(0.0); vTrough = vec4(1.0, 1.0, 0.0, 0.0);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    float come;
    Lump one = lumpUnderWay(gl_InstanceIndex, come);
    if (one.size <= 0.0) return;
    float body = one.size / one.near, age = float(gl_VertexIndex >> 1) / PIECES, behind = 0.45 * lumpTrail(one) * age - 0.4 * body, s = come - behind;
    float hand = (gl_VertexIndex & 1) == 0 ? -1.0 : 1.0, wide = body * mix(1.55, 0.95, age);
    vec3 now = lumpPath(one, come), at = now + one.near * (lumpPath(one, s) - now), on = now + one.near * (lumpPath(one, s + 0.1) - now);
    vec3 seen = specks_u_world_to_view * (at - specks_u_eye), way = specks_u_world_to_view * (on - at), across = cross(way, seen);
    float far = -seen.z;
    if (far < 1.0) return;
    seen += across / max(length(across), 1e-5) * hand * wide * one.near;
    vAt = vec3(s, hand * wide, age);
    float middle = -(specks_u_world_to_view * (now - specks_u_eye)).z;
    vTrough = vec4(body, one.near / (specks_u_pixel * max(middle, 0.1)), smoothstep(0.12, 0.50, body / one.full) * ice_now.w, 6.2831853 * chances(gl_InstanceIndex, one.life, 981u).x);
    gl_Position = specks_u_projection * vec4(seen, 1.0);
}
"""

TROUGH_FRAGMENT = "#version 460 core\nlayout(location = 0) out vec4 FragColor;\n" + _BLOCK + f"""
layout(binding = {EB_SAMPLERS["uBackground"]}) uniform sampler2D uBackground;
""" + """
layout(location = 0) in vec3 vAt;
layout(location = 1) flat in vec4 vTrough;
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
// How deep the trough is at a place, in half widths of its lump: it winds, more the older it is, and it closes. It stays in the
// water where the lump left it.
float trough(float s, float x, float age) {
    float winds = 0.42 * smoothstep(0.05, 0.6, age), off = x - winds * sin(1.25 * s + vTrough.w), other = x + 0.8 * winds * sin(2.1 * s + 2.0 * vTrough.w + 1.0);
    float closes = (1.0 - age) * (1.0 - age);
    return closes * (exp(-off * off * 5.5) + 0.45 * exp(-other * other * 26.0) * (0.6 + 0.4 * sin(2.9 * s + 3.0 * vTrough.w)));
}
void main() {
    float body = vTrough.x, s = vAt.x / body, x = vAt.y / body, age = vAt.z, wide = mix(1.55, 0.95, age);
    vec2 size = vec2(u_target_px), pixel = fragPixel(size), up = vec2(1.0, dFdy(pixel.y));
    vec2 along = vec2(dFdx(s), dFdy(s)) * up, aside = vec2(dFdx(x), dFdy(x)) * up;
    float there = vTrough.z * smoothstep(0.0, 0.10, age) * (1.0 - smoothstep(0.62, 1.0, abs(x) / wide)) * (1.0 - smoothstep(0.80, 1.0, age));
    if (there <= 0.0) discard;
    const float E = 0.06;
    float here = trough(s, x, age), left = trough(s, x - E, age), right = trough(s, x + E, age), on = trough(s + E, x, age), back = trough(s - E, x, age);
    // How the trough falls across the picture: its fall along and aside, by how those lie in the picture.
    float unit = body * vTrough.y;                  // its lump's half width, in pixels
    vec2 fall = ((on - back) * along + (right - left) * aside) / (2.0 * E) * unit;
    vec2 at = clamp(pixel + fall * unit * 0.30 * there, vec2(0.5), backdrop_u_frame_size - 0.5);
    // Its sides gather the light, its bed spreads it.
    float gathers = (left + right + on + back - 4.0 * here) / (E * E);
    vec3 seen = textureLod(uBackground, at / size, 0.0).rgb * clamp(1.0 + 0.012 * gathers * there, 0.96, 1.5);
    FragColor = vec4(seen * there, there);
}
"""

__all__ = ["DUST_FRAGMENT", "DUST_INSTANCES", "DUST_VERTEX", "FREE_BUBBLES", "LUMPS", "LUMP_FRAGMENT", "LUMP_VERTEX", "LUMP_VERTICES", "TROUGH_FRAGMENT", "TROUGH_PIECES", "TROUGH_VERTEX", "WAKE_GRAINS", "WAKE_VERTEX", "LumpsUnderWay"]
