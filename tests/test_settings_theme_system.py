"""The Settings projection's runtime and the theme folder (the catalogue and the selection are
``tests/test_appearance_selection.py``).
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

import ui.settings_theme_paths as theme_paths
import ui.settings_theme_runtime as theme_runtime
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba


@pytest.fixture(autouse=True)
def _isolated_runtime(monkeypatch):
    """Prevent theme listeners/active state leaking between unrelated tests."""
    monkeypatch.setattr(theme_runtime, "_active_theme", DEFAULT_DARK_SETTINGS_THEME)
    monkeypatch.setattr(theme_runtime, "_listeners", [])


def _named_theme(name: str):
    """Another theme by its look: one that only has another name draws nothing again."""
    return replace(DEFAULT_DARK_SETTINGS_THEME, name=name,
                   colors={**DEFAULT_DARK_SETTINGS_THEME.colors, "text.primary": Rgba(9, 9, 9)})


def test_runtime_noop_does_not_notify_listeners():
    calls = []
    theme_runtime.subscribe_settings_theme(lambda theme: calls.append(theme.name))

    assert theme_runtime.set_active_settings_theme(DEFAULT_DARK_SETTINGS_THEME) is False
    assert calls == []


def test_runtime_listener_failure_rolls_back_active_theme_and_notified_renderers():
    alternate = _named_theme("Transactional Test")
    calls = []

    def first(theme):
        calls.append(("first", theme.name))

    def second(theme):
        calls.append(("second", theme.name))
        if theme == alternate:
            raise RuntimeError("renderer failed")

    theme_runtime.subscribe_settings_theme(first)
    theme_runtime.subscribe_settings_theme(second)

    with pytest.raises(RuntimeError, match="renderer failed"):
        theme_runtime.set_active_settings_theme(alternate)

    assert theme_runtime.get_active_settings_theme() == DEFAULT_DARK_SETTINGS_THEME
    assert calls == [
        ("first", "Transactional Test"),
        ("second", "Transactional Test"),
        ("second", DEFAULT_DARK_SETTINGS_THEME.name),
        ("first", DEFAULT_DARK_SETTINGS_THEME.name),
    ]


def test_theme_directory_resolution_precedence(monkeypatch, tmp_path, windows_platform):
    explicit = tmp_path / "explicit"

    # Explicit injection always wins, independent of frozen/installed state.
    monkeypatch.setattr(theme_paths, "is_installed_runtime", lambda: True)
    assert theme_paths.resolve_settings_themes_directory(explicit) == explicit

    # A frozen/installed runtime resolves the curated machine-wide ProgramData
    # tree that the installer owns.
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "pd"))
    assert (
        theme_paths.resolve_settings_themes_directory()
        == tmp_path / "pd" / "SRPSS" / "themes"
    )

    # Script/dev (non-frozen) falls back to the bundled source ``themes`` root.
    monkeypatch.setattr(theme_paths, "is_installed_runtime", lambda: False)
    fallback = theme_paths.resolve_settings_themes_directory()
    assert fallback.name == "themes"
    assert fallback.parent == Path(theme_paths.__file__).resolve().parent.parent
