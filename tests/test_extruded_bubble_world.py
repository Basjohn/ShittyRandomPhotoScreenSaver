"""Physical EB seams: world births, reacted contacts and continuous lifetime/union geometry."""
import math
import random
from dataclasses import replace

import pytest

from widgets.spotify_visualizer.extruded_bubble_geometry import WORLD_HALF, WORLD_UNIT, upstream_source, stream_basis
from widgets.spotify_visualizer.extruded_bubble_simulation import (
    ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput, _Bubble, stream_vector,
)


def controlled(*positions, collision=(1., 0., 0.), strength=(0., 0.)):
    sim = ExtrudedBubbleSimulation(71)
    sim._filled = True
    sim._bubbles = [_Bubble(i + 1, True, *point, 1., 0., alpha=1.) for i, point in enumerate(positions)]
    sim._next_ident = len(positions) + 1
    controls = ExtrudedBubbleControls(large_count=(len(positions),) * 2, mid_count=(0, 0),
        collision=collision, breathing=strength, stream_speed=(0, 0), drift=(0, 0), sway=0)
    return sim, controls


@pytest.mark.parametrize('direction', [stream_vector(0, 0), stream_vector(90, 0), stream_vector(35, 40)])
def test_upstream_births_use_fixed_physical_faces_and_inflow_area_weights(direction):
    rng = random.Random(32)
    counts = [0, 0, 0]
    for _ in range(3000):
        p = upstream_source(rng, direction)
        assert all(abs(v) <= h for v, h in zip(p, WORLD_HALF))
        face = [i for i in range(3) if abs(abs(p[i]) - WORLD_HALF[i]) < 1e-8]
        assert len(face) == 1
        i = face[0]
        assert p[i] * direction[i] < 0
        counts[i] += 1
    weights = [abs(direction[i]) * WORLD_HALF[(i + 1) % 3] * WORLD_HALF[(i + 2) % 3] for i in range(3)]
    assert [v / 3000 for v in counts] == pytest.approx([v / sum(weights) for v in weights], abs=.025)


@pytest.mark.parametrize('height',[0.,40.,82.,88.,89.999,90.])
def test_world_transverse_axes_are_orthonormal_even_for_oblique_depth_streams(height):
    direction=stream_vector(35.,height)
    across,depth=stream_basis(direction)
    axes=(direction,across,depth)
    for i,a in enumerate(axes):
        for j,b in enumerate(axes):
            assert sum(x*y for x,y in zip(a,b))==pytest.approx(1. if i==j else 0.,abs=1e-9)


def test_production_column_births_reproject_to_the_actual_upstream_boundary():
    sim=ExtrudedBubbleSimulation(89)
    controls=ExtrudedBubbleControls(columns=1.)
    direction=stream_vector(35.,40.)
    for _ in range(300):
        sim._spawn(True,controls,direction,anywhere=False)
        b=sim._bubbles[-1]
        entry=tuple(p+d*.08*WORLD_UNIT for p,d in zip((b.x,b.y,b.z),direction))
        assert all(abs(v)<=h+1e-8 for v,h in zip(entry,WORLD_HALF))
        assert any(abs(abs(v)-h)<1e-8 and v*d<0 for v,h,d in zip(entry,WORLD_HALF,direction))


def test_expanded_contact_uses_snapshot_radius_across_old_grid_cells_and_does_not_snap_on_fusion():
    sim, controls = controlled((-3., 0., -8.), (3., 0., -8.), strength=(1., 1.))
    sim._body_big_envelope = .8
    before = [(b.x, b.y, b.z) for b in sim._bubbles]
    state = sim.advance(MusicInput(0., True), controls)
    assert state.bubbles[3] > 3.  # actual reacted surfaces meet, nominal radii do not
    assert state.clusters[0] == 2.
    assert [(b.x, b.y, b.z) for b in sim._bubbles] == before
    assert all(b.current_radius == state.bubbles[i * 8 + 3] for i, b in enumerate(sim._bubbles))
    from widgets.spotify_visualizer.extruded_bubble_simulation import _FUSE_RATIO
    ratios = []
    for _ in range(600):
        previous = [(b.x, b.y, b.z) for b in sim._bubbles]
        state = sim.advance(MusicInput(1/120, False), controls)
        a, b = sim._bubbles
        # Laid out on the displayed radii: the drawn shells hold their overlap however the physical radius jumps.
        ratios.append(math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) / (a.visual_radius + b.visual_radius))
        # No snap (one would move a shell by about its radius, > 3 here); the crest's quadratic release contracts
        # quickly, and since 8.13 the displayed radius follows a fall as fast as a rise (no slow release).
        assert max(math.dist(old, (b.x, b.y, b.z)) for old, b in zip(previous, sim._bubbles)) < .06
    # From where they touched, the pair draws steadily into a merge and stays merged through deep contraction.
    assert all(later <= earlier + 1e-9 for earlier, later in zip(ratios, ratios[1:]))
    assert ratios[-1] == pytest.approx(_FUSE_RATIO, abs=1e-3)


def test_tiny_reacted_surfaces_do_not_collide_just_because_nominal_radii_overlap():
    sim, controls = controlled((-.5, 0., -8.), (.5, 0., -8.), strength=(1., .6))     # the deepest rest
    state = sim.advance(MusicInput(0., False), controls)
    from widgets.spotify_visualizer.extruded_bubble_simulation import _LARGE_REACTION
    assert state.bubbles[3] == pytest.approx(_LARGE_REACTION[1])
    assert not state.clusters


def test_quiet_small_contacts_use_the_larger_resting_shell():
    sim,c = controlled((-.5,0.,-8.),(.5,0.,-8.),collision=(0.,0.,1.))
    for bubble in sim._bubbles:
        bubble.large = False
    c = replace(c,large_count=(0,0),mid_count=(2,2),small_pulse=(.112,.8))
    sim.advance(MusicInput(1/90,False),c)
    a,b = sim._bubbles
    from widgets.spotify_visualizer.extruded_bubble_simulation import _reaction_scale, _SMALL_REACTION
    rest = _reaction_scale(c.small_pulse, 0., *_SMALL_REACTION)
    assert .5 < rest < 1.
    assert a.current_radius == pytest.approx(rest)
    assert b.current_radius == pytest.approx(rest)
    assert a.x < -.5 and b.x > .5


def test_third_member_keeps_existing_union_edges_and_admitted_positions():
    sim, controls = controlled((0., 0., -8.), (1.8, 0., -8.))
    sim.advance(MusicInput(0., False), controls)
    cluster = next(iter(sim._clusters.values()))
    edge = cluster.edges[0]
    sim._bubbles.append(_Bubble(3, True, 3.6, 0., -8., 1., 0., alpha=1.))
    before = [(b.x, b.y, b.z) for b in sim._bubbles]
    controls = replace(controls, large_count=(3, 3))
    sim.advance(MusicInput(0., False), controls)
    cluster = next(iter(sim._clusters.values()))
    assert len(cluster.members) == 3 and edge in cluster.edges
    assert [(b.x, b.y, b.z) for b in sim._bubbles] == before
    for _ in range(30):
        previous = [(b.x, b.y, b.z) for b in sim._bubbles]
        sim.advance(MusicInput(1/120, False), controls)
        assert max(math.dist(old, (b.x, b.y, b.z)) for old, b in zip(previous, sim._bubbles)) < .025   # merging, never snapping
    cluster = next(iter(sim._clusters.values()))
    assert len(cluster.members) == 3 and {e[:3] for e in cluster.edges} >= {edge[:3]}   # the same union, drawing together


def test_bounce_is_gradual_and_continues_after_event_choice():
    sim, controls = controlled((-.5, 0., -8.), (.5, 0., -8.), collision=(0., 0., 1.))
    before = [b.x for b in sim._bubbles]
    sim.advance(MusicInput(1/120, False), controls)
    after = [b.x for b in sim._bubbles]
    # No snap: one 1/120 s step resolves only a small share of the overlap (the pair then
    # keeps separating; the old 0.01 bound encoded a nudge slower than the flow, which rubbed).
    overlap = 2. - (before[1] - before[0])
    assert 0 < max(abs(a-b) for a, b in zip(after, before)) < .1 * overlap
    for _ in range(120):
        sim.advance(MusicInput(1/120, False), controls)
    assert sim._bubbles[1].x - sim._bubbles[0].x > after[1] - after[0] + .5


def test_contact_bounces_an_existing_cluster_as_one_without_splitting_members():
    sim, controls = controlled((-.5,0.,-8.),(.5,0.,-8.))
    sim.advance(MusicInput(0.,False),controls)
    sim._bubbles.append(_Bubble(3,True,1.9,0.,-8.,1.,0.,alpha=1.))
    before = [b.x for b in sim._bubbles]
    sim.advance(MusicInput(.01,False),replace(controls,large_count=(3,3),collision=(0.,0.,1.)))
    delta = [b.x-old for b,old in zip(sim._bubbles,before)]
    assert delta[0] == pytest.approx(delta[1]) and delta[0] < 0 < delta[2]


def test_pop_is_gentle_opacity_only_and_does_not_brighten_a_partly_faded_shell():
    sim, controls = controlled((0., 0., -8.), collision=(0., 0., 0.))
    b = sim._bubbles[0]
    b.alpha = b.pop_alpha = .4
    b.popping = 0.
    states = [sim.advance(MusicInput(1/120, False), controls) for _ in range(144)]
    assert len(states[-1].bubbles) == 8
    alphas = [s.bubbles[4] for s in states]
    assert all(a >= b for a, b in zip(alphas, alphas[1:]))
    assert alphas[-1] == pytest.approx(.2)
    assert min(s.bubbles[3] for s in states) == max(s.bubbles[3] for s in states) == 1.


@pytest.mark.parametrize('victim',[0,1,2])
def test_pruning_each_member_preserves_survivor_positions_and_only_connected_unions(victim):
    sim,controls=controlled((-1.8,0.,-8.),(0.,0.,-8.),(1.8,0.,-8.))
    sim.advance(MusicInput(0.,False),controls)
    assert len(next(iter(sim._clusters.values())).members)==3
    for _ in range(600):                      # let the union finish merging, so only pruning can move anyone
        sim.advance(MusicInput(1/120,False),controls)
    before={b.ident:(b.x,b.y,b.z) for b in sim._bubbles}
    # A member gone. A pop or a leaving member now takes its whole formation (test_a_formation_pops_and_retires_as_one),
    # so the prune's own contract is exercised directly: removal as the fades step does it, then the prune.
    gone=sim._bubbles[victim].ident
    sim._bubbles=[b for b in sim._bubbles if b.ident!=gone]
    sim._prune_clusters()
    sim.advance(MusicInput(0.,False),controls)
    sim.advance(MusicInput(.01,False),controls)
    for b in sim._bubbles:
        if b.ident in before:assert (b.x,b.y,b.z)==pytest.approx(before[b.ident],abs=1e-4)
    assert bool(sim._clusters)==(victim!=1)


def _steered(drift_direction, steps=90):
    """Bubbles on a ring around the stream axis, music playing, no stream travel/sway/collisions."""
    from widgets.spotify_visualizer.extruded_bubble_geometry import WORLD_CENTER
    direction = stream_vector(0., 0.)
    across, depth = stream_basis(direction)
    ring = 1.5 * WORLD_UNIT * .2
    starts = [tuple(c + ring * (math.cos(a) * u + math.sin(a) * v) for c, u, v in zip(WORLD_CENTER, across, depth))
              for a in (i * math.tau / 8 for i in range(8))]
    sim, controls = controlled(*starts, collision=(0., 0., 0.))
    controls = replace(controls, drift=(1., 1.), drift_direction=drift_direction, collision_scope="off")
    before = {b.ident: (b.x, b.y, b.z) for b in sim._bubbles}
    for _ in range(steps):
        sim.advance(MusicInput(1 / 60, True, .7, (), (.6, .5, .3)), controls)
    moved = {b.ident: ((b.x, b.y, b.z), before[b.ident]) for b in sim._bubbles}
    return moved, direction, across, WORLD_CENTER


def _mean_across(moved, across):
    return sum(sum((p - q) * u for p, q, u in zip(after, start, across)) for after, start in moved.values()) / len(moved)


def test_left_and_right_drift_steer_the_field_to_opposite_sides_of_the_stream():
    left, _, across, _ = _steered("left")
    right, _, _, _ = _steered("right")
    wander, _, _, _ = _steered("wander")
    assert _mean_across(left, across) < -.05 * WORLD_UNIT < .05 * WORLD_UNIT < _mean_across(right, across)
    assert abs(_mean_across(wander, across)) < .5 * min(-_mean_across(left, across), _mean_across(right, across))


@pytest.mark.parametrize("kind, sign", [("swirl_ccw", 1.), ("swirl_cw", -1.)])
def test_swirl_orbits_the_stream_axis_and_widens(kind, sign):
    moved, direction, _, centre = _steered(kind)
    for after, start in moved.values():
        r0 = [p - c for p, c in zip(start, centre)]
        r1 = [p - c for p, c in zip(after, centre)]
        # Signed turn about the stream axis (right-hand rule), and a wider orbit than at the start.
        turn = sum(d * x for d, x in zip(direction, (r0[1] * r1[2] - r0[2] * r1[1],
                                                       r0[2] * r1[0] - r0[0] * r1[2],
                                                       r0[0] * r1[1] - r0[1] * r1[0])))
        assert sign * turn > 0
        def radial(r):
            along = sum(a * d for a, d in zip(r, direction))
            return math.sqrt(sum((a - along * d) ** 2 for a, d in zip(r, direction)))
        assert radial(r1) > radial(r0)


def test_flow_follows_passages_inside_the_authored_speed_and_drift_ranges():
    speed_range, drift_range = (0.05, 0.2), (0.2, 0.8)
    controls = ExtrudedBubbleControls(large_count=(3, 3), mid_count=(4, 4), stream_speed=speed_range,
                                      drift=drift_range, collision_scope="off")

    def settle(bands, passage, onsets=False):
        sim = ExtrudedBubbleSimulation(7)
        peak_speed = peak_drift = 0.0
        for i in range(600):
            hits = (("kick", 1.0),) if onsets and i % 12 == 0 else ()
            sim.advance(MusicInput(1 / 60, True, passage, hits, bands), controls)
            peak_speed, peak_drift = max(peak_speed, sim._speed), max(peak_drift, sim._drift)
        return sim._speed, sim._drift, peak_speed, peak_drift

    quiet = settle((.30, .25, .10), .15)
    loud = settle((.80, .70, .45), 1.)
    hammered = settle((.95, .90, .60), 1., onsets=True)
    # A quiet passage and a full one sit far apart within the authored range (test-owned ranges).
    assert loud[0] - quiet[0] > .8 * (speed_range[1] - speed_range[0])
    assert loud[1] - quiet[1] > .8 * (drift_range[1] - drift_range[0])
    # Onset and sustained lifts never pass the loud handle.
    assert hammered[2] <= speed_range[1] and hammered[3] <= drift_range[1]
