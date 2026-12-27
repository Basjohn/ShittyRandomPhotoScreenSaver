"""Extruded Bubble's near layer is drawn and spread over the picture only in a frame in which a bubble stands in it
(``extruded_bubble_values.near_layer_holds``): never missed by the glass's own rule, ``ebLens`` and the two vertex stages that
read it, which is written out here as the shader has it. Each control is a gate a little narrower, seen failing."""
from __future__ import annotations

import math

import numpy as np
import pytest

from rendering.native import extruded_bubble_values as values

CARDS = ((3840, 2160), (1080, 1920), (3440, 620), (900, 900))
#: The layer's widest circle in pixels for each pixel of the lens's height, and the shader's own scale of it.
WIDEST, SCALE = 22.0 * 1.6 / 941.0, 22.0 / 941.0


def _step(low: float, high: float, x: float) -> float:
    t = min(max((x - low) / (high - low), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _axis(at: float, depth: float, radius: float, tangent: float) -> tuple[float, float]:
    """``ebLensAxis``."""
    away = math.hypot(at, depth)
    if away <= radius:
        return -1.0, 1.0
    middle, half, sensor = math.atan2(at, depth), math.asin(min(radius / away, 1.0)), math.atan(tangent)
    return tuple(math.tan(min(max(v, -sensor), sensor)) / tangent for v in (middle - half, middle + half))


def _lens(at, radius: float, frame: dict) -> tuple[float, float, bool]:
    """``ebLens``: a body's lens circle in pixels and what is left of its opacity; and whether any of it is on the card."""
    (x, y, z), size = at, frame["size"]
    depth = -z
    if radius <= 0.0 or depth + radius <= 0.05:
        return 0.0, 0.0, False
    extent = []
    for place, tangent, pixels in zip((x, y), frame["tan"], size):
        if depth > radius * 1.00001:
            under = depth * depth - radius * radius
            root = math.sqrt(place * place + under)
            low, high = ((place * depth + side * radius * root) / under / tangent for side in (-1.0, 1.0))
        else:
            low, high = _axis(place, depth, radius, tangent)
        extent.append(max(0.0, min(max(high, -1.0), 1.0) - min(max(low, -1.0), 1.0)) * 0.5 * pixels)
    share = math.sqrt(extent[0] * extent[1]) / min(size)
    front, widest = depth - radius, WIDEST * size[1]
    circle = max(SCALE * size[1] * (frame["aperture"] / 3.0) * max(focus - front, 0.0) / max(front, 2.5) if (focus := frame["focus"]) else 0.0,
                 widest * _step(0.30, 0.52, share))
    opacity = (1.0 - _step(0.78, 1.0, share)) * _step(0.06, 0.33, (math.sqrt(x * x + y * y + z * z) - radius) / radius)
    opacity *= 1.0 - _step(0.15, 0.45, min(circle, widest) / widest)
    return min(circle, widest), opacity, extent[0] > 0.0 and extent[1] > 0.0


def _in_layer(shells, clusters, frame: dict) -> bool:
    """Whether the glass draws anything there: a shell by its steady radius, seen in its square (1.05 of its radius); a fused
    one by its members' widest circle, of their steady radii too, while none of them has faded out."""
    turned, eye = np.asarray(frame["pose"]["uViewToWorld"]).reshape(3, 3), np.asarray(frame["pose"]["uEye"])

    def seen(place, radius):
        return _lens(turned @ (np.asarray(place, np.float64) - eye), float(radius), frame)

    for row in shells:
        circle, opacity, _on = seen(row[:3], row[7])
        if row[5] < 0.5 and row[6] * opacity > 0.0 and circle > 1.5 and seen(row[:3], 1.05 * row[3])[2]:
            return True
    for row in clusters:
        said = [seen(row[4 * k:4 * k + 3], row[19 + k]) for k in range(int(row[12]))]
        if min(s[1] for s in said) > 0.0 and max(s[0] for s in said) > 1.5 and any(
                seen(row[4 * k:4 * k + 3], row[4 * k + 3])[2] for k in range(int(row[12]))):
            return True
    return False


def _frames(count: int, seed: int):
    """Frames of one to three bodies near a turned camera: (shells, clusters, the frame), most of them about the layer's edges."""
    rng = np.random.default_rng(seed)
    for number in range(count):
        size = CARDS[number % len(CARDS)]
        high = math.tan(math.radians(rng.uniform(20.0, 60.0)) / 2.0)
        tan = (high * size[0] / size[1], high)
        turned, _r = np.linalg.qr(rng.normal(size=(3, 3)))
        turned *= np.sign(np.linalg.det(turned))
        eye = rng.uniform(-20.0, 20.0, 3)
        frame = {"size": size, "tan": tan, "focus": rng.uniform(1.5, 9.0), "aperture": rng.uniform(0.3, 4.0),
                 "pose": {"uViewToWorld": tuple(turned.ravel().tolist()), "uEye": tuple(eye.tolist())}}

        def ball(radius):
            depth = rng.uniform(-0.5, 9.0)
            across, up = (rng.uniform(-1.0, 1.0) * (abs(depth) * t + 1.6 * radius) for t in tan)
            return turned.T @ np.array((across, up, -depth)) + eye

        shells = np.zeros((int(rng.integers(0, 3)), 8), np.float32)
        for row in shells:
            row[3] = rng.uniform(0.05, 2.0)
            row[:3], row[5], row[6] = ball(row[3]), float(rng.random() < 0.1), float(rng.random() > 0.1)
            row[7] = row[3] * rng.uniform(0.6, 1.4)
        clusters = np.zeros((int(rng.random() < 0.3), 22), np.float32)
        for row in clusters:
            members, middle, radius = int(rng.integers(2, 4)), None, rng.uniform(0.1, 1.2)
            row[12], row[13] = members, rng.uniform(0.0, 0.5) * radius
            for k in range(members):
                middle = ball(radius) if middle is None else middle + rng.normal(size=3) * radius
                row[4 * k:4 * k + 4] = (*middle, radius * rng.uniform(0.6, 1.2))
                row[19 + k] = row[4 * k + 3] * rng.uniform(0.6, 1.4)
        yield shells, clusters, frame


def _judged(count: int = 6000, seed: int = 11) -> dict:
    """(whether the glass draws in the layer, whether the gate is open) -> frames."""
    found: dict = {}
    for shells, clusters, frame in _frames(count, seed):
        key = (_in_layer(shells, clusters, frame),
               values.near_layer_holds(shells, clusters, frame["pose"], frame["tan"], frame, WIDEST * frame["size"][1]))
        found[key] = found.get(key, 0) + 1
    return found


def test_the_gate_is_open_wherever_the_glass_draws_in_its_near_layer():
    found = _judged()
    assert found.get((True, False), 0) == 0
    assert found[True, True] > 500 and found[False, False] > 500             # both are asked
    assert found.get((False, True), 0) < 0.15 * found[False, False]          # and it is no gate that is always open


@pytest.mark.parametrize("name, value", [("NEAR_CIRCLE", 2.5), ("NEAR_SQUARE", 0.95)])
def test_control_a_narrower_gate_misses_a_bubble(monkeypatch, name, value):
    monkeypatch.setattr(values, name, value)
    assert _judged().get((True, False), 0) > 0


def test_a_card_of_a_third_more_pixels_than_the_records_loses_no_bubble():
    """The record is made for one card and drawn at another while a card is resized: its lens circles are larger there."""
    missed = 0
    for shells, clusters, frame in _frames(3000, 5):
        larger = {**frame, "size": tuple(int(n * 4 / 3) for n in frame["size"])}
        missed += _in_layer(shells, clusters, larger) and not values.near_layer_holds(
            shells, clusters, frame["pose"], frame["tan"], frame, WIDEST * frame["size"][1])
    assert missed == 0


def test_all_that_draws_the_layer_asks_the_same_question():
    from rendering.native import extruded_bubble_program as ebp

    passes = {p.name: p for p in ebp.program((4, False, False))["passes"]}
    assert {passes[name].when for name in ("near", "near_clusters", "near_defocus", "glow_near")} == {"near_layer"}


def test_the_record_tells_a_near_bubble_from_a_far_one(qt_app):
    """Through the route's own record: the preview's bubbles set before the eye, then far behind the focus."""
    import dataclasses

    from tests.test_native_eb_program_record import _snapshot

    snapshot = _snapshot()
    state, geometry = snapshot.logical.mode_state, values.scene_geometry(snapshot)
    assert values.glass_atmosphere(state.parameters) <= 0.0
    pose = values.state_values(state, geometry)[0]["shells"]
    eye, look = np.asarray(pose["uEye"]), -np.asarray(pose["uViewToWorld"]).reshape(3, 3)[2]
    focus = float(values._scene(state.parameters)["knobs"].get("focus", 4.2))

    def told(away: float) -> int:
        # One bubble by itself: its place and radius, whole, at rest, its number, in no formation (``bubble_instances``).
        alone = (*(eye + away * look).tolist(), 0.2, 1.0, 0.0, 1.0, -1.0)
        return values.state_values(dataclasses.replace(state, bubbles=alone, clusters=()), geometry)[1]["near_layer"]

    assert told(0.75 * focus) == 1
    assert told(3.0 * focus) == 0
