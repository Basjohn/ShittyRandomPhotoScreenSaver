# R-291: Settings over a Diagnostic build, or on a secure desktop, showed black instead of PAUSED

Status: [~] fixed in source 16 Dec, proven on a private desktop; a frozen build on the real locked desktop is a
Watchlist entry.

## Symptom

Operator, 15 Dec, the installed Diagnostic saver: opening Settings left a black screen with the dialog on it, where the
Dashboard shows its displays paused. Log (`logs/evidence_chest/12_15_PowerrecoverycrashSS/`, 15:51:31): "Session route
refused: Diagnostic build; existing Settings route".

## Cause

`use_session_route` (`engine/settings_session.py`) refused two cases before anything else was asked: the Diagnostic
build, and any desktop but the user's `Default`. Both then took the stop-and-restart route, which destroys every display
before it builds the dialog. The refusals were scope decisions of 5 and 6 Dec, not a technical limit: the live session
needs a running display generation and nothing else. No check had ever run off the user's desktop, so nothing showed the
black screen.

Two more defects stood behind the same assumption:

- The link launcher told a secure desktop from `SESSIONNAME` and took a Diagnostic build to be on the user's desktop
  always (R-02, "16 Dec").
- Guided Setup refused Steam and Gmail there. No reason was recorded and the operator had never asked for it.

## Fix

- The selector asks only for a live display generation, in every build and on every desktop.
- Account setup is the same on every desktop. Links take the existing hand-off on a secure one; the two sign-ins that
  must return to SRPSS's callback page say so there.
- The `[STARTUP]` line names the desktop, so the next field log says where the saver ran.

## How it is reproduced

`tools/d1_run.py --private-desktop` runs the real saver on a desktop that is not the user's, shown on no display. On the
old code its `grab` with Settings open failed with "0 live display units". On the new code, evidence
`.artifacts/evidence/display/d1_run/20261216_private_desktop_two_displays_{main,diagnostic}/`: two displays, PAUSED over
the live scene on both, the close kept the generation (`visualizer_resumed=True`) and the exit reveal completed.

Not reproduced there: the lock and unlock, Windows ending a secure saver at the unlock, a SYSTEM token and real input.

## Tests

`tests/test_settings_session_l1.py` (every build, every desktop name, and the route without a display generation),
`tests/test_secure_url_launcher.py`, `tests/test_external_link_handoff_contract.py`, `tests/test_onboarding_flow.py`,
`tests/test_private_desktop.py`. Run against the old product code, the new cases fail.
