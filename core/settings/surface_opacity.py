"""Shared admission and semantic surface-density mapping; never whole-item opacity.

Zero preserves the authored/calibrated recipe. Negative adjustment removes that
fraction of density; positive adjustment fills that fraction of transparency.
The cached Settings adjustments (the user's and the active theme's) are process rendering projections, not
persistence.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

_settings_adjustment = 0.0
_theme_adjustment = 0.0


def admit_opacity_adjust(value: object) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return max(-1.0, min(1.0, number)) if isfinite(number) else 0.0


def adjusted_surface_density(density: float, adjustment: object) -> float:
    density = max(0.0, min(1.0, float(density)))
    amount = admit_opacity_adjust(adjustment)
    return density * (1.0 + amount) if amount < 0.0 else density + (1.0 - density) * amount


def resolve_opacity_adjust(widgets: Mapping | None, target: str) -> float:
    if target not in ("settings", "widget", "header_surface", "media_controls", "border_surface"):
        raise ValueError(f"Unknown surface-opacity target: {target}")
    values = widgets.get("global", {}) if isinstance(widgets, Mapping) else {}
    return admit_opacity_adjust(values.get(f"{target}_opacity_adjust")) if isinstance(values, Mapping) else 0.0


# The Widget surface's theme-authored base: the density operators found legible on every theme
# (checked at this value). The stored Widget Opacity is an offset from it; 0 draws the base.
# The legibility guard solves from the effective adjustment like any other, it never lifts back.
# It is the default of the Appearance Theme's ``card.opacity`` role (ui/appearance_roles.py).
WIDGET_OPACITY_BASE = -0.35
# The same for a light theme (dark text on pale cards). A dark card stays itself when a dark wallpaper shows through; a
# pale one that thin turns mid-grey over it, and muddy over a warm one, and takes the contrast of its text with it.
WIDGET_OPACITY_BASE_LIGHT = 0.5


def effective_opacity_adjust(widgets: Mapping | None, target: str, authored: float | None = None) -> float:
    """The adjustment the surfaces draw: the stored offset plus the theme's ``authored`` one (None: the base)."""
    if authored is None:
        authored = WIDGET_OPACITY_BASE if target == "widget" else 0.0
    return admit_opacity_adjust(resolve_opacity_adjust(widgets, target) + authored)


def settings_opacity_adjust() -> float:
    """What the Settings window draws: the user's stored offset plus the active theme's."""
    return admit_opacity_adjust(_settings_adjustment + _theme_adjustment)


def stored_settings_opacity_adjust() -> float:
    """The user's stored offset alone."""
    return _settings_adjustment


def project_theme_opacity_adjust(value: object) -> None:
    """The active Settings theme's own offset (``window.opacity``); set only where that theme is activated."""
    global _theme_adjustment
    _theme_adjustment = admit_opacity_adjust(value)


def project_settings_opacity_adjust(value: object) -> bool:
    """Cache one admitted persisted value at an existing Settings application edge."""
    global _settings_adjustment
    admitted = admit_opacity_adjust(value)
    if admitted == _settings_adjustment:
        return False
    _settings_adjustment = admitted
    return True


# Per-material calibration of combined surface density (Smoked applies to dark surfaces only).
# Runtime cards bound their dark-ink legibility panel with the same calibration
# (rendering/quick/qml/SurfaceContrast.js keeps an equal table; tests check the two).
SETTINGS_DENSITY_BASELINE: dict[str, float] = {"acrylic": -.10, "frosted": -.20, "mica": -.20,
                                               "glass": .10, "smoked": -.10}


# A pale material (a light theme's) keeps more of its density: thinned like a dark one, a dark desktop behind it turns
# the whole window mid-grey and takes the theme's colour with it (operator, 22 Dec).
LIGHT_DENSITY_BASELINE: dict[str, float] = {"frosted": -.10, "mica": -.10}


def settings_surface_density(mode: str, density: float, *, dark_surface: bool = True, light_material: bool = False,
                             adjustment: float | None = None) -> float:
    """Calibrate combined density; callers decide the actual composition boundary."""
    baseline = 0.0 if mode == "smoked" and not dark_surface else SETTINGS_DENSITY_BASELINE.get(mode, 0.0)
    if light_material:
        baseline = LIGHT_DENSITY_BASELINE.get(mode, baseline)
    calibrated = adjusted_surface_density(density, baseline)
    return adjusted_surface_density(calibrated, settings_opacity_adjust() if adjustment is None else adjustment)


def settings_surface_alpha(mode: str, alpha: int, *, dark_surface: bool = True) -> int:
    """Map one independent fill; alpha-zero structural surfaces remain absent."""
    return 0 if alpha == 0 else round(255.0 * settings_surface_density(mode, alpha / 255.0,
                                                                    dark_surface=dark_surface))


def is_surface_role(token: str) -> bool:
    """Semantic fills only; typography, edges, shadows and slider ink are independent."""
    return (token == "window.dialog_glass" or token.endswith(".surface")
            or token.endswith("_surface")) and not token.startswith(("text.", "slider."))
