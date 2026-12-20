"""The Visualizer's slice models (settings proposals 1 and 4): one model per mode, each built from its own slice.

A mode model's fields are its slice's keys (``visualizer_setting_slice``): every control the mode's Settings spec
declares (``visualizer_mode_settings``), read through the control's admission, plus the keys the mode reads and
stores by its own rules (``KeyRule``). Its hand rules (``HandRule``) are the repairs the mode makes to its own keys
after reading them, before the controls admit theirs. A stamp is a key the mode stores as a constant that no field
holds (Bubble's gradient semantics version).

``from_slice`` and ``to_slice`` are the slice normaliser: a slice in, the mode's model, its stored slice out.
``normalize_slice`` adds what the normaliser stores from the raw slice rather than the model (the per-mode Rainbow
pair, which falls back to the shared mirrors for the active mode).

Readers take ``VisualizerSettings`` (``composite``), which holds the mode models built for it, so every rule has one
owner. A rule is declared with the keys it touches, and a model refuses a rule, a key or a stamp that is not
its own slice's: a rule given to the wrong mode fails where the model is built.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, make_dataclass, replace
from types import MappingProxyType
from typing import Any, Callable, ClassVar, Dict, Mapping, Tuple

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_registry import (
    get_owned_mode_setting_keys,
    get_setting_prefixes,
    mode_has_shared_bar_appearance,
    visualizer_setting_slice,
)
from core.settings.visualizer_mode_settings import read_control_value, require_mode_settings
from core.settings.visualizer_settings_contract import SPECIAL_PER_MODE_KEYS

VISUALIZER_PREFIX = "widgets.spotify_visualizer"

ReadValue = Callable[[str, Any], Any]
ReadModeValue = Callable[[str, Any], Any]

# The stored type of each technical (audio analysis) and shared bar appearance member, whichever mode owns it.
TECHNICAL_STORED_TYPES: Dict[str, Callable[[Any], Any]] = {
    "bar_fill_color": list,
    "bar_border_color": list,
    "bar_border_opacity": float,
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
}

_MISSING = object()
_STORE_RULES: Dict[type, Mapping[str, Callable[[Any], Any]]] = {}


def admit_rainbow(mode_id: str, values: Mapping[str, Any]) -> Dict[str, Any]:
    """The Rainbow pair ``values`` (``rainbow_enabled``, ``rainbow_speed``) as mode ``mode_id``'s own controls admit
    them: its toggle, and its speed slider's range (an out-of-range speed is brought into it, a value of no usable type
    is the member's default). A member the mode owns no key for keeps its value."""
    keys = get_owned_mode_setting_keys(mode_id, "rainbow")
    if not keys:
        return dict(values)
    spec = require_mode_settings(mode_id)
    return {member: (spec.control(keys[member]).admit(value, visualizer_default(keys[member]))
                     if member in keys else value)
            for member, value in values.items()}


def visualizer_default(key: str) -> Any:
    """One persisted Visualizer default from the canonical authority (the reader's own copy)."""
    return require_canonical_default(f"{VISUALIZER_PREFIX}.{key}")


@dataclass(frozen=True)
class KeyRule:
    """How a mode reads and stores one key its Settings spec does not declare. ``read(read_value, key, default)``
    gives the model's value; ``store(value)`` the stored one."""

    read: Callable[[ReadValue, str, Any], Any]
    store: Callable[[Any], Any]


def coerced(coerce: Callable[[Any], Any], store: Callable[[Any], Any] | None = None) -> KeyRule:
    """A key read as its stored value (the canonical default when missing) through ``coerce``, stored through
    ``store`` (``coerce`` again by default)."""
    return KeyRule(read=lambda read_value, key, default: coerce(read_value(key, default)), store=store or coerce)


@dataclass(frozen=True)
class HandRule:
    """A repair a mode makes to its own ``keys`` after they are read, before its controls admit theirs. ``apply``
    takes any object that holds the keys as attributes (the mode's model, or the flat model until step 3)."""

    keys: Tuple[str, ...]
    apply: Callable[[Any], None]


def shared_bar_rule(mode_id: str) -> HandRule:
    """A mode's shared bar appearance repaired: a missing fill or border colour is its default, an opacity that is
    not a number its default."""
    keys = get_owned_mode_setting_keys(mode_id, "shared_bar")

    def apply(target: Any) -> None:
        for member in ("bar_fill_color", "bar_border_color"):
            if getattr(target, keys[member]) is None:
                setattr(target, keys[member], visualizer_default(keys[member]))
        opacity = keys["bar_border_opacity"]
        try:
            value = float(getattr(target, opacity))
        except Exception:
            value = float(visualizer_default(opacity))
        setattr(target, opacity, value)
    return HandRule(tuple(keys.values()), apply)


class DefaultsView:
    """A model's default values, read-only: every mutable value read is the reader's own copy, so a fallback an
    admission hands back unchanged never shares a list with the cached model (or with another build)."""

    __slots__ = ("_values",)

    def __init__(self, values: Mapping[str, Any]):
        self._values = values

    def __getattr__(self, name: str) -> Any:
        try:
            value = self._values[name]
        except KeyError:
            raise AttributeError(name) from None
        return value if type(value) in (bool, int, float, str, type(None)) else deepcopy(value)


_DEFAULT_VIEWS: Dict[tuple, DefaultsView] = {}


def defaults_view(model: type) -> DefaultsView:
    """``model``'s defaults, built once per defaults profile (canonical defaults never change at runtime): building
    them inside every normalisation was a third of a whole-section pass on the GUI thread (a preset click, 18 Dec)."""
    from dataclasses import fields as _fields
    from core.settings.default_contract import _resolve_profile

    token = (model, _resolve_profile(None))
    view = _DEFAULT_VIEWS.get(token)
    if view is None:
        instance = model()
        view = _DEFAULT_VIEWS[token] = DefaultsView({item.name: getattr(instance, item.name)
                                                     for item in _fields(instance)})
    return view


class VisualizerModeModel:
    """The base of every mode's slice model (``mode_model`` builds each one as a dataclass)."""

    mode_id: ClassVar[str]
    own_rules: ClassVar[Mapping[str, KeyRule]]
    stamps: ClassVar[Mapping[str, Any]]
    hand_rules: ClassVar[Tuple[HandRule, ...]]
    read_rules: ClassVar[Mapping[str, Callable[[Any, Any], Any]]]

    def __post_init__(self) -> None:
        type(self).normalize_fields(self)

    # --- the rules -------------------------------------------------------------------------------------------
    @classmethod
    def controls(cls) -> tuple:
        return require_mode_settings(cls.mode_id).controls

    @classmethod
    def normalize_fields(cls, target: Any) -> None:
        """The mode's repairs on ``target``'s attributes: its hand rules, then each control's admission."""
        for rule in cls.hand_rules:
            rule.apply(target)
        for control in cls.controls():
            setattr(target, control.key,
                    control.admit(getattr(target, control.key), visualizer_default(control.key)))

    @classmethod
    def build_values(cls, read_value: ReadValue, read_mode_value: ReadModeValue | None = None) -> Dict[str, Any]:
        """The model's constructor values read through ``read_value(key, default)``. The owned technical, shared bar
        and special members are read through ``read_mode_value(suffix, default)``: by default the first of
        ``<mode>_<suffix>`` and ``<prefix><suffix>`` (each of the mode's setting prefixes) that is present."""
        values: Dict[str, Any] = {}
        for key, rule in cls.own_rules.items():
            values[key] = rule.read(read_value, key, visualizer_default(key))
        typed = cls._typed_reader(read_value)
        for control in cls.controls():
            default = visualizer_default(control.key)
            values[control.key] = control.admit(read_control_value(control, typed, default), default)
        read_member = read_mode_value or cls._member_reader(read_value)
        defaults = defaults_view(cls)
        spec = require_mode_settings(cls.mode_id)
        for suffix, key in cls._members():
            fallback = getattr(defaults, key)
            values[key] = spec.control(key).admit(read_member(suffix, fallback), fallback)
        return values

    @classmethod
    def store_rules(cls) -> Mapping[str, Callable[[Any], Any]]:
        """Each stored key's rule from the model's value, in stored order: its own keys, its stamps, its controls
        (built once per model, read-only: the spec and the registry never change at runtime)."""
        rules = _STORE_RULES.get(cls)
        if rules is None:
            rules = _STORE_RULES[cls] = MappingProxyType(cls._build_store_rules())
        return rules

    @classmethod
    def _build_store_rules(cls) -> Dict[str, Callable[[Any], Any]]:
        rules: Dict[str, Callable[[Any], Any]] = {key: rule.store for key, rule in cls.own_rules.items()}
        for key, value in cls.stamps.items():
            rules[key] = lambda _value, constant=value: deepcopy(constant)
        member_types = cls._member_stored_types()
        for control in cls.controls():
            rules[control.key] = member_types.get(control.key, control.coerce)
        return rules

    @classmethod
    def stored_rainbow(cls, lookup: Callable[[str], Any], shared: Mapping[str, Any]) -> Dict[str, Any]:
        """The mode's stored Rainbow pair, read from its raw slice (``lookup(key)``: None when missing) rather than
        from the model: a missing member of the active mode is the shared mirror's value, another mode's its own
        canonical default. Each is admitted by the mode's own control (``admit_rainbow``), as the model reads it."""
        keys = get_owned_mode_setting_keys(cls.mode_id, "rainbow")
        if not keys:
            return {}
        active = shared.get("mode") == cls.mode_id
        raw: Dict[str, Any] = {}
        for member in ("rainbow_enabled", "rainbow_speed"):
            value = None
            for prefix in get_setting_prefixes(cls.mode_id):
                value = lookup(f"{prefix}{member}")
                if value is not None:
                    break
            if value is None:
                value = shared[member] if active else visualizer_default(keys[member])
            raw[member] = value
        return {keys[member]: value for member, value in admit_rainbow(cls.mode_id, raw).items()}

    # --- the slice normaliser --------------------------------------------------------------------------------
    @classmethod
    def from_slice(cls, values: Mapping[str, Any], shared: Mapping[str, Any] | None = None):
        """The model of the mode's slice ``values`` (its stored keys; a missing one is its default). Current input
        only: a slice holding anything a load migration reads is refused (``LegacyVisualizerInput``)."""
        from core.settings.visualizer_migrations import refuse_legacy_visualizer_input

        refuse_legacy_visualizer_input(values, where=f"{cls.__name__}.from_slice")
        return cls.from_values(values.get)

    @classmethod
    def from_values(cls, read_value: ReadValue):
        """The model of the values ``read_value(key, default)`` reads (a whole section's reader, or a slice's): the
        caller has refused old input."""
        return cls(**cls.build_values(read_value))

    @classmethod
    def read_key(cls, key: str, read_value: ReadValue) -> Any:
        """One key of the slice as the model reads it, repairs aside (a key another mode's activation borrows,
        ``get_borrowed_setting_keys``): through its member reader, its own rule or its control's admission."""
        members = {member_key: suffix for suffix, member_key in cls._members()}
        default = visualizer_default(key)
        if key in members:
            fallback = getattr(defaults_view(cls), key)
            return require_mode_settings(cls.mode_id).control(key).admit(
                cls._member_reader(read_value)(members[key], fallback), fallback)
        if key in cls.own_rules:
            return cls.own_rules[key].read(read_value, key, default)
        control = require_mode_settings(cls.mode_id).control(key)
        return control.admit(read_control_value(control, cls._typed_reader(read_value), default), default)

    def to_slice(self) -> Dict[str, Any]:
        """The stored slice: every key of the mode's slice, in stored order."""
        return {key: store(getattr(self, key, None)) for key, store in type(self).store_rules().items()}

    @classmethod
    def normalize_slice(cls, values: Mapping[str, Any], shared: Mapping[str, Any]) -> Dict[str, Any]:
        """The canonical form of the mode's slice ``values`` given the canonical shared slice ``shared``."""
        return cls.from_slice(values, shared).with_stored_rainbow(values.get, shared).to_slice()

    def with_stored_rainbow(self, lookup: Callable[[str], Any], shared: Mapping[str, Any]):
        """This model with its Rainbow pair as the store keeps it (``stored_rainbow``): the one place the pair is
        applied, for a slice's normaliser and a whole section's composite alike."""
        pair = type(self).stored_rainbow(lookup, shared)
        if any(getattr(self, key) != value for key, value in pair.items()):
            return replace(self, **pair)
        return self

    # --- internals ----------------------------------------------------------------------------------------
    @classmethod
    def _typed_reader(cls, read_value: ReadValue) -> ReadValue:
        rules = cls.read_rules
        if not rules:
            return read_value

        def typed(key: str, fallback: Any) -> Any:
            value = read_value(key, fallback)
            rule = rules.get(key)
            return value if rule is None else rule(value, fallback)
        return typed

    @classmethod
    def _member_reader(cls, read_value: ReadValue) -> ReadModeValue:
        candidates_of: Dict[str, tuple] = {}

        def read_member(suffix: str, fallback: Any) -> Any:
            candidates = candidates_of.get(suffix)
            if candidates is None:
                prefixes = get_setting_prefixes(cls.mode_id)
                names = [f"{cls.mode_id}_{suffix}", *(f"{token}{suffix}" for token in prefixes)]
                candidates = candidates_of[suffix] = tuple(dict.fromkeys(names))
            for candidate in candidates:
                value = read_value(candidate, _MISSING)
                if value is not _MISSING:
                    return value
            return fallback
        return read_member

    @classmethod
    def _members(cls) -> Tuple[Tuple[str, str], ...]:
        """(suffix, key) of every member the mode reads through its member reader: its technical and shared bar
        families and its special per-mode keys."""
        members = [*get_owned_mode_setting_keys(cls.mode_id, "technical").items(),
                   *get_owned_mode_setting_keys(cls.mode_id, "shared_bar").items()]
        members.extend((suffix, key) for mode, suffix, key, _coerce in SPECIAL_PER_MODE_KEYS if mode == cls.mode_id)
        return tuple(members)

    @classmethod
    def _member_stored_types(cls) -> Dict[str, Callable[[Any], Any]]:
        types = {key: TECHNICAL_STORED_TYPES[suffix]
                 for family in ("technical", "shared_bar")
                 for suffix, key in get_owned_mode_setting_keys(cls.mode_id, family).items()}
        types.update({key: coerce for mode, _suffix, key, coerce in SPECIAL_PER_MODE_KEYS if mode == cls.mode_id})
        return types


def mode_model(
    mode_id: str,
    name: str,
    *,
    module: str,
    own_rules: Mapping[str, KeyRule] | None = None,
    stamps: Mapping[str, Any] | None = None,
    hand_rules: Tuple[HandRule, ...] = (),
    read_rules: Mapping[str, Callable[[Any, Any], Any]] | None = None,
    doc: str = "",
) -> type:
    """The slice model of ``mode_id``: a dataclass whose fields are its own keys and its controls' keys, each
    defaulting to its canonical default. Every key it is given, and every key a hand rule touches, must be in the
    mode's slice; a control's key may not also be one of its own. A mode that owns the shared bar appearance family
    (the registry says which) repairs it first (``shared_bar_rule``). ``module`` is the module that binds it to ``name``
    (so a model pickles)."""
    own_rules = dict(own_rules or {})
    stamps = dict(stamps or {})
    if mode_has_shared_bar_appearance(mode_id):
        hand_rules = (shared_bar_rule(mode_id), *hand_rules)
    read_rules = dict(read_rules or {})
    controls = tuple(control.key for control in require_mode_settings(mode_id).controls)
    named = [*own_rules, *stamps, *read_rules, *(key for rule in hand_rules for key in rule.keys)]
    foreign = sorted({key for key in named if visualizer_setting_slice(key) != mode_id})
    if foreign:
        raise ValueError(f"{name} ({mode_id}) was given keys of another slice: {foreign}")
    doubled = sorted((set(own_rules) | set(stamps)) & set(controls))
    if doubled:
        raise ValueError(f"{name} ({mode_id}) declares keys its Settings spec declares: {doubled}")
    fields = [(key, Any, field(default_factory=lambda key=key: visualizer_default(key)))
              for key in (*own_rules, *controls)]
    return make_dataclass(name, fields, bases=(VisualizerModeModel,), module=module, namespace={
        "mode_id": mode_id, "own_rules": own_rules, "stamps": stamps, "hand_rules": tuple(hand_rules),
        "read_rules": read_rules, "__doc__": doc or f"The {mode_id} slice model.",
    })
