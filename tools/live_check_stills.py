"""Full-resolution stills of the shown display inside the live check (``tools/visualizer_live_check.py --stills``).

At each requested time the runner grabs the first live Quick display's window (``QQuickWindow.grabWindow``: the
scene as the backend renders it, OpenGL or Vulkan, at the window's device pixels) ``FRAMES`` times, ``GAP_MS``
apart, so a frame-to-frame flicker shows between consecutive stills. Each still is saved as
``stills/still_<at>s_<k>.png`` and listed in ``stills.json`` (written after every grab) with its size and the GUI time
the grab took. Lower strictness's Vulkan judge for a port with no stream harness (N5.5): the native program on
Vulkan seen at full resolution, beside the same run's stills on OpenGL.

A grab renders and reads back on the GUI turn, so it holds that frame: a stills run is its own run, never T's.
**Fails the run:** a time that grabbed nothing (no shown display, or before the reveal).
"""
from __future__ import annotations

import json
import time
import weakref
from functools import partial
from pathlib import Path

from tools.live_check_settings_roundtrip import parse_settings_roundtrip

#: Grabs per time, ``GAP_MS`` apart.
FRAMES = 4
GAP_MS = 17


def parse_stills(text: str) -> list[float]:
    """``AT[,AT]`` seconds after the runner starts -> the times, ascending."""
    try:
        return parse_settings_roundtrip(text)
    except ValueError as exc:
        raise ValueError(str(exc).replace("--settings-roundtrip", "--stills")) from None


class StillsDriver:
    """Runner side: schedules the grabs on the engine and saves them."""

    def __init__(self, times, *, began: float, out_dir: Path, frames: int = FRAMES, gap_ms: int = GAP_MS) -> None:
        self.times = list(times)
        self.began = float(began)
        self.out_dir = Path(out_dir)
        self.frames = int(frames)
        self.gap_ms = int(gap_ms)
        self.stills: list[dict] = []
        self.events: list[dict] = []
        self._engine_ref = None
        self._revealed = False

    def install(self, *, engine_class=None, patch=setattr) -> None:
        if engine_class is None:
            from engine.screensaver_engine import ScreensaverEngine as engine_class
        driver = self
        initialize = engine_class.initialize

        def initialize_and_schedule(engine, *args, **kwargs):
            result = initialize(engine, *args, **kwargs)
            if result and driver._engine_ref is None:
                driver.attach(engine)
            return result

        reveal = engine_class._freeze_revealed_generation

        def recorded_reveal(engine, *args, **kwargs):
            try:
                return reveal(engine, *args, **kwargs)
            finally:
                driver._revealed = True

        patch(engine_class, "initialize", initialize_and_schedule)
        patch(engine_class, "_freeze_revealed_generation", recorded_reveal)

    def attach(self, engine) -> None:
        from PySide6.QtCore import QTimer

        self._engine_ref = weakref.ref(engine)
        now = time.monotonic()
        for at in self.times:
            QTimer.singleShot(max(0, int(round((self.began + at - now) * 1000.0))), engine, partial(self.fire, at))
        self._event("armed", times=self.times)

    @staticmethod
    def _window(engine):
        """The first live Quick display's window."""
        manager = getattr(engine, "display_manager", None)
        for display in tuple(getattr(manager, "displays", ()) or ()):
            runtime = getattr(display, "runtime", None)
            if not getattr(display, "is_retired", True) and hasattr(runtime, "view_orbit_requested"):
                return runtime.window
        return None

    def fire(self, at: float, *, schedule=None) -> None:
        engine = self._engine_ref() if self._engine_ref is not None else None
        window = self._window(engine) if engine is not None else None
        if window is None or not self._revealed:
            self._event("not_grabbed", at=at, revealed=self._revealed)
            return
        if schedule is None:
            from PySide6.QtCore import QTimer

            def schedule(ms, call):
                QTimer.singleShot(ms, engine, call)

        for k in range(self.frames):
            schedule(k * self.gap_ms, partial(self.grab, window, at, k))

    def grab(self, window, at: float, k: int) -> None:
        begin = time.perf_counter_ns()
        image = window.grabWindow()
        end = time.perf_counter_ns()
        folder = self.out_dir / "stills"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"still_{at:g}s_{k}.png"
        saved = bool(image.save(str(path)))
        self.stills.append({"at": at, "k": k, "grabbed_at": self._now(), "path": str(path), "saved": saved,
                            "size": [image.width(), image.height()], "grab_ms": round((end - begin) / 1e6, 2)})
        self._flush()

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), **fields})
        self._flush()

    def state(self) -> dict:
        return {"times": self.times, "frames": self.frames, "stills": self.stills, "events": self.events}

    def _flush(self) -> None:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        (self.out_dir / "stills.json").write_text(json.dumps(self.state(), indent=1), encoding="utf-8")


def analyse_stills(state: dict | None, *, frames: int = FRAMES) -> dict:
    """Each time's saved stills; a time short of ``frames`` saved grabs fails."""
    if state is None:
        return {"times": [], "failures": ["the runner left no stills.json"]}
    rows, failures = [], []
    for at in state.get("times", ()):
        saved = [s for s in state.get("stills", ()) if s["at"] == at and s["saved"]]
        rows.append({"at": at, "saved": len(saved), "paths": [s["path"] for s in saved],
                     "size": saved[0]["size"] if saved else None,
                     "grab_ms": [s["grab_ms"] for s in saved]})
        if len(saved) < frames:
            failures.append(f"the stills at {at:g}s saved {len(saved)} of {frames}")
    return {"times": rows, "failures": failures}


def print_stills(summary: dict) -> None:
    for row in summary["times"]:
        print(f"stills at {row['at']:g}s: {row['saved']} saved, {row['size']}, grab ms {row['grab_ms']}")
    for failure in summary["failures"]:
        print(f"FAIL stills: {failure}")
