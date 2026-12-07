"""The Settings exit's classifier and apply: which owner of the KEPT display generation presents each changed store key.

Two parts, one owner of each:

* ``APPEARANCE_TABLE`` / ``FLAT_APPEARANCE_KEYS`` + ``classify_changes``: plain data naming, per EXACT store change key
  and (where the store reports a root map such as ``widgets.global`` or ``widgets.clock``) per leaf, the group that
  presents it: a scene or controller entry (chrome, card frame, shadow, HUD, stacking, Interaction Mode, the transition
  menu rows), the exit's renewal (``RENEWED_GROUPS``: the family instances and the Visualizer retired and admitted again
  from the store), a reader that takes the store at use (the photo rotation, the transitions, the layout slots, Edit, the
  dialog), or a key read only at the process's or the engine's start (``NEXT_START_KEYS``). Which displays are shown is
  named as the labelled rebuild (``LABELLED_REBUILD_KEYS``: the compositor itself). This table is the only place the key
  names live; the apply reads groups, never key names. A key or leaf the table does not name, a root map that started
  absent or is not a map (its leaves cannot be compared), or a value that cannot be read FAILS CLOSED:
  ``classify_changes`` answers no plan and the close takes the full rebuild with the reason logged (a flat key is judged
  by its name alone). One unknown among known ones is a rebuild too. Every default leaf is held to the table by
  ``tests/test_settings_live_every_leaf_l7a.py``.
* ``apply_live_appearance``: the one apply the session's close calls, always with ``renew`` (operator, 6 Dec: the
  gentle partial rebuild). It swaps in a new widgets snapshot (a fresh projection of the store, never an edit of the
  held one), runs the scene-level stages the plan names
  (theme typography, chrome, stacking, Interaction Mode), the renewal (``manager.renew_live_presentation``, the
  Visualizer still parked) and the retained geometry, then the unpark, the presence finish (the Expanded takeover's
  readiness), the Visualizer HUD, the HUD presentation and the transition menu. It returns None when everything applied
  and the reason when anything did not (an exception, a refusing owner): the caller then logs it once and rebuilds.
  Nothing is retained across the call.

L2-c calls the same two parts per committed edit while the dialog is open (``engine.settings_live_edit``), without
``renew`` and without the groups held for the close (``HELD_FOR_CLOSE_GROUPS``: those that need the running or a renewed
Visualizer, the sources, the theme, geometry and what the renewal carries), with a resume that does nothing; the close
then plans the session's net change.

Widget theme commits are held for the close. Existing scene typography, family models and the Visualizer card
consume the resolved theme through their notification/projection entries, preserving the display generation.

Plan: Current_Plan.md section 1B.8 "Live settings (L0 to L7)"; as built, route inventory and evidence:
Docs/Future_Work/Live_Settings_L2_Readiness.md.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from core.logging.logger import get_logger
from core.settings.session_changes import ABSENT, INERT_LEAVES, NEXT_START_KEYS, UNREADABLE
from core.settings.stored_values import same_stored_value
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS
from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS
from rendering.transition_registry import iter_transition_descriptors

logger = get_logger(__name__)

# --- groups: what each kind of change asks of the generation ---------------------------------------------------------
CHROME = "chrome"                      # menu and Visualizer frame material, then every bound family's card
CARD_FRAME = "card_frame"              # border width and the borderless latch: every family card AND the Visualizer card
SHADOW = "shadow"                      # the menu shadow, then every bound family's card (and the Visualizer card's shadow)
FAMILY = "family"                      # one family instance's own appearance leaves
VISUALIZER_LOOK = "visualizer_look"    # one same-mode activation of the current mode from the stored section
VISUALIZER_MODE = "visualizer_mode"    # L3-d: the running mode moves to the stored one (the ordinary mode request)
VISUALIZER_STORE_READ = "visualizer_store_read"   # L3-d: read from the store when used; nothing to present
VISUALIZER_HUD = "visualizer_hud"      # the Fullscreen overlays, display style included (``_publish_expanded_overlays``)
HUD_INPUT = "hud_input"                # widget glow and halo
HUD_DIMMING = "hud_dimming"            # dimming
HUD_PIXEL_SHIFT = "hud_pixel_shift"    # L7-a: pixel shift (the auxiliary controller's, re-callable)
SOURCES = "sources"                    # L3-c: the engine's image sources, rebuilt in place at the close (not a display key)
DIALOG_READ = "dialog_read"            # L3-c: read by the Settings dialog or onboarding only; nothing to present
THEME = "theme"                        # L4: one close-time commit to retained Widget-theme consumers
GEOMETRY = "geometry"                  # Stored placement/payloads through retained bindings, at the close
RENEWED_FAMILY_READ = "renewed_family_read"   # read by its instance's own owner at admission: the exit's renewal carries it
TRANSITION_MENU = "transition_menu"    # read from the store by every rotation and request; the menu's rows present it
PICTURE_ROTATION = "picture_rotation"  # L7-a: the photo rotation's own settings; they apply from the next picture
INTERACTION = "interaction"            # L7-a: Interaction Mode, pushed to every kept input controller and the menus
EDIT_READ = "edit_read"                # L7-a: read from the store when Edit starts (an active session refreshes it)
STORE_MARKER = "store_marker"          # L7-a: read only by the store's own load and import bridges
STACKING = "stacking"                  # L7-a: the ordinary cards' stacking switch, on every kept presenter
TRANSITION_READ = "transition_read"    # L7-a: read from the store by every transition request; the next one runs it
LAYOUT_SLOTS_READ = "layout_slots_read"   # L7-a: read from the store by the slot save and load actions when used
#: L7-a: read by the Visualizer's admission (``construct``'s mode resolution and model, the takeover's readiness edge
#: ``_expanded_display_ready``) and by the requests and menus of the owner it admits: a new owner carries it.
VISUALIZER_ADMISSION_READ = "visualizer_admission_read"
NEXT_START = "next_start"              # L7-a: read once at the process's or the engine's start (``NEXT_START_KEYS``)

#: Groups that re-present bound families through the binder's admitted model entries.
RESTYLES_FAMILIES = frozenset({CHROME, CARD_FRAME, SHADOW, FAMILY, THEME})
#: Groups that touch the scene's menu and Visualizer frame entries.
RESTYLES_SCENE = frozenset({CHROME, CARD_FRAME, SHADOW, THEME})

#: The five families with a presentation-level ``apply_config`` (clock, media, gmail, reddit, weather).
FAMILY_INSTANCES = frozenset({"clock", "clock2", "clock3", "media", "gmail", "reddit", "reddit2", "weather"})
#: Appearance leaves of a family section whose live result equals a fresh bind (the binder checks that equality too).
#: Direct typography is not admitted here; CUSTOM size payloads and placement use the geometry owner below.
FAMILY_LEAVES = frozenset({
    "color", "bg_color", "bg_opacity", "border_color", "border_opacity", "show_background", "surface_material",
    "header_border_color", "header_fill_color", "header_text_color",
})
#: L3-c: family leaves a running owner takes through the same entry (the model's ``apply_config``). Media's ``provider``:
#: the model hands a moved provider to its Media and app-volume leases (``set_provider_runtime``, which switches the
#: family's one shared owner through ``set_provider(..., persist=False)``: the store is never written by it), the provider
#: a fresh bind builds those leases with.
FAMILY_RUNTIME_LEAVES: dict[str, frozenset[str]] = {"media": frozenset({"provider"})}

#: Visualizer per-mode look keys are the descriptors' own ``setting_prefixes`` plus ``preset_<mode>``; read from the
#: registry (never copied here) by ``_visualizer_look_leaf``.
_VISUALIZER_ROOT = "widgets.spotify_visualizer"

#: ``{change key: {leaf: group}}`` for the root maps the store names one level down. ``"*"`` stands for every leaf of the
#: map (``widgets.shadows`` is read whole by ``ShadowSettings``). Leaves in ``INERT_LEAVES`` are left out of the comparison.
APPEARANCE_TABLE: dict[str, dict[str, str]] = {
    "widgets.custom_layout": {"version": GEOMETRY, "displays": GEOMETRY},
    "widgets.custom_layout_restore": {"version": DIALOG_READ, "widgets": DIALOG_READ},
    "widget_theme": {"selected_id": THEME, "keep_synced": THEME, "custom": THEME},
    "widgets.global": {
        "surface_material": CHROME,
        "border_surface_mode": CHROME,
        "border_surface_opacity_adjust": CHROME,
        "header_surface_mode": CHROME,
        "header_surface_opacity_adjust": CHROME,
        "media_controls_opacity_adjust": CHROME,
        "widget_opacity_adjust": CHROME,
        "card_border_width_px": CARD_FRAME,
        "borderless": CARD_FRAME,
        # L7-a: Edit's child collision preference (``QuickCustomLayoutOwner._resolve_child_collision_enabled``, from
        # the store at the session's start and on its own ``settings_changed``) and the Widget Opacity meaning marker
        # (``widget_opacity_base_input_compat``, read at load and import): nothing for the close to present.
        "child_collision_enabled": EDIT_READ,
        # L7-a: read by each presenter at its bind; the renewal keeps the presenters, so the apply sets it on each.
        "stacking_enabled": STACKING,
        "opacity_base_version": STORE_MARKER,
    },
    "widgets.shadows": {"*": SHADOW},
    **{f"widgets.{widget_id}": {leaf: FAMILY for leaf in FAMILY_LEAVES | FAMILY_RUNTIME_LEAVES.get(widget_id, frozenset())}
       for widget_id in sorted(FAMILY_INSTANCES)},
    # plus the registry's look leaves; ``mode`` and the active-mode mirrors a mode write moves (no activation reads them);
    # the preset references are a look change of each mode whose entry moved (``_preset_reference_leaves``)
    _VISUALIZER_ROOT: {"fullscreen_overlays": VISUALIZER_HUD, "mode": VISUALIZER_MODE,
                       **{leaf: VISUALIZER_MODE for leaf in ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS},
                       PRESET_REFERENCES_KEY: VISUALIZER_LOOK,
                       "mode_activation": VISUALIZER_ADMISSION_READ,
                       "expanded_display_requested": VISUALIZER_ADMISSION_READ},
}



def _scene3d_leaves() -> tuple[str, ...]:
    from core.settings.default_contract import require_canonical_default

    return tuple(require_canonical_default("scene3d"))


#: ``{flat store key: group}`` for keys the store reports unchanged in shape (not a structured root).
FLAT_APPEARANCE_KEYS: dict[str, str] = {
    **{f"widget_theme.{leaf}": THEME for leaf in ("selected_id", "keep_synced", "custom")},
    "input.widget_glow_on_hover": HUD_INPUT,
    "input.widget_glow_on_click": HUD_INPUT,
    "input.widget_glow_intensity": HUD_INPUT,
    "input.widget_glow_distance": HUD_INPUT,
    "input.widget_glow_color": HUD_INPUT,
    "input.widget_glow_jedi_mode": HUD_INPUT,
    "input.always_show_glyphs": HUD_INPUT,
    "input.show_3d_control_hints": HUD_INPUT,
    "input.halo_shape": HUD_INPUT,
    "accessibility.dimming.enabled": HUD_DIMMING,
    "accessibility.dimming.opacity": HUD_DIMMING,
    "accessibility.pixel_shift.enabled": HUD_PIXEL_SHIFT,
    "accessibility.pixel_shift.rate": HUD_PIXEL_SHIFT,
    # Which transitions may run. Every rotation reads the pool from the store (``_transition_rotation_pool``; a reserved
    # Random pick is taken only while still in it) and every request resolves against it
    # (``resolve_quick_transition_spec``, failing closed on a deactivated pick); the context menu's transition rows are
    # its one presentation, rebuilt by the apply.
    "transitions.activation": TRANSITION_MENU,
    # L7-a: the fixed transition, Random and its pool, read the same way (``_transition_rotation_pool``,
    # ``resolve_quick_transition_spec``) and shown by the same rows; the C key's cycle starts from the stored type
    # (``engine_handlers._sync_cycle_cursor``).
    "transitions.type": TRANSITION_MENU,
    "transitions.random_always": TRANSITION_MENU,
    "transitions.pool": TRANSITION_MENU,
    # L7-a: the hardware gate, read the same way, by the menu's Random row and by the C key's cycle.
    "display.hw_accel": TRANSITION_MENU,
    # L7-a: each transition's duration and its own section, read by every request (``resolve_quick_transition_spec``);
    # the idle warm-up and the run geometry are keyed by the resolved parameters, so the next transition runs them.
    "transitions.durations": TRANSITION_READ,
    **{f"transitions.{descriptor.settings_section}": TRANSITION_READ for descriptor in iter_transition_descriptors()},
    # The global ``duration_ms``: the Transitions tab's alone (each transition has its own duration).
    "transitions.duration_ms": DIALOG_READ,
    # L7-a: 3D Detail (``core.settings.scene3d_quality``). The transitions' tier is read by every transition request; the
    # general tier, the Visualizers' and each 3D mode's by the Visualizer's admission (``_visualizer_presentation_kwargs``;
    # transition requests read the general one too), which the renewal runs.
    "scene3d.transitions_detail": TRANSITION_READ,
    **{f"scene3d.{leaf}": VISUALIZER_ADMISSION_READ for leaf in _scene3d_leaves() if leaf != "transitions_detail"},
    # L7-a: the photo rotation's own settings. The engine's ``settings.changed`` route applies the interval (the rotation
    # timer's; a stopped timer stays stopped), the scaling (``DisplayManager.display_mode``, read for every picture
    # through ``processing_descriptor``) and the shuffle (the image queue) as they are written, a Settings session open
    # or not; every load reads same-image from the store. Each applies from the next picture: nothing for the close.
    "timing.interval": PICTURE_ROTATION,
    "display.mode": PICTURE_ROTATION,
    "queue.shuffle": PICTURE_ROTATION,
    "display.same_image_all_monitors": PICTURE_ROTATION,
    # L7-a: the resample filter and sharpening, read by each picture's processing request
    # (``image_pipeline._get_display_quality_settings``); the derivative's cache key carries both, so the next picture is
    # processed with them and nothing prepared before is reused.
    "display.resample_filter": PICTURE_ROTATION,
    "display.sharpen_downscale": PICTURE_ROTATION,
    # L7-a: Interaction Mode lives on each display's input controller, which the renewal keeps; the apply pushes the
    # effective mode (the Dashboard's forced one included) to every one and rebuilds the menus, as the context menu's
    # own toggle does, before the renewal admits the cards under it.
    "input.interaction_mode": INTERACTION,
    # L3-d: each mode's Custom cache, which the Visualizers tab writes beside a Custom edit. Nothing presents it: an
    # activation and a fresh start read the section, and the runtime preset cycle reads the cache from the store when
    # it runs (``DisplayManager._request_quick_visualizer_preset_change``).
    **{f"{VISUALIZER_CUSTOM_STORAGE_KEY}.{mode_id}": VISUALIZER_STORE_READ for mode_id in VISUALIZER_MODE_IDS},
    # L3-c: every ``sources`` key the engine's source initialisation reads (folders and feeds, the pools, the local
    # share, the RSS cache, save, refresh and staleness values): one in-place rebuild of the sources at the close. The
    # store names the section's leaves flat (``sources.wallpaper_pools.enabled``); the whole pool map is named too.
    **{f"sources.{leaf}": SOURCES for leaf in (
        "folders", "local_ratio", "rss_background_cap", "rss_feeds", "rss_refresh_minutes", "rss_rotating_cache_size",
        "rss_save_directory", "rss_save_to_disk", "rss_stale_minutes", "wallpaper_pools", "wallpaper_pools.enabled",
        "wallpaper_pools.selected", "wallpaper_pools.discovery_order")},
    # ``guided_setup_silenced``: the dialog's no-source decision and onboarding only; ``mode``: no runtime reader.
    "sources.guided_setup_silenced": DIALOG_READ,
    "sources.mode": DIALOG_READ,
    **{key: NEXT_START for key in NEXT_START_KEYS},
}


#: L7-a: keys named as the labelled rebuild, with the reason the close logs. Which displays are shown (the store reports
#: ``display.monitor_bindings`` for a ``show_on_monitors`` edit) changes the display windows: the compositor itself,
#: which the renewal keeps.
LABELLED_REBUILD_KEYS: dict[str, str] = {
    "display.monitor_bindings": "the displays shown change the display windows (the compositor)",
    "display.show_on_monitors": "the displays shown change the display windows (the compositor)",
}


def changes_image_sources(key: str) -> bool:
    """Whether a store key can change what the engine's image sources read: every ``sources`` key except the ones the
    table names as dialog-read (an unknown ``sources`` key counts)."""
    return str(key).split(".", 1)[0] == "sources" and FLAT_APPEARANCE_KEYS.get(key) != DIALOG_READ


def table_names_key(key: str) -> bool:
    """Whether the classifier's table names a store key (a flat key, or a structured root); a sentinel such as the
    store-reload key, or any key outside the table, is not named."""
    return key in FLAT_APPEARANCE_KEYS or key in APPEARANCE_TABLE


@dataclass(frozen=True)
class LiveApplyPlan:
    """What a classified appearance-only close asks of the kept generation (plain data)."""

    groups: frozenset[str]
    family_ids: frozenset[str]          # instances a FAMILY change reaches (the section's own and the ones inheriting it)
    keys: tuple[str, ...]               # the net changed store keys it covers
    visualizer_leaves: frozenset[str] = frozenset()    # the changed per-mode look leaves of the Visualizer section
    presence_families: frozenset[str] = frozenset()    # L3-a: families whose activation flipped (``FAMILY_PRESENCE``)
    presence_instances: frozenset[str] = frozenset()   # L3-a: instances whose own ``enabled`` flipped
    geometry_instances: frozenset[str] = frozenset()  # Empty with GEOMETRY: the shared committed layout map moved

    @property
    def restyles_families(self) -> bool:
        return bool(self.groups & RESTYLES_FAMILIES)

    @property
    def restyles_scene(self) -> bool:
        return bool(self.groups & RESTYLES_SCENE)

    @property
    def target_family_ids(self) -> frozenset[str] | None:
        """The instances to restyle; None: every bound family (a global change)."""
        return None if self.groups & (RESTYLES_FAMILIES - {FAMILY}) else self.family_ids


def _visualizer_look_leaf(name: str) -> bool:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    for descriptor in iter_all_visualizer_mode_descriptors():
        if name == f"preset_{descriptor.mode_id}" or any(name.startswith(prefix) for prefix in descriptor.setting_prefixes):
            return True
    return False


def visualizer_leaf_belongs_to_mode(leaf: str, mode_id: str) -> bool:
    """Whether a Visualizer look leaf is one of ``mode_id``'s (its descriptor's prefixes, or its ``preset_<mode>``)."""
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    return any(descriptor.mode_id == mode_id
               and (leaf == f"preset_{mode_id}" or any(leaf.startswith(prefix) for prefix in descriptor.setting_prefixes))
               for descriptor in iter_all_visualizer_mode_descriptors())


def _preset_reference_leaves(start: Any, current: Any) -> set[str]:
    """``preset_<mode>`` for every mode whose stored preset reference moved (its look leaf, so the running mode
    re-activates only when its own reference moved). Not two maps: every mode's."""
    if not (isinstance(start, Mapping) and isinstance(current, Mapping)):
        return {f"preset_{mode_id}" for mode_id in VISUALIZER_MODE_IDS}
    return {f"preset_{mode}" for mode in set(start) | set(current)
            if not same_stored_value(start.get(mode, ABSENT), current.get(mode, ABSENT))}


def _instances_reached_by(section: str) -> set[str]:
    """``section`` and every instance whose appearance is that section's (``STYLE_SECTION``'s inverse: clock2 and clock3
    take ``widgets.clock``'s style leaves, reddit2 takes ``widgets.reddit``'s). One table, read from its owner."""
    from rendering.quick.widgets.surface_material import STYLE_SECTION

    return {section, *(instance for instance, base in STYLE_SECTION.items() if base == section)}


def _group_of_leaf(key: str, leaf: str) -> str | None:
    rules = APPEARANCE_TABLE.get(key)
    if rules is None:
        return None
    if leaf in rules:
        return rules[leaf]
    if "*" in rules:
        return rules["*"]
    if key == _VISUALIZER_ROOT and _visualizer_look_leaf(leaf):
        return VISUALIZER_LOOK
    return None


def _changed_leaves(key: str, start: Any, current: Any) -> list[str] | None:
    """Leaf names whose stored value differs (``ABSENT`` for a missing leaf); None when the values are not two maps."""
    if not (isinstance(start, Mapping) and isinstance(current, Mapping)):
        return None
    inert = INERT_LEAVES.get(key, frozenset())
    names = (set(start) | set(current)) - inert
    return sorted(str(name) for name in names
                  if not same_stored_value(start.get(name, ABSENT), current.get(name, ABSENT)))


def classify_changes(changes: Mapping[str, tuple[Any, Any]]) -> tuple[LiveApplyPlan | None, str]:
    """``({net changed key: (start value, current value)})`` -> ``(plan, "")`` or ``(None, why it rebuilds)``.

    Every key must be named by the table (a flat key, or a root map whose every changed leaf is named); the first thing
    the table does not know ends the classification.
    """
    groups: set[str] = set()
    families: set[str] = set()
    visualizer_leaves: set[str] = set()
    presence_families: set[str] = set()
    presence_instances: set[str] = set()
    geometry_instances: set[str] = set()
    for key, (start, current) in sorted(changes.items()):
        rebuild = LABELLED_REBUILD_KEYS.get(key)
        if rebuild is not None:
            return None, f"{key}: {rebuild}"
        flat = FLAT_APPEARANCE_KEYS.get(key)
        if flat is not None:            # a flat key's group needs no value: the apply re-reads the store
            groups.add(flat)
            continue
        if key not in APPEARANCE_TABLE:
            return None, f"{key}: not an appearance key the table names"
        if start is ABSENT or start is UNREADABLE or current is UNREADABLE:
            return None, f"{key}: no comparable start or current value"
        leaves = _changed_leaves(key, start, current)
        if leaves is None:
            return None, f"{key}: not a pair of maps, so it cannot be compared leaf by leaf"
        presence = _presence_leaf_groups(key, start, current, leaves)      # L3-b/L3-a: an owner turned on or off
        for leaf in leaves:
            group = presence.get(leaf) or _group_of_leaf(key, leaf)
            if group is None:
                return None, f"{key}.{leaf}: not an appearance leaf the table names"
            groups.add(group)
            if group == GEOMETRY and key == "widgets.monitor_bindings":
                geometry_instances.add(leaf)
            elif group == GEOMETRY and key != "widgets.custom_layout":
                geometry_instances.add(key.split(".", 1)[1])
            if group == FAMILY:
                families |= _instances_reached_by(key.split(".", 1)[1]) & FAMILY_INSTANCES
            elif group == VISUALIZER_LOOK and leaf == PRESET_REFERENCES_KEY:
                visualizer_leaves |= _preset_reference_leaves(start.get(leaf), current.get(leaf))
            elif group == VISUALIZER_LOOK:
                visualizer_leaves.add(leaf)
            elif group == FAMILY_PRESENCE:
                # L3-a: a family's activation (a leaf of ``widgets.family_activation``) or an instance's own switch.
                if key == _FAMILY_ACTIVATION_ROOT:
                    presence_families.add(leaf)
                    replaces_visualizer = leaf in FAMILIES_THE_VISUALIZER_REQUIRES
                else:
                    instance = key.split(".", 1)[1]
                    presence_instances.add(instance)
                    replaces_visualizer = instance in INSTANCES_THE_VISUALIZER_BINDS
                if replaces_visualizer:
                    # The Visualizer's effectiveness, its Media binding and its docking read this family: the presence
                    # stage retires the Visualizer before the family and admits it after, as a fresh start would.
                    groups.add(VISUALIZER_PRESENCE)
    if not groups:
        return None, "no appearance leaf changed"
    return LiveApplyPlan(frozenset(groups), frozenset(families), tuple(sorted(changes)), frozenset(visualizer_leaves),
                         frozenset(presence_families), frozenset(presence_instances),
                         frozenset(geometry_instances)), ""


#: L2-c: groups whose entries need the RUNNING Visualizer (the same-mode activation and the mode request; the expanded
#: overlays, whose display-style retarget starts a fade-through on the owner's transition clock, which does not run while
#: parked). While the Settings session parks the Visualizer they are not applied per edit; their leaves stay unpresented
#: until the close, where the renewal's new owner carries the look and the mode (``RENEWED_GROUPS``) and the overlays
#: (``VISUALIZER_HUD``) are applied after the unpark. Every other group's entry is a scene or controller setter the close
#: calls before the unpark (chrome, frame, shadow) or that touches no Visualizer state (HUD).
PARKED_DEFERRED_GROUPS = frozenset({VISUALIZER_LOOK, VISUALIZER_MODE, VISUALIZER_HUD})
#: What the per-edit drain holds for the close: the parked groups; the image sources (L3-c: one rebuild of the sources
#: and the queue for the session's net change, as the engine's own source route defers while Settings is open, not one
#: cache clear and folder scan per edit); the Widget theme (L4: one commit); the retained geometry; and what the renewal
#: carries (``RENEWED_FAMILY_READ``, ``VISUALIZER_ADMISSION_READ``: read by an owner only at its admission).
HELD_FOR_CLOSE_GROUPS = PARKED_DEFERRED_GROUPS | {SOURCES, THEME, GEOMETRY, RENEWED_FAMILY_READ,
                                                  VISUALIZER_ADMISSION_READ}


# --- L3-b: the Visualizer on and off ------------------------------------------------------------------------------------
#: The kept generation's Visualizer is retired (``VisualizerHostBinding.retire``, the Edit-disable seam) and a new one is
#: admitted through ``VisualizerHostBinding.construct`` on the unit a fresh start chooses, from the store's snapshot; the
#: construct's own refusal is a fresh start's refusal, so the end state is the store's either way.
VISUALIZER_PRESENCE = "visualizer_presence"
_FAMILY_ACTIVATION_ROOT = "widgets.family_activation"
#: The Visualizer section's own switches (``construct`` refuses the owner when either is off).
VISUALIZER_PRESENCE_LEAVES = ("enabled", "visualizers_enabled")


VISUALIZER_FAMILY_ID = "visualizers"


APPEARANCE_TABLE[_VISUALIZER_ROOT].update({leaf: VISUALIZER_PRESENCE for leaf in VISUALIZER_PRESENCE_LEAVES})
# The Visualizer family's own activation. The families it requires (Media) are ordinary families too, so their switch
# is L3-a's ``FAMILY_PRESENCE`` (below), which also names this group for it.
APPEARANCE_TABLE.setdefault(_FAMILY_ACTIVATION_ROOT, {})[VISUALIZER_FAMILY_ID] = VISUALIZER_PRESENCE

# --- L3-a: an ordinary widget family or instance on and off ------------------------------------------------------------
#: Each display's family binder retires the instances the store no longer admits there (the Edit-disable route,
#: ``QuickDisplayPresenter.retire_live_custom_layout_item``) and admits the ones it now admits through the same build,
#: committed resolvers, geometry binding, payloads and stack order a fresh bind uses (``admit_live_family_widgets``).
FAMILY_PRESENCE = "family_presence"
#: Families an ordinary binder presents (every catalog family but the Visualizer's, whose switch is
#: ``VISUALIZER_PRESENCE``). Plain data; ``tests/test_settings_live_family_presence_l3a.py`` holds it to the catalog.
PRESENCE_FAMILY_IDS = ("clocks", "weather", "media", "reddit", "feeds", "gmail", "steam", "system_audio_osd",
                       "system_stats")
#: Instances an ordinary family adapter presents (each has its own section with an ``enabled`` switch). Not here:
#: ``spotify_volume`` and ``mute_button`` (members of Media drawn by its card, switched by Media's own leaves), the
#: Visualizer (``VISUALIZER_PRESENCE``) and the shared Steam switch (``widgets.steam.enabled``, ``RENEWED_FAMILY_READ``:
#: the renewal carries it). Held to the adapters by the same test.
PRESENCE_INSTANCE_IDS = (
    "clock", "clock2", "clock3", "weather", "media", "reddit", "reddit2", "gmail", "system_audio_osd", "system_stats",
    "feeds_custom_1", "feeds_custom_2", "feeds_custom_3", "feeds_custom_4", "feeds_news_world", "feeds_news_us",
    "feeds_news_politics", "feeds_news_gaming", "feeds_news_tech", "feeds_news_anime",
    "steam_progress", "achievement_pulse", "abandonment_issues", "friend_pulse",
)
#: The Visualizer requires the Media family (``WidgetFamilyDescriptor.required_family_ids``) and binds the Media
#: instance's model and docks beside its card: a flip of either also replaces the Visualizer (``VISUALIZER_PRESENCE``).
FAMILIES_THE_VISUALIZER_REQUIRES = frozenset({"media"})
INSTANCES_THE_VISUALIZER_BINDS = frozenset({"media"})

APPEARANCE_TABLE[_FAMILY_ACTIVATION_ROOT].update({family: FAMILY_PRESENCE for family in PRESENCE_FAMILY_IDS})
for _instance in PRESENCE_INSTANCE_IDS:
    APPEARANCE_TABLE.setdefault(f"widgets.{_instance}", {})["enabled"] = FAMILY_PRESENCE
del _instance

#: Instance leaves only that instance's own owner reads, from the store at its admission, with nothing else presenting
#: them: the exit's renewal re-admits the instance, so the close carries them and the per-edit drain holds them
#: (``RENEWED_FAMILY_READ``). Exact leaves, each traced to its one reader. The OSD's ``inactivity_ms``:
#: ``SystemAudioOSDConfig.from_widgets_mapping`` at admission, read by its model's hide deadline at each reveal; a
#: deadline running at the close dies with the retired model, and the renewed one starts hidden as a fresh start's.
#:
#: Typography (``font_size``, ``font_family``) of every instance with its own: read by the family's config at admission
#: (``*Config.from_widgets_mapping``) and by the CUSTOM size payload's hydration in the same admission
#: (``custom_layout_hydration``; a committed Clock payload owns its font size there, as at a fresh start); the card's
#: preferred size and its layout follow from that config. ``reddit2`` draws Reddit's section (no typography of its own).
TYPOGRAPHY_LEAVES = frozenset({"font_size", "font_family"})
TYPOGRAPHY_INSTANCE_IDS = tuple(instance for instance in PRESENCE_INSTANCE_IDS if instance != "reddit2")
RENEWED_FAMILY_LEAVES: dict[str, frozenset[str]] = {instance: TYPOGRAPHY_LEAVES for instance in TYPOGRAPHY_INSTANCE_IDS}
RENEWED_FAMILY_LEAVES["system_audio_osd"] = RENEWED_FAMILY_LEAVES["system_audio_osd"] | {"inactivity_ms"}
#: L7-a: every other leaf of an instance's section that its config, model, card or runtime service reads at admission
#: (audit 7 Dec): the renewal retires each instance with its services and admits it from the snapshot. A family on two
#: or more displays shares one runtime owner per generation (Gmail's sound and query leaves, System Stats' interval and
#: metrics); the renewal retires on every display before it admits on any, so that owner is built from the snapshot
#: too (``DisplayManager._reconcile_live_families``). Leaves with no runtime reader are ``INERT_LEAVES``
#: (``core.settings.session_changes``). Plain data, exact leaves.
_CARD_SURFACE_LEAVES = frozenset({"bg_color", "bg_opacity", "border_color", "border_opacity", "color", "show_background",
                                  "surface_material"})
_HEADER_LEAVES = frozenset({"header_border_color", "header_fill_color", "header_text_color"})
_CLOCK_INSTANCE_LEAVES = frozenset({"display_mode", "display_mode_overrides", "format", "show_numerals", "show_seconds",
                                    "show_timezone", "timezone"})
_FEED_CARD_LEAVES = _CARD_SURFACE_LEAVES | {"item_limit", "preferred_height", "preferred_width", "show_images",
                                            "show_subtitle", "view_mode"}
_ADMISSION_READ_LEAVES: dict[str, frozenset[str]] = {
    "clock": _CLOCK_INSTANCE_LEAVES | {"analog_face_shadow", "calendar_font_size", "calendar_layout",
                                       "separator_thickness", "show_date", "show_day_of_week", "show_separator"},
    "clock2": _CLOCK_INSTANCE_LEAVES,
    "clock3": _CLOCK_INSTANCE_LEAVES,
    "weather": frozenset({"detail_icon_size", "icon_alignment", "icon_size", "location", "show_condition_icon",
                          "show_details_row", "show_five_day_forecast", "show_forecast"}),
    "media": frozenset({
        "artwork_size", "controls_surface_material", "mute_button_enabled", "playback_progress_enabled",
        "playback_progress_fill_color", "playback_progress_glow_color", "playback_progress_glow_enabled",
        "playback_progress_height", "playback_progress_shadow_color", "playback_progress_shadow_enabled",
        "playback_progress_track_color", "rounded_artwork_border", "show_album", "show_controls", "show_header_frame",
        "show_playback_state", "spotify_volume_border_color", "spotify_volume_border_width_px",
        "spotify_volume_enabled", "spotify_volume_fill_color", "spotify_volume_track_color"}),
    "reddit": frozenset({"limit", "provider", "show_refresh_spiral", "show_separators", "subreddit"}),
    "reddit2": frozenset({"limit", "subreddit"}),
    "gmail": frozenset({
        "auto_title_case", "boundary_separator_color", "boundary_separator_thickness", "clean_sender_names",
        "date_display_mode", "desaturate_when_no_unread", "filter_label", "group_threads", "limit", "max_sender_words",
        "max_subject_words", "play_sound_on_new_mail", "refresh_minutes", "sender_subject_ratio", "separator_color",
        "separator_thickness", "show_envelope_icon", "show_header_border", "show_refresh_spiral", "show_sender",
        "show_separators", "show_subject", "show_three_dot_menu", "show_timestamp", "show_unread_count_in_header",
        "sound_file_path", "sound_volume_percent", "width"}),
    "system_stats": _CARD_SURFACE_LEAVES | _HEADER_LEAVES | {
        "cpu_accent_color", "metric_capacity", "preferred_width", "ram_accent_color", "sample_interval_seconds",
        "show_cpu", "show_memory", "show_network", "show_uptime"},
    "system_audio_osd": frozenset({"accent_color", "bar_thickness", "bg_color", "border_color", "color",
                                   "preferred_height", "preferred_width", "show_background", "text_position",
                                   "track_color"}),
    "steam_progress": _CARD_SURFACE_LEAVES | {
        "artwork_shape", "headline_alignment", "headline_truncation_chars", "preferred_height", "preferred_width",
        "show_artwork", "show_refresh_frame", "story_cap"},
    "abandonment_issues": _CARD_SURFACE_LEAVES | _HEADER_LEAVES | {
        "accent_color", "artwork_shape", "artwork_size", "guilt_desaturater", "guilt_desaturation_strength",
        "minimum_inactivity_weeks", "minimum_playtime_minutes", "never_show_appids", "pinned_appid",
        "preferred_max_playtime_hours", "preferred_max_unlocked_achievements", "preferred_minimum_inactivity_weeks",
        "selection_mode", "show_achievements", "show_archive_class", "show_artwork", "show_last_played",
        "show_last_unlock", "show_pinned", "show_playtime", "show_queue", "show_rediscovery_message", "show_source"},
    "achievement_pulse": _CARD_SURFACE_LEAVES | _HEADER_LEAVES | {
        "artwork_shape", "capsule_border_color", "capsule_fill_color", "capsule_font_size", "custom_appid",
        "double_capsules", "latest_unlock_count", "progress_circle_material", "progress_circle_surface_material",
        "progress_pulse", "progress_ring_surface_material", "selection_mode", "shelf_style", "show_artwork",
        "show_latest", "show_latest_achievement_artwork", "show_playtime", "show_previous", "show_selected",
        "show_source", "show_total", "square_artwork_size"},
    "friend_pulse": _CARD_SURFACE_LEAVES | _HEADER_LEAVES | {
        "accent_color", "name_font_size", "preferred_width", "show_names", "show_online_count", "view_mode",
        "visible_row_capacity"},
    **{f"feeds_custom_{slot}": _FEED_CARD_LEAVES | {"feed_url", "name"} for slot in range(1, 5)},
    **{f"feeds_news_{topic}": _FEED_CARD_LEAVES | {"providers"}
       for topic in ("world", "us", "politics", "gaming", "tech", "anime")},
}
for _instance, _leaves in _ADMISSION_READ_LEAVES.items():
    RENEWED_FAMILY_LEAVES[_instance] = RENEWED_FAMILY_LEAVES.get(_instance, frozenset()) | _leaves
#: L7-a: the shared family sections, read at admission too: Steam's (the Friend Pulse adapter's switch, the Steam cards'
#: configs and the Friend Pulse and Games You Follow services read ``enabled``, ``privacy_mode``, ``refresh_minutes``
#: and ``show_connection_info_icon``) and the Feeds family's ``refresh_minutes`` (every feed service's cadence).
RENEWED_FAMILY_LEAVES["steam"] = frozenset({"enabled", "privacy_mode", "refresh_minutes", "show_connection_info_icon"})
RENEWED_FAMILY_LEAVES["feeds"] = frozenset({"refresh_minutes"})
#: L7-a: the saved layout slots, read from the store by the slot save and load actions (``DisplayManager``'s number
#: keys and menu) when used: nothing for the close to present.
APPEARANCE_TABLE["widgets.layout_slots"] = {"version": LAYOUT_SLOTS_READ, "slots": LAYOUT_SLOTS_READ}
for _instance, _leaves in RENEWED_FAMILY_LEAVES.items():
    APPEARANCE_TABLE.setdefault(f"widgets.{_instance}", {}).update({leaf: RENEWED_FAMILY_READ for leaf in _leaves})
del _instance, _leaves

# Geometry uses the existing descriptor identities, including non-appearance families. Unknown section leaves
# still fail closed; a root write is expanded by the store into these exact section keys.
from rendering.widget_descriptors import get_widget_runtime_descriptors
for _descriptor in get_widget_runtime_descriptors():
    APPEARANCE_TABLE.setdefault(f"widgets.{_descriptor.widget_id}", {}).update(
        {leaf: GEOMETRY for leaf in ("position", "monitor", "margin")})
APPEARANCE_TABLE["widgets.monitor_bindings"] = {
    descriptor.widget_id: GEOMETRY for descriptor in get_widget_runtime_descriptors()
}
del _descriptor

#: Groups that turn an owner on or off. Applied at the close only, before the unpark (a new owner is built parked, so
#: the session's resume reaches it); while the dialog is open a presence change blocks the per-edit path like a refused
#: key (``engine.settings_live_edit``), so no snapshot swap carries an admission the display does not show.
PRESENCE_GROUPS = frozenset({VISUALIZER_PRESENCE, FAMILY_PRESENCE})
#: Groups an owner built by the presence step already carries (it is constructed from the store): not issued again.
_CARRIED_BY_A_NEW_VISUALIZER = frozenset({VISUALIZER_LOOK, VISUALIZER_MODE, VISUALIZER_ADMISSION_READ})
#: What the Settings exit's renewal carries (``apply_live_appearance(renew=True)``): new owners read the store.
RENEWED_GROUPS = frozenset({*_CARRIED_BY_A_NEW_VISUALIZER, VISUALIZER_PRESENCE, FAMILY_PRESENCE, RENEWED_FAMILY_READ})


def _visualizer_switched_on(section: Any) -> bool:
    """The Visualizer section's own switches, as ``construct`` reads them (canonical default for a missing leaf)."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.settings_manager import SettingsManager

    values = section if isinstance(section, Mapping) else {}
    return all(SettingsManager.to_bool(values.get(leaf, default), default)
               for leaf in VISUALIZER_PRESENCE_LEAVES
               for default in (bool(require_canonical_default(f"{_VISUALIZER_ROOT}.{leaf}")),))


def _presence_leaf_groups(key: str, start: Any, current: Any, leaves: list[str]) -> dict[str, str]:
    """``{leaf: presence group}`` for the changed leaves an owner turned on or off carries with it.

    The Visualizer section whose own switches turn the owner on or off: a changed leaf the table names in a group the
    new owner takes from the store at its admission (``_CARRIED_BY_A_NEW_VISUALIZER``: the mode, the per-mode look,
    the mode activation and the takeover's stored request) is carried by the presence. Every other leaf keeps its own
    classification (L3-b audit M1): the overlays stay ``VISUALIZER_HUD`` (the scene keeps them), geometry stays with
    its retained layout transaction, and a leaf the table does not name still rebuilds with the flip.
    Anything else: nothing."""
    if key != _VISUALIZER_ROOT or _visualizer_switched_on(start) == _visualizer_switched_on(current):
        return {}
    return {leaf: VISUALIZER_PRESENCE for leaf in leaves
            if _group_of_leaf(key, leaf) in _CARRIED_BY_A_NEW_VISUALIZER}


def presence_change_key(changes: Mapping[str, tuple[Any, Any]]) -> str | None:
    """The first change key whose own classification turns an owner on or off (the per-edit path blocks on it)."""
    for key in sorted(changes):
        plan, _why = classify_changes({key: changes[key]})
        if plan is not None and plan.groups & PRESENCE_GROUPS:
            return key
    return None


def renewed_family_read_key(changes: Mapping[str, tuple[Any, Any]]) -> str | None:
    """The first change key whose own classification holds a family leaf for the renewal (``RENEWED_FAMILY_READ``)."""
    for key in sorted(changes):
        plan, _why = classify_changes({key: changes[key]})
        if plan is not None and RENEWED_FAMILY_READ in plan.groups:
            return key
    return None


def without_groups(plan: LiveApplyPlan, groups: frozenset[str]) -> LiveApplyPlan | None:
    """``plan`` without ``groups`` (None: nothing is left to apply). The Visualizer look leaves go with
    ``VISUALIZER_LOOK``."""
    from dataclasses import replace

    kept = plan.groups - groups
    if not kept:
        return None
    return replace(plan, groups=frozenset(kept),
                   visualizer_leaves=plan.visualizer_leaves if VISUALIZER_LOOK in kept else frozenset())


def presented_value(key: str, baseline: Any, current: Any, held_groups: frozenset[str]) -> Any:
    """The stored value of ``key`` the display presents once every group except ``held_groups`` of the change
    ``baseline -> current`` is applied: ``current`` when nothing of the change is held, ``baseline`` for a held flat key,
    else ``baseline`` with every changed leaf that is not held taken from ``current`` (a new map; neither input is
    changed). When any leaf is held, inert leaves stay as ``baseline`` has them (they are left out of every
    comparison)."""
    flat = FLAT_APPEARANCE_KEYS.get(key)
    if flat is not None:                # a flat key is one group whatever its value (a pool map is not leaf-classified)
        return baseline if flat in held_groups else current
    leaves = _changed_leaves(key, baseline, current)
    if leaves is None:
        return current
    held = {leaf for leaf in leaves if _group_of_leaf(key, leaf) in held_groups}
    if not held:
        return current
    merged = dict(baseline)
    for leaf in leaves:
        if leaf in held:
            continue
        if leaf in current:
            merged[leaf] = current[leaf]
        else:
            merged.pop(leaf, None)
    return merged


def apply_live_appearance(manager: Any, plan: LiveApplyPlan, resume: Callable[[], Any], *,
                          renew: bool = False) -> str | None:
    """Apply ``plan`` to the kept generation ``manager``; None on success, else the reason it did not (the caller rebuilds).

    ``resume`` unparks the Visualizer: called once, after the scene, family, renewal and geometry entries and before
    ``finish_live_presence``, the overlays and the HUD (not at all when an earlier stage fails: the caller rebuilds).

    ``renew`` (the Settings exit, operator 6 Dec: "the gentle partial rebuild ... reinits everything but the compositor
    with a gentle fade in"; the close always passes it): every family instance and the Visualizer are replaced from the
    snapshot (``manager.renew_live_presentation``), so the plan's family restyle and ``RENEWED_GROUPS`` do not run (a
    fresh owner reads them from the store); the scene-level stages do. Without ``renew`` (the per-edit drains while
    Settings is open) the plan never carries ``HELD_FOR_CLOSE_GROUPS`` (held for the close), and a presence change blocks
    the per-edit path altogether (``engine.settings_live_edit``).
    """
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable

    if renew:
        plan = without_groups(plan, RENEWED_GROUPS) or LiveApplyPlan(frozenset(), frozenset(), ())
    stage = "start"
    try:
        stage = "snapshot"
        manager.replace_widgets_snapshots()
        if THEME in plan.groups:
            stage = "theme typography"
            manager.apply_live_theme_typography()
        if plan.restyles_scene:
            stage = "scene chrome"
            manager.apply_live_card_chrome()
        if STACKING in plan.groups:
            stage = "stacking"
            manager.apply_live_stacking()
        if INTERACTION in plan.groups:
            stage = "interaction mode"
            manager.apply_live_interaction_mode()
        if plan.restyles_families and not renew:
            stage = "families"
            if THEME in plan.groups:
                manager.apply_live_family_appearance(plan.target_family_ids, theme_changed=True)
            else:
                manager.apply_live_family_appearance(plan.target_family_ids)
        admitted = None
        if renew:
            stage = "presentation renewal"
            admitted = manager.renew_live_presentation()
        if GEOMETRY in plan.groups:
            stage = "retained geometry"
            geometry_admitted = (manager.apply_live_geometry(plan, renewed=True) if renew
                                 else manager.apply_live_geometry(plan))
            if geometry_admitted:
                admitted = tuple(dict.fromkeys((*(admitted or ()), *geometry_admitted)))
        stage = "unpark"
        resume()
        if admitted is not None:
            stage = "presence after the unpark"
            manager.finish_live_presence(admitted)
        if plan.groups & {VISUALIZER_HUD, THEME}:
            stage = "visualizer hud"
            manager.apply_live_expanded_overlays()
        if plan.groups & {HUD_INPUT, HUD_DIMMING, HUD_PIXEL_SHIFT, THEME}:
            stage = "hud presentation"
            manager.apply_live_hud_presentation(refresh_menus=HUD_DIMMING in plan.groups)
        if TRANSITION_MENU in plan.groups:
            stage = "transition menu"
            manager.apply_live_context_menus()
    except LiveApplyUnavailable as exc:
        return f"{stage}: {exc}"
    except Exception as exc:
        logger.debug("[SETTINGS_SESSION] Live appearance apply failed at %s", stage, exc_info=True)
        return f"{stage}: {type(exc).__name__}: {exc}"
    return None
