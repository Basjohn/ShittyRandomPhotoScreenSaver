"""Expanded Visualizer: the covered display's wallpaper changes by a Crossfade (plan 01 E0, option C;
``Docs/Future_Work/Expanded_Visualizer/02_E0_Covered_Display_Admission.md``).

The display under the Expanded Visualizer stays an ordinary destination of every image batch: the same rotation edge,
queue, decode, stagger and batch accounting, and the batch spec's own duration. Only its effect differs: a Crossfade
instead of the authored one. Other displays keep the authored effect. A real ``DisplayManager`` over hidden display
units (no window); the real image pipeline over a stand-in owner for the destination test.

No authored value is a golden here: every duration is compared with the same batch's uncovered run.
"""
from __future__ import annotations

import types
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage

import engine.image_pipeline as pipeline
from engine.display_manager import DisplayManager
from engine.pause_owner import PauseState
from rendering.display_modes import DisplayMode
from rendering.quick.display_image_route import presentation_image_from_processed_qimage
from rendering.quick.display_processing import DisplayProcessingDescriptor
from rendering.quick.transitions.request_resolution import IMPOSED_CROSSFADE_FRAME_STEP, RandomTransitionSelection
from rendering.transition_registry import get_transition_descriptor
from tests._display_manager_doubles import display_runtime_double, display_unit_double, quick_display_identity

pytestmark = pytest.mark.qt

_EFFECT = "glass_shatter"          # seeded, with run geometry and parameters: everything a Crossfade drops
_SIZE = (2560, 1440)


def _image(name: str):
    image = QImage(8, 8, QImage.Format.Format_ARGB32)
    image.fill(QColor("#334455"))
    return presentation_image_from_processed_qimage(image, image_path=name)


class _Settings:
    def __init__(self) -> None:
        self.name = get_transition_descriptor(_EFFECT).setting_name

    def get(self, key, default=None):
        if key == "transitions":
            return {"type": "Crossfade", "random_always": True, "pool": {self.name: True},
                    "activation": {self.name: True}}
        return True if key == "display.hw_accel" else default

    def get_bool(self, key, default=False):
        return bool(self.get(key, default))


class _Host:
    """A real DisplayManager over hidden display units; COMPUTE and the warm spacing are recorded, not run."""

    def __init__(self, keys=("monitor-a", "monitor-b")) -> None:
        self.submitted, self.deferred, self.warmed, self.started = [], [], [], []
        host = self

        class _Threads:
            def submit_compute_task(self, func, *args, **kwargs):
                host.submitted.append((func, args))
                return "task"

            def single_shot(self, delay, callback, *args):
                host.deferred.append(lambda: callback(*args))
                return SimpleNamespace(active=True)

        self.source = _image("source")
        self.units = [self._unit(index, key) for index, key in enumerate(keys)]
        self.manager = DisplayManager(settings_manager=_Settings(), thread_manager=_Threads(), runtime_generation=1130)
        self.manager.displays = list(self.units)
        self.manager._authoritative_first_frame_emitted = True
        self.selection = RandomTransitionSelection(get_transition_descriptor(_EFFECT).setting_name)
        self.manager.set_random_transition_selection(self.selection)
        self.cover(None)

    def _unit(self, index: int, key: str):
        width, height = _SIZE
        identity = quick_display_identity(index, key, (index * width, 0, width, height))
        return display_unit_double(
            display_runtime_double(display_identity=identity),
            screen_index=index,
            current_image=lambda: self.source,
            present_captured_image=lambda image: None,
            start_transition=lambda request: self.started.append((index, request)),
            has_running_transition=lambda: False,
            transition_logical_size=lambda: (float(width), float(height)),
            schedule_transition_warm_step=lambda spec, reporter, ticket:
                (self.warmed.append((index, spec.transition_id, dict(spec.parameters), ticket)) or True),
            cancel_transition_warm_up=lambda: None,
        )

    def cover(self, screen_index: int | None) -> None:
        """The takeover coordinator's committed cover (``covered_unit``), as M3's cover edges set it."""
        unit = None if screen_index is None else SimpleNamespace(screen_index=screen_index)
        self.manager._expanded_display_coordinator = SimpleNamespace(covered_unit=unit)

    def open(self, seed: int) -> None:
        self.manager._next_batch_seed = seed
        self.started.clear()
        self.manager._begin_quick_transition_batch({unit.screen_index for unit in self.units})

    def present(self) -> dict[int, object]:
        for unit in self.units:
            self.manager._present_quick_captured_image(unit, _image(f"new-{unit.screen_index}"), "new")
        requests = dict(self.started)
        self.manager._quick_transition_paths.clear()
        self.manager._transition_work_pending = False
        self.manager._reset_quick_transition_batch()
        return requests

    def batch(self, seed: int, *, covered: int | None) -> dict[int, object]:
        self.cover(covered)
        self.open(seed)
        return self.present()

    def close(self) -> None:
        self.manager._cancel_idle_transition_warmup()
        self.manager.displays = []


@pytest.fixture
def host_for(qt_app):
    hosts = []

    def make(keys=("monitor-a", "monitor-b")) -> _Host:
        hosts.append(_Host(keys))
        return hosts[-1]

    yield make
    for host in hosts:
        host.close()


def test_the_covered_display_crossfades_with_the_batchs_own_timing_and_the_other_keeps_the_effect(host_for):
    host = host_for()
    for seed in (3, 41, 2**63 + 5):
        control = host.batch(seed, covered=None)
        covered = host.batch(seed, covered=1)
        # The uncovered display: exactly the run it has without a cover (authored effect, its own seeds).
        assert covered[0] == control[0] and covered[0].transition_id == _EFFECT
        # The covered display: a Crossfade, no direction or effect parameters, and the same request path's
        # timing, record and images as its uncovered run (the batch's duration, its stagger included).
        run, plain = covered[1], control[1]
        assert plain.transition_id == _EFFECT and plain.parameters
        assert run.transition_id == "crossfade" and run.direction is None and run.parameters == ()
        assert (run.frame_step, plain.frame_step) == (IMPOSED_CROSSFADE_FRAME_STEP, 0.0)   # a frame per half level
        assert run.duration_ms == plain.duration_ms
        assert (run.requested_name, run.selected_from_random, run.runtime_generation) == (
            plain.requested_name, plain.selected_from_random, plain.runtime_generation)
        assert run.source_image is plain.source_image


def test_a_single_covered_display_still_changes_its_wallpaper_by_crossfade(host_for):
    host = host_for(keys=("monitor-a",))
    control = host.batch(7, covered=None)[0]
    run = host.batch(7, covered=0)[0]
    assert (run.transition_id, run.duration_ms) == ("crossfade", control.duration_ms)
    assert control.transition_id == _EFFECT


def test_negative_control_without_a_cover_no_display_crossfades(host_for):
    host = host_for()
    requests = host.batch(11, covered=None)
    assert {request.transition_id for request in requests.values()} == {_EFFECT}
    assert host.manager.crossfade_screens() == frozenset()


def test_negative_control_a_cover_on_an_unselected_display_changes_nothing(host_for):
    host = host_for()
    requests = host.batch(13, covered=5)
    assert {request.transition_id for request in requests.values()} == {_EFFECT}


def test_coverage_is_read_once_as_the_batch_opens(host_for):
    host = host_for()
    control = host.batch(17, covered=None)
    # Covered after the batch opened: the authored run (it runs under the card and finishes intact).
    host.cover(None)
    host.open(17)
    host.cover(1)
    assert host.present()[1] == control[1]
    # Covered as it opened, uncovered before the run starts: still the batch's Crossfade.
    host.cover(1)
    host.open(17)
    host.cover(None)
    assert host.present()[1].transition_id == "crossfade"


def test_idle_preparation_warms_the_crossfade_on_the_covered_display_and_builds_no_geometry_for_it(host_for):
    host = host_for()
    host.cover(0)                               # the first display: the one the idle edge itself prepares
    manager = host.manager
    manager.prepare_next_transition(host.selection)
    assert host.submitted == []                 # no run geometry for a Crossfade
    while host.deferred:
        host.deferred.pop(0)()
        _index, _tid, _params, ticket = host.warmed[-1]
        manager._on_idle_warm_step_finished(ticket, True)
    warmed = {index: (tid, params) for index, tid, params, _ticket in host.warmed}
    assert warmed[0] == ("crossfade", {})
    assert warmed[1][0] == _EFFECT and warmed[1][1]
    # The uncovered display's own geometry set is still built when the chain reaches it.
    assert [len(args[1]) for _func, args in host.submitted] == [1]


def test_negative_control_idle_preparation_without_a_cover_warms_the_effect_everywhere(host_for):
    host = host_for()
    manager = host.manager
    manager.prepare_next_transition(host.selection)
    while host.deferred:
        host.deferred.pop(0)()
        manager._on_idle_warm_step_finished(host.warmed[-1][3], True)
    assert {tid for _index, tid, _params, _ticket in host.warmed} == {_EFFECT}
    assert [len(args[1]) for _func, args in host.submitted] == [1, 1]


# --- the image pipeline: the covered display is an ordinary destination -------------------------------------------

_BOUND = (
    "_selected_destination_screen_indices", "_reset_quick_transition_batch", "_begin_quick_transition_batch",
    "_finish_quick_transition_batch_if_complete", "set_transition_work_pending", "crossfade_screens",
)


def _manager(screens=(0, 1), *, current=None, covered=None):
    """The real batch methods on a stand-in owner; publication installs the image and closes like a finalization."""
    idle, presented = [], []
    manager = SimpleNamespace(
        displays=[SimpleNamespace(screen_index=screen) for screen in screens],
        current_images=dict(current or {}),
        _transition_work_pending=False, _quick_transition_batch_spec=None, _quick_transition_spec_resolved=False,
        _quick_transition_batch_seed=None, _quick_batch_crossfade_screens=frozenset(), _pause_state=PauseState(),
        _quick_transition_paths={}, _quick_batch_expected_screens=set(), _quick_batch_published_screens=set(),
        _expanded_display_coordinator=SimpleNamespace(
            covered_unit=None if covered is None else SimpleNamespace(screen_index=covered)),
        _cancel_idle_transition_warmup=lambda: None, has_running_transition=lambda: False,
        transition_batch_idle=SimpleNamespace(emit=lambda: idle.append(True)),
        idle=idle, presented=presented,
    )
    for name in _BOUND:
        setattr(manager, name, types.MethodType(getattr(DisplayManager, name), manager))
    manager.has_transition_work_pending = lambda: manager._transition_work_pending
    manager.has_presented_image = lambda: bool(manager.current_images)

    def present(screen_index, image, path):
        presented.append(screen_index)
        manager._quick_batch_published_screens.add(screen_index)
        manager.current_images[screen_index] = path
        manager._finish_quick_transition_batch_if_complete()
        return "transition_started"

    manager.present_processed_presentation_image = present
    manager.snapshot_processing_descriptors = lambda: tuple(
        DisplayProcessingDescriptor(screen_index=screen, target_size=QSize(4, 4), logical_size=QSize(4, 4),
                                    display_mode=DisplayMode.FILL, device_pixel_ratio=1.0)
        for screen in screens)
    return manager


def _meta(name):
    return SimpleNamespace(local_path=f"C:\\wall\\{name}.jpg", url=None, name=name)


def _engine(manager, *, same_image, queue):
    class _Threads:
        def __init__(self):
            self.tasks = []

        def submit_compute_task(self, task, *, callback, category):
            self.tasks.append((task, callback))

        def run_on_ui_thread(self, callback):
            callback()

        def single_shot(self, _delay_ms, callback, *args):    # the per-display stagger, run at once
            callback(*args)

    pulled = []

    def next_meta():
        meta = queue.pop(0) if queue else None
        pulled.append(meta)
        return meta

    return SimpleNamespace(
        thread_manager=_Threads(), display_manager=manager,
        settings_manager=SimpleNamespace(get_bool=lambda key: same_image if key == "display.same_image_all_monitors"
                                         else False),
        image_queue=SimpleNamespace(next=next_meta), pulled=pulled,
        _process_supervisor=SimpleNamespace(is_running=lambda _worker: True),
        _runtime_generation=1, _shutting_down=False, _loading_in_progress=True,
        _display_image_history=[], image_changed=SimpleNamespace(emit=lambda _path: None),
    )


@pytest.fixture
def worker(monkeypatch):
    """The worker's processing, recorded: which targets it was handed and with which metas."""
    seen = []

    def per_display(engine, display, index, meta, *_args, **_kwargs):
        seen.append((int(display.screen_index), meta.name))
        return SimpleNamespace(presentation_image=_image(meta.name), path=meta.local_path), meta

    def same(engine, displays, meta, *_args, **_kwargs):
        seen.extend((int(display.screen_index), meta.name) for display in displays)
        return ({index: SimpleNamespace(presentation_image=_image(meta.name), path=meta.local_path)
                 for index, _display in enumerate(displays)}, meta)

    monkeypatch.setattr(pipeline, "_process_display_with_replacements", per_display)
    monkeypatch.setattr(pipeline, "_process_same_image_with_replacements", same)
    monkeypatch.setattr(pipeline, "_get_display_quality_settings", lambda _engine: ("lanczos", False))
    monkeypatch.setattr(pipeline, "schedule_prefetch", lambda _engine: None)
    monkeypatch.setattr(pipeline, "image_processing_authority_available", lambda _engine: True)
    return seen


@pytest.mark.parametrize("covered", (1, None), ids=("covered", "negative_control_uncovered"))
@pytest.mark.parametrize("same_image", (False, True))
def test_the_covered_display_is_an_ordinary_destination_of_the_batch(worker, same_image, covered):
    manager = _manager(current={0: "a", 1: "b"}, covered=covered)
    engine = _engine(manager, same_image=same_image, queue=[_meta("next1")])
    engine._display_image_history.append([_meta("a"), _meta("b")])
    manager.set_transition_work_pending(True)        # the engine's claim (``_try_begin_image_change_work``)
    assert manager._quick_batch_expected_screens == {0, 1}
    assert manager._quick_batch_crossfade_screens == (frozenset() if covered is None else {covered})
    assert pipeline.load_and_display_image_async(engine, _meta("next0")) is True
    (task, callback), = engine.thread_manager.tasks
    callback(SimpleNamespace(success=True, result=task()))
    # Same work, queue, publication and history whether or not a display is covered.
    assert {screen for screen, _ in worker} == {0, 1}
    assert len(engine.pulled) == (0 if same_image else 1)
    assert sorted(manager.presented) == [0, 1] and manager.current_images[1] != "b"
    assert manager.idle == [True] and not manager._transition_work_pending
    assert len(engine._display_image_history[-1]) == 2 and engine._display_image_history[-1][1].name != "b"


# --- paused (Pause_Controls_and_Hidden_Work.md decision 3): every display crossfades, the batch's own timing --------

def test_while_paused_every_display_crossfades_with_the_batchs_own_timing(host_for):
    """The negative control is the unpaused batch of the same seed (``control``): the authored effect everywhere."""
    host = host_for()
    for seed in (5, 2**63 + 9):
        control = host.batch(seed, covered=None)
        host.manager._pause_state = PauseState(reasons=frozenset({"user"}))
        try:
            paused = host.batch(seed, covered=None)
        finally:
            host.manager._pause_state = PauseState()
        assert {request.transition_id for request in control.values()} == {_EFFECT}
        for screen, run in paused.items():
            assert run.transition_id == "crossfade" and run.parameters == ()
            assert run.frame_step == IMPOSED_CROSSFADE_FRAME_STEP and control[screen].frame_step == 0.0
            assert run.duration_ms == control[screen].duration_ms
    assert host.manager.crossfade_screens() == frozenset()


def test_the_pause_is_read_once_as_the_batch_opens(host_for):
    host = host_for()
    control = host.batch(19, covered=None)
    host.open(19)
    host.manager._pause_state = PauseState(reasons=frozenset({"settings_session"}))    # paused after the batch opened
    try:
        assert host.present() == control
    finally:
        host.manager._pause_state = PauseState()
