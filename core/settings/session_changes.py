"""Which store keys a Settings session's close must act on.

The Dashboard keeps its display runtime alive while Settings is open (``engine/settings_session.py``). At close the
runtime is rebuilt only if a key changed that something outside the Settings window reads. The ``ui`` bucket is
dialog state (the remembered tab, the window geometry, bucket open/closed states, the Settings window's borders): it
is read by the Settings dialog, the Studio and onboarding only, and a search of ``engine``, ``rendering`` and
``widgets`` finds no runtime reader (two diagnostics record it). A new bucket enters this list only with the same
evidence; every other key counts, so an unknown key can only cause a rebuild, never skip one.
"""
from __future__ import annotations

import threading
from collections import deque
from collections.abc import Iterable

#: Top-level store keys that only dialog windows read. ``ui`` is the whole list today.
NO_RUNTIME_CONSUMER_ROOTS = frozenset({"ui"})
#: Members of the ``appearance`` root that draw nothing: the starred themes (the theme lists) and where the older
#: themes' backup is (read at load). The selection beside them is what the runtime draws, so the root counts.
NO_RUNTIME_CONSUMER_KEYS = frozenset({"appearance.favourites", "appearance.conversion"})

#: Leaves inside a structured change key that nothing outside the Settings window reads: ``{change key: leaf names}``.
#: The store names a structured root one level down (``widgets.global``), so the leaf is judged inside the net
#: comparison (``same_ignoring_inert_leaves``). ``widgets`` itself is not loosened; an unknown leaf still counts.
#: ``settings_opacity_adjust``: read only by the Settings theme and dialog (Live_Settings_L2_Readiness sec. 8, D1).
#: L7-a, family leaves with no runtime reader (audit 7 Dec): Gmail's ``account_slot`` and Reddit's ``exit_on_click``
#: (their Settings tabs and the layout slots only), the Clock's ``shared_tick`` (parsed into the settings model, read by
#: nothing) and the preferred sizes no card reads (Abandonment Issues and Achievement Pulse both, Friend Pulse's and
#: System Stats' height).
INERT_LEAVES = {
    "widgets.global": frozenset({"settings_opacity_adjust"}),
    "widgets.gmail": frozenset({"account_slot"}),
    "widgets.reddit": frozenset({"exit_on_click"}),
    "widgets.clock": frozenset({"shared_tick"}),
    "widgets.abandonment_issues": frozenset({"preferred_width", "preferred_height"}),
    "widgets.achievement_pulse": frozenset({"preferred_width", "preferred_height"}),
    "widgets.friend_pulse": frozenset({"preferred_height"}),
    "widgets.system_stats": frozenset({"preferred_height"}),
}

#: L7-a: keys read once at the process's start (the graphics backend and the surface format, before Qt exists; the worker
#: processes) or the engine's (the image cache's budget and concurrency, the prefetch depth, the queue's history). The
#: full rebuild applied none of them for their own sake: it re-reads the cache and the queue only when the sources
#: changed, as the in-place source rebuild at the close does (``engine_handlers.reinitialize_sources_in_place``: the
#: queue's history and the cache's budget and concurrency); ``workers.image.enabled`` is read again when a worker role
#: restarts, ``cache.prefetch_ahead`` only at the engine's start. So the Settings exit keeps the generation for them
#: (``engine.settings_live_apply``'s ``NEXT_START`` group) and the store holds them for the next start; the dialog says
#: so from this same set (L7-c: ``ui.settings_outside_effects``). Here, not in the engine, so the dialog reads it too.
NEXT_START_KEYS = frozenset({
    "display.render_backend_mode", "display.gl_depth_bits", "display.gl_stencil_bits", "display.prefer_triple_buffer",
    "workers.image.enabled", "workers.max_workers",
    "cache.max_items", "cache.max_memory_mb", "cache.max_concurrent", "cache.prefetch_ahead", "queue.history_size",
})

#: ``ui`` leaves that are user settings (the Settings theme group of Live_Settings_L2_Readiness sec. 2). Every other
#: ``ui`` leaf is the dialog's own view state (remembered tab, geometry, bucket open states): a session's revert writes
#: it back like any journaled key, but Revert Changes does not count it as a changed setting.
UI_USER_SETTINGS = frozenset({"ui.prepare_visualizers", "ui.settings_borders", "ui.window_motion.fade",
                              "ui.window_motion.slide", "ui.window_motion.slide_from"})

#: ``{derived key: its source}``: the manager writes the derived key from its source in the same write, so a changed
#: setting is counted once (the derived key only when its source did not change too).
DERIVED_KEYS = {"display.monitor_bindings": "display.show_on_monitors"}


def same_ignoring_inert_leaves(key: str, a, b) -> bool:
    """Whether two stored values of ``key`` are the same once its inert leaves are left out (strict equality)."""
    from core.settings.stored_values import same_stored_value
    inert = INERT_LEAVES.get(key)
    if inert and isinstance(a, dict) and isinstance(b, dict):
        a = {name: value for name, value in a.items() if name not in inert}
        b = {name: value for name, value in b.items() if name not in inert}
    return same_stored_value(a, b)


#: Reported to store observers when ``load()`` replaced the whole state: no exact keys exist, and the root has a runtime
#: consumer, so a session that sees it rebuilds.
STORE_RELOADED = "<store reloaded>"

class _Absent:
    """The value a store observer is given for a key that did not exist before the write."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "<absent>"

    def __copy__(self) -> "_Absent":
        return self

    def __deepcopy__(self, memo) -> "_Absent":
        return self

    def __reduce__(self) -> str:
        return "ABSENT"


#: ``previous[key]`` for a key the write created. Compare with ``is``.
ABSENT = _Absent()


class _Unreadable(_Absent):
    """What ``peek_store_key`` answers when the store cannot say what a key holds (never equal to a real value)."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "<unreadable>"

    def __reduce__(self) -> str:
        return "UNREADABLE"


#: ``peek_store_key`` for a store that cannot say. Not ``ABSENT``: a journal key that started absent must not look
#: unchanged just because the store went silent. Compare with ``is``.
UNREADABLE = _Unreadable()

_outside_lock = threading.Lock()
#: Bounded: a count of every note plus the latest reasons, so a long-lived process keeps nothing per note.
_outside_count = 0
_outside_recent: deque[str] = deque(maxlen=16)
#: The count at the latest note the Settings exit's renewal does not carry (a position, so it outlives the reasons).
_outside_last_not_carried = 0


def note_runtime_state_changed_outside_store(reason: str, *, renewal_carries: bool = False) -> None:
    """Say that state the runtime reads changed without a store write and has no identity a session could compare
    (a Visualizer preset file, the curated tree). An open Settings session treats any such note made after it opened as
    a rebuild, unless ``renewal_carries``: every reader of the state is an owner the Settings exit's renewal admits
    afresh, reading it as a rebuilt owner would (a Visualizer preset write: the renewed Visualizer resolves the
    process's preset catalogue at its admission, and the rebuild reads no more of it). The active Widget theme and the
    Widget theme catalogue are not noted: the session compares them."""
    with _outside_lock:
        global _outside_count, _outside_last_not_carried
        _outside_count += 1
        _outside_recent.append(str(reason))
        if not renewal_carries:
            _outside_last_not_carried = _outside_count


def outside_store_change_mark() -> int:
    """A position in the notes; ``outside_store_changes_since`` returns what was noted after it."""
    with _outside_lock:
        return _outside_count


def outside_store_changes_since(mark: int) -> list[str]:
    with _outside_lock:
        made = _outside_count - int(mark)
        if made <= 0:
            return []
        kept = list(_outside_recent)[-made:]
        older = made - len(kept)
        return ([f"<{older} earlier changes outside the store>"] if older else []) + kept


def outside_store_changes_renewal_carries(mark: int) -> bool:
    """Whether the Settings exit's renewal carries every note made after ``mark`` (True when none was made), however
    many there were (``outside_store_changes_since`` keeps the latest reasons only)."""
    with _outside_lock:
        return _outside_last_not_carried <= int(mark)


def has_runtime_consumer(key: str) -> bool:
    """Whether a store key (``ui.dialog_geometry.width``, ``widgets.clock.enabled``, ``ui``) can change what runs."""
    root = str(key).split(".", 1)[0]
    return root not in NO_RUNTIME_CONSUMER_ROOTS and str(key) not in NO_RUNTIME_CONSUMER_KEYS


def keys_needing_runtime_rebuild(keys: Iterable[str]) -> list[str]:
    """The sorted keys of ``keys`` that have a runtime consumer (empty: nothing to rebuild)."""
    return sorted({str(key) for key in keys if has_runtime_consumer(str(key))})
