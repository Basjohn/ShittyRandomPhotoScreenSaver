"""A thick liquid from drops: every drop adds to one field on the screen, and the liquid is where the field is deep enough
(``Docs/Reference/Primitives.md``, E30).

Two passes of the mode's own. The first draws each piece of the liquid (a ball, or a ball drawn out along its way) as a quad,
added into a target of ``FORMAT``: ``liquidQuad`` in the vertex stage, ``liquidPiece`` in the fragment. The second asks
``liquidAt`` at each pixel for the surface: how much of the pixel it covers, how far away and how thick it is, its normal
and how much air is in it. Pieces that come near one another join as drops do, a body that is pulled apart necks and lets
beads go, and a piece alone is an exact ball: no blur, no mesh, no history. What the liquid looks like is the mode's.

Bodies one behind the other on the same pixels are read as one, at a distance between them: give a body that must stand
clear of another its own target. Import safe: no GL, no resources (the mirrors below are for tests)."""
from __future__ import annotations

import math

#: The field's target: (how much, times the piece's reach, times its distance past ``ref``, times its air), added up.
FORMAT = "rgba16f"
#: How deep the field is at the liquid's skin (a lone piece reaches 1 in its middle).
ISO = 0.35
#: A lone ball's radius by its piece's reach.
VISIBLE = math.sqrt(1.0 - math.sqrt(ISO))

VERTEX_GLSL = """
// A piece from a to b (pixels) reaching so far (pixels): the corner's place on the view; ``piece`` goes to liquidPiece.
vec2 liquidQuad(vec2 a, vec2 b, float reach, int corner_, out vec3 piece) {
    vec2 along = b - a; float far = length(along); along = far > 1e-3 ? along / far : vec2(0.0, 1.0); reach = max(reach, 1.0);
    vec2 corner = vec2(corner_ & 1, corner_ >> 1) * 2.0 - 1.0; float half_ = 0.5 * far;
    piece = vec3(corner.x, corner.y * (1.0 + half_ / reach), half_ / reach);
    return 0.5 * (a + b) + along * corner.y * (half_ + reach) + vec2(-along.y, along.x) * corner.x * reach;
}
"""
PIECE_GLSL = """
// What a piece adds: its body is (its reach in the world, its distance past ref, its air 0 .. 1, how much of it there is).
vec4 liquidPiece(vec3 piece, vec4 body) {
    float along = max(abs(piece.y) - piece.z, 0.0), k = max(1.0 - piece.x * piece.x - along * along, 0.0); k *= k * body.w;
    return k * vec4(1.0, body.xyz);
}
"""
SURFACE_GLSL = f"""
const float LIQUID_ISO = {ISO!r};
struct Liquid {{ float cover; float far; float thick; float air; vec3 normal; }};
// Half the liquid's depth along the look: a lone piece's is its ball's.
float liquidHalf(vec4 f) {{ return f.x <= LIQUID_ISO ? 0.0 : f.y / f.x * sqrt(sqrt(f.x) - {math.sqrt(ISO)!r}); }}
// The surface at a pixel: ``v`` the look there, ``across`` and ``up`` the view's axes, ``focal`` in pixels.
Liquid liquidAt(sampler2D field, ivec2 px, vec3 v, vec3 across, vec3 up, float focal, float ref) {{
    Liquid o = Liquid(0.0, 0.0, 0.0, 0.0, -v); vec4 f = texelFetch(field, px, 0); if (f.x < 0.02) return o; ivec2 most = textureSize(field, 0) - 1;
    vec4 l = texelFetch(field, clamp(px - ivec2(1, 0), ivec2(0), most), 0), r = texelFetch(field, clamp(px + ivec2(1, 0), ivec2(0), most), 0), t = texelFetch(field, clamp(px - ivec2(0, 1), ivec2(0), most), 0), b = texelFetch(field, clamp(px + ivec2(0, 1), ivec2(0), most), 0);
    vec2 steep = 0.5 * vec2(r.x - l.x, b.x - t.x); o.cover = clamp((f.x - LIQUID_ISO) / max(length(steep), 1e-3) + 0.5, 0.0, 1.0); if (o.cover <= 0.0) return o;
    float half_ = liquidHalf(f), mid = ref + f.z / f.x; o.far = mid - half_; o.thick = 2.0 * half_; o.air = clamp(f.w / f.x, 0.0, 1.0);
    vec2 bulge = -0.5 * vec2(liquidHalf(r) - liquidHalf(l), liquidHalf(b) - liquidHalf(t));
    // how the whole body leans comes from further apart: the field is half floats, and its rounding a pixel apart would be glitter
    const int WIDE = 7; l = texelFetch(field, clamp(px - ivec2(WIDE, 0), ivec2(0), most), 0); r = texelFetch(field, clamp(px + ivec2(WIDE, 0), ivec2(0), most), 0); t = texelFetch(field, clamp(px - ivec2(0, WIDE), ivec2(0), most), 0); b = texelFetch(field, clamp(px + ivec2(0, WIDE), ivec2(0), most), 0);
    vec4 sum = max(vec4(l.x, r.x, t.x, b.x), 1e-3); vec2 lean = vec2(r.z / sum.y - l.z / sum.x, b.z / sum.w - t.z / sum.z) / float(2 * WIDE) * smoothstep(LIQUID_ISO, 1.2, min(min(sum.x, sum.y), min(sum.z, sum.w)));
    vec2 g = (lean + bulge) * focal / max(mid, 1e-3);
    o.normal = normalize(across * g.x - up * g.y - v); return o;
}}
"""


def piece(across: float, along: float, half: float, weight: float = 1.0) -> float:
    """What a piece adds at a place in its own reaches (``liquidPiece``'s first number)."""
    k = max(1.0 - across * across - max(abs(along) - half, 0.0) ** 2, 0.0)
    return k * k * weight


def half_depth(field: float, reach: float) -> float:
    """Half the liquid's depth where the field is ``field`` and its pieces reach ``reach`` (``liquidHalf``)."""
    return 0.0 if field <= ISO else reach * math.sqrt(math.sqrt(field) - math.sqrt(ISO))


__all__ = ["FORMAT", "ISO", "PIECE_GLSL", "SURFACE_GLSL", "VERTEX_GLSL", "VISIBLE", "half_depth", "piece"]
