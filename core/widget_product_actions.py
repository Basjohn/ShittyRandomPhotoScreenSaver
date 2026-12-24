"""Presentation-neutral product consequences for retained family actions.

Retained QML/presentations emit semantic actions.  This module keeps the small
mapping/lifecycle consequences independently testable without giving QML, a
family adapter, or a retained presentation Settings/browser ownership.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rendering.custom_layout_contract import normalize_screen_signature, saved_screen_signature_aliases

_CLOCK_WIDGET_IDS = frozenset({"clock", "clock2", "clock3"})
_CLOCK_DISPLAY_MODES = frozenset({"analog", "digital"})


def update_clock_display_mode_override(
    widgets: Mapping[str, Any],
    *,
    widget_id: str,
    display_identity: str,
    normalized_mode: str,
) -> tuple[dict[str, Any], bool]:
    """Return a detached widgets map with one per-display Clock mode override.

    The shared ``display_mode`` baseline is intentionally untouched.  Only the
    requested Clock instance's ``display_mode_overrides[screen_signature]`` is
    changed, preserving mixed analogue/digital state across displays.
    """

    normalized_widget_id = str(widget_id or "")
    identity = normalize_screen_signature(str(display_identity or "").strip())
    mode = str(normalized_mode or "").strip().lower()
    if normalized_widget_id not in _CLOCK_WIDGET_IDS:
        raise ValueError(f"unsupported Clock widget id: {normalized_widget_id!r}")
    if not identity:
        raise ValueError("Clock display identity must not be empty")
    if mode not in _CLOCK_DISPLAY_MODES:
        raise ValueError(f"unsupported Clock display mode: {mode!r}")

    result = dict(widgets) if isinstance(widgets, Mapping) else {}
    section_value = result.get(normalized_widget_id, {})
    section = dict(section_value) if isinstance(section_value, Mapping) else {}
    overrides_value = section.get("display_mode_overrides", {})
    overrides = (
        dict(overrides_value)
        if isinstance(overrides_value, Mapping)
        else {}
    )
    aliases = saved_screen_signature_aliases((identity,), overrides)
    old_keys = [key for key in aliases if key != identity and key in overrides]
    if overrides.get(identity) == mode and not old_keys:
        return result, False

    for key in old_keys:
        overrides.pop(key)
    overrides[identity] = mode
    section["display_mode_overrides"] = overrides
    result[normalized_widget_id] = section
    return result, True


__all__ = ["update_clock_display_mode_override"]
