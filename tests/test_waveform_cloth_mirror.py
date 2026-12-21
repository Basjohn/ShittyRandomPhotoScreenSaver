"""Waveform's reflective floor shows the ribbons' cloth itself, and costs nothing where there is no cloth or no reflection.
Values are test-owned, never a preset's."""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from rendering.native import loader
from tests.test_native_waveform_route import _snapshot

_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module" / f"{loader.MODULE_NAME}.pyd"
_SIZE = (800, 450)
_P = "waveform_ribbon_"
#: A bright floor seen from above, cloth over it, nothing else that shines.
_SCENE = {"material_strand_body": (1., 1.), "material_strands": (40, 40), "material_body_alpha": (.9, .9),
          "camera_raise": 35., "floor_brightness": (3., 3.), "floor_texture": 0., "floor_streak": (0., 0.),
          "floor_wetness": (.3, .3), "mist_enabled": False, "sparks_enabled": False, "strands_enabled": False,
          "bead_enabled": False, "bloom": (0., 0.), "key_enabled": True, "key_light": 3., "key_shadow": 0.}


def _scene(cloth, reflection):
    snapshot = _snapshot()
    scene = snapshot.logical.mode_state.scene
    return _snapshot(material=replace(scene.material, strand_body=cloth),
                     floor=replace(scene.floor, reflection=reflection))


@pytest.mark.parametrize("cloth, reflection, shown", [(1., 4., True), (.4, .2, True), (0., 4., False), (1., 0., False)])
def test_the_mirror_is_drawn_only_for_cloth_on_a_floor_that_reflects(cloth, reflection, shown):
    from core.visualizer_engine.waveform_native_schema import member_name, project
    from rendering.quick.visualizer import native_route as route

    snapshot = _scene(cloth, reflection)
    values = route.waveform_settings_values(snapshot, _SIZE)
    sizes = route.waveform_sizes(snapshot, _SIZE)
    assert (values["cloth_mirror_draws"] > 0., values["cloth_picture_draws"] > 0.) == (shown, shown)
    for target in (route.WAVEFORM_CLOTH_SHEETS, route.WAVEFORM_CLOTH_MIRROR):
        assert (sizes[target] != (1, 1)) is shown
    assert values[member_name("cloth_mirror", "uViewport")] == [float(v) for v in sizes[route.WAVEFORM_CLOTH_MIRROR]]
    assert (project(snapshot.logical)[member_name("floor", "uReflectionLook")][3] > 0.) is shown


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_file()), reason="the native core module is not built here")
def test_a_polished_floor_shows_a_picture_of_the_cloth(native_core):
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
        dull, polished = drawn(1, floor_reflection=(0., 0.)), drawn(2, floor_reflection=(8., 8.))
        soft = drawn(3, floor_reflection=(8., 8.), floor_streak=(1., 1.))
    finally:
        capture.close()
    moved = (polished-dull).sum(-1)
    changed = np.abs(moved) > 40
    assert changed.mean() > .02                                                # there is a picture of it,
    assert changed[:_SIZE[1]//4].sum() < .05*changed.sum()                     # on the floor and not in the sky.
    # A picture, not a glow: cloth darker than the floor darkens it (reflected light alone can only add).
    assert (moved[changed] < 0).mean() > .5

    def edges(image):
        return float((np.diff((image-dull).sum(-1), axis=1).astype(float)**2).sum())

    assert edges(soft) < .7*edges(polished)                                    # Streak Length softens it
