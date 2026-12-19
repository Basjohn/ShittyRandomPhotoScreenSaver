"""The saver's transition choices work on the frozen stored transitions (settings proposal 3).

A stored value is frozen, so a transition choice that edited the stored ``transitions`` in place raised: the context
menu's choice did nothing and the C key's cycle raised mid-saver (Auditor, 19 Dec). These drive both real seams,
``DisplayManager._handle_quick_context_action("transition", ...)`` and ``engine_handlers.on_cycle_transition`` (with
its fallback's repair and re-read), against a real store over a copy of the frozen saver profile
(``tests/fixtures/saver_frozen_profile``, never the operator's), whose values are frozen as every reader gets them. No
window is created.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings.capability_activation import is_transition_activated
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import FrozenDict, thaw
from rendering.transition_registry import get_transition_setting_names, is_transition_available_for_hw
from tests._display_manager_doubles import bare_display_manager, display_unit_double

FROZEN_PROFILE = Path(__file__).resolve().parent / "fixtures" / "saver_frozen_profile"


@pytest.fixture
def store(tmp_path):
    shutil.copytree(FROZEN_PROFILE / "SRPSS", tmp_path / "SRPSS")
    manager = SettingsManager(application="Screensaver", storage_base_dir=tmp_path)
    assert isinstance(manager.get("transitions"), FrozenDict)        # what every reader is handed
    yield manager
    manager.flush(timeout=5.0)


@pytest.fixture
def transition_writes(store, monkeypatch):
    """Every ``transitions`` value written through the manager, in order."""
    written: list = []
    real = store.set

    def recording(key, value, **kwargs):
        if key == "transitions":
            written.append(thaw(value))
        return real(key, value, **kwargs)
    monkeypatch.setattr(store, "set", recording)
    return written


def _menu(store, monkeypatch):
    manager = bare_display_manager(settings_manager=store)
    refreshed: list[bool] = []
    monkeypatch.setattr(manager, "_refresh_all_quick_context_menus", lambda: refreshed.append(True))
    return manager, refreshed


def _activated_other_than(transitions, current: str) -> str:
    for name in get_transition_setting_names():
        if name != current and name != "Random" and is_transition_activated(transitions, name):
            return name
    pytest.skip("the frozen profile activates no other transition")


# --- the context menu ----------------------------------------------------------------------------------------------

def test_a_concrete_choice_in_the_context_menu_is_stored(store, monkeypatch):
    stored = store.get("transitions")
    target = _activated_other_than(stored, str(stored.get("type")))
    manager, refreshed = _menu(store, monkeypatch)

    assert manager._handle_quick_context_action(display_unit_double(screen_index=0), "transition", target) is True

    after = store.get("transitions")
    assert after["type"] == target and after["random_always"] is False
    assert "random_choice" not in after and "last_random_choice" not in after
    assert refreshed == [True]
    assert stored["type"] != target                                  # the value it read is unchanged


def test_random_in_the_context_menu_is_stored(store, monkeypatch):
    store.set("transitions", {**thaw(store.get("transitions")), "random_always": False})
    manager, refreshed = _menu(store, monkeypatch)

    assert manager._handle_quick_context_action(display_unit_double(screen_index=0), "transition", "Random") is True

    assert store.get("transitions")["random_always"] is True
    assert refreshed == [True]


def test_a_deactivated_choice_is_refused_and_nothing_is_written(store, monkeypatch):
    transitions = thaw(store.get("transitions"))
    target = _activated_other_than(transitions, str(transitions.get("type")))
    transitions["activation"] = {**transitions.get("activation", {}), target: False}
    store.set("transitions", transitions)
    stored = store.get("transitions")
    manager, refreshed = _menu(store, monkeypatch)

    assert manager._handle_quick_context_action(display_unit_double(screen_index=0), "transition", target) is False

    assert store.get("transitions") is stored and refreshed == []


# --- the C key -----------------------------------------------------------------------------------------------------

def _engine(store, current: str | None = None):
    names = list(get_transition_setting_names())
    index = names.index(current) if current in names else 0
    return SimpleNamespace(settings_manager=store, _transition_types=names, _current_transition_index=index)


def test_the_c_key_cycles_to_the_next_activated_transition(store, transition_writes):
    stored = store.get("transitions")
    hw = store.get_bool("display.hw_accel")
    names = list(get_transition_setting_names())
    current = str(stored.get("type"))
    start = names.index(current) if current in names else 0
    expected = next(name for step in range(1, len(names) + 1)
                    if (name := names[(start + step) % len(names)]) and is_transition_available_for_hw(name, hw)
                    and is_transition_activated(stored, name) and name in stored.get("pool", {})
                    and stored["pool"][name])

    from engine.engine_handlers import on_cycle_transition
    on_cycle_transition(_engine(store, current))

    after = store.get("transitions")
    assert after["type"] == expected and after["random_always"] is False
    assert transition_writes[-1]["type"] == expected
    assert stored["type"] == current                                 # the value it read is unchanged


def test_the_c_key_fallback_repairs_once_and_selects_from_the_re_read(store, transition_writes):
    """No activated transition the hardware can run: the fallback persists the canonical recovery repair (Crossfade
    activated) and the cycle continues from the stored, repaired value it re-reads, so the repair is written once
    and the selection after it."""
    names = list(get_transition_setting_names())
    hw_only = next((name for name in names if not is_transition_available_for_hw(name, False)), None)
    if hw_only is None:
        pytest.skip("every transition runs without hardware acceleration")
    transitions = thaw(store.get("transitions"))
    transitions.update(type=names[0], random_always=False, pool={name: True for name in names},
                       activation={name: name == hw_only for name in names})
    store.set("transitions", transitions)
    store.set("display.hw_accel", False)
    assert store.get_bool("display.hw_accel") is False
    transition_writes.clear()

    from engine.engine_handlers import on_cycle_transition
    on_cycle_transition(_engine(store, names[0]))

    after = store.get("transitions")
    assert after["type"] == "Crossfade" and is_transition_activated(after, "Crossfade")
    repairs = [value for value in transition_writes if value.get("type") != "Crossfade"]
    assert len(repairs) == 1 and is_transition_activated(repairs[0], "Crossfade")
    assert transition_writes[-1]["type"] == "Crossfade" and len(transition_writes) == 2
