"""The theme's canonical default is one declaration: snapshots carry it and a stored value of the wrong kind reads as it."""
from __future__ import annotations

from core.settings.default_settings import DEFAULT_SETTINGS
from core.settings.defaults_snapshot_builder import build_defaults_snapshot  # canonical defaults, in memory
from ui.appearance_selection import default_leaves, read_appearance_state


class _Stored:
    def __init__(self, appearance=None):
        self.values = {} if appearance is None else {"appearance": appearance}

    def get(self, key, default=None):
        return self.values.get(key, default)


def test_the_theme_default_is_canonical_snapshotted_and_what_the_reader_knows() -> None:
    defaults = DEFAULT_SETTINGS["appearance"]
    assert set(defaults) == set(default_leaves())
    assert isinstance(defaults["selected_id"], str) and defaults["selected_id"].strip()
    assert not defaults["custom"] and not defaults["favourites"]
    assert build_defaults_snapshot()["appearance"] == defaults


def test_the_default_theme_is_one_srpss_ships() -> None:
    from pathlib import Path
    from ui.appearance_catalog import appearance_filename
    name = appearance_filename(DEFAULT_SETTINGS["appearance"]["selected_id"])
    assert name and (Path(__file__).resolve().parents[1] / "themes" / name).is_file()


def test_missing_and_wrong_stored_values_read_as_the_canonical_default() -> None:
    fresh = read_appearance_state(_Stored())
    assert fresh.selected_id == DEFAULT_SETTINGS["appearance"]["selected_id"]
    assert fresh == read_appearance_state(_Stored({}))
    assert fresh == read_appearance_state(_Stored({"selected_id": 7, "custom": "x", "favourites": 3, "conversion": None}))
    # An empty ID is a real value: the older themes still wait to be converted, so no default takes their place.
    assert read_appearance_state(_Stored({"selected_id": ""})).selected_id == ""
