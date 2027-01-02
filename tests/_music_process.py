"""The music's process for a test: real, silent, in a data folder of the test's own, and gone when the test is over, whatever
became of it. ``House`` has windows (``MusicClient``) in this process, as many as a test wants.

A test that wants the process imports ``house``, and ``plays`` if a song is to play in it, and ``pytestmark`` for where there is no
audio core."""
from __future__ import annotations

import array
import json
import math
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from queue import Empty, SimpleQueue

import psutil
import pytest
from PySide6.QtCore import QCoreApplication, QEventLoop

from core.music_link import client as client_module
from core.music_link import start as start_module
from core.product import DASHBOARD, Product
from core.running_apps import RunningApps
from core.settings import storage_paths
from core.utils.atomic_files import patiently
from smp.audio import loader

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"
pytestmark = pytest.mark.skipif(not (ROOT / loader.FOLDERS[loader.MODULE_NAME]).is_dir(), reason="this checkout has no audio core")
#: Runs the player's entry with something changed first: another version, a rule taken out.
_CHANGED = "import runpy, sys; sys.path.insert(0, {root!r}); exec({change!r}, {{}}); sys.argv = [{entry!r}, *sys.argv[1:]]; " \
           "runpy.run_path({entry!r}, run_name='__main__')"


def until(condition, seconds: float = 15.0) -> bool:
    """The event loop runs until this is so: news is waited for, never a time that somebody has guessed."""
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents | QEventLoop.ProcessEventsFlag.WaitForMoreEvents, 20)
    return bool(condition())


def let_pass(seconds: float) -> None:
    until(lambda: False, seconds)


def processes(folder: Path) -> list[psutil.Process]:
    """Every music's process that works in this folder, known by its command line."""
    found = []
    for process in psutil.process_iter():
        try:
            line = process.cmdline()
            if "--music" in line and f"--log-dir={folder / 'logs'}" in line and process.status() != psutil.STATUS_ZOMBIE:
                found.append(process)
        except psutil.Error:
            continue
    return found


def write_songs(folder: Path, *names: str, seconds: float) -> str:
    folder.mkdir(exist_ok=True)
    tone = array.array("h", (round(800 * math.sin(at * 0.05)) for at in range(8000))) * max(1, round(seconds))
    for name in names:
        with wave.open(str(folder / f"{name}.wav"), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(8000)
            file.writeframes(tone.tobytes())
    return str(folder)


class Window(client_module.MusicClient):
    """One that remembers what it was told."""

    def __init__(self, *args, **kwargs) -> None:
        self.answers: dict[int, dict] = {}
        self.told: list[dict] = []
        super().__init__(*args, **kwargs)
        self.answered.connect(self.answers.__setitem__)
        self.news.connect(self.told.append)

    def ask(self, do: str, **values) -> dict:
        n = self.send(do, **values)
        assert until(lambda: n in self.answers), f"no answer to {do}: {self.presence} {self.reason}"
        return self.answers[n]

    def sees(self, **values) -> bool:
        return until(lambda: self.state is not None and all(self.state[name] == value for name, value in values.items()))

    @property
    def title(self) -> str:
        return self.state["song"]["title"] if self.state and self.state["song"] else ""


class House:
    def __init__(self, folder: Path, monkeypatch) -> None:
        self.folder, self._patch = folder, monkeypatch
        for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
            (folder / name).mkdir(parents=True, exist_ok=True)
            monkeypatch.setenv(name, str(folder / name))
        storage_paths.reset_module_cache()
        monkeypatch.setattr(sys, "argv", ["a test", "--app-sounds=off", f"--log-dir={folder / 'logs'}"])
        self.windows: list[tuple[Window, RunningApps]] = []

    @property
    def library(self) -> Path:
        return storage_paths.get_library_dir()

    def change(self, change: str = "") -> None:
        """Every process from now on begins with this, some lines of Python. ``''``: as it is."""
        real = start_module.command

        def command(product: str) -> list[str]:
            python, entry, *rest = real(product)
            return [python, "-c", _CHANGED.format(root=str(ROOT), change=change, entry=entry), *rest] if change else [python, entry, *rest]

        self._patch.setattr(client_module, "command", command)

    def window(self, product: Product = DASHBOARD, **kwargs) -> Window:
        link = RunningApps(product.name)
        assert link.start()
        window = Window(product, link, **kwargs)
        self.windows.append((window, link))
        return window

    def close(self, window: Window, *, failed: bool = False) -> None:
        for one in [one for one in self.windows if one[0] is window]:
            self.windows.remove(one)
            window.retire(failed=failed)
            one[1].close()

    def songs(self, *names: str, seconds: float = 30.0) -> str:
        """A folder with these songs, each a soft tone."""
        return write_songs(self.folder / "music", *names, seconds=seconds)

    def kept(self, name: str) -> dict:
        """What lies in this file of the library's folder just now, whole: Windows refuses it while it is being replaced. Nothing
        where there is none."""
        try:
            return json.loads(patiently((self.library / name).read_bytes))
        except FileNotFoundError:
            return {}

    def log(self) -> str:
        files = sorted((self.folder / "logs" / "music").glob("*.log*"))
        return "\n".join(file.read_text("utf-8", "replace") for file in files)

    def running(self) -> list[psutil.Process]:
        return processes(self.folder)

    def all_gone(self, seconds: float = 15.0) -> bool:
        end = time.monotonic() + seconds
        while (left := self.running()) and time.monotonic() < end:
            psutil.wait_procs(left, timeout=0.2)
            let_pass(0.02)
        return not self.running()

    def tidy(self) -> list[int]:
        """Everything ends. What had to be killed."""
        for window, _link in list(self.windows):
            self.close(window)
        left = [] if self.all_gone(12) else self.running()
        for process in left:
            process.kill()
        psutil.wait_procs(left, timeout=10)
        storage_paths.reset_module_cache()
        return [process.pid for process in left]


class ControlProgram:
    """``tools/music_control.py`` as somebody uses it: what it says is waited for, and then the next word is typed."""

    def __init__(self, house: House, *paths: str) -> None:
        self.process = subprocess.Popen(
            [sys.executable, str(ROOT / "tools" / "music_control.py"), "--memory", f"--log-dir={house.folder / 'logs'}", *paths],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.heard: list[str] = []
        self._said: SimpleQueue = SimpleQueue()
        threading.Thread(target=lambda: [self._said.put(line) for line in self.process.stdout], daemon=True).start()

    def says(self, *what: str) -> bool:
        """Whether a line with all of this comes, or was the last one."""
        try:
            while not all(one in (self.heard[-1] if self.heard else "") for one in what):
                self.heard.append(self._said.get(timeout=20))
        except Empty:
            return False
        return True

    def types(self, line: str) -> None:
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()

    def end(self) -> None:
        self.process.kill()
        self.process.wait()


@pytest.fixture
def house(qt_app, tmp_path, monkeypatch):
    house = House(tmp_path, monkeypatch)
    yield house
    left = house.tidy()
    assert not left, f"these had to be killed: {left}\n{house.log()[-3000:]}"


@pytest.fixture
def plays(house):
    """A window of the Dashboard, and three songs of which the first plays."""
    window = house.window()
    window.send("open", paths=[house.songs("1", "2", "3")], play=True)
    assert window.sees(phase="playing", playing=True) and window.title == "1"
    return window


def kill(window: Window) -> int:
    """The process this window is connected to dies, without a word."""
    process = psutil.Process(window.process["process"])
    process.kill()
    process.wait(10)
    return process.pid


def shown_by_windows(window: Window) -> int:
    """The process's own window that is never shown, as Windows knows it."""
    import ctypes

    find = ctypes.WinDLL("user32").FindWindowW
    find.restype, find.argtypes = ctypes.c_void_p, (ctypes.c_wchar_p, ctypes.c_wchar_p)
    return find(f"SRPSS_Music_{window.process['process']}_1", None) or 0


def tell_window(hwnd: int, message: int, wparam: int = 0, lparam: int = 0) -> int:
    """As Windows does it: this returns when the window has answered."""
    import ctypes

    send = ctypes.WinDLL("user32").SendMessageW
    send.argtypes, send.restype = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t), ctypes.c_ssize_t
    return send(hwnd, message, wparam, lparam)
