"""Current Reddit URL handoff and click-through regression contracts."""

from unittest.mock import MagicMock

import pytest


class TestContextMenuClickThroughSuppression:
    """Regression bar for the context-menu click-through bug.

    A retained-menu item is activated by a pointer tap. Because Qt Quick
    TapHandlers take non-exclusive passive grabs, that same press/release is
    also recognised by a widget TapHandler (Reddit post, Gmail row) beneath the
    menu surface, firing its browser-open/exit action in the same gesture - the
    logged failure where selecting Settings also opened a Reddit link. Reddit's
    open path already consulted the shared pointer guard, but no menu-action
    boundary ever armed it, so the check was dead for this trigger. The menu
    action route now arms it; this proves both halves.
    """

    @pytest.mark.qt
    def test_menu_action_arms_pointer_guard_and_reddit_open_is_refused(
        self, qt_app, monkeypatch
    ):
        from engine.display_manager import DisplayManager
        import core.widget_product_actions as widget_product_actions
        from rendering.runtime_input import (
            clear_runtime_pointer_input_suppression,
            runtime_pointer_input_is_suppressed,
        )

        # Safety net: if the Reddit guard regresses and the phantom open is not
        # refused, it must record here rather than actually launch a browser.
        dispatched: list[str] = []
        monkeypatch.setattr(
            widget_product_actions,
            "dispatch_reddit_url_product_action",
            lambda url, **_kwargs: dispatched.append(url) or True,
            raising=False,
        )

        clear_runtime_pointer_input_suppression()
        try:
            manager = DisplayManager()
            assert (
                runtime_pointer_input_is_suppressed("redditOpenRequested") is False
            )

            # Reproduce the real regression boundary: selecting Settings from
            # the retained menu must arm the shared guard before the phantom
            # widget open fires on the same release.
            settings_requests: list[bool] = []
            manager.settings_requested.connect(lambda: settings_requests.append(True))
            assert (
                manager._handle_quick_context_action(MagicMock(), "settings", "") is True
            )
            assert settings_requests == [True]
            assert (
                runtime_pointer_input_is_suppressed("redditOpenRequested") is True
            )

            # Reddit's open path checks the guard first, so the phantom open is
            # refused and never reaches the product-action dispatcher.
            assert (
                manager._open_quick_reddit_url("reddit", "https://reddit.com/r/x")
                is False
            )
            assert dispatched == []
        finally:
            clear_runtime_pointer_input_suppression()
