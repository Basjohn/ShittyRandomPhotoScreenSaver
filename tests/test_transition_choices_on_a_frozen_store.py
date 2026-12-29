"""The saver's transition choices work on the frozen stored transitions (settings proposal 3).

A stored value is frozen, so a transition choice that edited the stored ``transitions`` in place raised: the context
menu's choice did nothing (Auditor, 19 Dec). These drive the real seam,
``DisplayManager.context_menus.act("transition", ...)``, against a real store over a copy of the frozen saver profile
(``tests/fixtures/saver_frozen_profile``, never the operator's), whose values are frozen as every reader gets them. No
window is created.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.settings.capability_activation import is_transition_activated
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import FrozenDict, thaw
from rendering.transition_registry import get_transition_setting_names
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
    monkeypatch.setattr(manager.context_menus, "refresh_all", lambda: refreshed.append(True))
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

    assert manager.context_menus.act(display_unit_double(screen_index=0), "transition", target) is True

    after = store.get("transitions")
    assert after["type"] == target and after["random_always"] is False
    assert "random_choice" not in after and "last_random_choice" not in after
    assert refreshed == [True]
    assert stored["type"] != target                                  # the value it read is unchanged


def test_random_in_the_context_menu_is_stored(store, monkeypatch):
    store.set("transitions", {**thaw(store.get("transitions")), "random_always": False})
    manager, refreshed = _menu(store, monkeypatch)

    assert manager.context_menus.act(display_unit_double(screen_index=0), "transition", "Random") is True

    assert store.get("transitions")["random_always"] is True
    assert refreshed == [True]


def test_a_deactivated_choice_is_refused_and_nothing_is_written(store, monkeypatch):
    transitions = thaw(store.get("transitions"))
    target = _activated_other_than(transitions, str(transitions.get("type")))
    transitions["activation"] = {**transitions.get("activation", {}), target: False}
    store.set("transitions", transitions)
    stored = store.get("transitions")
    manager, refreshed = _menu(store, monkeypatch)

    assert manager.context_menus.act(display_unit_double(screen_index=0), "transition", target) is False

    assert store.get("transitions") is stored and refreshed == []
