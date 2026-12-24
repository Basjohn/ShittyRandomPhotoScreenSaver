"""Central browser launcher with an explicit secure-desktop fallback.

Normal interactive surfaces use Qt's native desktop URL route.  The existing
ProgramData helper queue is reserved for a genuine secure-desktop fallback,
where the browser cannot be opened by the current process.
"""
from __future__ import annotations

import ctypes
import os
import webbrowser
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from core import platform_paths
from core.build_profile import is_diagnostic_build
from core.logging.logger import get_logger
from core.product import current_product
from core.steam.links import SteamLinkTarget
from core.windows import reddit_helper_bridge
from core.windows import reddit_helper_runtime
from core.windows.desktop_context import is_interactive_user_desktop

logger = get_logger(__name__)

# Sign-ins that end on SRPSS's own local callback page (Steam ID, Gmail OAuth). The hand-off opens the browser only after
# this process has gone, so from the saver's desktop they could never finish.
SIGN_IN_NEEDS_USER_DESKTOP = (
    "The browser opens only after the screen saver closes, and this sign-in has to return to SRPSS. "
    "Connect from Settings on your desktop."
)
LINK_OPENS_AFTER_SAVER = "The page opens once the screen saver closes."
FOLDER_COPIED = "The folder's path is copied. Paste it into File Explorer once the screen saver closes."
FOLDER_NEEDS_USER_DESKTOP = "Open this folder in File Explorer once the screen saver closes."


def on_secure_desktop() -> bool:
    """Winlogon's or a secure screen saver's desktop, where a browser or Explorer would be stranded (R-02).

    The thread's desktop decides: ``SESSIONNAME`` can read ``Console`` there. An unknown desktop counts as secure."""
    return platform_paths.IS_WINDOWS and (
        os.getenv("SESSIONNAME", "").strip().casefold() in {"winlogon", "services"}
        or not is_interactive_user_desktop()
    )


def stays_after_link() -> bool:
    """The Dashboard and the Diagnostic build keep running when a card's link opens; the saver leaves, on Linux too. On a
    secure desktop every build leaves: there the link opens only once the app is gone."""
    return bool(current_product().stays_after_link or is_diagnostic_build()) and not on_secure_desktop()


def _runs_on_user_desktop() -> bool:
    """Return True when this process opens links itself.

    What stays does. On Linux the saver does too: it is an ordinary session application (there is no Winlogon secure
    desktop and no Windows helper).
    """

    return not platform_paths.IS_WINDOWS or stays_after_link()


def _wake_helper(source: str) -> bool:
    """Ask the installed interactive-only task to start the helper on the user's desktop."""
    if is_diagnostic_build():
        # ``ensure_helper_runtime`` starts nothing in this build, which has no helper of its own; the installed task is
        # still the only safe way to the user's desktop. That module is built into the helper: an edit there replaces
        # the helper's executable, so this case lives here.
        return bool(reddit_helper_runtime._run_helper_scheduled_task(source=f"scr_url_handoff_{source}"))
    return bool(reddit_helper_runtime.ensure_helper_runtime(
        source=f"scr_url_handoff_{source}", owner_pid=None, idle_exit_seconds=60, allow_system=True))


def open_folder(folder: Path | str) -> str:
    """Show *folder* in the file manager, or return what to tell the user instead ("" when it was opened).

    Explorer started from a secure desktop opens there unseen and outlives the saver (R-02), so nothing is started:
    the path goes to the clipboard, which the window station's desktops share."""
    path = str(folder)
    if not on_secure_desktop():
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            logger.warning("[URL-LAUNCH] The file manager rejected a folder")
        return ""
    logger.info("[URL-LAUNCH] Folder not opened on a secure desktop; its path is copied")
    try:
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(path)
        # Qt hands the text over only when it is pasted; the saver is gone by then. Read back: the flush also succeeds
        # with nothing of ours there (another program held the clipboard).
        copied = ctypes.windll.ole32.OleFlushClipboard() == 0 and clipboard.text() == path
    except Exception:
        logger.warning("[URL-LAUNCH] Folder path could not be copied", exc_info=True)
        copied = False
    return f"{FOLDER_COPIED if copied else FOLDER_NEEDS_USER_DESKTOP}\n\n{path}"


def open_steam_target(
    target: SteamLinkTarget,
    *,
    source: str = "steam",
) -> bool:
    """Prefer a Steam-client deep link interactively, otherwise open HTTPS.

    The normal screensaver cannot reliably launch into the interactive user's
    Steam process, so it hands the validated HTTPS fallback to the existing
    helper queue. Dashboard/diagnostic runs try Steam first and fall back to the
    browser when Qt rejects the protocol request.
    """

    if not isinstance(target, SteamLinkTarget):
        return False
    interactive = _runs_on_user_desktop()
    if interactive:
        try:
            if QDesktopServices.openUrl(QUrl(target.steam_url)):
                logger.info(
                    "[URL-LAUNCH] Opened Steam target directly source=%s kind=%s",
                    source,
                    target.kind,
                )
                return True
            logger.warning(
                "[URL-LAUNCH] Steam target was rejected; using browser source=%s kind=%s",
                source,
                target.kind,
            )
        except Exception as exc:
            logger.warning(
                "[URL-LAUNCH] Steam target failed; using browser source=%s kind=%s error_type=%s",
                source,
                target.kind,
                type(exc).__name__,
            )
    return open_url(
        target.browser_url,
        fallback=interactive,
        prefer_direct=interactive,
        source=source,
    )


def open_url(
    url: str,
    *,
    fallback: bool = True,
    prefer_direct: bool = False,
    source: str = "gmail",
) -> bool:
    """Open *url* directly when appropriate, otherwise use secure handoff.

    Args:
        url: The URL to open.
        fallback: If True, try ``webbrowser.open()`` after other routes fail.
        prefer_direct: Request Dashboard-style native URL launch before any queue route.
        source: Safe route label for helper diagnostics.

    Returns:
        True only after a direct user-desktop open or a queued action with an
        admitted interactive helper. A saver click fails closed when handoff
        is unavailable; it must never launch Firefox from the saver desktop.
    """
    if not url:
        return False

    user_desktop = _runs_on_user_desktop()
    # Winlogon/Services are not the user's browser desktop. A caller's
    # prefer_direct or fallback flag must never override that boundary.
    secure_desktop = on_secure_desktop()
    direct_requested = bool(not secure_desktop and (prefer_direct or user_desktop))
    if direct_requested:
        try:
            if QDesktopServices.openUrl(QUrl(url)):
                logger.info("[URL-LAUNCH] Opened directly source=%s", source)
                return True
            logger.warning("[URL-LAUNCH] Native direct URL launch was rejected source=%s", source)
        except Exception as exc:
            logger.warning(
                "[URL-LAUNCH] Native direct URL launch failed source=%s error_type=%s",
                source,
                type(exc).__name__,
            )

    # Dashboard, the separate diagnostic product and Linux are always interactive: a
    # failed direct route must not enqueue work for the Windows SCR helper,
    # which none of them owns or provisions.
    secure_handoff = not user_desktop
    if secure_handoff:
        if reddit_helper_bridge.is_bridge_available():
            # Explicitly mark saver-origin queue entries; SESSIONNAME can be
            # "Console" even when the process runs on Winlogon's desktop.
            # The helper must wait for this process to disappear before opening
            # Firefox, not merely for Explorer to exist on the user desktop.
            queue_source = source if prefer_direct and not secure_desktop else f"scr_click_{source}"
            ok = reddit_helper_bridge.enqueue_url(url, source=queue_source)
            if ok:
                try:
                    # R-02 invariant: the durable queue admission owns success.
                    # Request the existing interactive-only scheduled task, but
                    # never let helper heartbeat/readiness leak back into saver
                    # teardown. The helper waits for this saver/session boundary
                    # before opening the browser on the user's desktop.
                    if not _wake_helper(source):
                        logger.warning(
                            "[URL-LAUNCH] URL queued; scheduled helper wake was not confirmed "
                            "source=%s (handoff remains durable)", source,
                        )
                except Exception:
                    logger.warning(
                        "[URL-LAUNCH] URL queued; scheduled helper wake raised source=%s "
                        "(handoff remains durable)",
                        source,
                        exc_info=True,
                    )
                logger.info("[URL-LAUNCH] Queued secure-desktop URL handoff source=%s", source)
                return True
            else:
                logger.error("[URL-LAUNCH] Secure URL handoff enqueue failed source=%s", source)
        else:
            logger.error("[URL-LAUNCH] Secure URL handoff queue unavailable source=%s", source)
        if not (prefer_direct and not secure_desktop and fallback):
            # No webbrowser/QDesktopServices fallback on the secure desktop,
            # even if an older caller left fallback=True by default.
            return False

    if not fallback or secure_desktop:
        logger.error("[URL-LAUNCH] No safe URL route and fallback disabled source=%s", source)
        return False

    try:
        # new=1 forces a new browser window (not just a tab), which is
        # important for OAuth flows where the user needs to see both the
        # authorization page and the app simultaneously.
        if webbrowser.open(url, new=1):
            logger.info("[URL-LAUNCH] Opened via webbrowser source=%s", source)
            return True
        logger.warning("[URL-LAUNCH] webbrowser rejected URL source=%s", source)
        return False
    except Exception as exc:
        logger.error(
            "[URL-LAUNCH] webbrowser.open failed error_type=%s",
            type(exc).__name__,
        )
        return False
