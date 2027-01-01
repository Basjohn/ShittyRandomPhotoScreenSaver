"""One owner per display generation, and each card's lease on it.

A service that several displays show (Media, Gmail, the system's volume ...) has one owner per display generation: it
holds the source, the timer and the accepted state. Every display's card has a lease, which finds or makes the owner,
starts and stops its share, and hands the card what the owner publishes. The last lease that leaves ends the owner.
Media's owner is the app's and no generation's (``per_generation``): displays may come and go while someone listens.

A service writes an owner (``SharedRuntimeOwner``: its name, its ``owners``, and what it does on ``activate``,
``deactivate`` and ``retire``) and a lease (``RuntimeLease``: which owner, which two methods of the card, and its own
commands). What must go on with nobody listening is an application service instead (``core/application_services.py``).
"""
from __future__ import annotations

import weakref
from collections.abc import Callable, Iterator
from typing import Any, Generic, Protocol, TypeVar

from core.logging.logger import get_logger


class SharedRuntimeOwner:
    """What every owner shares: who holds a lease, who is active, and that they belong together."""

    #: What messages call the service; the log's tag is made of it.
    name: str
    #: The living owners of the service, ``SharedOwners()``.
    owners: SharedOwners
    #: False: one owner for the app (for its ThreadManager), which goes on while displays are replaced under a lease that
    #: stays. None of its work may carry a display generation then: the end of those displays would throw it away.
    per_generation = True

    def __init__(self, *, thread_manager: Any, runtime_generation: Any) -> None:
        self._thread_manager = thread_manager
        self._runtime_generation = runtime_generation
        self._leases: weakref.WeakSet[Any] = weakref.WeakSet()
        self._active_leases: weakref.WeakSet[Any] = weakref.WeakSet()
        self._running = False
        self._retired = False

    def is_running(self) -> bool:
        return self._running and not self._retired

    def is_retired(self) -> bool:
        return self._retired

    def active_consumer_count(self) -> int:
        return sum(1 for lease in list(self._active_leases) if lease._consumer_alive())

    def attached_consumer_count(self) -> int:
        return sum(1 for lease in list(self._leases) if lease._consumer_alive())

    def attach(self, lease: Any) -> None:
        if self._retired:
            raise RuntimeError(f"cannot attach to a retired {self.name} owner")
        self.join_thread_manager(lease._thread_manager)
        if (self._runtime_generation is not None and lease.runtime_generation is not None
                and lease.runtime_generation != self._runtime_generation):
            raise RuntimeError(f"shared {self.name} runtime generation mismatch")
        self._leases.add(lease)

    def join_thread_manager(self, thread_manager: Any) -> None:
        """The owner works on the first ThreadManager a lease brings; all its leases must use that one."""
        if self._thread_manager is None:
            self._thread_manager = thread_manager
        elif thread_manager is not None and thread_manager is not self._thread_manager:
            raise RuntimeError(f"shared {self.name} leases must use one ThreadManager")

    def admit_waiting(self) -> None:
        """The owner runs: each lease that had asked while it could not start joins now, if its consumer still listens.
        Whoever starts the owner, nobody asks twice and nothing polls."""
        for lease in list(self._leases):
            if lease._waits and lease._consumer_alive():
                lease.start()

    def detach(self, lease: Any) -> None:
        self.deactivate(lease)
        self._leases.discard(lease)
        if not list(self._leases):
            self.retire()

    def end_active_leases(self) -> None:
        """The owner ended by itself, on an error: no lease runs any more. Each may start again, and all that still
        listen join when one does (``admit_waiting``)."""
        for lease in list(self._active_leases):
            lease._running, lease._waits = False, True
        self._active_leases.clear()

    def current_snapshot(self) -> Any:
        """What a card that joins now is shown, or None before anything was accepted."""
        raise NotImplementedError

    def activate(self, lease: Any) -> bool:
        """Count *lease* as active, start with the first one, hand it the current state. False: it did not start."""
        raise NotImplementedError

    def deactivate(self, lease: Any) -> None:
        """Stop with the last active lease."""
        raise NotImplementedError

    def retire(self) -> None:
        """End for good and leave ``owners``; in which order is the service's own matter."""
        raise NotImplementedError


class _Retirable(Protocol):
    def is_retired(self) -> bool: ...

    def retire(self) -> None: ...


HeldT = TypeVar("HeldT", bound=_Retirable)
OwnerT = TypeVar("OwnerT", bound=SharedRuntimeOwner)


class SharedOwners(Generic[HeldT]):
    """The living owners of one service, at most one per display generation (``per_generation``: or one for the app).

    Feeds and Games You Follow use only this: their leases find the owner when they start, not when a card attaches.
    """

    def __init__(self) -> None:
        self._owners: dict[tuple[str, object], HeldT] = {}

    def __len__(self) -> int:
        return len(self._owners)

    def __iter__(self) -> Iterator[HeldT]:
        return iter(tuple(self._owners.values()))

    def join(self, runtime_generation: Any, thread_manager: Any, make: Callable[[], HeldT]) -> tuple[HeldT, bool]:
        """The owner of this generation, and whether it was made just now. Without a generation (the app's own owner,
        tests, previews) the ThreadManager stands for it."""
        key = (("runtime", runtime_generation) if runtime_generation is not None
               else ("thread_manager", id(thread_manager)))
        owner = self._owners.get(key)
        if owner is not None and not owner.is_retired():
            return owner, False
        owner = self._owners[key] = make()
        return owner, True

    def drop(self, owner: HeldT) -> None:
        """Forget *owner*, and never a younger one that stands in its place."""
        for key, held in tuple(self._owners.items()):
            if held is owner:
                del self._owners[key]

    def retire_all_for_tests(self) -> None:
        for owner in self:
            owner.retire()
        self._owners.clear()


class RuntimeLease(Generic[OwnerT]):
    """One display's share in the owner its generation, or the app, has of a service."""

    #: The service's owner.
    owner_type: type[OwnerT]
    #: The card's method that says whether it still shows something.
    consumer_probe: str
    #: The card's method that takes a snapshot; a service whose card takes more writes its ``_deliver_snapshot``.
    consumer_sink: str
    #: What messages call the consumer.
    consumer_name = "card"

    def __init__(self, *, runtime_generation: Any = None) -> None:
        self._runtime_generation = runtime_generation
        self._thread_manager: Any = None
        self._consumer_ref: weakref.ReferenceType | None = None
        self._owner: OwnerT | None = None
        self._running = False
        self._waits = False                 # asked to start while the owner could not (``admit_waiting``)
        self._retired = False

    def _make_owner(self) -> OwnerT:
        """A new owner with this lease's generation and ThreadManager."""
        raise NotImplementedError

    @property
    def runtime_generation(self) -> Any:
        return self._runtime_generation

    @property
    def shared_owner(self) -> OwnerT | None:
        return self._owner

    def current_snapshot(self) -> Any:
        return self._owner.current_snapshot() if self._owner is not None else None

    def is_running(self) -> bool:
        return bool(self._running and not self._retired and self._owner is not None and self._owner.is_running())

    def is_retired(self) -> bool:
        return self._retired

    def set_thread_manager(self, thread_manager: Any) -> None:
        self._thread_manager = thread_manager
        if self._owner is not None:
            self._owner.join_thread_manager(thread_manager)

    def attach_consumer(self, consumer: Any) -> None:
        """Serve *consumer* until it leaves, through the owner of the generation it belongs to."""
        name = self.owner_type.name
        if self._retired:
            raise RuntimeError(f"cannot attach a consumer to a retired {name} lease")
        current = self._consumer()
        if current is not None and current is not consumer:
            raise RuntimeError(f"{name} lease already belongs to another consumer")
        if self._owner is not None:
            if current is consumer:
                return
            raise RuntimeError(f"{name} lease already has an owner")
        generation = getattr(consumer, "_runtime_generation", None)
        if generation is not None:
            self._runtime_generation = generation
        if self._thread_manager is None:
            self._thread_manager = getattr(consumer, "_thread_manager", None)
        shared_by = self._runtime_generation if self.owner_type.per_generation else None
        if shared_by is None and self._thread_manager is None:
            raise RuntimeError(f"shared {name} lease requires runtime generation or ThreadManager")
        owner, made = self.owner_type.owners.join(shared_by, self._thread_manager, self._make_owner)
        self._consumer_ref = weakref.ref(consumer)
        try:
            owner.attach(self)
        except Exception:
            self._consumer_ref = None
            if made:
                owner.retire()
            raise
        self._owner = owner

    def detach_consumer(self, consumer: Any = None) -> None:
        if consumer is not None and self._consumer() is not consumer:
            return
        if self._owner is not None:
            self._owner.detach(self)
        self._owner = None
        self._consumer_ref = None
        self._running = self._waits = False

    def start(self) -> bool:
        """Begin to be told. False: the owner did not start; the lease waits, and joins when it starts for another."""
        owner = self._owner
        if self._retired or owner is None:
            return False
        if self._running:
            return True
        # Before the owner activates: it hands a joining lease the current state from inside ``activate``.
        self._running = True
        try:
            self._running = bool(owner.activate(self))
        except Exception:
            self._log_error("Lease activation failed closed")
            self._running = False
        self._waits = not self._running
        if self._running:
            owner.admit_waiting()
        return self._running

    def stop(self) -> None:
        self._waits = False
        if not self._running:
            return
        self._running = False
        if self._owner is not None:
            self._owner.deactivate(self)

    def retire(self) -> None:
        if self._retired:
            return
        self._retired = True
        self.detach_consumer()
        self._thread_manager = None

    def _consumer(self) -> Any:
        return self._consumer_ref() if self._consumer_ref is not None else None

    def _consumer_alive(self) -> bool:
        consumer = self._consumer()
        if consumer is None:
            return False
        try:
            return bool(getattr(consumer, self.consumer_probe)())
        except Exception:
            return False

    def _deliver_snapshot(self, snapshot: Any) -> None:
        self._deliver(lambda card: getattr(card, self.consumer_sink)(snapshot))

    def _deliver(self, tell: Callable[[Any], object]) -> None:
        """*tell* the card something, while the lease runs and the card shows something."""
        consumer = self._consumer()
        if not self._running or consumer is None or not self._consumer_alive():
            return
        try:
            tell(consumer)
        except Exception:
            # The card stays as it was (busy, for one) and the owner goes on for the others: never quiet.
            self._log_error(f"Delivery to the {self.consumer_name} failed")

    def _log_error(self, message: str) -> None:
        """An error with its traceback, in the service's own log and under its own tag."""
        tag = self.owner_type.name.upper().replace(" ", "_")
        get_logger(type(self).__module__).error("[%s_RUNTIME] %s", tag, message, exc_info=True)
