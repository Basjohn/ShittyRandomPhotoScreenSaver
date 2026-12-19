"""Bubble, Sphere and Extruded Bubble Studio edits made while paused replay under the frame budget.

The edit used to replay every tick from the fixture start in one GUI-thread evaluation (1.5 s / 0.3 s / 0.2 s 6 s into
Human). They now run through the shared ``ui.studio.exact_replay.ExactReplay`` like Waveform: with a zero budget (one
production tick per evaluation, deterministic) the commit's first evaluation shows the old frame, every later one steps
at most one tick, the frame shown stays meanwhile, and the landed frame equals a fresh unbudgeted replay of the edited
values. Negative control: with no budget (the former behaviour) one evaluation steps the whole replay. Timings are
measured by ``tools/studio_paused_edit_replay.py`` (evidence), not pinned here. Nothing shows a window.
"""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_settings import require_mode_settings
from ui.studio.exact_replay import ExactReplay

pytestmark = pytest.mark.usefixtures("native_core")

AT = 4.0
MODES = ("bubble", "sphere", "extruded_bubble")


def _evaluator(mode):
    if mode == "bubble":
        from ui.studio.bubble_adapter import BubbleStudioEvaluator
        return BubbleStudioEvaluator()
    if mode == "sphere":
        from ui.studio.sphere_adapter import SphereStudioEvaluator
        return SphereStudioEvaluator()
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    return ExtrudedBubbleStudioEvaluator()


def _digest(mode, frame):
    if mode == "bubble":
        from ui.studio.bubble_recorded_inputs import frame_digest
        return frame_digest(frame)
    if mode == "sphere":
        from ui.studio.sphere_recorded_inputs import frame_digest
        return frame_digest(frame.mode_state)
    from ui.studio.extruded_bubble_recorded_inputs import frame_digest
    return frame_digest(frame)


def _values(mode):
    """Test-owned inputs: the code-owned canonical defaults, never an authored preset."""
    out = dict(require_canonical_default("widgets.spotify_visualizer"))
    for control in require_mode_settings(mode).body_controls:
        out[control.key] = control.admit(out[control.key], out[control.key])
    return out


def _edited(mode, values):
    """A test-owned edit of one logical control (the history changes)."""
    if mode == "extruded_bubble":
        low, high = values["extruded_bubble_large_bubbles"]
        return {**values, "extruded_bubble_large_bubbles": [max(0, low - 2), max(0, high - 4)]}
    key = {"bubble": "bubble_big_bass_pulse", "sphere": "sphere_fragment_strength"}[mode]
    control = require_mode_settings(mode).control(key)
    return {**values, key: control.high if values[key] != control.high else control.low}


def _fresh(mode, values, at=AT):
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    digest = _digest(mode, evaluator.evaluate(at, values))
    evaluator.release()
    return digest


def _converge(evaluator, at, values, limit=20000):
    frames = []
    while True:
        before = evaluator.steps_run
        frame = evaluator.evaluate(at, values, revision="the edit")
        frames.append((frame, evaluator.steps_run - before))
        if not evaluator.converging or len(frames) > limit:
            return frames


@pytest.mark.parametrize("mode", MODES)
def test_the_evaluator_uses_the_shared_replay_mechanism(mode):
    evaluator = _evaluator(mode)
    assert isinstance(evaluator, ExactReplay)
    for name in ("_advance", "_rewind", "_replay", "set_frame_budget"):
        assert name not in vars(type(evaluator)), name
    evaluator.release()


@pytest.mark.parametrize("mode", MODES)
def test_a_paused_edit_replays_over_frames_then_lands_exactly(mode, qt_app):
    values = _values(mode)
    edited = _edited(mode, values)
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    before = evaluator.evaluate(AT, values)
    evaluator.set_frame_budget(0.0)
    frames = _converge(evaluator, AT, edited)
    assert len(frames) > 20 and all(steps <= 1 for _frame, steps in frames)          # no evaluation replays it all
    live = frames[0][0]                                                                # the change applied live
    assert all(frame is live for frame, _s in frames[1:-1])                            # the shown frame stays
    assert _digest(mode, frames[-1][0]) == _fresh(mode, edited) != _digest(mode, before)
    evaluator.release()


@pytest.mark.parametrize("mode", MODES)
def test_without_a_budget_one_evaluation_replays_everything_negative_control(mode, qt_app):
    values = _values(mode)
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    evaluator.evaluate(AT, values)
    frames = _converge(evaluator, AT, _edited(mode, values))
    assert len(frames) == 1 and frames[0][1] > ExactReplay.CHECKPOINT_TICKS
    evaluator.release()


@pytest.mark.parametrize("mode", MODES)
def test_a_gesture_release_lands_the_exact_replay_under_the_budget(mode, qt_app):
    values = _values(mode)
    edited = _edited(mode, values)
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    evaluator.evaluate(AT, values)
    evaluator.set_frame_budget(0.0)
    evaluator.evaluate(AT, edited, exact=False)                                      # the drag's last frame
    frames = _converge(evaluator, AT, edited)                                         # the release
    assert len(frames) > 20 and all(steps <= 1 for _frame, steps in frames)
    assert _digest(mode, frames[-1][0]) == _fresh(mode, edited)
    evaluator.release()
