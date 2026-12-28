"""Committed CUSTOM hydration helpers for retained Quick presentations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from rendering.custom_layout_contract import (
    CONTENT_SIZED_PAYLOAD_KEY,
    CustomLayoutEntry,
    clamp_local_rect_to_bounds,
    denormalize_local_rect,
    deserialize_custom_layout_entry,
    get_screen_layout_entries_for_screen,
    get_screen_layout_entries_for_aliases,
    get_screen_signature,
    get_screen_signature_aliases,
    get_widget_layout_variant_payload,
    load_custom_layout_map,
    normalize_local_rect,
)
from rendering.custom_layout_session import normalize_geometry_variant, normalize_viewport_extent
from rendering.quick.widgets.host import OverlayWidgetGeometry
from rendering.widget_descriptors import is_custom_position_selected_for_widget


def clock_geometry_variant(
    widgets: Mapping[str, Any],
    widget_id: str,
    display_signature: str | None,
) -> str:
    """The Clock face variant the retained presentation uses on one display.

    Secondary clocks inherit the base Clock's face, and per-display toggles
    persist in ``display_mode_overrides`` under the display signature. Pre-bind
    committed geometry and Settings Arrange must both consume this exact
    projection; using only a section's own ``display_mode`` makes a correctly
    persisted analogue/digital presentation read the *other* geometry variant.
    """

    from rendering.quick.widgets.clock import ClockPresentationConfig

    config = ClockPresentationConfig.from_widgets_mapping(
        widget_id,
        widgets,
        display_signature=display_signature,
    )
    return normalize_geometry_variant(config.display_mode)


def _clock_variant_from_widgets(
    widgets: Mapping[str, Any],
    widget_id: str,
    *,
    screen: Any | None = None,
) -> str:
    """Resolve the same Clock mode variant the retained presentation will use."""

    display_signature = get_screen_signature(screen) if screen is not None else None
    return clock_geometry_variant(widgets, widget_id, display_signature)


def geometry_variant_for_presentation(
    widget_id: str,
    presentation: object | None,
    widgets: Mapping[str, Any] | None = None,
) -> str:
    """Resolve the independently persisted variant for one live presentation."""

    if widget_id == "spotify_visualizer":
        controller = getattr(presentation, "controller", None)
        mode_id = getattr(controller, "mode_id", None)
        if mode_id is None and isinstance(widgets, Mapping):
            section = widgets.get("spotify_visualizer", {})
            mode_id = section.get("mode") if isinstance(section, Mapping) else None
        from core.settings.visualizer_mode_registry import (
            coerce_visualizer_mode_id,
            get_visualizer_layout_profile,
        )

        return get_visualizer_layout_profile(
            coerce_visualizer_mode_id(str(mode_id or "spectrum"))
        )
    if widget_id not in {"clock", "clock2", "clock3"}:
        return "default"
    model = getattr(presentation, "model", None)
    config = getattr(model, "config", None)
    mode = getattr(config, "display_mode", None)
    if mode is None and isinstance(widgets, Mapping):
        return _clock_variant_from_widgets(widgets, widget_id)
    return normalize_geometry_variant(mode or "digital")


def resolve_quick_custom_entry(
    widgets: Mapping[str, Any],
    screen: Any,
    widget_id: str,
    *,
    geometry_variant: str = "default",
) -> CustomLayoutEntry | None:
    """Resolve one currently selected committed CUSTOM entry for a live screen."""

    if not is_custom_position_selected_for_widget(widget_id, widgets):
        return None
    custom_map = load_custom_layout_map(widgets)
    _matched, entries = get_screen_layout_entries_for_screen(custom_map, screen)
    payload = get_widget_layout_variant_payload(
        entries,
        widget_id,
        geometry_variant,
    )
    entry = deserialize_custom_layout_entry(widget_id, geometry_variant, payload)
    return None if entry is None else entry_with_its_box(entry, widgets, screen.geometry().size())


def entry_with_its_box(entry: CustomLayoutEntry, widgets: Mapping[str, Any], screen_size: Any) -> CustomLayoutEntry:
    """``entry`` with the logical box its saved rectangle stands for, where the card's own height depends on what it
    shows (System Stats' GPU row) and the user fixed the card's size without giving it a box. The saver, Edit and
    Arrange read the entry through here, so all three keep the saved size. A box sized while the card had nothing to show
    gets its rows' height again, at its scale and from its top, once a row is chosen. Nothing is written back."""

    payload = entry.size_payload
    if entry.widget_id != "system_stats" or payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True:
        return entry
    from rendering.quick.widgets.system_stats import height_with_rows_again, saved_box_extent

    held = normalize_viewport_extent(payload.get("content_extent"))
    local = clamp_local_rect_to_bounds(denormalize_local_rect(entry.rect, screen_size), screen_size)
    extent = held or saved_box_extent(widgets, float(max(1, local.width())), float(max(1, local.height())))
    height = height_with_rows_again(widgets, extent)
    if height is None:
        return entry if held else replace(entry, size_payload={**payload, "content_extent": list(extent)})
    local.setHeight(max(1, round(local.height() * height / extent[1])))
    local = clamp_local_rect_to_bounds(local, screen_size)
    return replace(entry, rect=normalize_local_rect(local, screen_size),
                   size_payload={**payload, "width": local.width(), "height": local.height(),
                                 "content_extent": [extent[0], height]})


def resolve_committed_visualizer_rect(entry: CustomLayoutEntry, screen_size: Any) -> Any:
    """Display-local rect of a committed Visualizer entry (QSize ``screen_size``).

    A content-sized entry resolves its saved width/height at its placement
    anchor; an explicit entry is its stored rectangle kept on the display.
    """

    from rendering.custom_layout_contract import (
        CONTENT_SIZED_PAYLOAD_KEY,
        PLACEMENT_ANCHOR_PAYLOAD_KEY,
        resolve_content_sized_rect,
    )

    payload = entry.size_payload
    if payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True:
        return resolve_content_sized_rect(
            entry.rect,
            payload.get(PLACEMENT_ANCHOR_PAYLOAD_KEY),
            (float(payload.get("width", 100)), float(payload.get("height", 80))),
            screen_size,
        )
    return clamp_local_rect_to_bounds(denormalize_local_rect(entry.rect, screen_size), screen_size)


def resolve_quick_committed_entry(
    widgets: Mapping[str, Any],
    screen: Any,
    widget_id: str,
) -> CustomLayoutEntry | None:
    """The committed entry one live screen presents, in the variant it presents.

    A Clock keeps analogue/digital entries apart; its entry is the one for the
    face this screen shows. Resolving the ``default`` variant for a Clock finds
    nothing, which dropped content-sized Clock placements at generation start.
    """

    if widget_id == "spotify_visualizer":
        section = widgets.get(widget_id, {})
        mode_id = section.get("mode") if isinstance(section, Mapping) else "spectrum"
        return resolve_visualizer_custom_entry(widgets, screen, mode_id)
    variant = (
        _clock_variant_from_widgets(widgets, widget_id, screen=screen)
        if widget_id in {"clock", "clock2", "clock3"}
        else "default"
    )
    return resolve_quick_custom_entry(widgets, screen, widget_id, geometry_variant=variant)


def resolve_visualizer_custom_entry(
    widgets: Mapping[str, Any],
    screen: Any,
    mode_id: object,
    *,
    legacy_layout_profile: str | None = None,
) -> CustomLayoutEntry | None:
    return resolve_visualizer_custom_entry_for_aliases(
        widgets, get_screen_signature_aliases(screen), mode_id,
        legacy_layout_profile=legacy_layout_profile,
    )


def resolve_visualizer_custom_entry_for_aliases(
    widgets: Mapping[str, Any],
    signature_aliases: tuple[str, ...],
    mode_id: object,
    *,
    legacy_layout_profile: str | None = None,
) -> CustomLayoutEntry | None:
    """Resolve one Visualizer layout profile with one-way legacy interpretation.

    Canonical profiles are descriptor-owned compatibility-group IDs.  Legacy
    ``default`` has no mode identity; legacy ``freeform_3d`` has only a broad
    mechanics identity.  Neither may be borrowed by a sibling mode.  When the
    canonical profile is absent, only the authored/explicit claimant profile may
    interpret a legacy record, and a freeform mode prefers the old
    ``freeform_3d`` record over the older fully-ambiguous ``default`` record.
    A named canonical key, even when malformed, always wins over legacy input.
    """

    from core.settings.visualizer_mode_registry import (
        coerce_visualizer_mode_id,
        get_visualizer_geometry_kind,
        get_visualizer_layout_profile,
    )

    if not is_custom_position_selected_for_widget("spotify_visualizer", widgets):
        return None
    canonical_mode = coerce_visualizer_mode_id(str(mode_id or "spectrum"))
    profile = get_visualizer_layout_profile(canonical_mode)
    custom_map = load_custom_layout_map(widgets)
    _matched, entries = get_screen_layout_entries_for_aliases(custom_map, signature_aliases)
    profile_payload = get_widget_layout_variant_payload(
        entries, "spotify_visualizer", profile,
    )

    # Normalization drops non-mapping payloads. Their named key still marks a
    # corrupt authored profile, so it must not resurrect legacy geometry.
    raw_map = widgets.get("custom_layout", {})
    _, raw_entries = get_screen_layout_entries_for_aliases(
        raw_map if isinstance(raw_map, Mapping) else {}, signature_aliases
    )
    variants = raw_entries.get("spotify_visualizer", {})
    if isinstance(variants, Mapping) and profile in variants:
        return deserialize_custom_layout_entry(
            "spotify_visualizer", profile, profile_payload
        )

    section = widgets.get("spotify_visualizer", {})
    authored_mode = section.get("mode") if isinstance(section, Mapping) else None
    authored_profile = get_visualizer_layout_profile(
        coerce_visualizer_mode_id(str(authored_mode or "spectrum"))
    )
    claim_profile = str(legacy_layout_profile or authored_profile).strip().lower()
    if profile != claim_profile:
        return None

    candidates = (
        ("freeform_3d", "default")
        if get_visualizer_geometry_kind(canonical_mode) == "freeform_3d"
        else ("default",)
    )
    for legacy_variant in candidates:
        if isinstance(variants, Mapping) and legacy_variant in variants:
            legacy_payload = get_widget_layout_variant_payload(
                entries, "spotify_visualizer", legacy_variant
            )
            return deserialize_custom_layout_entry(
                "spotify_visualizer", legacy_variant, legacy_payload
            )
    return None


def resolve_quick_committed_variant_state(
    widgets: Mapping[str, Any],
    screen: Any,
    widget_id: str,
    *,
    geometry_variant: str,
) -> tuple[OverlayWidgetGeometry, dict[str, object]] | None:
    """Return one committed variant rect plus detached size payload.

    Clock keeps independent analogue/digital CUSTOM variants.  If an older or
    partially-authored layout has only the opposite variant, derive the missing
    target from that rect's centre and saved font scale.  This is deterministic
    replay only; hydration does not mutate Settings. A later live toggle/save can
    canonicalize the derived variant through the normal Python persistence owner.
    """

    normalized_variant = normalize_geometry_variant(geometry_variant)
    entry = resolve_quick_custom_entry(
        widgets,
        screen,
        widget_id,
        geometry_variant=normalized_variant,
    )

    def _state_from_entry(
        source: CustomLayoutEntry,
    ) -> tuple[OverlayWidgetGeometry, dict[str, object]] | None:
        # Content-sized entries are resolved only by OverlayGeometryBinding once
        # the retained item reports its real content.  Returning the historical
        # stored outer box here would seed Clock's variant handler with a guessed
        # explicit rectangle and later fight the live content policy.
        if source.size_payload.get(CONTENT_SIZED_PAYLOAD_KEY) is True:
            return None
        local = clamp_local_rect_to_bounds(
            denormalize_local_rect(source.rect, screen.geometry().size()),
            screen.geometry().size(),
        )
        return (
            OverlayWidgetGeometry(
                float(local.x()),
                float(local.y()),
                float(local.width()),
                float(local.height()),
            ),
            dict(source.size_payload),
        )

    if entry is not None:
        return _state_from_entry(entry)

    if widget_id not in {"clock", "clock2", "clock3"}:
        return None

    opposite = "analog" if normalized_variant == "digital" else "digital"
    source_entry = resolve_quick_custom_entry(
        widgets,
        screen,
        widget_id,
        geometry_variant=opposite,
    )
    if source_entry is None:
        return None

    source_state = _state_from_entry(source_entry)
    if source_state is None:
        return None
    source_geometry, source_payload = source_state
    from rendering.quick.widgets.clock import (
        ClockPresentationConfig,
        derive_clock_variant_geometry,
        normalize_clock_display_mode,
    )

    config = ClockPresentationConfig.from_widgets_mapping(
        widget_id,
        widgets,
        display_signature=get_screen_signature(screen),
    )
    try:
        font_size = max(8, int(source_payload.get("font_size", config.font_size)))
    except (TypeError, ValueError):
        font_size = max(8, int(config.font_size))
    target_config = replace(
        config,
        display_mode=normalize_clock_display_mode(normalized_variant),
        font_size=font_size,
    )
    screen_geometry = screen.geometry()
    derived = derive_clock_variant_geometry(
        source_geometry,
        OverlayWidgetGeometry(
            0.0,
            0.0,
            float(screen_geometry.width()),
            float(screen_geometry.height()),
        ),
        target_config,
    )
    return derived, {"font_size": font_size}


def resolve_quick_committed_geometry(
    widgets: Mapping[str, Any],
    screen: Any,
    widget_id: str,
) -> OverlayWidgetGeometry | None:
    """Return a display-local committed rect for pre-bind family admission."""

    if widget_id == "spotify_visualizer":
        entry = resolve_quick_committed_entry(widgets, screen, widget_id)
        if entry is None:
            return None
        local = resolve_committed_visualizer_rect(entry, screen.geometry().size())
        return OverlayWidgetGeometry(
            float(local.x()), float(local.y()), float(local.width()), float(local.height())
        )
    variant = (
        _clock_variant_from_widgets(widgets, widget_id, screen=screen)
        if widget_id in {"clock", "clock2", "clock3"}
        else "default"
    )
    state = resolve_quick_committed_variant_state(
        widgets,
        screen,
        widget_id,
        geometry_variant=variant,
    )
    return None if state is None else state[0]


def apply_quick_committed_payloads(
    unit: Any,
    widgets: Mapping[str, Any],
    widget_ids: Any = None,
    *,
    reset_missing: frozenset[str] = frozenset(),
) -> None:
    """Hydrate saved family size payloads into already-bound retained items (``widget_ids``: only those, as an
    instance admitted live after the bind takes them; None: every bound one)."""

    screen = unit.runtime.window.bound_screen
    host = unit.runtime.scene_controller.ordinary_widget_host
    wanted = None if widget_ids is None else {str(widget_id) for widget_id in widget_ids}
    for widget_id in unit.presenter.bound_widget_ids:
        if wanted is not None and widget_id not in wanted:
            continue
        presentation = unit.presenter.presentation_for_widget_id(widget_id)
        variant = geometry_variant_for_presentation(widget_id, presentation, widgets)
        entry = resolve_quick_custom_entry(
            widgets, screen, widget_id, geometry_variant=variant,
        )
        state = resolve_quick_committed_variant_state(
            widgets,
            screen,
            widget_id,
            geometry_variant=variant,
        )
        if state is None and entry is None:
            if widget_id not in reset_missing:
                continue
            # A retained CUSTOM -> authored transition must undo the payload as well as its outer policy.
            # Empty payloads clear family-owned content/child extents; Clock also restores its authored font.
            size_payload = {}
            if widget_id in {"clock", "clock2", "clock3"}:
                from rendering.quick.widgets.clock import ClockPresentationConfig

                size_payload["font_size"] = ClockPresentationConfig.from_widgets_mapping(
                    widget_id, widgets, display_signature=get_screen_signature(screen)).font_size
        else:
            size_payload = dict(entry.size_payload) if entry is not None else state[1]
        retained = host.presentation_for_model_identity(widget_id)
        if retained is not None:
            retained.apply_custom_layout_size_payload(size_payload)


__all__ = [
    "apply_quick_committed_payloads",
    "clock_geometry_variant",
    "entry_with_its_box",
    "resolve_committed_visualizer_rect",
    "geometry_variant_for_presentation",
    "resolve_quick_committed_entry",
    "resolve_quick_committed_geometry",
    "resolve_quick_committed_variant_state",
    "resolve_quick_custom_entry",
    "resolve_visualizer_custom_entry",
    "resolve_visualizer_custom_entry_for_aliases",
]
