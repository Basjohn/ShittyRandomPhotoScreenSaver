"""Real never-shown Settings over the asynchronous engine session, test-owned profile only."""
from types import SimpleNamespace

import pytest

from engine import engine_handlers as handlers, settings_session as session
from tests.test_settings_session_l2d_revert import rig  # noqa: F401


@pytest.mark.parametrize("entry", [handlers.request_settings_requested, handlers.on_settings_requested,
                                    session.open_session])
def test_targeted_repeat_navigates_the_existing_dialog_and_keeps_runtime(rig, entry):
    rig.manager.set("widgets.family_activation.weather", True)
    rig.open()
    dialog, active, manager = rig.dialog, rig.engine._settings_session, rig.engine.display_manager
    dialog._switch_tab(dialog._tab_index_for_key("display"), animate=False)
    entry(rig.engine, target="weather_location")
    assert rig.dialog is dialog and rig.engine._settings_session is active
    assert rig.engine.display_manager is manager and rig.stops == []
    assert dialog.content_stack.currentIndex() == dialog._tab_index_for_key("widgets")
    assert dialog.widgets_tab.get_view_state()["subtab_id"] == "weather"
    assert hasattr(dialog.widgets_tab, "weather_location")


@pytest.mark.parametrize("target", ["", "weather_location"])
def test_repeat_request_raises_owned_studio_without_exposing_settings(rig, monkeypatch, caplog, target):
    from ui.studio.editor_controller import EditorController

    rig.open()
    raised = []
    monkeypatch.setattr(rig.dialog, "raise_", lambda: raised.append("settings"))
    studio = SimpleNamespace(presence=SimpleNamespace(widget=rig.dialog),
                             raise_surface=lambda: raised.append("studio"))
    monkeypatch.setattr(EditorController, "_active", studio)
    with caplog.at_level("INFO"):
        assert session.refocus_session(rig.engine, target=target) is (not bool(target))
    assert raised == ["studio"] and rig.stops == []
    if target:
        assert any("Target request refused while the owned Studio" in r.getMessage() for r in caplog.records)


def test_target_navigation_respects_pending_arrange_stay_and_guided_setup(rig, monkeypatch):
    from tests.test_arrange_unsaved_prompt import _layout_with_draft, _answer

    rig.manager.set("widgets.family_activation.weather", True)
    rig.open()
    dialog = rig.dialog
    monkeypatch.setattr(dialog, "isVisible", lambda: True)
    index, arrange = _layout_with_draft(dialog)
    asked = []
    _answer(monkeypatch, ["stay"], asked)
    handlers.request_settings_requested(rig.engine, target="weather_location")
    assert len(asked) == 1 and arrange.model.pending
    assert dialog.content_stack.currentIndex() == index and dialog._launch_target is None
    _answer(monkeypatch, ["discard"], asked)
    dialog.run_guided_setup()
    assert not arrange.model.pending and dialog._guided_setup_panel is not None
    panel = dialog._guided_setup_panel
    handlers.request_settings_requested(rig.engine, target="weather_location")
    assert dialog._guided_setup_panel is panel and rig.stops == []
    panel.close_setup(False)


def test_unknown_target_changes_no_navigation(rig):
    rig.open()
    index = rig.dialog.content_stack.currentIndex()
    assert not session.refocus_session(rig.engine, target="not_a_settings_target")
    assert rig.dialog.content_stack.currentIndex() == index and rig.stops == []


def test_unexpected_navigation_failure_is_logged_with_session_and_target(rig, monkeypatch, caplog):
    rig.open()
    def broken_navigation(_target):
        raise RuntimeError("navigation fault")
    monkeypatch.setattr(rig.dialog, "navigate_to_launch_target", broken_navigation)
    with caplog.at_level("ERROR"):
        assert not session.refocus_session(rig.engine, target="weather_location")
    failure = next(r for r in caplog.records if "Request on the open dialog failed" in r.getMessage())
    assert f"serial={rig.engine._settings_session.serial}" in failure.getMessage()
    assert "target=weather_location" in failure.getMessage() and failure.exc_info
    assert rig.stops == []


def test_disabled_widget_target_is_explicitly_refused_by_existing_capability_gate(rig, caplog):
    rig.manager.set("widgets.family_activation.weather", False)
    rig.open()
    with caplog.at_level("INFO"):
        assert not session.refocus_session(rig.engine, target="weather_location")
    assert rig.dialog.widgets_tab.get_view_state()["subtab_id"] != "weather"
    assert any("refused by section capability admission" in r.getMessage() for r in caplog.records)
    assert rig.stops == [] and rig.dialog._launch_target is None
