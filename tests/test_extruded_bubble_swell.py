"""Swell Push and Swell Pace: a big bubble that the music swells goes on, and does not seem to stand (operator, 27 Dec)."""
from __future__ import annotations

import math
from dataclasses import replace

import pytest

from widgets.spotify_visualizer.extruded_bubble_lens import Eye
from widgets.spotify_visualizer.extruded_bubble_simulation import ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput, _Bubble, _carried, _Cluster

STEP = 1.0 / 90.0
STREAM = ExtrudedBubbleControls(large_count=(0.0, 0.0), mid_count=(0.0, 0.0), emission_geometry="SCENE", stream_path=(-1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
                                stream_speed=(0.1, 0.1), drift=(0.0, 0.0), sway=0.0, breathing=(0.3, 0.6), small_pulse=(0.3, 0.6), smoothing=0.5,
                                decay=0.8, collision_scope="off")


def _run(controls, *bubbles, clusters=None, beats=True, seconds=6.0, dip=0.0):
    """Each step's bubbles, who -> (x, how large it is drawn, its pace), through music that beats or is held loud. ``dip``: so much less loud
    for eight steps after three seconds."""
    made = ExtrudedBubbleSimulation(3)
    made._filled, made._bubbles, made._clusters = True, list(bubbles), dict(clusters or {})
    said = []
    for step in range(round(seconds / STEP)):
        loud = 0.9 if not beats else 0.25 + 0.7 * (math.fmod(step * STEP, 0.75) < 0.2)
        loud -= dip * (270 <= step < 278)
        made.advance(MusicInput(STEP, True, loud, body_bands=(loud, 0.6 * loud, 0.4 * loud)), controls)
        said.append({b.ident: (b.x, b.visual_radius, b.pace) for b in made._bubbles})
    return said


def _big(**changes):
    return _Bubble(1, True, -10.0, 0.0, 0.0, 1.2, 0.0, **{"alpha": 1.0, "current_radius": 1.2, "visual_radius": 1.2, **changes})


def _small():
    return _Bubble(2, False, -10.0, 5.0, 0.0, 0.4, 0.0, alpha=1.0, current_radius=0.4, visual_radius=0.4)


def _way(said, who=1):
    return said[-1][who][0] - said[0][who][0]


def test_off_every_bubble_goes_with_the_stream():
    said = _run(STREAM, _big(), _small())
    assert _way(said, 1) == pytest.approx(_way(said, 2)) and all(step[1][2] == 1.0 for step in said)


def test_a_push_carries_it_on_by_all_it_breathed_and_its_front_edge_does_not_come_back():
    still, pushed = _run(STREAM, _big(), _small()), _run(replace(STREAM, swell_push=1.0), _big(), _small())
    breathed = sum(abs(b[1][1] - a[1][1]) for a, b in zip(still, still[1:]))
    assert breathed > 2.0 and _way(pushed) - _way(still) == pytest.approx(breathed, rel=0.15)      # but for what it still owes
    assert _way(pushed, 2) == pytest.approx(_way(still, 2))                      # a small one goes as it did

    def back(said):
        front = [step[1][0] + step[1][1] for step in said]
        return sum(max(0.0, a - b) for a, b in zip(front, front[1:]))

    assert back(still) > 0.5 and back(pushed) < 0.05 * back(still)


def test_a_push_lasts_about_as_long_as_the_bubble_takes_to_shrink():
    """Spent in a tenth of a second it was a jolt, over long before the bubble was small again (operator: "too fast to decay")."""
    body, faster = _big(), []
    for step in range(round(1.5 / STEP)):                                        # one swell of a unit, then no breath
        _carried(body, (1.0, 0.0, 0.0), 1.0, float(step == 0), replace(STREAM, swell_push=1.0), STEP)
        faster.append(body.pace - 1.0)
    assert faster[0] == max(faster) and faster[round(0.25 / STEP)] > 0.5 * faster[0] and faster[-1] < 0.15 * faster[0]


def test_held_large_it_goes_faster_by_as_much_as_it_grew():
    still, paced = (_run(replace(STREAM, swell_pace=pace), _big(), beats=False) for pace in (0.0, 1.0))
    size = paced[-1][1][1] / 1.2
    assert size > 1.3 and paced[-1][1][2] == pytest.approx(size)
    assert paced[-1][1][0] - paced[-2][1][0] == pytest.approx(size * (still[-1][1][0] - still[-2][1][0]), rel=1e-3)


def test_smaller_than_it_is_by_itself_it_is_never_slowed():
    said = _run(replace(STREAM, swell_push=2.0, swell_pace=2.0), _big(), seconds=2.0)
    assert min(step[1][2] for step in said) >= 1.0


def test_a_formation_goes_as_one_by_its_largest():
    pair = (_big(cluster=1), _Bubble(4, False, -8.8, 0.0, 0.0, 0.5, 0.0, alpha=1.0, current_radius=0.5, visual_radius=0.5, cluster=1))
    joined = {1: _Cluster(1, -9.9, 0.0, 0.0, [1, 4], [(1, 4, (1.0, 0.0, 0.0), 0.72)])}
    said = _run(replace(STREAM, swell_pace=1.0), *pair, clusters=joined, beats=False)
    assert all(step[1][2] == step[4][2] for step in said) and said[-1][1][2] > 1.3


def test_a_formation_is_carried_on_by_its_largest_shrinking_too():
    def pair():
        return (_big(cluster=1), _Bubble(4, False, -8.8, 0.0, 0.0, 0.5, 0.0, alpha=1.0, current_radius=0.5, visual_radius=0.5, cluster=1))

    def joined():
        return {1: _Cluster(1, -9.9, 0.0, 0.0, [1, 4], [(1, 4, (1.0, 0.0, 0.0), 0.72)])}

    still, pushed = (_run(replace(STREAM, swell_push=push), *pair(), clusters=joined()) for push in (0.0, 1.0))
    breathed = sum(abs(b[1][1] - a[1][1]) for a, b in zip(still, still[1:]))
    assert breathed > 2.0 and _way(pushed) - _way(still) == pytest.approx(breathed, rel=0.2)


def test_one_that_is_held_quicker_is_let_go_at_the_lens_sooner_and_a_beat_decides_nothing():
    """It is asked about where it will be. A push is over in a moment: taken for its pace, a loud beat sent bubbles away that
    would never have come near."""
    eye = Eye((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), 0.9, 0.5, 5.0, 1.5)      # it looks along -x, the stream comes toward it

    def leaves_at(drawn=0.6, pace=1.0, owed=0.0, **controls):
        made, bubble = ExtrudedBubbleSimulation(3), _Bubble(1, True, -12.0, 0.0, 0.0, 0.6, 0.0, alpha=1.0, visual_radius=drawn, pace=pace, owed=owed)
        made._bubbles = [bubble]
        while not bubble.leaving and bubble.x < 0.0:
            for _ in range(3):
                made._let_go(eye, (1.0, 0.0, 0.0), replace(STREAM, **controls))
            bubble.x += 0.01
        return bubble.x

    plain = leaves_at()
    assert leaves_at(1.8, swell_pace=1.0) == pytest.approx(plain - 0.9, abs=0.15)      # three times as fast: .45 s of that much more way
    assert leaves_at(1.8, pace=20.0, swell_push=1.0) == plain                          # in the middle of a push
    assert leaves_at(owed=0.4, swell_push=1.0) == pytest.approx(plain - 0.2, abs=0.1)  # but for what comes of its way by then
    assert leaves_at(1.8, pace=5.0, owed=0.4) == plain                                 # and nothing is left of either once they are off
