"""Shared visualizer settings contract helpers.

This module centralizes visualizer technical-key normalization so runtime
settings, SST-shaped mappings, and future per-mode key additions all converge
on one resolution path. Shared/global technical keys are legacy migration
inputs only; canonical runtime and persisted payloads are mode-owned.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
import sys
from typing import Any, Dict

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, get_owned_mode_setting_keys

# Retired shared/global technical defaults are compatibility signatures only.
# They describe the old global-settings shape for migration helpers; they are
# deliberately NOT current product defaults and must never feed live runtime.
_LEGACY_GLOBAL_MIGRATION_BASELINES: dict[str, Any] = {
    "bar_count": 32,
    "adaptive_sensitivity": True,
    "sensitivity": 1.0,
    "dynamic_floor": True,
    "manual_floor": 0.12,
    "dynamic_range_enabled": False,
    "agc_strength": 0.5,
    "input_gain": 1.0,
    "kick_lane_gain": 1.0,
    "transient_pulse_gain": 1.0,
    "transient_clamp": 1.5,
    "audio_block_size": 0,
}

LEGACY_GLOBAL_TECHNICAL_KEYS: tuple[str, ...] = tuple(_LEGACY_GLOBAL_MIGRATION_BASELINES.keys())
LEGACY_GLOBAL_SHARED_VISUAL_KEYS: tuple[str, ...] = (
    "bar_fill_color",
    "bar_border_color",
    "bar_border_opacity",
    "ghosting_enabled",
    "ghost_alpha",
    "ghost_decay",
)

PER_MODE_BASELINE_KEYS: tuple[tuple[str, Callable[[Any], Any]], ...] = (
    ("dynamic_floor", bool),
    ("manual_floor", float),
    ("dynamic_range_enabled", bool),
    ("agc_strength", float),
    ("input_gain", float),
    ("kick_lane_gain", float),
    ("transient_pulse_gain", float),
    ("transient_clamp", float),
    ("audio_block_size", int),
    ("adaptive_sensitivity", bool),
    ("sensitivity", float),
    ("bar_count", int),
)

SPECIAL_PER_MODE_KEYS: tuple[tuple[str, str, str, Callable[[Any], Any]], ...] = (
    ("spectrum", "lane_transient_mix", "spectrum_lane_transient_mix", float),
    ("extruded_spectrum", "lane_transient_mix", "extruded_spectrum_lane_transient_mix", float),
    ("bubble", "transient_mix_bass", "bubble_transient_mix_bass", float),
    ("bubble", "transient_mix_vocal", "bubble_transient_mix_vocal", float),
)


# Schema 10 introduced independent Extruded ownership, but its fresh/default
# profile was accidentally seeded from generic technical defaults instead of the
# Spectrum preset it had actually consumed before the ownership split.  This
# signature is intentionally narrow: only the generated schema-10 bundle is
# repaired.  Any user-authored deviation prevents wholesale classification, and
# individual changed values are never overwritten.
_SCHEMA10_EXTRUDED_PROFILE: dict[str, Any] = {
    "extruded_spectrum_adaptive_sensitivity": True,
    "extruded_spectrum_agc_strength": 0.5,
    "extruded_spectrum_audio_block_size": 512,
    "extruded_spectrum_bar_count": 33,
    "extruded_spectrum_drop_speed": 1.0,
    "extruded_spectrum_dynamic_range_enabled": False,
    "extruded_spectrum_ghost_alpha": 0.4,
    "extruded_spectrum_ghost_decay": 0.35,
    "extruded_spectrum_input_gain": 1.0,
    "extruded_spectrum_kick_lane_gain": 1.0,
    "extruded_spectrum_lane_strengths_linear": {
        "Bass": 0.8, "Hi-Mid": 0.8, "Low-Mid": 0.7, "Treble": 1.0, "Vocal": 0.64,
    },
    "extruded_spectrum_lane_strengths_mirrored": {
        "Bass": 0.8, "Low-Mid": 0.7, "Mid": 0.6, "Vocal": 0.64,
    },
    "extruded_spectrum_manual_floor": 0.12,
    "extruded_spectrum_notch_positions_linear": [
        [0.0, "Bass"], [0.24, "Low-Mid"], [0.46, "Vocal"], [0.72, "Hi-Mid"], [1.0, "Treble"],
    ],
    "extruded_spectrum_notch_positions_mirrored": [
        [0.0, "Mid"], [0.3, "Vocal"], [0.65, "Low-Mid"], [1.0, "Bass"],
    ],
    "extruded_spectrum_profile_floor": 0.12,
    "extruded_spectrum_sensitivity": 0.4,
    "extruded_spectrum_shape_nodes": [
        [0.0, 0.4], [0.35, 0.75], [0.65, 0.55], [1.0, 0.8],
    ],
    "extruded_spectrum_transient_clamp": 1.5,
    "extruded_spectrum_wave_amplitude": 0.5,
}
_SCHEMA10_EXTRUDED_PROMOTED_SUFFIXES = (
    "visual_smoothing_enabled", "visual_smoothing",
    "ghosting_enabled", "ghost_alpha", "ghost_decay",
    "mirrored", "shape_nodes", "notch_positions_mirrored",
    "notch_positions_linear", "lane_strengths_mirrored",
    "lane_strengths_linear", "wave_amplitude", "profile_floor",
    "drop_speed", "bar_fill_color", "bar_border_color",
    "bar_border_opacity", "dynamic_floor", "manual_floor",
    "dynamic_range_enabled", "agc_strength", "input_gain",
    "kick_lane_gain", "transient_pulse_gain", "transient_clamp",
    "audio_block_size", "adaptive_sensitivity", "sensitivity",
    "bar_count", "lane_transient_mix", "solid_bar_hysteresis_enabled",
)

_SCHEMA10_EXTRUDED_SIGNATURE = (
    "extruded_spectrum_audio_block_size",
    "extruded_spectrum_bar_count",
    "extruded_spectrum_agc_strength",
    "extruded_spectrum_input_gain",
    "extruded_spectrum_sensitivity",
    "extruded_spectrum_wave_amplitude",
    "extruded_spectrum_profile_floor",
    "extruded_spectrum_drop_speed",
)


def repair_schema10_extruded_owned_profile(data: Mapping[str, Any] | None) -> Dict[str, Any]:
    """Repair only the accidentally generated schema-10 Extruded profile.

    The ownership migration must preserve user-authored Custom snapshots.  We
    therefore classify the stale bundle only when every high-signal technical
    anchor still equals the old generated value.  Once classified, each field
    is replaced only if *that field* still equals its old generated value.
    User edits survive, while untouched generated values move to the canonical
    frozen pre-migration baseline.
    """

    if not isinstance(data, Mapping):
        return {}
    repaired = deepcopy(dict(data))
    if not all(
        key in repaired and repaired[key] == _SCHEMA10_EXTRUDED_PROFILE[key]
        for key in _SCHEMA10_EXTRUDED_SIGNATURE
    ):
        return repaired

    for key, stale in _SCHEMA10_EXTRUDED_PROFILE.items():
        if repaired.get(key) == stale:
            repaired[key] = deepcopy(require_canonical_default(f"widgets.spotify_visualizer.{key}"))
    # Schema 10 still borrowed the rest of this response profile from Spectrum.
    # Once the generated bundle is recognized, every *missing* newly-owned field
    # is frozen from Extruded's canonical migration baseline.  Never consult the
    # current Organs preset here: Organs is user-tunable product state and is not
    # a historical migration oracle. Existing explicit Extruded keys remain
    # authoritative, including real user edits.
    for suffix in _SCHEMA10_EXTRUDED_PROMOTED_SUFFIXES:
        key = f"extruded_spectrum_{suffix}"
        repaired.setdefault(
            key,
            deepcopy(require_canonical_default(f"widgets.spotify_visualizer.{key}")),
        )
    return repaired


def migrate_profile_lender_owned_settings(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Promote old borrowed profile values into new per-mode owners once.

    A descriptor may name a ``profile_migration_source_mode`` after it stops
    borrowing that profile at runtime.  This bridge uses the source mode's
    resolved curated preset only at the persisted-input boundary, writes the
    new owner's keys, and never leaves a live dependency on another mode's
    selected preset.
    """

    if not isinstance(data, Mapping):
        return {}

    from core.settings.visualizer_mode_registry import (
        get_owned_mode_setting_keys,
        iter_all_visualizer_mode_descriptors,
    )

    migrated = dict(data)
    scoped_prefix = f"{prefix}."
    descriptors = tuple(
        descriptor
        for descriptor in iter_all_visualizer_mode_descriptors()
        if str(getattr(descriptor, "profile_migration_source_mode", "")).strip()
    )
    # This function is also reached while visualizer_presets is importing its
    # curated tree.  With no active bridge there is nothing to resolve, and
    # importing that partially-initialized module would be a false cycle.
    if not descriptors:
        return migrated

    def present(key: str) -> bool:
        return key in migrated or f"{scoped_prefix}{key}" in migrated

    def read(key: str) -> Any:
        if key in migrated:
            return migrated[key]
        dotted = f"{scoped_prefix}{key}"
        if dotted in migrated:
            return migrated[dotted]
        return require_canonical_default(f"{prefix}.{key}")

    migration_targets: list[tuple[Any, str, set[str]]] = []
    for descriptor in descriptors:
        source_mode = str(
            getattr(descriptor, "profile_migration_source_mode", "")
        ).strip().lower()
        if not source_mode:
            continue

        suffixes: set[str] = set()
        if bool(descriptor.technical_controls):
            suffixes.update(get_owned_mode_setting_keys(descriptor.mode_id, "technical"))
        if descriptor.mode_id == "extruded_spectrum" and source_mode == "spectrum":
            suffixes.add("lane_transient_mix")
        if bool(getattr(descriptor, "spectrum_shape_controls", False)):
            suffixes.update(
                {
                    "mirrored",
                    "shape_nodes",
                    "notch_positions_mirrored",
                    "notch_positions_linear",
                    "lane_strengths_mirrored",
                    "lane_strengths_linear",
                    "wave_amplitude",
                    "profile_floor",
                    "drop_speed",
                    "visual_smoothing_enabled",
                    "visual_smoothing",
                    "solid_bar_hysteresis_enabled",
                }
            )
        if bool(getattr(descriptor, "spectrum_ghost_controls", False)):
            suffixes.update({"ghosting_enabled", "ghost_alpha", "ghost_decay"})
        suffixes.update(get_owned_mode_setting_keys(descriptor.mode_id, "shared_bar"))
        analysis_key = descriptor.analysis_notch_setting
        if not descriptor.lender_preset_resolved:
            # The old Sphere borrowed RAW source state, including its selected
            # notch record. Do this before importing the curated catalog.
            for suffix in suffixes:
                target_key = f"{descriptor.mode_id}_{suffix}"
                if not present(target_key):
                    migrated[target_key] = deepcopy(read(f"{source_mode}_{suffix}"))
            if analysis_key and not present(analysis_key):
                from core.settings.sphere_analysis_contract import normalize_sphere_analysis_notches
                selected = "mirrored" if read(f"{source_mode}_mirrored") else "linear"
                migrated[analysis_key] = normalize_sphere_analysis_notches(read(f"{source_mode}_notch_positions_{selected}"))
            continue
        if any(not present(f"{descriptor.mode_id}_{suffix}") for suffix in suffixes):
            migration_targets.append((descriptor, source_mode, suffixes))

    # Canonical defaults already contain every owned key. Avoid importing the
    # curated preset catalog while normalising those defaults, because the
    # catalog itself depends on the resolved defaults.
    if not migration_targets:
        return migrated

    preset_module = sys.modules.get("core.settings.visualizer_presets")
    if preset_module is not None and (not hasattr(preset_module, "apply_preset_to_config")
                                      or getattr(preset_module, "_catalogue_build_depth", lambda: 0)()):
        # Curated presets are normalised while their module builds the catalog
        # (at import, and at every rebuild: a lender whose own catalogue is not
        # built yet must not be consulted, 1C.1). They are already authored under
        # their own namespace, and persisted user input reaches this bridge after
        # the catalog is complete.
        return migrated

    from core.settings.visualizer_presets import (
        apply_preset_to_config,
        resolve_preset_index_from_mapping,
    )

    for descriptor, source_mode, suffixes in migration_targets:
        source_index = resolve_preset_index_from_mapping(
            source_mode, migrated, prefix=prefix
        )
        source_values = dict(apply_preset_to_config(source_mode, source_index, dict(migrated)))
        for suffix in suffixes:
            target_key = f"{descriptor.mode_id}_{suffix}"
            if present(target_key):
                continue
            source_key = f"{source_mode}_{suffix}"
            if suffix == "solid_bar_hysteresis_enabled":
                source_value = normalize_spectrum_render_mode(
                    source_values.get(f"{source_mode}_render_mode", read(f"{source_mode}_render_mode")),
                    str(require_canonical_default(f"{prefix}.{source_mode}_render_mode")),
                ) == "bars"
            else:
                source_value = source_values[source_key] if source_key in source_values else read(source_key)
            # The former 3D implementation ignored Spectrum's fill alpha and
            # therefore rendered existing borrowed profiles as opaque. Its new
            # owned fill is now consumed by the shader, so preserve that
            # accepted appearance while promoting only a missing old key. An
            # explicitly persisted Extruded RGBA value remains authoritative.
            if (
                descriptor.mode_id == "extruded_spectrum"
                and suffix == "bar_fill_color"
                and isinstance(source_value, (list, tuple))
                and len(source_value) >= 3
            ):
                source_value = [*source_value[:3], 255]
            migrated[target_key] = deepcopy(source_value)

    return migrated

_SPECTRUM_RENDER_MODE_ALIASES: dict[str, str] = {
    "segment": "segment",
    "segments": "segment",
    "segmented": "segment",
    "bars": "bars",
    "bar": "bars",
    "single_piece": "bars",
    "singlepiece": "bars",
    "solid": "bars",
    "curve": "curve",
    "spline": "curve",
    "well": "curve",
}


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return bool(value)


def _coerce_int(value: Any, fallback: int) -> int:
    try:
        if isinstance(value, bool):
            return int(value)
        return int(value)
    except (TypeError, ValueError):
        return int(fallback)


def _coerce_float(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


def normalize_spectrum_render_mode(value: Any, fallback: str = "bars") -> str:
    """Normalize authored/runtime Spectrum render-mode values."""
    normalized = str(value).strip().lower()
    if not normalized:
        return fallback
    return _SPECTRUM_RENDER_MODE_ALIASES.get(normalized, fallback)


def resolve_spectrum_render_mode(
    read_value: Callable[[str, Any], Any],
    *,
    fallback: str = "bars",
) -> str:
    """Resolve Spectrum render mode from canonical or legacy input.

    ``fallback`` is supplied by current product callers from canonical defaults.
    The built-in value exists only for compatibility/migration callers that do
    not have a current defaults authority in scope.
    """
    explicit = read_value("spectrum_render_mode", None)
    if explicit is not None:
        return normalize_spectrum_render_mode(explicit)

    legacy = read_value("spectrum_single_piece", None)
    if legacy is not None:
        return "bars" if _coerce_bool(legacy) else "segment"

    return normalize_spectrum_render_mode(fallback, "bars")


def resolve_spectrum_unique_colors(
    read_value: Callable[[str, Any], Any],
    *,
    fallback: bool = True,
) -> bool:
    """Resolve Spectrum unique-colour behavior from canonical or legacy input."""
    explicit = read_value("spectrum_unique_colors", None)
    if explicit is not None:
        return _coerce_bool(explicit)

    legacy = read_value("spectrum_rainbow_per_bar", None)
    if legacy is not None:
        return _coerce_bool(legacy)

    global_legacy = read_value("rainbow_per_bar", None)
    if global_legacy is not None:
        return _coerce_bool(global_legacy)

    return bool(fallback)


def resolve_visualizer_baselines(read_value: Callable[[str, Any], Any]) -> dict[str, Any]:
    """Resolve legacy shared technical values for visualizer migration only."""
    return {
        "bar_count": _coerce_int(read_value("bar_count", _LEGACY_GLOBAL_MIGRATION_BASELINES["bar_count"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["bar_count"]),
        "adaptive_sensitivity": _coerce_bool(
            read_value("adaptive_sensitivity", _LEGACY_GLOBAL_MIGRATION_BASELINES["adaptive_sensitivity"])
        ),
        "sensitivity": _coerce_float(read_value("sensitivity", _LEGACY_GLOBAL_MIGRATION_BASELINES["sensitivity"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["sensitivity"]),
        "dynamic_floor": _coerce_bool(read_value("dynamic_floor", _LEGACY_GLOBAL_MIGRATION_BASELINES["dynamic_floor"])),
        "manual_floor": _coerce_float(read_value("manual_floor", _LEGACY_GLOBAL_MIGRATION_BASELINES["manual_floor"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["manual_floor"]),
        "dynamic_range_enabled": _coerce_bool(
            read_value("dynamic_range_enabled", _LEGACY_GLOBAL_MIGRATION_BASELINES["dynamic_range_enabled"])
        ),
        "agc_strength": _coerce_float(read_value("agc_strength", _LEGACY_GLOBAL_MIGRATION_BASELINES["agc_strength"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["agc_strength"]),
        "input_gain": _coerce_float(read_value("input_gain", _LEGACY_GLOBAL_MIGRATION_BASELINES["input_gain"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["input_gain"]),
        "kick_lane_gain": _coerce_float(read_value("kick_lane_gain", _LEGACY_GLOBAL_MIGRATION_BASELINES["kick_lane_gain"]), _LEGACY_GLOBAL_MIGRATION_BASELINES["kick_lane_gain"]),
        "transient_pulse_gain": _coerce_float(
            read_value("transient_pulse_gain", _LEGACY_GLOBAL_MIGRATION_BASELINES["transient_pulse_gain"]),
            _LEGACY_GLOBAL_MIGRATION_BASELINES["transient_pulse_gain"],
        ),
        "transient_clamp": _coerce_float(
            read_value("transient_clamp", _LEGACY_GLOBAL_MIGRATION_BASELINES["transient_clamp"]),
            _LEGACY_GLOBAL_MIGRATION_BASELINES["transient_clamp"],
        ),
        "audio_block_size": _coerce_int(
            read_value("audio_block_size", _LEGACY_GLOBAL_MIGRATION_BASELINES["audio_block_size"]),
            _LEGACY_GLOBAL_MIGRATION_BASELINES["audio_block_size"],
        ),
    }


def build_visualizer_mode_kwargs(
    read_per_mode_value: Callable[[str, str, Any], Any],
    baselines: Mapping[str, Any],
) -> Dict[str, Any]:
    """Build per-mode technical kwargs, using legacy shared values only as sparse migration fallback."""
    kwargs: Dict[str, Any] = {}
    for mode in VISUALIZER_MODE_IDS:
        for key, coerce in PER_MODE_BASELINE_KEYS:
            if key not in get_owned_mode_setting_keys(mode, "technical"):
                continue
            fallback = baselines.get(key, _LEGACY_GLOBAL_MIGRATION_BASELINES.get(key))
            raw = read_per_mode_value(mode, key, fallback)
            if coerce is bool:
                kwargs[f"{mode}_{key}"] = _coerce_bool(raw)
            elif coerce is int:
                kwargs[f"{mode}_{key}"] = _coerce_int(raw, int(fallback))
            elif coerce is float:
                kwargs[f"{mode}_{key}"] = _coerce_float(raw, float(fallback))
            else:
                kwargs[f"{mode}_{key}"] = coerce(raw)

    for mode, key, output_key, coerce in SPECIAL_PER_MODE_KEYS:
        # Special per-mode controls never existed as retired shared/global keys.
        # Their missing-value authority is therefore the current canonical
        # product default, not a compatibility literal in this contract module.
        fallback = require_canonical_default(
            f"widgets.spotify_visualizer.{output_key}"
        )
        raw = read_per_mode_value(mode, key, fallback)
        if coerce is bool:
            kwargs[output_key] = _coerce_bool(raw)
        elif coerce is int:
            kwargs[output_key] = _coerce_int(raw, int(fallback))
        elif coerce is float:
            kwargs[output_key] = _coerce_float(raw, float(fallback))
        else:
            kwargs[output_key] = coerce(raw)
    return kwargs


def migrate_legacy_global_technical_keys(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Promote retired global technical keys into missing per-mode keys once.

    This helper is for normalization/repair/import flows only. Live runtime
    resolution must not read the legacy global keys after normalization.
    """
    if not isinstance(data, Mapping):
        return {}

    migrated = dict(data)
    scoped_prefix = f"{prefix}."
    shared_values: dict[str, Any] = {}

    for key in LEGACY_GLOBAL_TECHNICAL_KEYS:
        if key in migrated:
            shared_values[key] = migrated[key]
        dotted_key = f"{scoped_prefix}{key}"
        if dotted_key in migrated and key not in shared_values:
            shared_values[key] = migrated[dotted_key]

    if not shared_values:
        return migrated

    for mode in VISUALIZER_MODE_IDS:
        for key, _coerce in PER_MODE_BASELINE_KEYS:
            if key not in get_owned_mode_setting_keys(mode, "technical"):
                continue
            if key not in shared_values:
                continue
            plain_mode_key = f"{mode}_{key}"
            dotted_mode_key = f"{scoped_prefix}{plain_mode_key}"
            if plain_mode_key in migrated or dotted_mode_key in migrated:
                continue
            migrated[plain_mode_key] = shared_values[key]

    for key in LEGACY_GLOBAL_TECHNICAL_KEYS:
        migrated.pop(key, None)
        migrated.pop(f"{scoped_prefix}{key}", None)

    return migrated


def strip_legacy_global_technical_keys(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Drop retired shared technical keys instead of honoring them.

    Visualizer technical state is canonical only in mode-owned keys. Retired
    shared keys like ``audio_block_size`` are legacy dirt that can silently
    poison unrelated modes if they survive in live/runtime mappings.
    """
    if not isinstance(data, Mapping):
        return {}

    stripped = dict(data)
    scoped_prefix = f"{prefix}."
    for key in LEGACY_GLOBAL_TECHNICAL_KEYS:
        stripped.pop(key, None)
        stripped.pop(f"{scoped_prefix}{key}", None)
    return stripped


def strip_legacy_global_visual_keys(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Drop retired shared visual keys instead of reviving them at runtime."""
    if not isinstance(data, Mapping):
        return {}

    stripped = dict(data)
    scoped_prefix = f"{prefix}."
    for key in LEGACY_GLOBAL_SHARED_VISUAL_KEYS:
        stripped.pop(key, None)
        stripped.pop(f"{scoped_prefix}{key}", None)
    return stripped


def migrate_legacy_global_visual_keys(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Promote retired shared visual keys into canonical mode-owned keys once.

    Runtime/persistence should no longer depend on shared preset-varying visual
    state such as bar colors or legacy ghost fields. This helper upgrades old
    payloads during normalization/repair and then drops the shared authored form.
    """
    if not isinstance(data, Mapping):
        return {}

    migrated = dict(data)
    scoped_prefix = f"{prefix}."

    shared_values: dict[str, Any] = {}
    for key in LEGACY_GLOBAL_SHARED_VISUAL_KEYS:
        if key in migrated:
            shared_values[key] = migrated[key]
        dotted_key = f"{scoped_prefix}{key}"
        if dotted_key in migrated and key not in shared_values:
            shared_values[key] = migrated[dotted_key]

    if not shared_values:
        return migrated

    for mode in VISUALIZER_MODE_IDS:
        # Legacy shared bar styling may only migrate into modes that actually
        # own those canonical persisted keys. Do not synthesize experimental
        # keys merely because a mode id exists in the registry.
        shared_bar_keys = get_owned_mode_setting_keys(mode, "shared_bar")
        if not shared_bar_keys:
            continue
        for shared_key, mode_key in shared_bar_keys.items():
            if shared_key not in shared_values:
                continue
            dotted_mode_key = f"{scoped_prefix}{mode_key}"
            if mode_key not in migrated and dotted_mode_key not in migrated:
                value = shared_values[shared_key]
                # Extruded Spectrum used to ignore the shared fill alpha. When
                # a legacy generic fill becomes its first owned value, retain
                # the accepted opaque body; an explicit owned RGBA value is
                # deliberately never rewritten here.
                if (
                    mode == "extruded_spectrum"
                    and shared_key == "bar_fill_color"
                    and isinstance(value, (list, tuple))
                    and len(value) >= 3
                ):
                    value = [*value[:3], 255]
                migrated[mode_key] = value

    ghost_mode_key_map = {
        "spectrum": ("spectrum_ghosting_enabled", "spectrum_ghost_alpha", "spectrum_ghost_decay"),
        "bubble": ("bubble_ghosting_enabled", "bubble_ghost_alpha", "bubble_ghost_decay"),
        "devcurve": ("devcurve_ghosting_enabled", "devcurve_ghost_alpha", "devcurve_ghost_decay"),
    }
    for _mode, (enabled_key, alpha_key, decay_key) in ghost_mode_key_map.items():
        if "ghosting_enabled" in shared_values:
            dotted = f"{scoped_prefix}{enabled_key}"
            if enabled_key not in migrated and dotted not in migrated:
                migrated[enabled_key] = shared_values["ghosting_enabled"]
        if "ghost_alpha" in shared_values:
            dotted = f"{scoped_prefix}{alpha_key}"
            if alpha_key not in migrated and dotted not in migrated:
                migrated[alpha_key] = shared_values["ghost_alpha"]
        if "ghost_decay" in shared_values:
            dotted = f"{scoped_prefix}{decay_key}"
            if decay_key not in migrated and dotted not in migrated:
                migrated[decay_key] = shared_values["ghost_decay"]

    for key in LEGACY_GLOBAL_SHARED_VISUAL_KEYS:
        migrated.pop(key, None)
        migrated.pop(f"{scoped_prefix}{key}", None)

    return migrated


def resolve_visualizer_active_mode_rainbow_state(
    read_mode_value: Callable[[str, Any], Any],
) -> dict[str, Any]:
    """Resolve active-mode rainbow state through the same mode-scoped accessor."""
    return {
        "rainbow_enabled": _coerce_bool(read_mode_value("rainbow_enabled", False)),
        "rainbow_speed": _coerce_float(read_mode_value("rainbow_speed", 0.5), 0.5),
    }

SPHERE_FINISH_VALUES: tuple[str, ...] = (
    "Custom",
    "Neutral",
    "Matte",
    "Plastic",
    "Polished",
    "Metallic",
    "Glassy",
)

_LEGACY_SPHERE_MATERIAL_TO_FINISH: dict[str, str] = {
    "Chrome": "Polished",
    "Obsidian": "Matte",
    "Magma": "Plastic",
    "Silver": "Metallic",
    "Water": "Glassy",
}


def normalize_sphere_finish(value: Any) -> str:
    """Return one canonical Sphere finish name.

    Old material names are accepted only as forward-migration inputs. Runtime
    renderers must never branch on these names; the Finish control is a Settings
    convenience that authors the explicit Gloss/Specular controls.
    """

    resolved = str(value).strip().title()
    resolved = _LEGACY_SPHERE_MATERIAL_TO_FINISH.get(resolved, resolved)
    if resolved not in SPHERE_FINISH_VALUES:
        raise ValueError(f"invalid sphere finish {resolved!r}")
    return resolved


def migrate_legacy_sphere_finish_keys(
    data: Mapping[str, Any],
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Forward-migrate retired Sphere material keys to the Finish contract.

    ``sphere_material`` is renamed to ``sphere_finish`` and its five historical
    pseudo-material values are mapped to the nearest curated finish. The retired
    ``sphere_material_fx`` key is dropped outright. No runtime leaf is taught to
    read either legacy key.
    """

    migrated = dict(data)
    for legacy_key, canonical_key in (
        ("sphere_material", "sphere_finish"),
        (f"{prefix}.sphere_material", f"{prefix}.sphere_finish"),
        ("sphere_material_color", "sphere_fill_color"),
        (f"{prefix}.sphere_material_color", f"{prefix}.sphere_fill_color"),
    ):
        if legacy_key not in migrated:
            continue
        if canonical_key not in migrated:
            value = migrated[legacy_key]
            migrated[canonical_key] = (
                normalize_sphere_finish(value)
                if canonical_key.endswith("sphere_finish")
                else value
            )
        migrated.pop(legacy_key, None)

    migrated.pop("sphere_material_fx", None)
    migrated.pop(f"{prefix}.sphere_material_fx", None)
    return migrated


def migrate_legacy_sphere_control_keys(
    data: Mapping[str, Any],
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, Any]:
    """Forward-migrate the accepted Sphere response controls without retuning.

    The old UI coupled local fragment displacement as
    ``sphere_deformation * sphere_bump_reactivity`` while reusing Deformation
    independently as detached-particle travel distance.  The accepted experimental
    cleanup gives those two physical meanings separate canonical owners:

    - ``sphere_fragment_strength`` receives the exact old product;
    - ``sphere_particle_distance`` receives the exact old Deformation value.

    Missing members of a partial legacy mapping use the historical canonical
    defaults solely for migration arithmetic. Runtime leaves never read the old
    keys.
    """

    migrated = dict(data)
    dotted_prefix = f"{prefix}."
    legacy_deformation_default = 1.35
    legacy_reactivity_default = 0.85

    for key_prefix in ("", dotted_prefix):
        old_deformation_key = f"{key_prefix}sphere_deformation"
        old_reactivity_key = f"{key_prefix}sphere_bump_reactivity"
        fragment_key = f"{key_prefix}sphere_fragment_strength"
        distance_key = f"{key_prefix}sphere_particle_distance"

        old_deformation_present = old_deformation_key in migrated
        old_reactivity_present = old_reactivity_key in migrated
        if old_deformation_present or old_reactivity_present:
            try:
                deformation = float(
                    migrated.get(old_deformation_key, legacy_deformation_default)
                )
            except (TypeError, ValueError):
                deformation = legacy_deformation_default
            try:
                reactivity = float(
                    migrated.get(old_reactivity_key, legacy_reactivity_default)
                )
            except (TypeError, ValueError):
                reactivity = legacy_reactivity_default
            if fragment_key not in migrated:
                migrated[fragment_key] = deformation * reactivity
            if distance_key not in migrated:
                migrated[distance_key] = deformation

        migrated.pop(old_deformation_key, None)
        migrated.pop(old_reactivity_key, None)

    return migrated


def migrate_extruded_bubble_ray_controls(data, *, prefix="widgets.spotify_visualizer"):
    """Rename cosmetic Flicker to Shimmer without reinterpreting authored values.

    Brightness modulation is independent and defaults to full musical response.
    Old keys are input-only and immediately removed, including dotted mappings.
    """
    result = dict(data)
    for scope in ('', f'{prefix}.'):
        old = scope + 'extruded_bubble_ray_flicker'
        new = scope + 'extruded_bubble_ray_shimmer'
        if old in result:
            if new not in result:
                result[new] = result[old]
            result.pop(old)
    return result


def migrate_retired_neon_surface_style(data, *, prefix="widgets.spotify_visualizer"):
    """Forward-only persisted input migration. Runtime/spec accept canonical styles only."""
    mapped = {"Edges": "Vertices", "Both": "Vertices",
              "Glass + Edges": "Glass", "Glass + Both": "Glass + Vertices"}
    result = dict(data)
    for key in ("shockwave_grid_wire_display", f"{prefix}.shockwave_grid_wire_display"):
        if key in result:
            result[key] = mapped.get(result[key], result[key])
    return result


def migrate_neon_experimental_catalog_selection(data, *, schema_version: int,
                                              prefix="widgets.spotify_visualizer"):
    """Move historical Neon Custom/retired selections before catalog expansion.

    Schema 11 shipped one art slot followed by Custom at index 1. Earlier
    nonzero slots are retired art/Custom, never identities of new experiments.
    Live artistic settings and the independent Custom cache remain untouched.
    This belongs at persisted schema admission, never normal runtime lookup.
    """
    result = dict(data)
    if schema_version >= 12:
        return result
    from core.settings.visualizer_presets import get_custom_preset_index
    for key in ("preset_shockwave_grid", f"{prefix}.preset_shockwave_grid"):
        if key not in result:
            continue
        try:
            selected = int(result[key])
        except (TypeError, ValueError, OverflowError):
            continue
        if (schema_version == 11 and selected == 1) or (schema_version < 11 and selected > 0):
            result[key] = get_custom_preset_index("shockwave_grid")
    return result
