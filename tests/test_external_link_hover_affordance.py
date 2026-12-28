"""Import-free event-driven click-affordance contract for external-link surfaces."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"


def _text(name: str) -> str:
    return (QML / name).read_text("utf-8")


def test_steam_friend_and_store_actions_reuse_pointer_hover_not_polling():
    friend = _text("FriendPulsePresentation.qml")
    achievement = _text("AchievementPulsePresentation.qml")
    abandonment = _text("AbandonmentIssuesPresentation.qml")
    for hover_id in ("rowAvatarHover", "rowGameHover", "rowMenuHover",
                     "gridAvatarHover", "gridGameHover", "gridMenuHover", "actionHover"):
        marker = f"id: {hover_id}; cursorShape: Qt.PointingHandCursor"
        assert marker in friend
    for source in (achievement, abandonment):
        compact = " ".join(source.split())
        assert "id: artworkHover cursorShape: Qt.PointingHandCursor" in compact
        assert "Timer {" not in source
