"""The ribbons' mirror image in the floor, for its reflection styles Mirror, Soft Mirror and Light Pools (Vulkan only;
Streaks draws their light out into columns instead, and Light Pools does under its
pools: ``waveform_ribbon.columnReflection``). ``RIBBON_MIRROR_FRAGMENT``
draws the sheets through the mirrored camera, their layers added in any order; this program makes one picture of them,
and the floor reads it (``RIBBON_MIRROR_GLSL``): crisp, softened by a Gaussian, or as pools of light.

The picture comes before any softening on purpose: the layers' weights tell near from far steeply, so a blurred sum of
them let the nearest sheet's faintest fringe paint over all that was behind it, in steps. A colour is stored as
``c/(1+its luminance)``: a rim far brighter than white, blurred with the dark cloth beside it, left red blots."""
from __future__ import annotations

from core.waveform_ribbon_view import AXIAL_REST_PACKET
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
uniform sampler2D uLeft;    // the light left behind them (a)
layout(location=0) out vec4 Picture;
void main() {
    ivec2 at=ivec2(min(gl_FragCoord.xy,uViewport-1.0));
    vec4 paint=texelFetch(uPaint,at,0);
    float cover=clamp(1.0-texelFetch(uLeft,at,0).a,0.0,1.0);
    vec3 colour=paint.a>0.0?max(paint.rgb/paint.a,vec3(0.0)):vec3(0.0);
    colour/=1.0+dot(colour,vec3(0.2126,0.7152,0.0722));
    Picture=vec4(colour*cover,cover);
}
"""

VERTEX, (FRAGMENT,), BLOCK = portable_program(VERTEX, (FRAGMENT,), block="WaveformClothMirror",
                                              samplers={"uPaint": 0, "uLeft": 1})

#: The floor's reader (``waveform_ribbon.FLOOR_FRAGMENT``), with ``light_view_glsl``'s disc. ``uMirror``: how much of the
#: image the floor shows, how far a sheet a unit high spreads (Soft Mirror; below 0: Mirror) or the widest a pool gets, a
#: pool's radius now (0: no pools), both in heights of the view.
RIBBON_MIRROR_GLSL = f"""
#ifdef SRPSS_CLOTH_MIRROR
const float RIBBON_AXIS_Z={float(AXIAL_REST_PACKET[1])!r};   // where the ribbons hang, along the floor
""" + """
vec4 mirrorColour(vec3 stored, float cover) {
    return vec4(stored/max(1.0-dot(stored,vec3(0.2126,0.7152,0.0722)),0.02)*cover,cover);
}
// A true picture of the ribbons, softened by a Gaussian drawn out along the view, as a wet floor draws a light out.
// `sigma`: how far along the view it spreads, in widths of the view (0: the picture itself).
const int MIRROR_TAPS=24;
const float MIRROR_LONGEST=0.09, MIRROR_SIDE=0.4, MIRROR_REACH=2.2;   // heights of the view; of sigma; in sigmas
vec4 mirrorSoft(vec2 uv, float sigma) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float along=min(sigma*texels.x,MIRROR_LONGEST*texels.y);
    vec2 radius=MIRROR_REACH*along*vec2(MIRROR_SIDE,1.0);
    float level=max(log2(max(sqrt(3.14159*radius.x*radius.y/float(MIRROR_TAPS)),1.0)),0.0), sum=0.0;
    vec4 image=vec4(0.0);
    if(along<=0.0) image=textureLod(uClothPicture,uv,0.0);
    else {
        for(int i=0;i<MIRROR_TAPS;i++) {
            vec2 at=lightDisc(i,MIRROR_TAPS,0.0);
            float weight=exp(-0.5*MIRROR_REACH*MIRROR_REACH*dot(at,at));
            image+=textureLod(uClothPicture,uv+at*radius/texels,level)*weight;
            sum+=weight;
        }
        image/=sum;
    }
    return mirrorColour(image.rgb/max(image.a,1e-5),image.a);
}
// The picture on open water: its small waves, too fine to see, lean every way at once and draw each light out along the view,
// from `from` to `to` (about `uv`, two spreads of their lean either way). The bright parts lead, so a light keeps its core.
// `pixel`: how far apart in the picture two neighbouring pixels look (its two sides). A ripple's flank throws them far apart:
// the light that lies between them is the pixel's too, or it broke up into single pixels. The same taps gather it, spread
// over the pixel as well: read out of a blurred picture instead it lost its brightness, since a rim many times brighter
// than white is stored as little more than white.
const int WATER_TAPS=16;
vec4 mirrorDrawn(vec2 uv, vec2 from, vec2 to, vec4 pixel) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float apart=max(length(pixel.xy*texels),length(pixel.zw*texels));
    float level=max(log2(max(max(1.5*length((to-from)*texels)/float(WATER_TAPS),0.5*apart),1.0)),0.0), sum=0.0, cover=0.0, bright=0.0, hot=1e-9;
    vec3 colour=vec3(0.0);
    for(int i=0;i<WATER_TAPS;i++) {
        float t=(float(i)+0.5)*2.0/float(WATER_TAPS)-1.0, weight=exp(-2.0*t*t);
        vec2 off=1.5*(fract(vec2(0.7549,0.5698)*(float(i)+0.5))-0.5);
        vec4 tap=textureLod(uClothPicture,uv+(t<0.0?-t*from:t*to)+pixel.xy*off.x+pixel.zw*off.y,level);
        float lum=dot(tap.rgb,vec3(0.2126,0.7152,0.0722));
        sum+=weight; cover+=weight*tap.a; bright+=weight*lum*lum; hot+=weight*lum;
        colour+=weight*lum*tap.rgb;
    }
    colour/=hot;                                             // the hue and level of the light along it, the bright first
    float level2=dot(colour,vec3(0.2126,0.7152,0.0722));
    colour*=sqrt(bright/sum)/max(level2,1e-6);
    return vec4(colour/max(1.0-dot(colour,vec3(0.2126,0.7152,0.0722)),0.02),cover/sum);
}
// Pools of light, as a city's on a wet street: the picture in cells, each cell's light one round soft pool where that light
// lies in it, larger and brighter with it. Cells are averages, so a pool slides and swells as the ribbons pass; it never
// jumps. Under each its light smears toward the eye, broken by the road (`grain`: 1 where it is even). `radius`: a full
// pool's, in heights of the view; `widest`: the most it gets with the music, which alone lays the cells out: laid by the
// radius of the moment, every lamp slid over the floor as the music grew.
const float SMEAR_LENGTH=1.4, SMEAR_WIDTH=0.45, SMEAR_LIGHT=1.1;   // cells; of a pool's radius; of its light
float poolHash(vec2 cell) { return fract(sin(dot(cell,vec2(127.1,311.7)))*43758.5453); }
vec4 mirrorPools(vec2 uv, float radius, float widest, float grain) {
    vec2 texels=vec2(textureSize(uClothPicture,0));
    float side=1.05*max(widest,radius)*texels.y;              // a cell, in texels
    vec2 here=uv*texels/side, base=floor(here);
    float level=log2(max(0.5*side,1.0)), cover=0.0;
    vec3 colour=vec3(0.0);
    for(int y=-1;y<=3;y++) for(int x=-1;x<=1;x++) {
        vec2 cell=base+vec2(x,y), lot=vec2(poolHash(cell),poolHash(cell+19.7));
        vec3 light=vec3(0.0);
        vec2 place=vec2(0.0);
        float sum=0.0, weights=1e-12;
        for(int i=0;i<4;i++) {
            vec2 at=vec2(float(i&1),float(i>>1))*0.5+0.25;
            vec3 tap=textureLod(uClothPicture,(cell+at)*side/texels,level).rgb;
            float bright=dot(tap,vec3(0.2126,0.7152,0.0722));
            float most=bright*bright*bright;      // a lamp has the colour of its brightest part, not of all that passes it
            light+=tap*most; place+=at*most; sum+=bright; weights+=most;
        }
        if(sum<=1e-6) continue;
        light/=weights; place/=weights;
        float grey=dot(light,vec3(0.2126,0.7152,0.0722));
        light=max(grey+(light-grey)*1.6,vec3(0.0));
        // Each lamp has its own place and strength, always the same: a street's lights, not a grid's.
        float bright=mix(0.2,1.5,lot.x*lot.x)*(1.0-exp(-0.25*sum/0.07));
        float size=radius*texels.y/side*mix(0.5,1.0,min(bright,1.0));
        vec2 from=(here-cell-mix(0.1+0.8*lot.yx,place,0.45))/size;
        float pool=1.0-smoothstep(0.35,1.0,length(from));
        float below=max(-from.y,0.0)*size, across=from.x/SMEAR_WIDTH;
        float smear=exp(-below/SMEAR_LENGTH-0.5*across*across)*smoothstep(0.0,0.6,-from.y)*(1.0-smoothstep(1.8,2.6,below));
        pool=max(pool,SMEAR_LIGHT*smear*grain);
        float peak=dot(light,vec3(0.2126,0.7152,0.0722));
        colour+=light/max(1.0-peak,0.2)*pool*bright;
        cover=max(cover,min(pool*bright,1.0));
    }
    return vec4(colour,cover);
}
#endif
"""

__all__ = ["BLOCK", "FRAGMENT", "RIBBON_MIRROR_GLSL", "VERTEX"]
