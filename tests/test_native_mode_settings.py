"""A mode's settings, whole and by their numbers alone (ABI 94; audit of the native core, 24 Dec, finding 7).

A transition gives its scene new settings at every frame, and only their numbers are new. They go over as numbers under
the names and shapes the core holds; whatever is not that goes over whole and is checked against the program. The
pictures are ``native/core/python/spared_work_check.py``'s ``numbers`` round, on a GPU."""
from __future__ import annotations

import math
import re
import struct
import sys
from pathlib import Path

import pytest

from rendering.native.mode import ModePass, NativeMode, PassGeometry
from rendering.native.program_values import HeldSettings
from tests import native_core_sources
from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "native" / "core" / "python"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

VALUES = {"u_tint": [0.5, 0.25, 0.75, 1.0], "u_gain": 0.5, "u_steps": (1, 2.0, True)}


def _doubles(data: bytes) -> list[float]:
    return list(struct.unpack(f"{len(data) // 8}d", data))


# --------------------------------------------------------------------------------------------------- the numbers' packing

def test_the_numbers_go_over_in_the_order_of_their_names():
    held = HeldSettings(7, VALUES)
    assert held.shape == 7
    assert _doubles(held.numbers(VALUES)) == [0.5, 1.0, 2.0, 1.0, 0.5, 0.25, 0.75, 1.0]
    turned = dict(reversed(list(VALUES.items())))
    assert held.numbers(turned) == held.numbers(VALUES)                    # the mapping's own order says nothing
    sign = _doubles(held.numbers(dict(VALUES, u_gain=-0.0)))[0]
    assert sign == 0.0 and math.copysign(1.0, sign) < 0.0


@pytest.mark.parametrize("other", (
    {"u_gain": 0.5}, dict(VALUES, u_more=1.0), {**{k: v for k, v in VALUES.items() if k != "u_gain"}, "u_other": 1.0},
    dict(VALUES, u_steps=[1.0, 2.0]), dict(VALUES, u_gain=[0.5]), dict(VALUES, u_tint=0.5), dict(VALUES, u_gain="0.5"),
    dict(VALUES, u_gain=None), dict(VALUES, u_gain=10 ** 400)))
def test_other_names_and_shapes_have_no_numbers_to_give(other):
    assert HeldSettings(7, VALUES).numbers(other) is None


# ------------------------------------------------------------------------------------------------------- the face

class _Core:
    """What the core answers, as far as the face relies on it: a number for each list of names and shapes it takes, and
    numbers taken only under the last one."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.shape = 0
        self.refuses = False

    def _whole(self, *call):
        if self.refuses:
            raise ValueError("refused")
        self.calls.append(call)
        self.shape += 1
        return self.shape

    def composite_mode_program(self, _handle, _declared, _packs, *settings):
        return self._whole("program", *settings)

    def composite_mode_settings(self, _handle, settings):
        return self._whole("settings", settings)

    def composite_mode_numbers(self, _handle, shape, numbers):
        taken = shape == self.shape
        self.calls.append(("numbers" if taken else "not taken", _doubles(numbers)))
        return taken


class _Composite:
    def _live(self):
        return 1


def _face(core: _Core) -> NativeMode:
    mode = NativeMode(core, _Composite())
    mode.program((ModePass("p", b"", "replace"),), VALUES)
    return mode


def _said(core: _Core) -> list[str]:
    return [call[0] for call in core.calls]


def test_settings_under_the_held_names_go_over_as_numbers_and_any_others_whole():
    core = _Core()
    mode = _face(core)
    mode.settings(dict(VALUES, u_gain=0.75))
    assert core.calls[-1] == ("numbers", [0.75, 1.0, 2.0, 1.0, 0.5, 0.25, 0.75, 1.0])
    mode.settings(dict(VALUES, u_more=1.0))
    mode.settings(dict(VALUES, u_more=2.0))
    assert _said(core) == ["program", "numbers", "settings", "numbers"]


def test_what_the_core_no_longer_holds_is_given_whole():
    core = _Core()
    mode = _face(core)
    core.shape += 1                                                        # the core holds others by now
    mode.settings(VALUES)
    assert _said(core) == ["program", "not taken", "settings"]
    mode.settings(dict(VALUES, u_gain=1.0))
    assert _said(core)[-1] == "numbers"


def test_a_refused_change_leaves_what_the_face_holds():
    core = _Core()
    mode = _face(core)
    core.refuses = True
    with pytest.raises(ValueError, match="refused"):
        mode.settings({"u_other": 1.0})
    mode.settings(dict(VALUES, u_gain=1.0))
    assert _said(core) == ["program", "numbers"]


# ------------------------------------------------------------------------------------------------------- the core's text

_LOOKUPS = (r"\bmemberIndex\(", r"\bcontains\(", r"\bindexOf\(", r"\.members\(\)", r"\bprogramNames\(", r"\bcheck\(",
            r"\bfromJson\(")


def _lookups(text: str) -> list[str]:
    return [pattern for pattern in _LOOKUPS if re.search(pattern, text)]


def test_new_numbers_look_no_name_up_and_check_no_program():
    for signature in ("bool PackedSettings::put(", "bool ModeSource::setNumbers(", "bool ModeSource::takeNumbers("):
        assert _lookups(native_core_sources.body(signature)) == [], signature
    assert _lookups(native_core_sources.body("SettingPlaces ModeProgram::settingPlaces("))   # the control: they are here


def test_only_what_a_build_reads_lets_a_failed_one_be_tried_again():
    """The two numbers a build reads (``post_stages.h`` and ``compute_passes.h`` name them) are marked where the places
    are found, and only a marked one that changed moves the build's own count."""
    places = native_core_sources.body("SettingPlaces ModeProgram::settingPlaces(")
    assert "pass.stage == StageKind::Defocus && name == kDefocusLevelMember" in places
    assert "b.bytes.kind == DrawCount::Kind::Named && b.bytes.name == key" in places
    take = native_core_sources.body("bool ModeSource::takeNumbers(")
    assert re.search(r"\+\+m_generation;\s*if \(build\)\s*\+\+m_buildGeneration;", take)


# ------------------------------------------------------------------------------------------------------- the built core

BAND = """#version 440
layout(location = 0) out vec4 colour;
layout(std140, binding = 18) uniform Band { vec4 u_tint; float u_gain; float u_steps[3]; };
void main() { colour = vec4(u_tint.rgb * u_gain + vec3(u_steps[0], u_steps[1], u_steps[2]), u_tint.a); }
"""


@pytest.fixture
def still(qt_app, tmp_path):
    if not BUILT:
        pytest.skip(NOT_BUILT)
    import shiboken6
    from PySide6.QtQuick import QQuickItem

    import probe_rings
    from rendering import native

    core = native.load(MODULE_DIR)
    pack = probe_rings.bake(BAND, "settings_band.frag", tmp_path)
    root = QQuickItem()                                                    # no window: nothing is built or shown
    mode = core.mode(root)
    mode.still()
    mode.program((ModePass("band", pack, "replace"),), VALUES)
    try:
        yield core.module, mode, pack
    finally:
        mode.composite.destroy()
        shiboken6.delete(root)


def _given(mode) -> dict:
    return mode.state()["settings"]


@pytest.mark.qt
def test_the_core_takes_numbers_under_the_names_it_holds(still):
    module, mode, _pack = still
    held = mode._held
    assert held is not None and mode.state()["ready"]
    handle = mode._handle()
    numbers = held.numbers(dict(VALUES, u_gain=-0.0, u_steps=[3.0, 4.0, 5.0]))
    assert module.composite_mode_numbers(handle, held.shape, numbers) is True
    assert _given(mode) == {"u_gain": "-0", "u_steps": [3, 4, 5], "u_tint": [0.5, 0.25, 0.75, 1]}
    kept = _given(mode)
    assert module.composite_mode_numbers(handle, held.shape + 1, numbers) is False        # another list of names
    assert module.composite_mode_numbers(handle, held.shape, numbers[:-8]) is False       # one number short
    with pytest.raises(ValueError, match="doubles"):
        module.composite_mode_numbers(handle, held.shape, numbers[:-1])
    assert _given(mode) == kept


@pytest.mark.qt
@pytest.mark.parametrize("bad", (1e60, float("nan"), float("inf")))
def test_a_number_that_fits_no_member_is_refused_with_all_that_came_with_it(still, bad):
    _module, mode, _pack = still
    kept = _given(mode)
    with pytest.raises(ValueError, match="u_steps"):
        mode.settings(dict(VALUES, u_gain=0.25, u_steps=[1.0, bad, 0.0]))
    assert _given(mode) == kept
    mode.settings(dict(VALUES, u_gain=0.25))
    assert _given(mode)["u_gain"] == 0.25


#: Every pass has a ``u_gain`` of its own: nothing draws the plain one.
OVERRIDDEN = {**VALUES, "u_gain@band": 0.25}


@pytest.mark.qt
@pytest.mark.parametrize("bad", (1e60, float("nan"), float("inf")))
def test_a_number_every_pass_overrides_is_asked_as_if_it_were_drawn(still, bad):
    module, mode, _pack = still
    mode.settings(OVERRIDDEN)
    held, kept = mode._held, _given(mode)
    with pytest.raises(ValueError, match="u_gain"):
        module.composite_mode_numbers(mode._handle(), held.shape, held.numbers(dict(OVERRIDDEN, u_gain=bad)))
    assert _given(mode) == kept
    fits = held.numbers(dict(OVERRIDDEN, u_gain=0.75))                     # the control: one that fits is taken
    assert module.composite_mode_numbers(mode._handle(), held.shape, fits) is True
    assert _given(mode)["u_gain"] == 0.75 and _given(mode)["u_gain@band"] == 0.25


@pytest.mark.qt
@pytest.mark.parametrize("bad", (1e60, [1.0, 2.0, 3.0]))
def test_and_so_are_settings_given_whole(still, bad):
    _module, mode, _pack = still
    kept = _given(mode)
    with pytest.raises(ValueError, match="u_gain"):
        mode.settings(dict(OVERRIDDEN, u_gain=bad))
    assert _given(mode) == kept
    mode.settings(OVERRIDDEN)
    assert _given(mode)["u_gain@band"] == 0.25


CORNERS = """#version 440
void main() { gl_Position = vec4(gl_VertexIndex % 2, gl_VertexIndex / 2, 0.0, 1.0); }
"""


@pytest.mark.qt
def test_a_list_given_for_a_draws_count_is_refused_by_name(still, tmp_path):
    """It was taken, and the draw had no instances: nothing on screen and not a word."""
    import probe_rings

    _module, mode, pack = still
    corners = probe_rings.bake(CORNERS, "settings_corners.vert", tmp_path)
    counted = ModePass("band", pack, "replace", geometry=PassGeometry(corners, topology="triangle_strip", vertices=4,
                                                                      instances="u_quads"))
    mode.program((counted,), dict(VALUES, u_quads=2))
    with pytest.raises(ValueError, match="u_quads"):
        mode.settings(dict(VALUES, u_quads=[2.0, 2.0]))
    assert _given(mode)["u_quads"] == 2
    mode.settings(dict(VALUES, u_quads=3))                                 # the control: one number is taken
    assert _given(mode)["u_quads"] == 3


@pytest.mark.qt
def test_the_same_names_keep_their_number_and_a_program_without_a_record_takes_none(still):
    module, mode, pack = still
    shape = mode._held.shape
    text = '{"u_gain":2,"u_steps":[1,2,3],"u_tint":[1,1,1,1]}'
    assert module.composite_mode_settings(mode._handle(), text) == shape
    with pytest.raises(ValueError, match="u_spare"):
        mode.settings(dict(VALUES, u_spare=1.0))
    assert mode._held.shape == shape and _given(mode)["u_gain"] == 2
    mode.still(False)                                                      # neither a stream nor a still: nothing to draw
    numbers = mode._held.numbers(VALUES)
    assert module.composite_mode_numbers(mode._handle(), shape, numbers) is False
    mode.settings(VALUES)                                                  # given whole, as before
    assert _given(mode)["u_gain"] == 0.5
    mode.still()
    assert module.composite_mode_numbers(mode._handle(), mode._held.shape, numbers) is True
    mode.program((ModePass("band", pack, "replace"),), dict(VALUES, u_steps=[9.0, 0.0, 0.0]))
    assert _given(mode)["u_steps"] == [9, 0, 0]
