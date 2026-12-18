"""Full-resolution stills of the shown display inside the live check (``tools/visualizer_live_check.py --stills``).

At each requested time the runner grabs the first live Quick display's window ``FRAMES`` times, ``GAP_MS`` apart, so
a frame-to-frame flicker shows between consecutive stills: the frame the window presents anyway, read back from its
swap chain on the render thread (``tools/d1_run.py`` ``_FrameGrab``: QRhi, the same path on OpenGL and Vulkan, at
the window's device pixels), held, and encoded at the runner's exit on writer threads (``_FrameWriter``: an encode
during the run cost the whole run, 29 Nov). Each still is saved as
``stills/still_<at>s_<k>.png`` and listed in ``stills.json`` (written after every grab, with the run's graphics API)
with its size, the wall time from request to read-back and the render thread's share. Lower strictness's Vulkan
judge for a port with no stream harness (N5.5): the native program on Vulkan seen at full resolution, beside the same
run's stills on OpenGL.

Never ``QQuickWindow.grabWindow``: it blocks the GUI thread, holding the GIL, while the threaded render loop syncs
and renders a grab frame, and the frame trace's Python slots (``DirectConnection`` on the render thread) need the GIL
there, so the saver deadlocked at 0 % CPU on the first grab (Vulkan, 29 Nov). The read-back waits for nothing.
A grab still adds its frames' read-backs (and holds 33 MB a 4K still until the exit): a stills run is its own run,
never T's, but its timing outside the grabbed frames is the run's own.
**Fails the run:** a time that grabbed nothing (no shown display, or before the reveal), or a grab that failed or
timed out (``_FrameGrab``'s timeout).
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


def graphics_api_name() -> str:
    """The process's Qt Quick graphics API (``opengl``, ``vulkan``, ...), as the run's stills are labelled."""
    from PySide6.QtQuick import QQuickWindow

    return QQuickWindow.graphicsApi().name.lower()


def parse_stills(text: str) -> list[float]:
    """``AT[,AT]`` seconds after the runner starts -> the times, ascending."""
    try:
        return parse_settings_roundtrip(text)
    except ValueError as exc:
        raise ValueError(str(exc).replace("--settings-roundtrip", "--stills")) from None


class StillsDriver:
    """Runner side: schedules the grabs on the engine and saves them."""

    def __init__(self, times, *, began: float, out_dir: Path, frames: int = FRAMES, gap_ms: int = GAP_MS,
                 grabber=None, writer=None, backend=None) -> None:
        self.times = list(times)
        self.began = float(began)
        self.out_dir = Path(out_dir)
        self.frames = int(frames)
        self.gap_ms = int(gap_ms)
        self.stills: list[dict] = []
        self.events: list[dict] = []
        self.backend: str | None = None
        self._engine_ref = None
        self._revealed = False
        # ``grabber(window, on_done)``: one read-back of the window's next frame; ``writer``: ``submit(work, on_done)``
        # off the GUI thread; ``backend()``: the run's graphics API name. Defaults are the live saver's (``attach``).
        self._grabber, self._writer, self._backend = grabber, writer, backend
        self._grabs: list = []                   # the pending read-backs, kept alive until delivered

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
        self._live_defaults()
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

    def _live_defaults(self) -> None:
        """The live saver's grabber, writer and backend (made on the GUI thread: the grab relay's affinity)."""
        from tools import d1_run          # lazily: d1_run imports the live check, which imports this module

        if self._grabber is None:
            self._grabber = d1_run._FrameGrab
        if self._writer is None:
            self._writer = d1_run._FrameWriter()
        if self._backend is None:
            self._backend = graphics_api_name

    def grab(self, window, at: float, k: int) -> None:
        """Start one still: the window's next presented frame, read back on its render thread (never
        ``grabWindow``); saved when it arrives (``_grabbed``)."""
        if self.backend is None and self._backend is not None:
            self.backend = self._backend()
        begin = time.perf_counter_ns()
        slot = {"grab": None, "done": False}
        grab = self._grabber(window, partial(self._grabbed, at, k, begin, slot))
        slot["grab"] = grab
        if not slot["done"]:
            self._grabs.append(grab)

    def _grabbed(self, at: float, k: int, begin: int, slot: dict, result) -> None:
        """GUI thread: the read-back (a frame, or the grab's error); held, encoded and saved at the exit drain."""
        slot["done"] = True
        grab = slot["grab"]
        if grab is not None and grab in self._grabs:
            self._grabs.remove(grab)
        delivered = time.perf_counter_ns()
        # ``*_ns`` on the frame trace's clock (``perf_counter_ns``): a reader cuts the grabbed frames out of the trace.
        record = {"at": at, "k": k, "grabbed_at": self._now(), "saved": False,
                  "requested_ns": begin, "delivered_ns": delivered,
                  "grab_ms": round((delivered - begin) / 1e6, 2),
                  "render_thread_ms": (None if getattr(grab, "render_thread_ms", None) is None
                                       else round(grab.render_thread_ms, 2))}
        self.stills.append(record)
        if hasattr(result, "texture_format"):
            record["read_back_format"] = str(getattr(result.texture_format, "name", result.texture_format))
        if isinstance(result, BaseException):
            record["error"] = repr(result)
            self._flush()
            return
        folder = self.out_dir / "stills"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"still_{at:g}s_{k}.png"
        record["path"] = str(path)
        self._flush()

        def work():
            from tools.d1_run import frame_image

            image = frame_image(result)
            return [image.width(), image.height()], bool(image.save(str(path)))

        def saved(outcome) -> None:
            if isinstance(outcome, BaseException):
                record["error"] = repr(outcome)
            else:
                record["size"], record["saved"] = outcome
            self._flush()

        self._writer.submit(work, saved)

    def finish(self) -> None:
        """At the runner's exit: the writes still pending are waited for and recorded."""
        drain = getattr(self._writer, "drain", None)
        if drain is not None:
            drain()

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), **fields})
        self._flush()

    def state(self) -> dict:
        return {"times": self.times, "frames": self.frames, "backend": self.backend, "grab": "render_thread_readback",
                "stills": self.stills, "events": self.events}

    def _flush(self) -> None:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        (self.out_dir / "stills.json").write_text(json.dumps(self.state(), indent=1), encoding="utf-8")


def analyse_stills(state: dict | None, *, frames: int | None = None) -> dict:
    """Each time's saved stills; a time short of ``frames`` saved grabs fails (by default the burst the run asked for,
    its ``stills.json`` ``frames``: ``--still-frames``)."""
    if state is None:
        return {"times": [], "failures": ["the runner left no stills.json"]}
    if frames is None:
        frames = int(state.get("frames", FRAMES))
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
