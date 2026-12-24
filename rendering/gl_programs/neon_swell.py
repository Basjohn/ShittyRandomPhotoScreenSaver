"""Neon Lake's Water Swell: a sea that runs toward the shore and rises with the music, and the rings its hits leave.

``basinSwell`` is the one shape of it: how high the water stands at a place and which way it leans there, both from the
same sums, so the mesh that is lifted and the light that falls on it are of one water. Long waves run up from the far
shore, each train at its own way and pace (a long one faster, as on deep water), their crests sharper than their
troughs. The trains cross, and each comes in groups, so no crest is a ruler's length. A hit's ring is a narrow crest
that runs out with fainter ones behind it. On a high sea it stands higher and lays the waves and older rings it has just
run over flat, with the voice's stray glints on them, so a beat in a busy passage is still one clear front; where no sea
stands it changes nothing else.
What the music says is worked out in ``widgets.spotify_visualizer.neon_swell_runtime``.
"""
from __future__ import annotations

import math

from rendering.gl_programs.steady_clock import STEADY_CLOCK_GLSL

#: The most rings drawn at once: a hit's is spent in ``SWELL_RING_SPENT`` seconds, a strong one's on a running sea, which
#: carries it to both ends of the lake, in ``SWELL_RING_LIFE``; two hits' stand at least ``SWELL_RING_APART`` apart.
SWELL_RINGS = 12
SWELL_RING_LIFE = 2.6
SWELL_RING_SPENT = 1.9
SWELL_RING_APART = 0.22
#: The trains, the longest first: (length, way from straight up the lake in radians, the length of its groups).
SWELL_TRAINS = ((0.80, 0.28, 2.1), (0.59, -0.46, 1.6), (0.43, 0.14, 1.25), (0.32, -0.70, 0.95), (0.235, 0.58, 0.75),
                (0.175, -0.22, 0.6), (0.130, 0.85, 0.5), (0.098, -0.55, 0.4))
#: How many of them are the sea the passage raises; the rest are the chop the voice lays on it.
SWELL_LONG = 6
#: How high a wave stands at a full sea, and at a full chop, as a share of its length.
SWELL_STEEP = (0.066, 0.042)
#: How fast a wave of length 1 runs (scene heights a second); a longer one by the root of its length.
SWELL_PACE = 0.42
#: A ring: its crest's length, how high it stands for the strongest hit, how fast it runs, how far its group trails.
SWELL_RING = (0.12, 0.0150, 0.50, 0.12)
#: While a sea runs: how much higher a ring stands, how much of the waves behind its front it lays flat, how far back; and
#: the sea at which it begins to and at which it does it all. A hit alone in a softer song comes to a sea below the first.
SWELL_RING_OVER = (1.6, 0.80, 0.34)
SWELL_RING_SEA = (0.26, 0.56)

_TRAINS = ", ".join(f"vec4({2.0 * math.pi / length:.5f}, {SWELL_STEEP[index >= SWELL_LONG] * length:.5f}, {math.sin(way):.5f}, "
                    f"{math.cos(way):.5f})" for index, (length, way, _group) in enumerate(SWELL_TRAINS))
#: A group's length; a train's pace; how the sea raises it: a long wave only as the sea is high.
_GROUPS = ", ".join(f"vec3({2.0 * math.pi / group:.5f}, {2.0 * math.pi / math.sqrt(length) * SWELL_PACE:.5f}, "
                    f"{1.2 - 0.5 * index / (SWELL_LONG - 1):.5f})" for index, (length, _way, group) in enumerate(SWELL_TRAINS))

SWELL_GLSL = STEADY_CLOCK_GLSL + f"""
uniform vec2 uWaterTime;                    // the lake's own clock (steady_clock): slow while nothing plays under Water Swell, else the scene's
uniform vec4 uSwell;                        // the sea; the voice's chop on it; how many rings; how far the swell is the lake's water (0: off)
uniform vec4 uSwellRings[{SWELL_RINGS}];                // x, z, seconds since the hit, strength
uniform float uSwellFronts[{SWELL_RINGS}];             // how sudden each was: how steep its front
const vec4 SWELL_TRAIN[{len(SWELL_TRAINS)}] = vec4[{len(SWELL_TRAINS)}]({_TRAINS});   // waves in 2 pi, height, way
const vec3 SWELL_GROUP[{len(SWELL_TRAINS)}] = vec3[{len(SWELL_TRAINS)}]({_GROUPS});
// How far the sea is one on which a ring must stand out.
#define SWELL_RING_CLEAR(sea) smoothstep({SWELL_RING_SEA[0]}, {SWELL_RING_SEA[1]}, sea)
// What stands at p: xyz the running waves' height and how it rises along x and z, w how much of a crest is here (a full
// sea's reach 0.1 to 0.25: its trains seldom stand on one place together); ring: the height and rise of the hits' rings,
// and what they leave of the small waves and glints they ran over or are passing (w, 1: all), so a ring lies in quiet water.
// finest: what a pixel spans here; waves near that size lie flat.
// lamp: how much of its light the ring here shows, the same all along it: it comes up with the ring and goes with it (x);
// how young it is (y); how steep it is here, as a share of its steepest (z).
vec4 basinSwell(vec2 p, float finest, vec2 time, out vec4 ring, out vec3 lamp) {{
    vec4 sum = vec4(0.0);
    ring = vec4(0.0, 0.0, 0.0, 1.0);
    lamp = vec3(1.0, 0.0, 1.0);
    if (uSwell.w <= 0.0) return sum;
    for (int i = 0; i < {len(SWELL_TRAINS)}; ++i) {{
        vec4 train = SWELL_TRAIN[i];
        float drive = i < {SWELL_LONG} ? pow(max(uSwell.x, 0.0), SWELL_GROUP[i].z) : 0.35 * uSwell.x + uSwell.y;
        float seen = 1.0 - smoothstep(0.9, 2.2, train.x * finest);
        if (drive * seen <= 0.001) continue;
        vec2 way = train.zw, side = vec2(way.y, -way.x);
        float at = dot(p, way), beside = dot(p, side), group = SWELL_GROUP[i].x, n = float(i);
        // What stands still of a wave and how far it has run are kept apart: the clock is asked for each pace by itself.
        float pace = SWELL_GROUP[i].y, still = train.x * at + 1.7 * n, run = still - clockSwings(time, pace);
        // Every crest is its own: where along it the water stands high, and how it bows, moves on from each to the next by a
        // share of a turn that no whole number of crests makes up. Were it the place's, a hump would come back at one spot.
        float lump = 1.15 * group * beside + 0.381966 * still - clockSwings(time, 0.381966 * pace) + 2.3 * n;
        float bow = 1.31 * group * beside - 0.276393 * still + clockSwings(time, 0.276393 * pace) - 0.7 * n;
        // Its groups drift at half its pace.
        float crowd = 0.58 + 0.42 * sin(group * at - clockSwings(time, 0.5 * group / train.x * pace) + 1.9 * n), stands = 0.58 + 0.42 * sin(lump);
        float phase = run + 0.5 * sin(bow);
        // exp(sin): sharp crests over long troughs, its mean taken off.
        float crest = exp(sin(phase) - 1.0), high = 1.5 * drive * seen * train.y * crowd;
        sum.x += high * stands * (crest - 0.4658);
        sum.yz += high * (stands * crest * cos(phase) * ((1.0 - 0.138197 * cos(bow)) * train.x * way + 0.655 * group * cos(bow) * side)
                          + (crest - 0.4658) * 0.42 * cos(lump) * (1.15 * group * side + 0.381966 * train.x * way));
        sum.w += drive * seen * crowd * stands * crest * train.y / {SWELL_STEEP[0] * sum(train[0] for train in SWELL_TRAINS[:SWELL_LONG]):.5f};
    }}
    // What the rings leave of the waves they have just run over, and how that changes along x and z.
    float keep = 1.0, hush = 0.0, yields = 1.0, over = SWELL_RING_CLEAR(uSwell.x);
    vec2 fall = vec2(0.0), given = vec2(0.0);
    vec4 shine = vec4(0.0);
    for (int i = 0; i < int(uSwell.z); ++i) {{                  // the newest first: an older one gives way to it
        vec4 hit = uSwellRings[i];
        vec2 from = p - hit.xy;
        float far = length(from), run = {SWELL_RING[2]} * hit.z + 0.02;
        float off = (far - run) / {SWELL_RING[3]};
        if (off > 2.4 || far < run - {SWELL_RING_OVER[2]}) continue;
        // Its first crest leads, the steeper the more sudden the hit; the rest trail.
        float sharp = off > 0.0 ? mix(1.8, 8.0, uSwellFronts[i]) : 1.0;
        float k = {2.0 * math.pi / SWELL_RING[0]:.5f}, seen = 1.0 - smoothstep(0.9, 2.2, k * finest);
        float left = clamp(1.0 - hit.z / mix({SWELL_RING_SPENT}, {SWELL_RING_LIFE}, over * smoothstep(0.35, 0.75, hit.w)), 0.0, 1.0);
        // A soft hit is a ripple, a hard one a wall (less so on a running sea, which would hide it); and no ring stands
        // equally high all round.
        vec2 out_ = from / max(far, 1e-4);
        float uneven = 0.74 + 0.30 * sin(4.3 * out_.x + 2.9 * out_.y + 37.0 * hit.x) + 0.20 * sin(7.1 * out_.y - 6.3 * out_.x + 53.0 * hit.y);
        float high = {SWELL_RING[1]} * pow(max(hit.w, 1e-4), mix(1.5, 0.8, over)) * uneven * seen * smoothstep(0.0, 0.10, hit.z) * left / sqrt(1.0 + mix(1.4, 0.7, over) * run)
                   * (1.0 + {SWELL_RING_OVER[0]} * over);
        float hull = off < -2.4 ? 0.0 : exp(-sharp * off * off), turn = k * (far - run);
        // On a running sea it is one swell without troughs: their far walls caught the light too, two edges of a pipe.
        float lone = off > 0.0 ? mix(9.0, 15.0, uSwellFronts[i]) : 9.0, swell = exp(-lone * off * off);
        float crest = high * mix(hull * cos(turn), swell, over);
        ring.x += keep * yields * crest;
        float rise = high * mix(hull * (-k * sin(turn) - 2.0 * sharp * off / {SWELL_RING[3]} * cos(turn)), -2.0 * lone * off / {SWELL_RING[3]} * swell, over);
        ring.yz += yields * (keep * rise * out_ + crest * fall) + keep * crest * given;
        float weighs = keep * yields * abs(rise);
        shine += weighs * vec4(smoothstep(0.0, 0.5, left) * smoothstep(0.0, 0.16, hit.z), 1.0 - smoothstep(0.20, 0.50, hit.z),
                               min(abs(rise) / max(high * k * mix(0.90, 0.42, over), 1e-6), 1.0), 1.0);
        float back = clamp((far - run + {SWELL_RING_OVER[2]}) / {SWELL_RING_OVER[2] - 0.10}, 0.0, 1.0), front = clamp((far - run - 0.02) / 0.20, 0.0, 1.0);
        float calm = {SWELL_RING_OVER[1]} * over * sqrt(hit.w) * smoothstep(0.0, 0.12, hit.z) * smoothstep(0.0, 0.5, left);
        float rises = back * back * (3.0 - 2.0 * back), ends = 1.0 - front * front * (3.0 - 2.0 * front);
        float steep = 6.0 * back * (1.0 - back) / {SWELL_RING_OVER[2] - 0.10} * ends - rises * 6.0 * front * (1.0 - front) / 0.20;
        float left_ = 1.0 - calm * rises * ends;
        fall = fall * left_ - keep * calm * steep * out_;
        keep *= left_;
        // An older ring that runs close before this one gives way to it.
        float near = clamp((far - run - 0.11) / 0.16, 0.0, 1.0);
        float room = 0.88 * over * min(1.7 * sqrt(hit.w), 1.0) * smoothstep(0.0, 0.22, hit.z) * smoothstep(0.0, 0.3, left);
        float gives = 1.0 - room * (1.0 - near * near * (3.0 - 2.0 * near));
        given = given * gives + yields * room * 6.0 * near * (1.0 - near) / 0.16 * out_;
        yields *= gives;
        float beside = (far - run) / 0.13;
        hush = max(hush, 0.75 * min(1.4 * sqrt(hit.w), 1.0) * smoothstep(0.0, 0.12, hit.z) * smoothstep(0.0, 0.40, left) * exp(-beside * beside));
    }}
    sum.yz = sum.yz * keep + sum.x * fall;
    sum.xw *= keep;
    ring.w = keep * (1.0 - hush);
    if (shine.w > 1e-5) lamp = shine.xyz / shine.w;
    return sum;
}}
float basinSwellHeight(vec2 p, vec2 time) {{ vec4 ring; vec3 lamp; vec4 sea = basinSwell(p, 0.0, time, ring, lamp); return sea.x + ring.x; }}
"""

__all__ = ["SWELL_GLSL", "SWELL_RINGS", "SWELL_RING_APART", "SWELL_RING_LIFE", "SWELL_RING_SPENT", "SWELL_TRAINS"]
