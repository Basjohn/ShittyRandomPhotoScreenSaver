"""The proof recordings (``tools/recording_corpus.py``; ``Docs/Guides/Fast_Reactivity_Baselines.md`` section 2): the
committed manifest, the protected master (copied, never linked, never replaced), the verify/restore path, admission,
the recorder's refusal of an admitted name and ``tools/worktree_prepare.py``'s hash check.

Controls (run and seen failing): the recorder accepting an admitted name (``record.clip_name`` before this change),
``worktree_prepare`` linking a changed admitted recording (before this change), and a master filled by hard links
instead of copies (``init_master`` sabotaged to ``os.link``: the retirement test's master-identity checks fail).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import recording_corpus as rc  # noqa: E402
from tools import worktree_prepare as wp  # noqa: E402

PCM_KEYS = ("samples", "capture_history", "waveform", "raw_bars")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def _recording(path: Path, seed: int, inputs: int = 12) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for index in range(inputs):
            row = {"capture_history": {"sample_rate": 48000, "samples": f"pcm{seed}-{index}"}, "schema_version": 2,
                   "timestamp_us": 1_000_000 + index * 11_111}
            stream.write(json.dumps(row) + "\n")


def _manifest(folder: Path, names) -> dict:
    return {"format": rc.FORMAT, "recordings": {
        name: {"file": f"{name}.jsonl", **rc.file_facts(folder / f"{name}.jsonl"), "roles": ["test"],
               "admission": "test", "windows": {}} for name in names}}


@pytest.fixture()
def corpus(tmp_path: Path):
    """A main checkout (a git repository) with two admitted working recordings, its committed manifest, and a master
    folder outside it."""
    main = tmp_path / "main"
    main.mkdir()
    _git(main, "init", "-q")
    _git(main, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "root")
    working = main / rc.WORKING_RELATIVE
    for seed, name in enumerate(("take_a", "take_b")):
        _recording(working / f"{name}.jsonl", seed)
    manifest = _manifest(working, ("take_a", "take_b"))
    (main / rc.MANIFEST_RELATIVE).parent.mkdir(parents=True)
    rc.save_manifest(manifest, main / rc.MANIFEST_RELATIVE)
    master = tmp_path / "master"
    return main, working, manifest, master


# ------------------------------------------------------------------------------------------------- the committed manifest
def test_the_committed_manifest_identifies_every_recording_without_audio():
    from tools.visualizer_replay.owner_worker_gate import modes

    text = rc.MANIFEST.read_text(encoding="utf-8")
    document = rc.load_manifest()
    entries = rc.admitted(document)
    assert entries and len(text) < 64 * 1024
    assert not any(f'"{key}"' in text for key in PCM_KEYS)
    for name, entry in entries.items():
        assert entry["file"] == f"{name}.jsonl"
        assert len(entry["sha256"]) == 64 and int(entry["sha256"], 16) >= 0
        assert entry["bytes"] > 0 and entry["inputs"] > 0 and entry["schema"] and entry["roles"] and entry["admission"]
        for window_name, spec in entry["windows"].items():
            assert spec["length"] > 0 and spec["modes"], (name, window_name)
            assert set(spec["modes"]) <= set(modes()), (name, window_name)
            assert all(layers and set(layers) <= set(rc.LAYERS) for layers in spec["modes"].values())
            if spec["start_input"] is not None:
                assert 0 <= spec["start_input"] and spec["start_input"] + spec["length"] <= entry["inputs"]
                assert spec["selection"] and not spec["selection"].startswith("pending")
    # No machine path anywhere in the committed manifest.
    assert ":/" not in text and ":\\\\" not in text


def test_the_local_working_copies_match_the_manifest_by_size():
    """A cheap check (sizes only; ``recording_corpus.py verify`` hashes): skipped on a machine without the corpus."""
    entries = rc.admitted()
    present = {n: e for n, e in entries.items() if (rc.working_folder() / e["file"]).is_file()}
    if not present:
        pytest.skip("no local working corpus")
    assert {n: (rc.working_folder() / e["file"]).stat().st_size for n, e in present.items()} == \
        {n: e["bytes"] for n, e in present.items()}


# ------------------------------------------------------------------------------------------------- master, verify, restore
def test_the_master_is_filled_by_verified_copies_and_never_replaced(corpus, tmp_path):
    main, working, manifest, master = corpus
    with pytest.raises(rc.CorpusError):
        rc.init_master(main / "inside", working, manifest)               # inside a checkout: refused
    with pytest.raises(rc.CorpusError):
        rc.set_master(main / "inside", tmp_path / "config.json")
    assert rc.init_master(master, working, manifest) == {"take_a": "copied", "take_b": "copied"}
    for name in ("take_a", "take_b"):
        copy = master / f"{name}.jsonl"
        assert copy.stat().st_nlink == 1 and not copy.samefile(working / f"{name}.jsonl")   # a copy, not a link
    assert rc.verify(master, manifest) == {"take_a": "ok", "take_b": "ok"}
    assert rc.init_master(master, working, manifest) == {"take_a": "present", "take_b": "present"}
    # A master file that differs is a hard stop and is left exactly as it is.
    changed = master / "take_b.jsonl"
    changed.write_bytes(changed.read_bytes() + b"x")
    before = changed.read_bytes()
    with pytest.raises(rc.CorpusError):
        rc.init_master(master, working, manifest)
    assert changed.read_bytes() == before
    # A changed working file is never copied into the master.
    (master / "take_a.jsonl").unlink()
    (working / "take_a.jsonl").write_bytes(b"changed\n")
    with pytest.raises(rc.CorpusError):
        rc.init_master(master, working, manifest, names=["take_a"])
    assert not (master / "take_a.jsonl").exists() and not list(master.glob(".*copying"))


def test_restore_copies_only_a_missing_recording_from_a_verified_master(corpus):
    main, working, manifest, master = corpus
    rc.init_master(master, working, manifest)
    original = (working / "take_a.jsonl").read_bytes()
    (working / "take_a.jsonl").unlink()
    assert rc.verify(working, manifest)["take_a"] == "missing"
    with pytest.raises(rc.CorpusError):
        rc.require_verified(working, ["take_a"], manifest)
    assert rc.restore("take_a", master, working, manifest) == "restored"
    assert (working / "take_a.jsonl").read_bytes() == original
    assert rc.restore("take_a", master, working, manifest) == "present"
    rc.require_verified(working, ["take_a", "take_b"], manifest)
    # A same-named working file with another hash is new material: never replaced.
    (working / "take_b.jsonl").write_bytes(b"another take\n")
    with pytest.raises(rc.CorpusError):
        rc.restore("take_b", master, working, manifest)
    assert (working / "take_b.jsonl").read_bytes() == b"another take\n"
    # Never from an unverified master file.
    (working / "take_b.jsonl").unlink()
    (master / "take_b.jsonl").write_bytes(b"corrupt\n")
    with pytest.raises(rc.CorpusError):
        rc.restore("take_b", master, working, manifest)
    assert not (working / "take_b.jsonl").exists()


def test_a_staged_recording_is_admitted_once_with_a_reason(corpus):
    main, working, _manifest_, master = corpus
    path = main / rc.MANIFEST_RELATIVE
    _recording(working / "new_take.jsonl", 9)
    with pytest.raises(rc.CorpusError):
        rc.admit("new_take", working, master, roles=["heavy"], reason=" ", manifest_path=path)
    entry = rc.admit("new_take", working, master, roles=["heavy"], reason="a regime the set lacks", manifest_path=path)
    assert entry["sha256"] == rc.sha256_of(working / "new_take.jsonl")[0] and entry["inputs"] == 12
    assert "new_take" in rc.admitted_names(path) and rc.check_file(master / "new_take.jsonl", entry) == "ok"
    with pytest.raises(rc.CorpusError):
        rc.admit("new_take", working, master, roles=["heavy"], reason="again", manifest_path=path)


def test_the_recorder_refuses_every_admitted_name_even_when_its_file_is_missing():
    from tools.visualizer_replay import record

    names = rc.admitted_names()
    assert names
    for name in names:
        with pytest.raises(ValueError):
            record.clip_name(name)
    fresh = "zz_not_admitted_take"
    assert fresh not in names and record.clip_name(fresh) == fresh


# ------------------------------------------------------------------------------------------------- worktrees
def _worktree(main: Path) -> Path:
    tree = main / ".claude" / "worktrees" / "agent-x"
    _git(main, "worktree", "add", "-q", "--detach", str(tree))
    return tree


def test_a_write_through_a_worktree_hard_link_changes_the_working_file_but_never_the_master(corpus):
    """Hard links are convenience, not protection: both names are one file."""
    main, working, manifest, master = corpus
    rc.init_master(master, working, manifest)
    tree = _worktree(main)
    assert "hard-linked" in wp.link_recordings(tree, main)
    linked = tree / wp.RECORDINGS / "take_a.jsonl"
    assert linked.samefile(working / "take_a.jsonl")
    with linked.open("ab") as stream:
        stream.write(b"written through the worktree\n")
    assert (working / "take_a.jsonl").read_bytes().endswith(b"written through the worktree\n")
    assert rc.check_file(working / "take_a.jsonl", manifest["recordings"]["take_a"]) == "size"
    assert rc.verify(master, manifest) == {"take_a": "ok", "take_b": "ok"}


def test_worktree_retirement_cannot_alter_the_master(corpus):
    from tools import agent_handover

    main, working, manifest, master = corpus
    config = rc.local_config_path(main)
    rc.set_master(master, config)
    rc.init_master(master, working, manifest)
    identity = {p.name: (rc.sha256_of(p), p.stat().st_nlink) for p in sorted(master.iterdir())}
    for retire in ("handover", "git"):
        tree = _worktree(main)
        wp.link_recordings(tree, main)
        assert not any((tree / wp.RECORDINGS / p.name).samefile(p) for p in master.iterdir())
        if retire == "handover":
            assert agent_handover.remove_worktree(main, tree) == ""
        else:
            _git(main, "worktree", "remove", "--force", str(tree))
        assert not tree.exists()
        assert {p.name: (rc.sha256_of(p), p.stat().st_nlink) for p in sorted(master.iterdir())} == identity
        assert rc.verify(working, manifest) == {"take_a": "ok", "take_b": "ok"}


def test_worktree_prepare_links_only_verified_admitted_recordings(corpus):
    main, working, manifest, master = corpus
    _recording(working / "staged_take.jsonl", 7)                         # not admitted: linked as before
    data = bytearray((working / "take_b.jsonl").read_bytes())
    data[-3] ^= 1                                                        # same size, other content
    (working / "take_b.jsonl").write_bytes(bytes(data))
    tree = _worktree(main)
    message = wp.link_recordings(tree, main)
    assert "HARD STOP" in message and "take_b sha256" in message
    folder = tree / wp.RECORDINGS
    assert (folder / "take_a.jsonl").is_file() and (folder / "staged_take.jsonl").is_file()
    assert not (folder / "take_b.jsonl").exists()
    (working / "take_a.jsonl").unlink()
    assert "take_a missing" in wp.link_recordings(tree, main)
    # The master is never a link source: a working folder overlapping the master is refused.
    config = rc.local_config_path(main)
    config.write_text(json.dumps({"master": working.as_posix()}), encoding="utf-8")
    assert wp.link_recordings(tree, main).startswith("refused")
    os.remove(config)
