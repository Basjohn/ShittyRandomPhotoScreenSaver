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




layout(location = 0) in vec3 vWorld;
layout(location = 1) flat in vec4 vBall;
layout(location = 2) flat in vec4 vDye;
layout(location = 3) flat in vec4 vGlow;
layout(location = 4) flat in vec4 vState;
layout(location = 5) flat in float vShown;
layout(location = 6) flat in float vLead;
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
    if(blk_WaveformBeadGlow.uFogLens.w>0.0) {
        float focus=max(blk_WaveformBeadGlow.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_WaveformBeadGlow.uFogLens.w)-asinh((blk_WaveformBeadGlow.uFogRange.x-focus)/blk_WaveformBeadGlow.uFogLens.w)) /
            (asinh((blk_WaveformBeadGlow.uFogRange.y-focus)/blk_WaveformBeadGlow.uFogLens.w)-asinh((blk_WaveformBeadGlow.uFogRange.x-focus)/blk_WaveformBeadGlow.uFogLens.w));
    }
    return log(max(depth,blk_WaveformBeadGlow.uFogRange.x)/blk_WaveformBeadGlow.uFogRange.x)/log(blk_WaveformBeadGlow.uFogRange.y/blk_WaveformBeadGlow.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_WaveformBeadGlow.uFogLens.w>0.0) {
        float focus=max(blk_WaveformBeadGlow.uFogRange.w-1.0,0.0);
        return focus+blk_WaveformBeadGlow.uFogLens.w*sinh(mix(asinh((blk_WaveformBeadGlow.uFogRange.x-focus)/blk_WaveformBeadGlow.uFogLens.w),
            asinh((blk_WaveformBeadGlow.uFogRange.y-focus)/blk_WaveformBeadGlow.uFogLens.w),f/blk_WaveformBeadGlow.uFogRange.z));
    }
    return blk_WaveformBeadGlow.uFogRange.x*pow(blk_WaveformBeadGlow.uFogRange.y/blk_WaveformBeadGlow.uFogRange.x,f/blk_WaveformBeadGlow.uFogRange.z);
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
    vec3 v=(blk_WaveformBeadGlow.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_WaveformBeadGlow.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_WaveformBeadGlow.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_WaveformBeadGlow.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_WaveformBeadGlow.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_WaveformBeadGlow.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_WaveformBeadGlow.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_WaveformBeadGlow.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformBeadGlow.uMist.xy)/radii)-1.0)/blk_WaveformBeadGlow.uMistShape.x;
    float low=blk_WaveformBeadGlow.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformBeadGlow.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_WaveformBeadGlow.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_WaveformBeadGlow.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformBeadGlow.uMist.xy)/radii)-1.0)/max(blk_WaveformBeadGlow.uMistShape.x,1e-3);
    float low=blk_WaveformBeadGlow.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformBeadGlow.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_WaveformBeadGlow.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_WaveformBeadGlow.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_WaveformBeadGlow.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_WaveformBeadGlow.uGrade.x)/max(blk_WaveformBeadGlow.uGrade.y-blk_WaveformBeadGlow.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_WaveformBeadGlow.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_WaveformBeadGlow.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_WaveformBeadGlow.uGradeStops[i].rgb,smoothstep(blk_WaveformBeadGlow.uGradeStops[i-1].w,blk_WaveformBeadGlow.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_WaveformBeadGlow.uGrade.z,0.0,1.0));
}

const vec3 LUMA=vec3(0.2126,0.7152,0.0722);
vec3 sideOf(vec3 toward) { return normalize(cross(abs(toward.y)>0.999?vec3(0.0,0.0,1.0):vec3(0.0,1.0,0.0),toward)); }
// The pixel's ray against the ball: the nearest point to its centre, in radii (xyz, its length w: 1 on the outline).
vec4 ballMiss(vec3 ray) {
    vec3 from=blk_WaveformBeadGlow.uEye-vBall.xyz;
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

void main() {
    srpssItemOnly(blk_WaveformBeadGlow.uViewport,blk_WaveformBeadGlow.u_target_px);
    vec4 miss=ballMiss(normalize(vWorld-blk_WaveformBeadGlow.uEye));
    // Brightest on the shell itself. Into the glass it falls over a third of a radius, so the middle stays clear;
    // outward over a share of its reach, to exactly nothing at the quad's inner circle.
    float past=miss.w-1.0, reach=max(vState.z/vBall.w,1e-3);          // radii
    float rest=max(0.0,1.0-past/reach);
    float halo=past<0.0?exp(past*3.4):exp(-past/(0.17*reach))*rest*rest;
    vec3 toEye=normalize(blk_WaveformBeadGlow.uEye-vBall.xyz);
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

    // The ball itself, as light: the floor shows a soft column of it, never its glass.
    light+=dyeAt(vDye,vDye.w)*vState.x*(1.0-smoothstep(0.75,1.0,miss.w));
    light*=mistTransmittance(vBall.xyz)*vShown;
    float weight=dot(light,LUMA);
    FragColor=vec4(light,weight*vBall.y);          // alpha: luminance-weighted height, as the ribbons'
    Emission=vec4(light,weight);
}
