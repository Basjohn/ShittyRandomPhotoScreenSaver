"""Static guard for the retained dynamic-artwork fade invariant."""

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "rendering" / "quick" / "qml"


def test_shared_artwork_fade_primitive_is_event_driven_and_timerless() -> None:
    source = (QML / "ArtworkFadeImage.qml").read_text(encoding="utf-8")

    assert "Qt.callLater" not in source
    assert "Image.Ready" in source
    # Functional compositor invariant: crossfade buffers stay clipped to the
    # card, with the incoming image drawn over the current image in both states.
    assert "clip: true" in source
    assert 'z: fadeImage._activeIndex === 0 ? 0 : 1' in source
    assert 'z: fadeImage._activeIndex === 0 ? 1 : 0' in source
    assert "_activeIndex" in source
    assert "_inactiveImage" in source
    assert "fadeOut.running" in source
    assert "QTimer" not in source
    assert "Timer {" not in source
    assert "onSourceChanged" in source
    assert "incoming.status !== Image.Ready" in source
    assert '_setSource(oldIndex, "")' in source


def test_all_current_dynamic_artwork_surfaces_use_shared_fade_primitive() -> None:
    cases = {
        "MediaPresentation.qml": (
            "mediaRoot.mediaModel.artworkSource",
            1,
        ),
        "AbandonmentIssuesPresentation.qml": (
            "abandonmentRoot.abandonmentModel.artworkSource",
            1,
        ),
        "AchievementPulsePresentation.qml": (
            "achievementRoot.achievementModel.artworkSource",
            2,  # main art + latest-achievement art use the shared primitive
        ),
    }

    for filename, (artwork_token, minimum_fade_images) in cases.items():
        source = (QML / filename).read_text(encoding="utf-8")
        assert artwork_token in source
        assert source.count("ArtworkFadeImage {") >= minimum_fade_images

    achievement = (QML / "AchievementPulsePresentation.qml").read_text(
        encoding="utf-8"
    )
    assert "achievementRoot.achievementModel.latestArtworkSource" in achievement
    assert achievement.count("ArtworkFadeImage {") >= 2


def test_media_artwork_frame_survives_long_enough_to_fade_artwork_out() -> None:
    source = (QML / "MediaPresentation.qml").read_text(encoding="utf-8")
    assert (
        "visible: mediaRoot.mediaModel.hasArtwork || mediaArtwork.transitionVisible"
        in source
    )


def test_abandonment_rotation_fades_values_not_static_archive_chrome() -> None:
    source = (QML / "AbandonmentIssuesPresentation.qml").read_text(encoding="utf-8")

    assert 'property real dynamicContentOpacity: 1.0' in source
    assert 'target: abandonmentRoot' in source
    assert 'property: "dynamicContentOpacity"' in source
    assert 'target: archiveContent' not in source
    shared = (QML / "ArtworkFadeImage.qml").read_text(encoding="utf-8")
    assert "fadeInDuration:" not in source
    # Static metric chrome/label remains at full opacity; only the per-game value
    # participates in the transition.
    metric_label = 'text: abandonmentRoot.abandonmentModel.metricLabel.toUpperCase()'
    metric_value = 'text: abandonmentRoot.abandonmentModel.metricValue'
    assert metric_label in source
    value_tail = source[source.index(metric_value):source.index(metric_value) + 220]
    assert 'opacity: abandonmentRoot.dynamicContentOpacity' in value_tail


def test_media_metadata_crossfade_paints_incoming_snapshot_on_top() -> None:
    source = (QML / "MediaMetadataColumn.qml").read_text(encoding="utf-8")

    current = source[source.index("id: currentColumn"):source.index("id: outgoingColumn")]
    outgoing = source[source.index("id: outgoingColumn"):source.index("ParallelAnimation {")]
    assert "z: 1" in current
    assert "z: 0" in outgoing


@pytest.mark.qt
def test_a_tall_picture_is_held_where_its_owner_says_and_covers_its_place(qt_app, tmp_path) -> None:
    """Faces stand in the upper third of a press picture: a feed holds its crop above the middle. The middle, the
    default of every cover and icon, leaves the picture exactly on its place, for Image's own centred crop."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QImage
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem

    def picture(width, height):
        path = tmp_path / f"{width}x{height}.png"
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(0xFF336699)
        assert image.save(str(path))
        return QUrl.fromLocalFile(str(path)).toString()

    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML / "ArtworkFadeImage.qml")))
    assert component.status() == QQmlComponent.Status.Ready, component.errorString()

    def placed(source, **properties):
        item = component.createWithInitialProperties({
            "width": 350.0, "height": 100.0, "asynchronous": False, "fadeInDuration": 0, "source": source, **properties})
        assert isinstance(item, QQuickItem), component.errorString()
        qt_app.processEvents()
        shown = [child for child in item.childItems() if child.property("opacity") == 1.0]
        assert len(shown) == 1 and item.property("clip")
        result = shown[0].x(), shown[0].y(), shown[0].width(), shown[0].height()
        item.deleteLater()
        return result

    try:
        tall, wide = picture(320, 180), picture(400, 100)
        assert placed(tall) == (0.0, 0.0, 350.0, 100.0)
        left, top, width, height = placed(tall, cropHold=0.2)
        assert (left, width) == (0.0, 350.0) and height == pytest.approx(350.0 * 180.0 / 320.0)
        above, below = -top, height + top - 100.0
        assert 0.0 < above < below, "more is cut from the foot than from the head"
        assert placed(tall, cropHold=0.0)[1] == 0.0
        assert placed(wide, cropHold=0.2) == (0.0, 0.0, 350.0, 100.0), "a picture wider than its place keeps its middle"
    finally:
        component.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()


def test_both_feed_views_hold_their_press_pictures_above_the_middle() -> None:
    source = (QML / "FeedPresentation.qml").read_text(encoding="utf-8")
    assert source.count("ArtworkFadeImage {") == source.count("cropHold: feedRoot.pressPictureHold")
    assert 0.0 <= float(source.split("readonly property real pressPictureHold:", 1)[1].split()[0]) < 0.5


@pytest.mark.qt
def test_artwork_fades_in_and_out_and_a_new_picture_covers_the_old_one_before_it_goes(qt_app, qtbot, tmp_path) -> None:
    """Never a pop: a picture begins unseen, the old one stays whole under the new one until that covers it, and one that
    is taken away begins whole. Read at the change itself, before any time passes."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QImage
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    def picture(name):
        image = QImage(32, 32, QImage.Format.Format_RGB32)
        image.fill(0xFF336699)
        assert image.save(str(tmp_path / name))
        return QUrl.fromLocalFile(str(tmp_path / name)).toString()

    first, second = picture("first.png"), picture("second.png")
    engine = QQmlEngine()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML / "ArtworkFadeImage.qml")))
    item = component.createWithInitialProperties({"width": 64.0, "height": 64.0, "asynchronous": False})
    assert item is not None, component.errorString()

    def shown() -> dict[str, float]:
        """How far each picture that is loaded can be seen."""
        return {child.property("source").toString(): child.opacity() for child in item.childItems()
                if child.property("source").toString()}

    try:
        item.setProperty("source", first)
        assert shown() == {first: 0.0}
        qtbot.waitUntil(lambda: shown() == {first: 1.0}, timeout=10000)
        item.setProperty("source", second)
        assert shown() == {first: 1.0, second: 0.0}
        under = []
        old = next(child for child in item.childItems() if child.property("source").toString() == first)
        old.opacityChanged.connect(lambda: under.append(dict(shown())))
        qtbot.waitUntil(lambda: shown() == {second: 1.0}, timeout=10000)
        assert under and all(state.get(second) == 1.0 for state in under), "the old picture goes only under the whole new one"
        item.setProperty("source", "")
        assert shown() == {second: 1.0} and item.property("transitionVisible") is True
        qtbot.waitUntil(lambda: shown() == {}, timeout=10000)
        assert item.property("transitionVisible") is False
    finally:
        item.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()
