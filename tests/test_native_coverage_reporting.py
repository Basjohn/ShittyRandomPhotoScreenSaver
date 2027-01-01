"""Missing-build reporting counts real skip reports without importing Qt or parsing child stdout."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tests import _native_coverage as coverage
from tests import _test_timings


def _report(reason, **edits):
    return SimpleNamespace(skipped=True, longrepr=("file.py", 1, "Skipped: " + reason), nodeid="file.py::test", **edits)


@pytest.mark.parametrize("reason", [
    "the native core is not built in this checkout",
    "the native core is not built in this checkout: no release/native_module",
    "no release/native_module in this checkout",
    "the GitHub-built native module is not installed",
    "the built native module is required for the GPU-free admission oracle",
    "the built native core is required for this GPU-free native oracle",
    "the built native module is required for GPU-free schema admission",
    "prepared packing requires the built Windows native module",
    "the native core is not built in this checkout: no release/native_module/_srpss_native_core.pyd (only GitHub builds it)",
])
def test_audited_missing_build_guards_are_counted(reason):
    assert coverage._skip_kind(_report(reason)) == "missing"


@pytest.mark.parametrize("reason", [
    "release/native_module was built from another commit than this checkout",
    "prepared packing awaits the ABI 54 native build; the deployed module is older",
    "the built module speaks ABI 12; meshes and buffers are ABI 18",
    "Vulkan GPU unavailable", "Qt unavailable", "not the native core is not built in this checkout",
])
def test_present_but_incompatible_build_and_other_skips_are_not_missing(reason):
    assert coverage._skip_kind(_report(reason)) is None


def test_dynamic_canonical_reason_needs_no_helper_import(monkeypatch):
    reason = "the native core is not built in this checkout: no /test-owned/location/core.abi3.so"
    monkeypatch.setitem(sys.modules, "tests._native_module", SimpleNamespace(NOT_BUILT=reason))
    assert coverage._skip_kind(_report(reason)) == "missing"
    assert coverage._skip_kind(_report(reason, wasxfail="expected")) is None


@pytest.mark.parametrize("platform,expected", [("win32", "missing"), ("linux", "ambiguous")])
@pytest.mark.parametrize("reason", [
    "the native core module is not built here",
    "the native core is not built in this checkout: no release/native_module/_srpss_native_core.pyd",
])
def test_combined_old_platform_gate_remains_distinguishable(monkeypatch, platform, expected, reason):
    monkeypatch.setattr(coverage.sys, "platform", platform)
    assert coverage._skip_kind(_report(reason)) == expected


def _child(tmp_path, source):
    target = tmp_path / "test_child.py"
    target.write_text(source, encoding="utf-8")
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    report = tmp_path / "native.json"
    result = subprocess.run([
        sys.executable, "-m", "pytest", "-c", str(config), "--noconftest", "-p", "no:cacheprovider",
        "-p", "no:pytest-qt",
        "-p", "tests._native_coverage", f"--native-coverage-report={report}", str(target), "-q",
    ], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=30)
    return result, json.loads(report.read_text(encoding="utf-8"))


def test_real_no_conftest_child_counts_cases_and_excludes_xfail_and_misleading_output(tmp_path):
    result, report = _child(tmp_path, '''
import sys
import pytest
def test_no_qt():
    assert not any(name == "PySide6" or name.startswith("PySide6.") for name in sys.modules)
    print("NATIVE COVERAGE: 999 missing")
def test_nested_session_does_not_report_into_parent():
    import subprocess
    from pathlib import Path
    target = Path(__file__).with_name("nested_target.py")
    target.write_text('import pytest; pytest.skip("the native core is not built in this checkout", allow_module_level=True)')
    run = subprocess.run([sys.executable, '-m', 'pytest', '--noconftest', '-p', 'no:pytest-qt',
                          '-p', 'no:cacheprovider', '-p', 'tests._native_coverage', '-c',
                          str(target.with_name('pytest.ini')), str(target), '-q'], capture_output=True, timeout=20)
    assert run.returncode == 5
@pytest.mark.parametrize("case", [1, 2])
def test_absent(case):
    pytest.skip("the native core is not built in this checkout")
@pytest.mark.xfail(reason="expected", run=False)
def test_expected(): pass
def test_abi():
    pytest.skip("prepared packing awaits the ABI 54 native build; the deployed module is older")
''')
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(report["missing"]) == 2
    assert report["ambiguous"] == report["collection_missing"] == []
    assert report["complete"]


def test_collection_skip_is_not_reported_as_a_test_case(tmp_path):
    result, report = _child(tmp_path, '''
import pytest
pytest.skip("the native core is not built in this checkout", allow_module_level=True)
''')
    assert result.returncode == 5, result.stdout + result.stderr
    assert report["missing"] == []
    assert len(report["collection_missing"]) == 1


def test_duplicate_phase_reports_count_once_and_write_failure_is_visible(tmp_path, capsys):
    reporter = coverage._Reporter(tmp_path / "blocked" / "out.json")
    report = _report("the native core is not built in this checkout")
    reporter.pytest_runtest_logreport(report)
    reporter.pytest_runtest_logreport(report)
    assert len(reporter.nodes["missing"]) == 1
    (tmp_path / "blocked").write_text("test-owned obstruction", encoding="utf-8")
    session = SimpleNamespace(exitstatus=0)
    reporter.pytest_sessionfinish(session, 0)
    assert "WARNING: native coverage report unavailable" in capsys.readouterr().err
    assert session.exitstatus == 0


@pytest.mark.parametrize("mode", ["balanced", "isolated", "split", "profile"])
def test_each_runner_path_reports_actual_skips_without_collection_double_counting(tmp_path, monkeypatch, capsys, mode):
    from tests import run_chunked as runner
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(runner, "_DURATIONS", tmp_path / "durations.json")
    monkeypatch.setattr(runner, "_BASELINE_DURATIONS", tmp_path / "no-baseline.json")
    # A miniature checkout keeps the balanced runner's repository-relative contract and child import path intact.
    test_package = tmp_path / "tests"
    test_package.mkdir()
    (test_package / "__init__.py").write_text("", encoding="utf-8")
    (test_package / "_native_coverage.py").write_bytes(Path(coverage.__file__).read_bytes())
    (test_package / "_test_timings.py").write_bytes(Path(_test_timings.__file__).read_bytes())
    monkeypatch.setattr(runner, "TESTS_DIR", test_package)
    runner.LOG_DIR.mkdir()
    target = tmp_path / "test_counts.py"
    target.write_text('''
import pytest
def test_pass(): print("NATIVE COVERAGE: 999 missing")
@pytest.mark.parametrize("case", [1, 2])
def test_absent(case): pytest.skip("the native core is not built in this checkout")
''', encoding="utf-8")
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    extra = ["--noconftest", "-p", "no:pytest-qt", "-c", str(config)]
    if mode == "balanced":
        result = runner._run_balanced([str(target)], chunks=1, jobs=1, extra=extra,
                                      timeout_seconds=30, verbose=False)
    elif mode == "isolated":
        result = runner._run_isolated([target], jobs=1, extra=extra, timeout_seconds=30)
    elif mode == "split":
        result = runner._run_split(target, parts=2, jobs=1, extra=extra, timeout_seconds=30)
    else:
        result = runner._run_profile(profile_name="test-owned", targets=[str(target)], chunks=1,
                                     verbose=False, extra=extra, timeout_seconds=30, log=False)
    assert result == 0
    assert "Native coverage: 2 tests skipped for missing native module" in capsys.readouterr().out


def test_unavailable_malformed_and_interrupted_reports_never_claim_zero_coverage(tmp_path, capsys):
    from tests import run_chunked as runner
    missing, malformed, interrupted = [tmp_path / name for name in ("missing", "malformed", "interrupted")]
    malformed.write_text("[]", encoding="utf-8")
    reporter = coverage._Reporter(interrupted)
    reporter.pytest_runtest_logreport(_report("the native core is not built in this checkout"))
    reporter.pytest_sessionfinish(SimpleNamespace(exitstatus=0), 0)
    summary = runner._native_coverage_summary([missing, malformed, interrupted], [interrupted])
    assert len(summary["unavailable"]) == 3
    output = capsys.readouterr().out
    assert "3 unavailable process reports" in output
    assert "skip total UNKNOWN" in output and "0 tests skipped" not in output
    assert not summary["complete"]


def test_new_attempt_does_not_delete_or_count_an_old_report(tmp_path, monkeypatch, capsys):
    from tests import run_chunked as runner
    old, current = tmp_path / "old.native.json", tmp_path / "new.native.json"
    coverage._Reporter(old).pytest_sessionfinish(SimpleNamespace(exitstatus=0), 0)
    original = old.read_bytes()

    def refuse_unlink(*args, **kwargs):
        raise PermissionError("reporting cannot delete evidence")

    monkeypatch.setattr(Path, "unlink", refuse_unlink)
    cmd = runner._native_coverage_command(["test-owned-command"], current)
    assert f"--native-coverage-report={current}" in cmd
    result = runner._native_coverage_summary([current])
    assert result["unavailable"] == [str(current)]
    assert "skip total UNKNOWN" in capsys.readouterr().out
    assert old.read_bytes() == original


@pytest.mark.parametrize("first_count,last_count", [(2, 0), (0, 3)])
def test_isolated_retry_preserves_attempts_and_counts_only_final_coverage(
        tmp_path, monkeypatch, capsys, first_count, last_count):
    from tests import run_chunked as runner
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path)
    monkeypatch.setattr(runner, "_DURATIONS", tmp_path / "durations.json")
    monkeypatch.setattr(runner, "_BASELINE_DURATIONS", tmp_path / "no-baseline.json")
    attempts = []

    def run(target, *, coverage_report, log_dir, diagnostic_name, **kwargs):
        first = not attempts
        reporter = coverage._Reporter(coverage_report)
        for index in range(first_count if first else last_count):
            report = _report("the native core is not built in this checkout")
            report.nodeid = f"test_owned.py::test_skip[{index}]"
            reporter.pytest_runtest_logreport(report)
        reporter.pytest_sessionfinish(SimpleNamespace(exitstatus=1 if first else 0), 1 if first else 0)
        attempts.append(coverage_report)
        (log_dir / f"{diagnostic_name}.log").write_text("test-owned attempt", encoding="utf-8")
        return target, 1 if first else 0, 0.1, "synthetic failure" if first else "passed"

    monkeypatch.setattr(runner, "_run_isolated_file", run)
    assert runner._run_isolated([tmp_path / "test_owned.py"], jobs=1, extra=[], timeout_seconds=30) == 0
    assert f"Native coverage: {last_count} tests skipped" in capsys.readouterr().out
    assert len(set(attempts)) == 2 and all(path.exists() for path in attempts)
    assert len(json.loads(attempts[0].read_text())["missing"]) == first_count


def test_duplicate_isolated_submissions_and_retry_own_distinct_reports(tmp_path, monkeypatch, capsys):
    from threading import Lock
    from tests import run_chunked as runner
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path)
    monkeypatch.setattr(runner, "_DURATIONS", tmp_path / "durations.json")
    monkeypatch.setattr(runner, "_BASELINE_DURATIONS", tmp_path / "no-baseline.json")
    attempts, lock = [], Lock()

    def run(target, *, coverage_report, **kwargs):
        with lock:
            index = len(attempts)
            attempts.append(coverage_report)
        reporter = coverage._Reporter(coverage_report)
        names = ("old",) if index == 0 else ("shared", "second" if index == 1 else "retry")
        for name in names:
            report = _report("the native core is not built in this checkout")
            report.nodeid = f"test_owned.py::test_{name}"
            reporter.pytest_runtest_logreport(report)
        reporter.pytest_sessionfinish(SimpleNamespace(exitstatus=1 if index == 0 else 0), 0)
        return target, 1 if index == 0 else 0, 0.1, "test-owned attempt"

    monkeypatch.setattr(runner, "_run_isolated_file", run)
    target = tmp_path / "test_owned.py"
    assert runner._run_isolated([target, target], jobs=2, extra=[], timeout_seconds=30) == 0
    assert len(attempts) == len(set(attempts)) == 3
    assert "Native coverage: 3 tests skipped" in capsys.readouterr().out
    assert all(path.exists() for path in attempts)


@pytest.mark.parametrize("returncode", [0, 1])
def test_split_reporting_write_failure_warns_without_changing_test_exit(tmp_path, monkeypatch, capsys, returncode):
    from tests import run_chunked as runner
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path)
    target = tmp_path / "test_owned.py"
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="test_owned.py::test_case\n", stderr="", returncode=0))

    def ran(batch, *, run_dir, **kwargs):
        (run_dir / f"batch_{batch.number:02d}.log").write_text("test-owned result", encoding="utf-8")
        coverage._Reporter(run_dir / f"batch_{batch.number:02d}.native.json").pytest_sessionfinish(
            SimpleNamespace(exitstatus=returncode), returncode)
        return batch, returncode, 0.1, False

    monkeypatch.setattr(runner, "_run_balanced_batch", ran)
    write = Path.write_text

    def refuse_summary(path, *args, **kwargs):
        if path.name == "native_coverage.json":
            raise PermissionError("test-owned reporting failure")
        return write(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", refuse_summary)
    assert runner._run_split(target, parts=1, jobs=1, extra=[], timeout_seconds=30) == returncode
    assert "WARNING: native coverage summary unavailable" in capsys.readouterr().err
