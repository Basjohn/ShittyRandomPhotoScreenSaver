"""Layer L digests by name (Fast_Reactivity_Baselines.md 11.2, operator 18 Dec).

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


# ---------------------------------------------------------------- features newer than a capture (11.2, box 4.5)

def _frozen_run(mode="extruded_bubble", run=""):
    """A declared material run of ``mode`` and the settings it draws: the frozen fixture over the canonical defaults."""
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import native_record_identity as nri

    item = next(i for i in rs.material(mode, corpus.load_manifest()) if i["run"] == run)
    configuration = nri.acceptance_configuration(mode, run, nri.load_settings_fixture(rs.fixture(mode), mode))
    return item, nri.run_settings(mode, configuration)


def _at_off(key, values):
    from tools.visualizer_replay import native_record_identity as nri

    off = nri.setting_off(key)
    return off is not nri._UNSET and nri._same_setting(key, values[key], off)


def test_a_newer_feature_at_off_replays_and_one_set_otherwise_is_refused_by_name():
    from tools.visualizer_replay import native_record_identity as nri

    item, values = _frozen_run()
    at_off = next(k for k in sorted(values) if _at_off(k, values))
    set_on = next(k for k in sorted(values) if not _at_off(k, values))
    stored = "2026-12-19 10:00:00"
    key = rs.material_key(item)

    def judged(missing):
        return {key: {"stored": stored, "settings_keys": sorted(set(values) - {missing})}}

    nri.refuse_newer_features("extruded_bubble", [item], judged(at_off))           # off: replayed, its names left out
    with pytest.raises(rs.Refused) as refused:
        nri.refuse_newer_features("extruded_bubble", [item], judged(set_on))
    message = str(refused.value)
    assert set_on in message and json.dumps(nri._jsonable(values[set_on])) in message and stored in message
    assert at_off not in message


def test_a_feature_needing_an_ability_is_judged_against_its_needs_off():
    from core.settings.visualizer_mode_settings import Toggle, require_mode_settings
    from tools.visualizer_replay import native_record_identity as nri

    _item, values = _frozen_run()
    control = next(c for c in require_mode_settings("extruded_bubble").needing_controls
                   if isinstance(c, Toggle) and c.key in values)
    captured = set(values) - {control.key}
    off = control.needs.off
    assert nri.newer_features({**values, control.key: off}, captured) == []
    assert nri.newer_features({**values, control.key: not off}, captured) == [(control.key, not off, off)]


def test_a_sentinel_edge_newer_than_its_capture_is_refused():
    from tools.visualizer_replay import native_record_identity as nri
    from tools.visualizer_replay.reactivity_settings import SETTING_EDGES

    run, edge = next(iter(SETTING_EDGES["extruded_bubble"].items()))
    item, values = _frozen_run(run=run)
    newer = next(iter(edge))
    assert not _at_off(newer, values)                    # the sentinel's own switch is on: what it exists to judge
    stored = {rs.material_key(item): {"stored": "2026-12-19 10:00:00", "settings_keys": sorted(set(values) - {newer})}}
    with pytest.raises(rs.Refused, match=newer):
        nri.refuse_newer_features("extruded_bubble", [item], stored)


def test_every_stored_run_holds_no_newer_feature():
    """The stores captured before runs recorded their keys read the 20 Dec record: none of their runs is refused."""
    from tools import recording_corpus as corpus
    from tools.visualizer_replay import native_record_identity as nri

    modes = json.loads(nri.LEGACY_SETTINGS_KEYS.read_text(encoding="utf-8"))["modes"]
    manifest = corpus.load_manifest()
    for file in sorted(rs.STORE.glob("*_L.json.xz")):
        document = rs.load(file)
        mode = document["mode"]
        assert mode in modes, file.name
        items = [item for item in rs.material(mode, manifest) if rs.material_key(item) in document["runs"]]
        assert items, file.name
        nri.refuse_newer_features(mode, items, document["runs"])


def test_the_run_that_moves_every_control_leaves_the_newer_ones_off(monkeypatch):
    """A setting added after the runs were admitted stays off in the generated run, which moves all the others."""
    from tools.visualizer_replay import reactivity_settings as settings

    _item, values = _frozen_run(run=settings.GENERATED_RUN)
    moved = next(k for k in sorted(values) if not _at_off(k, values) and k.startswith("extruded_bubble_") and values[k] != _frozen_run()[1][k])
    known = settings.admitted_settings_keys("extruded_bubble") - {moved}
    monkeypatch.setattr(settings, "admitted_settings_keys", lambda _mode: known)
    _item, later = _frozen_run(run=settings.GENERATED_RUN)
    _item, base = _frozen_run()
    assert later[moved] == base[moved] and values[moved] != base[moved]


# ------------------------------------------------------------------ --proof bound to the replay's identity

_MODULE = {"abi": 80, "commit": "c" * 40, "sha256": "a" * 64}
_RUNTIME = {"backend": "vulkan", "module_abi": 80, "qt_runtime": "6.12.1",
            "device": {"device_name": "GPU", "vendor_id": 1, "device_id": 2, "driver_version": 3, "api_version": 4,
                       "pipeline_cache_uuid": "0" * 32}}
_OS = "Windows-11"


def _proof(tmp_path, *, module=_MODULE, runtime=_RUNTIME, os_name=_OS, mode="waveform_ribbon"):
    proof = tmp_path / "reactivity_baselines.json"
    proof.write_text(json.dumps({"mode": mode, "action": "compare", "module_context": {"current": module},
                                 "runtime_context": {"current": {"runtime_identity": runtime, "os": os_name}},
                                 "runs": {"k": {"P": {"pass": True}}}}))
    return proof


def test_a_proof_from_the_replays_module_and_runtime_passes(tmp_path):
    from tools.visualizer_replay.native_record_identity import proof_identity_problem

    assert proof_identity_problem(_proof(tmp_path), "waveform_ribbon", _MODULE, _RUNTIME, _OS) is None


@pytest.mark.parametrize("named,proof_kwargs", [
    ("module.sha256", dict(module={**_MODULE, "sha256": "b" * 64})),
    ("module.abi", dict(module={**_MODULE, "abi": 79})),
    ("runtime.qt_runtime", dict(runtime={**_RUNTIME, "qt_runtime": "6.12.2"})),
    ("runtime.device.driver_version", dict(runtime={**_RUNTIME, "device": {**_RUNTIME["device"], "driver_version": 9}})),
    ("os", dict(os_name="Windows-10")),
])
def test_a_proof_from_another_module_or_runtime_is_refused_by_name(tmp_path, named, proof_kwargs):
    from tools.visualizer_replay.native_record_identity import proof_identity_problem

    problem = proof_identity_problem(_proof(tmp_path, **proof_kwargs), "waveform_ribbon", _MODULE, _RUNTIME, _OS)
    assert problem is not None and f"{named} " in problem


def test_a_proof_recording_no_identity_or_of_another_mode_is_refused(tmp_path):
    from tools.visualizer_replay.native_record_identity import proof_identity_problem

    bare = tmp_path / "bare.json"
    bare.write_text(json.dumps({"mode": "waveform_ribbon", "action": "compare", "runs": {}}))
    assert "no module or runtime identity" in proof_identity_problem(bare, "waveform_ribbon", _MODULE, _RUNTIME, _OS)
    assert "not a compare" in proof_identity_problem(_proof(tmp_path, mode="spectrum"), "waveform_ribbon", _MODULE,
                                                     _RUNTIME, _OS)


def test_every_neon_pass_with_a_block_of_its_own_is_digested_by_member():
    """The sky map had no member list, so its block was digested whole and three added settings moved every stored run
    (22 Dec). What stays whole is the core's own blocks and the shared rain field's fixed one."""
    import re

    from rendering.native.shockwave_grid_shaders import shader_files
    from tools.visualizer_replay.native_record_identity import _neon_layouts

    layouts = _neon_layouts()
    declared = {m.group(1) for name, text in shader_files().items() if name.endswith(".comp")
                for m in re.finditer(r"uniform\s+(\w+)\s*\{", text)}
    named = {layout.name for layout in layouts.values()}
    assert declared - named == {"SurfaceField"}
    assert "uMoonTilt" in {field[0] for field in layouts["sky_map"].fields}
