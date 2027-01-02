"""Themes -> the Widgets border choice on the real SettingsDialog.

The control stands beside the themes and writes ``widgets.global.borders``; the page's other section, Style Overrides,
only ends a Borderless.

Borderless, every path that ends it (Reset Colours, the border width, each surface choice), persistence across a reload,
and what the latch does to the resolvers every card reads. No preset or default value is pinned: widths and
materials are derived from the combos' own items and the canonical contract.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.settings.default_contract import (
    resolve_card_border_width_setting_px,
)
from core.settings.surface_borders import BORDERED, BORDERLESS, THEME_BORDERS, widgets_border_choice
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
from ui.styled_popup import StyledPopup


@pytest.fixture
def manager(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    # The Reset confirmation answers yes; nothing else in these tests opens a popup.
    monkeypatch.setattr(StyledPopup, "question", staticmethod(lambda *a, **k: True))
    manager = SettingsManager(application="borderless_latch", storage_base_dir=tmp_path)
    yield manager
    assert manager.flush(timeout=5.0)


def _open(manager):
    dialog = SettingsDialog(manager)
    QCoreApplication.processEvents()
    dialog._switch_tab(dialog._tab_index_for_key("themes"))
    for _ in range(5):
        QCoreApplication.processEvents()
    return dialog, dialog.themes_tab.style_overrides


def _close(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _btn(page):
    return page.window().themes_tab.widget_borders_btn


def _stored(manager) -> bool:
    return widgets_border_choice(manager.get("widgets", {})) == BORDERLESS


def _latch(page):
    _btn(page).click()
    assert _btn(page).isChecked()
    assert _stored(page._settings)


def test_the_control_stands_beside_the_themes_and_not_among_the_overrides(manager):
    dialog, page = _open(manager)
    try:
        themes = dialog.themes_tab
        assert themes.widget_borders_btn.isCheckable()
        assert not [b for b in page.findChildren(type(themes.widget_borders_btn)) if b.text() == "Borderless"]
        # Placed in the filter row: the two switches, the filter, then the Theme Studio; the switches are a matched pair.
        group_layout = themes.theme_list.parentWidget().layout()
        link_row = next(group_layout.itemAt(i).layout() for i in range(group_layout.count())
                        if group_layout.itemAt(i).layout() is not None)
        order = [link_row.itemAt(i).widget() for i in range(link_row.count()) if link_row.itemAt(i).widget()]
        assert order == [themes.settings_borders_btn, themes.widget_borders_btn, themes.theme_filter, themes.studio_btn]
        from PySide6.QtWidgets import QPushButton
        assert isinstance(themes.widget_borders_btn, QPushButton)
        assert themes.widget_borders_btn.minimumWidth() == themes.settings_borders_btn.minimumWidth()
        # The two Borderless buttons share the one two-line treatment.
        assert themes.widget_borders_btn.styleSheet() == themes.settings_borders_btn.styleSheet()
    finally:
        _close(dialog)


def test_toggling_saves_the_key_without_the_widgets_tab(manager):
    dialog, page = _open(manager)
    try:
        seen = []
        for _ in range(3):
            dialog.themes_tab.widget_borders_btn.click()
            seen.append(widgets_border_choice(manager.get("widgets", {})))
        assert sorted(seen) == sorted((THEME_BORDERS, BORDERED, BORDERLESS)) and seen[-1] == THEME_BORDERS
    finally:
        _close(dialog)


def test_latch_persists_and_resolvers_draw_no_border(manager):
    dialog, page = _open(manager)
    try:
        assert not _btn(page).isChecked()
        assert _btn(page).isCheckable()
        _latch(page)
        widgets = manager.get("widgets", {})
        from rendering.quick.widgets.theme_projection import drawn_card_border_width_px
        assert drawn_card_border_width_px(widgets) == 0.0
        # The stored width stays what the spin shows, so un-latching restores it.
        assert resolve_card_border_width_setting_px(widgets) == page.border_width_spin.value()
    finally:
        _close(dialog)


def test_latch_survives_a_reload(manager):
    dialog, page = _open(manager)
    try:
        _latch(page)
    finally:
        _close(dialog)
    dialog, page = _open(manager)
    try:
        assert _btn(page).isChecked()
        assert _stored(manager)
    finally:
        _close(dialog)


def test_reset_colours_unlatches(manager):
    dialog, page = _open(manager)
    try:
        _latch(page)
        page.reset_colours_btn.click()
        for _ in range(3):
            QCoreApplication.processEvents()
        assert not _btn(page).isChecked()
        assert not _stored(manager)
    finally:
        _close(dialog)


def test_editing_the_border_width_unlatches(manager):
    dialog, page = _open(manager)
    try:
        _latch(page)
        spin = page.border_width_spin
        spin.setValue(spin.value() + 1 if spin.value() < spin.maximum() else spin.value() - 1)
        assert not _btn(page).isChecked()
        assert not _stored(manager)
    finally:
        _close(dialog)


@pytest.mark.parametrize("key", ["surface_material", "border_surface_mode", "header_surface_mode"])
def test_each_surface_choice_unlatches(manager, key):
    dialog, page = _open(manager)
    try:
        _latch(page)
        combo = page.materials[key]
        combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
        assert not _btn(page).isChecked()
        assert not _stored(manager)
    finally:
        _close(dialog)


def test_a_reload_does_not_unlatch_through_the_controls_it_refills(manager):
    """Loading refills the width and surface controls programmatically; that is not an edit."""
    dialog, page = _open(manager)
    try:
        _latch(page)
        dialog.themes_tab.load_from_settings()
        for _ in range(3):
            QCoreApplication.processEvents()
        assert _btn(page).isChecked()
        assert _stored(manager)
    finally:
        _close(dialog)


def test_a_latched_button_reads_clearly_inset_in_every_shipped_theme(manager):
    """Checked is a darker fill than resting, by a margin visible at a glance, plus an inner shadow. Glass lights the edge
    that shadow lies on: with a weaker one 70 of 118 themes showed it lighter than the middle (2 Jan 2027)."""
    from pathlib import Path

    from tools.shipped_themes import shipped_themes
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.widgets.outlined_button import OutlinedButton

    def luma(image, point):
        # ``point`` is logical; the grab is in device pixels (the platform's scale decides how many per logical one).
        scale = image.devicePixelRatio()
        c = image.pixelColor(round(point[0] * scale), round(point[1] * scale))
        return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()

    fill_point, shadow_point = (8, 16), (10, 3)  # beside the label; inside the 2.5 px band under the top rim
    before, misses = get_active_settings_theme(), []
    try:
        for entry in shipped_themes(Path(__file__).resolve().parents[1] / "themes", builtin=True):
            set_active_settings_theme(entry.theme, force_refresh=True)
            button = OutlinedButton("Borderless", role="secondary")
            button.setCheckable(True)
            button.resize(110, 32)
            resting = luma(button.grab().toImage(), fill_point)
            button.setChecked(True)
            latched = button.grab().toImage()
            fill, shadow = luma(latched, fill_point), luma(latched, shadow_point)
            if not (fill <= resting * 0.75 and shadow < fill - 4):
                misses.append((entry.name, round(resting), round(fill), round(shadow)))
    finally:
        set_active_settings_theme(before)
    assert not misses


def _family_models(widgets):
    """Every ordinary family's presentation model built from ``widgets`` by the real adapters."""
    from rendering.quick.widgets import family_binder
    from core.settings.default_contract import require_canonical_default

    shadows = require_canonical_default("widgets.shadows")
    models = {}
    for adapter_cls, widget_id in (
            (family_binder.ClockFamilyAdapter, "clock"), (family_binder.WeatherFamilyAdapter, "weather"),
            (family_binder.RedditFamilyAdapter, "reddit"), (family_binder.FeedFamilyAdapter, "feeds_custom_1"),
            (family_binder.GmailFamilyAdapter, "gmail"),
            (family_binder.AchievementPulseFamilyAdapter, "achievement_pulse"),
            (family_binder.AbandonmentIssuesFamilyAdapter, "abandonment_issues"),
            (family_binder.FriendPulseFamilyAdapter, "friend_pulse"),
            (family_binder.SystemStatsFamilyAdapter, "system_stats"),
            (family_binder.MediaFamilyAdapter, "media")):
        adapter = adapter_cls()
        models[widget_id] = adapter.presentation_model(
            widget_id=widget_id, widgets_config=widgets, shadow_values=shadows)
    return models


def _border_values(obj):
    import dataclasses
    found = {}
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        for field in dataclasses.fields(obj):
            value = getattr(obj, field.name)
            if ("border" in field.name or "outline" in field.name) and isinstance(value, tuple) and len(value) == 4:
                found[field.name] = value
            elif dataclasses.is_dataclass(value):
                found.update({f"{field.name}.{k}": v for k, v in _border_values(value).items()})
    return found


def test_the_built_family_configs_carry_invisible_borders_and_nothing_else_changes():
    from copy import deepcopy
    import dataclasses

    from core.settings.default_contract import require_canonical_default

    widgets = deepcopy(require_canonical_default("widgets"))
    # An authored border colour must not survive the latch.
    for section in ("clock", "media", "gmail"):
        if isinstance(widgets.get(section), dict) and "border_color" in widgets[section]:
            widgets[section]["border_color"] = [10, 20, 30, 200]
    open_models = _family_models(widgets)
    latched = deepcopy(widgets)
    latched["global"]["borders"] = BORDERLESS
    shut_models = _family_models(latched)
    assert open_models and open_models.keys() == shut_models.keys()
    seen = 0
    for widget_id, shut in shut_models.items():
        open_cfg, shut_cfg = open_models[widget_id].config, shut.config
        assert shut.style.card_style.border_width == 0.0
        shut_borders = _border_values(shut_cfg)
        for name, value in _border_values(open_cfg).items():
            assert shut_borders[name][3] == 0, (widget_id, name)
            assert shut_borders[name][:3] == value[:3], (widget_id, name)
            seen += 1
        # Everything that is not a border field is identical.
        for field in dataclasses.fields(open_cfg):
            if "border" in field.name or "outline" in field.name or dataclasses.is_dataclass(getattr(open_cfg, field.name)):
                continue
            assert getattr(shut_cfg, field.name) == getattr(open_cfg, field.name), (widget_id, field.name)
    assert seen


def test_hide_borders_touches_only_border_colour_tuples():
    import dataclasses
    from rendering.quick.widgets.theme_projection import hide_borders

    @dataclasses.dataclass(frozen=True)
    class Inner:
        outline_color: tuple = (1, 2, 3, 4)

    @dataclasses.dataclass(frozen=True)
    class Config:
        border_color: tuple = (10, 20, 30, 200)
        header_border_color: tuple = (5, 6, 7, 255)
        border_opacity: float = 0.5
        show_header_border: bool = True
        text_color: tuple = (9, 9, 9, 255)
        inner: Inner = Inner()

    out = hide_borders(Config())
    assert out.border_color == (10, 20, 30, 0) and out.header_border_color == (5, 6, 7, 0)
    assert out.inner.outline_color == (1, 2, 3, 0)
    assert (out.border_opacity, out.show_header_border, out.text_color) == (0.5, True, (9, 9, 9, 255))
