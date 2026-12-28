"""Durable source-level tripwires for saver-owned external-link routing.

R-02 is easy to regress because a direct browser call can look harmless in a
normal desktop run while freezing Firefox or trapping it on Winlogon's desktop
in a real SCR session.  These checks keep saver-owned product actions behind the
single secure URL handoff and make Gmail's older direct runtime seam explicit.
"""
from __future__ import annotations

import ast
from pathlib import Path
from tests._products import DASHBOARD, SCREENSAVER, run_as

ROOT = Path(__file__).resolve().parents[1]


def _text(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_saver_external_link_families_share_one_secure_handoff_boundary() -> None:
    routes = _text("engine/link_routes.py")
    binder = _text("rendering/quick/widgets/family_binder.py")
    gmail = _text("rendering/quick/widgets/gmail.py")

    # Every card's link goes through ``engine.link_routes`` (what a click does: tests/test_card_link_routes.py). Gmail's
    # client opens a message itself; a successful handoff is reported back to the same exit.
    for route in ("reddit_open_requested", "feed_open_requested", "steam_open_requested", "gmail_open_inbox_requested",
                  "gmail_browser_opened"):
        assert f'"{route}": lambda live' in routes
    assert "GmailFamilyAdapter(" in binder
    assert "on_browser_opened=gmail_browser_opened" in binder
    assert 'self._connect("openMessageRequested", self._handle_open_message_requested)' in gmail
    assert "if opened and self._on_browser_opened is not None:" in gmail


def test_gmail_auth_from_saver_routes_to_settings_not_oauth_browser() -> None:
    binder = _text("rendering/quick/widgets/family_binder.py")
    gmail = _text("rendering/quick/widgets/gmail.py")
    targets = _text("ui/settings_launch_targets.py")

    assert 'settings_target_requested("gmail_authorization")' in binder
    assert "if self._on_auth_requested is not None:" in gmail
    assert "return bool(self._on_auth_requested())" in gmail
    assert 'target_id="gmail_authorization"' in targets
    assert 'focus_attr="gmail_authorize_btn"' in targets


def test_saver_runtime_modules_cannot_grow_direct_browser_launches() -> None:
    """Negative guard: retained/runtime code may not launch browsers itself.

    Direct browser APIs remain legitimate in explicitly interactive Settings,
    MC/diagnostic seams and the user-session helper.  They are forbidden in the
    saver-owned retained presentation and service directories where a future
    widget could otherwise silently recreate R-02.
    """

    roots = (
        ROOT / "rendering" / "quick" / "widgets",
        ROOT / "widgets",
    )
    forbidden = (
        "QDesktopServices.openUrl",
        "webbrowser.open",
        "os.startfile(",
    )
    offenders: list[str] = []
    for root in roots:
        for path in root.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if any(token in source for token in forbidden):
                offenders.append(path.relative_to(ROOT).as_posix())
    assert offenders == []


def test_secure_launcher_fails_closed_for_ordinary_saver_and_task_owns_helper() -> None:
    launcher = _text("core/windows/secure_url_launcher.py")
    runtime = _text("core/windows/reddit_helper_runtime.py")
    helper = _text("helpers/reddit_helper_worker.py")

    assert 'in {"winlogon", "services"}' in launcher
    assert 'source=f"scr_url_handoff_{source}"' in launcher
    assert "handoff remains durable" in launcher
    queued_block = launcher.split("if ok:", 1)[1].split("else:", 1)[0]
    assert "return True" in queued_block
    assert "return False" not in queued_block
    assert 'normalized.startswith(("run_session", "scr_url_handoff_"))' in runtime
    assert "_run_helper_scheduled_task(source=source)" in runtime
    # R-02 final invariant: the helper waits for the saver/session boundary and
    # only then uses the interactive user's shell to open the URL.
    assert "_session_ticket_active(session_ticket_path" in helper
    assert "os.startfile(url)" in helper


def test_feed_runtime_config_has_no_shadow_product_defaults() -> None:
    tree = ast.parse(_text("widgets/feed_runtime.py"))
    runtime = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "FeedRuntimeConfig"
    )
    fields = {
        node.target.id: node
        for node in runtime.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    assert fields["show_images"].value is None
    assert fields["view_mode"].value is None


def test_settings_opens_web_pages_only_through_the_launcher() -> None:
    """Settings opens over the saver on every desktop (16 Dec). The About page, the menu's GitHub entry and Gmail's
    sign-in called Qt or ``webbrowser`` themselves, so on the saver's own desktop they bypassed the hand-off."""
    offenders = []
    for path in [*(ROOT / "ui").rglob("*.py"), *(ROOT / "core" / "gmail").rglob("*.py")]:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(call in line for call in ("webbrowser.open", "os.startfile(", "QDesktopServices.openUrl(")):
                offenders.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
    assert offenders == []


def test_only_dashboard_and_diagnostic_keep_running_after_a_link_and_never_on_a_secure_desktop(monkeypatch) -> None:
    from core.windows import secure_url_launcher

    for on_secure, is_dashboard, is_diagnostic, stays in (
            (False, True, False, True), (False, False, True, True), (False, False, False, False),
            (True, False, True, False), (True, False, False, False)):
        monkeypatch.setattr(secure_url_launcher, "on_secure_desktop", lambda v=on_secure: v)
        run_as(monkeypatch, DASHBOARD if is_dashboard else SCREENSAVER)
        monkeypatch.setattr(secure_url_launcher, "is_diagnostic_build", lambda v=is_diagnostic: v)
        assert secure_url_launcher.stays_after_link() is stays


def test_no_test_can_open_the_users_browser(qt_app) -> None:
    import webbrowser

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    from tests import conftest

    asked = conftest._BROWSER.asked
    before = len(asked)
    assert QDesktopServices.openUrl(QUrl("https://example.test/a")) and webbrowser.open("https://example.test/b") is False
    assert asked[before:] == ["https://example.test/a", "https://example.test/b"]
