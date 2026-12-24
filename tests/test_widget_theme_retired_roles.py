"""Retired Widget Theme colour roles: the load bridge and the absence of every declaration.

A role the schema no longer declares (``RETIRED_WIDGET_THEME_COLOR_ROLES``) may still sit in a
user's theme file or stored Custom snapshot. The loader drops it silently; nothing declares
or ships it again (Docs/Architecture/Persisted_Input_Compatibility.md).
"""

from __future__ import annotations

import json
from pathlib import Path

from tests._older_theme_files import widget_theme_to_payload
from ui.widget_theme_io import (
    RETIRED_WIDGET_THEME_COLOR_ROLES,
    load_widget_theme_file,
    widget_theme_from_payload,
)
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME, WIDGET_THEME_CORE_COLOR_ROLES
from ui.widget_visual_roles import WIDGET_THEME_OPTIONAL_COLOR_ROLES, WIDGET_VISUAL_ROLE_PARENTS


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "widget_theme_retired_context_menu_arrow.srwtheme"


def _raw_colors(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["colors"]


def test_a_theme_file_carrying_a_retired_role_loads_and_drops_it() -> None:
    raw = _raw_colors(FIXTURE)
    carried = set(raw) & RETIRED_WIDGET_THEME_COLOR_ROLES
    assert carried, "the fixture is the old file shape: it must carry a retired role"

    theme = load_widget_theme_file(FIXTURE)
    assert not set(theme.colors) & RETIRED_WIDGET_THEME_COLOR_ROLES
    # Every other role is kept exactly.
    assert {role: color.as_list() for role, color in theme.colors.items()} == {
        role: value for role, value in raw.items() if role not in RETIRED_WIDGET_THEME_COLOR_ROLES
    }

    # Nothing writes it again, and a second load is a no-op.
    payload = widget_theme_to_payload(theme)
    assert not set(payload["colors"]) & RETIRED_WIDGET_THEME_COLOR_ROLES
    assert widget_theme_from_payload(payload) == theme


def test_a_stored_custom_snapshot_carrying_a_retired_role_loads_and_drops_it() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["theme_id"] = "custom"
    theme = widget_theme_from_payload(payload)
    assert not set(theme.colors) & RETIRED_WIDGET_THEME_COLOR_ROLES


def test_no_retired_role_is_declared_or_shipped() -> None:
    retired = RETIRED_WIDGET_THEME_COLOR_ROLES
    assert retired
    assert not retired & WIDGET_THEME_CORE_COLOR_ROLES
    assert not retired & WIDGET_THEME_OPTIONAL_COLOR_ROLES
    assert not retired & (set(WIDGET_VISUAL_ROLE_PARENTS) | set(WIDGET_VISUAL_ROLE_PARENTS.values()))
    assert not retired & set(DEFAULT_DARK_WIDGET_THEME.colors)
    shipped = sorted((ROOT / "themes").glob("*.srappearance"))
    assert shipped
    for path in shipped:
        declared = set(json.loads(path.read_text(encoding="utf-8"))["widgets"]["colors"])
        assert not retired & declared, path.name
