"""What the Theme Studio's shell (``qml/AppearanceShell.qml``) talks to: the draft's header, the stage's view and frames.

The mode-neutral half (history, notices, window chrome) is ``ui.studio.editor_bridge.EditorBridge``.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from ui.studio.appearance.preview_views import BACKDROPS, VIEWS, preview_view
from ui.studio.editor_bridge import EditorBridge, attached


class AppearanceBridge(EditorBridge):
    # The base's ``headerChanged`` and ``workspaceChanged``, relayed for this class's own properties (``editor_bridge``).
    draftChanged = Signal()
    viewChanged = Signal()
    frameChanged = Signal()
    stageChanged = Signal()

    def __init__(self, controller) -> None:
        super().__init__(controller)
        self._pages = {view.view_id: view.pages[0].page_id for view in VIEWS}
        self._backdrop = BACKDROPS[0]
        self._frame: dict[str, Any] = {"source": ""}
        self._busy = ""
        self._stopped = ""
        self.headerChanged.connect(self.draftChanged)
        self.workspaceChanged.connect(self.viewChanged)

    def studio_title(self) -> str:
        return "Theme Studio"

    themeName = Property(str, lambda self: self._c.theme_name, notify=draftChanged)
    themeOrigin = Property(str, lambda self: self._c.origin, constant=True)

    def on_session_changed(self, _reason: str) -> None:
        self.headerChanged.emit()

    # the view ----------------------------------------------------------------------------------------------------------------
    def workspace_tabs(self) -> list[dict]:
        return [{"id": view.view_id, "title": view.title, "icon": view.icon, "help": view.help} for view in VIEWS]

    def _on_workspace(self) -> None:
        self._c.show_view()

    @property
    def page_id(self) -> str:
        return self._pages[self._workspace]

    @property
    def backdrop_id(self) -> str:
        return self._backdrop

    pages = Property("QVariantList", lambda self: [{"id": page.page_id, "title": page.title}
                                                   for page in preview_view(self._workspace).pages], notify=viewChanged)
    page = Property(str, lambda self: self.page_id, notify=viewChanged)
    backdrops = Property("QVariantList", lambda self: [{"id": name, "title": name.title()} for name in BACKDROPS],
                         constant=True)
    backdrop = Property(str, lambda self: self._backdrop, notify=viewChanged)

    @Slot(str)
    @attached
    def setPage(self, page_id: str) -> None:
        if page_id == self.page_id or page_id not in {page.page_id for page in preview_view(self._workspace).pages}:
            return
        self._pages[self._workspace] = page_id
        self._c.show_view()
        self.viewChanged.emit()

    @Slot(str)
    @attached
    def setBackdrop(self, backdrop: str) -> None:
        if backdrop == self._backdrop or backdrop not in BACKDROPS:
            return
        self._backdrop = backdrop
        self._c.show_view()
        self.viewChanged.emit()

    # the stage ---------------------------------------------------------------------------------------------------------------
    #: The newest frame: its image source, the view it is of (a new one fades in, the same one is replaced), the photograph
    #: behind it ("" when the frame has its own) and its size in device and in logical pixels.
    frame = Property("QVariantMap", lambda self: self._frame, notify=frameChanged)
    previewBusy = Property(str, lambda self: self._busy, notify=stageChanged)
    #: Why there is no live preview any more; "" while there is one.
    previewStopped = Property(str, lambda self: self._stopped, notify=stageChanged)

    def show_frame(self, frame: dict[str, Any]) -> None:
        self._frame = frame
        self.frameChanged.emit()

    def set_stage(self, *, busy: str = "", stopped: str = "") -> None:
        if (busy, stopped) != (self._busy, self._stopped):
            self._busy, self._stopped = busy, stopped
            self.stageChanged.emit()

    @Slot()
    @attached
    def restartPreview(self) -> None:
        self._c.restart_preview()


__all__ = ["AppearanceBridge"]
