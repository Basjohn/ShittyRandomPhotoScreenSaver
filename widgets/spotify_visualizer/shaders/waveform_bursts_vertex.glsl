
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
layout(std140, binding = 18) uniform RibbonBurstDraw {
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    float uNow;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uGradeStops[6];
    vec4 uGrade;
} blk_RibbonBurstDraw;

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

layout(location=0) in vec2 aPosition;
struct Burst { vec4 p; vec4 velocity; vec4 colour; vec4 look; };
layout(std430,binding=1) readonly buffer Bursts { Burst particles[]; } blk_Bursts;




layout(location = 0) out vec2 vUv;
layout(location = 1) out vec3 vWorld;
layout(location = 2) flat out vec3 vColour;
layout(location = 3) flat out float vLight;
layout(location = 4) flat out float vGlow;
layout(location = 5) flat out float vCore;
void main() {
    Burst b=blk_Bursts.particles[srpssInstanceIndex];
    gl_Position=vec4(2.0,2.0,2.0,1.0); vUv=vec2(0);vWorld=vec3(0);vColour=vec3(0);vLight=0.0;vGlow=0.0;vCore=1.0;
    float age=blk_RibbonBurstDraw.uNow-b.p.w, life=b.velocity.w;
    if(life<=0.0 || age<0.0 || age>=life) return;
    vec3 world=b.p.xyz+b.velocity.xyz*age/(1.0+0.5*age);
    world.y=max(0.03,world.y);
    vec4 clip=axialClip(blk_RibbonBurstDraw.uMvp,world);
    if(clip.w<=1e-6) return;
    vUv=aPosition*2.0-1.0;vWorld=world;
    vGlow=b.look.w;
    // Gentle finite life: a quick ignition, a bright first third, then a long smooth fade to zero at death.
    float fade=smoothstep(0.0,0.12,age)*(1.0-smoothstep(0.3*life,life,age));
    float extent=b.colour.w*(1.0+4.0*vGlow)*0.5;  // pixel half-extent; raster support mirrors this bound
    // The lit core never collapses below a readable pixel; the remaining quad is the particle's own halo.
    float core=max(0.5*b.colour.w*(0.6+0.4*fade),1.0), reach=max(extent,core);
    vCore=core/reach;
    clip.xy+=vUv*2.0*reach/blk_RibbonBurstDraw.uViewport*clip.w;
    gl_Position=srpssTargetClip(clip,blk_RibbonBurstDraw.uViewport,blk_RibbonBurstDraw.u_target_px);
    vColour=mix(b.colour.rgb,vec3(1.0),b.look.y);
    vLight=b.look.x*fade*(0.8+0.2*sin(age*10.0+b.look.z*6.2831853));
}
