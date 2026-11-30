"""tools/worktree_prepare.py: a new linked worktree gets the recordings as hard links (never a folder junction: removing
the worktree must never delete the main checkout's recordings) and the hook is ours."""
from __future__ import annotations

import os
import shutil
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


def test_a_linked_worktree_gets_hard_links_and_removing_it_keeps_the_main_recordings(clone):
    main, tree = clone
    assert wp.is_linked_worktree(tree) and not wp.is_linked_worktree(main)
    assert wp.main_checkout(tree).resolve() == main.resolve()
    folder = tree / wp.RECORDINGS
    assert "hard-linked" in wp.link_recordings(tree, main)
    assert not wp._is_folder_link(folder)
    assert folder.joinpath("clip.jsonl").read_text(encoding="utf-8") == "{}\n"
    assert folder.joinpath("clip.jsonl").stat().st_nlink >= 2          # the same file, not a copy
    # A recording added later in the main checkout arrives on the next run.
    (main / wp.RECORDINGS / "new.jsonl").write_text("[]\n", encoding="utf-8")
    assert "1 new" in wp.link_recordings(tree, main)
    assert wp.link_recordings(tree, main) == "recordings present"
    assert [p.resolve() for p in wp.linked_worktrees(main)] == [tree.resolve()]
    # The loss of 30 Nov: removing the worktree must leave every main recording in place.
    _git(main, "worktree", "remove", "--force", str(tree))
    assert sorted(p.name for p in (main / wp.RECORDINGS).iterdir()) == ["clip.jsonl", "new.jsonl"]
    assert (main / wp.RECORDINGS / "clip.jsonl").read_text(encoding="utf-8") == "{}\n"


def test_an_old_folder_junction_is_replaced_without_touching_its_target(clone):
    main, tree = clone
    folder = tree / wp.RECORDINGS
    if folder.exists():
        shutil.rmtree(folder)
    folder.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(folder), str(main / wp.RECORDINGS)], check=True,
                       capture_output=True)
    else:
        folder.symlink_to(main / wp.RECORDINGS, target_is_directory=True)
    assert wp._is_folder_link(folder)
    wp.link_recordings(tree, main)
    assert not wp._is_folder_link(folder) and folder.joinpath("clip.jsonl").is_file()
    assert (main / wp.RECORDINGS / "clip.jsonl").read_text(encoding="utf-8") == "{}\n"


def test_the_hook_runs_only_for_a_new_worktree_and_never_replaces_a_foreign_hook(clone):
    main, _ = clone
    hook = wp.install_hook(main, sys.executable)
    text = hook.read_text(encoding="utf-8")
    assert wp.NULL_ID in text and "worktree_prepare.py" in text and text.rstrip().endswith("exit 0")
    hook.write_text("#!/bin/sh\necho someone else's\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        wp.install_hook(main, sys.executable)
