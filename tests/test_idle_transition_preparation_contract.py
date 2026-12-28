"""The next transition's preparation while the displays are idle (``engine.transition_warmup``): one display and one step
at a time, no repaint asked for, and nothing left of it once a batch opens, the reservation changes or the manager ends."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.pause_owner import PauseState
from engine.transition_warmup import STEP_SPACING_MS
from rendering.quick.transitions.request_resolution import ResolvedQuickTransitionSpec
from tests._display_manager_doubles import bare_display_manager

pytestmark = pytest.mark.qt

ROOT = Path(__file__).resolve().parents[1]
ITEM = ROOT / 'rendering' / 'quick' / 'render' / 'background_item.py'
SPEC = ResolvedQuickTransitionSpec(transition_id='crossfade', requested_name='Crossfade', selected_from_random=False,
                                   duration_ms=1000, direction=None, parameters=())


def _harness():
    """A bare manager's real warm-up over two displays, prepared: its timer waits in ``deferred``."""
    requested, deferred, cancelled = [], [], []

    def unit(index):
        return SimpleNamespace(
            screen_index=index, transition_logical_size=lambda: (4.0, 4.0),
            schedule_transition_warm_step=lambda spec, reporter, ticket:
                (requested.append((index, spec, ticket)) or True),
            cancel_transition_warm_up=lambda: cancelled.append(index),
        )

    threads = SimpleNamespace(single_shot=lambda ms, fn, *args: (
        deferred.append((ms, lambda: fn(*args))) or SimpleNamespace(active=True, cancel=lambda: None)))
    manager = bare_display_manager(displays=[unit(0), unit(1)], _thread_manager=threads, _pause_state=PauseState())
    manager.startup_reveal.first_frames_shown = True
    manager.image_batch.resolve_spec = lambda selection, seed: SPEC
    manager.transition_warmup.prepare(None)
    return manager, requested, deferred, cancelled


def test_idle_gl_preparation_serializes_displays_and_steps(qt_app):
    manager, requested, deferred, _ = _harness()
    warmup = manager.transition_warmup
    assert [ms for ms, _ in deferred] == [STEP_SPACING_MS] and not requested
    for asked, done in (([0], False), ([0, 0], True), ([0, 0, 1], True)):
        deferred.pop(0)[1]()
        assert [index for index, _spec, _ticket in requested] == asked and not deferred
        warmup._step_finished(requested[-1][2], done)
    assert not deferred and warmup.seed is None


@pytest.mark.parametrize('change', ('busy', 'seed', 'displays', 'retirement'))
def test_a_batch_a_new_reservation_and_retirement_stop_the_waiting_step(qt_app, change):
    manager, requested, deferred, cancelled = _harness()
    if change == 'busy': manager.image_batch.is_open = True
    if change == 'seed': manager.image_batch.next_seed += 1
    if change == 'displays': manager.displays.pop()
    if change == 'retirement': manager._retired = True
    deferred.pop(0)[1]()
    assert not requested
    manager.transition_warmup.cancel()
    assert cancelled == [0, 1]


def test_retired_result_cannot_start_another_display(qt_app):
    manager, requested, deferred, _ = _harness()
    deferred.pop(0)[1]()
    manager.transition_warmup.cancel()
    manager.transition_warmup._step_finished(requested[-1][2], True)
    assert not deferred and len(requested) == 1


def test_a_step_that_ends_on_another_thread_reaches_the_gui_thread(qt_app):
    """``finished`` is queued to the warm-up's own thread, whoever emits it."""
    import threading

    manager, requested, deferred, _ = _harness()
    deferred.pop(0)[1]()
    worker = threading.Thread(target=manager.transition_warmup.finished.emit, args=(requested[-1][2], True))
    worker.start()
    worker.join()
    assert not deferred                         # never on the thread that emitted it
    qt_app.processEvents()
    assert len(deferred) == 1


def test_the_same_reservation_is_prepared_once_and_a_changed_one_again(qt_app):
    manager, _requested, deferred, _ = _harness()
    manager.transition_warmup.prepare(None)
    assert len(deferred) == 1
    manager.image_batch.resolve_spec = lambda selection, seed: SPEC.as_crossfade()
    manager.transition_warmup.prepare(None)
    assert len(deferred) == 2
    deferred.pop(0)[1]()                        # the first one's timer finds its number gone
    assert not _requested


def test_preparation_waits_for_a_frame_the_window_renders_anyway_through_the_one_window_edge():
    """The GUI warm unit asks for no frame: it rides the window's own ``afterRendering`` through ``_WindowEdge`` (the
    one queued, one-shot edge owner), and the item has no render-thread job, no ``beforeRendering`` and no repaint."""
    source = ITEM.read_text(encoding='utf-8')
    assert '_WindowEdge("afterRendering", self._run_gui_warm)' in source
    assert 'beforeRendering' not in source and 'scheduleRenderJob' not in source
    assert '_FrameEdgeReceiver' not in source
    method = source.split('def schedule_warm_step(', 1)[1].split('def _cancel_warm_up(', 1)[0]
    assert '.update(' not in method


def test_cancel_releases_existing_delayed_one_shot(qt_app):
    manager, requested, deferred, _ = _harness()
    released = []
    manager.transition_warmup.cancel()
    manager._thread_manager.single_shot = lambda ms, fn, *args: (
        deferred.append((ms, lambda: fn(*args))) or SimpleNamespace(active=True, cancel=lambda: released.append(True)))
    manager.transition_warmup.prepare(None)
    manager.transition_warmup.cancel()
    assert released == [True] and manager.transition_warmup._shot is None
    # A closure already delivered to an event queue still fails its fence.
    deferred.pop()[1]()
    assert not requested


def test_the_timer_belongs_to_the_managers_generation(qt_app):
    """R138 guard: no anonymous callback may escape the timer-generation registry."""
    from core.threading.manager import _callable_runtime_identity

    manager, _requested, _deferred, _ = _harness()
    manager._runtime_generation = 42
    owner, _name, _id, generation = _callable_runtime_identity(manager.transition_warmup._take_step)
    assert owner is manager.transition_warmup and generation == 42


def test_prefetch_stagger_continuation_is_generation_owned():
    """R136 deferred source batches must participate in ThreadManager retirement."""
    pipeline = (ROOT / 'engine' / 'image_pipeline.py').read_text(encoding='utf-8')
    method = pipeline.split('def _defer_next_source_batch(', 1)[1].split('\n    if max_concurrent is None:', 1)[0]
    assert '_run_if_current._srpss_runtime_generation = generation' in method
    assert 'scheduler.single_shot(int(delay_ms), _run_if_current)' in method
    assert 'threading.Timer(' not in method
