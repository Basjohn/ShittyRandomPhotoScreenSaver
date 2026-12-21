#version 440
// The composite step, form "overlay_glow" with "shafts" (N5.5, ABI 48): composite_overlay_glow.frag with light shafts
// added to its glow, rendering/quick/scene3d/target.py's _with_shafts(_COMPOSITE_OVERLAY_BLOOM(_SAMPLES)_FRAGMENT):
// the shaft level ("<target>.<attachment>", the rays' R16F texture at half the allocation, like the glow) read at the
// glow's uv, times the rays' colour (u_shaft_colour: the mode's, a setting or a record field: Neon Lake's light colour
// times strength, per frame) and times the scene's coverage ("never the empty card around it"), added into the glow
// before the discard, the tone map and the dither test, so the dither keys on the shafts as on the bloom. Everything
// else is composite_overlay_glow.frag's, line for line (its header says how Python's texel is found).
layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 FragColor;

layout(std140, binding = 0) uniform SceneComposite {
    vec2 u_target_px;        // the core's: the surface's pixels (the scene's content size)
    float u_fade;            // the core's: the content fade (Python's uOpacity)
    float u_bloom_strength;  // the mode's (a setting, or a record field)
    float u_hdr_exposure;    // the mode's: > 0 an HDR scene tone mapped at this exposure; 0 as drawn
    vec4 u_scene_item;       // the core's: the item's cover in the surface's pixels (left, top, width, height)
    vec3 u_scene_from_target_x; // the core's (ABI 29): the surface's pixel to the scene's texel, rows x and y
    vec3 u_scene_from_target_y;
    vec3 u_shaft_colour;     // the mode's (ABI 48): the rays' colour (Python's uShaftColour)
};
layout(binding = 1) uniform sampler2D uScene;
layout(binding = 2) uniform sampler2D uBloom;
layout(binding = 3) uniform sampler2D uShafts;   // half size, like the glow

uint sceneMix(uint x)
{
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}
float sceneRandom(uint key, uint salt, uint seed)
{
    return float(sceneMix(key * 0x9e3779b9u ^ sceneMix(seed * 0x85ebca6bu + salt))) * (1.0 / 4294967295.0);
}
const float SCENE_DITHER_FLOOR = 0.000980392;
vec3 sceneOutputDither(ivec2 pixel)
{
    uint key = uint(pixel.x & 0xffff) | (uint(pixel.y & 0xffff) << 16);
    vec3 a = vec3(sceneRandom(key, 1u, 0u), sceneRandom(key, 2u, 0u), sceneRandom(key, 3u, 0u));
    vec3 b = vec3(sceneRandom(key, 4u, 0u), sceneRandom(key, 5u, 0u), sceneRandom(key, 6u, 0u));
    return (a + b - 1.0) * 0.003921569;
}

vec3 sceneToneMap(vec3 x)
{
    x *= u_hdr_exposure;
    return clamp(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

void main()
{
    ivec2 allocation = textureSize(uScene, 0);
    ivec2 content = ivec2(u_target_px + 0.5);
    ivec2 pixel = clamp(ivec2(floor(vec2(vUv.x, 1.0 - vUv.y) * u_target_px)), ivec2(0), content - ivec2(1));
    ivec4 item = ivec4(floor(u_scene_item + 0.5));
    // Nothing outside the item (its cover in the surface).
    ivec2 shown = ivec2(pixel.x - item.x, item.y + item.w - 1 - pixel.y);
    if (any(lessThan(shown, ivec2(0))) || any(greaterThanEqual(shown, item.zw))) discard;
    vec3 centre = vec3(vec2(pixel) + 0.5, 1.0);
    ivec2 local = ivec2(floor(vec2(dot(u_scene_from_target_x, centre), dot(u_scene_from_target_y, centre))));
    ivec2 texel = ivec2(local.x, allocation.y - 1 - local.y);
    vec4 scene = texelFetch(uScene, texel, 0);
    vec2 glowUv = vec2(float(local.x) + 0.5, float(allocation.y) - float(local.y) - 0.5) / vec2(allocation);
    vec3 glow = textureLod(uBloom, glowUv, 0.0).rgb * u_bloom_strength;
    // Rays light the air in front of what was drawn, never the empty card around it.
    glow += textureLod(uShafts, glowUv, 0.0).r * u_shaft_colour * scene.a;
    if (scene.a <= 0.0 && max(glow.r, max(glow.g, glow.b)) < 1.0 / 512.0) discard;
    vec3 light = scene.rgb + glow;
    if (u_hdr_exposure > 0.0) {
        // Tone map the straight colour, so coverage at an overlay's edge is kept.
        float cover = max(scene.a, 1e-4);
        light = sceneToneMap(light / cover) * cover;
    }
    // An HDR scene is smooth light all over, so all of it is dithered; one drawn as it is only where glow was added.
    vec3 smoothLight = u_hdr_exposure > 0.0 ? light : glow;
    if (max(smoothLight.r, max(smoothLight.g, smoothLight.b)) >= SCENE_DITHER_FLOOR)
        light += sceneOutputDither(local);
    FragColor = vec4(light * u_fade, scene.a * u_fade);
}
