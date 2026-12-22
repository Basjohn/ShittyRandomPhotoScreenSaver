"""1B.11: the Themes tab's type-in filter, driven through the real SettingsDialog (never shown).

The dialog reads the shipped themes plus one of the user's own, written by the test. Every expectation is derived from
the catalogue the dialog loaded (``theme_filter_terms`` on each entry), never from pinned theme names, colours or UI
wording. A temporary profile is used throughout.
"""
from __future__ import annotations

import colorsys
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

pytestmark = pytest.mark.qt

REPO_THEMES = Path(__file__).resolve().parents[1] / "themes"
PROBE_WORD = "Zephyrprobe"  # test-owned name of the user's theme


def _rgba(hue: float, value: float):
    from ui.settings_theme_spec import Rgba
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.85, value)
    return Rgba(round(r * 255), round(g * 255), round(b * 255))


def _write_user_theme(folder: Path) -> None:
    """One theme of the user's own, recoloured from the compiled default."""
    from ui.appearance_catalog import BUILTIN_APPEARANCE
    from ui.appearance_user_files import save_user_document, user_document
    from ui.settings_theme_spec import NativeBackdropStyle, Rgba

    window, cards = BUILTIN_APPEARANCE.settings, BUILTIN_APPEARANCE.widgets
    save_user_document(user_document(replace(
        BUILTIN_APPEARANCE, name=f"{PROBE_WORD} Import",
        settings=replace(window, colors={**window.colors, "panel.group.surface": _rgba(130.0, 0.25),
                                         "control.list.selected_accent": _rgba(20.0, 0.9)},
                         backdrop=NativeBackdropStyle("smoked", Rgba(20, 30, 20, 120))),
        widgets=replace(cards, colors={**cards.colors, "card.background": _rgba(300.0, 0.25),
                                       "card.border": _rgba(185.0, 0.9)}))), folder)


@pytest.fixture
def env(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from ui.appearance_catalog import appearance_folders
    from ui.styled_popup import StyledPopup

    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", None))
    manager = SettingsManager(application="theme_filter_dialog", storage_base_dir=tmp_path / "profile")
    manager.set("sources.folders", [str(tmp_path)])
    _write_user_theme(appearance_folders(manager).user)
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=REPO_THEMES)
    QCoreApplication.processEvents()
    tab = dialog._get_tab_instance("themes")
    try:
        yield dialog, tab, manager
    finally:
        dialog.close()
        QCoreApplication.processEvents()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert manager.flush(timeout=5.0)


def _page(tab):
    from ui.appearance_catalog import get_current_appearance_catalog
    return tab.theme_filter, tab.theme_list, get_current_appearance_catalog()


def _rows(view):
    return [view.item(row) for row in range(view.count())]


def _id(item):
    return str(item.data(Qt.ItemDataRole.UserRole))


def _visible_ids(view):
    return {_id(item) for item in _rows(view) if not item.isHidden()}


def _catalog_terms(catalog):
    from ui.theme_semantics import theme_filter_terms
    return {entry.theme_id: theme_filter_terms(entry.theme).terms for entry in catalog.entries}


def _expected(view, catalog, query):
    """Rows the filter must show, derived from the catalog's own terms and the rows' display names."""
    from ui.theme_semantics import filter_words, theme_matches_filter
    terms = _catalog_terms(catalog)
    words = filter_words(query)
    return {_id(item) for item in _rows(view) if _id(item) in terms
            and theme_matches_filter(words, item.text(), terms[_id(item)])}


def test_typing_filters_by_catalog_derived_kinds_and_colours(env):
    _dialog, tab, _manager = env
    field, view, catalog = _page(tab)
    terms = _catalog_terms(catalog)
    from ui.theme_semantics import THEME_COLOUR_FAMILIES
    colours = sorted({t for entry_terms in terms.values() for t in entry_terms if t in THEME_COLOUR_FAMILIES})
    assert colours, "the catalog must yield colour families"
    everything = {_id(item) for item in _rows(view)}
    for colour in colours:
        field.clear()
        QTest.keyClicks(field, colour.lower())
        assert _visible_ids(view) == _expected(view, catalog, colour)
        assert _visible_ids(view)
    # Two words narrow together (AND): a tone and a material one real theme has.
    tone, material = next(iter(terms.values()))[:2]
    field.setText(f"{tone.upper()} {material.lower()}")
    both = _visible_ids(view)
    assert both == _expected(view, catalog, f"{tone} {material}")
    field.setText(tone)
    assert both <= _visible_ids(view)
    field.clear()
    assert _visible_ids(view) == everything


def test_filtering_never_deselects_reapplies_or_persists(env, monkeypatch):
    from ui.appearance_active import get_active_appearance
    from ui.theme_semantics import THEME_COLOUR_FAMILIES

    _dialog, tab, manager = env
    writes = []
    original_set = manager.set
    monkeypatch.setattr(manager, "set", lambda key, value, *a, **k: (writes.append(key), original_set(key, value, *a, **k)))
    field, view, catalog = _page(tab)
    current = view.currentItem()
    assert current is not None
    selected = view.selectedItems()
    active = get_active_appearance()
    spies = (QSignalSpy(view.currentItemChanged), QSignalSpy(view.itemSelectionChanged),
             QSignalSpy(view.currentRowChanged))
    own = set(_catalog_terms(catalog).get(_id(current), ()))
    hiding = next(c for c in THEME_COLOUR_FAMILIES if c not in own and c.casefold() not in current.text().casefold()
                  and _expected(view, catalog, c))
    field.setText(hiding)
    assert current.isHidden(), "the query must hide the active row for this test to mean anything"
    assert view.currentItem() is current and view.selectedItems() == selected
    assert get_active_appearance() is active
    field.setText("qqzzxx")
    assert view.visible_theme_count() == 0
    field.clear()
    assert not current.isHidden() and view.currentItem() is current
    assert all(spy.count() == 0 for spy in spies)
    assert writes == [], "the filter is view state: nothing may be written to settings"
    # Negative control: the spies do see a real selection change.
    view.setCurrentItem(next(item for item in _rows(view) if item is not view.currentItem()))
    assert spies[0].count() == 1 and writes == ["appearance.selected_id"]


def test_a_favourite_behaves_as_without_a_filter(env):
    from ui.appearance_selection import FAVOURITES_KEY
    from ui.widgets.theme_list import FAVOURITE_ROLE, _ThemeRowDelegate

    _dialog, tab, manager = env
    field, view, catalog = _page(tab)
    colour = _catalog_terms(catalog)[_id(_rows(view)[-1])][-1]
    field.setText(colour)
    shown = _visible_ids(view)
    hidden = {_id(item) for item in _rows(view)} - shown
    view.resize(600, 300)
    view.doItemsLayout()
    target = next(item for item in reversed(_rows(view)) if not item.isHidden())
    star, _ = _ThemeRowDelegate.decoration_rects(view.visualItemRect(target))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=star.center())
    assert target.data(FAVOURITE_ROLE)
    assert _id(target) in manager.get(FAVOURITES_KEY)
    assert _visible_ids(view) == shown and hidden == {_id(item) for item in _rows(view) if item.isHidden()}
    assert _id(next(item for item in _rows(view) if not item.isHidden())) == _id(target)  # favourites first
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=_ThemeRowDelegate.decoration_rects(view.visualItemRect(target))[0].center())
    assert not target.data(FAVOURITE_ROLE) and _visible_ids(view) == shown


def test_completer_offers_catalog_kinds_colours_and_names_and_is_themed(env):
    from ui.settings_theme_runtime import get_active_settings_theme

    _dialog, tab, _manager = env
    field, view, catalog = _page(tab)
    model = field.completion_model().stringList()
    present = {term for entry_terms in _catalog_terms(catalog).values() for term in entry_terms}
    names = [item.text() for item in _rows(view)]
    assert set(model) == present | set(names)
    assert len(model) == len(set(word.casefold() for word in model))
    assert model.index(next(iter(names))) > max(model.index(term) for term in present)  # kinds first
    assert field.completer().completionMode().name == "PopupCompletion"
    popup = field.completer_popup()
    assert popup.property("customComboPopup") and popup.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    field.completer().setCompletionPrefix("qqzzxx")  # no rows: the body alone
    popup.resize(240, 120)
    grabbed = popup.grab()
    surface = get_active_settings_theme().color("combo.popup.surface")
    # Composite the popup over two opposite high-contrast backdrops: its interior must not vary with what is
    # behind it (a translucent body lets the theme list bleed through its suggestions).
    composites = []
    for backdrop in (QColor(0, 0, 0), QColor(255, 255, 255)):
        canvas = QImage(grabbed.size(), QImage.Format.Format_ARGB32)
        canvas.fill(backdrop)
        painter = QPainter(canvas)
        for x in range(0, canvas.width(), 8):  # a stripe pattern under the white/black field
            painter.fillRect(x, 0, 4, canvas.height(), QColor(255, 0, 255))
        painter.drawPixmap(canvas.rect(), grabbed)  # device pixels 1:1 at any device pixel ratio
        painter.end()
        composites.append(canvas)
    inset = round(8 * grabbed.devicePixelRatio())
    for y in range(inset, composites[0].height() - inset, 3):
        for x in range(inset, composites[0].width() - inset, 3):
            assert composites[0].pixelColor(x, y) == composites[1].pixelColor(x, y), (x, y)
    centre = composites[0].pixelColor(composites[0].width() // 2, composites[0].height() // 2)
    assert max(abs(a - b) for a, b in zip(centre.getRgb()[:3], (surface.r, surface.g, surface.b))) <= 2
    image = grabbed.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    assert image.pixelColor(0, 0).alpha() == 0, "rounded popup corners must be see-through, not a native square"


def test_a_theme_of_the_users_own_is_filterable_and_offered(env):
    from ui.theme_semantics import theme_filter_terms

    _dialog, tab, _manager = env
    field, view, catalog = _page(tab)
    mine = next(entry for entry in catalog.entries if PROBE_WORD in entry.name)
    assert mine.user_owned
    terms = theme_filter_terms(mine.theme)
    field.setText(" ".join(terms.terms).lower())
    assert mine.theme_id in _visible_ids(view)
    assert _visible_ids(view) == _expected(view, catalog, " ".join(terms.terms))
    field.setText(PROBE_WORD.upper())
    assert _visible_ids(view) == {mine.theme_id}
    assert any(PROBE_WORD in word for word in field.completion_model().stringList())


def test_no_match_paints_an_empty_state_line(env):
    _dialog, tab, _manager = env
    field, view, _catalog = _page(tab)
    view.resize(600, 300)
    field.setText("qqzzxx")
    assert view.visible_theme_count() == 0 and view.count() > 0
    image = view.grab().toImage()
    middle = image.height() // 2
    background = image.pixelColor(image.width() // 2, 12)
    assert any(image.pixelColor(x, y) != background
               for x in range(0, image.width(), 2) for y in range(middle - 8, middle + 8)), "empty-state text"
    field.clear()
    assert view.visible_theme_count() == view.count()
