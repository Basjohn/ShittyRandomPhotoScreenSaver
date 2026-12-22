# Minimize: the options (parked 14 Dec 2026, deferred until SMP needs it)

## Summary

The parked fact sheet for the Minimize overlay glyph, which is built but not drawn and deferred until the player project
needs it. It records why the built route (hiding the display windows to the tray) is unsafe, then four options (native
minimize, hide with persistent graphics, retire and rebuild, drop behind other windows) with their unknowns. It decides
nothing; the operator chooses the option.

## Index

- [Scope and status](#scope-and-status)
- [1. What was asked](#1-what-was-asked)
- [2. Why it is parked](#2-why-it-is-parked)
- [3. Why these four](#3-why-these-four)
- [4. The options](#4-the-options)
  - [A. The native minimize](#a-the-native-minimize)
  - [B. Hide, with the graphics kept for the hidden span](#b-hide-with-the-graphics-kept-for-the-hidden-span)
  - [C. Retire and rebuild](#c-retire-and-rebuild)
  - [D. Leave the topmost band (stay mapped, drop behind)](#d-leave-the-topmost-band-stay-mapped-drop-behind)
- [5. What SMP's choice needs first](#5-what-smps-choice-needs-first)

## Scope and status

Owner of Minimize's open architecture choice. The glyph is built but not drawn: `rendering/quick/overlay_controls.py`
leaves it out of every product's set, so no click reaches it. Its code stays (the engine's `_on_minimize_requested` and
`restore_from_minimized`, the tray's Restore and double click, the `minimized` pause reason). It is not in
`Current_Plan.md`. It returns when SMP needs it (operator, 14 Dec: "mark any minimize work as deferred until needed
later (SMP)"), and the operator chooses the option. This file gives the facts. It decides nothing.

Labels: [CODE] read in this repo on 14 Dec (file:line; recheck before building), [QT] Qt behaviour from Qt's source or
docs as this repo's notes record it, [AUDIT] the 14 Dec read-only audit of the built Minimize, [UNKNOWN] not
established.

## 1. What was asked

- The Dashboard draws Minimize. The tray icon's double click, or its menu's Restore, brings the windows back (operator,
  14 Dec).
- The Screensaver profiles do not draw it: selective drawing, "since SMP will want different glyph behaviour someday".
- Minimize pauses: the `minimized` reason in the one pause owner (`engine/pause_owner.py`). The Pause glyph and
  AUTO-PAUSE never clear it (`MANUAL_RESUME_REASONS`).

## 2. Why it is parked

The built version (`e3bf67a3a`) hides every display window to the tray through `DisplayManager.hide_all`. The audit
found that hiding fights the display windows' own lifecycle:

1. **The scene graph is dropped on hide.** [CODE] `rendering/quick/window.py:115-116` sets
   `setPersistentGraphics(False)` and `setPersistentSceneGraph(False)`. [QT] With both off, a hide releases the
   window's scene graph, and with it the QRhi and the swapchain
   (`Docs/Future_Work/Native_Core_N06_N07_Qt_Facts.md` A7: "a hide alone keeps the QRhi" only when both are on).
   [CODE] The readiness handler reads the invalidation as a failed start: `engine/display_manager.py:3792-3803` logs
   `[DISPLAY] Quick readiness failed` at ERROR and adds the screen to `_startup_failed_screens` for the rest of the
   generation.
2. **No containment per unit.** [AUDIT] `hide_all` and `show_all` (no product callers before this work) have no
   per-unit try. A retiring or unbound unit raises in `show_on_screen`, leaving every later unit hidden. Restore then
   clears `minimized` anyway. The existing per-unit show, `_show_display_widget`, retires a failing unit instead.
3. **The reason clears before the windows show.** [AUDIT] `show_on_screen` only queues the show (`window.py:553-579`),
   but `minimized` clears at once after it. The Visualizer's renewal, PAUSED's lift and the glow pulse therefore start
   on hidden windows.
4. **Restore over Settings.** [AUDIT] Minimize, then Settings from the tray, then Restore: the windows were hidden when
   the session opened, so they were never lowered out of the topmost band (`window.py:177-194`). They come back on top
   of the Settings dialog.
5. **A rebuild while minimized.** [AUDIT] A generation built while `minimized` holds (a topology change, a Settings
   close that rebuilds, the Diagnostic route) shows its windows still paused. Its Minimize glyph does nothing, because
   `_on_minimize_requested` returns early when the reason holds. Only the tray clears it.
6. **Plausible, unmeasured.** [AUDIT]
   - The rotation timer keeps running while minimized; displays-off stops it (`screensaver_engine.py:1055-1090`).
   - AUTO-PAUSE's `_may_run` ignores `minimized` (`engine/auto_pause.py:94-97`).
   - Minimize is drawn by product role, not by whether the tray exists.
   - Whether the native core's held frame and its textures survive a hide and show was never tested on real windows.

Items 2-5 are plumbing that any option which hides or rebuilds must get right. Item 1 is what separates the options.

## 3. Why these four

A top-level window leaves the user's view in four ways, and each option is one of them:

- The operating system's minimized state (option A).
- Unmapped, or hidden (option B, the built route, made safe).
- Destroyed and built again (option C).
- Still mapped, but below other windows (option D).

Two variants were set aside:

- **Opacity zero.** The window stays mapped, still presents frames and still takes input unless it is also made
  transparent to it.
- **A move off screen.** It fights the display's geometry owner (`show_on_screen` and the wake rebind) and still
  presents.

The facts all four share:

- [CODE] Window roles (`rendering/quick/state.py:68-81`): the Screensaver and the Dashboard splash are
  `FramelessWindowHint | SplashScreen`, and the Dashboard tool is `FramelessWindowHint | Tool`. Both add
  `WindowStaysOnTopHint` when `always_on_top` is set (the Dashboard's default). None has a taskbar entry.
- [CODE] Displays off is the existing "stop presenting but stay put" state (`rendering/quick/runtime.py:423-431`). The
  window stays visible and bound, native frame demand is suspended, and an in-flight transition snaps to its
  destination.
- [CODE] The Settings session already moves the windows out of the topmost band (R-279, `window.py:177-194`,
  `core/windows/window_band.py:44-50`). It is native only: nothing is re-created, moved or activated.
  `set_topmost(False)` puts a window at the top of the normal band, not the bottom.
- SMP's own host is a normal window, focusable, with a taskbar entry, and minimizable ([Hosts
  §8.2](ShittyMusicPlayer/Hosts.md#82-real-desktop-ui-and-pane-geometry)). SMP's Minimize may therefore belong to that
  host, not to these frameless display windows.

## 4. The options

### A. The native minimize

`showMinimized()` (Windows `SW_MINIMIZE`) on each display window, then `showNormal()` and `show_on_screen` at Restore.

- **For:**
  - [QT] As this repo's notes describe Qt's threaded render loop, a minimized window is only obscured. Rendering
    stops, and the scene graph is released only by a hide or a release call. If that holds, Restore is a re-expose:
    no rebuild, no readiness edge, and the held frame stays.
  - It is the platform's own meaning of Minimize.
  - It is the natural fit for SMP's normal host window, which has a taskbar entry.
- **Against:**
  - A minimized window with no taskbar entry is parked by Windows as a small caption bar above the taskbar, one per
    display window. The user can click that caption to restore it outside the pause owner, unless the window state
    change is wired back to it.
  - A topmost frameless window's restore has to go back through the display's geometry owner, not `showNormal`'s
    remembered rectangle.
- **Unknown:** [UNKNOWN] Whether Qt and Windows minimize a `SplashScreen` or `Tool` frameless window at all, and how
  each looks. The release-on-obscure fact is unchecked against the Qt version shipped here. First step: a test on real
  windows kept off screen (`tests/_invisible_windows`), covering the window state, the scene graph's
  invalidated signal and the readiness log.

### B. Hide, with the graphics kept for the hidden span

The built route. The windows' scene graph and graphics are made persistent while minimized (set before the hide,
cleared after the show), and the audit's items 2-5 are fixed.

- **For:**
  - [QT] With both persistent flags on, a hide keeps the QRhi, the swapchain and the scene graph (A7). There is no
    readiness edge, and Restore is a show.
  - Hiding to the tray is the usual tray idiom, with no caption left behind.
  - It is the smallest change to the built code.
- **Against:**
  - The hidden windows hold their graphics memory for as long as they are minimized.
  - Turning the flags on and off around a hide is a new state that only Minimize uses. [CODE] No doc records why the
    display windows chose non-persistent graphics; `ui/studio/surface.py:367-372` records the Studio's reason
    (release inside the hide, not in a later deletion). [CODE] R-63 tried persistent graphics, for an unrelated flash,
    with no change.
  - Every owner that reads visibility (the runtime phase, the pointer handover, the input controller, the Visualizer
    session) meets a hidden live window, which only Minimize causes.
- **Unknown:** [UNKNOWN] Whether Qt reads the flags at hide time, so that a change per hide works. Whether the native
  core's own presentation survives a hidden window's span: read the core's hold and recovery first (the rule: the
  native core owns the pixels).

### C. Retire and rebuild

Minimize retires the display generation: every window is destroyed, and the engine, the tray and the pause owner stay.
Restore builds a new generation through the path that topology changes and a rebuilding Settings close already take.

- **For:**
  - It frees the most: the windows, their swapchains, the core's per-window resources and the Visualizer helper.
  - It reuses the most-tested lifecycle path.
  - No owner ever meets a hidden live window, and item 5 (a rebuild while minimized) cannot happen.
- **Against:**
  - Restore is a full start: the first frame and the startup reveal's fade, not an instant show of the frozen frame.
  - Widget state that lives in the generation reloads. The cost is unmeasured: weather, feeds and media state.
- **Known since 22 Dec:** [CODE] the engine already runs with no display at all when no selected screen is connected:
  `DisplayManager.initialize_displays` admits the empty selection and returns 0 (`is_selection_suspended`), and
  `ScreensaverEngine.start` goes on running and waits for a topology change. Whether Minimize may enter that state on
  purpose is a design question, not an unknown.
- **Unknown:** [UNKNOWN] How long a restore takes on this machine against the startup reveal's deadline.

### D. Leave the topmost band (stay mapped, drop behind)

The windows stay mapped and paused. They leave the topmost band and go to the bottom of the z-order, and Restore
returns them.

- **For:**
  - No scene graph, swapchain or core change at all, and no readiness edge.
  - Restore is instant.
  - The band move is native only and already proven by the Settings session.
- **Against:**
  - It is not a minimize. The display windows are fullscreen per display, so at the bottom of the z-order they still
    cover the desktop itself; the user sees them wherever no other window is open.
  - `set_topmost(False)` reaches only the top of the normal band. The bottom needs a new `HWND_BOTTOM` move, and
    anything that activates a display window lifts it again.
  - The windows keep presenting what the paused scene animates.

## 5. What SMP's choice needs first

- Which product draws Minimize: the display windows (A-D apply) or only SMP's own host window (where A is ordinary).
- Whether minimizing should free memory (C), keep everything warm (A, B, D) or something between.
- Restore's speed: instant (A, B, D) against a fresh start (C).
- Whatever is chosen gets tests on real windows kept off screen, through the real `hide_all` and `show_all` or their
  replacement. The 14 Dec tests used a stand-in engine, which is why the audit's items 1-5 were invisible to them. The
  chosen option also gets the audit's items 2-5 as regression tests.
