"""Extruded Spectrum: Spectrum's bars as lit 3D boxes on the shared Scene3D
foundation. The projection and height transfer equal their CPU mirrors on the GPU and
Spectrum's own transfer; the fit keeps the tallest scene inside the bar field; through the
production capture seam and render host on a real offscreen context (no window) the bars
stand where Spectrum's do, louder bars taller, coloured across the spectrum, over a card
left untouched where nothing is drawn, fading with the content fade; resources release;
the mode's heavy modules stay dormant until it renders."""
from __future__ import annotations

import dataclasses
import math
import random
import subprocess
import sys

import numpy as np

import pytest

from rendering.gl_programs.extruded_spectrum_program import (
    _COMMON_UNIFORMS,
    _PROJECTION_GLSL,
    EXTRUDED_CEILING,
    EXTRUDED_FRAGMENT_SOURCE,
    EXTRUDED_VERTEX_SOURCE,
    EXTRUDED_MAX_TILT,
    EXTRUDED_MAX_TURN,
    EXTRUDED_REFLECTION_SPACE,
    extruded_fit,
    extruded_height,
    extruded_project,
)
from widgets.spotify_visualizer.spectrum_solid_hysteresis import (
    SPECTRUM_SHADER_INPUT_SCALE,
    spectrum_bar_to_boosted,
)
from widgets.spotify_visualizer.render_state import freeze_render_fields
from tests._visualizer_frozen_settings import frozen_visualizer_settings

pytestmark = pytest.mark.qt

W, H = 684, 418


def test_the_bar_heights_are_spectrums_own_transfer():
    for bar in np.linspace(0.0, 1.0, 41):
        for height_scale in (1.0, 1.3, 1.6, 1.85):          # compute_spectrum_height_scale's range
            assert extruded_height(bar * SPECTRUM_SHADER_INPUT_SCALE, height_scale) == pytest.approx(
                spectrum_bar_to_boosted(bar, height_scale=height_scale), abs=1e-12)


def test_the_fit_keeps_the_tallest_scene_inside_the_bar_field():
    rng = random.Random(9)
    for _ in range(200):
        half_span, depth = rng.uniform(0.5, 4.0), rng.uniform(0.0, 0.6)
        tilt, reflection, aspect = rng.uniform(0.0, EXTRUDED_MAX_TILT), rng.uniform(0.0, 1.0), rng.uniform(0.8, 6.0)
        turn = rng.uniform(-EXTRUDED_MAX_TURN, EXTRUDED_MAX_TURN)
        scale, floor = extruded_fit(half_span, depth, tilt, reflection, aspect, turn)
        assert 0.0 < scale <= 1.0
        for x in (-half_span, half_span):
            for y in (0.0, EXTRUDED_CEILING):
                for z in (-depth, 0.0):
                    sx, sy, _ = extruded_project((x, y, z), tilt, turn)
                    assert abs(sx * scale) <= 0.5 * aspect + 1e-9
                    assert floor + sy * scale <= 1.0 + 1e-9
                    assert floor + sy * scale >= EXTRUDED_REFLECTION_SPACE * reflection - 1e-9
    # Untilted and shallow, the scene is exactly Spectrum's: no fit shrink, the floor at the bottom.
    assert extruded_fit(1.0, 0.0, 0.0, 0.0, 3.0) == (1.0, 0.0)


def test_mirror_faces_are_polished_without_procedural_brushed_grain():
    """Mirror Faces must not reintroduce the old hash-grain that became vertical ribbing.

    This is an intentional shader-source negative contract: the removed noise was presentation-only
    material decoration, not simulation behavior, and its exact absence prevents a visually identical
    banding regression from hiding behind a different runtime path.
    """
    assert "grainAt" not in EXTRUDED_FRAGMENT_SOURCE
    assert "float grain" not in EXTRUDED_FRAGMENT_SOURCE
    assert "0.94 + 0.12" not in EXTRUDED_FRAGMENT_SOURCE
    assert "vec3 mirror = seen * tint + lit * 0.15;" in EXTRUDED_FRAGMENT_SOURCE


def test_directional_shadow_shader_uses_actual_bar_shape_not_ceiling_sheet():
    """Nearby and Distant differ in geometry, not merely in a sweep length."""
    shadow_branch = EXTRUDED_VERTEX_SOURCE.split("if (uPass == 4)", 1)[1].split("vWorld =", 1)[0]
    assert "vec3 shadowPoint = extrudedShadowProject(world, uShadowVector, uView, uShadowMode);" in shadow_branch
    assert "EXTRUDED_CEILING * local.y" not in shadow_branch
    assert "vec3 silhouette = extrudedProject(p, view);" in _PROJECTION_GLSL
    assert "foot.xy += vec2(shadow.x * lateral, -shadow.y) * p.y * EXTRUDED_SHADOW_CAST_REACH;" in _PROJECTION_GLSL
    fragment_shadow = EXTRUDED_FRAGMENT_SOURCE.split("if (uPass == 4)", 1)[1].split("vec3 n", 1)[0]
    assert "uShadowColor.rgb * uShadowColor.a" in fragment_shadow


def test_e8_receiver_matches_cpu_on_real_gl_across_orbit_and_all_shadow_directions(qt_app):
    """Shared production GLSL receiver must match the pure edit/reach CPU mirror."""
    from rendering.gl_programs.extruded_spectrum_program import extruded_shadow_project
    from tests.test_scene3d_glsl_mirrors import _GlslProbe, _check

    probe = _GlslProbe()
    try:
        rng = random.Random(120)
        cases = []
        for _ in range(160):
            point = (rng.uniform(-2, 2), rng.uniform(0, EXTRUDED_CEILING), rng.uniform(-0.6, 0))
            tilt, turn = rng.uniform(0, EXTRUDED_MAX_TILT), rng.uniform(-EXTRUDED_MAX_TURN, EXTRUDED_MAX_TURN)
            vector = (rng.choice((-0.22, 0.0, 0.22)), rng.choice((-0.22, 0.0, 0.22)))
            cases.append((point, tilt, turn, vector))
        gpu = probe.run(
            "vec4 a = arg(0); vec4 b = arg(1);"
            " FragColor = vec4(extrudedShadowProject(a.xyz, b.yz, vec2(a.w, b.x), 1), 1.0);",
            [[(*point, tilt), (turn, *vector, 0.0)] for point, tilt, turn, vector in cases],
            declarations=_COMMON_UNIFORMS + _PROJECTION_GLSL,
        )
        _check(gpu, [(*extruded_shadow_project(point, tilt, turn, vector), 1.0)
                     for point, tilt, turn, vector in cases])
        near_gpu = probe.run(
            "vec4 a = arg(0); vec4 b = arg(1);"
            " FragColor = vec4(extrudedShadowProject(a.xyz, b.yz, vec2(a.w, b.x), 0), 1.0);",
            [[(*point, tilt), (turn, *vector, 0.0)] for point, tilt, turn, vector in cases],
            declarations=_COMMON_UNIFORMS + _PROJECTION_GLSL,
        )
        _check(near_gpu, [(*extruded_shadow_project(point, tilt, turn, vector, 'Nearby'), 1.0)
                          for point, tilt, turn, vector in cases])
    finally:
        probe.close()


def test_the_projection_and_heights_match_their_mirrors_on_the_gpu(qt_app):
    from tests.test_scene3d_glsl_mirrors import _GlslProbe, _check

    probe = _GlslProbe()
    try:
        rng = random.Random(4)
        cases = [((rng.uniform(-3, 3), rng.uniform(0, 1), rng.uniform(-0.6, 0)), rng.uniform(0, EXTRUDED_MAX_TILT),
                  rng.uniform(-EXTRUDED_MAX_TURN, EXTRUDED_MAX_TURN), rng.uniform(0, 0.6)) for _ in range(120)]
        gpu = probe.run("vec4 a = arg(0); vec4 b = arg(1);"
                        " FragColor = vec4(extrudedProject(a.xyz, vec2(a.w, b.x)), extrudedHeight(b.y));",
                        [[(*p, tilt), (turn, level)] for p, tilt, turn, level in cases],
                        declarations=_COMMON_UNIFORMS + _PROJECTION_GLSL)
        # uHeightScale is unset (0) in the probe: the transfer clamps it to 1.
        _check(gpu, [(*extruded_project(p, tilt, turn), extruded_height(level, 1.0))
                     for p, tilt, turn, level in cases])
    finally:
        probe.close()


def _snapshot(mode: str = "extruded_spectrum", at: float | None = None, **parameters):
    """The preview snapshot with ``parameters``; ``at`` seconds after its logical time when given."""
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot

    snapshot = _build_spectrum_preview_snapshot(width=W, height=H, mode=mode, settings=frozen_visualizer_settings(mode))
    if at is not None:
        logical = dataclasses.replace(snapshot.logical,
                                      logical_timestamp=snapshot.logical.logical_timestamp + float(at))
        snapshot = dataclasses.replace(snapshot, logical=logical)
    if parameters:
        state = snapshot.logical.mode_state
        state = dataclasses.replace(state, parameters={**dict(state.parameters), **parameters})
        logical = dataclasses.replace(snapshot.logical, mode_state=state)
        snapshot = dataclasses.replace(snapshot, logical=logical)
    return snapshot


def _wallpaper(identity, rgb):
    """The reflected wallpaper an owner would make from a displayed photograph of one colour."""
    from rendering.quick.image_state import PresentationImage
    from widgets.spotify_visualizer.backdrop import make_visualizer_backdrop

    pixel = bytes((*rgb, 255))
    image = PresentationImage(identity=identity, source_path="", logical_size=(1280.0, 720.0),
                              device_pixel_ratio=1.0, pixel_size=(1280, 720), row_stride=1280 * 4,
                              rgba8=pixel * (1280 * 720))
    return make_visualizer_backdrop(image)


@pytest.mark.parametrize("mode,mirror_setting", [("extruded_spectrum", "_extruded_spectrum_face_mirror"),
                                                   ("sphere", "_sphere_mirror")])
def test_the_owner_keeps_a_wallpaper_only_while_its_mode_reflects(mode, mirror_setting):
    """The owner's refresh: a small copy of the displayed photograph while the active mode
    reflects (Mirror Faces above zero on a tier with reflections), made once per photograph;
    nothing otherwise."""
    from types import SimpleNamespace

    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    class _Image:
        def __init__(self, identity):
            self.identity, self.pixel_size, self.row_stride = identity, (64, 36), 64 * 4
            self.rgba8 = bytes((200, 100, 50, 255)) * (64 * 36)

    owner = QuickDisplayVisualizerOwner.__new__(QuickDisplayVisualizerOwner)
    state = SimpleNamespace(_scene3d_detail="High", _backdrop=None, **{mirror_setting: 0.0})
    owner._controller = SimpleNamespace(mode_id=mode, presentation_state=state)
    owner._presentation_runtime = SimpleNamespace(scene_controller=SimpleNamespace(presentation_image=None,
                                                                                   incoming_image=None))
    scene = owner._presentation_runtime.scene_controller
    scene.presentation_image = _Image("a")
    owner._refresh_backdrop()
    assert state._backdrop is None                               # Mirror Faces off
    setattr(state, mirror_setting, 0.6)
    owner._refresh_backdrop()
    made = state._backdrop
    assert made is not None and made.identity == "a" and made.size[0] == 512
    owner._refresh_backdrop()
    assert state._backdrop is made                               # once per photograph
    scene.presentation_image = _Image("b")
    owner._refresh_backdrop()
    assert state._backdrop.identity == "b" and state._backdrop_blend_s is None   # no transition: its own fade
    # A transition toward "c" starts: the reflection takes it now, crossfading over the
    # transition's duration; when the scene adopts "c" nothing is made again.
    scene.incoming_image = (_Image("c"), 3.5)
    owner._refresh_backdrop()
    incoming = state._backdrop
    assert incoming.identity == "c" and state._backdrop_blend_s == 3.5
    scene.incoming_image, scene.presentation_image = None, _Image("c")
    owner._refresh_backdrop()
    assert state._backdrop is incoming
    state._scene3d_detail = "KAK"                                # a tier without reflections
    owner._refresh_backdrop()
    assert state._backdrop is None
    state._scene3d_detail = "High"
    owner._controller.mode_id = "spectrum"                       # a mode that does not reflect
    owner._refresh_backdrop()
    assert state._backdrop is None


def test_the_mode_reuses_spectrum_runtime_with_an_owned_profile_and_lazy_renderer():
    from core.settings.visualizer_mode_registry import (
        get_resolved_mode_setting_profile,
        get_technical_profile_mode,
        get_visualizer_mode_descriptor,
    )

    descriptor = get_visualizer_mode_descriptor("extruded_spectrum")
    spectrum = get_visualizer_mode_descriptor("spectrum")
    assert (descriptor.frame_runtime_module, descriptor.frame_runtime_class) == (
        spectrum.frame_runtime_module, spectrum.frame_runtime_class)
    assert get_technical_profile_mode("extruded_spectrum") == descriptor.mode_id
    assert get_resolved_mode_setting_profile("extruded_spectrum", "shared_bar") == descriptor.mode_id
    code = ("import sys\n"
            "import core.settings.visualizer_mode_registry, rendering.quick.visualizer.item\n"
            "import widgets.spotify_visualizer.logical_frame_capture\n"
            "print([m for m in sys.modules if 'extruded_spectrum' in m and not m.endswith('_options')])\n")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True)
    assert result.stdout.strip() == "[]"


def test_translucent_bars_draw_in_a_painters_order_for_any_view():
    """H8: ghost columns and the reflection blend in an exact order. The eye is the orbit's
    inverse; the bars, in disjoint x slabs, draw farthest from it first."""
    import math
    import random

    from rendering.gl_programs.extruded_spectrum_program import EXTRUDED_CAMERA, EXTRUDED_PIVOT, extruded_draw_order
    from rendering.gl_programs.scene3d import scene3d_orbit_eye, scene3d_orbit_view

    pivot = (0.0, EXTRUDED_PIVOT, 0.0)
    rng = random.Random(8)
    for _ in range(300):
        tilt, turn = rng.uniform(0.0, math.pi / 2), rng.uniform(-math.pi, math.pi)
        eye = scene3d_orbit_eye(tilt, turn, camera=EXTRUDED_CAMERA, pivot=pivot, anchor=pivot)
        seen = scene3d_orbit_view(tuple(e - p for e, p in zip(eye, pivot)), tilt, turn)
        seen = tuple(v + a for v, a in zip(seen, pivot))                         # + the anchor
        assert seen == pytest.approx((0.0, 0.0, EXTRUDED_CAMERA), abs=1e-9)     # where the camera is
        first, step, count = rng.uniform(-2.0, -0.5), rng.uniform(0.02, 0.2), rng.randint(2, 64)
        order = extruded_draw_order(first, step, count, tilt, turn)
        assert sorted(order) == list(range(count))
        position = {bar: slot for slot, bar in enumerate(order)}
        for a in range(count):
            for b in range(count):
                xa, xb = first + a * step, first + b * step
                # Of two bars on the same side of the eye, the nearer one draws later.
                if (xa - eye[0]) * (xb - eye[0]) > 0 and abs(xa - eye[0]) < abs(xb - eye[0]):
                    assert position[a] > position[b]


def _with_bar_alpha(snapshot, *, fill_alpha, border_alpha):
    style = snapshot.logical.common.style.as_dict()
    style["fill_color"] = (*style["fill_color"][:3], fill_alpha)
    style["border_color"] = (*style["border_color"][:3], border_alpha)
    common = dataclasses.replace(snapshot.logical.common, style=freeze_render_fields(style))
    return dataclasses.replace(snapshot, logical=dataclasses.replace(snapshot.logical, common=common))


def test_a_transition_announces_its_photograph_when_it_starts():
    """The scene tells its listener at a transition's start what it is bringing in and over how
    long, and forgets it once it adopts a photograph."""
    from types import SimpleNamespace

    from rendering.quick.scene_controller import QuickSceneController

    scene = QuickSceneController.__new__(QuickSceneController)
    calls = []
    scene._readiness = SimpleNamespace(admission_open=True)
    scene._incoming_image = None
    scene._presentation_image_listener = lambda: calls.append(scene.incoming_image)
    scene.announce_incoming_image("next", 2.5)
    assert calls == [("next", 2.5)] and scene.incoming_image == ("next", 2.5)
    scene._readiness = SimpleNamespace(admission_open=False)
    scene.announce_incoming_image("later", 1.0)                      # a closed scene ignores it
    assert scene.incoming_image == ("next", 2.5) and len(calls) == 1
