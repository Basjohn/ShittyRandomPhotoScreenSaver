#version 440
// A scene target's capture without its depth (scene_capture.frag's colour half, the same texels): what a capture draws
// while no pass of the program samples "<target>.capture_depth" (native/core/src/scene_targets.h captureDepthRead).
#define SRPSS_NATIVE_CORE
#define SRPSS_CONVENTIONS_FRAGMENT
//@srpss_conventions

layout(location = 0) out vec4 Colour;

layout(binding = 1) uniform sampler2D uColour;

void main()
{
    Colour = texelFetch(uColour, fragTexel(textureSize(uColour, 0)), 0);   // the capture is the scene's size
}
