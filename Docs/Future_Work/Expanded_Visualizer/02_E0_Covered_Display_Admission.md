# E0: covered-display image admission (design proof for M4, 8 Nov 2026)

## Summary

The design proof for what a covered display should do while a fullscreen Visualizer sits over it, answering plan 01
section E0. It traces how one image change spans every display, compares four options and first chose to exclude the
covered display, then records that on 30 Nov the operator replaced this with a gentle Crossfade on the covered display,
which was built. The exclusion rules are kept as history, with a few that carry over.

## Index

- [Scope and status](#scope-and-status)
- [What the source does today](#what-the-source-does-today)
- [What a covered display looks like](#what-a-covered-display-looks-like)
- [The policy: one admission set at the existing seam](#the-policy-one-admission-set-at-the-existing-seam)
- [State diagram](#state-diagram)
- [Built (30 Nov): option C, the covered display crossfades](#built-30-nov-option-c-the-covered-display-crossfades)
- [Cost (30 Nov)](#cost-30-nov)
- [Built (8 Nov, replaced 30 Nov)](#built-8-nov-replaced-30-nov)
- [Gate (M4 "Gate 4", restated as tests)](#gate-m4-gate-4-restated-as-tests)

## Scope and status

Answers plan 01 §E0 before any suppression code. Source traced at main e5960416. Owner: lead. The operator's complaint
this closes: under a fullscreen (Expanded) Visualizer the covered display "still fire[s] complex transitions which
wastes resources".

## What the source does today

One image change is one transaction across every selected display:

1. `ScreensaverEngine._show_next_image(origin)` (timer, manual next/ban, startup, RSS completion, refresh-gate resume)
   claims the image-change owner (`_try_begin_image_change_work` -> `DisplayManager.set_transition_work_pending(True)`,
   which opens the batch with `expected = _selected_destination_screen_indices()`, every display), resolves the batch
   transition, preflights the worker, and only then mutates the queue (`image_queue.next()`).
2. `image_pipeline.load_and_display_image_async` snapshots `snapshot_processing_descriptors()` (every display) and, in
   independent-image mode, takes one more `queue.next()` per further display. Decode/scale run on the worker; the GUI
   callback applies display `i` after `i * TRANSITION_STAGGER_MS`, records per-display history and schedules prefetch.
3. `DisplayManager._present_quick_captured_image` publishes directly only when the display has no source image
   (startup/first frame); otherwise it builds the batch's transition request (later displays' durations extended by
   their stagger index in `sorted(expected)`) and starts it. A display that still owns a running transition is an
   invariant failure, never a cancel.
4. `_on_quick_transition_finalized` commits `current_images[screen]` only after the destination is installed;
   `_finish_quick_transition_batch_if_complete` closes the batch when `expected ⊆ published` and nothing runs, then
   emits `transition_batch_idle` (prefetch resumes on that edge, no polling).

So a display cannot "ignore" `start_transition` or drop its completion: the batch would never close. That is the
§E problem statement, confirmed.

## What a covered display looks like

The expanded card is translucent (`cardBackgroundColor` default `#4c232323`, or a surface material sampling the
wallpaper behind it). The wallpaper under it **is visible**, dimmed or blurred. So the options split as:

| Option | Work on the covered display | Visible result under the card | Batch/history |
| --- | --- | --- | --- |
| A. Keep it in the batch, authored transition (today) | decode + upload + full transition; Glass backdrop refreshes every frame while it runs | changing wallpaper | unchanged |
| B. Keep it in the batch, commit without effect (direct publish) | decode + upload | a hard cut under a translucent card: violates fade-never-vanish | receipts intact |
| C. Keep it in the batch, Crossfade only | decode + upload + one blend; backdrop refresh during the fade | gentle change | intact (the plan's last-resort fallback) |
| **D. Exclude it at admission** | **none**: no queue advance, decode, upload, transition or backdrop refresh | the pre-cover wallpaper, static | expected set and processing targets agree; nothing to receipt |

**Decision: D, exclusion at admission.** It is the strongest safe state (§E0 item 3) and the only one that removes the
transition, the upload and the material refresh together. A static wallpaper under the Visualizer is what a
fullscreen view wants anyway. B is rejected (a visible cut), C is kept only as the documented fallback should D fail
its gate.

**30 Nov, operator: C replaces D.** A static wallpaper under a translucent card (glass, Devcurve and Spectrum's
varying transparency) is not what the operator wants: the backdrop should change, gently. See "Built (30 Nov)". The
D rules below (admission snapshot, zero targets, resume) are history; rules 2, 5 and 8 carry over to C.

## The policy: one admission set at the existing seam

`DisplayManager` owns one per-display admission state, read at the two places that today enumerate every display:

- `normal`: a destination as today.
- `covered_excluded`: the display is under an accepted Expanded Visualizer takeover **and already shows an
  authoritative image** (`screen in current_images`). It is neither expected nor a processing target.

A display with no current image is never excluded: its first image is a direct publish with no transition (startup,
Settings return, monitor wake/replay, cold launch with a persisted expanded intent). Excluding it would leave black
or desktop under a translucent card.

Rules:

1. **Admission-time snapshot.** When `set_transition_work_pending(True)` opens a batch, it freezes the batch's admitted
   set = selected displays minus `covered_excluded`. `snapshot_processing_descriptors()` returns exactly that frozen
   set while the batch is pending. The expected set and the processing targets therefore agree by construction,
   before any queue mutation, and a display is never added to (or removed from) a running batch.
2. **Coverage source.** `covered` comes from the takeover coordinator's committed state (M2/M3: from the accepted
   expand request until the collapse has committed). One owner, read once per batch admission, never per frame.
3. **Zero targets.** If every selected display is excluded, `_show_next_image` returns `False` *before*
   `image_queue.next()` with reason `no_uncovered_destination`, releases the owner it claimed and logs once per run of
   such edges (debug after the first). The rotation timer keeps its cadence; no defer queue, no retry, no catch-up.
4. **Independent images.** Only admitted displays take `queue.next()`, so no image is consumed unseen. The stagger
   index runs over the admitted targets, so the remaining display never waits a stagger behind an invisible one.
5. **Mid-batch coverage change.** A transition already running on a display that becomes covered finishes intact under
   the card (the invariant forbids cancel); the batch closes on its own accounting. The display is excluded from the
   next batch. A display that is uncovered mid-batch was not admitted to it and joins the next one.
6. **Resume (collapse).** The display rejoins at the engine's **next admitted edge**: it is a normal destination whose
   source is its pre-cover image, so it gets the authored transition from that image. No re-seed, no replay, no
   stale-destination publish, no black flash. In same-image mode both displays show different images until that
   edge (at most one interval). This is the documented trade: an immediate catch-up would either advance the
   untouched display early or add a second image path. Recorded as a possible follow-up, not built.
7. **Previous image / manual next / ban.** They use the same admitted set: the previous-image path
   (`load_and_display_image_async_with_metas`) snapshots the same processing targets, so it moves only uncovered
   displays. A ban applies to the image the ban names, as today.
8. **Shared work stays.** Source/prefetch workers are never suspended because one display is covered. Prefetch's
   per-display scaled derivatives for an excluded display are the optional deeper optimisation of E1 step 3, gated
   separately on proof that the work is exclusive to it.

## State diagram

```
                 expand accepted (display has an image)          collapse committed
   NORMAL ─────────────────────────────────────────────▶ COVERED_EXCLUDED ─────────────────────▶ NORMAL
     ▲  │ batch admitted: in expected + targets               │ batch admitted: not in expected/targets   (next edge:
     │  ▼                                                     │ running transition (from before) finishes  authored
   transition runs ─▶ finalized ─▶ current_images[s]          │ intact; pre-cover image stays              transition from
                                                              ▼                                            pre-cover image)
                                                     all displays covered: edge returns False before queue.next()
```

(a) One covered screen of two: the batch is the other screen alone (no stagger), the covered one keeps its image.
(b) All covered: every edge is a no-op before the queue moves.
(c) The last uncovered screen becomes covered mid-batch: its running transition completes, the batch closes, later
edges are no-ops until a collapse commits.

## Built (30 Nov): option C, the covered display crossfades

- The covered display is an ordinary destination of every batch again: the same rotation edge, claim, queue
  (`queue.next()` per display in independent-image mode), decode, stagger, batch accounting, history and prefetch.
  Nothing is left out, so there is no zero-target edge, no omission receipt and no resume rule: on collapse the next
  batch simply runs the authored effect there.
- Its effect only: `DisplayManager._display_transition_spec` returns `ResolvedQuickTransitionSpec.as_crossfade()` for
  a screen in `_crossfade_only_screens()`. That keeps the batch spec's own `duration_ms` (the stagger extension
  included), `requested_name` and Random record, and drops direction and effect parameters, the D10 precedent (a
  transition without a renderer runs as Crossfade with its own duration). Same request path, same
  `start_transition`, same finalization.
- Coverage: `crossfade_screens()` reads `ExpandedDisplayCoordinator.covered_unit` (rule 2, one owner) and composes it
  with the pause owner (`PauseState.crossfade_screens`: every selected screen while paused, step 13.3). It is
  frozen into `_quick_batch_crossfade_screens` when `_begin_quick_transition_batch` opens a batch, so a cover edge never
  changes a running batch (rule 5: a run started before the cover finishes intact under the card).
- Idle preparation: `_admit_idle_warm_step` warms Crossfade on the covered display and
  `_prepare_transition_run_geometry` builds no authored run geometry for it; other displays warm and build as before.
- Logged once per batch per crossfaded screen: `[TRANSITION][BATCH] covered screen=N runs Crossfade duration_ms=D
  (batch effect X)` (`paused` in place of `covered` while the saver is paused).
- Why it stays within the contract: D existed to keep authored transition work (3D scenes, multipass effects, run
  geometry, the warm-up of those) off the display whose frame the Visualizer owns, without breaking the batch
  invariants. C keeps every authored effect off it and keeps the invariants by construction, because the display never
  leaves the batch. What it adds is one two-texture blend per frame and the card's backdrop pyramid rebuilding for the
  crossfade's duration (the pyramid follows every new background frame). Other displays keep the authored effect.
  Crossfade here is a documented, logged presentation policy (like the startup desktop crossfade), not a silent
  fallback for a deactivated choice: the batch's own choice, timing and record are kept.
- Tests: `tests/test_expanded_visualizer_covered_crossfade.py` (real DisplayManager over hidden units, real pipeline
  over a stand-in owner; every duration compared with the same batch's uncovered run; disabling the Crossfade branch
  turns 4 of 11 red, the rest are negative controls and the ordinary-destination checks).
- Measurement: see "Cost (30 Nov)" below.

## Cost (30 Nov)

Interleaved live A/B, Display 1 alone (3840x2160, expanded, covered), invisible, no load, recorded music
(`nightsolong_acousticsoft1`), the operator's profile with two photos. Control: interval 3600, so no change in the
take. Case: interval 12, so four 7.0 s Crossfades per 54 s steady window (the batch's Volumetric Dissolve 7000 ms).
2 pairs per mode, 60 s each, QRhi frame timestamps plus per-pid PDH 3D % per second; a second is "clean" when every
other process's 3D (all minus saver tree minus DWM) is under 1 %. Other agents' GPU runs were live: clean seconds
Devcurve 14/46, 46/46, 45/46, 25/45; Spectrum 0/45, 2/45, 0/45, 9/46.

- **The Visualizer is untouched:** 90.0 revisions/s and 89.7 fps in every take; Visualizer swaps 4821 (case) vs
  4826 (control) on Devcurve; late 0.0 to 0.2 %.
- **What a Crossfade costs is the window's frame rate while it runs.** A background run drives the scene at the
  display's refresh: about 163 window frames/s inside a Crossfade vs about 93 at rest (the existing transition
  presentation, not changed here). The blend and the card's backdrop rebuild are small. The backdrop is 0.05 to 0.09 ms
  per frame (median).
- Cleanest take (Devcurve case 01, 46/46 clean), within the take: GPU busy 212 ms/s inside the Crossfades vs 152 ms/s
  outside. The saver tree's 3D was 20.3 % vs 16.8 %, with the governor at 1650 vs 435 MHz. Devcurve case 03: 3D 25.2 %
  vs 17.4 %. Spectrum (mostly contaminated): 3D 16.8 % vs 8.0 % and 18.6 % vs 10.5 %. Cross-take figures follow the
  clock, which other processes set (Spectrum's controls sat at 2775 MHz under another process's load), so only the
  within-take split is read.
- **Spectrum retake (lead, 30 Nov, quiet GPU, same script; `xs_*`):** clean seconds 11/46, 24/47, 22/46, 10/45.
  Clean GPU busy inside the Crossfades 156.7 and 163.9 ms/s vs 97.9 and 66.6 ms/s in the controls, the governor at
  850-980 MHz inside vs 360-390 at rest; 3D 32.2 % vs 10.4 % and 28.9 % vs 8.9 % within the case takes. The window
  frame itself is unchanged (median 0.98 ms in vs 0.96 out): the extra is the transition's ~163 frames/s and the clock
  it raises, which is the existing transition path (off limits), not the Crossfade. Spectrum is light, so the relative
  rise is large: +18 to +22 points of 3D for 7 s.
- Over the operator's interval (140 s, 7 s Crossfade) that is about 5 % of the time at +4 to +8 points of 3D
  (Devcurve), +18 to +22 (Spectrum): about +0.3 to +1.1 points averaged.
- **Blanket, not backdrop-only.** A backdrop-only rule would need a new owner of "is the wallpaper visible through the
  card" (card opacity, material, coverage), and would replace the change with no change, i.e. option D, where it is
  hidden. It would save at most that 5 % duty, so the blanket version stays.

Evidence: `.artifacts/evidence/performance/expanded_crossfade/20261130_ab/` (`ab.py`, `split.py`, `xf_ab.json`,
`xf_smi.csv`), takes under `.artifacts/evidence/visualizers/{devcurve,spectrum}/live_check/20261130_xf_*`.

## Built (8 Nov, replaced 30 Nov)

- `ExpandedDisplayCoordinator.covered_unit` (M3's cover edges) -> `DisplayManager.covered_image_destination_screens()`
  and `has_admitted_image_destination()`.
- `engine/image_pipeline.py` `_leave_out_covered_destinations`: both image paths (next and previous) drop the covered
  screens through the existing per-screen omission receipt (`set_transition_work_pending(False, screen_index=...)`)
  before any work; `_history_with_covered` keeps one history entry per display, the covered one carrying its last
  meta. Prefetch and monitor replay still see every display.
- `engine/screensaver_engine.py` `image_destination_admitted`: `_show_next_image` and `_on_previous_requested` return
  before the claim, the queue and the history when every display is covered.
- Tests: `tests/test_expanded_visualizer_covered_batch.py` (removed 30 Nov with the exclusion).
- Known limit: a Previous while covered rewinds the covered display's history entry although its image stays (it
  shows the pre-cover image either way, and the next edge after a collapse rewrites it).

## Gate (M4 "Gate 4", restated as tests)

- Pure state tests on `DisplayManager` with fake units: admitted set frozen at open; expected == processing targets;
  zero-target edge leaves queue position and history untouched; mid-batch cover/uncover; never-imaged display admitted
  while covered; stagger index over admitted displays only; the batch closes (`transition_batch_idle`) in every case.
- Engine-level trace (existing `ImageChangePerfTrace` + batch logs): expected / published / covered identities, queue
  and history before and after, active transition count, worker submissions, first-frame identity after collapse, and
  zero pending work after collapse. A test fails when an expected display has no terminal receipt.
- Measurement: GPU time and render-thread CPU on the covered display with and without the policy, through a Visualizer
  session with photo changes on the other display (relative, load recorded; no game60).
