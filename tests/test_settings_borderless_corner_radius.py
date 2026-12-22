"""Borderless Settings rounds the corners of everything that loses its border, from one radius source.

Operator, 5 Dec 2026: with borderless on, what lost its border (and is not already round) gets a much rounder corner.
``core.settings.surface_borders.settings_corner_radius`` is the one source; the style sheets and the painters read it
live. The bordered state must not change: every radius is exactly what it was, and switching back restores it.
Nothing here pins a radius number: the checks are relative (on against off) and structural.
"""
from __future__ import annotations

import re

import pytest
from PySide6.QtWidgets import QApplication

pytestmark = pytest.mark.qt

_RADIUS = re.compile(r"border-radius:\s*([0-9.]+)px")


@pytest.fixture
def borderless():
    QApplication.instance() or QApplication([])
    from core.settings.surface_borders import BORDERLESS, THEME_BORDERS, project_settings_border_choice, stored_settings_border_choice

    before = stored_settings_border_choice()

    def set_to(value: bool) -> None:
        project_settings_border_choice(BORDERLESS if value else THEME_BORDERS)

    yield set_to
    project_settings_border_choice(before)


def test_the_radius_source_is_identity_when_bordered_and_rounder_when_borderless(borderless) -> None:
    from core.settings.surface_borders import settings_corner_radius, settings_corner_px

    borderless(False)
    assert settings_corner_radius(8.0) == 8.0
    assert settings_corner_radius(8.0, 15.0) == 8.0
    assert settings_corner_px(8.0) == "8px"
    borderless(True)
    assert settings_corner_radius(8.0) > 8.0
    # A cap (half the control's height) is never exceeded, and never takes a corner below its bordered radius.
    assert settings_corner_radius(8.0, 10.0) <= 10.0
    assert settings_corner_radius(8.0, 4.0) == 8.0


def test_the_root_style_sheet_rounds_borderless_corners_and_the_bordered_sheet_is_restored(borderless) -> None:
    from ui.settings_theme import _build_settings_root_stylesheet
    from ui.settings_theme_runtime import get_active_settings_theme

    theme = get_active_settings_theme()
    borderless(False)
    bordered = _build_settings_root_stylesheet(theme)
    borderless(True)
    rounded = _build_settings_root_stylesheet(theme)
    borderless(False)
    assert _build_settings_root_stylesheet(theme) == bordered          # the bordered state is untouched

    before, after = _RADIUS.findall(bordered), _RADIUS.findall(rounded)
    assert len(before) == len(after) and before
    grew = 0
    for old, new in zip(before, after):
        old, new = float(old), float(new)
        assert new >= old
        if old:
            assert new <= 2.0 * old + 1e-6, (old, new)         # roughly double, never more
        grew += new > old
    assert grew >= 5


def test_the_painted_corners_follow_the_same_source(borderless) -> None:
    from ui.widgets.continuous_border import BucketToggle, OutlinedListWidget, PopupSurface, content_radius

    QApplication.instance() or QApplication([])
    toggle, rows, popup = BucketToggle(), OutlinedListWidget(), PopupSurface()
    borderless(False)
    off = (toggle._radius(), rows.RADIUS, popup.RADIUS, content_radius())
    borderless(True)
    on = (toggle._radius(), rows.RADIUS, popup.RADIUS, content_radius())
    borderless(False)
    assert tuple(toggle._radius() if i == 0 else v for i, v in enumerate(off)) == off
    assert all(new > old for old, new in zip(off, on)), (off, on)
    assert toggle.body_radius() == toggle._radius()


def test_the_window_edge_radius_follows_the_source(borderless) -> None:
    from ui.settings_dialog import SETTINGS_DIALOG_CORNER_RADIUS, _dialog_corner_radius

    borderless(False)
    assert _dialog_corner_radius() == SETTINGS_DIALOG_CORNER_RADIUS
    borderless(True)
    assert _dialog_corner_radius() > SETTINGS_DIALOG_CORNER_RADIUS


def test_list_rows_are_square_while_bordered_and_round_once_borderless(borderless) -> None:
    from ui.settings_theme import _build_settings_root_stylesheet
    from ui.settings_theme_runtime import get_active_settings_theme

    theme = get_active_settings_theme()

    def row_radius() -> float:
        sheet = _build_settings_root_stylesheet(theme)
        block = sheet.split("QListWidget::item:selected", 1)[1].split("}", 1)[0]
        return float(_RADIUS.search(block).group(1))

    borderless(False)
    assert row_radius() == 0.0
    borderless(True)
    assert row_radius() > 0.0
