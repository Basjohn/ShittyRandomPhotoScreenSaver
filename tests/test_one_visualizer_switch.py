"""One switch turns the Visualizer on and off: ``widgets.spotify_visualizer.enabled``.

Until 28 Dec 2026 a second one stood above it ("Enable Visualizers") and the saver ran only with both on. Here: what an
older profile, saved layout, settings file or preset file holding the second one becomes (the Visualizer is on only where
it was shown, so no update brings one back), and that every way of turning it on gives a running Visualizer and every way
of turning it off ends it, with the page's tick saying the same.
"""
from __future__ import annotations

import json
import logging
from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, Qt

from core.settings import sst_io
from core.settings.layout_slots import apply_layout_slot, save_layout_slot
from core.settings.stored_values import thaw
from core.settings.visualizer_migrations import (
    PREFIX,
    find_legacy_visualizer_input,
    migrate_preset_section,
    migrate_visualizer_section,
)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_visualizer_presence_l3b import (  # noqa: F401  (vrig: fixture)
    REBUILD, _admit_at_start, _fresh_start_refuses, _running, _start_off, vrig,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

pytestmark = pytest.mark.qt

SWITCH = f"{PREFIX}.enabled"
SECOND = "visualizers_enabled"
#: (the switch that stays, the one that goes) as stored, None for a missing one, and whether the saver showed it. Both
#: were on by default.
PAIRS = [(True, True, True), (True, False, False), (False, True, False), (False, False, False),
         (None, True, True), (None, False, False), (True, None, True), (False, None, False), (None, None, True)]
IDS = [f"{kept}-{second}" for kept, second, _shown in PAIRS]


def _older(section, kept, second):
    older = {key: value for key, value in section.items() if key not in ("enabled", SECOND)}
    return {**older, **({} if kept is None else {"enabled": kept}), **({} if second is None else {SECOND: second})}


def _manager(folder):
    from core.settings.settings_manager import SettingsManager

    return SettingsManager(organization="OneSwitch", application="isolated", storage_base_dir=folder)


def _stored_by_an_older_version(folder, kept, second):
    """A profile whose one saved layout and whose cards of now were written by the version with both switches."""
    manager = _manager(folder)
    widgets = thaw(manager.get("widgets"))
    widgets["spotify_visualizer"] = _older(widgets["spotify_visualizer"], kept, second)
    if kept is not None:                                    # a layout holds what the section states
        widgets = save_layout_slot(widgets, "1")
    manager._settings.setValue("widgets", widgets)
    assert manager.flush(timeout=5.0)
    return manager


@pytest.fixture
def quiet(caplog):
    caplog.set_level(logging.WARNING)

    def check(manager):
        assert [record.getMessage() for record in caplog.records if "VIS_MIGRATION" in record.getMessage()] == []
        assert manager.visualizer_quarantine() == []
    return check


# --- old input -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("scope", ["", f"{PREFIX}."], ids=["section", "dotted"])
@pytest.mark.parametrize("kept, second, shown", PAIRS, ids=IDS)
def test_a_section_is_on_only_where_both_were(scope, kept, second, shown):
    older = {f"{scope}{key}": value for key, value in _older({"mode": "bubble"}, kept, second).items()}
    given = dict(older)
    once = migrate_visualizer_section(older)
    assert older == given
    assert bool(once.get(f"{scope}enabled", True)) is shown         # a missing one counts as it did: on
    assert find_legacy_visualizer_input(once) == [] and SECOND not in str(once)
    assert migrate_visualizer_section(once) == once


@pytest.mark.parametrize("kept, second, shown", PAIRS, ids=IDS)
def test_a_stored_profile_and_its_layouts_show_what_they_showed(qt_app, tmp_path, quiet, kept, second, shown):
    _stored_by_an_older_version(tmp_path, kept, second)
    manager = _manager(tmp_path)
    quiet(manager)
    assert manager.get(SWITCH) is shown
    if kept is not None:
        assert apply_layout_slot(manager.get("widgets"), "1")["spotify_visualizer"]["enabled"] is shown
    widgets = thaw(manager.get("widgets"))
    assert SECOND not in json.dumps(widgets)
    assert manager.flush(timeout=5.0)
    assert thaw(_manager(tmp_path).get("widgets")) == widgets       # the next start finds nothing to do


def test_a_visualizer_turned_on_after_the_update_stays_on(qt_app, tmp_path):
    _stored_by_an_older_version(tmp_path, True, False)
    manager = _manager(tmp_path)
    manager.set(SWITCH, True)
    manager.set("widgets", save_layout_slot(manager.get("widgets"), "2"))
    assert manager.flush(timeout=5.0)
    again = _manager(tmp_path)
    assert again.get(SWITCH) is True
    slots = {slot: apply_layout_slot(again.get("widgets"), slot)["spotify_visualizer"]["enabled"] for slot in "12"}
    assert slots == {"1": True, "2": True}


@pytest.mark.parametrize("second", (True, False))
def test_layouts_neither_bring_the_visualizer_back_nor_take_it_away_again(qt_app, tmp_path, second):
    """Three layouts, one of them without the Visualizer. Whoever had it off by the second switch finds it off whatever
    they load; one tick, and it is in the layouts that held it, as it was with two switches."""
    from core.settings.layout_slots import layout_slot_cards, stored_layout_slot

    manager = _manager(tmp_path)
    widgets = thaw(manager.get("widgets"))
    for slot, kept in (("1", True), ("2", False), ("3", True)):
        widgets["spotify_visualizer"] = _older(widgets["spotify_visualizer"], kept, second)
        widgets = save_layout_slot(widgets, slot)
    manager._settings.setValue("widgets", widgets)
    assert manager.flush(timeout=5.0)

    def loaded(current):
        return [apply_layout_slot(current.get("widgets"), slot)["spotify_visualizer"]["enabled"] for slot in "123"]

    after = _manager(tmp_path)
    assert after.get(SWITCH) is second
    assert loaded(after) == [second, False, second]
    shown = [any(card == "spotify_visualizer" for card, _section in layout_slot_cards(stored_layout_slot(after.get("widgets"), slot)))
             for slot in "123"]
    assert shown == [second, False, second]                     # what the menu says of a layout is what it did
    after.set(SWITCH, True)
    assert loaded(after) == [True, False, True]
    assert after.flush(timeout=5.0)
    assert loaded(_manager(tmp_path)) == [True, False, True]    # and the next start leaves them alone


def test_the_second_switch_is_refused_where_only_new_values_come():
    from core.settings.visualizer_migrations import LEGACY_VISUALIZER_KEYS

    assert SECOND in LEGACY_VISUALIZER_KEYS
    assert find_legacy_visualizer_input({SECOND: True}) and find_legacy_visualizer_input({f"{PREFIX}.{SECOND}": False})


@pytest.mark.parametrize("merge", (True, False))
@pytest.mark.parametrize("kept, second, shown", PAIRS[:4], ids=IDS[:4])
def test_an_older_settings_file_brings_what_it_showed(qt_app, tmp_path, quiet, merge, kept, second, shown):
    older = _stored_by_an_older_version(tmp_path / "older", kept, second)
    path = tmp_path / "older.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": thaw(older._settings.value("widgets"))}}),
                    encoding="utf-8")
    assert SECOND in path.read_text(encoding="utf-8")
    manager = _manager(tmp_path / "now")
    manager.set(SWITCH, not shown)
    assert sst_io.import_from_sst(manager, str(path), merge=merge)
    quiet(manager)
    assert manager.get(SWITCH) is shown
    assert apply_layout_slot(manager.get("widgets"), "1")["spotify_visualizer"]["enabled"] is shown
    assert SECOND not in json.dumps(thaw(manager.get("widgets")))


@pytest.mark.parametrize("second", (True, False))
def test_a_preset_file_never_turns_the_visualizer_on_or_off(second):
    from core.settings.visualizer_presets import resolve_preset_payload_settings

    values = {"mode": "bubble", "bubble_manual_floor": 0.27}
    section = migrate_preset_section("bubble", {**values, SECOND: second})
    assert not {"enabled", SECOND} & set(section)
    for payload in ({"settings": {**values, SECOND: second}},
                    {"snapshot": {"widgets": {"spotify_visualizer": {**values, SECOND: second}}}}):
        loaded = resolve_preset_payload_settings("bubble", payload)
        assert loaded["bubble_manual_floor"] == pytest.approx(0.27)
        assert not {"enabled", SECOND} & set(loaded)


def test_an_older_custom_preset_keeps_its_values_and_no_switch(qt_app, tmp_path, quiet):
    manager = _manager(tmp_path)
    manager.set(SWITCH, True)
    manager._settings.setValue("visualizer_custom_presets", {"bubble": {"bubble_manual_floor": 0.27, SECOND: False}})
    assert manager.flush(timeout=5.0)
    again = _manager(tmp_path)
    quiet(again)
    custom = again.get("visualizer_custom_presets")["bubble"]
    assert custom["bubble_manual_floor"] == pytest.approx(0.27) and not {"enabled", SECOND} & set(custom)
    assert again.get(SWITCH) is True


# --- on and off, each way a user has -------------------------------------------------------------------------------------

def _on_the_page(store, on, _folder):
    from ui.tabs.visualizers_tab import VisualizersTab

    tab = VisualizersTab(store)
    try:
        assert tab.vis_enabled_checkbox.isChecked() is not on
        tab.vis_enabled_checkbox.click()
        tab.flush_pending_changes()
    finally:
        tab.deleteLater()


def _in_guided_setup(store, on, _folder):
    from ui.onboarding.draft import SettingsDraft
    from ui.onboarding.selection_pages import VisualizerPage

    draft = SettingsDraft(store)
    page = VisualizerPage(draft)
    try:
        page.refresh()
        assert page.enabled.isChecked() is not on
        page.enabled.click()
        draft.commit()
    finally:
        page.deleteLater()


def _by_a_layout(store, on, _folder):
    widgets = thaw(store.get("widgets"))
    widgets["spotify_visualizer"]["enabled"] = on
    saved = save_layout_slot(widgets, "1")["layout_slots"]
    store.set("widgets", apply_layout_slot({**store.get("widgets"), "layout_slots": saved}, "1"))


def _by_a_settings_file(store, on, folder):
    # The Visualizer's section alone: a whole file also routes the cards to the screens of the machine it came from.
    section = {**thaw(store.get(PREFIX)), "enabled": on}
    path = folder / "settings.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": {"widgets": {"spotify_visualizer": section}}}),
                    encoding="utf-8")
    assert sst_io.import_from_sst(store, str(path), merge=True)


WAYS = [_on_the_page, _in_guided_setup, _by_a_layout, _by_a_settings_file]


@pytest.mark.parametrize("on", (True, False), ids=("on", "off"))
@pytest.mark.parametrize("way", WAYS, ids=lambda way: way.__name__.strip("_"))
def test_each_way_of_switching_is_what_the_saver_does(vrig, tmp_path, way, on):  # noqa: F811
    m = vrig
    if on:
        _start_off(m)
    else:
        assert _admit_at_start(m) is not None
    m.rig.open()
    way(m.rig.manager, on, tmp_path)
    _deliver()
    a_new_start_shows_it = not _fresh_start_refuses(m)
    _close(m.rig)
    assert a_new_start_shows_it is on
    if m.rig.stops:                                         # a whole file came in: the displays are built anew, a new start
        assert way is _by_a_settings_file and m.rig.stops == REBUILD
    else:
        assert (_running(m) is not None) is on


def test_the_menu_offers_the_visualizer_exactly_while_it_is_on(vrig):  # noqa: F811
    from rendering.quick.context_menu_facts import _stored_visualizer_facts
    from rendering.quick.context_menu import QuickPresetMenuRows

    store = vrig.rig.manager
    for on in (True, False):
        store.set(SWITCH, on)
        assert _stored_visualizer_facts(store, QuickPresetMenuRows())["visualizer_available"] is on


# --- the page's tick -----------------------------------------------------------------------------------------------------

@pytest.fixture
def tab(vrig):  # noqa: F811
    from ui.tabs.visualizers_tab import VisualizersTab

    vrig.rig.manager.set(SWITCH, True)
    built = VisualizersTab(vrig.rig.manager)
    yield built
    built.cancel_pending_changes()
    built.deleteLater()


def test_off_hides_everything_that_is_about_the_visualizer(tab):
    def place():
        QCoreApplication.processEvents()
        return tab.vis_enabled_checkbox.mapTo(tab, tab.vis_enabled_checkbox.rect().center()).y()

    tab.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    tab.resize(1000, 700)
    tab.show()
    below = (tab._visualizers_controls_container, tab._nothing_plays_row)
    stood = place()
    assert all(part.isVisibleTo(tab) for part in below)
    tab.vis_enabled_checkbox.click()
    assert not any(part.isVisibleTo(tab) for part in below)
    assert place() == stood                                         # it stays under the mouse
    assert tab.vis_enabled_checkbox.isVisibleTo(tab) and tab.prepare_ahead_checkbox.isVisibleTo(tab)
    tab.vis_enabled_checkbox.click()
    assert all(part.isVisibleTo(tab) for part in below)


def test_the_tick_follows_a_card_closed_elsewhere_and_a_later_save_leaves_it_closed(tab):
    store = tab._settings
    widgets = deepcopy(thaw(store.get("widgets")))
    widgets["spotify_visualizer"]["enabled"] = False                # as Edit stores a closed card
    store.set("widgets", widgets)
    assert not tab.vis_enabled_checkbox.isChecked() and not tab._visualizers_controls_container.isVisibleTo(tab)
    assert not tab._save_coalesce_pending                           # following it is no edit of this page
    tab._save_settings_now()
    assert store.get(SWITCH) is False
    store.set(SWITCH, True)
    assert tab.vis_enabled_checkbox.isChecked() and tab._visualizers_controls_container.isVisibleTo(tab)


def test_a_click_that_waits_to_be_saved_is_not_taken_back(tab):
    tab.vis_enabled_checkbox.click()
    tab._settings.set(f"{PREFIX}.when_nothing_plays", tab._settings.get(f"{PREFIX}.when_nothing_plays"))
    tab._on_store_changed("widgets", None)                          # any other write to the widgets
    assert not tab.vis_enabled_checkbox.isChecked()
    tab.flush_pending_changes()
    assert tab._settings.get(SWITCH) is False
