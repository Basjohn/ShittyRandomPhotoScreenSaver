"""Build Runner's GitHub Remote builds (tools/github_remote_build.py, .github/workflows/windows-build.yml).

Nothing here builds, dispatches or contacts GitHub: the GitHub CLI is a recorded fake, git runs on throwaway
repositories, and the release tree is a temporary directory. The contracts proven: the workflow builds exactly the
requested commit with the canonical workers; a download is published only when it is the requested commit's whole,
unaltered build; any failure keeps the previous payload; a stop cancels the real runs; installers package only
validated builds whose repository inputs equal the built commit."""
from __future__ import annotations

import json
import queue
import re
import shutil
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tools import build_runner
from tools import github_remote_build as remote

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "20261108_120000_000001"
FIXTURE_QT = "7.8.9"                  # the fixture repository's pin (the carried native core is checked against it)


# ------------------------------------------------------------------------------------------------- the workflow


def _workflow() -> str:
    return (ROOT / remote.WORKFLOW_PATH).read_text(encoding="utf-8")


def test_the_workflow_builds_only_the_requested_commit_with_the_canonical_workers():
    text = _workflow()
    triggers = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch:" in triggers and "push:" not in triggers and "pull_request" not in triggers
    for name in ("target", "commit", "token"):
        assert re.search(rf"^      {name}:\n", triggers, re.MULTILINE), name
    assert "ref: ${{ inputs.commit }}" in text and "git rev-parse HEAD" in text     # checked out, then verified
    for script in ("scripts/venv/build_nuitka.ps1", "scripts/venv/build_nuitka_dashboard_onedir.ps1"):
        assert script in text and (ROOT / script).is_file()
    assert "tools\\github_remote_build.py manifest" in text and remote.MANIFEST_NAME in text
    assert "name: srpss-${{ inputs.target }}\n" in text
    assert {f"srpss-{key}" for key in remote.TARGETS} == {target.artifact for target in remote.TARGETS.values()}
    assert re.search(r"options:\n((?:\s+- \w+\n)+)", triggers).group(1).split() == ["-", "screensaver", "-", "dashboard"]
    assert "runs-on: windows" in text and "python-version: \"3.14\"" in text
    assert "ISCC" not in text                                                       # installers stay local


def test_the_canonical_workers_run_unattended():
    # A fresh machine or runner cannot answer Nuitka's Dependency Walker prompt; "no" is FATAL (first remote run).
    for script in ("scripts/venv/build_nuitka.ps1", "scripts/venv/build_nuitka_dashboard_onedir.ps1"):
        assert '"--assume-yes-for-downloads",' in (ROOT / script).read_text(encoding="utf-8"), script


def test_the_workflow_never_interpolates_inputs_into_scripts():
    # Inputs reach scripts only through the environment (no script injection through a crafted input).
    blocks = re.findall(r"run: \|\n((?:\s{10,}.*\n)+)", _workflow())
    assert blocks and not any("${{" in block for block in blocks)


# ------------------------------------------------------------------------------------------- git repositories


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path, version: str = "9.8.7") -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "core.autocrlf", "false")
    (root / "versioning.py").write_text(f'APP_VERSION: str = "{version}"\n', encoding="utf-8")
    (root / "scripts").mkdir()
    (root / "scripts" / "SRPSS_Dashboard_Installer.iss").write_text(
        "[Setup]\nAppVersion=1.0\nVersionInfoVersion=1.0\nAppName=x\n", encoding="utf-8")
    (root / "themes").mkdir()
    (root / "themes" / "a.srtheme").write_text("{}", encoding="utf-8")
    (root / ".gitignore").write_text("release/\nlogs/\nbuild/\n", encoding="utf-8")
    (root / "requirements.txt").write_text(f"PySide6=={FIXTURE_QT}\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "fixture")
    return root


def _carry_native(root: Path, target_key: str) -> None:
    """What the product job's place-native and frozen probe leave: the run's native core with its own manifest in
    release/<module payload>, and the probe's report (tests/test_native_module_build.py runs place-native itself)."""
    module = remote.MODULE_TARGETS[remote.TARGETS["screensaver"].native]
    pyd = root / "release" / module.primary
    pyd.parent.mkdir(parents=True, exist_ok=True)
    pyd.write_bytes(b"MZ native core")
    carried = {
        "schema": remote.MANIFEST_SCHEMA, "target": module.key, "commit": _git(root, "rev-parse", "HEAD"),
        "version": remote.parse_app_version((root / "versioning.py").read_text(encoding="utf-8")), "token": TOKEN,
        "native_source": module.source, "qt_version": FIXTURE_QT, "pyside6_version": FIXTURE_QT,
        "msvc_version": "19.51.36231", "with_quick": True,
        "files": {f"release/{module.primary}": {"bytes": pyd.stat().st_size, "sha256": remote.sha256_file(pyd)}},
    }
    (pyd.parent / remote.MANIFEST_NAME).write_text(json.dumps(carried), encoding="utf-8")
    sounds = remote.CARRIED_SOUND
    sound = root / "release" / sounds.module
    sound.parent.mkdir(parents=True, exist_ok=True)
    sound.write_bytes(b"MZ the app's sounds")
    # The module of an earlier run with the same inputs: another commit, version and token than the product's.
    (sound.parent / remote.MANIFEST_NAME).write_text(json.dumps({
        "schema": remote.MANIFEST_SCHEMA, "commit": "e" * 40, "version": "9.8.6", "token": "20261101_120000_000001",
        "target": "audio_module", "github_run_id": "77", "github_run_attempt": "1",
        "files": {f"release/{sounds.module}": {"bytes": sound.stat().st_size, "sha256": remote.sha256_file(sound)}}}),
        encoding="utf-8")
    (sound.parent / remote.IDENTITY_NAME).write_text(json.dumps({
        "native_commit": "e" * 40, "product_commit": carried["commit"], "native_run_id": "77", "native_run_attempt": "1"}),
        encoding="utf-8")
    (root / "logs").mkdir(exist_ok=True)
    products = []
    for definition in (remote.TARGETS[target_key],):
        if not (root / "release" / definition.primary).exists():
            continue
        if definition.key == "dashboard":
            packaged = root / "release/dashboard/rendering/native/_srpss_native_core.pyd"
            packaged.parent.mkdir(parents=True, exist_ok=True)
            packaged.write_bytes(pyd.read_bytes())
            (root / "release/dashboard" / sounds.packaged).parent.mkdir(parents=True, exist_ok=True)
            (root / "release/dashboard" / sounds.packaged).write_bytes(sound.read_bytes())
        for relative in (definition.primary, *definition.companions):
            runtime = "C:/Users/runneradmin/AppData/Local/SRPSS/onefile/abc"
            products.append({"artifact": "release/" + relative,
                             "artifact_sha256": remote.sha256_file(root / "release" / relative),
                             "probe": {"ok": True, "frozen": True, "module_sha256": remote.sha256_file(pyd),
                                       "checks": {"load": "ok", "module inside the build": True},
                                       "runtime_root": runtime,
                                       "module_path": runtime + "/rendering/native/_srpss_native_core.pyd"},
                             "sound": {"ok": True, "frozen": True, "module_sha256": remote.sha256_file(sound),
                                       "runtime_root": runtime, "module_path": f"{runtime}/{sounds.packaged}"}})
    (root / "logs" / _probe_report_name(target_key)).write_text(
        json.dumps({"ok": True, "frozen": True, "products": products,
                    "isolation": {"hidden": [path for one in remote.CARRIED for path in (f"release/{one.folder}", one.packaged)],
                                  "restored": True}}), encoding="utf-8")


def _probe_report_name(target_key: str) -> str:
    return remote.NATIVE_PROBE_REPORT.format(key=target_key, token=TOKEN)


def _checks(**overrides) -> dict:
    """What a product's validation is checked against beside commit, version and token: the built commit's pinned Qt
    and shader sources, for the native core it carries."""
    return {"qt_version": FIXTURE_QT, "shaders": (), **overrides}


def _publish_built(root: Path, target_key: str, *, payload: bytes = b"binary") -> None:
    target = remote.TARGETS[target_key]
    for relative in target.artifacts:
        path = root / "release" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    extra = root / "release" / target.payload_dirs[0] / "lib" / "data.bin"
    extra.parent.mkdir(parents=True, exist_ok=True)
    extra.write_bytes(b"payload-data")
    (root / "logs").mkdir(exist_ok=True)
    stem = "build_nuitka" if target_key == "screensaver" else "build_nuitka_dashboard_onedir"
    (root / "logs" / f"{stem}_{TOKEN}.log").write_text("built", encoding="utf-8")
    if target.native:
        _carry_native(root, target_key)


def _artifact(root: Path, target_key: str, into: Path) -> Path:
    """The runner side: manifest + upload layout, as the workflow produces them."""
    commit = _git(root, "rev-parse", "HEAD")
    manifest = remote.build_manifest(root, target_key, commit, TOKEN, run_id="1", run_attempt="1")
    into.mkdir(parents=True)
    (into / remote.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
    shutil.copytree(root / "release", into / "release")
    shutil.copytree(root / "logs", into / "logs")
    return into


# ------------------------------------------------------------------------------------------ manifest + validation


@pytest.mark.parametrize("target_key", sorted(remote.TARGETS))
def test_a_whole_unaltered_build_of_the_requested_commit_validates(tmp_path, target_key):
    root = _repo(tmp_path)
    _publish_built(root, target_key)
    staging = _artifact(root, target_key, tmp_path / "staging")
    commit = _git(root, "rev-parse", "HEAD")
    manifest = remote.validate_staging(staging, target_key, commit=commit, version="9.8.7", token=TOKEN, **_checks())
    assert any(name.startswith("logs/") for name in manifest["files"])          # reports travel with the payload
    assert all(f"release/{relative}" in manifest["files"] for relative in remote.TARGETS[target_key].artifacts)
    target = remote.TARGETS[target_key]
    carried = remote.MODULE_TARGETS[target.native]
    assert set(carried.payload_dirs) <= set(target.payload_dirs) and f"release/{carried.primary}" in manifest["files"]
    with pytest.raises(remote.RemoteBuildError, match="pinned Qt"):            # the carried core needs the pin
        remote.validate_staging(staging, target_key, commit=commit, version="9.8.7", token=TOKEN,
                                **_checks(qt_version=None))


@pytest.mark.parametrize("damage", ["separate_probe_only", "wrong_native", "wrong_product"])
def test_actual_product_native_proof_cannot_be_replaced_by_independent_or_stale_evidence(tmp_path, damage):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver")
    path = root / "logs" / _probe_report_name("screensaver")
    report = json.loads(path.read_text())
    if damage == "separate_probe_only":
        report.pop("products")
    elif damage == "wrong_native":
        report["products"][0]["probe"]["module_sha256"] = "0" * 64
    else:
        report["products"][0]["artifact_sha256"] = "0" * 64
    path.write_text(json.dumps(report))
    staging = _artifact(root, "screensaver", tmp_path / "staging")
    with pytest.raises(remote.RemoteBuildError, match="actual.product"):
        remote.validate_staging(staging, "screensaver", commit=_git(root, "rev-parse", "HEAD"),
                                version="9.8.7", token=TOKEN, **_checks())


@pytest.mark.parametrize("damage", ["another build's", "admitted for another", "nobody admitted it", "another file", "not its manifest's", "not tried", "did not play",
                                    "tried another", "in sight", "not installed"])
def test_a_product_carries_the_module_admitted_for_its_own_sounds_and_has_played_with_it(tmp_path, damage):
    root = _repo(tmp_path)
    _publish_built(root, "dashboard")
    module = root / "release" / remote.CARRIED_SOUND.module
    manifest, path = module.parent / remote.MANIFEST_NAME, root / "logs" / _probe_report_name("dashboard")
    carried, report = json.loads(manifest.read_text()), json.loads(path.read_text())
    identity = module.parent / remote.IDENTITY_NAME
    if damage == "another build's":
        carried["commit"] = "c" * 40
    elif damage == "admitted for another":
        identity.write_text(json.dumps({**json.loads(identity.read_text()), "product_commit": "c" * 40}))
    elif damage == "nobody admitted it":
        identity.unlink()
    elif damage == "another file":
        (module.parent / "_srpss_audio_core.pyd").write_bytes(b"the player's")
    elif damage == "not its manifest's":
        carried["files"][f"release/{remote.CARRIED_SOUND.module}"]["sha256"] = "0" * 64
    elif damage == "not tried":
        report["products"][0].pop("sound")
    elif damage == "did not play":
        report["products"][0]["sound"]["ok"] = False
    elif damage == "tried another":
        report["products"][0]["sound"]["module_sha256"] = "0" * 64
    elif damage == "in sight":
        report["isolation"]["hidden"].remove("release/app_sound")
    else:
        (root / "release/dashboard" / remote.CARRIED_SOUND.packaged).unlink()
    manifest.write_text(json.dumps(carried))
    path.write_text(json.dumps(report))
    staging = _artifact(root, "dashboard", tmp_path / "staging")
    with pytest.raises(remote.RemoteBuildError):
        remote.validate_staging(staging, "dashboard", commit=_git(root, "rev-parse", "HEAD"), version="9.8.7", token=TOKEN, **_checks())


@pytest.mark.parametrize("target_key", sorted(remote.TARGETS))
@pytest.mark.parametrize("damage", ["sibling_visible", "no_isolation_record", "module_outside_runtime_root",
                                    "module_in_staging_tree", "no_provenance"])
def test_native_proof_taken_with_the_sibling_in_sight_or_from_elsewhere_than_the_payload_is_refused(
        tmp_path, damage, target_key):
    # Box 2: the build's own probe report must say the product loaded the core from its own payload with the
    # staging tree out of sight; a report that only passes because of the sibling does not validate.
    root = _repo(tmp_path)
    _publish_built(root, target_key)
    path = root / "logs" / _probe_report_name(target_key)
    report = json.loads(path.read_text())
    probe = report["products"][0]["probe"]
    if damage == "sibling_visible":
        report["isolation"]["hidden"] = ["rendering/native/_srpss_native_core.pyd"]
    elif damage == "no_isolation_record":
        report.pop("isolation")
    elif damage == "module_outside_runtime_root":
        probe["module_path"] = "C:/elsewhere/rendering/native/_srpss_native_core.pyd"
    elif damage == "module_in_staging_tree":
        probe["runtime_root"] = "D:/a/repo/release"
        probe["module_path"] = "D:/a/repo/release/native_module/_srpss_native_core.pyd"
    else:
        probe.pop("runtime_root")
    path.write_text(json.dumps(report))
    staging = _artifact(root, target_key, tmp_path / "staging")
    with pytest.raises(remote.RemoteBuildError, match="actual.product"):
        remote.validate_staging(staging, target_key, commit=_git(root, "rev-parse", "HEAD"),
                                version="9.8.7", token=TOKEN, **_checks())


def test_each_product_keeps_its_own_native_proof_report_name_for_one_token():
    # A shared per-token name let the second product's retrieval overwrite the first's report in the local logs
    # (the 4 Dec batch kept only the Screensaver's, the Dashboard's was gone).
    names = {key: remote.TARGETS[key].report_names(TOKEN) for key in remote.TARGETS}
    proofs = {key: [name for name in names[key] if name.startswith("native_core_frozen_probe")] for key in names}
    assert all(len(found) == 1 for found in proofs.values())
    assert len({found[0] for found in proofs.values()}) == len(remote.TARGETS)
    assert all(key in proofs[key][0] and TOKEN in proofs[key][0] for key in proofs)


def _tamper(staging: Path, case: str) -> dict:
    manifest_path = staging / remote.MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if case == "byte":
        (staging / "release" / "screensaver" / "lib" / "data.bin").write_bytes(b"payload-dat4")
    elif case == "missing":
        (staging / "release" / "screensaver" / "lib" / "data.bin").unlink()
    elif case == "extra":
        (staging / "release" / "screensaver" / "planted.dll").write_bytes(b"x")
    elif case == "escape":
        manifest["files"]["release/screensaver/../../outside.txt"] = {"bytes": 1, "sha256": "0"}
    elif case == "diagnostic":
        (staging / "release" / "diagnostic" / "SRPSS_Screensaver_Diagnostic.scr").write_bytes(b"other!")
        entry = manifest["files"]["release/diagnostic/SRPSS_Screensaver_Diagnostic.scr"]
        entry["sha256"] = remote.sha256_file(staging / "release" / "diagnostic" / "SRPSS_Screensaver_Diagnostic.scr")
    elif case == "no-manifest":
        manifest_path.unlink()
        return {}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


@pytest.mark.parametrize("case", ["byte", "missing", "extra", "escape", "diagnostic", "no-manifest"])
def test_an_altered_or_incomplete_download_is_refused(tmp_path, case):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver")
    staging = _artifact(root, "screensaver", tmp_path / "staging")
    _tamper(staging, case)
    with pytest.raises(remote.RemoteBuildError):
        remote.validate_staging(staging, "screensaver", commit=_git(root, "rev-parse", "HEAD"), version="9.8.7",
                                token=TOKEN, **_checks())


@pytest.mark.parametrize("field,value", [("commit", "f" * 40), ("version", "9.8.8"), ("token", "20261108_120000_000002")])
def test_a_build_of_another_commit_version_or_run_is_refused(tmp_path, field, value):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver")
    staging = _artifact(root, "screensaver", tmp_path / "staging")
    expected = {"commit": _git(root, "rev-parse", "HEAD"), "version": "9.8.7", "token": TOKEN, **_checks(),
                field: value}
    with pytest.raises(remote.RemoteBuildError, match=field):
        remote.validate_staging(staging, "screensaver", **expected)


def test_the_runner_refuses_to_describe_a_commit_it_did_not_build(tmp_path):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver")
    with pytest.raises(remote.RemoteBuildError, match="requested"):
        remote.build_manifest(root, "screensaver", "a" * 40, TOKEN)


def test_version_comes_from_the_built_commit_not_the_working_tree(tmp_path):
    root = _repo(tmp_path, version="1.2.3")
    sha = _git(root, "rev-parse", "HEAD")
    (root / "versioning.py").write_text('APP_VERSION: str = "4.5.6"\n', encoding="utf-8")
    assert remote.version_at_commit(root, sha) == "1.2.3"
    assert remote._same_version("1.2.3.0", "1.2.3") and not remote._same_version("1.2.4.0", "1.2.3")


# --------------------------------------------------------------------------------------------------- publishing


def _release_with_previous(tmp_path: Path) -> Path:
    release = tmp_path / "release"
    for directory in remote.TARGETS["screensaver"].payload_dirs:
        (release / directory).mkdir(parents=True)
        (release / directory / "previous.txt").write_text(directory, encoding="utf-8")
    return release


def test_publishing_swaps_in_the_validated_payload(tmp_path):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver", payload=b"new")
    staging = _artifact(root, "screensaver", tmp_path / "staging")
    release = _release_with_previous(tmp_path)
    remote.publish_payload(staging, release, "screensaver")
    assert (release / "screensaver" / "SRPSS_Screensaver.scr").read_bytes() == b"new"
    assert not (release / "screensaver" / "previous.txt").exists()
    assert not list(release.glob(".remote_previous_*"))


def test_a_failed_swap_restores_the_previous_payload(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    _publish_built(root, "screensaver", payload=b"new")
    staging = _artifact(root, "screensaver", tmp_path / "staging")
    release = _release_with_previous(tmp_path)
    real_move = shutil.move

    def move(source, destination):
        if Path(destination).name == "diagnostic":
            raise PermissionError("SRPSS_Screensaver_Diagnostic.scr is in use")
        return real_move(source, destination)

    monkeypatch.setattr(remote.shutil, "move", move)
    with pytest.raises(remote.RemoteBuildError, match="previous payload was kept"):
        remote.publish_payload(staging, release, "screensaver")
    monkeypatch.setattr(remote.shutil, "move", real_move)
    for directory in remote.TARGETS["screensaver"].payload_dirs:
        assert sorted(path.name for path in (release / directory).iterdir()) == ["previous.txt"]
    assert not list(release.glob(".remote_previous_*"))


# ----------------------------------------------------------------------------------------- remote orchestration


class FakeCli:
    """The GitHub CLI, recorded: each product's run reports the given states, then its artifact downloads."""

    def __init__(self, artifacts: dict[str, Path], states: dict[str, list[remote.RunState]], *, appear=True,
                 refused=None):
        self.artifacts, self.states, self.appear, self.refused = artifacts, states, appear, refused
        self.dispatched, self.cancelled, self.downloads = [], [], []
        self.ids = {}

    def dispatch(self, key, branch, sha, token):
        self.dispatched.append((key, branch, sha, token))
        self.ids[f"{key}-{token}"] = 100 + len(self.ids)

    def find_run(self, request_id, *, after_stop=False, workflow=remote.WORKFLOW_FILE, timeout=None):
        self.lookups = getattr(self, "lookups", []) + [(request_id, workflow)]
        if not self.appear and not after_stop:
            return None
        run_id = self.ids.get(request_id)
        return None if run_id is None else (run_id, f"https://github.invalid/runs/{run_id}")

    def startup_failure(self, since, sha, workflow=remote.WORKFLOW_FILE, timeout=None):
        return self.refused

    def _key(self, run_id):
        return next(request.rsplit("-", 1)[0] for request, value in self.ids.items() if value == run_id)

    def run_state(self, run_id):
        states = self.states[self._key(run_id)]
        return states.pop(0) if len(states) > 1 else states[0]

    def failed_log(self, run_id):
        return "error C2065: undeclared identifier"

    def download(self, run_id, artifact, destination):
        key = self._key(run_id)
        self.downloads.append(key)
        shutil.copytree(self.artifacts[key], destination, dirs_exist_ok=True)

    def cancel(self, run_id):
        self.cancelled.append(run_id)
        return True


RUNNING = remote.RunState("in_progress", "", "u", "Build with the canonical worker")
SUCCESS = remote.RunState("completed", "success", "u")
FAILURE = remote.RunState("completed", "failure", "u")


def _orchestrate(tmp_path, monkeypatch, cli, keys, *, cancelled=lambda: False, moved=False, between=None, **timing):
    root = tmp_path / "repo"
    sha = _git(root, "rev-parse", "HEAD")
    commit = remote.PushedCommit("main", sha, "fixture", sha)
    monkeypatch.setattr(remote, "resolve_pushed_commit", lambda *_a, **_k: remote.PushedCommit(
        "main", "e" * 40 if moved else sha, "x", sha))
    events = []
    release = _release_with_previous(tmp_path)
    results = remote.run_remote_builds(
        root, cli, keys, commit, TOKEN, log_dir=tmp_path / "logs", release_dir=release, cancelled=cancelled,
        emit=lambda kind, key, payload: events.append((kind, key, payload)), between=between,
        poll_seconds=0.0, sleep=lambda _s: None, **timing,
    )
    return results, events, release


def _artifacts(tmp_path: Path) -> dict[str, Path]:
    root = _repo(tmp_path)
    artifacts = {}
    for key in remote.TARGETS:
        _publish_built(root, key, payload=f"{key}-new".encode())
        artifacts[key] = _artifact(root, key, tmp_path / f"artifact_{key}")
    return artifacts


def test_both_products_build_in_parallel_and_publish_after_validation(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [RUNNING, SUCCESS], "dashboard": [RUNNING, RUNNING, SUCCESS]})
    order = []
    results, events, release = _orchestrate(
        tmp_path, monkeypatch, cli, ["screensaver", "dashboard"],
        between=lambda: order.append(("between", list(cli.downloads))),
    )
    assert [key for key, *_ in cli.dispatched] == ["screensaver", "dashboard"]       # both dispatched up front
    assert {sha for *_, sha, _token in cli.dispatched} == {_git(tmp_path / "repo", "rev-parse", "HEAD")}
    assert order == [("between", [])]                     # local work runs while GitHub builds, before downloads
    assert all(result.ok for result in results.values())
    assert (release / "screensaver" / "SRPSS_Screensaver.scr").read_bytes() == b"screensaver-new"
    assert (release / "dashboard" / "SRPSS_Dashboard.exe").read_bytes() == b"dashboard-new"
    assert all(results[key].evidence_path is not None for key in results)
    assert ("link", "screensaver", "https://github.invalid/runs/100") in events
    assert any(kind == "status" and payload.startswith("Building") for kind, _key, payload in events)
    assert not (tmp_path / "repo" / remote.STAGING_DIR / TOKEN).exists()             # staging cleaned up


def test_batch_admits_next_request_after_run_visibility_without_waiting_for_completion(tmp_path, monkeypatch):
    """Model a service refusing a burst before the preceding accepted run is visible."""
    artifacts = _artifacts(tmp_path)
    class AdmissionCli(FakeCli):
        unresolved = None
        order = []
        def dispatch(self, key, branch, sha, token):
            if self.unresolved is not None:
                raise remote.RemoteBuildError(f"preceding request {self.unresolved} still unacknowledged")
            self.order.append(("dispatch", key))
            self.unresolved = key
            super().dispatch(key, branch, sha, token)

        def find_run(self, request_id, **kwargs):
            found = super().find_run(request_id, **kwargs)
            if found:
                self.order.append(("visible", self._key(found[0])))
                self.unresolved = None
            return found

        def run_state(self, run_id):
            self.order.append(("poll", self._key(run_id)))
            return super().run_state(run_id)

    cli = AdmissionCli(artifacts, {"screensaver": [RUNNING, SUCCESS], "dashboard": [RUNNING, SUCCESS]})
    results, _, _ = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver", "dashboard"])
    assert all(result.ok for result in results.values())
    assert cli.order[:4] == [("dispatch", "screensaver"), ("visible", "screensaver"),
                             ("dispatch", "dashboard"), ("visible", "dashboard")]
    assert {item[2] for item in cli.dispatched} == {_git(tmp_path / "repo", "rev-parse", "HEAD")}
    assert {item[3] for item in cli.dispatched} == {TOKEN}


def test_a_failed_run_keeps_the_previous_payload_and_logs_the_failure(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [RUNNING, FAILURE]})
    results, _events, release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver"])
    assert not results["screensaver"].ok and cli.downloads == []
    assert (release / "screensaver" / "previous.txt").is_file()
    assert "C2065" in results["screensaver"].log_path.read_text(encoding="utf-8")


def test_an_invalid_download_keeps_the_previous_payload(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    _tamper(artifacts["screensaver"], "byte")
    cli = FakeCli(artifacts, {"screensaver": [SUCCESS]})
    results, _events, release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver"])
    assert not results["screensaver"].ok and "integrity" in results["screensaver"].detail
    assert sorted(path.name for path in (release / "screensaver").iterdir()) == ["previous.txt"]


def test_a_stop_cancels_the_real_runs_on_github(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [RUNNING], "dashboard": [RUNNING]})
    polls = {"count": 0}

    def cancelled():
        polls["count"] += 1
        return polls["count"] > 6

    results, _events, release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver", "dashboard"],
                                              cancelled=cancelled)
    assert sorted(cli.cancelled) == [100, 101]
    assert all(result.aborted and result.returncode == 130 for result in results.values())
    assert (release / "screensaver" / "previous.txt").is_file()


def test_a_run_seen_only_after_the_stop_is_still_cancelled(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [RUNNING]}, appear=False)
    flag = {"stop": False}

    def cancelled():
        if cli.dispatched:
            flag["stop"] = True
        return flag["stop"]

    results, _events, _release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver"], cancelled=cancelled)
    assert cli.cancelled == [100] and results["screensaver"].aborted


def test_unattributed_startup_failure_is_diagnostic_and_retains_exact_recovery(tmp_path, monkeypatch):
    # A refused run never gets its custom name (8 Nov: the repository allowed only local actions).
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [RUNNING]}, appear=False, refused="https://github.invalid/runs/9")
    results, _events, release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver"], appear_seconds=0.01)
    assert not results["screensaver"].ok and "visibility pending" in results["screensaver"].detail.lower()
    assert results["screensaver"].run_url is None
    log = results["screensaver"].log_path.read_text()
    assert log.count("Unattributed startup failure") == 1 and "https://github.invalid/runs/9" in log
    assert f"--token {TOKEN}" in results["screensaver"].detail
    assert (release / "screensaver" / "previous.txt").is_file()


def test_a_branch_that_moved_since_pre_flight_is_never_built(tmp_path, monkeypatch):
    artifacts = _artifacts(tmp_path)
    cli = FakeCli(artifacts, {"screensaver": [SUCCESS]})
    results, _events, _release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver"], moved=True)
    assert cli.dispatched == [] and "moved since pre-flight" in results["screensaver"].detail


# ------------------------------------------------------------------------------------------- Build Runner tab


def test_the_github_tab_offers_the_remote_products_and_local_steps(tmp_path):
    github = {job.key: job for job in build_runner.jobs_for_mode("github", tmp_path)}
    venv = {job.key: job for job in build_runner.jobs_for_mode("venv", tmp_path)}
    # The remote products and local steps, then Linux Dashboard, which only this tab offers (its own contract: tests/test_build_linux_dashboard_contract.py); last the
    # optional native modules, the product's core and the P1 harness (their own contract:
    # tests/test_native_module_build.py).
    assert list(github) == ["screensaver", "dashboard", "reddit_helper", "screensaver_installer", "dashboard_installer",
                            "linux_dashboard", *remote.MODULE_TARGETS]
    assert "linux_screensaver" not in github and "linux_screensaver" not in venv            # never built (operator, 20 Dec)
    assert "linux_dashboard" not in venv and github["linux_dashboard"].default_selected        # a default (8 Dec)
    assert github["linux_dashboard"].kind == "powershell" and github["linux_dashboard"].script.name == "build_from_windows.ps1"
    for key in ("screensaver", "dashboard"):
        assert github[key].kind == "github" and github[key].script == tmp_path / remote.WORKFLOW_PATH
        assert github[key].artifacts == venv[key].artifacts and github[key].output_dir == venv[key].output_dir
        # The remote build also carries the native modules; the local worker's job does not.
        assert remote.TARGETS[key].artifacts == (*(
            path.relative_to(tmp_path / "release").as_posix() for path in github[key].artifacts),
            *(one.module for one in remote.CARRIED))
    assert github["reddit_helper"].script == venv["reddit_helper"].script          # built locally, venv worker
    # The installers are the venv tab's own local jobs, unchanged but for the label: GitHub has no say (operator, 8 Nov).
    for key in ("screensaver_installer", "dashboard_installer"):
        assert replace(github[key], name=venv[key].name) == venv[key]
    assert build_runner.normalize_mode("GitHub") == "github" and build_runner.normalize_mode("x") == "normal"
    assert build_runner.parse_args(["--mode", "github"]).mode == "github"
    # The other tabs are untouched.
    assert [job.kind for job in venv.values()] == ["powershell", "powershell", "powershell", "inno", "inno"]


def test_the_github_tab_shares_the_venv_helper_record(tmp_path):
    from tests.test_build_runner import _make_helper_inputs
    _make_helper_inputs(tmp_path, "venv")
    assert build_runner.helper_fingerprint("github", tmp_path) == build_runner.helper_fingerprint("venv", tmp_path)


def _ok(key):
    return remote.RemoteResult(key, 0, "Completed", Path("log"), Path("out"))


def test_the_pipeline_runs_the_helper_while_github_builds_and_installers_after(monkeypatch, tmp_path):
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    selected = {"screensaver", "dashboard", "reddit_helper", "screensaver_installer", "dashboard_installer"}
    order = []

    def run_remote(_root, _cli, keys, _commit, _token, *, emit, between, **_kwargs):
        order.append(("dispatch", tuple(keys)))
        _kwargs.get("on_admitted", lambda: None)()
        between()
        results = {"screensaver": remote.RemoteResult("screensaver", 1, "failed", Path("l"), Path("o")),
                   "dashboard": _ok("dashboard")}
        for key in keys:
            emit("done", key, results[key])
        return results

    def run_job(job, _preflight, *, process_owner, on_output=None):
        order.append(("local", job.key))
        return build_runner.JobResult(0, "Completed", Path("log"), job.output_dir)

    monkeypatch.setattr(remote, "run_remote_builds", run_remote)
    monkeypatch.setattr(build_runner, "run_job", run_job)
    monkeypatch.setattr(build_runner, "record_helper_build", lambda *_a, **_k: True)
    monkeypatch.setattr(build_runner, "helper_build_status", lambda *_a, **_k: SimpleNamespace(
        needs_rebuild=False, reason="ok", fingerprint="f"))
    app = SimpleNamespace(_events=queue.Queue())
    owner = build_runner.BuildProcessOwner()
    preflight = build_runner.PreflightResult(remote_commit=remote.PushedCommit("main", "c" * 40, "x", "c" * 40))
    build_runner.BuildRunnerApp._github_pipeline_worker(app, jobs, selected, preflight, owner)
    events = []
    while not app._events.empty():
        events.append(app._events.get())
    # Installers compile locally after the GitHub products, whatever GitHub reported, exactly as the venv tab
    # compiles them after its own builds: the failed Screensaver build leaves the previous payload, which is packaged.
    assert order == [("dispatch", ("screensaver", "dashboard")), ("local", "reddit_helper"),
                     ("local", "screensaver_installer"), ("local", "dashboard_installer")]
    done = {event[1]: event[2] for event in events if event[0] == "job_done"}
    assert set(done) == {"screensaver", "dashboard", "reddit_helper", "screensaver_installer", "dashboard_installer"}
    assert events[-1][0] == "pipeline_done" and events[-1][1] is False               # the Screensaver build failed


def test_installers_alone_on_the_github_tab_compile_locally_like_the_venv_tab(monkeypatch, tmp_path):
    # Operator, 8 Nov: the GitHub tab's installers refused to compile ("Its GitHub build was not part of this run")
    # when selected alone after a build already published, while the venv tab compiled them: "It's supposed to be
    # local, github has no say". Nothing is dispatched; both installers run as local jobs.
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    order = []

    def run_remote(*_a, **_k):
        raise AssertionError("no GitHub product was selected")

    def run_job(job, _preflight, *, process_owner, on_output=None):
        order.append(job.key)
        return build_runner.JobResult(0, "Completed", Path("log"), job.output_dir)

    monkeypatch.setattr(remote, "run_remote_builds", run_remote)
    monkeypatch.setattr(build_runner, "run_job", run_job)
    monkeypatch.setattr(build_runner, "helper_build_status", lambda *_a, **_k: SimpleNamespace(
        needs_rebuild=False, reason="ok", fingerprint="f"))
    app = SimpleNamespace(_events=queue.Queue())
    preflight = build_runner.PreflightResult(remote_commit=remote.PushedCommit("main", "c" * 40, "x", "c" * 40))
    build_runner.BuildRunnerApp._github_pipeline_worker(
        app, jobs, {"screensaver_installer", "dashboard_installer"}, preflight, build_runner.BuildProcessOwner())
    events = []
    while not app._events.empty():
        events.append(app._events.get())
    assert order == ["screensaver_installer", "dashboard_installer"]
    assert events[-1][0] == "pipeline_done" and events[-1][1] is True


def test_the_linux_build_runs_on_the_pinned_commit_while_github_builds(monkeypatch, tmp_path):
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    by_key = {job.key: job for job in jobs}
    commit = remote.PushedCommit("main", "c" * 40, "x", "c" * 40)
    preflight = build_runner.PreflightResult(remote_commit=commit)
    monkeypatch.setattr(build_runner, "REPO_ROOT", tmp_path)
    manifest = tmp_path / "release/linux/native_module/remote_build_manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"github_run_id":"123"}')
    assert build_runner._job_arguments(by_key["linux_dashboard"], preflight) == [
        "-Profile", "dashboard", "-NativeRunId", "123", "-Branch", "main", "-Commit", "c" * 40]
    assert build_runner._job_arguments(by_key["linux_dashboard"], build_runner.PreflightResult()) == [
        "-Profile", "dashboard", "-NativeRunId", "123"]
    manifest.unlink()
    with pytest.raises(ValueError, match="manifest"):
        build_runner._job_arguments(by_key["linux_dashboard"], preflight)
    manifest.write_text('{"github_run_id":"invalid"}')
    with pytest.raises(ValueError, match="run ID"):
        build_runner._job_arguments(by_key["linux_dashboard"], preflight)
    assert build_runner._job_arguments(by_key["reddit_helper"], preflight) == []



def test_missing_or_malformed_native_manifest_marks_only_linux_jobs_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(build_runner.shutil, "which", lambda name: "fake-gh" if name == "gh" else None)
    # The CLI's answers too: the preflight would otherwise ask the real gh (GitHub itself on Windows; absent in a
    # Linux stage, where it raised FileNotFoundError, 20 Dec).
    monkeypatch.setattr(remote.GitHubCli, "signed_in", lambda self: True)
    monkeypatch.setattr(remote.GitHubCli, "workflow_registered", lambda self, *_workflow: True)
    monkeypatch.setattr(remote.GitHubCli, "actions_policy_problem", lambda self: None)
    manifest = tmp_path / "release/linux/native_module/remote_build_manifest.json"
    manifest.parent.mkdir(parents=True)
    for content in (None, "{}", '{"github_run_id":"bad"}'):
        if content is None:
            manifest.unlink(missing_ok=True)
        else:
            manifest.write_text(content)
        result = build_runner.run_preflight("github", tmp_path)
        assert "linux_dashboard" in result.unavailable_jobs
        assert any("native run" in warning for warning in result.warnings)
    manifest.write_text('{"github_run_id":"123"}')
    result = build_runner.run_preflight("github", tmp_path)
    assert not any("native run" in warning for warning in result.warnings)


def _drain(app) -> list:
    events = []
    while not app._events.empty():
        events.append(app._events.get())
    return events


def _local_pipeline_fakes(monkeypatch, run_remote, run_job):
    monkeypatch.setattr(remote, "run_remote_builds", run_remote)
    monkeypatch.setattr(build_runner, "run_job", run_job)
    monkeypatch.setattr(build_runner, "record_helper_build", lambda *_a, **_k: True)
    monkeypatch.setattr(build_runner, "helper_build_status", lambda *_a, **_k: SimpleNamespace(
        needs_rebuild=False, reason="ok", fingerprint="f"))


def test_the_linux_build_runs_beside_the_windows_runs_and_never_holds_their_retrieval(monkeypatch, tmp_path):
    # Checkpoint audit 11, A11-L2: the Linux job follows its own GitHub run for 30-60 min. After Windows admission it uses its
    # own thread and process owner (before the Reddit Helper's local build), and the Windows runs are
    # retrieved, validated and published and their installer compiled while it still runs; the pipeline reports done
    # only after it. Negative control (the job inside ``between``): it starts after the helper and holds the
    # retrieval until it ends.
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    preflight = build_runner.PreflightResult(remote_commit=remote.PushedCommit("main", "c" * 40, "x", "c" * 40))
    pipeline_owner = build_runner.BuildProcessOwner()
    order, owners = [], {}
    lock = threading.Lock()
    linux_running, installer_compiled = threading.Event(), threading.Event()

    def note(entry):
        with lock:
            order.append(entry)

    def run_remote(_root, _cli, keys, _commit, _token, *, emit, between, **_kwargs):
        note(("dispatch", tuple(keys)))
        _kwargs.get("on_admitted", lambda: None)()
        between()
        for key in keys:
            emit("done", key, _ok(key))            # retrieved, validated and published
        note(("published", tuple(keys)))
        return {key: _ok(key) for key in keys}

    def run_job(job, _preflight, *, process_owner, on_output=None):
        owners[job.key] = process_owner
        if job.key == "linux_dashboard":
            note(("linux_dashboard", "running"))
            linux_running.set()
            # Following its run: it ends after the Windows side is wholly done (bounded for the negative control).
            note(("linux_dashboard", "done" if installer_compiled.wait(5.0) else "held the Windows side"))
        elif job.key == "reddit_helper":
            note(("local", job.key, "Linux already running" if linux_running.wait(5.0) else "Linux not started"))
        else:
            note(("local", job.key))
            installer_compiled.set()
        return build_runner.JobResult(0, "Completed", Path("log"), job.output_dir)

    _local_pipeline_fakes(monkeypatch, run_remote, run_job)
    app = SimpleNamespace(_events=queue.Queue())
    build_runner.BuildRunnerApp._github_pipeline_worker(
        app, jobs, {"screensaver", "dashboard", "reddit_helper", "dashboard_installer", "linux_dashboard"}, preflight,
        pipeline_owner)
    assert order.index(("linux_dashboard", "running")) < order.index(("local", "reddit_helper", "Linux already running"))
    assert [entry for entry in order if entry != ("linux_dashboard", "running")] == [
        ("dispatch", ("screensaver", "dashboard")), ("local", "reddit_helper", "Linux already running"),
        ("published", ("screensaver", "dashboard")), ("local", "dashboard_installer"), ("linux_dashboard", "done")]
    assert owners["reddit_helper"] is pipeline_owner and owners["linux_dashboard"] is not pipeline_owner
    events = _drain(app)
    assert ("job_done", "linux_dashboard") in [event[:2] for event in events]
    assert events[-1][0] == "pipeline_done" and events[-1][1] is True                # after the Linux job's done

    # Linux alone (no Windows product selected): it still runs, and the pipeline waits for it.
    order.clear()
    installer_compiled.set()
    app = SimpleNamespace(_events=queue.Queue())
    build_runner.BuildRunnerApp._github_pipeline_worker(app, jobs, {"linux_dashboard"}, preflight,
                                                        build_runner.BuildProcessOwner())
    assert order == [("linux_dashboard", "running"), ("linux_dashboard", "done")]
    assert _drain(app)[-1][:2] == ("pipeline_done", True)


class _HeldProcess:
    """A build process (test launch seam) that runs until its Job is terminated."""

    def __init__(self) -> None:
        self.pid = 4242
        self.returncode = None
        self.ended = threading.Event()

    def wait(self, timeout=None):
        self.returncode = 1 if self.ended.wait(5.0) else 0      # bounded: an unstopped one "completes" in 5 s
        return self.returncode

    def kill(self) -> None:
        self.ended.set()


class _HeldJob:
    def assign(self, process) -> None:
        self.process = process

    def terminate(self) -> None:
        self.process.ended.set()

    def close(self) -> None:
        return None


def test_a_stop_ends_the_linux_build_and_the_windows_runs_and_compiles_no_installer(monkeypatch, tmp_path):
    # A11-L2: one Emergency Stop (the pipeline owner's cancel) reaches the Linux job's own owner, so its worker is
    # ended (``run_job`` then cancels its GitHub run, ``_stop_linux_github_run``), the Windows side sees the stop
    # (``run_remote_builds`` cancels its runs on GitHub), nothing local starts after it, and the pipeline reports done
    # only after the Linux job ended. Negative control (an unlinked Linux owner): the Linux worker runs on.
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    preflight = build_runner.PreflightResult(remote_commit=remote.PushedCommit("main", "c" * 40, "x", "c" * 40))
    owner = build_runner.BuildProcessOwner(popen_factory=lambda *_a, **_k: _HeldProcess(), windows=True,
                                           job_factory=_HeldJob, resume_windows_process=lambda _pid: None)
    order = []
    lock = threading.Lock()
    linux_running = threading.Event()

    def note(entry):
        with lock:
            order.append(entry)

    def run_remote(_root, _cli, keys, _commit, _token, *, emit, between, cancelled, **_kwargs):
        note(("dispatch", tuple(keys)))
        _kwargs.get("on_admitted", lambda: None)()
        between()                                   # Windows admission precedes Linux product launches.
        assert linux_running.wait(5.0)
        owner.cancel()                               # the operator's Emergency Stop (the window's thread)
        assert cancelled()
        note(("windows runs cancelled on GitHub", tuple(keys)))
        results = {key: remote.RemoteResult(key, 130, "Aborted", Path("l"), Path("o"), aborted=True) for key in keys}
        for key in keys:
            emit("done", key, results[key])
        return results

    def run_job(job, _preflight, *, process_owner, on_output=None):
        if job.key != "linux_dashboard":
            note(("local", job.key))
            return build_runner.JobResult(0, "Completed", Path("log"), job.output_dir)
        process = process_owner.start(["pwsh", "build_from_windows.ps1"])
        linux_running.set()
        process.wait()
        aborted = process_owner.retire(process)
        note(("linux_dashboard", "ended by the stop" if aborted else "ran on"))
        return build_runner.JobResult(130 if aborted else 0, "Aborted" if aborted else "Completed", Path("log"),
                                      job.output_dir, aborted=aborted)

    _local_pipeline_fakes(monkeypatch, run_remote, run_job)
    app = SimpleNamespace(_events=queue.Queue())
    build_runner.BuildRunnerApp._github_pipeline_worker(
        app, jobs, {"screensaver", "reddit_helper", "screensaver_installer", "linux_dashboard"}, preflight, owner)
    assert sorted(order) == sorted([("dispatch", ("screensaver",)), ("windows runs cancelled on GitHub", ("screensaver",)),
                                    ("local", "reddit_helper"), ("linux_dashboard", "ended by the stop")])
    events = _drain(app)
    assert ("job_cancelled", "screensaver_installer") in events
    linux_done = [index for index, event in enumerate(events) if event[:2] == ("job_done", "linux_dashboard")]
    assert linux_done and events[linux_done[0]][2].aborted
    assert events[-1][0] == "pipeline_done" and events[-1][3] is True and linux_done[0] < len(events) - 1


def test_a_stopped_linux_job_cancels_its_github_run_and_tag(monkeypatch, tmp_path):
    log = tmp_path / "linux.log"
    log.write_text("[LINUX-BUILD] Pushing temporary tag linux-build/20261108-120000 at origin/main (abc)\n"
                   "[LINUX-BUILD] Following run 4242 (typically 30-60 minutes; ...)\n", encoding="utf-8")
    calls = []
    listed = {"value": "[]"}

    def fake_run(args, **_kwargs):
        calls.append(list(args))
        if args[:3] == ["gh", "run", "list"]:
            return subprocess.CompletedProcess(args, 0, listed["value"], "")
        return subprocess.CompletedProcess(args, 0 if args[0] == "gh" else 1, "", "")

    monkeypatch.setattr(build_runner.subprocess, "run", fake_run)
    note = build_runner._stop_linux_github_run(log)
    assert calls == [["gh", "run", "cancel", "4242"],
                     ["git", "push", "origin", ":refs/tags/linux-build/20261108-120000"]]
    assert "GitHub run 4242 cancelled" in note and "cleanup failed" in note
    # A worker stopped before it dispatched or pushed anything leaves nothing to cancel.
    (tmp_path / "early.log").write_text("[LINUX-BUILD] Dispatching linux-build.yml\n", encoding="utf-8")
    calls.clear()
    assert build_runner._stop_linux_github_run(tmp_path / "early.log") == "" and calls == []


def test_a_linux_job_stopped_before_it_followed_its_run_still_cancels_it(monkeypatch, tmp_path):
    # Checkpoint audit 11, A11-L4: a stop during the dispatch or the run lookup (up to 120 s) found no "Following run"
    # line and left a 30-60 min Ubuntu run going; a Tag build's tag was deleted but its push run went on. The run is
    # now found as the script finds it: by the logged run token in the display title (the Remote tab), as the newest
    # unfinished dispatch of the logged commit since the job started (the other tabs), or as the tag's push run.
    # Negative control (the pre-fix reader: only "Following run" and the tag): none of these runs is cancelled.
    sha = "a" * 40
    calls, listed = [], {}

    def fake_run(args, **_kwargs):
        calls.append(list(args))
        if args[:3] == ["gh", "run", "list"]:
            return subprocess.CompletedProcess(args, 0, json.dumps(listed["runs"]), "")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(build_runner.subprocess, "run", fake_run)
    cancels = lambda: [args[3] for args in calls if args[:3] == ["gh", "run", "cancel"]]   # noqa: E731

    log = tmp_path / "token.log"
    log.write_text(f"[LINUX-BUILD] Dispatching linux-build.yml on main at {sha} (run token srpss-20261108-120000-123)\n"
                   "[LINUX-BUILD] Waiting for the run to appear...\n", encoding="utf-8")
    listed["runs"] = [{"databaseId": 7, "displayTitle": "Linux build srpss-20261108-115900-001"},
                      {"databaseId": 8, "displayTitle": "Linux build srpss-20261108-120000-123"}]
    note = build_runner._stop_linux_github_run(log)
    assert cancels() == ["8"] and "GitHub run 8 cancelled" in note
    listed["runs"] = []
    calls.clear()
    note = build_runner._stop_linux_github_run(log)
    assert cancels() == [] and "not found to cancel" in note                        # said, never silent

    started = datetime(2026, 11, 8, 12, 0, 0)
    log = tmp_path / "plain.log"
    log.write_text(f"Started: {started.isoformat(timespec='seconds')}\n{'=' * 72}\n"
                   f"[LINUX-BUILD] Dispatching linux-build.yml on main at {sha}\n", encoding="utf-8")
    utc = started.astimezone(timezone.utc)
    listed["runs"] = [
        {"databaseId": 20, "createdAt": (utc - timedelta(hours=1)).isoformat(), "status": "in_progress"},  # older
        {"databaseId": 21, "createdAt": (utc + timedelta(seconds=9)).isoformat(), "status": "completed"},
        {"databaseId": 22, "createdAt": (utc + timedelta(seconds=8)).isoformat(), "status": "queued"},
    ]
    calls.clear()
    assert "GitHub run 22 cancelled" in build_runner._stop_linux_github_run(log) and cancels() == ["22"]
    assert ["--commit", sha] == next(args for args in calls if args[:3] == ["gh", "run", "list"])[7:9]

    log = tmp_path / "tag.log"
    log.write_text(f"[LINUX-BUILD] Pushing temporary tag linux-build/20261108-120000 at origin/main ({sha})\n",
                   encoding="utf-8")
    listed["runs"] = [{"databaseId": 5, "headBranch": "linux-build/20261108-115900"},
                      {"databaseId": 6, "headBranch": "linux-build/20261108-120000"}]
    calls.clear()
    note = build_runner._stop_linux_github_run(log)
    assert cancels() == ["6"] and calls[-1] == ["git", "push", "origin", ":refs/tags/linux-build/20261108-120000"]
    assert "GitHub run 6 cancelled" in note and "deleted" in note


def test_the_linux_dispatch_requires_explicit_native_run_and_unique_token():
    text = (ROOT / "scripts" / "linux" / "build_from_windows.ps1").read_text(encoding="utf-8")
    assert "native_run_id=$NativeRunId" in text
    assert "commit=$remoteSha" in text and "token=$token" in text and "profile=$Profile" in text
    assert "workflow_dispatch" in text and "displayTitle" in text
    assert "refs/tags/" not in text and "-Mode Tag" not in text
    watch = re.search(r"(?m)^\s*& gh run watch \$runId ([^\r\n]+)$", text)
    assert watch and "--exit-status" in watch.group(1)
    interval = re.search(r"--interval (\d+)", watch.group(1))
    assert interval and int(interval.group(1)) > 3  # explicit sparse checks, beyond gh's 3-second default
    native_calls = re.findall(r"(?m)^\s*& (?:gh|git) [^\r\n]+", text)
    assert len(native_calls) == 1 and "run watch" in native_calls[0]  # only the cancellable watch bypasses timeout
    assert "$discovery.Elapsed.TotalSeconds" in text and "-TimeoutSeconds ([Math]::Min(60, $remaining))" in text


def test_preflight_names_the_pushed_commit_and_warns_about_local_differences(monkeypatch):
    commit = remote.PushedCommit("main", "d" * 40, "subject", "a" * 40, (" M themes/x.srtheme",))
    monkeypatch.setattr(remote, "resolve_pushed_commit", lambda *_a, **_k: commit)
    monkeypatch.setattr(build_runner.shutil, "which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr(remote.GitHubCli, "signed_in", lambda self: False)
    result = build_runner.PreflightResult()
    jobs = build_runner.jobs_for_mode("github")
    build_runner._github_preflight(result, jobs, build_runner.REPO_ROOT)
    assert result.remote_commit is commit and result.notes == [f"GitHub builds {commit.describe()}"]
    assert any("gh auth login" in error for error in result.errors)
    assert {"screensaver", "dashboard"} <= result.unavailable_jobs
    assert any("not origin/main" in warning for warning in result.warnings)
    assert any("uncommitted" in warning for warning in result.warnings)


@pytest.mark.parametrize("policy,selected,refused", [
    ({"enabled": True, "allowed_actions": "local_only"}, None, True),
    ({"enabled": True, "allowed_actions": "selected"}, {"github_owned_allowed": False}, True),
    ({"enabled": True, "allowed_actions": "selected"}, {"github_owned_allowed": True}, False),
    ({"enabled": True, "allowed_actions": "all"}, None, False),
    ({"enabled": False}, None, True),
])
def test_an_actions_policy_that_would_refuse_the_workflow_is_caught_before_dispatch(policy, selected, refused):
    def run(args, _timeout):
        body = selected if args[-1].endswith("selected-actions") else policy
        return subprocess.CompletedProcess(args, 0, json.dumps(body), "")

    problem = remote.GitHubCli(run=run).actions_policy_problem()
    assert (problem is not None) is refused


def test_preflight_reports_the_actions_policy(monkeypatch):
    monkeypatch.setattr(remote, "resolve_pushed_commit", lambda *_a, **_k: remote.PushedCommit(
        "main", "d" * 40, "s", "d" * 40))
    monkeypatch.setattr(build_runner.shutil, "which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr(remote.GitHubCli, "signed_in", lambda self: True)
    monkeypatch.setattr(remote.GitHubCli, "workflow_registered", lambda self, *_workflow: True)
    monkeypatch.setattr(remote.GitHubCli, "actions_policy_problem", lambda self: "only its own actions")
    result = build_runner.PreflightResult()
    build_runner._github_preflight(result, build_runner.jobs_for_mode("github"), build_runner.REPO_ROOT)
    assert any("only its own actions" in error for error in result.errors)
    assert {"screensaver", "dashboard"} <= result.unavailable_jobs


def test_gh_calls_run_inside_the_cancellable_process_owner():
    owner = build_runner.BuildProcessOwner()
    owner.cancel()
    with pytest.raises(remote.RemoteCancelled):
        build_runner._owner_gh_runner(owner)(["gh", "--version"], 5.0)


def test_the_headless_run_drives_the_tabs_own_pipeline(monkeypatch):
    commit = remote.PushedCommit("main", "c" * 40, "x", "c" * 40)
    monkeypatch.setattr(build_runner, "run_preflight", lambda mode, **_kw: build_runner.PreflightResult(
        remote_commit=commit, notes=[f"GitHub builds {commit.describe()}"]))
    monkeypatch.setattr(build_runner, "helper_build_status", lambda *_a, **_k: SimpleNamespace(
        needs_rebuild=True, reason="stale", fingerprint="f"))
    seen = {}

    def pipeline(host, jobs, selected, preflight, owner):
        seen["selected"] = set(selected)
        host._events.put(("job_status", "screensaver", "Building"))
        host._events.put(("job_done", "screensaver", _ok("screensaver")))
        host._events.put(("pipeline_done", True, "All selected jobs completed successfully.", False))

    monkeypatch.setattr(build_runner.BuildRunnerApp, "_github_pipeline_worker", pipeline)
    lines = []
    assert build_runner.run_headless(None, out=lines.append) == 0
    assert seen["selected"] == {"screensaver", "dashboard", "reddit_helper",       # what the tab pre-selects (the
                                "screensaver_installer", "dashboard_installer",   # venv tab's installers included,
                                "native_module", "native_module_linux", "linux_dashboard"}  # both cores, 8 Dec)
    assert lines[0] == f"[FOUNDRY] GitHub builds {commit.describe()}" and lines[-1].endswith("successfully.")
    assert build_runner.run_headless(["screensaver", "bogus"], out=lines.append) == 2
    printed = []
    monkeypatch.setattr("builtins.print", lambda message, **kwargs: printed.append((message, kwargs)))
    assert build_runner.run_headless(["screensaver"]) == 0
    assert printed and all(kwargs.get("flush") is True for _, kwargs in printed)
    assert build_runner.main(["--mode", "venv", "--run"]) == 2                     # local modes stay in the window


def test_visibility_pending_says_a_nameless_queued_run_may_still_start():
    """20 Dec: GitHub held two accepted runs queued and nameless for 5 to 10 minutes, and a re-dispatch duplicated a
    build. The report says how such a run looks, to recover it, and when dispatching again is right."""
    from tools.github_remote_build import _pending_visibility

    text = _pending_visibility("dashboard", "a" * 40, "20261220_205606_174695")
    assert "bare workflow name" in text and "Do not dispatch a duplicate" in text
    assert "recover --target dashboard --commit " + "a" * 40 + " --token 20261220_205606_174695" in text
    assert "30 minutes" in text


def test_the_run_github_returns_at_dispatch_is_followed_without_waiting_for_its_title(tmp_path, monkeypatch):
    """20 Dec: GitHub held accepted runs nameless in its queue for 5 to 10 minutes; the title lookup gave up after
    2 minutes and green builds went unfetched. The run id GitHub returns at dispatch is followed at once, its title
    never looked up, and the next product is dispatched without an admission wait."""
    artifacts = _artifacts(tmp_path)

    class ReturningCli(FakeCli):
        verified = []

        def dispatch(self, key, branch, sha, token):
            super().dispatch(key, branch, sha, token)
            return self.ids[f"{key}-{token}"]

        def dispatched_run(self, key, sha, token, run_id):
            self.verified.append((key, run_id))
            return run_id, f"https://github.invalid/runs/{run_id}"

    cli = ReturningCli(artifacts, {"screensaver": [RUNNING, SUCCESS], "dashboard": [RUNNING, SUCCESS]}, appear=False)
    results, events, release = _orchestrate(tmp_path, monkeypatch, cli, ["screensaver", "dashboard"],
                                            appear_seconds=0.0)
    assert all(result.ok for result in results.values())
    assert cli.verified == [("screensaver", 100), ("dashboard", 101)]
    assert not getattr(cli, "lookups", [])                       # no title lookup: the title may not exist yet
    assert (release / "dashboard" / "SRPSS_Dashboard.exe").read_bytes() == b"dashboard-new"


def test_a_returned_run_is_verified_by_workflow_event_and_commit_and_its_unfilled_title_accepted():
    import json
    import subprocess
    from tools.github_remote_build import GitHubCli, RemoteBuildError

    sha, token = "a" * 40, "20261220_215226_481604"
    run = {"id": 7, "path": ".github/workflows/windows-build.yml", "event": "workflow_dispatch", "head_sha": sha,
           "name": "Windows build", "display_title": "Windows build", "html_url": "https://github.invalid/runs/7"}
    answers = {}

    def gh(command, timeout):
        if command[1:3] == ["workflow", "run"]:
            return subprocess.CompletedProcess(command, 0, "https://github.com/o/r/actions/runs/7\n", "")
        return subprocess.CompletedProcess(command, 0, json.dumps(answers["run"]), "")

    cli = GitHubCli(run=gh)
    assert cli.dispatch("dashboard", "main", sha, token) == 7
    answers["run"] = run
    assert cli.dispatched_run("dashboard", sha, token, 7) == (7, "https://github.invalid/runs/7")
    answers["run"] = dict(run, display_title=f"SRPSS dashboard (dashboard-{token})")
    assert cli.dispatched_run("dashboard", sha, token, 7)[0] == 7
    for field, value in (("path", ".github/workflows/other.yml"), ("event", "push"), ("head_sha", "e" * 40),
                         ("display_title", "SRPSS dashboard (dashboard-another)")):
        # The API's name follows a filled-in title, so a wrong token's run shows it in both fields (20 Dec: comparing
        # the title with name accepted any title); only the workflow's declared name means "not processed yet".
        answers["run"] = dict(run, **{field: value}, **({"name": value} if field == "display_title" else {}))
        with pytest.raises(RemoteBuildError, match=field):
            cli.dispatched_run("dashboard", sha, token, 7)
    assert GitHubCli(run=lambda c, t: subprocess.CompletedProcess(c, 0, "", "")).dispatch(
        "dashboard", "main", sha, token) is None                 # no run returned: found by its title as before


def test_a_workflow_builds_only_what_lies_on_a_branch_of_this_repository():
    """GitHub finds a commit of anybody's copy by its number here, too: asked before anything of the commit runs."""
    owed = {"native-module-linux.yml"}      # its text is a part of the stored builds' identity
    asked = set()
    for path in sorted((Path(remote.__file__).resolve().parents[1] / ".github/workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        assert "inputs.commit" in text, path.name
        found = re.search(r"for-each-ref --contains \S+ refs/heads\).*?(?:exit 1|throw)", text, re.DOTALL)
        if found:
            asked.add(path.name)
            assert found.start() < text.index("uses: actions/setup-python@") and found[0].count("\n") <= 1
    text = (Path(remote.__file__).resolve().parents[1] / ".github/workflows/audio-module.yml").read_text(encoding="utf-8")
    jobs = dict(re.findall(r"^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)", text[text.index("\njobs:\n"):], re.MULTILINE | re.DOTALL))
    waits = {name: re.findall(r"\w+", " ".join(re.findall(r"^    needs: (.*)", job, re.MULTILINE))) for name, job in jobs.items()}
    assert "refs/heads" in jobs["asked"] and "actions/checkout@" not in jobs["asked"]
    # A job whose own condition says when it runs does not wait for the others' success by itself.
    assert {name for name in jobs if "asked" in waits[name]} == {"find", "parts", "apple_files"} and waits["finish"] == ["parts"]
    assert "needs.asked.result == 'success'" in jobs["parts"]
    assert asked == {"audio-module.yml", "audio-search.yml", "linux-build.yml", "native-module.yml", "windows-build.yml"} and not asked & owed
