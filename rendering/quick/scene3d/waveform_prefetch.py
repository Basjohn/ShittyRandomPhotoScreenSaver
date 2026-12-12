"""Step 6: Waveform's shipped floor maps decoded ahead of their send, in one reservation (standard library only, so the
GUI thread's whole cost at the activation request is the reservation itself: ``waveform_plan`` and the scene module
cost ~0.2 s cold and are imported on the pool).

The ``Future`` protocol settles who decodes. The request reserves (:func:`reserve`, GUI thread); the pool fills
(:func:`fill`) unless the reservation was cancelled first; the send takes it (:func:`take`): one not yet started is
cancelled and the send decodes itself (never waiting behind the pool's queue), one running is waited for, one done is
used when its key is the send's floor. So the maps are never decoded twice and a reservation is never filled after its
send (audit 8 Dec, M2). :func:`discard` drops an untaken one when its request is superseded, settles or its owner
retires (M1): an untaken reservation never outlives its request.

Plan 13.2t (12 Dec): the maps are prepared before their first send and kept only while a Waveform consumer exists.
A consumer is a native item holding Waveform's resources (``native_route._ModeContent``: the active mode on a display,
the Studio's preview): it :func:`acquire`s before its send and :func:`release`s when its program changes to another
mode, its route binds another content, or it closes (a retired owner, the Studio closing). While one exists the send's
decode is kept (:func:`remember`, one entry: the shipped floor's key and maps, ~25 MB) and every later send takes it
(:func:`prepared`) with no decode. The last release drops the maps; the next activation request prepares them again on
the pool (``native_route.prepare_mode``). Without a consumer nothing is kept (a Python-renderer decode, a dropped
request). The owner starts the first mode's preparation at its configuration, on either engine path. The GUI path
decodes only when no preparation was started, or it had not started when the send came (the send never waits behind
the pool's queue); a texture lost with the maps gone decodes there too (rare, and the decode is then kept).

The shader-pack cache (``native_route._shader_pack``) is per process and small: the 35-odd Waveform packs, 592 KB of
``.qsb`` bytes in all (measured 12 Dec); it holds no pixels.
"""
from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any, Callable

_LOCK = threading.Lock()
_RESERVED: Future | None = None     # its result: (the maps' key, the decoded maps)
_PREPARED: tuple[Any, dict] | None = None    # the finished decode, kept while a consumer exists (plan 13.2t)
_CONSUMERS = 0                                # native items holding Waveform's resources


def acquire() -> None:
    """A consumer begins (before its send)."""
    global _CONSUMERS
    with _LOCK:
        _CONSUMERS += 1


def release() -> None:
    """A consumer ends; the last one drops the kept maps."""
    global _CONSUMERS, _PREPARED
    with _LOCK:
        _CONSUMERS = max(0, _CONSUMERS - 1)
        if _CONSUMERS == 0:
            _PREPARED = None


def consumers() -> int:
    with _LOCK:
        return _CONSUMERS


def prepared(key: Any) -> dict | None:
    """The kept maps when they are of ``key`` (the shipped floor's), else None."""
    with _LOCK:
        held = _PREPARED
    return held[1] if held is not None and held[0] == key else None


def remember(key: Any, maps: dict) -> None:
    """Keep ``maps`` as the prepared decode while a consumer exists (the one entry: a different floor replaces it)."""
    global _PREPARED
    with _LOCK:
        if _CONSUMERS > 0:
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
        future.set_result(decode())       # kept by the send that takes it (a consumer), never by a dropped request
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
