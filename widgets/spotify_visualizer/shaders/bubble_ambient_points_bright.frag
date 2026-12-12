#version 460 core
layout(std140, binding = 18) uniform BubbleAmbientPoints {
    float uTexelScale;
    float uSpriteScale;
    float uGlowSpread;
    float uGlowBrightness;   // explicit material input in the opt-in program only
    vec4 uMicroColor;
    vec4 uParticleColor;
    vec2 u_target_px;
};

#define SRPSS_AMBIENT_BRIGHTEN light *= uGlowBrightness;
#include "bubble_ambient_points_frag.glsl"
