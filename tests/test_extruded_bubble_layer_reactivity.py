"""Extruded Bubble's Motion section and per-layer speed (1B.10a; Motion_Reactivity_Viewport_Plan.md §1.2a).

Relations only: no editable value is pinned (defaults come from ``require_canonical_default``), every music input is
test-owned, and each check carries a negative control that fails with its change reverted.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from widgets.spotify_visualizer.extruded_bubble_simulation import (
    ExtrudedBubbleControls, ExtrudedBubbleSimulation, MusicInput,
)

PREFIX = "extruded_bubble_"
LAYERS = (PREFIX + "particle_reactivity", PREFIX + "microbubble_reactivity")
QUIET = MusicInput(1 / 60, True, .12, (), (.1, .08, .05))
LOUD = MusicInput(1 / 60, True, .9, (), (.9, .7, .5))
IDLE = MusicInput(1 / 60, False)


def _spec():
    from core.settings.visualizer_mode_settings import require_mode_settings
    return require_mode_settings("extruded_bubble")


def _default_controls():
    """The simulation's controls from every presentation control at its canonical default."""
    from core.settings.default_contract import require_canonical_default
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import controls_from_parameters
    spec = _spec()
    defaults = {c.key: require_canonical_default(f"widgets.spotify_visualizer.{c.key}")
                for c in spec.presentation_controls()}
    return controls_from_parameters({c.key: c.admit(defaults[c.key], defaults[c.key])
                                     for c in spec.presentation_controls()})


def _run(controls, phases, seed=411):
    """Per phase: the (stream, particle, microbubble) velocity of the phase's last second, world units/s."""
    sim = ExtrudedBubbleSimulation(seed)
    out = {}
    for name, music, ticks in phases:
        marks = []
        for _ in range(ticks):
            snap = sim.advance(music, controls)
            marks.append((snap.time, snap.travel, snap.particle_travel, snap.microbubble_travel))
        (t0, *a), (t1, *b) = marks[-60], marks[-1]
        out[name] = tuple((y - x) / (t1 - t0) for x, y in zip(a, b))
    return out


PHASES = (("quiet", QUIET, 360), ("loud", LOUD, 360), ("idle", IDLE, 240))


# ----------------------------------------------------------------------------------------------------- the spec
def test_motion_holds_stream_speed_drift_the_path_and_both_layers():
    spec = _spec()
    bucket = {c.key: c.bucket for c in spec.controls}
    motion = {PREFIX + k for k in ("stream_direction", "emission_geometry", "stream_speed", "drift", "drift_direction")}
    assert all(bucket[key] == "motion" for key in motion | set(LAYERS))
    # The per-population gains stay in their own bucket, which no longer holds master Drift.
    assert {k for k, b in bucket.items() if b == "drift"} >= {PREFIX + "drift_chains", PREFIX + "sway"}
    assert not {k for k, b in bucket.items() if b == "drift"} & motion


def test_new_ranges_are_extruded_bubble_own_and_their_defaults_are_the_stream():
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_settings import Range, require_mode_settings
    spec = _spec()
    controls = {c.key: c for c in spec.controls}
    bubble = {c.key for c in require_mode_settings("bubble").controls}
    for key in LAYERS:
        control = controls[key]
        assert isinstance(control, Range) and key not in bubble
        low, high = control.admit(require_canonical_default(f"widgets.spotify_visualizer.{key}"), None)
        assert control.low <= low == high <= control.high        # a flat default: no quiet-to-loud change
        assert control.tooltip and control.tooltip.count(". ") == 0   # one sentence
    # The flat default is the stream itself: the layers' travel equals the stream's, bit for bit (below).


def test_stream_speed_admits_a_stored_scalar_as_equal_ends_and_a_pair_unchanged():
    from core.settings.default_contract import require_canonical_default
    control = next(c for c in _spec().controls if c.key == PREFIX + "stream_speed")
    default = require_canonical_default(f"widgets.spotify_visualizer.{control.key}")
    stored = [min(default), max(default)]
    assert control.admit(stored, default) == stored                     # authored ends kept, no pinning
    assert control.admit(stored[::-1], default) == stored
    scalar = (stored[0] + stored[1]) / 2
    assert control.admit(scalar, default) == [scalar, scalar]
    # Negative control: without the scalar admission a stored single speed is lost to the default.
    assert replace(control, scalar=False).admit(scalar, default) != [scalar, scalar]


# ------------------------------------------------------------------------------------------------ the transport
def test_defaults_give_each_layer_the_stream_travel_exactly():
    controls = _default_controls()
    sim = ExtrudedBubbleSimulation(412)
    for music in (QUIET,) * 120 + (LOUD,) * 120 + (IDLE,) * 60:
        snap = sim.advance(music, controls)
        assert snap.particle_travel == snap.travel and snap.microbubble_travel == snap.travel
    # Negative control: a layer off 1x leaves the stream's travel.
    sim = ExtrudedBubbleSimulation(412)
    moved = replace(controls, particle_reactivity=(1.0, 1.0 + 1e-9))
    for music in (LOUD,) * 30:
        snap = sim.advance(music, moved)
    assert snap.particle_travel != snap.travel and snap.microbubble_travel == snap.travel


@pytest.mark.parametrize("layer", ("particle_reactivity", "microbubble_reactivity"))
def test_each_handle_moves_its_own_layer_at_its_own_end(layer):
    controls = replace(_default_controls(), drift=(0.0, 0.0))
    index = 1 if layer == "particle_reactivity" else 2
    other = 3 - index
    base = _run(controls, PHASES)
    quiet_end = _run(replace(controls, **{layer: (0.25, 1.0)}), PHASES)
    loud_end = _run(replace(controls, **{layer: (1.0, 2.0)}), PHASES)
    for run in (base, quiet_end, loud_end):
        for phase in run:
            assert run[phase][0] == base[phase][0]               # the stream never moves
            assert run[phase][other] == base[phase][other]       # nor the other layer
    # The quiet handle slows the layer in the quiet passage and in silence far more than in the loud one.
    quiet_ratio = quiet_end["quiet"][index] / base["quiet"][index]
    assert quiet_ratio < 0.5 and quiet_end["idle"][index] / base["idle"][index] < 0.5
    assert quiet_end["loud"][index] / base["loud"][index] > quiet_ratio + 0.3
    # The loud handle speeds it in the loud passage far more than in the quiet one.
    loud_ratio = loud_end["loud"][index] / base["loud"][index]
    assert loud_ratio > 1.5 and loud_end["quiet"][index] / base["quiet"][index] < loud_ratio - 0.3


def test_layer_handles_act_with_stream_speed_handles_equal():
    """The layers sit at the stream's own place, which still follows the music when Stream Speed is flat."""
    controls = replace(_default_controls(), drift=(0.0, 0.0), particle_reactivity=(0.5, 1.5))
    flat = replace(controls, stream_speed=(controls.stream_speed[1],) * 2)
    run = _run(flat, PHASES)
    assert run["quiet"][0] == pytest.approx(run["loud"][0])                     # the stream is flat
    assert run["loud"][1] / run["loud"][0] > 1.3 > 0.8 > run["quiet"][1] / run["quiet"][0]


# ------------------------------------------------------------------------------------------- the GPU's inputs
def _drifting_snapshot(controls):
    sim = ExtrudedBubbleSimulation(413)
    snap = None
    for music in (QUIET,) * 30 + (LOUD,) * 90:
        snap = sim.advance(music, controls)
    return snap


def test_drift_steps_carry_each_layer_transport():
    from widgets.spotify_visualizer.extruded_bubble_drift_log import STEP_INDEX, unpack_steps
    controls = replace(_default_controls(), drift_chains=(1.0, 1.0), drift_snow=(1.0, 1.0), drift_specks=(1.0, 1.0),
                       particle_reactivity=(0.5, 1.8), microbubble_reactivity=(1.6, 0.4))
    snap = _drifting_snapshot(controls)
    assert {f.family for f in snap.drift_families} == {"chains", "snow", "specks"}
    last = unpack_steps(snap.drift_steps)[-1]
    assert last[STEP_INDEX["chain_travel"]] == snap.microbubble_travel
    assert last[STEP_INDEX["cloud_travel"]] == snap.particle_travel
    high, low = last[STEP_INDEX["cloud_travel_high"]], last[STEP_INDEX["cloud_travel_low"]]
    assert high + low == pytest.approx(snap.particle_travel, rel=1e-12)
    # Negative control: the layers really are apart here, so a shared travel could not pass.
    assert snap.particle_travel != snap.microbubble_travel != snap.travel


def test_uniforms_read_each_layer_travel():
    from rendering.gl_programs.steady_clock import steady
    from rendering.native.extruded_bubble_values import state_values
    from rendering.native.scene_targets import bucket_pixels
    from rendering.quick.visualizer.implementations import extruded_bubble as eb
    from ui.studio.extruded_bubble_adapter import build_frame, render_parameters
    from core.settings.default_contract import require_canonical_default
    values = {c.key: require_canonical_default(f"widgets.spotify_visualizer.{c.key}")
              for c in _spec().presentation_controls()}
    values.update({LAYERS[0]: [0.5, 1.8], LAYERS[1]: [1.6, 0.4], "scene3d_detail": "High"})
    parameters = render_parameters(values)
    from widgets.spotify_visualizer.extruded_bubble_frame_runtime import controls_from_parameters
    snap = _drifting_snapshot(controls_from_parameters(parameters))
    frame = build_frame(snap, parameters)
    geometry = {"size": (960, 540), "aperture": 1.0, "allocation": (bucket_pixels(960), bucket_pixels(540)),
                "shafts": (480, 270)}
    members = state_values(frame, geometry)[0]
    found = {name: value for program in members.values() for name, value in program.items()
             if name in ("uBeadTravel", "uSnowDrift", "uSpeckTravel")}
    assert found["uBeadTravel"] == pytest.approx(steady(eb._BEAD_CLIMB * snap.microbubble_travel))
    assert found["uSnowDrift"] == pytest.approx(steady(eb._SNOW_CARRY * snap.particle_travel))
    assert found["uSpeckTravel"] == pytest.approx(steady(eb._SPECK_CARRY * snap.particle_travel))
    assert found["uSpeckTravel"] != pytest.approx(steady(eb._SPECK_CARRY * snap.travel))   # negative control


# ---------------------------------------------------------------------------------------------------- Studio
def test_studio_motion_section_holds_the_speed_ranges_and_drift_as_range_rows():
    from core.settings.visualizer_mode_settings import Range
    from ui.studio.extruded_bubble_adapter import build_schema
    from ui.studio.schema import RANGE
    schema = build_schema()
    motion = {bucket.key: bucket.title for bucket in _spec().buckets}["motion"]
    wanted = {PREFIX + "stream_speed", *LAYERS, PREFIX + "drift"}
    rows = {p.id: p for p in schema.properties if p.group == motion}
    assert wanted <= set(rows)
    assert all(rows[key].instrument == RANGE for key in wanted)
    # Every spec Range is a range row, one instrument in every section (no Quiet/Peak selector left beside it).
    ranges = {c.key for c in _spec().controls if isinstance(c, Range)}
    assert all(p.instrument == RANGE for p in schema.properties if p.id in ranges)


# ------------------------------------------------------------------------------------ the Studio's range slider
@pytest.fixture
def eb_studio(qt_app, native_core):
    """The real Extruded Bubble Studio shell on the hidden surface, its store holding the canonical defaults."""
    import time
    from core.settings.default_contract import require_canonical_default
    from tools.gl_error_policy import disable_per_call_gl_error_checking
    from tests.test_studio_drag_coalescing import _Presence, _Store
    from ui.studio.controller import StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.surface import HiddenStudioSurface
    disable_per_call_gl_error_checking()
    store = _Store.__new__(_Store)
    store.values = dict(require_canonical_default("widgets.spotify_visualizer"))
    store.commits = 0
    adapter = create_adapter("extruded_bubble")
    adapter.recorded_clips = lambda: ()
    surfaces = []

    def factory(controller):
        surfaces.append(HiddenStudioSurface(controller, size=(1600, 900), present_on_show=False))
        return surfaces[0]
    controller = StudioController(adapter, store, _Presence(), factory)
    assert controller.open()
    surface = surfaces[0]
    for _ in range(3000):
        surface.pump()
        if controller.bridge.viewportStatus != "preparing":
            break
        time.sleep(0.005)
    yield controller, surface, store
    controller.close()


def _range_slider(controller, surface, key):
    from PySide6.QtCore import QPointF
    from tests.test_studio_drag_coalescing import _named, _visible
    controller.bridge.revealProperty(key, 0)
    surface.pump(3)
    found = [s for s in _named(surface.host.root, "rangeSlider")
             if _visible(s) and s.property("propId") == key and 0 <= s.mapToScene(QPointF(0, 0)).y() <= 870]
    assert found, key
    return found[0]


def test_dragging_the_quiet_handle_past_the_loud_one_stops_at_it_in_one_edit(eb_studio):
    from tests.test_studio_drag_coalescing import _Mouse, _named
    controller, surface, store = eb_studio
    key = PREFIX + "stream_speed"
    slider = _range_slider(controller, surface, key)
    assert not [s for s in _named(surface.host.root, "valueSlider") if s.property("propId") == key]   # no Quiet/Peak
    low, high = (float(v) for v in store.values[key])
    span = float(slider.property("to")) - float(slider.property("from"))
    width = float(slider.width())

    def fraction(value):
        return (7 + (width - 14) * (value - float(slider.property("from"))) / span) / width
    before = store.commits
    mouse = _Mouse(surface, slider)
    mouse.press(fraction(low))
    for step in range(1, 9):
        mouse.move(fraction(low) + (0.98 - fraction(low)) * step / 8)
        surface.pump()
    mouse.release(0.98)
    surface.pump(3)
    after_low, after_high = (float(v) for v in store.values[key])
    assert store.commits == before + 1
    # The quiet end stopped at the loud one; the loud end did not move (unclamped, the stored pair is re-sorted and
    # the loud end takes the dragged value: the negative control of the clamp).
    assert after_high == pytest.approx(high) and after_low == pytest.approx(high)


def _fields(surface, key):
    from tests.test_studio_drag_coalescing import _named, _visible
    fields = {int(f.property("endpoint")): f for f in _named(surface.host.root, "sliderValueField")
              if _visible(f) and f.property("propId") == key}
    assert set(fields) == {0, 1}, key
    return fields


@pytest.mark.parametrize("gap", (0.0, 1.5), ids=("stacked", "gap_1_5_px"))
@pytest.mark.parametrize("direction", (-1, 1), ids=("left_takes_quiet", "right_takes_loud"))
def test_overlapping_handles_are_both_reachable_and_the_fields_follow(eb_studio, direction, gap):
    """Particle Reactivity's handles share one point at its default (and, here, sit 1.5 px apart): wherever both hit
    areas are under the press, the drag's direction picks the handle, so a far-direction drag is never clamped. The
    press lands a hair nearer the quiet handle. With the tie rule held to stacked handles only (under 1 px, the old
    rule), the 1.5 px rightward drag takes the quiet handle and stops at the loud one: its negative control."""
    from tests.test_studio_drag_coalescing import _Mouse
    controller, surface, store = eb_studio
    key = LAYERS[0]
    low, high = (float(v) for v in store.values[key])
    assert low == high                                       # the default stacks the handles
    slider = _range_slider(controller, surface, key)
    lo, hi, width = float(slider.property("from")), float(slider.property("to")), float(slider.width())
    per_px = (hi - lo) / (width - 14)
    if gap:
        controller.bridge.commitValue(key, 1, high + gap * per_px)
        surface.pump(3)
        low, high = (float(v) for v in store.values[key])
        assert 1.0 < (high - low) / per_px < 2.0
    commits = store.commits
    start = (7 + (low - lo) / per_px + 0.4 * gap) / width
    target = start + direction * 0.25
    fields = _fields(surface, key)
    mouse = _Mouse(surface, slider)
    mouse.press(start)
    for step in range(1, 7):
        mouse.move(start + (target - start) * step / 6)
        surface.pump()
    moved = 0 if direction < 0 else 1
    dragged = float(slider.property("dragValue"))
    assert int(slider.property("active")) == moved
    assert fields[moved].property("display") == f"{dragged:.2f}x"        # the field follows the handle at once
    assert fields[1 - moved].property("display") == f"{(low, high)[1 - moved]:.2f}x"
    mouse.release(target)
    surface.pump(3)
    after = [float(v) for v in store.values[key]]
    assert store.commits == commits + 1
    assert after[1 - moved] == pytest.approx((low, high)[1 - moved])  # the other end stayed
    assert (after[moved] - (low, high)[moved]) * direction > 0.1        # the picked end went the drag's way
    fields = _fields(surface, key)
    assert [fields[i].property("display") for i in (0, 1)] == [f"{v:.2f}x" for v in after]


def test_a_press_on_a_handle_shows_its_end_on_the_card_without_an_edit(eb_studio):
    """Light Rays' rendered card (Peak at first) follows a press on Rays' quiet handle, then its loud one, with no
    commit and no undo step. Without the press selecting the end (the slider only begins an edit), the card stays on
    Peak after the quiet press: the negative control."""
    from tests.test_studio_drag_coalescing import _Mouse
    controller, surface, store = eb_studio
    key = PREFIX + "rays"
    group = controller.session.schema.find(key).group
    assert any(card.group == group and card.rendered for card in controller.session.schema.cards)
    slider = _range_slider(controller, surface, key)
    lo, hi, width = float(slider.property("from")), float(slider.property("to")), float(slider.width())
    low, high = (float(v) for v in store.values[key])
    if (high - low) * (width - 14) / (hi - lo) < 20:           # far enough apart that each press is one handle's
        controller.bridge.commitValue(key, 0, lo)
        controller.bridge.commitValue(key, 1, hi)
        surface.pump(3)
        low, high = (float(v) for v in store.values[key])
    commits, undo = store.commits, len(controller.session._undo)
    shown = []
    for value in (low, high):
        mouse = _Mouse(surface, slider)
        at = (7 + (width - 14) * (value - lo) / (hi - lo)) / width
        mouse.press(at)
        mouse.release(at)
        surface.pump(2)
        shown.append(int(controller.bridge.cardEndpoints[group]))
    assert shown == [0, 1]
    assert store.commits == commits and len(controller.session._undo) == undo
    assert [float(v) for v in store.values[key]] == [low, high]
