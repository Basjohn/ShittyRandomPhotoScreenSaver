"""Integrated production admission pin for Visualizer CUSTOM monitor routing."""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

import pytest

from engine import visualizer_admission
from engine.display_manager import DisplayManager
from rendering.quick.display_unit import QuickDisplayUnit
from tests._display_manager_doubles import admit_double, show_widgets


class _Presenter:
    def __init__(self, media_model=None) -> None:
        self._media_presentation = (
            None
            if media_model is None
            else SimpleNamespace(model=media_model)
        )
        # Mirrors the real display presenter default (ordinary authored layout
        # on until CUSTOM disables it); read by
        # VisualizerHostBinding.resolve_placement.
        self.authored_layout_enabled = True

    def presentation_for_widget_id(self, widget_id: str):
        if widget_id == "media":
            return self._media_presentation
        return None

    def geometry_for(self, widget_id: str):
        return getattr(self.presentation_for_widget_id(widget_id), "geometry", None)

    # No-op setters the current owner construction path calls on the presenter.
    def set_layout_observer(self, _observer) -> None:
        return None

    def set_external_stack_obstacles(self, *_args, **_kwargs) -> None:
        return None

    def set_authored_layout_enabled(self, enabled, **_kwargs) -> None:
        self.authored_layout_enabled = bool(enabled)


def _live_unit(
    screen_index: int,
    *,
    binding_loss=None,
    media_model=None,
) -> QuickDisplayUnit:
    """Build a live production-unit shell without depending on CI screen count."""

    from tests._display_manager_doubles import (input_controller_double, scene_controller_double,
                                                visualizer_host_double)

    # The real controllers' setters as no-ops (a setter DisplayManager starts calling never breaks this shell).
    scene_controller = scene_controller_double()
    return QuickDisplayUnit(
        runtime=SimpleNamespace(
            **vars(visualizer_host_double(
                screen_index=screen_index,
                runtime_generation=805,  # same active generation as the manager fixture
                visualizer_contains_scene_position=lambda _position: True)),
            binding_loss=binding_loss,
            scene_controller=scene_controller,
            input_controller=input_controller_double(),
            window=SimpleNamespace(bound_screen=object()),
            # display_bounds() reads display_identity.geometry; give each screen
            # a distinct non-overlapping rect like a real dual-display topology.
            display_identity=SimpleNamespace(
                geometry=(screen_index * 1920, 0, 1920, 1080)
            ),
        ),
        presenter=_Presenter(media_model),
        ctrl_coordinator=SimpleNamespace(),
        ctrl_key=object(),
    )


def _manager(position: str) -> DisplayManager:
    from tests._display_manager_doubles import bare_display_manager

    manager = bare_display_manager()      # every plain __init__ default, then this test's own state
    manager._runtime_generation = 805
    admit_double(manager)
    manager._quick_custom_layout_owner = SimpleNamespace(is_active=False)
    manager.visualizer_admission.result = "not_attempted"
    manager.visualizer_admission.refusal = None
    manager._thread_manager = None
    manager._process_supervisor = None
    # __new__ bypasses __init__, so provide the resolved shadow snapshot the
    # visualizer card-style path now reads (production fills this from settings).
    from dataclasses import asdict
    from core.settings.models import ShadowSettings

    manager._shadow_values_snapshot = asdict(ShadowSettings())
    manager.settings_manager = None        # 3D Detail tiers then resolve from General's Auto
    manager.displays = []
    show_widgets(manager, {
        "family_activation": {"media": True, "visualizers": True},
        "media": {
            "enabled": True,
            "position": "Center",
            "monitor": "1",
        },
        "spotify_visualizer": {
            "enabled": True,
            "position": position,
            "monitor": "2",
        },
    })
    return manager


def test_now_playing_shows_the_media_card_of_the_other_live_display(
    monkeypatch,
) -> None:
    """CUSTOM routing: the Visualizer stands on a display without a Media card, and its Now Playing has one to show."""

    media_model = SimpleNamespace()
    media_unit = _live_unit(0, media_model=media_model)
    visualizer_unit = _live_unit(1)
    manager = _manager("Custom")
    manager.displays = [media_unit, visualizer_unit]
    manager.context_menus.refresh_all = lambda: None
    owners = []

    class _Engine:
        @staticmethod
        def get_generation_id() -> int:
            return 17

        @staticmethod
        def get_activation_id() -> int:
            return 23

    class _Owner:
        def __init__(self, runtime, *, bar_count, initial_mode, **_kwargs) -> None:
            # Absorb the current owner's construction kwargs (engine_factory,
            # card_shadow_kwargs, transition_clock, ...).
            del runtime, bar_count
            from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy

            self.controller = SimpleNamespace(
                mode_id=initial_mode,
                presentation_policy=get_visualizer_presentation_policy(initial_mode),   # the real controller's
                presentation_state=SimpleNamespace(),
                engine=_Engine(),
                settings_model=None,
                technical_config_cache=None,
                record_resolved_activation=lambda _activation: None,
            )
            self.playing = []
            self.place = SimpleNamespace(
                ordinary_host=None, older_entry=None, resolved_outer_size=lambda: (320., 140.),
                set_authored_outer_origin=lambda _x, _y: True, configure_committed_layout=lambda **_stored: None)
            self.is_retired = False
            self.is_started = False                  # the real owner's read surface: started by start()
            owners.append(self)

        def configure(self, **_kwargs) -> None:
            return None

        def engine_identity(self):
            engine = self.controller.engine
            return int(engine.get_generation_id()), int(engine.get_activation_id())

        def bind(self, **_kwargs) -> None:
            return None

        def when_first_shown(self, call) -> None:
            self.first_shown = call

        full_display = property(lambda self: self)

        def set_expanded_display_style(self, _style) -> bool:
            return False

        def set_playing(self, playing: bool, **_kwargs) -> None:
            self.playing.append(bool(playing))

        def start(self) -> None:
            self.is_started = True

        def retire(self) -> None:
            self.is_retired = True

    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

    monkeypatch.setattr(owner_module, "QuickDisplayVisualizerOwner", _Owner)
    try:
        assert manager.visualizer_admission.admit(manager.displays) is True
        assert len(owners) == 1
        owner = owners[0]
        assert manager.visualizer_admission.visualizer is owner
        # The first click is prepared once the first frame is shown, not while the start still loads.
        assert owner.first_shown == manager.visualizer_next_steps.prepare
        assert manager.visualizer_next_steps.countdown is None
        assert manager.visualizer_admission.display is visualizer_unit
        assert visualizer_unit._visualizer_owner is owner
        assert media_unit._visualizer_owner is None
        assert visualizer_unit.presenter.presentation_for_widget_id("media") is None
        assert manager.expanded_overlays.media_model is media_model
        assert owner.playing == []                       # no card tells the Visualizer anything
    finally:
        manager.expanded_overlays.release_media()
    assert manager.expanded_overlays.media_model is None


@pytest.mark.parametrize(
    ("position", "expected_screen", "expected_effective_monitor"),
    (("Custom", 1, "2"), ("Center", 0, "1")),
)
def test_two_live_units_keep_custom_route_independent_of_media(
    position: str,
    expected_screen: int,
    expected_effective_monitor: str,
    monkeypatch,
) -> None:
    manager = _manager(position)
    participants = [_live_unit(0), _live_unit(1)]
    constructed: list[QuickDisplayUnit] = []
    messages: list[str] = []

    def _construct(unit: QuickDisplayUnit) -> bool:
        assert manager.visualizer_admission.visualizer is None
        constructed.append(unit)
        admit_double(manager, object(), unit)
        return True

    manager.visualizer_admission.construct_on = _construct
    monkeypatch.setattr(
        visualizer_admission.logger,
        "info",
        lambda message, *args: messages.append(message % args),
    )
    assert all(unit.is_visualizer_participant() for unit in participants)
    assert manager.visualizer_admission.admit(participants) is True
    assert len(constructed) == 1
    assert constructed[0] is participants[expected_screen]
    assert manager.visualizer_admission.display is participants[expected_screen]
    assert manager.visualizer_admission.visualizer is not None
    assert (
        sum(unit is manager.visualizer_admission.display for unit in participants) == 1
    )

    route_records = [
        message for message in messages if "[VIS_ROUTING]" in message
    ]
    assert len(route_records) == 1
    trace = route_records[0]
    assert "runtime_generation=805" in trace
    assert f"spotify_position='{position}'" in trace
    assert "spotify_monitor='2'" in trace
    assert "media_monitor='1'" in trace
    assert f"custom={position == 'Custom'}" in trace
    assert f"effective_monitor='{expected_effective_monitor}'" in trace
    assert f"requested_screen={expected_screen}" in trace
    assert f"chosen_screen={expected_screen}" in trace
    assert "construct_result=admitted" in trace
    assert "reject_reason=None" in trace
    assert "'screen': 0, 'participating': True, 'binding_loss': None" in trace
    assert "'screen': 1, 'participating': True, 'binding_loss': None" in trace


def test_generation_trace_records_preconstruction_reject_reason(monkeypatch) -> None:
    manager = _manager("Center")
    manager.look.widgets["spotify_visualizer"] = []
    participants = [_live_unit(0), _live_unit(1)]
    messages: list[str] = []
    monkeypatch.setattr(
        visualizer_admission.logger,
        "info",
        lambda message, *args: messages.append(message % args),
    )

    assert manager.visualizer_admission.admit(participants) is False
    # A repeated failed attempt in the same manager generation must not create a
    # noisy second routing record.
    assert manager.visualizer_admission.admit(participants) is False

    route_records = [
        message for message in messages if "[VIS_ROUTING]" in message
    ]
    assert len(route_records) == 1
    assert "construct_result=rejected" in route_records[0]
    assert "reject_reason=invalid_visualizer_section" in route_records[0]


@pytest.mark.parametrize('position', ['Custom', 'Center'])
@pytest.mark.parametrize('target_present', [False, True])
def test_assigned_display_unavailable_suppresses_owner_without_delayed_work(
    position, target_present, monkeypatch,
) -> None:
    manager = _manager(position)
    # Outside CUSTOM Media owns the effective route.
    manager.look.widgets['media']['monitor'] = '2'
    participants = [_live_unit(0)]
    if target_present:
        participants.append(_live_unit(1, binding_loss=SimpleNamespace(
            as_dict=lambda: {'reason': 'test_binding_loss'},
        )))
    messages = []
    manager.visualizer_admission.construct_on = lambda _unit: pytest.fail(
        'unavailable assignment must suppress construction',
    )
    manager._thread_manager = SimpleNamespace(
        single_shot=lambda *_args: pytest.fail('no Visualizer grace or retry timer'),
    )
    monkeypatch.setattr(visualizer_admission.logger, 'info',
                        lambda message, *args: messages.append(message % args))
    assert manager.visualizer_admission.admit(participants) is False
    assert manager.visualizer_admission.visualizer is None
    trace = next(message for message in messages if '[VIS_ROUTING]' in message)
    assert 'requested_screen=1' in trace
    assert 'chosen_screen=None' in trace
    assert 'construct_result=rejected' in trace
    assert 'reject_reason=requested_display_not_participating' in trace


@pytest.mark.parametrize('position', ['Custom', 'Center'])
def test_returning_display_restores_assignment_with_one_owner(position) -> None:
    manager = _manager(position)
    manager.look.widgets['media']['monitor'] = '2'
    widgets_before = deepcopy(manager.look.widgets)
    first, assigned = _live_unit(0), _live_unit(1)
    constructed = []

    def construct(unit):
        constructed.append(unit)
        admit_double(manager, object(), unit)
        return True

    manager.visualizer_admission.construct_on = construct
    assert manager.visualizer_admission.admit([first]) is False
    assert constructed == []
    assert manager.visualizer_admission.admit([first, assigned]) is True
    assert constructed == [assigned]
    assert manager.look.widgets == widgets_before


def test_constructor_exception_preserves_canonical_stage_reason(monkeypatch) -> None:
    manager = _manager("Center")
    participants = [_live_unit(0), _live_unit(1)]
    messages: list[str] = []

    def _raise_after_stage_reason(_unit: QuickDisplayUnit) -> bool:
        manager.visualizer_admission.note(
            "exception",
            "owner_configuration_failed",
        )
        raise RuntimeError("synthetic constructor failure")

    manager.visualizer_admission.construct_on = _raise_after_stage_reason
    monkeypatch.setattr(
        visualizer_admission.logger,
        "info",
        lambda message, *args: messages.append(message % args),
    )

    with pytest.raises(RuntimeError, match="synthetic constructor failure"):
        manager.visualizer_admission.admit(participants)

    route_records = [
        message for message in messages if "[VIS_ROUTING]" in message
    ]
    assert len(route_records) == 1
    assert "construct_result=exception" in route_records[0]
    assert "reject_reason=owner_configuration_failed" in route_records[0]
