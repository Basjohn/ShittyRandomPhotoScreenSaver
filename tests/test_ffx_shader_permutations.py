"""FSR on Linux (Upscalers_DLSS_FSR.md, "Linux: FSR built from AMD's source"): the permutation generator's reflection and header
writer, and the build's contract that the Linux core builds and loads ``libamd_fidelityfx_loader_vk.so``.

The tiny shader (``tests/fixtures/ffx_tiny``) is real DXC SPIR-V at FSR's register shifts, compiled once at
``TINY_OPTION`` 0 and 1 (its header names the command); no test runs DXC or touches the network. Each contract check
also runs on a copy with the one thing it guards broken (the negative control), so it cannot pass vacuously."""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

from tests.native_core_sources import core_source
from tools import ffx_shader_permutations as gen
from tools import native_sdk_fetch as sdk

ROOT = Path(__file__).resolve().parents[1]
TINY = ROOT / "tests" / "fixtures" / "ffx_tiny"
CORE_CMAKE = ROOT / "native" / "core" / "CMakeLists.txt"
LOADER_CMAKE = ROOT / "native" / "core" / "ffx_loader" / "CMakeLists.txt"
LINUX_LIBRARY = "libamd_fidelityfx_loader_vk.so"


def _loading() -> str:
    """What names the libraries and opens them."""
    return core_source("upscalers.h") + core_source("upscalers.cpp")


def _tiny(option: int) -> bytes:
    return (TINY / f"tiny_{option}.spv").read_bytes()


def test_reflection_reads_each_resource_kind_binding_and_array_size():
    reflection = gen.reflect(_tiny(0))
    assert reflection.entry_points == ("CS",)
    found = {(r.kind, r.name): (r.binding, r.count, r.space) for r in reflection.resources}
    assert found == {
        ("constantBuffer", "cbTiny"): (256, 1, 0),          # b0 shifted to 256
        ("srvTexture", "r_color"): (1, 1, 0),
        ("srvTexture", "r_layers"): (2, 3, 0),              # an array keeps its size
        ("srvBuffer", "r_weights"): (5, 1, 0),              # a read-only structured buffer
        ("uavTexture", "rw_output"): (128, 1, 0),           # u0 shifted to 128
        ("uavBuffer", "rw_counter"): (129, 1, 0),
        ("sampler", "s_LinearClamp"): (321, 1, 0),          # s1 at the backend's 320 + 1
    }


def test_reflection_refuses_what_is_not_spirv():
    with pytest.raises(gen.PermutationError):
        gen.reflect(b"\0" * 64)
    corrupt = bytearray(_tiny(0))
    corrupt[0:4] = struct.pack("<I", 0x12345678)
    with pytest.raises(gen.PermutationError):
        gen.reflect(bytes(corrupt))


def _table(header: str, name: str) -> list[int]:
    body = re.search(rf"g_{name}_IndirectionTable\[\] = \{{(.*?)\}};", header, re.S).group(1)
    return [int(value) for value in re.findall(r"-?\d+", body)]


def _infos(header: str, name: str) -> list[str]:
    body = re.search(rf"g_{name}_PermutationInfo\[\] = \{{(.*?)\n\}};", header, re.S).group(1)
    return [line.strip() for line in body.splitlines() if line.strip()]


def test_the_header_keeps_one_entry_per_distinct_module_and_points_every_key_at_it():
    a, b = _tiny(0), _tiny(1)
    assert a != b
    # Two switches: bit 0 picks the module, bit 1 changes nothing (a switch the pass ignores).
    header = gen.render_header("tiny_pass", ("OPT_A", "OPT_B"), [a, b, a, b])
    table = _table(header, "tiny_pass")
    assert len(table) == 4 and table[0] == table[2] and table[1] == table[3] and table[0] != table[1]
    infos = _infos(header, "tiny_pass")
    assert len(infos) == 2
    # Each entry carries its blob's size, the entry point and the reflected counts in FfxShaderBlob's kind order.
    sizes = [int(info.split(",")[0].strip("{ ")) for info in infos]
    assert sorted(sizes) == sorted({len(a), len(b)})
    assert all('"CS"' in info for info in infos)
    counts = [int(value) for value in infos[0].split(",")[3:10]]
    assert counts == [1, 2, 1, 1, 1, 1, 0]       # cb, srv textures, uav textures, srv buffers, uav buffers, samplers, rt
    assert '{ "r_color", "r_layers" }' in header and "{ 1, 2 }" in header and "{ 1, 3 }" in header
    # The key union's members are the switches, in bit order; one-time types and blobs are guarded.
    assert re.search(r"uint32_t OPT_A : 1;\s*uint32_t OPT_B : 1;", header)
    assert "#ifndef SRPSS_FFX_KEY_TINY_PASS" in header
    assert header.count("alignas(4) static const uint8_t") == 2


def test_the_info_struct_has_every_member_populate_shader_blob_reads():
    """POPULATE_SHADER_BLOB_FFX (ffx_internal_types.h) reads these members by name."""
    header = gen.render_header("tiny_pass", ("OPT_A",), [_tiny(0), _tiny(1)])
    members = set(re.findall(r"^\s+const [\w*]+\s+(\w+);", header, re.M))
    expected = {"blobData", "blobSize", "entryName"} | set(gen.COUNT_FIELDS.values())
    for kind in gen.KINDS:
        expected |= {f"{kind}{column}" for column in ("Names", "Bindings", "Counts", "Spaces")}
    assert expected <= members
    # Negative control: a header missing one member fails this check.
    broken = set(re.findall(r"^\s+const [\w*]+\s+(\w+);", header.replace("numSRVTextures;", "x;"), re.M))
    assert not expected <= broken


def test_the_variants_of_one_pass_share_identical_modules_in_one_translation_unit():
    plain = gen.render_header("tiny_pass", ("OPT_A",), [_tiny(0), _tiny(1)])
    wave64 = gen.render_header("tiny_pass_wave64", ("OPT_A",), [_tiny(0), _tiny(1)])
    guards = lambda text: set(re.findall(r"#ifndef (SRPSS_FFX_BLOB_\w+)", text))
    assert guards(plain) == guards(wave64) and len(guards(plain)) == 2
    assert "tiny_pass_PermutationKey" in wave64 and "tiny_pass_wave64_PermutationKey" not in wave64


def test_a_table_of_the_wrong_size_is_refused():
    with pytest.raises(gen.PermutationError):
        gen.render_header("tiny_pass", ("OPT_A", "OPT_B"), [_tiny(0), _tiny(1)])


def test_every_header_the_shaderblobs_source_includes_is_generated():
    # The 40 includes of ffx_fsr3upscaler_shaderblobs.cpp: ten passes, each plain, wave64, 16bit and wave64_16bit.
    names = gen.header_names()
    assert len(names) == len(set(names)) == 40
    for pass_name in gen.PASSES:
        for suffix in ("", "_wave64", "_16bit", "_wave64_16bit"):
            assert f"ffx_fsr3upscaler_{pass_name}_pass{suffix}" in names


def test_a_compile_command_carries_amds_vulkan_layout_and_the_options():
    command = gen.compile_command(Path("dxc"), Path("ffx"), "accumulate", "", 0b100101, Path("out.spv"))
    joined = " ".join(command)
    assert "-spirv" in command and "-fspv-target-env=vulkan1.1" in command
    for register, shift in (("t", "0"), ("u", "128"), ("b", "256"), ("s", "320")):
        assert f"-fvk-{register}-shift {shift} 0" in joined
    values = dict(re.findall(r"-D(FFX_FSR3UPSCALER_OPTION_\w+)=(\d)", joined))
    assert [values[option] for option in gen.OPTIONS] == ["1", "0", "1", "0", "0", "1"]


def _sources(cmake: str) -> list[str]:
    body = re.search(r"^set\(_ffx_sources\n(.*?)^\)", cmake, re.S | re.M).group(1)
    return [line.strip() for line in body.splitlines() if line.strip()]


def test_the_linux_pins_hold_every_source_the_library_and_the_generator_read():
    pinned = {item.destination for item in sdk.upscaler_files(sdk.LINUX_TARGET)}
    for source in _sources(LOADER_CMAKE.read_text(encoding="utf-8")):
        assert f"fsr/Kits/FidelityFX/{source}" in pinned
    for pass_name in gen.PASSES:
        assert f"fsr/Kits/FidelityFX/upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_{pass_name}_pass.hlsl" in pinned
    assert "fsr/docs/license.md" in pinned
    windows = {item.destination for item in sdk.upscaler_files(sdk.WINDOWS_TARGET)}
    assert not any(name.endswith((".cpp", ".hlsl")) for name in windows)          # Windows keeps AMD's signed DLLs
    assert "fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll" in windows


def test_fetch_upscalers_takes_only_the_selected_pins(tmp_path):
    fetched = []

    def transport(url, destination):
        fetched.append(url)
        raise OSError("offline")        # nothing is downloaded: the select decides what is asked for

    with pytest.raises(sdk.SdkFetchError):
        sdk.fetch_upscalers(tmp_path, target=sdk.LINUX_TARGET, transport=transport, log=lambda _m: None,
                            select=lambda item: item.destination.startswith("fsr/"))
    assert fetched and all("FidelityFX-SDK" in url for url in fetched)


def linux_builds_the_loader(core_cmake: str, loader_cmake: str) -> bool:
    """The Linux core builds the FFX library under the name the core loads, defines SRPSS_HAS_FSR with it, and
    stages it in the upscaler runtime folder with FSR's licence."""
    branch = re.search(r'elseif\(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND CORE_UPSCALERS AND EXISTS "\$\{_fsr\}.*?\n(.*?)\nendif\(\)',
                       core_cmake, re.S)
    if not branch:
        return False
    body = branch.group(1)
    return ("add_subdirectory(ffx_loader)" in body and "SRPSS_HAS_FSR=1" in body
            and 'FFX_OUTPUT_DIR "${_upscaler_runtime}"' in body and "licences/fsr" in body
            and re.search(r"add_library\(amd_fidelityfx_loader_vk SHARED", loader_cmake) is not None
            and "OUTPUT_NAME amd_fidelityfx_loader_vk" in loader_cmake
            and 'LIBRARY_OUTPUT_DIRECTORY "${FFX_OUTPUT_DIR}"' in loader_cmake)


def core_loads_the_linux_library(source: str) -> bool:
    match = re.search(r'#else\s*constexpr const char kFfxLoaderName\[\] = "([^"]+)";', source)
    return bool(match) and match.group(1) == LINUX_LIBRARY and "dlopen(path.toLocal8Bit().constData()" in source


def test_cmake_on_linux_names_the_library_the_core_loads(tmp_path):
    core, loader = CORE_CMAKE.read_text(encoding="utf-8"), LOADER_CMAKE.read_text(encoding="utf-8")
    assert linux_builds_the_loader(core, loader)
    # The CMake prefix and OUTPUT_NAME make lib<name>.so: the name the core dlopens.
    assert core_loads_the_linux_library(_loading())
    # Negative controls, on copies set aside: each broken contract fails its check.
    aside = tmp_path / "CMakeLists.txt"
    aside.write_text(loader.replace("OUTPUT_NAME amd_fidelityfx_loader_vk", "OUTPUT_NAME ffx_loader"), encoding="utf-8")
    assert not linux_builds_the_loader(core, aside.read_text(encoding="utf-8"))
    aside.write_text(core.replace("    add_subdirectory(ffx_loader)\n", ""), encoding="utf-8")
    assert aside.read_text(encoding="utf-8") != core
    assert not linux_builds_the_loader(aside.read_text(encoding="utf-8"), loader)
    source = _loading()
    assert not core_loads_the_linux_library(source.replace(f'"{LINUX_LIBRARY}"', '"libffx.so"'))


def test_the_windows_build_keeps_amds_signed_dlls():
    core = CORE_CMAKE.read_text(encoding="utf-8")
    windows = re.search(r'if\(WIN32 AND CORE_UPSCALERS AND EXISTS "\$\{_fsr\}/api/include/vk/ffx_api_vk.h"(.*?)elseif',
                        core, re.S).group(1)
    assert "signedbin/amd_fidelityfx_loader_vk.dll" in windows and "add_subdirectory" not in windows
    assert 'constexpr const char kFfxLoaderName[] = "amd_fidelityfx_loader_vk.dll";' in _loading()
