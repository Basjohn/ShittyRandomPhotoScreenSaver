# R-310: The 3D Quality cards flashed windows in the taskbar at each Settings open (2026-12-19)

**Status:** fixed in `ui/tabs/scene3d_quality_card.py` (every label is the card's child from its construction).
Regression: `tests/test_settings_no_transient_windows.py` (the real dialog built with every tab, never shown: no widget
shows as a window of its own; its control proves the catcher records one). R-18's family, third mechanism.

## What was seen

The operator (19 Dec): Settings built a tiny window that flickered on and off in the taskbar, back that day or the day
before after R-18 had removed it. The frozen profile never showed it, in the dialog or in a live open from the saver;
a copy of the operator's own Dashboard profile did: ten small unowned top-level windows (`Qt6121QWindowIcon`, about
130-180 by 55-65 px), each shown for about 2 ms and hidden, just before the dialog's own window, at every open. The
operator's Dashboard profile last closed Settings on the 3D Quality tab, so the dialog built that tab at the open.

## Cause

The 3D Quality page (19 Dec, the Q-page) builds its cards with `Scene3DQualityCard`, whose title label and reason line
were made with no parent and then given `setVisible(...)` before `layout.addWidget`. A widget made visible while
unparented is a top-level window until the layout reparents it: on Windows a real window with a taskbar button. Ten per
open: each card's title (All 3D, All 3D Transitions, All 3D Visualizers and the four mode cards) and the three "All"
cards' empty reason lines.

## How it was found

`tools/settings_window_probe.py`'s recorder (a WinEvent hook) on a thread attached to `d1_run.py --private-desktop`'s
desktop, with Settings opened twice from the running saver and `--profile %APPDATA%` (copied, never edited), then an
application event filter printing the stack of each top-level Show. Before: 20 flashes in two opens; after: none (only
the display window and the dialog show).

## Lesson

Construct a widget with its parent (`QLabel(text, self)`) before any visibility call; a Show-catcher over the whole
dialog, all tabs built, guards the family better than source checks of one builder.
