"""One eased scalar for a display generation: the start-up reveal's coordinator, for whoever fades something else.

``engine.renewal_fades`` and ``engine.paused_overlay`` run on it. A fade ends with its generation: once the manager is
retired its sink is never called again."""
from __future__ import annotations

import weakref
from collections.abc import Callable
from typing import Any

from rendering.quick.startup_reveal import QuickStartupRevealCoordinator


def generation_fade(manager: Any, sink: Callable[[Any, float], object], duration_ms: int, delay_ms: int,
                    completed: Callable[[int], None]) -> QuickStartupRevealCoordinator:
    """The coordinator over ``sink(manager, value)``, not started: ``value`` goes from 0 to 1 in ``duration_ms``, eased,
    after ``delay_ms``; then ``completed(generation)`` runs."""
    manager_ref = weakref.ref(manager)

    def opacity_sink(value: float) -> int:
        live = manager_ref()
        return 0 if live is None or live._retired else int(sink(live, value) or 0)

    coordinator = QuickStartupRevealCoordinator(runtime_generation=int(manager._runtime_generation or 0),
                                                opacity_sink=opacity_sink, duration_ms=duration_ms,
                                                delay_ms=max(0, int(delay_ms)), parent=manager)
    coordinator.completed.connect(completed)
    return coordinator


__all__ = ["generation_fade"]
