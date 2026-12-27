layout(std140, binding = 18) uniform RibbonDraw {
    vec4 uFloorGive;
    vec3 uSurface;
    vec3 uSweepAxis;
    vec3 uFloorContact;
    vec3 uFloorGiveFrame;
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec4 uRim;
    vec3 uEye;
    vec4 uDrawCounts;
    vec4 uDrawBases;
    vec4 uContinuationBefore;
    vec4 uContinuationAfter;
    int uDiagnostic;
    vec4 uViewZ;
    vec4 uStrands;
    vec4 uBody;
    vec4 uFill;
    vec4 uGlint;
    vec4 uTone;
    vec4 uEnds;
    vec3 uMistOrigin;
    vec3 uGlow;
    vec4 uLattice;
    vec2 uLatticeTone;
    vec4 uWeave;
    vec3 uKey;
    vec3 uKeyWay;
    vec4 uGradeStops[6];
    vec4 uGrade;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uPulseRim;
    vec2 uPulseRimShape;
} blk_RibbonDraw;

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

layout(location = 0) out vec4 SceneAccum;
layout(location = 1) out vec4 SceneReveal;
void sceneTransparent(vec3 premultiplied, float alpha, float viewDepth) {
    float z = abs(viewDepth);
    float weight = clamp(10.0 / (1e-5 + pow(z / 5.0, 2.0) + pow(z / 200.0, 6.0)), 1e-2, 3e3);
    weight *= clamp(alpha * 10.0, 0.0, 1.0) + 0.01;
    // The accumulation is half float (max ~65504): a layer's weighted light stays <= 2048, so about 32 bright
    // (HDR) layers at the eye still sum finitely (unbounded, near giants overflowed to infinity / NaN).
    weight = min(weight, 2048.0 / max(1.0, max(max(premultiplied.r, premultiplied.g), premultiplied.b)));
    SceneAccum = vec4(premultiplied, alpha) * weight;
    SceneReveal = vec4(alpha);
}


const vec2 CLOTH_AXIS=vec2(-2.0,0.0);
#define clothBefore() (dot(blk_RibbonDraw.uViewZ,vec4(vWorld,1.0))-dot(blk_RibbonDraw.uViewZ,vec4(vWorld.x,CLOTH_AXIS,1.0)))

const float CLOTH_EVENS=200.0;    // halvings of the threads' contrast a unit behind the nearest sheet
// How much of its threads a sheet standing `before` the axis draws: all of them where it is the nearest that counts. 1
// where the program draws no such picture.
#ifdef SRPSS_CLOTH_FRONT
layout(binding = 12) uniform sampler2D uClothFront;   // the nearest sheet, in the card's pixels, rows up
float clothThreads(float before, vec2 targetPx) {
    float front=texelFetch(uClothFront,ivec2(srpssGlFragPixel(targetPx)),0).r;
    return exp2(-CLOTH_EVENS*max(front-before-0.004,0.0));
}
#else
float clothThreads(float before, vec2 targetPx) { return 1.0; }
#endif

void clothTransparent(vec3 premultiplied, float alpha, float before) {
    float weight=exp2(clamp(7.0*before,-12.0,11.0));
    weight=min(weight,2048.0/max(1.0,max(max(premultiplied.r,premultiplied.g),premultiplied.b)));
    SceneAccum=vec4(premultiplied,alpha)*weight;
    SceneReveal=vec4(alpha);
}
layout(location=2) out vec4 Emission;

layout(location = 0) in vec3 vWorld;
layout(location = 1) in vec3 vNormal;
layout(location = 2) in float vPhase;
layout(location = 3) in float vAcross;
layout(location = 4) in float vEmission;
layout(location = 5) in float vLocal;
layout(location = 6) in float vCoverage;
layout(location = 7) in float vExpanded;
layout(location = 8) in float vFaceScale;        // a widened sheet's share of its face-on width; a curled one's slant to the picture
layout(location = 9) centroid in vec3 vFacing;     // x the same inside its own triangle: at a pixel's middle, past a sliver's edge, it ran on beyond 0
layout(location = 10) flat in vec4 vColour;
layout(location = 11) flat in vec4 vColourB;       // rgb, the ribbon's number
layout(location = 12) in vec4 vTint;
        // local -> view-space z (row 2 of the rebased view matrix)
          // local eye
          // half-width (across units), light, path-length cap, minimum on-screen width (px)
      // count across the width, half-width (strand spacing units), light, warp
         // alpha, tint, strand intensity variation, warp frequency (per phase unit)
         // emissive sheet light, its centre level (edges are 1), rim glow width (across), rim glow light
        // glints per strand per phase unit, chance, light, radius (strand units)
         // strand whiteness, rim whiteness, strand spacing jitter, glint minimum radius (px)
         // how far along from the middle the ribbons begin to fade, and are gone; their light's share
   // packet-local -> mist world translation (packet origin plus the caller's frame)
         // local bloom share, white-hot share, local musical highlight admission
      // spacings across the width, spacings per phase unit (whole), half-width (spacings), light
  // musical gain above the quiet emission, share sent to the bloom
        // the sheet as cloth of its strands (0: an even sheet), how open the spaces between them are,
                            // the key light's sheen on them, how much of that pattern the sheets past the first keep
          // the key light (linear), black without one
       // the way it travels, in this frame

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_RibbonDraw.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_RibbonDraw.uGrade.x)/max(blk_RibbonDraw.uGrade.y-blk_RibbonDraw.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_RibbonDraw.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_RibbonDraw.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_RibbonDraw.uGradeStops[i].rgb,smoothstep(blk_RibbonDraw.uGradeStops[i-1].w,blk_RibbonDraw.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_RibbonDraw.uGrade.z,0.0,1.0));
}

        // clear-air centre x, centre z, radius x, radius z (world units)
   // falloff (radii beyond the edge per e-fold), floor thickening, thickening height, low glow
layout(binding = 8) uniform sampler3D uFogVolume; // integrated in-scatter (rgb) and transmittance (a), exponential view-depth slices
     // world -> the volume camera's view
     // Perspective tangents, unused, asinh scale (0: positive logarithmic depth)
    // near, far, slices, 1 + optional focus depth (0: disabled)

float fogDepthFraction(float depth) {
    if(blk_RibbonDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonDraw.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_RibbonDraw.uFogLens.w)-asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w)) /
            (asinh((blk_RibbonDraw.uFogRange.y-focus)/blk_RibbonDraw.uFogLens.w)-asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w));
    }
    return log(max(depth,blk_RibbonDraw.uFogRange.x)/blk_RibbonDraw.uFogRange.x)/log(blk_RibbonDraw.uFogRange.y/blk_RibbonDraw.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_RibbonDraw.uFogLens.w>0.0) {
        float focus=max(blk_RibbonDraw.uFogRange.w-1.0,0.0);
        return focus+blk_RibbonDraw.uFogLens.w*sinh(mix(asinh((blk_RibbonDraw.uFogRange.x-focus)/blk_RibbonDraw.uFogLens.w),
            asinh((blk_RibbonDraw.uFogRange.y-focus)/blk_RibbonDraw.uFogLens.w),f/blk_RibbonDraw.uFogRange.z));
    }
    return blk_RibbonDraw.uFogRange.x*pow(blk_RibbonDraw.uFogRange.y/blk_RibbonDraw.uFogRange.x,f/blk_RibbonDraw.uFogRange.z);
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
    vec3 v=(blk_RibbonDraw.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_RibbonDraw.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_RibbonDraw.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_RibbonDraw.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_RibbonDraw.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_RibbonDraw.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_RibbonDraw.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_RibbonDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonDraw.uMist.xy)/radii)-1.0)/blk_RibbonDraw.uMistShape.x;
    float low=blk_RibbonDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonDraw.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_RibbonDraw.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_RibbonDraw.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_RibbonDraw.uMist.xy)/radii)-1.0)/max(blk_RibbonDraw.uMistShape.x,1e-3);
    float low=blk_RibbonDraw.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_RibbonDraw.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_RibbonDraw.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_RibbonDraw.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// A monotone stretch of the material coordinate: gather at one edge and fan at the other, without folding or
// creating/destroying strand identities. An additive sine warp could reverse its derivative at large strengths.
float ribbonStrandCoordinate(float across,float phase,float strength,float frequency,float jitter) {
    float stretch=exp(clamp(4.0*strength*sin(6.2831853*phase*frequency),-4.0,4.0));
    float warped=across/max(across+(1.0-across)*stretch,1e-6);
    return warped+jitter*sin(6.2831853*warped*3.0+1.3)/(6.2831853*3.0);
}


// Integral of the periodic pulse, then exact box filtering over the pixel footprint. The old single-line
// approximation faded at 0.35 spacings/pixel and erased still-resolved filaments into a solid sheet.
float strandIntegral(float x, float halfWidth) {
    return floor(x)*2.0*halfWidth+clamp(fract(x)-(0.5-halfWidth),0.0,2.0*halfWidth);
}
float strandCoverage(float x, float halfWidth, float w) {
    float filtered=(strandIntegral(x+0.5*w,halfWidth)-strandIntegral(x-0.5*w,halfWidth))/max(w,1e-4);
    return mix(filtered,2.0*halfWidth,smoothstep(0.65,1.2,w));
}
// Threads of light, each with its own strength, of one another's width 2h and spacing 1. A line far brighter than white may
// not end in the pixel it starts in: half of three times white is still white, and its soft edge came out as a hard step. So
// it is round in section, a Gaussian over its own width and the pixel's, with the light a line of that width has, and its
// long foot is what the eye sees as smooth. x: the light, y: how strong the threads are that it came from.
const float LINE_PIXELS=0.42, LIGHT_OUTSIDE=1.0;
vec3 threadStrengths(float k, float variation);
vec2 threadLight(float x, float h, float w, float variation) {
    float own=0.5*h, spread=LINE_PIXELS*w, foot=0.5/(own*own+spread*spread);
    float off=fract(x)-0.5, peak=0.7979*h*sqrt(2.0*foot);
    vec3 near=peak*exp(-foot*vec3((off+1.0)*(off+1.0),off*off,(off-1.0)*(off-1.0)));   // the thread's own and its neighbours'
    vec3 strong=threadStrengths(floor(x),variation);
    float all=near.x+near.y+near.z, light=dot(near,strong);
    // Closer than the pixels they are one even light: their average, not whichever one a pixel lands on.
    float even=smoothstep(0.65,1.2,w), mean=mix(0.775,0.78,variation);
    return vec2(mix(light,2.0*h*mean,even),mix(light/max(all,1e-5),mean,even));
}
// What is left of a light `inside` pixels from where it ends. Under white it goes over one pixel, exactly the share of that
// pixel it covers. Light above white shows no step until it falls below it, so it starts sooner and its excess goes first:
// the seen edge is one soft pixel wide and stands in the same place however bright the light is. Each channel by itself: a
// red rim's green and blue lie under white, and with the red's long foot it came out thin and deep where it had been hot.
vec3 lightOver(vec3 light) { return smoothstep(vec3(0.8),vec3(2.0),light); }
vec3 lightLeft(vec3 light, vec3 inside) {
    vec3 over=lightOver(light), c=clamp((inside-0.5*(1.0-over))/(1.0+0.8*over),0.0,1.0);
    vec3 shown=min(light,vec3(1.0));
    return shown*c+(light-shown)*pow(c,1.0+3.0*over);
}
float glowLeft(float inside) { return clamp(inside-0.5,0.0,1.0); }      // for a glow, which has no edge to step
// A rim of this light, the thread along an edge: `inside` pixels from its outline, `wide` across. Added to `seen`; returned
// for its glow, a share of the light. It shows as much light, as wide, as a line cut out of the sheet would.
const float RIM_LEAST=1.2;       // the thinnest, in pixels along the rows and the columns: as bright to the eye on a slope
float rimLight(float inside, float wide, vec3 light, float share, inout vec3 seen) {
    float inner=wide+2.0*LIGHT_OUTSIDE-inside;
    seen+=lightLeft(light,vec3(inner))*share;
    return glowLeft(inner)*share;
}
// The woven lattice: two diagonal line families in the sheet's own (warped across, path phase) coordinates.
// Each family is box-filtered like the strands and fades to its average once a spacing nears a pixel, so
// distant or grazing cells settle into an even glow instead of moire. Families combine as a union: a node
// where they cross is no brighter than a line, so the net never knots into white points.
float ribbonLattice(float across, float phase) {
    float u=across*blk_RibbonDraw.uLattice.x, v=phase*blk_RibbonDraw.uLattice.y;
    float a=u+v, b=u-v;
    float la=strandCoverage(a,blk_RibbonDraw.uLattice.z,max(fwidth(a),1e-4));
    float lb=strandCoverage(b,blk_RibbonDraw.uLattice.z,max(fwidth(b),1e-4));
    return la+lb-la*lb;
}
float strandHash(float k) { return fract(sin(k*12.9898+3.1)*43758.5453); }
vec3 threadStrengths(float k, float variation) {     // the thread before, this one, the next
    vec3 hash=vec3(strandHash(k-1.0),strandHash(k),strandHash(k+1.0));
    return mix(0.55+0.45*hash,0.08+2.1*hash*hash,variation);
}

uint ribbonCellHash(uint x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; x^=x>>16;
    return x;
}
float cellHash(float k, float j) {
    return float(ribbonCellHash(uint(int(k))*0x9e3779b9u^uint(int(j))*0x85ebca6bu)&0xffffffu)/16777215.0;
}

// One-sided rim of half-width h (across units) at an edge, box-filtered over w.
float rimCoverage(float edgeDistance, float h, float w) {
    return clamp((h-edgeDistance)/max(w,1e-4)+0.5,0.0,1.0)*min(1.0,2.0*h/max(w,1e-4)+0.25);
}
float viewDepth() { return -dot(blk_RibbonDraw.uViewZ,vec4(vWorld,1.0)); }
// A thin emissive translucent sheet seen at an angle: light and optical depth grow with the path through it,
// 1/|N.V| (capped), while its projected width shrinks by the same factor, so light per unit length is conserved.
// A fixed "grazing" boost instead lit the whole near-edge-on stretch as one flat neon band.
     // as the vertex stage reads it
// How far the sheet faces the viewer here (below 0: its back). A curled one is judged as it is drawn: by the eye's own ray
// its lit side changed along a line across the open sheet. A sheet of light keeps the eye's ray: it has no lit side, and
// the light it gathers where it turns away belongs to its look.
float facingViewer() {
    return blk_RibbonDraw.uSurface.z>0.0 && blk_RibbonDraw.uSurface.x>1e-3?vFaceScale:-dot(normalize(vNormal),normalize(vWorld-blk_RibbonDraw.uEye));
}
float pathLength() {
    float path=min(1.0/max(abs(facingViewer()),1e-4),max(blk_RibbonDraw.uRim.z,1.0));
    return mix(path,vFaceScale,clamp(vExpanded,0.0,1.0));
}
// MSAA shades a covered sample at the pixel centre, which on an edge-on sliver lies far outside the triangle:
// interpolants extrapolate there (across reached -50 and exp() overflowed into the bloom). Clamp before use.
float acrossClamped() { return clamp(vAcross,0.0,1.0); }
// The ribbons run on past any frame that looks across them. A camera looking along them would see where they stop, so
// there they fade away to both sides (``core.waveform_ribbon_view.ribbon_ends``).
float endFade() { return 1.0-smoothstep(blk_RibbonDraw.uEnds.x,blk_RibbonDraw.uEnds.y,abs(vWorld.x+blk_RibbonDraw.uMistOrigin.x)); }
// The sheet as cloth (uWeave.x): strands with a thickness of their own, more of them than space. Along `slant` (1 square
// to the sheet, more at a slant) the strands close over the spaces beside them, as a blind's slats do.
const float STRAND_HALF=0.25;
float weaveAcross(float across) { return ribbonStrandCoordinate(across,vPhase,blk_RibbonDraw.uStrands.w,blk_RibbonDraw.uBody.w,blk_RibbonDraw.uTone.z)*blk_RibbonDraw.uStrands.x; }
// The open share at a point, seen `w` spacings wide, with soft edges. Two sheets' patterns seen through each other beat in
// rings as the folds move, so the first ribbon alone is gauze: the others are close cloth, `kept` as open and with no
// pattern to their spaces.
float weaveSpace(float x, float w, float slant, float kept) {
    float closed=min(2.0*STRAND_HALF*slant,1.0);
    float open=1.0-strandCoverage(x,0.5*closed,max(1.25*w,0.18));   // the exact share over the pixel, a little wide
    return vColourB.a<0.5?open:(1.0-closed)*kept;
}
float weaveOpen(float x, float w, float slant, float kept) { return weaveSpace(x,w,slant,kept)*blk_RibbonDraw.uWeave.y; }
// The share of the body standing there: strands and rims whole, the spaces between them let the rest through.
float weaveCover(float across, float slant, float blur, float kept) {
    float x=weaveAcross(across), wa=max(fwidth(across)*blur,1e-5);
    float rims=max(rimCoverage(across,max(2.0*blk_RibbonDraw.uRim.x,1.5*wa),wa),rimCoverage(1.0-across,max(2.0*blk_RibbonDraw.uRim.x,1.5*wa),wa));
    return 1.0-weaveOpen(x,max(fwidth(x)*blur,1e-4),slant,kept)*(1.0-clamp(rims,0.0,1.0))*blk_RibbonDraw.uWeave.x;
}
// The sheet's own outline, faded in over its last pixels, at its cut edges and where it folds away from the eye (there
// the squared slant grows evenly from 0 on the outline inwards). The scene's samples cannot smooth it: a pale floor is so
// far above white that a pixel half covered by dark cloth still shows white. So the fade is shaped for what is seen; at a
// fold two layers end on one line, and each takes half of it.
const float FOLD_PIXELS=2.2, EDGE_PIXELS=2.2, EDGE_BODY=1.7, EDGE_LIGHT=1.7;
vec2 weaveFade(float across) {   // the share left at the point: x at its cut edges, y at its folds, even steps a pixel
    // How far inside the fold's outline, in pixels: an arc of radius r seen at a slant s stands r*s*s/2 from it. (Taken from
    // the slant's change from pixel to pixel it was a different guess a triangle, and frayed the outline.)
    float inside=0.5*vFacing.y*vFacing.x*vFacing.x;
    return vec2(clamp(min(across,1.0-across)/clamp(EDGE_PIXELS*fwidth(across),1e-5,0.3),0.0,1.0),
                clamp((inside-0.25)/FOLD_PIXELS,0.0,1.0));
}
// What the cloth does not take of a sheet (all but its Filament Body) stood whole up to the last pixel, body and light, and
// ended there in steps. It runs out over the first END_FADE of those pixels, and the light gives what that takes to the pixels
// just inside (END_GIVES: over all of them the sum stays). But where a cut edge lies in a fold's own last pixels there is no
// inside: the rim there is a line narrower than a pixel and all that outlines a sheet seen nearly edge-on. It stays as it was,
// and the body under it, for light without a body stands there as white dashes. (An even sheet, 0, has its own way to end:
// ribbonEdges.)
const float END_FADE=0.6;
const float END_GIVES=0.5*END_FADE/(END_FADE*(0.5-0.35*END_FADE)+0.5*(1.0-END_FADE)*(1.0-END_FADE));
float weaveLeft(vec2 fade, vec2 cloth, float gives) {   // `cloth`: the share its own fade leaves, at a cut edge and at a fold
    vec2 rest=smoothstep(0.0,END_FADE,fade)*(1.0+gives*(1.0-fade));
    rest=mix(rest,vec2(1.0),smoothstep(0.0,0.6,(1.0-fade.x)*(1.0-fade.y)));
    vec2 left=(1.0-blk_RibbonDraw.uWeave.x)*mix(vec2(1.0),rest,min(4.0*blk_RibbonDraw.uWeave.x,1.0))+blk_RibbonDraw.uWeave.x*cloth;
    return min(left.x,left.y);
}
float weaveOutline(float across) {
    vec2 fade=weaveFade(across), gone=1.0-fade;
    return weaveLeft(fade,1.0-vec2(pow(gone.x,EDGE_BODY),pow(gone.y,0.5*EDGE_BODY)),0.0);
}
// The light painted on the cloth fades the other way: a rim is far brighter than what it borders, so half of it still
// looks whole, and its outer side was a row of steps. Fading much faster than the body left a black fringe over a sheet
// behind.
float weaveLightOutline(float across) {
    vec2 fade=weaveFade(across);
    return weaveLeft(fade,vec2(pow(fade.x,EDGE_LIGHT),pow(fade.y,0.5*EDGE_LIGHT)),END_GIVES);
}
// A sheet of light: x how far inside its outlines this point lies, in pixels, y its rims' share of their light for
// their glow, z how much more light a fold gathers here than the sheet does; `seen` the rims' light as it is seen (`rimLight`).
// All from pixels that are counted along the bow itself (bowOutline), not from how fast the numbers change from pixel to
// pixel: near a fold that is no measure of how far the edge is. A flat one drawn wider than it is (edge-on) keeps its edges.
vec3 ribbonEdges(vec3 light, out vec3 seen) {
    vec2 slope=vec2(dFdx(vAcross),dFdy(vAcross));
    float h=blk_RibbonDraw.uRim.x, steep=(abs(slope.x)+abs(slope.y))/max(length(slope),1e-9), least=RIM_LEAST*steep;
    seen=vec3(0.0);
    if(blk_RibbonDraw.uSurface.x<=1e-3) {
        // A pixel its mesh only just touches may have its middle outside: counted there too, or it kept the edge's own light.
        float pixel=max(length(slope),1e-6);
        vec2 inside=vec2(vAcross,1.0-vAcross)/pixel+0.5*LIGHT_OUTSIDE;
        float whole=clamp(vExpanded,0.0,1.0), wide=max(h/pixel,least);
        float glow=rimLight(inside.x,wide,light,1.0,seen)+rimLight(inside.y,wide,light,1.0,seen);
        return vec3(mix(min(inside.x,inside.y),4.0,whole),glow,1.0);
    }
    // q runs towards the side the sheet folds away on; `outer`: pixels to the outline there, the fold or, without one, the
    // cut edge; `under`: pixels of the sheet beyond the fold, folded back behind it; `cut`: to this layer's own cut edge.
    float rise=abs(vFacing.x), bend=max(abs(vFacing.y),1e-3), q=clamp(vFacing.z,-0.9998,0.9998)*(vFacing.x*vFacing.y<0.0?-1.0:1.0);
    float fold=rise/(2.0*bend), rim=1.0-2.0*h;                // where the near edge's rim ends, by its own width
    bool folds=fold<1.0, behind=folds && q>fold;
    float under=folds?bend*(1.0-fold)*(1.0-fold):0.0;
    float outer=folds?bend*(q-fold)*(q-fold):(1.0-q)*(rise-bend*(1.0+q));
    float cut=behind?under-outer:(1.0+q)*(rise+bend*(1.0-q));
    // A pinch of a few pixels has room for no more than a part of the foot, or the ribbon's brightest place would be a hole.
    float tall=folds?bend*(1.0+fold)*(1.0+fold):2.0*rise;
    float left=min(outer,cut)/clamp(tall/3.0,0.4,1.0);
    // An edge that lies less than a rim's own room behind the fold has its rim on the outline, drawn by the sheet in front;
    // where the two places meet the strip behind takes it over. Each as wide as the rim is there, seen from here.
    // (Up to a few pixels apart the fold and the edge both shine: the one line there is as strong as the two.)
    float line=least;
    least*=1.0+0.62*smoothstep(0.5,2.0,under)*(1.0-smoothstep(2.5,4.0,under));
    float back=rim>fold?bend*(1.0-rim)*(1.0+rim-2.0*fold):under, front=rim<fold?bend*(fold-rim)*(fold-rim):0.0;
    float wide=max(folds?max(back,front):(1.0-rim)*(rise-bend*(1.0+rim)),least);
    float meet=wide+2.0*LIGHT_OUTSIDE+0.2, here=1.0-smoothstep(meet-0.3,meet+0.3,under);
    // A fold shines too, the less the further its cut edge has gone: the ribbon is outlined on both sides wherever it turns.
    float shines=folds?max(here,min(1.15*steep/max(under,1e-3),1.0)):1.0;
    float glow=behind?rimLight(cut,max(back,least),light,1.0-here,seen)
                     :rimLight(outer,mix(line,wide,here),light,shines,seen)
                      +rimLight(cut,max(2.0*h*(rise+2.0*bend*(1.0-h)),least),light,1.0,seen);
    // Towards a fold the path through the sheet grows as one over the root of the distance. The soft foot begins outside the
    // sheet and would let the last pixels' share go: this much more there is the average over the pixel of the sheet's own.
    float own=max(outer-LIGHT_OUTSIDE,0.0);
    float gathers=folds?clamp(2.0*(sqrt(own+0.5)-sqrt(max(own-0.5,0.0)))*sqrt(outer),1.0,2.5):1.0;
    return vec3(left,glow,gathers);
}
vec3 ribbonColour() {
    vec3 own=mix(mix(vColour.rgb,vColourB.rgb,acrossClamped()),vTint.rgb,clamp(vTint.a,0.0,1.0));
    return graded(own,vWorld.x+blk_RibbonDraw.uMistOrigin.x);
}

layout(std430,binding=2) readonly buffer PulseRimField { float pulseRimSamples[]; } blk_PulseRimField;
       // field edge x (history axis), inverse covered length, strength (0: off), tap spread (u)
  // inverse reference field level, response ceiling
const int PULSE_RIM_SAMPLES=385;
float pulseRimTap(float u) {
    // Every index stays inside the bound buffer whatever its size (no robust buffer access).
    int last=min(PULSE_RIM_SAMPLES,blk_PulseRimField.pulseRimSamples.length())-1;
    float s=u*float(PULSE_RIM_SAMPLES)-0.5;
    float i=floor(s);
    int a=clamp(int(i),0,last), b=clamp(int(i)+1,0,last);
    return mix(blk_PulseRimField.pulseRimSamples[a],blk_PulseRimField.pulseRimSamples[b],s-i);
}
float pulseRimField(float x) {
    float u=(x-blk_RibbonDraw.uPulseRim.x)*blk_RibbonDraw.uPulseRim.y;
    return 0.25*pulseRimTap(u-blk_RibbonDraw.uPulseRim.w)+0.5*pulseRimTap(u)+0.25*pulseRimTap(u+blk_RibbonDraw.uPulseRim.w);
}
float pulseRimResponse(float x) {
    float level=max(pulseRimField(x),0.0)*blk_RibbonDraw.uPulseRimShape.x;
    return blk_RibbonDraw.uPulseRimShape.y*tanh(level*level/blk_RibbonDraw.uPulseRimShape.y);
}

// A strand's lit ridge: bright along its middle, dark beside it, its average once a pixel holds a whole one.
float weaveRidge(float x, float w) {
    float d=clamp(abs(fract(x)-0.5)/STRAND_HALF,0.0,1.0);
    return mix(0.3+0.9*pow(1.0-d*d,2.0),0.6,smoothstep(0.15,0.45,w));
}
// All of it at this point but, for cloth, its fading outline; `net` its woven net's part, `ribbonGlow` the light its bloom is
// made of: a glow has no edge to step, so its light keeps an even foot.
vec3 ribbonGlow;
vec3 ribbonLightWhole(out vec3 net) {
    float across=acrossClamped();
    float x=ribbonStrandCoordinate(across,vPhase,blk_RibbonDraw.uStrands.w,blk_RibbonDraw.uBody.w,blk_RibbonDraw.uTone.z)*blk_RibbonDraw.uStrands.x;
    float w=max(fwidth(x),1e-4);
    vec2 threads=threadLight(x,blk_RibbonDraw.uStrands.y,w,blk_RibbonDraw.uBody.z);
    float strands=threads.x, strength=threads.y;
    // For light a pixel's width before the clamp: a pair of pixels astride the edge measured half of it, and faded in steps.
    float wa=max(fwidth(across),1e-5), whole=fwidth(vAcross);
    // (A sheet of cloth may be drawn as light alone, in the floor's mirror: it curls all the same.)
    bool cloth=blk_RibbonDraw.uWeave.x>0.0 || blk_RibbonDraw.uSurface.z>0.0;
    if(!cloth) wa=clamp(whole,1e-5,0.5);
    // The boundaries are luminous filaments, not a slab of emissive sheet. Give both a resolved core even in
    // quiet/narrow sheets. Their brightness must not depend on the two edges' different surface normals.
    float rimWidth=max(blk_RibbonDraw.uRim.x,min(.5,mix(1.2,3.2,blk_RibbonDraw.uWeave.x)*wa));     // cloth fades its last pixels: the rim stands inside them
    float scale=max(vEmission,0.0)*endFade()*blk_RibbonDraw.uEnds.z*mistTransmittance(vWorld+blk_RibbonDraw.uMistOrigin);
    vec3 colour=ribbonColour(), rimColour=mix(colour,vec3(1.0),blk_RibbonDraw.uTone.y);
    float rims=cloth?rimCoverage(across,rimWidth,wa)+rimCoverage(1.0-across,rimWidth,wa):0.0;
    // The sheet itself glows (both references): a fill brightening toward the edges, a wide rim glow beside
    // the crisp rim line, then strands and their glints on top.
    float edge=min(across,1.0-across);
    float fill=blk_RibbonDraw.uFill.x*mix(blk_RibbonDraw.uFill.y,1.0,pow(1.0-2.0*edge,2.0));
    float rimGlow=blk_RibbonDraw.uFill.w*exp(-edge/max(blk_RibbonDraw.uFill.z,min(.5,2.0*wa)));
    // Cloth glows on its strands, not in the spaces between them, and holds no woven net.
    if(blk_RibbonDraw.uWeave.x>0.0) {
        float strand=mix(1.0,weaveRidge(x,w),blk_RibbonDraw.uWeave.x);
        fill*=strand;
        rimGlow*=strand;
        // A sliver of a fold seen edge-on is no rim, though a pixel there takes in both edges, nor is a cut edge that
        // lies in a fold's last pixels: it came out in some of them and not in others, a row of red dots along the fold.
        float sliver=max(smoothstep(0.2,0.45,wa),1.0-smoothstep(0.0,0.7,weaveFade(across).y))*blk_RibbonDraw.uWeave.x;
        rims*=1.0-sliver;
        rimGlow*=1.0-sliver;
    }
    float glints=0.0;
    if(blk_RibbonDraw.uGlint.x>0.0 && blk_RibbonDraw.uGlint.z>0.0) {
        // Sparse bright points riding strands, fixed to the absolute path phase: they travel with the history.
        // Differentiate continuous coordinates before the divergent cell test. The hashed cell offset is
        // constant within each cell and must never enter derivatives at a neighbouring strand boundary.
        vec2 alongGradient=vec2(dFdx(vPhase),dFdy(vPhase))*blk_RibbonDraw.uGlint.x;
        vec2 acrossGradient=vec2(dFdx(x),dFdy(x));
        float determinant=alongGradient.x*acrossGradient.y-alongGradient.y*acrossGradient.x;
        float k=floor(x);
        float along=vPhase*blk_RibbonDraw.uGlint.x+strandHash(k)*7.0;
        float j=floor(along);
        float chance=clamp(blk_RibbonDraw.uGlint.y*(1.0+blk_RibbonDraw.uGlow.z*max(vEmission-0.6,0.0)),0.0,1.0);
        if(cellHash(k,j)<chance && abs(determinant)>1e-10) {
            // Invert the local surface-to-screen Jacobian. Dividing each coordinate by fwidth separately
            // assumes perpendicular projected axes and stretches points into dashes on skewed folds.
            vec2 delta=vec2(fract(along)-0.5,fract(x)-0.5);
            vec2 pixel=vec2(acrossGradient.y*delta.x-alongGradient.y*delta.y,
                            -acrossGradient.x*delta.x+alongGradient.x*delta.y)/determinant;
            float radiusPx=max(blk_RibbonDraw.uGlint.w/max(w,1e-4),max(blk_RibbonDraw.uTone.w,0.75));
            float r2=dot(pixel,pixel)/(radiusPx*radiusPx);
            // Glints belong to resolved strands: they fade with them, never smear across a sub-pixel sheet.
            glints=exp(-3.0*r2)*min(1.0,radiusPx*radiusPx)*(1.0-smoothstep(0.35,0.9,w));
        }
    }
    // The lattice glows in the sheet's own colour, quiet at rest and lit by the knot's music above its quiet level.
    float lattice=0.0;
    if(blk_RibbonDraw.uLattice.w>0.0 && blk_RibbonDraw.uWeave.x<0.5)
        lattice=ribbonLattice(x/blk_RibbonDraw.uStrands.x,vPhase)*blk_RibbonDraw.uLattice.w*(1.0-2.0*blk_RibbonDraw.uWeave.x)
                *(1.0+blk_RibbonDraw.uLatticeTone.x*max(vEmission-0.6,0.0));
    // The body glows in its saturated colour; strands and rims carry the near-white light (the mock's look).
    // The brightest strands burn white-hot at their cores; the rest keep their colour.
    float hot=clamp(blk_RibbonDraw.uTone.x+blk_RibbonDraw.uGlow.y*smoothstep(0.9,1.9,strength),0.0,1.0);
    vec3 sheet=colour*fill+mix(colour,vec3(1.0),hot)*strands*blk_RibbonDraw.uStrands.z
               +mix(colour,vec3(1.0),0.6)*glints*blk_RibbonDraw.uGlint.z;
    vec3 boundary=colour*rimGlow+rimColour*rims*blk_RibbonDraw.uRim.y, rim=rimColour*blk_RibbonDraw.uRim.y*scale, seen=vec3(0.0), edges=vec3(1.0);
    if(blk_RibbonDraw.uPulseRim.z>0.0) boundary*=1.0+blk_RibbonDraw.uPulseRim.z*pulseRimResponse(vWorld.x+blk_RibbonDraw.uMistOrigin.x);
    if(blk_RibbonDraw.uPulseRim.z>0.0) rim*=1.0+blk_RibbonDraw.uPulseRim.z*pulseRimResponse(vWorld.x+blk_RibbonDraw.uMistOrigin.x);
    if(!cloth) edges=ribbonEdges(rim,seen);
    float sheetScale=min(pathLength()*edges.z,max(blk_RibbonDraw.uRim.z,1.0))*clamp(vCoverage,0.0,1.0);
    net=colour*lattice*sheetScale*scale;
    vec3 light=(sheet*sheetScale+boundary)*scale+net;
    ribbonGlow=light;
    if(cloth) return light;
    ribbonGlow=(light+rim*edges.y)*glowLeft(edges.x);
    net*=glowLeft(edges.x);
    return lightLeft(light+seen,vec3(edges.x));
}
vec3 ribbonLight(out vec3 net) {
    vec3 light=ribbonLightWhole(net);
    float outline=weaveLightOutline(acrossClamped());
    ribbonGlow*=outline;
    return light*outline;
}

const float RIBBON_LIGHT_CEILING=1024.0;
// The write scaled down (its hue kept) so its largest channel stays at most the ceiling; below it, unchanged.
vec3 ribbonLightCeiling(vec3 light) {
    float largest=max(max(light.r,light.g),light.b);
    return largest>RIBBON_LIGHT_CEILING?light*(RIBBON_LIGHT_CEILING/largest):light;
}
// A reflection target adds every write's luminance-weighted height in its half-float alpha: Group Wave's stacked
// light passed 65504 there (human input 252; OpenGL's blend went infinite, its mips NaN, the floor's reflection dark
// where Vulkan's saturated). Kept to one ceiling a write, so 63 stacked writes stay finite; only light far past
// white is weighted less (its contact hardening reads it a little lower, as Vulkan's saturated alpha did).
float ribbonHeightWeight(float weighted) {
    return clamp(weighted,-RIBBON_LIGHT_CEILING,RIBBON_LIGHT_CEILING);
}
// What a sheet of this glow sends to the bloom. The lattice keeps its own (smaller) share: a lit net must stay a net, not a
// white haze.
vec4 ribbonBloom(vec3 glow, vec3 net) {
    vec3 glowing=ribbonLightCeiling((glow-net*(1.0-blk_RibbonDraw.uLatticeTone.y))*blk_RibbonDraw.uGlow.x);
    return vec4(glowing,dot(glowing,vec3(0.2126,0.7152,0.0722)));
}

// How far a thread's gleam is spread over its neighbours even close by: at none of it lit cloth was a comb of bright and
// black lines.
const float THREADS_BLEND=0.6;
vec3 weaveLit(float across, vec3 dye, float threads) {   // threads: 0 the weave's even average, 1 as woven
    vec3 to=normalize(blk_RibbonDraw.uEye-vWorld), light=-blk_RibbonDraw.uKeyWay, n=normalize(vNormal);
    if(dot(blk_RibbonDraw.uKey,blk_RibbonDraw.uKey)<=0.0) return dye;
    // The sheet is swept along x, so across it is square to both the sweep and the sheet's face: smooth as the normal is.
    // (Taken from the screen's own derivatives it was one direction a triangle, and the sheen came out in ticks.)
    vec3 over=cross(n,vec3(1.0,0.0,0.0));
    over/=max(length(over),1e-4);
    if(facingViewer()<0.0) n=-n;
    vec3 along=cross(over,n);
    float x=weaveAcross(across), w=max(fwidth(x),1e-4), whole=mix(1.0,mix(THREADS_BLEND,1.0,smoothstep(0.15,0.45,w)),threads);
    // A thread's own roundness, brought back to flat at the middle of the space beside it: held at its edge's lean all the
    // way there, it met the next thread's opposite lean in one step, a jagged line along every thread.
    float s=(fract(x)-0.5)/STRAND_HALF, held=sign(s)*min(abs(s),(0.5/STRAND_HALF-abs(s))/(0.5/STRAND_HALF-1.0))*(1.0-whole);
    vec3 ridge=normalize(n*sqrt(1.0-0.85*held*held)+over*0.92*held);
    float facing=dot(n,light), lit=max(dot(ridge,light),0.0);
    vec3 halfway=normalize(light+to);
    float turned=max(1.0-dot(along,halfway)*dot(along,halfway),0.0);
    float satin=0.4*pow(turned,30.0)+0.6*pow(turned,3.0);
    vec2 leaning=vec2(dot(halfway,n),dot(halfway,over));
    float middle=clamp(leaning.y/max(length(leaning),1e-4)/0.92,-0.8,0.8);
    const float LINE=0.34;
    float seen=sqrt(LINE*LINE+pow(0.8*w/STRAND_HALF,2.0)), off=(s-middle)/seen;
    float line=LINE/seen*exp(-0.5*off*off);
    float gleam=satin*mix(line,2.5066*LINE*STRAND_HALF,whole)*smoothstep(-0.25,0.35,facing);
    vec3 through=dye*max(-facing,0.0);
    // Even turned from the light the threads stand out: the room's own light lies on their ridges, more on what looks up.
    float room=(0.6+0.4*n.y)*mix(weaveRidge(x,1.0),weaveRidge(x,w),threads);
    // Silk's gleam takes some of its dye; the soft light on it is the room's, with no colour of its own.
    vec3 own=ribbonColour();
    vec3 silk=mix(vec3(1.0),own/max(max(own.r,own.g),max(own.b,1e-4)),0.12);
    float strength=dot(blk_RibbonDraw.uKey,vec3(0.2126,0.7152,0.0722));
    return dye*(0.35+0.65*lit)+blk_RibbonDraw.uWeave.z*(blk_RibbonDraw.uKey*silk*0.6*gleam+strength*(0.03*lit+0.05*room*room))+blk_RibbonDraw.uKey*through*0.5;
}

vec3 clothPaintCeiling(vec3 light) {
    float largest=max(max(light.r,light.g),light.b), over=max(largest-0.5,0.0);
    const float ROOM=1.1;
    return over>0.0?light*((0.5+ROOM*(1.0-exp(-over/ROOM)))/largest):light;
}

void main() {
    srpssItemOnly(blk_RibbonDraw.uViewport,blk_RibbonDraw.u_target_px);
    Emission=vec4(0.0);
    float alpha=clamp((1.0-pow(1.0-blk_RibbonDraw.uBody.x,pathLength()))*clamp(vCoverage,0.0,1.0)*endFade()
                      *mistTransmittance(vWorld+blk_RibbonDraw.uMistOrigin)*clamp(vColour.a,0.0,1.0),0.0,0.95);
    vec3 body=ribbonColour()*blk_RibbonDraw.uBody.y;
    if(blk_RibbonDraw.uWeave.x>0.0) {
        float across=acrossClamped();
        float outline=weaveOutline(across);
        float before=clothBefore(), threads=clothThreads(before,blk_RibbonDraw.u_target_px);
        alpha*=mix(weaveCover(across,pathLength(),8.0,blk_RibbonDraw.uWeave.w),weaveCover(across,pathLength(),1.0,blk_RibbonDraw.uWeave.w),threads)*outline;
        // Its light is painted on it here, so a sheet in front dims what glows behind it.
        vec3 net;
        body=mix(body,weaveLit(across,body,threads),blk_RibbonDraw.uWeave.x);
        float left=weaveLightOutline(across);
        vec3 paint=clothPaintCeiling(ribbonLightWhole(net))*left;
        clothTransparent(body*alpha+paint*blk_RibbonDraw.uWeave.x,alpha,before);
        // All cloth leaves the light pass nothing but its bloom, made of the light just worked out: written here, the light
        // pass draws no sheet (``light_draws``).
        if(blk_RibbonDraw.uWeave.x>=1.0) Emission=ribbonBloom(ribbonGlow*left,net);
    } else sceneTransparent(body*alpha,alpha,viewDepth());
}
