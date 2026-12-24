"""A display manager whose Visualizer hears music play, with nothing real behind it.

Two displays that are never shown, the real Media cards, the real Media runtime and the real Visualizer owner. Made up
are the player (it says what the test tells it), the threads (a query is answered when the test says so) and the beat
engine (it opens no capture and writes down when it would have).
"""
from __future__ import annotations

import time
from typing import Any

from core.media.media_controller import MediaPlaybackState, MediaTrackInfo
from core.threading.manager import ThreadManager
from tests.test_media_runtime import _ControllerFactory
from tests.test_media_runtime import _ThreadManager as _HeldThreads
from tests.test_media_runtime import _track
from tests.test_qtquick_h_cutover import _ManagerVisualizerEngine

PLAYING, PAUSED, STOPPED = MediaPlaybackState.PLAYING, MediaPlaybackState.PAUSED, MediaPlaybackState.STOPPED


class Threads(_HeldThreads):
    """Every task waits for the test; what is due later goes by the real scheduler."""

    single_shot = staticmethod(ThreadManager.single_shot)

    def answer_media(self) -> int:
        """Run the Media queries that wait, one after the other, as the Media lane does. How many there were."""
        done = 0
        while True:
            index = next((i for i, (_work, _done, about) in enumerate(self.jobs)
                          if about.get("category") == "media_refresh"), None)
            if index is None:
                return done
            self.complete(index)
            done += 1


class Engine(_ManagerVisualizerEngine):
    """The beat engine's stand-in: ``heard`` holds each call that opens or closes capture, with its moment."""

    def __init__(self) -> None:
        super().__init__()
        self.heard: list[tuple[str, bool | None, float]] = []

    def wake(self) -> None:
        self.heard.append(("wake", None, time.perf_counter()))

    def set_playback_state(self, playing: bool) -> None:
        super().set_playback_state(playing)
        self.heard.append(("state", bool(playing), time.perf_counter()))


class MediaPlayRig:
    """``say`` tells the Visualizer's world what the player does now; the rest is read off."""

    def __init__(self, manager: Any, threads: Threads, players: _ControllerFactory, engine: Engine) -> None:
        self.manager, self.threads, self.players, self.engine = manager, threads, players, engine

    @property
    def owner(self) -> Any:
        return self.manager._quick_visualizer_owner

    @property
    def hears_playing(self) -> bool:
        return bool(self.owner.controller.playing)

    def cards(self) -> list[Any]:
        found = (unit.presenter.presentation_for_widget_id("media") for unit in self.manager.displays)
        return [card for card in found if card is not None]

    def runtime(self) -> Any:
        """The one Media owner of this generation, or None."""
        from widgets.media_runtime import _SharedMediaRuntimeOwner

        owners = list(_SharedMediaRuntimeOwner.owners)
        assert len(owners) <= 1
        return owners[0] if owners else None

    def say(self, info: MediaTrackInfo | None, *, reason: str = "playback") -> None:
        """The player changed: its event comes, the query runs, its answer is accepted."""
        for provider in tuple(self.players.infos):
            self.players.infos[provider] = info
        for _provider, player in self.players.controllers:
            player.info = info
        _provider, player = self.players.controllers[-1]
        player.fire_dirty(reason)
        self.threads.answer_media()


def set_the_stage(settings: Any, *, card: str | None, mode: str = "bubble") -> None:
    """Media and the Visualizers on and every other family off, before the displays are built. ``card``: the monitor
    route of the Media card, or None for no card. Its volume and mute parts stay off: they would ask Windows."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
    from core.settings.widget_family_catalog import WIDGET_FAMILY_DESCRIPTORS

    for family in WIDGET_FAMILY_DESCRIPTORS:
        settings.set(f"widgets.family_activation.{family.family_id}", family.family_id in ("media", "visualizers"))
    media = {**settings.get("widgets.media"), "enabled": card is not None, "monitor": card or "ALL",
             "spotify_volume_enabled": False, "mute_button_enabled": False}
    settings.set("widgets.media", media)
    settings.set("widgets.spotify_visualizer", {
        **settings.get("widgets.spotify_visualizer"), "enabled": True, "visualizers_enabled": True, "monitor": "ALL",
        "mode": mode, "mode_activation": {each: each == mode for each in VISUALIZER_MODE_IDS}})


def media_play_rig(qt_app: Any, settings: Any, monkeypatch: Any, qtbot: Any, *, card: str | None, first=None):
    """The rig as a generator fixture's body. ``first``: what the player says when the displays start."""
    from tests.test_settings_live_apply_l2b_manager import _two_displays
    from widgets import media_runtime
    from widgets.spotify_visualizer import tick_pipeline

    media_runtime.reset_shared_media_runtime_for_tests()
    engine, threads, players = Engine(), Threads(), _ControllerFactory({"spotify": first, "musicbee": first})
    monkeypatch.setattr("widgets.spotify_visualizer.beat_engine.get_shared_spotify_beat_engine", lambda _bars: engine)
    monkeypatch.setattr(tick_pipeline, "consume_engine_bars", lambda _owner, _now: (True, True))
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda _owner, _now: None)
    monkeypatch.setitem(media_runtime.MediaRuntimeService.__init__.__kwdefaults__, "controller_factory", players)
    set_the_stage(settings, card=card)
    settings.set("widgets.media.provider", "spotify")
    try:
        for manager in _two_displays(qt_app, settings, monkeypatch, qtbot, unentried=False, thread_manager=threads):
            yield MediaPlayRig(manager, threads, players, engine)
    finally:
        media_runtime.reset_shared_media_runtime_for_tests()


__all__ = ["Engine", "MediaPlayRig", "PAUSED", "PLAYING", "STOPPED", "Threads", "_track",
           "media_play_rig", "set_the_stage"]
