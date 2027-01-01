"""The core's pipelines as data (ABI 92, ``native/core/src/pipeline_door.h``, ``pipeline_recipe.h``), GPU-free.

The first tests read the source: one file makes and creates every pipeline, and what a compile thread does where no test
without a card can follow it. The others need the built module and run its door and its preparer on Qt's Null backend,
which creates whatever is set right and asks no driver. When a list may compile is in ``tests/test_native_core_jobs.py``;
what a driver says of all this, in ``native/core/python/pipeline_door_check.py``.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from rendering.native import loader
from rendering.native.pipelines import Listed, Pipelines
from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT
from tests.native_core_sources import mode_source

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
PACKS = ROOT / "widgets" / "spotify_visualizer" / "shaders"
SALT = 0x5A17_0001

needs_module = pytest.mark.skipif(not BUILT, reason=NOT_BUILT)


def _code(source: Path | str) -> str:
    """A C++ file, or a text of the core, without its comments."""
    text = source if isinstance(source, str) else source.read_text(encoding="utf-8")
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


def _function(source: str, signature: str) -> str:
    """The body of the function whose definition starts with ``signature`` (to its closing brace at column 0)."""
    start = source.index(signature)
    return source[start:source.index("\n}\n", start) + 2]


def _hands_mesh_passes_over(mode_content: str) -> bool:
    """A unit of a mesh pass goes to the compile threads by the recipe of its pass, before the two of QRhi's are read."""
    body = _function(mode_content, "void ModeContent::queuePrimes(QRhi *rhi)")
    chosen = re.search(r"recipes\.append\(\s*unit\.mesh\s*\?\s*unit\.mesh->recipe\(\)", body)
    return bool(chosen) and chosen.start() < body.find("submitPrimes(batch)")


def test_a_mesh_passs_pipeline_is_handed_to_the_compile_threads():
    source = _code(mode_source())
    assert _hands_mesh_passes_over(source)
    left_to_the_frame = re.sub(r"unit\.mesh\s*\?\s*unit\.mesh->recipe\(\)\s*:", "", source)
    assert left_to_the_frame != source and not _hands_mesh_passes_over(left_to_the_frame)


def _failed_only_by_the_driver(prime: str) -> bool:
    """``skipped`` stands from the first line on and falls at two places alone, each once everything the twin needs is
    there; whoever makes that cannot say it."""
    body = _function(prime, "bool PrimeWorkshop::prime(")
    told = re.findall(r"\*skipped = (?:true|false|!\w+\()", body)
    falls = body.find("*skipped = false;")
    return (told == ["*skipped = true", "*skipped = !makeMeshPipelineLayout(", "*skipped = false"]
            and body.find("*skipped = true;") < body.find("return false;")
            and body.rfind("bindingSet(", 0, falls) >= 0 and body.find("return false;", falls) > body.find("createPipeline(")
            and prime.count("*skipped") - prime.count("bool *skipped") == body.count("*skipped") - 1)


def test_a_twin_no_driver_was_asked_for_is_skipped_and_never_failed():
    source = _code(CORE / "src" / "pipeline_prime.cpp")
    assert _failed_only_by_the_driver(source)
    early = source.replace("    QRhiShaderResourceBindings *set = standIns(error)",
                           "    *skipped = false;\n    QRhiShaderResourceBindings *set = standIns(error)", 1)
    assert early != source and not _failed_only_by_the_driver(early)


def _asks_the_instance_once(jobs: str, others: dict[str, str]) -> bool:
    """The device's functions are looked up where the threads take turns at the instance every window shares, and nowhere
    else on a thread of the service's."""
    maker = _function(jobs, "std::unique_ptr<QRhi> createServiceRhi(")
    at = maker.find("deviceFunctions(")
    return (jobs.count("deviceFunctions(") == 1 and 0 <= maker.find("QMutexLocker lock(&createMutex);") < at
            and not any("deviceFunctions(" in text for text in others.values()))


def test_a_compile_thread_looks_the_devices_functions_up_once_and_in_turn():
    jobs = _code(CORE / "src" / "job_service.cpp")
    others = {name: _code(CORE / "src" / name) for name in ("pipeline_prime.cpp", "pipeline_prepare.cpp",
                                                            "pipeline_door.cpp")}
    others["the layout"] = _function(_code(CORE / "src" / "mesh_shader_pass.cpp"), "bool makeMeshPipelineLayout(")
    assert _asks_the_instance_once(jobs, others)
    again = dict(others, layout="handles->inst->deviceFunctions(handles->dev)")
    assert not _asks_the_instance_once(jobs, again)
    unlocked = jobs.replace("QMutexLocker lock(&createMutex);", "", 1)
    assert unlocked != jobs and not _asks_the_instance_once(unlocked, others)


def _lists_keep_no_file(jobs: str) -> bool:
    """What a list compiles never reaches a compile thread's file: past the file's limit all of it is lost, the modes'
    own with it."""
    backend = jobs[jobs.index("class RhiPrimeBackend final"):jobs.index("class RhiUploadBackend final")]
    return ("m_lists = open(QString()," in backend and "m_contents = open(m_file," in backend
            and "recipe.foreign ? *m_lists : *m_contents" in backend
            and re.findall(r"saveServiceRhiCache\((\S+?)->rhi\.get\(\)", backend) == ["m_contents"]
            and re.findall(r"(\w+)->workshop->supply\(", backend) == ["m_lists"])


def test_a_list_never_reaches_a_compile_threads_file():
    jobs = _code(CORE / "src" / "job_service.cpp")
    assert _lists_keep_no_file(jobs)
    beside = jobs.replace("recipe.foreign ? *m_lists : *m_contents", "*m_contents")
    assert beside != jobs and not _lists_keep_no_file(beside)


class _StandIn:
    """The module's list entries, as far as the Python face goes."""

    def __init__(self) -> None:
        self.seen: list = []

    def prepare_open(self, null: bool) -> str:
        self.seen.append(null)
        return '{"backend": "null"}'

    def prepare_recipe(self, listed) -> tuple:
        self.seen.append(listed)
        return "made", 1.5, ""

    def recipe_list_submit(self, recipes) -> tuple:
        self.seen.append(recipes)
        return 7, ""


def test_the_python_face_hands_a_list_on_as_it_is():
    """A ``bytes()`` around it made a zero-filled pack of a number and a list of numbers of a single pack."""
    module = _StandIn()
    pipelines = Pipelines(module)
    entry = Listed(b"key", b"recipe", (b"pack",))
    wrong = [("key", 12, b"one pack")]
    preparer = pipelines.preparer()
    assert preparer.prepare(entry).state == "made" and preparer.head == {"backend": "null"}
    assert pipelines.submit(wrong)[0] is not None
    assert module.seen[0] is False and module.seen[1] is entry and module.seen[2] is wrong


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
    assert len(rows) > 40 and {"render pass", "render pass's format"} <= set(rows)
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
    # A mode's shader the core carries too, and the composite's second form, which CMake makes of composite.frag.
    assert set(names) == sources | {"spectrum.frag", "composite_resume.frag"}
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
    # A field's pictures outlive the pipeline that made them: whoever draws them under another label needs its key.
    assert steps["gone, and what it made still used"]["uses"] == [["fifth", key]]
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
    taken, why = core.pipelines.submit([_entry(b"no recipe")])
    if taken is None:
        assert why
        return
    try:
        assert taken.state()["recipes"][0]["state"] == "skipped"              # a window of another test took it
    finally:
        taken.drop()
    assert taken.state() == {}


# ------------------------------------------------------------------------------- a recipe from outside, all the way

@dataclass
class _Recipe:
    """A recipe's bytes in their parts (``pipeline_recipe.cpp`` ``recipeFields``), to write one no pipeline ever had."""

    kind: int
    backend: int
    flags: int
    stages: list[tuple[int, int, bytes]]
    capabilities: list[int]
    bindings: list[tuple[int, int, int, int, int]]
    rest: list[int]

    @classmethod
    def read(cls, data: bytes) -> _Recipe:
        at = 8

        def take(count: int) -> list[int]:
            nonlocal at
            at += count * 4
            return list(struct.unpack_from(f"<{count}I", data, at - count * 4))

        kind, backend, flags, count = take(4)
        stages = []
        for _ in range(count):
            stage, variant = take(2)
            stages.append((stage, variant, data[at:at + 32]))
            at += 32
        capabilities = take(take(1)[0])
        bindings = [tuple(take(5)) for _ in range(take(1)[0])]
        return cls(kind, backend, flags, stages, capabilities, bindings, take((len(data) - at) // 4))

    def write(self, data: bytes) -> bytes:
        def words(*values: int) -> bytes:
            return struct.pack(f"<{len(values)}I", *values)

        out = [data[:8], words(self.kind, self.backend, self.flags, len(self.stages))]
        out += [words(stage, variant) + name for stage, variant, name in self.stages]
        out += [words(len(self.capabilities), *self.capabilities), words(len(self.bindings))]
        out += [words(*binding) for binding in self.bindings]
        return b"".join([*out, words(*self.rest)])


def _entry(recipe: bytes, packs: tuple[bytes, ...] = ()) -> Listed:
    return Listed(hashlib.blake2b(recipe, digest_size=32).digest(), recipe, packs)


@pytest.fixture(scope="module")
def known(tested) -> dict[str, Listed]:
    """Recipes as this core notes them, each with the packs that hold what is not the core's own."""
    return {name: Listed(bytes.fromhex(row["key"]), bytes.fromhex(row["bytes"]),
                         tuple(bytes.fromhex(pack) for pack in row["packs"])) for name, row in tested["keys"].items()}


@pytest.fixture
def preparer(core):
    with core.pipelines.preparer(null=True) as opened:
        yield opened


@needs_module
def test_the_parts_of_a_recipe_are_its_bytes(known):
    """The control of the tests below: their writer writes what the core did."""
    for listed in known.values():
        assert _Recipe.read(listed.recipe).write(listed.recipe) == listed.recipe


@needs_module
def test_a_recipe_goes_all_the_way_to_the_driver_or_says_where_it_ends(preparer, known):
    """Qt's Null backend makes a compute pipeline and stands for any driver; a render pass and a mesh stage it has not."""
    assert preparer.head["backend"] == "null"
    made = preparer.prepare(known["compute"])
    assert (made.state, made.why) == ("made", "")
    graphics, mesh = preparer.prepare(known["as it is"]), preparer.prepare(known["mesh"])
    assert graphics.state == "skipped" and "serialized form is short" in graphics.why
    assert mesh.state == "skipped" and mesh.ms == 0 and "mesh shaders need the Vulkan backend" in mesh.why


def _changed(known: dict[str, Listed], one: str, other: str) -> int:
    """The one word of ``rest`` in which two recipes differ."""
    left, right = (_Recipe.read(known[name].recipe).rest for name in (one, other))
    at, = [at for at, words in enumerate(zip(left, right)) if words[0] != words[1]]
    return at


def _stage(recipe: _Recipe, index: int, stage: int) -> None:
    recipe.stages[index] = (stage, *recipe.stages[index][1:])


def _set(words: list, at: int, value) -> None:
    words[at] = value


#: What was done to which recipe, and a part of the reason it is skipped for.
HOSTILE: dict[str, tuple[str, Callable[[_Recipe, dict], object], str]] = {
    "a compute stage twice": ("compute", lambda r, _: r.stages.append(r.stages[0]), "stage 5 twice"),
    "no stage": ("compute", lambda r, _: r.stages.clear(), "a stage is missing"),
    "a vertex stage that computes": ("compute", lambda r, _: _stage(r, 0, 0), "stage 0, which its kind has not"),
    "a capability more": ("compute", lambda r, _: r.capabilities.append(9999), "other SPIR-V capabilities"),
    "a capability less": ("compute", lambda r, _: r.capabilities.pop(), "other SPIR-V capabilities"),
    "a binding twice": ("compute", lambda r, _: r.bindings.append(r.bindings[0]), "binding 0 twice"),
    "a binding for another kind": ("compute", lambda r, _: _set(r.bindings, 0, (0, 1 << 4, *r.bindings[0][2:])),
                                   "binding 0 is for a stage its kind has not"),
    "a fragment shader's code": ("compute", lambda r, core: _set(r.stages, 0, (5, 0, core["clear.frag"])),
                                 "no entry point main for stage 5"),
    "code nobody has": ("compute", lambda r, _: _set(r.stages, 0, (5, 0, bytes(32))),
                        "none of the core's shaders holds the code"),
    "no fragment stage": ("as it is", lambda r, _: r.stages.pop(), "a stage is missing"),
    "two vertex stages": ("as it is", lambda r, _: r.stages.append(r.stages[0]), "stage 0 twice"),
    "a mesh stage that draws beside them": ("as it is", lambda r, _: r.stages.append((7, 0, r.stages[0][2])),
                                            "stage 7, which its kind has not"),
    "the two stages' code exchanged": (
        "as it is", lambda r, _: r.stages.__setitem__(slice(None), [(0, 0, r.stages[1][2]), (4, 0, r.stages[0][2])]),
        "no entry point main for stage 0"),
    "half a tessellation": ("as it is", lambda r, _: r.stages.append((1, 0, r.stages[0][2])),
                            "patches without their two stages"),
    "a mesh recipe without its mesh stage": ("mesh", lambda r, _: r.stages.pop(), "a stage is missing"),
    "a mesh stage's limits": ("mesh", lambda r, _: _set(r.rest, -7, r.rest[-7] - 1), "limits are not those of the code"),
    "a task stage said and not there": ("mesh", lambda r, _: _set(r.rest, -6, 1), "limits without their stage"),
    "a mesh stage without its limits": ("mesh", lambda r, _: _set(r.rest, -12, 0), "without its limits"),
    "colours of a depth alone": ("mesh", lambda r, _: r.stages.pop(0), "colours written without a fragment stage"),
}


@needs_module
@pytest.mark.parametrize("name", HOSTILE)
def test_a_recipe_that_lies_is_skipped_with_its_reason(core, preparer, known, name):
    """Each under a key of its own bytes, as whoever writes a list could give it: no driver is asked, nothing falls."""
    of, change, reason = HOSTILE[name]
    recipe = _Recipe.read(known[of].recipe)
    change(recipe, {file: bytes.fromhex(code) for file, code in core.pipelines.core_shader_names().items()})
    data = recipe.write(known[of].recipe)
    assert data != known[of].recipe
    told = preparer.prepare(_entry(data, known[of].packs))
    assert (told.state, told.ms) == ("skipped", 0) and reason in told.why


@needs_module
def test_the_state_beside_the_stages_must_go_with_them(preparer, known):
    def told(name: str, at: int, value: int, backend: int | None = None) -> str:
        recipe = _Recipe.read(known[name].recipe)
        recipe.rest[at] = value
        recipe.backend = recipe.backend if backend is None else backend
        answer = preparer.prepare(_entry(recipe.write(known[name].recipe), known[name].packs))
        assert (answer.state, answer.ms) == ("skipped", 0)
        return answer.why

    topology, location = _changed(known, "as it is", "topology"), _changed(known, "as it is", "attribute location")
    assert "patches without their two stages" in told("as it is", topology, 6)                 # QRhi's Patches
    assert "a vertex attribute without a stream" in told("as it is", location - 1, 5)
    colour = _changed(known, "render pass", "render pass's format")
    assert "fewer blends than its render pass has colours" in told("render pass", colour - 7, 2, backend=1)


@needs_module
def test_bytes_of_another_key_and_missing_packs_are_skipped(preparer, known):
    compute, mesh = known["compute"], known["mesh"]
    for listed, reason in (
            (compute._replace(key=mesh.key), "not the ones its key was made of"),
            (compute._replace(key=b""), "not the ones its key was made of"),
            (compute._replace(recipe=b""), "not the ones its key was made of"),
            (_entry(b""), "not the ones its key was made of"),
            (_entry(compute.recipe[:-4]), "ends too early"),
            (_entry(compute.recipe + bytes(4)), "something follows it"),
            (_entry(b"a list of another program"), "no recipe"),
            (mesh._replace(packs=()), "none of the core's shaders holds the code"),
            (mesh._replace(packs=(b"no pack", mesh.packs[0][:-8], b"")), "none of the core's shaders holds the code")):
        told = preparer.prepare(listed)
        assert (told.state, told.ms) == ("skipped", 0) and reason in told.why


@needs_module
@pytest.mark.parametrize("name", ["compute", "render pass", "mesh", "mesh task", "mesh depth alone"])
def test_no_changed_word_reaches_a_driver_that_would_refuse_it(preparer, known, name):
    """Every word of a recipe damaged, one after the other: under its old key nothing is read, and under a key made of the
    damaged bytes it is another recipe that a driver makes, or it is skipped and says why."""
    listed = known[name]
    ends = set()
    for at in range(0, len(listed.recipe), 4):
        for value in (0, 1, 0x7FFFFFFF, 0xFFFFFFFF):
            data = listed.recipe[:at] + struct.pack("<I", value) + listed.recipe[at + 4:]
            if data == listed.recipe:
                continue
            assert "its key was made of" in preparer.prepare(listed._replace(recipe=data)).why
            told = preparer.prepare(_entry(data, listed.packs))
            assert told.state == "made" or (told.state == "skipped" and told.why), (at, value, told)
            ends.add(told.state)
    assert "skipped" in ends


@needs_module
def test_an_entry_of_another_shape_is_a_type_error(core, preparer, known):
    key, recipe, packs = known["compute"]
    for entry in ((recipe, packs), [key, recipe, packs], (key.hex(), recipe, packs), (key, 12, packs),
                  (key, recipe, 3), (key, recipe, b"one pack"), (key, recipe, [12]), None):
        with pytest.raises(TypeError):
            preparer.prepare(entry)
        with pytest.raises(TypeError):
            core.pipelines.submit([entry])
    with pytest.raises(TypeError):
        core.pipelines.submit(recipe)
    assert preparer.prepare(known["compute"]).state == "made"                # and the next one goes as ever


@needs_module
def test_the_preparer_is_its_threads_own(core, known):
    """A QRhi belongs to the thread that made it: another thread is refused, whatever it asks."""
    pipelines, told = core.pipelines, []

    def elsewhere() -> None:
        for ask in (lambda: preparer.prepare(known["compute"]), preparer.close, lambda: pipelines.preparer(null=True)):
            try:
                ask()
                told.append("")
            except RuntimeError as exc:
                told.append(str(exc))

    preparer = pipelines.preparer(null=True)
    try:
        assert pipelines.preparer(null=True).head == preparer.head           # an open one answers again
        thread = threading.Thread(target=elsewhere)
        thread.start()
        thread.join(60)
        assert len(told) == 3 and all("another thread's" in why for why in told)
        assert preparer.prepare(known["compute"]).state == "made"            # and it is still this one's
    finally:
        preparer.close()
    preparer.close()
    with pytest.raises(RuntimeError, match="no preparer is open"):
        preparer.prepare(known["compute"])
