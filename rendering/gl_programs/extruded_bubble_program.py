"""Extruded Bubble's GLSL programs: the underwater water and light, volumetric shafts, traced glass shells (and the
near-field defocus layer), fused clusters and particulate.

Proven in the composition lab (``tools/labs/extruded_bubble_lab.py``, against the operator's mocks) and drawn by the
mode's renderer (``rendering/quick/visualizer/implementations/extruded_bubble.py``): one source for both, so every
lab comparison is a comparison of the product's shaders. Uniforms are documented where they are declared.
"""
from __future__ import annotations

from core.constants.extruded_bubble_world import (WAKE_COUNT, WAKE_LEAD, WAKE_PATH, WAKE_POINTS, WAKE_RADIUS,
                                                  WAKE_SPACING, WAKE_STRIDE, WAKE_WATER)
from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_light_grid import SHADE_GRID_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_spheres import SCENE3D_SPHERES_GLSL, SCENE3D_SPHERES_VERTEX_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL
from rendering.gl_programs.framed_camera import FRAMED_CAMERA_GLSL
from rendering.gl_programs.scene3d import SCENE_OIT_GLSL
from rendering.gl_programs.scene3d_defocus import SCENE_DEFOCUS_GLSL
from rendering.gl_programs.scene3d_probe import SCENE3D_PROBE_GLSL
from widgets.spotify_visualizer.extruded_bubble_material_paths import SCENE_CYCLE_FLOOR

# The water's own colour along a ray and the shafts in it: the backdrop's, and what veils anything standing in the water
# (``extruded_bubble_habitat``). It reads the uniforms ``COMMON`` declares (a user of it alone declares them).
BASIN_MEDIUM_GLSL = """
vec3 basinMedium(vec3 ray, float shafts) {
    float glow = max(dot(ray, uSunBelow), 0.0);
    vec3 medium = mix(uDeep * smoothstep(-1.0, -0.2, ray.y) * 0.8 + uDeep * 0.2, uWater,
                      pow(smoothstep(-0.5, 0.9, ray.y), 1.5))
                + uShaftColour * (pow(glow, 4.0) * 0.08 * (uGlow - 1.0) + pow(glow, 10.0) * 0.22 * uGlow
                                  + pow(glow, 60.0) * 0.6) * uLightStrength;
    if (shafts > 0.0)
        medium += mix(uShaftColour, vec3(0.9), uShaftWhite) * shafts * (0.4 + 1.9 * pow(glow, 2.5));
    return medium;
}
"""

COMMON = FRAMED_CAMERA_GLSL + """
// The angle round the scene jumps from +pi to -pi directly behind the start view, so a pattern laid out by it breaks
// there on a straight line. Near that line a second reading counts on past pi and the two are blended over it
// (``aroundBehind``): the line is gone and every other direction keeps its pattern exactly.
float aroundBehind(vec3 ray) { return smoothstep(2.6, 3.1, abs(atan(ray.x, -ray.z))); }
float aroundOn(vec3 ray) { float a = atan(ray.x, -ray.z); return a < 0.0 ? a + 6.2831853 : a; }
uniform mat3 uViewToWorld;
uniform vec3 uEye;         // translated camera origin in the fixed world
uniform vec2 uTan;
uniform vec2 uLensShift;
uniform float uTime;
uniform float uSurfaceTravel;
uniform vec3 uSun;
uniform vec3 uSunBelow;
uniform vec3 uLightSource;  // real physical deep-light position
uniform float uLightStrength; // direct illumination; ambient water/particle floor remain
uniform float uPositionalLight; // Light Type only; never inferred from strength
uniform float uLightingScene;  // independent of physical stream emission geometry
uniform float uBeamWidth;      // 1 retains the authored BEAM width
uniform vec3 uWorldCenter;
uniform vec3 uWorldHalf;
uniform vec3 uLightEnd;     // authored far end; directional shape derived by the CPU
// Fixed Light Place: one opening in the surface instead of a sun that follows the eye. Where its rays meet above the
// water (xyz, world) and how wide a patch of the surface it lights (w; 0: the sun).
uniform vec4 uLightPlace;
uniform float uWavelets;        // Water Surface: the crisp wavelets (1) or the soft ripples (0), under either light
uniform float uMurk;            // Murk: how unevenly clear the water is where the light stands in it
uniform vec3 uDeep;
uniform vec3 uWater;
uniform vec3 uSkyTint;
uniform vec3 uShaftColour;
uniform float uShaftWhite;     // how far the shafts pale toward white (sunlight); less as Light Tint colours them
uniform float uWisps;
uniform float uVeils;           // luminous caustic web through the water (deep scenes)
uniform float uSurfaceY;
uniform vec3 uAbsorb;
uniform float uShaftY;
uniform float uGlow;
uniform float uRays;
uniform float uMist;
uniform float uSurfaceGain;
uniform float uSurfaceSky;      // the window's light away from the sun   // the light through the surface (HDR: what bubbles mirror)
uniform float uDust;
uniform float uEmberGrain;      // 0 smooth glowing dust clouds .. 1 burning grit and torn filaments (Ember Grain)
uniform vec4 uEmberBand;        // the stream's axis point (world), Ember Band (0: dust wherever its clouds fall)
uniform float uLitGlass;        // 0 the traced glass alone .. 1 copper-lit rims, hot spots and inner glow (Lit Glass)
uniform float uWakeTint;        // 0 the wake sheets' own cyan/violet .. 1 the light's colour (Wake Tint)
uniform vec2 uFloor;           // Floor amount, world height of the floor below the tank
uniform vec3 uDustAlong;        // the stream (world), along which the particle bands run
uniform vec3 uDustAcross;
uniform vec3 uDustBands;        // band frequency, world unit, how far the dust gathers into the particle bands (0..1)
uniform float uRayFocus;
uniform float uRayCut;          // beam density below which water stays clear
uniform float uSpecks;          // particulate density in the water
uniform float uProbeMode;       // 1 while drawn into the scene probe
uniform float uLightPower;      // the light itself, seen directly (deep scenes)
uniform float uGlintPower;      // the sun as only reflections see it
uniform float uProbeFill;
uniform float uGlintSharp;      // how small the sun is to a bubble (cosine exponent)       // scattered light round a bubble (what its wall mirrors)
uniform vec2 uStreak;           // on-screen direction the particulate clouds stretch along
uniform float uSparkle;
uniform vec3 uLightColour;      // the scene light's colour (sunlight through this water)
uniform float uFilm;            // soap-film tint strength
uniform vec2 uFilmRange;        // film thickness range, nm
uniform float uCrisp;           // 0 softly focused (mocks 1-4) .. 1 crisp (abyss, sixth mock)
#define SURFACE_Y uSurfaceY
vec3 equirectDirection(vec2 uv) {
    float lon = (uv.x - 0.5) * 6.28318530718, lat = (uv.y - 0.5) * 3.14159265359;
    return vec3(sin(lon) * cos(lat), sin(lat), -cos(lon) * cos(lat));
}
// Wind ripples: drifting lattice-noise octaves, stretched across the wind, each faded out as it shrinks toward
// the pixel's footprint; the normal from central differences.
float rippleHeight(vec2 p, float t, float footprint) {
    float h = 0.0, amplitude = 0.5, wavelength = 3.0;
    vec2 q = p;
    for (int i = 0; i < 6; ++i) {
        float fade = 1.0 - smoothstep(0.35, 0.8, footprint / wavelength);
        vec2 drift = vec2(0.9, 0.35) * t * (0.6 + 0.25 * float(i));
        h += amplitude * fade * (skyNoise2((q + drift) / wavelength * vec2(1.0, 1.7), 90u + uint(i)) - 0.5);
        amplitude *= 0.55;
        wavelength *= 0.52;
        q = mat2(0.8, 0.6, -0.6, 0.8) * q;
    }
    return h;
}
vec3 rippleNormal(vec2 p, float t, float footprint) {
    float e = max(footprint * 0.5, 0.02);
    float dx = rippleHeight(p + vec2(e, 0.0), t, footprint) - rippleHeight(p - vec2(e, 0.0), t, footprint);
    float dz = rippleHeight(p + vec2(0.0, e), t, footprint) - rippleHeight(p - vec2(0.0, e), t, footprint);
    return normalize(vec3(-dx / (2.0 * e) * 1.6, 1.0, -dz / (2.0 * e) * 1.6));
}
vec3 basinSky(vec3 dir) {
    float sun = max(dot(dir, uSun), 0.0);
    vec3 sky = uSkyTint * (0.45 + 0.6 * pow(sun, 3.0)) * smoothstep(-0.05, 0.3, dir.y);
    return sky + vec3(pow(sun, 350.0) * 30.0 + pow(sun, 40.0) * 1.8 + pow(sun, 10.0) * 0.45);
}
""" + BASIN_MEDIUM_GLSL + """
// The water along a ray from the eye (world y up). detail 1: everything; lower in blurred lookups.
// Wavelets under a light with a place: the surface from below round its opening. Smooth long waves, seen in perspective; a wave's
// face is white where it leans toward the opening, so the light gathers hot over its place and thins to single
// glints far out, over soft dark and lighter water everywhere else.
vec3 placedWave(vec2 p, uint seed) {        // a smooth noise and how it rises (x, z): even in its slopes, no lattice
    vec2 cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0), du = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    ivec2 c = ivec2(cell);
    float v00 = skyLattice2(c, seed), v10 = skyLattice2(c + ivec2(1, 0), seed);
    float v01 = skyLattice2(c + ivec2(0, 1), seed), v11 = skyLattice2(c + ivec2(1, 1), seed);
    float k = v00 - v10 - v01 + v11;
    return vec3(mix(mix(v00, v10, u.x), mix(v01, v11, u.x), u.y), du * (vec2(v10 - v00, v01 - v00) + k * u.yx));
}
vec3 waveletSurface(vec2 hit, vec3 medium, vec3 ray, float footprint) {
    vec2 off = hit - uLightPlace.xz, rise = vec2(0.0);
    // How far round its place the light plays: a wider beam comes through many gaps, its bright heart hardly larger.
    float patch_ = 8.64 * pow(uLightPlace.w / 3.6, 0.35), area = patch_ * patch_;
    float broad_ = 1.0 - 3.6 / max(uLightPlace.w, 3.6);                      // a broad light leaves soft edges
    // Its light takes the longer waves with it, where a near one picks out the short.
    float longer = mix(1.0, 3.2, broad_), t = uSurfaceTravel, amplitude = 0.25 * longer, wave = 0.46 * longer, turn = 0.35, swell = 0.0, curve = 0.0;
    for (int i = 0; i < 4; ++i) {
        float keep = 1.0 - smoothstep(0.22, 0.60, footprint / wave);
        if (keep <= 0.0) break;
        mat2 m = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        vec2 stretch = vec2(1.0, 0.54) / wave;                 // its crests run long across its way
        vec3 w = placedWave((m * hit) * stretch + vec2(0.31, 0.17) * t * (i % 2 == 0 ? 1.0 : -0.8) / sqrt(wave) + 7.3 * float(i), 907u + uint(i));
        rise += keep * amplitude * ((w.yz * stretch) * m);
        swell += keep * amplitude * (w.x - 0.5);
        curve += keep * amplitude * 2.2 / (wave * wave);
        amplitude *= i == 0 ? 0.46 : 0.36; wave *= 0.54; turn = 0.35 + (0.62 + 0.75 * broad_) * (i % 2 == 0 ? -1.0 : 1.0) * (1.0 + 0.35 * float(i));
    }
    float near_ = dot(off, off) / area, w0 = skyNoise2(hit * 0.9 + 0.2 * t, 919u);
    vec2 seen = off * 0.78 + rise * 5.6;
    float open_ = dot(seen, seen) / (0.020 * area), apart = 5.0 * curve * footprint / patch_;   // a pixel's change
    // A wavelet is lit or it is not: crisp edges, the brightest faces blown out.
    float soft = clamp(apart / 0.1414, mix(0.07, 0.50, broad_), 0.9), hot = smoothstep(0.95 + soft, 0.95 - soft, sqrt(open_)) * (0.55 + 0.45 * exp(-open_)), halo = exp(-open_ * 0.35);
    // Everywhere else the water's own light, lighter on the faces turned to the opening.
    float lean = dot(rise, -off / max(length(off), 1e-3)), face = mix(clamp(0.5 + 0.55 * lean + 0.5 * swell, 0.0, 1.0), 0.5, smoothstep(0.03, 0.14, footprint));
    // Further out the same wavelets still catch it, dimmer and bluer, fewer with the distance, each with its own edge.
    vec2 wide = off * 0.28 + rise * 5.0;
    soft = clamp(apart / 0.1183, mix(0.07, 0.80, broad_), 0.9);
    float glow_ = smoothstep(1.0 + soft, 1.0 - soft, length(wide) / (0.1183 * patch_)) * exp(-near_ * mix(0.32, 0.75, broad_));
    vec3 water = medium * (mix(0.30, 0.90, broad_) + 1.00 * face * face) + mix(uSkyTint, uShaftColour, 0.9) * uSurfaceGain * 0.78 * glow_ * (0.35 + 1.3 * w0) + mix(uSkyTint, uShaftColour, 0.8) * uSurfaceGain * 0.10 * face * face * face * exp(-near_ * 0.7);
    vec3 white = mix(uSkyTint, vec3(1.0), 0.80);
    return water + white * uSurfaceGain * (2.9 * hot * (0.34 + 1.25 * exp(-near_ * 4.0) + 1.9 * exp(-near_ * 18.0)) + 0.08 * halo * exp(-near_ * 2.2)
                                           + 0.12 * exp(-near_ * 26.0));
}
// Wavelets under the far sun: the ripples' own sizes and steepness, with smooth slopes known exactly (the ripples' come
// from differences of a coarser noise, and broke into dashes), every size turned its own way.
vec3 waveletNormal(vec2 p, float t, float footprint) {
    vec2 rise = vec2(0.0);
    float amplitude = 0.5, wave = 3.0, turn = 0.35;
    for (int i = 0; i < 7; ++i) {
        float keep = 1.0 - smoothstep(0.35, 0.8, footprint / wave);
        if (keep <= 0.0) break;
        mat2 m = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        vec2 stretch = vec2(1.0, 1.35) / wave;
        vec3 w = placedWave((m * (p + vec2(0.9, 0.35) * t * (0.6 + 0.25 * float(i)))) * stretch + 5.7 * float(i), 941u + uint(i));
        rise += amplitude * keep * ((w.yz * stretch) * m);
        amplitude *= 0.55; wave *= 0.52; turn += 0.9;
    }
    return normalize(vec3(-rise.x * 1.6, 1.0, -rise.y * 1.6));
}
// The far sun's light through one wave's face.
// Light from above leaves through the surface where the slope lets it; the sun's broad lobe through tilted
// wavelets makes the bright patches, the sky between them the dimmer light, total reflection the deep.
vec3 sunThrough(vec3 ray, vec3 n, vec3 sun, vec3 medium) {
    vec3 out_ = refract(ray, -n, 1.33);
    if (dot(out_, out_) <= 1e-8) return medium * 0.75;
    out_ = normalize(out_);
    float transmission = 1.0 - sceneFresnelDielectric(clamp(dot(ray, n), 0.0, 1.0), 1.33);
    float s = max(dot(out_, sun), 0.0);
    // The sky's own colour between the patches; the sun's light white, as sunlight is.
    vec3 white = mix(uSkyTint, vec3(1.0), 0.85);
    // Away from the sun the window shows dim sky: the bright patches gather round the sun (mocks).
    vec3 light = uSkyTint * (0.28 + 0.3 * out_.y) * uSurfaceSky + white * (pow(s, 6.0) * 0.45 * uSurfaceSky + pow(s, 40.0) * 1.4)
               + vec3(pow(s, 900.0) * 40.0);
    // Preserve a low, continuous sky/surface across the entire upward hemisphere.
    // The high-angle sun/refraction lobe remains brighter, but the rest
    // of the ceiling must not vanish into the water medium.
    float window = 0.30 + 0.70 * smoothstep(0.12, 0.68, ray.y);
    return mix(medium * 0.75, light * uSurfaceGain, transmission * smoothstep(0.0, 0.25, out_.y) * window);
}
vec3 basinWater(vec3 ray, vec3 rayOrigin, float detail, float shafts) {
    vec3 medium = basinMedium(ray, shafts);
    // The surface hit and its footprint in every lane, before any lane leaves (a derivative after a non-uniform
    // return is undefined; a lane below the horizon lends its neighbours the horizon's hit).
    float distance_ = (SURFACE_Y - rayOrigin.y) / max(ray.y, 0.015);
    vec2 hit = rayOrigin.xz + (ray * distance_).xz;
    float footprint = length(fwidth(hit)) * detail + (1.0 - detail) * 1.5;
    vec3 stripX = vec3(dFdx(hit), 0.0), stripY = vec3(dFdy(hit), 0.0);
    stripX.z = length(stripX.xy); stripY.z = length(stripY.xy);
    // Below: the abyss, darkening with depth (operator: no ocean floor).
    if (ray.y <= 0.015) return medium;
    // The glitter carries on far down the surface, as light on moving water does.
    // The light's opening: at its own place in the scene, or where the sun stands from here.
    bool own = uLightPlace.w > 0.0;
    vec3 sun = own ? normalize(vec3(uLightPlace.x - hit.x, uLightPlace.y - SURFACE_Y, uLightPlace.z - hit.y)) : uSun;
    if (uWavelets < 0.5) return waterMedium(sunThrough(ray, rippleNormal(hit, uSurfaceTravel, footprint), sun, medium), distance_, uAbsorb, medium);
    // Seen along it, a pixel covers a long strip of it: looked up in steps down the strip, so far wavelets stay crisp.
    int steps = detail > 0.5 ? int(clamp(ceil(max(stripX.z, stripY.z) / max(min(stripX.z, stripY.z), 1e-4)), 1.0, 3.0)) : 1;
    vec2 strip = stripX.z > stripY.z ? stripX.xy : stripY.xy;
    float foot = detail > 0.5 ? max(min(stripX.z, stripY.z), max(stripX.z, stripY.z) / float(steps)) : footprint;
    vec3 sum = vec3(0.0);
    for (int i = 0; i < steps; ++i) {
        vec2 at = hit + strip * ((float(i) + 0.5) / float(steps) - 0.5);
        sum += min(own ? waveletSurface(at, medium, ray, foot) : sunThrough(ray, waveletNormal(at, uSurfaceTravel, foot), sun, medium), vec3(8.0));
    }
    if (!own) return waterMedium(sum / float(steps), distance_, uAbsorb, medium);
    return waterMedium(sum / float(steps), distance_ * (0.17 + 0.034 * distance_),
                       mix(uAbsorb, vec3(dot(uAbsorb, vec3(1.0 / 3.0))), 0.65), medium);         // toward grey, as the kelp is seen
}
"""

FULL_VERTEX = """#version 460 core
out vec2 vNdc;
uniform vec2 uLensShift;        // Scene Pan: where the view's centre sits on screen (NDC; zero in the probe)
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.9999, 1.0);
    vNdc = p * 2.0 - 1.0 - uLensShift;
}
"""

SPECKS_GLSL = """
float speckLayer(vec2 px, float cell, float size, float density, uint salt, out float hue) {
    vec2 id = floor(px / cell);
    float h = sceneRandom(uint(int(id.x) + 65536) * 0x8da6b343u ^ uint(int(id.y) + 65536) * 0xd8163841u, salt, 5u);
    vec2 centre = (id + 0.2 + 0.6 * vec2(fract(h * 57.31), fract(h * 91.17))) * cell;
    float d = distance(px, centre);
    hue = fract(h * 23.7);
    float lit = step(1.0 - density, fract(h * 7.91));
    return lit * exp(-d * d / (size * size)) * (0.35 + 0.65 * fract(h * 13.3));
}
// The particulate seen along a view ray at an angle round the scene: (light-coloured, neutral) amounts.
vec2 waterSpecksAt(float around, vec3 ray, vec2 framePx) {
    float pxPerRadian = framePx.y / (2.0 * uTan.y);
    vec2 angular = vec2(around, asin(clamp(ray.y, -1.0, 1.0))) * pxPerRadian;
    vec2 along = normalize(uStreak + vec2(1e-4));
    vec2 rotated = vec2(dot(angular, along), dot(angular, vec2(-along.y, along.x)));
    float cloud = skyFbm2(rotated * vec2(0.0018, 0.008) + vec2(uTime * 0.01, 0.0), 4, 131u);
    float clouds = smoothstep(0.35, 0.75, cloud);
    float density = uSpecks * (0.12 + 0.88 * clouds);
    float hueA, hueB, hueC;
    float a = speckLayer(angular, 7.0, 0.55, density * 0.55, 141u, hueA);
    float b = speckLayer(angular + 3.1, 13.0, 0.9, density * 0.45, 149u, hueB);
    float c = speckLayer(angular + 7.7, 31.0, 2.6, density * 0.35, 151u, hueC) * 0.35;
    float warm = a * step(0.3, hueA) + b * step(0.25, hueB) + c * step(0.3, hueC);
    float cool = a * (1.0 - step(0.3, hueA)) + b * (1.0 - step(0.25, hueB)) + c * (1.0 - step(0.3, hueC));
    return vec2(warm, cool) * (0.6 + 0.6 * clouds);
}
vec2 waterSpecks(vec3 ray, vec2 framePx) {
    vec2 specks = waterSpecksAt(atan(ray.x, -ray.z), ray, framePx);
    float behind = aroundBehind(ray);
    return behind > 0.0 ? mix(specks, waterSpecksAt(aroundOn(ray), ray, framePx), behind) : specks;
}
"""
SHAFT_SAMPLING_GLSL = """
vec2 shaftContentOrigin(vec2 allocation, vec2 content) {
#ifdef SRPSS_NATIVE_CORE
    // SceneTargets puts the content at the bottom of the target's memory rows.
    return vec2(0.0, allocation.y - content.y);
#else
    return vec2(0.0);  // Python's OpenGL content starts at framebuffer row zero.
#endif
}
vec2 shaftSampleUv(vec2 contentUv, vec2 allocation, vec2 content) {
    vec2 origin = shaftContentOrigin(allocation, content);
    vec2 uv = contentUv * (content / allocation) + origin / allocation;
    return clamp(uv, (origin + 0.5) / allocation, (origin + content - 0.5) / allocation);
}
"""
_BACKDROP_BODY = ("uniform vec2 uFrameSize;\n" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + COMMON
                  + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + """
// The dust's clouds and the streaks inside them, seen at an angle round the scene: (cloud, streaks).
vec2 dustAngles(float around, vec3 ray) {           // the view's angles turned to run along the stream
    vec2 angular = vec2(around, asin(clamp(ray.y, -1.0, 1.0)));
    vec2 along = normalize(uStreak + vec2(1e-4));
    return vec2(dot(angular, along), dot(angular, vec2(-along.y, along.x)));
}
vec2 dustNoise(float around, vec3 ray) {
    vec2 rotated = dustAngles(around, ray);
    return vec2(skyFbm2(rotated * vec2(1.6, 6.5) + vec2(uTime * 0.02, 0.0), 5, 67u),
                skyFbm2(rotated * vec2(3.5, 24.0) + vec2(uTime * 0.03, 0.0), 4, 71u));
}
// Ember Grain's patterns at an angle round the scene: (strands, spark, torn, grit). Sized in pixels (a few px),
// filaments run along the stream; all drift with the water. ``body`` is how thick the smoke is there.
vec4 emberGrainAt(float around, vec3 ray, float body) {
    float pxPerRadian = uFrameSize.y / (2.0 * uTan.y);
    vec2 px = dustAngles(around, ray) * pxPerRadian + vec2(uTime * 6.0, 0.0);
    // Wisps: thin smoke strands drawn out along the stream (tens of px long, a few px across).
    float strands = smoothstep(0.48, 0.82, skyFbm2(px * vec2(0.011, 0.07), 4, 79u));
    // Sparks: sparse 1-2 px burning grains, gathered where the smoke is thick.
    vec2 cell = floor(px / 5.0);
    float h = sceneRandom(uint(int(cell.x) + 65536) * 0x8da6b343u ^ uint(int(cell.y) + 65536) * 0xd8163841u, 89u, 7u);
    vec2 centre = (cell + 0.2 + 0.6 * vec2(fract(h * 57.31), fract(h * 91.17))) * 5.0;
    float d = distance(px, centre);
    float lit = step(1.0 - 0.55 * smoothstep(0.1, 0.9, body * (0.4 + strands)), fract(h * 7.91));
    float spark = lit * exp(-d * d / 0.9) * (0.4 + 0.6 * fract(h * 13.3));
    // Torn: the cloud's body breaks into ragged patches (tens of px) and inside them into grit of a few px,
    // so it reads as burning debris rather than as brush strokes along the stream.
    float torn = smoothstep(0.40, 0.70, skyFbm2(px * vec2(0.022, 0.05) + vec2(0.0, uTime * 0.4), 4, 83u));
    float grit = smoothstep(0.42, 0.80, skyFbm2(px * vec2(0.28, 0.40), 3, 97u));
    return vec4(strands, spark, torn, grit);
}
void main() {
    vec3 ray = uViewToWorld * framedRayDirection(vNdc, uTan);
    vec3 rayOrigin = uEye + uViewToWorld * framedRayOrigin(vNdc, uTan);
#ifdef EB_PROBE_BACKDROP
    float shafts = 0.6 * pow(max(dot(ray, uSunBelow), 0.0), 3.0) * uRays;
#else
    vec2 pixel = fragPixel(u_target_px) - shaftContentOrigin(u_target_px, uFrameSize);
    vec2 allocation = vec2(textureSize(uShafts, 0));
    float s = texture(uShafts, shaftSampleUv(pixel / uFrameSize, allocation, uShaftContentPx)).r;
    float shafts = uRays * (uRayCut > 0.0 ? s * smoothstep(uRayCut * 0.6, uRayCut * 1.6, s) * 1.2 + s * 0.3 : s * 1.4);
#endif
    // Beams gathered around the light (the sixth mock's corner) rather than filling the water.
    float beamFocus = 6.0 / max(uBeamWidth*uBeamWidth,0.01);
    shafts *= mix(1.0, pow(max(dot(ray, uSunBelow), 0.0), beamFocus) * 3.0, uRayFocus * (1.0-uLightingScene));
    vec3 colour = basinWater(ray, rayOrigin, 1.0, shafts);
    if (uMist > 0.0) {
        float haze = pow(1.0 - abs(ray.y), 3.0);
        float drift = skyFbm2(vec2(atan(ray.x, -ray.z) * 2.5, ray.y * 3.0) + vec2(uTime * 0.01, 0.0), 3, 61u);
        float behind = aroundBehind(ray);
        if (behind > 0.0) drift = mix(drift, skyFbm2(vec2(aroundOn(ray) * 2.5, ray.y * 3.0) + vec2(uTime * 0.01, 0.0), 3, 61u), behind);
        colour += uWater * 0.8 * uMist * haze * (0.35 + 0.9 * drift);
    }
    if (uDust > 0.0) {
        // Glowing clouds of fine dust (the 3D particulate gives their grain), stretched along the streaming.
        vec2 smoke = dustNoise(atan(ray.x, -ray.z), ray);
        float behind = aroundBehind(ray);
        if (behind > 0.0) smoke = mix(smoke, dustNoise(aroundOn(ray), ray), behind);
        float cloud = smoke.x;
        float dust = smoothstep(0.38, 0.85, cloud);
        if (uDustBands.z > 0.0) {
            // Gathered with the specks: the same world-space bands, sampled at three depths along the ray, so the
            // smoke glows where the embers stream (sixth goal) instead of wherever the sky noise falls.
            float banded = 0.0;
            for (int i = 0; i < 3; ++i) {
                vec3 p = rayOrigin + ray * (6.0 + 8.0 * float(i)) - uWorldCenter;
                float a = dot(p, uDustAcross) / uDustBands.y, b = dot(p, uDustAlong) / uDustBands.y;
                float phase = a * uDustBands.x + 1.4 * sin(b * 2.3 + a * 3.0) + 0.8 * sin(b * 5.1 - a * 7.0);
                banded += pow(clamp(0.5 + 0.5 * sin(phase), 0.0, 1.0), 3.0) / 3.0;
            }
            dust = mix(dust, smoothstep(0.25, 0.8, cloud) * 2.4 * banded, uDustBands.z);
        }
        // Fine smouldering streaks drawn out along the stream inside the clouds (smoke, not a smooth glow).
        float streaks = smoke.y;
        dust *= 0.35 + 1.3 * smoothstep(0.35, 0.75, streaks);
        if (uEmberBand.w > 0.0) {
            // Ember Band (deep red ocean goal): the embers burn in a band along the stream's own axis and the water
            // beside it stays dark. The axis is sampled at four depths along the ray (a soft tube, never a screen
            // stripe), its edge broken by the cloud noise so the band frays rather than ending on a line.
            float inBand = 0.0;
            float width = 0.42 * min(uWorldHalf.x, min(uWorldHalf.y * 2.0, uWorldHalf.z));
            for (int i = 0; i < 4; ++i) {
                vec3 p = rayOrigin + ray * (4.0 + 6.0 * float(i)) - uEmberBand.xyz;
                vec3 off = p - uDustAlong * dot(p, uDustAlong);
                float d = length(off) / (width * (0.75 + 0.5 * cloud));
                inBand += exp(-d * d) * 0.25;
            }
            // Embers caught in the beams near the light still glow there (the goal's glitter round the light).
            float beam = pow(max(dot(ray, uSunBelow), 0.0), 8.0);
            dust *= mix(1.0, max(1.6 * smoothstep(0.08, 0.75, inBand), 1.3 * beam), uEmberBand.w);
        }
        float toward = 0.5 + 1.2 * pow(max(dot(ray, uSunBelow), 0.0), 2.0);
        // Smouldering: the light's own colour deepened toward red, as embers glow (the shafts' colour washed it pale).
        vec3 ember = mix(uShaftColour, uLightColour, 0.6) * vec3(1.0, 0.55, 0.3);
        // Glowing smoke, not a faint tint (sixth goal: molten clouds along the bands); a dim light still shows it.
        colour += ember * uDust * dust * dust * 1.2 * toward * (0.5 + 0.5 * uLightStrength);
        if (uEmberGrain > 0.0) {
            // Ember Grain (deep red ocean goal): the cloud breaks into burning grit and torn filaments with dark
            // water between them, deep red where it smoulders and orange only at hot cores.
            float body = clamp(dust * 1.4, 0.0, 1.6);
            vec4 grain = emberGrainAt(atan(ray.x, -ray.z), ray, body);
            if (behind > 0.0) grain = mix(grain, emberGrainAt(aroundOn(ray), ray, body), behind);
            float strands = grain.x, spark = grain.y, torn = grain.z, grit = grain.w;
            vec3 smoulder = ember * 0.8;
            vec3 hot = mix(ember, vec3(1.0, 0.55, 0.2), 0.35);
            // Embers burn by themselves: they lean only gently toward the light, unlike the lit smoke.
            float gain = uDust * (0.9 + 0.25 * (toward - 0.5)) * (0.5 + 0.5 * uLightStrength);
            vec3 grained = (smoulder * body * body * (0.22 + 0.35 * torn + torn * (1.1 * strands + 1.6 * grit * grit))
                            + hot * spark * 3.5 * min(body, 1.0)) * gain;
            // Ember Grain 0 keeps the expression above untouched (pixel-identical); otherwise it blends toward grit.
            vec3 smoke = ember * uDust * dust * dust * 1.2 * toward * (0.5 + 0.5 * uLightStrength);
            colour += (grained - smoke) * uEmberGrain;
        }
    }
    if (uWisps > 0.0) {
        float strands = 0.0;
        for (int i = 0; i < 3; ++i) {
            float d = 6.0 + 7.0 * float(i);
            vec3 at = ray * d;
            strands += waterWisps(vec2(at.x + at.z * 0.3, at.y) * (0.9 - 0.15 * float(i)) + vec2(float(i) * 7.3), uTime)
                     * exp(-d * 0.06);
        }
        colour += mix(uShaftColour, vec3(0.5, 0.8, 1.0), 0.3) * strands * 0.22 * uWisps * uLightStrength;
    }
    if (uVeils > 0.0) {
        // Light focused by the surface far above hangs in the water as a glowing net (mocks: the deep scenes' web of
        // thin bright filaments, in patches, nearer sheets larger): the caustic cell edges on three sheets at depth.
        float web = 0.0;
        for (int i = 0; i < 3; ++i) {
            float d = 5.0 + 6.0 * float(i);
            vec3 at = ray * d;
            vec2 q = vec2(at.x + at.z * 0.35, at.y * 1.3 + at.z * 0.2) * (0.55 - 0.08 * float(i)) + vec2(float(i) * 4.1, 1.7);
            // Drawn out along the stream (the filaments trail with the water), fine across it.
            vec2 along = normalize(uStreak + vec2(1e-4));
            q = vec2(dot(q, along) * 0.45, dot(q, vec2(-along.y, along.x)) * 1.6);
            vec2 warp = vec2(skyFbm2(q * 0.4 + vec2(uTime * 0.02, 0.0), 3, 211u), skyFbm2(q * 0.4 + vec2(3.3, uTime * 0.015), 3, 223u));
            float c = waterCaustics(q + (warp - 0.5) * 1.6, uSurfaceTravel * 0.3);
            float patches = smoothstep(0.3, 0.7, skyFbm2(q * 0.18 + vec2(float(i) * 2.9), 3, 227u));
            // Thin bright threads in a soft glow of their own light.
            web += (pow(c, 6.0) + pow(c, 2.0) * 0.12) * patches * exp(-d * 0.07);
        }
        vec3 veil = mix(uShaftColour, vec3(0.6, 0.85, 1.0), 0.25) * web * 2.2 * uVeils;
        colour += veil * uLightStrength;
    }
    if (uFloor.x > 0.0 && ray.y < -0.02) {
        // A floor far below (goals 5 and 6): the light the surface focuses lies on it as a moving caustic net over
        // darker, rocky patches, sinking into the water's haze with distance. Light in the water, not a scene object.
        float t = (uFloor.y - rayOrigin.y) / ray.y;
        if (t > 0.0) {
            vec2 q = (rayOrigin + ray * t).xz;
            float rocks = skyFbm2(q * 0.09, 4, 301u);
            float stones = smoothstep(0.42, 0.7, skyFbm2(q * 0.3 + vec2(7.1, 2.3), 4, 307u));
            // Warped, as light focused through a moving surface falls: organic threads, never a cell grid.
            vec2 warp = vec2(skyFbm2(q * 0.12 + vec2(uTime * 0.01, 0.0), 3, 311u),
                             skyFbm2(q * 0.12 + vec2(5.2, uTime * 0.008), 3, 313u));
            float c = waterCaustics(q * 0.32 + (warp - 0.5) * 2.4, uSurfaceTravel * 0.3);
            // Murky, not a lit tiling: the net shows only where broad patches of light fall (slowly drifting), soft
            // pools glow where it gathers, and the dark bed between threads stays dark.
            float patches = smoothstep(0.3, 0.75, skyFbm2(q * 0.05 + vec2(uTime * 0.006, -uTime * 0.004), 3, 317u));
            float pools = pow(smoothstep(0.5, 0.9, skyFbm2(q * 0.1 + vec2(-uTime * 0.01, 1.9), 3, 331u)), 1.6);
            float web = (pow(c, 6.0) + pow(c, 3.0) * 0.12) * (0.12 + 1.3 * patches) * (1.0 - 0.8 * stones);
            float glow = pools * (0.35 + 0.65 * patches) * (1.0 - 0.5 * stones);
            vec3 bed = uDeep * (0.22 + 0.45 * rocks) * (1.0 - 0.75 * stones);
            vec3 light = mix(uShaftColour, vec3(0.6, 0.85, 1.0), 0.3) * uLightStrength;
            vec3 caustic = light * (web * 4.5 + glow * 3.0);
            // The water veils the floor with distance; a little of its glow still bleeds through the haze.
            float veil = exp(-t * 0.04) * smoothstep(0.02, 0.25, -ray.y);
            colour = mix(colour, bed + caustic, uFloor.x * veil) + caustic * uFloor.x * (1.0 - veil) * 0.18;
        }
    }
    if (uLightPower > 0.0) {
        // Deep lights are physical emitters. Translating both endpoints now
        // changes their apparent screen position (not merely their angle).
        float g = max(dot(ray, normalize(uLightSource - rayOrigin)), 0.0);
        // An area light: a hot core, a broad bright body and the glow of the water round it.
        colour += uLightColour * uLightPower * (pow(g, 2500.0) * 8.0 + pow(g, 180.0) * 1.6 + pow(g, 25.0) * 0.25
                                               + pow(g, 5.0) * 0.06);
    }
    if (uProbeMode > 0.5 && uProbeFill > 0.0) {
        // The water all round a bubble is lit by light scattered from above: what its wall mirrors sideways and below
        // is the bright scattering water, not the dark deep the camera sees far off (mocks: bubbles lighter than the
        // water everywhere).
        vec3 lit = mix(uWater, uSkyTint * 0.5, 0.35) * uProbeFill * (0.55 + 0.45 * ray.y);
        colour = max(colour, lit);
    }
    if (uProbeMode > 0.5 && uGlintPower > 0.0) {
        // The sun as the bubbles see it: a tiny, very bright source (in the probe only; the frame shows it through
        // the surface). A small bubble mirrors it into a pixel-sized point bright enough to sparkle.
        float g = max(dot(ray, uSunBelow), 0.0);
        colour += uLightColour * uGlintPower * (pow(g, uGlintSharp) + pow(g, uGlintSharp * 0.1) * 0.02);
    }
    FragColor = vec4(colour, 1.0);
#ifndef EB_PROBE_BACKDROP
    vec3 glow = max(colour - 1.1, 0.0) * 0.4;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
#endif
}
""")
_BACKDROP_HEADER = "#version 460 core\nlayout(location=0) out vec4 FragColor;\nin vec2 vNdc;\n"
BACKDROP_FRAGMENT = (_BACKDROP_HEADER + "layout(location=1) out vec4 Emission;\n"
                     "uniform sampler2D uShafts;\nuniform vec2 u_target_px;\nuniform vec2 uShaftContentPx;\n"
                     + _BACKDROP_BODY)
PROBE_BACKDROP_FRAGMENT = _BACKDROP_HEADER + "#define EB_PROBE_BACKDROP\n" + _BACKDROP_BODY

# Volumetric shafts at half resolution, jittered, then blurred: smooth beams without per-pixel grain.
SHAFT_FRAGMENT = ("#version 460 core\nout vec4 FragColor;\nin vec2 vNdc;\n" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL
                  + COMMON + SRPSS_CONVENTIONS_FRAGMENT_GLSL) + """
uniform vec2 u_target_px;      // the explicit half-resolution shaft target's content pixels
uniform float uShaftScale;     // source pattern frequency (1: the shared pattern's)
uniform float uShaftSoft;       // threshold softness 0..1
uniform float uShaftFan;
uniform float uFanRays;
uniform vec2 uFanMix;
uniform float uSurfaceShaft;    // Light Type only: directional Surface1, positional Deep0
uniform float uFanReach;        // angle (rad) over which the fan fades
uniform float uFlicker;         // cosmetic shimmer depth (brightness modulation is independent)
uniform float uShimmer;         // the shimmer's phase (the simulation's; faster on the hits)
uniform vec3 uRaySource;        // physical world-space beam segment start
uniform vec3 uRayEnd;           // physical world-space beam segment end
uniform vec4 uBlock0;           // up to four scene bubbles (xyz, physical radius; radius 0 = vacant)
uniform vec4 uBlock1;
uniform vec4 uBlock2;
uniform vec4 uBlock3;
uniform float uParticleAtten;   // bounded aggregate dust opacity; not per-particle shadowing
// SCENE light extent (extruded_bubble_scene.scene_light_support): entry-face weights and travel (Surface), aim
// (Deep); reach per entry face's axis (Surface) or range in x (Deep); 0 leaves that part unshaped.
// A program that never sets them sees the unshaped light (FULLSCREEN_DEFAULTS, what its block starts from): the
// surface admits, nothing fades.
uniform vec3 uLightFaces;
uniform vec3 uLightTravel;
uniform vec3 uLightAxis;
uniform vec3 uLightReach;

float blockAttenuation(vec3 samplePoint, vec4 bubble, vec3 lightTravel) {
    if (bubble.w <= 0.0) return 1.0;
    if (uLightingScene > 0.5 && uPositionalLight > 0.5
            && dot(bubble.xyz-uLightSource, lightTravel) < 0.0) return 1.0;
    vec3 fromObject = samplePoint - bubble.xyz;
    float afterObject = dot(fromObject, lightTravel);
    float lateral = length(fromObject - afterObject * lightTravel);
    float shadow = (1.0 - smoothstep(bubble.w * 0.8, bubble.w * 3.2, lateral))
                 * smoothstep(-bubble.w * 0.3, bubble.w * 1.2, afterObject);
    // Glass does not black out the shafts. Four strongest bubbles at most; diffuse shadow.
    return 1.0 - 0.16 * shadow;
}
float sceneTransmittance(vec3 p) {
    vec3 line = uRayEnd - uRaySource;
    float lengthLine = length(line);
    if (uLightingScene < 0.5 && lengthLine < 0.001) return 1.0;
    vec3 lightTravel;
    if (uLightingScene > 0.5) {
        vec3 travel = uPositionalLight > 0.5 ? p-uLightSource : -uSunBelow;
        lightTravel = travel / max(length(travel), 1e-6);
    } else {
        lightTravel = line / lengthLine;
    }
    float t = blockAttenuation(p, uBlock0, lightTravel)
            * blockAttenuation(p, uBlock1, lightTravel)
            * blockAttenuation(p, uBlock2, lightTravel)
            * blockAttenuation(p, uBlock3, lightTravel);
    return clamp(t * (1.0 - uParticleAtten), 0.60, 1.0);
}

float acceptedBeamExtent(vec3 p) {
    vec3 line = uRayEnd - uRaySource;
    float lengthLine = length(line);
    if (lengthLine < 0.001) return 0.0;
    float along = dot(p - uRaySource, line / lengthLine);
    // Real authored physical start and end; soft exit to avoid a hard lighting sheet.
    return smoothstep(-1.8, 1.2, along) * (1.0 - smoothstep(lengthLine - 2.0, lengthLine + 1.5, along));
}
float beamShaftFan(vec3 ray, vec3 sunBelow, float t) {
    // Azimuth round the sun axis, zero pointing down (the seam faces up, behind the sun).
    vec3 down = normalize(vec3(0.0, -1.0, 0.0) - sunBelow * -sunBelow.y + vec3(1e-4, 0.0, 0.0));
    vec3 side = cross(sunBelow, down);
    float phi = atan(dot(ray, side), dot(ray, down)) / 6.2831853;
    float theta = acos(clamp(dot(ray, sunBelow), -1.0, 1.0));
    phi /= uLightingScene > 0.5 ? 1.0 : max(uBeamWidth,0.01);
    float x = phi * uFanRays;
    float broad = skyNoise2(vec2(x + t * 0.04, 0.5), 83u);
    float mid = skyNoise2(vec2(x * 2.7 - t * 0.07, 3.5), 89u);
    float fine = skyNoise2(vec2(x * 7.3 + t * 0.1, 7.5), 97u);
    // Many fine and medium rays packed side by side (mocks), never a few solid wedges: soft contrast over a floor.
    float n = broad * 0.3 + mid * 0.4 + fine * 0.3;
    float rays = (1.0 - uFanMix.x) * n + uFanMix.x * smoothstep(0.42, 0.78, n);
    // Ray Flicker: each ray brightens and dims on its own as the shimmer runs.
    rays *= 1.0 + uFlicker * 1.6 * (skyNoise2(vec2(x * 1.9, uShimmer * 1.3), 107u) - 0.5);
    // Each ray reaches its own length; all fade with the angle from the sun, gone by about two thirds down.
    float reach = mix(uFanReach * 0.55, uFanReach * 1.25, skyNoise2(vec2(x * 1.3, 11.5), 101u));
    // The fan hangs below the sun: rays leaving sideways (toward the top corners) are faint (mocks).
    float spread = smoothstep(0.24, 0.1, abs(phi));
    return rays * spread * exp(-theta / reach) * smoothstep(0.02, 0.12, theta);
}
float shaftPattern(vec2 q, float t) {
    q *= uShaftScale;
    float a = skyNoise2(q * 2.1 + vec2(t * 0.12, -t * 0.07), 71u);
    float b = skyNoise2(q * 5.3 + vec2(-t * 0.2, t * 0.15), 73u);
    float slow = skyNoise2(q * 0.55 + vec2(t * 0.03, 0.0), 79u);
    float n = a * 0.7 + b * 0.3;
    float lo = mix(0.58, 0.3, uShaftSoft), hi = mix(0.82, 0.95, uShaftSoft);
    float flicker = 1.0 + uFlicker * 1.6 * (skyNoise2(q * 1.4 + vec2(uShimmer * 0.9, -uShimmer * 0.6), 109u) - 0.5);
    return smoothstep(lo, hi, n) * (0.45 + 0.9 * slow) * flicker;
}
// One four-noise world pattern; view-dependent phase changes gain, never placement.
vec2 shaftPatternCoords(vec3 p) {
    if (uSurfaceShaft > 0.5) {
        vec3 origin = vec3(uWorldCenter.x,uShaftY,uWorldCenter.z);
        vec3 delta = p-origin;
        return delta.xz - uSunBelow.xz/max(uSunBelow.y,0.2)*delta.y;
    }
    vec3 delta = p-uLightSource;
    vec3 direction = delta/max(length(delta),1e-6);
    return (direction.xz + direction.y*vec2(.3,.17))*6.0;
}
// How much SCENE light reaches world point p (0..1): inside the tank (a soft edge, never a binary sheet), then
// shaped by the authored extent. Surface: open water, so sunlight enters through the surface plane and fades with
// depth past its reach (Ray End's depth). Deep: falls off with distance from the emitter over its range, brightest
// toward its aim. (The per-face form keeps one rule should a scene ever admit light through another face.)
float sceneLightSupport(vec3 p) {
    vec3 edge = abs((p-uWorldCenter)/max(uWorldHalf,vec3(1e-4)));
    float inside = 1.0 - smoothstep(0.94, 1.0, max(edge.x,max(edge.y,edge.z)));
    if (inside <= 0.0) return 0.0;
    if (uPositionalLight > 0.5) {
        if (uLightReach.x <= 1e-3) return inside;
        vec3 d = p - uLightSource;
        float r = length(d);
        float aim = dot(d / max(r, 1e-4), uLightAxis);
        return inside * (1.0 - smoothstep(0.5*uLightReach.x, 1.1*uLightReach.x, r))
             * mix(0.35, 1.0, smoothstep(-0.3, 0.9, aim));
    }
    float lit = 0.0;
    for (int a = 0; a < 3; ++a) {
        float c = uLightTravel[a];
        if (uLightFaces[a] <= 0.0 || abs(c) < 1e-6) continue;
        float face = uWorldCenter[a] - sign(c) * uWorldHalf[a];
        if (a == 1 && c < 0.0) face = min(face, uShaftY);     // sunlight enters at the water surface
        float depth = max((p[a] - face) * sign(c), 0.0);     // how far past this entry plane
        float reach = uLightReach[a];
        float fade = reach > 1e-3 ? 1.0 - smoothstep(0.9*reach, 1.3*reach, depth) : 1.0;
        lit = max(lit, uLightFaces[a] * fade);
    }
    return inside * lit;
}
// Fixed Light Place: one broad body of light under the opening, unbroken, with brighter parts in it. The body is
// gathered along the ray (smooth: no grain at sixteen depths). The brighter parts are light that comes through single
// gaps of the moving surface: soft cones from where the rays meet, wide and overlapping, few of them strong, each
// solved at the view ray's closest approach, so it keeps its place from every side. Light adds: no part ever darkens
// another or leaves a gap in the body.
const int PLACED_LINES = 72;
#ifdef KELP_LIGHT_GRID
""" + SHADE_GRID_GLSL + """
uniform sampler3D uKelpShade;
// How much of the light still stands in the water there, past the kelp and the rock.
float placedArrives(vec3 p) { return textureLod(uKelpShade, shadeAt(p, uLightPlace.xyz), 0.0).r; }
const float PLACED_MIST = 1.90;     // what hangs low over the rock
#else
#define PLACED_MIST (0.25 + 1.6 * uMist)     // open water has no floor to hold it: what its Haze brings
float placedArrives(vec3 p) { return 1.0; }
#endif
// The water is never clean: cloudier and clearer parts of it hang in the light, at four depths, each where it is in the
// world (so they pass one another as the view turns), drawn out downward as the light falls and slowly drifting.
// Under a wide light they follow its beams down and stay gentle: patches of their own way cut dark holes into broad light.
float placedMurk(vec3 ray, vec3 rayOrigin) {
    float sum = 0.0, weight = 0.0, along = smoothstep(0.0, 0.4, 1.0 - 3.6 / max(uLightPlace.w, 3.6)), rise = uLightPlace.y - uShaftY;
    for (int i = 0; i < 4; ++i) {
        float s = 4.0 * pow(1.62, float(i)), lean = i % 2 == 0 ? 1.0 : -1.0, w = 1.0 - 0.14 * float(i);
        vec3 p = rayOrigin + ray * s;
        vec2 q = p.xz + p.y * vec2(0.30, 0.24 * lean) + vec2(0.11, 0.07 * lean) * uTime + 31.0 * float(i);
        q += 0.45 * vec2(skyNoise2(vec2(p.y * 0.9, q.x * 0.6), 139u), skyNoise2(vec2(q.y * 0.6, p.y * 0.8), 149u));
        if (along > 0.0) {       // where the beam through here entered the water
            vec2 entered = (p.xz - uLightPlace.xz) * rise / max(uLightPlace.y - p.y, 0.5);
            q = mix(q, entered * 0.9 + 0.10 * p.y + vec2(0.07, 0.05 * lean) * uTime + 31.0 * float(i), along);
        }
        float n = 0.46 * skyNoise2(q * 0.85, 151u) + 0.32 * skyNoise2(q * 2.1 + 3.7, 157u) + 0.22 * skyNoise2(q * 5.3 + 9.1, 163u);
        sum += w * n; weight += w;
    }
    return mix(0.52, 0.72, along) + mix(1.02, 0.62, along) * smoothstep(mix(0.28, 0.20, along), mix(0.72, 0.80, along), sum / weight);
}
float placedShafts(vec3 ray, vec3 rayOrigin) {
    float rise = max(uLightPlace.y - uShaftY, 0.5), reach = 4.0 + 18.0 * uFanReach;
    float body = 0.0;
    for (int i = 0; i < 16; ++i) {
        float s = 0.6 + 0.16 * float(i) + 0.155 * float(i * i);                        // to 38, finer near the eye
        vec3 p = rayOrigin + ray * s;
        float below = uShaftY - p.y;
        if (below <= 0.0) continue;
        vec2 q = (p.xz - uLightPlace.xz) * rise / ((rise + below) * uLightPlace.w);
        // Under the cone a low mist keeps the light that has spread out.
        float lit = (0.80 * exp(-dot(q, q) * 1.9) + 0.20 * exp(-dot(q, q) * 0.35)) * rise / (rise + below)
                  + PLACED_MIST * smoothstep(6.5, 13.0, below) * exp(-dot(p.xz - uLightPlace.xz, p.xz - uLightPlace.xz) / 230.0);
        body += lit * placedArrives(p) * exp(-0.6 * below / reach) * exp(-s * 0.030) * (0.16 + 0.31 * float(i));
    }
    vec3 from = rayOrigin - uLightPlace.xyz;
    float smooth_ = max(uShaftSoft - 0.35, 0.0) / 0.65;          // softer still: no thread is thin and none finely grained
    float pixel = 2.0 * uTan.y / max(u_target_px.y, 1.0), sum = 0.0;
    for (int i = 0; i < PLACED_LINES; ++i) {
        float n = float(i), seedA = fract(n * 0.754877 + 0.31), seedB = fract(n * 0.569840 + 0.17), seedC = fract(n * 0.618034 + 0.53);
        // The gap this part falls through wanders slowly with the surface; the gaps fill the opening evenly.
        float ring = sqrt((n + 0.5) / float(PLACED_LINES)) * uLightPlace.w;
        float turn = n * 2.39996323 + 0.22 * sin(uTime * (0.05 + 0.05 * seedA) + 6.2832 * seedB);
        ring *= 1.0 + 0.10 * sin(uTime * (0.07 + 0.05 * seedB) + 6.2832 * seedA);
        vec3 along = normalize(vec3(cos(turn) * ring, -rise, sin(turn) * ring));
        float b = dot(ray, along), dRay = dot(ray, from), dAlong = dot(along, from), across = max(1.0 - b * b, 0.02);
        float s = max((b * dAlong - dRay) / across, 0.0), down = dot(from + ray * s, along);
        if (down <= 0.0) continue;
        float below = -along.y * down - rise, spread = max(rise + below, 0.5) / rise;
        float broad = i % 5 == 0 ? 1.0 : 0.0;
        float width = mix(mix(0.035, 0.19, seedB * seedB) + 0.20 * smooth_, mix(0.45, 0.95, seedB), broad) * spread * (uLightPlace.w / 3.6);     // as wide as the opening, and widening
        vec3 away = from + ray * s - along * down;
        float gone = dot(away, away) / (width * width);
        if (gone > 6.0) continue;
        float x = dot(away, cross(ray, along)) * inversesqrt(across) / width;
        // A few strong ones, many faint: each brightens and fades in its own time.
        // The threads come in lobes: side by side, bright together.
        float lobe = smoothstep(0.30, 0.72, skyNoise2(vec2(turn * 1.15 + 9.0, ring * 1.7 + uTime * 0.013), 79u));
        float own = mix(0.05 + 0.12 * lobe, 0.34, broad) + mix(0.66 * lobe, 0.46, broad) * seedC * seedC * (0.45 + 1.1 * skyNoise2(vec2(n * 3.7, uTime * 0.045), 83u));
        own *= 1.0 + uFlicker * 1.6 * (skyNoise2(vec2(n * 1.9, uShimmer * 1.3), 107u) - 0.5);
        // Inside a part the light varies softly across, finer than itself, never to nothing.
        float foot = pixel * s / width, run = down * 0.09 - uTime * 0.02;
        float texture_ = 0.50 * skyNoise2(vec2(x * 2.4 + n * 17.0, run), 89u)
                       + 0.38 * mix(0.5, skyNoise2(vec2(x * 6.5 + n * 31.0, run * 1.4), 97u), (1.0 - 0.6 * smooth_) * (1.0 - smoothstep(0.05, 0.15, foot)))
                       + 0.22 * mix(0.5, skyNoise2(vec2(x * 15.0 + n * 43.0, run * 1.9), 101u), (1.0 - smooth_) * (1.0 - smoothstep(0.025, 0.07, foot)));
        texture_ *= texture_;
        // It gives out sooner than the body round it, and unevenly along its way.
        own *= (0.45 + 1.1 * skyNoise2(vec2(down * 0.21 + n * 9.0, uTime * 0.03), 109u)) * exp(-0.8 * below / reach);
        sum += placedArrives(uLightPlace.xyz + along * down) * exp(-gone) * smoothstep(-0.6, 0.8, below) * smoothstep(0.8 + 2.0 * smooth_, 5.0 + 5.0 * smooth_, s) * exp(-s * 0.030 - below / reach)
             * own * (0.30 + 2.2 * texture_) * min(inversesqrt(across), 2.0) * mix(1.0, 0.55, broad) / sqrt(spread);
    }
    return body * mix(0.010, 0.023, uShaftSoft) + sum * mix(0.80, 0.25, uShaftSoft);
}
const float SCENE_SIDE_SCATTER = 2.0;   // side views of sunlit SCENE shafts (share of the world march)
float worldShafts(vec3 ray, vec3 rayOrigin, float jitter, out float contributingDistance, out float coverage) {
    const float stepLength = 45.0 / 40.0;
    float sum = 0.0, moment = 0.0, support = 0.0, supportMoment = 0.0;
    contributingDistance = 0.0;
    coverage = 0.0;
    for (int i=0; i<40; ++i) {
        float s = (float(i)+jitter)*stepLength;
        vec3 p = rayOrigin + ray*s;
        if (uSurfaceShaft>0.5 && p.y>=uShaftY) break;
        float extent = sceneLightSupport(p);
        if (extent<=0.0) continue;
        coverage = max(coverage,extent);
        support += extent;
        supportMoment += extent*s;
        float lightDistance = uSurfaceShaft>0.5 ? uShaftY-p.y : length(p-uLightSource);
        float weight = extent * shaftPattern(shaftPatternCoords(p),uTime)
                     * exp(-lightDistance*0.07) * exp(-s*0.035);
        sum += weight;
        moment += weight*s;
    }
    // Shadow where the light is scattered; where the pattern is momentarily empty, where the lit medium is.
    if (sum>0.0) contributingDistance = moment/sum;
    else if (support>0.0) contributingDistance = supportMoment/support;
    return sum*stepLength;
}
float beamShafts(vec3 ray, vec3 rayOrigin, float maxDistance, vec3 sunBelow, float surfaceY, float t, int samples, float jitter) {
    float stepLength = maxDistance / float(samples);
    vec2 slope = sunBelow.xz / max(sunBelow.y, 0.2);
    float sum = 0.0;
    for (int i = 0; i < samples; ++i) {
        float s = (float(i) + jitter) * stepLength;
        vec3 p = rayOrigin + ray * s;
        float below = surfaceY - p.y;
        if (below <= 0.0) break;
        sum += acceptedBeamExtent(p) * shaftPattern(p.xz + slope * below, t) * exp(-below * 0.07) * exp(-s * 0.035);
    }
    return sum * stepLength;
}
void main() {
    vec3 ray = uViewToWorld * framedRayDirection(vNdc, uTan);
    vec3 rayOrigin = uEye + uViewToWorld * framedRayOrigin(vNdc, uTan);
#ifdef SRPSS_NATIVE_CORE
    // Recover the pixel centre from the content viewport even when the writer's allocation has slack.
    vec2 pixel = floor(ndcToUv(vNdc + uLensShift) * u_target_px) + 0.5;
#else
    vec2 pixel = fragPixel(u_target_px);
#endif
    float jitter = fract(52.9829189*fract(dot(pixel,vec2(0.06711056,0.00583715))));
    float murk = uMurk > 0.0 ? mix(1.0, placedMurk(ray, rayOrigin), uMurk) : 1.0;
    if (uLightPlace.w > 0.0) {
        FragColor = vec4(placedShafts(ray, rayOrigin) * murk * sceneTransmittance(rayOrigin + ray * 15.0));
        return;
    }
    if (uLightingScene < 0.5) {
        float toward = pow(max(dot(ray, uSunBelow), 0.0), 2.0);
        float march = beamShafts(ray, rayOrigin, 45.0, uSunBelow, uShaftY, uTime, 40, jitter) * 0.13 * (0.25 + toward);
        // The angle-fan is finite too: the second node changes its actual 3D reach.
        // Assess at two depths to avoid a pinhole slice when the camera physically dollies.
        float fanExtent = max(acceptedBeamExtent(rayOrigin + ray * 12.0), acceptedBeamExtent(rayOrigin + ray * 23.0));
        float fan = beamShaftFan(ray, uSunBelow, uTime) * fanExtent;
        float optical = sceneTransmittance(rayOrigin + ray * 18.0);
        FragColor = vec4(max(0.0, mix(march, fan * 0.9 + march * uFanMix.y, uShaftFan) * optical * murk));
        return;
    }
    float atDistance;
    float coverage;
    float integral = worldShafts(ray,rayOrigin,jitter,atDistance,coverage);
    float phase = 0.25 + pow(max(dot(ray,uSunBelow),0.0),2.0);
    // Environmental sunlight retains broad structure about the actual sun;
    // the fixed world supplies support and the all-angle scattering floor.
    float march = integral * 0.13 * phase;
    // Sunlit shafts are world-space columns of lit water, visible from any side: looking away from the sun the
    // sun-angular fan is gone, so the world march itself carries a side-scattering share (none toward the sun,
    // where the fan already shows them).
    float side = 1.0 - smoothstep(0.0, 0.7, dot(ray, uSunBelow));
    float energy = uSurfaceShaft > 0.5
                 ? march*uFanMix.y + beamShaftFan(ray,uSunBelow,uTime)*0.9*coverage
                   + integral * 0.13 * SCENE_SIDE_SCATTER * side
                 : march;
    float optical = coverage>0.0 ? sceneTransmittance(rayOrigin+ray*atDistance) : 1.0;
    FragColor = vec4(max(0.0,energy*optical*murk));
}

"""
BLUR_FRAGMENT = """#version 460 core
out vec4 FragColor;
uniform sampler2D uSource;
uniform vec2 uStep;
uniform vec2 u_target_px;  // the explicit content size shared by the ping-pong targets
""" + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + """
void main() {
    // Both blur targets have the same allocation and content.
    vec2 allocation = vec2(textureSize(uSource, 0));
    vec2 here = fragPixel(allocation) - shaftContentOrigin(allocation, u_target_px);
    const float w[5] = float[5](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
    float sum = textureLod(uSource, shaftSampleUv(here / u_target_px, allocation, u_target_px), 0.0).r * w[0];
    for (int i = 1; i < 5; ++i) {
        sum += textureLod(uSource, shaftSampleUv((here + uStep * float(i) * 1.5) / u_target_px, allocation, u_target_px), 0.0).r * w[i];
        sum += textureLod(uSource, shaftSampleUv((here - uStep * float(i) * 1.5) / u_target_px, allocation, u_target_px), 0.0).r * w[i];
    }
    FragColor = vec4(sum);
}
"""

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

BUBBLE_VERTEX = "#version 460 core\n" + FRAMED_CAMERA_GLSL + """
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
SHADE_GLSL = SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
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
        vec2 at = px + vec2(cos(a), sin(a)) * r;
        sum += textureLod(uBackground, (at + vec2(-0.5, -0.5) * tap) / uTargetSize, 0.0).rgb
             + textureLod(uBackground, (at + vec2(0.5, 0.5) * tap) / uTargetSize, 0.0).rgb;
    }
    return vec4(sum / 32.0, trust);
}
#ifdef EB_CLEAR_GLASS
// The same, far softer, for clear glass: many points, the bright ones held back, so thin weed never prints as dots.
vec4 behindSoft(vec3 viewPoint, float blurPx) {
    vec4 clip = uProjection * vec4(viewPoint, 1.0);
    if (clip.w <= 0.0) return vec4(0.0);
    vec2 px = ndcToUv(clip.xy / clip.w) * uFrameSize, inside = min(px, uFrameSize - px);
    float trust = smoothstep(0.0, 60.0, min(inside.x, inside.y));
    if (trust <= 0.0) return vec4(0.0);
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 48; ++i) {
        float r = sqrt((float(i) + 0.5) / 48.0) * blurPx, a = float(i) * 2.39996323;
        vec3 c = textureLod(uBackground, clamp(px + vec2(cos(a), sin(a)) * r, vec2(0.5), uFrameSize - 0.5) / uTargetSize, 0.0).rgb;
        sum += vec4(c, 1.0) * (1.0 - 0.8 * r * r / (blurPx * blurPx)) / (1.0 + 2.0 * dot(c, vec3(0.3333)));
    }
    return vec4(sum.rgb / sum.w, trust);
}
#endif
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
    // and sparse ones scattered over the face (the glass mirroring the burning water all round).
    float around = atan(normalView.y, normalView.x) * 0.159155 + 0.5;
    float count = max(floor(pixels * 0.7), 3.0);
    float cell = around * count;
    uint key = uint(int(floor(cell)) + 4096) ^ uint(seed * 16777215.0) * 0x9e3779b9u;   // integer hash (R-94)
    float pick = sceneRandom(key, 211u, 3u), place = sceneRandom(key, 223u, 5u);
    float inset = 1.5 + place * 0.22 * pixels;
    float along = (fract(cell) - 0.5) * 6.2832 * pixels / count;  // px along the rim from the point
    float embers = exp(-(along * along + pow(edge - inset, 2.0)) / 1.4) * step(0.5 - 0.4 * side, pick) * (0.4 + side);
    vec2 face = normalView.xy * pixels / 7.0;
    uint faceKey = uint(int(floor(face.x)) + 4096) * 0x8da6b343u ^ uint(int(floor(face.y)) + 4096) * 0xd8163841u
                 ^ uint(seed * 16777215.0);
    vec2 at = (floor(face) + 0.2 + 0.6 * vec2(sceneRandom(faceKey, 227u, 7u), sceneRandom(faceKey, 229u, 7u))) * 7.0;
    float glimmer = exp(-dot(normalView.xy * pixels - at, normalView.xy * pixels - at) / 1.2)
                  * step(0.86 - 0.1 * side, sceneRandom(faceKey, 233u, 7u)) * smoothstep(2.0, 5.0, edge);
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
// A bubble seen along one view ray (view space: the ray, the sphere's centre and radius): the ray traced exactly
// through the hollow sphere (front reflection, the glass wall with its total internal reflections, the core, the
// back), every path looked up in the scene itself (the probe; what finally comes out behind, from the captured
// frame where it lands on screen). Highlights, rims, the guided light in the wall and colour all come from what the
// scene holds.
// One shading ray through the bubble (premultiplied light, owned alpha).
vec4 shadeBubbleRay(vec3 rayOrigin, vec3 rayView, vec4 sphere, float pixels, float soft, float blur) {
    glassAim(sphere);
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
    vec4 paths[8];
    vec3 pathPoints[8];
    vec3 origin = inside ? -relative / sphere.w : (frontView - sphere.xyz) / sphere.w - rayView * 1e-3;
    // Filter small optical footprints with the probe/rim sampling, not a thicker
    // physical wall: a pixel-sized minimum changes the inner sphere with distance
    // and can erase the air core. The lab's explicit single-interface option stays
    // separate; production traces its authored thickness at every projected size.
    float shell = pixels < uShellMin ? 0.0 : uShell;
    int count = sceneHollowSphereTrace(origin, rayView, 1.0, max(1.0 - shell, 0.0), uIors, paths, pathPoints,
                                      glassPoint);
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
    for (int i = 0; i < 8; ++i) {
        if (i >= count) break;
        // Light bounced inside the wall leaves in directions that swing from pixel to pixel: read it wider.
        vec3 seen = sceneProbe(uProbe, uViewToWorld * paths[i].xyz, min(blur + 0.06 * float(i), 1.0), uProbeLevels);
        // Mirrored paths also see the light itself (later bounces inside the wall spread wider).
        // Highlights stay inset from the silhouette (operator): the mirror lobe fades toward grazing, where the rim's
        // own Fresnel band already carries the light.
        // The light's own reflection is kept whole by the face's reflection share: a faint mirror of a very bright
        // source is still a bright highlight (only the mirrored water dims).
        vec3 lobe = vec3(0.0);
        if (i < count - 1) {
            vec3 lobePoint = vec3(0.0);
            if (glassPoint) lobePoint = sphere.xyz + sphere.w * pathPoints[i];
            lobe = sceneLightLobe(uViewToWorld * paths[i].xyz, lobePoint,
                                 lobeFootprint * (1.0 + float(i)))
                 * smoothstep(0.2, 0.5, facingHere) * smoothstep(2.5, 10.0, pixels) * filmHue;
            seen *= filmHue;
        }
        if (i == count - 1) {
            // What is seen through is out of focus inside the bubble (the lens's depth): softened with its size.
            // The frame is read along the smooth lens of the bubble as a whole (refraction through a plain sphere of the
            // outer index): the traced exit through the glass wall swings chaotically near the rim (speckle). The trace
            // still sets how much light comes through.
            vec3 lensExit;
            vec3 lensDir = inside ? paths[i].xyz : sceneSphereRefraction(rayView, facingNormal, 1.0 / uIors.x, lensExit);
            vec4 behind = behindAt(frontView + lensDir * uBehind, max(soft * pixels * 0.35, pixels * uInnerBlur));
            // Off the frame's edge the bent view falls back to the scene behind this pixel, never to the probe (its
            // scattered fill lit every bubble at the frame's edge).
            vec3 here = textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb;
            // Light that went through the glass wall leaves in directions that swing from pixel to pixel: its frame
            // lookups scatter over the screen (speckle). Only the core's gently bent view reads the frame; the rest
            // reads the scene's blurred light round this pixel.
            seen = mix(mix(here, seen, 1.0 - uFrameShare), behind.rgb, behind.a * uFrameShare);
            // The light itself seen through the bubble's lens: an inset glow where the bending carries the view to it.
            // Only bubbles big enough to show a lens: on a bead the lens view spans every direction (a uniform glow).
            // The light through an air bubble (a diverging lens, water to air): it shows inset on the light's own side.
            vec3 airExit = vec3(0.0);
            if (inside && glassPoint) airExit = pathPoints[i];
            vec3 airLens = inside ? paths[i].xyz : sceneSphereRefraction(rayView, facingNormal, uIors.x / uIors.z, airExit);
            vec3 airPoint = vec3(0.0);
            if (glassPoint) airPoint = sphere.xyz + sphere.w * airExit;
            seen += sceneLightLobe(uViewToWorld * airLens, airPoint,
                                   lobeFootprint * 1.5) * uSpecThrough
                  * smoothstep(8.0, 24.0, pixels) GLASS_LIT;
            light += paths[i].w * seen * uLens;
            own += paths[i].w * uLens;
            transmitted += paths[i].w * seen * uLens;
        } else {
#ifdef EB_CLEAR_GLASS
            vec3 mirrored = seen * reflectShare * sqrt(glassLight) + lobe * glassLight;
            light += paths[i].w * mirrored;
#else
            light += paths[i].w * (seen * reflectShare + lobe);
#endif
            own += paths[i].w * reflectShare;
#ifdef EB_CLEAR_GLASS
            reflected += paths[i].w * mirrored;
#else
            reflected += paths[i].w * (seen * reflectShare + lobe);
#endif
        }
    }
    if (uDiag == 1) return vec4(reflected, 1.0);
    if (uDiag == 2) return vec4(transmitted, 1.0);
    if (uDiag == 3) return vec4(filmHue * 0.5, 1.0);
    if (uDiag == 4) return vec4(normalize(frontView - sphere.xyz) * 0.5 + 0.5, 1.0);
    return vec4(light, own);
}
// A bubble seen along one view ray (view space: the ray, the sphere's centre and radius): the ray traced exactly
// through the hollow sphere, every path looked up in the scene itself. Toward the rim, where the paths change from
// one pixel to the next (light guided round inside the wall), four rays spread over the pixel are averaged.
#ifdef EB_CLEAR_GLASS
// Clear glass (Atmosphere): a bubble of air in lit water, as an eye sees it. It is all but the water round it: that shows
// through, a little brighter in the middle, spread wide toward the edge, where the kelp and the light beside it crowd in;
// past the angle that lets light through, its skin mirrors the same surroundings in two broken lines. The opening above
// mirrors as a ragged patch that runs into the edge, and again upside down on the far wall. What shows through has
// crossed the water already, so only the bubble's own light takes the veil in front of it.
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
    vec3 leaves;
    vec3 bent = sceneSphereRefraction(rayView, normalView, 1.17, leaves);
    vec3 here = textureLod(uBackground, fragUv(uTargetSize), 0.0).rgb;
    // As soft as the bubble is wide, for the bend squeezes a wide view into it: light and colour come through, never a
    // drawn line (a ray behind it bent into a sharp meridian, and the bubble read as a glass marble).
    vec4 behind = behindSoft(pointView + bent * 5.0, clamp(pixels * (1.1 + 0.9 * r * r), 2.0, 110.0));
    vec3 seen = mix(here, behind.rgb, behind.a * smoothstep(3.0, 9.0, pixels));
    // Lit a little from within, darkest in the ring where the light turns away.
    float band = exp(-pow((r - 0.885) / 0.060, 2.0)) * smoothstep(5.0, 12.0, pixels) * (0.45 + 0.75 * skyNoise2(vec2(atan(at.y, at.x) * 2.5 + 9.0, seed * 53.0), 137u));
    vec3 colour = seen * (1.02 + 0.16 * (1.0 - smoothstep(0.15, 0.80, r)) * glassLight - 0.32 * band);
    float alpha = mix(0.80, 0.98, smoothstep(0.30, 0.85, r));
    // Its skin, where it mirrors: what stands beside it in the frame, the water's own light where the frame ends.
    vec3 mirrored = reflect(rayView, normalView);
    vec3 round_ = textureLod(uProbe, uViewToWorld * mirrored, max(uProbeLevels - 5.0, 0.0)).rgb;
    vec4 beside = behindAt(pointView + mirrored * 4.0, clamp(pixels * 0.10, 1.0, 12.0));
    round_ = mix(round_, beside.rgb, beside.a * 0.85);
    float lit = 0.5 + 0.5 * dot(at / max(r, 1e-3), side), under = 1.0 - lit;
    vec3 water = mix(uSkyTint, uShaftColour, 0.75);
    // Never the same twice along it: heavy toward the light and opposite it, broken in between.
    float way = atan(at.y, at.x) * 1.2732395, uneven = skyNoise2(vec2(way * 2.0 + 40.0, seed * 37.0), 113u);
    float broken = smoothstep(0.46, 0.72, skyNoise2(vec2(way * 3.6 + 60.0, seed * 91.0), 127u));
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
        float drift = skyNoise2(at * 1.6 + vec2(23.0 * seed, 0.05 * uTime), 149u);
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
vec4 shadeBubble(vec3 rayOrigin, vec3 rayView, vec4 sphere, float pixels, float soft, vec3 frontView) {
#ifdef EB_CLEAR_GLASS
    float clear_ = smoothstep(0.0, 0.5, uAtmosphere);
    vec4 clearLook = vec4(0.0);
    if (clear_ > 0.0) {
        clearLook = clearGlass(rayView, normalize(frontView - sphere.xyz), frontView, pixels, glassSeed);
        glassVeiled = clear_;
        if (clear_ >= 1.0) return clearLook;
    }
#endif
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
    // One pixel's step in view directions, analytic (derivatives after the caller's discard are undefined: they
    // came back zero and every sub-ray was the same ray).
    vec3 dx = vec3(uPixelSize, 0.0, 0.0) * -rayView.z, dy = vec3(0.0, uPixelSize, 0.0) * -rayView.z;
    // A shell under kSmallShellRays px is all rim: one ray per pixel made it shimmer as it drifted sub-pixel
    // (20% at 3 px), most of all the deepest-contracted bubbles at rest. Its few pixels take the four rays too.
    if (facing > 0.8 && pixels >= kSmallShellRays) {
        sum = shadeBubbleRay(rayOrigin, rayView, sphere, pixels, soft, blur);
    } else {
        sum = vec4(0.0);
        // Points spread over the pixel (a rotated-grid pattern), never beyond it: eight, or four on a bead, whose
        // rim is a pixel or two wide (the trace through every point was the beads' cost).
        int rays = pixels < kRimRaysFull ? 4 : 8;
        for (int i = 0; i < rays; ++i) {
            vec2 o = vec2(fract(float(i) * 0.618034 + 0.5 / float(rays)), (float(i) + 0.5) / float(rays)) - 0.5;
            sum += shadeBubbleRay(rayOrigin, normalize(rayView + dx * o.x + dy * o.y), sphere, pixels, soft, blur)
                 / float(rays);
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
BUBBLE_FRAGMENT_BODY = (""
                   + SCENE3D_SPHERES_GLSL + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + SCENE3D_PROBE_GLSL + COMMON
                   + SHADE_GLSL + """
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
            vec2 over = vec2(cos(roll), sin(roll));
            at += over * dot(at, over) * (flat_ - 1.0);
            float round_ = max(pixels * size, 0.8), r = length(at), lean = dot(at / max(r, 1e-3), side), wide = smoothstep(1.9, 3.4, round_);
            // Its outline and its ring are never sharper than a pixel: a dot stays round and a ring unbroken.
            float seen_ = 1.0 - smoothstep(1.0 - 0.9 / round_, 1.0 + 0.3 / round_, r), ring = exp(-pow((r - 1.0 + 0.8 / round_) * round_ / 0.75, 2.0));
            float arc = ring * (0.10 + 1.6 * pow(0.5 + 0.5 * lean, 6.0) + 0.40 * pow(0.5 - 0.5 * lean, 9.0));
            float spark = 0.9 * exp(-dot(at - side * 0.50, at - side * 0.50) * 26.0);
            float shone = mix((0.24 + 2.6 * own_ * own_) * exp(-2.6 * r * r), seen_ * (arc + spark) * (0.35 + 0.9 * own_), wide);
            vec3 tiny = mix(uShaftColour, vec3(1.0), 0.78 * glassPale(uShaftColour)) * shone * (0.35 + 1.0 * glassLight);
            float clear_ = smoothstep(0.0, 0.5, uAtmosphere), own = clamp(0.02 * seen_ + shone * 0.85, 0.0, 1.0);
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
BUBBLE_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                   + BUBBLE_FRAGMENT_BODY)
NEAR_FRAGMENT = ("#version 460 core\n#define NEAR_LAYER\n" + SCENE_DEFOCUS_GLSL
                 + "uniform float uNearCoc;\nuniform float uFocus;\nuniform float uAperture;\nuniform float uNearGain;\n" + BUBBLE_FRAGMENT_BODY)

CLUSTER_VERTEX = "#version 460 core\n" + FRAMED_CAMERA_GLSL + """
layout(location=0) in vec4 aS0;
layout(location=1) in vec4 aS1;
layout(location=2) in vec4 aS2;
layout(location=3) in vec4 aInfo;     // count, blend, seed, unused
layout(location=4) in vec3 aAlphas;   // lifetime opacity for each union member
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
    vAlphas = aAlphas;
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
            vec2 lens = ebLens(vSpheres[i], uProjection, uFrameSize,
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
                    + SHADE_GLSL + """
in vec3 vView;
flat in vec4 vSpheres[3];
flat in vec4 vBound;
flat in vec4 vInfo;
flat in vec3 vAlphas;
flat in float vLensCircle;
void main() {
    vec2 ndc = uvToNdc(fragUv(uFrameSize)) - uLensShift;
    vec3 ray = framedRayDirection(ndc, uTan);
    vec3 rayOrigin = framedRayOrigin(ndc, uTan);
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
#ifdef EB_CLEAR_GLASS
    glassStandsAt(vBound.xyz, vInfo.z);
    glassSoft = min(0.5 * vLensCircle, 0.3 * localPixels);
#endif
    vec4 shaded = shadeBubble(rayOrigin, ray, tangent, localPixels, 0.0, rayOrigin + point);
#ifdef EB_CLEAR_GLASS
    shaded.rgb = mix(glassHaze(shaded.rgb, point), shaded.rgb, glassVeiled);
#endif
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
CLUSTER_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                    + CLUSTER_FRAGMENT_BODY)
NEAR_CLUSTER_FRAGMENT = ("#version 460 core\n#define NEAR_LAYER\n" + SCENE_DEFOCUS_GLSL
                         + "uniform float uNearCoc;\nuniform float uFocus;\nuniform float uAperture;\nuniform float uNearGain;\n"
                         + CLUSTER_FRAGMENT_BODY)

PARTICLE_VERTEX = "#version 460 core\n" + FRAMED_CAMERA_GLSL + """
layout(location=0) in vec4 aPoint;   // fixed world position, world radius
layout(location=1) in vec4 aLook;    // brightness, warm (lit in the light's colour) or neutral, seed, unused
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform bool uRowMajor;
uniform mat4 uProjection;
uniform float uPixel;                // view units per pixel at unit distance
uniform vec3 uSunBelow;
uniform vec3 uLightSource;
uniform float uPositionalLight;
uniform float uLightStrength;
uniform float uParticleLighting; // 1: scattering particle, 0: CPU-lit glint proxy
uniform vec3 uLightColour;
uniform vec3 uSpeckWarm;
uniform vec3 uWater;
uniform float uSpecks;
uniform float uParticleRadiusShare; // display contraction; retain authored subpixel light energy
out vec2 vCorner;
flat out vec3 vColour;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    mat3 toView = uRowMajor ? transpose(uWorldToView) : uWorldToView;
    vec3 c = toView * (aPoint.xyz - uEye);
    float depth = -c.z;
    float drawn = max(aPoint.w * uParticleRadiusShare, uPixel * framedPixelDepth(depth) * 0.75);
    float energy = min((aPoint.w * aPoint.w) / (drawn * drawn), 1.0);
    vec3 lightDirection = uSunBelow;
    if (uPositionalLight > 0.5) {
        vec3 delta = uLightSource - aPoint.xyz;
        lightDirection = delta / max(length(delta), 1e-6);
    }
    vec3 sight = normalize(aPoint.xyz - uEye);
    float phase = 0.3 + 2.2 * pow(max(dot(sight, lightDirection), 0.0), 4.0)
                            * mix(1.0, uLightStrength, uParticleLighting);
    vec3 tint = aLook.y > 0.5 ? uSpeckWarm : mix(uWater * 6.0, vec3(0.75, 0.82, 0.86), 0.5);
    vColour = tint * aLook.x * phase * energy * uSpecks;
    vCorner = corner;
    // A speck left out (radius 0) draws no quad (its zero light would still be blended over the water).
    gl_Position = depth > 0.05 && aPoint.w > 0.0 ? uProjection * vec4(c + vec3(corner * drawn * 2.0, 0.0), 1.0)
                                                 : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
PARTICLE_FRAGMENT = """#version 460 core
layout(location=0) out vec4 FragColor;
layout(location=1) out vec4 Emission;
in vec2 vCorner;
flat in vec3 vColour;
uniform float uSpeckBloom;
uniform float uParticleActivity; // logical quiet release; light proxies explicitly use 1
void main() {
    float g = exp(-dot(vCorner, vCorner) * 8.0);
    FragColor = vec4(vColour * g * 2.6, 0.0);
    // The embers' own light also feeds the bloom: a smoky glow exactly where they gather (mock 6), never a separate
    // cloud that misses them.
    vec3 glow = max(vColour * g - 1.0, 0.0) * 0.3 + vColour * g * uSpeckBloom;
    glow *= uParticleActivity;
    Emission = vec4(glow, dot(glow, vec3(0.2126, 0.7152, 0.0722)));
}
"""


_SCENE_INLET_GLSL = f"const float SCENE_CYCLE_FLOOR = {SCENE_CYCLE_FLOOR:.1f};\n" + """
// Shared physical inlet geometry for SCENE. The same weighted upstream
// face law is used by the CPU bubble sampler. Camera-independent and bounded.
// The length a SCENE population cycles over (material_paths.scene_cycles): its track, never under the floor.
float sceneCycle(float span) { return max(span, SCENE_CYCLE_FLOOR); }
vec4 sceneInlet(float faceSeed, vec2 uv, vec3 direction, vec3 centre, vec3 halfExt, vec3 faceWeights) {
    vec3 d = normalize(direction);
    // Weights already resolved once by the authored CPU world authority.
    vec3 area = faceWeights;
    float choice = faceSeed * max(0.000001, area.x + area.y + area.z);
    int axis = choice < area.x ? 0 : (choice < area.x + area.y ? 1 : 2);
    // Two independent coordinates span whichever physical face was chosen.
    // The former construction derived Z from a blend of UV.x/UV.y, even for
    // the floor face, correlating its transverse coordinates and concentrating
    // rendered cohorts despite whole-face CPU admission.
    vec3 p = centre;
    if (axis == 0) {
        p.x -= sign(d.x) * halfExt.x;
        p.y += (uv.x * 2.0 - 1.0) * halfExt.y;
        p.z += (uv.y * 2.0 - 1.0) * halfExt.z;
    } else if (axis == 1) {
        p.x += (uv.x * 2.0 - 1.0) * halfExt.x;
        p.y -= sign(d.y) * halfExt.y;
        p.z += (uv.y * 2.0 - 1.0) * halfExt.z;
    } else {
        p.x += (uv.x * 2.0 - 1.0) * halfExt.x;
        p.y += (uv.y * 2.0 - 1.0) * halfExt.y;
        p.z -= sign(d.z) * halfExt.z;
    }
    vec3 toFar = centre + halfExt;
    vec3 toNear = centre - halfExt;
    float distanceOut = 1e10;
    for (int k = 0; k < 3; ++k) {
        if (d[k] > 1e-6) distanceOut = min(distanceOut, (toFar[k] - p[k]) / d[k]);
        else if (d[k] < -1e-6) distanceOut = min(distanceOut, (toNear[k] - p[k]) / d[k]);
    }
    return vec4(p, max(0.001, distanceOut));
}

// SCENE fades describe physical entry/exit and an actor crossing a wall. A
// percentage of the whole tank used to erase a wide, otherwise valid lateral
// interior slab. The small footprint owns these distances, not the camera.
// Drift can carry a mote sideways out of the tank, where scenePathFade's hard wall (two radii) would cut it off
// mid-air. Fade it instead, over a band, as drift carries it toward a wall. The band is shifted so the undrifted
// place always has full opacity: an undrifted mote (or one drifted inward) looks exactly as before, a path deep inside
// fades over the whole band, and a path that already hugs a face dims only by how far drift moved it out.
const float DRIFT_WALL_BAND = 0.06;  // share of the tank's smallest half-extent (~0.5 world unit)
float driftWallFade(vec3 drifted, vec3 base, vec3 centre, vec3 halfExt) {
    vec3 insideDrifted = halfExt - abs(drifted - centre), insideBase = halfExt - abs(base - centre);
    float clearance = min(insideDrifted.x, min(insideDrifted.y, insideDrifted.z));
    float baseClearance = min(insideBase.x, min(insideBase.y, insideBase.z));
    if (clearance >= baseClearance) return 1.0;
    float band = DRIFT_WALL_BAND * min(halfExt.x, min(halfExt.y, halfExt.z));
    return smoothstep(0.0, band, clearance + max(0.0, band - baseClearance));
}
float scenePathFade(vec3 p, vec3 centre, vec3 halfExt, float travelled, float span, float radius) {
    vec3 inside = halfExt - abs(p - centre);
    float clearance = min(inside.x, min(inside.y, inside.z));
    float wall = smoothstep(0.0, max(2.0 * radius, 1e-5), clearance);
    float width = min(0.25 * span, max(4.0 * radius, 1e-4));
    return wall * smoothstep(0.0, width, travelled)
                * (1.0 - smoothstep(span - width, span, travelled));
}
"""

# The procedural small bubbles' vertex stage: the bubble vertex stage with its per-instance attributes generated.
# Wake trails (the goals' tendrils): behind a bubble the water it has disturbed streams off in a gentle curl, a dense
# stream of microbubbles inside a faint, soft veil of lit water. One shared path per stable wake emitter (the fizz's
# records; retiring emitters dissolve theirs), swaying with the simulation's motion phase. The veil (TRAIL_*) and the
# fizz beads (_BEAD_GLSL) both follow it, so the beads flow inside their veil. Each path is the water the bubble has
# passed through (the simulation's WakePath: sampled history, dragged after the bubble a moment, then drifting with the
# water), so the trail shows where the bubble went and the music steers only the bubble.
TRAIL_FADE = 0.26   # where a trail (its sheet and its beads) begins to thin, as a share of its length
_WAKE_PATH_GLSL = """
layout(std430, binding = 7) readonly buffer EbWakes { float ebWake[]; };    // see core.constants WAKE_STRIDE
const int WAKE_STRIDE = """ + str(WAKE_STRIDE) + """;
const int WAKE_PATH = """ + str(WAKE_PATH) + """;
const int WAKE_POINTS = """ + str(WAKE_POINTS) + """;
const int WAKE_SPACING = """ + str(WAKE_SPACING) + """;
const int WAKE_COUNT = """ + str(WAKE_COUNT) + """;
const int WAKE_WATER = """ + str(WAKE_WATER) + """;
const int WAKE_LEAD = """ + str(WAKE_LEAD) + """;
const int WAKE_RADIUS = """ + str(WAKE_RADIUS) + """;
uniform float uTrails;        // Wake Trails: 0 none .. 1 most bubbles trail a veil
uniform float uTrailTime;     // the simulation's motion phase: the veil's inner light drifts with the water
const float TRAIL_FADE = """ + str(TRAIL_FADE) + """;
float trailHash(float x) { return fract(sin(x * 12.9898) * 43758.5453); }
// The trail's chain: the bubble itself (k = 0), then the water it passed through, newest first.
vec3 wakePoint(int owner, int k) {
    int at = k <= 0 ? owner * WAKE_STRIDE : owner * WAKE_STRIDE + WAKE_PATH + 3 * (min(k, WAKE_POINTS) - 1);
    return vec3(ebWake[at], ebWake[at + 1], ebWake[at + 2]);
}
// Centripetal Catmull-Rom (knots by the square root of each segment's length): it never loops or overshoots where
// neighbouring segments differ greatly in length, as the bubble's own segment does just after it lays a new point
// (a uniform curve looped there in 3.2% of sampled roots, swinging the trail's root off its bubble).
vec3 wakeSpline(vec3 p0, vec3 p1, vec3 p2, vec3 p3, float u) {
    float t1 = sqrt(max(distance(p0, p1), 1e-6));
    float t2 = t1 + sqrt(max(distance(p1, p2), 1e-6));
    float t3 = t2 + sqrt(max(distance(p2, p3), 1e-6));
    float t = mix(t1, t2, u);
    vec3 a1 = mix(p0, p1, t / t1);
    vec3 a2 = mix(p1, p2, (t - t1) / (t2 - t1));
    vec3 a3 = mix(p2, p3, (t - t2) / (t3 - t2));
    vec3 b1 = mix(a1, a2, t / t2);
    vec3 b2 = mix(a2, a3, (t - t1) / (t3 - t1));
    return mix(b1, b2, (t - t1) / (t2 - t1));
}
float wakeField(int owner, int field) { return ebWake[owner * WAKE_STRIDE + field]; }
// How far the trail reaches behind its bubble, in spacings (its water so far, never more than its points span).
float trailReach(int owner) {
    return clamp(wakeField(owner, WAKE_LEAD) + wakeField(owner, WAKE_COUNT) - 1.0, 0.0, float(WAKE_POINTS - 1));
}
// The water c spacings behind the bubble, on the spline through the chain. Placed by water, never by a share of the
// chain's segments: the bubble's own segment grows as it moves and empties when it lays a point, and anything placed
// by segment slid with the bubble and jumped back at every new point (the beads' teleport, the root's snap).
vec3 trailWater(int owner, float c) {
    float lead = wakeField(owner, WAKE_LEAD);
    // The trail ends between points while its oldest water ages out (a fractional count): the path holds that end.
    int last = max(int(ceil(wakeField(owner, WAKE_COUNT) - 1e-4)), 1);
    float f = c <= lead ? c / max(lead, 1e-4) : 1.0 + (c - lead);   // 0 the bubble, k its k-th point
    f = clamp(f, 0.0, float(last));
    int i = min(int(floor(f)), last - 1);
    float t = f - float(i);
    vec3 p1 = wakePoint(owner, i), p2 = wakePoint(owner, i + 1);
    // Before the bubble's own segment the curve's neighbour is the bubble itself (p0 = p1), never a mirrored
    // phantom: when the bubble lays its next point it lays it where it is, and that same water's segment then has
    // the bubble as its neighbour, coincident with its newest point. A mirrored phantom (2 p1 - p2) bent that water
    // differently from the curve it became, and every bead in it jumped (0.22 of its bubble's radius) at each new
    // point: the idle wake teleport.
    vec3 p0 = i > 0 ? wakePoint(owner, i - 1) : p1;
    vec3 p3 = i + 2 <= last ? wakePoint(owner, i + 2) : 2.0 * p2 - p1;
    return wakeSpline(p0, p1, p2, p3, t);
}
"""
from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAIN_FADE_BAND, PATH_NODES
_DRIFT_PATH_GLSL = """
layout(std430, binding=6) readonly buffer EbMaterialDrift { vec4 ebMaterialDrift[]; };
uniform int uChainDriftEnabled;
uniform int uSnowDriftOffset;
uniform int uSpeckDriftOffset;
// 0: the drift layer as integrated. Above 0: how far a layer whose history cannot advance in this context has faded
// out (fade, never vanish): its contribution scales by 1 - uDriftFadeOut and the clouds travel on the procedural
// progress it converges to (the integrated one with no phase offset), not on the held one, which no longer moves.
uniform float uDriftFadeOut;
float chainMaterialPhase(int chain) {
    return uChainDriftEnabled == 0 ? 0.0 : ebMaterialDrift[chain*PATH_NODE_COUNT+1].w * (1.0 - uDriftFadeOut);
}
vec3 chainDisplacement(int chain, float progress) {
    if(uChainDriftEnabled==0)return vec3(0.0);
    int base=chain*PATH_NODE_COUNT;
    float at=clamp((progress-ebMaterialDrift[base].w)*float(PATH_NODE_COUNT-3)+1.0,0.0,float(PATH_NODE_COUNT-1));
    int low=int(floor(at));
    return (1.0 - uDriftFadeOut)
         * mix(ebMaterialDrift[base+low].xyz,ebMaterialDrift[base+min(low+1,PATH_NODE_COUNT-1)].xyz,fract(at));
}
vec4 cloudMaterial(int encoded,int ident) {
    if (encoded==0) return vec4(0.0);
    vec4 material = ebMaterialDrift[encoded-1+ident];
    return uDriftFadeOut > 0.0 ? vec4(material.xyz * (1.0 - uDriftFadeOut), 0.0) : material;
}
// A cloud mote's progress along its path: the integrated one, or ``procedural`` without drift or while it fades out.
float cloudProgress(int encoded, vec4 material, float procedural) {
    return encoded==0 || uDriftFadeOut > 0.0 ? procedural : fract(material.w);
}
""".replace('PATH_NODE_COUNT',str(PATH_NODES))
_BEAD_GLSL = _DRIFT_PATH_GLSL + _WAKE_PATH_GLSL + f"const float CHAIN_FADE_BAND = {CHAIN_FADE_BAND:.1f};\n" + """// GPU procedural populations in the simulation's fixed physical world.
uniform vec3 uWorldCenter;
uniform vec3 uWorldHalf;
uniform vec3 uStreamWorld;
uniform vec3 uStreamAcross;
uniform vec3 uStreamDepth;
uniform vec3 uStreamSource; // same authored physical source as ordinary bubbles/specks
uniform vec3 uStreamEnd;    // same authored destination, no interior spawn origin
uniform float uBeadTravel;     // integrated physical world travel
uniform int uBeadsPerChain;
uniform int uBeadCount;        // chains x beads; instances past it are marine snow
uniform float uBeadSize;       // bead size scale
uniform float uBeadScatter;    // 0 single-file chains .. 1 loose plumes widening as they rise
uniform float uStreamWander;   // Stream Wander: how far moving water carries a chain off its line (0: none)
uniform float uLaneCount;      // how many lanes there are
uniform float uStreamLanes;    // 0 chains wherever their inlet falls .. 1 gathered into a few lanes near the stream's axis
uniform float uParticleSpread; // free chains and snow only: 1.0 original physical width
uniform int uSceneEmission; // SCENE uses whole upstream faces; BEAM remains identical
uniform vec3 uSceneFaces;    // physically valid face areas selected by Source
uniform float uChainFill;       // continuous (possibly fractional) number of visible chains
uniform float uChainActivity;   // all free chains fade together at rest; never affects attached wakes/snow
uniform float uSnowFill;        // continuous snow allocation; last mote fades at the boundary
uniform float uFizzFill;        // continuous allocation per stable wake, before ceil to integer stride
uniform float uTrailFizz;       // the bead stream inside a wake trail's veil (Wake Trails), independent of Particles
uniform float uSnowDrift;      // how far snow has drifted along the stream (view units)
uniform int uSnowCount;        // instances past chains and snow are fizz: uFizzPer behind each stable wake emitter
uniform int uFizzPer;
uniform int uWakeCount;
vec4 aSphere;
float aLensRadius;
vec2 aExtra;
uint beadHash(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
float beadRandom(int index, uint salt) {
    return float(beadHash(uint(index) * 0x9e3779b9u ^ salt * 0x85ebca6bu) & 0xffffffu) / 16777215.0;
}
void beadInstance() {
    vec3 path = uStreamEnd - uStreamSource;
    float pathLength = length(path);
    // A zero path is only for isolated legacy GPU diagnostics that do not set
    // the new uniforms. Production always supplies two distinct authored nodes.
    bool pathEnabled = pathLength > 0.001;
    vec3 along = pathEnabled ? path / pathLength : normalize(uStreamWorld);
    vec3 across = uStreamAcross;
    vec3 depthAxis = uStreamDepth;
    if (gl_InstanceID < uBeadCount) {
        int chain = gl_InstanceID / uBeadsPerChain;
        int k = gl_InstanceID - chain * uBeadsPerChain;
        vec3 centre = uWorldCenter + uWorldHalf * (vec3(beadRandom(chain, 1u), beadRandom(chain, 2u),
                                                                     beadRandom(chain, 3u)) * 2.0 - 1.0);
        float scale = 1.0;
        vec4 sceneEntry = sceneInlet(beadRandom(chain, 31u),
                                     vec2(beadRandom(chain, 32u), beadRandom(chain, 33u)),
                                     along, uWorldCenter, uWorldHalf, uSceneFaces);
        float span = uSceneEmission == 1 ? sceneEntry.w
                   : (pathEnabled ? pathLength : 2.0 * length(uWorldHalf));
        float cycle = uSceneEmission == 1 ? sceneCycle(span) : span;   // N5.6: never wrapped within a frame
        float slot = (float(k) + 0.6 * beadRandom(chain * 977 + k, 4u)) / float(uBeadsPerChain);
#ifdef EB_CLEAR_GLASS
        slot += uStreamWander * 0.045 * sin(18.8495559 * slot + 6.2832 * beadRandom(chain, 46u));      // bunched
#endif
        float progress = fract(slot + uBeadTravel * scale * mix(0.7, 1.3, beadRandom(chain, 5u)) / cycle
                               + chainMaterialPhase(chain));
        float s = progress * cycle;
        float phase = 6.2832 * beadRandom(chain, 6u);
        // The same free-chain shape, but travel now follows the authored finite Source -> End.
        float arc = sin(s / scale * 0.23 + phase + uBeadTravel * 0.025) * 0.09
                  + sin(s / scale * 0.45 + phase * 1.7) * 0.01;
        float pathWidth = min(uWorldHalf.x, uWorldHalf.z) * 0.28 * uParticleSpread;
        vec3 sourceLine = uSceneEmission == 1 ? sceneEntry.xyz + along * s
                        : (pathEnabled ? mix(uStreamSource, uStreamEnd, progress)
                                       : centre + along * (s - 0.5 * span));
        vec3 p = sourceLine
               + across * ((pathEnabled && uSceneEmission == 0) ? (beadRandom(chain, 1u) * 2.0 - 1.0) * pathWidth : 0.0)
               + depthAxis * ((pathEnabled && uSceneEmission == 0) ? (beadRandom(chain, 3u) * 2.0 - 1.0) * pathWidth : 0.0)
               + across * 1.15 * scale * (arc + (beadRandom(chain * 977 + k, 7u) - 0.5) * 0.035)
               + depthAxis * (beadRandom(chain * 977 + k, 8u) - 0.5) * 0.1 * scale;
        float laneFade = 1.0;
        if (uStreamLanes > 0.0) {
            // Stream Lanes (deep red ocean goal): the chains gather into a few lanes running along the stream near
            // its authored axis, so their beads read as dense chains in distinct lanes rather than scattered
            // glitter. Only the chain's line moves (across the stream); its own sway, jitter and plume stay.
            vec3 axisPoint = 0.5 * (uStreamSource + uStreamEnd);
            vec3 rel = sourceLine - axisPoint;
            rel -= along * dot(rel, along);
            vec3 side = normalize(across - along * dot(across, along));
            vec3 deep = cross(along, side);
            int lane = int(beadRandom(chain, 41u) * uLaneCount);
            float spread = min(uWorldHalf.x, min(uWorldHalf.y * 2.0, uWorldHalf.z)) * 0.5;
            vec3 laneAt = side * (beadRandom(lane, 42u) * 2.0 - 1.0) * spread
                        + deep * (beadRandom(lane, 43u) * 2.0 - 1.0) * spread * 0.6
                        + (side * (beadRandom(chain, 44u) - 0.5) + deep * (beadRandom(chain, 45u) - 0.5)) * 0.9;
            p += (laneAt - rel) * uStreamLanes;
            // A gathered chain may start inside the water rather than at a wall: it grows in and thins out over
            // a fifth of its run instead of the wall's few radii (fade, never pop).
            laneFade = mix(1.0, smoothstep(0.0, 0.2, progress) * (1.0 - smoothstep(0.8, 1.0, progress)), uStreamLanes);
        }
#ifdef EB_CLEAR_GLASS
        {
            // Long slow bends a whole lane shares, and a shorter one each chain adds.
            float lanePhase = 6.2832 * beadRandom(int(beadRandom(chain, 41u) * uLaneCount), 47u);
            vec2 bend = vec2(0.75 * sin(0.43 * s + lanePhase + 0.03 * uBeadTravel) + 0.16 * sin(1.30 * s + phase),
                             0.55 * cos(0.37 * s + 1.7 * lanePhase) + 0.14 * cos(1.10 * s + 1.3 * phase));
            p += uStreamWander * (across * bend.x + depthAxis * bend.y);
        }
#endif
        if (uBeadScatter > 0.0) {
            // A plume: each bead's own (Gaussian) place across and in depth, widening as the chain rises. Stable per
            // bead, so the plume flows rather than flickers.
            vec2 g = sqrt(-2.0 * log(max(beadRandom(chain * 977 + k, 25u), 1e-6)))
                   * vec2(cos(6.2832 * beadRandom(chain * 977 + k, 26u)), sin(6.2832 * beadRandom(chain * 977 + k, 26u)));
            float plume = uBeadScatter * 0.55 * scale * (0.2 + 0.8 * progress);
            p += across * g.x * plume + depthAxis * g.y * plume;
        }
        vec3 undrifted = p;
        p += chainDisplacement(chain, progress);
        // A whole-chain lifetime, independent for each stable seed; both population changes and
        // cycling cohorts fade in and out, not jump through integer chain draw-count changes.
        float life = fract(uBeadTravel * 0.035 + beadRandom(chain, 24u));
        float lifetimeFade = smoothstep(0.0, 0.18, life) * (1.0 - smoothstep(0.82, 1.0, life));
        // The population's edge fades across a band of chains (chain_opacity in extruded_bubble_material_paths).
        float band = clamp(2.0 * uChainFill, 1.0, CHAIN_FADE_BAND);
        vOpacity = clamp((uChainFill - (float(chain) + 0.5)) / band + 0.5, 0.0, 1.0) * lifetimeFade * uChainActivity;
        if (uStreamLanes > 0.0) vOpacity *= laneFade;
        float size = mix(0.014, 0.040, beadRandom(chain, 9u)) * uBeadSize;
        float px = size * pow(mix(0.3, 1.4, beadRandom(chain * 977 + k, 10u)), 1.5)
                 * (beadRandom(chain * 977 + k, 11u) > 0.94 ? 2.4 : 1.0);
#ifdef EB_CLEAR_GLASS
        px *= mix(1.0, 0.45 + 1.9 * pow(beadRandom(chain * 977 + k, 48u), 2.5), uStreamWander);    // few large
#endif
        if (uSceneEmission == 1) {
            vOpacity *= scenePathFade(p, uWorldCenter, uWorldHalf, s, span, px)
                      * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
        } else {
            float ends = smoothstep(0.0, 0.10, progress) * (1.0 - smoothstep(0.84, 1.0, progress));
            vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
            float boundary = 1.0 - smoothstep(0.9, 1.0, max(edge.x, max(edge.y, edge.z)));
            vOpacity *= ends * boundary;
        }
        aSphere = vec4(p, px);
        aExtra = vec2(beadRandom(chain * 977 + k, 12u), 3.0); // stable environment-lit micro-glass
        return;
    }
    if (gl_InstanceID >= uBeadCount + uSnowCount) {
        // Fizz: a wake of tiny bubbles streaming off behind each bubble (against the stream), widening as it falls
        // behind and flowing back along it with the water's travel.
        int f = gl_InstanceID - uBeadCount - uSnowCount;
        if (uFizzPer <= 0) { aSphere = vec4(0.0); aExtra = vec2(0.0); vOpacity = 0.0; return; }
        int owner = f / uFizzPer;
        int k = f - owner * uFizzPer;
        if (owner >= uWakeCount) { aSphere = vec4(0.0); aExtra = vec2(0.0); vOpacity = 0.0; return; }
        // Stable emitter records survive a parent popping, fusing, leaving or changing shell-array slot.
        vec3 centre = vec3(ebWake[owner * WAKE_STRIDE], ebWake[owner * WAKE_STRIDE + 1], ebWake[owner * WAKE_STRIDE + 2]);
        float r = ebWake[owner * WAKE_STRIDE + 3];
        int seed = int(uint(ebWake[owner * WAKE_STRIDE + 4]) * 131u + uint(k));
        float retirement = ebWake[owner * WAKE_STRIDE + 5]; // -1 live, 0..1 dissolving from front to back
        float sourceAlpha = ebWake[owner * WAKE_STRIDE + 6];
        float nominalRadius = ebWake[owner * WAKE_STRIDE + 7];
        vec3 view = uWorldToView * (centre - uEye);
        float pixels = r / (uPixel * framedPixelDepth(max(-view.z, 0.1)));
        // Larger bubbles shed a fuller wake; giants and specks none.
        float share = clamp((r - 0.08) / 0.5, 0.0, 1.0);
        float population = 1.0 - smoothstep(0.30 + 0.65 * share, 0.40 + 0.65 * share, beadRandom(seed, 18u));
        // Parent reaction moves the attachment point, not the whole trail's size/shape.
        float reach = nominalRadius * 9.0;
        float along_ = pow(fract(beadRandom(seed, 19u) + uBeadTravel * 0.05 / max(reach, 1e-3)), 0.7) * reach;
        float spread = nominalRadius * (0.15 + along_ / reach * 0.8);
        vec2 g = sqrt(-2.0 * log(max(beadRandom(seed, 20u), 1e-6))) * vec2(cos(6.2832 * beadRandom(seed, 21u)),
                                                                         sin(6.2832 * beadRandom(seed, 21u)));
        vec3 p = centre - along * (r + along_) + across * (g.x * spread + sin(along_ / nominalRadius) * nominalRadius * 0.3)
               + depthAxis * g.y * spread * 0.6;
        bool trailed = ebWake[owner * WAKE_STRIDE + 8] > 0.5;
        vec4 shape = vec4(trailed ? 1.0 : 0.0, 0.0, 0.0, 0.0);
        float trailEnds = 1.0;
        if (trailed) {
            // Inside its veil: microbubbles left in the water. Each stays where it was left (drifting only with the
            // water) while its bubble moves away; once the trail has left it behind, it is born again at the bubble.
            float span = float(WAKE_POINTS - 1);
            float water = wakeField(owner, WAKE_WATER);
            float c = fract(beadRandom(seed, 19u) + water / span) * span;      // spacings behind the bubble
            float reachNow = trailReach(owner);
            float st = c / span;
            along_ = st * reach;
            vec3 tangent = trailWater(owner, c + 0.2) - trailWater(owner, max(c - 0.2, 0.0));
            tangent = dot(tangent, tangent) > 1e-10 ? normalize(tangent) : vec3(0.0, -1.0, 0.0);
            // Its place across the veil: a stable random offset with the trail's own direction projected out, so it
            // turns with the trail continuously whatever way the trail points. A side axis crossed with a fixed
            // reference (z, blended to x) ran parallel to the tangent on a cone of directions and flipped every bead
            // across the trail in one frame (the idle wake teleport, worse behind big bubbles). 0.863 keeps the
            // spread's mean square of the old side/deep (1, 0.7) offsets.
            vec3 scatter = vec3(g, sqrt(-2.0 * log(max(beadRandom(seed, 29u), 1e-6)))
                                       * cos(6.2832 * beadRandom(seed, 30u)));
            vec3 offset = (scatter - tangent * dot(scatter, tangent)) * 0.863;
            float body = wakeField(owner, WAKE_RADIUS);
            p = trailWater(owner, c) + offset * mix(body * 0.45, nominalRadius * 0.12, sqrt(st));
            // Born at the bubble, gone where the trail ends (or before the trail has reached it).
            // Born at the bubble; thinning with the sheet down the trail (gone before the trail has reached it).
            trailEnds = smoothstep(0.0, 0.4, c) * (1.0 - smoothstep(TRAIL_FADE * reachNow, reachNow, c));
        }
        float size = nominalRadius * mix(0.04, 0.08, beadRandom(seed, 22u))
                   * uBeadSize * (1.0 - 0.5 * along_ / reach);
        // A trail's stream reads as glass beads (the goals' columns): larger, with a few larger still.
        if (shape.x > 0.5) size *= mix(1.6, 2.6, beadRandom(seed, 27u)) * (beadRandom(seed, 28u) > 0.9 ? 1.6 : 1.0);
        // Front = near the former source (along_/reach = 0). The dissolve walks down the remaining tail.
        float tail = along_ / reach;
        float ends = trailed ? trailEnds : smoothstep(0.0, 0.08, tail) * (1.0 - smoothstep(0.85, 1.0, tail));
        float headToTail = retirement < 0.0 ? 1.0
                         : smoothstep(retirement - 0.08, retirement + 0.12, tail);
        float fill = shape.x > 0.5 ? max(uFizzFill, uTrailFizz) : uFizzFill;
        // A trail's own stream is dense from the bubble back (the goals' bead columns), whoever its size.
        float streamed = shape.x > 0.5 ? max(population, 0.85) : population;
        vOpacity = sourceAlpha * ends * headToTail * streamed * clamp(fill - float(k), 0.0, 1.0);
        // Keep even the half-pixel raster footprint strictly below the fading parent's.
        // A tiny/transparent parent cannot acquire equal-sized beads during birth or retirement.
        float parentPixels = pixels;
        float beadPixels = max(size / (uPixel * framedPixelDepth(max(-(uWorldToView * (p - uEye)).z, 0.1))), 0.5);
        float parentGuard = smoothstep(1.05, 1.4, parentPixels / beadPixels);
        vOpacity *= parentGuard;
        if (size >= r) { size = 0.0; vOpacity = 0.0; }
        aSphere = vec4(p, size);
        aExtra = vec2(beadRandom(seed, 23u), 3.0); // micro-glass, same medium and lighting, stable sparkle
        return;
    }
    // Free marine snow: the same source/exit volume as bubbles, chains and
    // decorative specks. Stable seeds recycle ONLY through zero-opacity ends.
    // Attached fizz above deliberately remains sourced at its stable parent.
    int i = gl_InstanceID - uBeadCount;
    vOpacity = clamp(uSnowFill - float(i), 0.0, 1.0);
    vec3 seed = vec3(beadRandom(i, 13u), beadRandom(i, 14u), beadRandom(i, 15u));
    vec4 material=cloudMaterial(uSnowDriftOffset,i);
    vOpacity *= step(0.0,material.w); // actual recycled material starts invisibly at its inlet
    vec3 p;
    if (uSceneEmission == 1) {
        vec4 sceneEntry = sceneInlet(beadRandom(i, 34u), seed.xz, along, uWorldCenter, uWorldHalf, uSceneFaces);
        float cycle = sceneCycle(sceneEntry.w);
        float progress = cloudProgress(uSnowDriftOffset, material, fract(seed.y+uSnowDrift/cycle));
        p = sceneEntry.xyz + along * (progress * cycle);
        vec3 undrifted = p;
        p += material.xyz;
        vOpacity *= scenePathFade(p, uWorldCenter, uWorldHalf, progress * cycle, sceneEntry.w, 0.005)
                  * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
    } else if (pathEnabled) {
        float progress = cloudProgress(uSnowDriftOffset, material, fract(seed.y+uSnowDrift/pathLength));
        float width = min(uWorldHalf.x, uWorldHalf.z) * 0.46 * uParticleSpread;
        p = mix(uStreamSource, uStreamEnd, progress)
          + across * (seed.x * 2.0 - 1.0) * width
          + depthAxis * (seed.z * 2.0 - 1.0) * width;
        p += material.xyz;
        vOpacity *= smoothstep(0.0, 0.14, progress)
                  * (1.0 - smoothstep(0.82, 1.0, progress));
    } else {
        // Retains the original contract for old native bead diagnostic tests.
        vec3 at = fract(seed + along * uSnowDrift / (2.0 * uWorldHalf));
        p = uWorldCenter + (at * 2.0 - 1.0) * uWorldHalf;
    }
    if (uSceneEmission != 1) {
        vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
        vOpacity *= 1.0 - smoothstep(0.9, 1.0, max(edge.x, max(edge.y, edge.z)));
    }
    aSphere = vec4(p, 0.005);
    aLensRadius = aSphere.w;
    aExtra = vec2(beadRandom(i, 17u), 1.0);
}
"""
_ATTRIBUTES = """layout(location=0) in vec4 aSphere;   // world centre, radius
layout(location=1) in vec2 aExtra;    // seed, kind (0 bubble, 1 snow)
layout(location=2) in float aOpacity; // logical lifetime, independent of physical radius
layout(location=3) in float aLensRadius; // steady (nominal) radius for the lens: breathing never refocuses
"""
assert BUBBLE_VERTEX.count(_ATTRIBUTES) == 1 and BUBBLE_VERTEX.count("void main() {\n") == 1
_SPECK_GLSL = _DRIFT_PATH_GLSL + """// Particulate in the same fixed water domain, with seeded stream-aligned clouds.
uniform vec3 uStreamWorld;     // the stream's unit direction in the world
uniform vec3 uStreamAcross;
uniform vec3 uWorldCenter;
uniform vec3 uWorldHalf;
uniform float uWorldUnit;
uniform float uSpeckTravel;    // integrated physical travel at 30% of the bubble stream
uniform float uParticleSpread; // transverse width only; no change to music, lifetime or speed
uniform int uSceneEmission; // world-wide boundary inlet when SCENE
uniform vec3 uSceneFaces;    // physically valid face areas selected by Source
uniform vec3 uSpeckSource;       // world source of seeded particulate paths
uniform vec3 uSpeckEnd;          // world end and fade-out region
uniform float uWarmShare;      // share lit in the particle colour
uniform vec3 uClouds;          // cloud contrast, floor, glow
uniform float uBandFreq;
uniform float uBandGather;      // SCENE: 0 the bands vary the field's glow .. 1 they gather the specks themselves
uniform float uSpeckSize;
vec4 aPoint;
vec4 aLook;
uint speckHash(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
float speckRandom(int index, uint salt) {
    return float(speckHash(uint(index) * 0x9e3779b9u ^ salt * 0x85ebca6bu) & 0xffffffu) / 16777215.0;
}
vec2 speckGauss(int index, uint salt) {
    float r = sqrt(-2.0 * log(max(speckRandom(index, salt), 1e-7)));
    float a = 6.2831853 * speckRandom(index, salt + 1u);
    return r * vec2(cos(a), sin(a));
}
void speckInstance() {
    int i = gl_InstanceID;
    vec3 seed = vec3(speckRandom(i,1u),speckRandom(i,3u),speckRandom(i,5u));
    vec3 anchor = (seed * 2.0 - 1.0) * uWorldHalf;
    vec3 along = uStreamWorld;
    vec3 across = uStreamAcross;
    float a = dot(anchor, across) / uWorldUnit, b = dot(anchor, along) / uWorldUnit;
    float phase = a * uBandFreq + 1.4 * sin(b * 2.3 + a * 3.0) + 0.8 * sin(b * 5.1 - a * 7.0);
    float clouds = pow(clamp(0.5 + 0.5 * sin(phase), 0.0, 1.0), uClouds.x);
    // BEAM retains its authored, cloud-shaped particle bands. SCENE's whole-
    // face inlet must not turn into a few isolated patches merely because the
    // old BEAM cloud rejection mask drops whole instances. In SCENE the same
    // authored band variation modulates light, not spatial admission; a stable
    // deterministic threshold bounds speck work without camera-dependent births.
    float sceneKeep = clamp(uClouds.y + 0.45 * uClouds.z, 0.35, 0.9);
    // Band Gathering asks for exactly those patches: the diagonal bands with dark water between them (lab, sixth
    // mock), gathering the specks into the clouds as BEAM does.
    bool kept = speckRandom(i, 6u) < (uSceneEmission == 1 ? mix(sceneKeep, uClouds.y + 0.88 * clouds, uBandGather)
                                                         : uClouds.y + 0.88 * clouds);
    // Along the exact Stream Source -> End path. Cohorts recycle *after* fading
    // at End and *before* fading in at Source, avoiding static midpoint debris.
    vec3 path = uSpeckEnd - uSpeckSource;
    float lengthPath = max(length(path), 0.001);
    vec3 pathDir = path / lengthPath;
    vec3 side = normalize(abs(pathDir.y) < 0.9 ? cross(pathDir, vec3(0.0, 1.0, 0.0))
                                                   : cross(pathDir, vec3(0.0, 0.0, 1.0)));
    vec3 depthAxis = normalize(cross(pathDir, side));
    vec4 sceneEntry = sceneInlet(speckRandom(i, 23u), seed.xz, pathDir,
                                  uWorldCenter, uWorldHalf, uSceneFaces);
    vec4 material=cloudMaterial(uSpeckDriftOffset,i);
    float cycle = uSceneEmission == 1 ? sceneCycle(sceneEntry.w) : lengthPath;
    float progress = cloudProgress(uSpeckDriftOffset, material, fract(seed.y+uSpeckTravel/cycle));
    float sideWidth = min(uWorldHalf.x, uWorldHalf.z) * 0.52 * uParticleSpread;
    vec3 p = uSceneEmission == 1 ? sceneEntry.xyz + pathDir * (progress * cycle)
             : mix(uSpeckSource, uSpeckEnd, progress)
               + side * (seed.x * 2.0 - 1.0) * sideWidth
               + depthAxis * (seed.z * 2.0 - 1.0) * sideWidth;
    vec3 undrifted = p;
    p += material.xyz;
    float radius = pow(mix(0.25, 1.1, speckRandom(i, 8u)), 1.3) * 0.025 * uSpeckSize;
    float ends;
    if (uSceneEmission == 1) {
        ends = scenePathFade(p, uWorldCenter, uWorldHalf, progress * cycle, sceneEntry.w,
                             radius * uParticleRadiusShare)
             * driftWallFade(p, undrifted, uWorldCenter, uWorldHalf);
    } else {
        vec3 edge = abs((p - uWorldCenter) / uWorldHalf);
        float boundsFade = 1.0 - smoothstep(0.88, 1.0, max(edge.x, max(edge.y,edge.z)));
        ends = smoothstep(0.00, 0.12, progress)
             * (1.0 - smoothstep(0.82, 1.0, progress)) * boundsFade;
    }
    float cloudLight = uSceneEmission == 1 ?
        (0.35 + uClouds.z * (0.45 + 0.55 * clouds)) : (0.35 + uClouds.z * clouds);
    float bright = exp(0.7 * speckGauss(i, 9u).x) * cloudLight * ends * step(0.0,material.w);
    aPoint = vec4(p, kept ? radius : 0.0);
    aLook = vec4(kept ? bright : 0.0, speckRandom(i, 11u) < uWarmShare ? 1.0 : 0.0, speckRandom(i, 12u), 0.0);
}
"""
_SPECK_ATTRIBUTES = """layout(location=0) in vec4 aPoint;   // fixed world position, world radius
layout(location=1) in vec4 aLook;    // brightness, warm (lit in the light's colour) or neutral, seed, unused
"""
assert PARTICLE_VERTEX.count(_SPECK_ATTRIBUTES) == 1 and PARTICLE_VERTEX.count("void main() {\n") == 1
# The procedural particulate's vertex stage: the particle vertex stage with its per-instance attributes generated.
SPECK_VERTEX = (PARTICLE_VERTEX.replace(_SPECK_ATTRIBUTES, "")
                .replace("void main() {\n", _SCENE_INLET_GLSL + _SPECK_GLSL + "void main() {\n    speckInstance();\n"))
BEAD_VERTEX = (BUBBLE_VERTEX.replace(_ATTRIBUTES, "")
               .replace("void main() {\n    vOpacity = aOpacity;\n",
               _SCENE_INLET_GLSL + _BEAD_GLSL + "void main() {\n    vOpacity = 1.0;\n    beadInstance();\n"))

TRAIL_SEGMENTS = 40
TRAIL_VERTEX = "#version 460 core\n" + FRAMED_CAMERA_GLSL + """
uniform mat3 uWorldToView;
uniform vec3 uEye;
uniform mat4 uProjection;
uniform float uPixel;         // view units per pixel at unit distance
uniform float uFocus;         // the bubbles' near defocus (shared): a blurred bubble trails a blurred wake
uniform float uAperture;
uniform float uNearCoc;
uniform float uNearMax;
""" + SCENE3D_SPHERES_VERTEX_GLSL + _WAKE_PATH_GLSL + """
const int SEGMENTS = """ + str(TRAIL_SEGMENTS) + """;
out vec2 vAcross;             // across the veil (-1..1), along it (0 at the bubble .. 1)
out float vDepth;
out float vWidthPx;           // the veil's half-width on screen here
out float vAlong;             // place in the water along the trail, in its bubble's radii (the strands stay put)
flat out float vBlur;         // its bubble's near-defocus circle (pixels)
out float vUnder;             // distance below the bubble's centre, in its radii (inside the bubble below 1)
out float vHalf;              // the sheet's half-width here, in its bubble's radii
flat out float vStrength;
flat out float vShapeSeed;
void main() {
    int owner = gl_InstanceID, base = owner * WAKE_STRIDE;
    float r = ebWake[base + 3], retirement = ebWake[base + 5], alpha = ebWake[base + 6], nominal = ebWake[base + 7];
    float trailed = ebWake[base + 8], spacing = wakeField(owner, WAKE_SPACING);
    float reachNow = trailReach(owner), trailLength = reachNow * spacing;
    float seed = trailHash(ebWake[base + 4] * 0.618034 + 0.17);
    float fade = retirement < 0.0 ? 1.0 : 1.0 - retirement;
    // A newborn trail grows out of its bubble as the bubble moves away (never popping in at full length).
    vStrength = trailed * alpha * fade * (0.7 + 0.3 * trailHash(seed * 7.1)) * min(1.0, uTrails * 1.5)
              * smoothstep(0.0, 2.0 * nominal, trailLength);
    vec3 bubble = uWorldToView * (vec3(ebWake[base], ebWake[base + 1], ebWake[base + 2]) - uEye);
    vBlur = min(sceneNearCircle(-bubble.z - r, uFocus, uAperture, uNearCoc), uNearMax);
    vShapeSeed = seed;
    int i = gl_VertexID >> 1;
    float sideSign = (gl_VertexID & 1) == 0 ? -1.0 : 1.0;
    float s = float(i) / float(SEGMENTS);
    float c = s * reachNow;                                         // spacings behind the bubble
    float dc = max(0.02 * reachNow, 0.05);
    vec3 here = uWorldToView * (trailWater(owner, c) - uEye);
    vec3 next = uWorldToView * (trailWater(owner, min(c + dc, reachNow)) - uEye);
    vec3 previous = uWorldToView * (trailWater(owner, max(c - dc, 0.0)) - uEye);
    vec3 tangent = next - previous;
    tangent = dot(tangent, tangent) > 1e-12 ? normalize(tangent) : vec3(0.0, -1.0, 0.0);
    vec3 across = normalize(cross(tangent, normalize(-here)));
    // A sheet of disturbed water hanging from the bubble: its edges leave the bubble's widest point (its full width,
    // at its centre plane) and curve inward under it, then run on as a long, slowly narrowing sheet.
    float d = c * spacing / max(r, 1e-4);                           // distance down, in bubble radii (real)
    // At the bubble the edges meet its true outline: a sphere's perspective silhouette is wider than a sheet through
    // its centre by 1 / sqrt(1 - (r / D)^2) (a visible pixel gap on nearer bubbles otherwise).
    vec3 bubble_ = uWorldToView * (vec3(ebWake[base], ebWake[base + 1], ebWake[base + 2]) - uEye);
    float outline = inversesqrt(max(1.0 - r * r / max(dot(bubble_, bubble_), 1e-6), 0.05));
    // The root follows the bubble as it swells with the music; the body its size followed slowly.
    float body = mix(r, wakeField(owner, WAKE_RADIUS), smoothstep(0.5, 2.0, d));
    float width = body * (0.72 + 0.28 * exp(-0.6 * d * d)) * (1.0 - 0.45 * pow(s, 1.6))
                * mix(outline, 1.0, smoothstep(0.0, 1.5, d)) + nominal * 0.05 * smoothstep(0.0, 1.0, d);
    vUnder = d;
    vHalf = width / max(r, 1e-4);
    vWidthPx = width / (uPixel * framedPixelDepth(max(-here.z, 0.1)));
    vAcross = vec2(sideSign, s);
    vAlong = (wakeField(owner, WAKE_WATER) - c) * spacing / max(nominal, 1e-3);   // fixed in the water
    vDepth = -here.z;
    gl_Position = vStrength > 0.0 && here.z < -0.05
                ? uProjection * vec4(here + across * sideSign * width, 1.0) : vec4(2.0, 2.0, 2.0, 1.0);
}
"""
TRAIL_FRAGMENT = ("#version 460 core\n" + SCENE_OIT_GLSL + "layout(location=2) out vec4 Emission;\n"
                  + SCENE3D_SPHERES_GLSL + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + COMMON
                  + SRPSS_CONVENTIONS_FRAGMENT_GLSL + """
uniform sampler2D uBackground;
uniform vec2 uTargetSize;
uniform float uTrailTime;
const float TRAIL_FADE = """ + str(TRAIL_FADE) + """;
in vec2 vAcross;
in float vDepth;
in float vWidthPx;
in float vAlong;
flat in float vBlur;
in float vUnder;
in float vHalf;
flat in float vStrength;
flat in float vShapeSeed;
void main() {
    // Interpolation overshoots the strip's ends by a hair: clamp before any pow (a negative base drew black pixels).
    float s = clamp(vAcross.y, 0.0, 1.0);
    float x = clamp(vAcross.x, -1.0, 1.0);
    float pixel = clamp(1.0 / max(vWidthPx, 1e-3), 1e-3, 1.0);       // one screen pixel, across the sheet
    float blur = clamp(vBlur / max(vWidthPx, 1e-3), 0.0, 1.0);         // its bubble's defocus, across the sheet
    float sharp = 1.0 / (1.0 + 0.5 * vBlur);                          // fine detail a defocused wake keeps
    // Whole from the bubble, thinning away toward the tail.
    // Thinning gently from under a third of the way down, over the whole rest of its length.
    float fade = smoothstep(0.0, 0.02, s) * (1.0 - smoothstep(TRAIL_FADE, 1.0, s));
    // A sheet of clear disturbed water with real edges: it ends crisply (antialiased to a pixel), never a blur.
    float body = 1.0 - smoothstep(1.0 - 1.5 * pixel - blur, 1.0, abs(x));
    // Its two walls, seen edge-on, catch the light as fine bright rims (the goals' glassy outlines).
    float rimWidth = max(1.4 * pixel + blur, 0.05);
    float rim = exp(-pow((1.0 - abs(x)) / rimWidth, 2.0)) * body * mix(1.0, sharp, 0.7);
    // Inside, the light the water focuses runs down it in fine strands (the caustic web drawn out along the flow):
    // they meander, fan apart down the trail, and come and go as the water carries them.
    vec2 q = vec2(x * (1.6 + 1.2 * s) + vShapeSeed * 9.0, vAlong * 0.16);
    float web = waterCaustics(vec2(q.x * 2.2, q.y), uTrailTime * 0.12 + vShapeSeed * 5.0);
    float strands = pow(web, 5.0) * body * sharp;
    float fine = 0.0;
    vec2 strand, strandWidth;
    strand.x = (x * (1.0 + 0.8 * s) + (skyNoise2(vec2(vAlong * 0.18, vShapeSeed * 17.0), 191u) - 0.5)) * 2.5
               + vShapeSeed * 5.0;
    strand.y = (x * (1.0 + 0.8 * s) + (skyNoise2(vec2(vAlong * 0.18 + 7.1, vShapeSeed * 17.0 + 3.0), 191u) - 0.5))
               * 4.5 + vShapeSeed * 5.0 + 0.37;
    strandWidth = fwidth(strand);
    for (int k = 0; k < 2; ++k) {
        float u = strand[k];
        float line = 1.0 - smoothstep(0.0, 1.3, abs(fract(u) - 0.5) / max(strandWidth[k], 1e-4));
        float presence = smoothstep(0.4, 0.8, skyNoise2(vec2(vAlong * 0.12,
                                                             floor(u) * 3.7 + vShapeSeed * 11.0 + float(k) * 19.0), 197u));
        // Every strand runs unbroken out of the bubble's underside, coming and going only farther down.
        presence = mix(1.0, presence, smoothstep(1.2, 3.0, vUnder));
        fine += line * presence * (0.6 - 0.2 * float(k));
    }
    fine *= body * smoothstep(0.85, 0.55, abs(x)) * sharp;
    // Narrower than a few pixels it is one fine thread: keep its rim, lose the inside.
    float resolved = smoothstep(2.0, 6.0, vWidthPx);
    // A wake spanning much of the frame (a big bubble right by the lens) reads only as stray lines across the view:
    // it fades out as it widens, as such bubbles themselves do.
    float strength = vStrength * fade * (1.0 - smoothstep(0.06, 0.16, vWidthPx / max(uTargetSize.y, 1.0)));
    // The water bends what lies behind it like a clear tube (strongest toward its sides).
    vec2 acrossScreen = vec2(dFdx(x), dFdy(x));
    acrossScreen = acrossScreen / max(length(acrossScreen), 1e-6);
    // Under the bubble's own lower half only the walls show (its sides running on into the sheet): the sheet's water,
    // its bend and its inside appear below the bubble, never as a milky fill or a seam across it.
    // The wake comes out of the bubble, not after it: its water and strands rise into the bubble's lower half (seen
    // through its glass), so no dark band of empty water separates the bubble's outline from its wake.
    // Hidden only where it lies inside the bubble's outline (no milky glass); in the crescent between the bubble's
    // curving lower outline and the sheet's straight edges the water shows, filling right up to the bubble's side (it
    // was hidden there too: a dark crescent, then a lone edge, read as a detached wake on larger bubbles).
    float fromCentre = length(vec2(x * vHalf, vUnder));              // radii from the bubble's centre
    float below = max(smoothstep(0.3, 0.9, vUnder), smoothstep(0.95, 1.08, fromCentre));
    // Where it leaves the bubble the disturbed water glows most: one luminous junction binds bubble and wake.
    float junction = exp(-pow((vUnder - 0.9) / 0.45, 2.0)) * body * (1.0 - 0.5 * abs(x));
    vec2 shift = acrossScreen * x * sqrt(max(1.0 - x * x, 0.0)) * min(vWidthPx * 0.18, 7.0) * strength * body * below;
    if (!(abs(shift.x) + abs(shift.y) < 1e4)) shift = vec2(0.0);
    vec3 bent = textureLod(uBackground, (fragPixel(uTargetSize) + shift) / uTargetSize, 0.0).rgb;
    vec3 light = (mix(uSkyTint, uShaftColour, 0.5) * 1.4 + uLightColour * 0.2) * max(uLightStrength, 0.3);
    // Thin water's colour: cyan in the body, a violet cast toward its walls (the goals' iridescent edges).
    vec3 tint = mix(vec3(0.4, 0.82, 1.0), vec3(0.72, 0.55, 1.0), smoothstep(0.55, 1.0, abs(x)));
    if (uWakeTint > 0.0) {
        // Wake Tint: the strands carry the light that lights them (a copper light draws copper strands), paling a
        // little toward the walls as thin water does. 0 keeps the cyan/violet glass tint.
        vec3 hue = uLightColour / max(max(uLightColour.r, max(uLightColour.g, uLightColour.b)), 1e-3);
        vec3 lightTint = mix(hue, vec3(1.0, 0.9, 0.8), 0.25 * smoothstep(0.55, 1.0, abs(x)));
        tint = mix(tint, lightTint * 1.15, uWakeTint);
    }
    float a = clamp(body * 0.12 * strength * below, 0.0, 0.4);
    // A soft luminous fill where it leaves the bubble (lit disturbed water), clearing down the trail.
    float fill = body * (0.03 + 0.14 * (1.0 - smoothstep(0.0, 0.5, s))) * mix(1.0, 0.6, abs(x));
    fill *= below;
    strands *= below;
    fine *= below;
    vec3 glow = light * tint * (rim * 1.1 + (strands * 1.2 + fine * 0.6 + fill + junction * 0.22) * resolved) * strength;
    sceneTransparent(bent * a + glow, a, vDepth);
    Emission = vec4(0.0);
}
""")

# N1.6 (``portable_family``): each family's loose uniforms become ONE std140 pass block its every stage declares, the
# samplers at the units the renderer binds (the shafts 4, the captured background 5, the probe 6; the blur's source
# and the never-bound environment at 0, the unit they read as loose uniforms). The renderer
# (``rendering.quick.visualizer.implementations.extruded_bubble``) keeps each program's values as its uniforms held
# them and binds the packed block once per draw.
from rendering.gl_programs.portable import pack_block, portable_family  # noqa: E402

# The traced-glass vertex stage also binds material drift at 6 and wake storage at 7.
EB_SAMPLERS = {"uShafts": 4, "uBackground": 5, "uProbe": 8, "uSource": 0, "uKelpShade": 9,
               "uKelpStone": 10, "uKelpStoneMid": 11, "uKelpStoneFar": 14, "uKelpBlade": 15, "uKelpBladeFar": 16}
# The water, the shafts and their blur over the fullscreen triangle.
_FULLSCREEN, FULLSCREEN_BLOCK = portable_family(
    {"vertex": FULL_VERTEX, "backdrop": BACKDROP_FRAGMENT, "probe_backdrop": PROBE_BACKDROP_FRAGMENT,
     "shafts": SHAFT_FRAGMENT, "blur": BLUR_FRAGMENT},
    (("vertex", ("backdrop",)), ("vertex", ("probe_backdrop",)), ("vertex", ("shafts",)), ("vertex", ("blur",))),
    block="EbFullscreen", samplers=EB_SAMPLERS)
FULL_VERTEX, BACKDROP_FRAGMENT, PROBE_BACKDROP_FRAGMENT, SHAFT_FRAGMENT, BLUR_FRAGMENT = (
    _FULLSCREEN["vertex"], _FULLSCREEN["backdrop"], _FULLSCREEN["probe_backdrop"], _FULLSCREEN["shafts"], _FULLSCREEN["blur"])
# What a fullscreen program's block starts from: the unshaped scene light (the shafts' extent; zero elsewhere).
FULLSCREEN_DEFAULTS = {"uLightFaces": (0.0, 1.0, 0.0), "uLightTravel": (0.0, -1.0, 0.0),
                       "uLightAxis": (0.0, -1.0, 0.0), "uLightReach": (0.0, 0.0, 0.0)}


# The glint proxies and the procedural particulate (one fragment, two vertex stages).
_PARTICLES, PARTICLE_BLOCK = portable_family(
    {"proxies": PARTICLE_VERTEX, "specks": SPECK_VERTEX, "fragment": PARTICLE_FRAGMENT},
    (("proxies", ("fragment",)), ("specks", ("fragment",))), block="EbParticles", samplers=EB_SAMPLERS)
PARTICLE_VERTEX, SPECK_VERTEX, PARTICLE_FRAGMENT = _PARTICLES["proxies"], _PARTICLES["specks"], _PARTICLES["fragment"]


# The traced glass shares one packed layout across ordinary shells, procedural beads, fused clusters and the near layer.
_GLASS, GLASS_BLOCK = portable_family(
    {"shell": BUBBLE_VERTEX, "beads": BEAD_VERTEX, "cluster": CLUSTER_VERTEX,
     "shell_fragment": BUBBLE_FRAGMENT, "near_fragment": NEAR_FRAGMENT,
     "cluster_fragment": CLUSTER_FRAGMENT, "near_cluster_fragment": NEAR_CLUSTER_FRAGMENT},
    (("shell", ("shell_fragment", "near_fragment")), ("beads", ("shell_fragment",)),
     ("cluster", ("cluster_fragment", "near_cluster_fragment"))),
    block="EbGlass", samplers=EB_SAMPLERS)
BUBBLE_VERTEX, BEAD_VERTEX, CLUSTER_VERTEX = _GLASS["shell"], _GLASS["beads"], _GLASS["cluster"]
BUBBLE_FRAGMENT, NEAR_FRAGMENT = _GLASS["shell_fragment"], _GLASS["near_fragment"]
CLUSTER_FRAGMENT, NEAR_CLUSTER_FRAGMENT = _GLASS["cluster_fragment"], _GLASS["near_cluster_fragment"]

# The wake trails' veils: their refraction reads the captured background on its unit, as the traced glass does (from
# f0ead35b until 1D.11 it read unit 0, which the shafts' blur always leaves empty: a veil bent black, not the water).
_TRAILS, TRAIL_BLOCK = portable_family({"vertex": TRAIL_VERTEX, "fragment": TRAIL_FRAGMENT},
                                       (("vertex", ("fragment",)),), block="EbTrails", samplers=EB_SAMPLERS)
TRAIL_VERTEX, TRAIL_FRAGMENT = _TRAILS["vertex"], _TRAILS["fragment"]


def block_defaults(layout) -> bytes:
    """The packed block a program of ``layout``'s family starts from (its uniforms' initial values)."""
    return pack_block(layout, FULLSCREEN_DEFAULTS if layout is FULLSCREEN_BLOCK else {})


__all__ = [
    "BACKDROP_FRAGMENT",
    "BASIN_MEDIUM_GLSL",
    "PROBE_BACKDROP_FRAGMENT",
    "BEAD_VERTEX",
    "BLUR_FRAGMENT",
    "BUBBLE_FRAGMENT",
    "BUBBLE_FRAGMENT_BODY",
    "BUBBLE_VERTEX",
    "CLUSTER_FRAGMENT",
    "CLUSTER_VERTEX",
    "COMMON",
    "EB_SAMPLERS",
    "FULLSCREEN_BLOCK",
    "GLASS_BLOCK",
    "FULLSCREEN_DEFAULTS",
    "FULL_VERTEX",
    "TRAIL_BLOCK",
    "NEAR_FRAGMENT",
    "NEAR_CLUSTER_FRAGMENT",
    "PARTICLE_BLOCK",
    "PARTICLE_FRAGMENT",
    "PARTICLE_VERTEX",
    "SHADE_GLSL",
    "SHAFT_FRAGMENT",
    "SHAFT_SAMPLING_GLSL",
    "SPECK_VERTEX",
    "SPECKS_GLSL",
    "TRAIL_FRAGMENT",
    "TRAIL_SEGMENTS",
    "TRAIL_VERTEX",
]
