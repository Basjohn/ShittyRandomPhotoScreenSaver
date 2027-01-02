"""Shared test doubles for ``DisplayManager`` and what it reads, built from the real classes.

Hand-built stubs went stale every time ``DisplayManager`` started reading one more member: ``owner.is_started``
(dfceed38) and ``scene_controller.set_visualizer_studio_rotate_glyphs`` broke five files at once, and the Expanded
Visualizer glyph neighbours (32279216) reached ``self.displays`` on a manager built with ``__new__``. These doubles
follow the real surfaces instead of a copied list:

* ``bare_display_manager``: ``DisplayManager.__new__`` (no resource or display construction; only its plain QObject
  base, which the manager parents its own children to, e.g. the PAUSED fade's coordinator since dc21cf797) carrying
  every plain default ``DisplayManager.__init__`` assigns (``None``, constants, empty containers), read from its source,
  and its real owners (``engine/``), a single name of which can be replaced; its watch over the monitors is a
  stand-in. ``visualizer`` and ``visualizer_on`` stand for an admitted Visualizer and its display.
* ``WidgetsStore``: a store of widgets in memory, for a manager whose displays show what is written to it.
* ``show_widgets`` (``shown_widgets`` at the making): the displays show these widgets and not the store's.
* ``displays_stay_behind``: a negative control's break, with which the store no longer reaches the displays.
* ``admit_double``: the same on a manager that is there already; with neither, it has no Visualizer.
* ``scene_controller_double`` / ``input_controller_double``: a no-op for every public ``set_*`` method of the real
  ``QuickSceneController`` / ``QuickInputController``; a name the real class lacks raises, so a double never
  invents a member.
* ``visualizer_owner_double``: the read surface of ``QuickDisplayVisualizerOwner`` (started, retired, controller),
  each name checked against the real class.
* ``bare_visualizer_owner``: a real ``QuickDisplayVisualizerOwner`` that nothing has configured, bound or started.
* ``display_unit_double`` / ``display_runtime_double``: the read surface of ``QuickDisplayUnit`` (live by default) and
  ``QuickDisplayRuntime`` (its scene and input controllers default to the setter doubles, and it is a Visualizer host as
  below), each name checked against the real class.
* ``visualizer_host_double``: a ``VisualizerHost`` that draws nothing, with every name of the interface and no other.
* ``quick_display_identity``: a real ``QuickDisplayIdentity`` for a hidden display (no QScreen, no window).
* ``settings_exit_lengths`` / ``settings_exit_at_once`` / ``start_exit_lift``: the Settings exit's fades at a test's own
  lengths, all at once, or its PAUSED lift alone.
* ``paused_edges`` / ``bound_pause_owner``: a stand-in manager's pause sink, and the engine's real ``PauseOwner``
  bound to a manager.
"""
from __future__ import annotations

import ast
import inspect
import textwrap
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from types import SimpleNamespace
from typing import Any

from core.settings.stored_values import freeze

_EMPTY_CALLS = {"list": list, "dict": dict, "set": set, "tuple": tuple, "frozenset": frozenset}


def _plain_default(node: ast.expr) -> tuple[bool, Any]:
    """Whether ``node`` is a plain default (constant or empty container) and, if so, a builder of its value."""
    if isinstance(node, ast.Constant):
        return True, lambda value=node.value: value
    if isinstance(node, (ast.List, ast.Set, ast.Tuple)) and not node.elts:
        kind = {ast.List: list, ast.Set: set, ast.Tuple: tuple}[type(node)]
        return True, kind
    if isinstance(node, ast.Dict) and not node.keys:
        return True, dict
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _EMPTY_CALLS
            and not node.args and not node.keywords):
        return True, _EMPTY_CALLS[node.func.id]
    return False, None


@lru_cache(maxsize=1)
def _display_manager_plain_defaults() -> tuple[tuple[str, Any], ...]:
    """``(name, builder)`` for each ``self.<name> = <plain default>`` at the top level of ``DisplayManager.__init__``."""
    from engine.display_manager import DisplayManager

    tree = ast.parse(textwrap.dedent(inspect.getsource(DisplayManager.__init__)))
    body = tree.body[0].body
    defaults: dict[str, Any] = {}
    for statement in body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target, value = statement.targets[0], statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            target, value = statement.target, statement.value
        else:
            continue
        if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                and target.value.id == "self"):
            continue
        plain, builder = _plain_default(value)
        if plain:
            defaults[target.attr] = builder
    return tuple(defaults.items())


def admit_double(manager: Any, visualizer: Any = None, display: Any = None) -> None:
    """``manager``'s Visualizer is ``visualizer`` on ``display`` from now on, with nothing built, told or ended."""
    from engine.visualizer_admission import _Admitted

    nothing = visualizer is None and display is None
    manager.visualizer_admission._admitted = None if nothing else _Admitted(visualizer, display)


class WidgetsStore:
    """The widgets' half of ``SettingsManager`` in memory: what is written is what every reader gets, frozen as the
    product's (a card that hands one on to QML would hand on nothing). ``widgets`` is the store itself, for a test to
    change."""

    def __init__(self, widgets: dict) -> None:
        self.widgets = deepcopy(widgets)
        self.save_calls = 0

    def get_widgets_map(self):
        return deepcopy(self.widgets)

    def set_widgets_map(self, widgets, *, emit_change=True) -> None:
        self.widgets = deepcopy(widgets)

    def peek_store_key(self, _key):
        return freeze(deepcopy(self.widgets))

    def save(self) -> None:
        self.save_calls += 1

    def get(self, key: str, default=None):
        current = {"widgets": self.widgets}
        for part in key.split("."):
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return freeze(deepcopy(current))

    def get_bool(self, key: str) -> bool:
        from core.settings.default_contract import require_canonical_default

        return bool(self.get(key, require_canonical_default(key)))

    def resolve_visualizer_mode_activation(self, mode: str):
        from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation

        section = self.widgets.get("spotify_visualizer")
        return resolve_visualizer_mode_activation(deepcopy(section), mode) if isinstance(section, dict) else None

    def set(self, key: str, value) -> None:
        if key == "widgets":
            self.widgets = deepcopy(value)
            return
        parts = key.split(".")
        if parts[0] == "widgets":
            parts = parts[1:]
        current = self.widgets
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = deepcopy(value)


def displays_stay_behind(manager: Any, monkeypatch: Any) -> None:
    """The break of "what is stored reaches the displays": neither an edit's drain nor a renewal takes the store."""
    monkeypatch.setattr(manager.look, "take_snapshots", lambda: None)
    monkeypatch.setattr(manager.look, "follow", lambda: None)


def show_widgets(manager: Any, widgets: Any) -> None:
    """``manager``'s displays show ``widgets``, whatever its store says."""
    manager.look.follow()
    manager.look.hold("the test's own")
    manager.look._held = widgets


def bare_display_manager(*, visualizer: Any = None, visualizer_on: Any = None, shown_widgets: Any = None, **attributes: Any):
    """A ``DisplayManager`` built with ``__new__`` plus every plain ``__init__`` default and its real owners.
    ``attributes`` override; one named like an owner is a dict that replaces single names of it, each checked."""
    from PySide6.QtCore import QObject

    from engine.context_menus import ContextMenus
    from engine.display_manager import DisplayManager
    from engine.displays_look import DisplaysLook
    from engine.displays_pause import DisplaysPause
    from engine.displays_renewal import DisplaysRenewal
    from engine.expanded_overlays import ExpandedOverlays
    from engine.expanded_view import ExpandedView
    from engine.hover_edit_glyphs import HoverEditGlyphs
    from engine.image_batch import ImageBatch
    from engine.hidden_widgets import HiddenWidgets
    from engine.layout_edit import LayoutEdit
    from engine.layout_slots import LayoutSlots
    from engine.media_routes import MediaRoutes
    from engine.paused_overlay import PausedOverlay
    from engine.renewal_fades import RenewalFades
    from engine.startup_reveal import StartupReveal
    from engine.transition_warmup import TransitionWarmup
    from engine.visualizer_admission import VisualizerAdmission
    from engine.visualizer_change import VisualizerChange
    from engine.visualizer_edit_frame import VisualizerEditFrame
    from engine.visualizer_next_steps import VisualizerNextSteps
    from engine.visualizer_view import VisualizerView
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    manager = DisplayManager.__new__(DisplayManager)
    QObject.__init__(manager)             # the manager is a QObject: what it parents to itself needs a live base
    for name, builder in _display_manager_plain_defaults():
        setattr(manager, name, builder())
    manager.settings_manager = None
    manager._quick_custom_layout_owner = QuickCustomLayoutOwner(                  # nothing is being edited
        settings_manager=None, participants_provider=lambda: (), visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None)
    owners = {"image_batch": ImageBatch, "transition_warmup": TransitionWarmup, "visualizer_view": VisualizerView,
              "visualizer_edit_frame": VisualizerEditFrame, "visualizer_change": VisualizerChange,
              "visualizer_next_steps": VisualizerNextSteps, "visualizer_admission": VisualizerAdmission,
              "hover_edit_glyphs": HoverEditGlyphs, "expanded_view": ExpandedView, "expanded_overlays": ExpandedOverlays,
              "layout_edit": LayoutEdit, "context_menus": ContextMenus, "layout_slots": LayoutSlots, "pause": DisplaysPause,
              "look": DisplaysLook, "renewal": DisplaysRenewal, "startup_reveal": StartupReveal,
              "paused_overlay": PausedOverlay, "renewal_fades": RenewalFades, "hidden_widgets": HiddenWidgets,
              "media_routes": MediaRoutes}
    for name, owner in owners.items():
        setattr(manager, name, owner(manager))
    manager.monitor_watch = SimpleNamespace(kept_identities=None, stop=lambda: None)      # the real one follows the app
    for name, value in attributes.items():
        if name in owners and isinstance(value, dict):
            owner = getattr(manager, name)
            for part, instead in value.items():
                assert hasattr(owner, part), (name, part)
                setattr(owner, part, instead)
        else:
            setattr(manager, name, value)
    if visualizer is not None or visualizer_on is not None:
        admit_double(manager, visualizer, visualizer_on)
    if shown_widgets is not None:
        show_widgets(manager, shown_widgets)
    return manager


def engine_parts() -> dict[str, Any]:
    """What the engine reaches through a stand-in manager that shows nothing: the slots' pictures go nowhere, and a pause
    changes nothing and fades nothing (so Settings' dialog is built at once)."""
    return {"layout_slots": SimpleNamespace(previews=SimpleNamespace(set_pictures=lambda _pictures: None)),
            "pause": SimpleNamespace(apply_pause_state=lambda _state, _previous: False)}


def paused_edges(on_edge):
    """A stand-in manager's ``apply_pause_state`` (the pause owner's sink): ``on_edge(paused)`` runs at each paused
    edge, as the Settings session's park did before the pause owner; its answer is the sink's. Nothing else applies."""

    def apply_pause_state(state, previous):
        if previous is None or state.paused == previous.paused:
            return False
        return on_edge(state.paused)

    return apply_pause_state


def bound_pause_owner(manager: Any):
    """The engine's ``PauseOwner`` with ``manager`` bound as its sink (as ``ScreensaverEngine._initialize_display``)."""
    from engine.pause_owner import PauseOwner

    owner = PauseOwner()
    owner.bind(manager.pause)
    return owner


def settings_exit_lengths(monkeypatch, **lengths: int) -> None:
    """The Settings exit's fades with these ``RenewalFade`` lengths, for one test."""
    from engine import renewal_fades

    monkeypatch.setattr(renewal_fades, "SETTINGS_EXIT", replace(renewal_fades.SETTINGS_EXIT, **lengths))


def settings_exit_at_once(monkeypatch) -> None:
    """The Settings exit's fade-out, hold, reveal and PAUSED lift complete at once; their lengths are proven, stepped, in
    ``tests/test_settings_exit_renewal.py`` and ``tests/test_settings_paused_overlay.py``."""

    settings_exit_lengths(monkeypatch, fade_out_ms=0, hold_ms=0, fade_in_ms=0, paused_lift_ms=0)


def start_exit_lift(manager: Any) -> None:
    """The Settings exit's PAUSED lift on its own, as its reveal starts it once the gates are open."""
    from engine import renewal_fades

    manager.renewal_fades._fade = renewal_fades.SETTINGS_EXIT
    manager.renewal_fades.start_paused_lift(delay_ms=0)


def step_fade(coordinator: Any, ms: int) -> None:
    """Set a fade to ``ms``. Running, it goes by the clock (``startup_reveal._RealTimeline``), so it stands for that moment."""
    from PySide6.QtCore import QAbstractAnimation

    timeline = coordinator._timeline
    running = timeline.state() == QAbstractAnimation.State.Running
    if running:
        timeline.pause()
    timeline.setCurrentTime(ms)
    if running and timeline.state() == QAbstractAnimation.State.Paused:
        timeline.resume()


def _setter_double(cls: type, overrides: dict[str, Any]) -> SimpleNamespace:
    setters = {name for name in dir(cls) if name.startswith("set_") and callable(getattr(cls, name, None))}
    unknown = sorted(name for name in overrides if not hasattr(cls, name))
    if unknown:
        raise AttributeError(f"{cls.__name__} has no {', '.join(unknown)}: the double would invent members")
    members = {name: (lambda *_args, **_kwargs: None) for name in setters}
    members.update(overrides)
    return SimpleNamespace(**members)


def scene_controller_double(**overrides: Any) -> SimpleNamespace:
    """A no-op for every public ``set_*`` of the real ``QuickSceneController`` and of its Visualizer's surface, and for
    the preset's name; ``overrides`` must be real members."""
    from rendering.quick.scene_controller import QuickSceneController

    return _setter_double(QuickSceneController, {"announce_visualizer_preset": lambda _name, *, reveal: None,
                                                 "visualizer_surface": visualizer_surface_double(), **overrides})


def visualizer_surface_double(**overrides: Any) -> SimpleNamespace:
    """A no-op for every public ``set_*`` of the real ``VisualizerSurface``, and nothing in it; ``overrides`` must be
    real members."""
    from rendering.quick.visualizer.surface import VisualizerSurface

    return _setter_double(VisualizerSurface, {"shell": None, "presentation": None, "render_identity": None,
                                              **overrides})


def input_controller_double(**overrides: Any) -> SimpleNamespace:
    """A no-op for every public ``set_*`` of the real ``QuickInputController``; ``overrides`` must be real members."""
    from rendering.quick.input_controller import QuickInputController

    return _setter_double(QuickInputController, overrides)


def visualizer_owner_double(controller: Any, *, started: bool = True, retired: bool = False,
                            **members: Any) -> SimpleNamespace:
    """The read surface of a live ``QuickDisplayVisualizerOwner``, awake whatever plays (Idle); every name must exist on
    the real class, or on its ``full_display``, its ``place`` or its ``mode_change``, where it goes then."""
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
    from widgets.spotify_visualizer.visualizer_full_display import VisualizerFullDisplay
    from widgets.spotify_visualizer.visualizer_mode_change import VisualizerModeChange
    from widgets.spotify_visualizer.visualizer_place import VisualizerPlace

    wide = {name: members.pop(name) for name in tuple(members) if hasattr(VisualizerFullDisplay, name)}
    placed = {name: members.pop(name) for name in tuple(members) if hasattr(VisualizerPlace, name)}
    changing = {name: members.pop(name) for name in tuple(members) if hasattr(VisualizerModeChange, name)}
    surface = {"controller": controller, "is_started": bool(started), "is_retired": bool(retired),
               "stir": lambda: None, "keep_awake": lambda _who, _on: None, "returning": False, "is_settled": True,
               "when_awake": lambda _callback: False, "full_display": SimpleNamespace(**wide),
               "place": SimpleNamespace(older_entry=None, **placed),
               "mode_change": SimpleNamespace(phase="idle", **changing), **members}
    unknown = sorted(name for name in surface if not hasattr(QuickDisplayVisualizerOwner, name))
    if unknown:
        raise AttributeError(f"QuickDisplayVisualizerOwner has no {', '.join(unknown)}")
    return SimpleNamespace(**surface)


def bare_visualizer_owner(controller: Any = None, **state: Any) -> Any:
    """A real ``QuickDisplayVisualizerOwner`` of a host that draws nothing, never configured, bound or started, with
    ``controller`` in place of its own (which makes no engine) and ``state`` (its own names) as a test needs it."""
    from tests._visualizer_presentation import neutral_card_shadow_kwargs
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    owner = QuickDisplayVisualizerOwner(visualizer_host_double(), bar_count=32, initial_mode="bubble",
                                        engine_factory=lambda _count: None,
                                        card_shadow_kwargs=neutral_card_shadow_kwargs())
    if controller is not None:
        owner._controller = controller
    unknown = sorted(name for name in state if not hasattr(owner, name))
    if unknown:
        raise AttributeError(f"QuickDisplayVisualizerOwner has no {', '.join(unknown)}")
    for name, value in state.items():
        setattr(owner, name, value)
    return owner


def visualizer_request(owner: Any, phase: str, target: str, *, kind: str = "mode", inputs: Any = None,
                       on_complete: Any = None, **state: Any) -> Any:
    """A change of ``owner``'s mode or preset as far on its way as ``phase``, without the click and the frames that
    lead there: its record, with ``state`` (the record's own names) as a test needs it."""
    from widgets.spotify_visualizer.visualizer_mode_change import _Request

    request = owner.mode_change._request = _Request(kind, target, {} if inputs is None else inputs, on_complete)
    owner.mode_change.phase = phase
    for name, value in state.items():
        setattr(request, name, value)                 # slots: an unknown name raises
    return request


def visualizer_host_double(**members: Any) -> SimpleNamespace:
    """A ``VisualizerHost`` whose surface is ready at once and draws nothing; ``members`` must be names of it."""
    from widgets.spotify_visualizer.visualizer_host import VisualizerHost

    names = {name for name in vars(VisualizerHost) if not name.startswith("_")}
    unknown = sorted(set(members) - names)
    if unknown:
        raise AttributeError(f"VisualizerHost has no {', '.join(unknown)}: the double would invent members")
    surface: dict[str, Any] = {name: (lambda *_args, **_kwargs: None) for name in names}
    surface.update(
        runtime_generation=1, screen_index=0, visualizer_screen=None, visualizer_area=(1920.0, 1080.0),
        visualizer_exact_area=(1920.0, 1080.0), visualizer_pixel_ratio=1.0, visualizer_environment=(None, None), request_visualizer_present=lambda: True,
        visualizer_history_captured=lambda: True,
        visualizer_item=SimpleNamespace(
            presentation=None, renderer_prepared=lambda _mode, _activation: True,
            renderer_preparation_progress=lambda _mode, _activation: 0,
            renderer_preparation_running=lambda _mode, _activation: False,
            renderer_units_left=lambda _mode, _activation: (0, 0),
            renderer_reveals_on_drawn_frame=lambda _mode: False))
    surface.update(members)
    return SimpleNamespace(**surface)


def _checked_surface(cls: type, surface: dict[str, Any]) -> SimpleNamespace:
    unknown = sorted(name for name in surface if not hasattr(cls, name))
    if unknown:
        raise AttributeError(f"{cls.__name__} has no {', '.join(unknown)}: the double would invent members")
    return SimpleNamespace(**surface)


def display_runtime_double(*, scene_controller: Any = None, input_controller: Any = None,
                           **members: Any) -> SimpleNamespace:
    """The read surface of a ``QuickDisplayRuntime``; every name must exist on the real class.

    The scene and input controllers default to the setter doubles, so a setter ``DisplayManager`` starts calling on
    the unit's controllers never breaks a test that did not pass its own controller.
    """
    from rendering.quick.runtime import QuickDisplayRuntime

    surface = {
        **vars(visualizer_host_double()),
        "scene_controller": scene_controller_double() if scene_controller is None else scene_controller,
        "input_controller": input_controller_double() if input_controller is None else input_controller,
        **members,
    }
    return _checked_surface(QuickDisplayRuntime, surface)


def display_unit_double(runtime: Any = None, *, retired: bool = False, **members: Any) -> SimpleNamespace:
    """The read surface of a ``QuickDisplayUnit`` (live by default); every name must exist on the real class."""
    from rendering.quick.display_unit import QuickDisplayUnit

    surface = {"runtime": display_runtime_double() if runtime is None else runtime,
               "is_retired": bool(retired), **members}
    return _checked_surface(QuickDisplayUnit, surface)


def quick_display_identity(screen_index: int, screen_key: str, geometry: tuple[int, int, int, int]):
    """A real ``QuickDisplayIdentity`` for a hidden display (no QScreen): ``screen_key`` stands for the stable
    signature (``get_screen_signature``) a live runtime would capture, ``geometry`` its virtual-desktop rectangle."""
    from rendering.quick.state import QuickDisplayIdentity

    return QuickDisplayIdentity(
        screen_index=int(screen_index), runtime_generation=None, screen_key=str(screen_key),
        name=f"hidden-{screen_index}", manufacturer="", model="", serial_number="",
        geometry=tuple(geometry), available_geometry=tuple(geometry),
        device_pixel_ratio=1.0, refresh_rate_hz=60.0,
    )


__all__ = [
    "admit_double",
    "show_widgets",
    "displays_stay_behind",
    "WidgetsStore",
    "bare_display_manager",
    "display_runtime_double",
    "display_unit_double",
    "quick_display_identity",
    "input_controller_double",
    "scene_controller_double",
    "visualizer_host_double",
    "visualizer_owner_double",
    "visualizer_request",
]
