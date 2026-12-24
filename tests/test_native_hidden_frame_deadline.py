"""A hidden host never hangs its caller. Its frame has a deadline (ABI 80, SideDefects: ``frames(n)`` waited for the
render thread unbounded), and one left open at interpreter exit is closed then (an open host hung every exit).

A frame past its deadline wedges the host instead of hanging the caller: the call raises with the frame and the render
thread's step, every later call but ``state`` and ``close`` refuses, and close leaks what that frame still holds rather
than join a thread that may never come back. Such a process ends itself once every other exit handler has run
(``core/process_end.py``, R-314): left to Python's and the driver's own end, with the thread still inside the driver, it
ended with an access violation. A child process each, because a wedged host leaks its render thread and device.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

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
from pathlib import Path
sys.path.insert(0, sys.argv[1])
if sys.argv[4] == "settings first":             # whatever the entry imports first: our writer, or Qt with its own handler
    import core.settings.persistence
from PySide6.QtWidgets import QApplication
app = QApplication([])
from core.settings import persistence
from core.settings.settings_manager import SettingsManager
settings = SettingsManager(organization="WedgedExit", application="WedgedExit", storage_base_dir=Path(sys.argv[3]))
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
durable = persistence._atomic_replace_durable
persistence._atomic_replace_durable = lambda *paths: (time.sleep(0.5), durable(*paths))      # still under way at the exit
settings.set("sources.folders", [sys.argv[5]])
'''


@pytest.mark.parametrize("order", ("settings first", "Qt first"))
def test_a_process_whose_render_thread_never_came_back_ends_itself_after_its_last_settings_write(tmp_path, order):
    """24 Dec: the first cure ended the process in the handler that closes the hosts. That one is registered with the
    first host, so it ran before the settings writer's, and the last change of a setting was lost."""
    started, change = time.monotonic(), "the last change before the exit"
    completed = subprocess.run([sys.executable, "-c", STUCK_AT_EXIT, str(ROOT), "45", str(tmp_path), order, change],
                               cwd=ROOT, text=True, capture_output=True, check=False, timeout=120)
    took = time.monotonic() - started
    assert completed.returncode == WEDGED_EXIT_CODE, (completed.returncode, completed.stdout + completed.stderr)
    assert "did not finish within 0.1 s" in completed.stdout and took < 40.0, took
    written = [path.name for path in tmp_path.rglob("*.json") if change in path.read_text(encoding="utf-8")]
    assert written, [str(path) for path in tmp_path.rglob("*")]


FIRST_HANDLERS = r'''
import atexit, importlib, json, sys
sys.path.insert(0, sys.argv[1])
before, true_register = [], atexit.register
def register(handler, *args, **kwargs):
    before.append(getattr(handler, "__module__", "") or "")
    return true_register(handler, *args, **kwargs)
atexit.register = register
for name in sys.argv[2:]:
    importlib.import_module(name)
print("PROBE " + json.dumps(before[:before.index("core.process_end")]))
'''


@pytest.mark.parametrize("entry", (("main",), ("ui.studio.appearance.preview_host", "rendering.native.hosts")))
def test_no_exit_handler_of_ours_comes_before_the_last_act(entry):
    """A handler registered before it never runs in a process that ends itself. Python's and Qt's own may."""
    completed = subprocess.run([sys.executable, "-c", FIRST_HANDLERS, str(ROOT), *entry], cwd=ROOT, text=True,
                               capture_output=True, check=False, timeout=120)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    first = json.loads(completed.stdout.split("PROBE ", 1)[1])
    ours = {path.name for path in ROOT.iterdir() if path.is_dir() or path.suffix == ".py"} | {"main", "versioning"}
    assert not [name for name in first if name.split(".")[0] in ours], first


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
