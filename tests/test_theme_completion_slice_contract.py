"""Source-level contracts for the bounded 2026-09-02 theme completion slice."""
from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_abandonment_backlog_accent_inherits_widget_accent_with_explicit_override() -> None:
    roles = _text("ui/widget_visual_roles.py")
    abandonment = _text("rendering/quick/widgets/abandonment_issues.py")

    assert '"abandonment_issues.accent": "widget.accent"' in roles
    assert 'resolve_rgba_role(\n            "abandonment_issues.accent"' in abandonment
    assert "explicit=accent_override" in abandonment

    presentation = _text("rendering/quick/qml/AbandonmentIssuesPresentation.qml")
    # The archive/BACKLOG block owns the accent. The label must remain on the
    # ordinary theme text semantic so accent-on-accent themes stay readable.
    assert "color: Qt.rgba(" in presentation
    assert "abandonmentRoot.abandonmentModel.accentColor.r" in presentation
    assert "color: abandonmentRoot.abandonmentModel.textColor" in presentation


def test_context_submenu_has_event_driven_pointer_corridor_without_timer_owner() -> None:
    menu = _text("rendering/quick/qml/ContextMenu.qml")

    assert "id: submenuPointerCorridor" in menu
    assert "id: submenuCorridorHover" in menu
    assert "!submenuCorridorHover.hovered" in menu
    assert "Qt.callLater(function()" in menu
    assert "Timer {" not in menu
