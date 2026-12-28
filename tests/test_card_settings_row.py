"""A right click on a card offers that card's own Settings page, from the click to the page that is open.

Two real displays, the real menu model and the real ``SettingsDialog``. The cards are bare retained cards under the
declared widget ids, so every card the catalogue names is gone through, and no provider runs.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF
from PySide6.QtQuick import QQuickItem

from core.settings.context_menu_rows import CONTEXT_MENU_ROW_IDS, HIDDEN_ROWS_KEY
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
from core.settings.widget_family_catalog import get_widget_family_catalog, get_widget_member_label
from engine.link_routes import open_settings_at
from rendering.quick.context_menu import CARD_SETTINGS_ACTION
from rendering.quick.widgets.host import OverlayWidgetGeometry
from tests._display_manager_doubles import admit_double
from tests.test_settings_bucket_reopen_real_dialog import _close, _dialog
from tests.test_settings_live_apply_l2b_manager import _two_displays
from ui.settings_launch_targets import resolve_settings_launch_target

FAMILIES = {family.family_id: family for family in get_widget_family_catalog()}
CARDS = [(family.family_id, widget_id) for family in FAMILIES.values() for widget_id in family.member_widget_ids
         if family.family_id != "visualizers"]
MODES = ("spectrum", "bubble")
CARD, ELSEWHERE = QPoint(120, 120), QPoint(700, 500)


@pytest.fixture
def saver(qt_app, settings_manager, monkeypatch, qtbot):
    """Two displays, every family on and none of its own cards; ``put`` lays a card, ``click`` right-clicks."""
    settings_manager.set("widgets.family_activation", dict.fromkeys(FAMILIES, True))
    for section, value in dict(settings_manager.get("widgets")).items():
        if hasattr(value, "get") and "enabled" in value:
            settings_manager.set(f"widgets.{section}.enabled", False)
    settings_manager.set("widgets.spotify_visualizer.mode_activation", build_visualizer_mode_activation(MODES))
    displays = _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False)
    manager = next(displays)
    targets: list[str] = []
    manager.settings_target_requested.connect(targets.append)

    def host(unit):
        return unit.runtime.scene_controller.ordinary_widget_host

    for unit in manager.displays:
        for own in tuple(host(unit)._live):              # the rig's own clock: only what a test puts there is there
            own.retire()

    def put(widget_id, at=(100.0, 100.0), unit=0):
        owner = host(manager.displays[unit])
        owner.set_startup_reveal_opacity(1.0)
        return owner.create_widget(model_identity=widget_id, geometry=OverlayWidgetGeometry(*at, 200.0, 120.0),
                                   fade_opacity=1.0)

    def click(point=CARD, unit=0):
        runtime = manager.displays[unit].runtime
        runtime.context_menu_model.dismiss()
        runtime.input_controller.context_menu_requested.emit(runtime.window.mapToGlobal(point))
        return runtime.context_menu_model

    def run_visualizer(mode=MODES[0], unit=0):
        admit_double(manager, SimpleNamespace(
            is_started=True, is_retired=False, controller=SimpleNamespace(mode_id=mode, settings_model=SimpleNamespace(
                mode_activation=settings_manager.get("widgets.spotify_visualizer.mode_activation")))),
            manager.displays[unit])
        scene = manager.displays[unit].runtime.scene_controller
        scene._ensure_visualizer_items()
        root = scene._visualizer_root
        for name, value in (("authoredSceneOpacity", 1.0), ("startupRevealOpacity", 1.0), ("presentationActive", True)):
            root.setProperty(name, value)
        loader = root.parentItem()
        for name, value in (("x", 100.0), ("y", 100.0), ("width", 200.0), ("height", 120.0)):
            loader.setProperty(name, value)
        return manager.visualizer_admission.visualizer.controller

    yield SimpleNamespace(manager=manager, settings=settings_manager, targets=targets, put=put, click=click, host=host,
                          run_visualizer=run_visualizer, app=qt_app)
    next(displays, None)


def _row(model) -> str:
    """What the card's row says as the menu draws it; empty when it is not there."""
    return model.cardLabel if any(entry["actionId"] == CARD_SETTINGS_ACTION for entry in model.entries) else ""


def _choose(model) -> bool:
    return model.requestAction(CARD_SETTINGS_ACTION, "", True)


@pytest.fixture
def dialog(saver):
    dialog = _dialog(saver.settings)
    yield dialog
    _close(dialog)


# --- from the click to the page ------------------------------------------------------------------------------------------

def test_every_declared_card_opens_the_page_its_family_declares(saver, dialog):
    assert {family_id for family_id, _card in CARDS} | {"visualizers"} == set(FAMILIES)
    for family_id, widget_id in CARDS:
        card = saver.put(widget_id)
        model = saver.click()
        assert _row(model), widget_id
        assert _choose(model) and not model.menuVisible
        assert dialog.navigate_to_launch_target(saver.targets.pop()), widget_id
        assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "widgets"
        assert dialog.widgets_tab.get_view_state()["subtab_id"] == FAMILIES[family_id].settings_section_id
        card.retire()
    assert saver.targets == []


def test_the_row_is_named_as_the_card_itself_is(saver):
    saver.settings.set("widgets.feeds_custom_1.name", "Rail News")
    saver.settings.set("widgets.reddit.subreddit", "trains")
    for widget_id, name in (("weather", get_widget_member_label("weather")), ("feeds_custom_1", "Rail News"),
                            ("reddit", "r/trains"), ("media", get_widget_member_label("media"))):
        card = saver.put(widget_id)
        assert _row(saver.click()) == f"{name} Settings"
        card.retire()


def test_the_visualizers_row_opens_the_page_of_the_mode_that_runs_at_the_click(saver, dialog):
    controller = saver.run_visualizer()
    for before, at_the_click in ((MODES[0], MODES[0]), (MODES[0], MODES[1])):
        controller.mode_id = before
        model = saver.click()
        assert _row(model) == f"{get_widget_member_label('spotify_visualizer')} Settings"
        controller.mode_id = at_the_click
        assert _choose(model) and dialog.navigate_to_launch_target(saver.targets.pop())
        assert dialog.visualizers_tab.get_view_state() == {"page": "mode", "mode_id": at_the_click}


def test_settings_that_opens_for_a_card_stands_on_its_page(saver):
    from PySide6.QtCore import QCoreApplication

    from ui.settings_dialog import SettingsDialog

    for target, tab, shown in (("card:weather", "widgets", ("subtab_id", "weather")),
                               (f"mode:{MODES[1]}", "visualizers", ("mode_id", MODES[1]))):
        dialog = SettingsDialog(saver.settings, initial_target=target)
        QCoreApplication.processEvents()
        try:
            page = dialog.content_stack.currentWidget()
            assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == tab
            assert page.get_view_state()[shown[0]] == shown[1]
        finally:
            _close(dialog)


def test_a_target_that_names_nothing_is_none():
    for target in ("card:", "card:no_such_card", "card:spotify_visualizer", "mode:", "mode:no_such_mode"):
        assert resolve_settings_launch_target(target) is None


# --- where it is not -----------------------------------------------------------------------------------------------------

def test_away_from_every_card_the_menu_is_the_one_without_the_row(saver):
    saver.put("weather")
    model = saver.click(ELSEWHERE)
    assert model.menuVisible and model.cardLabel == ""
    assert not _choose(model) and saver.targets == [] and model.menuVisible
    assert _row(saver.click()) and not _row(saver.click(ELSEWHERE))


def test_a_family_switched_off_or_a_mode_without_a_page_gives_no_row(saver):
    saver.put("weather")
    assert _row(model := saver.click())
    activation = dict(saver.settings.get("widgets.family_activation"))
    saver.settings.set("widgets.family_activation", {**activation, "weather": False})
    assert not _choose(model) and saver.targets == []                   # switched off under the open menu
    saver.manager.context_menus.refresh_all()
    assert model.menuVisible and not _row(model)
    assert not _row(saver.click())
    saver.settings.set("widgets.family_activation", activation)
    controller = saver.run_visualizer()
    assert _row(saver.click())
    controller.mode_id = "devcurve"                                     # not among the modes that are on
    assert not _row(saver.click())
    controller.mode_id = MODES[0]
    saver.settings.set("widgets.family_activation", {**activation, "media": False})     # the Visualizer needs Media
    assert not _row(saver.click())


def test_a_card_that_does_not_show_gives_no_row(saver):
    card = saver.put("weather")
    card.item.setProperty("fadeOpacity", 0.0)
    assert not _row(saver.click())
    card.item.setProperty("fadeOpacity", 1.0)
    assert _row(saver.click())
    saver.manager.displays[0].runtime.scene_controller.set_ordinary_widgets_covered(True)     # fullscreen Visualizer
    assert not _row(saver.click())


def test_the_row_turned_off_and_a_menu_that_holds_nothing_else(saver):
    saver.put("weather")
    saver.settings.set(HIDDEN_ROWS_KEY, ["card_settings"])
    assert not _row(saver.click()) and saver.click().menuVisible
    saver.settings.set(HIDDEN_ROWS_KEY, [row for row in CONTEXT_MENU_ROW_IDS if row != "card_settings"])
    assert _row(saver.click())
    assert not saver.click(ELSEWHERE).menuVisible                       # nothing to show: no empty frame


# --- on top, and on which display ----------------------------------------------------------------------------------------

def test_of_cards_over_each_other_the_one_painted_on_top_is_meant(saver):
    label = "{} Settings".format
    saver.put("weather")
    saver.put("clock2", at=(110.0, 110.0))
    assert _row(saver.click()) == label(get_widget_member_label("clock2"))
    saver.host(saver.manager.displays[0]).set_widget_stack_order(("clock2", "weather"))
    assert _row(saver.click()) == label(get_widget_member_label("weather"))
    saver.run_visualizer()                                              # its lane is over the cards'
    assert _row(saver.click()) == label(get_widget_member_label("spotify_visualizer"))
    osd = saver.put("system_audio_osd")
    osd.item.setParentItem(saver.host(saver.manager.displays[0])._foreground_host_item)       # the volume display's own
    osd.item.setZ(-1.0)
    assert _row(saver.click()) == label(get_widget_member_label("system_audio_osd"))
    host, under = saver.host(saver.manager.displays[0]), QPointF(150.0, 150.0)
    for card in host._live:
        for name in ("cardShellEnabled", "widgetGlowAdmitted", "widgetGlowOnClick"):
            card.item.setProperty(name, True)
    assert host.widget_glow_click_target_at(host._input_state, under) is osd                 # and so does a glow's click
    osd.item.setProperty("fadeOpacity", 0.0)                            # it shows for a moment only
    assert _row(saver.click()) == label(get_widget_member_label("spotify_visualizer"))


def test_the_card_belongs_to_the_display_that_was_clicked(saver):
    saver.put("weather", unit=0)
    saver.put("gmail", unit=1)
    first, second = saver.click(unit=0), saver.click(unit=1)
    assert _row(second) == f"{get_widget_member_label('gmail')} Settings"
    assert second.menuVisible and not first.menuVisible
    assert _choose(second) and saver.targets == ["card:gmail"]


# --- Edit, a pause and what the row must not cost ------------------------------------------------------------------------

def test_no_edit_has_the_row_and_none_loses_its_draft_to_it(saver, monkeypatch):
    saver.put("weather")
    model = saver.click()
    layout = saver.manager._quick_custom_layout_owner
    ended = []
    monkeypatch.setattr(saver.manager.layout_edit, "cancel", lambda *a, **k: ended.append(True) or True)
    with monkeypatch.context() as edit:
        edit.setattr(type(layout), "is_editing", property(lambda _self: True))
        assert not _choose(model)                                       # an Edit begun under the open menu
        for unit in (0, 1):                                             # nor on a display the Edit leaves out
            opened = saver.click(unit=unit)
            assert opened.menuVisible and not _row(opened) and not _choose(opened)
    assert ended == [] and saver.targets == []
    assert _row(saver.click())


def test_an_edit_that_does_not_end_keeps_settings_shut(saver, monkeypatch):
    monkeypatch.setattr(type(saver.manager._quick_custom_layout_owner), "is_active", property(lambda _self: True))
    monkeypatch.setattr(saver.manager.layout_edit, "cancel", lambda *a, **k: False)
    assert not open_settings_at(saver.manager, "card:weather") and saver.targets == []


def test_a_paused_saver_offers_it_too(saver):
    saver.put("weather")
    saver.manager.displays[0].runtime.scene_controller.set_ordinary_widgets_held(True)
    saver.manager.displays[0].runtime.scene_controller.set_paused_shield(True)
    assert _choose(saver.click()) and saver.targets == ["card:weather"]


def test_another_card_changes_one_label_and_builds_no_row_again(saver):
    """QML builds every row anew when the entries change; and the menu has its size when it opens, not after."""
    saver.put("weather")
    saver.put("clock", at=(400.0, 100.0))
    model = saver.click(ELSEWHERE)
    root = saver.manager.displays[0].runtime.scene_controller.scene_root
    rows = {item.property("modelData")["actionId"]: item for item in _all(root, "retainedContextMenuRow")}
    row, settings = rows[CARD_SETTINGS_ACTION], rows["settings"]
    column, surface = row.parentItem(), root.findChild(QQuickItem, "retainedContextMenuSurface")
    built, seen = [], []
    model.entriesChanged.connect(lambda: built.append(True))
    model.visibilityChanged.connect(lambda shown: seen.append(_row(model)) if shown else None)

    def drawn():
        column.ensurePolished()
        return row.isVisible(), surface.height(), settings.y()

    away = drawn()
    for point in (CARD, QPoint(420, 120)):
        saver.click(point)
        over = drawn()
        assert over[0] and over[1] - away[1] == over[2] - away[2] == row.height() > 0
        assert row.y() + row.height() == settings.y()                   # right above Settings
        saver.app.processEvents()
        assert drawn() == over
    saver.manager.context_menus.refresh_all()                    # a refresh under the open menu keeps its card
    assert _row(model) and drawn()[0]
    saver.click(ELSEWHERE)
    assert drawn() == away and built == []
    assert seen == ["Weather Settings", "Clock Settings", ""]


def _all(item, name):
    found = [item] if item.objectName() == name else []
    for child in item.childItems():
        found += _all(child, name)
    return found


# --- Settings and the previews -------------------------------------------------------------------------------------------

def test_settings_says_when_the_row_shows_and_its_preview_never_has_it(settings_manager, qt_app):
    from ui.onboarding.layout_page import LayoutPage

    page = LayoutPage(settings_manager)
    try:
        page.refresh()
        section = page.context_menu
        shown, told = section.preview.entries, section.note.text()
        assert shown and not any(entry.needs_card for entry in shown)
        section.checks["card_settings"].click()
        assert section.preview.entries == shown and section.note.text() != told             # the note tells of the row
        section.checks["card_settings"].click()
        assert section.note.text() == told
        for row_id, other in section.checks.items():
            if row_id != "card_settings":
                other.click()
        only_over_a_card = section.note.text()
        section.checks["card_settings"].click()
        assert section.preview.entries == () and section.note.text() != only_over_a_card
    finally:
        page.deleteLater()
        qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
