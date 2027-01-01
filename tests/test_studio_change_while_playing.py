"""A change while the Studio plays never freezes the preview (operator, 7 Nov: "Studio stalls for a bit whenever you
change any reactivity setting at all. Usually until the next loop").

An exact replay of a change starts at the start of the pass (or a checkpoint) while the transport plays on: under the
frame budget it chased a moving instant and the frame shown stayed frozen for seconds (Waveform Ribbon, the operator's
session; DevCurve through the loop's wrap), and the one-shot evaluators (Bubble, Sphere, Extruded Bubble) replayed it
in one GUI-thread evaluation. From 7 Nov to 16 Dec a long replay restarted the pass instead, which still froze the
preview for the clip's lead-in (2 s on a loaded machine) and threw the music back to its start. Now an edit while
playing is applied to the running history, which runs on (``ui/studio/exact_replay.PassRestart``): no freeze, no jump.
Only a new history (new inputs) restarts the pass, and the transport waits for a converging replay.

Driven through the real ``StudioController`` and each mode's real adapter on an offscreen surface (nothing is shown),
on a fake transport clock at 60 Hz and a zero frame budget (one production tick per evaluation, so the counts are
machine-independent). Proven for every Studio-backed mode on a shipped loop clip (new inputs landing at 6 s into the
second pass: a re-analysed clip): the preview is live again after no more than the clip's analysis lead-in plus half a
second of production steps, and plays on from there. An edit is proven in every mode too, and on the operator's own one
(Waveform Ribbon's Reaction Mode): each following frame is new, and the transport never goes back.
"""
from __future__ import annotations

import pytest

from tools import studio_clip_loop_wrap as wrap
from tests._compact_clip_decode import cached_clip_decode, shared_clip_decode

pytestmark = pytest.mark.usefixtures("native_core")

CLIP = "growing_pains"                 # the shortest of the shipped clips to analyse
AT = 6.0                               # seconds into the second pass
TICK_HZ = 90.0                         # the logical cadence the recorded inputs are stepped at


class _Store:
    def __init__(self):
        self.values = wrap.values()    # the canonical section: the recorded inputs were analysed under it

    def snapshot(self):
        return dict(self.values)

    def commit(self, values, changed):
        self.values.update(values)
        return dict(self.values)

    def preset_label(self):
        return "Preset"


class _Presence:
    concealed = False

    def conceal(self):
        pass

    def reveal(self):
        pass


@pytest.fixture
def no_gl_checks():
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    disable_per_call_gl_error_checking()


@pytest.fixture
def playing_studio(qt_app, no_gl_checks):
    """``open(mode)`` -> (controller, surface, clock): a real Studio of ``mode`` on an offscreen surface, its
    transport on a fake clock the test advances."""
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.surface import HiddenStudioSurface
    opened = []

    def open_mode(mode):
        adapter = create_adapter(mode)
        adapter.recorded_clips = lambda: ()          # no worker: the test hands the clip's inputs over itself
        surfaces = []

        def factory(controller):
            surfaces.append(HiddenStudioSurface(controller, size=(960, 600), present_on_show=False))
            return surfaces[0]
        controller = StudioController(adapter, _Store(), _Presence(), factory)
        now = [0.0]
        controller.transport._clock = lambda: now[0]
        assert controller.open()
        opened.append(controller)
        return controller, surfaces[0], now
    yield open_mode
    for controller in opened:
        controller.close()


def _frame(surface, now, step):
    now[0] += step
    surface.pump()


def _play_to(controller, surface, now, at, *, cycles=1):
    controller.set_playing(True)
    for _ in range(4000):
        if controller.transport.cycles >= cycles and controller.transport.time >= at:
            return
        _frame(surface, now, 0.1)                     # the run-up at the transport's largest step
    raise AssertionError("the transport did not reach the instant")


def _until_live(controller, surface, now, limit):
    """Frames at 60 Hz until the preview is live again (no replay converging) and the production steps run meanwhile;
    the largest number one evaluation ran is returned too."""
    evaluator = controller.evaluator
    steps, worst = evaluator.steps_run, 0
    for frames in range(1, limit + 1):
        before = evaluator.steps_run
        _frame(surface, now, 1.0 / 60.0)
        worst = max(worst, evaluator.steps_run - before)
        if not getattr(evaluator, "converging", False):
            return frames, evaluator.steps_run - steps, worst
    return None, evaluator.steps_run - steps, worst


BACKLOG_ALLOWANCE_S = 0.5             # test-owned: history a prompt preview may replay beyond the lead-in


def _bound() -> int:
    """Production steps a change may cost while playing: the clip's analysis lead-in (``clip_loop.PREROLL_S``) and
    half a second of history (``BACKLOG_ALLOWANCE_S``), at the logical cadence, plus slack. A replay up to an
    instant 6 s into the pass needs several times that."""
    from ui.studio import clip_loop
    return int((clip_loop.PREROLL_S + BACKLOG_ALLOWANCE_S) * TICK_HZ) + 30


def _plays_on(controller, surface, now):
    """The transport moves again (a held transport waits one frame to re-establish its wall reference)."""
    times = []
    for _ in range(4):
        _frame(surface, now, 1.0 / 60.0)
        times.append(controller.transport.unrolled)
    return times[-1] > times[0]


def _other_reaction_mode(controller) -> str:
    """A Reaction Mode choice (its label) other than the current one."""
    prop = controller.session.schema.find("waveform_ribbon_reaction_mode")
    current = controller.session.values["waveform_ribbon_reaction_mode"]
    values = prop.choice_values or prop.choices
    return next(label for label, value in zip(prop.choices, values) if value != current)


def _select_clip(controller, family):
    """The recorded clip's inputs, analysed beforehand: no worker's analysis lands in the middle of a test."""
    inputs = wrap.recorded_inputs(family, CLIP)
    controller._clip_collection = (inputs.fixture,)   # listed after the open, so no worker analyses it; an unlisted
    controller.evaluator.add_recorded(inputs)         # clip is refused (3bd19108f)
    controller.select_fixture(inputs.fixture.id)
    assert controller.transport.duration == inputs.fixture.duration
    assert controller.evaluator.fixture.loop or getattr(inputs, "period", 0.0) > 0.0
    return inputs


FAMILY_MODE = {family: ("waveform_ribbon" if family == "waveform" else family) for family in wrap.FAMILIES}


@pytest.mark.parametrize("family", sorted(wrap.FAMILIES))
def test_new_inputs_landing_while_playing_never_freeze_the_preview(playing_studio, family, shared_clip_decode):
    """A re-analysed clip landing deep into a pass (the controller's landing: ``add_recorded`` + ``select``): the
    preview is live again within the lead-in plus the backlog bound, not after the pass so far, and plays on."""
    controller, surface, now = playing_studio(FAMILY_MODE[family])
    inputs = _select_clip(controller, family)
    _play_to(controller, surface, now, AT)
    budget = getattr(controller.evaluator, "set_frame_budget", None)
    if callable(budget):
        budget(0.0)                                   # one production tick per evaluation from here
    controller.evaluator.add_recorded(inputs)        # the landing (``StudioController._load_clip`` refresh)
    controller.evaluator.select(inputs.fixture.id)
    controller._invalidate()
    bound = _bound()
    frames, steps, worst = _until_live(controller, surface, now, limit=bound + 20)
    assert frames is not None, f"{family}: the preview was still frozen after {bound + 20} frames"
    assert steps <= bound, f"{family}: {steps} production steps before the preview was live (bound {bound})"
    assert worst <= bound
    assert _plays_on(controller, surface, now)


#: Sliders that change the history in a mode whose spec marks none: Extruded Bubble's simulation reads the frozen
#: renderer parameters (``extruded_bubble_frame_runtime.controls_from_parameters``).
SIMULATED = {"extruded_bubble": frozenset({"extruded_bubble_large_size", "extruded_bubble_bubble_spread"})}


def _edit_for(controller):
    """(property, value) of a test-owned edit the preview follows live: a numeric slider moved well across its range,
    one that changes the history where the mode has any."""
    from core.settings.visualizer_mode_settings import require_mode_settings
    mode = controller.adapter.mode_id
    logical = {c.key for c in require_mode_settings(mode).controls if c.logical} | SIMULATED.get(mode, frozenset())

    def live(prop):
        key, value = prop.path[0], controller.session.values.get(prop.path[0])
        return (len(prop.path) == 1 and not prop.view_pose and key not in controller.release_only_keys
                and isinstance(value, (int, float)) and not isinstance(value, bool)
                and prop.maximum is not None and prop.minimum is not None and prop.maximum > prop.minimum)

    sliders = sorted(filter(live, controller.session.schema.properties), key=lambda p: p.path[0] not in logical)
    assert sliders, "no live slider"
    prop = sliders[0]
    span = prop.maximum - prop.minimum
    low = controller.session.values[prop.path[0]] < prop.minimum + span / 2
    return prop, prop.minimum + (0.8 if low else 0.2) * span


def _plays_through(controller, surface, now, commit, *, frames=30):
    """``commit()`` while playing, then 60 Hz frames: each one shows a new frame and the transport only goes on."""
    evaluator, shown, times = controller.evaluator, [], []
    commit()
    for _ in range(frames):
        _frame(surface, now, 1.0 / 60.0)
        shown.append(id(controller.last_frame))
        times.append(controller.transport.unrolled)
        assert not getattr(evaluator, "converging", False)
    assert times == sorted(times) and times[-1] > times[0] + 0.3, times
    return len(set(shown))


@pytest.mark.parametrize("family", sorted(wrap.FAMILIES))
def test_an_edit_while_playing_plays_on_at_once(playing_studio, family, shared_clip_decode):
    """Deep into a later pass of a looping clip, where an exact replay costs the most."""
    controller, surface, now = playing_studio(FAMILY_MODE[family])
    _select_clip(controller, family)
    budget = getattr(controller.evaluator, "set_frame_budget", None)
    if callable(budget):
        budget(None)                                  # machine-independent: every frame takes the ticks it needs
    _play_to(controller, surface, now, AT)
    prop, value = _edit_for(controller)
    at, steps, before = controller.transport.unrolled, controller.evaluator.steps_run, dict(controller.session.values)
    _plays_through(controller, surface, now, lambda: controller.bridge.commitValue(prop.id, 0, value))
    assert controller.session.values[prop.path[0]] != before[prop.path[0]]
    assert controller.transport.unrolled > at
    assert controller.evaluator.steps_run - steps < TICK_HZ          # half a second of playing, never a replay


def test_the_operators_reaction_mode_edit_while_playing_never_freezes_waveform(playing_studio):
    """The operator's session: Waveform Ribbon playing, Reaction Mode committed 6 s into the fixture. The machine is
    behind as well (one tick per evaluation): the edit still neither replays the pass nor goes back to its start."""
    controller, surface, now = playing_studio("waveform_ribbon")
    controller.select_fixture("peak")
    controller.evaluator.set_frame_budget(None)        # the lead-in lands on its instant on any machine
    _play_to(controller, surface, now, AT, cycles=0)
    controller.evaluator.set_frame_budget(0.0)
    _frame(surface, now, 0.1)
    assert controller.evaluator.converging             # behind by some ticks when the edit comes
    other, at = _other_reaction_mode(controller), controller.transport.unrolled
    commits = controller.session.commit_count
    controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, other)
    assert controller.session.commit_count == commits + 1
    frames, steps, _worst = _until_live(controller, surface, now, limit=30)
    assert frames is not None and steps <= 30
    assert controller.transport.unrolled >= at
    assert _plays_on(controller, surface, now)


def test_an_edit_that_played_on_is_replayed_exactly_once_paused(playing_studio):
    """Pausing changes nothing on screen; the next thing that cannot simply go on (here an edit) is exact again."""
    controller, surface, now = playing_studio("waveform_ribbon")
    controller.select_fixture("peak")
    _play_to(controller, surface, now, AT, cycles=0)
    prop, value = _edit_for(controller)
    evaluator = controller.evaluator
    evaluator.set_frame_budget(None)
    _plays_through(controller, surface, now, lambda: controller.bridge.commitValue(prop.id, 0, value))
    controller.set_playing(False)
    rewinds, shown = evaluator.rewinds, controller.last_frame.packet.payload
    _frame(surface, now, 1.0 / 60.0)
    controller._invalidate()
    _frame(surface, now, 1.0 / 60.0)
    assert evaluator.rewinds == rewinds and controller.last_frame.packet.payload == shown
    controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, _other_reaction_mode(controller))
    for _ in range(4):
        _frame(surface, now, 1.0 / 60.0)
    assert evaluator.rewinds > rewinds
    from ui.studio.waveform_adapter import WaveformStudioEvaluator
    fresh = WaveformStudioEvaluator()
    fresh.select("peak")
    fresh.set_viewport_extent(evaluator._extent)
    expected = fresh.evaluate(controller.evaluation_time(), controller.evaluation_values()).packet.payload
    fresh.release()
    assert controller.last_frame.packet.payload == expected


@pytest.mark.parametrize("mode", ["waveform_ribbon", "bubble", "extruded_bubble"])
def test_a_jump_after_an_edit_that_played_on_is_exact_again(playing_studio, mode):
    """A seek has an instant to replay to, so it never keeps the carried history, playing or not: the running history is
    not stepped across the part that was skipped, and the transport stays at the instant asked for."""
    controller, surface, now = playing_studio(mode)
    controller.select_fixture("peak")
    _play_to(controller, surface, now, 2.0, cycles=0)
    evaluator = controller.evaluator
    budget = getattr(evaluator, "set_frame_budget", None)
    if callable(budget):
        budget(None)
    prop, value = _edit_for(controller)
    _plays_through(controller, surface, now, lambda: controller.bridge.commitValue(prop.id, 0, value), frames=20)
    assert evaluator._carried
    controller.seek(AT)
    _frame(surface, now, 0.0)
    assert not evaluator._carried
    assert controller.transport.time >= AT
    _frame(surface, now, 1.0 / 60.0)
    assert not evaluator._carried and controller.transport.time >= AT


def test_an_undo_many_passes_later_replays_one_pass_at_most(playing_studio, shared_clip_decode):
    """A carried history records no checkpoints, so the last ones of the values undone to are from before the edit: the
    undo replays the pass on screen, not every pass played since."""
    controller, surface, now = playing_studio("waveform_ribbon")
    inputs = _select_clip(controller, "waveform")
    evaluator = controller.evaluator
    evaluator.set_frame_budget(None)
    _play_to(controller, surface, now, 2.0, cycles=0)
    prop, value = _edit_for(controller)
    controller.bridge.commitValue(prop.id, 0, value)
    _play_to(controller, surface, now, 2.0, cycles=4)
    controller.set_playing(False)
    steps = evaluator.steps_run
    controller.bridge.undo()
    for _ in range(4):
        _frame(surface, now, 1.0 / 60.0)
    assert not evaluator.converging and not evaluator._carried
    from ui.studio import clip_loop
    assert evaluator.steps_run - steps <= (inputs.fixture.duration + clip_loop.PREROLL_S) * TICK_HZ


def test_a_change_while_paused_still_replays_to_the_instant_shown(playing_studio):
    """Paused, nothing moves: the change replays exactly to the instant on screen (no restart)."""
    controller, surface, now = playing_studio("waveform_ribbon")
    controller.select_fixture("peak")
    _play_to(controller, surface, now, AT, cycles=0)
    controller.set_playing(False)
    at = controller.transport.time
    other = _other_reaction_mode(controller)
    controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, other)
    for _ in range(400):
        _frame(surface, now, 1.0 / 60.0)
        if not controller.evaluator.converging:
            break
    assert not controller.evaluator.converging and controller.transport.time == at


def test_a_converging_change_shows_that_it_is_being_applied(playing_studio):
    """While the replay of a change converges for more than a moment, the preview says so ("Updating…"), and the
    notice goes when the preview is live."""
    controller, surface, now = playing_studio("waveform_ribbon")
    controller.select_fixture("peak")
    controller.set_playing(False)
    controller.seek(AT)
    for _ in range(400):
        surface.pump()
        if not controller.evaluator.converging:
            break
    controller.evaluator.set_frame_budget(0.0)
    other = _other_reaction_mode(controller)
    controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, other)
    seen = set()
    for _ in range(2000):
        surface.pump()
        seen.add(getattr(controller.bridge, "previewBusy", ""))
        if not controller.evaluator.converging:
            break
    surface.pump()
    assert "Updating…" in seen and getattr(controller.bridge, "previewBusy", "") == "", seen


def test_a_replay_after_an_edit_leaves_its_log_line(playing_studio, caplog):
    """The sidecar log names the replay a paused edit caused: its trigger and its duration (operator, 7 Nov: the stall
    was invisible in ``logs/screensaver_studio.log``). An edit while playing replays nothing and restarts nothing."""
    import logging
    controller, surface, now = playing_studio("waveform_ribbon")
    controller.select_fixture("peak")
    _play_to(controller, surface, now, AT, cycles=0)
    with caplog.at_level(logging.INFO):
        controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, _other_reaction_mode(controller))
        _until_live(controller, surface, now, limit=30)
    assert not [r for r in caplog.records if "restarted the pass" in r.getMessage()]
    controller.set_playing(False)
    caplog.clear()
    with caplog.at_level(logging.INFO):
        controller.bridge.commitValue("waveform_ribbon_reaction_mode", 0, _other_reaction_mode(controller))
        _until_live(controller, surface, now, limit=2000)
    lines = [r.getMessage() for r in caplog.records if "replay after commit" in r.getMessage()]
    assert len(lines) == 1 and "Reaction Mode" in lines[0] and " ms over " in lines[0], lines
