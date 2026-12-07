"""Harness only: every shader pack Python hands the native core salted, so the run's native pipelines are cold.

``Current_Plan.md`` step 6, "First pipeline creates off the render thread", rung 3: a cold switch on Display 1 needs
every native mode's packs NEW to every cache (the driver's, Qt's pipeline cache, the core's blob). ``tools/d1_run.py
--salt-packs`` installs this module in the saver process it starts, before the app runs; the product is unchanged.

**The salt** mirrors ``native/core/src/pipeline_prime.cpp`` ``saltedSpirv`` (rung 1's probe, which proved the driver
keys the whole module): in every SPIR-V variant of a pack, the generator word (word 2) becomes the salt and an
``OpSourceExtension "srpss-prime-salt-<salt>"`` goes in before the first instruction past the module's head
(capabilities, extensions, imports, memory model, entry points, execution modes, and the debug section's strings and
sources). Neither changes what the shader computes. Rung 1 also flipped the low mantissa bit of every 32-bit float
constant; that changes the drawn image, so here it is opt-in only (``floats=True``, ``--salt-floats``): for a run whose
records show the generator word and the extension alone did not make the pipelines cold on some driver. One salt per
run, recorded in the run's evidence (``plan.json`` and ``pack_salt.json``); a pack seen twice in a run gets the same
salted bytes, so a warm switch (a pack this run already created) stays warm. A SPIR-V module that does not read as
SPIR-V is left as it is, and a pack none of whose modules could be salted is handed over unchanged (counted).

**The choke point** is the native module object itself: ``rendering.native.loader`` is the only importer of
``_srpss_native_core`` and every Python caller reaches it as ``NativeCore.module`` (``loader.checked`` builds the
``NativeCore``). :func:`install` wraps ``loader.checked`` so the core it returns carries a :class:`SaltingModule`, which
salts the pack arguments of the calls that create pipelines (``SALTED_CALLS``): ``composite_mode_program`` (every
generic mode's passes, geometry and sorted packs, compute entries: every native Visualizer mode, the native
transitions and background layer), ``composite_mode_field`` (the field recipes' compute packs) and
``composite_spectrum_program`` (Spectrum's fragment pack). Whatever builds the pack (``rendering/native/*_shaders.py``
``pack()``, ``program_values``, ``native_route``, ``native_background``) it reaches the core through one of these.
GPU-free reflection calls (``mode_program_layout``, ``mode_blocks``, ``program_block_pack``, ``field_recipe_check``,
``spectrum_block``) keep the shipped bytes: salting leaves the reflection as it is (the tests prove it).

**What it cannot salt**, said plainly: the core's own built-in shaders, embedded in the C++ (a stage step's shaders,
whose pack is empty in the program; Spectrum's compiled-in copy when its pack is None; the composite's texture-node
material; the backdrop pyramid; the probe and load passes); Qt Quick's own ShaderEffect packs loaded by QML
(``rendering/quick/qml/shaders/*.qsb`` used as ``fragmentShader:``); and the OpenGL path (its programs come from the
packs' GLSL variants and its own program binary cache; only SPIR-V is salted, so OpenGL and the GLSL/HLSL/MSL
variants are untouched).

**Cost on the measured path**: salting deserializes and re-serializes a pack. So that the switch being measured pays a
dictionary lookup and not that, :func:`install` salts every ``.qsb`` under ``PRESALT_ROOTS`` before the app starts
(timed in the record); a pack that is not one of those files is salted when it first arrives (counted as ``lazy``).
"""
from __future__ import annotations

import dataclasses
import json
import secrets
import struct
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterable

ROOT = Path(__file__).resolve().parents[1]
#: The folders whose ``.qsb`` files are salted before the app starts.
PRESALT_ROOTS = (ROOT / "widgets" / "spotify_visualizer" / "shaders", ROOT / "rendering" / "quick" / "qml" / "shaders")
#: The native module's calls that create pipelines, by name -> the index of the positional argument holding the
#: pack(s) (one pack, a list of packs, or None for the compiled-in copy). ``native/core/src/module.cpp``'s table.
SALTED_CALLS = {"composite_mode_program": 2, "composite_mode_field": 2, "composite_spectrum_program": 1}
RECORD_NAME = "pack_salt.json"
SALT_TEXT_PREFIX = "srpss-prime-salt-"
NOT_SALTED = ("the core's built-in shaders embedded in the C++ (stage steps, Spectrum's compiled-in copy, the "
              "texture-node material, the backdrop pyramid, the probe and load passes)",
              "Qt Quick's own ShaderEffect packs loaded by QML",
              "OpenGL (only SPIR-V variants are salted)")

# SPIR-V opcodes the salt reads (the specification's numbers; pipeline_prime.cpp's list).
_OP_SOURCE_CONTINUED = 2
_OP_SOURCE = 3
_OP_SOURCE_EXTENSION = 4
_OP_STRING = 7
_OP_EXTENSION = 10
_OP_EXT_INST_IMPORT = 11
_OP_MEMORY_MODEL = 14
_OP_ENTRY_POINT = 15
_OP_EXECUTION_MODE = 16
_OP_CAPABILITY = 17
_OP_TYPE_FLOAT = 22
_OP_CONSTANT = 43
_OP_EXECUTION_MODE_ID = 331
_HEAD_OPS = frozenset((_OP_CAPABILITY, _OP_EXTENSION, _OP_EXT_INST_IMPORT, _OP_MEMORY_MODEL, _OP_ENTRY_POINT,
                       _OP_EXECUTION_MODE, _OP_EXECUTION_MODE_ID, _OP_STRING, _OP_SOURCE_EXTENSION, _OP_SOURCE,
                       _OP_SOURCE_CONTINUED))
SPIRV_MAGIC = 0x07230203


def new_salt() -> int:
    """A random salt for one run: a nonzero 32-bit word."""
    return secrets.randbelow(0xFFFFFFFF) + 1


def parse_salt(text: str) -> int:
    """``random`` or a salt in 1..0xFFFFFFFF (decimal or 0x hex), as ``--salt-packs`` takes it."""
    if str(text).strip().lower() == "random":
        return new_salt()
    value = int(str(text), 0)
    if not 0 < value <= 0xFFFFFFFF:
        raise ValueError(f"a salt is a nonzero 32-bit word, not {text}")
    return value


def salted_spirv(spirv: bytes, salt: int, *, floats: bool = False) -> bytes | None:
    """One SPIR-V module salted (``pipeline_prime.cpp`` ``saltedSpirv``): the generator word replaced by ``salt``, an
    ``OpSourceExtension "srpss-prime-salt-<salt>"`` inserted before the first instruction past the head and (only with
    ``floats``) the low mantissa bit of every 32-bit float constant flipped (the next bit for an even salt). None when
    the bytes do not read as SPIR-V (too short, not whole words, another magic, a word count of zero or one that runs
    past the end, no instruction past the head)."""
    data = bytes(spirv)
    if len(data) < 20 or len(data) % 4:
        return None
    words = list(struct.unpack(f"<{len(data) // 4}I", data))
    if words[0] != SPIRV_MAGIC:
        return None
    words[2] = int(salt) & 0xFFFFFFFF
    float_types: set[int] = set()
    insert_at = 0
    at = 5
    while at < len(words):
        count = words[at] >> 16
        op = words[at] & 0xFFFF
        if count == 0 or at + count > len(words):
            return None
        if op == _OP_TYPE_FLOAT and count >= 3 and words[at + 2] == 32:
            float_types.add(words[at + 1])
        if floats and op == _OP_CONSTANT and count == 4 and words[at + 1] in float_types:
            words[at + 3] ^= 1 if salt & 1 else 2
        if op not in _HEAD_OPS and insert_at == 0:
            insert_at = at
        at += count
    if insert_at == 0:
        return None
    text = f"{SALT_TEXT_PREFIX}{int(salt) & 0xFFFFFFFF}".encode("ascii") + b"\0"
    text += b"\0" * (-len(text) % 4)
    extension = [((1 + len(text) // 4) << 16) | _OP_SOURCE_EXTENSION, *struct.unpack(f"<{len(text) // 4}I", text)]
    out = words[:insert_at] + extension + words[insert_at:]
    return struct.pack(f"<{len(out)}I", *out)


def salted_pack(pack: bytes, salt: int, *, floats: bool = False) -> tuple[bytes, int]:
    """A pack (a serialized ``QShader``, ``.qsb`` bytes) with every SPIR-V variant salted, and how many were. The
    pack's own bytes back (and 0) when it is not a valid ``QShader`` or none of its SPIR-V variants could be salted;
    the reflection, the other variants and the binding maps are kept as they are."""
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    data = bytes(pack)
    if not data:
        return data, 0
    shader = QShader.fromSerialized(QByteArray(data))
    if not shader.isValid():
        return data, 0
    modules = 0
    for key in shader.availableShaders():
        if key.source() != QShader.Source.SpirvShader:
            continue
        code = shader.shader(key)
        salted = salted_spirv(bytes(code.shader().data()), salt, floats=floats)
        if salted is None:
            continue
        code.setShader(QByteArray(salted))
        shader.setShader(key, code)
        modules += 1
    if not modules:
        return data, 0
    return bytes(shader.serialized().data()), modules


class PackSalter:
    """One run's salt and its cache: original pack bytes -> salted bytes (the same for every arrival), with the counts
    the record keeps."""

    def __init__(self, salt: int, *, floats: bool = False) -> None:
        self.salt = int(salt)
        self.floats = bool(floats)
        self._lock = threading.Lock()
        self._salted: dict[bytes, bytes] = {}
        self._names: dict[bytes, str] = {}
        self.presalted = 0
        self.presalt_ms = 0.0
        self.spirv_modules = 0
        self.lazy = 0
        self.calls: dict[str, int] = {}
        self.delivered: dict[str, int] = {}
        self.kept = {"empty": 0, "compiled_in": 0, "not_saltable": 0}
        self.salted_deliveries = 0

    def presalt(self, roots: Iterable[Path] = PRESALT_ROOTS) -> int:
        """Every ``.qsb`` under ``roots`` salted now (before the app), so an arrival is a lookup."""
        started = time.perf_counter()
        for root in roots:
            root = Path(root)
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*.qsb")):
                data = path.read_bytes()
                salted, modules = salted_pack(data, self.salt, floats=self.floats)
                try:
                    name = path.relative_to(ROOT).as_posix()
                except ValueError:
                    name = path.as_posix()
                with self._lock:
                    self._salted[data] = salted
                    self._names[data] = name
                    self.presalted += 1
                    self.spirv_modules += modules
        self.presalt_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return self.presalted

    def pack(self, pack: Any) -> Any:
        """One pack argument as the core gets it: salted bytes, or the argument unchanged (None, empty, not saltable)."""
        if pack is None:
            with self._lock:
                self.kept["compiled_in"] += 1
            return None
        data = bytes(pack)
        if not data:
            with self._lock:
                self.kept["empty"] += 1
            return pack
        with self._lock:
            salted = self._salted.get(data)
        if salted is None:
            salted, modules = salted_pack(data, self.salt, floats=self.floats)
            with self._lock:
                salted = self._salted.setdefault(data, salted)
                self.lazy += 1
                self.spirv_modules += modules
        with self._lock:
            name = self._names.get(data, f"<runtime pack, {len(data)} bytes>")
            self.delivered[name] = self.delivered.get(name, 0) + 1
            if salted == data:
                self.kept["not_saltable"] += 1
                return pack
            self.salted_deliveries += 1
        return salted

    def argument(self, call: str, value: Any) -> Any:
        """A call's pack argument: one pack, a list or tuple of packs, or None."""
        with self._lock:
            self.calls[call] = self.calls.get(call, 0) + 1
        if isinstance(value, (list, tuple)):
            return type(value)(self.pack(item) for item in value)
        return self.pack(value)

    def record(self) -> dict:
        with self._lock:
            return {"salt": self.salt, "salt_text": f"{SALT_TEXT_PREFIX}{self.salt}", "floats": self.floats,
                    "method": "pipeline_prime.cpp saltedSpirv: generator word, OpSourceExtension"
                              + (", float constants' low mantissa bit" if self.floats else ""),
                    "presalted_packs": self.presalted, "presalt_ms": self.presalt_ms,
                    "spirv_modules_salted": self.spirv_modules, "lazy_packs": self.lazy,
                    "calls": dict(sorted(self.calls.items())), "salted_deliveries": self.salted_deliveries,
                    "kept": dict(self.kept), "delivered": dict(sorted(self.delivered.items())),
                    "not_salted": list(NOT_SALTED)}

    def write(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.record(), indent=1), encoding="utf-8")


class SaltingModule:
    """The native module with the pack arguments of ``SALTED_CALLS`` salted; every other attribute is the module's."""

    def __init__(self, module: Any, salter: PackSalter) -> None:
        self._module = module
        self._salter = salter

    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self._module, name)
        index = SALTED_CALLS.get(name)
        if index is None or not callable(attribute):
            return attribute
        salter = self._salter

        def call(*args, **kwargs):
            if len(args) > index:
                args = (*args[:index], salter.argument(name, args[index]), *args[index + 1:])
            return attribute(*args, **kwargs)

        call.__name__ = name
        self.__dict__[name] = call
        return call

    def __repr__(self) -> str:
        return f"<SaltingModule salt={self._salter.salt} over {self._module!r}>"


def install(salt: int, *, floats: bool = False, record_path: Path | None = None, presalt: bool = True,
            roots: Iterable[Path] = PRESALT_ROOTS) -> tuple[PackSalter, Callable[[], None]]:
    """Salt every pack this process hands the native core from now on: ``rendering.native.loader.checked`` returns a
    core whose module is a :class:`SaltingModule`. Call it before the core is loaded. Returns the salter and the undo.
    ``record_path``: the record written now (the salt, the presalt) and again by whoever calls ``salter.write``."""
    from rendering.native import loader

    salter = PackSalter(salt, floats=floats)
    if presalt:
        salter.presalt(roots)
    original = loader.checked

    def checked(*args, **kwargs):
        core = original(*args, **kwargs)
        if isinstance(core.module, SaltingModule):
            return core
        return dataclasses.replace(core, module=SaltingModule(core.module, salter))

    loader.checked = checked
    if record_path is not None:
        salter.write(record_path)

    def uninstall() -> None:
        if loader.checked is checked:
            loader.checked = original

    return salter, uninstall
