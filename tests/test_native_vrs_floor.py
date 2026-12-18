"""Waveform's floor VRS (Docs/Tasks/Small_Changes.md box 2.2; rules: Native_Core_Vulkan_Performance_Research.md 6.2).

The 3D Quality toggle ``scene3d.waveform_ribbon_vrs`` (Auto: On at every tier) resolves at the activation into the
frame's ``scene3d_vrs``; Waveform's program variant carries it and the floor pass asks the native core for its coarse
rate (``WAVEFORM_FLOOR_SHADING_RATE``) only while it is on: off, the program is the program it was. The core admits
the rate only where QRhi reports VariableRateShading and the rate at the pass's sample count, its pipelines declare
UsesShadingRate, and its draws set the rate and return to 1x1. The device's half is the A/B on a built module.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_native_waveform_route import _snapshot

ROOT = Path(__file__).resolve().parents[1]


def _rate(entry):
    """A draw pass's shading rate (compute entries and steps draw no fragments and carry none)."""
    return getattr(entry, "shading_rate", None)


def _with_vrs(snapshot, on: bool):
    from widgets.spotify_visualizer.render_state import freeze_render_fields

    state = snapshot.logical.mode_state
    parameters = freeze_render_fields({**dict(state.parameters), "scene3d_vrs": on})
    return SimpleNamespace(logical=SimpleNamespace(mode_state=replace(state, parameters=parameters),
                                                   mode_id="waveform_ribbon"), presentation=None)


def _floor_declaration(vrs: bool):
    from rendering.native.mode import program_json
    from rendering.quick.visualizer.native_route import waveform_program, waveform_variant

    program = waveform_program(waveform_variant(_with_vrs(_snapshot(), vrs)))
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


def test_only_the_floor_asks_for_a_coarse_rate_and_only_while_vrs_is_on():
    passes, declared = _floor_declaration(True)
    from rendering.quick.visualizer.native_route import WAVEFORM_FLOOR_SHADING_RATE

    assert passes["floor"].shading_rate == WAVEFORM_FLOOR_SHADING_RATE in ("2x1", "2x2")
    # The VRS matrix: ribbons, strands, sparks and beads stay at full rate.
    assert {name for name, p in passes.items() if _rate(p) is not None} == {"floor"}
    plain_passes, plain = _floor_declaration(False)
    assert all(_rate(p) is None for p in plain_passes.values())
    assert '"shading_rate"' not in plain and '"shading_rate"' in declared
    # Negative control: the two programs differ by that key alone.
    assert declared.replace(f', "shading_rate": "{WAVEFORM_FLOOR_SHADING_RATE}"', "") == plain


def test_the_frames_resolved_toggle_is_the_programs_variant():
    from rendering.quick.visualizer.native_route import waveform_variant

    assert waveform_variant(_with_vrs(_snapshot(), True))[1] is True
    assert waveform_variant(_with_vrs(_snapshot(), False))[1] is False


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
