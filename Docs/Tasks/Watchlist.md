# Reopen only on matching evidence

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The watchlist of observations to make during normal use, reopened only on matching evidence. Entries cover test reds
seen once, display and monitor power and wake behaviour, Steam and feed observations, Neon Lake and Bubble oddities, the
saver on the locked desktop, and installed builds as an ordinary user. Each entry is deleted when its evidence closes
it, and only the frozen release gate has boxes.

## Index

- [5. Watchlist (observe during normal use; reopen only on
  evidence)](#5-watchlist-observe-during-normal-use-reopen-only-on-evidence)
  - [Native first-draw variance under load](#native-first-draw-variance-under-load)
  - [Debian diagnostic teardown crash (3 Dec)](#debian-diagnostic-teardown-crash-3-dec)
  - [Test reds seen once, never reproduced](#test-reds-seen-once-never-reproduced)
  - [UI frozen after closing a Studio, recovered by itself (operator 6 Nov 21:56,
    Extruded…](#ui-frozen-after-closing-a-studio-recovered-by-itself-operator-6-nov-2156-extruded-bubble-wine-ice-acrylic)
  - [R-192's enclosed axis (physical topology)](#r-192s-enclosed-axis-physical-topology)
  - [Freeform fullscreen shell composition (Sphere / Extruded
    Spectrum)](#freeform-fullscreen-shell-composition-sphere--extruded-spectrum)
  - [Intermittent freeform cursor/Visualizer trapping (operator, 1–2 Dec; ES /
    Sphere)](#intermittent-freeform-cursorvisualizer-trapping-operator-12-dec-es--sphere)
  - [Extruded Bubble response during sustained playback (operator, 23
    Nov)](#extruded-bubble-response-during-sustained-playback-operator-23-nov)
  - [Engine worker and platform (reopen only on evidence; no simple test
    exists)](#engine-worker-and-platform-reopen-only-on-evidence-no-simple-test-exists)
  - [Waveform's very first start on OpenGL (known limit)](#waveforms-very-first-start-on-opengl-known-limit)
  - [Neon Lake (`shockwave_grid`) camera step on real music
    (pre-existing)](#neon-lake-shockwave_grid-camera-step-on-real-music-pre-existing)
  - [Neon render tests load-sensitive under parallel runs (5-6
    Nov)](#neon-render-tests-load-sensitive-under-parallel-runs-5-6-nov)
  - [4x MSAA repeat-render noise (driver, 5 Nov)](#4x-msaa-repeat-render-noise-driver-5-nov)
  - [Display Settings capacity (physical hotplug)](#display-settings-capacity-physical-hotplug)
  - [R38 hover display-transfer glyphs (physical topology)](#r38-hover-display-transfer-glyphs-physical-topology)
  - [Steam Games You Follow images](#steam-games-you-follow-images)
  - [Steam artwork 404](#steam-artwork-404)
  - [Monitor power/wake](#monitor-powerwake)
  - [Refresh contention](#refresh-contention)
  - [Two GUI stalls the trace could not attribute (the operator's run, 18 Dec 17:28:22-24,
    D1)](#two-gui-stalls-the-trace-could-not-attribute-the-operators-run-18-dec-172822-24-d1)
  - [15 s usage-sample hitch (unexplained, not reproduced)](#15-s-usage-sample-hitch-unexplained-not-reproduced)
  - [Cross-display Media shortcuts](#cross-display-media-shortcuts)
  - [Music recorder](#music-recorder)
  - [Helper breadcrumb diagnostics unavailable](#helper-breadcrumb-diagnostics-unavailable)
  - [GitHub Remote builds](#github-remote-builds)
  - [Bubble / Extruded Bubble "terrible performance" reports](#bubble--extruded-bubble-terrible-performance-reports)
  - [Displays off -> presentation pauses entirely, resumes clean (needs the machine's
    own…](#displays-off---presentation-pauses-entirely-resumes-clean-needs-the-machines-own-screen-timeout)
  - [The primary monitor off while the saver runs on the other (needs the operator's
    main…](#the-primary-monitor-off-while-the-saver-runs-on-the-other-needs-the-operators-main-monitor-to-go)
  - [A wake from Windows' own display timeout](#a-wake-from-windows-own-display-timeout)
  - [Feeds refreshed twice after a layout load (seen once, 14
    Dec)](#feeds-refreshed-twice-after-a-layout-load-seen-once-14-dec)
  - [The saver on Winlogon's own desktop (what the private desktop cannot
    reach)](#the-saver-on-winlogons-own-desktop-what-the-private-desktop-cannot-reach)
  - [Installed builds as an ordinary Windows user (no such account or fresh install exists
    to…](#installed-builds-as-an-ordinary-windows-user-no-such-account-or-fresh-install-exists-to-test-on)
  - [Frozen release gate (operator scheduled)](#frozen-release-gate-operator-scheduled)
  - [A window's end held by the driver's compiles (R-312)](#a-windows-end-held-by-the-drivers-compiles-r-312)
  - [Accepted work, physical scenarios left to a report](#accepted-work-physical-scenarios-left-to-a-report)
  - [Conditional evidence only](#conditional-evidence-only)

## 5. Watchlist (observe during normal use; reopen only on evidence)

- Every entry is an observation or a fix owed on evidence; delete an item when its evidence closes it. The frozen
  release gate is the only box here.

#### Native first-draw variance under load

- Reopen if paired owner pixels diverge again or ordinary warm-up presents a wrong input. Compare activation,
  logical revision, warm units, prime state and drawn bind at first divergence. In the 12 Dec Sphere failure
  (`logs/pytest_chunked/20261212_095309_f396ecee` batch 15) identical revisions had 0 versus 1 draw.
  Later traces showed different pending counts even with priming complete, but did not reproduce that mismatch.
  Diagnostic paired replay alone cannot establish ordinary scheduling correctness.

#### Debian diagnostic teardown crash (3 Dec)

- **SIGSEGV:** one source Vulkan take with a rejected per-frame queued background observer crashed in PySide queued
  signal delivery at shutdown. The retained synchronous observer passes the repeated take; the exact crash owner is
  unproved. Do not restore the rejected observer or generalize a Qt lifetime fix. Reopen only with a repeat and
  receiver/lifetime evidence. Receipts and boundaries are in `Docs/Historical_Work/Linux_Native_Core_Investigation.md`,
  product-route proof admission correction.

#### Test reds seen once, never reproduced

- Three failures in one long 21-file run (the 1B.8 material track; none in any order of its files); an access
  violation in `tests/test_visualizers_fullscreen_mode_pill.py` after overlay_settings, fullscreen_edit and overlays in
  one process; `test_waveform_studio_theme.py`'s Matte Graphite accent text at 2.12 against 4.5 (passes alone); the
  Oscilloscope reflow clip-smoke red (keep captures and the owner-resolved vertical geometry before judging the lit-row
  oracle; the protected QSG/clip implementation stays). A recurrence goes to a fixer with its run order.
- `test_bubble_reactivity.py::TestBubblePlateauGuardrails::test_sustained_hot_section_does_not_pin_big_bubbles_near_ceiling`:
  28 big bubbles near the ceiling against 24 in batch 30 of the 7 Dec chunked run (log 20261207_151121); it passes alone
  and in that batch's order.
- `test_qtquick_visualizer_roundtrip_lifetime.py::test_visualizer_custom_transfer_retargets_same_owner_publication`:
  "deferred deletion" in batch 24 of the 13 Dec chunked run (log 20261213_232101_a7c059ac); it passes alone.
- `test_studio_tooltip.py::test_a_long_row_tip_wraps_inside_the_window_in_each_studios_theme`: "the long row tooltip
  never showed" once in a GPU-exclusive batch under the chunked suite's load (19 Dec, run `20261219_144323_d244583e`);
  passes alone and beside a second batch of six Studio files, twice. On a recurrence log each re-hover's target (its
  scene rect, the item under the pointer) to find what takes the hover, before touching the guard.
- `test_quick_backend_owner.py::test_the_rehearsal_window_renders_on_the_native_core_device_and_completes_its_start`:
  the probe process exited nonzero or printed no `PROBE` line once (19 Dec, minutes after the ABI 79 module was copied
  in, in a combined run with the upscale and Studio files; output not kept); the test alone ten times and its file
  three times all passed. On a recurrence keep the whole assertion message (the probe's stdout and stderr) and note
  whether the module or its pipeline cache was new.
- One transient Vulkan frame in Extruded Bubble's P repeat (19 Dec, the re-baseline,
  `20261219_capture_extruded_bubble`): a fresh player drew input 149 differently once, so that capture was refused; the
  same capture on the same module then passed all 5455 frames, and fourteen fresh players over inputs 0-199 agreed on
  every frame. On a recurrence keep that run's deliveries and `failing_frames` and rerun only the repeat on them before
  changing anything.
- **A test process stuck after its parent died (22 Dec, seen once).** One of four pytest processes over
  `test_waveform_beads.py` stayed alive 40 minutes after the script that started it hit its own 105 s limit and died:
  one thread, no CPU, about 105 s of CPU used, so it froze about when its output pipe closed. It was stopped without a
  dump. Not reproduced: 24 short runs (half with the pipe closed), and four processes over the same tests whose parent
  died mid-run, all exited. The saver was not seen to do this. If it returns: save
  `run_chunked._write_windows_timeout_dump` of it before stopping it (that dump holds the real process since 22 Dec),
  and read the last thread's stack.

#### UI frozen after closing a Studio, recovered by itself (operator 6 Nov 21:56, Extruded Bubble, Wine Ice Acrylic)

- Not reproducible offscreen; the incident, its cause and the remedy are in `Docs/Reference/Visualizer_Studio.md`
  section 4 ("Repaint at the reveal"). On a recurrence read the `[STUDIO] after reveal` lines (`presence.RevealWatch`,
  one-shot, removed at the first input to Settings: which window Windows sent the clicks to and the state at each step;
  "repaint since reveal: none" is the takes-input-but-never-repaints signature), then fix the owner they show, proven
  on the real SettingsDialog path.

#### R-192's enclosed axis (physical topology)

- A monitor with no exterior edge on an axis whose extent is not whole at its DPR (the middle of three in a row; the
  centre of a 3 x 3 grid) keeps Qt Quick's stretch there, and Borders To Edge's frame shows it;
  `test_the_enclosed_axis_stretch_is_recorded_not_hidden` records it.
#### Freeform fullscreen shell composition (Sphere / Extruded Spectrum)

**Context**

- Implementation and automated native sizing/grounding, orbit/placement contracts, wallpaper resource replacement,
  display-transfer return and ordinary restore checks are complete (expanded plan §0.6 owns the evidence).
- Actual covered-wallpaper Crossfade and full-shell appearance have no reported failure and are observations during
  normal use, not active Awaiting Validation debt.
- Reopen only on a concrete recurrence or failing automated control; do not request an operator run merely to close this
  completed slice.

#### Intermittent freeform cursor/Visualizer trapping (operator, 1–2 Dec; ES / Sphere)

**Context**

- The reproducible stale Alt-orbit handover defect is fixed and automated checks are complete.
- Proof and limits: `.artifacts/evidence/native_core/freeform_pointer/20261202_handover/slice_receipt.json`.
- The original intermittent physical confinement incident is not separately attributed; it is not an active validation
  blocker.
- Reopen only on a fresh recurrence or failing automated take, with native clip/grab facts at the first trapped edge and
  the orbit/adjust → Custom drag → save/close sequence.
- First seen on 1 Dec, 14:21:50–14:23:00; its log is no longer kept.
- Do not infer a leaked clip from a missing cancel log or attribute onset to the later overlay-close guard.
- No operator validation is owed merely to close this slice.

#### Extruded Bubble response during sustained playback (operator, 23 Nov)

- Reopen if a failing take reproduces a persistent relative delay against a good take with the same profile.
  The supplied log had frame delivery but no independent audio-output clock.
  Matched recorded PCM, actual D1 worker snapshots, 4K shell pixels and the Realtek loopback comparison found no
  sustained fullscreen-start phase shift. The controls detected deliberate late PCM and late shell motion with fresh
  frame stamps. Keep the playback ramp and R-219 optics. Align independently timestamped audio output with callbacks,
  EB target and shell radii, and swaps before considering a change. Receipts are under
  `.artifacts/evidence/visualizers/extruded_bubble/fullscreen_start_latency/` and
  `.artifacts/evidence/visualizers/extruded_bubble/response_pixel_radius/20261123_live_d1_cold_124/REPORT.md`.

#### Engine worker and platform (reopen only on evidence; no simple test exists)

- Linux engine-worker verification from the admitted port is recorded in [`Linux_Plan.md`
  §2](../../Linux_Plan.md#2-open-work): Debian WSL2 transport/worker, packaged
  identity and software-Vulkan product execution passed. Residual provider/distribution checks remain there; reopen the
  engine worker here only on new product evidence. `--viz-in-process` remains the diagnostic escape. No duplicate
  Watchlist dispatch.

#### Waveform's very first start on OpenGL (known limit)

- With no shaders of the driver's kept yet it draws after 31 s, and the window stands meanwhile (the clock's timer had
  gaps of 2 to 4 s); the next start draws after 6 s. OpenGL is the last resort and prepares nothing (operator, 26 Dec).
  Owner: none. No work.

#### Neon Lake (`shockwave_grid`) camera step on real music (pre-existing)

**Context**

- Preset 1 on 1985_loud1 between 42.054 s and 42.075 s: the whole land shifts ~8 px down in one frame and stays (mean
  step 8.5/255 against ~1.3; replay parameters and presentation identical across the two frames, Terrain Reaction bands
  smooth).

- Find the owner (camera floor / reaction normalisation) with `tools/neon_lake_capture.py --clip ... --start 41.9
  --duration 0.3 --fps 90 --all-frames`.

#### Neon render tests load-sensitive under parallel runs (5-6 Nov)

**Context**

- `test_neon_lake_renderer.py` (once, pass-5 merge gate) failed
  under parallel load and passed alone; the re-run overwrote each log, so the failing test is unknown (most likely a QSG
  clip probe timing out).

- Next time it fails, read the indexed `logs/pytest_isolated/<submission>_<file>.under_load.log` printed in its summary
  (the isolated runner keeps the parallel-run failure) and fix the probe's timeout or synchronisation rather than rerunning.

#### 4x MSAA repeat-render noise (driver, 5 Nov)

**Context**

- Mechanism and the shared comparison helper `tests/_msaa_render_noise.py`: `Docs/TestSuite.md` ("4x MSAA repeat-render
  noise").

- Reopen if a driver update or another GPU shows the noise gone or larger.
- Parity gates judge single-sampled targets and report product sampling beside the path's own repeat; the noise
  is attributed only as far as "the mode's own passes".

#### Display Settings capacity (physical hotplug)

- On a real monitor disconnect/return or explicit reauthoring, Settings' current-screen rows and
  selections/bindings stay coherent.

#### R38 hover display-transfer glyphs (physical topology)

- Watch glyph hit/tooltip/fade and transfer on unequal-DPI screens and monitor unplug/return (equal-DPR pair
  passes).

#### Steam Games You Follow images

**Context**

- Many update entries lack images.
- A generic game cover existing is not proof an image is missing.

- On a report of missing images: audit URLs, redirects/statuses, cache keys, game IDs, fallbacks, dedupe and
  selection order (including artwork fetched but rejected downstream).
- Then prefer image-bearing updates without suppressing legitimate no-image entries.
- Instrument attrition and compare natively with Feeds (the lead's own comparison; no operator step).

#### Steam artwork 404

- Asset hash `9b4a68b51c5f` (23 Oct MC run) and earlier
  `4b349d51e996` / `3f5b734df3c5`: decide stale metadata vs genuinely missing CDN asset before changing lookup.

#### Monitor power/wake

- Exercise: display off, > 30 s off, rapid off/on, reordered return, both selected displays absent; widgets keep
  physical assignments and CUSTOM geometry.
- On recurrence record timestamps, remaining screen, flavour, Interaction Mode and wake/exit input (history:
  R-79).

#### Refresh contention

- Correlate FEEDS/Gmail/Reddit queue/claim/publish/retire with transition delays in a natural dual-display trace
  (fairness, no post-transition stampede, retained last-good content).

#### Two GUI stalls the trace could not attribute (the operator's run, 18 Dec 17:28:22-24, D1)

260 and 298 ms inside `app.exec()` while a GitHub build was downloading and import-checking native modules. Not
reproduced with that trigger (19 Dec, visible D1 with a native build re-download and import check mid-run, quiet,
`20261219_visible_d1_recover`; and under `--load game60` with Extruded Bubble display-wide,
`20261219_visible_d1_eb_game60`: no frame gap over 43 ms). On a recurrence that run's frame trace and stall stacks name
it; the Extruded Bubble load box in Performance owns the 45-64 ms stalls.

#### 15 s usage-sample hitch (unexplained, not reproduced)

**Context**

- 31 Oct MC run: a 95-121 ms freeze of the GUI, render and logical threads at every `--usage` sample, because the
  sampled tree held 7 processes / 233 threads (normal 3 / ~55); the four extra descendants used the GPU and are
  unidentified.
- The next MC run and an invisible live check were normal.

- On recurrence read the sampler's `[USAGE] topology added ... name= parent= threads=` lines (one per process
  entering the tree), identify the extra processes, then decide whether the sampler must exclude/outsource them.
- Seen again 8 Nov with a normal tree (design doc step 6 "Gate 3 record"): every sample stalled the render
  thread 71-106 ms; `collect_ms` ~13 ms per process walked at 87% system CPU (23 ms for 4 on an idle machine).
  Main-side on both paths; the engine worker adds one process to the walk.

#### Cross-display Media shortcuts

- Delivered once on the other display, when exercised.

#### Music recorder

- 60-second clip, signal/history, cancel and mixed-DPR UI, when recording is needed.

#### Helper breadcrumb diagnostics unavailable

**Context**

- Current native MC evidence logs no access to `C:\ProgramData\SRPSS\logs\scr_helper.log`.
- Separate from Waveform rendering.

- Inspect the helper/log-path authority before relying on that diagnostic route; do not hide it behind a silent
  local fallback.

#### GitHub Remote builds

**Context**

- `Docs/Guides/GitHub_Remote_Build.md`.
- Installing a remote-built product on an ordinary user account is the "Installed builds" entry below; the [release
  gate](#frozen-release-gate-operator-scheduled) covers the artifact.

- The tab's Linux job runs beside the Windows runs on its own process owner (never holding their retrieval) and
  a stop cancels its run even before it was followed; tested with fakes only, so the next Remote run with Linux
  selected is its first real one: read its log and fix what it shows.

#### Bubble / Extruded Bubble "terrible performance" reports

**Context**

- Reference: on the quiet machine Bubble P1 ran 65.9 fps (tick 1.47 ms, GIL 0.13) and Extruded Bubble 45-69 fps; the 6
  Nov report was our own load (97-100% system CPU).
- Heavy load runs are the lead's only.

- On a new report, read the log's system CPU first: a load-driven reading is not a product defect; otherwise reproduce
  and count our own part of the use against those numbers ([measuring](../Guides/Visualizer_Proofs.md), 7).

#### Displays off -> presentation pauses entirely, resumes clean (needs the machine's own screen timeout)

**Context**

- Contract: `Docs/Architecture/Compositor_Architecture.md` -> Display power.

- When a heavy preset (Waveform Ribbon (`waveform_ribbon`) Preset 1 or Neon Lake (`shockwave_grid`)) is left overnight
  and Windows' screen timeout turns both displays off (not the panels' own buttons: an HDMI panel that stays enumerated
  gives no display signal and the TV rejects DDC/CI queries; operator decision 6 Nov: no Screens Off command, the burden
  stays off the user; they enabled the power plan's display timeout), notice the saver's CPU/GPU in Task Manager while
  dark, whether wake input reaches the saver, and the first seconds after wake (a stale frame, a jump or a hitch). Run
  with `--frame-trace --usage`; when something shows, read that trace and reopen here.

#### The primary monitor off while the saver runs on the other (needs the operator's main monitor to go)

- Since 16 Dec a monitor SRPSS is not shown on no longer rebuilds the saver. Proven with the TV gone and back beside a
  saver on Display 0; the operator's own case (the MSI off, so the TV turns primary, moves to the origin and becomes
  screen 0) is covered by tests only. Notice: the MSI off leaves the TV's saver untouched, with `Monitor change left the
  running displays alone` in the log. Its return still rebuilds when Windows puts it where the TV was (R-79's rule).

#### A wake from Windows' own display timeout

- Let Windows turn the displays off by itself with AUTO-PAUSE's idle trigger due, then wake them with the mouse: no
  PAUSED should show (C9, R-294). Reopen if it does; the `[PAUSE]` and `[DISPLAY_POWER]` lines say in which order.

#### Feeds refreshed twice after a layout load (seen once, 14 Dec)

- Three anime feeds refreshed twice, 27 s apart, after a layout slot load dropped a refresh that had waited behind
  Gmail's (trigger unknown; its log is no longer kept). Reopen if the `[FEEDS] Refresh` lines name one
  source twice inside its interval without a manual refresh.

#### The saver on Winlogon's own desktop (what the private desktop cannot reach)

- The harness reaches a desktop that is not the user's (`d1_run.py --private-desktop`), but not the lock, the unlock,
  real input or Windows ending a secure saver at the unlock. In the operator's next frozen build, notice on the locked
  desktop: a display switched off and on returns to the saver, never to a black screen with a cursor; Settings opens
  over PAUSED; the input that wakes the displays does nothing else. If one fails, keep the whole log folder: the
  `[STARTUP]` line names the desktop and the `[LIFECYCLE_BARRIER] timeout` line what the rebuild waited for.

#### Installed builds as an ordinary Windows user (no such account or fresh install exists to test on)

**Context**

- Durable behaviour: `Docs/Reference/Visualizer_Studio.md`; evidence:
  `Docs/Historical_Bugs/R-182_Installed_Preset_Files_Lacked_User_Modify_Permission.md`.
- Source-level file/Qt checks do not establish installed ACLs; the [release
  gate](#frozen-release-gate-operator-scheduled) covers the artifact, not an installed ProgramData tree.

- On a freshly installed Screensaver or Dashboard build as an ordinary Windows user (when one is available): the
  installer grants Modify on the shared ProgramData Visualizer preset tree **and its existing files**; Save and Save
  Camera over a shipped preset work; Save As and reopen work; Save As New Preset's file dialog lands in the right
  folder in an installed build (ProgramData's shared preset tree). If one fails, fix the installer's ACL grant
  (R-182).

#### Frozen release gate (operator scheduled)

- [ ] Screensaver and Diagnostic from one compile.
- [ ] Dashboard and Reddit Helper installed startup/exit.
- [ ] Settings/widgets/cache/audio and installer behaviour.
- [ ] Installer logs and obsolete-file removal in both curated trees. The preset tree is replaced whole; in the theme
  tree only `*.srappearance` is replaced on every install and nothing else is removed (22 Dec: the folder can hold a
  user's own older themes). Verify Diagnostic reads that installed theme tree too.
- [ ] The Studio and Settings taskbar icon (Windows' default box in frozen builds, 14 Nov; `ui/app_icon.py` now falls
  back to the executable's icon resource): the build's `[ICON]` startup line, no no-icon warning for a shown Studio,
  the SRPSS icon on the taskbar.
- [ ] `release/gitpack` and receipt replacement; the installers' v3 reset lines (downgrade to an older executable stays
  unsupported without the documented reverse tool; injected fault tests do not certify real power loss).
- [ ] L5-j: the promoted live-Settings profiles, once.
- [ ] The build itself: `tools/github_remote_build.py` on the pushed commit, on the operator's word
  ([handbook](../Guides/Orchestrator_Handbook.md) 7).
- [ ] From the artifact: the engine worker's import closure is QtCore only and the image worker's Qt dependencies are
  the expected ones (the oracle of `tests/test_visualizer_engine_import_weight.py`, run against the frozen manifest);
  icons unchanged.
- [ ] The frozen product on D1 with diagnostic flags: worker memory flat across a Settings round trip; the first Neon
  Lake activation logs a cold link or a cache hit and never an activation-failure reload; the second run a cache hit.
- [ ] In the same frozen run: saves work, and a Studio opens (the 6 Nov "QtQuick.Controls.Basic is not installed" fix;
  contract `Spec.md`, frozen QML package contract; `test_every_shipped_qml_import_survives_the_frozen_prune`).
- [ ] A layout load during a first and a warm start of Concrete Rain, with the card quiet and busy (R-312; the build of
  `b4df0f279` ended twice of twice).
- [ ] The Screensaver with a password reaches the Dashboard on the other desktop, and an unlock sets it going
  (`core/running_apps.py`).
- [ ] The Screensaver and the Dashboard side by side, one of the two started as administrator, the other not: they still
  know of each other.
- `README.md` is left as it is (operator, 26 Dec): no task of ours.
- Watch, not a task (operator, 11 Dec: "a watchlist for the next build we deem worthy of a build"): both Windows
  installers carry `third_party_notices/` (the Dashboard's onedir payload, the Screensaver installer's `{app}` line).
  Linux is proved; `Docs/Guides/Third_Party_Notices.md` owns the proof.

#### A window's end held by the driver's compiles (R-312)

- Mended 23 Dec (ABI 88): a closed window's device rests for the next one, shaders compile on threads of their own, and
  a barrier's bound that the event loop never spent begins anew. A layout load on a first start of Concrete Rain fell
  from 24.4 s to 0.38 s, in source runs on this PC.
- Watch in the log: `the GUI thread was held` and `[VULKAN_DEVICE] a device's end took`. Either one over a second is a
  new find.
- What a product build still has to show stands in the [release gate](#frozen-release-gate-operator-scheduled).

#### Accepted work, physical scenarios left to a report

- **FEEDS optional physical scenarios** ([Feeds](../Reference/Feeds.md); accepted, reopen on a report): several Custom
  and NEWS cards live, offline restart, the Feeds page's buckets, magnet rows on the saver, wallpaper-feed size
  admission.
- **Guided Setup optional physical scenarios** ([Guided Setup](../Reference/Guided_Setup.md); accepted, reopen on a
  report): the first-run offer, cancel and Finish & Run, restored settings, recreation with Settings open.
- **Games You Follow** ([reference](../Reference/Steam_Games_You_Follow.md)): when a refreshed syndicated article
  carries its validated original URL, clicking it opens that article (older cached rows fall back to the news hub); no
  whole followed-set sweep for it.

- **Settings over clear glass** ([Words over clear glass](../Architecture/Settings_Theme_Architecture.md)): accepted
  from pictures with an imitated blur (28 Dec); Windows' own blur over a white window was not looked at.
- **The Visualizer moves to another real monitor** (the move glyph, on two monitors of different resolution): proven
  hidden, never seen on two real screens.

#### Conditional evidence only

- Original Bubble tiny-radius judder (R-105) needs a new reproduction.
- Dual-display reboot recovery (R-134–R-145) needs a new reproduction.
- The 90 Hz versus 60 Hz investigation stays off limits.
