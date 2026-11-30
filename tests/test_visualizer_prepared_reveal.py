"""First use of a 3D Visualizer lands behind its reveal (H1).

A ``prepared_reveal`` renderer compiles and allocates on hidden frames (content fade 0), one unit
per frame at least ``PREPARE_SPACING_S`` apart, through the production render host on an
offscreen context (no window); its first visible frame then compiles and allocates nothing.
The owner keeps a waiting target hidden until the render thread reports the activation
prepared, and reveals anyway at the deadline so nothing can strand."""
from __future__ import annotations

from types import SimpleNamespace

import pytest


pytestmark = pytest.mark.qt


class _Item:
    def __init__(self) -> None:
        self.prepared = False
        self.progress = 0
        self.asked = []

    def renderer_prepared(self, mode, activation):
        self.asked.append((mode, activation))
        return self.prepared

    def renderer_preparation_progress(self, mode, activation):
        return self.progress if (mode, activation) == ("shockwave_grid", 7) else 0


def _owner(clock, item):
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    owner = QuickDisplayVisualizerOwner.__new__(QuickDisplayVisualizerOwner)
    owner._retired = False
    owner._sync = SimpleNamespace(sync_latest=lambda: True)
    owner._transition_clock = lambda: clock.now
    owner._transition_half_duration_s = 0.25
    owner._controller = SimpleNamespace(
        playing=True, mode_id="shockwave_grid",
        logical_tick_state=SimpleNamespace(_waiting_for_fresh_engine_frame=False))
    owner._presentation_runtime = SimpleNamespace(scene_controller=SimpleNamespace(visualizer_item=item))
    owner._mode_transition_phase = "waiting_target"
    owner._mode_transition_started_at = 0.0
    owner._mode_transition_fade = 0.0
    owner._preparing_activation = ("shockwave_grid", 7)
    owner._waiting_target_since = clock.now
    owner._pending_mode_activation = None
    return owner


def test_the_reveal_waits_for_the_prepared_renderer():
    clock, item = SimpleNamespace(now=5.0), _Item()
    owner = _owner(clock, item)
    for _ in range(5):
        clock.now += 0.05
        owner.sync_present()
        assert owner._mode_transition_phase == "waiting_target" and owner._mode_transition_fade == 0.0
    assert item.asked[-1] == ("shockwave_grid", 7)
    item.prepared = True
    clock.now += 0.05
    owner.sync_present()
    assert owner._mode_transition_phase == "fading_in" and owner._preparing_activation is None


def test_the_reveal_proceeds_at_the_deadline():
    from widgets.spotify_visualizer.quick_display_visualizer_owner import _PREPARED_REVEAL_DEADLINE_S

    clock, item = SimpleNamespace(now=5.0), _Item()
    owner = _owner(clock, item)
    clock.now += _PREPARED_REVEAL_DEADLINE_S - 0.01
    owner.sync_present()
    assert owner._mode_transition_phase == "waiting_target"
    clock.now += 0.02
    owner.sync_present()
    assert owner._mode_transition_phase == "fading_in"


def test_a_long_preparation_unit_does_not_reveal_the_target_into_its_remaining_compiles():
    # R-180: Neon Lake's basin link took ~6 s with a cold driver shader cache, holding the GUI thread in Qt's sync.
    # When the GUI resumed, the commit-based bound had long passed and the target was revealed with every other
    # program still to compile on visible frames. The bound runs from the last completed unit: while units keep
    # completing the target stays hidden; only a window with no progress reveals it anyway.
    from widgets.spotify_visualizer.quick_display_visualizer_owner import _PREPARED_REVEAL_DEADLINE_S

    clock, item = SimpleNamespace(now=5.0), _Item()
    owner = _owner(clock, item)
    clock.now += 6.9                                       # the GUI was held for the whole link
    item.progress = 1                                      # which the render thread then completed
    owner.sync_present()
    assert owner._mode_transition_phase == "waiting_target"
    for _ in range(5):                                     # the rest of the units, spaced frames apart
        clock.now += 0.1
        item.progress += 1
        owner.sync_present()
        assert owner._mode_transition_phase == "waiting_target"
    clock.now += _PREPARED_REVEAL_DEADLINE_S + 0.01        # then silence for the whole bound: reveal anyway
    owner.sync_present()
    assert owner._mode_transition_phase == "fading_in"


def _deadline_owner(item, failures):
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    clock = SimpleNamespace(now=5.0)
    owner = _owner(clock, item)
    owner._transition_request_serial = 3
    owner._transition_recovery_issued = False
    owner._transition_failure_callback = failures.append
    owner._render_identity = SimpleNamespace(mode_id="shockwave_grid", activation_id=7)
    owner._worker = None
    assert isinstance(owner, QuickDisplayVisualizerOwner)
    return owner


@pytest.mark.parametrize("fixed", (True, False))
def test_a_slow_but_alive_target_extends_the_activation_deadline_instead_of_reloading(monkeypatch, fixed):
    # R-180, the frozen run of 2026-11-08: the switch to Neon Lake committed, its first preparation unit (the basin
    # program's cold link, ~6 s) held the GUI thread, and the overdue 6 s deadline fired the moment the link
    # returned: "deadline:waiting_target", a full display reload for a target that was alive. A deadline whose window
    # saw the target's render progress is extended (bounded); one with none still fails. Negative control
    # (fixed=False, the progress read removed): the same live target is failed and reloaded.
    from core.threading.manager import ThreadManager
    from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module

    rearmed: list = []
    monkeypatch.setattr(ThreadManager, "single_shot",
                        staticmethod(lambda ms, func, *args: rearmed.append((ms, func, args))))
    if not fixed:
        monkeypatch.setattr(owner_module.QuickDisplayVisualizerOwner, "_slow_target_alive",
                            lambda self, serial: False, raising=False)
    failures: list = []
    item = _Item()
    owner = _deadline_owner(item, failures)
    item.progress = 1                                      # the long link returned just before the deadline ran
    owner._on_transition_deadline(3)
    if not fixed:
        assert failures == ["deadline:waiting_target"]     # the defect: a live target reloaded
        return
    assert failures == [] and owner._mode_transition_phase == "waiting_target"
    (ms, func, args), = rearmed
    assert ms == owner_module._ACTIVATION_TRANSACTION_DEADLINE_MS and args == (3,)
    assert func.__func__ is owner_module.QuickDisplayVisualizerOwner._on_transition_deadline
    owner._on_transition_deadline(2)                       # a superseded request's deadline stays inert
    assert failures == [] and len(rearmed) == 1
    owner._on_transition_deadline(3)                       # no progress in the whole next window: silent, fail
    assert failures == ["deadline:waiting_target"] and owner._mode_transition_phase == "failed"


def test_slow_target_extensions_are_bounded(monkeypatch):
    from core.threading.manager import ThreadManager
    from widgets.spotify_visualizer.quick_display_visualizer_owner import _SLOW_TARGET_DEADLINE_EXTENSIONS

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda ms, func, *args: None))
    failures: list = []
    item = _Item()
    owner = _deadline_owner(item, failures)
    for _ in range(_SLOW_TARGET_DEADLINE_EXTENSIONS):
        item.progress += 1
        owner._on_transition_deadline(3)
        assert failures == []
    item.progress += 1                                     # still progressing, but out of extensions
    owner._on_transition_deadline(3)
    assert failures == ["deadline:waiting_target"]


def test_an_uncommitted_worker_target_is_never_counted_alive(monkeypatch):
    # Before the engine worker's commit reply binds the target, the render identity is still the outgoing one: its
    # frames are not the target's progress, so a silent worker still fails at the deadline.
    from core.threading.manager import ThreadManager

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda ms, func, *args: None))
    failures: list = []
    item = _Item()
    owner = _deadline_owner(item, failures)
    owner._worker = object()
    owner._worker_commit = {"target": "shockwave_grid"}
    item.progress = 5
    owner._on_transition_deadline(3)
    assert failures == ["deadline:waiting_target"]


class _Mailbox:
    """The session's frame mailbox as the owner reads it: its newest publication."""

    def __init__(self) -> None:
        self.publication = None

    def publish(self, revision, *, mode_id, generation, activation):
        state = SimpleNamespace(mode_id=mode_id, engine_generation=generation, activation_id=activation)
        self.publication = SimpleNamespace(state=state, revision=revision)

    def peek(self):
        return self.publication


def _worker_deadline_owner(item, failures):
    owner = _deadline_owner(item, failures)
    owner._worker = object()
    owner._worker_identity = (1, 6)                        # the outgoing activation, bound until the reply
    owner._worker_commit = {"target": "shockwave_grid"}
    owner._controller.logical_mailbox = _Mailbox()
    return owner


def test_a_worker_target_publishing_before_its_commit_reply_is_slow_but_alive(monkeypatch):
    # The Spline Curve owner-parity run under concurrent load (14 Nov): the session applied the switch to Neon Lake and
    # drew it, but the commit's reply had not reached the busy GUI when the 6 s deadline ran ("deadline:waiting_target",
    # a reload of a live target). The session's frames of the new activation are the target's progress: extended while
    # they advance, failed after a whole window without one. Red before the fix (no progress read before the reply).
    from core.threading.manager import ThreadManager

    rearmed: list = []
    monkeypatch.setattr(ThreadManager, "single_shot",
                        staticmethod(lambda ms, func, *args: rearmed.append((ms, func, args))))
    failures: list = []
    owner = _worker_deadline_owner(_Item(), failures)
    mailbox = owner._controller.logical_mailbox
    mailbox.publish(40, mode_id="shockwave_grid", generation=1, activation=7)
    owner._on_transition_deadline(3)
    assert failures == [] and owner._mode_transition_phase == "waiting_target" and len(rearmed) == 1
    mailbox.publish(52, mode_id="shockwave_grid", generation=1, activation=7)      # slow, but still drawing
    owner._on_transition_deadline(3)
    assert failures == [] and len(rearmed) == 2
    owner._on_transition_deadline(3)                       # no newer frame in the whole window: silent, fail
    assert failures == ["deadline:waiting_target"]


@pytest.mark.parametrize("frame", ({"mode_id": "devcurve", "generation": 1, "activation": 6},
                                   {"mode_id": "shockwave_grid", "generation": 1, "activation": 6}))
def test_the_outgoing_activations_frames_are_not_the_worker_targets_progress(monkeypatch, frame):
    # Before the reply the session may still publish the outgoing activation (another mode, or a preset change's own
    # mode at its old activation): those frames say nothing about the target, so the deadline fails as before.
    from core.threading.manager import ThreadManager

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda ms, func, *args: None))
    failures: list = []
    owner = _worker_deadline_owner(_Item(), failures)
    owner._controller.logical_mailbox.publish(40, **frame)
    owner._on_transition_deadline(3)
    assert failures == ["deadline:waiting_target"]


class _Bridge:
    def __init__(self, identity) -> None:
        self.identity = identity
        self.last_revision = 0


def test_a_bound_target_whose_frames_advance_is_slow_but_alive(monkeypatch):
    # After the commit (in process at once, on the worker at the reply) the render bridge admits only the bound
    # identity's frames: a newer admitted revision is the target's progress even when its render reports no
    # preparation unit (a renderer that does not prepare, or a scene that has not drawn yet). Red before the fix.
    from core.threading.manager import ThreadManager

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda ms, func, *args: None))
    failures: list = []
    owner = _deadline_owner(_Item(), failures)
    bridge = _Bridge(owner._render_identity)
    owner._controller.render_bridge = bridge
    bridge.last_revision = 300
    owner._on_transition_deadline(3)
    assert failures == []
    bridge.last_revision = 301
    owner._on_transition_deadline(3)
    assert failures == []
    bridge.identity = SimpleNamespace(mode_id="devcurve", activation_id=6)   # control: another identity's frames
    bridge.last_revision = 302
    owner._on_transition_deadline(3)
    assert failures == ["deadline:waiting_target"]


def test_a_target_that_does_not_prepare_reveals_at_once():
    clock, item = SimpleNamespace(now=5.0), _Item()
    owner = _owner(clock, item)
    owner._preparing_activation = None
    owner.sync_present()
    assert owner._mode_transition_phase == "fading_in" and not item.asked


