"""Linux product admits only an exact, compatible native artifact."""
import json
from pathlib import Path

import pytest

from tools import github_remote_build as remote

KEY = "native_module_linux"


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    native = "a" * 40
    product = "b" * 40
    (tmp_path / remote.MANIFEST_NAME).write_text(json.dumps({
        "commit": native, "token": "20261202_133205_286527",
        "github_run_id": "123", "github_run_attempt": "1"}))
    (tmp_path / "run.json").write_text(json.dumps({"id": 123, "path": ".github/workflows/native-module-linux.yml",
        "event": "workflow_dispatch", "head_sha": native, "display_title":
        "SRPSS native native/core (native_module_linux-20261202_133205_286527)",
        "status": "completed", "conclusion": "success", "run_attempt": 1}))
    calls = []
    def git(root, *args):
        if args[0] == "rev-parse":
            return product
        if args[0] == "ls-tree":
            return "\n".join(args[args.index("--") + 1:])
        return ""
    monkeypatch.setattr(remote, "_git", git)
    monkeypatch.setattr(remote, "linux_contract_at_commit", lambda root, commit: {"native_abi": 57})
    monkeypatch.setattr(remote, "qt_version_at_commit", lambda root, commit: "6.12.1")
    monkeypatch.setattr(remote, "version_at_commit", lambda root, commit: "5.1.5")
    monkeypatch.setattr(remote, "shaders_at_commit", lambda *args: ("a.qsb",))
    monkeypatch.setattr(remote, "validate_staging", lambda *args, **kw: calls.append((args, kw)))
    return tmp_path, native, product, calls


def test_admission_binds_exact_run_and_both_commits(candidate):
    path, native, product, calls = candidate
    identity = remote.admit_build(path, KEY, path, product, "123", "1", path / "run.json")
    assert identity == {"native_commit": native, "product_commit": product, "native_run_id": "123", "native_run_attempt": "1"}
    assert calls[0][1]["expected_run_id"] == "123"
    with pytest.raises(remote.RemoteBuildError, match="run ID"):
        remote.admit_build(path, KEY, path, product, "124", "1", path / "run.json")


@pytest.mark.parametrize("changed", ["native/core/src/module.cpp", "native/core/shaders/load.frag",
                                      "native/core/CMakeLists.txt", "widgets/spotify_visualizer/shaders/spectrum.frag"])
def test_changed_compiled_input_is_refused(candidate, monkeypatch, changed):
    path, native, product, calls = candidate
    git = remote._git
    monkeypatch.setattr(remote, "_git", lambda root, *args: changed if args[0] == "diff" and "HEAD" not in args
                        else git(root, *args))
    with pytest.raises(remote.RemoteBuildError, match="compiled inputs changed"):
        remote.admit_build(path, KEY, path, product, "123", "1", path / "run.json")
    assert not calls


def test_an_input_that_one_of_the_commits_does_not_have_is_refused(candidate, monkeypatch):
    path, native, product, calls = candidate
    git = remote._git
    monkeypatch.setattr(remote, "_git", lambda root, *args: "native/core/src" if args[0] == "ls-tree" and args[2] == native
                        else git(root, *args))
    with pytest.raises(remote.RemoteBuildError, match="cannot be compared"):
        remote.admit_build(path, KEY, path, product, "123", "1", path / "run.json")
    assert not calls


def test_changed_contract_is_refused(candidate, monkeypatch):
    path, native, product, calls = candidate
    monkeypatch.setattr(remote, "linux_contract_at_commit",
                        lambda root, commit: {"native_abi": 57 if commit == native else 58})
    with pytest.raises(remote.RemoteBuildError, match="ABI"):
        remote.admit_build(path, KEY, path, product, "123", "1", path / "run.json")
    assert not calls


@pytest.mark.parametrize("field,value", [("event", "push"), ("head_sha", "c" * 40),
                                         ("display_title", "different source"),
                                         ("path", ".github/workflows/other.yml"), ("id", 124),
                                         ("conclusion", "failure"), ("run_attempt", 2)])
def test_run_receipt_must_match_manifest_and_dispatch(candidate, field, value):
    path, native, product, calls = candidate
    receipt = json.loads((path / "run.json").read_text())
    receipt[field] = value
    (path / "run.json").write_text(json.dumps(receipt))
    with pytest.raises(remote.RemoteBuildError):
        remote.admit_build(path, KEY, path, product, "123", "1", path / "run.json")
    assert not calls
