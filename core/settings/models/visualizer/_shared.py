"""The Visualizer's shared slice model (settings proposals 1 and 4): the keys no mode owns.

The shared slice holds the selection (``mode``, each mode's preset index and the preset references), the widget's own
keys (admission, display, placement, the Expanded Visualizer intent and overlays) and the active mode's Rainbow
mirrors. Its one read of another slice is declared here: the mirrors come from the active mode's slice.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Mapping, Tuple

from core.settings.fullscreen_overlays import normalize_fullscreen_overlays
from core.settings.models.visualizer._mode_model import VISUALIZER_PREFIX, admit_rainbow, visualizer_default
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    coerce_visualizer_mode_id,
    get_owned_mode_setting_keys,
    get_preset_key,
    get_setting_prefixes,
    normalize_visualizer_mode_activation,
)
from core.settings.visualizer_preset_indices import (
    PRESET_REFERENCES_KEY,
    normalize_preset_references,
    resolve_all_preset_indices_from_mapping,
    stamp_preset_references,
    with_default_choices,
)
from core.settings.visualizer_settings_contract import resolve_visualizer_active_mode_rainbow_state

_EXPANDED_DISPLAY_TRUE = frozenset({"1", "true", "yes", "on"})
_EXPANDED_DISPLAY_FALSE = frozenset({"0", "false", "no", "off"})
_MISSING = object()


def normalize_expanded_display_requested(value: Any) -> bool:
    """The persisted Expanded Visualizer intent as a strict bool (plan 01 §0.3, M1).

    ``widgets.spotify_visualizer.expanded_display_requested`` is a product-level user intent: one value per settings
    profile, never part of a mode preset or the Custom payload, and never a mirror of mode, monitor or geometry.
    Booleans pass, the usual boolean spellings (and 0/1) are read, and anything else (a malformed import, a hand
    edit) falls back to the canonical default rather than to ``bool(value)``, so ``"off"`` or a stray list can
    never turn expansion on.
    """

    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _EXPANDED_DISPLAY_TRUE:
            return True
        if text in _EXPANDED_DISPLAY_FALSE:
            return False
    default = visualizer_default("expanded_display_requested")
    if not isinstance(default, bool):
        raise TypeError("canonical widgets.spotify_visualizer.expanded_display_requested must be a bool")
    return default


#: ``widgets.spotify_visualizer.when_nothing_plays``: Idle moves gently on, Pause dims and stands still
#: (Docs/Future_Work/Pause_Controls_and_Hidden_Work.md, decision 22).
WHEN_NOTHING_PLAYS_IDLE = "idle"
WHEN_NOTHING_PLAYS_PAUSE = "pause"


def normalize_when_nothing_plays(value: Any) -> str:
    """What the Visualizers do while no music plays: one user choice per profile, for every mode, never part of a
    preset. Anything but the two choices is the canonical default."""

    if value in (WHEN_NOTHING_PLAYS_IDLE, WHEN_NOTHING_PLAYS_PAUSE):
        return str(value)
    return visualizer_default("when_nothing_plays")


# The widget's outer route (admission, display, placement): each one's canonical value is its own stored value
# coerced, read by no migration, preset or other setting. They are shared keys: a widgets write that changes only these
# (a display move's Save) pays the shared slice's pass, every mode slice coming from the slice memo.
_ROUTE_READS: Dict[str, Callable[[Any], Any]] = {
    "enabled": bool,
    "visualizers_enabled": bool,
    "monitor": str,
    "position": str,
}
VISUALIZER_ROUTE_SETTINGS: Tuple[str, ...] = tuple(_ROUTE_READS)

# The shared keys' stored forms, in stored order (the preset indices follow, ``preset_store_rules``).
SHARED_STORE_RULES: Dict[str, Callable[[Any], Any]] = {
    "enabled": bool,
    "visualizers_enabled": bool,
    "monitor": str,
    "position": str,
    "mode": str,
    # Persisted per-mode capability activation. Every registered mode owns one
    # explicit boolean, mirroring transition dormancy; the enabled-id tuple is
    # derived only for runtime/UI consumers.
    "mode_activation": normalize_visualizer_mode_activation,
    # Expanded Visualizer intent: live-section state only (no mode prefix, so presets and Custom never carry it).
    "expanded_display_requested": normalize_expanded_display_requested,
    # Expanded Visualizer overlays (M3b): one global Visualizer setting, no mode prefix (presets never carry it).
    "fullscreen_overlays": normalize_fullscreen_overlays,
    # The stored preset references (identity + catalogue per mode) beside the slot indices (1C.1).
    "preset_references": normalize_preset_references,
    "rainbow_enabled": bool,
    "rainbow_speed": float,
    # Idle or Pause while nothing plays: one global Visualizer setting, no mode prefix (presets never carry it).
    "when_nothing_plays": normalize_when_nothing_plays,
}


def visualizer_route_value(key: str, value: Any) -> Any:
    """The canonical stored form of one route setting: its read coercion, then its stored form."""

    return SHARED_STORE_RULES[key](_ROUTE_READS[key](value))


def preset_store_rules() -> Dict[str, Callable[[Any], Any]]:
    return {get_preset_key(mode_id): int for mode_id in VISUALIZER_MODE_IDS}


def coerce_preset_index(raw: Any, *, default: int = 0) -> int:
    """A safe integer preset index from persisted mapping data."""

    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def resolve_mapping_preset_indices(
    raw: Mapping[str, Any],
    *,
    prefix: str,
    resolve_preset_indices: bool,
) -> Dict[str, int]:
    """Every mode's preset index from a persisted Visualizer mapping: resolved against the current catalogue, or
    each stored index as it is."""

    if resolve_preset_indices:
        return resolve_all_preset_indices_from_mapping(raw, prefix=prefix)

    return {
        get_preset_key(mode_id): coerce_preset_index(
            raw.get(
                get_preset_key(mode_id),
                raw.get(
                    f"{prefix}.{get_preset_key(mode_id)}",
                    visualizer_default(get_preset_key(mode_id)),
                ),
            )
        )
        for mode_id in VISUALIZER_MODE_IDS
    }


def rainbow_mirrors(mode: str, read_active_mode_value: Callable[[str, Any], Any]) -> Dict[str, Any]:
    """The shared Rainbow mirrors. A mode that owns a Rainbow family mirrors its own members, read raw and admitted by
    its controls exactly as the members are stored (``admit_rainbow``), so a member and its mirror always agree. A
    mode that owns none has the mirrors' defaults: a stray member key in its slice is never read, and its activation
    never reads the shared mirrors (``tests/test_visualizer_mode_activation_memo.py``)."""
    if not get_owned_mode_setting_keys(mode, "rainbow"):
        return resolve_visualizer_active_mode_rainbow_state(lambda _key, default: default)
    return admit_rainbow(mode, {"rainbow_enabled": read_active_mode_value("rainbow_enabled", False),
                                "rainbow_speed": read_active_mode_value("rainbow_speed", 0.5)})


def active_mode_reader(read_value: Callable[[str, Any], Any], active_mode: str) -> Callable[[str, Any], Any]:
    """A reader of the active mode's own member ``<prefix><key>`` (each of its setting prefixes, then
    ``<mode>_<key>``), the caller's default when it holds none: how the shared mirrors are read."""

    def read(key: str, default: Any) -> Any:
        for token in get_setting_prefixes(str(active_mode)):
            value = read_value(f"{token}{key}", _MISSING)
            if value is not _MISSING:
                return value
        if active_mode:
            value = read_value(f"{active_mode}_{key}", _MISSING)
            if value is not _MISSING:
                return value
        return default
    return read


def _with_preset_fields(cls):
    """One preset index field per registered mode, defaulting to its canonical default."""
    annotations = cls.__dict__.get("__annotations__", {})
    for mode_id in VISUALIZER_MODE_IDS:
        key = get_preset_key(mode_id)
        annotations[key] = "int"
        setattr(cls, key, field(default_factory=lambda key=key: visualizer_default(key)))
    cls.__annotations__ = annotations
    return cls


@dataclass
@_with_preset_fields
class VisualizerSharedModel:
    """The shared slice: the selection, the widget's own keys and the active mode's Rainbow mirrors."""

    enabled: bool = field(default_factory=lambda: visualizer_default("enabled"))
    visualizers_enabled: bool = field(default_factory=lambda: visualizer_default("visualizers_enabled"))
    monitor: str = field(default_factory=lambda: visualizer_default("monitor"))
    position: str = field(default_factory=lambda: visualizer_default("position"))
    mode: str = field(default_factory=lambda: visualizer_default("mode"))
    mode_activation: Dict[str, bool] = field(
        default_factory=lambda: normalize_visualizer_mode_activation(visualizer_default("mode_activation")))
    expanded_display_requested: bool = field(
        default_factory=lambda: normalize_expanded_display_requested(visualizer_default("expanded_display_requested")))
    fullscreen_overlays: Dict[str, Any] = field(
        default_factory=lambda: normalize_fullscreen_overlays(visualizer_default("fullscreen_overlays")))
    preset_references: Dict[str, Dict[str, str]] = field(
        default_factory=lambda: normalize_preset_references(visualizer_default(PRESET_REFERENCES_KEY)))
    rainbow_enabled: bool = field(default_factory=lambda: visualizer_default("rainbow_enabled"))
    rainbow_speed: float = field(default_factory=lambda: visualizer_default("rainbow_speed"))
    when_nothing_plays: str = field(default_factory=lambda: visualizer_default("when_nothing_plays"))

    def __post_init__(self) -> None:
        type(self).normalize_fields(self)

    @staticmethod
    def normalize_fields(target: Any) -> None:
        """The shared repairs on the model's attributes (run by ``__post_init__``)."""
        target.expanded_display_requested = normalize_expanded_display_requested(target.expanded_display_requested)
        target.fullscreen_overlays = normalize_fullscreen_overlays(target.fullscreen_overlays)
        target.preset_references = normalize_preset_references(target.preset_references)
        target.when_nothing_plays = normalize_when_nothing_plays(target.when_nothing_plays)

    @staticmethod
    def build_values(
        read_value: Callable[[str, Any], Any],
        read_active_mode_value: Callable[[str, Any], Any],
        *,
        mode: str,
        preset_indices: Mapping[str, int],
        stamp_references: bool,
    ) -> Dict[str, Any]:
        """The model's constructor values: the widget's keys read through ``read_value(key, default)``, the Rainbow
        mirrors through ``read_active_mode_value``, ``mode`` and the preset indices as resolved by the caller (the
        references stamped from them when ``stamp_references``)."""
        values: Dict[str, Any] = {key: coerce(read_value(key, visualizer_default(key)))
                                  for key, coerce in _ROUTE_READS.items()}
        values["expanded_display_requested"] = normalize_expanded_display_requested(
            read_value("expanded_display_requested", visualizer_default("expanded_display_requested")))
        values["fullscreen_overlays"] = normalize_fullscreen_overlays(
            read_value("fullscreen_overlays", visualizer_default("fullscreen_overlays")))
        values["preset_references"] = normalize_preset_references(
            read_value(PRESET_REFERENCES_KEY, visualizer_default(PRESET_REFERENCES_KEY)))
        values["when_nothing_plays"] = normalize_when_nothing_plays(
            read_value("when_nothing_plays", visualizer_default("when_nothing_plays")))
        values["mode"] = mode
        # The mirrors are the active mode's own members as its controls admit them (the runtime reads the mirrors).
        values.update(rainbow_mirrors(mode, read_active_mode_value))
        values.update(preset_indices)
        values["mode_activation"] = normalize_visualizer_mode_activation(
            read_value("mode_activation", visualizer_default("mode_activation")))
        if stamp_references:
            # Resolved against the current catalogue (by identity where the catalogue changed): the stored
            # references follow the indices, so the next save repairs a reference that no longer resolved.
            values["preset_references"] = stamp_preset_references(preset_indices)
        return values

    @staticmethod
    def store_rules() -> Dict[str, Callable[[Any], Any]]:
        return {**SHARED_STORE_RULES, **preset_store_rules()}

    @classmethod
    def from_slice(
        cls,
        values: Mapping[str, Any],
        members: Mapping[str, Mapping[str, Any]],
        *,
        resolve_preset_indices: bool = True,
    ) -> "VisualizerSharedModel":
        """The model of the shared slice ``values``; ``members`` are the mode slices it may read (the active one, for
        the Rainbow mirrors). With ``resolve_preset_indices`` each index is resolved against the current catalogue
        and the references follow it."""
        from core.settings.visualizer_migrations import refuse_legacy_visualizer_input

        refuse_legacy_visualizer_input(values, where="VisualizerSharedModel.from_slice")
        values = with_default_choices(values)
        mode = coerce_visualizer_mode_id(values.get("mode", visualizer_default("mode")))
        active = members.get(mode) or {}
        indices = resolve_mapping_preset_indices(values, prefix=VISUALIZER_PREFIX,
                                                 resolve_preset_indices=resolve_preset_indices)
        return cls(**cls.build_values(values.get, active_mode_reader(active.get, mode), mode=mode,
                                      preset_indices=indices, stamp_references=resolve_preset_indices))

    def to_slice(self) -> Dict[str, Any]:
        return {key: store(getattr(self, key)) for key, store in self.store_rules().items()}

    @staticmethod
    def read_keys(values: Mapping[str, Any]) -> tuple[tuple[str, str], ...]:
        """What the normalisation of the shared slice ``values`` reads of the member slices, as (slice id, key): the
        active mode's own Rainbow members, every name ``active_mode_reader`` tries (``sliced_roots.SliceMemo`` keeps a
        shared slice only while each holds the same value, or stays missing)."""
        mode = coerce_visualizer_mode_id(values.get("mode", visualizer_default("mode")))
        names = []
        for key in ("rainbow_enabled", "rainbow_speed"):
            names.extend(f"{token}{key}" for token in get_setting_prefixes(mode))
            names.append(f"{mode}_{key}")
        return tuple((mode, name) for name in dict.fromkeys(names))

    @classmethod
    def normalize_slice(
        cls,
        values: Mapping[str, Any],
        members: Mapping[str, Mapping[str, Any]],
        *,
        resolve_preset_indices: bool = True,
    ) -> Dict[str, Any]:
        """The canonical form of the shared slice ``values`` (``members``: the raw mode slices)."""
        return cls.from_slice(values, members, resolve_preset_indices=resolve_preset_indices).to_slice()
