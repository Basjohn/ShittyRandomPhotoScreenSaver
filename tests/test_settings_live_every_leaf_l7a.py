"""L7-a's done condition: every default leaf, written through the real store, keeps the generation at the Settings exit or
is named as the labelled rebuild.

Each leaf of the canonical defaults is written once with another value of its own kind through a real
``SettingsManager``; the store reports the keys it changed (``observe_store_changes``) and their previous values, and each
reported key the close would act on (``keys_needing_runtime_rebuild``) is classified by the real classifier
(``engine.settings_live_apply.classify_changes``) exactly as the close does. A leaf passes when:

* the store reports no key with a runtime consumer (the close sees nothing), or
* the classifier gives a plan (a live group, the renewal, a read at use, a restart key, ...), or
* the key is a ``LABELLED_REBUILD_KEYS`` entry (the compositor itself), or
* the only change is an inert leaf (``INERT_LEAVES``: no runtime reader).

A leaf whose kind of value the store normalises away (an enum, a structured list, a map keyed by identities) is judged
by the store's keys, since the classifier decides by key and leaf name: a leaf that is itself a store key other writes
reported (``widgets.monitor_bindings``, written with each widget's monitor) by those real changes, or as the table's root
when no screen let such a write happen; a leaf inside a key its section reported, with a synthetic value at its place;
any other leaf as the flat key it names.

Values come from the defaults (another value of the same kind), never from authored content; nothing here pins a value.
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from engine import settings_live_apply as live

_SYNTHETIC = "synth_l7a_guard"


def _leaves(prefix: str, value):
    if isinstance(value, Mapping) and value:
        for name, child in value.items():
            yield from _leaves(f"{prefix}.{name}" if prefix else str(name), child)
    else:
        yield prefix, value


def _candidates(value) -> list:
    """Other values of the same kind, the likeliest the store keeps first."""
    if isinstance(value, bool):
        return [not value]
    if isinstance(value, int):
        return [value + 1, value - 1]
    if isinstance(value, float):
        return [value + 0.25, value - 0.25, round(value * 0.5, 6) if value else 0.5]
    if isinstance(value, str):
        return [value + "_x"]
    if isinstance(value, list):
        numbers = [index for index, item in enumerate(value) if isinstance(item, (int, float))
                   and not isinstance(item, bool)]
        moved = []
        for delta in (0.25, -0.25, 1):
            if numbers:
                copy = list(value)
                copy[numbers[0]] = copy[numbers[0]] + delta
                moved.append(copy)
        return [*moved, [*value, value[0]] if value else ["x"]]
    if isinstance(value, Mapping):
        return [{**value, _SYNTHETIC: True}]
    return [1]


def _inert(key: str, previous, current) -> bool:
    from core.settings.session_changes import same_ignoring_inert_leaves

    return key in live.INERT_LEAVES and same_ignoring_inert_leaves(key, current, previous)


def _verdict(changes: Mapping[str, tuple]) -> str | None:
    """None when the close keeps the generation or names the rebuild for these store changes, else why not."""
    from core.settings.session_changes import keys_needing_runtime_rebuild

    acted = keys_needing_runtime_rebuild(changes)
    for key in acted:
        previous, current = changes[key]
        if key in live.LABELLED_REBUILD_KEYS or _inert(key, previous, current):
            continue
        plan, why = live.classify_changes({key: (previous, current)})
        if plan is None:
            return why
    return None


def _store_key_for(dotted: str, reported: set[str]) -> str | None:
    """The longest key the store reported for a written leaf that names ``dotted`` (itself, or a map above it)."""
    names = [key for key in reported if dotted == key or dotted.startswith(key + ".")]
    return max(names, key=len) if names else None


def _with_leaf(value, path: list[str], new):
    if not path:
        return new
    copy = dict(value) if isinstance(value, Mapping) else {}
    copy[path[0]] = _with_leaf(copy.get(path[0]), path[1:], new)
    return copy


@pytest.fixture(scope="module")
def outcomes(tmp_path_factory):
    """``{leaf: why it would rebuild, or None}`` and the leaves judged by their section's key, over one real store."""
    from PySide6.QtCore import QCoreApplication

    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.settings_manager import SettingsManager

    QCoreApplication.instance() or QCoreApplication([])
    root = Path(tmp_path_factory.mktemp("l7a_every_leaf"))
    manager = SettingsManager(application="l7a_every_leaf", storage_base_dir=root)
    seen: list = []
    manager.observe_store_changes(lambda keys, previous: seen.append((list(keys), dict(previous))))
    verdicts: dict[str, str | None] = {}
    unwritten: list[str] = []
    reported: set[str] = set()
    by_key: dict[str, list[str | None]] = {}          # each real change of a store key, judged alone
    default_of: dict[str, object] = {}
    try:
        for dotted, default in _leaves("", DEFAULT_SETTINGS):
            changes: dict[str, tuple] = {}
            for candidate in _candidates(default):
                seen.clear()
                try:
                    manager.set(dotted, candidate)
                except (ValueError, TypeError):
                    continue
                for keys, previous in seen:
                    for key in keys:
                        changes.setdefault(key, (previous.get(key), None))
                if changes:
                    break
            if not changes:
                unwritten.append(dotted)
                default_of[dotted] = default
                continue
            changes = {key: (previous, manager.peek_store_key(key)) for key, (previous, _none) in changes.items()}
            reported |= set(changes)
            verdicts[dotted] = _verdict(changes)
            for key, pair in changes.items():
                by_key.setdefault(key, []).append(_verdict({key: pair}))
            seen.clear()
            manager.set(dotted, default)
        # Leaves the store normalises every generic value of: judged by the key their section reports, synthetically.
        judged: list[str] = []
        for dotted in unwritten:
            key = _store_key_for(dotted, reported)
            judged.append(dotted)
            if key == dotted:
                verdicts[dotted] = next((why for why in by_key[key] if why is not None), None)
            elif key is not None:
                stored = manager.peek_store_key(key)
                path = dotted[len(key) + 1:].split(".")
                verdicts[dotted] = _verdict({key: (stored, _with_leaf(stored, path, {_SYNTHETIC: True}))})
            elif dotted in live.APPEARANCE_TABLE:
                # A structured root whose leaves are identities (``widgets.monitor_bindings``: one entry per widget, written
                # with that widget's monitor when screens exist): named by the table, its leaves the table's own entries.
                verdicts[dotted] = None if live.APPEARANCE_TABLE[dotted] else f"{dotted}: a root with no leaves named"
            else:
                verdicts[dotted] = _verdict({dotted: (default_of[dotted], _SYNTHETIC)})
    finally:
        manager.flush(timeout=5.0)
    return verdicts, judged


def test_every_default_leaf_keeps_the_generation_or_is_the_labelled_rebuild(outcomes):
    verdicts, _judged = outcomes
    refused = {leaf: why for leaf, why in verdicts.items() if why is not None}
    assert not refused, "\n".join(f"{leaf}: {why}" for leaf, why in sorted(refused.items()))


def test_the_guard_covers_every_default_leaf(outcomes):
    from core.settings.default_settings import DEFAULT_SETTINGS

    verdicts, judged = outcomes
    assert set(verdicts) == {leaf for leaf, _value in _leaves("", DEFAULT_SETTINGS)}
    assert len(judged) < len(verdicts) // 4, "most leaves must be judged by a real store write"


def test_negative_control_an_unclassified_flat_key_is_caught(monkeypatch):
    assert _verdict({"cache.max_items": (1, 2)}) is None
    monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, "cache.max_items")
    assert _verdict({"cache.max_items": (1, 2)}) is not None


def test_negative_control_an_unclassified_section_leaf_is_caught():
    section = "widgets.spotify_visualizer"
    assert _verdict({section: ({"mode_activation": {}}, {"mode_activation": {_SYNTHETIC: True}})}) is None
    assert _verdict({section: ({_SYNTHETIC: 1}, {_SYNTHETIC: 2})}) is not None
