"""H family/runtime binder bars.

These prove the thin per-display ordinary-family presentation binder connects the
existing destination pieces exactly once: the single display-owned
``WidgetRuntimeManager`` gates capability effectiveness, the existing
``Retained*Presentation`` constructors build items into the real
``OrdinaryWidgetPresentationHost``, per-instance ``enabled`` stays distinct from
family effectiveness, and retirement drops every held item exactly once.
"""

from __future__ import annotations

import pytest
from core.settings.default_contract import require_canonical_default

from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.widgets.family_binder import (
    AbandonmentIssuesFamilyAdapter,
    AchievementPulseFamilyAdapter,
    ClockFamilyAdapter,
    FriendPulseFamilyAdapter,
    GamesYouFollowFamilyAdapter,
    GmailFamilyAdapter,
    MediaFamilyAdapter,
    OrdinaryFamilyPresentationBinder,
    RedditFamilyAdapter,
    SystemStatsFamilyAdapter,
    WeatherFamilyAdapter,
    default_ordinary_family_adapters,
)
from rendering.quick.widgets.host import OverlayWidgetGeometry


_DISPLAY_BOUNDS = OverlayWidgetGeometry(0.0, 0.0, 1920.0, 1080.0)


def _widgets_config(**overrides) -> dict:
    config = {
        "clock": {"enabled": True, "font_size": 48},
        "clock2": {"enabled": False},
        "clock3": {"enabled": False},
    }
    config.update(overrides)
    return config


def _geometry_resolver(widget_id: str) -> OverlayWidgetGeometry:
    lane = {"clock": 0, "clock2": 1, "clock3": 2}.get(widget_id, 0)
    return OverlayWidgetGeometry(120.0 + lane * 40.0, 90.0, 300.0, 160.0)


def _make_runtime(qt_app, generation: int, *, screen_index: int = 0):
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=screen_index,
        runtime_generation=generation,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    return runtime, factory


def _binder(runtime, **overrides) -> OrdinaryFamilyPresentationBinder:
    kwargs = dict(
        host=runtime.scene_controller.ordinary_widget_host,
        runtime_manager=runtime.widget_runtime_manager,
        geometry_resolver=_geometry_resolver,
        display_bounds=_DISPLAY_BOUNDS,
        display_identity="screen:a",
        screen_index=runtime.screen_index,
        shadow_values={**require_canonical_default("widgets.shadows"), "enabled": True, "direction": "SE"},
    )
    kwargs.update(overrides)
    return OrdinaryFamilyPresentationBinder(**kwargs)


@pytest.mark.qt
def test_binder_builds_only_enabled_instances_into_the_host(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 80)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, adapters=(ClockFamilyAdapter(),))

        built = binder.bind(_widgets_config(clock2={"enabled": True}))

        # clock + clock2 are enabled; clock3 stays off. Effectiveness admits the
        # family; per-instance enabled selects the instances.
        assert built == ("clock", "clock2")
        assert host.live_count == 2
        assert set(host.model_identities()) == {"clock", "clock2"}
        assert binder.live_count == 2
        assert binder.presentation_for_widget_id("clock") is not None
        assert binder.presentation_for_widget_id("clock2") is not None
        assert binder.presentation_for_widget_id("clock3") is None
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_binder_routes_each_enabled_instance_to_its_effective_monitor(qt_app) -> None:
    runtime_a, factory_a = _make_runtime(qt_app, 89, screen_index=0)
    runtime_b, factory_b = _make_runtime(qt_app, 90, screen_index=1)
    config = _widgets_config(
        clock={"enabled": True, "monitor": "1"},
        clock2={"enabled": True, "monitor": "2"},
    )
    try:
        binder_a = _binder(runtime_a, adapters=(ClockFamilyAdapter(),))
        binder_b = _binder(runtime_b, adapters=(ClockFamilyAdapter(),))

        assert binder_a.bind(config) == ("clock",)
        assert binder_b.bind(config) == ("clock2",)
        assert runtime_a.scene_controller.ordinary_widget_host.live_count == 1
        assert runtime_b.scene_controller.ordinary_widget_host.live_count == 1
    finally:
        runtime_b.close_runtime()
        factory_b.deleteLater()
        runtime_a.close_runtime()
        factory_a.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_binder_uses_physical_assignment_after_first_monitor_disappears(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 189, screen_index=0)
    config = _widgets_config(
        clock={"enabled": True, "monitor": "1"},
        clock2={"enabled": True, "monitor": "2"},
        monitor_bindings={
            "clock": {"monitor": "1", "screen": "screen:missing"},
            "clock2": {"monitor": "2", "screen": "screen:survivor"},
        },
    )
    try:
        binder = _binder(runtime, adapters=(ClockFamilyAdapter(),), display_identity="screen:survivor")
        assert binder.bind(config) == ("clock2",)
        assert runtime.scene_controller.ordinary_widget_host.model_identities() == ("clock2",)
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_binder_mid_generation_retirement_drops_media_service_group_without_qt() -> None:
    class _Presentation:
        def __init__(self) -> None:
            self.retired = 0

        def retire(self) -> bool:
            self.retired += 1
            return True

    class _RuntimeManager:
        def __init__(self) -> None:
            self.retired: list[str] = []

        def retire_widget_service(self, widget_id: str) -> bool:
            self.retired.append(widget_id)
            return True

    presentation = _Presentation()
    manager = _RuntimeManager()
    binder = OrdinaryFamilyPresentationBinder.__new__(OrdinaryFamilyPresentationBinder)
    binder._retired = False
    binder._runtime_manager = manager
    binder._bound = [presentation]
    binder._bound_widget_ids = ["media"]
    binder._presented_inputs = {"media": ({}, {})}
    binder._presented_configs = {"media": {}}

    assert binder.retire_widget("media") is True
    assert binder._presented_inputs == {}
    assert binder._presented_configs == {}
    assert presentation.retired == 1
    assert binder._bound == []
    assert binder._bound_widget_ids == []
    assert manager.retired == ["media", "spotify_volume", "mute_button"]


@pytest.mark.qt
def test_binder_retire_all_drops_every_item_exactly_once(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 81)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, adapters=(ClockFamilyAdapter(),))
        binder.bind(_widgets_config())
        assert host.live_count == 1

        binder.retire_all()
        assert host.live_count == 0
        assert binder.live_count == 0
        assert binder.is_retired is True

        # Idempotent: a second retire does not underflow the host.
        binder.retire_all()
        assert host.live_count == 0
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_binder_skips_family_when_capability_not_effective(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 82)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, adapters=(ClockFamilyAdapter(),))

        # Clock capability deactivated -> not effective -> nothing built even
        # though the instance is enabled.
        config = _widgets_config()
        config["family_activation"] = {"clocks": False}
        built = binder.bind(config)

        assert built == ()
        assert host.live_count == 0
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_binder_binds_once_per_generation(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 83)
    try:
        binder = _binder(runtime, adapters=(ClockFamilyAdapter(),))
        binder.bind(_widgets_config())
        with pytest.raises(RuntimeError):
            binder.bind(_widgets_config())
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_clock_adapter_enumerates_enabled_instances_without_qt() -> None:
    adapter = ClockFamilyAdapter()
    assert adapter.family_id == "clocks"
    assert adapter.enabled_instance_ids(_widgets_config()) == ("clock",)
    assert adapter.enabled_instance_ids(
        _widgets_config(clock2={"enabled": True}, clock3={"enabled": True})
    ) == ("clock", "clock2", "clock3")
    # A disabled base clock is honoured too.
    assert adapter.enabled_instance_ids({"clock": {"enabled": False}}) == ()


def test_system_stats_adapter_is_public_and_its_member_follows_its_switch_without_qt() -> None:
    adapter = SystemStatsFamilyAdapter()
    assert adapter.enabled_instance_ids({"system_stats": {"enabled": False}}) == ()
    assert adapter.enabled_instance_ids(
        {"system_stats": {"enabled": True}}
    ) == ("system_stats",)


def test_default_adapter_set_covers_every_wired_family_without_qt() -> None:
    families = [adapter.family_id for adapter in default_ordinary_family_adapters()]
    # Four admitted Steam cards share one capability, not one runtime source per card.
    assert families == [
        "clocks",
        "weather",
        "media",
        "reddit",
        "feeds",
        "gmail",
        "steam",
        "steam",
        "steam",
        "steam",
        "system_stats",
        "system_audio_osd",
    ]


@pytest.mark.parametrize(
    ("adapter", "widget_id"),
    (
        (FriendPulseFamilyAdapter(), "friend_pulse"),
        (SystemStatsFamilyAdapter(), "system_stats"),
    ),
)
def test_new_service_backed_adapters_retire_owner_if_qml_construction_fails(
    adapter,
    widget_id,
) -> None:
    class _RuntimeManager:
        def __init__(self) -> None:
            self.owned = False
            self.retired: list[str] = []

        def has_runtime_service(self, candidate: str) -> bool:
            return candidate == widget_id

        def ensure_widget_service(self, candidate, model, config):
            del config
            assert candidate == widget_id
            service = object()
            model.set_runtime_service(service)
            self.owned = True
            return service

        def retire_widget_service(self, candidate: str) -> bool:
            assert candidate == widget_id
            self.owned = False
            self.retired.append(candidate)
            return True

    class _FailingHost:
        def create_family_widget(self, *_args, **_kwargs):
            raise RuntimeError("fixture QML construction failure")

    manager = _RuntimeManager()
    with pytest.raises(RuntimeError, match="fixture QML construction failure"):
        adapter.build(
            widget_id=widget_id,
            widgets_config={},
            host=_FailingHost(),
            geometry=_geometry_resolver(widget_id),
            display_bounds=_DISPLAY_BOUNDS,
            display_identity="screen:a",
            shadow_values=require_canonical_default("widgets.shadows"),
            runtime_manager=manager,
            runtime_generation=501,
        )

    assert manager.owned is False
    assert manager.retired == [widget_id]


@pytest.mark.qt
def test_global_card_border_width_reaches_representative_family_styles(qt_app) -> None:
    widgets = {"global": {"card_border_width_px": 7.0}}
    shadow = require_canonical_default("widgets.shadows")
    cases = (
        (ClockFamilyAdapter(), "clock"),
        (WeatherFamilyAdapter(), "weather"),
        (RedditFamilyAdapter(), "reddit"),
        (GmailFamilyAdapter(), "gmail"),
        (AchievementPulseFamilyAdapter(), "achievement_pulse"),
        (FriendPulseFamilyAdapter(), "friend_pulse"),
        (SystemStatsFamilyAdapter(), "system_stats"),
        (MediaFamilyAdapter(), "media"),
    )
    for adapter, widget_id in cases:
        model = adapter.presentation_model(
            widget_id=widget_id, widgets_config=widgets, shadow_values=shadow,
            display_identity="screen:a", runtime_generation=991,
        )
        assert adapter.presentation_card_style(model).border_width == pytest.approx(7.0), widget_id
        if hasattr(model, "retire"):
            model.retire()
    qt_app.processEvents()


def test_reddit_adapter_enumerates_both_members_without_qt() -> None:
    adapter = RedditFamilyAdapter()
    assert adapter.family_id == "reddit"
    assert adapter.enabled_instance_ids(
        {"reddit": {"enabled": True}, "reddit2": {"enabled": True}}
    ) == ("reddit", "reddit2")
    assert adapter.enabled_instance_ids(
        {"reddit": {"enabled": True}, "reddit2": {"enabled": False}}
    ) == ("reddit",)


def test_steam_adapters_are_off_by_default_and_gate_on_enable_without_qt() -> None:
    achievement = AchievementPulseFamilyAdapter()
    abandonment = AbandonmentIssuesFamilyAdapter()
    assert achievement.family_id == "steam"
    assert abandonment.family_id == "steam"
    # Canonical default is disabled for both Steam cards.
    assert achievement.enabled_instance_ids({}) == ()
    assert abandonment.enabled_instance_ids({}) == ()
    assert achievement.enabled_instance_ids(
        {"steam": {"enabled": True}, "achievement_pulse": {"enabled": True}}
    ) == ("achievement_pulse",)
    assert abandonment.enabled_instance_ids(
        {"steam": {"enabled": True}, "abandonment_issues": {"enabled": True}}
    ) == ("abandonment_issues",)


@pytest.mark.qt
def test_provider_families_build_with_owned_runtime_services(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 84)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        manager = runtime.widget_runtime_manager
        binder = _binder(
            runtime,
            adapters=(WeatherFamilyAdapter(), GmailFamilyAdapter()),
        )

        built = binder.bind(
            {"weather": {"enabled": True}, "gmail": {"enabled": True}}
        )

        assert built == ("weather", "gmail")
        assert host.live_count == 2
        # The single display-owned neutral manager owns each instance's service.
        assert manager.get_widget_service("weather") is not None
        assert manager.get_widget_service("gmail") is not None
    finally:
        # Closing the runtime retires the neutral services exactly once.
        runtime.close_runtime()
        assert manager.is_retired is True
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_every_admitted_family_reports_a_real_preferred_size(qt_app) -> None:
    # Pre-flip guarantee: every production family the binder admits must expose a
    # real, non-placeholder content-driven preferred size (H option A). No family
    # may enter the DisplayManager flip with a zero/placeholder natural size.
    runtime, factory = _make_runtime(qt_app, 88)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, runtime_generation=88)
        config = {
            "clock": {"enabled": True},
            "weather": {"enabled": True},
            "media": {"enabled": True, "provider": "spotify"},
            "reddit": {"enabled": True},
            "reddit2": {"enabled": True},
            "gmail": {"enabled": True},
            "steam": {"enabled": True},
            "achievement_pulse": {"enabled": True},
            "abandonment_issues": {"enabled": True},
            "system_stats": {"enabled": True},
            "system_audio_osd": {"enabled": True},
        }
        built = binder.bind(config)
        assert set(built) == {
            "clock",
            "weather",
            "media",
            "reddit",
            "reddit2",
            "gmail",
            "achievement_pulse",
            "abandonment_issues",
            "system_stats",
            "system_audio_osd",
        }
        for widget_id in built:
            presentation = host.presentation_for_model_identity(widget_id)
            assert presentation is not None, widget_id
            item = presentation.item
            width = float(item.property("preferredContentWidth"))
            height = float(item.property("preferredContentHeight"))
            # A real size, not a placeholder or the unset 0 sentinel.
            assert width > 10.0, (widget_id, width)
            assert height > 10.0, (widget_id, height)
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_media_card_builds_with_all_three_owned_leases(qt_app) -> None:
    runtime, factory = _make_runtime(qt_app, 87)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        manager = runtime.widget_runtime_manager
        binder = _binder(
            runtime,
            adapters=(MediaFamilyAdapter(),),
            runtime_generation=87,
        )

        built = binder.bind({"media": {"enabled": True, "provider": "spotify"}})

        assert built == ("media",)
        assert host.live_count == 1
        # The single card owns three neutral leases through the one manager.
        assert manager.get_widget_service("media") is not None
        assert manager.get_widget_service("spotify_volume") is not None
        assert manager.get_widget_service("mute_button") is not None
    finally:
        runtime.close_runtime()
        assert manager.is_retired is True
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_media_publishes_into_the_engine_registered_artwork_provider(qt_app) -> None:
    # H2: the Media model must publish decoded artwork into the SAME provider the
    # scene factory registered on the QML engine, so image://mediaartwork/<id>
    # URLs resolve. A private per-card provider (the prior bug) decoded artwork
    # the engine never saw, leaving the artwork box empty.
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage

    runtime, factory = _make_runtime(qt_app, 91)
    try:
        binder = _binder(
            runtime,
            adapters=(MediaFamilyAdapter(),),
            runtime_generation=91,
        )
        binder.bind({"media": {"enabled": True, "provider": "spotify"}})
        presentation = binder.presentation_for_widget_id("media")
        assert presentation is not None

        host = runtime.scene_controller.ordinary_widget_host
        registered = host.registered_image_provider("mediaartwork")
        # The provider resolved from the engine is the concrete artwork provider,
        # and the presentation's model publishes into that exact instance rather
        # than a private duplicate.
        from rendering.quick.media_artwork import MediaArtworkImageProvider

        assert isinstance(registered, MediaArtworkImageProvider)
        assert presentation.model._artwork_provider is registered

        # Cross-layer: an identity published through the model's provider is
        # resolvable through the engine-registered provider the QML Image uses.
        image = QImage(8, 8, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0xFF2277CC)
        url = presentation.model._artwork_provider.publish((image.sizeInBytes(), "abc123"), image)
        assert url.startswith("image://mediaartwork/")
        identity = url.rsplit("/", 1)[-1]
        resolved = registered.requestImage(identity, QSize(), QSize())
        assert not resolved.isNull()
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_steam_family_gated_off_builds_nothing_but_enabling_admits_card(
    qt_app,
) -> None:
    runtime, factory = _make_runtime(qt_app, 85)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, adapters=(AchievementPulseFamilyAdapter(),))

        # Default: Steam card disabled -> nothing built.
        built = binder.bind({})
        assert built == ()
        assert host.live_count == 0
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()

    runtime, factory = _make_runtime(qt_app, 86)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        binder = _binder(runtime, adapters=(AchievementPulseFamilyAdapter(),))
        built = binder.bind({"steam": {"enabled": True}, "achievement_pulse": {"enabled": True}})
        assert built == ("achievement_pulse",)
        assert host.live_count == 1
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_clock_action_uses_live_display_context_after_transfer(qt_app):
    runtime, factory = _make_runtime(qt_app, 883)
    calls = []
    binder = _binder(runtime, adapters=(ClockFamilyAdapter(
        on_mode_toggle=lambda *args: calls.append(args)),))
    try:
        binder.bind(_widgets_config(clock={"enabled": True, "monitor": "ALL"}))
        family = binder.presentation_for_widget_id("clock")
        family.set_display_context("screen:b", OverlayWidgetGeometry(0., 0., 800., 600.))
        family.toggle_display_mode()
        assert calls[-1][0:2] == ("clock", "screen:b")
        assert family.geometry.x + family.geometry.width <= 800.
    finally:
        binder.retire_all()
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()

@pytest.mark.qt
def test_followed_news_real_host_admission_and_grouped_custom_lifecycle(qt_app, monkeypatch) -> None:
    """One actual host-owned news card; no Steam I/O until a real active source is started."""
    from core.steam.games_followed_source import FollowedNewsSnapshot, FollowedNewsStory
    from rendering.quick.widgets.family_binder import GamesYouFollowFamilyAdapter
    from rendering.quick.widgets.games_you_follow import GamesYouFollowPresentationModel
    from rendering.quick.widgets.registry import ordinary_widget_family_component
    from widgets.steam_followed_runtime import shared_followed_owner_count

    assert ordinary_widget_family_component("steam_progress").qml_filename == "GamesYouFollowPresentation.qml"
    assert GamesYouFollowFamilyAdapter().enabled_instance_ids({}) == ()
    assert GamesYouFollowFamilyAdapter().enabled_instance_ids(
        {"steam": {"enabled": True}, "steam_progress": {"enabled": True}}
    ) == ("steam_progress",)
    # Exercise real QML/host/service injection without admitting network or
    # constructing a separate worker/timer in this rendering-lifetime test.
    monkeypatch.setattr(GamesYouFollowPresentationModel, "activate", lambda _self, _tm=None: True)
    runtime, factory = _make_runtime(qt_app, 413)
    try:
        host = runtime.scene_controller.ordinary_widget_host
        widgets = {
            "family_activation": {"steam": True},
            "steam": {"enabled": True, "refresh_minutes": 6},
            "steam_progress": {"enabled": True, "monitor": "ALL", "preferred_width": 760,
                               "preferred_height": 410, "font_size": 15},
        }
        binder = _binder(runtime, adapters=(GamesYouFollowFamilyAdapter(),))
        assert binder.bind(widgets) == ("steam_progress",)
        retained = binder.presentation_for_widget_id("steam_progress")
        assert retained is not None
        assert host.model_identities() == ("steam_progress",)
        item = retained.item
        model = retained.model
        assert item.objectName() == "steam_progress"
        assert model.baseAuthoredWidth == 760
        assert model.baseAuthoredHeight == 410
        assert model._runtime_service is not None
        assert shared_followed_owner_count() == 0
        assert item.property("customEditableChildRoles") is not None

        snapshot = FollowedNewsSnapshot(
            "available", (FollowedNewsStory(41, "123456789", "A real public patch note",
                       1700000000, "Steam News", False),), followed_count=142,
        )
        assert model.accept_snapshot(snapshot)
        qt_app.processEvents()
        assert model.storyRows.rowCount() == 8
        assert model.selectedStoryCount == 1
        assert model.set_custom_child_geometry({
            "story_tiles": {"x_offset": 0.06, "y_offset": 0.12,
                            "width_scale": 0.92, "height_scale": 0.86},
        })
        payload = {"content_extent": [650.0, 460.0],
                   "child_geometry": {"header": {"x_offset": 0.025}}}
        host.presentation_for_model_identity("steam_progress").apply_custom_layout_size_payload(payload)
        assert model.authoredWidth == 650 and model.authoredHeight == 460
        assert "header" in model.customChildGeometry
        assert "story_tiles" not in model.customChildGeometry
        assert binder.retire_widget("steam_progress") is True
        assert binder.live_count == 0 and host.live_count == 0
        assert shared_followed_owner_count() == 0
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()
