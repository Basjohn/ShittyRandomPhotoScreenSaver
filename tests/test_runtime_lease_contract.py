"""What every shared widget service promises its cards: one owner per display generation (Media: one for the app), and a
lease per card.

The six services run here as they are, over fakes for their source, their threads and their timers. What one of them
does with its own state is in its own test file.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread

from core.media.audio_event_session import AudioEventState
from core.threading.manager import ThreadManager
from widgets import (
    friend_pulse_runtime,
    gmail_runtime,
    media_runtime,
    media_volume_runtime,
    system_mute_runtime,
    system_stats_runtime,
)
from widgets.runtime_lease import SharedOwners


class _Timer:
    active = True

    def isActive(self):
        return self.active

    def thread(self):
        return QThread.currentThread()

    def stop(self):
        self.active = False

    def deleteLater(self):
        self.active = False


class _Threads:
    """Takes every task and runs none."""

    def schedule_recurring(self, _interval, _callback, **_kwargs):
        return _Timer()

    def submit_io_task(self, *_args, **_kwargs):
        return "task"


class _AudioBackend:
    def start(self, callback):
        callback(AudioEventState(1, True, 0.5, False, 0, "initial"))
        return True

    def stop(self):
        pass


class _VolumeController:
    def is_available(self):
        return True

    def configure_volume_target(self, _provider, _source=""):
        return True


class _MediaController:
    def supports_event_observation(self):
        return False

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: None


def _family(name, module, service, owner_count, reset, probe, sink):
    return pytest.param(SimpleNamespace(module=module, service=service, owner_count=owner_count, reset=reset,
                                        probe=probe, sink=sink), id=name)


FAMILIES = [
    _family("mute", system_mute_runtime,
            lambda: system_mute_runtime.SystemMuteRuntimeService(backend_factory=_AudioBackend),
            "shared_system_mute_owner_count", "reset_shared_system_mute_runtime_for_tests",
            "is_system_mute_consumer_alive", "on_system_mute_runtime_snapshot"),
    _family("volume", media_volume_runtime,
            lambda: media_volume_runtime.MediaVolumeRuntimeService(controller_factory=lambda _name: _VolumeController()),
            "shared_media_volume_owner_count", "reset_shared_media_volume_runtime_for_tests",
            "is_media_volume_consumer_alive", "on_media_volume_runtime_snapshot"),
    _family("media", media_runtime,
            lambda: media_runtime.MediaRuntimeService(controller_factory=lambda **_kwargs: _MediaController()),
            "shared_media_owner_count", "reset_shared_media_runtime_for_tests",
            "is_media_consumer_alive", "on_media_runtime_snapshot"),
    _family("gmail", gmail_runtime, lambda: gmail_runtime.GmailRuntimeService(),
            "shared_gmail_owner_count", "reset_shared_gmail_runtime_for_tests",
            "is_gmail_consumer_alive", "on_gmail_runtime_snapshot"),
    _family("friends", friend_pulse_runtime,
            lambda: friend_pulse_runtime.FriendPulseRuntimeService(scheduler=lambda *_args: None),
            "shared_friend_pulse_owner_count", "reset_shared_friend_pulse_runtime_for_tests",
            "is_friend_pulse_consumer_alive", "on_friend_pulse_runtime_snapshot"),
    _family("stats", system_stats_runtime,
            lambda: system_stats_runtime.SystemStatsRuntimeService(source_factory=object, schedule=lambda *_args: None),
            "shared_system_stats_owner_count", "reset_shared_system_stats_runtime_for_tests",
            "is_system_stats_consumer_alive", "on_system_stats_runtime_snapshot"),
]


@pytest.fixture(params=FAMILIES)
def family(request, monkeypatch):
    backend = SimpleNamespace(is_initialized=True, is_authenticated=False, ensure_initialized=lambda *_args: True)
    monkeypatch.setattr(gmail_runtime.GmailBackend, "instance", classmethod(lambda _cls: backend))
    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda *_args, **_kwargs: None))
    chosen = request.param
    count, reset = (getattr(chosen.module, name) for name in (chosen.owner_count, chosen.reset))
    reset()
    yield SimpleNamespace(service=chosen.service, owners=count, probe=chosen.probe, sink=chosen.sink,
                          per_generation=chosen.service().owner_type.per_generation)
    reset()
    assert count() == 0


def _card(family, *, generation=7, threads=None):
    """A card as the service sees it: whose it is, whether it shows something, and what it was told."""
    told = []
    card = type("Card", (), {})()
    card._runtime_generation, card._thread_manager = generation, threads
    card.told = told
    setattr(card, family.probe, lambda: True)
    setattr(card, family.sink, lambda *values: told.append(values[0]))
    return card


def _lease(family, card, threads):
    service = family.service()
    service.set_thread_manager(threads)
    service.attach_consumer(card)
    return service


def test_the_cards_of_one_generation_share_an_owner_and_the_last_to_leave_ends_it(family):
    threads = _Threads()
    cards = [_card(family), _card(family)]
    first, second = (_lease(family, card, threads) for card in cards)
    owner = first.shared_owner
    assert owner is second.shared_owner and family.owners() == 1
    assert first.start() and second.start()

    first.retire()

    assert first.is_retired() and not first.is_running() and first.shared_owner is None
    assert owner.is_running() and second.is_running() and family.owners() == 1

    second.retire()

    assert owner.is_retired() and not owner.is_running() and family.owners() == 0


def test_a_rebuild_of_the_displays_gets_an_owner_of_its_own_and_media_goes_on(family):
    """Settings and CUSTOM replace every display under a new generation, on the same threads."""
    threads = _Threads()
    old_card, new_card = _card(family, generation=0), _card(family, generation=1)
    old = _lease(family, old_card, threads)
    old_owner = old.shared_owner
    assert old.start()

    new = _lease(family, new_card, threads)
    assert (new.shared_owner is not old_owner) is family.per_generation
    assert family.owners() == 1 + family.per_generation
    old.retire()

    assert old_owner.is_retired() is family.per_generation and family.owners() == 1
    assert new.start() and new.is_running()


def test_only_medias_owner_belongs_to_no_generation():
    """Another one must first lose every display generation its work carries (``SharedRuntimeOwner.per_generation``)."""
    assert [each.id for each in FAMILIES if not each.values[0].service().owner_type.per_generation] == ["media"]


def test_the_same_generation_built_again_does_not_meet_its_retired_owner(family):
    threads, card = _Threads(), _card(family)
    first = _lease(family, card, threads)
    owner = first.shared_owner
    first.retire()

    again = _lease(family, card, threads)

    assert again.shared_owner is not owner and not again.shared_owner.is_retired()
    assert again.start()


def test_a_stopped_card_holds_its_owner_and_starts_again(family):
    """The cover of a display, and a pause, stop a lease and start it again: nothing is retired."""
    threads, cards = _Threads(), (_card(family), _card(family))
    first, second = (_lease(family, card, threads) for card in cards)
    owner = first.shared_owner
    assert first.start() and second.start()

    first.stop()
    assert not first.is_running() and second.is_running() and owner.is_running()
    second.stop()
    second.stop()
    assert not owner.is_running() and not owner.is_retired() and family.owners() == 1

    assert second.start() and owner.is_running()
    assert second.start() and second.shared_owner is owner


def test_a_lease_that_is_not_attached_or_is_retired_does_not_start(family):
    service = family.service()
    assert service.start() is False and service.is_running() is False
    assert service.current_snapshot() is None

    service.retire()
    service.retire()

    assert service.start() is False
    with pytest.raises(RuntimeError):
        service.attach_consumer(_card(family))
    assert family.owners() == 0


def test_a_lease_serves_one_card_until_that_card_leaves(family):
    threads, card, other = _Threads(), _card(family), _card(family)
    service = _lease(family, card, threads)
    owner = service.shared_owner
    service.attach_consumer(card)
    assert service.shared_owner is owner and family.owners() == 1
    with pytest.raises(RuntimeError):
        service.attach_consumer(other)

    service.detach_consumer(other)
    assert service.shared_owner is owner
    service.detach_consumer(card)
    assert service.shared_owner is None and family.owners() == 0

    service.attach_consumer(other)
    assert service.start()


def test_a_lease_whose_card_died_takes_no_other_card(family):
    threads, card = _Threads(), _card(family)
    service = _lease(family, card, threads)
    del card
    with pytest.raises(RuntimeError):
        service.attach_consumer(_card(family))


def test_a_card_with_neither_generation_nor_threads_is_refused_whole(family):
    service, card, threads = family.service(), _card(family, generation=None), _Threads()
    with pytest.raises(RuntimeError):
        service.attach_consumer(card)
    assert service.shared_owner is None and family.owners() == 0

    # Refused means as before: the lease takes the next card.
    other = _card(family, threads=threads)
    service.attach_consumer(other)
    assert service.start()


def test_without_a_generation_the_threads_say_who_shares(family):
    threads, elsewhere = _Threads(), _Threads()
    cards = [_card(family, generation=None) for _ in range(3)]
    here, too, other = (_lease(family, card, on) for card, on in zip(cards, (threads, threads, elsewhere)))
    assert here.shared_owner is too.shared_owner
    assert other.shared_owner is not here.shared_owner and family.owners() == 2


def test_the_cards_of_one_generation_must_use_the_same_threads(family):
    threads, cards = _Threads(), (_card(family), _card(family))
    service = _lease(family, cards[0], threads)
    refused = family.service()
    refused.set_thread_manager(_Threads())
    if family.per_generation:
        with pytest.raises(RuntimeError):
            refused.attach_consumer(cards[1])
    else:                       # other threads are another app, which has an owner of its own
        refused.attach_consumer(cards[1])
        assert refused.shared_owner is not service.shared_owner
        refused.detach_consumer()
    with pytest.raises(RuntimeError):
        service.set_thread_manager(_Threads())
    service.set_thread_manager(threads)
    assert family.owners() == 1 and service.start()

    # The refused lease holds nothing of that card: with the right threads it takes another.
    third = _card(family)
    refused.set_thread_manager(threads)
    refused.attach_consumer(third)
    assert refused.start() and refused.shared_owner is service.shared_owner


def test_a_card_that_shows_nothing_or_was_stopped_is_told_nothing(family):
    threads, card = _Threads(), _card(family)
    service = _lease(family, card, threads)
    alive = getattr(card, family.probe)
    setattr(card, family.probe, lambda: False)
    assert service.start()
    assert card.told == []

    setattr(card, family.probe, lambda: 1 / 0)
    service.stop()
    assert service.start()
    assert card.told == []

    setattr(card, family.probe, alive)
    service.stop()
    # The owner may still be telling its cards when one of them stops this lease.
    service._deliver_snapshot(SimpleNamespace(entries=(), status=None))
    service.retire()
    assert card.told == []


def test_who_asked_before_the_owner_could_start_joins_when_it_starts_for_another(family, monkeypatch):
    """The Visualizer asked once and stood still for good when the Media runtime could not start just then."""
    threads, cards = _Threads(), [_card(family) for _ in range(5)]
    waits, stopped, silent, left, starts = leases = [_lease(family, card, threads) for card in cards]
    owner = waits.shared_owner
    with monkeypatch.context() as broken:
        broken.setattr(owner, "activate", lambda _lease: False)
        assert not any(lease.start() for lease in leases)
    stopped.stop()
    setattr(cards[2], family.probe, lambda: False)
    left.detach_consumer(cards[3])

    assert starts.start()

    assert waits.is_running() and starts.is_running()
    assert not stopped.is_running() and not silent.is_running() and not left.is_running()


def test_an_owner_that_ended_by_itself_takes_all_its_cards_back_when_one_starts_it(family):
    threads, cards = _Threads(), (_card(family), _card(family))
    first, second = (_lease(family, card, threads) for card in cards)
    assert first.start() and second.start()
    first.shared_owner.end_active_leases()
    assert not first.is_running() and not second.is_running()

    assert first.start()

    assert second.is_running()


def test_a_card_that_fails_is_an_error_in_the_log_and_nobody_elses_matter(family, caplog):
    """The card stays as it was (Gmail's stuck on busy, 7 November): that is never quiet."""
    threads, cards = _Threads(), (_card(family), _card(family))
    first, second = (_lease(family, card, threads) for card in cards)
    state = SimpleNamespace(entries=(), status=None)
    assert first.start() and second.start()
    cards[1].told.clear()
    caplog.clear()

    def fails(*_values):
        raise RuntimeError("card failed")

    setattr(cards[0], family.sink, fails)
    for lease in (first, second):
        lease._deliver_snapshot(state)

    assert [record.levelname for record in caplog.records] == ["ERROR"]
    assert cards[1].told == [state] and first.is_running()


def test_an_owner_on_its_way_out_is_neither_found_nor_takes_the_younger_one_along():
    """A retiring owner ends its source first, and that may let a new card in before it leaves the registry."""

    class Owner:
        retired = False

        def is_retired(self):
            return self.retired

    owners = SharedOwners()
    old, made = owners.join(7, None, Owner)
    assert made and owners.join(7, None, Owner) == (old, False)
    old.retired = True

    younger, made = owners.join(7, None, Owner)
    assert made and younger is not old
    owners.drop(old)

    assert list(owners) == [younger] and owners.join(7, None, Owner) == (younger, False)
