"""The one display rule of the live-check tools: nothing a tool runs ever shows on the primary screen (Display 0).

A tool that can put a window on a real screen calls this module (one line each):

* the PARENT, before it creates anything (no window, QML engine or display manager exists yet)::

      refused = live_check_display_guard.guard_visible_run(args.display, tool="tools/<name>.py")
      if refused:
          return refused

  A visible run is refused unless ``display`` names a screen that is not the primary one. The primary screen is
  asked of Qt (``QGuiApplication.primaryScreen()``), never assumed to be index 0. A run on Qt's ``offscreen`` or
  ``minimal`` platform shows nothing on any screen and stays allowed.
* the RUNNER, before a window of the tool's own (the Settings dialog) is shown: :func:`place_on_screen` moves it onto
  the named screen, or :class:`DisplayRefused` when it cannot fit there. A window the product positions itself (a
  restored ``ui.dialog_geometry`` from a profile copy, or a screen-centre default that Qt takes on the primary
  screen) is decided here, last, before its show: it is moved, never detected and closed.

The product's own ``--only-display <index>`` (``core.diagnostics.experiment_flags``) keeps every display generation,
rebuilt ones included, on that one screen: ``DisplayManager._get_allowed_screen_indices`` reads the process flag on
every build and it replaces the profile's selection, so a rebuild never re-reads the profile's displays.
"""
from __future__ import annotations

import sys

#: Exit code of a refused run (the parent) or a window that could not be placed (the runner).
EXIT_REFUSED = 8
#: Qt platforms whose windows never reach a real screen.
OFFSCREEN_PLATFORMS = ("offscreen", "minimal")

_app_keepalive = None


class DisplayRefused(Exception):
    """The run, or one window of it, must not be shown: it could land on the primary screen."""


def read_screens() -> tuple[str, list, object]:
    """``(platform name, Qt's screens, Qt's primary screen)``; creates the parent's one ``QGuiApplication`` when none
    exists (it creates no window)."""
    global _app_keepalive
    from PySide6.QtGui import QGuiApplication

    if QGuiApplication.instance() is None:
        _app_keepalive = QGuiApplication([sys.argv[0] if sys.argv else "live-check"])
    return QGuiApplication.platformName(), list(QGuiApplication.screens()), QGuiApplication.primaryScreen()


def primary_index(screens: list, primary) -> int | None:
    """The index of Qt's primary screen within ``screens`` (not assumed to be 0), or None when it is not listed."""
    for index, screen in enumerate(screens):
        if screen == primary:
            return index
    return None


def refusal_reason(display: int | None, platform: str, screens: list, primary) -> str | None:
    """Why a visible run on these screens must not start, or None. Pure: the facts are arguments."""
    if str(platform).lower() in OFFSCREEN_PLATFORMS:
        return None
    if display is None:
        return ("a visible run needs --display N naming a screen that is not the primary one (default: every display "
                "the profile selects, the primary included)")
    present = f"{len(screens)} present: 0..{len(screens) - 1}" if screens else "none present"
    if not 0 <= int(display) < len(screens):
        return f"--display {display}: no such screen ({present})"
    main = primary_index(screens, primary)
    if main is None:
        return f"--display {display}: Qt's primary screen is not among its screens, so it cannot be told apart"
    if int(display) == main:
        return f"--display {display} is the primary screen (Display 0 of the operator's desktop is never used by a tool)"
    return None


def guard_visible_run(display: int | None, *, tool: str) -> int | None:
    """The parent's gate: None when the run may start, else the exit code (the reason is printed)."""
    platform, screens, primary = read_screens()
    reason = refusal_reason(display, platform, screens, primary)
    if reason is None:
        return None
    print(f"REFUSED ({tool}): {reason}")
    return EXIT_REFUSED


def release_application() -> None:
    """Delete the application :func:`read_screens` created, when it did: the product's own bootstrap must find no
    ``QGuiApplication`` (``configure_quick_graphics`` refuses to run after one exists)."""
    global _app_keepalive
    if _app_keepalive is None:
        return
    import shiboken6

    application, _app_keepalive = _app_keepalive, None
    shiboken6.delete(application)


def guard_runner_entry(display: int | None, *, tool: str) -> int | None:
    """The hidden runner's gate (the process that goes on to build the product): the parent's rule, then no
    application is left behind for the product's bootstrap to trip over."""
    try:
        return guard_visible_run(display, tool=tool)
    finally:
        release_application()


def screen_for_display(display: int | None):
    """The runner's screen for the named display, or None on an offscreen platform without one.

    Refuses (:class:`DisplayRefused`) a missing or unknown display on a platform that has real screens."""
    platform, screens, _primary = read_screens()
    offscreen = str(platform).lower() in OFFSCREEN_PLATFORMS
    if display is None:
        if offscreen:
            return None
        raise DisplayRefused("no display named for a run on a real screen")
    if not 0 <= int(display) < len(screens):
        if offscreen:
            return None
        raise DisplayRefused(f"display {display} does not exist ({len(screens)} screens)")
    return screens[int(display)]


def place_on_screen(widget, screen):
    """Centre ``widget`` on ``screen``'s available area before its first show; returns the rectangle it was given.

    ``setGeometry`` marks the widget as placed, so Qt does not centre it again over the primary screen when it is
    shown. A widget larger than the screen's available area, or one the toolkit left outside the screen, is refused:
    it is never shown across a neighbour (the primary) either."""
    from PySide6.QtCore import QRect

    available, full = screen.availableGeometry(), screen.geometry()
    size = widget.size()
    width, height = int(size.width()), int(size.height())
    if width > available.width() or height > available.height():
        raise DisplayRefused(f"the window ({width}x{height}) does not fit the named screen's available area "
                             f"({available.width()}x{available.height()})")
    rect = QRect(available.x() + (available.width() - width) // 2, available.y() + (available.height() - height) // 2,
                 width, height)
    widget.setGeometry(rect)
    placed = widget.geometry()
    if not full.contains(placed):
        raise DisplayRefused(f"the window landed at {placed.x()},{placed.y()} {placed.width()}x{placed.height()}, "
                             f"outside the named screen")
    return placed
