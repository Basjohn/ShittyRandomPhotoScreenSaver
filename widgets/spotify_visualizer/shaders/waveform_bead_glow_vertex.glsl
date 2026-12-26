
#ifndef SRPSS_VERTEX_INDEX
#define SRPSS_VERTEX_INDEX
#ifdef VULKAN
#define srpssVertexIndex gl_VertexIndex
#define srpssInstanceIndex gl_InstanceIndex
#else
#define srpssVertexIndex gl_VertexID
#define srpssInstanceIndex gl_InstanceID
#endif
#endif
layout(std140, binding = 18) uniform WaveformBeadGlow {
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec3 uEye;
    vec4 uBeadLook;
    vec4 uBeadColour;
    vec4 uBeadGlowColour;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uGradeStops[6];
    vec4 uGrade;
} blk_WaveformBeadGlow;

#ifndef SRPSS_CONVENTIONS_MAPPING
#define SRPSS_CONVENTIONS_MAPPING
layout(std140, binding = 17) uniform SrpssConventions {
    vec4 srpssConventions;   // the target's: x 1 flips the fragment row; y 1 negates the clip NDC's Y; z, w reserved
} blk_SrpssConventions;
#ifdef SRPSS_NATIVE_CORE
vec2 ndcToUv(vec2 ndc) { return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y) * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) {
    vec2 ndc = uv * 2.0 - 1.0;
    return vec2(ndc.x, blk_SrpssConventions.srpssConventions.y > 0.5 ? -ndc.y : ndc.y);
}
#else
// This renderer: y is 0 for every target and never changes, so these are the authored arithmetic, bit for bit.
vec2 ndcToUv(vec2 ndc) { return ndc * 0.5 + 0.5; }
vec2 uvToNdc(vec2 uv) { return uv * 2.0 - 1.0; }
#endif
float viewDepthFromDepthTexture(float depth) { return depth; }
// IEC 61966-2-1, exactly, for an sRGB asset uploaded as plain RGBA8 (decided F4: no backend's sRGB flag is relied on;
// the GPU filters the encoded values before this decode).
vec3 srgbToLinear(vec3 encoded) {
    return mix(pow((encoded + 0.055) / 1.055, vec3(2.4)), encoded / 12.92, lessThanEqual(encoded, vec3(0.04045)));
}
#endif
#if defined(SRPSS_CONVENTIONS_FRAGMENT) && !defined(SRPSS_CONVENTIONS_FRAGMENT_DECLARED)
#define SRPSS_CONVENTIONS_FRAGMENT_DECLARED
vec2 fragPixel(vec2 targetSize) {
    return vec2(gl_FragCoord.x, blk_SrpssConventions.srpssConventions.x > 0.5 ? targetSize.y - gl_FragCoord.y : gl_FragCoord.y);
}
ivec2 fragTexel(ivec2 targetSize) { return ivec2(fragPixel(vec2(targetSize))); }
vec2 fragUv(vec2 targetSize) { return fragPixel(targetSize) / targetSize; }
#endif

#ifndef SRPSS_TARGET_CLIP
#define SRPSS_TARGET_CLIP
vec4 srpssTargetClip(vec4 clip, vec2 viewport, vec2 targetPx) {
#ifndef SRPSS_GL_FORM_TARGET
    if (blk_SrpssConventions.srpssConventions.z > 0.5) {
        vec2 s = viewport / targetPx;
        clip.xy = clip.xy * s + clip.w * (s - 1.0);
        clip.y = -clip.y;
    }
#endif
    if (blk_SrpssConventions.srpssConventions.w > 0.5) clip.z = 0.5 * (clip.z + clip.w);
    return clip;
}
vec2 srpssSceneUv(vec2 glUv) {
#ifdef SRPSS_GL_FORM_TARGET
    return glUv;
#else
    return blk_SrpssConventions.srpssConventions.z > 0.5 ? vec2(glUv.x, 1.0 - glUv.y) : glUv;
#endif
}
#endif
#if defined(SRPSS_CONVENTIONS_FRAGMENT) && !defined(SRPSS_TARGET_CLIP_FRAGMENT)
#define SRPSS_TARGET_CLIP_FRAGMENT
vec2 srpssGlFragPixel(vec2 targetPx) {
    vec2 p = fragPixel(targetPx);
#ifdef SRPSS_GL_FORM_TARGET
    return p;
#else
    return vec2(p.x, blk_SrpssConventions.srpssConventions.z > 0.5 ? targetPx.y - p.y : p.y);
#endif
}
vec2 srpssGlFragUv(vec2 viewport, vec2 targetPx) { return srpssGlFragPixel(targetPx) / viewport; }
vec4 srpssSceneLod(sampler2D scene, vec2 glUv, float lod) { return textureLod(scene, srpssSceneUv(glUv), lod); }
#ifdef SRPSS_SCENE_ITEM_ONLY
// A pixel's middle never lies on the edge; that of a block of two (VRS) does where the last pixel of an odd size is
// one of them, and that pixel is the scene's.
bool srpssOutsideItem(vec2 viewport, vec2 targetPx) {
    vec2 p = srpssGlFragPixel(targetPx);
    return p.x > viewport.x || p.y > viewport.y;
}
#define srpssItemOnly(viewport, targetPx) if (srpssOutsideItem(viewport, targetPx)) discard
#else
#define srpssItemOnly(viewport, targetPx)
#endif
#endif

const float AXIAL_LEAST=0.5, AXIAL_MOST=2.0;
const vec2 AXIAL_REST=vec2(0.0,0.0), AXIAL_ACROSS=vec2(0.42,0.81);
vec4 axialClip(mat4 mvp, vec3 p) {
    vec4 clip=mvp*vec4(p,1.0);
    float rest=mvp[0][3]*p.x+mvp[1][3]*AXIAL_REST.x+mvp[2][3]*AXIAL_REST.y+mvp[3][3];
    vec3 side=vec3(mvp[0][0],mvp[1][0],mvp[2][0]);  // the camera's sideways direction
    float share=smoothstep(AXIAL_ACROSS.x,AXIAL_ACROSS.y,abs(side.x)/length(side));
    if(rest>0.0 && clip.w>0.0) clip.x*=mix(1.0,clamp(clip.w/rest,AXIAL_LEAST,AXIAL_MOST),share);
    return clip;
}
vec4 axialShift(mat4 mvp, vec3 anchor, vec4 clip) {
    vec4 plain=mvp*vec4(anchor,1.0), shifted=axialClip(mvp,anchor);
    if(plain.w>0.0) clip.x+=(shifted.x-plain.x)/plain.w*clip.w;
    return clip;
}
const bool HALO=true;

layout(location=0) in vec2 aPosition;
struct Bead { vec4 place; vec4 colour; vec4 glow; };
layout(std430,binding=1) readonly buffer Beads { Bead beads[]; } blk_Beads;



                // on the history axis, as the records
           // glow strength, glow reactivity, clarity, unused
         // the bead's own colour, 1 when it has one (0: the ribbon's)
     // the glow's own colour, 1 when it has one (0: the bead's)
layout(location = 0) out vec3 vWorld;
layout(location = 1) flat out vec4 vBall;              // centre, radius
layout(location = 2) flat out vec4 vDye;               // the bead's colour, 1 when the world grade applies to it
layout(location = 3) flat out vec4 vGlow;              // the glow's colour, its strength
// Share of light, a viewport pixel's width there and the halo's reach (world units), 1 when the glow is graded.
layout(location = 4) flat out vec4 vState;
layout(location = 5) flat out float vShown;             // how much of a pixel a distant bead covers: it dims, it does not flicker
layout(location = 6) flat out float vLead;              // 1 for the bead that leads, 0 for its echoes and an idle one (their glow's share)

const float GLOW_GAIN=2.0;       // times brighter on top at a full drive
const float HALO_REACH=1.5;      // bead radii the glow covers past the shell when still
const float HALO_OPENS=1.4;      // and how many more at a full drive

// The ball's right as the eye sees it, also from straight above or below.
vec3 sideOf(vec3 toward) { return normalize(cross(abs(toward.y)>0.999?vec3(0.0,0.0,1.0):vec3(0.0,1.0,0.0),toward)); }
void main() {
    Bead b=blk_Beads.beads[srpssInstanceIndex];
    vec3 centre=b.place.xyz; float radius=b.place.w;
    vec3 toEye=blk_WaveformBeadGlow.uEye-centre; float away=max(length(toEye),1e-3);
    vec3 facing=toEye/away;
    vec3 side=sideOf(facing), up=cross(facing,side);
    // Drawn at least three quarters of a pixel wide to each side, its light shared out over them.
    vec4 clip=blk_WaveformBeadGlow.uMvp*vec4(centre,1.0);
    float pixel=2.0*max(clip.w,1e-3)/max(blk_WaveformBeadGlow.uViewport.y*length(vec3(blk_WaveformBeadGlow.uMvp[0][1],blk_WaveformBeadGlow.uMvp[1][1],blk_WaveformBeadGlow.uMvp[2][1])),1e-6);
    float drawn=max(radius,0.75*pixel); vShown=radius*radius/(drawn*drawn); radius=drawn;
    float drive=clamp(b.glow.x,0.0,1.0)*blk_WaveformBeadGlow.uBeadLook.y;
    float reach=radius*(HALO_REACH+HALO_OPENS*drive);
    // The ball's outline on a plane through its centre, and a pixel and a half for its smooth edge.
    float outline=radius*away/sqrt(max(away*away-radius*radius,1e-6));
    // A bead at the eye is not drawn: from inside it there is no ball to see.
    float extent=away<1.5*radius?0.0:(HALO?outline+reach:outline)+1.5*pixel;
    vec2 corner=(aPosition*2.0-1.0)*extent;
    vWorld=centre+side*corner.x+up*corner.y;
    vBall=vec4(centre,radius);
    bool own=blk_WaveformBeadGlow.uBeadColour.w>0.5, glowOwn=blk_WaveformBeadGlow.uBeadGlowColour.w>0.5;
    vDye=own?vec4(blk_WaveformBeadGlow.uBeadColour.rgb,0.0):vec4(b.colour.rgb,1.0);
    vGlow=vec4(glowOwn?blk_WaveformBeadGlow.uBeadGlowColour.rgb:vDye.rgb,blk_WaveformBeadGlow.uBeadLook.x*(1.0+GLOW_GAIN*drive)*b.glow.y);
    vState=vec4(b.colour.w,pixel,reach,glowOwn?0.0:vDye.w);
    vLead=smoothstep(0.90,1.0,b.glow.y);
    // The ball moves as its centre's axial projection does (``axialShift``), round as it is.
    gl_Position=srpssTargetClip(axialShift(blk_WaveformBeadGlow.uMvp,centre,blk_WaveformBeadGlow.uMvp*vec4(vWorld,1.0)),blk_WaveformBeadGlow.uViewport,blk_WaveformBeadGlow.u_target_px);
}
