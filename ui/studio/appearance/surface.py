"""The Theme Studio's window: the shared Studio window (``ui.studio.surface``) around ``qml/AppearanceShell.qml``.

Its stage is a picture, so the window needs no native core. The host tells the controller how many device pixels the
stage has and puts the stage's picture on whole ones: a frame is then shown pixel for pixel, never scaled.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QPointF, Signal
from PySide6.QtQuick import QQuickItem, QQuickWindow

from ui.studio.surface import (
    EditorShellHost, EditorWindowSurface, HiddenEditorSurface, _window_ratio, whole_pixel_frame,
)


class AppearanceShellHost(EditorShellHost):
    """The shell and its stage. ``resized(width, height, dpr)``: the stage's device pixels changed."""

    qml = "AppearanceShell.qml"

    def __init__(self, window: QQuickWindow, bridge: QObject, *, images, resized) -> None:
        self._images = images
        super().__init__(window, bridge)
        slot = self.root.findChild(QQuickItem, "previewSlot")
        if slot is None:
            raise RuntimeError(f"{self.qml} has no previewSlot")
        shown: list[tuple] = [()]

        def fit_stage(*_args) -> None:
            import shiboken6
            if not shiboken6.isValid(slot) or slot.width() <= 0.0 or slot.height() <= 0.0:
                return
            ratio = _window_ratio(window)
            origin = slot.mapToScene(QPointF(0.0, 0.0))
            x, y, width, height = whole_pixel_frame((origin.x(), origin.y()), (slot.width(), slot.height()), None, ratio)
            pixels = (round(width * ratio[0]), round(height * ratio[1]))
            for name, value in (("frameX", x), ("frameY", y), ("frameWidth", width), ("frameHeight", height),
                                ("pixelWidth", pixels[0]), ("pixelHeight", pixels[1])):
                slot.setProperty(name, value)
            stage = (*pixels, float(window.effectiveDevicePixelRatio() or 1.0))
            if stage != shown[0]:
                shown[0] = stage
                resized(*stage)

        self._follow_pixels(slot, fit_stage)
        self.slot = slot

    def _engine_made(self, engine) -> None:
        for images in self._images:
            engine.addImageProvider(images.provider_id, images)


class AppearanceWindowSurface(EditorWindowSurface):
    """The visible window (production)."""

    stageResized = Signal(int, int, float)
    #: Device pixels and their ratio, as last emitted.
    stage = (0, 0, 1.0)

    def _title(self, controller) -> str:
        return "Theme Studio"

    def _without_core(self) -> str:
        return "the Theme Studio's window is drawn by Qt alone; its preview needs the native core and says so"

    def _build_host(self, controller, core) -> AppearanceShellHost:
        return AppearanceShellHost.build(self.window, controller.bridge, images=(controller.images, controller.lights),
                                         resized=self._on_stage)

    def _on_stage(self, width: int, height: int, dpr: float) -> None:
        self.stage = (width, height, dpr)
        self.stageResized.emit(width, height, dpr)


class HiddenAppearanceSurface(HiddenEditorSurface):
    """The same shell in the native core's hidden host: tests and pictures."""

    stageResized = Signal(int, int, float)
    stage = (0, 0, 1.0)

    def _build_host(self, controller, core) -> AppearanceShellHost:
        return AppearanceShellHost.build(self.window, controller.bridge, images=(controller.images, controller.lights),
                                         resized=self._on_stage)

    def _on_stage(self, width: int, height: int, dpr: float) -> None:
        self.stage = (width, height, dpr)
        self.stageResized.emit(width, height, dpr)


__all__ = ["AppearanceShellHost", "AppearanceWindowSurface", "HiddenAppearanceSurface"]
