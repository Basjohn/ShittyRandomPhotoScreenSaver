"""What the core gives of its pipelines (ABI 92, ``native/core/src/pipeline_door.h``; Docs/Tasks/Design/
Shader_Preparation.md, "What the core gives"), asked of a real driver. Without one: ``tests/test_native_core_pipelines.py``
and the lists in ``tests/test_native_core_jobs.py``.

The program is ``mesh_shader_check``'s cells, drawn by their mesh stage, with a fragment stage that takes a driver long to
compile. Every round salts it with a number of its own, so the driver has never seen it.

Rounds:
  ahead         the mesh pass's pipeline is made on a compile thread before the frame asks for it, as every other is, and
                the frame finds it compiled. The window's own pipelines are noted under the item's label; under another
                label the same program makes none, and its keys are told all the same.
  salt          the salted code draws the picture, under the keys, that the shipped code does.
  list          a running window compiles a list: every recipe is made, its shaders found in the packs and in the core, on
                devices that keep no file, and the next program finds them. A recipe the card cannot take, one that hides
                what its code asks for, one whose shaders are missing, bytes of another key and bytes that are none are
                skipped, each by its reason, and nothing is asked of the driver for them.
  prepare       the same in a process that has nothing but a device, which a program started after it then finds in the
                driver's store; and there again on a card with one graphics queue.
  absent        a card without mesh shaders skips the mesh recipes and makes the others.
  capabilities  whatever SPIR-V capability a shipped shader asks for is in the core's table of the device's; one that is
                not would skip its recipes for no reason.

Usage (repository venv, from the checkout holding the built module; needs shaderc, tools/mesh_shader_bake.py):
  python native/core/python/pipeline_door_check.py --module-dir release/native_module --require-validation
      --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers [--rounds ahead list]
Evidence: .artifacts/evidence/native_core/pipeline_door/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import base64
import dataclasses
import functools
import hashlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import mesh_shader_check as cells  # noqa: E402
import round_harness  # noqa: E402
from round_harness import ROOT, Bench, Run, verdict  # noqa: E402
from rendering.native.pipelines import Listed  # noqa: E402

DRAWN_TIMEOUT_S = 90.0
#: A compile the driver has not seen takes at least this, or the round proves nothing.
COLD_MS = 60.0
#: One it has seen, at most this part of it.
CARRIED = 0.25
ONE_QUEUE = "device_with_one_graphics_queue"
NO_MESH = "device_without_mesh_shader"
UNKNOWN_CAPABILITY = 9999
MESH_STAGE = 7

HEAVY_FRAG = """#version 440
layout(location = 0) in vec3 vColour;
layout(location = 0) out vec4 colour;
layout(binding = 1) uniform sampler2D u_before;
void main()
{
    vec3 c = vColour + 0.25 * texelFetch(u_before, ivec2(gl_FragCoord.xy) / 4, 0).rgb;
%s
    colour = vec4(c, 1.0);
}
"""


def bake(folder: Path, rounds: tuple[str, ...]) -> dict:
    import probe_rings

    numbers = random.Random(7)
    lines = [f"    c = 0.5 + 0.5 * sin(c.{numbers.choice(('yzx', 'zxy', 'xzy'))} * {numbers.uniform(1, 5):.4f} + "
             f"{numbers.uniform(0, 6):.4f} + sqrt(abs(c * {numbers.uniform(1, 3):.4f} - {numbers.uniform(0, 1):.4f})));"
             for _ in range(700)]
    packs = cells.bake(folder, rounds)
    packs["cells.frag"] = probe_rings.bake(HEAVY_FRAG % "\n".join(lines), "pipeline_door_cells.frag", folder)
    return packs


# ---------------------------------------------------------------------------------------------------------- the pieces

#: Every recipe this process has noted, by its key.
_recipes: dict[bytes, bytes] = {}
#: What the lists hold: the cells as they come, and with their depth drawn alone first (ABI 95: a mesh recipe without a
#: fragment stage). Drawn in this process once.
_KNOWN = {"known": {}, "known, depth first": {"mesh": "still.mesh", "depth_first": True}}
_known: set[str] = set()


def _notes(bench: Bench):
    notes = bench.core.pipelines.take_notes()
    _recipes.update({note.key: note.recipe for note in notes.pipelines})
    return notes


def _new_salt() -> int:
    return random.SystemRandom().randrange(1, 1 << 32)


def _drawn_status(bench: Bench, run: Run):
    """Frames until the program is drawn, as a window gives them (a readback would make every pipeline at once)."""
    deadline = time.monotonic() + DRAWN_TIMEOUT_S
    while time.monotonic() < deadline:
        run.scene.mode.update()
        run.host.frames(1)
        bench.app.processEvents()
        status = run.scene.mode.composite.content_status()
        if status is not None and status.draws and not status.warm_pending:
            return status
        time.sleep(0.004)
    raise RuntimeError(f"nothing was drawn in {DRAWN_TIMEOUT_S:g} s: {run.state.get('last_reason')}")


@contextmanager
def _program(bench: Bench, label: str, salt: int = 0, **options) -> Iterator[Run]:
    bench.core.pipelines.salt(salt)
    try:
        with Run(bench, cells._passes(bench, cells._cells(bench, **options)), cells._targets(), cells.SETTINGS) as run:
            run.scene.mode.composite.label(label)
            yield run
    finally:
        bench.core.pipelines.salt(0)


def _spent(bench: Bench, asker: str) -> float:
    return float(bench.core.pipelines.state()["askers"][asker]["ms"])


def _kinds(bench: Bench) -> dict[bytes, str]:
    return {key: bench.core.pipelines.facts(recipe)["kind"] for key, recipe in _recipes.items()}


def _ensure_recipes(bench: Bench) -> None:
    for label in _KNOWN.keys() - _known:
        with _program(bench, label, **_KNOWN[label]) as run:
            _drawn_status(bench, run)
        _known.add(label)
    _notes(bench)


def _listed(bench: Bench) -> list[Listed]:
    """Every recipe known, each with all the packs (more than it needs do no harm)."""
    return [Listed(key, recipe, list(bench.packs.values())) for key, recipe in _recipes.items()]


def _entry(recipe: bytes, packs: list[bytes]) -> Listed:
    return Listed(hashlib.blake2b(recipe, digest_size=32).digest(), recipe, packs)


def _asking_what_no_card_gives(bench: Bench, recipe: bytes, told: bool) -> Listed:
    """A mesh recipe whose mesh stage asks for a capability that does not exist, and says so (``told``) or not. Its bytes
    are pipeline_recipe.cpp's ``recipeFields``: 40 for each stage from 24 on, its code's name the last 32 of them, then
    the capabilities."""
    packs = list(bench.packs.values())
    stages, = struct.unpack_from("<I", recipe, 20)
    at = next(24 + 40 * index for index in range(stages)
              if struct.unpack_from("<I", recipe, 24 + 40 * index)[0] == MESH_STAGE)
    code = next(pack for pack in packs if bench.core.pipelines.code_name(pack) == recipe[at + 8:at + 40].hex())
    asking = code[:20] + struct.pack("<2I", 2 << 16 | 17, UNKNOWN_CAPABILITY) + code[20:]
    recipe = recipe[:at + 8] + hashlib.blake2b(asking, digest_size=32).digest() + recipe[at + 40:]
    if told:
        at = 24 + stages * 40
        count, = struct.unpack_from("<I", recipe, at)
        held = sorted((*struct.unpack_from(f"<{count}I", recipe, at + 4), UNKNOWN_CAPABILITY))
        recipe = recipe[:at] + struct.pack(f"<{count + 2}I", count + 1, *held) + recipe[at + 4 + count * 4:]
    return _entry(recipe, [*packs, asking])


def _refused(bench: Bench) -> dict[str, tuple[Listed, str]]:
    """What is skipped on any card: name -> the entry and a part of its reason."""
    key, mesh = next((key, _recipes[key]) for key, kind in _kinds(bench).items() if kind == "mesh")
    return {"an_unknown_capability": (_asking_what_no_card_gives(bench, mesh, True),
                                      f"SPIR-V capability {UNKNOWN_CAPABILITY}"),
            "one_it_does_not_tell": (_asking_what_no_card_gives(bench, mesh, False), "other SPIR-V capabilities"),
            "shaders_nobody_holds": (_entry(mesh, []), "none of the core's shaders holds the code"),
            "bytes_of_another_key": (Listed(key, mesh[:-4] + bytes(4 * 2), []), "its key was made of"),
            "bytes_cut_short": (_entry(mesh[:-8], []), "ends too early")}


def _judge_skipped(checks: dict, facts: dict, refused: dict, answers: list[dict]) -> None:
    for (name, (_entry, reason)), answer in zip(refused.items(), answers):
        facts[name] = answer
        checks[f"{name}_is_skipped"] = answer["state"] == "skipped" and reason in answer["why"] and answer["ms"] == 0


def _drawn_after(bench: Bench, salt: int) -> dict:
    """What the program costs its twins and its frames, drawn with ``salt``."""
    before = {asker: _spent(bench, asker) for asker in ("twin", "window")}
    with _program(bench, "after", salt) as run:
        status = _drawn_status(bench, run)
    _notes(bench)
    return {"spent_ms": {asker: _spent(bench, asker) - before[asker] for asker in before},
            "longest_in_a_frame_ms": status.max_create_ns / 1e6}


def _judge_found(checks: dict, facts: dict, name: str, cold_ms: float, then: dict) -> None:
    """The program drawn with a salt after somebody compiled it with that salt: its twins and frames cost little."""
    facts[f"{name}_then"] = {"cold_ms": cold_ms, **then}
    checks[f"{name}_was_new_to_the_driver"] = cold_ms >= COLD_MS
    checks[f"{name}_is_found_by_the_next_window"] = bool(then.get("spent_ms")) and (
        sum(then["spent_ms"].values()) <= CARRIED * cold_ms)


# ---------------------------------------------------------------------------------------------------------- the rounds

def round_ahead(bench: Bench) -> dict:
    """The first of a process: the door tells each pipeline once, so nothing of this program may have been told yet."""
    checks, facts = {}, {}
    pipelines = bench.core.pipelines
    _notes(bench)
    with _program(bench, "one", _new_salt()) as run:
        status = _drawn_status(bench, run)
        notes = _notes(bench)
        by = {asker: {n.key: n.ms for n in notes.pipelines if n.asker == asker} for asker in ("window", "twin")}
        told = {use.key for use in notes.uses if use.label == "one"}
        # The same program under another label, after a change of its settings as a preset's: no pipeline is made.
        run.scene.mode.composite.label("two")
        run.scene.mode.settings(dict(cells.SETTINGS, u_tint=[0.5, 1.0, 0.75, 1.0]))
        run.host.frames(3)
        second = _notes(bench)
        held = pipelines.state()["held"]
    kinds = _kinds(bench)
    mesh = [key for key in by["window"] if kinds[key] == "mesh"]
    facts["status"] = status._asdict()
    facts["pipelines"] = [{"kind": kinds[key], "in_the_frame_ms": ms, "ahead_ms": by["twin"].get(key)}
                          for key, ms in by["window"].items()]
    checks["the_mesh_pipeline_is_made_ahead"] = len(mesh) == 1 and mesh[0] in by["twin"]
    checks["no_unit_was_left_to_the_frame"] = (status.primed == status.build_units > 0 and status.prime_skipped == 0
                                               and status.prime_fallbacks == 0)
    ahead = by["twin"].get(mesh[0], 0.0) if mesh else 0.0
    checks["it_was_new_to_the_driver"] = ahead >= COLD_MS
    checks["the_frame_finds_it"] = bool(mesh) and by["window"][mesh[0]] <= CARRIED * ahead
    own = set(pipelines.core_shader_names().values())
    left = [pipelines.facts(_recipes[key]) for key in by["window"] if key not in by["twin"]]
    facts["never_made_ahead"] = left
    checks["what_is_not_is_the_cores_own_clear"] = all(
        {shader["code"] for shader in recipe["shaders"]} <= own for recipe in left)
    checks["every_pipeline_is_told_under_the_label"] = told == set(by["window"])
    checks["and_under_the_next_label_with_none_made"] = (
        second.pipelines == [] and {use.key for use in second.uses if use.label == "two"} == told)
    checks["they_are_held_while_it_stands"] = held >= len(by["window"])
    without = pipelines.state()["without_recipe"]
    facts["without_recipe"] = without
    checks["every_pipeline_has_a_recipe"] = without == {}
    return verdict(checks, facts)


def round_salt(bench: Bench) -> dict:
    checks, facts, seen, keys = {}, {}, {}, {}
    _notes(bench)
    for name, salt in (("shipped", 0), ("salted", _new_salt())):
        with _program(bench, name, salt) as run:
            _drawn_status(bench, run)
            keys[name] = {use.key for use in _notes(bench).uses if use.label == name}
            seen[name] = run.read()["seen.colour"]["array"].copy()
    facts["keys"] = {name: len(found) for name, found in keys.items()}
    checks["the_same_keys"] = keys["shipped"] == keys["salted"] != set()
    checks["the_same_picture"] = bool((seen["shipped"] == seen["salted"]).all() and seen["shipped"].any())
    return verdict(checks, facts)


def round_list(bench: Bench) -> dict:
    checks, facts = {}, {}
    pipelines = bench.core.pipelines
    _ensure_recipes(bench)
    salt, refused = _new_salt(), _refused(bench)
    wanted = _listed(bench)
    with _program(bench, "a window that runs") as run:
        _drawn_status(bench, run)
        pipelines.salt(salt)
        taken, why = pipelines.submit([*wanted, *(entry for entry, _reason in refused.values())])
        facts["refusal"] = why
        checks["a_running_window_takes_it"] = taken is not None
        if taken is None:
            return verdict(checks, facts)
        most, deadline = 0, time.monotonic() + DRAWN_TIMEOUT_S
        while (state := taken.state())["left"] and time.monotonic() < deadline:
            most = max(most, pipelines.in_flight())
            time.sleep(0.002)
        made, rest = state["recipes"][:len(wanted)], state["recipes"][len(wanted):]
        taken.drop()
        checks["and_forgets_it"] = taken.state() == {}
        services = bench.core.job_services_state()
        services = services if isinstance(services, list) else services.get("services", [services])
        threads = [thread.get("backend") or {} for service in services for thread in service["primes"]["threads"]]
        facts["lists_compiled_on"] = lists = [thread["lists"] for thread in threads if thread.get("lists")]
        checks["on_devices_that_keep_no_file"] = (bool(lists) and not any("pipeline_cache_load" in own for own in lists)
                                                  and any("pipeline_cache_load" in thread for thread in threads))
    facts["made"], facts["most_in_flight"] = made, most
    checks["every_recipe_is_made"] = [recipe["state"] for recipe in made] == ["made"] * len(wanted)
    checks["its_compiles_are_seen_in_flight"] = most >= 1 and pipelines.in_flight() == 0
    _judge_skipped(checks, facts, refused, rest)
    _judge_found(checks, facts, "a_list", sum(recipe["ms"] for recipe in made), _drawn_after(bench, salt))
    return verdict(checks, facts)


def _own_store(folder: str) -> dict[str, str]:
    """A process's environment with NVIDIA's store of compiled shaders in ``folder``. The machine's own is one for all
    programs, and at its limit it takes nothing until the driver makes room (26 Dec: this round failed at 1024 MB and
    passed at 889)."""
    return {**os.environ, "__GL_SHADER_DISK_CACHE_PATH": folder}


def _started_after(bench: Bench, salt: int, store: dict[str, str]) -> dict:
    """``_drawn_after`` of a program started now: one that runs already never sees what another process stored in the
    driver (measured: 525 ms in the preparer, 9 ms in a program started after it, 525 ms in one that ran before)."""
    with tempfile.TemporaryDirectory(prefix="srpss_after_") as folder:
        path = Path(folder) / "after.json"
        run = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--after", str(salt), "--child", "--api",
                              "vulkan", "--module-dir", str(bench.core.path.parent), "--child-json", str(path)],
                             capture_output=True, text=True, timeout=300, cwd=str(ROOT), check=False, env=store)
        record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    after = record.get("after") or {}
    validation = record.get("validation") or {}
    return {**(after.get("facts") or {}), "exit_code": run.returncode,
            "unexplained": [validation.get("unexplained_errors"), validation.get("unexplained_warnings")],
            "error": record.get("error") or after.get("error") or (run.stderr[-2000:] if run.returncode else "")}


def _prepared(bench: Bench, checks: dict, facts: dict, name: str, control: str | None, store: dict[str, str]) -> None:
    """The list compiled by a process of its own (``_prepare``), then looked for by a program started after it."""
    salt, refused = _new_salt(), _refused(bench)
    wanted = [*_listed(bench), *(entry for entry, _reason in refused.values())]
    packs = sorted({pack for listed in wanted for pack in listed.packs})
    with tempfile.TemporaryDirectory(prefix="srpss_prepare_") as folder:
        asked, answered = Path(folder) / "asked.json", Path(folder) / "answered.json"
        asked.write_text(json.dumps({
            "module_dir": str(bench.core.path.parent), "salt": salt, "control": control,
            "packs": [base64.b64encode(pack).decode() for pack in packs],
            "recipes": [[base64.b64encode(key).decode(), base64.b64encode(recipe).decode(),
                         [packs.index(pack) for pack in held]] for key, recipe, held in wanted]}), encoding="utf-8")
        started = time.monotonic()
        run = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--prepare", str(asked), str(answered)],
                             capture_output=True, text=True, timeout=300, cwd=str(ROOT), check=False, env=store)
        seconds = round(time.monotonic() - started, 2)
        answer = json.loads(answered.read_text(encoding="utf-8")) if answered.exists() else {}
    facts[name] = {"seconds": seconds, "exit_code": run.returncode, "stderr": run.stderr[-2000:], **answer}
    checks[f"{name}_ends_in_order"] = run.returncode == 0 and answer.get("closed") is True
    answers = answer.get("recipes") or []
    made = answers[:len(wanted) - len(refused)]
    checks[f"{name}_makes_every_recipe"] = bool(made) and all(recipe["state"] == "made" for recipe in made)
    checks[f"{name}_under_the_validation_layer"] = answer.get("unexplained") == [0, 0]
    skipped, reasons = {}, {}
    _judge_skipped(skipped, reasons, refused, answers[len(made):])
    checks |= {f"{name}_{key}": value for key, value in skipped.items()}
    checks[f"{name}_answers_for_each"] = len(answers) == len(wanted)
    with _program(bench, f"beside {name}") as window:
        _drawn_status(bench, window)
        device = window.host.state()["device"]["vk_device"]
        facts[f"{name}_head"] = bench.core.pipelines.head(device)
    checks[f"{name}_is_told_the_same_head"] = bool(answer.get("head")) and answer["head"] == facts[f"{name}_head"]
    then = _started_after(bench, salt, store)
    checks[f"{name}_and_the_program_after_it_end_well"] = (then["exit_code"] == 0 and not then["error"]
                                                           and then["unexplained"] == [0, 0])
    _judge_found(checks, facts, name, sum(recipe["ms"] for recipe in made), then)


def round_prepare(bench: Bench) -> dict:
    checks, facts = {}, {}
    _ensure_recipes(bench)
    with tempfile.TemporaryDirectory(prefix="srpss_store_", ignore_cleanup_errors=True) as folder:
        _prepared(bench, checks, facts, "a_process", None, _own_store(folder))
        _prepared(bench, checks, facts, "one_queue", ONE_QUEUE, _own_store(folder))
    return verdict(checks, facts)


def _round_after(bench: Bench, salt: int) -> dict:
    """The one round of the program ``_started_after`` starts."""
    return verdict({"drawn": True}, _drawn_after(bench, salt))


def round_absent(bench: Bench) -> dict:
    checks, facts = {}, {}
    _ensure_recipes(bench)
    kinds = [bench.core.pipelines.facts(listed.recipe)["kind"] for listed in _listed(bench)]
    checks["the_control_is_there"] = bool(bench.core.module.stage_control(NO_MESH, True))
    try:
        with _program(bench, "no mesh shaders", mesh=None) as run:
            _drawn_status(bench, run)
            taken, facts["refusal"] = bench.core.pipelines.submit(_listed(bench))
            checks["a_running_window_takes_it"] = taken is not None
            if taken is None:
                return verdict(checks, facts)
            deadline = time.monotonic() + DRAWN_TIMEOUT_S
            while (state := taken.state())["left"] and time.monotonic() < deadline:
                time.sleep(0.004)
            taken.drop()
    finally:
        bench.core.module.stage_control(NO_MESH, False)
    facts["recipes"] = [dict(recipe, kind=kind) for recipe, kind in zip(state["recipes"], kinds)]
    checks["the_mesh_recipes_are_skipped"] = kinds.count("mesh") >= 3 and {
        recipe["state"] for recipe, kind in zip(state["recipes"], kinds) if kind == "mesh"} == {"skipped"}
    checks["the_others_are_made"] = {
        recipe["state"] for recipe, kind in zip(state["recipes"], kinds) if kind != "mesh"} == {"made"}
    return verdict(checks, facts)


def _capabilities(code: bytes) -> set[int]:
    words = struct.unpack(f"<{len(code) // 4}I", code)
    found, at = set(), 5
    while at + 1 < len(words) and words[at] == (2 << 16 | 17):
        found.add(words[at + 1])
        at += 2
    return found


def round_capabilities(bench: Bench) -> dict:
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    checks, facts = {}, {}
    asked: dict[int, str] = {}
    counted = 0
    for folder in (ROOT / "widgets", ROOT / "rendering"):
        for path in sorted((*folder.rglob("*.qsb"), *folder.rglob("*.spv"))):
            data = path.read_bytes()
            codes = [data]
            if path.suffix == ".qsb":
                shader = QShader.fromSerialized(QByteArray(data))
                codes = [bytes(shader.shader(key).shader().data()) for key in shader.availableShaders()
                         if key.source() == QShader.Source.SpirvShader]
            counted += 1
            for code in codes:
                asked |= {capability: path.name for capability in _capabilities(code) if capability not in asked}
    with _program(bench, "capabilities") as run:
        _drawn_status(bench, run)
        device = json.loads(bench.core.module.vulkan_device_facts(int(run.host.state()["device"]["vk_device"])))
    held = {int(capability) for capability in device.get("spirv_capabilities") or []}
    facts.update(shaders=counted, asked={str(k): v for k, v in sorted(asked.items())}, held=sorted(held))
    checks["every_capability_the_shipped_shaders_ask_for"] = counted > 100 and set(asked) <= held
    return verdict(checks, facts)


# ------------------------------------------------------------------------------------------ the process with a device

def _prepare(asked_path: Path, answered: Path) -> int:
    """What a preparer does: an instance, a device, one recipe after the other, and nothing of Qt Quick."""
    import vk_validation
    from PySide6.QtGui import QGuiApplication

    asked = json.loads(asked_path.read_text(encoding="utf-8"))
    app = QGuiApplication([sys.argv[0]])
    from rendering.native import load

    core = load(Path(asked["module_dir"]))
    record: dict = {"instance": bool(core.vulkan_instance(validation=True).get("ok"))}
    if asked["control"]:
        core.module.stage_control(asked["control"], True)
    core.pipelines.salt(asked["salt"])
    packs = [base64.b64decode(pack) for pack in asked["packs"]]
    with core.pipelines.preparer() as preparer:
        record["head"] = preparer.head
        record["recipes"] = [preparer.prepare(Listed(base64.b64decode(key), base64.b64decode(recipe),
                                                     [packs[index] for index in held]))._asdict()
                             for key, recipe, held in asked["recipes"]]

    record["askers"] = core.pipelines.state()["askers"]
    teardown = core.destroy_vulkan_instance()
    summary = vk_validation.validation_summary(teardown.pop("messages", {}))
    record["unexplained"] = [summary["unexplained_errors"], summary["unexplained_warnings"]]
    record["closed"] = teardown.get("ok") is True and core.live_hosts() == 0
    answered.write_text(json.dumps(record, default=str), encoding="utf-8")
    del app
    return 0


# ------------------------------------------------------------------------------------------------------------- the run

VULKAN = ("vulkan",)
HARNESS = round_harness.Harness(
    script=Path(__file__).resolve(), doc=__doc__, title="PIPELINE DOOR", evidence="pipeline_door", bake=bake,
    rounds={"ahead": (round_ahead, VULKAN), "salt": (round_salt, VULKAN), "list": (round_list, VULKAN),
            "prepare": (round_prepare, VULKAN), "absent": (round_absent, VULKAN),
            "capabilities": (round_capabilities, VULKAN)})


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--prepare"]:
        return _prepare(Path(argv[1]), Path(argv[2]))
    if argv[:1] == ["--after"]:
        after = functools.partial(_round_after, salt=int(argv[1]))
        return round_harness.main(dataclasses.replace(HARNESS, rounds={"after": (after, VULKAN)}), argv[2:])
    return round_harness.main(HARNESS, argv)


if __name__ == "__main__":
    raise SystemExit(main())
