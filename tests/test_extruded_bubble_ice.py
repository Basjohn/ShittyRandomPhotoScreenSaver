"""Extruded Bubble's ice (N6.8): frost creeps with the passage at any frame rate, gains ground with each hit and draws back
in quiet; a scene without it runs what it always ran.
"""
from __future__ import annotations

import math
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from core import extruded_ice as clock

_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module"
_P = "extruded_bubble_"


# --- the clock ------------------------------------------------------------------------------------------------------

def _run(rate: int, seconds: float, *, passage=lambda _t: 1.0, bands=lambda _t: (0.5, 0.5, 0.5), live=lambda _t: True, hits=(), speed=1.0):
    """What the clock says at each step, stepped ``rate`` times a second; ``hits``: (when, weight)."""
    made, controls, waiting, said = clock.IceClock(), clock.IceControls(speed), sorted(hits), []
    for n in range(1, round(seconds * rate) + 1):
        now, due = n / rate, []
        while waiting and waiting[0][0] <= now + 1e-9:
            due.append(("kick", waiting.pop(0)[1]))
        said.append(made.advance(1.0 / rate, controls, live(now), passage(now), bands(now), tuple(due)))
    return said


def test_the_frame_rate_changes_neither_the_frost_nor_the_sparkle():
    hits = ((0.5, 1.0), (1.2, 0.7), (2.1, 0.9))
    turn = lambda t: (0.4, 0.4, 0.9) if t > 1.0 + 1e-9 else (0.2, 0.2, 0.1)
    slow, fast = (_run(rate, 3.0, hits=hits, bands=turn)[-1] for rate in (30, 240))
    assert slow == pytest.approx(fast, rel=1e-2) and 0.1 < slow[0] < 0.9


def test_a_hit_moves_the_frost_forward_at_once_and_never_in_one_leap():
    calm, struck = (_run(60, 2.0, hits=hits) for hits in ((), ((1.0, 1.0),)))
    gained = [b[0] - a[0] for a, b in zip(calm, struck)]
    assert gained[59] == 0.0 and gained[75] > 0.05                          # a quarter of a second later it can be seen
    steps = [b[0] - a[0] for a, b in zip(struck, struck[1:])]
    assert max(steps) < 0.02 and min(steps) >= 0.0


def test_the_frost_draws_back_in_quiet_and_when_the_music_stops_and_slower_than_it_came():
    for ends in ({"passage": lambda t: 1.0 if t < 8.0 else 0.1}, {"live": lambda t: t < 8.0}):
        said = [numbers[0] for numbers in _run(60, 40.0, **ends)]
        assert said[479] > 0.6 and said[-1] < 0.15
        back = [a - b for a, b in zip(said[480:], said[481:])]
        assert min(back) >= 0.0 and max(back) < 0.004                       # no blink: seconds to go
    # A hit in a passage that asks for no more frost adds none.
    assert _run(60, 3.0, passage=lambda _t: 0.0, hits=((1.0, 1.0),))[-1][0] == 0.0


def test_the_highs_wake_the_sparkle_and_it_never_stands_still():
    quiet, bright = (_run(60, 2.0, bands=lambda _t, high=high: (0.5, 0.5, high))[-1] for high in (0.0, 1.0))
    assert quiet[1] == 0.0 < quiet[2] < bright[2] and 0.5 < bright[1] < 1.0
    assert _run(60, 2.0, live=lambda _t: False)[-1][2] == pytest.approx(quiet[2])


def test_freeze_speed_changes_the_pace_and_not_where_it_ends():
    slow, fast = (_run(60, 2.0, speed=speed)[-1][0] for speed in (0.5, 2.0))
    assert fast > 1.8 * slow > 0.0
    assert all(_run(30, 90.0, passage=lambda _t: 0.6, speed=speed)[-1][0] == pytest.approx(0.6, abs=0.01) for speed in (0.5, 2.0))


def test_the_frost_is_made_a_step_at_a_time_and_shown_only_when_it_is_whole():
    made, controls = clock.IceClock(), clock.IceControls()
    step = lambda dt=1.0 / 60.0: made.advance(dt, controls, True, 1.0, (0.5, 0.5, 0.5))
    said = [step() for _ in range(240)]
    due, shown = [numbers[4] for numbers in said], [numbers[3] for numbers in said]
    assert max(b - a for a, b in zip([0.0, *due], due)) <= 1.0 and due[-1] == clock.FROST_STEPS
    assert all(seen == 0.0 for seen, steps in zip(shown, due) if steps < clock.FROST_STEPS) and shown[-1] == 1.0
    assert 0.0 < max(b - a for a, b in zip(shown, shown[1:])) < 0.05                # it comes into sight, it does not appear
    # Another song starts the frost over, not what was made for it; ice that comes on again finds nothing made.
    made.reset()
    assert step()[3:] == (1.0, float(clock.FROST_STEPS))
    made.off()
    assert step()[3:] == (0.0, 1.0)


@pytest.mark.parametrize("dt, passage, high", [(-0.1, 0.0, 0.0), (math.nan, 0.0, 0.0), (0.1, math.nan, 0.0), (0.1, 0.0, math.inf)])
def test_the_clock_refuses_time_that_goes_back_and_sound_that_is_no_number(dt, passage, high):
    with pytest.raises(ValueError):
        clock.IceClock().advance(dt, clock.IceControls(), True, passage, (0.0, 0.0, high))


def test_the_record_refuses_a_clock_of_another_length():
    from rendering.native.extruded_bubble_values import ice_values

    assert not any(np.any(value) for value in ice_values(()).values())
    with pytest.raises(ValueError):
        ice_values((0.0,) * (clock.NUMBERS + 1))


def test_the_music_reaches_the_frost_through_the_products_own_frames():
    """The numbers are handed on from the simulation to the frame that is drawn; without the ice there are none."""
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.visualizer_replay.driver import load_clips, replay_clip

    song = load_clips()["representative_music_features"]

    def said(ice: bool):
        settings = {**frozen_visualizer_settings("extruded_bubble"), _P + "ice": ice}
        return [frame.mode_state.ice for frame in replay_clip(song, "extruded_bubble", settings=settings)["logical_series"]]

    assert not any(said(False))
    iced = said(True)
    assert all(iced) and iced[-1][0] > iced[0][0] and iced[-1][2] > iced[0][2]


# --- what the scene draws -------------------------------------------------------------------------------------------

def _parameters(**changes) -> dict:
    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.visualizer_mode_settings import mode_settings

    held = DEFAULT_SETTINGS["widgets"]["spotify_visualizer"]
    keys = {control.key for control in mode_settings("extruded_bubble").controls}
    return {**{key: held[key] for key in keys if key in held}, **{_P + key: value for key, value in changes.items()}}


def test_a_part_at_nothing_is_not_in_the_program():
    from rendering.native.extruded_bubble_values import ice_parts

    assert ice_parts(_parameters(ice=False, frost=[0.2, 0.9])) == ()
    assert ice_parts(_parameters(ice=True, frost=[0.0, 0.0])) == ()
    assert ice_parts(_parameters(ice=True, frost=[0.0, 0.4])) == ("frost",)


def test_the_program_without_ice_holds_nothing_of_it_and_with_it_only_its_bubbles_change():
    from rendering.native.extruded_bubble_program import program

    plain, iced = program((4, False, True)), program((4, False, True, "frost"))
    names = lambda made: [entry.name for entry in made["passes"]]
    assert not [name for name in names(plain) if "frost" in name] and "ice_now" in plain["unread"] and "ice_now" not in iced["unread"]
    assert [name for name in names(iced) if "frost" not in name] == names(plain)
    changed = {a.name for a, b in zip([entry for entry in iced["passes"] if "frost" not in entry.name], plain["passes"]) if a != b}
    assert changed == {"shells", "clusters"}
    # What is made for it is made as the steps come, and never again after the last.
    assert all(entry.trigger == "frost_step" for entry in iced["passes"] if "frost" in entry.name) and "frost_step" in plain["unread"]


def test_frosted_glass_is_clear_glass_whatever_atmosphere_says():
    from rendering.gl_programs.extruded_bubble_shade_glsl import EB_CLEAR_WHOLE
    from rendering.native.extruded_bubble_values import glass_atmosphere

    assert glass_atmosphere(_parameters(ice=False, atmosphere=0.0)) == 0.0
    assert glass_atmosphere(_parameters(ice=True, frost=[0.0, 0.5], atmosphere=0.0)) >= EB_CLEAR_WHOLE
    assert glass_atmosphere(_parameters(ice=True, frost=[0.0, 0.5], atmosphere=0.9)) == 0.9


# --- drawn ----------------------------------------------------------------------------------------------------------

_SIZE = (480, 270)


@pytest.fixture
def drawings(native_core):
    """Opens a drawing of its own: one bubble that stands before the eye, frozen as far as ``music`` (0 quiet .. 1 loud) has
    brought it, what is made for its frost made as far as ``steps``."""
    opened = []

    def opens():
        draw, close = _drawing()
        opened.append(close)
        return draw

    yield opens
    for close in opened:
        close()


@pytest.fixture
def drawn(drawings):
    return drawings()


def _drawing():
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    extent = tuple(map(float, _SIZE))
    capture, presentation = open_capture(*_SIZE), studio_presentation("extruded_bubble", extent, extent, (), dpr=1.0)
    evaluator, counter = ExtrudedBubbleStudioEvaluator(), iter(range(1, 1000))
    fixture = evaluator.fixtures()[0].id
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), _P + "ice": True, _P + "bead_chains": (0, 0), _P + "wake_trails": 0.0}

    def draw(music: float, identity: int | None = 3, steps: int = clock.FROST_STEPS, sphere=(0.0, 0.0, 6.0, 1.3), **changes):
        revision = next(counter)
        evaluator.select(fixture)
        frame = evaluator.evaluate(4.0, {**base, **{_P + key: value for key, value in changes.items()}}, revision=revision)
        shown = studio_snapshot(frame, presentation, revision)
        row = () if identity is None else (*sphere, 1.0, 0.0, float(identity), -1.0)
        state = replace(shown.logical.mode_state, bubbles=row, clusters=(), wakes=b"", ice=(music, 0.0, 0.0, 1.0, float(steps)))
        shown = replace(shown, logical=replace(shown.logical, mode_state=state))
        return np.asarray(capture.capture(shown, CaptureIdentity("extruded_bubble"), _SIZE, dpr=1.0))[..., :3].astype(int)

    return draw, capture.close


def _disc(with_, without):
    """Each pixel's place from the bubble's middle, in its radii."""
    rows, columns = np.nonzero(np.abs(with_ - without).sum(-1) > 12)
    left, right, top, bottom = columns.min(), columns.max(), rows.min(), rows.max()
    radius = 0.25 * (right - left + bottom - top + 2)
    y, x = np.mgrid[:with_.shape[0], :with_.shape[1]]
    return (x - 0.5 * (left + right)) / radius, (y - 0.5 * (top + bottom)) / radius, radius


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_rime_comes_from_the_side_it_is_told_and_only_with_the_music(drawn):
    left, right = (-90.0, 0.0), (90.0, 0.0)
    bare, none = drawn(0.0, frost=(0.0, 1.0), freeze_direction=left), drawn(0.0, None, frost=(0.0, 1.0))
    x, y, radius = _disc(bare, none)
    assert radius > 40
    # Before the music has brought any, there is none: the side it would come from makes no difference.
    assert np.array_equal(bare, drawn(0.0, frost=(0.0, 1.0), freeze_direction=right))
    inside, some = np.hypot(x, y) < 0.9, []
    for music in (0.3, 0.5, 0.7):
        off = np.abs(drawn(music, frost=(0.0, 1.0), freeze_direction=left) - bare).sum(-1) > 18
        some.append(off[inside].mean())
    assert some[0] < some[1] < some[2] and some[2] > 0.4
    grown = {side: np.abs(drawn(0.45, frost=(0.0, 1.0), freeze_direction=way) - bare).sum(-1) for side, way in (("left", left), ("right", right))}
    halves = {"left": inside & (x < -0.35), "right": inside & (x > 0.35)}
    assert grown["left"][halves["left"]].mean() > 2.0 * grown["right"][halves["left"]].mean()
    assert grown["right"][halves["right"]].mean() > 2.0 * grown["left"][halves["right"]].mean()


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_rime_keeps_to_the_glass_and_no_two_bubbles_show_the_same(drawn):
    none = drawn(0.0, None, frost=(0.0, 1.0))
    bare = drawn(0.0, frost=(0.0, 1.0))
    x, y, _radius = _disc(bare, none)
    away = np.hypot(x, y)
    frozen = drawn(1.0, frost=(0.0, 1.0))
    changed = np.abs(frozen - bare).sum(-1)
    assert (changed[away < 0.9] > 24).mean() > 0.3 and changed[away > 1.04].max() < 24          # no thorns on its outline, no glow round it
    # Two that differ in the thickness of their rime alone, its crystals and its edge the same, differ on less than a third.
    other = drawn(1.0, 4, frost=(0.0, 1.0))
    assert (np.abs(frozen - other).sum(-1)[away < 0.8] > 24).mean() > 0.45


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_frost_made_step_by_step_is_the_frost_made_at_once(drawings):
    """A step that no frame drew is made up for by the next; a scene opened late gets the whole of it."""
    at_once, by_steps = drawings()(1.0, frost=(0.0, 1.0)), drawings()
    half = by_steps(1.0, steps=clock.FROST_STEPS // 2, frost=(0.0, 1.0))
    for steps in (*range(clock.FROST_STEPS // 2 + 1, clock.FROST_STEPS - 6), clock.FROST_STEPS - 3, clock.FROST_STEPS):
        whole = by_steps(1.0, steps=steps, frost=(0.0, 1.0))
    assert np.abs(half - at_once).sum(-1).max() > 60 and np.array_equal(whole, at_once)
    # Switched off and on again it is made once more, from its first step.
    by_steps(1.0, frost=(0.0, 0.0))
    for steps in range(1, clock.FROST_STEPS + 1):
        whole = by_steps(1.0, steps=steps, frost=(0.0, 1.0))
    assert np.array_equal(whole, at_once)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_an_iced_bubble_at_the_lens_is_gone_like_any_other(drawn):
    """R-219 has no exception for ice: as large as it may be it fades, and before it fills half the picture it is gone."""
    none, high = drawn(1.0, None, frost=(0.0, 1.0)), []
    for radius in (0.8, 1.2, 1.7, 2.0, 2.6):
        rows = (np.abs(drawn(1.0, frost=(0.0, 1.0), sphere=(0.0, 0.0, 6.0, radius)) - none).sum(-1) > 12).any(1)
        high.append(float(rows.mean()))
    assert 0.15 < high[0] < high[1] < 0.45 and high[2:] == [0.0, 0.0, 0.0]
