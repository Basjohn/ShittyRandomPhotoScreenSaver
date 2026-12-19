"""The Visualizer's settings as one value: the shared model, the mode models built for it and the active mode's derived
values (Settings_Architecture_For_Growth, proposals 1 and 4, step 3).

``VisualizerSettings`` replaced the flat model that held every mode's fields. An activation builds what it draws
(``for_activation``): the shared model, the active mode's model and its lenders' (none today), and the few keys of
another slice the active mode reads (``visualizer_mode_registry.get_borrowed_setting_keys``: the Spectrum transient
lane's mix, which the one shared BeatEngine carries for a mode with no technical suffixes of its own). A whole section
builds every mode (``from_mapping``). ``kwargs()`` is what the runtime and the presentation are given: the shared values,
the derived active values, the borrowed values and each built mode's fields, as plain copies. A field is read by name
from the model that owns it (``mode_model(mode_id)`` for one mode's whole model); reading a mode that was not built is
an error, never a default.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import fields, replace
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, Mapping, Tuple

from core.settings.models._visualizer_helpers import (
    PER_MODE_TECHNICAL_MODES,
    _ACTIVE_MODE_SHARED_VISUAL_KEYS,
    _resolve_active_mode_shared_visual_state,
    _resolve_active_mode_technical_state,
)
from core.settings.models.visualizer._mode_model import VISUALIZER_PREFIX, VisualizerModeModel, visualizer_default
from core.settings.models.visualizer._shared import (
    SHARED_STORE_RULES,
    VisualizerSharedModel,
    active_mode_reader,
    preset_store_rules,
    resolve_mapping_preset_indices,
)
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    coerce_visualizer_mode_id,
    get_borrowed_setting_keys,
    get_owned_mode_setting_keys,
    get_profile_lender_modes,
    get_technical_profile_mode,
    resolve_effective_enabled_modes,
    visualizer_setting_slice,
)

__all__ = [
    "DERIVED_VISUALIZER_KEYS",
    "VisualizerSettings",
    "activation_modes",
    "plain_copy",
    "visualizer_section_order",
    "visualizer_section_store_rules",
]

_TECHNICAL_DERIVED: Tuple[Tuple[str, Callable[[Any], Any]], ...] = (
    ("bar_count", int),
    ("adaptive_sensitivity", bool),
    ("sensitivity", float),
    ("dynamic_floor", bool),
    ("manual_floor", float),
    ("dynamic_range_enabled", bool),
    ("agc_strength", float),
    ("input_gain", float),
    ("kick_lane_gain", float),
    ("transient_pulse_gain", float),
    ("transient_clamp", float),
)
#: The active mode's derived values every activation carries (never stored).
DERIVED_VISUALIZER_KEYS: Tuple[str, ...] = (
    "bar_count", *_ACTIVE_MODE_SHARED_VISUAL_KEYS, *(key for key, _ in _TECHNICAL_DERIVED[1:]))

_PER_MODE_RESOLVERS: Dict[str, Callable[[Any], Any]] = {
    "dynamic_floor": bool, "manual_floor": float, "dynamic_range_enabled": bool, "agc_strength": float,
    "input_gain": float, "kick_lane_gain": float, "transient_pulse_gain": float, "transient_clamp": float,
    "audio_block_size": int, "adaptive_sensitivity": bool, "sensitivity": float, "bar_count": int,
    "bar_fill_color": list, "bar_border_color": list, "bar_border_opacity": float,
}

# Neon Lake's terrain and shaper are stored after every control, and these modes' own keys before them: the order the
# section has always been written in (a preset file keeps the order it is written in).
_STORED_AFTER_CONTROLS: Tuple[str, ...] = ("shockwave_grid_terrain", "shockwave_grid_terrain_shaper")
_OWN_KEYS_ORDER: Tuple[str, ...] = ("spectrum", "bubble", "devcurve", "sphere", "extruded_spectrum", "shockwave_grid")


@lru_cache(maxsize=1)
def visualizer_section_store_rules() -> Mapping[str, Callable[[Any], Any]]:
    """Every stored key of the section with the rule of the slice that owns it, in the section's stored order: the
    shared keys, the modes' own keys, every control, Neon Lake's terrain, the preset indices."""
    from core.settings.models.visualizer import visualizer_slice_model
    from core.settings.visualizer_mode_settings import spec_controls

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


@lru_cache(maxsize=1)
def visualizer_section_order() -> Tuple[str, ...]:
    """The canonical section's keys in stored order."""
    return tuple(visualizer_section_store_rules())


def activation_modes(mode: str) -> Tuple[str, ...]:
    """The mode models an activation of ``mode`` builds: the mode's own, then its lenders'."""
    mode_id = coerce_visualizer_mode_id(mode)
    return (mode_id, *(lender for lender in get_profile_lender_modes(mode_id) if lender != mode_id))


def plain_copy(value: Any) -> Any:
    """``value`` with every list, tuple and mapping in it copied plain (what ``dataclasses.asdict`` did per field)."""
    if isinstance(value, Mapping):
        return {key: plain_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain_copy(item) for item in value]
    if isinstance(value, tuple):
        return tuple(plain_copy(item) for item in value)
    return value


def _field_values(model: Any) -> Dict[str, Any]:
    return {item.name: getattr(model, item.name) for item in fields(model)}


@lru_cache(maxsize=1)
def _shared_field_names() -> frozenset[str]:
    return frozenset(item.name for item in fields(VisualizerSharedModel))


def _canonical_mode_default(key: str) -> Any:
    """A derived value's default when the active mode has none of its own: the canonical default mode's."""
    profile_mode = get_technical_profile_mode(str(visualizer_default("mode")).lower())
    if key in _ACTIVE_MODE_SHARED_VISUAL_KEYS:
        from core.settings.visualizer_mode_registry import get_resolved_mode_setting_profile

        profile = get_resolved_mode_setting_profile(profile_mode, "shared_bar")
        return visualizer_default(f"{profile or 'spectrum'}_{key}")
    owned = get_owned_mode_setting_keys(profile_mode, "technical")
    return visualizer_default(owned.get(key, f"spectrum_{key}"))


def _derived_values(active: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """The active mode's derived values from its (and its lenders') model values."""
    technical = _resolve_active_mode_technical_state(active, values)
    derived: Dict[str, Any] = {"bar_count": int(technical["bar_count"])}
    visuals = _resolve_active_mode_shared_visual_state(active, values)
    if visuals:
        derived["bar_fill_color"] = visuals["bar_fill_color"]
        derived["bar_border_color"] = visuals["bar_border_color"]
        derived["bar_border_opacity"] = float(visuals["bar_border_opacity"])
    else:
        for key in _ACTIVE_MODE_SHARED_VISUAL_KEYS:
            derived[key] = deepcopy(_canonical_mode_default(key))
    for key in ("bar_fill_color", "bar_border_color"):
        if derived[key] is None:
            derived[key] = deepcopy(_canonical_mode_default(key))
    for key, coerce in _TECHNICAL_DERIVED[1:]:
        derived[key] = coerce(technical[key])
    return derived


class VisualizerSettings:
    """The shared model, the built mode models (by id, in registry order) and the active mode's derived values.

    Read it, never change it: an activation's is shared by every later request for the same inputs."""

    __slots__ = ("shared", "_modes", "_borrowed", "_derived")

    def __init__(self, shared: VisualizerSharedModel, modes: Mapping[str, VisualizerModeModel],
                 borrowed: Mapping[str, Any] | None = None) -> None:
        active = coerce_visualizer_mode_id(shared.mode)
        if active not in modes:
            raise ValueError(f"the active mode's model was not built: {active}")
        self.shared = shared
        self._modes = {mode_id: modes[mode_id] for mode_id in VISUALIZER_MODE_IDS if mode_id in modes}
        self._borrowed = dict(borrowed or {})
        values: Dict[str, Any] = dict(self._borrowed)
        for model in self._modes.values():
            values.update(_field_values(model))
        self._derived = _derived_values(active, values)

    # --- building ---------------------------------------------------------------------------------------------
    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        prefix: str = VISUALIZER_PREFIX,
        *,
        apply_preset_overlay: bool = True,
        resolve_preset_indices: bool = True,
        modes: Iterable[str] | None = None,
    ) -> "VisualizerSettings":
        """The settings of a section mapping (plain or dotted keys), every mode built unless ``modes`` names some
        (the active one is always built). Current input only: what a load migration reads is refused
        (``LegacyVisualizerInput``). With ``apply_preset_overlay`` the selected preset's values (and its lenders')
        override the stored ones first."""
        from core.settings.models.visualizer import visualizer_slice_model
        from core.settings.visualizer_migrations import refuse_legacy_visualizer_input

        refuse_legacy_visualizer_input(data, prefix=prefix, where="VisualizerSettings.from_mapping")
        raw = _plain_keys(data, prefix)
        mode = coerce_visualizer_mode_id(raw.get("mode", visualizer_default("mode")))
        if apply_preset_overlay:
            from core.settings.visualizer_presets import apply_lender_presets_to_config, apply_preset_to_config
            from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping

            raw = apply_preset_to_config(mode, resolve_preset_index_from_mapping(mode, raw), dict(raw))
            raw = apply_lender_presets_to_config(mode, raw)
        get = raw.get
        wanted = VISUALIZER_MODE_IDS if modes is None else {mode, *(coerce_visualizer_mode_id(m) for m in modes)}
        built = {mode_id: visualizer_slice_model(mode_id).from_values(get)
                 for mode_id in VISUALIZER_MODE_IDS if mode_id in wanted}
        shared = VisualizerSharedModel(**VisualizerSharedModel.build_values(
            lambda key, default: get(key, default),
            active_mode_reader(lambda key, default: get(key, default), mode),
            mode=mode,
            preset_indices=resolve_mapping_preset_indices(raw, prefix=prefix,
                                                          resolve_preset_indices=resolve_preset_indices),
            stamp_references=resolve_preset_indices,
        ))
        # The active mode's Rainbow pair as the normaliser stores it: a missing member is the shared model's mirror.
        active = built[mode]
        pair = type(active).stored_rainbow(get, {"mode": mode, "rainbow_enabled": shared.rainbow_enabled,
                                                 "rainbow_speed": shared.rainbow_speed})
        if any(getattr(active, key) != value for key, value in pair.items()):
            built[mode] = replace(active, **pair)
        borrowed = {}
        for key in get_borrowed_setting_keys(mode):
            owner = visualizer_setting_slice(key)
            if owner not in built:
                borrowed[key] = visualizer_slice_model(owner).read_key(key, lambda name, default: get(name, default))
        return cls(shared, built, borrowed)

    @classmethod
    def for_activation(cls, config: Mapping[str, Any]) -> "VisualizerSettings":
        """What an activation draws from its resolved config (canonical, its indices resolved): the shared model, the
        active mode's model and its lenders', and the keys it borrows."""
        mode = coerce_visualizer_mode_id(config.get("mode", visualizer_default("mode")))
        return cls.from_mapping(config, apply_preset_overlay=False, resolve_preset_indices=False,
                                modes=activation_modes(mode))

    @classmethod
    def from_settings(cls, settings: Any, prefix: str = VISUALIZER_PREFIX) -> "VisualizerSettings":
        """Every mode's settings from the stored section (a missing key is its canonical default)."""
        section = settings.get(prefix, None)
        return cls.from_mapping(section if isinstance(section, Mapping) else {}, prefix=prefix,
                                apply_preset_overlay=False)

    # --- reading ----------------------------------------------------------------------------------------------
    @property
    def modes(self) -> Tuple[str, ...]:
        """The ids of the built mode models, in registry order."""
        return tuple(self._modes)

    def mode_model(self, mode_id: str) -> VisualizerModeModel:
        """One built mode's model (KeyError for a mode this value was not built with)."""
        key = coerce_visualizer_mode_id(mode_id)
        try:
            return self._modes[key]
        except KeyError:
            raise KeyError(f"the {key} model was not built (built: {', '.join(self._modes)})") from None

    @property
    def enabled_modes(self) -> tuple[str, ...]:
        """Derived canonical enabled-id view; never persisted as product state."""
        return resolve_effective_enabled_modes(self.shared.mode_activation)

    def kwargs(self) -> Dict[str, Any]:
        """What the runtime and the presentation are given: the shared values, the derived active values, the borrowed
        values and every built mode's fields, each a plain copy."""
        values = {key: plain_copy(value) for key, value in _field_values(self.shared).items()}
        values.update((key, plain_copy(value)) for key, value in self._derived.items())
        values.update((key, plain_copy(value)) for key, value in self._borrowed.items())
        for model in self._modes.values():
            values.update((key, plain_copy(value)) for key, value in _field_values(model).items())
        return values

    def to_dict(self, prefix: str = VISUALIZER_PREFIX) -> Dict[str, Any]:
        """The stored keys of the built slices (every key for a whole section), dotted, in stored order."""
        stored: Dict[str, Any] = {key: store(self.shared_value(key)) for key, store in SHARED_STORE_RULES.items()}
        stored.update((key, store(self.shared_value(key))) for key, store in preset_store_rules().items())
        for model in self._modes.values():
            stored.update(model.to_slice())
        return {f"{prefix}.{key}": stored[key] for key in visualizer_section_order() if key in stored}

    def shared_value(self, key: str) -> Any:
        return getattr(self.shared, key)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") or name in VisualizerSettings.__slots__:
            raise AttributeError(name)
        derived = self._derived
        if name in derived:
            return derived[name]
        if name in _shared_field_names():
            return getattr(self.shared, name)
        if name in self._borrowed:
            return self._borrowed[name]
        owner = visualizer_setting_slice(name)
        model = self._modes.get(owner) if owner is not None else None
        if model is not None and hasattr(model, name):
            return getattr(model, name)
        if owner is not None and owner not in self._modes:
            raise AttributeError(f"{name}: the {owner} model was not built (built: {', '.join(self._modes)})")
        raise AttributeError(name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VisualizerSettings):
            return NotImplemented
        return (self.shared == other.shared and self._modes == other._modes and self._borrowed == other._borrowed)

    __hash__ = None  # type: ignore[assignment]

    def __getstate__(self) -> tuple:
        return (self.shared, self._modes, self._borrowed, self._derived)

    def __setstate__(self, state: tuple) -> None:
        self.shared, self._modes, self._borrowed, self._derived = state

    def __repr__(self) -> str:
        return f"VisualizerSettings(mode={self.shared.mode!r}, modes={tuple(self._modes)!r})"

    # --- the technical profile --------------------------------------------------------------------------------
    def technical_modes(self) -> Tuple[str, ...]:
        """The technical profile modes this value can resolve: those of its built modes."""
        profiles = {get_technical_profile_mode(mode_id) for mode_id in self._modes}
        return tuple(mode_id for mode_id in PER_MODE_TECHNICAL_MODES if mode_id in profiles)

    def _resolve_mode_value_with(self, mode: str, base_key: str) -> Any:
        resolver = _PER_MODE_RESOLVERS[base_key]
        profile = get_technical_profile_mode(str(mode).lower())
        if profile not in PER_MODE_TECHNICAL_MODES:
            raise ValueError(f"invalid visualizer technical profile: {profile!r}")
        owned = {**get_owned_mode_setting_keys(profile, "technical"), **get_owned_mode_setting_keys(profile, "shared_bar")}
        if base_key not in owned:
            if base_key in _ACTIVE_MODE_SHARED_VISUAL_KEYS:
                raise ValueError(f"{profile} does not own shared bar appearance")
            return resolver(visualizer_default(f"spectrum_{base_key}"))
        attr_name = f"{profile}_{base_key}"
        value = getattr(self.mode_model(profile), attr_name)
        if value is None:
            value = visualizer_default(attr_name)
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
        """The Spectrum transient lane's mix: the Spectrum slice's, built or borrowed."""
        return float(getattr(self, "spectrum_lane_transient_mix"))

    def resolve_spectrum_lane_transient_mix_for_mode(self, mode: str) -> float:
        """The kick-lane transient mix one Spectrum-family mode consumes."""
        if str(mode).strip().lower() == "extruded_spectrum":
            return float(self.mode_model("extruded_spectrum").extruded_spectrum_lane_transient_mix)
        return self.resolve_spectrum_lane_transient_mix()

    def resolve_bubble_transient_mix_bass(self) -> float:
        return float(self.mode_model("bubble").bubble_transient_mix_bass)

    def resolve_bubble_transient_mix_vocal(self) -> float:
        return float(self.mode_model("bubble").bubble_transient_mix_vocal)


def _plain_keys(data: Mapping[str, Any], prefix: str) -> Mapping[str, Any]:
    """``data`` with its dotted keys (``<prefix>.<key>``) as plain ones; a dotted key wins over its plain twin."""
    dotted = f"{prefix}."
    if not any(isinstance(key, str) and key.startswith(dotted) for key in data):
        return data
    plain = {key: value for key, value in data.items() if not (isinstance(key, str) and key.startswith(dotted))}
    plain.update((key[len(dotted):], value) for key, value in data.items()
                 if isinstance(key, str) and key.startswith(dotted))
    return plain
