"""Pure falsifiable controls for isolated native brightness evidence; no authorable defaults pinned."""
import numpy as np
import pytest

from tools.bubble_particle_brightness_probe import held_point, measures


def test_held_production_envelope_affects_light_only_and_reaches_existing_cap():
    points = [held_point(3.0, envelope) for envelope in (0.0, 0.25, 0.5, 1.0)]
    assert all(point[:4] == points[0][:4] and point[5] == points[0][5] for point in points)
    assert [point[4] for point in points] == sorted(point[4] for point in points)
    assert points[0][4] < points[-1][4] and points[-1][4] == 6.0
    assert held_point(0.0, 1.0)[4] == 0.0


def test_core_and_halo_measurement_partition_total_radiance():
    pixels = np.zeros((8, 8, 4), dtype=np.float16)
    pixels[3:5, 3:5, :3] = 2.0
    pixels[0, 0, :3] = 0.5
    result = measures(pixels, core_radius=1.0)
    assert result["finite"] and result["support_pixels"] == 5
    assert result["core_luminance"] == pytest.approx(8.0)
    assert result["halo_luminance"] == pytest.approx(0.5)
    assert result["integrated_luminance"] == pytest.approx(
        result["core_luminance"] + result["halo_luminance"])


@pytest.mark.parametrize("candidate", [-2.0, 0.0, 50.0, float("nan"), float("inf")])
def test_probe_refuses_invalid_gain_without_launching(candidate):
    import argparse
    from tools.bubble_particle_brightness_probe import checked_gain

    with pytest.raises(argparse.ArgumentTypeError):
        checked_gain(candidate)


def test_loud_walk_has_identical_rest_inputs_and_only_subpixel_position_changes():
    from tools.bubble_particle_brightness_probe import loud_walk_points

    steps = list(loud_walk_points())
    assert len(steps) == 60
    assert len(set(steps[:6])) == len(set(steps[-6:])) == 1
    assert all(point == steps[0][0] for point, _offset in steps)
    assert steps[0][1] == 0.0 and steps[-1][1] == 1.0
    assert all(a[1] <= b[1] for a, b in zip(steps, steps[1:]))


def test_brightness_is_editable_through_the_settings_cache_and_studio_schema():
    from types import SimpleNamespace
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_settings import require_mode_settings
    from ui.tabs.media.spec_mode_builder import load_spec_mode_settings, collect_spec_mode_settings
    from ui.studio.bubble_adapter import build_schema
    from ui.studio.schema import SCALAR

    defaults = dict(require_canonical_default("widgets.spotify_visualizer"))
    key = "bubble_particle_glow_brightness"
    control = require_mode_settings("bubble").control(key)
    schema = build_schema()
    prop = next(prop for prop in schema.properties if prop.path == (key,))
    assert prop.instrument == SCALAR and prop.enabled and prop.workspace == "particles"
    assert prop.when == (("bubble_particle_glow", (True,)),)
    assert (prop.minimum, prop.maximum) == (control.low, control.high)
    tab = SimpleNamespace(_bubble_lazy_values={}, _widget_default=lambda section, name: defaults[name])
    for candidate in (1.23, 2.75, 999.0, -50.0):
        admitted = schema.admit(key, candidate, defaults[key])
        assert admitted == control.admit(candidate, defaults[key])
        load_spec_mode_settings(tab, "bubble", {**defaults, key: admitted})
        assert collect_spec_mode_settings(tab, "bubble")[key] == admitted


def test_studio_brightness_edit_commits_and_undoes_through_the_canonical_session():
    from core.settings.default_contract import require_canonical_default
    from ui.studio.bubble_adapter import build_schema
    from ui.studio.session import StudioEditSession

    class Store:
        def __init__(self):
            self.values = dict(require_canonical_default("widgets.spotify_visualizer"))

        def snapshot(self):
            return dict(self.values)

        def commit(self, values, changed):
            self.values.update(values)
            return self.snapshot()

    store = Store()
    session = StudioEditSession(build_schema(), store)
    key = "bubble_particle_glow_brightness"
    initial = store.values[key]
    assert session.set((key,), 2.75, "Glow Brightness")
    assert store.values[key] == 2.75 and session.values[key] == 2.75
    assert session.undo()
    assert store.values[key] == initial


@pytest.mark.parametrize("candidate", [-1, 1, 500])
def test_invalid_preset_is_refused_before_graphics_bootstrap(monkeypatch, tmp_path, candidate):
    import argparse
    from types import SimpleNamespace
    from tools import bubble_particle_brightness_probe as probe
    from tools import visualizer_live_check
    from core.settings import visualizer_presets
    from rendering.quick import bootstrap

    monkeypatch.setattr(visualizer_live_check, "isolate_profile_paths", lambda _out: None)
    monkeypatch.setattr(visualizer_presets, "get_presets", lambda _mode: [SimpleNamespace(is_custom=False),
                                                                      SimpleNamespace(is_custom=True)])
    def unexpected(**_kwargs):
        raise AssertionError("invalid input reached graphics bootstrap")
    monkeypatch.setattr(bootstrap, "configure_quick_graphics", unexpected)
    with pytest.raises((ValueError, argparse.ArgumentTypeError)):
        probe.run(tmp_path, preset=candidate)


@pytest.mark.parametrize("filename", ["bubble_ambient_points.frag", "bubble_ambient_points_bright.frag"])
def test_sprite_negative_control_expands_shared_source_and_bakes(filename, tmp_path, monkeypatch):
    from pathlib import Path

    harness = Path(__file__).resolve().parents[1] / "native/core/python"
    monkeypatch.syspath_prepend(str(harness))
    import bubble_check

    monkeypatch.setitem(bubble_check._OUT, "dir", str(tmp_path))
    source = bubble_check._shader_text(filename)
    assert source.count(bubble_check._SPRITE_LINE) == 1
    pack = bubble_check._control_pack(filename, bubble_check._SPRITE_LINE, bubble_check._SPRITE_FLIPPED)
    assert pack and pack != (harness.parents[2] / "widgets/spotify_visualizer/shaders" / (filename + ".qsb")).read_bytes()
