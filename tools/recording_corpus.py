"""The operator's real-music recordings as proof input: the committed manifest, the protected master and the working copy
(``Docs/Guides/Fast_Reactivity_Baselines.md`` section 2).

The recordings are the operator's copyrighted audio (full native PCM): they never enter Git, Godzip, CI or uploads. Git
holds only ``tools/baselines/reactivity/recordings.json``: per admitted recording its SHA-256, byte count, schema, input
count and duration, roles, admission reason and fixed windows (input indices). No path, no audio.

Two local copies:

* the **protected master**, a folder outside every Git checkout and worktree, named only in the git-ignored
  ``tools/baselines/reactivity/corpus.local.json`` of the main checkout (``init-master`` writes it; never an environment
  variable, never committed). It is filled by copying (never linking) and nothing here ever overwrites, renames or
  deletes a file in it;
* the **working corpus**, ``logs/visualizer_recordings/`` in the main checkout: what tools read and what worktrees get
  as hard links (``tools/worktree_prepare.py``). Replaceable: ``restore`` copies a missing admitted recording back from
  the master, only after the master file's hash matches the manifest.

Every file is opened read-only. An admitted name is immutable: a file under it with another hash is new material (a hard
stop), never accepted or overwritten; the recorder refuses an admitted name (``tools/visualizer_replay/record.py``); a
new take is recorded under a new name (staged: in the working folder, not in the manifest) and enters the manifest only
by ``admit`` with a reason.

Hard links are no protection: a write through any name of a hard-linked file changes every name. The master is never
hard-linked anywhere; worktrees link the working corpus only.

    python tools/recording_corpus.py status
    python tools/recording_corpus.py init-master --master D:/path/outside/the/checkout
    python tools/recording_corpus.py verify [--master]
    python tools/recording_corpus.py restore NAME | --missing
    python tools/recording_corpus.py admit NAME --roles heavy sustained_loud --reason "why it is admitted"
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import artifact_paths  # noqa: E402

FORMAT = 1
MANIFEST_RELATIVE = Path("tools") / "baselines" / "reactivity" / "recordings.json"
LOCAL_CONFIG_RELATIVE = Path("tools") / "baselines" / "reactivity" / "corpus.local.json"
WORKING_RELATIVE = Path("logs") / "visualizer_recordings"
MANIFEST = REPO_ROOT / MANIFEST_RELATIVE
LAYERS = ("L", "P", "T")
_CHUNK = 8 * 1024 * 1024


class CorpusError(RuntimeError):
    """A hard stop: a missing or changed admitted recording, an unverified source, or a refused write."""


# ------------------------------------------------------------------------------------------------------ facts
def file_facts(path: Path) -> dict:
    """SHA-256, byte count, input count (lines), schema, sample rate and duration of one recording, read once,
    read-only. The audio itself is never returned."""
    path = Path(path)
    digest = hashlib.sha256()
    size = lines = 0
    first = last = b""
    with path.open("rb") as stream:
        pending = b""
        while True:
            chunk = stream.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
            lines += chunk.count(b"\n")
            if not first:
                pending += chunk
                if b"\n" in pending:
                    first = pending.split(b"\n", 1)[0]
                    pending = b""
            last = (last + chunk)[-2 * _CHUNK:]              # a line is ~25 KB; two chunks hold the last one
    if size and not last.endswith(b"\n"):
        lines += 1
    first = first or pending
    tail = last.rstrip(b"\n").rsplit(b"\n", 1)[-1]
    head_row = json.loads(first) if first else {}
    tail_row = json.loads(tail) if tail else {}
    first_us, last_us = head_row.get("timestamp_us"), tail_row.get("timestamp_us")
    return {
        "sha256": digest.hexdigest(), "bytes": size, "inputs": lines,
        "schema": head_row.get("schema_version"),
        "sample_rate": (head_row.get("capture_history") or {}).get("sample_rate"),
        "duration_s": None if first_us is None or last_us is None else round((last_us - first_us) / 1e6, 3),
    }


def sha256_of(path: Path) -> tuple[str, int]:
    """(SHA-256 hex, bytes) of ``path``, opened read-only."""
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(_CHUNK), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def input_seconds(path: Path, indices) -> dict[int, float]:
    """Seconds from the first input to each input index in ``indices`` (the recording's own timestamps); the indices
    are authoritative, these seconds are derived for tools that still count seconds."""
    wanted = set(int(i) for i in indices)
    found: dict[int, float] = {}
    first = None
    with Path(path).open("rb") as stream:
        for index, line in enumerate(stream):
            if index not in wanted and first is not None:
                continue
            stamp = _timestamp(line)
            if first is None:
                first = stamp
            if index in wanted:
                found[index] = round((stamp - first) / 1e6, 4)
            if len(found) == len(wanted):
                break
    return found


def _timestamp(line: bytes) -> int:
    key = b'"timestamp_us":'
    at = line.rfind(key)
    if at < 0:
        raise CorpusError("a recording line without timestamp_us")
    tail = line[at + len(key):]
    end = 0
    while end < len(tail) and tail[end:end + 1].isdigit():
        end += 1
    return int(tail[:end])


# ------------------------------------------------------------------------------------------------------ manifest
def load_manifest(path: Path | None = None) -> dict:
    """The committed manifest (``FORMAT``); an absent file is an empty manifest."""
    path = Path(path) if path is not None else MANIFEST
    if not path.is_file():
        return {"format": FORMAT, "recordings": {}}
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("format") != FORMAT:
        raise CorpusError(f"{path}: manifest format {document.get('format')!r}, this tool reads {FORMAT}")
    return document


def save_manifest(document: dict, path: Path | None = None) -> None:
    path = Path(path) if path is not None else MANIFEST
    path.write_text(json.dumps(document, indent=2, sort_keys=False) + "\n", encoding="utf-8", newline="\n")


def admitted(manifest: dict | None = None) -> dict[str, dict]:
    """Admitted name (the file's stem) -> its manifest entry."""
    return dict((manifest if manifest is not None else load_manifest()).get("recordings", {}))


def admitted_names(manifest_path: Path | None = None) -> frozenset[str]:
    return frozenset(admitted(load_manifest(manifest_path)))


def manifest_digest(path: Path | None = None) -> str:
    """The SHA-256 of the manifest file as committed (a baseline header names it)."""
    return sha256_of(Path(path) if path is not None else MANIFEST)[0]


def window(name: str, window_name: str, manifest: dict | None = None) -> dict:
    """One recording's fixed window (``start_input`` None: declared, not yet selected)."""
    entry = admitted(manifest).get(name)
    if entry is None:
        raise CorpusError(f"{name} is not an admitted recording")
    found = (entry.get("windows") or {}).get(window_name)
    if found is None:
        raise CorpusError(f"{name} has no window {window_name!r} in the manifest")
    return found


# ------------------------------------------------------------------------------------------------------ checks
def check_file(path: Path, entry: dict) -> str:
    """"ok", "missing", "size" (byte count differs) or "sha256" (content differs) for one admitted recording."""
    path = Path(path)
    if not path.is_file():
        return "missing"
    if path.stat().st_size != int(entry["bytes"]):
        return "size"
    sha, _size = sha256_of(path)
    return "ok" if sha == entry["sha256"] else "sha256"


def verify(folder: Path, manifest: dict | None = None, names=None) -> dict[str, str]:
    """``check_file`` for every admitted recording (or ``names``) in ``folder``."""
    entries = admitted(manifest)
    return {name: check_file(Path(folder) / entries[name]["file"], entries[name])
            for name in sorted(names if names is not None else entries)}


def require_verified(folder: Path, names, manifest: dict | None = None) -> None:
    """``CorpusError`` unless every one of ``names`` is present in ``folder`` with its manifest hash: the hard stop
    before a proof run reads them."""
    bad = {name: state for name, state in verify(folder, manifest, names).items() if state != "ok"}
    if bad:
        raise CorpusError("admitted recordings missing or changed (a hard stop; restore from the protected master, "
                          "never re-record): " + ", ".join(f"{n} {s}" for n, s in bad.items()))


# ------------------------------------------------------------------------------------------------------ locations
def main_checkout() -> Path:
    return artifact_paths.main_checkout(REPO_ROOT)


def working_folder(main: Path | None = None) -> Path:
    return (Path(main) if main is not None else main_checkout()) / WORKING_RELATIVE


def local_config_path(main: Path | None = None) -> Path:
    return (Path(main) if main is not None else main_checkout()) / LOCAL_CONFIG_RELATIVE


def master_path(config: Path | None = None) -> Path | None:
    """The protected master folder named by the git-ignored local configuration, or None when none is set."""
    config = Path(config) if config is not None else local_config_path()
    if not config.is_file():
        return None
    value = json.loads(config.read_text(encoding="utf-8")).get("master")
    return Path(value) if value else None


def inside_a_checkout(path: Path) -> Path | None:
    """The Git checkout or worktree ``path`` lies in (a ``.git`` file or folder above it), else None."""
    path = Path(path).resolve()
    for folder in (path, *path.parents):
        if (folder / ".git").exists():
            return folder
    return None


def is_inside(path: Path, folder: Path) -> bool:
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents


def set_master(master: Path, config: Path | None = None) -> Path:
    """Record ``master`` in the local configuration; refused inside any checkout or worktree."""
    master = Path(master).resolve()
    checkout = inside_a_checkout(master)
    if checkout is not None:
        raise CorpusError(f"the protected master must lie outside every checkout; {master} is inside {checkout}")
    config = Path(config) if config is not None else local_config_path()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({"master": master.as_posix()}, indent=2) + "\n", encoding="utf-8")
    return config


# ------------------------------------------------------------------------------------------------------ copies
def _copy_verified(source: Path, destination: Path, entry: dict) -> None:
    """Copy ``source`` (verified first) to ``destination``, which must not exist: through a temporary name in the
    destination folder, verified again, then renamed (a rename that refuses an existing name). Never a link."""
    state = check_file(source, entry)
    if state != "ok":
        raise CorpusError(f"{source}: not copied, the source is {state} against the manifest")
    if os.path.lexists(destination):
        raise CorpusError(f"{destination} exists; nothing is ever overwritten")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.copying")
    if os.path.lexists(temporary):
        raise CorpusError(f"{temporary} is left from an interrupted copy; check and remove it by hand")
    try:
        shutil.copyfile(source, temporary)
        if check_file(temporary, entry) != "ok" or temporary.stat().st_nlink != 1:
            raise CorpusError(f"{temporary}: the copy does not verify")
        if os.name == "nt":
            os.rename(temporary, destination)                # refuses an existing destination on Windows
        else:
            os.link(temporary, destination)                  # no-clobber; the temporary name is removed below
            temporary.unlink()
    except BaseException:
        if temporary.exists():
            temporary.unlink()                               # only our own temporary copy, never the source
        raise


def init_master(master: Path, working: Path, manifest: dict | None = None, names=None) -> dict[str, str]:
    """Fill the protected master from the verified working corpus by copying: name -> "copied" / "present".
    A master file that differs from the manifest is a hard stop, never replaced."""
    master, working = Path(master), Path(working)
    checkout = inside_a_checkout(master)
    if checkout is not None:
        raise CorpusError(f"the protected master must lie outside every checkout; {master} is inside {checkout}")
    entries = admitted(manifest)
    result = {}
    for name in sorted(names if names is not None else entries):
        entry = entries[name]
        target = master / entry["file"]
        state = check_file(target, entry)
        if state == "ok":
            result[name] = "present"
            continue
        if state != "missing":
            raise CorpusError(f"{target}: the master copy is {state} against the manifest; it is never replaced")
        _copy_verified(working / entry["file"], target, entry)
        result[name] = "copied"
    return result


def restore(name: str, master: Path, working: Path, manifest: dict | None = None) -> str:
    """Copy one missing admitted recording from the protected master into the working corpus, only when the master
    file verifies. A present working file is never replaced: "present" when it verifies, else a hard stop (a
    same-named file with another hash is new material: rename it and admit it under a new name)."""
    entries = admitted(manifest)
    if name not in entries:
        raise CorpusError(f"{name} is not an admitted recording")
    entry = entries[name]
    target = Path(working) / entry["file"]
    state = check_file(target, entry)
    if state == "ok":
        return "present"
    if state != "missing":
        raise CorpusError(f"{target} is {state} against the manifest: new material under an admitted name; it is "
                          "not replaced. Move it to a new name and admit that, then restore")
    source = Path(master) / entry["file"]
    if check_file(source, entry) != "ok":
        raise CorpusError(f"{source}: the master copy is missing or does not verify; nothing restored")
    _copy_verified(source, target, entry)
    return "restored"


def admit(name: str, working: Path, master: Path | None, *, roles, reason: str, manifest_path: Path | None = None,
          today: str | None = None) -> dict:
    """Admit one staged recording (in the working folder, not in the manifest): hash it, add its entry, copy it to
    the master when one is set. An admitted name is never re-admitted."""
    if not reason or not str(reason).strip():
        raise CorpusError("admission needs a reason")
    manifest_path = Path(manifest_path) if manifest_path is not None else MANIFEST
    document = load_manifest(manifest_path)
    if name in document.get("recordings", {}):
        raise CorpusError(f"{name} is already admitted; a new take needs a new name")
    file = Path(working) / f"{name}.jsonl"
    if not file.is_file():
        raise CorpusError(f"no staged recording {file}")
    facts = file_facts(file)
    captured = datetime.date.fromtimestamp(file.stat().st_mtime).isoformat()
    entry = {"file": file.name, **facts, "captured": captured, "admitted": today or datetime.date.today().isoformat(),
             "roles": list(roles), "admission": str(reason), "windows": {}}
    document.setdefault("recordings", {})[name] = entry
    if master is not None:
        init_master(master, working, document, names=[name])
    save_manifest(document, manifest_path)
    return entry


# ------------------------------------------------------------------------------------------------------ CLI
def _status(master: Path | None) -> int:
    manifest = load_manifest()
    working = working_folder()
    print(f"manifest: {MANIFEST} ({len(admitted(manifest))} admitted)")
    print(f"working:  {working}")
    print(f"master:   {master if master is not None else 'not set (init-master --master PATH)'}")
    staged = sorted(p.stem for p in working.glob("*.jsonl") if p.stem not in admitted(manifest)) \
        if working.is_dir() else []
    if staged:
        print("staged (not admitted): " + ", ".join(staged))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="where the manifest, working corpus and master are; staged names")
    init = sub.add_parser("init-master", help="record the protected master folder and copy every admitted recording")
    init.add_argument("--master", type=Path, help="the master folder (outside every checkout); default: the set one")
    check = sub.add_parser("verify", help="hash the working corpus (and with --master the master) against the manifest")
    check.add_argument("--master", action="store_true")
    back = sub.add_parser("restore", help="copy a missing admitted recording back from the verified master")
    back.add_argument("name", nargs="?")
    back.add_argument("--missing", action="store_true", help="every missing admitted recording")
    add = sub.add_parser("admit", help="admit a staged recording (hash, manifest entry, master copy)")
    add.add_argument("name")
    add.add_argument("--roles", nargs="+", required=True)
    add.add_argument("--reason", required=True)
    args = parser.parse_args(argv)

    master = master_path()
    try:
        if args.command == "status":
            return _status(master)
        if args.command == "init-master":
            if args.master is not None:
                print(f"master recorded in {set_master(args.master)}")
                master = master_path()
            if master is None:
                parser.error("no master set: pass --master")
            for name, state in init_master(master, working_folder()).items():
                print(f"{name}: {state}")
            return 0
        if args.command == "verify":
            folders = [("working", working_folder())]
            if args.master:
                if master is None:
                    parser.error("no master set")
                folders.append(("master", master))
            bad = 0
            for label, folder in folders:
                for name, state in verify(folder).items():
                    bad += state != "ok"
                    print(f"{label} {name}: {state}")
            return 1 if bad else 0
        if args.command == "restore":
            if master is None:
                parser.error("no master set")
            names = [n for n, s in verify(working_folder()).items() if s == "missing"] if args.missing else [args.name]
            if not names or names == [None]:
                parser.error("name a recording or pass --missing")
            for name in names:
                print(f"{name}: {restore(name, master, working_folder())}")
            return 0
        if args.command == "admit":
            entry = admit(args.name, working_folder(), master, roles=args.roles, reason=args.reason)
            print(f"{args.name}: admitted, sha256 {entry['sha256']}" + ("" if master else " (no master set: copy it "
                                                                         "with init-master)"))
            return 0
    except CorpusError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    return 0


__all__ = ["CorpusError", "FORMAT", "LAYERS", "MANIFEST", "admit", "admitted", "admitted_names", "check_file",
           "file_facts", "init_master", "input_seconds", "inside_a_checkout", "is_inside", "load_manifest",
           "local_config_path", "main_checkout", "manifest_digest", "master_path", "require_verified", "restore",
           "save_manifest", "set_master", "sha256_of", "verify", "window", "working_folder"]


if __name__ == "__main__":
    raise SystemExit(main())
