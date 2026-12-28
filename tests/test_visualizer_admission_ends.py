"""What the end of the Visualizer's admission sets off, and what a renewal then builds from (``engine/visualizer_admission.py``,
``engine/displays_renewal.py``)."""
from __future__ import annotations

from types import SimpleNamespace

from engine.displays_look import LAYOUT, OPEN_SETTINGS
from tests._display_manager_doubles import WidgetsStore, bare_display_manager


def test_who_counts_on_the_visualizer_is_told_that_it_is_gone(qt_app, monkeypatch):
    """The expanded view has no other word of it, and a prepared step would start a job for a Visualizer that is gone."""
    manager, told = bare_display_manager(visualizer=SimpleNamespace(), visualizer_on=SimpleNamespace()), []
    manager._expanded_display_coordinator = SimpleNamespace(
        owner_retired=lambda: told.append(("the expanded view", manager.visualizer_admission.visualizer)))
    monkeypatch.setattr(manager.visualizer_next_steps, "end", lambda: told.append(("the next steps", None)))
    manager.visualizer_admission._record(None, None)
    assert sorted(told) == [("the expanded view", None), ("the next steps", None)]


def test_a_renewal_takes_the_store_with_what_the_old_visualizer_stores_as_it_goes(qt_app, monkeypatch):
    """Whatever held the displays back: the view one turned to is the one the new Visualizer starts in."""
    store = WidgetsStore({"spotify_visualizer": {"view": "before"}})
    manager = bare_display_manager(settings_manager=store, visualizer=SimpleNamespace(), visualizer_on=SimpleNamespace())
    for why in (OPEN_SETTINGS, LAYOUT):
        manager.look.hold(why)

    def leave() -> bool:
        store.widgets["spotify_visualizer"]["view"] = "as it went"
        return True

    started_in = []
    monkeypatch.setattr(manager.renewal_fades, "close_gates", lambda _fade: None)
    monkeypatch.setattr(manager.visualizer_admission, "leave", leave)
    monkeypatch.setattr(manager.visualizer_admission, "admit", lambda _units, *, renewed: bool(
        started_in.append(manager.look.widgets["spotify_visualizer"]["view"])) or renewed)
    assert manager.renewal.renew(None) is True
    assert started_in == ["as it went"] and manager.look.held_widgets is None


def test_a_settings_open_that_is_given_up_lets_go_of_the_displays(qt_app):
    """Its close renews nothing: only the end of its pause lets go of what they show."""
    from engine.pause_owner import PAUSE_SETTINGS_SESSION, PauseState

    store = WidgetsStore({"clock": {"enabled": True}})
    manager = bare_display_manager(settings_manager=store, _runtime_generation=1)
    idle, settings = PauseState(), PauseState(reasons=frozenset({PAUSE_SETTINGS_SESSION}))
    manager.pause.apply_pause_state(settings, idle)
    store.widgets["clock"]["enabled"] = False
    assert manager.look.widgets["clock"]["enabled"] is True
    manager.pause.apply_pause_state(idle, settings)
    assert manager.look.widgets["clock"]["enabled"] is False
