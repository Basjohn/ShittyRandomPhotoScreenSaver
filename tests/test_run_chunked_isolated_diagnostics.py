"""Isolated submissions retain their own failure logs and dumps, including duplicate target paths."""
from pathlib import Path
from threading import Lock

import pytest

from tests import _native_coverage, run_chunked as runner


@pytest.fixture
def isolated_runner(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(runner, "_DURATIONS", tmp_path / "durations.json")
    monkeypatch.setattr(runner, "_BASELINE_DURATIONS", tmp_path / "no-baseline.json")
    package = tmp_path / "tests"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "_native_coverage.py").write_bytes(Path(_native_coverage.__file__).read_bytes())
    monkeypatch.setattr(runner, "TESTS_DIR", package)
    runner.LOG_DIR.mkdir()
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    return ["--noconftest", "-p", "no:pytest-qt", "-c", str(config), "-s"]


@pytest.mark.parametrize("persistent", [False, True])
def test_real_same_basename_targets_preserve_each_initial_and_final_result(
        isolated_runner, tmp_path, capsys, persistent):
    targets = []
    for label in ("LEFT", "RIGHT"):
        folder = tmp_path / label.lower()
        folder.mkdir()
        target = folder / "test_same.py"
        target.write_text(f'''
from pathlib import Path
def test_case():
    flag = Path(__file__).with_suffix('.first')
    if not flag.exists():
        flag.write_text('attempted')
        raise AssertionError('FIRST {label}')
    if {persistent and label == 'RIGHT'}:
        raise AssertionError('FINAL {label}')
    print('PASSED {label}')
''', encoding="utf-8")
        targets.append(target)
    assert runner._run_isolated(targets, jobs=2, timeout_seconds=30, extra=isolated_runner) == int(persistent)
    output = capsys.readouterr().out
    for index, (target, label) in enumerate(zip(targets, ("LEFT", "RIGHT")), 1):
        prefix = f"{index:04d}_test_same"
        first = runner.LOG_DIR / "pytest_isolated" / f"{prefix}.under_load.log"
        final = runner.LOG_DIR / "pytest_isolated" / f"{prefix}.log"
        assert f"AssertionError: FIRST {label}" in first.read_text(encoding="utf-8")
        assert str(target) in first.read_text(encoding="utf-8")
        text = final.read_text(encoding="utf-8")
        assert str(target) in text
        if persistent and label == "RIGHT":
            assert "AssertionError: FINAL RIGHT" in text
            assert str(final) in output
        else:
            assert f"PASSED {label}" in text
            assert str(first) in output


def test_repeated_resolved_target_keeps_each_first_dump_and_identifies_its_renamed_path(
        isolated_runner, tmp_path, monkeypatch, capsys):
    counts, lock = {}, Lock()

    def ran(target, *, diagnostic_name, log_dir, **kwargs):
        with lock:
            number = counts.get(diagnostic_name, 0) + 1
            counts[diagnostic_name] = number
        dump = log_dir / f"{diagnostic_name}.dmp"
        dump.write_bytes(f"{diagnostic_name}:{number}".encode())
        (log_dir / f"{diagnostic_name}.log").write_text(
            f"attempt {number}; original dump {dump}", encoding="utf-8")
        return target, 1 if number == 1 else 0, 0.01, "test-owned result"

    monkeypatch.setattr(runner, "_run_isolated_file", ran)
    target = tmp_path / "test_répété.py"
    assert runner._run_isolated([target, target], jobs=2, timeout_seconds=30, extra=[]) == 0
    assert len(counts) == 2 and set(counts.values()) == {2}
    output = capsys.readouterr().out
    for name in counts:
        folder = runner.LOG_DIR / "pytest_isolated"
        preserved = folder / f"{name}.under_load.dmp"
        first = folder / f"{name}.under_load.log"
        assert preserved.read_bytes() == f"{name}:1".encode()
        assert (folder / f"{name}.dmp").read_bytes() == f"{name}:2".encode()
        assert "attempt 1" in first.read_text(encoding="utf-8")
        assert str(preserved) in first.read_text(encoding="utf-8")
        assert "attempt 2" in (folder / f"{name}.log").read_text(encoding="utf-8")
        assert str(first) in output


def test_timeout_dump_uses_submission_identity_for_identical_basenames(tmp_path, monkeypatch):
    class Hung:
        pid = 123
        killed = False

        def wait(self, timeout=None):
            if not self.killed:
                raise runner.subprocess.TimeoutExpired("test-owned child", timeout)
            return 0

        def kill(self):
            self.killed = True

    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: Hung())

    def write_dump(process, path):
        path.write_bytes(path.name.encode())
        return f"test-owned dump: {path}"

    monkeypatch.setattr(runner, "_write_windows_timeout_dump", write_dump)
    for index, parent in enumerate(("left", "right"), 1):
        target = tmp_path / parent / "test_same.py"
        name = f"{index:04d}_test_same"
        actual, code, _elapsed, _summary = runner._run_isolated_file(
            target, timeout_seconds=0.01, extra=[], log_dir=tmp_path, diagnostic_name=name)
        assert actual == target and code == 124
        dump = tmp_path / f"{name}.dmp"
        assert dump.read_bytes() == dump.name.encode()
        assert str(dump) in (tmp_path / f"{name}.log").read_text(encoding="utf-8")
