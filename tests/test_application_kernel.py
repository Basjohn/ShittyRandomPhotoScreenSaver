"""The application kernel by itself: no engine, no display (``Docs/Architecture/Application_Kernel.md``)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]

# What only a screensaver needs: displays, pictures, their sources, transitions, and the picture workers.
PICTURE_HALF = (
    "engine.screensaver_engine", "engine.engine_lifecycle", "engine.display_manager", "engine.image", "sources",
    "core.sources", "core.process.workers", "rendering.quick", "rendering.transition", "transitions", "utils.image",
    "widgets.spotify_visualizer", "PySide6.QtQuick",
)
# What must not be there once a kernel runs. Narrower: the settings manager and the stored theme read their own
# definitions in ``sources.rss.pools``, ``rendering.transition_registry`` and ``rendering.quick.widgets``.
SCREENSAVER = (
    "engine.screensaver_engine", "engine.engine_lifecycle", "engine.display_manager", "engine.image",
    "core.process.workers", "rendering.quick.display",
    "rendering.quick.scene_controller", "rendering.quick.window", "rendering.quick.transitions", "utils.image",
    "widgets.spotify_visualizer",
)

_WHAT_IS_LOADED = """
import sys
half = {half!r}
def loaded():
    return sorted(name for name in sys.modules if name.startswith(half))
"""


def _printed_by(code: str, *args: str, half: tuple[str, ...] = PICTURE_HALF) -> str:
    """Runs ``code`` in a fresh process, with ``loaded()`` for what is there of ``half``; what it prints."""
    run = subprocess.run([sys.executable, "-c", _WHAT_IS_LOADED.format(half=half) + code, *args], cwd=ROOT,
                         capture_output=True, text=True, timeout=120,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def test_importing_the_kernel_loads_no_display_picture_source_or_transition():
    assert _printed_by("import engine.application_kernel; print(loaded())") == "[]"


def test_the_engine_does_load_them():
    """What the check above looks for exists under these names."""
    loaded = _printed_by("import engine.screensaver_engine; print(loaded())")
    for name in ("engine.display_manager", "engine.image_queue", "sources", "core.process.workers", "rendering.quick",
                 "rendering.quick.display_unit", "rendering.quick.scene_controller", "rendering.quick.window",
                 "rendering.quick.transitions", "rendering.transition_registry", "utils.image_cache"):
        assert f"'{name}'" in loaded


# A run as the music player will make one: a kernel, a service of its own, an event loop. No engine, no display.
_ALONE = """
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv[:1])
from core import display_power
from core.settings import SettingsManager
from engine.application_kernel import ApplicationKernel

# The machine's own displays stay out of it.
display_power.create_display_power_backend = lambda *_a, **_k: display_power.InertDisplayPowerBackend("a test")
kernel = ApplicationKernel(SettingsManager(organization="Test", application="Alone", storage_base_dir=Path(sys.argv[1])))
kernel.start()

heard, told = [], []
kernel.event_system.subscribe("settings.changed", lambda event: heard.append(event.data["key"]))
kernel.settings_manager.set("input.interaction_mode", True)
assert heard == ["input.interaction_mode"], heard

class Player:
    def retire(self, *, failed):
        told.append("retired")

    def apply_pause_state(self, state, previous):
        told.append((state.paused, state.display_power_on))
        return False

services = kernel.application_services
services.register("player", Player)
services.admit_generation("window")
services.register("media", Player)
from core.application_services import APPLICATION_GENERATION
assert services.lease("media", generation=APPLICATION_GENERATION) is not None      # the app itself is a generation
services.retire("media")
del told[:]
player = services.lease("player", generation="window").service
kernel.pause_owner.bind(player)
kernel.pause_owner.set_reason("user", True)
kernel.pause_owner.set_reason("user", False)
kernel.display_power.deliver(False)
app.processEvents()
kernel.apply_display_power(True, kernel.display_power.generation - 1)      # an edge a newer one has overtaken
assert told == [(False, True), (True, True), (False, True), (False, False)], told
del told[:]
"""


@pytest.mark.parametrize("leave", [
    "end(reason='test')",
    "run(app, stop=app.quit, loop_left=lambda: None, exit_after_seconds=0.05)",
])
def test_a_kernel_lives_and_ends_with_no_engine_and_no_display(tmp_path, leave):
    """Settings are events, a pause and the dark reach what shows, the service is retired once before the threads it may
    still ask, and no part of a screensaver is loaded for it."""
    ended = f"""
import core.audio.app_sounds
core.audio.app_sounds.end = lambda: told.append("sounds")
threads = kernel.thread_manager.shutdown
kernel.thread_manager.shutdown = lambda *a, **k: (told.append("threads"), threads(*a, **k))[1]
kernel.{leave}
kernel.{leave}
assert told == ["retired", "sounds", "threads"], told       # end() works once; the threads close the sounds' engines
assert kernel.display_power.is_retired and kernel.running_apps is None and services.is_retired
kernel.settings_manager.set("input.interaction_mode", False)
assert len(heard) == 2, heard
print(loaded())
"""
    assert _printed_by(_ALONE + ended, str(tmp_path), half=SCREENSAVER) == "[]"


def test_a_runs_telemetry_joins_the_workers_to_what_the_shown_side_holds(monkeypatch):
    from core.performance import usage_sampler
    from engine.application_kernel import ApplicationKernel

    asked = []
    monkeypatch.setattr(usage_sampler, "UsageTelemetryService", lambda _threads, *, resource_snapshot_provider, **_kwargs:
                        asked.append(resource_snapshot_provider) or SimpleNamespace(start=lambda: True))
    kernel = ApplicationKernel()
    kernel.thread_manager = object()
    kernel.process_supervisor = SimpleNamespace(get_image_worker_usage_snapshot=lambda: {"image": 1},
                                                get_visualizer_worker_usage_snapshot=lambda: {"visualizer": 2})
    kernel.start_usage_telemetry(lambda: {"displays": 3})
    assert asked[0]() == {"displays": 3, "image": 1, "visualizer": 2}
