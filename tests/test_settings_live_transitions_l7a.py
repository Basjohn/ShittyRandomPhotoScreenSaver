"""L7-a: the transition settings no longer take the full rebuild at the Settings exit.

* ``type``, ``random_always`` and ``pool`` are read from the store by every rotation (``_transition_rotation_pool``) and
  every request (``resolve_quick_transition_spec``); the context menu's transition rows present them, rebuilt by the
  apply as for ``activation`` (``TRANSITION_MENU``). The C key's cycle starts from the stored type, as a fresh start's
  cursor does (before, from a cursor synced only when the engine started).
* ``durations`` and each transition's own section are read by every request (``TRANSITION_READ``): the next transition
  runs them. Idle warm-up and run geometry are keyed by the resolved parameters, so nothing prepared before is reused.
* ``duration_ms`` is read by the Transitions tab only (``DIALOG_READ``).

The real display manager (two offscreen displays, never shown) through the real session over a real store; the C key's
cycle runs the real handler on a stand-in engine over the store. Controls: without the entries the close rebuilds; the
cycle from a stale cursor lands elsewhere than a fresh start's.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_classification_gaps import _record_menu_rows
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _runnable(store) -> list[str]:
    """Activated, pooled transitions this backend runs (setting names), in cycle order."""
    from core.settings.capability_activation import get_effective_random_pool
    from rendering.transition_registry import get_cycle_transition_names, is_transition_available_for_hw

    hw = store.get_bool("display.hw_accel")
    pool = set(get_effective_random_pool(store.get("transitions")))
    return [name for name in get_cycle_transition_names() if name in pool and is_transition_available_for_hw(name, hw)]


def _session_writing(m, values: dict, *, live_while_open: bool = True) -> None:
    m.rig.open()
    for key, value in values.items():
        m.rig.manager.set(key, value)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)


def test_a_fixed_transition_and_random_reach_the_rotation_and_the_menu_and_the_close_keeps_the_generation(
        frig, monkeypatch):
    from engine.screensaver_engine import _transition_rotation_pool

    m = frig
    store = m.rig.manager
    runnable = _runnable(store)
    wanted = next(name for name in runnable if name != store.get("transitions.type"))
    currents: list = []
    from engine.context_menus import rows as menu_rows

    real = menu_rows.build_quick_context_menu_entries

    def recording(**kwargs):
        currents.append(kwargs["current_transition"])
        return real(**kwargs)

    monkeypatch.setattr(menu_rows, "build_quick_context_menu_entries", recording)
    _session_writing(m, {"transitions.type": wanted, "transitions.random_always": False})
    assert m.rig.stops == []
    assert _transition_rotation_pool(store) == (wanted, None)
    assert currents and set(currents[-len(m.manager.displays):]) == {wanted}


def test_the_random_pool_reaches_the_next_rotation_and_the_close_keeps_the_generation(frig):
    from engine.screensaver_engine import _transition_rotation_pool

    m = frig
    store = m.rig.manager
    runnable = _runnable(store)
    assert len(runnable) >= 3
    dropped = runnable[1]
    pool = dict(store.get("transitions.pool"))
    pool[dropped] = False
    _session_writing(m, {"transitions.random_always": True, "transitions.pool": pool})
    assert m.rig.stops == []
    fixed, available = _transition_rotation_pool(store)
    assert fixed is None and dropped not in available and available


def _with_a_number(store) -> tuple[str, str, str]:
    """A runnable transition whose own section has a number leaf: (setting name, section key, leaf)."""
    from rendering.transition_registry import get_transition_descriptor

    for name in _runnable(store):
        key = f"transitions.{get_transition_descriptor(name).settings_section}"
        section = store.get(key)
        if isinstance(section, dict):
            for leaf, value in sorted(section.items()):
                if isinstance(value, int) and not isinstance(value, bool):
                    return name, key, leaf
    raise AssertionError("no runnable transition has a number leaf")


def test_durations_and_a_transitions_own_section_reach_the_next_request(frig):
    from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec

    m = frig
    store = m.rig.manager
    name, key, leaf = _with_a_number(store)
    store.set("transitions.random_always", False)
    store.set("transitions.type", name)
    before = resolve_quick_transition_spec(store)
    durations = dict(store.get("transitions.durations"))
    durations[name] = int(durations[name]) + 250
    section = dict(store.get(key))
    section[leaf] = int(section[leaf]) + 2
    _session_writing(m, {"transitions.durations": durations, key: section})
    assert m.rig.stops == []
    after = resolve_quick_transition_spec(store)
    assert after.transition_id == before.transition_id
    assert after.duration_ms == durations[name] != before.duration_ms
    assert dict(after.parameters) != dict(before.parameters)


def test_the_global_duration_is_the_tabs_alone_and_keeps_the_generation(frig):
    m = frig
    _session_writing(m, {"transitions.duration_ms": int(m.rig.manager.get("transitions.duration_ms")) + 100})
    assert m.rig.stops == []


@pytest.mark.parametrize("key", ["transitions.type", "transitions.durations", "a transition's section"])
def test_negative_control_without_the_entries_a_transition_setting_rebuilds(frig, monkeypatch, key):
    m = frig
    if key.startswith("transitions."):
        monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, key)
    store = m.rig.manager
    if key == "transitions.type":
        value = next(name for name in _runnable(store) if name != store.get("transitions.type"))
    elif key == "transitions.durations":
        value = {name: int(ms) + 1 for name, ms in store.get(key).items()}
    else:
        _name, key, leaf = _with_a_number(store)
        monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, key)
        value = {**store.get(key), leaf: int(store.get(key)[leaf]) + 2}
    _session_writing(m, {key: value}, live_while_open=False)
    assert m.rig.stops == REBUILD


def test_every_transition_section_and_the_rotation_keys_are_classified():
    from core.settings.default_contract import require_canonical_default

    for key in require_canonical_default("transitions"):
        assert f"transitions.{key}" in live.FLAT_APPEARANCE_KEYS, key


# --- the C key's cycle ---------------------------------------------------------------------------------------------------

def _cycle(store, cursor: int | None) -> str:
    """One C-key cycle on an engine whose cursor is ``cursor`` (None: a fresh start's, synced from the stored type)."""
    from engine.engine_handlers import on_cycle_transition
    from rendering.transition_registry import get_cycle_transition_names

    names = get_cycle_transition_names()
    stored = store.get("transitions.type")
    engine = SimpleNamespace(settings_manager=store, _transition_types=names,
                             _current_transition_index=names.index(stored) if cursor is None else cursor)
    on_cycle_transition(engine)
    return store.get("transitions.type")


def test_the_cycle_starts_from_the_stored_type_as_a_fresh_start_does(settings_manager):
    from rendering.transition_registry import get_cycle_transition_names

    store = settings_manager
    store.set("transitions.random_always", False)
    runnable = _runnable(store)
    names = get_cycle_transition_names()
    store.set("transitions.type", runnable[-2])                  # a Settings edit the running engine never saw
    saved = dict(store.get("transitions"))
    fresh = _cycle(store, None)
    store.set("transitions", dict(saved))
    stale = names.index(runnable[0])                             # the cursor the engine started with
    assert _cycle(store, stale) == fresh == runnable[-1]


def test_control_without_the_sync_the_cycle_from_the_start_up_cursor_lands_elsewhere(settings_manager, monkeypatch):
    """What the sync fixes: cycling from the start-up cursor alone picks the transition after that one."""
    from engine import engine_handlers
    from rendering.transition_registry import get_cycle_transition_names

    store = settings_manager
    store.set("transitions.random_always", False)
    runnable = _runnable(store)
    names = get_cycle_transition_names()
    store.set("transitions.type", runnable[-2])
    monkeypatch.setattr(engine_handlers, "_sync_cycle_cursor", lambda engine, transitions_config: None)
    assert _cycle(store, names.index(runnable[0])) == runnable[1] != runnable[-1]
