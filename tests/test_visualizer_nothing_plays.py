"""When Nothing Plays: Idle or Pause (Docs/Future_Work/Pause_Controls_and_Hidden_Work.md decision 22, operator 26 Dec).

With Pause chosen a Visualizer that hears nothing freezes and comes back "exactly as after a normal pause": one more park
reason (``nothing_plays``), set from Media's own word after a short hold, taken away the moment music plays, its return
the pause's own (``_renew_session``). The REAL owner on the unshown rig of ``test_visualizer_pause_session_renewal``: on
the engine worker behind the supervisor stand-in, and in process; recorded music, no device, no window.
"""
from __future__ import annotations

import itertools

import pytest

from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_owner_engine_worker_liveness import _record_fades
from tests.test_visualizer_pause_session_renewal import (  # noqa: F401  (fixtures)
    _handover, _in_process_rig, _no_device_and_a_fresh_run, _sent, _stand_in_rig, pcm)
from widgets.spotify_visualizer import visualizer_park
from widgets.spotify_visualizer.visualizer_park import (
    PARK_REASON_DISPLAY_POWER, PARK_REASON_NOTHING_PLAYS, PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, ParkState)

HOLD_MS = 120


@pytest.fixture(autouse=True)
def _short_hold(monkeypatch):
    monkeypatch.setattr(visualizer_park, "NOTHING_PLAYS_HOLD_MS", HOLD_MS)


@pytest.fixture
def rigs(pcm):  # noqa: F811
    """``build(worker, mode, **host)``: (stand-in or None, rig, owner with Pause chosen, shown in full)."""
    from widgets.spotify_visualizer import engine_worker_link

    built = []

    def build(worker: bool = True, mode: str = "spectrum", *, pause: bool = True):
        if worker:
            stand_in, rig, owner = _stand_in_rig(pcm, mode)
        else:
            stand_in, (rig, owner) = None, _in_process_rig(pcm, mode)
        built.append((stand_in, rig))
        owner.pause_when_nothing_plays(pause)
        _shown(rig, owner)
        return stand_in, rig, owner

    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):    # every renewed session's too
        yield build
    for stand_in, rig in reversed(built):
        rig.close()
        if stand_in is not None:
            stand_in.close()


def _shown(rig, owner) -> None:
    """Pump until the card is fully shown at rest."""
    _pump(rig, 15.0, until=lambda: not owner._owes_paused_frame() and owner._mode_transition_phase == "idle")
    assert not owner._owes_paused_frame() and owner._mode_transition_phase == "idle"


def _count_deadlines(monkeypatch, owner) -> list:
    """Every single-shot armed for the hold from now on."""
    from core.threading.manager import ThreadManager

    armed: list = []
    single_shot = ThreadManager.single_shot

    def counting(delay_ms, func, *args, **kwargs):
        handle = single_shot(delay_ms, func, *args, **kwargs)
        if getattr(func, "__self__", None) is owner and func.__name__ == "_on_silence":
            armed.append(handle)
        return handle

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(counting))
    return armed


def _fall_silent(rig, owner) -> None:
    """Media says nothing plays, and the hold passes."""
    owner.set_playing(False)
    _pump(rig, 5.0, until=lambda: PARK_REASON_NOTHING_PLAYS in owner.park_reasons)
    assert PARK_REASON_NOTHING_PLAYS in owner.park_reasons


def _record_phases(rig, owner) -> list:
    """The owner's phases in order, each once, from now on, as its presentations pass through them."""
    phases = [owner._mode_transition_phase]
    sync = owner._sync_present_transaction

    def recording():
        done = sync()
        if owner._mode_transition_phase != phases[-1]:
            phases.append(owner._mode_transition_phase)
        return done

    owner._sync_present_transaction = recording
    return phases


@pytest.mark.qt
@pytest.mark.parametrize("worker, mode", [(True, "spectrum"), (False, "spectrum"), (True, "sphere"), (False, "sphere")])
def test_the_return_takes_a_pauses_own_steps(qt_app, rigs, worker, mode):
    _stand_in, rig, owner = rigs(worker, mode)
    phases = _record_phases(rig, owner)
    walks, handovers = [], []
    for silence in (False, True):
        held = owner.controller.logical_mailbox.last_taken
        if silence:
            _fall_silent(rig, owner)
        else:
            owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner.park_state is ParkState.ENDED and owner._worker is None
        held = owner._worker_recovery["held"]
        assert held is not None
        frozen = len(rig.published)
        _pump(rig, 0.3)
        assert len(rig.published) == frozen                       # frozen: nothing more is presented
        fades = _record_fades(rig, owner)
        phases[:] = [owner._mode_transition_phase]
        if silence:
            owner.set_playing(True)                               # at once, no hold on the way back
        else:
            owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert owner.park_state is ParkState.RENEWING and (owner._worker is not None) is worker
        _shown(rig, owner)
        walks.append(list(phases))
        handovers.append(_handover(fades, held.state))
    assert walks[0] == walks[1] and walks[1][0] == "recovering" and walks[1][-1] == "idle", walks
    for handover in handovers:
        assert handover["monotone"] and handover["ends_shown"] and not handover["cuts"], handover["values"]
        assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
        assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]


@pytest.mark.qt
def test_the_hold_is_one_deadline_and_a_change_of_song_never_freezes(qt_app, rigs, monkeypatch):
    _stand_in, rig, owner = rigs()
    link, armed = owner._worker, _count_deadlines(monkeypatch, owner)
    owner.set_playing(True)
    assert armed == []                                            # playing: nothing runs
    for _word in range(5):
        owner.set_playing(False)                                  # a player says so again and again
    assert len(armed) == 1 and armed[0].active
    _pump(rig, HOLD_MS / 4000.0)
    owner.set_playing(True)                                       # the next song
    assert not armed[0].active and owner.park_reasons == frozenset()
    _pump(rig, HOLD_MS / 400.0)
    assert owner.park_reasons == frozenset() and owner._worker is link and len(armed) == 1
    _fall_silent(rig, owner)
    assert len(armed) == 2 and not armed[1].active
    for _word in range(5):
        owner.set_playing(False)
    _pump(rig, HOLD_MS / 400.0)
    assert len(armed) == 2 and owner.park_state is ParkState.ENDED     # frozen: nothing runs


@pytest.mark.qt
@pytest.mark.parametrize("worker", (True, False))
def test_idle_leaves_everything_as_it_was(qt_app, rigs, monkeypatch, worker):
    _stand_in, rig, owner = rigs(worker, pause=False)
    link, armed = owner._worker, _count_deadlines(monkeypatch, owner)
    owner.set_playing(False)
    presented = len(rig.published)
    _pump(rig, HOLD_MS / 1000.0 + 0.4)
    assert armed == [] and owner.park_reasons == frozenset() and owner.park_state is ParkState.RUNNING
    assert owner._worker is link and len(rig.published) > presented    # its Idle goes on


@pytest.mark.qt
def test_it_wakes_only_when_the_last_reason_is_gone_and_only_once(qt_app, rigs):
    stand_in, rig, owner = rigs()
    reasons = (PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, PARK_REASON_DISPLAY_POWER, PARK_REASON_NOTHING_PLAYS)
    orders = list(itertools.permutations(reasons))

    def say(reason, on):
        if reason == PARK_REASON_NOTHING_PLAYS:
            if on:
                _fall_silent(rig, owner)
            else:
                owner.set_playing(True)
        else:
            owner.set_park_reason(reason, on)

    for index, order in enumerate(orders):
        leaving = orders[(index * 7 + 3) % len(orders)]
        for reason in order:
            say(reason, True)
        assert owner.park_reasons == frozenset(reasons) and owner.park_state is ParkState.ENDED, order
        for reason in leaving[:-1]:
            say(reason, False)
            # Displays back under another reason show one frame, then stand still again (decision 2): not a wake.
            _pump(rig, 10.0, until=lambda: not owner.is_unparked)
            assert not owner.is_unparked and owner.park_reasons, (order, leaving, reason)
        # Displays back under Settings alone: that park keeps its session (warm), so its end opens none.
        renews = int(owner.park_state is ParkState.ENDED)
        assert renews or leaving[-1] == PARK_REASON_SETTINGS_SESSION
        opened = _sent(stand_in, "VIS_CONFIGURE")
        say(leaving[-1], False)
        assert owner.is_unparked and _sent(stand_in, "VIS_CONFIGURE") == opened + renews, (order, leaving)
        _shown(rig, owner)
        assert _sent(stand_in, "VIS_CONFIGURE") == opened + renews


@pytest.mark.qt
def test_a_retired_owner_leaves_no_deadline(qt_app, rigs, monkeypatch):
    _stand_in, rig, owner = rigs()
    armed = _count_deadlines(monkeypatch, owner)
    owner.set_playing(False)
    assert armed[0].active
    owner.retire()
    assert not armed[0].active
    owner.set_playing(False)
    assert len(armed) == 1
