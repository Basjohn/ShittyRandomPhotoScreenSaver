"""AUTO-PAUSE (Current_Plan 13.6; design decision 9): three triggers through the one pause owner, default OFF, no timer,
nothing evaluated while off. An injected clock and injected edges prove each trigger; no real N-minute run."""
from __future__ import annotations

from core.settings.default_contract import require_canonical_default
from engine.auto_pause import AutoPause
from engine.pause_owner import PAUSE_AUTO_DISPLAY, PAUSE_AUTO_IDLE, PAUSE_AUTO_TIME, PauseOwner
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

KEYS = ("auto_enabled", "auto_time_enabled", "auto_time_minutes", "auto_idle_enabled", "auto_idle_minutes",
        "auto_display_enabled")


class _Sink:
    def apply_pause_state(self, state, previous):
        return False


class _Rig:
    def __init__(self, **values) -> None:
        self.now = 1000.0
        self.reads: list[str] = []
        self.values = {key: require_canonical_default(f"accessibility.pause.{key}") for key in KEYS}
        self.values.update(values)
        self.owner = PauseOwner()
        self.owner.bind(_Sink())
        self.auto = AutoPause(self.owner, self._read, clock=lambda: self.now)

    def _read(self, key: str):
        self.reads.append(key)
        return self.values[key.rsplit(".", 1)[1]]

    def tick(self, advance_minutes: float = 0.0) -> None:
        self.now += advance_minutes * 60.0
        self.auto.on_rotation_tick()


def test_defaults_are_off():
    rig = _Rig()
    assert rig.values["auto_enabled"] is False and not rig.values["auto_time_enabled"]
    rig.tick(10_000)
    rig.auto.on_display_lost()
    assert rig.owner.reasons == frozenset()


def test_nothing_is_evaluated_while_off_beyond_the_master_switch():
    rig = _Rig(auto_time_enabled=True, auto_idle_enabled=True, auto_display_enabled=True)   # master still off
    rig.tick(10_000)
    rig.auto.on_display_lost()
    assert rig.owner.reasons == frozenset()
    assert set(rig.reads) == {"accessibility.pause.auto_enabled"}           # one read of the master per edge, no more


def test_time_trigger_fires_at_n_minutes_on_the_rotation_tick_once():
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


def test_idle_trigger_counts_from_the_last_move_and_rearms_on_the_next():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(6)
    rig.auto.note_move()                                                    # the stamp, per move
    rig.tick(9.5)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # 9.5 minutes since the move
    rig.tick(0.6)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.owner.manual_resume()
    rig.tick(30)
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons                         # no move yet: no re-pause
    rig.auto.note_move()
    rig.tick(10.5)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # a move re-armed it


def test_movement_ends_an_idle_pause_and_leaves_a_user_pause_beside_it():
    rig = _Rig(auto_enabled=True, auto_idle_enabled=True, auto_idle_minutes=10)
    rig.tick(11)
    rig.owner.set_reason("user", True)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons
    rig.auto.note_move()                                                    # input returns
    assert PAUSE_AUTO_IDLE not in rig.owner.reasons
    assert "user" in rig.owner.reasons                                      # the user's own pause stays
    rig.tick(11)
    assert PAUSE_AUTO_IDLE in rig.owner.reasons                             # re-armed: the next idle period pauses again


def test_negative_control_movement_does_not_clear_auto_time_or_auto_display():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=5, auto_display_enabled=True)
    rig.tick(6)
    rig.auto.on_display_lost()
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
    rig.auto.on_display_lost()
    assert PAUSE_AUTO_DISPLAY in rig.owner.reasons
    off = _Rig(auto_enabled=True, auto_display_enabled=False)
    off.auto.on_display_lost()
    assert PAUSE_AUTO_DISPLAY not in off.owner.reasons


def test_the_settings_are_read_when_evaluated_so_an_edit_applies_at_once():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_time_minutes=30)
    rig.tick(10)
    rig.values["auto_time_minutes"] = 5                                     # a live Settings edit
    rig.tick(0)
    assert PAUSE_AUTO_TIME in rig.owner.reasons


def test_a_manual_resume_clears_every_auto_reason_and_the_triggers_stay_quiet():
    rig = _Rig(auto_enabled=True, auto_time_enabled=True, auto_idle_enabled=True, auto_display_enabled=True,
               auto_time_minutes=1, auto_idle_minutes=1)
    rig.tick(2)
    rig.auto.on_display_lost()
    assert {PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY} <= rig.owner.reasons
    rig.owner.manual_resume()
    assert rig.owner.reasons == frozenset()
    rig.tick(5)
    assert rig.owner.reasons == frozenset()


# ------------------------------------------------------------------------------ the injected display edges
from types import SimpleNamespace  # noqa: E402

from engine.display_manager import DisplayManager  # noqa: E402


class _Emit:
    def __init__(self) -> None:
        self.count = 0

    def emit(self, *args) -> None:
        self.count += 1


def _manager(old_signature, new_signature):
    return SimpleNamespace(
        _monitor_detection_connected=True, _sync_monitor_screen_connections=lambda: None,
        screen_count=len(old_signature), _screen_signature=old_signature,
        _current_screen_signature=lambda: new_signature, displays=[],
        monitors_changed=_Emit(), display_lost=_Emit(),
        _revalidate_quick_display_geometry_after_resume=lambda: None,
        _disconnect_monitor_screen=lambda screen: None, _schedule_monitor_reconcile=lambda reason: None)


def test_the_screen_removed_edge_emits_display_lost():
    manager = _manager(("a", "b"), ("a",))
    DisplayManager._on_screen_removed(manager, SimpleNamespace(name=lambda: "b"))
    assert manager.display_lost.count == 1


def test_the_topology_loss_reconcile_emits_display_lost_and_a_gain_or_no_change_does_not():
    lost = _manager(("a", "b"), ("a",))
    DisplayManager._reconcile_monitor_topology(lost, "test")
    assert lost.display_lost.count == 1 and lost.monitors_changed.count == 1
    gained = _manager(("a",), ("a", "b"))
    DisplayManager._reconcile_monitor_topology(gained, "test")
    assert gained.display_lost.count == 0 and gained.monitors_changed.count == 1      # negative control
    same = _manager(("a", "b"), ("a", "b"))
    DisplayManager._reconcile_monitor_topology(same, "test")
    assert same.display_lost.count == 0


def test_the_engine_rotation_tick_runs_the_time_checks_before_anything_else():
    from engine.screensaver_engine import ScreensaverEngine

    calls: list[str] = []
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.auto_pause = SimpleNamespace(on_rotation_tick=lambda: calls.append("auto"))
    try:
        ScreensaverEngine._on_rotation_timer(engine)
    except Exception:
        pass                                                                # the rest of the tick needs a live engine
    assert calls == ["auto"]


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
    rig.auto.on_display_lost()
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
    rig.auto.on_display_lost()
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
    rig._owner_observers = rig.owner._observers[:]
    rig.owner._observers.clear()                                            # the old rule: the next tick does the stamping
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
