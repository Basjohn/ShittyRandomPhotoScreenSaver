"""``engine/app_start.py``: how the Screensaver, the Dashboard and the player start and end, and in which order.

The order is read from the running programs, each in a process of its own (``app_start_child.py``), by watching the
owners of the steps. It was recorded from ``main.py`` before the steps moved out of it (2 January 2027) and is the same
since.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from engine import app_start
from tests.test_application_kernel import PICTURE_HALF, _printed_by

ROOT = Path(__file__).resolve().parents[1]

# numpy and Qt read some things once, as they are loaded; Qt reads others as the application is made.
LOGS = ["log folder", "logging", "frame trace", "Qt's messages", "flags", "crash capture"]
APPLICATION = ["own sounds", "source head", "scale rounding", "graphics", "the application", "screens", "name",
               "organisation", "version", "icon", "window icon", "decode limit", "picture threads", "fonts"]
END = ["-network", "-settings", "-compiles", "-Qt's messages", "-log flushed", "-logging", "-crash capture"]
SAVER = ["backend", "kernel", "last window", "-kernel"]
STARTS = {
    "screensaver": (["main.py", "/s", "--exit-after=0.3"], ["timer", *SAVER, "-timer"]),
    "dashboard": (["main_dashboard.py", "--exit-after=0.3", "--frame-trace"], ["timer", *SAVER, "-timer"]),
    "diagnostic": (["main_diagnostic.py", "/s", "--exit-after=0.3"], ["timer", *SAVER, "-timer"]),
    "refused": (["main.py", "/s", "--exit-after=0"], []),                                   # an argument nobody can follow
    "player": (["main_player.py", "--smp"], ["timer", "kernel", "-kernel", "-timer"]),      # no window: no backend
    "settings": (["main.py", "/c"], ["Settings"]),
    "preview": (["main.py", "/p", "0"], []),
}


def _start(folder: Path, command: list[str]) -> dict:
    env = dict(os.environ)
    for name in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        (folder / name).mkdir(parents=True, exist_ok=True)
        env[name] = str(folder / name)
    child = [sys.executable, str(ROOT / "tests" / "app_start_child.py"), *command, f"--log-dir={folder / 'logs'}"]
    run = subprocess.run(child, cwd=ROOT, env=env, capture_output=True, text=True, errors="replace", timeout=180,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    said = [line for line in run.stdout.splitlines() if line.startswith("RESULT ")]
    assert said and run.returncode == 0, run.stderr
    return json.loads(said[-1].removeprefix("RESULT "))


@pytest.mark.parametrize("name", STARTS)
def test_every_program_takes_the_same_steps_in_the_same_order(tmp_path, name):
    command, between = STARTS[name]
    result = _start(tmp_path, command)
    steps = result["steps"]
    # What these call once more of their own: the logs begin by closing what was open, the graphics fix the render loop
    # again, and a kernel's end closes the network first.
    for word, again in (("-logging", "logging"), ("render loop", "graphics"), ("-network", "-kernel")):
        if again in steps and steps[steps.index(again) + 1] == word:
            del steps[steps.index(again) + 1]
    assert steps.index("thread pools") < steps.index("render loop") < min(steps.index("numpy"), steps.index("Qt"))
    told = [word for word in steps if word not in ("numpy", "Qt")]
    if sys.platform != "win32":
        between = [word for word in between if word not in ("timer", "-timer")]
    end = [END[0], "-frame trace", *END[1:]] if "--frame-trace" in command else END
    assert told == ["thread pools", "render loop", *LOGS, *APPLICATION, *between, *end]
    assert result["code"] == (2 if name == "refused" else 0)
    # A process that must not unload its libraries ends itself at the last act: after all of ours, before Qt destroys
    # the application under the driver's threads (``AppStart._open_logs``, R-314).
    first = result["before_last_act"]
    assert "PySide6.QtCore" in first and not [name for name in first if (ROOT / name.partition(".")[0]).is_dir()], first
    # A preview shows nothing: no setting, no record of a Vulkan start, no Vulkan for nothing.
    assert result["backend"] == (["opengl", "argument"] if name == "preview" else ["vulkan", "setting"])


def test_nobody_listens_to_the_screens_before_they_are_followed():
    """Whoever is told first of a change asks ``core/screen_labels.py`` whose monitor a screen is now."""
    source = Path(app_start.__file__).read_text(encoding="utf-8")
    between = source.split("app = QApplication(self.argv)", 1)[1].split("follow_screens(app)", 1)[0]
    assert between.strip() == "from core.screen_labels import follow_screens"


def test_it_loads_no_engine_no_source_and_no_qt():
    """The player has nothing of a screensaver, and whoever imports this still has to fix the render loop before Qt.
    Nor our logs, which have to come after Qt."""
    half = tuple(name for name in PICTURE_HALF if name != "rendering.quick") + (
        "rendering.quick.", "PySide6", "numpy", "core.logging", "core.process_end")
    assert _printed_by("import engine.app_start; print(loaded())", half=half) == "[]"
    assert _printed_by("import engine.app_start; engine.app_start.before_qt(); print(loaded())",
                       half=half) == "['rendering.quick.bootstrap']"


@pytest.mark.parametrize("state, unsaved_code, expected", [
    ("durable", 1, 0), ("recovered", 1, 0), ("failed", 1, 1), ("failed", None, 0)])
def test_the_code_is_settled_before_the_process_may_end_itself_with_it(monkeypatch, state, unsaved_code, expected):
    """``leave_compiles_behind`` keeps the code it is told for an end of its own: a later change would reach nobody."""
    from core.logging import logger
    from core.network import bounded_dns
    from core.settings import persistence
    from rendering.quick import bootstrap

    told = []
    monkeypatch.setattr(bounded_dns, "close_network_admission", lambda: None)
    monkeypatch.setattr(persistence, "flush_and_close_settings_persistence", lambda **_kw: {})
    monkeypatch.setattr(persistence, "terminal_settings_durability_state", lambda _metrics: state)
    monkeypatch.setattr(bootstrap, "leave_compiles_behind", told.append)
    monkeypatch.setattr(logger, "flush_logging", lambda: True)
    monkeypatch.setattr(logger, "flush_and_close_logging", dict)
    start = app_start.AppStart.__new__(app_start.AppStart)
    start.name, start._frame_trace, start._record, start._close_crash_capture = "A test", None, None, None
    assert start.end(0, unsaved_code=unsaved_code) == expected and told == [expected]
