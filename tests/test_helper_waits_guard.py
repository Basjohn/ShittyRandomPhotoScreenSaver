"""What the hook tells a helper about its context: a helper that only waits for its own run is refused, because each wake
reads all of it again (26 Dec 2026), and one past the handover point is told so when it happens (27 Dec 2026)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "srpss_helpers.py"


@pytest.fixture(scope="module")
def hook():
    spec = importlib.util.spec_from_file_location("srpss_helpers_waits_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("command, waits", [
    ("sleep 200", True),
    ("sleep 45; cat D:/out/run.output", True),
    ("Start-Sleep -Seconds 300; Get-Content D:/out/run.output -Tail 5", True),
    ("$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' }; Start-Sleep 300; $p", True),
    ("until grep -q done D:/out/run.output; do sleep 5; done", True),
    ("sleep 5; tail -3 D:/out/run.output", False),
    ("Wait-Process -Id 28252 -Timeout 590; Get-Content D:/out/run.output", False),      # ends with the run itself
    ("python tools/run_turn.py --until 'ice: tests'", False),
    ("python tools/preview.py --hidden & sleep 40; python tools/picture.py", False),
    ("\"F:/x/.venv/Scripts/python.exe\" main.py & sleep 40; kill $!", False),
    ("Start-Process app.exe; Start-Sleep 40; Get-Content app.log", False),
    ("grep -rn 'sleep(200)' core", False),
    ("git status --short", False),
])
def test_only_a_command_that_started_nothing_counts_as_waiting(hook, command, waits):
    assert hook.only_waits(command) is waits


@pytest.mark.parametrize("agent, refused", [("a1", True), (None, False)])
def test_the_helper_is_refused_and_told_what_to_do(hook, capsys, agent, refused):
    hook.mode_check({"tool_name": "Bash", "agent_id": agent, "tool_input": {"command": "sleep 200"}})
    out = capsys.readouterr().out
    assert bool(out) is refused
    if refused:
        told = json.loads(out)["hookSpecificOutput"]
        assert told["permissionDecision"] == "deny" and "--until" in told["permissionDecisionReason"]


@pytest.mark.parametrize("said, sent_back", [
    ("The run is still running.", True),
    ("Six controls are caught. " * 40 + "A run is queued; its completion notice wakes me.", True),
    ("The run is going now, and I'm waiting for its completion notice.\n\n" + "The cause was a page read twice. " * 40, True),
    ("Done: committed as abc1234. The dialog no longer hangs waiting for the worker. " * 12, False),
    ("Done: committed as abc1234, 351 tests passed. " * 20, False),
])
def test_a_helper_that_stops_only_to_wait_is_sent_back(hook, capsys, monkeypatch, said, sent_back):
    monkeypatch.setattr(hook, "_last_assistant_text", lambda payload: said)
    hook.mode_substop({})
    out = capsys.readouterr().out
    assert bool(out) is sent_back
    hook.mode_substop({"stop_hook_active": True})
    assert not capsys.readouterr().out


def test_a_picture_without_a_note_goes_out_with_a_reminder(hook, tmp_path, capsys):
    """A second pair of eyes is a guideline: the hook reminds of it and holds nothing back (operator, 26 Dec 2026)."""
    import os
    picture, audit, words = tmp_path / "round.png", tmp_path / "AUDIT.md", tmp_path / "notes.md"
    picture.write_bytes(b"x"), words.write_text("x")

    def reminded(*files):
        hook.mode_check({"tool_name": "SendUserFile", "tool_input": {"files": [str(name) for name in files]}})
        said = capsys.readouterr().out
        if said:
            assert "permissionDecision" not in json.loads(said)["hookSpecificOutput"]
        return bool(said)

    assert reminded(picture) and reminded(words, picture) and not reminded(words)
    audit.write_text("what was seen")
    assert not reminded(picture)
    os.utime(picture, (audit.stat().st_mtime + 60,) * 2)      # drawn anew since
    assert reminded(picture)


@pytest.fixture
def helper_at(hook, tmp_path, monkeypatch):
    """What the hook says at a tool call while the helper ``a1`` stands at so many tokens."""
    monkeypatch.setattr(hook, "STATE", str(tmp_path / "state.json"))
    helpers = tmp_path / "session" / "subagents"
    helpers.mkdir(parents=True)

    def said(tokens, capsys, tool="Bash", agent="a1", **given):
        answer = {"parentUuid": "x", "type": "assistant", "message": {"usage": {
            "input_tokens": 3, "cache_read_input_tokens": tokens - 1003, "cache_creation_input_tokens": 1000}}}
        later = {"type": "api-request-blob", "message": "\"type\":\"assistant\" \"usage\"" + "x" * 400_000}
        with open(helpers / "agent-a1.jsonl", "a", encoding="utf-8") as transcript:
            transcript.write("".join(json.dumps(row, separators=(",", ":")) + "\n" for row in (answer, later)))
        capsys.readouterr()
        hook.mode_check({"tool_name": tool, "session_id": "s", "agent_id": agent, "tool_input": given or {"command": "git status"},
                         "transcript_path": str(tmp_path / "session.jsonl")})
        out = capsys.readouterr().out
        told = json.loads(out)["hookSpecificOutput"] if out else {}
        assert "permissionDecision" not in told                     # it is said, never enforced
        return told.get("additionalContext", "")

    return said


def test_a_helper_hears_of_the_handover_when_it_gets_there(helper_at, capsys):
    assert not helper_at(350_000, capsys)
    assert "404k" in helper_at(404_000, capsys)
    assert not helper_at(430_000, capsys)                           # once is enough for a while
    assert "460k" in helper_at(460_000, capsys)
    assert not helper_at(110_000, capsys)                           # compacted
    assert "401k" in helper_at(401_000, capsys)


def test_the_lead_hears_of_it_when_it_writes_to_such_a_helper(helper_at, capsys):
    letter = {"tool": "SendMessage", "agent": None, "message": "One correction: the edge is still stepped.", "to": "a1"}
    assert not helper_at(320_000, capsys, **letter)
    assert "a1 holds 440k" in helper_at(440_000, capsys, **letter)
    assert not helper_at(440_000, capsys, **{**letter, "to": "somebody else"})
    assert not helper_at(440_000, capsys, agent=None)               # the lead's own commands say nothing about it
