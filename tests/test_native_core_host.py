"""N2.2's host interface and frame driver (native/core: host_adapter, frame_driver, probe_pass_harness, conventions,
vulkan_context; rendering/native/hosts.py; native/core/python/host_check.py), the parts that need no built module:

- the core's shaders bake for every shipped target with the production conventions include spliced in, and the copy
  the core bakes is the production text;
- the build lists every C++ source, and no core source uses the STL's DLL-backed types (msvcp140, refused at load);
- the hidden host primes its Qt Quick target before every Qt Quick pass on Vulkan (Qt's defect B, since ABI 62);
- the probe's analysis tells the decided conventions from a mirrored image, a wrong cull and a missing clip-NDC flip,
  and its facts checks hold for Vulkan, OpenGL and D3D's QRhi facts and refuse an uncorrected matrix;
- the Python face refuses what the module would refuse and decodes what it returns, on a stand-in module.
The built module's own runs are tests/test_native_core_module.py (skipped where no build is in the checkout).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
SHADERS = CORE / "shaders"
sys.path.insert(0, str(CORE / "python"))

import probe_analysis as pa  # noqa: E402
import host_check  # noqa: E402

from tests.native_core_sources import core_source

CORE_TARGETS = ("--glsl", "430", "--hlsl", "50", "--msl", "12")   # CMakeLists.txt's bake


def _composed(name: str, *, splice: bool = True) -> str:
    """cmake/compose_shader.cmake's splice, in Python."""
    text = (SHADERS / name).read_text(encoding="utf-8")
    if splice:
        for marker, include in (("//@srpss_conventions", "srpss_conventions.glsl"), ("//@srpss_defocus", "defocus_rule.glsl")):
            text = text.replace(marker, (SHADERS / include).read_text(encoding="utf-8"))
    return text


def _shader_sources() -> list[str]:
    return sorted(p.name for p in SHADERS.iterdir() if p.suffix in (".vert", ".frag", ".comp"))


# ------------------------------------------------------------------------------------------------- shaders and build


def test_the_core_bakes_the_production_include():
    from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_GLSL

    assert (SHADERS / "srpss_conventions.glsl").read_text(encoding="utf-8") == SRPSS_CONVENTIONS_GLSL


def test_the_core_holds_the_production_geometry_include():
    """N3.2 (D15 point 5): the sprites and batch-index include, one text in both places."""
    from rendering.gl_programs.conventions import SRPSS_GEOMETRY_GLSL

    assert (SHADERS / "srpss_geometry.glsl").read_text(encoding="utf-8") == SRPSS_GEOMETRY_GLSL


def test_the_geometry_marker_expands_to_the_include(tmp_path):
    """A product shader's ``//@srpss_geometry`` line composes into the include's text (both renderers' one source)."""
    from rendering.gl_programs.conventions import SRPSS_GEOMETRY_GLSL
    from widgets.spotify_visualizer.shaders import GEOMETRY_MARKER, compose_shader_source

    source = tmp_path / "probe.vert"
    source.write_text("#version 460\n//@srpss_conventions\n" + GEOMETRY_MARKER + "\nvoid main() {}\n", encoding="utf-8")
    composed = compose_shader_source(source)
    assert SRPSS_GEOMETRY_GLSL in composed and GEOMETRY_MARKER not in composed


def test_every_core_shader_bakes_for_every_target_with_the_include(tmp_path):
    from tools.vulkan_shader_readiness import _qsb, compile_source

    qsb = _qsb()
    if not qsb.exists():
        pytest.skip("this PySide6 has no qsb")
    assert _shader_sources(), "the core has shaders"
    for name in _shader_sources():
        source = _composed(name)
        assert "//@" not in source, name
        assert compile_source(qsb, source, tmp_path / name, CORE_TARGETS) == (True, ""), name
    # Negative control: the probe's fragment stage without the splice does not bake (fragUv, ndcToUv undefined).
    unspliced = _composed("probe.frag", splice=False)
    assert compile_source(qsb, unspliced, tmp_path / "probe.frag", CORE_TARGETS)[0] is False


def test_the_build_splices_the_include_before_the_bake():
    cmake = (CORE / "CMakeLists.txt").read_text(encoding="utf-8")
    compose = cmake.find("cmake/compose_shader.cmake")
    bake = cmake.find('COMMAND "${CORE_QSB}"')
    assert 0 <= compose < bake, "the include is spliced before qsb runs"
    assert '"${_composed}"' in cmake[bake:bake + 200], "qsb bakes the composed text"
    script = (CORE / "cmake" / "compose_shader.cmake").read_text(encoding="utf-8")
    assert 'string(REPLACE "//@srpss_conventions" "${_conventions}"' in script


def listed_sources(cmake: str) -> set[str]:
    block = re.search(r"set\(_sources\n(.*?)\)", cmake, re.S)
    assert block, "CMakeLists.txt lists no _sources"
    return {item for item in block.group(1).split() if item.startswith("src/")}


def test_the_build_compiles_every_cpp_source():
    cmake = (CORE / "CMakeLists.txt").read_text(encoding="utf-8")
    on_disk = {f"src/{p.name}" for p in (CORE / "src").glob("*.cpp")}
    assert listed_sources(cmake) == on_disk
    # Negative control: the same reading with one source left out of the list.
    dropped = cmake.replace("    src/probe_pass_harness.cpp\n", "", 1)
    assert dropped != cmake and listed_sources(dropped) != on_disk


# The STL types whose code lives in msvcp140.dll: the process's copy is shiboken6's older one, and
# rendering/native/runtime_check.py refuses a module that imports it. Qt's containers, locks and threads instead.
_STL_DLL = re.compile(r"\bstd::(mutex|recursive_mutex|lock_guard|unique_lock|scoped_lock|condition_variable|thread|"
                      r"function|vector|map|unordered_map|set|unordered_set|string|wstring|deque|list|atomic|"
                      r"shared_mutex|promise|future|ostringstream|stringstream)\b|#include\s*<(mutex|thread|functional|"
                      r"vector|map|unordered_map|set|string|deque|list|atomic|condition_variable|sstream|iostream)>")


def stl_dll_uses(text: str) -> list[str]:
    code = re.sub(r"//[^\n]*", "", text)
    return sorted({m.group(0) for m in _STL_DLL.finditer(code)})


def test_no_core_source_uses_the_stls_dll_backed_types():
    offenders = {p.name: stl_dll_uses(p.read_text(encoding="utf-8"))
                 for p in sorted((CORE / "src").glob("*")) if p.suffix in (".cpp", ".h")}
    assert {name: uses for name, uses in offenders.items() if uses} == {}
    # Negative control: the reading finds one in code, and not in a comment.
    assert stl_dll_uses("std::mutex m;\n") == ["std::mutex"]
    assert stl_dll_uses("// not std::function\n") == []


# Module state with a destructor: a namespace-scope `QMutex g_name;` or a function's `static Hosts h;`. The process's end
# runs it: on Windows after every other thread was ended, on Linux while they still run (README.md, "Module state").
_DESTROYED_STATE = re.compile(
    r"^(?!Q(?:Basic)?Atomic)(?:Q[A-Z]\w*|std::\w+)(?:<.*>)? g_\w+|"
    r"^[ \t]+static (?!const\b|constexpr\b|inline\b|auto\b|QSGMaterialType\b|Q(?:Basic)?Atomic)"
    r"(?:[A-Z]\w*|std::\w+)(?:<.*>)? \w+\s*[;={]", re.M)


def destroyed_state(text: str) -> list[str]:
    return [m.group(0).strip() for m in _DESTROYED_STATE.finditer(re.sub(r"//[^\n]*", "", text))]


def test_no_module_state_is_destroyed_at_the_processs_end():
    """A hidden host in a static map closed itself in the module's detach and waited for ever for a render thread the
    process's end had already taken; a window's device destroyed there crashed (22 Dec, test_native_core_process_gpu)."""
    found = {p.name: destroyed_state(p.read_text(encoding="utf-8"))
             for p in sorted((CORE / "src").glob("*")) if p.suffix in (".cpp", ".h")}
    assert {name: hits for name, hits in found.items() if hits} == {}
    # Negative control: the two shapes are found; the never-destroyed forms, constants and atomics are not.
    assert destroyed_state("QHash<int, std::shared_ptr<Host>> g_hosts;\nstd::shared_ptr<Host> g_host;\n")
    assert destroyed_state("Hosts &hosts()\n{\n    static Hosts h;\n") and destroyed_state("    static QMutex mutex;\n")
    assert destroyed_state("QMutex &g_mutex = *new QMutex;\nQAtomicInt g_count { 0 };\n    static Hosts &h = *new Hosts;\n"
                           "    static const QStringList keys = {};\n    static auto &records = *new QHash<int, int>;\n") == []


# `QList<T> name(qsizetype(n));` declares a function, not a sized container (build round 1 of N2.2 failed on five).
# The declaration's type starts at the line's first non-blank character: the indent is matched whole (no backtracking
# into it), so a `return f(g(x));` is never read as the type "return" (N3.1 audit 2, M2: scene_targets.cpp's
# `return textureBytesPerSample(targetRhiFormat(format));` was).
_VEXING_PARSE = re.compile(r"^[ \t]*+(?!return\b)[\w:<>,* ]+?\s+(\w+)\(\s*[\w:]+\(\s*\w+\s*\)\s*\)\s*;", re.M)


def vexing_parses(text: str) -> list[str]:
    return [m.group(0).strip() for m in _VEXING_PARSE.finditer(re.sub(r"//[^\n]*", "", text))]


def test_no_core_source_declares_a_function_where_it_meant_a_sized_object():
    found = {p.name: vexing_parses(p.read_text(encoding="utf-8"))
             for p in sorted((CORE / "src").glob("*")) if p.suffix in (".cpp", ".h")}
    assert {name: hits for name, hits in found.items() if hits} == {}
    # Negative control: round 1's declaration is found; a return statement and an explicit size are not.
    assert vexing_parses("    QList<VkLayerProperties> props(qsizetype(n));\n")
    assert vexing_parses("QList<int> counts(qsizetype(n));\n")                   # unindented too
    assert vexing_parses("    return QStringLiteral(\"x\").arg(int(r));\n    props.resize(qsizetype(n));\n") == []
    # A return of a call of a call, at any indent (audit 2, M2's false positive).
    assert vexing_parses("    return textureBytesPerSample(targetRhiFormat(format));\n") == []
    assert vexing_parses("return f(g(x));\n\treturn f(g(x));\n") == []


_QUICK_PRIME_CALL = "primeColorForClear(s.control->rhi(), s.control->commandBuffer(), s.target.texture.get());"


def _function_body(text: str, signature: str) -> str:
    start = text.find(signature)
    return text[start:text.find("\n}\n", start)] if start >= 0 else ""


def quick_target_prime_problems(host: str, targets: str) -> list[str]:
    """Vulkan's defect B on the hidden host's Qt Quick target (it does not keep its contents since ABI 62, so Qt Quick's
    pass clears it): every frame's Qt Quick pass begins from UNDEFINED, so it must follow an always-recorded
    ALL_COMMANDS colour barrier (the WRITE_AFTER_WRITE every hidden-host frame after the first raised, 19 Dec)."""
    problems = []
    # One barrier for all that begins from UNDEFINED (ABI 96): resolves, cleared scene targets, cleared colour targets.
    if "return primeForClear(rhi, cb, &texture, 1) == 1;" not in _function_body(targets, "bool primeColorForClear(") \
            or "return primeResolvesForPass(rhi, cb, textures, count);" not in _function_body(targets, "int primeForClear("):
        problems.append("the clear is not primed as a resolve is")
    prime = " ".join(_function_body(targets, "int primeResolvesForPass(").split())
    if "qMin(kArrayBarriers, count - start), true, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT," not in prime:
        problems.append("the barrier is not recorded every time into every later stage")
    if "VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT" not in prime:
        problems.append("the barrier does not make the target visible to every later access")
    frame = _function_body(host, "bool HiddenHost::renderFrames(")
    if _QUICK_PRIME_CALL not in frame:
        problems.append("Qt Quick's pass is not primed")
    elif not (frame.index("s.control->beginFrame();") < frame.index(_QUICK_PRIME_CALL)
              < frame.index("s.control->render();")):
        problems.append("the prime is not between the frame's begin and Qt Quick's pass")
    return problems


def test_the_hidden_hosts_quick_pass_is_primed_against_defect_b():
    host = core_source("host_adapter.cpp")
    targets = (CORE / "src" / "targets.cpp").read_text(encoding="utf-8")
    assert quick_target_prime_problems(host, targets) == []
    # Controls: the barrier only when the layout differs (rule C's), its second scope the colour output alone, another
    # barrier for the clear, the call dropped, the call moved after Qt Quick's pass.
    for old, new in (("count - start), true,", "count - start), false,"),
                     ("VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,", "VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,"),
                     ("return primeResolvesForPass(rhi, cb, textures, count);", "return primeForLoad(rhi, cb, textures, count);")):
        assert targets.replace(old, new) != targets
        assert quick_target_prime_problems(host, targets.replace(old, new))
    assert quick_target_prime_problems(host.replace(_QUICK_PRIME_CALL, ""), targets)
    moved = host.replace(_QUICK_PRIME_CALL, "").replace("s.control->render();",
                                                        "s.control->render();\n" + _QUICK_PRIME_CALL)
    assert quick_target_prime_problems(moved, targets)


# ------------------------------------------------------------------------------------------------- the probe's analysis

W, H = 160, 90
FRONT = [0.0625 * W, 0.1 * H, 0.0625 * W, 0.45 * H, 0.375 * W, 0.1 * H]
BACK = [0.625 * W, 0.1 * H, 0.9375 * W, 0.1 * H, 0.625 * W, 0.45 * H]
CLIP_CORR = {   # QRhi::clipSpaceCorrMatrix() per backend (row-major here)
    "vulkan": [[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 0.5, 0.5], [0, 0, 0, 1]],
    "opengl": np.eye(4).tolist(),
    "d3d": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0.5, 0.5], [0, 0, 0, 1]],
}
Y_UP = {"vulkan": (False, False), "opengl": (True, True), "d3d": (True, False)}   # (ndc, framebuffer)


def _column_major(m: np.ndarray) -> list[float]:
    return [float(v) for v in np.asarray(m, dtype=np.float64).T.ravel()]


def _ortho() -> np.ndarray:
    """QMatrix4x4::ortho(0, W, H, 0, -1, 1): item pixels (y down) to OpenGL clip space."""
    return np.array([[2 / W, 0, 0, -1], [0, -2 / H, 0, 1], [0, 0, -1, 0], [0, 0, 0, 1]], dtype=np.float64)


def facts_for(backend: str, *, corrected: bool = True) -> dict:
    """The facts the module reports on a backend, from QRhi's numbers and the decided rules (F1 to F3)."""
    from rendering.gl_programs.conventions import front_face_clockwise

    ndc_up, fb_up = Y_UP[backend]
    correction = np.asarray(CLIP_CORR[backend], dtype=np.float64) @ np.diag([1, -1 if fb_up else 1, 1, 1])
    uploaded = (correction if corrected else np.eye(4)) @ _ortho()
    rule = "cw" if front_face_clockwise(_column_major(uploaded), ndc_y_up=ndc_up) else "ccw"
    return {"size": [W, H], "front_triangle": [FRONT[i:i + 2] for i in (0, 2, 4)],
            "back_triangle": [BACK[i:i + 2] for i in (0, 2, 4)], "front_colour": [0, 1, 1, 0],
            "back_colour": [1, 0, 0, 0], "is_y_up_in_ndc": ndc_up, "is_y_up_in_framebuffer": fb_up,
            "clip_space_corr": _column_major(CLIP_CORR[backend]), "target_correction": _column_major(correction),
            "gl_form": _column_major(_ortho()), "uploaded": _column_major(uploaded), "corrected": corrected,
            "double_correction_refused": True if corrected else None, "front_face": rule,
            "front_face_rule_on_uploaded": rule,
            # z (N3.2, D15 point 5): 1 where the OpenGL-form top lands at clip -Y after the correction; w (N5.4): 1
            # where the clip depth runs 0 to 1 (Vulkan, D3D), as conventions.cpp writes it.
            "conventions_block": [0.0, 1.0 if (ndc_up and not fb_up) else 0.0,
                                  1.0 if float((correction @ np.array([0.0, 1.0, 0.0, 1.0]))[1]) < 0.0 else 0.0,
                                  0.0 if backend == "opengl" else 1.0]}


def _readback(facts: dict, image: np.ndarray) -> dict:
    return {"facts": facts, "rgba": np.ascontiguousarray(image, dtype=np.uint8).tobytes(), "width": W, "height": H}


@pytest.mark.parametrize("backend", sorted(Y_UP))
def test_the_decided_image_and_facts_pass_on_every_backend(backend):
    facts = facts_for(backend)
    result = pa.analyse(_readback(facts, pa.expected_image(facts)["image"]))
    assert result["pass"], {k: v for k, v in result["checks"].items() if not v}
    # The decision F3 restated: counter-clockwise on Vulkan and D3D, clockwise on the core's OpenGL.
    assert facts["front_face"] == ("cw" if backend == "opengl" else "ccw")


def test_a_mirrored_readback_fails():
    facts = facts_for("vulkan")
    image = pa.expected_image(facts)["image"][::-1]
    checks = pa.analyse(_readback(facts, image))["checks"]
    assert checks["background_frag_uv"] is False and checks["front_triangle_kept_where_authored"] is False


def test_the_wrong_triangle_culled_fails():
    facts = facts_for("opengl")
    exp = pa.expected_image(facts)
    image = exp["background"].copy()                   # the front triangle culled ...
    image[exp["back"]] = np.array([0, 255, 255, 0])    # ... and the back one drawn
    checks = pa.analyse(_readback(facts, image))["checks"]
    assert checks["front_triangle_kept_where_authored"] is False and checks["back_triangle_culled"] is False


def test_a_missing_clip_ndc_flip_fails_on_d3d():
    facts = facts_for("d3d")
    image = pa.expected_image(facts)["image"].copy()
    image[..., 3] = 255 - image[..., 3]                # ndcToUv's v mirrored: the block's y not read
    checks = pa.analyse(_readback(facts, image))["checks"]
    assert checks["ndc_to_uv_agrees_with_frag_uv"] is False and checks["background_frag_uv"] is True


def test_the_facts_checks_refuse_an_uncorrected_upload_and_a_wrong_block():
    facts = facts_for("vulkan", corrected=False)
    checks = pa.fact_checks(facts)
    assert checks["corrected_once"] is False and checks["uploaded_is_correction_times_gl_form"] is False
    block = dict(facts_for("d3d"), conventions_block=[0.0, 0.0, 0.0, 0.0])
    assert pa.fact_checks(block)["conventions_block_decided"] is False
    # The depth range (w, N5.4): Vulkan's 0..1 depth reported as OpenGL's, and OpenGL's reported as 0..1, both refused.
    vulkan = facts_for("vulkan")
    assert pa.fact_checks(vulkan)["conventions_block_decided"] is True
    assert pa.fact_checks(dict(vulkan, conventions_block=vulkan["conventions_block"][:3] + [0.0]))[
        "conventions_block_decided"] is False
    opengl = facts_for("opengl")
    assert pa.fact_checks(dict(opengl, conventions_block=opengl["conventions_block"][:3] + [1.0]))[
        "conventions_block_decided"] is False


def test_a_negative_control_must_fail_where_it_changes_the_rasterizers_input():
    good = facts_for("vulkan")
    image = pa.expected_image(good)["image"]
    # It changes the matrix and the image does not change: the control is broken (must fail).
    changed = facts_for("vulkan", corrected=False)
    assert pa.negative_verdict(good, _readback(changed, image))["ok"] is False
    # It changes the matrix and the image fails: as it must.
    assert pa.negative_verdict(good, _readback(changed, image[::-1]))["ok"] is True
    # It changes nothing the rasterizer gets (D3D's correction is depth only): vacuous, and it must pass.
    d3d = facts_for("d3d")
    vacuous = facts_for("d3d", corrected=False)
    d3d_image = pa.expected_image(d3d)["image"]
    verdict = pa.negative_verdict(d3d, _readback(vacuous, d3d_image))
    assert verdict["changes_anything"] is False and verdict["ok"] is True


def test_the_qt_alone_hidden_control_reports_whether_its_cycle_rendered():
    """``hidden_qt_alone_every_cycle_ok`` can fail (audit 13 Nov, low 2: the cycle returned True whatever happened)."""
    rendered = {"initialized": True, "texture_created": True, "target_created": True,
                "target_size": list(host_check.HOST_SIZE), "frames": host_check.QT_ALONE_FRAMES}
    assert host_check.qt_alone_cycle_ok(rendered) is True
    for broken in ({"initialized": False}, {"texture_created": False}, {"target_created": False},
                   {"target_size": [0, 0]}, {"frames": host_check.QT_ALONE_FRAMES - 1}, {"frames": 0}):
        assert host_check.qt_alone_cycle_ok(dict(rendered, **broken)) is False, broken
    assert host_check.qt_alone_cycle_ok({}) is False
    # The cycle (GPU, run by the lead's host_check) answers with that verdict, never a constant.
    import ast
    import inspect

    cycle = ast.parse(inspect.getsource(host_check._cycle_hidden_qt_alone).lstrip())
    returns = [node.value for node in ast.walk(cycle) if isinstance(node, ast.Return) and node.value is not None]
    assert [ast.unparse(value) for value in returns if not isinstance(value, ast.Name)] == [
        "qt_alone_cycle_ok(steps)"], [ast.unparse(value) for value in returns]


@pytest.mark.parametrize("backend", sorted(Y_UP))
def test_every_backend_has_a_front_face_control_that_bites(backend):
    """The fixed front face opposite to the backend's rule changes the rasterizer's input, so it must fail there:
    fixed-ccw on OpenGL, fixed-cw on Vulkan, D3D11 and D3D12 (audit 13 Nov, 2: D3D had none)."""
    facts = facts_for(backend)
    expected = pa.expected_image(facts)["image"]
    opposite = "ccw" if facts["front_face"] == "cw" else "cw"
    names = [name for name, config in host_check.NEGATIVES.items() if config == {"front_face": opposite}]
    assert names and set(names) <= set(host_check.FRONT_FACE_CONTROLS)
    flipped = dict(facts, front_face=opposite)
    # The control's run culls the authored front triangle: its image is not the decided one.
    culled = pa.negative_verdict(facts, _readback(flipped, expected[:, ::-1]))
    assert culled["changes_anything"] and culled["image_failed"] and culled["ok"]
    negatives = {name: culled for name in names}
    same = [name for name in host_check.FRONT_FACE_CONTROLS if name not in names]
    negatives.update({name: pa.negative_verdict(facts, _readback(dict(facts), expected)) for name in same})
    assert host_check.front_face_rule_has_a_biting_control(negatives)
    # Negative control: the controls before the fix (fixed-ccw only) bite nowhere the rule is counter-clockwise.
    before = {name: verdict for name, verdict in negatives.items() if name != "front_face_fixed_cw"}
    assert host_check.front_face_rule_has_a_biting_control(before) is (backend == "opengl")


# ------------------------------------------------------------------------------------------------- the Python face


def _stand_in(calls: list):
    def record(name, result=None):
        return lambda *args: (calls.append((name, args)), result)[1]

    return SimpleNamespace(
        host_attach=record("host_attach", 7), host_probe=record("host_probe"),
        host_probe_readback=record("host_probe_readback"), host_reattach=record("host_reattach"),
        host_detach=record("host_detach"), host_state=record("host_state", json.dumps({"attached": True})),
        host_close=record("host_close", json.dumps({"steps": ["x"]})), host_frames=record("host_frames"),
        host_set_content=record("host_set_content"),
        host_probe_result=record("host_probe_result", {"facts": json.dumps({"size": [2, 1]}), "rgba": b"\0" * 8,
                                                       "width": 2, "height": 1, "frame": 3}))


def test_the_python_face_passes_through_and_refuses_what_the_module_would():
    from rendering import native
    from rendering.native import loader

    calls: list = []
    core = loader.NativeCore(_stand_in(calls), {"abi": loader.EXPECTED_ABI})
    host = core.hidden_host(64, 32)
    assert isinstance(host, native.HiddenHost) and calls[-1] == ("host_attach", ("hidden", 0, 64, 32, True))
    host.set_probe(correction="none")
    assert calls[-1] == ("host_probe", (7, json.dumps({"correction": "none"})))
    with pytest.raises(ValueError, match="unknown probe option"):
        host.set_probe(colour="red")
    result = host.probe_result()
    assert result is not None and (result.width, result.height, result.frame) == (2, 1, 3)
    assert result.facts == {"size": [2, 1]}
    assert host.close() == {"steps": ["x"]} and host.close() == {"steps": ["x"]}
    assert [c for c in calls if c[0] == "host_close"] == [("host_close", (7,))]   # closed once
    with pytest.raises(RuntimeError, match="closed"):
        host.frames(1)
    with pytest.raises(ValueError, match="hidden host owns its window"):
        core.attach_host(object(), kind="hidden")
    with pytest.raises(TypeError, match="QQuickWindow"):
        core.attach_host(object())


# ------------------------------------------------------------------------------------------------- the harness verdict


def test_the_harness_fails_a_vulkan_run_without_the_layer_when_validation_is_required():
    record = {"rounds": ["hidden"], "hidden": {"pass": True, "checks": {"x": True}}, "live_hosts_at_end": 0,
              "module_loaded": True, "instance_created": True,
              "validation": {"layer_loaded": False}, "instance_teardown": {"ok": True}}
    assert host_check.api_verdict("vulkan", record, require_validation=True)[0] is False
    assert host_check.api_verdict("vulkan", record, require_validation=False)[0] is True
    clean = dict(record, validation={"layer_loaded": True, "clean": True})
    assert host_check.api_verdict("vulkan", clean, require_validation=True)[0] is True
    dirty = dict(record, validation={"layer_loaded": True, "clean": False, "unexplained_errors": 1})
    assert host_check.api_verdict("vulkan", dirty, require_validation=True)[0] is False
    left_open = dict(clean, live_hosts_at_end=1)
    assert host_check.api_verdict("vulkan", left_open, require_validation=True)[0] is False


def test_device_retirement_checks_the_dormant_job_service_before_the_device():
    stopped = {"thread_started": False, "images_left": 0, "wakeups": 0, "queued_at_stop": 0,
               "running_at_stop": None}
    step = "job service stopped: " + json.dumps(stopped)
    suffix = host_check.DEVICE_TEARDOWN
    assert host_check.device_teardown_ok([step, *suffix], {"job_service": True})
    assert host_check.device_teardown_ok(suffix, {"job_service": False})
    for steps in (suffix, [*suffix, step], [step, step, *suffix], [step, *suffix[:-1]],
                  ["unknown", step, *suffix], ["job service stopped: invalid", *suffix]):
        assert not host_check.device_teardown_ok(steps, {"job_service": True}), steps
    assert not host_check.device_teardown_ok([step, *suffix], {"job_service": False})
    assert not host_check.device_teardown_ok(suffix, {})
    for key, value in (("thread_started", True), ("images_left", 1), ("wakeups", 1),
                       ("queued_at_stop", 1), ("running_at_stop", {"state": "running"})):
        bad = "job service stopped: " + json.dumps(dict(stopped, **{key: value}))
        assert not host_check.device_teardown_ok([bad, *suffix], {"job_service": True}), key
    for key in stopped:
        incomplete = {k: v for k, v in stopped.items() if k != key}
        assert not host_check.device_teardown_ok(
            ["job service stopped: " + json.dumps(incomplete), *suffix], {"job_service": True}), key


@pytest.mark.parametrize("seconds", [0, -1, float("inf"), float("nan"), 61])
def test_translucent_requires_a_named_display_and_a_finite_bound(seconds):
    args = SimpleNamespace(rounds=["translucent"], display="secondary", visible_seconds=seconds)
    with pytest.raises(ValueError):
        host_check.validate_translucent_arguments(args)


def test_translucent_is_explicit_and_separate_from_hidden_proof():
    assert host_check.VISIBLE_ROUND not in host_check.ROUNDS
    args = SimpleNamespace(rounds=["translucent"], display="secondary", visible_seconds=1)
    host_check.validate_translucent_arguments(args)
    for changes in ({"display": None}, {"rounds": ["hidden"]}, {"rounds": ["translucent", "hidden"]}):
        with pytest.raises(ValueError):
            host_check.validate_translucent_arguments(SimpleNamespace(**(vars(args) | changes)))


def test_resize_proof_needs_observed_extents_and_advancing_frames():
    original = [400, 240]
    smaller = [300, 180]
    down = {"requested_size": smaller, "edges_before": 10,
            "observations": [{"size": smaller, "edges": 11}]}
    restore = {"requested_size": original, "edges_before": 20,
               "observations": [{"size": original, "edges": 21}]}
    assert host_check.resizes_presented([down, restore], original)
    # Negative control: resize ignored, while frames keep advancing (the earlier guard falsely passed this).
    unchanged = dict(down, observations=[{"size": original, "edges": 11}])
    assert not host_check.resizes_presented([unchanged, restore], original)
    not_presented = dict(down, observations=[{"size": smaller, "edges": 10}])
    assert not host_check.resizes_presented([not_presented, restore], original)
    assert not host_check.resizes_presented([down], original)
    assert not host_check.resizes_presented([down, dict(restore, observations=[])], original)


def test_translucent_resolves_exact_secondary_name_through_both_d1_guards(monkeypatch):
    from tools import d1_run

    screens = [SimpleNamespace(name=lambda: "primary"), SimpleNamespace(name=lambda: "secondary")]
    app = SimpleNamespace(screens=lambda: screens)
    displays = [d1_run.Display(i, screen.name(), i == 0, i * 100, 0, 100, 100, 1.0)
                for i, screen in enumerate(screens)]
    monitors = [d1_run.Monitor(i * 100, 0, (i + 1) * 100, 100, i == 0, screen.name())
                for i, screen in enumerate(screens)]
    monkeypatch.setattr(d1_run, "enumerate_displays", lambda: displays)
    monkeypatch.setattr(d1_run, "win32_monitors", lambda: monitors)
    assert host_check.translucent_screen(app, "secondary") is screens[1]
    with pytest.raises(d1_run.Refusal):
        host_check.translucent_screen(app, "primary")
    with pytest.raises(ValueError):
        host_check.translucent_screen(app, "second")
    monitors[1] = d1_run.Monitor(100, 0, 200, 100, True, "secondary")
    with pytest.raises(d1_run.Refusal):
        host_check.translucent_screen(app, "secondary")


@pytest.mark.parametrize("tool_name", ["host_check", "composite_check"])
def test_native_harness_forwards_visible_bound_and_requires_validation(tool_name, monkeypatch, tmp_path):
    import importlib
    import subprocess
    from tools import artifact_paths
    import vk_validation

    tool = importlib.import_module(tool_name)
    calls = []
    monkeypatch.setattr(artifact_paths, "evidence_dir", lambda *_a: tmp_path)

    def run(command, **kwargs):
        calls.append((command, kwargs))
        path = Path(command[command.index("--child-json") + 1])
        record = {"api": "vulkan", "rounds": ["translucent"], "module_loaded": True, "instance_created": True,
                  "translucent": {"pass": True}, "instance_teardown": {"ok": True},
                  "validation": {"layer_loaded": False}}
        path.write_text(json.dumps(record), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(tool.subprocess, "run", run)
    # The argument admits the variable for this invocation only. An inherited value without it is contamination.
    monkeypatch.delenv(vk_validation.LAYER_PATH_VARIABLE, raising=False)
    argv = ["--apis", "vulkan", "--rounds", "translucent", "--display", "secondary", "--visible-seconds", "1",
            "--backdrop", "glass", "--require-validation", "--layer-path", str(tmp_path)]
    assert tool.main(argv) == 1     # a failed verdict is a failed process, so a chain of checks can be trusted
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert not summary["pass"]
    assert "validation layer did not load" in " ".join(summary["verdicts"]["vulkan"]["failed"])
    assert summary["environment"]["allowed_set_by_argument"] == [vk_validation.LAYER_PATH_VARIABLE]
    command, kwargs = calls[0]
    assert "--require-validation" in command
    for flag, value in (("--display", "secondary"), ("--visible-seconds", "1.0"), ("--backdrop", "glass")):
        assert command[command.index(flag) + 1] == value
    assert kwargs["timeout"] == 1 + host_check.WAIT_S
    tool.main(argv[:-2])
    inherited = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert vk_validation.LAYER_PATH_VARIABLE in inherited["environment"]["contaminating_set"]


@pytest.mark.parametrize("tool_name", ["host_check", "composite_check"])
def test_required_validation_aborts_before_any_host_or_visible_window(tool_name, monkeypatch, tmp_path):
    import importlib
    from rendering import native
    from PySide6 import QtGui, QtQml, QtQuick

    tool = importlib.import_module(tool_name)
    core = SimpleNamespace(info={}, vulkan_instance=lambda **_k: {"ok": True, "validation_layer_loaded": False},
                           destroy_vulkan_instance=lambda: {"ok": True})
    monkeypatch.setattr(native, "load", lambda _p: core)
    monkeypatch.setattr(QtGui, "QGuiApplication", lambda _a: object())
    monkeypatch.setattr(QtQuick.QQuickWindow, "setGraphicsApi", lambda _api: None)
    monkeypatch.setattr(QtQml, "QQmlEngine", lambda: pytest.fail("a missing required layer must abort before QML"))
    args = SimpleNamespace(repo=str(ROOT), module_dir=str(tmp_path), api="vulkan", rounds=["translucent"],
                           out_dir=str(tmp_path), require_validation=True)
    result = tool.child(args)
    assert result["instance_created"] and result["instance_teardown"]["ok"]
    assert "no round ran" in result["error"] and "translucent" not in result


@pytest.mark.parametrize("tool_name", ["host_check", "composite_check"])
@pytest.mark.parametrize("failure", ["timeout", "exit"])
def test_native_harness_never_accepts_stale_or_failed_child_success(tool_name, failure, monkeypatch, tmp_path):
    import importlib
    import subprocess
    from tools import artifact_paths

    tool = importlib.import_module(tool_name)
    monkeypatch.setattr(artifact_paths, "evidence_dir", lambda *_a: tmp_path)
    path = tmp_path / "child_opengl.json"
    good = {"api": "opengl", "module_loaded": True, "rounds": ["translucent"], "translucent": {"pass": True}}
    path.write_text(json.dumps(good), encoding="utf-8")     # a prior run's success must be removed before launch

    def run(command, **kwargs):
        assert not path.exists(), "stale child success survived into a new run"
        path.write_text(json.dumps(good), encoding="utf-8")  # even current JSON cannot excuse a failed process
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return subprocess.CompletedProcess(command, 9, "", "native crash")

    monkeypatch.setattr(tool.subprocess, "run", run)
    tool.main(["--apis", "opengl", "--rounds", "translucent", "--display", "secondary", "--visible-seconds", "1"])
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert not summary["pass"]
    assert "child process failed" in " ".join(summary["verdicts"]["opengl"]["failed"])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows handle/USER/private-byte series; Linux judges fds, "
                    "threads and resident memory (tests/test_build_linux_native_process_measurements.py)")
def test_the_lifecycle_judges_the_core_against_qt_alone_on_the_same_api():
    def series(handles, users, trough, span):
        return {"handle_slope_per_cycle": handles, "user_object_slope_per_cycle": users,
                "private_trough_growth_mib": trough, "private_range_mib": span}

    # Round 2 (13 Nov), OpenGL: Qt's threaded render control keeps 2 handles and 1 USER object per cycle; ours the same.
    opengl_control = series(2.0, 1.0, 1.0, 8.0)
    assert all(v for k, v in host_check._against(series(2.0, 1.0, 0.5, 9.0), opengl_control).items()
               if k != "private_tolerance_mib")
    # Vulkan: the driver's 32/64 MiB blocks move private bytes by ~92 MiB in Qt alone; a 48 MiB trough step is noise.
    vulkan_control = series(3.0, 0.0, -20.0, 92.0)
    assert host_check._against(series(3.0, 0.0, 48.5, 180.0), vulkan_control)["private_bytes"] is True
    # Negative controls: a handle, a USER object or a trough growth beyond Qt alone's is ours and fails.
    assert host_check._against(series(3.0, 0.0, 0.0, 9.0), opengl_control)["handles"] is False
    assert host_check._against(series(2.0, 2.0, 0.0, 9.0), opengl_control)["user_objects"] is False
    assert host_check._against(series(3.0, 0.0, 150.0, 200.0), vulkan_control)["private_bytes"] is False
    quiet = series(0.0, 0.0, 0.0, 1.3)                                     # D3D11's Qt alone: 1.3 MiB of noise
    assert host_check._against(series(0.0, 0.0, 17.0, 20.0), quiet)["private_bytes"] is False   # the 16 MiB floor


def test_a_module_that_never_loaded_reports_that_alone():
    # Build round 1 (12 Nov): the module was not built, and the verdict also blamed validation and the teardown.
    unloaded = {"api": "vulkan", "rounds": ["hidden", "window"], "module_loaded": False, "instance_created": False,
                "error": "the module did not load: the native core is not built"}
    ok, reasons = host_check.api_verdict("vulkan", unloaded, require_validation=True)
    assert ok is False and reasons == ["vulkan: the module did not load: the native core is not built"]
    # A child that left no record at all says so, and nothing else.
    crashed = {"api": "opengl", "rounds": ["hidden"], "error": "the child process ended without a record (3)"}
    assert host_check.api_verdict("opengl", crashed, require_validation=True)[1] == [
        "opengl: the child process ended without a record (3)"]
    # A Vulkan instance that was not created: that reason alone, no validation or teardown verdict.
    no_instance = dict(unloaded, module_loaded=True, error="the Vulkan instance failed: vkCreateInstance: -9")
    assert host_check.api_verdict("vulkan", no_instance, require_validation=True)[1] == [
        "vulkan: the Vulkan instance failed: vkCreateInstance: -9"]


def test_a_round_that_lists_its_failures_is_reported_by_them():
    # N5.3: depth_clear failed on its cost alone and the verdict said it "did not run".
    record = {"api": "vulkan", "rounds": ["depth_clear"], "module_loaded": True, "instance_created": True,
              "depth_clear": {"pass": False, "failed": ["cost: 2x: the entry adds 0.03 ms"]}}
    ok, reasons = host_check.api_verdict("vulkan", record, require_validation=False)
    assert ok is False and "vulkan depth_clear: cost: 2x: the entry adds 0.03 ms" in reasons
    # Controls: failed checks still name themselves first; a round with neither still did not run.
    checked = dict(record, depth_clear={"pass": False, "checks": {"frames": False}, "failed": ["x"]})
    assert "vulkan depth_clear: frames" in host_check.api_verdict("vulkan", checked, False)[1]
    silent = dict(record, depth_clear={"pass": False})
    assert "vulkan depth_clear: did not run" in host_check.api_verdict("vulkan", silent, False)[1]


def test_the_validation_rule_excuses_only_qts_recorded_defects(monkeypatch):
    import vk_validation as validation

    def entry(eid, caller, count=1, message=""):
        return {"phase": "hidden", "source": "our_instance", "severity": "error", "id": eid, "message": message,
                "count": count, "stack": ["VkLayer_khronos_validation.dll+0x10", f"{caller}+0x20"]}

    excused = {"errors": 5, "entries": [entry("VUID-VkImageCreateInfo-initialLayout-12478", "Qt6Gui.dll", 5)]}
    assert validation.validation_summary(excused)["clean"] is False
    monkeypatch.delitem(validation.QT_DEFECTS, "A", raising=False)
    with_a_retired = validation.validation_summary(excused)
    assert with_a_retired["recorded_qt_defects_excused"] == {}
    assert with_a_retired["unexplained_errors"] == 5
    assert with_a_retired["clean"] is False
    # The same id from our own module, or a hazard C (never excused), is not clean; repeats are counted.
    ours = {"errors": 2, "entries": [entry("VUID-VkImageCreateInfo-initialLayout-12478", "_srpss_native_core.pyd", 2)]}
    assert validation.validation_summary(ours)["unexplained_errors"] == 2
    hazard = {"errors": 1, "entries": [entry("SYNC-HAZARD-READ-AFTER-WRITE", "Qt6Gui.dll", 1,
                                             "VK_ATTACHMENT_LOAD_OP_LOAD layout transition initiated by "
                                             "vkCmdPipelineBarrier")]}
    assert validation.validation_summary(hazard)["clean"] is False
    dropped = {"errors": 0, "entries": [], "entries_dropped": 1}
    assert validation.validation_summary(dropped)["clean"] is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows validation stacks (.dll/.pyd frames); Linux's own "
                    "stacks are tests/test_linux_native_vulkan_admission.py")
def test_the_injected_losss_fault_query_is_excused_only_in_the_lost_and_retry_phases():
    """Checkpoint audit 11: the core's fault query on a device the harness's injected loss left alive
    (VUID-vkGetDeviceFaultInfoEXT-device-07336) is excused, with its reason, only in device_loss_check's 'n36 lost' and
    'n36 retry' phases; anywhere else, or from another caller, it is counted."""
    import vk_validation as validation

    vuid = "VUID-vkGetDeviceFaultInfoEXT-device-07336"

    def messages(phase, caller="_srpss_native_core.pyd", count=2):
        return {"errors": count, "entries": [{"phase": phase, "source": "our_instance", "severity": "error", "id": vuid,
                                              "message": "device has not been found to be in a lost state",
                                              "count": count,
                                              "stack": ["VkLayer_khronos_validation.dll+0x10", f"{caller}+0x20"]}]}

    for phase in ("n36 lost", "n36 retry", "n36 mesh", "n36 window_lost", "n36 window_retry"):
        summary = validation.validation_summary(messages(phase))
        assert summary["clean"] is True and summary["recorded_qt_defects_excused"] == {"E": 2}
        assert summary["groups"][0]["excuse_reason"] == validation.HARNESS_ARTEFACTS["E"]
    # Counted everywhere else: the forced rounds, a real loss, a phase that merely contains the words, and from any
    # other caller (Qt's own query) even in the injected phases.
    for phase in ("n36 rebuild", "n36 scenes", "create", "hidden", "n36 lost again", "lost", "n36 window",
                  "window_lost", "n36 meshes"):
        assert validation.validation_summary(messages(phase))["unexplained_errors"] == 2, phase
    assert validation.validation_summary(messages("n36 lost", caller="Qt6Gui.dll"))["unexplained_errors"] == 2


NVIDIAS_OWN = {"phase": "rain dlss", "source": "our_instance", "severity": "error", "id": "SYNC-HAZARD-WRITE-AFTER-WRITE",
               "message": "vkCmdClearColorImage(): WRITE_AFTER_WRITE hazard detected.", "count": 10,
               "stack": ["nvngx_dlss.dll+0xc8d4b", "nvngx_dlss.dll+0xc8c8b", "_nvngx.dll+0xd8aa", "srpss_ngx.dll+0x2e00",
                         "_srpss_native_core.pyd+0x1ca9c2"],
               "objects": [{"type": 6, "handle": "0x1"}, {"type": 10, "handle": "0x2", "name": "nv.ngx.dlss.resource"}]}


@pytest.mark.parametrize("change", [
    {"objects": [{"type": 6, "handle": "0x1"}, {"type": 10, "handle": "0x2", "name": "srpss core mode motion"}]},
    {"objects": [*NVIDIAS_OWN["objects"], {"type": 10, "handle": "0x3", "name": "srpss core mode motion"}]},
    {"objects": [{"type": 6, "handle": "0x1"}, {"type": 10, "handle": "0x2"}]},
    {"objects": []},
    {"stack": NVIDIAS_OWN["stack"][3:]},
    {"stack": ["Qt6Gui.dll+0x1", *NVIDIAS_OWN["stack"]]},
    {"id": "SYNC-HAZARD-READ-AFTER-WRITE"},
], ids=["another_image", "one_of_ours_beside_it", "an_unnamed_image", "no_image", "the_core_called", "qt_called", "another_id"])
def test_nvidias_message_on_its_own_image_is_excused_and_nothing_of_that_id_with_it(change):
    """Under DLSS's light model NVIDIA's library breaks a synchronisation rule on an image it made itself. That one is
    excused; the same id on another image or from another caller counts, also where both come in one phase."""
    import vk_validation as validation

    own = validation.validation_summary({"errors": 10, "entries": [NVIDIAS_OWN]})
    assert own["clean"] is True and own["recorded_qt_defects_excused"] == {"N": 10}
    assert own["groups"][0]["excuse_reason"] == validation.LIBRARY_DEFECTS["N"]
    other = {**NVIDIAS_OWN, "count": 1, **change}
    assert validation.validation_summary({"errors": 1, "entries": [other]})["unexplained_errors"] == 1
    for entries in ([NVIDIAS_OWN, other], [other, NVIDIAS_OWN]):
        both = validation.validation_summary({"errors": 11, "entries": entries})
        assert both["unexplained_errors"] == 1 and both["recorded_qt_defects_excused"] == {"N": 10}


_CLEAR, _BARRIER = "vkCmdClearColorImage[nv.ngx.dlss.Evaluate]", "vkCmdPipelineBarrier[nv.ngx.dlss.Evaluate]"
_AT_THE_SUBMIT = ("vkQueueSubmit(): pSubmits[0].pCommandBuffers[0] WRITE_AFTER_WRITE hazard detected. {} (from VkCommandBuffer 0x1) writes to "
                  "VkImage 0x2[nv.ngx.dlss.resource], which was previously written during an image layout transition initiated by {}.")


@pytest.mark.parametrize("clear, barrier, counted", [
    (_CLEAR, _BARRIER, 0), ("vkCmdClearColorImage", _BARRIER, 1), (_CLEAR, "vkCmdPipelineBarrier", 1),
    ("vkCmdBeginRenderPass[srpss core]", _BARRIER, 1), (_CLEAR, "vkCmdPipelineBarrier[srpss core]", 1)])
def test_nvidias_message_at_the_submit_is_excused_only_where_both_commands_are_nvidias(clear, barrier, counted):
    """The same fault from one frame to the next is seen at the submit, which is Qt's: there the commands say whose it is."""
    import vk_validation as validation

    seen = {**NVIDIAS_OWN, "count": 1, "stack": ["Qt6Gui.dll+0x1", "Qt6Quick.dll+0x2"], "message": _AT_THE_SUBMIT.format(clear, barrier)}
    assert validation.validation_summary({"errors": 1, "entries": [seen]})["unexplained_errors"] == counted


def _upscale_record(**change) -> dict:
    import upscale_layer_check as check

    drawn = {scene: {"upscaled": check.FRAMES, "lifted": 0, "mean": 60.0, "moved": 1.0} for scene in check.SCENES}
    return {"scenes": drawn, "layer": {"loaded": True, "shader_accesses": True}, "teardown": {"ok": True},
            "model": {"wanted": "k", "asked": "k", "runs": "k"}, "validation": {"groups": [], "unexplained_errors": 0}, **change}


def test_the_upscalers_check_passes_only_what_was_drawn_and_seen():
    import upscale_layer_check as check

    group = {"id": "SYNC-HAZARD-READ-AFTER-WRITE", "phase": "ice transformer", "severity": "error", "count": 3,
             "caller_modules": ["_srpss_native_core.pyd"], "excused": False}
    seen = {"groups": [group], "unexplained_errors": 3}
    assert check.judged("transformer", _upscale_record()) == []
    assert check.judged("transformer", _upscale_record(validation={**seen, "groups": [{**group, "excused": True}],
                                                                   "unexplained_errors": 0})) == []
    for change in ({"validation": seen}, {"validation": {"groups": [], "unexplained_errors": 1}}, {"validation": {}},
                   {"layer": {"loaded": False, "shader_accesses": False}}, {"layer": {"loaded": True, "shader_accesses": False}},
                   {"scenes": {}}, {"scenes": {scene: {"upscaled": check.FRAMES, "lifted": 0, "mean": 60.0, "moved": 0.0}
                                               for scene in check.SCENES}}, {"teardown": {"ok": False}}, {"error": "RuntimeError: DLSS did not become ready"},
                   {"model": {"wanted": "k", "asked": "k", "runs": "library's own"}}):
        assert len(check.judged("transformer", _upscale_record(**change))) >= 1, change
    # Native is asked for no upscaler, so a scene that one drew is not Native's.
    assert check.judged("native", _upscale_record(model=None)) != []


def test_the_loaders_warnings_are_skipped_and_its_errors_counted():
    """Audit 13 Nov, low 1: a "Loader Message" group was skipped at any severity, so a loader error was never
    unexplained. Its warnings stay out (not validation findings); its errors count, even beside a warning."""
    import vk_validation as validation

    def loader(severity, count=1):
        return {"phase": "hidden", "source": "our_instance", "severity": severity, "id": "Loader Message",
                "message": "loader", "count": count, "stack": ["vulkan-1.dll+0x10"]}

    warnings_only = {"errors": 0, "warnings": 3, "entries": [loader("warning", 3)]}
    summary = validation.validation_summary(warnings_only)
    assert summary["clean"] is True and summary["warnings_total"] == 0
    # Named in the evidence as environmental (19 Dec: the registry lookup of a layer loaded by path), never counted.
    assert summary["groups"][0]["excused"] is True
    assert summary["groups"][0]["excuse_reason"] == validation.LOADER_WARNINGS
    assert summary["recorded_qt_defects_excused"] == {}
    an_error = {"errors": 2, "warnings": 0, "entries": [loader("error", 2)]}
    assert validation.validation_summary(an_error)["unexplained_errors"] == 2
    assert validation.validation_summary(an_error)["groups"][0]["excused"] is False
    # A warning first must not carry the error's group (and its count) out with it.
    both = {"errors": 1, "warnings": 1, "entries": [loader("warning"), loader("error")]}
    summary = validation.validation_summary(both)
    assert summary["unexplained_errors"] == 1 and summary["unexplained_warnings"] == 0 and summary["clean"] is False
