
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









const int SMOKE_ROWS = 384, SMOKE_COLUMNS = 64, SMOKE_WICKS = 4, SMOKE_EVERY = 2, SMOKE_WHIRLS = 4;
const int SMOKE_ROUND = 1048576, SMOKE_MOST_DUE = 120;
const float SMOKE_STEP = 0.016666666666666666, SMOKE_WHIRL_LIFE = 7.5, SMOKE_WHIRL_RISE = 0.7;
const float SMOKE_EDDY_SHARE = 0.8, SMOKE_SETTLE = 0.4;
const float SMOKE_LIGHT_UP = 0.3, SMOKE_DIE_DOWN = 0.35;
// A point: its place and how much smoke; how it moves and the step it was born; its colour. It takes
// nothing of its wick's own speed: that jumps with the music, and lines let go at different speeds pile up in bars.
struct SmokePoint { vec4 place; vec4 drift; vec4 colour; };
struct SmokeWick { vec4 now; vec4 before; vec4 colour; vec4 ride; };   // ride: what the mode keeps of it, its serial
int smokeAt(int wick, int row, int column) { return (wick * SMOKE_ROWS + row) * SMOKE_COLUMNS + column; }
layout(std430, binding = 1) readonly buffer SmokePoints { SmokePoint points[]; } blk_SmokePoints;

vec4 smokeClip(vec3 world) {
    vec4 clip = axialClip(blk_RibbonSmokeDraw.uMvp, world);
    return clip.w <= 1e-6 ? vec4(2.0, 2.0, 2.0, 1.0) : srpssTargetClip(clip, blk_RibbonSmokeDraw.uViewport, blk_RibbonSmokeDraw.u_target_px);
}

layout(location = 0) out vec3 vWorld;
// Read inside its own triangle only: past a sliver's edge, at the pixel's middle, they would run on to anything.
layout(location = 1) centroid out vec4 vFace;      // dP/du x dP/dt: which way the sheet faces, as long as it is stretched; that length (it must not
                     // shrink between two that face apart)
layout(location = 2) out vec3 vColour;
layout(location = 3) centroid out vec4 vSheet;     // along the wick, age, smoke, when it was born (seconds)
layout(location = 4) out float vAlong;    // the first of these again, for its change from pixel to pixel
int smokeLine(int back) { return (int(blk_RibbonSmokeDraw.uSmokeFrame.z) / SMOKE_EVERY - back); }
SmokePoint smokePoint(int wick, int back, int column) {
    return blk_SmokePoints.points[smokeAt(wick, (smokeLine(back) % SMOKE_ROWS + SMOKE_ROWS) % SMOKE_ROWS, clamp(column, 0, SMOKE_COLUMNS - 1))];
}
bool smokeStands(SmokePoint point, int back) {
    return point.place.w > 0.0 && int(point.drift.w) == (smokeLine(back) * SMOKE_EVERY) % SMOKE_ROUND;
}
vec3 smokePlace(SmokePoint point) {
    vec3 at = point.place.xyz + point.drift.xyz * blk_RibbonSmokeDraw.uSmokeFrame.y;
    return vec3(at.x * blk_RibbonSmokeDraw.uSmokeFrame.x, at.yz);
}
void main() {
    int quad = srpssVertexIndex / 6, corner = srpssVertexIndex % 6, wick = srpssInstanceIndex;
    ivec2 cell = ivec2(quad % (SMOKE_COLUMNS - 1), quad / (SMOKE_COLUMNS - 1));
    ivec2 step_ = corner == 0 ? ivec2(0) : corner == 1 || corner == 3 ? ivec2(1, 0) : corner == 2 || corner == 5 ? ivec2(0, 1) : ivec2(1);
    ivec2 at = cell + step_;
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vWorld = vColour = vec3(0.0); vFace = vSheet = vec4(0.0); vAlong = 0.0;
    // A piece of sheet stands on four points of two lines that are both there.
    if (!smokeStands(smokePoint(wick, cell.y, cell.x), cell.y) || !smokeStands(smokePoint(wick, cell.y + 1, cell.x), cell.y + 1)) return;
    SmokePoint here = smokePoint(wick, at.y, at.x);
    if (!smokeStands(here, at.y)) return;
    vec3 world = smokePlace(here);
    vec3 along = smokePlace(smokePoint(wick, at.y, at.x + 1)) - smokePlace(smokePoint(wick, at.y, at.x - 1));
    along *= float(SMOKE_COLUMNS) / (at.x == 0 || at.x == SMOKE_COLUMNS - 1 ? 1.0 : 2.0);
    SmokePoint newer = at.y > 0 ? smokePoint(wick, at.y - 1, at.x) : here, older = smokePoint(wick, at.y + 1, at.x);
    bool back = at.y < SMOKE_ROWS - 1 && smokeStands(older, at.y + 1);
    float lines = (at.y > 0 ? 1.0 : 0.0) + (back ? 1.0 : 0.0);
    vec3 run = (smokePlace(newer) - smokePlace(back ? older : here)) / (max(lines, 1.0) * float(SMOKE_EVERY) * SMOKE_STEP);
    vWorld = world;
    vFace.xyz = cross(along, run);
    vFace.w = length(vFace.xyz);
    vColour = here.colour.rgb;
    float age = float(at.y * SMOKE_EVERY + int(blk_RibbonSmokeDraw.uSmokeFrame.z) % SMOKE_EVERY) * SMOKE_STEP + blk_RibbonSmokeDraw.uSmokeFrame.y;
    vSheet = vec4((float(at.x) + 0.5) / float(SMOKE_COLUMNS), age, here.place.w, mod(here.drift.w * SMOKE_STEP, 1024.0) + 37.0 * float(wick));
    vAlong = vSheet.x;
    gl_Position = smokeClip(world);
}
