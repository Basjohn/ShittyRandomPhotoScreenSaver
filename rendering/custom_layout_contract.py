"""Contracts and geometry helpers for CUSTOM widget layout editing.

The storage format is intentionally display-local and normalized so saved
layouts remain adaptable across resolution and DPR changes while still
reapplying to the same physical display identity when possible.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication, QScreen
from core.logging.logger import get_logger

from rendering.custom_layout_session import (
    DEFAULT_GEOMETRY_VARIANT,
    normalize_geometry_variant,
)
logger = get_logger(__name__)

CUSTOM_LAYOUT_VERSION = 2
CUSTOM_LAYOUT_SETTINGS_KEY = "custom_layout"
CUSTOM_LAYOUT_RESTORE_VERSION = 1
CUSTOM_LAYOUT_RESTORE_SETTINGS_KEY = "custom_layout_restore"
CUSTOM_LAYOUT_GRID_STEP_PX = 12
CUSTOM_LAYOUT_SNAP_THRESHOLD_PX = 24
# Resize edges attract over a deliberately narrower band than a whole-widget
# move: a move is coarse placement, a resize is a precise size adjustment, so a
# ~30% weaker pull keeps fine sizing under the cursor while still offering the
# alignment nudge. Used by both edge-drag and uniform-scale resize snapping.
CUSTOM_LAYOUT_RESIZE_SNAP_THRESHOLD_PX = 17
CUSTOM_LAYOUT_ALIGNMENT_SNAG_BIAS_PX = 3
CUSTOM_LAYOUT_SNAP_GUTTER_PX = 30
CUSTOM_LAYOUT_GUTTER_SNAG_THRESHOLD_PX = 5
CUSTOM_LAYOUT_TRANSFER_THRESHOLD_PX = 28
CUSTOM_LAYOUT_MIN_WIDGET_SIZE = QSize(80, 48)
CONTENT_SIZED_PAYLOAD_KEY = "_size_from_content"
PLACEMENT_ANCHOR_PAYLOAD_KEY = "_placement_anchor"
_PLACEMENT_HORIZONTAL = ("left", "center", "right")
_PLACEMENT_VERTICAL = ("top", "center", "bottom")


@dataclass(frozen=True)
class NormalizedRect:
    x: float
    y: float
    width: float
    height: float

    def to_mapping(self) -> dict[str, float]:
        return {
            "x": float(self.x),
            "y": float(self.y),
            "width": float(self.width),
            "height": float(self.height),
        }


@dataclass(frozen=True)
class CustomLayoutEntry:
    widget_id: str
    geometry_variant: str
    rect: NormalizedRect
    size_payload: dict[str, Any]
    resize_mode: str = "none"

    def to_mapping(self) -> dict[str, Any]:
        return {
            "rect": self.rect.to_mapping(),
            "size_payload": dict(self.size_payload),
            "resize_mode": self.resize_mode,
        }


def parse_content_placement_anchor(value: object) -> tuple[str, str] | None:
    """Parse the compact ``"horizontal,vertical"`` content anchor carrier."""

    horizontal, separator, vertical = str(value or "").strip().lower().partition(",")
    if not separator or horizontal not in _PLACEMENT_HORIZONTAL or vertical not in _PLACEMENT_VERTICAL:
        return None
    return horizontal, vertical


def choose_content_placement_anchor(rect: QRect, display_size: QSize) -> str:
    """Choose the stable content anchor for a moved content-sized CUSTOM box.

    A snapped display edge wins so an edge-aligned item remains edge-aligned as
    its content changes.  Otherwise use display thirds, which keeps free moves
    intuitive without inventing another persisted coordinate system.
    """

    width = max(1, int(display_size.width()))
    height = max(1, int(display_size.height()))

    def axis(start: int, span: int, extent: int, low: str, middle: str, high: str) -> str:
        end = start + span
        if abs(start) <= CUSTOM_LAYOUT_SNAP_THRESHOLD_PX:
            return low
        if abs(end - extent) <= CUSTOM_LAYOUT_SNAP_THRESHOLD_PX:
            return high
        centre = start + span / 2.0
        if centre < extent / 3.0:
            return low
        if centre > extent * 2.0 / 3.0:
            return high
        return middle

    return "%s,%s" % (
        axis(rect.x(), rect.width(), width, "left", "center", "right"),
        axis(rect.y(), rect.height(), height, "top", "center", "bottom"),
    )


def resolve_content_sized_rect(
    stored_rect: NormalizedRect,
    anchor: object,
    content_size: tuple[float, float],
    display_size: QSize,
) -> QRect:
    """Resolve a normalized content-sized entry through its stored anchor.

    ``stored_rect`` contributes only the authoritative anchor point; live
    content supplies the width and height.  The existing CUSTOM containment
    clamp remains the final geometry authority.
    """

    parsed = parse_content_placement_anchor(anchor)
    if parsed is None:
        raise ValueError("invalid content-sized CUSTOM placement anchor")
    width = max(1, int(round(float(content_size[0]))))
    height = max(1, int(round(float(content_size[1]))))
    stored = denormalize_local_rect(stored_rect, display_size)
    horizontal, vertical = parsed
    point_x = stored.x() if horizontal == "left" else (stored.x() + stored.width() / 2.0 if horizontal == "center" else stored.x() + stored.width())
    point_y = stored.y() if vertical == "top" else (stored.y() + stored.height() / 2.0 if vertical == "center" else stored.y() + stored.height())
    x = point_x if horizontal == "left" else (point_x - width / 2.0 if horizontal == "center" else point_x - width)
    y = point_y if vertical == "top" else (point_y - height / 2.0 if vertical == "center" else point_y - height)
    return clamp_local_rect_to_bounds(
        QRect(int(round(x)), int(round(y)), width, height), display_size
    )


@dataclass(frozen=True)
class SnapGuide:
    position: int
    kind: str
    distance: int = 0


@dataclass(frozen=True)
class SnapResolution:
    rect: QRect
    vertical_guides: tuple[SnapGuide, ...] = ()
    horizontal_guides: tuple[SnapGuide, ...] = ()
    vertical_assists: tuple[SnapGuide, ...] = ()
    horizontal_assists: tuple[SnapGuide, ...] = ()


@dataclass(frozen=True)
class UniformScaleSnap:
    """Result of snapping an aspect-locked uniform scale to an alignment line."""

    scale: float
    vertical_guides: tuple[SnapGuide, ...] = ()
    horizontal_guides: tuple[SnapGuide, ...] = ()


def get_screen_signature(screen: QScreen | None) -> str:
    """Return the stable display identity used for CUSTOM layout bindings."""

    if screen is None:
        return "screen:none"

    identity_parts: list[str] = []
    serial_present = False
    for label, getter in (
        ("serial", getattr(screen, "serialNumber", None)),
        ("manufacturer", getattr(screen, "manufacturer", None)),
        ("model", getattr(screen, "model", None)),
        ("name", getattr(screen, "name", None)),
    ):
        try:
            if callable(getter):
                value = getter()
                if value:
                    identity_parts.append(f"{label}:{value}")
                    serial_present = serial_present or label == "serial"
        except Exception:
            continue

    geometry_part = ""
    try:
        geometry = screen.geometry()
        geometry_part = (
            f"geom:{geometry.x()}_{geometry.y()}_"
            f"{geometry.width()}x{geometry.height()}"
        )
    except Exception:
        pass

    if serial_present and identity_parts:
        return normalize_screen_signature("|".join(identity_parts))
    if identity_parts:
        return "|".join(
            identity_parts + ([geometry_part] if geometry_part else [])
        )
    if geometry_part:
        return geometry_part
    return f"id:{id(screen)}"


def screen_presence_key(signature: str) -> str:
    """A display's identity for "is it here" (AUTO-PAUSE's display loss and return): its signature less geometry.

    A serial-less signature keeps its geometry so a saved CUSTOM layout can tell identical monitors apart, but a
    display the desktop moved (a survivor shifted by another's loss, a display back at another position) is still the
    same display. A signature that is geometry alone keeps it: nothing else names that display.
    """
    parts = [part for part in str(signature).split("|") if not part.startswith("geom:")]
    return "|".join(parts) if parts else str(signature)


def normalize_screen_signature(signature: str) -> str:
    """Serial-backed identity is independent of Qt's EDID manufacturer label.

    Qt 6.11 on Windows changed these labels for existing monitors. Keep the
    serial, model and name exact; geometry and the display label are metadata,
    not a new physical monitor. Serial-less identities retain their full key.
    """

    parts = str(signature).split("|")
    # The retired Quick-local identity used QRect's tuple spelling. This is
    # only an encoding migration: a serial-less screen still needs exact facts.
    for index, part in enumerate(parts):
        if part.startswith("geometry:(") and part.endswith(")"):
            try:
                x, y, width, height = (int(value.strip()) for value in part[10:-1].split(","))
            except ValueError:
                continue
            parts[index] = f"geom:{x}_{y}_{width}x{height}"
    if not any(part.startswith("serial:") and part[7:] for part in parts):
        return "|".join(parts)
    return "|".join(
        part for part in parts
        if not part.startswith(("manufacturer:", "geom:"))
    )


def saved_screen_signature_aliases(
    aliases: tuple[str, ...], saved_signatures: Iterable[str],
) -> tuple[str, ...]:
    """Match old input keys without guessing by monitor index or geometry.

    Canonical and the current Qt label win conflicts; older labels only fill
    missing widgets/variants. This also serves Arrange's QScreen-free draft.
    """

    canonical = normalize_screen_signature(aliases[0]) if aliases else ""
    result = list(dict.fromkeys(((canonical,) if canonical else ()) + aliases))
    if canonical:
        matching = [
            key for key in saved_signatures
            if isinstance(key, str) and normalize_screen_signature(key) == canonical
        ]
        # A prior geometry-qualified key is older than its geometry-free key.
        for key in sorted(matching, key=lambda value: "|geom:" in value):
            if key not in result:
                result.append(key)
    return tuple(result)


def get_screen_signature_aliases(screen: QScreen | None) -> tuple[str, ...]:
    """Return canonical plus legacy-compatible signatures for a screen."""

    if screen is None:
        return ("screen:none",)

    aliases: list[str] = []
    canonical = get_screen_signature(screen)
    if canonical:
        aliases.append(canonical)

    identity_parts: list[str] = []
    for label, getter in (
        ("serial", getattr(screen, "serialNumber", None)),
        ("manufacturer", getattr(screen, "manufacturer", None)),
        ("model", getattr(screen, "model", None)),
        ("name", getattr(screen, "name", None)),
    ):
        try:
            if callable(getter):
                value = getter()
                if value:
                    identity_parts.append(f"{label}:{value}")
        except Exception:
            continue

    try:
        geom = screen.geometry()
        geom_part = f"geom:{geom.x()}_{geom.y()}_{geom.width()}x{geom.height()}"
    except Exception:
        geom_part = ""

    previous = "|".join(identity_parts)
    if canonical.startswith("serial:") and previous and previous not in aliases:
        aliases.append(previous)
    legacy = "|".join(identity_parts + ([geom_part] if geom_part else []))
    if legacy and legacy not in aliases:
        aliases.append(legacy)

    if geom_part and geom_part not in aliases and not identity_parts:
        aliases.append(geom_part)

    return tuple(alias for alias in aliases if alias)


def build_default_custom_layout_map() -> dict[str, Any]:
    return {
        "version": CUSTOM_LAYOUT_VERSION,
        "displays": {},
    }


def build_default_custom_layout_restore_map() -> dict[str, Any]:
    return {
        "version": CUSTOM_LAYOUT_RESTORE_VERSION,
        "widgets": {},
    }


def load_custom_layout_map(widgets_config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a normalized custom-layout mapping from a widgets settings map."""

    candidate = (
        widgets_config.get(CUSTOM_LAYOUT_SETTINGS_KEY, {})
        if isinstance(widgets_config, Mapping)
        else {}
    )
    if not isinstance(candidate, Mapping):
        return build_default_custom_layout_map()

    try:
        version = int(candidate.get("version", 0) or 0)
    except (TypeError, ValueError):
        return build_default_custom_layout_map()
    if version != CUSTOM_LAYOUT_VERSION:
        return build_default_custom_layout_map()

    displays = candidate.get("displays", {})
    if not isinstance(displays, Mapping):
        displays = {}

    return {
        "version": CUSTOM_LAYOUT_VERSION,
        "displays": {
            str(screen_key): {
                str(widget_id): {
                    normalize_geometry_variant(variant): dict(payload)
                    for variant, payload in variants.items()
                    if isinstance(payload, Mapping)
                }
                for widget_id, variants in layouts.items()
                if isinstance(variants, Mapping)
            }
            for screen_key, layouts in displays.items()
            if isinstance(layouts, Mapping)
        },
    }


def write_custom_layout_map(
    widgets_config: dict[str, Any],
    custom_layout_map: Mapping[str, Any],
) -> dict[str, Any]:
    """Persist a normalized custom layout map back into the widgets config."""

    widgets_config[CUSTOM_LAYOUT_SETTINGS_KEY] = {
        "version": CUSTOM_LAYOUT_VERSION,
        "displays": {
            str(screen_key): {
                str(widget_id): {
                    normalize_geometry_variant(variant): dict(payload)
                    for variant, payload in variants.items()
                    if isinstance(payload, Mapping)
                }
                for widget_id, variants in layouts.items()
                if isinstance(variants, Mapping)
            }
            for screen_key, layouts in dict(custom_layout_map.get("displays", {})).items()
            if isinstance(layouts, Mapping)
        },
    }
    return widgets_config


def load_custom_layout_restore_map(widgets_config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return normalized authored-layout restore metadata from widgets config."""

    candidate = (
        widgets_config.get(CUSTOM_LAYOUT_RESTORE_SETTINGS_KEY, {})
        if isinstance(widgets_config, Mapping)
        else {}
    )
    if not isinstance(candidate, Mapping):
        return build_default_custom_layout_restore_map()

    widgets = candidate.get("widgets", {})
    if not isinstance(widgets, Mapping):
        widgets = {}

    normalized_widgets: dict[str, dict[str, str]] = {}
    for widget_id, payload in widgets.items():
        if not isinstance(payload, Mapping):
            continue
        position = str(payload.get("position", "") or "").strip()
        monitor = str(payload.get("monitor", "") or "").strip()
        # Restore metadata is captured from already-resolved live routing. A
        # partial entry is invalid metadata, not permission to synthesize a
        # product monitor default here.
        if not position or not monitor:
            continue
        normalized_widgets[str(widget_id)] = {
            "position": position,
            "monitor": monitor,
        }
        screen = payload.get("screen")
        if monitor.upper() != "ALL" and isinstance(screen, str) and screen.strip():
            normalized_widgets[str(widget_id)]["screen"] = normalize_screen_signature(screen)

    return {
        "version": int(candidate.get("version", CUSTOM_LAYOUT_RESTORE_VERSION) or CUSTOM_LAYOUT_RESTORE_VERSION),
        "widgets": normalized_widgets,
    }


def write_custom_layout_restore_map(
    widgets_config: dict[str, Any],
    restore_map: Mapping[str, Any],
) -> dict[str, Any]:
    """Persist authored-layout restore metadata back into widgets config."""

    widgets_payload = restore_map.get("widgets", {})
    if not isinstance(widgets_payload, Mapping):
        widgets_payload = {}
    widgets_config[CUSTOM_LAYOUT_RESTORE_SETTINGS_KEY] = {
        "version": int(restore_map.get("version", CUSTOM_LAYOUT_RESTORE_VERSION) or CUSTOM_LAYOUT_RESTORE_VERSION),
        "widgets": {
            str(widget_id): dict(payload)
            for widget_id, payload in widgets_payload.items()
            if isinstance(payload, Mapping)
        },
    }
    return widgets_config


def get_custom_layout_restore_entry(
    restore_map: Mapping[str, Any],
    widget_id: str,
) -> dict[str, str] | None:
    widgets = restore_map.get("widgets", {})
    if not isinstance(widgets, Mapping):
        return None
    payload = widgets.get(widget_id)
    if not isinstance(payload, Mapping):
        return None
    position = str(payload.get("position", "") or "").strip()
    monitor = str(payload.get("monitor", "") or "").strip()
    if not position or not monitor:
        return None
    entry = {
        "position": position,
        "monitor": monitor,
    }
    screen = payload.get("screen")
    if monitor.upper() != "ALL" and isinstance(screen, str) and screen.strip():
        entry["screen"] = normalize_screen_signature(screen)
    return entry


def set_custom_layout_restore_entry(
    restore_map: dict[str, Any],
    widget_id: str,
    *,
    position: str,
    monitor: str,
    screen: str | None = None,
) -> dict[str, Any]:
    widgets = restore_map.setdefault("widgets", {})
    if not isinstance(widgets, dict):
        widgets = {}
        restore_map["widgets"] = widgets
    resolved_position = str(position or "").strip()
    resolved_monitor = str(monitor or "").strip()
    if not resolved_position or not resolved_monitor:
        raise ValueError("CUSTOM restore entries require complete position and monitor routes")
    widgets[str(widget_id)] = {
        "position": resolved_position,
        "monitor": resolved_monitor,
    }
    if resolved_monitor.upper() != "ALL" and isinstance(screen, str) and screen.strip():
        widgets[str(widget_id)]["screen"] = normalize_screen_signature(screen)
    return restore_map


def restore_custom_monitor_binding(
    widgets_config: dict[str, Any],
    settings_key: str,
    restore_entry: Mapping[str, str],
) -> bool:
    """Restore the authored physical assignment with its monitor route."""

    from core.settings.monitor_routes import BINDINGS_KEY, numbered_route

    bindings = widgets_config.get(BINDINGS_KEY, {})
    bindings = dict(bindings) if isinstance(bindings, Mapping) else {}
    number = numbered_route(restore_entry.get("monitor"))
    screen = restore_entry.get("screen")
    restored = (
        {"monitor": number, "screen": normalize_screen_signature(screen)}
        if number is not None and isinstance(screen, str) and screen.strip()
        else None
    )
    if restored is None:
        if settings_key not in bindings:
            return False
        del bindings[settings_key]
    else:
        if bindings.get(settings_key) == restored:
            return False
        bindings[settings_key] = restored
    widgets_config[BINDINGS_KEY] = bindings
    return True


def get_screen_layout_entries(
    custom_layout_map: Mapping[str, Any],
    screen_signature: str,
) -> dict[str, Any]:
    displays = custom_layout_map.get("displays", {})
    if not isinstance(displays, Mapping):
        return {}
    layouts = displays.get(screen_signature, {})
    return dict(layouts) if isinstance(layouts, Mapping) else {}


def resolve_screen_layout_signature(
    custom_layout_map: Mapping[str, Any],
    screen: QScreen | None,
) -> str | None:
    """Return the matching saved signature for a live screen, if any."""

    displays = custom_layout_map.get("displays", {})
    if not isinstance(displays, Mapping):
        return None
    for alias in saved_screen_signature_aliases(get_screen_signature_aliases(screen), displays):
        if alias not in displays:
            continue
        layouts = displays.get(alias)
        if isinstance(layouts, Mapping):
            return alias

    return None


def get_screen_layout_entries_for_screen(
    custom_layout_map: Mapping[str, Any],
    screen: QScreen | None,
) -> tuple[str | None, dict[str, Any]]:
    """Return the matched signature and layouts for a live screen."""

    return get_screen_layout_entries_for_aliases(
        custom_layout_map, get_screen_signature_aliases(screen),
    )


def get_screen_layout_entries_for_aliases(
    custom_layout_map: Mapping[str, Any], aliases: tuple[str, ...],
) -> tuple[str | None, dict[str, Any]]:
    """Read all matching input buckets, preserving independent face variants."""

    displays = custom_layout_map.get("displays", {})
    if not isinstance(displays, Mapping):
        return None, {}
    matching = [
        key for key in saved_screen_signature_aliases(aliases, displays)
        if isinstance(displays.get(key), Mapping)
    ]
    entries: dict[str, Any] = {}
    for key in reversed(matching):
        for widget_id, variants in displays[key].items():
            if isinstance(variants, Mapping):
                entries[widget_id] = {**entries.get(widget_id, {}), **variants}
    return (matching[0] if matching else None), entries


def canonicalize_screen_layout_bucket(
    custom_layout_map: dict[str, Any],
    screen: QScreen | None,
) -> str | None:
    """Move any legacy matching bucket onto the canonical signature."""

    return canonicalize_screen_layout_aliases(
        custom_layout_map, get_screen_signature_aliases(screen),
    )


def canonicalize_screen_layout_aliases(
    custom_layout_map: dict[str, Any], aliases: tuple[str, ...],
) -> str | None:
    """Migrate matching old buckets onto one canonical key on an explicit save."""

    if not aliases:
        return None
    canonical = normalize_screen_signature(aliases[0])

    displays = custom_layout_map.setdefault("displays", {})
    if not isinstance(displays, dict):
        displays = {}
        custom_layout_map["displays"] = displays

    _matched, target_layouts = get_screen_layout_entries_for_aliases(custom_layout_map, aliases)
    for source_signature in saved_screen_signature_aliases(aliases, displays):
        if source_signature == canonical or source_signature not in displays:
            continue
        displays.pop(source_signature, None)
        logger.info("[CUSTOM_LAYOUT] Migrated saved display identity %s -> %s", source_signature, canonical)

    displays[canonical] = target_layouts
    return canonical


def set_screen_layout_entry(
    custom_layout_map: dict[str, Any],
    screen_signature: str,
    widget_id: str,
    entry: CustomLayoutEntry,
) -> dict[str, Any]:
    displays = custom_layout_map.setdefault("displays", {})
    if not isinstance(displays, dict):
        displays = {}
        custom_layout_map["displays"] = displays
    layouts = displays.setdefault(screen_signature, {})
    if not isinstance(layouts, dict):
        layouts = {}
        displays[screen_signature] = layouts
    variants = layouts.setdefault(widget_id, {})
    if not isinstance(variants, dict):
        variants = {}
        layouts[widget_id] = variants
    variants[normalize_geometry_variant(entry.geometry_variant)] = entry.to_mapping()
    return custom_layout_map


def remove_screen_layout_entry(
    custom_layout_map: dict[str, Any],
    screen_signature: str,
    widget_id: str,
    geometry_variant: str | None = None,
) -> dict[str, Any]:
    displays = custom_layout_map.get("displays", {})
    if not isinstance(displays, dict):
        return custom_layout_map
    layouts = displays.get(screen_signature, {})
    if not isinstance(layouts, dict):
        return custom_layout_map
    if geometry_variant is None:
        layouts.pop(widget_id, None)
    else:
        variants = layouts.get(widget_id, {})
        if isinstance(variants, dict):
            variants.pop(normalize_geometry_variant(geometry_variant), None)
            if not variants:
                layouts.pop(widget_id, None)
    if not layouts:
        displays.pop(screen_signature, None)
    return custom_layout_map


def get_widget_layout_variant_payload(
    screen_entries: Mapping[str, Any],
    widget_id: str,
    geometry_variant: str = DEFAULT_GEOMETRY_VARIANT,
) -> Mapping[str, Any] | None:
    variants = screen_entries.get(widget_id, {})
    if not isinstance(variants, Mapping):
        return None
    payload = variants.get(normalize_geometry_variant(geometry_variant))
    return payload if isinstance(payload, Mapping) else None


def deserialize_custom_layout_entry(
    widget_id: str,
    geometry_variant: str,
    payload: Mapping[str, Any] | None,
) -> CustomLayoutEntry | None:
    if not isinstance(payload, Mapping):
        return None
    rect_payload = payload.get("rect", {})
    if not isinstance(rect_payload, Mapping):
        return None
    try:
        rect = NormalizedRect(
            x=float(rect_payload.get("x", 0.0) or 0.0),
            y=float(rect_payload.get("y", 0.0) or 0.0),
            width=float(rect_payload.get("width", 0.0) or 0.0),
            height=float(rect_payload.get("height", 0.0) or 0.0),
        )
    except Exception:
        return None

    if rect.width <= 0.0 or rect.height <= 0.0:
        return None

    size_payload = payload.get("size_payload", {})
    if not isinstance(size_payload, Mapping):
        size_payload = {}

    resize_mode = str(payload.get("resize_mode", "none") or "none")
    return CustomLayoutEntry(
        widget_id=widget_id,
        geometry_variant=normalize_geometry_variant(geometry_variant),
        rect=rect,
        size_payload=dict(size_payload),
        resize_mode=resize_mode,
    )


def normalize_local_rect(local_rect: QRect, display_size: QSize) -> NormalizedRect:
    width = max(1, int(display_size.width()))
    height = max(1, int(display_size.height()))
    return NormalizedRect(
        x=float(local_rect.x()) / float(width),
        y=float(local_rect.y()) / float(height),
        width=float(local_rect.width()) / float(width),
        height=float(local_rect.height()) / float(height),
    )


def denormalize_local_rect(normalized: NormalizedRect, display_size: QSize) -> QRect:
    width = max(1, int(display_size.width()))
    height = max(1, int(display_size.height()))
    x = int(round(normalized.x * width))
    y = int(round(normalized.y * height))
    w = max(1, int(round(normalized.width * width)))
    h = max(1, int(round(normalized.height * height)))
    return QRect(x, y, w, h)


def snap_rect_to_grid(
    rect: QRect,
    *,
    step_px: int = CUSTOM_LAYOUT_GRID_STEP_PX,
) -> QRect:
    step = max(1, int(step_px))
    return QRect(
        int(round(rect.x() / step) * step),
        int(round(rect.y() / step) * step),
        max(1, int(round(rect.width() / step) * step)),
        max(1, int(round(rect.height() / step) * step)),
    )


def _snap_axis_position(
    position: int,
    span: int,
    boundary_span: int,
    peer_spans: list[tuple[int, int]],
    *,
    threshold_px: int = CUSTOM_LAYOUT_SNAP_THRESHOLD_PX,
    gutter_px: int = CUSTOM_LAYOUT_SNAP_GUTTER_PX,
) -> tuple[int, tuple[SnapGuide, ...]]:
    threshold = max(0, int(threshold_px))
    gutter = max(0, int(gutter_px))
    max_position = max(0, int(boundary_span) - max(1, int(span)))
    current = max(0, min(int(position), max_position))

    candidates: list[tuple[int, int, str, int]] = [
        (0, 1, "edge", 0),
        (max_position, 1, "edge", boundary_span),
    ]
    display_center = int(round(float(boundary_span) / 2.0))
    candidates.append((display_center - int(round(float(span) / 2.0)), 1, "display_center", display_center))

    step = max(1, int(CUSTOM_LAYOUT_GRID_STEP_PX))
    nearest_grid = int(round(current / step) * step)
    for grid_candidate in {
        max(0, min(nearest_grid - step, max_position)),
        max(0, min(nearest_grid, max_position)),
        max(0, min(nearest_grid + step, max_position)),
    }:
        candidates.append((grid_candidate, 0, "grid", grid_candidate))

    for peer_start, peer_end in peer_spans:
        peer_start = int(peer_start)
        peer_end = int(peer_end)
        candidates.extend(
            {
                (peer_start, 1, "peer", peer_start),
                (peer_end - span, 1, "peer", peer_end),
                (peer_end, 1, "peer", peer_end),
                (peer_start - span, 1, "peer", peer_start),
            }
        )
        peer_center = int(round((float(peer_start) + float(peer_end)) / 2.0))
        candidates.append((peer_center - int(round(float(span) / 2.0)), 1, "peer_center", peer_center))
        if gutter:
            # A Custom-layout margin snag means *adjacent* spacing, never an
            # inset/overlap candidate inside the peer's span. Keep the attraction
            # band intentionally narrow so mouse control remains authoritative.
            for gutter_candidate, guide_position in (
                (peer_end + gutter, peer_end + gutter),
                (peer_start - span - gutter, peer_start - gutter),
            ):
                if 0 <= gutter_candidate <= max_position:
                    candidates.append(
                        (gutter_candidate, 2, "peer_gutter", guide_position)
                    )

    best = current
    best_priority = 99
    best_delta = threshold + 1
    best_score_delta = threshold + 1
    best_kind = ""
    best_guide = current
    alignment_kinds = {"edge", "display_center", "peer", "peer_center"}
    for candidate, priority, kind, guide_position in candidates:
        candidate = max(0, min(int(candidate), max_position))
        delta = abs(candidate - current)
        candidate_threshold = (
            min(threshold, CUSTOM_LAYOUT_GUTTER_SNAG_THRESHOLD_PX)
            if kind == "peer_gutter"
            else threshold
        )
        if delta > candidate_threshold:
            continue
        # Grid remains the ordinary free-drag cadence, but semantic alignment
        # lines get a tiny distance advantage so they can be felt instead of
        # almost always losing to a grid point a pixel or two nearer. This is
        # deliberately a bias, not a wider sticky threshold: an alignment line
        # still wins only when it is within a few pixels of the nearest grid.
        score_delta = (
            max(0, delta - CUSTOM_LAYOUT_ALIGNMENT_SNAG_BIAS_PX)
            if kind in alignment_kinds
            else delta
        )
        if score_delta < best_score_delta or (
            score_delta == best_score_delta and priority < best_priority
        ):
            best = candidate
            best_priority = priority
            best_delta = delta
            best_score_delta = score_delta
            best_kind = kind
            best_guide = guide_position
    guides: list[SnapGuide] = []
    if best_delta <= threshold and best_kind:
        guides.append(
            SnapGuide(
                position=max(0, min(int(best_guide), max(0, boundary_span - 1))),
                kind=best_kind,
                distance=int(best_delta),
            )
        )

    return best, tuple(guides)


def _collect_peer_assists_for_axis(
    snapped_position: int,
    span: int,
    boundary_span: int,
    peer_spans: list[tuple[int, int]],
    *,
    threshold_px: int,
    primary_guide: SnapGuide | None,
) -> tuple[SnapGuide, ...]:
    threshold = max(0, int(threshold_px))
    snapped_start = int(snapped_position)
    snapped_end = int(snapped_position) + max(1, int(span))
    max_guide_position = max(0, int(boundary_span) - 1)

    assist_map: dict[int, SnapGuide] = {}
    for peer_start, peer_end in peer_spans:
        peer_center = int(round((float(peer_start) + float(peer_end)) / 2.0))
        for guide_position, kind in (
            (int(peer_start), "peer"),
            (int(peer_end), "peer"),
            (peer_center, "peer_center"),
        ):
            distance = min(
                abs(snapped_start - guide_position),
                abs(snapped_end - guide_position),
                abs(int(round((float(snapped_start) + float(snapped_end)) / 2.0)) - guide_position),
            )
            if distance > threshold:
                continue
            if (
                primary_guide is not None
                and primary_guide.kind == kind
                and primary_guide.position == guide_position
            ):
                continue
            guide = SnapGuide(
                position=max(0, min(guide_position, max_guide_position)),
                kind=kind,
                distance=int(distance),
            )
            prior = assist_map.get(guide.position)
            if prior is None or guide.distance < prior.distance:
                assist_map[guide.position] = guide
    return tuple(sorted(assist_map.values(), key=lambda guide: (guide.distance, guide.position)))


def snap_local_rect_for_edit(
    rect: QRect,
    display_size: QSize,
    *,
    peer_rects: list[QRect] | tuple[QRect, ...] = (),
    threshold_px: int = CUSTOM_LAYOUT_SNAP_THRESHOLD_PX,
    gutter_px: int = CUSTOM_LAYOUT_SNAP_GUTTER_PX,
    min_size: QSize = CUSTOM_LAYOUT_MIN_WIDGET_SIZE,
) -> QRect:
    return resolve_snap_local_rect_for_edit(
        rect,
        display_size,
        peer_rects=peer_rects,
        threshold_px=threshold_px,
        gutter_px=gutter_px,
        min_size=min_size,
    ).rect


def resolve_snap_local_rect_for_edit(
    rect: QRect,
    display_size: QSize,
    *,
    peer_rects: list[QRect] | tuple[QRect, ...] = (),
    threshold_px: int = CUSTOM_LAYOUT_SNAP_THRESHOLD_PX,
    gutter_px: int = CUSTOM_LAYOUT_SNAP_GUTTER_PX,
    min_size: QSize = CUSTOM_LAYOUT_MIN_WIDGET_SIZE,
) -> SnapResolution:
    """Snap a display-local edit rect to nearby guides without crossing bounds.

    The rect may snap to:
    - the real display edges
    - the shared display-local grid
    - peer widget edges
    - a light external peer-gap snag at the shared 30 px widget margin
    """

    clamped = clamp_local_rect_to_bounds(rect, display_size, min_size=min_size)
    peer_list = [QRect(peer) for peer in peer_rects if isinstance(peer, QRect)]
    x, vertical_candidates = _snap_axis_position(
        clamped.x(),
        clamped.width(),
        display_size.width(),
        [(peer.x(), peer.x() + peer.width()) for peer in peer_list],
        threshold_px=threshold_px,
        gutter_px=gutter_px,
    )
    y, horizontal_candidates = _snap_axis_position(
        clamped.y(),
        clamped.height(),
        display_size.height(),
        [(peer.y(), peer.y() + peer.height()) for peer in peer_list],
        threshold_px=threshold_px,
        gutter_px=gutter_px,
    )
    vertical_guides = vertical_candidates[:1]
    vertical_primary = vertical_guides[0] if vertical_guides else None
    vertical_assists = _collect_peer_assists_for_axis(
        x,
        clamped.width(),
        display_size.width(),
        [(peer.x(), peer.x() + peer.width()) for peer in peer_list],
        threshold_px=threshold_px,
        primary_guide=vertical_primary,
    )
    horizontal_guides = horizontal_candidates[:1]
    horizontal_primary = horizontal_guides[0] if horizontal_guides else None
    horizontal_assists = _collect_peer_assists_for_axis(
        y,
        clamped.height(),
        display_size.height(),
        [(peer.y(), peer.y() + peer.height()) for peer in peer_list],
        threshold_px=threshold_px,
        primary_guide=horizontal_primary,
    )
    return SnapResolution(
        rect=clamp_local_rect_to_bounds(
            QRect(x, y, clamped.width(), clamped.height()),
            display_size,
            min_size=min_size,
        ),
        vertical_guides=vertical_guides,
        horizontal_guides=horizontal_guides,
        vertical_assists=vertical_assists,
        horizontal_assists=horizontal_assists,
    )


def _snap_edge_coordinate(
    coordinate: int,
    boundary_span: int,
    peer_edges: list[tuple[int, int]],
    *,
    threshold_px: int = CUSTOM_LAYOUT_SNAP_THRESHOLD_PX,
    include_grid: bool = True,
) -> tuple[int, SnapGuide | None]:
    """Snap one moving resize edge to the nearest alignment line.

    Candidates are the display edges, the display centre, every peer edge/centre
    and (optionally) the shared grid. Returns the snapped coordinate plus a
    single guide describing the winning line, or the coordinate unchanged with
    ``None`` when nothing is within reach. Alignment lines get the same small
    distance bias the move snap uses so they can be felt over a nearer grid tick.
    """

    threshold = max(0, int(threshold_px))
    span = max(0, int(boundary_span))
    current = max(0, min(int(coordinate), span))
    candidates: list[tuple[int, int, str]] = [
        (0, 1, "edge"),
        (span, 1, "edge"),
        (int(round(float(span) / 2.0)), 1, "display_center"),
    ]
    if include_grid:
        step = max(1, int(CUSTOM_LAYOUT_GRID_STEP_PX))
        nearest_grid = int(round(current / step) * step)
        for grid_candidate in (nearest_grid - step, nearest_grid, nearest_grid + step):
            if 0 <= grid_candidate <= span:
                candidates.append((int(grid_candidate), 0, "grid"))
    for peer_start, peer_end in peer_edges:
        peer_start = int(peer_start)
        peer_end = int(peer_end)
        peer_center = int(round((float(peer_start) + float(peer_end)) / 2.0))
        candidates.append((peer_start, 1, "peer"))
        candidates.append((peer_end, 1, "peer"))
        candidates.append((peer_center, 1, "peer_center"))

    best = current
    best_priority = 99
    best_delta = threshold + 1
    best_score = threshold + 1
    best_kind = ""
    alignment_kinds = {"edge", "display_center", "peer", "peer_center"}
    for candidate, priority, kind in candidates:
        candidate = max(0, min(int(candidate), span))
        delta = abs(candidate - current)
        if delta > threshold:
            continue
        score = (
            max(0, delta - CUSTOM_LAYOUT_ALIGNMENT_SNAG_BIAS_PX)
            if kind in alignment_kinds
            else delta
        )
        if score < best_score or (score == best_score and priority < best_priority):
            best = candidate
            best_priority = priority
            best_delta = delta
            best_score = score
            best_kind = kind
    if best_delta <= threshold and best_kind:
        guide = SnapGuide(
            position=max(0, min(int(best), max(0, span - 1))),
            kind=best_kind,
            distance=int(best_delta),
        )
        return best, guide
    return current, None


def resolve_resize_edge_snap(
    rect: QRect,
    display_size: QSize,
    *,
    horizontal_edge: str | None = None,
    vertical_edge: str | None = None,
    peer_rects: list[QRect] | tuple[QRect, ...] = (),
    threshold_px: int = CUSTOM_LAYOUT_RESIZE_SNAP_THRESHOLD_PX,
    min_size: QSize = CUSTOM_LAYOUT_MIN_WIDGET_SIZE,
) -> SnapResolution:
    """Snap the moving edge(s) of a resize rect while anchoring the opposite edges.

    ``horizontal_edge`` in {"left", "right"} and ``vertical_edge`` in
    {"top", "bottom"} name the edges under the cursor; only those move. The
    opposite edges stay fixed so a one-axis side drag or an independent two-axis
    corner never jumps. Peer/centre snaps emit a guide; a display-edge snap still
    moves the edge but publishes no line (matching the move-snap convention).

    Grid snapping is deliberately excluded here: a resize should attract only to
    meaningful alignment lines (peers, display edges/centre) and otherwise stay
    exactly under the cursor, so fine size adjustments never feel notched.
    """

    peer_list = [QRect(peer) for peer in peer_rects if isinstance(peer, QRect)]
    width_bound = max(1, int(display_size.width()))
    height_bound = max(1, int(display_size.height()))
    left = int(rect.x())
    right = int(rect.x() + rect.width())
    top = int(rect.y())
    bottom = int(rect.y() + rect.height())
    # A selected child can demand more space than the physical display has.
    # A resize floor is admissible only up to the edge opposite the cursor:
    # retaining a larger logical minimum would re-expand a physically bounded
    # rect at the *snap* stage (even if the preceding edge clamp was correct).
    # Keep the fixed edge fixed; the display boundary wins when both constraints
    # cannot be satisfied.  This is still one geometry authority, not a second
    # content-size state or a special-case release-time correction.
    available_width = (right if horizontal_edge == "left"
                       else width_bound - left if horizontal_edge == "right"
                       else width_bound)
    available_height = (bottom if vertical_edge == "top"
                        else height_bound - top if vertical_edge == "bottom"
                        else height_bound)
    # An axis without a dragged edge must not acquire growth from the other
    # axis's child requirement: side resize is strictly one-dimensional.
    min_w = (min(max(1, int(min_size.width())), max(1, available_width))
             if horizontal_edge is not None else max(1, right - left))
    min_h = (min(max(1, int(min_size.height())), max(1, available_height))
             if vertical_edge is not None else max(1, bottom - top))
    vertical_guides: tuple[SnapGuide, ...] = ()
    horizontal_guides: tuple[SnapGuide, ...] = ()

    x_peer_edges = [(peer.x(), peer.x() + peer.width()) for peer in peer_list]
    y_peer_edges = [(peer.y(), peer.y() + peer.height()) for peer in peer_list]

    if horizontal_edge == "left":
        snapped, guide = _snap_edge_coordinate(
            left, width_bound, x_peer_edges, threshold_px=threshold_px,
            include_grid=False,
        )
        bounded = max(0, min(snapped, right - min_w))
        if bounded == snapped and guide is not None:
            vertical_guides = (guide,)
        left = bounded
    elif horizontal_edge == "right":
        snapped, guide = _snap_edge_coordinate(
            right, width_bound, x_peer_edges, threshold_px=threshold_px,
            include_grid=False,
        )
        bounded = min(width_bound, max(snapped, left + min_w))
        if bounded == snapped and guide is not None:
            vertical_guides = (guide,)
        right = bounded

    if vertical_edge == "top":
        snapped, guide = _snap_edge_coordinate(
            top, height_bound, y_peer_edges, threshold_px=threshold_px,
            include_grid=False,
        )
        bounded = max(0, min(snapped, bottom - min_h))
        if bounded == snapped and guide is not None:
            horizontal_guides = (guide,)
        top = bounded
    elif vertical_edge == "bottom":
        snapped, guide = _snap_edge_coordinate(
            bottom, height_bound, y_peer_edges, threshold_px=threshold_px,
            include_grid=False,
        )
        bounded = min(height_bound, max(snapped, top + min_h))
        if bounded == snapped and guide is not None:
            horizontal_guides = (guide,)
        bottom = bounded

    snapped_rect = QRect(
        left,
        top,
        max(min_w, right - left),
        max(min_h, bottom - top),
    )
    return SnapResolution(
        rect=snapped_rect,
        vertical_guides=vertical_guides,
        horizontal_guides=horizontal_guides,
    )


def resolve_uniform_scale_snap(
    free_scale: float,
    *,
    center_x: float,
    top: float,
    free_width: float,
    free_height: float,
    display_size: QSize,
    peer_rects: list[QRect] | tuple[QRect, ...] = (),
    threshold_px: int = CUSTOM_LAYOUT_SNAP_THRESHOLD_PX,
) -> UniformScaleSnap:
    """Snap an aspect-locked, centre-x/top-anchored uniform scale to a peer line.

    The uniform corner/drag grows symmetrically about a fixed ``center_x`` and
    downward from a fixed ``top``. Landing exactly one edge (left, right or
    bottom) on a peer edge/centre therefore fixes a single scale that preserves
    the aspect ratio; the closest such line within threshold wins. Inputs and the
    returned guide positions are display-local. Display edges/centre are not used
    here - forcing an aspect-locked edge onto the screen border or centreline is
    rarely the intent - so only peer alignment lines attract.
    """

    free_scale = float(free_scale)
    free_width = max(1.0, float(free_width))
    free_height = max(1.0, float(free_height))
    if free_scale <= 0.0:
        return UniformScaleSnap(scale=free_scale)

    peer_list = [QRect(peer) for peer in peer_rects if isinstance(peer, QRect)]
    if not peer_list:
        return UniformScaleSnap(scale=free_scale)

    threshold = max(0, int(threshold_px))
    bias = int(CUSTOM_LAYOUT_ALIGNMENT_SNAG_BIAS_PX)
    right_free = center_x + free_width / 2.0
    left_free = center_x - free_width / 2.0
    bottom_free = top + free_height

    x_lines: list[tuple[int, str]] = []
    y_lines: list[tuple[int, str]] = []
    for peer in peer_list:
        ps_x, pe_x = int(peer.x()), int(peer.x() + peer.width())
        x_lines.append((ps_x, "peer"))
        x_lines.append((pe_x, "peer"))
        x_lines.append((int(round((ps_x + pe_x) / 2.0)), "peer_center"))
        ps_y, pe_y = int(peer.y()), int(peer.y() + peer.height())
        y_lines.append((ps_y, "peer"))
        y_lines.append((pe_y, "peer"))
        y_lines.append((int(round((ps_y + pe_y) / 2.0)), "peer_center"))

    best_score = threshold + 1
    best_scale = free_scale
    best_axis = ""
    best_line = 0
    best_kind = ""

    def _consider(free_edge, line, kind, desired_extent, base_extent, axis):
        nonlocal best_score, best_scale, best_axis, best_line, best_kind
        if desired_extent <= 0.0 or base_extent <= 0.0:
            return
        delta = abs(float(free_edge) - float(line))
        if delta > threshold:
            return
        score = max(0.0, delta - bias)
        scale = free_scale * desired_extent / base_extent
        if scale <= 0.0:
            return
        if score < best_score:
            best_score = score
            best_scale = scale
            best_axis = axis
            best_line = int(line)
            best_kind = kind

    for line, kind in x_lines:
        _consider(right_free, line, kind, 2.0 * (line - center_x), free_width, "x")
        _consider(left_free, line, kind, 2.0 * (center_x - line), free_width, "x")
    for line, kind in y_lines:
        _consider(bottom_free, line, kind, float(line) - top, free_height, "y")

    if not best_kind:
        return UniformScaleSnap(scale=free_scale)
    guide = SnapGuide(position=int(best_line), kind=best_kind, distance=int(best_score))
    if best_axis == "x":
        return UniformScaleSnap(scale=best_scale, vertical_guides=(guide,))
    return UniformScaleSnap(scale=best_scale, horizontal_guides=(guide,))


def clamp_local_rect_to_bounds(
    rect: QRect,
    display_size: QSize,
    *,
    min_size: QSize = CUSTOM_LAYOUT_MIN_WIDGET_SIZE,
) -> QRect:
    max_width = max(1, int(display_size.width()))
    max_height = max(1, int(display_size.height()))
    width = max(min_size.width(), min(rect.width(), max_width))
    height = max(min_size.height(), min(rect.height(), max_height))
    x = max(0, min(rect.x(), max_width - width))
    y = max(0, min(rect.y(), max_height - height))
    return QRect(x, y, width, height)


def clamp_global_rect_to_screen(
    global_rect: QRect,
    screen: QScreen,
    *,
    min_size: QSize = CUSTOM_LAYOUT_MIN_WIDGET_SIZE,
) -> QRect:
    geom = screen.geometry()
    local = QRect(
        global_rect.x() - geom.x(),
        global_rect.y() - geom.y(),
        global_rect.width(),
        global_rect.height(),
    )
    clamped = clamp_local_rect_to_bounds(local, geom.size(), min_size=min_size)
    return QRect(
        geom.x() + clamped.x(),
        geom.y() + clamped.y(),
        clamped.width(),
        clamped.height(),
    )


def choose_best_screen_for_global_rect(
    global_rect: QRect,
    *,
    cursor_global: QPoint | None = None,
    screens: list[QScreen] | None = None,
) -> QScreen | None:
    screen_iter = list(screens) if screens is not None else list(QGuiApplication.screens())
    if not screen_iter:
        return None

    best_screen: QScreen | None = None
    best_overlap = -1
    overlap_candidates: list[QScreen] = []
    for screen in screen_iter:
        overlap = screen.geometry().intersected(global_rect)
        area = max(0, overlap.width()) * max(0, overlap.height())
        if area > best_overlap:
            best_overlap = area
            overlap_candidates = [screen]
            best_screen = screen
        elif area == best_overlap:
            overlap_candidates.append(screen)

    if len(overlap_candidates) <= 1:
        return best_screen

    if cursor_global is not None:
        for screen in overlap_candidates:
            if screen.geometry().contains(cursor_global):
                return screen

    return overlap_candidates[0]


def should_transfer_rect_to_screen(
    global_rect: QRect,
    *,
    current_screen: QScreen | None,
    candidate_screen: QScreen | None,
    cursor_global: QPoint | None = None,
    threshold_px: int = CUSTOM_LAYOUT_TRANSFER_THRESHOLD_PX,
) -> bool:
    """Return True only when a cross-display handoff looks intentional.

    Edit shells should not transfer ownership merely because another display
    wins a transient overlap calculation near an edge. A transfer only becomes
    eligible once the drag has been pushed materially beyond the current
    display boundary toward the candidate display.
    """

    if current_screen is None or candidate_screen is None or current_screen is candidate_screen:
        return False

    current_geom = current_screen.geometry()
    candidate_geom = candidate_screen.geometry()
    threshold = max(0, int(threshold_px))

    push_left = (
        candidate_geom.right() < current_geom.left()
        and global_rect.left() <= current_geom.left() - threshold
    )
    push_right = (
        candidate_geom.left() > current_geom.right()
        and global_rect.right() >= current_geom.right() + threshold
    )
    push_up = (
        candidate_geom.bottom() < current_geom.top()
        and global_rect.top() <= current_geom.top() - threshold
    )
    push_down = (
        candidate_geom.top() > current_geom.bottom()
        and global_rect.bottom() >= current_geom.bottom() + threshold
    )

    if not any((push_left, push_right, push_up, push_down)):
        return False

    if cursor_global is None:
        return True

    if candidate_geom.contains(cursor_global):
        return True

    if push_left and cursor_global.x() <= current_geom.left():
        return True
    if push_right and cursor_global.x() >= current_geom.right():
        return True
    if push_up and cursor_global.y() <= current_geom.top():
        return True
    if push_down and cursor_global.y() >= current_geom.bottom():
        return True
    return False
