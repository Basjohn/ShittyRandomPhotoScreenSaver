"""Pure Neon Settings regrouping contract: controls move, not their owners or values."""

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.visualizer_mode_settings import require_mode_settings, Slider, Toggle, Colour


def _terms(conditions):
    return (conditions,) if isinstance(conditions[0], str) else conditions


def test_neon_buckets_group_existing_glow_wave_and_material_controls():
    spec = require_mode_settings("shockwave_grid")
    controls = {entry.key: entry for entry in spec.controls}
    expected = {
        "glow": ("glow", "horizon", "water_line_glow_color", "water_line_glow", "shore_glow", "shore_glow_color"),
        "waves": ("water_color", "line_color", "crest_color", "wave_height", "wave_speed", "water_swell", "water_detail", "water_lines", "scroll",
                  "idle", "water_reflection", "water_shine", "water_glint", "water_reaction"),
        "rain": ("rain", "rain_drop", "rain_reaction", "rain_splashes"),
        "reaction": ("terrain_reaction_enabled", "terrain_reaction_strength", "terrain_pulses", "terrain_peaks",
                     "terrain_swell", "terrain_growth", "terrain_growth_shape", "terrain_growth_density",
                     "terrain_growth_region", "terrain_spire_glow", "terrain_spire_glow_color", "terrain_indents",
                     "vertex_trace", "vertex_trace_color", "vertex_trace_start", "vertex_trace_length",
                     "terrain_motion_speed", "terrain_growth_attack", "terrain_growth_release"),
        "render": ("wire_display", "glass_tint", "glass_strength", "glass_roughness",
                   "vertex_color", "vertex_accent_color", "vertex_outline_color", "density", "depth_scale", "contour_lines",
                   "floor", "horizon_thickness"),
    }
    for bucket, suffixes in expected.items():
        assert [entry.key for entry in spec.controls if entry.bucket == bucket] == [
            "shockwave_grid_" + suffix for suffix in suffixes
        ]
    assert set(controls) == set(spec.keys()) and len(controls) == len(spec.keys())
    assert {entry.key for entry in spec.controls if entry.bucket == "sky"} == {
        "shockwave_grid_sky_enabled", "shockwave_grid_sky_strength", "shockwave_grid_sky_color",
        "shockwave_grid_star_color", "shockwave_grid_cloud_color", "shockwave_grid_horizon_color",
        "shockwave_grid_starscape_beat", "shockwave_grid_star_glow_strength", "shockwave_grid_star_glow_reactivity",
        "shockwave_grid_star_glow_color", "shockwave_grid_volumetric_clouds", "shockwave_grid_cloud_coverage",
        "shockwave_grid_cloud_softness", "shockwave_grid_cloud_threads", "shockwave_grid_cloud_scale", "shockwave_grid_cloud_opacity",
        "shockwave_grid_cloud_drift", "shockwave_grid_nebula_enabled", "shockwave_grid_nebula_intensity",
        "shockwave_grid_nebula_scale", "shockwave_grid_nebula_drift", "shockwave_grid_nebula_filaments",
        "shockwave_grid_nebula_dust", "shockwave_grid_nebula_position", "shockwave_grid_star_size", "shockwave_grid_nebula_color_a", "shockwave_grid_nebula_color_b",
    }
    assert {entry.key for entry in spec.controls if entry.bucket == "celestial"} == {
        "shockwave_grid_sun_enabled", "shockwave_grid_sun_mode", "shockwave_grid_sun_color",
        "shockwave_grid_moon_color", "shockwave_grid_moon_style", "shockwave_grid_moon_phase", "shockwave_grid_moon_tilt",
        "shockwave_grid_sun_x",
        "shockwave_grid_sun_y", "shockwave_grid_sun_z", "shockwave_grid_sun_size",
        "shockwave_grid_sun_orbit_enabled", "shockwave_grid_sun_orbit_speed",
        "shockwave_grid_celestial_glow_enabled", "shockwave_grid_celestial_glow_strength",
        "shockwave_grid_celestial_glow_reactivity", "shockwave_grid_celestial_rim_vertices",
        "shockwave_grid_sun_rays_enabled", "shockwave_grid_sun_rays_strength", "shockwave_grid_sun_rays_color",
        "shockwave_grid_sun_rays_length", "shockwave_grid_sun_rays_spread", "shockwave_grid_sun_rays_beams",
    }
    defaults = DEFAULT_SETTINGS["widgets"]["spotify_visualizer"]
    assert all(key in defaults for key in controls)
    assert isinstance(DEFAULT_SETTINGS["ui"]["visualizer_bucket_states"]["shockwave_grid:glow"], bool)
    assert isinstance(controls["shockwave_grid_starscape_beat"], Toggle)
    assert isinstance(controls["shockwave_grid_sun_rays_color"], Colour)
    assert isinstance(controls["shockwave_grid_horizon"], Slider)
    assert spec.bucket("reaction").title == "Terrain Reaction" and not spec.bucket("reaction").advanced
    assert isinstance(controls["shockwave_grid_terrain_reaction_enabled"], Toggle)


def test_visibility_requires_all_parents_without_changing_stored_controls():
    spec = require_mode_settings("shockwave_grid")
    expected = {
        "celestial_glow_enabled": (("shockwave_grid_sun_enabled", True),),
        "celestial_glow_strength": (("shockwave_grid_sun_enabled", True), ("shockwave_grid_celestial_glow_enabled", True)),
        "celestial_glow_reactivity": (("shockwave_grid_sun_enabled", True), ("shockwave_grid_celestial_glow_enabled", True)),
        "sun_rays_enabled": (("shockwave_grid_sun_enabled", True),),
        "sun_rays_strength": (("shockwave_grid_sun_enabled", True), ("shockwave_grid_sun_rays_enabled", True)),
        "sun_rays_color": (("shockwave_grid_sun_enabled", True), ("shockwave_grid_sun_rays_enabled", True)),
        "starscape_beat": (("shockwave_grid_sky_enabled", True),),
        "star_glow_strength": (("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
        "star_glow_reactivity": (("shockwave_grid_sky_enabled", True), ("shockwave_grid_starscape_beat", True)),
    }
    for suffix, pairs in expected.items():
        control = spec.control("shockwave_grid_" + suffix)
        assert _terms(control.when) == pairs
        for key, _ in pairs:
            assert key in spec.keys()  # no shadow owner or unresolved condition
    assert all(key in spec.keys() for key in (
        "shockwave_grid_glow", "shockwave_grid_horizon", "shockwave_grid_water_reflection"
    ))
    for suffix in ("celestial_glow_strength", "sun_rays_strength", "sun_rays_color",
                   "star_glow_strength", "star_glow_reactivity"):
        assert spec.control("shockwave_grid_" + suffix).enabled_when
