"""The stage shows every part of the widgets' theme the Studio lists: the real cards, menus and overlays of the preview
process, in a test-owned theme with a see-through material wherever a theme can name one."""
from __future__ import annotations

import sys

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from tests.test_theme_studio_preview import GREEN, PINK, Preview, a_theme
from ui.appearance_roles import MATERIAL, WIDGET_ROLES
from ui.studio.appearance.draft import split_key
from ui.studio.appearance.parts import ELSEWHERE, PARTS, WIDGETS_SCOPE, WITHOUT_EFFECT
from ui.studio.appearance.preview_views import preview_view

VIEW = preview_view("cards")


def see_through_theme(**colours) -> dict:
    payload = a_theme(PINK, (*GREEN,))
    payload["widgets"]["roles"] = {name: "smoked" for name, role in WIDGET_ROLES.items() if role.kind == MATERIAL}
    payload["widgets"]["colors"].update(colours)
    return payload


@pytest.fixture(scope="module")
def preview(tmp_path_factory):
    _app = QApplication.instance() or QApplication([sys.argv[0]])
    made = Preview(tmp_path_factory.mktemp("cards"))
    made.link.set_theme(see_through_theme)
    yield made
    made.end()


def best_page(key: str) -> str:
    return max(VIEW.pages, key=lambda page: page.suits(split_key(key)[1])).page_id


def test_every_listed_part_is_on_a_page(preview):
    """The maps name most of them; the others are searched for, each on the stage of the page it is likeliest on."""
    listed = {key for key, part in PARTS.items() if part.scope == WIDGETS_SCOPE} - set(ELSEWHERE)
    found: set[str] = set()
    for page in VIEW.pages:
        preview.stage(VIEW.view_id, page.page_id)
        labels, keys = preview.search()
        found |= {keys[at - 1] for at in np.unique(labels[labels > 0])}
    assert found <= listed
    nowhere = []
    for page in VIEW.pages:
        left = [key for key in sorted(listed - found) if best_page(key) == page.page_id]
        if left:
            preview.stage(VIEW.view_id, page.page_id)
        nowhere += [key for key in left if not preview.search_for(key).page]
    assert not nowhere


def test_what_is_not_listed_changes_no_page(preview):
    unlisted = {split_key(key)[1]: (255, 0, 170, 255) for key in WITHOUT_EFFECT if split_key(key)[0] == "widgets.colors"}
    for page in VIEW.pages:
        preview.stage(VIEW.view_id, page.page_id)
        before = preview.restyle(see_through_theme()).image
        assert preview.restyle(see_through_theme(**unlisted)).image == before, page.page_id
