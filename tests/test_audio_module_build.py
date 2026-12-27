"""The audio core's build (``tools/audio_module_build.py``, ``.github/workflows/audio-module.yml``) and the refusal that
keeps the music player out of every Screensaver and Dashboard. No build, no import of the module, no device."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import sys
import types
import urllib.error
import urllib.parse
from pathlib import Path

import pytest

from core.audio import core_module
from smp.audio import loader
from tests.test_native_linux_remote_artifact import image
from tools import audio_module_build as audio
from tools import frozen_build_audit as audit
from tools import github_remote_build as remote

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "20261223_120000_000001"
COMMIT = "a" * 40
LINUX = remote.AUDIO_TARGETS["audio_module_linux"]
WORKFLOW = ROOT / ".github" / "workflows" / remote.AUDIO_WORKFLOW_FILE
SEARCH = WORKFLOW.with_name("audio-search.yml")


#: The runner's other reports, all well.
PROOFS = {"tests": {"ok": True, "tests": {"plays": {"ok": True}, "ends": {"ok": True}}},
          "judge": {"ok": True, "files": {"song.m4a": {"agrees": True}}},
          "null_sink": {"ok": True, "tests": {"plays": {"ok": True}}},
          "tests_checked": {"ok": True, "tests": {"plays": {"ok": True}}},
          "controls": {"ok": True, "controls": {"without the code": {"caught": True}}}}


def _elf(monkeypatch, needed: tuple[str, ...], **kwargs) -> bytes:
    monkeypatch.setattr("tests.test_native_linux_remote_artifact.NAMES", needed)
    return image(**kwargs)


@pytest.fixture
def built(tmp_path, monkeypatch):
    """A runner's finished Linux build: the three staged modules, a licence text, the log, the checks and the manifest."""
    root = tmp_path / "staging"
    build = tmp_path / "build"
    (build / audio.LICENCES_DIR).mkdir(parents=True)
    for name in audio.modules(LINUX).values():
        (build / Path(name).name).write_bytes(_elf(monkeypatch, ("libstdc++.so.6", "libc.so.6")))
    (build / audio.LICENCES_DIR / "codec.txt").write_text("licence", encoding="utf-8")
    audio.stage(root, build, LINUX)
    contract = audio.contract(lambda name: (ROOT / name).read_text(encoding="utf-8"))
    files = {kind: root / "release" / name for kind, name in audio.modules(LINUX).items()}
    checks = {kind: {"ok": True, "checks": {"loads": True, **dict.fromkeys(audio.SAYS[kind], True)},
                     "module_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                     "runtime_info": {"module": audio.MODULES[kind], "abi": contract["native_abi"], "platform": "linux",
                                      "py_limited_api": contract["py_limited_api"], "architecture": "x86_64",
                                      "compiler": {"id": "gcc", "version": 110400}}}
              for kind, file in files.items()}
    logs = root / "logs"
    logs.mkdir()
    (logs / f"{LINUX.key}_build_{TOKEN}.log").write_text("compiled", encoding="utf-8")
    for kind, report in {**PROOFS, **checks}.items():
        (logs / f"{LINUX.key}_{kind}_{TOKEN}.json").write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(remote, "audio_contract_at_commit", lambda *_args: contract)
    monkeypatch.setattr(remote, "_git", lambda *_args: COMMIT)
    (root / "versioning.py").write_text('APP_VERSION = "1.2.3"\n', encoding="utf-8")
    manifest = remote.build_manifest(root, LINUX.key, commit=COMMIT, token=TOKEN, run_id="42", run_attempt="1")
    (root / remote.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    def validate(**changes):
        return remote.validate_staging(root, LINUX.key, **{
            "commit": COMMIT, "version": "1.2.3", "token": TOKEN, "audio_contract": contract,
            "expected_run_id": "42", "expected_run_attempt": "1", **changes})

    validate.root, validate.contract, validate.files, validate.checks = root, contract, files, checks
    return validate


def _rewrite(built, *, modules: dict[str, bytes] | None = None, reports: dict | None = None, **fields) -> None:
    """Alter the finished build consistently: files, their hashes and the manifest agree, only the fact differs."""
    manifest = json.loads((built.root / remote.MANIFEST_NAME).read_text(encoding="utf-8"))
    for kind, data in (modules or {}).items():
        built.files[kind].write_bytes(data)
    for kind, report in (reports or {}).items():
        (built.root / "logs" / f"{LINUX.key}_{kind}_{TOKEN}.json").write_text(json.dumps(report), encoding="utf-8")
    for name in manifest["files"]:
        data = (built.root / name).read_bytes()
        manifest["files"][name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    manifest.update(fields)
    (built.root / remote.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")


def test_a_whole_checked_build_of_the_commit_is_accepted_with_its_licences(built):
    manifest = built()
    assert manifest["native_abi"] == built.contract["native_abi"]
    for file in built.files.values():                                       # each module, and the notices beside it
        folder = file.relative_to(built.root).parent.as_posix()
        assert {f"{folder}/{file.name}", f"{folder}/licences/codec.txt"} <= set(manifest["files"])


def test_another_commit_abi_or_run_is_refused(built):
    for changes in ({"commit": "b" * 40}, {"expected_run_id": "43"}, {"expected_run_attempt": "2"},
                    {"expected_run_id": None}, {"audio_contract": None},
                    {"audio_contract": {**built.contract, "native_abi": built.contract["native_abi"] + 1}}):
        with pytest.raises(remote.RemoteBuildError):
            built(**changes)


@pytest.mark.parametrize("kind", audio.SAYS)
def test_a_failed_check_or_a_check_of_another_file_is_refused(built, kind):
    good = built.checks[kind]
    other = next(report for name, report in built.checks.items() if name != kind)
    for check in ({**good, "ok": False}, {**good, "checks": {}},
                  {**good, "checks": {**good["checks"], "another ABI is refused": False}},
                  *({**good, "checks": {name: True for name in good["checks"] if name != said}} for said in audio.SAYS[kind]),
                  {**good, "runtime_info": other["runtime_info"]},
                  {**good, "module_sha256": "0" * 64}, {"ok": True}):
        _rewrite(built, reports={kind: check})
        with pytest.raises(remote.RemoteBuildError):
            built()
    _rewrite(built, reports={kind: good})
    built()                                                                 # the control: put back, it passes again


def test_a_build_whose_tests_judge_or_controls_did_not_all_pass_is_refused(built):
    for kind, part, field in (("tests", "tests", "ok"), ("judge", "files", "agrees"), ("null_sink", "tests", "ok"),
                              ("tests_checked", "tests", "ok"), ("controls", "controls", "caught")):
        good = PROOFS[kind]
        for bad in ({**good, "ok": False}, {**good, part: {}}, {**good, part: {**good[part], "one more": {field: False}}},
                    {"ok": True}):
            _rewrite(built, reports={kind: bad})
            with pytest.raises(remote.RemoteBuildError):
                built()
        _rewrite(built, reports={kind: good})
    built()                                                                 # the control: all put back, it passes again


def test_a_file_the_judge_cannot_fetch_is_asked_for_again_and_another_one_is_refused(monkeypatch, tmp_path):
    """The server of such files is sometimes too busy for minutes. Without them a build is red although nothing is wrong."""
    monkeypatch.setitem(sys.modules, "av", types.ModuleType("av"))      # GitHub's runner has it, this machine does not
    spec = importlib.util.spec_from_file_location("judge_files_here", ROOT / "native" / "audio" / "judge_files.py")
    judge_files = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, judge_files)
    spec.loader.exec_module(judge_files)
    pinned = {name: {"sha256": hashlib.sha256(name.encode()).hexdigest(), "judge": "same"} for name in ("busy", "changed", "gone", "there")}
    pinned["there"]["references"] = {"its sound": hashlib.sha256(b"its sound").hexdigest()}
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"sources": [{"from": "https://example.test/", "files": pinned}]}), encoding="utf-8")
    asked: list[str] = []

    def answer(request, timeout):
        name = urllib.parse.unquote(request.full_url.rsplit("/", 1)[1])
        asked.append(name)
        if name == "gone" or (name == "busy" and asked.count(name) < 5):
            raise urllib.error.HTTPError(request.full_url, 503, "too busy", None, None)
        return io.BytesIO(b"something else" if name == "changed" else name.encode())

    monkeypatch.setattr(judge_files, "OUTSIDE", outside)
    monkeypatch.setattr(judge_files.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(judge_files.urllib.request, "urlopen", answer)
    maker = types.SimpleNamespace(folder=tmp_path, only="", files=[], problems=[], absent=[])
    judge_files.fetch_outside(maker)
    assert sorted(file.name for file in maker.files) == ["busy", "there"]
    assert [file.references for file in maker.files if file.name == "there"] == [[tmp_path / "its sound"]]
    # Another file than the pinned one is always a failure. A server that says nothing is one in this core's own builds only.
    assert [problem.split(":")[0] for problem in maker.problems] == ["changed"]
    assert [problem.split(":")[0] for problem in maker.absent] == ["gone"]
    assert (asked.count("there"), asked.count("changed"), asked.count("busy")) == (1, 1, 5)


def test_both_systems_bring_the_judges_report_and_each_its_own():
    for target in remote.AUDIO_TARGETS.values():
        assert f"{target.key}_judge_{TOKEN}.json" in target.report_names(TOKEN)
        for kind, linux in (("null_sink", True), ("controls", True), ("listing", False)):
            assert (f"{target.key}_{kind}_{TOKEN}.json" in target.report_names(TOKEN)) == (target.key.endswith("linux") == linux)


@pytest.fixture
def controls(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    import controls

    return controls


def test_every_control_names_code_that_is_there_and_a_test_that_exists(controls):
    """Read from the sources, nothing is compiled. The runner takes each piece out and lets the test fail."""
    table = json.loads(controls.TABLE.read_text(encoding="utf-8"))
    assert table and controls.problems(table) == []
    broken = [{**table[0], "code": "code that is nowhere"}, {**table[0], "test": "no_such_test"}]
    assert len(controls.problems(broken)) == 3                              # both, and the name used twice


def test_what_several_machines_have_tried_is_one_whole_list_or_none(controls, tmp_path):
    table = json.loads(controls.TABLE.read_text(encoding="utf-8"))
    machines = [int(one) for one in re.search(r"^        part: \[(.+)\]$", WORKFLOW.read_text(encoding="utf-8"), re.MULTILINE)[1].split(",")]
    assert machines == list(range(1, len(machines) + 1)) and len(machines) > 1

    def verdict(spoil=lambda parts: None) -> tuple[int, dict]:
        parts = [{"ok": True, "controls": {entry["name"]: {"caught": True} for entry in controls.share(table, one, len(machines))}}
                 for one in machines]
        spoil(parts)
        files = [tmp_path / f"part_{i}.json" for i in range(len(parts))]
        for file, part in zip(files, parts):
            file.write_text(json.dumps(part), encoding="utf-8")
        code = controls.merge(files, tmp_path / "all.json")
        return code, json.loads((tmp_path / "all.json").read_text(encoding="utf-8"))

    code, whole = verdict()
    assert code == 0 and whole["ok"] and list(whole["controls"]) == [entry["name"] for entry in table]
    first = table[0]["name"]
    for spoil in (lambda parts: parts.pop(),                                                # a machine that never answered
                  lambda parts: parts[0]["controls"].pop(first),                            # one it has left out
                  lambda parts: parts[1]["controls"].update({first: {"caught": True}}),     # one that was tried twice
                  lambda parts: parts[0]["controls"].update({first: {"caught": False}}),
                  lambda parts: parts[0]["controls"].update({"of another table": {"caught": True}})):
        code, spoiled = verdict(spoil)
        assert code == 1 and not spoiled["ok"]


#: The systems' and the compilers' own headers. Every other one is a library's and stays in the folder of its codec.
SYSTEM_HEADERS = {"windows.h", "sddl.h", "dirent.h", "fcntl.h", "sys/eventfd.h", "sys/file.h", "sys/mman.h", "sys/stat.h", "unistd.h",
                  "dlfcn.h", "Python.h", "emmintrin.h"}
#: What reaches a sound device, each in the one file that may.
DEVICE_HEADERS = {
    "device/wasapi.cpp": {"mmreg.h", "objbase.h", "propidl.h", "audioclient.h", "avrt.h", "mmdeviceapi.h", "propsys.h"},
    "device/pulse.cpp": {"pthread.h", "sched.h", "sys/time.h", "pulse/pulseaudio.h"},
}
LIBRARY_HEADERS = {"flac": "FLAC/", "mp3": "minimp3", "opus": "opus", "vorbis": "vorbis/", "wavpack": "wavpack"}


def _strays(sources: Path) -> list[str]:
    """Includes of a library outside its own codec's folder, or of one the product does not have at all."""
    found = []
    for path in sorted(sources.rglob("*")):
        if path.suffix not in (".h", ".cpp"):
            continue
        parts = path.relative_to(sources).parts
        own = LIBRARY_HEADERS.get(parts[1]) if parts[0] == "codecs" and len(parts) > 2 else None
        known = SYSTEM_HEADERS | DEVICE_HEADERS.get("/".join(parts), set())
        for name in re.findall(r"^\s*#\s*include\s*<([^>]+\.h)>", path.read_text(encoding="utf-8"), re.MULTILINE):
            if name not in known and not (own and name.startswith(own)):
                found.append(f"{'/'.join(parts)}: {name}")
    return found


def test_no_library_is_seen_outside_the_folder_of_its_codec(tmp_path):
    assert _strays(ROOT / "native" / "audio" / "src") == []
    for place, header in (("engine/deck.cpp", "FLAC/stream_decoder.h"), ("codecs/codec.h", "opus.h"),
                          ("codecs/mp3/mp3_codec.cpp", "mpg123.h"), ("containers/ogg_file.cpp", "ogg/ogg.h"),
                          ("device/device_output.cpp", "audioclient.h"), ("engine/engine.cpp", "pulse/pulseaudio.h")):
        source = tmp_path / place
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(f"#include <vector>\n#include <{header}>\n", encoding="utf-8")
        assert _strays(tmp_path) == [f"{place}: {header}"]                  # the control: planted, it is found
        source.unlink()


@pytest.mark.parametrize("kind", audio.SAYS)
def test_a_module_that_needs_more_than_the_system_has_is_refused(built, monkeypatch, kind):
    for data, reason in ((_elf(monkeypatch, ("libc.so.6", "libavcodec.so.61")), "libavcodec"),
                         (_elf(monkeypatch, ("libc.so.6",), version="GLIBC_2.38"), "GLIBC_2.38"),
                         (_elf(monkeypatch, ("libc.so.6",), runpath="/home/runner/lib"), "search path"),
                         (b"no library at all", "no linux-x86_64 library")):
        _rewrite(built, modules={kind: data},
                 reports={kind: {**built.checks[kind], "module_sha256": hashlib.sha256(data).hexdigest()}})
        with pytest.raises(remote.RemoteBuildError, match=reason):
            built()


def test_a_windows_module_may_import_only_what_every_windows_has(monkeypatch, tmp_path):
    module = tmp_path / "m.pyd"
    monkeypatch.setattr(audio, "read_imports", lambda _path: {"kernel32.dll": (), "python3.dll": ()})
    assert audio.file_problems(module, "windows-x86_64") == []
    monkeypatch.setattr(audio, "read_imports", lambda _path: {"kernel32.dll": (), "msvcp140.dll": ()})
    assert audio.file_problems(module, "windows-x86_64") == ["it needs msvcp140.dll"]
    monkeypatch.undo()
    module.write_bytes(b"no library at all")
    assert audio.file_problems(module, "windows-x86_64")


def test_the_module_and_its_loader_speak_the_same_abi():
    assert audio.contract(lambda name: (ROOT / name).read_text(encoding="utf-8"))["native_abi"] == core_module.EXPECTED_ABI


def test_the_targets_are_their_own_and_place_the_module_where_the_loader_looks():
    from tools import build_runner

    assert not set(remote.AUDIO_TARGETS) & (set(remote.TARGETS) | set(remote.MODULE_TARGETS))
    offered = {job.key for mode in ("github", "venv", "normal") for job in build_runner.jobs_for_mode(mode, ROOT)}
    assert not offered & set(remote.AUDIO_TARGETS)
    # Of the three only the app's own sounds are in a product.
    for target in remote.TARGETS.values():
        assert not {Path(name).name for name in target.artifacts} & {f"{name}.pyd" for name in loader.FOLDERS}
        assert f"app_sound/{core_module.APP_SOUND}.pyd" in target.artifacts
    looked = {**loader.FOLDERS, core_module.APP_SOUND: core_module.app_sound_folder().relative_to(ROOT).as_posix()}
    assert set(audio.MODULES.values()) == set(looked)
    placed = {f"release/{file}" for target in remote.AUDIO_TARGETS.values() for file in audio.modules(target).values()}
    for name, folder in looked.items():
        assert any(file.startswith(f"{folder}/{name}") for file in placed)
    for target in remote.AUDIO_TARGETS.values():
        assert {str(Path(file).parent.as_posix()) for file in audio.modules(target).values()} == set(target.payload_dirs)
        assert f"target={target.key}" in target.dispatch_inputs(COMMIT, TOKEN)


@pytest.mark.parametrize("damage", ["none", "another run", "another commit", "another file"])
def test_a_product_gets_the_one_module_of_this_runs_audio_build_and_never_the_players(built, tmp_path, monkeypatch, damage):
    monkeypatch.setattr(remote, "audio_contract_at_commit", lambda *_args: built.contract)
    checkout = tmp_path / "checkout"
    (checkout / "release/linux/app_sound").mkdir(parents=True)
    (checkout / "release/linux/app_sound/stale.so").write_bytes(b"x")
    (checkout / "versioning.py").write_text('APP_VERSION = "1.2.3"\n', encoding="utf-8")
    if damage == "another file":
        built.files["app"].write_bytes(b"planted")
    wanted = ("b" * 40 if damage == "another commit" else COMMIT, TOKEN, "43" if damage == "another run" else "42")
    if damage != "none":
        with pytest.raises(remote.RemoteBuildError):
            remote.place_app_sound(checkout, built.root, *wanted, LINUX.key)
        assert (checkout / "release/linux/app_sound/stale.so").is_file()
        return
    placed = remote.place_app_sound(checkout, built.root, *wanted, LINUX.key)
    names = {path.relative_to(checkout / "release/linux").as_posix() for path in placed}
    assert names == {"app_sound/_srpss_app_sound.abi3.so", "app_sound/licences/codec.txt", f"app_sound/{remote.MANIFEST_NAME}"}
    assert [path.name for path in (checkout / "release/linux").iterdir()] == ["app_sound"]


def _block(text: str, head: str) -> str:
    """The lines indented under the first line that starts with ``head``."""
    lines = text[text.index("\n" + head) + 1:].splitlines()
    depth = len(lines[0]) - len(lines[0].lstrip())
    inside = []
    for line in lines[1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= depth:
            break
        inside.append(line)
    return "\n".join(inside)


def _by_hand_and_pinned(text: str, *others: str) -> None:
    assert re.findall(r"^  (\w+):", _block(text, "on:"), re.MULTILINE) == ["workflow_dispatch", *others]
    assert _block(text, "permissions:").strip() == "contents: read"
    # A workflow input reaches a script only through the environment, never as text inside it; every action is pinned.
    scripts = re.findall(r"^        run: .*\n(?:(?: {9,}.*)?\n)*", text, re.MULTILINE)
    assert len(scripts) > 4 and not any("${{" in script for script in scripts)
    uses = re.findall(r"uses: (\S+)", text)
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", name) for name in uses)


def test_the_workflow_is_started_by_hand_or_by_a_product_and_builds_exactly_the_targets():
    text = WORKFLOW.read_text(encoding="utf-8")
    _by_hand_and_pinned(text, "workflow_call")
    options = re.search(r"options: \[(.+)\]", text)[1]
    assert {name.strip() for name in options.split(",")} == {*remote.AUDIO_TARGETS, "apple_files"}
    title = re.search(r"^run-name: (.+)$", text, re.MULTILINE)[1]
    for target in remote.AUDIO_TARGETS.values():
        assert (title.replace("${{ inputs.target }}", target.key).replace("${{ inputs.token }}", TOKEN)
                == f"SRPSS native {target.source} ({target.key}-{TOKEN})")
    others = {path.name: path.read_text(encoding="utf-8") for path in WORKFLOW.parent.glob("*.yml") if path not in (WORKFLOW, SEARCH)}
    assert others and not any("native/audio" in other for other in others.values())
    # A product calls all of it, for its own system. A foreign server that does not answer stops the core's own builds, which
    # have no such input, and no product.
    callers = {name: re.search(rf"uses: \./\.github/workflows/{WORKFLOW.name}\n    with:\n(?:      .+\n)*?      target: (\w+)\n", other)
               for name, other in others.items() if WORKFLOW.name in other}
    assert {name: found and found[1] for name, found in callers.items()} == {
        "windows-build.yml": "audio_module", "linux-build.yml": "audio_module_linux"}
    called, by_hand = text.split("  workflow_call:\n")[1].split("\npermissions:")[0], text.split("  workflow_call:\n")[0]
    assert "      product:\n" in called and "        default: true" in called and "product:" not in by_hand
    assert "ABSENT: ${{ inputs.product && '--absent-allowed' || '' }}" in text and text.count("--absent-allowed") == 1
    # What is downloaded comes from the last job, which waits for both of the others and fails with them.
    last = _block(text, "  finish:")
    assert "needs: [build, controls]" in last and "needs.build.result == 'success'" in last
    assert "controls.py --merge" in last and "name: srpss-${{ inputs.target }}\n" in last
    assert text.count("name: srpss-${{ inputs.target }}\n") == 1


@pytest.fixture
def search(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native" / "audio"))
    import search

    return search


def test_the_search_that_learns_knows_every_kind_of_file_and_hands_out_only_what_fails(search):
    text = SEARCH.read_text(encoding="utf-8")
    _by_hand_and_pinned(text)
    kinds = [name.strip() for name in re.search(r"options: \[(.+)\]", text)[1].split(",")]
    assert kinds == ["all", *search.FORMATS] and json.loads(re.search(r"'kinds=(\[.+\])'", text)[1]) == list(search.FORMATS)
    # The folders into which the tests put what the search begins with are named by the codec.
    codecs = (ROOT / "native/audio/src/codecs/codec.h").read_text(encoding="utf-8")
    assert [name.strip().lower() for name in re.search(r"enum class CodecId .*?\{(.+?)\}", codecs)[1].split(",")] == list(search.FORMATS)
    support = (ROOT / "native/audio/tests/support.h").read_text(encoding="utf-8")
    assert re.findall(r'"(\w+)"', re.search(r"kFolders\[\] = \{(.+)\}", support)[1]) == list(search.FORMATS)
    # Every test that damages files by chance gives its files, so a new kind of file cannot be forgotten.
    damaging = set()
    for path in (ROOT / "native/audio/tests").glob("*_test.cpp"):
        for one in re.split(r"^TEST\(", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
            if re.search(r"\bsurvive\(", one):
                damaging.add(one[:one.index(")")])
    assert damaging == set(search.TESTS)
    # What leaves the machines: the program for the next job, and what fails.
    assert re.findall(r"^ +name: (parts-\S+|failing-.+)$", text, re.MULTILINE) == ["parts-search", "parts-search", "failing-${{ matrix.kind }}"]
    assert text.count("actions/upload-artifact@") == 2


def test_the_search_ends_before_the_machine_is_taken_away_and_saves_what_it_has(search):
    text = SEARCH.read_text(encoding="utf-8")
    job = text[text.index("\n  search:"):]
    longest = int(re.search(r"10#\$MINUTES <= (\d+)", text)[1])
    all_of_it, its_own = (int(one) for one in re.findall(r"^ +timeout-minutes: (\d+)", job, re.MULTILINE))
    # One more file may have begun in each of the three when its time is over.
    assert longest + 2 * search.MINUTES_AFTER + 3 * 2 * search.SECONDS_OF_A_FILE / 60 < its_own <= all_of_it - 10
    # Saved and handed out however the search has ended: a step that is stopped counts as failed, a job as cancelled.
    behind = job[job.index("id: search\n"):]
    assert re.findall(r"^ +if: (.+)$", behind, re.MULTILINE) == ["${{ always() && steps.search.outcome != 'skipped' }}"] * 2


def test_the_search_builds_only_what_lies_on_a_branch_of_this_repository():
    """GitHub finds a commit of anybody's copy by its number here, too."""
    build = SEARCH.read_text(encoding="utf-8").split("\n  search:")[0]
    check = build.index('for-each-ref --contains "$COMMIT" refs/heads')
    assert check < build.index("uses: actions/checkout@") and "exit 1" in build[check:build.index("exit 1", check) + 6]


@pytest.mark.parametrize("what, code, tried, kept, fails, merged, wrong", [
    ("all is well", 0, 900, True, False, 0, ""),
    ("a file fails", 77, 900, True, True, 0, "a cause"),
    ("the program does not start", 1, 0, True, False, 0, "no file says why"),
    ("it stops by itself", 1, 900, True, False, 0, "no file says why"),
    ("nothing was tried", 0, 0, True, False, 0, "tried no file"),
    ("nothing is kept", 0, 900, False, False, 0, "nothing is kept"),
    ("what is kept cannot be made fewer", 0, 900, True, False, 1, "could not be made fewer"),
])
def test_a_run_that_has_not_searched_is_no_success(search, tmp_path, monkeypatch, capsys, what, code, tried, kept, fails, merged, wrong):
    folders = {name: tmp_path / name for name in ("starts", "kept", "failing")}
    (folders["starts"] / "flac").mkdir(parents=True)
    (folders["starts"] / "flac" / "one").write_bytes(b"12")

    def searching(command):
        assert command[-2:] == [str(folders["kept"]), str(folders["starts"] / "flac")]
        if kept:
            for name in ("new", "same"):
                (folders["kept"] / name).write_bytes(b"123")
        if fails:
            found = next(word for word in command if word.startswith("-artifact_prefix=")).split("=", 1)[1]
            Path(found + "crash-1").write_bytes(b"1")
        return code, tried

    def merging(command, **_):
        if kept and not merged:
            (Path(command[-2]) / "new").write_bytes((Path(command[-1]) / "new").read_bytes())
        return search.subprocess.CompletedProcess(command, merged, "", "it stopped")

    monkeypatch.setattr(search, "_search", searching)
    monkeypatch.setattr(search, "_ask", lambda program, file: ("a cause", "all of it"))
    monkeypatch.setattr(search.subprocess, "run", merging)
    assert search.run(tmp_path / "program", "flac", folders["starts"], folders["kept"], folders["failing"], 1, 2) == (1 if wrong else 0), what
    assert wrong in capsys.readouterr().out
    # What is kept is made fewer, or all of it stays; and only what fails is left to be handed out.
    assert {file.name for file in folders["kept"].iterdir()} == (set() if not kept else {"new"} if not merged else {"new", "same"})
    assert [file.name for file in folders["failing"].iterdir()] == (["01"] if fails else [])


def test_the_search_shows_what_its_program_says_and_counts_what_it_has_tried(search, capsys):
    says = "import sys; print('#7: cov: 3 ft: 4\\nINFO: #99 of them\\n#1200: cov: 5 ft: 6\\nover', file=sys.stderr); sys.exit(3)"
    assert search._search([sys.executable, "-c", says]) == (3, 1200)
    assert capsys.readouterr().out.splitlines()[-1] == "over"


def test_the_search_sorts_as_long_as_there_is_time_and_the_slow_files_last(search, tmp_path, monkeypatch):
    files = []
    for name, size in (("timeout-a", 1), ("crash-b", 9), ("crash-c", 5), ("oom-d", 7)):
        files.append(tmp_path / name)
        files[-1].write_bytes(b"1" * size)
    asked = []
    monkeypatch.setattr(search, "_ask", lambda program, file: asked.append(file.name) or (f"cause of {file.name}", ""))
    assert len(search.sort_out(tmp_path, files, tmp_path / "all", 1)) == 4 and asked == ["crash-c", "oom-d", "crash-b", "timeout-a"]
    # Without time nothing is asked any more, but what there is is told and handed out all the same.
    asked.clear()
    told = search.sort_out(tmp_path, files, tmp_path / "none", 1, minutes=0)
    assert not asked and told == [f"01: 4 files: {search.NOT_ASKED}"] and (tmp_path / "none" / "01" / "file").read_bytes() == b"1" * 5


def test_the_search_sorts_what_it_has_found_by_its_cause(search):
    """Control: other numbers are the same cause, another place in the code is another one."""
    def stopped(size: int, place: str) -> str:
        return (f"INFO: Seed: {size}\n==7==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x{size:x}\n"
                f"    #0 0x5ac250c76aa1 in read /w/native/audio/{place}\n    #1 0x1 in LLVMFuzzerTestOneInput /w/native/audio/tests/search/main.cpp:90\n")

    one, two = search.said(stopped(17, "src/containers/mp4_file.cpp:402:11")), search.said(stopped(99, "src/containers/mp4_file.cpp:402:11"))
    assert one[0] == two[0] and "src/containers/mp4_file.cpp:402" in one[0] and one[1].startswith("==7==ERROR")
    assert search.said(stopped(17, "src/containers/ogg_file.cpp:12:1"))[0] != one[0]
    assert search.said("Running\nWRONG: behind a jump to frame 12 frame 40 is another one\n")[0] == "WRONG: behind a jump to frame N frame N is another one"
    assert search.said("Executed file in 3 ms\n")[0] == "nothing any more"
    # What is undefined names its place itself; the way there may begin elsewhere.
    undefined = ("/w/build/libraries_searched_work/flac/src/libFLAC/fixed.c:594:44: runtime error: index 17 out of bounds\n"
                 "    #0 0x5 in read /w/build/libraries_searched_work/flac/src/libFLAC/other.c:3:1\n")
    assert search.said(undefined)[0] == "index N out of bounds flac/src/libFLAC/fixed.c:594"


# ------------------------------------------------------------------------------------- the player stays out of products

def _report(folder: Path, *elements: str) -> Path:
    path = folder / "nuitka-report.xml"
    path.write_text("<nuitka-compilation-report>\n"
                    '<module name="core.smp" source_path="${cwd}/core/smp.py" />\n'
                    '<module name="numpy.core" source_path="${sys.prefix}/numpy/core/__init__.py" />\n'
                    '<data_file name="themes/Midnight.json" source="${cwd}/themes/Midnight.json" />\n'
                    + "\n".join(elements) + "\n</nuitka-compilation-report>\n", encoding="utf-8")
    return path


PLANTED = {
    "package": '<module name="smp" source_path="${cwd}/smp/__init__.py" />',
    "loader": '<module name="smp.audio.loader" source_path="${cwd}/smp/audio/loader.py" />',
    "module": '<module name="_srpss_audio_core" source_path="${cwd}/release/audio_module/_srpss_audio_core.pyd" />',
    "extension": '<included_extension name="x" dest_path="_srpss_audio_core.pyd" source_path="${cwd}/x" />',
    "library": '<included_dll name="x" dest_path="rendering/_srpss_audio_core.abi3.so" source_path="${cwd}/x" />',
    "test player": '<included_extension name="x" dest_path="_srpss_audio_listener.pyd" source_path="${cwd}/x" />',
    "test player's module": '<module name="_srpss_audio_listener" source_path="${cwd}/x" />',
    "data": '<data_file name="smp/icons/play.svg" source="${cwd}\\smp\\icons\\play.svg" />',
}


@pytest.mark.parametrize("what", PLANTED)
def test_a_product_that_contains_any_of_the_player_is_refused(tmp_path, what):
    clean = _report(tmp_path)
    audit.refuse_player(clean)                                              # the gate itself may ship
    planted = _report(tmp_path, PLANTED[what])
    with pytest.raises(ValueError, match="music player"):
        audit.refuse_player(planted)


def test_the_windows_audit_of_both_products_refuses_the_player(tmp_path, monkeypatch):
    """``verify_report`` is what both Windows workers call before they publish (``tests/test_frozen_build_audit.py``)."""
    monkeypatch.setattr(audit, "source_fingerprint", lambda _root: ("f" * 64, 1))
    monkeypatch.setattr(audit, "_REQUIRED_MODULES", frozenset())
    with pytest.raises(ValueError, match="music player"):
        audit.verify_report(tmp_path, _report(tmp_path, PLANTED["loader"]), "f" * 20)


@pytest.mark.parametrize("name", loader.FOLDERS)
def test_the_scan_of_a_finished_dashboard_refuses_the_audio_core(tmp_path, monkeypatch, name):
    """The files on disk, whatever the report says: one list in ``build_layout.ps1`` for the Windows and the Linux
    Dashboard, applied here by the Linux build's half. Control: the same folder without the file passes."""
    from tools import linux_build, linux_payload_inventory

    monkeypatch.setattr(linux_payload_inventory, "inventory", lambda _dist: {"external_soname_requirements": []})
    dist = tmp_path / "dist"
    (dist / "lib").mkdir(parents=True)
    (dist / "srpss-dashboard").write_bytes(b"")
    linux_build.assert_payload_contract(dist, tmp_path / "proof.json")
    (dist / "lib" / f"{name}.abi3.so").write_bytes(b"")
    with pytest.raises(ValueError, match=name):
        linux_build.assert_payload_contract(dist, tmp_path / "proof.json")
