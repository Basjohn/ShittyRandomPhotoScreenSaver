"""L5-b: the Dashboard's Settings exit. The Dashboard shares the saver's session admission
(``tests/test_settings_session_l1.py``); what is its own is that Interaction Mode is forced on and a card's link opens
in place without leaving. The exit's renewal keeps the display units (their windows and input controllers) and admits
the families anew, so a renewed card must come back interactive, as a fresh Dashboard start's does, and open its link
without an exit.

The real display manager (two offscreen displays, never shown) under each profile, through the real session over a
test-owned store whose own Interaction Mode is off, so only the Dashboard's forcing turns it on (the saver profile is
the control).
"""
from __future__ import annotations

import pytest

from tests.test_settings_live_apply_l2b_manager import _two_displays
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import _assert_equals_a_fresh_start, frig  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)
from tests._products import DASHBOARD, SCREENSAVER, run_as

pytestmark = pytest.mark.qt

_INTERACTIVE = ("reddit", "feeds_news_world")


@pytest.fixture(params=[True, False], ids=["dashboard", "saver"])
def dashboard(request):
    return request.param


@pytest.fixture
def two_displays(qt_app, settings_manager, monkeypatch, qtbot, dashboard):
    """This module's rig: clocks and the two interactive families on both displays, the stored Interaction Mode off."""
    from core.settings.widget_family_catalog import get_widget_family_catalog

    settings_manager.set("widgets.family_activation", {
        family.family_id: family.family_id in {"clocks", "reddit", "feeds"} for family in get_widget_family_catalog()
    })
    for widget_id in ("clock", *_INTERACTIVE):
        settings_manager.set(f"widgets.{widget_id}.enabled", True)
        settings_manager.set(f"widgets.{widget_id}.monitor", "ALL")
    settings_manager.set("widgets.spotify_visualizer.enabled", False)
    settings_manager.set("input.interaction_mode", False)
    yield from _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False, dashboard=dashboard)


def _interaction(manager):
    """Per display: the input controller's Interaction Mode and whether each interactive card admits the pointer."""
    return [(unit.runtime.input_controller.is_interaction_mode_enabled(),
             tuple(bool(unit.presenter.presentation_for_widget_id(widget_id).model.interactionEnabled)
                   for widget_id in _INTERACTIVE))
            for unit in manager.displays]


def _renew(m):
    """One Settings visit whose edit the renewal carries (Reddit's typography)."""
    store = m.rig.manager
    m.rig.open()
    store.set("widgets.reddit.font_size", int(store.get("widgets.reddit.font_size")) + 4)
    _deliver()
    _close(m.rig)


def test_the_exit_renews_the_cards_interactive_under_the_dashboards_forced_interaction_mode(frig, dashboard):
    m = frig
    before = _interaction(m.manager)
    assert before == [(dashboard, (dashboard, dashboard))] * 2              # forced on in the Dashboard only
    windows = [unit.runtime.window for unit in m.manager.displays]
    flags = [window.flags() for window in windows]
    cards = [unit.presenter.presentation_for_widget_id("reddit") for unit in m.manager.displays]
    _renew(m)
    _assert_equals_a_fresh_start(m)
    assert all(unit.presenter.presentation_for_widget_id("reddit") is not card
               for unit, card in zip(m.manager.displays, cards))             # renewed, not kept
    assert [unit.runtime.window for unit in m.manager.displays] == windows   # the compositor's windows stay
    assert [window.flags() for window in windows] == flags                   # the Dashboard's window role with them
    assert _interaction(m.manager) == before == _interaction(m.fresh[-1])


def test_a_renewed_card_opens_its_link_in_place_in_the_dashboard(frig, dashboard):
    import core.windows.secure_url_launcher as launcher

    m = frig
    opened, exits = [], []
    m.monkeypatch.setattr(launcher, "open_url", lambda url, **kwargs: opened.append(url) or True)
    m.monkeypatch.setattr(m.manager, "_on_exit_requested", lambda *args: exits.append(args))
    run_as(m.monkeypatch, DASHBOARD if dashboard else SCREENSAVER)
    m.monkeypatch.setattr(launcher, "is_interactive_user_desktop", lambda: True)   # tests run on a hidden desktop
    _renew(m)
    card = m.manager.displays[0].presenter.presentation_for_widget_id("reddit")
    url = card.model.subredditUrl
    # The renewed card's own wired route (its model's row admission needs the data service this rig does not run;
    # the pointer admission is the previous test's).
    assert card._on_open_requested(url)
    assert opened == [url]
    assert exits == ([] if dashboard else [()])           # the Dashboard stays; control: the saver hands off and leaves
