"""Presentation-neutral ordinary-widget outer-geometry resolution (H).

The Quick production path resolves each ordinary widget's outer display-space
rectangle from its **content-driven size** (the retained QML item's resolved
implicit content size), a named **anchor** (the persisted ``position`` setting),
a **margin**, and a min-visible **clamp** against the display bounds. A G CUSTOM
committed rectangle, when present, overrides this anchored placement.

This module owns only the pure geometry math. It reproduces the stable committed
placement of the legacy ``widgets/base_overlay_widget.py::_update_position``
anchor+margin+clamp path, with two deliberate omissions that are QWidget-era
artifacts rather than committed geometry:

- the visible-content padding compensation (``_compute_visual_offset``) is
  unnecessary because the retained item's reported implicit size is already the
  visible content and the ``OverlayCard`` shell owns padding; and
- pixel-shift offset is applied downstream by the Quick shared pixel-shift
  transform (``QuickAuxiliaryController``), so it must not be baked into the
  committed rectangle here or it would double-apply.

It imports no QWidget/Quick/settings/provider code — only the host geometry
dataclass — so it stays a pure, deterministically testable seam.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QSize

from .host import OverlayWidgetGeometry
from rendering.custom_layout_contract import (
    CONTENT_SIZED_PAYLOAD_KEY,
    PLACEMENT_ANCHOR_PAYLOAD_KEY,
    CustomLayoutEntry,
    resolve_content_sized_rect,
)
from rendering.quick.custom_layout_size import is_uniform_transform_resize_mode


# Matches the legacy min-visible clamp: a widget may be dragged/anchored partly
# off-display but always keeps this many pixels reachable on screen.
MIN_VISIBLE_PX = 10.0


class OverlayAnchor(Enum):
    """The nine canonical overlay anchors, keyed by canonical setting token."""

    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    MIDDLE_LEFT = "middle_left"
    CENTER = "center"
    MIDDLE_RIGHT = "middle_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"

    @classmethod
    def from_setting(cls, value: object) -> "OverlayAnchor":
        """Parse one resolved anchor token without inventing a product default.

        Persisted input is repaired against the widget's canonical position at
        :func:`resolve_overlay_geometry_policy`; if the canonical schema itself
        is invalid this parser intentionally raises.
        """

        token = str(value or "").strip().lower().replace(" ", "_")
        return cls(token)


_LEFT_ANCHORS = frozenset(
    {OverlayAnchor.TOP_LEFT, OverlayAnchor.MIDDLE_LEFT, OverlayAnchor.BOTTOM_LEFT}
)
_RIGHT_ANCHORS = frozenset(
    {OverlayAnchor.TOP_RIGHT, OverlayAnchor.MIDDLE_RIGHT, OverlayAnchor.BOTTOM_RIGHT}
)
_TOP_ANCHORS = frozenset(
    {OverlayAnchor.TOP_LEFT, OverlayAnchor.TOP_CENTER, OverlayAnchor.TOP_RIGHT}
)
_BOTTOM_ANCHORS = frozenset(
    {
        OverlayAnchor.BOTTOM_LEFT,
        OverlayAnchor.BOTTOM_CENTER,
        OverlayAnchor.BOTTOM_RIGHT,
    }
)


def resolve_anchored_geometry(
    *,
    content_size: tuple[float, float],
    anchor: OverlayAnchor | str,
    margin: float,
    display_bounds: OverlayWidgetGeometry,
) -> OverlayWidgetGeometry:
    """Resolve the committed outer rectangle for a content-sized overlay widget.

    ``content_size`` is the retained item's resolved implicit content size.
    ``display_bounds`` is the display-space host rectangle (normally origin
    ``(0, 0)`` and the full display size). The returned rectangle keeps the
    content size and places it per the anchor/margin, clamped so at least
    :data:`MIN_VISIBLE_PX` stays on the display.
    """

    resolved_anchor = (
        anchor if isinstance(anchor, OverlayAnchor) else OverlayAnchor.from_setting(anchor)
    )
    width = float(content_size[0])
    height = float(content_size[1])
    if width <= 0.0 or height <= 0.0:
        raise ValueError(f"overlay content size must be positive: {content_size!r}")

    bounds_width = float(display_bounds.width)
    bounds_height = float(display_bounds.height)
    margin_px = float(margin)

    if resolved_anchor in _LEFT_ANCHORS:
        x = margin_px
    elif resolved_anchor in _RIGHT_ANCHORS:
        x = bounds_width - width - margin_px
    else:  # centered horizontally
        x = (bounds_width - width) / 2.0

    if resolved_anchor in _TOP_ANCHORS:
        y = margin_px
    elif resolved_anchor in _BOTTOM_ANCHORS:
        y = bounds_height - height - margin_px
    else:  # centered vertically
        y = (bounds_height - height) / 2.0

    # Min-visible clamp against the display bounds (legacy semantics).
    max_x = bounds_width - MIN_VISIBLE_PX
    max_y = bounds_height - MIN_VISIBLE_PX
    min_x = MIN_VISIBLE_PX - width
    min_y = MIN_VISIBLE_PX - height
    x = max(min_x, min(x, max_x))
    y = max(min_y, min(y, max_y))

    return OverlayWidgetGeometry(
        x=float(display_bounds.x) + x,
        y=float(display_bounds.y) + y,
        width=width,
        height=height,
    )


@dataclass(frozen=True)
class OverlayGeometryPolicy:
    """Resolved per-widget outer-geometry policy for one display generation.

    The policy carries the persisted anchor + margin and an optional G CUSTOM
    committed rectangle. ``resolve`` turns a live content size into the final
    outer rectangle: a committed CUSTOM rectangle wins outright (its size is the
    committed size, independent of live content), otherwise the content size is
    anchored per the persisted placement.
    """

    widget_id: str
    anchor: OverlayAnchor
    margin: float
    committed_rect: OverlayWidgetGeometry | None = None
    content_sized_entry: CustomLayoutEntry | None = None

    @property
    def has_committed_rect(self) -> bool:
        return self.committed_rect is not None or self.content_sized_entry is not None

    def resolve(
        self,
        content_size: tuple[float, float],
        display_bounds: OverlayWidgetGeometry,
    ) -> OverlayWidgetGeometry:
        if self.committed_rect is not None:
            return self.committed_rect
        if self.content_sized_entry is not None:
            entry = self.content_sized_entry
            try:
                scale = float(entry.size_payload.get("_custom_resize_scale", 1.0))
            except (TypeError, ValueError):
                scale = 1.0
            scale = max(1.0e-6, scale) if is_uniform_transform_resize_mode(entry.resize_mode) else 1.0
            local = resolve_content_sized_rect(
                entry.rect,
                entry.size_payload.get(PLACEMENT_ANCHOR_PAYLOAD_KEY),
                (float(content_size[0]) * scale, float(content_size[1]) * scale),
                QSize(int(round(display_bounds.width)), int(round(display_bounds.height))),
            )
            return OverlayWidgetGeometry(
                float(display_bounds.x) + local.x(),
                float(display_bounds.y) + local.y(),
                float(local.width()), float(local.height()),
            )
        return resolve_anchored_geometry(
            content_size=content_size,
            anchor=self.anchor,
            margin=self.margin,
            display_bounds=display_bounds,
        )


def _resolve_margin(
    values: Mapping[str, object],
    canonical: Mapping[str, object],
) -> float:
    if "margin" not in canonical:
        raise KeyError("canonical widget geometry is missing margin")
    try:
        canonical_margin = float(canonical["margin"])
    except (TypeError, ValueError) as exc:
        raise ValueError("canonical widget margin must be numeric") from exc

    raw = values.get("margin", canonical_margin)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return canonical_margin


def resolve_overlay_geometry_policy(
    widget_id: str,
    widgets_config: Mapping[str, object] | None,
    *,
    committed_rect: OverlayWidgetGeometry | None = None,
    committed_entry: CustomLayoutEntry | None = None,
) -> OverlayGeometryPolicy:
    """Resolve the anchor + margin geometry policy for one widget instance.

    Reads the persisted ``position`` (anchor) and ``margin`` for ``widget_id``.
    Missing/invalid persisted values repair only to that widget's canonical
    values; an incomplete canonical geometry section is a schema error.
    ``committed_rect`` is an already-resolved G CUSTOM committed
    rectangle (display-space) that, when provided, overrides anchored placement.
    """

    from core.settings.default_contract import require_canonical_default

    config: Mapping[str, object] = (
        widgets_config if isinstance(widgets_config, Mapping) else {}
    )
    values = config.get(widget_id, {})
    if not isinstance(values, Mapping):
        values = {}
    canonical = require_canonical_default(f"widgets.{widget_id}")
    if not isinstance(canonical, Mapping):
        raise TypeError(f"canonical widget geometry section must be a mapping: {widget_id}")
    if "position" not in canonical:
        raise KeyError(f"canonical widget geometry is missing position: {widget_id}")

    canonical_anchor = OverlayAnchor.from_setting(canonical["position"])
    try:
        anchor = OverlayAnchor.from_setting(values.get("position", canonical["position"]))
    except ValueError:
        anchor = canonical_anchor
    margin = _resolve_margin(values, canonical)
    content_sized_entry = (
        committed_entry
        if committed_entry is not None
        and committed_entry.size_payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True
        else None
    )
    return OverlayGeometryPolicy(
        widget_id=str(widget_id),
        anchor=anchor,
        margin=margin,
        committed_rect=committed_rect,
        content_sized_entry=content_sized_entry,
    )


class OverlayGeometryBinding:
    """Drive one retained item's outer geometry from live content size + policy.

    This is the Python half of the content-driven geometry contract (option A):
    the retained QML item reports its resolved implicit content size, and this
    binding turns that into the item's committed outer rectangle through the
    widget's :class:`OverlayGeometryPolicy` and the current display bounds. The
    display/runtime owner connects the QML implicit-size change signal to
    :meth:`update_content_size`; a topology change calls :meth:`set_display_bounds`
    to re-anchor.

    Identical effective geometry is a technical no-op: the geometry sink is only
    invoked when the resolved rectangle actually changes, so a content-size
    signal that does not move the committed rectangle never re-lays-out the item.
    A committed CUSTOM rectangle (carried by the policy) wins outright, so live
    content-size churn cannot disturb a user's CUSTOM placement.
    """

    def __init__(
        self,
        *,
        policy: OverlayGeometryPolicy,
        display_bounds: OverlayWidgetGeometry,
        geometry_sink,
        authored_geometry_sink=None,
    ) -> None:
        if not callable(geometry_sink):
            raise TypeError("overlay geometry sink must be callable")
        if authored_geometry_sink is not None and not callable(authored_geometry_sink):
            raise TypeError("authored geometry sink must be callable")
        self._policy = policy
        self._display_bounds = display_bounds
        self._geometry_sink = geometry_sink
        self._authored_geometry_sink = authored_geometry_sink
        self._last_content_size: tuple[float, float] | None = None
        self._current_geometry: OverlayWidgetGeometry | None = None
        self._preferred_size_signal = None
        self._preferred_size_callback = None
        self._retired = False

    @property
    def policy(self) -> OverlayGeometryPolicy:
        return self._policy

    @property
    def current_geometry(self) -> OverlayWidgetGeometry | None:
        return self._current_geometry

    def update_content_size(
        self, content_size: tuple[float, float]
    ) -> OverlayWidgetGeometry | None:
        """Resolve and apply geometry for a new content size; no-op if unchanged.

        Returns the newly applied geometry, or ``None`` when the resolved
        rectangle is identical to the current one (a technical no-op).
        """

        if self._retired:
            return None
        size = (float(content_size[0]), float(content_size[1]))
        # A non-positive size means the family has not declared a real preferred
        # size yet; keep any prior size rather than raising, and let a committed
        # CUSTOM rect (if any) still apply independently of content size.
        if size[0] > 0.0 and size[1] > 0.0:
            self._last_content_size = size
            self._publish_authored_geometry(size)
        return self._reapply()

    def set_display_bounds(
        self, display_bounds: OverlayWidgetGeometry
    ) -> OverlayWidgetGeometry | None:
        """Re-anchor against new display bounds (e.g. a topology change)."""

        if self._retired:
            return None
        self._display_bounds = display_bounds
        if self._last_content_size is not None:
            self._publish_authored_geometry(self._last_content_size)
        return self._reapply()

    def replace_policy(self, policy: OverlayGeometryPolicy) -> None:
        """Refresh stored placement on the existing size subscription, including CUSTOM -> authored."""
        if self._retired:
            raise RuntimeError("cannot refresh a retired geometry binding")
        self._policy = policy
        if self._last_content_size is not None:
            self._publish_authored_geometry(self._last_content_size)
        self._reapply()

    def set_committed_rect(
        self,
        committed_rect: OverlayWidgetGeometry | None,
        *,
        committed_entry: CustomLayoutEntry | None = None,
    ) -> OverlayWidgetGeometry | None:
        """Replace the Python-owned committed CUSTOM state and reapply once.

        Dynamic family variants (currently Clock analogue/digital CUSTOM shapes)
        must update the same geometry binding that owns preferred-size replay.
        Otherwise a later implicit-size signal can replay the stale prior variant
        over pixels that the family changed directly.  A just-persisted
        content-sized entry remains a live-content policy; an explicit resize
        deliberately replaces that policy with its measured rectangle.
        """

        if self._retired:
            return None
        content_sized_entry = (
            committed_entry
            if committed_entry is not None
            and committed_entry.size_payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True
            else None
        )
        effective_rect = None if content_sized_entry is not None else committed_rect
        if (
            effective_rect == self._policy.committed_rect
            and content_sized_entry == self._policy.content_sized_entry
        ):
            return None
        self._policy = OverlayGeometryPolicy(
            widget_id=self._policy.widget_id,
            anchor=self._policy.anchor,
            margin=self._policy.margin,
            committed_rect=effective_rect,
            content_sized_entry=content_sized_entry,
        )
        return self._reapply()

    def bind_preferred_size_signal(self, signal) -> None:
        """Own the one QML preferred-size connection for terminal disconnection."""

        if self._retired:
            raise RuntimeError("cannot bind preferred size after geometry retirement")
        if self._preferred_size_signal is not None:
            raise RuntimeError("preferred-size signal is already bound")
        callback = lambda width, height: self.update_content_size((width, height))
        signal.connect(callback)
        self._preferred_size_signal = signal
        self._preferred_size_callback = callback

    def retarget(
        self,
        display_bounds: OverlayWidgetGeometry,
        geometry_sink,
        *,
        authored_geometry_sink=None,
    ) -> None:
        """Keep the size subscription while moving its existing display owner."""
        if self._retired:
            raise RuntimeError("cannot retarget a retired geometry binding")
        if not callable(geometry_sink):
            raise TypeError("overlay geometry sink must be callable")
        if authored_geometry_sink is not None and not callable(authored_geometry_sink):
            raise TypeError("authored geometry sink must be callable")
        self._display_bounds = display_bounds
        self._geometry_sink = geometry_sink
        self._authored_geometry_sink = authored_geometry_sink
        if self._last_content_size is not None:
            self._publish_authored_geometry(self._last_content_size)

    def retire(self) -> bool:
        """Disconnect QML size publication before the retained item retires."""

        if self._retired:
            return False
        self._retired = True
        signal = self._preferred_size_signal
        callback = self._preferred_size_callback
        if signal is not None and callback is not None:
            try:
                signal.disconnect(callback)
            except (RuntimeError, TypeError):
                pass
        self._preferred_size_signal = None
        self._preferred_size_callback = None
        self._geometry_sink = None
        self._authored_geometry_sink = None
        return True

    def _publish_authored_geometry(
        self, content_size: tuple[float, float]
    ) -> OverlayWidgetGeometry | None:
        """Project authored geometry with any committed CUSTOM rect removed."""

        sink = self._authored_geometry_sink
        if sink is None:
            return None
        authored_policy = OverlayGeometryPolicy(
            widget_id=self._policy.widget_id,
            anchor=self._policy.anchor,
            margin=self._policy.margin,
            committed_rect=None,
            content_sized_entry=None,
        )
        geometry = authored_policy.resolve(content_size, self._display_bounds)
        sink(geometry)
        return geometry

    def _reapply(self) -> OverlayWidgetGeometry | None:
        # An explicit committed CUSTOM rectangle does not need a content size.
        # A content-sized committed entry does: its normalized anchor persists,
        # while the retained family's real preferred size supplies its extent.
        if self._policy.committed_rect is not None:
            geometry = self._policy.resolve((1.0, 1.0), self._display_bounds)
        elif self._policy.content_sized_entry is not None:
            if self._last_content_size is None:
                return None
            geometry = self._policy.resolve(
                self._last_content_size, self._display_bounds
            )
        elif self._last_content_size is not None:
            geometry = self._policy.resolve(
                self._last_content_size, self._display_bounds
            )
        else:
            return None
        if geometry == self._current_geometry:
            return None
        self._current_geometry = geometry
        geometry_sink = self._geometry_sink
        if geometry_sink is None:
            return None
        geometry_sink(geometry)
        return geometry


def connect_overlay_preferred_size(item, binding: OverlayGeometryBinding):
    """Wire a retained item's QML preferred-size report to a geometry binding.

    The retained ``OverlayWidget`` reports its declared preferred content size
    (size only) via the ``preferredContentSizeChanged`` signal; this connects
    that signal to :meth:`OverlayGeometryBinding.update_content_size` and applies
    the current declared size once. Python (the binding) owns anchor/clamp/outer
    geometry; QML never anchors itself. There is no width feedback, polling,
    timer or per-frame callback. Returns the initially applied geometry, if any.
    """

    signal = getattr(item, "preferredContentSizeChanged", None)
    if signal is not None and hasattr(signal, "connect"):
        binding.bind_preferred_size_signal(signal)
    try:
        width = float(item.property("preferredContentWidth") or 0.0)
        height = float(item.property("preferredContentHeight") or 0.0)
    except (TypeError, ValueError):
        width = height = 0.0
    return binding.update_content_size((width, height))


__all__ = [
    "MIN_VISIBLE_PX",
    "OverlayAnchor",
    "OverlayGeometryBinding",
    "OverlayGeometryPolicy",
    "connect_overlay_preferred_size",
    "resolve_anchored_geometry",
    "resolve_overlay_geometry_policy",
]
