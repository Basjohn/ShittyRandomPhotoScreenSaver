"""Tests for core.windows.secure_url_launcher."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from core.steam.links import friend_message_target, store_target

# These tests pin the Windows SCR secure-desktop contract; Linux has its own test below.
pytestmark = pytest.mark.usefixtures("windows_platform")


@pytest.fixture(autouse=True)
def on_the_users_desktop(monkeypatch):
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_interactive_user_desktop", lambda: True)


@pytest.mark.parametrize("build", ["saver", "diagnostic", "dashboard"])
@pytest.mark.parametrize("prefer_direct", [False, True], ids=["display_link", "settings_link"])
def test_on_a_secure_desktop_every_build_hands_every_link_to_the_helper(monkeypatch, build, prefer_direct) -> None:
    """16 Dec: the Diagnostic build, and any Settings link, opened a browser on the saver's own desktop (R-02's trap).
    ``SESSIONNAME`` reads ``Console`` there, so only the desktop tells."""
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_interactive_user_desktop", lambda: False)
    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: build == "dashboard")
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: build == "diagnostic")
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        "Console" if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=True), \
         patch.object(launcher.reddit_helper_bridge, "enqueue_url", return_value=True) as queued, \
         patch.object(launcher.reddit_helper_runtime, "ensure_helper_runtime", return_value=True) as ensured, \
         patch.object(launcher.reddit_helper_runtime, "_run_helper_scheduled_task", return_value=True) as task, \
         patch.object(launcher.QDesktopServices, "openUrl", return_value=True) as native, \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com", prefer_direct=prefer_direct, source="x") is True
        queued.assert_called_once_with("https://example.com", source="scr_click_x")      # it waits for the saver's exit
        # The Diagnostic build has no helper of its own (``ensure_helper_runtime`` starts nothing there): the installed
        # task is woken directly.
        assert (task.call_count, ensured.call_count) == ((1, 0) if build == "diagnostic" else (0, 1))
        native.assert_not_called()
        browser.assert_not_called()

        # Control: the same Settings link on the user's desktop opens at once, as it always has.
        monkeypatch.setattr(launcher, "is_interactive_user_desktop", lambda: True)
        assert launcher.open_url("https://example.com", prefer_direct=True, source="x") is True
        native.assert_called_once()
        assert queued.call_count == 1


@pytest.mark.parametrize("taken, flushes", [(True, True), (True, False), (False, True)])
def test_a_folder_starts_nothing_on_a_secure_desktop_and_its_path_is_copied(monkeypatch, tmp_path, taken, flushes) -> None:
    """Explorer started there shows the folder unseen and outlives the saver (R-02, measured 16 Dec). "Copied" is said
    only when the path is on the clipboard and stays there (``taken`` False: another program holds it)."""
    from core.windows import secure_url_launcher as launcher

    clipboard, flushed = [], []

    class _Clipboard:
        def setText(self, text):
            clipboard.append(text)

        def text(self):
            return clipboard[-1] if taken else "another program's"

    monkeypatch.setattr(launcher.QGuiApplication, "clipboard", staticmethod(_Clipboard))      # never the user's own

    class _Ole:
        def OleFlushClipboard(self):
            flushed.append(len(clipboard))
            return 0 if flushes else -1

    monkeypatch.setattr(launcher.ctypes, "windll", type("_Dlls", (), {"ole32": _Ole()}), raising=False)
    with patch.object(launcher.QDesktopServices, "openUrl", return_value=True) as native:
        assert launcher.open_folder(tmp_path) == ""                                         # the user's desktop
        assert (native.call_count, clipboard) == (1, [])
        assert native.call_args.args[0].toLocalFile() == tmp_path.as_posix()

        monkeypatch.setattr(launcher, "is_interactive_user_desktop", lambda: False)
        said = launcher.open_folder(tmp_path)
        assert native.call_count == 1
    assert (clipboard, flushed) == ([str(tmp_path)], [1])                                   # kept past the saver's end
    assert said == f"{launcher.FOLDER_COPIED if taken and flushes else launcher.FOLDER_NEEDS_USER_DESKTOP}\n\n{tmp_path}"


@patch("core.windows.secure_url_launcher.reddit_helper_runtime.ensure_helper_runtime", return_value=True)
@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
def test_open_url_uses_bridge_when_available(mock_bridge, _mock_ensure) -> None:
    from core.windows.secure_url_launcher import open_url

    mock_bridge.is_bridge_available.return_value = True
    mock_bridge.enqueue_url.return_value = True

    assert open_url("https://example.com") is True
    mock_bridge.enqueue_url.assert_called_once_with("https://example.com", source="scr_click_gmail")


@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=True)
def test_open_url_prefers_native_direct_launch_for_settings(mock_open, mock_bridge) -> None:
    from core.windows.secure_url_launcher import open_url

    assert open_url("https://example.com", prefer_direct=True, source="steam_settings") is True

    mock_open.assert_called_once()
    mock_bridge.is_bridge_available.assert_not_called()
    mock_bridge.enqueue_url.assert_not_called()


@patch("core.windows.secure_url_launcher.reddit_helper_runtime.ensure_helper_runtime")
@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=True)
def test_diagnostic_build_uses_direct_route_without_shared_helper(
    mock_open,
    mock_bridge,
    mock_ensure_helper,
    monkeypatch,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_diagnostic_build", lambda: True)

    assert secure_url_launcher.open_url("https://example.com", source="diagnostic") is True
    mock_open.assert_called_once()
    mock_bridge.is_bridge_available.assert_not_called()
    mock_bridge.enqueue_url.assert_not_called()
    mock_ensure_helper.assert_not_called()


@patch("core.windows.secure_url_launcher.reddit_helper_runtime.ensure_helper_runtime")
@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=False)
def test_open_url_uses_and_wakes_secure_handoff_after_direct_failure(
    mock_open,
    mock_bridge,
    mock_ensure_helper,
) -> None:
    from core.windows.secure_url_launcher import open_url

    mock_bridge.is_bridge_available.return_value = True
    mock_bridge.enqueue_url.return_value = True

    assert open_url("https://example.com", prefer_direct=True, source="steam_settings") is True

    mock_open.assert_called_once()
    mock_bridge.enqueue_url.assert_called_once_with("https://example.com", source="steam_settings")
    mock_ensure_helper.assert_called_once_with(
        source="scr_url_handoff_steam_settings",
        owner_pid=None,
        idle_exit_seconds=60,
        allow_system=True,
    )


@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
@patch("core.windows.secure_url_launcher.webbrowser.open", return_value=True)
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=False)
def test_open_url_fallback_to_browser(_mock_native, mock_webbrowser, mock_bridge) -> None:
    from core.windows.secure_url_launcher import open_url

    mock_bridge.is_bridge_available.return_value = False

    # Explicit interactive Settings route, not an ordinary saver click.
    assert open_url("https://example.com", prefer_direct=True) is True
    mock_webbrowser.assert_called_once_with("https://example.com", new=1)


@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
@patch("core.windows.secure_url_launcher.webbrowser.open")
def test_open_url_no_fallback_returns_false(mock_webbrowser, mock_bridge) -> None:
    from core.windows.secure_url_launcher import open_url

    mock_bridge.is_bridge_available.return_value = False

    assert open_url("https://example.com", fallback=False) is False
    mock_webbrowser.assert_not_called()


def test_winlogon_never_spawns_firefox_when_bridge_is_missing(monkeypatch) -> None:
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: False)
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        "Winlogon" if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=False), \
         patch.object(launcher.QDesktopServices, "openUrl") as native, \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com", fallback=True, prefer_direct=True,
                                 source="feed:feeds_custom_1") is False
        native.assert_not_called()
        browser.assert_not_called()


def test_winlogon_handoff_does_not_gate_saver_exit_on_helper_readiness(monkeypatch) -> None:
    """R-02: durable queue admission succeeds even if task wake is unconfirmed."""
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: False)
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        "Winlogon" if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=True), \
         patch.object(launcher.reddit_helper_bridge, "enqueue_url", return_value=True) as queued, \
         patch.object(launcher.reddit_helper_runtime, "ensure_helper_runtime", return_value=False) as wake, \
         patch.object(launcher.QDesktopServices, "openUrl") as native, \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com", source="reddit:reddit2") is True
        queued.assert_called_once_with("https://example.com", source="scr_click_reddit:reddit2")
        assert wake.call_args.kwargs["source"] == "scr_url_handoff_reddit:reddit2"
        assert wake.call_args.kwargs["allow_system"] is True
        native.assert_not_called()
        browser.assert_not_called()


def test_winlogon_queue_and_task_admission_succeeds_without_direct_browser(monkeypatch) -> None:
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: False)
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        "Winlogon" if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=True), \
         patch.object(launcher.reddit_helper_bridge, "enqueue_url", return_value=True), \
         patch.object(launcher.reddit_helper_runtime, "ensure_helper_runtime", return_value=True), \
         patch.object(launcher.QDesktopServices, "openUrl") as native, \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com", source="steam_store") is True
        native.assert_not_called()
        browser.assert_not_called()


def test_ordinary_saver_without_queue_fails_closed_without_browser(monkeypatch) -> None:
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: False)
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        "Console" if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=False), \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com", source="feed:feeds_custom_1") is False
        browser.assert_not_called()


@__import__("pytest").mark.parametrize("session_name", ["Winlogon", "Console"])
@__import__("pytest").mark.parametrize(
    "source",
    [
        "reddit:reddit",
        "reddit:reddit2",
        "feed:feeds_custom_1",
        "steam:steam_progress:news_article",
        "steam:friend_pulse:friend_profile",
        "gmail:message",
        "gmail:inbox",
    ],
)
def test_all_saver_external_link_families_queue_without_direct_browser(
    monkeypatch, session_name, source
) -> None:
    from core.windows import secure_url_launcher as launcher

    monkeypatch.setattr(launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(launcher, "is_diagnostic_build", lambda: False)
    monkeypatch.setattr(launcher.os, "getenv", lambda name, default="":
                        session_name if name == "SESSIONNAME" else default)
    with patch.object(launcher.reddit_helper_bridge, "is_bridge_available", return_value=True), \
         patch.object(launcher.reddit_helper_bridge, "enqueue_url", return_value=True) as queued, \
         patch.object(launcher.reddit_helper_runtime, "ensure_helper_runtime", return_value=False) as wake, \
         patch.object(launcher.QDesktopServices, "openUrl") as native, \
         patch.object(launcher.webbrowser, "open") as browser:
        assert launcher.open_url("https://example.com/article", source=source) is True
        queued.assert_called_once_with(
            "https://example.com/article", source=f"scr_click_{source}"
        )
        assert wake.call_args.kwargs["source"] == f"scr_url_handoff_{source}"
        native.assert_not_called()
        browser.assert_not_called()


@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=True)
def test_steam_target_uses_direct_protocol_for_interactive_build(
    mock_open,
    monkeypatch,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_dashboard_build", lambda: True)
    target = friend_message_target("76561198000000001")
    assert target is not None

    assert secure_url_launcher.open_steam_target(target, source="friend_pulse") is True
    assert mock_open.call_args.args[0].toString() == target.steam_url


@patch("core.windows.secure_url_launcher.open_url", return_value=True)
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl")
def test_steam_target_uses_https_helper_route_for_normal_screensaver(
    mock_open,
    mock_browser_route,
    monkeypatch,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(secure_url_launcher, "is_diagnostic_build", lambda: False)
    target = store_target(620)
    assert target is not None

    assert secure_url_launcher.open_steam_target(target, source="steam_store") is True
    mock_open.assert_not_called()
    mock_browser_route.assert_called_once_with(
        target.browser_url,
        fallback=False,
        prefer_direct=False,
        source="steam_store",
    )


@patch("core.windows.secure_url_launcher.open_url", return_value=True)
@patch("core.windows.secure_url_launcher.QDesktopServices.openUrl", return_value=False)
def test_rejected_interactive_steam_target_falls_back_to_https(
    mock_open,
    mock_browser_route,
    monkeypatch,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_dashboard_build", lambda: True)
    target = store_target(620)
    assert target is not None

    assert secure_url_launcher.open_steam_target(target, source="steam_store") is True
    mock_open.assert_called_once()
    mock_browser_route.assert_called_once_with(
        target.browser_url,
        fallback=True,
        prefer_direct=True,
        source="steam_store",
    )


@patch("core.windows.secure_url_launcher.webbrowser.open")
@patch("core.windows.secure_url_launcher.reddit_helper_bridge")
def test_normal_steam_target_fails_closed_without_secure_helper(
    mock_bridge,
    mock_webbrowser,
    monkeypatch,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_dashboard_build", lambda: False)
    monkeypatch.setattr(secure_url_launcher, "is_diagnostic_build", lambda: False)
    mock_bridge.is_bridge_available.return_value = False
    target = store_target(620)
    assert target is not None

    assert secure_url_launcher.open_steam_target(target) is False
    mock_webbrowser.assert_not_called()


@patch("core.windows.secure_url_launcher.open_url", return_value=False)
@patch(
    "core.windows.secure_url_launcher.QDesktopServices.openUrl",
    side_effect=RuntimeError("steam://friends/message/76561198000000001"),
)
def test_steam_launch_failure_log_does_not_repeat_private_target(
    _mock_open,
    _mock_browser_route,
    monkeypatch,
    caplog,
) -> None:
    from core.windows import secure_url_launcher

    monkeypatch.setattr(secure_url_launcher, "is_dashboard_build", lambda: True)
    target = friend_message_target("76561198000000001")
    assert target is not None

    assert secure_url_launcher.open_steam_target(target) is False
    assert target.steam_url not in caplog.text
    assert "76561198000000001" not in caplog.text
