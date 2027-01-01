"""Where the music keys and the volume wheel over the Visualizer go: to the one Media card there is, on whichever display
it stands; and the waking of an idle player, which asks no display. Nothing here holds a player or keeps a state. GUI
thread only."""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any
import weakref

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit


def wake_media() -> None:
    """Ask once what plays now, after a rest in which no event may have come. With Media switched off its runtime was never
    loaded, and is not loaded for this."""
    media = sys.modules.get("widgets.media_runtime")
    if media is not None:
        media.wake_media_from_idle()


class MediaRoutes:
    """One ``DisplayManager``'s."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    def _from(self, first: QuickDisplayUnit | None) -> list[QuickDisplayUnit]:
        """The live displays, ``first`` first: a key goes to the card in front of the user when there is one."""
        return sorted((unit for unit in self._manager_ref().displays if not unit.is_retired),
                      key=lambda unit: unit is not first)

    def press(self, source: QuickDisplayUnit, key: str) -> bool:
        """Play, previous or next, pressed on ``source``: one card takes it, never two."""
        manager = self._manager_ref()
        if manager._retired or source.is_retired or source not in manager.displays:
            return False
        return any(unit.request_media_transport(key) for unit in self._from(source))

    def step_volume(self, direction: int) -> bool:
        """The player's volume, one step up or down."""
        step = (direction > 0) - (direction < 0)
        return bool(step) and any(unit.request_app_volume_step(step)
                                  for unit in self._from(self._manager_ref().visualizer_admission.display))


__all__ = ["MediaRoutes", "wake_media"]
