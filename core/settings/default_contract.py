"""Lightweight canonical defaults lookup and profile overlay contract.

This module deliberately imports only the editable defaults data modules.  It is
safe for settings models and early-startup readers to use without importing the
heavier visualizer normalization/model graph owned by :mod:`core.settings.defaults`.

Product defaults have one authority:

* ``default_settings.DEFAULT_SETTINGS`` for the Normal/Screensaver profile;
* ``default_profile_overrides.PROFILE_DEFAULT_OVERRIDES`` for genuine profile
  differences such as Dashboard always-on-top behavior.

No reader should invent a second persisted product default in a call-site
literal.  Defensive reads may ask this module for the canonical value instead.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from typing import Any, Mapping

from .default_profile_overrides import PROFILE_DEFAULT_OVERRIDES
from .default_settings import DEFAULT_SETTINGS

NORMAL_PROFILE = "Screensaver"
DASHBOARD_PROFILE = "Dashboard"
MISSING_DEFAULT = object()


def _resolve_profile(application: str | None) -> str:
    return DASHBOARD_PROFILE if application == DASHBOARD_PROFILE else NORMAL_PROFILE


@lru_cache(maxsize=2)
def _canonical_defaults_readonly(profile: str) -> dict[str, Any]:
    """Cached, read-only canonical tree for a profile.

    Built once per profile from the immutable module-level ``DEFAULT_SETTINGS``
    (never mutated at runtime). Callers MUST treat the result as read-only:
    :func:`get_canonical_default` only traverses it and deep-copies the single
    leaf value it returns, so the shared tree is never mutated. This keeps a
    single-key lookup O(path depth) instead of deep-copying the whole ~1450-node
    defaults tree on every ``SettingsManager.get()`` (that per-call full-tree copy
    was ~0.5ms, enough to stall hot paths that read settings per frame/event).
    """
    defaults = deepcopy(DEFAULT_SETTINGS)
    if profile == DASHBOARD_PROFILE:
        defaults = merge_default_overrides(
            defaults,
            PROFILE_DEFAULT_OVERRIDES.get(DASHBOARD_PROFILE, {}),
        )
    return defaults


def merge_default_overrides(
    base: Mapping[str, Any],
    overrides: Mapping[str, Any],
) -> dict[str, Any]:
    """Deep-merge one profile override mapping without mutating either input."""

    merged = deepcopy(dict(base))
    for key, value in overrides.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = merge_default_overrides(current, value)
        else:
            merged[key] = deepcopy(value)
    return merged


def get_raw_default_settings(application: str | None = None) -> dict[str, Any]:
    """Return editable canonical defaults with the selected profile overlay.

    Unlike ``defaults.get_default_settings()``, this lightweight accessor does
    not invoke visualizer normalization.  It is intended for authority lookup,
    parser defaults and early startup where importing the model graph would
    create a cycle.
    """

    profile = DASHBOARD_PROFILE if application == DASHBOARD_PROFILE else NORMAL_PROFILE
    defaults = deepcopy(DEFAULT_SETTINGS)
    if profile == DASHBOARD_PROFILE:
        defaults = merge_default_overrides(
            defaults,
            PROFILE_DEFAULT_OVERRIDES.get(DASHBOARD_PROFILE, {}),
        )
    return defaults


def get_canonical_default(
    key: str,
    application: str | None = None,
    *,
    missing: Any = MISSING_DEFAULT,
) -> Any:
    """Return one canonical default by dotted path, or *missing* if absent.

    Dots are treated as path separators only while traversing mappings.  If the
    remaining suffix exists as one literal mapping key it wins, preserving
    semantic keys such as Widget Theme colour-role names that intentionally
    contain dots.
    """

    profile, path = _resolve_profile(application), str(key or "").strip()
    value = _canonical_leaf(profile, path)
    if value is MISSING_DEFAULT:
        return missing
    # Immutable leaves are shared; anything a caller could mutate is its own copy. A flat list or mapping of immutable
    # leaves (colours, ranges, directions: most of a Visualizer model's thousands of reads) is copied shallowly, which is
    # the same copy deepcopy makes without its recursion (a preset step read ~6000 defaults on the GUI thread).
    shape = _canonical_shape(profile, path)
    if shape is _SHARED:
        return value
    if shape is _FLAT:
        return value.copy()
    return deepcopy(value)


@lru_cache(maxsize=8192)
def _frozen_canonical_leaf(profile: str, key: str) -> Any:
    from core.settings.stored_values import freeze
    return freeze(_canonical_leaf(profile, key))


def frozen_canonical_default(
    key: str,
    application: str | None = None,
    *,
    missing: Any = MISSING_DEFAULT,
) -> Any:
    """One canonical default, read-only and shared (``stored_values.freeze``, once per key): what a settings read hands
    out, with no copy, where ``get_canonical_default`` hands out the caller's own copy (proposal 3)."""
    profile, path = _resolve_profile(application), str(key or "").strip()
    if _canonical_leaf(profile, path) is MISSING_DEFAULT:
        return missing
    return _frozen_canonical_leaf(profile, path)


_IMMUTABLE_LEAVES = frozenset({bool, int, float, str, type(None)})
_SHARED, _FLAT, _NESTED = object(), object(), object()


@lru_cache(maxsize=8192)
def _canonical_shape(profile: str, key: str) -> object:
    """How one cached default is handed out: shared (immutable), a shallow copy (a list or dict whose every element is
    immutable) or a deep copy."""
    value = _canonical_leaf(profile, key)
    kind = type(value)
    if kind in _IMMUTABLE_LEAVES:
        return _SHARED
    if kind is list and all(type(item) in _IMMUTABLE_LEAVES for item in value):
        return _FLAT
    if kind is dict and all(type(item) in _IMMUTABLE_LEAVES for item in value.values()):
        return _FLAT
    return _NESTED


@lru_cache(maxsize=8192)
def _canonical_leaf(profile: str, key: str) -> Any:
    """One looked-up default per (profile, dotted key), held privately and never handed out
    mutable. Model builds read thousands of defaults (a Visualizer settings model alone ~660),
    so the dotted walk is paid once per key rather than once per read."""
    return lookup_default_path(_canonical_defaults_readonly(profile), key)


def lookup_default_path(
    tree: Mapping[str, Any],
    key: str,
    *,
    missing: Any = MISSING_DEFAULT,
) -> Any:
    """Deep-copy the value at dotted *key* in a read-only defaults tree.

    Shared by the raw and resolved default lookups so both keep one dotted-path
    rule (a literal dotted key wins over traversal).
    """

    key_text = str(key or "").strip()
    if not key_text:
        return missing

    current: Any = tree
    parts = key_text.split(".")
    index = 0
    while index < len(parts):
        if not isinstance(current, Mapping):
            return missing

        remainder = ".".join(parts[index:])
        if remainder in current:
            return deepcopy(current[remainder])

        part = parts[index]
        if part not in current:
            return missing
        current = current[part]
        index += 1

    return deepcopy(current)


def require_canonical_default(
    key: str,
    application: str | None = None,
) -> Any:
    """Return one canonical default and fail loudly if the schema is incomplete."""

    value = get_canonical_default(key, application, missing=MISSING_DEFAULT)
    if value is MISSING_DEFAULT:
        raise KeyError(f"Canonical defaults are missing persisted product key: {key}")
    return value


# Widgets -> General "Card Border Width": the one admitted range and resolver.
# Every card consumer (ordinary families, the Visualizer card, the Studio's live
# card chrome) draws ``resolve_card_border_width_px``; the General page's integer
# spin shows and writes ``resolve_card_border_width_setting_px``.
CARD_BORDER_WIDTH_KEY = "widgets.global.card_border_width_px"
CARD_BORDER_WIDTH_MIN_PX = 0
CARD_BORDER_WIDTH_MAX_PX = 12


def admit_card_border_width_px(value: object) -> float:
    """Admit one stored card-border width as drawn pixels.

    A finite number (or numeric text) is clamped to the admitted range and a
    fractional width is drawn as stored. Anything else (missing, ``None``,
    non-numeric, NaN, infinite) resolves to the canonical default.
    """

    canonical = float(require_canonical_default(CARD_BORDER_WIDTH_KEY))
    try:
        width = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        width = canonical
    if width != width or width in (float("inf"), float("-inf")):
        width = canonical
    return max(float(CARD_BORDER_WIDTH_MIN_PX), min(float(CARD_BORDER_WIDTH_MAX_PX), width))


WIDGETS_BORDERLESS_KEY = "widgets.global.borderless"


def resolve_widgets_borderless(widgets_config: Mapping[str, Any] | object) -> bool:
    """Whether Widget Themes' Borderless latch is set (missing or malformed: not latched)."""

    values = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    return isinstance(values, Mapping) and values.get("borderless") is True


def resolve_card_border_width_px(widgets_config: Mapping[str, Any] | object) -> float:
    """Resolve the Widgets -> General card-border width every card draws.

    Borderless draws none; the stored width is kept (see
    ``resolve_card_border_width_setting_px``) so un-latching restores it.
    """

    if resolve_widgets_borderless(widgets_config):
        return 0.0
    return _stored_card_border_width_px(widgets_config)


def _stored_card_border_width_px(widgets_config: Mapping[str, Any] | object) -> float:
    values = widgets_config.get("global", {}) if isinstance(widgets_config, Mapping) else {}
    if not isinstance(values, Mapping):
        values = {}
    return admit_card_border_width_px(values.get("card_border_width_px"))


def admit_card_border_width_setting_px(value: object) -> int:
    """Admit one width as the whole pixels the General page shows and saves.

    Settings admits whole pixels: the drawn width truncated, so the page never
    disagrees with a card about anything but a hand-edited fraction.
    """

    return int(admit_card_border_width_px(value))


def resolve_card_border_width_setting_px(widgets_config: Mapping[str, Any] | object) -> int:
    """The General page's whole-pixel card-border width for ``widgets_config``."""

    return int(_stored_card_border_width_px(widgets_config))


# Display -> Image Timing "Change Image Every": the one admitted range of ``timing.interval``, in whole
# seconds. Settings' control, Guided Setup's row and the stored-value repair all read it from here.
IMAGE_INTERVAL_KEY = "timing.interval"
IMAGE_INTERVAL_MIN_SECONDS = 1
IMAGE_INTERVAL_MAX_SECONDS = 3600
IMAGE_INTERVAL_STEP_SECONDS = 1


__all__ = [
    "IMAGE_INTERVAL_KEY",
    "IMAGE_INTERVAL_MAX_SECONDS",
    "IMAGE_INTERVAL_MIN_SECONDS",
    "IMAGE_INTERVAL_STEP_SECONDS",
    "CARD_BORDER_WIDTH_KEY",
    "CARD_BORDER_WIDTH_MAX_PX",
    "CARD_BORDER_WIDTH_MIN_PX",
    "admit_card_border_width_px",
    "admit_card_border_width_setting_px",
    "resolve_card_border_width_px",
    "resolve_card_border_width_setting_px",
    "WIDGETS_BORDERLESS_KEY",
    "resolve_widgets_borderless",
    "DASHBOARD_PROFILE",
    "MISSING_DEFAULT",
    "NORMAL_PROFILE",
    "frozen_canonical_default",
    "get_canonical_default",
    "get_raw_default_settings",
    "lookup_default_path",
    "merge_default_overrides",
    "require_canonical_default",
]
