"""Plan 13.2t: the Visualizers tab's first visit does its build work once, on the real SettingsDialog (never shown).

The visit built the tab on the GUI thread in 0.37 s inside a Settings session. Three causes, each fixed at its owner and
each barred here structurally (never a timing): the tab's shared styles were bound after its whole tree existed, so
every descendant was styled a second time; the dialog restored the tab's remembered page at the build and the visit
then selected its page again (two hydrations, and a body built for a page the visit left); and four reads each copied
the whole widgets root for one leaf or the Visualizer section. Test-owned profile; values derived from the canonical
defaults, never pinned.
"""
from __future__ import annotations

from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication, QScrollArea

from core.animation import AnimationManager
from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, iter_visualizer_mode_descriptors
from core.settings.stored_values import thaw

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path, monkeypatch):
    from ui.styled_popup import StyledPopup

    monkeypatch.setattr(StyledPopup, "exec", lambda popup: 0)
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="visualizers_build_once", storage_base_dir=tmp_path)
    modes = [d.mode_id for d in iter_visualizer_mode_descriptors()]
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "visualizers_enabled": True, "mode": modes[0],
                   "mode_activation": build_visualizer_mode_activation(modes)})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    # Settings opens elsewhere, so the visit below is the tab's build.
    manager.set("ui.last_tab_key", "display")
    yield manager
    assert manager.flush(timeout=5.0)


def _dialog(manager):
    from ui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(manager, AnimationManager())
    QCoreApplication.processEvents()
    assert "visualizers_tab" not in dialog.__dict__, "the visit below must be the tab's build"
    return dialog


def _visit(dialog):
    dialog._switch_tab(dialog._tab_index_for_key("visualizers"), animate=False)
    QCoreApplication.processEvents()
    return dialog.visualizers_tab


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def test_the_tab_styles_are_bound_before_its_first_child(manager, monkeypatch):
    import ui.tabs.visualizers_tab as visualizers_tab

    seen: list[str] = []

    class RecordingScrollArea(QScrollArea):
        def __init__(self, parent=None):
            # The tab's first child: what its owner's stylesheet is when the tree starts.
            seen.append(parent.styleSheet() if parent is not None else "")
            super().__init__(parent)

    monkeypatch.setattr(visualizers_tab, "QScrollArea", RecordingScrollArea)
    dialog = _dialog(manager)
    tab = _visit(dialog)
    assert seen, "the tab builds its scroll area"
    assert tab.styleSheet(), "the tab owns its shared control styles"
    assert seen[0] == tab.styleSheet(), "bound before the first child, so the tree is styled once"
    _destroy(dialog)


def test_a_visit_selects_the_visualizer_page_once(manager, monkeypatch):
    from ui.tabs.visualizers_tab import VisualizersTab

    modes = [d.mode_id for d in iter_visualizer_mode_descriptors()]
    stored, remembered = modes[0], modes[1]
    # A remembered mode page other than the live one: the visit opens on the live mode (the entry rule).
    manager.set("ui.tab_state", {"visualizers": {"view_state": {"page": "mode", "mode_id": remembered}}})
    selected: list[str] = []
    original = VisualizersTab._select_mode_page

    def recording(self, mode_id):
        selected.append(mode_id)
        return original(self, mode_id)

    monkeypatch.setattr(VisualizersTab, "_select_mode_page", recording)
    dialog = _dialog(manager)
    tab = _visit(dialog)
    assert selected == [stored], "one selection per visit: the page the visit opens on"
    assert tab._vis_body_host.constructed_modes() == frozenset({stored}), "no body built for a page the visit left"
    assert tab._page_stack.currentWidget() is tab._mode_page
    _destroy(dialog)


def test_the_build_reads_no_copy_of_the_whole_widgets_root(manager, monkeypatch):
    dialog = _dialog(manager)
    keys: list[str] = []
    original = manager.get

    def recording(key, *args, **kwargs):
        keys.append(str(key))
        return original(key, *args, **kwargs)

    monkeypatch.setattr(manager, "get", recording)
    tab = _visit(dialog)
    monkeypatch.setattr(manager, "get", original)
    assert keys, "the visit reads the store"
    assert "widgets" not in keys, "each read takes the section or the leaf it needs"
    assert tab._page_stack.currentWidget() is tab._mode_page
    _destroy(dialog)


def test_a_page_that_fits_has_no_scroll_bar(manager):
    """The stack took the height of its tallest page (Setup), so a mode's one preset row scrolled into nothing."""
    dialog = _dialog(manager)
    tab = _visit(dialog)
    dialog.resize(1180, 700)                          # shorter than Setup, far taller than a mode's page
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)        # visible to Qt, never on a display
    dialog.show()
    bar = tab._scroll_area.verticalScrollBar()

    def settled_range():
        for _ in range(5):
            QCoreApplication.processEvents()
        return bar.maximum()

    tab._select_setup_page()
    assert settled_range() > 0 and tab._setup_page.isVisible() and not tab._mode_page.isVisible()
    tab._select_mode_page(next(iter(tab._mode_pills)))
    assert settled_range() == 0 and tab._mode_page.isVisible() and not tab._setup_page.isVisible()
    tab._select_setup_page()
    assert settled_range() > 0
    _destroy(dialog)
