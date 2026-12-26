"""Make a linked git worktree runnable: the generated Qt resource packs, the operator's recordings, the native module.

A fresh worktree (an agent's ``.claude/worktrees/<name>``) has neither: ``ui/resources/*.rcc`` are generated build
products (git-ignored) and ``logs/visualizer_recordings`` lives only in the main checkout (``logs/*`` is ignored). So
every saver launch from a worktree failed at ``ensure_core_resources`` and every ``--clip logs/visualizer_recordings/...``
failed with "recording not found", over and over (operator, 30 Nov). This gives the worktree:

* ``logs/visualizer_recordings``: a real directory holding a hard link to each of the main checkout's recordings (the
  same file data, never a copy). **Never a junction or a symlink to the folder** (30 Nov): ``git worktree remove`` on
  Windows deletes *through* a directory junction, so removing four agent worktrees emptied the main checkout's
  recordings and the operator's takes were lost. Deleting a hard link deletes only that name; the main checkout's file
  survives. A worktree on another volume cannot hold hard links: it gets none (pass an absolute ``--clip`` path);
  a recording added later in the main checkout reaches a worktree when this runs again. An admitted recording (the
  committed manifest, ``tools/recording_corpus.py``) is linked only after its SHA-256 matches; a missing or changed
  one is reported as a hard stop and not linked. Hard links are convenience, not protection (a write through one
  changes the main file): the protected master is never linked, never read and never touched here;
* ``release/native_module``: the main checkout's GitHub-built module, copied only while the worktree's ``native/core``
  tree is the one it was built from (``link_native_module``), else refused with the GitHub build of the worktree's own
  commit named as the way (the lead runs builds; no local build);
* the resource packs, built by ``tools/regen_qrc.py`` (skipped while they are current).

``--install-hook`` writes the clone's ``post-checkout`` hook (``.git/hooks``, shared by every worktree), which runs this
on ``git worktree add`` (its previous HEAD is the null id), so a new worktree is prepared before anyone uses it. The hook
never fails a checkout. With no argument it prepares this checkout; ``--all`` prepares every linked worktree.

    .venv/Scripts/python tools/worktree_prepare.py --install-hook
    .venv/Scripts/python tools/worktree_prepare.py --all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))                       # run as a script by the hook: ``tools`` is a package
RECORDINGS = Path("logs") / "visualizer_recordings"
NATIVE_MODULE = Path("release") / "native_module"
NATIVE_TREE = "native/core"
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


def _is_folder_link(path: Path) -> bool:
    """A junction or a symlink standing for the whole folder (what this tool made before 30 Nov)."""
    is_junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(is_junction and is_junction())


def unlink_folder_link(path: Path) -> bool:
    """Remove a folder junction or symlink itself, never what it points at. True when one was removed."""
    if not _is_folder_link(path):
        return False
    os.rmdir(path) if os.name == "nt" else path.unlink()
    return True


def _admitted(main: Path) -> dict[str, dict]:
    """The main checkout's committed recording manifest (``tools/recording_corpus.py``), by file name."""
    from tools import recording_corpus as corpus

    entries = corpus.admitted(corpus.load_manifest(main / corpus.MANIFEST_RELATIVE))
    return {entry["file"]: entry for entry in entries.values()}


def _master(main: Path) -> Path | None:
    from tools import recording_corpus as corpus

    return corpus.master_path(corpus.local_config_path(main))


def link_recordings(root: Path, main: Path) -> str:
    """Hard-link the main checkout's working recordings into ``root``. An admitted recording (in the committed
    manifest) is linked only when its SHA-256 matches the manifest: a missing or changed one is a hard stop for proof,
    reported and never linked (restore it with ``tools/recording_corpus.py restore``). The protected master is never
    a link source: a working folder inside it is refused."""
    from tools import recording_corpus as corpus

    target = main / RECORDINGS
    folder = root / RECORDINGS
    if not target.is_dir():
        return f"no recordings in {target}"
    master = _master(main)
    if master is not None and (corpus.is_inside(target, master) or corpus.is_inside(master, target)):
        return f"refused: the working recordings {target} and the protected master {master} overlap"
    if folder.resolve() == target.resolve() and not _is_folder_link(folder):
        return "the main checkout's own recordings"
    unlink_folder_link(folder)
    folder.mkdir(parents=True, exist_ok=True)
    admitted = _admitted(main)
    linked = 0
    stops = []
    for source in sorted(target.glob("*.jsonl")):
        entry = admitted.get(source.name)
        name = folder / source.name
        if entry is not None:
            try:
                state = corpus.check_file(source, entry)
            except OSError as exc:      # 20 Dec: a reinstall left the recordings' permissions on the old account
                stops.append(f"{source.stem} unreadable ({exc.__class__.__name__}: fix its permissions)")
                continue
            if state != "ok":
                stops.append(f"{source.stem} {state}")
                continue
            if name.exists() and not name.samefile(source) and corpus.check_file(name, entry) != "ok":
                stops.append(f"{source.stem} (this worktree's copy) differs")
                continue
        if name.exists():
            continue
        try:
            os.link(source, name)
        except OSError as exc:
            return f"recordings not linked ({exc.__class__.__name__}: another volume?); pass an absolute --clip path"
        linked += 1
    missing = sorted(Path(file).stem for file in admitted if not (target / file).is_file())
    stops += [f"{stem} missing" for stem in missing]
    message = f"recordings hard-linked from {target} ({linked} new)" if linked else "recordings present"
    if stops:
        message += ("; HARD STOP for proof, admitted recordings not verified (never re-record; "
                    "tools/recording_corpus.py restore): " + ", ".join(stops))
    return message


def _native_tree(repo: Path, commit: str = "HEAD") -> str:
    """What the module is compiled from: ``native/core`` as committed, without its ``python`` folder and its pages. Those
    are check scripts and words beside the module; one of each changed and every new worktree was refused the module
    (23 Dec, twice)."""
    listing = _git(repo, "ls-tree", f"{commit}:{NATIVE_TREE}").splitlines()
    names = ((row, row.partition("\t")[2]) for row in listing)
    return hashlib.sha256("\n".join(row for row, name in names if name != "python" and not name.endswith(".md")).encode()).hexdigest()


def _built_tree(main: Path) -> str:
    """The ``native/core`` tree the main checkout's module was built from: its GitHub build manifest's commit when it
    names one this clone has, else the checkout's own commit."""
    try:
        commit = str(json.loads((main / NATIVE_MODULE / "remote_build_manifest.json").read_text(encoding="utf-8"))
                     .get("commit") or "")
    except (OSError, ValueError):
        commit = ""
    if commit:
        try:
            return _native_tree(main, commit)
        except subprocess.CalledProcessError:
            pass
    return _native_tree(main)


def link_native_module(root: Path, main: Path) -> str:
    """Copy the main checkout's ``release/native_module`` (the GitHub build, git-ignored, which a worktree lacks) into
    ``root`` while ``root``'s committed ``native/core`` tree is the one the module was built from: the module's ABI
    follows that tree, and a worktree cut from an older commit met ``NativeCoreUnavailable`` (67 against 66, 19 Dec).
    Otherwise nothing is copied and the answer names the way: the GitHub build of the worktree's own commit, which the
    lead runs (no local build, ever). A module already in ``root`` stays while its manifest fits ``root``'s tree; one from
    before a merge of another ``native/core`` is replaced under the same condition. Never raises."""
    present = root / NATIVE_MODULE
    if present.is_dir():
        try:
            if _built_tree(root) == _native_tree(root):
                return "native module present"
        except (subprocess.CalledProcessError, OSError):
            return "native module present"
    source = main / NATIVE_MODULE
    if not source.is_dir():
        return f"no native module in the main checkout ({source}); the lead fetches the GitHub build of its commit"
    try:
        mine, built = _native_tree(root), _built_tree(main)
        if mine != built:
            return (f"native module NOT copied: this worktree's {NATIVE_TREE} ({mine[:12]}) is not the one the main "
                    f"checkout's module was built from ({built[:12]}), so it speaks another ABI; the way is the GitHub "
                    f"build of this worktree's own commit {_git(root, 'rev-parse', 'HEAD')[:12]} (the lead runs "
                    "builds; agents start none), until then the Studio-opening tests cannot run here")
        if present.is_dir():
            old = present.with_name(present.name + ".old")
            present.rename(old)                     # refused as a whole while a process has the module loaded
            shutil.rmtree(old, ignore_errors=True)
        shutil.copytree(source, present)
    except (subprocess.CalledProcessError, OSError) as exc:
        return f"native module not copied ({exc.__class__.__name__}: {exc})"
    return f"native module copied from {source} (the same {NATIVE_TREE} tree {mine[:12]})"


def build_packs(root: Path, python: str) -> str:
    result = subprocess.run([python, str(root / "tools" / "regen_qrc.py")], cwd=root, capture_output=True, text=True)
    last = (result.stdout or result.stderr).strip().splitlines()[-1:] or ["(no output)"]
    return f"resource packs: {last[0]}" + ("" if result.returncode == 0 else f" (exit {result.returncode})")


def prepare(root: Path, python: str) -> list[str]:
    if not is_linked_worktree(root):
        return [f"{root}: the main checkout, nothing to prepare"]
    main = main_checkout(root)
    return [f"{root.name}: {link_artifacts(root)}", f"{root.name}: {link_recordings(root, main)}",
            f"{root.name}: {link_native_module(root, main)}", f"{root.name}: {build_packs(root, python)}"]


def link_artifacts(root: Path) -> str:
    """Junction the worktree's ``.artifacts/{webp,evidence,scratch}`` to the scratch drive now, before anything writes
    there (20 Dec: a test that wrote evidence by a hand-built path made a real ``evidence`` folder mid-suite, and every
    ``artifact_paths`` use after it refused the worktree). The owner is ``artifact_paths.link_worktree_artifacts``."""
    from tools import artifact_paths

    try:
        made = artifact_paths.link_worktree_artifacts(root)
    except artifact_paths.ArtifactPathError as exc:
        return f"artifact folders NOT linked: {exc}"
    return f"artifact folders linked to the scratch drive ({len(made)} new)" if made else "artifact folders linked"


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
