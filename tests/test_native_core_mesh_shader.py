"""Mesh shaders in the native core (N6.7, Docs/Tasks/Design/N6_7_Mesh.md; ABI 86, 95): what a pass may declare, and that
every mesh stage the product ships is what its source bakes to. The pictures (every form, limits and refusals) are
``native/core/python/mesh_shader_check.py``'s, on a GPU."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from rendering.native.mode import MeshShader, PassGeometry
from tools import mesh_shader_bake, regen_qrc


def test_a_mesh_shader_is_a_stage_and_three_counts_in_a_plain_draws_place():
    shader = MeshShader(b"mesh", ("groups", 1, 1), b"task")
    assert shader.declaration() == {"groups": ["groups", 1, 1], "task": True} and shader.packs() == [b"mesh", b"task"]
    assert "task" not in MeshShader(b"mesh", (1, 1, 1)).declaration()
    for wrong in ((b"", (1, 1, 1)), (b"mesh", (1, 1))):
        with pytest.raises(ValueError):
            MeshShader(*wrong)
    PassGeometry(b"vertex", vertices=3, mesh_shader=shader)
    for replaced in ({"indirect": "list", "draw_count": 1}, {"batches": "pairs", "batch_count": "n"}, {"front_face": "side"}):
        with pytest.raises(ValueError):
            PassGeometry(b"vertex", vertices=3, mesh_shader=shader, **replaced)


def test_a_mesh_shader_may_stand_alone_with_no_vertex_pack():
    shader = MeshShader(b"mesh", ("groups", 1, 1), b"task", depth_first=True, per_triangle=("vStone",))
    assert shader.declaration() == {"groups": ["groups", 1, 1], "task": True, "depth_first": True,
                                    "per_triangle": ["vStone"]}
    alone = PassGeometry(mesh_shader=shader, storage=(("Stones", "stones"),), cull="back")
    declared = alone.declaration()
    # No vertex stage is declared and none is handed over, so the core makes nothing of one.
    assert not {"vertex", "topology", "vertices", "instances"} & set(declared)
    assert declared["mesh_shader"] == shader.declaration() and declared["cull"] == "back"
    assert alone.packs() == [b"mesh", b"task"]
    beside = PassGeometry(b"vertex", vertices=3, mesh_shader=MeshShader(b"mesh", (1, 1, 1), depth_first=True))
    assert beside.declaration()["vertex"] is True and beside.packs() == [b"vertex", b"mesh"]


@pytest.mark.parametrize("wrong", [{"vertices": 3}, {"instances": "n"}, {"mesh": "slab"}, {"instance_from": "rows"},
                                   {"first_vertex": 1}])
def test_a_mesh_shader_that_stands_alone_takes_no_vertices(wrong):
    with pytest.raises(ValueError, match="triangles from its own stages"):
        PassGeometry(mesh_shader=MeshShader(b"mesh", (1, 1, 1)), **wrong)


def test_what_a_pass_cannot_be_drawn_from_is_refused():
    with pytest.raises(ValueError, match="its vertex pack or its mesh shader"):
        PassGeometry(vertices=3)
    with pytest.raises(ValueError, match="no value for a triangle"):
        PassGeometry(b"vertex", vertices=3, mesh_shader=MeshShader(b"mesh", (1, 1, 1), per_triangle=("vStone",)))


def test_every_shipped_mesh_stage_is_its_sources():
    found = mesh_shader_bake.statuses(regen_qrc.mode_shader_dir())
    assert found and [why for _name, why in found if why] == []
    assert regen_qrc.mesh_shader_status(bake=False) == found                  # ``regen_qrc --shaders --check`` asks this


def test_a_changed_source_and_a_changed_pack_are_both_stale(tmp_path):
    source, pack = tmp_path / "one.mesh", tmp_path / "one.mesh.spv"
    source.write_text("void main() {}\n", encoding="utf-8")
    assert mesh_shader_bake.statuses(tmp_path) == [("one.mesh.spv", "the pack is missing")]
    pack.write_bytes(b"spirv")
    hashes = {"source": mesh_shader_bake._hash(mesh_shader_bake.composed(source).encode()),
              "pack": mesh_shader_bake._hash(b"spirv")}
    (tmp_path / mesh_shader_bake.MANIFEST).write_text(json.dumps({"one.mesh": hashes}), encoding="utf-8")
    assert mesh_shader_bake.statuses(tmp_path) == [("one.mesh.spv", "")]
    pack.write_bytes(b"other")
    assert "not the one baked" in mesh_shader_bake.statuses(tmp_path)[0][1]
    source.write_text("void main() { }\n", encoding="utf-8")
    assert "source changed" in mesh_shader_bake.statuses(tmp_path)[0][1]


def test_a_mesh_stage_reads_the_very_block_its_pass_does():
    """The core binds one uniform block for a pass: a stage that laid it out otherwise would read other members."""
    folder = Path(regen_qrc.mode_shader_dir())

    def block(path):
        text = mesh_shader_bake.composed(path)
        defines = dict(re.findall(r"^#define (\w+) (\w+)$", text, re.M))
        found = re.search(r"layout\(std140[^)]*\)\s*uniform\s+\w+\s*\{(.*?)\}", text, re.S)
        return [defines.get(word, word) for word in re.findall(r"\w+|[\[\];]", re.sub(r"//.*", "", found[1]))]

    stages = [source for source in mesh_shader_bake.sources(folder) if source.suffix in mesh_shader_bake.SUFFIXES]
    assert stages
    for stage in stages:
        beside = [path for path in (stage.with_suffix(".frag"), stage.with_suffix(".vert")) if path.is_file()]
        assert beside and beside[0].suffix == ".frag", stage.name          # a pass that stands alone has no .vert
        assert {tuple(block(path)) for path in beside} == {tuple(block(stage))}, stage.name


SHADED = """#version 440
layout(location = 0) in vec3 vColour;
layout(location = 1) PER_TRIANGLE flat in vec3 vShade;
layout(location = 0) out vec4 colour;
void main() { colour = vec4(vColour + vShade, 1.0); }
"""


def test_a_fragment_with_a_value_for_each_triangle_is_the_mesh_bakers(tmp_path):
    shaded, plain = tmp_path / "stone.frag", tmp_path / "slab.frag"
    shaded.write_text(SHADED, encoding="utf-8")
    plain.write_text(SHADED.replace("PER_TRIANGLE ", ""), encoding="utf-8")
    kerb, version, body = tmp_path / "kerb.frag", *SHADED.split("\n", 1)      # a mode's body lies in a file beside it
    kerb.write_text(f'{version}\n#include "kerb_body.glsl"\n', encoding="utf-8")
    (tmp_path / "kerb_body.glsl").write_text(body, encoding="utf-8")
    assert regen_qrc.quick_shader_sources(tmp_path) == (plain,)              # qsb alone would bake it without the word
    assert mesh_shader_bake.statuses(tmp_path) == [("kerb.frag.qsb", "the pack is missing"),
                                                   ("stone.frag.qsb", "the pack is missing")]
    for text, version, holds in zip(mesh_shader_bake.fragment_texts(SHADED), ("440", "460"), (False, True)):
        assert text.startswith(f"#version {version}\n") and ("perprimitiveEXT" in text) is holds
        assert text.index("#define PER_TRIANGLE") < text.index("PER_TRIANGLE flat")
    with pytest.raises(mesh_shader_bake.MeshShaderError, match="#version"):
        mesh_shader_bake.fragment_texts(SHADED.partition("\n")[2])


@pytest.mark.skipif(mesh_shader_bake.find_shaderc() is None, reason="no shaderc on this machine")
def test_its_pack_says_so_to_vulkan_and_keeps_its_reflection(tmp_path):
    source = tmp_path / "stone.frag"
    source.write_text(SHADED, encoding="utf-8")
    assert mesh_shader_bake.bake(tmp_path) == ["stone.frag.qsb"]
    assert mesh_shader_bake.statuses(tmp_path) == [("stone.frag.qsb", "")] and mesh_shader_bake.bake(tmp_path) == []
    qsb, pack, code = regen_qrc.quick_shader_baker(sys.executable), tmp_path / "stone.frag.qsb", tmp_path / "stone.spv"
    subprocess.run([str(qsb), "-x", "spirv,100", "-o", str(code), str(pack)], check=True, capture_output=True,
                   timeout=120)
    spirv = code.read_bytes()
    words = [int.from_bytes(spirv[i:i + 4], "little") for i in range(0, len(spirv), 4)]
    held, at = set(), 5
    while at < len(words):
        if words[at] & 0xFFFF == 71:                                          # OpDecorate
            held.add(tuple(words[at + 1:at + (words[at] >> 16)]))
        at += words[at] >> 16
    located = {variable: rest[0] for variable, decoration, *rest in held if decoration == 30}    # Location
    assert [located[variable] for variable, decoration, *_ in held if decoration == 5271] == [1]  # PerPrimitiveEXT
    dump = subprocess.run([str(qsb), "-d", str(pack)], check=True, capture_output=True, text=True, timeout=120).stdout
    assert '"vShade"' in dump and '"vColour"' in dump                         # the core matches inputs by these


def test_a_frozen_builds_provenance_counts_mesh_stages():
    from tools.frozen_build_audit import _SOURCE_SUFFIXES

    assert {".mesh", ".task", ".spv"} <= _SOURCE_SUFFIXES
