"""The ribbons as cloth in a polished floor (Vulkan only). ``ribbon.RIBBON_MIRROR_FRAGMENT`` draws the sheets through the
mirrored camera, their layers added in any order; this program makes one picture of them, and the floor reads it as wide
as the cloth stands high (``CLOTH_MIRROR_GLSL``).

The picture comes before the blur on purpose: the layers' weights tell near from far steeply, so a blurred sum of them
let the nearest sheet's faintest fringe paint over all that was behind it, in steps. A colour is stored as
``c/(1+its luminance)``: a rim far brighter than white, blurred with the dark cloth beside it, left red blots."""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.portable import portable_program

VERTEX = "#version 460 core\n" + SRPSS_TARGET_CLIP_VERTEX_GLSL + """
uniform vec2 uViewport;
uniform vec2 u_target_px;
void main() {
    vec2 corner=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
    gl_Position=srpssTargetClip(vec4(corner*2.0-1.0,0.0,1.0),uViewport,u_target_px);
}
"""

FRAGMENT = """#version 460 core
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform sampler2D uPaint;   // the layers' paint, weighted by how near they stand
uniform sampler2D uLeft;    // the light left behind them (a), and their height by how much each hides (r, g)
layout(location=0) out vec4 Picture;
layout(location=1) out vec4 Stood;
void main() {
    ivec2 at=ivec2(min(gl_FragCoord.xy,uViewport-1.0));
    vec4 paint=texelFetch(uPaint,at,0), left=texelFetch(uLeft,at,0);
    float cover=clamp(1.0-left.a,0.0,1.0);
    vec3 colour=paint.a>0.0?max(paint.rgb/paint.a,vec3(0.0)):vec3(0.0);
    colour/=1.0+dot(colour,vec3(0.2126,0.7152,0.0722));
    Picture=vec4(colour*cover,cover);
    Stood=vec4(left.g>0.0?left.r/left.g*cover:0.0,cover,0.0,1.0);
}
"""

VERTEX, (FRAGMENT,), BLOCK = portable_program(VERTEX, (FRAGMENT,), block="WaveformClothMirror",
                                              samplers={"uPaint": 0, "uLeft": 1})

#: The floor's reader (``waveform_ribbon.FLOOR_FRAGMENT``), with ``light_view_glsl``'s disc.
CLOTH_MIRROR_GLSL = """
#ifdef SRPSS_CLOTH_MIRROR
// Cloth in a polished floor: a true picture of it, sharp where it touches and softer the higher it hangs, by Streak
// Length. (its colour by how much it covers, that cover.) `unit`: one world unit across, in uv.
const int CLOTH_MIRROR_TAPS=12;
const float CLOTH_MIRROR_SOFTEST=64.0, CLOTH_MIRROR_SPREAD=0.25;
vec4 clothMirror(vec2 uv, float unit) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    vec2 stood=textureLod(uClothStood,uv,log2(CLOTH_MIRROR_SOFTEST)-1.0).rg;
    if(stood.g<=1e-5) return vec4(0.0);
    float blur=clamp(CLOTH_MIRROR_SPREAD*uReflectionLook.x*unit*texels.x*stood.r/stood.g,1.0,CLOTH_MIRROR_SOFTEST);
    float level=max(log2(blur)-1.0,0.0);
    vec2 radius=0.5*blur/texels;
    vec4 cloth=vec4(0.0);
    for(int i=0;i<CLOTH_MIRROR_TAPS;i++)
        cloth+=textureLod(uClothPicture,uv+lightDisc(i,CLOTH_MIRROR_TAPS,0.0)*radius,level);
    cloth/=float(CLOTH_MIRROR_TAPS);
    vec3 colour=cloth.rgb/max(cloth.a,1e-5);
    colour/=max(1.0-dot(colour,vec3(0.2126,0.7152,0.0722)),0.02);
    return vec4(colour*cloth.a,cloth.a);
}
#endif
"""

__all__ = ["BLOCK", "CLOTH_MIRROR_GLSL", "FRAGMENT", "VERTEX"]
