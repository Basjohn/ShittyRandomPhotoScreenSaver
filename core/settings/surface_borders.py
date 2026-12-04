"""Borderless Settings: the one stored switch and which theme roles are decorative borders.

``ui.settings_borderless`` (default off) removes the Settings dialog's decorative borders by projecting every
decorative border role of the active theme to transparent, exactly like the surface-opacity adjustment projects
fills. It is one stored setting, never a theme and never a per-theme fork. Focus indication, colour-swatch frames
and the connector rails (a derived role of their own) are not decoration and stay.
The cached flag is a process rendering projection, not persistence.
"""
from __future__ import annotations

from collections.abc import Mapping

SETTINGS_BORDERLESS_KEY = "ui.settings_borderless"

_settings_borderless = False


def resolve_settings_borderless(ui_config: Mapping | object) -> bool:
    """Whether Borderless Settings is latched (missing or malformed: not latched)."""
    return isinstance(ui_config, Mapping) and ui_config.get("settings_borderless") is True


def settings_borderless() -> bool:
    return _settings_borderless


def project_settings_borderless(value: object) -> bool:
    """Cache one admitted persisted value at an existing Settings application edge."""
    global _settings_borderless
    admitted = value is True
    if admitted == _settings_borderless:
        return False
    _settings_borderless = admitted
    return True


def is_decorative_border_role(token: str) -> bool:
    """A theme colour role that draws a decorative edge (not focus feedback, not swatch content)."""
    if "border" not in token and "outline" not in token:
        return False
    return not (token.endswith("focus_border") or token == "swatch.border")
