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
    assert step()[3:5] == (1.0, float(clock.FROST_STEPS))
    made.off()
    assert step()[3:5] == (0.0, 1.0)


def _shells(made, rows, *formations, stream=(0.0, 1.0, 0.0)):
    """``rows``: (x, y, z, radius, who); ``formations``: the rows that are one body."""
    joined = {slot: float(k + 1) for k, slots in enumerate(formations) for slot in slots}
    bubbles = tuple(float(v) for k, (x, y, z, r, who) in enumerate(rows) for v in (x, y, z, r, 1.0, 0.0, who, joined.get(k, -1.0)))
    clusters = tuple(float(v) for slots in formations for v in (len(slots), *slots, *(-1,) * (3 - len(slots))))
    return made.shells(bubbles, clusters, stream)


def _joined(rate: int, seconds: float, *, hits=(), speed=1.0):
    """How far the join of two that meet has frozen at each step after they met."""
    made, controls, waiting, said = clock.IceClock(), clock.IceControls(speed), sorted(hits), []
    apart, met = [(0, 0, 0, 1.0, 7), (2.2, 0, 0, 1.0, 9)], [(0, 0, 0, 1.0, 7), (1.9, 0, 0, 1.0, 9)]
    for rows, formations in ((apart, ()), (met, ((0, 1),))):
        for n in range(1, (1 if rows is apart else round(seconds * rate)) + 1):
            due = []
            while rows is met and waiting and waiting[0][0] <= n / rate + 1e-9:
                due.append(("kick", waiting.pop(0)[1]))
            made.advance(1.0 / rate, controls, True, 0.8, (0.5, 0.5, 0.5), tuple(due))
            said.append(_shells(made, rows, *formations)[1])
    assert said[0] == ()
    return [joins[0] for joins in said[1:]]


def test_a_join_freezes_from_the_contact_on_in_about_two_seconds_and_hits_help_it():
    calm, struck = (_joined(60, 4.0, hits=hits) for hits in ((), ((0.5, 1.0), (1.0, 1.0), (1.5, 1.0))))
    assert calm[0] == 0.0 and all(0.0 <= b - a < 0.05 for a, b in zip(struck, struck[1:]))      # it grows, it does not appear
    whole = [next(n for n, far in enumerate(said) if far >= 1.0) / 60 for said in (calm, struck)]
    assert 1.5 <= whole[1] < whole[0] <= 2.5
    assert next(n for n, far in enumerate(_joined(60, 4.0, speed=2.0)) if far >= 1.0) / 60 == pytest.approx(0.5 * whole[0], abs=0.05)
    assert _joined(30, 1.2, hits=((0.4, 1.0),))[-1] == pytest.approx(_joined(240, 1.2, hits=((0.4, 1.0),))[-1], abs=0.04)


def test_a_join_keeps_what_has_frozen_when_a_third_comes_and_one_born_joined_has_it():
    made, controls = clock.IceClock(), clock.IceControls()
    step = lambda: made.advance(1.0 / 60.0, controls, True, 0.8, (0.5, 0.5, 0.5))
    pair, third = [(0, 0, 0, 1.0, 7), (1.6, 0, 0, 1.0, 9)], (1.6, 2.2, 0, 1.0, 11)
    step()
    assert _shells(made, pair, (0, 1))[1] == (1.0, 0.0, 0.0)                    # the two came as one body
    step()
    assert _shells(made, [*pair, third], (0, 1))[1] == (1.0, 0.0, 0.0)
    # The third touches the second, whatever the rows' order: the old join is whole still, the new one begins.
    for n in range(30):
        step()
        joins = _shells(made, [(1.6, 1.9, 0, 1.0, 11), pair[1], pair[0]], (0, 1, 2))[1]
        assert joins[clock.PAIRS.index((1, 2))] == 1.0 and joins[clock.PAIRS.index((0, 2))] == 0.0
    assert 0.1 < joins[clock.PAIRS.index((0, 1))] < 0.5


@pytest.mark.parametrize("dt, passage, high", [(-0.1, 0.0, 0.0), (math.nan, 0.0, 0.0), (0.1, math.nan, 0.0), (0.1, 0.0, math.inf)])
def test_the_clock_refuses_time_that_goes_back_and_sound_that_is_no_number(dt, passage, high):
    with pytest.raises(ValueError):
        clock.IceClock().advance(dt, clock.IceControls(), True, passage, (0.0, 0.0, high))


def test_the_record_refuses_a_clock_of_another_length():
    from rendering.native.extruded_bubble_values import ice_values

    assert not any(np.any(value) for value in ice_values((), 25.0).values())
    with pytest.raises(ValueError):
        ice_values((0.0,) * (clock.NUMBERS + 1), 25.0)


def test_the_lumps_turn_on_from_where_they_are_when_their_pace_is_changed():
    made, angles = clock.IceClock(), []
    for pace in (1.0,) * 40 + (3.0,) * 40 + (0.0,) * 40:
        angles.append(made.advance(0.05, clock.IceControls(rotation=pace), True, 0.5, (0.5, 0.5, 0.5))[-1])
    steps = np.diff(angles)
    assert steps[:39] == pytest.approx(0.05) and steps[40:79] == pytest.approx(0.15) and steps[80:] == pytest.approx(0.0)
    assert steps.max() <= 0.15 + 1e-9                                                                    # no jump where it changes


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


def _turned(sphere, ways=(), stream=(0.0, 1.0, 0.0), **changes):
    """The way a bubble is turned from the light, as the renderer hands it to its frost."""
    from types import SimpleNamespace

    from rendering.native.extruded_bubble_values import _scene, away_from_light

    read = {**_parameters(ice=True, light_fixed=True, **changes), "scene3d_detail": "High"}
    return np.asarray(away_from_light(SimpleNamespace(bubbles=(*sphere, 1.0, 0.0, 7.0, -1.0), stream=stream, ice_ways=ways), _scene(read)["knobs"])[0], float)


def test_a_bubble_keeps_the_side_it_froze_on_while_it_passes_the_light_and_moving_the_light_moves_it():
    stream, made = (0.0, 1.0, 0.0), clock.IceClock()

    def side(y, **changes):
        ways, _joins = _shells(made, [(1.5, y, 0.5, 0.6, 7)], stream=stream)
        return _turned((1.5, y, 0.5, 0.6), ways, stream, **changes)

    right, left = [0.9, 1.0, 0.0, -0.9, -1.0, 0.0], [-0.9, 1.0, 0.0, 0.9, -1.0, 0.0]
    first = side(-6.0, light_direction=right)
    assert np.linalg.norm(first) == pytest.approx(1.0, abs=1e-5) and first[1] < -0.3                  # under a lit surface it is the bottom
    assert all(np.allclose(side(y, light_direction=right), first, atol=1e-6) for y in (-2.0, 0.5, 4.0, 7.5))
    other = side(0.5, light_direction=left)
    assert first[0] < -0.1 and other[0] > first[0] + 0.3


def test_the_record_holds_whole_rows_of_every_program_with_the_ice_and_without():
    """A program takes a field only when it is whole rows of its own: with the ice's columns or without them."""
    from core.visualizer_engine.extruded_bubble_native_schema import _capacities
    from rendering.native.extruded_bubble_program import program

    for variant in ((4, False, True), (4, False, True, "frost")):
        streams = [stream for stream in program(variant)["streams"] if stream.layout is not None]
        assert streams and all(4 * _capacities()[stream.field] % stream.layout.stride == 0 for stream in streams)


def test_a_part_at_nothing_is_not_in_the_program():
    from rendering.native.extruded_bubble_values import ice_parts

    assert ice_parts(_parameters(ice=False, frost=[0.2, 0.9])) == ()
    assert ice_parts(_parameters(ice=True, frost=[0.0, 0.0])) == ()
    assert ice_parts(_parameters(ice=True, frost=[0.0, 0.4])) == ("frost",)
    alone = {"ice": True, "frost": [0.0, 0.0], "light_type": "Sunlit Surface"}
    assert ice_parts(_parameters(**alone, ice_chunks=[0.0, 0.0], ice_sheet=0.0)) == ()
    assert ice_parts(_parameters(**alone, ice_chunks=[0.0, 0.3])) == ("lumps",)
    assert ice_parts(_parameters(**alone, ice_sheet=0.5)) == ("sheet",)
    # Without a surface there is nothing for a sheet to lie on.
    assert ice_parts(_parameters(**{**alone, "light_type": "Deep Light"}, ice_sheet=0.5)) == ()


def test_the_settings_reach_the_core_only_for_the_parts_that_are_drawn():
    """The core refuses a value no pass reads, so a part that is off hands on none."""
    from rendering.native.extruded_bubble_values import ice_look, ice_parts

    alone = {"ice": True, "frost": [0.0, 0.0], "light_type": "Sunlit Surface"}
    assert ice_look(_parameters(**alone)) == {}
    seen = {}
    for part, change in {"frost": {"frost": [0.0, 0.5]}, "sheet": {"ice_sheet": 0.5}, "lumps": {"ice_chunks": [0.2, 0.5]}}.items():
        read = _parameters(**{**alone, **change})
        assert ice_parts(read) == (part,)
        seen[part] = set(ice_look(read))
    assert all(seen.values()) and len(set.union(*seen.values())) == sum(map(len, seen.values()))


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


def test_the_sheet_and_the_lumps_leave_a_scene_without_them_alone():
    from rendering.native.extruded_bubble_program import program

    plain = program((4, False, True))
    for part, own, changed in (("sheet", {"sheet_map"}, {"backdrop", "shafts"}), ("lumps", {"ice_lumps"}, {"specks"})):
        iced = program((4, False, True, part))
        assert {entry.name for entry in iced["passes"]} - {entry.name for entry in plain["passes"]} == own
        before = {entry.name: entry for entry in plain["passes"]}
        assert {entry.name for entry in iced["passes"] if entry.name not in own and entry != before[entry.name] and "probe" not in entry.name} == changed
        # A field the program reads is not named as unread, and the other way round.
        assert set(plain["unread"]) >= set(iced["unread"]) and "ice_now" not in iced["unread"]
        assert ("ice_drift" in iced["unread"]) == (part != "lumps")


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

    def draw(music: float, identity: int | None = 3, steps: int = clock.FROST_STEPS, sphere=(0.0, 0.0, 6.0, 1.3), shells=None, joined=None, turned=0.0, **changes):
        """``shells``: (x, y, z, radius, identity) of several instead of the one; ``joined``: they are one body, and so far have
        its joins frozen."""
        revision = next(counter)
        evaluator.select(fixture)
        frame = evaluator.evaluate(4.0, {**base, **{_P + key: value for key, value in changes.items()}}, revision=revision)
        shown = studio_snapshot(frame, presentation, revision)
        held = shells if shells is not None else () if identity is None else ((*sphere, identity),)
        rows = tuple(float(v) for x, y, z, r, who in held for v in (x, y, z, r, 1.0, 0.0, who, -1.0 if joined is None else 1.0))
        clusters = () if joined is None else (float(len(held)), *(float(k) if k < len(held) else -1.0 for k in range(3)))
        state = replace(shown.logical.mode_state, bubbles=rows, clusters=clusters, wakes=b"", ice=(music, 0.0, 0.0, 1.0, float(steps), turned),
                        ice_ways=(), ice_joins=() if joined is None else (float(joined),) * 3)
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
def test_drawn_the_rime_grows_on_the_side_turned_from_the_light_and_never_past_it(drawn):
    """The half that faces the light stays clear however much there is; moving the light moves the frost."""
    lights = {"right": [1.0, 0.6, 0.0, -1.0, -0.6, 0.0], "left": [-1.0, 0.6, 0.0, 1.0, -0.6, 0.0]}
    sphere, scene = (0.0, 0.0, 6.0, 1.3), {"frost": (0.0, 1.0), "light_type": "Sunlit Surface", "light_fixed": True}
    shown = lambda music, light: drawn(music, sphere=sphere, light_direction=lights[light], **scene)
    bare = {light: shown(0.0, light) for light in lights}
    x, y, radius = _disc(bare["right"], drawn(0.0, None, light_direction=lights["right"], **scene))
    assert radius > 40
    inside = np.hypot(x, y) < 0.9
    ball = np.stack([x, -y, np.sqrt(np.maximum(1.0 - x * x - y * y, 0.0))], -1)
    sides = {light: _turned(sphere, light_direction=lights[light]) for light in lights}
    assert sides["right"][0] < -0.2 < 0.2 < sides["left"][0]
    for light, side in sides.items():
        shade, some = ball @ side, []                                        # 1 where it is turned from the light, -1 where it faces it
        for music in (0.3, 0.5, 0.7, 1.0):
            rime = shown(music, light)[..., 0] - bare[light][..., 0] > 30       # what is white is rime, the threads of light are blue
            some.append(rime[inside & (shade > 0.25)].mean())
            assert rime[inside & (shade < -0.25)].mean() < 0.03
        assert some[0] < some[1] < some[2] and some[3] > 0.6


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


def _reached(mask, start):
    """The places of ``mask`` that hang together with ``start``."""
    seen, edge = np.zeros_like(mask), [tuple(start)]
    while edge:
        row, column = edge.pop()
        if not (0 <= row < mask.shape[0] and 0 <= column < mask.shape[1]) or seen[row, column] or not mask[row, column]:
            continue
        seen[row, column] = True
        edge += [(row + a, column + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    return seen


_LIT = {"frost": (0.0, 1.0), "light_type": "Sunlit Surface", "light_fixed": True, "light_direction": [0.6, 1.0, 0.0, -0.6, -1.0, 0.0]}


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_nothing_that_was_frozen_is_lost_when_bubbles_meet(drawn):
    """Each shell keeps its own rime for life: just before the contact, just after it and with the join frozen."""
    first, second = (-0.75, 0.2, 6.0, 1.0, 5), (0.95, 0.2, 6.0, 0.72, 6)
    nearer = (0.62, *second[1:])
    frozen = lambda music, shells, joined: (drawn(music, shells=shells, joined=joined, **_LIT).sum(-1) - drawn(0.0, shells=shells, joined=joined, **_LIT).sum(-1)) > 60
    before = frozen(0.85, (first, second), None)
    alone = np.abs(drawn(0.0, shells=(first,), **_LIT) - drawn(0.0, None, **_LIT)).sum(-1) > 12
    columns = np.nonzero(alone.any(0))[0]
    kept = np.zeros_like(alone)
    kept[:, columns.min():round(columns.min() + 0.72 * (columns.max() - columns.min()))] = True        # the first shell, short of the groove
    assert before[kept].sum() > 1500
    for joined in (0.0, 0.5, 1.0):
        after = frozen(0.85, (first, nearer), joined)
        assert after[kept & before].mean() > 0.985


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_join_freezes_and_reaches_the_frozen_part_and_without_frost_there_is_none(drawn):
    shells = ((-0.7, 0.0, 6.0, 1.0, 45), (0.65, 0.2, 6.0, 0.72, 68))                                      # they meet away from the first one's cap
    bare = drawn(0.0, shells=shells, joined=1.0, **_LIT)
    assert np.array_equal(bare, drawn(0.0, shells=shells, joined=0.0, **_LIT))                          # no frost, no collar
    frozen = {joined: drawn(0.5, shells=shells, joined=joined, **_LIT).sum(-1) - bare.sum(-1) > 45 for joined in (0.0, 0.3, 1.0)}
    grown = {joined: (frozen[joined] & ~frozen[0.0]).sum() for joined in (0.3, 1.0)}
    assert 40 < grown[0.3] < grown[1.0]
    # One piece of ice: from the middle of the collar every step to the cap goes over ice.
    collar, cap = np.argwhere(frozen[1.0] & ~frozen[0.0]), np.argwhere(frozen[0.0])
    whole = _reached(frozen[1.0], collar[len(collar) // 2])
    assert whole[tuple(collar.T)].mean() > 0.8 and whole[tuple(cap.T)].mean() > 0.8


def _ball(drawn, shell):
    """A shell's middle and radius in the picture (pixels)."""
    seen = np.abs(drawn(0.0, shells=(shell,), **_LIT) - drawn(0.0, None, **_LIT)).sum(-1) > 12
    columns, rows = np.nonzero(seen.any(0))[0], np.nonzero(seen.any(1))[0]
    return np.array([columns[0] + columns[-1], rows[0] + rows[-1]]) / 2.0, (columns[-1] - columns[0] + rows[-1] - rows[0] + 2) / 4.0


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_join_freezes_all_round_as_a_narrow_strip(drawn):
    """Everywhere along the groove there is ice, and it is a strip of the smaller shell and no collar over a third of it."""
    first, second = (-0.8, 0.1, 6.0, 1.0, 5), (0.8, -0.1, 6.0, 1.0, 15)
    bare = drawn(0.0, shells=(first, second), joined=1.0, **_LIT).sum(-1)
    before, after = (drawn(0.5, shells=(first, second), joined=joined, **_LIT).sum(-1) - bare for joined in (0.0, 1.0))
    (a, one), (b, two) = _ball(drawn, first), _ball(drawn, second)
    apart = np.linalg.norm(b - a)
    way, at = (b - a) / apart, (apart * apart + one * one - two * two) / (2.0 * apart)
    y, x = np.mgrid[:bare.shape[0], :bare.shape[1]]
    along, across = (x - a[0]) * way[0] + (y - a[1]) * way[1] - at, (y - a[1]) * way[0] - (x - a[0]) * way[1]
    frozen, wide = [], []
    for place in np.linspace(-0.9, 0.9, 19) * np.sqrt(one * one - at * at):
        strip = (np.abs(across - place) < 1.0) & (np.abs(along) < 0.6 * two)
        frozen.append((strip & (np.abs(along) < 0.12 * two) & (after > 25)).any())
        wide.append((strip & (after - before > 25)).sum() / (4.0 * two))
    assert np.mean(frozen) > 0.9 and np.median(wide) < 0.27


_WHOS = (3, 6, 11, 14, 21, 30, 45, 68)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_rime_on_the_far_wall_is_seen_through_the_clear_side(drawn):
    """A bubble between the eye and the light is frozen on its far wall, and no bubble looks bare for that."""
    scene, seen = {"frost": (0.0, 1.0), "light_type": "Sunlit Surface", "light_fixed": True, "light_direction": [0.0, 0.0, 1.0, 0.0, 0.0, -1.0]}, []
    side, none = _turned((0.0, 0.0, 6.0, 1.3), light_direction=scene["light_direction"]), drawn(0.0, None, **scene)
    for who in _WHOS:
        bare = drawn(0.0, who, **scene)
        x, y, _radius = _disc(bare, none)
        deep = np.sqrt(np.maximum(1.0 - x * x - y * y, 0.0))
        near, far = (np.stack([x, -y, z], -1) @ side for z in (deep, -deep))
        behind = (np.hypot(x, y) < 0.85) & (near < 0.05) & (far > 0.6)                                    # clear in front, deep in the cap behind
        assert behind.sum() > 100
        seen.append(((drawn(0.8, who, **scene) - bare)[..., 0][behind] > 30).mean())
    assert np.median(seen) > 0.1


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_dim_rime_is_greyer_than_the_water_and_no_full_cap_ends_level(drawn):
    """Rime of the water's own colour with a level top under a high sun reads as water in a glass."""
    scene = {"frost": (0.0, 1.0), "light_type": "Sunlit Surface", "light_fixed": True, "light_direction": [0.0, 1.0, 0.0, 0.0, -1.0, 0.0]}
    none, level, greyer = drawn(0.0, None, **scene), [], []
    for who in _WHOS:
        bare, full = drawn(0.0, who, **scene), drawn(1.0, who, **scene)
        x, y, _radius = _disc(bare, none)
        rime, light = (full - bare).sum(-1) > 60, full.sum(-1)
        tops = np.array([y[rime[:, column], column].min() for column in np.nonzero(np.abs(x[0]) < 0.8)[0] if rime[:, column].any()])
        level.append(max((np.abs(tops - height) < 0.045).mean() for height in np.linspace(tops.min(), tops.max(), 60)))
        dim = rime & (np.hypot(x, y) < 0.8) & (light < np.percentile(light[rime], 30))
        greyer.append((full[dim][:, 0].mean() / full[dim][:, 2].mean()) / (bare[dim][:, 0].mean() / bare[dim][:, 2].mean()))
    assert max(level) < 0.48 and np.median(greyer) > 1.13                                                 # red over blue, beside the water's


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


def test_drawn_the_lumps_drift_in_the_water_turn_and_are_gone_at_nothing(drawn):
    alone = {"identity": None, "frost": (0.0, 0.0), "chunk_rotation": 1.0}
    none, some = drawn(1.0, ice_chunks=(0.0, 0.0), **alone), drawn(1.0, ice_chunks=(1.0, 1.0), **alone)
    lumps = np.abs(some - none).sum(-1) > 24
    assert 0.0005 < lumps.mean() < 0.25
    again, on = drawn(1.0, ice_chunks=(1.0, 1.0), **alone), drawn(1.0, ice_chunks=(1.0, 1.0), turned=9.0, **alone)
    # They turn where they are: what changes lies where lumps are, and with no time gone nothing does.
    moved = np.abs(on - some).sum(-1) > 24
    assert not np.any(np.abs(again - some).sum(-1) > 24) and moved.sum() > 0.05 * lumps.sum()
    either = np.abs(on - none).sum(-1) > 24
    assert (moved & ~(lumps | either)).sum() < 0.05 * moved.sum()


def test_drawn_the_sheet_lies_on_the_water_and_its_size_is_the_settings(drawn):
    alone = {"identity": None, "frost": (0.0, 0.0), "light_type": "Sunlit Surface", "light_fixed": True, "tilt": 0.1, "rays_enabled": False}
    bare = drawn(1.0, ice_sheet=0.0, **alone)
    little, much = (np.abs(drawn(1.0, ice_sheet=size, **alone) - bare).sum(-1) > 45 for size in (0.4, 1.0))
    assert much.sum() > 1.3 * little.sum() > 0
    # It is over the water, never below the eye's own level.
    assert much[-_SIZE[1] // 8:].mean() < 0.02 < much[:_SIZE[1] // 2].mean()
