"""A layout load keeps the windows: the widgets and the Visualizer are renewed from the store, nothing else goes.

``LayoutSlots.load`` (a digit key, the menu), an Edit Save that brings a widget back or moves one past what
Edit can hand over live, and Edit's Reset have written the store; ``engine_handlers`` admits the request and asks here
first. What the write changed is judged by the Settings exit's own classifier. Then:

* it changed nothing (the slot is the layout on screen): nothing fades and nothing is built again;
* the classifier names an owner for every change: the old layer fades out, is renewed behind the closed gates and fades in
  (``engine.presentation_renewal``, ``renewal_fades.LAYOUT_LOAD``). The windows, the wallpaper, a running transition, the
  image sources and the data services stay;
* it does not, or the renewal fails: the caller's full rebuild, with the reason in the log.

The request stays pending while the old layer fades: a further load then only writes the store, and what is judged at the
end of the fade is the newest."""
from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from core.logging.logger import get_logger
from core.settings.session_changes import ABSENT, same_ignoring_inert_leaves
from core.settings.stored_values import changed_keys
from engine import engine_handlers, settings_session
from engine.displays_look import WAITING_LOAD
from engine.presentation_renewal import freeze_after_the_reveal, renew_presentation
from engine.renewal_fades import LAYOUT_LOAD
from engine.settings_live_apply import DIALOG_READ, GEOMETRY, LAYOUT_SLOTS_READ, LiveApplyPlan, classify_changes

logger = get_logger(__name__)

#: The requests a renewal can answer. Every other one replaces a generation that is itself at fault.
RENEWED_KINDS = frozenset({"slot_load", "save_continue", "reset_authored"})
#: Groups nothing on screen reads: a load that changed only these has nothing to show.
_NOT_SHOWN = frozenset({DIALOG_READ, LAYOUT_SLOTS_READ})


def plan_layout_load(manager: Any) -> tuple[LiveApplyPlan | None, str]:
    """``(plan, "")``, or no plan and why the load takes the full rebuild ("": the displays show this layout already).

    What changed is what the requests' own writes changed: ``manager.look.held_widgets`` is the stored ``widgets`` root
    before the first of them, and a section no write touched is the same object in both roots (the store shares what a write
    keeps), so nothing is copied and only a section that was written is looked into."""

    shown, stored = manager.look.held_widgets, manager.settings_manager.peek_store_key("widgets")
    if not isinstance(shown, Mapping) or not isinstance(stored, Mapping):
        return None, "nothing says what the displays showed before it"
    changes = {}
    for name in {*changed_keys(stored, shown), *changed_keys(shown, stored)}:
        key, before, now = f"widgets.{name}", shown.get(name, ABSENT), stored.get(name, ABSENT)
        if not same_ignoring_inert_leaves(key, now, before):
            changes[key] = (before, now)
    if not changes:
        return None, ""
    plan, refusal = classify_changes(changes)
    if plan is None:
        return None, refusal
    if plan.groups <= _NOT_SHOWN:
        return None, ""
    return replace(plan, groups=plan.groups | {GEOMETRY}), ""       # a layout is places: that stage always runs


def show_stored_layout(engine: Any, manager: Any, kind: str, *, faded: bool, again: Callable[[], None]) -> bool:
    """Bring the stored layout onto the kept windows. True: it is there, or its old layer is fading out and ``again`` runs at
    the end of that (then with ``faded``). False: the caller takes the full rebuild."""

    fades = manager.renewal_fades
    manager.settings_manager.ensure_widget_monitor_bindings()          # as a fresh start does before it reads the store
    plan, refusal = plan_layout_load(manager)
    if plan is None and refusal:
        logger.warning("[LAYOUT_LOAD] %s takes the full rebuild: %s", kind, refusal)
        return False
    if plan is None:
        logger.info("[LAYOUT_LOAD] %s: this layout is on screen already%s", kind, " (it returns)" if faded else "")
        if faded:                       # loaded there and back while it faded: the old layer returns as it went
            fades.close_gates(LAYOUT_LOAD)
            fades.start_reveal()
        return True
    if not faded and fades.start_fade_out(LAYOUT_LOAD, again):
        return True

    started = time.perf_counter()
    renewal = renew_presentation(engine, manager, plan, LAYOUT_LOAD)
    if renewal.refused is not None:
        logger.warning("[LAYOUT_LOAD] %s takes the full rebuild: %s keys=%s", kind, renewal.refused, _some(plan))
        return False
    logger.info("[LAYOUT_LOAD] %s renewed in place ms=%.0f collect_ms=%s keys=%s", kind,
                (time.perf_counter() - started) * 1000.0,
                "n/a" if renewal.collect_ms is None else f"{renewal.collect_ms:.0f}", _some(plan))
    if renewal.thawed or getattr(engine, "_reveal_freeze_skipped_for_session", False):
        freeze_after_the_reveal(engine, manager)
    return True


def _some(plan: LiveApplyPlan) -> list[str]:
    return list(plan.keys)[:12]


def after_the_load(engine: Any, manager: Any) -> None:
    """The displays show the store again and the request is no longer pending (a pending one keeps what comes). What waited
    for that: the slot's picture (once the layer is fully in), a source change and a Settings request during the fade."""

    manager.look.release(WAITING_LOAD)
    revealed = manager.layout_slots.previews.revealed
    if not manager.renewal_fades.call_after_reveal(revealed):
        revealed()
    if getattr(engine, "_sources_changed_during_settings", False):
        engine._sources_changed_during_settings = False
        engine_handlers.on_sources_changed(engine)
    settings_session.replay_deferred_settings_request(engine)


__all__ = ["RENEWED_KINDS", "after_the_load", "plan_layout_load", "show_stored_layout"]
