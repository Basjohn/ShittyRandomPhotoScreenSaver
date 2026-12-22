"""Plan 13.2t: the theme catalogue is read off the Settings dialog's constructor, on the real SettingsDialog (never
shown).

The constructor parsed every theme file (0.41 s of a 1 s open in the saver's Settings session). Now it reads the
selected theme's file only; the rest of the catalogue is read once in the session, at idle after Settings is shown, in
slices (or by its first reader, if one comes first), and is the same catalogue a full build gives.

A test-owned profile and theme folder (copies of a few packaged theme files); counts are derived from that folder, never
pinned.
"""
from __future__ import annotations

from pathlib import Path
import shutil

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager
import ui.appearance_catalog as catalogs
from ui.appearance_catalog import AppearanceFolders, build_appearance_catalog, get_current_appearance_catalog

pytestmark = pytest.mark.qt

_FILES = 6


@pytest.fixture
def themes_root(tmp_path):
    from ui.settings_theme_paths import resolve_settings_themes_directory

    files = catalogs.discover_appearance_files(resolve_settings_themes_directory(None))[:_FILES]
    if len(files) < 3:
        pytest.skip("needs packaged theme files to build a catalogue from")
    root = tmp_path / "themes"
    root.mkdir()
    for path in files:
        shutil.copy2(path, root / path.name)
    return root


@pytest.fixture
def selected(themes_root):
    return catalogs.load_appearance_file(sorted(themes_root.iterdir())[1])


@pytest.fixture
def manager(tmp_path, selected):
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="theme_catalogs_off_open", storage_base_dir=tmp_path / "profile")
    manager.set("appearance.selected_id", selected.theme_id)     # a file theme: the constructor's one read is real
    yield manager
    assert manager.flush(timeout=5.0)


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


@pytest.fixture
def reads(monkeypatch):
    names: list[str] = []
    original = catalogs.load_appearance_file
    monkeypatch.setattr(catalogs, "load_appearance_file", lambda path: names.append(Path(path).name) or original(path))
    return names


def test_the_constructor_reads_only_the_selected_theme(manager, themes_root, selected, reads):
    from ui.appearance_active import get_active_appearance
    from ui.settings_dialog import SettingsDialog

    full = build_appearance_catalog(AppearanceFolders(themes_root))
    reads.clear()
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    assert reads == [catalogs.appearance_filename(selected.theme_id)], "the selected theme's file and no other"
    assert get_active_appearance() == selected, "the selected theme is active before the first widget"
    # The first reader gets the whole catalogue, the same one a full build gives, each file read once.
    assert get_current_appearance_catalog() == full
    assert sorted(reads) == sorted(path.name for path in themes_root.iterdir())
    _destroy(dialog)


def test_settings_idle_reads_the_rest_of_the_catalogue_in_slices(manager, themes_root, monkeypatch, reads):
    import ui.settings_dialog as settings_dialog_module
    from ui.settings_dialog import SettingsDialog

    full = build_appearance_catalog(AppearanceFolders(themes_root))
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    pending = []
    monkeypatch.setattr(settings_dialog_module.ThreadManager, "single_shot",
                        staticmethod(lambda delay, callback: pending.append(callback)))
    monkeypatch.setattr(dialog, "_ensure_tab_built", lambda index, **_kw: None)    # the warm tabs are not this bar
    # One file a slice: every slice is short whatever the machine.
    monkeypatch.setattr(catalogs, "CATALOG_SLICE_BUDGET_S", 0.0)
    reads.clear()
    slices: list[int] = []
    dialog._start_background_tab_hydration()
    while pending:
        before = len(reads)
        pending.pop(0)()
        if len(reads) > before:
            slices.append(len(reads) - before)
    assert slices and max(slices) == 1, "each idle slice read one file"
    assert sum(slices) == len(full.entries) - 2, "every file but the selected one, once"
    assert get_current_appearance_catalog() == full
    assert sum(slices) == len(reads), "idle completed the catalogue: a reader reads nothing more"
    _destroy(dialog)
