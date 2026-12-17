"""Auto-Resume (decision 20 of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``): the saver ends a pause only
AUTO-PAUSE holds, at the next input anywhere on the PC or at the displays' wake, as a click on Pause would. It never
ends a user, Settings or Minimize pause, listens only while it may resume, and the input that resumed does nothing else.

The rule runs on ``test_auto_pause``'s manual clock and scheduler; the real Windows registration is made here and hears
one posted message, so no input is injected into the PC."""
from __future__ import annotations

import ctypes
import os
import random
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt

from engine.auto_pause import ACTIVITY_RESUME_DELAY_S, DISPLAY_LOSS_GRACE_S
from engine.pause_owner import (
    AUTO_PAUSE_REASONS, PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PAUSE_MINIMIZED, PAUSE_REASONS,
    PAUSE_SETTINGS_SESSION, PAUSE_USER,
)
from tests.test_auto_pause import _Rig
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows' own input notice")
MINUTE = 1 / 60.0

ON = {"auto_enabled": True, "auto_resume_enabled": True}
IDLE = {**ON, "auto_idle_enabled": True, "auto_idle_minutes": 10}


class _Watch:
    """The platform's watch: ``type()`` is one input somewhere on the PC."""

    def __init__(self) -> None:
        self.started = self.ended = 0
        self.on_input = None

    def __call__(self, on_input):
        assert self.on_input is None, "two watches at once"
        self.started += 1
        self.on_input = on_input
        return self

    def cancel(self) -> None:
        self.ended += 1
        self.on_input = None

    @property
    def listening(self) -> bool:
        return self.on_input is not None

    def type(self) -> bool:
        return bool(self.on_input is not None and self.on_input())


def _paused(reason=PAUSE_AUTO_IDLE, **values):
    """A rig whose saver AUTO-PAUSE has paused for ``reason``, past the pause's first moments."""
    watch = _Watch()
    rig = _Rig(watch=watch, **{**IDLE, "auto_time_enabled": reason == PAUSE_AUTO_TIME, "auto_time_minutes": 5,
                               "auto_display_enabled": True, **values})
    if reason == PAUSE_AUTO_IDLE:
        rig.tick(10.1)
    elif reason == PAUSE_AUTO_TIME:
        rig.tick(5.1)
    else:
        rig.lose()
    assert rig.owner.reasons == {reason}
    rig.tick(1)
    return rig, watch


# ---------------------------------------------------------------------------------------------------- on activity


@pytest.mark.parametrize("reason", sorted(AUTO_PAUSE_REASONS))
def test_activity_ends_an_automatic_pause_whichever_trigger_began_it(reason):
    rig, watch = _paused(reason)
    assert watch.listening
    assert watch.type() is True                     # taken: the platform stops telling
    assert rig.owner.paused                         # the resume follows from the event loop, not inside the notice
    rig.tick(MINUTE)
    assert rig.owner.reasons == frozenset() and not watch.listening
    assert watch.started == watch.ended == 1


def test_it_is_off_by_default_and_then_nothing_is_ever_listened_for():
    rig, watch = _paused(auto_resume_enabled=False)
    assert watch.started == 0
    rig.auto.note_move()
    rig.tick(5)
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE}


@pytest.mark.parametrize("off", ["auto_resume_enabled", "auto_resume_activity_enabled"])
def test_each_switch_turns_it_off(off):
    rig, watch = _paused(**{off: False})
    assert watch.started == 0 and rig.owner.paused


def test_nothing_is_listened_for_while_the_saver_runs():
    watch = _Watch()
    rig = _Rig(watch=watch, **IDLE)
    for _ in range(20):
        rig.tick(5)
        rig.auto.note_move()
    assert watch.started == 0 and not rig.owner.paused


def test_the_first_moments_of_a_pause_count_nothing():
    watch = _Watch()
    rig = _Rig(watch=watch, **ON, auto_time_enabled=True, auto_time_minutes=5)
    rig.tick(5.001)
    assert rig.owner.reasons == {PAUSE_AUTO_TIME}
    assert watch.type() is False and watch.listening            # a hand already moving: not taken, still heard
    rig.tick(ACTIVITY_RESUME_DELAY_S / 60.0)
    assert watch.type() is True
    rig.tick(MINUTE)
    assert not rig.owner.paused


def test_a_stream_of_input_resumes_once():
    rig, watch = _paused()
    edges = []
    rig.owner.observe(lambda reason, active: edges.append((reason, active)))
    on_input = watch.on_input
    assert [on_input() for _ in range(50)] == [True] * 50       # a mouse's queued moves
    rig.tick(MINUTE)
    assert edges == [(PAUSE_AUTO_IDLE, False)] and on_input() is False


def test_the_idle_clock_restarts_at_the_resume_and_the_next_idle_period_pauses_again():
    rig, watch = _paused()
    watch.type()
    rig.tick(9.9)
    assert not rig.owner.paused
    rig.tick(0.2)
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE} and watch.listening


def test_without_a_pc_wide_notice_movement_over_the_saver_is_the_activity():
    rig = _Rig(watch=lambda _on_input: None, **IDLE)
    rig.tick(11)
    assert rig.owner.paused
    rig.auto.note_move()
    rig.tick(MINUTE)
    assert not rig.owner.paused


# ---------------------------------------------------------------------------------------------------- what it never ends


@pytest.mark.parametrize("other", [PAUSE_USER, PAUSE_MINIMIZED])
@pytest.mark.parametrize("first", [True, False])
def test_it_never_ends_a_manual_or_a_minimize_pause(other, first):
    watch = _Watch()
    rig = _Rig(watch=watch, **IDLE)
    if first:
        rig.owner.set_reason(other, True)
    rig.tick(11)
    if not first:
        assert watch.listening
        rig.owner.set_reason(other, True)
    held = rig.owner.reasons
    assert held == {other, PAUSE_AUTO_IDLE} and not watch.listening
    rig.auto.note_move()
    rig.owner.set_display_power(False, generation=1)
    rig.auto.settle_before_wake()
    rig.owner.set_display_power(True, generation=2)
    rig.tick(1)
    assert rig.owner.reasons == held


def test_a_manual_pause_alone_is_never_listened_for_nor_ended():
    watch = _Watch()
    rig = _Rig(watch=watch, **ON)
    rig.owner.set_reason(PAUSE_USER, True)
    rig.auto.note_move()
    rig.owner.set_display_power(False, generation=1)
    rig.auto.settle_before_wake()
    rig.owner.set_display_power(True, generation=2)
    rig.tick(60)
    assert watch.started == 0 and rig.owner.reasons == {PAUSE_USER}


def test_settings_taking_the_pause_over_ends_the_listening_and_its_pause_stays():
    rig, watch = _paused()
    on_input = watch.on_input
    assert on_input() is True                       # taken a moment before Settings opens
    rig.owner.set_reason(PAUSE_SETTINGS_SESSION, True)
    assert not watch.listening
    rig.auto.note_move()
    rig.tick(1)
    assert rig.owner.reasons == {PAUSE_SETTINGS_SESSION}
    rig.owner.set_display_power(False, generation=1)
    rig.auto.settle_before_wake()
    rig.owner.set_display_power(True, generation=2)
    assert rig.owner.reasons == {PAUSE_SETTINGS_SESSION}


def test_a_resume_already_owed_is_dropped_by_a_manual_pause_even_one_lifted_at_once():
    rig, watch = _paused()
    assert watch.type() is True
    rig.owner.set_reason(PAUSE_USER, True)
    rig.owner.set_reason(PAUSE_USER, False)
    rig.tick(MINUTE)
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE} and watch.listening       # listening afresh, from its first moments


def test_in_any_order_of_events_it_only_ever_ends_what_auto_pause_holds_alone():
    """Random orders of every reason, the dark, input, losses and edits: each time a reason other than AUTO-PAUSE's own
    held, it still holds afterwards unless its own owner cleared it; and the watch runs exactly when it may resume."""
    rng, straddled = random.Random(20), 0
    for _ in range(60):
        watch = _Watch()
        rig = _Rig(watch=watch, **IDLE, auto_time_enabled=True, auto_time_minutes=25, auto_display_enabled=True)
        rig.screens.add("tv")
        mine, generation, owed = set(), 0, False
        for _step in range(80):
            event = rng.choice(("user", "settings", "minimized", "input", "input", "move", "dark", "wait", "tv", "switch"))
            if event in ("user", "settings", "minimized"):
                reason = {"user": PAUSE_USER, "settings": PAUSE_SETTINGS_SESSION, "minimized": PAUSE_MINIMIZED}[event]
                active = reason not in mine
                rig.owner.set_reason(reason, active)
                mine = {r for r in rig.owner.reasons if r not in AUTO_PAUSE_REASONS}
            elif event == "input":
                watch.type()
            elif event == "move":
                rig.auto.note_move()
            elif event == "dark":
                generation += 1
                on = not rig.owner.state.display_power_on
                if on:
                    rig.auto.settle_before_wake()
                rig.owner.set_display_power(on, generation=generation)
            elif event == "tv":
                rig.lose() if "tv" in rig.screens else rig.back()
            elif event == "switch":
                key = rng.choice(("auto_enabled", "auto_resume_enabled", "auto_resume_activity_enabled",
                                  "auto_resume_display_enabled"))
                rig.values[key] = not rig.values[key]
                rig.auto.on_setting_changed(f"accessibility.pause.{key}", rig.values[key])
            owed = owed and event != "wait" or watch.listening and event in ("input", "move")
            # Often no time passes, so the next event lands between an input and the resume it is owed.
            rig.tick(rng.choice((MINUTE, 0.1, 4, 11)) if event == "wait" else rng.choice((0.0, 0.0, MINUTE)))
            straddled += owed and event not in ("input", "move", "wait")
            reasons = rig.owner.reasons
            assert {r for r in reasons if r not in AUTO_PAUSE_REASONS} == mine, event
            may = (bool(reasons) and reasons <= AUTO_PAUSE_REASONS and rig.values["auto_enabled"]
                   and rig.values["auto_resume_enabled"] and rig.values["auto_resume_activity_enabled"])
            assert watch.listening == may, (event, reasons)
        held = rig.owner.reasons
        rig.auto.close()                            # whatever was still owed goes with it
        rig.tick(60)
        assert not watch.listening and watch.started == watch.ended and rig.owner.reasons == held
    assert straddled > 20                           # the walk did put events between an input and its resume


def test_every_pause_reason_is_either_auto_pauses_or_out_of_its_reach():
    assert set(PAUSE_REASONS) - AUTO_PAUSE_REASONS == {PAUSE_USER, PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED}


# ---------------------------------------------------------------------------------------------------- on display wake


def _dark(rig, minutes: float) -> None:
    rig.owner.set_display_power(False, generation=1)
    rig.tick(minutes)


def _wake(rig) -> list:
    """The engine's order: settle in the dark, then apply the wake. The states the sink is handed."""
    states = []
    rig.owner.bind(SimpleNamespace(apply_pause_state=lambda state, _previous: bool(states.append(state))))
    states.clear()
    rig.auto.settle_before_wake()
    rig.owner.set_display_power(True, generation=2)
    return states


@pytest.mark.parametrize("reason", sorted(AUTO_PAUSE_REASONS))
def test_a_wake_ends_an_automatic_pause_in_the_dark_so_the_wake_itself_is_one_running_edge(reason):
    rig, _watch = _paused(reason, auto_resume_activity_enabled=False)
    _dark(rig, 60)
    assert rig.owner.paused
    states = _wake(rig)
    assert [(state.paused, state.display_power_on) for state in states] == [(False, False), (False, True)]
    rig.tick(DISPLAY_LOSS_GRACE_S / 60.0 + 1)
    assert not rig.owner.paused


@pytest.mark.parametrize("trigger", ["idle", "time"])
def test_what_came_due_in_the_dark_never_pauses_and_is_spent(trigger):
    values = {"auto_idle_enabled": trigger == "idle", "auto_time_enabled": trigger == "time", "auto_time_minutes": 10,
              "auto_idle_minutes": 10}
    rig = _Rig(**ON, **values)
    _dark(rig, 60)
    states = _wake(rig)
    assert all(not state.paused for state in states) and not rig.owner.paused
    rig.tick(9)
    assert not rig.owner.paused                     # nor just after the wake
    rig.tick(2)
    assert rig.owner.paused == (trigger == "idle")  # a fresh idle period pauses again; the one timed pause is spent


def test_negative_control_without_it_the_same_wakes_are_to_a_paused_saver():
    rig, _watch = _paused(auto_resume_display_enabled=False, auto_resume_activity_enabled=False)
    _dark(rig, 60)
    assert _wake(rig)[-1].paused
    rig = _Rig(**{**ON, "auto_resume_display_enabled": False}, auto_time_enabled=True, auto_time_minutes=10)
    _dark(rig, 60)
    assert _wake(rig)[-1].paused


def test_a_lost_displays_return_ends_any_automatic_pause_even_where_its_loss_pauses_nothing():
    rig, _watch = _paused(auto_display_enabled=False, auto_resume_activity_enabled=False)
    rig.lose()
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE}           # the loss itself pauses nothing
    rig.screens.add("another")
    rig.auto.on_displays_changed()
    assert rig.owner.paused                                 # a different display is no return
    rig.back()
    assert not rig.owner.paused


def test_negative_control_without_it_a_return_ends_only_the_pause_its_own_loss_began():
    rig, _watch = _paused(auto_resume_display_enabled=False, auto_resume_activity_enabled=False)
    rig.lose()
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY}
    rig.back()
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE}


def test_a_monitor_gone_for_good_never_blocks_the_return_of_another():
    """It did while every lost display had to be back first."""
    rig, _watch = _paused(auto_display_enabled=False, auto_resume_activity_enabled=False)
    rig.lose("old")
    rig.lose("tv")
    rig.back("tv")
    assert not rig.owner.paused
    rig.tick(11)
    assert rig.owner.paused
    rig.auto.on_displays_changed()                          # a change with nothing new back
    assert rig.owner.paused
    rig.lose("tv")
    rig.back("tv")
    assert not rig.owner.paused


def test_negative_control_without_it_every_lost_display_must_be_back():
    rig, _watch = _paused(PAUSE_AUTO_DISPLAY, auto_resume_enabled=False)
    rig.lose("second")
    rig.back("second")
    assert rig.owner.reasons == {PAUSE_AUTO_DISPLAY}
    rig.back("tv")
    assert not rig.owner.paused


@pytest.mark.parametrize("off", ["auto_resume_enabled", "auto_resume_display_enabled"])
def test_switching_it_off_forgets_the_displays_it_waited_for(off):
    rig, _watch = _paused(auto_display_enabled=False, auto_resume_activity_enabled=False)
    rig.lose()
    for value in (False, True):
        rig.values[off] = value
        rig.auto.on_setting_changed(f"accessibility.pause.{off}", value)
    rig.back()
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE}


def test_a_loss_from_before_the_display_trigger_was_on_never_pauses():
    rig = _Rig(**ON, auto_display_enabled=False)
    rig.lose("old")
    rig.values["auto_display_enabled"] = True
    rig.auto.on_setting_changed("accessibility.pause.auto_display_enabled", True)
    rig.auto.on_display_lost("tv")
    rig.back("tv")                                          # back within its own grace
    rig.tick(1)
    assert not rig.owner.paused


def test_a_display_still_missing_after_the_wake_does_not_pause_what_the_wake_resumed():
    rig, _watch = _paused(PAUSE_AUTO_DISPLAY, auto_resume_activity_enabled=False)
    _dark(rig, 60)
    _wake(rig)
    rig.tick(DISPLAY_LOSS_GRACE_S / 60.0 + 1)
    assert not rig.owner.paused


# ---------------------------------------------------------------------------------------------------- the input behind it


@pytest.fixture
def clock(monkeypatch):
    import rendering.runtime_input as runtime_input

    now = [100.0]
    monkeypatch.setattr(runtime_input, "time", SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0]))
    runtime_input.forget_display_wake()
    yield now
    runtime_input.forget_display_wake()


def test_the_space_that_resumed_does_not_play_and_the_next_one_does(qt_app, clock):
    from rendering.runtime_input import WAKE_GUARD_S, note_auto_resume
    from tests.test_waking_input import _key, _owner

    owner, heard = _owner(interactive=True)
    note_auto_resume()
    assert owner.handle_key_press(_key(Qt.Key.Key_Space, " ")) is True and heard == []
    clock[0] += WAKE_GUARD_S
    owner.handle_key_press(_key(Qt.Key.Key_Space, " "))
    assert heard == ["play_pause_requested"]


def test_a_click_on_its_way_to_paused_reaches_nothing_beneath_it_and_exits_still_exit(qt_app, clock):
    from rendering.runtime_input import RESUME_CLICK_GUARD_S, WAKE_GUARD_S, note_auto_resume, waking_input
    from tests.test_waking_input import _key, _owner

    note_auto_resume()
    clock[0] += (WAKE_GUARD_S + RESUME_CLICK_GUARD_S) / 2
    assert waking_input("mousePressEvent") and not waking_input("keyPressEvent")
    clock[0] += RESUME_CLICK_GUARD_S
    assert not waking_input("mousePressEvent")
    note_auto_resume()
    owner, heard = _owner(interactive=False)
    owner.handle_key_press(_key(Qt.Key.Key_A, "a"))
    assert heard == ["exit_requested"]


def test_the_guard_is_up_the_moment_the_input_is_taken_before_the_resume_runs(clock):
    """Windows tells the watch and the saver's window in the same turn of the event loop; the resume follows it."""
    from rendering.runtime_input import note_auto_resume, waking_input

    watch = _Watch()
    rig = _Rig(watch=watch, taken=note_auto_resume, **IDLE)
    rig.tick(10.001)
    assert watch.type() is False and not waking_input("keyPressEvent")      # not taken yet: nothing is guarded
    rig.tick(1)
    assert watch.type() is True
    assert rig.owner.paused and waking_input("keyPressEvent")


def test_a_resume_no_input_began_guards_nothing():
    """At a wake the waking input has its own guard; a display's return has no input behind it at all."""
    taken = []
    for event in ("wake", "return"):
        rig = _Rig(watch=_Watch(), taken=lambda: taken.append(1), **IDLE)
        rig.lose()
        rig.tick(11)
        if event == "wake":
            _dark(rig, 60)
            _wake(rig)
        else:
            rig.back()
        assert not rig.owner.paused
    assert taken == []


def test_the_engine_wires_the_pcs_notice_and_the_guard_to_its_auto_pause():
    from core.user_activity import watch_user_activity
    from engine.screensaver_engine import ScreensaverEngine
    from rendering.runtime_input import note_auto_resume

    auto = ScreensaverEngine().auto_pause
    assert auto._watch is watch_user_activity and auto._input_taken is note_auto_resume


# ---------------------------------------------------------------------------------------------------- the real displays


def test_resumed_in_the_dark_the_real_displays_wake_running_with_paused_gone(frig):
    """Through the live DisplayManager: the resume in the dark starts no work, and the wake is to a running saver."""
    from tests.test_paused_click_resume import _owner, _shown
    from tests.test_settings_paused_overlay import _overlay

    m = frig
    _shown(m, PAUSE_AUTO_IDLE)
    owner = _owner(m)
    owner.set_display_power(False, generation=1)
    assert owner.manual_resume() is True
    assert not owner.paused and owner.state.work_held               # still dark: nothing runs yet
    assert m.manager.display_power_on is False
    owner.set_display_power(True, generation=2)
    assert not owner.state.work_held and m.manager.display_power_on
    for coordinator in (m.manager._paused_glow_pulse, m.manager._settings_paused_fade):     # to their ends, if running
        if coordinator is not None:
            coordinator._timeline.setCurrentTime(coordinator._timeline.duration())
    assert _overlay(m) == {0.0}


# ---------------------------------------------------------------------------------------------------- Windows' own notice


class _Device(ctypes.Structure):
    _fields_ = [("page", ctypes.c_ushort), ("usage", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("target", ctypes.c_void_p)]


def _registered() -> list[tuple[int, int, int]]:
    """The process's raw input registrations: (usage page, usage, target window)."""
    user32, count = ctypes.WinDLL("user32"), ctypes.c_uint(0)
    user32.GetRegisteredRawInputDevices(None, ctypes.byref(count), ctypes.sizeof(_Device))
    devices = (_Device * max(1, count.value))()
    found = user32.GetRegisteredRawInputDevices(devices, ctypes.byref(count), ctypes.sizeof(_Device))
    return [(d.page, d.usage, d.target) for d in devices[:max(0, found)]]


@windows_only
def test_the_real_notice_hears_one_input_and_leaves_nothing_registered(qt_app):
    from core.user_activity import watch_user_activity
    from core.windows.input_activity import WM_INPUT

    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.IsWindow.argtypes = [ctypes.c_void_p]
    before, heard, answers = _registered(), [], iter((False, True))

    def on_input() -> bool:
        heard.append(1)
        return next(answers)

    watch = watch_user_activity(on_input)
    try:
        hwnd = watch.hwnd
        assert sorted(set(_registered()) - set(before)) == [(1, 2, hwnd), (1, 6, hwnd)]     # mouse and keyboard
        user32.PostMessageW(hwnd, 0x0400, 0, 0)                 # negative control: another message is no input
        for _ in range(4):
            user32.PostMessageW(hwnd, WM_INPUT, 1, 0)
        for _ in range(3):
            qt_app.processEvents()
        assert len(heard) == 2                                  # refused once, taken once, the rest unheard
        assert _registered() == before and not watch.listening
    finally:
        watch.cancel()
    assert not user32.IsWindow(hwnd)


@windows_only
def test_the_notice_never_reads_what_was_typed():
    from pathlib import Path

    import core.windows.input_activity as module

    code = Path(module.__file__).read_text(encoding="utf-8").partition('"""')[2].partition('"""')[2]
    assert "GetRawInputData" not in code and "GetKeyState" not in code


def test_where_the_platform_cannot_tell_there_is_no_watch(monkeypatch):
    import core.user_activity as activity

    monkeypatch.setattr(activity, "os", SimpleNamespace(name="posix"))
    assert activity.watch_user_activity(lambda: True) is None
