"""N5.5: Neon Lake's native packs are the Python renderer's texts, each program's members named for it, the flipped
members each pass's constants, the outputs the scene target's attachments (``rendering/native/shockwave_grid_shaders.py``,
``tools/neon_native_shaders.py``).

Each check has its control: the Python text as it is (shared member names, block flips, point sprites, every output
declared) fails it, or the check's own finder is shown to find what it refuses.
"""
from __future__ import annotations

import re

import pytest


def _defines(text: str) -> dict[str, str]:
    """The renamed members (``#define``) and the pass constants (``const int``, uniform control flow for R-210)."""
    return dict(re.findall(r"^#define (\w+) (\w+)$", text, re.M) + re.findall(r"^const int (\w+) = (\w+);$", text, re.M))


def _stages():
    """(program, variant, grown, emission, vertex source name, fragment source name) of every scene pass pack pair."""
    from rendering.native.shockwave_grid_shaders import PASSES, fragment_pack_name, vertex_pack_name

    for program, variants in PASSES.items():
        for variant in variants:
            for grown in (True, False):
                for emission in (False, True):
                    yield (program, variant, grown, emission, vertex_pack_name(program, variant, grown=grown),
                           fragment_pack_name(program, variant, grown=grown, emission=emission))


def test_every_pass_names_each_block_member_for_its_program_and_holds_its_flips_as_constants():
    from rendering.native.shockwave_grid_shaders import PASSES, SHARED_VERTEX, shader_files
    from rendering.native.shockwave_grid_values import VARIANT_MEMBERS, block_members, member_name

    files = shader_files()
    flip = re.compile(r"^\s*int\s+(?:uPass|uMarks|uDepthOnly|uSkyPass)\s*;", re.M)
    for program, variant, _grown, _emission, vertex, fragment in _stages():
        for name in (vertex, fragment):
            defined = _defines(files[name])
            renamed = {k: v for k, v in defined.items() if k in block_members(program)}
            assert renamed == {m: member_name(program, m) for m in block_members(program)}, name
            assert not flip.search(files[name]), name
            constants = {k: int(v) for k, v in defined.items() if k in VARIANT_MEMBERS}
            # A pass drawn with another's vertex stage (the prepass with the surface's) holds that pass's constants.
            owner = variant if name == fragment else SHARED_VERTEX.get((program, variant), variant)
            if name == fragment or program != "sky":
                assert constants == PASSES[program][owner], name
    # Controls: without the prefixes two programs would share a name the core fills from one source, and the Python
    # text keeps its flips in the block.
    assert member_name("basin", "uEye") != member_name("skyline", "uEye")
    from rendering.gl_programs.neon_lake_basin_program import neon_program

    assert flip.search(neon_program("basin", True)[2])
    from rendering.native.shockwave_grid_shaders import _constants

    with pytest.raises(ValueError):
        _constants(neon_program("basin", True)[2], {"uEye": 1})       # only the flipped members are constants


_OUTPUT = re.compile(r"^layout\(location=(\d+)\) out vec4 (\w+);", re.M)


def _outputs(text: str) -> dict[str, int]:
    return {name: int(location) for location, name in _OUTPUT.findall(text)}


def test_every_fragment_writes_its_targets_attachments_at_their_locations():
    from rendering.native.shockwave_grid_shaders import shader_files

    files = shader_files()
    for program, variant, _grown, emission, _vertex, fragment in _stages():
        if variant == "shaft_source":
            expected = {"ShaftSource": 2 if emission else 1}
        else:
            expected = {"FragColor": 0, **({"Emission": 1} if emission else {})}
        assert _outputs(files[fragment]) == expected, fragment
    # Control: the Python sky text declares every output, the shafts' at 2 even without the emission.
    from rendering.gl_programs.neon_lake_basin_program import neon_program

    assert _outputs(neon_program("sky", True)[2]) == {"FragColor": 0, "Emission": 1, "ShaftSource": 2}


def test_the_marks_are_instanced_quads_and_no_stage_sizes_a_point():
    from rendering.native.shockwave_grid_shaders import MARKS, shader_files

    files = shader_files()
    for program, variant, _grown, _emission, vertex, fragment in _stages():
        assert "gl_PointSize" not in files[vertex] and "gl_PointCoord" not in files[fragment], fragment
        marks = program == "basin" and variant in MARKS
        assert ("srpssSpriteClip(clip, aCorner" in files[vertex]) == marks, vertex
        assert ("vCorner" in files[fragment]) == marks, fragment
    # Control: the Python basin text draws OpenGL points.
    from rendering.gl_programs.neon_lake_basin_program import neon_program

    _key, python_vertex, python_fragment = neon_program("basin", True)
    assert "gl_PointSize" in python_vertex and "gl_PointCoord" in python_fragment


def test_the_skylines_lifted_copy_is_pushed_back_by_the_named_bias_after_the_texts_own_push():
    """The named fidelity gain (``SKYLINE_DEPTH_BIAS``): every skyline vertex stage adds the swept bias to its clip
    depth once, after the Python text's own push and right before the position is written; nothing else moves."""
    from rendering.gl_programs.neon_lake_basin_program import neon_program
    from rendering.native.shockwave_grid_shaders import SKYLINE_DEPTH_BIAS, shader_files

    assert float(SKYLINE_DEPTH_BIAS) == 5e-5
    push = "    clip.z=max(max(clip.z+0.0012*clip.w,farther),behind);\n"
    biased = f"    clip.z+={SKYLINE_DEPTH_BIAS}*clip.w;\n    gl_Position=neonGlForm(clip);\n"
    files = shader_files()
    skylines = [name for name in files if name.startswith("neon_skyline") and name.endswith(".vert")]
    assert len(skylines) == 2, skylines
    for name in skylines:
        text = files[name]
        assert text.count(biased) == 1 and text.count("clip.z+=") == 1, name
        assert text.index(push) < text.index(biased), name
    for name in files:
        if name.endswith(".vert") and name not in skylines:
            assert SKYLINE_DEPTH_BIAS not in files[name], name
    # Control: the Python text's skyline holds the push and no bias.
    _key, python_vertex, _fragment = neon_program("skyline", True)
    assert push in python_vertex and "clip.z+=" not in python_vertex


def test_the_fine_gather_takes_a_sixteenth_of_the_reach_and_the_wide_one_all_of_it():
    from rendering.native.shockwave_grid_shaders import rays_pack_name, shader_files
    from rendering.quick.scene3d.shafts import SHAFT_TAPS

    files = shader_files()
    fine, wide = files[rays_pack_name("rays_fine")], files[rays_pack_name("rays_wide")]
    assert f"vec2 way = (uLight - vUv) * (uReach / {SHAFT_TAPS}.0);" in fine
    assert "vec2 way = (uLight - vUv) * uReach;" in wide
    # Control: the Python gather takes the reach as its block holds it (Python sets a sixteenth of it per draw).
    from rendering.quick.scene3d.shafts import _GATHER_FRAGMENT

    assert f"(uReach / {SHAFT_TAPS}.0)" not in _GATHER_FRAGMENT


_GL_UNIFORM = re.compile(r"^uniform\s+(\w+)\s+(\w+)\s*;", re.M)
_GL_BUFFER = re.compile(r"\bbuffer\s+(\w+)\s*\{[^{}]*\}\s*(\w+)\s*;")


def _gl_globals(pack: bytes) -> dict[str, str]:
    """Each OpenGL translation's global uniform and storage instance names and their types (every GLSL version)."""
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    shader = QShader.fromSerialized(QByteArray(pack))
    names: dict[str, str] = {}
    for key in shader.availableShaders():
        if key.source() == QShader.Source.GlslShader:
            text = bytes(shader.shader(key).shader()).decode()
            for kind, name in (*_GL_UNIFORM.findall(text), *_GL_BUFFER.findall(text)):
                names[f"{key.sourceVersion().version()}:{name}"] = kind
    return names


def _clashes(vertex: bytes, fragment: bytes) -> list[str]:
    """The names both stages' OpenGL texts declare with different types (OpenGL refuses to link them)."""
    a, b = _gl_globals(vertex), _gl_globals(fragment)
    return sorted(f"{name}: {a[name]} / {b[name]}" for name in set(a) & set(b) if a[name] != b[name])


def test_no_pass_declares_one_opengl_uniform_name_with_two_types():
    # OpenGL links the stages' uniforms by name (R-255: Extruded Bubble's trails could not be linked).
    pytest.importorskip("PySide6")
    from rendering.native.shockwave_grid_shaders import RAYS, pack, rays_pack_name

    pairs = [(vertex, fragment) for *_rest, vertex, fragment in _stages()]
    pairs += [("neon_rays.vert", rays_pack_name(name)) for name in RAYS]
    found = {fragment: c for vertex, fragment in pairs if (c := _clashes(pack(vertex), pack(fragment)))}
    assert not found
    # Control: a vertex block and a fragment block of different types under one name is a clash.
    assert _GL_UNIFORM.findall("uniform NeonBasin _449;\n") == [("NeonBasin", "_449")]


def test_every_anonymous_block_is_named():
    from rendering.native.shockwave_grid_shaders import _instanced, shader_files

    anonymous = re.compile(r"(?:uniform|buffer)\s+\w+\s*\{[^{}]*\}\s*;")
    files = shader_files()
    assert not [name for name, text in files.items() if anonymous.search(text)]
    # Control: the Python text's blocks are anonymous, and the composer's step is what names them.
    from rendering.gl_programs.neon_lake_basin_program import neon_program

    python = neon_program("basin", True)[2]
    assert anonymous.search(python) and not anonymous.search(_instanced(python, "basin"))


def test_the_committed_packs_are_what_the_texts_bake_to(monkeypatch):
    pytest.importorskip("PySide6")
    from rendering.native import shockwave_grid_shaders
    from rendering.native.shockwave_grid_shaders import rays_pack_name
    from tools.neon_native_shaders import statuses

    found = statuses(bake=False)
    assert found and all(current for _name, current, _reason in found), [f for f in found if not f[1]]
    # Control: a text whose arithmetic changed after its bake is a stale pack.
    files = shockwave_grid_shaders.shader_files()
    name = rays_pack_name("rays_wide")
    changed = files[name].replace("FragColor = vec4(sum / 16.0,", "FragColor = vec4(sum / 15.0,")
    assert changed != files[name]
    monkeypatch.setattr(shockwave_grid_shaders, "shader_files", lambda: {**files, name: changed})
    assert statuses(bake=False, only=(name,)) == [(name, False, "stale")]
