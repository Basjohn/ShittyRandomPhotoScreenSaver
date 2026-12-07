"""Neon Lake's basin mesh keeps its exact bytes (Current_Plan step 6, the preset-switch freeze).

The digests were taken from the per-element Python build before it was vectorised: the float64 coordinates in
emission order and the float32 bytes the upload takes. Any change to the triangles, their order or a single
rounding shows here. The lattices are test-owned (never a preset): the plain and camera-side-band paths, odd and
even subdivision, and painted reaches that cross the band, sit in far corners, form an L, lie inside the origin,
or scatter on every side so grown cells of different step counts meet ungrown ones.
"""
from __future__ import annotations

import hashlib

import pytest

from rendering.gl_programs.neon_lake_basin_mesh import (
    BASIN_MESH_FINE_ROWS, BASIN_MESH_SUBDIVISION, NO_EXTENT, basin_mesh_points, basin_mesh_vertices, upload_bytes)
from rendering.gl_programs.scene3d import scene3d_grid_vertices

EXTENT = (0.375, 0.375, 0.75, 0.0)
CORNERS = ((-1.4, -0.9, -1.1, -0.6), (1.6, 0.6, 1.9, 0.9))
ELL = ((-1.4, -0.9, -1.1, -0.6), (-1.1, -0.9, -0.8, -0.6), (-1.1, -0.6, -0.8, -0.3))


def _scatter() -> tuple:
    """A ragged spread of tiles on every side of the origin, as a heavily painted landscape has: touching tiles,
    gaps, tiles across the camera-side band and inside the origin."""
    tiles = []
    for row in range(-6, 10):
        for col in range(-8, 12):
            if (row * 7 + col * 3) % 5 in (0, 1):
                left, front = col * 0.18 - 0.1, row * 0.15 - 0.2
                tiles.append((left, front, left + 0.18, front + 0.15))
    return tuple(tiles)


CASES = {
    "plain": ((24, 16), NO_EXTENT, 1, (float("-inf"), float("inf")), None),
    "band": ((24, 16), EXTENT, BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, None),
    "band_odd": ((24, 16), EXTENT, 3, BASIN_MESH_FINE_ROWS, None),
    "across_band": ((24, 16), EXTENT, BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, ((-1.4, -1.2, -0.5, 0.4),)),
    "corners": ((24, 16), EXTENT, BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, CORNERS),
    "corners_no_band": ((24, 16), EXTENT, 1, BASIN_MESH_FINE_ROWS, CORNERS),
    "ell": ((24, 16), EXTENT, BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, ELL),
    "inside_origin": ((24, 16), EXTENT, BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, ((0.2, 0.2, 0.8, 0.8),)),
    "scatter": ((60, 40), (0.25, 0.25, 0.5, 0.1), BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, _scatter()),
    "scatter_tier": ((180, 120), (0.25, 0.25, 0.5, 0.1), BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, _scatter()),
    "unpainted_tier": ((180, 120), (0.25, 0.25, 0.5, 0.1), BASIN_MESH_SUBDIVISION, BASIN_MESH_FINE_ROWS, None),
}

# name: (float64 values, sha256 of the float64 bytes, sha256 of the float32 upload bytes)
DIGESTS = {
    "plain": (84480, "caa96c74793710b0a584dd236c684f9135db9533f153724c8752a538b3e8968d",
        "6e1bbee6caf39aa1d290b558eb07300569a8a9dec0a18707319534623e2a33a8"),
    "band": (164088, "93acf93069b30d3738ea78f8bb7a2dab5866dfc8bd44ac14908c154cea960a7b",
        "d49c706322c8af6a070efffe6f15a11860a076b3238a2f31ac1ad066e030ff46"),
    "band_odd": (241680, "4b71f361dfe9d199ab1088ce6e5b2619f989e07bc160291025736b3ed0c21693",
        "126a564e68852407e8ec4e9f2b313b1f3240835e660f9c93ca4832345c667019"),
    "across_band": (185724, "ece4f13dbf21a7c55a8b27cb4f1007e8620503e46730e3ff68af99aceb5da5a8",
        "f201eac6e76a3d7585f96b58d88a69aa6ac234d4377a37544565fa68f9cc100c"),
    "corners": (167376, "9e0e17917e9ed414967349f8ae3e0b5913c84d48a24fb0a159f5587396b82b1e",
        "5ffc81a0c58d922448f8049117aeed7277d4ef8abdd3772647c71c0937cffce1"),
    "corners_no_band": (119268, "80d14e5c0b4e29a419fbef3dcc5445cceb3c0b8d1dd3a65a44863fc62e17e133",
        "a4099e7250598f71dc43cb031e820dd0c85d69c5aa8102477206149fdac713c8"),
    "ell": (171828, "e1801295706add4a0814a44ebc64c0e5eb7bd6724e50ab3d6201aa6465f4c4ef",
        "2ccd3b4b518dd01645466ec6cce048120d9ba7925244198cb8bcf3c1b0db69d5"),
    "inside_origin": (164088, "d23ea2591fd80cdea6afec94a2b3a05c795ed78874512fac629fa0d9e3774142",
        "fd8801b011109a116003a2a783fda6db4249fc92dba3ed80a1d3a62c941855bf"),
    "scatter": (701988, "6775f8914521798aa0f815bfc7329e05d731a05cf0fab7365adc48e24a0f4a38",
        "eba025d5a12c16602ae7a4bd52fd4bf5d6bb6c9e7651393201cf213a1dfc6925"),
    "scatter_tier": (4312872, "b9e34c16d1108af0e23cda602699ebf30939086d19362d6337bb3aec9792dcbd",
        "c585c8f8aff17e7d2aaea71caa8984e9648091ed1193127f3cfb0e34d99c3e27"),
    "unpainted_tier": (2032800, "052e979a5c172a91ee1b7a2c1aca0683a334d3cc97707a82580978629da863b3",
        "a1d54e01fa8b4400655265d4b8999204a57c463a421fad486b05e6fef99ffeca"),
}


def build(case):
    cells, extent, parts, fine_rows, reach = case
    exact = basin_mesh_vertices(cells, extent, parts, fine_rows, reach)
    return exact, upload_bytes(exact)


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_basin_mesh_keeps_its_bytes(name):
    exact, upload = build(CASES[name])
    count, exact_digest, upload_digest = DIGESTS[name]
    assert len(exact) == count
    assert hashlib.sha256(exact.tobytes()).hexdigest() == exact_digest
    assert hashlib.sha256(upload).hexdigest() == upload_digest


def test_upload_bytes_is_the_float32_cast_of_every_input_it_takes():
    from array import array

    for values in (basin_mesh_points((24, 16), EXTENT), scene3d_grid_vertices(1, 1), [0.1, -2.5, 1e-8, 3]):
        assert upload_bytes(values) == array("f", values).tobytes()


def test_the_marks_are_every_lattice_point_row_after_row():
    from array import array

    from rendering.gl_programs.neon_lake_basin_mesh import basin_lattice

    xs, ys = basin_lattice((24, 16), EXTENT)
    assert basin_mesh_points((24, 16), EXTENT) == array("d", (value for v in ys for u in xs for value in (u, v)))
