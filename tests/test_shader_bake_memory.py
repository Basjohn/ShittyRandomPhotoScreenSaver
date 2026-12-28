"""A shader's text that was baked before on this machine is not baked again (``tools/shader_bake_memory.py``), and nothing
that is not exactly the same comes out of that memory."""
from __future__ import annotations

import subprocess
import sys

import pytest

pytest.importorskip("PySide6")

from tools import regen_qrc, shader_bake_memory  # noqa: E402

TEXT = "#version 440\nlayout(location = 0) out vec4 colour;\nvoid main() { colour = vec4(0.25); }\n"
GLSL = ("--glsl", "460")


@pytest.fixture
def bake(monkeypatch, tmp_path):
    """Bakes a text to a pack; ``bake.runs`` counts how often the compiler was asked."""
    monkeypatch.setattr(shader_bake_memory, "_home", lambda: tmp_path / "kept")
    real, qsb = subprocess.run, regen_qrc.quick_shader_baker(sys.executable)

    def counted(*args, **kwargs):
        made.runs += 1
        return real(*args, **kwargs)

    def made(text: str = TEXT, targets=GLSL, name: str = "one.frag") -> bytes:
        source, pack = tmp_path / name, tmp_path / f"{name}.qsb"
        source.write_text(text, encoding="utf-8")
        regen_qrc._bake_quick_shader(qsb, source, pack, targets, counted)
        return pack.read_bytes()

    made.runs = 0
    monkeypatch.setattr(subprocess, "run", counted)
    return made


def test_the_same_text_is_baked_once_and_gives_the_same_pack(bake):
    first = bake()
    assert bake.runs == 1
    assert bake() == first and bake(name="another.frag") == first
    assert bake.runs == 1


def test_another_text_target_stage_or_compiler_is_baked_anew(bake, monkeypatch):
    first = bake()
    assert bake(TEXT.replace("0.25", "0.5")) != first and bake.runs == 2
    assert bake(targets=()) != first and bake.runs == 3
    either = "#version 440\nvoid main() {}\n"                                    # compiles as both stages
    assert bake(either) != bake(either, name="one.vert") and bake.runs == 5
    monkeypatch.setattr(shader_bake_memory, "compiler", lambda _qsb: "another Qt")
    assert bake() == first and bake.runs == 6
    monkeypatch.setattr(shader_bake_memory, "compiler", lambda _qsb: None)      # not known whole: baked every time
    assert bake() == bake() == first and bake.runs == 8


def test_a_damaged_pack_is_not_believed(bake, tmp_path):
    first = bake()
    (kept,) = (tmp_path / "kept").iterdir()
    held = kept.read_bytes()
    for damaged in (held[:-1], held[:-1] + bytes([held[-1] ^ 1]), b""):
        kept.write_bytes(damaged)
        before = bake.runs
        assert bake() == first and bake.runs == before + 1


def test_the_compiler_is_known_by_its_bytes(tmp_path):
    qsb = tmp_path / "qsb.exe"
    qsb.write_bytes(b"one")
    assert shader_bake_memory.compiler(qsb) is None
    shader_bake_memory.compiler.cache_clear()
    (tmp_path / "Qt6ShaderTools.dll").write_bytes(b"library")
    whole = shader_bake_memory.compiler(qsb)
    shader_bake_memory.compiler.cache_clear()
    (tmp_path / "Qt6ShaderTools.dll").write_bytes(b"library, the next")
    assert whole and shader_bake_memory.compiler(qsb) not in (None, whole)
    shader_bake_memory.compiler.cache_clear()
