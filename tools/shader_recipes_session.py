"""One saver run that plays what ``tools/shader_recipes.py`` wants noted (``tools/d1_run.py --shader-session PLAN``): the
part inside the saver process.

The plan is one Visualizer mode's presets at chosen 3D Qualities, or transitions. The run starts with the first preset on
screen; every next one is chosen as the context menu's Select Preset does, and a transition is the next image. Each plays
until no pipeline of it is being compiled, and then for the plan's ``play_s``. The app notes what it asks the driver for by
itself (``rendering/quick/shader_notes.py``); the session notes nothing.

With ``ahead`` in the plan (``tools/shader_preparation_proof.py``) the last thing plays on for ``quiet_s`` seconds, and then
as long as it takes the app to compile the lists in its folder itself, as it does while Settings is open. The report says
when both were, on the frame trace's clock. ``second``: a command that runs once before all that, beside this saver.
"""
from __future__ import annotations

import atexit
import json
import time
from pathlib import Path
from typing import Any

REPORT_NAME = "shader_session.json"
TICK_S = 0.1
#: Between two of a scene's compiles nothing may be in the making for a moment.
QUIET_S = 0.5
CELL_LIMIT_S = 300.0


class ShaderSession:
    """``plan``: ``cells`` (``settings``; ``preset``, 0-based, or ``transition``, its setting's name), ``play_s`` and
    ``begin_until_s``, after which no further cell begins."""

    def __init__(self, plan: dict, *, out: Path, driver) -> None:
        self.cells = list(plan["cells"])
        self.play_s = float(plan["play_s"])
        self.begin_until_s = float(plan["begin_until_s"])
        self.out, self.driver = Path(out), driver
        self.ahead = plan.get("ahead")
        self.windows: dict[str, tuple[int, int]] = {}
        self.prepared: dict = {}
        self.steps: list[tuple[int, int]] = []              # when so many were done
        self.done: list[dict] = []
        self.failure: str | None = None
        self.index = -1
        self.began = time.monotonic()
        self._cell_began = self._quiet_since = 0.0
        self._ran = False
        self._engine: Any = None
        self._timer: Any = None
        self._over = False

    def install(self) -> None:
        # What the app's own list says is not repeated in the user's, which is what this run is for.
        from core.shader_preparation import lists

        lists.SHIPPED_PATH = self.out / "no list ships in this run.json"
        self.driver.reveal_hooks.append(self._on_reveal)
        atexit.register(self._write)

    def _on_reveal(self, engine) -> None:
        if self._engine is None:
            self._engine = engine
            self._after(TICK_S, self._next)

    def _after(self, seconds: float, action) -> None:
        from PySide6.QtCore import QTimer

        if self._timer is None:
            self._timer = QTimer(self._engine)
            self._timer.setSingleShot(True)
        else:
            self._timer.timeout.disconnect()
        self._timer.timeout.connect(lambda: self._guarded(action))
        self._timer.start(int(seconds * 1000))

    def _guarded(self, action) -> None:
        try:
            action()
        except Exception:
            import traceback

            self.failure = f"cell {self.index}: {traceback.format_exc()}"
            self._end()

    # -- one cell ------------------------------------------------------------------------------------------------------

    def _next(self) -> None:
        self.index += 1
        if self.index >= len(self.cells) or time.monotonic() - self.began > self.begin_until_s:
            self._end() if self.ahead is None else self._run_the_second()
            return
        self._cell_began = self._quiet_since = time.monotonic()
        self._ran = False
        cell = self.cells[self.index]
        for key, value in cell["settings"].items():
            self._engine.settings_manager.set(key, value)
        if cell.get("transition"):
            self._start_transition(cell["transition"])
        elif self.index:                                      # the first is what the saver began with
            self._choose(int(cell["preset"]))
        self._after(TICK_S, self._watch)

    def _choose(self, preset: int) -> None:
        if not self._engine.display_manager._request_quick_visualizer_preset_change(index=preset):
            raise RuntimeError(f"the app refused preset {preset}")

    def _start_transition(self, name: str) -> None:
        settings = self._engine.settings_manager
        stored = settings.get("transitions")
        settings.set("transitions", {**stored, "type": name, "random_always": False, "activation": {
            **stored["activation"], name: True}, "durations": {**stored["durations"], name: int(self.play_s * 1000)}})
        if not self._engine._show_next_image(origin="shader_recipes"):
            raise RuntimeError(f"the app refused the next image for {name}")

    def _watch(self) -> None:
        now = time.monotonic()
        if now - self._cell_began > CELL_LIMIT_S:
            raise TimeoutError(f"it still compiles after {CELL_LIMIT_S:g} s")
        busy = self._still_to_come(self.cells[self.index])
        if busy:
            self._quiet_since = now
        quiet = QUIET_S if self.cells[self.index].get("transition") else QUIET_S + self.play_s
        if now - self._quiet_since < quiet:
            self._after(TICK_S, self._watch)
            return
        self.done.append({**self.cells[self.index], "seconds": round(now - self._cell_began, 1)})
        self._next()

    def _still_to_come(self, cell: dict) -> bool:
        from rendering.quick import bootstrap

        compiles = bool(bootstrap.native_core().pipelines.in_flight())
        manager = self._engine.display_manager
        if cell.get("transition"):
            running = manager.has_running_transition()
            self._ran = self._ran or running                  # it may come and go while something still compiles
            return compiles or running or not self._ran
        if compiles:
            return True
        owner = manager._quick_visualizer_owner
        return owner is None or owner._mode_transition_phase != "idle"

    # -- the app compiles ahead ---------------------------------------------------------------------------------------

    def _run_the_second(self) -> None:
        import subprocess

        command = self.ahead.get("second")
        second = None
        if command:
            with open(self.out / "second.txt", "w", encoding="utf-8") as said:
                second = subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdout=said,
                                          stderr=subprocess.STDOUT)

        def wait() -> None:
            if second is not None and second.poll() is None:
                self._after(TICK_S, wait)
                return
            began = time.perf_counter_ns()
            self._after(float(self.ahead["quiet_s"]), lambda: self._prepare(began))

        wait()

    def _prepare(self, quiet_began: int) -> None:
        from core.shader_preparation.order import Order
        from rendering.quick.shaders_ahead import shaders_ahead

        ahead, began = shaders_ahead(), time.perf_counter_ns()
        self.windows["quiet"] = (quiet_began, began)
        ahead.changed.connect(lambda: self.steps.append((time.perf_counter_ns(), ahead.progress.done)))
        ahead.prepare(Order())

        def wait() -> None:
            now = time.perf_counter_ns()
            if ahead.at_work or not ahead.progress.done:
                if ahead._why_not or now - began > CELL_LIMIT_S * 1e9:
                    raise RuntimeError(f"nothing more is prepared: {ahead._why_not or 'it takes too long'}")
                self._after(TICK_S, wait)
                return
            self.windows["compiles"] = (began, now)
            self.prepared = {"done": ahead.progress.done, "left": ahead.progress.left}
            self._end()

        self._after(TICK_S, wait)

    # -- its end -------------------------------------------------------------------------------------------------------

    def _end(self) -> None:
        from tools.d1_run import EXIT_AFTER_REASON

        if self._over:
            return
        self._over = True
        self._write()
        self._engine.stop(reason=EXIT_AFTER_REASON)

    def _write(self) -> None:
        (self.out / REPORT_NAME).write_text(json.dumps(
            {"done": self.done, "failure": self.failure, "seconds": round(time.monotonic() - self.began, 1),
             "windows": self.windows, "prepared": self.prepared, "steps": self.steps}, indent=1),
            encoding="utf-8")


def install(plan_path: str | Path, *, out: Path, driver) -> ShaderSession:
    session = ShaderSession(json.loads(Path(plan_path).read_text(encoding="utf-8")), out=out, driver=driver)
    session.install()
    return session
