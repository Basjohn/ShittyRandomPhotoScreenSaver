"""Editing a theme in the Theme Studio: where a part's value comes from, one gesture as one step, whole colour sets.

Test-owned documents only. The last tests drive the real shell with real mouse events in the native core's hidden host;
no window is shown and no preview process starts.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass, replace
import random
import time

import pytest

from tests.test_theme_studio_protocol import a_theme
from ui.appearance_roles import SETTINGS_ROLES, WIDGET_ROLES, resolve_roles
from ui.settings_theme_spec import GradientStop, GradientStyle, Rgba
from ui.studio.appearance import draft as d
from ui.studio.appearance.colour_sets import colour_sets
from ui.studio.appearance.locator import Locator
from ui.studio.appearance.parts import CARD, DEFAULT, ELSEWHERE, INHERITED, OWN, PARTS, WITHOUT_EFFECT, affected, resolved
from ui.studio.session import StudioEditSession

FILL = "widgets.colors.header.fill"
MEDIA_FILL = "widgets.colors.media.header.fill"
GMAIL_FILL = "widgets.colors.gmail.header.fill"
REDDIT_FILL = "widgets.colors.reddit.header.fill"
WIDTH = "widgets.roles.card.border.width"
MEDIA_WIDTH = "widgets.roles.media.card.border.width"
SURFACE = "settings.colors.control.button.surface"
PILL = "settings.shadows.button.pill"
GROOVE = "settings.gradients.slider.groove.surface"


class NoFiles:
    """The profile's themes for a Studio that saves nothing."""

    def origin(self, _theme_id) -> str:
        return ""

    def is_own(self, _theme_id) -> bool:
        return False

    def keep_unsaved(self, _theme) -> None:
        pass


class Desk:
    """What the bridge needs of its controller."""

    theme_id = theme_name = ""
    can_save = False
    files = NoFiles()
    surface = link = stage = None

    def __init__(self, theme, styles=None) -> None:
        self.session = StudioEditSession(d.DraftFields(), d.DraftStore(theme))
        self.styles = styles or {}
        self.frames = 0
        self.locator = Locator(self)

    def show_view(self) -> None:
        pass

    def request_preview_frame(self) -> None:
        self.frames += 1


def open_desk(styles=None):
    from ui.studio.appearance.bridge import AppearanceBridge

    desk = Desk(a_theme(), styles)
    bridge = desk.bridge = AppearanceBridge(desk)
    desk.session.subscribe(bridge.on_session_changed)
    bridge.session = desk.session
    return bridge


@pytest.fixture
def studio(qt_app):
    return open_desk()


def rows(bridge, kind: str) -> dict[str, dict]:
    """The shown list's rows of one kind, by title, each with what it shows now."""
    model = bridge._part_rows if bridge._panel == "parts" else bridge._colour_rows
    return {row["title"]: {**row, **model.data(model.index(at), next(
        role for role, name in model.roleNames().items() if bytes(name) == b"now"))}
        for at, row in enumerate(model.rows) if row["kind"] == kind}


# the parts --------------------------------------------------------------------------------------------------------------------

def test_every_part_of_a_theme_is_listed_once_under_a_name_of_its_own():
    assert set(PARTS) == d.KEYS - {d.ID, d.NAME} - WITHOUT_EFFECT
    assert WITHOUT_EFFECT < d.KEYS and set(ELSEWHERE) < set(PARTS)
    named = [(part.bucket.bucket_id, part.group, part.title) for part in PARTS.values()]
    assert len(set(named)) == len(named)
    assert all(part.title.strip() and "_" not in part.title and "." not in part.title for part in PARTS.values())


def test_the_editor_finds_a_value_where_the_product_finds_it():
    """Any theme: what the Studio says a part inherits is what the two resolvers of the product give that role."""
    from ui.appearance_projection import project_widget_scope
    from ui.widget_visual_roles import WIDGET_THEME_OPTIONAL_COLOR_ROLES, resolve_widget_visual_color

    chance, base = random.Random(7), a_theme()
    unlike_any = Rgba(1, 2, 3, 4)
    for _ in range(12):
        optional = {role: Rgba(*(chance.randrange(5, 256) for _ in range(4)))
                    for role in chance.sample(sorted(WIDGET_THEME_OPTIONAL_COLOR_ROLES), 25)}
        cards = {name: role.default for name, role in WIDGET_ROLES.items() if chance.random() < 0.3}
        theme = replace(base, widgets=replace(base.widgets, colors={**base.widgets.colors, **optional}, roles=cards))
        values, spec = d.draft_values(theme), project_widget_scope(theme.widgets, theme_id=theme.theme_id, name=theme.name)
        for role in WIDGET_THEME_OPTIONAL_COLOR_ROLES:
            found, drawn = resolved(values, f"widgets.colors.{role}"), resolve_widget_visual_color(spec, role, fallback=unlike_any)
            if drawn.source_kind == "theme":
                assert (found.value, found.source) == (drawn.color.as_list(), f"widgets.colors.{drawn.source_role}")
            else:
                assert found.origin == CARD
        for scope, table in (("settings.roles", SETTINGS_ROLES), ("widgets.roles", WIDGET_ROLES)):
            flat = resolve_roles(table, getattr(theme, scope.split(".")[0]).roles)
            for role, value in flat.items():
                assert resolved(values, f"{scope}.{role}").value == (list(value) if isinstance(value, tuple) else value)


def test_a_draft_that_turns_light_shows_the_density_the_product_then_draws(studio):
    from ui.appearance_projection import project_widget_scope

    density, text, card = "widgets.roles.card.opacity", "widgets.colors.card.text", "widgets.colors.card.background"
    session = studio.session

    def drawn():
        theme = d.draft_theme(session.values)
        return project_widget_scope(theme.widgets, theme_id=theme.theme_id, name=theme.name).values["card.opacity"]

    dark = resolved(session.values, density)
    assert dark.origin == DEFAULT and dark.value == drawn()
    session.set((text,), [20, 20, 25, 255], "Text")
    session.set((card,), [250, 250, 240, 230], "Card")
    assert resolved(session.values, density).value == drawn() > dark.value
    assert all(density in affected(frozenset({key})) for key in (text, card, "widgets.roles.text.tone"))
    session.set(("widgets.roles.text.tone",), "dark", "Tone")
    assert resolved(session.values, density).value == drawn() == dark.value


def test_an_explicit_zero_is_the_themes_word_and_an_absent_value_is_inherited(studio):
    values = studio.session.values
    assert resolved(values, WIDTH).origin == DEFAULT
    studio.selectPart(WIDTH)
    studio.commitText(f"{WIDTH}#number", 0, "0")
    studio.selectPart(MEDIA_WIDTH)
    assert studio.session.values[WIDTH] == 0.0 and studio.session.values[MEDIA_WIDTH] is None
    assert studio._origin["own"] is False and studio._origin["above"]["key"] == WIDTH
    assert studio._origin["above"]["text"] == "0 px"
    studio.inheritPart(WIDTH)
    assert studio._origin["above"]["key"] == "" and studio._origin["above"]["text"] != "0 px"


def test_a_parents_edit_reaches_those_that_follow_and_no_child_that_says_its_own(studio):
    session = studio.session
    session.set((MEDIA_FILL,), [10, 20, 30, 255], "Media")
    session.set((GMAIL_FILL,), [40, 50, 60, 0], "Gmail")
    session.set((FILL,), [200, 100, 50, 128], "Parent")
    assert resolved(session.values, REDDIT_FILL) == resolved(session.values, "widgets.colors.feeds_custom_1.header.fill")
    assert resolved(session.values, REDDIT_FILL).value == [200, 100, 50, 128]
    assert [resolved(session.values, key).value for key in (MEDIA_FILL, GMAIL_FILL)] == [[10, 20, 30, 255], [40, 50, 60, 0]]
    studio.inheritPart(MEDIA_FILL)
    assert resolved(session.values, MEDIA_FILL).origin == INHERITED
    assert resolved(session.values, MEDIA_FILL).value == [200, 100, 50, 128]
    studio.undo()
    assert resolved(session.values, MEDIA_FILL).origin == OWN and session.values[MEDIA_FILL] == [10, 20, 30, 255]


def test_the_first_touch_of_an_inherited_part_says_only_what_was_touched(studio):
    studio.selectPart(MEDIA_WIDTH.replace("border.width", "corners"))
    key = studio.parts.selected
    before = resolved(studio.session.values, key).value
    studio.commitText(f"{key}#2", 0, "3")
    assert studio.session.values[key] == [before[0], before[1], 3.0, before[3]]
    studio.revertPart(key)
    assert studio.session.values[key] is None
    studio.undo()
    assert studio.session.values[key][2] == 3.0


# gestures ----------------------------------------------------------------------------------------------------------------------

def test_a_drag_is_one_step_and_only_its_newest_value_of_a_frame_is_worked_out(studio):
    studio.selectPart(SURFACE)
    before = list(studio.session.values[SURFACE])
    studio.beginEdit(f"{SURFACE}#alpha", "")
    for value in range(10, 90):
        studio.previewValue(f"{SURFACE}#alpha", 0, value)
    studio.apply_pending_previews()
    assert studio.previews_applied == 1 and studio.session.values[SURFACE][3] == 89
    assert studio.session.committed_values[SURFACE] == before
    studio.previewValue(f"{SURFACE}#alpha", 0, 33)
    studio.endEdit()
    assert studio.session.committed_values[SURFACE] == [*before[:3], 33]
    studio.undo()
    assert studio.session.committed_values[SURFACE] == before and not studio.session.undo_label


def test_a_new_edit_after_undo_ends_the_redo_and_a_refused_one_changes_nothing(studio):
    studio.selectPart(SURFACE)
    studio.commitColour(f"{SURFACE}#rgb", "#102030")
    studio.undo()
    assert studio.session.redo_label
    held = dict(studio.session.committed_values)
    studio.commitColour(f"{SURFACE}#rgb", "not a colour")
    studio.commitText(f"{SURFACE}#alpha", 0, "a lot")
    assert studio.session.committed_values == held and "Not applied" in studio._message and studio.session.redo_label
    studio.commitColour(f"{SURFACE}#rgb", "#405060")
    assert not studio.session.redo_label and studio.session.values[SURFACE][:3] == [0x40, 0x50, 0x60]


def test_a_typed_number_out_of_bounds_is_limited_and_said(studio):
    studio.selectPart(WIDTH)
    studio.commitText(f"{WIDTH}#number", 0, "4000 px")
    assert studio.session.values[WIDTH] == WIDGET_ROLES["card.border.width"].high
    assert "goes from" in studio._message


def test_a_gradient_keeps_each_stops_own_opacity(studio):
    stops = [[0.0, [10, 10, 10, 40]], [1.0, [90, 90, 90, 200]]]
    studio.session.set((GROOVE,), stops, "Stops")
    studio.selectPart(GROOVE)
    studio.commitGradient(f"{GROOVE}#stops", '[{"pos": 0.0, "hex": "#ff0000", "from": 0},'
                                             ' {"pos": 0.5, "hex": "#00ff00", "from": -1}, {"pos": 1.0, "hex": "#5a5a5a", "from": 1}]')
    assert studio.session.values[GROOVE] == [[0.0, [255, 0, 0, 40]], [0.5, [0, 255, 0, 200]], [1.0, [90, 90, 90, 200]]]


def test_looking_around_changes_nothing_and_a_drag_tells_only_the_rows_it_changes(studio):
    changes: list[str] = []
    studio.session.subscribe(changes.append)
    for bucket in rows(studio, "bucket").values():
        studio.pickRow(bucket["rowId"])
    for filter_id in ("own", "changed", "all"):
        studio.setFilter(filter_id)
    studio.setSearch("hover border")
    studio.setSearch("")
    studio.setPanel("colours")
    studio.setPanel("parts")
    assert not changes and not studio.session.dirty
    studio.selectPart(FILL)
    for bucket in rows(studio, "bucket").values():
        if not bucket["open"]:
            studio.pickRow(bucket["rowId"])
    told: list[int] = []
    studio._part_rows.dataChanged.connect(lambda first, _last, _roles: told.append(first.row()))
    studio.beginEdit(f"{FILL}#rgb", "")
    studio.previewColour(f"{FILL}#rgb", "#0a0b0c")
    studio.apply_pending_previews()
    said = {studio._part_rows.rows[row]["rowId"] for row in told}
    assert {FILL, MEDIA_FILL, REDDIT_FILL} <= said and all(key.endswith("header.fill") for key in said)
    studio.cancelEdit()
    assert not studio.session.dirty


# the list -----------------------------------------------------------------------------------------------------------------------

def test_a_search_finds_parts_of_both_halves_and_choosing_one_goes_to_its_view(studio):
    studio.setSearch("seek glow")
    assert list(rows(studio, "part")) == ["Glow"]
    studio.pickRow(next(iter(rows(studio, "part").values()))["rowId"])
    assert studio._workspace == "cards" and rows(studio, "part")["Glow"]["selected"]
    studio.setSearch("")
    assert rows(studio, "part")["Glow"]["selected"], "the chosen part stays in the list when the search is over"
    studio.setSearch("no such thing anywhere")
    assert not studio._part_rows.rows


def test_the_changed_filter_lists_what_was_changed(studio):
    studio.selectPart(SURFACE)
    studio.commitColour(f"{SURFACE}#rgb", "#102030")
    studio.setFilter("changed")
    assert [row["rowId"] for row in rows(studio, "part").values()] == [SURFACE]
    assert rows(studio, "part")["Surface"]["changed"]
    studio.undo()
    assert not studio._part_rows.rows


# whole colour sets ---------------------------------------------------------------------------------------------------------------

RED = (201, 11, 21)
INPUT = "settings.colors.control.input.surface"


@pytest.fixture
def red(studio):
    """One colour in five places: two colour roles of different opacity, a shadow, one stop of a gradient, a card."""
    session = studio.session
    session.set_many({
        (SURFACE,): [*RED, 255], (INPUT,): [*RED, 40], (PILL, "color"): [*RED, 95],
        (GROOVE,): [[0.0, [*RED, 120]], [1.0, [9, 8, 7, 255]]], ("widgets.colors.card.border",): [*RED, 200],
    }, "Red")
    studio.setPanel("colours")
    studio.pickRow(rows(studio, "set")["#C90B15"]["rowId"])
    return studio


def _reds(values) -> list[tuple]:
    return [values[SURFACE], values[INPUT], values[PILL]["color"], values[GROOVE][0][1], values["widgets.colors.card.border"]]


def test_a_colour_changes_everywhere_at_once_and_each_place_keeps_its_opacity(red):
    assert rows(red, "set")["#C90B15"]["text"] == "5 Uses" and len(rows(red, "use")) == 5
    red.beginEdit("set#rgb", "")
    red.previewColour("set#rgb", "#0a141e")
    red.apply_pending_previews()
    assert _reds(red.session.values) == [[10, 20, 30, a] for a in (255, 40, 95, 120, 200)]
    red.previewColour("set#rgb", "#0b151f")
    red.endEdit()
    assert _reds(red.session.committed_values) == [[11, 21, 31, a] for a in (255, 40, 95, 120, 200)]
    assert red.session.values[GROOVE][1] == [1.0, [9, 8, 7, 255]], "the other stop is another colour"
    assert "#C90B15" not in rows(red, "set") and rows(red, "set")["#0B151F"]["selected"], "the selection goes with it"
    red.undo()
    assert _reds(red.session.committed_values) == [[*RED, a] for a in (255, 40, 95, 120, 200)]


def test_a_place_left_out_keeps_the_colour_it_has(red):
    red.pickRow(f"use/{INPUT}")
    assert "4 of 5" in red._editor["places"]
    red.commitColour("set#rgb", "#0a141e")
    assert red.session.values[INPUT] == [*RED, 40] and red.session.values[SURFACE] == [10, 20, 30, 255]
    sets = rows(red, "set")
    assert sets["#C90B15"]["text"] == "1 Use" and sets["#0A141E"]["text"] == "4 Uses" and sets["#0A141E"]["selected"]
    for use in tuple(rows(red, "use").values()):
        red.pickRow(use["rowId"])
    held = dict(red.session.committed_values)
    red.commitColour("set#rgb", "#ffffff")
    assert red.session.committed_values == held and "at least one place" in red._message


def test_one_half_of_the_theme_can_be_changed_alone(red):
    red.setFilter("widgets")
    assert rows(red, "set")["#C90B15"]["text"] == "1 Use"
    red.pickRow(rows(red, "set")["#C90B15"]["rowId"])
    if not rows(red, "set")["#C90B15"]["open"]:
        red.pickRow(rows(red, "set")["#C90B15"]["rowId"])
    red.commitColour("set#rgb", "#0a141e")
    assert red.session.values["widgets.colors.card.border"] == [10, 20, 30, 200]
    assert red.session.values[SURFACE] == [*RED, 255]


def test_a_colour_made_one_that_is_already_there_joins_it_and_undo_parts_them(red):
    text = "settings.colors.text.primary"
    red.session.set((text,), [7, 201, 13, 77], "Text")
    red.commitColour("set#rgb", "#07c90d")
    joined = colour_sets(red.session.values)[(7, 201, 13)]
    assert {use.part.key for use in joined} >= {text, SURFACE, PILL, GROOVE} and red.session.values[text] == [7, 201, 13, 77]
    red.undo()
    sets = colour_sets(red.session.values)
    assert {use.part.key for use in sets[(7, 201, 13)]} == {text} and len(sets[RED]) == 5


def test_a_part_that_inherits_the_colour_is_no_place_of_its_own(red):
    keys = {use.part.key for uses in colour_sets(red.session.values).values() for use in uses}
    assert all(red.session.values[key] is not None for key in keys)
    red.selectPart(SURFACE)
    red.openColour()
    assert red._panel == "colours" and rows(red, "set")["#C90B15"]["selected"]


# the user's own Style Overrides ----------------------------------------------------------------------------------------------------

def _changed(default):
    """A value the user could have chosen instead of ``default``."""
    if isinstance(default, (list, tuple)):
        return [(channel + 57) % 256 for channel in default[:3]] + [201]
    return round(default / 2, 3) if default else 0.5


def _style_of(section: str, widgets: dict):
    """What the product makes of ``section``'s settings under the active theme, before anything is drawn."""
    from rendering.quick.widgets import (
        abandonment_issues, achievement_pulse, clock, feeds, friend_pulse, games_you_follow, gmail, media, reddit,
        system_audio_osd, system_stats, weather,
    )

    if section.startswith("feeds_"):
        return feeds.FeedPresentationConfig.from_widgets_mapping(widgets, widget_id=section)
    if section.startswith("clock"):
        return clock.ClockPresentationConfig.from_widgets_mapping(section, widgets)
    if section.startswith("reddit"):
        return reddit.RedditPresentationConfig.from_widgets_mapping(widgets, widget_id=section)
    if section == "steam_progress":
        return games_you_follow.followed_visual_style(widgets).card_style
    return {
        "media": media.MediaPresentationConfig, "gmail": gmail.GmailPresentationConfig,
        "weather": weather.WeatherPresentationConfig, "friend_pulse": friend_pulse.FriendPulsePresentationConfig,
        "abandonment_issues": abandonment_issues.AbandonmentIssuesPresentationConfig,
        "achievement_pulse": achievement_pulse.AchievementPulsePresentationConfig,
        "system_stats": system_stats.SystemStatsPresentationConfig,
        "system_audio_osd": system_audio_osd.SystemAudioOSDConfig,
    }[section].from_widgets_mapping(widgets)


def _colours_in(style, at: str = "") -> dict[str, tuple[int, int, int]]:
    from PySide6.QtGui import QColor

    found = {}
    for field in fields(style):
        value, name = getattr(style, field.name), f"{at}.{field.name}"
        if is_dataclass(value):
            found |= _colours_in(value, name)
        elif isinstance(value, tuple) and len(value) == 4 and all(type(channel) is int for channel in value):
            found[name] = value[:3]
        elif isinstance(value, QColor):
            found[name] = value.getRgb()[:3]
    return found


@pytest.fixture
def a_theme_of_unlike_colours():
    """The active Widget theme says every colour itself, no two alike: a colour that is drawn tells its role."""
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme
    from ui.widget_visual_roles import WIDGET_THEME_OPTIONAL_COLOR_ROLES

    before = get_active_widget_theme()
    roles = [*before.colors, *(role for role in WIDGET_THEME_OPTIONAL_COLOR_ROLES if role not in before.colors)]
    colours = {role: Rgba(11, 100 + at // 100, at % 100, 255) for at, role in enumerate(roles)}
    set_active_widget_theme(replace(before, colors=colours))
    yield {colour.as_tuple()[:3]: role for role, colour in colours.items()}
    set_active_widget_theme(before)


def test_an_override_of_a_colour_is_told_exactly_where_the_theme_no_longer_reaches(a_theme_of_unlike_colours):
    """Every colour setting of every widget, one at a time, against what the widget's own style resolves to."""
    from core.settings.default_contract import get_raw_default_settings
    from ui.studio.appearance.own_styles import own_styles

    defaults = get_raw_default_settings()["widgets"]
    defaults["clock"]["show_background"] = True         # without its card an analogue clock takes no colour of a theme
    assert own_styles(defaults, {}) == {}, "an untouched profile stands over nothing"
    told = 0
    for section, values in defaults.items():
        if not isinstance(values, dict) or "color" not in values or section == "shadows":
            continue
        followed = _colours_in(_style_of(section, defaults))
        for key, default in values.items():
            if not (key.endswith("_color") or key in ("color", "bg_opacity", "border_opacity")) \
                    or (section, key) == ("steam_progress", "color"):       # its text is resolved by its model, not here
                continue
            stored = {**defaults, section: {**values, key: _changed(default)}}
            drawn = _colours_in(_style_of(section, stored))
            lost = {a_theme_of_unlike_colours[colour] for name, colour in followed.items()
                    if drawn[name] != colour and colour in a_theme_of_unlike_colours}
            styles = own_styles(stored, {})
            assert lost <= {name.removeprefix("widgets.colors.") for name in styles}, (section, key)
            assert bool(styles) == bool(lost), (section, key)
            told += bool(lost)
    assert told > 60


def test_the_general_overrides_stand_over_every_card_and_offsets_are_told_as_added():
    from ui.studio.appearance.own_styles import own_styles

    found = own_styles({"global": {
        "card_border_width_px": 7, "surface_material": "mica", "header_surface_mode": "glass", "widget_opacity_adjust": 0.25,
        "border_surface_mode": "inherit"}, "gmail": {"color": [255, 255, 255, 230], "surface_material": "acrylic"}},
        {"settings_borders": "borderless"})
    assert {key: styles[0].text for key, styles in found.items() if key.endswith("border.width")} == {
        key: "7 px" for key in PARTS if key.endswith("card.border.width")}
    material = found["widgets.roles.card.material"]
    assert [(style.text, style.widgets) for style in material] == [("Mica", ()), ("Acrylic", ("Gmail",))]
    assert found["widgets.roles.header.material"][0].text == "Glass" and "widgets.roles.card.border.material" not in found
    assert found["widgets.roles.card.opacity"][0].text == "+25% on Top"
    assert found["settings.roles.border.shown"] and found["settings.colors.panel.border"][0].text == "No Borders"
    assert "settings.colors.popup.input.focus_border" not in found, "feedback of the keyboard focus stays"


def test_the_editor_says_what_this_user_sees_instead_and_the_theme_never_takes_it(qt_app):
    from ui.studio.appearance.own_styles import OwnStyle

    bridge = open_desk({FILL: (OwnStyle("#010203", ("#ff010203",), ("Media",)), OwnStyle("#040506", ("#ff040506",), ("Gmail",))),
                        WIDTH: (OwnStyle("7 px"),)})
    bridge.selectPart(WIDTH)
    assert bridge._origin["personal"]["text"] == "7 px"
    bridge.selectPart(FILL)
    assert bridge._origin["personal"] == {"swatches": ["#ff010203", "#ff040506"], "text": "2 Values in Media and Gmail"}
    assert bridge._editor and bridge.session.values[FILL] == [1, 2, 3, 0], "shown and edited is the theme's own"
    bridge.selectPart(SURFACE)
    assert bridge._origin["personal"] == {}


def test_each_half_of_the_theme_keeps_its_own_selection(studio):
    studio.selectPart(SURFACE)
    studio.setWorkspace("cards")
    assert studio.parts.selected == "" and studio._editor == {}, "nothing of the half on the stage is being edited"
    studio.selectPart(FILL)
    studio.setWorkspace("settings")
    assert studio._editor["key"] == SURFACE
    studio.setWorkspace("cards")
    assert studio._editor["key"] == FILL


# the shell ----------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def shell(qt_app, monkeypatch):
    """The real shell over a recording preview, hidden; ``press``/``drag`` send it real mouse events."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from tests.test_theme_studio_lifecycle import StandInLink
    from ui.studio.appearance.controller import AppearanceController
    from ui.studio.appearance.surface import HiddenAppearanceSurface

    theme = a_theme()
    settings = theme.settings
    theme = replace(theme, settings=replace(settings, gradients={
        **settings.gradients, "slider.groove.surface": GradientStyle((GradientStop(0.0, Rgba(9, 9, 9)), GradientStop(1.0, Rgba(99, 99, 99))))}))

    class Presence:
        watch = None

        def __getattr__(self, _name):
            return lambda *_a, **_k: None

    controller = AppearanceController(theme, Presence(), lambda owner: HiddenAppearanceSurface(owner, size=(1400, 800)),
                                      make_link=StandInLink, files=NoFiles())
    controller.open()

    class Shell:
        bridge, session, surface = controller.bridge, controller.session, controller.surface

        def __init__(self) -> None:
            self.controller = controller

        def settle(self, frames: int = 3) -> None:
            for _ in range(frames):
                qt_app.processEvents()
                self.surface.pump()

        def rest(self, seconds: float = 0.5) -> None:
            """Until the panel's own fades and slides are over."""
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                self.settle(1)

        def items(self, name: str) -> list:
            found, waiting = [], [self.surface.host.root]
            while waiting:
                item = waiting.pop()
                if item.objectName() == name and item.isVisible():
                    found.append(item)
                waiting.extend(item.childItems())
            return sorted(found, key=lambda item: item.mapToScene(QPointF(0, 0)).y())

        def at(self, item: QQuickItem, x: float = 0.5, y: float = 0.5) -> QPoint:
            return item.mapToScene(QPointF(item.width() * x, item.height() * y)).toPoint()

        def click(self, item, x: float = 0.5, y: float = 0.5) -> None:
            QTest.mouseClick(self.surface.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, self.at(item, x, y))
            self.settle()

        def drag(self, item, *points: tuple[float, float]) -> None:
            window, left, none = self.surface.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
            QTest.mousePress(window, left, none, self.at(item, *points[0]))
            for point in points[1:]:
                QTest.mouseMove(window, self.at(item, *point))
                self.settle(1)
            QTest.mouseRelease(window, left, none, self.at(item, *points[-1]))
            self.settle()

    shell = Shell()
    shell.settle(6)
    yield shell
    controller.close_from("test teardown")
    for _ in range(3):
        qt_app.processEvents()


def test_the_picker_and_a_slider_of_the_shell_each_make_one_step(shell):
    shell.bridge.selectPart(SURFACE)
    shell.rest()
    before = list(shell.session.values[SURFACE])
    picker, = shell.items("colourPicker")
    shell.drag(picker, (0.05, 0.5), (0.2, 0.4), (0.4, 0.2), (0.5, 0.1))
    after = shell.session.committed_values[SURFACE]
    assert after[:3] != before[:3] and after[3] == before[3]
    slider, = shell.items("valueSlider")
    shell.drag(slider, (0.9, 0.5), (0.6, 0.5), (0.3, 0.5))
    assert shell.session.committed_values[SURFACE][3] < after[3] or before[3] == 0
    shell.bridge.undo()
    assert shell.session.committed_values[SURFACE] == after
    shell.bridge.undo()
    assert shell.session.committed_values[SURFACE] == before and not shell.session.undo_label


def test_a_row_opens_a_tick_leaves_out_and_the_themes_own_colour_is_one_click(shell):
    tab = shell.items("panelTab")
    shell.click(next(item for item in tab if item.property("panelId") == "colours"))
    assert shell.bridge._panel == "colours"
    shell.rest()
    first = next(row for row in shell.items("themeRow") if row.property("kind") == "set")
    shell.click(first)
    shell.rest()
    used = len(shell.bridge.colours.changed_uses())
    assert used > 1
    shell.click(next(row for row in shell.items("themeRow") if row.property("kind") == "use"))
    assert len(shell.bridge.colours.changed_uses()) == used - 1
    wanted = shell.items("paletteColour")[-1]
    colour = wanted.property("color").name()
    kept = shell.bridge.colours.changed_uses()[0]
    shell.click(wanted)
    from ui.studio.session import read_path

    now = read_path(shell.session.committed_values, kept.path)
    assert "#{:02x}{:02x}{:02x}".format(*now[:3]) == colour and now[3] == kept.rgba[3]


def test_rows_that_come_and_go_quickly_end_whole_and_in_their_place(shell):
    """A view scrolled while its rows were still fading in once kept them half there."""
    chance, keys = random.Random(4), list(PARTS)
    for _ in range(6):
        for _ in range(3):
            shell.bridge.selectPart(chance.choice(keys))
            shell.settle(chance.choice((0, 1, 3)))
        shell.rest()
        view, = shell.items("partList")
        top, height = view.property("contentY"), view.height()
        seen = [row for row in view.property("contentItem").childItems() if row.objectName() == "themeRow"
                and row.y() < top + height and row.y() + row.height() > top]
        assert all(row.opacity() == 1.0 for row in seen)
        covered = sum(min(top + height, row.y() + row.height()) - max(top, row.y()) for row in seen)
        assert covered == pytest.approx(min(height, view.property("contentHeight")), abs=1.0)
        assert any((row.property("now") or {}).get("selected") for row in seen), "the chosen part is in view"
