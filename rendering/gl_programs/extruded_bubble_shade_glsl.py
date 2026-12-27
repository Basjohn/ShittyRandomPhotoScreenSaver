"""Extruded Bubble's glass shading GLSL: the lens circle that protects a shell near the camera, and the shading every
traced shell and fused cluster shares (``SHADE_GLSL``).

Pure text, assembled by ``rendering.gl_programs.extruded_bubble_glass_glsl`` and ``extruded_bubble_program``.
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL


# A shell's lens circle, as a share of the near layer's budget, over which it eases out as it nears the camera (no
# near-lens blobs): fully drawn below the first, gone at the second.
EB_LENS_FADE = (0.15, 0.45)
EB_LENS_GLSL = f"""
const vec2 EB_LENS_FADE = vec2({EB_LENS_FADE[0]}, {EB_LENS_FADE[1]});
""" + """
// Render-only proximity protection. Physical radii, identities and motion stay logical-owned.
vec2 ebLensAxis(float coordinate, float depth, float radius, float tangent) {
    float distance_ = length(vec2(coordinate, depth));
    if (distance_ <= radius) return vec2(-1.0, 1.0);
    float middle = atan(coordinate, depth);
    float halfAngle = asin(clamp(radius / distance_, 0.0, 1.0));
    float sensor = atan(tangent);
    return tan(clamp(vec2(middle - halfAngle, middle + halfAngle), -sensor, sensor)) / tangent;
}
vec2 ebLens(vec4 sphere, mat4 projection, vec2 frameSize, float focus,
            float aperture, float circleScale, float maxCircle) {
    float depth = -sphere.z;
    if (sphere.w <= 0.0 || depth + sphere.w <= 0.05) return vec2(0.0);
    vec2 lower = vec2(-1.0), upper = vec2(1.0);
    if (projection[3][3] > 0.5) {
        vec2 lens = vec2(projection[0][0], projection[1][1]);
        lower = (sphere.xy - sphere.w) * lens;
        upper = (sphere.xy + sphere.w) * lens;
    } else if (depth > sphere.w * 1.00001) {
        float denominator = depth * depth - sphere.w * sphere.w;
        vec2 root = sqrt(sphere.xy * sphere.xy + denominator);
        vec2 lens = vec2(projection[0][0], projection[1][1]);
        lower = (sphere.xy * depth - sphere.w * root) / denominator * lens;
        upper = (sphere.xy * depth + sphere.w * root) / denominator * lens;
    } else {
        // A near-plane crossing need not fill the view: retain finite, continuous
        // sensor-clipped angular bounds for an eye-outside, off-axis shell.
        vec2 x = ebLensAxis(sphere.x, depth, sphere.w, 1.0 / projection[0][0]);
        vec2 y = ebLensAxis(sphere.y, depth, sphere.w, 1.0 / projection[1][1]);
        lower = vec2(x.x, y.x);
        upper = vec2(x.y, y.y);
    }
    // Sensor-clipped projected extent: an offscreen giant grazing one corner
    // must not be mistaken for a sphere filling the viewport.
    vec2 extent = max(vec2(0.0), clamp(upper, -1.0, 1.0) - clamp(lower, -1.0, 1.0))
                  * 0.5 * frameSize;
    float share = sqrt(extent.x * extent.y) / max(min(frameSize.x, frameSize.y), 1.0);
    float wide = smoothstep(0.30, 0.52, share);
    float circle = max(sceneNearCircle(depth - sphere.w, focus, aperture, circleScale),
                       maxCircle * wide);
    float opacity = 1.0 - smoothstep(0.78, 1.0, share);
    // Right at the lens a shell no longer reads as a bubble, even off axis where its clipped share stays small: it
    // eases out as its surface nears the eye (within a third of its radius), and back in as it leaves. Measured on the
    // steady lens radius, so breathing never toggles it; the near defocus above is unchanged.
    float surface = (projection[3][3] > 0.5 ? depth : length(sphere.xyz)) - sphere.w;
    opacity *= smoothstep(0.06, 0.33, surface / sphere.w);
    // No near-lens blobs (operator, 14 Nov 2026): a shell defocused into a wide lens circle reads as a smear on the
    // lens, not a bubble. As it nears the camera its circle grows and it eases out (from EB_LENS_FADE.x to .y of the
    // lens budget), and back in as it leaves: it fades, never vanishes. Mild near defocus is kept.
    opacity *= 1.0 - smoothstep(EB_LENS_FADE.x, EB_LENS_FADE.y, min(circle, maxCircle) / max(maxCircle, 1e-4));
    return vec2(min(circle, maxCircle), opacity);
}
"""

# Atmosphere from which a bubble is clear glass alone. Below it both looks are traced and mixed, at the cost of both.
EB_CLEAR_WHOLE = 0.4
# The frame's own broad light, for a view that leaves it: averaged about the points of a lattice, 20 steps to the frame's
# height (70 to its width where that is wider: a very wide card), into a small image once a frame (``eb_frame_edge``).
# Read by the core's glass (``EB_FRAME_EDGE``); the lab's falls back to the water behind the pixel.
EB_FRAME_EDGE_SIZE = (72, 22)
EB_FRAME_EDGE_STEP_GLSL = """
float frameEdgeStep(vec2 size) { return max(size.y / 20.0, size.x / 70.0); }
"""
# How far a place on a bubble's face (``at``, ``r`` from its middle) lies toward ``side``, -1 to 1. Two unit vectors' dot
# product can round past 1, and the odd powers taken of ``1 - lean`` are then not a number: a black pixel on the rim.
EB_LEAN_GLSL = """
float glassLean(vec2 at, float r, vec2 side) { return clamp(dot(at / max(r, 1e-3), side), -1.0, 1.0); }
"""
SHADE_GLSL = SRPSS_CONVENTIONS_FRAGMENT_GLSL + EB_FRAME_EDGE_STEP_GLSL + EB_LEAN_GLSL + f"""
const float kClearWhole = {EB_CLEAR_WHOLE};""" + """
uniform sampler2D uBackground;   // what was drawn before the bubbles, covering the target allocation
uniform vec3 uSunScreen;
uniform vec2 uTargetSize;
uniform samplerCube uProbe;      // the scene all round the eye (water, light, beams, particulate)
uniform float uProbeLevels;
uniform float uEta;              // outside / inside index along the ray (an air bubble in water: 1.33)
uniform float uBehind;           // how far behind a bubble what it bends lies (view units)
uniform float uLens;             // share of the light through a bubble taken from its own bent view
uniform float uPixelSize;        // view units per pixel at unit distance
uniform mat4 uProjection;
uniform vec2 uFrameSize;
// Where a view-space point stands on the frame, in its pixels.
vec2 glassOnScreen(vec3 viewPoint) {
    vec4 clip = uProjection * vec4(viewPoint, 1.0);
    return ndcToUv(clip.xy / max(clip.w, 1e-4)) * uFrameSize;
}
// What the captured frame shows at a view-space point (negative where it is off screen).
vec4 behindAt(vec3 viewPoint, float blurPx) {
    vec4 clip = uProjection * vec4(viewPoint, 1.0);
    if (clip.w <= 0.0) return vec4(0.0);
    vec2 px = ndcToUv(clip.xy / clip.w) * uFrameSize;
    vec2 inside = min(px, uFrameSize - px);
    float trust = smoothstep(0.0, 60.0, min(inside.x, inside.y));
    if (trust <= 0.0) return vec4(0.0);
    px = clamp(px, vec2(0.5), uFrameSize - 0.5);
    if (blurPx < 0.75) return vec4(textureLod(uBackground, px / uTargetSize, 0.0).rgb, trust);
    // A filled disc (golden spiral), each tap itself a small box (2x2 bilinear quad offset), so sparse bright specks
    // spread to a smooth haze; the same pattern at every pixel (a per-pixel spin read as speckle).
    vec3 sum = vec3(0.0);
    float tap = max(blurPx / 4.0, 0.5);
    for (int i = 0; i < 16; ++i) {
        float r = sqrt((float(i) + 0.5) / 16.0) * blurPx;
        float a = float(i) * 2.39996323;
        vec2 at = clamp(px + vec2(cos(a), sin(a)) * r, vec2(0.5 + 0.5 * tap), uFrameSize - 0.5 - 0.5 * tap);
        sum += textureLod(uBackground, (at + vec2(-0.5, -0.5) * tap) / uTargetSize, 0.0).rgb
             + textureLod(uBackground, (at + vec2(0.5, 0.5) * tap) / uTargetSize, 0.0).rgb;
    }
    return vec4(sum / 32.0, trust);
}
// A big bubble's rays read the frame in turns: every ray's first point of the disc, then every ray's second. The points of
// a disc lie far apart and the rays' own close together, so each read finds the texels of the one before at hand (27 Dec:
// a quarter less for a big bubble's glass, a twentieth more for a small one's).
float glassWhole = 0.0;          // radius px of the whole bubble, one figure for all its pixels: no line inside it
const float kGlassTurnsFrom = 60.0;
struct GlassThrough {
    vec2 px;                     // where on the frame a ray looks
    float share;                 // what counts of that in the pixel
};
float glassFramed(vec3 viewPoint, out vec2 px) {
    px = vec2(0.0);
    vec4 clip = uProjection * vec4(viewPoint, 1.0);
    if (clip.w <= 0.0) return 0.0;
    px = ndcToUv(clip.xy / clip.w) * uFrameSize;
    vec2 inside = min(px, uFrameSize - px);
    px = clamp(px, vec2(0.5), uFrameSize - 0.5);
    return smoothstep(0.0, 60.0, min(inside.x, inside.y));
}
vec3 behindInTurns(GlassThrough through[8], float blurPx) {
    vec3 sum = vec3(0.0);
    float tap = max(blurPx / 4.0, 0.5);
    for (int i = 0; i < 16; ++i) {
        float r = sqrt((float(i) + 0.5) / 16.0) * blurPx;
        float a = float(i) * 2.39996323;
        vec2 way = vec2(cos(a), sin(a)) * r;
        for (int k = 0; k < 8; ++k) {
            vec2 at = clamp(through[k].px + way, vec2(0.5 + 0.5 * tap), uFrameSize - 0.5 - 0.5 * tap);
            sum += through[k].share * (textureLod(uBackground, (at + vec2(-0.5, -0.5) * tap) / uTargetSize, 0.0).rgb
                                     + textureLod(uBackground, (at + vec2(0.5, 0.5) * tap) / uTargetSize, 0.0).rgb);
        }
    }
    return sum / 32.0;
}
uniform float uShell;            // the glass wall's thickness, a share of the radius (0: a solid sphere)
uniform vec3 uIors;              // outside, wall, core
uniform float uRough;            // the surface's own blur (softly focused scenes)
uniform float uInnerBlur;
uniform float uShellMin;         // radius px below which a bubble is one interface
uniform int uDiag;               // 0 composed; diagnostic views otherwise
uniform vec3 uLightDir;          // world direction toward the scene's light (as seen under water)
uniform vec3 uSpecColour;        // the light's colour x strength
uniform vec3 uSpecShape;
uniform float uSpecThrough;      // share of the light seen through the lens         // core radius (rad), shoulder radius (rad), shoulder share
// A fixed light many radii off reaches all of a bubble from one way: found once, it spares each path its own exit point.
bool glassPoint;                 // whether each path is aimed at the light from where it leaves
vec3 glassWay;                   // else the one way to it
void glassAim(vec4 sphere) {
    vec3 way = uLightSource - (uEye + uViewToWorld * sphere.xyz);
    float far = length(way);
    bool one = uLightPlace.w > 0.0 && far > 8.0 * sphere.w;
    glassPoint = uPositionalLight > 0.5 && !one;
    glassWay = one ? way / far : uLightDir;
}
vec3 sceneLightLobe(vec3 dirWorld, vec3 pointView, float footprint) {
    vec3 lightDirection = glassWay;
    if (glassPoint) {
        vec3 delta = uLightSource - (uEye + uViewToWorld * pointView);
        lightDirection = delta / max(length(delta), 1e-6);
    }
    float angle = acos(clamp(dot(normalize(dirWorld), lightDirection), -1.0, 1.0));
    float f2 = footprint * footprint;
    float core2 = uSpecShape.x * uSpecShape.x, shoulder2 = uSpecShape.y * uSpecShape.y;
    float core = core2 / (core2 + f2) * exp(-angle * angle / (core2 + f2));
    float shoulder = shoulder2 / (shoulder2 + f2) * exp(-angle * angle / (shoulder2 + f2));
    return uSpecColour * (core + uSpecShape.z * shoulder);
}
// Lit Glass (deep red ocean goal): a shell caught by a strong coloured light in water full of burning embers. Its
// Fresnel rim is a crisp line, pale where it is lit and burning brightest on the side facing the light; the embers
// all round mirror in it as a string of small hot points along the inner rim (seeded per shell, fixed to the shell);
// the light's reflection is an inset hot spot; the light focused through the air core lands as a thin warm crescent
// inside the far wall. View space; premultiplied light added over the traced glass (no coverage). Fades in above
// ~2 px so specks never flare.
#ifdef EB_CLEAR_GLASS
// How near to white a light is: daylight's glints are white, fire's keep their fire.
float glassPale(vec3 c) { return smoothstep(0.15, 0.75, min(c.x, min(c.y, c.z)) / max(max(c.x, max(c.y, c.z)), 1e-3)); }
float glassHeat = 0.6;           // how near its light this bubble is: 0 far off, 1 beside it
// A coloured light's fire, from a deep glow to near white heat.
vec3 glassFire(float heat) { return mix(mix(uLightColour, vec3(1.0, 0.46, 0.11), 0.50), vec3(1.0, 0.78, 0.48), heat); }
#endif
// The share of its small points a place shows: 1, but on a fused formation where one would be a spike (``glassRoundness``).
float glassRound = 1.0;
vec3 litGlassLight(vec3 normalView, vec3 rayView, vec3 pointView, float pixels, float seed, float blurPx) {
    vec3 toLight = uLightDir;
    if (uPositionalLight > 0.5) {
        vec3 delta = uLightSource - (uEye + uViewToWorld * pointView);
        toLight = delta / max(length(delta), 1e-6);
    }
    toLight = normalize(toLight * uViewToWorld);                 // world -> view (the transpose of a rotation)
    float facing = clamp(dot(normalView, -rayView), 0.0, 1.0);
    float side = 0.5 + 0.5 * dot(normalView, toLight);
    // Measured in screen pixels in from the silhouette (a facing-angle band is sub-pixel on a large shell).
    float edge = (1.0 - sqrt(max(1.0 - facing * facing, 0.0))) * pixels;
    // The glass line: a crisp bright band two or three pixels wide, and the far wall's fainter inner line.
    // A defocused shell (the near layer, blurPx its lens circle) keeps a wider, fainter line; its rim's hot points
    // stay, and the lens spreads them into the bokeh discs of a defocused lit bubble.
    float line = 1.7 + 0.35 * blurPx, fine = 1.0 / (1.0 + 0.6 * blurPx);
    float rim = exp(-pow(edge / line, 2.0)) * (0.35 + 2.4 * side * side * side)
              + exp(-pow((edge - 0.09 * pixels - 1.5) / 1.3, 2.0)) * (0.1 + 0.6 * side * side) * smoothstep(12.0, 30.0, pixels);
    // Mirrored embers: hot points along the inner rim, about one per 9 px of circumference, more toward the light,
    // and sparse ones scattered over the face (the glass mirroring the burning water all round). On large shells both
    // grow more slowly than the shell: past 30 px of radius the rim's points thin out (and past ~47 px stay nearer the
    // rim), and past 28 px the face's grid is fixed on the sphere (4 cells a radius), so a large shell holds about ten
    // soft points that keep their places as it breathes, never hundreds of sharp ones (operator, 18 Dec: Deep Red's
    // shells read as covered in other bubbles' dots). Shells under 28 px and beads keep the 9 px / 7 px grids.
    // The rim's cells follow the shell's size by octaves, never by whole counts: each time a breathing shell's count
    // stepped, every point round its rim jumped (18 Dec audit). Two octaves share the rim (``cells`` and twice as many,
    // each keyed by its own octave, so a point keeps its place on the rim); as the shell grows through the octave each
    // finer point is born, and each coarser one lapses, at a size of its own: points come and go one at a time.
    float around = atan(normalView.y, normalView.x) * 0.159155 + 0.5;
    float count = max(min(pixels * 0.7, 12.0 + pixels * 0.3), 3.0);
    float octave = floor(log2(count / 3.0)), cells = 3.0 * exp2(octave), grown = count / cells - 1.0;
    float embers = 0.0;
    for (int o = 0; o < 2; ++o) {
        float n = cells * float(1 + o), cell = around * n;
        uint key = uint(int(floor(cell)) + 4096) ^ uint(seed * 16777215.0) * 0x9e3779b9u
                 ^ uint(octave + float(o)) * 0x632be5abu;                                   // integer hash (R-94)
        float pick = sceneRandom(key, 211u, 3u), place = sceneRandom(key, 223u, 5u);
        float born = 0.05 + 0.9 * sceneRandom(key, 239u, 5u), held = smoothstep(born - 0.05, born + 0.05, grown);
        float inset = 1.5 + place * min(0.22 * pixels, 6.6 + 0.08 * pixels);
        float along = (fract(cell) - 0.5) * 6.2832 * pixels / n;  // px along the rim from the point
        embers += exp(-(along * along + pow(edge - inset, 2.0)) / 1.4) * step(0.5 - 0.4 * side, pick)
                * (o == 0 ? 1.0 - held : held);
    }
    embers *= (0.4 + side) * glassRound;
    float facePx = max(7.0, 0.25 * pixels), faceSoft = min(facePx / 7.0, 3.0);
    vec2 face = normalView.xy * pixels / facePx;
    uint faceKey = uint(int(floor(face.x)) + 4096) * 0x8da6b343u ^ uint(int(floor(face.y)) + 4096) * 0xd8163841u
                 ^ uint(seed * 16777215.0);
    vec2 at = (floor(face) + 0.2 + 0.6 * vec2(sceneRandom(faceKey, 227u, 7u), sceneRandom(faceKey, 229u, 7u))) * facePx;
    float glimmer = exp(-dot(normalView.xy * pixels - at, normalView.xy * pixels - at) / (1.2 * faceSoft))
                  / sqrt(faceSoft) * step(0.86 - 0.1 * side, sceneRandom(faceKey, 233u, 7u)) * smoothstep(2.0, 5.0, edge) * glassRound;
    float mirrored = max(dot(normalView, normalize(toLight - rayView)), 0.0), spot = pow(mirrored, 40.0 + 0.6 * pixels);
    // The focused light inside the far wall: a thin crescent opposite the light, never a fill.
    float crescent = pow(max(dot(normalView, -toLight), 0.0), 3.0) * exp(-pow((facing - 0.45) / 0.18, 2.0));
    vec3 light = uLightColour * (0.6 + 0.4 * uLightStrength);
    vec3 hot = mix(light, vec3(1.0, 0.9, 0.78), 0.45);           // hot points pale toward white, as glints do
    vec3 pale = mix(light, vec3(1.0, 0.95, 0.9), 0.4);           // the glass line itself, lit
    vec3 glints = hot * (spot * 3.0 + embers * 2.2 + glimmer * 1.4 * fine);
#ifdef EB_CLEAR_GLASS
    // A coloured light's glint burns at its heart and runs out in its own colour, hotter the nearer the bubble is to the
    // light: it turns from ember toward white heat as the bubble moves (operator, 17 Dec).
    float heart = pow(mirrored, 170.0 + 2.6 * pixels);
    glints = mix(glints, hot * (embers * 2.2 + glimmer * 1.4 * fine) + light * spot * (1.2 + 1.0 * glassHeat) + glassFire(0.25 * glassHeat) * pow(mirrored, 80.0 + 1.2 * pixels) * (1.1 + 2.0 * glassHeat)
                       + glassFire(0.35 + 0.65 * glassHeat) * heart * (1.8 + 4.6 * glassHeat), 1.0 - glassPale(uLightColour));
#endif
    return (mix(light, pale, fine) * rim * (0.25 + 0.95 * fine) + light * crescent * 0.18 + glints)
           * uLitGlass * smoothstep(1.5, 4.0, pixels);
}
uniform float uSpeckGlow;        // light a pixel-sized bubble mirrors
// Atmosphere: how much a bubble belongs to the water where it is. Drawn from packs of its own (``EB_CLEAR_GLASS``), so a
// scene without it runs the text it always ran, to the last rounding; ``GLASS_LIT`` is nothing there.
#ifndef EB_CLEAR_GLASS
#define GLASS_LIT
#else
#define GLASS_LIT * glassLight
uniform float uAtmosphere;
uniform float uOpenSun;         // 1 over the sunlit shelf, whose bubbles stand near in the open sun
#ifdef EB_LEDGE
// A wide lens draws a ball at the picture's edge as an oval, true but wrong beside round ones: over the shelf each is seen as
// though the lens were turned to its middle. The place beside the middle, in the picture, taken as a place beside it at right
// angles to the way there: a circle as large as the oval is narrow, inside its quad.
vec3 glassRoundRay(vec3 rayView, vec3 centre) {
    vec2 off = rayView.xy * (centre.z / rayView.z) - centre.xy;
    vec3 way = normalize(centre), side = normalize(vec3(1.0, 0.0, 0.0) - way * way.x);
    return normalize(centre + side * off.x + cross(side, way) * off.y);
}
#endif
float glassLight = 1.0;          // the share of the scene's light that reaches this bubble
float glassSeed = 0.5;
float glassSoft = 0.0;           // how far the lens spreads its lines, in pixels
void glassStandsAt(vec3 centreView, float seed) {
    glassSeed = fract(seed * 17.31);
    vec3 p = uEye + uViewToWorld * centreView;
    float below = max(SURFACE_Y - p.y, 0.0), here = exp(-below * 0.05);
    if (uLightPlace.w > 0.0) {
        float rise = max(uLightPlace.y - SURFACE_Y, 0.5);
        vec2 q = (p.xz - uLightPlace.xz) * rise / ((rise + below) * uLightPlace.w);
        here *= 0.14 + 0.95 * exp(-dot(q, q));
    }
    glassLight = mix(1.0, here, uAtmosphere);
    if (uPositionalLight > 0.5) glassHeat = 1.0 - smoothstep(0.55, 1.45, distance(uLightSource, p) / max(length(uLightSource), 1.0));
}
// The water between the eye and the glass, as it veils everything else.
vec3 glassHaze(vec3 colour, vec3 pointView) {
    float far = length(pointView);
    vec3 absorb = mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65);       // toward grey, as the kelp is seen
    return waterMedium(colour, far * uAtmosphere, absorb, basinMedium(uViewToWorld * (pointView / max(far, 1e-4)), 0.0));
}
#endif
uniform float uReflect;          // reflections' share (near giants: their glass dims what they mirror)
uniform float uFrameShare;       // what is seen through: the frame (1) or the probe (0)        // blur of the scene seen through a bubble, a share of its radius in pixels
#ifdef EB_FRAME_EDGE
uniform sampler2D uFrameEdge;    // the frame's broad light at each point of the lattice
// What a view that leaves the frame at ``px`` sees, as far as the frame can tell: the light at its nearest edge, spread
// too wide to show an edge of its own, and the farther out the more of the medium it looks into.
vec3 pastFrame(vec3 toView, vec2 px) {
    vec2 at = clamp(px, vec2(0.0), uFrameSize);
    float past = length(px - at), stepPx = frameEdgeStep(uFrameSize);
    vec2 q = clamp(at / stepPx, vec2(0.55), uFrameSize / stepPx - 0.55), base = floor(q + 0.5);
    ivec2 last = textureSize(uFrameEdge, 0) - 1;
    vec3 edge = vec3(0.0);
    for (int j = -1; j <= 1; j++) for (int k = -1; k <= 1; k++) {
        vec2 cell = base + vec2(j, k), delta = abs(q - cell);
        vec2 share = mix(0.75 - delta * delta, 0.5 * (1.5 - delta) * (1.5 - delta), step(vec2(0.5), delta));
        edge += share.x * share.y * texelFetch(uFrameEdge, min(ivec2(cell), last), 0).rgb;
    }
    vec3 d = uViewToWorld * (toView / max(length(toView), 1e-5));
    vec3 ambient = mix(uDeep, uWater, smoothstep(-0.5, 0.9, d.y))
                 + uShaftColour * uLightStrength * (0.085 + 0.053 * max(d.y, 0.0));
    return mix(edge, ambient, 0.80 * smoothstep(0.0, 0.21 * uFrameSize.y, past));
}
// The traced look asks once a pixel, by its first ray that leaves the frame: too broad a light to differ between them.
bool pastKnown = false;
vec3 pastLight = vec3(0.0);
#endif
// A bubble seen along one view ray (view space: the ray, the sphere's centre and radius): the ray traced exactly
// through the hollow sphere (front reflection, the glass wall with its total internal reflections, the core, the
// back), every path looked up in the scene itself (the probe; what finally comes out behind, from the captured
// frame where it lands on screen). Highlights, rims, the guided light in the wall and colour all come from what the
// scene holds.
// One shading ray through the bubble (premultiplied light, owned alpha).
// ``inTurns``: what it sees of the frame behind is left out and handed on in ``through``.
vec4 shadeBubbleRay(vec3 rayOrigin, vec3 rayView, vec4 sphere, float pixels, float soft, float blur, bool inTurns,
                    out GlassThrough through) {
    through = GlassThrough(vec2(0.0), 0.0);
    vec3 relative = sphere.xyz;
    float eyeDistance = length(relative);
    bool inside = eyeDistance < sphere.w;
    vec3 axis = eyeDistance > 1e-6 ? relative / eyeDistance : rayView;
    float along = dot(rayView, axis);
    vec3 offAxis = rayView - axis * along;
    float maxSin = (sphere.w / max(eyeDistance,1e-6)) * (1.0 - 0.6 / max(pixels, 2.0));
    float sinNow = length(offAxis);
    if (!inside && sinNow > maxSin)
        rayView = normalize(axis * sqrt(max(1.0 - maxSin * maxSin, 0.0)) + offAxis / max(sinNow, 1e-6) * maxSin);
    float tN, tF;
    if (!sceneSphereRay(rayView, relative, sphere.w, tN, tF)) return vec4(0.0);
    float minT = 0.05 / max(-rayView.z,1e-4);
    vec3 frontView = rayView * (tN >= minT ? tN : tF);
    vec3 facingNormal = normalize(frontView - sphere.xyz) * (inside ? -1.0 : 1.0);
    // A mirror on a sphere turns the view by twice the normal's turn: one pixel spans ~2 / (radius px x facing) rad.
    float facingHere = max(dot(-rayView, facingNormal), 0.15);
    float lobeFootprint = 2.0 / (max(pixels, 1.0) * facingHere) + soft * 0.6;
    vec3 origin = inside ? -relative / sphere.w : (frontView - sphere.xyz) / sphere.w - rayView * 1e-3;
    // Filter small optical footprints with the probe/rim sampling, not a thicker
    // physical wall: a pixel-sized minimum changes the inner sphere with distance
    // and can erase the air core. The lab's explicit single-interface option stays
    // separate; production traces its authored thickness at every projected size.
    float shell = pixels < uShellMin ? 0.0 : uShell;
    SceneHollowRay trace = sceneHollowRay(origin, rayView, 1.0, max(1.0 - shell, 0.0));
    vec3 light = vec3(0.0);
    float own = 0.0;
    vec3 reflected = vec3(0.0), transmitted = vec3(0.0);
    // Soap-film interference on what the surface mirrors: thickness drifts over the bubble (gravity thins the top),
    // the hue is kept relative (it recolours reflected scene light, never adds light of its own). Per scene.
    vec3 filmHue = vec3(1.0);
    // Reflections' share: uReflect at the face, full toward the rim (a near giant's face mirrors little).
    float faceOn = clamp(dot(-rayView, facingNormal), 0.0, 1.0);
    float reflectShare = mix(1.0, uReflect, pow(faceOn, 0.6));
    if (uFilm > 0.0) {
        vec3 local = (frontView - sphere.xyz) / sphere.w;
        float c = clamp(dot(-rayView, facingNormal), 0.0, 1.0);
        float drift = skyNoise2(local.xy * 2.3 + vec2(sphere.w * 37.0, sphere.x * 11.0), 191u);
        float thickness = mix(uFilmRange.x, uFilmRange.y, clamp(0.5 - 0.4 * local.y + 0.6 * (drift - 0.5), 0.0, 1.0));
        // Hue at the true incidence; where the angle swings faster than the pixel can hold (the rim of small
        // bubbles: dc per pixel ~ 1 / (radius px * c)), toward the mean angle so the ring never speckles.
        float swing = clamp(1.5 / (max(pixels, 1.0) * max(c, 0.05)), 0.0, 1.0);
        vec3 film = sceneThinFilm(mix(c, 0.7, swing), thickness, 1.33, 1.0);
        vec3 hue = film / max(dot(film, vec3(0.3333)), 1e-3);
        hue.g = min(hue.g, 0.5 * (hue.r + hue.b) + 0.1);
        hue /= max(dot(hue, vec3(0.3333)), 1e-3);
        filmHue = mix(vec3(1.0), hue, uFilm * (1.0 - smoothstep(0.2, 0.85, c)));
    }
    // Each path is weighed as it is found: eight of them held in an array cost a sixth of the pixel (27 Dec).
    bool more = true;
    for (int i = 0; more; ++i) {
        vec4 path;
        vec3 pathPoint;
        more = sceneHollowSphereNext(trace, 1.0, max(1.0 - shell, 0.0), uIors, path, pathPoint);
        // Light bounced inside the wall leaves in directions that swing from pixel to pixel: read it wider.
        vec3 seen = sceneProbe(uProbe, uViewToWorld * path.xyz, min(blur + 0.06 * float(i), 1.0), uProbeLevels);
        // Mirrored paths also see the light itself (later bounces inside the wall spread wider).
        // Highlights stay inset from the silhouette (operator): the mirror lobe fades toward grazing, where the rim's
        // own Fresnel band already carries the light.
        // The light's own reflection is kept whole by the face's reflection share: a faint mirror of a very bright
        // source is still a bright highlight (only the mirrored water dims).
        vec3 lobe = vec3(0.0);
        if (more) {
            vec3 lobePoint = vec3(0.0);
            if (glassPoint) lobePoint = sphere.xyz + sphere.w * pathPoint;
            lobe = sceneLightLobe(uViewToWorld * path.xyz, lobePoint,
                                 lobeFootprint * (1.0 + float(i)))
                 * smoothstep(0.2, 0.5, facingHere) * smoothstep(2.5, 10.0, pixels) * filmHue;
            seen *= filmHue;
        }
        if (!more) {
            // What is seen through is out of focus inside the bubble (the lens's depth): softened with its size.
            // The frame is read along the smooth lens of the bubble as a whole (refraction through a plain sphere of the
            // outer index): the traced exit through the glass wall swings chaotically near the rim (speckle). The trace
            // still sets how much light comes through.
            vec3 lensExit;
            vec3 lensDir = inside ? path.xyz : sceneSphereRefraction(rayView, facingNormal, 1.0 / uIors.x, lensExit);
            vec3 toView = frontView + lensDir * uBehind;
            vec4 behind = vec4(0.0);
            if (inTurns) {
                behind.a = glassFramed(toView, through.px);
                through.share = path.w * uLens * behind.a * uFrameShare;
            } else {
                behind = behindAt(toView, max(soft * pixels * 0.35, pixels * uInnerBlur));
            }
            // Off the frame's edge the bent view falls back to the frame's own light there (``pastFrame``), never to the
            // probe (its scattered fill lit every bubble at the frame's edge) nor to the scene straight behind this pixel
            // (a straight cut through the bubble, sharp and unbent past it).
#ifdef EB_FRAME_EDGE
            if (behind.a < 1.0 && !pastKnown) {
                pastLight = pastFrame(toView, glassOnScreen(toView));
                pastKnown = true;
            }
            vec3 here = pastLight;
#else
            vec3 here = textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb;
#endif
            // Light that went through the glass wall leaves in directions that swing from pixel to pixel: its frame
            // lookups scatter over the screen (speckle). Only the core's gently bent view reads the frame; the rest
            // reads the scene's blurred light round this pixel.
            seen = mix(mix(here, seen, 1.0 - uFrameShare), behind.rgb, behind.a * uFrameShare);
            // The light itself seen through the bubble's lens: an inset glow where the bending carries the view to it.
            // Only bubbles big enough to show a lens: on a bead the lens view spans every direction (a uniform glow).
            // The light through an air bubble (a diverging lens, water to air): it shows inset on the light's own side.
            vec3 airExit = vec3(0.0);
            if (inside && glassPoint) airExit = pathPoint;
            vec3 airLens = inside ? path.xyz : sceneSphereRefraction(rayView, facingNormal, uIors.x / uIors.z, airExit);
            vec3 airPoint = vec3(0.0);
            if (glassPoint) airPoint = sphere.xyz + sphere.w * airExit;
            seen += sceneLightLobe(uViewToWorld * airLens, airPoint,
                                   lobeFootprint * 1.5) * uSpecThrough
                  * smoothstep(8.0, 24.0, pixels) GLASS_LIT;
            light += path.w * seen * uLens;
            own += path.w * uLens;
            transmitted += path.w * seen * uLens;
        } else {
#ifdef EB_CLEAR_GLASS
            vec3 mirrored = seen * reflectShare * sqrt(glassLight) + lobe * glassLight;
            light += path.w * mirrored;
#else
            light += path.w * (seen * reflectShare + lobe);
#endif
            own += path.w * reflectShare;
#ifdef EB_CLEAR_GLASS
            reflected += path.w * mirrored;
#else
            reflected += path.w * (seen * reflectShare + lobe);
#endif
        }
    }
    if (uDiag == 1) return vec4(reflected, 1.0);
    if (uDiag == 2) return vec4(transmitted, 1.0);
    if (uDiag == 3) return vec4(filmHue * 0.5, 1.0);
    if (uDiag == 4) return vec4(normalize(frontView - sphere.xyz) * 0.5 + 0.5, 1.0);
    return vec4(light, own);
}
#ifdef EB_CLEAR_GLASS
// Clear glass (Atmosphere): a bubble of air in lit water, as an eye sees it. It is all but the water round it: that shows
// through, a little brighter in the middle, spread wide toward the edge, where the kelp and the light beside it crowd in;
// past the angle that lets light through, its skin mirrors the same surroundings in two broken lines. The opening above
// mirrors as a ragged patch that runs into the edge, and again upside down on the far wall. What shows through has
// crossed the water already, so only the bubble's own light takes the veil in front of it.
// A noise read round the edge by angle (``at``: its coordinate, ``turn``: the noise units in one turn of ``angle``).
// atan's cut, straight out left of the middle, stepped it into a hard line across the rim (Kelp Cathedral, 18 Dec): near
// the cut it is read halfway from the same noise a turn on, so both sides of the cut meet; elsewhere it is unchanged.
float glassAround(vec2 at, float angle, float turn, uint salt) {
    float n = skyNoise2(at, salt), join = 0.5 * smoothstep(2.53, 3.1415927, abs(angle));
    return join > 0.0 ? mix(n, skyNoise2(at - vec2(sign(angle) * turn, 0.0), salt), join) : n;
}
// The way the lens bends the view through it (``r``: the sine of the ray's angle to the normal). Where it stops letting
// light through (r = 1 / 1.17) the bent view meets the mirrored one, but swings through a fifth of a turn in the last
// pixel before it, and stepped from pixel to pixel: a hard edge inside the rim (Kelp Cathedral, 18 Dec). Over the last
// few pixels it eases into the mirrored view it meets, so the turn is soft.
vec3 glassBent(vec3 rayView, vec3 normalView, float r, float pixels) {
    vec3 leaves;
    vec3 bent = sceneSphereRefraction(rayView, normalView, 1.17, leaves);
    float fold = smoothstep(0.8547 - clamp(10.0 / max(pixels, 1.0), 0.004, 0.05), 0.8547, r);
    return fold > 0.0 ? normalize(mix(bent, reflect(rayView, normalView), fold)) : bent;
}
vec4 clearGlass(vec3 rayView, vec3 normalView, vec3 pointView, float pixels, float seed) {
    float facing = clamp(dot(normalView, -rayView), 0.0, 1.0);
    float r = sqrt(max(1.0 - facing * facing, 0.0)), edge = (1.0 - r) * pixels;
    vec3 toLight = uLightDir;
    if (uPositionalLight > 0.5) toLight = normalize(uLightSource - (uEye + uViewToWorld * pointView));
    toLight = normalize(toLight * uViewToWorld);                        // world -> view
    // The face: axes across the view ray, so the glints keep their place on the glass wherever it is on screen.
    vec3 across = normalize(cross(vec3(0.0, 1.0, 0.0), -rayView)), upward = cross(-rayView, across);
    vec2 at = vec2(dot(normalView, across), dot(normalView, upward));
    vec2 light = vec2(dot(toLight, across), dot(toLight, upward));
    vec2 side = light / max(length(light), 1e-3);
    // Through it: the frame behind, bent outward more and more toward the edge.
    vec3 bent = glassBent(rayView, normalView, r, pixels);
    // Fade in the missing light over at least 60 frame pixels. Near the rim one pixel of glass sweeps
    // across many frame pixels, so widen the fade there to keep the transition gradual.
    vec3 outward = r > 1e-4 ? (normalView + rayView * facing) / r : across;
    float r1 = min(r + 1.0 / max(pixels, 1.0), 0.99995);
    vec3 next = -rayView * sqrt(1.0 - r1 * r1) + outward * r1;
    float sweep = length(glassOnScreen(pointView + glassBent(rayView, next, r1, pixels) * 5.0)
                         - glassOnScreen(pointView + bent * 5.0));
    // As soft as the bubble is wide, for the bend squeezes a wide view into it: light and colour come through, never a
    // drawn line (a ray behind it bent into a sharp meridian, and the bubble read as a glass marble): many points, the
    // bright ones held back, so thin weed never prints as dots.
    float blur = clamp(pixels * (1.1 + 0.9 * r * r), 2.0, 110.0), lens = smoothstep(3.0, 9.0, pixels);
    vec3 toView = pointView + bent * 5.0;
    vec2 px = glassOnScreen(toView), inside = min(px, uFrameSize - px);
    float ahead = (uProjection * vec4(toView, 1.0)).w, past = length(px - clamp(px, vec2(0.0), uFrameSize));
    float fade = max(min(sweep, 40.0) * clamp(0.06 * pixels, 4.0, 16.0), 60.0);
    float trust = ahead > 0.0 ? smoothstep(0.0, fade, min(inside.x, inside.y)) : 0.0;
    // Where it leaves the frame, the light the frame can tell of (``pastFrame``), dimmer where the lens turns; as long as
    // part of the disc still lies in the frame, that part is seen.
    float turn_ = 1.0 - dot(rayView, bent), missing = (1.0 - trust) * lens;
    bool shared_ = missing > 0.0 && past < blur && turn_ < 0.30;
    vec4 sum = vec4(0.0), kept = vec4(0.0);
    if (trust > 0.0 || shared_) for (int i = 0; i < 48; ++i) {
        float r_ = sqrt((float(i) + 0.5) / 48.0) * blur, a = float(i) * 2.39996323;
        vec2 look = px + vec2(cos(a), sin(a)) * r_;
        vec3 c = textureLod(uBackground, clamp(look, vec2(0.5), uFrameSize - 0.5) / uTargetSize, 0.0).rgb;
        vec4 one = vec4(c, 1.0) * (1.0 - 0.8 * r_ * r_ / (blur * blur)) / (1.0 + 2.0 * dot(c, vec3(0.3333)));
        sum += one;
        if (shared_) {
            vec2 within = min(look, uFrameSize - look);
            kept += one * smoothstep(0.0, 0.20 * blur, min(within.x, within.y));
        }
    }
    vec3 seen = trust > 0.0 ? sum.rgb / sum.w : vec3(0.0);
    if (missing > 0.0) {
        vec3 beyond = pastFrame(toView, px)
                    * (1.0 - 0.23 * smoothstep(0.16, 0.47, turn_) * (1.0 - smoothstep(0.855, 0.94, r)));
        beyond += (1.0 - smoothstep(0.15, 0.30, turn_)) * (kept.rgb - beyond * kept.w) / 32.0;
        seen = mix(beyond, seen, trust);
    }
    if (lens < 1.0) seen = mix(textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb, seen, lens);
    // Lit a little from within, darkest in the ring where the light turns away.
    float angle = atan(at.y, at.x);
    float band = exp(-pow((r - 0.885) / 0.060, 2.0)) * smoothstep(5.0, 12.0, pixels) * (0.45 + 0.75 * glassAround(vec2(angle * 2.5 + 9.0, seed * 53.0), angle, 15.707963, 137u));
    vec3 colour = seen * (1.02 + 0.16 * (1.0 - smoothstep(0.15, 0.80, r)) * glassLight - 0.32 * band);
    float alpha = mix(0.80, 0.98, smoothstep(0.30, 0.85, r));
    // Exclude the sharp straight-through share only in proportion to missing transmission.
    alpha = mix(alpha, 1.0, missing * 0.78);
    // Its skin, where it mirrors: what stands beside it in the frame, the water's own light where the frame ends.
    vec3 mirrored = reflect(rayView, normalView);
    vec3 round_ = textureLod(uProbe, uViewToWorld * mirrored, max(uProbeLevels - 5.0, 0.0)).rgb;
    vec4 beside = behindAt(pointView + mirrored * 4.0, clamp(pixels * 0.10, 1.0, 12.0));
    round_ = mix(round_, beside.rgb, beside.a * 0.85);
    float lit = 0.5 + 0.5 * glassLean(at, r, side), under = 1.0 - lit;
    vec3 water = mix(uSkyTint, uShaftColour, 0.75);
    // Never the same twice along it: heavy toward the light and opposite it, broken in between.
    float way = angle * 1.2732395, uneven = glassAround(vec2(way * 2.0 + 40.0, seed * 37.0), angle, 16.0, 113u);
    float broken = smoothstep(0.46, 0.72, glassAround(vec2(way * 3.6 + 60.0, seed * 91.0), angle, 28.8, 127u));
    float line = clamp(0.015 * pixels, 0.55, 1.3) * (0.60 + 0.9 * pow(lit, 4.0) + 0.5 * pow(under, 5.0)), wider = length(vec2(line, glassSoft));
    float rim = exp(-pow((edge - wider) / wider, 2.0)) * line / wider;          // spread by the lens, its light the same
    float arc = exp(-pow((edge - (0.050 + 0.085 * uneven) * pixels) / length(vec2(max(0.016 * pixels, 0.6), glassSoft)), 2.0)) * smoothstep(9.0, 18.0, pixels)
              / sqrt(1.0 + pow(glassSoft / max(0.016 * pixels, 0.6), 2.0));
    vec3 edgeLight = (round_ * 1.5 + water * 0.10 * (0.4 + 0.6 * glassLight)) * (0.30 + 1.9 * pow(lit, 4.0) + 1.1 * pow(under, 6.0)) * (0.15 + 1.5 * uneven * uneven);
    edgeLight = min(mix(edgeLight, vec3(dot(edgeLight, vec3(0.30, 0.45, 0.25))) * vec3(0.88, 1.0, 0.97), 0.35), vec3(1.1));
    vec3 glow = edgeLight * (rim * 1.5 + arc * (0.04 + 1.25 * broken * broken) * (0.35 + lit * lit + under * under));
    // The soap film's colours in the light its rim takes (Iridescence): a thin band that turns through them round the edge,
    // strongest toward the light and across from it.
    if (uFilm > 0.0) {
        float drift = skyNoise2(at * 1.6 + vec2(23.0 * seed, 0.0), vec2(0.0, 0.05), uTime, 149u);
        float thickness = mix(uFilmRange.x, uFilmRange.y, clamp(0.5 - 0.4 * at.y + 1.1 * (drift - 0.5), 0.0, 1.0));
        vec3 film = sceneThinFilm(mix(max(facing, 0.12), 0.7, smoothstep(40.0, 10.0, pixels)), thickness, 1.33, 1.0);
        vec3 hue = film / max(dot(film, vec3(0.3333)), 1e-3);
        float ring = exp(-pow((r - 0.945) / length(vec2(0.040, (0.8 + glassSoft) / max(pixels, 1.0))), 2.0)) * smoothstep(6.0, 20.0, pixels);
        glow += uFilm * ring * hue * mix(uLightColour, vec3(1.0), 0.45) * glassLight * uLightStrength * (0.12 + 0.48 * lit * lit + 0.26 * under * under);
    }
    // Small bits of what stands round it, caught just inside the edge: kelp keeps its green, open water its pale light.
    for (int i = 0; i < 5; ++i) {
        float n = float(i), where_ = 6.2831853 * fract(seed * 17.9 + n * 0.754877 + 0.31 * n * n), kind = fract(seed * 67.0 + n * 0.569840);
        vec3 caught = mix(beside.rgb, vec3(dot(beside.rgb, vec3(0.30, 0.45, 0.25))) * vec3(0.90, 1.0, 0.96), 0.45);
        vec2 d = (at - (0.845 + 0.045 * kind) * vec2(cos(where_), sin(where_))) / (mix(0.030, 0.062, kind) + 0.8 / max(pixels, 1.0));
        glow += exp(-dot(d, d)) * smoothstep(8.0, 16.0, pixels) * (caught * 1.9 + vec3(glassLight * (kind < 0.4 ? 0.22 : 0.02))) * (0.15 + 0.85 * kind * kind);
    }
    // Light gathered by the far wall: a soft crescent away from the opening, and the faint fall of it through the middle.
    glow += water * glassLight * (0.14 * pow(under, 3.0) * exp(-pow((r - 0.80) / 0.11, 2.0)));
    // The opening, mirrored: a patch inside, an arc on the edge and the neck between, torn as the surface is.
    float turn = (seed - 0.5) * 0.7, c = cos(turn), s = sin(turn), soft = (1.1 + glassSoft) / max(pixels, 1.0), glints = 0.0;
    vec2 lead = mat2(c, s, -s, c) * side;
    for (int i = 0; i < 2; ++i) {
        // The near wall's, toward the light; the far wall's, across from it, smaller and a little askew.
        float pick = fract(seed * 23.17 + 0.618034 * float(i)), scale = (i == 0 ? 1.0 : 0.80) * mix(0.55, 1.15, pick) * mix(0.62, 1.0, sqrt(glassLight));
        if (i == 1) lead = -(lead + 0.28 * (pick - 0.5) * vec2(-lead.y, lead.x));
        vec2 q = vec2(dot(at, lead), dot(at, vec2(-lead.y, lead.x)));            // toward it, and along the edge
        float along = atan(q.y, q.x);
        vec2 d = (q - vec2(0.765, 0.05 * (pick - 0.5))) / (vec2(0.036, 0.078) * scale + soft);
        float patch_ = exp(-dot(d, d));
        float arc_ = exp(-pow((r - 0.945) / (0.026 + soft), 2.0)) * exp(-pow((along - 0.25 * (pick - 0.5)) / (0.34 * scale), 2.0));
        float neck = exp(-pow((q.y - 0.02) / (0.030 * scale + soft), 2.0)) * smoothstep(0.70, 0.80, q.x) * smoothstep(0.99, 0.93, r);
        float torn = 0.45 + 1.1 * skyNoise2(at * mix(9.0, 6.0, smoothstep(30.0, 10.0, pixels)) + 70.0 * seed + 31.0 * float(i), 131u);
        // Blown out at its heart, running out soft and uneven.
        float shape = (patch_ + 0.75 * arc_ + 0.40 * neck * (patch_ + arc_)) * torn;
        glints += (shape * shape * shape * 2.6 * (i == 0 ? 1.0 : 0.72 * glassPale(uLightColour)) + 0.06 * shape) / (1.0 + 0.35 * glassSoft + 0.12 * glassSoft * glassSoft);
    }
    vec3 spark = mix(uLightColour, vec3(1.0), 0.72 * glassPale(uLightColour)) * glints * (0.35 + 0.65 * uLightStrength) * min(uSparkle, 1.5) * 2.4 * mix(0.40, 1.0, smoothstep(7.0, 24.0, pixels));
    // A coloured light stands in the glass a second time, across from where it enters: gathered by the far wall, deep inside
    // and wide, hot at its heart. It gives a dark bubble its depth (operator, 17 Dec); daylight's is the far glint above.
    float fire = 1.0 - glassPale(uLightColour);
    if (fire > 0.0) {
        vec2 q = vec2(dot(at, -side), dot(at, vec2(side.y, -side.x)));
        vec2 d = (q - vec2(0.60, 0.04 * (seed - 0.5))) / (vec2(0.105, 0.165) * mix(0.85, 1.15, fract(seed * 41.3)) + soft);
        float lies = dot(d, d), ripple = 0.72 + 0.56 * skyNoise2(vec2(q.y * 5.0 + 30.0 * seed, q.x * 11.0), 139u);
        vec3 heart = glassFire(0.0);
        spark += fire * min(uSparkle, 1.5) * (0.35 + 0.65 * uLightStrength) * ripple * smoothstep(5.0, 14.0, pixels) / (1.0 + 0.20 * glassSoft)
               * (0.65 + 0.70 * glassHeat) * (heart * 4.4 * exp(-2.2 * lies) + vec3(1.0, 0.82, 0.55) * 1.6 * exp(-5.0 * lies) + mix(uLightColour, heart, 0.30) * 1.7 * exp(-0.80 * lies));
    }
    if (uOpenSun > 0.0) {
        // Near and in the open sun its whole edge is a bright line, and the bright water and the ledge stand in its walls
        // as broken arcs: two more glints on the edge, off the light's own way, and a bloom round the two of the light.
        vec3 white = mix(uLightColour, vec3(1.0), 0.6) * uLightStrength;
        float fits = smoothstep(10.0, 30.0, pixels), thin = max(0.011 * pixels, 0.8);
        glow += white * fits * exp(-pow((edge - 1.4 * thin) / thin, 2.0)) * (0.34 + 0.75 * uneven * uneven + 0.85 * pow(lit, 5.0) + 0.60 * pow(under, 5.0));
        vec2 sunny = side, off = vec2(-side.y, side.x) * (seed < 0.5 ? 1.0 : -1.0);
        for (int i = 0; i < 4; ++i) {
            float pick = fract(seed * 61.3 + 0.618034 * float(i)), far_ = i < 2 ? 1.0 : 0.0;
            vec2 to = normalize(i == 0 ? sunny : i == 1 ? -sunny : i == 2 ? off + (pick - 0.2) * sunny : -off - (pick + 0.1) * sunny);
            vec2 q = vec2(dot(at, to), dot(at, vec2(-to.y, to.x)));
            float bend = atan(q.y, q.x), long_ = mix(0.10, 0.20, pick);
            // The arc along the wall, its hot middle, and the light it throws about it.
            float wall = exp(-pow((r - mix(0.885, 0.925, pick)) / (0.018 + soft), 2.0)) * exp(-pow(bend / long_, 2.0));
            vec2 away = (at - to * 0.93);
            float bloom = exp(-dot(away, away) * 60.0);
            spark += white * fits * (wall * mix(1.5, 2.8, far_) * (0.5 + uneven) + far_ * bloom * 0.45);
        }
    }
    glow = glow * mix(0.6, 1.0, sqrt(glassLight)) + spark * (0.30 + 0.70 * glassLight);
    float own = clamp(dot(glow, vec3(0.3333)) * 1.2, 0.0, 1.0);
    vec3 veil = glassHaze(vec3(0.0), pointView);
    glow = max(glassHaze(glow, pointView) - veil * (1.0 - own), vec3(0.0));
    return vec4((colour * alpha * (1.0 - own) + glow) / max(mix(alpha, 1.0, own), 1e-3), mix(alpha, 1.0, own));
}
float glassVeiled = 0.0;         // the share of a bubble's look that has the water in front of it already
#endif
const float kRimRaysFull = 10.0;  // radius px from which a rim pixel averages eight rays (four below)
const float kSmallShellRays = 6.0;  // radius px below which every pixel of a shell averages rays, its face too
const float kBeadShellFrom = 2.0;   // radius px from which a bead blends from glass speck to a shaded shell
const float kBeadShellFull = 3.5;   // ... and at which it is a shaded shell
// A bubble seen along one view ray (view space: the ray, the sphere's centre and radius): the ray traced exactly
// through the hollow sphere, every path looked up in the scene itself. Toward the rim, where the paths change from
// one pixel to the next (light guided round inside the wall), four rays spread over the pixel are averaged.
vec4 shadeBubble(vec3 rayOrigin, vec3 rayView, vec4 sphere, float pixels, float soft, vec3 frontView) {
#ifdef EB_CLEAR_GLASS
    float clear_ = smoothstep(0.0, kClearWhole, uAtmosphere);
    vec4 clearLook = vec4(0.0);
    if (clear_ > 0.0) {
        clearLook = clearGlass(rayView, normalize(frontView - sphere.xyz), frontView, pixels, glassSeed);
        glassVeiled = clear_;
        if (clear_ >= 1.0) return clearLook;
    }
#endif
    glassAim(sphere);
    // Each pixel sees a cone of directions as wide as the curvature it covers: read the probe at that level.
    float texelAngle = 1.5707963 / float(textureSize(uProbe, 0).x);
    float facing = max(dot(-rayView, normalize(frontView - sphere.xyz)), 0.2);
    // The footprint is anisotropic: radially it grows as 1 / facing (handled by the rim's sub-pixel rays),
    // tangentially it stays ~2 / radius px. Filtering by the radial width averaged the whole hemisphere into every
    // rim pixel (uniform hoops); the tangential width keeps the mirrored light and dark round the rim.
    float cone = 2.0 / max(pixels, 1.0) / mix(1.0, facing, 0.25);
    float footprint = log2(max(cone / texelAngle, 1.0)) / max(uProbeLevels - 1.0, 1.0);
    float blur = clamp(footprint + uRough + soft * 0.55, 0.0, 1.0);
    vec4 sum;
#ifdef EB_FRAME_EDGE
    pastKnown = false;                          // another bubble's, in a cluster
#endif
    // One pixel's step in view directions, analytic (derivatives after the caller's discard are undefined: they
    // came back zero and every sub-ray was the same ray).
    vec3 dx = vec3(uPixelSize, 0.0, 0.0) * -rayView.z, dy = vec3(0.0, uPixelSize, 0.0) * -rayView.z;
    // A shell under kSmallShellRays px is all rim: one ray per pixel made it shimmer as it drifted sub-pixel
    // (20% at 3 px), most of all the deepest-contracted bubbles at rest. Its few pixels take the four rays too.
    if (facing > 0.8 && pixels >= kSmallShellRays) {
        GlassThrough through;
        sum = shadeBubbleRay(rayOrigin, rayView, sphere, pixels, soft, blur, false, through);
    } else {
        sum = vec4(0.0);
        // Points spread over the pixel (a rotated-grid pattern), never beyond it: eight, or four on a bead, whose
        // rim is a pixel or two wide (the trace through every point was the beads' cost).
        int rays = pixels < kRimRaysFull ? 4 : 8;
        // Each order has the ray's text to itself: a choice inside it cost every bubble a fifteenth.
        if (rays == 8 && glassWhole > kGlassTurnsFrom) {
            GlassThrough through[8];
            for (int i = 0; i < 8; ++i) {
                vec2 o = vec2(fract(float(i) * 0.618034 + 0.5 / 8.0), (float(i) + 0.5) / 8.0) - 0.5;
                sum += shadeBubbleRay(rayOrigin, normalize(rayView + dx * o.x + dy * o.y), sphere, pixels, soft, blur,
                                      true, through[i]) / 8.0;
            }
            sum.rgb += behindInTurns(through, max(soft * pixels * 0.35, pixels * uInnerBlur)) / 8.0;
        } else {
            GlassThrough none;
            for (int i = 0; i < rays; ++i) {
                vec2 o = vec2(fract(float(i) * 0.618034 + 0.5 / float(rays)), (float(i) + 0.5) / float(rays)) - 0.5;
                sum += shadeBubbleRay(rayOrigin, normalize(rayView + dx * o.x + dy * o.y), sphere, pixels, soft, blur,
                                      false, none) / float(rays);
            }
        }
    }
    if (uDiag > 0) return vec4(sum.rgb / max(sum.a, 1e-4), 1.0);
    float alpha = clamp(sum.a, 0.0, 1.0);
#ifdef EB_CLEAR_GLASS
    return mix(vec4(sum.rgb / max(alpha, 1e-4), alpha), clearLook, clear_);
#else
    return vec4(sum.rgb / max(alpha, 1e-4), alpha);
#endif
}
"""
