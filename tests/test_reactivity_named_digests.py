"""Layer L digests by name (Fast_Reactivity_Baselines.md 11.2; Small_Changes box 4.5, operator 18 Dec).

A capture digests each column by name and keeps the names; a compare digests over exactly those, so a setting, card key,
block member or record field added after the capture moves nothing, while one the capture holds and the run lacks still
moves its column. The unnamed digests (captures stored before names) are unchanged, and a conversion re-stores a run only
where the old capture's judged columns are identical, or a passing P compare proves one that judges none.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from tools.visualizer_replay import reactivity_store as rs
from tools.visualizer_replay.native_record_identity import NativeDigests, _conversion_problem


@dataclass(frozen=True)
class _Field:
    name: str
    offset: int
    size: int


class _Layout:
    def __init__(self, *fields):
        self.fields = fields


# The record's header (schema id, byte count) comes first, as NativeLayout places it; it moves when a field is added.
_RECORD = _Layout(_Field("payload_schema", 0, 4), _Field("record_bytes", 4, 4), _Field("level", 8, 4),
                  _Field("beat", 12, 4))
_RECORD_GROWN = _Layout(_Field("payload_schema", 0, 4), _Field("record_bytes", 4, 4), _Field("level", 8, 4),
                        _Field("beat", 12, 4), _Field("added", 16, 4))
_HEAD = b"\x07\x00\x00\x00\x10\x00\x00\x00"
_HEAD_GROWN = b"\x08\x00\x00\x00\x14\x00\x00\x00"
_BLOCKS = {"pass": {"u_a": (0, 4, "float"), "u_b": (4, 4, "float")}}
_BLOCKS_GROWN = {"pass": {"u_a": (0, 4, "float"), "u_b": (4, 4, "float"), "u_new": (8, 4, "float")}}


def _native(*, record=_HEAD + b"\x01\x00\x00\x00\x02\x00\x00\x00", settings=None, card=None, block=b"AAAABBBB",
            variant=(1, 2), drawn=True):
    return {"drawn": drawn, "record": record, "settings": settings or {"gain": 1.5, "colour": [1, 2, 3]},
            "card": card or {"width": 10}, "sizes": {"scene": [4, 4]}, "variant": list(variant),
            "blocks": {"pass": block}}


def _digests(names, *, record=_RECORD, blocks=_BLOCKS, legacy=False):
    digests = NativeDigests("spectrum", names=names, legacy=legacy)
    digests.record_layout, digests.block_layouts = record, blocks
    return digests


def _capture(*natives):
    digests = _digests("collect")
    for native in natives:
        digests.add(native)
    return digests.entry()


def _compare(names, *natives, record=_RECORD, blocks=_BLOCKS):
    digests = _digests(names, record=record, blocks=blocks)
    for native in natives:
        digests.add(native)
    return digests.entry()


def test_a_compare_over_the_captured_names_reproduces_the_capture():
    natives = (_native(), _native(drawn=False), _native(settings={"gain": 2.0, "colour": [1, 2, 3]}))
    captured = _capture(*natives)
    assert captured["names"]["settings"] == ["colour", "gain"]
    assert _compare(captured["names"], *natives)["columns"] == captured["columns"]


@pytest.mark.parametrize("newer", ["setting", "card", "size", "variant part", "block member", "record field"])
def test_a_name_added_after_the_capture_moves_nothing(newer):
    captured = _capture(_native())
    later = {
        "setting": dict(settings={"gain": 1.5, "colour": [1, 2, 3], "added": 7}),
        "card": dict(card={"width": 10, "added": 1}),
        "size": {},
        "variant part": dict(variant=(1, 2, 3)),
        "block member": dict(block=b"AAAABBBBCCCC"),
        "record field": dict(record=_HEAD_GROWN + b"\x01\x00\x00\x00\x02\x00\x00\x00\x09\x00\x00\x00"),
    }[newer]
    native = _native(**later)
    if newer == "size":
        native["sizes"] = {"scene": [4, 4], "added": [1, 1]}
    run = _compare(captured["names"], native, record=_RECORD_GROWN, blocks=_BLOCKS_GROWN)
    assert run["columns"] == captured["columns"]
    assert run["left_out"]                                   # reported, not judged


@pytest.mark.parametrize("column,native", [
    ("settings", _native(settings={"gain": 1.5})),
    ("card", _native(card={"height": 10})),
    ("blocks", _native(block=None)),
])
def test_a_captured_name_the_run_lacks_moves_its_column(column, native):
    captured = _capture(_native())
    run = _compare(captured["names"], native)
    assert run["columns"][column] != captured["columns"][column]


@pytest.mark.parametrize("column,native", [
    ("settings", _native(settings={"gain": 1.25, "colour": [1, 2, 3]})),
    ("settings", _native(settings={"gain": 1.5, "colour": [1.0, 2, 3]})),     # a retyped value is a change
    ("card", _native(card={"width": 11})),
    ("blocks", _native(block=b"AAAABBBC")),
    ("record", _native(record=_HEAD + b"\x01\x00\x00\x00\x03\x00\x00\x00")),
])
def test_a_changed_value_moves_its_column(column, native):
    captured = _capture(_native())
    assert _compare(captured["names"], native)["columns"][column] != captured["columns"][column]


#: What the producer before names (d07a69c8a^) digested for these inputs: the unnamed digests stay byte for byte.
_UNNAMED_BEFORE = {"record": "d5703419db5b43e40000000000000000d5703419db5b43e4",
                   "settings": "e6a37543294747d00000000000000000e6a37543294747d0",
                   "card": "8e87990114a87d6e00000000000000008e87990114a87d6e",
                   "blocks": "abfcebe15377221b0000000000000000ece8101c17ce3a44"}
_UNNAMED_INPUTS = (dict(record=b"\x01\x00\x00\x00\x02\x00\x00\x00"),
                   dict(record=b"\x01\x00\x00\x00\x02\x00\x00\x00", drawn=False),
                   dict(record=b"\x01\x00\x00\x00\x02\x00\x00\x00", block=b"AAAACCCC"))


def test_the_unnamed_digests_are_the_ones_captured_before_names():
    unnamed = _digests(None)
    both = _digests("collect", legacy=True)
    for kwargs in _UNNAMED_INPUTS:
        unnamed.add(_native(**kwargs))
        both.add(_native(**kwargs))
    assert unnamed.entry()["columns"] == _UNNAMED_BEFORE
    assert both.entry()["legacy_columns"] == _UNNAMED_BEFORE
    assert "names" not in unnamed.entry()


def test_the_record_header_is_never_named():
    assert not {"payload_schema", "record_bytes"} & set(_capture(_native())["names"]["record"])


def test_a_member_of_a_type_the_layout_does_not_size_is_hashed_whole():
    blocks = {"pass": {"u_m": (0, 4, "mat3"), "u_b": (12, 4, "float")}}
    first = _digests("collect", blocks=blocks)
    first.add(_native(block=b"AAAAAAAAAAAABBBB"))
    second = _digests(first.entry()["names"], blocks=blocks)
    second.add(_native(block=b"AAAAAAAAZZZZBBBB"))          # a byte past the 4 the layout claims for mat3
    assert first.entry()["columns"]["blocks"] != second.entry()["columns"]["blocks"]


def _stored(columns, inputs=2, names=None):
    return {"inputs": inputs, "columns": columns, **({"names": names} if names else {})}


def test_a_conversion_needs_every_judged_column_identical():
    zero = rs.ZERO
    old = _stored({"geometry": zero + "11" * rs.DIGEST_BYTES, "record": zero * 2})
    same = {"inputs": 2, "legacy_columns": {"geometry": zero + "11" * rs.DIGEST_BYTES}}
    moved = {"inputs": 2, "legacy_columns": {"geometry": zero + "22" * rs.DIGEST_BYTES}}
    assert _conversion_problem("extruded_bubble", "k", old, same, None) is None
    assert "geometry differs" in _conversion_problem("extruded_bubble", "k", old, moved, None)
    assert "inputs" in _conversion_problem("extruded_bubble", "k", old, {"inputs": 3, "legacy_columns": {}}, None)
    assert "already names" in _conversion_problem("extruded_bubble", "k", _stored({}, names={"settings": []}),
                                                  same, None)
    assert "no run" in _conversion_problem("extruded_bubble", "k", None, same, None)
    assert "inputs" in _conversion_problem("extruded_bubble", "k", _stored({}, inputs=0),
                                           {"inputs": 0, "legacy_columns": {}}, None)


def test_a_conversion_judging_nothing_needs_a_passing_p_compare(tmp_path):
    old = _stored({"record": rs.ZERO * 2, "settings": rs.ZERO * 2})            # no response view: record not judged
    replay = {"inputs": 2, "legacy_columns": {}}
    assert "--proof" in _conversion_problem("waveform_ribbon", "k", old, replay, None)
    proof = tmp_path / "reactivity_baselines.json"
    proof.write_text(json.dumps({"mode": "waveform_ribbon", "action": "compare", "runs": {"k": {"P": {"pass": True}}}}))
    assert _conversion_problem("waveform_ribbon", "k", old, replay, proof) is None
    proof.write_text(json.dumps({"mode": "waveform_ribbon", "action": "compare", "runs": {"k": {"P": {"pass": False}}}}))
    assert "no passing P compare" in _conversion_problem("waveform_ribbon", "k", old, replay, proof)
    proof.write_text(json.dumps({"mode": "spectrum", "action": "compare", "runs": {"k": {"P": {"pass": True}}}}))
    assert "no passing P compare" in _conversion_problem("waveform_ribbon", "k", old, replay, proof)
