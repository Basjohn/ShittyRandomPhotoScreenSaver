"""The floor VRS A/B (Docs/Tasks/Small_Changes.md box 2.2; rules: Native_Core_Vulkan_Performance_Research.md 6.2).

Under ``--vrs`` Waveform's floor pass asks the native core for a 2x2 per-draw shading rate; without it the program is
the program it was (frozen runs and their digests untouched). The core admits the rate only where QRhi reports
VariableRateShading and the rate at the pass's sample count, its pipelines declare UsesShadingRate, and its draws set
the rate and return to 1x1. The device's half is proved by the A/B on a built module; this file holds the contract.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_native_waveform_route import _snapshot

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def flags():
    from core.diagnostics import experiment_flags as ef

    before = ef._ACTIVE
    yield ef
    ef._ACTIVE = before


def _rate(entry):
    """A draw pass's shading rate (compute entries and steps draw no fragments and carry none)."""
    return getattr(entry, "shading_rate", None)


def _floor_declaration(ef, argv):
    from rendering.native.mode import program_json
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    ef.activate_experiment_flags(ef.parse_experiment_flags(argv))
    program = waveform_program(waveform_variant(_snapshot()))
    passes = {p.name: p for p in program["passes"]}
    declared, _packs = program_json(program["passes"], program["targets"], program["streams"],
                                    images=program["images"])
    return passes, declared


def test_a_pass_declares_a_shading_rate_only_when_it_asks_for_one():
    from rendering.native.mode import SHADING_RATES, ModePass

    assert {"2x1", "2x2"} <= set(SHADING_RATES)
    assert "shading_rate" not in ModePass("plain", b"").declaration()
    assert ModePass("coarse", b"", shading_rate="2x2").declaration()["shading_rate"] == "2x2"
    with pytest.raises(ValueError):
        ModePass("unknown", b"", shading_rate="3x3")


def test_only_the_floor_asks_for_a_coarse_rate_and_only_under_the_experiment(flags):
    passes, declared = _floor_declaration(flags, ["--vrs"])
    from rendering.quick.visualizer.native_route import WAVEFORM_FLOOR_SHADING_RATE

    assert passes["floor"].shading_rate == WAVEFORM_FLOOR_SHADING_RATE in ("2x1", "2x2")
    # The VRS matrix: ribbons, strands, sparks and beads stay at full rate.
    assert {name for name, p in passes.items() if _rate(p) is not None} == {"floor"}
    plain_passes, plain = _floor_declaration(flags, [])
    assert all(_rate(p) is None for p in plain_passes.values())
    assert '"shading_rate"' not in plain and '"shading_rate"' in declared
    # Negative control: the two programs differ by that key alone.
    assert declared.replace(f', "shading_rate": "{WAVEFORM_FLOOR_SHADING_RATE}"', "") == plain


def test_the_experiment_flag_is_parsed_and_kept_out_of_the_saver_arguments(flags):
    assert flags.parse_experiment_flags(["--vrs"]).vrs is True
    assert flags.parse_experiment_flags([]).vrs is False
    both = flags.parse_experiment_flags(["--gpu-pass-timing", "--vrs"])
    assert both.gpu_pass_timing and both.vrs                         # each flag its own branch
    assert not flags.parse_experiment_flags(["--gpu-pass-timing"]).vrs
    assert flags.experiment_flag_tokens(["/s", "--vrs"]) == ("--vrs",)
    flags.activate_experiment_flags(flags.parse_experiment_flags(["--vrs"]))
    assert flags.vrs_admitted() is True


def test_the_core_admits_the_rate_per_device_and_returns_to_full_rate_after_the_pass():
    source = (ROOT / "native/core/src/mode_content.cpp").read_text(encoding="utf-8")
    assert 'QStringLiteral("shading_rate")' in source                 # the parse admits the key
    from rendering.native.mode import SHADING_RATES

    parse = source.split('o.contains(QStringLiteral("shading_rate"))', 1)[1].split("pass.shadingRate =", 1)[0]
    assert all(f'QStringLiteral("{rate}")' in parse for rate in SHADING_RATES)   # the same rates as Python's
    assert "QRhi::VariableRateShading" in source and "supportedShadingRates(samples)" in source
    assert source.count("flags |= QRhiGraphicsPipeline::UsesShadingRate") == 2   # both pass builders
    draw = source.split("void ModeContent::drawPass(", 1)[1].split("\nbool ModeContent::", 1)[0]
    assert "cb->setShadingRate(pass.shadingRate);" in draw
    assert "cb->setShadingRate(QSize(1, 1));" in draw                # no rate outlives the pass
    assert draw.count("coarseRate();") == 2                           # after each pipeline bind
