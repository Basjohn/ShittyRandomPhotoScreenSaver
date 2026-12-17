# R-300: After a wake the TV was called by the other monitor's name (2026-12-17)

**Status:** fixed. Guard: `tests/test_screen_labels.py`.

## What was seen

A real sleep and wake with the saver on the TV: the saver came back with "completely different widgets" (operator). The
log showed 5 widget families before the sleep and 3 after it: the Media card and the Visualizer were gone
("Requested display 2 unavailable; visualizer suppressed"), on the same TV at the same place.

## Cause

Windows names each output (`\\.\DISPLAY1`), not each monitor. The TV leaves while the displays sleep, and this time it
came back as `DISPLAY1` and the MSI as `DISPLAY2`, the other way round from before. Qt finds its existing screens by
that name (`QWindowsScreenManager::handleScreenChanges`) and moves the old one to the monitor's new place, but its
serial, model and name are only ever read when a screen is created (`QWindowsScreen::handleChanges`, unchanged in Qt's
development branch). So the TV's screen kept the MSI's labels, and both screens said they were the MSI.

Everything that asks which monitor this is went wrong until the saver restarted: widget routes (`monitor_bindings`),
CUSTOM layouts, a display's own transition and Visualizer assignment, and whether a lost display is back. Windows swaps
the names only sometimes, so the same wake could look right the day before.

## Fix

`core/screen_labels.py` is the one reader of a screen's labels. It remembers each physical monitor's labels when Qt
reads them afresh, under Windows' name for the monitor itself (`core/windows/monitor_device.py`), and at each screen
edge gives a screen whose monitor changed the labels of the one it shows now. Nothing runs between edges.

Limit: a monitor is known from the last time Qt created a screen for it. One that Windows could not name at that moment,
or that Qt has only ever shown on another monitor's screen, keeps what Qt calls it, as before the fix.

## Lesson

A `QScreen` is an output, and its labels are a snapshot. Anything that must mean "this monitor" reads them through
`screen_labels`, never from the `QScreen`.
