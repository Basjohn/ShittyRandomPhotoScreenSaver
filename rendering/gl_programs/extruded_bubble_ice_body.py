"""What light does in ice (N6.8), the one body of the ice sheet's floes and the drifting lumps.

Ice is clear: what is seen in it is the dark water behind, and light only where something turns it to the eye. So a body is
darker and bluer than the water round it, and its light is thin and hard: a worn facet that sends the sun on to the eye, a
crack that has healed, the rim. Light that has come far through ice is blue; light that has come a little way is white.
"""
from __future__ import annotations

ICE_BODY_GLSL = """
// The light left after a way through ice (a way of 1: about a large lump's half): white, then blue, then dark.
vec3 iceThrough(float way) { return exp(-vec3(1.75, 0.74, 0.34) * max(way, 0.0)); }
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
