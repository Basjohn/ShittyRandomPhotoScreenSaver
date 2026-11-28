"""N5.5 Neon Lake's C++ boxes (ABI 48), GPU-free (Current_Plan.md N5.5; ``native/core/src/abi.h`` 48).

Box 1, the 32-bit float item texture: the face's ``r32f`` call, the core's sources (the R32F flag, the fail-closed linear
gate for 32-bit float item textures, the builds counter), and the proof harness's pure judgement
(``native/core/python/float_texture_check.py``): texels placed by the texel each pixel names, the exact check refusing
flipped rows and half floats, the byte counts, the classification and the ulp bound. Each test holds its negative
control. The drawn proof is ``mesh_buffer_check.py --rounds float_textures`` (hidden hosts, both APIs, the Python
reference child).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "native" / "core" / "src"
HARNESS = ROOT / "native" / "core" / "python"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))


def _source(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def _ft():
    import float_texture_check

    return float_texture_check


def _decode(pixels: bytes, stored: str, size: int):
    """The (size, size, 2) r and g a texelFetch of the core's upload would read."""
    import numpy as np

    if stored == "r32f":
        out = np.zeros((size, size, 2), np.float32)
        out[..., 0] = np.frombuffer(pixels, "<f4").reshape(size, size)
        return out
    dtype = "<f2" if stored == "rgba16f" else "<f4"
    return np.frombuffer(pixels, dtype).reshape(size, size, 4)[..., :2].astype(np.float32)


# ------------------------------------------------------------------------------------------------ the face and core

def test_an_r32f_item_texture_is_four_bytes_a_texel_sent_with_red_float():
    from rendering.native.mode import TEXTURE_FORMATS, NativeMode

    assert "r32f" in TEXTURE_FORMATS
    calls = []
    mode = NativeMode(SimpleNamespace(composite_mode_texture=lambda *args: calls.append(args)),
                      SimpleNamespace(_live=lambda: 1))
    mode._handle = lambda: 7
    mode.texture("field", bytes(4 * 4), (4, 1), format="r32f")
    # in_frame, half_float, full_float, red_float
    assert calls[-1][5:] == (False, False, False, True)
    mode.texture("field", bytes(16 * 4), (4, 1), format="rgba32f")
    assert calls[-1][5:] == (False, False, True)                  # control: ABI 37's form is unchanged
    with pytest.raises(ValueError, match="no mips"):
        mode.texture("field", bytes(4 * 4), (4, 1), format="r32f", mips=True)


def test_the_core_maps_red_float_to_r32f_and_refuses_two_flags():
    module = _source("module.cpp")
    composite = _source("composite.cpp")
    assert '"Ls(ii)O|ppppp"' in module and "redFloat != 0" in module
    # textureMode refuses more than one of the half, full and red flags, and maps red to R32F.
    assert "if (int(halfFloat) + int(fullFloat) + int(redFloat) > 1) {" in composite
    assert re.search(r"redFloat \? ModeTextureFormat::R32F", composite)
    # Negative control: the ABI 37 parse (four optional flags) is gone; an eight-argument caller still parses.
    assert '"Ls(ii)O|pppp"' not in module


def test_the_linear_gate_covers_float32_item_textures_and_builds_are_counted():
    mode_cpp = _source("mode_content.cpp")
    header = _source("mode_content.h")
    gate = mode_cpp[mode_cpp.index("QString ModeContent::itemTextureFilterRefusal("):]
    gate = gate[:gate.index("\n}\n")]
    assert "SamplerFilter::Linear" in gate
    assert "QRhiTexture::RGBA32F" in gate and "QRhiTexture::R32F" in gate
    assert "storageImageLinearFilter(" in gate
    assert "filters the item texture '%3' linearly" in gate
    # Every place a sampler is bound or built consults it (the draw's bindings, the compute bindings, the build).
    assert mode_cpp.count("itemTextureFilterRefusal(") >= 4
    assert "itemTextureFilterRefusal" in header
    assert "++m_report.builds;" in mode_cpp and 'QStringLiteral("builds")' in mode_cpp
    # Negative control: an RGBA16F or RGBA8 texture never reaches the device fact (the gate is for 32-bit floats only).
    assert "RGBA16F" not in gate and "RGBA8" not in gate


def test_the_abi_is_48_in_the_header_and_the_loader():
    header = _source("abi.h")
    defined = int(re.search(r"^#define SRPSS_NATIVE_CORE_ABI (\d+)$", header, re.M).group(1))
    assert defined == loader.EXPECTED_ABI == 48
    entry = header[header.index("// 48 (N5.5"):header.index("#define SRPSS_NATIVE_CORE_ABI")]
    for phrase in ("red_float", "no_float32_linear", "texture_jobs.builds", "Backward"):
        assert phrase in entry
    assert "// 49" not in header                                  # control: no later entry claims the bump


# ------------------------------------------------------------------------------------------------ the harness

def test_by_texel_places_every_pixel_at_the_texel_it_names_in_any_row_order():
    import numpy as np

    ft = _ft()
    size = 5
    values = np.arange(size * size, dtype=np.float32).reshape(size, size) + 0.25
    ty, tx = np.mgrid[0:size, 0:size]
    where = (1 + tx + ty * ft.WHERE_STRIDE).astype(np.float32)
    # Rows flipped and columns permuted as a backend's readback might hold them: placed back exactly.
    order = np.random.default_rng(3).permutation(size)
    grid, facts = ft.by_texel(where[::-1][:, order], values[::-1][:, order], size)
    assert facts == {"complete": True, "missing": 0, "repeated": 0, "stray": 0}
    assert ft.bits_equal(grid, values)
    # Negative controls: a texel drawn twice (another missing), a pixel no texel drew, a texel past the grid.
    twice = where.copy()
    twice[0, 0] = twice[0, 1]
    assert ft.by_texel(twice, values, size)[1]["complete"] is False
    blank = where.copy()
    blank[2, 2] = 0.0
    _, facts = ft.by_texel(blank, values, size)
    assert facts["missing"] == 1 and not facts["complete"]
    stray = where.copy()
    stray[4, 4] = 1 + size + 4 * ft.WHERE_STRIDE
    assert ft.by_texel(stray, values, size)[1]["stray"] == 1


@pytest.mark.parametrize("size", (2, 17, 257))
def test_the_exact_check_holds_for_the_core_upload_and_refuses_flipped_rows_and_half_floats(size):
    ft = _ft()
    record = ft.canonical(size)
    for fmt in ft.FORMATS:
        want = ft.expected(record, fmt)
        pixels, stored = ft.core_pixels(record, fmt)
        assert stored == fmt and ft.bits_equal(_decode(pixels, stored, size), want)
    want = ft.expected(record, "rgba32f")
    flipped, stored = ft.core_pixels(record, "rgba32f", flip=True)
    half, half_stored = ft.core_pixels(record, "rgba32f", half=True)
    assert half_stored == "rgba16f"
    if size > 2:
        assert not ft.bits_equal(_decode(flipped, stored, size), want)
    assert not ft.bits_equal(_decode(half, half_stored, size), want)


def test_the_canonical_field_is_python_s_bytes_with_water_and_no_denormals():
    import numpy as np

    ft = _ft()
    record = ft.canonical(257)
    heights = np.asarray(record["heights"], np.float32)
    assert (heights == 0).any() and (heights > 0).any()
    assert not ((heights > 0) & (heights < np.float32(2.0 ** -126))).any()
    # The bytes are the product's own packing (HeightfieldTexture's upload), RG for two components, R for one.
    assert len(ft.python_bytes(record, "rgba32f")) == 257 * 257 * 8
    assert len(ft.python_bytes(record, "r32f")) == 257 * 257 * 4
    # Control: the basin is not symmetric top to bottom, so the flipped-row control can fail the exact check.
    grid = heights.reshape(257, 257)
    assert not np.array_equal(grid, grid[::-1])


def test_the_byte_counts_at_257_are_the_field_and_the_overlay():
    ft = _ft()
    assert ft.texture_bytes(257, "rgba32f") == 1_056_784
    assert ft.texture_bytes(257, "r32f") == 264_196
    record = ft.canonical(257)
    assert len(ft.core_pixels(record, "rgba32f")[0]) == ft.texture_bytes(257, "rgba32f")
    assert len(ft.core_pixels(record, "r32f")[0]) == ft.texture_bytes(257, "r32f")
    # Control: the half-float control is half the RGBA32F bytes (a different texture, counted by its own size).
    assert len(ft.core_pixels(record, "rgba32f", half=True)[0]) == ft.texture_bytes(257, "rgba16f") == 528_392


def test_the_classification_and_the_ulp_bound():
    import numpy as np

    ft = _ft()
    size = 17
    height = np.array([0.0, 0.0, 1e-7, 0.5], np.float32)
    bank = np.array([1.0 / 16, 1.0 / 16 - 1e-4, 1.0, 1.0], np.float32)
    got = ft.classify(height, bank, size)
    assert got["water"].tolist() == [True, True, False, False]
    assert got["curved"].tolist() == [True, False, False, False]
    a = np.array([0.5, 1e-30, 0.25], np.float32)
    near = np.nextafter(a, np.float32(1.0)).astype(np.float32)
    assert ft.within_bound(a, near)
    assert ft.within_bound(np.float32([1e-30]), np.float32([3e-30]))            # tiny: the absolute floor
    # Negative controls: a NaN, a value 1/256 away (an 8-bit weight's step) and a shape change never pass.
    assert not ft.within_bound(np.float32([0.5]), np.float32([np.nan]))
    assert not ft.within_bound(np.float32([0.5]), np.float32([0.5 + 1.0 / 256]))
    assert not ft.within_bound(np.float32([0.5, 0.5]), np.float32([0.5]))
    same = {"height": np.float32([[0.0, 0.3]]), "bank": np.float32([[0.5, 0.0]])}
    assert ft.compare_filter(same, same, size)["pass"]
    moved = {"height": np.float32([[1e-6, 0.3]]), "bank": np.float32([[0.5, 0.0]])}
    result = ft.compare_filter(same, moved, size)
    assert not result["pass"] and result["facts"]["water"] == 1


def test_the_cpu_bilinear_fact_matches_the_product_sampler():
    import numpy as np
    from rendering.gl_programs.heightfield import sample_heightfield

    ft = _ft()
    size = 17
    record = ft.canonical(size)
    cpu = ft.cpu_bilinear(ft.expected(record, "r32f")[..., 0], size)
    u, v = ft.lattice_uv(size)
    for y, x in ((0, 0), (100, 37), (255, 255), (128, 200)):
        assert cpu[y, x] == pytest.approx(sample_heightfield(record, float(u[y, x]), float(v[y, x])), abs=1e-6)
    # Control: the lattice falls almost everywhere between the grid's texel centres (the filter is exercised there).
    for side in (17, 257):
        u, _v = ft.lattice_uv(side)
        texel = u[0, :] * (side - 1)
        assert np.mean(~np.isclose(texel, np.round(texel), atol=1e-3)) > 0.9


def test_the_round_is_wired_into_the_mesh_buffer_harness_with_its_reference_child():
    import mesh_buffer_check

    ft = _ft()
    assert "float_textures" in mesh_buffer_check.OPTIONAL_ROUNDS
    assert "float_textures" in mesh_buffer_check.REFERENCE_ROUNDS and "parity" in mesh_buffer_check.REFERENCE_ROUNDS
    text = (HARNESS / "mesh_buffer_check.py").read_text(encoding="utf-8")
    assert "float_texture_check.round_float_textures(" in text
    assert "float_texture_check.round_reference(out)" in text
    assert "float_texture_check.cross_compare(out)" in text
    assert ft.MODE_CODE not in {250} | set(__import__("mesh_buffers").MODE_CODES.values())
    # Control: the round's shaders read the product's heightfield text (never a copy of its own).
    from rendering.gl_programs.heightfield_glsl import HEIGHTFIELD_GLSL

    texts = ft.shader_texts()
    assert all(HEIGHTFIELD_GLSL in texts[name] for name in ("float_fetch.frag", "float_vertex.vert",
                                                            "float_filter.frag"))
    assert "#define OVERLAY" in texts["float_fetch_overlay.frag"] and "#define OVERLAY" not in texts["float_fetch.frag"]


def test_the_round_s_shaders_bake_for_every_shipped_target(tmp_path):
    ft = _ft()
    packs = ft.bake(tmp_path)
    assert set(packs) == set(ft.shader_texts()) and all(len(data) > 0 for data in packs.values())
