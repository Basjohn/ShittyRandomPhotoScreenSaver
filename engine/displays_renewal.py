"""The gentle rebuild of a kept display generation, as the Settings exit and a layout load need it (operator, 6 Dec:
"reinits everything but the compositor with a gentle fade in"): every card and the Visualizer go and come anew from the
store. The windows, the picture and its transition, the image sources and the data services stay.

When it runs and what is around it is ``engine.presentation_renewal``'s, its fades ``engine.renewal_fades``'. Whoever asks
has made sure that the generation is still theirs, and takes the full rebuild when anything here raises: that replaces
whatever was renewed already. GUI thread only."""
from __future__ import annotations

from typing import Any
import weakref

from core.logging.logger import get_logger
from engine.renewal_fades import RenewalFade
from rendering.quick.custom_layout_hydration import apply_quick_committed_payloads

logger = get_logger(__name__)


class DisplaysRenewal:
    """One manager's."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)

    def renew(self, fade: RenewalFade) -> bool:
        """From the snapshots the manager holds now, behind closed gates: an expanded view that ends with the old
        Visualizer never shows the cards it covered. The Visualizer goes first and comes last, so it never shows a Media
        card that is gone. Whether there is a Visualizer again, for ``finish``."""
        manager = self._manager_ref()
        units = list(manager._live_quick_units())
        manager.renewal_fades.close_gates(fade)
        if manager.visualizer_admission.display is not None and not manager.visualizer_admission.leave():
            raise RuntimeError("the Visualizer owner refused its retirement")
        self._renew_cards(units)
        admitted = manager.visualizer_admission.admit(units, renewed=True)
        logger.info("[RENEWAL] Presentation renewed displays=%d visualizer=%s", len(units),
                    manager.visualizer_admission.refusal or manager.visualizer_admission.result)
        return admitted

    def _renew_cards(self, units: list[Any]) -> None:
        """All the old ones go before the first new one comes: a card on several displays shares one runtime, which ends
        with its last lease. A new card that joined it there would run on with its first settings."""
        manager = self._manager_ref()
        snapshot, shadows = manager._widgets_config_snapshot, manager._shadow_values_snapshot
        coming = []
        for unit in units:
            bound = list(unit.presenter.bound_widget_ids)
            coming.append((unit, bound, list(unit.presenter.admitted_widget_ids(snapshot))))    # raises before any goes
            for widget_id in bound:
                if not unit.presenter.retire_live_family_widget(widget_id):
                    raise RuntimeError(f"{widget_id} was not retired on screen {unit.screen_index}")
        for unit, bound, admitted in coming:
            if admitted:
                unit.presenter.admit_live_family_widgets(admitted, snapshot, shadows)
                apply_quick_committed_payloads(unit, snapshot, widget_ids=admitted)
            logger.info("[RENEWAL] Presentation renewal screen=%s retired=%s admitted=%s", unit.screen_index, bound,
                        admitted)
        if any(bound or admitted for _unit, bound, admitted in coming):
            manager.context_menus.refresh_all()

    def place(self) -> None:
        """What was renewed to its stored places: nothing comes, goes or changes its display here."""
        manager = self._manager_ref()
        snapshot = manager._widgets_config_snapshot
        manager.layout_edit.rest_authored_layout()
        for unit in manager._live_quick_units():
            apply_quick_committed_payloads(unit, snapshot, reset_missing=unit.presenter.custom_widget_ids)
            unit.presenter.refresh_live_geometry(snapshot)
        if (visualizer := manager.visualizer_admission.visualizer) is not None:
            visualizer.refresh_stored_layout()
        manager.layout_edit.resume_authored_layout()

    def finish(self, has_visualizer: bool) -> None:
        """Once the Visualizer runs: a view the user left expanded covers its display again, still behind the gates (asked
        for earlier it would wait on a clock that stands), and then they open."""
        manager = self._manager_ref()
        if has_visualizer:
            manager.expanded_view.visualizer_ready()
        manager.renewal_fades.start_reveal()


__all__ = ["DisplaysRenewal"]
