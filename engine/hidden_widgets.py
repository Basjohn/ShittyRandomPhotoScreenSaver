"""Z: every widget and the Visualizer fade away, and Z fades them in again (operator, 29 Dec 2026).

The wallpaper and its transitions go on. One number for all displays (``StartupReveal.set_shown``) multiplies the reveal
gates; the gates, the families' own fades and the Visualizer's keep their owners and their values. At 0 nothing of the
layer is drawn or takes the pointer, as behind any closed gate.

Nothing is stored. The widgets come back with Z, and with whatever is about them: V, Edit, a layout load, the way back
from Settings (``RenewalFades.close_gates``), a new generation of displays. GUI thread only; the one timeline is the
start-up reveal's coordinator, and only while it fades."""
from __future__ import annotations

import weakref
from typing import Any

from core.logging.logger import get_logger
from engine.expanded_view import takes_a_press
from engine.generation_fade import generation_fade
from rendering.quick.startup_reveal import QuickStartupRevealCoordinator

logger = get_logger(__name__)

#: One key, so it answers at once; the way back is the gentler one, as a layout load's.
HIDE_MS, SHOW_MS = 450, 650


class HiddenWidgets:
    """One manager's hidden or shown widgets."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._hidden = False
        self._fade: QuickStartupRevealCoordinator | None = None

    @property
    def is_hidden(self) -> bool:
        """What the last press asked for, from the press on."""
        return self._hidden

    def press_key(self, source: Any) -> bool:
        """The Z key on ``source``. Pressed during a fade, it turns round where it stands."""
        manager = self._manager_ref()
        if manager is None or manager._retired or not takes_a_press(source) or manager._quick_custom_layout_owner.is_active:
            return False
        self._fade_to(not self._hidden)
        return True

    def show(self) -> None:
        """Fade them in, if Z hid them."""
        if self._hidden:
            self._fade_to(False)

    def forget(self) -> None:
        """They count as shown from here on, at once: behind closed gates, before Edit, at the generation's end."""
        self._drop_fade()
        manager, self._hidden = self._manager_ref(), False
        if manager is not None and manager.startup_reveal.shown < 1.0:
            manager.startup_reveal.set_shown(1.0)

    def _fade_to(self, hidden: bool) -> None:
        manager = self._manager_ref()
        if manager is None or manager._retired:
            return
        self._drop_fade()
        self._hidden = hidden
        begin, end = manager.startup_reveal.shown, 0.0 if hidden else 1.0
        logger.info("[WIDGETS] %s from=%.2f generation=%s", "Hiding" if hidden else "Showing", begin,
                    manager._runtime_generation)
        self._fade = generation_fade(
            manager, lambda owner, value: owner.startup_reveal.set_shown(begin + (end - begin) * value),
            round((HIDE_MS if hidden else SHOW_MS) * abs(end - begin)), 0, lambda _generation: self._drop_fade())
        self._fade.start()

    def _drop_fade(self) -> None:
        fade, self._fade = self._fade, None
        if fade is not None:
            fade.cancel()
            fade.deleteLater()


__all__ = ["HIDE_MS", "SHOW_MS", "HiddenWidgets"]
