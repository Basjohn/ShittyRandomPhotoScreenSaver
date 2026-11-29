"""N5.5 Neon Lake's C++ boxes (ABI 48), GPU-free (Current_Plan.md N5.5; ``native/core/src/abi.h`` 48).

Box 1, the 32-bit float item texture: the face's ``r32f`` call, the core's sources (the R32F flag, the fail-closed linear
gate for 32-bit float item textures, the builds counter), and the proof harness's pure judgement
(``native/core/python/float_texture_check.py``): texels placed by the texel each pixel names, the exact check refusing
flipped rows and half floats, the byte counts, the classification and the ulp bound. Each test holds its negative
control. The drawn proof is ``mesh_buffer_check.py --rounds float_textures`` (hidden hosts, both APIs, the Python
reference child).

Box 2, the composite with light shafts: the two core shaders are ``composite_overlay_glow.frag`` line for line but
the shafts' lines, their term is Python's ``_with_shafts`` term at the glow's uv and sits where Python's does; the
core's parse, warm-up and description; the face's ``CompositeStep``; the block's mode members; the harness
(``native/core/python/shafts_composite_check.py``): its controls anchored once in the core's text, its programs and
its wiring. The drawn proofs are its emulation (the reference child: the core's text run on Python's inputs, before
any build) and ``post_stage_check.py --rounds shafts`` (hidden hosts, both APIs).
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


def test_the_abi_48_entry_is_in_the_header_and_the_loader_speaks_its_successors():
    header = _source("abi.h")
    defined = int(re.search(r"^#define SRPSS_NATIVE_CORE_ABI (\d+)$", header, re.M).group(1))
    assert defined >= 48 and defined == loader.EXPECTED_ABI
    entry = header[header.index("// 48 (N5.5"):]
    entry = entry[:entry.index("\n// 49 (") if "\n// 49 (" in entry else entry.index("#define SRPSS_NATIVE_CORE_ABI")]
    for phrase in ("red_float", "no_float32_linear", "texture_jobs.builds", "Backward"):
        assert phrase in entry
    # Control: the 48 entry ends where the next begins (the 49 entry's words are not counted as the 48 entry's).
    assert "N5.3" not in entry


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
    assert ft.within_bound(a, near, bound=1)
    assert ft.within_bound(np.float32([1e-30]), np.float32([3e-30]), bound=1)   # tiny: the absolute floor
    # The measured bound (exact on this machine): one ulp already leaves it, the same bits stay inside.
    assert ft.within_bound(a, a.copy())
    assert ft.within_bound(a, near) == (ft.FILTER_ULP_BOUND >= 1)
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


# --------------------------------------------------------------------------- box 2: the composite with light shafts

SHADERS = ROOT / "native" / "core" / "shaders"
SHAFT_ADD = "glow += textureLod(uShafts, glowUv, 0.0).r * u_shaft_colour * scene.a;"
SHAFT_ALONE = "vec3 glow = textureLod(uShafts, glowUv, 0.0).r * u_shaft_colour * scene.a;"
GLOW_LINE = "vec3 glow = textureLod(uBloom, glowUv, 0.0).rgb * u_bloom_strength;"
DISCARD_LINE = "if (scene.a <= 0.0 && max(glow.r, max(glow.g, glow.b)) < 1.0 / 512.0) discard;"
DITHER_LINE = "if (max(glow.r, max(glow.g, glow.b)) >= SCENE_DITHER_FLOOR)"


def _shader(name: str) -> str:
    return (SHADERS / name).read_text(encoding="utf-8")


def _code(text: str) -> list[str]:
    """The shader's code lines, comments and blank lines left out."""
    lines = []
    for line in text.splitlines():
        code = line.split("//", 1)[0].strip()
        if code:
            lines.append(code)
    return lines


def _shafts_problems(glow: str, shafts: str, alone: str) -> list[str]:
    """What keeps the shafts shaders from being overlay_glow's code but for the shafts' lines (in their place)."""
    import difflib

    problems = []
    expected = {
        "with_glow": (shafts, set(), {"vec3 u_shaft_colour;", "layout(binding = 3) uniform sampler2D uShafts;",
                                       SHAFT_ADD}),
        "alone": (alone, {"float u_bloom_strength;", "layout(binding = 2) uniform sampler2D uBloom;", GLOW_LINE},
                  {"vec3 u_shaft_colour;", "layout(binding = 2) uniform sampler2D uShafts;", SHAFT_ALONE}),
    }
    base = _code(glow)
    for name, (text, removed, added) in expected.items():
        code = _code(text)
        diff = list(difflib.ndiff(base, code))
        got_removed = {d[2:] for d in diff if d.startswith("- ")}
        got_added = {d[2:] for d in diff if d.startswith("+ ")}
        if got_removed != removed or got_added != added:
            problems.append(f"{name}: removed {sorted(got_removed)}, added {sorted(got_added)}")
            continue
        term = SHAFT_ADD if name == "with_glow" else SHAFT_ALONE
        order = [code.index(line) for line in ((GLOW_LINE,) if name == "with_glow" else ()) + (term, DISCARD_LINE,
                                                                                               DITHER_LINE)]
        if order != sorted(order):
            problems.append(f"{name}: the shafts' term is not after the glow and before the discard and the dither")
        # The block's u_shaft_colour is its last member (after the core's u_scene_rows_up).
        block = text[text.index("uniform SceneComposite {"):text.index("};")]
        if _code(block)[-1] != "vec3 u_shaft_colour;":
            problems.append(f"{name}: u_shaft_colour is not the block's last member")
    return problems


def test_the_shafts_shaders_are_overlay_glow_but_for_the_shafts_lines_in_their_place():
    glow, shafts, alone = (_shader(n) for n in ("composite_overlay_glow.frag", "composite_overlay_shafts.frag",
                                                "composite_overlay_shafts_alone.frag"))
    assert _shafts_problems(glow, shafts, alone) == []
    # Controls: the term after the dither test; a texel line changed; the alone shader keeping the bloom strength.
    moved = shafts.replace(f"    {SHAFT_ADD}\n", "").replace(f"    {DITHER_LINE}\n",
                                                             f"    {SHAFT_ADD}\n    {DITHER_LINE}\n")
    assert moved != shafts and _shafts_problems(glow, moved, alone)
    texel = shafts.replace("/ vec2(allocation);", "/ vec2(content);")
    assert texel != shafts and _shafts_problems(glow, texel, alone)
    kept = alone.replace("    vec3 u_shaft_colour;", "    float u_bloom_strength;\n    vec3 u_shaft_colour;")
    assert kept != alone and _shafts_problems(glow, shafts, kept)


def _python_term() -> str:
    """Python's shafts term (target.py ``_with_shafts``) in the core's names: its uv the glow's, its colour the
    block's ``u_shaft_colour``, its read at level 0."""
    from rendering.quick.scene3d import target

    (line,) = [ln.strip() for ln in target._COMPOSITE_OVERLAY_SHAFTS_FRAGMENT.splitlines() if "uShafts," in ln]
    return (line.replace("texture(uShafts, (vec2(texel) + 0.5) * uBloomScale)", "textureLod(uShafts, glowUv, 0.0)")
            .replace("uShaftColour", "u_shaft_colour"))


def test_the_core_term_is_python_s_shafts_term_and_python_adds_it_where_the_core_does():
    from rendering.quick.scene3d import target

    assert _python_term() == SHAFT_ADD
    assert SHAFT_ALONE == SHAFT_ADD.replace("glow += ", "vec3 glow = ")
    # Python's order: the glow, the shafts, then the discard and the dither key (both read the summed glow).
    for fragment in (target._COMPOSITE_OVERLAY_SHAFTS_FRAGMENT, target._COMPOSITE_OVERLAY_SHAFTS_SAMPLES_FRAGMENT):
        at = fragment.index("uShafts, (vec2(texel)")
        assert fragment.index("uBloomStrength;") < at < fragment.index("discard", at) < fragment.index(
            "SCENE_DITHER_FLOOR) light +=", at)
    # Python binds the shafts in the glow's place at strength 0 where Glow is 0 (the shafts alone).
    end = target.SceneTarget.end.__code__
    assert "_composite_overlay_bloom" in end.co_names
    import inspect

    source = inspect.getsource(target.SceneTarget.end)
    assert "glow or shafts, bloom if emitting else 0.0" in source
    # Control: Python's term read at the content's uv, or another colour, is no longer the core's.
    assert _python_term().replace("glowUv", "contentUv") != SHAFT_ADD


def _parse_problems(cpp: str) -> list[str]:
    parse = cpp[cpp.index('const bool withShafts = o.contains(QStringLiteral("shafts"));'):]
    parse = parse[:parse.index("const char *blend =")]
    wanted = ("const bool glowNeeded = glowForm && !withShafts;",
              "(withShafts ? 1 : 0)",
              "(withGlow && !glowForm) || (glowNeeded && !withGlow)",
              "(withShafts && (form != CompositeForm::OverlayGlow || !shafts.isString()",
              "!targetTextureName(shaftTexture) || glowOf(shaftTexture)",
              "environmentOf(shaftTexture)",
              "pass.compositeShafts = withShafts;",
              "pass.compositeGlow = withGlow;",
              "coreFragment = withShafts ? compositeShaftsShader(withGlow) : compositeShader(form);",
              "if (withShafts) {")
    problems = [w for w in wanted if w not in parse]
    sampler = parse[parse.index("if (withShafts) {"):] if "if (withShafts) {" in parse else ""
    for item in ("QLatin1String(kShaftsSampler)", "shafts.toString()", '{ QStringLiteral("filter"), '
                 'QStringLiteral("linear") }', '{ QStringLiteral("wrap"), QStringLiteral("clamp") }',
                 '{ QStringLiteral("mips"), QStringLiteral("none") }'):
        if item not in sampler[:800]:
            problems.append(f"the shafts sampler lacks {item}")
    return problems


def test_the_core_parses_shafts_on_overlay_glow_alone_with_or_without_a_glow():
    cpp = _source("mode_content.cpp")
    assert _parse_problems(cpp) == []
    assert 'p.insert(QStringLiteral("shafts"), pass.compositeGlow ? QStringLiteral("with_glow")' in cpp
    stages_h, stages_cpp, warm = _source("post_stages.h"), _source("post_stages.cpp"), _source("gl_warm.cpp")
    assert "QShader compositeShaftsShader(bool withGlow);" in stages_h
    assert 'constexpr char kShaftsSampler[] = "uShafts";' in stages_h
    assert "return withGlow ? shaderFrom(composite_overlay_shafts_frag_qsb" in stages_cpp
    assert ": shaderFrom(composite_overlay_shafts_alone_frag_qsb" in stages_cpp
    for name in ("composite_overlay_shafts_frag", "composite_overlay_shafts_alone_frag"):
        assert f"SRPSS_WARM_ON(mode_up_vert, {name})" in warm, name
    abi = _source("abi.h")
    assert 'an overlay_glow composite step takes an optional "shafts"' in abi
    # Controls: the glow still required beside the shafts; the shafts admitted on another form; the sampler nearest.
    assert _parse_problems(cpp.replace("const bool glowNeeded = glowForm && !withShafts;",
                                       "const bool glowNeeded = glowForm;"))
    assert _parse_problems(cpp.replace("(withShafts && (form != CompositeForm::OverlayGlow || ",
                                       "(withShafts && ("))
    start = cpp.index("QLatin1String(kShaftsSampler)")
    nearest = cpp[:start] + cpp[start:].replace('QStringLiteral("linear")', 'QStringLiteral("nearest")', 1)
    assert _parse_problems(nearest)


def test_the_face_declares_shafts_on_overlay_glow_only():
    from rendering.native.mode import CompositeStep

    alone = CompositeStep("show", "overlay_glow", "scene.colour", shafts="rays.light")
    both = CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow", shafts="rays.light")
    assert alone.declaration() == {"name": "show", "composite": "overlay_glow", "scene": "scene.colour",
                                   "shafts": "rays.light"}
    assert both.declaration()["shafts"] == "rays.light" and both.declaration()["glow"] == "bloom.glow"
    assert "shafts" not in CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow").declaration()
    for bad in (dict(form="overlay", shafts="rays.light"), dict(form="opaque_glow", glow="bloom.glow",
                                                                shafts="rays.light"),
                dict(form="overlay_glow", shafts="rays"), dict(form="overlay_glow", shafts="a.b.c"),
                dict(form="overlay_glow"), dict(form="overlay", glow="bloom.glow")):
        with pytest.raises(ValueError):
            CompositeStep("show", scene="scene.colour", **bad)


def _core_members() -> set[str]:
    table = _source("mode_content.cpp")
    table = table[table.index("const ModeCoreMember kModeCoreMembers[] = {"):]
    table = table[:table.index("\n};")]
    return set(re.findall(r'\{ "(\w+)", \d+, (?:true|false),', table))


def _mode_members(shader: str) -> set[str]:
    import shafts_composite_check as sc

    return {name for _kind, name in sc.block_members(_shader(shader), "SceneComposite")} - _core_members()


def test_the_block_s_mode_members_are_the_ones_the_harness_settings_name():
    import post_stages
    from rendering.native.mode import CompositeStep

    assert {"u_target_px", "u_fade", "u_scene_item", "u_scene_rows_up"} <= _core_members()
    assert _mode_members("composite_overlay_shafts.frag") == {"u_bloom_strength", "u_hdr_exposure", "u_shaft_colour"}
    assert _mode_members("composite_overlay_shafts_alone.frag") == {"u_hdr_exposure", "u_shaft_colour"}
    values = {"u_bloom_strength": 0.8, "u_hdr_exposure": 0.0, "u_shaft_colour": [1.0, 0.9, 0.7], "u_other": 1.0}
    for shader, glow in (("composite_overlay_shafts.frag", "bloom.glow"), ("composite_overlay_shafts_alone.frag", None)):
        step = CompositeStep("show", "overlay_glow", "scene.colour", glow=glow, shafts="rays.light")
        assert set(post_stages.values_for([step], values)) == _mode_members(shader), shader
    # Control: without the shafts the step names no shaft colour (overlay_glow's own members).
    plain = CompositeStep("show", "overlay_glow", "scene.colour", glow="bloom.glow")
    assert set(post_stages.values_for([plain], values)) == {"u_bloom_strength", "u_hdr_exposure"}


def test_the_harness_controls_are_anchored_once_in_the_core_text_and_change_it():
    import shafts_composite_check as sc

    for control, forms, mutate in sc.CONTROLS:
        for form in forms:
            text = sc.core_text(sc.CORE_SHADERS[form])
            assert mutate(text) != text, (control, form)
    # The rays-off program draws overlay_glow (no control applies to it); a missing anchor is refused, not ignored.
    assert sc.CORE_SHADERS["rays_off"] == "composite_overlay_glow.frag"
    with pytest.raises(ValueError):
        sc._no_coverage(sc.core_text("composite_overlay_glow.frag"))


def test_the_harness_std140_packing_matches_the_block_layout():
    import struct

    import shafts_composite_check as sc

    text = sc.core_text("composite_overlay_shafts.frag")
    data = sc.pack_block(text, "SceneComposite", {"u_target_px": [640.0, 384.0], "u_fade": 1.0,
                                                  "u_bloom_strength": 0.5, "u_shaft_colour": [0.1, 0.2, 0.3],
                                                  "u_scene_rows_up": 1.0})
    # vec2 0, float 8, float 12, float 16, vec4 32, vec3 48, vec3 64, float 76, vec3 80: 96 bytes.
    assert len(data) == 96
    assert struct.unpack_from("<2f", data, 0) == (640.0, 384.0)
    assert struct.unpack_from("<f", data, 8) == (1.0,) and struct.unpack_from("<f", data, 12) == (0.5,)
    assert struct.unpack_from("<f", data, 76) == (1.0,)
    assert struct.unpack_from("<3f", data, 80) == pytest.approx((0.1, 0.2, 0.3))
    # Control: a vec3 aligned to 4 bytes (not 16) would move the rows-up flag off its offset.
    loose = dict(sc._STD140)
    sc._STD140["vec3"] = (12, 4, 3)
    try:
        assert struct.unpack_from("<f", sc.pack_block(text, "SceneComposite", {"u_scene_rows_up": 1.0}), 76) != (1.0,)
    finally:
        sc._STD140.update(loose)


def test_the_native_judgement_reads_python_s_alpha_and_the_colour_channels():
    import numpy as np

    import shafts_composite_check as sc

    python = np.zeros((8, 8, 4), np.uint8)
    python[:, :4] = (60, 40, 20, 255)                     # opaque content
    python[:, 4:6] = (30, 20, 10, 127)                    # translucent band
    native = python.copy()
    native[..., 3] = 255                                  # the hidden host's opaque surface
    entry = lambda a: {"array": a}                        # noqa: E731
    assert sc.judge(entry(native), entry(python), python=entry(python))["pass"]
    # Control: the four channels against Python's alpha (the first built run's false failure) never pass.
    assert not sc.judge(entry(native), entry(python))["pass"]
    # One level inside the band is the explained class; one opaque pixel one level off is scatter only.
    band, opaque = native.copy(), native.copy()
    band[0, 4, 1] += 1
    opaque[0, 0, 1] += 1
    assert sc.judge(entry(band), entry(python), python=entry(python))["pass"]
    assert not sc.judge(entry(opaque), entry(python), python=entry(python), scatter=sc.FRAME_RULE_SCATTER["a"])["pass"]
    assert sc.judge(entry(opaque), entry(native), python=entry(python), scatter=sc.FRAME_RULE_SCATTER["b"])["pass"]


def test_the_harness_programs_declare_every_case(tmp_path):
    import shafts_composite_check as sc

    packs = {name: b"pack" for name in sc.texts()}
    names = set()
    for case in sc.CASES:
        passes, targets, values = sc.program(case, packs)
        names.add(case.name)
        show = passes[-1].declaration()
        assert show.get("shafts") == ("rays.light" if case.rays else None), case.name
        assert ("glow" in show) == case.bloom, case.name
        rays = [t for t in targets if t.name == "rays"]
        assert bool(rays) == case.rays
        if rays:
            assert rays[0].allocation == "exact" and rays[0].colour[0].format == "r16f"
            assert rays[0].size == tuple(n // 2 for n in sc.allocation(case.card))
        assert ("u_shaft_colour" in values) == case.rays and ("u_bloom_strength" in values) == case.bloom
    assert len(names) == len(sc.CASES)
    assert {c.samples for c in sc.CASES} == {1, 2, 4} and any(c.card != sc.CARD for c in sc.CASES)


def test_the_shafts_round_is_wired_with_its_reference_child():
    import post_stage_check

    assert "shafts" in post_stage_check.ALONE_ROUNDS and "shafts" in post_stage_check.REFERENCE_ROUNDS
    text = (HARNESS / "post_stage_check.py").read_text(encoding="utf-8")
    for call in ("sc.round_native(core, engine, app, args.api, packs, out)", "sc.round_reference(out)",
                 "sc.cross_compare(out, args.apis)", "packs.update(sc.bake(Path(scratch)))",
                 '("reference", "shafts_reference", *PYTHON_ROUNDS)'):
        assert call in text, call


def test_the_shafts_harness_and_core_shaders_bake_for_every_shipped_target(tmp_path):
    import probe_rings
    import shafts_composite_check as sc

    packs = sc.bake(tmp_path)
    assert set(packs) == set(sc.texts()) and all(len(data) > 0 for data in packs.values())
    for name in ("composite_overlay_shafts.frag", "composite_overlay_shafts_alone.frag"):
        assert len(probe_rings.bake(_shader(name), name, tmp_path)) > 0, name
