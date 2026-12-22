"""The two older Borderless switches become the border choices of three: once at load, and at every snapshot import."""
from __future__ import annotations

import json
import uuid

import pytest

from core.settings.surface_borders import (
    BORDERED, BORDERLESS, SETTINGS_BORDERS_KEY, THEME_BORDERS, WIDGETS_BORDERS_KEY,
)


def _manager(tmp_path, application):
    from core.settings.settings_manager import SettingsManager
    return SettingsManager(organization="Test", application=application, storage_base_dir=tmp_path)


def _older_profile(tmp_path, *, switch, current=None):
    """A profile written before the change: the booleans in both sections, no choice (or, for ``current``, one)."""
    application = f"border_choice_{uuid.uuid4().hex}"
    manager = _manager(tmp_path, application)
    with manager._lock:
        ui = dict(manager._settings.value("ui"))
        widgets = dict(manager._settings.value("widgets"))
        section = dict(widgets["global"])
        for values, older, name in ((ui, "settings_borderless", "settings_borders"), (section, "borderless", "borders")):
            values.pop(name, None)
            values[older] = switch
            if current is not None:
                values[name] = current
        manager._settings.setValue("ui", ui)
        manager._settings.setValue("widgets", {**widgets, "global": section})
        manager._settings.sync()
    assert manager.flush(timeout=5.0)
    return application


def _choices(manager):
    return manager.get(SETTINGS_BORDERS_KEY), manager.get(WIDGETS_BORDERS_KEY)


@pytest.mark.parametrize("switch, current, expected", [
    (True, None, BORDERLESS), (False, None, THEME_BORDERS), ("yes", None, THEME_BORDERS), (True, BORDERED, BORDERED)])
def test_a_stored_switch_keeps_its_look_and_is_gone_after_the_load(tmp_path, switch, current, expected):
    application = _older_profile(tmp_path, switch=switch, current=current)
    for _ in range(2):                                      # the second load finds nothing left to convert
        manager = _manager(tmp_path, application)
        assert _choices(manager) == (expected, expected)
        assert "settings_borderless" not in manager.get("ui") and "borderless" not in manager.get("widgets")["global"]
        assert manager.flush(timeout=5.0)


@pytest.mark.parametrize("merge", [True, False])
def test_an_older_snapshot_brings_its_switches_and_the_theme_category_still_owns_the_settings_one(tmp_path, merge):
    from core.settings.sst_io import filter_snapshot_categories, normalize_sst_snapshot
    snapshot = {"ui": {"settings_borderless": True}, "widgets": {"global": {"borderless": True}}}
    path = tmp_path / "older.sst"
    path.write_text(json.dumps({"settings_version": 2, "snapshot": snapshot}), encoding="utf-8")
    manager = _manager(tmp_path / "profile", f"border_import_{uuid.uuid4().hex}")
    assert manager.import_from_sst(str(path), merge=merge)
    assert _choices(manager) == (BORDERLESS, BORDERLESS)
    assert manager.flush(timeout=5.0)
    assert filter_snapshot_categories(normalize_sst_snapshot(snapshot), ["theme"]) == {"ui": {"settings_borders": BORDERLESS}}
    assert snapshot["ui"] == {"settings_borderless": True}  # the snapshot itself is never changed
