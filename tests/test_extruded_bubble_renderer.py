"""Extruded Bubble's scene mapping (pure) and its renderer's resource contract through the production render host on
an offscreen context (no window). No pixel goldens: looks are judged against the operator's mocks in the lab."""
from __future__ import annotations


import dataclasses
import math

import numpy as np
import pytest

from rendering.gl_programs import extruded_bubble_scene as scene
from tests._visualizer_frozen_settings import frozen_visualizer_settings
from tools.gl_reference.gl_resources import delete_program

SETTINGS = frozen_visualizer_settings("extruded_bubble")


def _record(x=0.0, y=0.0, z=-10.0, radius=1.0, alpha=1.0, ident=1.0, cluster=-1.0):
    return (x, y, z, radius, alpha, 0.0, ident, cluster)


@pytest.mark.parametrize("turn, tilt", [(0.0, 0.0), (0.37, -0.3), (-0.8, 0.45), (1.0, 0.0)])
def test_the_camera_is_a_rotation_pitched_up_and_turned_about_the_vertical(turn, tilt):
    view_to_world, world_to_view, tan, projection = scene.camera(turn, tilt, 16 / 9)
    axes = np.asarray(view_to_world).reshape(3, 3)                    # rows: right, up, back
    assert np.allclose(axes @ axes.T, np.eye(3), atol=1e-9)
    assert np.linalg.det(axes) == pytest.approx(1.0)
    assert np.allclose(np.asarray(world_to_view).reshape(3, 3), axes.T)
    assert axes[0][1] == pytest.approx(0.0)                           # the horizon stays level (no roll)
    pitch = math.degrees(math.asin(-axes[2][1]))                      # looking along -back
    assert pitch == pytest.approx(16.0 + 90.0 * tilt)
    assert tan[0] / tan[1] == pytest.approx(16 / 9)
    assert projection[5] == pytest.approx(1.0 / tan[1])


def _physical_ndc(view, point):
    orient, wtv, eye, tan, projection = view
    offset = np.asarray(point, dtype=float) - np.asarray(eye)
    cam = np.asarray(wtv).reshape(3, 3).T @ offset
    assert cam[2] < 0.0
    return (cam[0] / -cam[2] / tan[0], cam[1] / -cam[2] / tan[1])


def test_physical_scene_zoom_dollies_without_fov_change_or_rotating():
    plain = scene.physical_camera(0.0, 0.0, 1.5)
    zoomed = scene.physical_camera(0.0, 0.0, 1.5, scale=2.0)
    assert zoomed[0] == plain[0]
    assert zoomed[3] == plain[3] and zoomed[4] == plain[4]
    assert np.linalg.norm(np.asarray(zoomed[2]) - scene.ORBIT_PIVOT) == pytest.approx(scene.ORBIT_DISTANCE / 2.0)
    assert np.linalg.norm(np.asarray(plain[2]) - scene.ORBIT_PIVOT) == pytest.approx(scene.ORBIT_DISTANCE)
    point = tuple(scene.ORBIT_PIVOT[i] + (2.0 if i == 0 else 0.0) for i in range(3))
    assert abs(_physical_ndc(zoomed, point)[0]) > abs(_physical_ndc(plain, point)[0])


def test_pan_is_physical_translation_not_an_additional_rotation_or_lens_shift():
    plain = scene.physical_camera(.2, .1, 1.6)
    panned = scene.physical_camera(.2, .1, 1.6, pan_x=.15, pan_y=-.1)
    assert panned[0] == plain[0] and panned[1] == plain[1]
    assert panned[3] == plain[3] and panned[4] == plain[4]
    assert panned[4][8] == panned[4][9] == 0.0
    assert np.linalg.norm(np.asarray(panned[2]) - plain[2]) > 0.0
    # Different camera-space distances MUST exhibit different apparent shifts.
    right = np.asarray(plain[0][:3])
    back = np.asarray(plain[0][6:9])
    eye = np.asarray(plain[2])
    nearer = eye - back * 6 + right * 1.0
    farther = eye - back * 18 + right * 1.0
    dx_near = _physical_ndc(panned, nearer)[0] - _physical_ndc(plain, nearer)[0]
    dx_far = _physical_ndc(panned, farther)[0] - _physical_ndc(plain, farther)[0]
    assert dx_near * dx_far > 0.0
    assert abs(dx_near) > abs(dx_far) * 2.0


def test_existing_alt_orbit_changes_camera_pose_but_pan_does_not():
    initial = scene.physical_camera(0., 0., 16 / 9)
    turned = scene.physical_camera(.25, 0., 16 / 9)
    assert turned[0] != initial[0] and turned[2] != initial[2]
    assert np.linalg.norm(np.asarray(turned[2]) - scene.ORBIT_PIVOT) == pytest.approx(scene.ORBIT_DISTANCE)
    assert scene.physical_camera(0., 0., 16 / 9, pan_x=.2)[0] == initial[0]

def test_physical_radius_has_real_perspective_and_lifetime_does_not_shrink_it():
    records = _record(z=-4.) + _record(z=-16., ident=2.) + _record(z=-4., alpha=.25, ident=3.)
    rows = scene.bubble_instances(records)
    assert rows[:,3] == pytest.approx((1.,1.,1.))
    assert rows[:,6] == pytest.approx((1.,1.,.25))
    assert rows[:,:3] == pytest.approx(np.asarray(records).reshape(-1,8)[:,:3])
    tan = scene.camera(0,0,1.6)[2]
    radii = rows[:,3] / (-rows[:,2] * tan[1])
    assert radii[0] == pytest.approx(4*radii[1])
    assert radii[0] == pytest.approx(radii[2])


def test_fused_members_and_faded_bubbles_are_not_shells_and_clusters_carry_physical_members_and_alpha():
    records = _record(x=-.8, cluster=1.) + _record(x=.8, ident=2., cluster=1., alpha=.25) + _record(alpha=0.,ident=3.)
    assert len(scene.bubble_instances(records)) == 0
    clusters = scene.cluster_instances(records,(2.,0.,1.,-1.))
    assert clusters.shape == (1,scene.CLUSTER_FLOATS)
    assert clusters[0,:4] == pytest.approx(records[:4])
    assert clusters[0,4:8] == pytest.approx(records[8:12])
    assert clusters[0,8:12].tolist() == [0.]*4
    assert clusters[0,16:19] == pytest.approx((1.,.25,0.))
    assert clusters[0,19:] == pytest.approx((1.,1.,0.))                 # their steady radii, for the lens
    swelled = scene.cluster_instances((0.,0.,-10.,1.4,1.,.4,1.,1.) + _record(x=1., ident=2., cluster=1.),(2.,0.,1.,-1.))
    assert swelled[0,3] == pytest.approx(1.4) and swelled[0,19:21] == pytest.approx((1.,1.))


def test_ordinary_physical_shells_reach_shared_focus_without_synthetic_near_population():
    _v, view, _tan, _p = scene.camera(0.,0.,16/9)
    rows = scene.bubble_instances(_record(z=-3.) + _record(z=-20.,ident=2.))
    def circle(shell,focus):
        depth = -(shell[:3] @ np.asarray(view).reshape(3,3))[2]
        return 22*max(focus-(depth-shell[3]),0)/max(-(shell[:3] @ np.asarray(view).reshape(3,3))[2]-shell[3],2.5)
    assert rows[:,5].tolist() == [0.,0.]
    assert circle(rows[0],4.) > 1.5
    assert circle(rows[0],5.5) > circle(rows[0],4.)
    assert circle(rows[1],5.5) == 0.
    assert scene.bubble_instances(()).shape == (0,scene.SHELL_FLOATS)


def test_glint_proxies_follow_physical_bubbles_and_lifetime_opacity():
    rows = scene.bubble_instances(_record() + _record(alpha=.25,ident=2.))
    proxies = scene.glint_proxies(rows,(0.,1.,0.),3.)
    assert len(proxies) == 2
    assert np.all(proxies[:,1] > rows[:,1])
    assert proxies[:,4] == pytest.approx((3.,.75))


@pytest.mark.parametrize("light_type", ["Sunlit Surface", "Deep Light"])
def test_every_light_type_gives_the_knobs_the_renderer_reads(light_type):
    knobs = scene.scene_knobs({**SETTINGS, "extruded_bubble_light_type": light_type})
    for key in ("sun", "sun_below", "spec_dir", "light", "water", "deep", "sky", "shaft", "absorb", "exposure",
                "surface", "shaft_y", "focus", "aperture"):
        assert key in knobs, key
    for key in ("sun", "sun_below", "spec_dir"):
        assert np.linalg.norm(knobs[key]) == pytest.approx(1.0)
    assert knobs["sun_below"][1] > 0.0                                 # the light comes from above


def test_particle_amount_changes_density_without_dimming_each_remaining_point_again():
    low, high = 0.2, 0.8                                           # TEST INPUT: a Particles range
    # Caller already resolved the operator's low/high Range into state.emission. Renderer must not
    # perform an additional interpolation (the old test encoded that exact double-range bug).
    quiet, loud = scene.speck_amount(low), scene.speck_amount(high)
    assert quiet[0] < loud[0] and quiet[1] == loud[1] == 2.4
    assert loud[0] / quiet[0] == pytest.approx((high / low) ** 2)  # density shaping preserved
    assert scene.speck_amount(0.5) == pytest.approx((0.25, 2.4))
    assert scene.speck_amount(0.)[0] == 0.
    assert scene.speck_amount(1.) == pytest.approx((1.,2.4))

def test_ray_strength_reads_its_range_at_the_ray_driver_and_is_off_when_disabled():
    low, high = SETTINGS["extruded_bubble_rays"]
    on = {**SETTINGS, "extruded_bubble_rays_enabled": True}
    assert scene.ray_strength(on, 0.0) == pytest.approx(low)
    assert low <= scene.ray_strength(on, .15) < scene.ray_strength(on, .75)
    assert scene.ray_strength(on, 1.0) == pytest.approx(high)
    assert scene.ray_strength(on, 2.0) == pytest.approx(high)
    assert scene.ray_strength({**SETTINGS, "extruded_bubble_rays_enabled": False}, 0.7) == 0.0


@pytest.mark.parametrize("light", ["Sunlit Surface", "Deep Light"])
def test_ray_softness_reaches_the_actual_marched_shaft_consumer(light):
    for value in (0., .35, 1.):
        knobs = scene.scene_knobs({**SETTINGS, "extruded_bubble_light_type": light,
                                  "extruded_bubble_ray_softness": value})
        assert knobs["shaft_soft"] == value


def test_ray_shimmer_deepens_as_the_rays_rise_and_a_held_passage_reaches_further():
    on = {**SETTINGS, "extruded_bubble_rays_enabled": True, "extruded_bubble_ray_shimmer": 0.5}
    quiet, loud = scene.ray_motion(on, 0.0, 0.0), scene.ray_motion(on, 1.0, 1.0)
    assert 0.0 < quiet[0] < loud[0] <= 0.5
    assert quiet[1] < loud[1]
    assert scene.ray_motion({**on, "extruded_bubble_ray_shimmer": 0.0}, 1.0, 1.0)[0] == 0.0
    assert scene.ray_motion({**on, "extruded_bubble_rays_enabled": False}, 1.0, 1.0) == (0.0, 1.0)


def test_procedural_populations_resolve_each_range_once_and_keep_per_owner_quality():
    from rendering.quick.visualizer.implementations.extruded_bubble import (
        _procedural_fill,
    )

    low, high = 2, 7                                               # TEST INPUT: a Bead Chains range
    settings = {**SETTINGS, "extruded_bubble_bead_chains": [low, high], "scene3d_detail": "High"}
    quiet, snow, fizz = _procedural_fill(settings, 0.0, 0.0)
    loud, _, _ = _procedural_fill(settings, 1.0, 0.0)
    assert snow == fizz == 0 and quiet < loud  # zero Particles does not kill chain Range modulation
    assert loud / quiet == pytest.approx(high / low)
    assert _procedural_fill({**settings, "extruded_bubble_bead_chains": [0, 0]}, 1.0, 1.0)[0] == 0
    _, snow, fizz = _procedural_fill(settings, 1.0, 1.0)
    assert snow > 0 and fizz > 0
    cheaper = _procedural_fill({**settings, "scene3d_detail": "Balanced"}, 1.0, 1.0)
    assert cheaper[0] < loud and 0 < cheaper[1] < snow and 0 < cheaper[2] < fizz

# --- the renderer through the production host -------------------------------------------------------------------


def _snapshot(fade=1.0, **parameters):
    from tests.test_qtquick_extruded_spectrum import H, W
    from tools.onboarding_preview_foundry import _build_spectrum_preview_snapshot

    snapshot = _build_spectrum_preview_snapshot(width=W, height=H, mode="extruded_bubble", settings=SETTINGS)
    state = snapshot.logical.mode_state
    state = dataclasses.replace(state, parameters={**dict(state.parameters), **parameters})
    logical = dataclasses.replace(snapshot.logical, mode_state=state)
    presentation = dataclasses.replace(snapshot.presentation, content_fade=fade)
    return dataclasses.replace(snapshot, logical=logical, presentation=presentation)


@pytest.mark.qt
@pytest.mark.parametrize("stage", ["bubble", "particle"])
def test_an_instance_of_no_size_draws_no_quad(qt_app, stage):
    """Generated instances left out (or faded to nothing) carry radius 0. The vertex stages' size floors (half a pixel
    so specks resolve) once drew each as a shaded dot; with no size there is no quad at all."""
    from OpenGL import GL

    from rendering.gl_programs.extruded_bubble_program import BUBBLE_VERTEX, GLASS_BLOCK, PARTICLE_BLOCK, PARTICLE_VERTEX
    from tools.gl_reference.gl_resources import compile_program
    from tools.pass_block_gl import PassBlockGL
    from tools.labs.render_target import OffscreenRenderTarget

    gl = PassBlockGL(GL)          # the stages' values are their pass block (N1.6), set by name as before
    width, height = 96, 64
    capture = OffscreenRenderTarget(width, height)
    try:
        assert capture.context.makeCurrent(capture.surface)
        _v, _w, tan, projection = scene.camera(0.0, 0.0, width / height)
        program = compile_program(BUBBLE_VERTEX if stage == "bubble" else PARTICLE_VERTEX,
                                  "#version 460 core\nout vec4 colour;\nvoid main() { colour = vec4(1.0); }\n",
                                  label="no-size test")
        gl.register(program, GLASS_BLOCK if stage == "bubble" else PARTICLE_BLOCK)
        gl.glUseProgram(program)
        for name, value in (("uFocus", 10.0), ("uAperture", 0.0), ("uCrisp", 0.0), ("uNearLayer", 0.0),
                            ("uPixel", 2.0 * tan[1] / height), ("uSpecks", 1.0), ("uParticleRadiusShare", 1.0)):
            location = gl.glGetUniformLocation(program, name)
            if location >= 0:
                gl.glUniform1f(location, value)
        gl.glUniformMatrix3fv(gl.glGetUniformLocation(program, "uWorldToView"), 1, False,
                              np.eye(3, dtype=np.float32))
        gl.glUniformMatrix4fv(gl.glGetUniformLocation(program, "uProjection"), 1, False,
                              np.asarray(projection, dtype=np.float32))
        vao = int(np.asarray(gl.glGenVertexArrays(1)).ravel()[0])
        gl.glBindVertexArray(vao)

        def lit(radius):
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, capture.fbo)
            gl.glViewport(0, 0, width, height)
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glDisable(gl.GL_BLEND)
            gl.glClearColor(0.0, 0.0, 0.0, 0.0)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT)
            gl.glVertexAttrib4f(0, 0.0, 0.0, -5.0, radius)      # straight ahead
            gl.glVertexAttrib4f(1, 1.0, 0.0, 0.5, 0.0)
            gl.glVertexAttrib1f(2, 1.0)                    # explicit lifetime attribute for ordinary shells
            gl.glVertexAttrib1f(3, radius)                 # steady lens radius = the drawn one
            gl.glDrawArraysInstanced(gl.GL_TRIANGLE_STRIP, 0, 4, 1)
            gl.glFinish()
            pixels = gl.glReadPixels(0, 0, width, height, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE)
            return int(np.count_nonzero(np.frombuffer(bytes(pixels), dtype=np.uint8)))

        assert lit(1e-6) > 0                                    # the smallest size still resolves (the floor)
        assert lit(0.0) == 0
        gl.glBindVertexArray(0)
        gl.glDeleteVertexArrays(1, [vao])
        delete_program(program)
    finally:
        gl.release()
        capture.close()


@pytest.mark.parametrize("light_type", ["Sunlit Surface", "Deep Light"])
def test_light_tint_carries_the_lights_colour_into_the_water(light_type):
    """Light Tint sets how much of the light's own colour the water's shafts and glow carry, for either light (a deep
    light's glow, beams and veils usually take it; under a surface the sky's light is mostly the water's)."""
    orange = {**SETTINGS, "extruded_bubble_light_colour": [255, 130, 50, 255],
              "extruded_bubble_water_colour": [8, 30, 40, 255], "extruded_bubble_light_type": light_type}
    light = np.asarray(scene._rgb(orange["extruded_bubble_light_colour"]))

    def distance(tint, key):
        knobs = scene.scene_knobs({**orange, "extruded_bubble_light_tint": tint})
        colour = np.asarray(knobs[key]) / max(knobs[key])
        return float(np.abs(colour - light / light.max()).sum())
    for key in ("sky", "shaft"):
        assert distance(0.85, key) < 0.5 * distance(0.3, key)


