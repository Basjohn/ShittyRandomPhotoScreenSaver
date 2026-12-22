"""What the Theme Studio and its preview process say to each other, and the draft both read a theme from.

Test-owned documents only; no process and no window is made here.
"""
from __future__ import annotations

from dataclasses import replace
from itertools import product

import pytest

from ui.appearance_roles import WIDGET_ROLES
from ui.appearance_theme import AppearanceTheme, SettingsScope, WidgetScope, appearance_from_payload, appearance_to_payload
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, NativeBackdropStyle, Rgba
from ui.studio.appearance import draft as d
from ui.studio.appearance.preview_protocol import Finding, FrameNotice, ProtocolError, Search, Unpacker, ViewRequest, pack
from ui.studio.appearance.preview_views import VIEWS
from ui.studio.session import StudioEditSession
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME


def a_theme(**roles) -> AppearanceTheme:
    """One optional colour authored, the others left to their parents; ``roles`` are widget roles."""
    spec, cards = DEFAULT_DARK_SETTINGS_THEME, DEFAULT_DARK_WIDGET_THEME
    from ui.widget_theme_spec import WIDGET_THEME_CORE_COLOR_ROLES

    colours = {role: cards.colors[role] for role in WIDGET_THEME_CORE_COLOR_ROLES}
    return AppearanceTheme(
        "studio-test", "Studio Test",
        SettingsScope(spec.backdrop, spec.colors, spec.shadows, spec.gradients, {"window.opacity": 0.0}),
        WidgetScope({**colours, "header.fill": Rgba(1, 2, 3, 0)}, roles))


# messages -------------------------------------------------------------------------------------------------------------------

def test_messages_survive_any_cut_of_the_stream():
    said = [{"op": "ready"}, {"op": "theme", "text": "Rosé \u2013 ☂", "list": [1, 2.5, None]}, {"op": "quit"}]
    stream = b"".join(pack(message) for message in said)
    for size in (1, 3, 7, len(stream)):
        unpacker, heard = Unpacker(), []
        for start in range(0, len(stream), size):
            heard += unpacker.feed(stream[start:start + size])
        assert heard == said, size


@pytest.mark.parametrize("stream", [b"\xff\xff\xff\xff", b"\x00\x00\x00\x02{{", b"\x00\x00\x00\x02[]", b"\x00\x00\x00\x02{}"])
def test_anything_else_is_refused(stream):
    with pytest.raises(ProtocolError):
        list(Unpacker().feed(stream))


def test_a_view_request_and_a_frame_notice_arrive_as_they_were_sent():
    for view in VIEWS:
        for page, state in product(view.pages, view.states):
            request = ViewRequest(7, view.view_id, page.page_id, 1441, 803, 1.5, "bright", state)
            assert ViewRequest.from_message(request.to_message()) == request
    notice = FrameNotice(7, 3, 1441, 803, True)
    assert FrameNotice.from_message(notice.to_message()) == notice and notice.size == 1441 * 803 * 4


def test_a_search_and_its_answer_arrive_as_they_were_sent():
    for search in (Search(3), Search(4, ("widgets.colors.card.background",))):
        assert Search.from_message(search.to_message()) == search
    page = VIEWS[0].pages[0].page_id
    finding = Finding(4, 7, 3, VIEWS[0].view_id, page, 1441, 803, ("a", "b"), VIEWS[0].states[-1])
    assert Finding.from_message(finding.to_message()) == finding and finding.size == 1441 * 803
    nowhere = Finding(4, 7, 3, "", "", 1441, 803, ("a",))
    assert Finding.from_message(nowhere.to_message()) == nowhere and nowhere.size == 0


@pytest.mark.parametrize("wrong", [{"page": "nowhere"}, {"view": "somewhere"}, {"width": 0}, {"parts": "abc"}, {"parts": [1]},
                                   {"ticket": -1}, {"state": "asleep"}])
def test_an_answer_about_nothing_known_is_refused(wrong):
    finding = Finding(4, 7, 3, VIEWS[0].view_id, VIEWS[0].pages[0].page_id, 100, 80, ("a",))
    with pytest.raises(ProtocolError):
        Finding.from_message({**finding.to_message(), **wrong})


@pytest.mark.parametrize("wrong", [{"view": "somewhere"}, {"page": "nowhere"}, {"width": 0}, {"height": 10**6}, {"dpr": 0.0},
                                   {"backdrop": "plaid"}, {"width": True}, {"serial": "7"}, {"state": "asleep"}])
def test_a_view_that_cannot_be_drawn_is_refused_before_anything_draws(wrong):
    good = ViewRequest(1, VIEWS[0].view_id, VIEWS[0].pages[0].page_id, 100, 100, 1.0, "dark").to_message()
    with pytest.raises(ProtocolError):
        ViewRequest.from_message({**good, **wrong})


# the draft ------------------------------------------------------------------------------------------------------------------

def test_a_theme_becomes_a_draft_and_back_unchanged():
    theme = a_theme(**{"card.corners": 0.0, "media.card.corners": (1.0, 2.0, 3.0, 4.0), "card.guard": False})
    again = d.draft_theme(d.draft_values(theme), theme.theme_id)
    assert again == theme
    assert appearance_from_payload(appearance_to_payload(again)) == theme


def test_what_a_theme_leaves_out_is_none_and_an_explicit_zero_is_not():
    values = d.draft_values(a_theme(**{"card.opacity": 0.0}))
    assert values["settings.roles.window.opacity"] == 0.0 and values["widgets.roles.card.opacity"] == 0.0
    assert values["widgets.colors.header.fill"] == [1, 2, 3, 0]
    assert values["widgets.roles.card.border.opacity"] is None and values["widgets.colors.header.text"] is None


def test_a_session_edits_one_value_reverts_it_to_inheritance_and_undoes_both():
    session = StudioEditSession(d.DraftFields(), d.DraftStore(a_theme()))
    key = "widgets.roles.card.corners"
    assert session.set((key,), 20, "Card Corners") and session.get((key,)) == [20.0] * 4
    assert session.set((key,), None, "Inherit Card Corners") and session.get((key,)) is None
    assert not session.dirty
    session.undo()
    assert session.get((key,)) == [20.0] * 4 and session.dirty
    session.undo()
    assert session.get((key,)) is None and not session.dirty and session.redo_label == "Card Corners"


def test_the_draft_takes_exactly_what_a_theme_file_takes():
    session = StudioEditSession(d.DraftFields(), d.DraftStore(a_theme()))
    for key, value in (("widgets.colors.header.fill", [256, 0, 0, 255]), ("widgets.roles.card.opacity", 3.0),
                       ("widgets.roles.card.guard", 1), ("widgets.colors.card.background", None), ("name", "  "),
                       ("settings.gradients." + sorted(DEFAULT_DARK_SETTINGS_THEME.gradients)[0], [[0.0, [0, 0, 0, 255]]])):
        with pytest.raises((TypeError, ValueError)):
            session.set((key,), value, "Wrong")
        session.cancel_gesture()
    assert not session.dirty


def test_a_tinted_material_never_loses_its_tint():
    theme = a_theme()
    theme = replace(theme, settings=replace(theme.settings, backdrop=NativeBackdropStyle("off", Rgba(9, 9, 9, 0))))
    session = StudioEditSession(d.DraftFields(), d.DraftStore(theme))
    session.set((d.BACKDROP, "mode"), "acrylic", "Window Material")
    assert session.get((d.BACKDROP, "tint"))[3] > 0
    session.set((d.BACKDROP, "tint"), [9, 9, 9, 0], "Window Tint")
    assert session.get((d.BACKDROP, "tint"))[3] > 0
    d.draft_theme(session.values, "studio-test")                     # still a theme


def test_every_role_a_theme_can_hold_is_in_the_draft():
    values = d.draft_values(a_theme())
    assert {f"widgets.roles.{role}" for role in WIDGET_ROLES} <= set(values)
    assert {f"settings.colors.{role}" for role in DEFAULT_DARK_SETTINGS_THEME.colors} <= set(values)
