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

    __slots__ = ("_admit_connection", "_family", "_released", "_suspended")

    def __init__(self, family: str) -> None:
        self._family = str(family)
        self._suspended = False
        self._released = False      # this edge stopped the service, so lifting it starts the service again
        self._admit_connection: tuple[Any, Callable[[], None]] | None = None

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
        cadence until the next edge: the service is stopped at the first ``changed`` signal after which ``settled()``
        says the model shows a loaded state (content, empty or error; never its initial loading state, nor a
        refreshing flag alone). A failed fetch settles at the family's error state. A lift, a repeated suspension or
        a retirement before that cancels the stop. Returns whether the stop is awaited."""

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
            service.stop()
            self._released = True

        changed.connect(_on_change)
        self._admit_connection = (changed, _on_change)
        if settled():                       # already showing a loaded state (cache replayed synchronously)
            _on_change()
        return True

    def _drop_admission_wait(self) -> None:
        connection, self._admit_connection = self._admit_connection, None
        if connection is not None:
            try:
                connection[0].disconnect(connection[1])
            except (RuntimeError, TypeError):
                pass


__all__ = ["ProviderWorkSuspension"]
