"""The saver's right-click menu as Settings (Layout, Context Menu) configures it.

One table of rows (``core.settings.context_menu_rows``), one composition (``build_quick_context_menu_entries``) for the
displays and the preview, and the owners the new rows route to: the layout slots' own load and the pause owner. Slots
are synthetic; nothing here names or counts a shipped preset.
"""
from __future__ import annotations

from itertools import combinations
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QBoxLayout, QWidget

from core.settings.context_menu_rows import (
    CONTEXT_MENU_ROW_IDS,
    CONTEXT_MENU_SECTIONS,
    HIDDEN_ROWS_KEY,
    hidden_context_menu_rows,
    with_context_menu_row,
)
from core.settings.layout_slots import describe_layout_slots
from engine.pause_owner import (
    MANUAL_RESUME_REASONS,
    PAUSE_AUTO_IDLE,
    PAUSE_MINIMIZED,
    PAUSE_SETTINGS_SESSION,
    PAUSE_USER,
)
from rendering.quick.context_menu import (
    CARD_SETTINGS_ACTION,
    PAUSE_ACTION,
    SELECT_LAYOUT_SLOT_ACTION,
    QuickContextMenuEntry,
    QuickContextMenuModel,
    QuickLayoutSlotMenuRows,
    build_quick_context_menu_entries,
)
from rendering.quick.context_menu_facts import StoredContextMenu
from tests._display_manager_doubles import bare_display_manager, bound_pause_owner, display_unit_double
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_PRESET_ROWS = (QuickContextMenuEntry("visualizer_preset", "One", payload="m:0", kind="choice", checked=True),
                QuickContextMenuEntry("visualizer_preset", "Two", payload="m:1", kind="choice"))
_SLOTS = {"version": 1, "slots": {
    "3": {"widgets": {"clock": {"enabled": True, "monitor": "2"}, "weather": {"enabled": True, "monitor": "1"},
                      "media": {"enabled": True, "monitor": "1"}, "shadows": {"enabled": True, "monitor": "9"}}},
    "1": {"widgets": {"clock": {"enabled": True, "monitor": "ALL"}, "weather": {"enabled": False, "monitor": "2"}}},
    "0": {"widgets": {}},
}}


def _menu(**changes) -> tuple[QuickContextMenuEntry, ...]:
    facts = dict(
        transition_names=("Crossfade", "Wipe"), current_transition="Wipe", random_enabled=False, random_selectable=True,
        visualizer_modes=(("m", "M"), ("n", "N")), current_visualizer="m", visualizer_available=True,
        dimming_enabled=True, interaction_mode_enabled=False, interaction_mode_locked=False, edit_mode_active=False,
        preset_entries=_PRESET_ROWS, layout_slot_entries=QuickLayoutSlotMenuRows().rows(_SLOTS),
    )
    return build_quick_context_menu_entries(**{**facts, **changes})


def _names(entries) -> list[str]:
    """Each entry by its label, a separator as ``-``."""
    return ["-" if entry.kind == "separator" else entry.label for entry in entries]


# --- the composition -----------------------------------------------------------------------------------------------------

def test_with_nothing_turned_off_the_menu_is_the_one_before_plus_the_approved_rows():
    before = [
        "Images", "-", "Change Transition", "Change Visualizer", "Select Preset", "-", "Settings",
        "Edit Widget Layout", "-", "Background Dimming", "Interaction Mode", "-", "Exit Screensaver"]
    entries = _menu()
    assert [name for name in _names(entries) if name not in ("Select Layout Slot", "Pause")] == before
    by_name = dict(zip(_names(entries), entries))
    assert [(by_name[name].action_id, by_name[name].kind, by_name[name].enabled, by_name[name].checked)
            for name in before if name != "-"] == [
        ("", "submenu", True, False), ("", "submenu", True, False), ("", "submenu", True, False),
        ("", "submenu", True, False), ("settings", "action", True, False), ("edit_layout", "action", True, False),
        ("toggle_dimming", "toggle", True, True), ("toggle_interaction", "toggle", True, False),
        ("exit", "action", True, False)]
    assert by_name["Select Preset"].children == _PRESET_ROWS
    assert by_name["Pause"] == QuickContextMenuEntry(PAUSE_ACTION, "Pause", glyph=by_name["Pause"].glyph)


def test_every_subset_keeps_the_order_and_only_separates_what_shows():
    """All on, all off, every single row off, every pair off and every single row alone."""
    everything = [entry for entry in _menu(card_row=True) if entry.kind != "separator"]
    every = set(CONTEXT_MENU_ROW_IDS)
    assert len(everything) == len(CONTEXT_MENU_ROW_IDS)
    subsets = [set(), every, *({row} for row in every), *(set(pair) for pair in combinations(every, 2)),
               *(every - {row} for row in every)]
    of_row = dict(zip(CONTEXT_MENU_ROW_IDS, everything))
    for hidden in subsets:
        entries = _menu(card_row=True, hidden_rows=frozenset(hidden))
        assert [entry for entry in entries if entry.kind != "separator"] == [
            of_row[row] for row in CONTEXT_MENU_ROW_IDS if row not in hidden]
        shown_sections = [sum(row.row_id not in hidden for row in section) for section in CONTEXT_MENU_SECTIONS]
        shown_sections = [count for count in shown_sections if count]
        runs = "".join("-" if entry.kind == "separator" else "r" for entry in entries)
        assert [len(run) for run in runs.split("-") if run] == shown_sections
        assert runs.count("-") == max(0, len(shown_sections) - 1)
    assert _menu(card_row=True, hidden_rows=frozenset(every)) == ()


def test_only_what_the_card_brings_goes_with_it():
    """The card's row and the separators that stand for it alone; what is left keeps one separator between sections."""
    others = ["settings", "layout", "pause"]
    for hidden in ([], others, [*others, "images", "transition", "visualizer", "preset", "layout_slot"]):
        with_row = _menu(card_row=True, hidden_rows=hidden)
        assert [entry for entry in with_row if not entry.needs_card] == list(_menu(hidden_rows=hidden))
        assert [entry.kind for entry in with_row if entry.needs_card and entry.kind != "separator"] == ["action"]


def test_the_cards_row_asks_for_the_card_and_for_nothing_without_one():
    asked = []
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1)
    model.set_action_handler(lambda action, payload: asked.append((action, payload)) or True)
    model.replace_entries(_menu(card_row=True))
    assert model.open_at(1.0, 1.0) and not model.requestAction(CARD_SETTINGS_ACTION, "", True) and asked == []
    model.set_card("weather", "Weather Settings")
    assert model.requestAction(CARD_SETTINGS_ACTION, "", True) and asked == [(CARD_SETTINGS_ACTION, "weather")]


def test_a_submenu_without_rows_is_left_out_and_editing_swaps_the_layout_row():
    names = _names(_menu(preset_entries=(), layout_slot_entries=()))
    assert "Select Preset" not in names and "Select Layout Slot" not in names
    names = _names(_menu(visualizer_available=False, layout_slot_entries=(), hidden_rows={"transition"}))
    assert names[:4] == ["Images", "-", "Settings", "Edit Widget Layout"]            # the whole section went
    editing = _menu(edit_mode_active=True)
    assert {"save_layout", "cancel_layout", "reset_layout"} <= {entry.action_id for entry in editing}
    hidden = {entry.action_id for entry in _menu(edit_mode_active=True, hidden_rows={"layout"})}
    assert not hidden & {"edit_layout", "save_layout", "cancel_layout", "reset_layout"}


def test_a_hidden_row_leaves_no_action_to_ask_for():
    routed = []
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1)
    model.set_action_handler(lambda action, payload: routed.append(action) or True)
    model.replace_entries(_menu(hidden_rows={"images", "dimming", "pause", "layout_slot"}))
    for action, payload in (("next", ""), ("toggle_dimming", ""), (PAUSE_ACTION, ""), (SELECT_LAYOUT_SLOT_ACTION, "1")):
        assert model.open_at(1.0, 1.0)
        assert model.requestAction(action, payload, True) is False
    assert routed == []
    assert model.requestAction("settings", "", True) is True and routed == ["settings"]


def test_an_open_menu_follows_at_once_a_hidden_one_at_its_next_open_and_an_empty_one_closes():
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1)
    rebuilt, visible = [], []
    model.entriesChanged.connect(lambda: rebuilt.append(True))
    model.visibilityChanged.connect(visible.append)
    model.replace_entries(_menu())
    model.replace_entries(_menu(hidden_rows={"images"}))
    assert rebuilt == []
    assert model.open_at(1.0, 1.0) and rebuilt == [True]
    model.replace_entries(_menu(hidden_rows={"images", "pause"}))
    assert rebuilt == [True, True]
    assert model.replace_entries(_menu(hidden_rows={"images", "pause"})) is False         # the same rows: nothing
    assert rebuilt == [True, True] and visible == [True]
    model.replace_entries(_menu(hidden_rows=frozenset(CONTEXT_MENU_ROW_IDS)))
    assert visible == [True, False]
    assert model.open_at(1.0, 1.0) is False                                               # nothing to show: no menu


# --- the stored value ----------------------------------------------------------------------------------------------------

def test_the_stored_rows_are_the_ones_turned_off_and_a_newer_versions_row_is_kept():
    stored = with_context_menu_row(None, "pause", False)
    stored = with_context_menu_row(stored, "images", False)
    assert stored == ["images", "pause"]                                                  # the menu's order
    assert hidden_context_menu_rows(stored) == {"images", "pause"}
    newer = with_context_menu_row(["a_later_row", "pause"], "exit", False)
    assert set(newer) == {"pause", "exit", "a_later_row"} and hidden_context_menu_rows(newer) == {"pause", "exit"}
    assert with_context_menu_row(newer, "pause", True) == ["exit", "a_later_row"]
    assert with_context_menu_row(stored, "pause", False) == stored                        # already so
    for malformed in (None, "images", 3, {}):
        assert hidden_context_menu_rows(malformed) == frozenset()
    with pytest.raises(ValueError):
        with_context_menu_row([], "no_such_row", False)


def test_a_store_that_never_chose_shows_every_row(settings_manager):
    assert hidden_context_menu_rows(settings_manager.get(HIDDEN_ROWS_KEY)) == frozenset()


# --- Select Layout Slot --------------------------------------------------------------------------------------------------

def test_the_slot_rows_are_the_saved_slots_in_the_keys_order_by_the_widgets_they_show():
    described = {slot.slot_id: slot for slot in describe_layout_slots(_SLOTS)}
    assert [slot.slot_id for slot in describe_layout_slots(_SLOTS)] == ["1", "3", "0"]
    assert len(described["1"].widgets) == 1 and described["1"].displays == ("ALL",)       # a widget turned off is not in
    assert len(described["3"].widgets) == 3 and described["3"].displays == ("1", "2")     # ``shadows`` is no widget
    assert described["3"].summary(widgets=1).endswith("+2")
    rows = QuickLayoutSlotMenuRows().rows(_SLOTS)
    assert [(row.action_id, row.payload, row.kind) for row in rows] == [
        (SELECT_LAYOUT_SLOT_ACTION, slot, "action") for slot in ("1", "3", "0")]
    for empty in (None, {}, {"slots": {}}, {"slots": {"1": None}}, {"slots": {"99": {"widgets": {}}}}):
        assert QuickLayoutSlotMenuRows().rows(empty) == ()


def test_the_slot_rows_are_built_again_only_for_other_slots_or_another_answer():
    rows = QuickLayoutSlotMenuRows()
    built = rows.rows(_SLOTS)
    assert rows.rows(_SLOTS) is built
    refused = rows.rows(_SLOTS, enabled=False)
    assert refused is not built and not any(row.enabled for row in refused)
    assert rows.rows(dict(_SLOTS), enabled=False) is not refused


def _asked(manager, entries, parent, unit=None):
    from engine.display_manager import DisplayManager

    unit = unit or display_unit_double(screen_index=0)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=parent)
    model.replace_entries(entries)
    model.set_action_handler(lambda action, payload: DisplayManager._handle_quick_context_action(
        manager, unit, action, payload))
    return model


def test_picking_a_slot_loads_it_through_the_number_keys_owner(settings_manager, qt_app, monkeypatch):
    manager = bare_display_manager(settings_manager=settings_manager)
    loads = []
    monkeypatch.setattr(manager, "_load_layout_slot", lambda slot_id: loads.append(slot_id) or True)
    parent = QObject()
    model = _asked(manager, _menu(), parent)
    assert model.requestAction(SELECT_LAYOUT_SLOT_ACTION, "3", True) is False             # not open
    assert model.open_at(1.0, 1.0)
    assert model.requestAction(SELECT_LAYOUT_SLOT_ACTION, "7", True) is False             # no such slot
    assert loads == []
    assert model.requestAction(SELECT_LAYOUT_SLOT_ACTION, "3", True) is True and loads == ["3"]
    assert not model.menuVisible
    model.close()
    assert model.requestAction(SELECT_LAYOUT_SLOT_ACTION, "3", True) is False             # a retired generation


def test_a_slot_emptied_under_the_menu_and_fullscreen_edit_are_refused_by_the_owner(settings_manager, qt_app):
    writes = []
    settings_manager.set("widgets.layout_slots", {"version": 1, "slots": {}})
    settings_manager.settings_changed.connect(lambda *change: writes.append(change))
    parent = QObject()
    for layout in (SimpleNamespace(is_fullscreen=False), SimpleNamespace(is_fullscreen=True)):
        manager = bare_display_manager(settings_manager=settings_manager, _quick_custom_layout_owner=layout)
        reloads = []
        manager.custom_layout_reload_requested.connect(lambda *request: reloads.append(request))
        model = _asked(manager, _menu(), parent)
        assert model.open_at(1.0, 1.0)
        assert model.requestAction(SELECT_LAYOUT_SLOT_ACTION, "3", True) is False
        assert reloads == []
    assert writes == []


# --- Pause ---------------------------------------------------------------------------------------------------------------

@pytest.fixture
def paused_manager(qt_app, settings_manager):
    """A manager with the engine's pause owner bound; ``menu()`` is what its Pause row composes."""
    from engine import display_manager as dm

    manager = bare_display_manager(settings_manager=settings_manager, _runtime_generation=1,
                                   _quick_custom_layout_owner=SimpleNamespace(is_active=False, is_editing=False))
    manager.attach_pause_owner(bound_pause_owner(manager))

    def menu():
        available, resumes = dm._pause_menu_row(manager)
        return _menu(pause_available=available, pause_resumes=resumes)

    return SimpleNamespace(manager=manager, owner=manager._pause_owner, menu=menu)


def _pause_row(entries) -> QuickContextMenuEntry:
    return next(entry for entry in entries if entry.action_id == PAUSE_ACTION)


def test_the_pause_row_does_nothing_under_the_screensaver_but_take_back_ones_own_pause(paused_manager):
    """Nor does the Pause glyph stand there doing nothing: the glyphs are held back, as under Settings."""
    from engine.pause_owner import PAUSE_SAVER

    owner, held = paused_manager.owner, paused_manager.manager._overlay_controls_refused
    assert not held()
    owner.set_reason(PAUSE_SAVER, True)
    assert _pause_row(paused_manager.menu()).enabled is False and held()
    owner.set_reason(PAUSE_USER, True)
    row = _pause_row(paused_manager.menu())
    assert row.enabled is True and "Resume" in row.label
    owner.manual_resume()
    owner.set_reason(PAUSE_SAVER, False)
    assert _pause_row(paused_manager.menu()).enabled is True and not held()


def test_the_pause_row_pauses_then_reads_resume_and_resumes(paused_manager):
    owner, parent = paused_manager.owner, QObject()
    assert "Pause" in _pause_row(paused_manager.menu()).label
    model = _asked(paused_manager.manager, paused_manager.menu(), parent)
    assert model.open_at(1.0, 1.0) and model.requestAction(PAUSE_ACTION, "", True) is True
    assert owner.reasons == {PAUSE_USER}
    for reason in MANUAL_RESUME_REASONS:
        owner.set_reason(reason, True)
        assert "Resume" in _pause_row(paused_manager.menu()).label
    model.replace_entries(paused_manager.menu())
    assert model.open_at(1.0, 1.0) and model.requestAction(PAUSE_ACTION, "", True) is True
    assert owner.reasons == frozenset() and not owner.paused                              # one resume ends them all


def test_the_pause_row_never_ends_the_settings_pause_and_does_nothing_without_an_owner(paused_manager):
    owner, manager, parent = paused_manager.owner, paused_manager.manager, QObject()
    owner.set_reason(PAUSE_AUTO_IDLE, True)
    before = paused_manager.menu()
    owner.set_reason(PAUSE_SETTINGS_SESSION, True)
    row = _pause_row(paused_manager.menu())
    assert row.enabled is False and "Pause" in row.label
    model = _asked(manager, before, parent)                                               # a menu from before the edge
    assert model.open_at(1.0, 1.0) and model.requestAction(PAUSE_ACTION, "", True) is False
    assert PAUSE_SETTINGS_SESSION in owner.reasons and owner.paused
    manager._pause_owner = None
    assert _pause_row(paused_manager.menu()).enabled is False


def test_the_pause_row_never_discards_an_open_edit(paused_manager):
    """A pause cancels an open Edit unsaved, so the row does nothing there, as P does."""
    manager, owner, parent = paused_manager.manager, paused_manager.owner, QObject()
    before = paused_manager.menu()
    manager._quick_custom_layout_owner = SimpleNamespace(is_active=True, is_editing=True)
    assert _pause_row(paused_manager.menu()).enabled is False
    model = _asked(manager, before, parent)
    assert model.open_at(1.0, 1.0) and model.requestAction(PAUSE_ACTION, "", True) is False
    assert not owner.paused


def test_the_menus_follow_every_change_of_the_pause_rows_answer_and_nothing_else(paused_manager, monkeypatch):
    """Also the ones without a paused edge: a user pause on top of a minimized one, and Settings over a user pause."""
    refreshes = []
    monkeypatch.setattr(paused_manager.manager, "_refresh_all_quick_context_menus", lambda: refreshes.append(True))
    owner = paused_manager.owner
    seen = []
    for reason, active in ((PAUSE_MINIMIZED, True), (PAUSE_USER, True), (PAUSE_AUTO_IDLE, True), (PAUSE_USER, False),
                           (PAUSE_SETTINGS_SESSION, True), (PAUSE_SETTINGS_SESSION, False)):
        refreshes.clear()
        owner.set_reason(reason, active)
        seen.append(len(refreshes))
    # edge, Resume, unchanged (still Resume), unchanged, Settings holds, unchanged (Minimize still does: nothing to pause)
    assert seen == [1, 1, 0, 0, 1, 0]


# --- a Settings edit on a running saver ----------------------------------------------------------------------------------

def test_a_row_turned_off_in_settings_leaves_every_menu_and_the_close_keeps_the_generation(frig, monkeypatch):
    m = frig
    m.rig.manager.set("widgets.layout_slots", _SLOTS)
    models = [unit.runtime.context_menu_model for unit in m.manager.displays]
    m.rig.open()
    before = [model.entries for model in models]
    m.rig.manager.set(HIDDEN_ROWS_KEY, with_context_menu_row(None, "images", False))
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_disabled
    for model, old in zip(models, before, strict=True):
        assert [entry["label"] for entry in old if "Images" in entry["label"]]
        assert model.entries == old[2:]                                                   # the row and its separator
    _close(m.rig)
    assert m.rig.stops == []                                                              # no rebuild for it
    # A write of the value already stored is no change: no menu is composed for it.
    from engine import display_manager as dm

    composed = []
    real = dm.build_quick_context_menu_entries
    monkeypatch.setattr(dm, "build_quick_context_menu_entries", lambda **facts: composed.append(True) or real(**facts))
    m.rig.manager.set(HIDDEN_ROWS_KEY, ["images"])
    _deliver()
    assert composed == []


def test_the_preview_composes_what_a_running_display_does(frig):
    """The same rows from the same store: a saver running without a Visualizer, not paused, not editing."""
    m = frig
    store = m.rig.manager
    store.set("widgets.layout_slots", _SLOTS)
    for hidden in ([], ["transition", "layout_slot", "interaction"], ["settings", "layout", "pause"]):
        store.set(HIDDEN_ROWS_KEY, hidden)
        m.manager._refresh_all_quick_context_menus()
        preview = [entry.as_dict() for entry in StoredContextMenu().read(store).entries]
        for unit in m.manager.displays:
            shown = [dict(entry) for entry in unit.runtime.context_menu_model.entries if not entry["needsCard"]]
            for entry in shown:                 # this rig binds no pause owner: the one run-only fact in the menu
                if entry["actionId"] == PAUSE_ACTION:
                    entry["enabled"] = True
            assert shown == preview


# --- the page ------------------------------------------------------------------------------------------------------------

@pytest.fixture
def page(settings_manager, qt_app):
    from ui.onboarding.layout_page import LayoutPage

    settings_manager.set("widgets.layout_slots", _SLOTS)
    page = LayoutPage(settings_manager)
    yield page
    page.deleteLater()
    qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_the_page_is_a_pill_of_the_layout_tab_and_a_click_is_one_write(page, settings_manager):
    assert "Context Menu" in [button.text() for button in page._section_buttons]
    section = page.context_menu
    assert list(section.checks) == list(CONTEXT_MENU_ROW_IDS) and all(c.isChecked() for c in section.checks.values())
    full = section.preview.entries
    writes = []
    settings_manager.settings_changed.connect(lambda key, _value: writes.append(key))
    section.checks["images"].click()
    assert writes == [HIDDEN_ROWS_KEY]
    assert hidden_context_menu_rows(settings_manager.get(HIDDEN_ROWS_KEY)) == {"images"}
    assert section.preview.entries == full[2:]                                            # shown at once
    section.show_all.click()
    assert section.preview.entries == full and settings_manager.get(HIDDEN_ROWS_KEY) == []
    assert not section.show_all.isEnabled()
    # A store changed elsewhere (an import, a reset): the page shows it when it refreshes, and writes nothing.
    settings_manager.set(HIDDEN_ROWS_KEY, ["exit"])
    writes.clear()
    page.refresh()
    assert not section.checks["exit"].isChecked() and writes == []


def test_the_page_says_what_an_empty_menu_means_and_which_rows_wait_for_something(page, settings_manager):
    section = page.context_menu
    settings_manager.set("widgets.layout_slots", {"version": 1, "slots": {}})
    page.refresh()
    assert "Select Layout Slot" in section.note.text()
    for check in section.checks.values():
        check.click()
    assert section.preview.entries == () and "Esc" in section.note.text()


def test_the_preview_is_inert(page, settings_manager, qt_app):
    """Pointing opens a submenu and lights rows; no click, on a row or in a submenu, writes or asks for anything."""
    preview = page.context_menu.preview
    preview.resize(preview.sizeHint())
    writes = []
    settings_manager.settings_changed.connect(lambda *change: writes.append(change))
    rows = list(zip(preview.entries, preview._row_rects()))
    assert rows
    for entry, rect in rows:
        for kind in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            spot = QPointF(rect.center())
            button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
            qt_app.sendEvent(preview, QMouseEvent(kind, spot, spot, button, button, Qt.KeyboardModifier.NoModifier))
        assert (preview.open_submenu is entry) is (entry.kind == "submenu")
        assert not preview.grab().isNull()
    assert writes == [] and preview.entries == tuple(entry for entry, _rect in rows)


def test_the_preview_stands_beside_the_rows_only_where_both_fit(page, qt_app):
    section = page.context_menu
    host = QWidget()
    section.setParent(host)
    wide = section._rows_group.sizeHint().width() + section.preview.sizeHint().width() + 200
    for width, direction in ((wide, QBoxLayout.Direction.LeftToRight),
                             (section.minimumSizeHint().width(), QBoxLayout.Direction.TopToBottom),
                             (wide, QBoxLayout.Direction.LeftToRight)):
        section.resize(width, 900)
        qt_app.sendPostedEvents()
        from PySide6.QtGui import QResizeEvent

        qt_app.sendEvent(section, QResizeEvent(section.size(), section.size()))
        assert section.columns.direction() == direction
