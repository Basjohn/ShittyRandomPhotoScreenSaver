"""CPU geometry contracts; synthetic dimensions are independent of authored presets."""
from dataclasses import replace
import math

import numpy as np
import pytest

from core.scene_geometry import CornerShape, VERTEX_STRIDE, floor_wall_corner


def rows(shape):
    return np.frombuffer(floor_wall_corner(shape).vertices, dtype="<f4").reshape(-1, 13)


def test_corner_winding_seams_tangent_frame_and_unfolded_receiver():
    shape = CornerShape(width=7.3, depth=4.1, height=2.7, bevel=.31, bevel_segments=9)
    mesh, vertices = floor_wall_corner(shape), rows(shape)
    assert mesh.vertex_count == 6 * (shape.bevel_segments + 2)
    assert len(mesh.vertices) == mesh.vertex_count * VERTEX_STRIDE
    assert np.isfinite(vertices).all()
    triangles = vertices.reshape(-1, 3, 13)
    normals = np.cross(triangles[:, 1, :3] - triangles[:, 0, :3],
                       triangles[:, 2, :3] - triangles[:, 0, :3])
    assert (np.einsum("ij,ij->i", normals, triangles[:, :, 3:6].mean(axis=1)) > 0).all()
    assert np.linalg.norm(vertices[:, 3:6], axis=1) == pytest.approx(1, abs=1e-6)
    assert np.einsum("ij,ij->i", vertices[:, 3:6], vertices[:, 6:9]) == pytest.approx(0)
    assert (vertices[:, 9] == 1).all()
    quads = vertices.reshape(-1, 6, 13)
    # Every whole seam row (including normals/UV/material) exactly agrees at adjacent strips.
    assert np.array_equal(quads[:-1, 5], quads[1:, 0])
    assert np.array_equal(quads[:-1, 2], quads[1:, 1])
    assert (np.diff(quads[:, 0, 11]) > 0).all()
    assert quads[-1, 5, 11] == pytest.approx(shape.depth - shape.bevel + shape.bevel * math.pi / 2
                                          + shape.height - shape.bevel)
    assert vertices[:, :3].min(axis=0) == pytest.approx([-shape.width / 2, 0, -shape.depth])
    assert vertices[:, :3].max(axis=0) == pytest.approx([shape.width / 2, shape.height, 0])


def test_shape_detail_keys_cover_each_input_and_bytes_are_deterministic():
    shape = CornerShape(width=7.3, depth=4.1, height=2.7, bevel=.31, bevel_segments=9)
    assert floor_wall_corner(shape) == floor_wall_corner(replace(shape))
    for field, value in (("width", 9), ("depth", 7), ("height", 4), ("bevel", .7), ("bevel_segments", 5)):
        changed = replace(shape, **{field: value})
        assert changed.key != shape.key
        assert floor_wall_corner(changed).vertices != floor_wall_corner(shape).vertices
    assert not any(name in shape.__dataclass_fields__ for name in ("camera", "light", "roughness", "transform"))


@pytest.mark.parametrize("changes", [{"width": float("nan")}, {"depth": 0}, {"height": -1},
                                     {"bevel": 3}, {"bevel": 0}, {"bevel_segments": 0},
                                     {"bevel_segments": 257}, {"bevel_segments": 2.5},
                                     {"bevel_segments": True}, {"width": True}])
def test_invalid_shape_refuses_before_allocation(changes):
    with pytest.raises(ValueError):
        CornerShape(**changes)


@pytest.mark.parametrize("shape", [CornerShape(depth=1e4, bevel=1e-12),
                                  CornerShape(height=math.nextafter(.4, math.inf), bevel=.4),
                                  CornerShape(width=1e-100)])
def test_float32_collapse_refuses_degenerate_uploaded_faces_or_receiver_coordinates(shape):
    with pytest.raises(ValueError, match="float32"):
        floor_wall_corner(shape)
