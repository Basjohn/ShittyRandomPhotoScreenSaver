"""An item's unpacked shaders (19 Dec): a mode's program sent again (a preset that turns one of its stages on or off)
reuses the shaders its last two programs unpacked, and lets go of the rest. The module is compiled only on GitHub;
without ``release/native_module`` these tests skip and say so."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
MODULE_DIR = ROOT / "release" / "native_module"
BUILT = os.name == "nt" and (MODULE_DIR / f"{loader.MODULE_NAME}.pyd").is_file()

pytestmark = pytest.mark.skipif(
    not BUILT,
    reason=f"the native core is not built in this checkout: no release/native_module/{loader.MODULE_NAME}.pyd",
)


@pytest.fixture(scope="module")
def core():
    return loader.load(MODULE_DIR)


def _program(*mode_ids: str) -> tuple[str, list[bytes]]:
    from rendering.native.mode import ModePass, program_json
    from rendering.native.program_values import mode_fragment_pack

    return program_json([ModePass(mode_id, mode_fragment_pack(mode_id)) for mode_id in mode_ids])


def _counts(core, *programs) -> list[tuple[int, int]]:
    return [tuple(pair) for pair in core.module.mode_program_unpacked_counts(list(programs))]


def test_a_variant_sent_again_unpacks_nothing_it_already_holds(core):
    # Two variants sharing one pass (as Extruded Bubble's do): B unpacks only its own pass; A again unpacks nothing.
    a, b = _program("spectrum", "devcurve"), _program("spectrum", "oscilloscope")
    assert [unpacked for _held, unpacked in _counts(core, a, b, a, b)] == [2, 3, 3, 3]


def test_the_shaders_two_programs_back_are_let_go(core):
    spectrum, devcurve, oscilloscope = _program("spectrum"), _program("devcurve"), _program("oscilloscope")
    assert _counts(core, spectrum, devcurve, devcurve, oscilloscope, oscilloscope, oscilloscope) == [
        (1, 1), (2, 2), (1, 2), (2, 3), (1, 3), (1, 3)]
    # The control: with nothing reused every program unpacks every pack (the counts climb by each pass).
    assert [unpacked for _held, unpacked in _counts(core, spectrum, devcurve, oscilloscope, spectrum)] == [1, 2, 3, 4]


def test_a_shared_shader_describes_the_same_program(core):
    # A shader taken from the item's held ones lays the program out as a fresh one does.
    from rendering.native.mode import ModePass
    from rendering.native.program_values import mode_fragment_pack

    passes = [ModePass("devcurve", mode_fragment_pack("devcurve"))]
    assert core.mode_program_layout(passes) == core.mode_program_layout(passes)
