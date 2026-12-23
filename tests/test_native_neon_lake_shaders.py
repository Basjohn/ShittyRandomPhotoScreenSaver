"""N5.5: Neon Lake's native packs are the Python renderer's texts, each program's members named for it, the flipped
members each pass's constants, the outputs the scene target's attachments (``rendering/native/shockwave_grid_shaders.py``,
``tools/neon_native_shaders.py``).

Each check has its control: the Python text as it is (shared member names, block flips, point sprites, every output
declared) fails it, or the check's own finder is shown to find what it refuses.
"""
from __future__ import annotations

import itertools
import re

import pytest


def _defines(text: str) -> dict[str, str]:
    """The renamed members (``#define``) and the pass constants (``const int``, uniform control flow for R-210)."""
    return dict(re.findall(r"^#define (\w+) (\w+)$", text, re.M) + re.findall(r"^const int (\w+) = (\w+);$", text, re.M))


def _stages():
    """(program, variant, grown, emission, vertex source name, fragment source name) of every scene pass pack pair."""
    from rendering.native.shockwave_grid_shaders import PASSES, SURFACES, fragment_pack_name, vertex_pack_name

    for program, variants in PASSES.items():
        for variant in variants:
            for grown in (True, False):
                for emission in (False, True):
                    surface = (program, variant) == ("basin", "surface")
                    for rained, still in SURFACES if surface else ((False, False), (False, True)) if program == "basin" else SURFACES[:1]:
                        yield (program, variant, grown, emission, vertex_pack_name(program, variant, grown=grown, still=still),
                               fragment_pack_name(program, variant, grown=grown, emission=emission, rained=rained, still=still and surface))


def test_every_pass_names_each_block_member_for_its_program_and_holds_its_flips_as_constants():
    from rendering.native.shockwave_grid_shaders import PASSES, shader_files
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
            if name == fragment or program != "sky":
                assert constants == PASSES[program][variant], name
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


def test_a_still_build_reads_neither_water_swell_nor_an_eclipses_rays():
    from rendering.native.shockwave_grid_shaders import PASSES, SURFACES, fragment_pack_name, shader_files, vertex_pack_name

    files = shader_files()
    read = re.compile(r"\b(uSwell|uRayFan)\b")

    def worked(text):
        return re.sub(r"uniform\s+NeonBasin\s*\{[^{}]*\}|^#define .*$", "", text, flags=re.M)

    for grown, emission, (rained, still) in itertools.product((True, False), (False, True), SURFACES):
        text = files[fragment_pack_name("basin", "surface", grown=grown, emission=emission, rained=rained, still=still)]
        assert bool(read.search(worked(text))) != still, (grown, emission, rained, still)
    for grown, variant, still in itertools.product((True, False), PASSES["basin"], (False, True)):
        text = files[vertex_pack_name("basin", variant, grown=grown, still=still)]
        assert bool(read.search(worked(text))) != still, (grown, variant, still)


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


def test_the_depth_prepass_lies_behind_the_surface_and_before_its_marks():
    """The surface is drawn where its depth is no farther than the prepass's, and a driver may work one sum out two ways
    in two passes: the prepass stands back by more than that differs (holes all over the land, 21 Dec), and by far less
    than the marks and the skyline are moved."""
    from rendering.native.shockwave_grid_shaders import PREPASS_BEHIND, SKYLINE_DEPTH_BIAS, shader_files

    files, push = shader_files(), f"clip.z += {PREPASS_BEHIND}*clip.w;"
    for build in ("", "_ungrown"):
        assert files[f"neon_basin_prepass{build}.vert"].count(push) == 1
        assert all(push not in files[f"neon_basin_{other}{build}.vert"]
                   for other in ("surface", "marks", "mirror_lines", "mirror_marks"))
    # In 0..1 depth it is half of that: some tens of a float's own steps near 1, where most of the land lies.
    assert 16 * 2.0 ** -24 < float(PREPASS_BEHIND) / 2.0 < float(SKYLINE_DEPTH_BIAS) / 10.0


def test_every_ground_pass_leaves_the_land_out_of_view_unworked():
    """Each corner of the ground asks whether it could be seen before it works the land out (a third of the ground's own
    cost, 21 Dec); the mirrored passes ask it of the mirrored land."""
    from rendering.native.shockwave_grid_shaders import shader_files

    grounds = {name: text for name, text in shader_files().items()
               if name.endswith(".vert") and name.startswith(("neon_basin_", "neon_skyline"))}
    assert set(grounds) == {vertex for program, *_, vertex, _ in _stages() if program in ("basin", "skyline")}
    for name, text in grounds.items():
        main = text[text.index("void neonMain() {"):]
        asked, worked = main.index("basinUnseen(aUv,"), main.index("basinBase(aUv)" if "skyline" in name
                                                                    else "basinSurface(aUv,")
        assert asked < main.index("return;") < worked, name


def test_no_cell_of_the_ground_is_wider_than_the_view_check_allows():
    """A corner is left out only when no triangle that has it can be seen, so the check must know the widest cell."""
    from rendering.gl_programs.neon_lake_basin_mesh import NO_EXTENT, basin_lattice
    from rendering.gl_programs.neon_lake_basin_program import UNSEEN_CELL
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_TIERS
    from rendering.gl_programs.shockwave_grid_program import shockwave_grid_cells

    def widest(cells, extent) -> float:
        """The widest cell against what the check allows at either of its ends (1: just as wide)."""
        left, right, front, back = extent
        worst = 0.0
        for axis, low, high in zip(basin_lattice(cells, extent), (-left, -front), (1.0 + right, 1.0 + back)):
            for a, b in zip(axis, axis[1:]):
                for at in (a, b):
                    outside = max(low - at, at - high, 0.0)
                    worst = max(worst, (b - a) / (UNSEEN_CELL[0] + UNSEEN_CELL[1] * outside))
        return worst

    tiers = [detail.grid_cells for detail in SCENE3D_DETAIL_TIERS.values()]
    assert tiers
    for grid in tiers:
        for extent in (NO_EXTENT, (0.375, 0.375, 0.75, 0.0), (0.5, 1.0, 1.5, 0.5)):
            assert widest(shockwave_grid_cells(grid), extent) <= 1.0, (grid, extent)
    assert widest((8, 8), NO_EXTENT) > 1.0                             # control: a lattice too coarse for it is seen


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


def test_the_fine_gather_fills_one_step_of_the_wide_one_exactly():
    from rendering.gl_programs.scene3d_shafts import SHAFT_NEAREST, SHAFT_TAPS, fine_reach
    from rendering.native.shockwave_grid_shaders import rays_pack_name, shader_files

    files = shader_files()
    fine, wide = files[rays_pack_name("rays_fine")], files[rays_pack_name("rays_wide")]
    assert f"1.0 / {SHAFT_TAPS * SHAFT_TAPS}.0)" in fine and f"1.0 / {SHAFT_TAPS}.0)" in wide
    # Each tap's place, as a share of the way still left to the light: the two passes together step evenly, with no gap
    # and no overlap, whatever the reach (taps evenly apart left gaps near the light: rings, and bars across the rays).
    for reach in (0.2, 0.65, 1.0):
        nearer = max(1.0 - reach, SHAFT_NEAREST) ** (1.0 / SHAFT_TAPS)
        finer = (1.0 - fine_reach(reach)) ** (1.0 / SHAFT_TAPS)
        places = [nearer ** i * finer ** j for i in range(SHAFT_TAPS) for j in range(SHAFT_TAPS)]
        ratios = [b / a for a, b in zip(places, places[1:])]
        assert max(ratios) - min(ratios) < 1e-9


def test_a_dark_moons_rays_start_behind_it_and_none_falls_on_it():
    from rendering.native.shockwave_grid_shaders import rays_pack_name, shader_files

    files = shader_files()
    assert "max(texture(uSource, vUv).r, -1.0 - texture(uSource, vUv).r)" in files[rays_pack_name("rays_down")]
    assert "uStanding" in files[rays_pack_name("rays_fine")] and "uStanding" not in files[rays_pack_name("rays_wide")]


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
    changed = files[name].replace("FragColor = vec4(sum / all,", "FragColor = vec4(sum / (all + 1.0),")
    assert changed != files[name]
    monkeypatch.setattr(shockwave_grid_shaders, "shader_files", lambda: {**files, name: changed})
    assert statuses(bake=False, only=(name,)) == [(name, False, "stale")]
