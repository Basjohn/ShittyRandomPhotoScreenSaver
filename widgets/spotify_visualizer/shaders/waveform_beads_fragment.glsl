layout(std140, binding = 18) uniform WaveformBeads {
    mat4 uMvp;
    vec2 uViewport;
    vec2 u_target_px;
    vec3 uEye;
    vec4 uBeadLook;
    vec4 uBeadColour;
    vec4 uBeadGlowColour;
    vec3 uBackdrop;
    vec4 uMist;
    vec4 uMistShape;
    mat4 uFogView;
    vec4 uFogLens;
    vec4 uFogRange;
    vec4 uGradeStops[6];
    vec4 uGrade;
} blk_WaveformBeads;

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




layout(binding = 2) uniform sampler2D uBehind;        // the ribbons' light through this camera, OpenGL's rows, mipmapped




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
    if(blk_WaveformBeads.uFogLens.w>0.0) {
        float focus=max(blk_WaveformBeads.uFogRange.w-1.0,0.0);
        return (asinh((depth-focus)/blk_WaveformBeads.uFogLens.w)-asinh((blk_WaveformBeads.uFogRange.x-focus)/blk_WaveformBeads.uFogLens.w)) /
            (asinh((blk_WaveformBeads.uFogRange.y-focus)/blk_WaveformBeads.uFogLens.w)-asinh((blk_WaveformBeads.uFogRange.x-focus)/blk_WaveformBeads.uFogLens.w));
    }
    return log(max(depth,blk_WaveformBeads.uFogRange.x)/blk_WaveformBeads.uFogRange.x)/log(blk_WaveformBeads.uFogRange.y/blk_WaveformBeads.uFogRange.x);
}
float fogSliceDepth(float f) {
    if(blk_WaveformBeads.uFogLens.w>0.0) {
        float focus=max(blk_WaveformBeads.uFogRange.w-1.0,0.0);
        return focus+blk_WaveformBeads.uFogLens.w*sinh(mix(asinh((blk_WaveformBeads.uFogRange.x-focus)/blk_WaveformBeads.uFogLens.w),
            asinh((blk_WaveformBeads.uFogRange.y-focus)/blk_WaveformBeads.uFogLens.w),f/blk_WaveformBeads.uFogRange.z));
    }
    return blk_WaveformBeads.uFogRange.x*pow(blk_WaveformBeads.uFogRange.y/blk_WaveformBeads.uFogRange.x,f/blk_WaveformBeads.uFogRange.z);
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
    vec3 v=(blk_WaveformBeads.uFogView*vec4(world,1.0)).xyz;
    float depth=blk_WaveformBeads.uFogLens.w>0.0?-v.z:max(-v.z,1e-4);
    vec2 ndc=v.xy/(blk_WaveformBeads.uFogLens.xy*depth);
    float slice=fogDepthFraction(depth);
    return vec3(ndcToUv(ndc),slice*blk_WaveformBeads.uFogRange.z);
}
vec4 fogVolumeAt(vec3 world) {
    vec3 c=fogCoordinate(world);
    // Texel k holds the integral to the far boundary of slice k; before the first boundary blend from clear air.
    // Level 0 named (the volume has one): no implicit derivative, so a pass may read it after a discard (R-210).
    vec4 s=textureLod(uFogVolume,clamp(vec3(c.xy,(c.z-0.5)/blk_WaveformBeads.uFogRange.z),vec3(0.0),vec3(1.0)),0.0);
    return mix(vec4(0.0,0.0,0.0,1.0),s,clamp(c.z,0.0,1.0));
}
float mistTransmittance(vec3 world) {
    if(blk_WaveformBeads.uFogRange.w>0.5) return fogVolumeAt(world).a;
    if(blk_WaveformBeads.uMistShape.x<=0.0) return 1.0;
    vec2 radii=max(blk_WaveformBeads.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformBeads.uMist.xy)/radii)-1.0)/blk_WaveformBeads.uMistShape.x;
    float low=blk_WaveformBeads.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformBeads.uMistShape.z):0.0;
    return exp(-beyond*beyond*(1.0+blk_WaveformBeads.uMistShape.y*low));
}
// The mist's own colour: the backdrop, lit where the haze is low and near the edge of the clear air, fading into
// darkness deeper in. (Glow by height alone lit the whole far floor.)
vec3 mistColour(vec3 backdrop, vec3 world) {
    vec2 radii=max(blk_WaveformBeads.uMist.zw,vec2(1e-3));
    float beyond=max(0.0,length((world.xz-blk_WaveformBeads.uMist.xy)/radii)-1.0)/max(blk_WaveformBeads.uMistShape.x,1e-3);
    float low=blk_WaveformBeads.uMistShape.z>0.0?exp(-max(world.y,0.0)/blk_WaveformBeads.uMistShape.z):0.0;
    // Deeper mist also darkens (the far floor: dark toward the horizon, lit low).
    return backdrop*(0.35+0.65*exp(-0.25*beyond))*(1.0+blk_WaveformBeads.uMistShape.w*low*exp(-0.6*beyond*beyond));
}
// An opaque surface seen through the mist: the volume's in-scatter in front of it, or the analytic mix.
vec3 mistOver(vec3 surface, vec3 backdrop, vec3 world) {
    if(blk_WaveformBeads.uFogRange.w>0.5) { vec4 fog=fogVolumeAt(world); return surface*fog.a+fog.rgb; }
    return mix(mistColour(backdrop,world),surface,mistTransmittance(world));
}

// World colour grade (a preset look): up to GRADE_STOPS colour nodes at ascending positions across a world-x range,
// and the share they take of the ribbon's own colour. Share 0 leaves every ribbon its own colours. Between two nodes
// the colour eases (smoothstep), so a node is a soft waypoint, never a visible seam.
const int GRADE_STOPS=6;
  // rgb, position along the range (0..1, strictly ascending)
                    // world x of position 0, world x of position 1, share, node count
vec3 graded(vec3 colour, float worldX) {
    if(blk_WaveformBeads.uGrade.z<=0.0) return colour;
    float t=clamp((worldX-blk_WaveformBeads.uGrade.x)/max(blk_WaveformBeads.uGrade.y-blk_WaveformBeads.uGrade.x,1e-3),0.0,1.0);
    int count=clamp(int(blk_WaveformBeads.uGrade.w),1,GRADE_STOPS);
    vec3 grade=blk_WaveformBeads.uGradeStops[0].rgb;
    for(int i=1;i<count;++i)
        grade=mix(grade,blk_WaveformBeads.uGradeStops[i].rgb,smoothstep(blk_WaveformBeads.uGradeStops[i-1].w,blk_WaveformBeads.uGradeStops[i].w,t));
    return mix(colour,grade,clamp(blk_WaveformBeads.uGrade.z,0.0,1.0));
}

const vec3 LUMA=vec3(0.2126,0.7152,0.0722);
vec3 sideOf(vec3 toward) { return normalize(cross(abs(toward.y)>0.999?vec3(0.0,0.0,1.0):vec3(0.0,1.0,0.0),toward)); }
// The pixel's ray against the ball: the nearest point to its centre, in radii (xyz, its length w: 1 on the outline).
vec4 ballMiss(vec3 ray) {
    vec3 from=blk_WaveformBeads.uEye-vBall.xyz;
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

const float IOR=1.5;              // glass
// How far behind the bead its glass looks for the ribbons (world units): near enough that a small bead shows bent
// ribbons, not a crowd of them.
float behind() { return 0.6+2.5*vBall.w; }
// The light arriving at the ball from direction ``way``: the ribbons where the ray meets their plane behind the bead,
// read from the picture of them, over the night. A ray back toward the viewer sees only the night.
vec3 around(vec3 from, vec3 way, vec3 facing, float level) {
    float away=-dot(way,facing);
    float travel=clamp((behind()+dot(from-vBall.xyz,facing))/max(away,0.12),0.0,16.0);
    vec4 clip=axialClip(blk_WaveformBeads.uMvp,from+way*travel);   // the ribbons' picture is drawn axially
    vec2 uv=ndcToUv(clip.xy/max(clip.w,1e-3));
    vec2 inside=smoothstep(vec2(0.0),vec2(0.06),uv)*smoothstep(vec2(0.0),vec2(0.06),1.0-uv);
    vec3 light=textureLod(uBehind,clamp(uv,vec2(0.0),vec2(1.0)),level).rgb;
    return blk_WaveformBeads.uBackdrop+min(light,vec3(8.0))*inside.x*inside.y*smoothstep(0.0,0.3,away);
}
// The ribbons' light a little way from the ball, spread wide: what falls on it from that side.
vec3 fallingFrom(vec3 at, float level) {
    vec4 clip=axialClip(blk_WaveformBeads.uMvp,at);
    return min(textureLod(uBehind,clamp(ndcToUv(clip.xy/max(clip.w,1e-3)),vec2(0.0),vec2(1.0)),level).rgb,vec3(8.0));
}
void main() {
    srpssItemOnly(blk_WaveformBeads.uViewport,blk_WaveformBeads.u_target_px);
    vec3 ray=normalize(vWorld-blk_WaveformBeads.uEye);
    vec4 miss=ballMiss(ray);
    float edge=max(fwidth(miss.w),1e-5);
    float coverage=clamp((1.0-miss.w)/edge+0.5,0.0,1.0)*vShown;
    if(coverage<=0.003) discard;
    float facing=sqrt(max(0.0,1.0-miss.w*miss.w));       // how squarely it faces the eye: 1 mid ball, 0 at its rim
    vec3 normal=normalize(miss.xyz-ray*facing);
    vec3 toEye=normalize(blk_WaveformBeads.uEye-vBall.xyz);
    vec3 side=sideOf(toEye), up=cross(toEye,side);
    vec3 colour=dyeAt(vDye,vDye.w);
    vec3 dye=colour/max(max(colour.r,max(colour.g,colour.b)),1e-3);
    float clarity=clamp(blk_WaveformBeads.uBeadLook.z,0.0,1.0);
    // Through the ball: bent in, across, and bent out again. A ball always lets the ray out.
    vec3 within=refract(ray,normal,1.0/IOR);
    float chord=-2.0*dot(within,normal);                 // radii of glass crossed
    vec3 exitNormal=normalize(normal+within*chord);
    vec3 beyond=refract(within,-exitNormal,IOR);
    if(dot(beyond,beyond)<1e-6) beyond=within;
    // The level whose texels the ball's minified picture resolves: about its own pixels across the texture's.
    vec2 size=vec2(textureSize(uBehind,0));
    float reduced=size.y/blk_WaveformBeads.uViewport.y;                    // the picture's share of the scene's resolution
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
    vec3 shown=mistOver(surface,blk_WaveformBeads.uBackdrop,hit);
    // The window depth of OpenGL's clip on every backend. A rim pixel less than half covered stands behind the ball, so
    // a ribbon there still draws over it instead of leaving a dark hairline.
    vec4 clip=blk_WaveformBeads.uMvp*vec4(hit+ray*(coverage<0.5?2.0*vBall.w:0.0),1.0);
    gl_FragDepth=clamp(0.5*clip.z/clip.w+0.5,0.0,1.0);
    FragColor=vec4(shown*coverage,coverage);
    vec3 glowing=(polish*0.55+glow*0.35*facing)*vState.x*coverage*mistTransmittance(hit);
    Emission=vec4(glowing,dot(glowing,LUMA));
}
