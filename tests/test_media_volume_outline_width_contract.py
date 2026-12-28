"""Import-free contract for Media's user-adjustable application-volume outline.

Runtime Qt paint/Settings round-trips remain mandatory on Windows. These checks
cover canonical defaults, config projection and every active QML outline path.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_volume_width_default_is_a_valid_editable_outline_width() -> None:
    tree = ast.parse(source("core/settings/default_settings.py"))
    assignment = next(
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "DEFAULT_SETTINGS" for target in node.targets)
    )
    defaults = ast.literal_eval(assignment.value)
    authored_width = defaults["widgets"]["media"]["spotify_volume_border_width_px"]
    assert isinstance(authored_width, (int, float)) and not isinstance(authored_width, bool)
    assert 0.0 <= float(authored_width) <= 8.0


def test_the_card_reads_the_volume_outline_width() -> None:
    from rendering.quick.widgets.media import MediaPresentationConfig

    for stored, drawn in ((3.5, 3.5), (0.0, 0.0), (-2, 0.0), (90, 8.0)):
        config = MediaPresentationConfig.from_mapping({"spotify_volume_border_width_px": stored})
        assert config.app_volume_border_width_px == drawn
    model = source("rendering/quick/widgets/media.py")
    assert 'def appVolumeBorderWidth(self) -> float:' in model
    assert 'return float(self.config.app_volume_border_width_px)' in model


def test_media_settings_volume_width_control() -> None:
    """That it stores and shows its value again: ``test_widget_specs.py``, for every control of a page."""
    from core.settings.widget_settings import MEDIA

    width = next(control for control in MEDIA.page_controls if control.key == "spotify_volume_border_width_px")
    assert (width.low, width.high, width.step / width.scale, width.decimals) == (0.0, 8.0, 0.5, 1)


def test_qml_all_four_outline_strokes_obey_one_width_with_zero_disabled() -> None:
    qml = source("rendering/quick/qml/MediaPresentation.qml")
    track = qml.split('id: appVolumeTrack\n', 1)[1].split('objectName: "mediaAppVolumeInputArea"', 1)[0]
    width_expr = 'mediaRoot.scaleAwareStrokeWidth(mediaRoot.mediaModel.appVolumeBorderWidth)'
    assert track.count(width_expr) == 4
    assert 'mediaRoot.scaleAwareStrokeWidth(2.5)' not in track
    assert 'height > 0.0' in track
    overlay = source("rendering/quick/qml/OverlayWidget.qml")
    assert 'if (baseWidth <= 0.0)\n            return 0.0' in overlay
    # Material outline softening is separate from width; no unguarded overlap.
    assert 'cardBorderMaterialActive ? 0.8 : 1.0' in qml
    assert 'active: mediaRoot.cardBorderMaterialActive' in track
