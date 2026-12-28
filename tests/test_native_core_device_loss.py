"""N3.6's device-loss rebuild ("N3.6 Lifetime"; native/core/src/host_adapter.cpp,
vulkan_context.cpp; rendering/native/hosts.py; native/core/python/device_loss_check.py), the parts that need no built
module: the harness's judges against records with one fact changed, the order of the hidden host's lost path and the
window record's guards read from the source (each reading with its negative control in the test), and the Python face.
The built module's run is device_loss_check.py itself.
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
sys.path.insert(0, str(CORE / "python"))

import device_loss_check as dlc  # noqa: E402

from tests.native_core_sources import core_source

OLD, NEW = "1111", "2222"


def _warm_scene(states):
    import numpy as np
    pending = iter(states)
    current = [next(pending)]
    calls = []

    def read():
        calls.append("read")
        current[0] = next(pending)
        return np.full((2, 2, 4), current[0][1], dtype=np.uint8)

    scene = SimpleNamespace(mode=SimpleNamespace(state=lambda: current[0][0],
                                                update=lambda: calls.append("update")), read=read)
    return scene, np.full((2, 2, 4), current[0][1], dtype=np.uint8), calls


def test_loss_fixture_advances_explicit_warming_without_publishing():
    scene, image, calls = _warm_scene([
        ({"last_reason": "warming: pipeline", "draws": 0, "warm": {"build_units": 1}}, 0),
        ({"last_reason": "", "draws": 1, "warm": {"build_units": 1}}, 123),
    ])
    drawn, observations = dlc.complete_fixture_warming(scene, image)
    assert calls == ["update", "read"] and drawn[..., :3].max() == 123
    assert [item["draws"] for item in observations] == [0, 1]


def test_loss_fixture_keeps_black_nonwarming_output_as_a_failed_draw():
    scene, image, calls = _warm_scene([({"last_reason": "waiting for missing textures", "draws": 0}, 0)])
    drawn, _observations = dlc.complete_fixture_warming(scene, image)
    assert not calls and drawn is image and drawn[..., :3].max() == 0


def test_loss_fixture_waits_by_the_clock_for_a_unit_its_thread_still_compiles():
    busy = ({"last_reason": "warming: pipeline", "draws": 0, "warm": {"build_units": 1, "units_pending": 1}}, 0)
    drawn = ({"last_reason": "", "draws": 1, "warm": {"build_units": 1, "units_pending": 0}}, 123)
    scene, image, calls = _warm_scene([busy] * 20 + [drawn])      # far more frames than the build has units
    image, observations = dlc.complete_fixture_warming(scene, image)
    assert image[..., :3].max() == 123 and calls.count("read") == 20
    assert [item["draws"] for item in observations] == [1]


def test_loss_fixture_gives_up_on_a_unit_that_stays_pending(monkeypatch):
    import host_check

    monkeypatch.setattr(host_check, "SETTLE_S", 0.02)
    stuck = ({"last_reason": "warming: stuck", "draws": 0, "warm": {"build_units": 1, "units_pending": 1}}, 0)
    scene, image, _calls = _warm_scene([stuck] * 200)
    with pytest.raises(RuntimeError, match="did not complete"):
        dlc.complete_fixture_warming(scene, image)


def test_loss_fixture_never_waits_forever_for_pipeline_warming():
    state = ({"last_reason": "warming: stuck", "draws": 0, "warm": {"build_units": 1}}, 0)
    scene, image, _calls = _warm_scene([state] * 4)
    with pytest.raises(RuntimeError, match="did not complete"):
        dlc.complete_fixture_warming(scene, image)


def test_loss_fixture_refuses_unbounded_reported_warmup():
    scene, image, calls = _warm_scene([
        ({"last_reason": "warming: corrupt", "warm": {"build_units": 10**9}}, 0)])
    with pytest.raises(RuntimeError, match="invalid/unbounded"):
        dlc.complete_fixture_warming(scene, image)
    assert not calls


def _stop(told: bool, save: str = "nothing to save: the job QRhi built no pipeline") -> str:
    return "job service stopped: " + json.dumps({"thread_started": True, "told_device_lost": told, "device_lost": told,
                                                 "pipeline_cache_save": {"save": save}})


TEARDOWN = [_stop(False), "vkDeviceWaitIdle: VK_SUCCESS", "vkDestroyDevice", "resetDeviceFunctions"]
LOST_TEARDOWN = [_stop(True, "skipped: the device was lost")] + TEARDOWN[1:]
#: Audit 11 L1: the core's wrappers on the old QRhi before and right after its invalidation.
WRAPPERS = {"core_wrappers_live_before": 12, "core_wrappers_live_after_invalidation": 0}


def _vulkan_swap():
    loss = {"reason": "forced", "qrhi_recreated": True, "invalidated_on_render_thread": True,
            "invalidated_on_gui_thread": False, "old_device": OLD, "new_device": NEW, "device_swapped": True,
            "qrhi_device_before": OLD, "qrhi_device": NEW, "rebuilt_on_new_device": True,
            "lost_device_teardown": list(TEARDOWN), **WRAPPERS}
    state = {"lost_device_alive": False, "vulkan_live_devices": 1, "device_alive": True, "device": {"vk_device": NEW, "queues": 2}}
    return loss, state


def _vulkan_lost():
    """M1: a loss Qt's own QRhi reported (the injected submit)."""
    loss, state = _vulkan_swap()
    loss.update(reason="lost", qrhi_lost=True, fault={"queried": True, "counts_result": 0},
                lost_device_teardown=list(LOST_TEARDOWN))
    state["device"]["device_fault"] = True
    return loss, state


def _vulkan_control():
    loss = {"reason": "forced", "qrhi_recreated": True, "invalidated_on_render_thread": True,
            "invalidated_on_gui_thread": False, "device_swapped": False, "qrhi_device_before": OLD,
            "qrhi_device": OLD, "rebuilt_on_new_device": False, **WRAPPERS}
    state = {"lost_device_alive": False, "vulkan_live_devices": 1, "device_alive": True, "device": {"vk_device": OLD, "queues": 2}}
    return loss, state


def _opengl():
    loss = {"reason": "forced", "qrhi_recreated": True, "invalidated_on_render_thread": True,
            "invalidated_on_gui_thread": False, "qrhi_device_before": "0", "qrhi_device": "0", **WRAPPERS}
    return loss, {"lost_device_alive": False, "device_alive": False}


CASES = {"vulkan_swap": (_vulkan_swap, True, True, "forced"), "vulkan_control": (_vulkan_control, True, False, "forced"),
         "opengl": (_opengl, False, True, "forced"), "vulkan_lost": (_vulkan_lost, True, True, "lost")}

#: One fact changed per control, and the check that must fail for it.
CONTROLS = {
    "vulkan_lost": [
        ("loss", "reason", "forced", "lost_reported_by_qrhi"),
        ("loss", "qrhi_lost", False, "lost_reported_by_qrhi"),             # Qt's QRhi never saw the loss
        ("loss", "fault", None, "fault_reported"),                         # no VK_EXT_device_fault report
        ("loss", "lost_device_teardown", list(TEARDOWN), "job_service_told_whether_the_device_was_lost"),
        ("loss", "lost_device_teardown", [_stop(True)] + TEARDOWN[1:],     # told, and yet the lost cache saved
         "job_service_told_whether_the_device_was_lost"),
        ("loss", "core_wrappers_live_after_invalidation", 2, "no_core_wrapper_outlives_the_invalidation"),
    ],
    "vulkan_swap": [
        ("loss", "core_wrappers_live_after_invalidation", 3, "no_core_wrapper_outlives_the_invalidation"),
        ("loss", "core_wrappers_live_before", 0, "no_core_wrapper_outlives_the_invalidation"),   # nothing counted
        ("loss", "lost_device_teardown", list(LOST_TEARDOWN), "job_service_told_whether_the_device_was_lost"),
        ("loss", "qrhi_device", OLD, "qrhi_rebuilt_on_new_device"),        # Qt re-adopted the lost device
        ("loss", "rebuilt_on_new_device", False, "qrhi_rebuilt_on_new_device"),
        ("loss", "new_device", OLD, "device_swapped"),
        ("loss", "device_swapped", False, "device_swapped"),
        ("loss", "invalidated_on_render_thread", False, "invalidated_on_render_thread"),
        ("loss", "invalidated_on_gui_thread", True, "invalidated_on_render_thread"),
        ("loss", "lost_device_teardown", TEARDOWN[:2], "lost_device_destroyed"),
        ("loss", "reason", "lost", "forced"),
        ("loss", "error", "no new device", "qrhi_recreated"),
        ("loss", "qrhi_device_before", NEW, "qrhi_before_on_old_device"),
        ("state", "vulkan_live_devices", 2, "one_device_live"),             # the lost device leaked
        ("state", "lost_device_alive", True, "no_lost_device_left"),
        ("state", "device", {"vk_device": OLD}, "host_reports_new_device"),
    ],
    "vulkan_control": [
        ("loss", "qrhi_device", NEW, "qrhi_rebuilt_on_same_device"),
        ("loss", "device_swapped", True, "device_kept"),
        ("loss", "lost_device_teardown", TEARDOWN, "device_kept"),
        ("state", "vulkan_live_devices", 0, "one_device_live"),
    ],
    "opengl": [
        ("loss", "device_swapped", True, "no_device_of_ours"),
        ("state", "device_alive", True, "no_device_of_ours"),
        ("loss", "qrhi_recreated", False, "qrhi_recreated"),
    ],
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_rebuilt_loss_passes_and_each_changed_fact_fails_its_check(case):
    make, vulkan, swap, reason = CASES[case]
    loss, state = make()
    checks = dlc.judge_loss(loss, state, vulkan=vulkan, swap=swap, reason=reason)
    assert checks and all(checks.values()), checks
    for where, key, value, check in CONTROLS[case]:
        bad_loss, bad_state = copy.deepcopy(loss), copy.deepcopy(state)
        target = bad_loss if where == "loss" else bad_state
        if value is None:
            target.pop(key, None)
        else:
            target[key] = value
        bad = dlc.judge_loss(bad_loss, bad_state, vulkan=vulkan, swap=swap, reason=reason)
        assert bad[check] is False, (where, key, value, check)


def _retry():
    loss, state = _vulkan_lost()
    failures = ["vkCreateDevice: VkResult -3 (forced by the harness)"] * dlc.RETRY_FAILURES
    loss.update(replacement_attempts=dlc.RETRY_FAILURES + 1, replacement_failures=failures, device_already_lost=True,
                replacement_pending=False)
    state["replacement_pending"] = False
    refused = [f"no new device after the loss (lost): no new device: {f}; the next frame tries again" for f in failures]
    return loss, state, refused


def test_the_retry_round_needs_each_refused_frame_and_the_replacement_made_at_last():
    loss, state, refused = _retry()
    checks = dlc.judge_retry(loss, state, refused, 0)
    assert checks and all(checks.values()), checks
    assert all(dlc.judge_loss(loss, state, vulkan=True, swap=True, reason="lost").values())
    # Negative controls: one frame drawn on the lost device (a refusal missing), the replacement never made, the fault
    # logged again at a retry, failures still to come, the host still pending.
    assert dlc.judge_retry(loss, state, refused[:-1], 0)["frames_refused_until_replaced"] is False
    for key, value, check in (("device_swapped", False, "replacement_retried_until_made"),
                              ("replacement_attempts", 1, "replacement_retried_until_made"),
                              ("replacement_pending", True, "replacement_retried_until_made"),
                              ("device_already_lost", None, "fault_not_reported_again")):
        bad = copy.deepcopy(loss)
        if value is None:
            bad.pop(key)
        else:
            bad[key] = value
        assert dlc.judge_retry(bad, state, refused, 0)[check] is False, (key, check)
    assert dlc.judge_retry(loss, state, refused, 1)["host_not_pending"] is False
    assert dlc.judge_retry(loss, dict(state, replacement_pending=True), refused, 0)["host_not_pending"] is False


def test_the_resend_must_go_through_the_rebuilt_devices_one_job_service():
    good = {"services": [{"label": f"device {NEW}", "published": 2.0, "backend": {"uploads": 2.0}}]}
    assert dlc.resent_through_jobs(good, NEW, 2)
    assert not dlc.resent_through_jobs(good, OLD, 2)                              # the old device's service
    assert not dlc.resent_through_jobs(good, NEW, 3)                              # an image not uploaded
    two = {"services": good["services"] + [{"label": f"device {OLD}", "published": 0.0, "backend": {}}]}
    assert not dlc.resent_through_jobs(two, NEW, 2)                               # the lost device's left running
    assert not dlc.resent_through_jobs({"services": []}, NEW, 2)
    assert not dlc.resent_through_jobs(good, None, 2)


def test_a_lost_devices_teardown_stops_its_job_service_before_the_device():
    assert dlc.teardown_ok(TEARDOWN) and dlc.teardown_ok(TEARDOWN[1:])
    assert not dlc.teardown_ok(TEARDOWN[1:] + TEARDOWN[:1])        # the job service stopped after the device went
    assert not dlc.teardown_ok(TEARDOWN[:-1])
    assert not dlc.teardown_ok([TEARDOWN[0], "vkDestroyDevice", "resetDeviceFunctions"])
    assert not dlc.teardown_ok([])


def mix_owners(spec) -> set[str]:
    """The owners the M3 program crosses a loss with (checkpoint audit 11 M3), read from its declaration."""
    from rendering.native.mode import BloomStep, CompositeStep, ComputePass, ModePass

    found = set()
    if spec.images or spec.buffers:
        if any(isinstance(p, ComputePass) for p in spec.passes):
            found.add("storage_and_compute")
    if any(getattr(t, "depth", False) for t in spec.targets):
        found.add("scene_target_with_depth")
    if spec.meshes and any(isinstance(p, ModePass) and p.geometry is not None and p.geometry.mesh for p in spec.passes):
        found.add("mesh")
    if any(isinstance(p, BloomStep) for p in spec.passes):
        found.add("bloom")
    if any(isinstance(p, CompositeStep) for p in spec.passes):
        found.add("composite")
    return found


MIX_OWNERS = {"storage_and_compute", "scene_target_with_depth", "mesh", "bloom", "composite"}


def test_the_m3_program_holds_every_owner_the_crossfade_round_never_crossed_a_loss_with():
    from dataclasses import replace

    from rendering.native.mode import BloomStep

    packs = {name: b"pack" for name in ("field.comp", "sample.frag", "box.vert", "box.frag")}
    spec = dlc.mix_spec(packs, "vulkan")
    assert mix_owners(spec) == MIX_OWNERS
    assert set(dlc.SCENES) == {"program", "spectrum", "background", "transition"}   # transition: N5.2c audit (1)
    # Negative controls: the program without its bloom step, and without its mesh.
    no_bloom = replace(spec, passes=tuple(p for p in spec.passes if not isinstance(p, BloomStep)))
    assert mix_owners(no_bloom) == MIX_OWNERS - {"bloom"}
    assert mix_owners(replace(spec, meshes=())) == MIX_OWNERS - {"mesh"}


# ------------------------------------------------------------------------------------------- the source's order


def _body(source: str, signature: str) -> str:
    start = source.index(signature)
    open_brace = source.index("{", start)
    depth = 0
    for index in range(open_brace, len(source)):
        depth += {"{": 1, "}": -1}.get(source[index], 0)
        if depth == 0:
            return source[open_brace:index + 1]
    raise ValueError(f"{signature} has no closing brace")


#: The hidden host's lost path, in Qt's threaded loop's order: Qt Quick's target and scene graph go while the old QRhi
#: lives (the invalidation's slot gives the new device), then Qt's QRhi, then the lost device, then Qt's QRhi again.
RECOVER_ORDER = ("target.reset();", "control->invalidate();", "resetRhi(", "lostDevice->destroy()",
                 "initializeControl()", "createColorTarget(")


def recover_order_problems(body: str) -> list[str]:
    positions = [body.find(step) for step in RECOVER_ORDER]
    missing = [step for step, at in zip(RECOVER_ORDER, positions) if at < 0]
    if missing:
        return [f"missing {', '.join(missing)}"]
    return [f"{a} after {b}" for (a, pa), (b, pb) in zip(zip(RECOVER_ORDER, positions),
                                                         zip(RECOVER_ORDER[1:], positions[1:])) if pa > pb]


def test_the_hidden_hosts_lost_path_destroys_the_device_only_after_qts_qrhi_on_it():
    source = core_source("host_adapter.cpp")
    body = _body(source, "bool recover(const QString &reason, QString *error)")
    assert recover_order_problems(body) == []
    # Negative control: the lost device destroyed while Qt's QRhi still runs on it.
    early = body.replace("control->invalidate();", "lostDevice->destroy(); control->invalidate();", 1)
    early = early.replace("if (lostDevice) {\n            loss.insert(QStringLiteral(\"lost_device_teardown\"), "
                          "stringsJson(lostDevice->destroy()));", "if (lostDevice) {", 1)
    assert early != body and recover_order_problems(early)


def window_slot_problems(source: str) -> list[str]:
    """The window record's slots: the replacement only for a QRhi that reports its device lost, direct (the render
    thread, before Qt's next QRhi), and the lost device destroyed at the next initialisation, never in the invalidation."""
    problems = []
    invalidated = re.search(r"connect\(window, &QQuickWindow::sceneGraphInvalidated, window, \[weak, window\]\(\) \{"
                            r"(.*?)\}, Qt::DirectConnection\);", source, re.S)
    initialized = re.search(r"connect\(window, &QQuickWindow::sceneGraphInitialized, window, \[weak, window\]\(\) \{"
                            r"(.*?)\}, Qt::DirectConnection\);", source, re.S)
    if not invalidated or not initialized:
        return ["the window record's direct slots are missing"]
    if not re.search(r"if \(!r \|\| !rhi \|\| !rhi->isDeviceLost\(\)\)\s*return;", invalidated.group(1)):
        problems.append("an ordinary invalidation would replace the device")
    if "replaceDevice(" not in invalidated.group(1):
        problems.append("the invalidation gives no new device")
    if "->destroy()" in invalidated.group(1):
        problems.append("the invalidation destroys a device under Qt's live QRhi")
    if "lostDevice->destroy()" not in initialized.group(1):
        problems.append("the lost device is never destroyed")
    return problems


def test_the_window_record_replaces_only_a_lost_device_and_destroys_it_after_qts_rebuild():
    source = core_source("host_adapter.cpp")
    assert window_slot_problems(source) == []
    unguarded = source.replace("if (!r || !rhi || !rhi->isDeviceLost())", "if (!r || !rhi)", 1)
    assert unguarded != source and window_slot_problems(unguarded)
    slot = source.index("QObject::connect(window, &QQuickWindow::sceneGraphInvalidated")
    locked = source.index("            QMutexLocker lock(&r->mutex);\n", slot) + len("            QMutexLocker lock(&r->mutex);\n")
    early = source[:locked] + "            r->device->destroy();\n" + source[locked:]
    assert early != source and window_slot_problems(early)


def pending_problems(body: str) -> list[str]:
    """Audit 11 M2: a replacement that could not be made leaves recover() before Qt's QRhi is made again (the lost
    device is never handed to Qt), and the next frame's recover() retries it."""
    problems = []
    pending, initialize = body.find("if (replacementPending) {"), body.find("initializeControl()")
    if pending < 0 or initialize < 0 or pending > initialize or "return false;" not in body[pending:initialize]:
        problems.append("Qt's QRhi is made again on a device that could not be replaced")
    retry = re.search(r"\} else \{(.*?)\n        \}", body, re.S)
    if retry is None or "replaceDevice(" not in retry.group(1):
        problems.append("the next frame does not retry the replacement")
    return problems


def test_a_failed_replacement_is_retried_and_the_lost_device_never_handed_to_qt_again():
    source = core_source("host_adapter.cpp")
    body = _body(source, "bool recover(const QString &reason, QString *error)")
    assert pending_problems(body) == []
    frames = _body(source, "bool HiddenHost::renderFrames(")
    assert "s.replacementPending ||" in frames                    # a pending replacement is retried at the next frame
    # Negative controls: the pending exit removed (Qt's QRhi made on the lost device), and no retry branch.
    stays = body.replace("            listLoss();\n            *error = QStringLiteral(\"no new device", "            "
                         "*error = QStringLiteral(\"no new device", 1).replace(
        "the next frame tries again\")\n                         .arg(reason, loss.value(QStringLiteral(\"error\"))"
        ".toString());\n            return false;", "the next frame tries again\");", 1)
    assert stays != body and pending_problems(stays)
    no_retry = body.replace("replaceDevice(window, reallyLost, &device, &lostDevice, &loss",
                            "retryDisabled(window, reallyLost, &device, &lostDevice, &loss")
    assert no_retry != body and pending_problems(no_retry)


def lost_mark_problems(vulkan: str, host: str) -> list[str]:
    """Audit 11 L2 and M2: a lost device's job service is told before its stop; the fault is read once per device."""
    problems = []
    destroy = _body(vulkan, "QStringList VulkanDevice::destroy()")
    told, stop = destroy.find("m_jobs->deviceWasLost();"), destroy.find("m_jobs->stop();")
    if told < 0 or stop < 0 or told > stop:
        problems.append("the job service is not told before its stop")
    replace_body = _body(host, "bool replaceDevice(QQuickWindow *window, bool reallyLost")
    mark, fault = replace_body.find("->markLost()"), replace_body.find("->faultReport()")
    if mark < 0 or fault < 0 or mark > fault:
        problems.append("the fault is read on every attempt")
    return problems


def test_a_lost_device_tells_its_job_service_and_reports_its_fault_once():
    vulkan = core_source("vulkan_context.cpp")
    host = core_source("host_adapter.cpp")
    assert lost_mark_problems(vulkan, host) == []
    late = vulkan.replace("            m_jobs->deviceWasLost();\n", "", 1).replace(
        "        const QJsonObject stopped = m_jobs->stop();",
        "        const QJsonObject stopped = m_jobs->stop();\n        m_jobs->deviceWasLost();", 1)
    assert late != vulkan and lost_mark_problems(late, host)
    every = host.replace("if ((*device)->markLost()) {", "if (true) {", 1)
    assert every != host and lost_mark_problems(vulkan, every)


# ------------------------------------------------------------------------------------------------- the Python face


def test_the_face_sends_the_forced_loss_to_the_module():
    from rendering.native import loader

    calls: list = []
    record = lambda name, result=None: lambda *args: (calls.append((name, args)), result)[1]  # noqa: E731
    module = SimpleNamespace(host_attach=record("host_attach", 5),
                             host_force_device_lost=record("host_force_device_lost"))
    host = loader.NativeCore(module, {"abi": loader.EXPECTED_ABI}).hidden_host(16, 16)
    host.force_device_loss()
    host.force_device_loss(swap_device=False)
    assert calls[-2:] == [("host_force_device_lost", (5, True)), ("host_force_device_lost", (5, False))]
    # Negative control: a module without the entry (an ABI 29 build) cannot take the call.
    old = loader.NativeCore(SimpleNamespace(host_attach=record("host_attach", 6)),
                            {"abi": loader.EXPECTED_ABI}).hidden_host(16, 16)
    with pytest.raises(AttributeError):
        old.force_device_loss()
    text = core_source("module.cpp")
    assert '{ "host_force_device_lost", host_force_device_lost, ' in text


def test_the_face_sends_the_injected_loss_the_create_failures_and_the_wrapper_count_to_the_module():
    from rendering.native import loader

    calls: list = []
    record = lambda name, result=None: lambda *args: (calls.append((name, args)), result)[1]  # noqa: E731
    module = SimpleNamespace(host_attach=record("host_attach", 7),
                             host_inject_device_lost=record("host_inject_device_lost"),
                             vulkan_device_create_failures=record("vulkan_device_create_failures", '{"remaining": 2}'),
                             vulkan_extension_list_failures=record("vulkan_extension_list_failures", '{"failures": {}}'),
                             rhi_owned_counts=record("rhi_owned_counts", '{"live_total": 0}'))
    core = loader.NativeCore(module, {"abi": loader.EXPECTED_ABI})
    host = core.hidden_host(16, 16)
    host.inject_device_loss()
    host.inject_device_loss(sticky=True)
    assert core.device_create_failures(2) == {"remaining": 2}
    core.device_create_failures()
    assert core.extension_list_failures(failures=1) == {"failures": {}}
    core.extension_list_failures(incomplete=3)
    assert core.rhi_owned_counts() == {"live_total": 0}
    assert calls[-7:] == [("host_inject_device_lost", (7, False)), ("host_inject_device_lost", (7, True)),
                          ("vulkan_device_create_failures", (2,)), ("vulkan_device_create_failures", (-1,)),
                          ("vulkan_extension_list_failures", (1, -1)), ("vulkan_extension_list_failures", (-1, 3)),
                          ("rhi_owned_counts", ())]
    # Negative control: a module without the entries (an ABI 30 build) cannot take the calls.
    old = loader.NativeCore(SimpleNamespace(host_attach=record("host_attach", 8)), {"abi": loader.EXPECTED_ABI})
    with pytest.raises(AttributeError):
        old.hidden_host(16, 16).inject_device_loss()
    with pytest.raises(AttributeError):
        old.device_create_failures(1)
    text = core_source("module.cpp")
    for name in ("host_inject_device_lost", "vulkan_device_create_failures", "vulkan_extension_list_failures",
                 "rhi_owned_counts"):
        assert f'{{ "{name}", {name}, ' in text, name


# ----------------------------------------------------------- ABI 50: M1 and M2 on Qt's threaded loop, the window face


def test_the_window_face_sends_the_injected_loss_to_the_module():
    """ABI 50: a window host takes the injected loss too (the window rounds of device_loss_check)."""
    from rendering.native import hosts

    calls: list = []
    module = SimpleNamespace(host_inject_device_lost=lambda *args: calls.append(args))
    host = hosts.WindowHost(module, 9)
    host.inject_device_loss()
    host.inject_device_loss(sticky=True)
    assert calls == [(9, False), (9, True)]
    # Negative control: a closed host refuses the call before the module sees it.
    host._closed = {}
    with pytest.raises(RuntimeError):
        host.inject_device_loss()
    assert len(calls) == 2


def window_injection_problems(module_cpp: str, host_cpp: str) -> list[str]:
    """The module's injection reaches a window host (not only a hidden one), and the window's injection swaps the
    submit of the window's own device and asks Qt's loop for the frame that meets it."""
    problems = []
    entry = _body(module_cpp, "PyObject *host_inject_device_lost(PyObject *, PyObject *args)")
    if "dynamic_cast<srpss_core::WindowHost *>" not in entry and "dynamic_cast<WindowHost *>" not in entry:
        problems.append("a window host takes no injected loss")
    window = _body(host_cpp, "bool WindowHost::injectDeviceLoss(bool sticky, QString *error)")
    if "injectSubmitLoss(m_record->device->device()" not in window:
        problems.append("the window's injection does not reach its device's submit")
    if "m_record->window->update();" not in window:
        problems.append("no frame is asked for, so Qt's loop never meets the loss")
    return problems


def test_a_window_host_takes_the_injected_loss_on_its_own_device():
    module_cpp = core_source("module.cpp")
    host_cpp = core_source("host_adapter.cpp")
    assert window_injection_problems(module_cpp, host_cpp) == []
    hidden_only = re.sub(r"dynamic_cast<(srpss_core::)?WindowHost \*>", "dynamic_cast<HiddenOnly *>", module_cpp)
    assert hidden_only != module_cpp and window_injection_problems(hidden_only, host_cpp)
    window = _body(host_cpp, "bool WindowHost::injectDeviceLoss(bool sticky, QString *error)")
    no_frame = host_cpp.replace(window, window.replace("m_record->window->update();", ""), 1)
    assert no_frame != host_cpp and window_injection_problems(module_cpp, no_frame)


MESH_BEFORE = {"extension_advertised": True, "artificially_absent": False, "extension_supported": True,
               "device_api_1_2": True, "mesh_shader_supported": True, "task_shader_supported": True,
               "multiview_mesh_shader_supported": True, "primitive_fragment_shading_rate_mesh_shader_supported": True,
               "mesh_shader_queries_supported": True, "extension_enabled": True, "mesh_shader_enabled": True,
               "task_shader_enabled": True, "draw_command_resolves": True, "available": True, "why_unavailable": "",
               "limits": {"max_mesh_output_vertices": 256, "max_mesh_output_primitives": 256,
                          "max_mesh_work_group_invocations": 128, "max_mesh_work_group_total_count": 4194304,
                          "max_task_work_group_invocations": 128, "max_task_payload_size": 16384,
                          "max_mesh_work_group_size": [128, 128, 128]}}


def _window_losses(failures: int):
    """A window's loss records as Qt's loop leaves them: ``failures`` invalidations that kept the lost device, then
    the one that replaced it (its lost device destroyed at the next initialisation)."""
    first = {"reason": "lost", "qrhi_lost": True, "invalidated_on_gui_thread": False, "old_device": OLD,
             "qrhi_device_before": OLD, "fault": {"queried": True}, "replacement_attempts": 1}
    losses = []
    for index in range(failures + 1):
        loss = dict(first) if index == 0 else {k: v for k, v in first.items() if k != "fault"}
        if index:
            loss["device_already_lost"] = True
        if index < failures:
            loss.update(device_swapped=False, error="no new device: forced failure (device_create_failures)",
                        replacement_failures=["forced failure (device_create_failures)"])
        else:
            loss.update(device_swapped=True, new_device=NEW, qrhi_device=NEW, rebuilt_on_new_device=True,
                        lost_device_teardown=list(LOST_TEARDOWN))
        losses.append(loss)
    state = {"lost_device_alive": False, "vulkan_live_devices": 1, "device_alive": True, "device_lost_marked": False,
             "device": {"vk_device": NEW, "device_fault": True, "mesh_shader": dict(MESH_BEFORE)}}
    before = {"device": {"vk_device": OLD, "mesh_shader": dict(MESH_BEFORE)}}
    return losses, state, before


def _window_case(name: str, change, failures: int = 0):
    return pytest.param(name, change, failures, id=f"{name}-{failures}")


WINDOW_CASES = [
    _window_case("one_invalidation_per_attempt", lambda l, s, b: l.append(dict(l[-1]))),
    _window_case("one_invalidation_per_attempt", lambda l, s, b: l.pop(0), 2),
    _window_case("each_reported_lost_by_qrhi", lambda l, s, b: l[0].update(qrhi_lost=False)),
    _window_case("each_reported_lost_by_qrhi", lambda l, s, b: l[1].update(reason="forced"), 2),
    _window_case("each_on_qts_render_thread", lambda l, s, b: l[-1].update(invalidated_on_gui_thread=True), 2),
    _window_case("each_met_on_the_lost_device", lambda l, s, b: l[-1].update(qrhi_device_before=NEW), 2),
    _window_case("fault_reported_once", lambda l, s, b: l[0].pop("fault")),
    _window_case("fault_reported_once", lambda l, s, b: l[2].update(fault={"queried": True}), 2),
    _window_case("fault_reported_once", lambda l, s, b: l[1].pop("device_already_lost"), 2),
    _window_case("failures_kept_the_lost_device", lambda l, s, b: l[0].update(new_device=NEW), 2),
    _window_case("failures_kept_the_lost_device", lambda l, s, b: l[1].update(error="no new device: out of memory"), 2),
    _window_case("replacement_made", lambda l, s, b: l[-1].update(device_swapped=False)),
    _window_case("replacement_made", lambda l, s, b: l[-1].update(new_device=OLD)),
    _window_case("scene_graph_initialised_after_the_swap", lambda l, s, b: l[-1].pop("qrhi_device")),
    _window_case("scene_graph_initialised_after_the_swap", lambda l, s, b: l[-1].pop("rebuilt_on_new_device"), 2),
    _window_case("lost_device_destroyed", lambda l, s, b: l[-1].pop("lost_device_teardown")),
    _window_case("job_service_told_the_device_was_lost",
                 lambda l, s, b: l[-1].update(lost_device_teardown=list(TEARDOWN))),
    _window_case("job_service_told_the_device_was_lost",
                 lambda l, s, b: l[-1].update(lost_device_teardown=[_stop(True, "saved 4096 bytes")] + TEARDOWN[1:])),
    _window_case("no_lost_device_left", lambda l, s, b: s.update(lost_device_alive=True)),
    _window_case("one_device_live", lambda l, s, b: s.update(vulkan_live_devices=2)),
    _window_case("host_reports_the_new_device", lambda l, s, b: s["device"].update(vk_device=OLD)),
    _window_case("host_reports_the_new_device", lambda l, s, b: s.update(device_lost_marked=True)),
    _window_case("mesh_facts_reprobed", lambda l, s, b: s["device"].pop("mesh_shader")),
    _window_case("mesh_facts_reprobed", lambda l, s, b: s["device"]["mesh_shader"].update(available=False)),
]


@pytest.mark.parametrize("failures", [0, dlc.RETRY_FAILURES])
def test_a_window_loss_on_qts_loop_passes_when_replaced_once_after_its_failures(failures):
    losses, state, before = _window_losses(failures)
    checks = dlc.judge_window_losses(losses, state, before, failures=failures)
    assert checks and all(checks.values()), checks


@pytest.mark.parametrize("name, change, failures", WINDOW_CASES)
def test_each_changed_window_loss_fact_fails_its_own_check(name, change, failures):
    losses, state, before = _window_losses(failures)
    change(losses, state, before)
    checks = dlc.judge_window_losses(losses, state, before, failures=failures)
    assert checks[name] is False, (name, checks)


# ------------------------------------------------------------------------------- D6 / N6.7 mesh-shader readiness

MESH_ABSENT = {"extension_advertised": True, "artificially_absent": True, "extension_supported": False,
               "device_api_1_2": True, "mesh_shader_supported": False, "task_shader_supported": False,
               "multiview_mesh_shader_supported": False,
               "primitive_fragment_shading_rate_mesh_shader_supported": False, "mesh_shader_queries_supported": False,
               "extension_enabled": False, "mesh_shader_enabled": False, "task_shader_enabled": False,
               "draw_command_resolves": False, "available": False,
               "why_unavailable": "VK_EXT_mesh_shader treated as absent (the harness's control, "
                                  "device_without_mesh_shader)"}
#: A device that offers the extension without meshShader: probed (limits read), not enabled, with its reason.
MESH_UNSUPPORTED = dict(MESH_BEFORE, mesh_shader_supported=False, task_shader_supported=False, extension_enabled=False,
                        mesh_shader_enabled=False, task_shader_enabled=False, draw_command_resolves=False,
                        available=False, why_unavailable="VK_EXT_mesh_shader is offered but its meshShader feature is "
                                                         "not supported")


def test_mesh_facts_pass_where_supported_where_unsupported_and_where_treated_absent():
    for mesh, absent in ((MESH_BEFORE, False), (MESH_UNSUPPORTED, False), (MESH_ABSENT, True)):
        checks = dlc.judge_mesh(copy.deepcopy(mesh), absent=absent)
        assert checks and all(checks.values()), checks


MESH_CASES = [
    ("facts_reported", False, lambda m: m.pop("draw_command_resolves")),
    ("available_only_enabled_and_resolving", False, lambda m: m.update(draw_command_resolves=False)),
    ("reason_only_when_unavailable", False, lambda m: m.update(why_unavailable="a stale reason")),
    ("not_artificially_absent", False, lambda m: m.update(artificially_absent=True)),
    ("supported_only_where_offered", False, lambda m: m.update(extension_advertised=False)),
    ("enabled_exactly_where_supported", False, lambda m: m.update(extension_enabled=False, available=False,
                                                                  why_unavailable="x", draw_command_resolves=False)),
    ("task_shader_enabled_where_supported", False, lambda m: m.update(task_shader_enabled=False)),
    ("draw_command_resolves_only_when_enabled", False, lambda m: m.update(draw_command_resolves=False,
                                                                          available=False, why_unavailable="x")),
    ("limits_read", False, lambda m: m.pop("limits")),
    ("limits_read", False, lambda m: m["limits"].update(max_mesh_output_vertices=0)),
    ("artificially_absent", True, lambda m: m.update(artificially_absent=False)),
    ("not_supported_not_enabled", True, lambda m: m.update(extension_enabled=True)),
    ("draw_command_does_not_resolve", True, lambda m: m.update(draw_command_resolves=True)),
    ("unavailable_with_its_reason", True, lambda m: m.update(why_unavailable="")),
    ("no_limits_read", True, lambda m: m.update(limits={"max_mesh_output_vertices": 256})),
]


@pytest.mark.parametrize("name, absent, change", MESH_CASES, ids=[f"{c[0]}-{c[1]}" for c in MESH_CASES])
def test_each_changed_mesh_fact_fails_its_own_check(name, absent, change):
    mesh = copy.deepcopy(MESH_ABSENT if absent else MESH_BEFORE)
    change(mesh)
    assert dlc.judge_mesh(mesh, absent=absent)[name] is False


# ------------------------------------------------------------------------- ABI 90: lists of extensions that fail

EXTENSIONS = ["VK_KHR_swapchain", "VK_EXT_device_fault"]
LISTS = {"instance_refused": {"ok": False, "instance": {"error": "the instance's extension list: VkResult -1"}},
         "device_refused": {"error": "the device's extension list: VkResult -1", "live_hosts": 0, "job_services": 0},
         "plain": {"probe": True, "extensions": EXTENSIONS},
         **{f"grown_{count}": {"probe": True, "extensions": EXTENSIONS, "forced": count} for count in dlc.LIST_GROWTHS}}
LIST_CASES = [
    ("instance_refused_with_its_reason", lambda f: f["instance_refused"].update(ok=True)),
    ("instance_refused_with_its_reason", lambda f: f["instance_refused"]["instance"].update(error="vkCreateInstance")),
    ("device_refused_with_its_reason", lambda f: f["device_refused"].update(error=None)),
    ("refusal_left_nothing", lambda f: f["device_refused"].update(live_hosts=1)),
    ("refusal_left_nothing", lambda f: f["device_refused"].update(job_services=1)),
    ("next_device_draws", lambda f: f["plain"].update(probe=False)),
    ("grown_lists_were_asked_again", lambda f: f["grown_3"].update(forced=1)),
    ("grown_lists_make_the_same_device", lambda f: f["grown_1"].update(extensions=[])),
    ("grown_lists_draw", lambda f: f["grown_3"].update(probe=False)),
]


def test_the_lists_round_passes_when_refused_with_its_reason_and_asked_again_when_grown():
    checks = dlc.judge_lists(copy.deepcopy(LISTS))
    assert checks and all(checks.values()), checks


@pytest.mark.parametrize("name, change", LIST_CASES, ids=[f"{i}-{c[0]}" for i, c in enumerate(LIST_CASES)])
def test_each_changed_list_fact_fails_its_own_check(name, change):
    facts = copy.deepcopy(LISTS)
    change(facts)
    assert dlc.judge_lists(facts)[name] is False


def mesh_probe_problems(source: str) -> list[str]:
    """D6 / N6.7: the extension enabled only with meshShader supported, its feature structure unhooked otherwise (the
    device still starts), the extra bits off, the draw command resolved on the created device, the facts reported,
    and the harness's control read at creation."""
    problems = []
    create = _body(source, "std::unique_ptr<VulkanDevice> VulkanDevice::create(const DeviceAdmission &admission")
    enable = re.search(r"if \(meshEnable\) \{(.*?)\} else if \(meshLink\) \{(.*?)\}", create, re.S)
    if not enable or "extensions.append(meshName);" not in enable.group(1):
        problems.append("the extension is not enabled where it is supported")
    else:
        if "*meshLink = mesh.pNext;" not in enable.group(2):
            problems.append("a feature structure of an extension the device is not created with stays chained")
        for bit in ("multiviewMeshShader", "primitiveFragmentShadingRateMeshShader", "meshShaderQueries"):
            if f"mesh.{bit} = VK_FALSE;" not in enable.group(1):
                problems.append(f"{bit} is enabled")
    if "meshProbed && meshQueried.meshShader == VK_TRUE" not in create.split("if (meshEnable)")[0]:
        problems.append("the extension is enabled without meshShader")
    if 'getDeviceProcAddr(device, "vkCmdDrawMeshTasksEXT")' not in create:
        problems.append("enablement is inferred, not read from the created device")
    if 'facts.insert(QStringLiteral("mesh_shader"), meshFacts);' not in create:
        problems.append("the device facts carry no mesh_shader")
    if not all(line in source for line in ("{ g_deviceWithoutMeshShader.set(without); }",
                                           "{ return g_deviceWithoutMeshShader.get(); }")):
        problems.append("the negative control's switch does not hold what it is told")
    if "meshAbsentForced = deviceWithoutMeshShader();" not in create:
        problems.append("the negative control is not read at creation")
    return problems


def test_the_device_probes_and_enables_the_mesh_shader_extension_only_where_supported():
    source = core_source("vulkan_context.cpp")
    assert mesh_probe_problems(source) == []
    # Negative controls: enabled whenever offered, left chained when not enabled, the facts inferred, a bit left on.
    always = source.replace("const bool meshEnable = meshProbed && meshQueried.meshShader == VK_TRUE;",
                            "const bool meshEnable = meshProbed;", 1)
    chained = source.replace("        *meshLink = mesh.pNext; //", "        (void)mesh.pNext; //", 1)
    inferred = source.replace('getDeviceProcAddr(device, "vkCmdDrawMeshTasksEXT") != nullptr', "meshEnable", 1)
    queries = source.replace("        mesh.meshShaderQueries = VK_FALSE;\n", "", 1)
    deaf = source.replace("{ return g_deviceWithoutMeshShader.get(); }", "{ return false; }", 1)
    for changed in (always, chained, inferred, queries, deaf):
        assert changed != source and mesh_probe_problems(changed)
    facts = core_source("host_adapter.cpp")
    assert 'facts.insert(QStringLiteral("mesh_shader"), vulkanDeviceFacts(device.device()).value(' in facts
    module = core_source("module.cpp")
    assert 'control == "device_without_mesh_shader"' in module


def test_the_round_is_abi_50_and_every_injected_phase_is_excused_by_exact_name():
    import vk_validation

    from rendering.native import loader

    abi = (CORE / "src" / "abi.h").read_text(encoding="utf-8")
    assert loader.EXPECTED_ABI >= 50 and f"#define SRPSS_NATIVE_CORE_ABI {loader.EXPECTED_ABI}" in abi
    assert "\n// 50 (" in abi
    injecting = {f"n36 {name}" for name in ("lost", "retry", "mesh", "window_lost", "window_retry")}
    assert set(vk_validation.HARNESS_ARTEFACT_PHASES["E"]) == injecting
    assert set(dlc.ROUNDS) >= {"mesh", "window_lost", "window_retry"}
    assert set(dlc.VULKAN_ONLY) >= {"mesh", "window_lost", "window_retry"}


def test_single_queue_loss_requires_in_frame_recovery_and_valid_queue_facts():
    loss, state = _vulkan_swap()
    loss["lost_device_teardown"] = TEARDOWN[1:]
    state["device"]["queues"] = 1
    assert all(dlc.judge_loss(loss, state, vulkan=True, swap=True).values())
    after = {"in_frame_uploads": 2, "route": "in_frame", "pending": 0}
    services, counts = {"services": []}, {"job_services": 0}
    assert dlc.resent_in_frame(services, counts, after, 2)
    assert not dlc.resent_in_frame(services, counts, dict(after, in_frame_uploads=1), 2)
    assert not dlc.resent_in_frame(services, {"job_services": 1}, after, 2)
    assert not dlc.resent_in_frame({}, counts, after, 2)
    for invalid in (None, 0, -1, True, "1"):
        state["device"]["queues"] = invalid
        assert not dlc.judge_loss(loss, state, vulkan=True, swap=True)["valid_queue_count"]
    state["device"]["queues"] = 1
    loss["lost_device_teardown"] = TEARDOWN
    assert not dlc.judge_loss(loss, state, vulkan=True, swap=True)["job_service_told_whether_the_device_was_lost"]


def test_a_device_with_compile_queues_is_judged_as_one_with_a_job_service():
    loss, state = _vulkan_swap()
    state["device"]["queues"] = 5
    assert all(dlc.judge_loss(loss, state, vulkan=True, swap=True).values())
    loss["lost_device_teardown"] = TEARDOWN[1:]        # its service's stop is missing
    assert not dlc.judge_loss(loss, state, vulkan=True, swap=True)["job_service_told_whether_the_device_was_lost"]
