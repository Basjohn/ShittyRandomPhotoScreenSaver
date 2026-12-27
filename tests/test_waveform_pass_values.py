"""Waveform's pass values (``waveform_pass_values``, N5.4: the native record's and settings' source) are the very blocks
the Python renderer packs, byte for byte, pass by pass, at a size without and with the floor's reduced pre-pass.
Test-owned settings and dynamics only (``tests.test_waveform_pulse_rim``'s); no preset value is read."""
from __future__ import annotations

from dataclasses import replace

import pytest

from tests.test_waveform_native_schema import _logical
from tests.test_waveform_pulse_rim import _settled, _state


@pytest.mark.parametrize("size", [(320, 200), (420, 1260), (3875, 1450)], ids=["inline", "prepass", "wide"])
def test_the_routes_card_values_are_the_pass_values(size):
    """The route's settings and sizes (``waveform_settings_values``, ``waveform_sizes``: computed from the card alone,
    never per frame) are the card-decided members and sizes ``waveform_pass_values`` draws with."""
    from types import SimpleNamespace

    from core.visualizer_engine.waveform_native_schema import SETTINGS_MEMBERS
    from rendering.gl_programs.waveform_shader_files import member_name
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_pass_values
    from rendering.quick.visualizer.native_route import waveform_settings_values, waveform_sizes

    values, configuration, _model, snapshot = _settled(floor_give=.6, strands_enabled=True)
    state = replace(_state(values, configuration, snapshot), framed_view=(1.5, 1.0, 1.0))
    drawn = SimpleNamespace(logical=SimpleNamespace(mode_state=state))
    passes, counts = waveform_pass_values(state, size)
    settings = waveform_settings_values(drawn, size)
    decided = {member_name(pass_id, member): value for pass_id, members in passes.items()
               for member, value in members.items() if member_name(pass_id, member) in SETTINGS_MEMBERS}
    assert decided and {name: settings[name] for name in decided} == {
        name: [float(v) for v in value] if isinstance(value, tuple) else float(value) for name, value in decided.items()}
    # A member the frame's passes leave out belongs to a pass the one program holds while it draws nothing (the
    # sparks before one is born, the pre-pass of a short scene, a stage turned off).
    owners = {member_name(pass_id, member): pass_id for pass_id, members in passes.items() for member in members}
    owners.update({member_name(pass_id, "uViewport"): pass_id for pass_id in
                   ("bursts", "bursts_mirror", "strays", "strays_mirror", "floor_prepass", "ribbon_behind", "cloth_mirror")})
    owners[member_name("floor_prepass", "uSpecMode")] = "floor_prepass"
    owners[member_name("stones", "uStoneTiles")] = owners[member_name("floor", "uStones")] = "stones"   # the core's own pass
    extra = {owners[name] for name in set(settings) - set(decided) if name in SETTINGS_MEMBERS}
    assert extra <= {"bursts", "bursts_mirror", "strays", "strays_mirror", "floor_prepass", "ribbon_behind",
                     "cloth_mirror", "stones"}
    sizes = waveform_sizes(drawn, size)
    assert sizes["reflection"] == tuple(counts["reflection_size"])
    assert sizes["prepass"] == tuple(counts["prepass_size"] or (1, 1))
    assert sizes["fog_volume"] == tuple(counts["fog_grid"]) and sizes["fog_volume_mirror"] == tuple(counts["fog_grid_mirror"])
    for camera in ("", "_mirror"):
        grid = counts["fog_grid" + camera]
        assert [settings[f"medium{camera}_groups_{axis}"] for axis in "xyz"] == [float(-(-v // 4)) for v in grid]
    # Negative control: another card's values are not this one's.
    assert waveform_settings_values(drawn, (size[0] + 40, size[1])) != settings


def test_the_kept_camera_is_the_one_its_settings_give_now():
    """A camera that holds is kept from picture to picture: whatever moves it gives the camera a fresh look gives."""
    import numpy as np

    from core.framed_view import FramedView
    from core.waveform_ribbon_scene import SPEC
    from core.waveform_ribbon_view import DEPTH_KEY, RAISE_KEY, SHIFT_KEY, physical_view
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_camera
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    values, configuration, _model, snapshot = _settled()
    state = replace(_state(values, configuration, snapshot), framed_view=(1.5, 1.0, 1.0), zoom=1.0, truck=0.0)
    settled = dict(state.parameters)
    seen = []
    for settings, others in (({}, {}), ({}, {"zoom": 0.8}), ({}, {"zoom": 0.8, "truck": 0.4}), ({}, {"framed_view": (2.5, 1.2, 1.2)}),
                             ({SPEC.key("turn"): 30.0}, {}), ({RAISE_KEY: 12.0}, {}), ({SHIFT_KEY: 0.1}, {}),
                             ({DEPTH_KEY: 0.5}, {}), ({SPEC.key("camera_fov"): 40}, {}), ({}, {})):
        assert set(settings) <= set(settled)
        shown = replace(state, parameters=freeze_render_fields({**settled, **settings}), **others)
        view = FramedView(*shown.framed_view)
        fresh = physical_view(shown.parameters, view.pixel_aspect, view.aperture_scale, zoom=shown.zoom, truck=shown.truck)
        kept = waveform_camera(shown)
        assert all(np.array_equal(a, b) for a, b in zip(kept, fresh, strict=True))
        assert waveform_camera(shown) is kept
        seen.append(b"".join(np.asarray(part).tobytes() for part in kept))
    assert len(set(seen)) == len(seen) - 1 and seen[0] == seen[-1]


def test_the_beads_draw_with_the_frames_own_cameras_and_only_while_there_are_some():
    """The Bead's passes: none without a record; with records, the glass and its glow share the scene's camera, the
    mirrored glow the reflection's, and the look is the settings'."""
    import numpy as np

    from core.visualizer_engine.waveform_native_schema import decode, encode, project
    from core.waveform_ribbon_beads import STRIDE, standing
    from rendering.quick.visualizer.implementations.waveform_ribbon import waveform_pass_values
    from rendering.quick.visualizer.native_route import waveform_behind_size

    values, configuration, _model, snapshot = _settled(strands_enabled=True, sparks_enabled=True, bead_enabled=True,
                                                       bead_glow=1.7, bead_match_colour=False,
                                                       bead_colour=[255, 0, 0, 255])
    size = (640, 420)
    record = np.zeros((2, STRIDE), np.float32)
    record[:, :4] = (0., 3., 0., .2), (1., 3., 0., .15)
    record[:, 11] = 1.
    bare = replace(_state(values, configuration, snapshot), framed_view=(1.5, 1.0, 1.0), beads=b"")
    beaded = replace(bare, beads=record.tobytes())
    names = {"beads", "bead_glow", "bead_glow_mirror"}
    (off, off_counts), (on, on_counts) = (waveform_pass_values(state, size) for state in (bare, beaded))
    assert not names & set(off) and not off_counts.get("beads_instances")
    assert names <= set(on) and on_counts["beads_instances"] == 2
    assert {name: value for name, value in on.items() if name not in names} == off     # every other pass is untouched
    assert tuple(on["beads"]["uMvp"]) == tuple(on["bead_glow"]["uMvp"]) != tuple(on["bead_glow_mirror"]["uMvp"])
    assert on["beads"]["uEye"][1] == -on["bead_glow_mirror"]["uEye"][1] > 0.
    assert on["beads"]["uBeadLook"][0] == pytest.approx(1.7)
    red, green, _blue, own = on["beads"]["uBeadColour"]
    assert own == 1. and red > .9 and green < .01
    # Travel Direction mirrors them with the ribbons: one camera, the eye and the matrix on the mirrored axis.
    flow = beaded.scene.flow
    turned = replace(beaded, scene=replace(beaded.scene, flow=replace(flow, direction=-flow.direction)))
    other = waveform_pass_values(turned, size)[0]["beads"]
    assert other["uEye"][0] == pytest.approx(-on["beads"]["uEye"][0]) and other["uEye"][1:] == on["beads"]["uEye"][1:]
    assert tuple(other["uMvp"]) != tuple(on["beads"]["uMvp"])
    # The record the core gets: the beads as drawn, and the ribbons' small picture only while there are beads.
    from types import SimpleNamespace
    sent, idle = project(_logical(beaded)), project(_logical(bare))
    stood = standing(beaded.beads, beaded.scene.material.cross_curve)
    assert sent["ribbon_beads"][:len(stood)] == stood and sent["ribbon_bead_floats"] == len(stood) // 4
    assert sent["beads_instances"] == 2 and sent["ribbon_behind_vertices"] == sent["ribbon_vertices"] > 0
    assert idle["beads_instances"] == idle["ribbon_behind_vertices"] == idle["ribbon_bead_floats"] == 0
    assert decode(encode(_logical(beaded)))["beads_instances"] == 2

    def picture(state):
        return waveform_behind_size(SimpleNamespace(logical=SimpleNamespace(mode_state=state)), size)
    switched_off = replace(bare, scene=replace(bare.scene, bead=replace(bare.scene.bead, enabled=False)))
    assert min(picture(beaded)) > 1 and max(picture(switched_off)) < min(picture(beaded))
