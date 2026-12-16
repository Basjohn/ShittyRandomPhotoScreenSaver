# Soak follow-ups (temporary plan)

A side plan for what the operator's 10.7-hour soak (13 Dec, `logs/evidence_chest/logs65ceb852ed.zip`, source
`65ceb852ed`) found. It runs apart from [Current_Plan.md](Current_Plan.md) (operator, 13 Dec: "I'd rather not derail
the whole project"). When every box is done, fold each durable rule into its owner doc and delete this file.

**Resume here:** section 8, one list, its boxes in order (operator, 16 Dec:
all are to be fixed), then the first `[ ]` elsewhere. The lead works alone, slowly, one box per commit, with a Sonnet
High audit at the two points section 8 names.

## Rules for every box

- No new recurring work: no polling, no loops, no raw timers. A single-shot deadline only where it is armed by an
  event and exists only while its state holds.
- RAM stays where it is. Both soaks ran at about 1570 MB main-process private and 875 MB dedicated VRAM; a pause after
  running held that until 14 Dec (the Visualizer's drawn frame stayed under PAUSED; since then every pause releases it,
  R-290), while a generation born paused holds about 1200 MB and 551 MB (the Visualizer never drew; section 7).
  Corrected 14 Dec: the paused figure recorded here (720 MB, the first soak's resident set) came from a born-paused
  generation. Image quality does not drop.
- Before and after figures for anything on a shared path, relative and with conditions written down.
- Docs first: the owner doc changes before the code. Focused tests, then the relevant set
  (`python tests/run_chunked.py --chunks 8 --jobs 2 --log <paths>`); the full chunked suite only once these boxes are
  all done (operator, 13 Dec: it "should almost never be run"). Narrow commit and push per box.
- Cadence, vsync, pacer and reactivity are untouched.

## 2. PAUSED

- [~] **PAUSED moves (burn-in).** Landed 14 Dec as decision 16 of `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`,
  opt-in (Accessibility, Pause, Indicator, "Move Every 10 Minutes", off by default). Awaiting the operator's acceptance;
  on it, this box leaves.
- [~] **Clicking PAUSED resumes.** Landed 14 Dec as decision 17 of `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`,
  in interaction mode or with Ctrl held (elsewhere a click exits the saver, as before). Awaiting the operator's
  acceptance; on it, this box leaves.

## 3. Idle pause

- [~] **Idle counts activity anywhere on the PC.** Landed 14 Dec as decision 18 of
  `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. Awaiting the operator's acceptance; on it, this box leaves.
- [~] **Idle pause holds until a manual resume (operator, 13 Dec).** Landed 14 Dec as decision 12's revision (the
  same doc); the idle clock restarts at the resume. Awaiting the operator's acceptance; on it, this box leaves.

## 4. Display loss

SRPSS (`screenRemoved`) and the D1 runner (`tools/d1_run.py`, `len(displays) < 2`) both read Windows' display list.
The Kernel-PnP log (`Microsoft-Windows-Kernel-PnP/Device Management`, read 13 Dec for the eight nights from 6 Dec)
shows what that list sees on this machine:

- The MSI G321Q on DisplayPort leaves the list at power-off and returns at power-on (8-9 h each night). The runs that
  reported "Display 1 off" saw this: the count fell to one.
- The LG TV on HDMI stays listed in standby. `QueryDisplayConfig` `targetAvailable`, WMI `WmiMonitorBasicDisplayParams`
  `Active` and its HDMI audio endpoint are unchanged, the GPU kept presenting (steady 90 fps), and it rejects DDC/CI
  (Watchlist, 6 Nov). Its only HDMI event is a removal and return 3-6 s apart at power-on. The soak's three "display
  losses" were these (04:35:20 and 14:07:52 ended off-and-on cycles of 7 s and 22 s; 14:00:42 was the morning's
  power-on), so the pause landed as the operator came back.

The idle pause covers a display that gives no signal.

- [~] **Only displays SRPSS is shown on count; the same display returning resumes (operator, 13 Dec); a short drop
  and return is a power-on, not a loss.** Landed 14 Dec as decision 19 of
  `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`. Awaiting the operator's acceptance; on it, this box leaves.

## 5. Feeds

Feeds fetches one source at a time, 2.5 s apart, off the GUI thread. Each source's next refresh is 15 minutes after
its last, so all 14 stay in lockstep: a 45-second train every 15 minutes (03:45:40-03:46:28), and after a resume
everything is due at once (36 refreshes at 14:02-14:03; the 41 ms commit at 14:03:35 was one of them).

- [~] **Each source keeps its own slot.** Landed 14 Dec (`Docs/Reference/Feeds.md`, the family cadence;
  `_FeedFamilyOwner._slot_due`, re-spread at each activation edge). Tests:
  `test_fourteen_sources_take_evenly_spread_slots_at_startup`,
  `test_a_catch_up_train_lands_each_source_on_its_own_slot`. Awaiting the operator's acceptance; on it, this box leaves.
- [~] **One commit after a catch-up.** Landed 14 Dec: two or more sources due at once reopens the family barrier
  (`Docs/Reference/Feeds.md`, settlement). Test: `test_a_catch_up_after_a_resume_commits_each_card_once`. Awaiting the
  operator's acceptance; on it, this box leaves.
- [~] **R-267's leftover.** Landed 14 Dec for the hidden view, which now builds no shells (12 per commit at the
  default item limit). The active view's few shells past its capacity stay, with the reason in R-267's record
  (follow-up). Tests: `test_feed_builds_content_only_for_rows_the_active_view_shows` (both views' shell counts),
  `test_a_view_switch_moves_the_shells_to_the_new_view`. Awaiting the operator's acceptance; on it, this box leaves.
- [~] **One log line per refresh.** Landed 14 Dec: `[FEEDS] Refresh source=... status=... new=... stories=...
  publish_ms=...` (`Docs/Reference/Feeds.md`), and the `[REFRESH_GATE]` lines are DEBUG. Tests:
  `test_each_network_refresh_logs_one_line_naming_its_source_and_new_stories`,
  `test_the_refresh_gate_logs_its_waits_and_resumes_only_at_debug`. The card's row commit at the fade's midpoint is a
  later moment and is not in the line; the GUI stall sampler keeps catching a slow one. Awaiting the operator's
  acceptance; on it, this box leaves.

## 6. Logs, diagnostics and small fixes

Resume here (14 Dec): section 5's four boxes landed (`b87677a80`, `6311d4f2c`, `f34ca834b`, `f43796500`). A Sonnet
(high) audit of today's work (`82d832e42..6311d4f2c`; leaks, lifecycles, waste, churn) was running at the 85 %
checkpoint (14 Dec, second 85 % checkpoint: section 6's three log boxes landed and await acceptance; the operator moved
the Extruded Bubble stall to the Watchlist and dropped the usage box). It reported (below); the same agent then received
`f34ca834b` and `f43796500`. Every audit box is fixed and awaits acceptance (`1f69d64f2` to `d4da11a75`); the cursor
contract `e1200ce15` left red is fixed (`0649ae645`; the 124 contract and guard files pass). Next: the boxes after the
audit's.

Audit of 14 Dec (Sonnet, high; read-only, 111 focused tests passed):

- [~] **PAUSED Move runs while the displays are off (confirmed; fixed 14 Dec,
  `test_dark_displays_disarm_the_deadline_and_end_a_running_move_whole`, decision 16's owner line).**
  `_sync_paused_move` and `_on_paused_move_due` (`engine/display_manager.py`) never read `_display_power_on`;
  `apply_pause_state` returns before `_sync_paused_move` on a power-only edge and `set_display_power` never calls it, so
  the 10-minute deadline fires in the dark and runs a 2.4 s reveal. Fix: gate both on `_display_power_on` and call
  `_sync_paused_move()` from `set_display_power`. Test: a power-off disarms the deadline and cancels a running move;
  power-on rearms it.
- [~] **`_respread_slots` drops a failure's 60 s hold (confirmed by reading; fixed 14 Dec,
  `test_a_failed_refresh_keeps_its_hold_when_another_source_joins`, Feeds.md's terminal outcomes).** After an
  orchestration failure `due_at = max(now + 60, ...)` without `_update_due`; an activation edge then recomputes it to
  now or a slot. Fix: keep the later of the hold and the slot. Test: a held source keeps its hold across an activation
  edge.
- [~] **Serial-less screen keys carry geometry (plausible; fixed 14 Dec, `screen_presence_key`,
  `test_a_display_without_a_serial_is_the_same_display_wherever_the_desktop_puts_it`, decision 19).**
  `get_screen_signature` keys a display with no EDID serial by geometry, and the unit keeps the key from its creation,
  so a survivor whose geometry shifts reads as lost and a display back elsewhere never clears `auto_display`. Fix:
  compare keys without the `geom:` part in `_live_screen_keys`, `_present_screen_keys` and `_screen_key_present`. Test:
  both cases with serial-less screens.
- [~] **A manual NEWS refresh reads as a catch-up (plausible; fixed 14 Dec,
  `test_a_manual_refresh_of_many_publishers_is_not_a_catch_up`, Feeds.md's barrier paragraph).** `request_refresh` makes
  every provider of a card due at once, so the barrier reopens and logs "Catch-up". Fix: count only candidates without
  `force_refresh_pending`.
- [~] **Slots stretch one interval once (said in Feeds.md's cadence paragraph, 14 Dec).** After an off-slot success the
  wait is between interval less one spacing and twice the interval less one spacing (0.75x to 1.75x for a single
  source). Say so in `Docs/Reference/Feeds.md`.
- [~] **Churn and small side defects (14 Dec: the snapshot `e8b8ca1ac`, Float's owner `8a99945bd`, the decode refusal
      `7cf738967`, the preset test below; the pointer stamp stays: the move path already runs Python per event for the
      exit rules, and any gate costs more than the ~100 ns clock read, a settings read or a cached flag that would be a
      second owner of "is AUTO-PAUSE on").**
  - `engine/image_pipeline.py` `_build_prefetch_scaled_requests` takes a second
    `snapshot_processing_descriptors()`: reuse the first.
  - "Is Float on" has two owners (`_paused_moves_wanted` reads the setting; the look uses `resolve_paused_look`).
  - `core/process/workers/image_worker.py` `_handle_decode`: the broad `except` turns `DecodeRefused` into "Decode
    failed" without its `undecodable` payload, and its `Image.open` is never closed (pre-existing).
  - `f2273c8eb` edited 8 shipped Bubble presets for `tests/test_visualizer_preset_repair_preserves_shape.py`, which
    still reads shipped presets (lines 78-121, `_first_curated`): give it a synthetic fixture (presets are mutable).
    Done 14 Dec: the tool's own fill of a bare preset, authored unsorted, for every mode with preset controls; the 8
    Bubble edits stay (`bubble_particle_glow_brightness` at unity, the fill any new control gets, no visual change).
  - `pointer_moved` calls `note_move` (a clock read) on every pointer move even with AUTO-PAUSE off (pre-existing).
- [~] **The audit's second pass (`f34ca834b`, `f43796500`: no defects; 94 focused tests passed). Fixed 14 Dec: the
      engine line is DEBUG (`test_no_refresh_gate_line_is_logged_at_info_anywhere`), the guards and the comment are
      gone, the log line is guarded. The cursor item stays: Qt re-evaluates the cursor at the next pointer event, and a
      synthetic event for a rare Settings edit is not worth it.**
  - A sixth gate line, `[REFRESH_GATE] transition_deferred` (`engine/screensaver_engine.py`, about 1834), is still
    INFO, so Feeds.md's "the gate's lines are DEBUG" is not yet true: make it DEBUG.
  - `FeedPresentation.qml`: both `contentAdmitted` still test `viewMode` (dead now that the hidden Repeater has no
    model), and the List comment still mentions "the hidden Grid's twin": delete the guards, reword the comment.
  - `_log_refresh` runs after `_complete`'s `try/finally`: a snapshot without a document would raise a traceback
    (admission is still released). Guard it.
  - A live view switch under the pointer can leave the pointing hand until the next move (low).

- [~] (Landed 14 Dec: both INFO, a real prefetch failure stays ERROR; Logging_Guide.md;
  `test_a_batch_for_a_retired_runtime_is_dropped_at_info_not_error`, the window test's level check.) Handled conditions
  are not ERROR: `[QUICK_SCREEN_BINDING_LOST]` (`rendering/quick/window.py:949`) and the retired-runtime prefetch
  rejection go to WARNING or INFO.
- [~] (Landed 14 Dec: `test_pillow_logs_nothing_below_info_even_in_a_debug_run`, Logging_Guide.md.) Pillow's logger to
      INFO (1,033 of 13,859 verbose lines were its PNG chunk messages).
- [~] (Landed 14 Dec: `screensaver_usage.first.log` and `screensaver_frame_trace.first.bin` (a hard link, bound by the
  receipt's `first_segment`); Logging_Guide.md; `test_the_usage_log_keeps_the_runs_first_file_across_rotation`,
  `test_a_pruned_run_keeps_its_first_segment_bound_by_the_receipt`.) Usage log and frame trace keep the run's first file
  as well as the newest, so the active start of a long run survives rotation (the soak kept only the last 5.6 h of
  each).

- [ ] **Test runs write into the live `logs/` folder (side defect, 14 Dec).** The hang watchdog's file
  (`core/diagnostics/hang_watchdog.py`, `get_log_dir()`) and the runner's `pytest_collection_preflight.log`
  (`tests/run_chunked.py`) land beside the product's logs: three `replacement_to_reveal:settings:generation=1` headers
  at 22:37:41 and the preflight log came from a related test run into the operator's live run and its evidence zip
  (`logse3bf67a3ac.zip`). Tests take their own log folder.
- [ ] **The frame-trace report's publish-to-wake latency is wrong across Visualizer renewals (side defect, 14 Dec).**
  `tools/frame_trace_report.py` gave a 167 s median on `logse3bf67a3ac.zip` because each renewed session restarts
  its revisions at 1; pairing per session found no unmatched wake, duplicate publish or backwards timestamp.
- [ ] **A Settings park is logged as `[SPOTIFY_VIS][DISPLAY_POWER] Visualizer parked/resumed` (side defect, 14 Dec).**
  The tag names the display power owner for the Settings session's park.

## 7. The second soak (14 Dec)

The operator's overnight soak of `75666ae20` (`logs/evidence_chest/logs75666ae20f.zip`): 8 h 14 min, a 6.6 h idle
pause on the TV with PAUSED Float at Motion Trail 10, 172 paused crossfades, no errors, faults, hangs or stalls while
paused.

- [~] **Paused memory rose since the first soak: attributed 14 Dec, no regression.** Medians while paused: main process
  private 1200 to 1570 MB, dedicated VRAM 551 to 852 MB, image workers 111 to 116 MB. The first soak's long pause began
  when the MSI's removal (05:12:47) rebuilt the saver: the new generation was born paused, so its Visualizer never drew.
  The operator's resume at 14:02:40 took it from 1202 to 1568 MB private and 558 to 877 MB VRAM, the second soak's
  level. The second soak paused after running, and an idle pause holds the Visualizer's drawn frame under PAUSED by
  design (`quick_display_visualizer_owner.py`: only display power drops it). Not Float: the hidden A/B
  (`performance/pause_memory/20261214_float_off` against `_float_trail10`, frozen profile, the TV, paused at 1 min, 14
  samples each) gave main private 960 against 953 MB, VRAM 556 against 571 MB, CPU 4.5 against 8.2 %. Not the decode
  caps (operator, 14 Dec: "The 1GB and 256mb caps existed for good reason"): a cap holds no memory, the workers barely
  moved, and their history shows no protective role (`Docs/Reference/Image_Quality.md`, Decoding). Since 14 Dec every
  pause releases the Visualizer (R-290, decision 2 of `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`). The same
  hidden A/B with the release (`performance/pause_memory/20261214_release_float_off`, paused medians, 15 samples,
  against `_float_off`): main private 969 against 961 MB, VRAM 553 against 556 MB, the child processes 54 against 111 MB
  (the engine worker ends), CPU 0.7 against 5.1 %, GPU busy 0.0 against 2.4 %, threads 56 against 67, handles 1912
  against 2132. The hidden run's running level (545 MB VRAM) is already the born-paused level, so it cannot show the
  soaks' 300 MB VRAM and 370 MB private gap: the operator's next soak's paused medians are the test (Watchlist).
  Awaiting the operator's acceptance; on it, this box leaves.
- [~] **A warm resume's first Visualizer frame can carry pre-pause audio (plausible; found 14 Dec in the operator's
  short log `logs/evidence_chest/logsb27fcd8b78.zip`, both canaries, the engine worker).** At both idle-pause resumes
  the order was: `Runtime unparked`; a `[SPOTIFY_VIS][LATENCY]` warning whose lag is the parked time (`lag_ms=67286.1`
  Extruded Bubble after 67.3 s, `lag_ms=28229.2` Bubble after 28.2 s); the fence's "Engine delivered fresh frame ...
  after reset" 11-12 ms later; and only then the loopback stream reopening (16-30 ms after the unpark). The fence
  (`arm_reentry_fresh_frame_fence`) admits a frame committed after the unpark, but that frame was committed before any
  post-resume audio existed, so it can only hold retained pre-pause samples; Bubble's first reactive sample came from it
  (`raw_energy o=0.505 b=0.394`). Fresh audio reaches the engine about 30-45 ms after the unpark. Side defect in the
  same place: the latency check classifies a carried frame as `stale_source` only after a media playback edge, so a
  PAUSE park's gap is reported as `severity=high`. Settings exits (a fresh admission) show neither. Landed 14 Dec as
  decision 2's release and rebuild (R-290; operator, 14 Dec: "Auto-pauses rebuild the visualizer to prevent first frame
  poison"): a pause's end admits a fresh owner on a new engine session (in process, the retired owner ends its session:
  `BeatEngine.end_session`). The hidden D1 run with recorded music (`display/d1_run/20261214_pause_release_functional`):
  at the resume a new worker opened capture 0.8 s later and started its runtime only then, and no `[LATENCY]` warning
  was logged. Left: an Edit session or direct gesture still holds its owner parked through a pause that ends first, and
  that owner resumes warm; the fence and the latency classification there are as before (the side defect stands for that
  path only). Reverted 14 Dec with R-290's code (decision 2's withdrawn form): the poison is open again until 6B-1 lands
  (the plan box below).
- [~] **Two surface-material guards were red since `75666ae20` (found 14 Dec in the pause work's related set; side
  defect).** PAUSED Float's Motion Trail put a `ShaderEffectSource` into `rendering/quick/qml/DisplayScene.qml`, and
  both guards refused the word anywhere in the scene. Landed 14 Dec (operator: "Obviously narrow"):
  `tests/_display_scene_captures.py` admits the trail's capture of its own blurred border and text by name and
  refuses any other capture, a layer-backed item, the blur pointed elsewhere or the art widened
  (`test_control_the_capture_guard_refuses_any_capture_but_the_paused_trails_own_art`, five controls); the rule is
  stated in `Docs/Guides/10_WIDGET_GUIDELINES.md` (Card surface contract).
- [ ] **A retired display window's deletion invalidates the shared `QScreen` wrapper (confirmed 14 Dec in a probe; side
      defect, awaiting the operator).** Shiboken's return-value heuristic makes the Python wrapper that
      `QWindow.screen()` returns a child of that window, and the wrapper is shared (one per C++ screen). When the window
      is deleted, Shiboken invalidates its children, so every holder of that wrapper (a newer generation's
      `QuickDisplayWindow._bound_screen`, a unit, a caller's local) raises
      `Internal C++ object (PySide6.QtGui.QScreen) already deleted` on its next use, while the screen itself lives on.
      Product code calls `window.screen()` at 14 sites (`engine/display_manager.py`,
      `rendering/quick/custom_layout_owner.py`, `scene_controller.py`, `settings_session.py` and others). Found as the
      batch-15 test-order red: a clock unit built and retired by one test, its window's deferred deletion flushed by
      `test_qtquick_visualizer_roundtrip_lifetime.py::test_visualizer_custom_transfer_retargets_same_owner_publication`.
      That test now flushes earlier tests' deletions before it takes the wrapper (isolation only). Not built: a product
      fix (read the screen without parenting its wrapper, or rebind a window's screen from `QGuiApplication` at a
      generation change) is a product change for the operator to approve; no soak log has shown the error yet.
- [ ] **Plan: revert R-290's code, then 6B-1 (operator, 14 Dec: "6B-1"; "Research and plan"; awaiting the go on this
  plan).** Go given 14 Dec, with: no step 0 ("We figured this shit out already. Revert."); the Visualizer "visible but
  frozen during pause and does not take up memory", so the session ends and the helper process exits (point 1: 1C); it
  "always rebuilds when leaving pause": the Settings pause "does it with everything else" (the close's renewal), an
  auto-pause rebuilds the Visualizer alone, "gently visually either a crossfade or a fade out and fade in"; the order is
  the revert, 6B-1, "Then the pause cancelling edit". The grab and the route close were the wrong architecture
  (operator: "The whole grab was a waste"); 6B-1: a pause parks the Visualizer as before 14 Dec and ends its engine
  session; the resume starts a fresh one.
  Where it stands (14 Dec): steps 1 and 3 committed locally, not pushed. The push waits for the related set: its batch
  15 has a test-order red the revert uncovered
  (`test_qtquick_visualizer_roundtrip_lifetime.py::test_visualizer_custom_transfer_retargets_same_owner_publication`
  fails after `test_qtquick_runtime_reality.py` or `test_qtquick_custom_layout_owner.py` with a deleted `QScreen`; it
  passes alone and passed with R-290's code). Step 3's notes, for the audit and the operator:
  - Display power off during a user pause keeps the frame held at the pause (it stays on screen anyway) and fades it out
    at the return; display power off alone holds nothing and the return reveals from hidden.
  - Mode and preset requests are refused while paused (the recovery phase).
  - An owner built paused on the worker (a Settings close during a user pause) configures a session and stops it at
    once: one helper start spent. Not yet measured.
  - The renewal's bound is the recovery deadline (6 s), which includes a cold helper start; past it the owner falls back
    in process, counted for the run. The D1 runs measure the start.
  - In process, Extruded Bubble's arena banks may be reused under the held frame during the 0.25 s fade-out (the
    worker's held frame is a decoded copy). In process is the fallback path.
  - Seen in reading, not reproduced: a mode request on a warm-parked owner waits for a frame the parked runtime never
    publishes, until the transaction deadline. Settings defers its mode changes to the close, so no path is known to
    reach it.
  0. Withdrawn (operator, 14 Dec). Measure first, on `51a39a383`: one hidden run cycling Waveform, Neon Lake, Extruded
     Bubble and Bubble, then paused (routes closed), against the same run after step 1 (parked): whether freeing the
     native content is worth an ABI step, and whether the 6.6 h soak's +300 MB VRAM is the Visualizer's at all (run B:
     about 3 MB, one mode).
  1. Committed locally 14 Dec (`2f3f5bbbc`), pushed with step 3. Revert `51a39a383`'s code and tests only (it reverts
     cleanly; every doc path stays at HEAD and is superseded in step 2). The related set green, then commit and push:
     main is this morning's state, the poison open again. The dead-code box above is then withdrawn (that code is live
     again).
  2. Docs first: decision 2 superseded (withdrawn 14 Dec, reason), R-290's Fix superseded, the as-built texts to
     6B-1.
  3. [~] Built 14 Dec (as built: `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` section 5, the paused edge).
     6B-1 on the worker: a session renewal factored out of failure recovery (`_on_engine_worker_failed`), so a pause is
     never counted as a failure nor spends the run's recovery budget. A user pause, auto-pause or display power off
     parks the owner and ends its session (VIS_STOP: capture, compute lane, mapping); its end opens a fresh session (new
     generation and activation id) and reveals it (displays off: nothing held, A7-L3). The helper process through such a
     pause is point 1's choice (hold its lease, or let it exit). The Settings pause stays as before 14 Dec: parked warm,
     and the close's renewal replaces the owner on the kept helper (one helper across both Settings sessions in
     `logsb27fcd8b78.zip`). In process: the park ends the engine's session (`BeatEngine.end_session`, re-added) and the
     resume binds its new activation (to verify).
  4. [~] Built 14 Dec (as built: `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` section 5, Edit). Pause cancels
     Edit: Edit refused while paused (re-added); a pause or display power off cancels an open Edit or direct gesture
     before the park. During a mode change Cancel refuses today: the pause closes Edit as the teardown does (restore the
     saved layout and close), safe because the resume renews the activation at the committed layout (to verify: the
     parked owner re-places its held frame at the restored layout). Its side defect (the hover Edit glyphs' dead click
     while paused or dark) is built with step 7c: they fade out and take no click there.
  5. Withdrawn with step 0. Only if step 0 shows it pays: ABI 64, the held item frees its content and keeps its target
     (GitHub build). A freed content can no longer redraw the held frame after a layout change.
  6. Tests with negative controls, the related set, hidden D1 runs (idle pause and resume with the clip: no `[LATENCY]`,
     a fresh identity, the held frame through the pause, a clean handover on a contact sheet; Settings open and close:
     one helper; a display power cycle), paused CPU and memory against runs A and B, then a Sonnet High audit. The ~40
     ms GUI stalls at the pause edges in `logs92557b3904.zip` are checked there and recorded if they remain.
  7. Follow-ups (operator, 14 Dec: "Those follow ups deserve real investigation and implementation"; the audit by Sonnet
     5.5 High or Opus 5.5 Medium; the overlay glyphs folded in because they touch the compositor and glyph activity, and
     give another way to start and stop pauses). Order: a. The audit of 6B-1 and the Edit cancel (`7d1680781`,
     `825087a11`), Sonnet 5.5 High, in the background once the related set is green; then push. Returned 14 Dec (O = the
     owner at `7d1680781`): no defect in owner replacement, reason composition, retire, born parked or memory. [~] Fixed
     14 Dec, each with a test on the real bound owner in `tests/test_visualizer_pause_session_renewal.py` and a mutation
     caught (1-4, the first nit; 5 is no defect: with Media stopped the renewed session publishes and hands over, now
     tested): (1) Settings then a pause: `_display_power_on` is already False, so `_hold_for_recovery` holds nothing
     (O:3087) and the renewal starts at fade 0 (O:3243): the frame vanishes. (2) A pause during a recovery fade-out
     keeps `started_at` (O:3258), so progress jumps to 1.0 after it (O:3264). (3) The renewal's 6 s deadline falls back
     with `count_for_run=True` (O:3324): the renewal must not count (a quick pause and unpause under load could disable
     the worker for the run). (4) In process, `set_playing(True)` while ended (O:870 guards the worker only) restarts
     capture with no reference. (5) The held frame waits for publications (no test with Media not playing). Nits: a
     pause then displays off keeps the hold (no `_drop_recovery_hold` in the ended branch, O:471-474); a pause during
     `fading_out` drops the request's `on_complete` (O:540-543); `_preparation_held` kept through a pause in
     `waiting_target`; the stop report adds one callback per pause when another lease holds the worker; a scene-view
     gesture is not cleared by the Edit close. Fixed with the first nit: the displays going off under an ended session
     (or ending it during a recovery) drop the hold. Left as is: a pause during `fading_out` drops the preset request
     (as a failure does; nothing persisted, the runtime consistent; the request is lost: step 7d), `_preparation_held`
     through a pause (released at the renewal's bind), the stop report's callbacks (unmeasured; with step 7e's paused
     memory), the scene-view gesture (a camera control, pan or scroll on a scene-transform mode: while paused it moves
     the view of a frozen frame and the renewal shows the change at once; step 7d, with mode and preset requests: the
     view controls while paused). Weak asserts tightened in `test_visualizer_pause_session_renewal.py`
     (`link.mailbox is None or link._closed`; `deadlines == []` holds in the control too; `all()` over a possibly empty
     list) and the Edit test's park hook (now also on the runtime's own park, so a displays-off reorder fails it).
     Intended, recorded: the Settings open cancels an open Edit (decision 2, Edit). Detail:
     `D:/Temp/Scratch/SRPSS/audit_6b1/report.md`. b. The shared `QScreen` wrapper (the side defect above): investigate
     and fix in the product. Investigated 14 Dec: it is R-278's residual
     (`Docs/Historical_Bugs/R-278_A_Screen_Call_Gave_The_Shared_QScreen_Wrapper_To_A_Short_Lived_Owner.md`). R-278 moved
     Settings, its popups and the Studio to `ui/widget_screen.py` (by geometry, parents nothing) and
     `tests/test_lifecycle_hygiene_guards.py` keeps `.screen()` out of `ui/` only, judging the display windows' own
     calls generation-scoped. The probe shows they are not: a new generation binds the same shared wrapper while the old
     windows still await their deferred deletion, whose run then kills it (any generation replacement: display loss and
     return, a reload). Calls left: `engine/display_manager.py` 5145 and 6578, `engine/settings_session.py` 425,
     `rendering/quick/custom_layout_hydration.py` 388, `rendering/quick/custom_layout_owner.py` 2434 and 3938,
     `rendering/quick/diagnostic_capture.py` 67, `rendering/quick/scene_controller.py` 2068,
     `widgets/spotify_visualizer/visualizer_host_binding.py` 630 and 638, and the window's own
     `rendering/quick/window.py` 558 (show) and 673-674 (the wake rebind's check). Plan: the display window's bound
     screen (`_bound_screen`, from the application's list) becomes its public authority for callers; the show calls
     `setScreen` unconditionally (Qt does nothing for the same screen); the wake check reads Qt's screen without a
     parenting call (to settle: by geometry through the R-278 helper moved to a shared module, or the value
     `screenChanged` delivered); the guard covers every product folder; R-278 gets a superseding note and its ledger
     row. Tests: the probe as a regression (a retired window's deletion leaves a newer holder's wrapper valid), with the
     old call as its negative control. [~] Built 14 Dec: `QuickDisplayWindow.bound_screen` (callers) and `qt_screen`
     (the screen Qt reported, recorded at its `setScreen` and each `screenChanged`; the show and wake checks compare
     it), every product caller moved, the guard widened to `PRODUCT_DIRS`, the in-process tools moved
     (`tools/d1_run.py`, `tools/qtquick_render_node_smoke.py`, the replay and evidence stand-ins),
     `ui/widget_screen.py`, Guardrails and R-278's Residual section and ledger row; regression
     `test_a_retired_display_windows_deletion_leaves_the_shared_screen_wrapper_valid` with its control; the rigs moved;
     related set (228 files) green after the evidence stand-in's fix. c. [~] The overlay control glyphs, built 14 Dec
     (design `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md` decisions 6, 7 and 11): Pause (Resume while paused),
     Settings and Exit top right on both products (`rendering/quick/overlay_controls.py`, the role
     `overlay.control.glyph`, the lane in `DisplayScene.qml`, the manager's `_route_overlay_control`). Step 4's side
     defect is built with it: while Edit is refused (paused or dark) the hover Edit glyphs and the Visualizer's Rotate
     fade out and take no click. Minimize is parked, built but not drawn, deferred until SMP needs it (operator, 14
     Dec): `Docs/Future_Work/Minimize_Options.md` holds the options and the audit's Minimize findings. The audit's other
     items: a glyph counted hovered under a resting pointer after its gate closes is no defect (probed: Qt keeps
     `containsMouse` until the next move, and the dwell ignores glyph hover once the corner closes; a behaviour test
     pins it); Rotate's click gate and the hold's 1200 ms fade-out fixed; the test gaps closed (a TapHandler beneath,
     the pointer guard, the theme colour through the manager, a card admitted while paused, the Visualizer through the
     real controller). Tests: `tests/test_overlay_controls.py` (29); 23 negative controls caught; related set (301
     files) green. Look: `.artifacts/evidence/overlay_glyphs/contact_3x.png`. d. Dropped (operator, 14 Dec): "We don't
     change modes or presets, it's fucking paused." A paused saver changes nothing, so mode, preset and view requests
     while paused are not handled. e. [~] Proven 14 Dec on a hidden D1 run (frozen set, the clip, Usu; a user pause at 9
     s and the manual resume at 22 s through the Pause glyph's own signal, `overlay_control_clicked`; hidden windows
     take no posted pointer events): no `[LATENCY]` or ERROR; the last Visualizer draw 1.6 ms after the pause click,
     then no draw or publication while paused; the held frame identical under the dim from the fade to the resume; the
     renewed session's first publication 1.07 s after the resume click (the cold helper start, against the 6 s
     deadline), its first draw 1.08 s; PAUSED held until then, gone by +1.6 s; the fresh Bubble field starts sparse as
     at a cold start and is full by +4 s; 87 frames a second after. No added latency (a second run, each publication
     paired with its draw by revision within one session): before the pause median 7.94 ms, p99 10.16 ms; after the
     resume median 7.72 ms, p99 9.85 ms; no unmatched publication; 90 publications a second on both sides. The scene
     cycled 10 Quick frames a second while paused (recorded only; item f(3) is closed). Sheets:
     `.artifacts/evidence/pause/resume_handover/contact_3x.png`, `visualizer_card_3x.png`. The rest of step 6's list in
     real use: the operator's mini-soak log (f). Not run: a display power cycle (the display-control tool needs the
     operator's yes each time). The second audit dropped (operator, 14 Dec): "There does not need to be a second audit,
     from experience it would hallucinate issues at this point." f. The operator's mini-soak log
     (`logs/evidence_chest/logse3bf67a3ac.zip`, 14 Dec 22:36-22:55, assessed read-only): no poison or stale frame, all
     12 pauses (6 user, 3 auto idle, 3 Settings) renewed with no fallback, deadline or failure counted, handles flat,
     pause-edge gaps down from 76-80 ms to about 44 ms. Go-ahead (operator, 14 Dec): "defects need to be solved. Short
     pauses are a stupid thing to think about. Pauses are not short by nature, they are short because I am stress
     testing. The less machinery working while a pause is going on is generally the better to make it close to a real
     pause. The goal is economical efficiency while paused, no added poison/latency and smooth accurate return." Order:
     (1), (3), (2), then (5)'s duplicate refresh. Start points: Gmail logs `[GMAIL] Loaded N cached emails`
     (`widgets/gmail_runtime.py` 562) before each fetch; its `refresh` is at 624 and 1432; Root cause (lead, 14 Dec): an
     unchanged fetch skipped the cache write (`_commit_fetch`), and Gmail dates its cache by the file's modified time
     (`core/gmail/gmail_preparation.py` 162), so the cache stayed 28 h old and every activation (start and each resume)
     fetched; built: an unchanged fetch touches the cache's time on the I/O thread (`touch_gmail_email_cache`). Gmail's
     activation also counts due by its own cadence (5 min, capped at the shared 15 min window). Steam: Achievement Pulse
     asked for one game's missing portrait (a CDN 404 and a Store lookup) on every backoff retry and activation; built:
     a complete artwork miss is remembered per cache and URL for 6 h (`core/steam/assets.py`), network errors never.
     Tests: `tests/test_gmail_resume_freshness.py` (5), `tests/test_steam_artwork_miss_memo.py` (7); 9 negative controls
     caught. Reddit checked: its reservoir merge always writes (`core/reddit_preparation.py` 374-375) and it fetched on
     no resume. (1) [~] built: Gmail fetches on every resume (11 times, 4.5-6 s each, none due at its 300 s cadence;
     section 5 of the pause design says a resume refreshes once only when one fell due), and Steam retries the same
     failing asset around resumes (`widgets/gmail_runtime.py`, the Steam asset path). (2) Left (operator, 14 Dec),
     unproven, nothing built: after each Settings close the held frame draws through the 800 ms fade, then the
     Visualizer draws nothing for 0.4-0.56 s before the renewed session: check it fades rather than vanishes. (3)
     Closed, no defect (operator, 14 Dec): the paused frames are the dual refresh rate and the hover glyphs' frames when
     the pointer rests on a widget. The hidden frozen run paused at 0.3 Quick frames a second, as designed (the
     harness's own window starts before the pause; count from the pause event). (4) Point 1, decided by the operator
     (above): a user or auto pause keeps ending the helper (children 108 to 53 MB; each resume respawns it, about 0.7 s
     to a fresh frame); nothing to build. (5) Feeds: their due refresh fell inside an Expanded session, waited for the
     cover's lift, queued behind Gmail's fetch, and the layout slot load 5 s later dropped it; after that load three
     anime feeds refreshed twice, 27 s apart (trigger unknown).

## 8. Pause, wake and Settings conflicts (16 Dec)

One list, worked from the top. The operator's issues are mostly the lead's findings seen from outside (operator, 16
Dec), so each sits in the box that fixes it; only O3a has a cause of its own. C numbers are the lead's findings from
reading the code, O numbers the operator's issues. Logs, both 15 Dec: the frozen run
`logs/evidence_chest/12_15_PowerrecoverycrashSS/` and the script run `logs4c6e7b43952.zip`; "the overnight run" is
`logs4c6e7b4395.zip`. They confirm; the code is the source.

The overall picture: the pause owner is sound (one place, reasons that compose). The faults are beneath it. Pause,
displays off and monitor changes are three mechanisms that do not know of each other, so they collide at a wake.

| The operator's issue | Fixed by |
| --- | --- |
| O1: Settings over a pause leaves PAUSED up and no Visualizer | C2 (the Visualizer) and C6 (the resume) |
| O2: clicks pass through PAUSED | C5 |
| O3a: a display loss ends the frozen saver on black | its own box, after C1, which only makes it rarer |
| O3b: Settings over the frozen saver is black | fixed 16 Dec (R-291) |

- [ ] **O4. Settings' folder buttons start Explorer on the saver's own desktop.** First, because it is small. "Open Logs
  Folder", "Open Settings Folder" and Gmail's "Open App Data" call Qt's `openUrl`. Measured 16 Dec from a private
  desktop: Windows starts a second `explorer.exe` on the saver's desktop, shows the folder there unseen, answers
  success, and that Explorer outlives the saver, the kind of leftover R-02 names. Fix, on a secure desktop only: start
  nothing, copy the folder's path and show it with "Copied: paste it into Explorer once the screen saver closes".
  Everywhere else the buttons stay as they are. **The Reddit helper is not touched** (operator, 16 Dec: "reddit helper
  works and is fragile"; "don't fuck with the parts that aren't broken unless there is a clear flaw and no historical
  bug proving it as optimal"). Considered and dropped the same day: the helper opening folders (a new unsigned
  executable with file handling, for a button hardly ever pressed there), and asking the user's Explorer while the saver
  runs (R-02). With it, as its first commit: `e26460581` edited `core/windows/reddit_helper_runtime.py`, which is built
  into the helper, so the next build would make a new helper for nothing. That file goes back to what it was, and the
  Diagnostic build's wake moves to the saver's side (`secure_url_launcher.py`). Tests: no process started on a secure
  desktop; the path still on the clipboard after the saver's process is ended (private desktop); the user's desktop
  unchanged; the helper's build fingerprint as before `e26460581`.
- [ ] **C1. Any monitor change rebuilds the whole saver.** `_screen_signature_part` covers every screen, its index and
  which one is primary, so a monitor SRPSS is not shown on tears the shown one down. It contradicts decision 19 ("a
  different display does nothing"). Overnight run: the MSI returned at 09:17:24, 27 s after a resume, and the TV's saver
  was rebuilt. Fix: compare the shown displays by presence key, size and scale; when only an index, a position or the
  primary moved, rebind them. R-96 rejected adding a display without a rebuild and R-85 a longer delay: both stand,
  since nothing is added here. First map what is keyed by `screen_index` (`display_manager.py` most of all); if a rebind
  cannot be made whole, record why and keep the rebuild. Tests: an unshown display leaves, returns and becomes primary
  with no teardown; a shown one leaves or changes size or scale with one rebuild. A D1 display-loss run (operator's yes,
  16 Dec).
- [ ] **O3a. A display loss can end the frozen saver on a black screen.** Not a native crash and not the display-loss
  pause: at 15:54:00 the LG left, the rebuild waited for generation 4 to drain, and 8 s later the barrier timed out (one
  `scheduled_single_shot` of generation 4 still counted) and exited with code 1, as its fail-closed policy says. On the
  saver's own desktop nothing is left to draw: black, with a cursor. Cause: `ThreadManager.single_shot` called off the
  GUI thread counts the timer at the call and creates it in a queued GUI turn. If the generation is retired first, that
  turn is rejected (`_run_tracked_ui_callable`) and the count is never given back. Reproduced 16 Dec in a probe with the
  timeout's own signature (the other three orders drain). The caller is inferred, not logged: the prefetcher's source
  stagger (`image_pipeline._defer_next_source_batch`, from the image worker's response thread), as a photo change had
  just finished. The grace timer carries no generation and is not it. C1 makes the rebuild rarer; it does not cure this,
  since a shown display that really leaves still rebuilds. Fix: a rejected creation settles its handle, releases its
  payload and gives its count back; the timeout line names the owner of what it waited for. Same exit as R-169, R-175
  and R-178, a different cause: a new R record. Tests: a two-display run on the private desktop
  (`d1_run.py --private-desktop`); the four orders of call and retirement; a real barrier that completes with a worker's
  call queued at the teardown; the control fails on today's code.
- [ ] **C2. A rebuild while paused loses the frozen Visualizer.** `_on_monitors_changed` asks neither pause nor power,
  and the new owner is built parked without ever having drawn: an empty card until the resume, against decision 2
  ("visible but frozen"). `configure` also runs before the park reasons are set (`visualizer_host_binding.py`), so a
  helper is started and stopped for nothing. Fix: an owner built while paused draws its first frame, then parks with it
  held, and its one helper start is spent on that; built while dark it starts nothing and waits for the displays. Tests:
  built under each pause reason, drawn and held; built dark, no helper; the resume fades from the held frame.
- [ ] **C4. Paused and dark each stop only half the hidden work.** A pause stops the widget providers and the clock but
  keeps rotation; dark stops rotation, transitions and the clock but keeps the providers (`work_suspended` is covered or
  paused, never dark). The RSS refresh timer and Media's reconcile ask about neither. Fix: one rule for both, the
  providers, the RSS timer and Media's reconcile stop and catch up once on the return. Rotation while paused is the
  operator's design and stays. Docs first: decision 2 and `Spec.md`, Displays off. Tests: each producer under pause,
  dark and both; one catch-up.
- [ ] **C5. The input that wakes the displays is not guarded.** `rendering/runtime_input.py` does not know of display
  power: the waking Space resumes or plays music, and in interaction mode the waking click lands on what is under it.
  The 700 ms pointer guard exists on the rebuild path only. Read from code, not yet reproduced: the test comes first.
  Fix: the first key or click after a dark spell only wakes; outside interaction mode a click exits the saver as today.
  Tests: wake by key and by click, with the displays-on control. **O2 (operator: clicks pass through PAUSED) is this
  fault under a pause, fixed by the same guard.** The PAUSED box takes only a left click; the dim was built to pass
  everything, and double, middle and wheel are hit-tested in `rendering/quick/window.py`, which does not know of the
  pause. While PAUSED shows, the dim takes every click, double click, middle click and wheel meant for what is beneath,
  and a resume by click holds the 700 ms guard as the Pause glyph does. Still working: the PAUSED box, the corner
  glyphs, the context menu, and Exit on Click outside interaction mode. Docs first: decision 17. Tests: each input kind
  on the dim, the box and a widget beneath; the second press of a double click reaches nothing.
- [ ] **C6. The resume has no coordinator.** The glow and PAUSED's lift (1.1 s and 0.6 s), every provider's restart in
  one GUI turn, the menu refresh, the helper start (about 1 s) and the Visualizer's handover (0.25 s and 0.25 s) run
  apart, so a slow helper leaves PAUSED gone over a frozen frame. Only the Settings exit is coordinated. Overnight run:
  a 72.7 ms frame gap at each resume, and 156 ms at 09:16:59 with the GUI thread waiting on
  `waveform_plan.floor_images`. Fix: one sequence for every resume; PAUSED holds until the new session has published or
  its deadline passes, the restarts are spread, and nothing waits on a worker in the GUI thread. Docs first: decision
  13. Tests: the order with a slow and a failed helper; the resume's GUI turns measured before and after. Cadence
  untouched. **O1 (operator: Settings opened over a pause never resumes properly) is this box's first commit: opening
  Settings takes the pause over.** (operator, 16 Dec: "Once settings have opened it's a settings pause and follows that
  path of resume regardless of how it started"). Script run, 15:58:51 to 15:59:04: the close cleared `settings_session`,
  `user` stayed, and the renewed Visualizer was admitted parked (`visualizer_resumed=False`). C2 brings the Visualizer
  back and this box the resume; what neither did is drop the first pause. Fix in `PauseOwner`, so both Settings routes
  get it: adding `settings_session` clears `user` and every `auto_*` reason in the same edge (`minimized` and display
  power stay), and the idle clock and the lost displays reset as at a manual resume. Nothing adds them while it holds.
  An abandoned open resumes too. Docs first: decisions 11, 12 and 19. Tests: each reason, then Settings, then close: no
  reason left, PAUSED lifts, the Visualizer runs; the old route's rebuild is not born paused; dark through it stays
  dark.
- [ ] **C7. The Visualizer cuts after a wake.** Pause, dark, wake, resume: the hold is dropped while its frame is still
  drawn at 1.0, and the next fade is 0.0, then a fade in. Displays off and on with no pause cuts the same way. The
  paused case came with `5972822bd` (`_drop_recovery_hold` in the already-ended branch); the tests ask only for "reveal
  from hidden". Seen in a rig, not on a display. Fix: the drawn frame leaves by a fade, or is hidden while the displays
  are still dark. With C6. Tests: no presented step from 1.0 to 0.0 on either path, failing on today's code.
- [ ] **Audit A (Sonnet High): every box above**, the operator's three issues reproduced the way they were reported, the
      related set, then a hidden D1 run of pause, dark, wake and resume.
- [ ] **C3. A pause does not free the memory it was meant to** (operator, 14 Dec: "does not take up memory"). It ends
  the helper (about 90 MB) and nothing releases the Visualizer's native content. Overnight run: the main process held
  about 1.7 GB private and VRAM about 1 GB all night, against 1.19 GB private for a generation born paused (one sample).
  Fix: the held item frees its content and keeps its drawn target in the native core (section 7's step 5, withdrawn 14
  Dec, reopened by the operator's "all" of 16 Dec; no grab, no route close). A freed content cannot redraw, so a layout
  or size change under a pause goes through C2's first frame. Native build through GitHub. Proof: held pixels identical
  before and after the release; paused private and VRAM on one hidden run.
- [ ] **C8. A pause is built on the crash-recovery path.** `_end_session_for_park` and `_renew_session` reuse the failed
  worker's phases, deadline and fallback, and they contradict themselves: a renewal "never" turns the worker off for the
  run, yet its exception path calls `_fall_back_in_process` with `count_for_run=True`. Fix now: `count_for_run=False`.
  Then give the pause its own named states beside the recovery's, in their own module (the owner is 3,496 lines), and
  rename `_display_power_on`, which means "not parked for any reason"; the park log tag (section 6) goes with it. Tests:
  a renewal that throws leaves the worker on for the next one; the existing renewal tests unchanged.
- [ ] **C9. A time trigger that came due in the dark resumes, then pauses again about 1 ms later.** `AutoPause.rearm`
  runs on the power edge with no delay left, after the Visualizer has begun to renew. On Linux, with no idle probe, the
  idle trigger can do the same. Fix: decide what is due before the wake is applied. Test: due in the dark, no renewal.
- [ ] **C10. A display loss is acted on in the dark.** A monitor leaving the list while the displays are off rebuilds
  the saver and, 15 s later, adds `auto_display`. Fix: in the dark, note the change and settle it once at the wake.
  Tests: gone and back in the dark, nothing; gone at the wake, one rebuild and one pause.
- [ ] **C11. The missing Steam artwork is fetched again and again.** One portrait (`url_hash=9b4a68b51c5f`) was
  requested 19 times in the overnight run despite the 6 h miss memo (`07569549e`). `_remember_artwork_miss` runs only
  when the Store lookup also says NOT_FOUND; why it does not take here is not known. Find it, then fix. Test: that case,
  one request in 6 h.
- [ ] **C12. The owner docs describe the old warm resume.** `Spec.md` (Displays off), `Docs/Contracts.md`,
  `Docs/Architecture/Compositor_Architecture.md` (Display power), `Docs/Guardrails/Visualizer_Presentation.md` section
  13 and section 7's note that displays off during a pause keeps the held frame. Each is corrected with the C box that
  changes it; this box closes when none is left.
- [ ] **Audit B (Sonnet High): every box since Audit A**, and R-291's change, then one frozen Diagnostic build through
      GitHub for the operator.
