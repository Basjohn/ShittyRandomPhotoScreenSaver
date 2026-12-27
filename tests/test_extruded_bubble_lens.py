"""Extruded Bubble near the camera (``widgets/spotify_visualizer/extruded_bubble_lens.py``): what the simulation asks of a bubble
is what the glass draws, one let go there fades softly and never comes back, and bubbles held small touch as they are seen."""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from tests.test_native_eb_near_layer import _frames, _lens
from widgets.spotify_visualizer.extruded_bubble_lens import FAREWELL, Eye, held_share, lets_go
from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput

STEP = 1.0 / 90.0
AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
CONTROLS = ExtrudedBubbleControls(large_count=(6.0, 9.0), mid_count=(30.0, 40.0), large_size=1.4, small_size=0.75, size_variety=1.0,
                                  stream_path=(-1.0, -0.2, 0.0, 1.0, 0.2, 0.0), stream_speed=(0.3, 0.6))


def _run(eye, seconds=30.0, controls=CONTROLS, seed=5):
    """Each step's bubbles: who -> (place, radius, drawn radius, alpha, leaving, hold)."""
    made = ExtrudedBubbleSimulation(seed)
    for step in range(round(seconds / STEP)):
        beat = 0.5 + 0.45 * math.sin(step * STEP * 9.0)
        made.advance(MusicInput(STEP, True, beat, body_bands=(beat, 0.5 * beat, 0.4 * beat)), controls, *(() if eye is None else (eye,)))
        yield made, {b.ident: ((b.x, b.y, b.z), b.radius, b.visual_radius, b.alpha, b.leaving, b.hold) for b in made._bubbles}


def test_the_simulation_asks_what_the_glass_draws():
    asked = 0
    for shells, _clusters, frame in _frames(3000, 3):
        turned = np.asarray(frame["pose"]["uViewToWorld"]).reshape(3, 3)
        eye = Eye(frame["pose"]["uEye"], *map(tuple, turned), *frame["tan"], frame["focus"], frame["aperture"])
        for row in shells:
            _circle, opacity, on = _lens(turned @ (np.asarray(row[:3], np.float64) - eye.at), float(row[7]), frame)
            if on:
                assert lets_go(eye, row[:3].tolist(), float(row[7]), float(row[7])) == pytest.approx(opacity, abs=2e-3)
                asked += 0.0 < opacity < 1.0
    assert asked > 100


def test_a_bubble_let_go_at_the_lens_fades_softly_and_never_comes_back():
    eye, last, let_go = Eye((0.0, 0.0, 3.0), *AXES, 0.9, 0.5, 5.0, 1.5), {}, set()
    for _made, now in _run(eye):
        for who, (_place, _radius, _drawn, alpha, leaving, _hold) in now.items():
            before = last.get(who)
            if before is not None and before[4]:
                assert leaving and alpha <= before[3]                                  # going, it only goes
                assert before[3] - alpha <= 1.001 * STEP / FAREWELL                    # and never in one step
            if leaving and math.dist(now[who][0], eye.at) < 9.0:
                let_go.add(who)
        last = now
    assert len(let_go) >= 5


def test_nothing_is_let_go_nor_held_where_there_is_no_camera_near():
    far = Eye((0.0, 0.0, 400.0), *AXES, 0.9, 0.5, 5.0, 1.5)
    for (_a, one), (_b, other) in zip(_run(None, 6.0), _run(far, 6.0)):
        assert one == other


def test_a_bubble_nobody_sees_is_not_let_go():
    """Beside the eye and behind it all is near by the distance: a deep focus emptied the water round the camera."""
    eye = Eye((0.0, 0.0, 0.0), *AXES, 0.9, 0.5, 12.0, 3.0)
    assert lets_go(eye, (0.0, 0.0, -4.0), 0.5, 0.5) < 0.2
    for place in ((0.0, 0.0, 4.0), (9.0, 0.0, -2.0), (0.0, -6.0, -3.0)):
        assert lets_go(eye, place, 0.5, 0.5) == 1.0


def test_the_farewell_is_begun_in_time_to_be_gone_before_the_smear():
    """What the lens would still have left of a bubble as it is last seen: it goes by its own fade, not by the lens's."""
    eye, last = Eye((0.0, 0.0, 3.0), *AXES, 0.9, 0.5, 5.0, 1.5), {}
    seen = []
    for _made, now in _run(eye):
        for who, (place, radius, drawn, alpha, leaving, hold) in now.items():
            if leaving and who in last and not last[who][4] and math.dist(place, eye.at) < 9.0:
                seen.append(lets_go(eye, place, radius, radius * hold))
        last = now
    assert len(seen) >= 5 and np.median(seen) > 0.6


def test_bubbles_held_small_touch_as_they_are_seen():
    """Two that are drawn apart near the camera do not join: they did, by the size they would have had."""
    eye, known, joined = Eye((0.0, 0.0, 14.0), *AXES, 0.9, 0.5, 0.5, 0.3, 0.08), set(), 0
    for made, _now in _run(eye, 40.0, replace(CONTROLS, collision=(1.0, 0.0, 0.0), collision_scope="all")):
        there = {b.ident: b for b in made._bubbles}
        for pair, how in made._contacts.items():
            if how == "fuse" and pair not in known and all(who in there for who in pair):
                a, b = (there[who] for who in pair)
                assert math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) <= 1.02 * (a.touch + b.touch)
                joined += min(a.hold, b.hold) < 0.8
        known = set(made._contacts)
    assert joined > 0


def test_a_bubble_is_held_by_how_near_and_how_large_it_is_at_rest():
    places = np.array([(0.0, 0.0, -2.0), (0.0, 0.0, -8.0), (0.0, 0.0, -400.0)])
    near, off, far = held_share(places, np.full(3, 1.5), (0.0, 0.0, 0.0), 0.5, 0.3)
    assert near < off < far <= 1.0 and far > 0.999
