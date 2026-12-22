"""Borders: the user's stored choice over the theme's, and which theme roles are decorative borders.

A theme says whether its surfaces draw their borders (``border.shown``, ui/appearance_roles.py), once for the Settings
window and once for the widgets. The user has one choice for each, ``ui.settings_borders`` and
``widgets.global.borders``: ``theme`` (the default) leaves it to the theme, ``bordered`` and ``borderless`` say it
themselves and win. ``borders_hidden`` is that rule, the one place it is written; every reader asks it.

Without borders the Settings window's decorative border roles are projected to transparent, exactly like the
surface-opacity adjustment projects fills. Focus indication, colour-swatch frames and the connector rails (a derived
role of their own) are not decoration and stay. The cached choice and the theme's part are process rendering
projections, not persistence.
"""
from __future__ import annotations

from collections.abc import Mapping

SETTINGS_BORDERS_KEY = "ui.settings_borders"
WIDGETS_BORDERS_KEY = "widgets.global.borders"

THEME_BORDERS = "theme"
BORDERED = "bordered"
BORDERLESS = "borderless"
BORDER_CHOICES = (THEME_BORDERS, BORDERED, BORDERLESS)

_settings_choice = THEME_BORDERS
_theme_shows_borders = True


def admit_border_choice(value: object) -> str:
    """One of ``BORDER_CHOICES``; anything else leaves it to the theme."""
    return value if isinstance(value, str) and value in BORDER_CHOICES else THEME_BORDERS


def settings_border_choice(ui_config: Mapping | object) -> str:
    """The user's choice for the Settings window in one ``ui`` section."""
    return admit_border_choice(ui_config.get("settings_borders") if isinstance(ui_config, Mapping) else None)


def widgets_border_choice(widgets_config: Mapping | object) -> str:
    """The user's choice for the widgets in one ``widgets`` map."""
    values = widgets_config.get("global") if isinstance(widgets_config, Mapping) else None
    return admit_border_choice(values.get("borders") if isinstance(values, Mapping) else None)


def borders_hidden(choice: str, theme_shows: bool) -> bool:
    """Whether surfaces draw no borders: what the user said, else what the theme says."""
    return choice == BORDERLESS or (choice != BORDERED and not theme_shows)


def settings_borderless() -> bool:
    """Whether the Settings window draws no decorative borders now."""
    return borders_hidden(_settings_choice, _theme_shows_borders)


def stored_settings_border_choice() -> str:
    """The user's own choice, without the theme's."""
    return _settings_choice


def project_theme_borders(shown: bool) -> None:
    """Whether the active Settings theme shows its borders; set only where that theme is activated."""
    global _theme_shows_borders
    _theme_shows_borders = shown is not False


def project_settings_border_choice(value: object) -> bool:
    """Cache one admitted persisted choice at an existing Settings application edge."""
    global _settings_choice
    admitted = admit_border_choice(value)
    if admitted == _settings_choice:
        return False
    _settings_choice = admitted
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
    """``radius`` as the Settings window draws it now (``borderless_corner_radius`` while Settings draws no borders)."""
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
