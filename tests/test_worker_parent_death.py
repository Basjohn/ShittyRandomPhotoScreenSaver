"""Every multiprocessing worker ends when its saver dies without SHUTDOWN (R-91, R-284).

``daemon=True`` reaps children only on the parent's normal exit. A crash or a kill skips it, and a worker that does not
watch its parent waits on its queue forever (R-284: the FEEDS parser's pool child, still idle 78 minutes after its
saver's access violation). ``core/process/parent_watch.py`` is the one watch every worker uses.

A real supervised parent (``tests/_supervised_parent_probe.py``) starts every supervisor role and the FEEDS parser's
pool child, then is hard-killed (TerminateProcess / SIGKILL): every child must end within 5 s. The negative control
runs the same parent with the watch disabled in its children only: they outlive the bound.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import psutil


ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "_supervised_parent_probe.py"
BOUND_S = 5.0
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _running(process: psutil.Process) -> bool:
    """Ended includes a zombie: an orphan's new parent (a container's PID 1) may never reap it."""
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def _kill_supervised_parent(tmp_path: Path, variant: str) -> tuple[list[psutil.Process], list[psutil.Process]]:
    """Start the probe, wait for its children, hard-kill it; returns (children, still alive after the bound)."""
    state_file = tmp_path / "state.json"
    log = (tmp_path / "probe.log").open("wb")
    parent = subprocess.Popen([sys.executable, str(PROBE), str(state_file), variant], cwd=str(ROOT),
                              stdout=log, stderr=subprocess.STDOUT, creationflags=_NO_WINDOW)
    children: list[psutil.Process] = []
    try:
        deadline = time.monotonic() + 120.0
        while not state_file.exists():
            assert parent.poll() is None, f"probe exited early ({parent.returncode}); see {tmp_path / 'probe.log'}"
            assert time.monotonic() < deadline, "probe never reported its children"
            time.sleep(0.1)
        state = json.loads(state_file.read_text(encoding="utf-8"))
        assert all(state["started"].values()), state
        assert state["parsed"] == 1, state
        for pid in state["children"]:
            try:
                children.append(psutil.Process(pid))
            except psutil.NoSuchProcess:
                pass
        # Three supervisor roles and the pool child (the platform may add its own helpers, e.g. a resource tracker).
        assert len(children) >= 4, state
        parent.kill()
        parent.wait(timeout=30)
        bound = time.monotonic() + BOUND_S
        alive = [child for child in children if _running(child)]
        while alive and time.monotonic() < bound:
            time.sleep(0.05)
            alive = [child for child in alive if _running(child)]
        return children, alive
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=30)
        for child in children:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        log.close()


def test_every_worker_ends_within_bound_after_its_parent_is_killed(tmp_path: Path) -> None:
    _children, alive = _kill_supervised_parent(tmp_path, "watched")
    assert not alive, f"workers outlived their killed parent: {[p.pid for p in alive]}"


def test_negative_control_workers_without_the_watch_outlive_the_bound(tmp_path: Path) -> None:
    children, alive = _kill_supervised_parent(tmp_path, "unwatched")
    # Every worker (the three roles and the pool child) is still alive after the bound.
    assert len(alive) >= 4, f"only {len(alive)} of {len(children)} children outlived the bound"
