"""Which Visualizers of this process run, as their owners say (``quick_display_visualizer_owner.py`` from its start to its
end but while it is parked, for whatever reason; the Studio while its scene plays). While one does the app compiles nothing
ahead: its frames would come late (Shader_Preparation.md, Proof). GUI thread; nothing is asked for again and again.
"""
from __future__ import annotations

from collections.abc import Callable
from weakref import WeakSet

_running: WeakSet = WeakSet()
_listeners: list[Callable[[], None]] = []


def tell(who: object, runs: bool) -> None:
    """``who`` draws a moving Visualizer from now on, or no more."""
    if runs == (who in _running):
        return
    before = bool(_running)
    _running.add(who) if runs else _running.discard(who)
    if bool(_running) != before:
        for listener in list(_listeners):
            listener()


def any_runs() -> bool:
    return bool(_running)


def on_change(listener: Callable[[], None]) -> Callable[[], None]:
    """``listener`` when the first one runs, or none any more. What is given back ends that."""
    _listeners.append(listener)
    return lambda: _listeners.remove(listener) if listener in _listeners else None
