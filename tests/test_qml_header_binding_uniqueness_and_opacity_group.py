"""Regression gates for duplicate QML header bindings and General opacity layout.

Pure source tests deliberately run without PySide6. Qt/QML runtime load and
native rendering still require the Windows runtime smoke check.
"""
from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"

HEADERS = {
    "RedditPresentation.qml": "redditRoot",
    "FeedPresentation.qml": "feedRoot",
    "FriendPulsePresentation.qml": "friendRoot",
    "SystemStatsPresentation.qml": "statsRoot",
    "AbandonmentIssuesPresentation.qml": "abandonmentRoot",
    "GmailPresentation.qml": "gmailRoot",
    "AchievementPulsePresentation.qml": "achievementRoot",
    "MediaPresentation.qml": "mediaRoot",
    "GamesYouFollowPresentation.qml": "followsRoot",
}


def test_all_nine_branded_header_material_bindings_are_unique() -> None:
    # Duplicate assignments to the same QML property prevent the entire scene
    # factory from loading, not just the offending family (Reddit was first).
    for file, owner in HEADERS.items():
        contents = (QML / file).read_text(encoding="utf-8")
        matches = re.findall(
            r"^\s*materialOpacityAdjust\s*:\s*"
            + re.escape(owner)
            + r"\.cardHeaderSurfaceOpacityAdjust\s*$",
            contents,
            re.MULTILINE,
        )
        assert len(matches) == 1, f"{file}: expected exactly one header materialOpacityAdjust binding"


def test_no_back_to_back_duplicate_qml_property_assignments() -> None:
    # Cheap global defence for copy-paste duplication. It allows repeated keys
    # in different QML items, but catches the immediate repeated assignment that
    # caused the broken screensaver startup in this revision.
    declaration = re.compile(r"^\s*([a-zA-Z_][\w.]*)\s*:\s*(.+?)\s*$")
    for path in QML.glob("*.qml"):
        previous: tuple[str, str] | None = None
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = declaration.match(line)
            if match is None or line.lstrip().startswith("//"):
                previous = None
                continue
            current = (match.group(1), match.group(2))
            assert current != previous, f"{path.name}:{line_no}: repeated QML property {current[0]}"
            previous = current
