"""Forward-only cleanup for retired visualizer modes."""
from __future__ import annotations

from typing import Any, Dict, Mapping


# Sine Waves retired 2026-11-05: a saved Sine selection becomes the default mode, its activation
# leaf and Custom snapshot are dropped, and every sine_* setting leaves the section.
RETIRED_VISUALIZER_MODE_IDS = frozenset({"blob", "sine_wave"})
#: One row that became others: they start from what it was set to (``visualizer_migrations``), then it goes like every retired
#: key. Splashes became kicks' and snares' own (22 Dec 2026); the windows pulse with the drums, no longer with the voice (24 Dec).
SPLIT_VISUALIZER_KEYS = {
    "concrete_rain_strike_size": ("concrete_rain_kick_size", "concrete_rain_snare_size"),
    "concrete_rain_window_voice": ("concrete_rain_window_beat",),
}
RETIRED_VISUALIZER_KEYS = frozenset({
    *SPLIT_VISUALIZER_KEYS,
    # What moved Concrete Rain's lamps up and down, retired 23 Dec 2026: a lamp that dims while music plays reads as
    # blinking eyes. A lamp gives its whole light always; Lamp Pulse comes on top of it.
    "concrete_rain_hit_light", "concrete_rain_voice_light", "concrete_rain_kick_light", "concrete_rain_snare_light",
    # Waveform's Adaptive Response (a remembered-peak gain), retired 7 Nov 2026: the response is memoryless (operator:
    # "Adaptivity is the enemy"); saved profiles, custom presets and exports drop it.
    'waveform_ribbon_adaptive_response',
    # Waveform's sensitivity and noise-floor analysis settings, retired 8 Nov 2026: it reads only raw lanes ahead of
    # that stage, so they never changed what it shows (they had been owned but hidden since 6 Nov). Saved profiles,
    # custom presets and exports drop them; Input Gain is Waveform's sensitivity.
    'waveform_ribbon_adaptive_sensitivity',
    'waveform_ribbon_sensitivity',
    'waveform_ribbon_dynamic_floor',
    'waveform_ribbon_manual_floor',
    # Rejected Waveform bank/fringe and independent floor haze; one new atmosphere replaces them.
    'waveform_ribbon_fog_billows',
    'waveform_ribbon_fog_fringe',
    'waveform_ribbon_fog_edge',
    'waveform_ribbon_fog_smoothing',
    'waveform_ribbon_fog_haze',
    'waveform_ribbon_fog_sides',
    'waveform_ribbon_floor_mist_enabled',
    'waveform_ribbon_floor_mist_thickness',
    'waveform_ribbon_floor_mist_reflection',
    "waveform_ribbon_strand_lifetime",  # Rejected timer expiry: strands persist with their travelling roots.
    "shockwave_grid_allow_overflow",  # Neon Lake is always inside its bordered card.
    "shockwave_grid_terrain_reactivity",  # Growth; superseded by the Terrain Reaction bucket (2026-10-16).
    "shockwave_grid_splashes",  # Droplets on heavy hits: rejected by the operator (2026-11-05) as out of place.
    "preset_blob",
    "preset_sine_wave",
    # Rejected smooth-Sphere representation controls. The experimental mode
    # survives as Voxel Sphere, but these owned keys do not.
    "sphere_antialiasing",
    "sphere_shadow_strength",
    "sphere_rainbow_enabled",
    "sphere_rainbow_speed",
    # Rejected Voxel-Sphere history effect; superseded by no effect, not shared Rainbow.
    "sphere_rainbow_ghosting",
    "sphere_idle_motion",
    "sphere_surface_detail",
    "sphere_bass_response",
    "sphere_mid_response",
    "sphere_high_response",
    "sphere_energy_curve",
    # Superseded accepted-Voxel-Sphere response controls. Normal migration first
    # maps these to Fragment Strength + Particle Distance; this retired-key seam
    # then guarantees no old authority survives in canonical state.
    "sphere_deformation",
    "sphere_bump_reactivity",
    # The Oscilloscope before its 2026-10-11 rework (six fixed lines, line ghosting, the shared
    # Rainbow and bar colours it never drew, the old width reaction and the analysis controls it no
    # longer consumes). The rework's keys are all new names, so nothing of the old look survives.
    "osc_ghost_decay", "osc_ghost_intensity", "osc_ghosting_enabled",
    "osc_ghost_line2_enabled", "osc_ghost_line3_enabled", "osc_ghost_line4_enabled",
    "osc_ghost_line5_enabled", "osc_ghost_line6_enabled",
    "osc_glow_color", "osc_glow_enabled", "osc_glow_intensity", "osc_glow_reactivity", "osc_reactive_glow",
    "osc_line_color", "osc_line2_color", "osc_line3_color", "osc_line4_color", "osc_line5_color",
    "osc_line6_color", "osc_line2_glow_color", "osc_line3_glow_color", "osc_line4_glow_color",
    "osc_line5_glow_color", "osc_line6_glow_color",
    "osc_line_amplitude", "osc_line_count", "osc_line_dim", "osc_line_offset_bias", "osc_smoothing",
    "osc_speed", "osc_vertical_shift",
    "oscilloscope_agc_strength", "oscilloscope_bar_border_color", "oscilloscope_bar_border_opacity",
    "oscilloscope_bar_fill_color", "oscilloscope_dynamic_range_enabled", "oscilloscope_kick_lane_gain",
    "oscilloscope_rainbow_enabled", "oscilloscope_rainbow_speed", "oscilloscope_transient_pulse_gain",
    "oscilloscope_transient_width_mix", "osc_sensitivity", "oscilloscope_transient_clamp",
    # Spectrum fill/border link state: serialized but never read by any UI or
    # renderer; Fill and Border stay independent controls (2026-10-24, SC3).
    "spectrum_link_fill_border",
    # Orthographic camera projection retired 5 Nov 2026 (operator): Perspective is the only framed
    # projection, so the per-mode choice is gone and a saved Orthographic resolves to Perspective.
    "waveform_ribbon_camera_projection",
    "extruded_bubble_camera_projection",
    # Extruded Bubble's Hero Shell (one large near-lens bubble) and its Hero Across / Hero Height placement, retired
    # 14 Nov 2026 at the operator's request: saved profiles, custom presets and exports drop them.
    "extruded_bubble_hero_shell",
    "extruded_bubble_hero_across",
    "extruded_bubble_hero_height",
    # Spline Curve's Enable Ghosting, Ghost Opacity and Ghost Decay, retired 28 Dec 2026: no picture ever changed with
    # them, and the mode was accepted without a ghost.
    "devcurve_ghosting_enabled", "devcurve_ghost_alpha", "devcurve_ghost_decay",
    # The layer Spline Curve's old Settings page edited: read by nothing, retired 28 Dec 2026.
    "devcurve_active_layer",
    # Bubble's and Spline Curve's bar colours: only Spectrum and Extruded Spectrum have bars, retired 28 Dec 2026.
    "bubble_bar_fill_color", "bubble_bar_border_color", "bubble_bar_border_opacity",
    "devcurve_bar_fill_color", "devcurve_bar_border_color", "devcurve_bar_border_opacity",
})
RETIRED_VISUALIZER_PREFIXES = ("blob_", "sine_", "sinewave_")


def strip_retired_visualizer_settings(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Migrate retired selections and remove their owned settings.

    Both section-local and dotted mappings pass through this helper in the load migrations
    (``core.settings.visualizer_migrations``): a stored profile, an import, a preset file.
    """
    if not isinstance(data, Mapping):
        return {}

    cleaned: Dict[str, Any] = {}
    dotted_prefix = f"{prefix}."
    for key, value in data.items():
        key_text = str(key)
        leaf = key_text[len(dotted_prefix):] if key_text.startswith(dotted_prefix) else key_text
        if leaf in RETIRED_VISUALIZER_KEYS or leaf.startswith(RETIRED_VISUALIZER_PREFIXES):
            continue
        if leaf == "mode" and str(value or "").strip().lower() in RETIRED_VISUALIZER_MODE_IDS:
            from core.settings.visualizer_mode_registry import get_default_visualizer_mode_id

            cleaned[key] = get_default_visualizer_mode_id()
            continue
        if leaf == "mode_activation" and isinstance(value, Mapping):
            cleaned[key] = {
                mode_id: enabled for mode_id, enabled in value.items()
                if not is_retired_visualizer_mode(mode_id)
            }
            continue
        cleaned[key] = value
    return cleaned


def is_retired_visualizer_mode(mode_key: object) -> bool:
    """Whether a mode id (or a flat ``mode.leaf`` Custom-cache key) names a retired mode."""
    return str(mode_key or "").partition(".")[0].strip().lower() in RETIRED_VISUALIZER_MODE_IDS


def strip_retired_visualizer_custom_cache(cache: Mapping[str, Any]) -> Dict[str, Any]:
    """Drop retired modes' Custom snapshots (nested ``mode`` or flat ``mode.leaf`` entries).

    A retired mode has no slot to restore into; its snapshot is discarded rather
    than failing the whole user-owned cache as an unknown entry.
    """
    return {key: value for key, value in cache.items() if not is_retired_visualizer_mode(key)}
