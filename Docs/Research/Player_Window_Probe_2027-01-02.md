# The player's window, measured before it is built (2 January 2027)

Piece 0 of [the first window](../Future_Work/ShittyMusicPlayer/Hosts.md#the-first-window-in-pieces). Tool:
`tools/player_window_probe.py`. Evidence: `display/player_window/20270102_probe` (one JSON for each row). Run on the
tests' own desktop, on a machine in use, everything beside its control in the same quarter of an hour. That desktop is
not composited and has no shell and no hand: what is said here of styles, rectangles, hit tests, messages and the frames
themselves holds. Of the pace on a screen, the taskbar, and a promotion by Windows it says nothing.

## What to build

**The frameless Qt window that is given the real styles, its two questions answered by a hook** (`hooked` below). Not
`ExpandedClientAreaHint`: with it Qt and Windows disagree about the window's width, and at 100 % the Visualizer is never
drawn (1 below).

- The class sets `CAPTION`, `SYSMENU`, `THICKFRAME`, `MINIMIZEBOX` and `MAXIMIZEBOX` on a `Window | FramelessWindowHint`
  before its first show, and answers
  - `WM_NCCALCSIZE`: the whole window is client area; maximised, the border that hangs over is taken off;
  - `WM_NCHITTEST`: edges and corners, `HTMAXBUTTON` over our maximise button (Windows' snap choices hang on that
    answer), `CLIENT` elsewhere.
- Those two belong into the native core (C++). In Python they work and cost 3 to 5 microseconds a message, but Windows
  then asks Python for every message of the window, also inside its own loops. Not built and not measured in C++.
- It must know the minimised state itself: Qt goes on calling such a window exposed, and the Visualizer went on drawing
  into 237 x 39 pixels. Its place keeps the last size and the Visualizer rests.
- Full screen goes by `SetWindowPos` to `compat_native_rect`, grown by what the client area lacks. The frame style
  stays. Never `showFullScreen`: it covers the monitor exactly and takes the styles off. When the window covers the
  monitor exactly by any way, Qt calls it full screen by itself (not in `expanded`).
- From Python never `hide()`, `close()`, `screen()` (R-278, the Studio's `retire`; known before, not measured here). The
  window's native size calls went through `ctypes`, which gives the GIL up.

## 1. The two ways

| | `hooked` | `expanded` | Windows' own bar | tool window (control) |
| --- | --- | --- | --- | --- |
| Styles | all five | all five | all five | none, `TOOLWINDOW` |
| Owner | none | none | none | none |
| Taskbar, Alt+Tab, snapping, by Windows' rules | yes | yes | yes | no |
| Client area is the window | exactly | 8 px less at the sides, 8 below | no | exactly |
| Edge, corner, top | `LEFT`, `TOPLEFT`, `TOP` | side: `CLIENT`; top: `CAPTION` of a child window of Qt's | as usual | `CLIENT` |
| Maximise button | `MAXBUTTON` | not found where it was looked for | `MAXBUTTON` | `CLIENT` |
| Maximised (`SC_MAXIMIZE`) | `IsZoomed`, client = work area exactly | `IsZoomed`, client 3 px over the work area on each side | client = work area below the bar | `IsZoomed`, work area |
| Back; minimised and back | its old place | its old place | its old place | its old place |
| Draws on at 150 % | in every state | in every state | in every state | in every state |
| Draws on at 100 % | in every state | **never**: Qt says 1204 wide, Windows 1200 | in every state | in every state |

Why never: the native core takes a framebuffer that is not the logical size times the ratio for one that is still to
come (`CompositeItem::windowPixels`), and the route waits for it. That check is right; the width Qt reports is wrong.

DWM draws the frame of the first three (`DWMWA_NCRENDERING_ENABLED`), not of the tool window. Shadow and round corners
themselves need an eye.

## 2. A step of the window's edge

**The strip is real: two frames as a rule, never none.** (A second run of Extruded Bubble had one in 2 of its 12 steps.)
In each of 12 steps, in all three windows, with a light mode and with Extruded Bubble: no frame of the old size, then
**one or two frames of the new size with the card at its old one**, a strip as wide as the step at the right and below
(24 x 15 pixels), then the right picture to the last pixel. Read from the frames. Concrete Rain was not read: its street
did not become whole 13 times within the run's 110 seconds.

*Where to mend it:* when only the size has changed, the route waits for a synchronisation to learn a number it could
know: the new logical size times the same ratio (`_wait_for_framebuffer`; `composite.cpp` 934 to 947). Placing the card
for that size in the same turn of the GUI thread would make the first frame right. Proposed, not tried. It is the
displays' way, too, so their pictures are its control.

**What it holds,** milliseconds of the GUI thread in one tick of 11.1 (90 a second), median and 95 of 100:

| | At rest | The card alone sized | The window's edge, `hooked` | `expanded` | tool window |
| --- | --- | --- | --- | --- | --- |
| Light mode (Spectrum) | 0.8 to 1.2 | 11.0 (12.0) | 16.3 (19.2) | 19.4 (24.2) | 15.6 (19.4) |
| Extruded Bubble | 3.4 to 4.3 | 10.8 (15.3) | 25.8 (37.1) | 19.9 (40.7) | 26.3 (39.4) |
| Concrete Rain | 9.4 | 14.1 (28.3) | 54.5 (73.5) | 24.5 (68.1) | 56.9 (72.2) |

Windows' sizing call alone is 1.2 to 1.4 (expanded 3 to 5). The rest is waiting for the render thread: each step is
drawn two and a half times. So a step of the window's edge holds the program longer than a tick even in a light mode.
The figures contain that waiting, and frames are not presented here as on a screen. They compare the columns and are no
measure against the bar of 4 ms. Mending the strip should take frames away here as well.

## 3. Windows' own loop

- **Inside it the picture goes on:** 81 to 91 frames a second while it moves, the longest gap 17 to 50 ms, in all
  windows.
- **The half second at the press is real:** a press on a system title bar that rests stops every frame for 502 to 526
  ms, then Windows enters its loop and the frames go on.
- **Our own bar does not stand still at the press** (longest gap 13 to 19 ms). **But `startSystemMove()` brought the
  same half second with it,** 508 to 519 ms, after it was asked for. Our hand was posted messages, and the real pointer
  did not move, which Windows may look at. So whether a real hand ends that wait at once is open, and the Studio has the
  same question. `startSystemResize()` begins at once, without a wait.
- If a real hand does not end it, the bar moves the window itself (`SetWindowPos` by the pointer) and loses Windows'
  snapping by dragging, or answers `HTCAPTION` only once the hand has moved. Decide after the look below.

## 4. Full screen

| | Covers exactly | Styles kept | Qt says | Back to its place |
| --- | --- | --- | --- | --- |
| `compat_native_rect` (`[-2, -3, 2560, 1440]`) | no | yes | no state | yes |
| the exact monitor | yes | yes | full screen, by itself | yes |
| `showFullScreen` | yes | no, until the way back | full screen | yes |

All of them draw on. Nothing here can say what Windows promotes.

## For the lead, on a real screen

`show` opens a visible window, never on the main display, and has **not been run**. Press Ctrl+C or wait for its end.

- Taskbar, Alt+Tab, Win+Left, Up and Down, the snap choices over the maximise button (top right, the second of three,
  each 46 wide, not painted), shadow, corners, a taskbar that hides itself, and a real hand on the bar:
  `.venv\Scripts\python.exe tools/player_window_probe.py show --way hooked --display 1 --seconds 120` Each second it
  prints `zoomed`, `arranged` (snapped), the frames and the longest gap: a press that rests and a press that moves at
  once stand apart in `longest_gap_ms`.
- R-63, the safe rectangle: the same with `--full-screen compat --seconds 60`, and beside it, elevated,
  `.venv\Scripts\python.exe tools/gpu_present_trace.py --name python.exe --cmdline-contains player_window_probe`
- The control, `--full-screen exact`, **may flash black. Never while the operator can see the screen.**

## Not measured

Concrete Rain's strip; the Studio's own window as a control (its bare class hung in the probe, unexplained, and was
taken out; the tool window is the control); a scale that changes while the window lives; two monitors; Linux.
