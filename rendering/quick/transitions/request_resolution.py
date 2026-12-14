"""Resolve one Settings-authored transition spec per accepted image batch."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
import hashlib
import random
from typing import Any, Protocol

from core.settings.capability_activation import (
    get_effective_random_pool,
    is_transition_activated,
    resolve_manual_transition_selection,
)
from core.settings.defaults import get_default_setting
from core.settings.settings_manager import SettingsManager
from rendering.transition_registry import (
    canonicalize_transition_name,
    get_transition_descriptor,
    is_transition_available_for_hw,
    resolve_backend_transition_name,
)

from ..image_state import PresentationImage
from rendering.transition_settings import BLOCK_SPIN_DIRECTIONS, require_transition_settings

from .parameter_resolution import (
    PARAMETERIZED_TRANSITION_IDS,
    RUN_SEED_FIELDS,
    SCENE_DETAIL_FIELD,
    redraw_run_seeds,
    resolve_block_spins_parameters,
    resolve_parameterized_phase_c_inputs,
)
from .state import (
    TransitionParameters,
    TransitionRequest,
    freeze_transition_parameters,
)


class _RandomSource(Protocol):
    def choice(self, values): ...
    def randint(self, a: int, b: int) -> int: ...
    def random(self) -> float: ...


@dataclass(frozen=True, slots=True)
class RandomTransitionSelection:
    """One engine-made Random pick shared by every display of an image batch.

    Session memory only: Random rotation never writes Settings.  ``direction``
    is the Slide/Wipe direction label chosen together with the transition;
    ``None`` means the authored section direction applies.
    """

    transition_name: str
    direction: str | None = None


#: The Crossfade the pause or the Expanded Visualizer's cover imposes is given a frame only once its blend has moved
#: half an 8-bit level (operator, 14 Dec: "lower their costs without making them jarring"). Every frame shown is then
#: within half a level of the frame the display's rate would draw, so it looks the same; a 6-9 s paused fade draws a
#: few hundred frames, not one per refresh. The clock and the cadence are untouched (the run's end is exact).
IMPOSED_CROSSFADE_FRAME_STEP = 1.0 / 510.0


@dataclass(frozen=True, slots=True)
class ResolvedQuickTransitionSpec:
    """Display-independent transition intent shared by one image batch; each display runs ``for_display``'s copy."""

    transition_id: str
    requested_name: str
    selected_from_random: bool
    duration_ms: int
    direction: object
    parameters: TransitionParameters
    frame_step: float = 0.0

    @property
    def has_run_seed(self) -> bool:
        parameters = dict(self.parameters)
        return any(name in parameters for name in RUN_SEED_FIELDS)

    def for_display(self, batch_seed: int, display_key: str) -> "ResolvedQuickTransitionSpec":
        """This batch's spec for one display: every run seed re-drawn from the batch seed and that display's stable
        identity (plan 1D.15), everything else shared. Reproducible: the same pair always gives the same spec."""

        redrawn = redraw_run_seeds(dict(self.parameters), random.Random(display_run_seed(batch_seed, display_key)))
        if redrawn is None:
            return self
        return replace(self, parameters=freeze_transition_parameters(redrawn))

    def as_crossfade(self) -> "ResolvedQuickTransitionSpec":
        """This batch's run as a Crossfade: the batch's own duration, requested name and Random record, no direction
        or effect parameters, given a frame each ``IMPOSED_CROSSFADE_FRAME_STEP`` of its blend. The run of the display
        under the Expanded Visualizer (plan 01 E0, option C) and of every display while paused (step 13.3)."""

        if (self.transition_id == "crossfade" and self.direction is None and not self.parameters
                and self.frame_step == IMPOSED_CROSSFADE_FRAME_STEP):
            return self
        return replace(self, transition_id="crossfade", direction=None, parameters=(),
                       frame_step=IMPOSED_CROSSFADE_FRAME_STEP)

    def build_request(
        self,
        *,
        runtime_generation: int,
        source_image: PresentationImage,
        destination_image: PresentationImage,
    ) -> TransitionRequest:
        return TransitionRequest(
            runtime_generation=int(runtime_generation),
            transition_id=self.transition_id,
            requested_name=self.requested_name,
            selected_from_random=self.selected_from_random,
            duration_ms=self.duration_ms,
            direction=self.direction,
            parameters=self.parameters,
            source_image=source_image,
            destination_image=destination_image,
            frame_step=self.frame_step,
        )


def display_run_seed(batch_seed: int, display_key: str) -> int:
    """One display's run seed for one batch: a stable hash of the batch seed and the display's identity key.

    The key is the display's ``screen_key`` (``get_screen_signature``, the identity display moves bind to), never its
    index, so a display move or a changed screen order keeps each monitor's own sequence. Hashed, not ``hash()``ed, so
    it is the same in every process.
    """

    key = str(display_key or "")
    if not key:
        raise ValueError("display_run_seed needs a display identity key")
    digest = hashlib.blake2b(f"{int(batch_seed)}|{key}".encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _section(
    transitions: Mapping[str, Any],
    defaults: Mapping[str, Any],
    name: str,
) -> dict[str, Any]:
    """Overlay persisted section values on the required canonical section.

    Explicit ``None`` is malformed for every persisted transition parameter
    section currently in schema, so it repairs to the canonical leaf instead of
    becoming a renderer-side fallback value.
    """

    canonical = defaults.get(name)
    if not isinstance(canonical, Mapping):
        raise KeyError(f"canonical transition defaults missing section {name!r}")
    merged = dict(canonical)
    persisted = transitions.get(name)
    if isinstance(persisted, Mapping):
        merged.update({key: value for key, value in persisted.items() if value is not None})
    return merged


def resolve_quick_transition_spec(
    settings_manager: object | None,
    *,
    random_selection: RandomTransitionSelection | None = None,
    random_source: _RandomSource | None = None,
) -> ResolvedQuickTransitionSpec | None:
    """Resolve the canonical current transition once for all selected displays.

    A Random choice must already have been made by the engine and handed over as
    ``random_selection``. A missing, stale, deactivated, out-of-pool or
    hardware-invalid choice fails closed; this resolver never silently broadens
    the saved pool.
    """

    rng = random_source if random_source is not None else random
    defaults = _mapping(get_default_setting("transitions", missing=None))
    canonical_type = defaults.get("type")
    canonical_random = defaults.get("random_always")
    canonical_hw = get_default_setting("display.hw_accel", missing=None)
    if not isinstance(canonical_type, str) or not canonical_type:
        raise KeyError("canonical transition defaults missing type")
    if not isinstance(canonical_random, bool):
        raise KeyError("canonical transition defaults missing random_always")
    if not isinstance(canonical_hw, bool):
        raise KeyError("canonical display defaults missing hw_accel")
    raw = (
        settings_manager.get("transitions")
        if settings_manager is not None
        else {}
    )
    transitions = _mapping(raw)
    if settings_manager is not None:
        # The run's 3D Detail tier, resolved once from the 3D Settings.
        from core.settings.scene3d_quality import read_scene3d_section, resolve_scene3d_tier
        from rendering.quick.bootstrap import last_validated_gpu

        transitions = {**transitions, SCENE_DETAIL_FIELD: resolve_scene3d_tier(
            read_scene3d_section(settings_manager.get), "transitions", gpu=last_validated_gpu())}
    requested_name = canonicalize_transition_name(
        transitions.get("type", canonical_type),
        fallback=canonicalize_transition_name(canonical_type, fallback=""),
    )
    if not requested_name:
        raise ValueError(f"canonical transition type is invalid: {canonical_type!r}")
    random_enabled = SettingsManager.to_bool(
        transitions.get("random_always", canonical_random),
        canonical_random,
    )
    random_direction: str | None = None
    if random_enabled:
        if random_selection is None:
            return None
        selected_name = canonicalize_transition_name(
            random_selection.transition_name,
            fallback="",
        )
        if not selected_name:
            return None
        random_direction = random_selection.direction
        hw_enabled = (
            settings_manager.get_bool("display.hw_accel")
            if settings_manager is not None
            else canonical_hw
        )
        if (
            selected_name not in get_effective_random_pool(transitions)
            or not is_transition_activated(transitions, selected_name)
            or not is_transition_available_for_hw(selected_name, hw_enabled)
        ):
            return None
    else:
        selected_name = resolve_manual_transition_selection(
            transitions,
            requested_name,
        )
    # D10 point 2: a transition without a renderer on this backend runs as
    # Crossfade (its own duration and parameters); on OpenGL every one has one.
    selected_name = resolve_backend_transition_name(selected_name)

    descriptor = get_transition_descriptor(selected_name)
    if descriptor is None:
        raise ValueError(f"unknown resolved transition: {selected_name!r}")
    canonical_durations = defaults.get("durations")
    if not isinstance(canonical_durations, Mapping):
        raise KeyError("canonical transition defaults missing durations")
    if descriptor.setting_name not in canonical_durations:
        raise KeyError(
            f"canonical transition defaults missing duration for {descriptor.setting_name!r}"
        )
    persisted_durations = _mapping(transitions.get("durations"))
    duration_raw = persisted_durations.get(
        descriptor.setting_name,
        canonical_durations[descriptor.setting_name],
    )
    if duration_raw is None:
        duration_raw = canonical_durations[descriptor.setting_name]
    duration_ms = int(duration_raw)
    if duration_ms <= 0:
        raise ValueError("resolved transition duration must be positive")

    transition_id = descriptor.stable_id
    direction: object = None
    parameters: Mapping[str, object] = {}
    if transition_id in PARAMETERIZED_TRANSITION_IDS:
        resolved = resolve_parameterized_phase_c_inputs(
            transition_id,
            transitions,
            random_source=rng,
        )
        direction = resolved.direction
        parameters = resolved.parameter_dict()
    elif transition_id == "slide":
        spec = require_transition_settings("slide")
        cfg = _section(transitions, defaults, "slide")
        direction = spec.directions.resolve(
            random_direction if random_direction is not None else cfg.get("direction"), rng)
        motion_style = cfg["motion_style"]
        styles = spec.control("motion_style").choices
        if not isinstance(motion_style, str) or motion_style not in styles:
            canonical_slide = _section({}, defaults, "slide")
            motion_style = canonical_slide["motion_style"]
        if not isinstance(motion_style, str) or motion_style not in styles:
            raise ValueError(f"invalid canonical Slide motion style: {motion_style!r}")
        parameters = {"motion_style": motion_style}
    elif transition_id == "wipe":
        cfg = _section(transitions, defaults, "wipe")
        direction = require_transition_settings("wipe").directions.resolve(
            random_direction if random_direction is not None else cfg.get("direction"), rng)
    elif transition_id == "block_spins":
        section_name = descriptor.settings_section
        cfg = _section(transitions, defaults, section_name)
        direction = BLOCK_SPIN_DIRECTIONS.resolve(cfg.get("direction"), rng)
        parameters = resolve_block_spins_parameters(transitions, cfg, _section({}, defaults, section_name))

    return ResolvedQuickTransitionSpec(
        transition_id=transition_id,
        requested_name=requested_name,
        selected_from_random=random_enabled,
        duration_ms=duration_ms,
        direction=direction,
        parameters=freeze_transition_parameters(parameters),
    )


__all__ = [
    "RandomTransitionSelection",
    "ResolvedQuickTransitionSpec",
    "display_run_seed",
    "resolve_quick_transition_spec",
]
