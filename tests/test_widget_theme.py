"""Widget Theme: the ``.srwtheme`` file and its compiled Default Dark (colour-only v3).

Whole-or-reject I/O and the guaranteed fallback. The file is an authoring source and older input (its themes ship as
Appearance Themes); the catalogue, the selection and the working copy are ``tests/test_appearance_selection.py``. The
source-level guard that material does not creep back lives in ``test_widget_theme_no_material_contract.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ui.widget_theme_spec import (
    DEFAULT_DARK_WIDGET_THEME,
    WIDGET_THEME_SCHEMA_VERSION,
    WidgetThemeSpec,
)
from ui.widget_theme_io import (
    WIDGET_THEME_FILE_EXTENSION,
    WidgetThemeFileError,
    load_widget_theme_or_default,
    load_widget_theme_file,
    save_widget_theme_file,
    widget_theme_from_json,
    widget_theme_to_json,
    widget_theme_to_payload,
)


# -- default validity ------------------------------------------------------- #


def test_shipped_canonical_mirror_is_admitted_as_the_compiled_fallback():
    mirror = Path(__file__).resolve().parents[1] / "themes" / "widgets" / "Default Dark.srwtheme"
    if not mirror.exists():
        pytest.skip("Optional generated mirrors are absent from this source bundle")
    assert load_widget_theme_file(mirror) == DEFAULT_DARK_WIDGET_THEME


def test_default_dark_is_colour_only_v3_and_valid():
    assert DEFAULT_DARK_WIDGET_THEME.theme_id == "default_dark"
    assert DEFAULT_DARK_WIDGET_THEME.schema_version == WIDGET_THEME_SCHEMA_VERSION
    # Core card roles are complete on the compiled default.
    assert "card.background" in DEFAULT_DARK_WIDGET_THEME.colors
    assert "card.border" in DEFAULT_DARK_WIDGET_THEME.colors


# -- whole-or-reject I/O ---------------------------------------------------- #


def test_json_round_trip_is_identity():
    assert (
        widget_theme_from_json(widget_theme_to_json(DEFAULT_DARK_WIDGET_THEME))
        == DEFAULT_DARK_WIDGET_THEME
    )


def test_missing_semantic_role_rejects_whole_theme():
    payload = widget_theme_to_payload(DEFAULT_DARK_WIDGET_THEME)
    payload["colors"].pop("card.background")
    with pytest.raises(WidgetThemeFileError):
        widget_theme_from_json(json.dumps(payload))


def test_unknown_semantic_role_rejects_whole_theme():
    payload = widget_theme_to_payload(DEFAULT_DARK_WIDGET_THEME)
    payload["colors"]["card.made_up"] = [1, 2, 3, 4]
    with pytest.raises(WidgetThemeFileError):
        widget_theme_from_json(json.dumps(payload))


def test_wrong_format_or_schema_rejects_whole_theme():
    payload = widget_theme_to_payload(DEFAULT_DARK_WIDGET_THEME)
    payload["format"] = "srpss.settings-theme"
    with pytest.raises(WidgetThemeFileError):
        widget_theme_from_json(json.dumps(payload))


def test_safe_loader_falls_back_to_default_dark(tmp_path):
    # None means no override requested.
    assert load_widget_theme_or_default(None).theme == DEFAULT_DARK_WIDGET_THEME
    assert load_widget_theme_or_default(None).used_fallback is True
    # An invalid file falls back rather than raising.
    bad = tmp_path / "broken.srwtheme"
    bad.write_text("{ not json", encoding="utf-8")
    result = load_widget_theme_or_default(bad)
    assert result.theme == DEFAULT_DARK_WIDGET_THEME
    assert result.used_fallback is True
    assert result.error


def test_save_round_trips_a_real_file(tmp_path):
    edited = WidgetThemeSpec(
        theme_id="ocean",
        name="Ocean",
        linked_settings_theme_id="ocean_settings",
        colors=dict(DEFAULT_DARK_WIDGET_THEME.colors),
    )
    path = tmp_path / f"Ocean{WIDGET_THEME_FILE_EXTENSION}"
    save_widget_theme_file(edited, path)
    assert load_widget_theme_or_default(path).theme == edited
