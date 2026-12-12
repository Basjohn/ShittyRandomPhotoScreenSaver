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
(it renders) and ``admitted`` stops it again at the model's first state change after that start, its first accepted
content, so its cadence does not run until the display's next edge (step 13.5). Qt-free.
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

    def admitted(self, service: Any, state_changed: Any, *, active: Callable[[], bool]) -> bool:
        """The model just started ``service`` as its admission. On a suspended display the provider has no business
        keeping its cadence until the next edge, but the family renders: the service is stopped at the model's first
        state change after this call (``state_changed``, the model's change signal; ``active`` says whether the model
        is still active then). Returns whether the stop is awaited."""

        self._drop_admission_wait()
        if not self._suspended or service is None or state_changed is None:
            return False

        def _first_content() -> None:
            self._drop_admission_wait()
            if self._suspended and not self._released and active():
                service.stop()
                self._released = True

        state_changed.connect(_first_content)
        self._admit_connection = (state_changed, _first_content)
        return True

    def _drop_admission_wait(self) -> None:
        connection, self._admit_connection = self._admit_connection, None
        if connection is not None:
            try:
                connection[0].disconnect(connection[1])
            except (RuntimeError, TypeError):
                pass


__all__ = ["ProviderWorkSuspension"]
