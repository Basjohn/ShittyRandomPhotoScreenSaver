"""An item's unpacked shaders (19 Dec): a mode's program sent again (a preset that turns one of its stages on or off)
reuses the shaders its last two programs unpacked, and lets go of the rest. The module is compiled only on GitHub;
without ``release/native_module`` these tests skip and say so."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT

pytestmark = pytest.mark.skipif(
    not BUILT,
    reason=NOT_BUILT,
)


@pytest.fixture(scope="module")
def core():
    return loader.load(MODULE_DIR)


def _program(*mode_ids: str) -> tuple[str, list[bytes]]:
    from rendering.native.mode import ModePass, program_json
    from rendering.native.program_values import mode_fragment_pack

    # Any third shader will do that asks for no texture; the modes have two.
    void = ROOT / "rendering/quick/qml/shaders/transitions/block_spins_void.frag.qsb"
    return program_json([ModePass(name, void.read_bytes() if name == "block_spins_void" else mode_fragment_pack(name))
                         for name in mode_ids])


def _counts(core, *programs) -> list[tuple[int, int]]:
    return [tuple(pair) for pair in core.module.mode_program_unpacked_counts(list(programs))]


def test_a_variant_sent_again_unpacks_nothing_it_already_holds(core):
    # Two variants sharing one pass (as Extruded Bubble's do): B unpacks only its own pass; A again unpacks nothing.
    a, b = _program("spectrum", "devcurve"), _program("spectrum", "block_spins_void")
    assert [unpacked for _held, unpacked in _counts(core, a, b, a, b)] == [2, 3, 3, 3]


def test_the_shaders_two_programs_back_are_let_go(core):
    spectrum, devcurve, block_spins_void = _program("spectrum"), _program("devcurve"), _program("block_spins_void")
    assert _counts(core, spectrum, devcurve, devcurve, block_spins_void, block_spins_void, block_spins_void) == [
        (1, 1), (2, 2), (1, 2), (2, 3), (1, 3), (1, 3)]
    # The control: with nothing reused every program unpacks every pack (the counts climb by each pass).
    assert [unpacked for _held, unpacked in _counts(core, spectrum, devcurve, block_spins_void, spectrum)] == [1, 2, 3, 4]


def _ahead(core, packs) -> tuple[int, int]:
    return tuple(core.module.mode_shaders_ahead(list(packs)))


def _no_set_left(core) -> None:
    """Another program's set, taken: whatever a test left asked for is gone."""
    other = _program("block_spins_void")
    _ahead(core, other[1])
    _counts(core, other)


def test_shaders_unpacked_ahead_are_taken_by_the_program_and_then_let_go(core):
    """27 Dec: the first program of the start unpacked its shaders on the interface's thread, 30 ms of one frame."""
    _no_set_left(core)
    a = _program("spectrum", "devcurve")
    assert _ahead(core, a[1]) == (2, 2)
    assert _counts(core, a, a) == [(2, 0), (2, 0)]              # the item holds both and has unpacked neither
    assert _counts(core, a) == [(2, 2)]                         # taken once, so gone: another item does it itself


def test_a_set_asked_for_by_two_displays_waits_for_both(core):
    _no_set_left(core)
    a = _program("spectrum", "devcurve")
    assert _ahead(core, a[1]) == (2, 2) and _ahead(core, a[1]) == (0, 2)
    assert [_counts(core, a) for _ in range(3)] == [[(2, 0)], [(2, 0)], [(2, 2)]]


def test_another_programs_set_replaces_it_and_what_is_missing_is_unpacked_by_the_item(core):
    _no_set_left(core)
    a, b = _program("spectrum", "devcurve"), _program("spectrum", "block_spins_void")
    _ahead(core, a[1])
    assert _ahead(core, b[1]) == (2, 2)
    assert _counts(core, a) == [(2, 1)]


def test_what_is_no_shader_is_passed_over(core):
    _no_set_left(core)
    a = _program("spectrum")
    stage = bytes((3, 2, 0x23, 7)) + bytes(60)                  # a mesh shader's stage comes as SPIR-V
    assert _ahead(core, [b"", stage, b"no shader", *a[1]]) == (2, 1)
    assert _counts(core, a) == [(1, 0)]
    with pytest.raises(TypeError):
        core.module.mode_shaders_ahead(["text"])


def test_a_program_given_while_its_shaders_are_unpacked_is_whole(core):
    """The pool may still be at it when the item comes: it takes what is there and unpacks the rest."""
    from concurrent.futures import ThreadPoolExecutor

    _no_set_left(core)
    a = _program("spectrum", "devcurve", "block_spins_void")
    with ThreadPoolExecutor(1) as pool:
        for _ in range(60):
            asked = pool.submit(_ahead, core, a[1])
            ((held, unpacked),) = _counts(core, a)
            assert held == 3 and 0 <= unpacked <= 3
            asked.result(timeout=10)
    _no_set_left(core)
    assert _counts(core, a) == [(3, 3)]
