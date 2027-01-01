# Steps 5 and 8 · Media integration and Dashboard takeover

## Summary

The player as a Media provider, reached over the client's link to the music's process, with one outbound Windows media
session and exactly one command recipient (step 5), then Expanded Media (step 8), which comes with SMP and its gate. It
covers provider arbitration, session direction, UI modes and glyph meanings, and lifecycle gates. All of it is future
work.

## Index

- [Scope and status](#scope-and-status)
  - [4.2 Source and Media provider arbitration](#42-source-and-media-provider-arbitration)
- [6. Windows playback media session: outbound vs inbound](#6-windows-playback-media-session-outbound-vs-inbound)
- [7. Expanded Media: the layout of the Full mode](#7-expanded-media-the-layout-of-the-full-mode)
  - [7.1 UI modes and glyph semantics](#71-ui-modes-and-glyph-semantics)
  - [7.2 Technical and lifecycle gates](#72-technical-and-lifecycle-gates)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

**Step 5 | The `smp` Media provider and the outbound Windows SMTC**

- [ ] Add an explicit `smp` Media provider that speaks to the music's process through the client; external providers
      remain available, one provider receives transport commands. Analysis has its own single owner. Outbound SMTC belongs to the music's process, so
      it lives through every window that comes and goes; proved first, because that process has no visible window. Own
      session filtered from external GSMTC reading in every program of ours: all of them, the Screensaver too, know our
      player through [our own connection](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026), which also
      says who gets a media key.
- [ ] **Gate, step 5:** both ways of the [switch](#42-source-and-media-provider-arbitration), library commands target
      SMP, Windows key handler has exactly one recipient, no feedback loops/stale sessions.

- [ ] The descriptor says whether the volume belongs to the program that plays (`core/media/provider_registry.py`): the
  player's own is the first besides the browser. The code compares the name `spotify_browser` in several places (`git
  grep spotify_browser -- core widgets`); they read the field instead
  ([A9](../../Audits/Code_Audit_Python_2026-12-24.md)).
- [ ] Trace the provider descriptor to `core/media/media_controller.py`, `widgets/media_runtime.py` and
  `rendering/quick/widgets/media.py`. Keep the [choice of what is
  analysed](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#2-pcm-analysis-source-seam) independent of the Media
  control target. Verify the [provider glyph](Library.md) and unsupported volume states.
- [ ] Test the switch from a playing Spotify to a library song and back, an absent external session,
  a stale command after a track change and two simultaneous key-delivery routes. Record command ID,
  addressed service, completion revision and actual Windows session. A single key press advances once.
- [ ] Recreate the Dashboard's windows during playback: the session in the music's process does not notice. End and
  restart that process: the publisher unsubscribes and binds once, and a retired callback cannot control the next
  session. Where [a program with a window has to publish
  it](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026) in the process's name, the same holds for that
  window. Check the real frozen dependency set at release. Keep WinRT feasibility separate from transport functionality.

### 4.2 Source and Media provider arbitration

Current `core/media/provider_registry.py` encodes explicit external Windows GSMTC identities. **Do not** shoehorn SMP
into that dictionary as if an AUMID from the player were its controller. Introduce a typed neutral provider descriptor
whose source kind is `external_gsmtc`, or `internal_service` for the player behind our own link, at the same canonical
dispatch boundary, leaving all existing external IDs/behaviour intact.

- [ ] `smp` is an explicit selectable Media source while the player is available. It shows the last state the music's
      process sent (`PlaybackStateSnapshot`) and sends its commands over the pipe, both through the client; it never
      queries its own SMTC through global GSMTC. A process that is gone is shown as such, and nothing waits for it.
- [ ] Keep Spotify, MusicBee, browser, Apple Music and YouTube Music external sources selectable; keep their specific
      source identification and fallback rules. No implicit provider activation when SMP starts.
- [ ] <a id="player-drawer"></a>**Player Source** (step 5, then every host). The active provider logo is the
  button. Use one [movable part](04_Full_Player_Mock_2026-11-11.md#transport-in-every-shape) in Media, Expanded Media, Dashboard SMP Mode and standalone SMP, Small and Full.
  It changes which player we follow. It never changes window mode, refreshes metadata, cycles sources or
  toggles repeat. Keep the host controls in [§7.1](#71-ui-modes-and-glyph-semantics) distinct.
  - Name the action “Switch player” and announce the selected provider and expanded state even in glyph mode.
    Click once to slide a capsule out from the button. Show SMP first where admitted, then the available
    [Windows media sessions](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager.getsessions).
    Mark the current choice with a ring and check. Keep a missing selection dimmed and labelled until it
    returns or the listener picks another. On a build without SMP the same control offers external players only.
  - Use each player's logo and accessible name, with current track and app name on focus or hover. Distinguish
    simultaneous sessions of the same app. Reuse known provider rules. For other exposed sessions show a
    neutral app glyph if no reliable icon exists. Label a browser as its host, never guess a site from a title.
    Filter our own publisher. Bind commands to a live session and generation, never a list index or logo.
    Reconcile on session events. A disappearing or ambiguous session cannot redirect a click to its neighbour.
  - Selecting an external player pauses SMP, retains its queue and position, withdraws its outbound session
    and relays that player's details and supported controls. Never launch or resume the external app.
    Selecting SMP restores its controls and saved position without pressing Play. Re-selecting closes the drawer.
  - **Play** on a local track, album, playlist, queue entry or opened file targets SMP even while following
    Spotify. Browsing, highlighting, editing and enqueueing alone leave focus alone. Validate local playback
    before committing a switch. On local Play request [pause](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession.trypauseasync)
    once from the outgoing playing session unless disabled. Retain that exact session and track generation across a focus-only
    return to SMP. Discard it on track change, session loss, explicit external pause or a new selection. On refusal, timeout or missing capability, disclose possible overlap.
    Never mute the system or claim guaranteed silence. Reject stale completions and preserve the queue on failure.
  - Remember only explicit choices under the [shared selection rule](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026).
    Launch, layout changes, media keys, another app starting and automatic track changes cannot take focus.
    Keep the library available while relaying. Reserve local DSP, queue transport, measured waveform and local
    lyrics for SMP. Never substitute a similarly named library track for an external session.
- [ ] The Visualizer follows the chosen player, SMP by its own samples and any other by system loopback.
      Loopback can include other apps. Never claim per-app isolation or mix it with SMP's decoded samples.
- [ ] When switching sources, retire source-specific subscriptions/generations cleanly, preserve playback/queue, avoid
      stale metadata/art flashes or dual decoded+loopback analysis of the same audible track. Changing Media selection
      cannot kill player or auto-restart system sources.
- [ ] Existing Media's app-volume vs system-volume availability and wheel behaviour remain truthful for internal and
      external providers. No synthetic provider capabilities.

## 6. Windows playback media session: outbound vs inbound

- [ ] SMP's Windows **SMTC publisher** is an output adapter of the player service in the music's process, independent of
      the existing **GSMTC reader** of the windows. Explore `ISystemMediaTransportControlsInterop::GetForWindow` on a
      window of that process that never shows ([to be proved
      first](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)); test actual Python/WinRT availability
      and frozen dependencies before promising compatibility.
- [ ] Publish track/artist/album/artwork, playing/paused/stopped, position, duration, capabilities; receive Windows
      play/pause/skip/seek into the **single** service command owner. Generation-fence every callback, unsubscribe at
      shutdown.
- [ ] The session is there only while SMP is the chosen player; relaying another one takes it away
      ([why](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)).
- [ ] Mark the player's published AUMID/session as owned; exclude it from *external* source discovery while the `smp`
      Media provider keeps working. No self-reading feedback or global blanket browser exclusion.
- [ ] Playback never depends on an SMTC consumer: if OS integration fails, local player/queue/visualizer keep working
      and report that optional integration unavailable.
- [ ] Test Media keys while selected external player remains active; no doubled global keys, no program hijacking
      another provider's session, no duplicate notification/OSD.
- [ ] **Linux (operator-approved, 13 Dec):** the outbound publisher is MPRIS (`org.mpris.MediaPlayer2` on the session
      bus) at this milestone, with the same single command owner, generation fencing and self-exclusion as SMTC above.

<a id="7-dashboard-expanded-media-complete-before-smp-profile-separation"></a>

## 7. Expanded Media: the layout of the Full mode

Operator: Expanded Media is an environment of its own, the layout of SMP's Full mode. It is built once, as step 8 of the
[order](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates), first inside the
compositor and then in the desktop window. It comes with SMP and its gate, not as a separate Dashboard view before them,
and "Now Playing" is not a layout of it: Now Playing is always a [toast](Hosts.md#84-smp-only-toasts). On a display it
takes over as the full-display Visualizer does (plan 01: display-local takeover, background admission, widget leases,
OSD), shows media-first content and needs no Pop Out. The takeover, lifecycle and geometry rules below hold there.

<a id="dashboard"></a>
**Step 8 | Expanded Media**

- [ ] ↗/↙ glyph, responsive full-display media layout, artwork/controls/source truth, optional canonical visualizer,
      takeover transitions/widgets/OSD/HUD policy reused from accepted EB expansion.
- [ ] Mutual exclusion between visualizer expansion and media expansion, preserved saved mini layout, other-display
      operation and Settings/monitor/EDIT lifecycle.
- [ ] **Gate, step 8:** two-display acceptance on the real product, native and focused tests; no second player or
      controller.
- [ ] Start with the [Expanded Visualizer
  contract](../Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md). Trace
  `rendering/quick/qml/DisplayScene.qml`, `MediaPresentation.qml` and `MediaSeekBar.qml`. Capture the mini geometry and
  active leases first. Fail a transition between takeover types mid-switch and require coherent restoration on that
  display while the other remains usable.
- [ ] Inspect actual retained frames, controls, OSD priority and hidden-work counters. Require its
  [review](Verification.md) before introducing any [desktop host](Hosts.md). Expanded Media works with external
  providers too.

### 7.1 UI modes and glyph semantics

- [ ] **Two glyphs on the Media card switch to the player** (operator, 23 Dec: "a nice styled glyph on media when it
  exists to switch to SMP and to switch to SMP Full"):
  - **SMP** switches the app to [SMP Mode](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026), as
    the player was last seen: its window opens and the displays fade out. It needs a shape of its own that no arrow of
    ours has.
  - **SMP Full** opens Full mode on this display, inside the Dashboard. It is the arrow of the next box.
  - Both are drawn in the card's own glyph style, with tooltip, hover fade and keyboard, and follow theme and card size.
    They are there only while the player is available (the gate is open, and its Library and Playlist widget is on).
    Otherwise there is no gap, no greyed glyph and no cost, so today's card stays as it is.
- [ ] Mini/ordinary Media card gains **↗** diagonal-outward glyph. Expanded media view replaces it with **↙**
      inward-collapse glyph. Draw vectors in the existing semantic style, not Unicode glyphs with inconsistent
      baselines; separate hitbox, hover fade, tooltip and keyboard accessibility. Visualizer's future desktop **Pop
      Out** is **square + diagonal arrow** and represents a *different* action/window boundary.
- [ ] **Swapping arrow in the SMP title bar (full-player mock R1):** the full-player window's title bar carries the
  same swapping-arrow family: a down-left diagonal arrow that enters the Mini / Normal Media presentation (the compact
  player of §8.2), the reverse of the expand arrows. It is drawn in the same vector glyph family as the Visualizer
  card's fullscreen arrows and this section's glyphs (plan 01 M3c), not a separate icon set.
- [ ] A screen-wide adaptive Media experience uses existing Media track/artwork/transport/seek/volume/state truth,
      including correct source attribution. It **reflows** artwork, title, controls, playback details and optional
      canonical visualizer area instead of naïvely scaling the entire 420-ish mini card. Keep theme palette and
      round-trip to exact saved mini geometry.
- [ ] If Visualizers is not enabled, expanded Media still works as a media interface. If it is enabled, optional
      existing visualizer presentation may occupy a defined area, but it is still the **one** visualizer owner/render
      pipeline, not an independently running second visualizer. No product requirement to force Visualizers capability
      ON.
- [ ] Media and EB takeover on one display are mutually exclusive **presentation states**. Use one authoritative display
      takeover policy, not two flags that can both control background/widget admission; switching expansion types is an
      ordered exit/enter transaction with predictable persistence and safe restoration.
- [ ] Distinguish selected Media provider from the audio service. When Expanded Media shows another player, SMP is
      paused and keeps its queue and its place ([one switch](#42-source-and-media-provider-arbitration)); no implicit
      switch, queue reset or ownership transfer. The currently active source is labelled.
- [ ] Show OSD and genuine system-volume changes in existing lane; avoid overlay collisions with play/seek and album
      art; no extra volume poll. Existing Media double-click refresh semantics survive in mini and get a deliberately
      specified expanded action (not an accidental mode switch).

- [ ] Theme and skin context rule (document 05): ordinary Media stays ordinary when SMP is active or the provider is
      SMP; only a user-enabled `ordinary_media` target in a skin that explicitly supports it can replace its visuals.
      SMP Compact always reuses the same component with separate `smp_compact` context. Glyph artwork never alters click
      targets, commands or accessibility.

### 7.2 Technical and lifecycle gates

- [ ] Use the first plan's per-display wallpaper/transition admission receipt and widget fade/dormancy. Another display
      keeps unaffected transitions and widget services; one expanded Media doesn't globally deactivate visualizers or
      other providers.
- [ ] Preserve existing Media model/commands/service; switching mini↔expanded is retained presentation policy, not a new
      GSMTC controller or media query lane.
- [ ] Persist expanded-media intent in the canonical Dashboard settings, **not inside a media provider selection or
      visualizer mode preset**; restore only on eligible startup/Settings/monitor readiness. Ordinary Media widget
      geometry remains untouched.
- [ ] Handle Edit Save/Cancel, media source changes, two-display swap/target hotplug, repeated Settings open/close,
      no-source/error state, actual mixed DPI/screen sizes, input menu overlays and terminal retirement.
- [ ] Run **cross-feature** tests: EB expanded -> Media expanded, Media expanded -> EB expanded, either -> ordinary; no
      double hidden-widget scope or missing service leases, preserved single visualizer owner and image-batch
      accounting.
- [ ] Compare GPU/CPU/GUI frame-age with mini and collapsed baseline; no second renderer, no hidden full-size card still
      painting behind. Use native Quick QML tests and real two-display review at the final acceptance gate.
- [ ] **Gate:** Expanded Media in the Dashboard is accepted as independently useful, reversible and consistent with
      current themes/hit-testing. Only then begin the desktop window (step 9).
