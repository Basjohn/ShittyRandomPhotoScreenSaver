"""What stands over the Visualizer while it fills a display: the preset's name, Now Playing and System Stats.

They are drawn by its scene (``ExpandedVisualizerOverlays.qml``), which keeps what it is given until the view is expanded. Here is
what it is given: the stored options, the name of the preset that plays, and the models of the Media and System Stats
cards, which are never read a second time. The Media Controls and the seek bar go to the Media card's own. GUI thread
only."""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
import weakref

from engine.edit_state import takeover_coordinator
from engine.expanded_view import takes_a_press

if TYPE_CHECKING:
    from rendering.quick.display_unit import QuickDisplayUnit

_MEDIA_CONTROLS = ("previous", "play", "next")


class ExpandedOverlays:
    """One manager's overlays, on the display its Visualizer is on."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        #: The Media card Now Playing shows.
        self.media_model: Any | None = None
        # What the last ``publish`` was made from (``_stored_inputs``).
        self._published_from: Any = None

    def _scene(self) -> Any | None:
        unit = self._manager_ref().visualizer_admission.display
        return None if unit is None or unit.is_retired else unit.runtime.scene_controller

    # The stored options -----------------------------------------------------------------------------------------------
    def publish(self) -> None:
        """Everything they show, to the scene the Visualizer is in now. Where no view can draw them nobody asks."""
        scene = self._scene()
        if scene is None:
            return
        from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

        manager = self._manager_ref()
        self._published_from = self._stored_inputs()
        self.apply_display_style()
        # The one key they are resolved from, not the section: this runs at a preset click too.
        scene.set_visualizer_expanded_overlay_config(resolve_expanded_overlay_config(
            {"fullscreen_overlays": manager._visualizer_setting("fullscreen_overlays")}))
        scene.announce_visualizer_preset(self._preset_name(), reveal=False)
        scene.set_visualizer_overlay_media_model(self.media_model)
        self.show_stats()

    def publish_if_changed(self) -> None:
        """After a write to the Visualizer's settings: nothing where it changed only what one mode owns (a saved view, a
        look). The store keeps the object that holds the rest while nothing in it changes."""
        inputs = self._stored_inputs()
        if inputs is None or inputs is not self._published_from:
            self.publish()

    def _stored_inputs(self) -> Any | None:
        """The part of the stored section that every mode shares, with all they are made from (their options, the mode,
        its preset, the presets' names); None from a store that cannot say."""
        from core.settings.sliced_roots import SHARED_SLICE

        peek = getattr(self._manager_ref().settings_manager, "peek_store_key", None)
        slices = getattr(peek("widgets.spotify_visualizer") if callable(peek) else None, "slices", None)
        return slices.get(SHARED_SLICE) if isinstance(slices, Mapping) else None

    def apply_display_style(self) -> bool:
        """The stored way to fill the display (1D.2) to the Visualizer: an expanded one fades over to it, another takes
        it when it is expanded next. True when it changed."""
        from core.settings.fullscreen_overlays import resolve_display_style

        manager = self._manager_ref()
        owner = manager.visualizer_admission.visualizer
        if owner is None or owner.is_retired or manager._retired:
            return False
        return bool(owner.set_expanded_display_style(
            resolve_display_style(manager._visualizer_setting("fullscreen_overlays"))))

    # The preset's name ------------------------------------------------------------------------------------------------
    def announce_preset(self) -> None:
        """A new preset or mode plays: its name shows for a moment."""
        scene = self._scene()
        if scene is not None:
            scene.announce_visualizer_preset(self._preset_name(), reveal=True)

    def _preset_name(self) -> str:
        from widgets.spotify_visualizer.expanded_overlays import (
            active_preset_display_name_keys,
            resolve_active_preset_display_name,
        )

        stored = self._manager_ref()._visualizer_setting
        values = {key: stored(key) for key in active_preset_display_name_keys(stored("mode"))}
        return resolve_active_preset_display_name({key: value for key, value in values.items() if value is not None})

    # The cards' models ------------------------------------------------------------------------------------------------
    def bind_media(self, unit: QuickDisplayUnit) -> None:
        """The Media card that Now Playing on ``unit`` shows, if there is one. The System Stats card comes and goes at
        the same edges."""
        manager = self._manager_ref()
        drawn = takeover_coordinator(manager) is not None
        if drawn:
            self.show_stats()
        model = self._card_model("media", unit)
        if model is None:
            self.release_media()
            return
        self.media_model = model
        scene = self._scene()
        if drawn and scene is not None:
            scene.set_visualizer_overlay_media_model(model)

    def release_media(self) -> None:
        if self.media_model is None:
            return
        self.media_model = None
        scene = self._scene()
        if scene is not None:
            scene.set_visualizer_overlay_media_model(None)

    def show_stats(self) -> None:
        """The System Stats card's rows, with the widget and its "Show Over Fullscreen Visualizer" on."""
        from core.settings.fullscreen_overlays import system_stats_overlay_wanted

        manager, scene = self._manager_ref(), self._scene()
        if scene is None:
            return
        section = None if manager.settings_manager is None else manager.settings_manager.get("widgets.system_stats")
        if not isinstance(section, Mapping):
            section = manager._widgets_config_snapshot.get("system_stats")
        scene.set_visualizer_overlay_stats_model(
            self._card_model("system_stats", manager.visualizer_admission.display)
            if system_stats_overlay_wanted(section) else None)

    def _card_model(self, widget_id: str, nearest: QuickDisplayUnit) -> Any | None:
        """The model of a card that is shown: ``nearest``'s, else the first other display's."""
        for unit in (nearest, *(other for other in self._manager_ref().displays if other is not nearest)):
            card = unit.presenter.presentation_for_widget_id(widget_id)
            if card is not None:
                return card.model
        return None

    # Pressed ----------------------------------------------------------------------------------------------------------
    def press_media_control(self, unit: QuickDisplayUnit, control: str) -> bool:
        manager = self._manager_ref()
        return (control in _MEDIA_CONTROLS and unit is manager.visualizer_admission.display and takes_a_press(unit)
                and manager.media_routes.press(unit, control))

    def seek(self, unit: QuickDisplayUnit, fraction: float) -> bool:
        """To ``fraction`` of the song, by the first display that has the Media card (plan 1B.7g)."""
        manager = self._manager_ref()
        if unit is not manager.visualizer_admission.display or manager._retired or not takes_a_press(unit):
            return False
        return any(not each.is_retired and each.request_media_seek(float(fraction))
                   for each in (unit, *(other for other in manager.displays if other is not unit)))


__all__ = ["ExpandedOverlays"]
