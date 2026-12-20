"""Generate AMD FSR 3.1's shader permutation headers for the Linux FFX library (Linux_Plan, "Upscaler parity: FSR on
Linux"; Docs/Guides/Upscalers_DLSS_FSR.md).

AMD FidelityFX SDK v2.4.0 ships the FSR 3.1 upscaler and its Vulkan backend as source, but not the 40 headers
``ffx_fsr3upscaler_shaderblobs.cpp`` includes (ten passes, each plain, ``wave64``, ``16bit`` and ``wave64_16bit``), nor
the shader compiler that makes them. This tool makes them from the SDK's own HLSL with Microsoft's official DXC
(``-spirv``), pinned by sha256:

1. the v2.4.0 sources come through ``tools/native_sdk_fetch.py``'s Linux FSR pins (fetched or verified in place);
2. DXC (the host's release: the Linux tarball on the CI runner and in WSL, the Windows zip locally) is fetched into
   ``<prefix>/tools/dxc`` and checked against its pin;
3. every pass is compiled at all 64 values of its six FFX_FSR3UPSCALER_OPTION_* switches in each variant, with the
   base defines of AMD's own compile list (FidelityFX SDK v1.1.4, ``CMakeCompileFSR3UpscalerShaders.txt``);
4. identical SPIR-V is kept once (the IndirectionTable points every permutation at its entry), and each entry's
   resources are read from its SPIR-V (``reflect``): names, descriptor set, binding, array size and kind;
5. the headers go to ``<prefix>/upscalers/fsr/permutations`` with a stamp of the inputs; a prefix whose stamp matches
   is left as it is (the workflow's cache).

The SPIR-V follows AMD's own Vulkan blobs, read 20 Dec from the signed ``amd_fidelityfx_upscaler_vk.dll`` (its
FFXZ-compressed modules inflate with zlib): every FSR 3 module is SPIR-V 1.3 (``-fspv-target-env=vulkan1.1``) and uses
no 16-bit type; resources sit in set 0 with SRVs from binding 0, UAVs from 128, constant buffers from 256 and samplers
from 320 (the backend's SAMPLER_BINDING_SHIFT: it binds samplers as immutable at 320 + index and every other resource
at the binding its blob reflects), so the registers shift ``t`` 0, ``u`` 128, ``b`` 256, ``s`` 320. Storage-image
formats are DXC's default, as AMD's: inferred from the element type where the shader reads the image, Unknown where it
only writes it (``-fspv-use-unknown-image-format`` is refused by DXC's validator for the SPD counter's atomics, which
need R32ui). For one permutation of each pass, the resource names, kinds, bindings and storage formats were checked
equal to an AMD module's.

16-bit: AMD's ``16bit`` tables hold 32-bit SPIR-V (its 96 accumulate modules are three copies of 32 distinct ones, none
with a float16 type), so ``_16bit`` compiles as the plain variant. True 16-bit SPIR-V (``-DFFX_HALF=1
-enable-16bit-types``) compiles and passes DXC's validator, but Mesa's dozen on WSL2 refuses its accumulate pipeline
(VK_ERROR_OUT_OF_HOST_MEMORY) where the 32-bit one builds; the backend would select it wherever a device reports
``shaderFloat16``. wave64: DXC compiles ``[WaveSize(64)]`` to SPIR-V with a warning and drops it (Vulkan selects a
subgroup size at pipeline creation, VK_EXT_subgroup_size_control), so a wave64 permutation's SPIR-V is its wave32 one;
the Vulkan backend never selects wave64 anyway (it reports shader model 5.1, and FSR forces wave64 only from 6.6).

Standard library only; run it from the tool venv, e.g.

    python -I tools/ffx_shader_permutations.py --sdk-prefix "$RUNNER_TEMP/native_sdk_linux"
    python -I tools/ffx_shader_permutations.py --sdk-prefix D:/Temp/Scratch/SRPSS/scratch/ffx_sc
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, Sequence

try:
    from tools import native_sdk_fetch as sdk
except ImportError:     # run as a script with -I, which keeps its own folder off sys.path: the pin owner beside it
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import native_sdk_fetch as sdk  # noqa: E402

GENERATOR_SCHEMA = 1
STAMP_NAME = "permutations.json"
PERMUTATIONS_DIR = "fsr/permutations"          # under <prefix>/upscalers
FFX_ROOT = "fsr/Kits/FidelityFX"               # under <prefix>/upscalers


@dataclass(frozen=True)
class DxcRelease:
    """Microsoft's official DXC release asset for one host (github.com/microsoft/DirectXShaderCompiler, v1.10.2611,
    2 Dec 2026, the newest stable; sha256 as GitHub's release digests give them)."""

    url: str
    sha256: str
    size: int
    executable: str            # relative to the extracted folder


DXC_TAG = "v1.10.2611"
DXC_RELEASES = {
    "windows": DxcRelease(
        "https://github.com/microsoft/DirectXShaderCompiler/releases/download/v1.10.2611/dxc_2026_11_26.zip",
        "c3a3a2ae487b80907671eb2b141749a875fe316f50de228d1bf20eb96374f113", 32522444, "bin/x64/dxc.exe"),
    "linux": DxcRelease(
        "https://github.com/microsoft/DirectXShaderCompiler/releases/download/v1.10.2611/linux_dxc_2026_11_25.x86_x64.tar.gz",
        "71ee050836a94a9086dd8dfae37c7aa82e7bec55743f4601c3c38d6fb648f005", 13397882, "bin/dxc"),
}

#: The six switches every pass is compiled at, in PermutationKey bit order (bit i is OPTIONS[i]); the names are the
#: union's members ``ffx_fsr3upscaler_shaderblobs.cpp`` sets.
OPTIONS = (
    "FFX_FSR3UPSCALER_OPTION_REPROJECT_USE_LANCZOS_TYPE",
    "FFX_FSR3UPSCALER_OPTION_HDR_COLOR_INPUT",
    "FFX_FSR3UPSCALER_OPTION_LOW_RESOLUTION_MOTION_VECTORS",
    "FFX_FSR3UPSCALER_OPTION_JITTERED_MOTION_VECTORS",
    "FFX_FSR3UPSCALER_OPTION_INVERTED_DEPTH",
    "FFX_FSR3UPSCALER_OPTION_APPLY_SHARPENING",
)
PASSES = ("accumulate", "autogen_reactive", "debug_view", "luma_instability", "luma_pyramid", "prepare_inputs",
          "prepare_reactivity", "rcas", "shading_change", "shading_change_pyramid")
BASE_ARGS = (
    "-spirv", "-fspv-target-env=vulkan1.1", "-E", "CS", "-O3", "-HV", "2021",
    "-fvk-t-shift", "0", "0", "-fvk-u-shift", "128", "0", "-fvk-b-shift", "256", "0", "-fvk-s-shift", "320", "0",
    "-DFFX_GPU=1", "-DFFX_HLSL=1",
    "-DFFX_FSR3UPSCALER_OPTION_UPSAMPLE_SAMPLERS_USE_DATA_HALF=0",
    "-DFFX_FSR3UPSCALER_OPTION_ACCUMULATE_SAMPLERS_USE_DATA_HALF=0",
    "-DFFX_FSR3UPSCALER_OPTION_REPROJECT_SAMPLERS_USE_DATA_HALF=1",
    "-DFFX_FSR3UPSCALER_OPTION_POSTPROCESSLOCKSTATUS_SAMPLERS_USE_DATA_HALF=0",
    "-DFFX_FSR3UPSCALER_OPTION_UPSAMPLE_USE_LANCZOS_TYPE=2",
)
_WAVE32 = ("-T", "cs_6_2", "-DFFX_HLSL_SM=62")
_WAVE64 = ("-T", "cs_6_6", "-DFFX_HLSL_SM=66", "-DFFX_PREFER_WAVE64=[WaveSize(64)]")
#: Each header's compile arguments; the 16-bit tables hold 32-bit SPIR-V, as AMD's Vulkan build's do (docstring).
VARIANTS = {"": _WAVE32, "_wave64": _WAVE64, "_16bit": _WAVE32, "_wave64_16bit": _WAVE64}
ENTRY = "CS"


class PermutationError(RuntimeError):
    """The headers cannot be made honestly (a pin, a compile or a reflection failed)."""


# --- SPIR-V reflection ------------------------------------------------------------------------------------------------

SPIRV_MAGIC = 0x07230203
_OP_NAME, _OP_ENTRY_POINT, _OP_TYPE_IMAGE, _OP_TYPE_SAMPLER, _OP_TYPE_SAMPLED_IMAGE = 5, 15, 25, 26, 27
_OP_TYPE_ARRAY, _OP_TYPE_RUNTIME_ARRAY, _OP_TYPE_STRUCT, _OP_TYPE_POINTER, _OP_CONSTANT = 28, 29, 30, 32, 43
_OP_VARIABLE, _OP_DECORATE, _OP_MEMBER_DECORATE, _OP_TYPE_ACCELERATION_STRUCTURE = 59, 71, 72, 5341
_DEC_BLOCK, _DEC_BUFFER_BLOCK, _DEC_NON_WRITABLE, _DEC_BINDING, _DEC_DESCRIPTOR_SET = 2, 3, 24, 33, 34
_SC_UNIFORM_CONSTANT, _SC_UNIFORM, _SC_STORAGE_BUFFER = 0, 2, 12
_DIM_BUFFER = 5

#: FfxShaderBlob's resource kinds, in its field order (``api/internal/ffx_internal_types.h``).
KINDS = ("constantBuffer", "srvTexture", "uavTexture", "srvBuffer", "uavBuffer", "sampler", "rtAccelerationStructure")
#: The count member of each kind, as POPULATE_SHADER_BLOB_FFX reads it.
COUNT_FIELDS = {"constantBuffer": "numConstantBuffers", "srvTexture": "numSRVTextures", "uavTexture": "numUAVTextures",
                "srvBuffer": "numSRVBuffers", "uavBuffer": "numUAVBuffers", "sampler": "numSamplers",
                "rtAccelerationStructure": "numRTAccelerationStructures"}


@dataclass(frozen=True)
class Resource:
    kind: str           # one of KINDS
    name: str
    binding: int
    count: int
    space: int          # the descriptor set


@dataclass(frozen=True)
class Reflection:
    entry_points: tuple[str, ...]
    resources: tuple[Resource, ...]

    def of_kind(self, kind: str) -> tuple[Resource, ...]:
        return tuple(sorted((r for r in self.resources if r.kind == kind), key=lambda r: (r.space, r.binding, r.name)))


def _string(words: Sequence[int]) -> str:
    raw = b"".join(struct.pack("<I", word) for word in words)
    return raw.split(b"\0", 1)[0].decode("utf-8")


def reflect(spirv: bytes) -> Reflection:
    """The entry points and descriptor-bound resources of a SPIR-V module, as the FFX backend needs them."""
    if len(spirv) < 20 or len(spirv) % 4:
        raise PermutationError("not a SPIR-V module (size)")
    words = struct.unpack(f"<{len(spirv) // 4}I", spirv)
    if words[0] != SPIRV_MAGIC:
        raise PermutationError("not a SPIR-V module (magic)")
    names: dict[int, str] = {}
    decorations: dict[int, dict[int, int]] = {}
    nonwritable_members: dict[int, set[int]] = {}
    types: dict[int, tuple[int, tuple[int, ...]]] = {}
    constants: dict[int, int] = {}
    variables: list[tuple[int, int, int]] = []          # (pointer type, id, storage class)
    entry_points: list[str] = []
    index = 5
    while index < len(words):
        count, opcode = words[index] >> 16, words[index] & 0xFFFF
        if count == 0:
            raise PermutationError("malformed SPIR-V (a zero-length instruction)")
        operands = words[index + 1:index + count]
        if opcode == _OP_NAME:
            names[operands[0]] = _string(operands[1:])
        elif opcode == _OP_ENTRY_POINT:
            entry_points.append(_string(operands[2:]))
        elif opcode == _OP_DECORATE and len(operands) >= 2:
            decorations.setdefault(operands[0], {})[operands[1]] = operands[2] if len(operands) > 2 else 1
        elif opcode == _OP_MEMBER_DECORATE and len(operands) >= 3 and operands[2] == _DEC_NON_WRITABLE:
            nonwritable_members.setdefault(operands[0], set()).add(operands[1])
        elif opcode in (_OP_TYPE_IMAGE, _OP_TYPE_SAMPLER, _OP_TYPE_SAMPLED_IMAGE, _OP_TYPE_ARRAY, _OP_TYPE_RUNTIME_ARRAY,
                        _OP_TYPE_STRUCT, _OP_TYPE_ACCELERATION_STRUCTURE):
            types[operands[0]] = (opcode, tuple(operands[1:]))
        elif opcode == _OP_TYPE_POINTER:
            types[operands[0]] = (opcode, tuple(operands[1:]))
        elif opcode == _OP_CONSTANT and len(operands) >= 3:
            constants[operands[1]] = operands[2]
        elif opcode == _OP_VARIABLE:
            variables.append((operands[0], operands[1], operands[2]))
        index += count

    resources = []
    for pointer, variable, storage in variables:
        if storage not in (_SC_UNIFORM_CONSTANT, _SC_UNIFORM, _SC_STORAGE_BUFFER):
            continue
        decoration = decorations.get(variable, {})
        if _DEC_BINDING not in decoration:
            continue
        name = names.get(variable, "")
        if not name:
            raise PermutationError(f"resource %{variable} has no name (the FFX backend binds resources by name)")
        target = types.get(pointer, (0, ()))[1][1] if types.get(pointer, (0, ()))[0] == _OP_TYPE_POINTER else None
        count = 1
        while target in types and types[target][0] in (_OP_TYPE_ARRAY, _OP_TYPE_RUNTIME_ARRAY):
            opcode, operands = types[target]
            if opcode == _OP_TYPE_RUNTIME_ARRAY:
                raise PermutationError(f"{name}: an unbounded array (bindless) is not supported")
            count *= constants.get(operands[1], 0)
            target = operands[0]
        opcode, operands = types.get(target, (0, ()))
        if opcode == _OP_TYPE_SAMPLER:
            kind = "sampler"
        elif opcode == _OP_TYPE_ACCELERATION_STRUCTURE:
            kind = "rtAccelerationStructure"
        elif opcode in (_OP_TYPE_IMAGE, _OP_TYPE_SAMPLED_IMAGE):
            if opcode == _OP_TYPE_SAMPLED_IMAGE:
                opcode, operands = types[operands[0]]
            dim, sampled = operands[1], operands[5]
            if dim == _DIM_BUFFER:
                raise PermutationError(f"{name}: a typed buffer has no FFX Vulkan descriptor kind")
            kind = "srvTexture" if sampled == 1 else "uavTexture"
        elif opcode == _OP_TYPE_STRUCT:
            struct_decorations = decorations.get(target, {})
            if storage == _SC_UNIFORM and _DEC_BLOCK in struct_decorations:
                kind = "constantBuffer"
            elif storage == _SC_STORAGE_BUFFER or _DEC_BUFFER_BLOCK in struct_decorations:
                writable = set(range(len(operands))) - nonwritable_members.get(target, set())
                kind = "uavBuffer" if writable else "srvBuffer"
            else:
                raise PermutationError(f"{name}: a struct in storage class {storage} is not a known resource")
        else:
            raise PermutationError(f"{name}: resource type opcode {opcode} is not a known resource")
        resources.append(Resource(kind, name, decoration[_DEC_BINDING], count, decoration.get(_DEC_DESCRIPTOR_SET, 0)))
    return Reflection(tuple(entry_points), tuple(resources))


# --- header writing ---------------------------------------------------------------------------------------------------

def _c_bytes(data: bytes) -> str:
    lines = []
    for start in range(0, len(data), 24):
        lines.append("    " + ", ".join(f"0x{byte:02x}" for byte in data[start:start + 24]) + ",")
    return "\n".join(lines)


def render_header(name: str, options: Sequence[str], permutations: Sequence[bytes], *, entry: str = ENTRY,
                  reflections: dict[bytes, Reflection] | None = None) -> str:
    """One permutation header: ``permutations[index]`` is the SPIR-V of PermutationKey ``index`` (bit i set means
    ``options[i]`` was 1). Identical modules are one PermutationInfo entry; the IndirectionTable maps every key to
    its entry. The key union, the info struct and each blob are guarded by name or content, so the four variant
    headers of one pass (included into one translation unit) define the key and info types once and share a module
    that compiles alike in two variants."""
    if len(permutations) != 1 << len(options):
        raise PermutationError(f"{name}: {len(permutations)} permutations for {len(options)} options")
    pass_name = name
    for suffix in sorted(VARIANTS, key=len, reverse=True):
        if suffix and pass_name.endswith(suffix):
            pass_name = pass_name[: -len(suffix)]
            break
    unique: list[bytes] = []
    table = []
    for module in permutations:
        if module not in unique:
            unique.append(module)
        table.append(unique.index(module))
    out = [f"// {name}: FSR 3.1 (AMD FidelityFX SDK v2.4.0) SPIR-V permutations, generated by",
           "// tools/ffx_shader_permutations.py from the SDK's HLSL with DXC. Do not edit.", "#pragma once",
           "#include <stdint.h>", ""]
    key_guard = f"SRPSS_FFX_KEY_{pass_name.upper()}"
    out += [f"#ifndef {key_guard}", f"#define {key_guard}", f"typedef union {pass_name}_PermutationKey {{", "    struct {"]
    out += [f"        uint32_t {option} : 1;" for option in options]
    out += ["    };", "    uint32_t index;", f"}} {pass_name}_PermutationKey;", "",
            f"typedef struct {pass_name}_PermutationInfo {{", "    const uint32_t blobSize;",
            "    const uint8_t* blobData;", "    const char* entryName;"]
    out += [f"    const uint32_t {COUNT_FIELDS[kind]};" for kind in KINDS]
    for kind in KINDS:
        out += [f"    const char** {kind}Names;", f"    const uint32_t* {kind}Bindings;",
                f"    const uint32_t* {kind}Counts;", f"    const uint32_t* {kind}Spaces;"]
    out += [f"}} {pass_name}_PermutationInfo;", f"#endif // {key_guard}", ""]

    infos = []
    for module in unique:
        digest = hashlib.sha256(module).hexdigest()[:16]
        symbol = f"g_{pass_name}_{digest}"
        reflection = (reflections or {}).get(module) or reflect(module)
        if entry not in reflection.entry_points:
            raise PermutationError(f"{name}: a module has no entry point {entry!r} ({reflection.entry_points})")
        guard = f"SRPSS_FFX_BLOB_{pass_name.upper()}_{digest.upper()}"
        out += [f"#ifndef {guard}", f"#define {guard}",
                f"alignas(4) static const uint8_t {symbol}_data[] = {{", _c_bytes(module), "};"]
        fields = [f"{len(module)}", f"{symbol}_data", f'"{entry}"']
        refs = []
        for kind in KINDS:
            resources = reflection.of_kind(kind)
            fields.append(str(len(resources)))
            if not resources:
                refs += ["nullptr"] * 4
                continue
            names = ", ".join(f'"{r.name}"' for r in resources)
            out.append(f"static const char* {symbol}_{kind}_names[] = {{ {names} }};")
            for column, values in (("bindings", [r.binding for r in resources]), ("counts", [r.count for r in resources]),
                                   ("spaces", [r.space for r in resources])):
                out.append(f"static const uint32_t {symbol}_{kind}_{column}[] = {{ {', '.join(map(str, values))} }};")
            refs += [f"{symbol}_{kind}_{column}" for column in ("names", "bindings", "counts", "spaces")]
        out += [f"#endif // {guard}", ""]
        infos.append("    { " + ", ".join(fields + refs) + " },")
    out.append(f"static const int32_t g_{name}_IndirectionTable[] = {{")
    out += ["    " + ", ".join(str(entry_index) for entry_index in table[start:start + 16]) + ","
            for start in range(0, len(table), 16)]
    out += ["};", "", f"static const {pass_name}_PermutationInfo g_{name}_PermutationInfo[] = {{", *infos, "};", ""]
    return "\n".join(out)


# --- compiling --------------------------------------------------------------------------------------------------------

def host_platform() -> str:
    return "windows" if os.name == "nt" else "linux"


def option_defines(index: int, options: Sequence[str] = OPTIONS) -> list[str]:
    return [f"-D{option}={(index >> bit) & 1}" for bit, option in enumerate(options)]


def compile_command(dxc: Path, ffx: Path, pass_name: str, variant: str, index: int, output: Path) -> list[str]:
    gpu = ffx / "upscalers" / "fsr3" / "include" / "gpu"
    source = ffx / "upscalers" / "fsr3" / "internal" / "shaders" / f"ffx_fsr3upscaler_{pass_name}_pass.hlsl"
    return [str(dxc), *BASE_ARGS, *VARIANTS[variant], *option_defines(index), "-I", str(gpu),
            "-I", str(gpu / "fsr3upscaler"), "-Fo", str(output), str(source)]


def fingerprint(dxc: DxcRelease, sources: Iterable[sdk.UpscalerFile]) -> str:
    payload = {"schema": GENERATOR_SCHEMA, "dxc": dxc.sha256, "base": BASE_ARGS, "variants": VARIANTS,
               "options": OPTIONS, "passes": PASSES, "entry": ENTRY,
               "sources": sorted((item.destination, item.sha256) for item in sources)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def header_names() -> list[str]:
    return [f"ffx_fsr3upscaler_{pass_name}_pass{variant}" for variant in VARIANTS for pass_name in PASSES]


def _extract(archive: Path, destination: Path) -> None:
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            unsafe = [name for name in bundle.namelist() if not sdk._safe_member(name)]
            if unsafe:
                raise PermutationError(f"{archive.name} names paths outside its folder: {unsafe[:3]}")
            bundle.extractall(destination)
        return
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(destination, filter="data")


def fetch_dxc(tools: Path, release: DxcRelease, *, transport: sdk.Transport | None = None,
              log: sdk.Log = print) -> Path:
    """The pinned DXC for this host, extracted under ``tools/dxc/<tag>``; an extraction whose stamp names the pin is
    kept. Fail closed: the archive is checked before anything is extracted."""
    folder = tools / "dxc" / DXC_TAG
    executable = folder / PurePosixPath(release.executable)
    stamp = folder / ".sha256"
    if executable.is_file() and stamp.is_file() and stamp.read_text(encoding="ascii").strip() == release.sha256:
        return executable
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    archive = folder.parent / PurePosixPath(release.url).name
    log(f"[FFX-SC] DXC {DXC_TAG}: {release.url}")
    sdk._download(transport or sdk.urllib_transport, release.url, archive, log)
    size, actual = archive.stat().st_size, sdk.sha256_of(archive)
    if size != release.size or actual != release.sha256:
        archive.unlink(missing_ok=True)
        raise PermutationError(f"DXC {DXC_TAG}: {size} bytes, sha256 {actual}; pinned {release.size}, {release.sha256}")
    _extract(archive, folder)
    archive.unlink()
    if not executable.is_file():
        raise PermutationError(f"DXC {DXC_TAG} holds no {release.executable}")
    executable.chmod(executable.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    stamp.write_text(release.sha256 + "\n", encoding="ascii")
    return executable


def fsr_sources() -> tuple[sdk.UpscalerFile, ...]:
    """The FSR files of the Linux pins (the C++ the library builds and the HLSL this tool compiles)."""
    return tuple(item for item in sdk.upscaler_files(sdk.LINUX_TARGET) if item.destination.startswith("fsr/"))


def compile_all(dxc: Path, ffx: Path, scratch: Path, *, jobs: int, log: sdk.Log = print,
                runner: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, list[bytes]]:
    """Every pass, variant and option index compiled (variants with the same arguments once); a failure names its
    command and DXC's message."""
    scratch.mkdir(parents=True, exist_ok=True)
    work = [(pass_name, variant, index) for variant in VARIANTS for pass_name in PASSES for index in range(1 << len(OPTIONS))]
    first = {}
    for pass_name, variant, index in work:
        first.setdefault((pass_name, VARIANTS[variant], index), (pass_name, variant, index))
    unique = list(first.values())

    def one(item: tuple[str, str, int]) -> bytes:
        pass_name, variant, index = item
        output = scratch / f"{pass_name}{variant}_{index:02d}.spv"
        command = compile_command(dxc, ffx, pass_name, variant, index, output)
        result = runner(command, capture_output=True, text=True)
        if result.returncode != 0 or not output.is_file():
            raise PermutationError(f"DXC failed ({result.returncode}): {' '.join(command)}\n{result.stderr[-2000:]}")
        data = output.read_bytes()
        output.unlink()
        return data

    log(f"[FFX-SC] compiling {len(unique)} permutations ({len(work)} table entries) with {jobs} jobs")
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        compiled = dict(zip(unique, pool.map(one, unique)))
    out: dict[str, list[bytes]] = {}
    for pass_name, variant, index in work:
        module = compiled[first[(pass_name, VARIANTS[variant], index)]]
        out.setdefault(f"ffx_fsr3upscaler_{pass_name}_pass{variant}", []).append(module)
    return out


def generate(prefix: Path, *, jobs: int | None = None, transport: sdk.Transport | None = None,
             log: sdk.Log = print) -> Path:
    """The 40 headers under ``<prefix>/upscalers/fsr/permutations``; returns that folder."""
    prefix = Path(prefix).resolve()
    sdk.fetch_upscalers(prefix, target=sdk.LINUX_TARGET, transport=transport, log=log,
                        select=lambda item: item.destination.startswith("fsr/"))
    release = DXC_RELEASES[host_platform()]
    stamp_value = fingerprint(release, fsr_sources())
    output = prefix / sdk.UPSCALERS_DIR / PurePosixPath(PERMUTATIONS_DIR)
    stamp = output / STAMP_NAME
    names = header_names()
    if stamp.is_file() and all((output / f"{name}_permutations.h").is_file() for name in names):
        try:
            if json.loads(stamp.read_text(encoding="utf-8")).get("fingerprint") == stamp_value:
                log(f"[FFX-SC] {len(names)} headers current in {output}")
                return output
        except ValueError:
            pass
    dxc = fetch_dxc(prefix / "tools", release, transport=transport, log=log)
    ffx = prefix / sdk.UPSCALERS_DIR / PurePosixPath(FFX_ROOT)
    partial = output.with_name(output.name + ".part")
    shutil.rmtree(partial, ignore_errors=True)
    modules = compile_all(dxc, ffx, partial / "spv", jobs=jobs or os.cpu_count() or 4, log=log)
    shutil.rmtree(partial / "spv", ignore_errors=True)
    summary = {}
    for name in names:
        permutations = modules[name]
        reflections = {module: reflect(module) for module in set(permutations)}
        (partial / f"{name}_permutations.h").write_text(
            render_header(name, OPTIONS, permutations, reflections=reflections), encoding="utf-8", newline="\n")
        summary[name] = {"unique": len(reflections), "bytes": sum(len(m) for m in reflections)}
    (partial / STAMP_NAME).write_text(json.dumps({"fingerprint": stamp_value, "dxc": DXC_TAG, "headers": summary},
                                                 indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(output, ignore_errors=True)
    os.replace(partial, output)
    log(f"[FFX-SC] wrote {len(names)} headers ({sum(v['unique'] for v in summary.values())} unique modules) to {output}")
    return output


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sdk-prefix", type=Path, required=True,
                        help="the SDK prefix (tools/native_sdk_fetch.py's --prefix; never inside the repository)")
    parser.add_argument("--jobs", type=int, default=None, help="parallel DXC processes (default: the CPU count)")
    args = parser.parse_args(argv)
    try:
        generate(args.sdk_prefix, jobs=args.jobs)
    except (PermutationError, sdk.SdkFetchError) as exc:
        print(f"[FFX-SC] REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
