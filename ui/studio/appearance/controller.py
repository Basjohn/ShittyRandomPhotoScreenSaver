"""The Theme Studio's session: the draft, its preview process and the bridge its shell talks to.

How the window opens, reveals, fails, closes and retires is ``ui.studio.editor_controller.EditorController``'s. This
class edits one ``AppearanceTheme`` (``draft``), keeps the stage's picture up to date (``preview_link``) and touches
neither the active theme nor any stored setting: the Settings window behind it keeps the look it has.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from core.logging.logger import get_logger
from ui.appearance_theme import AppearanceTheme, appearance_to_payload
from ui.studio.appearance.bridge import AppearanceBridge
from ui.studio.appearance.draft import NAME, DraftFields, DraftStore, draft_theme
from ui.studio.appearance.locator import Locator
from ui.studio.appearance.own_styles import OwnStyle
from ui.studio.appearance.preview_link import PreviewFrame, PreviewLink, end_all
from ui.studio.appearance.preview_views import preview_view
from ui.studio.editor_controller import EditorController
from ui.studio.session import StudioEditSession

logger = get_logger(__name__)


class StageImages(QQuickImageProvider):
    """Pictures the stage draws, for QML (``image://<provider>/<number>``): the newest, and the one it replaces."""

    def __init__(self, provider_id: str) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.provider_id = provider_id
        self._images: dict[str, QImage] = {}
        self._count = 0

    def publish(self, image: QImage) -> str:
        self._count += 1
        name = str(self._count)
        self._images = {**dict(list(self._images.items())[-1:]), name: image}
        return f"image://{self.provider_id}/{name}"

    def requestImage(self, name: str, size: QSize, _requested: QSize) -> QImage:  # noqa: N802 - Qt override
        image = self._images.get(name, QImage())
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


class AppearanceController(EditorController):
    """One theme's authoring session. ``make_link``: a new, unstarted ``PreviewLink``. ``origin``: what the theme is, in
    a few words, for the header. ``styles``: where this user's Style Overrides stand over a theme (``own_styles``)."""

    def __init__(self, theme: AppearanceTheme, presence, surface_factory, *, make_link: Callable[[], PreviewLink],
                 origin: str = "", styles: Mapping[str, tuple[OwnStyle, ...]] | None = None, theme_provider: Callable[[], Mapping[str, str]] | None = None, motion=None) -> None:
        super().__init__(presence, surface_factory, theme_provider=theme_provider, motion=motion)
        self._theme = theme
        self.origin = origin
        self.styles = styles or {}
        self._make_link = make_link
        self.link: PreviewLink | None = None
        self.images = StageImages("themestage")             # the preview's frames
        self.lights = StageImages("themelight")             # what shows a part on them (``locator``)
        self._stage: tuple[int, int, float] | None = None
        self._shown_key = ""
        self._sent: dict[str, Any] | None = None            # the draft's values as the preview was last given them

    def subject(self) -> str:
        return f"theme={self._theme.theme_id}"

    @property
    def theme_name(self) -> str:
        return str(self.session.get((NAME,)))

    def draft(self) -> AppearanceTheme:
        """The draft as it is now, the gesture in hand included."""
        return draft_theme(self.session.values, self._theme.theme_id)

    # the session -----------------------------------------------------------------------------------------------------------
    def _build_session(self) -> None:
        self.session = StudioEditSession(DraftFields(), DraftStore(self._theme))
        self.locator = Locator(self)
        self.bridge = AppearanceBridge(self)

    def _start_work(self) -> None:
        self._start_preview()

    def _surface_signals(self, surface) -> list[tuple[Any, Any]]:
        return [(surface.stageResized, self._on_stage_resized)]

    def _surface_built(self) -> None:
        self.surface.stageResized.connect(self._on_stage_resized)
        self._on_stage_resized(*self.surface.stage)

    def _on_session_changed(self, reason: str) -> None:
        super()._on_session_changed(reason)
        self._send_theme()

    def _send_theme(self) -> None:
        """Have the stage drawn with the draft, if it changed in the half of it the shown view is drawn with. The other
        half goes along then, or when its own view is opened."""
        if self.link is None:
            return
        values = self.session.values
        half = f"{preview_view(self.bridge.workspace_id).scope}."
        if self._sent is not None and all(self._sent[key] == value for key, value in values.items() if key.startswith(half)):
            return
        self._sent = dict(values)
        self.link.set_theme(self._payload)
        self.locator.on_changed()

    def _payload(self) -> dict[str, Any]:
        return appearance_to_payload(self.draft())

    # the preview ---------------------------------------------------------------------------------------------------------------
    def _start_preview(self) -> None:
        link = self._make_link()
        link.frame.connect(self._on_frame_arrived)
        link.found.connect(self.locator.on_found)
        link.refused.connect(self._on_refused)
        link.lost.connect(self._on_lost)
        self.link = link
        self._sent = None                                       # this process has seen no theme yet
        self.bridge.set_stage(busy="Preparing the preview…")
        self._send_theme()
        link.start()

    def restart_preview(self) -> None:
        if self.link is not None or self.state != "presented":
            return
        try:
            self._start_preview()
        except Exception as error:
            logger.exception("[THEME_STUDIO] the preview did not start again")
            self._on_lost(f"{type(error).__name__}: {error}")
            return
        self.show_view()

    def _on_stage_resized(self, width: int, height: int, dpr: float) -> None:
        self._stage = (int(width), int(height), float(dpr))
        self.show_view()

    @property
    def stage(self) -> tuple[int, int, float] | None:
        """The stage's device pixels and their ratio."""
        return self._stage

    @property
    def shown_key(self) -> str:
        """``view_key`` of the picture on the stage ("" before the first)."""
        return self._shown_key

    def view_key(self, view: str, page: str, state: str) -> str:
        return f"{view}/{page}/{state}/{self.bridge.backdrop_id}"

    def wanted_key(self) -> str:
        """``view_key`` of what the bridge says the stage shows."""
        return self.view_key(self.bridge.workspace_id, self.bridge.page_id, self.bridge.state_id)

    def show_view(self) -> None:
        """Ask for what the bridge says the stage shows, at the stage's size."""
        if self.link is None or self._stage is None or min(self._stage[:2]) < 1:
            return
        self._send_theme()
        width, height, dpr = self._stage
        bridge = self.bridge
        self.link.open_view(view=bridge.workspace_id, page=bridge.page_id, width=width, height=height, dpr=dpr,
                            backdrop=bridge.backdrop_id, state=bridge.state_id)
        self.locator.on_changed()
        if self.wanted_key() != self._shown_key:
            bridge.set_stage(busy="Preparing the preview…")

    def _on_frame_arrived(self, frame: PreviewFrame) -> None:
        if self.state not in ("opening", "presented"):
            return
        request = frame.request
        key = f"{request.view}/{request.page}/{request.state}/{request.backdrop}"           # as ``view_key``
        self.bridge.show_frame({
            "source": self.images.publish(frame.image), "key": key,
            "pixelWidth": request.width, "pixelHeight": request.height,
            "width": request.width / request.dpr, "height": request.height / request.dpr})
        self._shown_key = key
        if key == self.wanted_key():
            self.bridge.set_stage()
            self.locator.on_shown(key)
            self.content_drawn()

    def _on_refused(self, reason: str) -> None:
        logger.warning("[THEME_STUDIO] the preview could not draw: %s", reason)
        self.bridge.set_stage()
        self.bridge.notify("The preview could not draw this view. The theme you are editing is not affected.")
        self.content_drawn()                                    # nothing more to wait for: the window opens and says so

    def _on_lost(self, reason: str) -> None:
        """The preview process is gone. Before the window was ever on screen that is a failed opening; afterwards the
        draft stays open and the stage offers to start another."""
        logger.error("[THEME_STUDIO] the preview is gone: %s", reason)
        self._let_go_of_link()
        if not self.revealed:
            if self.state in ("opening", "presented"):
                self._fail(f"Its preview did not start ({reason}).")
            return
        self._shown_key = ""
        self.locator.set_picking(False)
        self.bridge.set_stage(stopped="The preview stopped. Your edits are safe.")

    def _let_go_of_link(self) -> PreviewLink | None:
        link, self.link = self.link, None
        if link is not None:
            self._disconnect(((link.frame, self._on_frame_arrived), (link.found, self.locator.on_found),
                              (link.refused, self._on_refused), (link.lost, self._on_lost)))
        return link

    # the end ---------------------------------------------------------------------------------------------------------------------
    def _stop_work(self) -> None:
        link = self._let_go_of_link()
        if link is not None:
            link.close()

    def close_for_quit(self, *_args) -> None:
        super().close_for_quit()
        end_all()


__all__ = ["AppearanceController", "StageImages"]
