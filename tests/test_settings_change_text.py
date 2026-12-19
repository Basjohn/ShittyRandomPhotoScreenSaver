"""The verbose log's settings-change text: the changed paths, never whole maps (SideDefects, 18-19 Dec)."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

import pytest

import core.settings.settings_manager as settings_module
from core.settings.change_text import describe_change
from core.settings.settings_manager import SettingsManager


def test_only_the_changed_paths_are_described_with_their_values():
    old = {"clock": {"enabled": True, "position": "top"}, "weather": {"enabled": True}, "gone": 1}
    new = {"clock": {"enabled": True, "position": "bottom"}, "weather": {"enabled": True}, "added": [1, 2]}
    text = describe_change(old, new)
    assert "clock.position: 'top' -> 'bottom'" in text
    assert "gone: 1 -> <absent>" in text and "added: <absent> -> [1, 2]" in text
    assert "weather" not in text and "enabled" not in text


def test_a_long_change_is_bounded():
    old = {f"key_{index}": index for index in range(500)}
    new = {key: value + 1 for key, value in old.items()}
    text = describe_change(old, new, limit=10)
    assert text.count(" -> ") == 10 and text.endswith("+490 more")
    assert len(describe_change("x" * 10_000, "y" * 10_000)) < 400


def test_equal_values_and_scalars():
    assert describe_change({"a": {"b": 1}}, {"a": {"b": 1}}) == "no change"
    assert describe_change(1, 2) == "<value>: 1 -> 2"


@pytest.mark.parametrize("write", ("set_section", "set"))
def test_a_verbose_settings_write_logs_no_whole_map(tmp_path: Path, monkeypatch, caplog, write):
    """The logger snapshots a record's arguments on the writing thread: a whole map there walked every leaf."""
    manager = SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}",
                              storage_base_dir=tmp_path / uuid.uuid4().hex)
    widgets = {f"widget_{index}": {"enabled": True, "position": "top", "values": list(range(20))}
               for index in range(40)}
    manager.set("widgets", widgets)
    changed = {key: dict(value) for key, value in widgets.items()}
    changed["widget_3"]["position"] = "bottom"
    monkeypatch.setattr(settings_module, "is_verbose_logging", lambda: True)
    caplog.set_level(logging.DEBUG, logger=settings_module.logger.name)
    if write == "set_section":
        manager.set_section("widgets", changed)
    else:
        manager.set("widgets", changed)
    records = [record for record in caplog.records if "changed" in record.getMessage()]
    assert records
    for record in records:
        assert not any(isinstance(arg, (dict, list)) for arg in record.args)
    assert any("widget_3.position: 'top' -> 'bottom'" in record.getMessage() for record in records)
