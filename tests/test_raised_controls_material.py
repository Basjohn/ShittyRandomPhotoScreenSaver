"""Buttons, tabs, folding heads and a chosen segment carry the theme's material in their own fill (operator, 28 Dec: "a
dense readable one"), and no gloss ("makes them look cheap"). Their words lose nothing by it, in any shipped theme."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from ui.settings_theme_qss import RAISED, raised_stops, render_qss_raised, render_qss_rgba255
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.theme_semantics import relative_luminance

ROOT = Path(__file__).resolve().parents[1]
FILLS = tuple(role for role in DEFAULT_DARK_SETTINGS_THEME.colors if role.endswith("surface") and role.startswith((
    "control.button.", "control.mode.", "control.setup_action.", "navigation.tab.", "navigation.subtab.", "bucket.")))


def _themes():
    from tools.shipped_themes import shipped_themes
    return [entry.theme for entry in shipped_themes(ROOT / "themes")]


def _at(stops, place):
    for (a, first), (b, second) in zip(stops, stops[1:]):
        if a <= place <= b:
            share = (place - a) / (b - a)
            return Rgba(*(round(x + (y - x) * share) for x, y in zip(first.as_tuple(), second.as_tuple())))
    return stops[0][1]


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_it_has_no_light_and_costs_the_words_nothing(theme):
    for role in FILLS:
        fill = theme.color(role)
        stops = raised_stops(theme.backdrop.mode, fill)
        if theme.backdrop.mode == "off":
            assert stops == ((0.0, fill),)
            continue
        assert stops[0][1] == fill and relative_luminance(_solid(stops[-1][1])) <= relative_luminance(_solid(fill)), role
        if .2126 * fill.r + .7152 * fill.g + .0722 * fill.b > 128:              # dark words: nothing deeper behind them
            assert all(_at(stops, place) == fill for place in (.3, .5, .7)), role


def _solid(color):
    return Rgba(*color.as_tuple()[:3])


def test_it_grows_deeper_toward_the_foot_and_a_flat_theme_stays_flat():
    grey = Rgba(90, 90, 90, 200)
    for mode, depth in RAISED.items():
        text, stops = render_qss_raised(mode, grey), raised_stops(mode, grey)
        if not depth:
            assert text == render_qss_rgba255(grey)
            continue
        assert text.startswith("qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 ")
        assert stops[-1][1].r < grey.r and stops[-1][1].a >= grey.a


def test_a_chosen_segment_is_drawn_with_it(qt_app):
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.widgets.segmented_choice import SegmentedChoice

    if not RAISED[get_active_settings_theme().backdrop.mode]:
        pytest.skip("the active theme has no material")
    choice = SegmentedChoice([("One", "one"), ("Two", "two")])
    try:
        choice.resize(400, 34)
        image = QImage(choice.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        choice.render(image)
        light = [image.pixelColor(x, y).lightness() for x, y in ((40, 6), (40, 30))]
        assert light[0] > light[1]
    finally:
        choice.deleteLater()


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_slider_stands_out_from_its_panel_and_more_than_one_that_is_off(theme):
    from ui.settings_surface_composition import (
        _SUBSECTION, SLIDER_FILL_FLOOR, SLIDER_HANDLE_EDGES, SLIDER_HANDLE_FLOOR, SWITCHED_OFF_FRAMES, _surface)
    from ui.theme_semantics import composite_over, contrast_ratio

    surfaces = [_surface(theme.material_tint(), {role: theme.color(role) for role in _SUBSECTION}, _SUBSECTION, desktop)
                for desktop in (0, 255)]

    def stands(color):
        return min(contrast_ratio(composite_over(color, surface), surface) for surface in surfaces)

    assert SLIDER_FILL_FLOOR > SWITCHED_OFF_FRAMES[0][1]
    assert max(stands(stop.color) for stop in theme.gradient("slider.fill.surface").stops) >= SLIDER_FILL_FLOOR - .02
    assert all(stands(theme.color(role)) >= SLIDER_HANDLE_FLOOR - .02 for role in SLIDER_HANDLE_EDGES)
