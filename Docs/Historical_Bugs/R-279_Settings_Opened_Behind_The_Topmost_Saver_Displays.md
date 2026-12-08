# R-279 | Settings opened behind the topmost saver displays

**Status:** fixed 7 Dec 2026 (this entry's commit); the operator's native confirmation is pending (plan, step 7's
"Settings window: remaining checks"). Owners: `engine/settings_session.py` (`_hold_session_windows`,
`_release_session_windows`), `core/windows/window_band.py`, `ui/settings_owner.py` (`own_window`). Regression bars:
`tests/test_settings_owner_band.py`, which reads the real Win32 z-order of native windows kept off screen, and the
session state machine's band edges (`tests/test_settings_session_state_machine.py`).

## Symptom

The operator ran the saver (RUN mode, 7 Dec) and opened Settings. The displays paused and dimmed, but Settings never
came to the front, so it could not be used. Esc closed the hidden dialog and the saver resumed. The log shows the dialog
built, shown and placed on the primary screen (x=9, y=86), then closed by the Esc.

## Cause

The live Settings session (this weekend's L1 to L7 work) keeps the display windows alive and makes the dialog an owned
window of the primary display window (Qt transient parent), so it stays above it. In the saver the display windows are
topmost (`QuickWindowPolicy`: `WindowStaysOnTopHint`), and they are topmost before Settings exists.

Windows keeps an owned window above its owner only within one z-order band. The session made the dialog's native
window first (`dialog.winId()`) and set its owner afterwards. An owner set that late does not move the window into
the owner's topmost band. `raise_()` then lifts the dialog only to the top of the normal band: under every topmost
display window.

A window owned at its creation does join the band: a confirmation the dialog opens is above both. That is why only the
dialog and the Studio, the two windows owned after the fact, were exposed.

## Why it hid

- The legacy route destroyed every display window before Settings opened, so nothing was topmost then.
- The Dashboard's windows are kept on top only when `dashboard.always_on_top` is set, which it is not by default.
- Every session test ran offscreen or with stand-ins, which have no native z-order. The native window pass was held
  while Display 1 was off.

## Fix

Two parts, chosen by the operator as the option best architecturally and least likely to cause issues:

- **The session is interactive.** When it opens, the display windows kept on top leave the topmost band; when it ends
  (close, abandoned open, abort) they return. The pair is `_hold_session_windows` / `_release_session_windows`, on the
  same edges as the owner window's registration, so no end path can leave the displays lowered. The move is native
  (`core/windows/window_band.py`: `SetWindowPos` with no move, size or activation; the Qt hint stays as the window's
  home state; `QuickDisplayWindow.set_settings_session_lowered`, `DisplayManager.set_settings_session_lowered`).
  Which windows move is read from that hint, never the window's construction policy (8 Dec: the live check's hidden
  windows drop the hint and kept the policy, so the close raised them into the topmost band). The close returns
  exactly the windows the open lowered, hidden since or not: it skipped hidden windows, and Qt's show never
  restores the band (8 Dec audit).
  Settings, the Studio and what Settings opens in other programs (Gmail's Authorize browser, the About links,
  Explorer) then come over the paused displays like over any window. The taskbar may show over them while the
  session lasts.
- **An owned window follows its owner's real band.** `own_window` reads the owner's native band and, where it is
  topmost (the move refused, another platform), gives the owned window the stays-on-top hint before its native window
  exists, then makes and owns it. `engine/settings_session.py` no longer makes the native window itself.

The alternatives were weighed: leaving the displays topmost and making only Settings topmost leaves Gmail's
authorization unreachable from the saver; a hand-off at each place Settings opens another program spreads one rule
over many call sites and misses any new one.

## Proof

`tests/test_settings_owner_band.py`, with real windows kept off screen (`tests/_invisible_windows.keep_off_screen`,
shown without activation):

- With the display window lowered, a Settings-like dialog is owned in the normal band and comes above it, and another
  program's window comes above both; when the display window returns it is above that window again.
- Negative control: another program's window raised under a display window left topmost stays under it (the Gmail
  case before the fix).
- With the display window left topmost, the dialog takes the topmost band and comes above it, and a confirmation it
  opens comes above both; the Studio's window does the same.
- Negative control: the old order (native window, then the owner, no hint) leaves the dialog in the normal band, under
  the display window. This is the operator's defect, reproduced.
- A display window kept in the normal band is not moved; the manager moves every display once per edge and survives a
  failing window; outside a session nothing is owned or changed.

`tests/test_settings_session_state_machine.py`: the displays are lowered before Settings is owned and return at the
close's release, and every end path the rig drives ends with them back in the topmost band.
