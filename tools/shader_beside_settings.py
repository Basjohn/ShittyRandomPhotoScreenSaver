"""What compiling ahead costs the Settings window that is open meanwhile, and the Visualizer that comes back in the middle
of it: the part inside the saver process (``tools/shader_preparation_proof.py --beside``, through
``tools/shader_recipes_session.py``).

The saver's own Settings request opens the real dialog, on the run's private desktop. A walk goes through every page by its
button and scrolls each that can be, while a timer of ``BEAT_MS`` beats on the interface thread: its longest silence is what a
hand would feel. The first walk of a dialog builds its pages and is not judged.

1. Settings, a walk, a walk without the compile, closed: how the Visualizer comes back by itself.
2. Settings, a walk, a walk without, a walk while the lists compile, closed in the middle of that: how it comes back then.
3. Settings until the lists are through.

``WHY`` holds what is measured back until its turn. Beside the beats the report has every call of the compiling's own Python
and of the core's ``submit``, so that a silence can be laid beside what ran then.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

BEAT_MS = 5
PAGE_S, SCROLL_S = 0.45, 0.6
AFTER_CLOSE_S = 8.0
LIMIT_S = 300.0
WHY = "the proof"


class BesideSettings:
    """``steps`` is run by whoever has a timer: each value it yields is the seconds until it goes on."""

    def __init__(self, engine: Any) -> None:
        self._engine = engine
        self.beats: list[int] = []
        self.parts: list[tuple[str, str, int, int]] = []        # walk, what was done, began, ended
        self.closed: dict[str, int] = {}                        # when Settings was closed
        self.calls: list[tuple[str, int, int]] = []
        self.prepared: dict = {}
        self._scroll: tuple[Any, int, int] | None = None

    def report(self) -> dict:
        return {"beats": self.beats, "parts": self.parts, "closed": self.closed, "calls": self.calls,
                "prepared": self.prepared}

    def steps(self) -> Iterator[float]:
        from PySide6.QtCore import Qt, QTimer

        from rendering.quick.shaders_ahead import shaders_ahead

        self._watch_the_calls()
        ahead = shaders_ahead()
        ahead.hold_back(WHY)
        beat = QTimer(self._engine)
        beat.setTimerType(Qt.TimerType.PreciseTimer)
        beat.timeout.connect(self._beat)
        beat.start(BEAT_MS)

        yield from self._open(ahead)
        yield from self._walk("first")
        yield from self._walk("without")
        yield from self._close("without", ahead)

        yield from self._open(ahead)
        yield from self._walk("first")
        yield from self._walk("without")
        ahead.go_on(WHY)
        yield from self._walk("while it compiles")
        if not ahead.at_work or not ahead.progress.done:
            raise RuntimeError(f"nothing was compiled, or all of it, before the walk was over: {ahead.progress} "
                               f"{ahead._why_not}")
        self.prepared["at_the_close"] = ahead.progress.done
        yield from self._close("while it compiles", ahead)
        self.prepared["after_the_close"] = ahead.progress.done

        yield from self._open(ahead)
        began = time.monotonic()
        while ahead.at_work:
            if ahead._why_not or time.monotonic() - began > LIMIT_S:
                raise RuntimeError(f"nothing more is prepared: {ahead._why_not or 'it takes too long'}")
            yield 0.1
        self.prepared.update(done=ahead.progress.done, left=ahead.progress.left)
        beat.stop()

    def _beat(self) -> None:
        now = time.perf_counter_ns()
        self.beats.append(now)
        if self._scroll is not None:
            bar, began, ended = self._scroll
            there = min(1.0, (now - began) / (ended - began))
            bar.setValue(round(bar.maximum() * (1.0 - abs(1.0 - 2.0 * there))))     # down and up again

    def _open(self, ahead: Any) -> Iterator[float]:
        from core.shader_preparation.order import Order
        from engine import engine_handlers

        engine_handlers.request_settings_requested(self._engine)
        yield from self._until(lambda: self._dialog() is not None and self._dialog().isVisible()
                               and self._dialog().windowOpacity() >= 1.0, "Settings did not open")
        ahead.prepare(Order())
        yield 0.5

    def _close(self, name: str, ahead: Any) -> Iterator[float]:
        self.closed[name] = time.perf_counter_ns()
        self._dialog().close()
        ahead.rest()
        yield from self._until(lambda: self._dialog() is None, "Settings did not close")
        yield AFTER_CLOSE_S

    def _dialog(self) -> Any:
        return self._engine._active_settings_dialog

    def _until(self, there: Callable[[], bool], otherwise: str) -> Iterator[float]:
        began = time.monotonic()
        while not there():
            if time.monotonic() - began > 30.0:
                raise RuntimeError(otherwise)
            yield 0.02

    def _walk(self, walk: str) -> Iterator[float]:
        dialog = self._dialog()
        for key, button in zip(dialog._tab_keys, dialog.tab_buttons):
            began = time.perf_counter_ns()
            button.click()
            yield PAGE_S
            self.parts.append((walk, f"{key}: shown", began, time.perf_counter_ns()))
            bar = self._longest_bar(dialog)
            if bar is None:
                continue
            began = time.perf_counter_ns()
            self._scroll = (bar, began, began + int(SCROLL_S * 1e9))
            yield SCROLL_S
            self._scroll = None
            self.parts.append((walk, f"{key}: scrolled", began, time.perf_counter_ns()))

    @staticmethod
    def _longest_bar(dialog: Any) -> Any:
        from PySide6.QtWidgets import QScrollArea

        bars = [area.verticalScrollBar() for area in dialog.content_stack.currentWidget().findChildren(QScrollArea)
                if area.isVisible()]
        bars = [bar for bar in bars if bar.maximum() > 0]
        return max(bars, key=lambda bar: bar.maximum(), default=None)

    def _watch_the_calls(self) -> None:
        from core.shader_preparation import helpings, lists, shader_index
        from rendering.native import pipelines
        from rendering.quick import shaders_ahead

        def watched(name: str, real: Callable) -> Callable:
            def call(*args: Any, **named: Any) -> Any:
                began = time.perf_counter_ns()
                try:
                    return real(*args, **named)
                finally:
                    self.calls.append((name, began, time.perf_counter_ns()))
            return call

        for owner, names in ((helpings.Helpings, ("arrange", "over", "hand_over", "take_back", "stand")),
                             (lists.Store, ("begin", "change_ready", "over")), (shader_index.ShaderIndex, ("read",)),
                             (pipelines.Pipelines, ("submit",)), (pipelines.RecipeList, ("state", "drop")),
                             (shaders_ahead.ShadersAhead, ("_stepped",))):
            for name in names:
                setattr(owner, name, watched(f"{owner.__name__}.{name}", getattr(owner, name)))
