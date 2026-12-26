"""What light does in ice (N6.8), the one body of the ice sheet's floes and the drifting lumps.

Ice is not a lit surface: the light comes through it. What is left of it depends on the way it has come, to a place inside
and from there to the eye: all but white after a little, clear cyan after more, dark blue at last. So a lip or an edge toward
the sun shines, a body glows, and only what is thick and far from the sun goes dark.
"""
from __future__ import annotations

ICE_BODY_GLSL = """
// The light left after a way through ice (a way of 1: about a floe's or a large lump's half).
vec3 iceThrough(float way) { return exp(-vec3(1.45, 0.66, 0.46) * max(way, 0.0)); }
// The light a place inside sends to the eye: come ``fromSun`` to it, ``toEye`` still to go, ``held`` of it scattered there.
vec3 iceGlows(vec3 sun, float fromSun, float toEye, float held) { return sun * held * iceThrough(fromSun + 0.55 * toEye); }
"""

__all__ = ["ICE_BODY_GLSL"]
