"""Waveform's puddles (Rain-Slick Floor): water in the floor's hollows, from four settings and one shared piece."""
from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from core.waveform_ribbon_scene import Floor
from rendering.quick.scene3d.waveform_plan import puddle_values
from rendering.native import loader
from tests.test_waveform_ribbon_mode import parameters

_P = "waveform_ribbon_"
_SIZE = (480, 270)
_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_SCENE = {"sparks_enabled": False, "strands_enabled": False, "floor_style": "Mirror", "floor_reflection": (8., 8.),
          "floor_brightness": (3., 3.), "camera_raise": 35.}


def test_the_puddle_controls_reach_the_scene_and_only_ripples_follow_the_music():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    controls = {c.key: c for c in require_mode_settings("waveform_ribbon").controls}
    names = ("floor_puddles", "floor_puddle_size", "floor_puddle_edge", "floor_ripples")
    assert all(controls[_P+name].bucket == "floor" for name in names)
    values = parameters()
    assert CompiledWaveformSettings(values).base.floor.puddles == 0. == Floor().puddles     # a floor has none by itself
    values.update({_P+"floor_puddles": .6, _P+"floor_puddle_size": 9., _P+"floor_puddle_edge": .3,
                   _P+"floor_ripples": [.1, .5]})
    compiled = CompiledWaveformSettings(values)
    realized = {key: compiled.controls.ranges[key][0] for key in compiled.controls.ranges}

    def floor(passage, beat):
        drives = {key: 0. for key in realized}
        return compiled.scene(NS(ready=True, passage=passage, drives={**drives, "sparkle": beat},
                                 realized=realized)).floor

    calm, loud, beat = floor(0., 0.), floor(1., 0.), floor(0., 1.)
    assert (calm.ripples, loud.ripples, beat.ripples) == pytest.approx((.1, .1, .5))
    for moment in (calm, loud, beat):
        assert (moment.puddles, moment.puddle_size, moment.puddle_edge) == (.6, 9., .3)


def test_a_floor_without_puddles_passes_nothing_that_moves():
    dry = Floor()
    assert puddle_values(dry, 3.) == puddle_values(replace(dry, ripples=1., puddle_size=3.), 80.)
    wet = replace(dry, puddles=.5, ripples=.2)
    (level, *_shape), drift = puddle_values(wet, 0.)
    assert puddle_values(replace(wet, puddles=.6), 0.)[0][0] > level > 0.               # more water stands higher,
    assert puddle_values(wet, 40.)[0] == puddle_values(wet, 0.)[0]                      # time leaves it where it is
    assert puddle_values(wet, 40.)[1] != drift and all(0. <= x < 1. for x in puddle_values(wet, 4e6)[1])


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_puddles_break_the_reflection_and_ripples_bend_only_what_the_water_shows(native_core):
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from ui.studio.waveform_adapter import WaveformStudioEvaluator

    extent = tuple(float(v) for v in _SIZE)
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), **{_P+k: v for k, v in _SCENE.items()}}
    evaluator = WaveformStudioEvaluator()
    evaluator.set_viewport_extent(extent)
    evaluator.select("peak")
    presentation = studio_presentation("waveform_ribbon", extent, extent, (), dpr=1.)
    capture = open_capture(*_SIZE)

    def drawn(revision, **changes):
        frame = evaluator.evaluate(2., {**base, **{_P+k: v for k, v in changes.items()}}, revision=revision)
        rows = capture.capture(studio_snapshot(frame, presentation, revision), CaptureIdentity("waveform_ribbon"),
                               _SIZE, dpr=1.)
        return np.asarray(rows)[..., :3].reshape(_SIZE[1], _SIZE[0], 3).astype(int)

    try:
        plain = drawn(1)
        unused = drawn(2, floor_puddle_size=3., floor_puddle_edge=1., floor_ripples=(1., 1.))
        wet = drawn(3, floor_puddles=.55, floor_ripples=(0., 0.))
        rippled = drawn(4, floor_puddles=.55, floor_ripples=(1., 1.))
    finally:
        capture.close()
    assert np.array_equal(plain, unused)                    # no puddles: the other three controls draw nothing
    changed, bent = (np.abs(after-before).sum(-1) > 12 for before, after in ((plain, wet), (wet, rippled)))
    assert changed.mean() > .1
    # Dry ground shows next to nothing of a reflection, so ripples leave most of what the puddles changed as it was.
    assert 0. < bent.mean() < .5*changed.mean()
