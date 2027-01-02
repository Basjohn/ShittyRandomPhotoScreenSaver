"""Widget theme commits keep retained owners and match a fresh themed bind."""
from dataclasses import replace

import pytest

from ui.settings_theme_spec import Rgba
from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME
from ui.appearance_selection import rederive_active_appearance as _canonical_rederive
from tests.test_settings_live_apply_l2b import _bound, _card_properties, _close_runtime, _global, _shadows
from tests.test_settings_live_apply_l2b import live_rig  # noqa: F401
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401


def _light_theme():
    return replace(DEFAULT_DARK_WIDGET_THEME, theme_id="test:live-light", name="Live light",
                   colors={**DEFAULT_DARK_WIDGET_THEME.colors,
                           "card.background": Rgba(240, 240, 240, 210),
                           "card.text": Rgba(25, 25, 25, 240),
                           "card.border": Rgba(50, 50, 50, 255)})


@pytest.fixture
def restored_theme():
    prior = get_active_widget_theme()
    try:
        set_active_widget_theme(DEFAULT_DARK_WIDGET_THEME)
        yield
    finally:
        set_active_widget_theme(prior)


@pytest.mark.qt
@pytest.mark.parametrize("widget_id", ["clock", "media", "gmail", "reddit", "weather", "feeds",
                                      "system_stats", "achievement_pulse", "friend_pulse",
                                      "system_audio_osd", "abandonment_issues", "steam_progress"])
def test_theme_commit_matches_fresh_bind_without_replacing_family_owners(qt_app, restored_theme, widget_id):
    if widget_id == "feeds":
        from core.feeds.config import NEWS_WIDGET_IDS
        widget_id = NEWS_WIDGET_IDS[0]
    widgets = {widget_id: {"enabled": True}, "global": _global(),
               "family_activation": {"feeds": True}, "steam": {"enabled": True}}
    runtime, factory, binder, built = _bound(qt_app, 1800, widget_id, widgets, _shadows(), runtime_generation=1800)
    fresh = None
    try:
        assert widget_id in built
        retained = binder.presentation_for_widget_id(widget_id)
        owner_ids = (id(retained), id(retained.model), id(retained.item))
        before = retained.model.config
        from tests.test_settings_live_apply_l2b_coverage import _constant_properties
        constants = _constant_properties(retained.model)
        for theme in (_light_theme(), DEFAULT_DARK_WIDGET_THEME):
            set_active_widget_theme(theme)
            binder.apply_live_appearance(widgets, _shadows(), [widget_id], theme_changed=True)
            fresh = _bound(qt_app, 1801, widget_id, widgets, _shadows(), runtime_generation=1801)
            expected = fresh[2].presentation_for_widget_id(widget_id)
            assert expected is not None
            assert (id(retained), id(retained.model), id(retained.item)) == owner_ids
            assert retained.model.config == expected.model.config
            assert getattr(retained.model, "style", None) == getattr(expected.model, "style", None)
            assert getattr(retained.model, "theme_projection", None) == getattr(expected.model, "theme_projection", None)
            assert _constant_properties(expected.model) == constants
            assert _card_properties(retained) == _card_properties(expected)
            _close_runtime(qt_app, fresh[0], fresh[1])
            fresh = None
        assert retained.model.config == before
    finally:
        if fresh is not None:
            _close_runtime(qt_app, fresh[0], fresh[1])
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
@pytest.mark.parametrize("widget_id, role, drawn", [
    ("clock", "clock.separator", "separatorColor"), ("weather", "weather.separator", "separatorColor"),
    ("reddit", "reddit.age", "ageColor"), ("reddit", "reddit.separator", "separatorColor"),
    ("gmail", "gmail.sender", "senderColor"), ("gmail", "gmail.read_sender", "readSenderColor"),
    ("gmail", "gmail.read_subject", "readSubjectColor"), ("gmail", "gmail.timestamp", "timestampColor")])
def test_a_theme_that_differs_in_one_line_or_text_is_drawn(qt_app, restored_theme, widget_id, role, drawn):
    """These colours are in no config and no style: with nothing else to apply, the card has to be told of them."""
    from PySide6.QtTest import QSignalSpy

    widgets = {widget_id: {"enabled": True}, "global": _global()}
    runtime, factory, binder, _built = _bound(qt_app, 1802, widget_id, widgets, _shadows(), runtime_generation=1802)
    try:
        model = binder.presentation_for_widget_id(widget_id).model
        theme = replace(DEFAULT_DARK_WIDGET_THEME, theme_id="test:one-role",
                        colors={**DEFAULT_DARK_WIDGET_THEME.colors, role: Rgba(12, 200, 90, 255)})
        said = QSignalSpy(model.stateChanged)
        set_active_widget_theme(theme)
        binder.apply_live_appearance(widgets, _shadows(), [widget_id], theme_changed=True)
        assert said.count() == 1 and getattr(model, drawn).getRgb() == (12, 200, 90, 255)
        binder.apply_live_appearance(widgets, _shadows(), [widget_id], theme_changed=True)
        assert said.count() == 1
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
@pytest.mark.parametrize("component", ["ThemedText", "ShadowedText"])
def test_typography_notifies_existing_qml_bindings_once_and_restores_authored_font(qt_app, component):
    from pathlib import Path
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtTest import QSignalSpy
    from ui.theme_typography import WidgetThemeTypography, light_palette_font

    engine = QQmlEngine()
    typography = WidgetThemeTypography(False, engine)
    engine.rootContext().setContextProperty("widgetThemeTypography", typography)
    font_property = "sourceFont" if component == "ThemedText" else "font"
    effective = "font" if component == "ThemedText" else "effectiveFont"
    root = Path(__file__).resolve().parents[1] / "rendering/quick/qml"
    qml = QQmlComponent(engine)
    qml.setData((f'import QtQuick; import "."; {component} {{ '
                 f'{font_property}.family: "Jost"; {font_property}.pixelSize: 18 }}').encode(),
                QUrl.fromLocalFile(str(root / "test_fixture.qml")))
    item = qml.create()
    assert item is not None, qml.errors()
    spy = QSignalSpy(typography.lightChanged)
    try:
        original = item.property(font_property)
        assert typography.set_light(True)
        assert item.property(effective) == light_palette_font(original)
        assert not typography.set_light(True)
        assert spy.count() == 1
        assert typography.set_light(False)
        assert item.property(effective) == original
        assert item.property(font_property) == original
        assert spy.count() == 2
    finally:
        item.deleteLater()


def test_resolved_theme_is_held_until_close_and_keeps_the_generation(live_rig, restored_theme):
    from PySide6.QtCore import QCoreApplication

    live_rig.open()
    manager = live_rig.engine.display_manager
    generation = manager._runtime_generation
    set_active_widget_theme(_light_theme())
    live_rig.manager.set("widgets.clock.bg_color", [80, 90, 100, 120])
    QCoreApplication.sendPostedEvents()
    assert live_rig.order == ["park"]
    _close(live_rig)
    assert live_rig.stops == []
    assert live_rig.engine.display_manager is manager
    assert manager._runtime_generation == generation
    # The theme's typography and chrome still apply; the families are replaced by the renewal, not restyled.
    assert live_rig.order == ["park", "snapshot", "typography", "chrome", "renew", "unpark", "finish",
                              "overlays", "hud"]
    assert "activation" not in live_rig.order


@pytest.mark.parametrize("stage", ["typography", "chrome", "renewal"])
def test_theme_failure_names_its_stage_and_uses_existing_logged_rebuild(live_rig, restored_theme, caplog, stage):
    def fail(*args, **kwargs):
        raise RuntimeError("injected theme owner failure")

    manager = live_rig.live_manager
    owner, part = {"typography": (manager.look, "apply_typography"), "chrome": (manager.look, "apply_chrome"),
                   "renewal": (manager.renewal, "renew")}[stage]
    setattr(owner, part, fail)
    live_rig.open()
    set_active_widget_theme(_light_theme())
    with caplog.at_level("WARNING"):
        _close(live_rig)
    assert live_rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert any(stage in r.getMessage() and "not applied in place" in r.getMessage() for r in caplog.records)
    assert "unpark" not in live_rig.order


@pytest.mark.parametrize("metadata_only", [False, True])
def test_theme_noop_or_return_to_original_does_not_apply_or_fade(live_rig, restored_theme, metadata_only):
    live_rig.open()
    set_active_widget_theme(_light_theme())
    set_active_widget_theme(replace(DEFAULT_DARK_WIDGET_THEME, name="Different label") if metadata_only
                            else DEFAULT_DARK_WIDGET_THEME)
    _close(live_rig)
    assert live_rig.stops == []
    # No theme projection and no second fade (no typography, chrome, overlays or HUD); the close's renewal replaces the
    # families from the store, as every kept close does.
    assert live_rig.order == ["park", "snapshot", "renew", "unpark", "finish"]


@pytest.mark.qt
def test_visualizer_card_refresh_keeps_controller_engine_and_custom_rectangle(qt_app, restored_theme):
    from tests.test_qtquick_custom_layout_owner import _clock_unit, _clock_widgets, _configure_visualizer, _LiveCommitEngine
    from tests._visualizer_presentation import make_visualizer_owner
    from widgets.spotify_visualizer.visualizer_host_binding import resolve_visualizer_card_shadow_kwargs

    widgets = _clock_widgets()
    unit, factory = _clock_unit(qt_app, widgets, generation=1810)
    engine = _LiveCommitEngine()
    owner = make_visualizer_owner(unit.runtime, initial_mode="spectrum", bar_count=24,
                                   engine_factory=lambda _count: engine,
                                   card_shadow_kwargs=resolve_visualizer_card_shadow_kwargs(widgets, _shadows()))
    try:
        _configure_visualizer(owner)
        owner.place.configure_committed_layout(local_rect=(100., 120., 360., 240.), viewport_extent=(420., 280.))
        owner.bind(engine_generation=5, activation_id=6)
        initial = owner.place.resolve_ordinary_presentation()
        owner.place.apply_presentation(initial)
        identities = (id(owner), id(owner.controller), id(owner.controller.engine))
        set_active_widget_theme(_light_theme())
        expected = resolve_visualizer_card_shadow_kwargs(widgets, _shadows(3))
        assert owner.place.apply_card_chrome(expected)
        actual = unit.runtime.scene_controller.visualizer_surface.item.presentation
        assert actual.outer_rect == initial.outer_rect
        assert actual.viewport_extent == initial.viewport_extent
        assert actual.shell_style["background_color"] == expected["background_color"]
        assert actual.shell_style["border_color"] == expected["border_color"]
        assert (id(owner), id(owner.controller), id(owner.controller.engine)) == identities
        assert not owner.place.apply_card_chrome(expected)
        assert not owner.full_display.fading
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_theme_apply_keeps_real_manager_generation_windows_and_provider_owners(qt_app, restored_theme, two_displays):
    from engine.settings_live_apply import LiveApplyPlan, THEME, apply_live_appearance

    manager = two_displays

    def owners():
        return (id(manager), manager._runtime_generation,
                tuple((id(unit), id(unit.runtime), id(unit.runtime.window),
                       id(unit.runtime.widget_runtime_manager),
                       tuple((wid, id(unit.presenter.presentation_for_widget_id(wid).model),
                              id(getattr(unit.presenter.presentation_for_widget_id(wid).model, "_runtime_service", None)))
                             for wid in unit.presenter.bound_widget_ids)) for unit in manager.displays))

    before = owners()
    set_active_widget_theme(_light_theme())
    assert apply_live_appearance(manager, LiveApplyPlan(frozenset({THEME}), frozenset(), ()), lambda: None) is None
    qt_app.processEvents()
    assert owners() == before
    for unit in manager.displays:
        assert unit.runtime.scene_controller._factory._theme_typography.light


@pytest.mark.qt
@pytest.mark.parametrize("custom", [False, True])
def test_theme_font_geometry_matches_fresh_bind_and_preserves_custom(qt_app, restored_theme, custom):
    from tests.test_qtquick_custom_layout_owner import _clock_unit, _clock_widgets
    from core.settings.default_contract import require_canonical_default

    widgets = _clock_widgets()
    unit, factory = _clock_unit(qt_app, widgets, generation=1820)
    fresh = None

    def hydrate_custom(target):
        from rendering.quick.widgets.host import OverlayWidgetGeometry
        target.presenter.set_authored_layout_enabled(False)
        binding = next(binding for wid, binding in target.presenter._geometry_bindings if wid == "clock")
        rectangle = OverlayWidgetGeometry(80., 90., 320., 180.)
        binding.set_committed_rect(rectangle)
        target.runtime.scene_controller.ordinary_widget_host.presentation_for_model_identity(
            "clock").apply_custom_layout_size_payload({"font_size": 72})
        assert binding.policy.has_committed_rect
        assert target.presenter.presentation_for_widget_id("clock").geometry == rectangle

    try:
        if custom:
            hydrate_custom(unit)
        model = unit.presenter.presentation_for_widget_id("clock").model
        before = unit.presenter.presentation_for_widget_id("clock").geometry
        set_active_widget_theme(_light_theme())
        unit.runtime.scene_controller.apply_widget_theme_typography()
        unit.presenter.apply_live_appearance(widgets, require_canonical_default("widgets.shadows"), theme_changed=True)
        qt_app.processEvents()
        fresh = _clock_unit(qt_app, widgets, generation=1821)
        if custom:
            hydrate_custom(fresh[0])
        qt_app.processEvents()
        assert unit.presenter.presentation_for_widget_id("clock").model is model
        assert unit.presenter.presentation_for_widget_id("clock").geometry == fresh[0].presenter.presentation_for_widget_id("clock").geometry
        if custom:
            assert unit.presenter.presentation_for_widget_id("clock").geometry == before
            assert model.config.font_size == 72
    finally:
        if fresh is not None:
            fresh[0].retire()
            fresh[1].deleteLater()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_theme_admission_does_not_admit_an_authored_feed_geometry_change(qt_app, restored_theme):
    from core.feeds.config import NEWS_WIDGET_IDS
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable

    widget_id = NEWS_WIDGET_IDS[0]
    widgets = {widget_id: {"enabled": True}, "family_activation": {"feeds": True}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 1830, widget_id, widgets, _shadows(), runtime_generation=1830)
    try:
        assert widget_id in built
        retained = binder.presentation_for_widget_id(widget_id)
        before = retained.model.config, retained.model.style, _card_properties(retained)
        after = {**widgets, widget_id: {**widgets[widget_id],
                  "font_size": retained.model.config.font_size + 7}}
        set_active_widget_theme(_light_theme())
        with pytest.raises(LiveApplyUnavailable, match="cannot be moved live"):
            binder.apply_live_appearance(after, _shadows(), [widget_id], theme_changed=True)
        assert (retained.model.config, retained.model.style, _card_properties(retained)) == before
    finally:
        _close_runtime(qt_app, runtime, factory)


def test_store_only_theme_write_settles_through_canonical_activation_before_presentation(live_rig, restored_theme, monkeypatch):
    from ui import appearance_selection
    from ui.appearance_projection import appearance_from_projections
    from ui.appearance_theme import appearance_to_text
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME

    monkeypatch.setattr(appearance_selection, "rederive_active_appearance", _canonical_rederive)
    live_rig.open()
    edited = appearance_from_projections(DEFAULT_DARK_SETTINGS_THEME, _light_theme(), theme_id="custom")
    live_rig.manager.set("appearance", {**live_rig.manager.get("appearance"), "selected_id": "custom",
                                       "custom": appearance_to_text(edited)})
    assert get_active_widget_theme() == DEFAULT_DARK_WIDGET_THEME
    seen = []
    live_rig.live_manager.look.apply_typography = lambda: seen.append(get_active_widget_theme())
    _close(live_rig)
    assert live_rig.stops == []
    assert seen == [get_active_widget_theme()]
    assert seen[0].colors == _light_theme().colors


def test_another_theme_id_without_a_drawn_change_does_not_project_families(live_rig, restored_theme, monkeypatch):
    from ui import appearance_selection

    monkeypatch.setattr(appearance_selection, "rederive_active_appearance", _canonical_rederive)
    live_rig.open()
    from ui.appearance_active import get_active_appearance
    from ui.appearance_theme import appearance_to_text
    edited = replace(get_active_appearance(), theme_id="custom", name="The same look")
    live_rig.manager.set("appearance", {**live_rig.manager.get("appearance"), "selected_id": "custom",
                                       "custom": appearance_to_text(edited)})
    _close(live_rig)
    assert live_rig.stops == []
    assert live_rig.order == ["park", "snapshot", "renew", "unpark", "finish"]       # no family projection of its own


def test_a_canonical_resolution_failure_is_logged_and_rebuilds(live_rig, restored_theme, monkeypatch, caplog):
    from ui import appearance_selection

    def fail(_settings):
        raise ValueError("injected canonical theme resolution failure")

    monkeypatch.setattr(appearance_selection, "rederive_active_appearance", fail)
    live_rig.open()
    live_rig.manager.set("appearance.selected_id", "srpss:another")
    with caplog.at_level("WARNING"):
        _close(live_rig)
    assert live_rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert live_rig.order == ["park"]
    assert any("could not be resolved before dialog retirement" in record.getMessage() for record in caplog.records)


def test_unreadable_begin_theme_refuses_live_commit(live_rig, restored_theme, caplog):
    from engine import settings_session

    live_rig.open()
    live_rig.engine._settings_session.begin_widget_theme = settings_session._UNREAD
    with caplog.at_level("INFO"):
        _close(live_rig)
    assert live_rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert live_rig.order == ["park"]
    assert any("Widget theme state unreadable" in record.getMessage() for record in caplog.records)


def test_a_theme_choice_the_store_cannot_give_back_logs_recovery_and_finishes_retirement(live_rig, monkeypatch, caplog):
    from ui import appearance_selection

    monkeypatch.setattr(appearance_selection, "rederive_active_appearance", _canonical_rederive)
    live_rig.open()
    dialog = live_rig.dialog
    session = live_rig.engine._settings_session
    live_rig.manager.set("appearance.selected_id", "srpss:another")
    real_get = live_rig.manager.get

    def failing(key, *default):
        if key == "appearance":
            raise RuntimeError("injected theme read failure")
        return real_get(key, *default)

    monkeypatch.setattr(live_rig.manager, "get", failing)
    with caplog.at_level("WARNING"):
        _close(live_rig)
    assert session.theme_resolution_failure.endswith("injected theme read failure")
    assert live_rig.engine._settings_session is None
    assert live_rig.engine._active_settings_dialog is None
    assert dialog.closed == 1 and dialog.deleted == 1
    assert live_rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert live_rig.order == ["park"]
    assert any("could not be resolved before dialog retirement" in record.getMessage() for record in caplog.records)
