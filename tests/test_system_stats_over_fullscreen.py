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
        self.harness, self.sources = _Harness(), []
        self.service = SystemStatsRuntimeService(
            source_factory=lambda: self.sources.append(_Source()) or self.sources[-1],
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
    _draw(display, media=media, config=config)
    _fast(display)
    _open(display)


def _texts(display) -> dict[str, str]:
    return {item.objectName(): item.property("text") for item in _visual(_slot(display, STATS))
            if item.objectName().startswith("expandedOverlayStats") and item.property("text") is not None}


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
    for prefix, value, detail in (("Cpu", "cpuValue", "cpuDetail"), ("Memory", "ramValue", "ramDetail"),
                                  ("Uptime", "uptimeValue", "uptimeDetail"),
                                  ("Network", "networkValue", "networkDetail"), ("Gpu", "gpuValue", "gpuDetail")):
        assert texts[f"expandedOverlayStats{prefix}Value"] == getattr(model, value)
        assert texts[f"expandedOverlayStats{prefix}Detail"] == getattr(model, detail)
    # The default is to stand: well past a passing overlay's whole stay the rows are still up.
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
    top = rows["expandedOverlayStatsNetwork"].y()
    card.sources[-1].gpu = "unavailable"
    card.pulse()
    _run(display, 1100)
    assert not rows["expandedOverlayStatsGpu"].isVisible() and slot.height() < tall
    assert rows["expandedOverlayStatsNetwork"].isVisible() and rows["expandedOverlayStatsNetwork"].y() == \
        pytest.approx(top, abs=0.6)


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


def test_a_card_that_is_gone_is_told_nothing(display, card):
    _shown_with(display, card)
    _settle(display, lambda: _presence(display) >= 1.0)
    card.model.retire()
    assert card.model.set_overlay_shown(True) is False
    display.scene.set_visualizer_overlay_stats_model(None)
    assert not card.reads()


# --------------------------------------------------------------------------------------------- its events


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


def test_nothing_overlaps_at_any_size(screen, card):
    from core.settings.fullscreen_overlays import FONT_SIZE_MAX, FONT_SIZE_MIN, SCALE_MAX, SCALE_MIN

    base = {"always_show": True, "card": True}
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
        # Every row is whole, inside the card.
        for item in _visual(_slot(screen, STATS)):
            if item.objectName() in ("expandedOverlayStatsCpu", "expandedOverlayStatsMemory",
                                     "expandedOverlayStatsUptime", "expandedOverlayStatsNetwork",
                                     "expandedOverlayStatsGpu"):
                row = _rect(item, root)
                assert item.isVisible() and stats.adjusted(-0.5, -0.5, 0.5, 0.5).contains(row), (font, scale)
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


def test_the_rows_items_are_the_cards_own_row():
    """One row, not a copy of it: the card and the rows over the Visualizer instantiate the same file."""
    from pathlib import Path

    qml = Path(__file__).resolve().parents[1] / "rendering" / "quick" / "qml"
    for name in ("SystemStatsPresentation.qml", "SystemStatsRows.qml"):
        source = (qml / name).read_text(encoding="utf-8")
        assert ": SystemStatsRow {" in source and "Timer {" not in source

