"""A double click on a Clock (``engine.clock_mode``): its face on this display, and in Custom that face's place."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtGui import QGuiApplication

from core.settings.settings_manager import SettingsManager
from engine.clock_mode import store_clock_mode, with_clock_mode
from rendering.custom_layout_contract import get_screen_signature, load_custom_layout_map
from tests._display_manager_doubles import bare_display_manager

OTHER = "serial:other"
PLACE = SimpleNamespace(x=100.4, y=60.6, width=300., height=300.)


@pytest.fixture
def here(qt_app):
    return get_screen_signature(QGuiApplication.primaryScreen())


@pytest.fixture
def store(tmp_path):
    made = SettingsManager(organization="SRPSSFocusedTests", application="ClockMode", storage_base_dir=tmp_path)
    made.set("widgets.clock.display_mode_overrides", {OTHER: "digital"})
    yield made
    assert made.flush(timeout=5.0)


def _saver(store, *, editing=False, **attributes):
    return bare_display_manager(
        settings_manager=store, _widgets_config_snapshot={"clock": {"position": "Top Left"}, "of this run": 1},
        _quick_custom_layout_owner=SimpleNamespace(is_active=editing), **attributes)


def _custom(store):
    store.set("widgets.clock.position", "Custom")


def _stored_places(store, display):
    return load_custom_layout_map(store.get("widgets"))["displays"].get(display, {}).get("clock", {})


def test_only_what_the_click_changed_is_written(store, here, monkeypatch):
    written = []
    real = store.set
    monkeypatch.setattr(store, "set", lambda key, value, **how: (written.append((key, how)), real(key, value, **how)))
    monkeypatch.setattr(store, "get_widgets_map", lambda: pytest.fail("a click copies no whole section"))
    face, saver = store.get("widgets.clock.display_mode"), _saver(store)
    store_clock_mode(saver, "clock", here, "analog", PLACE, {"font_size": 40})
    assert store.get("widgets.clock.display_mode_overrides") == {OTHER: "digital", here: "analog"}
    assert store.get("widgets.clock.display_mode") == face          # what the user set for it everywhere stays
    assert written == [("widgets.clock.display_mode_overrides", {"emit_change": False})]        # not in Custom: no place
    shown = saver._widgets_config_snapshot
    assert shown["clock"]["display_mode_overrides"][here] == "analog" and shown["of this run"] == 1
    written.clear()
    store_clock_mode(saver, "clock", here, "analog")
    assert written == []


def test_in_custom_each_face_keeps_a_place_of_its_own(store, here):
    _custom(store)
    saver = _saver(store)
    store_clock_mode(saver, "clock", here, "analog", PLACE, {"font_size": 40})
    store_clock_mode(saver, "clock", here, "digital", SimpleNamespace(x=5, y=6, width=200, height=80), {"font_size": 20})
    places, size = _stored_places(store, here), QGuiApplication.primaryScreen().geometry().size()
    assert places["analog"]["size_payload"]["font_size"] == 40 and places["digital"]["size_payload"]["font_size"] == 20
    assert places["analog"]["rect"]["x"] * size.width() == pytest.approx(100)
    assert places["digital"]["rect"]["width"] * size.width() == pytest.approx(200)
    assert saver._widgets_config_snapshot["custom_layout"]["displays"][here]["clock"].keys() == {"analog", "digital"}


def test_an_open_edit_keeps_its_places_and_the_face_is_stored(store, here):
    _custom(store)
    store_clock_mode(_saver(store, editing=True), "clock", here, "analog", PLACE, {"font_size": 40})
    assert store.get("widgets.clock.display_mode_overrides")[here] == "analog" and _stored_places(store, here) == {}


def test_a_display_that_is_gone_keeps_the_face_without_a_place(store, qt_app):
    _custom(store)
    store_clock_mode(_saver(store), "clock", "serial:unplugged", "analog", PLACE, {"font_size": 40})
    assert store.get("widgets.clock.display_mode_overrides")["serial:unplugged"] == "analog"
    assert _stored_places(store, "serial:unplugged") == {}


@pytest.mark.parametrize("widget_id, display, retired", [("weather", OTHER, False), ("clock", "", False),
                                                         ("clock", OTHER, True)])
def test_nothing_else_is_stored(store, widget_id, display, retired):
    before = store.get("widgets")
    store_clock_mode(_saver(store, _retired=retired), widget_id, display, "analog", PLACE, {})
    assert store.get("widgets") is before


def test_the_other_displays_keep_their_faces():
    assert with_clock_mode({OTHER: "digital"}, "serial:here", "analog") == {OTHER: "digital", "serial:here": "analog"}
    assert with_clock_mode({OTHER: "digital"}, OTHER, "digital") is None and with_clock_mode({}, OTHER, "digital") == {
        OTHER: "digital"}
