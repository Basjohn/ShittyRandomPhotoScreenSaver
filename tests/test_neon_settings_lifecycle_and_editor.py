"""Settings-handoff signal ownership and terrain-editor source contracts.

Standalone: no Qt fixture, disk settings, env mutation or display initialization.
"""
from __future__ import annotations

import ast
import gc
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
import weakref

ROOT = Path(__file__).resolve().parents[1]


def _quick_connect_function():
    """Execute the actual unmodified method body with fake Qt signals."""
    tree = ast.parse((ROOT / 'engine/display_manager.py').read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'DisplayManager')
    node = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '_connect_quick_runtime')
    method = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    scope = {'weakref': weakref, 'QuickDisplayUnit': object}
    exec(compile(method, '<real display manager signal method>', 'exec'), scope)
    return scope['_connect_quick_runtime']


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
        # Every signal the real runtime declares (DisplayManager also connects some in loops, which the source scan
        # below cannot see: 2983f64f's held-right pan), then the nested owners' signals it connects directly.
        from PySide6.QtCore import Signal
        from rendering.quick.runtime import QuickDisplayRuntime
        for name in dir(QuickDisplayRuntime):
            if not name.startswith("_") and isinstance(getattr(QuickDisplayRuntime, name, None), Signal):
                setattr(runtime, name, FakeSignal())
        tree = ast.parse((ROOT / 'engine/display_manager.py').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'DisplayManager')
        node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_connect_quick_runtime')
        # Only direct .connect signal owners, including nested scene/context models.
        for call in ast.walk(node):
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == 'connect'):
                continue
            signal = call.func.value
            if not isinstance(signal, ast.Attribute):
                continue
            owner = signal.value
            if isinstance(owner, ast.Name) and owner.id == 'runtime':
                setattr(runtime, signal.attr, FakeSignal())
            elif isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id == 'runtime':
                obj = getattr(runtime, owner.attr, None)
                if obj is None:
                    obj = SimpleNamespace()
                    setattr(runtime, owner.attr, obj)
                setattr(obj, signal.attr, FakeSignal())
        runtime.scene_readiness = 'ready'

    def reanchor_for_current_bounds(self):
        return None


def test_quick_runtime_callbacks_do_not_retain_retired_display_unit(monkeypatch):
    # The unit imports the real runtime and controllers (scene_controller needs the real registry's
    # VisualizerShellPolicy), so it is built before the registry stub below scopes only the connect call.
    from engine.layout_slot_previews import LayoutSlotPreviews

    unit = FakeUnit()
    unit.runtime.layout_slot_preview = SimpleNamespace(shownChanged=FakeSignal(), hidden=FakeSignal())
    registry = ModuleType('core.settings.visualizer_mode_registry')
    registry.get_visualizer_mode_descriptor = lambda _mode: SimpleNamespace(scene_transform_settings=())
    monkeypatch.setitem(sys.modules, registry.__name__, registry)
    events = []

    class Manager:
        _quick_visualizer_owner = None

        def __init__(self):
            self._quick_readiness_by_screen = {}
            self._quick_custom_layout_owner = SimpleNamespace(undo_last_change=lambda: None)
            self._layout_slot_previews = LayoutSlotPreviews(self)          # the real one: it must not keep the unit either

        def _quick_view_orbit_admitted(self):
            return False

        def _route_quick_media_transport(self, _display, key):
            events.append(key)

        def __getattr__(self, _name):
            # A signal the connector re-emits (``*_requested``, ``*_moved``: a new one needs no edit), else a method.
            if _name.endswith(("_requested", "_moved")):
                return SimpleNamespace(emit=lambda *_args: None)
            return lambda *_args, **_kwargs: None

    manager = Manager()
    runtime = unit.runtime
    _quick_connect_function()(manager, unit, startup_generation=0)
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
