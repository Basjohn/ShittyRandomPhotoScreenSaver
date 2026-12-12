"""Plan 13.2t: the theme catalogues are read off the Settings dialog's constructor, on the real SettingsDialog (never
shown).

The constructor parsed every Settings theme file and every Widget theme file (0.41 s of a 1 s open in the saver's
Settings session), although the saver had already published the Widget catalogue at its startup. Now:

- the constructor parses the selected Settings theme's file only; the rest of the catalogue is read once in the
  session, at idle after Settings is shown, in slices (or by its first reader, if one comes first), and is the same
  catalogue a full build gives;
- the Widget catalogue is read once and reused while its files are unchanged; a written theme file (the product's
  own writers or anything else) makes the next reader read it again.

A test-owned profile and theme tree (copies of a few packaged theme files); counts are derived from that tree, never
pinned.
"""
from __future__ import annotations

import shutil

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.animation import AnimationManager
from core.settings.settings_manager import SettingsManager

pytestmark = pytest.mark.qt

_FILES = 6


@pytest.fixture
def themes_root(tmp_path):
    from ui.settings_theme_io import discover_settings_theme_files
    from ui.settings_theme_paths import resolve_settings_themes_directory
    from ui.widget_theme_io import discover_widget_theme_files
    from ui.widget_theme_paths import resolve_widget_themes_directory

    packaged = resolve_settings_themes_directory(None)
    settings_files = [path for path in discover_settings_theme_files(packaged)
                      if path.name.casefold() != "default dark.srtheme"][:_FILES]
    widget_files = [path for path in discover_widget_theme_files(resolve_widget_themes_directory(packaged))
                    if path.name.casefold() != "default dark.srwtheme"][:_FILES]
    if len(settings_files) < 3 or len(widget_files) < 3:
        pytest.skip("needs packaged theme files to build catalogues from")
    root = tmp_path / "themes"
    (root / "widgets").mkdir(parents=True)
    for path in settings_files:
        shutil.copy2(path, root / path.name)
    for path in widget_files:
        shutil.copy2(path, root / "widgets" / path.name)
    return root


@pytest.fixture
def manager(tmp_path, themes_root):
    from ui.settings_theme_catalog import SETTINGS_THEME_SELECTION_KEY

    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="theme_catalogs_off_open", storage_base_dir=tmp_path / "profile")
    # A file theme is selected, so the constructor's one parse is a real file.
    selected = sorted(path.name for path in themes_root.glob("*.srtheme"))[1]
    manager.set(SETTINGS_THEME_SELECTION_KEY, f"file:{selected}")
    yield manager
    assert manager.flush(timeout=5.0)


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _count_parses(monkeypatch, module, name):
    calls: list[str] = []
    original = getattr(module, name)

    def counting(path, *args, **kwargs):
        calls.append(str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(module, name, counting)
    return calls


def _publish_widget_catalogue_as_the_saver_does(manager, themes_root):
    from ui.settings_theme_catalog import read_persisted_theme_id
    from ui.widget_theme_paths import resolve_widget_themes_directory
    from ui.widget_theme_selection import activate_persisted_widget_theme

    activate_persisted_widget_theme(manager, resolve_widget_themes_directory(themes_root),
                                    settings_theme_id=read_persisted_theme_id(manager))


def test_the_constructor_parses_only_the_selected_settings_theme(manager, themes_root, monkeypatch):
    import ui.settings_theme_catalog as catalog_module
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import build_settings_theme_catalog, get_current_settings_theme_catalog
    from ui.settings_theme_runtime import get_active_settings_theme

    _publish_widget_catalogue_as_the_saver_does(manager, themes_root)
    full = build_settings_theme_catalog(themes_root)
    selected = str(manager.get(catalog_module.SETTINGS_THEME_SELECTION_KEY)).removeprefix("file:")
    parses = _count_parses(monkeypatch, catalog_module, "load_settings_theme_file")
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    assert [path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for path in parses] == [selected], \
        "the constructor reads the selected theme's file and no other"
    assert get_active_settings_theme() == full.entry_by_id(f"file:{selected}").theme, \
        "the selected theme is active before the first widget"

    # The first reader gets the whole catalogue, the same one a full build gives, each file read once.
    published = get_current_settings_theme_catalog()
    assert [entry.theme_id for entry in published.entries] == [entry.theme_id for entry in full.entries]
    assert [entry.theme for entry in published.entries] == [entry.theme for entry in full.entries]
    assert len(parses) == len(full.entries) - 1, "the completion did not read the selected file again"
    _destroy(dialog)


def test_settings_idle_reads_the_rest_of_the_catalogue_in_slices(manager, themes_root, monkeypatch):
    import ui.settings_dialog as settings_dialog_module
    import ui.settings_theme_catalog as catalog_module
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_catalog import build_settings_theme_catalog

    _publish_widget_catalogue_as_the_saver_does(manager, themes_root)
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    full = build_settings_theme_catalog(themes_root)
    pending = []
    monkeypatch.setattr(settings_dialog_module.ThreadManager, "single_shot",
                        staticmethod(lambda delay, callback: pending.append(callback)))
    monkeypatch.setattr(dialog, "_ensure_tab_built", lambda index, **_kw: None)    # the warm tabs are not this bar
    # One file a slice: every slice is short whatever the machine.
    monkeypatch.setattr(catalog_module, "CATALOG_SLICE_BUDGET_S", 0.0)
    parses = _count_parses(monkeypatch, catalog_module, "load_settings_theme_file")
    slices: list[int] = []
    dialog._start_background_tab_hydration()
    while pending:
        before = len(parses)
        pending.pop(0)()
        if len(parses) > before:
            slices.append(len(parses) - before)
    assert catalog_module._current_settings_theme_catalog.entries == catalog_module.get_current_settings_theme_catalog(
    ).entries, "idle completed the catalogue: a reader reads nothing more"
    assert [entry.theme_id for entry in catalog_module._current_settings_theme_catalog.entries] == [
        entry.theme_id for entry in full.entries]
    assert slices and max(slices) == 1, "each idle slice read one file"
    assert sum(slices) == len(full.entries) - 2, "every file but the selected one, once"
    _destroy(dialog)


def test_the_dialog_reuses_the_published_widget_catalogue_until_a_file_is_written(manager, themes_root, monkeypatch):
    import ui.widget_theme_catalog as widget_catalog_module
    from ui.settings_dialog import SettingsDialog
    from ui.widget_theme_catalog import get_current_widget_theme_catalog
    from ui.widget_theme_io import load_widget_theme_file, save_widget_theme_file

    _publish_widget_catalogue_as_the_saver_does(manager, themes_root)
    published = get_current_widget_theme_catalog()
    assert len(published.entries) > 2
    parses = _count_parses(monkeypatch, widget_catalog_module, "load_widget_theme_file")
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    assert parses == [], "the saver's catalogue is reused: its files are unchanged"
    assert get_current_widget_theme_catalog() is published
    _destroy(dialog)

    # The product's own writer rewrites one file: the next open reads the catalogue again.
    target = sorted((themes_root / "widgets").glob("*.srwtheme"))[0]
    save_widget_theme_file(load_widget_theme_file(target), target)
    dialog = SettingsDialog(manager, AnimationManager(), themes_directory=themes_root)
    assert parses, "a written theme file is read again"
    assert [entry.theme_id for entry in get_current_widget_theme_catalog().entries] == [
        entry.theme_id for entry in published.entries]
    _destroy(dialog)
