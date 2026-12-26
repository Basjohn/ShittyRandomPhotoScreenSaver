"""The real SettingsDialog reopens on one current editing path (Settings bucket persistence contract).

Only the active tab/pill's last-open bucket (with the ancestors it needs) returns on reopen; a pill or tab the user
left presents closed. Drives the production dialog, its lazy tabs and its close path (sources configured, so close
captures the view as in use). Test-owned profile; no authored presets or values are asserted. Visualizer mode pages hold no buckets since
6 Nov (every mode is edited in its Studio), so the visualizer-bucket cases were retired with them.
"""
from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QWidget

from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
from ui.settings_dialog import SettingsDialog
from ui.widgets.continuous_border import BucketToggle
from core.settings.stored_values import thaw

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path):
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="bucket_reopen", storage_base_dir=tmp_path)
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "visualizers_enabled": True, "mode": "extruded_bubble",
                   "mode_activation": build_visualizer_mode_activation(["extruded_bubble", "shockwave_grid"])})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers", "steam"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    assert manager.flush(timeout=5.0)


def _dialog(manager):
    dialog = SettingsDialog(manager)
    QCoreApplication.processEvents()
    return dialog


def _close(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _page(dialog, key):
    index = dialog._tab_index_for_key(key)
    dialog._switch_tab(index)
    return dialog.content_stack.widget(index)


def _depth(toggle):
    depth, widget = 0, toggle.parentWidget()
    while widget is not None:
        depth += widget.__class__.__name__ == "BucketTreeBody"
        widget = widget.parentWidget()
    return depth


def _toggle(scope: QWidget, *titles):
    """The bucket reached by ``titles`` (a top-level title, then child titles inside its body)."""
    candidates = [t for t in scope.findChildren(BucketToggle) if t.text().startswith(titles[0])]
    toggle = min(candidates, key=_depth)
    for title in titles[1:]:
        toggle = next(t for t in toggle._srpss_bucket_body.findChildren(BucketToggle) if t.text() == title)
    return toggle


def _open(scope, *titles):
    for depth in range(1, len(titles) + 1):
        toggle = _toggle(scope, *titles[:depth])
        if not toggle.isChecked():
            toggle.setChecked(True)
        QCoreApplication.processEvents()


def _open_titles(scope):
    return sorted((t.text(), _depth(t)) for t in scope.findChildren(BucketToggle) if t.isChecked())


def test_sources_bucket_returns_only_while_its_tab_stays_current(manager):
    dialog = _dialog(manager)
    page = _page(dialog, "sources")
    _open(page, "Online Wallpaper Feeds")
    _close(dialog)
    dialog = _dialog(manager)
    page = dialog.content_stack.widget(dialog._tab_index_for_key("sources"))
    assert dialog.content_stack.currentIndex() == dialog._tab_index_for_key("sources")
    assert _toggle(page, "Online Wallpaper Feeds").isChecked()
    _page(dialog, "display")
    _close(dialog)
    dialog = _dialog(manager)
    page = _page(dialog, "sources")
    assert _open_titles(page) == []
    _close(dialog)


def test_nested_widget_leaf_returns_with_its_ancestor_and_a_new_pill_replaces_it(manager):
    dialog = _dialog(manager)
    page = _page(dialog, "widgets")
    tab = dialog.widgets_tab
    tab._on_subtab_clicked(tab._widget_section_index("steam"))
    _open(page, "Achievement Pulse", "Content")
    assert _open_titles(page) == [("Achievement Pulse", 0), ("Content", 1)]
    _close(dialog)

    dialog = _dialog(manager)
    page = dialog.content_stack.widget(dialog._tab_index_for_key("widgets"))
    # Exactly the leaf and the ancestor it needs; sibling cards and their children stay closed.
    assert _open_titles(page) == [("Achievement Pulse", 0), ("Content", 1)]
    assert _toggle(page, "Achievement Pulse", "Content").isChecked()

    tab = dialog.widgets_tab
    tab._on_subtab_clicked(tab._widget_section_index("clock"))
    QCoreApplication.processEvents()
    clock_titles = [t for t in tab.findChildren(BucketToggle)
                    if _depth(t) == 0 and t.isVisibleTo(page) and not t.isChecked()]
    title = clock_titles[0].text()
    _open(page, title)
    _close(dialog)
    dialog = _dialog(manager)
    page = dialog.content_stack.widget(dialog._tab_index_for_key("widgets"))
    assert [t for t, _d in _open_titles(page)] == [title]
    _close(dialog)


def _transition_with_advanced(tab, skip=()):
    """(nav key, Advanced toggle) of a transition pill whose page has an Advanced bucket."""
    from rendering.transition_settings import iter_transition_settings
    for key in tab._nav_buttons:
        if key in skip:
            continue
        tab._nav_buttons[key].click()          # as the user selects a pill
        QCoreApplication.processEvents()
        for spec in iter_transition_settings():
            toggle = getattr(tab, f"{spec.section}_advanced_toggle", None)
            group = getattr(tab, f"{spec.section}_group", None)
            if toggle is not None and group is not None and group.isVisibleTo(tab):
                return key, toggle
    raise AssertionError("no transition pill with an Advanced bucket")


def _advanced_of(tab, key):
    from ui.tabs.transitions_tab import transition_bucket_section
    return getattr(tab, f"{transition_bucket_section(key)}_advanced_toggle")


def test_transition_advanced_returns_on_its_pill_and_a_left_pill_presents_closed(manager):
    dialog = _dialog(manager)
    _page(dialog, "transitions")
    tab = dialog.transitions_tab
    first, toggle = _transition_with_advanced(tab)
    toggle.setChecked(True)
    _close(dialog)

    dialog = _dialog(manager)
    tab = dialog.transitions_tab
    assert tab._current_nav_key() == first
    assert _advanced_of(tab, first).isChecked()

    # Another pill becomes current; returning to the first finds its Advanced closed.
    second, _toggle2 = _transition_with_advanced(tab, skip=(first,))
    _close(dialog)
    dialog = _dialog(manager)
    tab = dialog.transitions_tab
    assert tab._current_nav_key() == second
    tab._nav_buttons[first].click()
    QCoreApplication.processEvents()
    assert not _advanced_of(tab, first).isChecked()
    _close(dialog)


def _visualizers_view(dialog):
    tab = dialog.visualizers_tab
    return tab.get_view_state(), tab


def test_visualizers_tab_opens_on_the_stored_mode_over_another_remembered_mode_page(manager):
    """Operator, 8 Dec (a live Neon Lake, the tab opened on Bubble): building the tab restores its remembered page, a
    mode page other than the live one, which moved the tab's page selection; the entry rule read that selection. The
    visit opens the stored mode's page and its preset, whatever page was remembered."""
    from core.settings.visualizer_presets import get_preset_names
    widgets = thaw(manager.get("widgets", {}))
    preset = min(1, len(get_preset_names("extruded_bubble")) - 1)       # an index, never an authored value
    widgets["spotify_visualizer"]["preset_extruded_bubble"] = preset
    manager.set("widgets", widgets)
    manager.set("ui.last_tab_key", "display")
    manager.set("ui.tab_state", {"visualizers": {"view_state": {"page": "mode", "mode_id": "shockwave_grid"}}})

    dialog = _dialog(manager)
    assert dialog.content_stack.currentIndex() == dialog._tab_index_for_key("display")
    _page(dialog, "visualizers")
    view, tab = _visualizers_view(dialog)
    assert view == {"page": "mode", "mode_id": "extruded_bubble"}
    assert tab._mode_pills["extruded_bubble"].isChecked()
    assert tab._get_visualizer_preset_slider("extruded_bubble").preset_index() == preset
    _close(dialog)


def test_visualizers_tab_opens_on_the_active_mode_and_its_preset(manager):
    """Operator, 7 Dec: entering the Visualizers tab preselects the active Visualizer's mode and preset. The first entry
    of a visit to Settings (also after the Setup page was left current the last time) opens the active mode's page with
    its preset row on the stored preset, and a later one comes back to the page left (24 Dec); with Enable Visualizers
    off there is no active Visualizer and the remembered page (Setup) stays (the control)."""
    from core.settings.visualizer_presets import get_preset_names
    widgets = thaw(manager.get("widgets", {}))
    preset = min(1, len(get_preset_names("extruded_bubble")) - 1)       # an index, never an authored value
    widgets["spotify_visualizer"]["preset_extruded_bubble"] = preset
    manager.set("widgets", widgets)

    dialog = _dialog(manager)
    _page(dialog, "visualizers")
    view, tab = _visualizers_view(dialog)
    assert view == {"page": "mode", "mode_id": "extruded_bubble"}
    assert tab._mode_pills["extruded_bubble"].isChecked()
    assert tab._get_visualizer_preset_slider("extruded_bubble").preset_index() == preset

    tab._setup_pill.click()                                             # leave Setup current, visit elsewhere
    QCoreApplication.processEvents()
    assert tab.get_view_state() == {"page": "setup"}
    _page(dialog, "display")
    _page(dialog, "visualizers")
    assert tab.get_view_state() == {"page": "setup"}                    # the same visit: the page one left

    tab._setup_pill.click()                                             # Settings reopening on the tab is a visit
    QCoreApplication.processEvents()
    _close(dialog)
    dialog = _dialog(manager)
    assert dialog.content_stack.currentIndex() == dialog._tab_index_for_key("visualizers")
    view, tab = _visualizers_view(dialog)
    assert view == {"page": "mode", "mode_id": "extruded_bubble"}

    tab._setup_pill.click()
    QCoreApplication.processEvents()
    tab.visualizers_enabled.setChecked(False)                           # no active Visualizer: the remembered page
    QCoreApplication.processEvents()
    _close(dialog)
    dialog = _dialog(manager)
    _view, tab = _visualizers_view(dialog)
    assert tab.get_view_state() == {"page": "setup"}
    _close(dialog)
