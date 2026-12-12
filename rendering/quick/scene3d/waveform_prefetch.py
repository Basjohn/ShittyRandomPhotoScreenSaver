"""Step 6: Waveform's shipped floor maps decoded ahead of their send, in one reservation (standard library only, so the
GUI thread's whole cost at the activation request is the reservation itself: ``waveform_plan`` and the scene module
cost ~0.2 s cold and are imported on the pool).

The ``Future`` protocol settles who decodes. The request reserves (:func:`reserve`, GUI thread); the pool fills
(:func:`fill`) unless the reservation was cancelled first; the send takes it (:func:`take`): one not yet started is
cancelled and the send decodes itself (never waiting behind the pool's queue), one running is waited for, one done is
used when its key is the send's floor. So the maps are never decoded twice and a reservation is never filled after its
send (audit 8 Dec, M2). :func:`discard` drops an untaken one when its request is superseded, settles or its owner
retires (M1): an untaken reservation never outlives its request.

Plan 13.2t (12 Dec): the maps are prepared ONCE PER PROCESS. A finished decode (the pool's fill, or a send's own) is
remembered (:func:`remember`, one entry: the shipped floor's key and maps, ~25 MB) and every later send takes it
(:func:`prepared`) without decoding, whatever became of the request that started it: a fill that finished after its
request was dropped is kept, not wasted, so the next send never repeats it on the GUI thread. The GUI path therefore
decodes only when no preparation was ever started or it had not started when the send came (the send never waits
behind the pool's queue). The owner starts the preparation as early as it knows the mode (``native_route.prepare_mode``
at an activation request, and at its first configuration when Waveform is already the mode).
"""
from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any, Callable

_LOCK = threading.Lock()
_RESERVED: Future | None = None     # its result: (the maps' key, the decoded maps)
_PREPARED: tuple[Any, dict] | None = None    # the finished decode, kept for the process (plan 13.2t)


def prepared(key: Any) -> dict | None:
    """The kept maps when they are of ``key`` (the shipped floor's), else None."""
    with _LOCK:
        held = _PREPARED
    return held[1] if held is not None and held[0] == key else None


def remember(key: Any, maps: dict) -> None:
    """Keep ``maps`` as the process's prepared decode (the one entry: a different floor replaces it)."""
    global _PREPARED
    with _LOCK:
        _PREPARED = (key, maps)


def reserve() -> Future | None:
    """The shipped floor's decode, reserved for :func:`fill`; None when one is already reserved or the maps are already
    kept (a second request never decodes the maps again)."""
    global _RESERVED
    with _LOCK:
        if _RESERVED is not None or _PREPARED is not None:
            return None                   # one pending, or the process already holds the maps (plan 13.2t)
        _RESERVED = Future()
        return _RESERVED


def fill(future: Future, decode: Callable[[], tuple[Any, dict]]) -> None:
    """Run ``decode`` (returning ``(key, maps)``) into a reservation in the calling (pool) thread, unless the send or a
    discard cancelled it first."""
    if not future.set_running_or_notify_cancel():
        return
    try:
        key, maps = decode()
        remember(key, maps)               # kept even if its request was dropped meanwhile: never decoded again
        future.set_result((key, maps))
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
