"""Extruded Bubble's ice scene (N6.8): the ice sheet on the water, the lumps that drift under it and the dust they and the bubbles
leave, each only where it is switched on, and what is drawn of them.
"""
from __future__ import annotations

import math
import os

import numpy as np
import pytest

from core import extruded_ice as clock
from tests.test_extruded_bubble_ice import _MODULE, _SIZE, _parameters, drawings, drawn  # noqa: F401  (the fixtures)


def test_the_lumps_turn_on_from_where_they_are_when_their_pace_is_changed():
    made, angles = clock.IceClock(), []
    for pace in (1.0,) * 40 + (3.0,) * 40 + (0.0,) * 40:
        angles.append(made.advance(0.05, clock.IceControls(rotation=pace), True, 0.5, (0.5, 0.5, 0.5))[-1])
    steps = np.diff(angles)
    assert steps[:39] == pytest.approx(0.05) and steps[40:79] == pytest.approx(0.15) and steps[80:] == pytest.approx(0.0)
    assert steps.max() <= 0.15 + 1e-9                                                                    # no jump where it changes


def test_a_part_of_the_scene_at_nothing_is_not_in_the_program():
    from core.extruded_ice import ice_parts

    alone = {"ice": True, "frost": [0.0, 0.0], "light_type": "Sunlit Surface"}
    assert ice_parts(_parameters(**alone, ice_chunks=[0.0, 0.0], ice_sheet=0.0)) == ()
    assert ice_parts(_parameters(**alone, ice_chunks=[0.0, 0.3])) == ("lumps",)
    assert ice_parts(_parameters(**alone, ice_sheet=0.5)) == ("sheet",)
    assert ice_parts(_parameters(**alone, ice_dust=0.5)) == ("dust",)
    # Without a surface there is nothing for a sheet to lie on.
    assert ice_parts(_parameters(**{**alone, "light_type": "Deep Light"}, ice_sheet=0.5)) == ()


def test_the_settings_reach_the_core_only_for_the_parts_that_are_drawn():
    """The core refuses a value no pass reads, so a part that is off hands on none."""
    from core.extruded_ice import ice_parts
    from rendering.native.extruded_bubble_values import ice_look

    alone = {"ice": True, "frost": [0.0, 0.0], "light_type": "Sunlit Surface"}
    assert ice_look(_parameters(**alone)) == {}
    seen = {}
    for part, change in {"frost": {"frost": [0.0, 0.5]}, "sheet": {"ice_sheet": 0.5}, "lumps": {"ice_chunks": [0.2, 0.5]},
                         "dust": {"ice_dust": 0.5}}.items():
        read = _parameters(**{**alone, **change})
        assert ice_parts(read) == (part,)
        seen[part] = set(ice_look(read))
    assert seen.pop("dust") == seen["lumps"]                    # one block of the shaders, theirs
    assert all(seen.values()) and len(set.union(*seen.values())) == sum(map(len, seen.values()))


def test_the_sheet_and_the_lumps_leave_a_scene_without_them_alone():
    from rendering.native.extruded_bubble_program import program

    plain = program((4, False, True))
    for part, own, changed in (("sheet", {"ice_masses", "sheet_map", "sheet_light", "kelp_edges"}, {"backdrop", "shafts", "specks"}), ("lumps", {"ice_lumps", "ice_water", "ice_troughs", "kelp_edges"}, {"specks"}),
                               ("dust", {"ice_wakes"}, set())):
        iced = program((4, False, True, part))
        assert {entry.name for entry in iced["passes"]} - {entry.name for entry in plain["passes"]} == own
        before = {entry.name: entry for entry in plain["passes"]}
        assert {entry.name for entry in iced["passes"] if entry.name not in own and entry != before[entry.name] and "probe" not in entry.name} == changed
        # A field the program reads is not named as unread, and the other way round.
        assert set(plain["unread"]) >= set(iced["unread"]) and "ice_now" not in iced["unread"]
        assert "ice_drift" not in iced["unread"]                                 # each of them goes with the stream
        assert ("ice_wakes" in iced["unread"]) == (part != "dust")
    assert "ice_dust" in {entry.name for entry in program((4, False, True, "lumps", "dust"))["passes"]}


@pytest.mark.parametrize("iced", [(), ("dust",), ("sheet", "lumps", "dust")])
def test_the_soft_tails_are_a_draw_of_their_own_beside_the_wake_trails(iced):
    from rendering.native.extruded_bubble_program import program

    plain, tailed = (program((4, False, True, *own, *iced)) for own in ((), ("soft_tails",)))
    assert [entry for entry in tailed["passes"] if entry.name != "soft_tails"] == plain["passes"]
    assert len(tailed["passes"]) == len(plain["passes"]) + 1 and "soft_tails" in plain["unread"]
    assert not {"soft_tails", "soft_tails_floats", "soft_tail_instances"} & set(tailed["unread"])


def _leaving(*bubbles, clusters=(), breathing=(0.2, 0.6)):
    """The rows of the bubbles that leave dust, (x, y, z, radius drawn, swell, who, cluster) each."""
    from types import SimpleNamespace

    from rendering.gl_programs.extruded_bubble_scene import bubble_instances, cluster_instances
    from rendering.native.extruded_bubble_values import ice_wakes

    records = tuple(float(v) for x, y, z, r, swell, who, cluster in bubbles for v in (x, y, z, r, 1.0, swell, who, cluster))
    state = SimpleNamespace(bubbles=records, clusters=clusters, leans=(), parameters=_parameters(breathing=list(breathing), small_pulse=[0.1, 0.2]))
    return state, bubble_instances(records), cluster_instances(records, clusters), ice_wakes


def test_a_bubbles_trail_does_not_beat_with_the_music_nor_slide_as_it_nears_the_eye():
    state, shells, clusters, rows = _leaving((1.0, 2.0, 3.0, 1.0, 0.0, 7, -1))
    calm = rows(state, shells, clusters)[0]
    loud_state, loud_shells, _none, _ = _leaving((1.0, 2.0, 3.0, 1.6, 0.6, 7, -1))
    loud = rows(loud_state, loud_shells, clusters)[0]
    assert loud[:5] == pytest.approx(calm[:5]) and loud[6] > calm[6]        # its trail stands, only what the bubble covers changes
    assert calm[3] < 1.0                                                    # and it starts well inside the bubble's full size
    near = shells.copy()
    near[:, (3, 7)] *= 0.5                                                  # held small before the eye
    held = rows(state, near, clusters)[0]
    assert held[:5] == pytest.approx(calm[:5]) and held[7] == pytest.approx(0.5) and calm[7] == pytest.approx(1.0)


def test_bubbles_that_are_one_body_keep_their_trails():
    state, shells, clusters, rows = _leaving((0.0, 0.0, 0.0, 1.0, 0.0, 1, 5.0), (3.0, 0.0, 0.0, 0.4, 0.0, 9, -1), (1.2, 0.0, 0.0, 0.7, 0.0, 2, 5.0),
                                             clusters=(2.0, 0.0, 2.0, -1.0))
    found = rows(state, shells, clusters)
    assert found[:, 4].tolist() == [1.0, 9.0, 2.0] and found[:, 0] == pytest.approx([0.0, 3.0, 1.2]) and (found[:, 5] == 1.0).all()


def test_a_bubble_is_held_as_small_as_its_scene_says():
    from rendering.native.extruded_bubble_shelf import held_small

    row = np.zeros((1, 8), np.float32)
    row[0, 2], row[0, 3], row[0, 7] = -2.0, 1.5, 1.5
    wide = [float(held_small(row, (0.0, 0.0, 0.0), 0.5, widest=share)[0, 3]) for share in (0.2, 0.3)]
    assert wide[0] < wide[1] <= 0.3 * 2.0 * 0.5 * 1.001


def test_where_one_leads_a_small_bubble_near_the_eye_is_never_larger_than_it():
    from rendering.native.extruded_bubble_shelf import held_small

    rows = np.zeros((2, 8), np.float32)
    rows[:, 2], rows[:, 3], rows[:, 7] = (-15.0, -3.0), (3.0, 1.0), (3.0, 1.0)
    alike, led = (held_small(rows, (0.0, 0.0, 0.0), 0.55, widest=0.36, **more)[:, 3] / -rows[:, 2] for more in ({}, {"leads": 3.0}))
    assert alike[1] > alike[0] and led[1] < 0.6 * led[0] and led[0] == pytest.approx(alike[0])


def _seen_from(at, *, held=0.36, leads=0.0):
    from widgets.spotify_visualizer.extruded_bubble_lens import Eye

    return Eye(at, (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), 0.9, 0.5, 3.0, 1.0, held, leads)


def test_joining_changes_neither_the_size_nor_the_place_of_a_bubble_near_the_eye():
    """A joined one was held by another rule than one alone, and pulled together: near the eye it snapped to another size."""
    from rendering.gl_programs.extruded_bubble_scene import bubble_instances, cluster_instances
    from rendering.native.extruded_bubble_values import _held_small

    none = np.zeros((0, 50), np.float32)
    for swell in (0.0, 0.6):                                                # at rest and on a beat
        def records(cluster):
            return tuple(float(v) for v in (0.0, 0.0, -4.0, 2.0 * (1.0 + swell), 1.0, swell, 7, cluster, 1.9, 0.3, -5.0, 1.2 * (1.0 + swell), 1.0, swell, 8, cluster))

        apart, _no, _tails = _held_small(_seen_from((0.0, 0.0, 0.0)), bubble_instances(records(-1.0)), none, none)
        _no, joined, _tails = _held_small(_seen_from((0.0, 0.0, 0.0)), none, cluster_instances(records(3.0), (2.0, 0.0, 1.0, -1.0)), none)
        assert apart[0, 3] < 0.8 * records(-1.0)[3]
        for k, alone in enumerate(apart):
            assert joined[0, 4 * k:4 * k + 4] == pytest.approx(alone[:4]) and joined[0, 19 + k] == pytest.approx(alone[7])


def test_a_tail_is_as_narrow_as_its_bubble_is_drawn():
    from core.constants.extruded_bubble_world import WAKE_RADIUS, WAKE_STRIDE
    from rendering.gl_programs.extruded_bubble_scene import CLUSTER_FLOATS, bubble_instances
    from rendering.gl_programs.extruded_bubble_scene import eye_of
    from rendering.native.extruded_bubble_values import _held_small

    eye = eye_of(_parameters(ice=True, light_type="Sunlit Surface", ice_sheet=0.5, emission_geometry="SCENE"), 16.0 / 9.0, 1.0)
    near = np.asarray(eye.at) - 4.0 * np.asarray(eye.back)
    shells = bubble_instances(tuple(float(v) for v in (*near, 2.0, 1.0, 0.0, 7, -1)))
    wakes = np.zeros((1, WAKE_STRIDE), np.float32)
    wakes[0, :3], wakes[0, (3, 7, WAKE_RADIUS)] = near, 2.0
    held, _none, tail = _held_small(eye, shells, np.zeros((0, CLUSTER_FLOATS), np.float32), wakes)
    assert held[0, 3] < 0.9 * shells[0, 3]
    assert tail[0, (3, 7, WAKE_RADIUS)] == pytest.approx(held[0, 3])


def test_only_the_ice_scene_holds_its_beads_and_ends_its_strings_under_the_floes():
    from rendering.native.extruded_bubble_values import beads_under_ice

    ice = {"ice": True, "light_type": "Sunlit Surface"}
    for other in ({}, {**ice, "ice_dust": 0.8, "frost": [0.0, 0.5]}, {**ice, "ice": False, "ice_sheet": 0.9}):
        assert not any(beads_under_ice(_parameters(**other), 0.5))
    begins, gone, wide = beads_under_ice(_parameters(**ice, ice_sheet=0.9), 0.5)
    assert begins < gone < 9.0 and wide > 0.0
    # Lumps without floes: the beads are held before the eye, and go up as far as the water does.
    begins, gone, wide = beads_under_ice(_parameters(**ice, ice_chunks=[0.2, 0.5]), 0.5)
    assert min(begins, gone) > 9.0 and wide > 0.0


def test_lumps_and_bubbles_have_ways_of_their_own_and_leave_the_middle_free():
    """Each kind keeps to every other of the ways round the stream, as evenly spread over it as it was drawn."""
    drawn_ = np.random.default_rng(7).uniform(-14.0, 14.0, (4000, 2))
    drawn_ = drawn_[np.hypot(*drawn_.T) < 14.0]
    kinds = [np.array([clock.own_way(u, v, lumps) for u, v in drawn_]) for lumps in (False, True)]
    for kind in kinds:
        out = np.hypot(*kind.T)
        assert out.min() >= clock.MIDDLE - 1e-9
        inner = (out < math.sqrt(0.5 * 14.0 ** 2 + clock.MIDDLE ** 2)).mean()
        assert inner == pytest.approx(0.5, abs=0.05)
    # A body half a unit wide that goes where one kind goes meets hardly one of the other's lanes.
    apart = np.array([np.hypot(*(kinds[1] - place).T).min() for place in kinds[0]])
    assert np.median(apart) > 1.0


def _voyage(seconds=90.0, seed=11, see=None, every=8, **changes):
    """The simulation of a scene with an order, step by step after it has begun: its bubbles at each quarter of a second (``every``
    so many steps), or what ``see`` makes of it."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput

    controls = ExtrudedBubbleControls(**{**dict(large_count=(6.0, 9.0), mid_count=(30.0, 40.0), large_size=1.75, small_size=0.75, size_variety=1.0, collision_scope="off",
                                                stream_path=(-1.0, -0.78, 0.0, 1.0, 0.78, 0.0), emission_geometry="SCENE", surface_scene=True,
                                                stream_speed=(0.1, 0.2), led=True), **changes})
    made, seen = ExtrudedBubbleSimulation(seed), []
    for step in range(round(seconds * 30)):
        beat = 0.5 + 0.4 * math.sin(step / 30.0)
        made.advance(MusicInput(1.0 / 30.0, True, beat, body_bands=(beat, 0.5 * beat, 0.4 * beat)), controls)
        if step % every == 0:
            there = [(b.ident, b.large, b.x, b.y, b.z, b.radius) for b in made._bubbles if b.popping < 0 and not b.leaving]
            seen.append(there if see is None else see(made, there))
    return seen


def test_one_bubble_leads_through_the_middle_distance_and_there_is_always_a_next():
    along = np.array([1.0 * 18.0, 0.78 * 8.0, 0.0])
    along /= np.linalg.norm(along)
    alone, sizes = 0, []
    for bubbles in _voyage():
        large = sorted(((r, np.array([x, y, z])) for _who, is_large, x, y, z, r in bubbles if is_large), key=lambda b: -b[0])
        leads = [place for r, place in large if r == pytest.approx(large[0][0])]
        others = [r for r, _place in large[len(leads):]]
        assert not others or max(others) <= 0.6 * large[0][0]
        assert all(np.linalg.norm(place - along * (place @ along)) < 5.5 for place in leads)     # the other large ones set out 6.4 beside it and more
        assert sum(abs(place @ along) < 10.0 for place in leads) <= 2
        alone += any(abs(place @ along) < 9.0 for place in leads)
        sizes.append(large[0][0])
    assert np.ptp(sizes) < 1e-6 and alone > 0.85 * len(sizes)                 # the same size at any time, and nearly always in sight


def _switched(first, then, *, seconds=30.0, after=60.0, seed=11):
    """A voyage whose bubble that leads is switched while they are under way: what is there just before, just after, and to the end."""
    from dataclasses import replace

    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput

    controls = ExtrudedBubbleControls(large_count=(6.0, 9.0), mid_count=(30.0, 40.0), large_size=1.75, small_size=0.75, size_variety=1.0, collision_scope="off",
                                      stream_path=(-1.0, -0.78, 0.0, 1.0, 0.78, 0.0), emission_geometry="SCENE", surface_scene=True, stream_speed=(0.1, 0.2), lumps=0.42)
    made, seen = ExtrudedBubbleSimulation(seed), []
    for step in range(round((seconds + after) * 30)):
        made.advance(MusicInput(1.0 / 30.0, True, 0.5, body_bands=(0.5, 0.25, 0.2)), replace(controls, led=first if step < seconds * 30 else then))
        seen.append({b.ident: (b.large, np.array([b.x, b.y, b.z]), b.radius, b.alpha) for b in made._bubbles if b.popping < 0 and not b.leaving})
    at = round(seconds * 30)
    return seen[at - 1], seen[at], seen[at:]


def _a_leaders_size():
    from widgets.spotify_visualizer.extruded_bubble_simulation import LEADS

    return pytest.approx(1.75 * LEADS)


@pytest.mark.parametrize("first", [True, False])
def test_switching_the_leader_moves_no_bubble_that_is_under_way(first):
    before, after, _rest = _switched(first, not first, after=0.1)
    stay = before.keys() & after.keys()
    assert len(stay) >= len(before) - 2 and len(after) <= len(before) + 2                # one step's comings and goings, no new water
    for who in stay:
        (_, was, size, seen), (_, now, still, shown) = before[who], after[who]
        assert np.linalg.norm(now - was) < 0.4 and still == size and abs(shown - seen) < 0.2


def test_switched_off_the_last_that_led_goes_its_way_and_none_follows_and_switched_on_the_next_comes():
    size = _a_leaders_size()
    led = lambda bubbles: {who for who, (large, _at, radius, _a) in bubbles.items() if large and radius == size}
    before, _after, rest = _switched(True, False)
    assert led(before) and led(rest[0]) >= led(before) and not set().union(*map(led, rest)) - led(before)
    assert not led(rest[-1]) and sum(large for large, *_ in rest[-1].values()) >= 3       # the others go on coming
    before, _after, rest = _switched(False, True)
    assert not led(before) and led(rest[-1]) and len(set().union(*map(led, rest))) >= 2    # and there is always a next


def _covers(made, there):
    """How many bubbles of a like size, or a bubble and a lump, stand before one another as the scene's home view sees them."""
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LumpsUnderWay

    places, half = LumpsUnderWay((18.0, 0.78 * 8.0, 0.0), 0.42).at(made._travel)
    bodies = [(np.array(b[2:5]), b[5], True) for b in there] + [(at, r, False) for at, r in zip(places[0], half[0])]
    seen = []
    for at, radius, bubble in bodies:
        off = at - (0.0, -0.18, 15.0)
        far = -off[2]
        if far > 3.0 and abs(off[0]) < 0.985 * far and abs(off[1]) < 0.554 * far and radius > 0.03 * far:
            seen.append((off / np.linalg.norm(off), radius / far, bubble))
    return sum(np.linalg.norm(a[0] - b[0]) < 0.8 * (a[1] + b[1]) for i, a in enumerate(seen) for b in seen[:i]
               if (a[2] or b[2]) and min(a[1], b[1]) > 0.4 * max(a[1], b[1]))


def test_bubbles_of_the_ice_scene_keep_clear_of_each_other_and_of_the_lumps_in_the_picture(monkeypatch):
    """Ice is not clear: two large ones one before the other are a seam, and a lump behind a bubble travelled with it."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleSimulation

    asked = {"lumps": 0.42, "small_size": 1.3, "see": _covers}
    kept = [sum(_voyage(seed=seed, **asked)) for seed in (11, 12)]
    monkeypatch.setattr(ExtrudedBubbleSimulation, "_led_rooms", lambda self, places, *_: (np.full(len(places), 9.0), np.zeros(len(places)), np.ones(len(places), bool)))
    anyhow = [sum(_voyage(seed=seed, **asked)) for seed in (11, 12)]
    assert sum(kept) < 0.35 * sum(anyhow), (kept, anyhow)


def _place_by_the_plain_forms(self, large, leads, radius, controls, direction, faces, anywhere, full):
    """``_led_place`` in its plain form: every place by the geometry's own functions, each held against every bubble and lump anew."""
    from core.constants.extruded_bubble_world import WORLD_CENTER
    from core.extruded_ice import own_way
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LumpsUnderWay
    from widgets.spotify_visualizer import extruded_bubble_simulation as sim
    from widgets.spotify_visualizer.extruded_bubble_geometry import box_entry, scene_track_length, stream_basis, upstream_source

    rng, basis, eye, leader = self._rng, stream_basis(direction), np.array(sim._LED_EYE), sim.LEADS * self._applied_sizes[True]
    lies = lambda point: [sum((p - c) * a for p, c, a in zip(point, WORLD_CENTER, axis)) for axis in basis]
    places, size = [], radius * full[large]
    for _ in range(sim._LED_PLACES):
        u, v = lies(upstream_source(rng, direction, faces))
        if leads:
            u, v = (rng.uniform(-half, half) for half in sim._LED_MIDDLE)
        else:
            u, v = own_way(u, v, False)
            if large and not sim._LED_WITHIN[0] < math.hypot(u, v) < sim._LED_WITHIN[1]:
                continue
            if size > sim._LED_NEAR[0] and math.dist((u, v), lies(sim._LED_EYE)) < sim._LED_NEAR[1]:
                continue
        point = box_entry(tuple(c + a * u + e * v for c, a, e in zip(WORLD_CENTER, *basis)), direction)
        if point is None:
            continue
        if anywhere:
            on = scene_track_length(point, direction) * rng.uniform(*((0.35, 0.55) if leads else (0.025, 0.965)))
            point = tuple(p + d * on for p, d in zip(point, direction))
        places.append(point)
    if not places:
        return None
    lumps = LumpsUnderWay(direction, controls.lumps, all_of_them=True)
    rooms, spread, shown = [], [], []
    ways = np.arange(sim._LED_STEPS[0]) * sim._LED_STEPS[1]
    at, half = lumps.at(self._travel + ways)
    hold = lambda r: sim._LED_SEEN * min(r / leader, 1.0) ** 0.8
    others = [(b.x, b.y, b.z, b.radius * full[b.large]) for b in self._bubbles if b.popping < 0]
    for place in places:
        room, near, comes = 9.0, 9.0, False
        for step, way in enumerate(ways):
            def seen(point, r, most=9.0):
                off = np.asarray(point) - eye
                far = np.sqrt((off * off).sum(-1))
                return off / far[..., None], np.minimum(np.minimum(r / far, [hold(v) for v in r]), most)

            (own,), (mine,) = seen(np.array([place]) + way * np.array(direction), np.array([size]))
            there = own[2] < -0.5 and abs(own[0]) < -1.15 * own[2] and abs(own[1]) < -0.75 * own[2]
            comes |= bool(there)
            for bodies, sizes, most, least, bubbles in ((np.array(others).reshape(-1, 4)[:, :3] + way * np.array(direction), np.array(others).reshape(-1, 4)[:, 3], 9.0, sim._LED_LIKE[0], True),
                                                        (at[step], half[step], lumps.most, sim._LED_LIKE[1], False)):
                if not len(bodies):
                    continue
                to, wide = seen(bodies, sizes, most)
                apart = np.linalg.norm(to - own, axis=1)
                near = min(near, apart.min()) if bubbles else near
                like = there & (mine > least * wide) & (wide > least * mine) & (np.maximum(mine, wide) > sim._LED_FREE)
                room = min(room, (apart[like] / (mine + wide[like])).min(initial=9.0))
        rooms.append(room), spread.append(near), shown.append(comes)
    best = max((i for i in range(len(places)) if shown[i] == shown[0]), key=lambda i: (min(rooms[i], 1.3), spread[i]))
    late = leads and (anywhere or not self._led_on(direction, sim._LED_LATE))
    return places[best] if late or rooms[best] >= sim._LED_ROOM else None


@pytest.mark.parametrize("stream", [(-1.0, -0.78, 0.0, 1.0, 0.78, 0.0), (0.7, 0.2, 0.9, -0.7, -0.1, -0.9), (0.0, -1.0, 0.0, 0.0, 1.0, 0.0)])
def test_a_bubble_of_the_ice_scene_sets_out_where_the_plain_forms_choose(monkeypatch, stream):
    """The choice is written out and held against what it kept, so that no step is long: the same places all the same, in a filled water, for
    each kind, to the bit."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleSimulation

    cheap, chosen = ExtrudedBubbleSimulation._led_place, []

    def both(self, *asked):
        before = self._rng.getstate()
        place, after = cheap(self, *asked), self._rng.getstate()
        self._rng.setstate(before)
        chosen.append((place, _place_by_the_plain_forms(self, *asked)))
        assert self._rng.getstate() == after
        return place

    monkeypatch.setattr(ExtrudedBubbleSimulation, "_led_place", both)
    _voyage(seconds=14.0, seed=5, lumps=0.42, stream_path=stream)
    assert len(chosen) > 60 and sum(place is not None for place, _plain in chosen) > 40
    assert [place for place, _plain in chosen] == [plain for _place, plain in chosen]


def test_no_step_of_the_ice_scene_chooses_more_than_a_few_places():
    """The first water is chosen over several steps, the one that leads in the first of them, and no step makes a frame late."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleSimulation

    asked = _voyage(seconds=3.0, seed=5, every=1, lumps=0.42, see=lambda made, there: (made._led_asked, len(there), any(b[0] == made._leader for b in there)))
    assert asked[0][0] <= 20 and max(n for n, _many, _leads in asked[1:]) <= 8 and asked[0][2]
    assert asked[30][1] > 0.8 * asked[-1][1]                       # a second on the water is full
    assert ExtrudedBubbleSimulation(5)._led_fill == {}


@pytest.mark.parametrize("scene", [{"emission_geometry": "SCENE"}, {"emission_geometry": "SCENE", "stream_lanes": 0.6, "doublets": 0.4}, {"emission_geometry": "BEAM"}, {"stream_path": None}])
def test_no_other_scene_ever_chooses_its_places(monkeypatch, scene):
    """The order is the ice scene's: another's step is as cheap as it was and draws no other number, whatever its ice handles say."""
    from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleSimulation

    def never(*_asked, **_more):
        raise AssertionError("a scene without the order chose a place")

    for name in ("_led_place", "_led_rooms", "_led_all", "_led_on"):
        monkeypatch.setattr(ExtrudedBubbleSimulation, name, never)
    with pytest.raises(AssertionError, match="chose a place"):
        _voyage(seconds=0.1, seed=5)
    plain, handles = (_voyage(seconds=4.0, seed=5, led=False, lumps=lumps, **scene) for lumps in (0.0, 0.42))
    assert plain == handles and len(plain[-1]) > 5


def test_large_bubbles_of_the_ice_scene_never_set_out_where_a_loud_song_makes_them_one():
    """Side by side at rest, they were one body at the first loud beat, and stayed it."""
    def nearest(_made, there):
        large = [(np.array(b[2:5]), b[5]) for b in there if b[1]]
        return min((np.linalg.norm(a[0] - b[0]) / (a[1] + b[1]) for i, a in enumerate(large) for b in large[:i]), default=9.0)

    assert min(_voyage(seconds=1.0, seed=seed, see=nearest)[0] for seed in range(24)) > 1.0


def test_the_order_of_the_ice_scene_is_only_the_ice_scenes():
    from core.extruded_ice import ice_leads

    ice = {"ice": True, "light_type": "Sunlit Surface", "emission_geometry": "SCENE", "ice_sheet": 0.5}
    assert ice_leads(_parameters(**ice))
    assert not any(ice_leads(_parameters(**{**ice, **off})) for off in ({"ice": False}, {"ice_sheet": 0.0, "ice_chunks": [0.0, 0.0]}, {"emission_geometry": "BEAM"}, {"leader": False}))


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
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


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_light_spreads_in_the_ice_so_no_plate_is_dark_where_one_looks_away_from_the_sun(drawn):
    picture = drawn(1.0, ice_sheet=1.0, identity=None, frost=(0.0, 0.0), light_type="Sunlit Surface", light_fixed=True, rays_enabled=False, tilt=-0.17, turn=1.0).sum(-1)
    ceiling, water = picture[:picture.shape[0] // 7], picture[round(0.55 * picture.shape[0]):round(0.65 * picture.shape[0])]
    # Its darkest places too; by a lens alone they were black under the critical angle. Thick ice and the gaps between the floes lie
    # deep there, but never under the water's own light.
    assert np.percentile(ceiling, 5) > 1.3 * np.median(water)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_sun_lights_the_whole_ceiling_and_is_only_brighter_where_it_stands(drawn):
    def fifths(**view):
        picture = drawn(1.0, identity=None, frost=(0.0, 0.0), light_type="Sunlit Surface", light_fixed=True, rays_enabled=False, tilt=-0.17,
                        light_direction=[1.0, 1.0, -0.4, -0.2, -1.0, 0.2], light_width=1.25, **view).sum(-1)
        ceiling, high = picture[:picture.shape[0] // 6], picture.shape[0]
        return np.array_split(ceiling, 5, axis=1), float(np.median(picture[round(0.55 * high):round(0.65 * high)]))

    at_home = [float(np.median(part)) for part in fifths(ice_sheet=1.0, turn=0.0)[0]]
    assert at_home[4] == max(at_home) and at_home[4] > 1.3 * np.median(at_home[:3])      # the sun stands to the right
    for turn in (0.0, 0.25, 0.5, 0.75, 1.0):                                    # toward it, beside it and with it behind one
        parts, water = fifths(ice_sheet=1.0, turn=turn)
        lit = [float(np.median(part)) for part in parts]
        assert min(lit) > 0.45 * max(lit) and min(lit) > 3.0 * water, (turn, lit, water)    # nowhere does the day end
        assert min(float(np.percentile(part, 10)) for part in parts) > 1.5 * water, turn     # nor in the dark between the floes


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_sheet_draws_no_line_across_the_water_at_the_horizon(drawn):
    # Seen from here the horizon lies about the middle, with nothing but far water above it.
    picture = drawn(1.0, ice_sheet=1.0, identity=None, frost=(0.0, 0.0), light_type="Sunlit Surface", light_fixed=True, rays_enabled=False, tilt=-0.17, exposure=3.0)
    # A line is one step from row to row that its neighbours do not share.
    rows = np.median(picture[round(0.46 * picture.shape[0]):round(0.56 * picture.shape[0])].sum(-1), axis=1)
    step = np.diff(rows)
    alone = np.abs(step[1:-1] - 0.5 * (step[:-2] + step[2:]))
    assert alone.max() < 3.0, alone


_LUMPS_SCENE = {"frost": (0.0, 0.0), "stream_direction": [-1.0, 0.0, 0.0, 1.0, 0.0, 0.0], "emission_geometry": "SCENE"}


def _lumps_seen(travel, much, size=_SIZE):
    """Each lump of that scene in the picture: column, row, half width (pixels), how far behind the eye it is (units) and how much
    of its full width is left of it."""
    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LumpsUnderWay
    from rendering.gl_programs.extruded_bubble_scene import parameter_camera
    from rendering.native.extruded_bubble_values import card_geometry
    from ui.studio.native_viewport import studio_presentation

    extent = tuple(map(float, size))
    aperture = card_geometry(studio_presentation("extruded_bubble", extent, extent, (), dpr=1.0))["aperture"]
    to_world, _to_view, eye, tan, _projection = parameter_camera(_parameters(ice=True, ice_dust=0.0, **_LUMPS_SCENE), size[0] / size[1], aperture)
    lumps = LumpsUnderWay((1.0, 0.0, 0.0), much, all_of_them=True)
    (places, half), most = lumps.at(travel), lumps.most
    below = places[0][:, 1] < 6.0                                  # close under the surface the shader has none
    seen = (places[0][below] - np.asarray(eye, float)) @ np.asarray(to_world, float).reshape(3, 3).T
    unit = 0.5 * size[1] / (np.maximum(-seen[:, 2], 0.1) * tan[1])
    return np.stack([0.5 * size[0] + seen[:, 0] * unit, 0.5 * size[1] - seen[:, 1] * unit, np.minimum(half[0][below], -most[below] * seen[:, 2]) * unit, seen[:, 2],
                     half[0][below] / (0.12 + 1.98 * (most[below] - 0.030) / 0.115)], 1)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_lumps_are_where_the_bubbles_take_them_to_be(drawn):
    """The bubbles set out clear of the lumps by ``LumpsUnderWay``: the same places and sizes as the shader's."""
    here = []
    for travel in (3.0, 40.0, 95.0):
        there, none = (drawn(1.0, None, ice_chunks=(much, much), ice_dust=0.0, travel=travel, **_LUMPS_SCENE) for much in (1.0, 0.0))
        lumps = np.abs(there - none).sum(-1) > 24
        for column, row, across, back, _left in _lumps_seen(travel, 1.0):
            if back > -7.0 or across < 5.0 or not (across < column < _SIZE[0] - across and across < row < _SIZE[1] - across):
                continue
            r, c, w = round(row), round(column), round(0.4 * across)
            here.append(lumps[r - w:r + w + 1, c - w:c + w + 1].mean())
    assert len(here) >= 6 and np.median(here) > 0.95 and np.mean(np.array(here) > 0.4) > 0.9, here     # none is round


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_small_lumps_trail_is_no_longer_than_so_many_of_its_widths(drawings):
    """A small lump that trailed as far as a large one was a loose worm of dust with no head."""
    size, much, close, far, alone = (1920, 1080), 0.6, 0, 0, 0
    draw = drawings(size)
    for travel in (3.0, 14.0, 24.0, 40.0, 51.0, 62.0, 78.0, 95.0):
        dust = [draw(1.0, None, ice_chunks=(there, there), ice_dust=by, travel=travel, **_LUMPS_SCENE) for there in (much, 0.0) for by in (1.0, 0.0)]
        lit = np.abs(dust[0] - dust[1] - dust[2] + dust[3]).sum(-1) > 5
        lumps = [lump for lump in _lumps_seen(travel, much, size) if lump[3] < -1.0 and lump[2] > 0.5]
        for column, row, across, _back, whole in lumps:            # it goes to the right: its trail is on its left
            left, high = column - 24.0 * across, 3.0 * across + 3.0
            if whole < 0.8 or not 3.0 < across < 16.0 or left < 0 or column > size[0] or not high < row < size[1] - high:
                continue
            if any(o[0] != column and left - 3.0 * o[2] < o[0] < column + 16.0 * o[2] / max(o[4], 0.1) and abs(o[1] - row) < high + 4.0 * o[2] for o in lumps):
                continue                                           # another's dust may lie there
            band = lit[round(row - high):round(row + high) + 1]
            close, far = close + band[:, round(column - 9.0 * across):round(column - 1.5 * across)].sum(), far + band[:, round(left):round(column - 11.0 * across)].sum()
            alone += 1
    # Free specks drift through both windows; with a length of its own for the small ones it was a third.
    assert alone >= 8 and close > 2000 and far < 0.2 * close, (alone, close, far)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_lump_is_pale_and_lighter_than_the_water_behind_it(drawn):
    scene = {"identity": None, "frost": (0.0, 0.0), "light_type": "Sunlit Surface", "light_fixed": True, "tilt": 0.1, "ice_dust": 0.0}
    with_, water = drawn(1.0, ice_chunks=(1.0, 1.0), **scene).astype(float), drawn(1.0, ice_chunks=(0.0, 0.0), **scene).astype(float)
    lumps = np.abs(with_ - water).sum(-1) > 40
    lumps[: lumps.shape[0] // 3] = False                     # before the water, not before the ceiling
    assert lumps.sum() > 300
    assert np.median(with_[lumps].sum(-1) / np.maximum(water[lumps].sum(-1), 1.0)) > 1.5
    ice, sea = np.median(with_[lumps], axis=0), np.median(water[lumps], axis=0)
    assert ice[0] / max(ice[2], 1.0) > 2.0 * sea[0] / max(sea[2], 1.0)          # pale, not a blue stone


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_lump_is_lit_on_the_side_toward_the_sun(drawn):
    scene = {"identity": None, "frost": (0.0, 0.0), "light_type": "Sunlit Surface", "light_fixed": True, "tilt": 0.1, "drift_ice": (0.0, 0.0)}      # the lumps this was measured on
    light = (drawn(1.0, ice_chunks=(1.0, 1.0), **scene) - drawn(1.0, ice_chunks=(0.0, 0.0), **scene)).sum(-1)
    lumps = np.abs(light) > 40
    # The sun stands over the water: the upper edges of the lumps beside their lower ones, a few pixels in.
    into = lambda step: lumps & ~np.roll(lumps, step, 0) & np.roll(lumps, -step, 0) & np.roll(lumps, -2 * step, 0)
    upper, lower = into(3), into(-3)
    assert upper.sum() > 100 and light[upper].mean() > 1.2 * light[lower].mean()


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_lump_bends_the_water_behind_it_never_a_lump_and_adds_no_light(drawings, monkeypatch):
    from rendering.native import extruded_bubble_program as programs

    scene = {"identity": None, "frost": (0.0, 0.0), "ice_chunks": (1.0, 1.0), "ice_sheet": 1.0, "light_type": "Sunlit Surface", "light_fixed": True, "tilt": 0.1}
    moved = drawings()(1.0, **scene)
    whole = programs.program

    def still(variant):
        made = whole(variant)
        return {**made, "passes": [entry for entry in made["passes"] if entry.name != "ice_troughs"]}

    monkeypatch.setattr(programs, "program", still)
    still_ = drawings()(1.0, **scene)
    change = moved - still_
    # Where a lump stands nothing is bent, neither it nor what another moves (but for its outline, smoothed into the water).
    lumps = inside = np.abs(still_ - drawings()(1.0, **{**scene, "ice_chunks": (0.0, 0.0)})).sum(-1) > 40
    for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)) * 3:
        inside = inside & np.roll(inside, step, axis)
    assert inside.sum() > 0.1 * lumps.sum() > 0 and np.abs(change)[inside].max() <= 3
    # What stands behind a trough stands elsewhere: some of the picture lighter and as much of it darker.
    assert (np.abs(change).sum(-1) > 12).mean() > 0.002
    assert abs(change.sum()) < 0.5 * np.abs(change).sum()


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_sheet_lies_on_the_water_and_its_size_is_the_settings(drawn):
    alone = {"identity": None, "frost": (0.0, 0.0), "light_type": "Sunlit Surface", "light_fixed": True, "tilt": 0.1, "rays_enabled": False}
    # By how much of the water it changes: the day on the open water comes with the ice, so a count of places would say nothing.
    bare = drawn(1.0, ice_sheet=0.0, **alone)
    none, little, half, much = (np.abs(drawn(1.0, ice_sheet=size, **alone) - bare).sum(-1) for size in (0.0001, 0.2, 0.5, 1.0))
    ceiling = slice(0, _SIZE[1] // 3)
    amounts = [part[ceiling].mean() for part in (none, little, half, much)]
    assert amounts[0] < 0.02 * amounts[3], amounts                             # it grows out of the open water: no sun and no floe jumps in
    assert amounts[0] < amounts[1] < amounts[2] < amounts[3] and amounts[3] > 1.3 * amounts[1], amounts
    # It is over the water, never below the eye's own level.
    assert (much[-_SIZE[1] // 8:] > 45).mean() < 0.02


_CEILING = {"identity": None, "frost": (0.0, 0.0), "ice_sheet": 1.0, "light_type": "Sunlit Surface", "light_fixed": True, "surface_style": "Wavelets",
            "rays_enabled": False, "stream_direction": [-1.0, -0.78, 0.0, 1.0, 0.78, 0.0]}


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_sun_is_seen_through_the_ice_and_keeps_its_place_while_the_ice_goes_by(drawn):
    """Now thin ice stands before the sun and now thick, so its light leans to one side or the other from moment to moment; over many
    of them it gathers where the sun is, whichever ice went by."""
    def heart(travels, **view):
        patch, high = 24, _SIZE[1] // 2 // 24 * 24                           # by the medians of patches: no mote that drifts by counts
        pictures = [drawn(1.0, tilt=0.0, travel=travel, **_CEILING, **view).sum(-1)[:high, :_SIZE[0] // patch * patch] for travel in travels]
        light = np.mean([np.median(p.reshape(high // patch, patch, -1, patch), axis=(1, 3)) for p in pictures], axis=0)
        rows, columns = np.nonzero(light >= np.percentile(light, 92))
        assert light.max() > 1.3 * np.median(light)                         # brighter where it stands, over a ceiling that is lit everywhere
        return patch * np.average(columns + 0.5, weights=light[rows, columns]), pictures[0].astype(float)

    (one, before), (other, after) = heart(range(0, 48, 6)), heart(range(48, 96, 6))    # the two halves of the sheet's round
    assert abs(one - other) < 0.10 * _SIZE[0]
    assert (np.abs(after - before)[:_SIZE[1] // 3] > 24).mean() > 0.10        # while the ice itself has gone on
    assert abs(heart(range(0, 48, 6), turn=0.35)[0] - one) > 0.10 * _SIZE[0]   # and it is the sun: it goes when the eye turns


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_ice_goes_round_its_map_without_a_jump(drawn):
    from rendering.gl_programs.extruded_bubble_ice_sheet import SHEET_ALONG, SHEET_SPAN
    from core.steady_clock import PACES
    from rendering.native.extruded_bubble_values import ice_look

    x, z = ice_look(_parameters(ice=True, **{key: value for key, value in _CEILING.items() if key != "identity"}))["ice_sheet_way"][:2]
    along, across = SHEET_ALONG
    change = lambda at: np.abs(drawn(1.0, tilt=0.0, travel=at + 0.02, **_CEILING) - drawn(1.0, tilt=0.0, travel=at - 0.02, **_CEILING)).sum(-1).mean()
    usual = max(change(at) for at in (3.0, 11.0))
    assert usual > 0.0
    for pace in (x * along - z * across, x * across + z * along):              # along the map's two sides
        assert change(PACES / round(abs(pace) / SHEET_SPAN * PACES)) < 1.5 * usual      # exactly once round


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_bubble_leaves_its_dust_on_the_side_it_came_from(drawn):
    alone = {"frost": (0.0, 0.0), "sphere": (0.0, 0.0, 3.0, 0.8), "stream_direction": [-1.0, 0.0, 0.0, 1.0, 0.0, 0.0]}

    def left(identity):                                              # what the dust adds, by the picture's halves
        added = np.abs(drawn(1.0, identity, ice_dust=1.0, **alone) - drawn(1.0, identity, ice_dust=0.0, **alone)).sum(-1)
        middle = added[_SIZE[1] // 2 - 40:_SIZE[1] // 2 + 40]
        return np.array([middle[:, :_SIZE[0] // 2].sum(), middle[:, _SIZE[0] // 2:].sum()], float)

    free, all_ = left(None), left(3)                                 # without a bubble only those that drift free are there
    assert free.min() > 0
    behind, before = all_ - free
    assert behind > 0.1 * free[0] and behind > 3.0 * before


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_day_comes_through_the_sheet_whichever_way_one_looks(drawn):
    """The light belongs to the whole ceiling: away from the sun too the ice is the bright part of the picture and the deep the dark."""
    for turn in (0.0, 0.5, 1.0):
        picture = drawn(1.0, None, frost=(0.0, 0.0), ice_sheet=1.0, light_fixed=True, surface_style="Wavelets", tilt=-0.17, turn=turn, rays_enabled=False)
        rows = picture.sum(-1).mean(1)
        above, below = rows[:_SIZE[1] // 8].mean(), rows[-_SIZE[1] // 8:].mean()
        assert above > 1.4 * below, turn


def _string(away, **changes):
    """Chains of beads that all rise on one upright line ``away`` units before the eye, seen level from under the surface; and which
    row of a picture so many pixels high shows a height there."""
    from core.constants.extruded_bubble_world import WORLD_HALF
    from rendering.gl_programs.extruded_bubble_scene import parameter_camera

    z = (15.0 - away) / WORLD_HALF[2]
    looks = {"frost": (0.0, 0.0), "ice_dust": 0.0, "emission_geometry": "BEAM", "stream_direction": [0.0, -1.0, z, 0.0, 1.0, z], "particle_spread": 0.0, "bead_scatter": 0.0,
             "turn": 0.0, "tilt": -16.0 / 90.0, "camera_position": [0.0, 0.5, 0.0], "light_type": "Sunlit Surface", "particles": [0.0, 0.0], **changes}
    to_world, _to_view, eye, tan, _projection = parameter_camera(_parameters(ice=True, **looks), 16.0 / 9.0, 1.0)
    assert to_world[7] == pytest.approx(0.0, abs=1e-6) and eye[2] == pytest.approx(15.0)       # level, and where the line is laid out from
    return looks, lambda height, rows: 0.5 * rows * (1.0 - (height - eye[1]) / (away * tan[1]))


def _beads_of(draw, looks, chains, come=40.0, **scene):
    """What the chains add to that scene's picture, at each pixel."""
    beads, none = (draw(0.0, None, beads=come, bead_chains=(much, much), **{**looks, **scene}) for much in (chains, 0.0))
    return np.abs(beads - none).sum(-1)


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_string_of_beads_has_faded_before_it_reaches_the_floes(drawings):
    size = (960, 540)
    looks, row = _string(15.0)
    free, iced = (_beads_of(drawings(size), looks, 4.0, ice_sheet=sheet) for sheet in (0.0, 0.95))

    def between(picture, low, high):
        return float(picture[round(row(high, size[1])):round(row(low, size[1]))].sum())

    assert between(free, 6.1, 8.0) > 1000.0 and between(iced, 6.1, 8.0) == 0.0
    # It fades, over some units: whole below, less and less, still there shortly before its end.
    left = [between(iced, low, low + 1.0) / between(free, low, low + 1.0) for low in (1.5, 3.5, 4.5)]
    assert left[0] > 0.6 and left[0] > left[1] > left[2] > 0.0


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_a_bead_that_comes_near_the_eye_stays_a_bead(drawings):
    """It was a large faint ring there, where the scene's bubbles are held small."""
    size = (1920, 1080)
    looks, _row = _string(7.0, bead_size=2.0, particle_spread=0.5)                    # side by side
    widest = []
    for sheet in (0.0, 0.95):
        draw, runs = drawings(size), []
        for come in (5.0, 22.0, 39.0):                              # each chain is there for some of the time
            edges = np.diff(np.pad(_beads_of(draw, looks, 1.0, come, ice_sheet=sheet) > 12, ((0, 0), (1, 1))).astype(int), axis=1)
            runs.extend((np.nonzero(edges == -1)[1] - np.nonzero(edges == 1)[1]).tolist())
        widest.append(max(runs, default=0))
    assert widest[0] > 0.03 * size[1] and 0.0 < widest[1] < 0.02 * size[1], widest


def _wake(at=(3.0, 0.0, 3.0), radius=0.8, ident=5):
    """The record of one bubble that has come from the left and leaves a trail."""
    from widgets.spotify_visualizer.extruded_bubble_wake import WakeField

    field, x = WakeField(2), at[0] - 9.0
    field.add(ident, radius, (x, *at[1:]))
    while x < at[0]:
        x = min(x + 0.05, at[0])
        field.flow(1.0 / 30.0, 0.0)
        field.follow(ident, (x, *at[1:]), radius, 1.0 / 30.0, max(4.0 * radius, 0.9))
    return np.array((*at, radius, ident, -1.0, 1.0, radius, 1.0, *field.record(ident, at)), np.float32).tobytes()


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
@pytest.mark.parametrize("ice", [True, False])
def test_drawn_trail_opacity_fades_the_trail_and_leaves_its_beads(drawn, ice):
    looks = {"ice": ice, "frost": (0.0, 0.0), "ice_dust": 0.8, "wake_trails": 0.6, "particles": [0.0, 0.0]}
    seen = {much: drawn(0.0, None, wakes=_wake(), trail_opacity=much, **looks) for much in (0.0, 0.15, 0.5, 1.0)}
    trail = [float(np.abs(seen[much] - seen[0.0]).sum()) for much in (0.15, 0.5, 1.0)]
    assert 0.0 < trail[0] < 0.4 * trail[1] < 0.4 * trail[2]
    assert np.abs(seen[0.0] - drawn(0.0, None, trail_opacity=0.0, **looks)).sum() > 0         # its beads are there without it


def test_a_soft_tail_lies_straight_down_the_stream_and_is_as_long_as_the_way_its_bubble_came():
    from core.constants.extruded_bubble_world import WAKE_PATH, WAKE_POINTS, WAKE_STRIDE
    from rendering.native.extruded_bubble_values import soft_tails

    came = np.frombuffer(_wake(), np.float32).reshape(-1, WAKE_STRIDE)
    kept, stream = came.copy(), np.array((0.0, 0.6, 0.8), np.float32)
    held = came.copy()
    held[:, (3, 7)] *= 0.5                                          # drawn half as large
    lengths = {}
    for name, drawn_as in (("whole", came), ("held", held)):
        (row,) = soft_tails(came, drawn_as, 1.0, stream)
        behind = row[WAKE_PATH:].reshape(WAKE_POINTS, 3) - row[:3]
        assert np.allclose(np.cross(behind, stream), 0.0, atol=1e-4) and (behind @ stream <= 1e-5).all()
        lengths[name] = -float((behind @ stream).min())
    path = came[0, WAKE_PATH:].reshape(WAKE_POINTS, 3)
    assert lengths["whole"] == pytest.approx(float(np.linalg.norm(np.diff(np.concatenate([came[:, :3], path]), axis=0), axis=1).sum()), rel=1e-3)
    assert lengths["held"] == pytest.approx(0.5 * lengths["whole"], rel=1e-3)
    assert (came == kept).all()                                     # the wake trail keeps the way its bubble came
    assert len(soft_tails(came, came, 0.0, stream)) == 0


def test_the_soft_tails_leave_the_wake_trails_and_their_beads_as_they_are():
    """Each has bubbles of its own: a bubble with a tail alone has its way kept and no trail, and a trail is the same with and without."""
    from core.constants.extruded_bubble_world import WAKE_PATH, WAKE_STRIDE
    from widgets.spotify_visualizer import extruded_bubble_simulation as simulation

    def run(**shares):
        sim = simulation.ExtrudedBubbleSimulation(711)
        controls = simulation.ExtrudedBubbleControls(large_count=(6, 6), mid_count=(30, 30), collision_scope="off", **shares)
        for _ in range(400):
            shown = sim.advance(simulation.MusicInput(1 / 60, True, 1.0, (), (0.8, 0.7, 0.6)), controls)
        return np.asarray(shown.wakes).reshape(-1, WAKE_STRIDE)

    alone, both, tails = run(wake_trails=0.4), run(wake_trails=0.4, soft_tails=0.8), run(soft_tails=0.8)
    trailed = alone[:, 8] > 0.0
    assert 0 < trailed.sum() < len(alone) and (both[:, :9] == alone[:, :9]).all() and (both[trailed] == alone[trailed]).all()
    ways = [np.abs(rows[:, WAKE_PATH:]).sum(1) > 0.0 for rows in (alone, both, tails)]
    assert (ways[0] == trailed).all() and ways[1].sum() > ways[0].sum()
    assert (ways[2] == ways[1]).all() and not tails[:, 8].any()     # as many without a wake trail in the scene


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
@pytest.mark.parametrize("scene", [{"ice": False}, {"ice_dust": 0.0}, {"ice_dust": 0.8}])
def test_drawn_a_soft_tail_shows_with_and_without_the_wake_trails_and_the_dust(drawn, scene):
    looks = {"frost": (0.0, 0.0), "particles": [0.0, 0.0], **scene}

    def added(**trails):
        tail, none = (drawn(0.0, None, wakes=_wake(), soft_tails=much, **{**looks, **trails}) for much in (1.0, 0.0))
        return np.abs(tail - none).sum(-1)

    alone = added(wake_trails=0.0)
    assert (alone > 12).sum() > 200
    beside = added(wake_trails=0.6, trail_opacity=0.15)
    assert float(beside.sum()) == pytest.approx(float(alone.sum()), rel=0.35)
