"""The hidden host's frame has a deadline (ABI 80, SideDefects: ``frames(n)`` waited for the render thread unbounded).

A frame past its deadline wedges the host instead of hanging the caller: the call raises with the frame and the render
thread's step, every later call but ``state`` and ``close`` refuses, and close leaks what that frame still holds rather
than join a thread that may never come back. A child process, because a wedged host leaks its render thread and device.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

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
host = core.hidden_host(3840, 2160)             # a first frame read back at 4K: never within a millisecond
try:
    host.read(deadline_s=0.001)
except RuntimeError as exc:
    out["late"] = str(exc)
out["state_wedged"] = host.state().get("wedged")
try:
    host.frames(1)
except RuntimeError as exc:
    out["after"] = str(exc)
out["close"] = host.close()
time.sleep(2.0)                                 # the late frame ends on the leaked thread before the process does
print("PROBE " + json.dumps(out), flush=True)
'''


def test_a_frame_past_its_deadline_wedges_the_host_instead_of_hanging():
    completed = subprocess.run([sys.executable, "-c", CHILD, str(ROOT)], cwd=ROOT, text=True, capture_output=True,
                               check=False, timeout=180)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]
    assert completed.returncode == 0 and lines, completed.stdout + completed.stderr
    out = json.loads(lines[-1][len("PROBE "):])
    assert "skip" not in out, out
    assert "0.001 to 3600" in out["zero"] and out["fine_wedged"] is None        # the control: never wedged
    assert "did not finish within 0.001 s" in out["late"] and "render thread in" in out["late"], out
    assert out["state_wedged"] and out["state_wedged"] in out["late"]
    assert out["after"].startswith("the hidden host is wedged: frame 1")
    close = out["close"]
    assert close["wedged"] == out["state_wedged"] and any("leaked" in step for step in close["steps"]), close
