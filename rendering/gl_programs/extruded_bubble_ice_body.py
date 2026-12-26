"""What light does in ice (N6.8), what the ice sheet and the drifting lumps have in common: what a way through ice leaves of the
light (``iceThrough``), what a worn face lets through (``iceOpens``) and the sun's glint in it (``iceGlint``). Nothing in it switches: a
skin is many slopes and never one, so what comes through a face comes and goes softly.
"""
from __future__ import annotations

ICE_BODY_GLSL = """
// The light left after a way through ice (a way of 1: about a large lump's half): white, then blue, then dark.
vec3 iceThrough(float way) { return exp(-vec3(1.75, 0.74, 0.34) * max(way, 0.0)); }
// How much comes through a face that is not one slope but many. ``k``: 1 less the sine beyond it, squared (below 0 one smooth
// face would let nothing through); ``rough``: how far its slopes lean apart.
float iceOpens(float k, float rough) { return smoothstep(-2.4 * rough, 2.4 * rough + 0.10, k); }
// How much of the sun a place in the ice's skin sends on to the eye, when it turns the sight by ``turn``: a hard glint in a
// weaker shine round it.
float iceGlint(vec3 ray, vec3 turn, vec3 toSun) {
    float aim = max(dot(normalize(ray + turn), toSun), 0.0), a4 = aim * aim * aim * aim, a16 = a4 * a4 * a4 * a4;
    return 0.16 * a4 * a4 + 0.50 * a16 * a16 + 1.9 * a16 * a16 * a16 * a16 * a16 * a16;
}
"""

__all__ = ["ICE_BODY_GLSL"]
