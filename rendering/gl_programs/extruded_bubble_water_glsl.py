"""Extruded Bubble's water GLSL: the shared scene block (``COMMON``), the water's own colour along a ray, the dust
specks seen through it, the shaft sampling and the backdrop and shaft fragment bodies.

Pure text: ``rendering.gl_programs.extruded_bubble_program`` assembles these into the programs (the final version
headers and stage outputs), and every name here stays importable from it.
"""
from __future__ import annotations

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.extruded_bubble_light_grid import SHADE_GRID_GLSL
from rendering.gl_programs.framed_camera import FRAMED_CAMERA_GLSL
from rendering.gl_programs.scene3d_optics import SCENE3D_OPTICS_GLSL
from rendering.gl_programs.scene3d_water import SCENE3D_WATER_GLSL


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

#: What carries the surface's waves, a unit of travel (x, z): added to the place looked up, so they move against it. A
#: constant of the text, not a value: as a value it draws a few pixels of the other scenes a level apart.
SURFACE_WAY = (0.9, 0.35)
SURFACE_WAY_GLSL = f"#define SURFACE_WAY vec2({SURFACE_WAY[0]}, {SURFACE_WAY[1]})"


#: How fast the wavelets under a light with a place drift: sizes in turn one way and back.
_PLACED_DRIFT = "vec2(0.31, 0.17) * (i % 2 == 0 ? 1.0 : -0.8) / sqrt(wave)"
#: The same waves at the same paces, all down the current (0.44: how far that drift carries a wave one unit long).
_CURRENT_DRIFT = "(m * (uSurfaceWay * 0.44 * sqrt(wave) * (i % 2 == 0 ? 1.0 : 0.8))) * stretch"


def current_surface(text: str) -> str:
    """A water text whose surface travels down the scene's own current (``uSurfaceWay``), where kelp leans with it: the far
    sun's waves (``SURFACE_WAY``) and those under a light with a place."""
    for own, current in ((SURFACE_WAY_GLSL, "#define SURFACE_WAY uSurfaceWay"), (_PLACED_DRIFT, _CURRENT_DRIFT)):
        if text.count(own) != 1:
            raise ValueError(f"a water text says once which way its surface goes: {own}")
        text = text.replace(own, current)
    return text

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
uniform vec2 uTime;             // the scene's own time, as a clock (steady_clock)
uniform vec2 uSurfaceTravel;    // how far the surface has gone, as a clock
uniform vec2 uSurfaceWay;       // SURFACE_WAY where kelp stands in the scene: down the current it leans with (``current_surface``)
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
""" + SURFACE_WAY_GLSL + """
vec3 equirectDirection(vec2 uv) {
    float lon = (uv.x - 0.5) * 6.28318530718, lat = (uv.y - 0.5) * 3.14159265359;
    return vec3(sin(lon) * cos(lat), sin(lat), -cos(lon) * cos(lat));
}
// Wind ripples: drifting lattice-noise octaves, stretched across the wind, each faded out as it shrinks toward
// the pixel's footprint; the normal from central differences.
float rippleHeight(vec2 p, vec2 t, float footprint) {
    float h = 0.0, amplitude = 0.5, wavelength = 3.0;
    vec2 q = p;
    for (int i = 0; i < 6; ++i) {
        float fade = 1.0 - smoothstep(0.35, 0.8, footprint / wavelength);
        vec2 drift = SURFACE_WAY * (0.6 + 0.25 * float(i)), stretch = vec2(1.0, 1.7) / wavelength;
        h += amplitude * fade * (skyNoise2(q * stretch, drift * stretch, t, 90u + uint(i)) - 0.5);
        amplitude *= 0.55;
        wavelength *= 0.52;
        q = mat2(0.8, 0.6, -0.6, 0.8) * q;
    }
    return h;
}
vec3 rippleNormal(vec2 p, vec2 t, float footprint) {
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
// A smooth noise and how it rises (x, z): even in its slopes, no lattice. It runs as skyNoise2 does, pace on clock.
vec3 placedWave(vec2 p, vec2 pace, vec2 clock, uint seed) {
    vec2 rest;
    ivec2 whole = ivec2(clockCells(clock, pace.x, rest.x), clockCells(clock, pace.y, rest.y));
    p += rest;
    vec2 cell = floor(p), f = p - cell, u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0), du = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    ivec2 a = skyRound(ivec2(cell) + whole), b = skyRound(a + 1);
    float v00 = skyLattice2(a, seed), v10 = skyLattice2(ivec2(b.x, a.y), seed);
    float v01 = skyLattice2(ivec2(a.x, b.y), seed), v11 = skyLattice2(b, seed);
    float k = v00 - v10 - v01 + v11;
    return vec3(mix(mix(v00, v10, u.x), mix(v01, v11, u.x), u.y), du * (vec2(v10 - v00, v01 - v00) + k * u.yx));
}
vec3 waveletSurface(vec2 hit, vec3 medium, vec3 ray, float footprint) {
    vec2 off = hit - uLightPlace.xz, rise = vec2(0.0);
    // How far round its place the light plays: a wider beam comes through many gaps, its bright heart hardly larger.
    float patch_ = 8.64 * pow(uLightPlace.w / 3.6, 0.35), area = patch_ * patch_;
    float broad_ = 1.0 - 3.6 / max(uLightPlace.w, 3.6);                      // a broad light leaves soft edges
    // Its light takes the longer waves with it, where a near one picks out the short.
    float longer = mix(1.0, 3.2, broad_), amplitude = 0.25 * longer, wave = 0.46 * longer, turn = 0.35, swell = 0.0, curve = 0.0;
    for (int i = 0; i < 4; ++i) {
        float keep = 1.0 - smoothstep(0.22, 0.60, footprint / wave);
        if (keep <= 0.0) break;
        mat2 m = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        vec2 stretch = vec2(1.0, 0.54) / wave;                 // its crests run long across its way
        vec3 w = placedWave((m * hit) * stretch + 7.3 * float(i), vec2(0.31, 0.17) * (i % 2 == 0 ? 1.0 : -0.8) / sqrt(wave), uSurfaceTravel, 907u + uint(i));
        rise += keep * amplitude * ((w.yz * stretch) * m);
        swell += keep * amplitude * (w.x - 0.5);
        curve += keep * amplitude * 2.2 / (wave * wave);
        amplitude *= i == 0 ? 0.46 : 0.36; wave *= 0.54; turn = 0.35 + (0.62 + 0.75 * broad_) * (i % 2 == 0 ? -1.0 : 1.0) * (1.0 + 0.35 * float(i));
    }
    float near_ = dot(off, off) / area, w0 = skyNoise2(hit * 0.9, vec2(0.2), uSurfaceTravel, 919u);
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
vec3 waveletNormal(vec2 p, vec2 t, float footprint) {
    vec2 rise = vec2(0.0);
    float amplitude = 0.5, wave = 3.0, turn = 0.35;
    for (int i = 0; i < 7; ++i) {
        float keep = 1.0 - smoothstep(0.35, 0.8, footprint / wave);
        if (keep <= 0.0) break;
        mat2 m = mat2(cos(turn), sin(turn), -sin(turn), cos(turn));
        vec2 stretch = vec2(1.0, 1.35) / wave;
        vec3 w = placedWave((m * p) * stretch + 5.7 * float(i), (m * SURFACE_WAY) * (0.6 + 0.25 * float(i)) * stretch, t, 941u + uint(i));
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
_BACKDROP_BODY = ("uniform vec2 uFrameSize;\nuniform float uCardHeight;   // the card's own pixels: a scaled scene draws fewer\n" + SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL + COMMON
                  + SRPSS_CONVENTIONS_FRAGMENT_GLSL + SHAFT_SAMPLING_GLSL + """
// The dust's clouds and the streaks inside them, seen at an angle round the scene: (cloud, streaks).
vec2 dustAngles(float around, vec3 ray) {           // the view's angles turned to run along the stream
    vec2 angular = vec2(around, asin(clamp(ray.y, -1.0, 1.0)));
    vec2 along = normalize(uStreak + vec2(1e-4));
    return vec2(dot(angular, along), dot(angular, vec2(-along.y, along.x)));
}
vec2 dustNoise(float around, vec3 ray) {
    vec2 rotated = dustAngles(around, ray);
    return vec2(skyFbm2(rotated * vec2(1.6, 6.5), vec2(0.02, 0.0), uTime, 5, 67u),
                skyFbm2(rotated * vec2(3.5, 24.0), vec2(0.03, 0.0), uTime, 4, 71u));
}
// Ember Grain's patterns at an angle round the scene: (strands, spark, torn, grit). Sized in the card's pixels (a few),
// filaments run along the stream; all drift with the water. ``body`` is how thick the smoke is there.
vec4 emberGrainAt(float around, vec3 ray, float body) {
    float pxPerRadian = uCardHeight / (2.0 * uTan.y);
    vec2 px = dustAngles(around, ray) * pxPerRadian;
    const float RUNS = 6.0;                                  // px a second, along the stream
    // Wisps: thin smoke strands drawn out along the stream (tens of px long, a few px across).
    float strands = smoothstep(0.48, 0.82, skyFbm2(px * vec2(0.011, 0.07), vec2(RUNS * 0.011, 0.0), uTime, 4, 79u));
    // Sparks: sparse 1-2 px burning grains, gathered where the smoke is thick.
    float rest;
    int whole = clockCells(uTime, RUNS / 5.0, rest);
    vec2 grains = px / 5.0 + vec2(rest, 0.0), cell = floor(grains);
    float h = sceneRandom(uint(skyRound(ivec2(int(cell.x) + whole, 0)).x + 65536) * 0x8da6b343u ^ uint(int(cell.y) + 65536) * 0xd8163841u, 89u, 7u);
    vec2 centre = (cell + 0.2 + 0.6 * vec2(fract(h * 57.31), fract(h * 91.17))) * 5.0;
    float d = distance(grains * 5.0, centre);
    float lit = step(1.0 - 0.55 * smoothstep(0.1, 0.9, body * (0.4 + strands)), fract(h * 7.91));
    float spark = lit * exp(-d * d / 0.9) * (0.4 + 0.6 * fract(h * 13.3));
    // Torn: the cloud's body breaks into ragged patches (tens of px) and inside them into grit of a few px,
    // so it reads as burning debris rather than as brush strokes along the stream.
    float torn = smoothstep(0.40, 0.70, skyFbm2(px * vec2(0.022, 0.05), vec2(RUNS * 0.022, 0.4), uTime, 4, 83u));
    float grit = smoothstep(0.42, 0.80, skyFbm2(px * vec2(0.28, 0.40), vec2(RUNS * 0.28, 0.0), uTime, 3, 97u));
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
        float haze = pow(max(1.0 - abs(ray.y), 0.0), 3.0);
        float drift = skyFbm2(vec2(atan(ray.x, -ray.z) * 2.5, ray.y * 3.0), vec2(0.01, 0.0), uTime, 3, 61u);
        float behind = aroundBehind(ray);
        if (behind > 0.0) drift = mix(drift, skyFbm2(vec2(aroundOn(ray) * 2.5, ray.y * 3.0), vec2(0.01, 0.0), uTime, 3, 61u), behind);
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
            vec2 warp = vec2(skyFbm2(q * 0.4, vec2(0.02, 0.0), uTime, 3, 211u), skyFbm2(q * 0.4 + vec2(3.3, 0.0), vec2(0.0, 0.015), uTime, 3, 223u));
            float c = waterCaustics(q + (warp - 0.5) * 1.6, uSurfaceTravel, 0.3, 0.0);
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
            vec2 warp = vec2(skyFbm2(q * 0.12, vec2(0.01, 0.0), uTime, 3, 311u),
                             skyFbm2(q * 0.12 + vec2(5.2, 0.0), vec2(0.0, 0.008), uTime, 3, 313u));
            float c = waterCaustics(q * 0.32 + (warp - 0.5) * 2.4, uSurfaceTravel, 0.3, 0.0);
            // Murky, not a lit tiling: the net shows only where broad patches of light fall (slowly drifting), soft
            // pools glow where it gathers, and the dark bed between threads stays dark.
            float patches = smoothstep(0.3, 0.75, skyFbm2(q * 0.05, vec2(0.006, -0.004), uTime, 3, 317u));
            float pools = pow(smoothstep(0.5, 0.9, skyFbm2(q * 0.1 + vec2(0.0, 1.9), vec2(-0.01, 0.0), uTime, 3, 331u)), 1.6);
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

# Volumetric shafts at half resolution, jittered, then blurred: smooth beams without per-pixel grain.
SHAFT_FRAGMENT_BODY = (SCENE3D_OPTICS_GLSL + SCENE3D_WATER_GLSL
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
uniform vec2 uShimmer;          // the shimmer's phase (the simulation's; faster on the hits), as a clock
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

// Noise that runs along its second axis alone: the first keeps its place, however far out that is.
float shaftRuns(float still, float runs, float pace, vec2 clock, uint seed) {
    float rest;
    int whole = clockCells(clock, pace, rest);
    vec2 p = vec2(still, runs + rest), cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f);
    int x = int(cell.x), y = skyRound(ivec2(0, int(cell.y) + whole)).y, over = skyRound(ivec2(0, y + 1)).y;
    return mix(mix(skyLattice2(ivec2(x, y), seed), skyLattice2(ivec2(x + 1, y), seed), u.x),
               mix(skyLattice2(ivec2(x, over), seed), skyLattice2(ivec2(x + 1, over), seed), u.x), u.y);
}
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
float beamShaftFan(vec3 ray, vec3 sunBelow, vec2 t) {
    // Azimuth round the sun axis, zero pointing down (the seam faces up, behind the sun).
    vec3 down = normalize(vec3(0.0, -1.0, 0.0) - sunBelow * -sunBelow.y + vec3(1e-4, 0.0, 0.0));
    vec3 side = cross(sunBelow, down);
    float phi = atan(dot(ray, side), dot(ray, down)) / 6.2831853;
    float theta = acos(clamp(dot(ray, sunBelow), -1.0, 1.0));
    phi /= uLightingScene > 0.5 ? 1.0 : max(uBeamWidth,0.01);
    float x = phi * uFanRays;
    float broad = skyNoise2(vec2(x, 0.5), vec2(0.04, 0.0), t, 83u);
    float mid = skyNoise2(vec2(x * 2.7, 3.5), vec2(-0.07, 0.0), t, 89u);
    float fine = skyNoise2(vec2(x * 7.3, 7.5), vec2(0.1, 0.0), t, 97u);
    // Many fine and medium rays packed side by side (mocks), never a few solid wedges: soft contrast over a floor.
    float n = broad * 0.3 + mid * 0.4 + fine * 0.3;
    float rays = (1.0 - uFanMix.x) * n + uFanMix.x * smoothstep(0.42, 0.78, n);
    // Ray Flicker: each ray brightens and dims on its own as the shimmer runs.
    rays *= 1.0 + uFlicker * 1.6 * (shaftRuns(x * 1.9, 0.0, 1.3, uShimmer, 107u) - 0.5);
    // Each ray reaches its own length; all fade with the angle from the sun, gone by about two thirds down.
    float reach = mix(uFanReach * 0.55, uFanReach * 1.25, skyNoise2(vec2(x * 1.3, 11.5), 101u));
    // The fan hangs below the sun: rays leaving sideways (toward the top corners) are faint (mocks).
    float spread = smoothstep(0.24, 0.1, abs(phi));
    return rays * spread * exp(-theta / reach) * smoothstep(0.02, 0.12, theta);
}
float shaftPattern(vec2 q, vec2 t) {
    q *= uShaftScale;
    float a = skyNoise2(q * 2.1, vec2(0.12, -0.07), t, 71u);
    float b = skyNoise2(q * 5.3, vec2(-0.2, 0.15), t, 73u);
    float slow = skyNoise2(q * 0.55, vec2(0.03, 0.0), t, 79u);
    float n = a * 0.7 + b * 0.3;
    float lo = mix(0.58, 0.3, uShaftSoft), hi = mix(0.82, 0.95, uShaftSoft);
    float flicker = 1.0 + uFlicker * 1.6 * (skyNoise2(q * 1.4, vec2(0.9, -0.6), uShimmer, 109u) - 0.5);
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
// skyNoise2 as it runs, its lattice's round laid about ``home``: the four depths lie far apart in it.
float murkNoise(vec2 p, vec2 pace, int home, uint seed) {
    vec2 rest;
    ivec2 whole = ivec2(clockCells(uTime, pace.x, rest.x), clockCells(uTime, pace.y, rest.y));
    p += rest;
    vec2 cell = floor(p), f = p - cell, u = f * f * (3.0 - 2.0 * f);
    ivec2 a = skyRound(ivec2(cell) + whole - home), b = skyRound(a + 1) + home;
    a += home;
    return mix(mix(skyLattice2(a, seed), skyLattice2(ivec2(b.x, a.y), seed), u.x),
               mix(skyLattice2(ivec2(a.x, b.y), seed), skyLattice2(b, seed), u.x), u.y);
}
float placedMurk(vec3 ray, vec3 rayOrigin) {
    float sum = 0.0, weight = 0.0, along = smoothstep(0.0, 0.4, 1.0 - 3.6 / max(uLightPlace.w, 3.6)), rise = uLightPlace.y - uShaftY;
    for (int i = 0; i < 4; ++i) {
        float s = 4.0 * pow(1.62, float(i)), lean = i % 2 == 0 ? 1.0 : -1.0, w = 1.0 - 0.14 * float(i);
        vec3 p = rayOrigin + ray * s;
        vec2 q = p.xz + p.y * vec2(0.30, 0.24 * lean) + 31.0 * float(i), pace = vec2(0.11, 0.07 * lean);
        q += 0.45 * vec2(skyNoise2(vec2(p.y * 0.9, q.x * 0.6), vec2(0.0, pace.x * 0.6), uTime, 139u), skyNoise2(vec2(q.y * 0.6, p.y * 0.8), vec2(pace.y * 0.6, 0.0), uTime, 149u));
        if (along > 0.0) {       // where the beam through here entered the water
            vec2 entered = (p.xz - uLightPlace.xz) * rise / max(uLightPlace.y - p.y, 0.5);
            q = mix(q, entered * 0.9 + 0.10 * p.y + 31.0 * float(i), along);
            pace = mix(pace, vec2(0.07, 0.05 * lean), along);
        }
        float n = 0.46 * murkNoise(q * 0.85, pace * 0.85, 26 * i, 151u) + 0.32 * murkNoise(q * 2.1 + 3.7, pace * 2.1, 65 * i, 157u) + 0.22 * murkNoise(q * 5.3 + 9.1, pace * 5.3, 164 * i, 163u);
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
        float turn = n * 2.39996323 + 0.22 * sin(clockAngle(uTime, 0.05 + 0.05 * seedA) + 6.2832 * seedB);
        ring *= 1.0 + 0.10 * sin(clockAngle(uTime, 0.07 + 0.05 * seedB) + 6.2832 * seedA);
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
        float lobe = smoothstep(0.30, 0.72, shaftRuns(turn * 1.15 + 9.0, ring * 1.7, 0.013, uTime, 79u));
        float own = mix(0.05 + 0.12 * lobe, 0.34, broad) + mix(0.66 * lobe, 0.46, broad) * seedC * seedC * (0.45 + 1.1 * shaftRuns(n * 3.7, 0.0, 0.045, uTime, 83u));
        own *= 1.0 + uFlicker * 1.6 * (shaftRuns(n * 1.9, 0.0, 1.3, uShimmer, 107u) - 0.5);
        // Inside a part the light varies softly across, finer than itself, never to nothing.
        float foot = pixel * s / width, run = down * 0.09;
        float texture_ = 0.50 * shaftRuns(x * 2.4 + n * 17.0, run, -0.02, uTime, 89u)
                       + 0.38 * mix(0.5, shaftRuns(x * 6.5 + n * 31.0, run * 1.4, -0.028, uTime, 97u), (1.0 - 0.6 * smooth_) * (1.0 - smoothstep(0.05, 0.15, foot)))
                       + 0.22 * mix(0.5, shaftRuns(x * 15.0 + n * 43.0, run * 1.9, -0.038, uTime, 101u), (1.0 - smooth_) * (1.0 - smoothstep(0.025, 0.07, foot)));
        texture_ *= texture_;
        // It gives out sooner than the body round it, and unevenly along its way.
        own *= (0.45 + 1.1 * shaftRuns(down * 0.21 + n * 9.0, 0.0, 0.03, uTime, 109u)) * exp(-0.8 * below / reach);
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
float beamShafts(vec3 ray, vec3 rayOrigin, float maxDistance, vec3 sunBelow, float surfaceY, vec2 t, int samples, float jitter) {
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
