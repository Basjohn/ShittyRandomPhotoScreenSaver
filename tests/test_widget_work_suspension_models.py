"""The admission edge through each family's real presentation model (Current_Plan 13.5, the audit of f68a5fb6f;
``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` section 5).

A model bound onto a suspended display (``set_presentation_covered(True)``) and then activated starts its provider, shows
real content, and has its provider stopped only once it shows a loaded state, and never inside the delivery that settled
it. Each family is driven the way its runtime drives it: a first state that is not loaded (a loading placeholder, a
refreshing flag, an appearance edit) must not stop the provider; the loaded state must. Every test fails with the
family's ``_admission_settled`` replaced by ``return True`` (the control at the end of the file does exactly that).

The stop is queued (``work_suspension._defer_call``); the tests hold the queue and flush it by hand.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

import rendering.quick.widgets.work_suspension as work_suspension
from core.threading.manager import TaskResult

pytestmark = pytest.mark.usefixtures("qt_app")

_QUEUE: list = []


class _Stop:
    def __init__(self, callback) -> None:
        self.callback, self.cancelled = callback, False

    def cancel(self) -> bool:
        self.cancelled = True
        return True


@pytest.fixture(autouse=True)
def _queued_stop(monkeypatch):
    _QUEUE.clear()
    monkeypatch.setattr(work_suspension, "_defer_call", lambda cb: _QUEUE.append(_Stop(cb)) or _QUEUE[-1])
    yield
    _QUEUE.clear()


def _flush() -> None:
    for item in list(_QUEUE):
        if not item.cancelled:
            item.callback()
    _QUEUE.clear()


class _Counting:
    """A runtime service stand-in for the families whose models take one: it counts stop and start."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def stop(self) -> None:
        self.calls.append("stop")

    def start(self, *args, **kwargs) -> bool:
        self.calls.append("start")
        return True

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None


# ---------------------------------------------------------------------------------------------- Abandonment Issues
def _abandonment(monkeypatch):
    import widgets.steam_abandonment_runtime as runtime
    from tests.test_qtquick_abandonment_issues_presentation import _model
    from widgets.steam_abandonment_preparation import AbandonmentPreparedPresentation
    from widgets.steam_abandonment_runtime import AbandonmentRuntimeService
    from widgets.steam_card_models import build_mock_steam_view_model
    from PySide6.QtGui import QImage

    monkeypatch.setattr(runtime.ThreadManager, "run_on_ui_thread", staticmethod(lambda f, *a, **k: f(*a, **k)))
    monkeypatch.setattr(runtime, "create_overlay_timer", lambda *a, **k: SimpleNamespace(
        is_active=lambda: True, stop=lambda: None))
    tasks: list = []

    class _Manager:
        def submit_io_task(self, func, *, task_id, callback, **kwargs):
            tasks.append(SimpleNamespace(func=func, task_id=task_id, callback=callback, kwargs=kwargs))
            return task_id

    service = AbandonmentRuntimeService()
    model = _model(runtime_service=service)
    fades: list = []
    model.fadeRequested.connect(lambda: fades.append(1))

    def land(*, hit: bool = True) -> None:
        task = tasks.pop(0)
        presentation = AbandonmentPreparedPresentation(
            model=replace(build_mock_steam_view_model("abandonment_issues"), appid=753640),
            artwork=QImage(), artwork_identity="", desaturation_bucket=0)
        payload = ((object(), SimpleNamespace(cache_age_seconds=30.0, rotation_due_seconds=75.0), presentation)
                   if hit else (None, None, None))
        task.callback(TaskResult(success=True, result=payload, task_id=task.task_id))

    return SimpleNamespace(model=model, service=service, manager=_Manager(), fades=fades, tasks=tasks, land=land)


def test_abandonment_card_enabled_while_suspended_fades_in_then_stops(monkeypatch):
    rig = _abandonment(monkeypatch)
    rig.model.set_presentation_covered(True)                                # bound onto a suspended display
    rig.model.activate(rig.manager)
    assert rig.service.is_running() and rig.fades == []
    rig.model.stateChanged.emit()                                           # a live appearance edit: not settled
    _flush()
    assert rig.service.is_running()
    rig.land()                                                              # the cache hit
    assert rig.fades == [1]                                                 # the fade request ran, the card shows
    assert rig.service.is_running()                                         # the stop is queued, not inside the delivery
    _flush()
    assert not rig.service.is_running()
    rig.model.set_presentation_covered(False)                               # the lift starts it again, no second fade
    assert rig.service.is_running() and rig.fades == [1]


def test_abandonment_a_cache_miss_settles_too(monkeypatch):
    """No connection: ``connect_required`` is the final card, not a placeholder; the runtime's load-complete says so."""
    rig = _abandonment(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    _flush()
    assert rig.service.is_running()                                         # before the load: still loading
    rig.land(hit=False)
    assert rig.fades == [1]
    _flush()
    assert not rig.service.is_running()


def test_negative_control_abandonment_a_synchronous_stop_never_fades_the_card_in(monkeypatch):
    monkeypatch.setattr(work_suspension, "_defer_call", lambda cb: cb())    # the audited, synchronous stop ...
    rig = _abandonment(monkeypatch)
    monkeypatch.setattr(type(rig.model), "_admission_settled",              # ... on the audited card-state predicate
                        lambda self: self.card.state != "connect_required")
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.land()
    assert rig.fades == []                                                  # stop() cleared the owed fade: never visible


def test_abandonment_retirement_cancels_the_wait_and_the_queued_stop(monkeypatch):
    rig = _abandonment(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    assert rig.model._work_suspension._admit_connection is not None         # the wait is armed
    rig.model.retire()                                                      # retired BEFORE the load lands
    assert rig.model._work_suspension._admit_connection is None             # dropped at once, by the model's retire()
    _flush()
    assert _QUEUE == []


def test_abandonment_retirement_after_the_settle_cancels_the_queued_stop_before_it_runs(monkeypatch):
    rig = _abandonment(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.land()                                                              # settled: a stop is queued, held
    queued = [item for item in _QUEUE if not item.cancelled]
    assert queued
    rig.model.retire()
    assert all(item.cancelled for item in queued)                           # cancelled before the flush


# ---------------------------------------------------------------------------------------------- Achievement Pulse
def _achievement(monkeypatch, *, artwork: bool = False):
    import widgets.steam_achievement_runtime as runtime
    from tests.test_qtquick_achievement_pulse_presentation import _config, _model
    from tests.test_steam_achievement_runtime import _model as _card
    from widgets.steam_achievement_runtime import AchievementPulseRuntimeService

    monkeypatch.setattr(runtime.ThreadManager, "run_on_ui_thread", staticmethod(lambda f, *a, **k: f(*a, **k)))
    tasks: list = []

    class _Manager:
        def submit_io_task(self, func, *, task_id, callback, category, **kwargs):
            tasks.append(SimpleNamespace(func=func, task_id=task_id, callback=callback, category=category))
            return task_id

    service = AchievementPulseRuntimeService()
    model = _model(config=_config(show_artwork=artwork, show_latest_artwork=False), runtime_service=service)
    fades: list = []
    model.fadeRequested.connect(lambda: fades.append(1))

    def land_cache() -> None:
        task = next(t for t in tasks if t.category == "steam_achievement_cache_load")
        tasks.remove(task)
        task.callback(TaskResult(success=True, result=(
            SimpleNamespace(profile_cache_key="profile"), SimpleNamespace(cache_age_seconds=30.0), _card()),
            task_id=task.task_id))

    def land_artwork() -> None:
        task = next(t for t in tasks if t.category == "steam_achievement_artwork")
        tasks.remove(task)
        task.callback(TaskResult(success=True, result=None, task_id=task.task_id))

    return SimpleNamespace(model=model, service=service, manager=_Manager(), fades=fades, tasks=tasks,
                           land_cache=land_cache, land_artwork=land_artwork)


def test_achievement_card_enabled_while_suspended_fades_in_then_stops(monkeypatch):
    rig = _achievement(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.model.stateChanged.emit()                                           # not settled yet
    _flush()
    assert rig.service.is_running()
    rig.land_cache()
    assert rig.fades == [1] and rig.service.is_running()
    _flush()
    assert not rig.service.is_running()
    rig.model.set_presentation_covered(False)
    assert rig.service.is_running() and rig.fades == [1]


def test_achievement_waits_for_its_artwork_before_the_stop(monkeypatch):
    rig = _achievement(monkeypatch, artwork=True)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.land_cache()
    _flush()
    assert rig.service.is_running()                                         # the artwork load is still in flight
    rig.land_artwork()
    _flush()
    assert not rig.service.is_running()


def test_negative_control_achievement_a_synchronous_stop_never_fades_the_card_in(monkeypatch):
    monkeypatch.setattr(work_suspension, "_defer_call", lambda cb: cb())
    rig = _achievement(monkeypatch)
    monkeypatch.setattr(type(rig.model), "_admission_settled",
                        lambda self: self.card.state != "connect_required")
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.land_cache()
    assert rig.fades == []


def test_achievement_retirement_cancels_the_wait_and_the_queued_stop(monkeypatch):
    rig = _achievement(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    assert rig.model._work_suspension._admit_connection is not None
    rig.model.retire()                                                      # retired BEFORE the cache load lands
    assert rig.model._work_suspension._admit_connection is None
    _flush()
    assert _QUEUE == []


def test_achievement_retirement_after_the_settle_cancels_the_queued_stop_before_it_runs(monkeypatch):
    rig = _achievement(monkeypatch)
    rig.model.set_presentation_covered(True)
    rig.model.activate(rig.manager)
    rig.land_cache()
    queued = [item for item in _QUEUE if not item.cancelled]
    assert queued
    rig.model.retire()
    assert all(item.cancelled for item in queued)


# ------------------------------------------------------------------------------------ the other seven families
class _Service(_Counting):
    """The service stand-in the real models bind: it counts, and carries what each model reads from it."""

    def __init__(self) -> None:
        super().__init__()
        self.location = ""
        self.config = SimpleNamespace(subreddit="")

    def has_cached_data(self) -> bool:
        return False

    def is_running(self) -> bool:
        return True


def _weather():
    from tests.test_qtquick_weather_presentation import _model, _sample

    service = _Service()
    model, _ = _model(runtime=service, location="Cape Town")
    service.location = "Cape Town"
    return model, service, (lambda: model.stateChanged.emit()), (lambda: model.on_weather_state(_sample(), from_cache=True))


def _gmail():
    from tests.test_qtquick_gmail_presentation import _config, _email, _snapshot, _style
    from rendering.quick.widgets.gmail import GmailPresentationModel

    service = _Service()
    config = _config()
    model = GmailPresentationModel(config, _style(config), runtime_service=service)
    return (model, service,
            lambda: model.on_gmail_runtime_snapshot(_snapshot(1, (), refreshing=True, unread=0)),
            lambda: model.on_gmail_runtime_snapshot(_snapshot(2, (_email("one"),), unread=1)))


def _feeds():
    from tests.test_feed_news import _failed, _model

    model = _model("feeds_custom_1", {"enabled": True, "feed_url": "https://example.test/rss"})
    service = _Service()
    model._runtime_service = service
    from core.feeds.models import FeedHealth as _H, FeedRefreshResult as _R
    return (model, service,
            lambda: model.on_feed_runtime_result(_R("unavailable", None, _H(), failure="no_cache"), from_cache=True),
            lambda: model.on_feed_runtime_result(_failed(), from_cache=False))


def _reddit():
    from tests.test_qtquick_reddit_presentation import _model, _post

    model = _model()
    service = _Service()
    service.config = SimpleNamespace(subreddit=model.config.subreddit)
    model._runtime_service = service
    return (model, service,
            lambda: model.on_reddit_runtime_refreshing(True),
            lambda: model.on_reddit_runtime_posts((_post(1),), from_cache=False, source_id=None, attempted_sources=()))


def _games():
    from tests.test_qtquick_games_you_follow_staging import _snapshot
    from rendering.quick.widgets.games_you_follow import GamesYouFollowPresentationModel

    model = GamesYouFollowPresentationModel()
    service = _Service()
    model.set_runtime_service(service)
    return (model, service,
            lambda: model.on_games_followed_runtime_refreshing(True),
            lambda: model.on_games_followed_runtime_snapshot(_snapshot(3)))


def _friends():
    from tests.test_qtquick_friend_pulse_presentation import _model
    from core.steam.friend_pulse import FriendPulseEntry, FriendPulseProjection, FriendPulseSnapshot
    from core.steam.models import SteamResultStatus

    service = _Service()
    model = _model(service)
    snapshot = FriendPulseSnapshot(status=SteamResultStatus.SUCCESS, authoritative=True, playing_count=0,
                                   online_count=0, entries=())
    return (model, service, lambda: model.stateChanged.emit(),
            lambda: model.on_friend_pulse_runtime_snapshot(snapshot, FriendPulseProjection("empty", "No friends", ())))


def _stats():
    from tests.test_qtquick_system_stats_presentation import _model, _RuntimeService
    from widgets.system_stats_runtime import CpuRamSample

    service = _RuntimeService()
    service.calls = []
    service.stop = lambda: service.calls.append("stop")
    model = _model(service)
    sample = CpuRamSample("ok", 47.6, "ok", 8 * 1024**3, 16 * 1024**3, "ok", 3600, "ok", 1024.0, 1024.0)
    return (model, service, lambda: model.sampleChanged.emit(),
            lambda: model.on_system_stats_runtime_snapshot(SimpleNamespace(revision=1, sample=sample)))


FAMILIES = {"weather": _weather, "gmail": _gmail, "feeds": _feeds, "reddit": _reddit, "games": _games,
            "friend_pulse": _friends, "system_stats": _stats}


def _stops(service) -> int:
    return list(getattr(service, "calls", [])).count("stop")


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_each_real_model_stops_only_at_its_loaded_state_and_after_the_delivery(family):
    model, service, unsettled, settle = FAMILIES[family]()
    model.set_presentation_covered(True)                                    # bound onto a suspended display
    model.activate(object())
    unsettled()                                                             # loading or refreshing first
    _flush()
    assert _stops(service) == 0                                             # never stopped by a non-loaded state
    settle()                                                                # the loaded state
    assert _stops(service) == 0                                             # not inside the delivery
    _flush()
    assert _stops(service) == 1                                             # after it
    settle()
    _flush()
    assert _stops(service) == 1                                             # once


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_each_real_model_retirement_cancels_the_wait_and_the_queued_stop(family):
    model, service, unsettled, settle = FAMILIES[family]()
    model.set_presentation_covered(True)
    model.activate(object())
    model.retire()                                                          # the wait is gone at once
    assert model._work_suspension._admit_connection is None
    before = _stops(service)
    settle()
    _flush()
    assert _stops(service) == before                                        # a retired model stops nothing more

    model2, service2, _, settle2 = FAMILIES[family]()
    model2.set_presentation_covered(True)
    model2.activate(object())
    settle2()                                                               # queued ...
    model2.retire()                                                         # ... and retired before it runs
    before2 = _stops(service2)
    _flush()
    assert _stops(service2) == before2


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_negative_control_a_predicate_that_is_always_true_stops_at_the_unsettled_state(family, monkeypatch):
    model, service, unsettled, settle = FAMILIES[family]()
    monkeypatch.setattr(type(model), "_admission_settled", lambda self: True)
    model.set_presentation_covered(True)
    model.activate(object())
    _flush()
    assert _stops(service) >= 1                                             # the control: it stops with nothing loaded


def test_games_a_first_snapshot_that_projects_the_same_display_still_settles_the_stop():
    from core.steam.games_followed_source import FollowedNewsSnapshot

    model, service, _unsettled, _settle = _games()
    model.set_presentation_covered(True)
    model.activate(object())
    emitted: list = []
    model.displayChanged.connect(lambda: emitted.append(1))
    model.accept_snapshot(FollowedNewsSnapshot("unavailable"))
    assert emitted == []                                                    # the display really did not change
    _flush()
    assert _stops(service) == 1                                             # settled by the acceptance itself


def test_negative_control_games_waiting_on_displaychanged_alone_never_stops_for_an_unchanged_display(monkeypatch):
    import rendering.quick.widgets.work_suspension as module
    from core.steam.games_followed_source import FollowedNewsSnapshot

    monkeypatch.setattr(module.ProviderWorkSuspension, "check", lambda self: None)   # the old rule: change signal only
    model, service, _unsettled, _settle = _games()
    model.set_presentation_covered(True)
    model.activate(object())
    model.accept_snapshot(FollowedNewsSnapshot("unavailable"))
    _flush()
    assert _stops(service) == 0                                             # the stop never comes: the audited defect
