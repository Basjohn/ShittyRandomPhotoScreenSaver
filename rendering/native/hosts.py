"""The host adapter's Python face (D5.1, D5.2; Current_Plan.md item 8b, N2.2).

A host gives the native core a device, a place to record each frame's commands and the frame edge. The core's frame
driver is connected to the host window's ``beforeRendering`` in C++ (``native/core/src/frame_driver.h``), so nothing
here ever runs on a render thread: these objects only create, attach, detach, read and close hosts from the GUI thread.

- :class:`WindowHost`: a Qt Quick window the product shows, rendered by Qt's render loop. On Vulkan it is hosted before
  it is first shown (the window then renders on the module's device, D6) and needs the process's Vulkan instance
  (:meth:`rendering.native.NativeCore.vulkan_instance`).
- :class:`HiddenHost`: a Qt Quick window the core drives itself with a ``QQuickRenderControl`` on its own render thread,
  never shown; the caller hands it the Qt Quick item to render and asks for frames.

The probe pass (``probe_pass.h``) is the harness's trivial core pass: switched on per host, it proves the frame edge,
the upload correction and the readback orientation; nothing creates it otherwise. A host's frame driver also records
the composited surfaces of its window (N2.4, ``rendering.native.composite``), and while its GPU timer is on it times
every pass it records (N2.6, ``rendering.native.gpu_timing``; the known-cost pass is the timer's proof). The product's
one user is the backend owner, ``rendering.quick.bootstrap`` (N2.7): window hosts on the Vulkan rehearsal path only,
and the one kept hidden host.
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import sys
import weakref
from contextlib import suppress
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any, Mapping

from core.logging.logger import get_logger

#: The probe pass's options (``ProbeConfig`` in ``probe_pass.h``); anything but the defaults is a negative control.
PROBE_OPTIONS = ("width", "height", "correction", "front_face", "fragment_flip", "ndc_flip")


@dataclass(frozen=True)
class QuickFrame:
    """One frame of a hidden host's Qt Quick target, read back raw: rows as the target's memory holds them. Where the
    framebuffer is Y-up (OpenGL), Qt Quick's first row is the scene's bottom: a reader flips by
    ``y_up_in_framebuffer`` (N0.3's harness rule for Qt's own targets; the core's own targets are never flipped)."""

    rgba: bytes = field(repr=False)
    width: int
    height: int
    y_up_in_framebuffer: bool
    frame: int
    prime: str = ""


@dataclass(frozen=True)
class ProbeReadback:
    """One completed readback of the probe's target: the raw rows as the target's memory holds them (row 0 first, never
    flipped: N0.3 rule 2), with the facts of the recording that produced it."""

    facts: Mapping[str, Any]
    rgba: bytes = field(repr=False)
    width: int
    height: int
    frame: int


def _address(obj: Any) -> int:
    import shiboken6

    if not shiboken6.isValid(obj):
        raise TypeError(f"{type(obj).__name__} is no longer valid")
    return int(shiboken6.getCppPointer(obj)[0])


class Host:
    """One host on the native core's side; closed explicitly (:meth:`close`)."""

    kind = ""

    def __init__(self, module: ModuleType, handle: int) -> None:
        self._module = module
        self._handle = int(handle)
        self._closed: dict | None = None

    @property
    def handle(self) -> int:
        return self._handle

    @property
    def closed(self) -> bool:
        return self._closed is not None

    def _live(self) -> int:
        if self._closed is not None:
            raise RuntimeError(f"the {self.kind} host {self._handle} is closed")
        return self._handle

    def state(self) -> dict:
        """The host and its frame drivers (the current one and the one detached last): edges, recorded passes, the
        thread probe (edges with a Python thread state: zero on the render thread), releases."""
        return json.loads(self._module.host_state(self._live()))

    def attach(self) -> None:
        """A new frame driver on the host's window (after :meth:`detach`)."""
        self._module.host_reattach(self._live())

    def detach(self, *, at_frame_edge: bool = False) -> None:
        """The frame driver stops recording now and releases its resources on the render thread. ``at_frame_edge``
        (N3.6, harness only, a hidden host): the release waits for the next frame and runs inside it, as a window host's
        always does (the in-frame release path, which hands raw Vulkan objects to the device's deferred queue)."""
        if at_frame_edge:
            self._module.host_detach(self._live(), True)
        else:
            self._module.host_detach(self._live())

    def set_probe(self, **config: Any) -> None:
        """The probe pass from the next frame, with these options (``PROBE_OPTIONS``; the defaults are the decided
        conventions)."""
        unknown = sorted(set(config) - set(PROBE_OPTIONS))
        if unknown:
            raise ValueError(f"unknown probe option(s) {', '.join(unknown)} (the options are {', '.join(PROBE_OPTIONS)})")
        self._module.host_probe(self._live(), json.dumps(config))

    def clear_probe(self) -> None:
        self._module.host_probe(self._live(), "")

    def request_readback(self) -> None:
        """The next recorded probe pass reads its target back."""
        self._module.host_probe_readback(self._live())

    def probe_result(self) -> ProbeReadback | None:
        """The last completed probe readback, once (None until one completes)."""
        raw = self._module.host_probe_result(self._live())
        if raw is None:
            return None
        return ProbeReadback(json.loads(raw["facts"]), raw["rgba"], int(raw["width"]), int(raw["height"]),
                             int(raw["frame"]))

    def set_load(self, **config: Any) -> None:
        """The known-cost pass from the next frame (``gpu_timing.LOAD_OPTIONS``): ``draws`` full-target draws of a fixed
        fragment loop, the GPU timer's proof; ``timing="before"`` is its negative control."""
        from rendering.native.gpu_timing import LOAD_OPTIONS, LOAD_TIMINGS

        unknown = sorted(set(config) - set(LOAD_OPTIONS))
        if unknown:
            raise ValueError(f"unknown load option(s) {', '.join(unknown)} (the options are {', '.join(LOAD_OPTIONS)})")
        if config.get("timing", "pass") not in LOAD_TIMINGS:
            raise ValueError(f"unknown timing {config['timing']!r} (the timings are {', '.join(LOAD_TIMINGS)})")
        self._module.host_load(self._live(), json.dumps(config))

    def clear_load(self) -> None:
        self._module.host_load(self._live(), "")

    def set_gpu_timer(self, enabled: bool = True, **controls: bool) -> None:
        """The GPU timer on or off from the next frame (``gpu_timing``). Off, the core's objects go once the frames that
        used them completed. ``keep_when_off`` and ``wait_for_results`` are negative controls."""
        from rendering.native.gpu_timing import TIMER_OPTIONS

        unknown = sorted(set(controls) - set(TIMER_OPTIONS[1:]))
        if unknown:
            raise ValueError(f"unknown timer option(s) {', '.join(unknown)} (the options are "
                             f"{', '.join(TIMER_OPTIONS)})")
        config = {"enabled": bool(enabled), **{k: bool(v) for k, v in controls.items()}}
        self._module.host_gpu_timer(self._live(), json.dumps(config))

    def gpu_samples(self):
        """The timer's results read since the last call, oldest first (``gpu_timing.GpuSample``)."""
        from rendering.native.gpu_timing import samples_from

        return samples_from(self._module.host_gpu_samples(self._live()))

    def set_phase_stamps(self, enabled: bool = True) -> None:
        """The window's frame phases stamped in C++ from now on, or no longer (ABI 81, ``frame_phases``)."""
        self._module.host_phase_stamps(self._live(), bool(enabled))

    def phase_stamps(self) -> tuple[list[tuple[int, int, int]], int]:
        """The phase stamps since the last call, oldest first, as (phase, cycle, ns), and how many were dropped."""
        stamps, dropped = self._module.host_take_phase_stamps(self._live())
        return [tuple(stamp) for stamp in stamps], int(dropped)

    def close(self) -> dict:
        """Detaches (a hidden host also tears down its window and device); returns what was done. Idempotent."""
        if self._closed is None:
            self._closed = json.loads(self._module.host_close(self._handle))
        return self._closed


_OPEN_HIDDEN: "weakref.WeakSet[HiddenHost]" = weakref.WeakSet()
_EXIT_CLOSE_REGISTERED = False
_WEDGED: list[str] = []
#: What a process returns that ends itself because a hidden host's render thread never came back.
WEDGED_EXIT_CODE = 3


def _open_hidden_hosts(host: "HiddenHost") -> None:
    """Keeps ``host`` for the exit close. The hook is registered with the first host, so after Qt's own (atexit runs
    last-registered first): the hosts close while the application and their render threads still live."""
    global _EXIT_CLOSE_REGISTERED
    if not _EXIT_CLOSE_REGISTERED:
        atexit.register(_at_exit)
        _EXIT_CLOSE_REGISTERED = True
    _OPEN_HIDDEN.add(host)


def _close_open_hidden_hosts() -> None:
    """Closes every hidden host still open at interpreter exit, in order and with its render thread: its scene graph and
    its device go as at any close (the pipeline cache is kept). The module itself closes nothing at a process's end."""
    for host in list(_OPEN_HIDDEN):
        with suppress(RuntimeError, KeyError):   # a failed close at exit leaves nothing to report it to
            host.close()


def wedged_hosts() -> tuple[str, ...]:
    """Why each hidden host closed wedged: its render thread, window and device are still that frame's, so nothing may
    destroy them (a window of its own among the application's)."""
    return tuple(_WEDGED)


def _at_exit() -> None:
    """The interpreter's exit, after everything the program had to report. A process that let go of a wedged host ends
    here: its render thread is still inside the graphics driver, and a process that unloads the driver under it ends
    with an access violation instead (the Watchlist's of 23 Dec)."""
    _close_open_hidden_hosts()
    if not _WEDGED:
        return
    get_logger(__name__).critical("[NATIVE] This process ends here, its graphics driver not unloaded: %s",
                                  "; ".join(_WEDGED))
    logging.shutdown()
    for stream in (sys.stdout, sys.stderr):
        with suppress(Exception):
            stream.flush()
    if sys.platform == "win32":
        os.kill(os.getpid(), WEDGED_EXIT_CODE)       # TerminateProcess: ``os._exit`` still unloads every library
    os._exit(WEDGED_EXIT_CODE)


class WindowHost(Host):
    """A Qt Quick window the product shows. Closing the host leaves the window alone; the module's device (Vulkan) goes
    when the window object is destroyed."""

    kind = "window"

    def inject_device_loss(self, *, sticky: bool = False) -> None:
        """Harness only (N3.6, checkpoint audit 11 M1 and M2 on Qt's threaded render loop; ABI 50; Vulkan; no
        environment flag): the window's device answers Qt's next submit (``sticky``: every one until the device is
        destroyed) with ``VK_ERROR_DEVICE_LOST`` and a frame is requested, so Qt's own render loop meets the loss: the
        window's record replaces the device from ``sceneGraphInvalidated`` (a failed creation, ``device_create_failures``,
        is retried at the next invalidation), and ``state()["device_losses"]`` records each one."""
        self._module.host_inject_device_lost(self._live(), bool(sticky))


class HiddenHost(Host):
    """A Qt Quick window the core drives with a render control on its own render thread; never shown. One still open at
    interpreter exit is closed then (:func:`_close_open_hidden_hosts`)."""

    kind = "hidden"

    def __init__(self, module: ModuleType, handle: int) -> None:
        super().__init__(module, handle)
        _open_hidden_hosts(self)

    def close(self) -> dict:
        first = not self.closed
        record = super().close()
        if first and record.get("wedged"):
            _WEDGED.append(str(record["wedged"]))
        return record

    def set_content(self, item: Any | None) -> None:
        """The Qt Quick item it renders (parented to its window and sized to it; never owned). None removes it."""
        from PySide6.QtQuick import QQuickItem

        if item is not None and not isinstance(item, QQuickItem):
            raise TypeError(f"the content is a QQuickItem, not {type(item).__name__}")
        self._module.host_set_content(self._live(), 0 if item is None else _address(item))

    def frames(self, count: int = 1, *, deadline_s: float | None = None) -> None:
        """Renders ``count`` frames (the GIL is released while the render thread works), each within ``deadline_s``
        (None: the core's 60 s). A frame past it wedges the host: RuntimeError naming the frame's render-thread step,
        every later call refused but ``state`` and ``close``, whose record lists what it leaked (ABI 80)."""
        handle = self._live()
        if deadline_s is None:
            self._module.host_frames(handle, int(count))
        else:
            self._module.host_frames(handle, int(count), float(deadline_s))

    def invalidate_scene_graph(self) -> None:
        """Harness only: actual render-thread scene-graph invalidation. Rendering is refused afterward; close next."""
        self._module.host_invalidate_scene_graph(self._live())

    def force_device_loss(self, *, swap_device: bool = True) -> None:
        """Harness only (N3.6; never the product, no environment flag): the next frame takes the path a lost device
        takes. Qt's scene graph is invalidated, its QRhi destroyed; on Vulkan a new device is given to the window from
        the invalidation's slot and the lost one destroyed; Qt's QRhi is made again and every core object is made again
        by its owner (textures and meshes through their lost edges). ``swap_device=False`` (Vulkan) keeps the device:
        the control that the slot's ``setGraphicsDevice`` is what moves the rebuild. ``state()["device_losses"]``
        records each loss."""
        self._module.host_force_device_lost(self._live(), bool(swap_device))

    def inject_device_loss(self, *, sticky: bool = False) -> None:
        """Harness only (N3.6, checkpoint audit 11 M1; Vulkan; no environment flag): Qt's queue answers its next submit
        (``sticky``: every one until the device is destroyed, as a really lost device does) with
        ``VK_ERROR_DEVICE_LOST``, so Qt's own QRhi reports the loss and the next frame takes the lost path by itself
        (``qrhi_lost``, the fault report). A replacement device that cannot be made (``device_create_failures``) is
        retried at each next frame, whose ``frames``/``read`` raise with the reason until it is made."""
        self._module.host_inject_device_lost(self._live(), bool(sticky))

    def set_device_pixel_ratio(self, dpr: float) -> None:
        """Qt Quick renders the host's device pixels at this ratio (its render target's); the content is resized to
        the new logical size."""
        self._module.host_set_dpr(self._live(), float(dpr))

    def read(self, *, deadline_s: float | None = None) -> QuickFrame:
        """Renders one frame and reads Qt Quick's target back at its end, within ``deadline_s`` as ``frames``."""
        handle = self._live()
        raw = (self._module.host_read(handle) if deadline_s is None
               else self._module.host_read(handle, float(deadline_s)))
        return QuickFrame(raw["rgba"], int(raw["width"]), int(raw["height"]), bool(raw["y_up_in_framebuffer"]),
                          int(raw["frame"]), str(raw.get("prime", "")))


__all__ = ["HiddenHost", "Host", "PROBE_OPTIONS", "ProbeReadback", "QuickFrame", "WindowHost"]
