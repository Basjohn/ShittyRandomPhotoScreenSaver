"""Themes -> Style Overrides on the real SettingsDialog: every control writes its own key and nothing beside it, is one
Undo step, and follows the store; the Widgets page keeps what was chosen there.

Test-owned profile; values come from the controls' own items and ranges, never from a theme or a default. The dialog is
never shown.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QStyle, QStyleOptionSlider

from core.settings.session_changes import ABSENT
from core.settings.stored_values import thaw
from core.settings.surface_borders import BORDERLESS, WIDGETS_BORDERS_KEY, widgets_border_choice
from tests.test_settings_session_l2d_revert import rig  # noqa: F401 (the ``dialog`` fixture's module needs it)
from tests.test_settings_undo_store_steps import _open_tab, _saved, dialog, drawings  # noqa: F401
from ui.settings_undo import settings_undo_for
from ui.styled_popup import StyledPopup

pytestmark = pytest.mark.qt

MATERIALS = ("surface_material", "border_surface_mode", "header_surface_mode", "media_controls_surface_mode")
OPACITIES = ("widget", "border_surface", "header_surface", "media_controls", "settings")


def _settle():
    for _ in range(3):
        QCoreApplication.processEvents()


def _page(owner_dialog):
    tab = _open_tab(owner_dialog, "themes")
    tab.restore_view_state({"section": "overrides"})
    _settle()
    return tab.style_overrides


def _global(manager):
    return thaw(manager.get("widgets"))["global"]


def _another(combo):
    combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
    return combo.currentData()


def _another_width(spin):
    spin.setValue(spin.value() + 1 if spin.value() < spin.maximum() else spin.value() - 1)
    return spin.value()


def _drag(slider, towards):
    """A drag as a hand makes it: the handle taken, moved over several places, let go. ``towards``: -1 or 1."""
    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    at = slider.style().subControlRect(
        QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, slider).center()
    QTest.mousePress(slider, Qt.MouseButton.LeftButton, pos=at)
    for step in (12, 24, 36):
        QTest.mouseMove(slider, at + QPoint(towards * step, 0))
    QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=at + QPoint(towards * 36, 0))


def _changed(before, after):
    return {key for key in before.keys() | after.keys() if before.get(key, ABSENT) != after.get(key, ABSENT)}


@pytest.mark.parametrize("key", MATERIALS)
def test_a_surface_choice_writes_its_key_alone_and_is_one_step(dialog, key):
    owner_dialog, manager = dialog
    page = _page(owner_dialog)
    owner, before, saved = settings_undo_for(page), _global(manager), _saved(manager)
    combo = page.materials[key]
    shown = combo.currentIndex()
    chosen = _another(combo)
    assert _changed(before, _global(manager)) == {key} and _global(manager)[key] == chosen
    assert owner.undo() and _saved(manager) == saved and combo.currentIndex() == shown and not owner.can_undo
    assert owner.redo() and _global(manager)[key] == chosen and combo.currentData() == chosen


def test_the_border_width_writes_its_key_alone_and_is_one_step(dialog):
    owner_dialog, manager = dialog
    page = _page(owner_dialog)
    owner, before, saved = settings_undo_for(page), _global(manager), _saved(manager)
    shown = page.border_width_spin.value()
    width = _another_width(page.border_width_spin)
    assert _changed(before, _global(manager)) == {"card_border_width_px"}
    assert _global(manager)["card_border_width_px"] == width
    assert owner.undo() and _saved(manager) == saved and page.border_width_spin.value() == shown and not owner.can_undo


@pytest.mark.parametrize("target", OPACITIES)
def test_an_opacity_drag_is_one_write_and_one_step(dialog, target):
    owner_dialog, manager = dialog
    page = _page(owner_dialog)
    owner, slider, before = settings_undo_for(page), page.opacities[target], _global(manager)
    shown, writes = slider.value(), []
    remove = manager.observe_store_changes(lambda *change: writes.append(change))
    try:
        _drag(slider, -1 if shown >= 0 else 1)
    finally:
        remove()
    assert len(writes) == 1 and slider.value() != shown
    assert _changed(before, _global(manager)) == {f"{target}_opacity_adjust"}
    assert _global(manager)[f"{target}_opacity_adjust"] == pytest.approx(slider.value() / 100)
    assert page._opacity_values[target].text() == f"{slider.value() / 100:+.2f}"
    assert owner.undo() and slider.value() == shown and not owner.can_undo
    assert _global(manager)[f"{target}_opacity_adjust"] == pytest.approx(shown / 100)


@pytest.mark.parametrize("token", ("card.background", "card.border", "header.fill"))
def test_a_colour_goes_into_an_edited_copy_of_the_theme_and_its_swatch_follows_undo(dialog, token):
    from ui.appearance_active import get_active_appearance

    owner_dialog, manager = dialog
    page = _page(owner_dialog)
    swatch, theme, before = page.swatches[token], get_active_appearance(), _global(manager)
    shown = swatch.color().getRgb()
    swatch.color_changed.emit(QColor(12, 34, 56, 210))
    _settle()
    edited = get_active_appearance()
    assert edited.widgets.colors[token].as_tuple() == (12, 34, 56, 210) == swatch.color().getRgb()
    assert edited is not theme and _global(manager) == before             # the theme's, never a stored override
    swatch.color_changed.emit(QColor(*shown))
    _settle()
    assert swatch.color().getRgb() == shown


def test_the_controls_follow_what_others_write(dialog):
    """Undo, Import, Reset and the Studio write the same keys; the page reads them again at the dialog's reload."""
    owner_dialog, manager = dialog
    page = _page(owner_dialog)
    combo, slider = page.materials["surface_material"], page.opacities["widget"]
    material = combo.itemData((combo.currentIndex() + 1) % combo.count())
    manager.set_many({"widgets.global.surface_material": material, "widgets.global.widget_opacity_adjust": .25})
    saved = _saved(manager)
    owner_dialog.themes_tab.load_from_settings()
    assert combo.currentData() == material and slider.value() == 25
    assert _saved(manager) == saved                                       # showing them is not an edit


def test_the_media_bar_has_no_border_so_its_surface_keeps_a_borderless(dialog):
    owner_dialog, manager = dialog
    manager.set(WIDGETS_BORDERS_KEY, BORDERLESS)
    page = _page(owner_dialog)
    _another(page.materials["media_controls_surface_mode"])
    assert widgets_border_choice(manager.get("widgets")) == BORDERLESS


def _own_colour(manager):
    """A text colour of its own on Weather, whose page the fixture's profile has; and what it is without one."""
    default = list(manager.get_widget_defaults("weather")["color"])
    own = [1, 2, 3, 255] if default != [1, 2, 3, 255] else [4, 5, 6, 255]
    manager.set("widgets.weather.color", own)
    return own, default


@pytest.mark.parametrize("answer", (True, False))
def test_the_reset_asks_first_and_is_one_step(dialog, monkeypatch, answer):
    owner_dialog, manager = dialog
    own, default = _own_colour(manager)
    monkeypatch.setattr(StyledPopup, "question", staticmethod(lambda *a, **k: answer))
    page = _page(owner_dialog)
    owner, saved, told = settings_undo_for(page), _saved(manager), []
    page.widgetsWritten.connect(lambda: told.append(1))
    page.reset_colours_btn.click()
    _settle()
    if not answer:
        assert _saved(manager) == saved and not told and not owner.can_undo
        return
    assert list(manager.get("widgets")["weather"]["color"]) == default and told == [1]
    assert owner.undo() and list(manager.get("widgets")["weather"]["color"]) == own and _saved(manager) == saved


def test_the_widgets_page_shows_a_reset_and_its_own_save_keeps_every_override(dialog, monkeypatch):
    """The Widgets page holds the colours of single widgets in its controls: a reset it did not hear of would come back
    with its next save. Its save writes ``widgets.global`` too, and may only touch what it has controls for."""
    owner_dialog, manager = dialog
    _own, default = _own_colour(manager)
    monkeypatch.setattr(StyledPopup, "question", staticmethod(lambda *a, **k: True))
    widgets_tab = _open_tab(owner_dialog, "widgets")
    widgets_tab._btn_weather.click()                                      # built: it holds Weather's colour now
    _settle()
    page = _page(owner_dialog)
    chosen = {key: _another(page.materials[key]) for key in MATERIALS}
    chosen["card_border_width_px"] = _another_width(page.border_width_spin)
    _drag(page.opacities["header_surface"], -1)
    chosen["header_surface_opacity_adjust"] = page.opacities["header_surface"].value() / 100
    page.reset_colours_btn.click()
    _settle()
    widgets_tab._btn_defaults.click()
    _settle()
    before = _global(manager)["stacking_enabled"]
    widgets_tab.widget_stacking_enabled.setChecked(not widgets_tab.widget_stacking_enabled.isChecked())
    widgets_tab.flush_pending_changes()
    after = _global(manager)
    assert after["stacking_enabled"] != before                            # the save happened
    assert {key: after[key] for key in chosen} == chosen
    assert list(manager.get("widgets")["weather"]["color"]) == default


def test_the_overrides_have_one_place(dialog):
    """No page beside Themes holds a control of these keys: two would overwrite each other."""
    owner_dialog, _manager = dialog
    widgets_tab = _open_tab(owner_dialog, "widgets")
    widgets_tab._btn_defaults.click()
    _settle()
    page = _page(owner_dialog)
    names = {*page.materials, *page.swatches, *page.opacities}
    from PySide6.QtWidgets import QWidget
    assert not [child for child in widgets_tab.findChildren(QWidget) if child.objectName() in names]
    assert not hasattr(widgets_tab, "card_border_width_spin")
