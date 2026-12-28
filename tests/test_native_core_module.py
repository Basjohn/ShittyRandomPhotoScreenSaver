"""The built native core, loaded through rendering.native (N2.1, N2.2). These tests need the compiled module, which only
GitHub builds: where ``release/native_module/_srpss_native_core.pyd`` is not in this checkout they skip and say so.
Hidden only: no window is ever shown (the hidden host renders through a render control)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from rendering import native
from rendering.native import loader, runtime_check
from tools import native_sdk_fetch as sdk

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, MODULE_FILE, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT

pytestmark = pytest.mark.skipif(
    not BUILT,
    reason=f"{NOT_BUILT} (only "
           "GitHub builds it: tools/build_runner.py --mode github --run --select native_module, by the lead)",
)


@pytest.fixture(scope="module")
def core():
    return native.load(MODULE_DIR)


def test_the_built_module_loads_for_this_processes_qt_and_abi(core):
    from PySide6.QtCore import qVersion

    assert core.qt_version == qVersion() == sdk.pinned_qt_version()
    assert core.abi == loader.EXPECTED_ABI == core.module.ABI
    assert core.module.QT_VERSION == core.qt_version and core.module.__version__ == core.version
    assert core.path.resolve() == MODULE_FILE.resolve()
    loaded = core.info["loaded_modules"]
    if sys.platform == "linux":                                   # the Qt the bound PySide6 maps, by SONAME
        from rendering.native.linux_runtime import bound_pyside_origins

        for soname, origin in bound_pyside_origins().items():
            assert Path(loaded[soname]).resolve() == origin.resolve(), soname
        return
    import PySide6

    for dll in ("Qt6Core.dll", "Qt6Gui.dll", "Qt6Qml.dll", "Qt6Quick.dll"):
        assert Path(loaded[dll]).resolve().parent == Path(PySide6.__file__).resolve().parent, dll


def _python_limits() -> dict[str, int]:
    """Every limit Python names: the ``MAX_*`` numbers of the modules a program and a record are declared with, and the
    scene's bucket."""
    from core.visualizer_engine import geometry_arena, native_schema
    from rendering.native import mode, scene_targets

    return {name: value for module in (mode, scene_targets, native_schema, geometry_arena)
            for name, value in vars(module).items()
            if isinstance(value, int) and (name.startswith("MAX_") or name == "SCENE_BUCKET")}


def test_every_limit_python_names_is_the_cores_own(core, monkeypatch):
    from rendering.native import mode

    limits = core.info["limits"]
    assert {"MAX_PASSES", "SCENE_BUCKET", "MAX_FIELDS", "MAX_FAMILIES"} <= set(limits)
    # Python names those it uses, each as the core has it.
    assert _python_limits().items() <= limits.items()
    # Controls: one changed in Python, and one that Python alone names, are both seen.
    with monkeypatch.context() as patch:
        patch.setattr(mode, "MAX_BATCHES", mode.MAX_BATCHES + 1)
        assert not _python_limits().items() <= limits.items()
    with monkeypatch.context() as patch:
        patch.setattr(mode, "MAX_NAMED_HERE_ALONE", 3, raising=False)
        assert not _python_limits().items() <= limits.items()


@pytest.mark.skipif(sys.platform != "win32", reason="the MSVC runtime rule reads a PE image; Linux's ELF rule is "
                                                    "tests/test_linux_native_core_loader.py")
def test_the_built_module_imports_no_stl_dll_and_a_runtime_new_enough(core):
    imports = runtime_check.read_imports(core.path)
    assert not [dll for dll in imports if dll.startswith(runtime_check.STL_PREFIX)]
    assert runtime_check.check_module(core.path, core.info["msc_full_ver"]) == []
    # The check before the import reads the linker's toolset from the file: the compiler's, for the built module.
    assert runtime_check.linker_toolset(core.path) == runtime_check.toolset_of(core.info["msc_full_ver"])
    assert runtime_check.check_file(core.path) == []
    assert {"qt6core.dll", "qt6quick.dll"} <= set(imports)        # the host entry really binds Qt Quick


def test_the_window_host_takes_a_quick_window_and_refuses_anything_else(core, qt_app):
    from PySide6.QtCore import QObject
    from PySide6.QtQuick import QQuickWindow
    import shiboken6

    window = QQuickWindow()                                       # never shown: no frame, no device
    plain = QObject()
    # The module's count is the process's: an earlier test's display keeps the process's one hidden host for the next
    # (``native_capture.claim_hidden_host``), so this test answers for the hosts it made, none left.
    before = core.live_hosts()
    try:
        host = core.attach_host(window)
        assert isinstance(host, native.WindowHost)
        state = host.state()
        assert state["kind"] == "window" and state["attached"] and state["driver"]["edges"] == 0
        host.detach()
        assert not host.state()["attached"] and host.state()["previous_driver"]["detach_requested"]
        host.attach()
        assert host.state()["attachments"] == 2
        host.close()
        with pytest.raises(RuntimeError, match="closed"):
            host.state()
        with pytest.raises(ValueError):
            core.attach_host(window, "hidden")
        with pytest.raises(TypeError):
            core.attach_host(plain)
        with pytest.raises(TypeError):
            core.module.host_attach("window", shiboken6.getCppPointer(plain)[0])
        with pytest.raises(ValueError):
            core.module.host_attach("swapchain", shiboken6.getCppPointer(window)[0])
        with pytest.raises(ValueError):
            core.module.host_attach("window", 0)
        with pytest.raises(ValueError):
            core.module.host_attach("hidden", shiboken6.getCppPointer(window)[0], 64, 64)
        assert core.live_hosts() == before
    finally:
        plain.deleteLater()
        window.deleteLater()


def test_a_composite_deleted_with_its_parent_leaves_the_handle_table(core, qt_app):
    """A composite item deleted with its parent item (a scene's root retired without the owner's ``destroy``) leaves the
    core's handle table: ``composite_live``'s handles return to where they were. Before, its entry stayed as a null
    pointer for the rest of the process. The handle then reads as gone, and its owner's late destroy is a no-op."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtQuick import QQuickItem
    import shiboken6

    before = core.composite_live()["handles"]
    root = QQuickItem()                                           # no window: nothing is drawn or shown
    parent = QQuickItem(root)
    kept = core.composite(root)
    composite = core.composite(parent)
    assert core.composite_live()["handles"] == before + 2
    shiboken6.delete(parent)                                      # the parent takes its composite with it
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert core.composite_live()["handles"] == before + 1
    with pytest.raises(RuntimeError, match="deleted with its parent"):
        composite.state()
    assert composite.destroy() is False
    # The control: a composite whose parent lives keeps its entry until its own destroy.
    assert isinstance(kept.state(), dict)
    assert kept.destroy() is True
    assert core.composite_live()["handles"] == before
    shiboken6.delete(root)


def test_a_backdrop_deleted_with_its_parent_leaves_the_handle_table(core, qt_app):
    """The backdrop's table, as the composites' (above): an item deleted with its parent item leaves it, so
    ``composite_live``'s ``backdrop_handles`` return to where they were; its owner's late destroy is a no-op."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtQuick import QQuickItem
    import shiboken6

    before = core.composite_live()["backdrop_handles"]
    root = QQuickItem()                                           # no window: nothing is built or shown
    parent = QQuickItem(root)
    kept = core.backdrop(root, parked=True)
    backdrop = core.backdrop(parent, parked=True)
    assert core.composite_live()["backdrop_handles"] == before + 2
    shiboken6.delete(parent)                                      # the parent takes its backdrop with it
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert core.composite_live()["backdrop_handles"] == before + 1
    with pytest.raises(RuntimeError, match="deleted with its parent"):
        backdrop.state()
    assert backdrop.destroy() is False
    # The control: a backdrop whose parent lives keeps its entry until its own destroy.
    assert isinstance(kept.state(), dict)
    assert kept.destroy() is True
    assert core.composite_live()["backdrop_handles"] == before
    shiboken6.delete(root)


def test_the_hidden_host_round_passes_on_opengl(tmp_path):
    """The harness's hidden round in its own process (Qt Quick's graphics API is process-wide): the frame edge on the
    render thread with no Python thread state, the probe against the conventions with its negative controls, detach,
    re-attach, close, and the GUI-thread negative control of the thread probe."""
    import subprocess

    record_path = tmp_path / "child.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "native" / "core" / "python" / "host_check.py"), "--child", "--api", "opengl",
         "--rounds", "hidden", "--repo", str(ROOT), "--module-dir", str(MODULE_DIR), "--out-dir", str(tmp_path),
         "--child-json", str(record_path)],
        capture_output=True, text=True, timeout=600, cwd=str(ROOT))
    assert proc.returncode == 0, proc.stderr[-2000:]
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert not record.get("error"), record.get("error")
    hidden = record["hidden"]
    assert hidden["pass"], {k: v for k, v in hidden.get("checks", {}).items() if not v} or hidden.get("error")
    assert record["live_hosts_at_end"] == 0


def test_the_hidden_host_round_passes_on_vulkan_and_names_its_device(tmp_path):
    """The hidden round on Vulkan (8.3, ABI 62: its frames start cleared there too), and the core's device logged once
    as it is chosen: name, type, Vulkan and driver version, vendor and device ids (Linux_Plan's [VULKAN_DEVICE])."""
    import os
    import re
    import subprocess

    record_path = tmp_path / "child.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "native" / "core" / "python" / "host_check.py"), "--child", "--api", "vulkan",
         "--rounds", "hidden", "--repo", str(ROOT), "--module-dir", str(MODULE_DIR), "--out-dir", str(tmp_path),
         "--child-json", str(record_path)],
        capture_output=True, text=True, timeout=600, cwd=str(ROOT),
        env={**os.environ, "QT_FORCE_STDERR_LOGGING": "1"})
    assert proc.returncode == 0, proc.stderr[-2000:]
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert not record.get("error"), record.get("error")
    hidden = record["hidden"]
    assert hidden["pass"], {k: v for k, v in hidden.get("checks", {}).items() if not v} or hidden.get("error")
    assert record["live_hosts_at_end"] == 0
    assert (record.get("instance_teardown") or {}).get("ok") is True
    lines = re.findall(
        r"\[VULKAN_DEVICE\] .+ \((?:discrete GPU|integrated GPU|virtual GPU|CPU|other)\), Vulkan \d+\.\d+\.\d+, "
        r"driver .+ \(0x[0-9a-f]{8}\), vendor 0x[0-9a-f]{4} device 0x[0-9a-f]{4}", proc.stderr)
    assert lines, proc.stderr[-2000:]


def test_the_composite_rounds_pass_on_opengl(tmp_path):
    """N2.4's harness, its hidden rounds in their own process: texels one to one under pixel shift, CUSTOM scale and
    quarter turns, plan 1C.4's clip contract on the native item in every display style, overflow held to the display
    rect, each with its negative controls; nothing of the core's left at the end."""
    import subprocess

    record_path = tmp_path / "child.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "native" / "core" / "python" / "composite_check.py"), "--child", "--api", "opengl",
         "--rounds", "texels", "contract", "overflow", "--repo", str(ROOT), "--module-dir", str(MODULE_DIR),
         "--out-dir", str(tmp_path), "--child-json", str(record_path)],
        capture_output=True, text=True, timeout=900, cwd=str(ROOT))
    assert proc.returncode == 0, proc.stderr[-2000:]
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert not record.get("error"), record.get("error")
    for name in ("texels", "contract", "overflow"):
        entry = record[name]
        assert entry["pass"], {k: v for k, v in entry.get("checks", {}).items() if not v} or entry.get("error")
    assert record["live_hosts_at_end"] == 0
    # Every count composite_live reports (N2.5 added the Spectrum sources and their QRhi objects) is back to zero.
    live = record["composites_at_end"]
    assert {"items", "surfaces", "surface_resources", "handles", "spectrum_sources", "spectrum_resources"} <= set(live)
    assert all(value == 0 for value in live.values()), live


def test_the_import_check_passes_the_built_module(core, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native" / "core" / "python"))
    monkeypatch.delitem(sys.modules, "import_check", raising=False)
    import import_check

    try:
        assert import_check.main(["--module-dir", str(MODULE_DIR), "--expect-qt", core.qt_version,
                                  "--json", str(tmp_path / "report.json")]) == 0
        report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
        assert report["ok"] and report["runtime_info"]["abi"] == loader.EXPECTED_ABI
    finally:
        sys.modules.pop("import_check", None)


def test_a_validation_on_opengl_frame_logs_no_gl_errors(tmp_path):
    """N5.2h (found by N5.6): Qt 6.12.0's OpenGL backend set sampler state on the multisampled textures the core's
    resolves read per sample (GL_INVALID_ENUM at each texture's first bind). post_stage_check's gl_errors round in its
    own process on a debug context: every control-free case at one and four samples, the driver's log after each frame
    holds no error. The negative control is the module before gl_sampler_state.cpp (f475358aa): eb_4x logs 20."""
    import subprocess

    record_path = tmp_path / "child.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "native" / "core" / "python" / "post_stage_check.py"), "--child", "--api",
         "opengl", "--rounds", "gl_errors", "--repo", str(ROOT), "--module-dir", str(MODULE_DIR), "--out-dir",
         str(tmp_path), "--child-json", str(record_path)],
        capture_output=True, text=True, timeout=600, cwd=str(ROOT))
    assert proc.returncode == 0, proc.stderr[-2000:]
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert not record.get("error"), record.get("error")
    entry = record["gl_errors"]
    assert any(case["samples"] > 1 for case in entry.get("cases", {}).values()), entry
    messages = {name: case["messages"] for name, case in (entry.get("cases") or {}).items() if case["messages"]}
    assert entry["pass"], {"checks": entry.get("checks"), "error": entry.get("error"), "messages": messages}
