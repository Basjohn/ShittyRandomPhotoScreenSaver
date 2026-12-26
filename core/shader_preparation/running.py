"""What of this process runs that nothing may be compiled ahead beside, as its owners say. GUI thread; nothing is asked for
again and again.

- *A Visualizer*: its frames would come late (Shader_Preparation.md, Proof). ``quick_display_visualizer_owner.py`` says it
  from its start to its end but while it is parked, for whatever reason; the Studio while its scene plays.
- *A theme's preview* (``ui/studio/appearance/preview_link.py``), a process that draws under this program's name: whoever
  compiled beside it would do so in a store nobody reads (Shader_Preparation.md, "Two of one name").
"""
from __future__ import annotations

from collections.abc import Callable
from weakref import WeakSet

A_VISUALIZER = "a Visualizer runs"
A_THEME_PREVIEW = "a theme's preview runs"

_running: dict[str, WeakSet] = {A_VISUALIZER: WeakSet(), A_THEME_PREVIEW: WeakSet()}
_listeners: list[Callable[[str, bool], None]] = []


def tell(who: object, runs: bool, what: str = A_VISUALIZER) -> None:
    """``who`` is one that runs from now on, or no more."""
    those = _running[what]
    if runs == (who in those):
        return
    before = bool(those)
    those.add(who) if runs else those.discard(who)
    if bool(those) != before:
        for listener in list(_listeners):
            listener(what, runs)


def any_runs(what: str = A_VISUALIZER) -> bool:
    return bool(_running[what])


def all_that_run() -> set[str]:
    return {what for what, those in _running.items() if those}


def on_change(listener: Callable[[str, bool], None]) -> Callable[[], None]:
    """``listener(what, whether one runs)`` when the first of a kind runs, or none any more. What is given back ends that."""
    _listeners.append(listener)
    return lambda: _listeners.remove(listener) if listener in _listeners else None
