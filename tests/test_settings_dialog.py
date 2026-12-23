"""Tests for settings dialog."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import QApplication
from shiboken6 import Shiboken
import ui.settings_dialog as settings_dialog_module
from core.windows import secure_url_launcher
from ui.settings_dialog import SettingsDialog, CustomTitleBar, TabButton
from core.settings.settings_manager import SettingsManager
from core.settings.capability_activation import set_widget_family_activated
from core.animation import AnimationManager
from engine.runtime_destruction import RuntimeDestructionBarrier
from core.settings.stored_values import thaw


@pytest.fixture
def qapp():
    """Create QApplication for tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def settings_manager(tmp_path):
    """Create isolated settings manager that won't migrate from production QSettings."""
    return SettingsManager(application="test_dialog", storage_base_dir=tmp_path)


@pytest.fixture
def animation_manager():
    """Create animation manager."""
    return AnimationManager()


def test_custom_title_bar_creation(qapp):
    """Test custom title bar creation."""
    title_bar = CustomTitleBar()
    
    assert title_bar is not None
    assert title_bar.height() == 40
    assert hasattr(title_bar, 'title_label')
    assert hasattr(title_bar, 'minimize_btn')
    assert hasattr(title_bar, 'maximize_btn')
    assert hasattr(title_bar, 'close_btn')


def test_custom_title_bar_signals(qapp, qtbot):
    """Test custom title bar signals."""
    title_bar = CustomTitleBar()
    
    close_clicks = []
    minimize_clicks = []
    maximize_clicks = []
    
    title_bar.close_clicked.connect(lambda: close_clicks.append(True))
    title_bar.minimize_clicked.connect(lambda: minimize_clicks.append(True))
    title_bar.maximize_clicked.connect(lambda: maximize_clicks.append(True))
    
    # Simulate clicks
    title_bar.close_btn.click()
    title_bar.minimize_btn.click()
    title_bar.maximize_btn.click()
    
    assert len(close_clicks) == 1
    assert len(minimize_clicks) == 1
    assert len(maximize_clicks) == 1


def test_tab_button_creation(qapp):
    """Test tab button creation."""
    button = TabButton("Test Tab", "sources")
    
    assert button is not None
    assert button.text() == "Test Tab"
    assert button.isCheckable() is True
    assert button._tab_icon_widget is not None
    assert button._tab_icon_name == "sources"


def test_settings_dialog_creation(qapp, settings_manager, animation_manager):
    """Test settings dialog creation."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    assert dialog is not None
    assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert dialog.minimumSize().width() == 1280
    assert dialog.minimumSize().height() == 760


@pytest.mark.qt
def test_real_settings_dialog_delete_on_close_is_observed_before_modal_exec(
    qapp,
    qtbot,
    settings_manager,
    animation_manager,
):
    class _Engine:
        _terminal_shutdown_requested = False
        _pending_runtime_destruction_barrier = None

    engine = _Engine()
    dialog = SettingsDialog(settings_manager, animation_manager)
    # The contract is modal nested-loop + destruction ordering, not screen visibility.
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    signal_order = []
    barrier = RuntimeDestructionBarrier(
        engine,
        reason="settings_dialog_close",
        retiring_generation=None,
    )
    barrier.watch_qobject(dialog, label="SettingsDialog")
    dialog.destroyed.connect(lambda *_args: signal_order.append("destroyed"))
    barrier.seal()

    signal_order.append("exec")
    QTimer.singleShot(0, dialog.accept)
    dialog.exec()
    signal_order.append("returned")

    assert signal_order == ["exec", "destroyed", "returned"]
    assert Shiboken.isValid(dialog) is False
    qtbot.waitUntil(lambda: barrier.is_complete, timeout=2000)

    animation_manager.cleanup()


def test_settings_dialog_has_title_bar(qapp, settings_manager, animation_manager):
    """Test dialog has custom title bar."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    assert hasattr(dialog, 'title_bar')
    assert isinstance(dialog.title_bar, CustomTitleBar)


def test_settings_dialog_has_tabs(qapp, settings_manager, animation_manager):
    """Dialog exposes the current top-level tab set, including Visualizers."""
    dialog = SettingsDialog(settings_manager, animation_manager)

    # Layout (Arrange, layout slots, reset) follows Widgets; V7 promoted Visualizers to its
    # own top-level tab after it; the 3D Quality tab (3D detail for transitions and
    # Visualizers) follows Visualizers.
    expected_keys = [
        "sources",
        "display",
        "transitions",
        "widgets",
        "layout",
        "visualizers",
        "scene3d",
        "accessibility",
        "themes",
        "about",
        "quick_start",
    ]
    assert dialog._tab_keys == expected_keys

    for key in expected_keys:
        assert hasattr(dialog, f"{key}_tab_btn"), key

    # One button per key, in key order; the count follows _tab_keys rather than a
    # hard-coded number so adding/removing a tab updates in one place.
    assert len(dialog.tab_buttons) == len(dialog._tab_keys)
    assert dialog.tab_buttons == [
        dialog._tab_button_by_key[key] for key in dialog._tab_keys
    ]




def test_visualizers_navigation_mirrors_media_and_family_capabilities(
    qapp, settings_manager, animation_manager
):
    dialog = SettingsDialog(settings_manager, animation_manager)
    button = dialog.visualizers_tab_btn

    assert button.isEnabled()
    enabled_text_style = button._tab_text_label.styleSheet()

    widgets = thaw(settings_manager.get("widgets", {}))
    widgets = set_widget_family_activated(widgets, "media", True)
    widgets = set_widget_family_activated(widgets, "visualizers", False)
    settings_manager.set("widgets", widgets)
    dialog._refresh_visualizers_tab_eligibility()
    assert not button.isEnabled()
    assert button.toolTip() == "Enable Visualizers In Widgets"
    assert button._tab_text_label.styleSheet() != enabled_text_style

    widgets = thaw(settings_manager.get("widgets", {}))
    widgets = set_widget_family_activated(widgets, "visualizers", True)
    widgets = set_widget_family_activated(widgets, "media", False)
    settings_manager.set("widgets", widgets)
    dialog._refresh_visualizers_tab_eligibility()
    assert not button.isEnabled()
    assert button.toolTip() == "Enable Media In Widgets"

    widgets = thaw(settings_manager.get("widgets", {}))
    widgets = set_widget_family_activated(widgets, "media", True)
    widgets = set_widget_family_activated(widgets, "visualizers", True)
    settings_manager.set("widgets", widgets)
    dialog._refresh_visualizers_tab_eligibility()
    assert button.isEnabled()
    assert button.toolTip() == ""


def test_settings_dialog_has_content_stack(qapp, settings_manager, animation_manager):
    """Test dialog has stacked widget for content."""
    dialog = SettingsDialog(settings_manager, animation_manager)

    assert hasattr(dialog, 'content_stack')
    assert dialog.content_stack.count() == len(dialog._tab_keys)


def test_settings_dialog_default_tab(qapp, settings_manager, animation_manager):
    """Test dialog shows sources tab by default."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    assert dialog.sources_tab_btn.isChecked() is True
    assert dialog.content_stack.currentIndex() == 0


def test_settings_dialog_tab_switching(qapp, settings_manager, animation_manager):
    """Test tab switching functionality."""
    dialog = SettingsDialog(settings_manager, animation_manager)

    display_idx = dialog._tab_index_for_key("display")
    transitions_idx = dialog._tab_index_for_key("transitions")
    widgets_idx = dialog._tab_index_for_key("widgets")
    accessibility_idx = dialog._tab_index_for_key("accessibility")
    about_idx = dialog._tab_index_for_key("about")

    # Switch to display tab
    dialog._switch_tab(display_idx)
    assert dialog.display_tab_btn.isChecked() is True
    assert dialog.sources_tab_btn.isChecked() is False

    # Switch to transitions tab
    dialog._switch_tab(transitions_idx)
    assert dialog.transitions_tab_btn.isChecked() is True
    assert dialog.display_tab_btn.isChecked() is False

    # Switch to widgets tab
    dialog._switch_tab(widgets_idx)
    assert dialog.widgets_tab_btn.isChecked() is True
    assert dialog.transitions_tab_btn.isChecked() is False

    # Switch to accessibility tab
    dialog._switch_tab(accessibility_idx)
    assert dialog.tab_buttons[accessibility_idx].isChecked() is True
    assert dialog.widgets_tab_btn.isChecked() is False

    # Optional presets tab
    presets_idx = dialog._tab_index_for_key("presets")
    if presets_idx >= 0:
        dialog._switch_tab(presets_idx)
        assert dialog.tab_buttons[presets_idx].isChecked() is True
        assert dialog.tab_buttons[accessibility_idx].isChecked() is False

    # Switch to about tab
    dialog._switch_tab(about_idx)
    assert dialog.about_tab_btn.isChecked() is True
    if presets_idx >= 0:
        assert dialog.tab_buttons[presets_idx].isChecked() is False


def test_a_click_on_a_tab_changes_the_page_at_once(qapp, settings_manager, animation_manager):
    """The page stands when the click returns: nothing waits for a fade, and nothing is left to write to a dialog that
    closed meanwhile. The page's own state is restored and the tab remembered by then."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    index = dialog._tab_index_for_key("transitions")
    assert dialog.content_stack.currentIndex() != index
    restored = []
    restore = dialog._restore_tab_view_state
    dialog._restore_tab_view_state = lambda i, *args, **kwargs: (
        restored.append((i, dialog.content_stack.currentIndex())), restore(i, *args, **kwargs))

    dialog.transitions_tab_btn.click()                  # no event loop runs between the click and the checks

    assert dialog.content_stack.currentIndex() == index
    assert dialog.content_stack.currentWidget() is dialog.content_stack.widget(index)
    assert restored == [(index, index)]
    assert settings_manager.get("ui.last_tab_key") == "transitions"
    assert animation_manager.get_active_count() == 0


def test_settings_dialog_has_size_grip(qapp, settings_manager, animation_manager):
    """Test dialog has size grip for resizing."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    assert hasattr(dialog, 'size_grip')
    assert dialog.size_grip is not None


def test_settings_dialog_toggle_maximize(qapp, settings_manager, animation_manager):
    """Test maximize toggle functionality."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    initial_state = dialog._is_maximized
    dialog._toggle_maximize()
    assert dialog._is_maximized != initial_state
    
    dialog._toggle_maximize()
    assert dialog._is_maximized == initial_state


def test_settings_dialog_background_hydration_delay_respects_closing(
    qapp,
    settings_manager,
    animation_manager,
    monkeypatch,
):
    """Delayed settings hydration must not wake hidden tab work after close."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    callbacks = []
    scheduled_builds = []
    try:
        monkeypatch.setattr(
            settings_dialog_module.ThreadManager,
            "single_shot",
            staticmethod(lambda _delay, callback: callbacks.append(callback)),
        )
        monkeypatch.setattr(
            dialog,
            "_schedule_next_background_build",
            lambda: scheduled_builds.append(True),
        )
        dialog._background_tab_queue = [1]

        dialog._start_background_tab_hydration()
        assert len(callbacks) == 1

        dialog._closing = True
        callbacks[0]()

        assert scheduled_builds == []
    finally:
        dialog.deleteLater()


def test_settings_dialog_scheduled_background_build_respects_closing(
    qapp,
    settings_manager,
    animation_manager,
    monkeypatch,
):
    """Queued hidden-tab builds should clear instead of constructing after close."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    callbacks = []
    built = []
    try:
        monkeypatch.setattr(
            settings_dialog_module.ThreadManager,
            "single_shot",
            staticmethod(lambda _delay, callback: callbacks.append(callback)),
        )
        monkeypatch.setattr(dialog, "_ensure_tab_built", lambda index: built.append(index))
        dialog._background_tab_queue = [1]

        dialog._schedule_next_background_build()
        assert len(callbacks) == 1

        dialog._closing = True
        callbacks[0]()

        assert built == []
        assert dialog._background_tab_queue == []
        assert dialog._background_build_scheduled is False
    finally:
        dialog.deleteLater()


def test_settings_dialog_runtime_single_shot_wraps_bound_method_with_owner(
    qapp,
    settings_manager,
    animation_manager,
    monkeypatch,
):
    """Bound callbacks retain dialog lifecycle ownership without attribute errors."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    scheduled = []
    calls = []

    class _Receiver:
        def callback(self):
            calls.append(True)

    receiver = _Receiver()
    try:
        monkeypatch.setattr(
            settings_dialog_module.ThreadManager,
            "single_shot",
            staticmethod(lambda delay, callback: scheduled.append((delay, callback))),
        )

        dialog._schedule_runtime_single_shot(7, receiver.callback)

        assert len(scheduled) == 1
        delay, callback = scheduled[0]
        assert delay == 7
        assert getattr(callback, "_srpss_timer_owner", None) is dialog
        assert (
            getattr(callback, "_srpss_runtime_generation", None)
            == dialog._runtime_generation
        )
        callback()
        assert calls == [True]
    finally:
        dialog.deleteLater()


def test_resize_and_move_start_no_timers_and_close_saves_geometry_once(
    qapp, settings_manager, animation_manager, monkeypatch
):
    from PySide6.QtCore import QTimer
    settings_manager.set("sources.folders", ["C:/Pictures"])  # a normal close needs sources
    dialog = SettingsDialog(settings_manager, animation_manager)
    saves = []
    monkeypatch.setattr(dialog, "_save_geometry", lambda: saves.append(True))
    try:
        dialog.resize(1100, 780)
        dialog.move(40, 50)
        qapp.processEvents()
        assert not [t for t in dialog.findChildren(QTimer) if "debounce" in (t.objectName() or "")]
        assert not hasattr(dialog, "_resize_timer") and not hasattr(dialog, "_move_timer")
        assert saves == []
        from PySide6.QtGui import QCloseEvent
        dialog.closeEvent(QCloseEvent())  # never shown in tests, so deliver close directly
        assert saves == [True]
        settings_manager.set("sources.folders", [])
        monkeypatch.setattr(dialog, "isVisible", lambda: True)
        monkeypatch.setattr(dialog, "_show_no_sources_popup", lambda: None)
        refused = QCloseEvent()
        dialog.closeEvent(refused)  # the no-sources prompt refuses the close...
        assert not refused.isAccepted() and saves == [True, True]  # ...geometry is still saved
    finally:
        dialog._closing = True
        dialog.deleteLater()


def _warming_dialog(settings_manager, animation_manager, monkeypatch):
    """(dialog, its delayed calls as (delay, callback), the tabs built after its construction)."""
    settings_manager.set("sources.folders", ["C:/Pictures"])  # a normal close needs sources
    pending, built = [], []
    monkeypatch.setattr(settings_dialog_module.ThreadManager, "single_shot",
                        staticmethod(lambda delay, callback: pending.append((delay, callback))))
    dialog = SettingsDialog(settings_manager, animation_manager)
    monkeypatch.setattr(dialog, "_ensure_tab_built", lambda index, **_kwargs: built.append(index))
    return dialog, pending, built


def test_hidden_tabs_are_warmed_only_after_the_first_show_and_its_delay(
    qapp, settings_manager, animation_manager, monkeypatch
):
    """Warming never competes with the first use. The show event is delivered to a dialog that is not shown."""
    dialog, pending, built = _warming_dialog(settings_manager, animation_manager, monkeypatch)
    monkeypatch.setattr(dialog, "_apply_native_backdrop_theme", lambda _theme: None)
    monkeypatch.setattr(dialog, "_round_native_corners", lambda: None)
    monkeypatch.setattr(dialog._window_motion, "prepare_show", lambda **_kwargs: None)

    assert dialog._background_tab_queue and not dialog._background_hydration_started
    before = [delay for delay, _callback in pending]
    dialog.showEvent(QShowEvent())
    new = [delay for delay, _callback in pending[len(before):]]
    assert dialog._background_hydration_delay_ms > 0
    assert new.count(dialog._background_hydration_delay_ms) == 1
    dialog.showEvent(QShowEvent())                      # a second show starts nothing again
    assert [d for d, _c in pending].count(dialog._background_hydration_delay_ms) == before.count(
        dialog._background_hydration_delay_ms) + 1
    assert built == []


def test_closing_settings_drops_the_tabs_still_to_be_warmed(
    qapp, settings_manager, animation_manager, monkeypatch
):
    dialog, pending, built = _warming_dialog(settings_manager, animation_manager, monkeypatch)
    dialog._idle_steps.clear()                          # the first step is a tab
    dialog._start_background_tab_hydration()
    pending.pop()[1]()                                  # the delay is over: the first tab waits for its turn
    assert dialog._background_build_scheduled and dialog._background_tab_queue

    dialog.closeEvent(QCloseEvent())                    # never shown in tests, so deliver close directly
    assert dialog._background_tab_queue == []
    for _delay, callback in list(pending):
        callback()
    dialog._start_background_tab_hydration()
    assert built == [] and not dialog._background_build_scheduled


def test_settings_dialog_close_flushes_after_geometry_save(
    qapp,
    settings_manager,
    animation_manager,
    monkeypatch,
):
    """A completed Settings session acknowledges geometry before durability."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    order = []

    monkeypatch.setattr(dialog, "_has_image_sources", lambda: True)
    monkeypatch.setattr(dialog, "_save_geometry", lambda: order.append("geometry"))

    def _flush(*, timeout):
        order.append(("flush", timeout))
        return True

    monkeypatch.setattr(settings_manager, "flush", _flush)

    event = QCloseEvent()
    dialog.closeEvent(event)

    assert event.isAccepted() is True
    assert order == ["geometry", ("flush", 2.0)]


def test_settings_dialog_close_flushes_built_tab_before_manager_without_lazy_build(
    qapp,
    settings_manager,
    animation_manager,
    monkeypatch,
):
    """Tab-local coalesced edits must cross the close durability boundary first."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    order = []

    class _BuiltTab:
        def flush_pending_changes(self):
            order.append("tab")

    dialog.visualizers_tab = _BuiltTab()
    monkeypatch.setattr(dialog, "_has_image_sources", lambda: True)
    monkeypatch.setattr(dialog, "_save_geometry", lambda: order.append("geometry"))
    monkeypatch.setattr(
        dialog,
        "_get_tab_instance",
        lambda *_args, **_kwargs: pytest.fail("close must not build dormant tabs"),
    )

    def _flush(*, timeout):
        order.append(("manager", timeout))
        return True

    monkeypatch.setattr(settings_manager, "flush", _flush)

    event = QCloseEvent()
    dialog.closeEvent(event)

    assert event.isAccepted() is True
    assert order == ["geometry", "tab", ("manager", 2.0)]


@pytest.mark.parametrize("refresh", ["_refresh_visualizer_import_state", "_on_reset_to_defaults_clicked"])
def test_an_import_and_a_reset_reload_the_visualizers_tab_only_once_it_exists(
    qapp, settings_manager, animation_manager, refresh
):
    """Neither builds a tab nobody visited, and both refresh one that stands."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    built = set(dialog._built_tab_indices)
    getattr(dialog, refresh)()
    assert set(dialog._built_tab_indices) == built and dialog.__dict__.get("visualizers_tab") is None

    reloads = []
    dialog.visualizers_tab = SimpleNamespace(load_from_settings=lambda: reloads.append(True),
                                             set_family_capability_available=lambda *_args: None)
    getattr(dialog, refresh)()
    assert reloads == [True] and set(dialog._built_tab_indices) == built


def test_settings_dialog_restores_persisted_top_level_tab(qapp, settings_manager, animation_manager):
    """Persisted top-level tab selection should remain authoritative."""
    settings_manager.set('ui.last_tab_index', 3)

    dialog = SettingsDialog(settings_manager, animation_manager)

    assert dialog._initial_tab_index == 3
    assert dialog.content_stack.currentIndex() == 3
    assert dialog.widgets_tab_btn.isChecked() is True


def test_settings_dialog_background_hydration_only_warms_display_and_transitions(
    qapp, settings_manager, animation_manager
):
    """Keep hidden construction bounded; active pages and visualizers stay lazy."""
    dialog = SettingsDialog(settings_manager, animation_manager)

    # Before showEvent no queued callback fires. Only frequently visited UI
    # subscribers may be warmed: no Themes/About art or heavyweight widget UI.
    queued_keys = {dialog._tab_key_for_index(i) for i in dialog._background_tab_queue}
    assert queued_keys == {"display", "transitions"}
    assert {"sources", "widgets", "layout", "visualizers", "scene3d", "accessibility", "themes", "about", "quick_start"}.isdisjoint(queued_keys)

    # Neither excluded tab has been constructed: their stacked-widget slots are
    # still the placeholders installed at setup.
    for key in ("widgets", "visualizers"):
        idx = dialog._tab_keys.index(key)
        assert dialog.__dict__.get(f"{key}_tab") is None
        assert dialog.content_stack.widget(idx).objectName() == f"{key}_placeholder"

    # Building the Visualizers tab on demand must not eagerly construct any mode
    # body: no per-mode preset slider exists until a mode pill is selected.
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors

    vis = dialog.visualizers_tab
    assert vis is not None
    for descriptor in iter_visualizer_mode_descriptors():
        assert getattr(vis, descriptor.preset_slider_attr, None) is None


def test_settings_dialog_only_warms_selected_pages_and_keeps_other_pages_lazy(
    qapp, settings_manager, animation_manager, monkeypatch,
):
    """The delayed queue may construct Display/Transitions but no dormant pages."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    pending = []
    built = []
    try:
        monkeypatch.setattr(
            settings_dialog_module.ThreadManager,
            "single_shot",
            staticmethod(lambda delay, cb: pending.append((delay, cb))),
        )
        monkeypatch.setattr(
            dialog, "_ensure_tab_built", lambda index: built.append(dialog._tab_key_for_index(index)),
        )
        dialog._start_background_tab_hydration()
        assert len(pending) == 1
        delay, admit = pending.pop(0)
        assert delay == 1500
        admit()
        # The idle steps (plan 13.2t: the Studio warm-up and the theme catalogue's completion) run first, each in its
        # own short slice; then the two warm tabs, one per step.
        tab_steps = []
        while pending:
            assert len(pending) == 1
            delay, callback = pending.pop(0)
            idle = bool(dialog._idle_steps)
            assert delay == (dialog._idle_step_delay_ms if idle else 150)
            assert not (idle and tab_steps), "every idle step runs before the warm tabs"
            before = len(built)
            callback()
            if not idle:
                tab_steps.append(built[before:])
        assert tab_steps == [["display"], ["transitions"]]
        assert built == ["display", "transitions"]
        assert dialog.__dict__.get("about_tab") is None
        assert dialog.__dict__.get("themes_tab") is None
    finally:
        dialog._closing = True
        dialog.deleteLater()


def test_settings_dialog_active_tab_is_never_requeued_for_warmup(
    qapp, settings_manager, animation_manager,
):
    settings_manager.set("ui.last_tab_key", "transitions")
    dialog = SettingsDialog(settings_manager, animation_manager)
    try:
        assert dialog._tab_key_for_index(dialog._initial_tab_index) == "transitions"
        queued = [dialog._tab_key_for_index(i) for i in dialog._background_tab_queue]
        assert queued == ["display"]
    finally:
        dialog._closing = True
        dialog.deleteLater()


def test_settings_dialog_builds_widgets_tab_in_lazy_mode(qapp, settings_manager, animation_manager):
    """Settings dialog opts WidgetsTab into lazy section construction, seeded with its remembered view."""
    settings_manager.set("ui.tab_state", {"widgets": {"view_state": {"subtab_id": "clock"}}})
    dialog = SettingsDialog(settings_manager, animation_manager)
    tab = dialog.widgets_tab
    assert tab._lazy_sections is True
    assert tab._initial_view_state == dialog._initial_view_state_for_tab("widgets") == {"subtab_id": "clock"}


def test_settings_dialog_exposes_widgets_tab_via_lazy_accessor(qapp, settings_manager, animation_manager):
    dialog = SettingsDialog(settings_manager, animation_manager)

    tab = dialog.widgets_tab

    assert tab is not None
    assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "sources"


def test_settings_dialog_restores_media_on_widgets_and_visualizer_on_visualizers_tab(
    qapp, settings_manager, animation_manager
):
    """Media stays on WidgetsTab; the visualizer enable + active mode restore on
    the canonical top-level VisualizersTab owner (V7 rehost)."""
    settings_manager.set("widgets", {
        "media": {"enabled": True, "position": "Bottom Right", "monitor": "ALL"},
        "spotify_visualizer": {"enabled": False, "visualizers_enabled": True, "mode": "bubble"},
        "shadows": {"enabled": True, "text_enabled": True, "header_enabled": True},
        "global": {"card_border_width_px": 3},
    })

    dialog = SettingsDialog(settings_manager, animation_manager)

    # Media capability remains owned by WidgetsTab.
    assert dialog.widgets_tab.media_enabled.isChecked() is True

    # The Beat-Visualizer enable checkbox and the active mode now live on the
    # top-level VisualizersTab; the retired vis_mode_combo is gone, so the active
    # mode is read from the context-owned canonical id instead.
    vis = dialog.visualizers_tab
    assert vis.vis_enabled_checkbox.isChecked() is False
    assert vis._get_active_visualizer_mode() == "bubble"


def test_settings_dialog_hidden_close_skips_no_sources_popup(qapp, settings_manager, animation_manager):
    dialog = SettingsDialog(settings_manager, animation_manager)

    dialog.close()

    assert dialog.isVisible() is False


def test_settings_dialog_theme_loaded(qapp, settings_manager, animation_manager):
    """Test dialog has stylesheet applied."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    stylesheet = dialog.styleSheet()
    assert len(stylesheet) > 0
    assert "QDialog" in stylesheet or "#customTitleBar" in stylesheet


def test_settings_dialog_tab_button_clicks(qapp, settings_manager, animation_manager, qtbot):
    """Test clicking tab buttons switches tabs."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    
    # Click transitions button
    dialog.transitions_tab_btn.click()
    qtbot.wait(200)  # Wait for animation
    assert dialog.transitions_tab_btn.isChecked() is True
    
    # Click widgets button
    dialog.widgets_tab_btn.click()
    qtbot.wait(200)  # Wait for animation
    assert dialog.widgets_tab_btn.isChecked() is True


def test_about_tab_uses_visualizer_import_export_buttons(qapp, settings_manager, animation_manager):
    """About tab should expose visualizer import/export actions."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    dialog._switch_tab(dialog._tab_index_for_key("about"))

    assert hasattr(dialog, "export_visualizers_btn")
    assert hasattr(dialog, "import_visualizers_btn")
    assert not hasattr(dialog, "replace_visualizers_btn")


def test_settings_dialog_does_not_expose_legacy_presets_tab(
    qapp, settings_manager, animation_manager, monkeypatch
):
    dialog = SettingsDialog(settings_manager, animation_manager)

    assert "presets" not in dialog._tab_keys
    assert dialog._tab_index_for_key("presets") == -1


def test_open_logs_folder_uses_resolved_log_dir(
    qapp, settings_manager, animation_manager, tmp_path, monkeypatch
):
    dialog = SettingsDialog(settings_manager, animation_manager)
    opened = []
    log_dir = tmp_path / "runtime_logs"

    monkeypatch.setattr(settings_dialog_module, "get_log_dir", lambda: log_dir)
    monkeypatch.setattr(secure_url_launcher, "on_secure_desktop", lambda: False)
    monkeypatch.setattr(secure_url_launcher.QDesktopServices, "openUrl", lambda url: opened.append(url) or True)

    dialog._open_logs_folder()

    assert opened
    assert Path(opened[-1].toLocalFile()).resolve() == log_dir.resolve()
    assert log_dir.exists()


def test_a_folder_button_on_a_secure_desktop_says_where_the_folder_is(
    qapp, settings_manager, animation_manager, tmp_path, monkeypatch
):
    dialog = SettingsDialog(settings_manager, animation_manager)
    said = []
    monkeypatch.setattr(settings_dialog_module, "get_log_dir", lambda: tmp_path)
    monkeypatch.setattr(secure_url_launcher, "open_folder", lambda folder: f"copied {folder}")
    monkeypatch.setattr(settings_dialog_module.StyledPopup, "show_info", lambda *args, **_kw: said.append(args[1:]))

    dialog._open_logs_folder()

    assert said == [("Open Folder", f"copied {tmp_path}")]


def test_open_settings_folder_uses_public_settings_dir(
    qapp, settings_manager, animation_manager, monkeypatch
):
    dialog = SettingsDialog(settings_manager, animation_manager)
    opened = []

    monkeypatch.setattr(secure_url_launcher, "on_secure_desktop", lambda: False)
    monkeypatch.setattr(secure_url_launcher.QDesktopServices, "openUrl", lambda url: opened.append(url) or True)

    dialog._open_settings_folder()

    assert opened
    assert Path(opened[-1].toLocalFile()).resolve() == settings_manager.get_settings_dir().resolve()


def test_import_settings_reload_all_tabs_after_success(
    qapp, settings_manager, animation_manager, tmp_path, monkeypatch
):
    dialog = SettingsDialog(settings_manager, animation_manager)
    snapshot = tmp_path / "settings.sst"
    snapshot.write_text(json.dumps({"snapshot": {"ui": {"theme": "dark"}}}), encoding="utf-8")
    reloaded = []

    import ui.settings_import as importing

    # File choice and the category chooser live in ui.settings_import (tested
    # there); the dialog's job is to reload every tab after a successful import.
    monkeypatch.setattr(importing, "run_settings_import",
                        lambda parent, settings: settings.import_from_sst(str(snapshot), merge=True))
    monkeypatch.setattr(dialog, "_reload_all_tab_settings", lambda: reloaded.append(True))

    dialog._on_import_settings_clicked()
    assert reloaded == [True]

    monkeypatch.setattr(importing, "run_settings_import", lambda parent, settings: False)
    dialog._on_import_settings_clicked()  # cancelled or failed: no reload
    assert reloaded == [True]


def test_settings_dialog_restores_visualizer_builder_semantically_at_top(
    qapp, settings_manager, animation_manager
):
    """Round-trip state restores tab + builder, never a stale pixel offset."""
    settings_manager.set("ui.last_tab_index", 4)
    settings_manager.set(
        "ui.tab_state",
        {"visualizers": {"view_state": {"page": "mode", "mode_id": "bubble"}}},
    )
    # A legacy pixel scroll value may still exist in profiles from older builds.
    # It is deliberately ignored by the semantic restore contract.
    settings_manager.set("ui.last_tab_scroll", {"visualizers": 321})

    dialog = SettingsDialog(settings_manager, animation_manager)
    qapp.processEvents()

    assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "visualizers"
    visualizers = dialog.visualizers_tab
    assert visualizers.get_view_state() == {"page": "mode", "mode_id": "bubble"}
    qapp.processEvents()
    assert visualizers._scroll_area.verticalScrollBar().value() == 0


def test_settings_dialog_restores_widgets_pill_semantically_at_top(
    qapp, settings_manager, animation_manager
):
    settings_manager.set("ui.last_tab_index", 3)
    settings_manager.set(
        "ui.tab_state",
        {"widgets": {"view_state": {"subtab_id": "reddit", "subtab_scrolls": {7: 999}}}},
    )

    dialog = SettingsDialog(settings_manager, animation_manager)
    qapp.processEvents()

    assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "widgets"
    widgets = dialog.widgets_tab
    assert widgets.get_view_state().get("subtab_id") == "reddit"
    qapp.processEvents()
    assert widgets._scroll_area.verticalScrollBar().value() == 0


def test_settings_dialog_restores_transitions_pill_semantically_at_top(
    qapp, settings_manager, animation_manager
):
    settings_manager.set("ui.last_tab_index", 2)
    settings_manager.set("ui.last_tab_key", "transitions")
    settings_manager.set(
        "ui.tab_state",
        {"transitions": {"view_state": {"pill": "Slide"}}},
    )

    dialog = SettingsDialog(settings_manager, animation_manager)
    qapp.processEvents()

    assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "transitions"
    transitions = dialog.transitions_tab
    assert transitions.get_view_state() == {"pill": "Slide"}
    qapp.processEvents()
    assert transitions._scroll_area.verticalScrollBar().value() == 0


def test_settings_dialog_opens_themes_at_top_and_drops_the_page_an_older_version_remembered(
    qapp, settings_manager, animation_manager
):
    settings_manager.set("ui.last_tab_index", 6)
    settings_manager.set("ui.last_tab_key", "themes")
    settings_manager.set(
        "ui.tab_state",
        {"themes": {"view_state": {"page": "widgets"}}},
    )

    dialog = SettingsDialog(settings_manager, animation_manager)
    qapp.processEvents()

    assert dialog._tab_key_for_index(dialog.content_stack.currentIndex()) == "themes"
    themes = dialog.themes_tab
    assert themes.theme_list.isVisibleTo(themes)              # one page: there is nothing left to restore
    qapp.processEvents()
    assert themes._scroll_area.verticalScrollBar().value() == 0


def test_tab_switch_opens_scrolled_tab_at_top_without_a_timer(
    qapp, settings_manager, animation_manager, monkeypatch
):
    """The reset is synchronous and survives the switch's later layout pass."""
    from core.threading.manager import ThreadManager

    dialog = SettingsDialog(settings_manager, animation_manager)
    dialog.resize(900, 520)
    qapp.processEvents()
    widgets_index = dialog._tab_index_for_key("widgets")
    sources_index = dialog._tab_index_for_key("sources")
    dialog._switch_tab(widgets_index)
    for _ in range(5):
        qapp.processEvents()
    scrollbar = dialog.widgets_tab._scroll_area.verticalScrollBar()
    assert scrollbar.maximum() > 0
    dialog._switch_tab(sources_index)
    scrollbar.setValue(scrollbar.maximum())
    deferred = []
    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda *args, **kwargs: deferred.append(args)))
    dialog._switch_tab(widgets_index)
    assert scrollbar.value() == 0
    for _ in range(5):
        qapp.processEvents()
    assert scrollbar.value() == 0
    dialog._closing = True
    dialog.deleteLater()


def test_widgets_subtab_switch_opens_at_top_without_a_timer(qapp, settings_manager, animation_manager, monkeypatch):
    dialog = SettingsDialog(settings_manager, animation_manager)
    dialog.resize(900, 520)
    try:
        dialog._switch_tab(dialog._tab_index_for_key("widgets"))
        for _ in range(5):
            qapp.processEvents()
        tab = dialog.widgets_tab
        scrollbar = tab._scroll_area.verticalScrollBar()
        scheduled = []
        monkeypatch.setattr(tab, "_schedule_owned_single_shot", lambda *args: scheduled.append(args))
        scrollbar.setValue(max(1, scrollbar.maximum()))
        tab._on_subtab_changed(tab._current_subtab)
        assert scrollbar.value() == 0
        assert scheduled == []
    finally:
        dialog._closing = True
        dialog.deleteLater()


def test_accessibility_sections_line_up(qapp, settings_manager) -> None:
    """Dimming and Pixel Shift rows start at the same x (one shared section layout), each on its own pill's page."""
    from ui.tabs.accessibility_tab import AccessibilityTab

    from PySide6.QtCore import Qt
    tab = AccessibilityTab(settings_manager)
    try:
        tab.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)  # laid out, never on screen
        tab.resize(900, 700)
        tab.show()
        for _ in range(5):
            qapp.processEvents()
        def lefts(section, *widgets):
            tab.restore_view_state({"section": section})
            qapp.processEvents()
            assert all(widget.isVisible() for widget in widgets)
            return [widget.mapTo(tab, widget.rect().topLeft()).x() for widget in widgets]
        dimming = lefts("dimming", tab.dimming_enabled, tab.dimming_opacity_slider)
        assert dimming == lefts("pixel_shift", tab.pixel_shift_enabled, tab.pixel_shift_rate_slider)
    finally:
        tab.hide()
        tab.deleteLater()


def test_widgets_tab_save_batching_keeps_one_timer_and_flushes_on_close(qapp, settings_manager, animation_manager, monkeypatch):
    """Rapid edits leave one live coalescing timer; closing Settings writes the pending edit."""
    dialog = SettingsDialog(settings_manager, animation_manager)
    try:
        dialog._switch_tab(dialog._tab_index_for_key("widgets"))
        for _ in range(3):
            qapp.processEvents()
        tab = dialog.widgets_tab
        writes = []
        monkeypatch.setattr(tab, "_save_settings_now", lambda token=None: writes.append(token))
        handles = []
        for _ in range(5):  # a slider drag
            tab._save_settings()
            handles.append(tab._save_coalesce_handle)
        assert [h.active for h in handles] == [False, False, False, False, True]
        tab.flush_pending_changes()  # what Settings' close path calls
        assert writes == [None] and not handles[-1].active
    finally:
        dialog._closing = True
        dialog.deleteLater()


def test_visualizer_scroll_restore_waits_for_the_range_not_a_timer(qapp) -> None:
    from types import SimpleNamespace
    from PySide6.QtWidgets import QScrollBar
    from ui.tabs.visualizer_settings_context import VisualizerSettingsContextMixin

    owner = SimpleNamespace()
    bar = QScrollBar()
    bar.setRange(0, 100)
    VisualizerSettingsContextMixin._restore_scroll_when_reachable(owner, bar, 400)
    assert bar.value() == 100 or bar.value() == 0  # not reachable yet: nothing forced
    bar.setRange(0, 300)
    assert bar.value() != 400
    bar.setRange(0, 900)  # the mode body finished laying out
    assert bar.value() == 400
    assert owner._pending_scroll_restore is None
    bar.setRange(0, 1000)
    bar.setValue(10)
    bar.setRange(0, 1100)
    assert bar.value() == 10  # the one-shot restore disconnected itself
