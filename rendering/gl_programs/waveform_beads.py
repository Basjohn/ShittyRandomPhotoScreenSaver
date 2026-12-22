"""Waveform's Bead on the native core: a glass sphere and its glow, each traced on one quad (operator, 16 Dec).

``BEADS_*`` is the glass: a sphere solved per pixel on a quad facing the eye, opaque with its own depth, drawn after the
floor and before the ribbons. So a ribbon behind the bead is hidden, one in front crosses it, and the bead's own ribbon
runs into it and out again. What the glass bends is real: the ray that leaves the ball is followed to a plane a little
behind it, and that point is looked up in a small picture of the ribbons' light this frame by the same camera
(``ribbon_behind``, the ribbons' own light pass at ``waveform_plan.bead_view_size``, drawn only while a bead is on
screen). The floor's planar reflection cannot serve: the low camera's mirrored view ends well below the crests.

``HALO_*`` is its glow, the shell's own light: brightest on the outline, gone a little way into the glass and a little
way out, so it belongs to the bead and is no disc behind it (operator: "attached to the shell/bead not escaping it"). It
is added after the ribbons without a depth test (the floor in front of the bead must not cut it), and drawn again in the
mirrored camera (``HALO_MIRROR_FRAGMENT``, with the ball's own light, since the reflection cannot read itself) so the
wet floor reflects the bead.

The records are ``core.waveform_ribbon_beads.standing``'s, on the history axis: the eye and the matrices are too, so
Travel Direction mirrors the beads with the ribbons. Native only: the Python scene (``scene3d.waveform``), kept for its
tests and the lab, draws no beads.
"""
from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_FRAGMENT_GLSL, SRPSS_TARGET_CLIP_VERTEX_GLSL
from rendering.gl_programs.mist import FOG_TEXTURE_UNIT, MIST_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.ribbon import AXIAL_CLIP_WORLD_GLSL, RIBBON_GRADE_GLSL
from rendering.gl_programs.scene3d import SCENE_EMISSION_OUTPUT_GLSL

#: How the glow drive opens the halo, at Glow Reactivity 1: brighter and further the livelier the waveform.
_MUSIC_GLSL = """
const float GLOW_GAIN=2.0;       // times brighter on top at a full drive
const float HALO_REACH=1.5;      // bead radii the glow covers past the shell when still
const float HALO_OPENS=1.4;      // and how many more at a full drive
"""

# One vertex stage for both draws, the quad's half extent the only difference (``HALO`` true: the halo's).
_VERTEX = """
layout(location=0) in vec2 aPosition;
struct Bead { vec4 place; vec4 colour; vec4 glow; };
layout(std430,binding=1) readonly buffer Beads { Bead beads[]; };
uniform mat4 uMvp;
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec3 uEye;                // on the history axis, as the records
uniform vec4 uBeadLook;           // glow strength, glow reactivity, clarity, unused
uniform vec4 uBeadColour;         // the bead's own colour, 1 when it has one (0: the ribbon's)
uniform vec4 uBeadGlowColour;     // the glow's own colour, 1 when it has one (0: the bead's)
out vec3 vWorld;
flat out vec4 vBall;              // centre, radius
flat out vec4 vDye;               // the bead's colour, 1 when the world grade applies to it
flat out vec4 vGlow;              // the glow's colour, its strength
// Share of light, a viewport pixel's width there and the halo's reach (world units), 1 when the glow is graded.
flat out vec4 vState;
flat out float vShown;             // how much of a pixel a distant bead covers: it dims, it does not flicker
flat out float vLead;              // 1 for the bead that leads, 0 for its echoes and an idle one (their glow's share)
""" + _MUSIC_GLSL + """
// The ball's right as the eye sees it, also from straight above or below.
vec3 sideOf(vec3 toward) { return normalize(cross(abs(toward.y)>0.999?vec3(0.0,0.0,1.0):vec3(0.0,1.0,0.0),toward)); }
void main() {
    Bead b=beads[gl_InstanceID];
    vec3 centre=b.place.xyz; float radius=b.place.w;
    vec3 toEye=uEye-centre; float away=max(length(toEye),1e-3);
    vec3 facing=toEye/away;
    vec3 side=sideOf(facing), up=cross(facing,side);
    // Drawn at least three quarters of a pixel wide to each side, its light shared out over them.
    vec4 clip=uMvp*vec4(centre,1.0);
    float pixel=2.0*max(clip.w,1e-3)/max(uViewport.y*length(vec3(uMvp[0][1],uMvp[1][1],uMvp[2][1])),1e-6);
    float drawn=max(radius,0.75*pixel); vShown=radius*radius/(drawn*drawn); radius=drawn;
    float drive=clamp(b.glow.x,0.0,1.0)*uBeadLook.y;
    float reach=radius*(HALO_REACH+HALO_OPENS*drive);
    // The ball's outline on a plane through its centre, and a pixel and a half for its smooth edge.
    float outline=radius*away/sqrt(max(away*away-radius*radius,1e-6));
    // A bead at the eye is not drawn: from inside it there is no ball to see.
    float extent=away<1.5*radius?0.0:(HALO?outline+reach:outline)+1.5*pixel;
    vec2 corner=(aPosition*2.0-1.0)*extent;
    vWorld=centre+side*corner.x+up*corner.y;
    vBall=vec4(centre,radius);
    bool own=uBeadColour.w>0.5, glowOwn=uBeadGlowColour.w>0.5;
    vDye=own?vec4(uBeadColour.rgb,0.0):vec4(b.colour.rgb,1.0);
    vGlow=vec4(glowOwn?uBeadGlowColour.rgb:vDye.rgb,uBeadLook.x*(1.0+GLOW_GAIN*drive)*b.glow.y);
    vState=vec4(b.colour.w,pixel,reach,glowOwn?0.0:vDye.w);
    vLead=smoothstep(0.90,1.0,b.glow.y);
    // The ball moves as its centre's axial projection does (``axialShift``), round as it is.
    gl_Position=srpssTargetClip(axialShift(uMvp,centre,uMvp*vec4(vWorld,1.0)),uViewport,u_target_px);
}
"""

_INPUTS = """
uniform vec2 uViewport;
uniform vec2 u_target_px;
uniform vec3 uEye;
in vec3 vWorld;
flat in vec4 vBall;
flat in vec4 vDye;
flat in vec4 vGlow;
flat in vec4 vState;
flat in float vShown;
flat in float vLead;
layout(location=0) out vec4 FragColor;
""" + SCENE_EMISSION_OUTPUT_GLSL + MIST_GLSL + RIBBON_GRADE_GLSL + """
const vec3 LUMA=vec3(0.2126,0.7152,0.0722);
vec3 sideOf(vec3 toward) { return normalize(cross(abs(toward.y)>0.999?vec3(0.0,0.0,1.0):vec3(0.0,1.0,0.0),toward)); }
// The pixel's ray against the ball: the nearest point to its centre, in radii (xyz, its length w: 1 on the outline).
vec4 ballMiss(vec3 ray) {
    vec3 from=uEye-vBall.xyz;
    vec3 nearest=(from-dot(from,ray)*ray)/vBall.w;
    return vec4(nearest,length(nearest));
}
// The night is a little lighter above than below: a ball's outline is brightest at its crown and thins toward its
// foot, so it reads as round. An even line all the way round reads as a flat ring.
float crown(vec3 outward, vec3 up) { float high=0.5+0.5*dot(outward,up); return mix(0.16,1.35,high*high*(3.0-2.0*high)); }
vec3 dyeAt(vec4 colour, float gradedShare) { return gradedShare>0.5?graded(colour.rgb,vBall.x):colour.rgb; }
// A small round light on the ball's disc (radii), never finer than its pixels: a distant bead's dims, it does not
// flicker.
float glint(vec2 disc, vec2 at, float size, float pixel) {
    vec2 off=disc-at;
    float shown=max(size,0.9*pixel), share=size/shown;
    return exp(-dot(off,off)/(shown*shown))*share*share;
}
// The glow's light: the ribbon's hue at full light (a quiet palette's colours are dark; its bead still shines), or the
// colour chosen for it as it was chosen.
vec3 glowLight() {
    vec3 colour=dyeAt(vGlow,vState.w);
    float most=max(colour.r,max(colour.g,colour.b));
    return (vState.w>0.5?colour*(max(most,0.85)/max(most,1e-3)):colour)*vGlow.w;
}
"""

_GLASS_FRAGMENT = SRPSS_TARGET_CLIP_FRAGMENT_GLSL + AXIAL_CLIP_WORLD_GLSL + """
uniform mat4 uMvp;
uniform vec3 uBackdrop;
uniform vec4 uBeadLook;
uniform sampler2D uBehind;        // the ribbons' light through this camera, OpenGL's rows, mipmapped
""" + _INPUTS + """
const float IOR=1.5;              // glass
// How far behind the bead its glass looks for the ribbons (world units): near enough that a small bead shows bent
// ribbons, not a crowd of them.
float behind() { return 0.6+2.5*vBall.w; }
// The light arriving at the ball from direction ``way``: the ribbons where the ray meets their plane behind the bead,
// read from the picture of them, over the night. A ray back toward the viewer sees only the night.
vec3 around(vec3 from, vec3 way, vec3 facing, float level) {
    float away=-dot(way,facing);
    float travel=clamp((behind()+dot(from-vBall.xyz,facing))/max(away,0.12),0.0,16.0);
    vec4 clip=axialClip(uMvp,from+way*travel);   // the ribbons' picture is drawn axially
    vec2 uv=ndcToUv(clip.xy/max(clip.w,1e-3));
    vec2 inside=smoothstep(vec2(0.0),vec2(0.06),uv)*smoothstep(vec2(0.0),vec2(0.06),1.0-uv);
    vec3 light=textureLod(uBehind,clamp(uv,vec2(0.0),vec2(1.0)),level).rgb;
    return uBackdrop+min(light,vec3(8.0))*inside.x*inside.y*smoothstep(0.0,0.3,away);
}
// The ribbons' light a little way from the ball, spread wide: what falls on it from that side.
vec3 fallingFrom(vec3 at, float level) {
    vec4 clip=axialClip(uMvp,at);
    return min(textureLod(uBehind,clamp(ndcToUv(clip.xy/max(clip.w,1e-3)),vec2(0.0),vec2(1.0)),level).rgb,vec3(8.0));
}
void main() {
    srpssItemOnly(uViewport,u_target_px);
    vec3 ray=normalize(vWorld-uEye);
    vec4 miss=ballMiss(ray);
    float edge=max(fwidth(miss.w),1e-5);
    float coverage=clamp((1.0-miss.w)/edge+0.5,0.0,1.0)*vShown;
    if(coverage<=0.003) discard;
    float facing=sqrt(max(0.0,1.0-miss.w*miss.w));       // how squarely it faces the eye: 1 mid ball, 0 at its rim
    vec3 normal=normalize(miss.xyz-ray*facing);
    vec3 toEye=normalize(uEye-vBall.xyz);
    vec3 side=sideOf(toEye), up=cross(toEye,side);
    vec3 colour=dyeAt(vDye,vDye.w);
    vec3 dye=colour/max(max(colour.r,max(colour.g,colour.b)),1e-3);
    float clarity=clamp(uBeadLook.z,0.0,1.0);
    // Through the ball: bent in, across, and bent out again. A ball always lets the ray out.
    vec3 within=refract(ray,normal,1.0/IOR);
    float chord=-2.0*dot(within,normal);                 // radii of glass crossed
    vec3 exitNormal=normalize(normal+within*chord);
    vec3 beyond=refract(within,-exitNormal,IOR);
    if(dot(beyond,beyond)<1e-6) beyond=within;
    // The level whose texels the ball's minified picture resolves: about its own pixels across the texture's.
    vec2 size=vec2(textureSize(uBehind,0));
    float reduced=size.y/uViewport.y;                    // the picture's share of the scene's resolution
    // A ball is a lens one and a half radii long: this many times smaller is what it shows, and more so toward its rim.
    float shrunk=behind()/(1.5*vBall.w)*(1.0+2.5*(1.0-facing));
    float level=clamp(log2(max(shrunk*reduced,1.0)),0.0,6.0);
    vec3 seen=around(vBall.xyz+exitNormal*vBall.w,beyond,toEye,level);
    vec3 bounced=reflect(ray,normal);
    vec3 sheen=around(vBall.xyz+normal*vBall.w,bounced,toEye,level+1.0);
    float fresnel=0.05+0.95*pow(1.0-facing,4.0);
    // Where the light comes from: the ribbons' own, compared on four sides of the ball. The highlight, the light
    // gathered opposite it and the pearl's shading all turn with it, so nothing on the ball is lit from where there is
    // no light.
    const float ASIDE=1.0;                               // how far to each side it looks (world units)
    float wide=clamp(log2(max(0.8*ASIDE*reduced/max(vState.y,1e-6),1.0)),0.0,7.0);
    vec3 right=fallingFrom(vBall.xyz+side*ASIDE,wide), left=fallingFrom(vBall.xyz-side*ASIDE,wide);
    vec3 high=fallingFrom(vBall.xyz+up*ASIDE,wide), low=fallingFrom(vBall.xyz-up*ASIDE,wide);
    vec4 amounts=vec4(dot(right,LUMA),dot(left,LUMA),dot(high,LUMA),dot(low,LUMA));
    vec2 lean=vec2(amounts.x-amounts.y,amounts.z-amounts.w)/(dot(amounts,vec4(1.0))+0.02);
    float leaning=length(lean), oneSided=smoothstep(0.03,0.30,leaning);
    vec2 toward=lean/max(leaning,1e-4);
    vec4 from=max(vec4(lean.x,-lean.x,lean.y,-lean.y),vec4(0.0));
    vec3 falling=(right*from.x+left*from.y+high*from.z+low*from.w)/max(dot(from,vec4(1.0)),1e-4);
    float amount=dot(falling,LUMA);
    vec3 lamp=mix(falling/max(max(falling.r,max(falling.g,falling.b)),1e-4),vec3(1.0),0.55)
             *oneSided*amount/(amount+0.12);
    // Coloured glass: deeper where more of it is crossed; Clarity 0 is a dense, softly lit pearl.
    vec3 filtered=seen*pow(mix(vec3(1.0),dye,0.92)+vec3(0.02),vec3(chord*mix(1.4,0.30,clarity)));
    vec3 key=normalize((side*toward.x+up*toward.y)*oneSided+0.6*toEye);
    vec3 back=normalize(side*toward.x+up*toward.y-0.62*toEye);
    float lit=0.5+0.5*dot(normal,key);
    vec3 pearl=colour*(0.10+0.80*lit*lit);
    vec3 body=mix(pearl,filtered+colour*0.10,mix(0.25,1.0,clarity));
    // The light the ball gathers: a bright crescent low in the glass, opposite the highlight.
    float gathered=pow(max(dot(beyond,back),0.0),7.0);
    body+=mix(dye,vec3(1.0),0.12)*lamp*gathered*(1.1+0.6*clarity);
    // Light caught along the rim, where the glass turns away: what makes it read as a ball of light and not a hole.
    float rim=pow(1.0-facing,3.0);
    float crowned=crown(normal,up);
    body+=colour*rim*(0.55+0.35*clarity)*crowned;
    // Its own glow fills it from inside, strongest at the heart.
    vec3 glow=glowLight();
    body+=glow*(0.06+0.16*facing*facing);
    body*=mix(0.42,1.14,smoothstep(-0.9,0.7,dot(normal,up)));      // and it is darker toward its foot
    // Polish: small glints where light falls on the glass. One toward the strongest light, one opposite while there is
    // light there too: they move and go with the ribbons around the bead.
    vec2 disc=vec2(dot(normal,side),dot(normal,up));
    float opposite=dot(amounts,from.yxwz)/max(dot(from,vec4(1.0)),1e-4);
    vec3 polish=lamp*(3.4*glint(disc,toward*0.58,0.085,edge)
                      +2.0*opposite/(opposite+0.35)*glint(disc,-toward*0.70,0.055,edge));
    // Under even light (a bead on its own ribbon) none of those shows: one soft glint of its own light stays by its
    // crown, as the others come up it goes.
    polish+=mix(dye,vec3(1.0),0.6)*(1.0-oneSided*amount/(amount+0.12))
           *(1.1*glint(disc,vec2(-0.34,0.52),0.15,edge)+0.9*glint(disc,vec2(-0.40,0.58),0.06,edge));
    vec3 surface=mix(body,sheen,fresnel)+polish;
    surface*=vState.x;
    vec3 hit=vBall.xyz+normal*vBall.w;
    vec3 shown=mistOver(surface,uBackdrop,hit);
    // The window depth of OpenGL's clip on every backend. A rim pixel less than half covered stands behind the ball, so
    // a ribbon there still draws over it instead of leaving a dark hairline.
    vec4 clip=uMvp*vec4(hit+ray*(coverage<0.5?2.0*vBall.w:0.0),1.0);
    gl_FragDepth=clamp(0.5*clip.z/clip.w+0.5,0.0,1.0);
    FragColor=vec4(shown*coverage,coverage);
    vec3 glowing=(polish*0.55+glow*0.35*facing)*vState.x*coverage*mistTransmittance(hit);
    Emission=vec4(glowing,dot(glowing,LUMA));
}
"""

_HALO_BODY = """
void main() {
    srpssItemOnly(uViewport,u_target_px);
    vec4 miss=ballMiss(normalize(vWorld-uEye));
    // Brightest on the shell itself. Into the glass it falls over a third of a radius, so the middle stays clear;
    // outward over a share of its reach, to exactly nothing at the quad's inner circle.
    float past=miss.w-1.0, reach=max(vState.z/vBall.w,1e-3);          // radii
    float rest=max(0.0,1.0-past/reach);
    float halo=past<0.0?exp(past*3.4):exp(-past/(0.17*reach))*rest*rest;
    vec3 toEye=normalize(uEye-vBall.xyz);
    vec3 side=sideOf(toEye), up=cross(toEye,side);
    float crowned=crown(miss.xyz/max(miss.w,1e-3),up);
    // The glow leans to the crown with the outline, evenly again further out.
    vec3 light=glowLight()*1.15*halo*mix(0.55+0.45*crowned,1.0,clamp(past/(0.5*reach),0.0,1.0));
    // The lit rim: a fine soft line on the outline itself, over the ribbons. It sets the ball off from a ribbon of its
    // own colour, and covers the pixels where a bright ribbon behind starts and stops.
    float width=max(0.03,1.1*fwidth(miss.w)), along=(miss.w-1.0)/width;
    // The leader's never sinks under a crossing ribbon, and blue, dark to the eye at full light, is lifted some.
    vec3 dye=dyeAt(vDye,vDye.w);
    float dark=dot(dye,LUMA)/max(max(dye.r,max(dye.g,dye.b)),1e-3);
    float lifted=mix(1.0,1.0+0.9*smoothstep(0.45,0.10,dark),vLead);
    light+=(dye*0.55+glowLight()*0.30)*vState.x*exp(-along*along)*max(crowned,0.40*vLead)*lifted;
    // The leading bead carries a lit heart, away from its highlight; its echoes are clear glass. It is drawn here, over
    // the ribbon the bead runs on, which would cut a light inside the ball in half.
    vec2 heart=vec2(dot(miss.xyz,side),dot(miss.xyz,up))-vec2(0.12,-0.16);
    light+=(mix(dye,vec3(1.0),0.22)*0.8+glowLight()*0.35)*vState.x*vLead*lifted*exp(-dot(heart,heart)*13.0);
"""
_HALO_FRAGMENT = SRPSS_TARGET_CLIP_FRAGMENT_GLSL + _INPUTS + _HALO_BODY + """
    light*=mistTransmittance(vBall.xyz)*vShown;
    FragColor=vec4(light,0.0);
    vec3 glowing=light*0.3;
    Emission=vec4(glowing,dot(glowing,LUMA));
}
"""
_HALO_MIRROR_FRAGMENT = SRPSS_TARGET_CLIP_FRAGMENT_GLSL + _INPUTS + _HALO_BODY + """
    // The ball itself, as light: the floor shows a soft column of it, never its glass.
    light+=dyeAt(vDye,vDye.w)*vState.x*(1.0-smoothstep(0.75,1.0,miss.w));
    light*=mistTransmittance(vBall.xyz)*vShown;
    float weight=dot(light,LUMA);
    FragColor=vec4(light,weight*vBall.y);          // alpha: luminance-weighted height, as the ribbons'
    Emission=vec4(light,weight);
}
"""

#: The unit of the glass's picture of the ribbons.
BEHIND_UNIT = 2
_HEAD = "#version 460 core\n"
# Binding plan: the records' storage 1, the mist volume 8, the ribbons' picture 2, the pass block 18.
GLASS_VERTEX, (GLASS_FRAGMENT,), GLASS_BLOCK = portable_program(
    _HEAD + SRPSS_TARGET_CLIP_VERTEX_GLSL + AXIAL_CLIP_WORLD_GLSL + "const bool HALO=false;\n" + _VERTEX,
    (_HEAD + _GLASS_FRAGMENT,),
    block="WaveformBeads", samplers={"uFogVolume": FOG_TEXTURE_UNIT, "uBehind": BEHIND_UNIT})
HALO_VERTEX, (HALO_FRAGMENT, HALO_MIRROR_FRAGMENT), HALO_BLOCK = portable_program(
    _HEAD + SRPSS_TARGET_CLIP_VERTEX_GLSL + AXIAL_CLIP_WORLD_GLSL + "const bool HALO=true;\n" + _VERTEX,
    (_HEAD + _HALO_FRAGMENT, _HEAD + _HALO_MIRROR_FRAGMENT), block="WaveformBeadGlow",
    samplers={"uFogVolume": FOG_TEXTURE_UNIT})

__all__ = ["GLASS_BLOCK", "GLASS_FRAGMENT", "GLASS_VERTEX", "HALO_BLOCK", "HALO_FRAGMENT", "HALO_MIRROR_FRAGMENT",
           "HALO_VERTEX"]
