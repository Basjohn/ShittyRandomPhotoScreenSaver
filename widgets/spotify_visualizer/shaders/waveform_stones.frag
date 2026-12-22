#version 460 core
// Waveform Ribbon (rendering/gl_programs/waveform_shader_files.py): waveform_stones_fragment for the stones pass, its block's members named for it (the arithmetic the body's)
#define SRPSS_SCENE_ITEM_ONLY
#define uMvp floor_u_mvp
#define uViewport floor_u_viewport
#define uPuddles floor_u_puddles
#define uStones floor_u_stones
#define uStoneTiles stones_u_stone_tiles
#define uEye floor_u_eye
#define uBackdrop floor_u_backdrop
#define uAmbient floor_u_ambient
#define uKey floor_u_key
#define uFloor floor_u_floor
#define uMaterial floor_u_material
#define uMirror floor_u_mirror
#define uBound floor_u_bound
#define uPool floor_u_pool
#define uPoolZ floor_u_pool_z
#define uFogLit floor_u_fog_lit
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
#include "waveform_stones_fragment.glsl"
