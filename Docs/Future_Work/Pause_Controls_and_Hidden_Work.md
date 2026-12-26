# Pause, overlay controls and hidden work (operator, 11 Dec 2026)

## Summary

The design owner for the one pause state, what PAUSED suspends, the PAUSED indicator, the Accessibility PAUSE section
with AUTO-PAUSE, the overlay control glyphs and the widget work done under a fullscreen Visualizer. It sets out the
operator's requirements, what existed on 11 Dec, the numbered decisions, the proof and the owner as built. The plan owns
the boxes and order; Minimize was later parked.

## Index

- [Scope and status](#scope-and-status)
- [1. The operator's requirements](#1-the-operators-requirements)
- [2. What exists (11 Dec)](#2-what-exists-11-dec)
- [3. Decisions (lead, 11 Dec)](#3-decisions-lead-11-dec)
- [4. Proof](#4-proof)
- [5. The owner as built (steps 13.3 and 13.4)](#5-the-owner-as-built-steps-133-and-134)

## Scope and status

Owner of the design for: one pause state, what PAUSED suspends, the PAUSED indicator's look, the Accessibility
PAUSE section with AUTO-PAUSE, the compositor's overlay control glyphs, and the widget work done under the fullscreen
Visualizer. It is built (old plan steps 13.3 and 13.4, section 5 below); the glyphs' optional remainder is a box in
`Docs/Tasks/QoL.md`. Code facts are from a
read of 11 Dec (file:line); recheck each before you build on it.

## 1. The operator's requirements

- **PAUSED resource use.** Suspend transitions and unneeded widget work while PAUSED, or limit transitions to
  lightweight crossfades. The crossfade is preferred if the effort is comparable: it is cheaper, and it still guards
  against burn-in. Reuse the fullscreen Visualizer's existing crossfade; do not add another transition architecture.
  Unneeded widget processing is suspended as well.
- **One pause architecture.** Every pause trigger drives one pause state through one architecture. The existing
  triggers (opening Settings and the others) stay. No competing implementations per trigger.
- **Overlay control glyphs.** Four borderless text glyphs in the compositor's top-right corner: Minimize, Pause, a
  Settings cog, Exit (X). They use the thematic font and styling. They fade in very gently as the cursor approaches
  the control area and out very gently as it leaves. Glyph opacity 60 %, about 30 px each at 4K, scaled with
  resolution. They apply in every state that draws the compositor, above the relevant content, using the OSD's
  established z-order as the architectural reference, with no layering regression. Background-aware colour (dark on
  bright, light on dark) only if it costs no timers, polling or recurring work; otherwise the theme colour.
- **Theme semantics.** Glyph colour, glyph size and button styling are semantic theme properties from the start,
  defaulting to today's visual choices, not hardcoded and migrated later.
- **PAUSED indicator.** Text at 80 % opacity. A rounded white border at 80 % opacity, about 6-12 px by resolution
  (a static 4 px if resolution scaling would cost anything meaningful).
- **Accessibility, a PAUSE section.** Customise the indicator: border thickness and its scaling, border appearance,
  font, font size, colour, paused opacity. The defaults are the look above. Settings show and hide by condition.
- **AUTO-PAUSE, default OFF.** Pause after N minutes; after N minutes without input movement; when a display
  disconnects. Each trigger's controls show only when it is on. No new timers, polling or overhead; reuse existing
  mechanisms; the same pause architecture as every other trigger.
- **Hidden widget work.** Widgets keep their full workload while the fullscreen Visualizer covers them. Find and
  remove the unnecessary work, sharing the mechanism with the PAUSED work rather than adding a second state.

## 2. What exists (11 Dec)

- **Settings is the only trigger of the visible PAUSED.** `open_session` parks the Visualizer, fades PAUSED in (600
  ms, input held meanwhile), then builds the dialog (`engine/settings_session.py:479-485`;
  `engine/display_manager.py:3770-3826`, `:3879-3888`). There is no user pause and no pause hotkey (Space is media
  Play/Pause, `rendering/runtime_input.py:450`).
- **Several pause owners, not one:**
  - The Visualizer's park reasons are one composed set (`display_power`, `settings_session`, and `covered`, which
    nothing sets yet) (`widgets/spotify_visualizer/visualizer_park.py`).
  - Display power off stops the rotation timer, snaps transitions, parks the Visualizer and stops the clock ticker
    (`engine/screensaver_engine.py:1047-1079`, `rendering/quick/runtime.py:421-438`).
  - `QuickRuntimePhase.PAUSED` covers only a hidden window or a topology loss (`rendering/quick/state.py:30`).
  - The Expanded Visualizer's cover is per display (section 3).
- **Still running while Settings is PAUSED:**
  - Image rotation with its authored transitions under the dim. Nothing in the session stops the rotation timer.
  - The Clock's 1 Hz tick, refresh glyphs, pixel shift and the Halo cursor.
  - Media, which the session wakes on purpose.
  - Every provider's fetch cadence: Weather, Feeds, Reddit, Gmail, Steam.
  - The OSD.
  - Only the Visualizer's logic and capture stop.
- **The crossfade to reuse.** `DisplayManager._crossfade_only_screens` returns the covered screens (snapshot per
  batch, `display_manager.py:5587-5589`, `:6828-6853`); `_display_transition_spec` swaps the resolved spec for
  `as_crossfade()` (`:5666-5677`, `rendering/quick/transitions/request_resolution.py:87-93`). The crossfade is one
  fullscreen shader pass and rides the existing pacer demand.
- **The cover edge.** `QuickSceneController.set_ordinary_widgets_covered` (`rendering/quick/scene_controller.py:2870`)
  makes the widget lane invisible (no paint, no hits) and runs each family's cover handler through
  `OrdinaryWidgetPresentationHost.set_ordinary_widgets_covered` (`rendering/quick/widgets/host.py:677-697`).
  - Only the Clock binds a handler (`rendering/quick/widgets/clock.py:636-648`).
  - Providers, models and leases are deliberately never paused (`host.py:441-447`).
  - The 8 Nov suspension audit stopped two cadences and kept provider work running (plan 01,
    `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` around line 719-729): "Reopen
    only on measured evidence". The operator's report of 11 Dec reopens it.
  - The operator's 7 Nov "Don't really hide/disable the widgets underneath" stays binding: no retire and re-admit, the
    items stay built. What may stop is their work, never their existence.
- **The PAUSED overlay.** `settingsPausedOverlay` (`rendering/quick/qml/DisplayScene.qml:399-429`) is a root sibling
  at z 250. It is above `pixelShiftLayer` (z 5, with widgets z 10, the Visualizer z 20 and the OSD z 29/30) and
  `CustomLayoutOverlay` (z 100), and below `ContextMenu` (z 300) and `perfHud` (z 1000). It takes no input.
  - All of its styling is hardcoded: black dim 0.45, white text 0.9, Jost bold, `Text.Raised` with `#66000000`.
  - Its size is `max(24, round(height*0.07))`, with letter spacing 0.12 of that.
- **The OSD** (System Audio) is a retained widget in the foreground lane (`systemAudioOSDForegroundHost`, z 30 and its
  shadow z 29, inside `pixelShiftLayer`). It sits outside the Expanded cover (`host.py:699-705`) and below PAUSED.
  - Its fade is a QML Behavior (170 ms in, 1150 ms out, `SystemAudioOSDPresentation.qml:17-22`).
  - Its visibility is one single-shot deadline re-armed per audio event.
- **Hover without polling** is the established pattern: passive `HoverHandler` regions (Expanded Now Playing,
  `ExpandedVisualizerOverlays.qml:949-980`; the Visualizer glyph row; `HoverGlyphReveal`).
- **In the plain saver a mouse move past `MOUSE_EXIT_THRESHOLD` exits** (`runtime_input.py:578-585`). So hover
  reveals, and an idle-input trigger, only apply in interaction or Ctrl mode, during a Settings session, and in runs
  that do not exit on movement.
- **Input and topology edges.**
  - `QuickCursorController` stamps a monotonic time per move and re-arms one 2 s single-shot only once it expires
    (`rendering/quick/cursor_controller.py:189-209`). It does this only while Halo is on.
  - `screenAdded`, `screenRemoved`, `primaryScreenChanged` and `applicationStateChanged` feed one coalesced reconcile
    (`display_manager.py:651-674`, `:834-858`).
  - A window's binding loss emits `topology_loss_detected` (`window.py:941-959`).
  - The console display's off and on is `core.display_power.DisplayPowerAuthority`.
- **Theme.**
  - No semantic role exists for glyph size or button style.
  - Widget Theme has colour roles `card.*` and `context.*` (`ui/widget_theme_spec.py:157-186`), resolved through
    `rendering/quick/widgets/theme_projection.py`.
  - Glyph colours and sizes are hardcoded (`WidgetHoverEditGlyphs.qml:14-28`).
  - M4's semantic-completeness box already names "overlay controls" for typed roles seeded with today's rendered
    values (`Current_Plan.md`, M4).
- **Rules that bind this work.**
  - `Docs/Architecture/Compositor_Architecture.md`, "Future Settings pause policy": the park machinery is reused as a
    capability, but the display-power boolean is never reused as a new authority. Settings, display-off, visibility,
    covered-fullscreen and user pause reasons compose, so clearing one never unparks another.
  - The Visualizer's 90 Hz cadence, its publication and wake, the swap interval, vsync and the Quick pacer are off
    limits (`Current_Plan.md` step 8).
  - Live edits keep applying while Settings is open (SMP fully live, Dashboard live).
  - New platform-facing work ships a Linux path (`Current_Plan.md` section 0).

## 3. Decisions (lead, 11 Dec)

1. **One pause owner.** A single engine-side owner holds the composed pause reasons:
   - `settings_session`, existing.
   - `user`, the Pause glyph.
   - `auto_time`, `auto_idle` and `auto_display` (AUTO-PAUSE).
   - `minimized`, the Minimize glyph (parked 14 Dec, not drawn: `Minimize_Options.md`).

   The display-power park and the per-display `covered` state keep their own stronger or narrower effects. They
   register with the same owner, so one composition rule decides every effect.

   Every trigger enters and leaves through the owner; no trigger writes an effect itself. The Settings session's
   existing park and fade become the owner's `settings_session` reason; behaviour and timings do not change.
2. **Effects while paused (any pause reason):**
   - **Visualizer:** parked and frozen, its engine session ended; every pause's end rebuilds it (operator, 14 Dec: "Use
     6B-1 so that the visualizer is visible but frozen during pause and does not take up memory and ensure the
     visualizer always rebuilds when leaving pause"). A user pause or an auto-pause parks the owner as before 14 Dec:
     its card, glyphs, overlays and the frame the native core holds stay on screen, frozen. Its engine session ends at
     the edge (the worker's `VIS_STOP`: capture, compute lane and mapping released; in process, the engine's session
     ends with its release), so the helper process exits with its last lease (point 1's 1C). The pause's end rebuilds
     the Visualizer alone (operator: "with auto-pauses it itself only needs to rebuild"): the owner opens a fresh
     session, a new engine generation and activation id, so no frame carries audio from before the pause, through the
     session renewal its worker recovery uses, and shows it gently ("either a crossfade or a fade out and fade in. But
     gentle"): the held frame fades out on the new session's frames, then they fade in. The Settings pause parks the
     owner warm and its close rebuilds it "with everything else" (the presentation renewal replaces the owner on the
     kept helper). Withdrawn 14 Dec: the release with a still (R-290 as first built: the owner retired, a QML grab of
     the card shown in its place, every native route closed, a fresh owner admitted at the end). Reason: the grab copied
     a frame the native core already held through the CPU and back (operator: "The whole grab was a waste of time and
     architecture"), the route close rebuilt every native item at each resume, the retirement hid the card so holding it
     would have needed a card without an owner, the release started a new helper at every Settings exit, and closing the
     routes freed about 3 MB (run B); the helper and its session are what a pause frees. The native content stays loaded
     (operator, 16 Dec: dropped). Measured paused against a saver with the Visualizer off: Spectrum and Oscilloscope
     hold 6 to 17 MB more private memory and no VRAM, the Waveform Ribbon 254 and 152 MB, the four other 3D modes 253 to
     270 and about 190 MB; but the window's allocator uses 143 MB on Extruded Bubble against 85 MB on Spectrum, so a
     release could free at most about 58 MB, for a native `held` state and a rebuild of the mode at every resume. **A
     paused Visualizer with nothing on screen draws first** (16 Dec, C2): a rebuild under a pause, the displays' return
     under one, and a pause that lands during the first 1.3 s fade in. It runs until its first frame is fully shown and,
     while music plays, carries 1.2 s of analysed sound (the engine fades its reactivity in over the first second; at
     most 4 s for a silent source), then parks for the reasons it has; a resume before that leaves it running. A window
     that draws nothing and prepares nothing for 1.5 s (the prepared reveal's own bound) parks it all the same. Built
     while the displays are off it opens no session and starts no helper.
   - **Image rotation:** keeps its interval, but every transition becomes the crossfade. The imposed crossfade is
     given a frame only once its blend has moved half an 8-bit level (operator, 14 Dec: "lower their costs without
     making them jarring"; `IMPOSED_CROSSFADE_FRAME_STEP`, carried by the run's request as `frame_step` and gated in
     the native layer's `tick`). Every frame shown is within half a level of the frame the display's rate would draw,
     so it looks the same; the run's end is exact. A crossfade the operator chose keeps every frame.
     `_crossfade_only_screens` returns every selected screen while the owner is paused. A batch already running
     finishes with its authored effect, by the existing snapshot rule.
   - **Draw-only widget work:** suspended through the cover edge on every display. Each ticking or animating family
     binds a cover handler, not only the Clock. Live Settings edits still apply and render their frame.
   - **Provider fetches:** suspended while paused; one refresh at resume.
   - **One rule for hidden work (16 Dec, C4):** paused for any reason and displays off stop the same work
     (`PauseState.work_held`): the two lines above, the RSS wallpaper refresh (`engine_rss`, every 10 min) and Media's
     30 s reconcile (a watchdog over native events, which keep arriving). Each catches up once, when the last of the
     two ends and only if something fell due. Before, dark kept the providers and neither timer asked. Media's
     provider itself stays up (it feeds the Visualizer and Expanded Now Playing), and a cover alone never holds
     Media: the Visualizer over it needs Media right.
   - **PAUSED overlay:** shown for every pause reason.
   - **Display power:** keeps its existing effects (rotation stopped, transitions snapped), plus the hidden work above.
     It parks the Visualizer and ends its session with no frame held (operator, 14 Dec: nothing is drawn while the
     displays are off); a card built in the dark (a display lost and back) stands there empty as well, so both wakes
     look the same: the empty card, then the fade in; the frame on screen is presented once more, hidden, as they go
     dark (16 Dec, C7: left drawn, it stood frozen at the return and was then cut away), and the displays' return
     rebuilds it from hidden; under a pause it then parks again once its frame is shown (16 Dec, C2).
   - **Edit:** never entered while paused (operator, 14 Dec: "No Edit while paused"): the shortcut does nothing and the
     context menu offers no Edit Widget Layout. Settings' open ends an open Edit first through Edit's own Cancel. A
     pause, or the displays going off, cancels an open Edit or direct Visualizer gesture before the park (operator, 14
     Dec: "Pause cancels edit"), closing it as the teardown does (the saved layout restored), also during a Visualizer
     mode change, whose activation the pause's rebuild renews. As built (14 Dec): `DisplayManager._close_edit_for_pause`
     runs Edit's own Cancel at the paused edge and at the displays' off edge, before the Visualizer parks
     (`QuickCustomLayoutOwner.cancel(closing=True)` admits it during an activation, as the terminal `retire` does).
     Nothing is saved: a direct gesture (Alt drag or wheel, hover Rotate) is cancelled, not committed, and Fullscreen
     Edit's draft is discarded. While paused or dark, Edit and direct gestures are refused (`_layout_edit_refused`), and
     the menus are refreshed at each pause edge. Withdrawn 14 Dec: an auto-pause that left Edit open and released the
     Visualizer at Edit's end (the lead's choice; it left a warm resume on that path).
3. **The fullscreen Visualizer's cover uses the same edge** for the covered display.
   - Every family that ticks or animates binds a cover handler.
   - A provider whose only consumers are covered suspends its cadence and refreshes once when uncovered.
   - Shared providers keep their cadence for the uncovered consumers.
   - Nothing is retired; the operator's 7 Nov rule holds.
4. **Cadence untouched.** The crossfade rides the existing pacer demand. Nothing changes refresh, vsync, swap interval
   or the Visualizer's cadence. The imposed crossfade's half-level gate (decision 2) skips only frames that would look
   the same; its clock still ticks at the display's rate.
5. **The PAUSED indicator's look, by resolution.**
   - Text opacity 0.8.
   - A rounded white border at opacity 0.8. Its thickness is a QML binding on the display's height, evaluated only
     when the size changes, so the resolution form costs nothing: `clamp(round(height / 180), 6, 12)` device pixels
     (6 at 1080, 8 at 1440, 12 at 2160).
   - The radius is proportional to the label box.
   - The dim (45 %, the Paused Dim setting since 12 Dec) and Jost bold are kept.
6. **Theme roles from the start, in the Widget Theme spec, resolved like `card.*`.**
   - `overlay.control.glyph`: colour, opacity 0.6, size at 4K 30 px (vector glyphs; see below).
   - `overlay.control.button`: borderless, no fill.
   - `overlay.paused`: text colour and opacity, border colour, opacity, thickness rule and radius, font, dim.
   - Each role's default is the value above, so no theme file needs an edit.
   - M4 later carries these roles into the unified Appearance Theme with the others.
   - Precedence: the user's Accessibility PAUSE values, then the theme role, then the default.
   - Decided (lead, 14 Dec): only `overlay.control.glyph` is registered (`ui/widget_visual_roles.py`, beside
     `overlay.paused.*`), because the glyphs draw no button surface. `overlay.control.button` would colour nothing, so
     M4 seeds it when a button surface is drawn. The opacity and the 4K size are the lane's constants
     (`rendering/quick/overlay_controls.py`), with no settings key, since nothing edits them yet. The glyphs are
     vectors, not Jost text (lead, 14 Dec), because Jost has no pause, play or cog glyph (checked with
     `QRawFont.supportsCharacter`). Qt's fallback would take them from another font, and Windows can draw ⚙ and ▶ as
     colour emoji. The hover edit glyphs already draw their close and arrows as vectors. Each glyph is one `Canvas`,
     painted when its size, colour or Pause/Resume state changes, never per frame.
7. **The overlay glyph lane.**
   - It is hosted like the OSD: a retained presentation outside the Expanded cover, so it works over the fullscreen
     Visualizer.
   - Its z is above the PAUSED overlay (a root sibling at z 260, below `ContextMenu` z 300 and `perfHud` z 1000).
     This is the one departure from the OSD reference: inside `pixelShiftLayer` the PAUSED dim would cover the Pause
     glyph, which is how a user pause is resumed.
   - It is not pixel-shifted: it is faint and appears only on hover.
   - The reveal is a passive `HoverHandler` region around the corner, larger than the glyph row, with a slow opacity
     Behavior (the gentle fade). There is no timer.
   - **The glyphs:**
     - The glyph set is the product's: the display window's policy role decides it and the scene draws the list it is
       given, so SMP can give its own set later (operator, 14 Dec: "Minimize does nothing on the Screensaver profiles
       (or is not drawn ... probably selective drawing since SMP will want different glyph behaviour someday)";
       selective drawing chosen). Both products draw Pause, Settings and Exit.
     - Minimize is parked, built but not drawn (operator, 14 Dec: deferred until SMP needs it). The hide to the tray it
       was built on drops the windows' scene graph, which the readiness owner reads as a failed start. The four options,
       why they are the options, and the audit's findings are in `Minimize_Options.md`; its code stays.
     - Pause toggles the `user` reason; its glyph shows Resume while paused.
     - The cog opens Settings, which is the `settings_session` reason.
     - X exits through the existing exit path.
   - Every glyph carries a tooltip.
   - Decided (lead, 14 Dec), as built:
     - The lane is held back while the Settings session's pause holds (its window owns the session; Pause could never
       show Resume there) and during Edit (Edit's own close and Save own the corner, and a Pause would cancel the
       draft).
     - The reveal is the cards' own `HoverGlyphReveal` dwell with the hover edit glyphs' fade (700 ms in, 1200 ms out)
       and their delayed tooltip clock. Each glyph consumes its press and double click, and a click arms the shared
       pointer guard, so a widget beneath never acts on it.
     - While Edit is refused (paused, or the displays off: the manager's `_layout_edit_refused`), the hover Edit glyphs
       fade out (their own 1200 ms fade-out) and take no click: the cards' close, restore, lock and transfer arrows, the
       Visualizer's Edit glyphs and its Rotate. Each opens Edit, and Rotate commits through a direct gesture, which is
       refused with it (`_begin_quick_visualizer_gesture`), so a click there did nothing. The Studio glyph stays, since
       Studio is not Edit.
8. **Background-aware colour (optional, last).**
   - Once per image, on the existing decode path, take the mean luminance of the control region.
   - Under a Visualizer or the fullscreen cover, use the role colour.
   - No timer, no per-frame work. If the decode path cannot give it cheaply, it is omitted.
9. **AUTO-PAUSE (default OFF).**
   - One master toggle and three triggers, each with its minutes control shown only when the trigger is on.
   - Time-based triggers run on one single-shot deadline (the lead, 12 Dec, because the rotation interval reaches 3600
     s: a trigger evaluated on the rotation tick would be late by up to an hour). One single-shot `QTimer`
     (`ThreadManager.single_shot`) is armed at the nearest pending deadline, `started + auto_time` or
     `last_move + auto_idle`, only while AUTO-PAUSE and at least one time trigger are on, nothing pending has fired, the
     displays are on and Settings does not hold its pause. It is disarmed when AUTO-PAUSE or the trigger is switched
     off, at display power off (re-armed at on; a trigger that came due in the dark pauses just before the wake is
     applied, `AutoPause.settle_before_wake`, so the wake never resumes and pauses again: 16 Dec, C9), while Settings
     holds its pause (re-armed at its exit, with the idle stamp taken there) and at cleanup. There is no rotation-tick
     check: one path.
   - Idle input uses a monotonic stamp per move, the cursor controller's pattern without its Halo condition, and at the
     deadline the PC's own last activity (decision 18). A move only stamps and never re-arms; when the timer fires it
     checks, and an idle deadline that has moved on is re-armed to the new one, so the cost is at most one wake per idle
     period.
   - A display disconnection is the `screenRemoved` or topology-loss edge of the reconcile, which is Qt's own and
     works on Linux.
   - When AUTO-PAUSE is off nothing is evaluated.
   - The displays' return counts as activity where the platform has no idle time to give (Linux); where it has, its
     answer decides.
10. **Accessibility PAUSE section** (the tab's second, after Background Dimming and before Widget Pixel Shift;
    operator, 14 Dec).
    - Border: on/off; thickness with "Scale With Resolution" (on: the rule above, off: a fixed px slider); colour;
      opacity; corner radius.
    - Text: font, font size, colour.
    - Text opacity beside the border's: the two opacity controls (operator, 12 Dec: the overall Paused Opacity was "a
      silly overcomplication"). It is retired: a stored value other than 100 is multiplied into both at load and at
      import (`core/settings/legacy_setting_aliases.fold_paused_opacity`), so no profile's look jumps.
    - Paused Dim: how dark the picture goes behind PAUSED, 0-90 % (default 45 %, the dim before it was a setting;
      operator, 12 Dec). The ceiling keeps the Settings session's live edits judgeable through it.
        - Pause Glow and its strength (decision 13).
    - Move Every 10 Minutes (burn-in; decision 16): off by default (operator, 14 Dec: opt-in),
      hidden while Float is on, which moves PAUSED already. Switched off away from the centre, PAUSED makes one move
      home.
    - Float, Float Speed and Motion Trail (decision 15).
    - AUTO-PAUSE (section 3, item 9).
    - Hidden by condition (border off hides its rows; scaling on hides the fixed thickness; Float on hides Move Every 10
      Minutes).
    - Defaults are the look above. Through the spec owner (`core/settings/default_contract.py` and the Settings tab
      builders), never a hand-placed widget.
11. **Manual unpausing (operator, 12 Dec: "manual unpausing only applies to auto or manual pause never settings
    pause. Unpausing can be done with spacebar, context menu with Pause ... and the eventual glyph").**
    - What resumes: Space, the context menu's Pause row (built 22 Dec; disabled where P does nothing), the overlay Pause
      glyph and a click on PAUSED (decision 17). Each clears the `user` reason and every `auto_*` reason through the
      owner, one call.
    - What never resumes that way: `settings_session` (only the session's close clears it), `minimized`, display power
      and the per-display cover.
    - **Settings takes an earlier pause over (operator, 16 Dec, O1: "Once settings have opened it's a settings pause and
      follows that path of resume regardless of how it started").** Adding `settings_session` clears `user` and every
      `auto_*` reason in the same edge, and none of them is added while it holds (`PauseOwner.set_reason`): its close,
      or an abandoned open, is the resume. `minimized` and display power stay. The idle clock and the lost displays
      reset as at a manual resume. The stop-and-restart route (a saver with no display generation yet) clears them
      before its rebuild (`_restart_after_settings_dialog_destroyed`). Before, the reason outlived the session: PAUSED
      stayed up and the renewed Visualizer was admitted parked.
    - Space (operator, 12 Dec: "Space is media play pause but that is while unpaused"): unpaused, it is media
      Play/Pause (`rendering/runtime_input.py:450`); while a user or auto reason holds, it resumes and is consumed.
      It never starts a pause and never clears the Settings pause.
    - P (operator, 21 Dec: "add P to manual pause ... for easier pausing"): the Pause glyph's own toggle
      (`DisplayManager._toggle_user_pause`), on every product whether or not it draws the glyph. One physical press,
      never its repeat; nothing in Edit, under the context menu or while Settings holds the pause.
12. **What ends each AUTO-PAUSE reason (lead, 12 Dec, revisitable).**
    - `auto_idle` holds until a manual resume (operator, 13 Dec, revising the lead's 12 Dec rule that input movement
      ended it). Movement only stamps the idle clock; the resume clears the reason and restarts the idle clock there
      (the owner's edge, `PauseOwner.observe`), so the next idle period pauses again. Auto-Resume (decision 20) is the
      option that ends it on activity. A `user` pause beside it stays.
    - `auto_time` holds until a manual resume (decision 11); movement never clears it. Settings opening ends every
      `auto_*` reason too (decision 11).
    - `auto_display` ends when every display it fired for comes back, or at a manual resume (operator, 13 Dec, revising
      the lead's 12 Dec rule that a display coming back did not clear it; decision 19).

13. **The pause glow (operator, 12 Dec).**
    - When: one gentle pulse at each pause edge, placed around the darkening layer's fade (operator: "Glow should
      happen after the darkening fade finishes on pause path and before it does on the resume path"; "I mean the
      darkening layer fade in both cases"). Pausing, the dim and PAUSED fade in, then the pulse plays. Resuming, the
      pulse plays at full, then the dim and PAUSED fade out. Every route: the Settings open, and its exit's lift;
      Space; an auto reason; the display's return; later, the context menu and the glyph.
    - What: the PAUSED text, and its border when the border is on, swell to a soft glow in their own colour and settle
      (`PAUSED_GLOW_PULSE_MS`): plainly visible at 100 %, gentle at the default 50 %.
    - Settings: optional, ON by default (Accessibility, Pause, Indicator: Pause Glow, and Glow Strength shown only
      while the toggle is on; the stored keys keep their first names, `resume_glow_enabled` and
      `resume_glow_strength`). Off, there is no pulse and no hold: a resume fades at once.
    - One place: the display manager sequences the pulse with the fades it owns (`DisplayManager._fade_settings_paused`
      and the Settings exit's lift): the same coordinator as the fades, projected to every display's `pausedGlowFactor`.
      A resume holds its fade for the pulse. A pulse always runs to its own end, which is 0, so it never vanishes: a
      pause arriving during the hold cancels only the fade (PAUSED stays and the pulse settles), and a resume during the
      arrival's pulse holds its fade for the rest of that pulse instead of starting another. Nothing runs while held
      paused or unpaused. Known edge: a reason that clears during the exit's lift (the lift started while it held)
      resumes without a pulse. **PAUSED lifts on the Visualizer's first new frame (16 Dec, C6).** The resume starts the
      Visualizer's renewal, then the pulse; the dim and PAUSED fade out once the pulse has settled and the renewed
      session has reached the screen (`QuickDisplayVisualizerOwner.call_when_renewed`), or 3 s after the resume
      (`RESUME_LIFT_DEADLINE_MS`). Its helper takes about 1 s, so this rarely adds anything; a slow or failed one no
      longer leaves PAUSED gone over a frozen picture. With no Visualizer, or one that renews nothing, the fade runs
      after the pulse as before. Sized in device pixels, scaled with the display's height like the border.

14. **Playback and the SMP profile (operator-approved, 13 Dec).**
    - Media playback is never an effect of the pause owner, in any build and for any reason: a pause stops
      presentation work, never music. Play/Pause stays the media control (Space while unpaused, the Media card,
      media keys).
    - In the SMP profile, which has no compositor, every reason parks only the Visualizer. The player window and the
      mini player never pause, dim or stop taking input. The Visualizer's section shows a quiet paused state in its own
      rectangle instead of the PAUSED overlay, and Settings there is non-modal ([SMP Settings
      §14](ShittyMusicPlayer/Settings.md#14-the-smp-settings-tab-with-pills-operator-box-item-live-target)).
    - In the screensaver and Dashboard builds with SMP available, the overlay's Pause glyph is named "Pause Display",
      so it is not read as a music control.
15. **PAUSED Float (operator, 13 Dec: an easter egg, built "only if it will be light"; shipped `f50cb81fe`, cost
    accepted by the operator 14 Dec; reworked `75666ae20` with the paused crossfade's step
`62b4eea7c`, closed on the operator's clean overnight soak of 14 Dec: 8 h 14 min, a 6.6 h pause at a flat 5.5 % CPU
and unchanged memory, 172 paused crossfades, no errors, faults, hangs or stalls while paused).**
    - What: with Float on, PAUSED and its border drift from the centre, where they faded in, toward the screen's
      edges, ease to a stop at each edge and head back to the opposite one. The two axes move independently
      (`x = Rx * (1 + sin px) / 2`, the same for y; R is the free room on that axis), so the path wanders over the
      whole screen. Off by default.
    - Settings (Accessibility, Pause, Indicator): Float, then Float Speed 1-10 (default 3) and Motion Trail 0-10
      (default 3; 0 shows as Off and draws no trail; operator, 14 Dec), spinboxes shown only while Float is on. Live,
      with the rest of the look (`HUD_PAUSE_LOOK`).
    - Speed: the average speed on each axis is `speed * 0.3 %` of the display's height a second (operator, 14 Dec: "1
      should be half the speed"; it was 0.6 %, so every step is half what it was): on a 2160-high display 6.5 device
      px/s at 1 and 65 at 10; an edge-to-edge crossing takes about 8 min at 1 and 45 s at 10. The phase advances with
      elapsed time, so a live speed change alters the pace, never the position.
    - Trail: that many fading, blurred copies of the label and border behind PAUSED (operator, 14 Dec: "Motion Trail
      should be blurred"), each a fixed path distance behind the last, so the spacing does not depend on the speed
      (copies bunch where PAUSED slows at an edge). The distance is 20 % of the label's height up to 3 copies and packs
      tighter above (operator, 14 Dec, twice: "packed
tighter at higher numbers", "must still be tighter"): `0.2 * (3 / n)^0.8` for n copies, so 10 copies sit 7.6 % apart and
the trail is under 1.3 times as long as at 3. The copies are one image: the label and border drawn once, out of sight,
blurred once
      by a `MultiEffect` (about 20 px at 1080, scaled with the height; operator, 14 Dec: "more blurred") into one
      texture that every copy draws as a plain textured quad. The image is made again only when the look or the
      display's size changes, never per move, and exists only while a trail shows (a `Loader`; Float off or Motion Trail
      0 builds none). This is no layer under the scene's transition renderer: it sits in the PAUSED overlay, as the
      glow's effects do. The glow is not copied.
    - Fade, never vanish: a copy fades in as it leaves PAUSED and fades out when the trail shortens (the drawn count
      eases at 2 copies a second). Float switched off while PAUSED shows glides PAUSED home to the centre over 1.5 s
      while the copies fade; switched back on during the glide, PAUSED reaches the centre first and floats on from
      there. A pause that ends fades PAUSED out where it is, trail and all, and the next pause starts at the centre.
    - Cost bound (R-110): the one tick is a QML `FrameAnimation`, Qt Quick's native animation driver and the wallpaper
      transition's own pattern. It runs only while Float is on and PAUSED shows, and it pauses while the window is
      hidden or the console displays are off (`QuickRuntime.set_display_power`); the glide home and a trail fade keep it
      running only until they finish. Float's own rate is about 30 a second (operator, 14 Dec: "You can limit the fps
      for it (and only it) if you can keep it smooth"): the tick works only on every Nth frame of its own animation, so
      its moves are evenly spaced and never more than 30 a
second at any rate (operator, 14 Dec: "We should try to be smooth at any hz, smooth, slow and cheap"): `N = max(1,
ceil(rate / 30 - 0.25))` (60 Hz every 2nd frame, 144 every 5th, 165 every 6th). The rate is the animation's measured one
(`smoothFrameTime`), not the display's: Qt's animation driver can tick at another display's rate (the 60 Hz TV's ticks
follow the 165 Hz monitor's). N changes only at 37.5, 67.5, 97.5, 127.5 and 157.5 Hz, away from every common rate, so
frame-time jitter never flips it. The frames between return at once. A working tick moves PAUSED only once it has
      travelled a quarter of a 1080p pixel on either axis (the grid: `max(1, round(device height / 1080))` device
      pixels, 1 at 1080 and 1440, 2 at 2160), and then on both axes together, to its exact place: a fractional position
      the scene draws between pixels. Whole-pixel moves on each axis at its own time drew a staircase, the wobble the
      operator saw (14 Dec). Slow Float therefore draws fewer frames than 30 a second (about 16 at speed 1 on the 4K
      TV). The speed and the grid both scale with the height, so a display draws the same frames a second whatever its
      resolution. Float off adds nothing. No Python per frame, no timer, no change to the pacer, vsync or any cadence.
    - The 10-minute moves (decision 16) do not run while Float is on.
    - Measured (14 Dec, `performance/pause_float/20261214_before_s1` against `_after2_s1`, and the same at speed 10:
      hidden D1 harness, display 1 (the LG TV, 3840x2160 at 60 Hz; Qt's animation driver ticks there at the 165 Hz
      monitor's rate), frozen profile, AUTO-PAUSE at 1 min, Motion Trail 3, CPU by thread over 80-140 s after the
      reveal, each window holding two paused crossfades). At speed 1: process 23.8 to 13.6 % of a core, render thread
      13.4 to 5.4 %; Float-only time 17.0 to 16.1 frames a second; a paused crossfade 163 to 108 frames a second and 199
      to 104 render-thread ms a second. At speed 10: process 27.4 to 17.7 %, render thread 17.9 to 8.2 %; Float-only
      time 56 to 30 frames a second (63 to 37 render ms a second); a paused crossfade 163 to 107 frames a second.
      Machine-wide GPU use was 38-48 % in every run (other load; 2.2-2.8 GHz). The crossfade's remaining frames are the
      pacer's own transition demand, which mixed refresh rates keep as it is (R-86). Float's whole paused cost at Motion
      Trail 10 (14 Dec, `performance/pause_memory/20261214_float_off` against `_float_trail10`, the usage sampler over
      14 paused samples): CPU 4.5 to 8.2 %, dedicated VRAM +15 MB, main-process private memory unchanged.

16. **PAUSED moves (burn-in; operator, 13 Dec: "move to a different screen quadrant every 10 minutes or so"; opt-in,
    operator 14 Dec; landed 14 Dec, closed 16 Dec).**
    - Why: PAUSED and its border sit outside the pixel-shift layer, so a long pause (the soak's 8 h 50 min) held them in
      one place. Pixel Shift is off by default and moves 4 px at most, so tying PAUSED to it would protect nobody.
    - What: every 10 minutes while PAUSED is fully shown, PAUSED's own opacity dips out and back in (the dim stays) and
      it reappears at the next spot: the centre, then the quadrant centres top left, top right, bottom right, bottom
      left (+-25 % of the width and height from the centre, on whole device pixels), then the centre again. A PAUSED
      too large for a quadrant moves only as far as it stays inside the display, its padding in from the edge. Every
      pause starts at the centre: the spot resets once the overlay has faded out.
    - Setting: Move Every 10 Minutes (decision 10), off by default, live with the look (`HUD_PAUSE_LOOK`); hidden and
      inert while Float (decision 15) is on. Switched off, or Float switched on, away from the centre, PAUSED makes one
      move home first, and Float's tick waits for the centre, so nothing jumps.
    - Owner: the display manager, beside the glow's pulse. One single-shot deadline (`PAUSED_MOVE_INTERVAL_MS`, 10 min,
      the ThreadManager's generation-owned `single_shot`) is armed when the overlay is fully in, the move is on and
      Float is off (both read through the look's `resolve_paused_look`, the one reader of the PAUSED settings), and
      disarmed on the pause edge, the move or Float switched, the displays going off, and retirement. Dark displays get
      no moves (audit, 14 Dec: the deadline used to fire and run a move nobody could see): the power-off edge also ends
      a running move with PAUSED whole at the spot it reached, and the power-on edge arms a fresh deadline. Due, one
      move runs on the start-up reveal's coordinator (`PAUSED_MOVE_MS`, 2.4 s, no delay): opacity
      `(1 + cos 2 pi v) / 2`, the spot changed at the bottom of the dip, the next deadline armed when it ends. The scene
      takes `pausedSpot` and `pausedIndicatorOpacity` (`QuickSceneController.set_paused_spot`) and places PAUSED by its
      anchors' offsets.
    - Cost: one timer wake every 10 minutes and 2.4 s of frames per move; nothing per frame in between, no thread, no
      polling, no change to any cadence.
    - Proof: `tests/test_paused_move.py` (the spots and the clamp, the deadline's arm and disarm, the dip without a cut,
      the power-off disarm and the running move it ends, the five-move cycle, the reset, the Float handover, the opt-in,
      the tab row and order); a contact sheet of the spots over the operator's wallpapers
      (`.artifacts/evidence/pause_move/contact_sheet/`).
17. **Clicking PAUSED resumes (landed 14 Dec, closed 16 Dec).**
    - What: while a user or `auto_*` reason holds and the Settings session's does not, a left click on the PAUSED box is
      the one manual resume (decision 11), the same as Space, and the cursor over it is a pointing hand. During the
      Settings pause it does nothing. A resume by that click holds the 700 ms pointer guard, as the Pause glyph's does:
      the second press of a double click reaches nothing.
    - **Nothing passes through (16 Dec, C5; operator: clicks pass through PAUSED).** While paused, for any reason, the
      dim takes every left and middle click, double click and wheel meant for a widget beneath. What lies above it keeps
      working: the PAUSED box, the corner glyphs and the context menu (a right click still opens it). The window's own
      gestures stand down too: middle click on a link, the camera drag and pan, the Alt gestures, the click glow, the
      double click's next image. Hover stops there too (16 Dec, seen in a real run: a card under PAUSED lit up and
      offered glyphs that took no click): the shield's `pausedShieldHover` blocks every hover beneath it, so no card
      glows, reveals glyphs or changes the cursor. It ends with the pause itself, not with the dim's fade. Exit on Click
      is untouched. As built: `QuickSceneController.set_paused_shield` (from `DisplayManager`, and for a display built
      while paused) arms `pausedShield` (a MouseArea over the dim, under the box) and the window (`QuickDisplayWindow`),
      which then hands the event to Qt Quick alone, so the stacking order decides.
    - Where a click reaches it: only where clicks reach the scene at all, in interaction mode or with Ctrl held, under
      the widgets' gate (admission open, not exiting, no context menu open; the scene controller's
      `apply_input_state`). Elsewhere a click exits the saver as it always did: PAUSED is no exception to Exit on Click.
    - Owner: the display manager writes `pausedResumable` (`QuickSceneController.set_paused_resumable`) when the answer
      changes (a reason change; a display power edge writes nothing), and a display built later reads it in its PAUSED
      look's apply. The PAUSED box (`pausedIndicator`, so it follows Float and the moves) carries the widgets'
      `HoverHandler` and a `TapHandler` with an exclusive grab (the click goes no further); the overlay takes input only
      while a click resumes or the shield is up. That `HoverHandler` sets a native cursor shape and nothing reads its
      hover or position, so it is the one the display scene's cursor contract admits
      (`test_cursor_halo_uses_native_cursor_and_cached_semantic_input`, which `e1200ce15` left red until 14 Dec). The
      tap emits the scene's `pausedResumeClicked`, routed through `live_unit_route` to `_route_paused_click`, which asks
      again and checks the owner's `manually_resumable` (a late click changes nothing).
    - Cost: nothing per frame; one property write per display when the answer changes.
    - Proof: `tests/test_paused_click_resume.py`: who may resume, the write on change only, the route, the input gate,
      the QML structure; a real QTest click on the scene's own handler text in a window shown through
      `keep_off_screen` (never on screen; a never-shown display window and the native hidden host deliver no pointer
      input); the scene's signal through the real manager (a user and an auto pause resume, the Settings pause
      stays); the shield and the wake: `tests/test_waking_input.py`, every Qt key's exit answer included.
    - **The input that wakes the displays only wakes them (16 Dec, C5).** The first key or click that arrives while they
      are off, and any within 700 ms of it or of their return, does nothing else: the waking Space neither resumes nor
      plays, and in interaction mode (or with Ctrl) the waking click, double click or wheel reaches nothing. Windows may
      deliver it before or after it says the displays are on, so both sides are covered; only the first one of a dark
      spell is taken, so a display state that is wrong never blocks input. Nobody sees a button in the dark, so a wake
      by moving the mouse takes no later click. What exits still exits: Escape, and outside interaction mode any key
      that is no shortcut, a click and a move. `rendering/runtime_input.py` (`note_display_power`, from the engine's
      edge; `waking_input`). Until 17 Dec a control in the scene still heard the click (R-299); the scene's
      `takenInputShield` now takes it, and every press inside the 700 ms pointer guard (the second one of a double click
      on PAUSED or on a corner glyph).

18. **Idle counts activity anywhere on the PC (landed 14 Dec, closed 16 Dec).**
    - Why: the idle clock saw only movement over the saver's own windows, so a person working on another display, or
      playing with a controller, was idle to SRPSS.
    - What: at the idle deadline (decision 9), and only then, the platform says how long the user has been idle
      (`core.user_activity.system_idle_seconds`). On Windows that is the session's last keyboard or mouse input
      (`GetLastInputInfo`), or none while any app holds the display on (the display flag of
      `CallNtPowerInformation(SystemExecutionState)`; games and video players hold it, which covers controller play).
      Newer activity moves the idle stamp and the deadline re-arms from it. The saver-window movement stamp stays: the
      newer of the two counts.
    - SRPSS never holds a display request itself (a static test guards it); `tools/visualizer_live_check.py` and
      `tools/display_control.py` do, so runs under them never idle-pause.
    - Other platforms: an explicit inert path (no answer), keeping the saver-window stamp until they get their own probe
      (Current_Plan, Linux compatibility).
    - Cost: two system calls (about 10 us) per idle deadline; nothing runs between deadlines.
    - Proof: `tests/test_auto_pause.py` with an injected probe (activity elsewhere moves the deadline, a held display
      keeps it moving, no answer keeps the stamp, a failing probe changes nothing, no probe call before the deadline),
      the Windows probe itself (a held display reads as active) and the static guard.


19. **Display loss: selected displays only, a grace for a power-on, and the same display's return (the return is the
    operator's, 13 Dec; landed 14 Dec, closed 16 Dec).**
    - Why: the soak's display losses were the TV's power-on handshake (a removal and return 3-6 s apart) and an
      unselected monitor's power-off (the MSI at 05:12, which paused the TV for 8 h 50 min).
    - Which displays: only one SRPSS is shown on, matched by the stable screen key the CUSTOM layout binds to
      (`get_screen_signature`; serial-backed where the monitor reports a serial), less its geometry
      (`screen_presence_key`): a monitor without a serial carries its position in that key to tell identical monitors
      apart in a saved layout, but for "is it here" a display the desktop moved is the same display (audit, 14 Dec: a
      survivor shifted by another's loss read as lost, and a display back at another position never cleared the pause).
      The display manager emits `display_lost(key)` on `screenRemoved` for a live display's screen and on the
      reconcile's count loss for each live display whose screen is gone. An unselected display's change emits nothing,
      and since 16 Dec rebuilds nothing either (`Docs/Contracts.md`, "Runtime replacement and monitor topology").
    - Grace: a loss arms one single-shot grace (`DISPLAY_LOSS_GRACE_S`, 15 s, on AUTO-PAUSE's scheduler). At its end
      AUTO-PAUSE looks once at the screen list: a lost display that is back gives no pause; one still gone sets
      `auto_display`. In the dark nothing is judged (16 Dec, C10): a sleeping monitor may leave the screen list, so a
      loss there, or a grace the dark cuts short, starts its grace at the displays' return. The rebuild a loss brings
      still happens in the dark: it is unseen there, and one put off would run in front of the user at the wake.
    - Return: at every settled topology change (`monitors_changed`) and each generation's ready edge (a display back
      during a rebuild is in the new generation's first screen list), AUTO-PAUSE looks again. When every display it
      fired for is back, `auto_display` clears, with the resume glow (decision 13), and a pending grace ends. A
      different display does nothing; other reasons stay. Since 17 Dec the clear waits for decision 20's settle. A
      manual resume, Settings taking the pause over, or the trigger switched off, forgets the lost displays; a grace
      that ends while Settings holds gives no pause.
    - Cost: nothing between edges; one screen-list read per edge, and only while a loss is pending or held.
    - Proof: `tests/test_auto_pause.py`: the manager's edges (a selected display's removal and count loss emit its key,
      an unselected one's nothing), the grace (back within it: no pause; past it: the pause), the return (the same
      display clears it, a different one does not, a user pause stays), the forgetting at a manual resume and the
      trigger's switch-off, the ready edge.

20. **Auto-Resume (operator, 17 Dec): the counters to AUTO-PAUSE, off by default.**
    - What ends: any pause held by `auto_*` reasons alone. "A non-manual or settings pause is just a pause", so either
      counter ends one that any trigger began. While a `user`, `settings_session` or `minimized` reason also holds,
      neither does anything: "Auto-Resume cannot break a settings pause or Manual Pause!"
    - How: the manual resume itself (`PauseOwner.manual_resume`, decision 11), as if Pause had been clicked: the same
      one edge, the renewed Visualizer, the glow and the lift. The idle clock restarts there.
    - **On Activity** ("cheap without timers or polling, without increasing the cost of our paused environment
      noticeably"): mouse or keyboard use anywhere on the PC, as the idle pause counts it (decision 18). While such a
      pause holds, and only then, Windows tells one message-only window that input arrived (Raw Input,
      `core/windows/input_activity.py`). The first message ends the registration and the resume follows. With nobody
      there no message comes, so the paused saver does nothing more than before. What was typed or where the mouse went
      is never read. A pause's first 1.5 s (`ACTIVITY_RESUME_DELAY_S`) count nothing, so one that begins under a moving
      hand is seen before it ends.
    - The input that resumed does nothing else: for 0.7 s a key, and for 1.5 s a click or wheel, reaches nothing
      (`runtime_input.note_auto_resume`, beside the waking input's guard). The guard is up the moment the input is
      taken: the same input can reach the saver's window before the resume runs. Without it a Space would resume and
      then play, and a click on the Pause glyph would resume and then pause (as the first real click did: R-299). What
      exits still exits.
    - **On Display Wake:** the displays' power coming back, or a lost display returning (decision 19's presence rule,
      now also followed while Pause When A Display Disconnects is off). The first one back is enough, as at a wake, so a
      monitor gone for good never holds the others up; without Auto-Resume every lost one must be back. What came due in
      the dark never pauses: the time trigger is spent and the idle clock restarts (`AutoPause.settle_before_wake`).
    - **The settle (operator, 17 Dec: "a display wake resume should have say a ~5 second buffer before firing the proper
      resume path without a poll or timer because wakes take time to settle in windows").** The displays come back to
      PAUSED, and it stays for 5 s (`WAKE_SETTLE_MS`) before the resume route runs. Windows may still drop and return a
      display in that time: a new display generation, or another return, begins the 5 s again, and a returned display
      lost again is no return. Input in the dark, or in the settle, is the hand that woke the displays: it resumes
      nothing by itself, and after the settle it counts as the activity On Activity waits for. A click on PAUSED or the
      Resume glyph, and Space, resume at once as always.
    - How the settle waits: the resume's own animation owner holds its gate (`DisplayManager.begin_wake_settle`,
      `QuickStartupRevealCoordinator`): one finite `QPauseAnimation`, so no timer, no poll and no tick. It belongs to
      the display generation and ends with it; the next one's ready edge begins it again.
    - Without Auto-Resume a display that comes back still ends the pause its own loss began (decision 19), after the
      same settle.
    - Settings: the bucket sits in the Auto-Pause bucket and shows only while Enable Auto-Pause is on. Enable
      Auto-Resume is off by default; its two switches are on, so one click gives both.
    - Limit: Windows tells nobody about input while a program running as administrator is in front. Moving over the
      saver still counts then (`AutoPause.note_move`).
    - Other platforms: no PC-wide input source yet, so On Activity goes by movement over the saver, exactly as their
      idle pause does. On GNOME, Mutter's `IdleMonitor.AddUserActiveWatch` is the event to use when Linux gets its own.
      On Display Wake follows the display-power backend.
    - Proof: `tests/test_auto_resume.py` (the rule on an injected clock, random event orders, the guard, the settle, the
      live display manager, the real registration and its one message), `tests/test_accessibility_pause_section.py`,
      `tests/test_waking_input.py` (the spent click on a real scene), `tests/test_screen_labels.py`. Real runs on
      Display 1, 17 Dec (`.artifacts/evidence/display/d1_run/20261217_auto_resume_*`): an idle pause ended by a real
      mouse move on the other monitor, by a key in another program, by a click on the Pause glyph and by Space, each
      doing nothing else; a manual pause kept through both; a real sleep and wake, resumed 5.0 s after the displays came
      back; the TV lost for 18 s and returned under the MSI's name, recognised, all 5 widget families back. On a private
      desktop, as the secure screen saver runs (`20261217_private_*`, the displays' state simulated): a wake under open
      Settings left its pause alone, and Auto-Resume switched on there ended the next automatic pause 5 s after its
      wake. The watch costs nothing measurable: over the same first 24 s of a pause the saver used 5.5 % of a core
      without it and 5.3 % with it, 648 and 649 thread switches a second.

21. **The Screensaver over the Dashboard (operator, 23 Dec):** "we only ever want one visualizer and one audio core
    going at once. If the screensaver overlaps with the dashboard, the dashboard enters our pause mode." `[~]`
    - A seventh reason, `screensaver` (`PAUSE_SAVER`), held exactly while a saver runs (`core/running_apps.py`; [the
      contract](../Contracts.md)). It is none of the manual ones: Space, P, a click on PAUSED and Auto-Resume leave it,
      the menu's Pause row is off and the overlay glyphs are held back, as under Settings. A pause of the user's own
      under it can be taken back, and a new one cannot be added, so none is left behind that nobody saw.
    - What it does is a pause's: an open Edit is cancelled unsaved (decision 2), the Visualizer's session ends, widgets
      wait. An idle pause that fell due meanwhile stays when the saver has gone, and Auto-Resume ends it at the next
      input.
    - A saver that fails to start takes its sign down before its message, so the Dashboard does not wait behind it or
      behind the Settings that follow.
    - Not done: a real saver with a password, and a Dashboard started as administrator beside a normal saver.

22. **Idle or Pause: what a Visualizer does while nothing plays (operator, 26 Dec):** "an option [...] between behaviour
    of Visualizers when not playing audio: Idle or Pause. Idle is our current path and Pause is what SMP will use when
    it has its settings open [...] The important part is checking recovery follows the same as a normal pause. And a
    purely paused visualizer will just dim and freeze, fade out and fade in on restart. No need for PAUSED text in the
    card." `[~]` Built 26 Dec; the operator has not seen it yet.
    - **One more park reason, no second pause.** `nothing_plays` is in `PARK_REASONS` and `SESSION_ENDING_PARK_REASONS`
      (`widgets/spotify_visualizer/visualizer_park.py`): the last frame stays, the session ends, and the last reason's
      end goes through `_renew_session`, as after a pause. The pause owner (`engine/pause_owner.py`) hears nothing of
      it: the slideshow, the widgets, Space, the menu and AUTO-PAUSE go on.
    - **Who sets it.** Media stays the one owner of "plays" (`MediaPlaybackLease` to `set_playing`). Two seconds of
      silence (`NOTHING_PLAYS_HOLD_MS`) add the reason and playing takes it away at once; one single-shot runs during
      those two seconds and nothing else. Measured in 41 logs: of 111 changes of song none reported a silence between
      the two, and the shortest stop within a song was 1.0 s.
    - **It composes.** With PAUSED, Settings or dark displays present as well, ending one never wakes it while another
      stands.
    - **The look belongs to the Visualizer** (`set_visualizer_quiet`, the quiet paused state decision 14 owes SMP). It
      dims in 0.6 s to PAUSED's strength, without a word, and the dim leaves with the held frame. A card dims as one
      rectangle, frame included, under Now Playing and every control; a Visualizer without a card dims as its own
      silhouette, because a rectangle would stand on the wallpaper as a dark box. Under PAUSED or an open Settings it
      draws only what is missing, so the dims never add up.
    - **What a normal pause does not have.** Nothing plays when the saver starts: one frame is shown in full, then it
      freezes. Another mode or preset while it stands frozen: the request is kept, shown with the renewal's own fade,
      and it freezes again. A touch of the picture (camera, gesture, fullscreen, Edit, a move to another display) wakes
      it, and the two seconds run from the last one. A changed setting comes with the Settings close, as always. A song
      starting in the middle of any of these wins. A held camera key, an open Edit and a direct gesture (Alt and drag or
      wheel) keep it awake until they end.
    - **What waits for the waking** (about a second: a Rotate, a transfer, a move to another display, Save, Cancel) has
      one way in, `when_awake`, and two ways out: done, in the order asked, once the picture is fully shown, or given up
      with its asker told when a pause, Settings or dark displays park it, or it retires. A click is judged when it is
      made. It never freezes while something waits, and a Cancel given up closes Edit at once.
    - **The setting.** `widgets.spotify_visualizer.when_nothing_plays`, `idle` (default) or `pause`: one key for every
      mode, a shared key of the Visualizer section, no preset's. Visualizers, Setup, and once Guided Setup's Visualizer
      page ask it with one control (`ui/widgets/nothing_plays_choice.py`), each on the line of the enable tick: a line
      of its own made Setup scroll at the smallest window. In Guided Setup it starts the right-hand column, over the
      mode's name. Both pages say what Pause looks like, since the word alone reads like pausing the music.
    - **Measured beside a pause** (median of five, real helper): from play to the first moving frame 1278 and 1271 ms
      for Spectrum on the engine worker, 1254 and 1250 for the Sphere, 280 and 279 in process. Frozen: no step, no
      presentation, and the helper gone. Memory is level over forty rounds.
    - **Bars:** `tests/test_visualizer_nothing_plays.py`, `tests/test_visualizer_nothing_plays_at_the_desk.py` (the
      display manager's side), `tests/test_visualizer_when_nothing_plays_setting.py`.

## 4. Proof

- **Resource effect.** Measured on the hidden harnesses, before and after, with no visible windows on D0:
  - main-process CPU % and wakeups a second;
  - provider fetch counts;
  - frames rendered per minute while paused, and while covered by the fullscreen Visualizer.
- **Live edits.** Every edit still applies and renders while Settings is open.
- **The glyphs and the indicator.**
  - A 3x contact sheet of the top-right control area and the PAUSED indicator at 1080, 1440 and 2160, over the
    operator's wallpapers and over the fullscreen Visualizer.
  - The fade in and out as a WebP.
  - Each glyph's action proved by a test through its owner.
- **AUTO-PAUSE.** Each trigger proved through the owner with an injected clock and injected edges. No test reads or
  edits a preset.
- **Pause composition.** One reason clearing never unparks another (Settings open during a user pause; display-off
  during Settings).
- **Manual unpausing.** Space, the menu row and the glyph each clear the user and auto reasons and never
  `settings_session`, `minimized` or display power; Space is media Play/Pause only while unpaused.

## 5. The owner as built (steps 13.3 and 13.4)

- **The owner.** `engine/pause_owner.py`: `PauseOwner` on the application kernel (`engine.pause_owner` reads it),
  outliving display generations.
  - `set_reason(reason, active)` for the seven reasons (`PAUSE_REASONS`; an unknown one raises `ValueError`).
  - `set_display_power(on, generation=)`: the engine's display power edge registers here.
  - `bind(sink)` / `unbind(sink)`: the live `DisplayManager` binds at construction and is brought to the current
    state at once; the teardown unbinds it.
  - The composed `PauseState` (reasons, display power) goes to the one sink, `DisplayManager.apply_pause_state(state,
    previous)`. It applies display power through `set_display_power` (unchanged effects) and the paused edge as one
    edge however many reasons compose it.
- **The Settings session** adds and clears `settings_session` (`engine/settings_session._set_session_pause`); the
  park, the readied PAUSED fade the session starts, and the timings are unchanged. A rebuild close clears it after
  the old generation unbinds, so the new generation starts unpaused.
- **The paused edge** (`apply_pause_state`):
  - the Visualizer owner's park reasons (`VisualizerHostBinding.apply_paused`; an owner built while paused has its
    reasons before it starts, and parks at its first fully shown frame, `_park_frame_owed`; built while a Settings
    session holds the only pause it starts parked): `settings_session` for the Settings session's pause, `paused` for
    every other reason. 6B-1, built 14 Dec and closed 16 Dec (`visualizer_park.py`,
    `SESSION_ENDING_PARK_REASONS`):
    - `paused` and `display_power` end the session. The first of them (`_end_session_for_park`) keeps the newest frame
      on screen, frozen (also under a warm park: the Settings session's frame stays shown; nothing while the displays
      are off, A7-L3, and the displays going off later drop it), and begins the recovery phase (one already fading its
      held frame out goes on from the fade drawn then, its clock restarting at the renewal): no mode or preset request
      is admitted while paused, and its deadline is armed only at the renewal. On the engine worker the link retires
      (`VIS_STOP`: capture, compute lane and mapping released, the helper exits with its last lease) with the frame
      completion's wallpaper; in process the logical side parks and `BeatEngine.end_session` resets the analysis with a
      new activation.
    - The session stays ended while any reason holds, except for the one frame a wake owes a paused card (above). The
      last reason's end renews it (`_renew_session`): on the worker a new session is configured and started (never
      counted as a failure: its deadline falls back in process for that activation only), in process the logical side
      unparks on the engine's new activation and takes Media's state (Media's edges while ended only record it, so
      nothing wakes capture). The held frame fades out on the new session's own frames, then the new session fades in
      (0.25 s each, a mode change's half); with nothing held it is revealed from hidden.
    - `settings_session` and `covered` park warm (`_apply_park`): the session is kept, and the Settings close's
      presentation renewal replaces the owner on the kept helper.
    - Tests: `tests/test_visualizer_pause_session_renewal.py` (the real owner on both paths, negative controls),
      `tests/test_settings_session_l1.py` (the composition), `tests/test_display_power.py`;
  - the PAUSED fade (started at once for every reason but the session's open);
  - every display's `QuickSceneController.set_ordinary_widgets_held` (paused or dark), which joins the Expanded cover in
    the ordinary host's one suspension edge (`work_suspended` = covered or held; nothing is hidden by a pause);
  - image batches opened while paused run as the Crossfade on every display (`DisplayManager.crossfade_screens`,
    `PauseState.crossfade_screens`, read once at batch open).
- **The Settings exit reveal** (13.6): its PAUSED lift ends at full while another reason holds at Settings close
  (Minimize; a user or AUTO-PAUSE pause ended when Settings opened) and at zero when nothing does; the end follows the
  state as it changes during the lift, rebased from where the overlay stands. A reason clearing during the reveal lets
  the lift carry it; it never starts its own fade.
- **Manual unpausing** (13.6, decision 11): `PauseOwner.manual_resume()` clears `user` and every `auto_*` reason in one
  edge (`MANUAL_RESUME_REASONS`) and nothing else; `manually_resumable` says whether it would. The owner hands itself to
  its sink (`attach_pause_owner`). Space on the display manager (`_route_space`) resumes and is consumed while one of
  those reasons holds, else it is media Play/Pause; it never starts a pause.
- **AUTO-PAUSE** (13.6, decision 9; `engine/auto_pause.py`, default OFF, `accessibility.pause.auto_*`): three triggers
  enter through the owner. `auto_time`: N minutes after start, `auto_idle`: N minutes since the last activity on the PC
  (decision 18), both on one single-shot deadline (below); `auto_display`: a display disconnecting, on
  `DisplayManager.display_lost` (the `screenRemoved` edge and the reconcile's count loss, for a display SRPSS is shown
  on, after a grace; decision 19). The idle stamp is one float per move (`pointer_moved`, from the runtime input's move
  handler). With the master switch off nothing is armed and nothing is evaluated. The settings are read when evaluated
  (a live edit applies at once, group `AUTO_PAUSE_READ`). The time trigger fires once per run and does not re-pause
  after a manual resume; the idle trigger holds until a manual resume, which restarts the idle clock (decision 12). What
  ends each reason: a manual resume, and for `auto_display` also the lost display's return (decisions 11, 12 and 19);
  `manual_resume` reports each reason it clears to the owner's observers, as `set_reason` does. The pause reads its keys
  from the store directly, as the other Accessibility readers do (`_apply_quick_dimming`, `_apply_quick_pixel_shift`):
  the `AccessibilitySettings` dataclass is not a runtime read path. Of decision 11's resumers, this box wires Space; the
  context menu's Pause row and the overlay glyph are their own boxes. The two time triggers run on one single-shot
  deadline (decision 9). The rotation timer keeps running while paused (decision 2) and stops only with the displays'
  power; the deadline is disarmed with them. While Settings holds its pause neither time trigger runs: the idle clock
  restarts at the exit edge (`PauseOwner.observe`), the deadline re-arms there and `auto_time` fires at the first check
  after it. Boolean switches are read through `SettingsManager.to_bool` (a stored string "false" is off); the store's
  change connection is kept and dropped at cleanup.
- **The PAUSED look** (13.6, decisions 5 and 10; `rendering/quick/paused_look.py`, `DisplayScene.qml`
  `pausedIndicator`): text white at 80 %, one rounded white border at 80 % (one `Rectangle` border: a single continuous
  path, no seams), over the Paused Dim (default 45 %). The border is `clamp(round(device height / 180), 6, 12)` device
  pixels (6 at 1080, 8 at 1440, 12 at 2160), one binding on the display's device-pixel height, or the fixed thickness
  when "Scale Border With Resolution" is off. Precedence: the user's stored value (when it differs from the default)
  over the Widget Theme role (`overlay.paused.text`, `overlay.paused.border`; optional roles) over the default. Live
  group `HUD_PAUSE_LOOK` (`_apply_quick_paused_look` with the HUD presentation). The Accessibility tab's Pause section
  is table-driven from the spec defaults; rows are hidden by condition, never merely disabled. Pause is a
  closed-by-default bucket (two leaf buckets, Auto-Pause and Indicator, one accordion; not persisted, so it opens closed
  every time) with one sentence and a tooltip on every row. The idle clock does not run toward `auto_idle` while
  Settings holds its pause and restarts at the exit; switching AUTO-PAUSE or one trigger off clears the reason it holds,
  live (`on_setting_changed`, from the store's change signal; a `user` pause stays). The pause glow is decision 13.
- **Families on the suspension edge.**
  - The Clock's tick stops, as under the cover.
  - Weather, Gmail, Feeds and NEWS, Reddit, Games You Follow, Friend Pulse, System Stats, Abandonment Issues and
    Achievement Pulse stop their provider through its reusable `stop()`/`start()`
    (`rendering/quick/widgets/work_suspension.ProviderWorkSuspension`).
  - A shared provider keeps its cadence for an unsuspended consumer. At resume its own activation rule refreshes once
    when a refresh fell due, never a replay.
  - Abandonment Issues and Achievement Pulse (step 13.5): their `start()` without the activation fade is the resume.
    The runtime keeps the accepted presentation, and at resume it re-arms its own cadence without the fade: the
    rotation timer (Abandonment only) with the remainder of the interval that was running when it stopped, and one
    activation-rule refresh with the cache's age advanced by the time spent stopped (none when still fresh). A cache
    load the stop dropped runs again and its content arrives as a content transition, never a bare swap; an
    activation fade the stop pre-empted is still owed and runs at resume.
  - **Admitted while suspended** (step 13.5; a Settings session's live edit included): a model activated on a suspended
    display starts its provider, because it must show its real content, and the provider stops at the first change after
    which the model shows a loaded state: content, empty or error (each family's `_admission_settled`). An initial
    loading state or a refreshing flag alone does not count, and a failed fetch waits for the family's error state. The
    stop is never inside the delivery that settled the model: it is queued past it (`work_suspension._defer_call`), so
    that delivery's own follow-ups (the Steam cards' fade request, Achievement Pulse's artwork schedule) run first. The
    Steam cards' settledness is the runtime's own cache-load-complete event (`is_settled`, artwork loads included),
    never the card state (`connect_required` is both the placeholder and the final no-connection card); Games You Follow
    settles on the snapshot's acceptance (`check()`), as an unchanged display emits nothing. A lift, a repeated
    suspension or a retirement (every model's `retire()` drops the wait and the queued stop) before that cancels the
    stop. The next lift starts the stopped provider like any other.
- **Not on the edge** (13.5 candidates):
  - Media: it feeds the Visualizer and Expanded Now Playing; the session wakes it on purpose. Its 30 s reconcile alone
    waits while paused or dark (`set_media_reconcile_held`).
- **Measured** (`.artifacts/evidence/pause_owner/`; hidden D1 harness, Display 1 at 4K, `--noupdates`, main process,
  before = `dca70a935`):
  - Paused by the Settings session, 20-60 s: CPU 13.07 % to 0.61 %, context switches 407.5/s to 180.5/s, Quick
    frames 576/min to 18/min.
  - Covered by the fullscreen Visualizer, 15-55 s: CPU 75.1 % to 77.1 % (the Visualizer's own cadence, untouched),
    context switches 2306/s to 1935/s.
  - Provider fetch counts are proved by `tests/test_widget_work_suspension.py` with an injected clock: none while
    every consumer is suspended, one at resume when one fell due. `tests/test_widget_work_suspension_families.py`
    does the same for each of the other families through its real runtime service (fetches or ticks counted while
    suspended and at resume), with a negative control each.
