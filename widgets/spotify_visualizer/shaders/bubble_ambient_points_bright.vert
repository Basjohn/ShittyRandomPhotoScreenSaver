#version 460 core
// Bubble's ambient points (bubble_ambient_gl.py; the native core draws the same file): one instanced quad a point
// (D15 point 5: a strip of 4, the point as the instance), drawn into the ambient target in content coordinates.
#ifdef VULKAN
#define srpssVertexIndex gl_VertexIndex
#define srpssInstanceIndex gl_InstanceIndex
#else
#define srpssVertexIndex gl_VertexID
#define srpssInstanceIndex gl_InstanceID
#endif
//@srpss_conventions
//@srpss_geometry
layout(std140, binding = 18) uniform BubbleAmbientPoints {
    float uTexelScale;
    float uSpriteScale;
    float uGlowSpread;
    float uGlowBrightness;   // explicit material input in the opt-in program only
    vec4 uMicroColor;
    vec4 uParticleColor;
    vec2 u_target_px;    // the ambient target's content size in texels (the native core's member for the drawn target)
};

#define SRPSS_AMBIENT_BRIGHTEN light *= uGlowBrightness;
#include "bubble_ambient_points_vert.glsl"
