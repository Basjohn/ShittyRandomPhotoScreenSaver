"""Immutable transition requests and render-thread sampling state."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum
import math
from typing import TypeAlias

from core.animation.easing import ease
from core.animation.types import EasingCurve
from rendering.transition_registry import (
    get_transition_descriptor_for_runtime_identity,
)
from ..image_state import PresentationImage


TransitionValue: TypeAlias = (
    None | bool | int | float | str | tuple["TransitionValue", ...]
)
TransitionParameters: TypeAlias = tuple[tuple[str, TransitionValue], ...]


def _freeze_value(value: object) -> TransitionValue:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("transition parameter floats must be finite")
        return value
    if isinstance(value, Enum):
        return _freeze_value(value.value)
    if isinstance(value, Mapping):
        return tuple(
            (str(key), _freeze_value(item))
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        )
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_value(item) for item in value)
    raise TypeError(
        f"unsupported transition parameter value: {type(value).__name__}"
    )


def freeze_transition_parameters(
    parameters: Mapping[str, object] | Iterable[tuple[str, object]] | None,
) -> TransitionParameters:
    """Deep-freeze authored renderer parameters into deterministic key order."""

    if parameters is None:
        return ()
    items = parameters.items() if isinstance(parameters, Mapping) else parameters
    frozen: dict[str, TransitionValue] = {}
    for raw_name, value in items:
        name = str(raw_name).strip()
        if not name:
            raise ValueError("transition parameter names must not be empty")
        if name in frozen:
            raise ValueError(f"duplicate transition parameter: {name}")
        frozen[name] = _freeze_value(value)
    return tuple(sorted(frozen.items()))


@dataclass(frozen=True, slots=True)
class TransitionRequest:
    """Fully resolved transition intent with no presentation-object references."""

    runtime_generation: int
    transition_id: str
    requested_name: str
    selected_from_random: bool
    duration_ms: int
    direction: TransitionValue
    parameters: TransitionParameters
    source_image: PresentationImage
    destination_image: PresentationImage
    # The least eased progress between two frames given to the run; 0 gives every frame. Only the Crossfade the pause
    # or the cover imposes sets it (``IMPOSED_CROSSFADE_FRAME_STEP``): a frame its blend moved less would look the same.
    frame_step: float = 0.0
    easing_curve: EasingCurve = field(init=False)

    def __post_init__(self) -> None:
        generation = int(self.runtime_generation)
        if generation < 0:
            raise ValueError("runtime generation must be non-negative")
        descriptor = get_transition_descriptor_for_runtime_identity(
            self.transition_id
        )
        if descriptor is None:
            raise ValueError(f"unknown canonical transition: {self.transition_id!r}")
        duration_ms = int(self.duration_ms)
        if duration_ms <= 0:
            raise ValueError("transition duration must be positive")
        if not isinstance(self.source_image, PresentationImage) or not isinstance(
            self.destination_image,
            PresentationImage,
        ):
            raise TypeError("transition images must be immutable PresentationImage values")

        object.__setattr__(self, "runtime_generation", generation)
        object.__setattr__(self, "transition_id", descriptor.stable_id)
        object.__setattr__(
            self,
            "requested_name",
            str(self.requested_name or descriptor.setting_name),
        )
        object.__setattr__(self, "duration_ms", duration_ms)
        frame_step = float(self.frame_step)
        if not 0.0 <= frame_step < 1.0:
            raise ValueError("transition frame step must be in [0, 1)")
        object.__setattr__(self, "frame_step", frame_step)
        object.__setattr__(
            self,
            "selected_from_random",
            bool(self.selected_from_random),
        )
        object.__setattr__(self, "easing_curve", descriptor.easing_curve)
        object.__setattr__(self, "direction", _freeze_value(self.direction))
        object.__setattr__(
            self,
            "parameters",
            freeze_transition_parameters(self.parameters),
        )

    @property
    def source_image_identity(self) -> str:
        return self.source_image.identity

    @property
    def destination_image_identity(self) -> str:
        return self.destination_image.identity

    @property
    def setting_name(self) -> str:
        descriptor = get_transition_descriptor_for_runtime_identity(
            self.transition_id
        )
        if descriptor is None:  # pragma: no cover - fenced during construction
            raise RuntimeError(f"transition registry lost {self.transition_id!r}")
        return descriptor.setting_name

    @property
    def include_in_cycle(self) -> bool:
        descriptor = get_transition_descriptor_for_runtime_identity(
            self.transition_id
        )
        if descriptor is None:  # pragma: no cover - fenced during construction
            raise RuntimeError(f"transition registry lost {self.transition_id!r}")
        return bool(descriptor.include_in_cycle)

    def parameter_dict(self) -> dict[str, TransitionValue]:
        return dict(self.parameters)


#: Where in its course a run is first seen: one millisecond in. At exactly 0 the renderers draw the plain old picture,
#: so a run held there would never give the program it waits for.
FIRST_PLACE_NS = 1_000_000


@dataclass(frozen=True, slots=True)
class TransitionSample:
    run_id: int
    runtime_generation: int
    linear_progress: float
    eased_progress: float
    complete: bool


@dataclass(frozen=True, slots=True)
class TransitionRun:
    """One immutable, generation-fenced monotonic transition timeline.

    ``waiting``: nothing of the run was drawn yet. Until its first frame is, it stands at its first place
    (``FIRST_PLACE_NS``) whatever the clock says, and it is never complete; ``begin`` then puts that frame there and
    the end the whole duration after it. A course that ran while its program was still made would be joined late."""

    run_id: int
    request: TransitionRequest
    start_ns: int
    end_ns: int
    waiting: bool = False

    def __post_init__(self) -> None:
        run_id = int(self.run_id)
        start_ns = int(self.start_ns)
        end_ns = int(self.end_ns)
        if run_id <= 0:
            raise ValueError("transition run id must be positive")
        if start_ns < 0 or end_ns <= start_ns:
            raise ValueError("transition run deadline must follow its start")
        expected_end = start_ns + (self.request.duration_ms * 1_000_000)
        if end_ns != expected_end:
            raise ValueError(
                f"transition run deadline mismatch: {end_ns} != {expected_end}"
            )
        object.__setattr__(self, "run_id", run_id)
        object.__setattr__(self, "start_ns", start_ns)
        object.__setattr__(self, "end_ns", end_ns)
        object.__setattr__(self, "waiting", bool(self.waiting))

    @classmethod
    def start(
        cls,
        *,
        run_id: int,
        request: TransitionRequest,
        start_ns: int,
        waiting: bool = False,
    ) -> "TransitionRun":
        start = int(start_ns)
        return cls(
            run_id=run_id,
            request=request,
            start_ns=start,
            end_ns=start + (request.duration_ms * 1_000_000),
            waiting=waiting,
        )

    @property
    def first_place_ns(self) -> int:
        """How far into its course the run is first seen (never past the middle of a very short one)."""
        return min(FIRST_PLACE_NS, (self.end_ns - self.start_ns) // 2)

    def begin(self, first_frame_ns: int) -> "TransitionRun":
        """This run once its first frame was drawn, given at ``first_frame_ns``: that frame's place is the first place,
        and the run ends its whole duration after it."""
        return TransitionRun.start(
            run_id=self.run_id,
            request=self.request,
            start_ns=max(0, int(first_frame_ns) - self.first_place_ns),
        )

    def begun_from(self, earlier: "TransitionRun | None") -> bool:
        """Whether this is ``earlier``, which waited for its first frame, once it had begun."""
        return (earlier is not None and earlier.waiting and not self.waiting and self.run_id == earlier.run_id
                and self.request is earlier.request)

    def sample(self, now_ns: int) -> TransitionSample:
        now = self.start_ns + self.first_place_ns if self.waiting else int(now_ns)
        duration_ns = self.end_ns - self.start_ns
        linear = max(0.0, min(1.0, (now - self.start_ns) / duration_ns))
        return TransitionSample(
            run_id=self.run_id,
            runtime_generation=self.request.runtime_generation,
            linear_progress=linear,
            eased_progress=float(ease(linear, self.request.easing_curve)),
            complete=now >= self.end_ns,
        )


class TransitionOutcome(str, Enum):
    COMPLETED = "completed"
    CANCELLED_TO_DESTINATION = "cancelled-to-destination"


@dataclass(frozen=True, slots=True)
class TransitionCompletion:
    """Exactly-once destination-finalization record for one run."""

    run_id: int
    runtime_generation: int
    outcome: TransitionOutcome
    destination_image_identity: str
    finalized_at_ns: int
    reason: str
