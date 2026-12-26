"""Low-pressure whole-process resource telemetry for ``--usage`` runs."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

import psutil

from core.gpu_load import text_seconds
from core.logging.logger import get_logger
from core.threading.manager import TaskPriority, ThreadManager, ThreadPoolType


logger = get_logger(__name__)

DEFAULT_USAGE_INTERVAL_MS = 15_000
_MB = 1024.0 * 1024.0

# How many samples pass between child-topology/thread-count refreshes. The old
# Windows path used psutil ``children(recursive=True)`` + ``num_threads()``; both
# route through a GIL-held ``NtQuerySystemInformation`` snapshot and the
# 2026-09-14 soak correlated those refreshes with ~80-144 ms collection and
# ~70-156 ms frame maxima. Windows now resolves the same information through a
# Toolhelp process snapshot whose kernel calls are made via ctypes (GIL released).
# Non-Windows platforms retain the psutil fallback. Every sample still reports
# fresh RSS/USS/CPU/handles/IO against the cached live-process set. 8 samples ~=
# 2 min at the default 15 s interval.
DEFAULT_HEAVY_REFRESH_SAMPLES = 8

_PID_PREFIX = re.compile(r"^pid_\d+_")
_DEFAULT_CLOCK_READER = object()


def _mb(value: int | float) -> float:
    return max(0.0, float(value)) / _MB


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _fmt(value: float | int | None, decimals: int = 1) -> str:
    if value is None:
        return "na"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{decimals}f}"


@dataclass(frozen=True)
class ProcessUsageSnapshot:
    pids: tuple[int, ...]
    process_count: int
    child_count: int
    cpu_app_pct: float
    cpu_main_pct: float
    cpu_system_pct: float
    rss_app_mb: float
    rss_main_mb: float
    rss_children_mb: float
    private_app_mb: float | None
    private_main_mb: float | None
    private_children_mb: float | None
    uss_app_mb: float | None
    uss_main_mb: float | None
    uss_children_mb: float | None
    vms_app_mb: float
    threads_app: int
    handles_app: int | None
    handles_main: int | None
    io_read_mb: float | None
    io_write_mb: float | None
    cpu_primed: bool


@dataclass(frozen=True)
class GpuUsageSnapshot:
    supported: bool
    active: bool
    status: str
    busy_pct: float | None = None
    engine_sum_pct: float | None = None
    vram_supported: bool = False
    vram_dedicated_mb: float | None = None
    vram_shared_mb: float | None = None
    query_generation: int = 0
    engine_counter_count: int = 0
    dedicated_counter_count: int = 0
    shared_counter_count: int = 0
    # The machine around the saver (Native_Core_Vulkan_Audit.md G2 point 4): the graphics clock at the sample's time
    # stamp (NVML), and the busiest 3D engine's utilisation summed over every process for the window (PDH wildcard).
    clock_mhz: int | None = None
    system_3d_pct: float | None = None
    # The NVIDIA driver's own load and power for the whole GPU at the time stamp: the Windows counters above read about
    # double for a display-wide window on a display (``core.gpu_load.nvml``).
    nvidia_pct: int | None = None
    power_w: float | None = None


def system_3d_engine_pct(readings: Mapping[str, float]) -> float | None:
    """Busiest 3D engine's utilisation over every process, from ``GPU Engine`` instance -> value readings.

    Instances are ``pid_<pid>_luid_..._phys_<n>_eng_<n>_engtype_3D``: summing one engine over its processes gives
    Task Manager's 3D graph for that adapter. The maximum over engines keeps a second adapter (an idle iGPU) from
    adding to it; with one 3D engine it equals the plain sum ``tools/visualizer_live_check.py`` reports as
    ``all_3d_pct``. ``None`` when no 3D engine is listed.
    """
    totals: dict[str, float] = {}
    for instance, value in readings.items():
        if not str(instance).lower().endswith("engtype_3d"):
            continue
        engine = _PID_PREFIX.sub("", str(instance).lower(), count=1)
        totals[engine] = totals.get(engine, 0.0) + max(0.0, float(value))
    return max(totals.values()) if totals else None


class ProcessUsageCollector:
    """Collect main-process and recursive child totals without blocking intervals.

    Child topology and thread counts refresh on a slow sub-cadence
    (``heavy_refresh_samples``). On Windows that refresh uses a Toolhelp process
    snapshot so native enumeration does not hold the Python GIL; non-Windows (or
    a Windows Toolhelp failure) retains the psutil fallback. Cheap per-process
    metrics (RSS, USS, CPU, handles, IO) still run every sample against the
    cached live-process set, so memory/leak fidelity is unchanged; only child
    topology and the thread count carry forward between refreshes.
    """

    def __init__(
        self,
        process: psutil.Process | None = None,
        *,
        heavy_refresh_samples: int = DEFAULT_HEAVY_REFRESH_SAMPLES,
        topology_snapshot_provider: Callable[[int], Mapping[int, int]] | None = None,
        unique_set_size_provider: Callable[[int], int] | None = None,
    ) -> None:
        self._main = process or psutil.Process(os.getpid())
        self._processes: dict[int, psutil.Process] = {self._main.pid: self._main}
        self._excluded_pids: set[int] = set()
        self._sample_count = 0
        self._heavy_refresh_samples = max(1, int(heavy_refresh_samples))
        # Force a heavy refresh (topology + thread count) on the first collect.
        self._samples_since_heavy = self._heavy_refresh_samples
        self._last_threads_app = 0
        # Per-process thread counts from the last heavy refresh (Toolhelp's map, or the psutil fallback's
        # num_threads), carried forward like ``threads_app``; and the last sample's per-process values, read in the
        # sample's own per-process pass (no extra OS call): the labelled breakdown of a named child (slice 5.7: the
        # Visualizer's engine worker).
        self._threads_by_pid: dict[int, int] = {}
        self.last_process_breakdown: dict[int, dict[str, float | int | None]] = {}
        # Named PIDs that already forced a topology refresh (``expect_pids``), kept only while they are still named; and
        # the processes the current sample's refresh added, whose first CPU read covers no interval (checkpoint audit
        # 10, A10-L2).
        self._refreshed_for_pids: set[int] = set()
        self._primed_this_sample: set[int] = set()
        self.last_sample_was_heavy = False
        self.last_topology_source = "uninitialized"
        self._topology_fallback_logged = False
        if topology_snapshot_provider is not None:
            self._topology_snapshot_provider = topology_snapshot_provider
        elif os.name == "nt" and isinstance(self._main, psutil.Process):
            # Only auto-wire native Windows topology for a real psutil.Process.
            # Test doubles/custom collectors retain the explicit psutil-style
            # seam unless they inject a provider, which keeps this constructor
            # deterministic on Windows as well as non-Windows hosts.
            try:
                from core.performance.windows_process_snapshot import (
                    snapshot_process_tree_threads,
                )

                self._topology_snapshot_provider = snapshot_process_tree_threads
            except Exception:
                self._topology_snapshot_provider = None
        else:
            self._topology_snapshot_provider = None
        # Per-process USS on every sample. psutil's ``memory_full_info()`` walks the whole working set with the GIL
        # held (milliseconds per process, growing with its resident size: the one costly per-process read, and what
        # every further process of the tree added to a sample). On Windows the same count is read with the GIL
        # released (``windows_working_set``); elsewhere, and for test doubles, psutil's stays.
        self._uss_fallback_logged = False
        self._working_set_reader: Any | None = None       # owns the process handles it keeps between samples
        if unique_set_size_provider is not None:
            self._unique_set_size_provider = unique_set_size_provider
        elif os.name == "nt" and isinstance(self._main, psutil.Process):
            try:
                from core.performance.windows_working_set import WorkingSetReader

                self._working_set_reader = WorkingSetReader()
                self._unique_set_size_provider = self._working_set_reader.unique_set_size
            except Exception:
                self._unique_set_size_provider = None
        else:
            self._unique_set_size_provider = None
        self._prime_cpu(self._main)
        psutil.cpu_percent(interval=None)

    def exclude_pid(self, pid: int | None) -> None:
        """Exclude a diagnostic helper process from app aggregate telemetry."""

        if pid is None:
            return
        value = int(pid)
        if value <= 0 or value == self._main.pid:
            return
        self._excluded_pids.add(value)
        self._processes.pop(value, None)

    def expect_pids(self, pids: Iterable[int | None]) -> None:
        """Named children the next sample must see (slice 5.7: the engine worker's PID from its supervisor): one not
        yet in the cached tree makes the next sample a topology refresh, so a child spawned between the slow refreshes
        is measured from the next sample instead of up to ``heavy_refresh_samples`` later. Nothing changes while every
        named child is known (at rest: none is named, and an empty call only forgets).

        Once per distinct PID (checkpoint audit 10, A10-L2): a named PID the refresh did not find (a worker that died
        while its supervisor still names it, until the heartbeat reaps it) is not refreshed for again on every sample
        (each refresh ~10 ms of mostly GIL-held enumeration); it is measured if a later slow refresh finds it. A PID
        no longer named is forgotten, so a later worker that reuses it is refreshed for."""
        named = {int(pid) for pid in pids if pid is not None and int(pid) > 0}
        self._refreshed_for_pids &= named
        unseen = {pid for pid in named
                  if pid not in self._processes and pid not in self._excluded_pids and pid not in self._refreshed_for_pids}
        if unseen:
            self._refreshed_for_pids |= unseen
            self._samples_since_heavy = self._heavy_refresh_samples

    @staticmethod
    def _log_topology_change(change: str, process: psutil.Process, threads: int | None) -> None:
        """Name each process entering or leaving the sampled tree (only on topology change, never per sample).

        The sample's cost scales with the tree: a run whose tree grew from 3 to 7 processes and 233 threads made
        each 15 s sample ~95 ms, much of it GIL-held, and every thread hitched (2026-10-31). Counts alone could
        not say which processes they were.
        """
        try:
            name, parent = process.name(), process.ppid()
        except (psutil.Error, OSError):
            name, parent = "<gone>", None
        logger.info("[USAGE] topology %s pid=%d name=%s parent=%s threads=%s", change, process.pid, name, parent,
                    "na" if threads is None else threads)

    @staticmethod
    def _prime_cpu(process: psutil.Process) -> None:
        try:
            process.cpu_percent(interval=None)
        except (psutil.Error, OSError):
            pass

    def _refresh_topology(self) -> tuple[list[psutil.Process], int | None, str]:
        """Re-enumerate recursive children and prune dead cached process objects.

        On Windows the preferred provider uses Toolhelp rather than psutil's
        GIL-held system snapshot. It returns ``pid -> thread_count`` for the
        main process and all recursive descendants, so the same refresh also
        replaces the old per-process ``num_threads()`` calls.
        """

        provider = self._topology_snapshot_provider
        if provider is not None:
            try:
                discovered = {
                    int(pid): max(0, int(thread_count))
                    for pid, thread_count in provider(self._main.pid).items()
                    if int(pid) > 0
                }
                discovered.setdefault(self._main.pid, 0)
                live: list[psutil.Process] = [self._main]
                live_pids = {self._main.pid}
                for pid in sorted(discovered):
                    if pid in live_pids or pid in self._excluded_pids:
                        continue
                    cached = self._processes.get(pid)
                    if cached is None:
                        try:
                            cached = psutil.Process(pid)
                        except (psutil.Error, OSError):
                            continue
                        self._processes[pid] = cached
                        self._prime_cpu(cached)
                        self._primed_this_sample.add(pid)
                        self._log_topology_change("added", cached, discovered.get(pid, 0))
                    live.append(cached)
                    live_pids.add(pid)
                for pid, process in self._processes.items():
                    if pid not in live_pids:
                        self._log_topology_change("removed", process, None)
                self._processes = {
                    pid: process
                    for pid, process in self._processes.items()
                    if pid in live_pids and pid not in self._excluded_pids
                }
                self._threads_by_pid = {pid: discovered.get(pid, 0) for pid in live_pids}
                threads_app = sum(self._threads_by_pid.values())
                return live, threads_app, "toolhelp"
            except Exception:
                if not self._topology_fallback_logged:
                    logger.warning(
                        "[USAGE] Windows Toolhelp topology snapshot failed; "
                        "falling back to psutil heavy enumeration",
                        exc_info=True,
                    )
                    self._topology_fallback_logged = True

        try:
            children = self._main.children(recursive=True)
        except (psutil.Error, OSError):
            children = []

        live = [self._main]
        live_pids = {self._main.pid}
        for child in children:
            if child.pid in live_pids or child.pid in self._excluded_pids:
                continue
            cached = self._processes.get(child.pid)
            if cached is None:
                cached = child
                self._processes[child.pid] = cached
                self._prime_cpu(cached)
                self._primed_this_sample.add(child.pid)
            live.append(cached)
            live_pids.add(child.pid)

        self._processes = {
            pid: process
            for pid, process in self._processes.items()
            if pid in live_pids and pid not in self._excluded_pids
        }
        return live, None, "psutil"

    def close(self) -> None:
        """Give back what the collector keeps between samples (the working-set reader's process handles)."""
        reader = self._working_set_reader
        if reader is not None:
            reader.close()

    def _unique_set_size(self, process: psutil.Process) -> int | None:
        """One process's USS in bytes, or None when it cannot be read (the process went, or is not ours to read)."""
        provider = self._unique_set_size_provider
        if provider is not None:
            try:
                return int(provider(process.pid))
            except OSError:
                # This process only (exited between the topology refresh and this read, or refused): psutil's read
                # below reports the same condition its own way.
                pass
            except Exception:
                if not self._uss_fallback_logged:
                    logger.warning("[USAGE] Native unique-set-size read failed; falling back to psutil's GIL-held "
                                   "working-set walk", exc_info=True)
                    self._uss_fallback_logged = True
                self._unique_set_size_provider = None
        try:
            return getattr(process.memory_full_info(), "uss", None)
        except (psutil.Error, OSError, AttributeError):
            return None

    def collect(self) -> ProcessUsageSnapshot:
        # Refresh process topology/thread counts only on the slow sub-cadence.
        # Between refreshes, reuse cached process objects; dead children naturally
        # drop out because their cheap per-process reads raise and are skipped.
        self._samples_since_heavy += 1
        heavy_sample = self._samples_since_heavy >= self._heavy_refresh_samples
        topology_threads: int | None = None
        self._primed_this_sample.clear()
        if heavy_sample:
            self._samples_since_heavy = 0
            processes, topology_threads, topology_source = self._refresh_topology()
        else:
            processes = list(self._processes.values())
            topology_source = "cached"
        self.last_sample_was_heavy = heavy_sample
        self.last_topology_source = topology_source

        main_cpu = 0.0
        app_cpu = 0.0
        rss_main = 0
        rss_app = 0
        private_app = 0
        private_main = 0
        private_available = True
        uss_app = 0
        uss_main = 0
        uss_available = True
        vms_app = 0
        threads_app = 0
        handles_app = 0
        handles_main = 0
        handles_available = True
        io_read = 0
        io_write = 0
        io_available = True
        live_pids: list[int] = []
        breakdown: dict[int, dict[str, float | int | None]] = {}
        if heavy_sample and topology_threads is None:
            self._threads_by_pid = {}

        for process in processes:
            try:
                cpu: float | None = max(0.0, float(process.cpu_percent(interval=None)))
                memory = process.memory_info()
                live_pids.append(process.pid)
            except (psutil.Error, OSError):
                continue

            if process.pid in self._primed_this_sample:
                # Primed by this sample's own refresh: its read covers microseconds, not the cadence, so it is no
                # measurement (``na`` in the labelled breakdown, left out of the app's total; A10-L2).
                cpu = None
            else:
                app_cpu += cpu
            rss = int(getattr(memory, "rss", 0) or 0)
            breakdown[process.pid] = {"cpu_pct": cpu, "rss_mb": _mb(rss)}
            rss_app += rss
            vms_app += int(getattr(memory, "vms", 0) or 0)
            if process.pid == self._main.pid:
                main_cpu = cpu
                rss_main = rss

            private_value = getattr(memory, "private", None)
            if private_value is None:
                private_available = False
            else:
                private_app += int(private_value)
                if process.pid == self._main.pid:
                    private_main = int(private_value)

            uss_value = self._unique_set_size(process)
            if uss_value is None:
                uss_available = False
            else:
                uss_app += int(uss_value)
                if process.pid == self._main.pid:
                    uss_main = int(uss_value)

            # On Windows Toolhelp already supplied thread counts for the whole
            # process tree without the old GIL-held psutil calls. The psutil
            # path is retained as a fallback/non-Windows implementation.
            if heavy_sample and topology_threads is None:
                try:
                    process_threads = int(process.num_threads())
                except (psutil.Error, OSError, AttributeError):
                    pass
                else:
                    threads_app += process_threads
                    self._threads_by_pid[process.pid] = process_threads
            breakdown[process.pid]["threads"] = self._threads_by_pid.get(process.pid)

            try:
                proc_handles = int(process.num_handles())
            except (psutil.Error, OSError, AttributeError):
                handles_available = False
            else:
                handles_app += proc_handles
                if process.pid == self._main.pid:
                    handles_main = proc_handles

            try:
                io = process.io_counters()
                io_read += int(getattr(io, "read_bytes", 0) or 0)
                io_write += int(getattr(io, "write_bytes", 0) or 0)
            except (psutil.Error, OSError, AttributeError):
                io_available = False

        # Thread count is only re-measured on the heavy sub-cadence; carry the
        # last measured value forward on light samples so the field stays
        # populated for leak/plateau tracking without a per-sample GIL stall.
        if heavy_sample:
            if topology_threads is not None:
                threads_app = topology_threads
            self._last_threads_app = threads_app
        else:
            threads_app = self._last_threads_app

        self.last_process_breakdown = breakdown
        reader = self._working_set_reader
        if reader is not None:
            reader.retain(live_pids)                  # a process that left the tree gives its handle back
        system_cpu = max(0.0, float(psutil.cpu_percent(interval=None)))
        snapshot = ProcessUsageSnapshot(
            pids=tuple(sorted(live_pids)),
            process_count=len(live_pids),
            child_count=max(0, len(live_pids) - 1),
            cpu_app_pct=app_cpu,
            cpu_main_pct=main_cpu,
            cpu_system_pct=system_cpu,
            rss_app_mb=_mb(rss_app),
            rss_main_mb=_mb(rss_main),
            rss_children_mb=_mb(max(0, rss_app - rss_main)),
            private_app_mb=_mb(private_app) if private_available else None,
            private_main_mb=_mb(private_main) if private_available else None,
            private_children_mb=(
                _mb(max(0, private_app - private_main))
                if private_available
                else None
            ),
            uss_app_mb=_mb(uss_app) if uss_available else None,
            uss_main_mb=_mb(uss_main) if uss_available else None,
            uss_children_mb=(
                _mb(max(0, uss_app - uss_main)) if uss_available else None
            ),
            vms_app_mb=_mb(vms_app),
            threads_app=threads_app,
            handles_app=handles_app if handles_available else None,
            handles_main=handles_main if handles_available else None,
            io_read_mb=_mb(io_read) if io_available else None,
            io_write_mb=_mb(io_write) if io_available else None,
            cpu_primed=self._sample_count > 0,
        )
        self._sample_count += 1
        return snapshot


class WindowsGpuUsageCollector:
    """Read process-scoped Windows GPU Engine and GPU Process Memory counters.

    The same query also holds one wildcard ``GPU Engine(*)`` counter for the machine's 3D share (every process), and
    each sample reads the GPU clock through ``clock_reader`` (NVML by default; ``None`` disables it).
    """

    def __init__(self, refresh_seconds: float = 300.0, clock_reader: Any = _DEFAULT_CLOCK_READER) -> None:
        self._refresh_seconds = max(15.0, float(refresh_seconds))
        self._pdh: Any | None = None
        self._query: Any | None = None
        self._engine_counters: list[Any] = []
        self._dedicated_counters: list[Any] = []
        self._shared_counters: list[Any] = []
        self._system_engine_counter: Any | None = None
        self._pids: tuple[int, ...] = ()
        self._last_rebuild = 0.0
        self._query_generation = 0
        if clock_reader is _DEFAULT_CLOCK_READER:
            from core.gpu_load.nvml import NvmlGpu

            clock_reader = NvmlGpu()
        self._clock_reader = clock_reader
        self._load: tuple[int | None, float | None] = (None, None)     # the sample's NVIDIA load and power
        try:
            import win32pdh

            self._pdh = win32pdh
        except (ImportError, OSError):
            self._pdh = None

    @staticmethod
    def _matches_pid(instance: str, pids: Iterable[int]) -> bool:
        lowered = instance.lower()
        return any(f"pid_{pid}_" in lowered for pid in pids)

    def _close_query(self) -> None:
        if self._pdh is not None and self._query is not None:
            try:
                self._pdh.CloseQuery(self._query)
            except Exception:
                pass
        self._query = None
        self._engine_counters = []
        self._dedicated_counters = []
        self._shared_counters = []
        self._system_engine_counter = None

    def close(self) -> None:
        self._close_query()
        reader = self._clock_reader
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass

    def _read_clock(self) -> int | None:
        reader = self._clock_reader
        if reader is None:
            return None
        try:
            return reader.read_mhz()
        except Exception:
            # The reader logs its own absence once; an unexpected raise disables it rather than repeat every sample.
            logger.warning("[USAGE] gpu_clock reader raised; gpu_clock_mhz=na for this session", exc_info=True)
            self._clock_reader = None
            return None

    def _read_load(self) -> tuple[int | None, float | None]:
        read = getattr(self._clock_reader, "read_load", None)
        return (None, None) if read is None else read()

    def _system_3d_pct(self) -> float | None:
        counter = self._system_engine_counter
        if self._pdh is None or counter is None:
            return None
        try:
            readings = self._pdh.GetFormattedCounterArray(counter, self._pdh.PDH_FMT_DOUBLE)
        except Exception:
            # One window's array can be refused while instances come and go: na for this sample only.
            return None
        return system_3d_engine_pct(readings or {})

    def _has_process_counters(self) -> bool:
        return bool(self._engine_counters or self._dedicated_counters or self._shared_counters)

    def _add_counter(self, object_name: str, instance: str, counter_name: str) -> Any | None:
        if self._pdh is None or self._query is None:
            return None
        try:
            path = self._pdh.MakeCounterPath(
                (None, object_name, instance, None, -1, counter_name)
            )
            return self._pdh.AddCounter(self._query, path)
        except Exception:
            return None

    def _rebuild(self, pids: tuple[int, ...], now: float) -> None:
        self._close_query()
        self._query_generation += 1
        self._pids = pids
        self._last_rebuild = now
        if self._pdh is None or not pids:
            return

        try:
            self._query = self._pdh.OpenQuery()
            _counters, engine_instances = self._pdh.EnumObjectItems(
                None,
                None,
                "GPU Engine",
                self._pdh.PERF_DETAIL_WIZARD,
            )
            for instance in dict.fromkeys(engine_instances):
                if not self._matches_pid(instance, pids):
                    continue
                counter = self._add_counter(
                    "GPU Engine", instance, "Utilization Percentage"
                )
                if counter is not None:
                    self._engine_counters.append(counter)

            _counters, memory_instances = self._pdh.EnumObjectItems(
                None,
                None,
                "GPU Process Memory",
                self._pdh.PERF_DETAIL_WIZARD,
            )
            for instance in dict.fromkeys(memory_instances):
                if not self._matches_pid(instance, pids):
                    continue
                dedicated = self._add_counter(
                    "GPU Process Memory", instance, "Dedicated Usage"
                )
                shared = self._add_counter(
                    "GPU Process Memory", instance, "Shared Usage"
                )
                if dedicated is not None:
                    self._dedicated_counters.append(dedicated)
                if shared is not None:
                    self._shared_counters.append(shared)

            # One wildcard counter for the machine's 3D share: PDH expands its instances at every collect, so it
            # follows processes that start or exit between rebuilds at a fixed cardinality of one (R-84).
            self._system_engine_counter = self._add_counter(
                "GPU Engine", "*", "Utilization Percentage"
            )

            if not (self._has_process_counters() or self._system_engine_counter is not None):
                self._close_query()
                return
            self._pdh.CollectQueryData(self._query)
        except Exception:
            self._close_query()

    def _values(self, counters: Iterable[Any], fmt: int) -> list[float]:
        if self._pdh is None:
            return []
        values: list[float] = []
        for counter in counters:
            try:
                _counter_type, value = self._pdh.GetFormattedCounterValue(counter, fmt)
                values.append(max(0.0, float(value)))
            except Exception:
                continue
        return values

    def _snapshot(
        self,
        supported: bool,
        active: bool,
        status: str,
        *,
        busy_pct: float | None = None,
        engine_sum_pct: float | None = None,
        vram_supported: bool = False,
        vram_dedicated_mb: float | None = None,
        vram_shared_mb: float | None = None,
        clock_mhz: int | None = None,
        system_3d_pct: float | None = None,
    ) -> GpuUsageSnapshot:
        """Freeze usage values together with the currently owned PDH cardinality."""

        return GpuUsageSnapshot(
            supported=supported,
            active=active,
            status=status,
            busy_pct=busy_pct,
            engine_sum_pct=engine_sum_pct,
            vram_supported=vram_supported,
            vram_dedicated_mb=vram_dedicated_mb,
            vram_shared_mb=vram_shared_mb,
            query_generation=self._query_generation,
            engine_counter_count=len(self._engine_counters),
            dedicated_counter_count=len(self._dedicated_counters),
            shared_counter_count=len(self._shared_counters),
            clock_mhz=clock_mhz,
            system_3d_pct=system_3d_pct,
            nvidia_pct=self._load[0],
            power_w=self._load[1],
        )

    def collect(self, pids: Iterable[int]) -> GpuUsageSnapshot:
        normalized_pids = tuple(sorted({int(pid) for pid in pids if int(pid) > 0}))
        clock_mhz = self._read_clock()          # an instant, not a rate: read on every sample, warming included
        self._load = self._read_load()
        if self._pdh is None:
            return self._snapshot(False, False, "unsupported", clock_mhz=clock_mhz)

        now = time.monotonic()
        if (
            normalized_pids != self._pids
            or self._last_rebuild <= 0.0
            or now - self._last_rebuild >= self._refresh_seconds
        ):
            self._rebuild(normalized_pids, now)
            if self._query is None or not self._has_process_counters():
                return self._snapshot(True, False, "idle_no_counters", vram_supported=True, clock_mhz=clock_mhz)
            return self._snapshot(
                True,
                True,
                "warming",
                vram_supported=bool(self._dedicated_counters or self._shared_counters),
                clock_mhz=clock_mhz,
            )

        if self._query is None:
            return self._snapshot(True, False, "idle_no_counters", vram_supported=True, clock_mhz=clock_mhz)

        try:
            self._pdh.CollectQueryData(self._query)
            system_3d_pct = self._system_3d_pct()
            if not self._has_process_counters():
                # Only the machine-wide counter is held: the saver's own status reads as before.
                return self._snapshot(True, False, "idle_no_counters", vram_supported=True,
                                      clock_mhz=clock_mhz, system_3d_pct=system_3d_pct)
            engine_values = self._values(
                self._engine_counters, self._pdh.PDH_FMT_DOUBLE
            )
            dedicated_values = self._values(
                self._dedicated_counters, self._pdh.PDH_FMT_LARGE
            )
            shared_values = self._values(
                self._shared_counters, self._pdh.PDH_FMT_LARGE
            )
            return self._snapshot(
                True,
                bool(engine_values or dedicated_values or shared_values),
                "ok",
                busy_pct=max(engine_values) if engine_values else None,
                engine_sum_pct=sum(engine_values) if engine_values else None,
                vram_supported=bool(self._dedicated_counters or self._shared_counters),
                vram_dedicated_mb=(
                    _mb(sum(dedicated_values)) if dedicated_values else None
                ),
                vram_shared_mb=_mb(sum(shared_values)) if shared_values else None,
                clock_mhz=clock_mhz,
                system_3d_pct=system_3d_pct,
            )
        except Exception:
            self._close_query()
            return self._snapshot(True, False, "query_error", vram_supported=True, clock_mhz=clock_mhz)



class UsageTelemetryService:
    """Schedule passive resource samples without doing work on the UI thread."""

    def __init__(
        self,
        thread_manager: ThreadManager,
        *,
        interval_ms: int = DEFAULT_USAGE_INTERVAL_MS,
        process_collector: ProcessUsageCollector | None = None,
        gpu_collector: WindowsGpuUsageCollector | None = None,
        resource_snapshot_provider: Callable[[], Mapping[str, Any] | Any] | None = None,
        handle_attribution_sidecar: Any | None = None,
    ) -> None:
        self._thread_manager = thread_manager
        self._interval_ms = max(5_000, int(interval_ms))
        self._process_collector = process_collector or ProcessUsageCollector()
        self._gpu_collector = gpu_collector or WindowsGpuUsageCollector()
        self._resource_snapshot_provider = resource_snapshot_provider
        self._handle_attribution_sidecar = handle_attribution_sidecar
        self._handle_sidecar_pid: int | None = None
        self._timer: Any | None = None
        self._stopped = True
        self._in_flight = False
        self._last_request_at: float | None = None
        self._skipped_samples = 0
        self._sequence = 0
        self._latest_lifecycle_snapshot: dict[str, Any] | None = None
        self._worker_pid_named = False      # the last sample named the engine worker's PID (A10-L2)

    def get_latest_lifecycle_snapshot(self) -> dict[str, Any]:
        """Return the latest worker-collected totals without collecting again."""

        snapshot = self._latest_lifecycle_snapshot
        if snapshot is None:
            return {}
        result = dict(snapshot)
        sampled_at = result.get("sampled_monotonic")
        if sampled_at is not None:
            result["sample_age_ms"] = max(
                0.0,
                (time.monotonic() - float(sampled_at)) * 1000.0,
            )
        return result

    def start(self) -> bool:
        if not self._stopped:
            return True
        if getattr(self._thread_manager, "_shutdown", False):
            return False
        self._stopped = False
        sidecar = self._handle_attribution_sidecar
        if sidecar is not None:
            try:
                self._handle_sidecar_pid = sidecar.start(os.getpid())
                exclude_pid = getattr(self._process_collector, "exclude_pid", None)
                if callable(exclude_pid):
                    exclude_pid(self._handle_sidecar_pid)
            except Exception:
                self._handle_sidecar_pid = None
                logger.warning(
                    "[USAGE] Handle-attribution sidecar failed to start",
                    exc_info=True,
                )
        self._timer = self._thread_manager.schedule_recurring(
            self._interval_ms,
            self._request_sample,
            description="Whole-process usage telemetry submit",
        )
        logger.info(
            "[USAGE] session_start interval_ms=%d ui_collection=0 auto_quality_changes=0 "
            "handle_sidecar_pid=%s",
            self._interval_ms,
            _fmt(self._handle_sidecar_pid),
        )
        self._request_sample()
        return True

    def stop(self) -> None:
        self._stopped = True
        timer = self._timer
        self._timer = None
        if timer is not None:
            try:
                timer.stop()
            except Exception:
                pass
        if not self._in_flight:
            self._close_collectors()
        sidecar = self._handle_attribution_sidecar
        if sidecar is not None:
            try:
                sidecar.stop()
            except Exception:
                logger.warning(
                    "[USAGE] Handle-attribution sidecar failed to stop cleanly",
                    exc_info=True,
                )
        logger.info("[USAGE] session_stop sequence=%d", self._sequence)

    def _close_collectors(self) -> None:
        self._gpu_collector.close()
        close = getattr(self._process_collector, "close", None)
        if callable(close):
            close()

    def _request_sample(self) -> None:
        if self._stopped or getattr(self._thread_manager, "_shutdown", False):
            return

        now = time.monotonic()
        cadence_gap_ms = (
            0.0
            if self._last_request_at is None
            else max(0.0, (now - self._last_request_at) * 1000.0)
        )
        self._last_request_at = now
        if self._in_flight:
            self._skipped_samples += 1
            return

        self._in_flight = True
        self._sequence += 1
        sequence = self._sequence
        skipped = self._skipped_samples
        self._skipped_samples = 0
        try:
            self._thread_manager.submit_io_task(
                self._collect_and_log,
                sequence,
                cadence_gap_ms,
                skipped,
                task_id=f"usage_sampler_{sequence}",
                priority=TaskPriority.LOW,
                category="diagnostics.usage",
            )
        except Exception:
            self._in_flight = False
            if not self._stopped:
                logger.warning("[USAGE] sample_submit_failed sequence=%d", sequence, exc_info=True)

    def _thread_snapshot(self) -> dict[str, Any]:
        active_ids = self._thread_manager.get_active_tasks()
        non_usage_active = sum(
            1 for task_id in active_ids if not task_id.startswith("usage_sampler_")
        )
        stats = self._thread_manager.get_pool_stats()
        io_stats = stats.get("io", {})
        compute_stats = stats.get("compute", {})
        config = self._thread_manager.config
        category_getter = getattr(self._thread_manager, "get_task_category_stats", None)
        categories = category_getter() if callable(category_getter) else {}
        diagnostic_getter = getattr(
            self._thread_manager,
            "get_diagnostic_snapshot",
            None,
        )
        diagnostics = diagnostic_getter() if callable(diagnostic_getter) else {}
        return {
            "tm_active": non_usage_active,
            "tm_io_max": int(config.get(ThreadPoolType.IO, 0) or 0),
            "tm_compute_max": int(config.get(ThreadPoolType.COMPUTE, 0) or 0),
            "tm_io_submitted": int(io_stats.get("submitted", 0) or 0),
            "tm_io_completed": int(io_stats.get("completed", 0) or 0),
            "tm_io_failed": int(io_stats.get("failed", 0) or 0),
            "tm_compute_submitted": int(compute_stats.get("submitted", 0) or 0),
            "tm_compute_completed": int(compute_stats.get("completed", 0) or 0),
            "tm_compute_failed": int(compute_stats.get("failed", 0) or 0),
            "tm_categories": json.dumps(
                categories,
                separators=(",", ":"),
                sort_keys=True,
            ),
            "tm_delivery": json.dumps(
                diagnostics,
                separators=(",", ":"),
                sort_keys=True,
            ),
        }

    def _resource_snapshot(self) -> dict[str, Any]:
        """Read one immutable owner-maintained accounting snapshot."""
        provider = self._resource_snapshot_provider
        if provider is None:
            return {}
        try:
            snapshot = provider()
            aggregate = getattr(snapshot, "aggregate_fields", None)
            if callable(aggregate):
                snapshot = aggregate()
            return dict(snapshot) if isinstance(snapshot, Mapping) else {}
        except Exception:
            logger.debug("[USAGE] Resource accounting snapshot failed", exc_info=True)
            return {}

    def _collect_and_log(
        self,
        sequence: int,
        cadence_gap_ms: float,
        skipped: int,
    ) -> None:
        started = time.perf_counter()
        try:
            # The owners' accounting first (it names the engine worker's PID, slice 5.7), so a worker spawned since
            # the last topology refresh is in this sample's tree; then the per-process pass, which measures it.
            resources = self._resource_snapshot()
            visualizer_pid = resources.get("visualizer_worker_pid")
            expect_pids = getattr(self._process_collector, "expect_pids", None)
            if callable(expect_pids) and (visualizer_pid is not None or self._worker_pid_named):
                # Named: refresh once for it if unseen. The sample after it is no longer named forgets it (once).
                expect_pids(() if visualizer_pid is None else (visualizer_pid,))
            self._worker_pid_named = visualizer_pid is not None
            process = self._process_collector.collect()
            gpu = self._gpu_collector.collect(process.pids)
            # What the performance text showed since the last line, one entry a second; none with that text off. The mean
            # is of the loads, each weighed at its own moment's clock.
            shown = [text_seconds.popleft() for _ in range(len(text_seconds))]
            cards = [reading for _ms, reading in shown if reading is not None]
            threads = self._thread_snapshot()
            breakdown = getattr(self._process_collector, "last_process_breakdown", None) or {}
            visualizer = breakdown.get(int(visualizer_pid), {}) if visualizer_pid is not None else {}
            self._latest_lifecycle_snapshot = {
                "sequence": sequence,
                "sampled_monotonic": time.monotonic(),
                "process_count": process.process_count,
                "child_count": process.child_count,
                "rss_app_mb": process.rss_app_mb,
                "rss_main_mb": process.rss_main_mb,
                "rss_children_mb": process.rss_children_mb,
                "private_app_mb": process.private_app_mb,
                "private_main_mb": process.private_main_mb,
                "private_children_mb": process.private_children_mb,
                "uss_app_mb": process.uss_app_mb,
                "uss_main_mb": process.uss_main_mb,
                "uss_children_mb": process.uss_children_mb,
                "vms_app_mb": process.vms_app_mb,
                "threads_app": process.threads_app,
                "handles_app": process.handles_app,
                "handles_main": process.handles_main,
                "vram_supported": gpu.vram_supported,
                "vram_dedicated_mb": gpu.vram_dedicated_mb,
                "vram_shared_mb": gpu.vram_shared_mb,
                "gpu_query_generation": gpu.query_generation,
                "gpu_engine_counter_count": gpu.engine_counter_count,
                "gpu_dedicated_counter_count": gpu.dedicated_counter_count,
                "gpu_shared_counter_count": gpu.shared_counter_count,
            }
            collect_ms = (time.perf_counter() - started) * 1000.0
            logger.info(
                "[USAGE] sample seq=%d cadence_gap_ms=%s skipped=%d collect_ms=%s "
                "topology_refresh=%d topology_source=%s "
                "cpu_primed=%d cpu_app_pct=%s cpu_main_pct=%s cpu_system_pct=%s "
                "processes=%d children=%d rss_app_mb=%s rss_main_mb=%s "
                "rss_children_mb=%s "
                "private_app_mb=%s private_main_mb=%s private_children_mb=%s "
                "uss_app_mb=%s uss_main_mb=%s uss_children_mb=%s "
                "vms_app_mb=%s threads_app=%d handles_app=%s handles_main=%s "
                "io_read_mb=%s io_write_mb=%s gpu_supported=%d gpu_active=%d "
                "gpu_status=%s gpu_query_generation=%d gpu_engine_counters=%d "
                "gpu_dedicated_counters=%d gpu_shared_counters=%d "
                "gpu_pdh_counters_total=%d gpu_busy_pct=%s gpu_engine_sum_pct=%s "
                "gpu_clock_mhz=%s gpu_pdh_3d_system_pct=%s gpu_nvidia_pct=%s gpu_power_w=%s "
                "vram_supported=%d vram_dedicated_mb=%s vram_shared_mb=%s "
                "gpu_mode_ms=%s gpu_load_pct=%s gpu_load_clock_mhz=%s gpu_load_power_w=%s "
                "tracked_resources=%s tracked_known_bytes=%s "
                "cpu_cache_resources=%s cpu_cache_bytes=%s "
                "cpu_display_resources=%s cpu_display_bytes=%s "
                "rm_resources=%s rm_known_bytes=%s rm_unknown_resources=%s "
                "gl_resources=%s gl_known_bytes=%s gl_unknown_resources=%s "
                "gl_texture_resources=%s gl_texture_bytes=%s "
                "gl_framebuffer_resources=%s gl_framebuffer_bytes=%s "
                "gl_renderbuffer_resources=%s gl_renderbuffer_bytes=%s "
                "gl_pbo_resources=%s gl_pbo_bytes=%s qt_default_fbo=%s "
                "image_worker_pid=%s image_worker_rss_mb=%s "
                "image_worker_vms_mb=%s "
                "image_prefetch_worker_pid=%s image_prefetch_worker_rss_mb=%s "
                "image_prefetch_worker_vms_mb=%s "
                "visualizer_worker_pid=%s visualizer_worker_cpu_pct=%s "
                "visualizer_worker_rss_mb=%s visualizer_worker_threads=%s "
                "shm_segments_created=%s "
                "shm_segments_live=%s shm_live_bytes=%s "
                "shm_segments_consumed=%s shm_segments_reclaimed_late=%s "
                "shm_close_failures=%s shm_unlink_failures=%s "
                "tm_active=%d tm_io_max=%d tm_compute_max=%d "
                "tm_io_submitted=%d tm_io_completed=%d tm_io_failed=%d "
                "tm_compute_submitted=%d tm_compute_completed=%d tm_compute_failed=%d "
                "tm_categories=%s tm_delivery=%s",
                sequence,
                _fmt(cadence_gap_ms),
                skipped,
                _fmt(collect_ms, 2),
                int(bool(getattr(self._process_collector, "last_sample_was_heavy", False))),
                str(getattr(self._process_collector, "last_topology_source", "unknown")),
                int(process.cpu_primed),
                _fmt(process.cpu_app_pct),
                _fmt(process.cpu_main_pct),
                _fmt(process.cpu_system_pct),
                process.process_count,
                process.child_count,
                _fmt(process.rss_app_mb),
                _fmt(process.rss_main_mb),
                _fmt(process.rss_children_mb),
                _fmt(process.private_app_mb),
                _fmt(process.private_main_mb),
                _fmt(process.private_children_mb),
                _fmt(process.uss_app_mb),
                _fmt(process.uss_main_mb),
                _fmt(process.uss_children_mb),
                _fmt(process.vms_app_mb),
                process.threads_app,
                _fmt(process.handles_app),
                _fmt(process.handles_main),
                _fmt(process.io_read_mb),
                _fmt(process.io_write_mb),
                int(gpu.supported),
                int(gpu.active),
                gpu.status,
                gpu.query_generation,
                gpu.engine_counter_count,
                gpu.dedicated_counter_count,
                gpu.shared_counter_count,
                gpu.engine_counter_count + gpu.dedicated_counter_count + gpu.shared_counter_count,
                _fmt(gpu.busy_pct),
                _fmt(gpu.engine_sum_pct),
                _fmt(gpu.clock_mhz),
                _fmt(gpu.system_3d_pct),
                _fmt(gpu.nvidia_pct),
                _fmt(gpu.power_w),
                int(gpu.vram_supported),
                _fmt(gpu.vram_dedicated_mb),
                _fmt(gpu.vram_shared_mb),
                _fmt(_mean([ms for ms, _reading in shown if ms is not None]), 3),
                _fmt(_mean([card.load_pct for card in cards])),
                _fmt(_mean([float(card.clock_mhz) for card in cards]), 0),
                _fmt(_mean([card.power_w for card in cards if card.power_w is not None])),
                _fmt(resources.get("tracked_resources")),
                _fmt(resources.get("tracked_known_bytes")),
                _fmt(resources.get("cpu_cache_resources")),
                _fmt(resources.get("cpu_cache_bytes")),
                _fmt(resources.get("cpu_display_resources")),
                _fmt(resources.get("cpu_display_bytes")),
                _fmt(resources.get("rm_resources")),
                _fmt(resources.get("rm_known_bytes")),
                _fmt(resources.get("rm_unknown_resources")),
                _fmt(resources.get("gl_resources")),
                _fmt(resources.get("gl_known_bytes")),
                _fmt(resources.get("gl_unknown_resources")),
                _fmt(resources.get("gl_texture_resources")),
                _fmt(resources.get("gl_texture_bytes")),
                _fmt(resources.get("gl_framebuffer_resources")),
                _fmt(resources.get("gl_framebuffer_bytes")),
                _fmt(resources.get("gl_renderbuffer_resources")),
                _fmt(resources.get("gl_renderbuffer_bytes")),
                _fmt(resources.get("gl_pbo_resources")),
                _fmt(resources.get("gl_pbo_bytes")),
                resources.get("qt_default_fbo", "na"),
                _fmt(resources.get("image_worker_pid")),
                _fmt(resources.get("image_worker_rss_mb")),
                _fmt(resources.get("image_worker_vms_mb")),
                _fmt(resources.get("image_prefetch_worker_pid")),
                _fmt(resources.get("image_prefetch_worker_rss_mb")),
                _fmt(resources.get("image_prefetch_worker_vms_mb")),
                _fmt(visualizer_pid),
                _fmt(visualizer.get("cpu_pct")),
                _fmt(visualizer.get("rss_mb")),
                _fmt(visualizer.get("threads")),
                _fmt(resources.get("segments_created")),
                _fmt(resources.get("segments_live")),
                _fmt(resources.get("live_bytes")),
                _fmt(resources.get("segments_consumed")),
                _fmt(resources.get("segments_reclaimed_late")),
                _fmt(resources.get("close_failures")),
                _fmt(resources.get("unlink_failures")),
                threads["tm_active"],
                threads["tm_io_max"],
                threads["tm_compute_max"],
                threads["tm_io_submitted"],
                threads["tm_io_completed"],
                threads["tm_io_failed"],
                threads["tm_compute_submitted"],
                threads["tm_compute_completed"],
                threads["tm_compute_failed"],
                threads["tm_categories"],
                threads["tm_delivery"],
            )
        except Exception:
            collect_ms = (time.perf_counter() - started) * 1000.0
            logger.warning(
                "[USAGE] sample_failed seq=%d collect_ms=%.2f",
                sequence,
                collect_ms,
                exc_info=True,
            )
        finally:
            self._in_flight = False
            if self._stopped:
                self._close_collectors()
