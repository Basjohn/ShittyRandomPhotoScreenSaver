"""The gentle partial rebuild, as both of its users run it: the Settings exit and a layout load.

The widgets and the Visualizer of the kept display generation are retired and admitted again from the store
(``engine.settings_live_apply.apply_live_appearance`` with ``renew``, ``DisplayManager.renew_live_presentation``) behind
the closed reveal gates (``engine.renewal_fades``); the windows, the wallpaper and the data services stay. Around that one
call the garbage collector takes three steps, in this order:

1. the frozen heap goes back to the collector, so what is retired can be collected;
2. one collection, once everything old is retired and before the Visualizer runs again;
3. the freeze, once the new layer's reveal has ended (``freeze_after_the_reveal``).

What a renewal is for (the classifier's plan), who may ask for it and what happens when it is refused is the caller's."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from core.logging.logger import get_logger
from core.threading.manager import ThreadManager
from engine import settings_live_apply
from engine.renewal_fades import RenewalFade

logger = get_logger(__name__)


@dataclass(frozen=True)
class Renewal:
    """How one renewal went. ``refused``: why it did not apply (the caller takes the full rebuild, which replaces whatever
    was renewed already), None when it did."""

    refused: str | None
    thawed: bool
    collect_ms: float | None
    unparked: bool              # ``unpark`` was called
    resumed: bool               # and what it answered


def renew_presentation(engine: Any, manager: Any, plan: settings_live_apply.LiveApplyPlan, fade: RenewalFade,
                       unpark: Callable[[], bool] | None = None) -> Renewal:
    """Renew ``manager``'s generation from the store and start its reveal. ``unpark`` runs once the renewed Visualizer may
    run (the Settings session's own park ends there); None where nothing parked it."""

    thawed = thaw_before_the_renewal(engine)
    collect_ms: float | None = None
    unparked = resumed = False

    def resume() -> None:
        nonlocal collect_ms, unparked, resumed
        collect_ms = collect_retired(engine)
        if unpark is not None:
            unparked = True
            resumed = bool(unpark())

    refused = settings_live_apply.apply_live_appearance(manager, plan, resume, renew=fade)
    return Renewal(refused, thawed, collect_ms, unparked, resumed)


def thaw_before_the_renewal(engine: Any) -> bool:
    """A renewal retires the revealed generation's widgets and Visualizer, so the frozen heap goes back to the collector
    first (``thaw_for_runtime_retirement``): their cycles are then collected after the retirements, and the later freeze
    takes in the renewed ones (a freeze is a no-op while the generation is still frozen, which would leave every renewed
    owner in each later gen2 scan). True when it thawed."""

    thaw = getattr(getattr(engine, "_gc_policy", None), "thaw_for_runtime_retirement", None)
    if not callable(thaw):
        return False
    try:
        return bool(thaw())
    except Exception:
        logger.debug("[RENEWAL] Thaw failed", exc_info=True)
        return False


def collect_retired(engine: Any) -> float | None:
    """The one garbage collection of a kept generation (milliseconds; None when there is no policy or it failed): what the
    renewal retired, and a closed Settings dialog."""

    collect = getattr(getattr(engine, "_gc_policy", None), "collect_renewed_generation", None)
    if not callable(collect):
        return None
    started = time.perf_counter()
    try:
        collect()
    except Exception:
        logger.debug("[RENEWAL] Collection failed", exc_info=True)
        return None
    return (time.perf_counter() - started) * 1000


def freeze_after_the_reveal(engine: Any, manager: Any) -> None:
    """Freeze the generation again once the renewed layer's reveal ends (``RenewalFades.call_after_reveal``), as a fresh
    start freezes at its reveal's completion (``_on_startup_reveal_completed``), so the renewed owners' warm-up is in the
    frozen set and no freeze lands inside the fade. Fenced to this generation (a replacement freezes at its own reveal).
    An engine that is not RUNNING then does not freeze; it is recorded like the open-session skip, so the next renewal
    retries it. With no reveal pending, one GUI turn later."""

    freeze_revealed = getattr(engine, "_freeze_revealed_generation", None)
    if not callable(freeze_revealed):
        return
    generation = getattr(engine, "_runtime_generation", None)

    def freeze() -> None:
        if (getattr(engine, "display_manager", None) is not manager
                or getattr(engine, "_runtime_generation", None) != generation):
            return
        state = getattr(getattr(engine, "_get_state", lambda: None)(), "name", "")
        if state != "RUNNING":
            engine._reveal_freeze_skipped_for_session = True
            logger.info("[RENEWAL] Freeze after the reveal deferred: the engine is %s", state or "unknown")
            return
        try:
            freeze_revealed()
        except Exception:
            logger.debug("[RENEWAL] Freeze after the reveal failed", exc_info=True)

    freeze._srpss_runtime_generation = generation          # cancelled with the generation's scheduled callbacks
    fades = getattr(manager, "renewal_fades", None)
    if fades is not None and fades.call_after_reveal(freeze):
        return
    ThreadManager.single_shot(0, freeze)


__all__ = ["Renewal", "collect_retired", "freeze_after_the_reveal", "renew_presentation", "thaw_before_the_renewal"]
