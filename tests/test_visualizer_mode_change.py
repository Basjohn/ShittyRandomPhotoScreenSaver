"""One request of another mode or preset, and everything that can meet it on its way.

Each test brings one thing to a request in each of its stages and asks for the same end: one picture fully shown, one
running session, no request left open, and the change told as done once or never. The REAL owner on the unshown rig of
``test_visualizer_pause_session_renewal``: on the engine's process behind the supervisor stand-in, and in this process;
recorded music, no device, no window.
"""
from __future__ import annotations

import pytest

from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_owner_engine_worker_liveness import _fail_session_behind_the_owners_back
from tests.test_visualizer_pause_session_renewal import (  # noqa: F401  (fixtures)
    _in_process_rig, _no_device_and_a_fresh_run, _sent, _stand_in_rig, pcm)
from tools.visualizer_replay import owner_worker_gate as gate
from widgets.spotify_visualizer import visualizer_park
from widgets.spotify_visualizer.visualizer_park import (
    PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, ParkState)

#: The stages of a request, as somebody who meets it finds it: the picture before fades out; the engine's process has the
#: change and has not answered; the new one is there, hidden while its renderer prepares; it fades in.
FADING_OUT, SENT, HIDDEN, FADING_IN = "fading_out", "sent", "hidden", "fading_in"
IN_PROCESS = (FADING_OUT, HIDDEN, FADING_IN)
ON_WORKER = (FADING_OUT, SENT, HIDDEN, FADING_IN)
PATHS = [pytest.param(True, id="engine-process"), pytest.param(False, id="in-process")]


def _phase(owner) -> str:
    return owner.mode_change.phase


def _unanswered(owner) -> bool:
    return owner.mode_change._is_sent


def _is_open(owner) -> bool:
    return owner.mode_change.is_requested


class _Run:
    """One owner shown in full, and the two things that hold a request in a stage: an engine's process too busy to take
    the change up (``busy``), and a renderer that is not ready (``preparing``)."""

    def __init__(self, pcm, worker: bool, mode: str) -> None:  # noqa: F811
        self.stand_in = None
        if worker:
            self.stand_in, self.rig, self.owner = _stand_in_rig(pcm, mode)
            self._hold_the_change()
        else:
            self.rig, self.owner = _in_process_rig(pcm, mode)
        self.busy, self._held = False, []
        self.preparing = False
        item = self.owner.host.visualizer_item
        item.renderer_reveals_on_drawn_frame = lambda _mode: True
        item.renderer_prepared = lambda _mode, _activation: not self.preparing
        item.renderer_preparation_running = lambda _mode, _activation: self.preparing
        self.done: list = []
        self.stages = ON_WORKER if worker else IN_PROCESS

    def _hold_the_change(self) -> None:
        from core.process.types import MessageType

        send = self.stand_in.send_message

        def sending(worker_type, msg_type, payload, correlation_id=None):
            if self.busy and msg_type == MessageType.VIS_SET_MODE:
                self._held.append(lambda: send(worker_type, msg_type, payload, correlation_id))
                return correlation_id
            return send(worker_type, msg_type, payload, correlation_id)

        self.stand_in.send_message = sending

    def ask(self, target: str) -> bool:
        owner = self.owner
        ask = owner.mode_change.request_preset if target == owner.controller.mode_id else owner.mode_change.request_mode
        return ask(target, **gate.activation_inputs(self.rig.widgets, target), on_complete=self.done.append)

    def ask_and_stop_in(self, stage: str, target: str) -> None:
        self.done.clear()
        self.busy, self.preparing = stage == SENT, stage == HIDDEN
        assert self.ask(target)
        owner = self.owner
        reached = {FADING_OUT: lambda: _phase(owner) == "fading_out",
                   SENT: lambda: _unanswered(owner),
                   HIDDEN: lambda: _phase(owner) == "waiting_target" and not _unanswered(owner),
                   FADING_IN: lambda: _phase(owner) == "fading_in"}[stage]
        _pump(self.rig, 10.0, until=reached)
        assert reached() and _is_open(owner) and self.done == [], stage

    def let_go(self) -> None:
        """The engine's process takes the change up, and the renderer is ready."""
        self.busy = self.preparing = False
        held, self._held = self._held, []
        for answer in held:
            answer()

    def shown(self, mode: str) -> None:
        """Pump until the picture stands, and hold it to one picture, one session and no request."""
        owner = self.owner
        _pump(self.rig, 15.0, until=lambda: self.rig.published and _phase(owner) == "idle"
              and not owner._owes_paused_frame())
        fades = owner.presentation_fades()
        assert _phase(owner) == "idle" and fades == {"scene_fade": 1.0, "content_fade": 1.0, "resume_mix": 1.0}
        assert not _is_open(owner) and not _unanswered(owner)
        assert owner.controller.mode_id == mode == owner.render_identity.mode_id
        assert self.rig.published[-1].mode_id == mode and owner.park_state is ParkState.RUNNING
        if self.stand_in is not None:
            assert owner._worker is not None and self.stand_in.worker._session is not None
        else:
            assert owner.controller.logical_runtime.is_running()

    def close(self) -> None:
        self.rig.close()
        if self.stand_in is not None:
            self.stand_in.close()


@pytest.fixture
def run(pcm):  # noqa: F811
    from widgets.spotify_visualizer import engine_worker_link

    built = []

    def build(worker: bool, mode: str = "spectrum") -> _Run:
        built.append(_Run(pcm, worker, mode))
        built[-1].shown(mode)
        return built[-1]

    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):    # every renewed session's too
        yield build
    for one in reversed(built):
        one.close()


def _other(mode: str) -> str:
    return "oscilloscope" if mode == "spectrum" else "spectrum"


@pytest.mark.qt
@pytest.mark.parametrize("worker", PATHS)
def test_a_second_click_never_overtakes_the_first(qt_app, run, worker):
    """Another mode, the same mode again or a preset: refused while one is on its way, and that one goes on. Once the
    picture stands the same click is taken (the control: each round of the loop begins with one)."""
    here = run(worker)
    for stage in here.stages:
        before, target = here.owner.controller.mode_id, _other(here.owner.controller.mode_id)
        here.ask_and_stop_in(stage, target)
        assert not any(here.ask(mode) for mode in (target, before, "bubble")), stage
        here.let_go()
        here.shown(target)
        assert here.done == [target], stage


@pytest.mark.qt
@pytest.mark.parametrize("worker", PATHS)
def test_a_pause_drops_what_has_not_begun_and_lets_the_rest_be_shown_first(qt_app, run, worker):
    here = run(worker)
    for stage in here.stages:
        before, target = here.owner.controller.mode_id, _other(here.owner.controller.mode_id)
        here.ask_and_stop_in(stage, target)
        here.owner.set_park_reason(PARK_REASON_PAUSED, True)
        here.let_go()
        _pump(here.rig, 15.0, until=lambda: here.owner.park_state is ParkState.ENDED)
        assert here.owner.park_state is ParkState.ENDED and not _is_open(here.owner), stage
        left = [] if stage == FADING_OUT else [target]
        assert here.done == left, stage
        here.owner.set_park_reason(PARK_REASON_PAUSED, False)
        here.shown(target if left else before)
        assert here.done == left, stage


@pytest.mark.qt
@pytest.mark.parametrize("worker", PATHS)
def test_dark_displays_drop_what_the_engine_has_not_taken_and_carry_the_rest(qt_app, run, worker):
    here = run(worker)
    for stage in here.stages:
        before, target = here.owner.controller.mode_id, _other(here.owner.controller.mode_id)
        here.ask_and_stop_in(stage, target)
        here.owner.set_display_power(False)
        here.let_go()
        _pump(here.rig, 0.1)
        carried = stage in (HIDDEN, FADING_IN)
        assert here.done == [] and _is_open(here.owner) is carried, stage
        here.owner.set_display_power(True)
        here.shown(target if carried else before)
        assert here.done == ([target] if carried else []), stage


@pytest.mark.qt
def test_a_session_lost_on_the_way_costs_only_what_it_had_not_taken(qt_app, run, monkeypatch):
    from widgets.spotify_visualizer import engine_worker_link

    monkeypatch.setattr(engine_worker_link, "MAX_RECOVERIES_PER_RUN", len(ON_WORKER))
    here = run(True)
    for stage in here.stages:
        before, target = here.owner.controller.mode_id, _other(here.owner.controller.mode_id)
        here.ask_and_stop_in(stage, target)
        opened = _sent(here.stand_in, "VIS_CONFIGURE")
        _fail_session_behind_the_owners_back(here.stand_in)
        _pump(here.rig, 10.0, until=lambda: _sent(here.stand_in, "VIS_CONFIGURE") > opened)
        here._held.clear()                            # what the lost process was sent goes with it
        here.let_go()
        carried = stage in (HIDDEN, FADING_IN)
        here.shown(target if carried else before)
        assert here.done == ([target] if carried else []), stage
        assert _sent(here.stand_in, "VIS_CONFIGURE") == opened + 1, stage


@pytest.mark.qt
@pytest.mark.parametrize("worker", PATHS)
def test_the_full_display_and_a_change_end_in_one_picture(qt_app, run, worker):
    here = run(worker)
    wide = False
    for stage in here.stages:
        target, wide = _other(here.owner.controller.mode_id), not wide
        here.ask_and_stop_in(stage, target)
        arrived = []
        assert here.owner.full_display.set_expanded_display(wide, animate=True, on_complete=lambda: arrived.append(1))
        here.let_go()
        _pump(here.rig, 10.0, until=lambda: bool(arrived) and bool(here.done))
        assert arrived == [1] and here.done == [target], stage
        here.shown(target)
        assert here.owner.full_display.drawn is wide and not here.owner.full_display.fading, stage


@pytest.mark.qt
@pytest.mark.parametrize("stage", ON_WORKER)
def test_settings_opened_on_the_way_and_closed_again_leave_nothing_of_the_request(qt_app, run, stage):
    """The close builds the Visualizer anew from what is stored, so the one that was asked ends with its request open."""
    here = run(True)
    here.ask_and_stop_in(stage, "oscilloscope")
    owner = here.owner
    owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    here.let_go()
    _pump(here.rig, 0.1)
    assert owner.park_state is ParkState.WARM and here.done == []     # nothing is completed behind an open Settings
    assert owner.retire()
    _pump(here.rig, 0.1)
    assert here.done == [] and not _is_open(owner)


@pytest.mark.qt
def test_a_request_of_a_resting_visualizer_waits_through_a_pause(qt_app, run, monkeypatch):
    """Asked while it stood still because nothing plays, and paused before its session was back: it is neither lost nor
    made twice, and is shown once when the pause ends."""
    monkeypatch.setattr(visualizer_park, "NOTHING_PLAYS_HOLD_MS", 50)
    here = run(True)
    owner = here.owner
    owner.pause_when_nothing_plays(True)
    owner.set_playing(False)
    _pump(here.rig, 10.0, until=lambda: owner.park_state is ParkState.ENDED)
    assert here.ask("oscilloscope") and not here.ask("bubble")
    owner.set_park_reason(PARK_REASON_PAUSED, True)
    _pump(here.rig, 0.3)
    assert owner.park_state is ParkState.ENDED and here.done == [] and _is_open(owner)
    owner.set_playing(True)
    owner.set_park_reason(PARK_REASON_PAUSED, False)
    here.shown("oscilloscope")
    assert here.done == ["oscilloscope"]


@pytest.mark.qt
def test_a_slow_engine_never_brings_the_old_picture_back(qt_app, run):
    """Paused on Spectrum, whose resting picture needs no sound. While the engine had not answered, a frame of the OLD
    mode counted as the new one's resting picture: it faded in again and was told, and stored, as the change that was
    asked for."""
    here = run(True)
    here.owner.set_playing(False)
    here.ask_and_stop_in(SENT, "oscilloscope")
    seen = len(here.rig.published)
    _pump(here.rig, 0.6)                                                # twice as long as a fade
    assert len(here.rig.published) > seen                               # the old session went on meanwhile
    assert _phase(here.owner) == "waiting_target" and here.owner.presentation_fades()["content_fade"] == 0.0
    assert here.done == []
    here.let_go()
    here.shown("oscilloscope")
    assert here.done == ["oscilloscope"]


@pytest.mark.qt
@pytest.mark.parametrize("stage, kept", [(FADING_OUT, False), (SENT, False), (HIDDEN, True)])
def test_what_was_prepared_goes_with_the_request_it_was_for(qt_app, run, monkeypatch, stage, kept):
    from rendering.quick.visualizer import native_route

    released: list = []
    monkeypatch.setattr(native_route, "prepare_mode", lambda *_args: True)
    monkeypatch.setattr(native_route, "release_preparations", lambda: released.append(1))
    here = run(True)
    here.ask_and_stop_in(stage, "oscilloscope")
    released.clear()
    here.owner.set_display_power(False)
    assert bool(released) is not kept                                   # a carried request still needs it


@pytest.mark.qt
@pytest.mark.parametrize("end", ("shown", "carried", "retired"))
def test_a_finished_change_leaves_no_deadline(qt_app, run, monkeypatch, end):
    """Spec, AC-10: cancel, never only fence. The deadline of a change that was over stayed for the rest of its six
    seconds."""
    from core.threading.manager import ThreadManager
    from widgets.spotify_visualizer.visualizer_mode_change import VisualizerModeChange

    armed: list = []
    single_shot = ThreadManager.single_shot

    def counting(delay_ms, func, *args, **kwargs):
        handle = single_shot(delay_ms, func, *args, **kwargs)
        if getattr(func, "__func__", None) is VisualizerModeChange._on_deadline:
            armed.append(handle)
        return handle

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(counting))
    here = run(True)
    here.ask_and_stop_in(HIDDEN, "oscilloscope")
    assert len(armed) == 1 and armed[0].active                          # while it is under way there is one
    if end == "shown":
        here.let_go()
        here.shown("oscilloscope")
    elif end == "carried":
        here.owner.set_display_power(False)                             # the renewal has a deadline of its own
    else:
        assert here.owner.retire()
    assert not armed[0].active
