"""The real display scene drawn for the Theme Studio's stage (preview process only).

One product display unit (``rendering.quick.display_unit``: its scene, its cards, their layout), whose window is never
shown: the scene's root item is handed to the native core's hidden host, which renders it at the stage's pixels. The
cards are the product's own with made-up content (``rendering.quick.widgets.sample_content``); a theme reaches them on
the routes a live theme change takes on a running display (``DisplayManager.apply_live_*``).
"""
from __future__ import annotations

from collections.abc import Mapping
import copy
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQuick import QQuickItem

from ui.studio.appearance.preview_over_cards import OverCards
from ui.studio.appearance.preview_protocol import ViewRequest

#: The logical display the cards are laid out on is never smaller than this, and has the stage's shape.
LEAST_WIDTH: Final = 1600
LEAST_HEIGHT: Final = 900

_FEED: Final = {"preferred_width": 500, "preferred_height": 410, "item_limit": 4, "show_images": True, "show_subtitle": False}
#: The cards under what covers a display.
_BEHIND: Final = {"clock": {"position": "Bottom Left"}, "media": {"position": "Bottom Right"}}

#: page -> the cards on it with what each changes from the shipped defaults (their places, and what a card needs to
#: have something to show).
_PAGES: Final[Mapping[str, Mapping[str, Mapping[str, Any]]]] = {
    "everyday": {
        "media": {"mute_button_enabled": True, "playback_progress_shadow_enabled": True}, "clock": {}, "gmail": {"limit": 4}, "reddit": {"subreddit": "wallpapers", "limit": 5},
        "weather": {"location": "Cape Town", "show_forecast": True, "show_details_row": True},
        "system_audio_osd": {"inactivity_ms": 12000},
    },
    "news": {f"feeds_news_{subject}": {"position": position, **_FEED} for subject, position in (
        ("world", "Top Left"), ("us", "Top Center"), ("politics", "Top Right"), ("gaming", "Bottom Left"),
        ("tech", "Bottom Center"), ("anime", "Bottom Right"))},
    "feeds": {
        **{f"feeds_custom_{number}": {"position": position, "name": name, "feed_url": f"https://example.com/{number}.xml",
                                      **_FEED, "preferred_width": 440}
           for number, name, position in ((1, "Gardening", "Top Left"), (2, "Woodwork", "Top Right"),
                                          (3, "Astronomy", "Bottom Left"), (4, "Recipes", "Bottom Right"))},
        "reddit2": {"subreddit": "hiking", "limit": 5, "position": "Bottom Center"},
        "clock": {"display_mode": "digital", "show_background": True, "position": "Top Center"},
    },
    "steam": {
        "friend_pulse": {"position": "Top Right"},
        "achievement_pulse": {"position": "Bottom Left", "progress_circle_material": True},
        "abandonment_issues": {"position": "Bottom Right"}, "steam_progress": {"position": "Top Left"},
        "system_stats": {"position": "Middle"},
    },
    "in_use": {"gmail": {"position": "Top Left", "limit": 4}, "friend_pulse": {"position": "Top Right"},
               "achievement_pulse": {"position": "Bottom Left"}},
    "menu": _BEHIND, "submenu": _BEHIND, "paused": _BEHIND,
}


class _Threads:
    """Stands for the engine's thread manager at a card's activation. Its content stands still, so nothing recurs."""

    @staticmethod
    def schedule_recurring(*_args: Any, **_kwargs: Any) -> QTimer:
        return QTimer()                             # never started; its holder stops it as it would a running one


def page_widgets(stored: Mapping[str, Any], page: str) -> dict[str, Any]:
    """The widgets section with exactly ``page``'s cards on."""
    cards = _PAGES[page]
    widgets = copy.deepcopy(dict(stored))
    for section in widgets.values():
        if isinstance(section, dict) and "enabled" in section:
            section["enabled"] = False
    activation = widgets.setdefault("family_activation", {})
    for family in activation:
        activation[family] = family != "visualizers"
    for steam in ("steam",):
        widgets.setdefault(steam, {})["enabled"] = True
    for widget_id, changes in cards.items():
        widgets.setdefault(widget_id, {}).update({"enabled": True, "monitor": "ALL", **changes})
    return widgets


class DisplayPreview:
    """One display unit and the hidden host it is drawn in, for the life of the preview process."""

    #: Its cards fade in and their pictures load: a page just opened is not what it will be.
    COMES_IN_SLOWLY: Final = True

    def __init__(self, settings: Any, art_dir: Path) -> None:
        from rendering.quick.ctrl_coordinator import SharedCtrlCoordinator
        from rendering.quick.display_unit import create_quick_display_unit
        from rendering.quick.scene_controller import QuickSceneFactory
        from rendering.quick.state import QuickWindowPolicy
        from rendering.quick.visualizer.native_capture import claim_hidden_host, hidden_window, product_capture_extent
        from rendering.quick.widgets.family_binder import default_ordinary_family_adapters
        from rendering.quick.widgets.sample_content import SampleRuntimeManager, sample_now

        self._settings = settings
        self._factory = QuickSceneFactory()
        self._services = SampleRuntimeManager(art_dir)
        self._unit = create_quick_display_unit(
            screen=QGuiApplication.primaryScreen(), screen_index=0, runtime_generation=1, scene_factory=self._factory,
            window_policy=QuickWindowPolicy(), ctrl_coordinator=SharedCtrlCoordinator(),
            adapters=default_ordinary_family_adapters(clock_now=sample_now), widget_runtime_manager=self._services)
        self._extent = product_capture_extent()
        self._host = claim_hidden_host(self, *self._extent)
        # The host sizes its content to all of itself; the scene is sized to the stage inside it.
        self._holder = QQuickItem()
        self._root = self._unit.runtime.scene_controller.scene_root
        self._root.setParentItem(self._holder)
        self._over = OverCards(self._unit.runtime, hidden_window(self._host), settings)
        self._host.set_content(self._holder)
        self._page = ""
        self._theme: Any = None
        self._ratio = 1.0
        self._logical = (0.0, 0.0)
        self._backdrop: tuple[str, int, int] | None = None

    # theme ----------------------------------------------------------------------------------------------------------------
    def apply_theme(self, theme: Any) -> bool:
        """Whether something of it comes in slowly: the corner's glyphs move to another opacity."""
        from rendering.quick.overlay_controls import GLYPH_OPACITY_ROLE
        from ui.appearance_projection import project_widget_scope

        before, self._theme = self._theme, project_widget_scope(theme.widgets, theme_id=theme.theme_id, name=theme.name)
        self._wear_theme()
        self._unit.runtime.scene_controller.apply_widget_theme_typography()
        if not self._page:
            return False                            # the bind draws it
        self._apply_look()
        self._unit.presenter.apply_live_appearance(self._widgets, self._shadows, theme_changed=True)
        return before.value(GLYPH_OPACITY_ROLE) != self._theme.value(GLYPH_OPACITY_ROLE)

    def _wear_theme(self) -> None:
        """The process's widget theme is this surface's own: Settings, built beside it, puts its profile's on."""
        from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

        if get_active_widget_theme() is not self._theme:
            set_active_widget_theme(self._theme)

    def _apply_look(self) -> None:
        from rendering.quick import display_look
        from rendering.quick.state import QuickWindowPolicy

        runtime = self._unit.runtime
        scene = runtime.scene_controller
        display_look.apply_card_chrome(scene, self._widgets, self._shadows)
        display_look.apply_paused_look(scene, self._settings)
        display_look.apply_overlay_controls(scene, QuickWindowPolicy().role)
        display_look.apply_halo_and_glow(runtime, self._settings)

    # page and stage ---------------------------------------------------------------------------------------------------------
    def show_page(self, request: ViewRequest) -> bool:
        """Whether another page was opened."""
        self._fit(request)
        if request.page == self._page:
            return False
        self._wear_theme()
        self._open_page(request.page)
        return True

    def _fit(self, request: ViewRequest) -> None:
        """The logical display takes the stage's shape and the ratio that puts it on the stage's pixels."""
        from rendering.quick.widgets.host import OverlayWidgetGeometry

        if request.width > self._extent[0] or request.height > self._extent[1]:
            raise RuntimeError(f"the stage ({request.width}x{request.height}) is larger than any screen {self._extent}")
        ratio = min(request.width / LEAST_WIDTH, request.height / LEAST_HEIGHT)
        logical = (request.width / ratio, request.height / ratio)
        another = ratio != self._ratio
        if another:
            # A real display keeps its ratio for life, so what reads it (stroke widths, drawn signs) reads it once: the
            # scene comes into the window anew.
            self._host.set_content(None)
            self._host.set_device_pixel_ratio(ratio)
            self._host.set_content(self._holder)
            self._ratio = ratio
        if logical != self._logical:
            self._logical = logical
            self._root.setWidth(logical[0])
            self._root.setHeight(logical[1])
            if self._page:
                self._unit.presenter.set_display_bounds(OverlayWidgetGeometry(0.0, 0.0, *logical))
        if another and self._page:
            self._over.open(self._page)                     # an open menu too: its icons were drawn for the ratio before
        backdrop = (request.backdrop, request.width, request.height)
        if backdrop != self._backdrop:
            self._backdrop = backdrop
            self._show_backdrop(*backdrop)

    def _show_backdrop(self, backdrop: str, width: int, height: int) -> None:
        from rendering.quick.display_image_route import presentation_image_from_processed_qimage
        from ui.studio.appearance.preview_scene import backdrop_image

        self._unit.runtime.set_presentation_image(presentation_image_from_processed_qimage(
            backdrop_image(backdrop, width, height), image_path=f"theme-studio:{backdrop}"))

    def _open_page(self, page: str) -> None:
        from core.settings.models import ShadowSettings
        from rendering.quick.widgets.host import OverlayWidgetGeometry

        self._widgets = page_widgets(self._settings.get_widgets_map(), page)
        self._shadows = asdict(ShadowSettings.from_settings(self._settings))
        presenter = self._unit.presenter
        if not self._page:
            presenter.bind_families(widgets_config=self._widgets, shadow_values=self._shadows, thread_manager=_Threads(),
                                    display_bounds=OverlayWidgetGeometry(0.0, 0.0, *self._logical))
        else:
            for widget_id in presenter.bound_widget_ids:
                presenter.retire_live_family_widget(widget_id)
            presenter.admit_live_family_widgets(presenter.admitted_widget_ids(self._widgets), self._widgets, self._shadows)
        self._page = page
        self._apply_look()
        self._services.publish()
        volume = presenter.presentation_for_widget_id("system_audio_osd")
        if volume is not None:
            volume.item.setProperty("customLayoutInputBlocked", True)       # shown as in Edit Layout: all the time
        self._over.open(page)

    # frames -----------------------------------------------------------------------------------------------------------------
    def unsettled(self) -> bool:
        from rendering.quick.widgets.sample_content import unsettled_images

        return bool(unsettled_images(self._root))

    def frame(self, request: ViewRequest) -> QImage:
        self._over.hold()
        frame = self._host.read()
        whole = QImage(frame.rgba, frame.width, frame.height, frame.width * 4, QImage.Format.Format_RGBA8888_Premultiplied)
        if frame.y_up_in_framebuffer:
            return whole.copy(0, frame.height - request.height, request.width, request.height).mirrored(False, True)
        return whole.copy(0, 0, request.width, request.height)

    def close(self) -> None:
        from rendering.quick.visualizer.native_capture import release_hidden_host

        unit, self._unit = self._unit, None
        if unit is None:
            return
        self._root.setParentItem(None)
        self._host.set_content(None)
        release_hidden_host(self)
        unit.retire()


__all__ = ["DisplayPreview", "page_widgets"]
