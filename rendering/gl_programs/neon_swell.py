"""Neon Lake's Water Swell: a sea that runs toward the shore and rises with the music, and the rings its hits leave.

``basinSwell`` is the one shape of it: how high the water stands at a place and which way it leans there, both from the
same sums, so the mesh that is lifted and the light that falls on it are of one water. Long waves run up from the far
shore, each train at its own way and pace (a long one faster, as on deep water), their crests sharper than their
troughs and never one ruler's length: every train comes in groups. A hit's ring is a few crests that run out together.
What the music says is worked out in ``widgets.spotify_visualizer.neon_swell_runtime``.
"""
from __future__ import annotations

import math

#: The most rings drawn at once: a hit's is spent in ``SWELL_RING_LIFE`` seconds, two hits' stand at least
#: ``SWELL_RING_APART`` apart.
SWELL_RINGS = 12
SWELL_RING_LIFE = 2.6
SWELL_RING_APART = 0.22
#: The trains: (length, height at a full sea, way from straight up the lake in radians, the length of its groups).
SWELL_TRAINS = ((1.10, 0.066, 0.28, 2.9), (0.71, 0.040, -0.42, 2.1), (0.47, 0.025, 0.12, 1.5), (0.31, 0.0150, -0.20, 1.1),
                (0.205, 0.0090, 0.50, 0.8))
#: How many of them, the longest first, are the sea; the rest are the chop the voice lays on it.
SWELL_LONG = 3
#: How fast a wave of length 1 runs (scene heights a second); a longer one by the root of its length.
SWELL_PACE = 0.42
#: A ring: its crests' length, how high they stand for the strongest hit, how fast they run, how wide their group is.
SWELL_RING = (0.17, 0.030, 0.62, 0.17)

_TRAINS = ", ".join(f"vec4({2.0 * math.pi / length:.5f}, {height:.5f}, {math.sin(way):.5f}, {math.cos(way):.5f})"
                    for length, height, way, _group in SWELL_TRAINS)
_GROUPS = ", ".join(f"vec2({2.0 * math.pi / group:.5f}, {2.0 * math.pi / math.sqrt(length) * SWELL_PACE:.5f})"
                    for length, _height, _way, group in SWELL_TRAINS)

SWELL_GLSL = f"""
uniform vec4 uSwell;                        // the sea; the voice's chop on it; how many rings; how far the swell is the lake's water (0: off)
uniform vec4 uSwellRings[{SWELL_RINGS}];                // x, z, seconds since the hit, strength
const vec4 SWELL_TRAIN[{len(SWELL_TRAINS)}] = vec4[{len(SWELL_TRAINS)}]({_TRAINS});   // waves in 2 pi, height, way
const vec2 SWELL_GROUP[{len(SWELL_TRAINS)}] = vec2[{len(SWELL_TRAINS)}]({_GROUPS});                // its groups in 2 pi, its pace
// (height, how it rises along x and z, how much of a crest stands here: 0 to about 1) at p. finest: what a pixel or a
// cell spans here; waves near that size lie flat.
vec4 basinSwell(vec2 p, float finest, float time) {{
    vec4 sum = vec4(0.0);
    if (uSwell.w <= 0.0) return sum;
    for (int i = 0; i < {len(SWELL_TRAINS)}; ++i) {{
        float drive = i < {SWELL_LONG} ? uSwell.x : 0.25 * uSwell.x + uSwell.y;
        vec4 train = SWELL_TRAIN[i];
        vec2 way = train.zw, along = vec2(way.y, -way.x);
        float seen = 1.0 - smoothstep(0.9, 2.2, train.x * finest);
        if (drive * seen <= 0.001) continue;
        float at = dot(p, way), beside = dot(p, along), group = SWELL_GROUP[i].x, n = float(i);
        // Its groups drift at half its pace, and its crests bend a little along their length.
        float crowd = (0.62 + 0.38 * sin(group * at - 0.5 * group / train.x * SWELL_GROUP[i].y * time + 1.9 * n))
                    * (0.66 + 0.34 * sin(0.83 * group * beside + 2.3 * n + 0.13 * time));
        float bend = 0.55 * sin(1.31 * group * beside - 0.7 * n), phase = train.x * at - SWELL_GROUP[i].y * time + bend + 1.7 * n;
        // exp(sin): sharp crests over long troughs, its mean taken off.
        float crest = exp(sin(phase) - 1.0), high = 1.5 * drive * seen * train.y * crowd;
        float rise = high * crest * cos(phase);
        sum.x += high * (crest - 0.4658);
        sum.yz += rise * (train.x * way + 0.55 * 1.31 * group * cos(1.31 * group * beside - 0.7 * n) * along);
        sum.w += drive * seen * crowd * crest * train.y / {sum(train[1] for train in SWELL_TRAINS):.5f};
    }}
    for (int i = 0; i < int(uSwell.z); ++i) {{
        vec4 ring = uSwellRings[i];
        vec2 from = p - ring.xy;
        float far = length(from), run = {SWELL_RING[2]} * ring.z, wide = {SWELL_RING[3]} * (0.55 + 0.45 * min(ring.z, 1.5));
        float off = (far - run) / wide;
        if (abs(off) > 2.6) continue;
        float k = {2.0 * math.pi / SWELL_RING[0]:.5f}, seen = 1.0 - smoothstep(0.9, 2.2, k * finest);
        float spent = 1.0 - ring.z / {SWELL_RING_LIFE};
        float high = {SWELL_RING[1]} * ring.w * seen * smoothstep(0.0, 0.10, ring.z) * spent * spent / sqrt(1.0 + 2.2 * run);
        float hull = exp(-off * off), turn = k * (far - run);
        sum.x += high * hull * cos(turn);
        sum.yz += high * hull * (-k * sin(turn) - 2.0 * off / wide * cos(turn)) * from / max(far, 1e-4);
        sum.w += 14.0 * high * hull * max(cos(turn), 0.0);
    }}
    return sum;
}}
"""

__all__ = ["SWELL_GLSL", "SWELL_RINGS", "SWELL_RING_APART", "SWELL_RING_LIFE", "SWELL_TRAINS"]
