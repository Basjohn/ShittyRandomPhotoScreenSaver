"""Expanded Visualizer overlays (plan 01 §G, M3b): their one canonical setting and its normaliser.

``widgets.spotify_visualizer.fullscreen_overlays`` holds every option of the full-display overlays (the preset
toast, Now Playing and System Stats) and their shared font. It is a **global Visualizer setting with a canonical default**, one
value per settings profile, like ``expanded_display_requested``: it has no mode prefix, so mode presets and the Custom
snapshot exclude it by construction (no preset repair fill; the completeness guard is unaffected), and preset
application or the runtime preset transaction never touches it. Settings' Visualizers → Fullscreen Mode pill edits it.

Each overlay's placement is its anchor corner plus an offset and a scale relative to the expanded display's safe area
(``offset_x``/``offset_y`` are fractions of the safe area's width/height in screen axes, ``scale`` multiplies the
overlay's size; zero offset and unit scale are the defaults). Now Playing's artwork size has one carrier, its ``artwork``
child record (plan 1B.7d; the retired ``artwork_scale`` / ``artwork_width`` / ``artwork_height`` load into it). Fullscreen Edit (M3c)
edits exactly these placement values: the offsets, the scales and the single-axis extents below. The corner is Settings'
(the anchor), and its Corner choice is about position only (operator, 14 Nov): an overlay Fullscreen Edit has moved (a
non-zero offset, :func:`overlay_placement_moved`) reads CUSTOM there. Choosing a corner (:func:`place_overlay_at_corner`)
keeps the moved position as the overlay's ``custom_position`` and returns only the position to the corner: the scale,
the extents and the child layout stay. Choosing CUSTOM again (:func:`restore_custom_position`) restores that position,
as ordinary widgets keep their CUSTOM geometry under a named position (plan 1D.12 A2, 1D.14). An overlay at its corner
is re-anchored by :func:`rebase_offset_for_corner`.

Single-axis sizing (Fullscreen Edit's side handles, ordinary Edit's content box; plan 1B.7b, 1C.3): each overlay's
parent edits its box in ems of its font size (``0`` = natural), as the Media card's content extent reflows its content.
The preset toast's box is its text (``text_width`` / ``text_height``). Now Playing's box is its whole block (plan 1C.3,
operator 11 Nov: "X/Y artwork should adjust, media does this well"): ``text_height`` is the block's height and
``text_width`` its width beyond the natural artwork column (the artwork's natural side and the gap; a value written
when it set the text box beside a natural artwork draws the same block width), and the artwork and the text reflow in
it by the Media card's one artwork rule (``rendering/quick/qml/MediaArtworkRule.js``); the artwork child record
multiplies on top. The rule's width share is measured against ``base_width`` (same unit as ``text_width``): the
block's width at the first edit gesture on it (a side handle, a corner, the wheel), stored once by Fullscreen Edit
together with the block's height at that instant, so that first sample moves nothing and later gestures change the
artwork from there, never from the current track's text (lead, 12 Nov). ``0`` = never edited: the natural block, which
hugs its text beside a natural artwork. Restore Size returns all three to ``0``. Individual artwork, metadata and
control child geometry remains separately editable. No resize changes a curated Visualizer preset.

Now Playing's parts (Fullscreen Edit's child editing, operator 8 Nov: "I should be able to move every element around in
that block and change it"): ``now_playing.child_geometry`` is ordinary Edit's CUSTOM ``child_geometry`` carrier for the
block's children (:data:`NOW_PLAYING_CHILD_ROLES`: the artwork, the text group, the artist line inside it, and the
optional Media Controls bar and Seek Bar),
one record per moved or sized part (``width_scale``/``height_scale`` of its own drawn size, ``x_offset``/``y_offset``
in fractions of :data:`CHILD_NORMALIZATION_EMS` ems of the overlay's font); ``{}`` (the canonical default) is today's
layout, so a value stored before it reads as it always drew (no bridge). It is parsed by ordinary Edit's own
``normalize_child_geometry`` against the declared roles.

System Stats (``system_stats``) is the rows of the user's System Stats card. Whether it is shown at all is that widget's
own setting (``widgets.system_stats.show_over_fullscreen``, on its page, and only with the widget on): one page writes one
value. Here it has the members the preset toast has. It has no event of its own (no preset, no track): without
``always_show`` it comes and goes with the others' events and, with ``hover_reveal`` (Show On Hover, as Now Playing's),
with the pointer resting where it is placed. Without the card (``card``) each row stands on
a small card of its own. ``border`` and ``card_fill_opacity_adjust`` shape either.

The Volume OSD's placement over the expanded card (``volume_osd``; Fullscreen Edit, operator 8 Nov) mirrors the
overlays' model: ``offset_x``/``offset_y`` in fractions of the safe area and ``scale``, both relative to where the OSD's
ordinary layout puts it (zero offset and unit scale: exactly there). It applies only while the display-wide card is
drawn; the OSD's ordinary placement (ordinary Edit, CUSTOM) is never changed by it. It has no Settings options.

The expanded card's display style (``display_style``; plan 01 M3c "Display styles of the expanded
card"): ``default`` (today's card, inset by its own chrome), ``borders_to_edge`` (the card's frame and border on the
display's edges, square outer corners) or ``hide_borders`` (the content fills the display, no frame or border). One
value per profile in this record (lead, 12 Nov: a member, not a sibling key); an unknown or missing value is Default
(a profile saved before it loads as Default, no bridge). It is declared once as a spec ``Choice``
(:data:`DISPLAY_STYLE_CONTROL`): the normaliser admits through it and Settings builds its control from it. It changes
only the margin and the frame handed to the display-wide resolver
(``widgets.spotify_visualizer.presentation_geometry.resolve_expanded_visualizer_presentation``); placements are never
rewritten by it.

Pure and Qt-free: the settings model, Settings and the display runtime all read it.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import math
from typing import Any

from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_settings import Choice
from rendering.custom_child_geometry import (
    CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY,
    CustomChildRoleDescriptor,
    freeform_artwork_child_role,
    normalize_child_geometry,
)

FULLSCREEN_OVERLAYS_KEY = "widgets.spotify_visualizer.fullscreen_overlays"
#: The overlays, in their canonical order.
OVERLAY_IDS = ("preset", "now_playing", "system_stats")
#: Whether the System Stats overlay is shown (the System Stats page's own setting; it needs the widget on).
SYSTEM_STATS_SWITCH_KEY = "show_over_fullscreen"
#: The Volume OSD's placement over the expanded card (placement members only; not an overlay of its own).
VOLUME_OSD_ID = "volume_osd"
#: Anchor corners, in Settings' order.
CORNERS = ("top_left", "top_right", "bottom_left", "bottom_right")
MEDIA_CONTROLS_STYLES = ("bar", "floating")
#: The expanded card's display style (1D.2): its member, its values in Settings' order and their names.
DISPLAY_STYLE_KEY = "display_style"
DISPLAY_STYLE_DEFAULT = "default"
DISPLAY_STYLE_BORDERS_TO_EDGE = "borders_to_edge"
DISPLAY_STYLE_HIDE_BORDERS = "hide_borders"
DISPLAY_STYLES = (DISPLAY_STYLE_DEFAULT, DISPLAY_STYLE_BORDERS_TO_EDGE, DISPLAY_STYLE_HIDE_BORDERS)
#: The one declaration of the control (spec system): persisted values, Title Case names, tooltip.
DISPLAY_STYLE_CONTROL = Choice(
    key=DISPLAY_STYLE_KEY,
    label="Display Style",
    choices=DISPLAY_STYLES,
    labels=("Default", "Borders To Edge", "Fullscreen (Hide Borders)"),
    tooltip=("Default keeps a thin gap of wallpaper around the card. Borders To Edge puts the card's frame on the "
             "display's edges. Fullscreen (Hide Borders) fills the display with the Visualizer, with no frame."),
)
FONT_SIZE_MIN, FONT_SIZE_MAX = 12, 72
OFFSET_MIN, OFFSET_MAX = -1.0, 1.0
SCALE_MIN, SCALE_MAX = 0.5, 3.0
#: The size factors (each clamped to SCALE_MIN..SCALE_MAX): the overlays' uniform scales.
SCALE_KEYS = ("scale",)
#: Retired Now Playing members (plan 1B.7d: one artwork size carrier, its ``artwork`` child record). A stored value
#: that still has them loads through :func:`_bridge_artwork_factors` (Docs/Architecture/Persisted_Input_Compatibility.md).
LEGACY_ARTWORK_FACTOR_KEYS = ("artwork_scale", "artwork_width", "artwork_height")
#: Box extents in ems (0 = natural): each overlay's parent side handles edit them (ordinary Edit's content box): the
#: preset toast's text box, Now Playing's block (its height; its width beyond the natural artwork column), System
#: Stats' stack of rows.
TEXT_EXTENT_KEYS = ("text_width", "text_height")
TEXT_EXTENT_MAX = 60.0
#: Now Playing's block width at its first edit (ems beyond its natural artwork column; 0 = never edited): the Media
#: artwork rule's reference for the block's width (plan 1C.3, lead 12 Nov).
BASE_WIDTH_KEY = "base_width"
#: Now Playing's per-part geometry member (ordinary Edit's CUSTOM ``child_geometry`` carrier).
CHILD_GEOMETRY_KEY = CUSTOM_CHILD_GEOMETRY_PAYLOAD_KEY
#: Now Playing's children in Fullscreen Edit (ordinary Edit's child-role descriptors, mirroring the Media card's): the
#: artwork is ordinary Edit's freeform artwork frame (free X/Y, the image cropped); the text group (``metadata``, the
#: Media card's role and limits; plan 1C.3: the title, artist and album lines in one box that moves and scales as one)
#: and the artist line inside it (the Media card's ``artist``) scale uniformly; the Media Controls bar sizes freely on
#: each axis (as the Media card's transport controls). Every one moves. Alignment is declared as on the Media card: the
#: group's record (``alignment_flip``) is the explicit flip on top of the block's side of the display, and it carries the
#: ``semantic_corner_anchor`` (as Media's header); the artist line flips its own text alignment on top of that. The
#: title and album have no part of their own (Media has none); their records from before 1C.3 load through
#: :func:`_bridge_text_group`.
NOW_PLAYING_CHILD_ROLES: tuple[CustomChildRoleDescriptor, ...] = (
    freeform_artwork_child_role("artwork", minimum_scale=(0.40, 0.40), maximum_scale=(3.00, 3.00), movable=True),
    CustomChildRoleDescriptor("metadata", axes=("horizontal", "vertical"), minimum_scale=(0.55, 0.55),
                              maximum_scale=(1.90, 1.90), uniform_scale=True, movable=True, alignment_flip=True,
                              authored_alignment="left", semantic_corner_anchor=True),
    CustomChildRoleDescriptor("artist", axes=("horizontal", "vertical"), minimum_scale=(0.50, 0.50),
                              maximum_scale=(2.50, 2.50), uniform_scale=True, movable=True, alignment_flip=True,
                              authored_alignment="left"),
    CustomChildRoleDescriptor("controls", axes=("horizontal", "vertical"), minimum_scale=(0.50, 0.50),
                              maximum_scale=(2.50, 2.50), uniform_scale=False, movable=True),
    # The optional Seek Bar (plan 1B.7g): the Media card's ``seek_bar`` role, its limits included.
    CustomChildRoleDescriptor("seek_bar", axes=("horizontal", "vertical"), minimum_scale=(0.35, 0.50),
                              maximum_scale=(2.00, 3.00), uniform_scale=False, movable=True),
)
#: The children's offsets are fractions of a square of this many ems of the overlay's (scaled) font: they move with the
#: block's scale and the font size, and never with a track's text length.
CHILD_NORMALIZATION_EMS = 10.0
#: The placement members Fullscreen Edit writes, per overlay (the corner is Settings').
PLACEMENT_KEYS = {"preset": ("offset_x", "offset_y", "scale", "text_width", "text_height"),
                  "now_playing": ("offset_x", "offset_y", "scale", "text_width", "text_height", BASE_WIDTH_KEY,
                                  CHILD_GEOMETRY_KEY),
                  "system_stats": ("offset_x", "offset_y", "scale", "text_width", "text_height"),
                  VOLUME_OSD_ID: ("offset_x", "offset_y", "scale")}
#: Each overlay's stored custom position (plan 1D.14): where Fullscreen Edit had moved it (its anchor corner and
#: offset) when Settings' Corner choice sent it to a corner, so that choosing CUSTOM restores it. ``{}`` (the canonical
#: default) = none; a value stored before it has none (no bridge). Settings writes it, Fullscreen Edit never does.
CUSTOM_POSITION_KEY = "custom_position"

_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})


def canonical_fullscreen_overlays(application: str | None = None) -> dict[str, Any]:
    """A fresh copy of the canonical default (fail-loud when the schema lacks it)."""

    value = require_canonical_default(FULLSCREEN_OVERLAYS_KEY, application)
    if not isinstance(value, Mapping):
        raise TypeError(f"canonical {FULLSCREEN_OVERLAYS_KEY} must be a mapping")
    return deepcopy(dict(value))


def _bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE:
            return True
        if text in _FALSE:
            return False
    return default


def _number(value: Any, default: float, low: float, high: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(number):
        return default
    return max(low, min(high, number))


def normalize_fullscreen_overlays(value: Any, application: str | None = None) -> dict[str, Any]:
    """The stored value as the canonical shape: every key the canonical default declares, each admitted.

    Unknown keys are dropped; a missing or malformed member falls back to its canonical default (never to
    ``bool(value)``); numbers are clamped to their admitted ranges; a corner must be one of :data:`CORNERS`.
    """

    result = canonical_fullscreen_overlays(application)
    if not isinstance(value, Mapping):
        return result
    if DISPLAY_STYLE_KEY in value:
        result[DISPLAY_STYLE_KEY] = normalize_display_style(value.get(DISPLAY_STYLE_KEY),
                                                            result[DISPLAY_STYLE_KEY])
    family = value.get("font_family")
    if isinstance(family, str) and family.strip():
        result["font_family"] = family.strip()
    if "font_size" in value:
        size = _number(value.get("font_size"), float(result["font_size"]), FONT_SIZE_MIN, FONT_SIZE_MAX)
        result["font_size"] = int(round(size))
    for overlay in (*OVERLAY_IDS, VOLUME_OSD_ID):
        raw = value.get(overlay)
        if not isinstance(raw, Mapping):
            continue
        target = result[overlay]
        for key, default in tuple(target.items()):
            if key not in raw:
                continue
            item = raw[key]
            if key == CHILD_GEOMETRY_KEY:
                target[key] = normalize_now_playing_children(item)
            elif key == CUSTOM_POSITION_KEY:
                target[key] = normalize_custom_position(item)
            elif key == "media_controls_style":
                if isinstance(item, str) and item.strip().lower() in MEDIA_CONTROLS_STYLES:
                    target[key] = item.strip().lower()
            elif key == "corner":
                if isinstance(item, str) and item.strip().lower() in CORNERS:
                    target[key] = item.strip().lower()
            elif isinstance(default, bool):
                target[key] = _bool(item, default)
            elif key in ("offset_x", "offset_y"):
                target[key] = _number(item, float(default), OFFSET_MIN, OFFSET_MAX)
            elif key in SCALE_KEYS:
                target[key] = _number(item, float(default), SCALE_MIN, SCALE_MAX)
            elif key in ("bar_fill_opacity_adjust", "card_fill_opacity_adjust"):
                target[key] = _number(item, float(default), -1.0, 1.0)
            elif key in TEXT_EXTENT_KEYS or key == BASE_WIDTH_KEY:
                target[key] = _number(item, float(default), 0.0, TEXT_EXTENT_MAX)
        if overlay == "now_playing":
            _bridge_artwork_factors(raw, target)
            _bridge_base_width(raw, target, float(result["font_size"]))
    return result


def system_stats_overlay_wanted(section: Any) -> bool:
    """Whether the stored ``widgets.system_stats`` section asks for its rows over the fullscreen Visualizer: the widget
    is on and its switch too."""

    canonical = require_canonical_default("widgets.system_stats")
    values = section if isinstance(section, Mapping) else {}
    return all(_bool(values.get(key, canonical[key]), bool(canonical[key]))
               for key in ("enabled", SYSTEM_STATS_SWITCH_KEY))


def normalize_display_style(value: Any, default: Any = DISPLAY_STYLE_DEFAULT) -> str:
    """One stored display style, admitted by its spec declaration: a known value as stored (case and surrounding
    space forgiven), anything else ``default`` (Default when ``default`` itself is unknown)."""

    if isinstance(value, str):
        value = value.strip().lower()
    fallback = default if default in DISPLAY_STYLES else DISPLAY_STYLE_DEFAULT
    return str(DISPLAY_STYLE_CONTROL.admit(value, fallback))


def resolve_display_style(fullscreen_overlays: Any) -> str:
    """The display style a stored ``fullscreen_overlays`` value asks for (Default for anything malformed)."""

    if not isinstance(fullscreen_overlays, Mapping):
        return DISPLAY_STYLE_DEFAULT
    return normalize_display_style(fullscreen_overlays.get(DISPLAY_STYLE_KEY))


def _bridge_artwork_factors(raw: Mapping[str, Any], target: dict[str, Any]) -> None:
    """Load bridge (plan 1B.7d): a value stored with the retired block factors ``artwork_scale`` /
    ``artwork_width`` / ``artwork_height`` folds them into the ``artwork`` child record, the one artwork size carrier,
    so the artwork keeps its drawn size (the record's factors multiply; the role's limits clamp them)."""

    def factor(key: str) -> float:
        return _number(raw.get(key), 1.0, SCALE_MIN, SCALE_MAX)

    uniform = factor("artwork_scale")
    width, height = uniform * factor("artwork_width"), uniform * factor("artwork_height")
    if abs(width - 1.0) < 1e-9 and abs(height - 1.0) < 1e-9:
        return
    children = dict(target.get(CHILD_GEOMETRY_KEY) or {})
    record = dict(children.get("artwork") or {})
    record["width_scale"] = float(record.get("width_scale", 1.0)) * width
    record["height_scale"] = float(record.get("height_scale", 1.0)) * height
    record.setdefault("x_offset", 0.0)
    record.setdefault("y_offset", 0.0)
    children["artwork"] = record
    target[CHILD_GEOMETRY_KEY] = normalize_now_playing_children(children)


def now_playing_text_room(font_size: float, scale: float, media_controls: bool) -> float:
    """The text's minimum room beside Now Playing's artwork, in ems of the block's font (the QML's ``textRoom``: 2.5
    ems, or the Media Controls bar's width when shown; its pixel rounding reproduced, so the value is exact)."""

    size = max(1.0, float(font_size) * max(SCALE_MIN, min(SCALE_MAX, float(scale))))
    minimum = float(round(size * 2.5))
    if media_controls:
        bar_height = max(16.0, float(round(size * 0.74 * 1.44)))
        minimum = max(minimum, float(round(bar_height * 6.0)) + 2.0)
    return minimum / size


def _bridge_base_width(raw: Mapping[str, Any], target: dict[str, Any], font_size: float) -> None:
    """Load bridge (plan 1C.3, 12 Nov): a Now Playing value with a set block width but no ``base_width`` was written
    before the base existed (1B.7's text box, or 1C.3's first rule, which measured the share against the natural
    artwork, the gap and the text's minimum room). Its base is that reference, so it draws exactly what that rule drew.
    Fullscreen Edit never writes a set width without a base (its first size gesture stores both), so a set width with
    no base (the member missing or zero) is always such a value. A value with a base, or without a set width, is
    unchanged (a second load does nothing)."""

    if float(target.get(BASE_WIDTH_KEY, 0.0)) > 0.0 or float(target.get("text_width", 0.0)) <= 0.0:
        return
    room = now_playing_text_room(font_size, float(target.get("scale", 1.0)), bool(target.get("media_controls")))
    target[BASE_WIDTH_KEY] = round(min(TEXT_EXTENT_MAX, room), 4)


#: Now Playing's text-line parts before plan 1C.3 grouped them: the title's record becomes the group's, the album's is
#: dropped (:func:`_bridge_text_group`).
RETIRED_TEXT_ROLES = ("title", "album")


def _bridge_text_group(raw: Any) -> Any:
    """Load bridge (plan 1C.3): before the text group, the title and album lines were parts of their own. The title
    led the text and carried the block's flip and corner pin, so its record (offset, scale, alignment, anchor) becomes
    the group's (``metadata``) when the value has none: the whole group goes where the title went and keeps its flip.
    The album's own placement has no part any more and is dropped (it moves with the group). A value without them is
    returned unchanged, so a second load does nothing."""

    if not isinstance(raw, Mapping) or not any(role in raw for role in RETIRED_TEXT_ROLES):
        return raw
    bridged = {key: value for key, value in raw.items() if key not in RETIRED_TEXT_ROLES}
    title = raw.get("title")
    if "metadata" not in bridged and isinstance(title, Mapping):
        bridged["metadata"] = dict(title)
    return bridged


def normalize_now_playing_children(raw: Any) -> dict[str, dict[str, Any]]:
    """Now Playing's ``child_geometry`` as stored: ordinary Edit's parse (known roles, clamped, authored records
    omitted), each record in its canonical mapping form; records of the retired text-line parts load through
    :func:`_bridge_text_group`."""

    return {role_id: size.to_mapping()
            for role_id, size in normalize_child_geometry(_bridge_text_group(raw), NOW_PLAYING_CHILD_ROLES).items()}


def rebase_offset_for_corner(options: Mapping[str, Any], corner: str) -> dict[str, Any]:
    """One overlay's options with its anchor moved to ``corner`` (Settings' Corner choice), its offset rebased.

    The offset is relative to the anchor corner, so a new corner reinterprets it. Each axis keeps its offset when it
    still points into the display from the new corner (right of a left corner, left of a right corner, below a top
    corner, above a bottom corner; zero always does): the overlay stays in bounds, the same distance in from the new
    anchor's edge. An axis whose offset would push the overlay out past the new anchor's edge resets to zero, so the
    overlay sits at the new corner instead of against the far side. Pure; everything but the offset is unchanged.
    """

    result = dict(options)
    corner = str(corner)
    if corner not in CORNERS:
        return result
    result["corner"] = corner
    inward_x = 1.0 if corner.endswith("_left") else -1.0
    inward_y = 1.0 if corner.startswith("top_") else -1.0
    for key, inward in (("offset_x", inward_x), ("offset_y", inward_y)):
        value = result.get(key, 0.0)
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.0
        if not math.isfinite(number) or number * inward < 0.0:
            number = 0.0
        result[key] = number
    return result


def _offset(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def overlay_placement_moved(options: Mapping[str, Any]) -> bool:
    """True when Fullscreen Edit has moved the overlay off its bare corner: a non-zero offset (plan 1D.12 A2; 1D.14).

    Settings' Corner choice is about position only (operator, 14 Nov: the CUSTOM entry), so the size and layout
    members (the scale, the box extents, Now Playing's ``base_width`` and child records) never make it CUSTOM.
    """

    if not isinstance(options, Mapping):
        return False
    return any(abs(_offset(options.get(key, 0.0))) > 1e-9 for key in ("offset_x", "offset_y"))

def normalize_custom_position(value: Any) -> dict[str, Any]:
    """One stored :data:`CUSTOM_POSITION_KEY` record: ``{corner, offset_x, offset_y}`` with a known corner and a
    non-zero offset (clamped as the overlay's own), else ``{}`` (no stored custom position)."""

    if not isinstance(value, Mapping):
        return {}
    corner = value.get("corner")
    corner = corner.strip().lower() if isinstance(corner, str) else ""
    if corner not in CORNERS:
        return {}
    record = {"corner": corner,
              "offset_x": _number(value.get("offset_x"), 0.0, OFFSET_MIN, OFFSET_MAX),
              "offset_y": _number(value.get("offset_y"), 0.0, OFFSET_MIN, OFFSET_MAX)}
    return record if overlay_placement_moved(record) else {}


def has_custom_position(options: Mapping[str, Any]) -> bool:
    """True when Settings' CUSTOM entry has a position to show: the overlay is moved now, or a corner choice kept the
    position it was moved to (:func:`place_overlay_at_corner`)."""

    if not isinstance(options, Mapping):
        return False
    return overlay_placement_moved(options) or bool(normalize_custom_position(options.get(CUSTOM_POSITION_KEY)))


def place_overlay_at_corner(options: Mapping[str, Any], corner: str) -> dict[str, Any]:
    """One overlay's options after Settings' Corner choice picks ``corner`` (plan 1D.14; the one owner).

    The choice is about position only. A moved overlay (:func:`overlay_placement_moved`) keeps the position it was
    moved to as its stored custom position (:data:`CUSTOM_POSITION_KEY`: its anchor corner and offset, as an ordinary
    widget keeps its CUSTOM geometry under a named position) and sits at ``corner`` with a zero offset. An overlay at
    its corner is re-anchored by :func:`rebase_offset_for_corner`. The scale, the box extents, ``base_width`` and the
    child records are never changed. Pure; an unknown corner, or the overlay's own corner while it is not moved,
    returns the options unchanged.
    """

    result = deepcopy(dict(options))
    corner = str(corner)
    if corner not in CORNERS:
        return result
    if overlay_placement_moved(result):
        result[CUSTOM_POSITION_KEY] = normalize_custom_position(
            {"corner": result.get("corner"), "offset_x": result.get("offset_x"), "offset_y": result.get("offset_y")})
        result.update(corner=corner, offset_x=0.0, offset_y=0.0)
        return result
    if result.get("corner") == corner:
        return result
    return rebase_offset_for_corner(result, corner)


def restore_custom_position(options: Mapping[str, Any]) -> dict[str, Any]:
    """One overlay's options after Settings' Corner choice picks CUSTOM: the stored custom position (its corner and
    offset) becomes the overlay's again. Everything else, the record included, is unchanged. Pure; an overlay that is
    moved now, or has no stored custom position, is returned unchanged."""

    result = deepcopy(dict(options))
    record = normalize_custom_position(result.get(CUSTOM_POSITION_KEY))
    if overlay_placement_moved(result) or not record:
        return result
    result.update(record)
    return result


def volume_osd_anchor(authored: tuple[float, float, float, float], scale: float) -> tuple[float, float]:
    """Where the Volume OSD's top-left sits at a zero offset: its ordinary rectangle scaled about its own centre."""

    x, y, width, height = (float(v) for v in authored)
    factor = max(SCALE_MIN, min(SCALE_MAX, float(scale)))
    return x + width * (1.0 - factor) / 2.0, y + height * (1.0 - factor) / 2.0


def volume_osd_rect(authored: tuple[float, float, float, float], safe: tuple[float, float, float, float],
                    offset_x: float, offset_y: float, scale: float) -> tuple[float, float, float, float]:
    """The Volume OSD's rectangle over the expanded card (``volume_osd``), in the coordinates of ``authored``.

    Its ordinary rectangle (``authored``) scaled about its centre by ``scale``, moved by the offset (fractions of the
    safe area ``safe``: x, y, width, height) and kept inside the safe area, as the overlays are.
    """

    _x, _y, width, height = (float(v) for v in authored)
    safe_x, safe_y, safe_width, safe_height = (float(v) for v in safe)
    factor = max(SCALE_MIN, min(SCALE_MAX, float(scale)))
    drawn_width, drawn_height = max(1.0, width * factor), max(1.0, height * factor)
    anchor_x, anchor_y = volume_osd_anchor(authored, factor)

    def clamp(value: float, low: float, high: float) -> float:
        return max(low, min(max(low, high), value))

    return (clamp(anchor_x + float(offset_x) * safe_width, safe_x, safe_x + safe_width - drawn_width),
            clamp(anchor_y + float(offset_y) * safe_height, safe_y, safe_y + safe_height - drawn_height),
            drawn_width, drawn_height)


__all__ = [
    "BASE_WIDTH_KEY",
    "CHILD_GEOMETRY_KEY",
    "CHILD_NORMALIZATION_EMS",
    "CORNERS",
    "DISPLAY_STYLES",
    "DISPLAY_STYLE_BORDERS_TO_EDGE",
    "DISPLAY_STYLE_CONTROL",
    "DISPLAY_STYLE_DEFAULT",
    "DISPLAY_STYLE_HIDE_BORDERS",
    "DISPLAY_STYLE_KEY",
    "FONT_SIZE_MAX",
    "FONT_SIZE_MIN",
    "FULLSCREEN_OVERLAYS_KEY",
    "LEGACY_ARTWORK_FACTOR_KEYS",
    "OFFSET_MAX",
    "OFFSET_MIN",
    "OVERLAY_IDS",
    "PLACEMENT_KEYS",
    "SCALE_KEYS",
    "SCALE_MAX",
    "SCALE_MIN",
    "SYSTEM_STATS_SWITCH_KEY",
    "TEXT_EXTENT_KEYS",
    "TEXT_EXTENT_MAX",
    "NOW_PLAYING_CHILD_ROLES",
    "RETIRED_TEXT_ROLES",
    "VOLUME_OSD_ID",
    "CUSTOM_POSITION_KEY",
    "canonical_fullscreen_overlays",
    "has_custom_position",
    "normalize_custom_position",
    "overlay_placement_moved",
    "place_overlay_at_corner",
    "restore_custom_position",
    "normalize_display_style",
    "normalize_fullscreen_overlays",
    "normalize_now_playing_children",
    "now_playing_text_room",
    "rebase_offset_for_corner",
    "resolve_display_style",
    "system_stats_overlay_wanted",
    "volume_osd_anchor",
    "volume_osd_rect",
]
