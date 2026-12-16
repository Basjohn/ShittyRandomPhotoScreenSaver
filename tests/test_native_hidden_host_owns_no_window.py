"""R-293: the native core's hidden host renders on its own thread, and that thread owns no window.

Windows sends a display change to every thread that owns a top-level window. With the render control's own OpenGL
fallback surface made on the render thread, Qt removed the ``QScreen`` there, deleted it, and left every GUI-thread slot
of ``screenRemoved`` a dead pointer: heap corruption at a display loss. A child process, because the graphics API is
chosen once per process.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

CHILD = r'''
import ctypes, json, sys
from ctypes import wintypes as w
sys.path.insert(0, sys.argv[1])
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtWidgets import QApplication
QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
app = QApplication([])
from rendering.native import NativeCoreUnavailable, loader
from rendering.quick import bootstrap
user32 = ctypes.WinDLL("user32")
PROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

def windows_of(thread):
    found = []
    def seen(hwnd, _):
        name = ctypes.create_unicode_buffer(200)
        user32.GetClassNameW(w.HWND(hwnd), name, 200)
        found.append(name.value)
        return True
    user32.EnumThreadWindows(int(thread), PROC(seen), 0)
    return found

try:
    core = bootstrap._load_native_core()
except NativeCoreUnavailable as exc:
    print(json.dumps({"skip": str(exc)})); raise SystemExit(0)
gui = ctypes.WinDLL("kernel32").GetCurrentThreadId()
before = len(windows_of(gui))
host = core.hidden_host(64, 48)
host.frames(1)
state = host.state()
out = {"backend": state["backend"], "separate": state["render_thread"] != str(gui), "gui": before,
       "made": windows_of(state["render_thread"])}
host.force_device_loss()
host.frames(2)
out["rebuilt"] = windows_of(state["render_thread"])
out["losses"] = len(host.state()["device_losses"])
host.close()
again = core.hidden_host(64, 48)            # the surface is made and given back with each host
again.frames(1)
out["second"] = windows_of(again.state()["render_thread"])
again.close()
out["gui_after"] = len(windows_of(gui))
print(json.dumps(out))
'''


@pytest.mark.skipif(sys.platform != "win32", reason="reads Windows' own list of a thread's windows")
def test_the_hidden_hosts_render_thread_owns_no_window_on_opengl():
    run = subprocess.run([sys.executable, "-c", CHILD, str(ROOT)], capture_output=True, text=True, timeout=120, cwd=ROOT,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    assert run.returncode == 0, run.stdout + run.stderr
    facts = json.loads(run.stdout.strip().splitlines()[-1])
    if "skip" in facts:
        pytest.skip(facts["skip"])
    assert facts["backend"] == "OpenGL" and facts["separate"], facts
    assert facts["losses"] == 1, facts
    assert facts["made"] == [] and facts["rebuilt"] == [] and facts["second"] == [], facts
    assert facts["gui_after"] == facts["gui"], facts           # each host gives its window back
