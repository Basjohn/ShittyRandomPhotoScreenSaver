"""Travel Direction: the history's one sign (Flow.direction).

Every history computation (dynamics, pulses, Frozen Past, Tilt Shift, sparks, strands, end fades) works on the history
axis, so the packet is byte-identical either way; the scene mirrors that axis into the world once. Default draws
exactly the pre-option pixels; Left To Right is the mirror image (head entering at the left, the reduced fields
mirrored with it), the world colour grade stays where it is, and a live change fades the ribbons out and back in.
Test-owned controls and fixtures only; no preset value is read.
"""
from dataclasses import replace
import numpy as np
import pytest
import core.waveform_ribbon_dynamics as dyn
from core.waveform_ribbon_scene import Flow
from tests.test_waveform_ribbon_mode import parameters
from tests.test_waveform_trough_clearance import LOUD, deep_model

KEY = 'waveform_ribbon_travel_direction'


def directed(model, direction):
    scene = model.controls.scene
    return replace(model.controls, scene=replace(scene, flow=replace(scene.flow, direction=direction)))


def run(model, ticks, controls=None):
    snapshots = []
    for index in range(ticks):
        snapshots.append(model.advance(1/90, hit=1. if index % 30 == 0 else 0., controls=controls, **LOUD))
    return snapshots


def test_travel_direction_is_one_canonical_choice_resolved_into_the_flow():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
    control = next(c for c in require_mode_settings('waveform_ribbon').controls if c.key == KEY)
    # The stream's direction heads the Stream bucket (step 9, 12 Dec), beside Stream Speed.
    assert control.bucket == 'stream' and set(control.choices) == {'Right To Left', 'Left To Right'}
    values = parameters()
    assert values[KEY] == 'Right To Left' and CompiledWaveformSettings(values).base.flow.direction == Flow().direction == 1.
    values[KEY] = 'Left To Right'
    compiled = CompiledWaveformSettings(values)
    assert compiled.base.flow.direction == -1. and compiled.controls.scene.flow.direction == -1.
    # The recipe carries the PUBLISHED direction, not the request.
    from types import SimpleNamespace
    published = SimpleNamespace(ready=False, passage=0., drives={}, realized={}, direction=1.)
    assert compiled.scene(published).flow.direction == 1.


def test_studio_leads_the_flow_group_with_it():
    from ui.studio.waveform_adapter import build_schema
    schema = build_schema()
    prop = schema.find(KEY)
    assert (prop.workspace, prop.group) == ('composition', 'Flow')
    flow = sorted((p for p in schema.properties if p.group == 'Flow'), key=lambda p: p.priority)
    assert flow[0].id == KEY


@pytest.mark.parametrize('tilt', (False, True))
def test_packets_are_identical_either_way_and_the_direction_is_published(tilt):
    a, b = deep_model(), deep_model()
    for model in (a, b):
        model.controls = replace(model.controls, tilt_shift=tilt)
    b.controls = directed(b, -1.)
    b.direction = -1.                     # built that way: no fade
    left, right = run(a, 240), run(b, 240)
    for x, y in zip(left, right):
        assert x.packet.payload == y.packet.payload
        assert x.direction == 1. and y.direction == -1.


def test_a_live_change_fades_out_swaps_hidden_and_fades_back_without_touching_the_history():
    steady, switched = deep_model(), deep_model()
    run(steady, 120); run(switched, 120)
    want = directed(switched, -1.)
    shares, published, alphas = [], [], []
    for index in range(270):
        hit = 1. if index % 30 == 0 else 0.
        reference = steady.advance(1/90, hit=hit, **LOUD)
        snapshot = switched.advance(1/90, hit=hit, controls=want, **LOUD)
        shares.append(switched.direction_share); published.append(snapshot.direction)
        alphas.append(np.frombuffer(snapshot.packet.payload, np.float32).reshape(dyn.RIBBON_CAPACITY, -1, 4)[0, 2, 3])
    shares, published = np.asarray(shares), np.asarray(published)
    swap = int(np.argmax(published < 0.))
    assert 0 < swap and (published[swap:] == -1.).all()
    assert shares[swap] == 0. and (shares[:swap] > 0.).all()                                       # swapped hidden
    assert (np.diff(shares[:swap+1]) <= 0.).all() and (np.diff(shares[swap:]) >= 0.).all()        # out, then in
    assert np.abs(np.diff(shares)).max() < 2.*(1/90)/dyn.DIRECTION_FADE                           # never a pop
    assert shares[-1] == 1.
    # Negative control: during the change the packet differs; after it the history is exactly the untouched one.
    assert reference.packet.payload == snapshot.packet.payload
    assert min(alphas) < .02


def test_the_world_grade_stays_in_the_world():
    from core.waveform_ribbon_scene import Recipe
    from rendering.quick.scene3d.waveform_values import colour_grade, gradient_at
    from rendering.quick.scene3d.waveform_plan import history_grade
    nodes, (x0, x1), share = colour_grade(Recipe(grade_range=(-4., 9.)), .6)[:3]
    mirrored, (m0, m1), _ = history_grade((nodes, (x0, x1), share), np.diag((-1., 1., 1., 1.)))
    world = np.linspace(-12., 12., 97)
    def at(stops, low, high, x): return gradient_at(stops, np.clip((x-low)/(high-low), 0., 1.))
    np.testing.assert_allclose(at(mirrored, m0, m1, -world), at(nodes, x0, x1, world), atol=1e-12)
    assert np.abs(at(nodes, x0, x1, -world)-at(nodes, x0, x1, world)).max() > .1   # negative control
    assert history_grade((nodes, (x0, x1), share), None) == (nodes, (x0, x1), share)


def test_head_enters_on_the_left_through_the_studio_projection():
    from types import SimpleNamespace
    from ui.studio.waveform_adapter import ribbon_world_points
    model = deep_model(); snapshot = run(model, 30)[-1]
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
    base = CompiledWaveformSettings(parameters()).base
    for direction in (1., -1.):
        frame = SimpleNamespace(packet=snapshot.packet, travel=snapshot.travel,
                                scene=replace(base, flow=replace(model.controls.scene.flow, direction=direction)))
        points = ribbon_world_points(frame, 0)
        head, tail = points[-1, 0], points[0, 0]         # axial (chronological) order: newest last
        assert np.sign(head) == direction and np.sign(head-tail) == direction
