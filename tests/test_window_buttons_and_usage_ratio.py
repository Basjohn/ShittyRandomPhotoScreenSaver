"""The window's buttons are seen over any desktop, and Usage Ratio's figures are read on and off, in every shipped theme.

White strokes on clear glass vanished over a bright wallpaper, and a switched-off Usage Ratio stood in the theme's accent
with words of 2.2 to 1 on it. No colour is named: every expectation derives from the theme.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ui.settings_surface_composition import (
    PLATE_STATE_STEP, RATIO_OFF_STEP, TITLEBAR_STROKE_FLOOR, _CONTENT, _SHELL, _surface,
)
from ui.settings_theme import _build_custom_styles
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.theme_semantics import composite_over, contrast_ratio

ROOT = Path(__file__).resolve().parents[1]
ROUNDING = .05                                  # of 8-bit channels


def _themes():
    from tools.shipped_themes import shipped_themes
    return [DEFAULT_DARK_SETTINGS_THEME, *(entry.theme for entry in shipped_themes(ROOT / "themes"))]


def _worst(theme, stack, ink, *fills):
    """``ink`` on ``fills`` on the window's glass, over the worse of a black and a white desktop."""
    ratios = []
    for desktop in (0, 255):
        surface = _surface(theme.material_tint(), {name: theme.color(name) for name in stack}, stack, desktop)
        for fill in fills:
            surface = composite_over(fill, surface)
        ratios.append(contrast_ratio(composite_over(ink, surface), surface))
    return min(ratios)


def _bare(theme) -> float:
    return _worst(theme, _SHELL, theme.color("window.titlebar.text"), theme.color("window.titlebar.button.surface"))


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_the_windows_buttons_are_seen_over_any_desktop(theme):
    look = {part: theme.derived_color(f"titlebar.button.{part}")
            for part in ("surface", "border", "text", "hover", "hover_text", "pressed", "pressed_text", "close_hover",
                         "close_hover_text")}
    assert _worst(theme, _SHELL, look["text"], look["surface"]) >= TITLEBAR_STROKE_FLOOR - ROUNDING
    if _bare(theme) >= TITLEBAR_STROKE_FLOOR:           # nothing is wrong there: the theme's own, and no edge
        own = {"surface": "button.surface", "text": "text", "hover": "button.hover", "pressed": "button.pressed",
               "close_hover": "close.hover"}
        assert {part: look[part] for part in own} == {
            part: theme.color(f"window.titlebar.{role}") for part, role in own.items()}
        assert look["border"].a == 0
        return
    assert (look["surface"], look["border"], look["text"]) == tuple(
        theme.color(f"control.mode.{part}") for part in ("surface", "border", "text"))
    for state in ("hover", "pressed", "close_hover"):
        fill = look[state]
        assert _worst(theme, _SHELL, look[f"{state}_text"], fill) >= TITLEBAR_STROKE_FLOOR - ROUNDING, state
        assert _worst(theme, _SHELL, Rgba(fill.r, fill.g, fill.b), look["surface"]) >= PLATE_STATE_STEP - ROUNDING, state


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_keyboard_focus_is_seen_on_the_windows_buttons_and_nothing_moves(qt_app, theme):
    """On the drawn buttons: an edge on all four sides that stands out over any desktop, and the same strokes inside it."""
    from PySide6.QtCore import Qt
    from ui.settings_dialog import CustomTitleBar

    edge = theme.derived_color("titlebar.button.focus")
    assert _worst(theme, _SHELL, edge, theme.derived_color("titlebar.button.surface")) >= TITLEBAR_STROKE_FLOOR - ROUNDING
    # ``:focus`` needs the active window; the same rules are drawn here by a property, on a bar that is never shown.
    sheet = _build_custom_styles(theme)
    assert "#titleBarButton:focus, #titleBarCloseButton:focus {" in sheet
    bar = CustomTitleBar()
    try:
        shots = []
        for style in (sheet, sheet.replace(":focus", "")):
            bar.setStyleSheet(style)
            bar.resize(600, 40)
            shots.append([])
            for button in (bar.minimize_btn, bar.maximize_btn, bar.close_btn):
                assert not button.focusPolicy() & Qt.FocusPolicy.ClickFocus        # a click leaves no edge behind
                image = button.grab().toImage()
                shots[-1].append((button.geometry(), image))
        for (place, resting), (focused_place, focused) in zip(*shots):
            assert place == focused_place
            wide, high = resting.width(), resting.height()
            for depth in ([(wide // 2, d) for d in range(3)], [(wide // 2, high - 1 - d) for d in range(3)],
                          [(d, high // 2) for d in range(3)], [(wide - 1 - d, high // 2) for d in range(3)]):
                # Two pixels deep at least, also where the plate rests in an edge of nearly that colour.
                seen = [contrast_ratio(*(Rgba(*image.pixelColor(*at).getRgb()[:3]) for image in (focused, resting)))
                        for at in depth]
                bare = [image.pixelColor(*at).alpha() != focused.pixelColor(*at).alpha() for at in depth for image in (resting,)]
                assert sum(ratio >= PLATE_STATE_STEP or fresh for ratio, fresh in zip(seen, bare)) >= 2
            inside = range(8, wide - 8), range(5, high - 5)
            assert all(focused.pixel(x, y) == resting.pixel(x, y) for x in inside[0] for y in inside[1])
            assert len({resting.pixel(x, y) for x in inside[0] for y in inside[1]}) > 1        # the strokes are in there
    finally:
        bar.deleteLater()


def test_settings_opens_with_no_window_button_in_focus(qt_app, settings_manager):
    from PySide6.QtCore import QCoreApplication
    from ui.settings_dialog import SettingsDialog

    settings_manager.set("sources.folders", ["C:/Wallpapers"])
    dialog = SettingsDialog(settings_manager)
    try:
        dialog.show()
        dialog.activateWindow()
        QCoreApplication.processEvents()
        bar = dialog.title_bar
        assert dialog.focusWidget() not in (bar.minimize_btn, bar.maximize_btn, bar.close_btn)
    finally:
        dialog.close()
        dialog.deleteLater()


def test_both_kinds_of_theme_are_shipped_and_only_one_draws_an_edge():
    bare, plated = [], []
    for theme in _themes():
        (plated if _bare(theme) < TITLEBAR_STROKE_FLOOR else bare).append(theme)
    assert bare and plated
    for themes, edge in ((bare, False), (plated, True)):
        for theme in themes:
            rule = _build_custom_styles(theme).split("#titleBarButton, #titleBarCloseButton {")[1].split("}")[0]
            assert ("border: none" not in rule) is edge


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_usage_ratios_figures_are_read_on_and_off_and_off_looks_off(theme):
    on, off = theme.color("sources.ratio.surface"), theme.derived_color("sources.ratio.off_surface")
    words = _worst(theme, _CONTENT, theme.derived_color("sources.ratio.text"), on)
    quiet = _worst(theme, _CONTENT, theme.derived_color("sources.ratio.off_text"), off)
    assert words >= 4.5 - ROUNDING and quiet >= 4.5 - ROUNDING
    assert quiet < words
    solid = [Rgba(color.r, color.g, color.b) for color in (off, on, theme.derived_color("sources.ratio.off_border"))]
    assert contrast_ratio(solid[0], solid[1]) <= RATIO_OFF_STEP + ROUNDING          # no accent slab
    assert contrast_ratio(solid[2], solid[0]) < 2.0                                 # and no bright edge


def test_the_page_draws_them_and_says_why_it_is_off(qt_app, settings_manager):
    from sources.rss.pools import WallpaperPoolSelection, write_pool_selection
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.settings_theme_qss import render_qss_color
    from ui.tabs.sources_tab import SourcesTab

    write_pool_selection(settings_manager, WallpaperPoolSelection(False, (), "latest"))
    settings_manager.set("sources.rss_feeds", ["https://example.test/feed.xml"])
    tab = SourcesTab(settings_manager)
    theme = get_active_settings_theme()
    try:
        for folders in (["C:/Wallpapers"], [], ["C:/Wallpapers"]):
            settings_manager.set("sources.folders", folders)
            tab._load_sources()
            ink = render_qss_color(theme.derived_color("sources.ratio.text" if folders else "sources.ratio.off_text"))
            for figure in (tab.local_ratio_label, tab.rss_ratio_label):
                assert f"color: {ink};" in figure.styleSheet()
            fill = render_qss_color(
                theme.color("sources.ratio.surface") if folders else theme.derived_color("sources.ratio.off_surface"))
            assert fill in tab.ratio_frame.styleSheet()
            assert tab.ratio_slider.isEnabled() is bool(folders)
            assert tab.ratio_reason.isHidden() is bool(folders)
    finally:
        tab.deleteLater()
