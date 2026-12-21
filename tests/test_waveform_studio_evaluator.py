"""Studio evaluator: same inputs + same times -> byte-identical packets to the production path."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from core.settings.default_contract import require_canonical_default
from ui.studio.waveform_adapter import (
    REFERENCE, SYNTHETIC, SyntheticInputs, WaveformStudioAdapter, WaveformStudioEvaluator, advance_options,
    build_frame, _logical_values,
)


def canonical_section():
    """Test-owned inputs: the code-owned canonical defaults, never an authored preset."""
    return dict(require_canonical_default("widgets.spotify_visualizer"))


def production_packets(fixture_id, values, times):
    """Drive a fresh production frame runtime directly with the fixture's inputs."""
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime
    runtime = WaveformRibbonFrameRuntime()
    configuration = runtime.configure(_logical_values(values))
    options = advance_options(runtime, values)
    wanted = sorted(times)
    out = {}
    snapshot = None
    for step in SyntheticInputs(fixture_id).steps(max(wanted)):
        snapshot = runtime.advance(onsets=step.onsets, now_ts=step.now, playing=step.playing,
            identity=step.identity, source_identity=step.source_identity, controls=configuration.controls,
            body_bands=step.body_bands, intensity=step.intensity, loudness=step.loudness,
            presence=step.presence, **options)
        for t in wanted:
            if t not in out and step.now >= t - 1e-9:
                out[t] = (snapshot.packet.payload, build_frame(configuration, snapshot, values))
    return out


@pytest.mark.parametrize("fixture_id", ["mid", "transient", "decay"])
def test_evaluator_packets_are_byte_identical_to_the_production_runtime(fixture_id):
    values = canonical_section()
    times = (0.5, 3.0, 6.75)
    expected = production_packets(fixture_id, values, times)
    evaluator = WaveformStudioEvaluator()
    evaluator.select(fixture_id)
    for t in times:
        frame = evaluator.evaluate(t, values)
        payload, production_frame = expected[t]
        assert frame.packet.payload == payload
        assert frame.particles == production_frame.particles and frame.strands == production_frame.strands
        assert dict(frame.drives) == dict(production_frame.drives)
    evaluator.release()


def test_scrub_backwards_replays_deterministically():
    values = canonical_section()
    evaluator = WaveformStudioEvaluator()
    evaluator.select("bass")
    late = evaluator.evaluate(7.0, values).packet.payload
    early = evaluator.evaluate(2.0, values).packet.payload          # earlier time: replay from the start
    assert evaluator.evaluate(7.0, values).packet.payload == late
    assert early != late
    fresh = WaveformStudioEvaluator()
    fresh.select("bass")
    assert fresh.evaluate(2.0, values).packet.payload == early


def test_fixtures_vary_bands_independently_not_one_monotonic_sweep():
    table = {f.id: f for f in WaveformStudioEvaluator().fixtures()}
    assert {f.kind for f in table.values()} >= {REFERENCE, SYNTHETIC}

    def profile(fixture_id):
        steps = [s for s in SyntheticInputs(fixture_id).steps(table[fixture_id].duration) if s.now >= 0]
        bands = [s.body_bands for s in steps]
        kinds = {o.kind for s in steps for o in s.onsets}
        dominant = max(range(3), key=lambda i: sum(b[i] for b in bands))
        return dominant, kinds, [s.loudness for s in steps]

    assert profile("bass")[0] == 0 and profile("mids")[0] == 1 and profile("highs")[0] == 2
    assert profile("bass")[1] == {"kick"} and profile("mids")[1] == {"snare"}
    _d, kinds, loudness = profile("transient")
    assert len({round(v, 3) for v in loudness}) == 1 and kinds            # hits over a constant loud bed
    _d, _k, loudness = profile("decay")
    assert loudness[0] > 10 * max(loudness[-1], 1e-3)                    # releases to silence
    _d, kinds, loudness = profile("sustained")
    assert not kinds and loudness[-1] == loudness[len(loudness) // 2]   # held, no hits


def test_evaluator_owns_its_runtime_and_reconfigures_from_session_values():
    values = canonical_section()
    evaluator = WaveformStudioEvaluator()
    evaluator.select("peak")
    before = evaluator.evaluate(4.0, values)
    edited = dict(values)
    cards = [dict(card) for card in values["waveform_ribbon_ribbons"]]
    cards[0]["height"] = min(2.0, cards[0]["height"] * 1.5)
    edited["waveform_ribbon_ribbons"] = cards
    after = evaluator.evaluate(4.0, edited)       # same time, new values: replayed with the edit
    assert after.packet.payload != before.packet.payload
    assert evaluator.evaluate(4.0, values).packet.payload == before.packet.payload
    fresh = WaveformStudioEvaluator()
    fresh.select("peak")
    assert fresh.evaluate(4.0, edited).packet.payload == after.packet.payload      # exact = full replay


def test_live_gesture_path_republishes_the_instant_without_moving_time():
    values = canonical_section()
    evaluator = WaveformStudioEvaluator()
    evaluator.select("peak")
    before = evaluator.evaluate(4.0, values)
    edited = dict(values)
    edited["waveform_ribbon_height"] = [values["waveform_ribbon_height"][0], values["waveform_ribbon_height"][1] * .5]
    steps = evaluator.steps_run
    live = evaluator.evaluate(4.0, edited, exact=False)
    assert evaluator.steps_run == steps + 1 and live.time == before.time
    assert live.packet.payload != before.packet.payload
    # The gesture's end asks for the exact frame: the approximate history is replayed away.
    exact = evaluator.evaluate(4.0, edited)
    fresh = WaveformStudioEvaluator()
    fresh.select("peak")
    assert exact.packet.payload == fresh.evaluate(4.0, edited).packet.payload


def _material_values(baseline, fraction):
    from core.settings.visualizer_mode_settings import require_mode_settings
    values = dict(baseline)
    control = require_mode_settings("waveform_ribbon").control("waveform_ribbon_material_body_alpha")
    value = float(control.low) + fraction * (float(control.high) - float(control.low))
    values[control.key] = [value, value]
    return values


def _assert_production_frame(frame, values, instant):
    payload, expected = production_packets("mid", values, (instant,))[instant]
    assert frame.packet.payload == payload
    assert frame.scene == expected.scene
    assert frame.particles == expected.particles and frame.strands == expected.strands
    assert dict(frame.drives) == dict(expected.drives)


@pytest.mark.parametrize("playing", [False, True])
def test_material_edits_and_undo_represent_without_stepping_or_restarting(playing):
    values = _material_values(canonical_section(), 0.0)
    evaluator = WaveformStudioEvaluator()
    try:
        before = evaluator.evaluate(2.0, values, revision=0)
        evaluator.set_playing(playing)
        steps, rewinds = evaluator.steps_run, evaluator.rewinds
        for revision, edited in enumerate((_material_values(values, 1.0), values,
                                           _material_values(values, .5)), 1):
            frame = evaluator.evaluate(2.0, edited, revision=revision)
            assert evaluator.steps_run == steps and evaluator.rewinds == rewinds
            assert not evaluator.converging and not evaluator.take_restart()
            assert frame.packet.payload == before.packet.payload
            if edited is not values:
                assert frame.scene != before.scene
            _assert_production_frame(frame, edited, 2.0)
    finally:
        evaluator.release()


def test_material_survives_checkpoint_seeks_and_dynamic_undo_with_production_parity(monkeypatch):
    values = canonical_section()
    first_material = _material_values(values, 1.0)
    second_material = _material_values(values, .5)
    evaluator = WaveformStudioEvaluator()
    try:
        evaluator.evaluate(2.0, values, revision=0)          # checkpoints with the opening material
        evaluator.evaluate(2.0, first_material, revision=1)
        rewinds = evaluator.rewinds
        import widgets.spotify_visualizer.waveform_ribbon_parameters as parameters
        def unexpected(*args, **kwargs):
            raise AssertionError("restoring a checkpoint rebuilt the compiled settings")
        with monkeypatch.context() as patch:
            patch.setattr(parameters, "CompiledWaveformSettings", unexpected)
            sought = evaluator.evaluate(.5, first_material, revision=1)
        _assert_production_frame(sought, first_material, .5)
        assert evaluator.rewinds == rewinds + 1
        evaluator.evaluate(3.0, first_material, revision=1)          # more checkpoints, this time with the first edit
        evaluator.evaluate(3.0, second_material, revision=2)
        _assert_production_frame(evaluator.evaluate(1.0, second_material, revision=2), second_material, 1.0)

        dynamic = dict(second_material)
        from core.settings.visualizer_mode_settings import require_mode_settings
        pulse = require_mode_settings("waveform_ribbon").control("waveform_ribbon_pulse_speed")
        dynamic[pulse.key] = pulse.low if second_material[pulse.key] != pulse.low else pulse.high
        rewinds = evaluator.rewinds
        _assert_production_frame(evaluator.evaluate(1.0, dynamic, revision=3), dynamic, 1.0)
        assert evaluator.rewinds == rewinds + 1           # dynamic dependencies still invalidate history
        rewinds = evaluator.rewinds
        _assert_production_frame(evaluator.evaluate(1.0, second_material, revision=4), second_material, 1.0)
        assert evaluator.rewinds == rewinds + 1           # undo restores the old logical checkpoint, current material
    finally:
        evaluator.release()


def test_material_edit_during_convergence_restyles_held_snapshot_and_preserves_exact_history():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from ui.studio.waveform_adapter import _logical_values, build_frame
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
    values = _material_values(canonical_section(), 0.0)
    evaluator = WaveformStudioEvaluator()
    try:
        evaluator.evaluate(2.0, values, revision=0)
        evaluator.set_frame_budget(0.0)
        pulse = require_mode_settings("waveform_ribbon").control("waveform_ribbon_pulse_speed")
        dynamic = dict(values)
        dynamic[pulse.key] = pulse.low if values[pulse.key] != pulse.low else pulse.high
        evaluator.evaluate(2.0, dynamic, revision=1)        # live-applied frame, then start the exact rewind
        evaluator.evaluate(2.0, dynamic, revision=1)
        assert evaluator.converging
        edited = _material_values(dynamic, 1.0)
        frame = evaluator.evaluate(2.0, edited, revision=2)
        assert evaluator.converging
        assert frame.scene == build_frame(CompiledWaveformSettings(_logical_values(edited)), evaluator._presented,
                                          edited).scene
        assert frame.packet.payload == evaluator._presented.packet.payload
        evaluator.set_frame_budget(None)
        _assert_production_frame(evaluator.evaluate(2.0, edited, revision=2), edited, 2.0)
    finally:
        evaluator.release()


def test_unchanged_revision_does_not_compile_or_derive_a_history_signature(monkeypatch):
    import ui.studio.waveform_adapter as adapter_module
    values = canonical_section()
    evaluator = WaveformStudioEvaluator()
    try:
        evaluator.evaluate(0.0, values, revision=0)
        def unexpected(*args, **kwargs):
            raise AssertionError("an unchanged revision repeated configuration work")
        monkeypatch.setattr(evaluator._runtime, "configure", unexpected)
        monkeypatch.setattr(adapter_module, "_signature", unexpected)
        evaluator.evaluate(.1, values, revision=0)
    finally:
        evaluator.release()


def _native_clip():
    """The first shipped Studio clip (always present; the Studios' default recorded source)."""
    from ui.studio.waveform_recorded_inputs import shipped_clips
    clips = shipped_clips()
    return Path(clips[0].description) if clips else None


def test_recorded_clip_replay_matches_production_logical_capture_byte_for_byte(qt_app):
    clip = _native_clip()
    if clip is None:
        pytest.skip("No shipped Studio clip (assets/production/studio_clips)")
    from ui.studio.adapter import RECORDED, StudioFixture
    from ui.studio.waveform_recorded_inputs import extract, to_inputs
    values = canonical_section()
    data = extract(clip, values, seconds=3.0)
    fixture = StudioFixture("clip:test", "Test Clip", RECORDED, float(data["duration"]), str(clip))
    evaluator = WaveformStudioEvaluator()
    evaluator.add_recorded(to_inputs(data, fixture))
    evaluator.select("clip:test")
    origin = data["origin"]
    ready = [step for step in data["steps"] if step["ready"]]
    checked = 0
    for step in ready[:: max(1, len(ready) // 12)]:
        frame = evaluator.evaluate(step["now_ts"] - origin, values)
        assert hashlib.sha256(frame.packet.payload).hexdigest() == step["packet_sha256"]
        checked += 1
    assert checked >= 6


def test_adapter_schema_is_derived_from_the_canonical_registry():
    from core.settings.visualizer_mode_settings import Range, require_mode_settings
    schema = WaveformStudioAdapter().schema()
    spec = require_mode_settings("waveform_ribbon")
    ranges = {c.key for c in spec.controls if isinstance(c, Range)}
    by_id = {p.id: p for p in schema.properties}
    assert ranges <= set(by_id)
    assert all(by_id[key].instrument == "range" for key in ranges)     # two ends of one quantity: one range row each
    assert {"composition", "reactivity", "appearance", "world", "camera"} <= {w.id for w in schema.workspaces}
    assert not [p.id for p in schema.properties if p.instrument == "scalar" and p.path[0] in ranges]


def test_every_registry_control_is_reachable_in_the_studio():
    """Coverage gate: the Studio replaces the builder, so no canonical Waveform control may be unreachable.

    Schema-driven: a key added to the registry must appear without Studio code changes (or this fails)."""
    from core.settings.visualizer_mode_settings import require_mode_settings
    schema = WaveformStudioAdapter().schema()
    spec = require_mode_settings("waveform_ribbon")
    by_key: dict[str, list] = {}
    for prop in schema.properties:
        by_key.setdefault(prop.path[0], []).append(prop)
    # Every body control and every offered audio-analysis control (hidden ones are never offered anywhere).
    missing = [c.key for c in spec.body_controls + spec.technical_controls() if c.key not in by_key]
    assert missing == [], f"Registry controls unreachable in the Studio: {missing}"
    tuned = {pid for t in schema.response.targets for c in t.cells for pid in (c.gain, c.power)}
    for key, props in by_key.items():
        visible = [p for p in props if not p.instrument_only]
        assert visible or all(p.id in tuned or p.group == "Routing Details" for p in props), key
    groups = {(w.id, g) for w in schema.workspaces for g in w.groups}
    assert all((p.workspace, p.group) in groups for p in schema.properties)


def test_retired_stretch_is_advanced_only_and_pulse_is_first_class():
    schema = WaveformStudioAdapter().schema()
    stretch = [p for p in schema.properties if p.path[0] == "waveform_ribbon_stretch"]
    assert stretch and all(p.group == "Advanced (Retired)" for p in stretch)
    assert "stretch" not in {t.id for t in schema.response.targets}
    reactivity = next(w for w in schema.workspaces if w.id == "reactivity")
    assert reactivity.groups[0] == "Energy Pulse"
    from core.settings.visualizer_mode_settings import require_mode_settings
    pulse_keys = {c.key for c in require_mode_settings("waveform_ribbon").controls if c.bucket == "pulse"}
    assert pulse_keys and all((p.workspace, p.group) in (("reactivity", "Energy Pulse"), ("reactivity", "Pulse Look"))
                              for p in schema.properties if p.path[0] in pulse_keys)


def test_every_placed_control_exists_and_a_switch_opens_its_group():
    """The layout table names registry controls only; a feature's switch is its group's first row and the rows that
    need it hide without it; no page is one long list (operator, 21 Dec: poorly arranged and placed controls)."""
    from core.settings.visualizer_mode_settings import Toggle, require_mode_settings
    from ui.studio.waveform_adapter import _LAYOUT, PREFIX
    spec, schema = require_mode_settings("waveform_ribbon"), WaveformStudioAdapter().schema()
    placed = [PREFIX + key for keys in _LAYOUT.values() for key in keys]
    assert len(placed) == len(set(placed)) and set(placed) <= {control.key for control in spec.body_controls}
    rows = {}
    for prop in sorted(schema.properties, key=lambda p: p.priority):
        if not prop.instrument_only and prop.object_scope in ("", "ribbon0"):
            rows.setdefault((prop.workspace, prop.group), []).append(prop)
    assert max(len(group) for group in rows.values()) <= 18
    for key in ("sparks_enabled", "strands_enabled", "bead_enabled", "mist_enabled", "key_enabled", "auto_rotate",
                "rotation_enabled"):
        assert isinstance(spec.control(PREFIX + key), Toggle)
        group = next(group for group in rows.values() if any(p.id == PREFIX + key for p in group))
        assert group[0].id == PREFIX + key
        needs = [p for p in group[1:] if any(term[0] == PREFIX + key for term in p.when)]
        assert len(needs) >= 3, key


def test_world_and_reaction_headline_controls_lead_open_groups():
    """Mist density, floor brightness/reflection/tint and the reaction mode are first and visible."""
    schema = WaveformStudioAdapter().schema()
    by_id = {p.id: p for p in schema.properties}

    def first_rows(group, count):
        rows = sorted((p for p in schema.properties if p.group == group and not p.instrument_only),
                      key=lambda p: p.priority)
        return [p.id for p in rows[:count]]

    world = next(w for w in schema.workspaces if w.id == "world")
    assert {"Mist", "Floor"} <= set(world.open_groups)
    assert "waveform_ribbon_fog_density" in first_rows("Mist", 2)
    from ui.studio.waveform_adapter import HEADLINE_FLOOR
    headline = [f"waveform_ribbon_{key}" for key in HEADLINE_FLOOR if f"waveform_ribbon_{key}" in by_id]
    assert len(headline) >= 4 and first_rows("Floor", len(headline)) == headline
    assert by_id["waveform_ribbon_fog_density"].instrument == "range"
    mode = by_id.get("waveform_ribbon_reaction_mode")
    if mode is None:
        pytest.skip("reaction mode not in this registry revision")
    reactivity = next(w for w in schema.workspaces if w.id == "reactivity")
    assert reactivity.groups[0] == "Energy Pulse" and "Energy Pulse" in reactivity.open_groups
    assert first_rows("Energy Pulse", 1) == [mode.id]
    assert len(mode.choice_notes) == len(mode.choices) and all(mode.choice_notes)


@pytest.mark.parametrize("extent", [(420.0, 280.0), (1282.5, 1005.0), (2284.7, 408.7)])
def test_studio_view_and_projection_equal_production_for_the_same_card(extent):
    """The Studio's lens is production's: same presentation rule, aperture and physical_view result."""
    import numpy as np
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from rendering.quick.visualizer.implementations.waveform_ribbon import physical_view
    from ui.studio.native_viewport import studio_presentation
    from ui.studio.waveform_adapter import camera_parameters
    from widgets.spotify_visualizer.presentation_geometry import (framed_aperture_scale,
                                                                 resolve_visualizer_presentation)
    values = canonical_section()
    border = 4.0
    width = 900.0
    height = width * extent[1] / extent[0]
    # Production display owner (planar card): the live card committed at its CUSTOM extent (uniform scale 1),
    # card chrome in display pixels. The Studio shows that card scaled down to its frame, chrome included.
    production = resolve_visualizer_presentation(
        policy=get_visualizer_presentation_policy("waveform_ribbon"), display_size=(4000.0, 4000.0),
        viewport_extent=extent, uniform_visual_scale=1.0, border_width=border, corner_radius=8.0,
        content_inset=0.0, background_color=(0, 0, 0, 0), border_color=(0, 0, 0, 0), shadow_enabled=False,
        shadow_color=(0, 0, 0, 0), shadow_blur=0.0, shadow_offset=(0.0, 0.0), shadow_spread=0.0,
        shadow_extensions=(0.0, 0.0, 0.0, 0.0))
    # The presentation the Studio's viewport hands the native route for that card at its frame size.
    studio = studio_presentation("waveform_ribbon", (width, height), extent,
                                 (("border_width", border), ("content_inset", 0.0)), dpr=1.0)
    aperture_p = framed_aperture_scale(production, content=True)
    aperture_s = framed_aperture_scale(studio, content=True)
    assert aperture_s == pytest.approx(aperture_p, rel=1e-9)
    camera = camera_parameters(values)
    for a, b in zip(physical_view(camera, width / height, aperture_s), physical_view(camera, width / height, aperture_p)):
        np.testing.assert_allclose(np.asarray(a, float), np.asarray(b, float), rtol=1e-9, atol=1e-12)
    if extent[1] > 280.0:
        assert aperture_s > 0.9 * extent[1] / 280.0   # a taller live card reveals more world (no magnification)
