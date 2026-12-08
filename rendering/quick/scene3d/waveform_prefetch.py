"""Step 6: Waveform's shipped floor maps decoded ahead of their send, in one reservation (standard library only, so the
GUI thread's whole cost at the activation request is the reservation itself: ``waveform_plan`` and the scene module
cost ~0.2 s cold and are imported on the pool).

The ``Future`` protocol settles who decodes. The request reserves (:func:`reserve`, GUI thread); the pool fills
(:func:`fill`) unless the reservation was cancelled first; the send takes it (:func:`take`): one not yet started is
cancelled and the send decodes itself (never waiting behind the pool's queue), one running is waited for, one done is
used when its key is the send's floor. So the maps are never decoded twice and a reservation is never filled after its
send (audit 8 Dec, M2). :func:`discard` drops an untaken one when its request is superseded, settles or its owner
retires (M1): nothing decoded outlives its request.
"""
from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any, Callable

_LOCK = threading.Lock()
_RESERVED: Future | None = None     # its result: (the maps' key, the decoded maps)


def reserve() -> Future | None:
    """The shipped floor's decode, reserved for :func:`fill`; None when one is already reserved (a second request never
    decodes the maps again)."""
    global _RESERVED
    with _LOCK:
        if _RESERVED is not None:
            return None
        _RESERVED = Future()
        return _RESERVED


def fill(future: Future, decode: Callable[[], tuple[Any, dict]]) -> None:
    """Run ``decode`` (returning ``(key, maps)``) into a reservation in the calling (pool) thread, unless the send or a
    discard cancelled it first."""
    if not future.set_running_or_notify_cancel():
        return
    try:
        future.set_result(decode())
    except BaseException as exc:       # the taker raises it, as its own decode would
        future.set_exception(exc)


def take() -> Future | None:
    """The reservation, removed (the send's: at most one taker)."""
    global _RESERVED
    with _LOCK:
        future, _RESERVED = _RESERVED, None
    return future


def discard() -> None:
    """Drop an untaken reservation: a pending one never runs, a running one finishes into a future nobody holds."""
    future = take()
    if future is not None:
        future.cancel()


def pending() -> bool:
    with _LOCK:
        return _RESERVED is not None
