#version 440
// The defocus step's highlight discs, vertex stage (decision D17 point 6; native/core/src/post_stages.h): one instanced
// quad (a strip of 4) per texel of the read level holding light above its surroundings, its disc the texel's circle and
// its light the excess the clip took out, by the wide taps' share of that circle (defocus_rule.glsl). The core draws
// exactly the read level's texels (D17 choice I: the count is the core's, from the level's size). The disc is placed from
// the texel in memory rows into raw clip space, which lands on the same memory row on every backend (clip -1 is row 0 on
// OpenGL and on Vulkan); its size is the layer's, read from the texture, and the core draws the discs over the layer's
// whole allocation.
layout(std140, binding = 0) uniform SceneDefocus {
    float u_defocus_radius;     // the mode's: the widest circle gathered (pixels)
    float u_defocus_highlight;  // the mode's: the floor a highlight stands above
    int u_defocus_level;        // the mode's: the gather's read level for the radius
};
layout(binding = 1) uniform sampler2D uColour;
layout(binding = 2) uniform sampler2D uCircle;

layout(location = 0) out vec2 vOffset;
layout(location = 1) flat out float vCircle;
layout(location = 2) flat out vec3 vLight;
layout(location = 3) flat out float vEdge;

//@srpss_defocus

// Where in the read level the texel's light stands: the middle of what is brighter than the limit, by the level two finer.
// Discs in the texels' own middles drew a thin ring of light as a chain of steps, each as wide as a texel (28 Dec).
vec2 lightMiddle(ivec2 texel, int level, float limit) {
    int finer = max(level - 2, 0);
    int side = 1 << (level - finer);
    vec3 sum = vec3(0.0);
    for (int y = 0; y < side; ++y) {
        for (int x = 0; x < side; ++x) {
            ivec2 part = texel * side + ivec2(x, y);
            float light = brightness(texelFetch(uColour, part, finer).rgb);
            sum += vec3((vec2(part) + 0.5) / float(side), 1.0) * max(light - limit, 0.0);
        }
    }
    return sum.z > 0.0 ? sum.xy / sum.z : vec2(texel) + 0.5;
}
void main() {
    int level = u_defocus_level;
    vec2 size = vec2(textureSize(uColour, 0));
    ivec2 grid = textureSize(uColour, level);
    ivec2 texel = ivec2(gl_InstanceIndex % grid.x, gl_InstanceIndex / grid.x);
    vec4 c = texelFetch(uColour, texel, level);
    vec2 circleData = texelFetch(uCircle, texel, level).rg;
    float circle = circleData.y > 1e-4 ? circleData.x / circleData.y : 0.0;
    float l = brightness(c.rgb);
    float limit = highlightLimit(uColour, texel, level, u_defocus_highlight);
    float share = wideShare(circle, u_defocus_radius);
    vOffset = vec2(0.0);
    vCircle = 0.0;
    vLight = vec3(0.0);
    vEdge = 1.0;
    if (l <= limit || share <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    vec2 corner = vec2(float(gl_VertexIndex & 1), float((gl_VertexIndex >> 1) & 1)) * 2.0 - 1.0;
    float texelPx = float(1 << level);
    vEdge = discEdge(u_defocus_radius);
    // The texel's excess light, in pixel units, spread over its disc's area with the edge's own.
    vLight = c.rgb * (1.0 - limit / l) * share * texelPx * texelPx
             / (DEFOCUS_PI * (circle * circle + vEdge * vEdge / 12.0));
    vCircle = circle;
    vOffset = corner * (circle + 0.5 * vEdge + 0.5);
    vec2 centre = lightMiddle(texel, level, limit) * texelPx;
    gl_Position = vec4((centre + vOffset) / size * 2.0 - 1.0, 0.0, 1.0);
}
