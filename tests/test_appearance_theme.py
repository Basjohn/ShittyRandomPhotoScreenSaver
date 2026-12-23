"""The Appearance Theme document and its two projections (Docs/Tasks/Design/M4_Appearance.md).

Behaviour only: a document is admitted whole or refused whole, a role inherits, a user's Style Override applies once,
one element's value changes no other element, and a failed activation leaves the old pair in place.
"""
from __future__ import annotations

import copy
from dataclasses import replace
import json
from pathlib import Path

import pytest

from core.settings.default_contract import require_canonical_default
from ui.appearance_active import activate_appearance, get_active_appearance
from ui.appearance_projection import appearance_from_projections, project_appearance
from ui.appearance_roles import SETTINGS_ROLES, WIDGET_ROLES
from ui.appearance_theme import (
    ThemeFileError, appearance_from_json, appearance_from_payload, appearance_to_json, appearance_to_payload,
    load_appearance_file, save_appearance_file,
)
from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme, subscribe_settings_theme
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme, subscribe_widget_theme
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def restore_active_themes():
    settings, widgets = get_active_settings_theme(), get_active_widget_theme()
    yield
    set_active_settings_theme(settings)
    set_active_widget_theme(widgets)


@pytest.fixture
def payload():
    return appearance_to_payload(appearance_from_projections(DEFAULT_DARK_SETTINGS_THEME, DEFAULT_DARK_WIDGET_THEME))


def document(payload, *, settings=None, widgets=None, **top):
    raw = copy.deepcopy({**payload, **top})
    if settings:
        raw["settings"]["roles"] = settings
    if widgets:
        raw["widgets"]["roles"] = widgets
    return appearance_from_payload(raw)


def changed_values(before, after):
    return {role for role, value in after.values.items() if before.values[role] != value}


# The document ----------------------------------------------------------------------------------------------------------

def test_every_shipped_pair_is_one_document_that_draws_the_same_pair():
    from ui.settings_theme_io import discover_settings_theme_files, load_settings_theme_file
    from ui.widget_theme_io import discover_widget_theme_files, load_widget_theme_file

    settings = {f"file:{path.name}".casefold(): load_settings_theme_file(path)
                for path in discover_settings_theme_files(ROOT / "themes")}
    linked = 0
    for path in discover_widget_theme_files(ROOT / "themes" / "widgets"):
        widgets = load_widget_theme_file(path)
        window = settings.get(str(widgets.linked_settings_theme_id).casefold())
        linked += window is not None
        window = window or DEFAULT_DARK_SETTINGS_THEME
        read_back = appearance_from_json(appearance_to_json(appearance_from_projections(window, widgets)))
        drawn_window, drawn_widgets = project_appearance(read_back)
        for name in ("backdrop", "colors", "shadows", "gradients", "values"):
            assert getattr(drawn_window, name) == getattr(window, name), (path.name, name)
        for name in ("colors", "surface_material", "values"):
            assert getattr(drawn_widgets, name) == getattr(widgets, name), (path.name, name)
    assert linked


def test_a_saved_document_reads_back_whole_with_its_roles(payload, tmp_path):
    theme = document(payload, settings={"window.opacity": -.2, "border.shown": False},
                     widgets={"card.corners": [2, 4, 6, 8], "media.card.guard": False, "card.material": "mica"})
    assert load_appearance_file(save_appearance_file(theme, tmp_path / "one.srappearance")) == theme


def _set(path, value):
    def change(raw):
        for key in path[:-1]:
            raw = raw.setdefault(key, {})
        raw[path[-1]] = value
    return change


def _drop(*path):
    def change(raw):
        for key in path[:-1]:
            raw = raw[key]
        del raw[path[-1]]
    return change


@pytest.mark.parametrize("damage, fault", [
    (_set(("extra",), 1), "extra"),
    (_set(("schema_version",), 2), "schema_version"),
    (_set(("schema_version",), True), "schema_version"),
    (_set(("format",), "srpss.widget-theme"), "format"),
    (_set(("name",), "  "), "name"),
    (_drop("widgets"), "widgets"),
    (_drop("widgets", "colors", "card.background"), "widgets.colors"),
    (_drop("settings", "colors", "about.art.liquid"), "settings.colors"),
    (_set(("widgets", "colors", "card.sparkle"), [1, 2, 3, 4]), "widgets.colors"),
    (_set(("widgets", "colors", "card.background"), [1, 2, 3, 256]), "widgets.colors.card.background"),
    (_set(("widgets", "colors", "card.background"), [1, 2, 3, 4.0]), "widgets.colors.card.background"),
    (_set(("widgets", "roles", "card.sparkle"), 1), "widgets.roles.card.sparkle"),
    (_set(("widgets", "roles", "card.material"), "lead"), "widgets.roles.card.material"),
    (_set(("widgets", "roles", "card.material"), "inherit"), "widgets.roles.card.material"),
    (_set(("widgets", "roles", "card.opacity"), 1.5), "widgets.roles.card.opacity"),
    (_set(("widgets", "roles", "card.opacity"), "0.1"), "widgets.roles.card.opacity"),
    (_set(("widgets", "roles", "card.corners"), [1, 2, 3]), "widgets.roles.card.corners"),
    (_set(("widgets", "roles", "card.corners"), -1), "widgets.roles.card.corners"),
    (_set(("widgets", "roles", "card.guard"), 1), "widgets.roles.card.guard"),
    (_set(("widgets", "roles", "text.tone"), "beige"), "widgets.roles.text.tone"),
    (_set(("settings", "roles", "card.guard"), True), "settings.roles.card.guard"),
])
def test_a_malformed_document_is_refused_whole_and_names_the_fault(payload, damage, fault):
    raw = copy.deepcopy(payload)
    damage(raw)
    before = get_active_settings_theme(), get_active_widget_theme()
    with pytest.raises(ThemeFileError, match=fault.replace(".", r"\.")):
        activate_appearance(appearance_from_json(json.dumps(raw)))
    assert (get_active_settings_theme(), get_active_widget_theme()) == before


def test_json_that_would_lose_or_invent_a_value_is_refused(payload):
    """The text is a whole valid document but for the one fault."""
    text = json.dumps(payload)
    assert appearance_from_json(text)
    once = '"name": ' + json.dumps(payload["name"])
    assert text.count(once) == 1
    with pytest.raises(ThemeFileError, match="repeated"):
        appearance_from_json(text.replace(once, f'"name": "Lost", {once}'))
    roles = json.dumps({**payload, "widgets": {**payload["widgets"], "roles": {"card.opacity": float("nan")}}})
    with pytest.raises(ThemeFileError, match="NaN"):
        appearance_from_json(roles)
    for broken in (text[:-1], "[]"):
        with pytest.raises(ThemeFileError):
            appearance_from_json(broken)


def test_the_older_files_refuse_a_value_they_cannot_hold(payload):
    """Exporting to the older formats never drops part of a theme silently."""
    from ui.settings_theme_io import settings_theme_to_json
    from ui.widget_theme_io import widget_theme_to_json

    window, widgets = project_appearance(document(payload, settings={"window.opacity": .1},
                                                  widgets={"card.corners": 3, "card.material": "glass"}))
    with pytest.raises(ThemeFileError, match="window.opacity"):
        settings_theme_to_json(window)
    with pytest.raises(ThemeFileError, match="card.corners"):
        widget_theme_to_json(widgets)
    _window, plain = project_appearance(document(payload, widgets={"card.material": "glass"}))
    assert json.loads(widget_theme_to_json(plain))["surface_material"] == "glass"


# Inheritance -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("role", sorted(name for name, role in WIDGET_ROLES.items() if role.parent))
def test_an_element_follows_its_role_until_it_says_otherwise(payload, role):
    parent = WIDGET_ROLES[role].parent
    kind = WIDGET_ROLES[role].kind
    first, second = {"corners": (3, 5), "length": (1.0, 2.0), "flag": (False, True)}[kind]
    followed = project_appearance(document(payload, widgets={parent: first}))[1]
    assert followed.value(role) == followed.value(parent)
    own = project_appearance(document(payload, widgets={parent: first, role: second}))[1]
    assert own.value(parent) == followed.value(parent)
    assert changed_values(followed, own) == {role}


def test_the_media_children_keep_their_own_guards(payload):
    base = project_appearance(document(payload))[1]
    off = project_appearance(document(payload, widgets={"card.guard": False}))[1]
    assert not off.value("media.card.guard") and not off.value("context.menu.guard")
    on = project_appearance(document(payload, widgets={"card.guard": True}))[1]
    for child in ("media.transport.guard", "media.volume.guard"):
        assert on.value(child) == off.value(child) == base.value(child)     # neither choice for the cards reaches them
        assert changed_values(base, project_appearance(document(payload, widgets={child: True}))[1]) == {child}


def test_a_role_colour_is_asked_of_the_theme_that_is_active(payload):
    """The colour route is kept per theme, so a changed theme never answers with the old one's colour."""
    from ui.settings_theme_spec import Rgba
    from ui.widget_visual_roles import resolve_widget_visual_color

    first = DEFAULT_DARK_WIDGET_THEME
    second = replace(first, colors={**first.colors, "widget.accent": Rgba(1, 2, 3, 4)})
    asked = [resolve_widget_visual_color(theme, "steam.friend_pulse.accent",
                                         local_roles={"local.accent": Rgba(9, 9, 9, 9)}, fallback=Rgba(0, 0, 0, 0)).color
             for theme in (first, second, first)]
    assert asked == [Rgba(9, 9, 9, 9), Rgba(1, 2, 3, 4), Rgba(9, 9, 9, 9)]


# Precedence: the theme, then the user's Style Override -------------------------------------------------------------------

def _style(widgets_config, widget_id="media"):
    from dataclasses import dataclass

    from rendering.quick.widgets.host import OverlayCardStyle
    from rendering.quick.widgets.surface_material import with_surface_material

    @dataclass(frozen=True)
    class Style:
        card_style: OverlayCardStyle

    return with_surface_material(Style(OverlayCardStyle()), widgets_config, widget_id).card_style


@pytest.mark.parametrize("role, key, field", [
    ("card.opacity", "widget_opacity_adjust", "surface_opacity_adjust"),
    ("card.border.opacity", "border_surface_opacity_adjust", "border_surface_opacity_adjust"),
    ("header.opacity", "header_surface_opacity_adjust", "header_surface_opacity_adjust"),
    ("media.transport.opacity", "media_controls_opacity_adjust", "media_controls_opacity_adjust"),
])
def test_a_theme_density_and_a_user_offset_add_once(payload, role, key, field):
    before = _style({})
    activate_appearance(document(payload, widgets={role: -.3}))
    themed = _style({})
    assert getattr(themed, field) == pytest.approx(-.3)
    assert getattr(_style({"global": {key: .1}}), field) == pytest.approx(-.2)
    assert getattr(_style({"global": {key: -.9}}), field) == -1.0            # bounded after the sum
    others = {"surface_opacity_adjust", "border_surface_opacity_adjust", "header_surface_opacity_adjust",
              "media_controls_opacity_adjust"} - {field}
    assert all(getattr(themed, other) == getattr(before, other) for other in others)


@pytest.mark.parametrize("role, key, field", [
    ("card.border.material", "border_surface_mode", "border_surface_mode"),
    ("header.material", "header_surface_mode", "header_surface_mode"),
    ("media.transport.material", "media_controls_surface_mode", "media_controls_surface_mode"),
])
def test_an_explicit_surface_choice_beats_the_theme_and_inherit_leaves_it(payload, role, key, field):
    activate_appearance(document(payload, widgets={role: "mica"}))
    assert getattr(_style({}), field) == "mica"
    assert getattr(_style({"global": {key: "inherit"}}), field) == "mica"
    assert getattr(_style({"global": {key: "normal"}}), field) == "normal"


def test_border_width_and_borderless_apply_over_the_theme(payload):
    from rendering.quick.widgets.theme_projection import drawn_borderless, drawn_card_border_width_px as width

    default = float(require_canonical_default("widgets.global.card_border_width_px"))
    theme = {"card.border.width": 1.0, "gmail.card.border.width": 4.0}
    activate_appearance(document(payload, widgets=theme))
    assert (width({}, "clock"), width({}, "gmail"), width({})) == (1.0, 4.0, 1.0)
    assert width({"global": {"card_border_width_px": default}}, "gmail") == 4.0      # untouched: the theme's
    assert width({"global": {"card_border_width_px": 5.0}}, "gmail") == 5.0
    assert width({"global": {"borders": "borderless"}}, "gmail") == 0.0
    assert width({"global": {"borders": "bordered"}}, "gmail") == 4.0
    activate_appearance(document(payload, widgets={**theme, "border.shown": False}))
    assert drawn_borderless({}) and width({"global": {"card_border_width_px": 5.0}}, "gmail") == 0.0
    # The user's own choice beats a theme that hides them.
    assert not drawn_borderless({"global": {"borders": "bordered"}}) and width({"global": {"borders": "bordered"}}, "gmail") == 4.0


def test_a_volume_outline_the_user_set_is_kept_and_an_untouched_one_follows_the_theme(payload):
    from rendering.quick.widgets.media import MediaPresentationConfig

    def width(**media):
        return MediaPresentationConfig.from_widgets_mapping({"media": media}).app_volume_border_width_px

    default = float(require_canonical_default("widgets.media.spotify_volume_border_width_px"))
    assert width() == default
    activate_appearance(document(payload, widgets={"media.volume.outline.width": 5.0}))
    assert width() == width(spotify_volume_border_width_px=default) == 5.0
    assert width(spotify_volume_border_width_px=0.0) == 0.0


def test_the_settings_window_adds_the_users_offset_to_the_themes_and_keeps_both(payload):
    from core.settings import surface_borders, surface_opacity
    from ui.settings_theme_runtime import apply_settings_border_choice, apply_settings_opacity_adjust

    before = surface_opacity.stored_settings_opacity_adjust(), surface_borders.stored_settings_border_choice()
    try:
        apply_settings_opacity_adjust(.1)
        apply_settings_border_choice("theme")
        plain = get_active_settings_theme().window_surface()
        activate_appearance(document(payload, settings={"window.opacity": -.4, "border.shown": False}))
        assert surface_opacity.settings_opacity_adjust() == pytest.approx(-.3)
        assert surface_opacity.stored_settings_opacity_adjust() == pytest.approx(.1)
        assert surface_borders.settings_borderless() and surface_borders.stored_settings_border_choice() == "theme"
        apply_settings_border_choice("bordered")          # the user's own choice beats the theme's
        assert not surface_borders.settings_borderless()
        apply_settings_border_choice("theme")
        assert get_active_settings_theme().window_surface().a < plain.a
        # A theme that is not active (a preview) projects with its own values, never the active theme's.
        assert DEFAULT_DARK_SETTINGS_THEME.window_surface() == plain
        activate_appearance(document(payload))
        assert surface_opacity.settings_opacity_adjust() == pytest.approx(.1)
        assert not surface_borders.settings_borderless()
    finally:
        apply_settings_opacity_adjust(before[0])
        apply_settings_border_choice(before[1])


def test_a_named_tone_beats_the_colours(payload):
    from ui.theme_semantics import settings_theme_is_light, widget_theme_is_light

    assert "text.tone" in SETTINGS_ROLES and "text.tone" in WIDGET_ROLES
    window, widgets = project_appearance(document(payload))
    judged = settings_theme_is_light(window), widget_theme_is_light(widgets)
    named = {True: "light", False: "dark"}
    window, widgets = project_appearance(document(
        payload, settings={"text.tone": named[not judged[0]]}, widgets={"text.tone": named[not judged[1]]}))
    assert (settings_theme_is_light(window), widget_theme_is_light(widgets)) == (not judged[0], not judged[1])


@pytest.mark.parametrize("tone", [None, "light", "dark"])
def test_a_light_theme_that_names_no_density_has_the_denser_cards_and_writes_none(payload, tone):
    """A pale card as thin as a dark one turns grey over a dark wallpaper. The theme's polarity decides, never its name."""
    pale = copy.deepcopy(payload)
    pale["widgets"]["colors"].update({"card.background": [250, 250, 240, 230], "card.text": [20, 20, 25, 255]})
    pale["widgets"]["roles"] = {} if tone is None else {"text.tone": tone}
    dark = copy.deepcopy(payload)
    dark["widgets"]["colors"].update({"card.background": [20, 20, 25, 230], "card.text": [250, 250, 240, 255]})
    dark["widgets"]["roles"] = {}
    window, drawn = project_appearance(document(pale))
    thin = project_appearance(document(dark))[1].values["card.opacity"]
    assert (drawn.values["card.opacity"] > thin) if tone != "dark" else (drawn.values["card.opacity"] == thin)
    assert "card.opacity" not in appearance_from_projections(window, drawn).widgets.roles
    # A density the theme names is its word, on either ground; so is the dark one on pale cards.
    for named in (thin, 0.0):
        pale["widgets"]["roles"]["card.opacity"] = named
        window, drawn = project_appearance(document(pale))
        assert drawn.values["card.opacity"] == named
        assert project_appearance(appearance_from_projections(window, drawn))[1].values == drawn.values


# Activation ----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def heard():
    calls = []
    off = [subscribe_settings_theme(lambda theme: calls.append("settings")),
           subscribe_widget_theme(lambda theme: calls.append("widgets"))]
    yield calls
    for unsubscribe in off:
        unsubscribe()


def test_activation_notifies_each_changed_scope_once_and_an_unchanged_one_never(payload, heard):
    first = document(payload)
    activate_appearance(first)
    heard.clear()
    assert not activate_appearance(first) and not activate_appearance(document(payload)) and heard == []
    assert activate_appearance(document(payload, widgets={"gmail.card.corners": 2})) and heard == ["widgets"]
    heard.clear()
    second = document(payload, settings={"window.opacity": .2}, widgets={"gmail.card.corners": 2})
    assert activate_appearance(second) and heard == ["settings"]
    assert get_active_appearance() is second


def test_a_failure_in_the_second_projection_puts_the_first_back(payload, heard):
    from core.settings import surface_opacity

    activate_appearance(document(payload))
    before = get_active_settings_theme(), get_active_widget_theme(), surface_opacity.settings_opacity_adjust()

    def broken(theme):
        if theme is not before[1]:
            raise RuntimeError("a widget listener failed")

    unsubscribe = subscribe_widget_theme(broken)
    try:
        with pytest.raises(RuntimeError, match="widget listener"):
            activate_appearance(document(payload, settings={"window.opacity": -.5}, widgets={"card.corners": 1}))
    finally:
        unsubscribe()
    assert (get_active_settings_theme(), get_active_widget_theme(),
            surface_opacity.settings_opacity_adjust()) == before
    assert heard.count("settings") == 2                     # the change and its undo


def test_the_active_document_is_always_the_one_the_active_pair_draws(payload):
    activate_appearance(document(payload, widgets={"card.corners": 4}))
    set_active_widget_theme(DEFAULT_DARK_WIDGET_THEME)      # the older selection path still sets one projection
    assert get_active_appearance().widgets.roles == {}
    assert project_appearance(get_active_appearance())[1].values == DEFAULT_DARK_WIDGET_THEME.values
