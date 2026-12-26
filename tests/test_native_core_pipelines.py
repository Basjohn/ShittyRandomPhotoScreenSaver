"""The core's pipelines as data (ABI 92, ``native/core/src/pipeline_door.h``, ``pipeline_recipe.h``), GPU-free.

The first test reads the source: one file makes and creates every pipeline. The others need the built module and run its
door on Qt's Null backend, which creates whatever is set right and asks no driver. When a list may compile is in
``tests/test_native_core_jobs.py``; what a driver says of all this, in ``native/core/python/pipeline_door_check.py``.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from rendering.native import loader
from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
PACKS = ROOT / "widgets" / "spotify_visualizer" / "shaders"
SALT = 0x5A17_0001

needs_module = pytest.mark.skipif(not BUILT, reason=NOT_BUILT)


def _code(path: Path) -> str:
    """A C++ file without its comments."""
    text = path.read_text(encoding="utf-8")
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)


def test_only_the_door_makes_and_creates_a_pipeline():
    """A pipeline made beside the door is one nobody can prepare, and a frame waits for it."""
    beside = []
    for path in sorted((CORE / "src").glob("*.*")):
        if path.name == "pipeline_door.cpp":
            continue
        text = _code(path)
        beside += [f"{path.name}: {call}" for call in
                   re.findall(r"newGraphicsPipeline|newComputePipeline|vkCreate\w*Pipelines", text)]
        made = re.findall(r"([\w.\[\]>-]+?)(?:\.reset)?\(\s*door(?:Graphics|Compute)Pipeline\(", text)
        beside += [f"{path.name}: {name}->create()" for name in set(made)
                   if re.search(rf"(?<!\w){re.escape(name)}(?:\.get\(\))?->create\(\)", text)]
    assert beside == []


@pytest.fixture(scope="module")
def core():
    return loader.load(MODULE_DIR)


@pytest.fixture(scope="module")
def tested(core):
    result = core.pipelines.self_test(SALT)
    assert "error" not in result, result
    return result


def _spirv(pack: bytes) -> bytes:
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader, QShaderKey, QShaderVersion

    shader = QShader.fromSerialized(QByteArray(pack))
    return bytes(shader.shader(QShaderKey(QShader.Source.SpirvShader, QShaderVersion(100))).shader().data())


@needs_module
def test_every_state_a_driver_compiles_has_a_key_of_its_own_and_comes_back(tested):
    """Each state and binding changed alone: written, read, its shaders found by their names, and made a pipeline whose
    recipe is the same bytes."""
    rows = tested["keys"]
    assert len(rows) > 40
    assert {name: row["why"] for name, row in rows.items() if not row["again"]} == {}
    keys = [row["key"] for row in rows.values()]
    assert len(set(keys)) == len(keys)
    for row in rows.values():
        assert row["key"] == hashlib.blake2b(bytes.fromhex(row["bytes"]), digest_size=32).hexdigest()


@needs_module
def test_a_key_is_the_same_in_every_process(tested, tmp_path):
    script = tmp_path / "keys.py"
    script.write_text(f"""
import json, sys
sys.path.insert(0, {str(ROOT)!r})
from pathlib import Path
from rendering.native import loader

pipelines = loader.load(Path({str(MODULE_DIR)!r})).pipelines
keys = {{name: row["key"] for name, row in pipelines.self_test()["keys"].items()}}
try:
    pipelines.preparer()
    refused = ""
except RuntimeError as exc:
    refused = str(exc)
print(json.dumps([keys, pipelines.submit([]), refused]))
""", encoding="utf-8")
    run = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=120, check=False)
    assert run.returncode == 0, run.stderr
    keys, submitted, refused = json.loads(run.stdout)
    assert keys == {name: row["key"] for name, row in tested["keys"].items()}
    # And a process without a window or an instance is told what it lacks.
    assert submitted == [None, "no running window has two compile threads"]
    assert refused.startswith("no Vulkan process instance")


@needs_module
def test_bytes_that_are_no_recipe_are_refused_with_the_reason(core, tested):
    recipe = bytes.fromhex(tested["keys"]["as it is"]["bytes"])
    facts = core.pipelines.facts(recipe)
    assert facts["key"] == tested["keys"]["as it is"]["key"] and facts["kind"] == "graphics"
    assert [shader["stage"] for shader in facts["shaders"]] == ["vertex", "fragment"]

    def refused(data: bytes) -> str:
        with pytest.raises(ValueError) as caught:
            core.pipelines.facts(data)
        return str(caught.value)

    for end in range(0, len(recipe), 4):
        assert refused(recipe[:end])
    assert "something follows it" in refused(recipe + b"\0\0\0\0")
    form = struct.unpack_from("<I", recipe, 4)[0]
    assert f"form {form + 1}" in refused(recipe[:4] + struct.pack("<I", form + 1) + recipe[8:])
    assert refused(b"a list of another program" * 40) == "no recipe"
    # No word of it can become a value that no pipeline has and be taken for one: it reads as another recipe, or not.
    for at in range(8, len(recipe), 4):
        changed = recipe[:at] + struct.pack("<I", 0x7FFFFFFF) + recipe[at + 4:]
        try:
            assert core.pipelines.facts(changed)["key"] != facts["key"]
        except ValueError as exc:
            assert str(exc)


@needs_module
def test_a_shader_is_named_by_the_code_the_driver_gets(core):
    pack = next(PACKS.rglob("*.frag.qsb")).read_bytes()
    code = _spirv(pack)
    name = hashlib.blake2b(code, digest_size=32).hexdigest()
    assert core.pipelines.code_name(pack) == name == core.pipelines.code_name(code)
    other = code[:8] + struct.pack("<I", 7) + code[12:]
    assert core.pipelines.code_name(other) == hashlib.blake2b(other, digest_size=32).hexdigest() != name
    assert core.pipelines.code_name(b"no pack") == ""


@needs_module
def test_the_core_finds_every_shader_of_its_own(core):
    """They are in no pack, so a list need not bring them; one the table missed would leave its recipes unprepared."""
    names = core.pipelines.core_shader_names()
    sources = {path.name for path in (CORE / "shaders").iterdir() if path.suffix not in ("", ".glsl")}   # .gitkeep has none
    assert set(names) == sources | {"spectrum.frag"}
    assert all(re.fullmatch("[0-9a-f]{64}", name) for name in names.values())


@needs_module
def test_a_device_is_asked_nothing_it_does_not_give(tested):
    fits = tested["fits"]
    assert fits["plain"] == [True, ""]
    assert {name: fit for name, (fit, _why) in fits.items()} == {
        "plain": True, "samples": False, "backend": False, "mesh": False}
    assert "4 samples" in fits["samples"][1] and "another graphics API" in fits["backend"][1] and fits["mesh"][1]


@needs_module
def test_a_pipeline_is_noted_once_for_each_who_asked_and_its_uses_by_label(tested):
    """What a preset needs is told whoever made it: the twin hid it from a note taken in the frame, and the next preset
    of a program makes nothing."""
    steps = {step["step"]: step for step in tested["notes"]}
    first, twin = steps["two of one key"], steps["a twin of it"]
    (key, asker, named), = first["pipelines"]
    assert asker == "window" and named is True and first["uses"] == [["first", key]]
    assert twin["pipelines"] == [[key, "twin", True]] and twin["uses"] == []
    again = steps["a third by the same"]
    assert again["pipelines"] == [] and again["uses"] == []
    assert steps["held by its user under another label"]["uses"] == [["second", key]]
    assert steps["used, not made"]["uses"] == [["third", key]]
    assert steps["gone"]["uses"] == []                                       # held no more: nobody's
    held = {name: step["held"] - steps["start"]["held"] for name, step in steps.items()}
    assert held["two of one key"] == held["a twin of it"] == held["used, not made"] == 2 and held["gone"] == 0


@needs_module
def test_what_failed_or_has_no_recipe_is_counted_and_not_noted(tested):
    steps = tested["notes"]
    failed, without = steps[-2], steps[-1]
    assert (failed["step"], without["step"]) == ("one that failed", "one no recipe holds")
    before = steps[-3]["askers"]["window"]
    assert failed["pipelines"] == [] and failed["askers"]["window"]["failed"] == before["failed"] + 1
    assert without["pipelines"] == [] and without["askers"]["window"]["made"] == before["made"] + 1
    assert without["without_recipe"]["a multiview pipeline"] == \
        failed["without_recipe"].get("a multiview pipeline", 0) + 1


@needs_module
def test_the_compiles_in_flight_are_counted_while_they_run(tested):
    flight = tested["in_flight"]
    base = flight["before"]
    assert (flight["inside"], flight["two"], flight["after"]) == (base + 1, base + 2, base)


def _instructions(words: tuple[int, ...]) -> list[tuple[int, ...]]:
    out, at = [], 5
    while at < len(words):
        count = words[at] >> 16
        assert count and at + count <= len(words)
        out.append(words[at:at + count])
        at += count
    return out


@needs_module
def test_the_salt_changes_the_code_and_neither_the_recipe_nor_the_shader(core, tested):
    """Code no driver has seen, under the key it always had: with the salt in the pack, no list knew its shaders."""
    salt = tested["salt"]
    assert salt["created"] and salt["same_recipe"] and salt["same_shader"]
    plain, salted = (bytes.fromhex(salt[name]) for name in ("plain", "salted"))
    old, new = (struct.unpack(f"<{len(code) // 4}I", code) for code in (plain, salted))
    assert new[:2] == old[:2] and new[2] == SALT and new[3:5] == old[3:5]
    kept = [word for word in _instructions(new) if word not in _instructions(old)]
    assert len(kept) == 1 and kept[0][0] & 0xFFFF == 4                      # one OpSourceExtension, and no more
    assert f"srpss-salt-{SALT}".encode() in struct.pack(f"<{len(kept[0])}I", *kept[0])
    assert [word for word in _instructions(new) if word != kept[0]] == _instructions(old)
    other = core.pipelines.self_test(SALT + 1)["salt"]
    assert other["plain"] == salt["plain"] and other["salted"] != salt["salted"]


@needs_module
def test_a_list_reads_its_recipes_before_it_asks_for_a_window(core):
    """The tickets' Python face, where this process has no window: nothing is left behind."""
    taken, why = core.pipelines.submit([(b"no recipe", [])])
    if taken is None:
        assert why
        return
    try:
        assert taken.state()["recipes"][0]["state"] == "skipped"              # a window of another test took it
    finally:
        taken.drop()
    assert taken.state() == {}
