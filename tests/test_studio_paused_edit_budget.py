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


# --- the Auditor's findings (19 Dec): gestures, rapid edits, restyle, measurements, flags, transport -------------------
def _second(mode, values):
    """Another test-owned logical edit, different from ``_edited`` (a typed value after the first)."""
    first = _edited(mode, values)
    if mode == "extruded_bubble":
        low, high = first["extruded_bubble_large_bubbles"]
        return {**values, "extruded_bubble_large_bubbles": [low + 1, high + 1]}
    key = {"bubble": "bubble_big_bass_pulse", "sphere": "sphere_fragment_strength"}[mode]
    control = require_mode_settings(mode).control(key)
    mid = (control.low + control.high) / 2
    return {**values, key: mid if first[key] != mid and values[key] != mid else control.low + (control.high - control.low) * .3}


def _converging(mode, steps=5):
    """An evaluator with the first edit's replay a few ticks in (zero budget: one tick a frame)."""
    values = _values(mode)
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    evaluator.evaluate(AT, values)
    evaluator.set_frame_budget(0.0)
    edited = _edited(mode, values)
    for _ in range(steps):
        shown = evaluator.evaluate(AT, edited, revision="one")
    assert evaluator.converging
    return evaluator, values, edited, shown


@pytest.mark.parametrize("mode", MODES)
def test_a_gesture_during_a_replay_never_runs_more_than_the_budget(mode, qt_app):
    evaluator, values, edited, _shown = _converging(mode)
    for _ in range(3):
        before = evaluator.steps_run
        evaluator.evaluate(AT, _second(mode, values), exact=False, revision="drag")
        assert evaluator.steps_run - before <= 1                  # not the whole remaining replay in one frame
    evaluator.release()


@pytest.mark.parametrize("mode", MODES)
def test_a_second_edit_during_a_replay_never_shows_an_earlier_instant(mode, qt_app):
    evaluator, values, _edited_values, shown = _converging(mode)
    typed = _second(mode, values)
    frames = _converge(evaluator, AT, typed)
    assert all(frame is shown for frame, _s in frames[:-1])       # the frame shown stays until the new replay lands
    assert _digest(mode, frames[-1][0]) == _fresh(mode, typed)
    evaluator.release()


# Sphere is not here: its change shows from the next tick (no restep), so the old route also returned the frame held,
# and the test could not fail on it. Bubble (no restep either) is kept: its first frame used to be a new capture.
@pytest.mark.parametrize("mode", ("bubble", "extruded_bubble"))
def test_a_seek_with_an_edit_does_not_show_the_edit_on_the_old_instant(mode, qt_app):
    values = _values(mode)
    evaluator = _evaluator(mode)
    evaluator.select("mid")
    before = evaluator.evaluate(AT, values)
    evaluator.set_frame_budget(0.0)
    frames = _converge(evaluator, AT + 1.0, _edited(mode, values))
    assert frames[0][0] is before and all(frame is before for frame, _s in frames[:-1])
    assert _digest(mode, frames[-1][0]) == _fresh(mode, _edited(mode, values), AT + 1.0)
    evaluator.release()


@pytest.mark.parametrize("mode", MODES)
def test_the_no_checkpoint_modes_say_so_with_a_flag_not_stubs(mode):
    evaluator = _evaluator(mode)
    assert evaluator.CHECKPOINTS is False
    assert not {"_best_checkpoint", "_checkpoint"} & set(vars(type(evaluator)))
    evaluator.release()


def test_a_restyle_while_bubble_converges_re_presents_the_frame_shown(qt_app):
    evaluator, values, edited, shown = _converging("bubble")
    styled = dict(edited)
    colour = "bubble_outline_color"
    styled[colour] = [255 - int(v) for v in values[colour][:3]] + list(values[colour][3:])
    restyled = evaluator.restyle(styled)
    assert restyled is not None and restyled.positions == shown.positions       # the instant shown, not the replay's
    assert restyled.parameters != shown.parameters
    evaluator.release()


def test_bubble_measurements_stay_those_of_the_frame_shown_while_converging(qt_app):
    values = _values("bubble")
    evaluator = _evaluator("bubble")
    evaluator.select("mid")
    evaluator.evaluate(AT, values)                  # landed; measurements() is not called before the edit
    evaluator.set_frame_budget(0.0)
    edited = _edited("bubble", values)
    for _ in range(5):
        evaluator.evaluate(AT, edited, revision="one")
    assert evaluator.converging
    fresh = _evaluator("bubble")
    fresh.select("mid")
    fresh.evaluate(AT, values)
    assert evaluator.measurements() == fresh.measurements()      # the instant shown, not the half-replayed controller
    fresh.release()
    evaluator.release()
