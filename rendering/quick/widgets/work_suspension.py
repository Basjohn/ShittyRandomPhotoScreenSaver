"""A provider-backed family's half of the widget work suspension edge (Current_Plan step 13.4; design
``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 2-3).

The ordinary widget host runs each family's cover handler when its display's widget work is suspended (the Expanded
Visualizer covers the display, or the saver is paused) and again when it lifts. A family whose content comes from a
provider runtime binds ``ProviderWorkSuspension.apply`` through its model:

* suspended: the model's runtime service stops (``service.stop()``), its reusable dormancy edge. A shared provider
  (Feeds and NEWS, Gmail, Friend Pulse, Games You Follow, System Stats) keeps its cadence while another display's
  consumer is still active, and goes dormant with its last one; a per-display provider (Weather, Reddit, Abandonment
  Issues, Achievement Pulse) stops its own cadence and fences any result still in flight.
* lifted: the service starts again (``service.start()``): the accepted content is delivered at once and the provider's
  own activation rule refreshes once when a refresh fell due while suspended (an endpoint's due time, a stale cache),
  never a replay of every missed cadence.

Nothing is retired and no lease is released (operator, 7 Nov: the widgets underneath stay). Live Settings edits keep
applying: appearance reprojects the accepted content locally. A family admitted while suspended starts its provider
(it renders) and ``admitted`` stops it again once the model shows a loaded state (content, empty or error; never a
loading or refreshing one), so its cadence does not run until the display's next edge (step 13.5). Qt-free.
"""
from __future__ import annotations

from typing import Any, Callable

from core.logging.logger import get_logger

logger = get_logger(__name__)


class ProviderWorkSuspension:
    """One model's suspension state; the edge stops and restarts its runtime service."""

    __slots__ = ("_admit_check", "_admit_connection", "_family", "_released", "_stop_handle", "_suspended")

    def __init__(self, family: str) -> None:
        self._family = str(family)
        self._suspended = False
        self._released = False      # this edge stopped the service, so lifting it starts the service again
        self._admit_connection: tuple[Any, Callable[[], None]] | None = None
        self._admit_check: Callable[[], None] | None = None
        self._stop_handle: Any = None

    @property
    def suspended(self) -> bool:
        return self._suspended

    def apply(self, suspended: bool, service: Any, *, active: bool) -> bool:
        """Apply one edge to ``service`` (the model's runtime service, None when it has none) of a model that is
        ``active`` (activated and not retired). Returns whether the suspension state changed."""

        suspended = bool(suspended)
        if suspended == self._suspended:
            return False
        self._drop_admission_wait()
        self._cancel_stop()
        self._suspended = suspended
        if suspended:
            if active and service is not None:
                service.stop()
                self._released = True
            return True
        released, self._released = self._released, False
        if released and active and service is not None:
            if not bool(service.start()):
                logger.warning("[WIDGET_WORK] %s provider did not restart at resume", self._family)
        return True

    def admitted(
        self, service: Any, changed: Any, *, active: Callable[[], bool], settled: Callable[[], bool]
    ) -> bool:
        """The model just started ``service`` as its admission. On a suspended display (a live edit during a Settings
        session included) the family still renders its real content, but its provider has no business keeping its
        cadence until the next edge: once ``settled()`` says the model shows a loaded state (content, empty or error;
        never its initial loading state, nor a refreshing flag alone), the service is stopped. The stop is never
        synchronous: it is queued past the delivery that settled the model, so the delivery's own follow-ups (a fade
        request, an artwork schedule) run first. It is evaluated at every ``changed`` signal and at ``check()`` (for a
        settling event that emits no change). A lift, a repeated suspension or a retirement cancels it. Returns
        whether the stop is awaited."""

        self._drop_admission_wait()
        if not self._suspended or service is None or changed is None:
            return False

        def _on_change() -> None:
            if not self._suspended or self._released or not active():
                self._drop_admission_wait()
                return
            if not settled():
                return
            self._drop_admission_wait()

            def _stop() -> None:
                self._stop_handle = None
                if self._suspended and not self._released and active():
                    service.stop()
                    self._released = True

            self._stop_handle = _defer_call(_stop)

        changed.connect(_on_change)
        self._admit_connection = (changed, _on_change)
        self._admit_check = _on_change
        _on_change()                        # already showing a loaded state (cache replayed synchronously)
        return True

    def check(self) -> None:
        """Re-evaluate a pending admission stop at a settling event that emits no change signal."""
        check = self._admit_check
        if check is not None and self._admit_connection is not None:
            check()

    def retire(self) -> None:
        """The model retires: no admission wait and no queued stop survives it."""
        self._drop_admission_wait()
        self._cancel_stop()

    def _cancel_stop(self) -> None:
        handle, self._stop_handle = self._stop_handle, None
        if handle is not None:
            try:
                handle.cancel()
            except Exception:
                pass

    def _drop_admission_wait(self) -> None:
        connection, self._admit_connection = self._admit_connection, None
        self._admit_check = None
        if connection is not None:
            try:
                connection[0].disconnect(connection[1])
            except (RuntimeError, TypeError):
                pass


def _defer_call(callback: Callable[[], None]) -> Any:
    """Queue ``callback`` past the current signal emission (an event-loop hop, no cadence); a test replaces this."""
    from core.threading.manager import ThreadManager

    return ThreadManager.single_shot(0, callback)


__all__ = ["ProviderWorkSuspension"]
