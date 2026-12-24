"""The application kernel: what a run makes once and ends once, whatever shows meanwhile.

Displays come and go during a run, and the music player's window will too; the settings, events, threads, worker
processes, services, pause reasons, display power and the sign that this app runs stay. One plain object holds them.
Who shows something (the screensaver engine today) is given the kernel. Order: ``Docs/Architecture/Application_Kernel.md``.

This module stays light: no display, picture, source or transition is imported here or by what the kernel makes
(``tests/test_application_kernel.py``). GUI thread only.
"""
from __future__ import annotations

from typing import Callable

from core.settings import SettingsManager
from core.user_activity import system_idle_seconds, watch_user_activity
from engine.auto_pause import AutoPause
from engine.pause_owner import PauseOwner
from rendering.runtime_input import note_auto_resume


def screen_key_present(key: str) -> bool:
    """Whether a screen with this presence key (``screen_presence_key``) is in the screen list now."""
    from PySide6.QtGui import QGuiApplication

    from rendering.custom_layout_contract import get_screen_signature, screen_presence_key

    return any(screen_presence_key(get_screen_signature(screen)) == key for screen in QGuiApplication.screens())


class ApplicationKernel:
    def __init__(self, settings_manager: SettingsManager | None = None) -> None:
        self.settings_manager = settings_manager
        self.event_system = None
        self.resource_manager = None
        self.thread_manager = None
        self.process_supervisor = None          # the worker processes (``core.process.supervisor``)
        self.display_power = None               # the console displays' power (``core.display_power``)
        self.running_apps = None                # which of our other apps run (``core.running_apps``)
        self.application_services = None        # services leased by whoever shows something (``core.application_services``)
        self.usage_telemetry = None
        self.gc_policy = None
        # Every pause reason and the display power compose in the one owner; what is live on the screens is its sink.
        self.pause_owner = PauseOwner()
        # AUTO-PAUSE and Auto-Resume: the triggers enter through the owner, the counters end them as a click on Pause
        # would; the settings are read when evaluated.
        self.auto_pause = AutoPause(
            self.pause_owner, lambda key: self.settings_manager.get(key),
            schedule=self._schedule_auto_pause_deadline,
            activity=system_idle_seconds,       # the PC's own idle time, asked at the idle deadline (decision 18)
            present=screen_key_present,         # a lost display's return (decision 19)
            watch=watch_user_activity,          # the next input on the PC while an automatic pause holds (decision 20)
            input_taken=note_auto_resume,       # and that input does nothing else
            settle=self._begin_wake_settle,     # what ends a pause at a wake waits for the displays (decision 20)
        )

    def _begin_wake_settle(self) -> bool:
        """On what is live now; a replaced display generation's settle went with it."""
        begin: Callable[[], bool] | None = getattr(self.pause_owner.sink, "begin_wake_settle", None)
        return begin is not None and begin()

    def _schedule_auto_pause_deadline(self, seconds: float, callback):
        """AUTO-PAUSE's one single-shot deadline (a ``QTimer`` through the ThreadManager); +1 ms so a coarse timer that
        fires a hair early still finds the deadline passed (or re-arms for the sliver)."""
        manager = self.thread_manager
        return None if manager is None else manager.single_shot(int(seconds * 1000) + 1, callback)
