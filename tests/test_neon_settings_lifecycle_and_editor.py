"""Settings-handoff signal ownership and terrain-editor source contracts.

Standalone: no Qt fixture, disk settings, env mutation or display initialization.
"""
from __future__ import annotations

import gc
from pathlib import Path
from types import SimpleNamespace
import weakref

ROOT = Path(__file__).resolve().parents[1]


class FakeSignal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self, *args):
        for callback in tuple(self.callbacks):
            callback(*args)


class FakeUnit:
    def __init__(self):
        self.screen_index = 3
        self.is_retired = False
        from tests._display_manager_doubles import input_controller_double, scene_controller_double
        # The real controllers' setters (no-ops), so a setter DisplayManager starts calling never breaks this unit.
        self.runtime = SimpleNamespace(scene_controller=scene_controller_double(),
                                       input_controller=input_controller_double())
        runtime = self.runtime
        # Every signal the real ones declare: one that is connected from now on needs no edit here.
        from PySide6.QtCore import Signal
        from rendering.quick.runtime import QuickDisplayRuntime
        from rendering.quick.scene_controller import QuickSceneController
        for real, stand_in in ((QuickDisplayRuntime, runtime), (QuickSceneController, runtime.scene_controller)):
            for name in dir(real):
                if not name.startswith("_") and isinstance(getattr(real, name, None), Signal):
                    setattr(stand_in, name, FakeSignal())
        runtime.context_menu_model = SimpleNamespace(visibilityChanged=FakeSignal())
        runtime.layout_slot_preview = SimpleNamespace(shownChanged=FakeSignal(), hidden=FakeSignal())
        runtime.scene_readiness = 'ready'

    def reanchor_for_current_bounds(self):
        return None


def test_quick_runtime_callbacks_do_not_retain_retired_display_unit():
    from engine.display_connections import connect_display
    from tests._display_manager_doubles import bare_display_manager

    unit, events = FakeUnit(), []
    manager = bare_display_manager(media_routes=dict(press=lambda _display, key: events.append(key)))
    runtime = unit.runtime
    connect_display(manager, unit, 0)
    runtime.home_play_pause_requested.emit()          # Home plays media; Space is the pause toggle now
    assert events == ['play']
    ref = weakref.ref(unit)
    del unit
    gc.collect()
    assert ref() is None, 'a connected Python signal callback strongly retained the display unit'
    runtime.home_play_pause_requested.emit()          # Home plays media; Space is the pause toggle now
    assert events == ['play'], 'an orphan runtime signal must be inert'


def test_the_terrain_brush_never_changes_water_ownership():
    from rendering.gl_programs.heightfield_brush import apply_brush

    # Water stays exact authored zero; no other brush reaches it from land.
    assert apply_brush(0.4, "Water", 1.0, 1.0, 1.0, 0.0) == 0.0
    assert apply_brush(0.4, "Lower", 1.0, 100.0, 1.0, 0.0) > 0.0
