"""
Tests for Spotify Visualizer visualization modes.

These tests hold the modes' registry to the defaults.
"""
# ruff: noqa: E402
from __future__ import annotations

import os
import sys

# Ensure project root is in path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

import pytest


class TestVisualizerModes:
    """What every mode has to say of itself."""

    def test_registry_default_mode_id_matches_canonical_default(self):
        """Verify the shared default-mode helper stays aligned with product defaults."""
        from core.settings.default_contract import require_canonical_default
        from core.settings.visualizer_mode_registry import get_default_visualizer_mode_id

        assert get_default_visualizer_mode_id() == require_canonical_default(
            "widgets.spotify_visualizer.mode"
        )


# NOTE: TestVisualizerWidgetModes and TestVisualizerWidgetBasics were removed
# here. They exercised the removed pre-cutover `SpotifyVisualizerWidget`
# monolith (mode get/set, bar_segments/display_bars/target_bars). The retained
# Quick visualizer owns mode selection through `VisualizerRuntimeController` /
# `quick_display_visualizer_owner`; that behavior is covered by
# `tests/test_visualizer_runtime_controller.py` and the per-mode
# `tests/test_qtquick_visualizer_*` suite.
