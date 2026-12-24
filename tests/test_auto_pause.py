"""AUTO-PAUSE (Current_Plan 13.6; design decisions 9, 11, 12, 18): three triggers through the one pause owner, default
OFF, the time triggers on ONE single-shot deadline (armed only while needed), nothing evaluated while off. An injected
clock, an injected scheduler, an injected PC activity probe and injected edges prove each trigger; no real N-minute
run."""
from __future__ import annotations

import pytest

from types import SimpleNamespace

from core.settings.default_contract import require_canonical_default
from engine.application_kernel import ApplicationKernel, screen_key_present
from engine.auto_pause import DISPLAY_LOSS_GRACE_S, AutoPause
from engine.display_manager import WAKE_SETTLE_MS
from engine.pause_owner import PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PauseOwner
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

KEYS = ("auto_enabled", "auto_time_enabled", "auto_time_minutes", "auto_idle_enabled", "auto_idle_minutes",
        "auto_display_enabled", "auto_resume_enabled", "auto_resume_activity_enabled", "auto_resume_display_enabled")


class _Sink:
    def apply_pause_state(self, state, previous):
        return False


class _Timer:
    def __init__(self, due: float, callback) -> None:
        self.due, self.callback, self.cancelled = due, callback, False

    def cancel(self) -> bool:
        self.cancelled = True
        return True


SETTLE_S = WAKE_SETTLE_MS / 1000.0


class _Rig:
    """The AutoPause on a manual clock and a manual single-shot scheduler: ``tick(minutes)`` moves time and fires the
    deadlines that fall due, in order, exactly as the one timer would (no rotation tick exists any more)."""

    def __init__(self, *, schedule_fires: bool = True, activity=None, watch=None, taken=None, **values) -> None:
        self.screens: set[str] = set()                  # the screen keys in the screen list (decision 19)
        self.now = 1000.0
        self.reads: list[str] = []
        self.arms: list[float] = []
        self.timers: list[_Timer] = []
        self._fires = schedule_fires
        self.values = {key: require_canonical_default(f"accessibility.pause.{key}") for key in KEYS}
        self.values.update(values)
        self.owner = PauseOwner()
        self.owner.bind(_Sink())
        self.auto = AutoPause(self.owner, self._read, clock=lambda: self.now, schedule=self._schedule,
                              activity=activity, present=lambda key: key in self.screens, watch=watch,
                              input_taken=taken, settle=self._settle)
        self.settling = None                            # the live displays' settle (decision 20)
        self.auto.begin_run()

    def _schedule(self, seconds: float, callback):
        self.arms.append(seconds)
        timer = _Timer(self.now + seconds, callback)
        if self._fires:
            self.timers.append(timer)
        return timer

    def _settle(self) -> bool:
        """As the display manager's: begun again, it starts over."""
        if self.settling is not None:
            self.settling.cancelled = True
        self.settling = _Timer(self.now + SETTLE_S, self.auto.on_wake_settled)
        self.timers.append(self.settling)
        return True

    @property
    def armed(self) -> bool:
        return any(not timer.cancelled for timer in self.timers)

    def _read(self, key: str):
        self.reads.append(key)
        return self.values[key.rsplit(".", 1)[1]]

    def lose(self, key: str = "tv") -> None:
        """A selected display leaves the screen list and stays gone past the grace."""
        self.screens.discard(key)
        self.auto.on_display_lost(key)
        self.tick(DISPLAY_LOSS_GRACE_S / 60.0 + 0.01)

    def back(self, key: str = "tv", *, settled: bool = True) -> None:
        """The display returns: a settled topology change, and the time the displays are given to settle."""
        self.screens.add(key)
        self.auto.on_displays_changed()
        if settled:
            self.tick(SETTLE_S / 60.0 + 0.001)

    def tick(self, advance_minutes: float = 0.0) -> None:
        target = self.now + advance_minutes * 60.0
        while True:
            due = [t for t in self.timers if not t.cancelled and t.due <= target]
            if not due:
                break
            timer = min(due, key=lambda t: t.due)
            self.now = max(self.now, timer.due + 1e-6)      # past the rounding: a real clock moves on by itself
            timer.cancelled = True
            timer.callback()
        self.now = max(self.now, target)


def test_defaults_are_off():
    rig = _Rig()
    assert rig.values["auto_enabled"] is False and not rig.values["auto_time_enabled"]
    rig.tick(10_000)
    rig.lose()
    assert rig.owner.reasons == frozenset()


def test_nothing_is_evaluated_while_off_beyond_the_master_switch():
    rig = _Rig(auto_time_enabled=True, auto_idle_enabled=True, auto_display_enabled=True)   # master still off
    rig.tick(10_000)
    rig.lose()
    assert rig.owner.reasons == frozenset()
    assert set(rig.reads) == {"accessibility.pause.auto_enabled"}           # only the master is ever read
    assert rig.arms == []                                                   # and nothing is armed


def test_time_trigger_fires_at_n_minutes_once():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=30)
    rig.tick(29.9)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons
    rig.tick(0.2)
    assert PAUSE_AUTO_TIME in rig.owner.reasons
    assert rig.owner.manual_resume() is True
    rig.tick(5)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons                         # once per run: no re-pause right after a resume


def test_negative_control_time_trigger_off_never_fires():
    rig = _Rig(auto_enabled=True, auto_time_enabled=False)
    rig.tick(10_000)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons


def test_idle_trigger_counts_from_the_last_move_and_restarts_at_the_resume():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(6)
    rig.auto.note_move()                                                    # the stamp, per move
    rig.tick(9.5)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # 9.5 minutes since the move
    rig.tick(0.6)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.tick(30)
    rig.owner.manual_resume()                                               # the idle clock restarts here
    rig.tick(9.9)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.tick(0.2)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # one idle period after the resume


def test_movement_leaves_an_idle_pause_and_a_manual_resume_clears_and_rearms_it():
    """Operator, 13 Dec: the idle pause holds until someone resumes it (decision 12 revised)."""
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(11)
    rig.owner.set_reason("user", True)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.auto.note_move()                                                    # input returns
    rig.tick(30)
    rig.auto.note_move()
    assert {PAUSE_AUTO_IDLE, "user"} <= rig.owner.reasons                   # movement resumes nothing
    rig.owner.manual_resume()
    assert rig.owner.reasons == frozenset()
    rig.tick(10.1)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # re-armed at the resume


def test_switching_idle_off_and_on_again_arms_it_again():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(11)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.values["auto_idle_enabled"] = False
    rig.auto.on_setting_changed("accessibility.pause.auto_idle_enabled", False)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.values["auto_idle_enabled"] = True
    rig.auto.on_setting_changed("accessibility.pause.auto_idle_enabled", True)
    rig.tick(10.1)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_negative_control_movement_does_not_clear_auto_time_or_auto_display():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5, auto_display_enabled=True)
    rig.tick(6)
    rig.lose()
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_DISPLAY} <= rig.owner.reasons
    rig.auto.note_move()
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_DISPLAY} <= rig.owner.reasons       # only a manual resume ends them


def test_negative_control_idle_without_its_switch_never_fires():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=False)
    rig.tick(10_000)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons


def test_display_trigger_fires_on_a_lost_display_edge_only_when_enabled():
    rig = _Rig(auto_enabled=True, auto_display_enabled=True)
    rig.tick(1)
    assert PAUSE_AUTO_DISPLAY not in rig.owner.reasons                      # time passing is not an edge
    rig.lose()
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    off = _Rig(auto_enabled=True, auto_display_enabled=False)
    off.lose()
    assert PAUSE_AUTO_DISPLAY not in off.owner.reasons and off.arms == []    # no grace armed either


# ------------------------------------------------------------------------------ display loss (decision 19)
def _tv_rig(**values):
    rig = _Rig(auto_enabled=True, auto_display_enabled=True, **values)
    rig.screens.update({"tv", "monitor"})
    return rig


def test_a_drop_and_return_within_the_grace_is_a_power_on_not_a_loss():
    rig = _tv_rig()
    rig.screens.discard("tv")
    rig.auto.on_display_lost("tv")
    rig.tick(5 / 60)
    rig.back()                                                              # the TV's handshake: back 5 s later
    rig.tick(1)
    assert rig.owner.reasons == frozenset() and not rig.armed               # the grace ended with the return
    quiet = _tv_rig()                                                       # back, but no change edge reached us:
    quiet.screens.discard("tv")
    quiet.auto.on_display_lost("tv")
    quiet.tick(5 / 60)
    quiet.screens.add("tv")
    quiet.tick(1)
    assert quiet.owner.reasons == frozenset()                               # the grace's own look finds it back


def test_a_loss_past_the_grace_pauses_and_the_same_display_returning_resumes():
    rig = _tv_rig()
    rig.screens.discard("tv")
    rig.auto.on_display_lost("tv")
    rig.tick(DISPLAY_LOSS_GRACE_S / 60 - 0.01)
    assert PAUSE_AUTO_DISPLAY not in rig.owner.reasons                      # still inside the grace
    rig.tick(0.02)
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    rig.owner.set_reason("user", True)
    rig.back("monitor")                                                     # a different display: nothing
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    rig.back("tv")
    assert rig.owner.reasons == frozenset({"user"})                         # the user's own pause stays


@pytest.mark.parametrize("dark_first", [True, False])         # a sleeping monitor leaves before or after the edge
def test_a_display_lost_in_the_dark_is_judged_once_after_the_wake(dark_first):
    """C10: a monitor that sleeps leaves the screen list; 15 s later the saver was paused, in the dark, and the wake
    showed PAUSED until the monitor was back."""
    def slept():
        rig = _tv_rig()
        steps = [lambda: rig.owner.set_display_power(False),
                 lambda: (rig.screens.discard("tv"), rig.auto.on_display_lost("tv"))]
        for step in steps if dark_first else reversed(steps):
            step()
        rig.tick(600)
        assert rig.owner.reasons == frozenset()                             # nothing in the dark
        return rig

    back_in_the_dark = slept()
    back_in_the_dark.back()
    back_in_the_dark.owner.set_display_power(True)
    back_in_the_dark.tick(1)
    assert back_in_the_dark.owner.reasons == frozenset() and not back_in_the_dark.armed

    back_after_the_wake = slept()
    back_after_the_wake.owner.set_display_power(True)
    back_after_the_wake.tick(5 / 60)
    back_after_the_wake.back()
    back_after_the_wake.tick(1)
    assert back_after_the_wake.owner.reasons == frozenset()

    gone = slept()
    gone.owner.set_display_power(True)
    gone.tick(DISPLAY_LOSS_GRACE_S / 60 - 0.01)
    assert gone.owner.reasons == frozenset()
    gone.tick(0.02)
    assert gone.owner.reasons == {PAUSE_AUTO_DISPLAY}                       # switched off while the PC slept
    gone.owner.set_display_power(False)
    gone.owner.set_display_power(True)
    assert gone.owner.reasons == {PAUSE_AUTO_DISPLAY} and not gone.armed    # held: no second grace


@pytest.mark.parametrize("fired", [True, False])              # the pause held, or its grace still running
def test_settings_takes_a_display_loss_over_and_its_close_stays_resumed(fired):
    rig = _tv_rig()
    rig.screens.discard("tv")
    rig.auto.on_display_lost("tv")
    if fired:
        rig.tick(DISPLAY_LOSS_GRACE_S / 60 + 0.01)
        assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    rig.owner.set_reason("settings_session", True)
    rig.tick(5)
    assert rig.owner.reasons == {"settings_session"}
    rig.owner.set_reason("settings_session", False)
    rig.tick(5)
    assert rig.owner.reasons == frozenset()                                 # the TV is still gone: the close resumed
    rig.screens.add("tv")
    rig.lose("tv")
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons                          # a later loss is its own


def test_every_display_it_fired_for_must_return():
    rig = _tv_rig()
    rig.lose("tv")
    rig.lose("monitor")                                                     # lost while the pause holds
    rig.back("tv")
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    rig.back("monitor")
    assert rig.owner.reasons == frozenset()


def test_a_manual_resume_or_the_switch_off_forgets_the_lost_displays():
    rig = _tv_rig()
    rig.lose()
    rig.owner.manual_resume()
    rig.owner.set_reason("user", True)
    rig.back()                                                              # nothing waits for it any more
    assert rig.owner.reasons == frozenset({"user"})
    off = _tv_rig()
    off.screens.discard("tv")
    off.auto.on_display_lost("tv")                                          # the grace runs
    off.values["auto_display_enabled"] = False
    off.auto.on_setting_changed("accessibility.pause.auto_display_enabled", False)
    assert not off.armed
    off.tick(1)
    assert off.owner.reasons == frozenset()
    again = _tv_rig()                                                       # after a resume a new loss starts afresh
    again.lose()
    again.owner.manual_resume()
    again.lose()
    assert PAUSE_AUTO_DISPLAY in again.owner.reasons


def test_without_a_screen_list_a_loss_holds_until_a_manual_resume():
    rig = _tv_rig()
    rig.auto._present = None
    rig.lose()
    rig.back()
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons


def test_the_settings_are_read_when_evaluated_so_an_edit_applies_at_once():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=30)
    rig.tick(10)
    rig.values["auto_time_minutes"] = 5                                     # a live Settings edit
    rig.auto.on_setting_changed("accessibility.pause.auto_time_minutes", 5)   # the store's signal re-arms
    rig.tick(0)
    assert PAUSE_AUTO_TIME in rig.owner.reasons


def test_a_manual_resume_clears_every_auto_reason_time_and_display_stay_quiet_and_idle_restarts():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_idle_enabled=True, auto_display_enabled=True,
               auto_time_minutes=1, auto_idle_minutes=10)
    rig.tick(11)
    rig.lose()
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY} <= rig.owner.reasons
    rig.owner.manual_resume()
    assert rig.owner.reasons == frozenset()
    rig.tick(9.9)
    assert rig.owner.reasons == frozenset()                                 # the time trigger fired once per run
    rig.tick(0.2)
    assert rig.owner.reasons == {PAUSE_AUTO_IDLE}                           # the idle clock ran from the resume


def test_a_manual_resume_reports_each_cleared_reason_to_the_observers():
    owner = PauseOwner()
    owner.bind(_Sink())
    edges = []
    owner.observe(lambda reason, active: edges.append((reason, active)))
    for reason in ("user", PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, "minimized"):
        owner.set_reason(reason, True)
    edges.clear()
    owner.manual_resume()
    assert edges == [(PAUSE_AUTO_IDLE, False), (PAUSE_AUTO_TIME, False), ("user", False)]   # never Minimize's
    owner.manual_resume()
    assert len(edges) == 3                                                  # nothing held: no edge


# ------------------------------------------------------------------------ activity anywhere on the PC (decision 18)
class _Pc:
    """The platform's answer: seconds since the PC's last activity, from the rig's clock (``None``: no answer)."""

    def __init__(self) -> None:
        self.rig = None
        self.last: float | None = None
        self.calls = 0
        self.display_held = False
        self.fails = False

    def __call__(self):
        self.calls += 1
        if self.fails:
            raise OSError("probe failed")
        if self.display_held:
            return 0.0
        return None if self.last is None else self.rig.now - self.last


def _pc_rig(**values):
    pc = _Pc()
    rig = _Rig(activity=pc, auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10, **values)
    pc.rig = rig
    pc.last = rig.now
    return rig, pc


def test_activity_elsewhere_on_the_pc_moves_the_idle_deadline():
    rig, pc = _pc_rig()
    rig.tick(7)
    pc.last = rig.now                                                       # typing on another display
    rig.tick(3.1)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons and pc.calls == 1       # asked once, at the deadline
    rig.tick(6.8)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.tick(0.2)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons and pc.calls == 2           # ten minutes after that activity


def test_an_app_holding_the_display_on_keeps_the_idle_pause_away_with_one_wake_per_period():
    rig, pc = _pc_rig()
    pc.display_held = True                                                  # a game or a video
    rig.tick(60.5)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    assert pc.calls == 6 and len(rig.arms) == 7                             # begin_run's arm and one per period
    pc.display_held = False
    rig.tick(10)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_no_answer_or_a_failing_probe_keeps_the_saver_stamp():
    for configure in (lambda pc: setattr(pc, "last", None), lambda pc: setattr(pc, "fails", True)):
        rig, pc = _pc_rig()
        configure(pc)
        rig.tick(10.1)
        assert PAUSE_AUTO_IDLE in rig.owner.reasons and pc.calls == 1


def test_older_pc_activity_never_moves_the_stamp_back():
    rig, pc = _pc_rig()
    pc.last = rig.now - 3600.0                                              # an hour old: the saver's own move is newer
    rig.tick(5)
    rig.auto.note_move()
    rig.tick(9.9)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.tick(0.2)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_the_probe_is_asked_only_at_a_due_idle_deadline():
    rig, pc = _pc_rig(auto_time_enabled=True, auto_time_minutes=3)
    for _ in range(9):
        rig.tick(1)
        rig.auto.note_move()                                                # moves never ask
    assert PAUSE_AUTO_TIME in rig.owner.reasons and pc.calls == 0           # the time trigger's deadline never asks
    idle_off, idle_pc = _pc_rig(auto_time_enabled=True, auto_time_minutes=3)
    idle_off.values["auto_idle_enabled"] = False
    idle_off.tick(30)
    assert idle_pc.calls == 0


def test_the_windows_probe_reads_a_held_display_as_activity():
    import ctypes
    import math
    import os

    if os.name != "nt":
        pytest.skip("the Windows probe")
    from core import user_activity

    idle = user_activity.system_idle_seconds()
    assert idle is not None and math.isfinite(idle) and idle >= 0.0
    es_continuous = 0x80000000
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.SetThreadExecutionState.restype = ctypes.c_uint
    kernel32.SetThreadExecutionState(es_continuous | user_activity.ES_DISPLAY_REQUIRED)
    try:
        assert user_activity.system_idle_seconds() == 0.0
    finally:
        kernel32.SetThreadExecutionState(es_continuous)


def test_srpss_never_holds_a_display_request_itself():
    """Decision 18: a request SRPSS held would read as activity and the idle pause could never fire. Only tools hold
    one (tools/visualizer_live_check.py, tools/display_control.py)."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    product = [root / name for name in ("main.py", "main_dashboard.py", "main_diagnostic.py", "versioning.py")]
    for folder in ("core", "engine", "rendering", "ui", "widgets", "sources", "utils", "utilities", "helpers",
                   "weather"):
        product.extend((root / folder).rglob("*.py"))
    holds = ("SetThreadExecutionState", "PowerSetRequest", "PowerCreateRequest")
    found = [f"{path.relative_to(root)}: {token}" for path in product if path.is_file()
             for token in holds if token in path.read_text(encoding="utf-8", errors="replace")]
    assert found == []


# ------------------------------------------------------------------------------ the injected display edges
from types import SimpleNamespace  # noqa: E402

from engine.display_manager import DisplayManager  # noqa: E402


class _Emit:
    def __init__(self) -> None:
        self.count = 0
        self.args: list = []

    def emit(self, *args) -> None:
        self.count += 1
        self.args.append(args)


def _manager(old_signature, new_signature, *, shown=("a", "b")):
    """``shown``: the screen keys of the displays SRPSS is shown on; the screen list's keys follow the new signature."""
    return SimpleNamespace(
        _monitor_detection_connected=True, _sync_monitor_screen_connections=lambda: None,
        screen_count=len(old_signature), _screen_signature=old_signature,
        _current_screen_signature=lambda: new_signature, displays=[],
        _live_screen_keys=lambda: set(shown), _present_screen_keys=lambda: set(new_signature),
        monitors_changed=_Emit(), display_lost=_Emit(),
        _revalidate_quick_display_geometry_after_resume=lambda: None,
        _shown_displays_unchanged=lambda: False,      # decided in test_qtquick_monitor_wake_reconcile.py
        _disconnect_monitor_screen=lambda screen: None, _schedule_monitor_reconcile=lambda reason: None)


def _screen(key: str):
    return SimpleNamespace(name=lambda: key, serialNumber=lambda: key, manufacturer=lambda: "", model=lambda: "")


def test_the_screen_removed_edge_emits_display_lost_for_a_shown_display_only():
    from rendering.custom_layout_contract import get_screen_signature

    key = get_screen_signature(_screen("b"))
    manager = _manager(("a", "b"), ("a",), shown=("a", key))
    DisplayManager._on_screen_removed(manager, _screen("b"))
    assert manager.display_lost.args == [(key,)]
    unshown = _manager(("a", "b"), ("a",), shown=("a",))                    # the MSI at 05:12: not shown on
    DisplayManager._on_screen_removed(unshown, _screen("b"))
    assert unshown.display_lost.count == 0


def test_the_topology_loss_reconcile_emits_each_shown_display_gone_and_nothing_else():
    lost = _manager(("a", "b"), ("a",))
    DisplayManager._reconcile_monitor_topology(lost, "test")
    assert lost.display_lost.args == [("b",)] and lost.monitors_changed.count == 1
    unshown = _manager(("a", "b"), ("a",), shown=("a",))
    DisplayManager._reconcile_monitor_topology(unshown, "test")
    assert unshown.display_lost.count == 0 and unshown.monitors_changed.count == 1
    gained = _manager(("a",), ("a", "b"))
    DisplayManager._reconcile_monitor_topology(gained, "test")
    assert gained.display_lost.count == 0 and gained.monitors_changed.count == 1      # negative control
    same = _manager(("a", "b"), ("a", "b"))
    DisplayManager._reconcile_monitor_topology(same, "test")
    assert same.display_lost.count == 0


def _serial_less(name: str, x: int):
    from PySide6.QtCore import QRect

    return SimpleNamespace(name=lambda: name, serialNumber=lambda: "", manufacturer=lambda: "ACME",
                           model=lambda: "TV", geometry=lambda: QRect(x, 0, 1920, 1080))


def test_a_display_without_a_serial_is_the_same_display_wherever_the_desktop_puts_it(qt_app, monkeypatch):
    # Audit, 14 Dec: a monitor without an EDID serial is keyed with its position, so a survivor the desktop shifted
    # after another display's loss read as lost, and a display back at another position never cleared the pause.
    from PySide6.QtGui import QGuiApplication

    from engine import display_manager as dm
    from engine.screensaver_engine import ScreensaverEngine
    from rendering.custom_layout_contract import get_screen_signature

    left, right = _serial_less("DISPLAY1", 0), _serial_less("DISPLAY2", 1920)
    assert "geom:" in get_screen_signature(left)      # a saved CUSTOM layout still tells identical monitors apart
    units = [SimpleNamespace(screen_index=index, runtime=SimpleNamespace(
        display_identity=SimpleNamespace(screen_key=get_screen_signature(screen)))) for index, screen in
        enumerate((left, right))]
    manager = _manager(("a", "b"), ("a",))
    manager._live_quick_units = lambda: units
    screens = [_serial_less("DISPLAY2", 0)]           # the left one is gone and the desktop moved the right one over
    monkeypatch.setattr(dm, "QGuiApplication", SimpleNamespace(screens=lambda: screens))
    monkeypatch.setattr(QGuiApplication, "screens", staticmethod(lambda: screens))
    lost = DisplayManager._live_screen_keys(manager) - DisplayManager._present_screen_keys(manager)
    assert len(lost) == 1 and "DISPLAY1" in next(iter(lost))           # only the display that really went
    manager._live_screen_keys = lambda: DisplayManager._live_screen_keys(manager)
    DisplayManager._on_screen_removed(manager, left)
    assert manager.display_lost.args == [tuple(lost)]
    screens[:] = [_serial_less("DISPLAY1", 1920), _serial_less("DISPLAY2", 0)]     # back, on the other side
    assert screen_key_present(next(iter(lost)))
    screens[:] = [_serial_less("DISPLAY2", 0)]
    assert not screen_key_present(next(iter(lost)))  # negative control: still gone


def test_the_engine_routes_the_loss_the_change_and_the_ready_edge_to_auto_pause(qt_app):
    from engine.screensaver_engine import ScreensaverEngine

    calls = []
    auto = SimpleNamespace(note_move=lambda: calls.append("move"), on_display_lost=lambda key: calls.append(key),
                           on_displays_changed=lambda: calls.append("changed"),
                           on_wake_settled=lambda: calls.append("settled"))
    engine = SimpleNamespace(auto_pause=auto)
    routes = dict(ScreensaverEngine._auto_pause_routes(engine))
    assert set(routes) == {"pointer_moved", "display_lost", "monitors_changed", "displays_kept", "wake_settled"}
    assert all(hasattr(DisplayManager, name) for name in routes)
    routes["display_lost"]("tv")
    routes["monitors_changed"](2)
    routes["displays_kept"]()               # a lost display back while the running ones stay
    routes["wake_settled"]()
    engine = SimpleNamespace(auto_pause=auto, _display_initializing=True, display_manager=None, _runtime_generation=0)
    ScreensaverEngine._on_displays_ready(engine, 1)
    assert calls == ["tv", "changed", "changed", "settled", "changed"]
    from PySide6.QtGui import QGuiApplication

    from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

    # A serial-less screen's signature carries its geometry, which the presence key leaves out.
    assert screen_key_present(
        screen_presence_key(get_screen_signature(QGuiApplication.primaryScreen())))
    assert not screen_key_present("serial:no-such-display")


def test_the_rotation_tick_no_longer_carries_any_auto_pause_check():
    from engine.screensaver_engine import ScreensaverEngine

    touched: list[str] = []

    class _Probe:
        def __getattr__(self, name):
            touched.append(name)
            raise AttributeError(name)

    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine.auto_pause = _Probe()
    try:
        ScreensaverEngine._on_rotation_timer(engine)
    except Exception:
        pass                                                                # the rest of the tick needs a live engine
    assert touched == []                                                    # one path: the single-shot deadline


def test_the_idle_clock_does_not_run_while_settings_holds_its_pause_and_restarts_at_the_exit():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.owner.set_reason("settings_session", True)
    rig.tick(60)                                                            # an hour in Settings
    rig.tick(60)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.owner.set_reason("settings_session", False)                         # the exit
    rig.tick(9)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # counted from the exit, not from before
    rig.tick(1.5)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_negative_control_without_a_settings_pause_the_same_hour_pauses():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(60)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_switching_a_trigger_or_auto_pause_off_clears_its_own_reasons_and_keeps_a_user_pause():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=1, auto_idle_enabled=True,
               auto_idle_minutes=1, auto_display_enabled=True)
    rig.tick(2)
    rig.lose()
    rig.owner.set_reason("user", True)
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY, "user"} <= rig.owner.reasons
    rig.auto.on_setting_changed("accessibility.pause.auto_time_enabled", False)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons and PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.auto.on_setting_changed("accessibility.pause.auto_idle_enabled", False)
    rig.auto.on_setting_changed("accessibility.pause.auto_display_enabled", False)
    assert rig.owner.reasons == frozenset({"user"})                         # the user's pause beside them stays


def test_switching_the_master_off_clears_every_auto_reason_and_an_unrelated_or_on_edit_clears_nothing():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=1, auto_display_enabled=True)
    rig.tick(2)
    rig.lose()
    rig.auto.on_setting_changed("accessibility.pause.auto_time_enabled", True)      # an ON edit
    rig.auto.on_setting_changed("accessibility.pause.border_enabled", False)        # not an auto key
    rig.auto.on_setting_changed("widgets.clock.enabled", False)
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_DISPLAY} <= rig.owner.reasons
    rig.auto.on_setting_changed("accessibility.pause.auto_enabled", False)
    assert rig.owner.reasons == frozenset()


def test_pointer_moved_travels_the_real_input_to_runtime_to_display_manager_wiring(frig):
    """No stand-in: a QMouseEvent into a live display runtime's real input handler reaches ``DisplayManager.pointer_moved``
    (and so the engine's idle stamp, which the engine connects to it)."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    manager = frig.manager
    moves: list[int] = []
    manager.pointer_moved.connect(lambda: moves.append(1))
    runtime = manager.displays[0].runtime
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.NoButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    runtime._input.handle_mouse_move(event)
    assert moves == [1]
    runtime._input.handle_mouse_move(event)
    assert moves == [1, 1]                                                  # per move, and before any exit rule


def test_negative_control_a_key_press_is_not_a_pointer_move(frig):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    manager = frig.manager
    moves: list[int] = []
    manager.pointer_moved.connect(lambda: moves.append(1))
    runtime = manager.displays[0].runtime
    runtime._input.handle_key_press(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Shift, Qt.KeyboardModifier.NoModifier))
    assert moves == []


# ------------------------------------------------------------------------------ the delta audit's follow-ups
def test_the_store_change_connection_is_dropped_at_cleanup_and_a_late_signal_changes_nothing(qt_app):
    from PySide6.QtCore import QObject, Signal

    from engine.screensaver_engine import ScreensaverEngine

    class _Store(QObject):
        settings_changed = Signal(str, object)

    store = _Store()
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=1)
    rig.tick(2)
    assert PAUSE_AUTO_TIME in rig.owner.reasons
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    slot = lambda key, value: rig.auto.on_setting_changed(key, value)          # noqa: E731
    store.settings_changed.connect(slot)
    engine._settings_bridge = (store.settings_changed, slot)
    store.settings_changed.emit("accessibility.pause.auto_time_enabled", False)   # the real signal clears it live
    assert PAUSE_AUTO_TIME not in rig.owner.reasons
    rig.owner.set_reason(PAUSE_AUTO_TIME, True)
    engine._disconnect_settings_bridge()
    store.settings_changed.emit("accessibility.pause.auto_time_enabled", False)   # a late signal after cleanup
    assert PAUSE_AUTO_TIME in rig.owner.reasons
    engine._disconnect_settings_bridge()                                          # idempotent


def test_cleanup_calls_the_bridge_disconnect_first():
    from engine.engine_lifecycle import cleanup

    calls: list[str] = []
    engine = SimpleNamespace(_disconnect_settings_bridge=lambda: calls.append("bridge"))
    try:
        cleanup(engine)
    except Exception:
        pass                                                                    # the rest needs a live engine
    assert calls == ["bridge"]


def test_a_settings_session_shorter_than_the_interval_does_not_leave_a_stale_idle_stamp():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(8)                                                             # 8 minutes idle before Settings opens
    rig.owner.set_reason("settings_session", True)
    rig.now += 60                                                           # a one-minute session: no rotation tick in it
    rig.owner.set_reason("settings_session", False)                         # the exit edge stamps the clock
    rig.tick(3)                                                             # 3 minutes later (11 since the last move)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # counted from the exit, not from before
    rig.tick(8)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_negative_control_without_the_exit_stamp_the_short_session_pauses_early():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.auto._stamp = lambda: None                                          # the old rule: no stamp at the exit edge
    rig.tick(8)
    rig.owner.set_reason("settings_session", True)
    rig.now += 60
    rig.owner.set_reason("settings_session", False)
    rig.tick(3)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # the stale stamp: 11 minutes counted


def test_the_time_trigger_waits_while_settings_holds_its_pause_and_fires_at_the_first_check_after():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5)
    rig.owner.set_reason("settings_session", True)
    rig.tick(20)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons                         # waits through the session
    rig.owner.set_reason("settings_session", False)
    rig.tick(0)
    assert PAUSE_AUTO_TIME in rig.owner.reasons                             # the first check after the exit


def test_negative_control_the_time_trigger_fires_inside_the_session_when_the_session_is_not_held():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5)
    rig.tick(20)
    assert PAUSE_AUTO_TIME in rig.owner.reasons


def test_a_historical_string_false_reads_as_off():
    rig = _Rig(auto_enabled="false", auto_time_enabled="true", auto_time_minutes=1)
    rig.tick(10)
    assert rig.owner.reasons == frozenset()                                 # "false" master: off (bool("false") was True)
    rig.values["auto_enabled"] = "true"
    rig.auto.on_setting_changed("accessibility.pause.auto_enabled", "true")
    rig.tick(0)
    assert PAUSE_AUTO_TIME in rig.owner.reasons
    rig.auto.on_setting_changed("accessibility.pause.auto_time_enabled", "false")   # an off edge arriving as a string
    assert PAUSE_AUTO_TIME not in rig.owner.reasons


def test_the_paused_look_apply_answers_true_when_applied_and_false_for_a_closed_admission(frig):
    manager = frig.manager
    unit = manager.displays[0]
    assert manager._apply_quick_paused_look(unit) == [True]
    assert manager._apply_quick_paused_look(unit) == [True]                 # re-callable, unchanged: still applied
    controller = unit.runtime.scene_controller
    controller._scene_root = None                                           # a closed admission
    assert manager._apply_quick_paused_look(unit) == [False]


# ------------------------------------------------------------------------------ the single-shot deadline (decision 9)
def test_a_five_minute_idle_trigger_fires_on_time_whatever_the_rotation_interval():
    """The old path waited for the next rotation tick (up to 3600 s); the deadline fires at 5 minutes."""
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    rig.tick(4.9)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.tick(0.2)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # at 5 minutes, no rotation tick involved


def test_negative_control_without_a_deadline_the_idle_trigger_never_fires():
    rig = _Rig(schedule_fires=False, auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    rig.tick(60)                                                            # an hour passes, no timer ever fires
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons and rig.arms == [300.0]  # armed for 5 minutes, and only that


def test_the_deadline_is_the_nearest_of_the_two_triggers():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=30, auto_idle_enabled=True, auto_idle_minutes=5)
    assert rig.arms == [300.0]
    rig.tick(5)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons and PAUSE_AUTO_TIME not in rig.owner.reasons
    assert rig.armed and rig.arms[-1] == pytest.approx(1500.0)                             # then the time trigger's remaining 25 minutes
    rig.tick(25)
    assert PAUSE_AUTO_TIME in rig.owner.reasons and not rig.armed           # nothing pending: disarmed


def test_disarmed_while_auto_pause_or_the_trigger_is_off_and_armed_when_on():
    off = _Rig(auto_idle_enabled=True, auto_idle_minutes=5)                 # master off
    assert not off.armed and off.arms == []
    no_trigger = _Rig(auto_enabled=True)                                    # no time trigger on
    assert not no_trigger.armed
    on = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    assert on.armed                                                         # the control: armed when on
    on.values["auto_idle_enabled"] = False
    on.auto.on_setting_changed("accessibility.pause.auto_idle_enabled", False)
    assert not on.armed                                                     # a live switch-off disarms
    on.values["auto_enabled"] = False
    on.values["auto_idle_enabled"] = True
    on.auto.on_setting_changed("accessibility.pause.auto_idle_enabled", True)
    assert not on.armed                                                     # trigger on but the master off


def test_disarmed_while_settings_holds_its_pause_and_rearmed_at_its_exit():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    assert rig.armed
    rig.owner.set_reason("settings_session", True)
    assert not rig.armed                                                    # disarmed while Settings holds
    rig.tick(60)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    rig.owner.set_reason("settings_session", False)
    assert rig.armed and rig.arms[-1] == 300.0                              # re-armed at the exit, from the stamp taken there
    rig.tick(5.1)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_disarmed_while_the_displays_are_off_and_rearmed_when_they_come_back():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5)
    assert rig.armed
    rig.owner.set_display_power(False)
    assert not rig.armed                                                    # disarmed at display power off
    rig.tick(60)
    assert PAUSE_AUTO_TIME not in rig.owner.reasons
    rig.owner.set_display_power(True)
    assert rig.armed                                                        # re-armed at on: the passed deadline fires at once
    rig.tick(0)
    assert PAUSE_AUTO_TIME in rig.owner.reasons


class _Edges:
    """What the live generation is told, state by state."""

    def __init__(self) -> None:
        self.states = []

    def apply_pause_state(self, state, previous):
        self.states.append((state.display_power_on, state.paused))
        return False


@pytest.mark.parametrize("trigger", ["time", "idle"])
def test_a_trigger_due_in_the_dark_pauses_before_the_wake_never_just_after_it(trigger):
    """C9: the wake resumed everything, then the re-armed deadline paused it again about 1 ms later."""
    rig = _Rig(auto_enabled=True, activity=lambda: 3600.0, **{f"auto_{trigger}_enabled": True,
                                                             f"auto_{trigger}_minutes": 5})
    edges = _Edges()
    rig.owner.bind(edges)
    rig.owner.set_display_power(False)
    rig.tick(60)
    edges.states.clear()
    rig.auto.settle_before_wake()
    rig.owner.set_display_power(True)
    assert (True, False) not in edges.states and edges.states[-1] == (True, True)      # never awake and unpaused
    rig.tick(60)
    assert rig.owner.reasons == {f"auto_{trigger}"}


def test_a_wake_is_activity_where_the_platform_knows_none_and_by_its_own_answer_where_it_does():
    for activity in (None, lambda: None, lambda: 0.2):              # no probe, no answer (Linux), the waking input
        rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5, activity=activity)
        rig.owner.set_display_power(False)
        rig.tick(60)
        rig.auto.settle_before_wake()
        rig.owner.set_display_power(True)
        rig.tick(4.9)
        assert rig.owner.reasons == frozenset()                      # counted from the wake
        rig.tick(0.2)
        assert (PAUSE_AUTO_IDLE in rig.owner.reasons) is (activity is None or activity() is None)


def test_nothing_is_settled_before_a_wake_while_off_under_settings_or_awake():
    for values, prepare in (({"auto_enabled": False}, lambda rig: rig.owner.set_display_power(False)),
                            ({}, lambda rig: (rig.owner.set_reason("settings_session", True),
                                              rig.owner.set_display_power(False))),
                            ({}, lambda rig: None)):
        rig = _Rig(schedule_fires=False, **{"auto_enabled": True, "auto_time_enabled": True, "auto_time_minutes": 5,
                                            **values})
        prepare(rig)
        rig.tick(60)
        rig.auto.settle_before_wake()
        assert PAUSE_AUTO_TIME not in rig.owner.reasons


def test_negative_control_the_displays_staying_on_never_disarm():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5)
    rig.owner.set_display_power(True)                                       # no change of power: no edge, still armed
    assert rig.armed


def test_moves_push_the_deadline_back_without_re_arming_per_move():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    for _ in range(120):                                                    # a move every two seconds for four minutes
        rig.tick(2 / 60)
        rig.auto.note_move()
    assert len(rig.arms) == 1                                               # only the initial arm: a move only stamps
    rig.tick(1.5)                                                           # the old deadline (5 min) falls due: checked,
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # not idle yet (the last move was 1 min ago)
    assert len(rig.arms) == 2 and rig.arms[-1] == pytest.approx(4.0 * 60, abs=2)       # re-armed once to the new deadline (last move + 5 min)
    rig.tick(3.6)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    assert len(rig.arms) == 2                                               # one re-arm, one wake per idle period; no per-move cost


def test_negative_control_a_per_move_rearm_would_cost_one_arm_per_move(monkeypatch):
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    original = AutoPause.note_move

    def moving_rearm(self):
        original(self)
        self.rearm()

    monkeypatch.setattr(AutoPause, "note_move", moving_rearm)
    for _ in range(50):
        rig.auto.note_move()
    assert len(rig.arms) > 50


def test_close_stops_the_timer_and_nothing_arms_again():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    assert rig.armed
    rig.auto.close()
    assert not rig.armed
    rig.auto.on_setting_changed("accessibility.pause.auto_idle_minutes", 3)
    rig.owner.set_reason("settings_session", True)
    rig.owner.set_reason("settings_session", False)
    assert not rig.armed                                                    # a closed AUTO-PAUSE never arms again
    rig.tick(60)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons


def test_negative_control_without_close_the_timer_fires():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=5)
    rig.tick(5.1)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons


def test_the_engines_cleanup_stops_the_auto_pause_timer():
    from engine.engine_lifecycle import cleanup

    calls: list[str] = []
    engine = SimpleNamespace(_disconnect_settings_bridge=lambda: calls.append("bridge"),
                             _stop_auto_pause=lambda: calls.append("auto_pause"))
    try:
        cleanup(engine)
    except Exception:
        pass
    assert calls[:2] == ["bridge", "auto_pause"]


def test_the_engines_scheduler_is_a_single_shot_in_whole_milliseconds_and_none_without_a_thread_manager():
    from engine.screensaver_engine import ScreensaverEngine

    seen: list[tuple] = []
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine.thread_manager = SimpleNamespace(single_shot=lambda ms, cb: seen.append((ms, cb)) or "handle")
    assert engine.kernel._schedule_auto_pause_deadline(300.0, print) == "handle" and seen == [(300_001, print)]
    engine.thread_manager = None
    assert engine.kernel._schedule_auto_pause_deadline(300.0, print) is None
