"""The page one edits and the chosen Visualizer have an owner each (operator, 24 Dec: "Right now you can fiddle with
visualizers then do other adjustments, leave and your visualizer mode swapped out when you come back").

The Visualizers tab holds the page's mode; ``widgets.spotify_visualizer.mode`` is the chosen Visualizer, the one the
saver shows, which Settings writes once, at its close, when a Visualizer's own page is showing. The trap: a save of the
page takes the mode whose preset and Custom it stores from the page, never from that key, or an edit lands in the chosen
Visualizer's Custom.

The real ``SettingsDialog`` and Visualizers tab, nothing visible, over a profile of the test's own. No authored preset name
or value is asserted.
"""
from __future__ import annotations

import time
from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QApplication

from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.layout_slots import save_layout_slot
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import thaw
from core.settings.visualizer_mode_registry import (
    build_visualizer_mode_activation,
    resolve_effective_mode,
    visualizer_setting_slice,
)
from core.settings.visualizer_mode_settings import Slider, require_mode_settings
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY, get_custom_preset_index
from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS
from core.settings.visualizer_view_orbit import visualizer_view_keys
from tests._invisible_windows import keep_off_screen
from tests.test_settings_bucket_reopen_real_dialog import _close, _dialog, _page
from ui.settings_launch_targets import make_studio_launch_target
from ui.studio.settings_link import VisualizerSettingsStore

pytestmark = pytest.mark.qt

MODES = ("bubble", "extruded_bubble", "shockwave_grid", "spectrum")
SECTION = "widgets.spotify_visualizer"
MODE_KEY = f"{SECTION}.mode"
#: (the chosen Visualizer, the one whose page is edited): a mode with Rainbow each way round, a framed camera, Bubble's own
#: controls.
PAIRS = (("spectrum", "bubble"), ("bubble", "spectrum"), ("spectrum", "shockwave_grid"), ("bubble", "extruded_bubble"))


@pytest.fixture
def profile(tmp_path):
    """``profile(chosen_mode, on_custom=...)``: a manager whose chosen Visualizer is ``chosen_mode``, every mode of the
    test on and on Custom (or on its first curated preset). ``slot``: section values layout slot 1 holds instead."""
    QApplication.instance() or QApplication([])
    built = []

    def build(chosen_mode, *, on_custom=True, name="two_owners", slot=None):
        manager = SettingsManager(application=name, storage_base_dir=tmp_path / name)
        config = deepcopy(require_canonical_default(SECTION))
        config.update({"enabled": True, "visualizers_enabled": True, "mode": chosen_mode,
                       "mode_activation": build_visualizer_mode_activation(MODES)})
        config.update({f"preset_{mode}": get_custom_preset_index(mode) if on_custom else 0 for mode in MODES})
        widgets = thaw(manager.get("widgets", {}))
        widgets["spotify_visualizer"] = config
        for family in ("media", "visualizers"):
            widgets = set_widget_family_activated(widgets, family, True)
        if slot is not None:
            held = save_layout_slot({**widgets, "spotify_visualizer": {**config, **slot}}, "1")
            widgets = {**held, "spotify_visualizer": config}
        manager.set("widgets", widgets)
        manager.set("sources.folders", [str(tmp_path)])
        built.append(manager)
        return manager
    yield build
    for manager in built:
        assert manager.flush(timeout=5.0)


@pytest.fixture
def opened(profile):
    """``opened(chosen_mode, page_mode, ...)`` -> (dialog, tab, manager): Settings on ``page_mode``'s own page, reached by
    its pill, while ``chosen_mode`` is the chosen Visualizer. The dialogs are closed at the end."""
    dialogs = []

    def build(chosen_mode, page_mode=None, **options):
        manager = profile(chosen_mode, **options)
        dialog = _dialog(manager)
        dialogs.append(dialog)
        _page(dialog, "visualizers")
        tab = dialog.visualizers_tab
        if page_mode is not None:
            tab._mode_pills[page_mode].click()
            assert tab.get_view_state() == {"page": "mode", "mode_id": page_mode}
        return dialog, tab, manager
    yield build
    for dialog in dialogs:
        try:
            _close(dialog)
        except RuntimeError:                    # closed by the test
            pass


def _slice(manager, mode):
    return {key: thaw(value) for key, value in manager.get(SECTION).items() if visualizer_setting_slice(key) == mode}


def _custom(manager, mode):
    return thaw((manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {}).get(mode))


def _state(manager, mode):
    """All that is the mode's own: its slice, its preset slot and its Custom entry."""
    return _slice(manager, mode), manager.get(f"{SECTION}.preset_{mode}"), _custom(manager, mode)


def _moved_slider(mode, values):
    """One of the mode's sliders (never a view key) and an admitted value it does not have in ``values``."""
    view = set(visualizer_view_keys(mode))
    control = next(control for control in require_mode_settings(mode).controls
                   if isinstance(control, Slider) and control.key not in view)
    for fraction in (0.3, 0.7):
        moved = control.admit(control.low + (control.high - control.low) * fraction, values[control.key])
        if moved != values[control.key]:
            return control.key, moved
    raise AssertionError(f"{control.key} has no second value")


def _edit(store):
    """The values of the page with one of the mode's sliders moved; the key moved."""
    values = dict(store.snapshot())
    key, moved = _moved_slider(store._mode, values)
    return {**values, key: moved}, key


def _controls(tab, mode):
    """What the page's controls hold, which is what they show."""
    from ui.tabs.media.bubble_settings_binding import collect_bubble_mode_settings
    from ui.tabs.media.spec_mode_builder import collect_spec_mode_settings
    values = collect_bubble_mode_settings(tab) if mode == "bubble" else collect_spec_mode_settings(tab, mode)
    return {control.key: values[control.key] for control in require_mode_settings(mode).controls
            if control.key in values}


def _move_on_the_page(tab, mode):
    """A control of the page moved (its value cache holds the new value), not saved yet; the key and the value."""
    from ui.tabs.media.spec_mode_builder import load_spec_mode_settings
    values, key = _edit(VisualizerSettingsStore(tab, mode))
    tab._loading = True
    try:
        load_spec_mode_settings(tab, mode, values)
    finally:
        tab._loading = False
    return key, values[key]


# --------------------------------------------------------------------------- the trap: whose Custom an edit is stored in

def _debounced(tab, mode):
    from PySide6.QtTest import QTest
    key, value = _move_on_the_page(tab, mode)
    tab._save_settings()
    assert tab._save_coalesce_pending
    deadline = time.monotonic() + 10.0
    while tab._save_coalesce_pending and time.monotonic() < deadline:
        QTest.qWait(20)
    assert not tab._save_coalesce_pending, "the delayed save never came"
    return key, value


def _immediate(tab, mode):
    key, value = _move_on_the_page(tab, mode)
    tab._save_settings_now()
    return key, value


def _leaving_the_page(tab, mode):
    """An edit still waiting for the store when another page is chosen."""
    key, value = _move_on_the_page(tab, mode)
    tab._save_settings()
    tab._setup_pill.click()
    tab.flush_pending_changes()
    tab._mode_pills[mode].click()
    return key, value


def _studio(tab, mode):
    store = VisualizerSettingsStore(tab, mode)
    values, key = _edit(store)
    assert store.commit(values, frozenset((key,)))[key] == values[key]
    return key, values[key]


def _studio_save_current(tab, mode):
    key, value = _move_on_the_page(tab, mode)
    VisualizerSettingsStore(tab, mode).save_current()
    return key, value


SAVES = {"debounced": _debounced, "immediate": _immediate, "leaving the page": _leaving_the_page, "studio": _studio,
         "studio save": _studio_save_current}


@pytest.mark.parametrize("save", SAVES)
@pytest.mark.parametrize("chosen_mode, page_mode", PAIRS)
def test_an_edit_lands_in_the_shown_pages_own_custom_while_another_visualizer_is_chosen(opened, chosen_mode, page_mode,
                                                                                      save):
    _dialog_, tab, manager = opened(chosen_mode, page_mode)
    others = {mode: _state(manager, mode) for mode in MODES if mode != page_mode}

    key, value = SAVES[save](tab, page_mode)

    assert _custom(manager, page_mode)[key] == value and _slice(manager, page_mode)[key] == value
    assert _custom(manager, page_mode)["mode"] == page_mode                 # the entry names its own mode
    assert {mode: _state(manager, mode) for mode in others} == others       # no other mode's values or Custom moved
    assert manager.get(MODE_KEY) == chosen_mode
    assert tab.get_view_state() == {"page": "mode", "mode_id": page_mode}


@pytest.mark.parametrize("chosen_mode, page_mode", PAIRS)
def test_what_an_edit_stores_does_not_depend_on_which_visualizer_is_chosen(opened, chosen_mode, page_mode):
    """The same edits of one page with the page's own mode chosen, and with another: the mode's slice, preset and Custom
    entry are the same."""
    stored = []
    for name, running in (("own", page_mode), ("another", chosen_mode)):
        _dialog_, tab, manager = opened(running, page_mode, name=name)
        _studio(tab, page_mode)
        stored.append(_state(manager, page_mode))
    assert stored[0] == stored[1]


@pytest.mark.parametrize("chosen_mode, page_mode", PAIRS)
def test_customs_own_store_is_the_shown_pages(opened, chosen_mode, page_mode):
    """Move To Custom, leaving Custom for a curated preset and coming back, with another Visualizer chosen: each works
    on the page's mode, and the page stays the page."""
    _dialog_, tab, manager = opened(chosen_mode, page_mode, on_custom=False)
    others = {mode: _state(manager, mode) for mode in MODES if mode != page_mode}
    slider = tab._get_visualizer_preset_slider(page_mode)
    custom = slider.custom_index()

    def settled():
        tab.flush_pending_changes()
        assert {mode: _state(manager, mode) for mode in others} == others
        assert manager.get(MODE_KEY) == chosen_mode
        assert tab.get_view_state() == {"page": "mode", "mode_id": page_mode}
        return manager.get(f"{SECTION}.preset_{page_mode}")

    slider._move_to_custom()
    assert settled() == custom and _custom(manager, page_mode)
    key, value = _studio(tab, page_mode)
    assert settled() == custom and _custom(manager, page_mode)[key] == value

    slider._slider.setValue(0)                          # as the user moves it: Custom is snapshotted, the preset applied
    assert settled() == 0 and _custom(manager, page_mode)[key] == value
    slider._slider.setValue(custom)                     # and back: Custom restored
    assert settled() == custom
    assert _slice(manager, page_mode)[key] == value and _custom(manager, page_mode)[key] == value


@pytest.mark.parametrize("chosen_mode, page_mode", PAIRS)
def test_a_held_studio_draft_is_the_shown_pages(opened, chosen_mode, page_mode):
    """A Studio edit on a curated preset is held, then dropped or placed in Custom: the chosen one never enters."""
    _dialog_, tab, manager = opened(chosen_mode, page_mode, on_custom=False)
    before = {mode: _state(manager, mode) for mode in MODES}
    store = VisualizerSettingsStore(tab, page_mode)
    values, key = _edit(store)
    assert store.commit(values, frozenset((key,)))[key] == values[key]      # the draft shows the edit
    assert store.holds_draft() and {mode: _state(manager, mode) for mode in MODES} == before
    store.discard_draft()
    assert {mode: _state(manager, mode) for mode in MODES} == before

    store.commit(values, frozenset((key,)))
    store.draft_to_custom()
    assert _custom(manager, page_mode)[key] == values[key]
    assert {mode: _state(manager, mode) for mode in MODES if mode != page_mode} == {
        mode: state for mode, state in before.items() if mode != page_mode}
    assert manager.get(MODE_KEY) == chosen_mode


@pytest.mark.parametrize("chosen_mode, page_mode", [pair for pair in PAIRS if visualizer_view_keys(pair[1])])
def test_a_saved_camera_is_the_shown_pages(opened, chosen_mode, page_mode):
    """The Studio's Save Camera and a lens edit write the page's own view, and Custom's home, never the chosen one's."""
    from core.settings.framed_camera import spec_for_mode
    _dialog_, tab, manager = opened(chosen_mode, page_mode)
    _immediate(tab, page_mode)                                              # Custom has its entry
    others = {mode: _state(manager, mode) for mode in MODES if mode != page_mode}
    store, camera = VisualizerSettingsStore(tab, page_mode), spec_for_mode(page_mode)
    values = dict(store.snapshot())
    fov = camera.key("camera_fov")
    low, high = camera.fov_range
    values[fov] = require_mode_settings(page_mode).control(fov).admit(
        low + (high - low) * (0.3 if values[fov] > (low + high) / 2 else 0.7), values[fov])
    store.commit(values, frozenset((fov,)))
    assert _custom(manager, page_mode)[fov] == values[fov] == _slice(manager, page_mode)[fov]
    assert store.save_camera(dict(store.snapshot()))
    assert {mode: _state(manager, mode) for mode in others} == others
    assert manager.get(MODE_KEY) == chosen_mode


# --------------------------------------------------------------------------- a page looked at keeps what it shows

def _another_pages_preset_moved(_dialog_, tab, other):
    tab._mode_pills[other].click()
    row = tab._get_visualizer_preset_slider(other)
    for index in (row.custom_index(), 0):                   # away, and back: leaving Custom fills the pages again
        row._slider.setValue(index)
        tab.flush_pending_changes()


def _a_display_switched(dialog, _tab, _other):
    dialog._reload_all_tab_settings(keep_pages=True)


@pytest.mark.parametrize("fill", [_another_pages_preset_moved, _a_display_switched])
@pytest.mark.parametrize("chosen_mode, page_mode", PAIRS)
def test_a_page_looked_at_keeps_its_own_presets_values_when_the_pages_are_filled_again(opened, chosen_mode, page_mode,
                                                                                       fill):
    """On a curated preset the page shows the preset's values and the store may hold others under them. A page filled
    without its own preset showed the stored ones beside the preset's name, and Move To Custom kept them."""
    dialog, tab, manager = opened(chosen_mode, page_mode, on_custom=False)
    shown = _controls(tab, page_mode)
    key, other_value = _moved_slider(page_mode, shown)
    manager.set(f"{SECTION}.{key}", other_value)
    before = _state(manager, page_mode)
    fill(dialog, tab, chosen_mode)
    tab._mode_pills[page_mode].click()
    assert _controls(tab, page_mode) == shown and _state(manager, page_mode) == before

    tab._get_visualizer_preset_slider(page_mode)._move_to_custom()
    tab.flush_pending_changes()
    custom, view = _custom(manager, page_mode), set(visualizer_view_keys(page_mode))
    assert custom[key] == shown[key]
    assert [name for name in shown if name in custom and name not in view and custom[name] != shown[name]] == []


# --------------------------------------------------------------------------- when the chosen Visualizer changes

def _watch_section(manager):
    """(the keys of each committed write that touched the Visualizer section or Custom, the function that stops it)."""
    batches = []

    def seen(keys, _previous=None):
        touched = sorted(key for key in keys if key == "widgets" or key.startswith((SECTION, VISUALIZER_CUSTOM_STORAGE_KEY)))
        if touched:
            batches.append(touched)
    return batches, manager.observe_store_changes(seen)


def _elsewhere(manager):
    """The stored state no close may touch: every mode's own values, preset and Custom."""
    return {mode: _state(manager, mode) for mode in MODES}


def test_looking_through_the_pages_writes_nothing(opened):
    _dialog_, tab, manager = opened("bubble")
    writes, stop = _watch_section(manager)
    for mode in ("spectrum", "shockwave_grid", "bubble", "extruded_bubble"):
        tab._mode_pills[mode].click()
        assert tab.get_view_state() == {"page": "mode", "mode_id": mode}
    tab._setup_pill.click()
    tab._fullscreen_pill.click()
    tab.flush_pending_changes()
    stop()
    assert writes == [] and manager.get(MODE_KEY) == "bubble"


def test_closing_on_another_visualizers_page_chooses_it_with_one_write(opened):
    dialog, _tab, manager = opened("bubble", "spectrum")
    before, section = _elsewhere(manager), manager.get(SECTION)
    writes, stop = _watch_section(manager)
    dialog.close()
    assert manager.get(MODE_KEY) == "spectrum" and _elsewhere(manager) == before
    assert len(writes) == 1
    after = manager.get(SECTION)
    moved = {key for key in {*section, *after} if section.get(key) != after.get(key)}
    assert "mode" in moved and moved <= {"mode", *ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS}
    dialog.close()                                          # the session closes the dialog a second time before its end
    stop()
    assert len(writes) == 1


def test_it_is_stored_before_the_dialog_reports_its_end(opened):
    """The session works out its changes from the dialog's end on, and another process may read the file then."""
    dialog, _tab, manager = opened("bubble", "spectrum")
    keep_off_screen(dialog)
    dialog.show()
    at_the_end = []
    dialog.finished.connect(lambda _result: at_the_end.append(manager.get(MODE_KEY)))
    assert dialog.close()
    assert at_the_end == ["spectrum"]


def test_an_edit_made_right_before_the_close_goes_with_its_page(opened):
    dialog, tab, manager = opened("bubble", "spectrum")
    key, value = _move_on_the_page(tab, "spectrum")
    tab._save_settings()
    assert tab._save_coalesce_pending
    dialog.close()
    assert _custom(manager, "spectrum")[key] == value == _slice(manager, "spectrum")[key]
    assert manager.get(MODE_KEY) == "spectrum"


def test_closing_on_the_chosen_ones_page_writes_nothing(opened):
    dialog, tab, manager = opened("bubble", "spectrum")
    tab._mode_pills["bubble"].click()
    writes, stop = _watch_section(manager)
    dialog.close()
    stop()
    assert writes == [] and manager.get(MODE_KEY) == "bubble"


def _to_setup(_dialog_, tab):
    tab._setup_pill.click()


def _to_fullscreen(_dialog_, tab):
    tab._fullscreen_pill.click()


def _to_another_tab(dialog, _tab):
    _page(dialog, "display")


def _visualizers_off(_dialog_, tab):
    tab.visualizers_enabled.setChecked(False)
    assert tab.get_view_state()["page"] == "mode"          # the page stays the stack's current one, hidden


def _into_guided_setup(dialog, _tab):
    dialog.run_guided_setup()
    assert dialog._guided_setup_panel is not None


@pytest.mark.parametrize("leave", [_to_setup, _to_fullscreen, _to_another_tab, _visualizers_off, _into_guided_setup])
def test_closing_anywhere_else_leaves_the_chosen_one(opened, leave):
    dialog, tab, manager = opened("bubble", "spectrum")
    leave(dialog, tab)
    tab.flush_pending_changes()                             # Enable Visualizers is a save of the page
    before = _elsewhere(manager)
    dialog.close()
    assert manager.get(MODE_KEY) == "bubble" and _elsewhere(manager) == before


# --------------------------------------------------------------------------- a dialog that is not closed in order

def test_a_dialog_that_goes_without_closing_leaves_the_chosen_one(opened):
    dialog, _tab, manager = opened("bubble", "spectrum")
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert manager.get(MODE_KEY) == "bubble"


def _stored_edit_and_choice(dialog, tab, manager, end):
    key, value = _move_on_the_page(tab, "spectrum")
    tab._save_settings()
    end(dialog)
    return _custom(manager, "spectrum")[key] == value, manager.get(MODE_KEY)


def test_a_logoff_saves_the_edits_and_leaves_the_chosen_one(opened):
    """Windows ends the session: Qt says so (``aboutToQuit``) and then closes every window."""
    dialog, tab, manager = opened("bubble", "spectrum")

    def end(dialog):
        assert QApplication.instance().aboutToQuit.disconnect(dialog._on_application_ending)      # it was listening
        dialog._on_application_ending()
        dialog.close()
    assert _stored_edit_and_choice(dialog, tab, manager, end) == (True, "bubble")


def test_the_terminal_exit_saves_the_edits_and_leaves_the_chosen_one(opened, monkeypatch):
    """The tray's Exit over open Settings: the engine closes the dialog itself."""
    import engine.runtime_destruction as runtime_destruction
    from engine import engine_lifecycle
    from engine.screensaver_engine import EngineState, ScreensaverEngine
    monkeypatch.setattr(runtime_destruction, "request_application_quit", lambda reason: None)
    dialog, tab, manager = opened("bubble", "spectrum")
    engine = ScreensaverEngine()
    engine._state = EngineState.STOPPED
    engine._settings_dialog_active, engine._active_settings_dialog = True, dialog
    assert _stored_edit_and_choice(dialog, tab, manager, lambda _dialog_: engine_lifecycle.stop(engine, exit_app=True)) == (
        True, "bubble")


# --------------------------------------------------------------------------- the other ways it changes

def test_the_chosen_ones_substitute_takes_its_place_when_it_is_disabled(opened):
    _dialog_, tab, manager = opened("spectrum", "bubble")
    tab._setup_pill.click()
    tab._mode_admission_checkboxes["spectrum"].setChecked(False)
    activation = build_visualizer_mode_activation([mode for mode in MODES if mode != "spectrum"])
    expected, substituted = resolve_effective_mode("spectrum", activation)
    assert substituted and manager.get(MODE_KEY) == expected
    assert [mode for mode, pill in tab._mode_pills.items() if pill.marked()] == [expected]


def test_disabling_the_mode_one_looked_at_leaves_the_chosen_one(opened):
    dialog, tab, manager = opened("spectrum", "bubble")
    tab._setup_pill.click()
    tab._mode_admission_checkboxes["bubble"].setChecked(False)
    assert manager.get(MODE_KEY) == "spectrum"
    dialog.close()
    assert manager.get(MODE_KEY) == "spectrum"


def test_guided_setups_choice_stands_and_the_tab_opens_on_it(opened):
    """Guided Setup over an earlier page of the tab: what it stored is the chosen one, at a close right after it and at
    the tab's next entry."""
    dialog, tab, manager = opened("bubble", "spectrum")
    _page(dialog, "display")
    dialog.run_guided_setup()
    manager.set(MODE_KEY, "shockwave_grid")
    dialog._end_guided_setup()
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "shockwave_grid"}
    dialog.close()
    assert manager.get(MODE_KEY) == "shockwave_grid"


def test_another_modes_rainbow_leaves_the_chosen_ones_mirror(opened):
    """The shared Rainbow keys are the chosen Visualizer's; an edit of another page's Rainbow keeps to its own."""
    _dialog_, tab, manager = opened("bubble", "spectrum")
    mirror = tuple(manager.get(SECTION)[key] for key in ("rainbow_enabled", "rainbow_speed"))
    store = VisualizerSettingsStore(tab, "spectrum")
    values = dict(store.snapshot())
    values["spectrum_rainbow_enabled"] = not mirror[0]
    store.commit(values, frozenset(("spectrum_rainbow_enabled",)))
    section = manager.get(SECTION)
    assert section["spectrum_rainbow_enabled"] is (not mirror[0])
    assert tuple(section[key] for key in ("rainbow_enabled", "rainbow_speed")) == mirror
    assert mirror == (section["bubble_rainbow_enabled"], section["bubble_rainbow_speed"])


# --------------------------------------------------------------------------- chosen elsewhere while Settings is open

def _slot_applied(dialog, _manager):
    layout = _page(dialog, "layout")
    layout.arrange_toggle.setChecked(True)
    layout._open_arrange(True)
    assert layout.arrange.load_slot("1") and layout.arrange.apply()
    return "spectrum"


def _slot_undone(dialog, manager):
    _slot_applied(dialog, manager)
    assert dialog._settings_undo.undo()
    return "bubble"


def _the_savers_own_change(dialog, manager):
    """A double click on the card, finished by the engine after Settings opened."""
    _page(dialog, "display")
    manager.set(MODE_KEY, "shockwave_grid")
    return "shockwave_grid"


def _to_nothing(_dialog_, _tab):
    pass


def _to_a_third_page(_dialog_, tab):
    tab._mode_pills["extruded_bubble"].click()


@pytest.mark.parametrize("chosen_by", [_slot_applied, _slot_undone, _the_savers_own_change])
@pytest.mark.parametrize("left_on", [_to_nothing, _to_a_third_page, _to_setup, _to_fullscreen])
def test_what_was_chosen_elsewhere_is_the_page_the_tab_opens_on_and_stands_at_the_close(opened, left_on, chosen_by):
    """The page left before it is no answer to it: on that page a close undid the choice, and nobody had clicked."""
    dialog, tab, manager = opened("bubble", slot={"mode": "spectrum"})
    left_on(dialog, tab)
    expected = chosen_by(dialog, manager)
    assert manager.get(MODE_KEY) == expected
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": expected}
    assert [mode for mode, pill in tab._mode_pills.items() if pill.marked()] == [expected]
    dialog.close()
    assert manager.get(MODE_KEY) == expected


def test_what_was_chosen_elsewhere_while_a_page_shows_stands_until_a_page_is_opened(opened):
    dialog, _tab, manager = opened("bubble", "spectrum")
    manager.set(MODE_KEY, "shockwave_grid")
    dialog.close()
    assert manager.get(MODE_KEY) == "shockwave_grid"


def test_a_page_put_back_for_a_switched_display_is_not_one_the_user_opened(opened):
    dialog, tab, manager = opened("bubble", "spectrum")
    manager.set(MODE_KEY, "shockwave_grid")
    dialog._reload_all_tab_settings(keep_pages=True)
    assert tab.get_view_state() == {"page": "mode", "mode_id": "spectrum"}
    dialog.close()
    assert manager.get(MODE_KEY) == "shockwave_grid"


@pytest.mark.parametrize("again", ["spectrum", "extruded_bubble"])
def test_a_page_opened_after_it_is_chosen_by_the_close(opened, again):
    dialog, tab, manager = opened("bubble", "spectrum")
    manager.set(MODE_KEY, "shockwave_grid")
    tab._mode_pills[again].click()
    assert [mode for mode, pill in tab._mode_pills.items() if pill.marked()] == ["shockwave_grid"]
    dialog.close()
    assert manager.get(MODE_KEY) == again


def test_disabling_the_chosen_one_is_the_tabs_own_doing(opened):
    """Its substitute is stored by the tab itself: the page left still comes back, and a page opened then is chosen."""
    dialog, tab, manager = opened("spectrum")
    tab._setup_pill.click()
    tab._mode_admission_checkboxes["spectrum"].setChecked(False)
    substitute = manager.get(MODE_KEY)
    _page(dialog, "display")
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "setup"}
    page = next(mode for mode in MODES if mode not in ("spectrum", substitute))
    tab._mode_pills[page].click()
    dialog.close()
    assert manager.get(MODE_KEY) == page


def _to_a_launch_targets_page(dialog, monkeypatch, mode):
    """The Studio glyph on a card, asked of open Settings (the Studio itself stays shut)."""
    monkeypatch.setattr(dialog, "open_initial_studio", lambda: None)
    assert dialog.navigate_to_launch_target(make_studio_launch_target(mode, {}))


def test_a_launch_targets_page_comes_back_until_another_is_chosen_elsewhere(opened, monkeypatch):
    dialog, tab, manager = opened("bubble")
    _to_a_launch_targets_page(dialog, monkeypatch, "extruded_bubble")
    _page(dialog, "display")
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "extruded_bubble"}
    expected = _the_savers_own_change(dialog, manager)
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": expected}
    dialog.close()
    assert manager.get(MODE_KEY) == expected


def test_a_launch_target_asked_for_after_it_is_chosen_by_the_close(opened, monkeypatch):
    dialog, tab, manager = opened("bubble")
    _the_savers_own_change(dialog, manager)
    _to_a_launch_targets_page(dialog, monkeypatch, "extruded_bubble")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "extruded_bubble"}
    dialog.close()
    assert manager.get(MODE_KEY) == "extruded_bubble"


def test_a_page_put_back_right_after_an_edit_saves_the_edit_first(opened):
    """``restore_view_state`` opens its page as a load, during which no save runs: the waiting one went with the page."""
    _dialog_, tab, manager = opened("bubble", "spectrum")
    key, value = _move_on_the_page(tab, "spectrum")
    tab._save_settings()
    assert tab._save_coalesce_pending
    tab.restore_view_state({"page": "mode", "mode_id": "extruded_bubble"})
    tab.flush_pending_changes()
    assert _custom(manager, "spectrum")[key] == value == _slice(manager, "spectrum")[key]


def test_a_visualizer_a_slot_switched_off_stays_off_at_the_tabs_next_save(opened):
    """The tab's Enable Beat Visualizer was read before the slot; a save writes what it shows."""
    dialog, tab, manager = opened("bubble", slot={"enabled": False})
    assert tab.vis_enabled_checkbox.isChecked()
    _slot_applied(dialog, manager)
    assert manager.get(f"{SECTION}.enabled") is False
    _page(dialog, "visualizers")
    assert not tab.vis_enabled_checkbox.isChecked()
    tab._save_settings_now()
    assert manager.get(f"{SECTION}.enabled") is False


# --------------------------------------------------------------------------- the page a visit opens on

@pytest.mark.parametrize("leave", [None, _to_setup, _to_fullscreen])
def test_the_tab_comes_back_to_the_page_left_and_a_fresh_visit_opens_on_the_chosen_one(opened, leave):
    dialog, tab, manager = opened("bubble")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "bubble"}        # the first entry of this visit
    tab._mode_pills["spectrum"].click()
    if leave is not None:
        leave(dialog, tab)
    left = tab.get_view_state()
    _page(dialog, "display")
    _page(dialog, "visualizers")
    assert tab.get_view_state() == left
    _page(dialog, "display")
    _close(dialog)

    dialog = _dialog(manager)
    _page(dialog, "visualizers")
    assert dialog.visualizers_tab.get_view_state() == {"page": "mode", "mode_id": "bubble"}
    _close(dialog)


def test_a_reload_begins_the_visit_anew_and_a_switched_display_does_not(opened):
    """After Reset, Import, Revert or Guided Setup the tab's next entry is a first one. A display switched for the page
    one is leaving changes no page, so closing on it still chooses it."""
    dialog, tab, manager = opened("bubble", "spectrum")
    tab.resolve_leave_display_routes = lambda on_switched: on_switched() or True
    assert dialog._resolve_leaving_widget_page()
    assert tab.get_view_state() == {"page": "mode", "mode_id": "spectrum"}
    _page(dialog, "display")
    dialog._reload_all_tab_settings(keep_pages=True)
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "spectrum"}
    _page(dialog, "display")
    dialog._reload_all_tab_settings()
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "mode", "mode_id": "bubble"}


def test_a_chosen_one_that_cannot_be_drawn_opens_setup_never_another_modes_page(opened):
    """On another mode's page a close would choose that one, though nobody picked it in this visit."""
    dialog, tab, manager = opened("bubble", "spectrum")
    tab._modes_without_renderer["bubble"] = "needs another renderer"
    assert tab.entry_view_state({"page": "mode", "mode_id": "spectrum"}) == {"page": "setup"}
    assert tab.entry_view_state({"page": "fullscreen"}) == {"page": "fullscreen"}


# --------------------------------------------------------------------------- the pill's mark

def test_the_dot_marks_the_chosen_one_and_stays_on_it_while_one_looks_at_others(opened):
    _dialog_, tab, manager = opened("bubble")

    def marked():
        assert not tab._setup_pill.marked() and not tab._fullscreen_pill.marked()
        return [mode for mode, pill in tab._mode_pills.items() if pill.marked()]
    assert marked() == ["bubble"]
    for mode in ("spectrum", "shockwave_grid"):
        tab._mode_pills[mode].click()
        assert marked() == ["bubble"]
    assert tab._mode_pills["bubble"].toolTip() and not tab._mode_pills["spectrum"].toolTip()
    assert tab._mode_pills["bubble"].accessibleDescription() == tab._mode_pills["bubble"].toolTip()

    manager.set(MODE_KEY, "spectrum")                       # chosen by another tab (Layout's slots): read at each entry
    tab.showEvent(QShowEvent())
    assert marked() == ["spectrum"] and not tab._mode_pills["bubble"].toolTip()


@pytest.mark.parametrize("checked", [False, True])
def test_the_dot_is_drawn_beside_the_name_and_moves_nothing(opened, checked):
    _dialog_, tab, _manager = opened("bubble", "bubble" if checked else "spectrum")
    pill = tab._mode_pills["bubble"]
    pill.ensurePolished()
    pill.resize(pill.sizeHint())
    hint, with_dot = pill.sizeHint(), pill.grab().toImage()
    pill.set_marked(False)
    without = pill.grab().toImage()
    assert pill.sizeHint() == hint
    changed = [(x, y) for x in range(without.width()) for y in range(without.height())
               if without.pixel(x, y) != with_dot.pixel(x, y)]
    ratio = without.devicePixelRatio()
    label_end = (pill.width() + pill.fontMetrics().horizontalAdvance(pill.text())) / 2.0 * ratio
    assert changed, "the dot is not seen"
    assert min(x for x, _y in changed) > label_end                  # beside the name, never on it
    assert max(x for x, _y in changed) < (pill.width() - 4) * ratio # inside the pill's own padding
    middle = sum(y for _x, y in changed) / len(changed)
    assert abs(middle - without.height() / 2.0) <= 1.5 * ratio
