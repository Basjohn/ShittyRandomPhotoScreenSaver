"""Import-free contracts for Achievement Pulse's opt-in circular material.

These guard ownership and preservation; Windows Qt rendering remains a separate
visual acceptance check.  No production code needs a test-only import path.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def default_widgets() -> dict:
    tree = ast.parse(read("core/settings/default_settings.py"))
    default = next(
        node.value for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "DEFAULT_SETTINGS" for t in node.targets)
    )
    return ast.literal_eval(default)["widgets"]


def test_circle_checkbox_is_a_standard_steam_setting_with_round_trip() -> None:
    ui = read("ui/tabs/widgets_tab_steam.py")
    assert 'QCheckBox("Material Progress Circle")' in ui
    assert 'ring_material.setProperty("circleIndicator", True)' in ui
    assert 'ring_material.stateChanged.connect(tab._save_settings)' in ui
    assert 'tab.achievement_pulse_progress_circle_material = ring_material' in ui
    assert 'ring_material.setEnabled(pulse_enabled)' in ui
    assert 'config.get("progress_circle_material", tab._default_bool(key, "progress_circle_material"))' in ui
    assert 'payload["progress_circle_material"] = bool(' in ui


def test_material_disc_has_its_own_resolved_accent_role_not_the_faint_flat_capsule() -> None:
    model = read("rendering/quick/widgets/achievement_pulse.py")
    theme = read("ui/widget_visual_roles.py")
    qml = read("rendering/quick/qml/AchievementPulsePresentation.qml")
    assert '"steam.progress.disc": "widget.accent"' in theme
    assert '"steam.progress.disc",' in model
    assert 'local_roles={"local.accent": capsule_border}' in model
    assert 'progress_disc_material_color=progress_disc_material' in model
    assert 'def progressDiscMaterialColor(self) -> QColor:' in model
    assert 'fillColor: achievementRoot.achievementModel.progressDiscMaterialColor' in qml
    # Normal/unchecked still paints its original flat capsule, and the ring's
    # material still follows the ONE display-scoped backdrop.
    assert '(progressCircleMaterial.active ? "transparent" : originalFill)' in qml
    assert 'card: achievementRoot' in qml


def test_gmail_and_achievement_use_valid_authored_colours_and_distinct_ink_routes() -> None:
    widgets = default_widgets()
    for key in ("gmail", "achievement_pulse", "reddit", "media"):
        colour = widgets[key]["bg_color"]
        assert len(colour) == 4 and all(isinstance(channel, int) and 0 <= channel <= 255 for channel in colour)
        assert 0.0 <= float(widgets[key]["bg_opacity"]) <= 1.0
    assert '"card.background"' in read("rendering/quick/widgets/theme_projection.py")
