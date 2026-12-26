"""What light does in ice (N6.8), the one body of the ice sheet's plates and the drifting lumps.

Two things are seen in it. **What spreads** (``iceSpreads``) is the most of it: day that came in above is turned over and over by
air, cracks and clouds, takes the colour of its way and leaves on every side alike, so it does not depend on where one looks. Thin
ice is nearly white, thick ice a deep blue. Toward the sun it is whiter, for a part goes straight on, close round it through thin ice and wide
round it through thick. **What one sees through it** lies over that, the more the clearer it is: the water, the day and the sun
behind, bent by its worn skin. Nothing in it switches: a skin is many slopes and never one, so what comes through a face comes
and goes softly (``iceOpens``).
"""
from __future__ import annotations

ICE_BODY_GLSL = """
// The light left after a way through ice (a way of 1: about a large lump's half): white, then blue, then dark.
vec3 iceThrough(float way) { return exp(-vec3(1.75, 0.74, 0.34) * max(way, 0.0)); }
// The day that has spread in the ice and leaves it here, of a day of 1. ``way``: how thick it is (1: about a large lump's half);
// ``milk``: how much air and cloud is in it (0: clear); ``lobe``: how closely one looks at the sun, over a wide angle, a narrow one,
// its disc.
vec3 iceSpreads(float way, float milk, vec3 lobe) {
    float turned = 1.0 - exp(-(4.5 + 9.0 * milk) * way), thick = smoothstep(0.08, 0.85, way);
    float on = mix(0.25 * lobe.x + 0.9 * lobe.y + 1.2 * lobe.z, 0.45 * lobe.x + 0.20 * lobe.y, thick);
    // The day it takes in has come through the ice about it: the thinnest is a pale cyan, never grey.
    return exp(-vec3(1.55, 0.60, 0.28) * (0.22 + way) * (1.0 - 0.25 * lobe.y)) * turned * (mix(0.42, 1.0, milk) + on);
}
// How much comes through a face that is not one slope but many. ``k``: 1 less the sine beyond it, squared (below 0 one smooth
// face would let nothing through); ``rough``: how far its slopes lean apart.
float iceOpens(float k, float rough) { return smoothstep(-2.4 * rough, 2.4 * rough + 0.10, k); }
// How much of the sun a place in the ice's skin sends on to the eye, when it turns the sight by ``turn``: a hard glint in a
// weaker shine round it.
float iceGlint(vec3 ray, vec3 turn, vec3 toSun) {
    float aim = max(dot(normalize(ray + turn), toSun), 0.0), a4 = aim * aim * aim * aim, a16 = a4 * a4 * a4 * a4;
    return 0.16 * a4 * a4 + 0.50 * a16 * a16 + 1.9 * a16 * a16 * a16 * a16 * a16 * a16;
}
// A thread of light: ``off`` how far from it, ``wide`` how wide it is; its middle white, its sides blue.
vec3 iceThread(float off, float wide) { float t = max(1.0 - abs(off) / wide, 0.0); return t * t * mix(vec3(0.16, 0.62, 0.95), vec3(1.0), t); }
"""

__all__ = ["ICE_BODY_GLSL"]
