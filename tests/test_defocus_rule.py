"""The near layer's blur over a thin ring of light, at every card height: the shaders' own rule (defocus_rule.glsl, read here
and not repeated), laid over a drawn ring on the processor. What is held is the ring's evenness along its own way, which
is what a row of discs or a hatching lacks, and that it does not jump from one height to the next."""
from __future__ import annotations

import math
import re
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

SHADERS = Path(__file__).resolve().parents[1] / "native" / "core" / "shaders"
RULE = (SHADERS / "defocus_rule.glsl").read_text(encoding="utf-8")
SIZE, RING = 320, 84.0
MIDDLE = (SIZE / 2 + 0.31, SIZE / 2 - 0.17)
HIGHLIGHT = 0.25
#: On both sides of 2144, where the read level's texel doubles, and the common heights below it.
HEIGHTS = (900, 1200, 1440, 1800, 2130, 2160)
BLURS = (2.0, 4.0, 6.0, 8.0, 11.0, 14.0, 20.0)

Vec4 = namedtuple("Vec4", "x y z w")


def rule_of(text: str) -> dict:
    """The rule's constants and its functions of numbers as Python: they are one line after another, without a branch."""
    text = re.sub(r"//[^\n]*", "", text)
    held = {"min": min, "max": max, "sqrt": math.sqrt, "pow": pow, "cos": math.cos, "sin": math.sin, "log2": math.log2,
            "ceil": math.ceil, "floor": math.floor, "exp2": lambda v: 2.0 ** v, "vec4": Vec4, "float": float,
            "clamp": lambda v, low, high: min(max(v, low), high), "smoothstep": _smoothstep}
    for name, value in re.findall(r"const (?:float|int) (\w+) = ([^;]+);", text):
        held[name] = eval(value, held)                                       # noqa: S307  (the repository's own shader)
    for kind, name, takes, body in re.findall(r"^(float|vec4) (\w+)\(([^)]*)\)\s*\{(.*?)\}", text, re.M | re.S):
        if "sampler2D" in takes or "vec3" in takes:
            continue
        names = ", ".join(part.split()[-1] for part in takes.split(","))
        lines = [re.sub(r"^(?:float|int|vec4) (?=\w+ =)", "", " ".join(line.split())) for line in body.split(";") if line.strip()]
        exec(f"def {name}({names}):\n" + "\n".join(f"    {line}" for line in lines), held)     # noqa: S102
    return held


def _smoothstep(low: float, high: float, v: float) -> float:
    t = min(max((v - low) / (high - low), 0.0), 1.0) if high > low else float(v >= high)
    return t * t * (3 - 2 * t)


def _read(levels: list, level: float, x, y):
    """The mips between two levels, as the layer's sampler reads them."""
    low = int(math.floor(level))
    part = level - low
    out = _bilinear(levels[low], 2.0 ** low, x, y)
    return out if part < 1e-6 else out * (1 - part) + _bilinear(levels[low + 1], 2.0 ** (low + 1), x, y) * part


def _bilinear(texels, side: float, x, y):
    u, v = x / side - 0.5, y / side - 0.5
    i, j = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    fu, fv = u - i, v - j
    return ((texels[j, i] * (1 - fu) + texels[j, i + 1] * fu) * (1 - fv)
            + (texels[j + 1, i] * (1 - fu) + texels[j + 1, i + 1] * fu) * fv)


@lru_cache(maxsize=4)
def _ring(bright: float) -> list:
    """A ring of light two pixels wide, and its mips."""
    y, x = np.mgrid[0:SIZE, 0:SIZE] + 0.5
    levels = [bright * np.clip(1.5 - np.abs(np.hypot(x - MIDDLE[0], y - MIDDLE[1]) - RING), 0, 1)]
    for _ in range(6):
        a = levels[-1]
        levels.append(0.25 * (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]))
    return levels


def _places(circle: float):
    """Over the blurred ring: 16 distances from its middle, a whole turn of each."""
    turn = np.arange(528) * (2 * math.pi / 528)
    r = RING + np.linspace(-circle, circle, 16)
    return MIDDLE[0] + np.outer(r, np.cos(turn)), MIDDLE[1] + np.outer(r, np.sin(turn))


def blurred(rule: dict, height: float, circle: float, bright: float):
    """What defocus_gather.frag and the discs make of the ring on a bubble whose circle is ``circle`` pixels."""
    widest = 15.84 * height / 941.0                      # extruded_bubble.py _near_spread, as far as a shell is drawn
    level = max(int(math.floor(math.log2(max(rule["tapSpacing"](widest), 1.0)))), 0)
    side = 2.0 ** level
    light, (x, y) = _ring(bright), _places(circle)
    own = light[level]
    n = own.shape[0]
    ty, tx = np.mgrid[2:n - 2, 2:n - 2]
    limit = np.full_like(own, HIGHLIGHT)
    around = _bilinear(np.pad(light[level + 2], 1, mode="edge"), 4 * side, (tx + 0.5) * side + 4 * side, (ty + 0.5) * side + 4 * side)
    limit[2:-2, 2:-2] = np.maximum(around, HIGHLIGHT)
    clip, spread = np.minimum(own, limit), rule["clipSpread"](widest, level)
    for axis in (0, 0, 1, 1):
        clip = (1 - 2 * spread) * clip + spread * (np.roll(clip, 1, axis) + np.roll(clip, -1, axis))

    fine, middle = rule["fineRadius"](widest), rule["middleRadius"](widest)
    few, many = rule["fineShare"](circle, widest), rule["wideShare"](circle, widest)
    out = np.zeros_like(x)
    for taps, reach, power, share, reads in (
            (rule["WIDE_TAPS"], widest, rule["WIDE_POWER"], many, None),
            (rule["FINE_TAPS"], fine, rule["FINE_POWER"], few, circle),
            (rule["MIDDLE_TAPS"], middle, rule["MIDDLE_POWER"], 1.0 - few - many, middle)):
        for i in range(taps):
            tap = rule["tapAt"](i, taps, reach, power)
            weight = min(max(circle - tap.z + 0.5, 0.0), 1.0) * tap.w / (math.pi * circle * circle) * share
            if weight <= 0.0:
                continue
            at = (x + tap.x, y + tap.y)
            out += weight * (_bilinear(clip, side, *at) if reads is None else _read(light, rule["footprintLevel"](tap.w, reads), *at))
    if many > 0.0:
        edge = rule["discEdge"](widest)
        parts = 1 << (level - max(level - 2, 0))
        for j, i in zip(*np.nonzero(own > limit)):
            over = np.maximum(light[max(level - 2, 0)][j * parts:(j + 1) * parts, i * parts:(i + 1) * parts] - limit[j, i], 0.0)
            py, px = np.mgrid[0:parts, 0:parts] + 0.5
            d = np.hypot(x - (i + (px * over).sum() / over.sum() / parts) * side, y - (j + (py * over).sum() / over.sum() / parts) * side)
            t = np.clip((d / circle - 0.55) / 0.45, 0, 1)
            out += ((own[j, i] - limit[j, i]) * many * side * side / (math.pi * (circle ** 2 + edge ** 2 / 12))
                    * np.clip((circle - d) / edge + 0.5, 0, 1) * (0.88 + 0.3 * t * t * (3 - 2 * t)))
    return out


def unevenness(rule: dict, bright: float) -> np.ndarray:
    """Heights by blurs: how much the blurred ring varies along its own way, in per cent of its brightest."""
    def one(height: float, circle: float) -> float:
        if circle > 15.84 * height / 941.0:
            return math.nan
        out = blurred(rule, height, circle, bright)
        return 100.0 * float(np.sqrt(((out - out.mean(1, keepdims=True)) ** 2).mean()) / out.mean(1).max())
    return np.array([[one(h, c) for c in BLURS] for h in HEIGHTS])


def _by_the_texel() -> dict:
    """The rule as it was until 29 Dec: bands cut by the read level's texel, even taps that read one level, hard discs."""
    old = RULE
    for now, before in (("max(0.9 * tapSpacing(maximum), 4.0)", "max(exp2(floor(log2(tapSpacing(maximum)))), 4.0)"),
                        ("max(1.85 * tapSpacing(maximum), 20.0 / 3.0)", "5.0 / 3.0 * fineRadius(maximum)"),
                        ("const float FOOTPRINT = 1.25;", "const float FOOTPRINT = 0.7;"),
                        ("_POWER = 0.6;", "_POWER = 0.5;"), ("_POWER = 0.8;", "_POWER = 0.5;")):
        assert now in old, f"the rule says it another way: read this control again ({now})"
        old = old.replace(now, before)
    return rule_of(old)


@pytest.mark.parametrize("bright", [0.15, 4.0], ids=["taps_alone", "with_discs"])
def test_a_ring_out_of_focus_is_even_at_every_height(bright):
    """0.15 lies under the highlights' floor, so the taps draw it alone; 4 is mostly the discs' work."""
    found = unevenness(rule_of(RULE), bright)
    assert np.nanmax(found) < 6.0, np.round(found, 1)
    # No jump from one height to the next, not over 2144 either.
    assert np.nanmax(np.abs(np.diff(found, axis=0))) < 3.0, np.round(found, 1)


def test_bands_cut_by_the_texel_would_be_seen():
    """The negative control: the old rule, in the new one's words, is told on both counts."""
    found = unevenness(_by_the_texel(), 0.15)
    assert np.nanmax(found) > 12.0 and np.nanmax(np.abs(np.diff(found, axis=0))) > 8.0, np.round(found, 1)


def test_the_shares_make_one_and_the_taps_fill_their_circle():
    rule = rule_of(RULE)
    for height in range(300, 4400, 170):
        widest = 15.84 * height / 941.0
        fine, middle = rule["fineRadius"](widest), rule["middleRadius"](widest)
        for circle in np.linspace(0.5, widest, 60):
            few, many = rule["fineShare"](circle, widest), rule["wideShare"](circle, widest)
            assert few >= 0.0 and many >= 0.0 and few + many <= 1.0 + 1e-9, (height, circle)
        for taps, reach, power in ((rule["WIDE_TAPS"], widest, rule["WIDE_POWER"]), (rule["MIDDLE_TAPS"], middle, rule["MIDDLE_POWER"]),
                                   (rule["FINE_TAPS"], fine, rule["FINE_POWER"])):
            whole = sum(rule["tapAt"](i, taps, reach, power).w for i in range(taps))
            assert whole == pytest.approx(math.pi * reach * reach, rel=0.02)


def test_every_defocus_shader_takes_the_rule_and_none_says_it_again():
    """The bands stood in four shaders until 29 Dec, and one part of them would have been enough to lose light."""
    names = set(re.findall(r"^(?:float|vec4) (\w+)\(", RULE, re.M))
    assert {"fineRadius", "middleRadius", "tapAt", "clipSpread", "discEdge", "farthestRead"} <= names
    for file in ("defocus_gather.frag", "defocus_clip.frag", "defocus_sprites.vert", "defocus_cull.comp", "defocus_tiles.comp"):
        text = (SHADERS / file).read_text(encoding="utf-8")
        assert text.count("//@srpss_defocus") == 1, file
        assert not names & set(re.findall(r"^\s*(?:float|vec4) (\w+)\(", text, re.M)), file
    compose = (SHADERS.parent / "cmake" / "compose_shader.cmake").read_text(encoding="utf-8")
    assert 'string(REPLACE "//@srpss_defocus" "${_defocus}"' in compose
