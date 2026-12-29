// The defocus step's rule, one text for all its shaders (cmake/compose_shader.cmake splices it in at their marker): which
// taps take a circle, where they stand and how wide they read, and which light the highlight discs draw.
//
// Every number here follows the wide taps' spacing, which grows evenly with the widest circle, and none a mip level's
// texel, which doubles at once (from 4 to 8 pixels on a card 2144 pixels high). Bands cut by the texel left a ring of
// light a little out of focus to taps twice as far apart as they read, a row of discs, on every card a little below such
// a step (until 29 Dec 2026). tests/test_defocus_rule.py holds the ring's evenness over the heights by this text.
const float DEFOCUS_PI = 3.14159265;
const int WIDE_TAPS = 64;       // rendering/gl_programs/scene3d_defocus.py DEFOCUS_TAPS: the read level is the mode's by it
const int MIDDLE_TAPS = 32;
const int FINE_TAPS = 32;
// How the taps thin out from the middle (tapAt): a half is even. A tap r pixels away is seen only by circles wider than r,
// so the small circles need theirs close and the wide ones lose little.
const float WIDE_POWER = 0.6;
const float MIDDLE_POWER = 0.6;
const float FINE_POWER = 0.8;
const float FOOTPRINT = 1.25;   // a tap reads this much wider than the square it stands for: neighbours overlap a little

// The side of the square a wide tap stands for (pixels).
float tapSpacing(float maximum) { return maximum * sqrt(DEFOCUS_PI / float(WIDE_TAPS)); }

// The fine taps take the circles up to about one spacing, the middle ones up to about two, the wide ones the rest. A band
// goes over into the next in its last quarter; the three shares make one.
const float BAND_FROM = 0.75;
float fineRadius(float maximum) { return min(maximum, max(0.9 * tapSpacing(maximum), 4.0)); }
float middleRadius(float maximum) { return min(maximum, max(1.85 * tapSpacing(maximum), 20.0 / 3.0)); }
float fineShare(float circle, float maximum) {
    float radius = fineRadius(maximum);
    return 1.0 - smoothstep(BAND_FROM * radius, radius, circle);
}
float wideShare(float circle, float maximum) {
    float radius = middleRadius(maximum);
    return smoothstep(BAND_FROM * radius, radius, circle);
}

// Tap i of a set over a disc: the way from the pixel, its length, and the area the tap stands for (the disc's area grows
// by the tap's own number to twice the power, so this is its rise from one tap to the next).
vec4 tapAt(int i, int taps, float radius, float power) {
    float number = float(i) + 0.5;
    float r = radius * pow(number / float(taps), power);
    float a = float(i) * 2.39996323;
    return vec4(cos(a) * r, -sin(a) * r, r, DEFOCUS_PI * 2.0 * power * r * r / number);
}
// The mip level, between two of them as a rule, whose texel is as wide as such a tap reads: never wider than `widest`.
float footprintLevel(float area, float widest) {
    return log2(clamp(FOOTPRINT * sqrt(area), 1.0, max(widest, 1.0)));
}
// The wide taps read the clip, one texture of the read level's size, so the clip itself is spread as wide as they read: by
// a tent of three texels laid twice, this much of it on either neighbour (the variance the texel lacks).
float clipSpread(float maximum, int level) {
    float wide = FOOTPRINT * tapSpacing(maximum) / exp2(float(level));
    return clamp((wide * wide - 1.0) / 16.0, 0.0, 1.0 / 3.0);
}
// The farthest from its pixel that a tap finds a circle: its disc, then the linear filter at the level it reads there.
float farthestRead(float maximum, int level) {
    float middle = middleRadius(maximum);
    float coarsest = ceil(footprintLevel(tapAt(MIDDLE_TAPS - 1, MIDDLE_TAPS, middle, MIDDLE_POWER).w, maximum));
    return max(maximum + 1.5 * exp2(float(level)), middle + 1.5 * exp2(coarsest)) + 1.0;
}

// A highlight is light above its surroundings (the mean two levels coarser) and above the floor. What is above goes to the
// discs as far as the wide taps take the circle; the fine and the middle taps gather the light whole.
float brightness(vec3 light) { return dot(light, vec3(0.2126, 0.7152, 0.0722)); }
float highlightLimit(sampler2D colour, ivec2 texel, int level, float floorLevel) {
    vec2 uv = (vec2(texel) + 0.5) / vec2(textureSize(colour, level));
    return max(floorLevel, brightness(textureLod(colour, uv, float(level + 2)).rgb));
}
// A disc stands for all the light of a texel, so its edge falls over as much as a tap reads: a row of them is an even band.
float discEdge(float maximum) { return max(FOOTPRINT * tapSpacing(maximum), 1.0); }
