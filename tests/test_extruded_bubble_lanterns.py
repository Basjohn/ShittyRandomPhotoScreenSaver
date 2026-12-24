"""Extruded Bubble's Abyssal Lanterns (N4.m): the chains follow one path at any frame rate, a hit runs down them, and what
glass shows of them is a bounded reflection on the side the lantern stands.

The product's own entry and its light on glass run here in OpenGL on this file's own numbers; nothing here is a preset's.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path

import numpy as np
import pytest
from OpenGL import GL as gl

from core import abyssal_lanterns as clock
from rendering.gl_programs import extruded_bubble_lanterns as lanterns
from rendering.gl_programs.steady_clock import steady

_MODULE = Path(__file__).resolve().parents[1] / "release" / "native_module"
_P = "extruded_bubble_"


# --- the clock ------------------------------------------------------------------------------------------------------

def _run(rate: int, seconds: float, *, hits=(), bands=lambda _t: (0.5, 0.5, 0.5), live=lambda _t: True):
    """The clock stepped ``rate`` times a second; ``hits``: (when, kind, weight)."""
    made, controls, waiting = clock.LanternClock(), clock.LanternControls(), sorted(hits)
    numbers = ()
    for n in range(1, round(seconds * rate) + 1):
        now, due = n / rate, []
        while waiting and waiting[0][0] <= now + 1e-9:
            due.append(waiting.pop(0)[1:])
        numbers = made.advance(1.0 / rate, controls, live(now), bands(now), tuple(due))
    return numbers


def _hits(numbers, part: int) -> list[tuple[float, float]]:
    ages, strengths = numbers[6:6 + 24], numbers[30:]
    return [(ages[8 * part + i], strengths[8 * part + i]) for i in range(clock.HITS) if strengths[8 * part + i] > 0.0]


def test_the_frame_rate_changes_neither_the_swim_nor_the_glow_nor_a_hits_age():
    hits = ((1.9, "snare", 0.8), (2.4, "kick", 1.0), (2.9, "snare", 0.6))
    # The music turns loud just before the end: the levels are compared on their way, not where any pace would settle.
    turn = lambda t: (0.9, 0.6, 0.8) if t > 2.8 + 1e-9 else (0.2, 0.2, 0.2)
    slow, fast = (_run(rate, 3.0, bands=turn, hits=hits) for rate in (30, 240))
    assert slow[0] == pytest.approx(fast[0], rel=2e-3) and slow[0] > 0.5
    assert slow[1:5] == pytest.approx(fast[1:5], abs=1e-3) and slow[5] == pytest.approx(fast[5], abs=1e-2)
    assert slow[6:] == pytest.approx(fast[6:], abs=1e-6) and any(slow[30:])


def test_each_part_hears_its_own_hits_and_the_accent_after_a_ghost_note_is_never_lost():
    numbers = _run(60, 2.0, hits=((1.0, "kick", 0.1), (1.1, "kick", 1.0), (1.2, "kick", 0.9), (1.7, "snare", 0.7), (1.8, "other", 1.0)))
    bass = _hits(numbers, 1)
    assert len(bass) == 2 and bass[0][1] > 3.0 * bass[1][1]                  # the ghost, its accent, and not the roll after it
    assert len(_hits(numbers, 2)) == 1 and _hits(numbers, 0) == _hits(numbers, 2) + bass     # the voice's strand runs with both


def test_a_sung_phrase_stands_out_of_dense_music_and_a_breath_lets_it_go():
    """The mids of a full arrangement never fall silent: the words in them still open the lanterns wide and let them close.
    Held for long it stays open, and what is loud all the time is never at its limit."""
    word = lambda t: (0.6, 0.55, 0.2) if t % 1.5 < 0.8 else (0.6, 0.25, 0.1)
    opened, closed = (_run(60, 9.0 + at, bands=word)[1] for at in (0.75, 1.45))
    assert opened - closed > 0.3 and closed < 0.35
    held = _run(60, 12.0, bands=lambda t: (0.6, 0.55, 0.2) if t > 6.0 else (0.6, 0.25, 0.1))[1]
    assert closed + 0.1 < held < 0.9
    # The same phrase sung softly opens them less.
    assert _run(60, 9.75, bands=lambda t: tuple(0.25 * v for v in word(t)))[1] < 0.6 * opened


def test_the_voice_sways_and_lifts_and_is_never_a_hit():
    """A sung word changes what is held; it starts nothing that runs. The sway comes after the glow, and lets go after it."""
    sung = lambda t: (0.0, 1.0, 0.4) if 1.0 < t <= 2.0 else (0.0, 0.0, 0.0)
    early, late, after = (_run(60, seconds, bands=sung, hits=((1.0, "vocal_swell", 1.0),)) for seconds in (1.1, 2.0, 2.5))
    assert not any(any(numbers[30:]) for numbers in (early, late, after))
    assert early[1] > 2.0 * early[5] > 0.0 and late[5] > 2.0 * early[5]
    assert after[5] / late[5] > after[1] / late[1]


def test_a_hit_still_running_is_never_dropped_for_a_new_one():
    made, controls, seen = clock.LanternClock(), clock.LanternControls(), {}
    for n in range(600):
        before = {round(age + 1 / 60, 6): strength for age, strength in _hits(made.numbers(), 1)}
        numbers = made.advance(1 / 60, controls, True, (1.0, 1.0, 1.0), (("kick", (n % 7 + 1) / 7),))
        now = {round(age, 6): strength for age, strength in _hits(numbers, 1)}
        assert all(age in now for age in before if age < clock.HIT_LIFE - 0.02)
        seen = now
    assert seen


def test_loud_music_never_pins_a_level_and_silence_lets_go_but_keeps_swimming():
    loud = _run(60, 6.0, bands=lambda _t: (1.0, 1.0, 1.0))
    louder = _run(60, 6.0, bands=lambda _t: (1.3, 1.3, 1.3))
    assert all(a < b < 1.0 for a, b in zip(loud[1:4], louder[1:4]))
    ended = _run(60, 12.0, bands=lambda _t: (1.0, 1.0, 1.0), live=lambda t: t < 6.0)
    assert max(ended[1:4]) < 0.01 and ended[0] > loud[0] + 0.5


@pytest.mark.parametrize("step", [(-0.1, (0.0, 0.0, 0.0)), (math.nan, (0.0, 0.0, 0.0)), (0.1, (0.0, math.inf, 0.0))])
def test_the_clock_refuses_time_that_goes_back_and_sound_that_is_no_number(step):
    with pytest.raises(ValueError):
        clock.LanternClock().advance(step[0], clock.LanternControls(), True, step[1])


def test_the_record_refuses_a_clock_of_another_length():
    from rendering.native.extruded_bubble_values import lantern_values

    assert not any(any(value) for value in lantern_values((), 0).values())
    with pytest.raises(ValueError):
        lantern_values((0.0,) * (clock.NUMBERS - 1), 0)


# --- the entry ------------------------------------------------------------------------------------------------------

def _std140(fields: str, values: dict) -> bytes:
    """The block's bytes, every member by its name."""
    sizes, out = {"float": (1, 1), "vec2": (2, 2), "vec3": (3, 4), "vec4": (4, 4), "mat3": (12, 4), "mat4": (16, 4)}, []
    for kind, name in re.findall(r"^\s*(float|vec[234]|mat[34]) (\w+);", fields, re.M):
        size, align = sizes[kind]
        out += [0.0] * (-len(out) % align)
        value = np.atleast_1d(np.asarray(values[name], np.float32))
        out += list(np.pad(value.reshape(3, 3).T, ((0, 0), (0, 1))).reshape(-1)) if kind == "mat3" else list(value.T.reshape(-1))
        assert value.size == (9 if kind == "mat3" else size), name
    return np.asarray(out + [0.0] * (-len(out) % 4), np.float32).tobytes()


#: The frame's half height and half width, one unit ahead of the eye.
_HALF_TALL = math.tan(math.radians(25.0))
_HALF_WIDE = _HALF_TALL * 16.0 / 9.0
_LENS = np.array([[1.0 / _HALF_WIDE, 0, 0, 0], [0, 1.0 / _HALF_TALL, 0, 0], [0, 0, -1.0, -0.2], [0, 0, -1.0, 0]])


class _Entry:
    def __init__(self) -> None:
        from tools.gl_reference.gl_resources import compile_compute_program
        from tools.labs.render_target import OffscreenRenderTarget

        self.capture = OffscreenRenderTarget(16, 16)
        self.program = compile_compute_program(lanterns.compute_texts()["eb_lanterns.comp"], label="lanterns")
        self.glass = compile_compute_program(_GLASS, label="lanterns on glass")
        self.rows, self.bubbles, self.block, self.out = (int(gl.glGenBuffers(1)) for _ in range(4))

    def place(self, swim: float, *, colonies: int = 6, bubbles=(), levels=(0.5, 0.5, 0.5), sway=0.0, hits=(), **changes) -> tuple[np.ndarray, np.ndarray]:
        """(each lantern's four rows, each link's four rows) after one run; ``hits``: (part, age, strength)."""
        ages, strengths = np.full(24, 99.0), np.zeros(24)
        for n, (part, age, strength) in enumerate(hits):
            ages[8 * part + n], strengths[8 * part + n] = age, strength
        given = {"shells_u_projection": _LENS, "shells_u_world_to_view": np.eye(3), "shells_u_eye": (0.0, 0.0, 15.0), "shells_u_absorb": (0.0, 0.0, 0.0),
                 "beads_u_stream_world": (0.0, 1.0, 0.0), "beads_u_stream_across": (1.0, 0.0, 0.0), "beads_u_stream_depth": (0.0, 0.0, 1.0),
                 "lantern_counts": (len(bubbles), *steady(swim), sway), "lantern_levels": (*levels, 0.0),
                 **{f"lantern_ages_{i}": ages[4 * i:4 * i + 4] for i in range(6)}, **{f"lantern_hits_{i}": strengths[4 * i:4 * i + 4] for i in range(6)},
                 **{f"lantern_colour_{i}": (1.0, 1.0, 1.0) for i in range(3)}, "lantern_colonies": colonies, "lantern_size": 1.0,
                 "lantern_reach": 4.0, "lantern_glow": (0.3, 1.0), "lantern_on_glass": 1.0, "lantern_in_water": 1.0,
                 "lantern_pulse": 1.0, "lantern_hold": 1.0, **changes}
        block = _std140(lanterns._FIELDS_GLSL, given)
        gl.glBindBuffer(gl.GL_UNIFORM_BUFFER, self.block)
        gl.glBufferData(gl.GL_UNIFORM_BUFFER, len(block), block, gl.GL_DYNAMIC_DRAW)
        gl.glBindBufferBase(gl.GL_UNIFORM_BUFFER, lanterns.BLOCK_BINDING, self.block)
        poison = np.full(lanterns.BUFFER_BYTES // 4, 1.0e30, np.float32)     # nothing may be left over from a frame before
        for buffer, data, binding in ((self.rows, poison, 0), (self.bubbles, np.asarray([*bubbles, (0.0,) * 4], np.float32), 1)):
            gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, buffer)
            gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, data.nbytes, data.tobytes(), gl.GL_DYNAMIC_COPY)
            gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, binding, buffer)
        gl.glUseProgram(self.program)
        gl.glDispatchCompute(lanterns.COLONIES, lanterns.LINKS // lanterns.GROUP, 1)
        rows = self._read(self.rows, lanterns.BUFFER_BYTES // 16)
        assert np.isfinite(rows).all() and np.abs(rows).max() < 1.0e6
        split = 1 + lanterns.LIGHT_ROWS * lanterns.LIGHTS
        return (rows[1:split].reshape(lanterns.LIGHTS, lanterns.LIGHT_ROWS, 4),
                rows[split:].reshape(lanterns.COLONIES, lanterns.LINKS, lanterns.LINK_ROWS, 4))

    @staticmethod
    def _read(buffer: int, rows: int) -> np.ndarray:
        gl.glMemoryBarrier(gl.GL_ALL_BARRIER_BITS)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, buffer)
        return np.frombuffer(bytes(gl.glGetBufferSubData(gl.GL_SHADER_STORAGE_BUFFER, 0, 16 * rows)), np.float32).reshape(rows, 4)

    def shine(self, lights, *, reach: float = 4.0, pixels: float = 0.5 * 96) -> tuple[np.ndarray, np.ndarray]:
        """A shell of one unit, ten ahead, under ``lights`` ((place in view, strength) each): its face as the product lights
        it, (rows up, columns, rgb), and the lights it chose."""
        rows = np.zeros((1 + lanterns.LIGHT_ROWS * lanterns.LIGHTS, 4), np.float32)
        rows[0, :2] = len(lights), reach
        for i, (place, strength) in enumerate(lights):
            at = 1 + lanterns.LIGHT_ROWS * i
            rows[at + 1], rows[at + 2, :3] = (*place, 0.4), strength
        for buffer, data, binding in ((self.rows, rows, lanterns.LIGHT_BINDING), (self.out, np.zeros((_FACE * _FACE + 4, 4), np.float32), 5)):
            gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, buffer)
            gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, data.nbytes, data.tobytes(), gl.GL_DYNAMIC_COPY)
            gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, binding, buffer)
        gl.glUseProgram(self.glass)
        gl.glUniform1f(gl.glGetUniformLocation(self.glass, "uPixels"), pixels)
        gl.glDispatchCompute(_FACE // 8, _FACE // 8, 1)
        found = self._read(self.out, _FACE * _FACE + 4)
        assert np.isfinite(found).all()
        return found[:_FACE * _FACE, :3].reshape(_FACE, _FACE, 3), found[_FACE * _FACE:]

    def close(self) -> None:
        from tools.gl_reference.gl_resources import delete_program

        for program in (self.program, self.glass):
            delete_program(program)
        gl.glDeleteBuffers(4, [self.rows, self.bubbles, self.block, self.out])
        self.capture.close()


_FACE = 96
_GLASS = ("#version 460 core\nlayout(local_size_x = 8, local_size_y = 8) in;\n"
          "float skyNoise2(vec2 p, uint salt) { return 0.5; }\n" + lanterns.CHOICE_GLSL.replace("flat out ", "")
          + re.sub(r"flat in vec4 \w+\[4\];\n", "", lanterns.GLASS_GLSL.replace(lanterns.FALL_GLSL, "")) + f"""
layout(std430, binding = 5) writeonly buffer Out {{ vec4 found[]; }};
const int FACE = {_FACE};
uniform float uPixels;                    // the shell's radius on the screen, however fine its face is read
""" + """
void main() {
    vec4 ball = vec4(0.0, 0.0, -10.0, 1.0);
    ivec2 at = ivec2(gl_GlobalInvocationID.xy);
    lanternsFor(ball);
    vec2 p = (vec2(at) + 0.5) / float(FACE) * 2.0 - 1.0;
    float r2 = dot(p, p);
    vec3 normal = vec3(p, sqrt(max(1.0 - r2, 0.0)));
    // A shell seen from far off: every ray straight ahead.
    vec3 lit = r2 < 1.0 ? lanternsOnGlass(normal, vec3(0.0, 0.0, -1.0), ball.xyz + normal, ball, uPixels, 0.0, 0.0) : vec3(0.0);
    found[at.y * FACE + at.x] = vec4(lit, 1.0);
    if (at == ivec2(0)) for (int j = 0; j < 4; ++j) found[FACE * FACE + j] = vec4(vLanternAt[j].xyz, vLanternLight[j].r);
}
""")


@pytest.fixture(scope="module")
def entry(qt_app):
    made = _Entry()
    yield made
    made.close()


def _back(link: int) -> float:
    """How far back along its strand a light hangs (0 head, 1 tail): closer together toward both ends."""
    even = link / (lanterns.STRAND - 1)
    return even - 0.60 * math.sin(2.0 * math.pi * even) / (2.0 * math.pi)


def _lamps(links: np.ndarray) -> dict[int, list[int]]:
    """Which links of each colony are its lanterns."""
    return {colony: list(np.flatnonzero(links[colony, :, 1, 3] > 0.5)) for colony in range(lanterns.COLONIES)}


@pytest.mark.qt
def test_every_lantern_hangs_where_its_head_has_been(entry):
    """All of a chain is one path: a lantern comes to where the one before it was once it has swum the way between (in a
    picture so wide, and so far off, that nothing has to be held inside it)."""
    wide = {"shells_u_eye": (0.0, 0.0, 40.0), "shells_u_projection": np.array([[0.05, 0, 0, 0], [0, 0.05, -0.14, 0], [0, 0, -1.0, -0.2], [0, 0, -1.0, 0]])}
    lamps = _lamps(entry.place(8.0, **wide)[1])
    assert all(len(found) == lanterns.LANTERNS for found in lamps.values())
    for colony, (first, second, third) in lamps.items():
        start = lanterns.PATH * (2.3 - lanterns.STARTS[colony] % 1.0)         # none of its three changes to another path meanwhile
        lights, _links = entry.place(start, **wide)
        for later in (second, third):
            way = lanterns.CHAIN * (_back(later) - _back(first))
            moved, _links = entry.place(start + way, **wide)
            i = lanterns.LANTERNS * colony
            assert moved[i + (1 if later == second else 2), 0, :3] == pytest.approx(lights[i, 0, :3], abs=2e-3)


@pytest.mark.qt
def test_nothing_of_a_chain_comes_or_goes_in_the_light(entry):
    """Over a whole path and more no link jumps while it can be seen, and none is ever suddenly bright."""
    step, before, jumps = 0.05, None, 0
    for n in range(round(1.2 * lanterns.PATH / step)):
        _lights, links = entry.place(n * step)
        if before is not None:
            moved = np.linalg.norm(links[..., 0, :3] - before[..., 0, :3], axis=-1)
            light, was = links[..., 2, 0], before[..., 2, 0]
            jumps += int((moved > 1.0).sum())
            assert np.maximum(light, was)[moved > 1.0].max(initial=0.0) < 0.02
            assert np.abs(light - was).max() < 0.12
        before = links
    assert jumps > 0                                                          # the paths did end, unseen


@pytest.mark.qt
def test_a_chain_is_never_gone_between_its_paths(entry):
    """Its new path is begun by the head while the rest is still on the old one: at no moment is it anywhere near out."""
    lamps, light = list(lanterns.LAMPS), []
    for swim in np.arange(0.0, lanterns.PATH, 0.1):
        light.append(entry.place(float(swim), bubbles=())[1][:3, lamps, 2, 0])
    light = np.asarray(light)                                                 # (moment, colony, lantern)
    usual = np.median(light.sum(2), axis=0)
    assert (light.min(0) < 0.1 * light.max(0)).all()                         # every lantern does change, in the dark
    assert (light.sum(2).min(0) > 0.35 * usual).all()


@pytest.mark.qt
def test_the_loudest_voice_never_folds_a_strand_to_a_corner(entry):
    """Seen from the front, over two paths: all of a strand keeps the way it goes to well within a right angle."""
    widest = 0.0
    for swim in np.arange(0.0, 2.0 * lanterns.PATH, 0.4):
        links = entry.place(float(swim), levels=(0.8, 0.8, 0.8), sway=0.75)[1]
        for colony in range(3):
            strand = links[colony, :lanterns.STRAND]
            if strand[:, 2, 0].min() < 0.05:                                 # it is changing to its next path
                continue
            line = strand[:, 0, :2] / -strand[:, 0, 2:3]
            way = np.diff(line, axis=0)
            turned = np.degrees(np.unwrap(np.arctan2(way[:, 1], way[:, 0])))
            widest = max(widest, float(turned.max() - turned.min()))
    assert 30.0 < widest < 78.0, widest


@pytest.mark.qt
def test_the_strand_is_one_graded_line_that_bends_both_ways(entry):
    """At every moment of a path: no gap breaks the line, its ends are fine and its middle large, and it is an S."""
    seen = 0
    for swim in np.arange(0.0, lanterns.PATH, 1.0):
        _lights, links = entry.place(float(swim), levels=(0.0, 0.5, 0.5))    # no voice opens one end before the other
        for colony in range(lanterns.COLONIES):
            strand, motes = links[colony, :lanterns.STRAND], links[colony, lanterns.STRAND + lanterns.THREAD:]
            if strand[:, 2, 0].min() < 0.05:                                  # dark, or near the surface
                continue
            seen += 1
            places, sizes = strand[:, 0, :3], strand[:, 0, 3]
            steps = np.linalg.norm(np.diff(places, axis=0), axis=1)
            assert steps.max() < 0.14 * steps.sum() and steps[[0, -1]].max() < 0.7 * steps.max()
            middle = sizes[lanterns.LAMPS[1]]
            assert middle == sizes.max() and middle / 12.0 < sizes[[0, -1]].min() and sizes[[0, -1]].max() < middle / 6.0
            # Seen with the camera on the scene's axis: the curve leaves its own chord to one side, then to the other.
            line = places[:, :2] / -places[:, 2:3]
            chord = line[-1] - line[0]
            aside = (line - line[0]) @ (np.array([-chord[1], chord[0]]) / np.linalg.norm(chord)) / np.linalg.norm(chord)
            assert aside.max() - aside.min() > 0.10
            assert np.sort(motes[:, 0, 3])[-1] < sizes[lanterns.LAMPS[1]] / 6.0
            away = np.linalg.norm(motes[:, None, 0, :3] - places[None], axis=-1).min(1)
            # A dust that thins out: far more of them to the same room close by than in the ring round that.
            assert (away < 0.3).sum() / 0.3 ** 2 > 2.0 * ((away > 0.3) & (away < 0.6)).sum() / (0.6 ** 2 - 0.3 ** 2) > 0.0
    assert seen > 30


@pytest.mark.qt
def test_the_voice_bends_the_strand_and_never_breaks_it(entry):
    still, swung = (entry.place(12.0, sway=sway)[1][0, :lanterns.STRAND, 0, :3] for sway in (0.0, 0.6))
    moved = swung - still
    assert np.linalg.norm(moved, axis=1).max() > 0.15
    # Two lights beside each other go the same way: what they part by is less than half of what lies between them.
    assert (np.linalg.norm(np.diff(moved, axis=0), axis=1) < 0.5 * np.linalg.norm(np.diff(still, axis=0), axis=1)).all()
    steps = np.linalg.norm(np.diff(swung, axis=0), axis=1)
    assert steps.max() < 0.15 * steps.sum()


def _threads(links: np.ndarray, colony: int) -> np.ndarray:
    """A colony's two threads, head to tail: (thread, piece, row, 4)."""
    return links[colony, lanterns.STRAND:lanterns.STRAND + lanterns.THREAD].reshape(-1, 2, lanterns.LINK_ROWS, 4).swapaxes(0, 1)


@pytest.mark.qt
def test_two_faint_threads_hold_the_strand_together(entry):
    """Each a line without a gap from the head to the tail, close by the lights and far dimmer, thick and thin; a hit runs down it too."""
    links = entry.place(12.0)[1]
    lit = entry.place(12.0, hits=((0, 0.2, 1.0),))[1]
    strand = links[0, :lanterns.STRAND]
    for thread, struck in zip(_threads(links, 0), _threads(lit, 0)):
        places, light = thread[:, 0, :3], thread[:, 2, 0]
        gaps = np.linalg.norm(np.diff(places, axis=0), axis=1)
        assert (gaps < 1.6 * thread[:-1, 0, 3]).all()
        assert np.linalg.norm(places[:, None] - strand[None, :, 0, :3], axis=-1).min(1).max() < 0.45
        assert 0.0 < light.max() < 0.5 * strand[lanterns.LAMPS[1], 2, 0] and light.min() < 0.35 * light.max()
        gain = struck[:, 2, 0] / light
        assert gain.max() > 2.0 and gain[-1] < 1.1 and gain[0] < gain.max()


@pytest.mark.qt
def test_the_voice_alone_opens_the_lanterns_and_runs_warm_down_the_threads(entry):
    """No hit, no other part any louder: larger, rounder, wider halos; and a thread of a blue strand turns toward red."""
    blue = {f"lantern_colour_{i}": (0.1, 0.4, 1.0) for i in range(3)}
    quiet, sung = (entry.place(12.0, levels=(voice, 0.4, 0.4), sway=voice, **blue)[1] for voice in (0.2, 0.65))
    for colony in range(3):
        if quiet[colony, :lanterns.STRAND, 2].max(-1).min() < 0.02:
            continue
        before, after = (links[colony, list(lanterns.LAMPS)] for links in (quiet, sung))
        assert (after[:, 0, 3] > 1.5 * before[:, 0, 3]).all() and (after[:, 3, 3] > 1.2 * before[:, 3, 3]).all()
        assert (after[:, 3, 0] * after[:, 0, 3] > 1.8 * before[:, 3, 0] * before[:, 0, 3]).all()
        assert (after[:, 2, 2] > 1.4 * before[:, 2, 2]).all()
        warm = [(rows[:, :, 2, 0] / rows[:, :, 2, 2]).mean() for rows in (_threads(quiet, colony), _threads(sung, colony))]
        assert warm[1] > 3.0 * warm[0]
    # The word has only begun: the head is open and the tail not yet.
    begun = entry.place(12.0, levels=(0.65, 0.4, 0.4), sway=0.0)[1][0, list(lanterns.LAMPS), 0, 3]
    still = entry.place(12.0, levels=(0.2, 0.4, 0.4), sway=0.0)[1][0, list(lanterns.LAMPS), 0, 3]
    assert begun[0] / still[0] > 1.05 * begun[-1] / still[-1]


def _turned(turn: float, away: float):
    """A camera ``away`` from the middle, turned about it: (world to view, eye)."""
    c, s = math.cos(turn), math.sin(turn)
    return np.array([[c, 0.0, -s], [0.0, 1.0, 0.0], [s, 0.0, c]]), (away * s, 0.0, away * c)


@pytest.mark.qt
@pytest.mark.parametrize("turn, away", [(0.0, 15.0), (0.9, 15.0), (-2.2, 17.0)])
def test_no_strand_leaves_the_picture_wherever_the_camera_stands(entry, turn, away):
    """A whole path long every strand lies inside the frame, over its lowest part, and mostly on a slope
    (asked of those that are all on one path: one that is changing has no slope of its own)."""
    view, eye = _turned(turn, away)
    seen, whole, sloped = 0, 0, 0
    for swim in np.arange(0.0, lanterns.PATH, 0.5):
        links = entry.place(float(swim), sway=0.4, shells_u_world_to_view=view, shells_u_eye=eye)[1]
        for colony in range(3):
            strand = links[colony, :lanterns.STRAND]
            if strand[:, 2, 0].max() < 0.05:
                continue
            seen += 1
            across, up = (strand[:, 0, axis] / -strand[:, 0, 2] / half for axis, half in ((0, _HALF_WIDE), (1, _HALF_TALL)))
            assert np.abs(across).max() < 1.0 and up.max() < 1.0 and up.min() > -0.75
            if strand[:, 2, 0].min() > 0.05:
                whole += 1
                sloped += abs(up[0] - up[-1]) > 0.2
    assert seen > 45 and whole > 30 and sloped > 0.8 * whole


@pytest.mark.qt
def test_strands_seen_from_the_front_never_lie_on_one_another(entry):
    for swim in np.arange(0.0, 2.0 * lanterns.PATH, 0.5):
        links = entry.place(float(swim), sway=0.4)[1]
        lines = [links[colony, :lanterns.STRAND, 0, :2] / -links[colony, :lanterns.STRAND, 0, 2:3] / _HALF_TALL
                 for colony in range(3) if links[colony, :lanterns.STRAND, 2, 0].max() > 0.05]
        for i, one in enumerate(lines):
            for other in lines[:i]:
                close = np.linalg.norm(one[:, None] - other[None], axis=-1).min(1) < 0.06
                assert close.sum() <= lanterns.STRAND // 4                          # they may cross, a few lights long


@pytest.mark.qt
@pytest.mark.parametrize("colonies", [0, 1, 6])
def test_only_the_colonies_asked_for_are_there(entry, colonies):
    lights, links = entry.place(9.0, colonies=colonies)
    assert not links[colonies:].any() and not lights[lanterns.LANTERNS * colonies:].any()
    assert all(links[colony, :, 0, 3].min() > 0.0 for colony in range(colonies))


@pytest.mark.qt
def test_the_chains_swim_as_finely_after_days_and_nothing_jumps_when_the_count_goes_round(entry):
    """Seven frames at a pace of .2 units a second: every light goes as far in each, wherever the count stands."""
    for start in (3.0, 3.0 * 86400.0, 2.0 ** 24 - 3 * 0.2 / 90.0, 2.0 ** 24 + 3.0):
        at = np.array([entry.place(start + 0.2 * n / 90.0, sway=0.4)[1][:, :lanterns.STRAND, 0, :3] for n in range(7)], float)
        ways = np.linalg.norm(np.diff(at, axis=0), axis=-1).mean(axis=(1, 2))
        assert ways.min() > 0.0 and ways.max() < 1.25 * ways.min(), (start, ways)
    first, later = (entry.place(way, sway=0.4) for way in (3.0, 2.0 ** 24 + 3.0))
    assert all(np.array_equal(a, b) for a, b in zip(first, later))


@pytest.mark.qt
def test_a_chain_swims_round_a_bubble_in_its_way_and_keeps_off_the_eye(entry):
    lights, _links = entry.place(12.0)
    inside = lights[0, 0, :3]
    ball = (*(inside + (0.2, 0.1, 0.0)), 1.2)
    pushed, _links = entry.place(12.0, bubbles=(ball,))
    assert np.linalg.norm(inside - ball[:3]) < 1.2 < np.linalg.norm(pushed[0, 0, :3] - ball[:3])
    close, _links = entry.place(12.0, shells_u_eye=tuple(inside + (0.3, 0.0, 0.0)))
    assert np.linalg.norm(close[0, 1, :3]) > 3.0


@pytest.mark.qt
def test_a_hit_runs_from_the_head_to_the_tail_of_its_own_part_and_is_gone(entry):
    rest = entry.place(12.0)[1][:, :lanterns.STRAND, 2, 0]
    shown = rest[0] > 0.01
    assert shown.all()

    def lifted(age: float) -> np.ndarray:
        return entry.place(12.0, hits=((0, age, 1.0),))[1][:, :lanterns.STRAND, 2, 0]

    middles = []
    for age in (0.06, 0.2, 0.34):
        light = lifted(age)
        gain = np.where(shown, light[0] / np.maximum(rest[0], 1e-6) - 1.0, 0.0)
        assert light[1:3] == pytest.approx(rest[1:3])                         # the bass and the highs heard nothing
        assert gain.max() > 2.0 and (gain > 0.5 * gain.max()).sum() <= lanterns.STRAND // 2     # a flare, and a few lights long
        middles.append(float((gain * np.arange(lanterns.STRAND)).sum() / gain.sum()))
    assert middles[0] + 3 < middles[1] and middles[1] + 3 < middles[2]
    assert lifted(clock.HIT_LIFE) == pytest.approx(rest, rel=0.05, abs=1e-3)


@pytest.mark.qt
def test_the_loudest_music_leaves_a_lantern_room_to_grow(entry):
    def brightest(strength: float) -> float:
        return float(entry.place(12.0, levels=(1.0, 1.0, 1.0), hits=[(0, 0.05 + clock.HIT_APART * n, strength) for n in range(8)])[1][0, :, 2, 0].max())

    assert brightest(0.0) < brightest(0.5) < brightest(1.0) < 3.8


# --- the light on glass ---------------------------------------------------------------------------------------------

def _middle(face: np.ndarray) -> np.ndarray:
    """Where on the face the light lies: its middle, across and up (-1..1)."""
    light = face.sum(-1) ** 2
    places = (np.arange(_FACE) + 0.5) / _FACE * 2.0 - 1.0
    return np.array([(light.sum(0) * places).sum(), (light.sum(1) * places).sum()]) / light.sum()


@pytest.mark.qt
def test_the_reflection_stands_on_the_lanterns_side_and_slides_round_with_it(entry):
    for turn in np.linspace(0.0, 2.0 * np.pi, 9)[:-1]:
        way = np.array([math.cos(turn), math.sin(turn)])
        face, _chosen = entry.shine([((*(1.8 * way), -10.0), 1.0)])
        middle = _middle(face)
        assert np.dot(middle, way) > 0.45 and abs(middle[0] * way[1] - middle[1] * way[0]) < 0.12


@pytest.mark.qt
def test_it_is_a_reflection_and_never_a_wash(entry):
    """Beside a lantern the rim is bright, the middle of the shell as clear as without it."""
    places = (np.arange(_FACE) + 0.5) / _FACE * 2.0 - 1.0
    r = np.hypot(places[None], places[:, None])
    face = entry.shine([((1.7, 0.4, -10.0), 1.0)])[0].max(-1)
    assert face[(r > 0.8) & (r < 1.0)].max() > 1.0
    assert face[r < 0.6].max() < 0.02


@pytest.mark.qt
def test_it_falls_away_with_distance_and_many_lanterns_never_burn_out_the_glass(entry):
    faces = [entry.shine([((away, 0.0, -10.0), 1.0)])[0] for away in (1.3, 2.0, 3.0, 6.0, 12.0, 40.0)]
    peaks, sums = [float(face.max()) for face in faces], [float(face.sum()) for face in faces]
    assert all(a > b for a, b in zip(peaks, peaks[1:]))                       # close by it is a shorter piece of the rim, not a dimmer one
    assert sums[2] > 2.0 * sums[3] > 8.0 * sums[4] and sums[-1] < 1e-3 * sums[0]
    # A hit still shows on glass right beside its lantern.
    assert entry.shine([((1.5, 0.0, -10.0), 1.5)])[0].max() > 1.2 * entry.shine([((1.5, 0.0, -10.0), 0.6)])[0].max()
    crowd = [((1.3 * math.cos(n), 1.3 * math.sin(n), -10.0), 3.5) for n in range(lanterns.LIGHTS)]
    assert entry.shine(crowd)[0].max() <= 3.4
    for place in ((0.0, 0.0, -10.0), (0.0, 0.0, -11.5), (0.0, 0.0, -8.5), (0.3, 0.0, -10.2)):      # inside, behind, before, off the middle
        assert entry.shine([(place, 3.0)])[0].max() <= 3.4
    assert not entry.shine([])[0].any()


@pytest.mark.qt
def test_a_bead_never_becomes_a_disc_of_a_lanterns_light(entry):
    """The same light on a string of beads: a glint on each, a small part of what a bubble shows, and not all over it."""
    light = [((1.6, 0.3, -10.0), 1.5)]
    bubble, bead, speck = (entry.shine(light, pixels=pixels)[0].max(-1) for pixels in (60.0, 9.0, 4.0))
    face = np.hypot(*np.meshgrid(*2 * [(np.arange(_FACE) + 0.5) / _FACE * 2.0 - 1.0])) < 1.0
    assert 0.0 < bead[face].mean() < 0.6 * bubble[face].mean() and bead.max() < 0.4 * bubble.max()
    assert 0.0 < speck[face].mean() < 0.6 * bubble[face].mean() and speck.max() < 0.4 * bubble.max()


@pytest.mark.qt
def test_the_four_strongest_are_shown_and_one_takes_anothers_place_from_nothing(entry):
    def ring(last: float):
        return [((2.0 + 0.5 * n, 0.0, -10.0), 1.0) for n in range(4)] + [((2.0 + last, 0.0, -10.0), 1.0)]

    chosen = entry.shine(ring(4.0))[1]
    assert sorted(chosen[:, 0]) == pytest.approx([2.0, 2.5, 3.0, 3.5])
    # The fifth as near as the fourth: either may be shown, and both are at nothing.
    weakest = entry.shine(ring(1.5001))[1][3]
    assert weakest[3] == pytest.approx(0.0, abs=1e-2) and chosen[0, 3] > 0.5
    a, b = entry.shine(ring(1.501))[0], entry.shine(ring(1.499))[0]
    assert np.abs(a - b).max() < 0.02


# --- the program ----------------------------------------------------------------------------------------------------

def _names(program: dict) -> set[str]:
    names = {item.name for kind in ("passes", "streams", "buffers", "images") for item in program[kind] if hasattr(item, "name")}
    return {name for name in names if "lantern" in name}


@pytest.mark.parametrize("base", [(4, False, False), (4, False, True), (4, True, False)])
def test_without_lanterns_no_pass_buffer_or_stream_of_them_is_there(base):
    from rendering.native.extruded_bubble_program import program

    off, on = program(base), program((*base, "lanterns"))
    assert not _names(off) and {"lanterns_place", "lanterns_behind", "lanterns_front"} <= _names(on)
    assert len(on["targets"]) == len(off["targets"]) and len(on["passes"]) == len(off["passes"]) + 3
    assert set(off["unread"]) - set(on["unread"]) >= {"lantern_counts", "lantern_levels"}


@pytest.mark.qt
@pytest.mark.skipif(not (os.name == "nt" and _MODULE.is_dir()), reason="the native core module is not built here")
def test_drawn_the_lanterns_are_seen_light_the_glass_and_off_are_not_there(native_core):
    from core.settings.default_contract import require_canonical_default
    from rendering.quick.visualizer.native_capture import CaptureIdentity
    from tools._native_snapshot_capture import open_capture
    from ui.studio.extruded_bubble_adapter import ExtrudedBubbleStudioEvaluator
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    size = (480, 270)
    extent = tuple(map(float, size))
    capture, presentation = open_capture(*size), studio_presentation("extruded_bubble", extent, extent, (), dpr=1.0)
    evaluator, counter = ExtrudedBubbleStudioEvaluator(), iter(range(1, 1000))
    fixture = evaluator.fixtures()[0].id
    base = {**dict(require_canonical_default("widgets.spotify_visualizer")), _P + "large_bubbles": (24, 24)}

    def drawn(revision: int, **changes):
        evaluator.select(fixture)
        frame = evaluator.evaluate(4.0, {**base, **{_P + key: value for key, value in changes.items()}}, revision=revision)
        rows = capture.capture(studio_snapshot(frame, presentation, next(counter)), CaptureIdentity("extruded_bubble"), size, dpr=1.0)
        return np.asarray(rows)[..., :3].astype(int)

    try:
        plain = drawn(1)
        unused = drawn(2, lanterns_glow=(2.0, 2.5), lanterns_colonies=6, lanterns_on_glass=2.0)
        dark = drawn(3, lanterns=True, lanterns_colonies=6, lanterns_on_glass=0.0)
        lit = drawn(4, lanterns=True, lanterns_colonies=6, lanterns_on_glass=2.0)
    finally:
        capture.close()
    assert np.array_equal(plain, unused)                                     # off, their other controls draw nothing
    assert (np.abs(dark - plain).sum(-1) > 24).mean() > 0.001
    glass = lit - dark
    assert (glass.sum(-1) > 12).mean() > 0.001 and glass.min() > -12          # light on glass adds, it takes nothing away
