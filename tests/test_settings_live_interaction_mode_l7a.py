"""L7-a: Interaction Mode no longer takes the full rebuild at the Settings exit. It lives on each display's input
controller, which the renewal keeps: the apply pushes the effective mode (the Dashboard forces it on) to every one and
rebuilds the menus, as the context menu's own toggle does (``DisplaysLook.apply_interaction_mode``), per edit and
again before the close's renewal admits the cards under it. Equal to a fresh start: every input controller and every
menu's Interaction row carry ``DisplaysLook.is_interactive``, what a fresh start builds them with.

The real display manager (two offscreen displays, never shown) through the real session over a real store, in the
saver and the Dashboard profile. Control: without the entry the close rebuilds.
"""
from __future__ import annotations

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)
from tests._products import DASHBOARD, SCREENSAVER, run_as

_KEY = "input.interaction_mode"


def _controllers(m):
    return [unit.runtime.input_controller for unit in m.manager.displays]


def _record_menus(monkeypatch) -> list:
    from engine.context_menus import rows as menu_rows

    flags: list = []
    real = menu_rows.build_quick_context_menu_entries

    def recording(**kwargs):
        flags.append(bool(kwargs["interaction_mode_enabled"]))
        return real(**kwargs)

    monkeypatch.setattr(menu_rows, "build_quick_context_menu_entries", recording)
    return flags


def _flip_in_a_session(m) -> bool:
    store = m.rig.manager
    wanted = not store.get_bool(_KEY)
    m.rig.open()
    store.set(_KEY, wanted)
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_disabled
    _close(m.rig)
    return wanted


@pytest.mark.parametrize("dashboard", [False, True], ids=["saver", "dashboard"])
def test_interaction_mode_reaches_every_kept_input_and_menu_and_the_close_keeps_the_generation(frig, monkeypatch,
                                                                                                 dashboard):
    m = frig
    run_as(monkeypatch, DASHBOARD if dashboard else SCREENSAVER)
    m.rig.manager.set(_KEY, dashboard)    # the saver turns it on; the Dashboard turns its stored switch off: forced on
    flags = _record_menus(monkeypatch)
    wanted = _flip_in_a_session(m)
    effective = True if dashboard else wanted
    assert m.rig.stops == []
    assert m.manager.look.is_interactive() is effective
    assert [controller.is_interaction_mode_enabled() for controller in _controllers(m)] == [effective] * 2
    assert flags and flags[-len(m.manager.displays):] == [effective] * len(m.manager.displays)


def test_negative_control_without_the_entry_interaction_mode_rebuilds(frig, monkeypatch):
    m = frig
    monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, _KEY)
    store = m.rig.manager
    m.rig.open()
    store.set(_KEY, not store.get_bool(_KEY))
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD
