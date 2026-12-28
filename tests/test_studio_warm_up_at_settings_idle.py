"""Plan 13.2t/13.2s: what the first Studio open imports and derives is done at Settings' idle, on the real
SettingsDialog (never shown).

The first Studio open in a process imported the Studio's modules and its mode's adapter, then derived the chrome theme,
on the GUI thread while the user waited. Now the dialog's idle queue does it after the open, one short step at a time:
the constructor runs none of it, the idle steps import every shared Studio module and the stored mode's adapter
module, and they leave the theme derived, so the open's theme is a lookup. Test-owned profile; the mode and the module
list are read from the registry and the warm-up's own list, never pinned.
"""
from __future__ import annotations

import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, iter_visualizer_mode_descriptors
from core.settings.stored_values import thaw

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path):
    from ui.studio.registry import studio_modes

    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="studio_warm_up_idle", storage_base_dir=tmp_path)
    modes = [d.mode_id for d in iter_visualizer_mode_descriptors()]
    studio_mode = next(entry.mode_id for entry in studio_modes() if entry.mode_id in modes)
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "mode": studio_mode,
                   "mode_activation": build_visualizer_mode_activation(modes)})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    manager.set("ui.last_tab_key", "display")
    yield manager
    assert manager.flush(timeout=5.0)


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _run_idle_queue(dialog, monkeypatch):
    import ui.settings_dialog as settings_dialog_module

    pending = []
    monkeypatch.setattr(settings_dialog_module.ThreadManager, "single_shot",
                        staticmethod(lambda delay, callback: pending.append(callback)))
    monkeypatch.setattr(dialog, "_ensure_tab_built", lambda index, **_kw: None)    # the warm tabs are not this bar
    dialog._start_background_tab_hydration()
    while pending:
        pending.pop(0)()


def test_settings_idle_imports_the_first_studio_open_and_its_mode(manager, monkeypatch):
    import ui.studio.warm_up as warm_up
    from ui.settings_dialog import SettingsDialog
    from ui.studio.registry import studio_modes

    imported: list[str] = []
    monkeypatch.setattr(warm_up, "import_module", lambda name: imported.append(name))
    dialog = SettingsDialog(manager)
    assert imported == [], "the constructor imports nothing for the Studio: the warm-up is idle work"
    _run_idle_queue(dialog, monkeypatch)
    mode = manager.get("widgets.spotify_visualizer.mode")
    adapter_module = next(entry.factory for entry in studio_modes() if entry.mode_id == mode).partition(":")[0]
    assert set(warm_up.STUDIO_OPEN_MODULES) <= set(imported)
    assert adapter_module in imported, "the stored mode's adapter module is imported at idle"
    _destroy(dialog)


def test_no_step_brings_many_modules_at_once():
    """A step holds the window as long as its imports take: 36 of ours in one, and 112 of others, took a quarter of a second. Counted in a
    process of its own, as Settings alone starts. A package of others' (numpy) comes whole."""
    script = """
import importlib, sys
from PySide6.QtWidgets import QApplication
app = QApplication([])
import ui.settings_dialog
from ui.studio.warm_up import STUDIO_OPEN_MODULES
ours = lambda: {name for name in sys.modules if name.partition(".")[0] in ("core", "engine", "rendering", "ui", "utils", "widgets")}
for name in STUDIO_OPEN_MODULES:
    before = ours()
    importlib.import_module(name)
    print(len(ours() - before), name)
"""
    run = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    brought = {name: int(count) for count, name in (line.split() for line in run.stdout.splitlines() if line[:1].isdigit())}
    assert brought and max(brought.values()) <= 24, sorted(brought.items(), key=lambda row: -row[1])[:5]


def test_settings_idle_derives_the_studio_theme_the_open_reads(manager, monkeypatch):
    import ui.studio.theme as studio_theme_module
    from ui.settings_dialog import SettingsDialog
    from ui.settings_theme_runtime import get_active_settings_theme

    dialog = SettingsDialog(manager)
    monkeypatch.setattr(studio_theme_module, "_derivations", [])            # no earlier test's derivation counts
    _run_idle_queue(dialog, monkeypatch)
    derivations = []
    original = studio_theme_module._derive_studio_theme
    monkeypatch.setattr(studio_theme_module, "_derive_studio_theme",
                        lambda theme: derivations.append(theme) or original(theme))
    # The open's theme provider (ui/studio/settings_link.py open_mode_studio) is studio_theme on the active theme.
    # The Theme Studio's is the fixed one, with a colour of its own for what it marks on its stage.
    tokens, fixed = studio_theme_module.studio_theme(), studio_theme_module.fixed_studio_theme()
    assert derivations == [], "the open's theme is the one derived at idle"
    assert fixed == {**original(studio_theme_module.fixed_settings_theme()), "stageMark": studio_theme_module.STAGE_MARK}
    assert tokens == original(get_active_settings_theme()), "the kept tokens are the derivation's own"
    _destroy(dialog)
