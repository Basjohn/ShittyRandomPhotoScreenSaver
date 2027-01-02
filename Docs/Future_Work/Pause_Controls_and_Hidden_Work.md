# Pause, overlay controls and hidden work (operator, 11 Dec 2026)

## Summary

The contract for the one pause state, what PAUSED suspends, the PAUSED indicator, the Accessibility PAUSE section with
AUTO-PAUSE, the overlay control glyphs and the widget work done under a fullscreen Visualizer. It holds the requirements
that bind, the numbered decisions (code cites them) and the owner as built.

## Index

- [1. What binds](#1-what-binds)
- [3. Decisions (lead, 11 Dec)](#3-decisions-lead-11-dec)
- [5. The owner as built](#5-the-owner-as-built)

## 1. What binds

The glyphs' optional remainder is a box in `Docs/Tasks/QoL.md`; Minimize is parked in
[Minimize Options](Minimize_Options.md).

- **One pause architecture.** Every trigger (opening Settings and the others) drives one pause state; no competing
  implementations.
- **Paused work.** PAUSED suspends transitions and unneeded widget work, or limits transitions to lightweight crossfades
  (preferred, and it still guards against burn-in); reuse the existing crossfade. The same suspension mechanism serves
  widgets hidden under the fullscreen Visualizer.
- **Overlay glyphs:** borderless, in the compositor's top-right corner, fading gently as the cursor comes and goes, at
  60 % opacity and about 30 px at 4K, over everything, with their colour and size semantic theme properties from the
  start.
- **PAUSED indicator:** text at 80 % opacity, a rounded white border at 80 %; customisable in Accessibility (border,
  font, size, colour, opacity), with settings shown by condition.
- **AUTO-PAUSE is off by default**, adds no timers or polling beyond what exists, and uses the same pause architecture.
- **Cadence, publication, swap interval, vsync and the Quick pacer are off limits.** Live edits keep applying while
  Settings is open. Platform-facing work ships a Linux path.
- Background: "Display power" in `Docs/Architecture/Compositor_Architecture.md`: the display-power boolean is never
  reused as a new authority, and pause reasons compose, so clearing one never unparks another.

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
     visualizer always rebuilds when leaving pause"). A user pause or an auto-pause parks the owner: its card, glyphs,
     overlays and the frame the native core holds stay on screen, frozen. Its engine session ends at the edge (the
     worker's `VIS_STOP`: capture, compute lane and mapping released; in process, the engine's session ends with its
     release), so the helper process exits with its last lease (point 1's 1C). The pause's end rebuilds the Visualizer
     alone (operator: "with auto-pauses it itself only needs to rebuild"): a fresh session, engine generation and
     activation id, so no frame carries audio from before the pause, through the session renewal its worker recovery
     uses, shown gently (operator: "either a crossfade or a fade out and fade in. But gentle"): the same-view Vulkan
     blend in `Docs/Contracts.md` (Resuming the same view), otherwise a fade through hidden. The Settings pause parks
     the owner warm and its close rebuilds it "with everything else" (the presentation renewal replaces the owner on the
     kept helper). Rejected (R-290, built and withdrawn 14 Dec): releasing the owner behind a grabbed still; the grab
     copied a frame the core already held (operator: "The whole grab was a waste of time and architecture"), each resume
     rebuilt every native item, and closing the routes freed about 3 MB. The native content stays loaded while paused
     (operator, 16 Dec): measured against a saver with the Visualizer off, Spectrum and Oscilloscope hold 6 to 17 MB
     more private memory and no VRAM, Waveform Ribbon 254 and 152 MB, the other 3D modes 253 to 270 and about 190 MB;
     releasing could free at most about 58 MB for a native `held` state and a mode rebuild at every resume.
   - **A paused Visualizer with nothing on screen draws first** (16 Dec, C2): a rebuild under a pause, the displays'
     return under one, and a pause within the first 1.3 s fade in. It runs until its first frame is fully shown and,
     while music plays, carries 1.2 s of analysed sound (at most 4 s for a silent source), then parks for the reasons it
     has; a resume before that leaves it running. A window that draws and prepares nothing for 1.5 s parks it all the
     same. Built while the displays are off it opens no session and starts no helper.
   - **Image rotation:** keeps its interval, but every transition becomes the crossfade. The imposed crossfade is
     given a frame only once its blend has moved half an 8-bit level (operator, 14 Dec: "lower their costs without
     making them jarring"; `IMPOSED_CROSSFADE_FRAME_STEP`, carried by the run's request as `frame_step` and gated in
     the native layer's `tick`). Every frame shown is within half a level of the frame the display's rate would draw,
     so it looks the same; the run's end is exact. A crossfade the operator chose keeps every frame.
     `ImageBatch.crossfade_rule` returns every selected screen while the owner is paused. A batch already running
     finishes with its authored effect, by the existing snapshot rule.
   - **Draw-only widget work:** suspended through the cover edge on every display. Each ticking or animating family
     binds a cover handler, not only the Clock. Live Settings edits still apply and render their frame.
   - **Provider fetches:** suspended while paused; one refresh at resume.
   - **One rule for hidden work (16 Dec, C4):** paused for any reason and displays off stop the same work
     (`PauseState.work_held`): the two lines above, the RSS wallpaper refresh (`engine_rss`, every 10 min) and Media's
     30 s reconcile (a watchdog over native events, which keep arriving). Each catches up once, when the last of the two
     ends and only if something fell due. Media's provider itself stays up (it feeds the Visualizer and Expanded Now
     Playing), and a cover alone never holds Media: the Visualizer over it needs Media right.
   - **PAUSED overlay:** shown for every pause reason.
   - **Display power:** keeps its existing effects (rotation stopped, transitions snapped), plus the hidden work above.
     It parks the Visualizer and ends its session with no frame held (operator, 14 Dec: nothing is drawn while the
     displays are off); a card built in the dark (a display lost and back) stands there empty as well, so both wakes
     look the same: the empty card, then the fade in; the frame on screen is presented once more, hidden, as they go
     dark (16 Dec, C7: left drawn, it stood frozen at the return and was then cut away), and the displays' return
     rebuilds it from hidden; under a pause it then parks again once its frame is shown (16 Dec, C2).
   - **Edit:** never entered while paused (operator, 14 Dec: "No Edit while paused", "Pause cancels edit"): the shortcut
     does nothing and the menu offers no Edit Widget Layout. Settings' open ends an open Edit through Edit's own Cancel,
     and a pause, or the displays going off, cancels an open Edit or direct Visualizer gesture before the park, also
     during a mode change (`LayoutEdit.close_for`; `QuickCustomLayoutOwner.cancel(closing=True)`):
     nothing is saved and Fullscreen Edit's draft is discarded. While paused or dark, Edit and direct gestures are
     refused (`LayoutEdit.refused`) and the menus refresh at each pause edge.
3. **The fullscreen Visualizer's cover uses the same edge** for the covered display.
   - Every family that ticks or animates binds a cover handler.
   - A provider whose only consumers are covered suspends its cadence and refreshes once when uncovered.
   - Shared providers keep their cadence for the uncovered consumers.
   - Nothing is retired: the operator's 7 Nov "Don't really hide/disable the widgets underneath" holds. The items stay
     built; their work may stop, never their existence.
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
     - While Edit is refused (paused, or the displays off: `LayoutEdit.refused`), the hover Edit glyphs
       fade out (their own 1200 ms fade-out) and take no click: the cards' close, restore, lock and transfer arrows, the
       Visualizer's Edit glyphs and its Rotate. Each opens Edit, and Rotate commits through a direct gesture, which is
       refused with it (`LayoutEdit.begin_gesture`), so a click there did nothing. The Studio glyph stays, since
       Studio is not Edit.
8. **Background-aware glyph colour (optional): not built.** Wanted: once per image, on the decode path, the mean
   luminance of the control region (the role colour under a Visualizer or cover), with no timer or per-frame work, or
   omitted.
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
      Play/Pause (`rendering/runtime_input.py`); while a user or auto reason holds, it resumes and is consumed.
      It never starts a pause and never clears the Settings pause.
    - P (operator, 21 Dec: "add P to manual pause ... for easier pausing"): the Pause glyph's own toggle
      (`DisplaysPause.toggle`), on every product whether or not it draws the glyph. One physical press,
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
      Space; an auto reason; the display's return; the context menu; the glyph.
    - What: the PAUSED text, and its border when the border is on, swell to a soft glow in their own colour and settle
      (`PAUSED_GLOW_PULSE_MS`): plainly visible at 100 %, gentle at the default 50 %.
    - Settings: optional, ON by default (Accessibility, Pause, Indicator: Pause Glow, and Glow Strength shown only
      while the toggle is on; the stored keys keep their first names, `resume_glow_enabled` and
      `resume_glow_strength`). Off, there is no pulse and no hold: a resume fades at once.
    - One place: `engine/paused_overlay.py` sequences the pulse with the fades (`PausedOverlay.fade_to` and the Settings
      exit's lift): the same coordinator as the fades, projected to every display's `pausedGlowFactor`. A resume holds
      its fade for the pulse. A pulse always runs to its own end, which is 0, so it never vanishes: a pause arriving
      during the hold cancels only the fade (PAUSED stays and the pulse settles), and a resume during the arrival's
      pulse holds its fade for the rest of that pulse instead of starting another. Nothing runs while held paused or
      unpaused. Known edge: a reason that clears during the exit's lift (the lift started while it held) resumes without
      a pulse. **PAUSED lifts on the Visualizer's first new frame (16 Dec, C6).** The resume starts the Visualizer's
      renewal, then the pulse; the dim and PAUSED fade out once the pulse has settled and the renewed session has
      reached the screen (`QuickDisplayVisualizerOwner.call_when_renewed`), or 3 s after the resume
      (`RESUME_LIFT_DEADLINE_MS`). Its helper takes about 1 s, so this rarely adds anything, and a slow or failed one
      does not leave PAUSED gone over a frozen picture. With no Visualizer, or one that renews nothing, the fade runs
      after the pulse as before. Sized in device pixels, scaled with the display's height like the border.

14. **Playback and the SMP profile (operator-approved, 13 Dec).**
    - Media playback is never an effect of the pause owner, in any build and for any reason: a pause stops
      presentation work, never music. Play/Pause stays the media control (Space while unpaused, the Media card,
      media keys).
    - In the SMP profile, and in the Dashboard while Full view stands, there is no display to pause: every reason parks
      only the Visualizer. Going to Full view ends the user's pause and every automatic one, since PAUSED and its glyph
      go with the displays; there P, or a click on the quiet Visualizer, resumes it. The player window and the mini
      player never pause, dim or stop taking input. The Visualizer's section shows a quiet paused state in its own
      rectangle instead of the PAUSED overlay, and Settings there is non-modal ([SMP Settings
      §14](ShittyMusicPlayer/Settings.md#14-the-players-settings)).
    - In the screensaver and Dashboard builds with SMP available, the overlay's Pause glyph is named "Pause Display",
      so it is not read as a music control.
15. **PAUSED Float** (operator, 13 Dec: an easter egg, "only if it will be light"; cost accepted 14 Dec, closed on a
    clean overnight soak).
    - With Float on, PAUSED and its border drift from the centre toward the screen's edges, ease to a stop at each edge
      and head back; the axes move independently (`x = Rx * (1 + sin px) / 2`, the same for y, R the free room), so the
      path wanders over the whole screen. Off by default.
    - Settings (Accessibility, Pause, Indicator): Float, Float Speed 1-10 (default 3), Motion Trail 0-10 (default 3, 0
      shows Off), the two spinboxes only while Float is on. Live with the look (`HUD_PAUSE_LOOK`).
    - Speed: each axis averages `speed * 0.3 %` of the display's height a second (6.5 device px/s at 1 and 65 at 10 on a
      2160-high display); the phase advances with elapsed time, so a live change alters pace, never position.
    - Trail: fading, blurred copies of the label and border, a fixed path distance apart (independent of speed),
      `0.2 * (3 / n)^0.8` of the label's height for n copies. The copies are one image, drawn and blurred once by a
      `MultiEffect` (about 20 px at 1080, scaled with height), made again only when look or display size changes and
      only while a trail shows (`Loader`). The glow is not copied.
    - Fade, never vanish: a copy fades in as it leaves and out when the trail shortens (2 copies a second). Float off
      while shown glides PAUSED home over 1.5 s; on again, it reaches the centre first. A pause that ends fades PAUSED
      where it is; the next starts at the centre.
    - Cost bound (R-110): the one tick is a QML `FrameAnimation`, running only while Float is on and PAUSED shows (and
      for the glide and trail fade), paused while the window is hidden or the displays are off. It works about 30 times
      a second at most, evenly: every Nth animation frame, `N = max(1, ceil(rate / 30 - 0.25))` from the animation's
      measured `smoothFrameTime` (Qt may tick at another display's rate; the thresholds stay away from common rates).
      PAUSED moves only when it has travelled a quarter of a 1080p pixel (grid `max(1, round(device height / 1080))`
      device pixels), then both axes together to the exact fractional place; separate whole-pixel moves drew a staircase
      wobble. No Python per frame, no timer, no cadence change. The 10-minute moves do not run while Float is on.
    - Measured (14 Dec, `performance/pause_float/`, hidden D1 harness at 4K 60 Hz): at speed 1 the paused process went
      from 23.8 to 13.6 % of a core (render thread 13.4 to 5.4 %), a paused crossfade from 163 to 108 frames a second;
      at speed 10, 27.4 to 17.7 %. Float's whole cost at Motion Trail 10: CPU 4.5 to 8.2 %, VRAM +15 MB, private memory
      unchanged.

16. **PAUSED moves** (burn-in; operator, 13 Dec: "move to a different screen quadrant every 10 minutes or so"; opt-in).
    - Why: PAUSED sits outside the pixel-shift layer (off by default, 4 px at most), so a long pause held it in place.
    - Every 10 minutes while fully shown, PAUSED's own opacity dips out and in (the dim stays, 2.4 s, `PAUSED_MOVE_MS`)
      and it reappears at the next spot: centre, then the quadrant centres top left, top right, bottom right, bottom
      left (+-25 %), on whole device pixels, kept inside the display. Every pause starts at the centre.
    - Setting: Move Every 10 Minutes, off by default, live; hidden and inert while Float is on. Switched off, or Float
      on, away from the centre, one move home comes first.
    - One generation-owned single-shot deadline (`PAUSED_MOVE_INTERVAL_MS`), armed when the overlay is fully in with the
      move on and Float off (settings read by `resolve_paused_look`), disarmed on the pause edge, settings change,
      displays off (a running move ends whole where it is) and retirement; power on arms a fresh one. No thread, polling
      or cadence change. Proof: `tests/test_paused_move.py`, sheets in `.artifacts/evidence/pause_move/`.
17. **Clicking PAUSED resumes.**
    - What: while a user or `auto_*` reason holds and the Settings session's does not, a left click on the PAUSED box is
      the one manual resume (decision 11), the same as Space, and the cursor over it is a pointing hand. During the
      Settings pause it does nothing. A resume by that click holds the 700 ms pointer guard, as the Pause glyph's does:
      the second press of a double click reaches nothing.
    - **Nothing passes through (16 Dec, C5; operator: clicks pass through PAUSED).** While paused, for any reason, the
      dim takes every left and middle click, double click and wheel meant for a widget beneath. What lies above it keeps
      working: the PAUSED box, the corner glyphs and the context menu (a right click still opens it). The window's own
      gestures stand down too: middle click on a link, the camera drag and pan, the click glow, the
      double click's next image. Hover stops there too (16 Dec, seen in a real run: a card under PAUSED lit up and
      offered glyphs that took no click): the shield's `pausedShieldHover` blocks every hover beneath it, so no card
      glows, reveals glyphs or changes the cursor. It ends with the pause itself, not with the dim's fade. Exit on Click
      is untouched. As built: `QuickSceneController.set_paused_shield` (from `PausedOverlay.project_shield`, and for a
      display built while paused) arms `pausedShield` (a MouseArea over the dim, under the box) and the window
      (`QuickDisplayWindow`), which then hands the event to Qt Quick alone, so the stacking order decides.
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
    - Cost: nothing per frame; one property write per display when the answer changes. Proof:
      `tests/test_paused_click_resume.py`, `tests/test_waking_input.py`.
    - **The input that wakes the displays only wakes them (16 Dec, C5).** The first key or click that arrives while they
      are off, and any within 700 ms of it or of their return, does nothing else: the waking Space neither resumes nor
      plays, and in interaction mode (or with Ctrl) the waking click, double click or wheel reaches nothing. Windows may
      deliver it before or after it says the displays are on, so both sides are covered; only the first one of a dark
      spell is taken, so a display state that is wrong never blocks input. Nobody sees a button in the dark, so a wake
      by moving the mouse takes no later click. What exits still exits: Escape, and outside interaction mode any key
      that is no shortcut, a click and a move. `rendering/runtime_input.py` (`note_display_power`, from the engine's
      edge; `waking_input`). A control in the scene does not hear it either: the scene's `takenInputShield` takes it
      (R-299), and every press inside the 700 ms pointer guard (the second one of a double click on PAUSED or on a
      corner glyph).

18. **Idle counts activity anywhere on the PC.**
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
      (a box in `Linux_Plan.md`, Phase 2).
    - Cost: two system calls (about 10 us) per idle deadline; nothing runs between deadlines.
    - Proof: `tests/test_auto_pause.py` (injected probe) and the static guard.

19. **Display loss: selected displays only, a grace for a power-on, and the same display's return (the return is the
    operator's, 13 Dec).**
    - Why: the soak's display losses were the TV's power-on handshake (a removal and return 3-6 s apart) and an
      unselected monitor's power-off (the MSI at 05:12, which paused the TV for 8 h 50 min).
    - Which displays: only one SRPSS is shown on, matched by the stable screen key the CUSTOM layout binds to
      (`get_screen_signature`; serial-backed where the monitor reports a serial), less its geometry
      (`screen_presence_key`): a monitor without a serial carries its position in that key to tell identical monitors
      apart in a saved layout, but for "is it here" a display the desktop moved is the same display (audit, 14 Dec: a
      survivor shifted by another's loss read as lost, and a display back at another position never cleared the pause).
      The display manager emits `display_lost(key)` on `screenRemoved` for a live display's screen and on the
      reconcile's count loss for each live display whose screen is gone. An unselected display's change emits nothing,
      and rebuilds nothing either (`Docs/Contracts.md`, "Runtime replacement and monitor topology").
    - Grace: a loss arms one single-shot grace (`DISPLAY_LOSS_GRACE_S`, 15 s, on AUTO-PAUSE's scheduler). At its end
      AUTO-PAUSE looks once at the screen list: a lost display that is back gives no pause; one still gone sets
      `auto_display`. In the dark nothing is judged (16 Dec, C10): a sleeping monitor may leave the screen list, so a
      loss there, or a grace the dark cuts short, starts its grace at the displays' return. The rebuild a loss brings
      still happens in the dark: it is unseen there, and one put off would run in front of the user at the wake.
    - Return: at every settled topology change (`monitors_changed`) and each generation's ready edge (a display back
      during a rebuild is in the new generation's first screen list), AUTO-PAUSE looks again. When every display it
      fired for is back, `auto_display` clears, with the resume glow (decision 13), and a pending grace ends. A
      different display does nothing; other reasons stay. The clear waits for decision 20's settle. A
      manual resume, Settings taking the pause over, or the trigger switched off, forgets the lost displays; a grace
      that ends while Settings holds gives no pause.
    - Cost: nothing between edges; one screen-list read per edge, and only while a loss is pending or held.
    - Proof: `tests/test_auto_pause.py`.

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
    - How the settle waits: the resume's own animation owner holds its gate (`PausedOverlay.begin_wake_settle`,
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
    - Proof: `tests/test_auto_resume.py`, `tests/test_accessibility_pause_section.py`, `tests/test_waking_input.py`,
      `tests/test_screen_labels.py`; real runs on Display 1 (`.artifacts/evidence/display/d1_run/20261217_auto_resume_*`
      and `20261217_private_*`). The input watch costs nothing measurable.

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

22. **Idle or Pause: what a Visualizer does while nothing plays (operator, 26 Dec):** a choice between two behaviours
    while no audio plays. Idle is how it was before; Pause is what the music player will use while its settings are
    open. What matters is that the way back is the one of an ordinary pause. A Visualizer that is only paused dims and
    stands still, fades out and fades in when it starts again, and its card needs no PAUSED text. `[~]` Built 26 Dec;
    the operator has not seen it yet.
    - **One more park reason, no second pause.** `nothing_plays` is in `PARK_REASONS` and `SESSION_ENDING_PARK_REASONS`
      (`widgets/spotify_visualizer/visualizer_park.py`): the last frame stays, the session ends, and the last reason's
      end goes through `_renew_session`, as after a pause. The pause owner (`engine/pause_owner.py`) hears nothing of
      it: the slideshow, the widgets, Space, the menu and AUTO-PAUSE go on.
    - **Nobody sees it** is to be one more such reason in the player's window ([what it does and how it
      knows](ShittyMusicPlayer/Hosts.md#nobody-sees-it)): `covered`, which ends the session then as `nothing_plays`
      does.
    - **Who sets it.** Media stays the one owner of "plays" (`MediaPlaybackLease` to `set_playing`). Two seconds of
      silence (`NOTHING_PLAYS_HOLD_MS`) add the reason and playing takes it away at once; one single-shot runs during
      those two seconds and nothing else. Measured in 41 logs: of 111 changes of song none reported a silence between
      the two, and the shortest stop within a song was 1.0 s.
    - **It composes.** With PAUSED, Settings or dark displays present as well, ending one never wakes it while another
      stands.
    - **The look belongs to the Visualizer** (`set_visualizer_quiet`, the quiet paused state decision 14 owes SMP). It
      dims in 0.6 s to PAUSED's strength, without a word. The dim stays over the outgoing frame and lifts as the
      new picture fades in (including the same-view [playback crossfade](../Contracts.md)). A card dims as one
      rectangle, frame included, under Now Playing and every control; a Visualizer without a card dims as its own
      silhouette, because a rectangle would stand on the wallpaper as a dark box. Under PAUSED or an open Settings it
      draws only what is missing, so the dims never add up.
    - **What a normal pause does not have.** Nothing plays when the saver starts: one frame is shown in full, then it
      freezes. Another mode or preset while it stands frozen: the request is kept, shown with the renewal's own fade,
      and it freezes again. A touch of the picture (camera, gesture, fullscreen, Edit, a move to another display) wakes
      it, and the two seconds run from the last one. A changed setting comes with the Settings close, as always. A song
      starting in the middle of any of these wins. A held camera key and an open Edit keep it awake until they end.
    - **What waits for the waking** (about a second: a Rotate, a transfer, a move to another display, Save, Cancel) has
      one way in, `when_awake`, and two ways out: done, in the order asked, once the picture is fully shown, or given up
      with its asker told when a pause, Settings or dark displays park it, or it retires. A click is judged when it is
      made. It never freezes while something waits, and a Cancel given up closes Edit at once.
    - **The setting.** `widgets.spotify_visualizer.when_nothing_plays`, `idle` (default) or `pause`: one key for every
      mode, a shared key of the Visualizer section, no preset's. The Visualizers page's head, and once Guided Setup's
      Visualizer page, ask it with one control (`ui/widgets/nothing_plays_choice.py`), each on the line of the enable
      tick: a line of its own made Setup scroll at the smallest window. In Guided Setup it starts the right-hand column,
      over the mode's name. Both pages say what Pause looks like, since the word alone reads like pausing the music.
    - **Measured beside a pause** (median of five, real helper): from play to the first moving frame 1278 and 1271 ms
      for Spectrum on the engine worker, 1254 and 1250 for the Sphere, 280 and 279 in process. Frozen: no step, no
      presentation, and the helper gone. Memory is level over forty rounds.
    - **Bars:** `tests/test_visualizer_nothing_plays.py`, `tests/test_visualizer_nothing_plays_at_the_desk.py` (the
      display manager's side), `tests/test_visualizer_when_nothing_plays_setting.py`.

## 5. The owner as built

- **The owner.** `engine/pause_owner.py`: `PauseOwner` on the application kernel (`engine.pause_owner`), outliving
  display generations. `set_reason(reason, active)` for the seven `PAUSE_REASONS` (an unknown one raises),
  `set_display_power` for the engine's power edge, `bind(sink)`/`unbind(sink)` for the live displays' `DisplaysPause`
  (brought to the current state at once). The composed `PauseState` goes to the one sink,
  `DisplaysPause.apply_pause_state(state, previous)`, one paused edge however many reasons compose it. The Settings
  session sets `settings_session` (`engine/settings_session._set_session_pause`); a rebuild close clears it after the
  old generation unbinds.
- **The paused edge** gives the Visualizer owner its park reasons (`VisualizerHostBinding.apply_paused`:
  `settings_session` for the Settings pause, `paused` for every other; `visualizer_park.py`). `paused` and
  `display_power` are `SESSION_ENDING_PARK_REASONS`: the first keeps the newest frame on screen frozen (none while the
  displays are off) and admits no mode or preset request until the renewal; `_renew_session` runs when the last reason
  ends, never counted as a failure, and Media's state is taken at unpark. `settings_session` and `covered` park warm.
  The edge also starts the PAUSED fade, calls every display's `set_ordinary_widgets_held` (joining the Expanded cover in
  the ordinary host's one suspension edge, `work_suspended` = covered or held; nothing is hidden), and opens image
  batches as the Crossfade (`ImageBatch.crossfade_rule`, read once at batch open). Tests:
  `tests/test_visualizer_pause_session_renewal.py`, `tests/test_settings_session_l1.py`, `tests/test_display_power.py`.
- **The Settings exit lift** ends at full while another reason holds at close and at zero when none does, following the
  state as it changes; a reason clearing during the reveal never starts its own fade.
- **AUTO-PAUSE** (`engine/auto_pause.py`, `accessibility.pause.auto_*`; decisions 9, 12, 18, 19): the time trigger fires
  once per run and does not re-pause after a manual resume. Switching the master or one trigger off clears its reason,
  live. The rotation timer keeps running while paused and stops only with the displays' power. The keys are read from
  the store (`SettingsManager.to_bool` for switches).
- **The PAUSED look** (decisions 5 and 10; `rendering/quick/paused_look.py`, `DisplayScene.qml` `pausedIndicator`): one
  `Rectangle` border (no seams). Precedence: the user's stored value when it differs from the default, over the Widget
  Theme role (`overlay.paused.text`, `overlay.paused.border`), over the default. The Accessibility Pause section is
  table-driven from the spec defaults; rows are hidden, never merely disabled; Pause is a closed-by-default, unpersisted
  bucket (Auto-Pause and Indicator).
- **Families on the suspension edge.** The Clock's tick stops. Weather, Gmail, Feeds and NEWS, Reddit, Games You Follow,
  Friend Pulse, System Stats, Abandonment Issues and Achievement Pulse stop their provider through
  `rendering/quick/widgets/work_suspension.ProviderWorkSuspension`; a shared provider keeps its cadence for an
  unsuspended consumer; at resume one refresh runs if one fell due, never a replay. Abandonment and Achievement Pulse
  resume without the activation fade (rotation keeps the remainder of its interval, a dropped cache load arrives as a
  content transition, a pre-empted fade is still owed). **Admitted while suspended** (a model activated on a suspended
  display, a Settings live edit included): it starts, shows real content, and stops at the first change that shows
  content, empty or error (`_admission_settled`), queued past that delivery (`work_suspension._defer_call`); the Steam
  cards settle on cache-load completion (`is_settled`), Games You Follow on snapshot acceptance. A lift, a repeated
  suspension or `retire()` drops the queued stop.
- **Not on the edge:** Media, which feeds the Visualizer and Expanded Now Playing (only its 30 s reconcile waits,
  `set_media_reconcile_held`).
- **Measured** (`.artifacts/evidence/pause_owner/`, hidden D1 at 4K): paused by Settings, CPU 13.07 to 0.61 %, context
  switches 407.5 to 180.5/s, Quick frames 576 to 18 a minute; covered by the fullscreen Visualizer, context switches
  2306 to 1935/s with the Visualizer's cadence untouched. Fetch counts are proved by
  `tests/test_widget_work_suspension.py` and `tests/test_widget_work_suspension_families.py`, each with a negative
  control.
