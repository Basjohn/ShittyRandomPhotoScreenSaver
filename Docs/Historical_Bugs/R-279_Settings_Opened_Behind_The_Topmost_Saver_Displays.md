# R-279 | Settings opened behind the topmost saver displays

**Status:** fixed 7 Dec 2026 (this entry's commit); the operator's native confirmation is pending (plan, step 7's
"Settings window: remaining checks"). Owner: `ui/settings_owner.py` (`own_window`). Regression bar:
`tests/test_settings_owner_band.py`, which reads the real Win32 z-order of native windows kept off screen.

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

`own_window` gives the owned window its owner's stays-on-top hint before the native window exists, then makes the
window and owns it. The dialog and a Studio opened from it then join the displays' topmost band and come above them. An
owner kept in the normal band (a Dashboard not on top) adds no hint. `engine/settings_session.py` no longer makes the
native window itself.

## Proof

`tests/test_settings_owner_band.py`, with real windows kept off screen (`tests/_invisible_windows.keep_off_screen`,
shown without activation):

- A Settings-like dialog owned by a window with the saver's display policy is topmost and above it after the session's
  show and raise. A confirmation it opens is above both.
- Negative control: the old order (native window, then the owner, no hint) leaves the dialog in the normal band, under
  the display window. This is the operator's defect, reproduced.
- The Studio's window, owned before its creation, is topmost and above the display window.
- An owner in the normal band adds no hint; outside a session nothing is owned or changed.

## Left open

Windows that Settings opens outside the process are not owned: Gmail's Authorize browser, the About tab's links, the
logs and settings folders. Over the topmost saver they open under the display windows. That is the operator's call
(plan, step 7), because the alternatives change the display windows' native state.
