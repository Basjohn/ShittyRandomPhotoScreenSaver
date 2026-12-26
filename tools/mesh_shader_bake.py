"""Compile mesh and task shaders to SPIR-V (N6.7, Docs/Tasks/Design/N6_7_Mesh.md): ``qsb`` knows neither stage.

A mode's mesh stages are ``*.mesh`` and ``*.task`` files beside its other shaders; each bakes to ``<file>.spv``, and
``mesh_shaders.json`` in that folder keeps what each was baked from (the composed source's hash and the pack's own), so
a machine without the compiler can still tell a stale pack. The compiler is shaderc's shared library, from
``--shaderc``, a Vulkan SDK or a Blender install (which ships it); nothing is downloaded.

A fragment shader that takes one value for each triangle writes ``PER_TRIANGLE`` before that input
(``layout(location = 2) PER_TRIANGLE flat in vec4 vStone;``). ``qsb`` cannot say it, so its pack is baked without the
word and then given shaderc's SPIR-V with it (``tools/regen_qrc.py`` does both, for a harness's texts too). The
product's are files here, beside the mesh stage: only this list tells a stale pack where there is no compiler.

Usage (repository venv):
  python tools/mesh_shader_bake.py --write [--shaderc PATH]
  python tools/mesh_shader_bake.py --check        (exit 1 when a pack is not its source's)
"""
from __future__ import annotations

import argparse
import ctypes
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SUFFIXES = (".mesh", ".task")
MANIFEST = "mesh_shaders.json"
#: What a fragment shader writes before an input that holds one value for each triangle.
PER_TRIANGLE = "PER_TRIANGLE"
#: shaderc's shader kinds, Vulkan 1.2 and SPIR-V 1.4 (what VK_EXT_mesh_shader needs, and what the core's device has).
_KINDS = {".frag": 1, ".task": 26, ".mesh": 27}
_VULKAN_1_2, _SPIRV_1_4 = (1 << 22) | (2 << 12), 0x010400


class MeshShaderError(RuntimeError):
    """A source that does not compile, or no compiler to compile it with."""


def find_shaderc() -> Path | None:
    """The compiler on this machine: a Vulkan SDK's, else the newest Blender's."""
    name = "shaderc_shared.dll" if os.name == "nt" else "libshaderc_shared.so"
    found = [path for sdk in (os.environ.get("VULKAN_SDK"),) if sdk
             for path in (Path(sdk) / "Bin" / name, Path(sdk) / "lib" / name)]
    programs = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
    if programs.is_dir():
        found += sorted(programs.glob(f"*/blender.shared/{name}"), reverse=True)
    return next((path for path in found if path.is_file()), None)


@functools.lru_cache(maxsize=2)
def _library(path: Path | None):
    path = path or find_shaderc()
    if path is None:
        raise MeshShaderError("no shaderc here: name one with --shaderc (a Vulkan SDK or a Blender install has it)")
    dll, pointer = ctypes.CDLL(str(path)), ctypes.c_void_p
    for name, result, arguments in (
            ("compiler_initialize", pointer, []),
            ("compile_options_initialize", pointer, []),
            ("compile_options_set_target_env", None, [pointer, ctypes.c_int, ctypes.c_uint32]),
            ("compile_options_set_target_spirv", None, [pointer, ctypes.c_int]),
            ("compile_options_set_optimization_level", None, [pointer, ctypes.c_int]),
            ("compile_into_spv", pointer, [pointer, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_char_p,
                                           ctypes.c_char_p, pointer]),
            ("result_get_compilation_status", ctypes.c_int, [pointer]),
            ("result_get_error_message", ctypes.c_char_p, [pointer]),
            ("result_get_length", ctypes.c_size_t, [pointer]),
            ("result_get_bytes", pointer, [pointer]),
            ("result_release", None, [pointer])):
        function = getattr(dll, f"shaderc_{name}")
        function.restype, function.argtypes = result, arguments
    options = dll.shaderc_compile_options_initialize()
    dll.shaderc_compile_options_set_target_env(options, 0, _VULKAN_1_2)
    dll.shaderc_compile_options_set_target_spirv(options, _SPIRV_1_4)
    dll.shaderc_compile_options_set_optimization_level(options, 2)              # performance
    return dll, dll.shaderc_compiler_initialize(), options


def compile_stage(text: str, name: str, *, shaderc: Path | None = None) -> bytes:
    """``text`` as SPIR-V; its stage is ``name``'s suffix (``.mesh``, ``.task`` or ``.frag``)."""
    dll, compiler, options = _library(shaderc)
    source = text.encode("utf-8")
    result = dll.shaderc_compile_into_spv(compiler, source, len(source), _KINDS[Path(name).suffix], name.encode(),
                                          b"main", options)
    try:
        if dll.shaderc_result_get_compilation_status(result) != 0:
            raise MeshShaderError(dll.shaderc_result_get_error_message(result).decode("utf-8", "replace"))
        return ctypes.string_at(dll.shaderc_result_get_bytes(result), dll.shaderc_result_get_length(result))
    finally:
        dll.shaderc_result_release(result)


def composed(source: Path) -> str:
    """The text a source compiles as (its ``#include`` lines and conventions marker expanded)."""
    from widgets.spotify_visualizer.shaders import compose_shader_source

    return compose_shader_source(source)


def per_triangle(text: str) -> bool:
    """Whether a fragment shader takes one value for each triangle."""
    return re.search(rf"\b{PER_TRIANGLE}\b", text) is not None


def fragment_texts(text: str) -> tuple[str, str]:
    """Such a fragment shader as ``qsb`` bakes it, and as shaderc compiles it."""
    def beginning(lines: str) -> str:
        made, found = re.subn(r"^#version[^\n]*", lines, text, count=1, flags=re.MULTILINE)
        if not found:
            raise MeshShaderError("a fragment shader with a value for each triangle names its #version")
        return made

    version = re.search(r"^#version[^\n]*", text, re.MULTILINE)
    return (beginning(f"{version.group(0) if version else ''}\n#define {PER_TRIANGLE}"),
            beginning(f"#version 460\n#extension GL_EXT_mesh_shader : require\n#define {PER_TRIANGLE} perprimitiveEXT"))


def owns(path: Path) -> bool:
    """Whether a shader file's pack is this tool's (a fragment's inputs may lie in a file it includes)."""
    return path.suffix in SUFFIXES or (path.suffix == ".frag" and per_triangle(composed(path)))


def pack_of(source: Path) -> Path:
    return source.with_name(source.name + (".spv" if source.suffix in SUFFIXES else ".qsb"))


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sources(folder: Path) -> list[Path]:
    return sorted(path for path in folder.iterdir() if owns(path))


def statuses(folder: Path) -> list[tuple[str, str]]:
    """(pack, why it is stale; "" when it is its source's) of every source in ``folder``. Needs no compiler."""
    path = folder / MANIFEST
    held = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    found = []
    for source in sources(folder):
        pack = pack_of(source)
        entry = held.get(source.name, {})
        why = ("the pack is missing" if not pack.is_file()
               else "its source changed" if entry.get("source") != _hash(composed(source).encode("utf-8"))
               else "the pack is not the one baked" if entry.get("pack") != _hash(pack.read_bytes()) else "")
        found.append((pack.name, why))
    return found


def bake(folder: Path, *, shaderc: Path | None = None) -> list[str]:
    """Every stale pack of ``folder`` baked; the packs written."""
    from tools import regen_qrc

    stale = {name for name, why in statuses(folder) if why}
    entries = {}
    for source in sources(folder):
        text, pack = composed(source), pack_of(source)
        if pack.name in stale and source.suffix in SUFFIXES:
            pack.write_bytes(compile_stage(text, source.name, shaderc=shaderc))
        elif pack.name in stale:
            try:
                regen_qrc._bake_quick_shader(regen_qrc.quick_shader_baker(sys.executable), source, pack,
                                             regen_qrc.source_targets(source), subprocess.run, shaderc=shaderc)
            except regen_qrc.QrcRegenerationError as exc:
                raise MeshShaderError(str(exc)) from exc
        entries[source.name] = {"source": _hash(text.encode("utf-8")), "pack": _hash(pack.read_bytes())}
    if entries:
        (folder / MANIFEST).write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8", newline="\n")
    return sorted(stale)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="report the packs that are not their sources'")
    action.add_argument("--write", action="store_true", help="bake every stale pack")
    parser.add_argument("--shaderc", type=Path, help="shaderc's shared library")
    args = parser.parse_args(argv)
    from tools.regen_qrc import mode_shader_dir

    folder = mode_shader_dir()
    if args.write:
        try:
            print("baked:", ", ".join(bake(folder, shaderc=args.shaderc)) or "nothing was stale")
        except MeshShaderError as exc:
            print(f"mesh shader bake failed: {exc}", file=sys.stderr)
            return 1
        return 0
    stale = [f"{name}: {why}" for name, why in statuses(folder) if why]
    print("\n".join(stale) or "every one of these packs is its source's")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
