"""The single blocks the Voxel Sphere's voice and tracer stand on (``widgets/spotify_visualizer/sphere_blocks.py``)."""
from __future__ import annotations

import numpy as np

from widgets.spotify_visualizer import sphere_blocks as blocks
from widgets.spotify_visualizer.sphere_zones import leading_blocks, shell_blocks, surface_blocks

FRAME = 1.0 / 90.0
SHELL = np.array(shell_blocks())
VIEWER = (0.0, 0.0, 1.0)


def _lit(rows, width):
    """The blocks a step lights, with their share of the light."""
    rows = np.array(rows).reshape(-1, width)
    return {int((SHELL @ row[:3]).argmax()): float(row[3]) for row in rows if row[3] > 0.0}


def test_every_group_of_the_voice_is_three_surface_blocks_side_by_side():
    from tools.visualizer_replay.sphere_zones import shell

    centres = shell()[0]
    size = np.linalg.norm(centres[1:] - centres[0], axis=1).min()
    assert len(leading_blocks()) > 60 and set(leading_blocks()) <= surface_blocks()
    for block in leading_blocks():
        voice = blocks.VoiceBlocks()
        voice.go_to(tuple(SHELL[block]))
        group = list(_lit(voice.step(1.0), blocks.VOICE_BLOCK_FLOATS))
        assert len(group) == 3 and block in group and set(group) <= surface_blocks()
        cells, lead = np.round(centres[group] / size), np.round(centres[block] / size)
        assert sorted(np.abs(cells - lead).sum(1)) == [0.0, 1.0, 1.0]                 # each shares a face with the bright one
        outward = np.abs(centres[block]).argmax()
        around = np.linalg.norm(np.delete(centres - centres[block], outward, 1), axis=1) < 1.5 * size
        side = np.sign(centres[block, outward])
        if (np.abs(np.abs(centres[block]) - np.abs(centres[block]).max()) < 0.01).sum() == 1:
            assert (centres[around, outward] * side).max() <= centres[block, outward] * side + 0.01      # none stands over it


def test_the_voice_walks_to_its_next_place_one_block_at_a_time():
    voice = blocks.VoiceBlocks()
    assert voice.step(FRAME) == ()                                          # nothing has sung yet
    outer = np.array(sorted(leading_blocks()))
    start = int(outer[0])
    end = int(outer[(SHELL[outer] @ SHELL[start]).argmin()])
    voice.go_to(tuple(SHELL[start]))
    for _ in range(90):
        formed = _lit(voice.step(FRAME), blocks.VOICE_BLOCK_FLOATS)
    assert len(formed) == 3 and formed[start] == 1.0 and max(share for at, share in formed.items() if at != start) <= 0.5
    voice.go_to(tuple(SHELL[end]))
    led, before = [start], formed
    for _ in range(180):
        now = _lit(voice.step(FRAME), blocks.VOICE_BLOCK_FLOATS)
        assert 1 <= len(now) <= 3 and sum(share > 0.75 for share in now.values()) <= 1
        # Nothing leaps: a block's light comes and goes over several frames.
        assert max(abs(now.get(at, 0.0) - before.get(at, 0.0)) for at in {*now, *before}) < 0.5
        lead = max(now, key=now.get)
        if lead != led[-1]:
            led.append(lead)
        before = now
    assert led[-1] == end and len(now) == 3 and len(led) >= 5
    assert all(later in blocks.beside(earlier) for earlier, later in zip(led, led[1:]))


def test_a_voice_sent_on_in_the_middle_of_its_walk_goes_on_from_there():
    voice = blocks.VoiceBlocks()
    first, second, third = (sorted(leading_blocks())[at] for at in (0, 70, 35))
    voice.go_to(tuple(SHELL[first]))
    voice.step(1.0)
    voice.go_to(tuple(SHELL[second]))
    for _ in range(25):
        before = _lit(voice.step(FRAME), blocks.VOICE_BLOCK_FLOATS)
    voice.go_to(tuple(SHELL[third]))
    for _ in range(180):
        now = _lit(voice.step(FRAME), blocks.VOICE_BLOCK_FLOATS)
        assert len(now) <= 3 and max(abs(now.get(at, 0.0) - before.get(at, 0.0)) for at in {*now, *before}) < 0.5
        before = now
    assert now[third] == 1.0 and voice.settled


def test_the_tracer_is_three_blocks_at_most_that_lie_still_without_travel():
    tracer = blocks.TracerBlocks()
    tracer.step(0.0, VIEWER)
    rest = tracer.step(0.0, VIEWER)
    assert tracer.step(0.0, VIEWER) == rest
    seen, most = [], 0
    for _ in range(90 * 60):
        lit = _lit(tracer.step(1.9 * FRAME, VIEWER), blocks.TRACER_BLOCK_FLOATS)
        most = max(most, len(lit))
        assert 1.9 < sum(lit.values()) < 2.1                                # one comes up as another goes out: no flicker
        seen.append(np.mean([SHELL[at][2] for at in lit]))
    assert most == 3 and np.mean(np.array(seen) > 0.2) > 0.8                # and most of the time in view


def test_a_clump_of_the_tracer_parts_outward_each_its_own_way():
    parted = []
    for start in range(0, len(SHELL), 9):
        if SHELL[start][2] < 0.5:
            continue
        tracer = blocks.TracerBlocks()
        tracer.step(0.0, VIEWER)
        clump = [start, *blocks.beside(start)[:2]]
        tracer._at = list(clump)
        for _ in range(90):
            tracer.step(1.9 * FRAME, VIEWER)
        ends = SHELL[list(tracer.blocks)]
        middle = SHELL[clump].mean(0)
        ways = ends - middle
        ways /= np.linalg.norm(ways, axis=1, keepdims=True)
        apart = np.arccos(np.clip((ends @ ends.T)[np.triu_indices(3, 1)], -1.0, 1.0))
        parted.append(apart.min())
        assert len(set(tracer.blocks)) == 3 and apart.min() > 0.30, clump      # none touches another
        assert (ways @ ways.T)[np.triu_indices(3, 1)].min() < 0.5, clump       # not all the same way
    assert np.median(parted) > 0.6


def test_the_tracer_keeps_off_the_blocks_the_voice_is_on():
    tracer, taken = blocks.TracerBlocks(), tuple(np.argsort(-SHELL[:, 2])[:12].tolist())
    for _ in range(90 * 20):
        tracer.step(1.9 * FRAME, VIEWER, taken)
        assert not set(tracer.blocks) & set(taken)
