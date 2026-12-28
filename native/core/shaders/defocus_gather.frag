#version 440
// The defocus step's gather (decision D17 point 6; native/core/src/post_stages.h): each pixel of the onto target gathers
// the near layer's light over the circles that reach it, premultiplied over the onto target. Every circle is gathered at
// a texel it is wide against: the small ones by 32 taps from the full size, the middle ones by 32 from a level between,
// the wide ones by 64 from the read level (a golden-angle disc each). The layer and the onto target share their
// allocation (both surface-sized), so a texel is a pixel.
//
// fragPixel is the fragment's row in memory, top first, as every layer's rows are.
#define SRPSS_NATIVE_CORE
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) out vec4 FragColor;

layout(std140, binding = 0) uniform SceneDefocus {
    float u_defocus_radius;     // the mode's: the widest circle gathered (pixels)
    float u_defocus_highlight;  // the mode's: light above it goes to the highlight discs, not the gather
    int u_defocus_level;        // the mode's: the level the wide taps read (the clip's, defocus_clip.frag)
};
layout(binding = 1) uniform sampler2D uColour;
layout(binding = 2) uniform sampler2D uCircle;
layout(binding = 3) uniform sampler2D uBelow;

const int TAPS = 64;
const int MIDDLE_TAPS = 32;
const int FINE_TAPS = 32;

// The first wide-disc tap is several pixels from the destination at large budgets.
// Circles smaller than that gap need a full-resolution gather of their own.
float fineRadius(float maximum) {
    // A circle smaller than the wide gather's mip texel is unresolved there.
    // Keep that whole band in the full-resolution gather, not merely circles
    // smaller than the first wide tap's distance.
    float tapSpacing = sqrt(3.14159265 * maximum * maximum / 64.0);
    float wideTexel = exp2(max(floor(log2(max(tapSpacing, 1.0))), 0.0));
    return min(maximum, max(wideTexel, max(4.0, maximum * sqrt(0.5 / 64.0) + 0.5)));
}
float fineShare(float circle, float maximum) {
    float radius = fineRadius(maximum);
    return 1.0 - smoothstep(0.75 * radius, radius, circle);
}
// Just past that a circle holds three to seven of the wide taps, each read from a texel as coarse as the circle, and a
// thin line of light came out as steps (27 Dec): it has taps of its own. The fine, middle and wide shares make one.
float middleRadius(float maximum) { return min(maximum, 5.0 / 3.0 * fineRadius(maximum)); }
float wideShare(float circle, float maximum) {
    float radius = middleRadius(maximum);
    return smoothstep(0.75 * radius, radius, circle);
}

float circleAt(vec2 uv, float level) {
    vec2 c = textureLod(uCircle, uv, level).rg;
    return c.y > 1e-4 ? c.x / c.y : 0.0;
}
float brightness(vec3 light) { return dot(light, vec3(0.2126, 0.7152, 0.0722)); }

void main() {
    float uMaxRadius = u_defocus_radius;
    vec2 size = vec2(textureSize(uColour, 0));
    ivec2 here = fragTexel(textureSize(uColour, 0));   // the gather draws over a target of the layer's size
    vec4 own = texelFetch(uColour, here, 0);
    vec2 ownCircle = texelFetch(uCircle, here, 0).rg;
    float ownRadius = ownCircle.y > 1e-4 ? ownCircle.x / ownCircle.y : 0.0;
    if (uMaxRadius < 0.5) { FragColor = own; return; }
    vec4 sum = vec4(0.0);
    float smallRadius = fineRadius(uMaxRadius);
    float middle = middleRadius(uMaxRadius);
    bool middleHeld = false;                           // a circle of the middle gather's reaches so far
    // Each tap stands for an equal share of the disc of radius uMaxRadius, read at the level whose texels are about
    // that share's width; a source pixel's light spreads evenly over its own circle.
    float tapArea = 3.14159265 * uMaxRadius * uMaxRadius / float(TAPS);
    float level = max(floor(log2(max(sqrt(tapArea), 1.0))), 0.0);
    for (int i = 0; i < TAPS; ++i) {
        float r = sqrt((float(i) + 0.5) / float(TAPS)) * uMaxRadius;
        float a = float(i) * 2.39996323;
        vec2 uv = (fragPixel(size) + vec2(cos(a), -sin(a)) * r) / size;
        if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) continue;
        float circle = circleAt(uv, level);
        if (circle < 0.5) continue;
        middleHeld = middleHeld || (circle > 0.75 * smallRadius && circle < middle);
        float reach = clamp(circle - r + 0.5, 0.0, 1.0);          // the circle's edge, antialiased
        float share = wideShare(circle, uMaxRadius);
        if (reach * share <= 0.0) continue;
        sum += textureLod(uBelow, uv, 0.0) * share
               * reach * tapArea / (3.14159265 * circle * circle);
    }
    float smallArea = 3.14159265 * smallRadius * smallRadius / float(FINE_TAPS);
    for (int i = 0; i < FINE_TAPS; ++i) {
        float r = sqrt((float(i) + 0.5) / float(FINE_TAPS)) * smallRadius;
        float a = float(i) * 2.39996323;
        vec2 uv = (fragPixel(size) + vec2(cos(a), -sin(a)) * r) / size;
        if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) continue;
        float circle = circleAt(uv, 0.0);
        if (circle < 0.5) continue;
        float reach = clamp(circle - r + 0.5, 0.0, 1.0);
        float share = fineShare(circle, uMaxRadius);
        if (reach * share <= 0.0) continue;
        sum += textureLod(uColour, uv, 0.0) * share
               * reach * smallArea / (3.14159265 * circle * circle);
    }
    float middleArea = 3.14159265 * middle * middle / float(MIDDLE_TAPS);
    float middleLevel = max(floor(log2(max(sqrt(middleArea), 1.0))), 0.0);
    for (int i = 0; middleHeld && i < MIDDLE_TAPS; ++i) {
        float r = sqrt((float(i) + 0.5) / float(MIDDLE_TAPS)) * middle;
        float a = float(i) * 2.39996323;
        vec2 uv = (fragPixel(size) + vec2(cos(a), -sin(a)) * r) / size;
        if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) continue;
        float circle = circleAt(uv, middleLevel);
        if (circle < 0.5) continue;
        float reach = clamp(circle - r + 0.5, 0.0, 1.0);
        float share = 1.0 - fineShare(circle, uMaxRadius) - wideShare(circle, uMaxRadius);
        if (reach * share <= 0.0) continue;
        vec4 light = textureLod(uColour, uv, middleLevel);
        if (circle > smallRadius) {
            // What the clip took out of the read level here is drawn as highlight discs: it is not gathered as well.
            float whole = brightness(textureLod(uColour, uv, float(u_defocus_level)).rgb);
            light.rgb *= whole > 1e-4 ? min(brightness(textureLod(uBelow, uv, 0.0).rgb) / whole, 1.0) : 1.0;
        }
        sum += light * share * reach * middleArea / (3.14159265 * circle * circle);
    }
    // Sharp pixels (no circle) stay where they are.
    if (ownRadius < 0.5) sum += own;
    // The taps' shares sum to a little over full cover: past it, light behind would be taken away (black specks).
    FragColor = vec4(sum.rgb, min(sum.a, 1.0));
}
