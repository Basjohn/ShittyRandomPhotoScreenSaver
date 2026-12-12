"""Where a running saver's CPU goes, per thread and per Python function (Current_Plan 8.V and 8.C).

Runner side of ``tools/d1_run.py --cpu-attribution START:END`` (seconds after the first reveal). Inside the saver's
own process, one sampler thread:

* reads every thread's CPU time (user + system) at START and at END, and names each thread: Python's thread name, or
  the native description Qt and the drivers set (``GetThreadDescription`` on Windows, ``/proc/self/task/N/comm`` on
  Linux), so the Qt render thread and the native core's threads are told apart;
* between them, ``hz`` times a second, takes ``sys._current_frames()`` and counts, per Python thread, the leaf function
  (self) and every distinct function on the stack (cumulative). A thread that is waiting in C shows its wait call as
  the leaf (``exec``, ``wait``, ``select``): that is idle time, not cost.

Limit: the sampler needs the GIL to look, so a short pure-Python burst that releases the GIL before the switch
interval (5 ms) is mostly seen after it ends; time a callback spends in Qt calls is seen under its Python caller.
Read a Python thread's CPU from the table and its samples as where it waits and calls, not as exact Python time.

The saver's child processes (the engine worker, the Feeds parser) are measured by thread from the saver over the
same window. The engine worker also runs its own sampler (``install_worker_sampler``, which ``d1_run`` installs: the
runner wraps the worker's start, so the product is unchanged); it counts the window from the saver's reveal, handed
down at the worker's spawn, and writes ``cpu_attribution_worker_<pid>.json/.txt``. Its compute bursts (about 1 ms)
end inside the 5 ms GIL switch interval, so the worker's sampler lowers the interval to 0.5 ms for the window only
(recorded in the report): the stacks then show the bursts, at a small cost in extra GIL switches.

It writes ``cpu_attribution.json`` and ``cpu_attribution.txt`` into the run's folder. The sampler is opt-in, runs only
in the window, and its own thread is in the table, so its cost is read beside the rest. The window must lie in steady
state: startup, Settings and exit are lifecycle windows, never cost (rule of 29 Sep).
"""
from __future__ import annotations

import functools
import json
import os
import sys
import threading
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLER_NAME = "cpu_attribution"
MAX_DEPTH = 64


def parse_window(text: str) -> tuple[float, float]:
    """``"15:55"`` -> (15.0, 55.0): seconds after the first reveal; END must follow START."""
    start, _, end = str(text).partition(":")
    begin, finish = float(start), float(end)
    if begin < 0 or finish <= begin:
        raise ValueError(f"--cpu-attribution takes START:END with 0 <= START < END, not {text!r}")
    return begin, finish


def _native_names(process=None) -> dict[int, str]:
    """Native thread id -> description, for threads Python did not start (``process``: a psutil.Process, default
    this one; Python 3.14 names its own threads natively, so a child's Python threads are named too)."""
    names: dict[int, str] = {}
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        import psutil

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenThread.restype = wintypes.HANDLE
        kernel32.OpenThread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        describe = getattr(kernel32, "GetThreadDescription", None)
        if describe is None:
            return names
        describe.argtypes = (wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p))
        for row in (process or psutil.Process()).threads():
            handle = kernel32.OpenThread(0x0800, False, row.id)       # THREAD_QUERY_LIMITED_INFORMATION
            if not handle:
                continue
            text = ctypes.c_wchar_p()
            try:
                if describe(handle, ctypes.byref(text)) >= 0 and text.value:
                    names[row.id] = text.value
            finally:
                if text:
                    kernel32.LocalFree(ctypes.cast(text, ctypes.c_void_p))
                kernel32.CloseHandle(handle)
    elif sys.platform.startswith("linux"):
        for task in Path(f"/proc/{process.pid if process else 'self'}/task").iterdir():
            try:
                names[int(task.name)] = (task / "comm").read_text(encoding="utf-8").strip()
            except (OSError, ValueError):
                continue
    return names


def thread_cpu(process=None) -> dict[int, float]:
    """Native thread id -> CPU seconds so far (user + system); ``process`` a psutil.Process, default this one."""
    import psutil

    return {row.id: row.user_time + row.system_time for row in (process or psutil.Process()).threads()}


def child_cpu() -> dict[int, tuple[object, dict[int, float]]]:
    """Every child process of the saver (the engine worker, the Feeds parser): pid -> (process, its thread CPU)."""
    import psutil

    found = {}
    for child in psutil.Process().children(recursive=True):
        try:
            found[child.pid] = (child, thread_cpu(child))
        except (psutil.Error, OSError):
            continue
    return found


def child_report(start: dict, end: dict, names: dict[int, dict[int, str]], labels: dict[int, str],
                 wall_s: float) -> list[dict]:
    """Per child process alive at START and END: its CPU % of one core by thread over the window."""
    rows = []
    for pid in sorted(set(start) & set(end)):
        before, after = start[pid], end[pid]
        threads = [{"tid": tid, "name": names.get(pid, {}).get(tid, ""),
                    "cpu_pct": round(100.0 * max(0.0, after[tid] - before[tid]) / wall_s, 2) if wall_s > 0 else 0.0}
                   for tid in sorted(set(before) & set(after))]
        threads.sort(key=lambda row: row["cpu_pct"], reverse=True)
        rows.append({"pid": pid, "label": labels.get(pid, ""), "threads": threads,
                     "total_cpu_pct": round(sum(row["cpu_pct"] for row in threads), 2)})
    rows.sort(key=lambda row: row["total_cpu_pct"], reverse=True)
    return rows


_ROOT_PREFIX = os.path.normcase(str(ROOT)) + os.sep
_VENV_PREFIX = _ROOT_PREFIX + ".venv" + os.sep
_KEYS: dict = {}                 # code object -> key: computed once, so a sample costs dictionary reads, not path work


def frame_key(code) -> str:
    """``rel/path.py:function`` for this repository's code, ``<lib>/file.py:function`` for the rest."""
    key = _KEYS.get(code)
    if key is None:
        absolute = os.path.abspath(code.co_filename)
        folded = os.path.normcase(absolute)
        if folded.startswith(_ROOT_PREFIX) and not folded.startswith(_VENV_PREFIX):
            key = f"{absolute[len(_ROOT_PREFIX):].replace(os.sep, '/')}:{code.co_name}"
        else:
            key = f"<lib>/{os.path.basename(code.co_filename)}:{code.co_name}"
        _KEYS[code] = key
    return key


class StackTally:
    """Per-thread leaf (self) and cumulative function counts from stack samples."""

    def __init__(self) -> None:
        self.samples: Counter[int] = Counter()
        self.leaf: dict[int, Counter[str]] = {}
        self.cumulative: dict[int, Counter[str]] = {}

    def add(self, ident: int, frame) -> None:
        keys: list[str] = []
        depth = 0
        while frame is not None and depth < MAX_DEPTH:
            keys.append(frame_key(frame.f_code))
            frame = frame.f_back
            depth += 1
        if not keys:
            return
        self.samples[ident] += 1
        self.leaf.setdefault(ident, Counter())[keys[0]] += 1
        self.cumulative.setdefault(ident, Counter()).update(set(keys))


class CpuAttribution:
    """The sampler: armed by ``start_after_reveal``; writes its report at END or at ``finish``."""

    def __init__(self, out: Path, window: tuple[float, float], *, hz: float = 100.0,
                 stem: str = "cpu_attribution", switch_interval: float | None = None) -> None:
        self.out = Path(out)
        self.window = window
        self.stem = stem
        self.switch_interval = switch_interval
        self.handoff: WorkerHandoff | None = None
        self.period = 1.0 / float(hz)
        self.tally = StackTally()
        self._revealed = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._written = False
        self._cpu_start: dict[int, float] = {}
        self._child_start: dict = {}
        self._wall: list[float] = []

    def start_after_reveal(self) -> None:
        """Call at the first reveal (GUI thread): the window counts from here."""
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name=SAMPLER_NAME, daemon=True)
            self._thread.start()
        self._revealed.set()
        if self.handoff is not None:
            self.handoff.mark_revealed()

    def start_in_child(self, revealed, epoch) -> None:
        """In a child process: the window counts from the saver's reveal (``revealed`` set, ``epoch`` its wall time)."""
        def run() -> None:
            revealed.wait()                    # blocks on the saver's event; a worker spawned after it passes at once
            self._run(max(0.0, time.time() - epoch.value))

        self._thread = threading.Thread(target=run, name=SAMPLER_NAME, daemon=True)
        self._thread.start()

    def finish(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)

    def _run(self, elapsed: float = 0.0) -> None:
        start, end = self.window
        if elapsed >= end or self._stop.wait(max(0.0, start - elapsed)):
            return
        start = max(start, elapsed)          # a child that started late measures the rest of the window
        self.window = (start, end)
        me = threading.get_ident()
        previous_interval = sys.getswitchinterval()
        if self.switch_interval is not None:
            sys.setswitchinterval(self.switch_interval)
        self._cpu_start = thread_cpu()
        self._child_start = child_cpu()
        began = time.perf_counter()
        deadline = began + (end - start)
        next_at = began
        while not self._stop.is_set():
            now = time.perf_counter()
            if now >= deadline:
                break
            for ident, frame in sys._current_frames().items():
                if ident != me:
                    self.tally.add(ident, frame)
            next_at += self.period
            self._stop.wait(max(0.0, next_at - time.perf_counter()))
        self._wall = [began, time.perf_counter()]
        sys.setswitchinterval(previous_interval)
        self._child_end = child_cpu()
        self.write(thread_cpu())

    def _children(self) -> list[dict]:
        end = getattr(self, "_child_end", {})
        start = {pid: cpu for pid, (_process, cpu) in self._child_start.items()}
        names, labels = {}, {}
        for pid, (process, _cpu) in end.items():
            try:
                names[pid] = _native_names(process)
            except Exception:
                names[pid] = {}
            labels[pid] = _child_label(process)
        return child_report(start, {pid: cpu for pid, (_process, cpu) in end.items()}, names, labels,
                            self._wall[1] - self._wall[0] if self._wall else 0.0)

    def write(self, cpu_end: dict[int, float]) -> dict:
        if self._written:
            return {}
        self._written = True
        report = build_report(self._cpu_start, cpu_end, self._wall[1] - self._wall[0], self.tally,
                              _native_names(), {thread.ident: (thread.native_id, thread.name)
                                                for thread in threading.enumerate()}, self.window)
        report["children"] = self._children()
        report["switch_interval_s"] = self.switch_interval or sys.getswitchinterval()
        (self.out / f"{self.stem}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        (self.out / f"{self.stem}.txt").write_text(render_text(report), encoding="utf-8")
        return report


def _child_label(process) -> str:
    try:
        line = process.cmdline()
    except Exception:
        return ""
    return " ".join(part.rsplit("\\", 1)[-1] for part in line[:3])[:80]


class WorkerHandoff:
    """The saver's reveal, shared with every engine worker the run spawns (set once; read by the child's sampler)."""

    def __init__(self, out: Path, window: tuple[float, float]) -> None:
        import multiprocessing

        self.out = str(out)
        self.window = tuple(window)
        self.revealed = multiprocessing.Event()
        self.epoch = multiprocessing.RawValue("d", 0.0)

    def mark_revealed(self) -> None:
        if not self.revealed.is_set():
            self.epoch.value = time.time()
            self.revealed.set()

    def wrap(self, factory):
        return functools.partial(worker_entry, factory=factory, out=self.out, window=self.window,
                                 revealed=self.revealed, epoch=self.epoch)


def worker_entry(request_queue, response_queue, *, factory, out, window, revealed, epoch) -> None:
    """The engine worker's start under ``--cpu-attribution``: its own sampler over the saver's window, then the worker."""
    sampler = CpuAttribution(Path(out), tuple(window), stem=f"cpu_attribution_worker_{os.getpid()}",
                             switch_interval=0.0005)
    sampler.start_in_child(revealed, epoch)
    factory(request_queue, response_queue)


def install_worker_sampler(sampler: CpuAttribution):
    """In the saver (``d1_run``): every Visualizer worker factory registered from now on starts under its own sampler.
    Returns the uninstall."""
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import WorkerType

    handoff = WorkerHandoff(sampler.out, sampler.window)
    sampler.handoff = handoff
    original = ProcessSupervisor.register_worker_factory

    def register(self, worker_type, factory):
        if worker_type == WorkerType.VISUALIZER:
            factory = handoff.wrap(factory)
        return original(self, worker_type, factory)

    ProcessSupervisor.register_worker_factory = register

    def uninstall() -> None:
        ProcessSupervisor.register_worker_factory = original

    return uninstall


def build_report(cpu_start: dict[int, float], cpu_end: dict[int, float], wall_s: float, tally: StackTally,
                 native_names: dict[int, str], python_threads: dict[int, tuple[int | None, str]],
                 window: tuple[float, float], *, top: int = 25) -> dict:
    """Per-thread CPU % of one core over the window, and the sampled Python functions of each Python thread."""
    by_native = {native: (ident, name) for ident, (native, name) in python_threads.items() if native is not None}
    threads = []
    for tid in sorted(set(cpu_start) & set(cpu_end)):
        used = max(0.0, cpu_end[tid] - cpu_start[tid])
        ident, name = by_native.get(tid, (None, None))
        row = {"tid": tid, "name": name or native_names.get(tid, ""), "python": ident is not None,
               "cpu_pct": round(100.0 * used / wall_s, 2) if wall_s > 0 else 0.0}
        if ident is not None and tally.samples.get(ident):
            count = tally.samples[ident]
            row["samples"] = count
            row["leaf"] = [[key, round(100.0 * hits / count, 1)] for key, hits in tally.leaf[ident].most_common(top)]
            row["cumulative"] = [[key, round(100.0 * hits / count, 1)]
                                 for key, hits in tally.cumulative[ident].most_common(top * 2)
                                 if not key.startswith("<lib>/")][:top]
        threads.append(row)
    threads.sort(key=lambda row: row["cpu_pct"], reverse=True)
    return {"window_s": list(window), "wall_s": round(wall_s, 3),
            "total_cpu_pct": round(sum(row["cpu_pct"] for row in threads), 2), "threads": threads}


def render_text(report: dict, *, rows: int = 20, python_rows: int = 6) -> str:
    lines = [f"window {report['window_s'][0]:g}-{report['window_s'][1]:g} s after reveal, wall {report['wall_s']} s, "
             f"process {report['total_cpu_pct']} % of a core", "", "CPU % of a core by thread:"]
    for row in report["threads"][:rows]:
        lines.append(f"  {row['cpu_pct']:7.2f}  {row['tid']:>6}  {'py ' if row['python'] else '   '}{row['name']}")
    shown = 0
    for row in report["threads"]:
        if not row.get("samples") or shown >= python_rows:
            continue
        shown += 1
        lines += ["", f"{row['name']} ({row['tid']}, {row['cpu_pct']} %, {row['samples']} samples): leaf % of samples"]
        lines += [f"  {share:5.1f}  {key}" for key, share in row["leaf"][:15]]
        lines.append("  cumulative, this repository's frames:")
        lines += [f"  {share:5.1f}  {key}" for key, share in row["cumulative"][:15]]
    for child in report.get("children", []):
        lines += ["", f"child {child['pid']} ({child['label']}): {child['total_cpu_pct']} % of a core"]
        lines += [f"  {row['cpu_pct']:7.2f}  {row['tid']:>6}  {row['name']}" for row in child["threads"][:rows]]
    return "\n".join(lines) + "\n"


__all__ = ["CpuAttribution", "StackTally", "build_report", "parse_window", "render_text", "thread_cpu"]

if __name__ == "__main__":                       # a report read back: python tools/cpu_attribution.py FILE.json
    print(render_text(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))), end="")
