"""The NVIDIA GPU's current graphics clock, load and power, read in process through NVML (``nvml.dll``) for ``--usage``.

Task Manager's and PDH's GPU % is busy time at whatever clock the power governor picked, so the same frame's work
reads 80 % at a low idle clock and 12 % once other load raises it (Native_Core_Vulkan_Audit.md, G2). The usage sample
records the clock beside the % so a reading can be put back on one scale. NVML is the library ``nvidia-smi`` itself
wraps; one ``nvmlDeviceGetClockInfo`` call costs microseconds (ctypes releases the GIL), where spawning
``nvidia-smi`` costs tens of milliseconds a sample.

The load and power are the driver's own (what ``nvidia-smi`` prints), for the whole GPU. They stand beside the Windows
counter because that one counts more than work once a display-wide window is really on a display: Kelp Cathedral at 4K
read 70-75 % there and 24 % hidden, while the driver read 38 and 37 % and the frame's own GPU time was 3.8 ms both ways
(21 Dec).

Absence (no NVIDIA driver, another vendor, a non-Windows host without the library) is found once, logged once, and
every later read returns ``None`` without trying again. A read that fails after a good start (a driver reset) returns
``None`` for that sample and is logged once.
"""
from __future__ import annotations

import ctypes
import os
from typing import Any, Callable, Sequence

from core.logging.logger import get_logger


logger = get_logger(__name__)

_NVML_SUCCESS = 0
_NVML_CLOCK_GRAPHICS = 0
_MAX_DEVICES = 16


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


def default_library_paths() -> tuple[str, ...]:
    """Absolute locations only (never a bare name a planted DLL in the working directory could answer)."""
    if os.name == "nt":
        system_root = os.environ.get("SystemRoot") or r"C:\Windows"
        program_files = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or r"C:\Program Files"
        return (os.path.join(system_root, "System32", "nvml.dll"),
                os.path.join(program_files, "NVIDIA Corporation", "NVSMI", "nvml.dll"))
    return ("libnvidia-ml.so.1",)


class NvmlGraphicsClock:
    """Current graphics clock in MHz of the NVIDIA GPU(s), the highest when there are several (``None`` without NVML).

    Initialised lazily by the first ``read_mhz`` (on the diagnostics task pool, never the GUI thread): ``nvmlInit``
    takes tens of milliseconds once.
    """

    def __init__(self, library_paths: Sequence[str] | None = None,
                 loader: Callable[[str], Any] | None = None) -> None:
        self._paths = tuple(library_paths) if library_paths is not None else default_library_paths()
        self._loader = loader or ctypes.CDLL
        self._lib: Any | None = None
        self._devices: list[ctypes.c_void_p] = []
        self._state = "new"                 # new -> ok | unavailable; close() returns ok to new
        self._read_failure_logged = False

    @property
    def state(self) -> str:
        return self._state

    def _unavailable(self, reason: str) -> None:
        self._state = "unavailable"
        self._lib = None
        self._devices = []
        logger.info("[USAGE] gpu_clock unavailable reason=%s (gpu_clock_mhz=na for this session)", reason)

    def _start(self) -> bool:
        lib = None
        for path in self._paths:
            if os.path.isabs(path) and not os.path.isfile(path):
                continue
            try:
                lib = self._loader(path)
                break
            except OSError:
                continue
        if lib is None:
            self._unavailable("no_nvml_library")
            return False
        try:
            init = getattr(lib, "nvmlInit_v2", None) or lib.nvmlInit
            code = int(init())
            if code != _NVML_SUCCESS:
                self._unavailable(f"nvmlInit_{code}")
                return False
            count = ctypes.c_uint(0)
            get_count = getattr(lib, "nvmlDeviceGetCount_v2", None) or lib.nvmlDeviceGetCount
            code = int(get_count(ctypes.byref(count)))
            get_handle = getattr(lib, "nvmlDeviceGetHandleByIndex_v2", None) or lib.nvmlDeviceGetHandleByIndex
            devices = []
            if code == _NVML_SUCCESS:
                for index in range(min(int(count.value), _MAX_DEVICES)):
                    handle = ctypes.c_void_p()
                    if int(get_handle(ctypes.c_uint(index), ctypes.byref(handle))) == _NVML_SUCCESS:
                        devices.append(handle)
            if not devices:
                self._shutdown(lib)
                self._unavailable(f"no_devices_{code}")
                return False
        except Exception as exc:  # a library without the expected entry points, or a faulting call
            self._shutdown(lib)
            self._unavailable(type(exc).__name__)
            return False
        self._lib, self._devices, self._state = lib, devices, "ok"
        logger.info("[USAGE] gpu_clock source=nvml devices=%d", len(devices))
        return True

    @staticmethod
    def _shutdown(lib: Any) -> None:
        try:
            lib.nvmlShutdown()
        except Exception:
            pass

    def read_mhz(self) -> int | None:
        if self._state == "new" and not self._start():
            return None
        if self._state != "ok" or self._lib is None:
            return None
        best: int | None = None
        failed_code = None
        clock = ctypes.c_uint(0)
        for device in self._devices:
            try:
                code = int(self._lib.nvmlDeviceGetClockInfo(device, _NVML_CLOCK_GRAPHICS, ctypes.byref(clock)))
            except Exception:
                code = -1
            if code == _NVML_SUCCESS:
                best = int(clock.value) if best is None else max(best, int(clock.value))
            else:
                failed_code = code
        if best is None and not self._read_failure_logged:
            self._read_failure_logged = True
            logger.info("[USAGE] gpu_clock read_failed code=%s (na until it reads again; logged once)", failed_code)
        return best

    def read_load(self) -> tuple[int | None, float | None]:
        """The busiest device's load in percent and its power draw in watts, each ``None`` where it cannot be read.
        Follows a ``read_mhz`` of the same sample, which starts the reader and logs its absence or failure."""
        if self._state != "ok" or self._lib is None:
            return None, None
        best: tuple[int | None, float | None] = (None, None)
        for device in self._devices:
            use, milliwatts = _NvmlUtilization(), ctypes.c_uint(0)
            try:
                if int(self._lib.nvmlDeviceGetUtilizationRates(device, ctypes.byref(use))) != _NVML_SUCCESS:
                    continue
                powered = int(self._lib.nvmlDeviceGetPowerUsage(device, ctypes.byref(milliwatts))) == _NVML_SUCCESS
            except Exception:
                continue
            if best[0] is None or int(use.gpu) > best[0]:
                best = int(use.gpu), (int(milliwatts.value) / 1000.0 if powered else None)
        return best

    def close(self) -> None:
        """Give NVML back. A reader that had started may start again on a later read (a restarted service); one
        found unavailable stays so."""
        lib = self._lib
        self._lib, self._devices = None, []
        if lib is not None:
            self._shutdown(lib)
        if self._state == "ok":
            self._state = "new"
