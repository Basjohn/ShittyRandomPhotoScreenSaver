"""The engine that plays, and whether anybody can hear it. That is decided once, when the process starts, and for good.

**Silent:** it plays into memory and loads the module that no device can be reached from. So it is on a hidden desktop of ours,
and when whoever started the app has said ``--app-sounds=off``, as every tool of ours does that starts one; the client hands
on what the app has understood. The rule is the one of the app's own sounds (``core.audio.admission.hushed``). Only otherwise does it load the listener's module, whose way to a device the first press on Play opens.
"""
from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable
from typing import Any

from core.app_icon_path import icon_path_candidates
from core.audio.core_module import AudioCore
from smp.audio import loader

MEMORY_RATE = 48000
#: How far the memory's time goes in one step.
STEP_S = 0.02
#: All our music is one entry in the system's list of volumes, whichever process plays it and whenever: Windows wants a number
#: nobody else has, Linux an identity.
GROUP = "{DA4C5E15-732D-4623-8EE0-589E0FA3B2FE}" if sys.platform == "win32" else "srpss"


def shown() -> dict[str, str]:
    """What the system's list of volumes shows of us: this process has no window it could take a name or a picture from. Without
    a picture Windows shows the program's own. Linux knows pictures by their name in a theme, and no theme has ours."""
    pictures = (str(path) for path in icon_path_candidates() if path.is_file()) if sys.platform == "win32" else ()
    return {"name": "SRPSS", "icon": next(iter(pictures), ""), "group": GROUP}


def make_engine(silent: bool, load: Callable[..., AudioCore] = loader.load) -> tuple[Any, Any]:
    """The engine, and the module it is from."""
    if silent:
        core = load()
        return core.module.Engine(rate=MEMORY_RATE), core.module
    core = load(name=loader.LISTENER_NAME)
    # The leave to have a device alone is the music's, and it is used only where the user says so for that device.
    return core.module.Engine(listener=True, alone=True, **shown()), core.module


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
