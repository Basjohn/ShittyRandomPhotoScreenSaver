"""``tools/pack_salt.py``: the harness salt that makes every native pack new to every pipeline cache (step 6 rung 3).

GPU-free: real shipped packs (code-owned build output, never a preset or authored setting) salted with two salts give
two valid ``QShader`` packs whose SPIR-V differs from each other and from the original, while everything else in the
pack (the reflection, the other variants, the binding maps) stays byte for byte; the salted SPIR-V is the original
plus one ``OpSourceExtension`` and the generator word; malformed SPIR-V and things that are not packs are left alone;
the module wrapper salts only the pipeline-creating calls; ``d1_run`` forwards the option.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QShader, QShaderCode, QShaderKey, QShaderVersion

from tools import artifact_paths, d1_run, pack_salt

ROOT = Path(__file__).resolve().parents[1]
NEON = ROOT / "widgets" / "spotify_visualizer" / "shaders" / "shockwave_grid"
PACKS = (NEON / "neon_basin_surface.frag.qsb", NEON / "neon_basin_surface.vert.qsb")
SALTS = (0x5A17_0001, 0x5A17_0002)


def _spirv(pack: bytes) -> list[bytes]:
    shader = QShader.fromSerialized(QByteArray(pack))
    assert shader.isValid()
    return [bytes(shader.shader(key).shader().data()) for key in shader.availableShaders()
            if key.source() == QShader.Source.SpirvShader]


def _stream(pack: bytes) -> bytes:
    """A pack's serialized stream (``qCompress``: a 4-byte big-endian length, then zlib)."""
    data = zlib.decompress(pack[4:])
    assert len(data) == int.from_bytes(pack[:4], "big")
    return data


def _words(spirv: bytes) -> list[int]:
    return list(struct.unpack(f"<{len(spirv) // 4}I", spirv))


def _without_salt(salted: bytes, original: bytes) -> list[int]:
    """The salted module with its one inserted OpSourceExtension taken out and the original generator put back."""
    words, at = _words(salted), 5
    extensions = []
    while at < len(words):
        count, op = words[at] >> 16, words[at] & 0xFFFF
        assert count and at + count <= len(words)          # every instruction's count walks to the end exactly
        if op == 4:
            extensions.append((at, count))
        at += count
    assert at == len(words)
    inserted = [(start, count) for start, count in extensions
                if b"srpss-prime-salt-" in struct.pack(f"<{count - 1}I", *words[start + 1:start + count])]
    assert len(inserted) == 1
    start, count = inserted[0]
    words[2] = _words(original)[2]
    return words[:start] + words[start + count:]


@pytest.mark.parametrize("path", PACKS, ids=lambda p: p.name)
def test_two_salts_give_two_valid_packs_with_new_spirv_and_the_same_reflection(path):
    original = path.read_bytes()
    baseline = bytes(QShader.fromSerialized(QByteArray(original)).serialized().data())   # this Qt's own form
    (spirv,) = _spirv(original)
    outputs = []
    for salt in SALTS:
        salted, modules = pack_salt.salted_pack(original, salt)
        assert modules == 1
        shader = QShader.fromSerialized(QByteArray(salted))
        assert shader.isValid() and shader.stage() == QShader.fromSerialized(QByteArray(original)).stage()
        assert [k.source() for k in shader.availableShaders()] == [
            k.source() for k in QShader.fromSerialized(QByteArray(original)).availableShaders()]
        (new,) = _spirv(salted)
        words = _words(new)
        assert words[0] == pack_salt.SPIRV_MAGIC and words[2] == salt
        assert f"srpss-prime-salt-{salt}".encode() in new
        assert _without_salt(new, spirv) == _words(spirv)     # nothing else in the module moved
        # Everything but the SPIR-V bytes (the reflection: inputs, outputs, uniform blocks, samplers; the GLSL, HLSL
        # and MSL variants; the binding maps) is byte for byte the original's.
        old_field = len(spirv).to_bytes(4, "big") + spirv
        assert _stream(baseline).count(old_field) == 1
        assert _stream(baseline).replace(old_field, len(new).to_bytes(4, "big") + new) == _stream(salted)
        outputs.append(new)
    assert outputs[0] != outputs[1] and spirv not in outputs


def test_the_float_salt_is_opt_in():
    original = PACKS[0].read_bytes()
    plain, _ = pack_salt.salted_pack(original, SALTS[0])
    floats, _ = pack_salt.salted_pack(original, SALTS[0], floats=True)
    (plain_spirv,), (float_spirv,) = _spirv(plain), _spirv(floats)
    assert len(plain_spirv) == len(float_spirv) and plain_spirv != float_spirv


def test_malformed_spirv_and_non_packs_are_left_alone():
    module = struct.pack("<5I", pack_salt.SPIRV_MAGIC, 0x00010000, 0, 8, 0)
    capability = struct.pack("<2I", (2 << 16) | 17, 1)
    function_type = struct.pack("<2I", (2 << 16) | 19, 2)          # OpTypeVoid: past the head
    assert pack_salt.salted_spirv(module + capability + function_type, 7) is not None
    for bad in (b"", b"\x03\x02\x23\x07" * 3,                                   # too short
                module + capability + b"\x00",                                   # not whole words
                struct.pack("<5I", 0x12345678, 0, 0, 8, 0) + function_type,      # another magic
                module + struct.pack("<I", 17),                                  # a word count of zero
                module + struct.pack("<2I", (9 << 16) | 17, 1),                  # a count past the end
                module + capability):                                            # nothing past the head
        assert pack_salt.salted_spirv(bad, 7) is None
    # A valid QShader whose SPIR-V variant is not SPIR-V: handed back as it came.
    shader = QShader()
    shader.setStage(QShader.Stage.FragmentStage)
    shader.setShader(QShaderKey(QShader.Source.SpirvShader, QShaderVersion(100)), QShaderCode(QByteArray(b"garbage!")))
    pack = bytes(shader.serialized().data())
    assert pack_salt.salted_pack(pack, 7) == (pack, 0)
    for not_a_pack in (b"", b"not a pack at all"):
        assert pack_salt.salted_pack(not_a_pack, 7) == (not_a_pack, 0)


def test_the_salter_salts_once_a_run_and_counts_what_it_could_not():
    salter = pack_salt.PackSalter(SALTS[0])
    assert salter.presalt([NEON]) == len(list(NEON.rglob("*.qsb")))
    original = PACKS[0].read_bytes()
    first = salter.argument("composite_mode_program", [original, b"", PACKS[1].read_bytes()])
    again = salter.argument("composite_mode_program", [PACKS[0].read_bytes()])
    assert first[0] == again[0] != original and first[1] == b"" and first[2] != PACKS[1].read_bytes()
    assert salter.argument("composite_spectrum_program", None) is None
    assert salter.argument("composite_mode_program", [b"runtime bytes"]) == [b"runtime bytes"]
    record = salter.record()
    assert record["salt"] == SALTS[0] and record["lazy_packs"] == 1 and record["salted_deliveries"] == 3
    assert record["kept"] == {"empty": 1, "compiled_in": 1, "not_saltable": 1}
    assert record["delivered"][PACKS[0].relative_to(ROOT).as_posix()] == 2


class _FakeModule:
    """The native module's shape: records what each call got."""

    def __init__(self):
        self.got = {}
        self.version = "fake"

    def __getattr__(self, name):
        if name.startswith("composite_") or name.startswith("mode_"):
            return lambda *args: self.got.setdefault(name, args)
        raise AttributeError(name)


def test_the_module_wrapper_salts_only_the_pipeline_calls_and_install_wraps_the_loader(monkeypatch):
    from rendering.native import loader

    pack = PACKS[0].read_bytes()
    fake = _FakeModule()
    monkeypatch.setattr(loader, "checked", lambda module, *_a, **_k: loader.NativeCore(module, {"abi": 0}))
    salter, uninstall = pack_salt.install(SALTS[1], presalt=False)
    try:
        core = loader.checked(fake, "6.x")
        assert isinstance(core.module, pack_salt.SaltingModule) and core.module.version == "fake"
        core.module.composite_mode_program(1, "{}", [pack], "{}")
        core.module.composite_mode_field(1, "{}", (pack,), [b"block"])
        core.module.composite_spectrum_program(1, pack)
        core.module.mode_program_layout("{}", [pack])                    # reflection only: the shipped bytes
        handle, declared, (salted,), settings = fake.got["composite_mode_program"]
        assert (handle, declared, settings) == (1, "{}", "{}") and salted != pack
        assert _spirv(salted)[0] != _spirv(pack)[0]
        assert fake.got["composite_mode_field"][2] == (salted,) and fake.got["composite_mode_field"][3] == [b"block"]
        assert fake.got["composite_spectrum_program"][1] == salted
        assert fake.got["mode_program_layout"][1] == [pack]
        assert salter.record()["calls"] == {"composite_mode_field": 1, "composite_mode_program": 1,
                                            "composite_spectrum_program": 1}
    finally:
        uninstall()
    assert not isinstance(loader.checked(fake, "6.x").module, pack_salt.SaltingModule)


def test_d1_run_draws_one_salt_in_the_parent_and_forwards_it(tmp_path):
    args = d1_run.parse_args(["--display", "1", "--salt-packs"])
    assert isinstance(args.salt_packs, int) and 0 < args.salt_packs <= 0xFFFFFFFF and not args.salt_floats
    assert d1_run.parse_args(["--display", "1"]).salt_packs is None
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        command = d1_run.runner_command(d1_run.parse_args(["--display", "1", "--salt-packs=0x1234", "--salt-floats"]),
                                        artifact_paths.scratch_root("d1_run") / "run" / "out")
        forwarded = d1_run.parse_args(command[2:])
    assert forwarded.salt_packs == 0x1234 and forwarded.salt_floats
    for argv in (["--salt-floats"], ["--salt-packs=0"], ["--salt-packs=0x100000000"], ["--salt-packs=pepper"]):
        with pytest.raises(SystemExit):
            d1_run.parse_args(["--display", "1", *argv])
