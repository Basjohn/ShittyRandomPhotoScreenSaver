"""Waveform's Reflection Style: its floor shows the ribbons as light drawn out, as their picture, or as pools
over faint columns, and draws nothing for a reflection it does not show.
Values are test-owned, never a preset's."""
from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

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


def _scene(cloth, reflection, style="Mirror"):
    snapshot = _snapshot()
    scene = snapshot.logical.mode_state.scene
    return _snapshot(material=replace(scene.material, strand_body=cloth), cloth=cloth > 0.,
                     floor=replace(scene.floor, reflection=reflection, reflects=reflection > 0., style=style))


@pytest.mark.parametrize("style", ["Streaks", "Mirror", "Soft Mirror", "Light Pools"])
@pytest.mark.parametrize("cloth", [0., 1.])
@pytest.mark.parametrize("reflection", [0., 4.])
def test_a_floor_that_reflects_draws_what_its_style_shows(style, cloth, reflection):
    from core.visualizer_engine.waveform_native_schema import member_name, project
    from rendering.quick.visualizer import native_route as route

    shown = reflection > 0. and style != "Streaks"
    snapshot = _scene(cloth, reflection, style)
    values = route.waveform_settings_values(snapshot, _SIZE)
    sizes = route.waveform_sizes(snapshot, _SIZE)
    assert (values["cloth_mirror_draws"] > 0., values["cloth_picture_draws"] > 0.) == (shown, shown)
    assert (values["ribbon_mirror_draws"] > 0.) is (reflection > 0. and style in ("Streaks", "Light Pools"))
    for target in (route.WAVEFORM_CLOTH_SHEETS, route.WAVEFORM_CLOTH_MIRROR):
        assert (sizes[target] != (1, 1)) is shown
    assert values[member_name("cloth_mirror", "uViewport")] == [float(v) for v in sizes[route.WAVEFORM_CLOTH_MIRROR]]
    assert (project(snapshot.logical)[member_name("floor", "uMirror")][0] > 0.) is shown


@pytest.mark.parametrize("reflects", [True, False])
def test_a_floor_that_reflects_nothing_draws_nothing_for_a_reflection(reflects):
    """Its mirrored view and its reflection pass cost nearly half of a frame seen from above, all multiplied by 0."""
    from core.visualizer_engine.waveform_native_schema import member_name
    from rendering.quick.visualizer import native_route as route

    tall = (1600, 2160)                 # past the height where the reflection has a pass of its own
    snapshot = _scene(1., 4. if reflects else 0., "Streaks")
    values, sizes = route.waveform_settings_values(snapshot, tall), route.waveform_sizes(snapshot, tall)
    drawn = [values[key] > 0. for key in ("ribbon_mirror_draws", "sky_mirror_draws", "floor_prepass_draws",
                                          "medium_mirror_groups_x", "integrate_mirror_groups_y")]
    assert drawn == [reflects]*5
    assert values["fog_draws"] == 1. and values["medium_groups_x"] > 0.             # the mist itself is not touched
    assert values[member_name("floor", "uSpecMode")] == (2. if reflects else 0.)
    assert (sizes[route.WAVEFORM_REFLECTION] != (1, 1)) is reflects
    assert (sizes[route.WAVEFORM_PREPASS] != (1, 1)) is reflects
    assert (sizes["fog_volume_mirror"] != (1, 1, 1)) is reflects


def _picture_alone(**lit):
    """The ribbons' picture on a polished floor and nothing else that shines, but what ``lit`` puts back."""
    snapshot = _scene(1., 4.)
    state = snapshot.logical.mode_state
    alone = {"fog": None, "strays": None, "sparks": None, "bead": replace(state.scene.bead, enabled=False)}
    state = replace(state, beads=lit.pop("beads", b""), scene=replace(state.scene, **{**alone, **lit}))
    return SimpleNamespace(logical=SimpleNamespace(mode_state=state, mode_id="waveform_ribbon"), presentation=None)


def _lit_again():
    from core.ribbon_style import RibbonStrays
    from core.waveform_ribbon_scene import BeadLook, Fog, Recipe
    from core.waveform_ribbon_beads import STRIDE as BEAD_STRIDE

    return {"mist": {"fog": Fog()}, "sparks": {"sparks": Recipe().sparks}, "strands": {"strays": RibbonStrays()},
            "a bead": {"bead": BeadLook(enabled=True)}, "a bead fading out": {"beads": bytes(4*BEAD_STRIDE)}}


@pytest.mark.parametrize("size, inline", [((800, 450), 0.), ((1600, 2160), 2.)])
def test_a_picture_alone_works_out_no_reflected_light(size, inline):
    """The ribbons are in the picture; the reflected light was black and cost half of the frame at 4K."""
    from core.visualizer_engine.waveform_native_schema import member_name
    from rendering.quick.visualizer import native_route as route

    def drawn(snapshot):
        values, sizes = route.waveform_settings_values(snapshot, size), route.waveform_sizes(snapshot, size)
        return (values[member_name("floor", "uSpecMode")], values["ribbon_mirror_draws"] > 0.,
                values["cloth_mirror_draws"] > 0., sizes[route.WAVEFORM_REFLECTION] != (1, 1))

    alone = _picture_alone()
    assert drawn(alone) == (3., False, True, False)
    assert route.waveform_settings_values(alone, size)["floor_prepass_draws"] == 0.
    for what, lit in _lit_again().items():       # any light of its own brings the reflection back
        assert drawn(_picture_alone(**lit)) == (inline, False, True, True), what     # and never the ribbons a second time


def test_music_passing_through_a_quiet_end_of_zero_resizes_nothing():
    """Reflectivity and Filament Body from 0 to something: the setting decides targets and draws, never the moment."""
    from rendering.quick.visualizer import native_route as route
    from tests.test_waveform_pulse_rim import _settled, _state

    values, configuration, _model, snapshot = _settled(floor_reflection=[0., 4.], material_strand_body=[0., 1.])
    held = []
    for passage in (0., .5):
        state = replace(_state(values, configuration, replace(snapshot, passage=passage)), framed_view=(1.5, 1., 1.))
        assert (state.scene.floor.reflection > 0., state.scene.material.strand_body > 0.) == (passage > 0.,)*2
        frame = SimpleNamespace(logical=SimpleNamespace(mode_state=state, mode_id="waveform_ribbon"), presentation=None)
        held.append((route.waveform_sizes(frame, (1600, 2160)), route.waveform_settings_values(frame, (1600, 2160))))
    assert held[0] == held[1] and held[0][1]["cloth_draws"] > 0. and held[0][1]["ribbon_mirror_draws"] > 0.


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
        dull, polished = drawn(1, floor_reflection=(0., 0.)), drawn(2, floor_reflection=(8., 8.), floor_style="Mirror")
        spread = {style: drawn(3+i, floor_reflection=(8., 8.), floor_streak=(1., 1.), floor_style=style)
                  for i, style in enumerate(("Mirror", "Soft Mirror", "Light Pools"))}
        behind = [drawn(6+i, floor_reflection=(reflection,)*2, floor_streak=(1., 1.), floor_style=style, turn=np.pi)
                  for i, (reflection, style) in enumerate(((0., "Mirror"), (8., "Mirror"), (8., "Soft Mirror")))]
    finally:
        capture.close()
    moved = (polished-dull).sum(-1)
    changed = np.abs(moved) > 40
    assert changed.mean() > .02                                                # there is a picture of it,
    assert changed[:_SIZE[1]//4].sum() < .05*changed.sum()                     # on the floor and not in the sky.
    # A picture, not a glow: cloth darker than the floor darkens it (reflected light alone can only add).
    assert (moved[changed] < 0).mean() > .5

    def edges(image, floor=dull):
        return float((np.diff((image-floor).sum(-1), axis=1).astype(float)**2).sum())

    assert (spread["Mirror"] == polished).all()                                # a Mirror stays crisp at any spread,
    for style in ("Soft Mirror", "Light Pools"):                               # and the other two soften it.
        assert edges(spread[style]) < .7*edges(polished), style
    dull, crisp, soft = behind                                                 # So it is from behind the ribbons too.
    assert edges(crisp, dull) > 0. and edges(soft, dull) < .7*edges(crisp, dull)


def _compiled(**settings):
    """The scene the settings compile to."""
    from tests.test_waveform_pulse_rim import parameters
    from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings

    values = parameters()
    values.update({_P + key: value for key, value in settings.items()})
    return CompiledWaveformSettings(values).base


@pytest.mark.parametrize("style, light", [("Streaks", True), ("Mirror", False), ("Light Pools", True)])
def test_cloth_drawn_out_into_columns_is_light(style, light):
    """Cloth holds its light back for its picture; Streaks draws no picture, so there it shines like any ribbon."""
    from core.visualizer_engine.waveform_native_schema import member_name, project

    sent = project(_scene(1., 4., style).logical)
    assert sent[member_name("ribbon", "uWeave")][0] == 1.
    assert (sent[member_name("ribbon_mirror", "uWeave")][0] == 0.) is light


def _mirror_member(style, spread, passage):
    """``uMirror`` with Reflection Spread ``spread`` (its quiet and loud end) at one moment of the music."""
    from rendering.quick.scene3d.waveform_plan import mirror_values
    from tests.test_waveform_pulse_rim import _settled, _state

    values, configuration, _model, snapshot = _settled(floor_reflection=[4., 4.], floor_style=style, floor_streak=spread)
    return mirror_values(_state(values, configuration, replace(snapshot, passage=passage)).scene)[1]


@pytest.mark.parametrize("spread", [[.1, .9], [.9, .1]])
def test_the_music_swells_light_pools_and_never_slides_them(spread):
    """Their cells were laid out by the radius of the moment, so every lamp moved over the floor as it grew."""
    (_s, first, small), (_t, second, large) = (_mirror_member("Light Pools", spread, passage) for passage in (0., 1.))
    assert small != large
    assert first == second == pytest.approx(max(small, large))


def test_a_soft_mirror_the_music_takes_to_no_spread_is_still_one():
    """Its tone was chosen by its softness, so the picture's brightness stepped as the spread left 0."""
    soft = [_mirror_member("Soft Mirror", [0., .8], passage)[1] for passage in (0., .5)]
    assert soft[0] == 0. < soft[1]
    assert _mirror_member("Mirror", [0., .8], .5)[1] < 0.


def test_fold_shade_reaches_the_shadow():
    assert [_compiled(key_enabled=True, key_layers=share).key.layers for share in (0., .4, 1.)] == [0., .4, 1.]
