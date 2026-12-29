#version 440
// The defocus step's clip (decision D17 point 6; native/core/src/post_stages.h): the near layer's read level with every
// highlight's excess taken out (the discs draw it, defocus_sprites.vert), spread as wide as the gather's wide taps read
// (defocus_rule.glsl), into the step's texture of that level's size. Only the wide taps read it, by their share of a
// circle, and the discs draw the excess by the same share, so no light is lost or drawn twice. The layer's mips are QRhi's
// generateMips (D17 choice G: the defocus layer only). Every read is by texel but the limit's (memory rows on every
// backend).
#define SRPSS_NATIVE_CORE
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) out vec4 FragColor;

layout(std140, binding = 0) uniform SceneDefocus {
    float u_defocus_radius;     // the mode's: the widest circle gathered (pixels)
    float u_defocus_highlight;  // the mode's: the floor a highlight stands above
    int u_defocus_level;        // the mode's: the gather's read level for the radius
};
layout(binding = 1) uniform sampler2D uColour;

//@srpss_defocus

vec4 clipped(ivec2 texel) {
    vec4 c = texelFetch(uColour, texel, u_defocus_level);
    float limit = highlightLimit(uColour, texel, u_defocus_level, u_defocus_highlight);
    float l = brightness(c.rgb);
    return l > limit ? vec4(c.rgb * (limit / l), c.a) : c;
}

void main() {
    ivec2 grid = textureSize(uColour, u_defocus_level);   // the clip draws the read level at its own size
    ivec2 here = fragTexel(grid);
    // The mean two levels coarser covers every texel read below: where it is empty, so are they.
    if (textureLod(uColour, (vec2(here) + 0.5) / vec2(grid), float(u_defocus_level + 2)) == vec4(0.0)) {
        FragColor = vec4(0.0);
        return;
    }
    float side = clipSpread(u_defocus_radius, u_defocus_level);
    float centre = 1.0 - 2.0 * side;
    float tent[3] = float[3](centre * centre + 2.0 * side * side, 2.0 * side * centre, side * side);
    vec4 sum = vec4(0.0);
    for (int y = -2; y <= 2; ++y) {
        for (int x = -2; x <= 2; ++x)
            sum += clipped(clamp(here + ivec2(x, y), ivec2(0), grid - 1)) * (tent[abs(x)] * tent[abs(y)]);
    }
    FragColor = sum;
}
