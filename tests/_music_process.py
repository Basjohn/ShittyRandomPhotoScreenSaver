"""The music's process for a test: real, silent, in a data folder of the test's own, and gone when the test is over, whatever
became of it. ``House`` has windows (``MusicClient``) in this process, as many as a test wants."""
from __future__ import annotations

import array
import math
import sys
import time
import wave
from pathlib import Path

import psutil
from PySide6.QtCore import QCoreApplication, QEventLoop

from core.music_link import client as client_module
from core.music_link import start as start_module
from core.product import DASHBOARD, Product
from core.running_apps import RunningApps
from core.settings import storage_paths

ROOT = Path(__file__).resolve().parents[1]
#: Runs the player's entry with something changed first: another version, a rule taken out.
_CHANGED = "import runpy, sys; sys.path.insert(0, {root!r}); {change}; sys.argv = [{entry!r}, *sys.argv[1:]]; " \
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
        """The next process begins with this. ``''``: as it is."""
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
        folder = self.folder / "music"
        folder.mkdir(exist_ok=True)
        tone = array.array("h", (round(800 * math.sin(at * 0.05)) for at in range(8000))) * max(1, round(seconds))
        for name in names:
            with wave.open(str(folder / f"{name}.wav"), "wb") as file:
                file.setnchannels(1)
                file.setsampwidth(2)
                file.setframerate(8000)
                file.writeframes(tone.tobytes())
        return str(folder)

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
