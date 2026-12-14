"""The Settings exit is a gentle partial rebuild (Decided, operator 6 Dec).

"the gentle partial rebuild after settings exit, which reinits everything but the compositor with a gentle fade in".
Every kept close, one that changed nothing included, retires every family instance and the Visualizer and admits them
anew from the store through the L3-a/L3-b owners (``DisplayManager.renew_live_presentation``); the Visualizer, released
since the open (Pause_Controls_and_Hidden_Work.md decision 2, operator 14 Dec), is admitted fresh at the unpark; the
display windows, wallpaper, transitions, sources and services stay. The start-up reveal gate closes
on every display before the retirements, so everything renewed is admitted behind it, and after the unpark the exit's
coordinated reveal (operator, 6 Dec: "co-ordinated like our co-ordinator does our start ups, nice and very gentle")
holds, then opens every gate behind the held PAUSED dim (one scalar), and only then lifts PAUSED (operator, 7 Dec). GC: the revealed generation's frozen heap is
thawed before the retirements, the close's one collection runs after the last retirement and before the unpark, and the
generation is frozen again once that reveal has ended.

The real display manager (two offscreen displays, never shown) through the real session over a real store; the
Visualizer cases use L3-b's stand-in owner (the real ``construct``/``retire``) and, for release, the real owner.
"""
from __future__ import annotations

import gc
import logging
import weakref
from types import SimpleNamespace

import pytest

from engine import settings_session as s
from widgets.spotify_visualizer.quick_display_visualizer_owner import PARK_REASON_PAUSED
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    REBUILD,
    _assert_equals_a_fresh_start,
    _settle,
    frig,
    two_displays,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _visit(m, key=None, value=None):
    """One Settings session: open, optionally one write, close."""
    m.rig.open()
    m.rig.drain()
    if key is not None:
        m.rig.manager.set(key, value)
    _deliver()
    _close(m.rig)


def _presentations(m):
    return {(index, widget_id): unit.presenter.presentation_for_widget_id(widget_id)
            for index, unit in enumerate(m.manager.displays) for widget_id in unit.presenter.bound_widget_ids}


# --- every exit renews every family and equals a fresh start --------------------------------------------------------------

@pytest.mark.parametrize("key, value", [(None, None),
                                        ("widgets.clock3.enabled", True),
                                        ("widgets.media.enabled", False),
                                        ("widgets.global.widget_opacity_adjust", 0.2)],
                         ids=["nothing", "enable", "disable", "restyle"])
def test_every_exit_renews_every_family_and_equals_a_fresh_start(frig, key, value):
    m = frig
    before = _presentations(m)
    assert before
    _visit(m, key, value)
    assert m.rig.stops == []
    after = _presentations(m)
    assert [k for k in after if k in before and after[k] is before[k]] == []     # nothing kept: every one is new
    del before, after
    _assert_equals_a_fresh_start(m)


def test_negative_control_without_the_renewal_an_exit_that_changed_nothing_keeps_every_family(frig):
    from engine import settings_live_apply as live

    m = frig

    real = live.apply_live_appearance
    m.monkeypatch.setattr(live, "apply_live_appearance",
                          lambda manager, plan, resume, *, renew=False: real(manager, plan, resume))
    before = _presentations(m)
    _visit(m)
    assert m.rig.stops == []
    after = _presentations(m)
    assert all(after[k] is before[k] for k in before)


# --- the renewed-out presentations die by reference counting ----------------------------------------------------------------

def _renewal_cycles(m, count):
    refs, sizes = [], []
    for _ in range(count):
        for unit in m.manager.displays:
            host = unit.runtime.scene_controller.ordinary_widget_host
            for widget_id in unit.presenter.bound_widget_ids:
                presentation = unit.presenter.presentation_for_widget_id(widget_id)
                retained = host.presentation_for_model_identity(widget_id)
                refs += [weakref.ref(presentation), weakref.ref(presentation.model), weakref.ref(retained)]
                del presentation, retained
            sizes.append((len(unit.presenter.bound_widget_ids), len(host._live)))
            del host
        _visit(m)
        assert m.rig.stops == []
    _settle(m)
    return refs, sizes


def test_renewed_out_presentations_are_freed_without_a_collection_and_nothing_grows(frig):
    m = frig
    gc.disable()
    try:
        refs, sizes = _renewal_cycles(m, 3)
        assert len(refs) >= 3 * len(m.manager.displays) * 3
        assert [r for r in refs if r() is not None] == []
        per_display = len(m.manager.displays)
        assert sizes[:per_display] * 3 == sizes                  # the same count of bound and live roots every exit
    finally:
        gc.enable()


# --- the gates: closed before the retirements, opened by the exit's coordinated reveal after the unpark --------------------

def _startup_revealed(m):
    """As on a running screensaver: the start-up reveal has completed and every gate is open (the offscreen rig never
    displays a wallpaper through the engine, so its start-up reveal would otherwise stay primed and own the gates)."""
    m.manager._cancel_quick_startup_reveal()
    m.manager._startup_reveal_emitted = True
    m.manager._apply_quick_startup_reveal_opacity(1.0)


def _record_order(m):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    events: list = []
    gate = m.manager._apply_quick_startup_reveal_opacity
    m.monkeypatch.setattr(m.manager, "_apply_quick_startup_reveal_opacity",
                          lambda opacity, *, screens=None: events.append(("gate", float(opacity)))
                          or gate(opacity, screens=screens))
    retire = QuickDisplayPresenter.retire_live_family_widget
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget",
                          lambda self, widget_id: events.append(("retire", widget_id)) or retire(self, widget_id))
    apply_pause = m.manager.apply_pause_state

    def recorded_pause(state, previous):
        if previous is not None and state.paused != previous.paused:
            events.append(("park", state.paused))                       # the pause owner's paused edge: the park
        return apply_pause(state, previous)

    m.monkeypatch.setattr(m.manager, "apply_pause_state", recorded_pause)
    return events


def _first(events, kind):
    return next(i for i, e in enumerate(events) if e[0] == kind)


def _last(events, kind):
    return max(i for i, e in enumerate(events) if e[0] == kind)


def _roots(m):
    for unit in m.manager.displays:
        host = unit.runtime.scene_controller.ordinary_widget_host
        for widget_id in unit.presenter.bound_widget_ids:
            yield host.presentation_for_model_identity(widget_id).item


def _gates(m):
    """Every ordinary root's reveal gate (the value each display's host stores for later roots included)."""
    values = {round(float(item.property("startupRevealOpacity")), 3) for item in _roots(m)}
    values |= {round(unit.runtime.scene_controller.ordinary_widget_host._startup_reveal_opacity, 3)
               for unit in m.manager.displays}
    return values


def _paused(m):
    return {round(float(unit.runtime.scene_controller._scene_root.property("settingsPausedOpacity")), 3)
            for unit in m.manager.displays}


def _held_reveal(m):
    """The exit reveal at its real hold and length (the start-up's), paused as it starts so the test steps it."""
    from engine import display_manager as dm
    from rendering.quick.startup_reveal import QUICK_STARTUP_REVEAL_DELAY_MS, QUICK_STARTUP_REVEAL_DURATION_MS

    m.monkeypatch.setattr(dm, "SETTINGS_EXIT_REVEAL_DELAY_MS", QUICK_STARTUP_REVEAL_DELAY_MS)
    m.monkeypatch.setattr(dm, "SETTINGS_EXIT_REVEAL_DURATION_MS", QUICK_STARTUP_REVEAL_DURATION_MS)
    m.monkeypatch.setattr(dm, "SETTINGS_EXIT_PAUSED_LIFT_MS", LIFT_MS)
    real_reveal = dm.DisplayManager._start_settings_exit_reveal
    real_lift = dm.DisplayManager._start_settings_exit_paused_lift

    def start_paused(self):
        real_reveal(self)
        if self._settings_exit_reveal is not None:
            self._settings_exit_reveal._timeline.pause()

    def lift_paused(self, *, delay_ms):
        real_lift(self, delay_ms=delay_ms)
        if self._settings_exit_reveal is not None:
            self._settings_exit_reveal._timeline.pause()

    m.monkeypatch.setattr(dm.DisplayManager, "_start_settings_exit_reveal", start_paused)
    m.monkeypatch.setattr(dm.DisplayManager, "_start_settings_exit_paused_lift", lift_paused, raising=False)
    return QUICK_STARTUP_REVEAL_DELAY_MS, QUICK_STARTUP_REVEAL_DURATION_MS


def _step(m, ms):
    m.manager._settings_exit_reveal._timeline.setCurrentTime(int(ms))


def test_the_gates_close_before_the_first_retirement_and_open_after_the_unpark(frig):
    m = frig
    _startup_revealed(m)
    events = _record_order(m)
    _visit(m)
    assert m.rig.stops == []
    unpark = events.index(("park", False))
    opened = [i for i, e in enumerate(events) if e[0] == "gate" and e[1] > 0.0 and i > unpark]
    assert events.index(("gate", 0.0)) < _first(events, "retire")
    assert _last(events, "retire") < unpark < min(opened) and events[max(opened)] == ("gate", 1.0)
    assert _gates(m) == {1.0} and _paused(m) == {0.0}


#: The product's fade-out length, read before any fixture replaces it (``real_rig`` makes it immediate).
from engine import display_manager as _dm  # noqa: E402

FADE_OUT_MS = _dm.SETTINGS_EXIT_FADE_OUT_MS
LIFT_MS = _dm.SETTINGS_EXIT_PAUSED_LIFT_MS          # the product's, read before any rig zeroes the fades


def _held_fade_out(m):
    """The close's fade-out of the old layer at its real length, paused as it starts so the test steps it."""
    from engine import display_manager as dm

    m.monkeypatch.setattr(dm, "SETTINGS_EXIT_FADE_OUT_MS", FADE_OUT_MS)
    real = dm.DisplayManager.fade_out_for_settings_exit

    def start_paused(self, on_faded):
        started = real(self, on_faded)
        if started and self._settings_exit_fade_out is not None:
            self._settings_exit_fade_out._timeline.pause()
        return started

    m.monkeypatch.setattr(dm.DisplayManager, "fade_out_for_settings_exit", start_paused)


def _gates_before_the_renewal(events):
    return [e[1] for e in events[:_first(events, "retire")] if e[0] == "gate"]


def test_the_old_layer_fades_out_behind_the_held_dim_before_anything_is_renewed(frig):
    """Operator, 6 Dec: "can't the old widgets ... fade out at settings close before the new ones fade in? Fade out before
    the dim fades out? Gently." Once the dialog is gone the old widgets (and the parked Visualizer) fade out on the
    start-up's coordinator while PAUSED stays up; nothing is retired until they are gone; then the renewal and the
    exit's reveal run as before."""
    m = frig
    _startup_revealed(m)
    _held_fade_out(m)
    events = _record_order(m)
    _visit(m)
    fade = m.manager._settings_exit_fade_out
    session = m.rig.engine._settings_session
    assert fade is not None and fade.is_started and session is not None and session.state == s.CLOSING
    assert not [e for e in events if e[0] == "retire"] and _gates(m) == {1.0} and _paused(m) == {1.0}
    assert m.manager._settings_input_hold is not None                    # no dialog holds the displays now
    fade._timeline.setCurrentTime(FADE_OUT_MS // 2)
    (half,) = _gates(m)
    assert half == pytest.approx(0.5, abs=0.01) and _paused(m) == {1.0}  # eased, one value everywhere, the dim held
    assert not [e for e in events if e[0] == "retire"]
    fade._timeline.setCurrentTime(FADE_OUT_MS)
    assert m.rig.engine._settings_session is None and m.rig.stops == []
    before = _gates_before_the_renewal(events)
    assert before == sorted(before, reverse=True) and len(before) > 2 and before[-1] == 0.0
    assert _gates(m) == {1.0} and _paused(m) == {0.0} and m.manager._settings_input_hold is None


def test_negative_control_without_the_fade_out_the_old_layer_drops_in_one_step(frig):
    from engine.display_manager import DisplayManager

    m = frig
    _startup_revealed(m)
    m.monkeypatch.setattr(DisplayManager, "fade_out_for_settings_exit", lambda self, on_faded: False)
    events = _record_order(m)
    _visit(m)
    assert _gates_before_the_renewal(events) == [0.0]                    # the visible step the fade-out removes


def test_the_displays_input_is_held_while_the_old_layer_fades_out(frig):
    from tests.test_settings_paused_overlay import _exit_gestures, _exits

    m = frig
    _startup_revealed(m)
    _held_fade_out(m)
    exits = _exits(m)
    _visit(m)
    sent = sum(_exit_gestures(unit.runtime.window) for unit in m.manager.displays)
    assert exits == [] and m.manager._settings_input_hold.held == sent
    m.manager._settings_exit_fade_out._timeline.setCurrentTime(FADE_OUT_MS)
    assert m.manager._settings_input_hold is None and m.rig.stops == []


def test_a_process_exit_during_the_fade_out_renews_nothing(frig):
    """The process exit aborts the session (no close decision): the fade-out's continuation finds no session and does
    nothing, and the manager's cleanup ends a fade-out still running."""
    m = frig
    _startup_revealed(m)
    _held_fade_out(m)
    events = _record_order(m)
    _visit(m)
    fade = m.manager._settings_exit_fade_out
    s.abort_session(m.rig.engine)
    fade._timeline.setCurrentTime(FADE_OUT_MS)
    assert not [e for e in events if e[0] == "retire"] and m.rig.stops == []
    assert m.manager._settings_exit_fade_out is None and m.manager._settings_input_hold is None


def test_a_running_fade_out_ends_with_the_managers_cleanup(frig):
    from tests.test_settings_live_family_presence_l3a import _retire_manager

    m = frig
    _startup_revealed(m)
    _held_fade_out(m)
    _visit(m)
    fade = m.manager._settings_exit_fade_out
    finished: list = []
    fade.completed.connect(lambda *_: finished.append(True))
    s.abort_session(m.rig.engine)
    _retire_manager(m.app, m.manager)
    assert m.manager._settings_exit_fade_out is None and m.manager._settings_input_hold is None
    import shiboken6
    if shiboken6.isValid(fade) and shiboken6.isValid(fade._timeline):
        fade._timeline.setCurrentTime(FADE_OUT_MS)
    assert finished == []


def test_the_renewed_widgets_are_admitted_behind_the_closed_gate(frig):
    from engine.display_manager import DisplayManager

    m = frig
    _startup_revealed(m)
    m.monkeypatch.setattr(DisplayManager, "_start_settings_exit_reveal", lambda self: None)
    _visit(m)
    assert m.rig.stops == [] and _gates(m) == {0.0} and _paused(m) == {1.0}


def test_negative_control_without_the_gate_close_the_renewed_widgets_show_at_once(frig):
    from engine.display_manager import DisplayManager

    m = frig
    _startup_revealed(m)
    m.monkeypatch.setattr(DisplayManager, "_close_gates_for_renewal",
                          lambda self: setattr(self, "_settings_exit_reveal_pending", True))
    m.monkeypatch.setattr(DisplayManager, "fade_out_for_settings_exit", lambda self, on_faded: False)
    m.monkeypatch.setattr(DisplayManager, "_start_settings_exit_reveal", lambda self: None)
    _visit(m)
    assert m.rig.stops == [] and _gates(m) == {1.0}


def test_the_exit_reveal_holds_opens_every_gate_behind_paused_then_lifts_paused(frig):
    """Operator, 7 Dec: "the PAUSED+DIM should ideally last until the refade in is complete behind it". The hold, then
    one scalar opens every gate while PAUSED and the dim stay at full; only then does PAUSED lift. The one-scalar reveal
    this replaced lifted PAUSED with the gates (its test asserted gate + PAUSED = 1 half way)."""
    from engine import display_manager as dm

    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    events: list = []
    _gc_policy(m, events)
    _visit(m)
    assert m.rig.stops == [] and m.manager._settings_exit_reveal is not None
    assert _gates(m) == {0.0} and _paused(m) == {1.0}            # the renewed layer waits behind PAUSED
    _step(m, hold - 1)
    assert _gates(m) == {0.0} and _paused(m) == {1.0}            # the hold: nothing fades while the exit's work runs
    _step(m, hold + length // 2)
    (gate,) = _gates(m)
    assert 0.0 < gate < 1.0 and _paused(m) == {1.0}              # the widgets fade in behind the held dim
    _step(m, hold + length)
    assert _gates(m) == {1.0} and _paused(m) == {1.0}            # all in, PAUSED still at full
    assert ("freeze",) not in events and m.manager._settings_exit_reveal is not None    # the lift is the reveal now
    lift = dm.SETTINGS_EXIT_PAUSED_LIFT_MS
    _step(m, lift // 2)
    (paused,) = _paused(m)
    assert 0.0 < paused < 1.0 and _gates(m) == {1.0}
    assert ("freeze",) not in events                             # no freeze lands inside the lift
    _step(m, lift)
    assert _gates(m) == {1.0} and _paused(m) == {0.0} and m.manager._settings_exit_reveal is None
    assert events[-1] == ("freeze",)


def test_a_session_reopened_while_paused_lifts_brings_paused_back_from_where_it_stands(frig):
    from engine import display_manager as dm

    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    _visit(m)
    _step(m, hold + length)
    _step(m, dm.SETTINGS_EXIT_PAUSED_LIFT_MS // 2)
    (lifting,) = _paused(m)
    assert 0.0 < lifting < 1.0 and m.manager._settings_exit_reveal is not None     # mid-lift
    m.rig.open()
    assert m.manager._settings_exit_reveal is None and _gates(m) == {1.0}
    assert _paused(m) == {1.0}                                    # back up for the reopened session
    _close(m.rig)
    assert m.rig.stops == []


def test_a_manager_retired_while_the_gates_open_still_runs_the_reveals_callbacks(frig):
    """The gates' completion on a retired manager starts no lift, and ends the reveal there: what waits on it (the
    re-freeze) runs once, never stranded."""
    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    ran: list = []
    _visit(m)
    assert m.manager.call_after_settings_exit_reveal(lambda: ran.append(True)) is True
    m.manager._retired = True
    try:
        _step(m, hold + length)
    finally:
        m.manager._retired = False                              # the rig's own teardown retires it for real
    assert ran == [True] and m.manager._settings_exit_reveal is None


def test_a_session_reopened_during_the_exit_reveal_opens_the_gates_and_brings_paused_back(frig):
    from engine import display_manager as dm

    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    events: list = []
    _gc_policy(m, events)
    _visit(m)
    _step(m, hold + length // 2)
    m.rig.open()
    assert m.manager._settings_exit_reveal is None
    assert _gates(m) == {1.0} and _paused(m) == {1.0}            # no widget left part-faded; PAUSED back up
    # The cancelled reveal's freeze meets the open session: skipped and recorded, retried by the next close.
    assert ("freeze",) not in events and m.rig.engine._reveal_freeze_skipped_for_session is True
    _close(m.rig)
    assert m.rig.stops == []
    _step(m, hold + length)
    _step(m, dm.SETTINGS_EXIT_PAUSED_LIFT_MS)
    assert events[-1] == ("freeze",) and _gates(m) == {1.0} and _paused(m) == {0.0}


def test_a_start_up_reveal_still_waiting_for_its_displays_keeps_the_gates(frig):
    """No first wallpaper yet: the start-up reveal opens the gates when its displays are ready, never the exit's."""
    m = frig
    startup = m.manager._quick_startup_reveal
    assert startup is not None and not startup.is_started
    _visit(m)
    assert m.rig.stops == [] and m.manager._quick_startup_reveal is startup and not startup.is_started
    assert _gates(m) == {0.0} and _paused(m) == {0.0}


def test_a_session_during_the_start_up_reveal_completes_it_with_the_exit_reveal(frig):
    m = frig
    startup = m.manager._quick_startup_reveal
    startup.start()
    startup._timeline.pause()
    completed: list = []
    m.manager.startup_reveal_completed.connect(completed.append)
    _visit(m)
    assert m.rig.stops == [] and m.manager._quick_startup_reveal is None
    assert completed == [int(m.manager._runtime_generation)] and m.manager._startup_reveal_emitted is True
    assert _gates(m) == {1.0} and _paused(m) == {0.0}


def test_a_display_already_covered_stays_covered_and_the_renewal_touches_no_lane(frig, monkeypatch):
    m = frig
    _startup_revealed(m)
    covered, other = m.manager.displays[0], m.manager.displays[1]
    assert covered.runtime.scene_controller.set_ordinary_widgets_covered(True, fade_s=0.0) is True
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert m.rig.stops == []
    assert _covered(covered) is True and _covered(other) is False
    assert all(change == [] for change in changes.values())


# --- GC: thaw before the retirements, one collection after them and before the unpark, freeze after the close ---------------

def _gc_policy(m, events, *, frozen=True):
    def thaw():
        events.append(("thaw",))
        return frozen

    policy = SimpleNamespace(thaw_for_runtime_retirement=thaw,
                             collect_closed_settings_session=lambda: events.append(("collect",)) or 0,
                             freeze_stable_generation=lambda: events.append(("freeze",)) or True)
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy", policy)


def test_the_exit_thaws_first_collects_after_the_retirements_before_the_unpark_and_freezes_after_the_close(frig):
    m = frig
    events = _record_order(m)
    _gc_policy(m, events)
    _visit(m)
    assert m.rig.stops == []
    kinds = [e[0] for e in events]
    assert kinds.count("thaw") == 1 and kinds.count("collect") == 1 and kinds.count("freeze") == 1
    assert kinds.index("thaw") < _first(events, "retire")
    assert _last(events, "retire") < kinds.index("collect") < events.index(("park", False))
    assert kinds[-1] == "freeze" and m.rig.engine._settings_session is None


def test_a_generation_that_was_not_frozen_is_not_frozen_by_the_exit(frig):
    m = frig
    events: list = []
    _gc_policy(m, events, frozen=False)
    _visit(m)
    assert m.rig.stops == [] and ("freeze",) not in events and events.count(("collect",)) == 1


def test_negative_control_without_the_thaw_the_frozen_generation_is_never_frozen_again(frig, monkeypatch):
    """The thaw is what makes the close's freeze run: skipped, the renewed owners would stay in every gen2 scan."""
    m = frig
    events: list = []
    _gc_policy(m, events)
    monkeypatch.setattr(s, "_thaw_for_the_renewal", lambda engine: False)
    _visit(m)
    assert m.rig.stops == [] and ("freeze",) not in events


# --- a refusal is a logged full rebuild ------------------------------------------------------------------------------------

def test_a_refused_renewal_build_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.widgets import family_binder

    m = frig
    m.monkeypatch.setattr(family_binder.ClockFamilyAdapter, "build", lambda self, **_k: None)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD
    assert "presentation renewal: " in caplog.text and "full rebuild" in caplog.text


def test_a_refused_renewal_retirement_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget", lambda self, widget_id: False)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD and "presentation renewal: " in caplog.text and "was not retired" in caplog.text


def _refuse_the_second_displays_renewal(m, thread_manager):
    """The renewal refuses part-way, behind its closed gates: the first display's clocks are renewed, the second's
    build is refused. Returns the first display's renewed presentations."""
    from rendering.quick.widgets.family_binder import ClockFamilyAdapter

    for unit in m.manager.displays:
        m.monkeypatch.setattr(unit.presenter._binder, "_thread_manager", thread_manager)
    first, second = m.manager.displays
    host = second.runtime.scene_controller.ordinary_widget_host
    build = ClockFamilyAdapter.build
    m.monkeypatch.setattr(ClockFamilyAdapter, "build",
                          lambda adapter, **kwargs: None if kwargs["host"] is host else build(adapter, **kwargs))
    _visit(m)
    assert m.rig.stops == REBUILD
    renewed = [first.presenter.presentation_for_widget_id(widget_id) for widget_id in first.presenter.bound_widget_ids]
    renewed = [p for p in renewed if p is not None and hasattr(p.model, "is_active")]
    assert renewed and all(p.model.is_active for p in renewed)
    assert m.manager._settings_exit_reveal_pending and _gates(m) == {0.0}       # refused behind the closed gate
    return renewed


def test_a_refused_renewal_leaves_nothing_running_after_the_real_teardown(frig, thread_manager, qtbot):
    """R-49: the refusal reaches the real cleanup (the rig's stop only records it). The renewal's partial owners end with
    the manager, and its pending reveal never starts on the retired displays."""
    m = frig
    _startup_revealed(m)
    _held_reveal(m)                                     # a reveal that started would still be running: seen
    renewed = _refuse_the_second_displays_renewal(m, thread_manager)
    m.manager.cleanup()
    qtbot.waitUntil(lambda: not m.manager._retiring_quick_units, timeout=3000)
    assert m.manager.displays == [] and not any(p.model.is_active for p in renewed)
    m.manager.finish_live_presence(())                  # a late presence stage of the refused close
    assert m.manager._settings_exit_reveal is None and m.manager._settings_exit_fade_out is None


def test_negative_control_without_the_cleanups_cancel_the_refused_renewals_reveal_starts_on_torn_down_displays(
        frig, thread_manager, qtbot):
    """The cleanup's cancel is what ends the refused renewal's pending reveal (the teardown's ``retire_runtime``, run
    right after it, adds the retired fence)."""
    from engine.display_manager import DisplayManager

    m = frig
    _startup_revealed(m)
    _held_reveal(m)
    _refuse_the_second_displays_renewal(m, thread_manager)
    m.monkeypatch.setattr(DisplayManager, "_cancel_settings_exit_reveal", lambda self, *, open_gates: None)
    m.manager.cleanup()
    qtbot.waitUntil(lambda: not m.manager._retiring_quick_units, timeout=3000)
    m.manager.finish_live_presence(())
    reveal = m.manager._settings_exit_reveal
    assert reveal is not None
    reveal.cancel()
    reveal.deleteLater()
    m.manager._settings_exit_reveal = None


def test_a_refusal_after_the_thaw_leaves_the_freeze_to_the_replacement(frig):
    """The fallback after a thaw: the refused close collects nothing and schedules no freeze of the retiring generation
    (its teardown's own thaw is a no-op); the replacement freezes at its own reveal, as a fresh start does."""
    from rendering.quick.widgets import family_binder

    m = frig
    events = _record_order(m)
    _gc_policy(m, events)
    m.monkeypatch.setattr(family_binder.ClockFamilyAdapter, "build", lambda self, **_k: None)
    _visit(m)
    _deliver()
    assert m.rig.stops == REBUILD
    kinds = [e[0] for e in events]
    assert kinds.count("thaw") == 1 and "collect" not in kinds and "freeze" not in kinds
    assert not getattr(m.rig.engine, "_reveal_freeze_skipped_for_session", False)


# --- the Visualizer: released at every open, a fresh owner admitted at every exit's unpark ---------------------------------

from tests.test_settings_live_visualizer_presence_l3b import (  # noqa: E402,F401  (fixtures)
    _admit_at_start,
    _attached,
    _running,
    real_owner_rig,
    vrig,
)


def test_each_open_releases_the_visualizer_and_each_exit_admits_a_fresh_owner_never_parked(vrig):
    """Decision 2 (operator, 14 Dec): the session's pause parks the owner, then retires it (released, its still kept
    where a display can draw one); the renewal admits none while paused; the unpark admits a fresh owner, built
    unpaused, so it is never parked and its first frame is its own."""
    m = vrig
    first = _admit_at_start(m)
    parks: dict = {}
    owner_class = type(first)

    real_park = owner_class.set_park_reason

    def park(self, reason, active):
        if reason != PARK_REASON_PAUSED:
            return real_park(self, reason, active)
        parks.setdefault(id(self), []).append(bool(active))
        self.session_parked = bool(active)
        return True

    m.monkeypatch.setattr(owner_class, "set_park_reason", park)
    seen = [first]
    for _ in range(2):
        m.rig.open()
        m.rig.drain()
        assert _running(m) is None and _attached(m) == [] and m.manager._visualizer_released is True
        assert seen[-1].is_retired and parks[id(seen[-1])] == [True]        # parked, then released
        _deliver()
        _close(m.rig)
        assert m.rig.stops == [] and m.reloads == []
        owner = _running(m)
        assert owner is not None and all(owner is not old for old in seen)
        assert all(old.is_retired for old in seen)
        assert id(owner) not in parks and m.manager._visualizer_released is False      # never parked
        seen.append(owner)
    attached = [unit.visualizer_owner for unit in m.manager.displays if unit.visualizer_owner is not None]
    assert attached == [seen[-1]]


def test_real_visualizer_owners_renewed_out_are_freed_without_a_collection(real_owner_rig):
    m = real_owner_rig
    _visit(m)                                   # the store names the Visualizer (the rig's setup): the renewal admits it
    assert m.rig.stops == [] and _running(m) is not None
    gc.disable()
    try:
        refs = []
        for _ in range(3):
            refs.append(weakref.ref(_running(m)))
            _visit(m)
            assert m.rig.stops == [] and _running(m) is not None and refs[-1]() is not _running(m)
        _deliver()
        _settle(SimpleNamespace(app=_qt_app()))
        assert [r for r in refs if r() is not None] == []
    finally:
        gc.enable()


def _qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance()


# --- A7: the renewed owner's first authoritative frame (L6-b) ---------------------------------------------------------------

class _RouteSeam:
    """The scene item's native route, recorded: what each of the item's syncs hands it (bridge, identity). The offscreen
    rig hosts no native core, so the real route's drawing is proved on the route itself
    (``tests/test_native_visualizer_route.py``: a same-identity bind keeps the retired frame; a cleared source draws
    nothing of it)."""

    def __init__(self) -> None:
        self.syncs: list = []
        self.closed = False

    def sync(self, *, bridge, identity, **_kwargs):
        assert not self.closed, "a closed route is never synced"
        self.syncs.append((bridge, identity))
        return False

    def drop(self):
        self.syncs.append(("drop", None))

    def close(self):
        self.closed = True


def _renewed_through_the_seam(m, mode, fresh_routes=None):
    """The real owner admitted in ``mode`` (one per renderer family), then one session: its release, the exit's
    unpark. The item's syncs are recorded from the session on, on the route seam; each route the item is given after
    the release's close is a fresh seam appended to ``fresh_routes`` (the native route's attach). Returns the seam, the
    retired owner's bridge and identity, the renewed owner's bridge."""
    from rendering.quick.visualizer import native_route

    m.rig.manager.set("widgets.spotify_visualizer.mode", mode)
    _visit(m)
    old = _running(m)
    assert m.rig.stops == [] and old is not None and old.controller.mode_id == mode
    scene = m.manager._quick_visualizer_unit.runtime.scene_controller
    item = scene._visualizer_item
    old_bridge, old_identity = item._bridge, item.render_identity
    assert old_bridge is old.controller.render_bridge and old_identity is not None
    seam = _RouteSeam()
    item._native_route = seam
    if fresh_routes is not None:
        def _attach(item, _content_host):
            route = _RouteSeam()
            item.attach_native_route(route)
            fresh_routes.append(route)
            return route

        m.monkeypatch.setattr(native_route, "attach_native_route", _attach)
    try:
        _visit(m)
    finally:
        item._native_route = None
    new = _running(m)
    assert m.rig.stops == [] and new is not None and new is not old
    assert m.manager._quick_visualizer_unit.runtime.scene_controller._visualizer_item is item     # the item is kept
    return seam, old_bridge, old_identity, new.controller.render_bridge


@pytest.mark.parametrize("mode", ["spectrum", "bubble", "extruded_bubble"])     # spectrum, generic, arena
def test_the_renewed_owner_never_draws_the_retired_owners_frame(real_owner_rig, monkeypatch, mode):
    """A7 (L6-b), with the release (decision 2, 14 Dec): the host binding's confirmed retirement at the session's
    open clears the kept item's source (``discard_unowned_visualizer_admission``), then the release closes the route
    (its native items, programs, meshes, textures and targets go) and detaches it. The unpark's fresh owner binds on a
    fresh route, which has never held anything of the retired activation: its first frame is the renewed owner's own,
    as on a fresh start, and no route is handed the retired bridge after the clear."""
    real_owner_rig.monkeypatch = monkeypatch
    fresh: list = []
    seam, old_bridge, _old_identity, new_bridge = _renewed_through_the_seam(real_owner_rig, mode, fresh)
    cleared = [i for i, (bridge, identity) in enumerate(seam.syncs) if bridge is None and identity is None]
    assert cleared and seam.closed                                  # cleared, then closed by the release
    assert all(bridge is not old_bridge and bridge is not new_bridge for bridge, _identity in seam.syncs[cleared[0]:])
    assert len(fresh) == 1 and not fresh[0].closed
    assert [bridge for bridge, _identity in fresh[0].syncs if bridge is not None][:1] == [new_bridge]
    assert all(bridge is not old_bridge for bridge, _identity in fresh[0].syncs)


def test_negative_control_without_the_clear_the_renewed_bridge_binds_under_the_retired_identity(real_owner_rig,
                                                                                                monkeypatch):
    """Without the clear the item goes from the retired bridge to the renewed one with no unbind between, under the
    same identity (the renewal's same mode on a fresh engine starts its ids where the last one did): the route would
    keep the retired frame (``test_control_an_uncleared_source_keeps_the_retired_activations_frame_...``). The
    in-process engine's session end at the retirement (``end_session``) advances its ids; an engine worker's fresh
    session does not, so the control takes the session end out to stand for the worker."""
    from rendering.quick.scene_controller import QuickSceneController
    from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine

    monkeypatch.setattr(QuickSceneController, "discard_unowned_visualizer_admission", lambda self: None)
    monkeypatch.setattr(_SpotifyBeatEngine, "end_session", lambda self: None)
    seam, _old_bridge, old_identity, new_bridge = _renewed_through_the_seam(real_owner_rig, "spectrum")
    assert not [i for i, (bridge, identity) in enumerate(seam.syncs) if bridge is None and identity is None]
    assert not seam.closed            # a source still bound: the release refuses to close the route (item.py)
    first = next(identity for bridge, identity in seam.syncs if bridge is new_bridge)
    assert first == old_identity



def test_the_retired_owners_in_process_session_ends_so_the_renewed_owner_starts_under_a_new_identity(real_owner_rig,
                                                                                                   monkeypatch):
    """The owner's retirement ends the in-process engine's session (``end_session``, Pause_Controls_and_Hidden_Work.md
    decision 2), as an engine worker's ends at its link's retire: the renewed owner's first identity is new, so its
    first frame is analysed from nothing the retired one left. Without the clear (the route binds the renewed bridge
    directly) the identities can be compared; the control, with the session end taken out, keeps the retired identity
    (``test_negative_control_without_the_clear_the_renewed_bridge_binds_under_the_retired_identity``)."""
    from rendering.quick.scene_controller import QuickSceneController

    monkeypatch.setattr(QuickSceneController, "discard_unowned_visualizer_admission", lambda self: None)
    seam, _old_bridge, old_identity, new_bridge = _renewed_through_the_seam(real_owner_rig, "spectrum")
    first = next(identity for bridge, identity in seam.syncs if bridge is new_bridge)
    assert first != old_identity and first.activation_id > old_identity.activation_id

# --- an Expanded Visualizer takeover across the renewal ---------------------------------------------------------------------

def _expanded_start(m, monkeypatch):
    """The stand-in owner admitted and expanded display-wide through the real takeover coordinator."""
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from engine import display_manager as dm

    def set_expanded_display(self, expanded, *, animate=False, on_complete=None, **_k):
        self.expanded_display = bool(expanded)
        if on_complete is not None:
            on_complete()
        return True

    owner_class = owner_module.QuickDisplayVisualizerOwner           # vrig's stand-in
    monkeypatch.setattr(owner_class, "expanded_display_fade_half_s", 0.25, raising=False)
    monkeypatch.setattr(owner_class, "expanded_display", False, raising=False)
    monkeypatch.setattr(owner_class, "expanded_display_transition_active", False, raising=False)
    monkeypatch.setattr(owner_class, "set_expanded_display", set_expanded_display, raising=False)
    manager_class = type(m.manager)
    capable = {"value": True}
    monkeypatch.setattr(manager_class, "_expanded_display_mode_capable", lambda self, _mode: capable["value"])
    monkeypatch.setattr(manager_class, "_expanded_display_requested", lambda self: True)
    monkeypatch.setattr(manager_class, "_persist_expanded_display_requested", lambda self, _value: None)
    monkeypatch.setattr(manager_class, "_publish_expanded_overlays", lambda self: None)
    monkeypatch.setattr(dm, "_publish_expand_glyph", lambda *a, **k: None)
    _admit_at_start(m)                                   # its admission evaluates the takeover's intent: restored
    coordinator = m.manager._expanded_display_coordinator
    unit = m.manager._quick_visualizer_unit
    assert coordinator is not None and coordinator.covered_unit is unit
    assert unit.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered") is True
    return unit, capable


def _record_cover_changes(m, monkeypatch):
    """Per display, each cover change that took effect: (covered, fade_s, the display's reveal gate at that moment)."""
    from rendering.quick.scene_controller import QuickSceneController

    changes = {id(unit.runtime.scene_controller): [] for unit in m.manager.displays}
    real = QuickSceneController.set_ordinary_widgets_covered

    def recording(self, covered, *, fade_s=0.0):
        changed = real(self, covered, fade_s=fade_s)
        if changed and id(self) in changes:
            gate = round(self._ordinary_widget_host._startup_reveal_opacity, 3)
            changes[id(self)].append((bool(covered), float(fade_s), gate))
        return changed

    monkeypatch.setattr(QuickSceneController, "set_ordinary_widgets_covered", recording)
    return changes


def _covered(unit):
    return unit.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered")


def test_a_display_the_takeover_covers_again_keeps_its_cover_through_the_release_and_the_renewal(vrig, monkeypatch):
    """The release at the open holds the takeover's cover (``hold_cover_for_release``): the expanded display's widgets
    stay covered under the card's still for the whole session, and the unpark's fresh owner restores the expansion
    before the hold ends, so the cover never changes at all."""
    m = vrig
    expanded, _capable = _expanded_start(m, monkeypatch)
    _startup_revealed(m)
    other = next(unit for unit in m.manager.displays if unit is not expanded)
    changes = _record_cover_changes(m, monkeypatch)
    m.rig.open()
    m.rig.drain()
    assert _running(m) is None and _covered(expanded) is True and _covered(other) is False
    _deliver()
    _close(m.rig)
    assert m.rig.stops == []
    coordinator = m.manager._expanded_display_coordinator
    assert coordinator.covered_unit is m.manager._quick_visualizer_unit is expanded
    assert _covered(expanded) is True and _covered(other) is False
    assert changes[id(expanded.runtime.scene_controller)] == []
    assert changes[id(other.runtime.scene_controller)] == []
    assert _gates(m) == {1.0} and expanded.runtime.scene_controller._visualizer_startup_reveal_opacity == 1.0


def test_a_display_the_takeover_releases_uncovers_behind_the_gate_and_comes_back_with_the_reveal(vrig, monkeypatch):
    m = vrig
    expanded, capable = _expanded_start(m, monkeypatch)
    _startup_revealed(m)
    capable["value"] = False                     # the renewed owner's mode no longer takes the display
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert m.rig.stops == []
    assert m.manager._expanded_display_coordinator.covered_unit is None
    assert all(_covered(unit) is False for unit in m.manager.displays)
    assert changes[id(expanded.runtime.scene_controller)] == [(False, 0.25, 0.0)]
    assert _gates(m) == {1.0}


def test_negative_control_without_the_gate_close_the_takeovers_uncover_fades_old_widgets_in(vrig, monkeypatch):
    from engine.display_manager import DisplayManager

    m = vrig
    expanded, capable = _expanded_start(m, monkeypatch)
    _startup_revealed(m)
    capable["value"] = False
    monkeypatch.setattr(DisplayManager, "_close_gates_for_renewal",
                        lambda self: setattr(self, "_settings_exit_reveal_pending", True))
    monkeypatch.setattr(DisplayManager, "fade_out_for_settings_exit", lambda self, on_faded: False)
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert changes[id(expanded.runtime.scene_controller)] == [(False, 0.25, 1.0)]


# --- L4-b: interruptions of the renewal's fade ------------------------------------------------------------------------------
#
# Gate: never a lane hidden for good or black, never a double fade, never a freeze while a session is open. Cited, not
# rebuilt: a reopen during each reveal phase and the freeze it defers (above), a process exit and the manager's cleanup
# during the fade-out (above), the freeze fenced to its generation across a replacement (below), the displays' input held
# through the fade-out, so no Edit or glyph press lands in it (above). A session lock reaches the saver only as display
# power (the engine has no lock edge of its own).

def _finish_the_reveal(m, hold, length):
    """Steps whichever phase runs to its end, then the lift (a step past a phase's length ends it)."""
    for _phase in range(2):
        if m.manager._settings_exit_reveal is not None:
            _step(m, hold + length + LIFT_MS)
    assert m.manager._settings_exit_reveal is None


def _settled(m):
    """The gate: every lane shown, PAUSED down, no exit work left running, no rebuild."""
    assert m.rig.stops == [] and _gates(m) == {1.0} and _paused(m) == {0.0}
    assert m.manager._settings_exit_reveal is None and m.manager._settings_exit_fade_out is None


def test_a_request_during_the_fade_out_is_kept_and_opens_settings_once_the_renewal_is_done(frig, monkeypatch):
    """The session is closing, so a Settings request in the fade-out is kept (``refocus_session``), never a second
    session or a cancelled fade-out: the close renews once and replays the request once; the reopened session lands
    on the renewal's reveal (cancelled with every gate open, PAUSED back up, the freeze deferred); its own close renews
    and freezes once, after its reveal."""
    from engine import engine_handlers

    m = frig
    _startup_revealed(m)
    _held_fade_out(m)
    hold, length = _held_reveal(m)
    bound = sum(len(unit.presenter.bound_widget_ids) for unit in m.manager.displays)    # one retirement each per renewal
    events = _record_order(m)
    _gc_policy(m, events)
    replayed: list = []
    monkeypatch.setattr(engine_handlers, "request_settings_requested",
                        lambda engine, *, target="": replayed.append(target))
    _visit(m)
    fade = m.manager._settings_exit_fade_out
    m.rig.open()                                                    # the press during the fade-out
    assert m.manager._settings_exit_fade_out is fade and m.rig.engine._settings_request_after_close == ""
    assert replayed == [] and not [e for e in events if e[0] == "retire"]
    fade._timeline.setCurrentTime(FADE_OUT_MS)
    first = [e for e in events if e[0] == "retire"]
    assert len(first) == bound and replayed == [""]                # renewed once, replayed once
    assert m.manager._settings_exit_reveal is not None             # the renewal's reveal has started
    m.rig.open()                                                    # the replayed request lands
    m.rig.drain()
    assert m.manager._settings_exit_reveal is None and _gates(m) == {1.0} and _paused(m) == {1.0}
    assert ("freeze",) not in events                                # never while a session is open
    _close(m.rig)
    m.manager._settings_exit_fade_out._timeline.setCurrentTime(FADE_OUT_MS)
    assert ("freeze",) not in events                                # not inside the reveal either
    _finish_the_reveal(m, hold, length)
    _settled(m)
    assert len([e for e in events if e[0] == "retire"]) == 2 * len(first)
    assert events.count(("freeze",)) == 1 and events[-1] == ("freeze",)


@pytest.mark.parametrize("phase", ["gates", "lift"])
def test_display_power_off_during_the_reveal_lets_it_finish_behind_the_dark_displays(frig, phase):
    """The power edge snaps transitions and parks the Visualizer, never the gates or PAUSED: the reveal runs to its end
    behind the dark displays, and power on finds the settled layer (nothing to fade again)."""
    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    _visit(m)
    _step(m, hold + length // 2)
    if phase == "lift":
        _step(m, hold + length)
        _step(m, LIFT_MS // 2)
    m.manager.set_display_power(False, generation=1)
    assert m.manager._settings_exit_reveal is not None             # not cancelled, not snapped
    _finish_the_reveal(m, hold, length)
    _settled(m)
    m.manager.set_display_power(True, generation=2)
    _settled(m)


def test_display_power_off_during_the_fade_out_admits_no_owner_until_power_on(real_owner_rig, monkeypatch):
    """Displays off while the old layer fades out: the Visualizer, released since the open, stays released through
    the renewal and the unpark (no admission while the displays are off: decision 2), and power on admits a fresh,
    unparked owner."""
    m = real_owner_rig
    m.monkeypatch = monkeypatch
    _visit(m)                                       # the store names the Visualizer: admitted at the unpark
    old = _running(m)
    assert old is not None
    _startup_revealed(m)
    _held_fade_out(m)
    _visit(m)
    m.manager.set_display_power(False, generation=1)
    m.manager._settings_exit_fade_out._timeline.setCurrentTime(FADE_OUT_MS)
    assert m.rig.stops == [] and _running(m) is None and old.is_retired and _attached(m) == []
    assert m.manager._visualizer_released is True
    assert _gates(m) == {1.0} and _paused(m) == {0.0}
    m.manager.set_display_power(True, generation=2)
    new = _running(m)
    assert new is not None and new is not old and m.manager._visualizer_released is False
    assert new.park_reasons == frozenset() and new.display_power_on is True


def test_negative_control_without_the_refusal_the_renewal_admits_an_owner_behind_the_dark_displays(real_owner_rig,
                                                                                                   monkeypatch):
    from engine.display_manager import DisplayManager

    m = real_owner_rig
    m.monkeypatch = monkeypatch
    _visit(m)
    _startup_revealed(m)
    _held_fade_out(m)
    _visit(m)
    m.manager.set_display_power(False, generation=1)
    monkeypatch.setattr(DisplayManager, "_visualizer_held_reason", lambda self: None)
    m.manager._settings_exit_fade_out._timeline.setCurrentTime(FADE_OUT_MS)
    assert m.manager.display_power_on is False and _running(m) is not None


def test_edit_entered_during_the_reveal_leaves_no_lane_hidden(frig):
    """The displays' input is live again once the fade-out has ended, so Edit can open mid-reveal: the reveal still ends
    with every gate open and PAUSED down, and so does Edit's Cancel."""
    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    _visit(m)
    _step(m, hold + length // 2)
    assert m.manager._start_quick_custom_layout_session(m.manager.displays[0])
    try:
        _finish_the_reveal(m, hold, length)
        _settled(m)
    finally:
        m.manager.cancel_custom_layout_session()
    assert not m.manager._quick_custom_layout_owner.is_active
    _settled(m)


def test_the_takeover_glyph_pressed_during_the_reveal_composes_with_it(vrig, monkeypatch):
    """A collapse pressed mid-reveal uncovers the display's widgets with the takeover's own fade while the gate keeps
    rising (one fade each, never a fade run twice); after the reveal they are shown. An expand pressed then covers them
    again, by the takeover, not the gate."""
    m = vrig
    expanded, _capable = _expanded_start(m, monkeypatch)
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert _covered(expanded) is True
    _step(m, hold + length // 2)
    (gate,) = _gates(m)
    mark = len(changes[id(expanded.runtime.scene_controller)])     # the renewal's own changes are behind the gate (above)
    assert m.manager._route_quick_visualizer_expand_glyph(expanded, False)
    assert _covered(expanded) is False
    assert changes[id(expanded.runtime.scene_controller)][mark:] == [(False, 0.25, gate)] and 0.0 < gate < 1.0
    _finish_the_reveal(m, hold, length)
    _settled(m)
    assert all(_covered(unit) is False for unit in m.manager.displays)
    assert m.manager._route_quick_visualizer_expand_glyph(expanded, True)
    assert _covered(expanded) is True and _gates(m) == {1.0}


# --- the real collector: thawed through the retirements, frozen again after the renewed layer's reveal -----------------------

def test_the_real_policy_is_thawed_through_the_retirements_and_frozen_again_after_the_exit(frig):
    from core.performance.gc_policy import RuntimeGCPolicy
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    policy = RuntimeGCPolicy()
    at_retire: list = []
    retire = QuickDisplayPresenter.retire_live_family_widget
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget",
                          lambda self, widget_id: at_retire.append(gc.get_freeze_count()) or retire(self, widget_id))
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy", policy)
    assert policy.start() and policy.freeze_stable_generation() and gc.get_freeze_count() > 0
    try:
        _visit(m)
        assert m.rig.stops == []
        assert at_retire and set(at_retire) == {0}                     # nothing frozen while the owners retire
        assert policy._frozen is True and gc.get_freeze_count() > 0    # the renewed layer is in the frozen set
    finally:
        policy.stop()
        gc.unfreeze()


def test_the_freeze_after_the_renewal_is_fenced_to_its_generation(frig):
    m = frig
    events: list = []
    _gc_policy(m, events)
    engine = m.rig.engine
    s._freeze_after_the_renewal(engine, m.manager)
    engine.display_manager = SimpleNamespace()                       # replaced before the fade ended
    try:
        m.rig.drain()
    finally:
        engine.display_manager = m.manager
    assert ("freeze",) not in events


def test_an_engine_not_running_at_the_fade_end_records_the_skip_for_the_next_close(frig, monkeypatch):
    m = frig
    events: list = []
    _gc_policy(m, events)
    engine = m.rig.engine
    engine._reveal_freeze_skipped_for_session = False
    s._freeze_after_the_renewal(engine, m.manager)
    monkeypatch.setattr(engine, "_get_state", lambda: SimpleNamespace(name="PAUSED"))
    m.rig.drain()
    assert ("freeze",) not in events and engine._reveal_freeze_skipped_for_session is True


def test_a_refusal_after_the_unpark_parks_again_before_the_logged_rebuild(frig, caplog):
    from engine.display_manager import DisplayManager

    m = frig
    events = _record_order(m)

    def refuse(self, admitted):
        raise RuntimeError("synthetic refusal after the unpark")

    m.monkeypatch.setattr(DisplayManager, "finish_live_presence", refuse)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD and "presence after the unpark: " in caplog.text
    parks = [e for e in events if e[0] == "park"]
    assert parks[-2:] == [("park", False), ("park", True)]
