# Settings and Studio Motion: Investigation (7 Dec 2026)

Status: promoted on 7 Dec to `Current_Plan.md` step 7 (rungs 1 to 5; the decisions are at the end). This study stays
the reference for the causes, costs, files and risks. The operator's request, in their words:

1. "Is it possible to have low cost improved settings and studio summonings/creations? Currently we get a shell and
   then a flash of content, for studios this doubles because it shell->flash each time you change a visualizer mode."
   - 1.1 "Gentle project like fade out and ins for the unavoidable/same location changes, or for all of them that are
     not instant? (This basically excludes changing a tab/pill in settings but would apply to settings opening, studios
     opening, studios swapping."
   - 1.2 "Possibility of the settings window finishing off screen and having an animation where it slides into the
     position of the display it was meant to land in with a slight gently wobble of 10px extra then 10px back?"
- Cost bound: overhead while navigating, or of one preparation, must not rise by 50 % or more.
- The toggles are optional and on by default. With them off, behaviour is what it is today. They are circle checkboxes,
  probably on the Display tab under Quality, Interaction or Timing. The slide direction can be chosen, and the
  window always starts off screen.

Read with: `Docs/Guardrails.md` (Settings is Qt Widgets; the Studio is the only Qt Quick window opened from Settings;
R-270, R-278, R-279), `Docs/Reference/Visualizer_Studio.md` §1 and §4 (Lifecycle, Restore guarantee, One transition
out, Reveal re-exposes, Never hide the window from Python).

## Evidence taken

- **Field log** (`logs/screensaver.log` and `logs/screensaver_studio.log`, 7 Dec 16:09 to 16:13, operator's source
  run):
  - Settings: the open logged at 16:09:22.
  - "Settings dialog instantiated in 528.7 ms (1440.8 ms since request)". The PAUSED fade runs first, then the
    dialog is built and shown.
  - Second open: 480.6 ms (1083.4 ms since the request).
  - Studio: `open mode=extruded_bubble` 16:09:36, then `shown` and "presented ... first frame 1061 ms after open",
    then "Settings concealed" in the same second.
  - The Studio's default clip analysis finished 6691 ms after the open.
  - Exit: the retirement took 53.8 ms in total. The window was destroyed 213 ms after retirement, and Settings was
    brought forward after that.
- **Offscreen probe** (a child process with its own `QT_QPA_PLATFORM=offscreen`, the real `SettingsDialog`, a
  throwaway `SettingsManager` profile under scratch, 3 runs). Nothing was shown on any display.

  | Measure | Result |
  |---|---|
  | Construction | 248 / 282 / 314 ms |
  | `show()` | 9-54 ms |
  | First paint after `show()` | 101-110 ms |
  | Change between the first painted frame and the frame 2.6 s later (this window covers the 1500 + 150 ms background hydration and every 0 ms deferral) | 0.6 % of sampled pixels |
  | Full repaint (`grab`) at 1280x760, DPR 1 | 3.3-6.3 ms |
  | `setWindowOpacity` call, Qt side | 5-8 µs |
  | `move()` plus event processing | 20-100 µs per step |
  | Paints during 60 moves | **0** |

  The offscreen platform has no DWM, so the native cost of each call is argued below from Qt's source, not measured.
- **Monitors** (read only, `EnumDisplayMonitors`):

  | Display | Position and size | DPI | Notes |
  |---|---|---|---|
  | DISPLAY1 | 0,0 2560x1440 | 144 (150 %) | Primary. Taskbar at the bottom: work area 2560x1342 |
  | DISPLAY2 | 2560,0 3840x2160 | 144 (150 %) | To the right of DISPLAY1 |

  The only shared edge is DISPLAY1's right edge, which is DISPLAY2's left edge.
- **Qt 6 source** (`qtbase/src/plugins/platforms/windows/qwindowswindow.cpp`):
  - `setWindowOpacity`: on a frameless window with alpha that is not accelerated (Settings: `WA_TranslucentBackground`,
    raster, frameless), opacity is applied with
    `UpdateLayeredWindow(hwnd, ..., &blend{AC_SRC_OVER, 0, alpha, AC_SRC_ALPHA}, ULW_ALPHA)`. That changes only the
    blend constant: DWM recomposes the bitmap it already holds, and no Qt repaint runs. Accelerated windows (the
    Studio's Vulkan window) get `SetLayeredWindowAttributes(LWA_ALPHA)` instead.
  - `handleDpiChanged`: a window that crosses to a monitor with a different DPI gets a new geometry, and a layered
    window gets a **full repaint**.

## A. The cause of "shell then flash"

### Studio opening (the real shell)

`StudioController.open` (`ui/studio/controller.py:1639-1729`) builds the session, evaluator, bridge, window, QML
engine and shell. This took about 1 s in the field log, and the GUI thread is blocked while it runs. It then calls
`surface.show()` (`ui/studio/surface.py:333-340`). The first frame the window swaps is the **QML shell around an
empty viewport**:

- The native core builds the mode's units first and draws only once they are complete.
- `native_viewport.py:399-407` re-offers the held frame until it is drawn.
- Until then `studio.viewportStatus` is `"preparing"`, and the shell shows "Preparing the production scene…"
  (`StudioShell.qml:3462-3480`).
- That first swap is `presented` (`surface.py:420-424`). At that moment `_on_presented` conceals Settings
  (`controller.py:1817-1828`).

So the user sees Settings, then the shell with its Preparing badge, then the content when the viewport turns `live`
(`controller.py:2124-2126`). That last step is the flash.

The duration of the shell is not logged. No `live` line exists, and measuring it needs a window, which this
investigation may not open. It is roughly 20 ms to a few seconds, depending on whether the driver cache holds the
mode's pipelines (`Native_Core_P3_Decisions.md`: 3.8 s cold, 22 ms carried).

### Studio swapping (the shell doubles)

`request_mode_switch` (`controller.py:1782-1811`) does the following:

1. It settles the draft and selects the next mode's Settings page through `_mode_switcher`.
2. It calls `_retire(reveal=False)`, which queues the old window's hide and `deleteLater`
   (`surface.py:435-463`). Per the "Never hide the window from Python" rule, they run on the event loop.
3. It calls `open()` again: a **new** `QQuickWindow`, a new `QQmlEngine`, a new shell, a new native host and a new
   viewport.

The old window freezes during the ~1 s rebuild, because the GUI thread is busy. The new window then shows its own
shell and Preparing badge over it. The old window is hidden on the next event-loop turn, and the content flashes in
when it turns live. Every swap repeats the whole open, as the operator observed.

### Settings opening (no shell, a hard pop)

Settings is already **built hidden, then shown**:

- `engine/settings_session.py:491-569`: the PAUSED overlay fades in first, then `SettingsDialog(...)` is constructed
  synchronously (480-530 ms in the field), then `show()`, `raise_()` and `activateWindow()` run.
- The initial tab is built and styled in the constructor: `_restore_last_tab_selection` calls
  `_switch_tab(animate=False)` (`ui/settings_dialog.py:1878-1890`).
- Settings is a layered window. DWM does not compose it until Qt's first `UpdateLayeredWindow` flush, which is its
  first complete paint.
- The probe found the first painted frame essentially final: 0.6 % of pixels change over the next 2.6 s.

So Settings has no empty-shell frame. What the operator sees is:

1. The display dims (PAUSED fade).
2. A ~0.5 s gap while the GUI thread builds the dialog.
3. The whole window appearing at full opacity in one frame. That pop is the "flash".

The return from a Studio is a similar pop. Settings is revealed beneath the Studio, and the Studio window then
disappears in one frame (`controller.py:2776-2792`; `Visualizer_Studio.md` "One transition out").

### Cheapest fix and how much it removes

- **Studio open:**
  - Show the Studio window with its shell at opacity 0 over a transparent window colour.
  - Keep Settings visible beneath it until the viewport reports `live` (the existing `rendered` signal), or until a
    bound of 1.5 s runs out, matching the prepared reveal's bound. An inspector-only Studio, which has no viewport,
    is ready at its first frame.
  - Only then make the shell visible and conceal Settings.

  This alone removes the shell. Content and chrome appear together, and the Preparing badge is seen only past the
  bound (a cold compile). What is left is a hard cut from Settings to the Studio, which is what the fade addresses.
- **Studio swap:**
  - Do not retire the old window before the new one is ready. Stop its playback (it then requests no frames, so it
    costs nothing and DWM keeps its last picture).
  - Build the new window invisible on top. When it is live, cut or crossfade to it, then retire the old window
    through the existing queued hide.

  This removes the doubled shell. Reusing one window across modes would save the window and engine rebuild, but the
  native host, viewport and QML engine are per mode and per window today (`surface.py:96-222`), so it means
  lifecycle surgery. Not advised for the first rungs.
- **DWM cloaking** (`DWMWA_CLOAK`) is an alternative to opacity 0. It also hides an accent blur rectangle. Its
  interaction with the native Vulkan presentation (presents while cloaked) is unproven, and it needs a window to
  prove. Keep it as the fallback if the alpha route shows a blur rectangle under Glass (see B).
- **Settings:** there is nothing to fix in construction. Only a fade (B) or a slide (C) softens the pop.

**Verdict A: feasible.** For the Studio, the content-ready reveal alone removes most of the problem: the shell goes,
and only a clean cut is left. For Settings there is no shell to remove, so the improvement comes from the fade.

## B. Fades (1.1)

### Settings

Animate `QWidget.setWindowOpacity` from 0 to 1 on show in 600 ms with an ease-out (cubic) curve, and from 1 to 0
before an interactive close in 80 ms (operator decisions 4 and 5 below; the first figure here, about 180 ms, was "at
least 3x too fast").

- **Native cost.** Settings is already layered (`WA_TranslucentBackground` and frameless, `settings_dialog.py:924-930`).
  Each step is one `UpdateLayeredWindow` call that changes only the blend constant, with no Qt repaint and no new
  bitmap. Qt-side cost is 5-8 µs per call (probe).
- **Timing.** About 36 steps at the dialog's own `AnimationManager` 60 Hz timer (`core/animation/animator.py:337-339`),
  or one `QVariantAnimation`. The total GUI-thread cost per open is under 1 ms.
- **Windows' own transition.** Windows animates a top-level window with a taskbar button at its show (a quick fade and
  a short slide, about 0.2 s; the operator saw it on 7 Dec before any of ours existed). While Fade or Slide is on, set
  `DWMWA_TRANSITIONS_FORCEDISABLED` (3) on Settings and the Studio window before their first show, so ours is the only
  motion; with both off, nothing is set and today's behaviour, Windows' animation included, stays.
- **Repaints.** A paint during the fade is flushed with the same blend alpha (Qt's layered flush), so nothing pops.
- **Display windows.** They are parked and paused while Settings is open. Their presentation, cadence and vsync are
  untouched.
- **Ordering.** Show at opacity 0 through the existing `show()`, `raise_()` and `activateWindow()` sequence, then fade.
  Interaction is allowed during the fade.
- **Close.** Fade out, then run the existing close path. Close must cancel an unfinished fade-in. Geometry is still
  saved first.
- **Risk to prove on the lead's Display 1: Glass and Acrylic.** AccentPolicy blur-behind on a layered window with
  constant alpha below 255 may keep the blur at full strength while the content fades. That would leave a frosted
  rectangle that pops. If it does, apply the backdrop at the end of the fade-in and remove it at the start of the
  fade-out (`_apply_native_backdrop_theme` is one call, `settings_dialog.py:2722-2725`), or accept it under Glass.
- **Linux.**
  - `WindowPresence` already uses opacity for its soft hide (`presence.py:364-368, 410-412`). A fade must hand
    opacity over cleanly: never fade while concealed, and end at the opacity `reveal` restores.
  - X11 needs a compositor. Wayland ignores window opacity on many compositors.
  - So the fade is best effort there, never a blocker. The Windows build is unaffected.

### Studio

Use in-scene opacity, not window opacity:

- The shell root (`StudioShell.qml`) gets an opacity driven by a bridge property, with a QML `NumberAnimation` of
  600 ms in (open and swap, ease-out cubic) and 80 ms out (exit). The shell already animates opacity in many places, on
  Quick's own animation driver in the Studio window.
- The window colour is `Qt.transparent` during the fade under every theme. Today it is black under Normal
  (`surface.py:287-290, 364-370`). Alpha is already reserved before creation, and the see-through rounded corners
  prove the window's alpha reaches DWM. Restore black at the end for Normal.
- The native composite material honours inherited opacity (`native/core/src/composite.cpp:274-275`), so the preview
  fades with the chrome.
- **Cost.** A preview that is playing renders every frame anyway, so the fade adds nothing. A paused preview renders
  about 12 extra frames per fade. The Studio scene is the only one involved, and display windows are untouched.

Window opacity (`QWindow.setOpacity`) is **not advised** for the Studio. On an accelerated window it becomes
`SetLayeredWindowAttributes` on a window whose swapchain the native core presents. Layered redirection of a Vulkan
present path is unproven, and on some drivers it is slow or draws black. This touches presentation, which is where the
Guardrails demand caution.

### The three Studio transitions

| Transition | Sequence |
|---|---|
| **Open** | 1. Build and show transparent (A).<br>2. When live or at the bound, fade in over Settings (a real crossfade, because Settings is still visible beneath).<br>3. Conceal Settings at the fade's end. |
| **Swap** | 1. The old window holds its last frame.<br>2. The new window builds transparent on top.<br>3. When live, it fades in over the old one.<br>4. The old window is retired through the queued hide. |
| **Exit** | 1. Settings is revealed beneath, as today.<br>2. The shell fades out.<br>3. The existing queued hide and `bring_forward` run.<br>The existing "one transition out" order is kept. Retirement of the surface is delayed by the fade only. |

The Studio is application-modal throughout. During the 80 ms exit fade, Settings is visible but not yet active.

**Docs to change.**
- `Visualizer_Studio.md` header and §4 Lifecycle: "Settings stays visible until the Studio's FIRST presented frame"
  becomes "until the Studio's content-ready reveal ends" when the toggle is on.
- With the toggle off, today's edge is unchanged.

### Cost against the 50 % bound

| Change | Cost |
|---|---|
| Settings open | Content starts to appear at the same moment and is fully opaque 600 ms later. The open takes about 1.1-1.5 s, so full opacity comes +40-55 % later; the window takes input from its first frame, so the wait to use it does not grow. The 600 ms is the operator's (decision 5), above the 50 % bound by choice. Under 1 ms of GUI work. |
| Studio open | The first visible frame now waits for content. Full visibility comes 600 ms after live, against an open of about 1.06 s or more. No added render work. |
| Studio swap | Same as the open. The old window and its engine live longer, by "until live" plus 600 ms. |
| While navigating | Zero. Tab and pill changes are excluded, and nothing runs at rest. |

**Verdict B: feasible.**
- Settings: window opacity, with the Glass-blur check as the one visual proof.
- Studio: in-scene opacity only.

## C. The slide with a 10 px overshoot (1.2)

**Mechanics.**
- Before `show()`, set the geometry just past the chosen edge of the target display's work area, fully off that
  display, at opacity 1 (or 0 when the fade is also on).
- Animate the position to the settled rect (`_restore_geometry`, `settle_settings_rect`) in two segments:
  1. 450 ms ease-out (cubic) to 10 logical px past the target, in the direction of travel.
  2. 150 ms ease-in-out back to the target. 600 ms in all, the fade's length (decision 5; the first figures, 300 and
     120 ms, were too fast).
- Ten logical px is 15 device px at 150 %. Use explicit keyframes rather than `OutBack`, whose overshoot scales with
  the distance travelled.

**Cost.**
- Each step is a `move()`, which becomes `SetWindowPos` on a layered window. DWM moves the retained bitmap, and the
  probe saw **no repaint** during 60 moves (20-100 µs per step, Qt side).
- About 36 steps per open, so under 4 ms of GUI work in total.
- Perceived open time grows by the slide's 600 ms (+40-55 % against 1.1-1.5 s), the operator's choice (decision 5); the
  window takes input throughout.
- It runs on Settings' own timer, at about 60 Hz and not vsync-aligned. On a 144 Hz panel that can read as slight
  stepping during the fast part, which is acceptable for a gentle slide. It never touches the display windows'
  pacer.

**Neighbouring monitors.**
- The display windows cover every monitor, and Settings is above them in the normal band (R-279).
- A slide from an edge that touches another monitor would therefore pass visibly across that monitor. On the
  operator's rig that is a slide from the right onto DISPLAY1, which would cross DISPLAY2.
- Two remedies:
  1. **Free-edge rule (recommended).** Offer Left, Right, Top and Bottom. If the chosen edge of the target display
     has a neighbouring monitor, use the nearest free edge instead (in the order opposite, then the two perpendicular
     edges).
  2. If the display is enclosed on all four sides, fade only.

  On the operator's rig, DISPLAY1 offers Left, Top and Bottom, and Right falls back to Left.
- **Window region clip (not first choice).** Native `SetWindowRgn`, updated each step, would clip the window to the
  target display. Its behaviour on an `UpdateLayeredWindow` window, and its hard edge against the forged rounded
  corner, are unproven and need a window to test. Keep it as a later rung only if the operator wants exact
  directions.
- **DPI.** A path that never leaves the target display never crosses a DPI boundary. Qt's `handleDpiChanged` would
  otherwise resize the window and fully repaint it mid-slide: a size jump plus a repaint costing tens of ms. The
  free-edge rule removes the case entirely.
- **Taskbar.** A Bottom slide on DISPLAY1 passes under the bottom taskbar, which is topmost. That looks like coming
  out from behind it. Fine.
- **Wayland.** Clients cannot position top-level windows, so the slide is disabled there (fade only). On X11 the
  slide works.

**Things that must follow the target rect, not the window's current position:**
1. `_save_geometry` (`settings_dialog.py:2854-2863`). A close mid-slide must save the target rect.
2. The Studio's anchor (`initial_geometry(anchor)`, `surface.py:240-254`) for `studio:` launch targets
   (`settings_session.py:570-571`). Defer the open until the slide ends, or anchor on the target.
3. Popups centred on Settings: `_decide_no_sources_after_show` is scheduled at 0 ms in `showEvent`
   (`settings_dialog.py:2713-2715`). Defer them to the end of the motion.
4. `_settle_window_placement`, and a user drag started mid-slide: the drag cancels the slide.
5. `refocus_session` (`settings_session.py:361-364`): a raise during the slide is harmless.

**Verdict C: feasible with limits.** It works only along edges without a neighbouring monitor, with a fallback to
the nearest free edge, and not on Wayland. Exact directions on shared edges need the unproven region clip.

## D. Where the toggles belong

The operator suggested Display under Quality, Interaction or Timing. **Display → Interaction** fits best:

- That page already holds UI-behaviour switches as circle checkboxes (Interaction Mode, Widget Glow on Hover and on
  Click, `ui/tabs/display_tab.py:422-510`).
- Quality is about image resampling and the graphics backend. Timing is about the image interval.

Add one group, **"Window Motion"**, below the Interaction group on the same Interaction pill page. It is built through
`_new_section_group`, and each row through `add_aligned_row` with `setProperty("circleIndicator", True)`:

| Control | Type | Key (default) | Off = today |
|---|---|---|---|
| **Fade Settings And Studio Windows** | Circle checkbox | `ui.window_motion.fade` (True) | Instant show, conceal and swap as now |
| **Slide Settings Into Place** | Circle checkbox | `ui.window_motion.slide` (True) | Settings appears at its place |
| **Slide In From:** | `StyledComboBox`: Left, Right, Top, Bottom. Enabled only while Slide is on | `ui.window_motion.slide_from` (`"top"`, the operator, 7 Dec) | n/a |

Proposed tooltips:
- Fade: "Fades Settings and the Visualizer Studio in and out, and waits for the Studio's scene before showing it."
- Slide: "Settings slides in from off screen. An edge shared with another monitor uses the nearest free edge."

**Persistence**, following the `input.widget_glow_on_hover` pattern:
1. The canonical literal in `core/settings/default_settings.py` under `ui` (next to `settings_borderless`), plus any
   profile overrides in `default_profile_overrides.py`.
2. Readers go through `require_canonical_default`.
3. Loaded and saved in `DisplayTab._load_settings` and `_save_settings` with blocked signals, as the other rows do.

The values are read at each open, swap and close edge, so no live apply is needed. A Studio opened right after
changing the toggle uses the new value.

## E. Scope, risks, tests and effort

### Files

- `core/settings/default_settings.py`, `core/settings/default_profile_overrides.py`, and the reader in
  `core/settings/models/_core.py` or a small `core/settings/window_motion.py`.
- `ui/tabs/display_tab.py` (group and persistence).
- A new pure module, `ui/window_motion.py`: slide path keyframes, the free-edge choice from screen rects, easing. No
  Qt, so it can be unit tested.
- `ui/settings_dialog.py`: fade and slide on show and close; the target rect for geometry save, popups and the Studio
  anchor.
- `engine/settings_session.py`: the show sequence and a deferred `open_initial_studio`.
- `ui/studio/surface.py`: transparent start, a reveal signal, exit fade.
- `ui/studio/controller.py`: the content-ready edge replaces conceal at first present (toggle on); swap keeps the old
  surface until the new one is live; a `[STUDIO] live mode=… N ms after open` log line.
- `ui/studio/qml/StudioShell.qml`: root opacity and animation.
- `ui/studio/presence.py`: unchanged API. Conceal is called later.
- Docs: `Visualizer_Studio.md` (Lifecycle, header block), the Settings UI owner (`Docs/Guides/10_WIDGET_GUIDELINES.md`
  or the Settings style owner), `TestSuite.md`.

### Risks

| Risk | What has to be guarded |
|---|---|
| **Focus and activation** | Show and activate exactly as now. Fades never call `raise_` or `activateWindow`. The Studio exit keeps "bring forward after destroy" (8 Nov double-flicker rule). |
| **Z-order band (R-279)** | Ownership and band are set before the native window exists, as now. Motion changes position and opacity only. Moving off screen before `show()` must come after `own_window` (which creates the native window), never before it. |
| **Modal dialogs** | Defer popups to the motion's end. An unsaved-changes prompt at close runs before the fade-out. |
| **Studio restoring the same Settings** | Conceal and reveal keep their native `SW_HIDE` and `SW_SHOWNOACTIVATE`. During the open fade Settings stays visible, and it is concealed only once the Studio is opaque. A failure or close mid-fade must still reveal Settings (`_fail` and `close_from` already reveal when `presence.concealed`). Add "reveal is a no-op while not concealed" coverage. |
| **Two Studio windows during a swap** | Two native-hosted `QQuickWindow`s with viewports of different modes alive together. The multi-display hosts prove the core can host several windows, but this exact pairing needs a hidden-host test. The old window must stop requesting frames, and a close or failure during the swap retires both. |
| **Lifecycle hygiene (R-270, AC-10)** | Animations are owned by the dialog or bridge and cancelled at close and generation change. No raw `QTimer.singleShot` with a delay. Closures are held weakly. `tests/test_lifecycle_hygiene_guards.py` must stay green. |
| **Linux and WSL** | Decision 7 below: the Studio's reveal and fades are in-scene, so they run wherever the window has alpha (every Wayland compositor, X11 with a compositing manager; bare X11 cuts as today); Settings' fade is the window's opacity (X11 with a compositor; Wayland where honoured, else instant); the slide and its controls are Windows only. Platform branches go through `core.platform_paths`. The Windows build is untouched by Linux. |
| **Never Display 0, no presentation change** | All motion is in Settings and the Studio only. |

### Tests (behaviour, never authored values)

1. **Pure:** the slide path ends exactly on the settled rect; its peak overshoot is 10 logical px along the travel
   direction; the free-edge choice over synthetic screen layouts (a shared edge falls back, an enclosed display gives
   no slide); the start rect never intersects another screen.
2. **Real `SettingsDialog`, offscreen, nothing shown, native calls recorded:**
   - With the toggles off, the call order is identical to today's (the same recorder as
     `test_studio_exit_single_transition.py`).
   - With them on: opacity ends at 1.0; the geometry ends at the settled rect; a close mid-slide saves the target
     rect; a popup scheduled at show runs after the motion.
3. **Studio, hidden host:**
   - Settings is concealed only after `live` plus the fade.
   - The bound fires without `live`.
   - A swap keeps the old surface until the new one is live, then retires it.
   - A close or failure mid-fade reveals Settings.
   - Inspector-only modes reveal at the first frame.
4. **Defaults** come from the canonical literal, as in `test_settings_borderless.py`.
5. **Visual proof by the lead on Display 1** (not by the operator). An animated WebP of open, swap and exit under
   Normal and Glass, and the Glass-blur behaviour during a Settings fade.

### Effort, in rungs

| Rung | Content | Size |
|---|---|---|
| 1 | Keys, defaults, the Display → Interaction "Window Motion" group, persistence tests. No behaviour. | Small |
| 2 | Studio content-ready reveal and swap without the doubled shell, plus the `live` log line. This removes the shell. | Medium; the main risk |
| 3 | Studio fades: open crossfade over Settings, swap crossfade, exit fade-out. Docs §4 updated. | Small-medium |
| 4 | Settings fade-in and fade-out, Glass-blur check, Linux best effort. | Small |
| 5 | Settings slide with overshoot, free-edge rule, deferred popups, Studio anchor and geometry save on the target rect. | Medium |
| 6 | (Optional) A `SetWindowRgn` clip for exact directions on shared edges. Only if asked. | Medium, unproven |

Rungs 2 and 3 give the most benefit. Rung 2 alone fixes the "shell → flash" the operator described for the Studio.

## Operator decisions

Promoted on 7 Dec: the operator approved rungs 1 to 5 ("Yes, rungs 1-5"); `Current_Plan.md` step 7 holds the boxes.
The operator's answers (7 Dec):

1. The content-ready Studio reveal (rung 2) is always on, provided the wait is artifact-free ("Studio should always
   wait if the wait can be artifact free"). The toggles cover motion only.
2. The default slide direction is **Top** (`"top"`).
3. Shared edges use the nearest free edge. Rung 6 (the region clip) is not funded.
4. Closing has a very quick fade: 80 ms for Settings and the Studio (the Studio's exit 150 ms since the operator's
   8 Dec review: "Give Studio exit a slightly longer fade 150ms"); instant with Fade off. (The opening figure first
   given here, about 180 ms, is superseded by decision 5.)
5. Opening is slower (operator, 7 Dec, of the quick fade and slide seen on a show: "At least 3x too fast"): the fade-in
   (Settings, the Studio's open and swap) and the slide take 600 ms each and run together; the slide is 450 ms out to
   the 10 px overshoot and 150 ms back. Decided by the lead from the operator's ratio.
6. Windows' own show transition is off on Settings and the Studio while Fade or Slide is on
   (`DWMWA_TRANSITIONS_FORCEDISABLED`), so it never stacks on ours; with both off it stays, as today. Decided by the
   lead: what the operator saw on 7 Dec was Windows' animation, as none of ours was built yet.
7. Linux (the lead, 7 Dec, from the operator's "How will this work with the linux port?"): the Studio's content-ready
   reveal and its fades use the shell root's opacity over a transparent window, so they need only window alpha (every
   Wayland compositor, X11 with a compositing manager); bare X11 reveals at the first frame and cuts, as today.
   Settings' fade uses window opacity (X11 with a compositor; Wayland where the compositor honours it, else instant).
   The slide and its two controls are Windows only: Wayland clients cannot place windows, and X11 desktops animate a
   map themselves (GNOME's zoom, KDE's effects) with no portable switch, so ours would stack. The cloak and the
   transition attribute are Windows only. Proof: each branch by unit test here; WSL2 (WSLg, Wayland) at the next
   Linux boundary on the operator's yes.
