"""Waveform Ribbon's smoke (N6.3): the shared sheets (``smoke_sheets``) let go by the ribbons' own cloth.

A wick runs across a ribbon from edge to edge, so the sheet that leaves it begins as the ribbon's own threads and in its
light there. It rides along with the ribbon it lies on, from the nearest crest: waves run through a place that stands
still, and smoke let go there is thrown up and down with them."""
from __future__ import annotations

from core.smoke_sheets import WICKS
from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT, MIST_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.ribbon import AXIAL_CLIP_WORLD_GLSL
from rendering.gl_programs.scene3d import SCENE3D_COMPUTE_BLOCK_BINDING, SCENE_EMISSION_OUTPUT_GLSL, Scene3DBlockLayout
from rendering.gl_programs.smoke_sheets import CARRY_FIELDS, SHEET_GLSL, SOURCE_FIELDS, carry_text, source_text, vertex_text
from rendering.gl_programs.waveform_atmosphere import PACKET_FIELDS, packet_compute_glsl

SOURCE_BLOCK = Scene3DBlockLayout.of("RibbonSmokeSource", (
    *PACKET_FIELDS, *SOURCE_FIELDS,
    ("uSmokeWicks", f"vec4[{WICKS}]"),   # world x, how far it leans along the ribbon, which ribbon, which ride
    ("uSmokeCloth", "vec4")))            # floor and gap, the floor's softness, the cloth's camber, how far a crest may be
CARRY_BLOCK = Scene3DBlockLayout.of("RibbonSmokeCarry", CARRY_FIELDS)

SOURCE = source_text(packet_compute_glsl(SOURCE_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING)), """
bool smokeWick(int wick, float u, inout vec4 ride, out vec3 place, out vec3 light) {
    vec4 wick_ = uSmokeWicks[wick], shape, lit;
    place = light = vec3(0.0);
    int owner = int(wick_.z);
    if (owner >= int(uFieldOrigin.w)) return false;
    if (ride.w != wick_.w) {     // a new ride: from the highest place near its spot
        float best = -1e9;
        for (int i = -16; i <= 16; ++i) {
            float off = uSmokeCloth.w * float(i) / 16.0;
            packetField(wick_.x + off, owner, shape, lit);
            float worth = lit.a > 0.0 ? shape.x - 0.04 * off * off : -1e8;
            if (worth > best) { best = worth; ride = vec4(off, 0.0, 0.0, wick_.w); }
        }
    }
    float x = place.x = wick_.x + ride.x + wick_.y * (u - 0.5);
    packetField(x, owner, shape, lit);
    if (lit.a <= 0.0 || shape.z <= 0.0) return false;
    vec2 side = vec2(cos(shape.w), sin(shape.w)), bow = vec2(-side.y, side.x);
    float across = (2.0 * u - 1.0) * 0.96;
    vec2 at = shape.xy + shape.z * (across * side + (1.0 - across * across) * uSmokeCloth.z * bow);
    float over = (at.x - uSmokeCloth.x) / uSmokeCloth.y;
    at.x = uSmokeCloth.x + uSmokeCloth.y * (max(over, 0.0) + log(1.0 + exp(-abs(over))));
    place = vec3(x, at.x, at.y);
    light = lit.rgb;
    return true;
}
""")
CARRY = carry_text(CARRY_BLOCK.glsl(SCENE3D_COMPUTE_BLOCK_BINDING))

_VERTEX = """
uniform mat4 uMvp;
uniform vec2 uViewport;
uniform vec2 u_target_px;
""" + vertex_text("""
vec4 smokeClip(vec3 world) {
    vec4 clip = axialClip(uMvp, world);
    return clip.w <= 1e-6 ? vec4(2.0, 2.0, 2.0, 1.0) : srpssTargetClip(clip, uViewport, u_target_px);
}
""")
_FRAGMENT = SRPSS_TARGET_CLIP_FRAGMENT_GLSL + """
uniform vec2 uViewport;
uniform vec2 u_target_px;
layout(location=0) out vec4 FragColor;
""" + SCENE_EMISSION_OUTPUT_GLSL + MIST_GLSL + SHEET_GLSL + """
void main() {
    vec4 sheet = smokeSheet();
    srpssItemOnly(uViewport, u_target_px);
    sheet *= mistTransmittance(vWorld);
    FragColor = sheet;
    Emission = vec4(sheet.rgb, dot(sheet.rgb, vec3(0.2126, 0.7152, 0.0722)));
}
"""
VERTEX, (FRAGMENT,), SMOKE_BLOCK = portable_program(
    "#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + AXIAL_CLIP_WORLD_GLSL + _VERTEX,
    ("#version 460 core\n" + _FRAGMENT,), block="RibbonSmokeDraw", samplers={"uFogVolume": FOG_TEXTURE_UNIT})

__all__ = ["CARRY", "CARRY_BLOCK", "FRAGMENT", "SMOKE_BLOCK", "SOURCE", "SOURCE_BLOCK", "VERTEX"]
