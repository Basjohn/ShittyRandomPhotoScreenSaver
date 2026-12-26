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


# ------------------------------------------------------------------------------------------------ the native module


def _head(repo: Path) -> str:
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)
    return _head(repo)


def _core(repo: Path, abi: str) -> str:
    (repo / "native" / "core").mkdir(parents=True, exist_ok=True)
    (repo / "native" / "core" / "abi.txt").write_text(abi, encoding="utf-8")
    return _commit(repo, f"core {abi}")


@pytest.fixture()
def built(tmp_path: Path) -> tuple[Path, Path]:
    """A temporary main checkout holding a fake GitHub-built module, and a linked worktree cut from it."""
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q")
    (main / ".gitignore").write_text("release/\n", encoding="utf-8")
    _core(main, "66")
    module = main / wp.NATIVE_MODULE
    module.mkdir(parents=True)
    (module / "core.pyd").write_text("module", encoding="utf-8")
    tree = tmp_path / "wt"
    _git(main, "worktree", "add", "-q", "--detach", str(tree))
    return main, tree


def test_the_native_module_is_copied_only_where_native_core_is_the_one_it_was_built_from(built):
    main, tree = built
    (main / "other.txt").write_text("outside native/core", encoding="utf-8")
    _commit(main, "unrelated")
    assert "copied" in wp.link_native_module(tree, main)
    assert (tree / wp.NATIVE_MODULE / "core.pyd").read_text(encoding="utf-8") == "module"
    assert wp.link_native_module(tree, main) == "native module present"


def test_a_worktree_on_another_native_core_gets_no_module_and_is_told_the_github_build(built):
    main, tree = built
    commit = _core(tree, "65")
    said = wp.link_native_module(tree, main)
    assert "NOT copied" in said and commit[:12] in said and "GitHub build" in said
    assert not (tree / "release").exists()


@pytest.mark.parametrize("beside", ["python/some_check.py", "NOTES.md"])
def test_what_is_not_compiled_does_not_refuse_the_module(built, beside):
    main, tree = built
    changed = tree / wp.NATIVE_TREE / beside
    changed.parent.mkdir(parents=True, exist_ok=True)
    changed.write_text("print('checked')", encoding="utf-8")
    _commit(tree, "beside the core")
    assert "copied from" in wp.link_native_module(tree, main)


def test_the_manifests_build_commit_decides_not_the_main_checkouts_head(built):
    main, tree = built
    head = _head(main)
    (main / wp.NATIVE_MODULE / "remote_build_manifest.json").write_text(f'{{"commit": "{head}"}}', encoding="utf-8")
    _core(main, "67")                                   # main moved on after the module was built
    other = tree.parent / "wt2"
    _git(main, "worktree", "add", "-q", "--detach", str(other))   # cut from the new head: not what was built
    assert "copied" in wp.link_native_module(tree, main)
    assert "NOT copied" in wp.link_native_module(other, main)


def test_a_module_from_before_a_merge_of_another_core_is_replaced(built):
    main, tree = built

    def build(abi: str) -> None:
        commit = _core(main, abi)
        (main / wp.NATIVE_MODULE / "core.pyd").write_text(f"module {abi}", encoding="utf-8")
        (main / wp.NATIVE_MODULE / "remote_build_manifest.json").write_text(f'{{"commit": "{commit}"}}', encoding="utf-8")

    def here() -> str:
        return (tree / wp.NATIVE_MODULE / "core.pyd").read_text(encoding="utf-8")

    build("67")
    _git(tree, "checkout", "-q", "--detach", _head(main))
    assert "copied" in wp.link_native_module(tree, main) and here() == "module 67"
    build("68")
    assert wp.link_native_module(tree, main) == "native module present" and here() == "module 67"      # not merged yet
    _git(tree, "checkout", "-q", "--detach", _head(main))
    assert "copied" in wp.link_native_module(tree, main) and here() == "module 68"
    _core(tree, "69")                                       # nobody has built this one: said, and nothing is thrown away
    assert "NOT copied" in wp.link_native_module(tree, main) and here() == "module 68"


def test_a_main_checkout_without_a_module_is_reported_not_raised(built):
    main, tree = built
    shutil.rmtree(main / "release")
    assert "no native module" in wp.link_native_module(tree, main)


@pytest.mark.skipif(sys.platform != "win32", reason="the scratch-drive layout of agent worktrees is this "
                    "Windows machine's (artifact_paths.link_worktree_artifacts links nothing elsewhere)")
def test_prepare_links_the_artifact_folders_before_anything_writes_there(clone, tmp_path, monkeypatch):
    """20 Dec: a test that wrote evidence by a hand-built path made a real ``.artifacts/evidence`` mid-suite, and every
    ``artifact_paths`` use after it refused the worktree. Preparing a worktree makes the three junctions first."""
    from tools import artifact_paths

    main, tree = clone
    drive = tmp_path / "drive"
    drive.mkdir()                                     # the scratch drive exists (absent, nothing is linked)
    monkeypatch.setattr(artifact_paths, "SCRATCH_DRIVE_ROOT", drive)
    order = []
    monkeypatch.setattr(wp, "link_recordings", lambda root, main: order.append("recordings") or "ok")
    monkeypatch.setattr(wp, "link_native_module", lambda root, main: order.append("native") or "ok")
    monkeypatch.setattr(wp, "build_packs", lambda root, python: order.append("packs") or "ok")
    real_link = wp.link_artifacts
    monkeypatch.setattr(wp, "link_artifacts", lambda root: order.append("artifacts") or real_link(root))
    wp.prepare(tree, sys.executable)
    assert order[0] == "artifacts"
    for name in ("webp", "evidence", "scratch"):
        assert artifact_paths.junction_target(tree / ".artifacts" / name) is not None, name
    (tree / ".artifacts" / "evidence" / "hand_built").mkdir(parents=True)     # a write by a hand-built path ...
    assert (drive / "worktrees" / tree.name / "evidence" / "hand_built").is_dir()   # ... lands on the drive
    assert wp.link_artifacts(tree) == "artifact folders linked"              # again: nothing new, no refusal


def test_an_unreadable_recording_is_a_reported_hard_stop_not_a_crash(clone, monkeypatch):
    """20 Dec: after a reinstall the recordings' permissions named the old account; preparing raised PermissionError."""
    from tools import recording_corpus as corpus

    main, tree = clone
    monkeypatch.setattr(wp, "_admitted", lambda main: {"clip.jsonl": {"bytes": 3, "sha256": "x"}})
    monkeypatch.setattr(wp, "_master", lambda main: None)

    def denied(path, entry):
        raise PermissionError(13, "Access is denied", str(path))
    monkeypatch.setattr(corpus, "check_file", denied)
    message = wp.link_recordings(tree, main)
    assert "HARD STOP" in message and "clip unreadable" in message
    assert not (tree / wp.RECORDINGS / "clip.jsonl").exists()
