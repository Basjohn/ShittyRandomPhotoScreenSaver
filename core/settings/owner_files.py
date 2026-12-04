"""The owner-file layout of one settings profile: pure partition, envelope, redo-record and replay functions.

A profile is stored as two owner files plus, only while a cross-owner commit is unfinished, one redo record
(``Docs/Architecture/Settings_Bucket_Persistence_Contract.md``, "Storage design"):

* ``settings_v3.json``            owner ``main``: every key except the Visualizer's, plus the store ``metadata``
* ``settings_v3.visualizer.json`` owner ``visualizer``: ``widgets.spotify_visualizer`` and ``visualizer_custom_presets``
* ``settings_v3.commit.json``     the redo record of a commit that spans both owners

Which key belongs to which owner is decided only by ``core.settings.change_set.owner_of``; nothing here keeps a second
table. This module holds no state, writes no file and starts no thread: the store (loader) and the ordered writer
(``core.settings.persistence``) call it. It is the one place the layout's shapes, digests and the replay rule live.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER, owner_of
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS

__all__ = [
    "LAYOUT_VERSION",
    "OWNERS",
    "RECORD_KIND",
    "CommitRecord",
    "RecordEntry",
    "build_record",
    "join_snapshot",
    "legacy_path",
    "owner_paths",
    "parse_record",
    "record_path",
    "replay_action",
    "serialize_owner",
    "serialize_record",
    "sha256_hex",
    "split_snapshot",
]

LAYOUT_VERSION = 3
RECORD_KIND = "commit"
# The writer commits and the loader replays owners in this order.
OWNERS: tuple[str, ...] = (MAIN_OWNER, VISUALIZER_OWNER)

_LEGACY_ONE_FILE_NAME = "settings_v2.json"
_CURRENT_MAIN_NAME = "settings_v3.json"


# ---------------------------------------------------------------------------------------------------------- paths
def owner_paths(main_path: Path) -> dict[str, Path]:
    """The owner files of the profile whose ``main`` file is ``main_path`` (``name.json`` -> ``name.visualizer.json``)."""
    return {
        MAIN_OWNER: main_path,
        VISUALIZER_OWNER: main_path.with_name(f"{main_path.stem}.{VISUALIZER_OWNER}{main_path.suffix}"),
    }


def record_path(main_path: Path) -> Path:
    """The redo record of ``main_path``'s profile (``name.json`` -> ``name.commit.json``)."""
    return main_path.with_name(f"{main_path.stem}.commit{main_path.suffix}")


def legacy_path(main_path: Path) -> Optional[Path]:
    """The one-file profile a ``settings_v3.json`` supersedes (read only, never written); None for any other name."""
    if main_path.name == _CURRENT_MAIN_NAME:
        return main_path.with_name(_LEGACY_ONE_FILE_NAME)
    return None


# ------------------------------------------------------------------------------------------------------- partition
def split_snapshot(snapshot: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Partition a nested snapshot into one payload per owner by ``owner_of``.

    A structured root (``widgets``) is split by its children (``widgets.spotify_visualizer`` goes to the Visualizer,
    the rest stays); every other key goes whole. Values are shared, not copied (a stored value is never changed in
    place). Both owners are always present in the result (a payload may be empty).
    """
    parts: dict[str, dict[str, Any]] = {owner: {} for owner in OWNERS}
    for key, value in snapshot.items():
        if key in STRUCTURED_SETTINGS_ROOTS and isinstance(value, Mapping) and value:
            for child, child_value in value.items():
                parts[owner_of(f"{key}.{child}")].setdefault(key, {})[child] = child_value
        else:
            parts[owner_of(key)][key] = value
    return parts


def join_snapshot(parts: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The inverse of :func:`split_snapshot`: one nested snapshot from the owner payloads (a root's children merge)."""
    joined: dict[str, Any] = {}
    for owner in OWNERS:
        for key, value in (parts.get(owner) or {}).items():
            existing = joined.get(key)
            if (key in STRUCTURED_SETTINGS_ROOTS and isinstance(existing, Mapping) and isinstance(value, Mapping)):
                joined[key] = {**existing, **value}
            else:
                joined[key] = value
    return joined


# --------------------------------------------------------------------------------------------------- envelope bytes
def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def serialize_owner(
    owner: str,
    *,
    profile: str,
    partition: Mapping[str, Any],
    metadata: Optional[Mapping[str, Any]] = None,
    version: int = LAYOUT_VERSION,
) -> bytes:
    """The bytes of one owner file: ``{version, profile, [owner,] snapshot [, metadata]}``.

    Only ``main`` carries ``metadata`` (a store-level dict with one owner) and only a non-main owner names itself.
    There is no revision field: ``state_revision`` lives in memory and is the only revision source.
    """
    payload: dict[str, Any] = {"version": version, "profile": profile, "snapshot": partition}
    if owner == MAIN_OWNER:
        payload["metadata"] = metadata if metadata is not None else {}
    else:
        payload["owner"] = owner
    return json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")


# ------------------------------------------------------------------------------------------------- the redo record
@dataclass(frozen=True)
class RecordEntry:
    """One owner of a cross-owner commit: the digest it replaces, the digest it becomes, and the new file's bytes."""

    name: str
    old_sha256: Optional[str]      # None: the owner file did not exist before the commit
    new_sha256: str
    data: bytes


@dataclass(frozen=True)
class CommitRecord:
    pid: int
    entries: tuple[RecordEntry, ...]


def build_record(pid: int, entries: list[RecordEntry] | tuple[RecordEntry, ...]) -> CommitRecord:
    return CommitRecord(pid=int(pid), entries=tuple(entries))


def serialize_record(record: CommitRecord) -> bytes:
    payload = {
        "kind": RECORD_KIND,
        "pid": record.pid,
        "owners": [
            {
                "name": entry.name,
                "old_sha256": entry.old_sha256,
                "new_sha256": entry.new_sha256,
                "bytes": entry.data.decode("utf-8"),
            }
            for entry in record.entries
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")


def parse_record(data: bytes) -> Optional[CommitRecord]:
    """The record in ``data``, or None when it is not a well-formed record (unparseable, wrong kind, or an entry whose
    bytes do not match its own ``new_sha256``). Never raises."""
    try:
        payload = json.loads(data.decode("utf-8"))
        if not isinstance(payload, dict) or payload.get("kind") != RECORD_KIND:
            return None
        entries = []
        for raw in payload["owners"]:
            name = raw["name"]
            old = raw["old_sha256"]
            new = raw["new_sha256"]
            body = raw["bytes"].encode("utf-8")
            if name not in OWNERS or not isinstance(new, str) or not (old is None or isinstance(old, str)):
                return None
            if sha256_hex(body) != new:
                return None
            entries.append(RecordEntry(name=name, old_sha256=old, new_sha256=new, data=body))
        if not entries:
            return None
        return CommitRecord(pid=int(payload["pid"]), entries=tuple(entries))
    except Exception:
        return None


def replay_action(entry: RecordEntry, current_sha256: Optional[str]) -> str:
    """What replay does to one owner file, from its current digest (None: the file is missing).

    * ``keep``       the file already is the record's new file
    * ``adopt``      the file still is the old one (or still missing when the commit created it): the new file is due
    * ``superseded`` neither: a later commit replaced it; leave it (the caller logs)
    """
    if current_sha256 is not None and current_sha256 == entry.new_sha256:
        return "keep"
    if current_sha256 == entry.old_sha256:
        return "adopt"
    return "superseded"
