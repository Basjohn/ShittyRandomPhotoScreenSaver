"""CPU-only NativeBlocks consumer contracts with a recording prepared native API; no native module is loaded."""
from __future__ import annotations

import gc
import json
from types import SimpleNamespace
import weakref

import pytest

from tools.visualizer_replay import native_record_identity as identity
from core.visualizer_engine.native_schema import NativeLayout

_FIELDS = ('on', 'groups', 'used', 'vertex_count', 'instance_count')
_LAYOUT = NativeLayout.build(tuple((name, 'u32', 1) for name in _FIELDS))
_SCHEMA_ID = 1


class _Capsule:
    pass


class _Module:
    def __init__(self):
        self.preparations = []
        self.packs = []
        self.fail = False

    def mode_blocks_prepare(self, table, declared, packs):
        capsule = _Capsule()
        self.preparations.append((weakref.ref(capsule), table, declared, packs))
        return capsule

    def mode_blocks_prepared(self, capsule, settings, record, card, target, correction, with_facts):
        self.packs.append((weakref.ref(capsule), settings, record, card, target, correction, with_facts))
        if self.fail:
            raise ValueError("test input refused")
        found = [name.encode() + b":" + record for name in ("base", "conditional", "compute", "instances", "setting")]
        facts = {"passes": [{"sources": {"gain": "settings", "on": "record", "u_dpr": "core"}}
                            for _ in found]}
        return found, json.dumps(facts) if with_facts else None

    def mode_blocks(self, *args):
        raise AssertionError("one-shot packing is not a prepared consumer fallback")


@pytest.fixture
def consumer(monkeypatch):
    from core.visualizer_engine import native_schema
    from rendering.native import mode
    from rendering.quick.visualizer import native_route

    mode_id = "prepared_consumer_test"
    schema = SimpleNamespace(layout=_LAYOUT, schema_id=_SCHEMA_ID)
    monkeypatch.setattr(native_schema, "schema_for_mode", lambda value: schema)
    monkeypatch.setattr(mode, "schema_table_entry", lambda value: {"test_schema": "prepared"})
    monkeypatch.setattr(mode, "_card", lambda value: json.dumps(value, sort_keys=True))
    built = []

    def build(variant):
        built.append(variant)
        return {"passes": [SimpleNamespace(name="base"), SimpleNamespace(name="conditional", when="on"),
                           SimpleNamespace(name="compute", groups=("groups", 1, 1)),
                           SimpleNamespace(name="instances", geometry=SimpleNamespace(
                               instance_from="particles", vertices="vertex_count", instances="instance_count")),
                           SimpleNamespace(name="setting", geometry=SimpleNamespace(vertices=3,
                                                                                     instances="setting_count"))],
                "targets": [], "streams": [SimpleNamespace(name="particles", used="used")]}

    def declare(passes, targets, streams, buffers, *, images, unread):
        return json.dumps({"passes": [ps.name for ps in passes]}), [b"test_pack"]

    monkeypatch.setitem(native_route.GENERIC_MODE_PROGRAM_VARIANTS, mode_id, (None, build))
    monkeypatch.setattr(mode, "program_json", declare)
    module = _Module()
    declaration = identity.LMode(mode_id, layouts=lambda: {})
    packer = identity.NativeBlocks(declaration, SimpleNamespace(module=module))
    return packer, module, built


def _input(**changed):
    return _LAYOUT.pack(_SCHEMA_ID, {"on": 1, "groups": 2, "used": 4, "vertex_count": 6, "instance_count": 3,
                                     **changed})


def _call(packer, *, record=None, settings=None, card=None, sizes=None, variant=(1,)):
    return packer.native_blocks(_input() if record is None else record,
                                {"gain": 1.25, "setting_count": 2} if settings is None else settings,
                                {"target_size": (32, 24), "fade": 0.5} if card is None else card,
                                {"scene": (32, 24)} if sizes is None else sizes, variant)


def test_reuses_preparation_and_sources_but_forwards_each_changing_input(consumer):
    packer, module, built = consumer
    first, sources = _call(packer)
    sources["gain"] = "caller mutation"
    changed_record = _input(on=0)
    settings = {"gain": 3.5, "setting_count": 7}
    card = {"target_size": (48, 36), "fade": 0.75}
    second, sources = _call(packer, record=changed_record, settings=settings, card=card)
    assert len(module.preparations) == len(built) == 1
    assert [entry[-1] for entry in module.packs] == [True, False]
    assert module.packs[0][0]() is module.packs[1][0]()
    assert json.loads(module.packs[1][1]) == settings
    assert module.packs[1][2] == changed_record
    assert json.loads(module.packs[1][3]) == json.loads(json.dumps(card))
    assert module.packs[1][4:6] == ((48, 36), None)
    assert second["base"] != first["base"] and second["conditional"] is None
    assert sources == {"gain": "settings", "on": "record", "u_dpr": "core"}


def test_key_includes_sizes_and_variant_and_retains_only_one_entry(consumer):
    packer, module, _ = consumer
    _call(packer, sizes={"scene": (32, 24), "other": (8, 8)})
    first = module.preparations[-1][0]
    _call(packer, sizes={"other": (8, 8), "scene": (32, 24)})
    assert len(module.preparations) == 1
    _call(packer, sizes={"scene": (33, 24), "other": (8, 8)})
    gc.collect()
    assert first() is None
    second = module.preparations[-1][0]
    _call(packer, sizes={"scene": (33, 24), "other": (8, 8)}, variant=(2,))
    gc.collect()
    assert second() is None
    _call(packer, sizes={"scene": (32, 24), "other": (8, 8)})
    assert len(module.preparations) == 4
    assert sum(reference() is not None for reference, *_ in module.preparations) == 1
    assert all(entry[-1] for entry in module.packs if entry is not module.packs[1])


def test_refused_first_input_retries_facts_without_preparing_again(consumer):
    packer, module, _ = consumer
    module.fail = True
    with pytest.raises(ValueError, match="test input refused"):
        _call(packer)
    module.fail = False
    _call(packer)
    _call(packer)
    assert len(module.preparations) == 1
    assert [entry[-1] for entry in module.packs] == [True, True, False]


@pytest.mark.parametrize("changed,undrawn", [({"on": 0}, "conditional"), ({"groups": 0}, "compute"),
                                            ({"used": 0}, "instances"), ({"vertex_count": 0}, "instances"),
                                            ({"instance_count": 0}, "instances")])
def test_record_draw_predicates_remain_per_input(consumer, changed, undrawn):
    packer, _, _ = consumer
    baseline, _ = _call(packer)
    altered, _ = _call(packer, record=_input(**changed))
    assert all(value is not None for value in baseline.values())
    assert [name for name, value in altered.items() if value is None] == [undrawn]
    settings_zero, _ = _call(packer, settings={"gain": 1.25, "setting_count": 0})
    assert settings_zero["setting"] is None


@pytest.mark.parametrize("missing", ["mode_blocks_prepare", "mode_blocks_prepared"])
def test_missing_prepared_api_refuses_with_rebuild_instruction(consumer, missing):
    packer, module, _ = consumer
    setattr(module, missing, None)
    with pytest.raises(RuntimeError, match="Build/deploy the matching native module"):
        _call(packer)
    assert module.preparations == module.packs == []


def test_layout_selection_reads_exact_values_and_refuses_unknown_or_truncated_fields():
    import math
    import struct
    from core.visualizer_engine.native_schema import NativeLayout

    layout = NativeLayout.build((('count', 'u32', 1), ('phase', 'f64', 1), ('points', 'f32', 4096)))
    record = layout.pack(1, {'count': 7, 'phase': -0.0, 'points': [float(i) for i in range(4096)]})
    selected = layout.unpack(record, names=('count', 'phase'))
    assert selected == {key: value for key, value in layout.unpack(record).items() if key in selected}
    assert math.copysign(1, selected['phase']) == -1
    assert layout.unpack(record, names=()) == {}
    with pytest.raises(KeyError):
        layout.unpack(record, names=('missing',))
    with pytest.raises(struct.error):
        layout.unpack(record[:8], names=('count',))


@pytest.mark.parametrize('word,value', [(0, 0), (4, 0)])
def test_corrupt_schema_header_still_refuses_after_prepared_packing(consumer, word, value):
    import struct
    from core.visualizer_engine.native_schema import PayloadRefused
    packer, _, _ = consumer
    corrupt = bytearray(_input())
    struct.pack_into('<I', corrupt, word, value)
    with pytest.raises(PayloadRefused):
        _call(packer, record=bytes(corrupt))


def test_serialized_input_reaches_packer_and_digest_without_reserializing(consumer, monkeypatch):
    from rendering.native import mode, program_values
    packer, module, _ = consumer
    settings = {'gain': -0.0, 'setting_count': 2}
    card = {'target_size': (32, 24), 'fade': 0.5}
    settings_text, card_text = mode._settings(settings), mode._card(card)
    monkeypatch.setattr(mode, '_settings', lambda *_: pytest.fail('settings serialized twice'))
    monkeypatch.setattr(mode, '_card', lambda *_: pytest.fail('card serialized twice'))
    blocks, _ = packer.native_blocks(_input(), settings, card, {}, (1,),
                                     settings_json=settings_text, card_json=card_text)
    assert module.packs[-1][1] == settings_text and module.packs[-1][3] == card_text
    native = {'drawn': True, 'record': _input(), 'settings': settings, 'card': card, 'sizes': {}, 'blocks': blocks,
              'settings_json': settings_text, 'card_json': card_text}
    monkeypatch.setattr(program_values, 'settings_json', lambda *_: pytest.fail('digest serialized settings twice'))
    digests = identity.NativeDigests(packer.declaration.mode_id)
    digests.add(native)
    assert digests.entry()['inputs'] == 1
