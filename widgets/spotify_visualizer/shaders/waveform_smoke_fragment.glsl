layout(std140, binding = 18) uniform RibbonSmokeDraw {
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec4 uSmokeFrame;
    vec4 uSmokeLook;
    vec4 uSmokeColour;
    vec3 uEye;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
} blk_RibbonSmokeDraw;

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
    if(blk_RibbonSmokeDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonSmokeDraw.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_RibbonSmokeDraw.uFogLens.w)-asinh((blk_RibbonSmokeDraw.uFogRange.x-focus)/blk_RibbonSmokeDraw.uFogLens.w)) /
            (asinh((blk_RibbonSmokeDraw.uFogRange.y-focus)/blk_RibbonSmokeDraw.uFogLens.w)-asinh((blk_RibbonSmokeDraw.uFogRange.x-focus)/blk_RibbonSmokeDraw.uFogLens.w));
    }
    return log(max(depth,blk_RibbonSmokeDraw.uFogRange.x)/blk_RibbonSmokeDraw.uFogRange.x)/log(blk_RibbonSmokeDraw.uFogRange.y/blk_RibbonSmokeDraw.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_RibbonSmokeDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonSmokeDraw.uFogRange.w-1.0,0.0);
        return focus+blk_RibbonSmokeDraw.uFogLens.w*sinh(mix(asinh((blk_RibbonSmokeDraw.uFogRange.x-focus)/blk_RibbonSmokeDraw.uFogLens.w),
            asinh((blk_RibbonSmokeDraw.uFogRange.y-focus)/blk_RibbonSmokeDraw.uFogLens.w),f/blk_RibbonSmokeDraw.uFogRange.z));
    }
    return blk_RibbonSmokeDraw.uFogRange.x*pow(blk_RibbonSmokeDraw.uFogRange.y/blk_RibbonSmokeDraw.uFogRange.x,f/blk_RibbonSmokeDraw.uFogRange.z);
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
    vec3 v=(blk_RibbonSmokeDraw.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_RibbonSmokeDraw.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_RibbonSmokeDraw.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_RibbonSmokeDraw.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_RibbonSmokeDraw.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_RibbonSmokeDraw.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_RibbonSmokeDraw.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_RibbonSmokeDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonSmokeDraw.uMist.xy)/radii)-1.0)/blk_RibbonSmokeDraw.uMistShape.x;
    float low=blk_RibbonSmokeDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonSmokeDraw.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_RibbonSmokeDraw.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_RibbonSmokeDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonSmokeDraw.uMist.xy)/radii)-1.0)/max(blk_RibbonSmokeDraw.uMistShape.x,1e-3);
    float low=blk_RibbonSmokeDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonSmokeDraw.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_RibbonSmokeDraw.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_RibbonSmokeDraw.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}





layout(location = 0) in vec3 vWorld;
layout(location = 1) centroid in vec4 vFace;
layout(location = 2) in vec3 vColour;
layout(location = 3) centroid in vec4 vSheet;
layout(location = 4) in float vAlong;

float smokeUnit(ivec2 cell) {
    uvec2 v = uvec2(cell) * uvec2(1597334673u, 3812015801u);
    uint h = (v.x ^ v.y) * 1597334673u;
    return float((h ^ (h >> 15u)) >> 8u) / 16777215.0;
}
float smokeGrain(vec2 p) {
    ivec2 cell = ivec2(floor(p));
    vec2 f = p - vec2(cell);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(smokeUnit(cell), smokeUnit(cell + ivec2(1, 0)), f.x), mix(smokeUnit(cell + ivec2(0, 1)), smokeUnit(cell + ivec2(1, 1)), f.x), f.y);
}
// Its light and how much it hides. Threads are smoke that left one place of the wick, so they run where it ran; those finer
// than a pixel are the even sheet they would average to, and age blurs them.
vec4 smokeSheet() {
    float u = vSheet.x, age = vSheet.y, born = vSheet.w;
    float across = fwidth(vAlong);
    vec3 view = normalize(vWorld - blk_RibbonSmokeDraw.uEye);
    float wander = u + 0.035 * sin(born * 0.9 + u * 7.0);
    float threads = 0.0, reach = 6.0, share = 0.42;
    for (int i = 0; i < 4; ++i) {
        float seen = (1.0 - smoothstep(i == 0 ? 0.25 : 0.1, i == 0 ? 0.8 : 0.5, across * reach)) * exp(-age * reach / 500.0);
        float grain = smokeGrain(vec2(wander * reach, born * (0.35 + 0.25 * float(i)) + 13.0 * float(i)));
        float line = 1.0 - abs(2.0 * grain - 1.0);            // a thin bright line wherever the grain crosses its middle
        threads += share * seen * (i == 0 ? grain - 0.5 : line * line * line - 0.25);
        reach *= 2.3; share *= 0.95;
    }
    // Its sides, and where it starts and stops, are eaten away unevenly: no sheet ends in a line.
    float torn = 0.6 * smokeGrain(vec2(wander * 5.0, born * 0.9)) + 0.4 * smokeGrain(vec2(wander * 13.0, born * 0.5 + 40.0));
    float whole = smoothstep(0.0, 0.4, u) * smoothstep(0.0, 0.4, 1.0 - u) * smoothstep(0.0, 0.35, vSheet.z);
    float edge = smoothstep(0.0, 0.55, whole - 0.45 * torn * (1.0 - whole));
    float smoke = vSheet.z * exp(blk_RibbonSmokeDraw.uSmokeLook.x * 5.0 * threads);
    float gone = clamp(age / blk_RibbonSmokeDraw.uSmokeFrame.w, 0.0, 1.0);
    smoke *= edge * smoothstep(0.0, 0.9, age) * (1.0 - smoothstep(0.35, 1.0, gone));
    // What this pixel sees of it: the smoke of a piece of sheet over the area it covers, no thinner than the sheet is thick.
    float size = vFace.w, facing = dot(vFace.xyz, view), thick = (0.03 + 0.05 * sqrt(age)) * size;
    float covered = sqrt(facing * facing + thick * thick);
    // Where it turns its edge to the eye it is thinner than a pixel: it burns up to there and goes out softly.
    smoke *= smoothstep(0.0, 0.85, abs(facing) / max(size, 1e-6));
    // Not all the way: smoke this thin would be gone from sight long before it is spent.
    // A sheet crushed along its flow spreads sideways instead: only one seen edge-on burns.
    covered *= max(size, 0.6) / max(size, 1e-6);
    float depth = 0.25 * smoke * pow(max(covered, 0.05) * 0.25, -0.7);
    float seen = 1.0 - exp(-depth);
    float hot = 1.0 - smoothstep(0.25, 1.75, age / blk_RibbonSmokeDraw.uSmokeLook.w);
    vec3 light = mix(blk_RibbonSmokeDraw.uSmokeColour.rgb, vColour * (1.0 + 1.5 * hot), hot);
    // Between the ribbon's colour and its own it is paler than either, as lit smoke is: coral goes over peach.
    light = mix(light, vec3(max(light.r, max(light.g, light.b))), 0.03 + 0.8 * hot * (1.0 - hot)) * blk_RibbonSmokeDraw.uSmokeLook.z;
    return vec4(light * seen, seen * blk_RibbonSmokeDraw.uSmokeLook.y);
}

void main() {
    vec4 sheet = smokeSheet();
    srpssItemOnly(blk_RibbonSmokeDraw.uViewport, blk_RibbonSmokeDraw.u_target_px);
    sheet *= mistTransmittance(vWorld);
    FragColor = sheet;
    Emission = vec4(sheet.rgb, dot(sheet.rgb, vec3(0.2126, 0.7152, 0.0722)));
}
