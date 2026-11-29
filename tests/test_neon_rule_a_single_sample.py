"""Neon Lake's rule (a) (Current_Plan.md N5.5, P) judges its multisampled scene by the single-sampled form (D8 point 1;
the proof guide, section 3). The native program's samples are held at one on the native side
(``shockwave_grid_program.single_sampled``, entered by the owner's ``native_single_sampled`` around the native run
alone), never inside ``single_sample_scene_targets``, whose source keys every Python reference. And the scripted runs
(``native_record_identity.SCRIPTED_RUNS``, Neon's ``:coverage``) are planned only where named, on the base Settings,
under a reference key of their own.

Negative controls: after the block the tier's samples are back (the product never draws single-sampled);
``single_sample_scene_targets`` alone leaves the native variant at the tier's samples; the default plan has no
scripted run, and the base run's reference key is the same as before.
"""
from __future__ import annotations

from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS


def _multisampled_snapshot():
    from tests.test_neon_lake_renderer import _snapshot

    tier = next(name for name, detail in SCENE3D_DETAIL_TIERS.items() if detail.overlay_samples > 1)
    return _snapshot(scene3d_detail=tier)


def test_rule_a_single_samples_the_native_scene_on_the_native_side():
    from rendering.native import shockwave_grid_program as program
    from tools.visualizer_replay import owner_render_parity as parity

    snapshot = _multisampled_snapshot()
    product = program.variant_of(snapshot)
    assert product[0] > 1
    with parity.native_single_sampled("shockwave_grid"):
        single = program.variant_of(snapshot)
        assert single == (1,) + product[1:]
        scene = next(t for t in program.program(single)["targets"] if getattr(t, "name", None) == program.SCENE)
        assert scene.samples == 1
    # Negative control: after the block the tier's samples are back, so the product never draws single-sampled.
    assert program.variant_of(snapshot) == product


def test_control_the_python_side_block_leaves_the_native_samples():
    from rendering.native import shockwave_grid_program as program
    from tools.visualizer_replay import owner_render_parity as parity

    snapshot = _multisampled_snapshot()
    product = program.variant_of(snapshot)
    with parity.single_sample_scene_targets():
        assert program.variant_of(snapshot) == product


def _runs():
    from tools import conventions_identity

    return conventions_identity.mode_runs("shockwave_grid", True)


def test_the_coverage_run_is_planned_only_where_named_on_the_base_settings():
    from tools.visualizer_replay import owner_render_parity as parity

    runs = _runs()
    base = dict(runs)[""]
    default = parity._placed_runs("shockwave_grid", runs, ("display", "overscan"), ())
    assert all(suffix != ":coverage" for _key, suffix, _settings, _placement in default)    # control
    named = parity._placed_runs("shockwave_grid", runs, ("display",), ("shockwave_grid:coverage",))
    assert [(key, suffix, placement) for key, suffix, _s, placement in named] == [
        ("shockwave_grid:coverage", ":coverage", "display")]
    assert named[0][2] == base


def test_the_coverage_run_has_its_script_and_a_reference_key_of_its_own():
    from tools.visualizer_replay import owner_render_parity as parity

    assert parity.reference_suffix("shockwave_grid", "") == ""                            # control
    assert parity.reference_suffix("shockwave_grid", ":b") == ":b"
    suffix = parity.reference_suffix("shockwave_grid", ":coverage")
    assert suffix.startswith(":coverage#") and len(suffix) > len(":coverage#")
    assert parity.reference_suffix("spectrum", ":coverage") == ":coverage"
