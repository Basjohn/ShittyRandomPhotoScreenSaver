"""System Stats over the fullscreen Visualizer: the rows of the user's card on the display-wide card, by choice.

The production scene in the native core's hidden host (no window is shown), the real card model
(``SystemStatsPresentationModel``) on the real shared reader (``SystemStatsRuntimeService``) with a counted source:

* the rows are the card's own numbers, and change only when a number does;
* one reader: the card's own lease goes on while the rows are up and stops with them, a pause and the undrawn card;
* the rows fade in and out, stand while Always Show is on, and come with the other overlays' events when it is off;
* with the other overlays in their usual corners nothing overlaps, at the smallest and largest size, on a 1080p and a 4K
  display, with a long preset name; three in one corner stack;
* Fullscreen Edit moves and sizes them, and leaves them out while they are not shown.

Every value a test writes is test-owned.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QRect
from PySide6.QtQuick import QQuickItem

from core.system_stats.source import CpuRamSample
from tests.test_qtquick_system_stats_presentation import _model
from tests.test_system_stats_runtime import _Harness
from tests.test_visualizer_expansion_fullscreen_edit import _Fullscreen, _manager, _projection, _seed
from tests.test_visualizer_expansion_overlays import (
    CHROME,
    FAST,
    _config,
    _controls,
    _draw,
    _layer,
    _Media,
    _open,
    _rect,
    _root,
    _run,
    _settle,
    _slot,
    _visual,
)
from tests.test_visualizer_expansion_overlays import display as _display_fixture
from widgets.system_stats_runtime import (
    SystemStatsRuntimeService,
    reset_shared_system_stats_runtime_for_tests,
    shared_system_stats_owner_count,
)

display = _display_fixture
pytestmark = pytest.mark.qt
STATS = "expandedOverlaySystemStats"
ALL = ("expandedOverlayPreset", "expandedOverlayNowPlaying", STATS)
LONG = "An Unusually Long Preset Name That Would Cross The Whole Display If Nothing Held It Back At All"


class _Source:
    """A whole reading each time; ``cpu`` is what the next one says."""

    def __init__(self) -> None:
        self.calls = 0
        self.cpu = 25.0
        self.gpu = "ok"

    def sample(self) -> CpuRamSample:
        self.calls += 1
        return CpuRamSample("ok", self.cpu, "ok", 4 * 1024**3, 16 * 1024**3, "ok", 7200.0, "ok", 2048.0, 1024.0,
                            self.gpu, 40.0, 1800, 90.0)

    def close(self) -> None:
        pass


class _Card:
    """The user's card under the cover: its model, its one lease on the shared reader, and that reader's clock."""

    def __init__(self) -> None:
        reset_shared_system_stats_runtime_for_tests()
        self.harness, self.sources, self.next_source = _Harness(), [], _Source
        self.service = SystemStatsRuntimeService(
            source_factory=lambda: self.sources.append(self.next_source()) or self.sources[-1],
            schedule=self.harness.schedule, submit_factory=self.harness.submit_factory,
            ui_dispatch=self.harness.ui_dispatch)
        self.model = _model(self.service)
        self.model.activate(object())
        self.pulse()
        self.model.set_presentation_covered(True)          # the Visualizer covers the display

    @property
    def readings(self) -> int:
        return sum(source.calls for source in self.sources)

    @property
    def leases(self) -> tuple[int, int]:
        cardinality = self.service.shared_owner.cardinality()
        return cardinality["attached_leases"], cardinality["active_leases"]

    def pulse(self, times: int = 1) -> None:
        """Let every pending clock run out and every reading finish, ``times`` over."""
        for _ in range(times):
            for _pending in range(len(self.harness.scheduled)):
                self.harness.fire_next_timer()
            while self.harness.submissions:
                self.harness.finish_next()

    def reads(self) -> bool:
        before = self.readings
        self.pulse(2)
        return self.readings > before


@pytest.fixture
def card(qt_app):
    card = _Card()
    yield card
    card.model.retire()
    reset_shared_system_stats_runtime_for_tests()


def _fast(display) -> None:
    for key, value in FAST.items():
        _slot(display, STATS).setProperty(key, value)


def _presence(display, name=STATS) -> float:
    return float(_slot(display, name).property("presence"))


def _shown_with(display, card, config=None, media=None) -> None:
    display.scene.set_visualizer_overlay_stats_model(card.model if card is not None else None)
    _draw(display, media=media, config=config if config is not None else _config(system_stats={"always_show": True}))
    _fast(display)
    _open(display)


def _texts(display) -> dict[str, str]:
    return {item.objectName(): item.property("text") for item in _visual(_slot(display, STATS))
            if item.objectName().startswith("expandedOverlayStats") and item.property("text") is not None}


def _item(display, name):
    return next(item for item in _visual(_slot(display, STATS)) if item.objectName() == name)


# ----------------------------------------------------------------------------------------------- the rows


def test_without_the_card_nothing_of_it_exists(display):
    _shown_with(display, None)
    _run(display, 400)
    slot = _slot(display, STATS)
    assert slot.property("shown") is False and not slot.isVisible()
    assert not [item for item in _visual(slot) if item.objectName().startswith("expandedOverlayStats")]


def test_the_rows_fade_in_with_the_cards_own_numbers_and_stay(display, card):
    _shown_with(display, card)
    rises = []
    _settle(display, lambda: rises.append(_presence(display)) or rises[-1] >= 1.0)
    assert any(0.0 < value < 1.0 for value in rises) and rises == sorted(rises)
    card.pulse()
    texts, model = _texts(display), card.model
    for prefix, value in (("Cpu", "cpuValue"), ("Memory", "ramValue"), ("Uptime", "uptimeValue"),
                          ("Network", "networkValue"), ("Gpu", "gpuValue")):
        shown = texts[f"expandedOverlayStats{prefix}Value"]
        assert shown == getattr(model, value).removeprefix("\u2193 ") and shown
    # Small print only where it says something of the moment; download and upload are a pair of one size.
    assert texts["expandedOverlayStatsMemoryDetail"] == model.ramDetail
    assert "\u2191 " + texts["expandedOverlayStatsNetworkPairedValue"] == model.networkUpValue
    assert not {model.cpuDetail, model.gpuDetail, model.uptimeDetail} & set(texts.values())
    marks = [item for item in _visual(_slot(display, STATS)) if item.objectName() == "rateMark" and item.isVisible()]
    assert sorted(mark.property("text") for mark in marks) == ["\u2191", "\u2193"]
    pair = [_item(display, "expandedOverlayStatsNetwork" + name) for name in ("Value", "PairedValue")]
    assert pair[0].property("font").pixelSize() == pair[1].property("font").pixelSize()
    # They stand: well past a passing overlay's whole stay the rows are still up.
    _run(display, 3 * (FAST["holdMs"] + FAST["fadeOutMs"]))
    assert _presence(display) >= 1.0


def test_a_row_changes_only_when_its_number_does(display, card):
    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    card.pulse()
    values = [item for item in _visual(_slot(display, STATS)) if item.objectName().startswith("expandedOverlayStats")
              and item.property("text") is not None]
    changed = []
    for item in values:
        item.textChanged.connect(lambda name=item.objectName(): changed.append(name))
    before = card.readings
    card.pulse(3)
    assert card.readings > before and changed == []              # readings came, the numbers did not move
    card.sources[-1].cpu = 61.0
    card.pulse()
    assert changed == ["expandedOverlayStatsCpuValue"]


def test_the_gpus_row_leaves_and_the_others_stay(display, card):
    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    card.pulse()
    _run(display, 600)
    slot = _slot(display, STATS)
    tall = slot.height()
    rows = {item.objectName(): item for item in _visual(slot)}
    second, third = rows["expandedOverlayStatsGpu"].y(), rows["expandedOverlayStatsMemory"].y()
    assert rows["expandedOverlayStatsCpu"].y() < second < third
    card.sources[-1].gpu = "unavailable"
    card.pulse()
    _run(display, 1100)
    assert not rows["expandedOverlayStatsGpu"].isVisible() and slot.height() < tall
    assert rows["expandedOverlayStatsNetwork"].isVisible()
    assert rows["expandedOverlayStatsMemory"].y() == pytest.approx(second, abs=1.0)         # the others closed up


# ------------------------------------------------------------------------------------- one reader, on screen


def test_one_reader_and_only_while_the_rows_are_on_screen(display, card):
    """The card's own lease reads on under the cover while its rows are up. Nothing else reads, and nothing reads
    while they are not: faded out, paused, or the display-wide card gone."""
    assert not card.reads()                                      # covered, nothing over the Visualizer yet
    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    assert card.reads()
    assert card.leases == (1, 1) and shared_system_stats_owner_count() == 1
    readings = card.readings
    card.pulse()
    assert card.readings - readings <= 1                         # one pulse, one reading

    scene = display.scene
    scene.set_ordinary_widgets_held(True)                        # paused, or the displays off
    assert not card.reads() and card.leases[1] == 0
    scene.set_ordinary_widgets_held(False)
    assert card.reads()

    scene.set_visualizer_overlay_stats_model(None)               # switched off: it fades out as it stands
    assert not card.reads()
    falls = []
    _settle(display, lambda: falls.append(_presence(display)) or falls[-1] == 0.0)
    assert any(0.0 < value < 1.0 for value in falls)
    assert _slot(display, STATS).property("shown") is False
    scene.set_visualizer_overlay_stats_model(card.model)
    _settle(display, lambda: _presence(display) >= 1.0)
    assert card.reads()

    scene.set_visualizer_expanded_overlays_drawn(False)          # the Visualizer is a card again
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    display.render()
    assert not card.reads()
    card.model.set_presentation_covered(False)                   # and the user's card reads for itself
    assert card.reads() and card.leases == (1, 1)


@pytest.mark.parametrize("stood_before", [False, True], ids=["switched_on", "standing"])
def test_the_card_reads_on_after_a_renewal(display, card, stood_before):
    """Leaving Settings retires the overlays' stage and makes a new one in one call, so both are there until the event
    loop turns. The scene listens to the new one: its rows are read for from their first moment, and only while up."""
    _shown_with(display, card if stood_before else None)
    if stood_before:
        _settle(display, lambda: _presence(display) >= 1.0)
    scene = display.scene
    scene.set_visualizer_expanded_overlays_drawn(False)
    scene.set_visualizer_overlay_stats_model(card.model)
    scene.set_visualizer_expanded_overlays_drawn(True)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    display.render()
    _fast(display)
    _settle(display, lambda: _presence(display) >= 1.0)
    assert card.reads()
    assert _texts(display)["expandedOverlayStatsGpuValue"] == card.model.gpuValue != "0%"
    scene.set_visualizer_overlay_stats_model(None)
    assert not card.reads()


def test_a_card_that_is_gone_is_told_nothing(display, card):
    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    card.model.retire()
    assert card.model.set_overlay_shown(True) is False
    display.scene.set_visualizer_overlay_stats_model(None)
    assert not card.reads()


# --------------------------------------------------------------------------------------------- its events


def test_the_rates_keep_their_last_numbers_until_a_restarted_reader_has_new_ones(display, card):
    from dataclasses import replace

    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    card.pulse()
    before, sample = _texts(display), _Source.sample

    class Warming(_Source):
        def sample(self):
            whole = sample(self)
            return whole if self.calls > 1 else replace(
                whole, cpu_status="warming", cpu_pct=None, network_status="warming", network_rx_bps=None,
                network_tx_bps=None)

    card.next_source = Warming
    display.scene.set_ordinary_widgets_held(True)
    display.scene.set_ordinary_widgets_held(False)
    card.harness.fire_timer(0)
    card.harness.finish_next()
    assert isinstance(card.sources[-1], Warming) and card.sources[-1].calls == 1
    assert _texts(display) == before
    card.sources[-1].cpu = 61.0
    card.pulse()
    assert _texts(display)["expandedOverlayStatsCpuValue"] == "61%"


def test_without_always_show_it_comes_with_the_others_events_and_reads_only_then(display, card):
    media = _Media()
    _shown_with(display, card, _config(system_stats={"always_show": False}), media)
    _settle(display, lambda: _presence(display) >= 1.0)
    _settle(display, lambda: _slot(display, STATS).property("shown") is False)
    assert not card.reads()
    events = (lambda: display.scene.announce_visualizer_preset("Preset Bravo"),
              lambda: media.update(title="Track Two"),
              lambda: (media.update(playbackState="paused"), _run(display, 60),
                       media.update(playbackState="playing")))
    for event in events:
        event()
        _settle(display, lambda: _presence(display) >= 1.0)
        assert card.reads()
        _settle(display, lambda: _slot(display, STATS).property("shown") is False)
        assert not card.reads()


def test_an_event_leaves_standing_rows_as_they_are(display, card):
    media = _Media()
    _shown_with(display, card, media=media)
    _settle(display, lambda: _presence(display) >= 1.0)
    lowest = [1.0]

    def sample():
        slot = _slot(display, STATS)
        lowest[0] = min(lowest[0], float(slot.property("presence")), float(slot.property("contentOpacity")))

    display.scene.announce_visualizer_preset("Preset Bravo")
    media.update(title="Track Two")
    _run(display, 500, sample)
    assert lowest == [1.0]


# --------------------------------------------------------------------------------------------- its place


@pytest.fixture(params=[(1920, 1080, 1.0), (3840, 2160, 1.0)], ids=["1080p", "4k"])
def screen(request, qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(*request.param[:2], dpr=request.param[2])
    try:
        yield host
    finally:
        host.close()


def _draw_on(screen, card, config, preset, media) -> None:
    """The three overlays on a display of any size, each standing."""
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import (
        resolve_expanded_visualizer_presentation,
        resolve_visualizer_presentation,
    )

    ordinary = resolve_visualizer_presentation(policy=get_visualizer_presentation_policy("extruded_bubble"),
                                               display_size=screen.logical, outer_origin=(30.0, 400.0), **CHROME)
    scene = screen.scene
    scene.apply_visualizer_presentation(
        resolve_expanded_visualizer_presentation(ordinary, display_size=screen.logical), active=True)
    scene.set_visualizer_expanded_overlay_config(config)
    scene.announce_visualizer_preset(preset, reveal=False)
    scene.set_visualizer_overlay_media_model(media)
    scene.set_visualizer_overlay_stats_model(card.model)
    scene.set_visualizer_expanded_overlays_drawn(True)
    _root(screen).setProperty("controlHintsAvailable", True)
    screen.render()


@pytest.mark.parametrize("on_card", (False, True), ids=("bare", "card"))
def test_nothing_overlaps_at_any_size(screen, card, on_card):
    from core.settings.fullscreen_overlays import FONT_SIZE_MAX, FONT_SIZE_MIN, SCALE_MAX, SCALE_MIN

    base = {"always_show": True, "card": on_card}
    card.pulse()
    media = _Media(title="A Long Song Title That Goes On For Quite Some While", artist="An Artist")
    seen = {}
    drawn = False
    for font, scale in ((FONT_SIZE_MIN, SCALE_MIN), (FONT_SIZE_MIN, 1.0), (30, 1.0), (FONT_SIZE_MAX, 1.0),
                        (FONT_SIZE_MAX, SCALE_MAX)):
        config = _config(preset=base, now_playing={**base, "media_controls": True, "seek_bar": True},
                         system_stats={**base, "scale": scale})
        config["fontSize"] = font
        if not drawn:
            _draw_on(screen, card, config, LONG, media)
            drawn = True
        else:
            screen.scene.set_visualizer_expanded_overlay_config(config)
        _settle(screen, lambda: all(_presence(screen, name) >= 1.0 for name in ALL))
        _run(screen, 900)                                        # the cards' own easing to the new size
        root = _root(screen)
        inset = float(_layer(screen).property("safeInset"))
        rects = {name: _rect(_slot(screen, name), root) for name in ALL}
        stats = rects[STATS]
        assert stats.left() >= inset - 0.5 and stats.right() <= root.width() - inset + 0.5
        assert stats.top() >= inset - 0.5 and stats.bottom() <= root.height() - inset + 0.5
        for name, other in rects.items():
            assert name == STATS or not stats.intersects(other), (font, scale, name)
        for name, control in _controls(root).items():
            assert not stats.intersects(control), (font, scale, name)
        assert stats.width() <= root.width() / 3.0 + 0.01                   # at most a third of the display
        # Every row is whole, inside the card.
        for item in _visual(_slot(screen, STATS)):
            if item.objectName() in ("expandedOverlayStatsCpu", "expandedOverlayStatsMemory",
                                     "expandedOverlayStatsUptime", "expandedOverlayStatsNetwork",
                                     "expandedOverlayStatsGpu"):
                row = _rect(item, root)
                assert item.isVisible() and stats.adjusted(-0.5, -0.5, 0.5, 0.5).contains(row), (font, scale)
        # Every bar starts and ends on a whole pixel of the display.
        ratio = screen.dpr
        for item in _visual(_slot(screen, STATS)):
            if "Track" in item.objectName() and item.isVisible():
                bar = _rect(item, root)
                for edge in (bar.left(), bar.right(), bar.top(), bar.bottom()):
                    assert edge * ratio == pytest.approx(round(edge * ratio), abs=0.01), (font, scale, item.objectName())
        seen[font, scale] = stats.width()
    sizes = list(seen.values())
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]


def test_three_in_one_corner_stack_with_the_newest_at_the_edge(display, card):
    corner = {"corner": "top_right", "always_show": True, "card": True}
    _shown_with(display, card, _config(preset=corner, now_playing=corner, system_stats={**corner, "scale": 0.5}),
                _Media())
    newest = set()
    for arrives in (None, "now_playing", "system_stats"):
        if arrives == "now_playing":                                  # one that is new to the corner takes the edge
            display.scene.set_visualizer_overlay_media_model(None)
            _settle(display, lambda: _slot(display, "expandedOverlayNowPlaying").property("shown") is False)
            display.scene.set_visualizer_overlay_media_model(_Media(title="Track Three"))
        elif arrives == "system_stats":
            display.scene.set_visualizer_overlay_stats_model(None)
            _settle(display, lambda: _slot(display, STATS).property("shown") is False)
            display.scene.set_visualizer_overlay_stats_model(card.model)
        _settle(display, lambda: all(_presence(display, name) >= 1.0 for name in ALL))
        _run(display, 900)
        rects = [_rect(_slot(display, name), _root(display)) for name in ALL]
        for index, first in enumerate(rects):
            for second in rects[index + 1:]:
                assert not first.intersects(second)
        order = sorted(ALL, key=lambda name: -int(_slot(display, name).property("order")))
        tops = [_rect(_slot(display, name), _root(display)).top() for name in order]
        assert tops == sorted(tops)
        newest.add(order[0])
    assert len(newest) > 1 and STATS in newest                   # the rows stood at the edge, and under another


# ----------------------------------------------------------------------------------------- Fullscreen Edit


def test_fullscreen_edit_moves_and_sizes_the_rows_and_save_draws_what_the_draft_showed(display, card, tmp_path):
    from core.settings.fullscreen_overlays import PLACEMENT_KEYS

    settings = _manager(tmp_path)
    seeded = _seed(settings)
    _shown_with(display, card, _projection(seeded), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: all(_presence(display, name) >= 1.0 for name in ALL))

    def frame():
        return QRect(edit.item("system_stats").current_global_rect)

    before = frame()
    edit.drag("system_stats", -200, 60)
    # Where it was dragged, but for Edit's own snap to a guide.
    assert (frame().x() - before.x(), frame().y() - before.y()) == pytest.approx((-200, 60), abs=10)
    assert frame().size() == before.size()
    before = frame()
    edit.wheel("system_stats", -2)
    assert frame().width() < before.width() and frame().height() < before.height()
    ratio = before.width() / before.height()
    assert frame().width() / frame().height() == pytest.approx(ratio, rel=0.03)
    before = frame()
    edit.side("system_stats", "left", -60)
    assert frame().width() > before.width() and frame().right() == before.right()
    assert frame().height() == before.height()
    before = frame()
    edit.side("system_stats", "bottom", 40)
    assert frame().height() > before.height() and frame().top() == before.top()
    drawn = frame()
    assert edit.owner.save()
    saved = settings.get("widgets.spotify_visualizer.fullscreen_overlays")
    assert {k: v for k, v in saved["system_stats"].items() if k not in PLACEMENT_KEYS["system_stats"]} == {
        k: v for k, v in seeded["system_stats"].items() if k not in PLACEMENT_KEYS["system_stats"]}
    assert saved["preset"] == seeded["preset"] and saved["now_playing"] == seeded["now_playing"]
    display.scene.set_visualizer_expanded_overlay_config(_projection(saved))
    _run(display, 700)
    committed = _rect(_slot(display, STATS), display.scene.scene_root).toRect()
    assert committed.getRect() == pytest.approx(drawn.getRect(), abs=2)


ROWS = ("Cpu", "Gpu", "Memory", "Uptime", "Network")


def _seen(display) -> list[str]:
    rows = {item.objectName(): item for item in _visual(_slot(display, STATS))}
    return [name for name in ROWS if rows[f"expandedOverlayStats{name}"].isVisible()]


def test_a_lower_box_shows_fewer_rows_and_a_taller_one_brings_them_back(display, card, tmp_path):
    """Fullscreen Edit's bottom handle: whole rows leave from the end, those that stay fill the box, one always stays,
    and Save draws what the draft showed."""
    settings = _manager(tmp_path)
    _shown_with(display, card, _projection(_seed(settings, system_stats={"always_show": True})), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: _presence(display) >= 1.0)
    card.pulse()
    _run(display, 600)
    item, counts = edit.item("system_stats"), [len(_seen(display))]
    full = item.current_global_rect.height()
    assert counts == [5]

    def rows_fill_the_box():
        shown = [_rect(_item(display, f"expandedOverlayStats{name}"), _slot(display, STATS)) for name in _seen(display)]
        assert shown[0].top() == pytest.approx(0.0, abs=1.0)
        assert shown[-1].bottom() == pytest.approx(_slot(display, STATS).height(), abs=len(shown) + 1.0)
        assert all(above.bottom() < below.top() for above, below in zip(shown, shown[1:]))

    falls = []
    while item.current_global_rect.height() > 0.12 * full and len(counts) < 40:
        before = item.current_global_rect.height()
        edit.side("system_stats", "bottom", -30)
        _run(display, 700, lambda: falls.append(float(_item(display, "expandedOverlayStatsNetwork").opacity())))
        counts.append(len(_seen(display)))
        rows_fill_the_box()
        if item.current_global_rect.height() == before:
            break
    assert counts == sorted(counts, reverse=True) and set(counts) == {5, 4, 3, 2, 1}
    assert any(0.0 < value < 1.0 for value in falls)                      # the last row faded, it was not cut off
    assert _seen(display) == ["Cpu"]
    edit.side("system_stats", "bottom", round(0.6 * full))
    _run(display, 700)
    draft, drawn = _seen(display), QRect(item.current_global_rect)
    assert draft == list(ROWS[:len(draft)]) and 1 < len(draft) < 5
    rows_fill_the_box()
    assert edit.owner.save()
    saved = settings.get("widgets.spotify_visualizer.fullscreen_overlays")
    display.scene.set_visualizer_expanded_overlay_config(_projection(saved))
    _run(display, 700)
    assert _seen(display) == draft
    committed = _rect(_slot(display, STATS), display.scene.scene_root).toRect()
    assert committed.getRect() == pytest.approx(drawn.getRect(), abs=2)


def test_a_box_as_high_as_the_rows_keeps_them_all(display, card, tmp_path):
    """A width drag stores the height too, as drawn: rounding must not cost a row."""
    settings = _manager(tmp_path)
    _shown_with(display, card, _projection(_seed(settings)), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: _presence(display) >= 1.0)
    card.pulse()
    for step in (1, -1, 3, -3):
        edit.side("system_stats", "bottom", step)
    _run(display, 700)
    assert _seen(display) == list(ROWS)
    edit.owner.cancel()


def test_edit_stops_a_scale_where_the_rows_stop_changing(display, card, tmp_path):
    """The rows stop growing before they reach the other half of the display: the scale stored is the one drawn, so
    one step back shrinks them again."""
    settings = _manager(tmp_path)
    _shown_with(display, card, _projection(_seed(settings)), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: _presence(display) >= 1.0)
    for _ in range(20):
        edit.wheel("system_stats", 2)
    largest = QRect(edit.item("system_stats").current_global_rect)
    edit.wheel("system_stats", -2)
    assert edit.item("system_stats").current_global_rect.width() < largest.width()
    edit.model.restoreSize(edit.row("system_stats"))
    assert edit.item("system_stats").current_size_payload["scale"] == 1.0
    edit.owner.cancel()


@pytest.mark.parametrize("font", (12, 16, 48))
def test_edit_resizes_from_the_frame_on_screen_at_any_font(display, card, tmp_path, font):
    """At a small and at a large font the stored scale of 1 is beyond what the rows are drawn at. A resize starts from
    the drawn frame all the same, a gesture that cannot show changes nothing, and a move stores no scale."""
    settings = _manager(tmp_path)
    value = {**_seed(settings), "font_size": font}
    settings.set("widgets.spotify_visualizer.fullscreen_overlays", value)
    _shown_with(display, card, _projection(value), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: _presence(display) >= 1.0)
    item = edit.item("system_stats")
    start = QRect(item.current_global_rect)
    grows = font < 30
    edit.wheel("system_stats", -1 if grows else 1)                      # beyond the bound it stands at
    if font != 16:
        assert item.current_size_payload["scale"] == 1.0 and item.current_global_rect.size() == start.size()
    before = QRect(item.current_global_rect)
    edit.wheel("system_stats", 1 if grows else -1)                      # one notch back is seen at once
    after = item.current_global_rect
    assert (after.width() > before.width()) if grows else (after.width() < before.width())
    # A corner drag of 60 px along the diagonal shows as such: no dead stretch, no jump.
    before = QRect(after)
    change = 60 if grows else -60
    edit.corner("system_stats", "bottom_left", -change, round(change * before.height() / before.width()))
    taken = item.current_global_rect.width() - before.width()
    assert 1.0 <= taken / change <= 1.5
    assert item.resize_scale == item.current_size_payload["scale"]
    edit.owner.cancel()

    assert edit.start()
    item, start = edit.item("system_stats"), QRect(edit.item("system_stats").current_global_rect)
    assert edit.item("system_stats").authored_reference_size[0] * item.resize_scale == pytest.approx(start.width())
    edit.drag("system_stats", -40, 30)
    assert item.current_size_payload["scale"] == 1.0 and item.current_global_rect.size() == start.size()
    edit.owner.cancel()


def test_a_row_that_leaves_during_edit_changes_what_can_be_drawn_and_never_the_stored_scale(
        qt_app, native_core, card, tmp_path, monkeypatch):
    """On a low display the rows' height bounds their scale, so one row less lets them grow. The scale stored beyond both
    bounds is the user's: neither a move after that nor an undo to the state before it may write what was drawn."""
    import tests.test_visualizer_expansion_fullscreen_edit as edit_tests
    import tests.test_visualizer_expansion_overlays as overlay_tests
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    for module in (edit_tests, overlay_tests):
        monkeypatch.setattr(module, "WIDTH", 1600)
        monkeypatch.setattr(module, "HEIGHT", 480)
    low = HiddenDisplayHost(1600, 480, dpr=1.0)
    try:
        settings = _manager(tmp_path)
        _shown_with(low, card, _projection(_seed(settings, system_stats={"scale": 2.0})), _Media())
        edit = _Fullscreen(low, settings)
        assert edit.start()
        _settle(low, lambda: _presence(low) >= 1.0)
        item = edit.item("system_stats")

        def largest() -> float:
            return low.scene.expanded_overlay_edit_geometry()["slots"]["system_stats"]["scale_range"][1]

        before = largest()
        edit.drag("system_stats", -60, 0)
        card.sources[-1].gpu = "unavailable"
        card.pulse()
        _run(low, 1100)
        assert before + 0.05 < largest() < 2.0
        edit.drag("system_stats", -60, 0)
        assert item.current_size_payload["scale"] == 2.0
        assert edit.owner.undo_last_change() and edit.owner.undo_last_change()
        assert item.current_size_payload["scale"] == 2.0      # back to before the first move, before the row left
        # So it is too when the rows are the first to hear of an undo, not after an overlay whose turn mends them.
        edit.drag("system_stats", -60, 0)
        session = edit.owner._session
        monkeypatch.setattr(session, "notify_all_items_changed", lambda: session.notify_item_changed(item))
        card.sources[-1].gpu = "ok"
        card.pulse()
        _run(low, 1100)
        assert largest() < before + 0.05
        edit.drag("system_stats", 30, 0)
        card.sources[-1].gpu = "unavailable"
        card.pulse()
        _run(low, 1100)
        assert edit.owner.undo_last_change()
        assert item.current_size_payload["scale"] == 2.0
        assert item.resize_scale == pytest.approx(largest(), abs=1e-3)

        card.sources[-1].gpu = "ok"                           # and back: less can be drawn again
        card.pulse()
        _run(low, 1100)
        assert largest() < before + 0.05
        edit.drag("system_stats", 30, 0)
        assert item.current_size_payload["scale"] == 2.0
        # A real resize is stored, and its undo gives the stored scale back.
        edit.wheel("system_stats", -2)
        assert item.current_size_payload["scale"] < before
        assert edit.owner.undo_last_change()
        assert item.current_size_payload["scale"] == 2.0
        edit.owner.cancel()
    finally:
        low.scene.set_visualizer_overlay_stats_model(None)
        low.close()


def test_rows_that_leave_during_an_open_edit_leave_its_gestures_harmless(display, card, tmp_path):
    settings = _manager(tmp_path)
    _shown_with(display, card, _projection(_seed(settings)), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    _settle(display, lambda: _presence(display) >= 1.0)
    payload = dict(edit.item("system_stats").current_size_payload)
    display.scene.set_visualizer_overlay_stats_model(None)
    _settle(display, lambda: _slot(display, STATS).property("shown") is False)
    edit.drag("system_stats", -60, 40)
    edit.wheel("system_stats", 1)
    assert edit.item("system_stats").current_size_payload == payload
    edit.owner.cancel()


def test_edit_has_no_part_for_rows_that_are_not_shown(display, tmp_path):
    settings = _manager(tmp_path)
    _shown_with(display, None, _projection(_seed(settings)), _Media())
    edit = _Fullscreen(display, settings)
    assert edit.start()
    assert "fullscreen_overlay.system_stats" not in {item.model_identity for item in edit.model._items}
    edit.owner.cancel()


# ------------------------------------------------------------------------------------------- who hands it over


def test_the_display_manager_hands_over_the_cards_own_model_only_by_choice():
    """The rows follow the widget and its switch, and the model is the card's: the display's own, else another's."""
    from engine.display_manager import DisplayManager

    handed = []

    def unit(model):
        presentation = None if model is None else SimpleNamespace(model=model)
        scene = SimpleNamespace(set_visualizer_overlay_stats_model=handed.append)
        return SimpleNamespace(is_retired=False, runtime=SimpleNamespace(scene_controller=scene),
                               presenter=SimpleNamespace(
                                   presentation_for_widget_id=lambda name: presentation if name == "system_stats"
                                   else None))

    own, other = QObject(), QObject()

    def publish(section, *units):
        manager = SimpleNamespace(_quick_visualizer_unit=units[0], displays=list(units), _widgets_config_snapshot={},
                                  settings_manager=SimpleNamespace(get=lambda key: section))
        manager._card_model = lambda *args: DisplayManager._card_model(manager, *args)
        DisplayManager._publish_expanded_overlay_stats(manager)
        return handed[-1]

    on = {"enabled": True, "show_over_fullscreen": True}
    assert publish(on, unit(own), unit(other)) is own
    assert publish(on, unit(None), unit(other)) is other
    assert publish(on, unit(None)) is None
    assert publish({**on, "enabled": False}, unit(own)) is None
    assert publish({**on, "show_over_fullscreen": False}, unit(own)) is None


def test_a_setting_that_changes_the_switch_is_applied_live():
    from engine.settings_live_apply import VISUALIZER_HUD, classify_changes

    start = {"enabled": True, "show_over_fullscreen": False}
    plan, why = classify_changes({"widgets.system_stats": (start, {**start, "show_over_fullscreen": True})})
    assert plan is not None, why
    assert plan.groups == {VISUALIZER_HUD}


def test_the_rows_run_no_timer_of_their_own():
    from pathlib import Path

    qml = Path(__file__).resolve().parents[1] / "rendering" / "quick" / "qml"
    for name in ("SystemStatsRows.qml", "SystemStatsCompactRow.qml"):
        assert "Timer {" not in (qml / name).read_text(encoding="utf-8")


def _rows(display) -> list:
    return [item for item in _visual(_slot(display, STATS)) if item.property("rowId") is not None]


def _surface(item) -> tuple:
    return tuple(item.property(name).name(item.property(name).NameFormat.HexArgb)
                 for name in ("backgroundColor", "borderColor", "shadowColor"))


def _card_of(display, name):
    return next(item for item in _visual(_slot(display, name))
                if item.objectName() == "overlayCard" and item.property("rowId") is None)


def test_the_sections_wear_the_card_that_now_playing_wears(display, card):
    """See-through like it, with its border and round corners; the border and the fill's strength are the user's."""

    def drawn(**options) -> list:
        display.scene.set_visualizer_expanded_overlay_config(_config(
            now_playing={"always_show": True, "card": True}, system_stats={"always_show": True, **options}))
        _settle(display, lambda: _presence(display) >= 1.0 and _presence(display, "expandedOverlayNowPlaying") >= 1.0)
        rows = _rows(display)
        assert len(rows) == 5
        return rows

    _shown_with(display, card, _config(now_playing={"always_show": True, "card": True}), _Media())
    rows = drawn()
    pattern = _card_of(display, "expandedOverlayNowPlaying")
    fill = pattern.property("backgroundColor").alphaF()
    assert 0.0 < fill < 1.0
    for row in rows:
        assert _surface(row) == _surface(pattern)
        assert row.property("borderWidth") > 0.0 and row.property("cornerRadius") > 0.0
        assert row.property("shadowEnabled") == pattern.property("shadowEnabled")
    corner = rows[0].property("cornerRadius")

    for row in drawn(border=False):
        assert row.property("borderWidth") == 0.0 and row.property("cornerRadius") == corner
    assert pattern.property("borderWidth") > 0.0

    weaker, stronger = (drawn(card_fill_opacity_adjust=by)[0].property("backgroundColor").alphaF() for by in (-0.5, 0.5))
    assert weaker < fill < stronger
    assert pattern.property("backgroundColor").alphaF() == fill

    # Together on one card: that card is Now Playing's too, and only it casts a shadow.
    rows = drawn(card=True)
    assert _surface(_card_of(display, STATS)) == _surface(pattern)
    assert not any(row.property("shadowEnabled") for row in rows)
    rows = drawn(card=True, border=False)
    assert _card_of(display, STATS).property("borderWidth") == 0.0
    assert all(row.property("borderWidth") == 0.0 for row in rows)


def test_it_stands_in_the_corner_and_the_control_hint_steps_beside_it(display, card):
    """The hint shows for a few seconds; what stands there for good does not hang below its place."""

    def placed(**options) -> dict:
        display.scene.set_visualizer_expanded_overlay_config(_config(
            now_playing={"always_show": True, "card": True, "corner": "top_right"},
            system_stats={"always_show": True, **options}))
        _run(display, 1200)
        return {name: _slot(display, name).mapRectToScene(_slot(display, name).boundingRect())
                for name in ("expandedOverlayNowPlaying", STATS)}

    _shown_with(display, card, _config(), _Media())
    root = _root(display)
    display.scene.set_visualizer_control_hints_available(True)
    root.setProperty("show3DControlHints", True)
    hint = root.findChild(QQuickItem, "visualizerControlHint")
    layer = _layer(display)
    inset = float(layer.property("safeInset"))
    _settle(display, lambda: hint.height() > 0.0)

    here = placed()
    top = layer.mapRectToScene(layer.boundingRect()).top()
    stack = sorted(here.values(), key=lambda rect: rect.top())
    assert stack[0].top() == pytest.approx(top + inset, abs=1.0)
    assert stack[0].bottom() <= stack[1].top()
    place = hint.mapRectToScene(hint.boundingRect())
    assert not any(place.intersects(rect) for rect in stack)

    # Elsewhere, it leaves the corner to the hint, which another overlay keeps below as before.
    here = placed(corner="bottom_right")
    place = hint.mapRectToScene(hint.boundingRect())
    assert place.right() == pytest.approx(layer.mapRectToScene(layer.boundingRect()).right() - hint.property("inset"),
                                          abs=1.0)
    assert here["expandedOverlayNowPlaying"].top() > place.bottom()
