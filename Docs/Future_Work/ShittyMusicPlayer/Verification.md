# Proof for every step, and the release (step 11)

## Summary

The proof every step owes and the release gate of step 11. It sets the dormancy, lifecycle and performance rules for
every step, lists risks, a planned test and verification matrix whose names are proposals, the handoff required after
each step, decisions that stay evidence-gated and explicit non-goals. A planned harness is never evidence of a pass.

## Index

- [Scope and status](#scope-and-status)
  - [0A.5 Dormancy: nothing costs anything when SMP is off](#0a5-dormancy-nothing-costs-anything-when-smp-is-off)
  - [0A.5a The operator's sound and drives](#0a5a-the-operators-sound-and-drives)
  - [0A.6 Lifecycle contracts](#0a6-lifecycle-contracts)
  - [0A.7 Performance budgets](#0a7-performance-budgets)
  - [0A.8 Risks](#0a8-risks)
- [Full view visual checks](#full-view-visual-checks)
- [11. Automated test/verification matrix (names below are
  PLANNED)](#11-automated-testverification-matrix-names-below-are-planned)
- [12. Change-acceptance discipline and deferred risks](#12-change-acceptance-discipline-and-deferred-risks)
  - [Required implementation handoff after each milestone](#required-implementation-handoff-after-each-milestone)
  - [Decisions that must stay evidence-gated](#decisions-that-must-stay-evidence-gated)
  - [Explicit non-goals](#explicit-non-goals)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

Use the affected rows at each checkpoint. [Re-entry](Reentry.md) identifies existing test entry points.
The SMP-specific names in §11 are proposals. Never infer a pass from a planned harness or a source audit.

### 0A.5 Dormancy: nothing costs anything when SMP is off

Prove at every step (`test_smp_cross_product_dormancy.py`, planned; `tests/test_smp_gate.py` holds the imports now) and
record in the handoff:

- gate off (Standard, Dashboard without `--smp`): zero new modules on the common Quick import and on Settings open
  (import scan), and `_srpss_audio_core` never loaded; zero new QObjects, threads, COM objects, SQLite handles, audio
  devices, SMTC sessions;
  a transition's and a Visualizer mode's frame cost unchanged (`Docs/Reference/Benchmarks.md` names the tool for each);
  the family absent from the catalog's available set.
- gate on but family OFF: the catalog row exists; no client, and no music's process, so no library, no DB open, no scan
  thread and no `PlaybackService`, until a real consumer leases the client; the player's side of Settings is absent when
  the family is inactive. Once activated, its tabs build lazily; opening one starts the music's process for its values
  ([14.0, 4](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)), which then
  opens no library, scans nothing and asks no device. Until the family exists (step 7), `--smp` alone makes the player
  available.
- panes hidden, no playback: per-display views released; the media host's library rests and closes its connections; no
  polling, no filesystem watcher. A song that ends opens the library for the one write that counts it.
- displays off: playback continues (audio is not presentation); SMP presentation parks like any display content, and the
  Visualizer parks with its analysis, its session ended ([one rule for hidden
  work](../Pause_Controls_and_Hidden_Work.md)); no toast, no HUD animation while parked.
- SMP-only build: image-saver workers, wallpaper transitions, screen capture, monitor stagger, Reddit/Gmail/Steam
  families are never imported (payload reachability report at step 11).

### 0A.5a The operator's sound and drives

Operator, 23 Dec 2026: "While working and testing my audio is not to be interrupted, hijacked or have anything coming
out of my system unless I explicitly okay it at once off points and at all those points it must be soft sounds". And:
"All work must not create I/O churn/waste and any that does should be pushed to D: and not an SSD drive. Library widget
and features must be very gentle on SSDs but still get the job done."

**Sound, while we work**

- [ ] Every test, tool and measurement plays into **memory**: the core has an output that renders on a test clock. It is
  the default everywhere outside the finished product.
- [ ] No test, script or builder opens a real output device on the operator's machine, not even silently. The lead may,
  for a technical reading that memory cannot give (their standing yes, 27 Dec 2026): rarely, softly, briefly, shared
  with what else plays, and recording our own program's output only, never another's. Exclusive use needs their yes to
  that one run. The core refuses unless the caller names the run's consent.
- [ ] A run with consent is **soft**: a limiter behind everything holds it at -40 dBFS peak or less, it starts from
  silence with a fade, and the system's and other programs' volume are never changed.
- [ ] Exclusive output takes the device from everything else, so it needs a yes of its own that says so.
- [ ] **How the operator hears their music in a run from source** (step 5; settled by the lead, 2 January 2027): the
  development entry loads the test player's own module ([06, section 11](06_Audio_Core_Design.md#11-both-systems)), and
  their press on Play is the consent. Tests, tools and builders keep the memory output. `test_smp_no_sound_here.py`
  knows one place that may send a press today; it learns the second one with its control, and no third.
- [ ] WSL is no way round it: WSLg's sound server plays on the Windows speakers. Linux tests start a server of their own
  with a null output, or use the memory output.

**Drives, while we work** (C:, F: and X: are SSDs; D: is a hard disk)

- [ ] Test music, reference decodes, render output, databases and logs of the player's work go to
  `D:/Temp/Scratch/SRPSS/audio_core/` and are removed when done. The library's database tests have a root of their own
  ([3.3](Workspace.md#33-persistence-layout-and-initial-db)). Core builds run on GitHub.
- [ ] Reference files are generated or decoded into memory where they fit; nothing is written twice to be compared.

**Drives, in the product**

- [ ] Looking at the library reads folder entries, sizes and dates; a file is opened only when it is new or changed. No
      watcher and no scan without a reason: the user asks, or [the start](Library_Store.md#6-scanning) where the setting
      says so.
- [ ] Content hash, loudness and waveform come from a [pass of its own](06_Audio_Core_Design.md#measuring-a-song) over
      the file, behind everything else, the first time a song is played. A pass over a whole library for loudness and
      waveforms runs only when the user starts it, one file at a time, and says what it will read. For [a song's
      identity](Workspace.md#song-identity) there is none.
- [ ] Writes are gathered into one transaction. The position is written at pause, stop, track change and exit, and while
      a song plays once a minute at most, so that a crash costs no more than a minute of a long one. A play is counted
      once, at the song's end or when it is left.
- [ ] The artwork cache writes an image once, has a byte limit and never rewrites what is unchanged.
- [ ] A test counts bytes: an hour of playing and an unchanged rescan of 50,000 tracks. Goal: under 1 MB written in the
  hour, nothing written by the rescan.

### 0A.6 Lifecycle contracts

- The music's process ([Reentry §2A](Reentry.md#2a-one-player-per-user-session)): started by the first thing asked of
  it, ended with the last window of the Dashboard or the player ([when it runs, and its
  end](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026)). A window that hangs or is killed does
  not stop the song.
- The client, the app's link to it (P2): created on the first lease, retired at terminal `cleanup`; display generations
  lease and release; a stale generation's lease cannot send a command; Settings teardown (Dashboard) keeps the link.
- Exactly one `PlaybackService`, one `QueueController`, one command queue (manual, media keys, SMTC inbound,
  Media widget are adapters); command completion is observed, never assumed.
- The core writes the sound once into the ring, with the clock that says when each block is heard, and the Visualizers'
  existing analysis lane reads it ([built](06_Audio_Core_Design.md#what-the-visualizers-hear) `[~]`); source selection
  is explicit (§4.2); never both decoded PCM and WASAPI loopback of the same audible track.
- Pop Out / dock: [the Visualizer begins anew](Hosts.md#visualizer-starts-anew); never two at once.
- DB: the media host is the only writer ([rules](Workspace.md#33-persistence-layout-and-initial-db)),
  worker-thread-owned connections, bounded busy timeout, backups before migrations; a second host that must not start
  and a host killed in the middle of a write are tested in step 6.

- The player's Settings extend the accepted [shared session](Settings.md) with player-specific transactions.
  Test stale callbacks, retained presentation and required teardown independently.
- [ ] **Visualizer during live Settings (operator, 7 Nov, binding):** with SMP's live Settings the Media widget and
  playback stay visible and playing, and the Visualizer will usually have been on. While Settings is open the Visualizer
  **pauses into dormancy**: parked, its capture/analysis lease released or idle, no ticks, no Visualizer GPU work, zero
  cost by the overhead benchmark. When Settings closes it **resumes successfully**: same mode, preset and camera, a
  fade-in rather than a pop, no stale frame, the beat engine re-admitted. Exactly one Visualizer and one beat engine may
  exist at every instant, including across the open/close edges; never a second instance for a Settings preview. The
  parking, the dimmed look and the return are [Idle or
  Pause's](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec) (decision 22, built), and the
  close is the saver's: [every kept close renews the Visualizer](../../Contracts.md) from the store behind the closed
  gates, so a setting changed meanwhile is simply there. It never resumes warm. Acceptance:
  - repeated open/close cycles with music playing (Visualizer on, every mode family 2D and 3D) keep the media state;
  - a dormancy proof while Settings is open (overhead benchmark: Visualizer rendering/Python calls 0);
  - a capture over the close: no old or empty frame, the same mode, preset and camera, a fade in and no pop. The first
    frames are those of a new session, not of an uninterrupted run;
  - a negative control: the Visualizer left ticking while Settings is open fails the dormancy check.

**Distinguish display sleep from Settings.** Both park the Visualizer with its analysis, and neither touches playback.
Display sleep also parks all presentation and ends the Visualizer's session; a player Settings session parks it warm
until the close renews it, and keeps the Media widget visible. For overlap, exercise both event orders. Closing one
scope cannot release the other's hold. What comes back is a new session in both cases.

### 0A.7 Performance budgets

| Budget | Target | Measurement |
| --- | --- | --- |
| audio underruns | 0 in a 30-minute soak at every supported sample rate, shared and exclusive mode | backend counters and mode-specific capture (§13) |
| decoded-PCM to audible latency | measured per device and applied as the analysis timestamp offset; error ≤ 10 ms | measure a click track against PCM timestamps at a valid capture point (§13) |
| visualizer budgets | unchanged (`Visualizer_Change_Checklist.md` §1C); immersive at 4K uses plan 01 §0.7 | `tools/visualizer_live_check.py` with the SMP PCM source and with external WASAPI |
| GUI thread | no stall > 16 ms during scan, search, scroll, art decode (stall sampler); list delegates virtualised | `--gui-stall-stacks` sidecar |
| library scan | ≥ 200 files/s metadata-only on local SSD is the existing reference target; measure/report HDD rate separately without pretending it has SSD seek behaviour; cancellable within 100 ms | default scan/read/write fixtures at `D:\Temp\SRPSS\SMP_Library_Tests\<run-id>`, device type recorded |
| art cache | bounded by bytes (default 256 MB) and count; thumbnails decoded off-GUI | cache stats in the handoff |
| DB queries behind the panes | p95 ≤ 20 ms for common indexed search/filter/sort/page queries on 50,000 tracks, including scanner load | query-plan + realistic query benchmark |
| larger-library reads | p95 ≤ 50 ms for common bounded pages at 250,000 tracks, excluding artwork decode | cold/warm query corpus with stable pagination |
| DB-only bulk edits | p95 ≤ 100 ms for a committed 100-track field/group/playlist operation is the SSD reference budget; benchmark/report HDD result independently rather than weakening durability or hiding slow commits; file-tag writing measured separately | edit + revision + rollback benchmark with DB/WAL on `D:\Temp` |
| idle footprint with SMP on, nothing playing, panes visible | ≤ the ordinary widget set + the DB handle; no timer | `--usage` sampler |

### 0A.8 Risks

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Native real-time playback underruns or blocks on Python, decoder, render or GUI | medium | high | event-driven WASAPI engine; preallocated bounded PCM buffers; decode ahead on separate native workers; callback no GIL, allocation, I/O or blocking locks; underrun/latency counters and §13 soaks |
| Native codec/DLL, license or packaging drift | medium | high | pin the decoders' sources with their hashes and read each licence on the build machine; decode fixture corpus; deterministic frozen-build dependency/payload checks; narrow replaceable decoder seam |
| a second program writes the library's database | low | high | only the media host opens it for writing, behind the lock of the library's folder; a test starts two hosts at once |
| playback dies with a window or with Settings teardown | low | high | the music is a process of its own; the client is leased and outlives a display generation (P2, step 5) |
| The player's settings bloat Settings or copy the hidden-owner pattern | medium | medium | P1 registry; §14 pills; no hidden QWidgets |
| artwork writes into the user's music folders | medium | high (user data) | [Save Artwork](Library.md#save-artwork): only by choice, never over a file, its source kept in the library |
| third pane identity creeps in (queue, now-playing) | medium | medium | §3.2: queue is a view inside the playlists pane; a third top-level identity needs the operator |
| Windows' media controls in the frozen build | low | medium | `ctypes` only, no package; seen in the first built product; playback never depends on it |

<a id="release"></a>
**Step 11 | Release/product acceptance**

- [ ] Standard and Dashboard source tests, SMP native tests, 4-run cold/warm/Settings/stop soaks, library
      migrations/backups, real hardware codecs, GPU load and idle footprint; test Dashboard and SMP on one media host
      and its library, under isolated roots.
- [ ] Source-proven build payload reachability report and explicit dependency pins. Use the then-authorised product
      build and installer route for SMP, Dashboard and Standard; review actual Nuitka reports for added Qt, codec and
      metadata payload.
- [ ] Update `Spec.md`, focused Docs/Reference and Docs/Contracts for actually accepted new owners, plus
      `Docs/TestSuite.md` and user-facing README. Do not keep stale parallel proposal assertions as destination
      authority.
- [ ] **Switch player** ([contract](Media.md#player-drawer), steps 5, 8–11). Exercise Spotify, SMP, two sessions of one
      app, an unfamiliar app and a session vanishing under the pointer. Verify the exact command recipient, no auto-play
      on focus, no self-session, no stale art or lyric line, one analysis owner and no external library entries. Include
      denied pause, local open failure and rapid switches. Capture opening, selection, interruption and closing in each
      presentation. Check logo identity, stable button positions, no duplicate click and no stale image. Hide and
      restore the part in swapped, narrow, vertical and tiny layouts. Check high DPI, reduced motion, keyboard and menu.
      Run the Dashboard's small player and Full view, and both modes of the installed standalone build, with an empty
      library. Start on Spotify, add local fixtures, browse without switching, play a playlist item, return to Spotify
      and verify retained queue and position. Check [track data proofs](Track_Data.md#acceptance) at their respective
      steps.
- [ ] **Gate, step 11:** usable standalone player, no screensaver/Dashboard contracts weakened, no two visualizer
      implementations, zero unverified performance/codec claims.

- [ ] First repeat the relevant [audio tests](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) and [storage recovery
  tests](Workspace.md) outside packaging. Recheck device timing, exclusive-mode evidence and the 30-minute matrix
  independently.
- [ ] Record import and payload differences for Standard, Dashboard and standalone. Inspect the actual
  installed executable, native module path and identity, its dependencies and the available decoder set.
  A sibling DLL, an import probe or a source-only run cannot prove inclusion or reachability.
- [ ] Exercise the same library from real Dashboard and SMP products as clients of one media host, under isolated roots.
  Kill a client while its change is under way, then the host in the middle of a write; reopen, verify committed state
  and reject stale actions. Exercise close and restart with a missing audio device. Retain a tested migration and
  restoration path.
- [ ] Review [release activation](Reentry.md), approval and unsupported capabilities explicitly before lifting `--smp`.
  Recheck dormant cost after the change, including profiles where a family remains off.

## Full view visual checks

Use the [Full design](04_Full_Player_Mock_2026-11-11.md#4-full-view-design) at the steps that introduce each part.
Keep a small set of representative combinations, then vary one stressor at a time. Use a private desktop or
offscreen captures and memory audio. Measure transitions before showing evidence. Save stills, timing and
failure cases by layout, theme, scale and content. These are planned checks, distinct from illustrative art.

- [ ] **Appearance.** Compare Miami Afterdark, Matte Graphite, light and saturated Two Tone looks. Include
  plain, strongly translucent over a busy picture, smoked, sharp and heavily rounded examples. Inspect
  typography, contrast, shared-edge seams and four-way joins at 100, 125, 150 and 200 percent. Repeat after
  flips and swaps. Compare a theme preview with the populated player. Check hover, focus and disabled ink.
- [ ] **Arrangements.** Try the four starts and a rearranged one. Move transport through top, bottom, both
  rails and tiny controls. Exchange artwork and Visualizer, flip text and picture and take either to nearly
  the whole window. Test a thin horizontal strip, portrait, square, landscape and ultrawide with Concrete Rain,
  Bubble, Extruded Bubble, Neon Lake, Waveform Ribbon and a quiet spectrum. Check the real scene framing,
  glyph access and viewport. No stretch, lost subject, black frame or reset when the shape changes.
- [ ] **Artwork.** Use square typography to the edges, round objects, extreme panoramas, a tall portrait,
  two people near opposite edges, off-centre faces, illustrated covers, rotated files and missing or late art.
  Verify complete box coverage and circular shapes staying circular. Compare centre and subject-aware crops
  at matched zoom. Count avoidable face cuts and lost lettering. Reject unstable crops or any extra work on
  the drag path. Check detail inspection, thumbnail consistency and replacement by a sharper cached version.
- [ ] **Real collections.** Exercise 10,000 tracks, mostly absent artwork, long classical titles, mixed scripts,
  featured artists, duplicate titles, multiple editions and a multi-hour book. Combine active playback with
  multiple selection, keyboard focus, hover, a repeated queue entry and a missing file. Test history, reordering,
  filtering, clearing, Back, list/grid changes and return to the playing item. Check empty, partial, disconnected,
  damaged and preparing states. Verify no text movement as times, actions or scrollbars change.
- [ ] **Slides and fades.** Reverse a drawer and change tabs midway through a slide. Catch a moving pane,
  swap it and fold a neighbour. Check position continuity, no overshoot, no blank edges, no lag under the
  pointer and a single settled destination. Inspect the title bar junction with rails on both sides.
  Exercise hover reveals and required handover fades without stacking transitions. Repeat with reduced
  motion and motion off.
- [ ] **Motion.** Browse across a join. Rapidly skip white, black, red, cyan, similar and missing covers. Test accent
  and environment separately and together. Pause, resume, minimise, restore, change scale, switch Small/Full and move
  between displays. Measure frame luminance and stale images alongside audible identity, cadence, input latency, queue
  depth and audio continuity. Compare against the same workload at rest and after repeated changes. Include motion
  disabled. No catch-up burst, extra steady passes or stale resources when settled. Apply the [live drag
  budget](Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live).
- [ ] **Editing.** Repeatedly cross the same folding threshold while searching, dragging, seeking and navigating
  by keyboard. Try a refused split, a swap, a child resize, a full flip, undo, cancel, save and slot restore, and
  outside Edit a move, a swap and a size in [both cases](Hosts.md#live-geometry).
  Compare visible item, scroll offset, focus, metadata alignment, target bounds and saved proportions.
  Confirm that unrelated settings, the audio clock and the Visualizer's private state survive.

## 11. Automated test/verification matrix (names below are PLANNED)

Use behavioural assertions, native retained pixels and real transactions. No tests of mutable preset values, source text
or authored defaults. **Every library DB test** follows [§3.3
isolation](Workspace.md#33-persistence-layout-and-initial-db) under the explicitly owned D: run root; where there is
none (GitHub, Linux) the small cases run in a temporary folder. Use the project virtualenv, CLI and sidecars. Keep tests
focused and offscreen where possible. Broaden at a meaningful risk boundary. Confirm current build instructions before
dispatch. This plan triggers no build, installer, audible playback or product changes.

| Proposed test/harness | Required assertions | Step |
| --- | --- | --- |
| Built as `native/audio/check.py`, the judge and `tests/test_audio_module_build.py` ([06, proof](06_Audio_Core_Design.md#12-proof-and-licences)) | Headless: shared output counts underruns and a stalled GUI causes none; decode and probe (tags, duration, art, format) match references; packet hash stable across rename and retag; R128 matches the EBU test signals; peaks; a stalled ring reader never blocks the render thread; MMCSS registered; state wakes Python by OS event with no polling timer; lazy load | Steps 1 to 3 |
| `test_music_workspace_family.py` | Exactly one family/one Settings entry/two pane descriptors, independent visible/size/route, disabled import dormant | 7 |
| `test_music_workspace_qml_native.py` | Two independent Quick rectangles and hit/Edit mapping, mixed DPR, drag/resize/slot/undo, hidden restoration, no binding warnings | 7 |
| `test_music_workspace_storage.py` | DB outside JSON settings, isolated root, migration/restore, one writer beside its readers, a second host refused, a host killed in the middle of a write, no GUI I/O | 6 |
| `test_music_library_scanner.py` | Bounded scan, duplicate roots/symlink/permissions, cancellation/generation, missing/rename identity (one that fits, several, none), no whole file read, no song writes | 6 |
| `test_music_playlists.py` | Create/rename/reorder/delete, stable IDs and ordering, queue vs playlist independent, missing entries and restart | 6 |
| `test_music_playback_service.py` | The media host's ownership, exactly one service, play/pause/seek/device/shutdown, files and folders over the pipe, lifecycle and event revisions | 5 |
| `test_smp_single_player.py` | Two programs with a window, one media host: it holds service, queue and DB writer, both are clients over the versioned pipe with shared-memory PCM; the screensaver build never starts it; its end fades, saves queue and position, and the next start restores them without auto-play; never two outputs | 5, 10 |
| `test_pause_never_pauses_playback.py` | Every pause reason in every build leaves playback, queue and position untouched; SMP profile and the Dashboard's Full view: only the Visualizer parks, its quiet state replaces the PAUSED overlay, Settings is non-modal | 5, 7, 9, 10 |
| `test_smp_visualizer_sound.py`, `test_visualizer_sound_source.py`, `tools/visualizer_replay/player_sound_gate.py` (all built) | Single source/PCM timestamp/epoch, source switch, no double loopback, latest-state and inherited reactivity numerical parity | 4 |
| `tools/music_backend_native_smoke.py` | Supported Windows codec matrix, seeks/duration/output device, visual latency, audible continuity across UI destruction | 3, 5 |
| `test_music_groups_and_favorites.py` | Track identity, many groups for one song, two windows at once, rename, bulk edit, favorite preservation; bookmarks: name, colour, the theme's own colour, a move, undo | 7 |
| `test_music_artwork_cache.py` | Precedence, decode/cancel/caps/invalid art, thumbnails/mosaics, a tiny `folder.*`, source rev replacement and bounded disk use | 7 |
| `test_music_metadata_edit.py` | Write opt-in only, backup/round-trip/unknown-tag preservation, safe failure, portable group explicit import/export | with tag writing |
| `test_music_online_lookup.py` | User opt-in, safe matching/confidence, MusicBrainz rate/UA, network cancellation and offline fallback | with online lookup |
| `test_music_provider_arbitration.py` | Internal vs GSMTC, current selection independent of audio service, no self-loop, ext source/volume correctness | 5 |
| `tools/music_smtc_windows_smoke.py` | SMTC publication by the music's process, which shows no window; media keys/metadata/timeline, exactly one handler, proper unsubscribe | 5 |
| `test_dashboard_full_view.py` | ↗, [the menu's row](Media.md#full-view-in-the-menu) over its two cards and over no other, and the way back under a song; displays, widgets, providers, pictures and transitions are gone, and [no more is done than in the SMP build](Hosts.md#like-an-smp-build); close and shrink both bring the Dashboard back | 10 |
| `test_smp_full_mode_qml_native.py` | Source labels, control hitboxes/OSD priority, large/portrait/DPR geometry, no stale QML | 9 |
| `test_smp_profile_defaults.py` | Explicit third-profile default/settings/data-root + test isolation, reset/import/export, no Normal/Dashboard corruption | 5 |
| `test_smp_desktop_hosts.py` | [A normal window](Hosts.md#a-normal-window) in the SMP build, Small and Full, and for the Dashboard's full view; compact/full/immersive focus/snapping geometry model, separate panes, no screensaver engine; one native Visualizer host | 9, 10 |
| `test_smp_visualizer_rests_unseen.py` | [Nobody sees it](Hosts.md#nobody-sees-it): minimised, cloaked, covered, its tab behind; not for a strip that is left; back within a second and a half; no look while nothing plays or the window is in front | 9 |
| `test_smp_visualizer_goes_on.py` | One Visualizer through fifty moves, sizes, snaps, full screens and slots, then the [poison tests](Hosts.md#visualizer-goes-on); the control: one that keeps an old size or an old sound is found | 8, 9 |
| `test_smp_popout_transfer.py` | Separate QQuickWindow lifetime, one Visualizer at every moment, begun anew on both ways, back where it was if the window cannot be made; Alt+Tab/hotplug | with Pop Out |
| `test_visualizer_surface_item.py` | The one surface item in every host; one live host per controller at every instant; the Studio's own instance unaffected; attach, quiesce and detach owned by the item | 8 (P3) |
| `test_smp_environment_source.py` | Per-monitor wallpaper and fit; the change event re-reads with no polling; artwork crossfade; Theme fallback; Live Desktop offered only when windowed; no compositor or photo engine constructed | 9 |
| `test_smp_mini_player.py` | The Media card body, edge and taskbar snapping, always-on-top toggle, idle fade, tray; no pause reason dims or stops it | 9 |
| `test_smp_power_requests.py` | System-required only while playing; display-required only for immersive fullscreen while playing; the mini player alone never blocks the screensaver; cleared on stop and exit; Linux inhibitors match | 5 (system), 9 (display) |
| `test_smp_desktop_files.py` | Single instance forwards files; Explorer verbs; drag and drop; resume without auto-play; M3U8/PLS/XSPF round trip; MusicBee import | 11 |
| `test_smp_live_settings.py` | Preview/Cancel/Apply side-effects, no hidden tab instantiation, continued music, resource fence, scoped rollback | 7 |
| `test_smp_cross_product_dormancy.py` | Fresh Standard/Dashboard import startup: zero SMP backend/DB/audio SMTC work; repeated generations/resources bounded | Every step |
| `tools/visualizer_live_check.py` + accepted replay and the stored references | Active-gaming/source/render frame freshness and gold reactivity with SMP PCM and external WASAPI | 4, 8, 11 |

| Additional planned proof | Required assertions | Step |
| --- | --- | --- |
| Scoped skin loader | Invalid ZIP or asset rejected atomically, opted-out targets unchanged, no action or geometry changes | deferred, with [skins](05_Theme_Skin_Studio.md) |
| Full mode layout | Generated edits tile without overlap or duplication, parity with Arrange and reversible folding | 8, 9 |
| Studio exchange | Gesture history, preview isolation, deterministic export and clean production reimport | after the release |

**Operator-only physical items, minimized:** a small number of *irreducible* Windows outcomes: visually approving real
expanded Media and SMP desktop/Pop Out layout; providing physical capture access when automated hardware probes cannot
establish the output; checking Windows snapping, native SMTC keys and foreground toast behaviour. Most geometry,
integrity, background work, provider arbitration and restart/save/restore must already be automated. Operator only runs
frozen product/installer builds upon explicit choice. Document measured failures instead of asking for repeated
exploratory manual tests.

<a id="handoff"></a>
## 12. Change-acceptance discipline and deferred risks

### Required implementation handoff after each milestone

1. Record the changed files, actual schema and descriptor owners, and the reason for each change.
2. Repo commit/reference and focused tests **actually executed** with precise pass/fail; failed tests stay failed, do
   not mark `[x]` by inference.
3. Ownership account: per-profile services/imports, per-display panes/QML roots, controller/DSP/audio lanes, pending
   tasks, audio output, Windows listeners, DB connections and GPU resources, before/after acceptance.
4. Persistence account: which keys changed, which never change (other profile/visualizer presets/layout), write
   transaction vs live presentation, migration and rollback.
5. Quantitative performance: GUI frame delivery, audio underruns, latency/source age, widget dormant costs, background
   scanning, QML retained item counts, DB scan throughput, cache bytes, present/absent GPU load.
6. Open issues classified **blocking** vs **optional later**. Native operator test list only where physical evidence
   cannot be automatically supplied.

### Decisions that must stay evidence-gated

- **Native audio engine is a decided architecture, not a trial:** its core is built first, headless
  ([03](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#mc-native-media-core)), and step 5 puts it behind
  `PlaybackService` in the music's process. Evidence gates select implementation details (buffer period, device policy,
  codec support, DSP kernels) but cannot silently replace this with a temporary Qt Multimedia player. The decoder
  dependency remains replaceable; do not create a second Visualizer DSP/clock or bind real-time output to the GPU core.

- **Full mode's layout:** should be responsive scene layout using existing Media data; naive uniform scale is
  explicitly insufficient for a large readable transport UI.
- **Live Settings.** Reuse accepted session policy. Admit only demonstrably reversible previews. Keep
  controlled and deferred work with the actual resource owner.
- **Rendering.** Use the existing native QRhi backend policy. Temporal upscaling and frame generation need
  independent admission. They cannot justify a player-specific renderer or relaxed audio response.

### Explicit non-goals

No test on an AMD or Intel graphics card, nor on a native Linux machine ([the
rule](../../Guardrails.md#hardware-we-never-have)). What can be shown on this PC's card and in Debian stands for them.

No podcasts or radio before their own step (the last one, [plan
02](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)), no auto-lyrics scraping,
no mandatory online artwork, no built-in account sync, no Spotify/music streaming decoder, no global audio player
autostart in Standard SRPSS, no duplicate visualizer implementation, no forced media-provider takeover when SMP plays,
no general-purpose compositor rewrite, no provider-specific UI fork, no speculative universal codec support.
