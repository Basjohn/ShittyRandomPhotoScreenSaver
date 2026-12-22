"""Theme-row previews and favourites cross the real selection/persistence seam."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QListWidgetItem

from core.settings import SettingsManager
from ui.appearance_catalog import (AppearanceCatalog, AppearanceEntry, BUILTIN_APPEARANCE, BUILTIN_APPEARANCE_ID,
                                   set_current_appearance_catalog)
from ui.appearance_selection import FAVOURITES_KEY, SELECTED_ID_KEY, edit_widget_color
from ui.settings_theme_spec import Rgba
from ui.widgets.theme_list import (ThemeListWidget, PALETTE_ROLE, FAVOURITE_ROLE,
                                   _ThemeRowDelegate, dominant_theme_colours)
from ui.tabs.themes_tab import ThemesTab


def _scoped(window, widgets=None):
    return SimpleNamespace(settings=SimpleNamespace(colors=window),
                           widgets=SimpleNamespace(colors=widgets or {}))


def test_preview_uses_prevalent_authored_colours_and_groups_near_shades():
    red, green, blue, gold = (180, 20, 20), (20, 180, 20), (20, 20, 180), (180, 150, 20)
    colours = {str(index): Rgba(*rgb) for index, rgb in enumerate((red, red, red, green, green, blue, gold))}
    colours.update(shadow=Rgba(0, 0, 0), invisible=Rgba(1, 2, 3, 0), nearby=Rgba(181, 21, 21))
    assert dominant_theme_colours(_scoped(colours)) == (red, green, blue, gold)
    assert dominant_theme_colours(_scoped({"one": Rgba(*red)})) == (red,) * 4
    assert dominant_theme_colours(_scoped({"one": Rgba(*red, 0)})) == (red,) * 4


def test_the_widgets_count_as_much_as_the_window_in_a_preview():
    """The window has several times the widgets' roles; counted by role it would hide every card colour."""
    red, green, blue = (180, 20, 20), (20, 180, 20), (20, 20, 180)
    window = {str(index): Rgba(*rgb) for index, rgb in enumerate((red,) * 30 + (blue,) * 20)}
    assert dominant_theme_colours(_scoped(window, {"card": Rgba(*green)}))[0] == green


@pytest.fixture
def themed_page(qt_app, tmp_path):
    entries = [AppearanceEntry(BUILTIN_APPEARANCE)]
    for name in ("Alpha", "Beta"):
        theme = replace(BUILTIN_APPEARANCE, theme_id=f"srpss:{name.lower()}", name=name)
        entries.append(AppearanceEntry(theme, tmp_path / f"{name.lower()}.srappearance"))
    catalog = AppearanceCatalog(tuple(entries))
    set_current_appearance_catalog(catalog)
    manager = SettingsManager(application="ThemeListPreviewTest", storage_base_dir=tmp_path / "profile")
    manager.set(SELECTED_ID_KEY, BUILTIN_APPEARANCE_ID)
    page = ThemesTab(manager)
    yield page, manager, catalog
    page.deleteLater()
    assert manager.flush(timeout=5)


def _ids(view):
    return [view.item(row).data(Qt.ItemDataRole.UserRole) for row in range(view.count())]


def test_star_click_sorts_and_persists_without_activating_a_theme(themed_page, qt_app, tmp_path):
    page, manager, catalog = themed_page
    view = page.theme_list
    view.resize(550, 240)
    view.doItemsLayout()
    current = view.currentItem()
    before = manager.get("appearance")
    signals = QSignalSpy(view.currentItemChanged)
    target = view.item(2)
    star, _ = _ThemeRowDelegate.decoration_rects(view.visualItemRect(target))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=star.center())
    assert _ids(view) == ["srpss:beta", BUILTIN_APPEARANCE_ID, "srpss:alpha"]
    assert target.data(FAVOURITE_ROLE) and view.currentItem() is current
    assert signals.count() == 0
    assert manager.get("appearance") == {**before, "favourites": ["srpss:beta"]}
    assert manager.flush(timeout=5)
    reopened = SettingsManager(application="ThemeListPreviewTest", storage_base_dir=tmp_path / "profile")
    second = ThemesTab(reopened)
    try:
        assert _ids(second.theme_list)[0] == "srpss:beta"
    finally:
        second.deleteLater()
    # Removing the same favourite restores catalogue order, still without selection edges.
    star, _ = _ThemeRowDelegate.decoration_rects(view.visualItemRect(target))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=star.center())
    assert _ids(view) == [entry.theme_id for entry in catalog.entries]
    assert not target.data(FAVOURITE_ROLE) and signals.count() == 0


def test_favourites_keep_catalogue_order_and_the_working_copy_is_a_row_like_any_other(themed_page):
    page, manager, _catalog = themed_page
    view = page.theme_list
    view.favouriteToggled.emit("srpss:beta")
    view.favouriteToggled.emit("srpss:alpha")
    assert _ids(view)[:2] == ["srpss:alpha", "srpss:beta"]
    assert manager.get(FAVOURITES_KEY) == ["srpss:alpha", "srpss:beta"]
    edit_widget_color(manager, "card.background", Rgba(33, 110, 177, 255))
    custom = view.currentItem()
    assert custom.data(Qt.ItemDataRole.UserRole) == "custom" and len(custom.data(PALETTE_ROLE)) == 4
    first = custom.data(PALETTE_ROLE)
    for role in BUILTIN_APPEARANCE.widgets.colors:
        edit_widget_color(manager, role, Rgba(177, 33, 110, 255))
    assert view.currentItem() is custom
    assert tuple(custom.data(PALETTE_ROLE)[0]) == (177, 33, 110) != tuple(first[0])
    view.favouriteToggled.emit("custom")
    assert custom.data(FAVOURITE_ROLE)
    manager.set("appearance", {**manager.get("appearance"), "selected_id": "srpss:alpha", "custom": None})
    assert "custom" not in _ids(view) and view.currentItem().text() == "Alpha"


def test_a_theme_that_cannot_be_applied_leaves_the_row_and_says_so(themed_page, monkeypatch):
    page, manager, _catalog = themed_page
    view = page.theme_list
    current = view.currentItem()

    def refused(*_args):
        raise OSError("a widget said no")
    monkeypatch.setattr("ui.appearance_selection.activate_appearance", refused)
    view.setCurrentRow(1)
    assert view.currentItem() is current and "Could not apply" in page.theme_status.text()
    assert manager.get(SELECTED_ID_KEY) == BUILTIN_APPEARANCE_ID


def test_a_stored_theme_that_is_missing_selects_no_row_so_every_row_can_be_chosen(themed_page):
    page, manager, _catalog = themed_page
    manager.set("appearance", {**manager.get("appearance"), "selected_id": "srpss:gone"})
    assert page.theme_list.currentItem() is None and "srpss:gone" in page.theme_status.text()
    assert manager.get(SELECTED_ID_KEY) == "srpss:gone"
    page.theme_list.setCurrentRow(0)                 # the built-in that stood in for it is a choice of its own
    assert manager.get(SELECTED_ID_KEY) == BUILTIN_APPEARANCE_ID


def test_files_that_cannot_be_read_are_counted_and_named(themed_page):
    from pathlib import Path
    from ui.appearance_catalog import AppearanceIssue
    page, _manager, catalog = themed_page
    set_current_appearance_catalog(replace(catalog, issues=(AppearanceIssue(Path("broken.srappearance"), "no name"),)))
    page.load_from_settings()
    assert "1 theme file could not be read" in page.theme_status.text()
    assert "broken.srappearance: no name" in page.theme_status.toolTip()


def test_long_rows_render_separate_stars_and_four_colour_squares(qt_app, tmp_path):
    view = ThemeListWidget()
    view.resize(640, 160)
    item = QListWidgetItem("A very long theme name " * 12)
    item.setData(Qt.ItemDataRole.UserRole, "fixture")
    view.add_theme_item(item, BUILTIN_APPEARANCE)
    view.set_favourites({"fixture"})
    view.setCurrentItem(item)
    view.ensurePolished()
    view.doItemsLayout()
    image = QImage(view.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    view.render(image)
    assert image.save(str(tmp_path / "theme_row.png"))
    star, square = _ThemeRowDelegate.decoration_rects(view.visualItemRect(item))
    assert star.right() < square.left() and square.right() < view.viewport().width()
    signals = QSignalSpy(view.favouriteToggled)
    QTest.keyClick(view, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert signals.count() == 1 and signals.at(0) == ["fixture"]


def test_swatch_border_follows_current_theme_without_white_corner_leaks(qt_app):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme

    previous = get_active_settings_theme()
    view = ThemeListWidget()
    item = QListWidgetItem("Fixture")
    view.add_theme_item(item, BUILTIN_APPEARANCE)
    item.setData(PALETTE_ROLE, ((255, 255, 255),) * 4)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 320, 40)
    option.widget = view
    _, square = _ThemeRowDelegate.decoration_rects(option.rect)
    try:
        for rgb in ((30, 140, 190), (130, 30, 160)):
            colours = dict(previous.colors)
            colours["swatch.border"] = Rgba(*rgb)
            set_active_settings_theme(replace(previous, colors=colours))
            image = QImage(320, 40, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor(10, 20, 30))
            painter = QPainter(image)
            view.itemDelegate().paint(painter, option, view.model().index(0, 0))
            painter.end()
            assert image.pixelColor(square.left() + 1, square.center().y()).getRgb()[:3] == rgb
            assert image.pixelColor(square.center()) == QColor("white")
            assert image.pixelColor(square.topLeft()) != QColor("white")
    finally:
        set_active_settings_theme(previous)
        view.deleteLater()
