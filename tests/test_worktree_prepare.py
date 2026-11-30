"""tools/worktree_prepare.py: a new linked worktree gets the recordings (a link, not a copy) and the hook is ours."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import worktree_prepare as wp  # noqa: E402


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


@pytest.fixture()
def clone(tmp_path: Path) -> tuple[Path, Path]:
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q")
    _git(main, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "root")
    (main / wp.RECORDINGS).mkdir(parents=True)
    (main / wp.RECORDINGS / "clip.jsonl").write_text("{}\n", encoding="utf-8")
    tree = main / ".claude" / "worktrees" / "agent-x"
    _git(main, "worktree", "add", "-q", "--detach", str(tree))
    return main, tree


def test_a_linked_worktree_sees_the_main_checkouts_recordings_through_a_link(clone):
    main, tree = clone
    assert wp.is_linked_worktree(tree) and not wp.is_linked_worktree(main)
    assert wp.main_checkout(tree).resolve() == main.resolve()
    assert "linked" in wp.link_recordings(tree, main)
    assert (tree / wp.RECORDINGS / "clip.jsonl").read_text(encoding="utf-8") == "{}\n"
    # A link, not a copy: a recording added in the main checkout appears in the worktree.
    (main / wp.RECORDINGS / "new.jsonl").write_text("[]\n", encoding="utf-8")
    assert (tree / wp.RECORDINGS / "new.jsonl").is_file()
    assert wp.link_recordings(tree, main) == "recordings present"
    assert [p.resolve() for p in wp.linked_worktrees(main)] == [tree.resolve()]


def test_the_hook_runs_only_for_a_new_worktree_and_never_replaces_a_foreign_hook(clone):
    main, _ = clone
    hook = wp.install_hook(main, sys.executable)
    text = hook.read_text(encoding="utf-8")
    assert wp.NULL_ID in text and "worktree_prepare.py" in text and text.rstrip().endswith("exit 0")
    hook.write_text("#!/bin/sh\necho someone else's\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        wp.install_hook(main, sys.executable)
