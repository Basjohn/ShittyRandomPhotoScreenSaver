#version 440
// The depth a capture copied, read: the core makes that copy only while a pass of the program reads it (ABI 82).
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_captured_depth;
void main() { colour = vec4(texelFetch(u_captured_depth, ivec2(gl_FragCoord.xy), 0).r, 0.0, 0.0, 1.0); }
