"""Negative controls and upload gates for the isolated N6.2 native proof."""
from copy import deepcopy
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native/core/python"))
from core.scene_geometry import CornerShape, floor_wall_corner
import static_scene_check as scene


@pytest.mark.parametrize("key", ["mesh_buffers_mesh_uploads", "mesh_buffers_mesh_bytes", "mesh_buffers_buffers_created",
                                 "mesh_buffers_meshes", "mesh_buffers_arenas", "mesh_buffers_arena_bytes", "generation"])
def test_retained_gate_rejects_new_upload_allocation_or_build(key):
    snapshot = {"live": {name: 1 for name in ("mesh_buffers_mesh_uploads", "mesh_buffers_mesh_bytes",
                "mesh_buffers_buffers_created", "mesh_buffers_meshes", "mesh_buffers_arenas", "mesh_buffers_arena_bytes")},
                "state": {"mesh_buffers": {"generation": 3}}}
    assert all(scene.retained_checks(snapshot, deepcopy(snapshot)).values())
    changed = deepcopy(snapshot)
    if key == "generation":
        changed["state"]["mesh_buffers"][key] += 1
    else:
        changed["live"][key] += 1
    assert not all(scene.retained_checks(snapshot, changed).values())


def test_negative_controls_corrupt_only_the_named_contract():
    data = floor_wall_corner(CornerShape()).vertices
    original = np.frombuffer(data, dtype="<f4").reshape(-1, 13)
    wrong_normals = np.frombuffer(scene.altered(data, normals=True), dtype="<f4").reshape(-1, 13)
    assert np.array_equal(wrong_normals[:, 3:6], -original[:, 3:6])
    assert np.array_equal(wrong_normals[:, :3], original[:, :3])
    assert np.array_equal(wrong_normals[:, 6:], original[:, 6:])
    wrong_winding = np.frombuffer(scene.altered(data, winding=True), dtype="<f4").reshape(-1, 3, 13)
    assert np.array_equal(wrong_winding, original.reshape(-1, 3, 13)[:, [0, 2, 1]])
    assert scene.altered(scene.altered(data, winding=True), winding=True) == data


def test_camera_projection_matches_pose_and_lens_without_backend_or_mesh_state():
    import math

    camera = scene.camera_record((0., 0., 10., .8))
    matrix = np.asarray(camera["u_viewprojection"]).reshape(4, 4, order="F")
    centre = np.asarray([*scene.LOOK, 1.])
    projected = matrix@centre
    assert projected[:2] == pytest.approx([0., 0.], abs=1e-12)
    assert projected[3] == pytest.approx(10.)
    horizontal = matrix@(centre+np.asarray([1., 0., 0., 0.]))
    vertical = matrix@(centre+np.asarray([0., 1., 0., 0.]))
    assert horizontal[0]/horizontal[3] == pytest.approx(1/(10*math.tan(.4)*(scene.CARD[0]/scene.CARD[1])))
    assert vertical[1]/vertical[3] == pytest.approx(1/(10*math.tan(.4)))
    # The eye is pose data for lighting; the actual look-at centre remains fixed on orbit.
    turned = scene.camera_record((.8, .3, 15., .8))
    assert turned["u_eye"] != camera["u_eye"]
    turn_matrix = np.asarray(turned["u_viewprojection"]).reshape(4, 4, order="F")
    assert (turn_matrix@centre)[:2] == pytest.approx([0., 0.], abs=1e-12)


def test_native_parity_rejects_reproduced_excess_instead_of_masking_precision(tmp_path):
    import mesh_buffer_check as harness

    reference = np.zeros((50, 50, 4), dtype=np.uint8)
    np.savez(tmp_path / "static_scene_opengl.npz", baseline=reference)
    np.savez(tmp_path / "static_scene_vulkan.npz", baseline=reference)
    assert scene.cross_compare(harness, tmp_path)["pass"]
    changed = reference.copy()
    changed[10, 1:41:2, 0] = 1
    np.savez(tmp_path / "static_scene_vulkan.npz", baseline=changed)
    result = scene.cross_compare(harness, tmp_path)
    assert not result["pass"]
    assert result["compared"]["baseline"]["max_level"] == 1
    assert result["compared"]["baseline"]["differing"] == 20
