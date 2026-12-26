"""Which pack holds the shader a recipe names: ``shader_index.json``, written where the packs are baked
(``tools/regen_qrc.py --shaders``), so nobody opens some 550 packs to find ten.

A recipe names a shader by the BLAKE2b-256 of the SPIR-V the driver gets (``Pipelines.code_name``). The core's own shaders
are in no pack and not in here: the core finds them itself (``Pipelines.core_shader_names``).
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
#: Beside the packs, so every build that ships them ships it.
INDEX_PATH = ROOT / "rendering" / "quick" / "qml" / "shaders" / "shader_index.json"
#: Where packs lie. Qt Quick's own (``rendering/quick/qml/shaders`` itself) are among them and do no harm.
PACK_FOLDERS = ("rendering/quick/qml/shaders", "widgets/spotify_visualizer/shaders")
PACK_SUFFIXES = (".qsb", ".spv")
_SPIRV_MAGIC = b"\x03\x02\x23\x07"


def code_name(pack: bytes) -> str:
    """What recipes call the shader in ``pack`` (a ``.qsb`` or a stage's bare SPIR-V), as the core reads it
    (``pipeline_recipe.cpp``); "" for bytes without one."""
    code = pack if pack[:4] == _SPIRV_MAGIC else _qsb_spirv(pack)
    return hashlib.blake2b(code, digest_size=32).hexdigest() if code else ""


def _qsb_spirv(pack: bytes) -> bytes:
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QShader

    shader = QShader.fromSerialized(QByteArray(pack))
    for key in shader.availableShaders():
        if key.source() == QShader.Source.SpirvShader and key.sourceVariant() == QShader.Variant.StandardShader:
            return bytes(shader.shader(key).shader().data())
    return b""


def packs(root: Path = ROOT) -> list[Path]:
    return sorted(path for folder in PACK_FOLDERS for path in (root / folder).rglob("*")
                  if path.suffix in PACK_SUFFIXES)


def build(root: Path = ROOT) -> dict[str, str]:
    """Code name -> the pack that holds it, from the repository's root. Packs of the same code: the first by name."""
    index: dict[str, str] = {}
    for path in packs(root):
        name = code_name(path.read_bytes())
        if name:
            index.setdefault(name, path.relative_to(root).as_posix())
    return dict(sorted(index.items(), key=lambda item: item[1]))


def text(index: Mapping[str, str]) -> str:
    return json.dumps(dict(index), indent=0) + "\n"


class ShaderIndex:
    """The index as it ships. ``core_shaders``: the names the core holds itself."""

    def __init__(self, packs: Mapping[str, str], core_shaders: Iterable[str] = (), root: Path = ROOT) -> None:
        self._packs = dict(packs)
        self._core = frozenset(core_shaders)
        self._root = root

    @classmethod
    def shipped(cls, core_shaders: Iterable[str] = ()) -> ShaderIndex:
        return cls(json.loads(INDEX_PATH.read_text(encoding="utf-8")), core_shaders)

    def holds(self, shaders: Iterable[str]) -> bool:
        """Whether every one of them exists in this build. If not, what drew with it is gone, and its entry with it."""
        return all(name in self._packs or name in self._core for name in shaders)

    def path(self, shader: str) -> str:
        """The pack's path from the root; "" for a shader of the core's own, or none."""
        return self._packs.get(shader, "")

    def read(self, shaders: Iterable[str]) -> list[bytes]:
        """The packs that hold them; the core's own are in none."""
        paths = dict.fromkeys(self._packs[name] for name in shaders if name in self._packs)
        return [(self._root / path).read_bytes() for path in paths]
