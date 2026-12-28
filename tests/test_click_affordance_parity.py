"""Import-free hover/cursor parity for clickable retained widget surfaces.

The contract is deliberately paint/input-only: no timers, polling, source work,
or geometry publication may be introduced merely to advertise clickability.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"


def _text(name: str) -> str:
    return (QML / name).read_text("utf-8")


def test_friend_pulse_click_targets_have_obvious_hover_feedback():
    friend = _text("FriendPulsePresentation.qml")

    # Friend-profile click lives on the avatar, so avatar/name and independent
    # game actions all use the same hover cue.
    assert "rowAvatarHover.hovered && rowAvatarHover.enabled ? 2.25 : 1.0" in friend
    row_name = friend.split("id: rowNameText", 1)[1].split("font.family", 1)[0]
    assert "rowAvatarHover.hovered" in row_name and '? friendRoot.hoverColor' in row_name
    assert "gridAvatarHover.hovered && gridAvatarHover.enabled ? 2.25 : 1.0" in friend
    grid_name = friend.split("id: gridNameText", 1)[1].split("font.family", 1)[0]
    assert "gridAvatarHover.hovered" in grid_name and '? friendRoot.hoverColor' in grid_name
    assert 'color: rowGameHover.hovered ? friendRoot.hoverColor' in friend
    assert 'color: gridGameHover.hovered ? friendRoot.hoverColor' in friend
    assert 'rowAvatarHover.hovered && rowAvatarHover.enabled\n                        ? friendRoot.hoverColor' in friend
    assert 'gridAvatarHover.hovered && gridAvatarHover.enabled\n                            ? friendRoot.hoverColor' in friend
    # Semantic accent remains a resting/selected-state color, never the hover
    # transition itself. Neutral washes cover pin/menu/action targets.
    assert "rowAvatarHover.hovered ? 0.38 : 0.22" not in friend
    assert "gridAvatarHover.hovered ? 0.38 : 0.22" not in friend
    assert "rowMenuHover.hovered ? Qt.alpha(friendRoot.hoverColor, 0.14)" in friend
    assert "gridMenuHover.hovered ? Qt.alpha(friendRoot.hoverColor, 0.14)" in friend
    assert "actionHover.hovered ? Qt.alpha(friendRoot.friendPulseModel.steamTooltipTextColor, 0.12)" in friend
    assert "Timer {" not in friend
