"""Settings persistence slice 4a, stage 1: the pure owner-file functions (partition, envelope, redo record, replay).

Nothing here touches a file or a store. Expectations are derived from ``owner_of`` (the one owner table), never from a
copy of it, and no default, preset or wording is pinned.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from core.settings.change_set import MAIN_OWNER, TERRAIN_OWNER, VISUALIZER_OWNER, owner_of
from core.settings.owner_files import (
    LAYOUT_VERSION,
    OWNERS,
    RecordEntry,
    build_record,
    join_snapshot,
    legacy_path,
    owner_paths,
    parse_record,
    record_path,
    replay_action,
    serialize_owner,
    serialize_record,
    sha256_hex,
    split_snapshot,
)

SECTION = "widgets.spotify_visualizer"
CUSTOM = "visualizer_custom_presets"


def _snapshot() -> dict:
    return {
        "display": {"hw_accel": True, "monitor_bindings": {"1": "a"}},
        "widgets": {
            "clock": {"enabled": True},
            "monitor_bindings": {"spotify_visualizer": "1"},
            "spotify_visualizer": {"mode": "m", "monitor": "1", "nested": {"a": [1, 2]}},
        },
        CUSTOM: {"mode_a": {"x": 1}},
        "plain": 5,
    }


def _leaf_owners(parts: dict) -> dict[str, str]:
    """Every top-level key (and every child of a split root) found in a payload, by the owner whose file holds it."""
    found: dict[str, str] = {}
    for owner, payload in parts.items():
        for key, value in payload.items():
            if key == "widgets":
                for child in value:
                    found[f"widgets.{child}"] = owner
            else:
                found[key] = owner
    return found


# ---------------------------------------------------------------------------------------------------- partition
def test_split_assigns_every_key_to_the_owner_owner_of_names():
    parts = split_snapshot(_snapshot())
    assert set(parts) == set(OWNERS)
    located = _leaf_owners(parts)
    assert located and all(owner_of(key) == owner for key, owner in located.items())
    assert located[SECTION] == VISUALIZER_OWNER and located[CUSTOM] == VISUALIZER_OWNER
    assert located["widgets.clock"] == MAIN_OWNER and located["display"] == MAIN_OWNER


def test_split_then_join_is_the_identity_and_changes_nothing_in_the_input():
    snapshot = _snapshot()
    before = deepcopy(snapshot)
    assert join_snapshot(split_snapshot(snapshot)) == snapshot
    assert snapshot == before


def test_split_shares_values_instead_of_copying_them():
    snapshot = _snapshot()
    parts = split_snapshot(snapshot)
    assert parts[VISUALIZER_OWNER]["widgets"]["spotify_visualizer"] is snapshot["widgets"]["spotify_visualizer"]
    assert parts[MAIN_OWNER]["display"] is snapshot["display"]


def test_split_edge_shapes_stay_with_the_right_owner():
    only_section = {"widgets": {"spotify_visualizer": {"a": 1}}}
    parts = split_snapshot(only_section)
    assert parts[MAIN_OWNER] == {} and join_snapshot(parts) == only_section

    empty_roots = {"widgets": {}, CUSTOM: {}}
    parts = split_snapshot(empty_roots)
    assert parts[MAIN_OWNER] == {"widgets": {}} and parts[VISUALIZER_OWNER] == {CUSTOM: {}}
    assert join_snapshot(parts) == empty_roots

    non_mapping_root = {"widgets": "not a mapping"}
    parts = split_snapshot(non_mapping_root)
    assert parts[MAIN_OWNER] == non_mapping_root and join_snapshot(parts) == non_mapping_root

    assert split_snapshot({}) == {owner: {} for owner in OWNERS}
    assert join_snapshot({MAIN_OWNER: {}}) == {}


def test_join_merges_a_structured_root_from_both_owners_without_dropping_either_side():
    joined = join_snapshot({
        MAIN_OWNER: {"widgets": {"clock": 1}},
        VISUALIZER_OWNER: {"widgets": {"spotify_visualizer": 2}, CUSTOM: {"m": 3}},
    })
    assert joined == {"widgets": {"clock": 1, "spotify_visualizer": 2}, CUSTOM: {"m": 3}}


# ------------------------------------------------------------------------------------------------------ names
def test_file_names_follow_the_main_file_and_only_the_v3_main_has_a_legacy_sibling(tmp_path: Path):
    main = tmp_path / "settings_v3.json"
    paths = owner_paths(main)
    assert paths == {MAIN_OWNER: main, VISUALIZER_OWNER: tmp_path / "settings_v3.visualizer.json",
                     TERRAIN_OWNER: tmp_path / "settings_v3.terrain.json"}
    assert record_path(main) == tmp_path / "settings_v3.commit.json"
    assert legacy_path(main) == tmp_path / "settings_v2.json"
    assert legacy_path(tmp_path / "settings_v2.json") is None
    assert legacy_path(tmp_path / "other.json") is None
    assert record_path(tmp_path / "other.json") == tmp_path / "other.commit.json"


# ---------------------------------------------------------------------------------------------------- envelope
def test_owner_envelopes_carry_no_revision_and_only_main_carries_metadata():
    main_bytes = serialize_owner(MAIN_OWNER, profile="P", partition={"a": 1}, metadata={"m": 2})
    vis_bytes = serialize_owner(VISUALIZER_OWNER, profile="P", partition={"b": 3})
    main, vis = json.loads(main_bytes), json.loads(vis_bytes)
    assert main == {"version": LAYOUT_VERSION, "profile": "P", "snapshot": {"a": 1}, "metadata": {"m": 2}}
    assert vis == {"version": LAYOUT_VERSION, "profile": "P", "snapshot": {"b": 3}, "owner": VISUALIZER_OWNER}
    assert not any("revision" in payload for payload in (main, vis))
    assert serialize_owner(MAIN_OWNER, profile="P", partition={"a": 1}, metadata={"m": 2}) == main_bytes


# ---------------------------------------------------------------------------------------------------- record
def _entry(name: str, body: bytes, old: bytes | None) -> RecordEntry:
    return RecordEntry(name=name, old_sha256=None if old is None else sha256_hex(old),
                       new_sha256=sha256_hex(body), data=body)


def test_record_round_trips_with_digests_and_opaque_bytes():
    entries = [_entry(MAIN_OWNER, b'{"a": "\\u00e9"}', b"old"), _entry(VISUALIZER_OWNER, b"{}", None)]
    record = build_record(4242, entries)
    parsed = parse_record(serialize_record(record))
    assert parsed == record
    assert parsed.entries[0].new_sha256 == sha256_hex(parsed.entries[0].data)
    assert parsed.entries[1].old_sha256 is None


@pytest.mark.parametrize("damage", ["garbage", "kind", "digest", "owner", "empty", "shape"])
def test_a_malformed_record_is_ignored_never_raised(damage: str):
    good = json.loads(serialize_record(build_record(1, [_entry(MAIN_OWNER, b"{}", b"x")])))
    if damage == "garbage":
        data = b"{not json"
    else:
        if damage == "kind":
            good["kind"] = "other"
        elif damage == "digest":
            good["owners"][0]["bytes"] = "{ }"
        elif damage == "owner":
            good["owners"][0]["name"] = "elsewhere"
        elif damage == "empty":
            good["owners"] = []
        else:
            del good["pid"]
        data = json.dumps(good).encode()
    assert parse_record(data) is None


@pytest.mark.parametrize(
    ("old", "new", "current", "expected"),
    [
        (b"old", b"new", b"new", "keep"),
        (b"old", b"new", b"old", "adopt"),
        (b"old", b"new", b"later", "superseded"),
        (b"old", b"new", None, "superseded"),         # deleted since: leave it missing
        (None, b"new", None, "adopt"),                # the commit created the file and never finished
        (None, b"new", b"new", "keep"),
        (None, b"new", b"other", "superseded"),
    ],
)
def test_replay_action_is_decided_by_digests_alone(old, new, current, expected):
    entry = _entry(MAIN_OWNER, new, old)
    assert replay_action(entry, None if current is None else sha256_hex(current)) == expected
