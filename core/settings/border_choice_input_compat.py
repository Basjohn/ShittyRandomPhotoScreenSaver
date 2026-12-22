"""Input-only compatibility for the two older Borderless switches.

Until 22 Dec 2026 ``ui.settings_borderless`` and ``widgets.global.borderless`` were booleans: true hid the borders,
false left them to the theme. Both are a choice of three now (``core.settings.surface_borders``). A stored true was
someone's choice and becomes ``borderless``. A stored false is the old default (a save writes every value) and meant
what the new default means, so it is dropped and the theme decides, exactly as it did. A current value always wins.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.settings.surface_borders import BORDERLESS

OLDER_SETTINGS_SWITCH = "settings_borderless"
OLDER_WIDGETS_SWITCH = "borderless"


def _bridged(section: Any, older: str, current: str) -> dict[str, Any] | None:
    """``section`` without its older switch, or None when it has none."""
    if not isinstance(section, Mapping) or older not in section:
        return None
    projected = dict(section)
    if projected.pop(older) is True:
        projected.setdefault(current, BORDERLESS)
    return projected


def bridge_border_choices(root: Mapping[str, Any]) -> dict[str, Any]:
    """The sections of ``root`` (its ``ui`` and ``widgets``) that held an older switch, in the current form; empty when
    neither did. ``root`` is never changed."""
    changed: dict[str, Any] = {}
    ui = _bridged(root.get("ui"), OLDER_SETTINGS_SWITCH, "settings_borders")
    if ui is not None:
        changed["ui"] = ui
    widgets = root.get("widgets")
    if isinstance(widgets, Mapping):
        section = _bridged(widgets.get("global"), OLDER_WIDGETS_SWITCH, "borders")
        if section is not None:
            changed["widgets"] = {**widgets, "global": section}
    return changed


__all__ = ["bridge_border_choices"]
