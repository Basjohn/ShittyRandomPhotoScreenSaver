"""The NVIDIA driver's own library (NVML: ``nvml.dll``, ``libnvidia-ml.so.1``), read inside our process.

It is what ``nvidia-smi`` wraps: starting it takes 14 to 39 ms once, a call some 0.01 ms (ctypes releases the GIL), where
a started program costs tens of milliseconds a reading. ``nvmlInit`` counts its users, so the System Stats card and
``--usage`` may each hold a reader of their own: the second start costs nothing, and the library goes with the last.

Task Manager's and PDH's GPU % is busy time at whatever clock the power governor picked, so the same frame's work reads
80 % at a low idle clock and 12 % once other load raises it (Native_Core_Vulkan_Audit.md, G2). The Windows counter also
counts more than work once a display-wide window is really on a display: Kelp Cathedral at 4K read 70-75 % there and
24 % hidden, while the driver read 38 and 37 % and the frame's own GPU time was 3.8 ms both ways (21 Dec).

What is read is the moment, not an average since the last reading (measured 26 Dec, RTX 4090, driver 610.88): the
driver keeps a history of the busy % and of the power but none of the clock, a busy average does not go with one
moment's clock, and that history alone costs 0.21 ms where a whole reading here costs 0.08.

Absence (no NVIDIA driver, another maker, no library) is found once, and every later read returns ``None`` without
trying again. A read that fails after a good start (a driver reset) returns ``None`` for that sample.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from core.logging.logger import get_logger


logger = get_logger(__name__)

_NVML_SUCCESS = 0
_NVML_CLOCK_GRAPHICS = 0
_MAX_DEVICES = 16
#: The driver's reason for a clock below what the card could run: there is too little work.
_HELD_FOR_LACK_OF_WORK = 0x1


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


@dataclass(frozen=True)
class CardFigures:
    """What one card's driver says at one moment."""

    #: The driver's own number of the card: it stays the card's when another one does not answer.
    index: int
    busy_pct: int
    clock_mhz: int
    #: The highest clock the driver names; a card under full load may stay well below it.
    named_highest_mhz: int
    #: The clock is low because there is little to do, and would rise with work.
    clock_to_spare: bool
    #: Nothing at all holds the clock, no limit either: it is the card's full clock.
    clock_unheld: bool
    power_w: float | None


def default_library_paths() -> tuple[str, ...]:
    """Absolute locations only (never a bare name a planted DLL in the working directory could answer)."""
    if os.name == "nt":
        system_root = os.environ.get("SystemRoot") or r"C:\Windows"
        program_files = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or r"C:\Program Files"
        return (os.path.join(system_root, "System32", "nvml.dll"),
                os.path.join(program_files, "NVIDIA Corporation", "NVSMI", "nvml.dll"))
    return ("libnvidia-ml.so.1",)


def installed() -> bool:
    """Whether an NVIDIA driver is on this machine: one look at the disk, nothing loaded."""
    if os.name == "nt":
        return any(os.path.isfile(path) for path in default_library_paths())
    return os.path.exists("/proc/driver/nvidia/version")


class NvmlGpu:
    """The NVIDIA card(s) of this machine; with several, each read answers for the busiest or fastest one.

    Started by the first ``read_mhz`` or ``read_figures``, on a worker and never on the GUI thread. ``log_tag`` heads its
    log lines, each written once; without one it writes nothing and ``reason`` says why nothing was read.
    """

    def __init__(self, library_paths: Sequence[str] | None = None,
                 loader: Callable[[str], Any] | None = None, *, log_tag: str | None = "[USAGE] gpu_clock") -> None:
        self._paths = tuple(library_paths) if library_paths is not None else default_library_paths()
        self._loader = loader or ctypes.CDLL
        self._log_tag = log_tag
        self._lib: Any | None = None
        self._devices: dict[int, ctypes.c_void_p] = {}
        self._named_highest: dict[int, int] = {}
        self._state = "new"                 # new -> ok | unavailable; close() returns ok to new
        self._read_failure_logged = False
        self.reason = ""

    @property
    def state(self) -> str:
        return self._state

    def _log(self, message: str, *values: object) -> None:
        if self._log_tag is not None:
            logger.info("%s " + message, self._log_tag, *values)

    def _unavailable(self, reason: str) -> None:
        self._state = "unavailable"
        self._lib = None
        self._devices = {}
        self.reason = reason
        self._log("unavailable reason=%s (gpu_clock_mhz=na for this session)", reason)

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
            devices = {}
            if code == _NVML_SUCCESS:
                for index in range(min(int(count.value), _MAX_DEVICES)):
                    handle = ctypes.c_void_p()
                    if int(get_handle(ctypes.c_uint(index), ctypes.byref(handle))) == _NVML_SUCCESS:
                        devices[index] = handle
            if not devices:
                self._shutdown(lib)
                self._unavailable(f"no_devices_{code}")
                return False
        except Exception as exc:  # a library without the expected entry points, or a faulting call
            self._shutdown(lib)
            self._unavailable(type(exc).__name__)
            return False
        self._lib, self._devices, self._state = lib, devices, "ok"
        self._named_highest = {}
        self._log("source=nvml devices=%d", len(devices))
        return True

    @staticmethod
    def _shutdown(lib: Any) -> None:
        try:
            lib.nvmlShutdown()
        except Exception:
            pass

    def _ready(self) -> bool:
        if self._state == "new" and not self._start():
            return False
        return self._state == "ok" and self._lib is not None

    def _call(self, name: str, device: ctypes.c_void_p, out: Any, *before: Any) -> int:
        """One NVML getter; its code, or -1 where the library has no such call or it faulted."""
        try:
            return int(getattr(self._lib, name)(device, *before, ctypes.byref(out)))
        except Exception:
            return -1

    def _read_clock(self, device: ctypes.c_void_p) -> tuple[int, int]:
        clock = ctypes.c_uint(0)
        code = self._call("nvmlDeviceGetClockInfo", device, clock, _NVML_CLOCK_GRAPHICS)
        return code, int(clock.value)

    def _read_power(self, device: ctypes.c_void_p) -> float | None:
        milliwatts = ctypes.c_uint(0)
        code = self._call("nvmlDeviceGetPowerUsage", device, milliwatts)
        return int(milliwatts.value) / 1000.0 if code == _NVML_SUCCESS else None

    def read_mhz(self) -> int | None:
        """The highest graphics clock of the moment."""
        if not self._ready():
            return None
        best: int | None = None
        failed_code = None
        for device in self._devices.values():
            code, clock = self._read_clock(device)
            if code == _NVML_SUCCESS:
                best = clock if best is None else max(best, clock)
            else:
                failed_code = code
        if best is None:
            self._read_failed("clock", failed_code)
        return best

    def _read_failed(self, what: str, code: int | None) -> None:
        self.reason = f"{what}_{code}"
        if not self._read_failure_logged:
            self._read_failure_logged = True
            self._log("read_failed code=%s (na until it reads again; logged once)", code)

    def read_load(self) -> tuple[int | None, float | None]:
        """The busiest card's busy time in percent and its power draw in watts, each ``None`` where it cannot be read.
        Follows a ``read_mhz`` of the same sample, which starts the reader and logs its absence or failure."""
        if self._state != "ok" or self._lib is None:
            return None, None
        best: tuple[int | None, float | None] = (None, None)
        for device in self._devices.values():
            use = _NvmlUtilization()
            if self._call("nvmlDeviceGetUtilizationRates", device, use) != _NVML_SUCCESS:
                continue
            if best[0] is None or int(use.gpu) > best[0]:
                best = int(use.gpu), self._read_power(device)
        return best

    def read_figures(self) -> tuple[CardFigures, ...]:
        """Every card that answers whole at this moment. Without one, ``reason`` names the call that failed."""
        if not self._ready():
            return ()
        cards = []
        for index, device in self._devices.items():
            use, why, highest = _NvmlUtilization(), ctypes.c_ulonglong(0), ctypes.c_uint(0)
            code, clock = self._read_clock(device)
            if code != _NVML_SUCCESS:
                self._read_failed("clock", code)
                continue
            code = self._call("nvmlDeviceGetUtilizationRates", device, use)
            if code != _NVML_SUCCESS:
                self._read_failed("busy", code)
                continue
            code = self._call("nvmlDeviceGetCurrentClocksThrottleReasons", device, why)
            if code != _NVML_SUCCESS:
                self._read_failed("clock_reasons", code)
                continue
            if index not in self._named_highest:            # it never changes: asked once a start
                code = self._call("nvmlDeviceGetMaxClockInfo", device, highest, _NVML_CLOCK_GRAPHICS)
                if code != _NVML_SUCCESS:
                    self._read_failed("highest_clock", code)
                    continue
                self._named_highest[index] = int(highest.value)
            cards.append(CardFigures(index, int(use.gpu), clock, self._named_highest[index],
                                     bool(int(why.value) & _HELD_FOR_LACK_OF_WORK), int(why.value) == 0,
                                     self._read_power(device)))
        return tuple(cards)

    def close(self) -> None:
        """Give NVML back. A reader that had started may start again on a later read (a restarted service); one
        found unavailable stays so."""
        lib = self._lib
        self._lib, self._devices = None, {}
        if lib is not None:
            self._shutdown(lib)
        if self._state == "ok":
            self._state = "new"
