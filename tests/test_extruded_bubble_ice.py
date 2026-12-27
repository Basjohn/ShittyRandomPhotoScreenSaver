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


def _rising(rate: int, pace: float, *, seconds: float = 40.0, speed=1.0, seen=0.0, start=-8.0, controls=None):
    """How far a bubble that rises ``pace`` units a second has frozen at each height, from ``start`` until it leaves at 8."""
    made, controls = clock.IceClock(), controls or clock.IceControls(speed)
    track = lambda point, way: max(0.0, (8.0 * (1.0 if way[1] > 0.0 else -1.0) - point[1]) / way[1])
    said = []
    for n in range(round(seconds * rate)):
        y = start + pace * n / rate
        if y > 8.0:
            break
        made.advance(1.0 / rate, controls, True, 0.8, (0.5, 0.5, 0.5))
        ways, _joins = made.shells((1.0, y, 0.0, 0.6, min(1.0, seen + n / rate), 0.0, 7.0, -1.0), (), (0.0, 1.0, 0.0), track)
        said.append((y, ways[3]))
    return said


def test_a_bubble_sets_out_clear_and_freezes_by_the_way_it_has_come():
    slow, fast = _rising(60, 1.0), _rising(60, 4.0)
    at = lambda said, height: min(said, key=lambda pair: abs(pair[0] - height))[1]
    for said in (slow, fast):
        far = [grown for _y, grown in said]
        assert far[0] == 0.0 and far == sorted(far) and max(b - a for a, b in zip(far, far[1:])) < 0.02
        assert at(said, 4.0) == 1.0 and 0.2 < at(said, -4.0) < 0.8                      # whole well before the surface, and seen to grow
    assert all(at(slow, y) == pytest.approx(at(fast, y), abs=0.02) for y in (-6.0, -3.0, 0.0))        # whatever the stream's speed
    assert at(_rising(30, 1.0), -3.0) == pytest.approx(at(slow, -3.0), abs=0.02)                        # and the step's length
    assert at(_rising(60, 1.0, speed=2.0), -6.0) == pytest.approx(2.0 * at(slow, -6.0), rel=0.05)      # Freeze Speed has its part
    # One that was there from the first is as old as its place; one that sets out half-way up starts clear and is whole too.
    assert _rising(60, 1.0, seen=1.0, start=-3.0)[0][1] == pytest.approx(at(slow, -3.0), abs=0.02)
    late = _rising(60, 1.0, start=0.0)
    assert late[0][1] == 0.0 and late[-1][1] == 1.0


def test_a_bubble_that_is_carried_back_never_thaws():
    made, controls = clock.IceClock(), clock.IceControls()
    said = []
    for y in (-8.0, -6.0, -4.0, -5.5, -7.0, -7.0, -5.0):
        made.advance(0.1, controls, True, 0.8, (0.5, 0.5, 0.5))
        said.append(made.shells((0.0, y, 0.0, 0.6, 0.5, 0.0, 7.0, -1.0), (), (0.0, 1.0, 0.0), lambda _p, _w: 16.0)[0][3])
    assert said == sorted(said) and said[2] == said[3] == said[5] < said[6]


def test_grows_on_the_way_says_how_much_of_the_frost_a_bubble_has_yet():
    from types import SimpleNamespace

    from rendering.native.extruded_bubble_values import grown_on_the_way

    state = SimpleNamespace(bubbles=(0.0,) * 24, ice_ways=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 0.0, 0.0, 0.0, 1.0))
    has = lambda share: list(grown_on_the_way(state, _parameters(ice=True, frost_grows=share)))
    assert has(0.0) == [1.0, 1.0, 1.0]                                             # as all the others, however young
    assert has(1.0) == [0.0, 0.5, 1.0] and has(0.5) == [0.5, 0.75, 1.0]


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


def _spot(**changes):
    from rendering.native.extruded_bubble_values import _scene

    return np.asarray(_scene({**_parameters(ice=True, light_fixed=True, **changes), "scene3d_detail": "High"})["knobs"]["light_source"], float)


def test_a_bubble_keeps_the_side_it_froze_on_while_it_passes_the_light_and_moving_the_light_moves_it():
    stream, made = (0.0, 1.0, 0.0), clock.IceClock()

    def side(y, **changes):
        ways, _joins = _shells(made, [(1.5, y, 0.5, 0.6, 7)], stream=stream)
        return _turned((1.5, y, 0.5, 0.6), ways, stream, **changes)

    right, left = [0.9, 1.0, 0.0, -0.9, -1.0, 0.0], [-0.9, 1.0, 0.0, 0.9, -1.0, 0.0]
    first = side(-6.0, light_direction=right)
    assert np.linalg.norm(first) == pytest.approx(1.0, abs=1e-5)
    assert all(np.allclose(side(y, light_direction=right), first, atol=1e-6) for y in (-2.0, 0.5, 4.0, 7.5))
    other = side(0.5, light_direction=left)
    assert first[0] < 0.0 < other[0]


def test_the_ice_climbs_the_side_opposite_the_sun_and_never_the_top():
    """Also beside the sun and over it, in front of it and behind: the surface lights every bubble from above."""
    from rendering.gl_programs.extruded_bubble_frost import FROST_LEAN

    light = [0.9, 1.0, 0.0, -0.9, -1.0, 0.0]
    spot = _spot(light_direction=light)
    for x in (-6.0, 0.0, 6.0):
        for y in (-6.0, 0.0, 6.0, 12.0):
            for z in (-20.0, -5.0, 5.0):
                away, past = _turned((x, y, z, 0.6), light_direction=light), np.array([x, 0.0, z]) - spot * (1.0, 0.0, 1.0)
                assert away[1] <= -math.cos(FROST_LEAN) + 1e-5, (x, y, z)
                assert away[[0, 2]] @ past[[0, 2]] == pytest.approx(np.linalg.norm(away[[0, 2]]) * np.linalg.norm(past), rel=1e-4)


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

    def opens(size=_SIZE):
        draw, close = _drawing(size)
        opened.append(close)
        return draw

    yield opens
    for close in opened:
        close()


@pytest.fixture
def drawn(drawings):
    return drawings()


def _drawing(size=_SIZE):
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    extent = tuple(map(float, size))
    capture, presentation = open_capture(*size), studio_presentation("extruded_bubble", extent, extent, (), dpr=1.0)
    evaluator, counter = ExtrudedBubbleStudioEvaluator(), iter(range(1, 1000))
    fixture = evaluator.fixtures()[0].id
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), _P + "ice": True, _P + "bead_chains": (0, 0), _P + "wake_trails": 0.0}

    def draw(music: float, identity: int | None = 3, steps: int = clock.FROST_STEPS, sphere=(0.0, 0.0, 6.0, 1.3), shells=None, joined=None, grown=None, gone=0.0, turned=0.0, travel=None, beads=None, wakes=b"", course=b"", **changes):
        """``shells``: (x, y, z, radius, identity) of several instead of the one; ``joined``: they are one body, and so far have
        its joins frozen; ``grown``: how far each has frozen on its way; ``gone``: how much of them
        has dissolved at the surface."""
        revision = next(counter)
        evaluator.select(fixture)
        frame = evaluator.evaluate(4.0, {**base, **{_P + key: value for key, value in changes.items()}}, revision=revision)
        shown = studio_snapshot(frame, presentation, revision)
        held = shells if shells is not None else () if identity is None else ((*sphere, identity),)
        rows = tuple(float(v) for x, y, z, r, who in held for v in (x, y, z, r, 1.0 - gone, 0.0, who, -1.0 if joined is None else 1.0))
        clusters = () if joined is None else (float(len(held)), *(float(k) if k < len(held) else -1.0 for k in range(3)))
        state = replace(shown.logical.mode_state, bubbles=rows, clusters=clusters, wakes=wakes, ice=(music, 0.0, 0.0, 1.0, float(steps), turned),
                        ice_ways=() if grown is None else tuple(float(v) for (x, y, z, *_), far in zip(held, grown) for v in (x, 0.0, z, far)), dissolved=(float(gone), 1.0) * len(held) if gone else (), ice_joins=() if joined is None else (float(joined),) * 3)
        if beads is not None:                                     # how far the chains of beads have, all of them there
            state = replace(state, microbubble_travel=float(beads), chain_activity=1.0)
        if travel is not None:                                    # how far the stream has come, and what Drift has done until then
            state = replace(state, travel=float(travel), ice_course=course)
        shown = replace(shown, logical=replace(shown.logical, mode_state=state))
        return np.asarray(capture.capture(shown, CaptureIdentity("extruded_bubble"), size, dpr=1.0))[..., :3].astype(int)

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
def test_drawn_a_bubble_freezes_on_its_way_from_bare_glass_to_what_the_passage_gives(drawn):
    """Alone and as one body: more ice the farther it has come, no bowl that comes at once, nothing of it with the setting at 0."""
    pair = [(-0.8, 0.0, 6.0, 1.0, 3), (0.8, 0.0, 6.0, 1.0, 11)]
    for shape in ({}, {"shells": pair, "joined": 1.0}):
        many = len(shape.get("shells", (0,)))
        scene = {"frost": (0.0, 0.8), "light_type": "Sunlit Surface", "light_fixed": True, **({} if shape else {"shells": [(0.0, 0.0, 6.0, 1.3, 3)]}), **shape}
        at = lambda far, share=1.0: drawn(1.0, grown=(far,) * many, frost_grows=share, **scene)
        whole, bare = at(1.0), at(0.0)
        assert np.array_equal(at(0.0, 0.0), whole) and np.array_equal(drawn(1.0, **scene), whole)
        ice = [int((np.abs(at(far) - bare).sum(-1) > 30).sum()) for far in (0.2, 0.4, 0.6, 0.8, 1.0)]
        assert ice[0] < 0.2 * ice[-1] and ice[-1] > 2000, ice
        assert all(0.0 <= b - a < 0.55 * ice[-1] for a, b in zip(ice, ice[1:])), ice


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_rime_grows_on_the_side_turned_from_the_light_and_never_past_it(drawn):
    """What faces the sun or the surface over it stays clear however much there is; moving the light moves the frost."""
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
        shade, some = np.maximum(ball @ side, ball @ (0.0, -1.0, 0.0)), []   # 1 where it is turned from sun or surface, -1 where it faces both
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


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_deep_in_a_large_balls_bowl_water_still_shows_between_the_twigs(drawings):
    """Far behind its edge a tall bowl is twigs with water between them, not one sheet; a small ball's is closed as ever, and
    neither is bare."""
    draw, light = drawings((1280, 720)), [0.0, 0.7, -1.0, 0.0, -0.7, 1.0]                  # the sun behind it: the bowl is turned to the eye
    scene = {"frost": (0.0, 1.0), "light_type": "Sunlit Surface", "light_fixed": True, "light_direction": light}

    def water(sphere, who):
        """The share of the deep of the bowl that is the same whatever the rime's colour: no ice stands there."""
        x, y, _radius = _disc(draw(0.0, who, sphere=sphere, **scene), draw(0.0, None, **scene))
        ball = np.stack([x, -y, np.sqrt(np.maximum(1.0 - x * x - y * y, 0.0))], -1)
        side = _turned(sphere, light_direction=light)
        assert side[2] > 0.5
        deep = (np.hypot(x, y) < 0.75) & (np.maximum(ball @ side, ball @ (0.0, -1.0, 0.0)) > math.cos(0.60))
        pale, dark = (draw(1.0, who, sphere=sphere, rime_colour=[level] * 3 + [255], **scene).sum(-1) for level in (255, 0))
        ice = (pale - dark)[deep]
        assert deep.sum() > 100 and np.median(ice) > 60
        return (ice < 0.25 * np.median(ice)).mean()

    for who in (3, 4, 11):
        opened, closed = (water((0.0, -0.3, 6.0, radius), who) for radius in (1.3, 0.25))
        assert 0.02 < opened < 0.40 and closed < 0.01, (who, opened, closed)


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
