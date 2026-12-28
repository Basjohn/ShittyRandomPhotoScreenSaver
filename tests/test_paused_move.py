"""PAUSED moves (burn-in; decision 16 of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``; opt-in): every 10
minutes while the overlay is fully in and Float is off, PAUSED's own opacity dips out and back in and its spot changes
at the bottom (the centre, then the quadrant centres in turn); the dim stays. One single-shot deadline, armed only while
PAUSED is fully shown, none while Float is on. Driven on the real manager, stepped."""
from __future__ import annotations

import json

import pytest

from engine import paused_overlay
from engine.pause_owner import PAUSE_USER
from core.settings.default_contract import require_canonical_default
from tests._display_manager_doubles import step_fade
from tests.test_paused_float import QML, tab  # noqa: F401  (fixture)
from tests.test_paused_resume_glow import PULSE_MS, _pause_in, _real_timings, _step
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_paused_overlay import PAUSED_FADE_MS, _overlay, _roots
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

MOVE_MS = paused_overlay.PAUSED_MOVE_MS


class _Deadline:
    """A single-shot deadline the test fires (the product's ``SingleShotHandle`` surface: ``active``, ``cancel``)."""

    def __init__(self, delay_ms, callback):
        self.delay_ms, self.callback, self.active = delay_ms, callback, True

    def cancel(self):
        was, self.active = self.active, False
        return was

    def fire(self):
        assert self.active
        self.active = False
        self.callback()


class _Scheduler:
    def __init__(self):
        self.deadlines = []

    def single_shot(self, delay_ms, callback):
        self.deadlines.append(_Deadline(delay_ms, callback))
        return self.deadlines[-1]


@pytest.fixture
def srig(frig):
    """The real manager with a deadline the test fires; Move Every 10 Minutes as stored (off by default)."""
    scheduler = _Scheduler()
    frig.monkeypatch.setattr(frig.manager, "_thread_manager", scheduler)
    frig.scheduler = scheduler
    return frig


@pytest.fixture
def mrig(srig):
    srig.rig.manager.set("accessibility.pause.move_enabled", True)
    return srig


def _spot_offset(spot, axis, size, scale, box=0.0, margin=0.0):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QJSEngine

    QGuiApplication.instance() or QGuiApplication([])
    qml = QML.read_text(encoding="utf-8")
    start = qml.index("    function pausedSpotOffset(")
    engine = QJSEngine()
    engine.evaluate(qml[start:qml.index("\n    }\n", start) + len("\n    }\n")])
    result = engine.evaluate(f"JSON.stringify(pausedSpotOffset({spot}, {axis}, {size}, {box}, {margin}, {scale}))")
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


def _scene(m):
    return {(int(root.property("pausedSpot")), round(float(root.property("pausedIndicatorOpacity")), 3))
            for root in _roots(m)}


def _paused(m):
    """Paused, the overlay fully in and the glow settled: the deadline is armed."""
    _step(_pause_in(m), PULSE_MS)
    deadline = m.manager.paused_overlay._move_deadline
    assert deadline is not None and deadline.active
    return deadline


def _move(m):
    """The deadline falls due and the move runs to its end."""
    deadline = m.manager.paused_overlay._move_deadline
    assert deadline.delay_ms == paused_overlay.PAUSED_MOVE_INTERVAL_MS
    deadline.fire()
    move = m.manager.paused_overlay._move
    assert move is not None
    _step(move, MOVE_MS)
    assert m.manager.paused_overlay._move is None
    return move


def _set(m, leaf, on):
    m.rig.manager.set(f"accessibility.pause.{leaf}", on)
    m.manager.apply_live_hud_presentation(refresh_menus=False)


def _float(m, on):
    _set(m, "float_enabled", on)


# ---------------------------------------------------------------------------------------------------- the spots


def test_the_spots_are_the_centre_then_the_quadrant_centres_on_whole_device_pixels():
    width, height = 2560.0, 1442.0
    assert [(_spot_offset(s, 0, width, 1.0), _spot_offset(s, 1, height, 1.0)) for s in range(5)] == [
        (0, 0), (-640, -360), (640, -360), (640, 361), (-640, 361)]
    for spot in range(5):                                   # at 1.5x every offset is a whole device pixel
        for axis, size in ((0, width), (1, height)):
            assert (_spot_offset(spot, axis, size, 1.5) * 1.5).is_integer()


def test_a_large_paused_moves_only_as_far_as_it_stays_on_the_display():
    width = 1707.0
    assert _spot_offset(1, 0, width, 1.0, box=390.0, margin=15.0) == -427      # the default size: the full quarter
    big = 1232.0                                                                # the largest font, wider than half
    offset = _spot_offset(1, 0, width, 1.0, box=big, margin=48.0)
    assert offset == -189                                                      # room (1707 - 1232) / 2 - 48 = 189.5
    assert width / 2 + offset - big / 2 >= 48.0 - 0.5                           # its left edge stays inside
    assert _spot_offset(2, 0, width, 1.0, box=width, margin=48.0) == 0          # wider than the display: no move


# ---------------------------------------------------------------------------------------------------- opt-in


def test_switched_off_a_pause_arms_nothing(srig):
    m = srig
    _set(m, "move_enabled", False)
    _step(_pause_in(m), PULSE_MS)
    assert m.manager.paused_overlay._move_deadline is None and m.scheduler.deadlines == []
    _set(m, "move_enabled", True)                                  # switched on live while paused: armed
    assert m.manager.paused_overlay._move_deadline.active


def test_switched_off_away_from_the_centre_paused_moves_home_once_and_nothing_stays_armed(mrig):
    m = mrig
    _paused(m)
    _move(m)
    _move(m)
    assert _scene(m) == {(2, 1.0)}
    _set(m, "move_enabled", False)
    assert m.manager.paused_overlay._move_deadline is None
    move = m.manager.paused_overlay._move
    assert move is not None                                         # faded home, never a jump
    _step(move, MOVE_MS)
    assert _scene(m) == {(0, 1.0)}
    assert m.manager.paused_overlay._move is None and m.manager.paused_overlay._move_deadline is None


def test_the_moves_read_move_and_float_through_the_look_alone():
    # Audit, 14 Dec: the moves read Float with get_bool while the scene's Float came from resolve_paused_look, two
    # owners of one answer. Both now come from the look.
    from pathlib import Path

    from rendering.quick.paused_look import resolve_paused_look

    stored = {"accessibility.pause.move_enabled": True}
    assert resolve_paused_look(stored.get).move_enabled is True
    assert resolve_paused_look({}.get).move_enabled is require_canonical_default("accessibility.pause.move_enabled")
    source = Path(paused_overlay.__file__).read_text(encoding="utf-8")
    assert "pause.float_enabled" not in source and "pause.move_enabled\")" not in source


def test_the_setting_is_live_with_the_look():
    from engine import settings_live_apply as live

    assert live.FLAT_APPEARANCE_KEYS["accessibility.pause.move_enabled"] == live.HUD_PAUSE_LOOK


def test_the_row_is_unchecked_by_default_hidden_while_float_is_on_and_commits(tab, settings_manager):
    move = tab._pause_controls["move_enabled"]
    assert move.isChecked() is False and not tab._pause_rows["move_enabled"].isHidden()
    tab._pause_controls["float_enabled"].setChecked(True)
    assert tab._pause_rows["move_enabled"].isHidden()               # hidden, not merely disabled
    tab._pause_controls["float_enabled"].setChecked(False)
    assert not tab._pause_rows["move_enabled"].isHidden()
    move.setChecked(True)
    assert settings_manager.get("accessibility.pause.move_enabled") is True


# ---------------------------------------------------------------------------------------------------- the deadline


def test_the_deadline_arms_only_once_paused_is_fully_in_and_the_resume_disarms_it(mrig):
    m = mrig
    _real_timings(m)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    assert m.manager.paused_overlay._move_deadline is None                # still fading in: nothing armed
    step_fade(m.manager.paused_overlay._fade, PAUSED_FADE_MS)
    deadline = m.manager.paused_overlay._move_deadline
    assert deadline is not None and deadline.active
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    assert m.manager.paused_overlay._move_deadline is None and not deadline.active


def test_a_move_dips_paused_out_and_back_in_changing_its_spot_at_the_bottom_while_the_dim_stays(mrig):
    m = mrig
    _paused(m)
    m.manager.paused_overlay._move_deadline.fire()
    move = m.manager.paused_overlay._move
    seen = []
    for ms in range(0, MOVE_MS + 1, MOVE_MS // 24):
        _step(move, ms)
        if m.manager.paused_overlay._move is not None:
            seen.append(sorted(_scene(m))[0])
            assert _overlay(m) == {1.0}                             # the dim stays
    spots_by_opacity = [(spot, opacity) for spot, opacity in seen]
    assert min(opacity for _, opacity in spots_by_opacity) < 0.05   # fully out at the bottom
    before = [spot for spot, opacity in spots_by_opacity[:len(seen) // 2 - 1]]
    after = [spot for spot, opacity in spots_by_opacity[len(seen) // 2 + 1:]]
    assert set(before) == {0} and set(after) == {1}                 # the spot changes only at the bottom
    steps = [abs(b[1] - a[1]) for a, b in zip(seen, seen[1:])]
    assert max(steps) < 0.3                                         # a dip, never a cut
    assert _scene(m) == {(1, 1.0)}
    assert m.manager.paused_overlay._move_deadline.active                   # the next one is armed


def test_dark_displays_disarm_the_deadline_and_end_a_running_move_whole(mrig):
    # Audit, 14 Dec: the deadline ignored display power, so it fired with the displays off and ran a 2.4 s move.
    m = mrig
    _paused(m)
    owner = m.rig.engine.pause_owner
    owner.set_display_power(False, generation=1)
    assert m.manager.paused_overlay._move_deadline is None
    owner.set_display_power(True, generation=2)
    deadline = m.manager.paused_overlay._move_deadline
    assert deadline is not None and deadline.active                 # lit again: a fresh deadline
    deadline.fire()
    move = m.manager.paused_overlay._move
    _step(move, MOVE_MS * 3 // 5)                                    # past the bottom: at spot 1, coming back in
    assert all(opacity < 1.0 for _, opacity in _scene(m))
    owner.set_display_power(False, generation=3)
    assert m.manager.paused_overlay._move is None and m.manager.paused_overlay._move_deadline is None
    assert _scene(m) == {(1, 1.0)}                                  # whole, at the spot it reached
    owner.set_display_power(True, generation=4)
    assert m.manager.paused_overlay._move is None and m.manager.paused_overlay._move_deadline.active


def test_a_look_edit_during_a_move_keeps_the_dip(mrig):
    m = mrig
    _paused(m)
    m.manager.paused_overlay._move_deadline.fire()
    move = m.manager.paused_overlay._move
    _step(move, MOVE_MS * 2 // 5)                                    # eased: about half out
    dipped = _scene(m)
    assert all(opacity < 0.9 for _, opacity in dipped)
    _set(m, "text_opacity", 70)                                     # a live look edit mid-move
    assert _scene(m) == dipped                                      # no pop back to full
    _step(move, MOVE_MS)
    assert _scene(m) == {(1, 1.0)}


def test_a_display_that_joins_a_pause_shows_paused_where_the_others_do_and_takes_the_click(mrig):
    m = mrig
    _paused(m)
    _move(m)
    joined = m.manager.displays[-1]
    scene = joined.runtime.scene_controller
    resumable = scene.scene_root.property("pausedResumable")
    assert resumable is True and _scene(m) == {(1, 1.0)}
    scene.set_paused_spot(0, 1.0)                           # as a scene is built
    scene.set_paused_resumable(False)
    m.manager.paused_overlay.apply_look(joined)
    assert _scene(m) == {(1, 1.0)} and scene.scene_root.property("pausedResumable") is True


def test_five_moves_visit_every_quadrant_and_come_back_to_the_centre(mrig):
    m = mrig
    _paused(m)
    spots = []
    for _ in range(5):
        _move(m)
        spots.append(sorted(_scene(m)))
    assert spots == [[(1, 1.0)], [(2, 1.0)], [(3, 1.0)], [(4, 1.0)], [(0, 1.0)]]


def test_the_next_pause_starts_at_the_centre(mrig):
    m = mrig
    _paused(m)
    _move(m)
    _move(m)
    assert _scene(m) == {(2, 1.0)}
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    assert _scene(m) == {(2, 1.0)}                                  # still showing while it fades out
    fade = m.manager.paused_overlay._fade
    _step(fade, PULSE_MS + PAUSED_FADE_MS)
    assert _overlay(m) == {0.0} and _scene(m) == {(0, 1.0)}         # reset only once it is out of sight
    assert m.manager.paused_overlay._move_deadline is None


# ---------------------------------------------------------------------------------------------------- Float


def test_with_float_on_nothing_is_armed_and_a_due_deadline_moves_nothing(mrig):
    m = mrig
    _paused(m)
    _float(m, True)
    assert m.manager.paused_overlay._move_deadline is None
    m.manager.paused_overlay._move_due()                                  # a stray due while Float is on (unarmed)
    assert m.manager.paused_overlay._move is None and _scene(m) == {(0, 1.0)}
    _float(m, False)
    assert m.manager.paused_overlay._move_deadline.active                    # Float off: the moves resume


def test_float_switched_on_away_from_the_centre_brings_paused_home_first_then_floats(mrig):
    m = mrig
    _paused(m)
    _move(m)
    _move(m)
    assert _scene(m) == {(2, 1.0)}
    _float(m, True)
    assert m.manager.paused_overlay._move_deadline is None
    move = m.manager.paused_overlay._move
    assert move is not None                                         # one move home, faded
    floating = [root.findChild(__import__("PySide6.QtCore").QtCore.QObject, "pausedFloatAnimation")
                for root in _roots(m)]
    assert {anim.property("running") for anim in floating} == {False}   # Float waits for the centre
    _step(move, MOVE_MS)
    assert _scene(m) == {(0, 1.0)}
    assert {anim.property("running") for anim in floating} == {True}
    assert m.manager.paused_overlay._move is None and m.manager.paused_overlay._move_deadline is None


def test_float_waits_for_the_centre_in_the_scene():
    qml = QML.read_text(encoding="utf-8")
    block = qml[qml.index('objectName: "pausedFloatAnimation"'):qml.index("onRunningChanged:", qml.index(
        'objectName: "pausedFloatAnimation"'))]
    assert "displayScene.pausedSpot === 0" in block


@pytest.mark.parametrize("name", ["PAUSED_MOVE_INTERVAL_MS", "PAUSED_MOVE_MS"])
def test_the_timings_are_the_designed_ones(name):
    assert {"PAUSED_MOVE_INTERVAL_MS": 600_000, "PAUSED_MOVE_MS": 2400}[name] == getattr(paused_overlay, name)
