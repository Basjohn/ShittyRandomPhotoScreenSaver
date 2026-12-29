#version 440
// The defocus step's gather (decision D17 point 6; native/core/src/post_stages.h): each pixel of the onto target gathers
// the near layer's light over the circles that reach it, premultiplied over the onto target. Three sets of taps, each for
// the circles it is close enough for, each tap reading as wide as the square it stands for (defocus_rule.glsl): 32 fine
// and 32 middle ones from the layer's mips, 64 wide ones from the clip. The layer and the onto target share their
// allocation (both surface-sized), so a texel is a pixel.
//
// fragPixel is the fragment's row in memory, top first, as every layer's rows are.
#define SRPSS_NATIVE_CORE
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) out vec4 FragColor;

layout(std140, binding = 0) uniform SceneDefocus {
    float u_defocus_radius;     // the mode's: the widest circle gathered (pixels)
    float u_defocus_highlight;  // the mode's: light above it goes to the highlight discs, not the wide taps
    int u_defocus_level;        // the mode's: the level the wide taps read (the clip's, defocus_clip.frag)
};
layout(binding = 1) uniform sampler2D uColour;
layout(binding = 2) uniform sampler2D uCircle;
layout(binding = 3) uniform sampler2D uBelow;

//@srpss_defocus

vec4 lightAt(vec2 uv, float level) { return textureLod(uColour, uv, level); }
float circleAt(vec2 uv, float level) {
    vec2 c = textureLod(uCircle, uv, level).rg;
    return c.y > 1e-4 ? c.x / c.y : 0.0;
}
bool outside(vec2 uv) { return any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0))); }
// A tap's part of a pixel: a source pixel's light spreads evenly over its own circle, whose edge is antialiased.
float weightOf(vec4 tap, float circle) {
    return clamp(circle - tap.z + 0.5, 0.0, 1.0) * tap.w / (DEFOCUS_PI * circle * circle);
}

void main() {
    float maximum = u_defocus_radius;
    vec2 size = vec2(textureSize(uColour, 0));
    ivec2 here = fragTexel(textureSize(uColour, 0));   // the gather draws over a target of the layer's size
    vec4 own = texelFetch(uColour, here, 0);
    vec2 ownCircle = texelFetch(uCircle, here, 0).rg;
    float ownRadius = ownCircle.y > 1e-4 ? ownCircle.x / ownCircle.y : 0.0;
    if (maximum < 0.5) { FragColor = own; return; }
    vec2 pixel = fragPixel(size);
    float fine = fineRadius(maximum);
    float middle = middleRadius(maximum);
    vec4 sum = vec4(0.0);
    // The wide taps say which circles are near, and the other two sets are taken only for theirs. (A sliver narrower than
    // a texel of the read level beside a wider circle in front can go unseen: a bubble all but covered.)
    bool fineHeld = ownRadius >= 0.5 && ownRadius < fine;
    bool middleHeld = false;
    for (int i = 0; i < WIDE_TAPS; ++i) {
        vec4 tap = tapAt(i, WIDE_TAPS, maximum, WIDE_POWER);
        vec2 uv = (pixel + tap.xy) / size;
        if (outside(uv)) continue;
        float circle = circleAt(uv, float(u_defocus_level));
        if (circle < 0.5) continue;
        fineHeld = fineHeld || circle < fine;
        middleHeld = middleHeld || (circle > BAND_FROM * fine && circle < middle);
        float weight = weightOf(tap, circle) * wideShare(circle, maximum);
        if (weight > 0.0) sum += textureLod(uBelow, uv, 0.0) * weight;
    }
    for (int i = 0; fineHeld && i < FINE_TAPS; ++i) {
        vec4 tap = tapAt(i, FINE_TAPS, fine, FINE_POWER);
        vec2 uv = (pixel + tap.xy) / size;
        if (outside(uv)) continue;
        float circle = circleAt(uv, 0.0);
        if (circle < 0.5) continue;
        float weight = weightOf(tap, circle) * fineShare(circle, maximum);
        // Never wider than the circle itself: what is all but in focus stays sharp.
        if (weight > 0.0) sum += lightAt(uv, footprintLevel(tap.w, circle)) * weight;
    }
    for (int i = 0; middleHeld && i < MIDDLE_TAPS; ++i) {
        vec4 tap = tapAt(i, MIDDLE_TAPS, middle, MIDDLE_POWER);
        vec2 uv = (pixel + tap.xy) / size;
        if (outside(uv)) continue;
        float level = footprintLevel(tap.w, middle);
        float circle = circleAt(uv, level);
        if (circle < 0.5) continue;
        float weight = weightOf(tap, circle) * (1.0 - fineShare(circle, maximum) - wideShare(circle, maximum));
        if (weight > 0.0) sum += lightAt(uv, level) * weight;
    }
    // Sharp pixels (no circle) stay where they are.
    if (ownRadius < 0.5) sum += own;
    // The taps' shares sum to a little over full cover: past it, light behind would be taken away (black specks).
    FragColor = vec4(sum.rgb, min(sum.a, 1.0));
}
