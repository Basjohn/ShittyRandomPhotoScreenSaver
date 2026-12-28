"""What the controls of a Settings page say, and what the user changed of it.

A page is read when it has loaded and again when something on it was changed. What differs is what the user did, and only
that is stored, each value under its own key: a value the page has no control for is not its business, one that was
stored elsewhere meanwhile is not taken back, and one that a control can only show rounded stays as it is until the user
moves that control."""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from core.settings.stored_values import same_stored_value

_NOTHING = object()


def _differences(now: Any, before: Any, key: str, found: dict[str, Any]) -> None:
    if isinstance(now, Mapping) and isinstance(before, Mapping):
        for name, value in now.items():
            _differences(value, before.get(name, _NOTHING), f"{key}.{name}", found)
    elif before is _NOTHING or not same_stored_value(now, before):
        found[key] = now


class PageValues:
    """``pages``: a dotted key -> what the controls below it say (a mapping, or one value)."""

    def __init__(self) -> None:
        self._last: dict[str, Any] = {}

    def remember(self, pages: Mapping[str, Any]) -> None:
        self._last.update(pages)

    @contextmanager
    def remembering(self, pages: Mapping[str, Any]) -> Iterator[None]:
        """Around the write of what changed: remembered before it, since a listener may load a page anew, and taken back
        when the write fails, so that the next one tries again."""
        before = dict(self._last)
        self.remember(pages)
        try:
            yield
        except BaseException:
            self._last = before
            raise

    def changed(self, pages: Mapping[str, Any], stored: Callable[[str], Any]) -> dict[str, Any]:
        """What the controls say otherwise than when they were last remembered: dotted key -> value. A page that never
        was is compared with what is ``stored``."""
        found: dict[str, Any] = {}
        for key, now in pages.items():
            before = self._last.get(key, _NOTHING)
            if before is _NOTHING:
                kept = stored(key)
                before = _NOTHING if kept is None else kept
            _differences(now, before, key, found)
        return found


__all__ = ["PageValues"]
