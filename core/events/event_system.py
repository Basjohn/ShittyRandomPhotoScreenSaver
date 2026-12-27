"""What one part of a run tells another without knowing it: a changed setting, a card's Jedi press."""
from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from typing import Any

from core.logging.logger import get_logger

logger = get_logger('EventSystem')


@dataclass(frozen=True, slots=True)
class Event:
    event_type: str
    data: Any = None


class EventSystem:
    """Subscribers are called in the order they came, on the publisher's thread and outside the lock; one that raises is
    logged and the next is called."""

    #: A subscriber that publishes may start a circle: so many publishes stand inside each other on a thread, no more.
    MAX_PUBLISH_DEPTH = 10

    def __init__(self) -> None:
        self._subscriptions: dict[str, dict[int, Callable[[Event], None]]] = defaultdict(dict)
        self._ids = count(1)
        self._lock = threading.Lock()
        self._depth = threading.local()

    def subscribe(self, event_type: str, callback: Callable[[Event], None]) -> int:
        with self._lock:
            subscription = next(self._ids)
            self._subscriptions[event_type][subscription] = callback
        return subscription

    def unsubscribe(self, subscription: int) -> None:
        with self._lock:
            for callbacks in self._subscriptions.values():
                callbacks.pop(subscription, None)

    def publish(self, event_type: str, data: Any = None) -> None:
        depth = getattr(self._depth, "value", 0)
        if depth >= self.MAX_PUBLISH_DEPTH:
            logger.warning("Event publish recursion limit (%d) reached for %s, dropping it", depth, event_type)
            return
        with self._lock:
            subscriptions = tuple(self._subscriptions.get(event_type, {}).items())
        event = Event(event_type, data)
        self._depth.value = depth + 1
        try:
            for subscription, callback in subscriptions:
                if subscription not in self._subscriptions.get(event_type, ()):
                    continue                                    # it went while its siblings were called
                try:
                    callback(event)
                except Exception:
                    logger.exception("Error in event handler for %s", event_type)
        finally:
            self._depth.value = depth

    def clear(self) -> None:
        with self._lock:
            self._subscriptions.clear()

    def get_subscription_count(self) -> int:
        with self._lock:
            return sum(map(len, self._subscriptions.values()))
