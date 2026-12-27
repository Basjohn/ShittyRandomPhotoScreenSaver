"""The native core's harness rule for validation messages (the N0.6 rule, `QT_DEFECTS`; Current_Plan.md item 8b).

The module's messenger (``native/core/src/vulkan_context.cpp``) keeps every Vulkan validation error and warning with its
phase, thread and the caller's stack. A message is clean only when it is none of these; remaining recorded Qt
defects are excused by their id, text and Qt caller, each only where the harness cannot avoid it
(``Docs/Future_Work/Native_Core_N06_N07_Qt_Facts.md`` section I has the record and the owners). This is the rule's
one source (``QT_DEFECTS``, ``classify_group``, ``excused``). A is retained for diagnosis but is not excused under
Qt 6.12.1.

Also the environment rule: no variable that changes what Qt or the Vulkan loader does may be set, except
``VK_ADD_LAYER_PATH`` when the lead passes ``--layer-path`` (the validation layer is installed outside the registry).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

VALIDATION_LAYER = "VK_LAYER_KHRONOS_validation"
# The one variable a harness may set, for its own process and its children, when the lead passes --layer-path.
LAYER_PATH_VARIABLE = "VK_ADD_LAYER_PATH"
CONTAMINATING_PREFIXES = ("QT_VULKAN", "QT_VK_", "QSG_", "QT_QUICK_BACKEND", "QT_RHI", "VK_")
RECORDED_PREFIXES = CONTAMINATING_PREFIXES + ("QT_QPA", "QT_OPENGL", "QT_D3D", "QT_QUICK", "VULKAN_SDK")

QT_DEFECTS = {
    "A": "VUID-VkImageCreateInfo-initialLayout-12478: QVkTexture::create (qtbase v6.12.0, src/gui/rhi/qrhivulkan.cpp) "
         "creates every texture image with initialLayout PREINITIALIZED and tiling OPTIMAL (prepareCreate tracks "
         "PREINITIALIZED); Qt 6.12.1 uses UNDEFINED. Recorded for diagnosis; never excused.",
    "B": "SYNC-HAZARD-WRITE-AFTER-WRITE at vkCmdBeginRenderPass: QRhiVulkan::createOffscreenRenderPass gives a texture "
         "target without PreserveColorContents initialLayout UNDEFINED and no VK_SUBPASS_EXTERNAL dependency, so the "
         "pass's layout transition is unordered against the previous frame's storeOp. Excused only in phases named "
         "'discard' (the evidence hosts that do not preserve); the core primes every target whose pass clears it as it "
         "begins (native/core/src/targets.h rule B, targets.cpp primeForClear: the hidden host's Qt Quick target since "
         "ABI 62, a mode's surface and its scene targets of one sample since ABI 96), and none of them is excused. "
         "A resolve attachment has the same UNDEFINED initial layout whatever the flags: the core orders a scene "
         "target's resolves before every run (targets.cpp primeResolvesForPass, N3.1 audit 2 H1).",
    "C": "SYNC-HAZARD-READ-AFTER-WRITE at vkCmdBeginRenderPass (loadOp LOAD): QRhiVulkan's pass resource tracker "
         "transitions a colour target with dstAccessMask COLOR_ATTACHMENT_WRITE only (TexColorOutput), so a loading "
         "pass reads after an unordered layout transition. Never excused: the core primes its targets "
         "(native/core/src/targets.cpp primeForLoad; the N0.6 spike, quick_offscreen.cpp primeColorTargetForLoad).",
    "D": "SYNC-HAZARD-WRITE-AFTER-PRESENT / WRITE-AFTER-READ / UNASSIGNED-non-acquired-swapchain-image-used: Qt Quick's "
         "grabWindow on a Vulkan window (qtdeclarative QSGRhiSupport::grabAndBlockInCurrentFrame calls QRhi::finish() "
         "inside the swapchain frame; in qtbase v6.12.0 QRhiVulkan::finish submits that frame's command buffer, which "
         "renders into the acquired image, with no wait semaphore at all). Excused only in phases named 'grab' (the "
         "spike's translucent round); the core never grabs a window.",
}

#: Messages the harness itself causes, recorded beside Qt's defects and excused by the same rule (``classify_group``,
#: ``excused``), each only in the phases named with it.
HARNESS_ARTEFACTS = {
    "E": "VUID-vkGetDeviceFaultInfoEXT-device-07336 from the core's VulkanDevice::faultReport "
         "(native/core/src/vulkan_context.cpp): device_loss_check's lost, retry, mesh, window_lost and window_retry "
         "rounds inject the loss (HiddenHost.inject_device_loss, and from ABI 50 WindowHost.inject_device_loss: Qt's "
         "queue answers its submits with VK_ERROR_DEVICE_LOST, the device stays alive), so the fault query the core "
         "makes for a lost device runs on one the driver never lost, which the spec forbids. Checkpoint audit 11 M1 "
         "(the lead's decision, 21 Nov). Excused only in the phases 'n36 lost', 'n36 retry', 'n36 mesh', "
         "'n36 window_lost' and 'n36 window_retry'; anywhere else (a real loss, any other harness) it is counted.",
    "M": "SYNC-HAZARD-READ-AFTER-WRITE at a mesh draw: mesh_shader_check's round 'unready' records a run whose mesh stages "
         "read what the record has just written without the barrier before it (the control skip_mesh_reads_ready). That "
         "round passes only where the layer says so; anywhere else it is counted.",
}
#: The phases each harness artefact is excused in (exact phase names, never a substring).
HARNESS_ARTEFACT_PHASES = {"E": ("n36 lost", "n36 retry", "n36 mesh", "n36 window_lost", "n36 window_retry"),
                           "M": ("mesh_shaders unready",)}
#: What follows from the same missing barrier for an image: it would have been brought into the layout the mesh stage reads.
_UNREADY_LAYOUTS = ("UNASSIGNED-vkCmdExecuteCommands-commandBuffer-00001", "VUID-VkImageMemoryBarrier-oldLayout-01197")

#: Messages a graphics vendor's library causes with objects of its own, inside its own call; excused in every phase, and only
#: where the id, the image and the caller all fit (``classify_group``).
LIBRARY_DEFECTS = {
    "N": "SYNC-HAZARD-WRITE-AFTER-WRITE at vkCmdClearColorImage: under DLSS's light model NVIDIA's library "
         "(nvngx_dlss.dll 310.9.16) clears an image it made itself, 'nv.ngx.dlss.resource', without waiting for the layout "
         "transition it recorded just before; under the transformer it does not. Nothing of the core's lies between the two. "
         "Excused where the library itself is the caller, and at Qt's submit, where the layer sees the same fault from one "
         "frame to the next, only where the message names both commands as NVIDIA's own ('nv.ngx.dlss.Evaluate'). "
         "It can still hide one of ours: the layer reports an id ten times an instance and this one takes them all, and the "
         "core's messenger keeps one entry per phase, id and calling module, whatever the image, so a barrier the core left "
         "out before NVIDIA's evaluate would fall into the same entry. upscale_layer_check.py therefore draws DLSS with the "
         "transformer too, in a process of its own: the core's barriers are the same there and that id must stay silent.",
}
_NGX_IMAGE, _VK_OBJECT_TYPE_IMAGE = "nv.ngx.dlss.resource", 10
_NGX_AT_THE_SUBMIT = ("vkQueueSubmit", "vkCmdClearColorImage[nv.ngx.dlss.Evaluate]", "vkCmdPipelineBarrier[nv.ngx.dlss.Evaluate]")

#: Why the loader's own warnings (id "Loader Message") are left out of the counts; a loader error is counted.
LOADER_WARNINGS = (
    "The Vulkan loader's general warnings are not validation findings: environmental. Every Windows run shows one in "
    "phase 'create', 'windows_read_data_files_in_registry: Registry lookup failed to get layer manifest files': the "
    "loader finds no layer registered, because the validation layer is installed outside the registry and loaded by "
    "path through VK_ADD_LAYER_PATH (--layer-path, the layer's own folder; Docs/Reference/Tooling.md 4.1).")

# Frames of the layer, the loader and the messenger callback sit on top of the caller's stack in a message entry.
_NOT_CALLER = ("VkLayer_", "vulkan-1.dll")


def _linux_library_name(name: str, soname: str) -> bool:
    """Match a complete SONAME or numeric real-file suffix, never a similarly prefixed foreign image."""
    return name == soname or (name.startswith(soname + ".") and
                             all(part and part.isascii() and part.isdecimal() for part in name[len(soname) + 1:].split(".")))


def _linux_not_caller(frame: str) -> bool:
    module = frame.split("+0x", 1)[0]
    return ((module.startswith("libVkLayer_") and module.endswith(".so"))
            or _linux_library_name(module, "libvulkan.so.1"))


def _linux_caller_role(module: str) -> str:
    """Reuse the existing defect rules' tokens locally; recorded stacks/chains retain their actual Linux origins."""
    for soname, role in (("libQt6Gui.so.6", "Qt6Gui.dll"), ("libQt6Quick.so.6", "Qt6Quick.dll")):
        if _linux_library_name(module, soname):
            return role
    if module == "_srpss_native_core.abi3.so":
        return "_srpss_native_core.pyd"
    return module


def use_layer_path(path: Path | None, allowed: set[str]) -> None:
    """--layer-path: VK_ADD_LAYER_PATH for this process and its children, before anything loads the Vulkan loader."""
    if path is None:
        return
    os.environ[LAYER_PATH_VARIABLE] = str(path)
    allowed.add(LAYER_PATH_VARIABLE)


def environment_record(allowed: set[str] | frozenset[str] = frozenset()) -> dict:
    found = {k: v for k, v in sorted(os.environ.items()) if k.upper().startswith(RECORDED_PREFIXES)}
    contaminating = sorted(k for k in found if k.upper().startswith(CONTAMINATING_PREFIXES) and k.upper() not in allowed)
    return {"recorded": found, "contaminating_set": contaminating,
            "allowed_set_by_argument": sorted(k for k in found if k.upper() in allowed), "clean": not contaminating}


def classify_group(g: dict) -> str | None:
    """Which recorded Qt 6.12.0 defect (``QT_DEFECTS``), harness artefact (``HARNESS_ARTEFACTS``) or library defect
    (``LIBRARY_DEFECTS``) a message group is, by its id, text, objects and caller; None when it is none."""
    gid, msg, callers = g.get("id") or "", g.get("message") or "", g.get("caller_modules") or []
    if sys.platform == "linux":
        callers = [_linux_caller_role(module) for module in callers]
    qt_call = "Qt6Gui.dll" in callers[:2]
    if gid == "VUID-vkGetDeviceFaultInfoEXT-device-07336" and callers[:1] == ["_srpss_native_core.pyd"]:
        return "E"
    if gid == "SYNC-HAZARD-READ-AFTER-WRITE" and "vkCmdDrawMeshTasks" in msg or (
            gid in _UNREADY_LAYOUTS and g.get("phase") in HARNESS_ARTEFACT_PHASES["M"]):
        return "M"
    if gid == "VUID-VkImageCreateInfo-initialLayout-12478" and callers[:1] == ["Qt6Gui.dll"]:
        return "A"
    if (gid == "SYNC-HAZARD-WRITE-AFTER-WRITE" and qt_call and "vkCmdBeginRenderPass" in msg
            and "oldLayout VK_IMAGE_LAYOUT_UNDEFINED" in msg and "attachment storeOp" in msg):
        return "B"
    if (gid == "SYNC-HAZARD-READ-AFTER-WRITE" and qt_call and "VK_ATTACHMENT_LOAD_OP_LOAD" in msg
            and "layout transition initiated by vkCmdPipelineBarrier" in msg):
        return "C"
    if (gid in ("SYNC-HAZARD-WRITE-AFTER-PRESENT", "SYNC-HAZARD-WRITE-AFTER-READ",
                "UNASSIGNED-non-acquired-swapchain-image-used") and qt_call and "Qt6Quick.dll" in callers[:3]):
        return "D"
    images = [o.get("name") for o in g.get("objects") or [] if o.get("type") == _VK_OBJECT_TYPE_IMAGE]
    if gid == "SYNC-HAZARD-WRITE-AFTER-WRITE" and images and set(images) == {_NGX_IMAGE}:
        submit, clear, barrier = _NGX_AT_THE_SUBMIT
        if callers[:1] == ["nvngx_dlss.dll"] or (callers[:1] == ["Qt6Gui.dll"] and msg.startswith(submit) and clear in msg and barrier in msg):
            return "N"
    return None


def excused(g: dict) -> bool:
    """Whether a registered defect or harness artefact is excused in the recorded phase."""
    phase = g.get("phase") or ""
    defect = g.get("qt_defect")
    if defect in HARNESS_ARTEFACTS:
        return phase in HARNESS_ARTEFACT_PHASES.get(defect, ())
    if defect in LIBRARY_DEFECTS:
        return True
    if defect not in QT_DEFECTS:
        return False
    return (defect == "B" and "discard" in phase) or (defect == "D" and "grab" in phase)


def message_groups(messages: dict) -> list[dict]:
    """Errors and warnings grouped by (id, phase, source, severity, recorded defect) with the caller chain below the layer
    and the loader."""
    groups: dict = {}
    for e in messages.get("entries", []):
        if e.get("qt_known_false_positive"):
            continue  # counted apart by the module (Qt's own debug filter hides the same two)
        stack = e.get("stack", [])
        if sys.platform == "linux":
            last_layer = max((i for i, f in enumerate(stack) if _linux_not_caller(f)), default=-1)
        else:
            last_layer = max((i for i, f in enumerate(stack) if f.startswith(_NOT_CALLER)), default=-1)
        chain: list = []
        for frame in stack[last_layer + 1:]:
            module = frame.split("+0x")[0]
            if not chain or chain[-1] != module:
                chain.append(module)
        found = {"id": e.get("id"), "phase": e.get("phase"), "source": e.get("source"), "severity": e.get("severity"),
                 "count": 0, "threads": [], "caller_modules": chain,
                 "caller_frames": stack[last_layer + 1:last_layer + 13], "objects": e.get("objects", []),
                 "message": e.get("message", "")[:1500]}
        found["qt_defect"] = classify_group(found)
        # Severity is part of the key: a loader error must never ride in a loader warning's group. So is the defect: an
        # error of ours must never ride in the group of an excused one with the same id.
        key = (e.get("id"), e.get("phase"), e.get("source"), e.get("severity"), found["qt_defect"])
        g = groups.setdefault(key, found)
        g["count"] += int(e.get("count", 1))   # the module keeps one entry per repeat, with its count
        if e.get("thread") not in g["threads"]:
            g["threads"].append(e.get("thread"))
    return sorted(groups.values(), key=lambda g: (g["phase"] or "", g["id"] or ""))


def validation_warnings(messages: dict) -> int:
    """Warnings that are validation findings (the loader's own general messages are not)."""
    loader = sum(int(e.get("count", 1)) for e in messages.get("entries", []) if e.get("severity") == "warning"
                 and e.get("id") == "Loader Message")
    return messages.get("warnings", 0) - loader


def validation_summary(messages: dict) -> dict:
    """Errors and warnings split into the recorded Qt defects excused where they are and the rest, which must be none;
    errors beyond the module's entry cap count as unexplained."""
    groups = message_groups(messages)
    recorded: dict = {}
    unexplained_errors = unexplained_warnings = 0
    for g in groups:
        if g.get("id") == "Loader Message" and g.get("severity") != "error":
            g["excused"], g["excuse_reason"] = True, LOADER_WARNINGS   # named in the evidence, never counted
            continue  # the loader's general warnings are not validation findings; a loader error is counted
        g["excused"] = excused(g)
        if g["excused"]:
            g["excuse_reason"] = {**QT_DEFECTS, **HARNESS_ARTEFACTS, **LIBRARY_DEFECTS}[g["qt_defect"]]
            recorded[g["qt_defect"]] = recorded.get(g["qt_defect"], 0) + g["count"]
        elif g.get("severity") == "error":
            unexplained_errors += g["count"]
        else:
            unexplained_warnings += g["count"]
    in_entries = sum(g["count"] for g in groups if g.get("severity") == "error")
    unexplained_errors += max(0, messages.get("errors", 0) - in_entries)
    # Distinct messages beyond the module's entry cap were never seen: never clean.
    unexplained_warnings += int(messages.get("entries_dropped", 0))
    return {"errors_total": messages.get("errors", 0), "warnings_total": validation_warnings(messages),
            "recorded_qt_defects_excused": recorded, "unexplained_errors": unexplained_errors,
            "unexplained_warnings": unexplained_warnings,
            "clean": unexplained_errors == 0 and unexplained_warnings == 0, "groups": groups}
