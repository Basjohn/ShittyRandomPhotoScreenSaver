"""L2-c: the same entries L2-b calls at close, called per committed edit while Settings is open.

Three layers, as in L2-b's tests: the session path with a real store and a manager double that records ORDER; the real
display manager (two offscreen displays) driven through the session; the family binder's sequential applies against a
fresh bind. No window is shown, values are moved from the canonical defaults and never pinned. The queued drain is
delivered by ``_deliver`` (``sendPostedEvents``: the post the observer made, nothing timed).
"""
from __future__ import annotations

import threading

import pytest
from PySide6.QtCore import QCoreApplication

from core.settings.default_contract import require_canonical_default
from engine import settings_live_apply as live
from engine import settings_live_edit as live_edit
from engine import settings_session as s
from tests.test_settings_live_apply_l2b import (  # noqa: F401  (fixtures)
    _bound,
    _clock_leaf,
    _close_runtime,
    _global,
    _look_edit,
    _moved,
    _shadows,
    live_rig,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

REBUILD = [{"exit_app": False, "reason": "settings"}]


def _deliver():
    QCoreApplication.sendPostedEvents()


@pytest.fixture
def lrig(qt_app, live_rig):
    """L2-b's ordering rig plus the thread each entry ran on."""
    rig = live_rig
    rig.threads = set()
    manager = rig.live_manager
    families = manager.apply_live_family_appearance

    def recording(ids=None):
        rig.threads.add(threading.get_ident())
        return families(ids)
    manager.apply_live_family_appearance = recording
    yield rig
    _deliver()                       # nothing posted by this test may reach a later one


def _clock3_colour():
    return [*_clock_leaf()[:3], 7]


# --- the per-edit apply --------------------------------------------------------------------------------------------------

def test_an_edit_is_applied_on_the_next_gui_turn_and_touches_only_its_family(lrig):
    """`session.note_live_keys` in `record` and `drain` in `engine/settings_live_edit.py`."""
    rig = lrig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    assert rig.order == ["park"]                                  # the observer only posts; nothing runs under the lock
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]
    assert rig.engine._settings_session.live_applies == 1
    _close(rig)
    # The close applies nothing again: the empty plan (snapshot, unpark) keeps the generation.
    assert rig.stops == [] and rig.order[3:] == ["snapshot", "unpark"]


def test_a_write_that_publishes_no_notice_is_applied_too(lrig):
    """The observer, not `settings_changed`: an `emit_change=False` write reaches the drain (readiness D2)."""
    rig = lrig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour(), emit_change=False)
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]


def test_one_change_set_is_one_apply_with_every_group_it_changed(lrig):
    """`if self._live_posted: return` in `note_live_keys`: one drain for everything committed before it runs."""
    rig = lrig
    rig.open()
    with rig.manager.change_set():
        rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
        rig.manager.set("accessibility.dimming.opacity", 44)
    _deliver()
    assert rig.order == ["park", "snapshot", "chrome", ("families", None), ("hud", True)]
    assert rig.engine._settings_session.live_applies == 1


def test_a_key_with_no_runtime_consumer_applies_nothing(lrig):
    rig = lrig
    rig.open()
    rig.manager.set("ui.synth_l2c_leaf", "x")
    _deliver()
    assert rig.order == ["park"]


def test_an_edit_back_to_what_is_presented_applies_nothing_more(lrig):
    rig = lrig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    _deliver()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())     # unchanged: the store records nothing
    rig.manager.set("ui.synth_l2c_leaf", "y")                        # a drain runs, with nothing outstanding
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]


# --- not applied while open: unknown, mixed, theme, card -------------------------------------------------------------

def test_an_unknown_key_is_not_applied_and_holds_later_edits_until_it_is_reverted(lrig):
    """`if plan is None: return` in `_apply_outstanding`, with the unknown key kept in `live_outstanding`."""
    rig = lrig
    rig.open()
    zone = rig.manager.get("widgets.clock.timezone")
    rig.manager.set("widgets.clock.timezone", "synth/zone")
    _deliver()
    assert rig.order == ["park"] and rig.stops == []              # nothing applied, nothing rebuilt while open
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    _deliver()
    assert rig.order == ["park"]                                   # the snapshot would carry the unapplied change
    rig.manager.set("widgets.clock.timezone", zone)
    _deliver()
    assert rig.order == ["park", "snapshot", "chrome", ("families", None)]
    _close(rig)
    assert rig.stops == [] and rig.order[4:] == ["snapshot", "unpark"]


def test_an_unknown_key_left_changed_makes_the_close_rebuild(lrig):
    rig = lrig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    _deliver()
    rig.manager.set("widgets.clock.timezone", "synth/zone")
    _deliver()
    assert rig.stops == []
    _close(rig)
    assert rig.stops == REBUILD
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]     # the close applied nothing in place


def test_a_mixed_change_set_is_not_applied(lrig):
    rig = lrig
    rig.open()
    with rig.manager.change_set():
        rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
        rig.manager.set("synth_l2c.alpha", 1)
    _deliver()
    assert rig.order == ["park"]
    _close(rig)
    assert rig.stops == REBUILD


def test_a_widget_theme_change_holds_the_per_edit_apply(lrig):
    """`if session.widget_theme_changes(): return`: the families would project the new process-local theme."""
    import dataclasses
    from ui.widget_theme_active import DEFAULT_DARK_WIDGET_THEME, get_active_widget_theme, set_active_widget_theme
    rig = lrig
    original = get_active_widget_theme()
    try:
        rig.open()
        set_active_widget_theme(dataclasses.replace(DEFAULT_DARK_WIDGET_THEME, name="Synthetic L2-c Theme"))
        rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
        _deliver()
        assert rig.order == ["park"]
        _close(rig)
    finally:
        set_active_widget_theme(original)
    assert rig.stops == REBUILD


def test_a_frame_edit_the_visualizer_card_takes_at_construction_is_held_for_the_close(lrig):
    rig = lrig
    rig.live_manager.card = True
    rig.open()
    rig.manager.set("widgets.shadows.blur_radius", 9)
    _deliver()
    assert rig.order == ["park"] and rig.engine._settings_session.live_failed == ""
    _close(rig)
    assert rig.stops == REBUILD


# --- the parked Visualizer --------------------------------------------------------------------------------------------

def test_the_visualizer_stays_parked_and_its_groups_wait_for_the_close(lrig):
    """`PARKED_DEFERRED_GROUPS` / `without_groups` and the no-op resume: no unpark, no activation, no overlays while
    open; the HUD (dimming, halo, glow: display controllers) is applied while parked."""
    rig = lrig
    rig.open()
    key, value = _look_edit()
    rig.manager.set(key, value)
    rig.manager.set("widgets.spotify_visualizer.fullscreen_overlays.font_size", 31)
    rig.manager.set("input.halo_shape", "synth")
    _deliver()
    assert rig.order == ["park", "snapshot", ("hud", False)]
    assert rig.park == [True]
    _close(rig)
    assert rig.stops == []
    # The close takes the held groups through L2-b's path, after the unpark, and does not re-apply the HUD.
    assert rig.order[3:] == ["snapshot", "unpark", "overlays", "activation"]


def test_a_visualizer_only_edit_applies_nothing_while_open(lrig):
    rig = lrig
    rig.open()
    rig.manager.set(*_look_edit())
    _deliver()
    assert rig.order == ["park"] and "widgets.spotify_visualizer" in rig.engine._settings_session.live_outstanding


def test_presented_value_keeps_held_leaves_at_what_the_display_shows():
    held = live.PARKED_DEFERRED_GROUPS
    key, _value = _look_edit()
    look = key.rsplit(".", 1)[1]
    shown = {look: 1.0, "fullscreen_overlays": {"a": 1}}
    stored = {look: 2.0, "fullscreen_overlays": {"a": 2}}
    assert live.presented_value("widgets.spotify_visualizer", shown, stored, held) == shown
    assert live.presented_value("widgets.spotify_visualizer", shown, stored, frozenset()) is stored
    assert live.presented_value("input.halo_shape", "a", "b", held) == "b"
    merged = live.presented_value("widgets.global", {"widget_opacity_adjust": 0.0, "settings_opacity_adjust": 0.1},
                                  {"widget_opacity_adjust": 0.2, "settings_opacity_adjust": 0.9}, frozenset({live.CHROME}))
    assert merged == {"widget_opacity_adjust": 0.0, "settings_opacity_adjust": 0.1}


# --- failure ---------------------------------------------------------------------------------------------------------

def test_a_failed_apply_stops_the_per_edit_path_and_the_close_rebuilds_even_after_a_return_to_start(lrig, caplog):
    """`session.live_failed = session.live_disabled = reason` and the `live_failed` reason in `decide_close`."""
    rig = lrig
    calls = []

    def boom(ids=None):
        calls.append(ids)
        raise RuntimeError("synth failure")
    rig.live_manager.apply_live_family_appearance = boom
    rig.open()
    start = rig.manager.get("widgets.global.widget_opacity_adjust")
    with caplog.at_level("WARNING"):
        rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)       # the write itself never sees the failure
        _deliver()
        rig.manager.set("widgets.global.widget_opacity_adjust", 0.3)
        _deliver()
    assert len(calls) == 1                                                  # no retry per edit
    assert rig.order == ["park", "snapshot", "chrome"]                       # part-way: the scene took the chrome
    assert len([r for r in caplog.records if "not applied live" in r.getMessage()]) == 1
    rig.manager.set("widgets.global.widget_opacity_adjust", start)          # the store is back at its start value
    _deliver()
    _close(rig)
    assert rig.stops == REBUILD                                              # but the display is not: rebuild


def test_a_planning_error_never_escapes_the_drain_and_forces_nothing(lrig, monkeypatch):
    rig = lrig
    rig.open()
    session = rig.engine._settings_session

    def boom(_changes):
        raise RuntimeError("synth planner failure")
    with monkeypatch.context() as local:
        local.setattr(live, "classify_changes", boom)
        rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
        session.take_live_keys()
        session.note_live_keys(["widgets.clock3"])
        live_edit.drain(rig.engine, session.serial)                          # called directly: it must not raise
    assert session.live_disabled and session.live_failed == ""
    _deliver()
    assert rig.order == ["park"]
    _close(rig)
    # Nothing was applied, so the close is L2-b's: the edit is applied in place there.
    assert rig.stops == [] and rig.order[1:] == ["snapshot", ("families", ["clock3"]), "unpark"]


# --- revert (L2-d's write-back) ------------------------------------------------------------------------------------------

def test_the_revert_write_back_alone_returns_the_display(lrig):
    """`revert_session` writes the journal back in one change set; the observer path re-applies the start values."""
    rig = lrig
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    rig.manager.set("accessibility.dimming.opacity", 44)
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"]), ("hud", True)]
    assert s.revert_session(rig.engine).reverted
    _deliver()
    assert rig.order[4:] == ["snapshot", ("families", ["clock3"]), ("hud", True)]
    assert session.live_outstanding == set() and session.live_applies == 2
    _close(rig)
    assert rig.stops == [] and rig.order[7:] == ["unpark"]                # nothing changed: the plain kept close


def test_a_revert_closed_before_its_drain_is_applied_by_the_close(lrig):
    """`display_stale_keys` in `decide_close`: the journal no longer names the reverted keys, the display still shows
    the live-applied values."""
    rig = lrig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    _deliver()
    assert s.revert_session(rig.engine).reverted
    assert rig.engine._settings_session.journal == {}
    _close(rig)                                                            # the drain finds the session closing
    _deliver()
    assert rig.stops == []
    assert rig.order[3:] == ["snapshot", ("families", ["clock3"]), "unpark"]


# --- threading and session identity --------------------------------------------------------------------------------------

def test_a_write_from_another_thread_is_applied_on_the_gui_thread(lrig):
    rig = lrig
    rig.open()
    writer = threading.Thread(target=lambda: rig.manager.set("widgets.clock3.bg_color", _clock3_colour()))
    writer.start()
    writer.join()
    assert rig.order == ["park"]
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]
    assert rig.threads == {threading.get_ident()}


def test_a_drain_after_the_close_does_nothing(lrig):
    rig = lrig
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    _close(rig)
    order = list(rig.order)
    live_edit.drain(rig.engine, session.serial)
    _deliver()
    assert rig.order == order


def test_an_open_phase_write_is_drained_once_the_session_is_open(lrig):
    """`defer_live_keys` while OPENING and `post_live_if_pending` when the session becomes OPEN."""
    rig = lrig
    seen = {}

    def hook(r):
        r.manager.set("widgets.clock3.bg_color", _clock3_colour())
        _deliver()                                                      # events run while OPENING: the keys are kept
        seen["order"] = list(r.order)
    rig.dialog_hook = hook
    rig.open()
    assert seen["order"] == []                                          # nothing applied (the park comes later)
    _deliver()
    assert rig.order == ["park", "snapshot", ("families", ["clock3"])]


# --- the real display manager --------------------------------------------------------------------------------------------

@pytest.fixture
def real_rig(rig, two_displays):  # noqa: F811
    from engine.display_manager import DisplayManager
    manager = two_displays
    assert isinstance(manager, DisplayManager)
    rig.engine.display_manager = manager
    yield rig, manager
    _deliver()


def _clock_configs(manager):
    return [unit.presenter.presentation_for_widget_id("clock").model.config for unit in manager.displays]


def _clock_styles(manager):
    return [unit.presenter.presentation_for_widget_id("clock").model.style for unit in manager.displays]


def test_the_real_manager_follows_an_edit_and_its_revert_while_open_and_keeps_its_generation(real_rig, qt_app):
    rig, manager = real_rig
    if any("system_audio_osd" in unit.presenter.bound_widget_ids for unit in manager.displays):
        pytest.skip("the OSD family is still bound in this rig")
    start_configs, start_styles = _clock_configs(manager), _clock_styles(manager)
    rig.open()
    channels = list(require_canonical_default("widgets.clock.bg_color"))
    channels[0] = (int(channels[0]) + 40) % 256
    rig.manager.set("widgets.clock.bg_color", channels)
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    _deliver()
    moved_configs, moved_styles = _clock_configs(manager), _clock_styles(manager)
    assert all(m != o for m, o in zip(moved_configs, start_configs))
    assert all(m != o for m, o in zip(moved_styles, start_styles))
    assert manager._widgets_config_snapshot["global"]["widget_opacity_adjust"] == 0.2
    assert s.revert_session(rig.engine).reverted
    _deliver()
    assert _clock_configs(manager) == start_configs and _clock_styles(manager) == start_styles
    _close(rig)
    assert rig.stops == [] and rig.engine.display_manager is manager


def test_the_real_manager_closes_a_live_applied_session_without_a_second_apply(real_rig, monkeypatch):
    rig, manager = real_rig
    if any("system_audio_osd" in unit.presenter.bound_widget_ids for unit in manager.displays):
        pytest.skip("the OSD family is still bound in this rig")
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", _clock3_colour())
    rig.manager.set("accessibility.dimming.opacity", 44)
    _deliver()
    assert rig.engine._settings_session.live_applies == 1
    calls = []
    for name in ("apply_live_family_appearance", "apply_live_hud_presentation", "apply_live_card_chrome"):
        real = getattr(manager, name)
        monkeypatch.setattr(manager, name, lambda *a, _n=name, _r=real, **k: calls.append(_n) or _r(*a, **k))
    _close(rig)
    assert rig.stops == [] and calls == []


# --- the binder: sequential live applies equal a fresh bind of the final store -----------------------------------------------

@pytest.mark.qt
@pytest.mark.parametrize("widget_id", ["clock", "media", "reddit"])
def test_two_sequential_applies_equal_a_fresh_bind_of_the_final_store(qt_app, widget_id):
    """`self._bound_config = config` after each apply: the second edit is compared with what the first presented."""
    before = {widget_id: {"enabled": True}, "global": _global()}
    first = {widget_id: {"enabled": True, "color": _moved(widget_id, "color")}, "global": _global()}
    final = {widget_id: {"enabled": True, "color": _moved(widget_id, "color"),
                         "bg_opacity": _moved(widget_id, "bg_opacity")},
             "global": _global(widget_opacity_adjust=0.2)}
    runtime, factory, binder, built = _bound(qt_app, 931, widget_id, before, _shadows())
    fresh_runtime, fresh_factory, fresh_binder, fresh_built = _bound(qt_app, 932, widget_id, final, _shadows())
    try:
        if widget_id not in built or widget_id not in fresh_built:
            pytest.skip(f"{widget_id} is not admitted in this offscreen rig")
        presentation = binder.presentation_for_widget_id(widget_id)
        # The first edit as the classifier targets it: the section and the instances that inherit its style.
        plan, why = live.classify_changes({f"widgets.{widget_id}": (before[widget_id], first[widget_id])})
        assert plan is not None, why
        assert widget_id in binder.apply_live_appearance(first, _shadows(), plan.target_family_ids)
        assert widget_id in binder.apply_live_appearance(final, _shadows(), None)
        for identity in built:
            live_model = binder.presentation_for_widget_id(identity).model
            fresh_model = fresh_binder.presentation_for_widget_id(identity).model
            assert live_model.config == fresh_model.config, identity
            assert live_model.style == fresh_model.style, identity
        assert presentation is binder.presentation_for_widget_id(widget_id)
    finally:
        _close_runtime(qt_app, fresh_runtime, fresh_factory)
        _close_runtime(qt_app, runtime, factory)


from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: E402,F401  (fixture)
