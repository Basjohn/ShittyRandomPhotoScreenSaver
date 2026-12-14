"""6B-1 (Docs/Pause_Controls_and_Hidden_Work.md decision 2, operator 14 Dec): a pause ends the Visualizer's session and
its end rebuilds it gently.

"The visualizer is visible but frozen during pause and does not take up memory and ensure the visualizer always
rebuilds when leaving pause ... the rebuild is done gently visually." The REAL owner built by the host binding on an
unshown runtime (``tools/visualizer_replay/owner_worker_gate.py``'s rig; no window is shown, no device opened: recorded
PCM). On the engine worker the session runs in this process behind the supervisor stand-in (deterministic order); in
process the live engine runs on paced recorded capture with the owner's own cadence thread.

- A pause (``paused``: the user's, AUTO-PAUSE's, Minimize's) ends the session: on the worker its stop is sent and the
  link closed (the helper's lease released), in process the engine's reference released and its session ended
  (``BeatEngine.end_session``: a new activation, analysis cold). The newest frame stays on screen, frozen: nothing is
  presented while paused.
- The pause's end renews the session (on the worker a new session configured) and the handover is gentle: the held
  frame fades out on the new session's own publications, then the new session fades in, never a jump; nothing from
  before the pause is presented after the fade-out.
- The displays' power ends the session too, holding nothing (A7-L3): the renewal reveals from hidden.
- The Settings session's park is warm: the session is kept (Settings rebuilds the Visualizer with everything else).
- The audit's edges (14 Dec): a pause under the Settings park still holds the frame shown; a pause during the
  renewal's fade-out resumes it where it stands; the displays going dark during a pause drop the held frame; a
  renewal slow to come back falls back for its activation only, never counted for the run; Media stopped at the
  renewal still hands over; in process Media's edges during a pause wake nothing and the renewal carries them.

Negative controls: the pre-6B-1 warm park (no session-ending reason) keeps the session and presents the pre-pause frame
again with no fade; a renewal that binds at once (no fade-out of the held frame) jumps.
"""
from __future__ import annotations

import pytest

from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_owner_engine_worker_liveness import _record_fades, _stand_in_rig
from tools.visualizer_replay import owner_worker_gate as gate
from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    PARK_REASON_PAUSED,
    PARK_REASON_SETTINGS_SESSION,
)

#: The largest step between two presented fades a gentle handover allows (its half is 0.25 s: a frame at 60 Hz moves
#: it about 0.07; the GUI loop here is slower and coarser, never a whole jump).
GENTLE_STEP = 0.5


@pytest.fixture(autouse=True)
def _no_device_and_a_fresh_run(monkeypatch):
    from core.visualizer_engine.engine_worker import EngineSession
    from widgets.spotify_visualizer import engine_worker_link

    def _device(_config=None):
        raise AssertionError("a test opened an audio device")

    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", _device)
    monkeypatch.setattr(EngineSession, "LIVE_EDGE_TIMEOUT_S", 10.0)
    engine_worker_link.reset_run_state_for_testing()
    yield
    engine_worker_link.reset_run_state_for_testing()


@pytest.fixture(scope="module")
def pcm():
    from tools.visualizer_replay.live_engine_gate import paced_pcm

    return paced_pcm(3.0)


def _sent(stand_in, name: str) -> int:
    from core.process.types import MessageType

    kind = getattr(MessageType, name)
    return sum(1 for message, _payload in stand_in.sent if message == kind)


def _in_process_rig(pcm, mode: str = "spectrum"):
    from core.visualizer_engine.recorded_capture import PacedPcmSource

    samples, rate = pcm
    rig = gate.OwnerRig(mode, worker=False, playing=True, cadence="thread", paced=PacedPcmSource(samples, rate))
    try:
        owner = rig.build()
    except BaseException:
        rig.close()
        raise
    return rig, owner


def _count_recovery_deadlines(monkeypatch, owner) -> list:
    """The recovery deadlines ``owner`` arms from now on (its single-shots for ``_on_recovery_deadline``)."""
    from core.threading.manager import ThreadManager

    armed: list = []
    single_shot = ThreadManager.single_shot

    def counting(delay_ms, func, *args, **kwargs):
        if getattr(func, "__func__", None) is owner_module.QuickDisplayVisualizerOwner._on_recovery_deadline \
                and getattr(func, "__self__", None) is owner:
            armed.append(delay_ms)
        return single_shot(delay_ms, func, *args, **kwargs)

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(counting))
    return armed


def _handover(fades: list, held_state) -> dict:
    """The presented fades after a renewal: the held frame's fade-out, then the new session's fade-in."""
    values = [fade for fade, _logical in fades]
    assert values, "nothing was presented after the renewal"
    low = values.index(min(values))
    out, into = values[:low + 1], values[low:]
    return {
        "values": values,
        "monotone": all(b <= a + 1e-6 for a, b in zip(out, out[1:])) and all(b >= a - 1e-6 for a, b in zip(into, into[1:])),
        "largest_step": max((abs(b - a) for a, b in zip(values, values[1:])), default=0.0),
        "fading_out": sum(1 for value in out if 0.0 < value < 1.0),
        "fading_in": sum(1 for value in into if 0.0 < value < 1.0),
        "ends_shown": values[-1] == pytest.approx(1.0),
        "held_after_fade_out": any(logical is held_state for _fade, logical in fades[low + 1:]),
        "held_in_fade_out": bool(faded := [logical for _fade, logical in fades[:low] if _fade < 1.0])
        and all(logical is held_state for logical in faded),
    }


# ------------------------------------------------------------------------------------------------ on the worker


@pytest.mark.qt
@pytest.mark.parametrize("pre_fix", (False, True))
def test_a_pause_ends_the_worker_session_keeps_the_frame_frozen_and_its_end_rebuilds_it_gently(
        qt_app, pcm, monkeypatch, pre_fix):
    if pre_fix:
        monkeypatch.setattr(owner_module, "SESSION_ENDING_PARK_REASONS", frozenset())    # the warm park of before
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        link = owner._worker
        held = link.mailbox.last_taken
        assert held is not None
        stops, configures = _sent(stand_in, "VIS_STOP"), _sent(stand_in, "VIS_CONFIGURE")
        deadlines = _count_recovery_deadlines(monkeypatch, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        rig.settle()
        assert deadlines == []                                     # the session's end arms nothing: the renewal does
        ended = owner._worker is None
        assert ended is not pre_fix and owner._session_ended is not pre_fix
        assert (_sent(stand_in, "VIS_STOP") == stops + 1) is not pre_fix              # the helper's session stops
        if not pre_fix:
            assert link._closed                                                       # its reader is closed
            assert owner._worker_recovery["held"] is held and owner._mode_transition_phase == "recovering"
        frozen = len(rig.published)
        _pump(rig, 0.4)
        assert len(rig.published) == frozen                                            # frozen: nothing presented
        fades = _record_fades(rig, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert len(deadlines) == (0 if pre_fix else 1)             # the renewal's bound, armed once
        renewed = owner._worker
        assert (renewed is not None and renewed is not link) is not pre_fix
        assert (_sent(stand_in, "VIS_CONFIGURE") == configures + 1) is not pre_fix    # a new session
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle" and owner._worker is not None
        handover = _handover(fades, held.state)
        if pre_fix:
            # The warm park: no handover at all, the session's next frame shown at once.
            assert handover["fading_out"] == 0 and handover["fading_in"] == 0, handover["values"]
        else:
            assert handover["monotone"] and handover["ends_shown"], handover["values"]
            assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
            assert handover["largest_step"] <= GENTLE_STEP, handover["values"]
            assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]
            assert owner._worker_failures == 0                                         # a renewal is no failure
        from widgets.spotify_visualizer import engine_worker_link
        assert not engine_worker_link.worker_disabled_for_run()
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_display_power_ends_the_worker_session_holding_nothing_and_its_return_reveals_from_hidden(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        link = owner._worker
        pre_park = link.mailbox.last_taken.state
        assert owner.set_display_power(False)
        assert owner._worker is None and owner._session_ended
        assert owner._worker_recovery["held"] is None                                  # A7-L3: nothing held
        fades = _record_fades(rig, owner)
        mark = len(rig.published)
        assert owner.set_display_power(True)
        assert owner._worker is not None and owner._worker is not link
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle"
        values = [fade for fade, _logical in fades]
        assert values and values[0] < 0.5 and values[-1] == pytest.approx(1.0), values      # revealed from hidden
        assert all(b >= a - 1e-6 for a, b in zip(values, values[1:])), values
        assert not any(logical is pre_park for logical in rig.published[mark:])
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_the_settings_session_park_keeps_the_worker_session(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 0.5)
        link = owner._worker
        stops, configures = _sent(stand_in, "VIS_STOP"), _sent(stand_in, "VIS_CONFIGURE")
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
        rig.settle()
        assert owner._worker is link and not owner._session_ended and not owner.display_power_on
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
        rig.settle()
        assert owner._worker is link and owner.display_power_on
        assert _sent(stand_in, "VIS_STOP") == stops and _sent(stand_in, "VIS_CONFIGURE") == configures
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_settings_opened_and_closed_during_a_pause_leaves_it_ended_and_the_pause_end_renews_once(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 0.5)
        configures = _sent(stand_in, "VIS_CONFIGURE")
        owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True) is False      # already ended: nothing
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False) is False     # still paused: still ended
        assert owner._worker is None and owner._session_ended
        assert _sent(stand_in, "VIS_CONFIGURE") == configures
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert _sent(stand_in, "VIS_CONFIGURE") == configures + 1 and owner._worker is not None
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle")
        assert owner._mode_transition_phase == "idle"
    finally:
        rig.close()
        stand_in.close()


# ------------------------------------------------------------------------------------------------ in process


@pytest.mark.qt
@pytest.mark.parametrize("pre_fix", (False, True))
def test_in_process_a_pause_ends_the_engine_session_and_its_end_rebuilds_it_gently(qt_app, pcm, monkeypatch,
                                                                                  pre_fix):
    if pre_fix:
        monkeypatch.setattr(owner_module, "SESSION_ENDING_PARK_REASONS", frozenset())    # the warm park of before
    rig, owner = _in_process_rig(pcm)
    try:
        _pump(rig, 1.0)
        engine = owner.controller.engine
        held = owner.controller.logical_mailbox.last_taken
        assert held is not None
        activation = engine.get_activation_id()
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner._session_ended is not pre_fix
        assert (engine.get_activation_id() != activation) is not pre_fix             # end_session: a new activation
        assert engine._ref_count == 0                                                  # capture released (both)
        frozen = len(rig.published)
        _pump(rig, 0.4)
        assert len(rig.published) == frozen                                            # frozen: nothing presented
        fades = _record_fades(rig, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle"
        handover = _handover(fades, held.state)
        if pre_fix:
            assert handover["fading_out"] == 0 and handover["fading_in"] == 0, handover["values"]
        else:
            assert handover["monotone"] and handover["ends_shown"], handover["values"]
            assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
            assert handover["largest_step"] <= GENTLE_STEP, handover["values"]
            assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]
            identity = owner.render_identity
            assert (identity.engine_generation, identity.activation_id) == owner.engine_identity()
    finally:
        rig.close()


# ------------------------------------------------------------------------------------------------ the audit's edges


@pytest.mark.qt
def test_a_pause_under_the_settings_park_still_holds_the_frame_and_fades_it_out(qt_app, pcm):
    # The Settings session's warm park first (its frame stays shown, frozen, though the owner is parked), then a pause
    # (an AUTO-PAUSE while Settings is open): the session's end holds that frame and the renewal fades it out, then in.
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        held = owner._worker.mailbox.last_taken
        assert held is not None
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
        rig.settle()
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner._session_ended and owner._worker_recovery["held"] is held
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False) is False      # still paused: still ended
        fades = _record_fades(rig, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle"
        handover = _handover(fades, held.state)
        assert handover["monotone"] and handover["ends_shown"], handover["values"]
        assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
        assert handover["largest_step"] <= GENTLE_STEP, handover["values"]
        assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_pause_during_the_renewals_fade_out_resumes_it_where_it_stands(qt_app, pcm):
    # A second pause while the first renewal fades its held frame out: at the second renewal the fade goes on from the
    # fade drawn at that pause (its clock restarts), never a jump to hidden.
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        held = owner._worker.mailbox.last_taken
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        fades = _record_fades(rig, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 3.0, until=lambda: owner._mode_transition_phase == "recovering"
              and any(0.6 < fade < 0.95 for fade, _logical in fades))
        at = owner._mode_transition_fade
        assert owner._mode_transition_phase == "recovering" and 0.6 < at < 0.95, at
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        _pump(rig, 0.5)                                     # paused longer than the fade's half
        mark = len(fades)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > mark + 3)
        assert owner._mode_transition_phase == "idle"
        after = [fade for fade, _logical in fades[mark:]]
        low = after.index(min(after))
        assert sum(1 for fade in after[:low] if 0.0 < fade < at + 1e-6) >= 2, after    # the fade-out went on
        handover = _handover(fades, held.state)
        assert handover["monotone"] and handover["ends_shown"], handover["values"]
        assert handover["largest_step"] <= GENTLE_STEP, handover["values"]
        assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_the_displays_going_dark_during_a_pause_drop_the_held_frame_and_their_return_reveals_from_hidden(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        held = owner._worker.mailbox.last_taken
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner._worker_recovery["held"] is held
        owner.set_display_power(False)
        assert owner._worker_recovery["held"] is None                                  # A7-L3: nothing held
        assert owner.set_park_reason(PARK_REASON_PAUSED, False) is False               # still dark: still ended
        fades = _record_fades(rig, owner)
        mark = len(rig.published)
        assert owner.set_display_power(True)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle"
        values = [fade for fade, _logical in fades]
        assert values and values[0] < 0.5 and values[-1] == pytest.approx(1.0), values      # revealed from hidden
        assert all(b >= a - 1e-6 for a, b in zip(values, values[1:])), values
        assert not any(logical is held.state for logical in rig.published[mark:])
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_renewal_slow_to_come_back_falls_back_for_its_activation_only(qt_app, pcm, monkeypatch):
    # The renewed session never publishes (a helper slow to spawn): the renewal's deadline falls back in process for
    # this activation, and the worker stays on for the run (a renewal is no failure; one counted deadline would turn
    # the worker off for the rest of the run).
    from core.visualizer_engine.engine_worker import EngineSession
    from widgets.spotify_visualizer import engine_worker_link

    monkeypatch.setattr(owner_module, "_ACTIVATION_TRANSACTION_DEADLINE_MS", 500)
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
            _pump(rig, 1.0)
            assert owner.set_park_reason(PARK_REASON_PAUSED, True)
            monkeypatch.setattr(EngineSession, "_start_cadence", lambda self: None)   # the renewal stays silent
            assert owner.set_park_reason(PARK_REASON_PAUSED, False)
            _pump(rig, 4.0, until=lambda: owner._worker is None and owner._mode_transition_phase == "idle")
        assert owner._worker is None and owner._mode_transition_phase == "idle"        # in process, revealed
        assert not engine_worker_link.worker_disabled_for_run()
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_renewal_with_media_stopped_during_the_pause_still_hands_over_gently(qt_app, pcm):
    from widgets.spotify_visualizer import engine_worker_link

    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        held = owner._worker.mailbox.last_taken
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        owner.set_playing(False)                                                       # Media stopped meanwhile
        fades = _record_fades(rig, owner)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
        assert owner._mode_transition_phase == "idle" and owner._worker is not None
        handover = _handover(fades, held.state)
        assert handover["monotone"] and handover["ends_shown"], handover["values"]
        assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
        assert not engine_worker_link.worker_disabled_for_run()
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
@pytest.mark.parametrize("media", ("stopped", "stopped_then_played"))
def test_in_process_media_edges_during_a_pause_wake_nothing_and_the_renewal_carries_them(qt_app, pcm, monkeypatch,
                                                                                        media):
    rig, owner = _in_process_rig(pcm)
    try:
        _pump(rig, 1.0)
        engine = owner.controller.engine
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert engine._ref_count == 0
        woken: list = []
        for name in ("wake", "ensure_started"):
            original = getattr(engine, name)
            monkeypatch.setattr(engine, name, lambda _o=original, _n=name: (woken.append(_n), _o())[1])
        owner.set_playing(False)
        if media == "stopped_then_played":
            owner.set_playing(True)
        assert woken == []                                                             # capture stays released
        assert engine._ref_count == 0
        playing = media == "stopped_then_played"
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert engine._is_spotify_playing is playing                                   # carried to the engine
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle")
        assert owner._mode_transition_phase == "idle"
    finally:
        rig.close()
