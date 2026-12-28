"""Every button, tab, folding heading and segment of Settings shows its part of one sheet of the theme's material that
lies across its page (operator, 28 Dec: "a dense readable one"; a light of its own on each: "makes them look cheap";
the plain fill: "lacking material entirely"). In every shipped theme their words stay readable on it."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QAbstractButton, QCheckBox, QRadioButton, QWidget

from ui.settings_surface_composition import _CONTENT, _SIDEBAR, _SUBSECTION, _surface
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import composite_over, contrast_ratio
from ui.widgets import material_relief
from ui.widgets.material_relief import RAISED, RaisedButton, sheet_shares

ROOT = Path(__file__).resolve().parents[1]
#: (fill, words, what lies under it)
WORDS = (("control.button.surface", "control.button.text", _SUBSECTION),
         ("control.setup_action.surface", "control.setup_action.text", _SUBSECTION),
         ("control.mode.surface", "control.mode.text", _SUBSECTION),
         ("control.mode.checked_surface", "", _SUBSECTION),
         ("about.link.surface", "about.link.text", _SUBSECTION),
         ("navigation.tab.surface", "navigation.tab.text", _SIDEBAR),
         ("navigation.tab.selected_surface", "navigation.tab.selected_text", _SIDEBAR),
         ("navigation.subtab.surface", "navigation.subtab.text", _CONTENT),
         ("navigation.subtab.selected_surface", "navigation.subtab.text", _CONTENT),
         ("bucket.closed.surface", "bucket.closed.text", _SUBSECTION),
         ("bucket.open.surface", "bucket.open.text", _SUBSECTION))


def _themes():
    from tools.shipped_themes import shipped_themes
    return [entry.theme for entry in shipped_themes(ROOT / "themes")]


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_the_words_stay_readable_on_it(theme):
    raised = RAISED.get(theme.backdrop.mode)
    if raised is None:
        return                                              # a flat theme has none
    colors = {role: theme.color(role) for stack in (_SUBSECTION, _SIDEBAR, _CONTENT) for role in stack}

    def reads(fill, ink, stack, lay):
        worst = 99.0
        for desktop in (0, 255):
            ground = composite_over(fill, _surface(theme.material_tint(), colors, stack, desktop))
            ground = composite_over(lay, ground)
            worst = min(worst, contrast_ratio(composite_over(ink, ground), ground))
        return worst

    for role, words, stack in WORDS:
        fill, ink = theme.color(role), theme.color(words) if words else theme.mode_state_ink("checked")
        light, deep = sheet_shares(raised, QColor(*fill.as_tuple()))
        plain = reads(fill, ink, stack, Rgba(0, 0, 0, 0))
        for lay in (Rgba(255, 255, 255, round(255 * light)), Rgba(0, 0, 0, round(255 * deep))):
            assert reads(fill, ink, stack, lay) >= min(.97 * plain, 4.4), role


@pytest.fixture
def glass(monkeypatch):
    """The active theme with a material."""
    from dataclasses import replace

    from ui.settings_theme_runtime import get_active_settings_theme
    theme = get_active_settings_theme()
    theme = replace(theme, backdrop=replace(theme.backdrop, mode="glass"))
    monkeypatch.setattr(material_relief, "get_active_settings_theme", lambda: theme)


def _laid(owner: QWidget, fill: QColor = QColor(40, 40, 40)) -> QImage:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter
    image = QImage(owner.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    material_relief.lay_raised(painter, owner, QRectF(owner.rect()), 6.0, fill)
    painter.end()
    return image


def test_two_buttons_show_two_parts_of_one_sheet_which_scrolls_with_them(qt_app, glass):
    from PySide6.QtWidgets import QScrollArea

    scroll, page = QScrollArea(), QWidget()
    first, second = QWidget(page), QWidget(page)
    page.resize(900, 2000), first.setGeometry(20, 20, 200, 32), second.setGeometry(228, 20, 200, 32)
    scroll.setWidget(page)
    scroll.resize(920, 300)
    try:
        before = _laid(first)
        assert before != _laid(second) and before != _laid(first, QColor(120, 120, 120))
        scroll.verticalScrollBar().setValue(120)
        assert material_relief._page_place(first) == QPointF(20, 20) and _laid(first) == before
        # Where the second begins, the first one's sheet goes on: a wider first button shows it.
        first.resize(408, 32)
        row, wide = _laid(second), _laid(first)
        assert all(abs(row.pixelColor(x, 16).alpha() - wide.pixelColor(208 + x, 16).alpha()) <= 1 for x in range(20, 180))
    finally:
        scroll.deleteLater()


def test_every_button_of_every_page_has_it(qt_app, tmp_path, glass, monkeypatch):
    from core.settings.settings_manager import SettingsManager
    from ui import settings_dialog as module
    from ui.widgets import continuous_border, segmented_choice, shader_strip, two_line_button
    from ui.styled_popup import _ColorPickerDialog
    from ui.widgets.toggle_switch import ToggleSwitch
    from ui.widgets.window_button import WindowButton

    laid, real = set(), material_relief.lay_raised

    def spy(painter, owner, rect, *rest):
        if rect.width() > .8 * owner.width():               # all of it, not only the chosen part of a row
            laid.add(owner)
        real(painter, owner, rect, *rest)

    for holder in (material_relief, module, continuous_border, segmented_choice, shader_strip, two_line_button):
        monkeypatch.setattr(holder, "lay_raised", spy)
    dialog = module.SettingsDialog(SettingsManager(application="raised", storage_base_dir=tmp_path))
    dialog.resize(1300, 780)
    picker = _ColorPickerDialog(QColor(200, 40, 40), None, "One", False)

    def plain(window):
        window.grab(), window.grab()
        return [(type(control).__name__, control.toolTip()) for control in window.findChildren(QWidget)
                if isinstance(control, (QAbstractButton, segmented_choice.SegmentedChoice)) and control.isVisibleTo(window)
                and control.isEnabled() and control.width() > 6 and control not in laid
                and not isinstance(control, (QCheckBox, QRadioButton, ToggleSwitch, WindowButton))]

    try:
        for key, view in (("sources", None), ("display", None), ("widgets", {"subtab_id": "setup"}),
                          ("widgets", {"subtab_id": "defaults"}), ("visualizers", None), ("scene3d", None), ("themes", None),
                          ("about", None)):
            dialog._switch_tab(dialog._tab_index_for_key(key))
            if view is not None:
                dialog._tab_widgets[key].restore_view_state(view)
                for heading in dialog._tab_widgets[key].findChildren(continuous_border.BucketToggle):
                    if heading.isVisibleTo(dialog):
                        heading.setChecked(True)
            assert not plain(dialog), (key, view)
        assert not plain(picker)
    finally:
        dialog.deleteLater()
        picker.deleteLater()


def test_what_is_switched_off_is_plain(qt_app, glass):
    button = RaisedButton("Enable All", "control.setup_action", (8.0, 15.0))
    button.resize(80, 32)
    nothing = QImage(button.size(), QImage.Format.Format_ARGB32_Premultiplied)
    nothing.fill(Qt.GlobalColor.transparent)
    assert _laid(button) != nothing
    button.setEnabled(False)
    assert _laid(button) == nothing
    button.deleteLater()


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_slider_stands_out_from_its_panel_and_more_than_one_that_is_off(theme):
    from ui.settings_surface_composition import (
        _SUBSECTION, SLIDER_FILL_FLOOR, SLIDER_HANDLE_EDGES, SLIDER_HANDLE_FLOOR, SWITCHED_OFF_FRAMES, _surface,
        project_settings_composition)
    from ui.theme_semantics import composite_over, contrast_ratio

    surfaces = [_surface(theme.material_tint(), {role: theme.color(role) for role in _SUBSECTION}, _SUBSECTION, desktop)
                for desktop in (0, 255)]

    def stands(color):
        return min(contrast_ratio(composite_over(color, surface), surface) for surface in surfaces)

    assert SLIDER_FILL_FLOOR > SWITCHED_OFF_FRAMES[0][1]
    assert max(stands(stop.color) for stop in theme.gradient("slider.fill.surface").stops) >= SLIDER_FILL_FLOOR - .02
    assert all(stands(theme.color(role)) >= SLIDER_HANDLE_FLOOR - .02 for role in SLIDER_HANDLE_EDGES)
    # Without edges the handle's own fill is what is seen.
    colors, _native = project_settings_composition(theme, 0.0, borderless=True)
    for role in SLIDER_HANDLE_EDGES:
        fill = role.replace("border", "surface")
        drawn = colors.get(f"@{fill}") or [stop.color for stop in theme.gradients[fill].stops]
        assert colors[role].a == 0 and max(map(stands, drawn)) >= SLIDER_HANDLE_FLOOR - .02, role
