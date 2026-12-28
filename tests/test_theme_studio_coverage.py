"""The stage shows every part of a theme the Studio lists: the real Settings window on each of its pages, in each state.

Drawn in this process, never on the screen; a test-owned theme in which every colour is there and opaque.
"""
from __future__ import annotations

from itertools import product
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication
import pytest

from tests.test_theme_studio_protocol import a_theme
from ui.studio.appearance import draft as d
from ui.studio.appearance.parts import BACKDROP, ELSEWHERE, PARTS, SETTINGS_SCOPE, WITHOUT_EFFECT, state_of
from ui.studio.appearance.preview_host import sample_settings
from ui.studio.appearance.preview_protocol import ViewRequest
from ui.studio.appearance.preview_search import find_parts, map_parts
from ui.studio.appearance.preview_views import DISABLED, HOVER, PRESSED, REST, preview_view

ROOT = Path(__file__).resolve().parents[1]
VIEW = preview_view("settings")
#: What only a theme of clear glass shows on a page.
ON_CLEAR_GLASS = {"settings.roles.panel.backing", "settings.roles.text.ring", "settings.colors.panel.group.surface"}


def request(page: str, state: str = REST, size: tuple = (1300, 780)) -> ViewRequest:
    return ViewRequest(1, VIEW.view_id, page, *size, 1.0, "dark", state)


def solid_values() -> dict:
    """What a control wears while it is used is of another colour than what it wears at rest."""
    values = dict(d.draft_values(a_theme()))
    values[BACKDROP] = {"mode": "off", "tint": [0, 0, 0, 0]}
    values["settings.roles.window.opacity"] = 0.0
    values["settings.roles.text.ring"] = 0.0            # its words have the colour of what they stand on: a ring to all
    for key, value in values.items():
        if key.startswith("settings.colors."):
            values[key] = [40, 60, 80, 255] if state_of(key) == REST else [90, 60, 40, 255]
        elif key.startswith("settings.shadows."):
            values[key] = {**value, "color": [0, 0, 0, 255], "offset_x": 4.0, "offset_y": 4.0}
        elif key.startswith("settings.gradients."):
            values[key] = [[position, [90, 90, 90, 255]] for position, _colour in value]
    return values


@pytest.fixture(scope="module")
def window(tmp_path_factory):
    app = QApplication.instance() or QApplication([])
    from core.settings.settings_manager import SettingsManager
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.studio.appearance.preview_settings import SettingsPreview

    folder, worn = tmp_path_factory.mktemp("coverage"), get_active_settings_theme()
    settings = SettingsManager(application="theme-coverage", storage_base_dir=folder)
    settings.set_many(sample_settings(str(folder)))
    made = SettingsPreview(settings, ROOT / "themes")
    yield made
    made.close()
    app.processEvents()
    set_active_settings_theme(worn)


def pixels(window, asked: ViewRequest, values: dict) -> np.ndarray:
    window.apply_theme(d.draft_theme(values))
    window.show_page(asked)
    QApplication.processEvents()
    image = window.frame(asked)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).copy()


def searched(window, search, *what, **how):
    """What a search of ``preview_search`` returns."""
    def draw(asked, values):
        yield
        return pixels(window, asked, values)

    turns = search(draw, *what, **how)
    while True:
        try:
            next(turns)
        except StopIteration as end:
            return end.value


def test_the_feeds_it_lists_are_never_asked(window, monkeypatch):
    """Settings fetches a few first wallpapers when it opens and when its sources change: a preview does not."""
    asked = []
    monkeypatch.setattr("ui.settings_wallpaper_seed.RSSCoordinator", lambda **what: asked.append(what))
    window._dialog._settings.set("sources.rss_feeds", ["https://example.com/another.rss"])
    for _ in range(20):
        QApplication.processEvents()
    assert window._dialog.isVisible() and not asked and not window._dialog._wallpaper_seed._running
    window._dialog._settings.set("sources.rss_feeds", list(sample_settings("")["sources.rss_feeds"]))


def test_every_listed_part_is_on_a_page_in_the_state_it_is_of(window):
    """And where the map names one it is there: none of those that show elsewhere or change nothing."""
    values, listed = solid_values(), {key for key, part in PARTS.items() if part.scope == SETTINGS_SCOPE} - set(ELSEWHERE)
    found: dict[str, set] = {}
    for page, state in product(VIEW.pages, VIEW.states):
        labels, keys = searched(window, map_parts, request(page.page_id, state), values, SETTINGS_SCOPE)
        for at in np.unique(labels[labels > 0]):
            found.setdefault(keys[at - 1], set()).add(state)
    assert set(found) <= listed
    left = sorted(key for key in listed if state_of(key) not in found.get(key, ()))
    see_through = {**d.draft_values(a_theme()), BACKDROP: {"mode": "glass", "tint": [0, 0, 0, 0]}}
    assert not [key for key in left if searched(
        window, find_parts, [request(page.page_id, state_of(key)) for page in VIEW.pages],
        see_through if key in ON_CLEAR_GLASS else values, (key,), on_stage=None)[0] is None]


def test_what_is_not_listed_changes_no_page_in_any_state(window):
    values = solid_values()
    loud = {**values, **{key: ({**values[key], "color": [255, 0, 170, 255]} if key.startswith("settings.shadows.")
                               else [255, 0, 170, 255]) for key in WITHOUT_EFFECT}}
    for page, state in product(VIEW.pages, VIEW.states):
        asked = request(page.page_id, state)
        pixels(window, asked, values)                       # it may still lay itself out
        assert np.array_equal(pixels(window, asked, values), pixels(window, asked, loud)), (page.page_id, state)


def test_a_filter_finds_the_widget_behind_a_left_over_layout_item(qt_app):
    """Qt made a window where a layout item had been that Python still held: the filter was handed the item."""
    import shiboken6
    from PySide6.QtWidgets import QComboBox, QWidgetItem
    from ui.studio.appearance.preview_guests import _widget

    combo = QComboBox()
    window = combo.view().window()
    name, address = window.metaObject().className(), shiboken6.getCppPointer(window)[0]
    assert _widget(window) is window
    shiboken6.invalidate(window)
    left_over = shiboken6.wrapInstance(address, QWidgetItem)
    assert isinstance(handed := combo.view().window(), QWidgetItem)
    assert _widget(handed).metaObject().className() == name and not shiboken6.isValid(left_over)
    assert combo.view().window().metaObject().className() == name


@pytest.mark.parametrize("page", [page.page_id for page in VIEW.pages])
def test_a_page_is_as_it_was_after_its_controls_were_shown_in_use(window, page):
    values = solid_values()
    pixels(window, request(page), values)
    before = pixels(window, request(page), values)
    for state in (HOVER, PRESSED, DISABLED):
        assert not np.array_equal(pixels(window, request(page, state), values), before), state
        assert np.array_equal(pixels(window, request(page), values), before), state
