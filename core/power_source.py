"""Whether the computer draws on its battery (or a UPS), told when it changes: no poll, no timer.

- **Windows:** ``GUID_ACDC_POWER_SOURCE`` through the message-only window ``core.windows.display_power_notifier`` owns the
  mechanism of; Windows says the present state at once.
- **Linux:** UPower's ``OnBattery`` on the system bus, by ``core.display_power``'s blocking listener. Written, not tried on
  a machine with a battery.
- Where neither answers the computer counts as on the mains.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal

from core.logging.logger import get_logger

logger = get_logger(__name__)


def create_power_source_backend(deliver: Callable[[bool], None], *, thread_manager: Any = None) -> Any:
    """What calls ``deliver(on_battery)`` on any thread, or None: nobody can say here."""
    if sys.platform == "win32":
        from core.windows import display_power_notifier as windows

        class Notifier(windows.WindowsDisplayPowerNotifier):
            name = "windows_power_source"
            setting, window_class, label = windows.GUID_ACDC_POWER_SOURCE, "SRPSSPowerSource", "[POWER_SOURCE]"

        return Notifier(lambda source: deliver(source != 0))
    if sys.platform.startswith("linux") and thread_manager is not None:
        from core.display_power import LinuxMutterDisplayPowerWatcher

        class Watcher(LinuxMutterDisplayPowerWatcher):
            name = "linux_upower_on_battery"
            bus, bus_name, path, interface, member = ("SYSTEM", "org.freedesktop.UPower", "/org/freedesktop/UPower",
                                                      "org.freedesktop.UPower", "OnBattery")
            read = staticmethod(lambda value: value if isinstance(value, bool) else None)
            lane_id, category, worker = "power_source_observe", "power_source_observation", "power_source_observer"

            def _listen(self) -> None:
                if self.available():                    # on its lane: the interface waits for no bus
                    super()._listen()

        return Watcher(deliver, thread_manager)
    return None


class PowerSource(QObject):
    """GUI thread. ``changed(on_battery)`` comes from the event loop, never inside a call."""

    changed = Signal(bool)
    _told = Signal(bool)

    def __init__(self, parent: QObject | None = None, *, backend_factory: Callable[..., Any] | None = None,
                 thread_manager: Any = None) -> None:
        super().__init__(parent)
        self.on_battery = False
        self._told.connect(self._take, Qt.ConnectionType.QueuedConnection)
        self._backend = None
        try:
            backend = (backend_factory or create_power_source_backend)(self._told.emit, thread_manager=thread_manager)
            if backend is not None and backend.start():
                self._backend = backend
        except Exception:
            logger.warning("[POWER_SOURCE] Nobody says whether this runs on its battery", exc_info=True)

    def _take(self, on_battery: bool) -> None:
        if on_battery != self.on_battery:
            self.on_battery = on_battery
            logger.info("[POWER_SOURCE] %s", "On the battery" if on_battery else "On the mains")
            self.changed.emit(on_battery)

    def close(self) -> None:
        backend, self._backend = self._backend, None
        if backend is not None:
            backend.close()
