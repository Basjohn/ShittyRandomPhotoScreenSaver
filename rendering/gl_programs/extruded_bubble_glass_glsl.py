"""Extruded Bubble's traced-glass GLSL bodies: the shell and cluster vertex stages (after the version line) and the
shell and cluster fragment bodies (after the stage outputs, which ``extruded_bubble_program`` puts in front of the
ordinary and the near-layer variants).

Pure text.
"""
from __future__ import annotations

from rendering.gl_programs.extruded_bubble_shade_glsl import EB_LENS_GLSL, SHADE_GLSL
from rendering.gl_programs.extruded_bubble_water_glsl import COMMON
from rendering.gl_programs.framed_camera import FRAMED_CAMERA_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_probe import SCENE3D_PROBE_GLSL
from rendering.gl_programs.scene3d_spheres import SCENE3D_SPHERES_GLSL, SCENE3D_SPHERES_VERTEX_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL


#: A bubble that goes at the surface (``surface_opacity``): its row's opacity carries in whole pairs how much of it is gone; more
#: pairs than these say that it fades softly from its top down, and does not dissolve.
DISSOLVE_STEPS = 1023
_GONE_GLSL = f"""
const float DISSOLVE_STEPS = {float(DISSOLVE_STEPS)};
""" + """
flat out float vGone;      // how far it has gone at the surface: 0 not at all, above it dissolves, below it fades
float goneOf(float pairs) { return pairs > DISSOLVE_STEPS ? -(pairs - DISSOLVE_STEPS) / DISSOLVE_STEPS : pairs / DISSOLVE_STEPS; }
"""
#: Glass that meets the surface opens at its top and is gone last at its bottom; with frost on it, from its least frozen point to
#: its most frozen (``frosted_glass`` says that). The edge is a film's: uneven, each bubble's its own, and wet.
DISSOLVE_GLSL = """
flat in float vGone;
// The highest and the lowest place of a ball that are seen, of its radius, over its middle (``centre``: from the eye). From below
// its very top is hidden, and an edge that set out there was late to be seen (operator, 27 Dec): it runs over what is seen.
vec2 seenEnds(vec3 centre) {
    float under = dot(uViewToWorld * normalize(centre), vec3(0.0, 1.0, 0.0)), side = sqrt(max(1.0 - under * under, 0.0));
    return vec2(under > 0.0 ? side : 1.0, under < 0.0 ? -side : -1.0);
}
float seenDown(float height, vec2 ends) { return clamp((ends.x - height) / max(ends.x - ends.y, 1e-3), 0.0, 1.0); }
// 0 at the place that goes first, 1 at the last. ``world``: the way from its middle; ``down``: 0 at its top as it is seen, 1 at its bottom.
float dissolveLast(vec3 world, float down) { return down; }
// How much of the glass still stands at a place that goes ``last``, and the ``film`` that runs along the edge and thins on its way.
float dissolveKeeps(float last, vec3 world, float seed, float pixels, out float film) {
    vec3 q = 2.3 * world + 41.0 * fract(seed * vec3(7.31, 13.7, 29.9));
    float uneven = 0.30 * (skyNoise3(q, 881u) - 0.5) + 0.13 * (skyNoise3(3.1 * q, 883u) - 0.5) + 0.05 * (skyNoise3(9.0 * q, 887u) - 0.5) * smoothstep(20.0, 60.0, pixels);
    uneven *= mix(0.3, 1.0, smoothstep(0.0, 0.4, last));                       // it opens at its top at once, wherever its waves lie
    float soft = clamp(1.1 / max(pixels, 1.0), 0.004, 0.30), past = last + uneven - mix(-0.02 - soft, 1.10 + soft, vGone);
    film = exp(-pow((past - soft) / (1.2 * soft + 0.012), 2.0)) * smoothstep(3.0, 10.0, pixels) * (1.0 - 0.75 * vGone) * smoothstep(0.0, 0.12, vGone);
    return smoothstep(-soft, soft, past) * smoothstep(1.0, 0.88, vGone);        // the last of it never goes at once
}
// The same as a soft fade: no edge to be seen, its upper part only paler than its lower. By its square, for the picture's own
// curve keeps bright ice at three quarters of its light where half of it is left: the fade was late to be seen.
float fadeKeeps(float down) {
    float t = smoothstep(-0.36, 0.36, down - mix(-0.36, 1.36, 1.0 - pow(1.0 + vGone, 1.25)));
    return t * t * smoothstep(1.0, 0.80, -vGone);
}
// The light in that film: what stands behind it, gathered, and a little of the light above.
vec3 dissolveFilm() { return 1.8 * textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb + 0.34 * uShaftColour GLASS_LIT; }
"""

BUBBLE_VERTEX_BODY = FRAMED_CAMERA_GLSL + _GONE_GLSL + """
layout(location=0) in vec4 aSphere;   // world centre, radius
layout(location=1) in vec2 aExtra;    // seed, kind (0 bubble, 1 snow)
layout(location=2) in float aOpacity; // logical lifetime, independent of physical radius
layout(location=3) in float aLensRadius; // steady (nominal) radius for the lens: breathing never refocuses
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform mat4 uProjection;
uniform float uFocus;
uniform float uAperture;
uniform float uPixel;
uniform float uCrisp;
uniform float uNearLayer;      // 1: drawing front-of-focus ordinary shells through shared defocus
uniform float uNearCoc;        // near lens circle scale, shared by both passes
uniform float uNearMax;        // existing defocus compositor budget in framebuffer pixels
uniform vec2 uFrameSize;
out vec2 vCorner;
flat out vec4 vSphere;
flat out float vBlur;
flat out vec3 vExtra;    // seed, kind, true radius / drawn radius
flat out float vOpacity;   // procedural chain lifetime and population fades; 1 for all other shells
flat out float vLensCircle;
""" + SCENE3D_SPHERES_VERTEX_GLSL + EB_LENS_GLSL + """
void main() {
    vOpacity = aOpacity;
    vGone = floor(0.5 * vOpacity);
    vOpacity -= 2.0 * vGone;
    vGone = goneOf(vGone);
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    vec3 centre = uWorldToView * (aSphere.xyz - uEye);
    float depth = -centre.z;
    // Nothing to draw (a generated instance left out, or faded to nothing; one behind the eye): no quad at all. Never
    // the half-pixel floor below, which shaded every such instance as a dot.
    if (aSphere.w <= 0.0 || vOpacity <= 0.0 || depth + aSphere.w <= 0.05) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    // Blur in proportion to the bubble: a tiny near bubble softens without swelling into a grey disc.
    float blur = min(sceneDefocusRadius(depth, uFocus, uAperture, 0.12, 0.0), aSphere.w * 0.1);
    blur = max(blur, uPixel * framedPixelDepth(depth) * mix(0.7, 0.2, uCrisp));
    // Ordinary large bubbles are routed exclusively through ONE layer. Their actual front surface, not
    // their identity or a camera-attached fake, decides whether near-focus bokeh is warranted.
    vec2 lens = ebLens(vec4(centre, aLensRadius), uProjection, uFrameSize,
                      uFocus, uAperture, uNearCoc, uNearMax);
    float coc = lens.x;
    vLensCircle = coc;
    if (aExtra.y < 0.5) vOpacity *= lens.y;
    if (vOpacity <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    bool near_ = aExtra.y < 0.5 && coc > 1.5;
#ifdef EB_CLEAR_GLASS
    near_ = false;                                             // a clear bubble softens by itself, with no second layer
    if (aExtra.y < 0.5) blur = max(blur, min(0.5 * coc * uPixel * framedPixelDepth(depth), aSphere.w * 0.3));
#endif
    if (near_) blur = uPixel * framedPixelDepth(depth) * 0.5;  // sharp in its layer; the lens blurs it
    if (near_ != (uNearLayer > 0.5)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    // At least half a pixel across so specks resolve; their light is scaled back to their true size.
    float radius = max(aSphere.w, uPixel * framedPixelDepth(depth) * 0.5);
    vSphere = vec4(centre, radius);
    vBlur = blur;
    vExtra = vec3(aExtra, (aSphere.w * aSphere.w) / (radius * radius));
    // One pinhole convention for ordinary and fused geometry, including near crossings.
    vCorner = corner;
    gl_Position = sceneSphereClipCorner(centre, radius + blur, corner, uProjection);
}
"""
BUBBLE_FRAGMENT_BODY = (""
                   + SCENE3D_SPHERES_GLSL + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SCENE3D_PROBE_GLSL + COMMON
                   + SHADE_GLSL + DISSOLVE_GLSL + """
#ifndef NEAR_LAYER
// No fragment lies nearer than its quad (``sceneSphereClipCorner``): what stands behind rock or kelp is never shaded.
layout(depth_greater) out float gl_FragDepth;
#endif
in vec2 vCorner;
flat in vec4 vSphere;
flat in float vBlur;
flat in vec3 vExtra;
flat in float vOpacity;
#ifdef NEAR_LAYER
flat in float vLensCircle;
#endif
void main() {
    vec2 ndc = uvToNdc(fragUv(uFrameSize)) - uLensShift;
    vec3 ray = framedRayDirection(ndc, uTan);
    vec3 rayOrigin = framedRayOrigin(ndc, uTan);
#ifdef EB_LEDGE
    if (uOpenSun > 0.0) ray = glassRoundRay(ray, vSphere.xyz);
#endif
    vec3 relative = vSphere.xyz;
    float coverage = sceneSphereCoverage(ray, relative, vSphere.w, vBlur, uPixelSize);
    if (coverage <= 0.0) discard;
    float tNear, tFar;
    bool hit = sceneSphereRay(ray, relative, vSphere.w, tNear, tFar);
    float minT = 0.05 / max(-ray.z, 1e-4);
    if ((hit && tFar < minT) || (!hit && dot(relative, ray) < minT)) discard;
    vec3 front = hit ? ray * (tNear >= minT ? tNear : tFar) : ray * dot(relative, ray);
    vec3 rayW = uViewToWorld * ray;
    float soft = clamp(vBlur / max(vSphere.w, 1e-3), 0.0, 1.0);
    float pixels = vSphere.w / (uPixelSize * framedPixelDepth(max(-front.z, 0.1)));
#ifdef EB_CLEAR_GLASS
    glassStandsAt(vSphere.xyz, vExtra.x);
    glassSoft = vBlur / (uPixelSize * framedPixelDepth(max(-vSphere.z, 0.1)));
#endif
    float film = 0.0;
    if (vGone != 0.0) {
        vec3 world_ = uViewToWorld * normalize(front - vSphere.xyz);
        float down_ = seenDown(world_.y, seenEnds(vSphere.xyz));
        coverage *= vGone < 0.0 ? fadeKeeps(down_) : dissolveKeeps(dissolveLast(world_, down_), world_, vExtra.x, pixels, film);
        if (coverage <= 0.0) discard;
    }
    if (vExtra.y > 0.5 && vExtra.y < 1.5) {
        float a = coverage * 0.45 * vExtra.z * (1.0 - soft * 0.7) * vOpacity;
        float glitter = 1.0 + uSparkle * 7.0 * step(0.86, fract(vExtra.x * 31.7)) * uLightStrength;
#ifndef NEAR_LAYER
        // Every path writes its depth: this shader writes gl_FragDepth, so a path that leaves it unwritten tests an
        // undefined depth (GLSL), and the snow it drew differed from run to run (N5.6, 28 Nov).
        gl_FragDepth = sceneSphereDepth(front, uProjection);
#ifdef EB_CLEAR_GLASS
        sceneTransparent(glassHaze(mix(uShaftColour, vec3(0.9, 0.95, 1.0), 0.4) * 1.2 * glitter * glassLight, front) * a, a, -front.z);
#else
        sceneTransparent(mix(uShaftColour, vec3(0.9, 0.95, 1.0), 0.4) * 1.2 * glitter * a, a, -front.z);
#endif
        Emission = vec4(0.0);
#endif
        return;
    }
    if (vExtra.y > 2.5 && vExtra.y < 3.5) {
        // Beads below a few pixels should not flip between a refractive highlight and stochastic speck when
        // crossing the 1..2.5 px threshold. A stable, environment-lit glass speck retains water/probe colours,
        // background transmission, mild Fresnel and scene depth, without high-frequency multi-tap refraction.
        vec3 normalV = hit ? normalize(front - vSphere.xyz) : -ray;
        float fresnel = pow(1.0 - clamp(dot(normalV, -ray), 0.0, 1.0), 3.0);
        vec3 probe = textureLod(uProbe, uViewToWorld * reflect(ray, normalV), min(uProbeLevels - 1.0, 3.0)).rgb;
        vec3 waterBehind = textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb;
        float glint = 0.65 + 0.35 * fract(vExtra.x * 17.31); // seeded identity, never the changing radius
        vec3 light = mix(waterBehind, probe, 0.22 + 0.45 * fresnel);
        light += uShaftColour * uSpeckGlow * (0.12 + 0.30 * fresnel) * glint GLASS_LIT;
        float alpha = coverage * (0.22 + 0.38 * fresnel) * vExtra.z * vOpacity;
        // A bead large enough to resolve reads as micro-glass: a bright Fresnel rim and the light's own glint,
        // filtered by the bead's footprint. The speck alone kept every bead of a microbubble column a dim grey ring
        // however large it was drawn; the full shell trace doubled the frame for thousands of beads. Blended in by
        // size only (beads never breathe), so nothing flips; beads of a pixel or two are unchanged.
        float shell = smoothstep(kBeadShellFrom, kBeadShellFull, pixels);
        if (shell > 0.0) {
            // The glint is a pixel or two on the side facing the light, whatever the bead's size (the shell's own
            // lobe, filtered over so small a footprint, all but vanishes).
            vec3 toLight = normalize(uLightDir * uViewToWorld);   // world -> view (the transpose of a rotation)
            float spot = pow(max(dot(normalV, normalize(toLight - ray)), 0.0), 2.0 + 0.6 * pixels * pixels);
            // Lit Glass draws its own crisp glint and rim: the broad glint here would fill a bead into a disc.
            float spotGain = 1.0 - 0.7 * uLitGlass;
            vec3 glint = uSpecColour * 0.05 * uSparkle * spot * spotGain GLASS_LIT;
            vec3 glass = mix(waterBehind, probe, 0.25 + 0.65 * fresnel) + uShaftColour * uSpeckGlow * 0.4 * fresnel
                       + glint;
            light = mix(light, glass, shell);
            alpha = mix(alpha, coverage * min(1.0, 0.28 + 0.62 * fresnel + 0.5 * spot * uSparkle * spotGain) * vExtra.z
                               * vOpacity, shell);
        }
#ifdef EB_CLEAR_GLASS
        {
            // In lit water a microbubble is a tiny ring: an arc on the light's side, a fainter one across from it, a
            // point of light inside; a bead too small for that is one soft dot of the same light.
            vec3 toLight = uLightDir;
            if (uPositionalLight > 0.5) toLight = normalize(uLightSource - (uEye + uViewToWorld * vSphere.xyz));
            vec2 side = normalize((toLight * uViewToWorld).xy + vec2(1e-4));
            // Where the ray passes the bead, in radii: past its edge too, where a pixel still holds some of it.
            vec2 at = (ray * dot(relative, ray) - relative).xy / vSphere.w;
            // Each its own size and light, most of them faint: a loose cloud, not a string of equal beads.
            float own_ = glint * 2.857 - 1.857, size = mix(0.42, 1.0, own_);
            at /= size;
            // Rising, the small ones flatten and roll: no two lie alike.
            float roll = 6.2831853 * fract(vExtra.x * 53.7);
            float flat_ = mix(1.0, mix(1.9, 1.18, smoothstep(1.9, 4.5, pixels * size)), fract(vExtra.x * 97.3));
            if (uOpenSun > 0.0) {                          // in calm clear water they are round, to the picture's very edge
                at = (ray.xy / ray.z - vSphere.xy / vSphere.z) * vSphere.z / (vSphere.w * size);
                flat_ = 1.0 + 0.22 * (flat_ - 1.0);
            }
            vec2 over = vec2(cos(roll), sin(roll));
            at += over * dot(at, over) * (flat_ - 1.0);
            float round_ = max(pixels * size, 0.8), r = length(at), lean = glassLean(at, r, side), wide = smoothstep(1.9, 3.4, round_);
            // Its outline and its ring are never sharper than a pixel: a dot stays round and a ring unbroken.
            float seen_ = 1.0 - smoothstep(1.0 - 0.9 / round_, 1.0 + 0.3 / round_, r), ring = exp(-pow((r - 1.0 + 0.8 / round_) * round_ / 0.75, 2.0));
            float arc = ring * (0.10 + 1.6 * pow(0.5 + 0.5 * lean, 6.0) + 0.40 * pow(0.5 - 0.5 * lean, 9.0));
            float spark = 0.9 * exp(-dot(at - side * 0.50, at - side * 0.50) * 26.0);
            if (uOpenSun > 0.0) {
                // Near and in open sun no two are lit alike: the light's place turned on each, its ring closed or broken,
                // one point of light, two across from one another, or none.
                float turn = 2.4 * (fract(vExtra.x * 211.7) - 0.5), kind = fract(vExtra.x * 331.3), more = fract(vExtra.x * 173.9);
                side = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * side;
                lean = glassLean(at, r, side);
                arc = ring * (mix(0.34, 0.95, more * more) + 2.2 * pow(0.5 + 0.5 * lean, mix(3.0, 12.0, kind)) + mix(0.1, 1.1, kind) * pow(0.5 - 0.5 * lean, 7.0));
                vec2 first = at - side * mix(0.28, 0.66, more), second = at + side * mix(0.40, 0.70, kind);
                spark = (kind < 0.25 ? 0.0 : 1.5) * exp(-dot(first, first) * mix(16.0, 60.0, kind)) + (more > 0.45 ? 0.8 : 0.0) * exp(-dot(second, second) * 40.0);
            }
            float few = uOpenSun > 0.0 ? mix(0.70, 2.4, smoothstep(0.86, 0.92, fract(vExtra.x * 419.3))) : 1.0;     // a few catch it
            float shone = mix((0.24 + 2.6 * own_ * own_) * exp(-2.6 * r * r), seen_ * (arc + spark) * (0.35 + 0.9 * own_), wide);
            if (uOpenSun > 0.0) shone *= few;
            vec3 tiny = mix(uShaftColour, vec3(1.0), 0.78 * glassPale(uShaftColour)) * shone * (0.35 + 1.0 * glassLight);
            float clear_ = smoothstep(0.0, kClearWhole, uAtmosphere), own = clamp(0.02 * seen_ + shone * 0.85, 0.0, 1.0);
            light = mix(light, tiny / max(own, 1e-3) * (0.45 + 0.55 * own), clear_);
            alpha = mix(alpha, coverage * own * vExtra.z * vOpacity, clear_);
        }
        light = glassHaze(light, front);
#endif
#ifndef NEAR_LAYER
        gl_FragDepth = sceneSphereDepth(front, uProjection);
        if (uLitGlass > 0.0) {
            // Lit Glass on micro-glass: each resolvable bead a lit ring with its glint, so a dense stream reads
            // as chains of glass beads catching the light rather than as glitter.
            vec3 lit = litGlassLight(normalV, ray, front, pixels + 1.0, vExtra.x, 0.0) * coverage * vExtra.z * vOpacity * shell
                     * 0.6;
            sceneTransparent(light * alpha + lit, alpha, -front.z);
            Emission = vec4(lit * 0.15, dot(lit * 0.15, vec3(0.2126, 0.7152, 0.0722)));
            return;
        }
        sceneTransparent(light * alpha, alpha, -front.z);
        Emission = vec4(0.0);
#endif
        return;
    }
    vec4 clipC = uProjection * vec4(vSphere.xyz, 1.0);
    vec2 centrePx = ndcToUv(clipC.xy / clipC.w) * uFrameSize;
#ifndef NEAR_LAYER
    gl_FragDepth = sceneSphereDepth(front, uProjection);
#endif
    float speck = 1.0 - smoothstep(1.0, 2.5, pixels);
    // A bead of a pixel or less is all speck light below: its trace would be thrown away.
    glassWhole = vSphere.w / (uPixelSize * framedPixelDepth(max(-vSphere.z, 0.1)));
    vec4 shaded = speck < 1.0 ? shadeBubble(rayOrigin, ray, vSphere, pixels, soft, front) : vec4(0.0);
    if (uDiag == 5) shaded = vec4(vec3(coverage), 1.0);
    float centreness = clamp(dot(-ray, normalize(front - vSphere.xyz)), 0.0, 1.0);
    vec3 behind = textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb;
    // A bead under a few pixels: a slightly dark core (it bends the darker water below into view) and, on some, a
    // sparkle. Every one adding the same glow turned dense streams into a uniform haze (mocks: glitter, not fog).
    // Material membership follows stable identity, never the breathing radius.
    float sparkle = fract(vExtra.x * 17.31) > 0.8 ? 2.5 : 0.2;
    vec3 speckLight = behind * (0.55 + 0.45 * centreness)
                    + mix(uSkyTint, uShaftColour, 0.4) * uSpeckGlow * sparkle * (0.7 + 0.6 * centreness) GLASS_LIT;
    shaded = mix(shaded, vec4(speckLight, 0.3 + 0.5 * centreness), speck);
#ifdef EB_CLEAR_GLASS
    shaded.rgb = mix(glassHaze(shaded.rgb, front), shaded.rgb, glassVeiled * (1.0 - speck));
#endif
    if (film > 0.0) shaded = mix(shaded, vec4(dissolveFilm(), 1.0), 0.75 * film);
    float alpha = shaded.a * coverage * mix(mix(vExtra.z, 1.0, 0.3), max(vExtra.z, 0.55), speck) * vOpacity;
    if (uLitGlass > 0.0) {
        // Lit Glass rides on top as light (0 leaves every expression here untouched).
#ifdef NEAR_LAYER
        float litBlur = vLensCircle;
#else
        float litBlur = 0.0;
#endif
        vec3 lit = litGlassLight(normalize(front - vSphere.xyz), ray, front, pixels, vExtra.x, litBlur) * coverage * vOpacity
                 * (1.0 - speck);
#ifdef NEAR_LAYER
        sceneDefocusWrite((shaded.rgb * alpha + lit) * uNearGain, alpha * uNearGain, vLensCircle);
#else
        sceneTransparent(shaded.rgb * alpha + lit, alpha, -front.z);
        vec3 emitted = max(shaded.rgb - 1.2, 0.0) * alpha * 0.6 * smoothstep(3.0, 10.0, pixels) * (1.0 - soft * 0.8)
                     + lit * 0.5;
        Emission = vec4(emitted, dot(emitted, vec3(0.2126, 0.7152, 0.0722)));
#endif
        return;
    }
#ifdef NEAR_LAYER
    // The circle this bubble's light spreads over at the lens, in pixels: grows as it nears the camera.
    sceneDefocusWrite(shaded.rgb * alpha * uNearGain, alpha * uNearGain, vLensCircle);
#else
    sceneTransparent(shaded.rgb * alpha, alpha, -front.z);
    vec3 emitted = max(shaded.rgb - 1.2, 0.0) * alpha * 0.6 * smoothstep(3.0, 10.0, pixels) * (1.0 - soft * 0.8);
#ifdef EB_CLEAR_GLASS
    emitted *= 1.0 - 0.9 * glassVeiled * glassPale(uLightColour);      // a glint is light on the glass, not a lamp
#endif
    Emission = vec4(emitted, dot(emitted, vec3(0.2126, 0.7152, 0.0722)));
#endif
}
""")

CLUSTER_VERTEX_BODY = FRAMED_CAMERA_GLSL + _GONE_GLSL + """
layout(location=0) in vec4 aS0;
layout(location=1) in vec4 aS1;
layout(location=2) in vec4 aS2;
layout(location=3) in vec4 aInfo;     // count, blend, seed, unused
layout(location=4) in vec3 aAlphas;   // lifetime opacity for each union member
layout(location=5) in vec3 aLensRadii; // their steady radii for the lens: breathing never refocuses, nor fades one there
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform mat4 uProjection;
uniform float uFocus;
uniform float uAperture;
uniform float uNearLayer;
uniform float uNearCoc;
uniform float uNearMax;
uniform vec2 uFrameSize;
out vec3 vView;
flat out vec4 vSpheres[3];
flat out vec4 vBound;
flat out vec4 vInfo;
flat out vec3 vAlphas;
flat out float vLensCircle;       // the formation's one lens circle
""" + SCENE3D_SPHERES_VERTEX_GLSL + EB_LENS_GLSL + """
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    vec4 world[3] = vec4[3](aS0, aS1, aS2);
    int count = int(aInfo.x);
    vec3 centre = vec3(0.0);
    for (int i = 0; i < 3; ++i) if (i < count) centre += world[i].xyz;
    centre /= float(count);
    float bound = 0.0;
    vec3 gone = floor(0.5 * aAlphas);
    vAlphas = aAlphas - 2.0 * gone;
    vGone = goneOf(gone.x);                    // a formation leaves as one body
    vec3 circles = vec3(0.0);
    float coc = 0.0;
    // A fused formation is one body at the lens (operator's defect, 30 Nov; 8 Dec): one near-lens factor, its members'
    // least, and one lens circle, its members' largest (the circle its near-layer routing reads). A member's own
    // factor or circle blended by the union's weights faded or blurred only its side of the shared surface: half a
    // formation cut off, or one member sharp beside a blurred partner. The members' logical alphas stay blended by the
    // weights in the fragment: the logic pops and retires a formation as one, so they differ only while fading in.
    float lensFade = 1.0;
    for (int i = 0; i < 3; ++i) {
        vSpheres[i] = vec4(uWorldToView * (world[i].xyz - uEye), world[i].w);
        if (i < count) {
            bound = max(bound, distance(centre, world[i].xyz) + world[i].w);
            vec2 lens = ebLens(vec4(vSpheres[i].xyz, aLensRadii[i]), uProjection, uFrameSize,
                              uFocus, uAperture, uNearCoc, uNearMax);
            lensFade = min(lensFade, lens.y);
            circles[i] = lens.x;
        }
    }
    for (int i = 0; i < 3; ++i) {
        if (i < count) {
            vAlphas[i] *= lensFade;
            if (vAlphas[i] > 0.0) coc = max(coc, circles[i]);
        }
    }
    vLensCircle = coc;
    vBound = vec4(uWorldToView * (centre - uEye), bound + aInfo.y);
    vInfo = aInfo;
    if (max(vAlphas.x, max(vAlphas.y, vAlphas.z)) <= 0.0) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return;
    }
#ifndef EB_CLEAR_GLASS
    if ((coc > 1.5) != (uNearLayer > 0.5)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
#endif
    vView = sceneSphereCorner(vBound.xyz, vBound.w, 0.0, corner);
    gl_Position = sceneSphereClipCorner(vBound.xyz, vBound.w, corner, uProjection);
}
"""
CLUSTER_FRAGMENT_BODY = (SCENE3D_SPHERES_GLSL + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SCENE3D_PROBE_GLSL + COMMON
                    + SHADE_GLSL + DISSOLVE_GLSL + """
#ifndef NEAR_LAYER
// No fragment lies nearer than its quad (``sceneSphereClipCorner``): what stands behind rock or kelp is never shaded.
layout(depth_greater) out float gl_FragDepth;
#endif
in vec3 vView;
flat in vec4 vSpheres[3];
flat in vec4 vBound;
flat in vec4 vInfo;
flat in vec3 vAlphas;
flat in float vLensCircle;
vec3 clusterNormal(vec3 p, vec4 s[4]) {
    vec2 e = vec2(1.0, -1.0) * 4e-3 * max(-p.z, 1.0);
    return normalize(e.xyy * sceneClusterDistance(p + e.xyy, s, int(vInfo.x), vInfo.y) + e.yyx * sceneClusterDistance(p + e.yyx, s, int(vInfo.x), vInfo.y)
                   + e.yxy * sceneClusterDistance(p + e.yxy, s, int(vInfo.x), vInfo.y) + e.xxx * sceneClusterDistance(p + e.xxx, s, int(vInfo.x), vInfo.y));
}
// Whether a small point drawn by the normal's place across the frame is still round here: 1 where the normal moves on by a
// pixel from one pixel to the next, 0 where it all but stands still one way. There a point was drawn out into a long spike:
// on a fused formation near the eye and far off its axis, and in the neck between two of its shells.
float glassRoundness(vec3 ray, vec3 point, vec3 normal, float pixels, vec4 s[4]) {
    float plane = min(dot(normal, point), -0.04 * length(point));
    vec3 rx = normalize(ray + vec3(uPixelSize, 0.0, 0.0) * -ray.z), ry = normalize(ray + vec3(0.0, uPixelSize, 0.0) * -ray.z);
    vec2 here = clusterNormal(point, s).xy;
    vec2 gx = (clusterNormal(rx * (plane / min(dot(normal, rx), -0.04)), s).xy - here) * pixels;
    vec2 gy = (clusterNormal(ry * (plane / min(dot(normal, ry), -0.04)), s).xy - here) * pixels;
    float all_ = dot(gx, gx) + dot(gy, gy), area = gx.x * gy.y - gx.y * gy.x;
    return smoothstep(0.25, 0.60, sqrt(max(0.5 * (all_ - sqrt(max(all_ * all_ - 4.0 * area * area, 0.0))), 0.0)));
}
void main() {
    vec2 ndc = uvToNdc(fragUv(uFrameSize)) - uLensShift;
    vec3 ray = framedRayDirection(ndc, uTan);
    vec3 rayOrigin = framedRayOrigin(ndc, uTan);
#ifdef EB_LEDGE
    if (uOpenSun > 0.0) ray = glassRoundRay(ray, vBound.xyz);
#endif
    vec4 bound = vec4(vBound.xyz - rayOrigin, vBound.w);
    float tNear, tFar, t, closest;
    vec3 normal;
    if (!sceneSphereRay(ray, bound.xyz, bound.w, tNear, tFar)) discard;
    vec4 s[4] = vec4[4](vec4(vSpheres[0].xyz - rayOrigin, vSpheres[0].w),
                       vec4(vSpheres[1].xyz - rayOrigin, vSpheres[1].w),
                       vec4(vSpheres[2].xyz - rayOrigin, vSpheres[2].w), vec4(0.0));
    float minT = 0.05 / max(-ray.z, 1e-4);
    if (tFar < minT) discard;
    bool hit = sceneClusterRay(ray, s, int(vInfo.x), vInfo.y, max(tNear, minT), tFar, t, normal, closest);
    // Antialias the joined silhouette from how closely the ray passed.
    float pixelAngle = uPixelSize;
    float coverage = hit ? 1.0 : clamp(0.5 - closest / pixelAngle, 0.0, 1.0);
    if (coverage <= 0.0) discard;
    if (!hit) {
        t = dot(bound.xyz, ray);
        float d = sceneClusterDistance(ray * t, s, int(vInfo.x), vInfo.y);
        normal = normalize(ray * t - bound.xyz);
    }
    vec3 point = ray * t;
    float pixels = vBound.w / (uPixelSize * framedPixelDepth(max(-point.z, 0.1)));
    vec4 clipC = uProjection * vec4(vBound.xyz, 1.0);
    vec2 centrePx = ndcToUv(clipC.xy / clipC.w) * uFrameSize;
    // The union surface carries the trace: a sphere tangent at this point along the union's own normal, its radius
    // that of the nearest member (curvature continues smoothly through the neck).
    float r = s[0].w;
    float nearest = 1e9;
    for (int i = 0; i < 3; ++i) {
        if (i >= int(vInfo.x)) break;
        float gap = abs(distance(point, s[i].xyz) - s[i].w);
        if (gap < nearest) { nearest = gap; r = s[i].w; }
    }
    vec4 tangent = vec4(rayOrigin + point - normal * r, r);
    float localPixels = r / (uPixelSize * framedPixelDepth(max(-point.z, 0.1)));
    // A small shell's points are no longer than its few pixels: only one near the eye is asked, and nothing else changes.
    if (uLitGlass > 0.0 && localPixels > 90.0) glassRound = mix(1.0, glassRoundness(ray, point, normal, localPixels, s), smoothstep(90.0, 130.0, localPixels));
#ifdef EB_CLEAR_GLASS
    glassStandsAt(vBound.xyz, vInfo.z);
    glassSoft = min(0.5 * vLensCircle, 0.3 * localPixels);
#endif
    float film = 0.0;
    if (vGone != 0.0) {
        // One edge runs over all its members, the highest first; each shell's own order only bends it.
        vec3 world_ = uViewToWorld * normal, body_ = uViewToWorld * (point - bound.xyz) / bound.w;
        vec2 ends_ = seenEnds(bound.xyz), whole_ = vec2(-1e9, 1e9);
        for (int i = 0; i < 3; ++i) {
            if (i >= int(vInfo.x)) break;
            float high_ = (uViewToWorld * (s[i].xyz - bound.xyz)).y;
            whole_ = vec2(max(whole_.x, high_ + s[i].w * ends_.x), min(whole_.y, high_ + s[i].w * ends_.y));
        }
        float down_ = seenDown(body_.y * bound.w, whole_);
        coverage *= vGone < 0.0 ? fadeKeeps(down_)
                                : dissolveKeeps(mix(down_, dissolveLast(world_, seenDown(world_.y, ends_)), 0.4), 1.4 * body_, vInfo.z, localPixels, film);
        if (coverage <= 0.0) discard;
    }
    glassWhole = vBound.w / (uPixelSize * framedPixelDepth(max(-vBound.z, 0.1)));
    vec4 shaded = shadeBubble(rayOrigin, ray, tangent, localPixels, 0.0, rayOrigin + point);
#ifdef EB_CLEAR_GLASS
    shaded.rgb = mix(glassHaze(shaded.rgb, point), shaded.rgb, glassVeiled);
#endif
    if (film > 0.0) shaded = mix(shaded, vec4(dissolveFilm(), 1.0), 0.75 * film);
    if (uDiag == 5) shaded = vec4(vec3(coverage), 1.0);
#ifndef NEAR_LAYER
    gl_FragDepth = sceneSphereDepth(point, uProjection);
#endif
    // The same smooth-min weights as the union surface, not the first member's alpha.
    float distance_ = length(point - s[0].xyz) - s[0].w;
    float opacity = vAlphas[0];
    float circle = vLensCircle;
    for (int i = 1; i < 3; ++i) {
        if (i >= int(vInfo.x)) break;
        float nextDistance = length(point - s[i].xyz) - s[i].w;
        float weight = vInfo.y > 0.0 ? clamp(0.5 + 0.5 * (nextDistance - distance_) / vInfo.y, 0.0, 1.0)
                                    : (distance_ < nextDistance ? 1.0 : 0.0);
        opacity = mix(vAlphas[i], opacity, weight);
        distance_ = sceneSmoothMin(distance_, nextDistance, vInfo.y);
    }
    float alpha = shaded.a * coverage * opacity;
    if (uLitGlass > 0.0) {
#ifdef NEAR_LAYER
        float litBlur = circle;
#else
        float litBlur = 0.0;
#endif
        vec3 lit = litGlassLight(normal, ray, point, localPixels, vInfo.z, litBlur) * coverage * opacity;
#ifdef NEAR_LAYER
        sceneDefocusWrite((shaded.rgb * alpha + lit) * uNearGain, alpha * uNearGain, circle);
#else
        sceneTransparent(shaded.rgb * alpha + lit, alpha, -point.z);
        vec3 emitted = max(shaded.rgb - 1.2, 0.0) * alpha * 0.6 + lit * 0.5;
        Emission = vec4(emitted, dot(emitted, vec3(0.2126, 0.7152, 0.0722)));
#endif
        return;
    }
#ifdef NEAR_LAYER
    sceneDefocusWrite(shaded.rgb * alpha * uNearGain, alpha * uNearGain, circle);
#else
    sceneTransparent(shaded.rgb * alpha, alpha, -point.z);
    vec3 emitted = max(shaded.rgb - 1.2, 0.0) * alpha * 0.6;
#ifdef EB_CLEAR_GLASS
    emitted *= 1.0 - 0.9 * glassVeiled;
#endif
    Emission = vec4(emitted, dot(emitted, vec3(0.2126, 0.7152, 0.0722)));
#endif
}
""")
