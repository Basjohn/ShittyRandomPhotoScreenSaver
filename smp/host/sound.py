"""The engine that plays, and whether anybody can hear it. That is decided once, when the process starts, and for good.

**Silent:** it plays into memory and loads the module that no device can be reached from. So it is on a hidden desktop of ours,
and when whoever started the app has said ``--app-sounds=off``, as every tool of ours does that starts one; the client hands
that word on. Only otherwise does it load the listener's module, whose way to a device the first press on Play opens.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from core.audio.core_module import AudioCore
from core.diagnostics.experiment_flags import APP_SOUNDS_FLAG
from core.windows.desktop_context import is_our_hidden_desktop
from smp.audio import loader

MEMORY_RATE = 48000
#: How far the memory's time goes in one step.
STEP_S = 0.02


def silence(*, desktop: str, wish: bool | None) -> str | None:
    """Why nobody is to hear this process; None: the listener may. ``wish``: what ``--app-sounds`` says, if it is there."""
    if wish is False:
        return f"it was started with {APP_SOUNDS_FLAG}=off"
    if is_our_hidden_desktop(desktop):
        return f"it runs on {desktop}, a desktop of our own that nobody sees"
    return None


def make_engine(silent: bool, load: Callable[..., AudioCore] = loader.load) -> tuple[Any, Any]:
    """The engine, and the module it is from."""
    if silent:
        core = load()
        return core.module.Engine(rate=MEMORY_RATE), core.module
    core = load(name=loader.LISTENER_NAME)
    return core.module.Engine(listener=True), core.module


class MemoryTime:
    """A device has a clock, memory has none: this moves it on as time passes, on a thread of its own, while ``run`` says so.
    Only a silent process has one. It sleeps without a time limit while nothing plays."""

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        self._runs, self._over = threading.Event(), False
        self._thread = threading.Thread(target=self._go, name="memory's time", daemon=True)
        self._thread.start()

    def run(self, on: bool) -> None:
        if on != self._runs.is_set():
            self._runs.set() if on else self._runs.clear()

    def close(self) -> None:
        self._over = True
        self._runs.set()
        self._thread.join()

    def _go(self) -> None:
        while True:
            self._runs.wait()
            before = time.perf_counter()
            while self._runs.is_set():
                if self._over:
                    return
                time.sleep(STEP_S)
                now = time.perf_counter()
                self._engine.advance(round((now - before) * MEMORY_RATE))
                before = now
