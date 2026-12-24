"""The Visualizer hears from the Media runtime whether music plays, with or without a Media card, and before any card.

The real manager with two displays that are never shown, the real cards, Media runtime and Visualizer owner
(``tests/_media_play_rig.py``); the player, the threads and the beat engine are made up, so no sound device is opened.
"""
from __future__ import annotations

import gc
import sys
import weakref

import pytest

from engine.renewal_fades import SETTINGS_EXIT
from tests._media_play_rig import PAUSED, PLAYING, STOPPED, _track, media_play_rig
from tests.test_media_runtime import _Consumer, _lease
from widgets.media_runtime import MediaPlaybackLease, _SharedMediaRuntimeOwner, shared_media_owner_count

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the rig is the display without the native core, which "
                                "Linux does not have; the route itself knows no platform (tests/test_media_runtime.py)")


@pytest.fixture
def stage(qt_app, settings_manager, monkeypatch, qtbot, visualizer_in_process, core_less_display):
    """``stage(card=..., first=...)``: the rig, once a test; it ends with the test."""
    running = []

    def build(**how):
        assert not running
        running.append(media_play_rig(qt_app, settings_manager, monkeypatch, qtbot, **how))
        rig = next(running[0])
        assert rig.owner is not None
        return rig

    yield build
    for rig in running:
        with pytest.raises(StopIteration):
            next(rig)


def _renew(rig, settings, **media):
    """What the end of a Settings session does to the running displays, after *media* was changed in it."""
    for leaf, value in media.items():
        settings.set(f"widgets.media.{leaf}", value)
    rig.manager.replace_widgets_snapshots()
    rig.manager.renew_live_presentation(SETTINGS_EXIT)


@pytest.mark.parametrize("card", ["ALL", None], ids=["with_a_card", "without_a_card"])
def test_the_visualizer_follows_the_music(stage, card):
    """Until 24 December it stood still when the Media card was off and the Media family on."""
    rig = stage(card=card)
    assert len(rig.cards()) == (0 if card is None else 2)
    rig.threads.answer_media()
    assert not rig.hears_playing
    for state, plays in ((PLAYING, True), (PLAYING, True), (PAUSED, False), (PLAYING, True), (STOPPED, False)):
        rig.engine.heard.clear()
        before = rig.hears_playing
        rig.say(_track(state))
        assert rig.hears_playing is plays
        assert rig.engine.playback[-1] is plays
        assert [name for name, _value, _when in rig.engine.heard].count("wake") == int(plays and not before)
    rig.say(None)               # the session is gone: what was retained is no longer playing
    assert not rig.hears_playing


def _who_was_told(rig, monkeypatch, state):
    told = []
    wake = rig.engine.set_playback_state
    for card in rig.cards():
        card.model.stateChanged.connect(lambda: told.append("card"))
    monkeypatch.setattr(rig.engine, "set_playback_state", lambda playing: (told.append("visualizer"), wake(playing)))
    rig.say(_track(state))
    return told


def test_the_visualizer_is_told_before_every_card(stage, monkeypatch):
    """Its capture opens with this edge, so it does not wait until two cards have taken a new track and its cover."""
    rig = stage(card="ALL")
    rig.threads.answer_media()
    told = _who_was_told(rig, monkeypatch, PLAYING)
    assert told[0] == "visualizer" and told.count("visualizer") == 1 and told.count("card") >= 2


def test_negative_control_told_like_a_card_it_waits_for_them(stage, monkeypatch):
    rig = stage(card="ALL")
    rig.threads.answer_media()
    monkeypatch.setattr(MediaPlaybackLease, "is_card", 2)                       # after what is told as a card
    told = _who_was_told(rig, monkeypatch, PLAYING)
    assert told[-1] == "visualizer" and "card" in told[:-1]


def test_a_visualizer_that_joins_while_the_music_plays_starts_with_it(stage, monkeypatch):
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    rig = stage(card="ALL")
    rig.say(_track(PLAYING))
    assert rig.manager._commit_quick_visualizer_presence(False) is True and rig.owner is None
    at_the_start, start = [], QuickDisplayVisualizerOwner.start

    def recorded(owner, **how):
        at_the_start.append(bool(owner.controller.playing))
        start(owner, **how)

    monkeypatch.setattr(QuickDisplayVisualizerOwner, "start", recorded)
    assert rig.manager._admit_quick_visualizer(list(rig.manager.displays)) is True
    assert at_the_start == [True] and rig.hears_playing


def test_it_hears_on_when_the_cards_go_and_the_runtime_goes_with_the_last_of_them(stage):
    rig = stage(card="ALL")
    rig.say(_track(PLAYING))
    runtime = rig.runtime()
    for unit in rig.manager.displays:
        assert unit.presenter.retire_live_family_widget("media")
        rig.say(_track(PAUSED))
        assert not rig.hears_playing
        rig.say(_track(PLAYING))
        assert rig.hears_playing
    assert rig.cards() == [] and rig.runtime() is runtime and runtime.is_running()

    assert rig.manager._commit_quick_visualizer_presence(False) is True
    assert runtime.is_retired() and shared_media_owner_count() == 0


def test_a_visualizer_that_asked_too_early_hears_when_the_runtime_starts_for_another(stage, monkeypatch):
    rig = stage(card=None, first=_track(PLAYING))
    assert rig.manager._commit_quick_visualizer_presence(False) is True
    with monkeypatch.context() as broken:
        broken.setattr(_SharedMediaRuntimeOwner, "activate", lambda _owner, _lease: False)
        assert rig.manager._admit_quick_visualizer(list(rig.manager.displays)) is True
    assert not rig.runtime().is_running() and not rig.hears_playing

    another = _Consumer(rig.threads, generation=rig.manager._runtime_generation)
    lease = _lease(another, rig.players)
    assert lease.start()
    rig.threads.answer_media()
    assert rig.hears_playing
    lease.retire()
    rig.say(_track(PAUSED))
    assert not rig.hears_playing


def test_a_visualizer_that_cannot_end_yet_holds_no_runtime(stage, monkeypatch):
    """Its thread does not join, so it stays for another attempt. That may take long, and nothing hears the player."""
    rig = stage(card=None)
    rig.say(_track(PLAYING))
    runtime = rig.runtime()
    with monkeypatch.context() as stuck:
        stuck.setattr(rig.owner.controller, "stop_logical_runtime", lambda: False)
        assert rig.manager._commit_quick_visualizer_presence(False) is False
    assert rig.owner is not None and not rig.owner.is_retired
    assert runtime.is_retired() and shared_media_owner_count() == 0
    assert rig.manager._commit_quick_visualizer_presence(False) is True


def test_the_cards_keep_the_runtime_when_the_visualizer_goes(stage):
    rig = stage(card="ALL")
    rig.say(_track(PLAYING))
    owner = weakref.ref(rig.owner)
    runtime = rig.runtime()
    gc.disable()
    try:
        assert rig.manager._commit_quick_visualizer_presence(False) is True
        assert owner() is None                      # no lease, card or runtime holds a retired Visualizer
    finally:
        gc.enable()
    rig.say(_track(PAUSED))
    assert runtime.is_running() and [card.model.playbackState for card in rig.cards()] == ["paused", "paused"]


def test_a_settings_session_that_turns_the_card_off_or_changes_the_player_leaves_it_hearing(stage, settings_manager):
    rig = stage(card="ALL")
    rig.say(_track(PLAYING))
    for media in ({"enabled": False}, {"provider": "musicbee"}, {"enabled": True}):
        before = rig.owner
        _renew(rig, settings_manager, **media)
        assert rig.owner is not before and before.is_retired
        rig.threads.answer_media()
        assert rig.hears_playing                                                # it plays already
        rig.say(_track(PAUSED))
        assert not rig.hears_playing
        rig.say(_track(PLAYING))
        assert rig.hears_playing
        assert shared_media_owner_count() == 1
        assert rig.runtime().provider == settings_manager.get("widgets.media.provider")
    assert rig.runtime().provider == "musicbee" and len(rig.cards()) == 2


@pytest.mark.parametrize("card, asked", [("ALL", 2), (None, 1)], ids=["with_a_card", "without_a_card"])
def test_a_wake_from_idle_asks_what_plays_without_a_card_too(stage, card, asked):
    rig = stage(card=card, first=_track(PAUSED))
    rig.threads.answer_media()
    player = rig.players.controllers[-1][1]
    player.info = _track(PLAYING)                   # and no event came
    assert rig.manager.wake_media_runtime() == asked
    assert rig.threads.answer_media() == 1 and rig.hears_playing


def test_without_threads_nothing_tells_it_and_it_stands_still(stage, monkeypatch):
    """The displays of a tool or a test: no card runs there either."""
    rig = stage(card=None)
    assert rig.manager._commit_quick_visualizer_presence(False) is True
    monkeypatch.setattr(rig.manager, "_thread_manager", None)
    assert rig.manager._admit_quick_visualizer(list(rig.manager.displays)) is True
    assert rig.runtime() is None and not rig.hears_playing
    assert rig.manager.wake_media_runtime() == 0


def test_with_the_media_family_off_there_is_neither_a_visualizer_nor_a_runtime(stage, settings_manager):
    """The switch that stood before the change stands: the Visualizers need the Media family, not its card."""
    rig = stage(card=None)
    rig.say(_track(PLAYING))
    settings_manager.set("widgets.family_activation.media", False)
    rig.manager.replace_widgets_snapshots()
    rig.manager.renew_live_presentation(SETTINGS_EXIT)
    assert rig.owner is None and shared_media_owner_count() == 0


def test_now_playing_shows_a_media_card_that_is_there(stage):
    """A Save in Edit that closed the card it showed left it on the retired one until the displays were rebuilt."""
    rig = stage(card="ALL")
    manager = rig.manager
    models = [card.model for card in rig.cards()]
    assert manager._expanded_display(create=True) is not None           # a full display could be drawn now
    scene = manager._quick_visualizer_unit.runtime.scene_controller
    assert manager._quick_visualizer_media_model is scene.visualizer_overlay_media_model is models[0]
    for unit, then in zip(tuple(manager.displays), (models[1], None)):
        assert unit.presenter.retire_live_custom_layout_item("media")
        manager._commit_quick_custom_layout_config_snapshot(manager._widgets_config_snapshot)
        assert manager._quick_visualizer_media_model is scene.visualizer_overlay_media_model is then


def test_a_display_that_cannot_show_takes_nothing_from_the_other(stage, monkeypatch):
    """Any display that failed took the card off Now Playing, and the Visualizer on another one stood still with it."""
    rig = stage(card="ALL")
    stays, fails = rig.manager.displays
    model = rig.cards()[0].model

    def refuse(_unit):
        raise RuntimeError("no surface")

    monkeypatch.setattr(type(fails), "show_on_screen", refuse)
    assert rig.manager._show_display_widget(fails) is False
    assert rig.manager.displays == [stays]
    assert rig.manager._quick_visualizer_media_model is model
    rig.say(_track(PLAYING))
    assert rig.hears_playing
