"""The real Settings window drawn for the Theme Studio's stage (preview process only).

The window is the product's ``SettingsDialog`` over a profile of its own: its pages, its controls, its stylesheet. It is
shown to Qt and never to the screen (``WA_DontShowOnScreen``), and each frame is the window rendered at the stage's
scale, so its text and edges are drawn for the pixels they land on. It stands on the backdrop photograph as it would on
the desktop: blurred behind it where Windows blurs (``preview_material``), cut to Windows' own round corners. What opens
over it on some pages is drawn there too (``preview_guests``), and its controls can be shown in use (``preview_states``).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final
import warnings

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QBrush, QImage, QPainter, QTransform
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from core import platform_paths
from core.windows.dwm_corners import SYSTEM_CORNER_RADIUS, system_rounds_corners
from ui.settings_dialog import SettingsDialog
from ui.studio.appearance.preview_guests import GUESTS, Guest, dismiss
from ui.studio.appearance.preview_material import BLUR_SIGMA, behind_window
from ui.studio.appearance.preview_protocol import ViewRequest
from ui.studio.appearance.preview_scene import backdrop_image
from ui.studio.appearance.preview_states import REST, ControlStates
from ui.tabs.shared_styles import set_bucket_toggle_checked
from ui.widgets.control_shadow import render_window

#: Room kept around the window, as a share of the stage's smaller side.
_MARGIN = 0.03
#: Where the window says it is: Qt lights what lies under the pointer from its position alone, on screen or not.
_OUT_OF_REACH = (-30000, -30000)


@dataclass(frozen=True, slots=True)
class _Place:
    """Where a page is in Settings: a tab, what it is told to show of itself (its ``restore_view_state``), the bucket open
    on it, a control that has to be in sight, and what of the window is only there now and then."""

    tab: str
    view: Mapping[str, str] | None = None
    bucket: Callable[[Any], QWidget] | None = None
    sight: Callable[[Any], QWidget] | None = None
    passing: Callable[[Any], QWidget] | None = None


_PLACES: Final[Mapping[str, _Place]] = MappingProxyType({
    "themes": _Place("themes", {"section": "themes"}),
    "sources": _Place("sources", bucket=lambda tab: tab.feeds_toggle, sight=lambda tab: tab.ratio_frame),
    "widgets": _Place("widgets", {"subtab_id": "setup"}),
    "general": _Place("widgets", {"subtab_id": "defaults"}, lambda tab: tab._general_appearance_toggle,
                      lambda tab: list(tab._shadow_direction_buttons.values())[-1]),
    "visualizers": _Place("visualizers", {"page": "fullscreen"}),
    "quality": _Place("scene3d"),
    "accessibility": _Place("accessibility", {"section": "pause"}, lambda tab: tab._pause_buckets["indicator"]),
    "about": _Place("about", passing=lambda dialog: dialog.reset_notice_label),
    # What opens over Settings, over a page that leaves room for it.
    "popups": _Place("scene3d"),
    "menus": _Place("display", {"section": "quality"}),
    "colours": _Place("themes", {"section": "overrides"}),
})


class _PreviewDialog(SettingsDialog):
    """``SettingsDialog`` without what it does for a session: no pages or Studio modules warmed behind the shown one, and
    no first wallpapers fetched from the feeds it lists."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._wallpaper_seed.retire_for_close()

    def _start_background_tab_hydration(self) -> None:
        return None


class SettingsPreview:
    """One Settings window for the life of the preview process."""

    #: A page just opened is all there.
    COMES_IN_SLOWLY: Final = False

    def __init__(self, settings: Any, themes_directory: Any) -> None:
        from core.settings.window_motion import FADE_KEY, SLIDE_KEY

        settings.set_many({FADE_KEY: False, SLIDE_KEY: False})      # it opens where it is put, at once
        dialog = _PreviewDialog(settings, themes_directory=themes_directory)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        dialog.show()
        dialog.move(*_OUT_OF_REACH)
        if dialog.windowHandle() is not None:       # a window never on screen does not pass its place on by itself
            dialog.windowHandle().setPosition(*_OUT_OF_REACH)
        with warnings.catch_warnings():
            # Qt's own word for it, as while it is used: the desktop hears nothing. Qt would rather have ``activateWindow``,
            # which asks Windows for the foreground and would take the user's keyboard to a window nobody sees.
            warnings.simplefilter("ignore", DeprecationWarning)
            QApplication.setActiveWindow(dialog)
        if QApplication.focusWidget() is not None:
            QApplication.focusWidget().clearFocus()
        self._dialog = dialog
        self._parked: dict[int, QWidget] = {}
        self._shown = ("", "")                      # the page and the state on the stage
        self._states = ControlStates()
        self._guests: list[Guest] = []
        self._sees_blur = False                     # Windows blurs what this theme's window lets through
        self._photograph: tuple[Any, QImage] | None = None
        self._behind: tuple[Any, QImage] | None = None

    def apply_theme(self, theme: Any) -> bool:
        """Whether something of it comes in slowly: nothing does."""
        from ui.appearance_projection import project_appearance
        from ui.settings_theme_runtime import set_active_settings_theme
        from ui.widget_theme_active import set_active_widget_theme

        window, cards = project_appearance(theme)
        self._sees_blur = platform_paths.IS_WINDOWS and window.backdrop.mode != "off"
        page, state = self._shown
        if self._guests or state != REST:           # a guest keeps the colours it was made with, and a control that is
            self._undress()                         # restyled forgets that it is held down: both are done again before
            self._shown = (page, "")                # the next frame
        set_active_widget_theme(cards)              # what the swatches of the shared widget colours show
        set_active_settings_theme(window)
        self._latch_a_button()
        return False

    def _latch_a_button(self) -> None:
        """One button of the Themes page stands as after somebody's choice, for what a theme says of a latched one. It is
        only drawn so: a stored choice would overrule the theme's own borders on every card of this preview."""
        from core.settings.surface_borders import BORDERED

        button = getattr(self._dialog._tab_widgets.get("themes"), "widget_borders_btn", None)      # none before a visit
        if button is not None:
            button.show_choice(BORDERED, BORDERED)

    def show_page(self, request: ViewRequest) -> bool:
        """Whether another page, or the same in another state, was opened."""
        page, shown = (request.page, request.state), self._shown
        if page == shown:
            return False
        self._undress()
        if request.page != shown[0]:
            self._open(_PLACES[request.page])
        dialog = self._dialog
        if request.page in GUESTS:
            self._guests = GUESTS[request.page](dialog)
        self._states.dress(dialog, dialog.content_stack.currentWidget(), [guest.window for guest in self._guests],
                           request.state)
        self._shown = page
        return True

    def _undress(self) -> None:
        self._states.undress()
        guests, self._guests = self._guests, []
        dismiss(guests)

    def _open(self, place: _Place) -> None:
        dialog = self._dialog
        self._show_tab(dialog._tab_index_for_key(place.tab))
        tab = dialog._tab_widgets[place.tab]
        if place.view is not None:
            tab.restore_view_state(dict(place.view))
        self._latch_a_button()
        if place.bucket is not None:
            set_bucket_toggle_checked(place.bucket(tab), True)
        if place.passing is not None:
            place.passing(dialog).setVisible(True)
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        if place.sight is not None:
            control = place.sight(tab)
            for scroll in tab.findChildren(QScrollArea):
                if scroll.isAncestorOf(control):
                    scroll.ensureWidgetVisible(control, 0, 40)

    def _show_tab(self, index: int) -> None:
        dialog = self._dialog
        shown = dialog.content_stack.currentIndex()
        if index < 0:
            raise RuntimeError("Settings has no such page")
        if index == shown:
            return
        if index in self._parked:
            self._swap(index, self._parked.pop(index)).deleteLater()
        dialog._switch_tab(index, remember=False)
        self._parked[shown] = self._swap(shown, QWidget())

    def _swap(self, index: int, page: QWidget) -> QWidget:
        """Put ``page`` in the window at ``index``; what was there is out of it. A theme change restyles every widget in
        the window: with the pages not shown outside of it, a colour being dragged costs one page, not all opened ones."""
        stack = self._dialog.content_stack
        before = stack.widget(index)
        stack.insertWidget(index, page)
        stack.removeWidget(before)
        before.setParent(None)
        return before

    def unsettled(self) -> bool:
        return False                # a widget paints what it is; what still loads repaints within the settle window

    def frame(self, request: ViewRequest) -> QImage:
        """The stage's pixels with the window centred in it, at most as large as on this screen."""
        dialog = self._dialog
        width, height = request.width, request.height
        room = min(width, height) * _MARGIN
        scale = min(request.dpr, (width - 2 * room) / dialog.width(), (height - 2 * room) / dialog.height())
        window = self._drawn(dialog, scale)
        rect = QRect((width - window.width()) // 2, (height - window.height()) // 2, window.width(), window.height())
        stage = self._ground(request)
        body = self._behind_window(request, rect, scale)
        painter = QPainter(body)
        painter.drawImage(0, 0, window)
        painter.end()
        radius = SYSTEM_CORNER_RADIUS * scale if system_rounds_corners() else 0.0
        painter = QPainter(stage)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        picture = QBrush(body)
        picture.setTransform(QTransform.fromTranslate(rect.x(), rect.y()))
        painter.setBrush(picture)
        painter.drawRoundedRect(rect, radius, radius)
        for guest in self._guests:
            painter.drawImage(rect.topLeft() + guest.at * scale, self._drawn(guest.window, scale))
        painter.end()
        return stage

    @staticmethod
    def _drawn(window: QWidget, scale: float) -> QImage:
        picture = QImage(round(window.width() * scale), round(window.height() * scale),
                         QImage.Format.Format_RGBA8888_Premultiplied)
        picture.fill(0)
        picture.setDevicePixelRatio(scale)
        render_window(window, picture)
        picture.setDevicePixelRatio(1.0)
        return picture

    def _ground(self, request: ViewRequest) -> QImage:
        """The photograph filling the stage, one of its own to draw on."""
        key = (request.backdrop, request.width, request.height)
        if self._photograph is None or self._photograph[0] != key:
            picture = backdrop_image(*key).convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
            self._photograph = (key, picture)
        return self._photograph[1].copy()

    def _behind_window(self, request: ViewRequest, rect: QRect, scale: float) -> QImage:
        """What lies behind the window, as the desktop shows it there."""
        ground = self._ground(request)
        if not self._sees_blur:
            return ground.copy(rect)
        key = (self._photograph[0], rect.getRect(), scale)
        if self._behind is None or self._behind[0] != key:
            picture = behind_window(ground, rect, BLUR_SIGMA * scale)
            self._behind = (key, picture.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied))
        return self._behind[1].copy()

    def close(self) -> None:
        dialog, self._dialog = self._dialog, None
        self._undress()
        if dialog is not None:
            dialog.close()
        for page in self._parked.values():
            page.deleteLater()
        self._parked.clear()


__all__ = ["SettingsPreview"]
