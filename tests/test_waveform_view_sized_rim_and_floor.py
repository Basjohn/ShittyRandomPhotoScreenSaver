"""Pulse Rim and the floor lift sized from what the card's camera shows (6 Nov follow-ups to the in-view pulse).

* Pulse Rim reads the published field against one reference level set where a swell carried half the injected
  energy. Every band now carries a full release (Centre Out's two as well, 7 Nov night), so every band in Travelling
  Pulse and Frozen Past publishes RIM_EDGE_SHARE of its light: edge and Centre Out bands light the rims alike, and
  Group Wave and Whole Swell publish their level itself.
* The floor lift considers only the knots the camera can show (the card's visible span plus a lookahead), not a fixed
  +-TROUGH_VIEW: an unseen trough no longer lifts the ribbon, a visible one still does.

Test-owned controls and inputs; structure only, never authored values. Negative controls: Group Wave publishes its
level unscaled, and the model without a supplied span (the fixed +-TROUGH_VIEW)."""
from dataclasses import replace

import pytest
import numpy as np
import core.waveform_ribbon_dynamics as dyn
from core.waveform_ribbon_dynamics import PulseControls
from tests.test_waveform_ribbon_dynamics import controls, primed

DT = 1/90
SPAN = (-16., 16.)
VIEW = (dyn.PULSE_GRID >= SPAN[0]) & (dyn.PULSE_GRID <= SPAN[1])


def model_for(direction, span=SPAN, mode='Travelling Pulse'):
    model = primed(replace(controls(), rotation_enabled=False,
                           pulse=PulseControls(direction=direction, speed=12., fade=2.5, width=2.5, mode=mode)))
    if span is not None:
        model.advance(0., bands=(0., 0., 0.), intensity=0., presence=0., view_span=span)
    return model


def in_view(direction):
    """Median over a beating passage of the in-view max of the published rim field and of the appearance level."""
    model, published, level = model_for(direction), [], []
    for index in range(round(12/DT)):
        snapshot = model.advance(DT, bands=(.6, .5, .4), intensity=.75, presence=1., hit=.6 if index % 45 == 0 else 0.)
        if index*DT >= 4.:
            published.append(np.frombuffer(snapshot.pulse, np.float32)[VIEW].max())
            level.append(model._level[VIEW].max())
    return np.median(published), np.median(level)


def test_an_edge_swell_lights_the_rims_as_strongly_as_a_centre_out_swell_not_more():
    (edge, edge_level), (centre, centre_level) = in_view('Head To Tail'), in_view('Centre Out')
    assert .6 <= edge/centre <= 1.35, (edge, centre)
    assert abs(edge/edge_level-dyn.RIM_EDGE_SHARE) < 1e-6 and abs(centre/centre_level-dyn.RIM_EDGE_SHARE) < 1e-6


@pytest.mark.parametrize('direction', ('Head To Tail', 'Centre Out'))
def test_every_band_publishes_the_rim_share_and_the_set_modes_their_level(direction):
    for mode, share in (('Travelling Pulse', dyn.RIM_EDGE_SHARE), ('Frozen Past', dyn.RIM_EDGE_SHARE),
                        ('Group Wave', 1.)):
        model = model_for(direction, mode=mode)
        for index in range(round(3/DT)):
            snapshot = model.advance(DT, bands=(.6, .5, .4), intensity=.75, presence=1., hit=.6 if index % 45 == 0 else 0.)
        assert model._level.max() > 0., mode
        expected = model._level if share == 1. else model._level*share
        assert snapshot.pulse == expected.astype(np.float32).tobytes(), mode


def lift_for(trough_x, span):
    """The whole-ribbon lift target the floor rule sets for a single deep trough at scene x ``trough_x``."""
    model = model_for('Centre Out', span=span)
    model.advance(DT, bands=(.3, .3, .3), intensity=.5, presence=1.)
    x = np.tile(np.linspace(-40., 40., 401), (dyn.RIBBON_CAPACITY, 1))
    height = np.zeros_like(x)
    hang = np.where(np.abs(x-trough_x) < .5, 3., .1)          # a sheet hanging 3 units below rest at one place only
    model._trough_time = None                                  # the first call takes the target at once
    return float(model._height_shift(height, hang, 1., x).max())


def test_only_troughs_the_camera_can_show_lift_the_ribbon():
    canonical = (-5.24, 5.24)
    assert lift_for(3., canonical) > 1.               # a visible trough lifts
    assert lift_for(20., canonical) == 0.             # one far beyond the view and its lookahead does not ...
    assert lift_for(20., None) > 1.                   # ... (negative control: the fixed +-TROUGH_VIEW lifted for it)
    assert lift_for(20., SPAN) > 1.                   # and a larger card that shows (near) it does


def test_the_lookahead_lifts_for_a_trough_just_before_it_enters_the_view():
    model = model_for('Centre Out', span=(-5.24, 5.24))
    _visible, _centre, half = model._trough_view(np.zeros(1))
    assert half > 5.24
    assert lift_for(5.24+.5*(half-5.24), (-5.24, 5.24)) > 1.


def test_the_floor_lift_counts_the_ribbon_drawn_on_past_its_history():
    """A short history (a slow stream's first minute) ends inside the view and is drawn on as a wave: its lowest point
    there lifts the ribbon too. A history that reaches both ends of the view adds nothing (negative control)."""
    from core.ribbon_continuation import continued_values

    def lift(reach):
        model = model_for('Centre Out')
        model.advance(DT, bands=(.3, .3, .3), intensity=.5, presence=1.)
        x = np.tile(np.linspace(-reach, reach, 40*int(reach)+1), (dyn.RIBBON_CAPACITY, 1))
        # Above rest all along its history, falling to rest at both ends: drawn on, it keeps falling below.
        height, hang = 3.*(reach-np.abs(x)), np.full_like(x, .1)
        model._trough_time = None
        return float(model._height_shift(height, hang, 1., x).max()), x, height, model._waves()

    short, x, height, waves = lift(8.)
    long, *_ = lift(60.)
    assert long == 0.
    knots = np.zeros((x.shape[1], 2, 4))
    knots[:, 0, 0], knots[:, 0, 1], knots[:, 0, 3] = x[0], height[0], 1.
    drawn = np.array([continued_values(knots[:-dyn.ANCHOR_INSET], np.linspace(8., 24., 800), False, wave)[:, 0]
                      for wave in waves])
    assert short > .2 and abs(short-(.1-drawn.min()-1.)) < .01  # what the drawn continuation sinks past the room of 1


def drawn_on(roll, view, phase=.4, ahead=0):
    """What ``_drawn_on_depth`` says of one full ring whose oldest knot is in slot ``roll``, and what is drawn."""
    from core.ribbon_continuation import anchored_values

    u = np.arange(256)*.1
    x = u+.15*np.sin(.9*u)-12.8
    y = 1.4*np.sin(.7*x+1.)+.8*np.sin(1.5*x)
    knots = np.zeros((256, 2, 4))
    knots[:, 0, 0], knots[:, 0, 1], knots[:, 0, 3] = x, y, 1.
    said = dyn.WaveformDynamics._drawn_on_depth(np.roll(y, roll)[None], np.zeros((1, 256)), np.roll(x, roll)[None], -view, view,
                                                phase, ahead)
    beyond = np.linspace(.3, 8., 800)
    lowest = min(anchored_values(knots, x[2]-beyond, phase, True)[:, 0].min(),
                 anchored_values(knots, x[-1]+beyond, phase, False)[:, 0].min())
    return said, -lowest


@pytest.mark.parametrize('roll', (0, 1, 100, 253, 255))
def test_the_drawn_on_depth_is_the_drawn_curves_wherever_the_ring_has_turned_to(roll):
    """The columns are ring slots: past the first 256 knots the oldest one is in any of them (22 Dec: fixed columns were
    read, so a history that filled the view lifted ribbons and one that did not went unseen)."""
    said, drawn = drawn_on(roll, 20.)
    assert abs(float(said[0, 0])-drawn) < .02
    assert drawn_on(roll, 10.)[0] is None


def test_the_drawn_on_depth_does_not_step_when_a_knot_is_admitted():
    """At phase 1 the anchors lie on the knots they start from at phase 0 of the next history."""
    x = np.arange(257)*.1-12.8
    y = 1.4*np.sin(.7*x+1.)+.8*np.sin(1.5*x)
    zero = np.zeros((1, 256))
    for ahead in (0, 3):
        last = dyn.WaveformDynamics._drawn_on_depth(y[None, :256], zero, x[None, :256], -20., 20., 1., ahead)
        turned = np.roll(y[1:], 1)[None], np.roll(x[1:], 1)[None]
        new = dyn.WaveformDynamics._drawn_on_depth(turned[0], zero, turned[1], -20., 20., 0., ahead)
        assert abs(float(last[0, 0]-new[0, 0])) < (1e-6 if ahead == 0 else .05)


def test_a_frozen_past_reads_each_ribbon_in_the_order_of_its_history():
    """The held offsets are the same whichever slot holds the oldest knot."""
    def held(roll):
        model = model_for('Centre Out')
        model.advance(DT, bands=(.3, .3, .3), intensity=.5, presence=1.)
        x = np.tile(np.linspace(-12., 12., 256), (dyn.RIBBON_CAPACITY, 1))
        shown = model._frozen_vertical(np.roll(x, roll, axis=1), np.roll(np.sin(x), roll, axis=1))
        return np.roll(shown, -roll, axis=1)

    assert np.abs(held(100)-held(0)).max() < 1e-9
