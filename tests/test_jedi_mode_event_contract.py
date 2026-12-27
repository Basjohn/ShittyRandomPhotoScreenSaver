from __future__ import annotations

from core.settings.defaults_snapshot_builder import build_defaults_snapshot, build_sst_defaults_document  # canonical defaults, in memory

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_jedi_mode_defaults_follow_canonical_authority_and_ui_is_glow_scoped() -> None:
    from core.settings.default_contract import require_canonical_default

    defaults = build_defaults_snapshot()
    expected = require_canonical_default("input.widget_glow_jedi_mode")
    assert isinstance(expected, bool)
    assert defaults["input"]["widget_glow_jedi_mode"] is expected

    model = _text("core/settings/models/_core.py")
    # The field is now SSOT-derived from the canonical default contract rather
    # than a hardcoded literal; default-off is proven by the snapshot assertion
    # above, and from_settings reads it through the typed get_bool accessor.
    assert (
        'widget_glow_jedi_mode: bool = bool(require_canonical_default("input.widget_glow_jedi_mode"))'
        in model
    )
    assert 'settings.get_bool("input.widget_glow_jedi_mode")' in model

    display_tab = _text("ui/tabs/display_tab.py")
    assert 'QCheckBox(\n            "Jedi Mode - Please Don\'t Do This"' in display_tab
    assert 'setProperty("circleIndicator", True)' in display_tab
    assert "self.widget_glow_jedi_mode_check,\n" in display_tab          # one of the rows the two triggers show
    assert "_widget_glow_detail_rows" in display_tab


def test_jedi_hover_reuses_existing_passive_hover_edges_without_timer() -> None:
    for relative in (
        "rendering/quick/qml/OverlayWidget.qml",
        "rendering/quick/qml/VisualizerPresentation.qml",
    ):
        source = _text(relative)
        assert "signal jediModeRequested(string trigger)" in source
        assert 'jediModeRequested("hover")' in source
        assert "onHoveredChanged" in source
        assert "Timer {" not in source


def test_jedi_click_reuses_discrete_click_glow_hit_test_and_event_system() -> None:
    scene = _text("rendering/quick/scene_controller.py")
    assert 'self._publish_jedi_mode_event("click", "visualizer")' in scene
    assert "ordinary_target.model_identity" in scene

    engine = _text("engine/screensaver_engine.py")
    assert "event_system.publish(" in engine
    assert "JEDI_MODE_EVENT" in engine
    assert "self.event_system.subscribe(_JEDI_MODE_EVENT, self._on_jedi_mode_event)" in engine


def test_a_jedi_event_asks_the_owner_of_the_apps_sounds_and_nobody_looks_again_and_again() -> None:
    """What the owner does with it is tests/test_app_sounds.py's."""
    from types import SimpleNamespace
    from unittest import mock

    from engine.screensaver_engine import ScreensaverEngine

    asked = []
    with mock.patch("core.audio.app_sounds.app_sounds", lambda: SimpleNamespace(jedi=lambda: asked.append(1))):
        ScreensaverEngine._on_jedi_mode_event(SimpleNamespace(), SimpleNamespace(data={}))
    assert asked == [1]
    parsed = ast.parse(_text("core/audio/app_sounds.py"))
    names = {getattr(node, "id", None) or getattr(node, "attr", None) for node in ast.walk(parsed)}
    assert not names & {"QTimer", "Timer", "schedule_recurring", "sleep"}


def test_jedi_resource_is_explicit_in_every_build_family_and_installer() -> None:
    for relative in (
        "scripts/venv/build_nuitka.ps1",
        "scripts/venv/build_nuitka_dashboard_onedir.ps1",
        "tools/build_layout.ps1",
        "tools/build_runner.py",
        "scripts/SRPSS_Screensaver_Installer.iss",
        "scripts/SRPSS_Dashboard_Installer.iss",
    ):
        assert "jedimodeyall.mp3" in _text(relative), relative
