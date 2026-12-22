#version 460 core
// Waveform Ribbon (rendering/gl_programs/waveform_shader_files.py): waveform_smoke_fragment for the smoke_mirror pass, its block's members named for it (the arithmetic the body's)
#define SRPSS_NO_EMISSION
#define SRPSS_GL_FORM_TARGET
#define uMvp bursts_mirror_u_mvp
#define uViewport bursts_mirror_u_viewport
#define uSmokeFrame smoke_u_smoke_frame
#define uSmokeLook smoke_u_smoke_look
#define uSmokeColour smoke_u_smoke_colour
#define uEye smoke_mirror_u_eye
#define uMist bursts_mirror_u_mist
#define uMistShape bursts_mirror_u_mist_shape
#define uFogView bursts_mirror_u_fog_view
#define uFogLens bursts_mirror_u_fog_lens
#define uFogRange bursts_mirror_u_fog_range
#include "waveform_smoke_fragment.glsl"
