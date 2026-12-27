"""How the player's engine wakes its host: ``core/audio/news.py`` on an event of the system's, and the engine's own event in a
Qt program and in a thread that sleeps. What sets it and what does not is ``native/audio/tests/event_test.cpp``'s. In memory
only: no device is opened."""
from __future__ import annotations

import os
import sys
import threading
import time
import wave
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer

from core import smp as gate
from core.audio.news import notifier, wait
from smp.audio import loader

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = ROOT / loader.FOLDERS[loader.MODULE_NAME]
needs_module = pytest.mark.skipif(not INSTALLED.is_dir(), reason=f"this checkout has no {loader.FOLDERS[loader.MODULE_NAME]}")
WINDOWS = sys.platform == "win32"


class _Event:
    """One of the system's, as the engine makes it."""

    def __init__(self) -> None:
        if WINDOWS:
            import ctypes
            from ctypes import wintypes

            self._system = ctypes.WinDLL("kernel32")
            self._system.CreateEventW.restype = wintypes.HANDLE
            for name in ("SetEvent", "ResetEvent", "CloseHandle"):
                getattr(self._system, name).argtypes = (wintypes.HANDLE,)
            self.number = self._system.CreateEventW(None, True, False, None)
        else:
            self.number = os.eventfd(0, os.EFD_NONBLOCK)

    def set(self) -> None:
        self._system.SetEvent(self.number) if WINDOWS else os.eventfd_write(self.number, 1)

    def clear(self) -> None:
        self._system.ResetEvent(self.number) if WINDOWS else os.eventfd_read(self.number)

    def close(self) -> None:
        self._system.CloseHandle(self.number) if WINDOWS else os.close(self.number)


def test_waiting_ends_with_the_event_or_with_the_time():
    event = _Event()
    try:
        begun = time.monotonic()
        assert not wait(event.number, 0.1) and time.monotonic() - begun > 0.05
        event.set()
        assert wait(event.number) and wait(event.number, 0)     # it stays set until somebody clears it
        event.clear()
        assert not wait(event.number, 0)
        threading.Timer(0.05, event.set).start()
        assert wait(event.number, 10)                           # and Python's other threads run meanwhile
    finally:
        event.close()
    with pytest.raises(OSError):
        wait(event.number, 0)                                   # of an engine that is closed


def _loop(milliseconds: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def test_a_qt_program_is_called_while_the_event_is_set(qt_app):
    event, calls, enough = _Event(), [], 3

    def told() -> None:
        calls.append(threading.current_thread())
        if len(calls) == enough:
            event.clear()                                       # as asking for the state does

    awake = notifier(event.number, told)
    try:
        _loop(100)
        assert not calls
        threading.Timer(0.05, event.set).start()                # another thread, as the core's are
        _loop(500)
        assert calls == [threading.main_thread()] * enough
        event.set()
        enough = 4
        _loop(200)
        assert len(calls) == enough
    finally:
        awake.setEnabled(False)
        awake.deleteLater()
        event.close()


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    engine = loader.load().module.Engine(rate=48000)
    yield engine
    engine.close()


@pytest.fixture
def song(tmp_path) -> str:
    with wave.open(str(tmp_path / "song.wav"), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(48000)
        file.writeframes(b"\1\2" * 48000 * 5)
    return str(tmp_path / "song.wav")


@needs_module
def test_a_thread_that_sleeps_hears_of_every_wish_and_of_nothing_else(engine, song):
    engine.state()
    heard, over = [], threading.Event()

    def host() -> None:
        while wait(engine.event(), 5):
            state = engine.state()
            heard.append(state)
            if state["results"] and state["results"][-1]["of"] == 3:
                over.set()
                return

    thread = threading.Thread(target=host)
    thread.start()
    engine.command(1, "track", track=1, path=song)
    engine.command(2, "play")
    time.sleep(0.2)
    engine.command(3, "volume", level=0.5)
    assert over.wait(5)
    thread.join()
    assert heard[-1]["volume"] == 0.5 and heard[-1]["phase"] == "playing" and len(heard) <= 12
    assert [one["news"] for one in heard] == sorted(one["news"] for one in heard)


@needs_module
def test_a_qt_program_is_woken_by_its_own_event_loop(engine, song, qt_app):
    states = []
    loop = QEventLoop()

    def told() -> None:
        states.append(engine.state())
        if states[-1]["phase"] == "paused" and states[-1]["frames"] == 5 * 48000:
            loop.quit()

    awake = notifier(engine.event(), told)
    late = QTimer(singleShot=True, interval=10000)
    late.timeout.connect(loop.quit)
    late.start()
    engine.command(1, "pause")
    engine.command(2, "track", track=1, path=song)
    loop.exec()
    assert late.isActive(), states and states[-1]
    late.stop()
    known = len(states)
    _loop(200)
    assert len(states) <= known + 1 and not wait(engine.event(), 0)     # then nothing changes, and nobody is woken
    awake.setEnabled(False)
    awake.deleteLater()
