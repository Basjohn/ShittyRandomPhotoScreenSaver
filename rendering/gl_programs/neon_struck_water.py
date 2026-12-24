"""Where the struck water (N6.1, ``surface_field``) lies in Neon Lake, and how the lake's surface reads it: height, slope and
bend, added by the basin's own fragment to its ripples in the variant with rain. ``neon_rain`` steps it and draws what stands
over it."""
from __future__ import annotations

from core.surface_field import SurfaceField
from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_DEPTH

#: The field over the whole basin.
FIELD = SurfaceField((1008, 576), .0042, middle=(0., -.5*SHOCKWAVE_DEPTH), speed=.36, skin=.6, damping=.85, smoothing=.012, seed=7)

#: For the basin's fragment: height, slope (x, z) and bend of the struck water, as smooth as a cubic over its cells.
RAINED_WATER_GLSL = f"""
uniform sampler2D uFieldShape;
vec4 basinStruck(vec2 xz, float perPixel) {{
    const vec2 CELLS = vec2({FIELD.cells[0]}.0, {FIELD.cells[1]}.0), MIDDLE = vec2({FIELD.middle[0]!r}, {FIELD.middle[1]!r});
    const float CELL = {FIELD.cell!r};
    vec2 at = (xz - MIDDLE) / CELL + 0.5 * CELLS - 0.5, base = floor(at), f = at - base;
    vec2 w0 = (1.0 - f) * (1.0 - f) * (1.0 - f) / 6.0, w1 = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0;
    vec2 w3 = f * f * f / 6.0, w2 = 1.0 - w0 - w1 - w3, low = w0 + w1, high = w2 + w3;
    vec2 a = (base - 0.5 + w1 / low) / CELLS, b = (base + 1.5 + w3 / high) / CELLS;
    vec4 got = low.y * (low.x * textureLod(uFieldShape, a, 0.0) + high.x * textureLod(uFieldShape, vec2(b.x, a.y), 0.0))
             + high.y * (low.x * textureLod(uFieldShape, vec2(a.x, b.y), 0.0) + high.x * textureLod(uFieldShape, b, 0.0));
    // Farther off than its rings can be told apart it is even rough water, which the lake's own ripples are.
    return got * smoothstep(2.0, 0.6, perPixel / CELL);
}}
// The crest a place lies on: its heading across the crest (x, z), how sharply it bends there (over 0 at a crest), and how far
// up its side the place is (slope over bend). A crest is where the water stops rising along its own sharpest bend, so rings
// that cross stay lines: level water, where the slope is nothing at all, is only the points between them. ``lone``: 1 where
// it bends one way alone, a ring's own crest; 0 where it bends as much the other way, where rings meet and in their middles.
vec4 basinCrest(vec2 xz, vec4 struck, out float lone) {{
    const vec2 SPAN = vec2({FIELD.cells[0]}.0, {FIELD.cells[1]}.0) * {FIELD.cell!r}, MIDDLE = vec2({FIELD.middle[0]!r}, {FIELD.middle[1]!r});
    const float STEP = 1.5 * {FIELD.cell!r};
    vec2 at = xz - MIDDLE;
    vec2 dx = textureLod(uFieldShape, (at + vec2(STEP, 0.0)) / SPAN + 0.5, 0.0).yz - textureLod(uFieldShape, (at - vec2(STEP, 0.0)) / SPAN + 0.5, 0.0).yz;
    vec2 dz = textureLod(uFieldShape, (at + vec2(0.0, STEP)) / SPAN + 0.5, 0.0).yz - textureLod(uFieldShape, (at - vec2(0.0, STEP)) / SPAN + 0.5, 0.0).yz;
    vec3 bend = vec3(dx.x, 0.5 * (dx.y + dz.x), dz.y) / (2.0 * STEP);
    float mean = 0.5 * (bend.x + bend.z), half_ = 0.5 * (bend.x - bend.z), apart = sqrt(half_ * half_ + bend.y * bend.y);
    float sharp = max(apart - mean, 0.0);
    lone = 1.0 - smoothstep(0.05, 1.05, abs(mean + apart) / (sharp + 2.0));
    vec2 one = half_ > 0.0 ? vec2(-bend.y, half_ + apart) : vec2(half_ - apart, bend.y);
    float long_ = length(one);
    vec2 way = long_ > 1e-5 ? one / long_ : vec2(0.0, 1.0);
    return vec4(way, sharp, abs(dot(struck.yz, way)) / (sharp + 0.4));
}}
// The drops' own spray, standing over the water in the sky's light: its colour, and how much of it lies before a distance.
vec3 basinRainMist() {{ return uHorizonColor.rgb * 0.50 + uCrestColor.rgb * 0.05; }}
float basinRainMistOver(float away) {{ float over = 1.0 - exp(-0.13 * away * away); return over * over; }}
// How far the struck water tilts the mirror: a steep ring no more than a wave can.
vec2 basinRainedTilt(vec4 struck) {{ return 1.5 * struck.yz / (1.0 + 1.6 * length(struck.yz)); }}
// The long slow swell under the rain: its height (-1 to 1) and slope, a few unlike waves bent by one another.
vec3 basinRainedSwell(vec2 xz) {{
    vec2 p = xz + 0.09 * vec2(sin(4.3 * xz.y + clockSwings(uTime, 0.07)), sin(3.7 * xz.x - clockSwings(uTime, 0.05)));
    const vec4 WAVE[6] = vec4[6](vec4(2.2, 6.9, 0.19, 0.36), vec4(-5.6, 7.7, -0.15, 0.27), vec4(9.4, 5.1, 0.24, 0.20), vec4(-3.1, 16.3, 0.33, 0.17),
                                    vec4(13.1, 19.7, -0.41, 0.09), vec4(-17.3, 27.1, 0.53, 0.06));
    vec3 swell = vec3(0.0);
    for (int i = 0; i < 6; ++i) {{
        float phase = dot(WAVE[i].xy, p) + clockSwings(uTime, WAVE[i].z) + 1.9 * float(i);
        swell += WAVE[i].w * vec3(sin(phase), WAVE[i].xy * cos(phase) * 0.10);
    }}
    return swell;
}}
// The light a ring carries: a thin pearl line along its crest (how far the crest is = slope over bend, so the line is as
// thin wherever it is seen), which shines where the ring runs across the view and catches the far sky and dies along its
// flanks, over the water's own colour shining through the sides turned to the eye. ``ridge``: ``basinCrest``,
// ``swell``: ``basinRainedSwell``.
vec3 basinRainedLight(vec4 struck, vec2 xz, vec2 heading, vec4 ridge, float lone, vec3 swell, float fresnel, float perPixel) {{
    float steep = length(struck.yz), facing = dot(struck.yz, heading) / (steep + 0.04), crest = ridge.z, across = abs(dot(ridge.xy, heading));
    float thin = max(0.0024, 0.95 * perPixel), off = ridge.w, shone = across * across, strong = crest * crest / (crest * crest + 90.0);
    thin *= mix(3.0, 1.0, strong * lone);                         // an old ring lies softer and wider
    float line = exp(-off * off / (thin * thin)) * min(0.0024 / thin + 0.25, 1.0) * strong * mix(0.25, 1.0, lone);
    float halo = exp(-off * off / (60.0 * thin * thin)) * strong, lean = steep * steep / (steep * steep + 0.02);
    vec3 pearl = mix(uCrestColor.rgb, vec3(1.0), 0.45), through = uWaterColor.rgb * 2.4 + uCrestColor.rgb * uWaterColor.rgb * 2.2;
    // The swell's side turned to the eye glows through, softly, and lifts whatever ring crosses it.
    float turned = 0.5 + 0.5 * dot(swell.yz, heading) * 2.2 + 0.25 * swell.x, lit = turned > 0.0 ? turned * turned * turned : 0.0;
    // Fine threads run along the swell, as wind and spray draw them.
    float thread = dot(xz, vec2(11.0, 47.0)) + 2.6 * sin(dot(xz, vec2(7.1, -5.3))) + 1.7 * sin(dot(xz, vec2(-13.7, 4.9)) + clockSwings(uTime, 0.2));
    float threads = (sin(thread) + 0.6 * sin(2.3 * thread + 3.0 * sin(xz.x * 9.0))) * smoothstep(0.012, 0.004, perPixel);
    lit = lit / (0.8 + lit) * (1.0 + 0.28 * threads);
    float sheen = lit * lit * (0.55 + 0.45 * threads) * fresnel * 2.2;
    // Its other side, leaning away, holds the low sky: broad soft bands the rings run over.
    float away = clamp(0.42 - dot(swell.yz, heading) * 2.4 + 0.2 * swell.x, 0.0, 1.0), sky = away * away * away * (1.0 + 0.18 * threads);
    vec3 light = uHorizonColor.rgb * sky * (0.44 + 0.55 * fresnel) + pearl * 0.30 * sheen + pearl * (line * (0.16 + 2.2 * shone) * (0.55 + 0.9 * lit) + halo * (0.03 + 0.34 * shone))
         + through * (lean * (0.12 + 0.95 * max(facing, 0.0)) + 0.44 * lit) * (1.0 - 0.5 * fresnel);
    // Bright water keeps its hue: past what the picture holds every channel comes down together.
    return light / max(1.0, 1.12 * max(light.r, max(light.g, light.b)));
}}
"""

__all__ = ["FIELD", "RAINED_WATER_GLSL"]
