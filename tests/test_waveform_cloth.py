"""Waveform's cloth and its folds: curves stay curves, folds stay on the cloth, and an even ribbon is left alone."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from core.ribbon_packet import KNOT_ROWS
from core.ribbon_ring import RibbonRing
from core.ribbon_style import RibbonMaterial
from core.waveform_ribbon_dynamics import Gather, PACKET_FLOOR_HEIGHT, RIBBON_CAPACITY, _PacketTerms
from rendering.gl_programs.ribbon import BOW_STATIONS, BOW_STRIPS, CLOTH_STATIONS, CLOTH_STRIPS
from tests.test_waveform_ribbon_dynamics import controls, primed

FOLDED = Gather(amount=1., open=.7, spacing=11., turn=1., sink=1., variety=1., lean=.6, fan=.8, arch=1.)


def folds(gather, step):
    """The fold terms along 200 units of cloth, a knot every ``step``."""
    terms = SimpleNamespace(u=np.repeat(np.arange(0., 200., step)[None], RIBBON_CAPACITY, 0), _gathered=None)
    return _PacketTerms.gathered(terms, gather)


def played(gather, seconds=2., level=1.):
    model = primed(replace(controls(), gather=gather))
    for _ in range(int(seconds*90)):
        model.advance(1/90, bands=(level, level, level), intensity=level, presence=level)
    return model.snapshot().packet


def paths(packet):
    data = np.frombuffer(packet.payload, np.float32).reshape(packet.instances, -1, 4).astype(float)
    for row in data:
        count, start, capacity = int(row[0, 0]), int(row[1, 1]), int(row[1, 2])
        order = (start+np.arange(count)) % capacity
        yield row[4::KNOT_ROWS][order], row[5::KNOT_ROWS, 1][order]


def test_folds_that_shape_nothing_leave_the_packet_as_it_was():
    plain = played(Gather())
    unused = played(Gather(open=1., spacing=7., variety=1., lean=1.))
    assert unused.payload == plain.payload


@pytest.mark.parametrize("gather", [
    FOLDED, replace(FOLDED, variety=0.), replace(FOLDED, open=0.), replace(FOLDED, open=1.), replace(FOLDED, lean=-1.),
    replace(FOLDED, spacing=30., turn=2.)])
def test_folds_have_no_corner(gather):
    """The slope of every term is smooth: over half the step it changes by half as much. At a corner it would not."""
    coarse, fine = (folds(gather, step) for step in (.04, .02))
    for a, b in zip(coarse, fine):
        if np.ndim(a) < 2 or np.shape(a)[-1] < 10:
            continue            # a constant a sheet
        turn = [np.abs(np.diff(values, 2, axis=-1)).max()/step for values, step in ((a, .04), (b, .02))]
        assert turn[1] <= .6*turn[0]+1e-9


def test_varied_folds_differ_in_depth_and_not_in_length():
    """Folds of unlike lengths ran straight in one place and spiked in the next."""
    _left, turned, _fanned, waist, _rise = folds(replace(FOLDED, open=0., lean=0.), .02)
    pace = np.diff(turned[0])
    assert pace.max() < 1.6*np.median(pace) and pace.min() > .4*np.median(pace)
    peaks = waist[0][1:-1][(waist[0][1:-1] > waist[0][:-2]) & (waist[0][1:-1] >= waist[0][2:])]
    assert len(peaks) > 10 and np.ptp(peaks) > .4


@pytest.mark.parametrize("level", [0., 1.])
def test_a_sunk_waist_stays_above_the_floor(level):
    for rows, twist in paths(played(FOLDED, level=level)):
        assert (rows[:, 1]+PACKET_FLOOR_HEIGHT-np.abs(rows[:, 3]*np.cos(twist))).min() > 0.


def test_the_folds_leave_the_music_its_height():
    """Louder is higher with folds as without: they are laid over the wave, never in place of it."""
    for gather in (Gather(), FOLDED):
        quiet, loud = (np.mean([np.std(rows[:, 1]) for rows, _twist in paths(played(gather, level=level))])
                       for level in (0., 1.))
        assert loud > 1.1*quiet


def _longest_packet():
    ring = RibbonRing(3, colours=[(.5, .1, .1, 1.)]*3)
    for i in range(256):
        ring.append(i/6, [(-52.+i*.27, 2., .65*(j-1)) for j in range(3)], [.6, .5, .4], twists=.1*i)
    return ring.packet()


@pytest.mark.parametrize("cloth, stations, strips", [(1., CLOTH_STATIONS, CLOTH_STRIPS), (0., BOW_STATIONS, BOW_STRIPS)])
def test_cloth_and_light_are_cut_as_the_vertex_stage_cuts_them(cloth, stations, strips):
    """What the values ask the core to draw is what the vertex stage cuts, inside what the record admits."""
    from core.visualizer_engine.waveform_native_schema import CAPACITIES
    from rendering.quick.scene3d.ribbon_values import RibbonValues

    packet = _longest_packet()
    material = RibbonMaterial(cross_curve=.8, strand_body=cloth)
    draw = dict(shading="light", viewport=(1920, 1080), view=tuple(np.eye(4).flatten()), material=material,
                sweep_axis=(1., 0., 0.))
    values, whole = RibbonValues().ribbon(packet, tuple(np.eye(4).flatten()), **draw)
    assert values["uSurface"][1] == strips
    assert whole == 255*stations*strips*6
    seen, drawn = RibbonValues().ribbon(packet, tuple(np.eye(4).flatten()), continuation=(-200., 200., 2048), **draw)
    assert seen["uDrawCounts"][0] == whole
    assert drawn <= CAPACITIES["ribbon_vertices"]
