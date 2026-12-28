"""tools/cpu_attribution: per-thread CPU and sampled Python stacks."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest

from tools import cpu_attribution as ca


class _Code:                     # hashable by identity, as a real code object is to the sampler's key cache
    def __init__(self, filename: str, name: str) -> None:
        self.co_filename, self.co_name = filename, name


_CODES: dict = {}


def _frame(*keys):
    """A fake stack, leaf first: each key is (filename, function)."""
    frame = None
    for filename, name in reversed(keys):
        code = _CODES.setdefault((filename, name), _Code(filename, name))
        frame = SimpleNamespace(f_code=code, f_back=frame)
    return frame


def test_the_window_is_start_end_after_the_reveal():
    assert ca.parse_window("15:55") == (15.0, 55.0)
    for text in ("20:20", "30:10", "-1:5", "15", "a:b"):
        with pytest.raises(ValueError):
            ca.parse_window(text)


def test_the_report_names_threads_and_ranks_self_and_cumulative_functions():
    repo = str(ca.ROOT / "rendering" / "frame.py")
    lib = str(ca.ROOT / ".venv" / "Lib" / "site-packages" / "thing.py")
    tally = ca.StackTally()
    for _ in range(3):
        tally.add(7, _frame((repo, "draw"), (repo, "tick"), (lib, "exec")))
    tally.add(7, _frame((lib, "exec")))
    report = ca.build_report({100: 1.0, 200: 2.0}, {100: 1.5, 200: 2.1}, 1.0, tally, {200: "QSGRenderThread"},
                             {7: (100, "MainThread")}, (15.0, 55.0))
    gui, render = report["threads"]                        # ranked by CPU
    assert (gui["name"], gui["python"], gui["cpu_pct"]) == ("MainThread", True, 50.0)
    assert (render["name"], render["python"], render["cpu_pct"]) == ("QSGRenderThread", False, 10.0)
    assert gui["samples"] == 4
    assert gui["leaf"][0] == ["rendering/frame.py:draw", 75.0]
    assert ["<lib>/thing.py:exec", 25.0] in gui["leaf"]
    assert dict(map(tuple, gui["cumulative"])) == {"rendering/frame.py:draw": 75.0, "rendering/frame.py:tick": 75.0}
    assert report["total_cpu_pct"] == 60.0
    assert "QSGRenderThread" in ca.render_text(report)


def _spin(stop: threading.Event) -> None:
    while not stop.is_set():
        sum(range(200))


def test_a_busy_python_thread_is_attributed_to_its_function_and_an_idle_one_to_its_wait(tmp_path):
    stop = threading.Event()
    busy = threading.Thread(target=_spin, args=(stop,), name="busy_probe", daemon=True)
    idle = threading.Thread(target=stop.wait, name="idle_probe", daemon=True)
    busy.start(), idle.start()
    sampler = ca.CpuAttribution(tmp_path, (0.0, 0.5), hz=200.0)
    try:
        sampler.start_after_reveal()
        sampler._thread.join(timeout=10.0)
    finally:
        stop.set()
        busy.join(), idle.join()
    report = __import__("json").loads((tmp_path / "cpu_attribution.json").read_text(encoding="utf-8"))
    rows = {row["name"]: row for row in report["threads"]}
    assert "tests/test_cpu_attribution.py:_spin" in rows["busy_probe"]["leaf"][0][0]
    assert rows["busy_probe"]["cpu_pct"] > rows["idle_probe"]["cpu_pct"]
    assert all("_spin" not in key for key, _share in rows["idle_probe"]["leaf"])     # control: idle is its wait
    assert ca.SAMPLER_NAME in rows                                                    # its own cost is visible
    assert (tmp_path / "cpu_attribution.txt").read_text(encoding="utf-8").startswith("window 0-0.5 s")


def test_a_known_code_object_costs_no_path_work(monkeypatch):
    """The first live take spent 81 % of a core resolving file paths on every sample: a key is computed once."""
    code = _Code(str(ca.ROOT / "engine" / "x.py"), "f")
    assert ca.frame_key(code) == "engine/x.py:f"

    def refuse(_path):
        raise AssertionError("path work on a known code object")

    unknown = _Code(str(ca.ROOT / "engine" / "y.py"), "g")
    with monkeypatch.context() as patched:                 # undone here: the suite's own teardown asks for paths
        patched.setattr(ca.os.path, "abspath", refuse)
        patched.setattr(ca.os.path, "normcase", refuse)
        assert ca.frame_key(code) == "engine/x.py:f"
        with pytest.raises(AssertionError):                # control: an unknown one does the work
            ca.frame_key(unknown)


def test_a_child_process_is_reported_by_thread_over_the_window():
    from tools.cpu_attribution import child_report

    start = {10: {1: 1.0, 2: 0.5}, 11: {7: 0.0}}
    end = {10: {1: 3.0, 2: 0.5, 3: 9.0}, 12: {8: 1.0}}
    rows = child_report(start, end, {10: {1: "srpss-visualizer-logical"}}, {10: "python engine_worker"}, 4.0)
    assert [row["pid"] for row in rows] == [10]                      # only a child alive at both ends counts
    assert rows[0]["threads"][0] == {"tid": 1, "name": "srpss-visualizer-logical", "cpu_pct": 50.0}
    assert rows[0]["total_cpu_pct"] == 50.0                          # a thread born inside the window is left out


def test_a_live_childs_python_threads_are_measured_and_named_from_the_parent():
    """The worker's threads are read from the saver process, named by Python 3.14's native thread names. On Windows a
    venv's python.exe is a launcher whose interpreter is its own child, so the whole tree is read (``child_cpu``)."""
    import subprocess
    import sys
    import time

    import psutil

    from tools.cpu_attribution import _native_names, child_cpu

    code = ("import threading, time\n"
            "threading.Thread(target=time.sleep, args=(30,), name='probe-named-thread', daemon=True).start()\n"
            "print('ready', flush=True); time.sleep(30)\n")
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        assert child.stdout.readline().strip() == "ready"
        tree = {child.pid} | {proc.pid for proc in psutil.Process(child.pid).children(recursive=True)}
        found = child_cpu()
        assert tree & set(found)
        names: set[str] = set()
        # Linux keeps 15 bytes of a thread's name (TASK_COMM_LEN); Windows' description keeps it whole.
        want = "probe-named-thread" if sys.platform == "win32" else "probe-named-thread"[:15]
        deadline = time.monotonic() + 5.0
        while want not in names and time.monotonic() < deadline:
            names = {name for pid in tree for name in _native_names(psutil.Process(pid)).values()}
        assert want in names
    finally:
        for proc in psutil.Process(child.pid).children(recursive=True):
            proc.kill()
        child.kill()
        child.wait(timeout=10)


def _sleeping_worker(request_queue, response_queue):
    import time

    if response_queue is not None:
        response_queue.put("up")
    time.sleep(2.5)


def test_the_worker_samples_itself_over_the_saver_window(tmp_path):
    """A spawned worker under ``worker_entry`` counts the window from the saver's reveal and writes its own report."""
    import json
    import multiprocessing

    from tools.cpu_attribution import WorkerHandoff

    handoff = WorkerHandoff(tmp_path, (0.0, 1.0))
    spawn = multiprocessing.get_context("spawn")
    said = spawn.Queue()
    child = spawn.Process(target=handoff.wrap(_sleeping_worker), args=(None, said))
    child.start()
    assert said.get(timeout=60) == "up"             # a process takes longer than the window to start on a busy machine
    handoff.mark_revealed()
    child.join(timeout=60)
    assert child.exitcode == 0
    report = json.loads((tmp_path / f"cpu_attribution_worker_{child.pid}.json").read_text(encoding="utf-8"))
    main = next(row for row in report["threads"] if row["name"] == "MainThread")
    assert main["samples"] > 20
    assert any("_sleeping_worker" in key for key, _share in main["cumulative"])
    assert report["window_s"][1] == 1.0


def test_a_worker_spawned_after_the_window_writes_nothing(tmp_path):
    import multiprocessing
    import time

    from tools.cpu_attribution import WorkerHandoff

    handoff = WorkerHandoff(tmp_path, (0.0, 0.5))
    handoff.mark_revealed()
    handoff.epoch.value = time.time() - 10.0          # the reveal was 10 s ago: the window is over
    child = multiprocessing.get_context("spawn").Process(target=handoff.wrap(_sleeping_worker), args=(None, None))
    child.start()
    child.join(timeout=60)
    assert child.exitcode == 0
    assert not list(tmp_path.glob("cpu_attribution_worker_*"))


def test_install_wraps_only_the_visualizer_worker():
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import WorkerType
    from tools.cpu_attribution import CpuAttribution, install_worker_sampler, worker_entry

    seen = {}
    original = ProcessSupervisor.register_worker_factory
    ProcessSupervisor.register_worker_factory = lambda self, kind, factory: seen.__setitem__(kind, factory)
    try:
        uninstall = install_worker_sampler(CpuAttribution(".", (1.0, 2.0)))
        ProcessSupervisor.register_worker_factory(None, WorkerType.VISUALIZER, _sleeping_worker)
        others = [kind for kind in WorkerType if kind != WorkerType.VISUALIZER]
        ProcessSupervisor.register_worker_factory(None, others[0], _sleeping_worker)
        uninstall()
    finally:
        ProcessSupervisor.register_worker_factory = original
    assert seen[WorkerType.VISUALIZER].func is worker_entry
    assert seen[WorkerType.VISUALIZER].keywords["factory"] is _sleeping_worker
    assert seen[others[0]] is _sleeping_worker
