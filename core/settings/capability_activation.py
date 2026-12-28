"""Application-level capability activation authority.

"Activated" is a distinct authority from a widget instance's ordinary
``enabled`` checkbox or a transition's random-pool membership. It answers a
coarser question: *may this capability's implementation resolve/run at all?*

The canonical persisted schema lives in ``core/settings/default_settings.py``:

- ``widgets.family_activation.<family_id>`` — per widget family;
- ``transitions.activation.<setting_name>`` — per canonical transition.

This module is the presentation-neutral read/write authority over that schema.
It imports no QWidget/Quick/provider/renderer code, so Settings and the runtime
can consult activation cheaply. Missing persisted members resolve through the
canonical defaults contract; call sites never invent an independent activation
or pool default.

Current ownership is summarized in ``Docs/Contracts.md`` and ``Spec.md``.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping

from core.settings.default_contract import require_canonical_default
from core.settings.normalization import normalize_bool
from core.settings.stored_values import thaw
from rendering.transition_registry import (
    canonicalize_transition_name,
    get_transition_setting_names,
    is_transition_available,
)
from core.settings.widget_family_catalog import (
    get_family_id_for_widget,
    get_widget_family_descriptor,
    get_widget_family_descriptors,
)

WIDGET_FAMILY_ACTIVATION_KEY = "family_activation"
TRANSITION_ACTIVATION_KEY = "activation"
TRANSITION_POOL_KEY = "pool"
TRANSITION_RANDOM_MODE_KEY = "random_always"
TRANSITION_MANUAL_TYPE_KEY = "type"

# The deterministic transition the runtime recovers to when a persisted state is
# malformed (zero activated transitions). Reactivating it is an explicit canonical
# state repair (see ``normalize_transition_capability_state``), never a hidden
# renderer/factory bypass that runs a deactivated transition.
DEFAULT_RECOVERY_TRANSITION = "Crossfade"


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


# --- Widget families -------------------------------------------------------


def is_widget_family_activated(
    widgets_config: Mapping[str, Any] | None,
    family_id: str,
) -> bool:
    """Return whether a widget family capability is activated.

    Unknown families remain admitted for compatibility; known absent state
    resolves through canonical defaults.
    """

    if not isinstance(family_id, str) or not family_id:
        return True
    if get_widget_family_descriptor(family_id) is None:
        return True
    activation = _as_mapping(_as_mapping(widgets_config).get(WIDGET_FAMILY_ACTIVATION_KEY))
    canonical_default = bool(
        require_canonical_default(f"widgets.{WIDGET_FAMILY_ACTIVATION_KEY}.{family_id}")
    )
    value = activation.get(family_id, canonical_default)
    return bool(value)


def is_widget_activated(
    widgets_config: Mapping[str, Any] | None,
    widget_id: str,
) -> bool:
    """Return whether the family that owns ``widget_id`` is activated.

    Widgets with no owning capability family return activated (True).
    """

    family_id = get_family_id_for_widget(widget_id)
    if family_id is None:
        return True
    return is_widget_family_activated(widgets_config, family_id)


def is_widget_family_dependency_satisfied(
    widgets_config: Mapping[str, Any] | None,
    family_id: str,
) -> bool:
    """Return whether every required family for ``family_id`` is activated."""

    descriptor = get_widget_family_descriptor(family_id)
    if descriptor is None:
        return True
    return all(
        is_widget_family_activated(widgets_config, required)
        for required in descriptor.required_family_ids
    )


def is_widget_family_effective(
    widgets_config: Mapping[str, Any] | None,
    family_id: str,
) -> bool:
    """Return whether a family is activated AND its dependencies are satisfied."""

    return (
        is_widget_family_activated(widgets_config, family_id)
        and is_widget_family_dependency_satisfied(widgets_config, family_id)
    )


def normalize_widget_capability_state(widgets_config: Mapping[str, Any]) -> Dict[str, Any] | None:
    """The widgets config with the capability dependencies enforced, or None when it already holds them.

    The single neutral dependency authority: a family whose required families are not all activated is forced off
    (e.g. ``media=False`` forces ``visualizers=False``). Never activates a dependency implicitly. It never changes its
    argument (a stored value is read-only, settings proposal 3): a repair is a new top level with a new activation map,
    every other section shared; callers persist what it returns.
    """

    if not isinstance(widgets_config, Mapping):
        return None
    repaired: Dict[str, Any] | None = None
    current: Mapping[str, Any] = widgets_config
    # Iterate to a fixed point so transitive dependencies settle.
    for _ in range(len(get_widget_family_descriptors()) + 1):
        pass_changed = False
        for descriptor in get_widget_family_descriptors():
            if not descriptor.required_family_ids:
                continue
            if not is_widget_family_activated(current, descriptor.family_id):
                continue
            if not is_widget_family_dependency_satisfied(current, descriptor.family_id):
                current = repaired = set_widget_family_activated(current, descriptor.family_id, False)
                pass_changed = True
        if not pass_changed:
            break
    return repaired


def set_widget_family_activated(
    widgets_config: Mapping[str, Any],
    family_id: str,
    activated: bool,
) -> Dict[str, Any]:
    """The widgets config with one family's activation flag set: a new top level with a new activation map (every other
    section shared), never a change of its argument. An unknown family returns a top level equal to the argument."""

    config = dict(widgets_config) if isinstance(widgets_config, Mapping) else {}
    if get_widget_family_descriptor(family_id) is None:
        return config
    activation = config.get(WIDGET_FAMILY_ACTIVATION_KEY)
    activation = dict(activation) if isinstance(activation, Mapping) else {}
    activation[family_id] = bool(activated)
    config[WIDGET_FAMILY_ACTIVATION_KEY] = activation
    return config


# --- Is this widget on -----------------------------------------------------


def _switch_setting(widget_id: str) -> tuple[str, str]:
    """Where a widget's own switch is stored: ``(section, leaf)``. Two members of Media are leaves of its section."""
    if widget_id in ("spotify_volume", "mute_button"):
        return "media", f"{widget_id}_enabled"
    return widget_id, "enabled"


def _switched_on(widgets_config: Mapping[str, Any] | None, section: str, leaf: str) -> bool:
    default = bool(require_canonical_default(f"widgets.{section}.{leaf}"))
    return normalize_bool(_as_mapping(_as_mapping(widgets_config).get(section)).get(leaf), default)


def _shared_switch_section(widget_id: str) -> str | None:
    family = get_widget_family_descriptor(get_family_id_for_widget(widget_id) or "")
    return family.shared_switch_section if family is not None else None


def is_widget_switched_on(widgets_config: Mapping[str, Any] | None, widget_id: str) -> bool:
    """Whether a widget is on: by its own switch and, where its family has one, by its family's (the Steam switch).

    The one owner of that question, for the ``widgets`` root and for a stored layout's sections alike. What is missing
    is the canonical default. Whether the family is activated at all is ``is_widget_family_effective``, whether there is
    anything to show ``is_widget_shown``."""
    shared = _shared_switch_section(widget_id)
    return (_switched_on(widgets_config, *_switch_setting(widget_id))
            and (shared is None or _switched_on(widgets_config, shared, "enabled")))


def is_widget_shown(widgets_config: Mapping[str, Any] | None, widget_id: str) -> bool:
    """Whether a widget is on and has what its card needs: a feed without an address or a publisher would be a dead card,
    so it is not shown, starts nothing and takes no room. Not to be asked of a stored layout, which holds no address."""
    if not is_widget_switched_on(widgets_config, widget_id):
        return False
    if get_family_id_for_widget(widget_id) != "feeds":
        return True
    from core.feeds.config import feed_widget_config

    return feed_widget_config(widget_id, _as_mapping(widgets_config).get(widget_id)).configured


def set_widget_switched_on(widgets_config: Mapping[str, Any], widget_id: str, enabled: bool) -> Dict[str, Any]:
    """The widgets config with one widget on or off and every other widget as it was seen, never a change of its argument.

    A widget goes on together with its family's switch; the members that switch was hiding go off by their own."""
    config = dict(widgets_config)

    def write(section: str, leaf: str, value: bool) -> None:
        config[section] = {**_as_mapping(config.get(section)), leaf: value}

    shared = _shared_switch_section(widget_id)
    if enabled and shared is not None and not _switched_on(config, shared, "enabled"):
        for member in get_widget_family_descriptor(get_family_id_for_widget(widget_id)).member_widget_ids:
            if _switched_on(config, *_switch_setting(member)):
                write(*_switch_setting(member), False)
        write(shared, "enabled", True)
    write(*_switch_setting(widget_id), bool(enabled))
    return config


# --- Transitions -----------------------------------------------------------


def is_transition_activated(
    transitions_config: Mapping[str, Any] | None,
    transition_name: str,
) -> bool:
    """Return whether a transition capability is activated.

    Accepts canonical setting names, stable ids, and legacy aliases. Unknown
    names remain admitted for compatibility; known absent state resolves through
    canonical defaults.
    """

    canonical = canonicalize_transition_name(transition_name, fallback="")
    if not canonical or canonical == "Random":
        return True
    if not is_transition_available(canonical):
        return False
    activation = _as_mapping(_as_mapping(transitions_config).get(TRANSITION_ACTIVATION_KEY))
    canonical_default = bool(
        require_canonical_default(f"transitions.{TRANSITION_ACTIVATION_KEY}.{canonical}")
    )
    return bool(activation.get(canonical, canonical_default))


def set_transition_activated(
    transitions_config: Mapping[str, Any],
    transition_name: str,
    activated: bool,
) -> Dict[str, Any]:
    """The transitions config with one activation flag set: a new top level with a new activation map, never a change
    of its argument (settings proposal 3). Random or an unknown name returns a top level equal to the argument."""

    config = dict(transitions_config) if isinstance(transitions_config, Mapping) else {}
    canonical = canonicalize_transition_name(transition_name, fallback="")
    if not canonical or canonical == "Random":
        return config
    activation = config.get(TRANSITION_ACTIVATION_KEY)
    activation = dict(activation) if isinstance(activation, Mapping) else {}
    activation[canonical] = bool(activated)
    config[TRANSITION_ACTIVATION_KEY] = activation
    return config


def get_activated_transition_names(
    transitions_config: Mapping[str, Any] | None,
) -> tuple[str, ...]:
    """Return canonical transition names that are currently activated."""

    return tuple(
        name
        for name in get_transition_setting_names()
        if is_transition_activated(transitions_config, name)
    )


def get_default_activated_transition(
    transitions_config: Mapping[str, Any] | None,
) -> str:
    """Return a deterministic activated transition to fall back to.

    Prefers Crossfade when activated (the historical safe default), else the
    first activated transition in canonical registry order, else Crossfade as a
    last resort so callers always receive a concrete name.
    """

    if is_transition_activated(transitions_config, "Crossfade"):
        return "Crossfade"
    for name in get_activated_transition_names(transitions_config):
        return name
    return "Crossfade"


def resolve_manual_transition_selection(
    transitions_config: Mapping[str, Any] | None,
    requested: str,
) -> str:
    """Return the canonical manual transition to use, honoring activation.

    A deactivated transition is excluded from explicit runtime selection, so a
    request for one resolves to the deterministic activated fallback. A request
    for an activated transition is returned canonicalized unchanged.
    """

    canonical = canonicalize_transition_name(requested, fallback="")
    if not canonical or canonical == "Random":
        return canonical or "Random"
    if is_transition_activated(transitions_config, canonical):
        return canonical
    return get_default_activated_transition(transitions_config)


def get_effective_random_pool(
    transitions_config: Mapping[str, Any] | None,
) -> tuple[str, ...]:
    """Return the effective random pool: activated ids ∩ saved pool members.

    Pool membership preference is preserved for deactivated transitions (so a
    later reactivation restores the user's choice), but the effective pool a
    runtime may draw from always filters by activation.
    """

    pool = _as_mapping(_as_mapping(transitions_config).get(TRANSITION_POOL_KEY))
    return tuple(
        name
        for name in get_activated_transition_names(transitions_config)
        if bool(
            pool.get(
                name,
                bool(require_canonical_default(f"transitions.{TRANSITION_POOL_KEY}.{name}")),
            )
        )
    )


def ensure_recovery_transition_activated(transitions_config: Mapping[str, Any]) -> Dict[str, Any] | None:
    """Guarantee the deterministic recovery transition (Crossfade) is activated.

    This is the explicit canonical state-repair a runtime admission seam performs
    when hardware filtering has left no activated candidate at all: rather than
    silently executing a deactivated Crossfade, the seam reactivates it in
    canonical settings state (persisting what this returns) and then admits
    it normally. Returns the repaired config, or None when no repair was needed; its argument is never changed.
    """

    if not isinstance(transitions_config, Mapping):
        return None
    if is_transition_activated(transitions_config, DEFAULT_RECOVERY_TRANSITION):
        return None
    return set_transition_activated(transitions_config, DEFAULT_RECOVERY_TRANSITION, True)


def normalize_transition_capability_state(transitions_config: Mapping[str, Any]) -> Dict[str, Any] | None:
    """The transitions config with the capability invariants enforced, or None when it already holds them.

    This is the ONE canonical normalization authority for transition activation,
    consumed consistently by E2 SETUP, engine Random preparation, the transition
    factory admission boundary, and C-key cycling. It enforces:

    1. **At least one activated transition.** Malformed/legacy all-false state
       reactivates the deterministic recovery transition (Crossfade). This is an
       explicit, persistable state repair — callers persist what this returns
       — not a hidden bypass that runs a deactivated transition.
    2. **Legacy ``type="Random"`` is not a second Random authority (E2.6).** The
       single random-mode authority is ``random_always``. A persisted manual
       ``type`` of ``"Random"`` is converted to ``random_always=True`` plus a
       concrete activated manual ``type``, so the runtime never treats the manual
       type string itself as a random trigger.
    3. **Random mode is never effective with an empty effective pool.** If Random
       is on but ``activated ∩ pool`` is empty, Random is turned off and a
       deterministic activated manual selection is persisted. Saved pool
       membership is preserved (never erased), so reactivating transitions
       restores the user's prior pool choice.

    Returns the repaired config (a plain copy of its argument, which is never changed: a stored value is read-only,
    settings proposal 3), or None when nothing needed repair. Hardware availability is intentionally
    NOT considered here (it is a rendering-side concern applied at the seams);
    this authority only reconciles activation and pool semantics.
    """

    if not isinstance(transitions_config, Mapping):
        return None
    transitions_config = thaw(transitions_config)    # the repairs below edit this copy only

    changed = False

    # Registry/default authority is also the retirement boundary. Persisted keys
    # for capabilities that no longer exist must not survive indefinitely or
    # become eligible again through a stale manual/random choice. Keep only the
    # canonical root and canonical transition names, plus the two runtime-owned
    # random bookkeeping leaves that are deliberately outside product defaults.
    canonical_root = require_canonical_default("transitions")
    if isinstance(canonical_root, Mapping):
        allowed_root = set(canonical_root) | {"random_choice", "last_random_choice"}
        for key in tuple(transitions_config):
            if key not in allowed_root:
                transitions_config.pop(key, None)
                changed = True

    canonical_names = set(get_transition_setting_names())
    for mapping_key in (TRANSITION_ACTIVATION_KEY, TRANSITION_POOL_KEY, "durations"):
        mapping = transitions_config.get(mapping_key)
        if not isinstance(mapping, dict):
            continue
        for key in tuple(mapping):
            if key not in canonical_names:
                mapping.pop(key, None)
                changed = True

    for transient_key in ("random_choice", "last_random_choice"):
        choice = transitions_config.get(transient_key)
        if choice is not None and not canonicalize_transition_name(choice, fallback=""):
            transitions_config.pop(transient_key, None)
            changed = True

    raw_manual = transitions_config.get(TRANSITION_MANUAL_TYPE_KEY)
    if raw_manual is not None and not canonicalize_transition_name(raw_manual, fallback=""):
        transitions_config[TRANSITION_MANUAL_TYPE_KEY] = (
            get_default_activated_transition(transitions_config)
        )
        changed = True

    # Invariant 1: at least one activated transition.
    if not get_activated_transition_names(transitions_config):
        transitions_config = set_transition_activated(transitions_config, DEFAULT_RECOVERY_TRANSITION, True)
        changed = True

    # Invariant 2 (E2.6): legacy type="Random" -> single random_always authority
    # plus a concrete activated manual type.
    manual_type = transitions_config.get(TRANSITION_MANUAL_TYPE_KEY)
    if canonicalize_transition_name(manual_type, fallback="") == "Random":
        transitions_config[TRANSITION_RANDOM_MODE_KEY] = True
        transitions_config[TRANSITION_MANUAL_TYPE_KEY] = (
            get_default_activated_transition(transitions_config)
        )
        changed = True

    # Invariant 2b: the concrete manual type must itself be activated. A manual
    # transition that was deactivated resolves to a deterministic activated
    # replacement (never left pointing at a deactivated transition).
    canonical_manual = canonicalize_transition_name(
        transitions_config.get(TRANSITION_MANUAL_TYPE_KEY), fallback=""
    )
    if (
        canonical_manual
        and canonical_manual != "Random"
        and not is_transition_activated(transitions_config, canonical_manual)
    ):
        transitions_config[TRANSITION_MANUAL_TYPE_KEY] = (
            get_default_activated_transition(transitions_config)
        )
        changed = True

    # Invariant 3: Random not effective with an empty effective pool.
    random_default = bool(
        require_canonical_default(f"transitions.{TRANSITION_RANDOM_MODE_KEY}")
    )
    if bool(transitions_config.get(TRANSITION_RANDOM_MODE_KEY, random_default)):
        if not get_effective_random_pool(transitions_config):
            transitions_config[TRANSITION_RANDOM_MODE_KEY] = False
            transitions_config[TRANSITION_MANUAL_TYPE_KEY] = (
                get_default_activated_transition(transitions_config)
            )
            changed = True

    return transitions_config if changed else None


def apply_transition_menu_selection(
    transitions_config: Mapping[str, Any],
    selection: str,
) -> Dict[str, Any] | None:
    """The transitions config with one admitted context-menu transition choice applied, or None when it is refused;
    its argument is never changed (settings proposal 3).

    This is the presentation-neutral edit used by the retained Quick menu.
    Unknown or deactivated concrete choices
    fail closed without changing Settings. Random remains the single
    ``random_always`` authority and never preserves a stale prepared choice.
    """

    if not isinstance(transitions_config, Mapping):
        return None
    transitions_config = thaw(transitions_config)
    selected = str(selection or "").strip()
    if selected == "Random":
        transitions_config[TRANSITION_RANDOM_MODE_KEY] = True
    else:
        canonical = canonicalize_transition_name(selected, fallback="")
        if (
            not canonical
            or canonical == "Random"
            or not is_transition_activated(transitions_config, canonical)
        ):
            return None
        transitions_config[TRANSITION_MANUAL_TYPE_KEY] = canonical
        transitions_config[TRANSITION_RANDOM_MODE_KEY] = False

    transitions_config.pop("random_choice", None)
    transitions_config.pop("last_random_choice", None)
    return normalize_transition_capability_state(transitions_config) or transitions_config
