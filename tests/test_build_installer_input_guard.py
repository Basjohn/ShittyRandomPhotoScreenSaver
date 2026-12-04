"""The installer input guard (Current_Plan.md, build output box 2).

Before ISCC compiles, the installer's input is hashed and compared with the batch's validated evidence ZIP
(``build_evidence/build_evidence_<product>_<token>.zip``, ``published_artifact.sha256``). Temporary trees, the real
evidence writer and the real ``run_job``; no compiler runs (the "ISCC" is the test interpreter, which cannot compile)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tools import build_runner
from tools.build_evidence import build_evidence_dir, write_build_evidence

TOKEN_OLD = "20261204_100000_000001"
TOKEN_NEW = "20261204_110000_000002"


def _jobs(root: Path) -> dict[str, build_runner.Job]:
    return {job.key: job for job in build_runner.jobs_for_mode("github", root)}


def _build(root: Path, product: str, payload: bytes, token: str, *, returncode: int = 0) -> Path:
    """A published product plus its evidence ZIP, written the way both owners write it."""
    relative = build_runner.INSTALLER_INPUTS[f"{product}_installer"][1]
    artifact = root / "release" / relative
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(payload)
    evidence = build_evidence_dir(root)
    log = evidence / f"build_runner_{product}_{token}.log"
    log.parent.mkdir(exist_ok=True)
    log.write_text("log", encoding="utf-8")
    write_build_evidence(evidence, product, token, log, artifact, returncode)
    return artifact


def _installer(root: Path, key: str = "screensaver_installer") -> build_runner.Job:
    job = _jobs(root)[key]
    job.script.parent.mkdir(parents=True, exist_ok=True)
    job.script.write_text("[Setup]\nAppVersion=1.0\nVersionInfoVersion=1.0\n", encoding="utf-8")
    return job


@pytest.mark.parametrize("product", ["screensaver", "dashboard"])
def test_an_installer_input_equal_to_the_validated_build_may_compile(tmp_path, product):
    _build(tmp_path, product, b"validated", TOKEN_NEW)
    assert build_runner.installer_input_problem(_jobs(tmp_path)[f"{product}_installer"], build_evidence_dir(tmp_path)) is None


@pytest.mark.parametrize("product", ["screensaver", "dashboard"])
def test_a_swapped_input_byte_refuses_the_compile(tmp_path, product):
    artifact = _build(tmp_path, product, b"validated", TOKEN_NEW)
    artifact.write_bytes(b"validateD")
    problem = build_runner.installer_input_problem(_jobs(tmp_path)[f"{product}_installer"], build_evidence_dir(tmp_path))
    assert problem is not None and "not the build" in problem


def test_run_job_refuses_before_ISCC_and_keeps_the_previous_installer(tmp_path):
    artifact = _build(tmp_path, "screensaver", b"validated", TOKEN_NEW)
    job = _installer(tmp_path)
    job.expected_artifact.parent.mkdir(parents=True, exist_ok=True)
    job.expected_artifact.write_bytes(b"the previous installer")
    artifact.write_bytes(b"swapped after validation")
    preflight = build_runner.PreflightResult(iscc=Path(sys.executable))
    result = build_runner.run_job(job, preflight, build_evidence_dir(tmp_path))
    assert result.returncode == 1 and result.detail.startswith("Installer input guard refused the compile")
    assert job.expected_artifact.read_bytes() == b"the previous installer"        # nothing cleared, nothing compiled
    assert "AppVersion=1.0" in job.script.read_text(encoding="utf-8")             # not even the version stamp ran


def test_run_job_reaches_the_compiler_when_the_input_is_the_validated_build(tmp_path):
    _build(tmp_path, "dashboard", b"validated", TOKEN_NEW)
    job = _installer(tmp_path, "dashboard_installer")
    result = build_runner.run_job(job, build_runner.PreflightResult(iscc=Path(sys.executable)), build_evidence_dir(tmp_path))
    assert "Installer input guard" not in result.detail                             # the stand-in compiler then fails


def test_no_evidence_or_a_failed_build_refuses(tmp_path):
    job = _jobs(tmp_path)["screensaver_installer"]
    build_evidence_dir(tmp_path).mkdir()
    assert "no build evidence" in build_runner.installer_input_problem(job, build_evidence_dir(tmp_path))
    _build(tmp_path, "screensaver", b"validated", TOKEN_NEW, returncode=1)
    assert "no successful" in build_runner.installer_input_problem(job, build_evidence_dir(tmp_path))


def test_only_the_newest_evidence_counts(tmp_path):
    _build(tmp_path, "screensaver", b"older build", TOKEN_OLD)
    artifact = _build(tmp_path, "screensaver", b"newer build", TOKEN_NEW)
    job = _jobs(tmp_path)["screensaver_installer"]
    assert build_runner.installer_input_problem(job, build_evidence_dir(tmp_path)) is None
    artifact.write_bytes(b"older build")                  # the payload matches an older, superseded evidence record
    assert build_runner.installer_input_problem(job, build_evidence_dir(tmp_path)) is not None


def test_another_products_evidence_never_vouches_for_this_installer(tmp_path):
    _build(tmp_path, "dashboard", b"validated", TOKEN_NEW)
    artifact = tmp_path / "release" / build_runner.INSTALLER_INPUTS["screensaver_installer"][1]
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"validated")
    assert "no build evidence for screensaver" in build_runner.installer_input_problem(
        _jobs(tmp_path)["screensaver_installer"], build_evidence_dir(tmp_path))


def test_the_guard_names_the_product_folder_each_installer_script_packages():
    for key, (product, relative) in build_runner.INSTALLER_INPUTS.items():
        script = Path(__file__).resolve().parents[1] / "scripts" / f"SRPSS_{product.title()}_Installer.iss"
        assert relative.startswith(product + "/")
        assert f"..\\release\\{product}\\" in script.read_text(encoding="utf-8")
