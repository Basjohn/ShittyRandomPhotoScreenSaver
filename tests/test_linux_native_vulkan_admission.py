"""Linux-only GPU-free consumer controls; actual native surface/loss proof remains a separate gate."""
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native/core/python"))
import vk_validation as validation  # noqa: E402


def message(caller, *, phase="n36 window_lost", eid="VUID-vkGetDeviceFaultInfoEXT-device-07336", text=""):
    return {"errors": 1, "entries": [{"severity": "error", "source": "our_instance", "phase": phase,
                                     "id": eid, "message": text, "thread": "render (tid 12)",
                                     "stack": ["libvulkan.so.1.3.9+0x1", "libVkLayer_khronos_validation.so+0x2",
                                               f"{caller}+0x3"]}]}


def test_linux_validation_retains_origins_and_limits_the_existing_injected_fault_excuse():
    summary = validation.validation_summary(message("_srpss_native_core.abi3.so"))
    assert summary["clean"] and summary["recorded_qt_defects_excused"] == {"E": 1}
    assert summary["groups"][0]["caller_modules"] == ["_srpss_native_core.abi3.so"]
    for caller, phase in (("_srpss_native_core.abi3.so", "n36 window_lost again"),
                          ("_srpss_native_core_fake.abi3.so", "n36 window_lost"),
                          ("libQt6Gui.so.6.44.2", "n36 window_lost"), ("unresolved@0x3", "n36 window_lost")):
        assert validation.validation_summary(message(caller, phase=phase))["unexplained_errors"] == 1


@pytest.mark.parametrize("caller,known", [("libQt6Gui.so.6", True), ("libQt6Gui.so.6.44.2", True),
                                          ("libQt6Gui.so.6.bad", False), ("foreign_libQt6Gui.so.6", False)])
def test_linux_qt_basename_recognition_does_not_broaden_defect_or_phase_rules(caller, known):
    text = "vkCmdBeginRenderPass oldLayout VK_IMAGE_LAYOUT_UNDEFINED attachment storeOp"
    recorded = message(caller, phase="hidden discard", eid="SYNC-HAZARD-WRITE-AFTER-WRITE", text=text)
    assert validation.validation_summary(recorded)["clean"] is known
    recorded["entries"][0]["phase"] = "ordinary rendering"
    assert validation.validation_summary(recorded)["clean"] is False


def test_linux_loader_lookalikes_are_not_removed_from_the_caller_chain():
    recorded = message("_srpss_native_core.abi3.so")
    recorded["entries"][0]["stack"].insert(2, "libvulkan.so.1.foreign+0x8")
    summary = validation.validation_summary(recorded)
    assert summary["groups"][0]["caller_modules"][0] == "libvulkan.so.1.foreign"
    assert summary["unexplained_errors"] == 1


def test_linux_bootstrap_installs_graphics_error_receiver_before_native_attach(monkeypatch, qt_app):
    from PySide6.QtQuick import QQuickWindow
    import shiboken6
    from engine import runtime_destruction
    from rendering.quick import bootstrap

    calls = []
    host = SimpleNamespace(handle=31, close=lambda: calls.append("closed"), state=lambda: {})

    def attach(window):
        window.sceneGraphError.emit(QQuickWindow.ContextNotAvailable, "surface generation refused")
        return host

    owner = bootstrap._BackendOwner()
    owner.backend = bootstrap.QuickBackend("vulkan", "vulkan")
    owner.core = SimpleNamespace(attach_host=attach)
    monkeypatch.setattr(bootstrap, "_owner", owner)
    monkeypatch.setattr(bootstrap, "_admit_gpu_pass_timing", lambda *args: None)
    monkeypatch.setattr(runtime_destruction, "request_application_quit", lambda reason: calls.append(reason))
    window = QQuickWindow()  # never created, shown or rendered; the native attach here is an explicit stand-in
    try:
        assert bootstrap.host_quick_window(window) is host
        assert calls == ["quick_backend_vulkan_scene_graph_error"]
    finally:
        shiboken6.delete(window)
    assert calls[-1] == "closed"
