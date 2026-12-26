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

#define SRPSS_CONVENTIONS_FRAGMENT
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



layout(location = 0) in vec2 vUv;
layout(location = 1) in vec3 vWorld;
layout(location = 2) flat in vec3 vColour;
layout(location = 3) flat in float vLight;
layout(location = 4) flat in float vGlow;
layout(location = 5) flat in float vCore;
layout(location=0) out vec4 FragColor;
#ifdef SRPSS_NO_EMISSION
vec4 Emission;
#else
layout(location=1) out vec4 Emission;
#endif

        // clear-air centre x, centre z, radius x, radius z (world units)
   // falloff (radii beyond the edge per e-fold), floor thickening, thickening height, low glow
layout(binding = 8) uniform sampler3D uFogVolume; // integrated in-scatter (rgb) and transmittance (a), exponential view-depth slices
     // world -> the volume camera's view
     // Perspective tangents, unused, asinh scale (0: positive logarithmic depth)
    // near, far, slices, 1 + optional focus depth (0: disabled)

float fogDepthFraction(float depth) {
    if(blk_RibbonBurstDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonBurstDraw.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_RibbonBurstDraw.uFogLens.w)-asinh((blk_RibbonBurstDraw.uFogRange.x-focus)/blk_RibbonBurstDraw.uFogLens.w)) /
            (asinh((blk_RibbonBurstDraw.uFogRange.y-focus)/blk_RibbonBurstDraw.uFogLens.w)-asinh((blk_RibbonBurstDraw.uFogRange.x-focus)/blk_RibbonBurstDraw.uFogLens.w));
    }
    return log(max(depth,blk_RibbonBurstDraw.uFogRange.x)/blk_RibbonBurstDraw.uFogRange.x)/log(blk_RibbonBurstDraw.uFogRange.y/blk_RibbonBurstDraw.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_RibbonBurstDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonBurstDraw.uFogRange.w-1.0,0.0);
        return focus+blk_RibbonBurstDraw.uFogLens.w*sinh(mix(asinh((blk_RibbonBurstDraw.uFogRange.x-focus)/blk_RibbonBurstDraw.uFogLens.w),
            asinh((blk_RibbonBurstDraw.uFogRange.y-focus)/blk_RibbonBurstDraw.uFogLens.w),f/blk_RibbonBurstDraw.uFogRange.z));
    }
    return blk_RibbonBurstDraw.uFogRange.x*pow(blk_RibbonBurstDraw.uFogRange.y/blk_RibbonBurstDraw.uFogRange.x,f/blk_RibbonBurstDraw.uFogRange.z);
}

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

// Volume coordinates of a world point: xy over the view, z the continuous slice (0 at near, slices at far).
vec3 fogCoordinate(vec3 world) {
    vec3 v=(blk_RibbonBurstDraw.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_RibbonBurstDraw.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_RibbonBurstDraw.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_RibbonBurstDraw.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_RibbonBurstDraw.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_RibbonBurstDraw.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_RibbonBurstDraw.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_RibbonBurstDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonBurstDraw.uMist.xy)/radii)-1.0)/blk_RibbonBurstDraw.uMistShape.x;
    float low=blk_RibbonBurstDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonBurstDraw.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_RibbonBurstDraw.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_RibbonBurstDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonBurstDraw.uMist.xy)/radii)-1.0)/max(blk_RibbonBurstDraw.uMistShape.x,1e-3);
    float low=blk_RibbonBurstDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonBurstDraw.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_RibbonBurstDraw.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_RibbonBurstDraw.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_RibbonBurstDraw.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_RibbonBurstDraw.uGrade.x)/max(blk_RibbonBurstDraw.uGrade.y-blk_RibbonBurstDraw.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_RibbonBurstDraw.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_RibbonBurstDraw.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_RibbonBurstDraw.uGradeStops[i].rgb,smoothstep(blk_RibbonBurstDraw.uGradeStops[i-1].w,blk_RibbonBurstDraw.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_RibbonBurstDraw.uGrade.z,0.0,1.0));
}

void main() {
    srpssItemOnly(blk_RibbonBurstDraw.uViewport,blk_RibbonBurstDraw.u_target_px);
    float r=dot(vUv,vUv);
    if(r>1.0) discard;
    // Core: a soft disc of the authored size. Halo: a broad, coloured falloff filling the glow extent.
    float core=exp(-2.5*r/(vCore*vCore));
    float halo=0.02*vGlow*exp(-6.0*r)*(1.0-smoothstep(0.5,1.0,r));
    float lightShape=core+halo;
    vec3 light=graded(vColour,vWorld.x)*vLight*lightShape*mistTransmittance(vWorld);
    FragColor=vec4(light,0.0);
    Emission=vec4(light,dot(light,vec3(0.2126,0.7152,0.0722)));
}
