"""The lead's hook refuses a brief that asks for what the operator has ruled out, or that leaves out their words (26 Dec 2026)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "srpss_helpers.py"
SAID = "the surface was always supposed to use crooked teapots and nothing else"


@pytest.fixture
def refusal(tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("srpss_helpers_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "HERE", str(tmp_path))
    monkeypatch.setattr(module, "REPO", str(tmp_path))
    typed = tmp_path / "session.jsonl"
    typed.write_text(json.dumps({"type": "user", "message": {"content": SAID}}, separators=(",", ":")) + "\n"
                     + json.dumps({"type": "assistant", "message": {"content": "the lead made this up by itself"}},
                                  separators=(",", ":")) + "\n", encoding="utf-8")

    def ask(text, tool="SendMessage", **more):
        capsys.readouterr()
        given = {"prompt": text, **more} if tool == "Agent" else {"message": text, **more}
        module.mode_check({"tool_name": tool, "transcript_path": str(typed), "tool_input": given})
        out = capsys.readouterr().out
        answer = json.loads(out)["hookSpecificOutput"] if out.strip() else {}
        return answer.get("permissionDecisionReason", "") if answer.get("permissionDecision") == "deny" else ""

    return ask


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
    ("Run the pair on OpenGL too. [operator-ok: don't make opengl worse]", False),
])
def test_what_the_operator_ruled_out_does_not_go_out(refusal, text, refused):
    assert bool(refusal(text)) is refused


@pytest.mark.parametrize("head, refused", [
    ("", "Operator's words"),
    ("Operator's words: they want it nicer.\n", "quotation"),
    ('Operator\'s words: "the lead made this up by itself"\n', "never wrote"),
    ('Operator\'s words: "supposed to use crooked teapots"\n', ""),
    ('**Operator\'s words:** "the surface was always ... crooked teapots and nothing else"\n', ""),
    ("Operator's words: none, the audit of the store asks for it.\n", ""),
])
def test_a_builders_brief_quotes_the_operator(refusal, head, refused):
    said = refusal(head + "Mend the store's lock.", tool="Agent", subagent_type="general-purpose")
    assert (refused in said) if refused else not said


def test_a_brief_that_draws_names_what_it_is_drawn_with(refusal):
    brief = "Operator's words: none, a study.\nBuild the plates in their shader."
    assert "Drawn with" in refusal(brief, tool="Agent", subagent_type="general-purpose")
    assert not refusal(brief + "\nDrawn with: mesh shaders.", tool="Agent", subagent_type="general-purpose")


def test_an_audit_and_a_lookup_need_no_such_lines(refusal):
    assert not refusal("You audit one step of the shaders. Report by weight.", tool="Agent", subagent_type="general-purpose")
    assert not refusal("Where is the ice drawn?", tool="Agent", subagent_type="Explore")
