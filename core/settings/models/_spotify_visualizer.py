"""The flat Spotify visualizer settings model: every mode's fields in one class.

Each slice's keys are read, repaired and stored by the slice's own model (``core.settings.models.visualizer``: the
shared model and one model per mode, Settings_Architecture_For_Growth proposals 1 and 4); this class assembles them
and adds the active mode's derived values. Readers move to the slice models in step 3, which deletes this class.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Dict, Mapping, Tuple, TYPE_CHECKING

from copy import deepcopy

from core.settings.fullscreen_overlays import normalize_fullscreen_overlays
from core.settings.visualizer_mode_registry import (
    coerce_visualizer_mode_id,
    get_owned_mode_setting_keys,
    normalize_visualizer_mode_activation,
    resolve_effective_enabled_modes,
    visualizer_setting_slice,
)
from core.settings.visualizer_mode_settings import spec_controls
from core.settings.visualizer_preset_indices import (
    PRESET_REFERENCES_KEY,
    normalize_preset_references,
    resolve_all_preset_indices_from_getter,
    resolve_preset_index_from_mapping,
)
from core.settings.models._visualizer_helpers import (
    PER_MODE_TECHNICAL_MODES,
    _ACTIVE_MODE_SHARED_VISUAL_KEYS,
    _resolve_active_mode_technical_state,
    _resolve_active_mode_shared_visual_state,
)
from core.settings.models.visualizer import (
    VisualizerSharedModel,
    normalize_expanded_display_requested,
    visualizer_mode_models,
    visualizer_slice_model,
)
from core.settings.models.visualizer._mode_model import visualizer_default as _visualizer_default
from core.settings.models.visualizer._shared import (
    SHARED_STORE_RULES,
    active_mode_reader,
    preset_store_rules,
    resolve_mapping_preset_indices,
)

if TYPE_CHECKING:
    from core.settings.settings_manager import SettingsManager


def _active_visualizer_default(key: str) -> Any:
    """Return the default active-mode mirror for a non-persisted model field.

    These non-persisted mirror fields describe the canonical default mode.
    Activation resolves each mode's consumed subset separately; unused worker
    outputs do not require dead mode-owned persisted fields.
    """

    from core.settings.visualizer_mode_registry import get_technical_profile_mode

    mode = get_technical_profile_mode(str(_visualizer_default("mode")).lower())
    if mode not in PER_MODE_TECHNICAL_MODES:
        raise ValueError(f"invalid canonical visualizer technical profile: {mode!r}")
    # Match activation's existing inert worker-mirror policy for outputs this
    # mode does not consume. Never invent persisted settings for those outputs.
    if key in _ACTIVE_MODE_SHARED_VISUAL_KEYS:
        from core.settings.visualizer_mode_registry import get_resolved_mode_setting_profile
        profile = get_resolved_mode_setting_profile(mode, "shared_bar")
        return _visualizer_default(f"{profile or 'spectrum'}_{key}")
    owned = get_owned_mode_setting_keys(mode, "technical")
    return _visualizer_default(owned.get(key, f"spectrum_{key}"))


_PER_MODE_RESOLVERS: Dict[str, Callable[[Any], Any]] = {
    "dynamic_floor": bool,
    "manual_floor": float,
    "dynamic_range_enabled": bool,
    "agc_strength": float,
    "input_gain": float,
    "kick_lane_gain": float,
    "transient_pulse_gain": float,
    "transient_clamp": float,
    "audio_block_size": int,
    "adaptive_sensitivity": bool,
    "sensitivity": float,
    "bar_count": int,
    "bar_fill_color": list,
    "bar_border_color": list,
    "bar_border_opacity": float,
}

# Neon Lake's terrain and shaper are stored after every control (the order ``to_dict`` has always written: preset
# files keep the key order they are written in).
_STORED_AFTER_CONTROLS: Tuple[str, ...] = ("shockwave_grid_terrain", "shockwave_grid_terrain_shaper")
# The modes whose own (non-spec) keys are stored before the controls, in the order ``to_dict`` has always written.
_OWN_KEYS_ORDER: Tuple[str, ...] = ("spectrum", "bubble", "devcurve", "sphere", "extruded_spectrum", "shockwave_grid")


@lru_cache(maxsize=1)
def _flat_store_rules() -> Dict[str, Callable[[Any], Any]]:
    """Every stored key's rule, from the slice that owns it, in the flat section's stored order: the shared keys, the
    modes' own keys, every control, Neon Lake's terrain, the preset indices."""
    rules: Dict[str, Callable[[Any], Any]] = dict(SHARED_STORE_RULES)
    for mode_id in _OWN_KEYS_ORDER:
        model = visualizer_slice_model(mode_id)
        own = model.store_rules()
        rules.update({key: own[key] for key in (*model.own_rules, *model.stamps) if key not in _STORED_AFTER_CONTROLS})
    for control in spec_controls():
        rules[control.key] = visualizer_slice_model(visualizer_setting_slice(control.key)).store_rules()[control.key]
    for key in _STORED_AFTER_CONTROLS:
        rules[key] = visualizer_slice_model(visualizer_setting_slice(key)).store_rules()[key]
    rules.update(preset_store_rules())
    return rules


def _build_settings_readers(
    settings: "SettingsManager",
    *,
    prefix: str,
) -> Tuple[Callable[[str, Any], Any], Callable[[str, str, Any], Any]]:
    """Build the SettingsManager-backed key readers for visualizer ingestion."""

    get = settings.get
    sentinel = object()

    def _get(key: str, default: Any) -> Any:
        return get(f"{prefix}.{key}", default)

    def _mode_value(mode: str, key: str, fallback: Any) -> Any:
        raw = get(f"{prefix}.{mode}_{key}", sentinel)
        if raw is sentinel:
            return fallback
        return raw

    return _get, _mode_value


def _mapping_reader(raw: Mapping[str, Any], *, prefix: str) -> Callable[[str, Any], Any]:
    """A reader of a section mapping that holds dotted (full) or plain keys."""

    def _get(key: str, default: Any) -> Any:
        dotted = f"{prefix}.{key}"
        if dotted in raw:
            return raw.get(dotted, default)
        return raw.get(key, default)
    return _get




def _with_spec_fields(cls):
    """Declare one field per spec'd control (``visualizer_mode_settings``), defaulting to its
    canonical default, as if written in the class body."""
    annotations = cls.__dict__.get("__annotations__", {})
    for control in spec_controls():
        if control.key in annotations:
            raise TypeError(f"{control.key} is declared both in the model and in a mode spec")
        annotations[control.key] = "Any"
        setattr(cls, control.key, field(default_factory=lambda key=control.key: deepcopy(_visualizer_default(key))))
    cls.__annotations__ = annotations
    return cls


@dataclass
@_with_spec_fields
class SpotifyVisualizerSettings:
    """Spotify visualizer widget settings."""

    enabled: bool = field(default_factory=lambda: _visualizer_default('enabled'))
    visualizers_enabled: bool = field(default_factory=lambda: _visualizer_default('visualizers_enabled'))
    monitor: str = field(default_factory=lambda: _visualizer_default('monitor'))
    position: str = field(default_factory=lambda: _visualizer_default('position'))
    bar_count: int = field(default_factory=lambda: _active_visualizer_default('bar_count'))
    bar_fill_color: list | None = field(default_factory=lambda: _active_visualizer_default('bar_fill_color'))
    bar_border_color: list | None = field(default_factory=lambda: _active_visualizer_default('bar_border_color'))
    bar_border_opacity: float = field(default_factory=lambda: _active_visualizer_default('bar_border_opacity'))
    adaptive_sensitivity: bool = field(default_factory=lambda: _active_visualizer_default('adaptive_sensitivity'))
    sensitivity: float = field(default_factory=lambda: _active_visualizer_default('sensitivity'))
    dynamic_floor: bool = field(default_factory=lambda: _active_visualizer_default('dynamic_floor'))
    manual_floor: float = field(default_factory=lambda: _active_visualizer_default('manual_floor'))
    dynamic_range_enabled: bool = field(default_factory=lambda: _active_visualizer_default('dynamic_range_enabled'))
    agc_strength: float = field(default_factory=lambda: _active_visualizer_default('agc_strength'))
    input_gain: float = field(default_factory=lambda: _active_visualizer_default('input_gain'))
    kick_lane_gain: float = field(default_factory=lambda: _active_visualizer_default('kick_lane_gain'))
    transient_pulse_gain: float = field(default_factory=lambda: _active_visualizer_default('transient_pulse_gain'))
    transient_clamp: float = field(default_factory=lambda: _active_visualizer_default('transient_clamp'))
    mode: str = field(default_factory=lambda: _visualizer_default('mode'))
    # Explicit per-mode capability activation. A disabled mode keeps all authored
    # settings/presets; this mapping owns admission only.
    mode_activation: Dict[str, bool] = field(
        default_factory=lambda: normalize_visualizer_mode_activation(
            _visualizer_default('mode_activation')
        )
    )
    # Expanded Visualizer (plan 01): the user's persisted wish to show a capable mode display-wide. Whether it takes
    # effect is the takeover reducer's decision (``core.expanded_visualizer_takeover``), never this field's.
    expanded_display_requested: bool = field(
        default_factory=lambda: normalize_expanded_display_requested(_visualizer_default('expanded_display_requested'))
    )
    # Expanded Visualizer overlays (plan 01 §G, M3b): the preset toast and Now Playing on the full display, their
    # corners, Always Show, Media Controls, Card and font. A global setting with a canonical default, never a preset value.
    fullscreen_overlays: Dict[str, Any] = field(
        default_factory=lambda: normalize_fullscreen_overlays(_visualizer_default('fullscreen_overlays'))
    )
    preset_references: Dict[str, Dict[str, str]] = field(
        default_factory=lambda: normalize_preset_references(_visualizer_default(PRESET_REFERENCES_KEY))
    )
    spectrum_visual_smoothing_enabled: bool = field(default_factory=lambda: _visualizer_default('spectrum_visual_smoothing_enabled'))
    spectrum_visual_smoothing: float = field(default_factory=lambda: _visualizer_default('spectrum_visual_smoothing'))
    spectrum_mirrored: bool = field(default_factory=lambda: _visualizer_default('spectrum_mirrored'))
    spectrum_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('spectrum_shape_nodes'))
    spectrum_notch_positions_mirrored: List[List] = field(default_factory=lambda: _visualizer_default('spectrum_notch_positions_mirrored'))
    spectrum_notch_positions_linear: List[List] = field(default_factory=lambda: _visualizer_default('spectrum_notch_positions_linear'))
    spectrum_lane_strengths_mirrored: Dict[str, float] = field(default_factory=lambda: _visualizer_default('spectrum_lane_strengths_mirrored'))
    spectrum_lane_strengths_linear: Dict[str, float] = field(default_factory=lambda: _visualizer_default('spectrum_lane_strengths_linear'))
    extruded_spectrum_mirrored: bool = field(default_factory=lambda: _visualizer_default('extruded_spectrum_mirrored'))
    extruded_spectrum_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('extruded_spectrum_shape_nodes'))
    extruded_spectrum_notch_positions_mirrored: List[List] = field(default_factory=lambda: _visualizer_default('extruded_spectrum_notch_positions_mirrored'))
    extruded_spectrum_notch_positions_linear: List[List] = field(default_factory=lambda: _visualizer_default('extruded_spectrum_notch_positions_linear'))
    extruded_spectrum_lane_strengths_mirrored: Dict[str, float] = field(default_factory=lambda: _visualizer_default('extruded_spectrum_lane_strengths_mirrored'))
    extruded_spectrum_lane_strengths_linear: Dict[str, float] = field(default_factory=lambda: _visualizer_default('extruded_spectrum_lane_strengths_linear'))
    extruded_spectrum_visual_smoothing_enabled: bool = field(default_factory=lambda: _visualizer_default('extruded_spectrum_visual_smoothing_enabled'))
    extruded_spectrum_visual_smoothing: float = field(default_factory=lambda: _visualizer_default('extruded_spectrum_visual_smoothing'))
    extruded_spectrum_solid_bar_hysteresis_enabled: bool = field(default_factory=lambda: _visualizer_default('extruded_spectrum_solid_bar_hysteresis_enabled'))
    shockwave_grid_terrain: dict = field(default_factory=lambda: deepcopy(_visualizer_default("shockwave_grid_terrain")))
    shockwave_grid_terrain_shaper: dict = field(
        default_factory=lambda: deepcopy(_visualizer_default("shockwave_grid_terrain_shaper")))
    shockwave_grid_mirrored: bool = field(default_factory=lambda: _visualizer_default('shockwave_grid_mirrored'))
    shockwave_grid_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('shockwave_grid_shape_nodes'))
    shockwave_grid_notch_positions_mirrored: List[List] = field(default_factory=lambda: _visualizer_default('shockwave_grid_notch_positions_mirrored'))
    shockwave_grid_notch_positions_linear: List[List] = field(default_factory=lambda: _visualizer_default('shockwave_grid_notch_positions_linear'))
    shockwave_grid_lane_strengths_mirrored: Dict[str, float] = field(default_factory=lambda: _visualizer_default('shockwave_grid_lane_strengths_mirrored'))
    shockwave_grid_lane_strengths_linear: Dict[str, float] = field(default_factory=lambda: _visualizer_default('shockwave_grid_lane_strengths_linear'))
    shockwave_grid_visual_smoothing_enabled: bool = field(default_factory=lambda: _visualizer_default('shockwave_grid_visual_smoothing_enabled'))
    shockwave_grid_visual_smoothing: float = field(default_factory=lambda: _visualizer_default('shockwave_grid_visual_smoothing'))
    shockwave_grid_solid_bar_hysteresis_enabled: bool = field(default_factory=lambda: _visualizer_default('shockwave_grid_solid_bar_hysteresis_enabled'))
    rainbow_enabled: bool = field(default_factory=lambda: _visualizer_default('rainbow_enabled'))
    rainbow_speed: float = field(default_factory=lambda: _visualizer_default('rainbow_speed'))
    # Dev Curve visualizer
    devcurve_active_layer: str = field(default_factory=lambda: _visualizer_default('devcurve_active_layer'))
    devcurve_layer_bass_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_shape_nodes'))
    devcurve_layer_vocals_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_shape_nodes'))
    devcurve_layer_mids_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_shape_nodes'))
    devcurve_layer_transients_shape_nodes: List[List[float]] = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_shape_nodes'))
    devcurve_layer_bass_enabled: bool = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_enabled'))
    devcurve_layer_bass_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_color'))
    devcurve_layer_bass_alpha: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_alpha'))
    devcurve_layer_bass_power: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_power'))
    devcurve_layer_bass_offset: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_offset'))
    devcurve_layer_bass_outline_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_outline_color'))
    devcurve_layer_bass_outline_width: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_outline_width'))
    devcurve_layer_bass_order: int = field(default_factory=lambda: _visualizer_default('devcurve_layer_bass_order'))
    devcurve_layer_vocals_enabled: bool = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_enabled'))
    devcurve_layer_vocals_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_color'))
    devcurve_layer_vocals_alpha: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_alpha'))
    devcurve_layer_vocals_power: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_power'))
    devcurve_layer_vocals_offset: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_offset'))
    devcurve_layer_vocals_outline_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_outline_color'))
    devcurve_layer_vocals_outline_width: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_outline_width'))
    devcurve_layer_vocals_order: int = field(default_factory=lambda: _visualizer_default('devcurve_layer_vocals_order'))
    devcurve_layer_mids_enabled: bool = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_enabled'))
    devcurve_layer_mids_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_color'))
    devcurve_layer_mids_alpha: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_alpha'))
    devcurve_layer_mids_power: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_power'))
    devcurve_layer_mids_offset: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_offset'))
    devcurve_layer_mids_outline_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_outline_color'))
    devcurve_layer_mids_outline_width: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_outline_width'))
    devcurve_layer_mids_order: int = field(default_factory=lambda: _visualizer_default('devcurve_layer_mids_order'))
    devcurve_layer_transients_enabled: bool = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_enabled'))
    devcurve_layer_transients_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_color'))
    devcurve_layer_transients_alpha: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_alpha'))
    devcurve_layer_transients_power: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_power'))
    devcurve_layer_transients_offset: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_offset'))
    devcurve_layer_transients_outline_color: Any = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_outline_color'))
    devcurve_layer_transients_outline_width: float = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_outline_width'))
    devcurve_layer_transients_order: int = field(default_factory=lambda: _visualizer_default('devcurve_layer_transients_order'))
    sphere_analysis_notch_positions: list = field(default_factory=lambda: deepcopy(_visualizer_default('sphere_analysis_notch_positions')))
    # Visualizer presets (0=Preset 1/Default, 1=Preset 2, 2=Preset 3, 3=Custom)
    preset_spectrum: int = field(default_factory=lambda: _visualizer_default('preset_spectrum'))
    preset_oscilloscope: int = field(default_factory=lambda: _visualizer_default('preset_oscilloscope'))
    preset_bubble: int = field(default_factory=lambda: _visualizer_default('preset_bubble'))
    preset_devcurve: int = field(default_factory=lambda: _visualizer_default('preset_devcurve'))
    preset_sphere: int = field(default_factory=lambda: _visualizer_default('preset_sphere'))
    preset_extruded_spectrum: int = field(default_factory=lambda: _visualizer_default('preset_extruded_spectrum'))
    preset_extruded_bubble: int = field(default_factory=lambda: _visualizer_default('preset_extruded_bubble'))
    preset_shockwave_grid: int = field(default_factory=lambda: _visualizer_default('preset_shockwave_grid'))
    preset_waveform_ribbon: int = field(default_factory=lambda: _visualizer_default('preset_waveform_ribbon'))

    def __post_init__(self):
        VisualizerSharedModel.normalize_fields(self)
        self._apply_active_visual_defaults()
        for model in visualizer_mode_models():
            model.normalize_fields(self)

    def _apply_active_visual_defaults(self) -> None:
        """The active mode's derived bar colours: a missing one is the canonical default mode's."""
        if self.bar_fill_color is None:
            self.bar_fill_color = deepcopy(_active_visualizer_default("bar_fill_color"))
        if self.bar_border_color is None:
            self.bar_border_color = deepcopy(_active_visualizer_default("bar_border_color"))

    @property
    def enabled_modes(self) -> tuple[str, ...]:
        """Derived canonical enabled-id view; never persisted as product state."""

        return resolve_effective_enabled_modes(self.mode_activation)

    @classmethod
    def _build_constructor_kwargs(
        cls,
        read_value: Callable[[str, Any], Any],
        read_active_mode_value: Callable[[str, Any], Any],
        *,
        active_mode: str,
        preset_indices: Mapping[str, int],
        stamp_references: bool,
        read_mode_value: Callable[[str, str, Any], Any] | None = None,
    ) -> Dict[str, Any]:
        """Constructor kwargs: each slice's values from its own model, then the active mode's derived values.
        ``read_mode_value(mode, suffix, default)`` reads a mode's technical, shared bar and special members (by
        default each mode model's own member reader over ``read_value``)."""

        mode_values: Dict[str, Any] = {}
        for model in visualizer_mode_models():
            reader = None if read_mode_value is None else (
                lambda suffix, fallback, mode=model.mode_id: read_mode_value(mode, suffix, fallback))
            mode_values.update(model.build_values(read_value, reader))
        kwargs = VisualizerSharedModel.build_values(
            read_value, read_active_mode_value, mode=active_mode, preset_indices=preset_indices,
            stamp_references=stamp_references)
        kwargs.update(mode_values)
        active_technical = _resolve_active_mode_technical_state(active_mode, mode_values)
        kwargs.update({
            "bar_count": int(active_technical["bar_count"]),
            "adaptive_sensitivity": bool(active_technical["adaptive_sensitivity"]),
            "sensitivity": float(active_technical["sensitivity"]),
            "dynamic_floor": bool(active_technical["dynamic_floor"]),
            "manual_floor": float(active_technical["manual_floor"]),
            "dynamic_range_enabled": bool(active_technical["dynamic_range_enabled"]),
            "agc_strength": float(active_technical["agc_strength"]),
            "input_gain": float(active_technical["input_gain"]),
            "kick_lane_gain": float(active_technical["kick_lane_gain"]),
            "transient_pulse_gain": float(active_technical["transient_pulse_gain"]),
            "transient_clamp": float(active_technical["transient_clamp"]),
        })
        active_visuals = _resolve_active_mode_shared_visual_state(active_mode, mode_values)
        if active_visuals:
            kwargs.update({
                "bar_fill_color": active_visuals["bar_fill_color"],
                "bar_border_color": active_visuals["bar_border_color"],
                "bar_border_opacity": float(active_visuals["bar_border_opacity"]),
            })
        return kwargs

    @classmethod
    def from_settings(cls, settings: "SettingsManager", prefix: str = "widgets.spotify_visualizer") -> "SpotifyVisualizerSettings":
        """Load Spotify visualizer settings from SettingsManager."""
        get = settings.get
        _get, _mode_value = _build_settings_readers(settings, prefix=prefix)

        _preset_kwargs = resolve_all_preset_indices_from_getter(get, prefix=prefix)
        _active_mode = coerce_visualizer_mode_id(
            str(get(f"{prefix}.mode", _visualizer_default("mode")))
        )

        kwargs = cls._build_constructor_kwargs(
            _get,
            lambda key, default: _mode_value(
                _active_mode,
                key,
                _get(key, default),
            ),
            active_mode=_active_mode,
            preset_indices=_preset_kwargs,
            # The indices were resolved against the current catalogue: their references follow them.
            stamp_references=True,
            read_mode_value=_mode_value,
        )
        return cls(**kwargs)

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        prefix: str = "widgets.spotify_visualizer",
        *,
        apply_preset_overlay: bool = True,
        resolve_preset_indices: bool = True,
    ) -> "SpotifyVisualizerSettings":
        """Load Spotify visualizer settings from a plain mapping (e.g., widgets dict).

        The mapping is current input: old input is migrated where it is loaded (``core.settings.visualizer_migrations``)
        and refused here (``LegacyVisualizerInput``), never migrated on this path. With ``apply_preset_overlay`` the
        selected preset's values override the stored ones (Custom and empty presets change nothing)."""
        from core.settings.visualizer_migrations import refuse_legacy_visualizer_input

        refuse_legacy_visualizer_input(data, prefix=prefix, where="SpotifyVisualizerSettings.from_mapping")
        _raw = dict(data)
        _mode = coerce_visualizer_mode_id(
            _raw.get(
                "mode",
                _raw.get(f"{prefix}.mode", _visualizer_default("mode")),
            )
        )
        if apply_preset_overlay:
            from core.settings.visualizer_presets import (
                apply_lender_presets_to_config,
                apply_preset_to_config,
            )

            _preset_idx = resolve_preset_index_from_mapping(str(_mode), _raw, prefix=prefix)
            _raw = apply_preset_to_config(str(_mode), _preset_idx, _raw)
            _raw = apply_lender_presets_to_config(str(_mode), _raw, prefix=prefix)
        _get = _mapping_reader(_raw, prefix=prefix)
        kwargs = cls._build_constructor_kwargs(
            _get,
            active_mode_reader(_get, str(_mode)),
            active_mode=_mode,
            preset_indices=resolve_mapping_preset_indices(
                _raw, prefix=prefix, resolve_preset_indices=resolve_preset_indices),
            stamp_references=resolve_preset_indices,
        )
        return cls(**kwargs)

    def to_dict(self, prefix: str = "widgets.spotify_visualizer") -> Dict[str, Any]:
        """Convert to dictionary for saving: every stored key through its slice's rule."""
        return {f"{prefix}.{key}": store(getattr(self, key, None)) for key, store in _flat_store_rules().items()}

    @staticmethod
    def _normalize_mode_name(mode: str) -> str:
        from core.settings.visualizer_mode_registry import get_technical_profile_mode

        profile = get_technical_profile_mode(str(mode).lower())
        if profile not in PER_MODE_TECHNICAL_MODES:
            raise ValueError(f"invalid visualizer technical profile: {profile!r}")
        return profile

    def _mode_attr_name(self, mode: str, base_key: str) -> str:
        normalized = self._normalize_mode_name(mode)
        return f"{normalized}_{base_key}"

    def _resolve_mode_value(self, mode: str, base_key: str) -> Any:
        return getattr(self, self._mode_attr_name(mode, base_key))

    def _resolve_mode_value_with(self, mode: str, base_key: str) -> Any:
        resolver = _PER_MODE_RESOLVERS[base_key]
        normalized = self._normalize_mode_name(mode)
        owned = set(get_owned_mode_setting_keys(normalized, "technical")) | set(get_owned_mode_setting_keys(normalized, "shared_bar"))
        if base_key not in owned:
            if base_key in _ACTIVE_MODE_SHARED_VISUAL_KEYS:
                raise ValueError(f"{normalized} does not own shared bar appearance")
            return resolver(_visualizer_default(f"spectrum_{base_key}"))
        attr_name = self._mode_attr_name(mode, base_key)
        value = getattr(self, attr_name)
        if value is None:
            value = _visualizer_default(attr_name)
        return resolver(value)

    def resolve_dynamic_floor(self, mode: str) -> bool:
        return self._resolve_mode_value_with(mode, "dynamic_floor")

    def resolve_manual_floor(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "manual_floor")

    def resolve_dynamic_range_enabled(self, mode: str) -> bool:
        return self._resolve_mode_value_with(mode, "dynamic_range_enabled")

    def resolve_agc_strength(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "agc_strength")

    def resolve_input_gain(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "input_gain")

    def resolve_kick_lane_gain(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "kick_lane_gain")

    def resolve_transient_pulse_gain(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "transient_pulse_gain")

    def resolve_transient_clamp(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "transient_clamp")

    def resolve_audio_block_size(self, mode: str) -> int:
        return self._resolve_mode_value_with(mode, "audio_block_size")

    def resolve_adaptive_sensitivity(self, mode: str) -> bool:
        return self._resolve_mode_value_with(mode, "adaptive_sensitivity")

    def resolve_sensitivity(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "sensitivity")

    def resolve_bar_count(self, mode: str) -> int:
        return self._resolve_mode_value_with(mode, "bar_count")

    def resolve_bar_fill_color(self, mode: str) -> list:
        return self._resolve_mode_value_with(mode, "bar_fill_color")

    def resolve_bar_border_color(self, mode: str) -> list:
        return self._resolve_mode_value_with(mode, "bar_border_color")

    def resolve_bar_border_opacity(self, mode: str) -> float:
        return self._resolve_mode_value_with(mode, "bar_border_opacity")

    def resolve_spectrum_lane_transient_mix(self) -> float:
        return float(self.spectrum_lane_transient_mix)

    def resolve_spectrum_lane_transient_mix_for_mode(self, mode: str) -> float:
        """Return the kick-lane transient mix consumed by one Spectrum-family mode."""
        if str(mode).strip().lower() == "extruded_spectrum":
            return float(self.extruded_spectrum_lane_transient_mix)
        return float(self.spectrum_lane_transient_mix)

    def resolve_bubble_transient_mix_bass(self) -> float:
        return float(self.bubble_transient_mix_bass)

    def resolve_bubble_transient_mix_vocal(self) -> float:
        return float(self.bubble_transient_mix_vocal)
