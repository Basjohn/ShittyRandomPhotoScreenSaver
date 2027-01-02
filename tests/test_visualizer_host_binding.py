"""AC-02: the Visualizer host binding is host-neutral and keeps exactly one owner.

The binding owns construct, bind, transfer, retire, input admissions and
authored layout for one host unit. Its caller keeps only the "which unit"
record. These bars drive it from a caller that is not ``DisplayManager`` and
move the owner onto a stub second host (the shape of an SMP dock / Pop Out or
the Expanded Visualizer host), then prove the manager itself no longer builds
the owner.
"""
from __future__ import annotations

import ast
from pathlib import Path
import weakref
from types import SimpleNamespace

import pytest

from engine.pause_owner import PAUSE_SETTINGS_SESSION
from tests._display_manager_doubles import bound_pause_owner, scene_controller_double, visualizer_host_double

ROOT = Path(__file__).resolve().parents[1]


class _Engine:
    @staticmethod
    def get_generation_id() -> int:
        return 41

    @staticmethod
    def get_activation_id() -> int:
        return 42


class _Place:
    """The stand-in's ``place``: where the binding puts it (``origins``), and the display of its host."""

    older_entry = None

    def __init__(self, owner) -> None:
        self._owner_ref = weakref.ref(owner)               # as the real one holds it
        self.origins: list[tuple[float, float]] = []

    @property
    def ordinary_host(self):
        return self._owner_ref().host

    def resolved_outer_size(self, _host=None):
        return (420.0, 280.0)

    def set_authored_outer_origin(self, x, y) -> bool:
        self.origins.append((float(x), float(y)))
        return True

    def refresh_stored_layout(self) -> None:
        """Retained geometry runs it on the renewal's fresh owner."""


def _owner_class(constructed: list):
    class _Owner:
        """Stands in for QuickDisplayVisualizerOwner (never a real GL owner)."""

        def __init__(self, host, *, bar_count, initial_mode, **kwargs) -> None:
            del bar_count
            self.host = host
            self.card_shadow_kwargs = kwargs.get("card_shadow_kwargs")
            self.controller = SimpleNamespace(
                mode_id=initial_mode,
                presentation_state=SimpleNamespace(),
                engine=_Engine(),
                settings_model=None,
                technical_config_cache=None,
                record_resolved_activation=lambda _activation: None,
            )
            self.is_started = False
            self.is_retired = False
            self.retire_calls = 0
            self.place = _Place(self)
            self.mode_change = SimpleNamespace(phase="idle")
            constructed.append(self)

        def when_first_shown(self, call) -> None:
            self.first_shown = call

        def configure(self, **kwargs) -> None:
            self.configured = dict(kwargs)

        def engine_identity(self):
            engine = self.controller.engine
            return int(engine.get_generation_id()), int(engine.get_activation_id())

        def bind(self, **_kwargs) -> None:
            return None

        def set_playing(self, _playing, **_kwargs) -> None:
            return None

        def set_display_power(self, _on) -> None:
            return None

        full_display = property(lambda self: self)

        def set_expanded_display_style(self, _style) -> bool:
            return False

        park_reasons = frozenset()

        @property
        def session_parked(self) -> bool:
            """The Settings session's warm park (6B-1: a pause other than Settings ends the session instead)."""
            return "settings_session" in self.park_reasons

        def set_park_reason(self, reason, active, *, blend_on_resume=False) -> bool:
            assert reason in ("paused", "settings_session"), reason
            before = self.park_reasons
            self.park_reasons = before | {reason} if active else before - {reason}
            return self.park_reasons != before

        def start(self) -> None:
            self.is_started = True

        def set_host(self, host) -> bool:
            self.host = host
            return True

        def retire(self) -> bool:
            self.retire_calls += 1
            self.is_retired = True
            return True

    return _Owner


def _panel(screen_index: int):
    """A ``VisualizerHost`` that is no display: it remembers the input it was given and what it was told to drop."""

    panel = visualizer_host_double(screen_index=screen_index, visualizer_contains_scene_position=lambda _position: True)
    panel.double_click = panel.middle_click = panel.volume_wheel = None
    panel.discarded = 0

    def admit(*, double_click, middle_click, volume_wheel) -> None:
        panel.double_click, panel.middle_click, panel.volume_wheel = double_click, middle_click, volume_wheel

    def discard() -> None:
        panel.discarded += 1

    panel.admit_visualizer_input = admit
    panel.clear_visualizer_input = lambda: admit(double_click=None, middle_click=None, volume_wheel=None)
    panel.discard_unowned_visualizer_admission = discard
    return panel


class _Presenter:
    def __init__(self, media_rect=None) -> None:
        self.authored_layout_enabled = True
        self.media_rect = media_rect
        self.observer = None
        self.obstacles = None

    def authored_geometry_for(self, widget_id):
        return self.media_rect if widget_id == "media" else None

    def geometry_for(self, widget_id):
        return self.authored_geometry_for(widget_id)

    def presentation_for_widget_id(self, _widget_id):
        return None

    def set_layout_observer(self, observer) -> None:
        self.observer = observer

    def set_external_stack_obstacles(self, obstacles, **_kwargs) -> None:
        self.obstacles = obstacles


class _StubHost:
    """A second host that is not a display unit: only the binding's host surface."""

    def __init__(self, screen_index: int, *, media_rect=None) -> None:
        from rendering.quick.widgets.host import OverlayWidgetGeometry

        self.screen_index = screen_index
        self.is_retired = False
        self.runtime = _panel(screen_index)
        self.presenter = _Presenter(media_rect)
        self.visualizer_owner = None
        self._bounds = OverlayWidgetGeometry(0.0, 0.0, 1920.0, 1080.0)

    def display_bounds(self):
        return self._bounds

    def attach_visualizer_owner(self, owner) -> None:
        if self.visualizer_owner is not None:
            raise RuntimeError("stub host already owns a visualizer")
        self.visualizer_owner = owner

    def detach_visualizer_owner(self, owner) -> bool:
        if self.visualizer_owner is None:
            return False
        if self.visualizer_owner is not owner:
            raise RuntimeError("wrong owner")
        self.visualizer_owner = None
        return True


class _Says:
    """A playback lease that says one thing, once: whether music plays when the Visualizer joins."""

    def __init__(self, playing: bool) -> None:
        self.playing, self.retired = playing, False

    def set_thread_manager(self, _manager) -> None:
        pass

    def attach_consumer(self, visualizer) -> None:
        self.visualizer = visualizer

    def start(self) -> bool:
        self.visualizer.set_playing(self.playing)
        return True

    def retire(self) -> None:
        self.visualizer, self.retired = None, True


class _Caller:
    """The "which unit" side: a routing record and nothing else."""

    def __init__(self, units) -> None:
        self.units = list(units)
        self.owner = None
        self.unit = None
        self.retired = False
        self.outcomes: list[tuple] = []
        self.input_calls: list = []
        self.widgets = {
            "family_activation": {"media": True, "visualizers": True},
            "media": {"enabled": True, "position": "Top Left", "monitor": "1"},
            "spotify_visualizer": {"enabled": True, "position": "Top Left",
                                   "monitor": "1"},
        }

    def services(self):
        from core.settings.default_contract import require_canonical_default
        from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostServices

        def _record(owner, unit) -> None:
            self.owner, self.unit = owner, unit

        return VisualizerHostServices(
            admitted_owner=lambda: self.owner,
            admitted_unit=lambda: self.unit,
            record_admission=_record,
            record_unit=lambda unit: setattr(self, "unit", unit),
            live_units=lambda: self.units,
            caller_retired=lambda: self.retired,
            widgets_config=lambda: self.widgets,
            shadow_values=lambda: require_canonical_default("widgets.shadows"),
            thread_manager=lambda: None,
            process_supervisor=lambda: None,
            display_power_on=lambda: True,
            set_construct_outcome=lambda *args: self.outcomes.append(args),
            committed_layout_profile_resolver=lambda _mode: None,
            edit_layout_profile_activator=lambda _mode: True,
            transition_failure=lambda _reason: None,
            presentation_kwargs=lambda _model, _mode: {},
            playback_lease=lambda: None,
            bind_now_playing=lambda _unit: None,
            release_now_playing=lambda: None,
            publish_view_orbit_admission=lambda: None,
            release_view_state=lambda: None,
            cycle_mode=lambda: self.input_calls.append("cycle_mode"),
            cycle_preset=lambda: self.input_calls.append("cycle_preset"),
            volume_step=lambda direction: self.input_calls.append(("volume", direction)) or True,
            refresh_context_menus=lambda: None,
            refresh_transfer_glyphs=lambda: None,
        )


def _today_unit():
    """Today's host: a real QuickDisplayUnit shell (never shown) with no Media card."""

    from tests.test_visualizer_custom_route_contract import _live_unit

    unit = _live_unit(0)
    unit.presenter.authored_geometry_for = lambda _widget_id: None
    return unit


@pytest.fixture
def constructed(monkeypatch):
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

    owners: list = []
    monkeypatch.setattr(owner_module, "QuickDisplayVisualizerOwner", _owner_class(owners))
    return owners


def test_one_owner_across_construct_transfer_retire_onto_a_stub_second_host(constructed) -> None:
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    display = _today_unit()
    second_host = _StubHost(7)
    caller = _Caller([display, second_host])
    binding = VisualizerHostBinding(caller.services())

    assert binding.construct(display) is True
    (owner,) = constructed
    assert (caller.owner, caller.unit) == (owner, display)
    assert display.visualizer_owner is owner

    # A second construction anywhere is rejected at the binding and builds nothing.
    assert binding.construct(second_host) is False
    assert caller.outcomes[-1] == ("rejected", "owner_already_admitted")
    assert len(constructed) == 1

    # The transactional transfer moves retirement authority to the second host.
    assert binding.transfer(second_host) is True
    assert caller.unit is second_host
    assert owner.host is second_host.runtime
    assert display.visualizer_owner is None
    assert second_host.visualizer_owner is owner
    assert len(constructed) == 1 and not owner.is_retired

    # Retire releases the second host: owner retired once, record and admissions cleared.
    second_host.runtime.double_click = ("double", owner)
    assert binding.retire() is True
    assert owner.is_retired and owner.retire_calls == 1
    assert second_host.visualizer_owner is None
    assert (caller.owner, caller.unit) == (None, None)
    assert second_host.runtime.double_click is None
    assert second_host.runtime.discarded == 1
    assert len(constructed) == 1

    # Only after retirement may the one owner be built again.
    assert binding.construct(second_host) is True
    assert len(constructed) == 2
    assert sum(not candidate.is_retired for candidate in constructed) == 1


def test_the_binding_hands_the_owner_the_activations_resolved_inputs(constructed) -> None:
    # Checkpoint audit 6, A6-L4: the owner's configure records the activation the binding resolved (settings model,
    # resolved activation, technical cache); ``activation=None`` keeps what the controller holds, so a binding that
    # dropped the keyword would leave the controller with no model and an empty technical cache, silently.
    from core.settings.models import VisualizerSettings
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    assert VisualizerHostBinding(caller.services()).construct(host) is True
    (owner,) = constructed
    activation = owner.configured.get("activation")
    assert activation is not None and set(activation) == {"settings_model", "resolved_activation", "technical_cache"}
    model = activation["settings_model"]
    assert isinstance(model, VisualizerSettings) and model.mode == owner.controller.mode_id
    assert activation["resolved_activation"] is not None and activation["resolved_activation"].mode == model.mode
    assert isinstance(activation["technical_cache"], dict) and activation["technical_cache"]
    assert owner.configured["playing"] is False


def _vulkan_with_ported_modes(monkeypatch, ported: set[str]) -> None:
    """The process on the Vulkan rehearsal path (the backend owner's answer) with exactly ``ported`` modes."""
    import dataclasses

    from core.settings import visualizer_mode_registry as modes
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    monkeypatch.setattr(modes, "_ALL_DESCRIPTORS", tuple(
        dataclasses.replace(d, renderer_backends=("opengl", "vulkan") if d.mode_id in ported else ("opengl",))
        for d in modes._ALL_DESCRIPTORS))


def test_no_visualizer_is_built_on_a_backend_where_no_enabled_mode_has_a_renderer(constructed, monkeypatch) -> None:
    # D10 point 2 (N2.7): never a surface without a renderer.
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    _vulkan_with_ported_modes(monkeypatch, set())
    host = _StubHost(3)
    caller = _Caller([host])
    assert VisualizerHostBinding(caller.services()).construct(host) is False
    assert caller.outcomes[-1] == ("rejected", "no_mode_on_this_backend")
    assert constructed == [] and host.visualizer_owner is None


def test_an_unported_mode_starts_the_next_enabled_ported_mode_on_that_backend(constructed, monkeypatch) -> None:
    from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes, resolve_effective_mode
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    section = caller.widgets["spotify_visualizer"]
    effective = resolve_effective_mode(section.get("mode"), section.get("mode_activation"))[0]
    ported = next(mode for mode in resolve_admissible_enabled_modes(section.get("mode_activation"))
                  if mode != effective)
    _vulkan_with_ported_modes(monkeypatch, {ported})
    assert VisualizerHostBinding(caller.services()).construct(host) is True
    (owner,) = constructed
    assert owner.controller.mode_id == ported
    assert owner.configured["activation"]["settings_model"].mode == ported


def test_the_binding_admits_card_input_and_clears_it_on_route_release(constructed) -> None:
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    binding = VisualizerHostBinding(caller.services())
    assert binding.construct(host) is True
    panel = host.runtime

    assert panel.double_click.handles_semantic_double_click_at(object()) is True
    assert panel.middle_click.handles_semantic_middle_click_at(object()) is True
    assert panel.volume_wheel(-1) is True
    assert caller.input_calls == ["cycle_mode", "cycle_preset", ("volume", -1)]

    assert binding.release_routes(host) is True
    assert (panel.double_click, panel.middle_click, panel.volume_wheel) == (None, None, None)
    assert (caller.owner, caller.unit) == (None, None)


def test_a_failed_transfer_leaves_the_owner_on_its_host(constructed) -> None:
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    display = _today_unit()
    second_host = _StubHost(7)
    caller = _Caller([display, second_host])
    services = caller.services()
    binding = VisualizerHostBinding(services)
    assert binding.construct(display) is True
    (owner,) = constructed

    def _attach_fails(_owner) -> None:
        raise RuntimeError("host refused")

    second_host.attach_visualizer_owner = _attach_fails
    with pytest.raises(RuntimeError, match="host refused"):
        binding.transfer(second_host)
    assert caller.unit is display
    assert display.visualizer_owner is owner
    assert owner.host is display.runtime
    assert len(constructed) == 1


def test_display_manager_routes_through_the_binding_with_one_owner(constructed) -> None:
    from tests.test_visualizer_custom_route_contract import _manager

    manager = _manager("Center")
    display = _today_unit()
    second_host = _StubHost(7)
    second_host.runtime.scene_controller = scene_controller_double()      # the manager's units are displays, with a scene
    manager.displays = [display, second_host]
    manager._retired = False
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    # A pause edge closes an open Edit first (``LayoutEdit.close_for``): a real owner with no session open.
    manager._quick_custom_layout_owner = QuickCustomLayoutOwner(
        settings_manager=None, participants_provider=lambda: (), visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None)
    manager.context_menus.refresh_all = lambda: None
    manager.hover_edit_glyphs.refresh_arrows = lambda: None
    manager.visualizer_view.can_orbit = lambda: False
    manager.visualizer_view.admit_input = lambda *_args, **_kwargs: None

    assert manager.visualizer_admission.admit([display]) is True
    assert manager.visualizer_admission.construct_on(second_host) is False
    (owner,) = constructed
    assert manager.visualizer_admission.move_to(second_host) is True
    assert manager.visualizer_admission.display is second_host
    assert manager.visualizer_admission.leave() is True
    assert owner.is_retired and owner.retire_calls == 1
    assert manager.visualizer_admission.visualizer is None and manager.visualizer_admission.display is None
    assert len(constructed) == 1


def test_an_owner_built_during_a_settings_session_starts_parked_and_the_close_reaches_it(constructed) -> None:
    """The park is recorded on the manager (like the displays' power), so an owner admitted later inherits it."""
    from tests.test_visualizer_custom_route_contract import _manager

    manager = _manager("Center")
    display = _today_unit()
    manager.displays = [display]
    manager._retired = False
    from rendering.quick.custom_layout_owner import QuickCustomLayoutOwner

    # A pause edge closes an open Edit first (``LayoutEdit.close_for``): a real owner with no session open.
    manager._quick_custom_layout_owner = QuickCustomLayoutOwner(
        settings_manager=None, participants_provider=lambda: (), visualizer_provider=lambda: (None, None),
        reload_request=lambda _kind: None)
    manager.context_menus.refresh_all = lambda: None
    manager.hover_edit_glyphs.refresh_arrows = lambda: None
    manager.visualizer_view.can_orbit = lambda: False
    manager.visualizer_view.admit_input = lambda *_args, **_kwargs: None

    assert manager.visualizer_admission.visualizer is None
    pause = bound_pause_owner(manager)
    assert pause.set_reason(PAUSE_SETTINGS_SESSION, True) is False  # no owner yet: nothing changes, the state is recorded
    assert manager.visualizer_admission.admit([display]) is True
    (owner,) = constructed
    assert owner.session_parked is True                            # born parked (manager record -> service -> binding)
    assert pause.set_reason(PAUSE_SETTINGS_SESSION, False) is True  # the close's unpause reaches the new owner
    assert owner.session_parked is False
    assert manager.pause.state.paused is False


# --- a construct that raises: every cleanup step runs, the ORIGINAL error is raised -------------------------------------

def _failing_construct(constructed, *, raise_at: str, cleanup_raises: tuple[str, ...] = ()):
    """Construct on a stub host with ``raise_at`` raising the original error and each ``cleanup_raises`` step raising
    its own. Returns (caught error, owner, host, caller, menu refreshes)."""
    from dataclasses import replace

    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    menus: list[int] = []

    def _raise(name):
        def _boom(*_a, **_k):
            raise RuntimeError(f"{name} failed")
        return _boom

    def _original(*_a, **_k):
        raise RuntimeError("ORIGINAL")

    def _menus():
        menus.append(1)
        if raise_at == "menus" and len(menus) == 1:
            raise RuntimeError("ORIGINAL")

    services = replace(
        caller.services(),
        bind_now_playing=_original if raise_at == "bind_now_playing" else (lambda _unit: None),
        release_now_playing=_raise("release_now_playing") if "release_routes" in cleanup_raises else (lambda: None),
        refresh_context_menus=_menus,
    )
    if "discard" in cleanup_raises:
        host.runtime.discard_unowned_visualizer_admission = _raise("discard")
    binding = VisualizerHostBinding(services)
    if "owner_retire" in cleanup_raises:
        import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module

        built = owner_module.QuickDisplayVisualizerOwner

        def _build(*args, **kwargs):
            owner = built(*args, **kwargs)
            real_retire = owner.retire

            def _retire():
                real_retire()                      # retired, then raises (a partial retirement that still completes)
                raise RuntimeError("owner_retire failed")

            owner.retire = _retire
            return owner

        owner_module.QuickDisplayVisualizerOwner = _build
        try:
            with pytest.raises(RuntimeError) as caught:
                binding.construct(host)
        finally:
            owner_module.QuickDisplayVisualizerOwner = built
    else:
        with pytest.raises(RuntimeError) as caught:
            binding.construct(host)
    (owner,) = constructed
    return caught.value, owner, host, caller, menus


@pytest.mark.parametrize("raise_at", ("menus", "bind_now_playing"))
def test_a_raising_cleanup_step_never_masks_the_original_error(constructed, raise_at) -> None:
    error, owner, host, caller, _menus = _failing_construct(
        constructed, raise_at=raise_at, cleanup_raises=("release_routes", "owner_retire", "discard"))
    assert str(error) == "ORIGINAL"
    assert owner.is_retired and host.visualizer_owner is None
    assert (caller.owner, caller.unit) == (None, None)
    assert caller.outcomes[-1] == ("exception", "owner_configuration_failed")


def test_a_raise_between_the_start_and_the_attach_drops_the_scene_admission_and_refreshes_the_menus(constructed):
    _error, owner, host, caller, menus = _failing_construct(constructed, raise_at="bind_now_playing")
    assert owner.is_started and owner.is_retired and host.visualizer_owner is None
    assert host.runtime.discarded == 1            # the render identity ``bind`` installed is dropped
    assert (caller.owner, caller.unit) == (None, None)
    assert menus == [1]                                            # refreshed for the released record


def test_a_raise_after_the_attach_refreshes_the_menus_again_for_the_released_record(constructed):
    _error, _owner, host, _caller, menus = _failing_construct(constructed, raise_at="menus")
    assert host.runtime.discarded == 1
    assert menus == [1, 1]


@pytest.mark.parametrize("point", ["configure", "bind_now_playing", "menus"])
@pytest.mark.parametrize("refusal", ["raises", "unconfirmed"])
def test_failed_construct_retains_unretired_owner_until_existing_retirement_can_retry(
        constructed, monkeypatch, point, refusal):
    from dataclasses import replace
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    original = owner_module.QuickDisplayVisualizerOwner
    retires = []
    menus = []

    def fail(*_a, **_k):
        raise RuntimeError("ORIGINAL")

    def menu():
        menus.append(True)
        if point == "menus" and len(menus) == 1:
            fail()

    def build(*args, **kwargs):
        owner = original(*args, **kwargs)
        retires.append(owner.retire)

        def refuse():
            if refusal == "raises":
                raise RuntimeError("retirement did not complete")
            return False

        owner.retire = refuse
        if point == "configure":
            owner.configure = fail
        return owner

    monkeypatch.setattr(owner_module, "QuickDisplayVisualizerOwner", build)
    services = replace(caller.services(), refresh_context_menus=menu,
                       bind_now_playing=fail if point == "bind_now_playing" else lambda _unit: None)
    binding = VisualizerHostBinding(services)
    with pytest.raises(RuntimeError, match="^ORIGINAL$"):
        binding.construct(host)
    (owner,) = constructed
    assert not owner.is_retired
    assert (caller.owner, caller.unit) == (owner, host)
    assert host.visualizer_owner is owner
    # No new retry mechanism: the normal retirement entry finishes once the fault is removed.
    owner.retire = retires[0]
    assert binding.retire() is True
    assert owner.is_retired and host.visualizer_owner is None
    assert (caller.owner, caller.unit) == (None, None)


def test_failed_construct_retains_record_when_detach_raises_so_retirement_can_retry(constructed, monkeypatch):
    from dataclasses import replace
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    menus = []

    def menu():
        menus.append(True)
        if len(menus) == 1:
            raise RuntimeError("ORIGINAL")

    binding = VisualizerHostBinding(replace(caller.services(), refresh_context_menus=menu))
    detach = host.detach_visualizer_owner

    def refuse_detach(_owner):
        raise RuntimeError("detach did not complete")

    monkeypatch.setattr(host, "detach_visualizer_owner", refuse_detach)
    with pytest.raises(RuntimeError, match="^ORIGINAL$"):
        binding.construct(host)
    (owner,) = constructed
    assert owner.is_retired and host.visualizer_owner is owner
    assert (caller.owner, caller.unit) == (owner, host)
    monkeypatch.setattr(host, "detach_visualizer_owner", detach)
    assert binding.retire() is True
    assert host.visualizer_owner is None and (caller.owner, caller.unit) == (None, None)


def test_a_failed_retirement_logs_text_never_the_exception_object(constructed, caplog) -> None:
    """A logged exception keeps its traceback, whose frames hold the owner while a handler keeps the record."""
    import logging

    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(3)
    caller = _Caller([host])
    binding = VisualizerHostBinding(caller.services())
    assert binding.construct(host) is True
    (owner,) = constructed

    def _raises():
        raise RuntimeError("synthetic retire failure")

    owner.retire = _raises
    with caplog.at_level(logging.WARNING):
        assert binding.retire() is False
    (record,) = [r for r in caplog.records if "retirement failed" in r.getMessage()]
    assert "RuntimeError: synthetic retire failure" in record.getMessage()
    assert record.exc_info is None
    assert not any(isinstance(arg, BaseException) for arg in (record.args or ()))


def test_display_manager_no_longer_builds_or_imports_the_owner() -> None:
    tree = ast.parse((ROOT / "engine" / "display_manager.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(alias.name for alias in node.names)
            if node.module and node.module.endswith("quick_display_visualizer_owner"):
                names.add(node.module)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    assert "QuickDisplayVisualizerOwner" not in names
    assert not any(name.endswith("quick_display_visualizer_owner") for name in names)


# --------------------------------------------------------------------------
# Media docking is one declared placement policy (docked_to: media | none).


class _PlacedOwner:
    host = None

    def __init__(self) -> None:
        self.place = _Place(self)

    @property
    def origin(self):
        return self.place.origins[-1] if self.place.origins else None


def _docking_binding(position: str = "Top Left"):
    from rendering.quick.widgets.host import OverlayWidgetGeometry
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    host = _StubHost(0, media_rect=OverlayWidgetGeometry(40.0, 40.0, 500.0, 220.0))
    caller = _Caller([host])
    caller.widgets["media"]["position"] = position
    caller.widgets["spotify_visualizer"]["position"] = position
    owner = _PlacedOwner()
    caller.owner, caller.unit = owner, host
    return VisualizerHostBinding(caller.services()), host, owner


def _move_media(host, x: float, y: float) -> None:
    from rendering.quick.widgets.host import OverlayWidgetGeometry

    moved = OverlayWidgetGeometry(x, y, 500.0, 220.0)
    host.presenter.media_rect = moved
    if host.presenter.observer is not None:
        host.presenter.observer("media", moved)


def _undock(monkeypatch) -> None:
    """Declare the Visualizer undocked (the policy is a removable descriptor value)."""

    from dataclasses import replace

    import rendering.visualizer_placement as placement
    from rendering.widget_descriptors import get_widget_runtime_descriptor

    undocked = replace(get_widget_runtime_descriptor("spotify_visualizer"), docked_to="none")
    monkeypatch.setattr(
        placement, "get_widget_runtime_descriptor",
        lambda widget_id: undocked if widget_id == "spotify_visualizer" else get_widget_runtime_descriptor(widget_id),
    )


def test_the_docking_policy_is_declared_on_the_layout_descriptor() -> None:
    from rendering.visualizer_placement import DOCKING_TARGETS, declared_visualizer_docked_to
    from rendering.widget_descriptors import get_widget_runtime_descriptors

    declared = {d.widget_id: d.docked_to for d in get_widget_runtime_descriptors()}
    assert declared["spotify_visualizer"] == "media" == declared_visualizer_docked_to()
    assert set(declared.values()) <= DOCKING_TARGETS
    assert {widget_id for widget_id, target in declared.items() if target != "none"} == {"spotify_visualizer"}


def test_moving_media_moves_a_docked_visualizer() -> None:
    binding, host, owner = _docking_binding()
    assert binding.install_authored_layout(host, owner, install_observer=True) is True
    assert host.presenter.observer is not None
    docked_at = owner.origin
    assert docked_at[1] > 40.0 + 220.0  # beside (below) Media
    assert [obstacle.key for obstacle in host.presenter.obstacles] == ["media", "spotify_visualizer"]

    _move_media(host, 900.0, 300.0)
    assert owner.origin != docked_at
    assert owner.origin[0] == 900.0  # follows Media


def test_moving_media_leaves_an_undocked_visualizer_in_place(monkeypatch) -> None:
    _undock(monkeypatch)
    binding, host, owner = _docking_binding()
    assert binding.install_authored_layout(host, owner, install_observer=True) is True
    assert host.presenter.observer is None  # nothing follows Media
    resting = owner.origin
    # Undocked: Media's plain authored slot (Top Left), not beside Media's card.
    plain = binding.resolve_placement(host, owner, authored_layout_enabled=False)
    assert resting == (plain.x, plain.y)
    # Still an ordinary card: it reserves its own box, with no fixed Media.
    assert [obstacle.key for obstacle in host.presenter.obstacles] == ["spotify_visualizer"]

    _move_media(host, 900.0, 300.0)
    assert binding.install_authored_layout(host, owner, install_observer=False) is True
    assert owner.origin == resting


def test_global_custom_resolves_undocked_and_never_follows_media() -> None:
    binding, host, owner = _docking_binding("Custom")
    placement = binding.resolve_placement(host, owner)
    assert (placement.authored, placement.docked_to) == (False, "none")
    assert (placement.x, placement.y) == (40.0, 280.0) and placement.media_rect is None    # put beside Media, tied to nothing
    assert binding.install_authored_layout(host, owner, install_observer=True) is False
    assert host.presenter.observer is None and owner.origin is None
    _move_media(host, 900.0, 300.0)
    assert binding.install_authored_layout(host, owner, install_observer=False) is False
    assert owner.origin is None


@pytest.mark.parametrize("docked", (True, False), ids=("docked", "undocked"))
def test_arrange_and_the_saver_place_the_visualizer_through_one_policy(monkeypatch, docked) -> None:
    from copy import deepcopy

    from core.settings.default_settings import DEFAULT_SETTINGS
    from rendering.quick.widgets.authored_layout_projection import project_authored_display_layout
    from rendering.quick.widgets.host import OverlayWidgetGeometry
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

    if not docked:
        _undock(monkeypatch)
    widgets = deepcopy(DEFAULT_SETTINGS["widgets"])  # TEST INPUT: Media and the Visualizer on one display
    widgets["family_activation"] = {family: family in {"media", "visualizers"}
                                    for family in widgets["family_activation"]}
    widgets["media"].update(enabled=True, position="Bottom Left", monitor="ALL")
    widgets["spotify_visualizer"].update(enabled=True)
    arranged = project_authored_display_layout(
        widgets, display_size=(1920, 1080), ordinary=[("media", (500.0, 220.0))], visualizer_size=(420.0, 280.0),
    )
    media = arranged["media"]

    host = _StubHost(0, media_rect=OverlayWidgetGeometry(media.x, media.y, media.width, media.height))
    caller = _Caller([host])
    caller.widgets = widgets
    owner = _PlacedOwner()
    caller.owner, caller.unit = owner, host
    assert VisualizerHostBinding(caller.services()).install_authored_layout(host, owner, install_observer=True)

    shown = arranged["spotify_visualizer"]
    assert owner.origin == (shown.x, shown.y)
    beside_media = shown.y + shown.height <= media.y  # Bottom Left Media: docked above it
    assert beside_media is docked
    assert (host.presenter.observer is not None) is docked
