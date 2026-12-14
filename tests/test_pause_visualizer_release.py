"""Every pause releases the Visualizer, keeping its card's still; the pause's end admits a fresh one.

Pause_Controls_and_Hidden_Work.md decision 2 (operator, 14 Dec): "All pauses release visualizer resources (keeping the
still frame capture of it). Settings pause and all auto-pauses." and "Auto-pauses rebuild the visualizer to prevent
first frame poison and to get us a proper generation after that memory/resource was freed." The displays' power does
the same with no still (nothing is drawn while they are off).

The real ``DisplayManager`` orchestration (``apply_pause_state`` / ``set_display_power`` -> ``_reconcile_visualizer_
release``) through the engine's real ``PauseOwner``, on a bare manager with two display units whose scenes are recorded.
The binding's retirement (``_commit_quick_visualizer_presence``) and the admission (``_admit_quick_visualizer``) are the
seams: their own behaviour is covered by the host binding's and L3-b's tests; the Settings session's path runs through
the real session in ``test_settings_exit_renewal.py`` and ``test_settings_live_visualizer_presence_l3b.py``.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine.pause_owner import PAUSE_AUTO_IDLE
from tests._display_manager_doubles import bare_display_manager, bound_pause_owner, visualizer_owner_double


class _Scene:
    """A display's scene controller, recorded: the release's three calls (each a real ``QuickSceneController``
    member). ``capture`` False answers as a scene that cannot take a still (no shown card, a window not exposed)."""

    def __init__(self, *, capture: bool = True) -> None:
        from rendering.quick.scene_controller import QuickSceneController

        for name in ("capture_visualizer_still", "clear_visualizer_still", "release_visualizer_native_content"):
            assert hasattr(QuickSceneController, name), name
        self.capture = capture
        self.asked: list = []
        self.cleared = 0
        self.closed = 0

    def capture_visualizer_still(self, serial, answer):
        if not self.capture:
            return False
        self.asked.append((serial, answer))
        return True

    def clear_visualizer_still(self):
        self.cleared += 1

    def release_visualizer_native_content(self):
        self.closed += 1
        return True


class _Presenter:
    """A display presenter's stacking reservation (``QuickDisplayPresenter.set_external_stack_obstacles`` and its
    read), recorded with whether each change reflowed the widgets."""

    def __init__(self, obstacles=()) -> None:
        from rendering.quick.display_presenter import QuickDisplayPresenter

        for name in ("set_external_stack_obstacles", "external_stack_obstacles"):
            assert hasattr(QuickDisplayPresenter, name), name
        self.external_stack_obstacles = tuple(obstacles)
        self.calls: list = []

    def set_external_stack_obstacles(self, obstacles, *, fixed_widget_ids=None, reflow=True):
        del fixed_widget_ids
        self.external_stack_obstacles = tuple(obstacles or ())
        self.calls.append((self.external_stack_obstacles, bool(reflow)))


class _Coordinator:
    def __init__(self) -> None:
        self.events: list[str] = []

    def hold_cover_for_release(self):
        self.events.append("hold")

    def release_ended(self):
        self.events.append("ended")


def _unit(index: int, scene: _Scene):
    from rendering.quick.display_unit import QuickDisplayUnit

    unit = QuickDisplayUnit.__new__(QuickDisplayUnit)
    unit._retired, unit._screen_index = False, index
    unit._runtime = SimpleNamespace(scene_controller=scene, set_display_power=lambda _on: True)
    unit._presenter = _Presenter(("card",) if index == 0 else ())      # the owner admitted at start reserves its place
    return unit


def _owner(unit, parks: list):
    return visualizer_owner_double(
        None, presentation_runtime=unit._runtime,
        set_park_reason=lambda reason, active: parks.append((reason, bool(active))) or True,
        set_display_power=lambda _on: True)


@pytest.fixture
def rig(qt_app, monkeypatch):
    scenes = [_Scene(), _Scene()]
    units = [_unit(0, scenes[0]), _unit(1, scenes[1])]
    parks: list = []
    coordinator = _Coordinator()
    manager = bare_display_manager(
        _retired=False, displays=units, _display_power_on=True, _display_power_generation=0, _runtime_generation=1,
        _quick_visualizer_owner=_owner(units[0], parks), _quick_visualizer_unit=units[0],
        _expanded_display_coordinator=coordinator)
    m = SimpleNamespace(manager=manager, units=units, scenes=scenes, parks=parks, coordinator=coordinator,
                        retired=[], admissions=[], reloads=[], admit_raises=None, refuse_retire=False, keeps=[],
                        admit_reserves=True)

    def _commit(enabled, *, keep_stack_reservation=False):     # the binding's retire: the owner is detached
        assert enabled is False
        m.keeps.append(keep_stack_reservation)
        if m.refuse_retire:
            return False
        if manager._quick_visualizer_owner is not None:
            m.retired.append(manager._quick_visualizer_owner)
            if not keep_stack_reservation:
                manager._quick_visualizer_unit.presenter.set_external_stack_obstacles(None)
        manager._quick_visualizer_owner = manager._quick_visualizer_unit = None
        return True

    def _admit(participants, **_kwargs):
        m.admissions.append(list(participants))
        if m.admit_raises is not None:
            raise m.admit_raises
        manager._quick_visualizer_owner = _owner(participants[0], parks)
        manager._quick_visualizer_unit = participants[0]
        if m.admit_reserves:            # the construct's authored layout (``install_authored_layout``)
            participants[0].presenter.set_external_stack_obstacles(("card",))
        return True

    monkeypatch.setattr(manager, "_commit_quick_visualizer_presence", _commit)
    monkeypatch.setattr(manager, "_admit_quick_visualizer", _admit)
    monkeypatch.setattr(manager, "_refresh_all_quick_context_menus", lambda *a, **k: None)
    manager.custom_layout_reload_requested.connect(lambda kind, _generation, _identity: m.reloads.append(kind))
    m.pause = bound_pause_owner(manager)
    yield m
    manager._retired = True


def _answer(scene, captured=True):
    serial, answer = scene.asked[-1]
    answer(serial, captured)


def test_an_auto_pause_releases_the_visualizer_after_its_still_and_its_end_admits_a_fresh_one(rig):
    m = rig
    first = m.manager._quick_visualizer_owner
    assert m.pause.set_reason(PAUSE_AUTO_IDLE, True) is True
    # Parked at once (its runtime stops, its frame stays drawn); the still is asked of the display it is drawn on.
    assert m.parks == [("paused", True)] and len(m.scenes[0].asked) == 1 and m.scenes[1].asked == []
    assert m.retired == [] and m.manager._visualizer_released is True
    _answer(m.scenes[0])
    assert m.retired == [first] and m.manager._quick_visualizer_owner is None
    assert [scene.closed for scene in m.scenes] == [1, 1]                      # every display's native route
    assert m.coordinator.events == ["hold"] and m.scenes[0].cleared == 0      # the still stays up
    assert m.pause.set_reason(PAUSE_AUTO_IDLE, False) is True
    fresh = m.manager._quick_visualizer_owner
    assert m.admissions == [m.units] and fresh is not None and fresh is not first
    assert m.parks == [("paused", True)]                                      # the fresh owner is never parked
    # The fresh card's own fade-in takes its display's still down (DisplayScene.qml); the others go at once.
    assert m.scenes[0].cleared == 0 and m.scenes[1].cleared == 1
    assert m.coordinator.events == ["hold", "ended"] and m.manager._visualizer_released is False


def test_negative_control_without_the_completion_the_owner_is_only_parked_and_keeps_its_routes(rig, monkeypatch):
    from engine.display_manager import DisplayManager

    m = rig
    monkeypatch.setattr(DisplayManager, "_complete_visualizer_release", lambda self, *, captured: False)
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    assert m.parks == [("paused", True)] and m.retired == [] and [scene.closed for scene in m.scenes] == [0, 0]


def test_a_still_answering_after_the_pause_ended_is_ignored_and_the_owner_goes_at_the_end(rig):
    m = rig
    first = m.manager._quick_visualizer_owner
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    stale = m.scenes[0].asked[-1]
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)            # before the grab answered
    assert m.retired == [first] and [scene.closed for scene in m.scenes] == [1, 1] and len(m.admissions) == 1
    # Never taken, so nothing crosses into the fresh card: the request is withdrawn on its display too (the first
    # test is the control: a still that was taken stays there for the crossfade).
    assert [scene.cleared for scene in m.scenes] == [1, 1]
    fresh = m.manager._quick_visualizer_owner
    stale[1](stale[0], True)
    assert m.retired == [first] and m.manager._quick_visualizer_owner is fresh and len(m.admissions) == 1


def test_a_scene_that_cannot_take_a_still_releases_at_once(rig):
    m = rig
    m.scenes[0].capture = False
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    assert m.retired and [scene.closed for scene in m.scenes] == [1, 1]


def test_displays_off_while_the_still_is_pending_complete_the_release_with_none(rig):
    m = rig
    first = m.manager._quick_visualizer_owner
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    stale = m.scenes[0].asked[-1]
    m.pause.set_display_power(False, generation=1)
    assert m.retired == [first] and [scene.cleared for scene in m.scenes] == [1, 1]
    assert m.manager._visualizer_still_serial == 0
    stale[1](stale[0], True)                              # the grab's late answer
    assert m.retired == [first]
    m.pause.set_display_power(True, generation=2)         # still paused: nothing admitted
    assert m.admissions == []
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert len(m.admissions) == 1


def test_displays_off_alone_release_with_no_still_and_power_on_admits_fresh(rig):
    m = rig
    first = m.manager._quick_visualizer_owner
    m.pause.set_display_power(False, generation=1)
    assert [scene.asked for scene in m.scenes] == [[], []] and m.retired == [first]
    assert [scene.closed for scene in m.scenes] == [1, 1] and m.admissions == []
    m.pause.set_display_power(True, generation=2)
    assert len(m.admissions) == 1 and m.manager._quick_visualizer_owner is not first


def test_an_edit_session_holds_its_owner_parked_through_a_pause_and_its_end_releases_it(rig):
    m = rig
    layout = SimpleNamespace(is_active=True)
    m.manager._quick_custom_layout_owner = layout
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    assert m.parks == [("paused", True)] and m.scenes[0].asked == [] and m.retired == []
    assert m.manager._visualizer_released is False
    layout.is_active = False
    m.manager._reconcile_visualizer_release()             # what Save, Cancel and a direct finish call at their end
    assert len(m.scenes[0].asked) == 1 and m.manager._visualizer_released is True


def test_no_edit_session_starts_while_paused(rig):
    m = rig
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    assert m.manager._start_quick_custom_layout_session(m.units[0]) is False


def test_an_owner_that_refuses_its_release_is_never_resumed_and_its_generation_is_reconstructed(rig):
    """Its retirement raised or is unconfirmed (its routes already detached): it stays parked, its still comes down and
    the runtime's reconstruction is asked for at once. The pause's end neither asks it again nor unparks it, and admits
    nothing beside it; a Settings close raises it (its labelled full rebuild)."""
    m = rig
    first = m.manager._quick_visualizer_owner
    m.refuse_retire = True
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    assert m.manager._quick_visualizer_owner is first and m.parks == [("paused", True)]
    assert [scene.cleared for scene in m.scenes] == [1, 1] and [scene.closed for scene in m.scenes] == [0, 0]
    assert m.coordinator.events == ["hold", "ended"] and m.reloads == ["visualizer_release_refused"]
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert m.keeps == [True] and m.parks == [("paused", True)] and m.admissions == []       # not resumed warm
    assert m.reloads == ["visualizer_release_refused"]
    m.manager._reconcile_visualizer_release()           # a later unheld edge (power, Edit) never unparks it either
    m.pause.set_display_power(False, generation=1)
    m.pause.set_display_power(True, generation=2)
    assert m.parks == [("paused", True)] and m.admissions == [] and m.keeps == [True]
    with pytest.raises(RuntimeError, match="refused its release"):
        m.manager.finish_live_presence(())


def test_a_rebuild_that_raises_requests_the_reconstruction_and_a_settings_close_raises_it(rig):
    m = rig
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    m.admit_raises = RuntimeError("synthetic construct failure")
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)            # never raised out of the pause edge
    assert m.reloads == ["visualizer_rebuild_failed"] and m.manager._quick_visualizer_owner is None
    with pytest.raises(RuntimeError, match="synthetic construct failure"):
        m.manager.finish_live_presence(())
    assert m.manager._visualizer_rebuild_failure is None


def test_a_later_pause_clears_an_earlier_rebuilds_failure(rig):
    m = rig
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    m.admit_raises = RuntimeError("synthetic construct failure")
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert m.manager._visualizer_rebuild_failure is not None
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    assert m.manager._visualizer_rebuild_failure is None


def test_a_retired_manager_ignores_a_late_still(rig):
    m = rig
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    m.manager._retired = True
    _answer(m.scenes[0])
    assert m.retired == [] and [scene.closed for scene in m.scenes] == [0, 0]


def test_the_release_keeps_the_cards_stacking_place_and_the_rebuild_hands_it_over_with_no_reflow_between(rig):
    """The widgets stacked around the card stay where they are while its still holds the place; at the pause's end the
    kept reservation is dropped with no reflow and the fresh admission installs its own (one reflow, to the same
    place). The binding's own keep is ``test_visualizer_host_binding.py``'s (with its negative control)."""
    m = rig
    presenter = m.units[0].presenter
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    assert m.keeps == [True] and presenter.external_stack_obstacles == ("card",) and presenter.calls == []
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert presenter.calls == [((), False), (("card",), True)]
    assert m.manager._visualizer_held_stack_reservation is None


def test_a_rebuild_that_reserves_nothing_there_lets_the_widgets_reflow_once(rig):
    m = rig
    presenter = m.units[0].presenter
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    m.admit_reserves = False                    # admitted elsewhere, or a placement that reserves nothing
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert presenter.calls == [((), False), ((), True)]


def test_a_rebuild_that_raises_still_gives_the_place_back(rig):
    m = rig
    presenter = m.units[0].presenter
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    m.admit_raises = RuntimeError("synthetic construct failure")
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert presenter.calls == [((), False), ((), True)] and m.reloads == ["visualizer_rebuild_failed"]


def test_under_the_settings_exits_reveal_the_fresh_card_is_revealed_alone(rig):
    """The Settings exit's fade-out took the still out with the old layer: the unpark's rebuild behind the closed gate
    takes it down everywhere, so the reveal never fades the pre-session card back in (the first test is the control:
    an ordinary pause's end keeps it on the fresh card's display for the crossfade)."""
    m = rig
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    _answer(m.scenes[0])
    m.manager._settings_exit_reveal_pending = True          # ``_close_gates_for_renewal`` ran
    m.pause.set_reason(PAUSE_AUTO_IDLE, False)
    assert m.manager._quick_visualizer_owner is not None and [scene.cleared for scene in m.scenes] == [1, 1]


def test_the_in_process_engines_session_ends_with_its_owner_and_a_park_keeps_it_warm(qt_app):
    """The in-process (worker-fallback) engine is the process's one shared engine: its retiring owner ends its session
    (``end_session`` after its ``release``), which resets what a session leaves (bars, smoothing, adaptive state, the
    committed frame) through the canonical reset contract, so the fresh owner admitted at a pause's end starts cold, as
    an engine worker's new session does. The controls: a last release alone (the displays' park, whose warm re-entry
    is the fence's on both paths) resets nothing, and neither does an end while a host still holds it."""
    pytest.importorskip("numpy")
    from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine

    engine = _SpotifyBeatEngine(8)
    try:
        engine.set_floor_config(False, 0.1)
        engine.acquire()
        engine.acquire()
        engine._latest_bars = [0.9] * 8
        engine._smoothed_bars = [0.8] * 8
        engine._audio_worker._running_peak = 3.0
        engine._latest_authoritative_frame_ts = 12.5
        activation = engine.get_activation_id()
        engine.release()
        engine.end_session()                                # a host still holds it
        assert engine._smoothed_bars == [0.8] * 8 and engine._audio_worker._running_peak == 3.0
        assert engine.get_activation_id() == activation
        engine.release()                                    # the last: the displays' park stops capture only
        assert engine._smoothed_bars == [0.8] * 8 and engine._latest_authoritative_frame_ts == 12.5
        assert engine.get_activation_id() == activation
        engine.end_session()                                # the owner's retirement
        assert engine._latest_bars == [0.0] * 8 and engine._smoothed_bars == [0.0] * 8
        assert engine._audio_worker._running_peak == 0.5
        assert engine.get_activation_id() > activation
        assert engine.get_latest_authoritative_frame()[0] == 0.0     # cold: the next first frame is fresh
    finally:
        engine.force_stop()
        engine.deleteLater()


def test_an_engine_never_configured_ends_its_session_without_a_reset(qt_app):
    from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine

    engine = _SpotifyBeatEngine(8)
    try:
        engine.acquire()
        activation = engine.get_activation_id()
        engine.release()
        engine.end_session()                # its floor is unresolved: the reset contract would refuse it
        assert engine.get_activation_id() == activation
    finally:
        engine.force_stop()
        engine.deleteLater()


@pytest.mark.parametrize("reconciled", [True, False])
def test_a_slot_save_that_ends_edit_runs_the_release_the_session_held(rig, monkeypatch, reconciled):
    """A layout slot save during Edit saves and ends the session (``_save_layout_slot``), like Edit's own Save: the
    release the session held runs at its end. The negative control (``reconciled`` False: the end's reconcile taken
    out) leaves the owner parked and unreleased for the rest of the pause."""
    from engine.display_manager import DisplayManager

    m = rig
    layout = SimpleNamespace(is_active=True, is_fullscreen=False)

    def _save(*, defer_topology_reconciliation):
        assert defer_topology_reconciliation is True
        layout.is_active = False
        return True

    layout.save = _save
    layout.take_deferred_topology_reconciliation = lambda: None
    m.manager._quick_custom_layout_owner = layout
    saved: list = []
    m.manager.settings_manager = SimpleNamespace(get_widgets_map=lambda: {}, set_widgets_map=lambda *a, **k: None,
                                                 save=lambda: saved.append(1))
    if not reconciled:
        real = DisplayManager._reconcile_visualizer_release
        calls = iter([real])           # the pause's own edge runs it; the slot save's is taken out

        def _first_only(self):
            fn = next(calls, None)
            return fn(self) if fn is not None else False
        monkeypatch.setattr(DisplayManager, "_reconcile_visualizer_release", _first_only)
    m.pause.set_reason(PAUSE_AUTO_IDLE, True)
    assert m.scenes[0].asked == [] and m.manager._visualizer_released is False      # held by Edit, parked
    m.manager._save_layout_slot(1)
    assert layout.is_active is False
    assert (len(m.scenes[0].asked) == 1) is reconciled and m.manager._visualizer_released is reconciled
