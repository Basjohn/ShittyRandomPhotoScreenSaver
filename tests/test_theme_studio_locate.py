"""Finding a theme's parts on the stage: what a search concludes from pictures, how it is lit, and what the Studio asks.

The searches run on small pictures drawn here; ``test_theme_studio_preview.py`` runs them in the real preview process.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from tests.test_theme_studio_editing import FILL, SURFACE, shell    # noqa: F401  (a fixture)
from tests.test_theme_studio_protocol import a_theme
from ui.studio.appearance import draft as d
from ui.studio.appearance.parts import COLOUR, GRADIENT, PARTS, SHADOW, resolved
from ui.studio.appearance.preview_link import PreviewFinding
from ui.studio.appearance.preview_search import CODE_WORDS, find_parts, map_parts
from ui.studio.appearance.preview_views import HOVER, PRESSED, REST, preview_view
from ui.studio.appearance.spotlight import PartsMap, spotlight

CARD, TITLE = "widgets.colors.card.background", "widgets.colors.header.text"
RIM = "widgets.colors.card.border"
WIDTH = "widgets.roles.card.border.width"
PHOTOGRAPH = np.random.default_rng(5).integers(0, 256, (12, 120, 3))


def values() -> dict:
    found = d.draft_values(a_theme())
    return {**found, CARD: [20, 30, 40, 200], TITLE: [250, 250, 250, 255], RIM: [90, 90, 90, 255]}


def ended(turns):
    """What a search returns, and how many turns it took."""
    count = 0
    while True:
        try:
            next(turns)
        except StopIteration as end:
            return end.value, count
        count += 1


class Drawing:
    """A card on a photograph, with a title, a rim as wide as its role says, a mix of two parts and something that moves.
    Rows 0-11: the photograph; 12-59: the card, of it 20-29 the title, 40-44 half title half card, 50-54 what moves."""

    def __init__(self) -> None:
        self.drawn: list[str] = []

    def __call__(self, page, values):
        yield
        self.drawn.append(page)
        colour = {key: np.array(resolved(values, key).value[:3], float) for key in (CARD, TITLE, RIM)}
        image = np.zeros((60, 120, 4), np.uint8)
        image[:, :, 3] = 255
        image[:12, :, :3] = PHOTOGRAPH
        if page == "empty":
            return image
        image[12:, :, :3] = colour[CARD] * 0.8 + 25             # laid on thinly
        image[20:30, 10:60, :3] = colour[TITLE]
        image[40:45, 10:60, :3] = colour[TITLE] / 2 + colour[CARD] / 2
        image[50:55, 10:60, :3] = 40 + 30 * (len(self.drawn) % 5)
        wide = int(resolved(values, WIDTH).value)
        if wide:
            image[12:12 + wide, :, :3] = image[60 - wide:, :, :3] = colour[RIM]
        return image


def test_the_code_words_stay_apart_and_fit_a_byte():
    assert len(set(CODE_WORDS)) == len(CODE_WORDS) <= 255
    pictures = [tuple(word >> 3 * picture & 7 for picture in range(4)) for word in CODE_WORDS]
    assert all(colour not in (0, 7) for word in pictures for colour in word), "neither black nor white"
    assert min(sum(a != b for a, b in zip(one, other)) for at, one in enumerate(pictures) for other in pictures[:at]) >= 2
    for scope in ("settings", "widgets"):
        coloured = [part for part in PARTS.values() if part.scope == scope and part.kind in (COLOUR, SHADOW, GRADIENT)]
        assert len(coloured) < len(CODE_WORDS)


def test_a_map_names_what_paints_a_pixel_and_nothing_else():
    drawing = Drawing()
    (labels, keys), turns = ended(map_parts(drawing, "card", {**values(), WIDTH: 2}, "widgets"))
    assert turns == len(drawing.drawn), "every picture has its own turn"
    assert labels.dtype == np.uint8 and labels.shape == (60, 120)

    def names(rows: slice, columns: slice = slice(None)) -> set:
        return {keys[label - 1] if label else "" for label in np.unique(labels[rows, columns])}

    assert names(slice(20, 30), slice(10, 60)) == {TITLE}
    assert names(slice(30, 38)) == {CARD}
    assert names(slice(12, 14)) == names(slice(58, 60)) == {RIM}
    assert names(slice(40, 45), slice(10, 60)) == {""}, "two parts in like shares are neither"
    assert (labels[:12] > 0).mean() < 0.06, "a photograph is nobody's"
    assert (labels[50:55, 10:60] > 0).mean() == 0.0, "what has no colour of a theme is nobody's"


@pytest.mark.parametrize("share", [0.05, 0.15, 0.3, 0.5, 0.7, 0.85, 0.95])
def test_an_edge_belongs_to_one_of_its_sides_or_to_nobody(share):
    """Whichever two parts meet: a line between them drawn at some scale is never a third one."""
    parts = [key for key, part in PARTS.items() if part.scope == "settings" and part.kind == COLOUR]
    now, sides = {**values(), **{key: [9, 9, 9, 255] for key in parts}}, np.array(range(len(parts)))

    def draw(_page, values):
        yield
        colours = np.array([values[key] for key in parts], float)
        return (colours[:, None] * (1 - share) + colours[None, :] * share).round().astype(np.uint8)

    (labels, keys), _turns = ended(map_parts(draw, "page", now, "settings"))
    number = np.array([keys.index(key) + 1 for key in parts])
    third = (labels != 0) & (labels != number[:, None]) & (labels != number[None, :])
    assert third.mean() < 0.01 and (labels[sides, sides] == number).all()
    if share <= 0.15:
        assert (labels == number[:, None]).mean() > 0.95


def test_a_part_that_paints_nothing_is_not_in_the_map():
    now = {**values(), TITLE: [250, 250, 250, 0], FILL: [1, 2, 3, 0]}
    (_labels, keys), _turns = ended(map_parts(Drawing(), "card", now, "widgets"))
    assert TITLE not in keys and FILL not in keys and CARD in keys


@pytest.mark.parametrize("glass, meant", [((9, 9, 9, 120), "settings.colors.window.dialog_glass"), ((9, 9, 9, 0), d.BACKDROP)])
def test_a_bare_window_is_its_glass_or_where_that_is_clear_its_material(glass, meant):
    def draw(_page, values):
        yield
        assert values[d.BACKDROP]["mode"] == "off", "a dense material leaves the surfaces over it nothing to paint"
        return np.full((4, 4, 4), values["settings.colors.window.dialog_glass"], np.uint8)

    now = {**values(), "settings.colors.window.dialog_glass": list(glass), d.BACKDROP: {"mode": "acrylic", "tint": [5, 5, 5, 80]}}
    (labels, keys), _turns = ended(map_parts(draw, "page", now, "settings"))
    assert {keys[label - 1] for label in np.unique(labels)} == {meant}


def test_a_part_is_found_by_what_changes_with_it_and_not_by_what_moves():
    now = {**values(), WIDTH: 2}
    (page, mask), _turns = ended(find_parts(Drawing(), ["card"], now, [TITLE], on_stage="card"))
    assert page == "card" and mask[20:30, 10:60].all() and mask[40:45, 10:60].all()
    assert not mask[:12].any() and not mask[30:40].any() and not mask[50:55].any()


def test_a_width_is_found_too_though_it_has_no_colour():
    (page, mask), _turns = ended(find_parts(Drawing(), ["card"], {**values(), WIDTH: 1}, [WIDTH], on_stage="card"))
    assert page == "card" and mask[14:16, :].any() and not mask[:12].any()


def test_a_part_the_stage_does_not_show_is_looked_for_on_the_other_pages():
    drawing = Drawing()
    (page, mask), _turns = ended(find_parts(drawing, ["empty", "card"], values(), [TITLE], on_stage="empty"))
    assert page == "card" and mask.any()
    at = drawing.drawn.index("card")
    assert set(drawing.drawn[:at]) == {"empty"}
    (page, mask), _turns = ended(find_parts(Drawing(), ["empty"], values(), [TITLE], on_stage="empty"))
    assert page is None and mask is None


def test_several_parts_are_one_answer():
    (_page, mask), _turns = ended(find_parts(Drawing(), ["card"], {**values(), WIDTH: 2}, [TITLE, RIM], on_stage="card"))
    assert mask[20:30, 10:60].all() and mask[12:14].all() and not mask[31:39].any()


# the light ----------------------------------------------------------------------------------------------------------------------

def test_the_smallest_part_near_the_pointer_is_the_one_meant():
    labels = np.ones((40, 40), np.uint8)
    labels[10:12] = 2
    labels[30:, 30:] = 0
    found = PartsMap(labels, ("surface", "line"))
    assert found.at(5, 10, 0) == found.at(5, 8, 3) == found.at(5, 14, 3) == "line"
    assert found.at(5, 20, 3) == "surface" and found.at(38, 38, 2) == ""
    assert found.at(-1, 5, 3) == found.at(5, 40, 3) == ""
    assert found.mask("line").sum() == 80


@pytest.mark.parametrize("dpr", [1.0, 1.5])
def test_the_light_leaves_the_part_clear_and_the_rest_dark(dpr):
    mask = np.zeros((round(300 * dpr), round(400 * dpr)), bool)
    mask[round(100 * dpr):round(200 * dpr), round(100 * dpr):round(300 * dpr)] = True
    image = spotlight(mask, dpr, "#ff0000")
    assert (image.width(), image.height()) == (200, 150), "one pixel for two logical ones, whatever the display"
    assert image.pixelColor(100, 75).alpha() == 0
    corner = image.pixelColor(3, 3)
    assert corner.alpha() > 120 and corner.red() == corner.green() == corner.blue() == 0
    row = [image.pixelColor(x, 75) for x in range(30, 70)]
    assert max(colour.red() for colour in row) > 150, "a line in the accent colour goes round it"


def darkness(mask: np.ndarray) -> np.ndarray:
    """How much of the frame below each pixel of the light's picture is covered."""
    image = spotlight(mask, 1.0, "#ff0000")
    return np.array([[image.pixelColor(x, y).alpha() for x in range(image.width())] for y in range(image.height())])


def test_a_thin_border_is_lit_without_lines_that_would_hide_it():
    ring = np.zeros((200, 200), bool)
    ring[40:160, 40:160] = True
    ring[43:157, 43:157] = False
    image = spotlight(ring, 1.0, "#ff0000")
    row = [image.pixelColor(x, 50) for x in range(100)]
    assert max(colour.red() for colour in row) < 90
    assert row[20].alpha() < 60 < 120 < row[50].alpha(), "the border is lit, what it surrounds is not"


def test_letters_are_one_light_and_two_buttons_are_two():
    line = np.zeros((60, 200), bool)
    line[20:32, 20:180] = np.arange(160) % 8 < 3
    assert (darkness(line)[13, 12:88] == 0).all()
    buttons = np.zeros((60, 200), bool)
    buttons[20:40, 20:90] = buttons[20:40, 102:180] = True
    assert (darkness(buttons)[15, 45:51] > 0).any()


# what the Studio asks -------------------------------------------------------------------------------------------------------------

def a_map(shell, *parts: str) -> PreviewFinding:
    """Each part has a band of the stage, from the top."""
    width, height, _dpr = shell.controller.stage
    labels = np.zeros((height, width), np.uint8)
    for at in range(len(parts)):
        labels[at * 100:at * 100 + 80] = at + 1
    page = shell.bridge
    return PreviewFinding(page.workspace_id, page.page_id, page.state_id, labels, tuple(parts))


@pytest.fixture
def staged(shell):                                              # noqa: F811
    """The shell with a picture on its stage."""
    shell.link = shell.controller.link
    shell.link.draw()
    shell.settle()
    return shell


def test_pointing_at_the_stage_names_the_part_and_a_click_edits_it(staged):
    from PySide6.QtTest import QTest

    button, = staged.items("pickButton")
    staged.click(button)
    assert staged.link.searches == [()] and staged.bridge._searching
    staged.link.found.emit(a_map(staged, SURFACE, "settings.colors.panel.border"))
    assert not staged.bridge._searching
    pointer, = staged.items("stagePointer")
    height = staged.controller.stage[1]
    QTest.mouseMove(staged.surface.window, staged.at(pointer, 0.5, 40 / height))
    staged.rest(0.4)
    assert staged.bridge._spot["title"] == PARTS[SURFACE].full_title and staged.items("stageLight")
    QTest.mouseMove(staged.surface.window, staged.at(pointer, 0.5, 90 / height))
    staged.rest(0.4)
    assert not staged.bridge._spot["source"] and not staged.items("stageLight"), "nobody's pixel lights nothing"
    staged.click(pointer, 0.5, 140 / height)
    assert staged.bridge.parts.selected == "settings.colors.panel.border"
    assert not staged.controller.locator.picking and not staged.bridge._spot["source"]


def test_a_map_is_asked_once_a_page_until_the_themes_shape_changes(staged):
    locator, link, session = staged.controller.locator, staged.link, staged.session
    locator.set_picking(True)
    link.found.emit(a_map(staged, SURFACE))
    colour = [1, 2, 3, 255]
    session.set((SURFACE,), colour, "a colour")
    staged.settle()
    locator.hover(5, 5)
    assert link.searches == [()] and staged.bridge._spot["title"], "a colour decides nothing about who paints what"
    session.set((SURFACE,), [1, 2, 3, 0], "nothing left of it")
    staged.settle()
    assert link.searches == [(), ()]
    link.found.emit(a_map(staged, "settings.colors.panel.border"))
    staged.bridge.undo()
    staged.settle()
    assert link.searches == [(), ()], "the map of the shape before is still true"


def test_escape_ends_picking_before_it_closes_the_window(staged):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    staged.controller.locator.set_picking(True)
    QTest.keyClick(staged.surface.window, Qt.Key.Key_Escape)
    staged.settle()
    assert not staged.controller.locator.picking and staged.controller.state == "presented"
    assert staged.link.stopped == 1


def test_a_chosen_part_is_shown_on_the_page_that_has_it(staged):
    staged.bridge.selectPart(SURFACE)
    staged.link.draw()
    staged.rest()
    button, = staged.items("showPart")
    staged.click(button)
    assert staged.link.searches[-1] == (SURFACE,)
    before = staged.bridge.page_id
    elsewhere = next(page.page_id for page in preview_view(staged.bridge.workspace_id).pages if page.page_id != before)
    found = a_map(staged, SURFACE)
    staged.link.found.emit(replace(found, page=elsewhere))
    assert staged.bridge.page_id == elsewhere and not staged.bridge._spot["source"], "not before its page is there"
    staged.link.draw()
    staged.settle()
    assert staged.bridge._spot["source"] and staged.bridge._spot["passing"]
    staged.link.found.emit(replace(found, page=before))
    assert staged.bridge.page_id == elsewhere, "an answer nobody waits for changes nothing"


def test_the_stage_shows_the_controls_in_the_state_the_chosen_part_is_of(staged):
    asked = staged.link.asked
    staged.bridge.selectPart("settings.colors.control.button.hover_surface")
    assert asked[-1]["state"] == HOVER
    staged.bridge.selectPart("settings.colors.control.button.pressed_surface")
    assert asked[-1]["state"] == PRESSED
    staged.bridge.selectPart(SURFACE)
    assert asked[-1]["state"] == REST
    staged.bridge.selectPart(CARD)
    assert (asked[-1]["view"], asked[-1]["state"]) == ("cards", REST) and not staged.bridge._state_choices()


def test_a_part_picked_in_a_state_leaves_the_stage_in_it(staged):
    staged.bridge.setState(HOVER)
    staged.link.draw()
    staged.settle()
    staged.controller.locator.set_picking(True)
    staged.link.found.emit(a_map(staged, SURFACE))
    asked = len(staged.link.asked)
    staged.bridge.pickStage(5, 5)
    assert staged.bridge.parts.selected == SURFACE and staged.bridge.state_id == HOVER and len(staged.link.asked) == asked


def test_what_is_found_in_another_state_is_shown_in_it(staged):
    hover = "settings.colors.control.button.hover_surface"
    staged.bridge.selectPart(hover)
    staged.bridge.setState(REST)
    staged.link.draw()
    staged.settle()
    staged.bridge.showPlaces()
    staged.link.found.emit(replace(a_map(staged, hover), state=HOVER))
    assert staged.bridge.state_id == HOVER and not staged.bridge._spot["source"]
    staged.link.draw()
    staged.settle()
    assert staged.bridge._spot["source"]


def test_a_part_no_page_shows_is_said_and_so_is_a_search_that_failed(staged):
    staged.bridge.selectPart(SURFACE)
    staged.bridge.showPlaces()
    staged.link.found.emit(PreviewFinding("", "", REST, None, (SURFACE,)))
    assert PARTS[SURFACE].full_title in staged.bridge._message and not staged.bridge._searching
    staged.controller.locator.set_picking(True)
    staged.link.found.emit(PreviewFinding("", "", REST, None, ()))
    assert not staged.controller.locator.picking and "search" in staged.bridge._message


def test_a_colour_shows_every_place_an_edit_changes_on_the_half_that_is_drawn(staged):
    staged.bridge.setPanel("colours")
    colours = staged.bridge.colours
    colours.refresh()
    uses = next(uses for uses in colours._sets().values()
                if {use.part.scope for use in uses} == {"settings", "widgets"})
    colours.select(uses[0].use_id)
    staged.bridge.showPlaces()
    asked = staged.link.searches[-1]
    assert set(asked) == {use.part.key for use in uses if use.part.scope == "settings"}


# what is edited is outlined -------------------------------------------------------------------------------------------------------

BORDER = "settings.colors.panel.border"
WINDOW_WIDTH = "settings.roles.window.opacity"


def outlines(staged) -> list:
    """The boxes the stage draws now, in the frame's logical pixels."""
    staged.rest(0.4)
    return [(round(item.width()), round(item.height())) for item in staged.items("stageOutline")
            if item.parentItem().parentItem().opacity() > 0.3]


def test_a_chosen_part_is_outlined_and_a_colour_does_not_ask_again(staged):
    bridge, link = staged.bridge, staged.link
    bridge.selectPart(SURFACE)
    assert link.searches == [()] and not bridge._searching and outlines(staged) == []
    link.found.emit(a_map(staged, SURFACE, BORDER))
    dpr = staged.controller.stage[2]
    (x, y, width, height), = bridge._outline
    assert (x, y) == (0, 0) and height == pytest.approx(80 / dpr, abs=2) and len(outlines(staged)) == 1
    bridge.selectPart(BORDER)
    (_x, y, _width, _height), = bridge._outline
    assert y == pytest.approx(100 / dpr, abs=2) and link.searches == [()], "one map answers for every part of the page"
    staged.session.set((BORDER,), [9, 200, 9, 255], "a colour")
    link.draw()
    assert len(outlines(staged)) == 1 and link.searches == [()]
    bridge.setPicking(True)
    assert outlines(staged) == [], "what is under the pointer is lit instead"
    bridge.setPicking(False)
    assert len(outlines(staged)) == 1
    bridge.pickRow(BORDER)
    bridge.setPanel("colours")
    assert bridge._outline == (), "no colour is chosen yet"


def test_a_part_another_page_shows_is_offered_there(staged):
    bridge, link = staged.bridge, staged.link
    before = bridge.page_id
    bridge.selectPart(SURFACE)
    link.found.emit(a_map(staged, BORDER))
    assert link.searches == [(), (SURFACE,)], "not on this page: the others are looked at"
    elsewhere = next(page for page in preview_view(bridge.workspace_id).pages if page.page_id != before)
    link.found.emit(replace(a_map(staged, SURFACE), page=elsewhere.page_id))
    assert bridge.page_id == before and bridge._outline == ()
    staged.rest(0.4)
    offer, = staged.items("offerButton")
    assert elsewhere.title in offer.property("text") and PARTS[SURFACE].full_title in bridge.property("offerText")
    staged.click(offer)
    assert bridge.page_id == elsewhere.page_id
    link.draw()
    assert len(outlines(staged)) == 1 and staged.items("stageOffer") == []
    assert link.searches == [(), (SURFACE,)], "where it is there was in the answer"


def test_a_part_nothing_shows_is_said_without_an_offer_and_can_be_put_away(staged):
    bridge, link = staged.bridge, staged.link
    bridge.selectPart(SURFACE)
    link.found.emit(a_map(staged, BORDER))
    link.found.emit(PreviewFinding("", "", REST, None, (SURFACE,)))
    staged.rest(0.4)
    assert PARTS[SURFACE].full_title in bridge.property("offerText") and staged.items("offerButton") == []
    close, = staged.items("offerClose")
    staged.click(close)
    staged.rest(0.4)
    assert staged.items("stageOffer") == [] and len(link.searches) == 2


def test_a_failed_look_is_not_repeated_until_something_changes_and_says_nothing(staged):
    bridge, link = staged.bridge, staged.link
    bridge.selectPart(SURFACE)
    link.found.emit(PreviewFinding("", "", REST, None, ()))
    staged.session.set((SURFACE,), [9, 9, 9, 255], "a colour")
    assert link.searches == [()] and bridge._message == "" and bridge.property("offerText") == ""
    staged.session.set((SURFACE,), [9, 9, 9, 0], "clear")
    assert len(link.searches) == 2


def test_the_outline_stays_while_a_drag_changes_the_shape_and_is_looked_for_again_after(staged):
    bridge, link, session = staged.bridge, staged.link, staged.session
    bridge.selectPart(WINDOW_WIDTH)
    assert link.searches == [(WINDOW_WIDTH,)], "a part without a colour is in no map"
    link.found.emit(a_map(staged, WINDOW_WIDTH))
    before = bridge._outline
    session.begin_gesture("a drag")
    for value in (0.1, 0.2, 0.3):
        session.preview_many({(WINDOW_WIDTH,): value})
    assert bridge._outline == before and len(link.searches) == 1
    session.end_gesture()
    assert len(link.searches) == 2 and bridge._outline == before, "until the answer is there"


def test_boxes_join_a_line_of_words_and_keep_two_buttons_apart():
    from ui.studio.appearance.outline import part_boxes

    mask = np.zeros((400, 600), bool)
    mask[20:320, 20:24] = mask[20:320, 400:404] = mask[20:24, 20:404] = mask[316:320, 20:404] = True          # a rim
    mask[100:140, 60:160] = True                                                                          # in it: left out
    mask[340:370, 40:140] = mask[340:370, 150:250] = True                                                 # two buttons
    mask[340:380, 408:448] = True                                                       # a card right beside the next one
    mask[340:380, 452:492] = True
    for word in range(6):
        mask[384:396, 300 + word * 30:326 + word * 30:3] = True                                           # words
    boxes = part_boxes([mask], 1.0)
    assert sorted(boxes) == [(20, 20, 384, 300), (40, 340, 100, 30), (150, 340, 100, 30), (300, 384, 175, 12),
                             (408, 340, 40, 40), (452, 340, 40, 40)]
    assert part_boxes([mask.repeat(2, axis=0).repeat(2, axis=1)], 2.0) == boxes, "the same on a display of twice the density"
    assert part_boxes([np.zeros((40, 40), bool)], 1.5) == () == part_boxes([], 1.5)


def test_parts_that_touch_have_a_line_each():
    """A menu over a card, both with a white border, had one frame around the two."""
    from ui.studio.appearance.outline import part_boxes
    from ui.studio.appearance.spotlight import PartsMap

    labels = np.zeros((300, 400), np.uint8)
    labels[150:270, 150:154] = labels[150:270, 366:370] = labels[150:154, 150:370] = labels[266:270, 150:370] = 2     # a card
    labels[20:200, 20:200] = 0
    labels[20:200, 20:24] = labels[20:200, 196:200] = labels[20:24, 20:200] = labels[196:200, 20:200] = 1      # over it
    found = PartsMap(labels, ("menu", "card", "nowhere"))
    assert set(part_boxes(found.masks(["card", "menu", "nowhere", "unknown"]), 1.0)) == {
        (20, 20, 180, 180), (150, 150, 220, 120)}


def test_stray_pixels_are_nobodys_box():
    from ui.studio.appearance.outline import part_boxes

    stray = np.random.default_rng(3).random((400, 600)) < 0.0005
    stray[100:140, 100:300] = True
    (x, y, width, height), = part_boxes([stray], 1.0)
    assert x <= 100 and y <= 100 and 200 <= width < 212 and 40 <= height < 50


def test_a_preview_that_stops_ends_picking(staged):
    staged.controller.locator.set_picking(True)
    staged.link.lost.emit("it ended")
    assert not staged.controller.locator.picking and not staged.bridge._searching
