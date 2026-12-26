"""The lead's hook refuses a brief that asks for what the operator has ruled out, that does not say what they
asked for, and a commit whose pages quote them (26 Dec 2026)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "srpss_helpers.py"


@pytest.fixture
def hook(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("srpss_helpers_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "HERE", str(tmp_path))
    return module


def _denied(hook, capsys, tool, given, **payload):
    capsys.readouterr()
    hook.mode_check({"tool_name": tool, "tool_input": given, **payload})
    out = capsys.readouterr().out
    answer = json.loads(out)["hookSpecificOutput"] if out.strip() else {}
    return answer.get("permissionDecisionReason", "") if answer.get("permissionDecision") == "deny" else ""


@pytest.fixture
def refusal(hook, capsys):
    return lambda text, tool="SendMessage", **more: _denied(
        hook, capsys, tool, {"prompt" if tool == "Agent" else "message": text, **more})


@pytest.mark.parametrize("text, refused", [
    ("Prove the numbers on both APIs with validation.", True),
    ("Then run the control pair on OpenGL too.", True),
    ("The pass needs a vertex form beside it.", True),
    ("Give cards without mesh shaders a simple sheet.", True),
    ("A card without them draws the flat one.", True),
    ("The floor is a height map with steps between its cells.", True),
    ("Vulkan only: no OpenGL version, proof or run.", False),
    ("No thought goes to cards without mesh shaders, and no second form is built.", False),
    ("The height map stays behind the mesh shader plates.", False),
    ("In every card style the card closes up without it.", False),
    ("What OpenGL draws today keeps working.", False),
    ("Run the pair on OpenGL too. [operator-ok: what it draws today may not get worse]", False),
])
def test_what_the_operator_ruled_out_does_not_go_out(refusal, text, refused):
    assert bool(refusal(text)) is refused


@pytest.mark.parametrize("head, refused", [
    ("", True),
    ("Asked for: it.\n", True),
    ("Asked for: the store never loses a change when two windows save at once.\n", False),
    ("**Asked for:** the store never loses a change when two windows save at once.\n", False),
    ("Asked for: none, the audit of the store found it.\n", False),
])
def test_a_builders_brief_says_what_the_operator_wants(refusal, head, refused):
    assert ("Asked for" in refusal(head + "Mend the store's lock.", tool="Agent", subagent_type="general-purpose")) is refused


def test_a_brief_that_draws_names_what_it_is_drawn_with(refusal):
    brief = "Asked for: none, a study of the form.\nBuild the plates in their shader."
    assert "Drawn with" in refusal(brief, tool="Agent", subagent_type="general-purpose")
    assert not refusal(brief + "\nDrawn with: mesh shaders.", tool="Agent", subagent_type="general-purpose")


@pytest.mark.parametrize("title, text, refused", [
    ("Round three: softer edges", "Make the edges softer.", True),
    ("Softer edges", "Round 5. Make the edges softer.", True),
    ("Round three: softer edges", "Make the edges softer.\nSame way because: the last two halved the noise.", False),
    ("Round three: real bodies", "New way: bodies in mesh shaders.", False),
    ("Round two: softer edges", "Make the edges softer.", False),
])
def test_a_third_round_puts_the_way_in_question(refusal, title, text, refused):
    assert ("third round" in refusal(text, summary=title)) is refused


def test_an_audit_and_a_lookup_need_no_such_lines(refusal):
    assert not refusal("You audit one step of the shaders. Report by weight.", tool="Agent", subagent_type="general-purpose")
    assert not refusal("Where is the ice drawn?", tool="Agent", subagent_type="Explore")


@pytest.mark.parametrize("line, command, refused", [
    ('- [ ] A row for the GPU (operator, 26 Dec: "show me the load").', "git add Page.md && git commit -m x", True),
    ("- [ ] A row for the GPU: its load in per cent, styled as the others (operator, 26 Dec).", "git commit -am x", False),
    ('- [ ] A row that reads "GPU LOAD 22%" (operator, 26 Dec).', "git commit -am x", False),
    ('- The volume stays low (operator: "never above -40 dB").', "git commit -am x  # [quote-ok]", False),
    ('- [ ] A row for the GPU (operator, 26 Dec: "show me the load").', "git status", False),
])
def test_a_commit_retells_the_operator(hook, capsys, tmp_path, line, command, refused):
    run = lambda *args: subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    run("init", "-q")
    page = tmp_path / "Page.md"
    page.write_text('An older line (operator: "already there").\n', encoding="utf-8")
    run("add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "first")
    page.write_text('An older line (operator: "already there").\n' + line + "\n", encoding="utf-8")
    assert ("quotes the operator" in _denied(hook, capsys, "Bash", {"command": command}, cwd=str(tmp_path))) is refused
