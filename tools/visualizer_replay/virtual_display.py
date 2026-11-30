"""Explicit virtual display facts for an unshown production-owner diagnostic, never product settings."""
from __future__ import annotations

from dataclasses import dataclass, replace
import math


METHOD = "expanded_production_owner_v1"


def normalize(value: dict) -> dict:
    """Requested pixels/DPR/style, or their exact canonical provenance; refuse guessed physical sizing."""
    from core.settings.fullscreen_overlays import DISPLAY_STYLES

    requested = {"display_pixels", "dpr", "style"}
    canonical = requested | {"kind", "method", "display_logical", "visible_logical"}
    if not isinstance(value, dict) or set(value) not in (requested, canonical):
        raise ValueError("virtual display requires display_pixels, dpr and style (or canonical expanded provenance)")
    pixels = value["display_pixels"]
    if (not isinstance(pixels, (tuple, list)) or len(pixels) != 2
            or any(type(v) is not int or v < 1 for v in pixels)):
        raise ValueError("virtual display requires two positive integer display pixels")
    dpr = value["dpr"]
    if type(dpr) not in (int, float):
        raise ValueError("virtual display requires a finite positive dpr")
    try:
        dpr = float(dpr)
        if not math.isfinite(dpr) or dpr <= 0:
            raise ValueError("virtual display requires a finite positive dpr")
    except OverflowError as error:
        raise ValueError("virtual display requires a finite positive dpr") from error
    if value["style"] not in DISPLAY_STYLES:
        raise ValueError("unknown expanded display style")
    try:
        visible = [v / dpr for v in pixels]
    except OverflowError as error:
        raise ValueError("virtual display logical dimensions must be finite") from error
    if not all(math.isfinite(v) for v in visible):
        raise ValueError("virtual display logical dimensions must be finite")
    logical = [round(v) for v in visible]
    if any(v < 1 or round(v * dpr) != px for v, px in zip(logical, pixels)):
        raise ValueError("virtual display integer logical geometry cannot round-trip the requested physical pixels")
    result = {"kind": "expanded", "method": METHOD, "display_pixels": list(pixels), "dpr": float(dpr),
              "style": value["style"], "display_logical": logical, "visible_logical": visible}
    if set(value) == canonical and value != result:
        raise ValueError("expanded production-owner provenance is not canonical")
    return result


@dataclass(frozen=True)
class VirtualDisplay:
    """One diagnostic metrics source shared by identity, scene, host and recording route."""
    pixels: tuple[int, int]
    logical: tuple[int, int]
    visible: tuple[float, float]
    dpr: float
    style: str

    @classmethod
    def from_descriptor(cls, descriptor):
        value = normalize(descriptor)
        return cls(tuple(value["display_pixels"]), tuple(value["display_logical"]),
                   tuple(value["visible_logical"]), value["dpr"], value["style"])

    @property
    def metrics(self):
        return self.visible, self.pixels

    def install(self, runtime, stack):
        """Configure only this unshown runtime before scene attachment/host binding; stack owns the rect override."""
        from unittest import mock
        from PySide6.QtCore import QRectF

        identity = replace(runtime.display_identity, screen_key="diagnostic-virtual-display",
                           name="Diagnostic virtual display", manufacturer="", model="", serial_number="",
                           geometry=(0, 0, *self.logical), available_geometry=(0, 0, *self.logical),
                           device_pixel_ratio=self.dpr)
        runtime._on_display_identity_changed(identity)
        rect = QRectF(0.0, 0.0, *self.visible)
        # This is the canonical scene rectangle consumer, also used by visible_display_size(). The real hidden
        # window cannot publish a physical monitor rectangle; never infer one from the operator's QScreen.
        scene = runtime.scene_controller
        stack.enter_context(mock.patch.object(scene, "_published_scene_rect", return_value=rect))
        runtime.window.resize(*self.logical)
        scene._sync_root_geometry()
        self.check(runtime)

    def check(self, runtime):
        target = runtime.get_target_size()
        identity = runtime.display_identity
        if (tuple(identity.geometry) != (0, 0, *self.logical) or identity.device_pixel_ratio != self.dpr
                or (target.width(), target.height()) != self.pixels
                or runtime.scene_controller.visible_display_size() != self.visible):
            raise RuntimeError("virtual display facts changed during the diagnostic capture")
