"""The lead's hook refuses a push whose tests failed or could fail unseen (21 Dec 2026: both happened)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "srpss_helpers.py"


@pytest.fixture
def hook(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("srpss_helpers_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "HERE", str(tmp_path))
    monkeypatch.setattr(module, "STATE", str(tmp_path / "state.json"))
    module.checkout = tmp_path / "repo"
    (module.checkout / "tests").mkdir(parents=True)
    for name in ("test_a.py", "test_b.py"):
        (module.checkout / "tests" / name).write_text("", encoding="utf-8")
    return module


@pytest.mark.parametrize("command, unguarded", [
    ("pytest tests/test_a.py | tail -3\ngit commit -q; git push -q origin main", True),
    ("pytest tests/test_a.py | tail -3 && git push", True),
    ("pytest tests/test_a.py; git push", True),
    ("(pytest tests/test_a.py) & wait\ngit push", True),
    ("if pytest tests/test_a.py | tail -1; then git push; fi", True),
    ("if pytest tests/test_a.py; then echo; else git push; fi", True),
    ("pytest tests/test_a.py > log 2>&1 && git add x && git push -q origin main", False),
    ("if timeout 90 python -m pytest tests/test_a.py > log 2>&1; then git add x && git push; else echo; fi", False),
    ("set -o pipefail\npytest tests/test_a.py | tail -3 && git push", False),
    ("git push && pytest tests/test_a.py", False),
    ("git push -q origin main", False),
])
def test_a_push_beside_tests_must_wait_for_them(hook, command, unguarded):
    assert hook.push_unguarded(command) is unguarded


def _ran(hook, command, out):
    hook.mode_tested({"cwd": str(hook.checkout), "tool_input": {"command": command}, "tool_response": {"stdout": out}})


def _refused(hook, capsys, command="git push", cwd=None):
    capsys.readouterr()
    hook.mode_check({"tool_name": "Bash", "cwd": cwd or str(hook.checkout), "tool_input": {"command": command}})
    out = capsys.readouterr().out
    return bool(out) and json.loads(out)["hookSpecificOutput"].get("permissionDecision") == "deny"


def test_a_failure_stands_until_its_file_passes(hook, capsys):
    assert not _refused(hook, capsys)
    _ran(hook, "pytest tests/test_a.py", "FAILED tests\\test_a.py::test_x - Assertion...\n1 failed, 10 passed in 0.9s")
    assert _refused(hook, capsys)
    assert not _refused(hook, capsys, cwd="F:/another")             # a helper's own checkout is its own matter
    assert not _refused(hook, capsys, "git push  # [tests-ok] a known failure on main")
    _ran(hook, "pytest tests/test_b.py", "3 passed in 0.1s")
    assert _refused(hook, capsys)
    _ran(hook, "pytest tests/test_a.py tests/test_b.py", "14 passed in 0.9s")
    assert not _refused(hook, capsys)


def test_a_run_that_ran_nothing_counts_as_failed(hook, capsys):
    _ran(hook, "pytest tests/test_a.py", "ERROR tests/test_a.py\n1 error in 0.2s")
    assert _refused(hook, capsys)
    _ran(hook, "pytest tests/test_a.py", "11 passed in 0.2s")
    _ran(hook, "pytest tests -k nothing", "no tests ran in 0.01s")
    assert _refused(hook, capsys)
    _ran(hook, "pytest tests/test_a.py", "11 passed in 0.2s")
    assert not _refused(hook, capsys)


def test_another_tools_help_in_the_call_does_not_hide_the_tests(hook, capsys):
    _ran(hook, "pytest tests/test_a.py", "FAILED tests/test_a.py::test_x - no\n1 failed in 0.9s")
    _ran(hook, "pytest --help", "usage: pytest\n  --lf  rerun the 1 failed, 10 passed")
    assert _refused(hook, capsys)
    _ran(hook, "(python tools/some_tool.py --help) & (pytest tests/test_a.py) & wait", "11 passed in 0.2s")
    assert not _refused(hook, capsys)


def test_a_failure_goes_with_its_file_or_its_checkout(hook, capsys):
    failed = "FAILED tests/test_a.py::test_x - no\n1 failed in 0.9s"
    _ran(hook, "pytest tests/test_a.py", failed)
    (hook.checkout / "tests" / "test_a.py").unlink()
    _ran(hook, "pytest tests/test_b.py", "3 passed in 0.1s")
    assert not _refused(hook, capsys)


def _told(hook, capsys, command, agent=None):
    capsys.readouterr()
    hook.mode_check({"tool_name": "Bash", "cwd": str(hook.checkout), "session_id": "s", "agent_id": agent, "tool_input": {"command": command}})
    return capsys.readouterr().out


def test_a_reminder_comes_once_for_a_context(hook, capsys):
    whole = "python tests/run_chunked.py --chunks 8 --jobs 3"
    assert "whole suite" in _told(hook, capsys, whole)
    assert not _told(hook, capsys, whole)
    assert "whole suite" in _told(hook, capsys, whole, agent="helper")
    assert "QPA" in _told(hook, capsys, "QT_QPA_PLATFORM=offscreen python x.py")      # another slip still gets its own


@pytest.mark.parametrize("command", ["python tests/run_chunked.py --chunks 8 tests/test_a.py", "grep -n jobs tests/run_chunked.py", "git push"])
def test_what_is_no_slip_gets_no_reminder(hook, capsys, command):
    assert not _told(hook, capsys, command)
