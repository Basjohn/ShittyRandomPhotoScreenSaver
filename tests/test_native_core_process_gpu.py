"""The native core over a process's whole life, in processes of its own: how one ends with the core's objects still open,
that NVIDIA's NGX is asked its one question about the graphics card once, ahead of the first window, that no upscaler
starts before the windows of a start have their devices, that a window's registry leaves no entry behind, and that what
Qt is excused for is counted where the call is ours.

Hidden only: no window is ever shown. Needs the built module (skipped where there is none).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not BUILT, reason=NOT_BUILT)

#: A process that ends itself (``os._exit``) hands every open object to the system. Far more than an end needs (well under
#: a second): only a process that never ends takes this long.
END_S = 30.0

_START = """
import json, os, sys, time
from rendering.quick import bootstrap
bootstrap.configure_quick_graphics(reason="test-process", backend="vulkan")
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickItem, QQuickWindow
app = QApplication([sys.argv[0]])
app.setQuitOnLastWindowClosed(False)
if bootstrap.start_quick_backend().api != "vulkan":
    print("skip: no Vulkan here", flush=True)
    os._exit(0)
core = bootstrap.native_core()
"""

_OPEN = {
    # The question to NGX that starts with the instance is still running.
    "nothing": "",
    # A frame drawn: the render thread, its device and Qt's own objects are all alive.
    "a hidden host": "host = core.hidden_host(64, 64); item = QQuickItem(); host.set_content(item); host.frames(2)",
    # The window's record owns its device.
    "a hosted window": "window = QQuickWindow(); host = core.attach_host(window)",
}


def _run(code: str) -> tuple[int | None, list[str]]:
    """The child's exit code (None: it never ended, and is ended here) and the lines it printed."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    child = subprocess.Popen([sys.executable, "-c", _START + code], cwd=ROOT, stdout=subprocess.PIPE, text=True,
                             creationflags=flags)
    try:
        out, _ = child.communicate(timeout=END_S)
        return child.returncode, out.splitlines()
    except subprocess.TimeoutExpired:
        for process in [*psutil.Process(child.pid).children(recursive=True), psutil.Process(child.pid)]:
            process.kill()                              # the interpreter stands under the venv's launcher
        out, _ = child.communicate(timeout=END_S)
        return None, out.splitlines()


def _skip_without_vulkan(lines: list[str]) -> None:
    if any(line.startswith("skip:") for line in lines):
        pytest.skip("this machine has no Vulkan start")


@pytest.mark.parametrize("left_open", list(_OPEN))
def test_a_process_ends_with_the_cores_objects_open(left_open):
    """The core's module state is never destroyed: Windows ends every other thread first and then runs the module's
    static destructors, so a hidden host closed there waited for ever for its render thread, and a window's device
    destroyed there crashed the process."""
    code, lines = _run(_OPEN[left_open] + '\nprint("open", flush=True)\nos._exit(0)\n')
    _skip_without_vulkan(lines)
    assert lines[-1:] == ["open"], lines
    assert code is not None, f"the process never ended with {left_open} open"
    assert code == 0, f"the process crashed at its end with {left_open} open ({code & 0xFFFFFFFF:#x})"


def test_ngx_is_asked_for_its_extensions_once_ahead_of_the_first_window():
    """NGX's answer never changes for a graphics card and takes about 0.6 s: asked at every device's creation, it held the
    GUI thread that long for the first two windows. It is asked from the instance's creation, off the GUI thread."""
    if not next(MODULE_DIR.glob("*srpss_ngx*"), None):
        pytest.skip("this module carries no NGX bridge")
    code, lines = _run("""
state = lambda: json.loads(core.module.upscale_state())["device_extension_questions"]
until = time.monotonic() + 20.0
while state() == 0 and time.monotonic() < until:
    time.sleep(0.01)
ahead = state()
windows = [QQuickWindow() for _ in range(3)]
hosts = [core.attach_host(window) for window in windows]
raw = [core.module.vulkan_device_facts(int(host.state()["device"]["vk_device"])) for host in hosts]
devices = [json.loads(facts) if isinstance(facts, str) else facts for facts in raw]
after, until = state(), time.monotonic() + 20.0
answer = lambda: core.upscale_availability(int(hosts[0].state()["device"]["physical_device"]))["dlss"]
while answer().get("pending") and time.monotonic() < until:
    app.processEvents()
    time.sleep(0.02)
print(json.dumps({"ahead": ahead, "after": after, "vendor": int(devices[0]["vendor_id"]), "dlss": answer(),
                  "extensions": [device["enabled_device_extensions"] for device in devices]}), flush=True)
os._exit(0)
""")
    _skip_without_vulkan(lines)
    assert lines, "the child said nothing"
    seen = json.loads(lines[-1])
    if seen["vendor"] != 0x10DE:
        assert seen["ahead"] == seen["after"] == 0       # NGX is NVIDIA's: no other card is asked about
        return
    assert seen["ahead"] == 1, "NGX was not asked before the first window"
    assert seen["after"] == 1, "a window's device asked NGX again"
    assert seen["extensions"][1:] == seen["extensions"][:1] * 2, "a later device was made with other extensions"
    asked = any(name.startswith("VK_NVX_") for name in seen["extensions"][0])
    if "driver lacks" in seen["dlss"]["why"]:            # NVIDIA's card on a driver that is not NVIDIA's (WSL2's)
        assert not seen["dlss"]["available"]
        pytest.skip(seen["dlss"]["why"])
    assert asked, "the device lacks what NGX asked for, and the core does not say so"


def test_a_driver_without_what_dlss_needs_is_told_and_dlss_never_starts():
    """NVIDIA's card on a driver that does not offer what NGX asks for (the control
    ``device_without_upscaler_extensions``): the device starts without it, and DLSS says what is missing instead of being
    started and failing somewhere inside NVIDIA's library. FSR asks for nothing and is there as ever."""
    if not next(MODULE_DIR.glob("*srpss_ngx*"), None):
        pytest.skip("this module carries no NGX bridge")
    code, lines = _run("""
known = core.module.stage_control("device_without_upscaler_extensions", True)
window = QQuickWindow()
host = core.attach_host(window)
facts = json.loads(core.module.vulkan_device_facts(int(host.state()["device"]["vk_device"])))
card = int(host.state()["device"]["physical_device"])
until = time.monotonic() + 20.0
while any(entry.get("pending") for entry in core.upscale_availability(card).values()) and time.monotonic() < until:
    app.processEvents()
    time.sleep(0.02)
print(json.dumps({"known": bool(known), "vendor": int(facts["vendor_id"]), "answers": core.upscale_availability(card),
                  "extensions": facts["enabled_device_extensions"]}), flush=True)
os._exit(0)
""")
    _skip_without_vulkan(lines)
    assert lines, "the child said nothing"
    seen = json.loads(lines[-1])
    assert seen["known"], "the module does not know the control"
    if seen["vendor"] != 0x10DE:
        pytest.skip("DLSS is asked for on NVIDIA's cards alone")
    dlss = seen["answers"]["dlss"]
    assert not dlss["available"] and not dlss.get("pending")
    assert "driver lacks" in dlss["why"] and "VK_NVX_" in dlss["why"]
    assert not any(name.startswith("VK_NVX_") for name in seen["extensions"])
    assert seen["answers"]["fsr"]["available"], seen["answers"]["fsr"]


def test_no_upscaler_starts_before_the_windows_of_a_start_have_their_devices():
    """NGX's first call takes about two seconds and a device made meanwhile waits for it: the second display of a start
    would come that much later. Asked with FSR, which any card has, by the same order."""
    code, lines = _run("""
core.module.upscale_prepare("fsr")
held = lambda: [entry["state"] for entry in json.loads(core.module.upscale_state())["devices"]]
windows, hosts, during = [QQuickWindow() for _ in range(2)], [], []
for window in windows:
    hosts.append(core.attach_host(window))
    card = int(hosts[-1].state()["device"]["physical_device"])
    during.append([len(held()), core.upscale_availability(card)["fsr"].get("pending", False)])
app.processEvents()
after, until = len(held()), time.monotonic() + 20.0
while core.upscale_availability(card)["fsr"].get("pending") and time.monotonic() < until:
    time.sleep(0.02)
print(json.dumps({"during": during, "after": after,
                  "answered": not core.upscale_availability(card)["fsr"].get("pending", False)}), flush=True)
os._exit(0)
""")
    _skip_without_vulkan(lines)
    assert lines, "the child said nothing"
    seen = json.loads(lines[-1])
    assert seen["during"] == [[0, True]] * 2, "an upscaler started while a window of the start had no device"
    assert seen["after"] == 2 and seen["answered"], "the upscalers did not start once the windows were made"


def test_a_windows_registry_leaves_no_entry_behind():
    """The core's table of windows held the entry of every window that had gone until another one was made."""
    code, lines = _run("""
import shiboken6
from PySide6.QtCore import QCoreApplication, QEvent
entries = lambda: core.composite_live()["window_registries"]
seen = [entries()]
host = core.hidden_host(64, 64)
item = QQuickItem()
host.set_content(item)
host.frames(2)
window = QQuickWindow()
shown = core.attach_host(window)
seen.append(entries())
shown.close()
shiboken6.delete(window)
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
seen.append(entries())
host.close()
QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
seen.append(entries())
print(json.dumps(seen), flush=True)
os._exit(0)
""")
    _skip_without_vulkan(lines)
    assert code == 0, lines
    assert json.loads(lines[-1]) == [0, 2, 1, 0]


#: What Qt's own debug filter hides, by id and by text (``vulkan_context.cpp`` excusedOfQt).
_QTS_TWO = [("VUID-VkDescriptorSetAllocateInfo-descriptorPool-00307", "the pool has no set left"),
            ("UNASSIGNED-a-name-of-ours", "Mapping an image with layout VK_IMAGE_LAYOUT_PREINITIALIZED can be undefined")]


def test_what_qt_is_excused_for_is_counted_where_the_call_is_ours():
    code, lines = _run(f"""
core.set_vulkan_phase("ours")
said = [core.module.validation_message(name, text) for name, text in {_QTS_TWO!r}]
told = core.destroy_vulkan_instance()
print(json.dumps([said, told.get("messages", {{}}).get("per_phase", {{}}).get("ours"), told.get("error")]), flush=True)
os._exit(0)
""")
    _skip_without_vulkan(lines)
    assert code == 0, lines
    said, counts, error = json.loads(lines[-1])
    assert said == [True, True] and error is None
    assert counts["errors"] >= len(_QTS_TWO) and counts["qt_known_false_positives"] == 0
