"""``tools/display_loss_run.py`` (R-293's method), the parts that need no display loss."""
from __future__ import annotations

import sys
import threading

import pytest

from tools import display_loss_run as tool

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own windows, threads and debugger")


def test_the_debugger_gets_the_real_interpreter_not_the_venvs_launcher():
    plain = tool.command(["tests/test_a.py"], cdb=None, watch=True)
    assert plain[0] == sys.executable and plain[plain.index(tool.PLUGIN) - 1] == "-p"
    under = tool.command(["tests/test_a.py"], cdb="cdbX64.exe", watch=False, script="s.txt")
    assert under[:3] == ["cdbX64.exe", "-cf", "s.txt"] and under[3] == sys._base_executable
    assert tool.PLUGIN not in under


def test_a_signal_raised_off_the_gui_thread_names_that_thread_and_its_stack(qt_app):
    gui = threading.get_native_id()
    assert tool.describe("screenRemoved", gui).endswith("screenRemoved on the GUI thread")
    said = []
    worker = threading.Thread(target=lambda: said.append(tool.describe("screenRemoved", gui)))
    worker.start()
    worker.join()
    assert "on ANOTHER thread" in said[0] and "windows []" in said[0] and "python3" in said[0]
    assert tool.windows_of(gui)                         # Qt's own hidden windows live on the GUI thread


def test_nothing_is_lost_when_the_tv_cannot_be_taken_out(monkeypatch, capsys):
    calls = []

    def refused(command, **_kwargs):
        calls.append(command)
        return type("Done", (), {"returncode": 1})()

    monkeypatch.setattr(tool.subprocess, "run", refused)
    monkeypatch.setattr(tool.subprocess, "Popen", lambda *_a, **_k: pytest.fail("started without a TV to lose"))
    assert tool.main(["--lose-at", "test_x", "tests/test_a.py"]) == 2
    assert len(calls) == 1 and calls[0][-1] == "check" and "cannot be taken out" in capsys.readouterr().out
