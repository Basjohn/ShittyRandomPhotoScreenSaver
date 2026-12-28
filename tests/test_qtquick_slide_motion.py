"""Focused contracts for Slide's frozen bounded motion styles."""

from __future__ import annotations

import math
import numpy as np
import pytest
from PIL import Image

from core.settings.default_contract import require_canonical_default
from rendering.quick.transitions.request_resolution import resolve_quick_transition_spec
from tools.native_transition_capture import NativeTransitionCapture
from rendering.quick.transitions.implementations.slide import _slide_direction_vector, _slide_motion_style


def _slide_elastic_arrival(canonical_time: float) -> float:
    """Continuous travel and settlement with exact endpoints and C2 joins."""

    t = max(0.0, min(1.0, float(canonical_time)))
    if t == 0.0 or t == 1.0:
        return t
    if t < 0.78:
        start, end, q = 0.0, 1.018, t / 0.78
    elif t < 0.90:
        start, end, q = 1.018, 0.995, (t - 0.78) / 0.12
    else:
        start, end, q = 0.995, 1.0, (t - 0.90) / 0.10
    blend = q*q*q*(q*(6.0*q - 15.0) + 10.0)
    return start + (end - start) * blend


def _slide_perspective_card_uv(
    local_uv: tuple[float, float], direction: object, progress: float,
    logical_size: tuple[float, float],
) -> tuple[float, float]:
    """CPU reference for Perspective Push's aspect-correct ray/plane mapping."""

    x, y = (float(value) for value in local_uv)
    width, height = (float(value) for value in logical_size)
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0) or width <= 0.0 or height <= 0.0:
        raise ValueError("Perspective Push requires normalized UVs and positive size")
    dx, dy = _slide_direction_vector(direction)
    t = max(0.0, min(1.0, float(progress)))
    envelope = math.sin(math.pi * t) ** 2
    aspect = width / height
    ray_origin = (0.0, 0.0, 2.4)
    ray_direction = _normalize3(((x - 0.5) * 2.0 * aspect, (y - 0.5) * 2.0, -2.4))
    physical_direction = _normalize2((dx * aspect, dy))
    card_center = (-physical_direction[0] * 0.25 * envelope, -physical_direction[1] * 0.25 * envelope, -0.10 * envelope)
    axis = (0.0, 1.0, 0.0) if dx else (1.0, 0.0, 0.0)
    normal = _rodrigues((0.0, 0.0, 1.0), axis, 0.32 * envelope * (dx + dy))
    distance = _dot3(_subtract3(card_center, ray_origin), normal) / _dot3(ray_direction, normal)
    hit = _add3(ray_origin, _scale3(ray_direction, distance))
    tangent = _normalize3(_cross3(axis, normal) if dx else _cross3(normal, axis))
    relative = _subtract3(hit, card_center)
    card = (
        (_dot3(relative, tangent), _dot3(relative, axis))
        if dx else (_dot3(relative, axis), _dot3(relative, tangent))
    )
    return (
        max(0.0, min(1.0, card[0] * 0.5 / aspect + 0.5)),
        max(0.0, min(1.0, card[1] * 0.5 + 0.5)),
    )


def _normalize2(value: tuple[float, float]) -> tuple[float, float]:
    length = math.hypot(*value)
    return (value[0] / length, value[1] / length)


def _normalize3(value: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(_dot3(value, value))
    return tuple(component / length for component in value)  # type: ignore[return-value]


def _dot3(left: tuple[float, float, float], right: tuple[float, float, float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def _cross3(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return (left[1] * right[2] - left[2] * right[1], left[2] * right[0] - left[0] * right[2], left[0] * right[1] - left[1] * right[0])


def _subtract3(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(a - b for a, b in zip(left, right))  # type: ignore[return-value]


def _add3(left: tuple[float, float, float], right: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(a + b for a, b in zip(left, right))  # type: ignore[return-value]


def _scale3(value: tuple[float, float, float], scale: float) -> tuple[float, float, float]:
    return tuple(component * scale for component in value)  # type: ignore[return-value]


def _rodrigues(value: tuple[float, float, float], axis: tuple[float, float, float], angle: float) -> tuple[float, float, float]:
    cosine, sine = math.cos(angle), math.sin(angle)
    crossed, dot = _cross3(axis, value), _dot3(axis, value)
    return tuple(value[index] * cosine + crossed[index] * sine + axis[index] * dot * (1.0 - cosine) for index in range(3))  # type: ignore[return-value]


def _slide_partition_sample(
    direction: object,
    progress: float,
    coordinate: tuple[float, float],
    motion_style: object = "Linear",
) -> tuple[str, tuple[float, float]]:
    """Return the sole image owner and shared local UV for one output point."""

    x, y = (float(value) for value in coordinate)
    if not 0.0 <= x < 1.0 or not 0.0 <= y < 1.0:
        raise ValueError("Slide coverage coordinates must be normalized pixel centres")
    dx, dy = _slide_direction_vector(direction)
    style = _slide_motion_style(motion_style)
    t = max(0.0, min(1.0, float(progress)))
    if t == 0.0:
        return "source", (x, y)
    if t == 1.0:
        return "destination", (x, y)
    if style == "Elastic":
        amount = _slide_elastic_arrival(t)
    elif style == "Flex":
        perpendicular = y if dx else x
        amount = t + 0.065 * math.sin(math.pi * t)**2 * math.sin(2.0 * math.pi * perpendicular)
    else:
        amount = t
    axis = x if dx else y
    signed_direction = dx + dy
    if amount >= 1.0:
        destination_owns = True
    elif signed_direction < 0.0:
        destination_owns = axis >= 1.0 - amount
    else:
        destination_owns = axis < amount
    shifted_uv = (x - dx * amount, y - dy * amount)
    if amount > 1.0:
        arrived_uv = (x - dx * (amount - 1.0), y - dy * (amount - 1.0))
        local_uv = tuple(max(0.0, min(1.0, value)) for value in arrived_uv)
    else:
        local_uv = tuple(value % 1.0 for value in shifted_uv)
    if style == "Wobble":
        perpendicular = y if dx else x
        wobble = 0.012 * math.sin(math.pi * t)**2 * (
            math.sin(4.0 * math.pi * perpendicular)
            + 0.5 * math.sin(8.0 * math.pi * perpendicular)
        )
        if dx:
            local_uv = (local_uv[0], max(0.0, min(1.0, local_uv[1] + wobble)))
        else:
            local_uv = (max(0.0, min(1.0, local_uv[0] + wobble)), local_uv[1])
    return ("destination" if destination_owns else "source"), local_uv


class _Settings:
    def __init__(self, motion_style: object) -> None:
        self._transitions = {
            "type": "Slide",
            "random_always": False,
            "slide": {"direction": "Left to Right", "motion_style": motion_style},
        }

    def get(self, key, default=None):
        if key == "transitions":
            return self._transitions
        return default


@pytest.mark.parametrize("style", ("Linear", "Elastic", "Wobble", "Flex"))
@pytest.mark.parametrize("direction", ("left", "right", "up", "down"))
def test_slide_motion_styles_have_exact_endpoints_and_one_owner(style, direction):
    horizontal = direction in {"left", "right"}
    for progress, expected_owner in ((0.0, "source"), (1.0, "destination")):
        for pixel in range(131):
            axis = (pixel + 0.5) / 131.0
            coordinate = (axis, 0.347) if horizontal else (0.347, axis)
            owner, uv = _slide_partition_sample(direction, progress, coordinate, style)
            assert owner == expected_owner
            assert uv == coordinate


@pytest.mark.parametrize("style", ("Linear", "Elastic", "Wobble", "Flex"))
@pytest.mark.parametrize("direction", ("left", "right", "up", "down"))
def test_slide_motion_styles_keep_dense_cardinal_partition_covered(style, direction):
    horizontal = direction in {"left", "right"}
    for progress in (index / 113.0 for index in range(114)):
        for pixel in range(131):
            axis = (pixel + 0.5) / 131.0
            coordinate = (axis, 0.619) if horizontal else (0.619, axis)
            owner, uv = _slide_partition_sample(direction, progress, coordinate, style)
            assert owner in {"source", "destination"}
            assert all(0.0 <= component <= 1.0 for component in uv)


def test_elastic_is_an_analytic_arrival_with_rebound_and_exact_completion():
    assert _slide_elastic_arrival(0.0) == 0.0
    assert _slide_elastic_arrival(1.0) == 1.0
    samples = [_slide_elastic_arrival(index / 1000.0) for index in range(1, 1000)]
    assert max(samples) > 1.0
    assert max(samples) <= 1.025
    # There is a true rebound after overshoot, rather than a merely eased ramp.
    peak = samples.index(max(samples))
    assert min(samples[peak + 1 :]) < 1.0


def test_elastic_overshoot_samples_the_departing_edge_without_wrapping():
    progress = next(index / 1000.0 for index in range(1, 1000) if _slide_elastic_arrival(index / 1000.0) > 1.0)
    amount = _slide_elastic_arrival(progress)
    owner, uv = _slide_partition_sample("left", progress, (0.2, 0.5), "Elastic")
    assert owner == "destination"
    assert uv[0] == pytest.approx(0.2 + (amount - 1.0))
    # Distinct interior output pixels retain distinct destination texels rather
    # than collapsing to the clamped departing edge.
    _, second_uv = _slide_partition_sample("left", progress, (0.7, 0.5), "Elastic")
    assert second_uv[0] == pytest.approx(0.7 + (amount - 1.0))
    assert second_uv[0] != uv[0]


def test_elastic_travel_has_no_late_velocity_jump_and_smooth_turnarounds():
    # The rejected implementation has speed 1 immediately before .78 and 10
    # immediately after it. Check the complete path as well as each turn.
    step = 0.0001
    values = [_slide_elastic_arrival(index * step) for index in range(10001)]
    speeds = [(right - left) / step for left, right in zip(values, values[1:])]
    assert max(abs(speed) for speed in speeds) < 2.5
    for join in (0.78, 0.90):
        before = (_slide_elastic_arrival(join) - _slide_elastic_arrival(join-step)) / step
        after = (_slide_elastic_arrival(join+step) - _slide_elastic_arrival(join)) / step
        assert abs(before - after) < 0.001
        left_accel = (_slide_elastic_arrival(join) - 2*_slide_elastic_arrival(join-step)
                      + _slide_elastic_arrival(join-2*step)) / step**2
        right_accel = (_slide_elastic_arrival(join+2*step) - 2*_slide_elastic_arrival(join+step)
                       + _slide_elastic_arrival(join)) / step**2
        assert abs(left_accel - right_accel) < 0.1


@pytest.mark.parametrize("style", ("Wobble", "Flex"))
def test_slide_warp_settles_without_an_endpoint_velocity_step(style):
    # Subtract the existing Linear travel to isolate the optional warp. Its
    # residual at either endpoint must vanish quadratically, not linearly.
    coordinate = (0.42, 0.31)
    def residual(progress):
        _, warped = _slide_partition_sample("left", progress, coordinate, style)
        _, linear = _slide_partition_sample("left", progress, coordinate, "Linear")
        return max(abs(a-b) for a, b in zip(warped, linear))
    for start, sign in ((0.0, 1), (1.0, -1)):
        near = residual(start + sign * .001)
        farther = residual(start + sign * .002)
        assert near > 0.0
        assert farther == pytest.approx(4.0 * near, rel=.001)


@pytest.mark.parametrize("style", ("Linear", "Elastic", "Wobble", "Flex"))
def test_slide_resolution_freezes_the_single_style_choice(style):
    spec = resolve_quick_transition_spec(_Settings(style))
    assert spec is not None
    assert dict(spec.parameters) == {"motion_style": style}


@pytest.mark.parametrize("invalid", ("Perspective", "elastic", "", 3, None, []))
def test_slide_resolution_falls_back_to_canonical_motion_style(invalid):
    # An invalid or corrupt authored motion style is not fatal: resolution falls
    # back to the canonical Slide default rather than raising, so a bad stored
    # value can never break the transition subsystem. Only a corrupt *canonical*
    # default would raise.
    spec = resolve_quick_transition_spec(_Settings(invalid))
    assert spec is not None
    expected = str(require_canonical_default("transitions.slide.motion_style"))
    assert dict(spec.parameters) == {"motion_style": expected}


@pytest.mark.parametrize("direction", ("left", "right", "up", "down"))
def test_perspective_push_keeps_the_existing_cardinal_coverage_owner(direction):
    """The 3D source mapping may distort UVs, never coverage ownership."""

    horizontal = direction in {"left", "right"}
    for progress in (index / 79.0 for index in range(80)):
        for pixel in range(97):
            axis = (pixel + 0.5) / 97.0
            coordinate = (axis, 0.41) if horizontal else (0.41, axis)
            owner, uv = _slide_partition_sample(
                direction, progress, coordinate, "Perspective Push"
            )
            assert owner in {"source", "destination"}
            assert all(0.0 <= value <= 1.0 for value in uv)


def test_perspective_push_shader_ray_intersects_a_tilted_card_under_the_partition():
    from rendering.quick.transitions.implementations.slide import _SLIDE_FRAGMENT_SOURCE

    assert "perspectivePushUv" in _SLIDE_FRAGMENT_SOURCE
    assert "rayOrigin" in _SLIDE_FRAGMENT_SOURCE
    assert "rayDirection" in _SLIDE_FRAGMENT_SOURCE
    assert "dot(cardCenter - rayOrigin, normal)" in _SLIDE_FRAGMENT_SOURCE
    assert "float destinationOwns" in _SLIDE_FRAGMENT_SOURCE
    assert "u_motionStyle == 4" in _SLIDE_FRAGMENT_SOURCE


@pytest.mark.parametrize("direction", ("left", "right", "up", "down"))
def test_perspective_push_ray_plane_reference_is_identity_at_exact_endpoints(direction):

    for uv in ((0.03, 0.17), (0.5, 0.5), (0.94, 0.81)):
        assert _slide_perspective_card_uv(uv, direction, 0.0, (1920.0, 1080.0)) == pytest.approx(uv)
        assert _slide_perspective_card_uv(uv, direction, 1.0, (1080.0, 1920.0)) == pytest.approx(uv)


@pytest.mark.parametrize("direction", ("left", "right", "up", "down"))
def test_perspective_push_ray_plane_reference_is_aspect_and_axis_sensitive(direction):

    uv = (0.31, 0.73)
    landscape = _slide_perspective_card_uv(uv, direction, 0.53, (1920.0, 1080.0))
    portrait = _slide_perspective_card_uv(uv, direction, 0.53, (1080.0, 1920.0))
    assert landscape != pytest.approx(uv)
    assert portrait != pytest.approx(uv)
    if direction in {"left", "right"}:
        assert landscape != pytest.approx(portrait)


W, H = 320, 180


@pytest.mark.qt
@pytest.mark.parametrize("style", ("Linear", "Elastic", "Wobble", "Flex", "Perspective Push"))
def test_the_picture_shows_what_the_copy_above_says(qt_app, style):
    """What holds the copy to the shader: each picture's red and green say which of its places is seen, blue whose it is."""
    across, down = np.meshgrid((np.arange(W) + 0.5) / W, (np.arange(H) + 0.5) / H)
    pictures = [Image.fromarray(np.rint(np.stack([across, down, np.full_like(across, new)], 2) * 255).astype(np.uint8))
                for new in (0.0, 1.0)]
    capture = NativeTransitionCapture(W, H, *pictures)
    try:
        for direction in ("left", "right", "up", "down"):
            run = capture.run("slide", direction=direction, parameters={"motion_style": style})
            for progress in (0.0, 0.13, 0.4, 0.66, 0.84, 0.95, 1.0):
                seen = np.asarray(capture.render(run, progress)[0].convert("RGB")).astype(float) / 255
                eased = 0.5 - 0.5 * math.cos(math.pi * progress)            # the curve Slide runs on
                wrong = 0
                for y in range(4, H, 9):
                    for x in range(4, W, 11):
                        at = (across[y, x], down[y, x])
                        owner, uv = _slide_partition_sample(direction, eased, at, style)
                        if style == "Perspective Push" and owner == "source":
                            uv = _slide_perspective_card_uv(uv, direction, eased, (W, H))
                        told = (*uv, float(owner == "destination"))
                        wrong += np.abs(seen[y, x] - told).max() > 3 / 255
                # Beside the seam a place lies between two pixels, and half of it may be the other picture's.
                assert wrong <= 0.03 * len(range(4, H, 9)) * len(range(4, W, 11)), (direction, progress, wrong)
    finally:
        capture.close()
