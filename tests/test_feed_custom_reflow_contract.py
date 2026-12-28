"""Guards for FEEDS CUSTOM-slot independent X/Y and child reflow."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text("utf-8")


def test_feed_descriptor_and_retained_model_own_independent_xy_extent():
    descriptors = _text("rendering/widget_descriptors.py")
    start = descriptors.index("def _feed_runtime_descriptor(")
    block = descriptors[start:descriptors.index("WIDGET_RUNTIME_DESCRIPTORS", start)]
    assert 'content_extent_axes=("horizontal", "vertical")' in block
    assert 'content_extent_minimum_size=FEED_CONTENT_EXTENT_MINIMUM' in block

    from core.feeds.config import FEED_WIDGET_IDS
    from rendering.feed_child_roles import FEED_CONTENT_EXTENT_MINIMUM
    from rendering.widget_descriptors import get_widget_runtime_descriptor

    for widget_id in FEED_WIDGET_IDS:
        descriptor = get_widget_runtime_descriptor(widget_id)
        assert descriptor.content_extent_axes == ("horizontal", "vertical")
        assert descriptor.content_extent_minimum_size == FEED_CONTENT_EXTENT_MINIMUM

    model = _text("rendering/quick/widgets/feeds.py")
    assert "contentExtentChanged = Signal()" in model
    assert "def set_content_extent(" in model
    assert "class RetainedFeedPresentation(InteractiveCard[FeedPresentationModel])" in model


def test_feed_grid_artwork_geometry_reflows_text_instead_of_landscape_only_slot():
    qml = _text("rendering/quick/qml/FeedPresentation.qml")

    assert "readonly property string textRegion:" in qml
    for region in ("leftTextArea", "rightTextArea", "topTextArea", "bottomTextArea"):
        assert f"readonly property real {region}:" in qml
    assert "readonly property bool sideText:" in qml
    assert "readonly property real textX:" in qml
    assert "readonly property real textWidth:" in qml
    assert "readonly property real textTop:" in qml
    assert "readonly property real textHeight:" in qml
    assert "fontSizeMode: Text.Fit" in qml
    assert "minimumPointSize:" in qml
    assert 'visible: gridCard.feedSummary.length > 0 && height >= 18.0' in qml
    assert "maximumLineCount: gridCard.textHeight" in qml


def test_feed_artwork_editor_targets_real_sparse_art_without_per_story_saved_roles():
    model = _text("rendering/quick/widgets/feeds.py")
    qml = _text("rendering/quick/qml/FeedPresentation.qml")

    assert "def firstArtworkRowIndex(self) -> int:" in model
    assert "if row.image_source:" in model
    assert "readonly property int sourceIndex: feedRoot.feedModel.firstArtworkRowIndex" in qml
    assert "sourceIndex >= 0 && sourceIndex < visibleLimit" in qml
    assert "&& (gridMode || body.width >= 260.0)" in qml
    assert "readonly property int hostRow:" in qml
    assert "readonly property int visualColumn:" in qml


def test_feed_grid_sparse_local_art_is_per_story_not_global_veto():
    projection = _text("core/feeds/projection.py")
    qml = _text("rendering/quick/qml/FeedPresentation.qml")

    assert 'else requested_local' in projection
    assert 'readonly property bool hasArt: visible && feedImageSource.length > 0' in qml
    assert 'visible: gridCard.hasArt' in qml
