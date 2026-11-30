"""Make a linked git worktree runnable: the generated Qt resource packs and the operator's recordings.

A fresh worktree (an agent's ``.claude/worktrees/<name>``) has neither: ``ui/resources/*.rcc`` are generated build
products (git-ignored) and ``logs/visualizer_recordings`` lives only in the main checkout (``logs/*`` is ignored). So
every saver launch from a worktree failed at ``ensure_core_resources`` and every ``--clip logs/visualizer_recordings/...``
failed with "recording not found", over and over (operator, 30 Nov). This gives the worktree:

* ``logs/visualizer_recordings``: a directory junction to the main checkout's (the same files, never a copy);
* the resource packs, built by ``tools/regen_qrc.py`` (skipped while they are current).

``--install-hook`` writes the clone's ``post-checkout`` hook (``.git/hooks``, shared by every worktree), which runs this
on ``git worktree add`` (its previous HEAD is the null id), so a new worktree is prepared before anyone uses it. The hook
never fails a checkout. With no argument it prepares this checkout; ``--all`` prepares every linked worktree.

    .venv/Scripts/python tools/worktree_prepare.py --install-hook
    .venv/Scripts/python tools/worktree_prepare.py --all
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = Path("logs") / "visualizer_recordings"
NULL_ID = "0" * 40

HOOK = """#!/bin/sh
# SRPSS: prepare a new linked worktree (tools/worktree_prepare.py). Never fails the checkout.
[ "$1" = "{null}" ] || exit 0
py="{python}"
[ -x "$py" ] || exit 0
"$py" tools/worktree_prepare.py >/dev/null 2>&1 || true
exit 0
"""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()


def main_checkout(root: Path) -> Path:
    """The main checkout of ``root``'s clone (the parent of the common git dir)."""
    common = Path(_git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    return common.parent


def is_linked_worktree(root: Path) -> bool:
    return (root / ".git").is_file()


def link_recordings(root: Path, main: Path) -> str:
    target = main / RECORDINGS
    link = root / RECORDINGS
    if not target.is_dir():
        return f"no recordings in {target}"
    if link.exists():
        return "recordings present"
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=True)
    else:
        link.symlink_to(target, target_is_directory=True)
    return f"recordings linked to {target}"


def build_packs(root: Path, python: str) -> str:
    result = subprocess.run([python, str(root / "tools" / "regen_qrc.py")], cwd=root, capture_output=True, text=True)
    last = (result.stdout or result.stderr).strip().splitlines()[-1:] or ["(no output)"]
    return f"resource packs: {last[0]}" + ("" if result.returncode == 0 else f" (exit {result.returncode})")


def prepare(root: Path, python: str) -> list[str]:
    if not is_linked_worktree(root):
        return [f"{root}: the main checkout, nothing to prepare"]
    main = main_checkout(root)
    return [f"{root.name}: {link_recordings(root, main)}", f"{root.name}: {build_packs(root, python)}"]


def linked_worktrees(root: Path) -> list[Path]:
    lines = _git(root, "worktree", "list", "--porcelain").splitlines()
    paths = [Path(line.split(" ", 1)[1]) for line in lines if line.startswith("worktree ")]
    # Only this project's agent worktrees (other tools' worktrees elsewhere, e.g. on C:, are not ours to touch).
    ours = (main_checkout(root) / ".claude" / "worktrees").resolve()
    return [p for p in paths if p.is_dir() and is_linked_worktree(p) and p.resolve().parent == ours]


def install_hook(root: Path, python: str) -> Path:
    hooks = Path(_git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "hooks"
    hooks.mkdir(exist_ok=True)
    hook = hooks / "post-checkout"
    if hook.exists() and "worktree_prepare.py" not in hook.read_text(encoding="utf-8", errors="replace"):
        raise SystemExit(f"{hook} exists and is not ours; add a call to tools/worktree_prepare.py to it by hand")
    hook.write_text(HOOK.format(null=NULL_ID, python=Path(python).as_posix()), encoding="utf-8", newline="\n")
    return hook


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="prepare every linked worktree of this clone")
    parser.add_argument("--install-hook", action="store_true", help="write the clone's post-checkout hook")
    args = parser.parse_args(argv)
    python = sys.executable
    if args.install_hook:
        print(f"hook written: {install_hook(REPO_ROOT, python)}")
    roots = linked_worktrees(REPO_ROOT) if args.all else ([] if args.install_hook else [REPO_ROOT])
    for root in roots:
        for line in prepare(root, python):
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
