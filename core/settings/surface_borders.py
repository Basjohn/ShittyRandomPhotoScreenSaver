"""Borderless Settings: the one stored switch and which theme roles are decorative borders.

``ui.settings_borderless`` (default off) removes the Settings dialog's decorative borders by projecting every
decorative border role of the active theme to transparent, exactly like the surface-opacity adjustment projects
fills. It is one stored setting and applies on top of any theme; a theme may also hide its own borders
(``border.shown``, ui/appearance_roles.py), and either is enough. Focus indication, colour-swatch frames and the
connector rails (a derived role of their own) are not decoration and stay.
The cached flags are process rendering projections, not persistence.
"""
from __future__ import annotations

from collections.abc import Mapping

SETTINGS_BORDERLESS_KEY = "ui.settings_borderless"

_settings_borderless = False
_theme_borderless = False


def resolve_settings_borderless(ui_config: Mapping | object) -> bool:
    """Whether Borderless Settings is latched (missing or malformed: not latched)."""
    return isinstance(ui_config, Mapping) and ui_config.get("settings_borderless") is True


def settings_borderless() -> bool:
    """Whether the Settings window draws no decorative borders: the user's switch, or the active theme's choice."""
    return _settings_borderless or _theme_borderless


def stored_settings_borderless() -> bool:
    """The user's switch alone."""
    return _settings_borderless


def project_theme_borderless(value: bool) -> None:
    """The active Settings theme hides its own borders; set only where that theme is activated."""
    global _theme_borderless
    _theme_borderless = value is True


def project_settings_borderless(value: object) -> bool:
    """Cache one admitted persisted value at an existing Settings application edge."""
    global _settings_borderless
    admitted = value is True
    if admitted == _settings_borderless:
        return False
    _settings_borderless = admitted
    return True


# A surface that lost its border (and is not already a pill) is rounder by this factor. It is the ONE source of the
# borderless corner, in Settings and on the fullscreen overlays' cards (Now Playing, the preset name): every renderer
# that has such a corner asks ``borderless_corner_radius`` for it (Settings through ``settings_corner_radius``),
# whether it is a style sheet, a painted outline or a shadow cast, so they always agree and the bordered state is
# untouched. The ordinary widget cards and the Visualizer's own frame keep their corner.
BORDERLESS_RADIUS_SCALE = 2.0


def borderless_corner_radius(radius: float, borderless: bool, cap: float | None = None) -> float:
    """``radius`` unchanged for a surface that draws its border, ``BORDERLESS_RADIUS_SCALE`` times rounder for one
    that does not. ``cap`` is the most the surface can show (half its least height): a style sheet cannot clamp a
    radius itself (one beyond half the height draws a square corner), so a surface whose height is known passes it.
    Never cuts a bordered radius."""
    if not borderless:
        return radius
    rounder = radius * BORDERLESS_RADIUS_SCALE
    return rounder if cap is None else max(radius, min(rounder, cap))


def settings_corner_radius(radius: float, cap: float | None = None) -> float:
    """``radius`` as the Settings window draws it now (``borderless_corner_radius`` under Borderless Settings)."""
    return borderless_corner_radius(radius, settings_borderless(), cap)


def settings_borderless_only_corner_px(radius: float) -> str:
    """A corner only the borderless look has: square (``0px``) while bordered, ``radius`` once the border is gone.
    For surfaces that are square today (list rows), so there is no bordered radius to scale."""
    return f"{radius:g}px" if settings_borderless() else "0px"


def settings_corner_px(radius: float, cap: float | None = None) -> str:
    """``settings_corner_radius`` spelled for a style sheet (``8px``)."""
    return f"{settings_corner_radius(radius, cap):g}px"


def is_decorative_border_role(token: str) -> bool:
    """A theme colour role that draws a decorative edge (not focus feedback, not swatch content)."""
    if "border" not in token and "outline" not in token:
        return False
    return not (token.endswith("focus_border") or token == "swatch.border")
