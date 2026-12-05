"""The owner-file layout of one settings profile: pure partition, envelope, redo-record and replay functions.

A profile is stored as three owner files plus, only while a cross-owner commit is unfinished, one redo record
(``Docs/Architecture/Settings_Bucket_Persistence_Contract.md``, "Storage design" and "Third owner: terrain"):

* ``settings_v3.json``            owner ``main``: every key except the Visualizer's, plus the store ``metadata``
* ``settings_v3.visualizer.json`` owner ``visualizer``: ``widgets.spotify_visualizer`` and ``visualizer_custom_presets``
                                  except the carved leaves
* ``settings_v3.terrain.json``    owner ``terrain``: the carved leaves (``change_set.CARVED_LEAVES``)
* ``settings_v3.commit.json``     the redo record of a commit that spans several owners

Which key belongs to which owner is decided only by ``core.settings.change_set.owner_of``; nothing here keeps a second
table. This module holds no state, writes no file and starts no thread: its functions are pure except the loader
(``load_profile_files``), which only reads and returns the work it leaves (dirty owners, quarantine moves) for the
ordered writer to do. The store and the writer (``core.settings.persistence``) call it. It is the one place the
layout's shapes, digests, the load table and the replay rule live.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

from core.logging.logger import get_logger
from core.settings.change_set import (
    CARVED_LEAVES,
    MAIN_OWNER,
    TERRAIN_OWNER,
    VISUALIZER_OWNER,
    carved_leaf_values,
    is_missing,
    leaf_at,
    owner_of,
)
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS

logger = get_logger(__name__)

__all__ = [
    "LAYOUT_VERSION",
    "OWNERS",
    "RECORD_KIND",
    "CommitRecord",
    "LoadedProfile",
    "QuarantineMove",
    "RecordEntry",
    "build_record",
    "join_snapshot",
    "legacy_path",
    "load_profile_files",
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
OWNERS: tuple[str, ...] = (MAIN_OWNER, VISUALIZER_OWNER, TERRAIN_OWNER)

_LEGACY_ONE_FILE_NAME = "settings_v2.json"
_CURRENT_MAIN_NAME = "settings_v3.json"
# Earlier names a one-file profile carries in its ``profile`` field: the Dashboard profile was written as
# ``Screensaver_MC`` (the operator's real Dashboard file still says so), so it is the same profile, not another.
_LEGACY_PROFILE_NAMES = {"Dashboard": ("Screensaver_MC",)}


def _one_file_profile_matches(payload: Mapping, profile: str) -> bool:
    """Whether a one-file profile's ``profile`` field names ``profile`` (absent, equal, or an earlier name of it)."""
    stored = payload.get("profile", profile)
    return stored == profile or stored in _LEGACY_PROFILE_NAMES.get(profile, ())


# ---------------------------------------------------------------------------------------------------------- paths
def owner_paths(main_path: Path) -> dict[str, Path]:
    """The owner files of the profile whose ``main`` file is ``main_path`` (``name.json`` -> ``name.visualizer.json``)."""
    return {
        MAIN_OWNER: main_path,
        VISUALIZER_OWNER: main_path.with_name(f"{main_path.stem}.{VISUALIZER_OWNER}{main_path.suffix}"),
        TERRAIN_OWNER: main_path.with_name(f"{main_path.stem}.{TERRAIN_OWNER}{main_path.suffix}"),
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
    the rest stays); every other key goes whole. Then the carved leaves (``CARVED_LEAVES``) are lifted out of the
    Visualizer payload into the terrain payload at the same nested path (the containers on the path are copied, an
    emptied container stays, so the join is the identity). Values are shared, not copied (a stored value is never
    changed in place). Every owner is always present in the result (a payload may be empty).
    """
    parts: dict[str, dict[str, Any]] = {owner: {} for owner in OWNERS}
    for key, value in snapshot.items():
        if key in STRUCTURED_SETTINGS_ROOTS and isinstance(value, Mapping) and value:
            for child, child_value in value.items():
                parts[owner_of(f"{key}.{child}")].setdefault(key, {})[child] = child_value
        else:
            parts[owner_of(key)][key] = value
    visualizer = parts[VISUALIZER_OWNER]
    for path in CARVED_LEAVES:
        leaf = leaf_at(visualizer, path)
        if is_missing(leaf):
            continue
        parts[VISUALIZER_OWNER] = visualizer = _without_leaf(visualizer, path)
        parts[TERRAIN_OWNER] = _with_leaf(parts[TERRAIN_OWNER], path, leaf)
    return parts


def _with_leaf(node: Mapping[str, Any], path: tuple[str, ...], leaf: Any) -> dict[str, Any]:
    """``node`` with ``leaf`` set at ``path`` (missing or non-mapping containers on the way are made): a copy along the
    path, everything else shared."""
    name = path[0]
    if len(path) == 1:
        return {**node, name: leaf}
    child = node.get(name)
    return {**node, name: _with_leaf(child if isinstance(child, Mapping) else {}, path[1:], leaf)}


def _without_leaf(node: Mapping[str, Any], path: tuple[str, ...]) -> dict[str, Any]:
    """``node`` without the leaf at ``path`` (which must exist): a copy along the path, everything else shared."""
    name = path[0]
    result = dict(node)
    if len(path) == 1:
        del result[name]
    else:
        result[name] = _without_leaf(node[name], path[1:])
    return result


def join_snapshot(parts: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The inverse of :func:`split_snapshot`: one nested snapshot from the owner payloads (a root's children merge).

    The carved leaves of the terrain payload are put back at their paths; where the Visualizer payload still holds one
    (a file written before the leaf was carved) the terrain payload's leaf wins. A row with ``join_needs_parent`` is
    put back only into a parent the other payloads hold as a mapping; otherwise it is left out (``unjoined_leaves``).
    """
    joined: dict[str, Any] = {}
    for owner in OWNERS:
        if owner == TERRAIN_OWNER:
            continue
        for key, value in (parts.get(owner) or {}).items():
            existing = joined.get(key)
            if (key in STRUCTURED_SETTINGS_ROOTS and isinstance(existing, Mapping) and isinstance(value, Mapping)):
                joined[key] = {**existing, **value}
            else:
                joined[key] = value
    terrain = parts.get(TERRAIN_OWNER) or {}
    left_out = unjoined_leaves(joined, terrain)
    for path, leaf in carved_leaf_values(terrain).items():
        if path not in left_out:
            joined = _with_leaf(joined, path, leaf)
    return joined


def unjoined_leaves(joined: Mapping[str, Any], terrain: Mapping[str, Any]) -> list[tuple[str, ...]]:
    """The carved leaves of the terrain payload the join leaves out of ``joined`` (the join of the other owners): the
    rows with ``join_needs_parent`` whose parent ``joined`` does not hold as a mapping."""
    return [path for path in carved_leaf_values(terrain)
            if path.join_needs_parent and not isinstance(leaf_at(joined, path[:-1]), Mapping)]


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


# --------------------------------------------------------------------------------------------------------- loading
@dataclass(frozen=True)
class QuarantineMove:
    """A file the loader refuses to read: the writer moves it to ``backups/`` (only while its bytes still match)."""

    path: Path
    kind: str           # "corrupt" | "orphan"
    sha256: str


@dataclass
class LoadedProfile:
    """What one read of a profile's files found. Reading writes nothing: the work it leaves is named here."""

    snapshot: Optional[dict] = None             # the joined nested snapshot (None: nothing readable)
    main_payload: Optional[Mapping] = None      # the main envelope the version, profile and metadata come from
    existed: bool = False                       # some profile file (or the one-file profile) was found
    failures: dict = None                       # owner -> failure code, for an owner file that was refused
    dirty_owners: set = None                    # owners whose file is behind this image (replay, migration, refusal)
    moves: list = None                          # QuarantineMove of every refused file

    def __post_init__(self) -> None:
        self.failures = {} if self.failures is None else self.failures
        self.dirty_owners = set() if self.dirty_owners is None else self.dirty_owners
        self.moves = [] if self.moves is None else self.moves


def _read_bytes(path: Optional[Path]) -> Optional[bytes]:
    if path is None:
        return None
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _parse_envelope(data: bytes) -> tuple[Optional[dict], Optional[str]]:
    """The envelope in ``data`` and None, or None and the failure code."""
    try:
        payload = json.loads(data.decode("utf-8"))
    except Exception:
        return None, "json_decode"
    if not isinstance(payload, dict) or not isinstance(payload.get("snapshot"), Mapping):
        return None, "invalid_snapshot"
    return payload, None


def load_profile_files(main_path: Path, profile: str) -> LoadedProfile:
    """Read a profile's files and decide its image; never writes (the load table of the contract).

    1. A redo record is replayed in memory, per owner and by digest (``replay_action``): an owner whose file still is
       the old one adopts the record's new bytes and is marked dirty, so the next write completes and removes it.
    2. ``main`` v3 + ``visualizer``: joined. A missing ``visualizer`` file is that owner at defaults (empty).
    3. ``main`` missing, or a one-file profile (an older ``settings_v2.json`` beside ``settings_v3.json``, or a
       main file whose ``version`` is below the layout's): its whole snapshot is the image and both owners are dirty,
       so the first flush writes the v3 set as one cross-owner commit. The older file is only ever read here.
    4. An owner file that is unparseable, has no snapshot, or belongs to another profile/owner is refused: that owner
       only starts at defaults and is dirty; its file is queued for the writer to move to ``backups/``.
    5. A ``visualizer`` file beside no readable v3 ``main`` is an orphan: queued for the same move, never read.
    A file that cannot be read for any reason but being absent raises ``OSError`` (the load fails closed).
    """
    paths = owner_paths(main_path)
    raw = {owner: _read_bytes(paths[owner]) for owner in OWNERS}
    effective = dict(raw)
    result = LoadedProfile()

    record_bytes = _read_bytes(record_path(main_path))
    record = parse_record(record_bytes) if record_bytes is not None else None
    if record_bytes is not None and record is None:
        logger.warning("[SETTINGS_PERSIST] Ignoring an unreadable redo record beside %s", main_path)
    adopted: set[str] = set()
    for entry in record.entries if record is not None else ():
        current = None if raw[entry.name] is None else sha256_hex(raw[entry.name])
        action = replay_action(entry, current)
        if action == "adopt":
            effective[entry.name] = entry.data
            adopted.add(entry.name)
        elif action == "superseded":
            logger.warning("[SETTINGS_PERSIST] Redo record for %s is superseded by a later write; left as is", entry.name)
    result.dirty_owners |= adopted

    def refuse(owner: str, code: str) -> None:
        result.failures[owner] = code
        result.dirty_owners.add(owner)
        if raw[owner] is not None:
            result.moves.append(QuarantineMove(paths[owner], "corrupt", sha256_hex(raw[owner])))
        logger.error("Refusing settings file %s (%s); that owner starts at defaults", paths[owner], code)

    def orphan_visualizer() -> None:
        for owner in (VISUALIZER_OWNER, TERRAIN_OWNER):
            if raw[owner] is not None and owner not in adopted:
                result.moves.append(QuarantineMove(paths[owner], "orphan", sha256_hex(raw[owner])))
                logger.warning("Settings %s file %s has no readable main file; moving it to backups", owner, paths[owner])

    def adopt_one_file(payload: dict, source: Path) -> None:
        # The whole profile in one file: it is this image, both owners are owed, the source is left untouched.
        result.snapshot = dict(payload["snapshot"])
        result.main_payload = {**payload, "version": LAYOUT_VERSION}
        result.dirty_owners.update(OWNERS)
        logger.info("Settings profile %s is in the one-file layout; it will be written as the v3 set", source)

    main_bytes = effective[MAIN_OWNER]
    if main_bytes is None:
        orphan_visualizer()
        legacy = legacy_path(main_path)
        legacy_bytes = _read_bytes(legacy)
        if legacy_bytes is None:
            return result
        result.existed = True
        payload, error = _parse_envelope(legacy_bytes)
        if error is None and not _one_file_profile_matches(payload, profile):
            # A one-file profile of another product profile is never adopted (same rule as a v3 owner file).
            error = "profile_mismatch"
        if error is not None:
            # The older file is never modified or moved: the failure is reported, the profile starts at defaults.
            result.failures[MAIN_OWNER] = error
            result.dirty_owners.update(OWNERS)
            logger.error("Cannot read the one-file settings profile %s (%s)", legacy, error)
            return result
        adopt_one_file(payload, legacy)
        return result

    result.existed = True
    payload, error = _parse_envelope(main_bytes)
    version = payload.get("version") if payload is not None else None
    if payload is not None and not (isinstance(version, int) and not isinstance(version, bool) and version >= LAYOUT_VERSION):
        if _one_file_profile_matches(payload, profile):
            orphan_visualizer()
            adopt_one_file(payload, main_path)
            return result
        # Another profile's one-file profile at this path: only main is refused (rule 4). This profile's own
        # Visualizer file beside it is read as usual, never set aside for a file that was not adopted.
        payload, error = None, "profile_mismatch"
    parts: dict[str, Mapping] = {}
    if payload is not None and payload.get("profile", profile) != profile:
        payload, error = None, "profile_mismatch"
    if payload is None:
        refuse(MAIN_OWNER, error or "invalid_snapshot")
    else:
        parts[MAIN_OWNER] = payload["snapshot"]
        result.main_payload = payload

    visualizer_bytes = effective[VISUALIZER_OWNER]
    if visualizer_bytes is None:
        logger.info("Settings visualizer file %s is missing; the Visualizer starts at defaults", paths[VISUALIZER_OWNER])
    else:
        vis_payload, vis_error = _parse_envelope(visualizer_bytes)
        if vis_payload is not None and (vis_payload.get("owner") != VISUALIZER_OWNER
                                        or vis_payload.get("profile", profile) != profile):
            vis_payload, vis_error = None, "profile_mismatch"
        if vis_payload is None:
            refuse(VISUALIZER_OWNER, vis_error or "invalid_snapshot")
        else:
            parts[VISUALIZER_OWNER] = vis_payload["snapshot"]
            if carved_leaf_values(vis_payload["snapshot"]):
                # Written before the leaves were carved: read as is, and both files are owed so the next flush moves
                # them (the terrain file's leaf wins where both hold one).
                result.dirty_owners.update((VISUALIZER_OWNER, TERRAIN_OWNER))

    terrain_bytes = effective[TERRAIN_OWNER]
    if terrain_bytes is None:
        logger.info("Settings terrain file %s is missing; its leaves are absent (defaults apply)", paths[TERRAIN_OWNER])
    else:
        terrain_payload, terrain_error = _parse_envelope(terrain_bytes)
        if terrain_payload is not None and (terrain_payload.get("owner") != TERRAIN_OWNER
                                            or terrain_payload.get("profile", profile) != profile):
            terrain_payload, terrain_error = None, "profile_mismatch"
        if terrain_payload is None:
            refuse(TERRAIN_OWNER, terrain_error or "invalid_snapshot")
        else:
            parts[TERRAIN_OWNER] = terrain_payload["snapshot"]
    result.snapshot = join_snapshot(parts)
    if any(leaf_at(result.snapshot, path) is not leaf
           for path, leaf in carved_leaf_values(parts.get(TERRAIN_OWNER) or {}).items()):
        # A leaf the join left out (its parent is not in the image): the terrain file is behind the image.
        result.dirty_owners.add(TERRAIN_OWNER)
    return result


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
