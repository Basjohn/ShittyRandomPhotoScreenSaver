"""Expanded Visualizer M3b: the full-display overlays (plan 01 §G, §H Milestone 3b).

Operator, 8 Nov: the preset's name in Title Case fading in and out gently when it changes; Artist, Song and Artwork
fading in and out very gently when the track changes; the artwork with the themed border, the text white with a
customizable font; any corner, Always Show, Media Controls and a Card as options.

These bars run the production ``DisplayScene.qml`` / ``VisualizerCardControls.qml`` and ``QuickSceneController`` in the
native core's hidden host (``tools/expanded_visualizer_evidence.HiddenDisplayHost``; no window is shown):

* dormant: nothing of the overlays exists (no item, no Media subscription) unless the display-wide card is drawn,
  and undrawing removes it all again;
* event-only: they appear on entering, on a preset announcement and on a track's identity change, run one bounded
  fade and retire (invisible, nothing left in the frame, nothing running) until the next event; latest wins;
* identity-fenced: a track's artwork is never shown under another track's text;
* Always Show keeps an overlay up and swaps its content by fading the content only (never a pop);
* every corner places both overlays inside the safe area, clear of the card's controls, stacked without overlap
  with the newer nearer the edge; the OSD keeps priority;
* Media Controls reach the one Media route; the overlays add no Media consumer.

The owner's edge (the overlays exist exactly while the display-wide card is drawn and the displays are on) is checked
with the production owner. Timings are shortened on the live items for speed (they are the items' own properties);
every value a test writes is test-owned.
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace

import numpy
import pytest
from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
    QObject,
    QPointF,
    QRectF,
    Property,
    Qt,
    SIGNAL,
    Signal,
    QCoreApplication,
)
from PySide6.QtGui import QMouseEvent
from PySide6.QtQuick import QQuickItem
from tests._display_manager_doubles import admit_double

WIDTH, HEIGHT = 1280, 720
CHROME = {"border_width": 4.0, "corner_radius": 8.0, "content_inset": 0.0,
          "background_color": (20, 22, 26, 200), "border_color": (230, 234, 240, 255),
          "shadow_enabled": True, "shadow_color": (0, 0, 0, 150), "shadow_blur": 18.0,
          "shadow_offset": (4.0, 4.0), "shadow_spread": 0.0, "shadow_extensions": (0.0, 0.0, 4.0, 4.0)}
FAST = {"fadeInMs": 120, "holdMs": 260, "fadeOutMs": 160, "swapOutMs": 90, "swapInMs": 90,
        "resizeMs": 60, "stackGlideMs": 80}
SLOTS = ("expandedOverlayPreset", "expandedOverlayNowPlaying")


class _Media(QObject):
    """A test-owned stand-in carrying exactly the Media model properties the overlays read (checked against the real
    ``MediaPresentationModel`` below), so tests can drive track identity and artwork directly."""

    stateChanged = Signal()

    def __init__(self, **values) -> None:
        super().__init__()
        self.values = dict(hasTrack=True, title="Track One", artist="Artist One", artworkSource="",
                           album="", showAlbum=False, playbackState="playing", canPrevious=True, canNext=True, canPlayPause=True,
                           artworkLook=json.dumps({"borderColor": "#ff3a7bd5", "borderWidth": 2.75, "rounded": True}),
                           seekBarLook=json.dumps({"trackColor": "#4affffff", "fillColor": "#e6ffffff",
                                                   "shadowEnabled": False, "shadowColor": "#66000000",
                                                   "glowEnabled": True, "glowColor": "#b4ffffff", "height": 6.0}),
                           progressFraction=0.4, canSeek=True, interactionEnabled=True, progressAvailable=True)
        self.values.update(values)

    def update(self, **values) -> None:
        self.values.update(values)
        self.stateChanged.emit()

    def _value(name, kind, notify=stateChanged):
        return Property(kind, lambda self: self.values[name], notify=notify)

    hasTrack = _value("hasTrack", bool)
    title = _value("title", str)
    artist = _value("artist", str)
    album = _value("album", str)
    showAlbum = _value("showAlbum", bool)
    artworkSource = _value("artworkSource", str)
    playbackState = _value("playbackState", str)
    canPrevious = _value("canPrevious", bool)
    canNext = _value("canNext", bool)
    canPlayPause = _value("canPlayPause", bool)
    artworkLook = _value("artworkLook", str)
    seekBarLook = _value("seekBarLook", str)
    progressFraction = _value("progressFraction", float)
    canSeek = _value("canSeek", bool)
    interactionEnabled = _value("interactionEnabled", bool)
    progressAvailable = _value("progressAvailable", bool)


@pytest.fixture
def display(qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(WIDTH, HEIGHT, dpr=1.0)
    try:
        yield host
    finally:
        host.close()


def _render(display) -> None:
    """One frame, finished on the GPU before the next (the native host's offscreen frame waits for its completion): an
    unthrottled loop would queue frames, and the next texture upload (a glyph, a layer) would then wait for the whole
    queue, jumping the time-based animations past what is sampled."""
    display.render()


def _settle(display, until, timeout_ms: int = 6000) -> None:
    clock = QElapsedTimer()
    clock.start()
    while not until():
        _render(display)
        if clock.elapsed() > timeout_ms:
            raise AssertionError("the overlays did not reach the expected state before the deadline")


def _run(display, ms: int, sample=None) -> None:
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        _render(display)
        if sample is not None:
            sample()


def _frame(display) -> numpy.ndarray:
    """The settled frame (unchanged over 150 ms of animation time)."""
    clock = QElapsedTimer()
    clock.start()
    display.render()
    previous, since = display.read(), clock.elapsed()
    while clock.elapsed() < 6000:
        display.render()
        current = display.read()
        if not numpy.array_equal(current, previous):
            previous, since = current, clock.elapsed()
        elif clock.elapsed() - since >= 150:
            return current
    raise AssertionError("the hidden scene did not settle")


def _expanded_card(display) -> None:
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import (
        resolve_expanded_visualizer_presentation,
        resolve_visualizer_presentation,
    )

    ordinary = resolve_visualizer_presentation(policy=get_visualizer_presentation_policy("extruded_bubble"),
                                               display_size=(WIDTH, HEIGHT), outer_origin=(30.0, 400.0), **CHROME)
    display.scene.visualizer_surface.apply_presentation(
        resolve_expanded_visualizer_presentation(ordinary, display_size=(WIDTH, HEIGHT)), active=True)


def _config(**overrides) -> dict:
    """The QML projection of a test-owned ``fullscreen_overlays`` value (canonical, with ``overrides`` per overlay)."""
    from core.settings.fullscreen_overlays import canonical_fullscreen_overlays
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    value = canonical_fullscreen_overlays()
    for overlay, options in overrides.items():
        value[overlay].update(options)
    return resolve_expanded_overlay_config({"fullscreen_overlays": value})


def _root(display):
    return display.scene._visualizer_controls


def _layer(display):
    return _root(display).findChild(QQuickItem, "expandedVisualizerOverlays")


def _slot(display, name: str):
    return _root(display).findChild(QQuickItem, name)


def _prop(item, name):
    return item.property(name)


def _visual(item):
    """Every item under ``item`` in the visual tree (Repeater delegates are not its QObject children)."""
    found, queue = [], list(item.childItems())
    while queue:
        child = queue.pop()
        found.append(child)
        queue.extend(child.childItems())
    return found


def _named(item, name):
    return next((child for child in _visual(item) if child.objectName() == name), None)


def _shown(display, name) -> bool:
    slot = _slot(display, name)
    return slot is not None and slot.isVisible() and float(slot.opacity()) > 0.0


def _draw(display, *, media=None, preset="Preset Alpha", config=None, gate_closed=True, fast=True):
    """Publish the overlays' inputs as the display manager does, then draw the display-wide card. With the startup
    gate closed first the overlays wait; the test shortens their timings and opens it (``_open``)."""
    scene = display.scene
    _expanded_card(display)
    scene.set_visualizer_expanded_overlay_config(config if config is not None else _config())
    scene.announce_visualizer_preset(preset, reveal=False)
    scene.set_visualizer_overlay_media_model(media)
    if gate_closed:
        scene.visualizer_surface.set_startup_reveal_opacity(0.0)
    scene.set_visualizer_expanded_overlays_drawn(True)
    display.render()
    if fast:
        for name in SLOTS:
            slot = _slot(display, name)
            for key, value in FAST.items():
                slot.setProperty(key, value)


def _open(display) -> None:
    display.scene.visualizer_surface.set_startup_reveal_opacity(1.0)


def _rect(item, root) -> QRectF:
    return item.mapRectToItem(root, QRectF(0.0, 0.0, item.width(), item.height()))


# ----------------------------------------------------------------------------------------------- dormancy


@pytest.mark.qt
def test_the_stand_in_reads_only_properties_the_real_media_model_has():
    from rendering.quick.widgets.media import MediaPresentationModel

    meta = MediaPresentationModel.staticMetaObject
    real = {meta.property(i).name() for i in range(meta.propertyCount())}
    stand_in = _Media.staticMetaObject
    names = {stand_in.property(i).name() for i in range(stand_in.propertyOffset(), stand_in.propertyCount())}
    assert names and names <= real


@pytest.mark.qt
def test_nothing_exists_until_the_display_wide_card_is_drawn_and_undrawing_removes_it(display):
    scene = display.scene
    media = _Media()
    signal = SIGNAL("stateChanged()")
    _expanded_card(display)
    scene.set_visualizer_expanded_overlay_config(_config())
    scene.announce_visualizer_preset("Preset Alpha", reveal=False)
    scene.set_visualizer_overlay_media_model(media)
    scene.announce_visualizer_preset("Preset Beta")          # an announcement while not drawn is not an event
    _run(display, 200)
    loader = _root(display).findChild(QQuickItem, "visualizerExpandedOverlays")
    assert loader is not None and loader.property("active") is False
    assert _layer(display) is None and media.receivers(signal) == 0      # no item, no Media subscription
    before = len(_root(display).findChildren(QObject))

    scene.set_visualizer_expanded_overlays_drawn(True)
    display.render()
    assert _layer(display) is not None and media.receivers(signal) > 0
    scene.set_visualizer_expanded_overlays_drawn(False)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    display.render()
    assert _layer(display) is None and media.receivers(signal) == 0
    assert len(_root(display).findChildren(QObject)) == before


@pytest.mark.qt
def test_a_restore_before_the_reveal_waits_for_it(display):
    _draw(display, media=_Media())
    _run(display, 300)
    assert not any(_shown(display, name) for name in SLOTS)
    _open(display)
    _settle(display, lambda: all(_shown(display, name) for name in SLOTS))


# ------------------------------------------------------------------------------------ event-only visibility


@pytest.mark.qt
def test_entering_reveals_once_then_the_overlays_retire_and_nothing_runs(display):
    _expanded_card(display)
    reference = _frame(display)                       # the drawn card with no overlay
    _draw(display, media=_Media())
    _open(display)
    _settle(display, lambda: all(_shown(display, name) for name in SLOTS))
    assert _prop(_slot(display, "expandedOverlayPreset"), "contentText") == "Preset Alpha"
    assert _prop(_slot(display, "expandedOverlayNowPlaying"), "contentTitle") == "Track One"
    # Each fades out within its bounded window and retires: invisible, its place released, the frame untouched.
    _settle(display, lambda: not any(_shown(display, name) for name in SLOTS))
    _run(display, 200)
    for name in SLOTS:
        slot = _slot(display, name)
        assert _prop(slot, "presence") == 0.0 and _prop(slot, "shown") is False and not slot.isVisible()
    assert numpy.array_equal(_frame(display), reference)
    # No timer brings anything back: only an event does.
    _run(display, 600)
    assert not any(_shown(display, name) for name in SLOTS)


@pytest.mark.qt
def test_a_preset_announcement_reveals_the_toast_and_the_latest_wins(display):
    _draw(display, media=None)
    _open(display)
    preset = "expandedOverlayPreset"
    _settle(display, lambda: _shown(display, preset))
    _settle(display, lambda: not _shown(display, preset))
    slot = _slot(display, preset)
    seen = []
    display.scene.announce_visualizer_preset("Preset Bravo")
    display.scene.announce_visualizer_preset("Preset Charlie")       # before the first frame: latest wins
    _settle(display, lambda: _shown(display, preset) and _prop(slot, "presence") >= 1.0,
            )
    assert _prop(slot, "contentText") == "Preset Charlie"

    # A change while it shows swaps the content behind a content fade; the toast itself stays up.
    lowest = [1.0, 1.0]

    def sample():
        lowest[0] = min(lowest[0], _prop(slot, "presence"))
        lowest[1] = min(lowest[1], _prop(slot, "contentOpacity"))
        seen.append((_prop(slot, "contentText"), _prop(slot, "contentOpacity")))

    display.scene.announce_visualizer_preset("Preset Delta")
    _run(display, 260, sample)
    assert _prop(slot, "contentText") == "Preset Delta"
    assert lowest[0] >= 0.999 and lowest[1] < 0.2
    first_delta = next(opacity for text, opacity in seen if text == "Preset Delta")
    assert first_delta < 0.5                       # swapped while invisible, then faded in
    _settle(display, lambda: not _shown(display, preset))


@pytest.mark.qt
def test_a_track_change_reveals_now_playing_and_its_artwork_is_identity_fenced(display, tmp_path):
    from PySide6.QtGui import QColor, QImage

    art_one, art_two = tmp_path / "one.png", tmp_path / "two.png"
    for path, colour in ((art_one, "#d03030"), (art_two, "#3060d0")):
        image = QImage(64, 64, QImage.Format.Format_ARGB32)
        image.fill(QColor(colour))
        image.save(str(path))
    media = _Media(artworkSource=art_one.as_uri())
    _draw(display, media=media)
    for key, value in {"holdMs": 2500}.items():
        _slot(display, "expandedOverlayNowPlaying").setProperty(key, value)
    _open(display)
    name = "expandedOverlayNowPlaying"
    slot = _slot(display, name)
    _settle(display, lambda: _prop(slot, "presence") >= 1.0)
    assert _prop(slot, "artSource") == art_one.as_uri()

    # One coherent publication: new title and new art. Until the content swaps, the old text keeps no art at all.
    media.update(title="Track Two", artist="Artist Two", artworkSource=art_two.as_uri())
    assert _prop(slot, "contentTitle") == "Track One" and _prop(slot, "artSource") == ""
    pairs = []
    _run(display, 400, lambda: pairs.append((_prop(slot, "contentTitle"), _prop(slot, "artSource"))))
    assert all(art in ("", art_two.as_uri()) for title, art in pairs if title == "Track One")
    assert all(art in ("", art_two.as_uri()) for title, art in pairs if title == "Track Two")
    assert _prop(slot, "contentTitle") == "Track Two" and _prop(slot, "artSource") == art_two.as_uri()
    assert ("Track One", art_two.as_uri()) not in pairs

    # Missing art falls back to the theme's geometry (the card surface under the empty image).
    media.update(artworkSource="")
    _run(display, 200)
    fallback = _root(display).findChild(QQuickItem, "expandedOverlayArtworkFallback")
    assert _prop(slot, "artSource") == "" and fallback is not None and fallback.isVisible()
    # No track: Now Playing fades out (it has nothing to show).
    media.update(hasTrack=False, title="No Media Playing", artist="")
    _settle(display, lambda: not _shown(display, name))


@pytest.mark.qt
def test_playback_resuming_reveals_now_playing_like_a_track_change(display):
    """Operator, 8 Nov: "we're not fading in the fullscreen visualizer overlay on pause -> play and we really
    should." Paused -> playing is an event (Now Playing fades in and out in its bounded window); a pause, or a playing
    state published again, is not; the same track's content is kept (never swapped)."""
    media = _Media(playbackState="playing")
    _draw(display, media=media)
    _open(display)
    name = "expandedOverlayNowPlaying"
    _settle(display, lambda: _shown(display, name))
    _settle(display, lambda: not _shown(display, name))          # the entering reveal retired

    media.update(playbackState="paused")                          # pausing is not an event
    _run(display, 300)
    assert not _shown(display, name)
    media.update(playbackState="playing")                         # resuming is
    _settle(display, lambda: float(_slot(display, name).property("presence")) >= 1.0)
    assert _slot(display, name).property("contentTitle") == "Track One"
    _settle(display, lambda: not _shown(display, name))          # within the same bounded window

    media.update(playbackState="playing", canNext=False)          # playing -> playing: no event
    _run(display, 300)
    assert not _shown(display, name)


@pytest.mark.qt
def test_playback_resuming_leaves_always_show_as_it_is(display):
    media = _Media(playbackState="paused")
    _draw(display, media=media, config=_config(now_playing={"always_show": True}))
    _open(display)
    name = "expandedOverlayNowPlaying"
    _settle(display, lambda: float(_slot(display, name).property("presence")) >= 1.0)
    _run(display, 200)
    lowest = [1.0, 1.0]

    def sample():
        slot = _slot(display, name)
        lowest[0] = min(lowest[0], float(slot.property("presence")))
        lowest[1] = min(lowest[1], float(slot.property("contentOpacity")))

    media.update(playbackState="playing")
    _run(display, 500, sample)
    assert lowest == [1.0, 1.0]                                    # no dip, no content crossfade


# ------------------------------------------------------------------------------------------- Show On Hover


def _pointer(display, point: QPointF, kind=QEvent.Type.MouseMove, button=Qt.MouseButton.NoButton,
             buttons=Qt.MouseButton.NoButton) -> None:
    """One real pointer event delivered to the hidden window (a move with no button is a hover)."""
    QCoreApplication.sendEvent(display.window, QMouseEvent(kind, point, point, point, button, buttons,
                                                           Qt.KeyboardModifier.NoModifier))
    _render(display)


def _centre(item) -> QPointF:
    return item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))


@pytest.mark.qt
def test_show_on_hover_fades_now_playing_back_in_where_it_sits_and_out_after_the_pointer_leaves(display):
    """Operator, 8 Nov: "the media section should optionally refade in if hovered over where it was positioned.
    Without timers or polling." With Show On Hover on, real pointer moves onto where the faded-out Now Playing sits fade
    it back in (gently) and hold it while the pointer rests; leaving runs the reveal's own hold and fade-out. The
    preset toast is untouched; nothing reveals while Fullscreen Edit is open; a press there reaches what it reached
    without the option (the region takes no input); with the option off a hover does nothing."""
    name = "expandedOverlayNowPlaying"
    _draw(display, media=_Media(), config=_config(now_playing={"hover_reveal": True}))
    _open(display)
    _settle(display, lambda: all(_shown(display, slot) for slot in SLOTS))
    _settle(display, lambda: not any(_shown(display, slot) for slot in SLOTS))   # the entering reveal retired
    slot, preset = _slot(display, name), _slot(display, "expandedOverlayPreset")
    away = QPointF(WIDTH * 0.75, HEIGHT * 0.45)
    _pointer(display, away)
    _run(display, 300)
    assert not _shown(display, name)                                  # a hover elsewhere is no event

    rises: list[float] = []
    _pointer(display, _centre(slot))
    _settle(display, lambda: rises.append(float(_prop(slot, "presence"))) or rises[-1] >= 1.0)
    assert any(0.0 < value < 1.0 for value in rises)                  # it faded in (never popped)
    assert rises == sorted(rises)
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))           # resting: held well past a reveal's window
    assert float(_prop(slot, "presence")) >= 1.0 and _prop(slot, "hoverHeld") is True
    assert not _shown(display, "expandedOverlayPreset")               # the toast is untouched

    falls: list[float] = []
    _pointer(display, away)                                           # leaving: hold, then the reveal's fade-out
    _run(display, FAST["holdMs"] // 2, lambda: falls.append(float(_prop(slot, "presence"))))
    assert min(falls) >= 1.0
    _settle(display, lambda: falls.append(float(_prop(slot, "presence"))) or not _shown(display, name))
    assert any(0.0 < value < 1.0 for value in falls) and falls == sorted(falls, reverse=True)
    assert _prop(slot, "hoverHeld") is False and _prop(slot, "shown") is False

    # A press where Now Playing sits reaches what it reached with the option off: the region takes no input.
    _pointer(display, _centre(slot))
    _pointer(display, _centre(slot), QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton,
             Qt.MouseButton.LeftButton)
    with_option = display.window.mouseGrabberItem()
    _pointer(display, _centre(slot), QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)
    _pointer(display, away)
    _settle(display, lambda: _prop(slot, "shown") is False)
    display.scene.set_visualizer_expanded_overlay_config(_config(now_playing={"hover_reveal": False}))
    _render(display)
    _pointer(display, _centre(slot))
    _pointer(display, _centre(slot), QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton,
             Qt.MouseButton.LeftButton)
    without_option = display.window.mouseGrabberItem()
    _pointer(display, _centre(slot), QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)
    assert with_option is without_option
    assert with_option is None or "HoverRegion" not in with_option.objectName()
    # Off: resting on it does nothing.
    _run(display, 300)
    assert not _shown(display, name) and _prop(slot, "hoverHeld") is False
    _pointer(display, away)

    # Under Fullscreen Edit (which shows and holds the overlays itself) a hover is no event: on leaving Edit with the
    # pointer away it fades out as authored.
    display.scene.set_visualizer_expanded_overlay_config(_config(now_playing={"hover_reveal": True}))
    _root(display).setProperty("expandedOverlayEditing", True)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    _pointer(display, _centre(slot))
    _run(display, 200)
    assert _prop(slot, "hoverHeld") is False
    _pointer(display, away)
    _root(display).setProperty("expandedOverlayEditing", False)
    _settle(display, lambda: not _shown(display, name))


@pytest.mark.qt
@pytest.mark.parametrize("controls", [False, True])
def test_show_on_hover_covers_exactly_where_now_playing_shows_while_it_is_faded_out(display, controls):
    """The hover region is where Now Playing is placed: while faded out it is the very rectangle Now Playing occupies
    when shown (its layout never depends on its own fade, Media Controls included), so a pointer on any part of it,
    its top row included, reveals it."""
    name = "expandedOverlayNowPlaying"
    _draw(display, media=_Media(), config=_config(now_playing={"hover_reveal": True, "media_controls": controls}))
    _open(display)
    slot = _slot(display, name)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    shown = _rect(slot, _root(display))
    _settle(display, lambda: _prop(slot, "shown") is False)
    region = _named(_layer(display), "expandedOverlayNowPlayingHoverRegion")
    assert _rect(region, _root(display)) == shown == _rect(slot, _root(display))
    _pointer(display, slot.mapToScene(QPointF(slot.width() / 2.0, 2.0)))       # its top edge
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    _pointer(display, QPointF(WIDTH * 0.75, HEIGHT * 0.45))
    _settle(display, lambda: _prop(slot, "shown") is False)


NOW_PLAYING, STATS = "expandedOverlayNowPlaying", "expandedOverlaySystemStats"
AWAY = QPointF(WIDTH * 0.5, HEIGHT * 0.5)


@pytest.fixture
def stats_card(qt_app):
    """The user's System Stats card under the cover, on the real shared reader with a counted source."""
    from tests.test_system_stats_over_fullscreen import _Card
    from widgets.system_stats_runtime import reset_shared_system_stats_runtime_for_tests

    card = _Card()
    yield card
    card.model.retire()
    reset_shared_system_stats_runtime_for_tests()


def _draw_stats(display, card, *, now_playing=None, media=None, font_size=None, hold_ms=FAST["holdMs"],
                **options) -> None:
    display.scene.set_visualizer_overlay_stats_model(card.model)
    config = _config(now_playing=now_playing or {}, system_stats={"card": False, **options})
    _draw(display, media=media, config=config if font_size is None else {**config, "fontSize": font_size})
    for key, value in {**FAST, "holdMs": hold_ms}.items():
        _slot(display, STATS).setProperty(key, value)
    _pointer(display, AWAY)
    _open(display)


def _on(display, rect: QRectF) -> QPointF:
    """The middle of a rectangle of the card, as a point of the window."""
    return _root(display).mapToScene(rect.center())


def _hidden(display, name) -> bool:
    return _prop(_slot(display, name), "shown") is False


@pytest.mark.qt
def test_show_on_hover_brings_system_stats_back_holds_it_and_reads_exactly_meanwhile(display, stats_card):
    """Operator, 27 Dec: System Stats must come back "if you hover over where it was". It fades in, holds under the
    resting pointer, fades after it leaves, and its reader goes on exactly while the rows are up."""
    _draw_stats(display, stats_card, always_show=False, hover_reveal=True)
    slot = _slot(display, STATS)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    shown = _rect(slot, _root(display))
    _settle(display, lambda: _hidden(display, STATS))
    region = _named(_layer(display), "expandedOverlaySystemStatsHoverRegion")
    assert _rect(region, _root(display)) == shown                     # where it was, while it is faded out
    assert not stats_card.reads()

    rises: list[float] = []
    _pointer(display, _centre(slot))
    _settle(display, lambda: rises.append(float(_prop(slot, "presence"))) or rises[-1] >= 1.0)
    assert any(0.0 < value < 1.0 for value in rises) and rises == sorted(rises)
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))
    assert float(_prop(slot, "presence")) >= 1.0 and stats_card.reads()

    falls: list[float] = []
    _pointer(display, AWAY)
    _run(display, FAST["holdMs"] // 2, lambda: falls.append(float(_prop(slot, "presence"))))
    assert min(falls) >= 1.0
    _settle(display, lambda: falls.append(float(_prop(slot, "presence"))) or _hidden(display, STATS))
    assert any(0.0 < value < 1.0 for value in falls) and falls == sorted(falls, reverse=True)
    assert not stats_card.reads()


@pytest.mark.qt
def test_system_stats_hover_does_nothing_when_off_in_edit_or_with_nothing_to_show(display, stats_card):
    _draw_stats(display, stats_card, always_show=False, hover_reveal=False)
    slot = _slot(display, STATS)
    _settle(display, lambda: _prop(slot, "shown") is True)
    _settle(display, lambda: _hidden(display, STATS))
    _pointer(display, _centre(slot))
    _run(display, 300)
    assert _hidden(display, STATS) and not stats_card.reads()         # the option is off
    _pointer(display, AWAY)

    display.scene.set_visualizer_expanded_overlay_config(
        _config(system_stats={"always_show": False, "hover_reveal": True}))
    _root(display).setProperty("expandedOverlayEditing", True)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    _pointer(display, _centre(slot))
    _run(display, 200)
    assert _prop(slot, "hoverHeld") is False                          # Edit holds it, not the pointer
    _pointer(display, AWAY)
    _root(display).setProperty("expandedOverlayEditing", False)
    _settle(display, lambda: _hidden(display, STATS))

    display.scene.set_visualizer_overlay_stats_model(None)            # its rows are no longer wanted here
    _render(display)
    _pointer(display, _centre(slot))
    _run(display, 300)
    assert _hidden(display, STATS) and _prop(slot, "hoverHeld") is False


@pytest.mark.qt
def test_a_hover_changes_nothing_of_standing_system_stats(display, stats_card):
    _draw_stats(display, stats_card, always_show=True, hover_reveal=True)
    slot = _slot(display, STATS)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    lowest = [1.0]

    def sample():
        lowest[0] = min(lowest[0], float(_prop(slot, "presence")), float(_prop(slot, "contentOpacity")))

    for point in (_centre(slot), AWAY):
        _pointer(display, point)
        _run(display, 2 * (FAST["holdMs"] + FAST["fadeOutMs"]), sample)
    assert lowest == [1.0]


class _Beneath(QQuickItem):
    """What lies under the overlays: it notes the presses and wheel turns that reach it."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.reached: list[str] = []
        self.setSize(parent.size())
        self.setZ(-1.0)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)

    def mousePressEvent(self, event) -> None:
        self.reached.append("press")

    def wheelEvent(self, event) -> None:
        self.reached.append("wheel")


@pytest.mark.qt
def test_a_press_and_the_wheel_go_through_the_hover_region(display, stats_card):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent

    _draw_stats(display, stats_card, always_show=False, hover_reveal=True)
    slot = _slot(display, STATS)
    beneath = _Beneath(_layer(display))
    point = _centre(slot)
    _pointer(display, point)
    _settle(display, lambda: _prop(slot, "hoverHeld") is True and float(_prop(slot, "presence")) >= 1.0)
    _pointer(display, point, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
    _pointer(display, point, QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)
    QCoreApplication.sendEvent(display.window, QWheelEvent(
        point, point, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False))
    assert beneath.reached == ["press", "wheel"]
    _pointer(display, AWAY)


@pytest.mark.qt
@pytest.mark.parametrize("hovered, standing", [(NOW_PLAYING, STATS), (STATS, NOW_PLAYING)])
def test_in_a_shared_corner_a_hover_brings_an_overlay_back_where_it_had_stepped_aside(display, stats_card, hovered,
                                                                                     standing):
    """Two overlays in one corner: the older one steps aside for the newer. Faded out there, its region lies there,
    and the pointer brings it back there, under the pointer, while the standing one does not move."""
    options = {name: {"corner": "bottom_left", "hover_reveal": True, "always_show": name == standing}
               for name in (NOW_PLAYING, STATS)}
    # On entering the rows come after the track; a track that begins later is the newer one.
    media = _Media(hasTrack=standing == STATS)
    _draw_stats(display, stats_card, now_playing=options[NOW_PLAYING], media=media, font_size=16, **options[STATS])
    slot, peer = _slot(display, hovered), _slot(display, standing)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    media.update(hasTrack=True)
    _settle(display, lambda: float(_prop(peer, "presence")) >= 1.0)
    _settle(display, lambda: _hidden(display, hovered))
    region = _named(_layer(display), "expandedOverlay%sHoverRegion" % hovered.removeprefix("expandedOverlay"))
    place, still = _rect(region, _root(display)), _rect(peer, _root(display))
    assert float(_prop(slot, "stackShift")) > 0.0 and not place.intersects(still)

    _pointer(display, _centre(region))
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))
    assert _prop(slot, "hoverHeld") is True and float(_prop(slot, "presence")) >= 1.0
    assert _rect(slot, _root(display)) == _rect(region, _root(display)) == place
    assert _rect(peer, _root(display)) == still
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, hovered))


def _enter_together(display, card, corner, *, always, later_track=False, **now_playing) -> None:
    """Both in one corner, ``always`` standing; on entering the rows are the newer, a later track is newer than them."""
    options = {name: {"corner": corner, "hover_reveal": True, "always_show": name == always}
               for name in (NOW_PLAYING, STATS)}
    options[NOW_PLAYING].update(now_playing)
    media = _Media(hasTrack=not later_track)
    _draw_stats(display, card, now_playing=options[NOW_PLAYING], media=media, font_size=16, **options[STATS])
    _settle(display, lambda: _prop(_slot(display, STATS), "shown") is True)
    media.update(hasTrack=True)
    passing = STATS if always == NOW_PLAYING else NOW_PLAYING
    _settle(display, lambda: float(_prop(_slot(display, passing), "presence")) >= 1.0)
    _settle(display, lambda: _hidden(display, passing) and float(_prop(_slot(display, always), "presence")) >= 1.0)
    _run(display, 3 * FAST["stackGlideMs"])


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["bottom_left", "top_right"])
@pytest.mark.parametrize("always, later_track", [(NOW_PLAYING, False), (NOW_PLAYING, True), (STATS, True),
                                                 (STATS, False)],
                         ids=["track-rows_newer", "track-rows_older", "rows-track_newer", "rows-track_older"])
def test_what_stands_keeps_its_ground_under_the_pointer(display, stats_card, corner, always, later_track):
    """One stands by Always Show, the other faded in the same corner: with the pointer on the standing one nothing
    comes up and nothing moves, whichever of them was the newer."""
    _enter_together(display, stats_card, corner, always=always, later_track=later_track, media_controls=True)
    other, root = STATS if always == NOW_PLAYING else NOW_PLAYING, _root(display)
    still = _rect(_slot(display, always), root)
    points = [_on(display, still)]
    if always == NOW_PLAYING:
        play = next(item for item in _visual(_slot(display, always))
                    if item.objectName() == "expandedOverlayTransport_play")
        points.append(_on(display, _rect(play, root)))
    for point in points:
        _pointer(display, point)
        _run(display, 400)
        assert _prop(_slot(display, always), "hoverHeld") is True
        assert _hidden(display, other) and _rect(_slot(display, always), root) == still
    _pointer(display, AWAY)


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["bottom_left", "top_right"])
def test_a_place_partly_taken_brings_the_faded_one_back_beside_what_stands(display, stats_card, corner):
    _enter_together(display, stats_card, corner, always=NOW_PLAYING)
    root, rows, track = _root(display), _slot(display, STATS), _slot(display, NOW_PLAYING)
    still, old = _rect(track, root), _rect(_region(display, STATS), root)
    assert old.intersects(still) and not still.contains(old)
    free = QRectF(old)
    if corner.startswith("bottom"):
        free.setBottom(still.top() - 1.0)
    else:
        free.setTop(still.bottom() + 1.0)
    _pointer(display, _on(display, free))
    _settle(display, lambda: float(_prop(rows, "presence")) >= 1.0)
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))
    assert float(_prop(rows, "presence")) >= 1.0
    assert _rect(track, root) == still and not _rect(rows, root).intersects(still)
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, STATS))
    assert _rect(track, root) == still


@pytest.mark.qt
def test_one_that_grew_while_it_was_away_goes_beyond_what_stands_and_holds_from_where_it_was_found(
        display, stats_card):
    """The rows' old place at the edge became too small for them: the track above it does not make room."""
    _two_in_one_corner(display, stats_card)
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    root, rows, track = _root(display), _slot(display, STATS), _slot(display, NOW_PLAYING)
    _pointer(display, _centre(track))
    _settle(display, lambda: _up(display, NOW_PLAYING))
    options = {"corner": "bottom_left", "always_show": False, "hover_reveal": True}
    display.scene.set_visualizer_expanded_overlay_config(
        {**_config(now_playing=options, system_stats={**options, "text_height": 17.0}), "fontSize": 16})
    _render(display)
    still, old = _rect(track, root), _rect(_region(display, STATS), root)
    assert old.intersects(still) and old.bottom() > still.bottom()
    _pointer(display, _on(display, QRectF(old.x(), still.bottom(), old.width(), old.bottom() - still.bottom())))
    _settle(display, lambda: _up(display, STATS))
    assert _rect(track, root) == still and not _rect(rows, root).intersects(still)
    _stand_past_a_reveal(display)
    assert _up(display, STATS)
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, STATS))


@pytest.mark.qt
@pytest.mark.parametrize("change", [{"card": True}, {"border": False}], ids=["card", "border"])
def test_an_option_changed_under_the_resting_pointer_leaves_the_overlay_there(display, stats_card, change):
    _two_in_one_corner(display, stats_card)
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    track = _slot(display, NOW_PLAYING)
    _pointer(display, _centre(track))
    _settle(display, lambda: _up(display, NOW_PLAYING))
    options = {"corner": "bottom_left", "always_show": False, "hover_reveal": True}
    display.scene.set_visualizer_expanded_overlay_config(
        {**_config(now_playing=options, system_stats={**options, **change}), "fontSize": 16})
    lowest = [1.0]
    _run(display, 5 * (FAST["holdMs"] + FAST["fadeOutMs"]),
         lambda: lowest.append(float(_prop(track, "presence"))))
    assert min(lowest) >= 1.0 and float(_prop(track, "stackShift")) > 0.0
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, NOW_PLAYING))


@pytest.mark.qt
def test_edit_that_ends_under_the_resting_pointer_leaves_the_rows_standing(display, stats_card):
    _draw_stats(display, stats_card, always_show=False, hover_reveal=True)
    slot = _slot(display, STATS)
    _settle(display, lambda: _prop(slot, "shown") is True)
    _root(display).setProperty("expandedOverlayEditing", True)
    _settle(display, lambda: float(_prop(slot, "presence")) >= 1.0)
    _pointer(display, _centre(slot))
    lowest = [1.0]
    _root(display).setProperty("expandedOverlayEditing", False)
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]),
         lambda: lowest.append(float(_prop(slot, "presence"))))
    assert min(lowest) >= 1.0
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, STATS))


def _region(display, name):
    return _named(_layer(display), "expandedOverlay%sHoverRegion" % name.removeprefix("expandedOverlay"))


def _two_in_one_corner(display, card, corner="bottom_left") -> _Media:
    """Now Playing and System Stats in one corner, passing; the rows stay longer, as in the product."""
    media = _Media()
    options = {"corner": corner, "always_show": False, "hover_reveal": True}
    _draw_stats(display, card, now_playing=options, media=media, font_size=16, hold_ms=3 * FAST["holdMs"], **options)
    return media


def _up(display, *names) -> bool:
    return all(float(_prop(_slot(display, name), "presence")) >= 1.0 for name in names)


def _stand_past_a_reveal(display) -> None:
    _run(display, 5 * (FAST["holdMs"] + FAST["fadeOutMs"]))


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["bottom_left", "top_right"])
def test_both_faded_in_one_corner_each_comes_back_where_it_was_and_an_event_stacks_them_as_ever(
        display, stats_card, corner):
    media = _two_in_one_corner(display, stats_card, corner)
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    root = _root(display)
    places = {name: _rect(_slot(display, name), root) for name in (NOW_PLAYING, STATS)}
    assert not places[NOW_PLAYING].intersects(places[STATS])
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    for name, other in ((NOW_PLAYING, STATS), (STATS, NOW_PLAYING), (NOW_PLAYING, STATS)):
        assert {one: _rect(_region(display, one), root) for one in places} == places
        _pointer(display, root.mapToScene(places[name].center()))
        _settle(display, lambda name=name: _up(display, name))
        _stand_past_a_reveal(display)
        assert _up(display, name) and _rect(_slot(display, name), root) == places[name]
        assert _hidden(display, other)
        _pointer(display, AWAY)
        _settle(display, lambda name=name: _hidden(display, name))

    media.update(title="Track Two")
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    assert {name: _rect(_slot(display, name), root).y() for name in places} == {
        name: place.y() for name, place in places.items()}
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    # A track that comes alone stands at the corner's edge, whatever place it had.
    display.scene.set_visualizer_overlay_stats_model(None)
    assert float(_prop(_slot(display, NOW_PLAYING), "stackShift")) > 0.0
    media.update(title="Track Three")
    _settle(display, lambda: _up(display, NOW_PLAYING))
    assert float(_prop(_slot(display, NOW_PLAYING), "stackShift")) == 0.0


@pytest.mark.qt
def test_two_that_faded_at_the_same_place_come_back_together_and_both_stay(display, stats_card):
    """A track that comes while only the rows still stand takes the edge; it fades first, the rows return to the edge
    and fade there too: both were where the pointer now rests."""
    media = _two_in_one_corner(display, stats_card)
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _settle(display, lambda: _hidden(display, NOW_PLAYING))
    assert _up(display, STATS)
    media.update(title="Track Two")
    rows, track, root = _slot(display, STATS), _slot(display, NOW_PLAYING), _root(display)
    _settle(display, lambda: _up(display, NOW_PLAYING))
    assert float(_prop(rows, "stackShift")) > 0.0 and float(_prop(track, "stackShift")) == 0.0
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    shared = _rect(_region(display, STATS), root).intersected(_rect(_region(display, NOW_PLAYING), root))
    assert not shared.isEmpty()

    # Where only the taller one stood only that one comes back.
    tall = _rect(_region(display, STATS), root)
    _pointer(display, _on(display, QRectF(tall.x(), tall.y(), tall.width(), shared.top() - tall.top())))
    _settle(display, lambda: _up(display, STATS))
    assert _hidden(display, NOW_PLAYING)
    assert _rect(_region(display, NOW_PLAYING), root).intersects(_rect(rows, root))      # found where it was, not aside
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, STATS))

    _pointer(display, root.mapToScene(shared.center()))
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _stand_past_a_reveal(display)
    assert _up(display, NOW_PLAYING, STATS)
    assert not _rect(rows, root).intersects(_rect(track, root))
    _pointer(display, AWAY)
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    # Nothing of the hover is left: each region is its overlay's rectangle again.
    for name in (NOW_PLAYING, STATS):
        assert _rect(_region(display, name), root) == _rect(_slot(display, name), root)


@pytest.mark.qt
@pytest.mark.parametrize("change", [{"corner": "top_right"}, {"scale": 1.25}, {"offset_y": -0.1}, {"card": True}, None],
                         ids=["corner", "scale", "offset", "option", "edit"])
def test_a_changed_option_or_edit_forgets_the_place_and_the_same_options_again_do_not(display, stats_card, change):
    _two_in_one_corner(display, stats_card)
    track = _slot(display, NOW_PLAYING)
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _settle(display, lambda: _hidden(display, NOW_PLAYING) and _hidden(display, STATS))
    options = {"corner": "bottom_left", "always_show": False, "hover_reveal": True}
    own = {**options, "card": False}

    def publish(stats) -> None:
        display.scene.set_visualizer_expanded_overlay_config(
            {**_config(now_playing=options, system_stats=stats), "fontSize": 16})
        _render(display)

    publish(own)
    assert float(_prop(track, "stackShift")) > 0.0
    if change is None:
        # Brought back alone to its old place, then Edit: it stands where its options say, as Edit always showed it.
        _pointer(display, _centre(track))
        _settle(display, lambda: _up(display, NOW_PLAYING))
        display.scene.set_visualizer_overlay_stats_model(None)
        assert float(_prop(track, "stackShift")) > 0.0
        _root(display).setProperty("expandedOverlayEditing", True)
        _settle(display, lambda: float(_prop(track, "stackShift")) == 0.0)
        return
    publish({**own, **change})
    assert float(_prop(track, "stackShift")) == 0.0
    region = _region(display, NOW_PLAYING)
    assert _rect(region, _root(display)) == _rect(track, _root(display))
    _pointer(display, _centre(region))
    _settle(display, lambda: _up(display, NOW_PLAYING))


# --------------------------------------------------------------------------------------------- Always Show


@pytest.mark.qt
def test_always_show_keeps_both_up_and_a_change_fades_only_the_content(display):
    media = _Media()
    _draw(display, media=media, config=_config(preset={"always_show": True, "card": True},
                                               now_playing={"always_show": True}))
    _open(display)
    _settle(display, lambda: all(_prop(_slot(display, name), "presence") >= 1.0 for name in SLOTS))
    _run(display, 900)                               # well past every hold: still up
    assert all(_prop(_slot(display, name), "presence") >= 1.0 for name in SLOTS)
    card = _slot(display, "expandedOverlayPreset").findChild(QQuickItem, "expandedOverlayCard")
    assert card is not None and card.isVisible()
    lowest = {name: [1.0, 1.0] for name in SLOTS}

    def sample():
        for name in SLOTS:
            slot = _slot(display, name)
            lowest[name][0] = min(lowest[name][0], _prop(slot, "presence"))
            lowest[name][1] = min(lowest[name][1], _prop(slot, "contentOpacity"))

    display.scene.announce_visualizer_preset("Preset Echo")
    media.update(title="Track Two")
    _run(display, 700, sample)
    for name in SLOTS:
        assert lowest[name][0] >= 0.999, name        # never pops (nor even dips)
        assert lowest[name][1] < 0.2, name           # the content crossfades through
        assert _prop(_slot(display, name), "presence") >= 1.0
    assert _prop(_slot(display, "expandedOverlayPreset"), "contentText") == "Preset Echo"
    assert _prop(_slot(display, "expandedOverlayNowPlaying"), "contentTitle") == "Track Two"


# --------------------------------------------------------------------------- placement, stacking, priority


def _controls(root) -> dict[str, QRectF]:
    """The card's own controls where they show (the bottom tip at each of the three places a hover puts it)."""
    names = ("visualizerExpandGlyph", "visualizerExpandTooltip", "visualizerControlHint",
             "visualizerCameraResetGlyph", "visualizerPresetControls")
    found = {name: root.findChild(QQuickItem, name) for name in names}
    assert all(item is not None for item in found.values())
    rects = {name: _rect(item, root) for name, item in found.items() if item.width() > 0 and item.height() > 0}
    tip = root.findChild(QQuickItem, "visualizerPresetTooltip")
    reset, steps = rects["visualizerCameraResetGlyph"], rects["visualizerPresetControls"]
    # The glyph row places the controls; a tip's right edge is its glyph's (in the card's coordinates).
    for label, right in (("reset", reset.right()), ("previous", steps.left() + reset.width()),
                         ("next", steps.right())):
        root.setProperty("cameraActionTipX", right)
        rects[f"visualizerPresetTooltip@{label}"] = _rect(tip, root)
    root.setProperty("cameraActionTipX", 0.0)
    return rects


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["top_left", "top_right", "bottom_left", "bottom_right"])
def test_every_corner_places_both_inside_the_safe_area_stacked_clear_of_the_controls(display, corner):
    options = {"corner": corner, "always_show": True, "card": True}
    _draw(display, media=_Media(), config=_config(preset=options,
                                                  now_playing={**options, "media_controls": True}))
    root = _root(display)
    root.setProperty("controlHintsAvailable", True)    # reserve the 3D hint's corner too
    _open(display)
    _settle(display, lambda: all(_prop(_slot(display, name), "presence") >= 1.0 for name in SLOTS))
    _run(display, 300)                                 # stack glides settle
    layer = _layer(display)
    inset = float(layer.property("safeInset"))
    preset, now_playing = (_rect(_slot(display, name), root) for name in SLOTS)
    controls = _controls(root)
    assert "visualizerControlHint" in controls          # the 3D hint image is loaded and measured
    for rect in (preset, now_playing):
        assert rect.left() >= inset - 0.5 and rect.right() <= root.width() - inset + 0.5
        assert rect.top() >= inset - 0.5 and rect.bottom() <= root.height() - inset + 0.5
        for name, control in controls.items():
            assert not rect.intersects(control), (corner, name)
    assert not preset.intersects(now_playing)          # stacked, never overlapping
    # The newer (Now Playing appeared second on entering) sits nearer the corner's edge.
    if corner.startswith("bottom"):
        assert now_playing.bottom() > preset.bottom()
    else:
        assert now_playing.top() < preset.top()
    right = corner.endswith("right")
    assert (preset.center().x() > root.width() / 2.0) is right


@pytest.mark.qt
def test_the_older_overlay_returns_to_the_edge_when_the_newer_retires(display):
    _draw(display, media=_Media(), config=_config(preset={"corner": "bottom_left", "always_show": True}))
    _open(display)
    preset = _slot(display, "expandedOverlayPreset")
    _settle(display, lambda: _shown(display, "expandedOverlayNowPlaying")
            and float(preset.property("stackShift")) > 0.0)
    _settle(display, lambda: not _shown(display, "expandedOverlayNowPlaying")
            and float(preset.property("stackShift")) == 0.0)


# ----------------------------------------------------------------------- three in one corner, a very large text

ALL = (*SLOTS, STATS)


def _large_config(size, corner, *, preset=None, **both):
    options = {"corner": corner, "always_show": True, "card": True, **both}
    return {**_config(preset={**options, **(preset or {})}, now_playing={**options, "media_controls": True},
                      system_stats=options), "fontSize": size}


def _draw_three(display, card, config, *, stats=True) -> None:
    if stats:
        display.scene.set_visualizer_overlay_stats_model(card.model)
    _draw(display, media=_Media(), config=config)
    for key, value in FAST.items():
        _slot(display, STATS).setProperty(key, value)
    _pointer(display, AWAY)
    _open(display)


def _stand(display, names=ALL) -> dict[str, QRectF]:
    """Where they stand once each is plainly there and nothing glides."""
    _run(display, 2 * FAST["stackGlideMs"])
    _settle(display, lambda: all(float(_slot(display, name).opacity()) >= 1.0 for name in names))
    _run(display, 4 * FAST["stackGlideMs"])
    return {name: _rect(_slot(display, name), _root(display)) for name in names}


@pytest.mark.qt
@pytest.mark.parametrize("wide, high", [(1280, 720), (1707, 960)])
def test_three_very_large_ones_in_one_corner_never_lie_over_each_other(monkeypatch, request, wide, high):
    monkeypatch.setattr(sys.modules[__name__], "WIDTH", wide)
    monkeypatch.setattr(sys.modules[__name__], "HEIGHT", high)
    display, card = request.getfixturevalue("display"), request.getfixturevalue("stats_card")
    first = True
    for size in (60, 72):
        for corner in ("top_left", "top_right", "bottom_left", "bottom_right"):
            config = _large_config(size, corner)
            if first:
                _draw_three(display, card, config)
                first = False
            else:
                display.scene.set_visualizer_expanded_overlay_config(config)
            rects, root = _stand(display), _root(display)
            inset = float(_layer(display).property("safeInset"))
            safe = QRectF(inset, inset, root.width() - 2 * inset, root.height() - 2 * inset).adjusted(
                -0.5, -0.5, 0.5, 0.5)
            case = (size, corner, rects)
            for name, rect in rects.items():
                assert float(_slot(display, name).opacity()) >= 1.0 and safe.contains(rect), case
                assert not any(rect.intersects(control) for control in _controls(root).values()), case
                assert not any(rect.intersects(other) for peer, other in rects.items() if peer != name), case
            # The newest, the rows, stands in the corner itself.
            rows = rects[STATS]
            assert (rows.right() if corner.endswith("right") else rows.left()) == (
                pytest.approx(root.width() - inset if corner.endswith("right") else inset, abs=1.0)), case


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["top_left", "top_right", "bottom_left", "bottom_right"])
def test_three_that_fit_stand_in_one_column_a_gap_apart(display, stats_card, corner):
    _draw_three(display, stats_card, _large_config(24, corner))
    rects = _stand(display)
    gap = float(_layer(display).property("stackGap"))
    order = [rects[name] for name in (STATS, "expandedOverlayNowPlaying", "expandedOverlayPreset")]
    for near, far in zip(order, order[1:]):
        apart = near.top() - far.bottom() if corner.startswith("bottom") else far.top() - near.bottom()
        assert apart == pytest.approx(gap, abs=1.0)
        side = (near.right(), far.right()) if corner.endswith("right") else (near.left(), far.left())
        assert side[0] == pytest.approx(side[1], abs=1.0)


@pytest.mark.qt
@pytest.mark.parametrize("corner", ["bottom_left", "top_right"])
def test_a_hover_brings_one_back_in_the_column_beside_and_it_stays(display, stats_card, corner):
    config = _large_config(72, corner, always_show=False, hover_reveal=True)
    _draw_three(display, stats_card, config)
    away = QPointF(WIDTH * 0.5, 4.0)        # above them all: beside, the track reaches past the middle
    _pointer(display, away)
    # Entering ends with the rows in the corner and the track beside them; then all fade.
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    slot, root = _slot(display, NOW_PLAYING), _root(display)
    assert float(_prop(slot, "stackAside")) > 0.0
    _settle(display, lambda: all(_hidden(display, name) for name in ALL))
    place = _rect(slot, root)
    assert _rect(_region(display, NOW_PLAYING), root) == place
    assert not place.intersects(_rect(_region(display, STATS), root))
    _pointer(display, _on(display, place))
    _settle(display, lambda: _up(display, NOW_PLAYING))
    lowest = [1.0]
    _run(display, 6 * (FAST["holdMs"] + FAST["fadeOutMs"]), lambda: lowest.append(float(slot.opacity())))
    assert min(lowest) >= 1.0 and _rect(slot, root) == place and _hidden(display, STATS)
    # The rows come back in the corner beside it; it does not move.
    _pointer(display, _on(display, _rect(_region(display, STATS), root)))
    _settle(display, lambda: _up(display, STATS))
    assert _rect(slot, root) == place and not _rect(_slot(display, STATS), root).intersects(place)
    _pointer(display, away)
    _settle(display, lambda: all(_hidden(display, name) for name in ALL))


@pytest.mark.qt
def test_one_that_changes_its_column_does_it_unseen_and_the_others_glide(display, stats_card):
    _draw_three(display, stats_card, _large_config(60, "bottom_left"), stats=False)
    _stand(display, SLOTS)
    slots = {name: _slot(display, name) for name in ALL}
    seen = []

    def sample():
        seen.append({name: (slot.x(), slot.y(), float(slot.opacity())) for name, slot in slots.items()})

    for model, names in ((stats_card.model, ALL), (None, SLOTS)):
        seen.clear()
        sample()
        before = {name: slots[name].x() for name in SLOTS}
        display.scene.set_visualizer_overlay_stats_model(model)
        _settle(display, lambda: sample() or (model is None) == _hidden(display, STATS))
        _run(display, 8 * FAST["stackGlideMs"] + FAST["fadeInMs"], sample)
        _stand(display, names)
        changed = [name for name in SLOTS if slots[name].x() != before[name]]
        assert changed                                                  # the case is there
        for name in changed:
            for last, now in zip(seen, seen[1:]):
                # Between two frames it is nearly gone where it leaves and where it comes.
                assert last[name][0] == now[name][0] or max(last[name][2], now[name][2]) < 0.35
            fades = [frame[name][2] for frame in seen]
            low = fades.index(min(fades))
            assert fades[:low + 1] == sorted(fades[:low + 1], reverse=True) and fades[low:] == sorted(fades[low:])


@pytest.mark.qt
def test_a_longer_song_in_the_column_moves_what_stands_beside_it_in_sight(display, stats_card):
    """Now Playing grows wider with its song, not past the rows above it: the name beside it glides on, it neither
    fades nor jumps."""
    config = _large_config(48, "top_left")
    config["nowPlaying"]["mediaControls"] = False          # they alone make it as wide as it may be
    media = _Media(title="Go", artist="A")
    display.scene.set_visualizer_overlay_stats_model(stats_card.model)
    _draw(display, media=media, config=config)
    for name in ALL:
        for key, value in {**FAST, "stackGlideMs": 400}.items():
            _slot(display, name).setProperty(key, value)
    _open(display)
    _run(display, 1200)
    preset = _slot(display, "expandedOverlayPreset")
    assert float(_prop(preset, "stackAside")) > 0.0
    before, seen = preset.x(), []
    media.update(title="Gone", artist="B")
    _run(display, 1500, lambda: seen.append((preset.x(), float(preset.opacity()))))
    assert preset.x() > before + 20.0
    assert min(opacity for _, opacity in seen) >= 1.0
    places = [x for x, _ in seen]
    assert places == sorted(places) and any(before + 5.0 < x < preset.x() - 5.0 for x in places)


def _split_config(size, preset, now_playing, stats):
    shown = {"always_show": True, "card": True}
    return {**_config(preset={**shown, "corner": preset}, system_stats={**shown, "corner": stats},
                      now_playing={**shown, "corner": now_playing, "media_controls": True}), "fontSize": size}


@pytest.mark.qt
def test_overlays_of_two_corners_keep_clear_of_each_other_and_none_is_missing(display, stats_card):
    """Two corners on one side, or the column beside meeting the other corner's overlay: whoever would lie on another
    goes on, along the height too, and stays away only where the display has no place left."""
    left, right = ("top_left", "bottom_left"), ("top_right", "bottom_right")
    layouts = [(44, left[0], right[0], right[0]), (44, left[1], right[1], right[1]), (36, left[0], left[0], left[1]),
               (36, left[0], left[1], left[1]), (44, right[0], right[0], right[1]), (60, left[0], left[1], left[0]),
               (72, left[0], right[1], right[0]), (72, right[0], left[1], left[0])]
    _draw_three(display, stats_card, _split_config(*layouts[0]))
    for layout in layouts:
        display.scene.set_visualizer_expanded_overlay_config(_split_config(*layout))
        rects, root = _stand(display), _root(display)
        for name, rect in rects.items():
            assert not any(rect.intersects(other) for peer, other in rects.items() if peer != name), (layout, rects)
            assert not any(rect.intersects(control) for control in _controls(root).values()), (layout, rects)


def _at_1707(monkeypatch, request, card, config, media, preset):
    monkeypatch.setattr(sys.modules[__name__], "WIDTH", 1707)
    monkeypatch.setattr(sys.modules[__name__], "HEIGHT", 960)
    display = request.getfixturevalue("display")
    display.scene.set_visualizer_overlay_stats_model(card.model)
    _draw(display, media=media, preset=preset, config=config)
    for name in ALL:
        for key, value in {**FAST, "resizeMs": 380, "stackGlideMs": 650}.items():
            _slot(display, name).setProperty(key, value)
    _open(display)
    _run(display, 1200)
    _settle(display, lambda: all(float(_slot(display, name).opacity()) >= 1.0 for name in ALL))
    return display


@pytest.mark.qt
def test_while_now_playing_grows_with_its_song_nothing_lies_over_it(monkeypatch, request, stats_card):
    media = _Media(title="Go", artist="A")
    config = _large_config(60, "top_right")
    config["nowPlaying"]["mediaControls"] = False
    display = _at_1707(monkeypatch, request, stats_card, config, media, "Echo")
    preset, track, root = _slot(display, SLOTS[0]), _slot(display, NOW_PLAYING), _root(display)
    assert float(_prop(preset, "stackAside")) > 0.0
    worst, widths = [0.0], []

    def sample():
        both = _rect(preset, root).intersected(_rect(track, root))
        worst.append(min(both.width(), both.height()))
        widths.append(track.width())

    for title in ("Goings", "Go"):
        media.update(title=title)
        _run(display, 1500, sample)
    assert max(widths) > min(widths) + 100.0                             # the case is there
    assert max(worst) <= 1.0 and min(float(slot.opacity()) for slot in (preset, track)) >= 1.0


def _in_one_corner_of_two(size, **preset):
    """The name at the top left, the track and the rows at the top right, all with a card."""
    config = _split_config(size, "top_left", "top_right", "top_right")
    return {**config, "preset": {**config["preset"], **preset}}


def _lies_over(display, worst):
    """A sample: the deepest two overlays that can be seen lie over each other."""
    slots, root = [_slot(display, name) for name in ALL], _root(display)

    def sample():
        seen = [(_rect(slot, root), float(slot.opacity())) for slot in slots if slot.isVisible()]
        for index, (rect, opacity) in enumerate(seen):
            for other, others_opacity in seen[index + 1:]:
                both = rect.intersected(other)
                if min(opacity, others_opacity) > 0.05:
                    worst.append(min(both.width(), both.height()))

    return sample


LONG_NAME = "A Very Long Preset Name That Must Wrap Or Shrink To Fit The Room And Then Goes On Further Still"


@pytest.mark.qt
@pytest.mark.parametrize("wide, high", [(1280, 720), (1707, 960), (2560, 1440)])
def test_a_name_of_another_length_leads_nobody_over_another_and_leaves_no_room_behind(monkeypatch, request, wide, high):
    """At every text size the long name comes, a long song, a short song, the short name: whoever must go past another
    fades out and in once, and at the end all stand as before the long name."""
    monkeypatch.setattr(sys.modules[__name__], "WIDTH", wide)
    monkeypatch.setattr(sys.modules[__name__], "HEIGHT", high)
    display, card = request.getfixturevalue("display"), request.getfixturevalue("stats_card")
    media = _Media(title="Go")
    display.scene.set_visualizer_overlay_stats_model(card.model)
    _draw(display, media=media, preset="Echo", config=_in_one_corner_of_two(44))
    for name in ALL:
        for key, value in {**FAST, "resizeMs": 130, "stackGlideMs": 220}.items():
            _slot(display, name).setProperty(key, value)
    _pointer(display, QPointF(wide * 0.5, 2.0))
    _open(display)
    worst, moved = [0.0], 0
    sample = _lies_over(display, worst)

    def stand():
        _run(display, 700, sample)
        return {name: _rect(_slot(display, name), _root(display)) for name in ALL}

    for size in (24, 44, 60, 72):
        display.scene.set_visualizer_expanded_overlay_config(_in_one_corner_of_two(size))
        _run(display, 700)
        worst[:] = [0.0]
        before = stand()
        for step in (lambda: display.scene.announce_visualizer_preset(LONG_NAME),
                     lambda: media.update(title="A Much Longer Song Title Than That"),
                     lambda: media.update(title="Go"), lambda: display.scene.announce_visualizer_preset("Echo")):
            step()
            after = stand()
            moved += after[NOW_PLAYING].topLeft() != before[NOW_PLAYING].topLeft()
            assert max(worst) <= 1.0, (size, after)
        assert after == before, size
    assert moved or wide > 1707                                          # the case is there


def _fades_once(values) -> bool:
    low = values.index(min(values))
    return (values[low] < 0.05 and values[:low + 1] == sorted(values[:low + 1], reverse=True)
            and values[low:] == sorted(values[low:]) and values[-1] >= 1.0)


def _slowed(display) -> None:
    for name in ALL:
        for key, value in {**FAST, "resizeMs": 130, "stackGlideMs": 220}.items():
            _slot(display, name).setProperty(key, value)


@pytest.mark.qt
@pytest.mark.parametrize("wide, high, size", [(1280, 720, 60), (1707, 960, 24)])
def test_a_corner_or_a_position_changed_in_settings_is_taken_unseen_and_over_nobody(monkeypatch, request, wide, high,
                                                                                    size):
    monkeypatch.setattr(sys.modules[__name__], "WIDTH", wide)
    monkeypatch.setattr(sys.modules[__name__], "HEIGHT", high)
    display, card = request.getfixturevalue("display"), request.getfixturevalue("stats_card")
    tl, tr, bl, br = "top_left", "top_right", "bottom_left", "bottom_right"
    _draw_three(display, card, _split_config(size, tl, tr, br))
    _slowed(display)
    _run(display, 900)
    root, slots, worst, seen = _root(display), {name: _slot(display, name) for name in ALL}, [0.0], []
    over = _lies_over(display, worst)

    def sample():
        over()
        seen.append({name: (_rect(slot, root).center(), float(slot.opacity())) for name, slot in slots.items()})

    moved = _split_config(size, bl, bl, tl)
    moved["systemStats"]["offsetX"] = 0.3
    preset, track, rows = ALL
    for mover, config in ((track, _split_config(size, tl, br, br)), (track, _split_config(size, tl, tl, br)),
                          (track, _split_config(size, tl, bl, br)), (preset, _split_config(size, bl, bl, br)),
                          (rows, _split_config(size, bl, bl, tr)), (rows, _split_config(size, bl, bl, bl)),
                          (rows, _split_config(size, bl, bl, tl)), (rows, moved),
                          (preset, _split_config(size, tl, bl, bl)), (rows, _split_config(size, br, bl, tl))):
        seen.clear()
        worst[:] = [0.0]
        sample()
        display.scene.set_visualizer_expanded_overlay_config(config)
        _run(display, 1100, sample)
        case = (mover, config[{preset: "preset", track: "nowPlaying", rows: "systemStats"}[mover]]["corner"])
        assert max(worst) <= 1.0, case
        assert seen[0][mover][0] != seen[-1][mover][0], case                    # the case is there
        assert _fades_once([frame[mover][1] for frame in seen]), case
        for last, now in zip(seen, seen[1:]):       # it comes there unseen (a slow frame misses the end of the way out)
            assert last[mover][0] == now[mover][0] or now[mover][1] < 0.1, case


@pytest.mark.qt
def test_two_changes_of_the_corner_in_a_row_are_one_fade_and_one_taken_back_leaves_it_there(display, stats_card):
    tl, tr, bl, br = "top_left", "top_right", "bottom_left", "bottom_right"
    _draw_three(display, stats_card, _split_config(24, tl, tl, br))
    _slowed(display)
    _run(display, 900)
    track, publish = _slot(display, NOW_PLAYING), display.scene.set_visualizer_expanded_overlay_config
    for corner, last, first_wait in ((tr, bl, 40), (br, tr, 140), (tl, tr, 40)):
        before, seen = track.x(), []
        publish(_split_config(24, tl, corner, br))
        _run(display, first_wait, lambda: seen.append(float(track.opacity())))
        publish(_split_config(24, tl, last, br))
        _run(display, 1100, lambda: seen.append(float(track.opacity())))
        assert _prop(track, "corner") == last and float(track.opacity()) >= 1.0
        turns = [b - a for a, b in zip(seen, seen[1:]) if b != a]
        assert turns and sum((a < 0.0) != (b < 0.0) for a, b in zip(turns, turns[1:])) == 1    # down, then up
        assert (corner, last) != (tl, tr) or track.x() == before


@pytest.mark.qt
def test_in_edit_a_corner_and_an_offset_count_at_once(display, stats_card):
    _draw_three(display, stats_card, _split_config(24, "top_left", "top_right", "bottom_right"))
    _stand(display)
    _root(display).setProperty("expandedOverlayEditing", True)
    _run(display, 200)
    track, config = _slot(display, NOW_PLAYING), _split_config(24, "top_left", "bottom_left", "bottom_right")
    config["nowPlaying"]["offsetX"] = 0.1
    display.scene.set_visualizer_expanded_overlay_config(config)
    assert _prop(track, "corner") == "bottom_left" and float(_prop(track, "offsetX")) == pytest.approx(0.1)
    lowest = [1.0]
    _run(display, 300, lambda: lowest.append(float(track.opacity())))
    assert min(lowest) >= 1.0


@pytest.mark.qt
def test_one_moved_by_hand_and_out_of_its_column_lies_on_nobody_and_returns_when_it_is_free(display, stats_card):
    """The three in one corner are too many for its column: the name stands beside it, and its offset leads from there
    onto the track. Without the rows the place it was given is free."""
    config = _large_config(72, "top_left", preset={"offset_x": 0.25, "offset_y": -0.2})
    _draw_three(display, stats_card, config)
    rects = _stand(display)
    assert float(_prop(_slot(display, SLOTS[0]), "stackAside")) > 0.0    # the case is there
    for name, rect in rects.items():
        assert not any(rect.intersects(other) for peer, other in rects.items() if peer != name), rects
    display.scene.set_visualizer_overlay_media_model(_Media(hasTrack=False))
    display.scene.set_visualizer_overlay_stats_model(None)
    _settle(display, lambda: _hidden(display, STATS) and _hidden(display, NOW_PLAYING))
    alone, layer = _stand(display, SLOTS[:1])[SLOTS[0]], _layer(display)
    inset = float(layer.property("safeInset"))
    assert (alone.x(), alone.y()) == pytest.approx((inset + 0.25 * float(layer.property("safeWidth")), inset), abs=1.0)


@pytest.mark.qt
def test_a_long_and_a_short_name_in_turn_leave_the_names_overlay_standing(monkeypatch, request, stats_card):
    """The short name does not fit under the others and stands beside them; the long one, drawn smaller, would.
    It stays."""
    long, short = "A Rather Long Preset Name That Goes On And On", "Echo"
    config = _split_config(44, "top_left", "top_right", "bottom_left")
    config = {**config, "preset": {**config["preset"], "corner": "top_right"},
              "systemStats": {**config["systemStats"], "corner": "top_right"}}
    display = _at_1707(monkeypatch, request, stats_card, config, _Media(title="Midnight Drive"), short)
    slot = _slot(display, SLOTS[0])
    places = set()
    lowest = []
    for name in (long, short, long, short, long):
        display.scene.announce_visualizer_preset(name)
        lowest.append(1.0)

        def sample():
            lowest[-1] = min(lowest[-1], float(slot.opacity()))

        _run(display, 1500, sample)
        places.add((float(_prop(slot, "stackAside")) > 0.0, round(float(_prop(slot, "stackShift")))))
    assert min(lowest[1:]) >= 1.0 and len(places) == 1, (lowest, places)
    # The case is there: anew (an option changed and back), the long name has another place.
    display.scene.set_visualizer_expanded_overlay_config({**config, "fontSize": 43})
    _run(display, 200)
    display.scene.set_visualizer_expanded_overlay_config(config)
    _run(display, 2500)
    assert (float(_prop(slot, "stackAside")) > 0.0, round(float(_prop(slot, "stackShift")))) not in places


@pytest.mark.qt
@pytest.mark.parametrize("name, key", [(SLOTS[0], "preset"), (NOW_PLAYING, "now_playing")])
def test_always_show_turned_off_fades_it_at_once_and_on_brings_it_to_stand(display, name, key):
    _draw(display, media=_Media(), config=_config(**{key: {"always_show": True}}))
    _open(display)
    _settle(display, lambda: _up(display, name))
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))
    slot, fades = _slot(display, name), []
    slot.setProperty("holdMs", 60000)                                    # it does not wait the usual time first
    display.scene.set_visualizer_expanded_overlay_config(_config(**{key: {"always_show": False}}))
    _settle(display, lambda: fades.append(float(slot.opacity())) or _hidden(display, name))
    assert any(0.0 < value < 1.0 for value in fades) and fades == sorted(fades, reverse=True)
    display.scene.set_visualizer_expanded_overlay_config(_config(**{key: {"always_show": True}}))
    _settle(display, lambda: _up(display, name))
    _run(display, 300)
    assert _up(display, name)


@pytest.mark.qt
def test_the_oldest_gives_way_where_there_is_no_room_and_comes_back_with_it(display, stats_card):
    config = _large_config(72, "top_left", preset={"text_width": 12.0, "text_height": 6.0})
    _draw_three(display, stats_card, config)
    preset = _slot(display, "expandedOverlayPreset")
    _settle(display, lambda: _up(display, NOW_PLAYING, STATS))
    _settle(display, lambda: float(preset.opacity()) == 0.0)
    rows, track = (_rect(_slot(display, name), _root(display)) for name in (STATS, NOW_PLAYING))
    assert not rows.intersects(track)
    _root(display).setProperty("expandedOverlayEditing", True)          # Edit shows it to be grabbed
    _settle(display, lambda: float(preset.opacity()) >= 1.0)
    _root(display).setProperty("expandedOverlayEditing", False)
    _settle(display, lambda: float(preset.opacity()) == 0.0)
    display.scene.set_visualizer_overlay_media_model(_Media(hasTrack=False))
    display.scene.set_visualizer_overlay_stats_model(None)
    _settle(display, lambda: float(preset.opacity()) >= 1.0)


@pytest.mark.qt
def test_an_arrangement_made_in_a_column_too_long_for_the_display_stays_where_it_was_put(display, stats_card):
    """The offset stored with the three stacked past the display's end: from there it leads inside the safe area."""
    config = _large_config(72, "top_left")
    _draw_three(display, stats_card, config)
    rects, layer = _stand(display), _layer(display)
    gap, inset = float(layer.property("stackGap")), float(layer.property("safeInset"))
    column = inset + sum(rects[name].height() + gap for name in (STATS, NOW_PLAYING))
    put = (HEIGHT * 0.45, WIDTH * 0.5)                  # (y, x)
    offsets = {"offset_x": (put[1] - inset) / float(layer.property("safeWidth")),
               "offset_y": (put[0] - column) / float(layer.property("safeHeight"))}
    display.scene.set_visualizer_expanded_overlay_config(_large_config(72, "top_left", preset=offsets))
    rect = _stand(display)["expandedOverlayPreset"]
    assert (rect.y(), rect.x()) == pytest.approx(put, abs=1.0)


@pytest.mark.qt
def test_the_overlays_sit_below_the_cards_controls_the_osd_lane_and_the_menu(display):
    _draw(display, media=_Media(), config=_config(now_playing={"media_controls": True, "hover_reveal": False},
                                                  system_stats={"hover_reveal": True}))
    root = _root(display)
    loader = root.findChild(QQuickItem, "visualizerExpandedOverlays")
    # The card's controls are the bottom-right glyph row's members; the row stacks above the overlays.
    row = root.findChild(QQuickItem, "visualizerGlyphRow")
    assert row.parentItem() is loader.parentItem() and row.z() > loader.z()
    for name in ("visualizerExpandGlyph", "visualizerCameraResetGlyph", "visualizerPresetControls"):
        control = root.findChild(QQuickItem, name)
        assert control.parentItem().parentItem() is row, name          # each in its own slot of the row
    scene_root = display.scene.scene_root
    visualizer_lane = scene_root.findChild(QQuickItem, "visualizerPlace")
    osd_lane = scene_root.findChild(QQuickItem, "systemAudioOSDForegroundHost")
    assert osd_lane.parentItem() is visualizer_lane.parentItem() and osd_lane.z() > visualizer_lane.z()
    # Only the Media Controls take input: no text or artwork handler can swallow the card's own gestures.
    layer = _layer(display)
    takers = [item for item in _visual(layer) if item.metaObject().className().startswith("QQuickMouseArea")]
    handlers = [child for item in _visual(layer) for child in item.children()
                if child.metaObject().className().startswith(("QQuickTapHandler", "QQuickHoverHandler",
                                                              "QQuickWheelHandler", "QQuickDragHandler"))]
    # The Seek Bar's area (plan 1B.7g) exists but takes nothing while its option is off (not shown); it owns its
    # double-click like the segments when shown.
    seek_areas = [item for item in takers if item.objectName() == "expandedOverlaySeekArea"]
    assert len(seek_areas) == 1 and not seek_areas[0].isVisible() and seek_areas[0].property("consumesDoubleClick")
    takers = [item for item in takers if item not in seek_areas]
    # The handlers are Show On Hover's, one for each overlay that has it: passive (never blocking, never a press) and
    # off unless the option is on and there is something to show (no System Stats card here).
    # Beside them each overlay has one that says the pointer is on it as it stands.
    names = [handler.objectName() for handler in handlers]
    assert len(takers) == 3 and sorted(names) == 3 * ["expandedOverlayGround"] + [
        "expandedOverlayNowPlayingHover", "expandedOverlaySystemStatsHover"]
    assert all(handler.property("blocking") is False for handler in handlers)
    assert not any(handler.property("enabled") for handler in handlers if handler.objectName().endswith("Hover"))
    # Each press area is its segment's (the shared bar loads it into the segment).
    assert all(item.parentItem().parentItem().objectName().startswith("expandedOverlayTransport_") for item in takers)
    assert all(item.property("consumesDoubleClick") is True for item in takers)


@pytest.mark.qt
def test_a_showing_osd_keeps_priority_over_an_overlay_beneath_it(display):
    from rendering.quick.widgets.host import OverlayWidgetGeometry
    from rendering.quick.widgets.system_audio_osd import (
        RetainedSystemAudioOSDPresentation,
        SystemAudioOSDConfig,
        SystemAudioOSDPresentationModel,
    )

    _draw(display, media=None, config=_config(preset={"always_show": True}))
    _open(display)
    slot = _slot(display, "expandedOverlayPreset")
    _settle(display, lambda: _prop(slot, "presence") >= 1.0)
    toast = _rect(slot, display.scene.scene_root)
    model = SystemAudioOSDPresentationModel(SystemAudioOSDConfig.from_widgets_mapping({"system_audio_osd": {}}),
                                            runtime_generation=1)
    osd = RetainedSystemAudioOSDPresentation(
        host=display.scene.ordinary_widget_host, model=model,
        geometry=OverlayWidgetGeometry(toast.x(), toast.y(), 320.0, 60.0))
    # The OSD root's own first fade (from QML's default) passes; then it rests hidden, the toast showing.
    _settle(display, lambda: osd.item.opacity() == 0.0 and _prop(slot, "osdYield") == 1.0)
    assert _prop(slot, "osdBlocked") is False and slot.isVisible()
    model._set_revealed(True)
    _settle(display, lambda: _prop(slot, "osdYield") == 0.0 and not slot.isVisible())
    assert _prop(slot, "interactive") is False
    model._set_revealed(False)
    _settle(display, lambda: _prop(slot, "osdYield") == 1.0 and slot.isVisible())
    osd.retire()


# ------------------------------------------------------------------------------------------- Media Controls


def _click(display, item) -> None:
    centre = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        event = QMouseEvent(kind, centre, centre, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton if kind == QEvent.Type.MouseButtonPress
                            else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QCoreApplication.sendEvent(display.window, event)
    display.render()


@pytest.mark.qt
@pytest.mark.parametrize("style", ["bar", "floating"])
def test_media_controls_emit_one_semantic_request_only_while_admitted(display, style):
    media = _Media()
    _draw(display, media=media, config=_config(now_playing={"media_controls": True, "media_controls_style": style, "always_show": True}))
    _open(display)
    slot = _slot(display, "expandedOverlayNowPlaying")
    _settle(display, lambda: _prop(slot, "presence") >= 1.0)
    bar = _named(_root(display), "expandedOverlayMediaControls")
    assert bar.property("floatingGlyphs") is (style == "floating")
    if style == "floating":
        assert bar.property("color").alpha() == 0
    requests = []
    display.scene.visualizer_overlay_transport_requested.connect(requests.append)
    root = _root(display)
    controls = {key: _named(root, f"expandedOverlayTransport_{key}") for key in ("previous", "play", "next")}
    assert all(control is not None for control in controls.values())
    root.setProperty("widgetGlowAdmitted", False)      # not admitted: no Interaction Mode / Ctrl
    _click(display, controls["next"])
    assert requests == []
    root.setProperty("widgetGlowAdmitted", True)
    for key in ("previous", "play", "next"):
        _click(display, controls[key])
    assert requests == ["previous", "play", "next"]
    media.update(canNext=False)                        # the model says it cannot: nothing is asked
    _click(display, controls["next"])
    assert requests == ["previous", "play", "next"]


def _qml_type(item) -> str:
    """The QML component an item instantiates (``Name_QMLTYPE_n`` -> ``Name``)."""
    return item.metaObject().className().split("_QMLTYPE_", 1)[0]


@pytest.mark.qt
def test_the_song_is_never_smaller_than_the_artist_and_the_block_stays_in_its_half(display):
    """At the largest size the song is fitted to its column: the artist keeps its proportion to the size the song is
    drawn at and stands right under it, and the artwork leaves the text its half."""
    from core.settings.fullscreen_overlays import FONT_SIZE_MAX, FONT_SIZE_MIN, SCALE_MAX

    media = _Media(title="A Song With A Fairly Long Title", artist="An Artist")
    for font, scale in ((FONT_SIZE_MIN, 1.0), (30, 1.0), (FONT_SIZE_MAX, 1.0), (FONT_SIZE_MAX, SCALE_MAX)):
        config = {**_config(now_playing={"always_show": True, "scale": scale}), "fontSize": font}
        _draw(display, media=media, config=config, gate_closed=False)
        _settle(display, lambda: _shown(display, "expandedOverlayNowPlaying"))
        root = display.scene._visualizer_controls
        slot = _slot(display, "expandedOverlayNowPlaying")
        song, artist = (_slot(display, "expandedOverlay" + name) for name in ("Title", "Artist"))
        # What each line is drawn at: a halo is handed the fitted size.
        sizes = [next(child.property("pixelSize") for child in item.childItems()
                      if child.property("reach") is not None) for item in (song, artist)]
        assert sizes[0] >= sizes[1] > 0, (font, scale, sizes)
        assert font <= 30 or sizes[0] >= 30, (font, scale, sizes)              # a larger block never shrinks its song
        assert _rect(slot, root).right() <= root.width() / 2.0, (font, scale)
        under = _rect(artist, root).top() - _rect(song, root).top() - song.property("drawnHeight")
        assert -1.0 <= under <= sizes[0], (font, scale, under)


@pytest.mark.qt
def test_the_names_have_a_halo_on_the_bare_visualizer_and_not_on_a_card(display):
    for card in (False, True):
        shown = {"always_show": True, "card": card}
        _draw(display, media=_Media(), config=_config(preset=shown, now_playing=shown), gate_closed=False)
        _settle(display, lambda: all(_shown(display, name) for name in SLOTS))
        for name in ("expandedOverlayPresetText", "expandedOverlayTitle", "expandedOverlayArtist"):
            halo = next(item for item in _slot(display, name).childItems() if item.property("reach") is not None)
            effects = [item for item in _visual(halo) if item.objectName() == "textHaloEffect"]
            assert len(effects) == (0 if card else 1), name                    # one blur a line, or none
        album = next(item for item in _slot(display, "expandedOverlayAlbum").childItems()
                     if item.property("reach") is not None)
        assert not album.childItems()                                          # a line that is not shown has none


@pytest.mark.qt
def test_a_long_name_set_large_shrinks_before_it_is_cut(display):
    from core.settings.fullscreen_overlays import FONT_SIZE_MAX, SCALE_MAX

    def drawn(name, scale, font):
        config = {**_config(preset={"always_show": True, "scale": scale}), "fontSize": font}
        _draw(display, preset=name, config=config, gate_closed=False)
        display.scene.announce_visualizer_preset(name, reveal=True)
        _settle(display, lambda: _shown(display, "expandedOverlayPreset")
                and _prop(_slot(display, "expandedOverlayPreset"), "contentText") == name)
        item = _slot(display, "expandedOverlayPresetText")
        halo = next(child for child in item.childItems() if child.property("reach") is not None)
        return halo.property("pixelSize")

    usual = drawn("A Name Of Some Length", 1.0, 30)
    long = drawn("A Name Of Some Length", SCALE_MAX, FONT_SIZE_MAX)
    short = drawn("Tide", SCALE_MAX, FONT_SIZE_MAX)
    longest = drawn("A Name " * 40, SCALE_MAX, FONT_SIZE_MAX)
    assert usual == longest == 30 < long < short


@pytest.mark.qt
def test_long_metadata_uses_media_fitting_and_allotted_lines_for_every_row(display):
    from PySide6.QtQml import QQmlEngine, QQmlExpression

    def qml_value(item, expression):
        query = QQmlExpression(QQmlEngine.contextForObject(item), item, expression)
        result, undefined = query.evaluate()
        assert not undefined and not query.hasError(), query.error()
        return result

    media = _Media(title="An Unusually Long Track Name For A Narrow Text Box",
                   artist="A Very Long Artist Credit Featuring Several Other Artists",
                   album="A Long Album Name For The Same Narrow Text Box", showAlbum=True)
    # A narrow block (plan 1C.3: ``text_width`` is the block's width beyond its natural artwork column; the Media
    # artwork rule narrows the artwork in it and gives the text the rest).
    _draw(display, media=media, config=_config(now_playing={"always_show": True, "text_width": 6.0}))
    _open(display)
    slot = _slot(display, "expandedOverlayNowPlaying")
    _settle(display, lambda: _prop(slot, "presence") >= 1.0)
    layer = _layer(display)
    rows = [_named(layer, "expandedOverlay" + role) for role in ("Title", "Artist", "Album")]
    assert all(_qml_type(row) == "MediaMetadataText" for row in rows)
    roles = slot.property("customEditableChildRoles").toVariant()
    # The rows are the text group's (plan 1C.3: one part for all of them, the Media card's ``metadata``); the title and
    # album have no part of their own.
    group = next(role for role in roles if role["roleId"] == "metadata")["target"]
    assert all(row.parentItem() is group for row in rows)
    assert not {role["roleId"] for role in roles} & {"title", "album"}
    for row in rows:
        main = row.findChild(QQuickItem, "shadowedTextMain")
        assert main is not None and row.property("fontSizeMode") != 0
        # The engine's effective font shrinks, rather than just clipping an unchanged large font.
        assert qml_value(main, "fontInfo.pixelSize") < row.property("font").pixelSize()
    display.scene.set_visualizer_expanded_overlay_config(_config(
        now_playing={"always_show": True, "text_width": 6.0, "text_height": 12.0}))
    _run(display, 180)
    for row in rows:
        assert row.property("maximumLineCount") > 1
        main = row.findChild(QQuickItem, "shadowedTextMain")
        assert main.property("lineCount") > 1
        assert main.property("contentWidth") <= row.width() + 1.0
    assert _prop(slot, "contentAlbum") == media.values["album"]
    media.update(album="A Different Album With The Same Track And Artist")
    _settle(display, lambda: _prop(slot, "contentAlbum") == media.values["album"])


@pytest.mark.qt
def test_media_controls_are_the_media_cards_own_transport_bar_small(display):
    """Operator, 8 Nov: "it should have the media control bar just a small version". Now Playing's Media Controls are
    the one MediaTransportBar the Media card draws (shared, never a copy), below the card's size, and Fullscreen Edit's
    narrowest text box still holds the whole bar."""
    from core.settings.defaults import get_default_settings
    from rendering.quick.widgets.host import OverlayWidgetGeometry
    from rendering.quick.widgets.media import (
        MediaPresentationConfig,
        MediaPresentationModel,
        MediaPresentationStyle,
        RetainedMediaPresentation,
    )

    widgets = get_default_settings()["widgets"]
    config = MediaPresentationConfig.from_widgets_mapping(widgets)
    model = MediaPresentationModel(config, MediaPresentationStyle.project(config, widgets.get("shadows", {})),
                                   display.factory.media_artwork_provider)
    card = RetainedMediaPresentation(host=display.scene.ordinary_widget_host, model=model,
                                     geometry=OverlayWidgetGeometry(20.0, 20.0, 600.0, 300.0))
    try:
        display.render()
        card_bar = card.item.findChild(QQuickItem, "mediaControlsRow")
        assert card_bar is not None and _qml_type(card_bar) == "MediaTransportBar"

        # A text box narrower than anything (Fullscreen Edit's side handle) is floored at the bar's width.
        from dataclasses import replace

        model._replace_snapshot(replace(model._snapshot, has_track=True, title="Track One", artist="Artist One",
                                        playback_state="playing"))
        _draw(display, media=model, config=_config(now_playing={"media_controls": True, "always_show": True,
                                                                "text_width": 0.01}))
        _open(display)
        slot = _slot(display, "expandedOverlayNowPlaying")
        _settle(display, lambda: _prop(slot, "presence") >= 1.0)
        layer = _layer(display)
        bar = _named(layer, "expandedOverlayMediaControls")
        assert bar is not None and _qml_type(bar) == _qml_type(card_bar)
        # The card's bar parts (three segments of the one bar), each pressing with the overlay's own keys.
        segments = [_named(bar, f"expandedOverlayTransport_{key}") for key in ("previous", "play", "next")]
        assert all(segment is not None and segment.parentItem().parentItem() is bar for segment in segments)
        # The card's own look, from the one Media model.
        for name in ("iconColor", "separatorColor", "shadowEnabled", "shadowColor"):
            assert bar.property(name) == card_bar.property(name), name
        assert bar.property("playing") is card_bar.property("playing") is True
        # Small: shorter and much narrower than the card's bar.
        assert 0.0 < bar.height() < card_bar.height() and bar.width() < card_bar.width() / 2.0
        text_block = _named(layer, "expandedOverlayNowPlayingText")
        assert text_block.width() >= bar.width() - 0.5
        assert _rect(bar, layer).left() >= _rect(text_block, layer).left() - 0.5
    finally:
        display.scene.set_visualizer_overlay_media_model(None)
        card.retire()
        model.deleteLater()


def _manager_route(unit, *, menu=False, admission=True):
    from tests._display_manager_doubles import bare_display_manager

    calls = []
    unit.runtime = SimpleNamespace(input_controller=SimpleNamespace(input_state=SimpleNamespace(
        admission_open=admission, context_menu_active=menu)))
    manager = bare_display_manager(visualizer_on=unit, media_routes=dict(press=lambda source, key: (
        calls.append((source, key)) or True)))
    return (lambda target, key: manager.expanded_overlays.press_media_control(target, key)), calls


def test_the_display_manager_sends_a_press_to_the_one_media_transport_route():
    unit = SimpleNamespace(is_retired=False)
    route, calls = _manager_route(unit)
    for key in ("previous", "play", "next"):
        assert route(unit, key) is True
    assert calls == [(unit, "previous"), (unit, "play"), (unit, "next")]
    # Never another display's press, an unknown action, a retired unit, under the menu or with admission closed.
    assert route(unit, "volume_up") is False and route(SimpleNamespace(is_retired=False), "next") is False
    unit.is_retired = True
    assert route(unit, "next") is False
    menu_unit, closed_unit = SimpleNamespace(is_retired=False), SimpleNamespace(is_retired=False)
    menu_route, menu_calls = _manager_route(menu_unit, menu=True)
    closed_route, closed_calls = _manager_route(closed_unit, admission=False)
    assert menu_route(menu_unit, "next") is False and closed_route(closed_unit, "next") is False
    assert menu_calls == [] and closed_calls == [] and len(calls) == 3


def test_the_display_manager_sends_a_seek_to_the_one_media_seek_owner():
    """Plan 1B.7g: the Seek Bar's seek takes the Media Controls' admission and owner order: the expanded unit's Media
    owner first, then the others, the first that takes it wins (never fanned out); never another display's, under the
    menu, with admission closed or from a retired unit."""
    from tests._display_manager_doubles import bare_display_manager

    def unit(taken: bool, menu=False, admission=True):
        state = SimpleNamespace(admission_open=admission, context_menu_active=menu)
        calls: list[float] = []
        made = SimpleNamespace(is_retired=False, calls=calls,
                               runtime=SimpleNamespace(input_controller=SimpleNamespace(input_state=state)),
                               request_media_seek=lambda fraction: calls.append(fraction) or taken)
        return made

    expanded, other, third = unit(False), unit(True), unit(True)
    host = bare_display_manager(visualizer_on=expanded, displays=[other, expanded, third])
    route = host.expanded_overlays.seek
    assert route(expanded, 0.4) is True
    assert expanded.calls == [0.4] and other.calls == [0.4] and third.calls == []
    assert route(other, 0.4) is False
    for blocked in (unit(True, menu=True), unit(True, admission=False)):
        admit_double(host, host.visualizer_admission.visualizer, blocked)
        assert route(blocked, 0.5) is False and blocked.calls == []
    admit_double(host, host.visualizer_admission.visualizer, expanded)
    expanded.is_retired = True
    assert route(expanded, 0.5) is False


# ------------------------------------------------------------------------------------ the one Media source


@pytest.mark.qt
def test_the_overlays_add_no_media_consumer_and_leave_no_subscription(display):
    """The real Media model with a recording runtime service: drawing, every event and undrawing call nothing on it
    (no second Media query, lease or refresh) and leave its signal exactly as subscribed as before."""
    from dataclasses import replace

    from core.settings.defaults import get_default_settings
    from rendering.quick.widgets.media import (
        MediaPresentationConfig,
        MediaPresentationModel,
        MediaPresentationStyle,
    )

    class _Service:
        def __init__(self) -> None:
            self.calls = []

        def __getattr__(self, name):
            def record(*args, **kwargs):
                self.calls.append(name)
                return True
            return record

    service = _Service()
    widgets = get_default_settings()["widgets"]
    config = MediaPresentationConfig.from_widgets_mapping(widgets)
    style = MediaPresentationStyle.project(config, get_default_settings()["widgets"].get("shadows", {}))
    model = MediaPresentationModel(config, style, display.factory.media_artwork_provider, runtime_service=service)
    model._replace_snapshot(replace(model._snapshot, has_track=True, title="Track One", artist="Artist One",
                                    playback_state="playing"))
    signal = SIGNAL("stateChanged()")
    baseline = model.receivers(signal)
    _draw(display, media=model)
    _open(display)
    for cycle in range(3):
        display.scene.announce_visualizer_preset(f"Preset {cycle}")
        model._replace_snapshot(replace(model._snapshot, title=f"Track {cycle + 2}"))
        _run(display, 150)
        display.scene.set_visualizer_expanded_overlays_drawn(False)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        display.render()
        assert model.receivers(signal) == baseline
        display.scene.set_visualizer_expanded_overlays_drawn(True)
        display.render()
    assert service.calls == []
    display.scene.set_visualizer_overlay_media_model(None)
    display.scene.set_visualizer_expanded_overlays_drawn(False)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    display.render()
    assert model.receivers(signal) == baseline
    model.deleteLater()


# ------------------------------------------------------------------------------------ the owner's edges


@pytest.mark.qt
def test_the_owner_admits_the_overlays_exactly_while_drawn_display_wide_and_on(qt_app):
    from PySide6.QtWidgets import QApplication

    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.state import QuickWindowPolicy
    from tests._visualizer_presentation import make_visualizer_owner

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=778, screen=QApplication.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    owner = make_visualizer_owner(runtime, bar_count=32, initial_mode="extruded_bubble")
    scene = runtime.scene_controller
    try:
        owner.bind(engine_generation=1, activation_id=1)
        assert scene.visualizer_expanded_overlays_drawn is False
        owner.full_display.set_expanded_display(True)
        assert scene.visualizer_expanded_overlays_drawn is True
        owner.set_display_power(False)                    # parked displays hold no overlay
        assert scene.visualizer_expanded_overlays_drawn is False
        owner.set_display_power(True)
        assert scene.visualizer_expanded_overlays_drawn is True
        owner.full_display.set_expanded_display(False)
        assert scene.visualizer_expanded_overlays_drawn is False
        owner.full_display.set_expanded_display(True)
    finally:
        owner.retire()
        assert scene.visualizer_expanded_overlays_drawn is False   # they leave with the owner
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_the_modes_world_is_the_cards_own_again_after_full_screen(qt_app):
    """A mode whose world is the card's (Bubble) moves in the display-wide one only while that is drawn."""
    from PySide6.QtWidgets import QApplication

    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.window import QuickWindowPolicy
    from tests._visualizer_presentation import make_visualizer_owner

    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=779, screen=QApplication.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    owner = make_visualizer_owner(runtime, bar_count=32, initial_mode="bubble")
    try:
        owner.bind(engine_generation=1, activation_id=1)
        owner._started = True                              # its route is applied at each edge, with no engine behind it
        own = owner.controller.logical_world_extent
        owner.full_display.set_expanded_display(True)
        assert owner.controller.logical_world_is_display_wide and owner.controller.logical_world_extent != own
        owner.full_display.set_expanded_display(False)
        assert not owner.controller.logical_world_is_display_wide and owner.controller.logical_world_extent == own
    finally:
        owner.retire()
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


@pytest.mark.qt
def test_the_owner_flips_the_overlays_at_the_fade_through_midpoint(qt_app):
    """Animated, the overlays appear with the first display-wide record (the card at the bottom of its fade) and
    leave with the first ordinary one on the way back: never while the other side is drawn."""
    from unittest.mock import patch

    from rendering.quick.scene_controller import QuickSceneController
    from tools.expanded_visualizer_evidence import looped_fixture, owner_replay

    edges = []
    original = QuickSceneController.set_visualizer_expanded_overlays_drawn

    def recording(self, drawn):
        if bool(drawn) == self.visualizer_expanded_overlays_drawn:
            return                                              # said again, nothing changes
        presentation = self.visualizer_surface.presentation
        edges.append((bool(drawn), tuple(presentation.outer_rect), float(presentation.scene_fade)))
        original(self, drawn)

    with patch.object(QuickSceneController, "set_visualizer_expanded_overlays_drawn", recording):
        result = owner_replay(looped_fixture(loops=6), "extruded_bubble", expand_at=30, collapse_at=250,
                              animate=True)
    width, height = result["display"][2:]
    assert [drawn for drawn, _rect_, _fade in edges] == [True, False]
    (_on, entered_rect, entered_fade), (_off, left_rect, left_fade) = edges
    assert entered_rect[2] > width * 0.9 and entered_rect[3] > height * 0.9      # the display-wide card...
    # ...and the ordinary one: not display-wide (its authored size is a fixed card, so its share of the screen
    # depends on the screen the run has; the offscreen screen is only 800 wide), and smaller than the expanded one.
    assert left_rect[2] < width * 0.9 and left_rect[3] < height * 0.9
    assert left_rect[2] < entered_rect[2] and left_rect[3] < entered_rect[3]
    assert entered_fade < 0.5 and left_fade < 0.5                               # both at the fade's bottom
