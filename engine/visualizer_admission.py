"""Which display the one Visualizer is on: how it gets there, moves and leaves.

The record is here and nowhere else: ``visualizer`` and ``display`` are there together or not at all, and only what its
binding does changes them. ``display`` alone answers whether there is one. The choice, the refusals and what follows a
change are here too; how a Visualizer is built, bound, moved and ended is ``VisualizerHostBinding``'s, which reaches the
manager through this owner and never keeps it alive. GUI thread only."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Any, NamedTuple
import weakref

from core.logging.logger import get_logger
from core.settings.capability_activation import is_widget_family_effective
from engine.edit_state import edit_holds_visualizer, takeover_blocks_layout, takeover_coordinator, takeover_owner_retired
from engine.pause_owner import PAUSE_SETTINGS_SESSION

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
    from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding

logger = get_logger(__name__)


def visualizer_screen_index(widgets: object, screens: tuple[str, ...] | None = None) -> int:
    """The display the stored layout gives the Visualizer, counted from 0; -1 for ALL, the first that takes part. Outside
    Custom it goes where Media goes. ``screens``: the identities by the numbers the running displays carry (the
    monitors as they are now without it)."""
    from core.settings.monitor_routes import bound_monitor_identity, bound_monitor_index, current_screen_identities
    from rendering.quick.visualizer_admission import requested_visualizer_screen_index
    from rendering.widget_descriptors import (
        get_effective_monitor_settings_key_for_widget,
        get_effective_monitor_value_for_widget,
    )

    widgets = widgets if isinstance(widgets, Mapping) else {}
    monitor = get_effective_monitor_value_for_widget("spotify_visualizer", widgets)
    route_key = get_effective_monitor_settings_key_for_widget("spotify_visualizer", widgets)
    identity = bound_monitor_identity(widgets, route_key, monitor)
    if identity is not None:
        return bound_monitor_index(identity, screens or current_screen_identities())
    return requested_visualizer_screen_index(monitor)


class _Admitted(NamedTuple):
    visualizer: QuickDisplayVisualizerOwner
    display: QuickDisplayUnit


class VisualizerAdmission:
    """One manager's Visualizer: on one display or on none."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._admitted: _Admitted | None = None
        #: How the last try to place it ended, and why it did not get a display.
        self.result = "not_attempted"
        self.refusal: str | None = None
        self._told = False

    @property
    def visualizer(self) -> QuickDisplayVisualizerOwner | None:
        return None if self._admitted is None else self._admitted.visualizer

    @property
    def display(self) -> QuickDisplayUnit | None:
        """The one it is on; None: there is no Visualizer."""
        return None if self._admitted is None else self._admitted.display

    def _live(self) -> Any:
        manager = self._manager_ref()
        if manager is None:
            raise RuntimeError("visualizer host binding outlived its display manager")
        return manager

    def note(self, result: str, refusal: str | None = None) -> None:
        self.result, self.refusal = result, refusal

    # Getting a display ------------------------------------------------------------------------------------------------
    def admit(self, units: Sequence[QuickDisplayUnit], *, renewed: bool = False) -> bool:
        """Give it the display its route names, while that takes part. A display that is away gets it once a change of
        the monitors brings it back: nothing waits for it and no other display stands in. ``renewed``: a renewal's (the
        Settings exit, a layout load), where ``DisplaysRenewal.finish`` asks for the expanded view later and no monitor
        is bound (a start binds them before its snapshot)."""
        manager = self._live()
        if self._admitted is not None:
            raise RuntimeError("Quick visualizer owner already admitted")
        self.note("not_attempted")
        chosen = None
        try:
            chosen, refusal = self._choice(units)
            if chosen is None:
                self.note("rejected", refusal)
                return False
            placed = self.binding.construct(chosen) if renewed else self.construct_on(chosen)
            if placed:
                self.note("admitted")
            return placed
        except Exception as error:
            if self.result != "exception":
                self.note("exception", f"construct_raised_{type(error).__name__}")
            raise
        finally:
            self._tell(units, chosen)

    def _choice(self, units: Sequence[QuickDisplayUnit]) -> tuple[QuickDisplayUnit | None, str | None]:
        """The display it goes to, or why there is none."""
        from rendering.quick.visualizer_admission import unit_for_visualizer

        manager = self._live()
        widgets = manager._widgets_config_snapshot
        if not isinstance(widgets.get("spotify_visualizer", {}), Mapping):
            return None, "invalid_visualizer_section"
        if not is_widget_family_effective(widgets, "visualizers"):
            return None, "visualizer_capability_not_effective"
        requested = visualizer_screen_index(widgets, manager.monitor_watch.kept_identities)
        chosen = unit_for_visualizer(requested, [unit for unit in units if unit.is_visualizer_participant()])
        if chosen is not None:
            return chosen, None
        logger.warning("[SPOTIFY_VIS] Requested display %s unavailable; visualizer suppressed", requested)
        return None, "requested_display_not_participating" if requested >= 0 else "no_participating_quick_display"

    def construct_on(self, unit: QuickDisplayUnit) -> bool:
        """Build, bind and start it on ``unit``, and ask once for the view the user left it in, before the displays are
        revealed."""
        built = self.binding.construct(unit)
        if built:
            self._live().expanded_view.visualizer_ready()
        return built

    def _tell(self, units: Sequence[QuickDisplayUnit], chosen: QuickDisplayUnit | None) -> None:
        """One line in the log for each generation (Logging_Guide.md): what the route says and what came of it."""
        if self._told:
            return
        self._told = True
        from rendering.widget_descriptors import (
            get_effective_monitor_value_for_widget,
            is_custom_position_selected_for_widget,
        )

        manager = self._live()
        widgets = manager._widgets_config_snapshot
        section, media = (value if isinstance(value := widgets.get(name, {}), Mapping) else {}
                          for name in ("spotify_visualizer", "media"))
        logger.info(
            "[VIS_ROUTING] runtime_generation=%s spotify_enabled=%r spotify_position=%r spotify_monitor=%r "
            "media_enabled=%r media_position=%r media_monitor=%r custom=%s effective_monitor=%r requested_screen=%s "
            "participants=%s chosen_screen=%s construct_result=%s reject_reason=%s",
            manager._runtime_generation, section.get("enabled"), section.get("position"), section.get("monitor"),
            media.get("enabled"), media.get("position"), media.get("monitor"),
            bool(is_custom_position_selected_for_widget("spotify_visualizer", widgets)),
            get_effective_monitor_value_for_widget("spotify_visualizer", widgets),
            visualizer_screen_index(widgets, manager.monitor_watch.kept_identities),
            [{"screen": unit.screen_index, "participating": unit.is_visualizer_participant(),
              "binding_loss": None if unit.runtime.binding_loss is None else unit.runtime.binding_loss.as_dict()}
             for unit in units],
            None if chosen is None else chosen.screen_index, self.result, self.refusal)

    # Leaving and moving -----------------------------------------------------------------------------------------------
    def leave(self) -> bool:
        """End it. One that refuses stays on record, and the generation's own end asks it again."""
        manager = self._live()
        if manager._retired:
            return False
        left = self.binding.retire()
        return left is None or bool(left) and self._admitted is None

    def move_to(self, unit: QuickDisplayUnit) -> bool:
        manager = self._live()
        coordinator = takeover_coordinator(manager)
        # The expanded view's own move (a display glyph, plan 1B.12) is the one that passes while the layout waits: it
        # runs inside the view's transfer, which needs no word of it.
        own = coordinator is not None and coordinator.transfer_in_flight
        if takeover_blocks_layout(manager) and not own:
            raise RuntimeError("visualizer display transfer refused while the view is display-wide")
        moved = self.binding.transfer(unit)
        if moved and coordinator is not None:
            if not own:
                coordinator.display_transferred()
            manager.expanded_overlays.publish()
        return moved

    # What its binding asks and tells ----------------------------------------------------------------------------------
    @cached_property
    def binding(self) -> VisualizerHostBinding:
        from engine.visualizer_change import presentation_values
        from widgets.spotify_visualizer.visualizer_host_binding import VisualizerHostBinding, VisualizerHostServices

        live, manager_ref = self._live, self._manager_ref
        return VisualizerHostBinding(VisualizerHostServices(
            admitted_owner=lambda: self.visualizer,
            admitted_unit=lambda: self.display,
            record_admission=self._record,
            record_unit=self._record_unit,
            live_units=lambda: live().displays,
            caller_retired=lambda: (manager := manager_ref()) is None or bool(manager._retired),
            widgets_config=lambda: live()._widgets_config_snapshot,
            shadow_values=lambda: live()._shadow_values_snapshot,
            thread_manager=lambda: live()._thread_manager,
            process_supervisor=lambda: live()._process_supervisor,
            display_power_on=lambda: live().pause.power_on,
            paused=lambda: bool(live().pause.state.reasons - {PAUSE_SETTINGS_SESSION}),
            settings_session_paused=lambda: live().pause.under_settings,
            set_construct_outcome=self.note,
            committed_layout_profile_resolver=self.layout_profile,
            edit_layout_profile_activator=self._activate_edit_profile,
            transition_failure=lambda _reason: live()._request_custom_layout_runtime_reload("visualizer_activation_failed"),
            presentation_kwargs=lambda model, mode: presentation_values(live().settings_manager, model, mode),
            playback_lease=self._playback_lease,
            bind_now_playing=lambda unit: live().expanded_overlays.bind_media(unit),
            release_now_playing=lambda: live().expanded_overlays.release_media(),
            publish_view_orbit_admission=lambda: live().visualizer_view.publish_admission(),
            release_view_state=self._release_view,
            cycle_mode=lambda: self._input(lambda manager: manager.visualizer_change.cycle_mode()),
            cycle_preset=lambda: self._input(lambda manager: manager.visualizer_change.request_preset()),
            volume_step=lambda direction: bool(self._input(
                lambda manager: manager.media_routes.step_volume(direction))),
            refresh_context_menus=lambda: live().context_menus.refresh_all(),
            refresh_transfer_glyphs=lambda: live().hover_edit_glyphs.refresh_arrows(),
        ))

    def _input(self, call: Any) -> Any:
        """Clicks and the wheel arrive through a scene: a late one, with the manager gone, is nothing and never an error
        in Qt's event handler."""
        manager = self._manager_ref()
        return None if manager is None else call(manager)

    def _record(self, owner: Any, unit: Any) -> None:
        manager = self._live()
        self._admitted = None if owner is None else _Admitted(owner, unit)
        if owner is None:           # the one place an admission ends: retired, reloaded, Settings, monitors, a failed build
            manager.visualizer_next_steps.end()
            takeover_owner_retired(manager)
        else:                       # a run's first click is prepared too, once the first Visualizer is shown and settled
            manager.visualizer_next_steps.begin()
            owner.when_first_shown(manager.visualizer_next_steps.prepare)

    def _record_unit(self, unit: Any) -> None:
        manager = self._live()
        self._admitted = self._admitted._replace(display=unit)
        manager.visualizer_next_steps.display_changed()

    def _playback_lease(self) -> Any:
        from rendering.widget_runtime_services import build_playback_lease

        manager = self._live()          # without threads no card runs either
        return None if manager._thread_manager is None else build_playback_lease(manager._widgets_config_snapshot)

    def _release_view(self) -> None:
        view = self._live().visualizer_view
        view.save()
        view.forget()

    # Where it stands on its display -----------------------------------------------------------------------------------
    def _activate_edit_profile(self, target_mode: str) -> bool:
        """Edit takes up the place of the mode that is coming. Fullscreen Edit, and an Edit beside the expanded view (plan
        1B.1), do not hold the Visualizer: there is none to take up."""
        manager = self._live()
        layout = manager._quick_custom_layout_owner
        return (not layout.is_editing or not edit_holds_visualizer(manager)
                or layout.activate_edit_visualizer_profile(target_mode))

    def layout_profile(self, target_mode: str
                       ) -> tuple[tuple[float, float, float, float], tuple[float, float] | None, object] | None:
        """The rectangle on its display, the view's extent and the turned content that Custom keeps for ``target_mode``'s
        kind; the open Edit's own while it is being edited. None where nothing is stored."""
        from core.settings.visualizer_mode_registry import get_visualizer_layout_profile
        from rendering.custom_layout_session import normalize_viewport_extent
        from rendering.quick.custom_layout_hydration import (
            resolve_committed_visualizer_rect,
            resolve_visualizer_custom_entry,
        )
        from widgets.spotify_visualizer.presentation_orientation import (
            CONTENT_ROTATION_BY_MODE_PAYLOAD_KEY as BY_MODE,
            CONTENT_ROTATION_QUARTERS_PAYLOAD_KEY as QUARTERS,
        )

        manager = self._live()
        if self._admitted is None:
            raise RuntimeError("visualizer profile activation has no admitted display owner")
        owner, unit = self._admitted
        if owner.host is not unit.runtime:
            raise RuntimeError("visualizer profile display disagrees with the owner's host")
        screen = owner.ordinary_host.visualizer_screen
        bounds = screen.geometry()
        layout = manager._quick_custom_layout_owner
        if layout.is_editing and layout.session is not None:
            profile = get_visualizer_layout_profile(target_mode)
            for item in layout.session.items():
                if (item.model_identity == "spotify_visualizer" and item.source_key.geometry_variant == profile
                        and not item.profile_parked and not item.removed):
                    rect = item.current_global_rect.translated(-bounds.topLeft())
                    return _floats(rect), item.current_viewport_extent, item.current_size_payload.get(BY_MODE, {})
        # An older entry belongs to the kind of mode the run started with, until a Save writes it anew; another kind
        # without one starts from its own fitted place and never from a copy of that one.
        entry = resolve_visualizer_custom_entry(
            manager._widgets_config_snapshot, screen, target_mode,
            legacy_layout_profile=getattr(owner, "_legacy_layout_profile", None))
        if entry is None:
            return None
        payload = entry.size_payload
        return (_floats(resolve_committed_visualizer_rect(entry, bounds.size())),
                normalize_viewport_extent(payload.get("viewport_extent")), payload.get(BY_MODE, payload.get(QUARTERS, 0)))


def _floats(rect: Any) -> tuple[float, float, float, float]:
    return float(rect.x()), float(rect.y()), float(rect.width()), float(rect.height())


__all__ = ["VisualizerAdmission", "visualizer_screen_index"]
