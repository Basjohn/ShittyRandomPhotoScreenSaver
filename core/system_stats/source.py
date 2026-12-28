"""Small, hardware-neutral sources for the System Stats card and S0 probes.

The diagnostic ``--usage`` collector is intentionally not imported here: its
process accounting is neither cheap enough nor semantically valid for a
whole-system card. Product CPU, memory, uptime and aggregate network throughput
share one cheap sample pulse, and so does the GPU, read through its driver's own library (``core.gpu_load``). The
Windows counter candidate below (PDH) was measured and refused; only its probe uses it.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Any, Callable

import psutil


@dataclass(frozen=True)
class CpuRamSample:
    """One immutable whole-system System Stats observation.

    The historical name is retained to avoid a pointless migration of the
    already-shipped CPU/RAM contracts. Uptime and network fields are optional
    trailing state so older focused fixtures remain source-compatible.
    """

    cpu_status: str
    cpu_pct: float | None
    ram_status: str
    ram_used_bytes: int | None
    ram_total_bytes: int | None
    uptime_status: str = "unavailable"
    uptime_seconds: float | None = None
    network_status: str = "warming"
    network_rx_bps: float | None = None
    network_tx_bps: float | None = None
    #: ``ok`` only while load and clock both read well: the card then shows its GPU row, and in no other state.
    gpu_status: str = "unavailable"
    gpu_load_pct: float | None = None
    gpu_clock_mhz: int | None = None
    gpu_power_w: float | None = None


#: A rate over less than this says nothing (a few milliseconds of CPU time read as invalid or as anything): a sample that
#: comes so soon after the last keeps its baseline and its result.
SHORTEST_RATE_SECONDS = 0.9


def _driver_gpu_reader() -> Any:
    from core.gpu_load import GpuLoadReader

    return GpuLoadReader()


class WholeSystemCpuRamSource:
    """Read one cheap OS-maintained whole-system snapshot per admitted pulse.

    CPU and network rates own private cumulative baselines. Uptime is derived
    from one boot-time value captured at source construction. No process/core
    enumeration, network request, driver, second cadence or history owner is
    introduced.

    The GPU is read through the graphics driver's own library (``core.gpu_load``), opened by the first sample after
    ``admit_gpu``: the card calls that when it begins to show, so nothing is loaded before the first picture.
    """

    def __init__(
        self,
        *,
        cpu_times: Callable[[], Any] = psutil.cpu_times,
        virtual_memory: Callable[[], Any] = psutil.virtual_memory,
        net_io_counters: Callable[[], Any] = psutil.net_io_counters,
        boot_time: Callable[[], float] = psutil.boot_time,
        wall_time: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
        sample_cpu: bool = True,
        sample_memory: bool = True,
        sample_uptime: bool = True,
        sample_network: bool = True,
        sample_gpu: bool = False,
        gpu_reader: Callable[[], Any] = _driver_gpu_reader,
    ) -> None:
        self._make_gpu_reader = gpu_reader
        self._sample_gpu = bool(sample_gpu)
        self._gpu_admitted = False
        self._gpu: Any | None = None
        self._gpu_lock = threading.Lock()   # a sample on the worker against ``close``
        self._closed = False
        self._cpu_times = cpu_times
        self._virtual_memory = virtual_memory
        self._net_io_counters = net_io_counters
        self._wall_time = wall_time
        self._monotonic = monotonic
        self._sample_cpu = bool(sample_cpu)
        self._sample_memory = bool(sample_memory)
        self._sample_uptime = bool(sample_uptime)
        self._sample_network = bool(sample_network)
        self._rates_at: float | None = None
        self._cpu: tuple[str, float | None] = ("warming", None)
        self._network: tuple[str, float | None, float | None] = ("warming", None, None)
        self._previous_total: float | None = None
        self._previous_idle: float | None = None
        self._previous_net_rx: int | None = None
        self._previous_net_tx: int | None = None
        if self._sample_uptime:
            try:
                boot = float(boot_time())
            except (TypeError, ValueError, OSError):
                boot = -1.0
            self._boot_time = boot if boot >= 0.0 else None
        else:
            self._boot_time = None

    @staticmethod
    def _totals(times: Any) -> tuple[float, float] | None:
        try:
            values = tuple(float(value) for value in times)
            idle = float(getattr(times, "idle"))
        except (TypeError, ValueError, AttributeError):
            return None
        total = sum(values)
        if total < 0.0 or idle < 0.0 or idle > total:
            return None
        return total, idle

    def _read_cpu(self) -> tuple[str, float | None]:
        totals = self._totals(self._cpu_times())
        if totals is None:
            return "unavailable", None
        total, idle = totals
        previous_total = self._previous_total
        previous_idle = self._previous_idle
        self._previous_total = total
        self._previous_idle = idle
        if previous_total is None or previous_idle is None:
            return "warming", None
        delta_total = total - previous_total
        delta_idle = idle - previous_idle
        if delta_total <= 0.0 or delta_idle < 0.0 or delta_idle > delta_total:
            return "invalid_delta", None
        busy_pct = 100.0 * (delta_total - delta_idle) / delta_total
        if busy_pct < 0.0 or busy_pct > 100.0:
            return "invalid_delta", None
        return "ok", busy_pct

    def _read_ram(self) -> tuple[str, int | None, int | None]:
        try:
            memory = self._virtual_memory()
            total = int(getattr(memory, "total"))
            used = int(getattr(memory, "used"))
        except (TypeError, ValueError, AttributeError, OSError):
            return "unavailable", None, None
        if total <= 0 or used < 0 or used > total:
            return "invalid", None, None
        return "ok", used, total

    def _read_uptime(self) -> tuple[str, float | None]:
        boot = self._boot_time
        if boot is None:
            return "unavailable", None
        try:
            seconds = float(self._wall_time()) - boot
        except (TypeError, ValueError, OSError):
            return "unavailable", None
        if seconds < 0.0:
            return "invalid", None
        return "ok", seconds

    def _read_rates(self) -> None:
        """CPU and network: what they did since their last reading, over a stretch long enough to say it."""
        now = float(self._monotonic())
        elapsed = None if self._rates_at is None else now - self._rates_at
        if elapsed is not None and 0.0 <= elapsed < SHORTEST_RATE_SECONDS:
            return
        self._rates_at = now
        if self._sample_cpu:
            self._cpu = self._read_cpu()
        if self._sample_network:
            self._network = self._read_network(elapsed)

    def _read_network(self, elapsed: float | None) -> tuple[str, float | None, float | None]:
        try:
            counters = self._net_io_counters()
            rx = int(getattr(counters, "bytes_recv"))
            tx = int(getattr(counters, "bytes_sent"))
        except (TypeError, ValueError, AttributeError, OSError):
            return "unavailable", None, None
        previous_rx = self._previous_net_rx
        previous_tx = self._previous_net_tx
        self._previous_net_rx = rx
        self._previous_net_tx = tx
        if rx < 0 or tx < 0 or previous_rx is None or previous_tx is None or elapsed is None:
            return "warming", None, None
        delta_rx = rx - previous_rx
        delta_tx = tx - previous_tx
        if elapsed <= 0.0 or delta_rx < 0 or delta_tx < 0:
            return "invalid_delta", None, None
        return "ok", delta_rx / elapsed, delta_tx / elapsed

    def admit_gpu(self) -> bool:
        """The card shows from now on: the next sample may open the driver's library. True if that brings a figure."""
        first, self._gpu_admitted = not self._gpu_admitted, True
        return first and self._sample_gpu

    def _read_gpu(self) -> tuple[str, float | None, int | None, float | None]:
        with self._gpu_lock:
            if self._closed or not self._gpu_admitted:
                return "warming", None, None, None
            if self._gpu is None:
                self._gpu = self._make_gpu_reader()
            reading = self._gpu.read()
            ended = self._gpu.ended
        if reading is None:                     # a reader with a fresh start left may still bring one
            return "unavailable" if ended else "warming", None, None, None
        return "ok", reading.load_pct, reading.clock_mhz, reading.power_w

    def holds_gpu(self) -> bool:
        """Whether ``close`` may take the driver's time: not for the GUI thread. From the admission on: a sample under way
        may open the library at any moment, and ``close`` would wait for it."""
        return self._sample_gpu and self._gpu_admitted and not self._closed

    def close(self) -> None:
        with self._gpu_lock:
            self._closed = True
            gpu, self._gpu = self._gpu, None
            if gpu is not None:
                gpu.close()

    def sample(self) -> CpuRamSample:
        """Read only enabled metrics once on the shared pulse.

        Metric selection never creates another cadence owner: disabled metrics are
        skipped inside this existing aggregate observation and publish explicit
        ``disabled`` state that the presentation already omits.
        """

        if self._sample_cpu or self._sample_network:
            self._read_rates()
        cpu_status, cpu_pct = (
            self._cpu if self._sample_cpu else ("disabled", None)
        )
        ram_status, ram_used, ram_total = (
            self._read_ram()
            if self._sample_memory
            else ("disabled", None, None)
        )
        uptime_status, uptime_seconds = (
            self._read_uptime() if self._sample_uptime else ("disabled", None)
        )
        network_status, network_rx_bps, network_tx_bps = (
            self._network
            if self._sample_network
            else ("disabled", None, None)
        )
        gpu_status, gpu_load_pct, gpu_clock_mhz, gpu_power_w = (
            self._read_gpu() if self._sample_gpu else ("disabled", None, None, None)
        )
        return CpuRamSample(
            cpu_status,
            cpu_pct,
            ram_status,
            ram_used,
            ram_total,
            uptime_status,
            uptime_seconds,
            network_status,
            network_rx_bps,
            network_tx_bps,
            gpu_status,
            gpu_load_pct,
            gpu_clock_mhz,
            gpu_power_w,
        )
