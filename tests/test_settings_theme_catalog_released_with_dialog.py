"""The Settings theme catalogue leaves with the real SettingsDialog that built it (accepted 30 Nov).

Every dialog parses every theme file into a catalogue; kept past the close it sat in the heap the display reveal
freezes (28.5k ``Rgba`` in the operator's 04:49 session) and, under a live session, in the heap every full collection
rescans. After the dialog is destroyed only the active theme stays. Counts are compared between cycles and against the
heap before the first open, never pinned: themes are mutable data. A test-owned profile and themes directory (copies of
a few packaged theme files); the dialog is never shown.
"""
from __future__ import annotations

import gc
import shutil
from collections import Counter

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
from ui.settings_theme_catalog import (
    SETTINGS_THEME_SELECTION_KEY, get_current_settings_theme_catalog, release_settings_theme_catalog,
    resolve_persisted_settings_theme,
)
from ui.settings_theme_io import discover_settings_theme_files
from ui.settings_theme_paths import resolve_settings_themes_directory
from ui.settings_theme_runtime import get_active_settings_theme
from ui.settings_theme_spec import Rgba, SettingsThemeSpec

pytestmark = pytest.mark.qt

_THEME_FILES = 6


@pytest.fixture
def themes_dir(tmp_path):
    files = [path for path in discover_settings_theme_files(resolve_settings_themes_directory(None))
             if path.name.casefold() != "default dark.srtheme"][:_THEME_FILES]
    if len(files) < 2:
        pytest.skip("needs packaged Settings theme files to build a catalogue from")
    root = tmp_path / "themes"
    root.mkdir()
    for path in files:
        shutil.copy2(path, root / path.name)
    return root


@pytest.fixture
def manager(tmp_path, themes_dir):
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="theme_catalog_release", storage_base_dir=tmp_path / "profile")
    # A file theme is the active one, so "only the active theme stays" is exercised on a parsed theme.
    first = sorted(themes_dir.iterdir())[0].name
    manager.set(SETTINGS_THEME_SELECTION_KEY, f"file:{first}")
    yield manager
    assert manager.flush(timeout=5.0)


def _theme_objects() -> Counter:
    gc.collect()
    return Counter(type(o).__name__ for o in gc.get_objects() if type(o) in (Rgba, SettingsThemeSpec))


def _open_and_close(manager, themes_dir, while_open: list | None = None) -> int:
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_dir)
    QCoreApplication.processEvents()
    entries = len(get_current_settings_theme_catalog().entries)
    if while_open is not None:
        while_open.append(_theme_objects())
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    del dialog
    return entries


def test_theme_catalogue_is_released_with_the_dialog_and_the_active_theme_stays(manager, themes_dir):
    # Every count is relative to the heap before this test's own dialog: earlier tests in the same process may
    # leave theme objects alive, and those are not this dialog's catalogue. Their pending deletions run first, so
    # nothing of theirs leaves the heap during this dialog's close and passes for its release, and a catalogue one
    # of them left published goes through the product's own release entry, so this dialog's does not replace it.
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    release_settings_theme_catalog(get_current_settings_theme_catalog())
    before = _theme_objects()
    while_open: list = []
    open_entries = _open_and_close(manager, themes_dir, while_open)
    assert open_entries > 2, "the open dialog published every theme file"
    active = get_active_settings_theme()
    first = _theme_objects()

    # The open dialog held its own parsed catalogue (a spec per theme file beyond the built-in default) ...
    built = while_open[0]["SettingsThemeSpec"] - before["SettingsThemeSpec"]
    assert built >= open_entries - 1
    # ... which left the heap with it (a catalogue an earlier test left published may be replaced by this dialog's
    # own, so the drop is measured from the open dialog, not only against the heap before) ...
    assert while_open[0]["SettingsThemeSpec"] - first["SettingsThemeSpec"] >= built - 1
    # ... and only the active theme's spec outlives it (the built-in default existed before the first open).
    assert first["SettingsThemeSpec"] - before["SettingsThemeSpec"] <= 1
    # The active theme still resolves from what stays published.
    catalog = get_current_settings_theme_catalog()
    assert len(catalog.entries) < open_entries
    resolution = resolve_persisted_settings_theme(manager, catalog)
    assert not resolution.used_fallback and resolution.entry.theme is active

    # Further round trips leave the same population: nothing accumulates per open.
    for _ in range(2):
        _open_and_close(manager, themes_dir)
        assert _theme_objects() == first
