"""A hidden host never hangs its caller. Its frame has a deadline (ABI 80, SideDefects: ``frames(n)`` waited for the
render thread unbounded), and one left open at interpreter exit is closed then (an open host hung every exit).

A frame past its deadline wedges the host instead of hanging the caller: the call raises with the frame and the render
thread's step, every later call but ``state`` and ``close`` refuses, and close leaks what that frame still holds rather
than join a thread that may never come back. Such a process ends itself once it has reported (24 Dec): left to Python's
and the driver's own end, with the thread still inside the driver, it ended with an access violation. A child process
each, because a wedged host leaks its render thread and device.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from rendering.native.hosts import WEDGED_EXIT_CODE

ROOT = Path(__file__).resolve().parents[1]

CHILD = r'''
import json, sys, time
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication
app = QApplication([])
from rendering.native import NativeCoreUnavailable
from rendering.quick import bootstrap
try:
    core = bootstrap._load_native_core()
except NativeCoreUnavailable as exc:
    print("PROBE " + json.dumps({"skip": str(exc)})); raise SystemExit(0)
out = {}
fine = core.hidden_host(64, 48)                 # the control: the default deadline, and a bad one refused
fine.frames(2)
fine.read(deadline_s=30)
try:
    fine.frames(1, deadline_s=0)
except ValueError as exc:
    out["zero"] = str(exc)
out["fine_wedged"] = fine.state().get("wedged")
fine.close()
from PySide6.QtQuick import QQuickItem


class Slow(QQuickItem):                         # its sync (the render thread, the GUI thread waiting) outlives 0.1 s
    def __init__(self):
        super().__init__()
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)

    def updatePaintNode(self, node, data):
        time.sleep(0.5)
        return node


host = core.hidden_host(64, 48)
slow = Slow()
host.set_content(slow)
started = time.perf_counter()
try:
    host.read(deadline_s=0.1)
except RuntimeError as exc:
    out["late"] = str(exc)
out["waited_s"] = time.perf_counter() - started
out["state_wedged"] = host.state().get("wedged")
try:
    host.frames(1)
except RuntimeError as exc:
    out["after"] = str(exc)
time.sleep(1.0)                                 # the late frame ends on its thread before close hands the item back
out["close"] = host.close()
print("PROBE " + json.dumps(out), flush=True)
'''


def test_a_frame_past_its_deadline_wedges_the_host_instead_of_hanging():
    completed = subprocess.run([sys.executable, "-c", CHILD, str(ROOT)], cwd=ROOT, text=True, capture_output=True,
                               check=False, timeout=180)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]
    assert completed.returncode == WEDGED_EXIT_CODE and lines, completed.stdout + completed.stderr
    out = json.loads(lines[-1][len("PROBE "):])
    assert "skip" not in out, out
    assert "0.001 to 3600" in out["zero"] and out["fine_wedged"] is None        # the control: never wedged
    assert "did not finish within 0.1 s (the render thread in sync)" in out["late"], out
    assert out["waited_s"] < 0.45, out                                         # returned at its deadline, not the sync's end
    assert out["state_wedged"] and out["state_wedged"] in out["late"]
    assert out["after"].startswith("the hidden host is wedged: frame 1")
    close = out["close"]
    assert close["wedged"] == out["state_wedged"] and any("leaked" in step for step in close["steps"]), close


STUCK_AT_EXIT = r'''
import sys, time
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication
app = QApplication([])
from PySide6.QtQuick import QQuickItem
from rendering.quick import bootstrap
core = bootstrap._load_native_core()


class Stuck(QQuickItem):                        # as a driver's compile that outlives the program
    def __init__(self):
        super().__init__()
        self.setFlag(QQuickItem.Flag.ItemHasContents, True)

    def updatePaintNode(self, node, data):
        time.sleep(float(sys.argv[2]))
        return node


host = core.hidden_host(64, 48)
stuck = Stuck()
host.set_content(stuck)
try:
    host.frames(1, deadline_s=0.1)
except RuntimeError as exc:
    print("PROBE", exc)                         # not flushed: the exit's own duty
host.close()
'''


def test_a_process_whose_render_thread_never_came_back_ends_at_once_after_its_report():
    started = time.monotonic()
    completed = subprocess.run([sys.executable, "-c", STUCK_AT_EXIT, str(ROOT), "45"], cwd=ROOT, text=True,
                               capture_output=True, check=False, timeout=120)
    took = time.monotonic() - started
    assert completed.returncode == WEDGED_EXIT_CODE, (completed.returncode, completed.stdout + completed.stderr)
    assert "did not finish within 0.1 s" in completed.stdout and took < 40.0, took


OPEN_AT_EXIT = r'''
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtWidgets import QApplication
app = QApplication([])
from rendering.quick import bootstrap
core = bootstrap._load_native_core()
host = core.hidden_host(64, 48)
host.frames(1)
print("PROBE exiting with the host open", flush=True)
raise SystemExit(3)                             # as a failing script or test child does
'''


def test_a_hidden_host_left_open_does_not_hang_the_exit():
    """Left to the module's teardown, the host's close waited on a render thread the exiting process had already
    ended: the exit hung forever (19 Dec), so a failing child timed out instead of failing."""
    completed = subprocess.run([sys.executable, "-c", OPEN_AT_EXIT, str(ROOT)], cwd=ROOT, text=True,
                               capture_output=True, check=False, timeout=60)
    assert completed.returncode == 3 and "PROBE exiting" in completed.stdout, completed.stdout + completed.stderr
