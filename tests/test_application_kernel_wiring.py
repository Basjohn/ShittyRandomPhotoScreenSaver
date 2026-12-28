"""What the kernel hears reaches the engine of a real run: the displays' power and AUTO-PAUSE's four senses."""
from __future__ import annotations

import pytest

from tests.test_application_life_order import _displays_change, run  # noqa: F401  (``run`` is a fixture)


def _power(engine, on: bool) -> None:
    """The displays' power as the platform's listener reports it, heard now."""
    engine._display_power.deliver(on)
    engine._display_power._dispatch()


def _state(engine) -> tuple[bool, bool, bool]:
    from widgets.clock_ticker import get_global_clock_ticker

    return (engine._rotation_timer.isActive(), engine.pause_owner.state.display_power_on,
            not get_global_clock_ticker().display_power_suspended)


def _state_without_rotation(engine) -> tuple[bool, bool]:
    from widgets.clock_ticker import get_global_clock_ticker

    return engine.pause_owner.state.display_power_on, not get_global_clock_ticker().display_power_suspended


@pytest.fixture
def light():
    yield
    from widgets.clock_ticker import get_global_clock_ticker

    get_global_clock_ticker().set_display_power_suspended(False)        # one a process


def test_the_displays_power_stops_and_starts_rotation_pause_owner_and_clocks_together(run, light):  # noqa: F811
    seen = []

    def way(r):
        r.app.processEvents()                       # the listener's own first word
        for on in (True, False, True):
            _power(r.engine, on)
            seen.append(_state(r.engine))
        r.engine.stop()

    assert run(way) == 0
    assert seen == [(True, True, True), (False, False, False), (True, True, True)]


@pytest.mark.parametrize("when", ("the old displays go", "none stand"))
def test_an_edge_in_the_middle_of_a_rebuild_is_not_lost(run, light, when):  # noqa: F811
    from PySide6.QtCore import QTimer

    seen = []

    def way(r):
        r.app.processEvents()
        if when == "none stand":
            _displays_change(r)
            _power(r.engine, False)
        else:
            manager = r.engine.display_manager
            clean = manager.cleanup

            def going():
                assert r.engine._shutting_down
                _power(r.engine, False)
                clean()

            manager.cleanup = going
            _displays_change(r)
        assert _state_without_rotation(r.engine) == (False, False)

        def look():
            if not r.engine._running:
                QTimer.singleShot(2, look)
                return
            seen.append(_state(r.engine))
            _power(r.engine, True)
            seen.append(_state(r.engine))
            r.engine.stop()

        look()

    assert run(way) == 0
    assert seen == [(False, False, False), (True, True, True)]


def test_a_kernels_auto_pause_has_the_pcs_senses(monkeypatch):
    """Idle time, the screen list and the wake's settle on what shows; the notice of input is in ``test_auto_resume``."""
    from types import SimpleNamespace

    from core.user_activity import system_idle_seconds
    from engine.application_kernel import ApplicationKernel, screen_key_present

    kernel, begun = ApplicationKernel(), []
    assert kernel.auto_pause._activity is system_idle_seconds and kernel.auto_pause._present is screen_key_present
    assert kernel.auto_pause._settle() is False     # nothing shows
    kernel.pause_owner.bind(SimpleNamespace(apply_pause_state=lambda _state, _previous: False,
                                            paused_overlay=SimpleNamespace(
                                                begin_wake_settle=lambda: begun.append(True) or True)))
    assert kernel.auto_pause._settle() is True and begun == [True]


def test_the_trays_restore_and_settings_reach_the_engine_of_the_run(run):  # noqa: F811
    from engine.screensaver_engine import ScreensaverEngine
    from tests.test_application_life_order import _Tray

    asked = []
    run.monkeypatch.setattr(ScreensaverEngine, "restore_from_minimized", lambda _engine: asked.append("restore"))
    run.monkeypatch.setattr(ScreensaverEngine, "_on_settings_requested", lambda _engine: asked.append("settings"))

    def way(r):
        _Tray.last.restore_requested.emit()
        _Tray.last.settings_requested.emit()
        r.engine.stop()

    assert run(way) == 0
    assert asked == ["restore", "settings"]
