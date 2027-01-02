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
  image blends into the new session on a same-view Vulkan manual or automatic resume. Otherwise the held frame
  fades out on the new session's publications, then the new session fades in.
- The displays' power ends the session too, holding nothing (A7-L3): the renewal reveals from hidden.
- The Settings session's park is warm: the session is kept (Settings rebuilds the Visualizer with everything else).
- A paused card is visible, never empty (C2, 16 Dec): an owner built under a pause, one whose first appearance or
  reveal is under way and one whose displays return under a pause show one full frame, then park with it held. Built
  while the displays are off, an owner opens no session at all.
- The audit's edges (14 Dec): a pause under the Settings park still holds the frame shown; a pause during the
  renewal's fade-out resumes it where it stands; the displays going dark during a pause drop the held frame; a
  renewal slow to come back falls back for its activation only, never counted for the run; Media stopped at the
  renewal still hands over; in process Media's edges during a pause wake nothing and the renewal carries them.

Negative controls: the pre-6B-1 warm park (no session-ending reason) keeps the session and presents the pre-pause frame
again with no fade; a renewal that shows the new frame at full strength without blending jumps.
"""
from __future__ import annotations

import time

import pytest

from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_owner_engine_worker_liveness import _record_fades, _stand_in_rig as _liveness_rig
from tools.visualizer_replay import owner_worker_gate as gate
from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module
from widgets.spotify_visualizer import visualizer_park
from widgets.spotify_visualizer.visualizer_park import PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, OwedFrame, ParkState


class _FrameClock:
    """The owner's transition clock for these tests: real time, but a stall of the machine counts as one frame (a fifth
    of a fade's half at most). What is drawn then says what the owner does, never how busy the machine was. It only
    answers when the owner asks; ``skip`` lets time pass on purpose."""

    def __init__(self, owner) -> None:
        self._real = owner._transition_clock
        self._longest = owner._transition_half_duration_s / 5.0
        self._read = self._now = self._real()
        owner._transition_clock = self

    def __call__(self) -> float:
        read = self._real()
        self._now += min(read - self._read, self._longest)
        self._read = read
        return self._now

    def skip(self, seconds: float) -> None:
        self._now += seconds


def _stand_in_rig(pcm, *args, **kwargs):
    stand_in, rig, owner = _liveness_rig(pcm, *args, **kwargs)
    _FrameClock(owner)
    return stand_in, rig, owner


def _cuts(values: list) -> list:
    """Where the card went between fully shown and hidden with nothing in between."""
    return [(a, b) for a, b in zip(values, values[1:]) if {round(a, 3), round(b, 3)} == {0.0, 1.0}]


@pytest.fixture(autouse=True)
def _no_device_and_a_fresh_run(monkeypatch):
    from core.visualizer_engine.engine_worker import EngineSession
    from widgets.spotify_visualizer import engine_worker_link

    def _device(_config=None):
        raise AssertionError("a test opened an audio device")

    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", _device)
    monkeypatch.setattr(EngineSession, "LIVE_EDGE_TIMEOUT_S", 10.0)
    # A pause waits for a first appearance still fading in (C2): short here, so a pump of half a second is past it.
    monkeypatch.setattr(owner_module, "ACTIVATION_SCENE_FADE_DURATION_S", 0.25)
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
    _FrameClock(owner)
    return rig, owner


@pytest.mark.qt
@pytest.mark.parametrize("expanded", (False, True), ids=("card", "fullscreen"))
def test_manual_and_automatic_release_blend_only_over_the_same_drawn_view(qt_app, pcm, expanded, vulkan_run):
    from types import SimpleNamespace

    from engine.displays_pause import DisplaysPause
    from engine.pause_owner import MANUAL_RESUME_REASONS, PAUSE_MINIMIZED, PAUSE_SAVER, PAUSE_USER, PauseState
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 5.0, until=lambda: not owner._owes_paused_frame())
        if expanded:
            assert owner.full_display.set_expanded_display(True)
        binding = VisualizerHostBinding(SimpleNamespace(admitted_owner=lambda: owner))
        rig.visualizer_admission = SimpleNamespace(display=owner.host, binding=binding)
        rig._retired = False
        pause = DisplaysPause(rig)
        frames = []
        held = None
        commit = owner.place.apply_presentation

        def record(ordinary, *, wide=None):
            picture = wide if wide is not None else ordinary
            frames.append((picture.resume_mix, picture.content_fade, picture.expanded_display, rig.published[-1] is held))
            commit(ordinary, wide=wide)

        owner.place.apply_presentation = record
        owner._sync.set_presentation_route(*owner.full_display.route())
        for reason in (*MANUAL_RESUME_REASONS, PAUSE_MINIMIZED, PAUSE_SAVER):
            pause.state = before = PauseState(frozenset({reason}))
            assert pause._pause_visualizer()
            held = owner._worker_recovery["held"].state
            frames.clear()
            pause.state = PauseState()
            assert pause._pause_visualizer(before)
            lifted = []
            assert owner.call_when_renewed(lambda: lifted.append(len(frames)))
            _pump(rig, 8.0, until=lambda: owner.is_settled)
            assert owner.is_settled and len(lifted) == 1 and lifted[0] > 0
            assert all(full is expanded for _, _, full, _ in frames)
            mix = [value for value, *_ in frames]
            if reason in MANUAL_RESUME_REASONS:
                assert mix[0] == 0.0 and mix[-1] == 1.0 and mix == sorted(mix)
                assert sum(0 < v < 1 for v in mix) >= 2
                assert all(fade == 1.0 and not reused for _, fade, _, reused in frames)
                assert mix[lifted[0] - 1] == 0.0
            else:
                assert all(value == 1.0 for value in mix)
                assert min(fade for _, fade, _, _ in frames) == 0.0

        # A second park before any fresh publication cancels the first release's request.
        pause.state = before = PauseState(frozenset({PAUSE_USER}))
        assert pause._pause_visualizer()
        pause.state = PauseState()
        assert pause._pause_visualizer(before)
        pause.state = PauseState(frozenset({PAUSE_MINIMIZED}))
        assert pause._pause_visualizer()
        assert not owner._worker_recovery.get("blend")
    finally:
        rig.close()
        stand_in.close()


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
        "cuts": _cuts(values),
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
        monkeypatch.setattr(visualizer_park, "SESSION_ENDING_PARK_REASONS", frozenset())    # the warm park of before
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 1.0)
        # Its first frame fully shown before the pause (a pause that finds it still fading in runs on until then,
        # decision 2): the suite's load can stretch the fade past the second above, so wait on the state itself.
        settled = time.perf_counter() + 15.0
        while owner._owes_paused_frame() and time.perf_counter() < settled:
            _pump(rig, 0.1)
        assert not owner._owes_paused_frame()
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
            assert not handover["cuts"], handover["values"]
            assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]
            assert owner._worker_failures == 0                                         # a renewal is no failure
        from widgets.spotify_visualizer import engine_worker_link
        assert not engine_worker_link.worker_disabled_for_run()
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
@pytest.mark.parametrize("dark", (False, True))              # a frame held through the pause, or nothing held
def test_the_renewal_says_when_its_session_reaches_the_screen(qt_app, pcm, dark):
    """C6: PAUSED lifts on it. Never before: until then the screen shows the old, frozen frame (or nothing)."""
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 0.6)
        said = []
        assert owner.call_when_renewed(lambda: said.append("early")) is False            # nothing renews
        owner.set_park_reason(PARK_REASON_PAUSED, True)
        if dark:
            owner.set_display_power(False)
        assert owner.call_when_renewed(lambda: said.append("early")) is False            # still paused
        owner.set_park_reason(PARK_REASON_PAUSED, False)
        if dark:
            assert owner.call_when_renewed(lambda: said.append("early")) is False        # resumed in the dark
            owner.set_display_power(True)
        presented = len(rig.published)
        assert owner.call_when_renewed(
            lambda: said.append((len(rig.published) - presented, owner._mode_transition_phase))) is True
        _pump(rig, 5.0, until=lambda: bool(said))
        assert len(said) == 1 and said[0][1] == ("fading_in" if dark else "recovering"), said
        assert said[0][0] <= 2, said                                                      # at once, not after the fade
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle")
        assert owner._mode_transition_phase == "idle" and len(said) == 1
        assert owner.call_when_renewed(lambda: None) is False
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_renewal_has_the_first_modes_maps_made_on_the_pool_again(qt_app, pcm, monkeypatch):
    """Built dark (or under a warm park) nothing was requested, or the park dropped it: the first draw at the return
    decoded Waveform's floor maps on the GUI thread (156 ms, the overnight run of 15 Dec)."""
    asked = []
    monkeypatch.setattr(owner_module.QuickDisplayVisualizerOwner, "_prepare_first_mode",
                        lambda self: asked.append(self._controller.thread_manager))
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"display_power_on": False})
    try:
        assert asked == []                                                                # dark: nothing to draw
        owner.set_display_power(True)
        assert len(asked) == 1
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
        assert owner._worker is link and not owner._session_ended and not owner.is_unparked
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
        rig.settle()
        assert owner._worker is link and owner.is_unparked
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
        monkeypatch.setattr(visualizer_park, "SESSION_ENDING_PARK_REASONS", frozenset())    # the warm park of before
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
            assert not handover["cuts"], handover["values"]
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
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
        rig.settle()                                        # a frame on its way at the park is still taken and shown
        held = owner._worker.mailbox.last_taken
        assert held is not None and held.state is rig.published[-1]                     # the frame on screen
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
        assert not handover["cuts"], handover["values"]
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
              and 0.0 < owner._mode_transition_fade < 1.0)
        at = owner._mode_transition_fade
        assert owner._mode_transition_phase == "recovering" and 0.0 < at < 1.0, at      # on its way out
        assert owner.set_park_reason(PARK_REASON_PAUSED, True)
        _pump(rig, 0.1)
        owner._transition_clock.skip(2.0 * owner._transition_half_duration_s)           # paused longer than the fade
        mark = len(fades)
        assert owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > mark + 3)
        assert owner._mode_transition_phase == "idle"
        after = [fade for fade, _logical in fades[mark:]]
        low = after.index(min(after))
        assert sum(1 for fade in after[:low] if 0.0 < fade < at + 1e-6) >= 2, after    # the fade-out went on
        handover = _handover(fades, held.state)
        assert handover["monotone"] and handover["ends_shown"], handover["values"]
        assert not handover["cuts"], handover["values"]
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
@pytest.mark.parametrize("paused", (False, True))
@pytest.mark.parametrize("worker", (True, False))
def test_a_wake_never_cuts_the_visualizer(qt_app, pcm, worker, paused):
    """C7: the frame on screen when the displays went off was still drawn in full at their return, and the renewed
    session's first frame cut it to nothing before its own fade in. It is hidden as they go dark, once."""
    stand_in = None
    if worker:
        stand_in, rig, owner = _stand_in_rig(pcm)
    else:
        rig, owner = _in_process_rig(pcm)
    try:
        _pump(rig, 1.0)
        assert rig.phases[-1][1] == pytest.approx(1.0)
        if paused:
            owner.set_park_reason(PARK_REASON_PAUSED, True)
        shown = len(rig.phases)
        owner.set_display_power(False)
        assert [fade for _phase, fade in rig.phases[shown:]] == [0.0]                 # one presentation, in the dark
        _pump(rig, 0.3)
        assert len(rig.phases) == shown + 1                                           # and nothing more while dark
        owner.set_display_power(True)
        if paused:
            _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
            assert rig.phases[-1][1] == pytest.approx(1.0)                            # C2: a paused card is not empty
            owner.set_park_reason(PARK_REASON_PAUSED, False)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(rig.phases) > shown + 4)
        lit = [fade for _phase, fade in rig.phases[shown:]]
        assert lit[-1] == pytest.approx(1.0) and any(0.0 < fade < 1.0 for fade in lit) and not _cuts(lit), lit
    finally:
        rig.close()
        if stand_in is not None:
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
def test_a_renewal_that_cannot_open_its_session_leaves_the_worker_on_for_the_run(qt_app, pcm, monkeypatch):
    # C8: the renewal's exception path counted as a failure and turned the worker off for the rest of the run.
    from widgets.spotify_visualizer import engine_worker_link

    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
            _pump(rig, 1.0)
            assert owner.park_state is ParkState.RUNNING
            assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True) and owner.park_state is ParkState.WARM
            assert owner.set_park_reason(PARK_REASON_PAUSED, True) and owner.park_state is ParkState.ENDED
            owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)

            def refuse(*_args):
                raise RuntimeError("no helper")

            monkeypatch.setattr(owner, "_open_engine_worker_session", refuse)
            assert owner.set_park_reason(PARK_REASON_PAUSED, False) and owner.park_state is ParkState.RENEWING
            _pump(rig, 4.0, until=lambda: owner._mode_transition_phase == "idle")
        assert owner._worker is None and owner.park_state is ParkState.RUNNING          # in process, revealed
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


# ------------------------------------------------------------------------------------------------ C2: the owed frame


def test_the_owed_frame_waits_for_the_music_and_never_for_ever():
    from types import SimpleNamespace

    def frame(source, playing=True):
        return SimpleNamespace(source_timestamp=source, playing=playing)

    owed = OwedFrame()
    assert not owed.settled(frame(10.0), 0.0, shown=False)               # the sound counts from its first frame
    assert not owed.settled(frame(10.9), 0.9, shown=True)                # still in the engine's first second
    assert owed.settled(frame(11.3), 1.3, shown=True)
    assert not OwedFrame().settled(frame(30.0), 5.0, shown=True)      # each owed frame counts its own
    stopped = OwedFrame()
    assert not stopped.settled(frame(None, playing=False), 0.0, shown=False)
    assert stopped.settled(frame(None, playing=False), 0.1, shown=True)  # nothing plays: its resting scene at once
    silent = OwedFrame()
    assert not silent.settled(frame(None), 1.0, shown=True)
    assert not silent.settled(frame(None), 4.9, shown=True) and silent.settled(frame(None), 5.0, shown=True)


def test_the_owed_frame_gives_up_on_a_window_that_draws_nothing_but_not_on_a_slow_one():
    owed, bound = OwedFrame(), owner_module._PREPARED_REVEAL_DEADLINE_S
    assert not owed.given_up(10.0, 0, False, bound) and not owed.given_up(10.0 + bound - 0.01, 0, False, bound)
    assert owed.given_up(10.0 + bound, 0, False, bound)                         # nothing drawn, nothing prepared
    slow = OwedFrame()
    assert not slow.given_up(10.0, 0, False, bound)
    assert not slow.given_up(19.0, 0, True, bound) and not slow.given_up(20.0, 1, False, bound)    # a cold compile is progress
    assert slow.given_up(20.0 + bound, 1, False, bound)


def _paused_with_its_frame(owner) -> bool:
    return owner._session_ended and not owner._park_frame_owed


def _assert_held_in_full(rig, owner) -> None:
    """Frozen at a full frame: the newest one presented is held at fade 1.0 and nothing more is presented."""
    held = owner._worker_recovery["held"]
    assert held is not None and owner._worker_recovery["fade_from"] == pytest.approx(1.0)
    assert rig.phases[-1][1] == pytest.approx(1.0)
    assert owner._worker is None and not owner.is_unparked
    frozen = len(rig.published)
    _pump(rig, 0.3)
    assert len(rig.published) == frozen > 0


def _resumes_from_the_held_frame(rig, owner) -> None:
    held = owner._worker_recovery["held"]
    fades = _record_fades(rig, owner)
    assert owner.set_park_reason(PARK_REASON_PAUSED, False)
    _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "idle" and len(fades) > 3)
    handover = _handover(fades, held.state)
    assert owner._mode_transition_phase == "idle" and not owner._session_ended
    assert handover["monotone"] and handover["ends_shown"] and not handover["cuts"], handover["values"]
    assert handover["fading_out"] >= 2 and handover["held_in_fade_out"], handover["values"]


@pytest.mark.qt
@pytest.mark.parametrize("settings_too", (False, True))
def test_built_under_a_pause_it_shows_one_frame_then_freezes_on_one_session(qt_app, pcm, settings_too):
    """A monitor change while paused rebuilt the card empty until the resume; also the Settings exit under a pause."""
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"paused": True, "settings_session_paused": settings_too})
    try:
        assert owner._park_frame_owed and owner._worker is not None                    # it runs: nothing to freeze yet
        assert owner.park_reasons >= {PARK_REASON_PAUSED}
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        assert _paused_with_its_frame(owner)
        _assert_held_in_full(rig, owner)
        assert _sent(stand_in, "VIS_CONFIGURE") == 1 and _sent(stand_in, "VIS_STOP") == 1    # its one session
        if settings_too:
            assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False) is False       # still paused, still held
            assert _sent(stand_in, "VIS_CONFIGURE") == 1
        _resumes_from_the_held_frame(rig, owner)
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_in_process_built_under_a_pause_it_shows_one_frame_then_freezes(qt_app, pcm):
    from core.visualizer_engine.recorded_capture import PacedPcmSource

    rig = gate.OwnerRig("spectrum", worker=False, playing=True, cadence="thread", paced=PacedPcmSource(*pcm),
                        host_state={"paused": True})
    try:
        owner = rig.build()
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        assert _paused_with_its_frame(owner) and owner.controller.engine._ref_count == 0
        _assert_held_in_full(rig, owner)
        _resumes_from_the_held_frame(rig, owner)
    finally:
        rig.close()


@pytest.mark.qt
def test_a_resume_before_the_owed_frame_leaves_it_running_on_its_session(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"paused": True})
    try:
        link = owner._worker
        owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert owner.park_reasons == frozenset() and not owner._park_frame_owed and owner.is_unparked
        _pump(rig, 0.8)
        assert owner._worker is link and owner._mode_transition_phase == "idle" and len(rig.published) > 3
        assert _sent(stand_in, "VIS_CONFIGURE") == 1 and _sent(stand_in, "VIS_STOP") == 0
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_pause_during_the_first_appearance_freezes_it_in_full(qt_app, pcm, monkeypatch):
    """Frozen where it stood, a card caught fading in stayed faint for the whole pause."""
    monkeypatch.setattr(owner_module, "ACTIVATION_SCENE_FADE_DURATION_S", 0.8)
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 5.0, until=lambda: 0.05 < owner._activation_scene_fade() < 0.6 and len(rig.published) > 1)
        assert owner._activation_scene_fade() < 0.8
        owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner._park_frame_owed and not owner._session_ended
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        _assert_held_in_full(rig, owner)
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_the_displays_returning_under_a_pause_show_one_frame_then_freeze(qt_app, pcm):
    """Paused, dark, awake and still paused: the dark dropped the frame (A7-L3) and the card stayed empty."""
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 0.8)
        owner.set_park_reason(PARK_REASON_PAUSED, True)
        owner.set_display_power(False)
        assert owner._worker_recovery["held"] is None and not owner._park_frame_owed
        assert owner.set_display_power(True) is True                                   # renewed for the one frame
        assert owner._park_frame_owed and owner._worker is not None
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        assert _paused_with_its_frame(owner) and _sent(stand_in, "VIS_CONFIGURE") == 2
        _assert_held_in_full(rig, owner)
        _resumes_from_the_held_frame(rig, owner)
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_display_that_draws_nothing_keeps_no_paused_visualizer_running(qt_app, pcm, monkeypatch):
    """Its native route never reports a drawn frame (a window that is not rendered): the owed frame waited for ever."""
    from rendering.quick.visualizer.item import VisualizerRenderItem

    monkeypatch.setattr(VisualizerRenderItem, "renderer_prepared", lambda self, mode_id, activation_id: False)
    monkeypatch.setattr(VisualizerRenderItem, "renderer_reveals_on_drawn_frame", lambda self, mode_id: True)
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"paused": True})
    try:
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        assert _paused_with_its_frame(owner) and owner._worker is None and not owner.is_unparked
        assert _sent(stand_in, "VIS_STOP") == 1
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_the_displays_going_dark_before_the_owed_frame_end_it_holding_nothing(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"paused": True})
    try:
        owner.set_display_power(False)
        assert owner._session_ended and not owner._park_frame_owed and owner._worker is None
        assert owner._worker_recovery["held"] is None
        _pump(rig, 0.3)
        assert all(fade == 0.0 for _phase, fade in rig.phases) and len(rig.phases) <= 1   # at most the hiding itself
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
def test_a_pause_during_a_renewals_reveal_lets_it_finish_then_freezes_it(qt_app, pcm):
    stand_in, rig, owner = _stand_in_rig(pcm)
    try:
        _pump(rig, 0.8)
        owner.set_display_power(False)
        owner.set_display_power(True)
        _pump(rig, 5.0, until=lambda: owner._mode_transition_phase == "fading_in")
        assert owner._mode_transition_phase == "fading_in"
        owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner._park_frame_owed
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner))
        _assert_held_in_full(rig, owner)
    finally:
        rig.close()
        stand_in.close()


@pytest.mark.qt
@pytest.mark.parametrize("paused", (False, True))
def test_built_while_the_displays_are_off_it_opens_no_session_until_they_return(qt_app, pcm, paused):
    """Its helper was started and stopped for nothing (the park came after the configure)."""
    stand_in, rig, owner = _stand_in_rig(pcm, host_state={"display_power_on": False, "paused": paused})
    try:
        _pump(rig, 0.4)
        assert stand_in.sent == [] and owner._worker is None and owner._session_ended and rig.published == []
        # The card stands there already, empty and in its place: the wake put all of it up at once, a second late.
        root = owner.host.scene_controller.visualizer_surface.shell
        assert root is not None and root.property("presentationActive") is True
        assert root.property("cardShellEnabled") is True and float(root.property("sceneOpacity")) == pytest.approx(1.0)
        placed = root.property("drawnCardRect")
        fades = _record_fades(rig, owner)
        assert owner.set_display_power(True) is True
        assert _sent(stand_in, "VIS_CONFIGURE") == 1 and owner._worker is not None
        _pump(rig, 8.0, until=lambda: _paused_with_its_frame(owner) if paused
              else owner._mode_transition_phase == "idle" and len(fades) > 3)
        values = [fade for fade, _logical in fades]
        assert values[0] < 0.5 and values[-1] == pytest.approx(1.0), values            # revealed from hidden, in full
        assert root.property("drawnCardRect") == placed                                # and the card never moved
        if paused:
            _assert_held_in_full(rig, owner)
        else:
            assert not owner._session_ended and owner._worker is not None
    finally:
        rig.close()
        stand_in.close()
