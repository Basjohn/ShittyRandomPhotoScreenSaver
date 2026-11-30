"""GPU-free prepared diagnostic packing: real EB bytes/refusals agree with the one-shot native API.

Requires the prepared-API native build. An older deployed module is explicitly skipped, never counted as proof.
No render host, shader bake, simulation replay, audio or operator preset is used.
"""
from __future__ import annotations

import ctypes
import gc
import json
import os
from pathlib import Path
import subprocess
import struct
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"


def _load():
    from rendering import native
    from rendering.native import loader

    if os.name != "nt" or not (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file():
        pytest.skip("prepared packing requires the built Windows native module")
    try:
        core = native.load(MODULE_DIR)
    except native.NativeCoreUnavailable as exc:
        if "speaks ABI" not in exc.reason:
            raise
        pytest.skip(f"prepared packing awaits a matching native build ({exc.reason})")
    if int(core.abi) < 54:
        pytest.skip("prepared packing awaits the ABI 54 native build; the deployed module is older")
    assert hasattr(core.module, "mode_blocks_prepare")
    assert hasattr(core.module, "mode_blocks_prepared")
    return core.module


@pytest.fixture(scope="module")
def module():
    return _load()


def _case(extent=(640.0, 360.0)):
    from core.visualizer_engine import extruded_bubble_native_schema as schema
    from rendering.native import extruded_bubble_program as programs
    from rendering.native.extruded_bubble_values import settings
    from rendering.native.mode import _card, _settings, program_json, schema_table_entry
    from rendering.quick.visualizer.native_route import _ModeContent
    from tests.test_native_eb_program_record import _card as make_card, _snapshot

    snapshot = _snapshot(extent)
    card = make_card(snapshot.presentation)
    program = programs.program(programs.variant_of(snapshot))
    declared, packs = program_json(program["passes"], program["targets"], program["streams"], program["buffers"],
                                   unread=program["unread"])
    preparation = (json.dumps(dict(schema_table_entry(schema.SCHEMA))), declared, packs)
    inputs = (_settings(settings(snapshot, card)), schema.SCHEMA.encode_drawn(snapshot),
              _card(_ModeContent.shown_card(None, card, snapshot)), tuple(int(v) for v in card["target_size"]))
    return preparation, inputs


def _facts(text):
    facts = json.loads(text)
    # One-shot admission makes a fresh program generation; prepared admission deliberately retains one generation.
    del facts["program"]["generation"]
    return facts


def _pack(module, preparation, inputs, capsule=None, *, facts=True, correction=None):
    if capsule is None:
        return module.mode_blocks(*preparation, *inputs, correction)
    return module.mode_blocks_prepared(capsule, *inputs, correction, facts)


def test_eb_changing_inputs_and_optional_facts_match_the_one_shot_api(module):
    preparation, first = _case()
    capsule = module.mode_blocks_prepare(*preparation)
    # Reuse one prepared program while card, target, packed settings and record values change with the test scene.
    _, second = _case((720.0, 400.0))
    assert any(a != b for a, b in zip(first, second))
    generations = []
    results = []
    for inputs in (first, second, first):
        expected, expected_facts = _pack(module, preparation, inputs)
        actual, facts = _pack(module, preparation, inputs, capsule)
        assert actual == expected
        assert _facts(facts) == _facts(expected_facts)
        generations.append(json.loads(facts)["program"]["generation"])
        lean, omitted = _pack(module, preparation, inputs, capsule, facts=False)
        assert lean == actual and omitted is None
        results.append(actual)
    assert len(set(generations)) == 1
    assert results[0] == results[2] and results[0] != results[1]
    correction = [float(i % 5 == 0) for i in range(16)]
    assert _pack(module, preparation, first, capsule, correction=correction)[0] == _pack(
        module, preparation, first, correction=correction)[0]


def test_refusals_match_and_do_not_poison_a_prepared_program(module):
    from core.visualizer_engine import extruded_bubble_native_schema as schema

    preparation, inputs = _case()
    capsule = module.mode_blocks_prepare(*preparation)
    settings, record, card, target = inputs
    unknown = json.loads(settings)
    unknown["unknown_prepared_test_setting"] = 1.0
    core_owned = json.loads(settings)
    core_owned["u_fade"] = 1.0
    overflow = json.loads(settings)
    scalar = next(name for name, value in overflow.items() if isinstance(value, (int, float)))
    overflow[scalar] = 1e39
    baseline, facts = _pack(module, preparation, inputs)
    record_names = {name for entry in json.loads(facts)["passes"]
                    for name, source in entry["sources"].items() if source == "record"}
    field = next(field for field in schema.SCHEMA.layout.fields
                 if field.name in record_names and field.kind == "f64")
    nonfinite = bytearray(record)
    struct.pack_into("<d", nonfinite, field.offset, float("nan"))
    invalid = [(("{}", record, card, target), None),
               ((json.dumps(unknown), record, card, target), None),
               ((json.dumps(core_owned), record, card, target), None),
               ((json.dumps(overflow), record, card, target), None),
               ((settings, record[:-1], card, target), None),
               ((settings, bytes(nonfinite), card, target), None),
               ((settings, record, None, target), None),
               (inputs, [1.0] * 15), (inputs, [object()] * 16)]
    for given, correction in invalid:
        errors = []
        for prepared in (None, capsule):
            with pytest.raises((ValueError, TypeError)) as caught:
                _pack(module, preparation, given, prepared, correction=correction)
            errors.append((type(caught.value), str(caught.value)))
        assert errors[0] == errors[1]
        assert _pack(module, preparation, inputs, capsule, facts=False)[0] == baseline


def test_preparation_refuses_invalid_schema_program_and_packs(module):
    preparation, _ = _case()
    schema, program, packs = preparation
    for given in (("{}", program, packs), (schema, "{}", packs), (schema, program, []),
                  (schema, program, [object()])):
        with pytest.raises((ValueError, TypeError)):
            module.mode_blocks_prepare(*given)


def test_capsule_type_name_and_independent_lifetimes(module):
    preparation, inputs = _case()
    first = module.mode_blocks_prepare(*preparation)
    second = module.mode_blocks_prepare(*preparation)
    expected = _pack(module, preparation, inputs)[0]
    create = ctypes.pythonapi.PyCapsule_New
    create.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p)
    create.restype = ctypes.py_object
    foreign = create(1, b"srpss.foreign_test_capsule", None)
    for invalid in (None, object(), foreign):
        with pytest.raises(ValueError):
            module.mode_blocks_prepared(invalid, *inputs)
    del first
    gc.collect()
    assert _pack(module, preparation, inputs, second, facts=False)[0] == expected


def _lifetime_probe():
    # An owned subprocess contains any lifetime failure and finalizes the module with retained CPU capsules alive.
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    module = _load()
    preparation, inputs = _case()
    for _ in range(12):
        capsule = module.mode_blocks_prepare(*preparation)
        try:
            module.mode_blocks_prepared(capsule, inputs[0], inputs[1][:-1], inputs[2], inputs[3])
        except ValueError:
            pass
        else:
            raise AssertionError("short record was accepted")
        module.mode_blocks_prepared(capsule, *inputs)
        del capsule
        gc.collect()
    # Keep references after this function returns so interpreter teardown, rather than this scope, releases them.
    globals()["_shutdown_app"] = app
    globals()["_shutdown_capsules"] = [module.mode_blocks_prepare(*preparation) for _ in range(2)]


def test_capsules_release_after_errors_and_at_interpreter_shutdown(module):
    result = subprocess.run([sys.executable, "-c",
                             "from tests.test_native_prepared_blocks import _lifetime_probe; _lifetime_probe()"],
                            cwd=ROOT, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
