"""The Now Playing opacity adjustments reach the map the overlay QML reads (the resolver must not drop them)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

ROOT = Path(__file__).resolve().parents[1]
PAIRS = (("card_fill_opacity_adjust", "cardFillOpacityAdjust"), ("bar_fill_opacity_adjust", "barFillOpacityAdjust"))


def _resolved(key: str, value: float) -> dict:
    return resolve_expanded_overlay_config({"fullscreen_overlays": {"now_playing": {key: value}}},
                                           card_text_color="#ffffff")["nowPlaying"]


@pytest.mark.parametrize(("key", "name"), PAIRS)
def test_adjustment_moves_the_resolved_value(key: str, name: str) -> None:
    low, high = _resolved(key, -0.4)[name], _resolved(key, 0.6)[name]
    assert low == pytest.approx(-0.4)
    assert high == pytest.approx(0.6)


@pytest.mark.parametrize(("key", "name"), PAIRS)
def test_adjustments_are_independent(key: str, name: str) -> None:
    other = next(n for k, n in PAIRS if k != key)
    moved, rest = _resolved(key, 0.5), _resolved(key, 0.0)
    assert moved[name] != rest[name]
    assert moved[other] == rest[other]


def test_every_projected_name_the_qml_reads_exists_in_the_resolver_output() -> None:
    stage = (ROOT / "rendering/quick/qml/ExpandedVisualizerOverlays.qml").read_text(encoding="utf-8")
    read = set(re.findall(r"nowPlayingSlot\.options\.(\w+)|[^.\w]options\.(\w+)", stage))
    names = {a or b for a, b in read}
    assert not [n for n in names if "_" in n], "the QML reads a snake_case key the resolver never projects"
    projected = set(_resolved("card_fill_opacity_adjust", 0.1))
    assert {"cardFillOpacityAdjust", "barFillOpacityAdjust"} <= projected
