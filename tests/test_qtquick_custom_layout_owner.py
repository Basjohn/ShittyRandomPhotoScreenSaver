"""Destination-owner integration gates for H retained CUSTOM authority."""

from __future__ import annotations

from tools.visualizer_replay.engine import ReplayBeatEngine
from copy import deepcopy
from types import SimpleNamespace

import pytest
from core.settings.default_contract import require_canonical_default
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QKeyEvent

from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, resolve_effective_enabled_modes

from engine.display_manager import DisplayManager
from tests._display_manager_doubles import bare_display_manager, display_runtime_double, display_unit_double
from rendering.custom_layout_contract import (
    get_screen_layout_entries_for_screen,
    get_widget_layout_variant_payload,
    load_custom_layout_map,
)
from rendering.custom_child_geometry import (
    CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY,
    CustomChildSize,
    freeform_artwork_child_role,
)
from rendering.custom_layout_session import (
    CustomLayoutKey,
    CustomLayoutSession,
    CustomLayoutSessionItem,
)
from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
from rendering.quick.custom_layout_hydration import (
    apply_quick_committed_payloads,
    resolve_quick_committed_geometry,
)
from rendering.quick import custom_layout_owner as custom_owner_module
from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner, _DisplayBinding
from rendering.quick.display_unit import create_quick_display_unit
from rendering.quick.input_controller import QuickInputController
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.widgets.family_binder import ClockFamilyAdapter
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.widget_descriptors import get_widget_runtime_descriptor
from widgets.spotify_visualizer.presentation_geometry import (
    resolve_visualizer_presentation,
)
from widgets.spotify_visualizer import tick_pipeline
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    QuickDisplayVisualizerOwner,
)


def _configure_visualizer(owner, *, playing=False):
    from dataclasses import asdict
    from core.settings.models import SpotifyVisualizerSettings
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from widgets.spotify_visualizer.technical_config import (
        build_technical_cache,
        resolve_technical_config,
    )

    mode = owner.controller.mode_id
    activation = resolve_visualizer_activation_payload({"mode": mode, f"preset_{mode}": 0})
    model = SpotifyVisualizerSettings.from_mapping(
        activation.resolved_config, apply_preset_overlay=False, resolve_preset_indices=False)
    owner.controller.settings_model = model
    owner.controller.record_resolved_activation(activation)
    owner.controller.technical_config_cache = build_technical_cache(None, model)
    owner.configure(playing=playing, logical_kwargs=asdict(model), presentation_kwargs=asdict(model),
        technical_config=resolve_technical_config(owner.controller.technical_config_cache, mode))


class _Settings:
    def __init__(self, widgets: dict) -> None:
        self.widgets = deepcopy(widgets)
        self.save_calls = 0

    def get_widgets_map(self):
        return deepcopy(self.widgets)

    def set_widgets_map(self, widgets, *, emit_change=True) -> None:
        self.widgets = deepcopy(widgets)

    def save(self) -> None:
        self.save_calls += 1

    def get(self, key: str, default=None):
        current = self.widgets if key == "widgets" else {"widgets": self.widgets}
        for part in key.split("."):
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return deepcopy(current)

    def get_bool(self, key: str) -> bool:
        return bool(self.get(key, require_canonical_default(key)))

    def resolve_visualizer_mode_activation(self, mode: str):
        from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation

        section = self.widgets.get("spotify_visualizer")
        return resolve_visualizer_mode_activation(deepcopy(section), mode) if isinstance(section, dict) else None

    def set(self, key: str, value) -> None:
        if key == "widgets":
            self.widgets = deepcopy(value)
            return
        parts = key.split(".")
        if parts[0] == "widgets":
            parts = parts[1:]
        current = self.widgets
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = deepcopy(value)


def _clock_widgets() -> dict:
    return {
        "clock": {
            "enabled": True,
            "display_mode": "digital",
            "font_size": 48,
            "position": "Top Left",
            "monitor": "ALL",
        },
        "clock2": {"enabled": False},
        "clock3": {"enabled": False},
    }


def _clock_unit(
    qt_app,
    widgets: dict,
    *,
    generation: int = 810,
    screen_index: int = 0,
    factory: QuickSceneFactory | None = None,
    ctrl_coordinator: SharedCtrlCoordinator | None = None,
):
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = factory or QuickSceneFactory()
    unit = create_quick_display_unit(
        screen=screen,
        screen_index=screen_index,
        runtime_generation=generation,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
        ctrl_coordinator=ctrl_coordinator or SharedCtrlCoordinator(),
        adapters=(ClockFamilyAdapter(),),
    )
    unit.bind_families(
        widgets_config=widgets,
        shadow_values=require_canonical_default("widgets.shadows"),
        committed_rect_resolver=lambda widget_id: resolve_quick_committed_geometry(
            widgets, screen, widget_id
        ),
    )
    apply_quick_committed_payloads(unit, widgets)
    return unit, factory


def test_first_edit_entry_preserves_visible_visualizer_origin(qt_app):
    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=918)
    visualizer = QuickDisplayVisualizerOwner(unit.runtime, initial_mode="spectrum", bar_count=24,
        engine_factory=lambda _count: _LiveCommitEngine(),
        card_shadow_kwargs={"background_color": (0, 0, 0, 0), "border_color": (255, 255, 255, 255),
            "border_width": 4., "corner_radius": 6., "content_inset": 14.,
            "shadow_enabled": False, "shadow_color": (0, 0, 0, 0), "shadow_blur": 0.,
            "shadow_offset": (0., 0.), "shadow_spread": 0., "shadow_extensions": (0., 0., 0., 0.)})
    unit.attach_visualizer_owner(visualizer)
    layout = QuickCustomLayoutOwner(settings_manager=settings, participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (visualizer, unit), reload_request=lambda _kind: None)
    manager = bare_display_manager(
        displays=[unit], settings_manager=settings, _quick_custom_layout_owner=layout,
        _quick_visualizer_owner=visualizer, _quick_visualizer_unit=unit, _widgets_config_snapshot=widgets,
        _refresh_all_quick_context_menus=lambda: None)
    try:
        _configure_visualizer(visualizer, playing=True)
        # TEST INPUT, NOT A DEFAULT GOLDEN: stay inside the offscreen QPA's
        # smaller screen too, so this tests Edit admission rather than clamping.
        authored_origin = (100., 100.)
        visualizer.set_authored_outer_origin(*authored_origin)
        visualizer.bind(engine_generation=3, activation_id=5)
        visualizer._apply_resolved_presentation(visualizer._resolve_current_presentation())
        visualizer.start(interval_s=10.)
        before = unit.runtime.scene_controller.visualizer_item.presentation.outer_rect
        assert before[:2] == authored_origin
        assert manager._start_quick_custom_layout_session()
        after = unit.runtime.scene_controller.visualizer_item.presentation.outer_rect
        assert after == before
        entry = next(item for item in layout.session.items() if item.model_identity == "spotify_visualizer")
        screen = unit.runtime.window.bound_screen.geometry()
        assert entry.current_global_rect.x() == round(before[0]) + screen.x()
        assert entry.current_global_rect.y() == round(before[1]) + screen.y()
        assert not unit.presenter.authored_layout_enabled
    finally:
        layout.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_authored_clock_switch_stays_anchored_until_custom_save_installs_binding(qt_app) -> None:
    """Authored mode changes keep anchors; CUSTOM Save installs variant replay."""
    widgets = _clock_widgets()
    unit, factory = _clock_unit(qt_app, widgets, generation=809)
    settings = _Settings(widgets)
    owner = QuickCustomLayoutOwner(
        settings_manager=settings, participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None), reload_request=lambda _kind: None,
    )
    try:
        family = unit.presenter.presentation_for_widget_id("clock")
        assert family is not None
        binding = next(entry for widget_id, entry in unit.presenter._geometry_bindings if widget_id == "clock")
        assert binding.policy.has_committed_rect is False
        assert family.set_display_mode("analog") is True
        assert binding.policy.has_committed_rect is False
        assert owner.start() is True
        assert owner.save() is True
        assert binding.policy.has_committed_rect is True
        handler = family._geometry_commit_handler
        assert handler is not None
        assert handler.__self__ is binding
        assert family.set_display_mode("digital") is True
        assert binding.policy.has_committed_rect is True
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_uniform_custom_admission_uses_visible_card_envelope_not_dead_letterbox(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None

    class _QmlItem:
        def property(self, name: str):
            return {
                "preferredContentWidth": 600.0,
                "preferredContentHeight": 400.0,
            }.get(name)

    presentation = SimpleNamespace(item=_QmlItem(), model=SimpleNamespace(config=None))
    presenter = SimpleNamespace(
        bound_widget_ids=("reddit",),
        geometry_for=lambda _widget_id: OverlayWidgetGeometry(100, 120, 600, 800),
        authored_geometry_for=lambda _widget_id: OverlayWidgetGeometry(100, 120, 600, 800),
        presentation_for_widget_id=lambda _widget_id: presentation,
    )
    unit = SimpleNamespace(presenter=presenter)
    binding = _DisplayBinding(
        identity="display:test",
        monitor_route="1",
        unit=unit,
        screen=screen,
        geometry=QRect(screen.geometry()),
    )
    settings = _Settings({
        "reddit": {
            "enabled": True,
            "position": "Custom",
            "monitor": "1",
        }
    })
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    session = CustomLayoutSession()
    descriptors = {}

    owner._admit_ordinary_items(
        session, descriptors, binding, settings.widgets
    )

    assert len(session.items()) == 1
    item = session.items()[0]
    # Assigned 600x800 renders a 600x400 Reddit card centred vertically. The
    # edit frame must outline that actual visible card, not the 400px dead axis.
    assert item.current_global_rect == QRect(
        screen.geometry().x() + 100,
        screen.geometry().y() + 320,
        600,
        400,
    )
    assert item.baseline_resize_scale == 1.0
    assert item.resize_scale == 1.0


def test_dense_content_extent_floor_resolves_to_live_authored_reference(qt_app) -> None:
    """Dense cards never persist a side-drag box smaller than their authored canvas."""

    screen = qt_app.primaryScreen()
    assert screen is not None

    class _QmlItem:
        def property(self, name: str):
            return {
                "preferredContentWidth": 744.0,
                "preferredContentHeight": 412.0,
            }.get(name)

    presentation = SimpleNamespace(item=_QmlItem(), model=SimpleNamespace(config=None))
    presenter = SimpleNamespace(
        bound_widget_ids=("achievement_pulse",),
        geometry_for=lambda _widget_id: OverlayWidgetGeometry(80, 90, 744, 412),
        authored_geometry_for=lambda _widget_id: OverlayWidgetGeometry(80, 90, 744, 412),
        presentation_for_widget_id=lambda _widget_id: presentation,
    )
    binding = _DisplayBinding(
        identity="display:test",
        monitor_route="1",
        unit=SimpleNamespace(presenter=presenter),
        screen=screen,
        geometry=QRect(screen.geometry()),
    )
    settings = _Settings({
        "achievement_pulse": {
            "enabled": True,
            "position": "Custom",
            "monitor": "1",
        }
    })
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    session = CustomLayoutSession()
    descriptors = {}

    owner._admit_ordinary_items(session, descriptors, binding, settings.widgets)

    assert len(session.items()) == 1
    item = session.items()[0]
    assert item.model_identity == "achievement_pulse"
    assert item.authored_reference_size == (744, 412)
    assert item.content_extent_minimum_size == (744, 412)


def test_custom_owner_publishes_peer_and_center_guides_from_snap_resolution() -> None:
    class _GuideScene:
        def __init__(self) -> None:
            self.calls: list[dict[str, tuple[tuple[int, str], ...]]] = []

        def set_custom_layout_guides(self, *, vertical=(), horizontal=()) -> None:
            self.calls.append({
                "vertical": tuple(vertical),
                "horizontal": tuple(horizontal),
            })

    def _binding(identity: str, scene: _GuideScene) -> _DisplayBinding:
        return _DisplayBinding(
            identity=identity,
            monitor_route="1",
            unit=display_unit_double(display_runtime_double(scene_controller=scene)),
            screen=None,
            geometry=QRect(0, 0, 800, 600),
        )

    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    active = _GuideScene()
    other = _GuideScene()
    owner._bindings = {
        "display:a": _binding("display:a", active),
        "display:b": _binding("display:b", other),
    }
    guide = lambda position, kind: SimpleNamespace(position=position, kind=kind)
    resolution = SimpleNamespace(
        vertical_guides=(
            guide(260, "peer"),
            guide(400, "display_center"),
            guide(240, "grid"),
        ),
        vertical_assists=(
            guide(260, "peer"),  # duplicate is deliberately collapsed
            guide(310, "peer_center"),
        ),
        horizontal_guides=(guide(300, "peer_center"),),
        horizontal_assists=(guide(24, "gutter"),),
    )

    owner._publish_move_guides("display:a", resolution)

    assert active.calls == [{
        "vertical": (
            (260, "peer"),
            (400, "display_center"),
            (310, "peer_center"),
        ),
        "horizontal": ((300, "peer_center"),),
    }]
    assert other.calls == [{"vertical": (), "horizontal": ()}]

    owner.clear_move_guides()
    assert active.calls[-1] == {"vertical": (), "horizontal": ()}
    assert other.calls[-1] == {"vertical": (), "horizontal": ()}


def test_visualizer_move_latches_one_cross_display_transfer_until_release(monkeypatch) -> None:
    class _Scene:
        def set_custom_layout_guides(self, *, vertical=(), horizontal=()):
            return None

    screen_a, screen_b = object(), object()
    scene_a, scene_b = _Scene(), _Scene()
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._bindings = {
        "display:a": _DisplayBinding(
            "display:a", "1", display_unit_double(display_runtime_double(scene_controller=scene_a)),
            screen_a, QRect(0, 0, 800, 600),
        ),
        "display:b": _DisplayBinding(
            "display:b", "2", display_unit_double(display_runtime_double(scene_controller=scene_b)),
            screen_b, QRect(800, 0, 800, 600),
        ),
    }
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("spotify_visualizer", "display:a"),
        model_identity="spotify_visualizer",
        baseline_global_rect=QRect(100, 100, 420, 280),
        current_global_rect=QRect(100, 100, 420, 280),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True,
        resize_capable=True, viewport_resize_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
        source_monitor_route="1",
    )
    candidates = [screen_b, screen_a]
    calls = []

    def choose(*_args, **_kwargs):
        calls.append(True)
        return candidates[min(len(calls) - 1, len(candidates) - 1)]

    monkeypatch.setattr(custom_owner_module, "choose_best_screen_for_global_rect", choose)
    monkeypatch.setattr(custom_owner_module, "should_transfer_rect_to_screen", lambda *_a, **_k: True)
    monkeypatch.setattr(
        custom_owner_module,
        "resolve_snap_local_rect_for_edit",
        lambda rect, *_a, **_k: SimpleNamespace(
            rect=QRect(rect), vertical_guides=(), horizontal_guides=(),
            vertical_assists=(), horizontal_assists=(),
        ),
    )

    owner.resolve_move(item, QRect(900, 100, 420, 280), QPoint(1000, 200))
    assert item.current_display_identity == "display:b"
    assert item.source_key in owner._visualizer_move_transfer_latch

    # Hovering around the seam during the same native drag cannot immediately
    # ping-pong the retained GL admission back to the first display.
    owner.resolve_move(item, QRect(760, 100, 420, 280), QPoint(780, 200))
    assert item.current_display_identity == "display:b"
    assert len(calls) == 1

    owner.clear_move_guides()
    owner.resolve_move(item, QRect(760, 100, 420, 280), QPoint(780, 200))
    assert item.current_display_identity == "display:a"
    assert len(calls) == 2


def test_visualizer_display_hop_uses_nearest_direction_and_preserves_shape() -> None:
    class _Scene:
        def set_custom_layout_guides(self, *, vertical=(), horizontal=()):
            return None

    def binding(identity: str, route: str, x: int) -> _DisplayBinding:
        return _DisplayBinding(
            identity, route,
            display_unit_double(display_runtime_double(scene_controller=_Scene())),
            object(), QRect(x, 0, 800, 600),
        )

    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._bindings = {
        "display:left": binding("display:left", "1", 0),
        "display:middle": binding("display:middle", "2", 800),
        "display:right": binding("display:right", "3", 1600),
    }
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("spotify_visualizer", "display:middle"),
        model_identity="spotify_visualizer",
        baseline_global_rect=QRect(900, 100, 420, 280),
        current_global_rect=QRect(900, 100, 420, 280),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True,
        resize_capable=True, viewport_resize_capable=True,
        baseline_viewport_extent=(420.0, 280.0),
        source_monitor_route="2",
    )

    assert owner._adjacent_display_binding(item, "left").identity == "display:left"
    assert owner._adjacent_display_binding(item, "right").identity == "display:right"
    assert owner.transfer_display(item, "left") is True
    assert item.current_display_identity == "display:left"
    assert item.current_monitor_route == "1"
    assert item.current_global_rect == QRect(100, 100, 420, 280)
    assert item.current_viewport_extent == (420.0, 280.0)

    # From the left display the nearest rightward neighbour is the middle one,
    # not a leap over it to the far-right display.
    assert owner._adjacent_display_binding(item, "right").identity == "display:middle"
    assert owner.transfer_display(item, "right") is True
    assert item.current_display_identity == "display:middle"
    assert item.current_global_rect == QRect(900, 100, 420, 280)


def test_visualizer_display_hop_offers_no_side_on_a_vertical_stack_of_different_widths() -> None:
    """Edit's hop and the fullscreen glyphs share one left/right rule (``core.display_neighbours``): a display stacked
    above another overlaps it horizontally, so it is on neither side even when the centres differ in x."""

    from core.display_neighbours import side_neighbours

    def binding(identity: str, route: str, rect: QRect) -> _DisplayBinding:
        return _DisplayBinding(identity, route, SimpleNamespace(runtime=SimpleNamespace()), object(), rect)

    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    rects = {"display:top": QRect(0, 0, 1920, 1080), "display:bottom": QRect(0, 1080, 2560, 1440)}
    bindings = {key: binding(key, str(index + 1), rect) for index, (key, rect) in enumerate(rects.items())}
    as_tuple = {key: (rect.x(), rect.y(), rect.width(), rect.height()) for key, rect in rects.items()}

    for identity in rects:
        others = {key: value for key, value in as_tuple.items() if key != identity}
        glyph_sides = side_neighbours(as_tuple[identity], others)
        hop_sides = tuple(owner._adjacent_binding_for_identity(identity, direction, bindings)
                          for direction in ("left", "right"))
        assert hop_sides == glyph_sides == (None, None)

    # Negative control: the same two displays side by side do offer the hop, in the glyphs' direction.
    beside = {"display:top": binding("display:top", "1", QRect(0, 0, 1920, 1080)),
              "display:bottom": binding("display:bottom", "2", QRect(1920, 0, 2560, 1440))}
    assert owner._adjacent_binding_for_identity("display:top", "right", beside).identity == "display:bottom"
    assert owner._adjacent_binding_for_identity("display:bottom", "left", beside).identity == "display:top"
    assert owner._adjacent_binding_for_identity("display:top", "left", beside) is None


def test_single_quick_custom_owner_cancel_restores_same_retained_item(qt_app) -> None:
    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets)
    reloads: list[str] = []
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None),
        reload_request=reloads.append,
        live_config_commit=lambda widgets: None,
    )
    try:
        presentation = unit.presenter.presentation_for_widget_id("clock")
        assert presentation is not None
        retained_item = presentation.item
        baseline = unit.presenter.geometry_for("clock")
        assert baseline is not None

        assert owner.start() is True
        assert owner.start() is True
        session = owner.session
        assert session is not None
        assert len(session.items()) == 1
        item = session.items()[0]
        item.set_geometry(
            QRect(
                item.current_global_rect.x() + 140,
                item.current_global_rect.y() + 90,
                item.current_global_rect.width() + 80,
                item.current_global_rect.height() + 40,
            ),
            size_payload={"font_size": 72},
            resize_scale=1.5,
        )
        session.notify_item_changed(item)
        assert presentation.item is retained_item
        assert presentation.model.config.font_size == 72

        assert owner.cancel() is True
        assert owner.is_active is False
        assert presentation.item is retained_item
        assert presentation.model.config.font_size == 48
        assert settings.save_calls == 0
        assert reloads == []
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_single_quick_custom_owner_save_commits_geometry_size_and_enabled(
    qt_app,
) -> None:
    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=811)
    reloads: list[str] = []
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None),
        reload_request=reloads.append,
        live_config_commit=lambda widgets: None,
    )
    try:
        assert owner.start() is True
        session = owner.session
        assert session is not None
        item = session.items()[0]
        target = QRect(
            item.current_global_rect.x() + 100,
            item.current_global_rect.y() + 70,
            item.current_global_rect.width() + 60,
            item.current_global_rect.height() + 30,
        )
        item.set_geometry(
            target,
            size_payload={"font_size": 64},
            resize_scale=4.0 / 3.0,
        )
        session.notify_item_changed(item)

        assert owner.save() is True
        assert settings.save_calls == 1
        assert reloads == []
        assert settings.widgets["clock"]["position"] == "Custom"
        assert settings.widgets["clock"]["monitor"] == "ALL"
        custom_map = load_custom_layout_map(settings.widgets)
        matched, entries = get_screen_layout_entries_for_screen(
            custom_map,
            unit.runtime.window.bound_screen,
        )
        assert matched is not None
        payload = get_widget_layout_variant_payload(entries, "clock", "digital")
        assert payload is not None
        # The committed size_payload now carries the absolute CUSTOM resize scale
        # so a later session restores the same scaled geometry rather than a fresh
        # 100% baseline.
        assert payload["size_payload"] == {
            "font_size": 64,
            "_custom_resize_scale": 4.0 / 3.0,
        }

        committed = resolve_quick_committed_geometry(
            settings.widgets,
            unit.runtime.window.bound_screen,
            "clock",
        )
        assert committed is not None
        screen = unit.runtime.window.bound_screen.geometry()
        assert committed.x == target.x() - screen.x()
        assert committed.y == target.y() - screen.y()
        assert committed.width == target.width()
        assert committed.height == target.height()
        # A later preferred-size publication must use the live-promoted binding
        # rather than replay the pre-edit committed rectangle.
        binding = next(
            entry
            for widget_id, entry in unit.presenter._geometry_bindings
            if widget_id == "clock"
        )
        binding.update_content_size((240.0, 72.0))
        assert unit.presenter.geometry_for("clock") == OverlayWidgetGeometry(
            float(committed.x),
            float(committed.y),
            float(committed.width),
            float(committed.height),
        )
        assert binding.policy.content_sized_entry is None
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_quick_custom_save_keeps_moved_content_entry_live_in_same_generation(
    qt_app,
) -> None:
    """A move-only content entry keeps its real preferred-size policy after Save."""

    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=813)
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: pytest.fail("Save must not recreate a healthy runtime"),
        live_config_commit=lambda widgets: None,
    )
    try:
        assert owner.start() is True
        session = owner.session
        assert session is not None
        item = session.items()[0]
        screen = unit.runtime.window.bound_screen.geometry()
        target = QRect(screen.x() + 600, screen.y() + 48, 220, 110)
        # Simulate a hydrated content-sized CUSTOM entry.  Runtime Edit moving
        # that entry changes its anchor but does not turn it into an explicit
        # resize policy.
        item.content_sized = True
        item.baseline_content_sized = True
        item.placement_anchor = "right,top"
        item.baseline_placement_anchor = "right,top"
        item.set_geometry(target)
        session.notify_item_changed(item)

        assert owner.save() is True
        binding = next(
            entry
            for widget_id, entry in unit.presenter._geometry_bindings
            if widget_id == "clock"
        )
        assert binding.policy.content_sized_entry is not None
        binding.update_content_size((180.0, 70.0))
        first = unit.presenter.geometry_for("clock")
        binding.update_content_size((260.0, 96.0))
        second = unit.presenter.geometry_for("clock")
        assert first is not None and second is not None
        assert second.width == pytest.approx(260.0)
        assert second.height == pytest.approx(96.0)
        # The persisted right/top anchor remains fixed while content changes.
        assert first.x + first.width == pytest.approx(second.x + second.width)
        assert first.y == pytest.approx(second.y)
        assert binding.policy.content_sized_entry is not None
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_quick_custom_singleton_x_is_working_off_and_save_is_ordinary_off(
    qt_app,
) -> None:
    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=812)
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    try:
        assert owner.start() is True
        model = unit.runtime.scene_controller.custom_layout_overlay.model
        assert model.rowCount() == 1
        model.closeItem(0)
        session = owner.session
        assert session is not None
        item = session.items()[0]
        assert item.removed is False
        assert item.current_enabled is False
        assert settings.widgets["clock"]["enabled"] is True

        assert owner.save() is True
        assert settings.widgets["clock"]["enabled"] is False
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_custom_save_persistence_failure_keeps_the_live_edit_session(qt_app) -> None:
    class _FailingSettings(_Settings):
        def save(self) -> None:
            raise OSError("disk unavailable")

    widgets = _clock_widgets()
    settings = _FailingSettings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=913)
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    try:
        assert owner.start() is True
        session = owner.session
        assert session is not None
        item = session.items()[0]
        target = QRect(item.current_global_rect)
        target.translate(40, 30)
        item.set_geometry(target, size_payload={"font_size": 64})
        session.notify_item_changed(item)
        with pytest.raises(OSError, match="disk unavailable"):
            owner.save()
        assert owner.is_active is True
        assert owner.session is session
        assert item.current_global_rect == target
    finally:
        owner.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_quick_input_enter_and_escape_are_custom_actions_not_exit(qt_app) -> None:
    active = True
    controller = QuickInputController(
        screen_index=0,
        runtime_generation=813,
        custom_layout_active_provider=lambda: active,
    )
    actions: list[str] = []
    controller.custom_layout_save_requested.connect(lambda: actions.append("save"))
    controller.custom_layout_cancel_requested.connect(lambda: actions.append("cancel"))
    controller.exit_requested.connect(lambda: actions.append("exit"))

    enter = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_Return,
        Qt.KeyboardModifier.NoModifier,
    )
    escape = QKeyEvent(
        QEvent.Type.KeyPress,
        Qt.Key.Key_Escape,
        Qt.KeyboardModifier.NoModifier,
    )
    assert controller.handle_key_press(enter) is True
    assert controller.handle_key_press(escape) is True
    assert actions == ["save", "cancel"]

    active = False
    assert controller.handle_key_press(escape) is True
    assert actions == ["save", "cancel", "exit"]
    controller.close_input()


def test_display_manager_menu_routes_one_quick_custom_owner(qt_app) -> None:
    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=815)
    manager = DisplayManager(settings_manager=settings, runtime_generation=815)
    manager.displays = [unit]
    owner = manager._quick_custom_layout_owner
    try:
        manager._refresh_quick_context_menu(unit)
        entries = unit.runtime.context_menu_model.entries
        assert any(entry["actionId"] == "edit_layout" for entry in entries)
        assert manager._handle_quick_context_action(
            unit, "edit_layout", ""
        ) is True
        assert manager._quick_custom_layout_owner is owner
        assert owner.is_active is True
        entries = unit.runtime.context_menu_model.entries
        assert any(entry["actionId"] == "save_layout" for entry in entries)
        assert any(entry["actionId"] == "cancel_layout" for entry in entries)

        assert manager._handle_quick_context_action(
            unit, "cancel_layout", ""
        ) is True
        assert owner.is_active is False
        assert settings.save_calls == 0
    finally:
        manager.displays = []
        manager.retire_runtime()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def _menu_offers(unit, action_id: str) -> bool:
    return any(entry["actionId"] == action_id for entry in unit.runtime.context_menu_model.entries)


@pytest.mark.parametrize("pre_fix", [False, "no_close", "cancel_refuses"])
@pytest.mark.parametrize("phase", ["idle", "fading_out"])
@pytest.mark.parametrize("edge", ["auto_idle", "user", "displays_off"])
def test_a_pause_or_the_displays_going_off_cancel_edit_before_the_park_and_refuse_it_until_the_end(
        qt_app, monkeypatch, edge, phase, pre_fix) -> None:
    """Pause_Controls_and_Hidden_Work.md decision 2 (operator, 14 Dec: "Pause cancels edit", "No Edit while paused").

    The real manager, Edit session, pause owner and menu: the pause (or the displays going off) cancels the open Edit
    through its own Cancel before the Visualizer's park, nothing saved and the moved widget back at its saved place,
    also while a Visualizer mode change is under way (Cancel alone refuses then). While paused or dark the menu offers
    no Edit row, the Edit request and a direct gesture are refused; the pause's end offers Edit again. Negative
    controls: without the close the pause leaves Edit open; with Cancel's activation refusal kept, a pause during a
    mode change leaves it open."""
    from engine.pause_owner import PAUSE_AUTO_IDLE, PAUSE_USER
    from tests._display_manager_doubles import bound_pause_owner

    widgets = _clock_widgets()
    settings = _Settings(widgets)
    unit, factory = _clock_unit(qt_app, widgets, generation=816)
    manager = DisplayManager(settings_manager=settings, runtime_generation=816)
    manager.displays = [unit]
    owner = manager._quick_custom_layout_owner
    events: list[str] = []
    if pre_fix == "no_close":
        monkeypatch.setattr(DisplayManager, "_close_edit_for_pause", lambda self, what: None)
    if pre_fix == "cancel_refuses":
        real_cancel = QuickCustomLayoutOwner.cancel
        monkeypatch.setattr(QuickCustomLayoutOwner, "cancel", lambda self, *, closing=False: real_cancel(self))
    real_visualizer_pause = DisplayManager._apply_visualizer_pause
    monkeypatch.setattr(DisplayManager, "_apply_visualizer_pause", lambda self, state: (
        events.append("edit open at the park" if owner.is_active else "park"), real_visualizer_pause(self, state))[1])
    real_runtime_power = unit.runtime.set_display_power
    monkeypatch.setattr(unit.runtime, "set_display_power", lambda on: (
        on or events.append("edit open at the runtime park" if owner.is_active else "runtime park"),
        real_runtime_power(on))[1])
    gestures: list[str] = []
    monkeypatch.setattr(owner, "begin_direct_visualizer_gesture", lambda: gestures.append("begin") or False)
    pause = bound_pause_owner(manager)
    try:
        assert manager._handle_quick_context_action(unit, "edit_layout", "") is True
        assert owner.is_active is True
        session = owner.session
        item = session.items()[0]
        saved_rect = QRect(item.current_global_rect)
        moved = QRect(saved_rect)
        moved.translate(40, 30)
        item.set_geometry(moved, size_payload={"font_size": 64})
        session.notify_item_changed(item)
        # A Visualizer mode change under way: Edit's own Cancel refuses then (its hidden target is not coherent).
        activation = SimpleNamespace(_mode_transition_phase=phase)
        monkeypatch.setattr(owner, "_visualizer_provider", lambda: (activation, None))
        if phase != "idle":
            assert owner.cancel() is False and owner.is_active is True

        if edge == "displays_off":
            pause.set_display_power(False, generation=1)
        else:
            pause.set_reason(PAUSE_AUTO_IDLE if edge == "auto_idle" else PAUSE_USER, True)

        if pre_fix == "no_close" or (pre_fix == "cancel_refuses" and phase != "idle"):
            assert owner.is_active is True                  # the negative control: Edit stays open through the park
            assert any(event.startswith("edit open") for event in events)
            return
        assert owner.is_active is False and owner.session is None
        assert "park" in events and ("runtime park" in events) is (edge == "displays_off")  # each park ...
        assert not any(event.startswith("edit open") for event in events)     # ... each after the close
        assert item.current_global_rect == saved_rect       # the baseline restored, nothing saved
        assert settings.save_calls == 0 and settings.widgets == widgets
        assert not _menu_offers(unit, "edit_layout")
        assert manager._handle_quick_context_action(unit, "edit_layout", "") is False   # refused: nothing opens
        assert owner.is_active is False
        assert manager._begin_quick_visualizer_gesture() is False and gestures == []

        if edge == "displays_off":
            pause.set_display_power(True, generation=2)
        else:
            pause.set_reason(PAUSE_AUTO_IDLE if edge == "auto_idle" else PAUSE_USER, False)
        assert _menu_offers(unit, "edit_layout")
        assert manager._begin_quick_visualizer_gesture() is False and gestures == ["begin"]
        assert manager._handle_quick_context_action(unit, "edit_layout", "") is True
        assert owner.is_active is True
    finally:
        manager.displays = []
        manager.retire_runtime()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_disable_only_ordinary_presence_change_can_live_commit_without_reload() -> None:
    def _item(model: str, *, current_enabled: bool, removed: bool = False):
        return SimpleNamespace(
            model_identity=model,
            baseline_enabled=True,
            current_enabled=current_enabled,
            removed=removed,
            current_display_identity="display:a",
            source_key=SimpleNamespace(display_identity="display:a"),
            current_monitor_route="ALL",
            source_monitor_route="ALL",
        )

    ordinary = object.__new__(QuickCustomLayoutOwner)
    ordinary._session = SimpleNamespace(
        items=lambda: [_item("system_stats", current_enabled=False)]
    )
    ordinary._visualizer_presence_commit = None
    assert QuickCustomLayoutOwner._ordinary_disable_only_live_commit_is_coherent(ordinary) is True
    assert QuickCustomLayoutOwner._live_commit_topology_reason(ordinary) is None

    visualizer = object.__new__(QuickCustomLayoutOwner)
    visualizer._session = SimpleNamespace(
        items=lambda: [_item("spotify_visualizer", current_enabled=False)]
    )
    visualizer._visualizer_presence_commit = lambda enabled: not enabled
    assert QuickCustomLayoutOwner._ordinary_disable_only_live_commit_is_coherent(visualizer) is False
    assert QuickCustomLayoutOwner._presence_change_live_commit_is_coherent(visualizer) is True
    assert QuickCustomLayoutOwner._live_commit_topology_reason(visualizer) is None

    moved = _item("system_stats", current_enabled=False)
    moved.current_display_identity = "display:b"
    routed = object.__new__(QuickCustomLayoutOwner)
    routed._session = SimpleNamespace(items=lambda: [moved])
    routed._visualizer_presence_commit = None
    assert QuickCustomLayoutOwner._ordinary_disable_only_live_commit_is_coherent(routed) is False
    assert QuickCustomLayoutOwner._live_commit_topology_reason(routed) == "family_presence_changed"


def test_disable_ordinary_plus_unrelated_visualizer_transfer_keeps_live_commit_path() -> None:
    ordinary = SimpleNamespace(
        model_identity="system_stats",
        baseline_enabled=True,
        current_enabled=False,
        removed=False,
        current_display_identity="display:a",
        source_key=SimpleNamespace(display_identity="display:a"),
        current_monitor_route="ALL",
        source_monitor_route="ALL",
    )
    visualizer = SimpleNamespace(
        model_identity="spotify_visualizer",
        baseline_enabled=True,
        current_enabled=True,
        removed=False,
        current_display_identity="display:b",
        source_key=SimpleNamespace(display_identity="display:a"),
        current_monitor_route="1",
        source_monitor_route="0",
    )
    owner = object.__new__(QuickCustomLayoutOwner)
    owner._session = SimpleNamespace(items=lambda: [ordinary, visualizer])
    owner._visualizer_presence_commit = lambda enabled: True

    # Presence coherence belongs only to the family whose admission changed.
    # The Visualizer transfer is validated independently by the normal transfer
    # classifier and must not turn a safe ordinary retirement into teardown.
    assert QuickCustomLayoutOwner._presence_change_live_commit_is_coherent(owner) is True
    assert QuickCustomLayoutOwner._live_commit_topology_reason(owner) == "display_transfer"


def test_live_promotion_retires_disabled_ordinary_family_in_place() -> None:
    retired: list[str] = []
    presenter = SimpleNamespace(
        retire_live_custom_layout_item=lambda widget_id: retired.append(widget_id) or True
    )
    item = SimpleNamespace(
        model_identity="system_stats",
        baseline_enabled=True,
        current_enabled=False,
        removed=False,
        source_key=SimpleNamespace(display_identity="display:a"),
        current_display_identity="display:a",
    )
    owner = SimpleNamespace(
        _session=SimpleNamespace(items=lambda: [item]),
        _bindings={
            "display:a": SimpleNamespace(unit=SimpleNamespace(presenter=presenter))
        },
        _visualizer_provider=lambda: (None, None),
    )

    QuickCustomLayoutOwner._promote_live_geometry_commit(owner)
    assert retired == ["system_stats"]




def test_live_promotion_retires_visualizer_through_manager_owned_presence_seam() -> None:
    retired: list[bool] = []
    snapshot_commits: list[object] = []
    item = SimpleNamespace(
        model_identity="spotify_visualizer",
        baseline_enabled=True,
        current_enabled=False,
        removed=False,
        source_key=SimpleNamespace(display_identity="display:a"),
        current_display_identity="display:a",
    )
    owner = SimpleNamespace(
        _session=SimpleNamespace(items=lambda: [item]),
        _bindings={},
        _visualizer_provider=lambda: (object(), object()),
        _visualizer_presence_commit=lambda enabled: retired.append(bool(enabled)) or True,
        _live_config_commit=lambda widgets: snapshot_commits.append(widgets),
    )
    widgets = {"spotify_visualizer": {"enabled": False}}

    QuickCustomLayoutOwner._promote_live_geometry_commit(owner, widgets)

    assert retired == [False]
    assert snapshot_commits == [widgets]

def test_cross_display_transfer_coherence_gate_is_fail_safe() -> None:
    """Interactive Save may live-commit a cross-display Visualizer move only when
    the transfer already left a fully target-owned graph.

    This is the safety gate that keeps a partially moved graph (the historic
    split that produced the retained-scene-admission warning storm and shutdown
    barrier timeout) on the reconciliation path. It is pure decision logic, so it
    runs without a real display.
    """

    owner = object()
    source_unit = SimpleNamespace(presenter=SimpleNamespace(presentation_for_widget_id=lambda _: None))
    target_unit = SimpleNamespace(runtime=SimpleNamespace(scene_controller=SimpleNamespace(
        ordinary_widget_host=SimpleNamespace(presentation_for_model_identity=lambda _: None))))

    def _item(model: str, current_display: str, source_display: str):
        return SimpleNamespace(
            model_identity=model,
            current_display_identity=current_display,
            source_key=SimpleNamespace(display_identity=source_display),
        )

    bindings = {
        "display:a": SimpleNamespace(unit=source_unit),
        "display:b": SimpleNamespace(unit=target_unit),
    }

    def _stub(items, provider_unit):
        return SimpleNamespace(
            _session=SimpleNamespace(items=lambda: items),
            _bindings=bindings,
            _visualizer_provider=lambda: (owner, provider_unit),
        )

    check = QuickCustomLayoutOwner._cross_display_transfer_is_coherent
    moved = [_item("spotify_visualizer", "display:b", "display:a")]

    # Coherent: visualizer moved a -> b and the provider now reports target unit.
    assert check(_stub(moved, target_unit)) is True
    # Incoherent: provider still reports the source unit -> must reconcile.
    assert check(_stub(moved, source_unit)) is False
    # No admitted owner/unit -> must reconcile.
    assert check(
        SimpleNamespace(
            _session=SimpleNamespace(items=lambda: moved),
            _bindings=bindings,
            _visualizer_provider=lambda: (None, None),
        )
    ) is False
    # Missing ordinary retained/family identity is still incoherent.
    assert check(_stub([_item("clock", "display:b", "display:a")], target_unit)) is False
    # No cross-display item at all -> nothing blocks a live commit.
    assert check(_stub([_item("spotify_visualizer", "display:a", "display:a")], source_unit)) is True


class _LiveCommitEngine(ReplayBeatEngine):
    """Real source-config contract, fixed capture lanes, no audio admission."""

    def __init__(self):
        super().__init__(24)

    def acquire(self): pass
    def release(self): self.deleteLater()
    def set_playback_state(self, _playing): pass
    def get_activation_id(self): return 5
    def get_generation_id(self): return 3
    def get_latest_generation_with_frame(self): return 3
    def get_latest_generation_with_waveform(self): return 3
    def get_latest_authoritative_frame(self): return (0.0, 3, 5)
    def get_waveform(self): return (0.0, 0.1, -0.1, 0.05)
    def get_waveform_count(self): return 4
    def get_energy_bands(self): return SimpleNamespace(bass=.2, mid=.1, high=.05, overall=.15)
    def get_bubble_energy_bands(self): return self.get_energy_bands()

    get_extruded_bubble_body_bands = get_bubble_energy_bands
    # Waveform enables raw musical lanes, which ReplayBeatEngine serves only from PCM
    # reanalysis (feature_replay.py). This layout test has no PCM: fixed lanes, like the rest.
    get_waveform_ribbon_body_bands = get_bubble_energy_bands
    def get_onset_events(self, after_serial=0): return ()
    def get_musical_level(self): return (0.0, 0.0)
    def get_musical_intensity(self): return 0.0
    def get_transient_energy_bands(self): return SimpleNamespace(bass_transient=0., mid_transient=0., high_transient=0., onset_detected=False, onset_type="", onset_strength=0.)
    def get_event_scheduler(self): return None
    def get_floor_snapshot(self): return None
    def get_perf_diagnostics(self): return {}


@pytest.mark.parametrize("mode_id", resolve_effective_enabled_modes(None))
@pytest.mark.parametrize("edge", ("left", "right", "top", "bottom"))
@pytest.mark.parametrize(
    ("initial_rect", "initial_extent"),
    (
        ((80.0, 60.0, 412.5, 147.5), (137.5, 49.25)),
        ((80.0, 60.0, 412.0, 79.0), (8240.0, 1579.0)),
    ),
    ids=("fractional-world", "huge-world"),
)
def test_live_visualizer_session_save_preserves_visible_projection_and_identity(
    qt_app, monkeypatch, mode_id, edge, initial_rect, initial_extent,
) -> None:
    """A real CUSTOM QRect edit promotes the retained projection before Save clears it."""
    monkeypatch.setattr(tick_pipeline, "consume_engine_bars", lambda _o, _n: (True, True))
    monkeypatch.setattr(tick_pipeline, "record_tick_perf", lambda _o, _n: None)
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    unit = create_quick_display_unit(
        screen=screen, screen_index=0, runtime_generation=917,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
        ctrl_coordinator=SharedCtrlCoordinator(), adapters=(),
    )
    visualizer = QuickDisplayVisualizerOwner(
        unit.runtime, bar_count=24, initial_mode=mode_id,
        card_shadow_kwargs={
            "background_color": (0, 0, 0, 0), "border_color": (255, 255, 255, 255),
            "border_width": 4., "corner_radius": 6., "content_inset": 14.,
            "shadow_enabled": False, "shadow_color": (0, 0, 0, 0),
            "shadow_blur": 0., "shadow_offset": (0., 0.), "shadow_spread": 0.,
            "shadow_extensions": (0., 0., 0., 0.),
        },
        engine_factory=lambda _count: _LiveCommitEngine(),
    )
    unit.attach_visualizer_owner(visualizer)
    settings = _Settings({"spotify_visualizer": {"enabled": True, "position": "Custom", "monitor": "1"}})
    layout = QuickCustomLayoutOwner(
        settings_manager=settings, participants_provider=lambda: (unit,),
        visualizer_provider=lambda: (visualizer, unit), reload_request=lambda _kind: None,
    )
    try:
        _configure_visualizer(visualizer, playing=True)
        # Fractional extent forces the same independent-QRect rounding envelope
        # used in production; old 1e-4 equality rejects this legitimate save.
        visualizer.configure_committed_layout(
            local_rect=initial_rect,
            viewport_extent=initial_extent,
        )
        identity = visualizer.bind(engine_generation=3, activation_id=5)
        visualizer._apply_resolved_presentation(visualizer._resolve_current_presentation())
        visualizer.start(interval_s=10.0)
        state = visualizer.controller.logical_tick_state
        state._mode_teardown_block_until_ready = False
        state._mode_transition_ready = True
        state._waiting_for_fresh_engine_frame = False
        state._display_bars_source_generation = 3
        state._display_bars_source_activation = 5
        assert tick_pipeline.logical_tick(state) is not None
        assert visualizer.sync_present() is True
        old_state = visualizer.controller.peek_logical_mode_state(mode_id)
        assert old_state is not None
        last_revision = 0

        # Cancel restores the *pre-edit* running baseline, so capture it before
        # Edit admission. Admission stores the session item as an integer QRect,
        # so a sub-pixel (x.5) committed float rect round-trips through a <=0.5px
        # envelope while Edit is active -- the same envelope the live-resize
        # assertions below already tolerate. Cancel then returns to this true
        # baseline exactly, which the post-start transient would not.
        baseline_outer_rect = tuple(
            unit.runtime.scene_controller.visualizer_item.presentation.outer_rect
        )

        assert layout.start() is True
        session = layout.session
        assert session is not None
        item = next(entry for entry in session.items() if entry.model_identity == "spotify_visualizer")
        before = unit.runtime.scene_controller.visualizer_item.presentation
        assert before is not None
        def resize_live(handle: str) -> None:
            nonlocal last_revision
            rect = QRect(item.current_global_rect)
            # Production presses the edge handle itself, not the card centre;
            # starting at the centre turned the "8 px" preview into a jump large
            # enough to reach the display-edge snap on short (huge-world) cards.
            start = QPoint(rect.center())
            if handle == "left":
                start.setX(rect.left())
            elif handle == "right":
                start.setX(rect.right())
            elif handle == "top":
                start.setY(rect.top())
            else:
                start.setY(rect.bottom())
            cursor = QPoint(start)
            preview = QPoint(start)
            if handle == "left":
                cursor.setX(rect.left() - 17)
                preview.setX(rect.left() - 8)
            elif handle == "right":
                cursor.setX(rect.right() + 17)
                preview.setX(rect.right() + 8)
            elif handle == "top":
                cursor.setY(rect.top() - 13)
                preview.setY(rect.top() - 6)
            else:
                cursor.setY(rect.bottom() + 13)
                preview.setY(rect.bottom() + 6)
            assert layout.begin_resize(item, handle, start)
            assert layout.update_resize(item, handle, preview, False)
            session.notify_item_changed(item)
            assert tick_pipeline.logical_tick(state) is not None
            assert visualizer.sync_present() is True
            assert layout.update_resize(item, handle, cursor, True)
            session.notify_item_changed(item)
            visible = unit.runtime.scene_controller.visualizer_item.presentation
            assert visible is not None
            assert visible.viewport_extent == item.current_viewport_extent
            working_rect = item.current_global_rect
            assert visible.outer_rect[0] == pytest.approx(float(working_rect.x() - screen.geometry().x()), abs=0.500001)
            assert visible.outer_rect[1] == pytest.approx(float(working_rect.y() - screen.geometry().y()), abs=0.500001)
            assert visible.outer_rect[2] == pytest.approx(float(working_rect.width()), abs=0.500001)
            assert visible.outer_rect[3] == pytest.approx(float(working_rect.height()), abs=0.500001)
            snapshot = visualizer.controller.render_bridge.take_for_render(
                runtime_generation=identity.runtime_generation,
                engine_generation=identity.engine_generation,
                activation_id=identity.activation_id,
                mode_id=identity.mode_id,
                required_presentation=visible,
                allow_presentation_rebase=True,
            )
            assert snapshot is not None
            assert snapshot.logical_revision > last_revision
            last_revision = snapshot.logical_revision

        # Real edits are a sequence, not one isolated drag: alternate axes so
        # rounded pixels cannot become the next world-conversion authority.
        resize_live(edge)
        resize_live("bottom" if edge in {"left", "right"} else "right")
        resize_live("bottom_right")
        extent_before_wheel = item.current_viewport_extent
        assert layout.resize_wheel(item, 120)
        assert item.current_viewport_extent == extent_before_wheel
        session.notify_item_changed(item)
        working = unit.runtime.scene_controller.visualizer_item.presentation
        assert working is not None
        # Cancel must discard the working world even after edit-time normal
        # publications, then the same running owner returns to its baseline.
        assert layout.cancel() is True
        assert tick_pipeline.logical_tick(state) is not None
        assert visualizer.sync_present() is True
        restored = unit.runtime.scene_controller.visualizer_item.presentation
        assert restored is not None
        assert restored.viewport_extent == initial_extent
        assert restored.outer_rect == pytest.approx(baseline_outer_rect)

        assert layout.start() is True
        session = layout.session
        assert session is not None
        item = next(entry for entry in session.items() if entry.model_identity == "spotify_visualizer")
        resize_live(edge)
        extent_before_wheel = item.current_viewport_extent
        assert layout.resize_wheel(item, 120)
        assert item.current_viewport_extent == extent_before_wheel
        session.notify_item_changed(item)
        working = unit.runtime.scene_controller.visualizer_item.presentation
        assert working is not None
        assert layout.save() is True
        assert visualizer.render_identity is identity
        assert visualizer.controller.peek_logical_mode_state(mode_id) is old_state
        assert unit.runtime.scene_controller.visualizer_item.presentation is not None
        assert visualizer.controller.committed_viewport_extent == working.viewport_extent
        # The next ordinary frame resolves the exact retained floating footprint,
        # not the independently rounded edit QRect or a second display fit.
        assert tick_pipeline.logical_tick(state) is not None
        assert visualizer.sync_present() is True
        normal = unit.runtime.scene_controller.visualizer_item.presentation
        assert normal is not None
        assert normal.outer_rect == pytest.approx(working.outer_rect)
        assert normal.viewport_extent == working.viewport_extent
    finally:
        layout.retire()
        unit.retire()
        factory.deleteLater()
        qt_app.processEvents()


def test_routed_ordinary_custom_transfer_moves_same_item_cancel_and_save(qt_app) -> None:
    widgets = _clock_widgets()
    widgets["clock"]["monitor"] = "1"
    settings = _Settings(widgets)
    factory = QuickSceneFactory()
    coordinator = SharedCtrlCoordinator()
    units = tuple(
        _clock_unit(
            qt_app,
            widgets,
            generation=816,
            screen_index=index,
            factory=factory,
            ctrl_coordinator=coordinator,
        )[0]
        for index in (0, 1)
    )
    assert units[0].presenter.bound_widget_ids == ("clock",)
    assert units[1].presenter.bound_widget_ids == ()

    logical_screens = tuple(
        SimpleNamespace(
            geometry=lambda rect=QRect(x, 0, 800, 600): QRect(rect),
            name=lambda name=name: name,
            serialNumber=lambda name=name: name,
            manufacturer=lambda: "",
            model=lambda: "",
        )
        for name, x in (("logical-a", 0), ("logical-b", 800))
    )
    routes = tuple(
        display_unit_double(
            display_runtime_double(
                window=SimpleNamespace(bound_screen=screen),
                scene_controller=unit.runtime.scene_controller,
            ),
            screen_index=unit.screen_index,
            presenter=unit.presenter,
        )
        for unit, screen in zip(units, logical_screens)
    )
    reloads: list[str] = []
    owner = QuickCustomLayoutOwner(
        settings_manager=settings,
        participants_provider=lambda: routes,
        visualizer_provider=lambda: (None, None),
        reload_request=reloads.append,
        live_config_commit=lambda widgets: None,
    )
    source_host = units[0].runtime.scene_controller.ordinary_widget_host
    target_host = units[1].runtime.scene_controller.ordinary_widget_host
    family = units[0].presenter.presentation_for_widget_id("clock")
    assert family is not None
    retained_item = family.item
    service = object()
    retired_services = []
    source_manager = units[0].runtime.widget_runtime_manager
    target_manager = units[1].runtime.widget_runtime_manager
    source_manager._services["clock"] = (service, SimpleNamespace(retire=retired_services.append))

    def _move_to_target() -> None:
        source_model = units[0].runtime.scene_controller.custom_layout_overlay.model
        assert source_model.rowCount() == 1
        source_model.moveItem(0, 860.0, 120.0, 900.0, 150.0)

    try:
        assert owner.start() is True
        _move_to_target()
        assert source_host.presentation_for_model_identity("clock") is None
        moved = target_host.presentation_for_model_identity("clock")
        assert moved is not None
        assert moved.item is retained_item
        target_model = units[1].runtime.scene_controller.custom_layout_overlay.model
        assert target_model.rowCount() == 1

        assert owner.cancel() is True
        restored = source_host.presentation_for_model_identity("clock")
        assert restored is not None
        assert restored.item is retained_item
        assert target_host.presentation_for_model_identity("clock") is None
        assert settings.widgets["clock"]["monitor"] == "1"
        assert reloads == []

        assert owner.start() is True
        _move_to_target()
        assert owner.save() is True
        moved = target_host.presentation_for_model_identity("clock")
        assert moved is not None
        assert moved.item is retained_item
        assert settings.widgets["clock"]["monitor"] == "2"
        assert settings.widgets["clock"]["position"] == "Custom"
        assert reloads == []
        assert units[0].presenter.presentation_for_widget_id("clock") is None
        assert units[1].presenter.presentation_for_widget_id("clock") is family
        assert "clock" not in source_manager._services
        assert target_manager._services["clock"][0] is service
        assert retired_services == []
        saved = units[1].presenter.geometry_for("clock")
        binding = units[1].presenter._geometry_bindings[0][1]
        binding.update_content_size((700., 300.))
        # A never-placed card that was only moved keeps following its content
        # from its saved anchor (as Settings Arrange saves it).
        grown = units[1].presenter.geometry_for("clock")
        assert (grown.width, grown.height) == (700., 300.)
        assert grown.x in (saved.x, saved.x + saved.width - grown.width)
        assert grown.y in (saved.y, saved.y + saved.height - grown.height)
        assert owner.start() is True
        target_model = units[1].runtime.scene_controller.custom_layout_overlay.model
        assert target_model.rowCount() == 1
        target_model.moveItem(0, -700., 120., -650., 150.)
        assert owner.save() is True
        assert reloads == []
        assert units[0].presenter.presentation_for_widget_id("clock") is family
        assert units[1].presenter.presentation_for_widget_id("clock") is None
        assert family.item is retained_item
        assert settings.widgets["clock"]["monitor"] == "1"
        assert source_manager._services["clock"][0] is service
        assert "clock" not in target_manager._services
        assert retired_services == []
    finally:
        owner.retire()
        units[0].retire()
        units[1].retire()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("fail_projection", [False, True])
def test_display_manager_visualizer_transfer_moves_unit_retirement_authority(fail_projection) -> None:
    """Manager/unit ownership follows the retained scene to the target display."""

    class _Owner:
        def __init__(self, runtime) -> None:
            self.runtime = runtime
            self.moves = []

        @property
        def presentation_runtime(self):
            return self.runtime

        @property
        def is_retired(self) -> bool:
            return False

        def set_presentation_runtime(self, runtime) -> bool:
            self.moves.append(runtime)
            self.runtime = runtime
            return True

    class _Unit:
        def __init__(self, screen_index: int) -> None:
            self.screen_index = screen_index
            self.runtime = object()
            self.is_retired = False
            self.visualizer_owner = None

        def attach_visualizer_owner(self, owner) -> None:
            if self.visualizer_owner is not None:
                raise RuntimeError("already owned")
            self.visualizer_owner = owner

        def detach_visualizer_owner(self, owner) -> bool:
            if self.visualizer_owner is None:
                return False
            if self.visualizer_owner is not owner:
                raise RuntimeError("wrong owner")
            self.visualizer_owner = None
            return True

    source, target = _Unit(0), _Unit(1)
    visualizer = _Owner(source.runtime)
    source.visualizer_owner = visualizer
    refreshed = []
    def refresh():
        refreshed.append(manager._quick_visualizer_unit)
        if fail_projection:
            raise RuntimeError("projection failed")
    manager = bare_display_manager(
        _retired=False,
        _quick_visualizer_owner=visualizer,
        _quick_visualizer_unit=source,
        displays=[source, target],
        _refresh_quick_visualizer_transfer_glyphs=refresh,
    )

    if fail_projection:
        with pytest.raises(RuntimeError, match="projection failed"):
            DisplayManager._transfer_quick_visualizer_unit(manager, target)
        assert manager._quick_visualizer_unit is source
        assert source.visualizer_owner is visualizer and target.visualizer_owner is None
        assert visualizer.runtime is source.runtime
        return
    assert DisplayManager._transfer_quick_visualizer_unit(manager, target) is True
    assert manager._quick_visualizer_unit is target
    assert source.visualizer_owner is None
    assert target.visualizer_owner is visualizer
    assert visualizer.runtime is target.runtime
    assert visualizer.moves == [target.runtime]
    assert refreshed == [target]


def test_custom_layout_visualizer_display_transaction_moves_scene_and_manager_edge() -> None:
    class _Scene:
        def __init__(self) -> None:
            self.transfers = []

        def transfer_visualizer_to(self, target) -> None:
            self.transfers.append(target)

    class _Runtime:
        def __init__(self, scene) -> None:
            self.scene_controller = scene

    class _Unit:
        def __init__(self, scene, visualizer_owner=None) -> None:
            self.runtime = _Runtime(scene)
            # Manager/unit lifecycle authority: the source unit must own the live
            # Visualizer and the target must own none, or the one-owner transfer
            # invariant refuses the move.
            self.visualizer_owner = visualizer_owner

    source_scene, target_scene = _Scene(), _Scene()
    visualizer = object()
    source_unit = _Unit(source_scene, visualizer_owner=visualizer)
    target_unit = _Unit(target_scene)
    current = {"unit": source_unit}
    transfers = []

    def _transfer(unit) -> bool:
        transfers.append(unit)
        current["unit"] = unit
        return True

    layout = QuickCustomLayoutOwner(
        settings_manager=None,
        participants_provider=lambda: (),
        visualizer_provider=lambda: (visualizer, current["unit"]),
        reload_request=lambda _kind: None,
        visualizer_unit_transfer=_transfer,
    )
    layout._bindings = {
        "source": _DisplayBinding(
            identity="source",
            monitor_route="1",
            unit=source_unit,
            screen=object(),
            geometry=QRect(0, 0, 800, 600),
        ),
        "target": _DisplayBinding(
            identity="target",
            monitor_route="2",
            unit=target_unit,
            screen=object(),
            geometry=QRect(800, 0, 800, 600),
        ),
    }

    layout._transfer_visualizer_display_transaction(source_scene, target_scene)

    assert source_scene.transfers == [target_scene]
    assert target_scene.transfers == []
    assert transfers == [target_unit]
    assert current["unit"] is target_unit


def test_custom_layout_visualizer_display_transaction_rolls_scene_back_on_lifecycle_failure() -> None:
    class _Scene:
        def __init__(self) -> None:
            self.transfers = []

        def transfer_visualizer_to(self, target) -> None:
            self.transfers.append(target)

    class _Runtime:
        def __init__(self, scene) -> None:
            self.scene_controller = scene

    class _Unit:
        def __init__(self, scene, visualizer_owner=None) -> None:
            self.runtime = _Runtime(scene)
            self.visualizer_owner = visualizer_owner

    source_scene, target_scene = _Scene(), _Scene()
    visualizer = object()
    source_unit = _Unit(source_scene, visualizer_owner=visualizer)
    target_unit = _Unit(target_scene)
    layout = QuickCustomLayoutOwner(
        settings_manager=None,
        participants_provider=lambda: (),
        visualizer_provider=lambda: (visualizer, source_unit),
        reload_request=lambda _kind: None,
        visualizer_unit_transfer=lambda _unit: (_ for _ in ()).throw(
            RuntimeError("manager transfer failed")
        ),
    )
    layout._bindings = {
        "source": _DisplayBinding(
            identity="source", monitor_route="1", unit=source_unit,
            screen=object(), geometry=QRect(0, 0, 800, 600),
        ),
        "target": _DisplayBinding(
            identity="target", monitor_route="2", unit=target_unit,
            screen=object(), geometry=QRect(800, 0, 800, 600),
        ),
    }

    with pytest.raises(RuntimeError, match="manager transfer failed"):
        layout._transfer_visualizer_display_transaction(source_scene, target_scene)

    assert source_scene.transfers == [target_scene]
    assert target_scene.transfers == [source_scene]


# The display move's tests (plan 1B.12) run on the real Visualizer owner and its real live commit in
# tests/test_visualizer_display_move_retarget.py (1C.2): a stubbed commit hid that the move's own Save
# refused its promotion and rebuilt the whole runtime on every move.


def test_content_extent_side_drag_and_uniform_scale_math() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._bindings = {
        "display:a": _DisplayBinding(
            identity="display:a",
            monitor_route="1",
            unit=SimpleNamespace(),
            screen=None,
            geometry=QRect(0, 0, 3840, 2160),
        )
    }
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("friend_pulse", "display:a"),
        model_identity="friend_pulse",
        baseline_global_rect=QRect(100, 100, 610, 334),
        current_global_rect=QRect(100, 100, 610, 334),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(610.0, 334.0),
    )
    assert item.current_content_extent == (610.0, 334.0)
    assert item.resize_scale == pytest.approx(1.0)

    # Vertical side drag: outer height and content-box height grow by the cursor
    # delta (scale 1); width and the box width are preserved exactly.
    start = QPoint(item.current_global_rect.center())
    assert owner.begin_resize(item, "bottom", start) is True
    assert owner.update_resize(
        item, "bottom", QPoint(start.x(), start.y() + 120), True
    ) is True
    assert item.current_global_rect.width() == 610
    assert item.current_global_rect.height() == pytest.approx(454, abs=1)
    assert item.current_content_extent[0] == pytest.approx(610.0)
    assert item.current_content_extent[1] == pytest.approx(454.0, abs=1)
    assert item.current_size_payload["content_extent"][1] == pytest.approx(
        item.current_content_extent[1]
    )

    # Uniform wheel: corners/wheel stay enlarge/shrink, scaling the whole box;
    # the logical content box value itself is carried through unchanged.
    box_before = item.current_content_extent
    assert owner.resize_wheel(item, 120) is True
    assert item.resize_scale > 1.0
    assert item.current_content_extent == box_before
    assert item.current_global_rect.width() == pytest.approx(
        round(box_before[0] * item.resize_scale), abs=1
    )
    assert item.current_global_rect.height() == pytest.approx(
        round(box_before[1] * item.resize_scale), abs=1
    )
    assert item.current_size_payload["content_extent"][0] == pytest.approx(
        box_before[0]
    )

    # Horizontal side drag narrows the content box width (grid column reflow lives
    # in the widget model; here we assert the box axis math).
    scale_now = float(item.resize_scale)
    start2 = QPoint(item.current_global_rect.center())
    assert owner.begin_resize(item, "left", start2) is True
    assert owner.update_resize(
        item, "left", QPoint(start2.x() + 100, start2.y()), True
    ) is True
    # Left edge moved inward by 100px -> narrower outer width, narrower box width.
    assert item.current_content_extent[0] < box_before[0] * scale_now
    assert item.current_content_extent[1] == pytest.approx(box_before[1])


def test_content_extent_diagonal_corner_reflows_both_axes_without_repurposing_uniform_corner() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._bindings = {
        "display:a": _DisplayBinding(
            identity="display:a",
            monitor_route="1",
            unit=SimpleNamespace(),
            screen=None,
            geometry=QRect(0, 0, 3840, 2160),
        )
    }
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("media", "display:a"),
        model_identity="media",
        baseline_global_rect=QRect(100, 100, 520, 210),
        current_global_rect=QRect(100, 100, 520, 210),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(520.0, 210.0),
    )

    start = QPoint(item.current_global_rect.center())
    assert owner.begin_resize(item, "content_bottom_right", start) is True
    assert owner.update_resize(
        item,
        "content_bottom_right",
        QPoint(start.x() + 120, start.y() + 80),
        True,
    ) is True
    assert item.resize_scale == pytest.approx(1.0)
    assert item.current_global_rect.width() == pytest.approx(640, abs=1)
    assert item.current_global_rect.height() == pytest.approx(290, abs=1)
    assert item.current_content_extent[0] == pytest.approx(640.0, abs=1)
    assert item.current_content_extent[1] == pytest.approx(290.0, abs=1)

    # The established white square corner remains the uniform whole-widget
    # gesture. It must not become another content-extent corner by accident.
    box_before = item.current_content_extent
    scale_before = item.resize_scale
    start2 = QPoint(item.current_global_rect.center())
    assert owner.begin_resize(item, "bottom_right", start2) is True
    assert owner.update_resize(
        item,
        "bottom_right",
        QPoint(start2.x() + 50, start2.y() + 50),
        True,
    ) is True
    assert item.resize_scale > scale_before
    assert item.current_content_extent == box_before


def _child_edit_item(*, role_handle: str = "bottom_right") -> CustomLayoutSessionItem:
    return CustomLayoutSessionItem(
        source_key=CustomLayoutKey("abandonment_issues", "display:a"),
        model_identity="abandonment_issues",
        baseline_global_rect=QRect(100, 100, 700, 400),
        current_global_rect=QRect(100, 100, 700, 400),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(700.0, 400.0),
        custom_child_roles=(
            freeform_artwork_child_role(
                resize_handles=(role_handle,),
                movable=True,
            ),
        ),
    )


def test_movable_child_repeat_move_uses_current_geometry_and_cancel_retires_origin() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    item = _child_edit_item()

    assert owner.begin_child_move(item, "artwork", QPoint(100, 100), 700.0, 400.0)
    assert owner.update_child_move(item, "artwork", QPoint(170, 140), True)
    first = item.child_size("artwork")
    assert first.x_offset == pytest.approx(0.1)
    assert first.y_offset == pytest.approx(0.1)

    # A second gesture must begin from the currently committed placement rather
    # than replaying the first press origin.
    assert owner.begin_child_move(item, "artwork", QPoint(300, 200), 700.0, 400.0)
    assert owner.update_child_move(item, "artwork", QPoint(335, 220), True)
    second = item.child_size("artwork")
    assert second.x_offset == pytest.approx(0.15)
    assert second.y_offset == pytest.approx(0.15)

    assert owner.begin_child_move(item, "artwork", QPoint(10, 10), 700.0, 400.0)
    owner.cancel_child_gesture(item)
    assert owner.update_child_move(item, "artwork", QPoint(200, 200), True) is False
    assert item.child_size("artwork") == second


def test_child_move_folds_reflow_compensation_once_and_zero_motion_is_noop() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    item = _child_edit_item()

    # Merely pressing/releasing an on-rail role must not detach it or manufacture
    # persisted placement just because its family currently has sibling reflow.
    assert owner.begin_child_move(
        item, "artwork", QPoint(100, 100), 700.0, 400.0, 70.0, 40.0
    )
    assert owner.update_child_move(
        item, "artwork", QPoint(100, 100), True
    ) is False
    assert item.child_size("artwork").x_offset == pytest.approx(0.0)
    assert item.child_size("artwork").y_offset == pytest.approx(0.0)

    # The first real move folds the current logical family displacement into the
    # authored-relative offset, then adds the pointer delta. When the retained
    # family gate drops its reflow contribution, the child therefore stays under
    # the pointer rather than jumping back to its canonical anchor.
    assert owner.begin_child_move(
        item, "artwork", QPoint(100, 100), 700.0, 400.0, 70.0, 40.0
    )
    assert owner.update_child_move(
        item, "artwork", QPoint(107, 104), True
    )
    first = item.child_size("artwork")
    assert first.x_offset == pytest.approx(0.11)
    assert first.y_offset == pytest.approx(0.11)

    # Once detached, the family supplies zero compensation. A later gesture is a
    # normal delta from the committed geometry and must not add the old reflow a
    # second time.
    assert owner.begin_child_move(
        item, "artwork", QPoint(300, 200), 700.0, 400.0, 0.0, 0.0
    )
    assert owner.update_child_move(
        item, "artwork", QPoint(307, 204), True
    )
    second = item.child_size("artwork")
    assert second.x_offset == pytest.approx(0.12)
    assert second.y_offset == pytest.approx(0.12)


def test_left_child_resize_persists_origin_shift_so_opposite_edge_stays_fixed() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    item = _child_edit_item(role_handle="bottom_left")

    assert owner.begin_child_resize(
        item, "artwork", "bottom_left", QPoint(500, 500),
        200.0, 100.0, 1000.0, 500.0,
    )
    # Drag the left edge right by 40px while keeping bottom unchanged. Width
    # becomes 80% and the authored-relative origin advances by exactly 40/1000.
    assert owner.update_child_resize(
        item, "artwork", "bottom_left", QPoint(540, 500), True
    )
    geometry = item.child_size("artwork")
    assert geometry.width_scale == pytest.approx(0.8)
    assert geometry.height_scale == pytest.approx(1.0)
    assert geometry.x_offset == pytest.approx(0.04)
    assert geometry.y_offset == pytest.approx(0.0)


def test_top_child_resize_persists_origin_shift_and_cancel_cannot_replay() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    item = _child_edit_item(role_handle="top_right")

    assert owner.begin_child_resize(
        item, "artwork", "top_right", QPoint(500, 500),
        200.0, 100.0, 1000.0, 500.0,
    )
    assert owner.update_child_resize(
        item, "artwork", "top_right", QPoint(500, 520), False
    )
    geometry = item.child_size("artwork")
    assert geometry.height_scale == pytest.approx(0.8)
    assert geometry.y_offset == pytest.approx(0.04)

    owner.cancel_child_gesture(item)
    assert owner.update_child_resize(
        item, "artwork", "top_right", QPoint(500, 550), True
    ) is False
    assert item.child_size("artwork") == geometry


@pytest.mark.parametrize("content_box", (None, (700.0, 380.0)))
@pytest.mark.parametrize("widget_id", (
    "reddit", "gmail", "media", "friend_pulse", "system_stats",
    "achievement_pulse", "abandonment_issues",
))
def test_unsaved_header_flip_and_independent_child_survive_wheel_and_corner_resize(widget_id, content_box) -> None:
    """Uniform resizing may scale the shell, never rehydrate stale child payloads.

    These are the real shared-owner operations used by every Header-editable
    family. The child cache and published payload must agree before Save, after
    wheel, after corner resize, and after flipping back without leaving Edit.
    """
    descriptor = get_widget_runtime_descriptor(widget_id)
    assert descriptor is not None
    roles = {role.role_id: role for role in descriptor.custom_child_roles}
    assert "header" in roles and roles["header"].alignment_flip
    other = next((role.role_id for role in roles.values()
                  if role.role_id != "header" and role.movable), None)
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey(widget_id, "display:a"),
        model_identity=widget_id,
        baseline_global_rect=QRect(140, 130, 700, 380),
        current_global_rect=QRect(140, 130, 700, 380),
        baseline_size_payload={"content_extent": list(content_box)} if content_box else {},
        current_size_payload={"content_extent": list(content_box)} if content_box else {},
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        content_extent_axes=frozenset(descriptor.content_extent_axes),
        baseline_content_extent=content_box,
        current_content_extent=content_box,
        custom_child_roles=descriptor.custom_child_roles,
        authored_reference_size=(700.0, 380.0),
    )
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}), participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    owner._bindings = {"display:a": _DisplayBinding(
        identity="display:a", monitor_route="1", unit=SimpleNamespace(),
        screen=None, geometry=QRect(0, 0, 3840, 2160),
    )}
    owner._descriptors = {item.source_key: descriptor}
    # Avoid unrelated visual guide plumbing; invoke the same actual owner path.
    owner._publish_uniform_wheel_guides = lambda _item: None
    assert owner.flip_child_alignment(item, "header")
    assert item.child_size("header").alignment == "right"
    if other:
        custom = CustomChildSize(x_offset=0.11, y_offset=0.09)
        assert item.set_child_size(other, custom)
        item.current_size_payload = custom_owner_module.update_child_geometry_payload(
            item.current_size_payload, item.custom_child_roles, item.current_child_sizes
        )
    assert owner.resize_wheel(item, 120)
    if content_box:
        assert item.current_size_payload["content_extent"] == list(content_box)
    assert item.current_size_payload["child_geometry"]["header"]["alignment"] == "right"
    if other:
        assert item.current_size_payload["child_geometry"][other] == custom.to_mapping()
    assert owner._apply_uniform_scale(item, 1.10, QRect(item.current_global_rect))
    assert item.current_size_payload["child_geometry"]["header"]["alignment"] == "right"
    if other:
        assert item.current_size_payload["child_geometry"][other] == custom.to_mapping()
    assert owner.flip_child_alignment(item, "header")
    assert item.child_size("header").is_authored
    assert owner.resize_wheel(item, -120)
    assert "header" not in item.current_size_payload.get("child_geometry", {})
    if other:
        assert item.current_size_payload["child_geometry"][other] == custom.to_mapping()


@pytest.mark.parametrize("widget_id", ("reddit", "gmail", "media"))
def test_flip_wheel_restore_repeatedly_returns_authored_shape_and_clears_stale_extent(widget_id) -> None:
    """Reset cannot replay an old flip, content extent, or transient child floor."""
    descriptor = get_widget_runtime_descriptor(widget_id)
    assert descriptor is not None
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey(widget_id, "display:a"),
        model_identity=widget_id,
        baseline_global_rect=QRect(240, 170, 700, 380),
        current_global_rect=QRect(240, 170, 700, 380),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        custom_child_roles=descriptor.custom_child_roles,
        size_reset_capable=True,
        authored_reference_size=(700.0, 380.0),
        authored_size_payload={},
    )
    session = CustomLayoutSession()
    session.add_item(item)
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}), participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    owner._active = True
    owner._session = session
    owner._bindings = {"display:a": _DisplayBinding(
        identity="display:a", monitor_route="1", unit=SimpleNamespace(),
        screen=None, geometry=QRect(0, 0, 3840, 2160),
    )}
    owner._descriptors = {item.source_key: descriptor}
    owner._publish_uniform_wheel_guides = lambda _item: None
    for _ in range(2):
        assert owner.flip_child_alignment(item, "header")
        assert owner.resize_wheel(item, 120)
        assert item.current_size_payload["child_geometry"]["header"]["alignment"] == "right"
        item.child_content_requirement = (760.0, 410.0)
        position_before_reset = item.current_global_rect.topLeft()
        assert owner.restore_item_size(item)
        assert item.current_global_rect.topLeft() == position_before_reset
        assert item.current_global_rect.size() == QSize(700, 380)
        assert item.current_size_payload.get("child_geometry") is None
        assert item.current_size_payload.get("content_extent") is None
        assert item.current_child_sizes == {}
        assert item.current_content_extent is None
        assert item.child_content_requirement is None
        assert item.resize_scale == pytest.approx(1.0)



@pytest.mark.parametrize("widget_id", ("reddit", "gmail", "media"))
def test_three_level_undo_retains_only_three_completed_edit_actions(widget_id) -> None:
    """The existing session is the only undo geometry/payload owner."""
    descriptor = get_widget_runtime_descriptor(widget_id)
    assert descriptor is not None
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey(widget_id, "display:a"),
        model_identity=widget_id,
        baseline_global_rect=QRect(140, 130, 700, 380),
        current_global_rect=QRect(140, 130, 700, 380),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        custom_child_roles=descriptor.custom_child_roles,
        authored_reference_size=(700.0, 380.0),
    )
    session = CustomLayoutSession()
    session.add_item(item)
    settings = _Settings({})
    owner = QuickCustomLayoutOwner(
        settings_manager=settings, participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    owner._session = session
    owner._active = True
    owner._bindings = {"display:a": _DisplayBinding(
        identity="display:a", monitor_route="1", unit=SimpleNamespace(),
        screen=None, geometry=QRect(0, 0, 3840, 2160),
    )}
    owner._descriptors = {item.source_key: descriptor}
    owner._publish_uniform_wheel_guides = lambda _item: None
    original = QRect(item.current_global_rect)

    # Four completed actions: the first flip must fall out of the bounded
    # history while newer wheel/flip actions retain their original order.
    assert owner.flip_child_alignment(item, "header")         # 1: right
    assert owner.resize_wheel(item, 120)                      # 2: larger
    enlarged = QRect(item.current_global_rect)
    assert enlarged.size() != original.size()
    assert owner.flip_child_alignment(item, "header")         # 3: authored
    assert owner.flip_child_alignment(item, "header")         # 4: right
    assert len(owner._undo_history) == 3
    assert owner.undo_last_change()                            # 4 -> 3
    assert item.child_size("header").is_authored
    assert item.current_global_rect == enlarged
    assert owner.undo_last_change()                            # 3 -> 2
    assert item.child_size("header").alignment == "right"
    assert item.current_global_rect == enlarged
    assert owner.undo_last_change()                            # 2 -> 1
    assert item.current_global_rect == original
    assert item.child_size("header").alignment == "right"
    assert item.current_size_payload["child_geometry"]["header"]["alignment"] == "right"
    assert not owner.undo_last_change(), "The fourth-previous action must be evicted"

    # An unchanged completed gesture does not consume another history slot.
    owner._begin_undo_gesture(item, "parent_move")
    owner._finish_undo_gesture("parent_move")
    assert owner._undo_history == []
    assert owner.flip_child_alignment(item, "header")
    assert len(owner._undo_history) == 1
    owner._begin_undo_gesture(item, "parent_move")
    assert not owner.undo_last_change(), "Held pointer must not replay against restored geometry"
    owner._finish_undo_gesture("parent_move")
    assert owner.undo_last_change()
    assert item.child_size("header").alignment == "right"
    assert not owner.undo_last_change(), "Undo cannot create a redo snapshot"
    assert settings.save_calls == 0
    owner._active = False
    assert not owner.undo_last_change()


def test_three_action_undo_is_global_across_items_and_clears_on_retirement() -> None:
    """One Edit session, one bounded history even when actions alternate families."""
    session = CustomLayoutSession()
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}), participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    owner._session = session
    owner._active = True
    entries = []
    for widget_id in ("reddit", "gmail"):
        descriptor = get_widget_runtime_descriptor(widget_id)
        assert descriptor is not None
        item = CustomLayoutSessionItem(
            source_key=CustomLayoutKey(widget_id, "display:a"),
            model_identity=widget_id, baseline_global_rect=QRect(50, 50, 600, 300),
            current_global_rect=QRect(50, 50, 600, 300),
            baseline_size_payload={}, current_size_payload={},
            baseline_enabled=True, current_enabled=True,
            custom_child_roles=descriptor.custom_child_roles,
        )
        session.add_item(item)
        owner._descriptors[item.source_key] = descriptor
        entries.append(item)
    reddit, gmail = entries
    assert owner.flip_child_alignment(reddit, "header")
    assert owner.flip_child_alignment(gmail, "header")
    assert owner.flip_child_alignment(reddit, "header")
    assert owner.undo_last_change()
    assert reddit.child_size("header").alignment == "right"
    assert owner.undo_last_change()
    assert gmail.child_size("header").is_authored
    assert owner.undo_last_change()
    assert reddit.child_size("header").is_authored
    assert not owner.undo_last_change()
    assert owner.flip_child_alignment(gmail, "header")
    assert len(owner._undo_history) == 1
    # Session retirement must discard item references and the whole history.
    owner._finish()
    assert owner._undo_history == []
    assert not owner.undo_last_change()


def test_restore_size_clears_child_size_placement_and_floor_but_preserves_parent_xy() -> None:
    descriptor = get_widget_runtime_descriptor("abandonment_issues")
    assert descriptor is not None
    roles = descriptor.custom_child_roles
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("abandonment_issues", "display:a"),
        model_identity="abandonment_issues",
        baseline_global_rect=QRect(310, 260, 900, 550),
        current_global_rect=QRect(310, 260, 900, 550),
        baseline_size_payload={},
        current_size_payload={
            CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY: {
                "artwork": {
                    "width_scale": 1.8,
                    "height_scale": 1.4,
                    "x_offset": 0.22,
                    "y_offset": 0.11,
                }
            },
            "content_extent": [900.0, 550.0],
        },
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(700.0, 400.0),
        current_content_extent=(900.0, 550.0),
        custom_child_roles=roles,
        current_child_sizes={
            "artwork": CustomChildSize(1.8, 1.4, 0.22, 0.11)
        },
        child_content_requirement=(900.0, 550.0),
        size_reset_capable=True,
        authored_reference_size=(700.0, 400.0),
        authored_size_payload={},
    )
    session = CustomLayoutSession()
    session.add_item(item)
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._active = True
    owner._session = session
    owner._bindings = {
        "display:a": _DisplayBinding(
            identity="display:a", monitor_route="1", unit=SimpleNamespace(),
            screen=None, geometry=QRect(0, 0, 3840, 2160),
        )
    }
    owner._descriptors = {item.source_key: descriptor}

    assert owner.restore_item_size(item) is True
    assert (item.current_global_rect.x(), item.current_global_rect.y()) == (310, 260)
    assert (item.current_global_rect.width(), item.current_global_rect.height()) == (700, 400)
    assert CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY not in item.current_size_payload
    assert item.current_child_sizes == {}
    assert item.child_content_requirement is None


def test_child_requirement_cannot_change_parent_extent_without_an_outer_handle() -> None:
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("abandonment_issues", "display:a"),
        model_identity="abandonment_issues",
        baseline_global_rect=QRect(100, 100, 700, 400),
        current_global_rect=QRect(100, 100, 700, 400),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(700.0, 400.0),
        custom_child_roles=(freeform_artwork_child_role(resize_handles=("bottom_right",)),),
    )
    before = (QRect(item.current_global_rect), item.current_content_extent,
              dict(item.current_size_payload))
    for requirement in ((900.0, 550.0), (760.0, 460.0), (5000.0, 10000.0)):
        assert owner.ensure_child_content_extent(item, *requirement) is False
        assert item.current_global_rect == before[0]
        assert item.current_content_extent == before[1]
        assert item.current_size_payload == before[2]
        assert item.child_content_requirement is None
    assert owner.clear_child_content_extent(item) is False


def test_child_edit_selection_change_retires_previous_transient_state_by_object_identity() -> None:
    role = freeform_artwork_child_role(
        resize_handles=("bottom_right",),
        movable=True,
    )
    first = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("abandonment_issues", "display:a"),
        model_identity="abandonment_issues",
        baseline_global_rect=QRect(100, 100, 700, 400),
        current_global_rect=QRect(100, 100, 700, 400),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        custom_child_roles=(role,),
        child_content_requirement=(760.0, 460.0),
    )
    second = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("media", "display:a"),
        model_identity="media",
        baseline_global_rect=QRect(900, 100, 700, 400),
        current_global_rect=QRect(900, 100, 700, 400),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        custom_child_roles=(role,),
    )
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )

    owner._selected_child_edit_item = first
    assert owner.begin_child_move(
        first, "artwork", QPoint(500, 500), 700.0, 400.0
    ) is True
    assert first.source_key in owner._child_move_origins

    owner._on_child_edit_selection_changed(second)

    assert first.source_key not in owner._child_move_origins
    assert first.child_content_requirement is None
    assert owner._selected_child_edit_item is second


def test_resize_side_drag_snaps_and_wheel_only_publishes_guides() -> None:
    class _GuideScene:
        def __init__(self) -> None:
            self.calls: list[dict[str, tuple[tuple[int, str], ...]]] = []

        def set_custom_layout_guides(self, *, vertical=(), horizontal=()) -> None:
            self.calls.append({
                "vertical": tuple(vertical),
                "horizontal": tuple(horizontal),
            })

    scene = _GuideScene()
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}),
        participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None,
    )
    owner._bindings = {
        "display:a": _DisplayBinding(
            identity="display:a",
            monitor_route="1",
            unit=display_unit_double(display_runtime_double(scene_controller=scene)),
            screen=None,
            geometry=QRect(0, 0, 2000, 1200),
        )
    }
    target = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("friend_pulse", "display:a"),
        model_identity="friend_pulse",
        baseline_global_rect=QRect(100, 200, 700, 300),
        current_global_rect=QRect(100, 200, 700, 300),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
        content_extent_axes=frozenset({"vertical", "horizontal"}),
        baseline_content_extent=(700.0, 300.0),
    )
    # Peer whose left edge sits at x=900; the target's right edge will be dragged
    # to 896 (4px shy) and should snap flush onto it.
    peer = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("reddit", "display:a"),
        model_identity="reddit",
        baseline_global_rect=QRect(900, 200, 300, 400),
        current_global_rect=QRect(900, 200, 300, 400),
        baseline_size_payload={},
        current_size_payload={},
        baseline_enabled=True,
        current_enabled=True,
        resize_capable=True,
    )
    owner._session = SimpleNamespace(active_items=lambda: (target, peer))

    start = QPoint(target.current_global_rect.center())
    assert owner.begin_resize(target, "right", start) is True
    # Move the cursor +96px right: free right edge = 100 + 700 + 96 = 896.
    assert owner.update_resize(
        target, "right", QPoint(start.x() + 96, start.y()), False
    ) is True

    # Right edge snapped flush to the peer's left edge (900); left edge anchored.
    assert target.current_global_rect.x() == 100
    assert (
        target.current_global_rect.x() + target.current_global_rect.width() == 900
    )
    published = [c for c in scene.calls if c["vertical"] or c["horizontal"]]
    assert published, "resize drag published no alignment guide"
    assert (900, "peer") in published[-1]["vertical"]

    # Release clears the transient guides at the gesture boundary.
    owner.update_resize(target, "right", QPoint(start.x() + 96, start.y()), True)
    assert scene.calls[-1] == {"vertical": (), "horizontal": ()}

    # The wheel remains a discrete free enlarge/shrink: it may publish a nearby
    # alignment guide, but the resolver's suggested scale must never snap the
    # geometry onto that line. Seat the box just left of the peer with a clean
    # logical content box so the uniform enlarge grows its right edge toward the
    # peer (880 -> 895) without ever landing on it.
    target.set_geometry(
        QRect(280, 200, 600, 300), resize_scale=1.0, content_extent=(600.0, 300.0)
    )
    right_before = target.current_global_rect.x() + target.current_global_rect.width()
    calls_before_wheel = len(scene.calls)
    assert owner.resize_wheel(target, 120) is True
    assert len(scene.calls) > calls_before_wheel
    right_after = target.current_global_rect.x() + target.current_global_rect.width()
    assert right_after != 900
    published = [c for c in scene.calls[calls_before_wheel:] if c["vertical"] or c["horizontal"]]
    assert published
    assert (900, "peer") in published[-1]["vertical"]
    assert right_after != right_before


def test_parse_content_extent_accepts_valid_pairs_only() -> None:
    from rendering.quick.custom_layout_owner import _parse_content_extent

    assert _parse_content_extent([610.0, 566.0]) == (610.0, 566.0)
    assert _parse_content_extent((420, 300)) == (420.0, 300.0)
    assert _parse_content_extent(None) is None
    assert _parse_content_extent([610.0]) is None
    assert _parse_content_extent([610.0, 0.0]) is None
    assert _parse_content_extent([-1.0, 300.0]) is None
    assert _parse_content_extent(["x", "y"]) is None
    assert _parse_content_extent("610x300") is None


def test_wheel_does_not_resurrect_saved_header_flip_after_unsaved_flip_back() -> None:
    """The admitted baseline may already contain a saved orientation override."""
    descriptor = get_widget_runtime_descriptor("system_stats")
    assert descriptor is not None
    saved = CustomChildSize(alignment="right")
    baseline = {CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY: {"header": saved.to_mapping()}}
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey("system_stats", "display:a"),
        model_identity="system_stats",
        baseline_global_rect=QRect(140, 130, 700, 380),
        current_global_rect=QRect(140, 130, 700, 380),
        baseline_size_payload=baseline, current_size_payload=dict(baseline),
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        custom_child_roles=descriptor.custom_child_roles,
        baseline_child_sizes={"header": saved},
        current_child_sizes={"header": saved},
        authored_reference_size=(700.0, 380.0),
    )
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}), participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    owner._bindings = {"display:a": _DisplayBinding(
        identity="display:a", monitor_route="1", unit=SimpleNamespace(),
        screen=None, geometry=QRect(0, 0, 3840, 2160),
    )}
    owner._descriptors = {item.source_key: descriptor}
    owner._publish_uniform_wheel_guides = lambda _item: None
    assert owner.flip_child_alignment(item, "header")
    assert item.child_size("header").is_authored
    assert owner.resize_wheel(item, 120)
    assert "header" not in item.current_size_payload.get(CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY, {})
    assert owner.flip_child_alignment(item, "header")
    assert owner.resize_wheel(item, 120)
    assert item.current_size_payload[CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY]["header"]["alignment"] == "right"


def test_reversed_dense_parent_left_resize_admits_measured_gutter_not_authored_floor(qt_app, monkeypatch) -> None:
    """One gesture samples a retained family allowance; repeated samples settle.

    No child collision override can affect parent sizing. An unadvertised family
    keeps its ordinary authored floor, and changing a visible rectangle always
    publishes immediately, including when moving back from the clamped edge.
    """
    from rendering.quick.custom_layout_size import quick_custom_content_extent_minimum_size

    screen = qt_app.primaryScreen()
    assert screen is not None
    bounds = QRect(screen.geometry())
    if bounds.width() < 900 or bounds.height() < 650:
        bounds = QRect(0, 0, 1600, 900)
    key = CustomLayoutKey("achievement_pulse", "display:trim")
    initial = QRect(bounds.x() + 180, bounds.y() + 110, 540, 361)
    item = CustomLayoutSessionItem(
        source_key=key, model_identity="achievement_pulse",
        baseline_global_rect=QRect(initial), current_global_rect=QRect(initial),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True, resize_capable=True,
        resize_scale=0.9, baseline_resize_scale=0.9,
        content_extent_axes=frozenset(("horizontal", "vertical")),
        content_extent_minimum_size=(600, 401),
        baseline_content_extent=(600.0, 401.0),
        current_content_extent=(600.0, 401.0),
        authored_reference_size=(600, 401),
        child_collision_enabled=False,
    )
    class _Retained:
        def __init__(self):
            self.allowance = 52.0
            self.reads = 0
        def property(self, name):
            assert name == "customLeadingTrimAllowance"
            self.reads += 1
            return self.allowance
    retained = _Retained()
    presenter = SimpleNamespace(
        presentation_for_widget_id=lambda _wid: SimpleNamespace(item=retained),
    )
    binding = _DisplayBinding(
        identity=key.display_identity, monitor_route="1",
        unit=SimpleNamespace(presenter=presenter), screen=screen,
        geometry=bounds,
    )
    owner = QuickCustomLayoutOwner(
        settings_manager=_Settings({}), participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _kind: None,
    )
    owner._bindings = {binding.identity: binding}
    owner._descriptors = {key: get_widget_runtime_descriptor("achievement_pulse")}
    session = CustomLayoutSession()
    session.add_item(item)
    owner._session = session
    monkeypatch.setattr(owner, "_snap_resize_edges", lambda _item, _binding, rect, **_kwargs: rect)
    start = QPoint(initial.x(), initial.y())
    assert quick_custom_content_extent_minimum_size(item).width() == 540
    assert owner.begin_resize(item, "left", start)
    assert retained.reads == 1
    assert item.content_extent_minimum_size == (548, 401)
    origin = owner._resize_origins[key]
    # Inward movement may trim the measured empty gutter while the opposite
    # edge remains anchored and Y stays untouched.
    assert owner._resize_content_edge(item, origin, "left", start + QPoint(32, 0))
    changed = QRect(item.current_global_rect)
    assert changed.x() == initial.x() + 32
    assert changed.right() == initial.right()
    assert changed.height() == initial.height()
    assert retained.reads == 1
    # Saturation does not create an endless geometry publication loop.
    assert owner._resize_content_edge(item, origin, "left", start + QPoint(500, 0))
    saturated = QRect(item.current_global_rect)
    assert saturated.width() >= int(548 * 0.9)
    assert owner._resize_content_edge(item, origin, "left", start + QPoint(500, 0)) is False
    assert item.current_global_rect == saturated
    assert owner._resize_content_edge(item, origin, "left", start + QPoint(20, 0))
    assert item.current_global_rect.width() > saturated.width()
    # The final sample may be unchanged, but release must still finish undo.
    assert owner.update_resize(item, "left", start + QPoint(20, 0), True) is False
    assert key not in owner._resize_origins
    assert owner._undo_pending is None
    assert retained.reads == 1
    # Restore Size's authored dimensions are not redefined by the trim.
    assert item.authored_reference_size == (600, 401)
    # The next non-trimmable gesture restores the ordinary minimum.
    retained.allowance = 0.0
    assert owner.begin_resize(item, "left", start)
    assert item.content_extent_minimum_size == (600, 401)
    assert retained.reads == 2
    owner._resize_origins.clear()

@pytest.mark.parametrize("family,authored,flipped", (
    ("reddit", ("age", "ago", "title"), ("title", "age", "ago")),
    ("reddit2", ("age", "ago", "title"), ("title", "age", "ago")),
    ("gmail", ("timestamp", "sender", "subject"), ("sender", "subject", "timestamp")),
))
def test_column_rail_swap_is_one_bounded_owner_undo_action_and_restores_authored_order(
    family, authored, flipped,
):
    """The session owns semantic ordering, not QML delegates or row IDs."""
    session = CustomLayoutSession()
    settings = _Settings({})
    owner = QuickCustomLayoutOwner(
        settings_manager=settings, participants_provider=lambda: (),
        visualizer_provider=lambda: (None, None), reload_request=lambda _: None,
    )
    descriptor = get_widget_runtime_descriptor(family)
    assert descriptor is not None
    item = CustomLayoutSessionItem(
        source_key=CustomLayoutKey(family, "display:a"), model_identity=family,
        baseline_global_rect=QRect(40, 50, 600, 300),
        current_global_rect=QRect(40, 50, 600, 300),
        baseline_size_payload={}, current_size_payload={},
        baseline_enabled=True, current_enabled=True,
        custom_child_roles=descriptor.custom_child_roles,
    )
    session.add_item(item)
    owner._active = True
    owner._session = session
    owner._descriptors[item.source_key] = descriptor
    assert not owner.swap_column_rail_roles(item, authored[0], authored[0])
    assert not owner.swap_column_rail_roles(item, authored[0], "invalid")
    assert len(owner._undo_history) == 0
    assert owner.swap_column_rail_roles(item, authored[0], authored[2])
    assert item.current_size_payload["column_rails"] == [authored[2], authored[1], authored[0]]
    assert len(owner._undo_history) == 1
    assert owner.undo_last_change()
    assert item.current_size_payload.get("column_rails") is None
    assert not owner.undo_last_change()
    assert owner.flip_child_alignment(item, "header")
    assert owner.swap_column_rail_roles(item, flipped[0], flipped[2])
    assert item.current_size_payload["column_rails"] == [flipped[2], flipped[1], flipped[0]]
    assert owner.undo_last_change()
    assert item.current_size_payload.get("column_rails") is None
    assert item.child_size("header").alignment == "right"
    assert settings.save_calls == 0
