"""Mesh shaders in the native core (N6.7, Docs/Tasks/Design/N6_7_Mesh.md; ABI 86): what a pass may declare, and that every
mesh stage the product ships is what its source bakes to. The pictures (every form, limits and refusals) are
``native/core/python/mesh_shader_check.py``'s, on a GPU."""
from __future__ import annotations

import json
import re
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

    stages = mesh_shader_bake.sources(folder)
    assert stages
    for stage in stages:
        assert block(stage) == block(stage.with_suffix(".vert")) == block(stage.with_suffix(".frag")), stage.name


def test_a_frozen_builds_provenance_counts_mesh_stages():
    from tools.frozen_build_audit import _SOURCE_SUFFIXES

    assert {".mesh", ".task", ".spv"} <= _SOURCE_SUFFIXES
