"""Phase C2 gates for Quick transition lifecycle and completion fencing."""

from __future__ import annotations

from pathlib import Path

import pytest

from rendering.quick.image_state import PresentationImage
from rendering.quick.transitions import (
    QuickTransitionController,
    TransitionOutcome,
    TransitionRequest,
)


ROOT = Path(__file__).resolve().parents[1]


class _Signal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback

    def emit(self) -> None:
        assert self.callback is not None
        self.callback()


class _Timer:
    def __init__(self) -> None:
        self.timeout = _Signal()
        self.single_shot = False
        self.timer_type = None
        self.started_delays: list[int] = []
        self.stop_count = 0

    def setSingleShot(self, value: bool) -> None:
        self.single_shot = bool(value)

    def setTimerType(self, timer_type) -> None:
        self.timer_type = timer_type

    def start(self, delay_ms: int) -> None:
        self.started_delays.append(int(delay_ms))

    def stop(self) -> None:
        self.stop_count += 1

    def fire(self) -> None:
        self.timeout.emit()


class _Pacer:
    def __init__(self) -> None:
        self.transition_demands: list[bool] = []

    def set_transition_active(self, active: bool) -> None:
        self.transition_demands.append(bool(active))


class _Clock:
    def __init__(self, now_ns: int = 1_000_000_000) -> None:
        self.now_ns = int(now_ns)

    def __call__(self) -> int:
        return self.now_ns


def _image(identity: str) -> PresentationImage:
    return PresentationImage(
        identity=identity,
        source_path="synthetic",
        logical_size=(1, 1),
        device_pixel_ratio=1,
        pixel_size=(1, 1),
        row_stride=4,
        rgba8=b"\x00\x00\x00\xff",
    )


def _request(*, generation: int = 7, duration_ms: int = 100) -> TransitionRequest:
    return TransitionRequest(
        runtime_generation=generation,
        transition_id="crossfade",
        requested_name="Crossfade",
        selected_from_random=False,
        duration_ms=duration_ms,
        direction=None,
        parameters={},
        source_image=_image("old"),
        destination_image=_image("new"),
    )


def _controller(qt_app):
    timer = _Timer()
    pacer = _Pacer()
    clock = _Clock()
    controller = QuickTransitionController(
        runtime_generation=7,
        frame_pacer=pacer,  # type: ignore[arg-type]
        clock_ns=clock,
        timer=timer,  # type: ignore[arg-type]
    )
    return controller, timer, pacer, clock


def test_deadline_completion_is_timer_owned_and_exactly_once(qt_app):
    controller, timer, pacer, clock = _controller(qt_app)
    completions = []
    run = controller.start(_request(), on_finalized=completions.append)

    assert controller.is_active is True
    assert pacer.transition_demands == [True]
    assert timer.single_shot is True
    assert timer.started_delays == [100]

    clock.now_ns += 40_000_000
    timer.fire()
    assert controller.is_active is True
    assert timer.started_delays[-1] == 60
    assert completions == []

    clock.now_ns = run.end_ns
    timer.fire()
    timer.fire()
    assert controller.is_active is False
    assert pacer.transition_demands == [True, False]
    assert len(completions) == 1
    assert completions[0].outcome is TransitionOutcome.COMPLETED
    assert completions[0].destination_image_identity == "new"
    assert controller.describe()["completion_count"] == 1


def test_cancel_snaps_destination_once_and_stale_completion_is_rejected(qt_app):
    controller, _timer, pacer, clock = _controller(qt_app)
    completions = []
    run = controller.start(_request(), on_finalized=completions.append)

    clock.now_ns += 25_000_000
    assert controller.cancel_current(reason="image-replaced") is True
    assert controller.cancel_current(reason="duplicate") is False
    assert controller.finish_if_current(
        run_id=run.run_id,
        runtime_generation=run.request.runtime_generation,
        now_ns=run.end_ns,
    ) is False

    assert len(completions) == 1
    assert completions[0].outcome is TransitionOutcome.CANCELLED_TO_DESTINATION
    assert completions[0].reason == "image-replaced"
    assert completions[0].destination_image_identity == "new"
    assert pacer.transition_demands == [True, False]


def test_runs_require_explicit_interruption_and_are_generation_fenced(qt_app):
    controller, _timer, _pacer, _clock = _controller(qt_app)
    first = controller.start(_request())

    with pytest.raises(RuntimeError, match="already active"):
        controller.start(_request())
    assert controller.finish_if_current(
        run_id=first.run_id,
        runtime_generation=99,
        now_ns=first.end_ns,
    ) is False

    assert controller.cancel_current(reason="explicit-replacement") is True
    second = controller.start(_request())
    assert second.run_id == first.run_id + 1
    assert controller.finish_if_current(
        run_id=first.run_id,
        runtime_generation=7,
        now_ns=first.end_ns,
    ) is False

    # The cancellation must execute and be asserted on its own so a premature
    # exception cannot let the generation-fence check falsely pass. Only the
    # generation-mismatched start is expected to raise.
    assert controller.cancel_current(reason="test-cleanup") is True
    assert controller.is_active is False
    with pytest.raises(ValueError, match="generation"):
        controller.start(_request(generation=8))
    assert controller.is_active is False


def test_close_silently_abandons_active_run_and_closes_admission(qt_app):
    controller, _timer, pacer, _clock = _controller(qt_app)
    completions = []
    run_changes = []
    controller.run_changed.connect(run_changes.append)
    run = controller.start(_request(), on_finalized=completions.append)

    controller.close()
    controller.close()

    # Runtime retirement is not a live interruption. It must not publish the
    # destination or dispatch completion callbacks into a dying display scene.
    assert completions == []
    assert run_changes == [run, None]
    assert pacer.transition_demands == [True, False]
    state = controller.describe()
    assert state["closed"] is True
    assert state["active"] is False
    assert state["completion_count"] == 0
    assert state["last_completion"] is None
    with pytest.raises(RuntimeError, match="closed"):
        controller.start(_request())


def test_quick_transition_lifecycle_has_no_widget_compositor_or_paint_ack_dependency():
    paths = [
        ROOT / "rendering" / "quick" / "transitions" / "state.py",
        ROOT / "rendering" / "quick" / "transitions" / "controller.py",
    ]
    source = "\n".join(path.read_text(encoding="utf-8") for path in paths)

    for forbidden in (
        "QWidget",
        "QPixmap",
        "DisplayWidget",
        "GLCompositorWidget",
        "_gl_compositor",
        "frameSwapped",
        "afterRendering",
        "afterFrameEnd",
    ):
        assert forbidden not in source
    assert "time.monotonic_ns" in source
    assert "QTimer" in source


def test_runtime_owns_transition_lifecycle_without_renderer_dispatch():
    runtime_source = (
        ROOT / "rendering" / "quick" / "runtime.py"
    ).read_text(encoding="utf-8")
    scene_source = (
        ROOT / "rendering" / "quick" / "scene_controller.py"
    ).read_text(encoding="utf-8")
    node_source = (
        ROOT / "rendering" / "quick" / "render" / "native_background.py"
    ).read_text(encoding="utf-8")

    assert "QuickTransitionController(" in runtime_source
    assert "run_changed.connect(self._scene.set_transition_run)" in runtime_source
    assert runtime_source.index("self.transition_controller.close()") < (
        runtime_source.index("self.frame_pacer.close()")
    )
    assert "scene.set_presentation_image(request.destination_image)" in runtime_source
    assert "run.sample(self._clock_ns()" in node_source
    assert "last_transition_run_id" in scene_source
    for source in (runtime_source, scene_source):
        assert "transition_id ==" not in source
        assert "transition_id in" not in source


def test_full_runtime_teardown_never_uses_live_clear_transition_contract():
    lifecycle_source = (ROOT / "engine" / "engine_lifecycle.py").read_text(encoding="utf-8")
    teardown_start = lifecycle_source.index("def teardown_display_runtime")
    teardown_source = lifecycle_source[teardown_start:]
    assert 'getattr(manager, "clear_all"' not in teardown_source
    assert 'getattr(manager, "quiesce_all"' in teardown_source

    manager_source = (ROOT / "engine" / "display_manager.py").read_text(encoding="utf-8")
    cleanup_start = manager_source.index("    def cleanup(self) -> None:")
    cleanup_end = manager_source.index("    def retire_runtime(self) -> None:", cleanup_start)
    cleanup_source = manager_source[cleanup_start:cleanup_end]
    assert "unit.clear()" not in cleanup_source
    assert "self._begin_quick_unit_retirement(unit)" in cleanup_source


# ------------------------------------------------------------------------------------ a run that waits for its first frame


def test_a_waiting_run_ends_its_whole_duration_after_its_first_frame(qt_app):
    controller, timer, _pacer, clock = _controller(qt_app)
    changes, completions = [], []
    controller.run_changed.connect(changes.append)
    started = clock.now_ns
    run = controller.start(_request(duration_ms=100), waiting=True, on_finalized=completions.append)
    assert run.waiting and controller.describe()["active_run_waiting"] is True
    clock.now_ns = started + 150_000_000                       # past the time it would have ended by the clock
    timer.fire()
    assert completions == [] and controller.active_run is run
    assert controller.begin_if_current(run_id=run.run_id, runtime_generation=7, first_frame_ns=started + 140_000_000)
    begun = controller.active_run
    assert not begun.waiting and changes == [run, begun] and controller.describe()["active_run_waiting"] is False
    clock.now_ns = started + 238_000_000
    timer.fire()
    assert completions == [] and controller.is_active          # 98 ms after its first frame
    clock.now_ns = started + 240_000_000
    timer.fire()
    assert [c.reason for c in completions] == ["deadline"] and not controller.is_active


def test_only_the_current_waiting_run_can_begin(qt_app):
    controller, _timer, _pacer, clock = _controller(qt_app)
    assert not controller.begin_if_current(run_id=1, runtime_generation=7, first_frame_ns=clock.now_ns)   # none runs
    run = controller.start(_request(), waiting=True)
    assert not controller.begin_if_current(run_id=run.run_id + 1, runtime_generation=7, first_frame_ns=clock.now_ns)
    assert not controller.begin_if_current(run_id=run.run_id, runtime_generation=8, first_frame_ns=clock.now_ns)
    assert controller.active_run is run
    assert controller.begin_if_current(run_id=run.run_id, runtime_generation=7, first_frame_ns=clock.now_ns)
    begun = controller.active_run
    assert not controller.begin_if_current(run_id=run.run_id, runtime_generation=7,
                                           first_frame_ns=clock.now_ns + 50_000_000)            # it moves once
    assert controller.active_run is begun
    controller.cancel_current(reason="test")
    clocked = controller.start(_request())                     # one that never waited keeps its clock
    assert not controller.begin_if_current(run_id=clocked.run_id, runtime_generation=7, first_frame_ns=clock.now_ns)


def test_a_run_whose_first_frame_never_comes_begins_by_the_clock_and_ends(qt_app):
    from rendering.quick.transitions import controller as module

    controller, timer, pacer, clock = _controller(qt_app)
    completions = []
    controller.start(_request(duration_ms=100), waiting=True, on_finalized=completions.append)
    clock.now_ns += module.FIRST_FRAME_LIMIT_MS * 1_000_000
    timer.fire()
    assert completions == [] and controller.active_run is not None and not controller.active_run.waiting
    clock.now_ns += 100_000_000
    timer.fire()
    assert len(completions) == 1 and not controller.is_active and pacer.transition_demands == [True, False]


def test_a_run_that_could_not_be_drawn_is_told_begun_to_whoever_started_it(qt_app):
    """Its layer fails as it is handed the run, so it begins while ``start`` still runs."""
    controller, _timer, _pacer, clock = _controller(qt_app)

    def undrawable(run) -> None:
        if run is not None and run.waiting:
            controller.begin_if_current(run_id=run.run_id, runtime_generation=7, first_frame_ns=clock.now_ns)

    controller.run_changed.connect(undrawable)
    told = []
    controller.run_started.connect(told.append)
    run = controller.start(_request(), waiting=True)
    assert not run.waiting and run is controller.active_run and told == [run]
