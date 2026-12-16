#version 460 core
// Waveform Ribbon (rendering/gl_programs/waveform_shader_files.py): waveform_bead_glow_fragment for the bead_glow pass, its block's members named for it (the arithmetic the body's)
#define SRPSS_SCENE_ITEM_ONLY
#define uMvp bursts_u_mvp
#define uViewport bursts_u_viewport
#define uEye beads_u_eye
#define uBeadLook beads_u_bead_look
#define uBeadColour beads_u_bead_colour
#define uBeadGlowColour beads_u_bead_glow_colour
#define uMist bursts_u_mist
#define uMistShape bursts_u_mist_shape
#define uFogView bursts_u_fog_view
#define uFogLens bursts_u_fog_lens
#define uFogRange bursts_u_fog_range
#define uGradeStops bursts_u_grade_stops
#define uGrade bursts_u_grade
#include "waveform_bead_glow_fragment.glsl"
