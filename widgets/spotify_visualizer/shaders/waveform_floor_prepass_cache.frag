#version 460 core
// Waveform Ribbon (rendering/gl_programs/waveform_shader_files.py): waveform_floor_fragment for the floor_prepass_cache pass, its block's members named for it (the arithmetic the body's)
#define SRPSS_NO_EMISSION
#define SRPSS_NO_DEPTH
#define SRPSS_GL_FORM_TARGET
#define SRPSS_NO_WATER
#define SRPSS_PREPASS
#define SRPSS_PREPASS_CACHE
#define uViewport floor_prepass_u_viewport
#define uFloorGive floor_u_floor_give
#define uMvp floor_u_mvp
#define uFloorInverseMvp floor_u_floor_inverse_mvp
#define uEye floor_u_eye
#define uFlat floor_u_flat
#define uFogLit floor_u_fog_lit
#define uBackdrop floor_u_backdrop
#define uAmbient floor_u_ambient
#define uFloorTint floor_u_floor_tint
#define uFloor floor_u_floor
#define uFloorTone floor_u_floor_tone
#define uRipple floor_u_ripple
#define uStreak floor_u_streak
#define uHot floor_u_hot
#define uMaterial floor_u_material
#define uMaterialShape floor_u_material_shape
#define uPool floor_u_pool
#define uPoolZ floor_u_pool_z
#define uColumn floor_u_column
#define uBound floor_u_bound
#define uSpecMode floor_prepass_u_spec_mode
#define uForward floor_u_forward
#define uFloorGiveLook floor_u_floor_give_look
#define uKey floor_u_key
#define uShadowLight floor_u_shadow_light
#define uShadowRead floor_u_shadow_read
#define uMirror floor_u_mirror
#define uStones floor_u_stones
#define uPuddles floor_u_puddles
#define uRippleDrift floor_u_ripple_drift
#define uFloorCache floor_u_floor_cache
#define uFieldOrigin floor_u_field_origin
#define uFieldSide floor_u_field_side
#define uGradeStops floor_u_grade_stops
#define uGrade floor_u_grade
#define uBodySpan floor_u_body_span
#define uBodyShape floor_u_body_shape
#define uMist floor_u_mist
#define uMistShape floor_u_mist_shape
#define uFogView floor_u_fog_view
#define uFogLens floor_u_fog_lens
#define uFogRange floor_u_fog_range
#define uReflectionLook floor_u_reflection_look
#define uReflectionContact floor_u_reflection_contact
#include "waveform_floor_fragment.glsl"
