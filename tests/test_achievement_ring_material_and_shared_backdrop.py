"""Contracts for Achievement Pulse's opt-in circular material. How it looks is a separate visual acceptance check."""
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


def test_material_disc_has_its_own_resolved_accent_role_not_the_faint_flat_capsule() -> None:
    from rendering.quick.widgets.achievement_pulse import AchievementPulsePresentationConfig

    config = AchievementPulsePresentationConfig.from_widgets_mapping(
        {"achievement_pulse": {"capsule_border_color": [10, 20, 30, 200], "capsule_fill_color": [1, 2, 3, 38]}})
    assert config.capsule_fill_color == (1, 2, 3, 38)
    assert config.progress_disc_material_color == config.progress_ring_color == (10, 20, 30, 200)
    theme = read("ui/widget_visual_roles.py")
    qml = read("rendering/quick/qml/AchievementPulsePresentation.qml")
    assert '"steam.progress.disc": "widget.accent"' in theme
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
