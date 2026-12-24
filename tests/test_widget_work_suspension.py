"""Provider work under a suspended display (Current_Plan step 13.4; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``
decisions 2-3): ``rendering.quick.widgets.work_suspension.ProviderWorkSuspension`` over the real shared Feeds owner.

* A provider shared with an unsuspended consumer keeps its cadence; with every consumer suspended it holds no
  deadline and fetches nothing however long the suspension lasts.
* At resume exactly one refresh runs if one fell due while suspended, none if not; a second consumer resuming joins
  the accepted result without another fetch.

The Feeds owner runs its jobs inline on a stand-in manager, its deadlines are recorded (never scheduled on the real
ThreadManager), its clock is injected, and its source is a counting stand-in: no network, no profile.
"""
from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.quick.widgets.work_suspension import ProviderWorkSuspension
from tests.test_feed_runtime import _Consumer, _Manager, _Source, _config, _result, _no_real_artwork_io  # noqa: F401
from widgets import feed_runtime
from widgets.feed_runtime import FeedRuntimeConfig, FeedRuntimeLease

ROOT = Path(__file__).resolve().parents[1]
#: The provider-backed families whose service stop and start are reusable dormancy edges.
SUSPENDED_FAMILIES = ("weather", "gmail", "feeds", "reddit", "games_you_follow", "friend_pulse", "system_stats",
                      "abandonment_issues", "achievement_pulse")
#: The attribute holding a model's runtime service, where it is not ``_runtime_service``.
_SERVICE_ATTR = {"achievement_pulse": "_achievement_runtime_service"}


class _Service:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def stop(self) -> None:
        self.calls.append("stop")

    def start(self) -> bool:
        self.calls.append("start")
        return True


def test_the_edge_stops_an_active_service_once_and_starts_only_what_it_stopped():
    service, suspension = _Service(), ProviderWorkSuspension("Test")
    assert suspension.apply(True, service, active=True) is True
    assert suspension.apply(True, service, active=True) is False         # repeated edge: nothing
    assert suspension.apply(False, service, active=True) is True
    assert service.calls == ["stop", "start"]
    # A model not yet active (bound under the cover, activated later) is not stopped, so nothing is started.
    idle = _Service()
    suspension = ProviderWorkSuspension("Test")
    suspension.apply(True, idle, active=False)
    suspension.apply(False, idle, active=True)
    assert idle.calls == []
    # A model retired while suspended is not started again.
    retired = _Service()
    suspension = ProviderWorkSuspension("Test")
    suspension.apply(True, retired, active=True)
    suspension.apply(False, retired, active=False)
    assert retired.calls == ["stop"]


@pytest.fixture
def feeds(monkeypatch):
    """Two consumers (two displays) of one Feeds source on the real shared owner, with a hand clock."""
    clock = SimpleNamespace(now=1_000_000.0)
    source = _Source(_result(now=clock.now))

    def source_for(_owner, state):
        state.source = source
        return source

    monkeypatch.setattr(feed_runtime._FeedFamilyOwner, "_source_for", source_for)
    defaults = dict(feed_runtime._FeedFamilyOwner.__init__.__kwdefaults__)
    defaults["now"] = lambda: clock.now
    monkeypatch.setattr(feed_runtime._FeedFamilyOwner.__init__, "__kwdefaults__", defaults)
    deadlines: list = []

    def schedule(delay_ms, callback):
        deadlines.append((delay_ms, callback))
        return lambda: None

    manager = _Manager()
    config = FeedRuntimeConfig.from_custom(_config(), 15)
    leases = [FeedRuntimeLease(config=config, generation=31, manager=manager, ui_dispatch=lambda fn: fn(),
                               schedule=schedule, task_priority=0) for _ in range(2)]
    for lease in leases:
        lease.attach_consumer(_Consumer(31))
        assert lease.start() is True
    owner = leases[0]._owner
    assert owner is leases[1]._owner and source.cache_calls == 1 and source.refresh_calls == 0
    yield SimpleNamespace(clock=clock, source=source, leases=leases, owner=owner, deadlines=deadlines,
                          suspensions=[ProviderWorkSuspension("Feeds") for _ in leases])
    for lease in leases:
        lease.retire()


def _fire(deadlines) -> None:
    for _delay, callback in list(deadlines):
        callback()


def test_a_shared_provider_keeps_its_cadence_while_one_consumer_is_unsuspended(feeds):
    first, second = feeds.leases
    feeds.suspensions[0].apply(True, first, active=True)
    assert set(feeds.owner._active) == {second} and feeds.owner._deadline_cancel is not None
    feeds.clock.now += 16 * 60
    _fire(feeds.deadlines)                                   # the uncovered display's cadence runs
    assert feeds.source.refresh_calls == 1


def test_every_consumer_suspended_fetches_nothing_and_resume_refreshes_once(feeds):
    for suspension, lease in zip(feeds.suspensions, feeds.leases):
        suspension.apply(True, lease, active=True)
    assert not feeds.owner._active and feeds.owner._deadline_cancel is None
    feeds.clock.now += 3 * 60 * 60                           # hours of missed cadence
    _fire(feeds.deadlines)                                   # a stale deadline is token-fenced
    assert feeds.source.refresh_calls == 0
    feeds.suspensions[0].apply(False, feeds.leases[0], active=True)
    assert feeds.source.refresh_calls == 1                   # one refresh, not one per missed cadence
    feeds.suspensions[1].apply(False, feeds.leases[1], active=True)
    assert feeds.source.refresh_calls == 1                   # the second consumer joins the accepted result
    assert feeds.source.cache_calls == 1


def test_negative_control_a_resume_before_anything_fell_due_fetches_nothing(feeds):
    for suspension, lease in zip(feeds.suspensions, feeds.leases):
        suspension.apply(True, lease, active=True)
    feeds.clock.now += 60
    for suspension, lease in zip(feeds.suspensions, feeds.leases):
        suspension.apply(False, lease, active=True)
    assert feeds.source.refresh_calls == 0 and feeds.owner._deadline_cancel is not None


def test_negative_control_without_the_suspension_the_cadence_fetches_while_nobody_sees_it(feeds):
    feeds.clock.now += 16 * 60
    _fire(feeds.deadlines)
    assert feeds.source.refresh_calls == 1


@pytest.mark.parametrize("family", SUSPENDED_FAMILIES)
def test_each_provider_backed_family_binds_its_model_to_the_suspension_edge(family):
    """The family's retained presentation is a ``RetainedCard``, which binds ``set_presentation_covered`` of its model
    (tests/test_card_scaffold.py), and the model hands its own runtime service to ``ProviderWorkSuspension``."""
    tree = ast.parse((ROOT / "rendering" / "quick" / "widgets" / f"{family}.py").read_text(encoding="utf-8"))
    binds = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
             and any(ast.unparse(base).startswith(("RetainedCard[", "InteractiveCard[")) for base in node.bases)]
    methods = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
               and node.name == "set_presentation_covered"
               and f"self._work_suspension.apply(covered, self.{_SERVICE_ATTR.get(family, '_runtime_service')}" in ast.unparse(node)]
    assert len(binds) == 1 and len(methods) == 1
