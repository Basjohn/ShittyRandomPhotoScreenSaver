"""Batch receipts live in the build evidence folder, which the product's fresh-start clear never touches, and the
start of a batch clears only the receipts of the jobs it is about to build. Temporary trees; nothing is built."""
from __future__ import annotations

import inspect
from pathlib import Path

from core.logging import logger as logger_mod
from tools import build_runner
from tools import github_remote_build as remote
from tools.build_evidence import build_evidence_dir, write_build_evidence

T1 = "20261204_100000_000001"
T2 = "20261205_110000_000002"


def _published_build(root: Path, receipts: Path, product: str, token: str, payload: bytes) -> Path:
    relative = build_runner.INSTALLER_INPUTS[f"{product}_installer"][1]
    artifact = root / "release" / relative
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(payload)
    receipts.mkdir(parents=True, exist_ok=True)
    log = receipts / f"build_runner_{product}_{token}.log"
    log.write_text("log", encoding="utf-8")
    write_build_evidence(receipts, product, token, log, artifact, 0)
    return artifact


def _fresh_start_clear(monkeypatch, root: Path) -> None:
    monkeypatch.setattr(logger_mod, "_BASE_DIR", root)
    monkeypatch.setattr(logger_mod, "_FORCED_LOG_DIR", None)
    monkeypatch.setattr(logger_mod, "_ACTIVE_LOG_DIR", None)
    (root / "logs").mkdir(exist_ok=True)
    logger_mod.clear_logs_for_fresh_start()


def _problem(root: Path, receipts: Path) -> str | None:
    job = {j.key: j for j in build_runner.jobs_for_mode("github", root)}["screensaver_installer"]
    return build_runner.installer_input_problem(job, receipts)


def test_a_fresh_start_clear_leaves_the_receipts_and_the_guard_passes(tmp_path, monkeypatch):
    receipts = build_evidence_dir(tmp_path)
    _published_build(tmp_path, receipts, "screensaver", T1, b"validated")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "screensaver.log").write_text("product log", encoding="utf-8")
    before = sorted(p.name for p in receipts.iterdir())
    _fresh_start_clear(monkeypatch, tmp_path)
    assert list((tmp_path / "logs").iterdir()) == []                  # the product still clears its own folder
    assert sorted(p.name for p in receipts.iterdir()) == before
    assert _problem(tmp_path, receipts) is None


def test_negative_control_receipts_under_logs_do_not_survive_a_fresh_start(tmp_path, monkeypatch):
    receipts = tmp_path / "logs"                                       # the old location
    _published_build(tmp_path, receipts, "screensaver", T1, b"validated")
    assert _problem(tmp_path, receipts) is None
    _fresh_start_clear(monkeypatch, tmp_path)
    assert "no build evidence" in _problem(tmp_path, receipts)


def _receipts_of(receipts: Path, key: str, token: str) -> list[Path]:
    names = [f"build_runner_{key}_{token}.log", f"build_evidence_{key}_{token}.zip"]
    if key in ("screensaver", "dashboard"):
        stem = {"screensaver": "build_nuitka", "dashboard": "build_nuitka_dashboard_onedir"}[key]
        names += [f"{stem}_{token}.log", f"{stem}_frozen_audit_{token}.json", f"native_core_frozen_probe_{key}_{token}.json"]
    paths = [receipts / name for name in names]
    receipts.mkdir(parents=True, exist_ok=True)
    for path in paths:
        path.write_text(path.name, encoding="utf-8")
    return paths


def test_two_batches_in_a_row_leave_one_receipt_set_per_job_the_newest(tmp_path):
    receipts = build_evidence_dir(tmp_path)
    keys = ("screensaver", "dashboard")
    for key in keys:
        _receipts_of(receipts, key, T1)
    remote.clear_batch_receipts(receipts, keys)                        # the second batch starts
    second = {key: _receipts_of(receipts, key, T2) for key in keys}
    assert sorted(p.name for p in receipts.iterdir()) == sorted(p.name for paths in second.values() for p in paths)
    assert not any(T1 in p.name for p in receipts.iterdir())


def test_a_partial_batch_keeps_the_receipts_of_the_jobs_it_does_not_build(tmp_path):
    receipts = build_evidence_dir(tmp_path)
    old = {key: _receipts_of(receipts, key, T1) for key in ("screensaver", "dashboard", "screensaver_installer")}
    build_runner.clear_batch_receipts({"dashboard"}, receipts)
    assert not any(p.exists() for p in old["dashboard"])
    for key in ("screensaver", "screensaver_installer"):           # a prefix of another key never clears it
        assert all(p.exists() for p in old[key]), key


def test_module_and_native_probe_receipts_are_cleared_by_their_own_job(tmp_path):
    receipts = build_evidence_dir(tmp_path)
    receipts.mkdir()
    mine = [f"native_module_build_{T1}.log", f"native_module_import_{T1}.json", f"build_runner_native_module_{T1}.log"]
    other = [f"native_module_linux_build_{T1}.log", f"native_module_linux_import_{T1}.json"]
    names = remote.ALL_TARGETS["native_module"].report_names(T1)
    for name in {*mine, *other, *names}:
        (receipts / name).write_text("x", encoding="utf-8")
    remote.clear_batch_receipts(receipts, ("native_module",))
    assert sorted(p.name for p in receipts.iterdir()) == sorted(other)


def test_every_writer_and_reader_takes_the_one_evidence_location():
    default = inspect.signature(build_runner.run_job).parameters["log_dir"].default   # the conftest repoints EVIDENCE_DIR
    assert default == build_evidence_dir(build_runner.REPO_ROOT)
    assert default != build_runner.LOG_DIR
    source = (Path(build_runner.__file__)).read_text(encoding="utf-8")
    assert 'REPO_ROOT / "logs"' not in Path(remote.__file__).read_text(encoding="utf-8")
    assert "log_dir=EVIDENCE_DIR" in source
