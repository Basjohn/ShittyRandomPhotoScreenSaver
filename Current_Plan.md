# SRPSS | Current Plan

Live, ordered work only.

- `[ ]` work remains; `[~]` a candidate exists but is unaccepted (awaiting validation, never an implicit pass).
- Remove completed work; retain only extremely brief, useful native-core reference boxes.
- Durable contracts live in `Spec.md` / `Docs/` (Reference, Architecture, Guardrails, Guides); rejected mechanisms in
  `Docs/Historical_Bugs/`.
- This is not a changelog. Deferred, unadmitted ideas live in `Future_Work.md`.

**Operator sequencing (latest)**

- Step 7 (Settings foundations and live Settings) closed 7 Dec; what only a visible native window can show is in 1B.14's
  D1 session. Step 8's optimisations lead (8.W Waveform on Vulkan, then 8.V the Vulkan path's own cost), step 6 beside
  them.
- Residual Linux distribution/provider work is owned by `Linux_Plan.md`.
- Accepted reactivity stays closed unless the operator reports a new defect; no music-response changes are admitted.
- An open question a test can answer is a box naming that test; one no test can answer is a Watchlist entry (section
  5), never a box. Only Winlogon is out of agent reach (operator, 7 Dec).
- Existing live/visible/load holds and the 95% usage checkpoint remain.

**Product sequence (23 Nov, reordered 29 Nov)**

- The Vulkan-native core and the flip are done (operator, 29 Nov).
- Order from here: the needed fixes and the optimisations, then a substantial operator-reviewed quality-of-life phase,
  then Reactive Liquid / Audio Melt Pool and Concrete Rain.
- Distant SMP work and its foundation re-entry checks live only in
  `Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md`; no implementation is admitted here.
- M4 Unified Appearance Theme and Theme Studio keep their QoL place.

## 0. Scope and rules

### Rules

- One Settings/capability/CUSTOM/render/lifecycle owner and the sole Visualizer logical clock.
- No new floor, capture/DSP, renderer-side simulation, timers/polling or camera-following replacement populations.
- Preserve authored presets (mutable, never test-pinned), the stored Bubble references, accepted timings, parallel work
  and strict retirement barriers.
- CLI/sidecars, never environment-variable configuration.
- Tests: the smallest meaningful focused checks; no full suite without an operator request or a major architecture
  change. File-isolated execution is opt-in diagnosis, not a routine gate.
- Builds: GitHub native-module builds have standing operator authorization (30 Nov); frozen product builds/installers
  still need a request.
- Visual work is judged on rendered pixels against its target (`Docs/Guides/Visualizer_Visual_Tuning.md`), and any claim
  of "fixed" needs the failure reproduced first.

### Agents

- Which agent takes which work, audit choice and containment rules live in `Docs/Guides/Orchestrator_Handbook.md`
  (sections 1 and 1a), never in this plan. Plan boxes name the work, its risk and whether an independent audit is
  required; they never name a model or an effort level.
- Every agent, before handoff: rereads its owning plan box, inspects its own diff, runs the smallest focused tests plus
  every named negative control, searches callers/owners for a duplicate path, and reports exact changed files and
  evidence; an unresolved assumption is reported instead of guessed through.
- No agent autonomously rewrites storage/lifecycle/concurrency architecture, bulk-deletes or renames a subsystem,
  changes migration semantics, relaxes a proof/tolerance or invents a new SSOT to make a task pass.
- Settings/storage/lifecycle slices get an independent audit of the receipt, with the negative controls rerun, before
  merge.
- This is not a reason to bloat every task or repeat the full suite after every edit.

### Linux compatibility

- The admitted native-core/WSL2 port slice is complete (operator, 4 Dec): the native module, transport and worker were
  verified; the frozen products, DEB/AppImage paths and packaged identity were exercised; and the product ran visibly
  under WSLg/software Vulkan.
- [`Linux_Plan.md`](Linux_Plan.md#2-completed-820-milestone-and-residual-follow-up) remains the sole owner of residual
  Linux distribution and narrow provider/functionality work (for example Flatpak/FUSE/release integration or
  provider-specific verification); none of that is a global gate for Settings.
- **Windows continuity at every merged checkpoint, including an interrupted task**, remains binding
  (`Docs/Guardrails/Linux_Compatibility.md` §1, §5, §9).
- New platform-facing work (power, display, input) still ships a basic Linux path or an explicit inert one alongside the
  Windows path, so it never needs its own Linux audit later (operator, 5 Nov).

### Accepted baseline (not live work)

- Accepted: original Bubble, Extruded Bubble, Neon Lake (`shockwave_grid`), Oscilloscope, Spectrum/Rainbow Ghost, Voxel
  Sphere (`sphere`), source routing, transitions and Foundry launch buttons.
- Reopen an accepted area only for a concrete new defect; deferred or unadmitted work belongs in `Future_Work.md`.
- Historical recovery IDs, completed gates and rejected mechanisms belong in source control or their focused
  historical/investigation docs, not in this working plan.

### Architecture checklist

- `Docs/Reference/Architecture_Checklist.md` (the 6 Nov audit, verified against source on 7 Nov): AC-01 to AC-12 are
  landed; the AC-13 remainder and AC-14 to AC-16 are boxes in item 6. Nothing else in it is admitted until it appears
  here.

### If you are the lead (orchestrator)

- Read `Docs/Guides/Orchestrator_Handbook.md` before anything else, and run `tools/agent_handover.py` to see every agent
  worktree, its journal and its unmerged work.
- Agents read `Docs/Guardrails/Agent_Worktree_Rules.md`, then their item here.

### Packaging

- Ownership and build-output rules: `Docs/Guides/GitHub_Remote_Build.md`, including `release/gitpack` and batch
  receipts. What the next requested batch checks is in section 5's frozen release gate.

## 1. Order of work (strict)

- Live checklist: every open step is its own box; landed boxes are deleted at merge; keep `[~]` validation steps and
  open side defects.
- **Load runs:** game60 at most 10 minutes in total, started by the lead only; agents never start load (invisible
  checks without load, at most 3 min); the operator's own running load is not a load run and is measured under
  (`Agent_Worktree_Rules.md`). Operator, 12 Dec: "if you need load when we don't have any remember we have --game60":
  a take that needs load while none runs uses game60 without a question card.

#### State (29 Nov)

- Native and registered on Vulkan: Spectrum, Spline Curve, Bubble, the Oscilloscope, Waveform, Extruded Bubble, Neon
  Lake, Extruded Spectrum and Sphere.
- The background family (presenter, backdrop, all 28 transitions) is native on both APIs and its Python route is deleted
  (N5.2h). Sphere, the last port, is native and registered (T and C pass on both APIs).
- Every port and optimisation is proved by one method, `Docs/Guides/Native_Parity_And_Timing_Proof.md` (layers L, P, T,
  C); per-mode tools are named in each mode's own guide.

#### Order (updated 11 Dec; the only global order in this plan; each step says why it sits there)

Context

- Operator, 29 Nov: "The flip is done and a live compiled run is not on the cards till I say so. What we're doing now
  are fixes that are needed ... and the optimizations because they are significantly needed." Current-product GPU
  cost remains an optimization priority.
- Side by side: step 8 takes the slots it can use, and step 6 and the needed fixes (the NF residual defects below, the
  N5.x residuals that are real faults) take the rest.
- No frozen build, live or load session is a gate for any step; one runs only when the operator calls it. Work is never
  put off because other load is running: a take under load is the real-life case, recorded with its conditions.
- Everything else (Item 1, sections 1B, 1C, 1D, 1A, hygiene) is backlog: a slot takes from it only when no step above
  can use that slot (operator, 15 Nov); within a backlog section its own internal order holds.

Steps

- **Run order (operator, 11 Dec, reconciled with the dependencies by the lead): 13, 9, 8 with 6 beside it, 10, 11, 14,
  12.** Step numbers are names, not positions. The operator's list of 11 Dec is covered by every step below and the
  boxes they name; none of it is dropped. Parallel slot: inside step 9, section 9's per-mode Studio acceptance reviews
  beside the controls.

6. **Remaining mode-switch first-frame gaps.** The gradual native pipeline warm-up and drawn-frame reveal landed (ABI
   53); do not repeat their implementation. Attribute the remaining GUI resource preparation and route waits: Shockwave
   Grid's basin mesh (83 ms at most since 7 Dec, R-281), Waveform's floor PNG/slope decode, and Waveform's reduced
   draw rate. Use `Docs/Future_Work/Native_Core_Vulkan_Audit.md`, the operator-session I/G6 findings, and N5.4's
   timing box below.
   - The swap gap no longer reproduces at idle (7 Dec, D1, the same recording and settings: Waveform 86.6 draws a
     second, Neon Lake 89.6; step 8's attribution); under a game's load it is 8.W (c).
   - [ ] The first-entry resource work on the GUI edge: Waveform's floor PNG/slope decode and Shockwave Grid's basin
     mesh (83 ms at most, R-281). Move each off the GUI edge at its owner and prove the switch's longest GUI stall
     before and after on D1 (`live_check_mode_switch.py`). Cadence, swap interval and the Quick pacer remain untouched.
     Also at its owner (attribution of 11 Nov, evidence
     `native_core/20261111_attribution/neon_main_memory_traced.json`): `basin_mesh_vertices`' `@lru_cache(maxsize=8)`
     keeps the basin's triangle coordinates as Python tuples after the upload (22.57 MB at the Guided Setup preview's
     189 x 126 cells, plus 1.90 MB for `basin_mesh_points`; 23.69 and 30.29 MB for the larger painted-reach keys, up to
     eight kept); the renderer already holds the uploaded mesh, so the cache saves nothing per frame: drop it, keep one
     entry, or build a float32 array the upload takes directly.
7. **Window motion for Settings and the Studio**: closed 8 Dec (operator: "Very good! Give Studio exit a slightly
   longer fade 150ms and otherwise perfect. We can move on."). Owners: Spec.md "Window Motion" (the keys, Settings'
   fade and slide), `Docs/Reference/Visualizer_Studio.md` section 4 (the Studio's reveal and fades, its exit 150 ms),
   the study `Docs/Future_Work/Settings_Studio_Motion_Investigation.md`; the harness `tools/studio_harness.py`. Its
   Linux proof is `Linux_Plan.md` Phase 2's Window Motion box.
8. **The optimisations (8.W and 8.V first, step 6 beside them)**: the Vulkan path's CPU cost (the Performance box),
   further measured GPU work, the general optimisation gates, the json and per-key settings residuals.
   - Operator, 7 Dec: "EB and Bubble no longer use that many resources. However Waveform and general Vulkan could use
     optimizations significantly." Waveform on Vulkan and the Vulkan path's per-frame cost lead step 8 (boxes 8.W and
     8.V); the 29 Nov 4K figures for Bubble (88 %) and Extruded Bubble (95 %) are history.
   - Every take records the saver's GPU % and GPU ms per frame (`usage_sampler`'s engine counters, as `preflip_pack`
     does) next to fps, and each mode gets a GPU budget box with its own root cause.
   - Operator, 29 Nov: no live or load session now ("pageantry", optimisations are known to be needed); first a targeted
     4K measurement of every mode through the scripts, then the optimisation plan.
   - Each optimisation passes fast checks: its fidelity (native before against after by stored digests, touched layers
     only) and reactivity; the full reactivity check runs once per mode, after all of its optimisations pass, as the
     reactivity store compare against stored hashes (operator, 29 Nov: fast checks, never several 60 s songs redrawn
     pixel by pixel and inspected).
   - Operator, 11 Dec: not only the modes. General Vulkan and the general rendering pipeline (8.V, 8.0), each mode's
     own (8.W, 8.3, 8.4), the documented gaps (the Backlog's native-core leftovers, `Native_Core_Vulkan_Audit.md`,
     `Native_Core_Vulkan_Performance_Research.md`) and the waste step 13 measured (13.3 to 13.5, landed).
9. **Studio and mode configuration** (operator, 11 Dec: after the Studio bug, before new primitives). Every new control
   lands once, in its mode's bucket map (`ui/studio/schema.py`, `spec_properties`). The controls:
   - Waveform's Sensitivity, its stream (the whole ribbon's travel: speed and acceleration, like Bubble's and Extruded
     Bubble's stream) and Auto-Zoom (section 9, "Waveform configuration").
   - Extruded Bubble's stream and particle range sliders and Motion section (1B.10a).
   - Bubble's brightness headroom (item 8b's Bubble box) and outline thickness (QoL list).
   - The Keep View / Save Camera ruling and Oscilloscope legibility (item 9).
   Section 9's per-mode Studio acceptance reviews run beside them: step 10's integrations wait on a host mode's
   accepted Studio. Before the first new mode's Studio, which is then only its bucket map and extras.
10. **The other new primitives and the approved integrations**, right after step 9 (operator, 8 Dec: "we go on
    primitives after Step 9 so we can get some features users will appreciate"), always before step 12. Only
    primitives that need no new mode (operator, 11 Dec): N6 and N4's unconsumed items whose consumer is an existing
    mode, and item 8b's N4 / N6 integrations once each host mode's native parity and Studio are accepted. N6.1 (surface
    field) stays here: N6.8's ice-sheet edge and Neon Lake's water consume it. N6.7 (mesh shaders) moves to step 12:
    its preferred first consumer is Melt Pool. Step 10 does not end before
    N6.8's goal is met (operator, 8 Dec: "before Step 10 ends we would have achieved our Mock ... Or done our best to do
    so or better"): Parity+ against the ice mock (operator, 8 Dec: "Parity+ is the goal, we always accept uplift but
    mocks are the bar and this check is particularly harsh when it comes to fidelity"). Every part of the mock at its
    fidelity or better; a part short of the bar stays open with the lead's record of what was built and tried, and only
    the operator closes it below the bar.
11. **The QoL round** (item 9's QoL paragraph): the remaining operator defects, and the overlay control glyphs of 11 Dec
    with their theme roles (box in the QoL round, design `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`; the
    pause settings and AUTO-PAUSE moved to 13.6, operator 12 Dec). Operator, 29 Nov: as much as possible lands before
    the new modes, because each new mode holds whole cycles on its own. 8.19 Decay wobble (operator-gated) lands after
    it and before step 12.
12. **New modes: Reactive Liquid / Audio Melt Pool, then Concrete Rain** (item 9, section 7), last because each is a
    large task. N6.7's harness (item 8b) comes first, as Melt Pool's own primitive.
13. **Studio return exit, hidden work and the one pause owner** (operator, 11 Dec; first in the run order): the
    fail-closed exit after a Studio round trip, the QML warnings beside it, the widget work under the fullscreen
    Visualizer, and the one pause owner that the cover and PAUSED share. The owner is brought forward from the live
    Settings milestone because the hidden-work fix and PAUSED's resource work use the same mechanism. Boxes: "Step 13"
    below. Its user-facing parts are step 11.
14. **Theme Unification (M4) and Theme Studio** (operator, 11 Dec: after the QoL round, before Melt Pool): M4 with the
    bordered/borderless theme semantics, the Style Overrides move and Guided Setup's third choice (M4 boxes), then
    Theme Studio. The overlay roles seeded in step 11 move into the unified theme here.

#### Step 13: Studio return exit, hidden work and the one pause owner (operator, 11 Dec)

Context

- Design, code facts, decisions and proof for 13.3 and 13.4: `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`.
- Evidence for 13.2s: `logs/evidence_chest/logsa1389a1fe52.zip` (9 Dec, 22:13-22:15).

Checklist

- [ ] 13.2s Side defect (13.2's sweep, 11 Dec): the first Studio open spent 791 ms in one GUI callback
  (`SettingsDialog.open_initial_studio`, `ui/settings_dialog.py:1846`). Attributed in 13.2t (lazy imports and the
  surface's construction on the GUI thread, 1.0-1.4 s in every mode) and fixed with it: warm both where the user does
  not wait.
- [ ] 13.2t Side defect (R-283's audit, 12 Dec): the Waveform Studio's preview stalls 1.7-2.4 s right after it opens
  (`[STUDIO] preview gap`, every Waveform run; no Sphere, Neon Lake or Extruded Spectrum run).
  - Measured (12 Dec, `20261212_s131_dedup_*`): the hidden host is cleared. It is made in 123 ms, 4 s after the gap
    (`[CAPTURE] hidden host made at the first capture: 3840x2160 in 123 ms`).
  - Attributed (12 Dec): the hidden harness with `--gui-stall-stacks` (`20261212_*_s132t_attr_*`; Waveform three times
    with Feeds on and three with every Feeds widget off, Sphere twice).
    - Feeds is cleared on this path. With it off, Waveform stalls as with it on: 13 stalls against 13-16, the longest
      1.2-1.4 s either way.
    - Caveat: the pause owner now stops provider fetches during a Settings session, so Feeds reached its gate 4 times
      a run, against 120 before the merges.
  - What the GUI thread does, by stack:
    - Every mode's first Studio open, 1.0-1.4 s: lazy imports on the GUI thread, then the surface's construction
      (`ui/studio/surface.py:142`, `controller.open` `:1720`), then Qt's own work in the event loop. This is 13.2s's
      open.
    - Waveform only, 0.85 s at the workspace switch: `_rebuild_inspector` (`ui/studio/controller.py:534`), then
      Waveform's ribbon dynamics replaying history on the GUI thread. That is the 33-frame replay
      (`core/waveform_ribbon_dynamics.py` `advance`, `_advance_bands` and `snapshot`; `core/ribbon_ring.py`).
    - Waveform only, 0.39 s: the native route's shader pack and program
      (`rendering/quick/visualizer/native_route.py:197`, `:534`) and the floor images' decode
      (`rendering/quick/scene3d/waveform_plan.py:92-101`).
    - Settings' open, 0.41 s: the theme catalog loads theme files in the dialog's constructor
      (`ui/settings_theme_catalog.py:203`, `ui/settings_theme_io.py:393`). Then the Visualizers tab's build, 0.37 s
      (`ui/tabs/visualizers_tab.py:224`).
    - Each Studio commit, 0.25-0.27 s:
      - the settings snapshot's hydration reads (`visualizers_tab.py:534` through `settings_link.snapshot`);
      - the save's store publication (`core/settings/settings_manager.py:1579-1595`).
  - Fix at the owners, largest first:
    - [~] Waveform's Studio replay is spread over frames (lead, 12 Dec): the preset tiles' private evaluator replays
      its 3 s within the Studio's frame budget and answers `PREVIEW_PENDING` until it lands, the tile keeping its
      swatch (`ui/studio/waveform_adapter.py` `_preview_frame`, the controller's `_serve_preview`; rule in
      `Docs/Reference/Visualizer_Studio.md` → Previews). The frame is the one-shot replay's, byte for byte, and the
      dynamics are untouched (`tests/test_studio_preview_pacing.py`, negative control: all three fail on the old
      code). Left: the stall re-measure on a calm machine.
        - [~] Landed with R-286 (`c3e2a2cf0`, 12 Dec), each left only to the calm re-measure: the Studio's shared
              modules
      and the stored mode's adapter are imported at Settings' idle, one step a slice (`ui/studio/warm_up.py`; closes
      13.2s once measured); the theme catalogues leave the dialog's constructor (read at its idle in 25 ms slices);
      the Visualizers tab's first visit builds and styles once. Indicative hidden Sphere before and after: the
      Settings-open stall 1071-1172 to 886 ms, the first Studio open 1216-2010 to 1119 ms.
    - The commit path's reads and publication are measured per call, then cut where they repeat.

    Each fix is proven by the same runs, comparing stall counts and lengths.
  - Same change, the latent refusal: the kept host is sized to the screens at its first capture, so a larger screen
    attached later makes `_canvas_host` refuse ("smaller than the capture"), and the card never renders. Size it to
    the deliberate maximum the product captures, or remake it at idle.
- [~] Side defect (the pause audit, 12 Dec): `test_visualizer_owner_render_parity` was flaky under load. Cause: the
  core primes a build's pipeline units on its job thread and draws nothing until the last is made, so the first drawn
  frame of a bind fell at a different input on each path (the tool's fault, not the product's; `sync_present` is
  cleared). Fixed in the tool (R-285, `efb987e50`): after a bind's first frame it waits on a sleeping local event loop
  until the core reports nothing priming, raising after 60 s. Left: one `waveform_ribbon` difference in 4 loaded
  copies, unexplained (the prime wait was already satisfied there); watch the wide gate before chasing it.
- [ ] The context menu's Pause row and the Pause glyph take `PauseOwner.manual_resume` in their own boxes.

#### Step 8: optimisation plan (the 4K survey of 29 Nov)

Context

- Survey evidence: `.artifacts/evidence/native_core/gpu_4k_survey/20261129_survey/` (`findings.json`). Vulkan, Display 1
  (60 Hz), the expanded card at 3840x2160, GPU ms a frame (median): Neon Lake 6.73, Extruded Bubble 6.69, Bubble 5.23,
  Waveform 3.93, Spline Curve 1.40, Oscilloscope 0.66, Spectrum 0.26, Sphere 0.14, Extruded Spectrum 0.08; the canonical
  card costs 3.5-4.5x less for the heavy four.
- The hole is architectural, not one mode's (operator, 29 Nov: "a huge architectural hole/leak in our performance"):
  each heavy mode draws its whole scene at full 4K at a cost a 4090 should not need, Neon Lake into a 4x-multisampled
  target with three colour outputs.
- **Off limits (core rule; operator, 29 Nov: "do not fuck with refresh rate or visualizer cadence"; Spec.md "Do not
  improve counters by reducing authored cadence"; `Performance_Optimization_Contract.md` "Quick presentation
  authority"):** the Visualizer's 90 Hz logical cadence, its publication and wake, the swap interval, vsync and the
  Quick pacer. The cost is cut per frame, never by drawing fewer frames.
- The idle background is free; the scene around a running Visualizer costs 0.7-1.0 ms a frame.
- Task Manager reads utilisation at the current clock (light modes run at 400-800 MHz, so Spectrum's 0.26 ms shows 9-20
  %): judge by GPU ms and clock together.
- Fidelity (operator, 7 Dec: "everything eventually gets addressed and ideally with no fidelity loss. Fidelity uplifts
  are accepted if they ever happen"): exact cuts first; a lossy one only when no exact cut is left; an uplift is
  welcome.
- Gates for every box: an exact optimisation passes its touched layers' stored digests and the reactivity store compare
  unchanged; a lossy one (render scale, fewer samples) is shown to the operator with stills before it lands. Each box
  records GPU ms, GPU %, clock and fps before and after on D1, under whatever load runs.
- The boxes below follow reward (operator, 7 Dec: "Waveform and Neon Lake currently perform the worst"): 8.W, then 8.3
  (Neon Lake's scene cost), then 8.V.
  Step 6's pipeline warm-up (ABI 59) changed neither mode's per-frame cost: it moves a switch's compiles only.
- **Attribution (lead, 7 Dec; D1, idle, expanded card at 3840x2160, `anything_mixed2`, Usu wallpaper; Qt's whole frame
  under `--gpu-pass-timing` and PresentMon, Tooling.md 4.1; `display/d1_run/20261207_w8b_*`):** both heavy modes draw
  86.6-89.6 a second at idle (Waveform 86.6, Neon Lake 89.6; 29 Nov: 52.6 and 63.1). Per frame at 2.4-2.8 GHz: Neon
  Lake's Qt frame 3.85 ms, its surface 3.78, the process's GPU busy (PresentMon) 4.19; Waveform's Qt frame 3.61, surface
  3.53. The GPU cost is the mode's own surface; outside it ~0.35 ms (the present copy, the job thread). Windows' engine
  counter reads 48-54 % (5.4-6.0 ms a frame) against PresentMon's 4.2 ms, and the 75-82 % read earlier the same evening
  ran beside GPU test runs: judge by `gpu_frame`, `surface` and PresentMon's `GPUBusy`, never the engine counter alone.
  The window presents `Composed: Copy with GPU GDI` (DWM composes Display 1, display latency ~30 ms): presentation is
  off limits, recorded as a fact only. CPU: the main process 45-72 % of a core (8.V).
- Idle is the best case (operator, 7 Dec: "this is only without any load which is unrealistic for most users"): the
  cuts are per-frame GPU and CPU cost, which is what a loaded machine feels; a draw rate under a game's load is measured
  with `--load game60` after the operator's yes.
- **Accepted reactivity references (operator, 1 Dec; not live work):** use the eight protected High/Vulkan L/P sets and
  accepted proofing in `Docs/Guides/Fast_Reactivity_Baselines.md`; when each run happens: its 1.1; re-baselining
  (extremely rare, operator only): its 9.2.
  - Sphere remains intentionally unprotected: do not run its response windows, branch admission or replacement captures;
    fullscreen/geometry checks remain separate.
  - L/P/T/C remain separate; timing evidence for new affected changes follows the same guide, without reopening accepted
    proofing or adding trace-disabled overhead.
- **Accepted Bubble GPU baseline:** the tile pass and the lead's nvidia-smi pairs are landed (30 Nov); the native Vulkan
  audit's H7 owns the evidence. No outstanding tile-pass implementation, merge or baseline run.
- The other step 8 items stay in their boxes: the Vulkan path's CPU cost (Performance), the Studio's screen-sized hidden
  host, the json and per-key settings residuals.

Checklist

- [ ] 8.W Waveform on Vulkan, first (operator, 7 Dec). Cadence untouched: (a) its GPU cost, the surface 3.53 ms a frame
  at 4K expanded (7 Dec attribution above; 3.93 in the 29 Nov survey), cut exactly first. Split (8 Dec, hidden host, no
  display: `native_stream_cost.py` over a 20 s `human_heavy1` delivery at 3840x2160 expanded, item 3812x2132, 240 frames
  from input 1200; `native_core/w8_waveform_cost/20261208_vulkan_4k_expanded`): whole 3.56 ms median, the units 3.72:
  the floor 1.69, its pre-pass 0.56, the ribbon resolve 0.37, the sky 0.30, the ribbon body 0.22, the rest under 0.1
  each. The floor and its pre-pass are 60 %: the first exact cut is there. The floor by variant (8 Dec, same take,
  attribution only, the source restored and the packs rebaked byte-identical;
  `w8_waveform_cost/20261208_floor_variant_*`): of its 1.70 ms the albedo grain (two anisotropic reads) is 0.38, the
  broad slope (two anisotropic reads) 0.39 plus 0.11 in the pre-pass, the ground light 0.15, the fog volume read twice
  0.015 (noise: not worth a change); the rest (~0.8: the ray hit, the mist, the 4x-sample writes) stays. Next: the
  grain, the slope and its rise are view-fixed (world position and its screen gradients only), so with the camera still
  they are the same every frame: cache them per pixel in a single-sample 32-bit float target re-drawn only when the
  camera, the item size or the preset changes, and read them back (exact: the same arithmetic, stored at full
  precision). Up to ~0.85 ms of 3.56 at 4K; first the camera's motion in the saver (no per-frame drift in
  `scene3d/waveform.py` or `waveform_plan.py`; confirm in the native route: a camera that moves every frame makes it a
  no-op). The yielding floor (`waveform_ribbon_floor_give`, off by default) moves the hit point with the music: with it
  on, the cache holds only where no dent reaches, or stays off. The camera (8 Dec): `waveform_camera` is the settings,
  the card's framed view and the zoom only, so it holds between frames in the saver unless Dynamic Zoom is on (the zoom
  moves the projection every frame; the cache is then off, below). The core work it needs: a single-sampled target of
  four `r32f` attachments (grain rgb, rise; no `rgba32f` target format exists) kept across frames, and its pass drawn
  only when its key changes (camera, item size, the floor's recipe values) without the target being cleared on the
  frames it is skipped. Read 8 Dec (`mode_content.cpp`, the record loop): a scene target's first run of every record
  begins and clears it even when its passes' `when` skips their draws, so today no target keeps content across records.
  Landed 8 Dec: ABI 60 (`Native_Port_Playbook.md` owns the rule): a target declaring `"persistent": "<record u32 key>"`
  (single-sampled, no mips, no `previous_frame`, not a cube, its passes one run of draw passes without `when`) has that
  run kept whole (no begin, no clear) while it holds its last drawn run (the same build, allocation generation and
  content size) and the key equals the value it was drawn at, and drawn whole otherwise; a run with a missed draw holds
  nothing. Keyed by value: the first form (c8c953ca, a `when` flag) passed its round
  (`native_core/n5_6/20261208_w8_persistent`) but lost a change when a newer record replaced the flagged one before a
  draw (found designing the cache pass; its audit agreed). The keyed module 97fc53f1 passes the focused tests (62) and
  `eb_core_check.py --rounds persistent skip` on OpenGL and Vulkan, validation clean
  (`native_core/n5_6/20261208_w8_persistent_keyed`). The floor cache landed 8 Dec on it: `FLOOR_FRAGMENT` writes the
  grain (rgb) and rise into four r32f attachments of `floor_cache` (`SRPSS_FLOOR_CACHE`, pass files
  `waveform_floor_cache.vert`/`.frag`, the floor's block shared whole) and the floor reads them by `texelFetch` at
  `gl_FragCoord` (`uFloorCache`, samplers 9-12; the Python renderer leaves it 0). The switch and the key are the
  record's (`waveform_native_schema.project`, `floor_cache_key`: a crc32 of the values the pass reads): on only while
  the camera holds (zoom exactly 1: Dynamic Zoom moves the projection every frame, where a cache is redrawn every frame,
  +1.2 ms at 4K) and the yielding floor is off; off, the key is 0 (one draw, never read). Six of seven shipped presets
  and the defaults have both off; the acceptance fixture has both on. VRAM 16 bytes a pixel (~130 MB at 4K). Still
  camera at 4K: the floor 1.008 -> 0.591 ms median (-41 %), the cache kept; fidelity: the moving camera identical to
  native-before at 4K and 1080, the still camera speckle only (1-2 pixels a frame, 1 LSB, in 8 and 6 of 60 frames: the
  two variants' float rounding; the same delivery with the cache off is identical), OpenGL against Vulkan PASS both ways
  (`native_core/w8_waveform_cost/20261208_floor_cache_proof`, its README). Audited 8 Dec (e47764e1f): the key gains
  `uFlat` (the pass returns before writing on a flat floor), and
  `test_the_floor_cache_key_covers_every_value_its_pass_reads` traces the pass's code against `FLOOR_CACHE_INPUTS`, each
  exemption named. Limit (`floor_cache_key`'s docstring): the maps enter by path only and the core holds a kept run
  across a texture upload, harmless while they are fixed assets; a map that becomes a setting needs the held run to
  carry its textures' generation first. (b) [~] Waveform's first entry off the GUI thread (step 6, 8 Dec):
  `waveform_plan` owns `SCENE_SAMPLES`, `BURST_QUAD` and `floor_vertices`, so the native route never imports the GL
  renderer (its Waveform imports ~0.7 s cold -> 0.11 s), and `native_route.prepare_mode` (`MODE_PREPARE`: the record's
  modules and the floor maps' decode) runs on the app's IO pool from the activation request, the decode taken once by
  `floor_images`. D1 (devcurve, eight switches, recorded music): Waveform's entry largest swap gap 945 -> 963 ms,
  unchanged, because the gap was never GUI work (attributed 8 Dec, below); the GUI stall stacks lose the 207 ms import
  stall in `waveform_program`, and the whole scene's worst frame at the entry (PERF_HUD `dt_max_ms`) 302 -> 170 and 127
  ms (single runs). Kept, not reverted: once the priming hold below is gone, these ~0.2-0.4 s of GUI work (the floor
  decode 120-220 ms, the imports) would sit on the entry's critical path. Not accepted until a D1 entry run after the
  hold's fix.
  - [~] Audited 8 Dec (Opus Medium, lifecycle); fixed the same day. M1: an abandoned Waveform request held its
    decoded floor maps (~25 MB) until the next Waveform entry. M2: a fill that ran after its send decoded the
    maps a second time and held them. Now one reservation (`rendering/quick/scene3d/waveform_prefetch`,
    standard library only, so the GUI thread's cost at the request is the reservation) settles who decodes through
    its `Future`: the send cancels a pending one and decodes itself, waits for a running one, uses a done one whose
    key is its floor; a cancelled fill does nothing. The owner releases what it prepared at its first idle sync
    (committed or abandoned) and at retire (`release_preparations`); another mode's request drops it as before.
    Tests: `tests/test_native_waveform_route.py` (taken once and waited in flight; a send overtaking the queue, the
    late fill a no-op; release and supersede; the owner's idle release). L1, accepted: with two displays, one
    owner's request or release drops another display's Waveform reservation; that send then decodes on the GUI
    thread, as before step 6 (no leak, no double decode).
  - Attribution (8 Dec, D1; tools and README in `visualizers/devcurve/import_trace/20261208_all_modes_d1/tools`:
    a per-process import trace, a 10 ms GUI-thread sampler, the frame trace's events per switch). During Waveform's
    810 ms gap Qt renders the scene throughout (~110 fps), the worker publishes, the GUI sends every update; only
    `native_visualizer_draw` stops. The GUI thread sits in Qt's event loop (no Python run over 30 ms). The cause is a
    designed hold: `waveform_frame_ready` holds every frame until the ribbon's model is `ready`, and
    `WaveformRibbonModel` primes its 256-knot idle history 4 knots a logical step (`core/waveform_ribbon_dynamics.py`,
    "a bounded activation preparation step"): 64 steps x 11.11 ms = 711 ms held, for 74 ms of CPU in all (worst
    step 14 ms, the first). The render side is not it (`native_warm`: 29 pipelines created in 8.7 ms, primed 31.7).
  - [~] The priming hold (step 6; the operator's go-ahead 8 Dec, superseding the Waveform performance note's "do not
    retune priming"): `PRIME_KNOTS_PER_STEP` 4 -> 32, so a new model is ready after 8 logical steps (~89 ms) instead
    of 64 (711 ms). Not all at once: the model is built inside the first logical step (the frame runtime's `advance`),
    so the whole history there would be one ~58 ms step; 32 knots cost 7.3 ms a step here (0.23 ms a knot), inside the
    11.11 ms step. A fixed count, never a time budget (replays and the worker's identity gates need the same steps
    primed on every machine). The same knots in the same order (the idle history is a function of the index alone),
    and the model's state at `ready` is the same, so the live reaction to music is unchanged from there (test: the
    same live inputs after either priming give equal snapshots); replays that start at activation draw from their
    8th input, not their 64th (their undrawn priming inputs 63 -> 7). Built 8 Dec
    (`test_the_priming_rate_changes_only_when_the_model_is_ready`: 64 -> 8 steps, the same history, equal live
    snapshots, a control; the 809 Waveform and ribbon tests green). D1, all nine modes switched in turn
    (`visualizers/devcurve/live_check/20261208_priming32_all_modes_d1`): Waveform's entry gap 963 -> 409 ms, its
    switch 1599 -> 1060 ms; the others as before (sphere 88, Extruded Spectrum 95, Neon Lake 248, EB 299, spectrum 71,
    oscilloscope 87, bubble 102, devcurve 85). What remains of Waveform's is no GUI work (no GUI-thread Python run of
    30 ms) but Qt's own render pass stalling 248 ms at the program change, the Neon Lake/EB class (the box below).
    Audited 8 Dec (Sonnet): sound (priming returns before time advances; nothing reads the old rate). Onsets are now
    admitted from the 8th step, not the 64th (the intended gain; the model's reaction from ready is unchanged); three
    tests that primed a fixed 64 steps now prime until ready.
  - [~] PyOpenGL contamination of the native path (operator 8 Dec: "improving architecture, not leaving debt"). The D1
    import trace over all nine modes (`visualizers/devcurve/import_trace/20261208_gl_importers_all_modes_d1`, every
    module that imports PyOpenGL logged even when already loaded): the 2D modes (spectrum, oscilloscope, bubble,
    devcurve), Sphere, Neon Lake and the worker process import none; the app's startup loaded `OpenGL.GL` through
    Extruded Bubble's native shaders (`gl_programs.extruded_bubble_program` taking GLSL from `scene3d.defocus`,
    `probe` and `target`, which imports `shafts`: 285 ms on the GUI thread, 1.1 s cold), so every later import was
    free; Extruded Spectrum's values imported `scene3d.shadows`, Waveform's eight `scene3d` GL modules, and EB's and
    Neon Lake's values `scene3d.target._bucket` and `shafts`. Built 8 Dec: every GL-free definition the native path
    read moved to a GL-free owner, the GL modules importing it back (their GL classes, tests, tools and labs
    unchanged): the scene target's emission/OIT text -> `gl_programs/scene3d.py`; `gl_programs/scene3d_defocus.py`,
    `scene3d_probe.py` (text, tap count, face rotation and projection), `scene3d_shafts.py` (the shafts' source,
    GLSL and program declarations, their names public); `scene3d/shadow_geometry.py`; `scene3d/ribbon_values.py`
    (`RibbonValues`, grade, sweep, bursts' values); `scene3d/waveform_values.py` (floor give, fog volume, pulse rim,
    colour grade, field values). EB's and Neon Lake's values read the native bucket owner
    (`native.scene_targets.bucket_pixels`, the same rule) instead of the Python renderer's private `_bucket`.
    Guard: `tests/test_native_path_gl_free.py` (every import, function-local ones too, under the native path's roots
    against the modules that load PyOpenGL at module level, transitively; a control). Proof: importing EB's, Neon
    Lake's, Extruded Spectrum's and Waveform's native paths and `native_route` leaves `OpenGL.GL` unloaded; layer L
    identical to the store for six modes and EB's full set (`native_core/step6_gl_split/20261208_store_l_<mode>`;
    Waveform's store is the side defect below); EB's packs 38/38 current, the split byte-identical. The chunked suite
    (8 Dec): every red attributed and fixed but the boxed render-parity race (Watchlist), among them step 6's own
    prefetch thread, which `test_policy_compliance` refused as a raw `threading.Thread`: `prepare_mode` now runs on
    the app's ThreadManager IO pool (the owner keeps the manager `configure` gives it; none, nothing is prepared),
    and a request for another mode drops an untaken preparation (`MODE_DISCARD`: a superseded Waveform request held
    its decoded floor maps until the next Waveform entry; a test's leftover found it).
    Audited 8 Dec (Sonnet): moved code identical, the bucket rule equal, no import cycle; the guard's analysis
    hardened from its findings (a package's relative imports anchor at the package, an import names its parent
    packages, module-level `try`/`if` imports count; controls for each). Pending: a D1 run of all nine modes with
    the importer trace (startup without `OpenGL.GL`).
    PyOpenGL's remaining consumers, statically audited 8 Dec: `gl_error_policy` imports the bare package (its
    flags); `mip_chain` and `offscreen_target` import `OpenGL.GL` inside the functions that call GL; the modules
    that load it at import are `scene3d`'s Python GL renderer (15, `target` among them), which nothing outside
    `scene3d` reaches any more, the registries' string-named `scene3d` modules included. The one runtime path
    left, fixed: the photo transitions' `native_scene.motion_geometry` read `scene3d.target._bucket`, loading
    PyOpenGL at a motion-blurred 3D run's first frame; it reads `native.scene_targets.bucket_pixels` (the same
    rule, pinned by `test_native_scene_targets`), and the guard covers `native_scene` and `native_background`.
    Whether PyOpenGL can leave the product (the Python renderer's tools, labs and harnesses) stays open.
  - [ ] Neon Lake and Extruded Bubble entries (D1): the native draw pauses ~265 ms and Qt's own render pass ~145 ms
    (`quick_before_rendering`), a render-thread stall at the program change (their pipelines: 19 created in 9.2 ms and
    48 in 11.3 ms, so not pipeline creates); attribute it inside the core's program change (target allocation, texture
    and mesh uploads, first records) before any fix.
  Evidence `visualizers/devcurve/live_check/20261208_step6_switch_*_d1`, `20261208_import_trace_all_modes_d1`,
  `visualizers/extruded_bubble/live_check/20261208_step6_waveform_entry_stacks*_d1`,
  `20261208_waveform_entry_gui_samples_d1`. (c) its draw rate under a game's load (86.6 a second at idle on 7 Dec, 52.6
  on 29 Nov), the operator's yes for `--load game60` first, any fix at the route's owner, never the publication rate,
  swap interval or pacer. Fidelity by stored digests, reactivity by the store compare.
- [ ] 8.V The Vulkan path's own cost, second (operator, 7 Dec: "general Vulkan"): the saver's CPU on native Vulkan is
  28-36 % of a core inside a transition run against Python OpenGL's (the Performance box under "Resume here" owns the
  like-for-like measurement and the root cause at the present path, frame driver, trace and sampler), and 8.0's
  per-frame cost outside the mode's passes.
  - [ ] Attribution (lead, 12 Dec; Spectrum expanded over D1, hidden, 90 a second; the frame trace of
    `display/d1_run/20261212_8c_spectrum_covered_b`, `tools/frame_trace_report.py`). The GUI thread's chain from the
    worker's wake to the present request is about 0.92 ms a frame:
    - the wake to the snapshot, 0.26 ms;
    - the snapshot to the commit, 0.05 ms;
    - **the commit to the present request, 0.61 ms median.** That is `_request_present()`
      (`widgets/spotify_visualizer/quick_presentation_sync.py:275`): the owner's `sync_present` into the native route's
      `sync`/`card` and the mode's presentation (`spectrum_presentation`, `_ortho_item_matrix`, `_host_window_origin`,
      `scene_controller.apply_visualizer_presentation`), rebuilt every frame. About 5.5 % of a core at 90 a second.

    Qt's render-thread phases sum to about 0.26 ms. Split (the lead's probe, 12 Dec; hidden Spectrum take
    `display/d1_run/20261212_8v_probe_present`, 5225 frames): the 0.55 ms is almost all one call, `item.update()` on
    the native `CompositeItem` (`rendering/quick/scene_controller.py`, `request_visualizer_present`), which is Qt's own
    `QQuickItem::update()` (no override in `native/core/src/composite.h`): about 0.34 ms of thread CPU and 0.2 ms
    waiting, per frame, about 3 % of a core at 90 a second. That is the window's update request, so it is
    presentation and wake timing: off limits, and not cut here. The Python around it costs about 0.01 ms.
    Remaining in 8.V: the GUI thread's other native work per frame (polish, animations, sync; about 0.4 ms) is Qt's
    frame too. 8.V's next candidates are outside the frame: per-frame work our owners do that repeats with unchanged
    inputs, found with WPR native stacks (`tools/scheduler_trace_capture.py`; the machine has elevation).
- [ ] 8.C The Expanded Visualizer covering a display. Re-measured by the lead, 12 Dec, with `d1_run --cpu-attribution`
  (hidden, D1, Spectrum, 15-55 s after the reveal; `display/d1_run/20261212_8c_spectrum_covered_b` with
  `anything_mixed2`, `_noclip` with the live loopback). The main process is at 22.4-23.0 % of a core (the sampler's own
  3.4 % included) at 79.5-89.5 frames a second, about 2.2 ms a frame:
  - the GUI thread 11.8-12.2 %, with under 1 % of its samples in Python (the rest is Qt's own frame work in C++);
  - Qt's render thread 6.0-6.1 %;
  - the worker's wake listener 0.6 %.

  13.4's 75-77 % (`pause_owner/{before,after}_covered`) does not reproduce, with or without the clip; those runs shared
  the machine with GPU test batches. Covered against card (the lead's retake, 12 Dec, after the worker fix; hidden on
  the primary with Display 1 off, Spectrum, `anything_mixed2`, about 93 frames a second;
  `display/d1_run/20261212_8c_retake_{covered,card}`; usage samples 30-75 s): both stayed on the engine worker.
  - Covered: the app at 41-44 % of a core, the main process at 21-26 % and the worker process at 18-19 %.
  - Card: the app at 49-58 %, the main process at 30-39 % and the worker process at 18-19 %. The photo scene renders
    beneath the card (Qt's render thread at 13.1 % against 5.7 %), and the IO pool loads images (4.6 %).

  At 1440p, covering a display costs less than the card. That is not the 4K case 8.C is about: 13.4's 75-77 % was
  taken on Display 1 at 4K, and covered_b's 22-23 % main process (4K, before the worker fix) has no 4K card or
  worker figure beside it. What is left:
  - Open, not blocking (operator, 12 Dec): retake covered against card at 4K on Display 1 (hidden) once it is back, same
    shape, with the worker's CPU.
  - The worker process's steady 18-19 % of a core in both cases (its logical tick, compute lanes and loopback) is the
    largest single Visualizer cost now. Split it by thread in the worker process before any cut:
    `tools/cpu_attribution.py` now reports every child process of the saver by thread (12 Dec), named by Python 3.14's
    native thread names. The split (hidden covered take, 1440p, `anything_mixed2`,
    `display/d1_run/20261212_8c_worker_split`): the worker at 19.7 % of a core is `srpss-visualizer-logical` 10.6 %
    (about 1.1 ms a publication at 93 a second) and `compute_lane_0` 8.9 % (about 1.0 ms), the rest under 0.2 %. By
    function (the worker's own sampler, `20261212_8c_worker_stacks{,_si}`; the `_si` take lowered the GIL switch
    interval to 0.5 ms to see the 1 ms bursts, which doubled the worker's CPU, so only its shares count): the logical
    thread spends most of its CPU in its paced 4 ms sleep slices (`logical_runtime._wait_until`, pacer wake timing, off
    limits); its step is about 17 % of its samples: the Spectrum capture 6.9 (`spectrum_frame_runtime.resolve` 4.6, the
    solid hysteresis 2.6), the clip feed 4.2 (`recorded_capture.offer`, the harness's recorded music, not the product),
    the frame codec 3.2. Compute lane 0 is `fft_to_bars` 5.7 and the beat engine's analysis. No single hot spot: the
    cost is spread across per-frame Python, most of it in the bar and Spectrum code (reactivity, untouched unless the
    operator asks); the codec's 3.2 is the one cut outside it, too small to chase.
  - 8.V's GUI-thread frame cost is Qt's own (see 8.V).

  Cadence untouched.
- [ ] Side defect (lead, 12 Dec, `display/d1_run/20261212_8c_spectrum_covered_game60`): under a CPU-starved machine
  the engine worker did not answer its first configure in 6000 ms, so the Visualizer ran in process for the whole run
  (`[SPOTIFY_VIS][ENGINE_WORKER] ... disabling the worker for this run`), adding its logical tick, compute lanes and
  loopback to the main process exactly when the machine is busiest. The fallback is the designed, warned one; the
  defect is that it never re-attempts the worker once it answers. The worker no longer builds presets before its first
  answer (merged 12 Dec); whether that alone keeps it inside 6000 ms under load is the lead's hidden take.
- [ ] Startup (the lazy-preset audit, 12 Dec): the main process still builds all nine modes' presets on its main
  thread inside `SettingsManager()` (`main.py:609` and `:870`, through `normalize_visualizer_section_mapping` and
  `resolve_all_preset_indices_from_mapping`, `visualizer_preset_indices.py:217`), about 1 s of startup; normalising
  needs each mode's Custom index, not its presets. Find whether a per-mode Custom index can be read without a build.
- [ ] Side defect (tooling, 12 Dec): `tools/gpu_load_generator.py --profile game60` on an already busy machine took 102
  s to calibrate, then achieved 0.4 fps at 4 % GPU (22 CPU workers at duty 0.95 starved its own frame loop): the
  reference load did not form, so that take is a CPU-starvation case, not game60. The generator must report a load that
  did not form as a failure (and stop), never as `ready`.
- [ ] 8.0 The broad per-frame fault (operator, 29 Nov: "There is a broad architectural performance fault. Even
  Devcurve uses 30% GPU when it would use under 10% before"). Reproduced by the lead: Devcurve expanded at 4K on Vulkan,
  D1 fullscreen, 40 s (`display/d1_run/20261129_gpu_attr_devcurve_fullscreen`): the saver's process 20-35 % (median ~26
  %), dwm.exe 0.2-1.3 % (not composited), the GPU at ~750 MHz and 50-57 W against 36 W idle. About 2.9 ms busy a frame
  at that clock, of which Devcurve's own passes are ~1.4 ms: half is outside the mode, and the mode's half is itself far
  too much for a curve. Find and rank what every frame pays outside the mode's passes (the native surface and its
  composite, the Quick scene's whole-window render, card materials, widgets, the background presenter, the swapchain
  format, extra copies or resolves) and fix it at its owner.
  - [ ] Round 2 residuals (8.6 folded in, same mechanism; exact lobe sharing and opaque-cover rejection are landed; the
    time outside the timed command buffer is attributed, 7 Dec above: ~0.35 ms, and the window is composed by GDI copy,
    not flipped as 29 Nov's DWM reading suggested): (b) every full-screen 4K layer that is static or hidden between
    Visualizer frames: skip what the mode's output covers opaquely (exact), fold static layers, drop clears a pass fully
    overwrites (exact); (c) any further provably exact Devcurve per-pixel cut after the landed shared-lobe sampling; a
    2x2 lobe skip is lossy and waits for 8.9. No mode is "too complex" for a 4090: every figure is our code's.
  - [ ] Composite zero-texel discard (built, merged with step 6): its `native_stream_player` identity run; the live A/B
    goes with 8.0's next D1 take.
  - [ ] Lever (c), the mode straight into Qt's pass instead of through the 4K RGBA8 surface (a rounding change that
    removes an 8-bit quantisation, the Vulkan uplift rule: stills and a diff map to the operator at merge):
    evaluate against `composite.h`'s reasons; step 6 is merged. Dimming folded into the background draw:
    rejected (1 LSB on Vulkan at 12 of 16 values).
  - Native core / Vulkan audit: follow its latest operator-session I5 and displays-on H findings; use nvidia-smi for
    cross-API comparisons. The earlier PDH-derived Vulkan/OpenGL overhead is disproved. Remaining GPU and first-frame
    work is routed in Resume here and 8.4; no repeat of the rejected resolve-change experiment.
- [ ] 8.19 Decay wobble/judder on falling bubbles, Bubble and Extruded Bubble (operator, 30 Nov: "a little bit of wobble
  as a bubble decays which breaks the feeling of smoothness"; the earlier ease + aim attempt was reverted, "you ruined
  EB reactivity"). **Later work: after the QoL round (section 1's Order step 11), before Melt Pool (step
  12).** Any change needs the operator's explicit approval first, shown: lag/latency/reaction measurements
  (rise AND fall onset lag, drawn radius against the unsmoothed path; falls are latency too) and 10 s quality-88 WebPs
  of before and after showing the difference. No fall smoothing that delays a fall.
- [ ] Side defect (30 Nov, found by the 17 A/B agent, pre-existing): `tests/test_artifact_paths_contract.py` fails twice
  on `tools/gpu_present_trace.py` (`--out` bypasses `artifact_paths`; `tempfile.mkdtemp` at line 128 never cleaned up).
- [ ] Side defect (operator, 30 Nov, not urgent): Studio, Extruded Bubble: Drift applies only to big and small bubbles
  in the Studio, not to microbubbles. Root-cause (Studio adapter vs the simulation's microbubble path), compare live.
- [ ] Extruded Bubble near-defocus residual: after the landed lens-budget correction, inspect the fine-gather hand-over
  around 8 px and highlight-sprite coin chains on bright rims; shader work belongs with 8.4, not baseline capture.
- [ ] **Shared Extra Calm quality edge:** carry Spectrum's demonstrated tiny alternating-input latch cycle into the
  separately authorized 8.19 mechanism review. Extra Calm is optional/default-off and the shared implementation is
  unchanged. The port has no identified wiring blocker, but increasing Calm is not guaranteed to reduce every final
  motion metric. Preserve the retained counterexample; do not retune Bubble/EB or solid-bar hysteresis under this item.
- [ ] **8.10 3D Quality architecture + granular user controls** (operator 29 Nov / expanded 4 Dec). The current Settings
  → 3D Quality page is too thin for the native/Vulkan era: keep the existing General → family → mode
  High/Balanced/Performance/KAK inheritance, but split **budget tier** from individually useful rendering-quality
  mechanisms before adding more controls. Binding design and implementation order:
  `Docs/Future_Work/Scene3D_Quality_Architecture.md`.
  - [ ] **8.10a God-struct avoidance first.** Inventory every current `Scene3DDetail` field and `scene3d_detail`
    consumer, then preserve today's effective pictures while introducing one typed quality-feature registry/resolver.
    `scene3d_quality.py` remains the tier/inheritance authority; mode descriptors declare only supported quality-feature
    IDs; shared feature semantics live once in the feature registry. Do not add `vrs`, DLSS, reflection/fog/surface
    knobs, etc. as an ever-growing `Scene3DDetail` dataclass. Do not create per-mode Settings builders or persistence
    islands.
  - [ ] **8.10b Descriptor-driven 3D Quality UI.** Under 3D Visualizers, each active 3D mode gets its existing Detail
    row plus **only** the granular quality controls that mode has actually admitted. Every row shows its effective
    `Now:` state/reason. Unsupported/unrelated modes do not display a meaningless disabled row. These controls are
    presentation quality, never Visualizer preset or Studio-authored values.
  - [ ] **8.10c One Render Method path; Native/MSAA first.** Do not present MSAA, DLSS and FSR as independent additive
    switches. Add one mutually exclusive per-mode Render Method model: `Auto / Native / NVIDIA DLSS / AMD FSR`, but
    expose only methods that the mode/provider has actually admitted. The selected method reveals only its subordinate
    row: Native → `Anti-aliasing: Auto / Off / 2x / 4x MSAA`; DLSS → its admitted DLAA/Quality/Balanced/Performance
    choices; FSR → its admitted Native AA/Quality/Balanced/ Performance choices. Start with Native only. Inventory fixed
    versus tier-derived sample requests, compare 2x against 4x for the operator, and preserve exact old Auto behaviour
    before any default change. Switching methods preserves the user's last subordinate choice for each method but never
    makes Native MSAA and temporal reconstruction simultaneously effective on the same scene input.
    - [~] 2x against 4x, looked at (8 Dec, the operator's question; evidence `visualizers/msaa_2x_vs_4x/20261208`,
      Vulkan and OpenGL, a runtime-patched variant, no product change). Nothing assumes four samples (the per-sample
      shaders loop on `uSamples`/`gl_SampleID`; `scene_targets.cpp` clamps the request); the Vulkan NaN resolve was
      only ever the rejected fast clear. 4x against 2x: EB 0.36 % of pixels at 1440p, 0.17 % at 4K, scattered
      glow speckle, silhouettes shader-antialiased; Neon Lake 2.2 % and 1.9 %, dotted 1-pixel steps on the shore
      and horizon, and 1x is barely further (2.3 %): its edges are mostly the ray-marched surface, which MSAA does
      not touch. The operator: "no noticeable loss". Sources: the tier (`scene3d.py:83,85`, High 4, Balanced 2)
      for EB, Neon Lake and Sphere; Extruded Spectrum the tier's count x2 under Smooth Edges; Waveform a fixed 4
      (`waveform_plan.py:39`, D14 choice D); Oscilloscope 1. Next: the GPU cost per mode at 4K, 4x against 2x and
      1x on a quiet GPU (gpu_frame with PresentMon GPUBusy; the 15 Nov figure, 0.4-0.6 ms for 4x over 1x, was
      a plane, not EB's per-sample OIT resolve or Neon Lake's three-output target), then the default with the
      operator.
    - [~] 2x is the visualizers' most (the operator, 8 Dec: "even just going to 2x MSAA maximum would be a gain if
      nothing breaks"; rule: `Docs/Future_Work/Native_Core_P3_Decisions.md` D14 point 7's amendment). Landed:
      `scene3d.SCENE_SAMPLES_MAX` 2, enforced by `scene_samples`; High's `overlay_samples` 2 (EB, Neon Lake, Sphere);
      Waveform's fixed 2; Extruded Spectrum's Smooth Edges the tier's count on, single-sampled off (a factor under a 2x
      cap had no effect). Transitions keep their Antialiasing choice. Checked first (`more/` beside the first evidence):
      no mode breaks; Sphere, Waveform and Extruded Spectrum (from 8x) slightly softer, dotted edge pixels; Waveform's
      edge-on sheets continuous at 2x. 4K Vulkan, whole frame (`native_stream_cost`, hidden host): EB 7.30 -> 7.01 ms,
      Neon Lake 3.11 -> 2.76, Waveform 3.59 -> 3.22, Extruded Spectrum 0.186 -> 0.102 (from 8x), Sphere 0.229 -> 0.203;
      three runs ramped their clock (relative figures). Stores re-baselined with this reason: Extruded Spectrum's L and
      P (25 runs, 8 Dec, `visualizers/extruded_spectrum/store/20261208_msaa2x`). EB's L and P (13 runs,
      `visualizers/extruded_bubble/store/20261208_msaa2x_b`). Neon Lake's L and P (195 runs, every one stored,
      `visualizers/shockwave_grid/store/20261208_msaa2x_b`). Sphere has no store (the operator, 1 Dec: an unprotected
      placeholder). Waveform's L and P (5 runs, every one stored, under its accepted speckle,
      `visualizers/waveform_ribbon/store/20261208_msaa2x_speckle`). Not TAA (motion vectors for every procedural
      surface, ghosting on beat-driven flashes, history breaks the deterministic stores; temporal AA belongs to
      DLSS/FSR's admitted modes); not SMAA as a default (an added pass that softens stars, sparks and distant bubbles
      and shimmers in motion). Neon Lake's stair-steps are its ray-marched surface, which no MSAA count touches:
      analytic (fwidth) antialiasing there, inside 8.3.
  - [ ] **8.10d VRS becomes user-controllable only after renderer admission under 8.9.** For each mode that earns a VRS
    route, expose `Auto / Off / On`. On means “use this mode's accepted VRS recipe”, **not blanket 2x2**: protected
    lines/dots/particles/silhouettes/specular edges remain 1x1 exactly as the §6 suitability matrix requires. Initial
    Auto policy: High Off; Balanced/Performance/KAK On through the accepted conservative recipe, with a mode-specific
    override only when evidence justifies it. VRS may coexist with Native/DLSS/FSR only after that exact combination is
    admitted for that mode; otherwise the row reports a concise unavailable reason while preserving the stored VRS
    choice. On OpenGL or unsupported Vulkan hardware likewise retain the stored choice and report the effective
    unavailable/off reason; never manufacture an OpenGL VRS twin.
  - [ ] **8.10e Later quality controls use the same registry path only when they matter** (reflection, shadow,
    volumetric/atmosphere, soft-layer resolution, surface quality, later per-mode reconstruction where separately
    admitted). **Frame Generation is not part of this quality architecture** and 3D Transitions do not gain
    DLSS/FSR/reconstruction controls without a newly measured transition-specific problem and operator approval. Mesh
    shaders, subgroup operations, raw Vulkan, descriptor indexing, attachment load/store policy and other implementation
    mechanisms are **not** user controls merely because they exist.
- [ ] 8.3 Neon Lake's scene run (seven passes into one 4x MSAA 4K target with three colour outputs and depth): the
  surface is 3.78 ms a frame at 4K expanded and boost clocks (7 Dec attribution above; 6.60 in the 29 Nov survey). Split
  it, then drop what no pixel needs (unused outputs, samples where no edge needs them, resolve cost). Its draw rate is
  89.6 a second at idle (63 on 29 Nov); under load it goes with 8.W (c).
  - [ ] Round 2 (a successor from the journal): the reflected sky is a function of direction, so
    evaluate it once a frame into a direction-parameterised sky map the glass and water sample (and the sky background
    pass where it matches), instead of per fragment. Neon Lake is one of the last three ports: matching within reason is
    the lead's call (stills at full resolution against before, crops of glass, water, horizon). Then the water shine the
    same way if it shares the sky. Cost per frame only; cadence untouched.
- [ ] 8.4 Extruded Bubble: its GPU load is no longer a concern (operator, 7 Dec: "EB and Bubble no longer use that many
  resources"); the 30 Nov canary (shells 3.44 ms, near_defocus 1.13, shafts 0.69; ~86-88 % at 4K) is history. Left:
  the fused near-lens fade defect below and the near-defocus residual above.
  - [ ] Defect (operator, 30 Nov, Vulkan, E1's D1 run): a bubble near the lens should blur and fade out, but when it has
    fused with another only part of the fusion vanishes, leaving half a fused formation cut off. The near-lens fade
    looks per bubble while the fused surface is shared: the fade must follow the fused shape (one factor for the merged
    surface, e.g. blended by the same weights as the fusion). Check OpenGL too; fix with 8.4's agent, with stills.
    Cause (read 8 Dec): the cluster's vertex stage (`CLUSTER` in `gl_programs/extruded_bubble_program.py`) multiplies
    each member's alpha by its own `ebLens` factor, and the fragment blends the members' alphas by the union's
    smooth-min weights: per pixel, so a member fading at the lens takes its side of the shared surface (and the neck
    toward it) with it while its partner stays whole, the half formation cut off. Blending by the fusion's weights (the
    suggestion above) is what it does already. The blur had the same fault (the canonical take's input 4659, cluster
    0: the larger member's projected share crosses `wide` and blurs, its partner stays sharp, operator 8 Dec "shouldn't
    both bubbles there be blurry?"), and so did the logic: a Pop collision pops only the smaller member and leaving
    (water surface, end plane, world edge) is per bubble, so a formation could lose one side while the rest stayed.
    Fix [~], a formation is one body (operator, 8 Dec: formations never unfuse, so pops and lifetime are shared):
    render: one lens factor (members' least) and one lens circle (members' largest, the one its near-layer routing
    already used) for the whole formation; logic (`extruded_bubble_simulation.py`): a member that starts to pop or to
    leave takes every member with it at the same step. Fade-in differences (a member fuses at alpha >= 0.6) stay
    blended by the weights: a fade-in, never a cut. Packs rebaked (`tools/eb_native_shaders.py`). Built 8 Dec: the
    render half's stills (`visualizers/extruded_bubble/near_lens_fusion/20261208_formation_stills`, the canonical
    take's input 4659 drawn from one delivery stream with HEAD's packs and the new ones): before, the smaller member
    sharp beside its blurred, faded partner; after, the formation blurred and faded as one, every changed pixel inside
    it (the ordinary bubble beside it unchanged). The stored P compare with the fade alone changed that one frame of
    4660. Tests: `test_a_formation_pops_and_retires_as_one` (pop and leave, one opacity step for step; an unfused
    control), the prune test exercising removal directly; EB's 63 simulation and shader files green. Audited 8 Dec
    (Sonnet): sound but for a leaving formation whose members' alphas differ (one fused while fading in): the dimmer
    reached zero and was pruned first. Fixed: a leaving formation's members fade in proportion, all gone at the same
    step (the test covers alpha .7 for pop and leave). EB's L and P re-baselined 8 Dec with this reason (13 runs,
    every one stored; evidence `visualizers/extruded_bubble/near_lens_fusion/20261208_store_capture_formation`).
- [ ] 8.7 Tools the boxes need: reuse the completed resource/player mappings and selected native readiness; remaining
  mode-specific admission is still required before claiming all-nine-mode accepted stream cost
  (`tools/visualizer_replay/native_stream_cost.py`: offscreen per-pass cost on both APIs). The usage log records the GPU
  clock; a per-pass split inside one Vulkan target's run; the card backdrop's GPU time reaches the timer readout.
  - [ ] The exact-optimisation proof on Vulkan : `owner_render_parity --native --api vulkan`
    refuses; native before/after pixel hashes on Vulkan offscreen, the OpenGL path's code and storage reused.
- [ ] 8.8 Once a mode's boxes pass: its full reactivity check (the store compare against stored hashes), once (guide
      1.1).
- [ ] 8.9 Lossy levers last, each with stills for the operator. **First Vulkan-specific candidate: Variable Rate Shading
  (VRS)**, after exact attachment/pass waste is removed and before temporal upscaling or blanket scene render-scaling.
  Follow `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6 exactly: start with one measured smooth
  expensive pass at 1x1 vs 2x2, query the legal rate for that target's MSAA count, and never blanket coarse-shade
  lines/dots/particles/silhouettes/UI. Image-based VRS is phase two only if the simple per-draw A/B wins. The renderer
  experiment may prove a mode before 8.10's UI work finishes, but **no VRS persistence/Settings row is added until
  8.10a/b's quality-feature architecture exists**; accepted modes then enter through 8.10d. The same research section
  owns the exact attachment load/store/resolve audit (folded into 8.0/8.3/8.4) and keeps subgroup operations
  consumer-specific until a compute/mesh kernel profiles as a real reduction/scan/compaction bottleneck. After VRS: the
  heavy scenes below full 4K when expanded (N4.f2's reduced-resolution layers), fewer samples, then separately admitted
  temporal upscaling where a mode's content passes its fidelity/latency bar.

#### Resume here

- Resume at section 1's run order (operator, 11 Dec): step 13 first (13.2t's fixes with 13.2s; 13.5 and 13.6 landed),
  then step 9's controls, then step 8's 8.W and 8.V with step 6 beside them. Step 8
  takes the slots it can use: 8.V (with 8.C) is the lead's once the wide gate and 13.2t's tile fix land. The lead owns
  checkpoints and dispatch (roster and audit choice: the Orchestrator Handbook, section 1; usage brakes: its section 5).
- In flight (12 Dec, midday; `tools/agent_handover.py` lists the worktrees). Each branch gets an independent audit,
  then a `--no-ff` merge by the lead's clerk (mechanical only):
  - step 9's Waveform stream (its worktree is listed by `tools/agent_handover.py`): built to its box's design with the
    head-rate fix (the laid head wave advances at speed / quiet end, so crests keep the quiet end's spacing; equal ends
    byte-identical; ends 0.8-3.0, 3.0 being the history ring's ceiling). The lead's look passes: 1.6 -> 3.0 reads as the
    same ribbon as equal ends 1.6, travelling faster (`visualizers/waveform_ribbon/stream/20261212_ab_head_rate`). The
    earlier main reference ran at the Dashboard profile's own 2.27, so it was never like for like. Its audit: merge
    after fixes (the wavelength cap where the head rate's limit binds, four tests that could not fail, the floor back to
    the old 0.8, the admission's fallback, the limit over every laid card); being fixed on its branch, then the clerk's
    merge.

  After each merge, retire the builder's tree with `agent_handover.py --retire`.
- Wind-down (operator, 12 Dec): at 27 % weekly, start nothing new; let busy work finish and merge, then pause with a
  summary, the state, an efficiency evaluation and suggestions.
- The lead, next, in order:
  1. Step 9's Waveform stream: its audit's findings, then the merge; then Sensitivity and Auto-Zoom (the same
     Waveform files, after the merge); 8.W beside them. 8.V's present request
     is Qt's own (off limits).
  2. Open, not blocking, when Display 1 is back: 13.2t's calm re-measure (its before runs were on Display 1: Waveform
     x3, Sphere x2, `--gui-stall-stacks`, `20261212_*_s132t_attr_*`, via `tools/studio_harness.py`), and 8.C's 4K
     covered-against-card retake.
- Checkpoint 8 Dec, late evening (weekly 98 %, handoff at 99 % by the operator, resets 11 Dec 21:00): 8.W (a) landed and
  audited; 8.W (b)'s priming fix and the PyOpenGL split `[~]` (all three audited 8 Dec: the split, step 6's prefetch
  with M1/M2 fixed, the priming; the photo transitions' last PyOpenGL path removed); 8.4's formation fix `[~]`
  (EB's L and P re-baselined, audited). Next, in order:
  1. The D1 nine-mode import trace (startup without `OpenGL.GL`; the tracer's kept copy is
     `visualizers/devcurve/import_trace/20261208_all_modes_d1/tools`).
  2. The Neon Lake/EB render-thread stall box in 8.W (b); then 8.3's per-pass split, 8.W (c) on the operator's
     yes for `--load game60`, 8.V. D1 is connected: the D1 session list's checks can run.
- Use the native Vulkan audit's latest
  operator-session I5 and displays-on H findings, not superseded E rankings: nvidia-smi shows no material cross-API
  window overhead; PDH under-reports OpenGL. Bubble is landed. After 8.W and 8.V: EB's fused near-lens fade
  (8.4), switch GUI/resource gaps (step 6), then Neon Lake's reflected-sky work (8.3 round 2). Retakes
  requiring real displays retain the existing operator hold.
- [ ] Python-renderer deletion residuals: Mist/Floor `preview_hidden` native support; Bubble P frame 0 against a valid
  replacement store. The Python renderer deletion is landed; neither its implementation nor recording recovery remains
  live work.
- Working rules (operator, 21 Nov; handbook 7a and section 3-4, proof guide section 3): critical path only; related
  work to the agent that holds it, unrelated to a fresh one; regression guards only after acceptance; unattended runs at
  once; briefs name the owning checklists, merges check the report bullet by bullet against the cited evidence; ABI
  numbers reserved at dispatch; main built once per batch of C++ merges. Turned cards (operator, 28 Nov): rotation is a
  minor side feature; turned cards get a visual look for gross defects (placement, rotation, missing content, broken
  geometry), not parity scrutiny.
- [ ] Waveform follow-ups:
  - [ ] One GL_INVALID_ENUM on the route's first 4x frame on OpenGL (none single-sampled; a debug context caught
    no message); not the Group Wave squares (numeric overflow, fixed). Attribute with the next OpenGL route work.
  - [ ] The quiet-GPU `stream_ring` recheck (`mesh_buffer_check.py --rounds stream_ring`, GPU state and clocks
    before and after, margins against 0.05 ms, the median margins and the D5.3 tail watch reviewed) with Waveform now
    drawing natively. Awaiting Validation before a Waveform consumer: the available-GPU proof validates the harness, not
    quiet-GPU performance admission.

- Reference for the N5.4 box: step 4 (29 Nov, Display 1, no load, `anything_mixed2`): Waveform draws 52.6 a second on
  Vulkan (swap gap 19.8 ms median, 6.3 % late) against 83.6 on OpenGL (11.46 ms), both from 90 revisions a second.
  Sphere on the same Vulkan loop draws 89.8 (4803 draws of 4805 publishes, 11.13 ms), so the wait is Waveform's route,
  not Vulkan's frame driver. Evidence `visualizers/{waveform_ribbon,sphere}/step4_d1/20261129_t_*`. On 7 Dec
  Waveform draws 86.6 a second at idle (step 8's attribution).

- Background track: N5.2f's box keeps the D1 hitch rows (section 1 Order step 4) and the non-indirect fallback form.
- [ ] Transition warm-up side defects (N5.2h fix 7):
  - [ ] OpenGL is loaded at saver start (2547 OpenGL constant objects at reveal) by an owner that is not a transition.
    Find the importer; drop it if the product does not need PyOpenGL there.
  - [ ] Capillary Bloom builds 2 shader texts at run start (`native_fields` / `propagation_recipe`; kept out of the
    strict warm-unit test); run starts are ~11 ms for Membrane and Page Curl, ~9 ms for Crumble.
  - [ ] 16 startup GL program-cache entries match no core program (likely Qt Quick's own): attribute them.
  - [ ] Burn's shipped media strip predates the current Burn transition: regenerate it with
    `tools/native_transition_capture.py`.
- [ ] Performance (every port has landed; now section 1's step 8). Inside a run, the saver's CPU on native Vulkan
  transitions is 28-36 % of a core (Beam 32.9 %, the four 3D scenes 28-36 %, Jigsaw highest; Jigsaw's GUI tick also
  about 1.25 ms against 0.5, its piece table packed every frame), while GPU render time halves against Python OpenGL.
  The first step is the same inside-run figure for Python OpenGL, so the ratio is like for like (the earlier whole-row
  figures included idle time between runs). Not one transition's own: it is the Vulkan path. Root cause (the present
  path, the frame driver, the trace and sampler on that path) at its owner, through the scripts (step 8); evidence
  `tools/baselines/preflip/beam_*` and `crossfade_native_vulkan*`.
- The Oscilloscope: its two side defects and its backlog line (N5.1 Oscilloscope box).
- [ ] Intermittent render-parity race (8 Dec, the chunked suite; parked after one bounded look):
  `test_visualizer_owner_render_parity.py::test_the_worker_path_draws_the_in_process_pixels_at_non_default_settings`
  fails about half its runs alone, on a different mode each time (oscilloscope, bubble, extruded_spectrum, sphere,
  waveform_ribbon): one whole frame differs between the worker and in-process paths at a varying index (1, 3, 73),
  regions and frame counts equal. It draws on the hidden OpenGL production scene, so ABI 59's prime (Vulkan only) is
  not the cause; it may predate it. Find which path draws a frame from another input at the harness's frame edge
  (`tools/visualizer_replay/owner_render_parity.py`) and fix at that owner; never loosen the assertion. 8 Dec: it
  predates step 6 (both 7 Dec suites fail it: bubble, oscilloscope, Extruded Spectrum, sphere); 2 of 10 alone.
  8 Dec evening suite (3f40e9853): oscilloscope again, frame index 1; passed alone after.
- [ ] Intermittent red (8 Dec evening suite at 3f40e9853, `logs/pytest_chunked/20261208_183227_dc8b8a42` batch 02;
  passed alone right after, then 0 of 20 under a parallel store capture):
  `test_studio_shape_instrument.py::test_a_strength_diamond_exactly_under_a_node_and_the_node_both_take_a_press`
  [shockwave_grid terrain shaper] (the press hit nothing, `(0.0, '')`, where a node was expected: geometry not
  yet laid out at the press?). Watch: if it recurs, find the ordering at its owner, never loosen the assertion.
  Its sibling in that suite (batch 12, the EB record route's arena keys on a mode change, 1 of 20 under load) was
  the test's own read between the worker's write and its publication, fixed in the test's wait (0 of 20 after).
- Waveform's Vulkan frame at input 1406 (8 Dec): 1 level at 2 pixels of that single frame in about 1 play in 4,
  never carried on; synchronisation validation with shader accesses found no hazard (its negative control found 12).
  Accepted speckle (operator, 8 Dec): `reactivity_store.ACCEPTED_SPECKLE`, rule in Fast_Reactivity_Baselines.md
  section 9; L and P re-baselined under it. Evidence `visualizers/waveform_ribbon/store/20261208_1406_repro`.
- [~] Resource packs Qt refused (side defect, 8 Dec; 16 suite reds: Guided Setup, onboarding paint, qrc assets):
  `onboarding_assets.rcc` (13:49, the Linux/WSL work's hour) carried rcc's header flag 0x04, zstd, which the Windows
  wheels' Qt cannot read; its provenance called it current because the toolchain identity names package versions,
  not the codecs rcc was built with. Fixed [~]: `regen_qrc.py` passes `-compress-algo zlib` (every runtime reads
  it) under provenance schema 3 (a schema-2 pack may be zstd and rebuilds once); `--qrc` alone targets that
  product manifest's own pack (it defaulted to `assets.rcc`, and wrote the onboarding assets over the core pack once
  today), any other manifest needs `--output`. Worktrees (operator, 8 Dec: "worktrees often forget the rcc"): the
  packs stay generated and ignored (30 MB recompressed per asset change would bloat history and be a second, stale
  truth); `tests/conftest.py` builds a missing pack at session start (proved: both removed, one session rebuilt them,
  schema 3, zlib, registering). Tests: the real-rcc fixture's header and registration, the own-pack default.
  Audited 8 Dec (Sonnet): conftest also rebuilds a present pack whose provenance schema is older (proved), and a
  failed build warns instead of aborting every session.
- Evidence folders hold no runnable `.py`: `test_no_srpss_environment_reads` scans the whole tree, so a measurement
  script kept as evidence is stored `.py.txt` (8 Dec: the import trace's `sitecustomize.py`).

### Item 1. Operator-reported defects first

- [~] Defect (operator, 8 Dec, a dual-display run): "The floor of waveform has degraded in fidelity tremendously when
  fullscreen." The run was on OpenGL (the default profile stores `opengl`; Dashboard stores `vulkan`). Past 1080 rows
  the floor's reflection term runs in its pre-pass, which bound the reflection mipped as `uReflection` and unmipped as
  its unread `uSpecular` (since the native program, 9c697a483, 21 Nov; OpenGL drew the native route from the 29 Nov
  flip). OpenGL keeps one sampler state per texture, so the pre-pass read the reflection without mips: sharp stacked
  copies of the ribbons. Fixed: the placeholder takes the reflection's state, and a pass declaration refuses one texture
  under two states (`rendering/native/mode.py`; Native_Port_Playbook N4.a). Hidden 4K replay
  (`native_stream_player.py --apis opengl vulkan`, `.artifacts/evidence/visualizers/waveform_ribbon/gl_floor/`): OpenGL
  against Vulkan failed 6 of 6 frames before, passes 6 of 6 after; Vulkan's frames are byte-identical before and after.
  Left: an OpenGL Fullscreen still on D1 (`visualizer_live_check.py --setting 'display.render_backend_mode="opengl"'`;
  D1 was absent when the fix landed). (The report's "switched to the wrong display" is fixed: a Fullscreen excursion
  comes back on its display after a re-admission.)
- [ ] Foundry UX (operator, 14 Nov): `Docs/Future_Work/Foundry_UX_Audit_2026-11-14.md`; open from it its remaining high
  and medium findings, then the Build Foundry's port from Tkinter to PySide6.
- [ ] Lean guard output (unit tests only so far). Lead: confirm on the first real run of each: `native_stream_player.py`
  leaves only `work/index_<api>.json`, the report and `failing_frames/` in the evidence (no `frames_*.bin`),
  `owner_render_parity.py --native-only` completes with `_LastFrame`, and `extruded_bubble_music_response.py`
  publishes through `evidence_media`. The judged `--native` run still spills the whole
  take to owner scratch until it exits (transient).
- [ ] Bubble's fast-proof baseline and record check (found by the C guard, 22 Nov):
  - [ ] The accepted `native_render_parity.json` used by `--against` predates the card quad (ABI 31/32), so no frame
    keeps its verdict and every guard judges all frames; take a fresh accepted Bubble baseline on main, with input 22's
    tracked exception, and point the guide's Bubble guard command at it.
- [ ] Defect (operator): in the Dashboard profile, clicking a link kills the cursor halo completely. Root-cause and fix
  at the halo's owner, with a test.
- [ ] Studio stall, clip selection and sidecar log (contract: `Docs/Reference/Visualizer_Studio.md`), proved in a
  hidden Studio test (the control-hints pattern, a never-shown window):
  - [ ] Edit Reaction Mode while Waveform plays (the Studio keeps responding; the sidecar log shows the replay).
  - [ ] Pick Human once (the clip selection lands once, with its sidecar log line).

### Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode switch never re-expands)

Context

- Contract and phase ladder: `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` (§0.6
  capable modes, cycling and inset; §G overlays; M3c Fullscreen Edit).
- Next: M2b, then M3 and M3b/M3c follow-ups.

Checklist

- [ ] M2b, Spectrum's width-scaled bar count (operator, 8 Nov: "20% more if fullscreen and horizontal"): the display
  rule is built (`widgets/spotify_visualizer/spectrum_display_bar_count.py`, round(1.2 x) bars, cap 64, resampled by the
  renderer); the width-ratio DSP recompute of plan 01 M2b stays open and needs the hidden activation transaction (an
  engine bar-count change bumps its generation). Spectrum's own edge fade is part of it.
- [ ] Bright-area text switch (operator's long-term item, plan 01 §G): overlay text white with a soft shadow should
  sampling the already-rendered frame, or a tiny luminance probe only while an overlay shows). Not built.
- [ ] M4 (plan 01 `02_E0_Covered_Display_Admission.md`): the GPU/render-thread measurement with photo changes on the
  other display.
- [ ] M4: the two-monitor look, as a D1 run (1B.14 harness, Expanded Visualizer on D1 with a hidden D0-side owner); what
  truly needs both displays visible is listed in that report, not assumed.

### Item 5. Card/theme legibility beyond item 1.7 (details at section 4)

- [ ] Rerun `tools/theme_legibility.py` against final composed surfaces.
- [ ] Fix light-theme widget shadows, then inspect actual faint text over the resulting cards (analytic panel contrast
  alone does not account for the shadow's effect); 4x crops, lead review. Extend the actual faint-run pixel checks to
  the light widget themes beyond the sampled Gmail/Media cards, and keep authoring-mirror failures separate from
  runtime material guards (contract: `Docs/Architecture/Card_Surface_Materials.md`).

### Item 6. Hygiene

#### Full chunked run of 7 Dec (the first since 29 Nov): reds left

- Log: `logs/pytest_chunked/20261207_064206_e4f7a86f/`. Every other red is fixed: stale tests, R-278, and the census
  type guard.
- [ ] `test_visualizer_owner_render_parity` (bubble, extruded_spectrum, sphere, shockwave_grid, waveform_ribbon): the
  first pixel differs at frame 1, 7 or 73 in a loaded run, while the logical digests are equal; each passes alone.
  Recurred in the second 7 Dec run (`logs/pytest_chunked/20261207_151121_7d7c848b/` batch 9: oscilloscope, sphere and
  extruded_spectrum, first difference at frame 1 or 3, digests equal), so it is due: attribute it on the native pixel
  path. That run's other reds were a source edit landing mid-run (b73d44b64's `borderless_corner_radius`) and two guard
  reds (fixed in 4e428eaba).

#### Settings persistence: remaining defects and validation

- Current authority, owner split, migration/recovery and regression bar:
  `Docs/Architecture/Settings_Bucket_Persistence_Contract.md`. Storage and camera-save implementation are not a new
  build queue. Preserve `SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence`, authored values and the
  scoped Studio/view notice path. Same-value writes remain no-ops.
- [ ] Measure the Visualizers tab's change-set lock scope before changing it; determine whether expensive work inside
  the save causes a GUI stall. Preserve one transaction and exact notifications.
- [ ] Attribute the reported 92–191 ms Neon Lake Studio orbit-move gaps (not release) using existing diagnostics;
  change an owner only after a current reproduction. Do not retune music response.
- [ ] Classify recorded precise-timer, off-GUI `QOffscreenSurface`, close-time `QRhiGles2` and `--noupdates` FEEDS
  discovery warnings against current owners/logs; retain genuine defects with their smallest reproduction.
- [ ] Inventory Studio edit/commit frequency and whether a commit unnecessarily rewrites the Custom cache; use a
  representative test-owned profile and existing write counters, not mutable operator presets.
- [ ] Trace callers that round-trip `get("display")` against stored `display.*` leaves. Reproduce a changed
  route/backend before treating the historical default-return observation as a product defect.
- [ ] Finish the bounded source audit of direct settings-file readers, `visualizer_presets.py` and
  `set_spotify_visualizer_settings` callers against the current owner-file/notification contract. Prior technical-key
  routing proof did not inspect every such reader; do not infer whole-caller acceptance.
- [ ] The remaining Keep View / Extruded Spectrum and real-dialog listener/interaction checks, with test-owned settings;
  earlier read-count proof does not establish perceived Studio response.
- [ ] Verify Studio Undo through the real dialog control path where current coverage only calls the save directly.

#### Other hygiene

- [ ] Retire the stale agent worktree `agent-a934755428b7824f5` (8 Dec, step 7 rung 3; its branch is in main, no
  journal) with `tools/agent_handover.py --retire`. Its `.artifacts\webp` is a junction to
  `D:\Temp\Scratch\SRPSS\worktrees\agent-a934755428b7824f5\webp`: never remove it by hand.
- [ ] `tools/media_key_matrix_harness.py` waits for an old `[DISPLAY_WIDGET]` window-flag message whose producer has
  been removed. Replace the oracle with the current window-policy evidence and exercise a failing control.
- [ ] Make Linux smoke GL diagnostics readable: `tools/linux_smoke_dist.py` prints only the last 800 characters of
  `glxinfo -B`, cutting off the renderer and sometimes the middle of a line. Both Xvfb builds on 23 Nov passed; their
  logs show implausible virtual VRAM figures (4294848057 MB and 914948 MB). Report the renderer and GL version directly,
  with the full probe retained on failure. Keep the render and settings admission checks.
- [ ] Make live-check monitor rejection actionable. In the 23 Nov Spectrum smoke
  `20261123_native_draw_swap_smoke_custom`, `[VIS_ROUTING]` prints `requested_screen=0` with participating screen 0 but
  rejects the physical binding as unavailable; the report then stops at missing worker publications. Include the
  resolved binding and its rejection reason in the receipt so a routing failure can be distinguished from an admitted
  Visualizer that stopped drawing.
- [ ] Re-baseline after Qt 6.12.1 (admitted: doc sweep decision 9, 12 Nov): `tools/overhead_baseline.py`'s stored
  baselines and the figures in `Docs/Reference/Benchmarks.md` predate the bump (its `surfaces` and `node_path` cases
  went with the Python draw at N5.2h). Run it once on main (lead or Medium
  slot; no load), record new baselines with system usage before the next shared-path comparison. N2.3's Spectrum
  per-frame reads and N1.6's GL-call cuts were measured without a 6.12 baseline: compare Spectrum against the new one.
- [ ] **Replace legacy preset-dependent tests with synthetic fixtures (operator, 23 Nov; cross-suite cleanup,
  independent of the artistic work):** audit existing `tests/`, harnesses and CI for any test that reads
  `presets/visualizer_modes/`, invokes `--preset N`, imports an operator preset for schema/roundtrip/preservation or
  asserts a real preset's name, count, file, key/value, rendered pixel, screenshot or response. Convert to synthetic
  test-owned settings, isolated temporary preset-shaped files and controlled recorded/synthetic audio. **Do not delete
  tests merely to pass**: preserve their real schema/serialization/migration/response contracts with independent
  negative controls. The current `test_3d_curated_preset_ownership.py` and
  `test_foundry_nav_and_eb_postport_20261119.py` deserve inspection, not presumed guilt without reading. Protect the
  operator's mutable files; no auto-repair, no pinning or replacement of curated presets. New Studio integrations must
  not introduce any such test.
- [ ] State that leaks between tests in one process: one root-cause box (lead, 7 and 28 Nov; each test passes alone).
  (1) With pytest's `tmp_path_retention_policy = failed`,
  `test_3d_curated_preset_ownership.py::...promotes_missing_owned_temporal_and_profile_keys...[shockwave_grid]` (0.7 vs
  0.23) and two or three `test_settings_dialog.py` tab-restore tests fail, so something process-scoped keeps a path into
  an earlier test's `tmp_path` (a cached preset tree or storage root; the setting was reverted). (2)
  `test_qtquick_child_lock_scene.py::test_child_lock_is_reset_adjacent_default_locked_and_does_not_retire_geometry`
  fails after the 80 files that name `themes_tab`/`widgets_tab_defaults`/`widget_descriptors` (`customLayoutClose-clock`
  visible but not enabled). (3)
  `test_qtquick_system_audio_osd.py::test_osd_colour_inheritance_respects_active_widget_theme_and_authored_overrides`
  fails after `test_visualizers_fullscreen_mode_pill.py` (Widget Theme state leaks). (4)
  `test_a_latched_button_reads_clearly_inset` and
  `test_real_link_button_uses_state_ink_for_checked_text_and_lock_icon_offscreen` (4.48 against 4.5) fail in a
  related-files run; predecessor unknown, so reopen with the chunked suite's log naming the test that ran before them;
  the 4.5 floor is not touched. Find the earlier tests that leave process state, give each test its own root and fix it
  at that owner. (5)
  `tests/test_waveform_pulse_rim.py::test_pulse_rim_off_is_pixel_identical_to_the_light_pass_without_it` and
  `tests/test_qtquick_ordinary_widget_host.py::test_refresh_transition_clock_coalesces_arbitrary_simultaneous_consumers`
  fail only inside one long same-process run (2,413 tests over 14 minutes);
  `tests/test_qtquick_startup_reveal.py::test_startup_reveal_primes_zero_then_completes_at_one_once` failed the same way
  in a 4,407-test run, and a 4,529-test one-process run showed twelve more of this kind; they pass alone. (6)
  `tests/test_qtquick_context_menu.py` fails after `tests/test_qtquick_custom_layout_owner.py` in one process, and the
  same pairing turns three `tests/test_visualizer_direct_gestures.py` tests red (Alt-wheel / Alt-drag gestures never
  begin). (7) The combined 33-file scene/display run fails four tests that pass alone (Achievement Pulse config, Gmail
  actions, Media projection, baseline theme material): active Widget Theme state. Every other copy of this defect in the
  plan is this box.
- [ ] The AC-13 remainder (`Docs/Reference/Architecture_Checklist.md`).
- [ ] AC-14, AC-15 and AC-16 (same checklist).
- [ ] The Reddit helper's third-party notices (side defect, 9 Dec): its PyInstaller build writes no Nuitka report,
  so it ships Python, requests, urllib3, certifi (MPL-2.0), idna and charset-normalizer with no notices. Give
  `tools/third_party_notices.py` the helper's own owner source (PyInstaller's analysis TOC), with a refusal test for
  an unowned file; its build proof joins the next build worth making (section 5's frozen release gate).

### Item 7. Load session of 11 Nov (run; figures in `Docs/Reference/Benchmarks.md`, "Load session, 11 Nov")

**Context**

- Receipts: `.artifacts/evidence/performance/load_session/20261111_load_session/driver_receipts.json`.

**Open work**

- [ ] Waveform Preset 4 is still over the 8 ms render budget under game60 on the worker (10.4 ms median,
  `reflection` 1.7 and `ribbons` 1.9 ms the largest stages): a P3 input (item 8b, N5.4), not a P2 fault.
- [ ] Side defect, `tools/visualizer_live_check.py`: on the worker run with a Settings round trip the age chain's
  medians are nonsense (`publish_to_swap_ms` and `consumed_age_at_sync_ms` medians about -48,500 ms, p90 sane):
  records from before and after the round trip (a new worker generation, a different clock origin) are mixed.
  Report ages per generation, or only for the steady window before the first round trip as the help text says.
- [ ] Review the uncovered cases in the Watchlist ("Load runs the 11 Nov session did not cover") when admitted.

### Item 8. §8 Accepted-mode follow-ups

- [ ] Complete the Bubble performance-parity check in section 8.

### Item 8b. The native core: one C++ core for everything we draw; Vulkan the default, OpenGL selectable

**Context**

- Decisions with their reasons: `Docs/Future_Work/Native_Core_P3_Decisions.md` (D1 to D11 decided) and
  `Docs/Future_Work/Graphics_Backend_Decision_2026-11-05.md` (its 12 Nov addendum says what is superseded).
- Records: P1 `Native_Core_P1_Spike.md`; P2 `Native_Core_P2_Engine_Design.md`,
  `Native_Core_P2_Closeout_and_P3_Entry_2026-11-09.md` (the P2 audit records were deleted 11 Dec 2026; in git history);
  attribution baseline `tools/baselines/overhead/2026-11-11_4658981b.json`.
- Research outside the repository: `D:\Temp\Scratch\SRPSS\research\20261112\native_core_capability_matrix.md` (which
  mode uses what) and `native_core_qrhi_gaps_and_conventions.md` (every OpenGL dependency with its routes; the
  conventions).
- Order: section 1's Order is the only global order. N0 to N3 are done but for their leftovers; the boxes below sit in
  their tracks (modes, background, primitives), and a track's own listing is not a schedule.
- Status: the Vulkan-native core and the flip to Vulkan as the default are done (operator, 29 Nov); the boxes below
  are residuals, open ports and primitives.

#### Standing rules of this item (not boxes)

- A port is done when it has (a) single-sampled pixel parity on OpenGL against the Python renderer it replaces
  (`tools/visualizer_replay/owner_render_parity.py`) at the widened run set (variants `a` and `b` and every Choice
  offer: `tools/conventions_identity.py` `mode_runs(mode, offers=True)`; never presets), (b) the same scene on Vulkan
  in the hidden host against the
  native OpenGL result, within a tolerance the port states, (c) the frame trace and render-thread figures beside
  the Python path's with zero calls holding a Python thread state, (d) Settings, Studio and engine-worker parity
  and the mode's own tests green, (e) GPU time per pass and nothing per frame at rest, (f) one bounded Vulkan
  rehearsal on Display 1 by the lead (D10), (g) no rebuild for Settings or Studio work (lead, 14 Nov, from the
  operator's question): the mode's fragment shaders load at runtime from the product's own `.qsb` (baked by
  `tools/regen_qrc.py --shaders`), every Settings-derived value is resolved in Python from the spec and packed by
  the core by reflected name (a settings block re-packed only on a Settings or card change), and C++ holds only
  per-frame and simulation arithmetic; a test adds a settings-only uniform and draws it with no module rebuild.
  Then the Python renderer and its shaders are deleted in the same change (a transition's at the background
  family's switch, N5.2h). Never two permanent renderers.
- Every primitive and service is proved on its own off-screen harness scene (GPU time median and p90, lazy
  creation, no work when dormant, clean retirement); none becomes a second renderer, clock or camera. Read the 3D
  foundation lessons (`Docs/Reference/Transitions.md`) before a 3D slice and append after it.
- A native route required for the original **existing-mode port** is a measured D5.3 service with its
  mandated OpenGL counterpart. Once the original mode is ported and accepted, a NEW optional fidelity
  feature may explicitly require Vulkan features, such as mesh shading, without duplicating that
  extra artwork on OpenGL (operator's D5.3 supersession of 23 Nov). Its absence must be accurately shown
  as feature-unavailable in the Studio while the mode's original OpenGL path stays unaffected.
  No experimental extras change the accepted original appearance or hold up the flip.
- No new 3D primitive is built in the Python OpenGL renderer unless an open defect needs it; new modes are built
  on the native core only (was N1.5), through its generic mode content (N2.9): a new mode is a Python simulation in
  the engine worker (off the render thread, publishing its frame record), its shaders loaded at runtime and its
  spec, with no C++ and no build round while it is iterated to its mock and reactivity goals. Hand-written C++
  for a mode is an optimisation admitted only after those goals are met and a measurement shows the hot path; a
  new GPU technique is a primitive, built and proved once in C++ and then used by every mode as data (lead,
  14 Nov, from the operator's question).
- High-potential primitives are built without an existing consumer; low-potential ones only with an admitted
  consumer (operator, 12 Nov). **Operator refinement, 23 Nov: their preferred artistic result is an
  optional, genuinely music-reactive feature in an existing accepted Visualizer, demonstrated by a NEW
  mutable authored preset, rather than a standalone showcase WebP.** This does not replace the primitive's
  standalone harness, median/p90 GPU timings, validation, dormancy or retirement proofs. All SIX integrations
  in the N6 demonstration box below are **approved implementation work** once their dependencies and modes
  are ready. They must not block native mode-port parity, N5.8 Studio migration, NF (the Vulkan flip), or
  existing accepted modes. Add the feature as an adjustable, real production Studio surface, with visual
  AND musical-response controls; no hard-coded showcase-only effect or on/off-only implementation.
  **ABSOLUTE PRESET TEST BAN:** NEVER use ANY shipped/operator-authored preset as a test input, fixture,
  schema oracle, screenshot golden, hash, saved-value expectation, parity baseline or regression pin.
  That includes all demonstration presets and their slot/file identities. Do not read them in automated
  tests, restore them to an older version, or make a test pass depend on their current contents. Tests
  construct synthetic TEST-OWNED configurations/audio/seeds/files and check the actual feature contracts.
  Presets are mutable demonstration ART, and a human may reauthor them freely without breaking tests.
  The catalogue's "what this makes possible" notes remain in `Docs/Reference/Primitives.md`, with
  underlying resource facts in `Docs/Reference/Scene3D_Resources.md`.
- The protected clip and background commits (ce07b991, 07486d83, 985b9d53) are not retuned while the Python path
  lives; the native background must measure no worse than them before it replaces them.
- The native module is compiled only by the GitHub workflow (operator, 12 Nov; handbook section 8; N0.9): an agent
  commits, the lead pushes its branch and runs the build, the agent never starts one. Frozen builds stay the
  lead's, on GitHub.
- The shared 3D architecture is inside this item, in order (operator, 12 Nov: "definitely put in the 3D work
  needed into the native work plan, in detail and order"): the port rewrites every renderer, so it is decided
  and built here, never afterwards and never twice. The old primitive ids: S3D-1 is N4.b, S3D-2 N4.c, S3D-3 N6.2
  (photo shells N6.4), S3D-4 N6.1, S3D-5 N4.d, S3D-6 N4.h, S3D-7 N4.f1 and N4.f2 with its smoke N6.3 and lightning N6.6.
  The old stage names: P3.1 and P3.2 are N2; P3.3 is N5.2; P3.4 is N5; P3.5 is NF; P4 is N4.f2 (N4.f1 is the fog
  volume port). What exists in
  the Python substrate and is therefore a port is listed in `Docs/Reference/Scene3D_Resources.md` ("Shared
  Scene3D capability inventory").

#### P2 remainders (the worker is the default; none of these holds N0 to N2 open)

- [ ] Make the framed-view negative control independent of presentation timing
  (`test_visualizer_owner_engine_worker.py::test_the_framed_view_the_worker_tick_reads_follows_the_owners_controller`).
- [ ] A target that never reveals: decide the bound (the existing loop can retry every six seconds), including
  stopping a failed owner's runtime on a refused reload.
  - [ ] Implement the bound at the owner.
  - [ ] Guard test with a negative control on today's loop.
- [ ] Bubble owner: define Random Group Drift's guarantee before retuning or asserting alignment
  (`test_bubble_reactivity.py::test_group_drift_aligns_non_swirl_bubble_motion[random-x]` depends on the draw).
- [ ] Neon Lake's driver memory at its first draw (`private_other`, about +280 MB committed, mostly not resident)
  is not attributed: read GPU allocations around the first draw.
- [ ] P2-C1 remainder (closeout section 2): a failed high-water admission preserves the last good frame without
  silently changing the worker path; the load part only after the operator's yes.
- [ ] P2-C2 remainder: leases and holds release exactly once across Settings, mode switches, worker death, a
  failed reload and a Visualizer-off run; one worker and mapping at most, no worker cost while disabled.
- [ ] M5 remainder: measure the Studios and the post-failure fallback separately (the in-process and worker laps
  show a first-visit GPU high-water step, not growth).
- [ ] L3 remainder: `collect_ms` with the displays on and under load (the one live reading, 13.5-21 ms over four
  processes, was taken with the displays asleep and the Visualizer parked).
- [ ] L4 residual: a blocked cadence thread fails its session closed at the worker's heartbeat, but the thread
  itself stays in the worker until it returns.
- [ ] **"Visualizer swaps are pretty bad into 3D modes (they fade back in long before they are ready to show frames)"**
  (operator, 22 Nov). Obey the fade: the incoming mode's fade-in starts on its first drawn frame (a completion edge from
  the renderer, Python and native alike), never on the swap; until then the outgoing mode holds (fade, never vanish).
  Proof on Display 1, no load: one frame-by-frame capture of a swap into the worst 3D mode (Neon Lake), no
  faded-in empty or partial frame; control: the old start-on-swap. Later helper:
  N5.2g's field-job machinery (off-frame preparation with a ready edge) to warm the incoming mode before the swap.

#### N0. Decisions, contracts and proofs (design and harness only; can start now)

- [ ] N0.4's remainder (D5.5 points 2 and 5): the worker's tick calls `widgets/spotify_visualizer/framed_view_camera.py`
  (today only its test calls it) and publishes the finished camera in the mode's native schema; the renderer stops
  building one.
  - [ ] D5.5's test "one owner": no perspective or tangent construction in the native sources or schemas (negative
    control: `tan(fov / 2)` added to a core file).
  - [ ] D5.5's test "resize edge": the packet carries the extent its camera was built for; a frame whose stamp
    differs from the target holds the previous frame (negative control: ignore the stamp, a stretched frame).
  - [ ] Waveform's oracle in `tests/test_framed_view_camera.py` (`_renderer_waveform`) restates the renderer's
    expression: make the renderer and the test call one function, as Extruded Bubble's `parameter_camera` is.
- [ ] Offline Waveform hosts lost their pulse span with N0.4: a controller with no framed view gives `card_span`
  None and the fixed grid (`core/waveform_ribbon_dynamics.py:979,1057,1441`). The driver, the Studio and the foundry
  set one; these do not: `tools/visualizer_replay/waveform_ribbon_motion_audit.py`, `waveform_ribbon_signal_audit.py`,
  `waveform_ribbon_breathing_probe.py`, `tools/labs/waveform_ribbon_recorded_input.py`, `engine_worker_gate.py`,
  `live_engine_gate.py`, `live_engine_cost.py`. Before item 2's reactivity work uses them again:
  - [ ] One helper beside `configure_offline_controller` sets the framed view of the card a host models
    (`resolve_framed_view`); each host above calls it (the worker gates send it as `VIS_SET_VIEW`).
  - [ ] Guard: a Waveform tick in each of those hosts has a view span (negative control: today's hosts have none).
- [ ] N0.6 D6's proof (the record is D6's "As proved" in the decisions document; evidence
  `.artifacts/evidence/native_core/n06/`). The validation layer (Khronos's Windows build in
  `D:/Temp/Scratch/SRPSS/native_spike/validation_layers/extracted/`) is given to the harness process alone with
  `--layer-path`: no registry entry, nothing persistent. Validation is clean apart from Qt 6.12.0's own defects, each
  excused only by its id, text and Qt caller (`native/core/python/vk_validation.py`; owners and sources in
  `Native_Core_N06_N07_Qt_Facts.md` section I): A (`QVkTexture::create` PREINITIALIZED with optimal tiling), B
  (`createOffscreenRenderPass` without an external dependency, only with non-preserving targets), D (Qt Quick's
  `grabWindow` on Vulkan, grab phases only). C (`toVkAccess(TexColorOutput)` write-only) is avoided by priming targets
  at creation and after every readback and is never excused. Owed:

  - [ ] A Qt 6.12.1 native-mode check on Display 1 (1B.14's D1 session) with the explicit validation layer under
    existing live-run holds. Runtime pins, venv and matching native module are already upgraded; no bump or build is
    pending. Host/composite validation receipts remain under
    `.artifacts/evidence/native_core/n2_2/20261201_qt6121_host/` and `n2_4/20261201_qt6121_composite/`. Settings
    lifecycle runs without the layer do not close this gate. Preserve original accepted reactivity references and
    compare through `Fast_Reactivity_Baselines.md` §11; do not restamp or recapture them.

- [ ] N0.7 remaining Qt 6.12 checks (the rest of 6.12 is researched in `Docs/Future_Work/Qt_6_12_Gains.md`; qtbase and
  qtdeclarative `changes-6.12.0` were unreachable, so the threaded render loop, layers, D3D12/DirectComposition and the
  Windows platform plugin are unread there):
  - [ ] The handoff probe's inherited-state assertion was narrowed from Qt's whole sync to the item's
    `updatePaintNode` (`tests/test_qtquick_native_texture_handoff_gl.py:114-129`) on the statement that Qt 6.12's
    own sync resets the array-buffer binding; no control shows it. Add the control: a sync in which the adopting
    code does nothing, GL state read before and after. If the binding still changes, record it as Qt's; if not,
    restore the whole-sync assertion.
  - [ ] Text: DirectWrite now reads a font's GASP table to choose antialiasing. Compare text crops (a widget title
    and body text, the Settings dialog via the offscreen render route) before and after; a visible change in
    weight or crispness is recorded and judged by the lead.
  - [ ] QML required properties now fail instead of building silently: grep every run's log for "required
    property" and QML component errors (the next D1 run and the next hidden-window test run); each hit is fixed at
    its component.

#### N1. Every shader portable, in the existing OpenGL renderer (no C++; can start now)

- Before any N1 box: list which of these shaders still ship; drop boxes for shaders the native core replaced.
- [ ] The beads at the near plane: D4.4's 1.4 px bound is geometric; check the bead shader's near culling and the
  near layer's defocus before the bound is quoted as visible error.
- [ ] Verify the drift programs through fxc/dxc and the Vulkan backend when the native core first runs them
  (D4.7's self-check reports a compiler that breaks the pairs). Other vendors are best effort, never tested.
- [ ] Side defect: `tools/gl_object_ledger.py:84` records only names a create call returns; objects created through
  out-parameters (`glCreateBuffers(1, arr)` in `scene3d/stream.py`, `population.py`, the defocus targets) are
  invisible to the lifecycle tests: record those too, with a test.
- [ ] Side defect: `waveform_ribbon.py:54` (`0.5*(clip.z/clip.w+1.0)`) and `scene3d_spheres.py:197` assume OpenGL's
  -1..1 depth: route both through `viewDepthFromDepthTexture`/the include before matrices are corrected at upload.
- [ ] Side defect (low): `tests/test_qrhi_texture_formats.py` scans `rendering/` only, by the enum's text, so a format
  QRhi lacks under `widgets/` (its shaders included) or reached through an alias passes. Scan `widgets/` too, with a
  control that plants an `rg16f` image layout there.

- [ ] N1.4's remainder: the eight scene composites in `scene3d/target.py:125-286` (and their oriented forms) keep raw
  `gl_FragCoord` and are never converted: D5.2 replaces them with a texture node.

- [ ] N1.6 Loose uniforms into blocks across the renderer (`qsb` needs blocks), each group pixel-identical in OpenGL
  before and after and with GL calls per frame recorded before and after (fewer calls is a gain today); `.qsb` baked
  for every backend, not `--glsl 460` only; each group leaves the readiness ratchet in the same change. A group whose
  conversion is not pixel-identical inside one dispatch is converted at its port instead. Order: by first consumer on
  the ladder, not N5's order. Remainder (ratchet 12):
  - [ ] Prove new conversions and ports at the widened run set (variants `a` and `b` and, with `--offers`, every Choice
    offer: `tools/conventions_identity.py`, `tests/test_conventions_identity_runs.py`), first parent against merge.
  - [ ] Convert at its port, not here: Extruded Bubble's traced glass.
  - `rendering/gl_programs/lighting.py` belongs to N4.m: it is not a product shader (no `#version`; only its test
    draws it), and a program that includes it converts it (a 3088-byte block, about 3 KB of resources).
- [ ] D5.3's formats service, its one listed use: the scene target's multisampled velocity attachment
  (`scene3d/target.py`, RG16F kept; RGBA16F would add 127.5 MiB per 4K display at 4x, 255 MiB at 8x). Built with the
  substrate when the scene target ports (N3), or reconsidered if N1.8's resolve-first rule removes the multisampled
  velocity.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 14): QRhi has no RG16F, so "RG16F kept"
  cannot be built natively. The native
  velocity is two R16F attachments, the same bytes as RG16F; RGBA16F only if the measurement shows two
  attachments cost more. A biased RG16 is refused: the single MRT clear value cannot encode zero velocity in it.
  The velocity resolve differs by backend (Vulkan averages, OpenGL blits nearest), so velocity resolves through
  the core's own per-sample pass (D14 point 10), nearest, on both.
- [ ] D5.6 row 13's control was not run: fill the widened targets' unused channels with non-zero values in a test, so
  a consumer that reads them fails (the scan and source checks show only `.rg`/`.xy`/`.rgb` reads today).
- [ ] N1.8 Per-sample multisample reads (`sampler2DMS`, `gl_SampleID`): each use resolves first and reads the
  resolve, with stills before and after; a use that cannot is listed for D5.3's per-sample service with the
  reason. The uses (D5.6 rows 7 and 15), one step each:
  - [ ] The composites' shader average over samples (`scene3d/target.py`, `_RESOLVE_GLSL`).
  - [ ] The per-sample OIT composite (`_OIT_RESOLVE_SAMPLES_FRAGMENT`, `gl_SampleID`).
  - [ ] The shaft source (`scene3d/shafts.py`, `_DOWNSAMPLE_SAMPLES_FRAGMENT`).
  - [ ] The background capture's nearest depth over samples (`_BACKGROUND_SAMPLES_FRAGMENT`; Extruded Bubble's
    refraction: the A/B of D5.6 answer 3).
- [ ] Waveform Ribbon hard-codes 4 samples (`rendering/quick/scene3d/waveform.py:381`) and the Oscilloscope 1:
  route both through the scene's sampling owner (N3.1 ports one owner, not three sources).

#### N2. The substrate's 2D half and Spectrum (C++; `native/spike_p1` stays evidence, never a shipped renderer)

**Context**

- Order inside N2 (the numbers stay stable for the documents that cite them): N2.1 to N2.4, N2.6, N2.7, N2.5, then N2.8.
- Leftovers (N2.2, N2.4, N2.5, N2.9, N2.8): Backlog section, "Native core leftovers".

#### N2b. The background layer, natively, and the first full rehearsal

**Context**

- Leftovers (N3.8, N5.7b, N5.2a, N5.7c): Backlog section, "Native core leftovers".

#### N3. The 3D substrate core (C++; harness scenes, no mode yet)

**Context**

- Numbering kept stable for the documents that cite it: N3.5 (per-pass GPU timing) moved to N2.6, and N3.8 (the job
  service) is built in N2b, where its first job (a photo's upload) is needed.

**Open work**

- [ ] N3.1b The four-sample capture cost on Vulkan (D14 point 13). At 4K Vulkan's 4x minus 1x is 0.58 ms against the
  Python path's 0.41 (OpenGL 0.45 is within noise, accepted); `cost_parts` puts about 0.5 ms of it in the capture step
  at four samples against 0.08 ms single-sampled, and cannot split it further. The load-op fast clear is rejected
  (D14 point 12): do not retry it.
  - [ ] Per-run GPU timing inside a content: the GPU timer's scopes around each run of passes on a scene target, each
    core resolve (nearest, and QRhi's resolve at a run's end) and each capture, opt-in with the timer (no queries and
    no work when it is off: `core/diagnostics` rule), reported per scope in the content's state and the frame trace;
    a GPU-free test of the scope list and a harness check that the scopes sum to the surface's time within 5%.
  - [ ] Locate the capture step's 4x cost on Vulkan at 4K on a quiet GPU (`nvidia-smi` recorded with the figures),
    by scope: the nearest pass reading the multisampled D32F, the depth's layout switch (shader read to attachment,
    rule C's prime) before the second run, the second run's load of the multisampled attachments, the second colour
    resolve. Each candidate gets a harness control that removes it (with its pixels judged) before any fix.
  - [ ] Fix what the scopes show, if it brings Vulkan's 4K 4x minus 1x to the Python path's or below with parity
    exact and validation clean; otherwise the figure and its cause go to the lead with the operator's look question
    (4K defaulting to fewer samples).
- [ ] N3.3 leftovers: checkpoint audit 5's findings that D16's "As built after checkpoint audit 5" leaves to the plan
  (still open in source):
  - [ ] L2, a trigger consumed by a record that dispatches nothing: `ModeContent::decideDispatches` advances
    `lastTrigger`, `dispatches` and the fresh key before `recordCompute` may skip the entry (no pipeline, a group count
    of 0, groups past the device's limit). Decide the groups and the pipeline in `decideDispatches` and advance only an
    entry that dispatches; proof: a field-triggered stateful entry whose named group count is 0 for one record keeps
    that record's step for the next, control on the pre-change module.
  - [ ] M3's draw-side form: one render pass reading a storage buffer two ways (as `storage` and as `instance_from` or
    `indirect`, in one draw or two draws of a run) is admitted, and QRhi keeps one access a resource a pass. Refuse it
    at admission with the reason (or split the run), proved under validation with shader accesses on.
- [ ] N3.4 Transparency and post-processing (D17): source/proof complete; remaining investigation is non-blocking
  (operator, 16 Nov). Consumers retain their own parity, lifecycle and measured-cost requirements.
  - At Qt upgrades, recheck the private QRhi outside-pass `beginExternal`/`endExternal` contract against Qt source.
- [ ] N3.6 Lifetime: lazy creation on first use, release at retirement and at a mode switch, device loss rebuilt
  from the last packet, every state combination a pipeline built ahead and warmed gradually (Qt's pipeline cache
  file on Qt's pipelines; the core's own cache for raw ones); the working-set and GPU-memory readings of the P2
  audit rerun on it. On a lost device the Vulkan backend's `VK_EXT_device_fault` detail (vendor fault codes and
  addresses, Qt 6.12) is logged once, so a lost device on a user's machine is diagnosable. The pipeline cache,
  device-loss and release-timing designs are built (research N3 sections 10 to 12; R-268 for the `qqpc_vulkan` file).
  Open from checkpoint audit 11 (`Docs/Future_Work/Checkpoint_Audits_Nov21.md`):
  - [ ] A real loss injection cannot reach: on a really lost device Qt's own renderer rebuild may fail, and Qt then
    retries without the scene-graph invalidation the replacement listens for, so no replacement is made. Mesh
    readiness, M1 and M2 on Qt's threaded loop and L2 are proved at ABI 50 (`native_core/n3_6/20261129_order2_abi50/`).
  - [ ] The window record reads Qt's QRhi device as 0 right after a threaded-loop re-initialisation; read it at the
    next frame (C++, next ABI round), then restore `device_loss_check`'s `qrhi_rebuilt_on_the_new_device` check.
  - [ ] `host_check.py`'s window round puts its invisible window on the default screen: move it to a secondary
    screen, or skip with that reason, as `device_loss_check`'s window rounds do (never Display 0).
  - [ ] M3: one rebuild round crosses a loss on one mode (a mode program with storage, a scene target, bloom and
    meshes). Each frame after the loss equals the frame before it.
  - [ ] L1: `rhi_owned.h` states that a wrapper is retired before its QRhi, always: `deleteLater` on a never-created
    wrapper after its QRhi went is a use-after-free in Qt 6.12. `device_loss_check.py` proves that no core wrapper is
    live after `sceneGraphInvalidated`.
  - [ ] L3: a failed cache-file commit is a reported skip, not red in `pipeline_cache_by_rule`, and the plan's "last
    writer wins" says "some writer wins". Run the real-blob round trip when the job QRhi's first pipeline, or the first
    raw `VkPipelineCache`, exists.
  - L5: at each Qt upgrade, recheck `QQuickRenderControlPrivate::resetRhi` against Qt source: its signature, and
    that `initialize()` reassigns `QQuickWindowPrivate::rhi`.
  - [ ] L6: the parent box's lazy creation, mode-switch release, pre-built and gradually warmed pipelines, and P2
    working-set/GPU-memory rerun are still open.
  - [ ] OpenGL windows get no automatic `qqpc_opengl` cache file either (R-268's side finding); left for NF, where
    OpenGL stops being the default.
- [ ] N3.7 The orientation and quarter-turn contract (the scene frame's rotation in the composite) and the
  Expanded Visualizer's display-size targets at 4K (the M6 budget).

#### N4. Shared primitives (each against its Python harness, ported just before its first consumer)

**Context**

- The unconsumed primitives run on the primitives track, ported just before their first consumer below.

- Topology rule for every N4 primitive (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 18): triangle lists
  or degenerate strips, never a restart
  index (OpenGL restarts every topology, Vulkan only strips); no wide lines (false on the OpenGL core profile);
  lines and points are instanced quads (D15).

**Open work**

- [ ] N4.b Ribbon and strip (the bounded history buffer, centripetal placement by continuous index, the
  camera-facing width variant, multi-ribbon): Waveform Ribbon.
- [ ] N4.c Compacted populations (sprites and streaks, bounded lifetimes and emitters, compute-driven
  arrangement). Used today by the Disintegrate and Volumetric Dissolve transitions only. **High potential.**
  - [ ] The two transitions port 1:1 on QRhi's own indirect draw (Qt 6.12: `QRhiCommandBuffer::drawIndirect` for
    `scene3d/population.py`'s `glDrawArraysIndirect`; D5.3's indirect service is retired). "Draw the maximum, cull
    in the vertex shader" is built only as the path for a backend that does not report `QRhi::DrawIndirect`.
  - [ ] The port queries `DrawIndirect` and `DrawIndirectMulti` at runtime and records each backend's answer
    (`DrawIndirectMulti` is expected on Vulkan 1.1+, GL 4.3+ and D3D12 only; elsewhere Qt issues separate draws).
  - [ ] D8 plus 7, a QRhi-only build: the harness at one sprite count, the indirect draw against the cull path,
    same pixels, cost recorded.
- [ ] N4.d Planar reflections and rough receivers (Waveform's floor), the scene probe (Extruded Bubble),
  wet-surface masks (high potential). Neon Lake's water reflection is analytic in its own basin shader and needs
  none of this.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 15): a cube renders as six passes, one
  render target per face (`setLayer`);
  multiview cannot render into a cube. Rough-receiver prefiltering is the core's own shader, never `generateMips`
  (a linear blit chain). The harness reads every face back on both backends first: face orientation may be
  mirrored between OpenGL and Vulkan.
- [ ] N4.e Heightfields and refined terrain meshes (the authored heightfield resource; Neon Lake's tile-refined
  basin; the grid a dynamic surface field will share).
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 16): vertex-stage sampling uses the
  binding's `VertexStage` flag with
  `textureLod`/`texelFetch` (QRhi has no feature flag for it); the heightfield is R16F or R32F read with
  `texelFetch`, so 32-bit float filtering is never required.
- [ ] N4.f1 The fog volume port: ported just before its first consumer, like every N4 item. The fog detail march
  (written and tested, runs nowhere in production: too costly at full size in the Python path) is the base of N6.3
  and stays with N4.f2's reduced path.
- [ ] N4.f2 (before Expanded Visualizer M6, see below) Reduced-resolution volumes and P4's
  mixed-resolution soft layers (D8 plus 4): bloom, reflection blur and wide glows at reduced resolution with
  depth-aware upsampling; lines, dots, rims, particles and UI stay at full resolution.
- [ ] N4.g Edge and propagation fields (the Edge Bloom and Capillary Bloom transitions only); sphere impostors,
  shared optics and underwater light (Extruded Bubble).
- [ ] N4.h Shared shadows (one fitted directional depth map, bounded soft filtering, caster and receiver
  admission, measured tiers). **High potential: built without a consumer**, proved on a harness scene; not a
  revival of the rejected Extruded cast shadows, and no mode turns it on without its own review.
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 13): comparison sampling through
  `QRhiSampler` compare ops on a depth-only
  pass (legal on both backends). The shader branches on `isClipDepthZeroToOne()`. Depth bias is tuned per backend
  and measured, never one shared number (the offset unit is implementation-defined, and Qt sets Vulkan's bias clamp
  to 0). Outside the light frustum is handled in the shader (no clamp-to-border in QRhi).
- [ ] N4.j Backdrop environment (`BackdropEnvironment`: Extruded Spectrum and Sphere's wallpaper reflection), with N5.3;
  the photo half exists (N5.2c).
- [ ] N4.k Light shafts: the shared owner (Neon Lake today) and Extruded Bubble's own second implementation
  merged onto it, one owner (high potential).
  Lead's ruling (`Docs/Future_Work/Native_Core_QRhi_Research_N3.md` section 17): volumes are written by compute (one
  pass, D16), never by per-slice
  rendering (one pass per slice, and Vulkan 1.1 instance API for slices).

- [ ] N4.l Silhouette shadows (Extruded Spectrum's directional silhouette and Sphere's own pass) as one shared
  primitive, distinct from N4.h; the bendable grid (Membrane, Page Curl); Exploding Tiles' planar shadows and
  particles.
- [ ] N4.m The soft-light array (up to 96 soft lights, `rendering/gl_programs/lighting.py`; written, tested, used
  by a lab only). **High potential: built without a consumer.**

#### N5, modes track (one High slot; each box is one port under the port rule)

**Context**

- A difference that is not byte for byte goes back to the lead to judge.
- An audit reruns the port's negative controls and one take per backend from the cited evidence; it never repeats the
  full parity sweep.

- Rule for every port here (Qt 6.12): where a mode's small instanced batches (bars, specks, snow, sprite families) are
  measured above a handful per frame, one pipeline and one indirect call with `QRhi::ShaderDrawParameters`
  (`gl_DrawID`, `gl_BaseInstance`, `gl_BaseVertex`) replaces a draw per batch; the port records which backends report
  the feature (D3D11 is not stated).

- Bubble's tile optimisation and operator-profile 4K baseline are done (native Vulkan audit H7). Any later measured
  Bubble offender follows section 1's optimisation gates; do not repeat the superseded pre-tile baseline/blanket
  matrix. Extruded Bubble's independent remaining cost and optics work is 8.4.

**Open work**

- [ ] N5.1 Oscilloscope (registered on the route and offered on Vulkan). Python oracle:
  `rendering/quick/visualizer/implementations/oscilloscope.py`, `rendering/gl_programs/oscilloscope_program.py`; harness
  `native/core/python/oscilloscope_check.py`; D12 "As built: Oscilloscope", "The pixel tolerance"; evidence
  `n5_1_oscilloscope/`. Open parity and offer boxes: one line in the Backlog section (Oscilloscope parity and offers).
  - [ ] Side defect: the legacy `widgets/spotify_visualizer/shaders/oscilloscope.frag` (and
    its `.qsb`) is drawn by no renderer (its own header says so; the beam files are the mode's shaders now), yet it is
    still the mode's registered fragment (`shaders._ALL_SHADER_FILES["oscilloscope"]`): `preload_fragment_shaders`
    composes it at startup, the route's `_ModeContent.load` reads its pack at every Oscilloscope bind (the program
    ignores it), and `generic_mode_check.py`'s product-pack round admits it as "the Oscilloscope's" pack. Retire it with
    its registry entry once the route no longer reads a mode's pack for a mode with its own program, and move the
    harness's admission check to the beam's packs.
  - [ ] Side defect: Python's `item_pixel_rect` (`rendering/quick/scene3d/
    frame.py`) gives the item one device pixel more than its size at some whole-pixel origins: a card 641 x 361 at
    (803, 517) in a 1920 x 1080 window at dpr 1 gets a SceneTarget rect 642 wide (at (801, 515) it is 641; at (800, 512)
    641 x 362), so its float32 snap misses an edge that is a whole pixel. It is the oracle the card's `scene_item`
    copies,
    so both renderers agree, but the SceneTarget is a pixel larger than the item. Reproduce: `_card` and
    `_pythons_scene_rect` of `tests/test_native_oscilloscope.py` with `viewport_extent=(641.0, 361.0)`,
    `outer_origin=(803.0, 517.0)`, dpr 1.
- [ ] N5.1 Bubble (registered on the route, offered on Vulkan; parity L and P accepted; D12 "As built: Bubble";
  statistics and eliminated suspicions `Docs/Future_Work/Native_Bubble_Parity_Investigation.md`; tools
  `Docs/Guides/Native_Bubble_Diagnostics.md`; no further tolerance widening). Layer T and the current-source replay of
  the tracked scene-fade inputs remain open.
  - [ ] Post-port (operator, 28 Nov; much later, after the ports): more brightness headroom for Bubble's glowing
    particles. The operator finds them capped below what bright or reactive presets want.
    - [ ] Root cause first: find where the ceiling actually sits. Candidates: the Studio sliders
      (`bubble_particle_glow_intensity` and `bubble_particle_glow_reactivity`, both 0-3 in
      `core/settings/visualizer_mode_settings.py`), or a clamp or saturation downstream (the glow's own clamp, the
      blend, or bloom and tone limits). Name it with file:line before changing anything.
    - [ ] Fix at that point: raise the slider ceilings, or lift the downstream limit so the existing range reaches
      further. Existing levels and defaults look exactly as before, so the same setting value gives the same pixels
      (a hashed before/after on a default preset), and presets are untouched.
    - [ ] Show the new top end on a bright preset and a reactive one, with full-resolution crops of the glow at the
      new maximum: no clipping blocks, no colour shift and no flicker on loud passages.
  - [ ] Layer T on Vulkan (lead, Display 1): median and p90 and tick-to-publish match the Python OpenGL control; the
    tail is heavier (frames over 16.7 ms 27, 39, 27 against 11, 16, 18), all of it after rendering ends, not sync or
    recording. Evidence `.artifacts/evidence/visualizers/{bubble,spectrum}/live_check/20261120_*`,
    `.../bubble/live_check/20261121_layer_t_root_cause/figures.txt`. Lead, 28 Nov: a post-port optimisation item, not
    a parity gate; it waits behind the ports with the rest of this box's timing and cost rows.
    - [ ] Attribute the residual Vulkan late frames at the Qt request and frame boundaries (paired HUD suppression
      showed no consistent reduction). Compare the request-to-frame gap with recorded GPU clocks when the residual
      repeats. Measure GUI sync before considering changes there. Timing receipt in
      `Docs/Future_Work/Native_Bubble_Parity_Investigation.md`.
    - [ ] Fix at the owner if it is ours, then three Vulkan runs and three OpenGL controls back to back; accept when
      Vulkan's late frames fall within the control's spread. If it is the driver's or Qt's, record it in D12 and ask
      the operator. Then Bubble's own T tools (its diagnostics guide).
  - [ ] Attribute the remaining non-isolated masked tie verdict at mode-switch input 337 for offer directions 2 and 6
    (persists after R-242 at display and overscan). Check the fade values at the owner and the composite edge before
    changing either path. Use the proof in `Docs/Future_Work/Native_Bubble_Parity_Investigation.md` and retain the
    operator's intended fullscreen density and breathing improvements.
  - [ ] Ambience-off reads higher than ambience-on at 4K: variant b differs from variant a in many settings, so measure
    one frame with only the ambience switched (`bubble_cost_matrix.py`; `bubble_check.py`'s `_VARIANT` has
    `empty_twice`).
  - [ ] Conditional optimisation gate (operator, 16 Nov; after accepted parity and the per-pass cost check, before
    NF): name the measured Bubble-owned cost and its baseline first; a no-change result closes it. Full text
    (baseline, music matrix, exact-fidelity and speed proofs) in the Backlog section.
- [ ] Waveform travel-speed reactivity (operator; additive to its native record; scheduled in section 1's step 9 with
  section 9's "Waveform configuration"): the mesh's travel has no reactivity control for its speed. Add ONE range slider
  (two handles): its low end is the minimum speed at the least energy, its high end the maximum speed at the highest
  energy, and the speed between follows the overall music energy (wired to real energy, calibrated on recorded music,
  never pinned at either end). Attack is faster than decay and the decay is gentle (both exposed as options with those
  defaults). Check for a missing base speed and idle speed; audit these controls so they complement rather than
  conflict. Every preset's default stays exactly what it is now (Settings spec system,
  `core/settings/visualizer_mode_settings.py`); reaction check with `waveform_music_response.py`.
<a id="n5-6-extruded-bubble"></a>

- [ ] **N5.6 Extruded Bubble residuals** (the port is merged; the mode is native and registered on Vulkan). The
  [native port playbook](Docs/Guides/Native_Port_Playbook.md) owns its shader and pass contracts; references under
  `D:/Temp/Scratch/SRPSS/fast_proof/eb_n56_r251` and `.artifacts/evidence/native_core/n5_6/`.
  - [ ] E8's drift slot shrink: the whole drift window per record is up to 384 KB (limit 2 MiB). Performance work,
    parked with section 1's step 8.
  - [ ] Confirm each of these was judged at the merge's P and T, and open a box for any that was not: whether the
    ABI 46 hold (`consumed_sequence` shows the main process took a frame, not that the core read it) ever fires on
    the long takes; the five named approximations (a rebase's old steps at the smaller capacity, the `drift_out`
    relayout edge, the probe cube with no depth, a held geometry key leaving draws reading stale `drift_out`, the
    near layer's edge with no shells); whether to omit the scene depth and resolve in both renderers.
  - [ ] Nothing registers `on_state_lost` for Extruded Bubble (a content made again starts its drift from zeroed
    storage; a display move carries it, N3.9).
  - [ ] The coverage alternates: two whole-take references, one 30 s take each (audio block size 2 on ragdoll; drift
    direction 4 on human_heavy1). The ABI 42 draw skip with drift from the cold start is not judged natively yet (the
    native stream player plays EB through `eb_stream_check.py`).
  - [ ] The cross-API judge (rule (b), explicit only) fails on the first 6 s of human_heavy1 with the tier 1 fixture
    (7 Dec, seen while proving N3.9): 402 of 404 frames, up to 213 levels, against `VULKAN_RULE_B`'s one masked level
    (`.artifacts/evidence/native_core/n3_9/20261207_lens_output_before/`). Find whether the drift, the multisampling or
    a defect differs between the backends before judging it; Vulkan's own P stays the acceptance.
- [ ] N5.5 Neon Lake residuals (the mode is native and registered on Vulkan; the lower strictness of the proof
  guide's section 5 applied).
  - [ ] Name the cause of the fade frames (max 54 levels in the 29 Nov isolation, skyline off on both sides); fix at
    the owner only if it is a structural class (flicker, missing or extra geometry).
  - [ ] Side notes found before the port, not gates: NVIDIA reports `uTerrainDelta` active in programs that never
    read it (probe `uTerrainOrigin`); the cost probe miscounts aliases; far land at 6x shows a faint checker before
    any paint.
  - [ ] Orbit-save residuals, recorded and not chased (feeds section 1's steps 7 and 8): the store writer's
    `json.dumps` holds the GIL about 6 ms after any settings write; while a Settings dialog is open a view write
    reaches its handler once per changed key (up to 6, about 2 ms each). Evidence
    `extruded_spectrum/orbit_save/20261129_after_*`.
- [ ] N5.3 Extruded Spectrum and Sphere (meshes, lighting, N4.j's backdrop environment, N4.l's silhouette
  shadows; neither uses bloom; no compute). Both are native and registered on Vulkan; the Python renderers stay until
  the modes' flip. Sphere's earlier 2713 of 2776
  is gone on Display 1 (step 4: 4803 draws of 4805 publishes on Vulkan).
  - **Strictness (operator, 28 Nov):** lower for this port; see the proof guide's section 5, "Lower strictness for the
    last three ports". Match within reason, then improve fidelity and reactivity freely or keep a good baseline; never
    incomplete or broken. Extruded Spectrum's reactivity follows Spectrum's and keeps full weight.
  - **Proof economy:** the proof guide's section 5, "Proof economy for a mode port".
  - N4.l as written (one primitive for both modes) is needed by neither: Extruded Spectrum's cast shadow is never
    admitted (`EXTRUDED_CAST_SHADOW_AVAILABLE = False`, R-128) and Sphere's silhouette is ordinary passes of one
    program with the depth clears. N4.j for both is the two-slot `BackdropEnvironment` on two mode textures.
  - [ ] The glow and shafts composite paths at `fade="none"` have never been drawn on hardware; prove them at their
    first consumer.
  - [ ] Sphere's three outtake overlay draws run every frame with every fragment discarded unless the record u32
    that skips an entry (Extruded Bubble's box) is used: cost only; if the lead drops that box, record Sphere's cost.

#### N5, background track (one High slot; transitions grouped by what they share; needs are in the matrix, section 2)

**Context**

- The background family (presenter, backdrop, all 28 transitions, N5.2a to N5.2h) is native on both APIs and its
  Python route is deleted; the N5.2d, N5.2f and N5.2g designs are in git history and the R-252 / R-253 entries.
- Standing rules from them: indirect draw needs no cull fallback (core Vulkan 1.0 and OpenGL 4.0; the core refuses
  with its reason if a device lacks it); D5.2 stands, so the core's output reaches the window as a texture and Qt's
  composite of the kept surface is the architecture's fixed share (about 0.030 ms at 4K, owner `composite.cpp`), named
  on each cost row, not removed.

**Open work**

- [ ] Pre-flip reference pack (operator, 15 Nov: "measure the gain instead of just telling ourselves it is good"). The
  Python renderers' "before" rows for the modes and the five-transition load set are stored (`Benchmarks.md`,
  `tools/baselines/preflip/`); the Python transitions are deleted, so their rows can no longer be added. One script
  (`tools/visualizer_live_check.py`, `tools/overhead_baseline.py`, `tools/preflip_pack.py`) runs the matrix once after
  the flip:
  - [ ] One post-flip table, taken once: every Visualizer mode (its default preset) and the transitions as one set, on
    Display 1 at 3840 x 2160, idle, invisible saver, recorded music (`anything_mixed2`) over the Usu wallpaper: fps,
    render time median/p90, swap gap, late %, hitches a minute, saver CPU % of a core, GPU ms per frame, RSS and private
    memory, first-2-seconds frames.
  - [ ] Step 8 reruns only the rows of the mode being optimised, on Vulkan and on native OpenGL, as its optimisations
    land, and reports the gain per row in `Docs/Reference/Benchmarks.md`. Loaded rows (game60 only with the operator's
    yes on the day, 10 minutes at most, lead only) are taken for that mode alone.
- [ ] N5.2h The background family on OpenGL (D10 point 4; route cost at its owner): native in production, the Python
  route deleted. Left:
  - [ ] Hitch rows on Display 1 (step 4, 29 Nov, no load, all 28 at 2160p,
    `tools/baselines/preflip/20261129_step4_hitch_*`):
    Vulkan 26 of 28 pass, OpenGL 23 of 28. Neither is a flip blocker (Vulkan is no worse than OpenGL). Left:
    - [ ] Particle gaps on both APIs: 5 gaps to 66 ms on Vulkan (144.5 fps), 3 on OpenGL (123.6 fps). Over the
      33 ms stability line: root-cause at its owner.

#### NF residuals (the flip is done, operator 29 Nov; these are needed fixes, section 1's step 6 slot)

**Context**

- Reference: the backend setting is Settings -> Display -> Quality, "Graphics Backend" (Vulkan by default, OpenGL the
  fallback; pre-row profiles moved to Vulkan once). Tools that copy the operator's profile (`d1_run`, the live check)
  run Vulkan with no flag; pass `--app-arg=--graphics-backend=opengl` for an OpenGL run (`preflip_pack` pins OpenGL
  where a row names none). A frozen build and live run only when the operator calls one.

**Open work**

- [ ] N5.8 residuals (the Studio, release media and `NativeFrameCapture` draw through the screensaver's route on both
  APIs; evidence `visualizers/shared/studio_native/20261129_*`):
  - [ ] Capture tools still on the GL offscreen surface: `studio_drag_profile` (measures the Python cost),
    `studio_shape_capture`, `waveform_studio_capture`; verify current callers and move any surviving GL-only paths, or
    delete
    them if now caller-dead; the Python renderer deletion has already landed. Check exact current callers.
  - [ ] The product's hidden host is screen-sized (3840x2160 here) and kept until quit: every Studio snapshot reads
    back the full frame, and the Settings process holds a second Vulkan device. Read back only the snapshot's rect,
    and release the host when the Studio closes (step 8, deferred performance).
  - [ ] On Vulkan a failed Studio host quits Settings (`host_or_quit_quick_window`), losing unsaved edits, and records a
    failed Vulkan start when no window presented yet. Ruling: the Studio refuses to open instead.
  - [ ] Latent: `StudioWindowSurface` builds `NativeStudioViewport` without checking `NATIVE_MODE_IDS` (a new mode
    must register natively before its Studio); inspector-only Studios still create native items in `prepare()`;
    `StudioVisualizerRoute.held_factories` maps every held mode to `StudioReflection`.
  - [ ] Side defect: the first Studio in a process shows "Analysing..." until its analysis lands.

#### N6. Primitives planned but never built (native only, on the primitives track)

- [ ] N6.1 Dynamic surface field. **High potential** (water, ripples, pools, melt, any reactive surface; Neon
  Lake's water could use it): a bounded GPU height and velocity grid with impulse injection and
  damping, a displaced mesh with true normals, reflection distortion driven by it (with N4.d).
- [ ] N6.2 Static scene geometry and materials. **High potential** (what turns a mode into a place: floors,
  walls, wells, simple skyline and tunnel slices, with roughness, bevel and contact shading, built once and
  kept). Operator, 28 Nov: a likely later help for modes like Extruded Bubble whose framing has very little room in
  which it renders correctly (surroundings that stay right at more poses). Not an EB defect and not scheduled:
  parity and the native core come first.
- [ ] N6.3 Advected smoke and haze on the volume primitive. **High potential** (atmosphere for every 3D scene;
  shares N4.f2's reduced-resolution path).

- [ ] N6.8 Frost and ice (operator, 20 Nov). **Consumer known:** Extruded Bubble's icy-water look, which reads nothing
  like ice today. A surface treatment: a rime or frost layer (a procedural frost normal and scatter, crystalline
  sparkle), refraction through ice (on N4.d's rough receivers and the scene probe), and an ice-to-water edge on N6.1's
  dynamic surface field. Research first: which parts are new and which are compositions of N4.d, N4.j and N6.1. Then its
  harness proof like the other primitives, then the consumer. A step 10 deliverable (operator, 8 Dec; it was "very low
  priority" on 14 Nov, when EB's arctic look had "nothing icey about it"): the work is new EB capabilities plus
  authoring the ice preset with them, judged by the lead against the mock below (4K stills beside it, crops of the
  frosted shells, the chunks and the sheet) and on showcase WebPs over bright and dark wallpapers. Parity+ (operator, 8
  Dec): the mock is the bar, uplift always welcome, and the fidelity check is harsh: crystal detail in the rime, facets
  and refraction in the chunks, the wakes, the sheet's broken underside, caustics and shafts each at least as fine as
  the mock's. The ice preset is a whole scene (operator, 8 Dec; `Extruded_Bubble/Target.md` section 8): from every
  orbitable and travelable direction it feels like a true scene without gaps, never lighting or bands hyper-focused on
  the default view; the mock's look holds from the four sides, above, below and travelled positions, judged on stills
  from each.
  - **Goal (operator, 8 Dec: "link this image as our goal work (even if it requires more than one primitive")):**
    `references/EB Ice Primitives Goal Preset Mock.png` (the operator's local reference folder, not in git). Seen from
    under an ice sheet: the sheet's broken underside with caustics and light shafts through it; bubbles partly frozen,
    rime and frost crystals grown over one side of the shell (the large foreground bubble heavily, small ones barely);
    flat faceted ice chunks drifting with the bubbles on one diagonal stream, each trailing a wake of ice dust and
    microbubbles. The research names which parts are compositions (EB's shafts and stream, N4.d refraction, N6.1's
    surface for the sheet) and which need new primitives (the frost growth on a shell, the faceted chunk), more than one
    if needed.
  - **Every effect customizable (operator, 8 Dec)**, spec-declared in `visualizer_mode_settings.py` like EB's other
    controls: freeze direction (the side the frost grows from), freeze speed, freeze amount; chunk count, chunk size,
    chunk reactivity and chunk speed in the form of EB's Stream Speed (chunks ride the stream).
- [ ] N6.7 Dense procedural geometry route (operator, 13 and 23 Nov: `VK_EXT_mesh_shader` for fidelity, not
  merely speed). **Two distinct consumers, with different compatibility contracts:**
  - **Existing Visualizers during their original port:** preserve Python OpenGL -> native OpenGL ->
    native Vulkan parity and all accepted rendering. If mesh shaders subsequently **accelerate/rewrite
    that original accepted rendering**, its QRhi/indirect or compute-cull + indirect twin must
    preserve the same original picture on OpenGL and Vulkan without the feature. Candidates
    remain existing EB beads/bubbles, Neon Lake terrain/culling and Waveform ribbons.
    Proof: original-mode visual parity with the twin, N2.6 GPU median/p90, clean validation.
    A **new** optional artistic effect ADDED after native port acceptance (approved N6 Kelp
    Cathedral, for example) may instead be feature-gated Vulkan-only, with no OpenGL
    reproduction of its *new art*, and disabled without perturbing the base mode.
    Neither class changes existing presets or holds up the native Studio or NF flip.
    N6.2 scene geometry and N6.3 smoke remain shared primitive candidates; their
    new artistic consumers are in the N4/N6 approved integration box below.
  - **New modes authored only after the Vulkan-default flip:** may explicitly require Vulkan and
    `VK_EXT_mesh_shader` when it enables their intended geometry and fidelity; **no OpenGL or non-mesh twin and no
    pixel-parity obligation to an implementation that never existed.** Selectable OpenGL remains for existing modes,
    not as a mandated renderer for new Vulkan-only modes. Modes requiring unavailable capabilities are visibly
    unavailable with an accurate reason rather than silently substituted, degraded, or allowed to fail device creation.
    Consumers in order: **Reactive Liquid / Audio Melt Pool first, Concrete Rain second** (their contracts are in
    `Docs/Future_Work/`). Neither is obliged to use mesh shaders for every pass; admit where it helps the authored
    target. Higher fidelity is a valid admission reason without proving that traditional rendering was too slow.
  - **N6.7 bring-up and first consumer order (operator, 4 Dec):** prove the reusable mesh/task pipeline first in a
    focused native harness: feature/limit discovery, shader admission, raw-pass recording, one triangle-count
    scene, clean validation and measured cost; barriers, bounds, teardown and device loss are proved with Melt
    Pool. **Melt Pool is the preferred first production/artistic
    consumer**, because it is a newly authored Vulkan-native mode with no legacy OpenGL picture or existing-mode
    parity debt; it exercises the capability against the architecture N6.7 was created to enable. Kelp Cathedral
    remains approved eventual work and may use the already-proven capability, but it is **not the foundation or a
    prerequisite for Melt Pool**: using an accepted dual-backend mode merely to prove N6.7 would unnecessarily drag
    EB feature gating, Studio controls and demonstration-preset admission into the primitive bring-up. If Kelp is
    independently scheduled earlier in a genuinely free slot, it may become the first *shipped* consumer, but it
    must not delay, reshape or become the acceptance oracle for the shared mesh-shader service. No change to existing
    accepted EB, presets or OpenGL output.
  - **Native seam:** use the core-owned Vulkan device (D6), enabled feature bits and reported limits; a reusable
    raw-Vulkan graphics-pass service inside the frame driver's existing pass graph, with
    `QRhiCommandBuffer::ExternalContent` and `beginExternal()/endExternal()`, retrieving the current native command
    buffer *after* `beginExternal`. Own `VkPipeline`/`VkPipelineLayout`, descriptor bindings, render-pass
    compatibility, state transitions, resource hazards, deferred destruction and loss recovery through the core;
    create/warm pipelines outside visible `render` calls. Do not introduce a separate frame loop, window,
    compositor, resource owner or per-mode renderer.
  - **Shader admission:** add Vulkan-only `.mesh` and optional `.task` GLSL -> SPIR-V (`SPV_EXT_mesh_shader`)
    compilation and validation, embedded with the native packs; keep existing `qsb` cross-backend
    `.vert/.frag/.comp` checks intact. Never try to cross-compile mesh/task stages to GLSL 430, HLSL 5.0 or
    MSL 1.2. Harness proof: a compilation failure control, feature-disabled refusal, one triangle-count scene
    with GPU timing and clean validation; synchronisation, limits, teardown, device loss and the visual acceptance
    against the authored mock belong to Melt Pool's own boxes. No raw pipeline is created on devices without support.

#### N4 / N6 approved primitive demonstration integrations (operator, 23 Nov; POST-FLIP ARTISTIC WORK)

**Context**

- **Ordering is non-negotiable:** finish required original-mode primitives, port parity, **N5.8's native Studio
  preview/host/capture migration, then NF's Vulkan-default flip** without waiting for any of the additional artistic
  integrations.
- Unconsumed high-potential primitives continue on their independent, non-blocking primitives track; an approved
  optional integration is scheduled only **after its host mode's native parity and native Studio have been accepted**,
  when its underlying native service is ready.
- An earlier core harness may be used to prove the primitive itself, but the new Studio integrations and new presets
  are NEVER new NF, Studio-flip, Waveform/EB/Neon Lake parity or existing preset migration gates.
- Work may proceed in parallel after those prerequisites if resources allow, in section 1's Order (step 10, before the
  new modes), without generating a second renderer.
- Each **approved integration** requires independent review of its Studio implementation and an authored demonstration
  preset.

**Common engineering, fidelity, Studio and reactivity admission contract (every integration):**

- Feature must be independently enabled/disabled, using canonical per-mode typed settings and the
  *production* renderer/logical owner, with inactive feature causing no simulation, native draw pass,
  extra analysis, recurring work or allocated effect-only GPU resources. Existing presets, Custom,
  user selection, Studio state and base-mode behaviour are unchanged; there is no global default-on
  surprise, hidden extra clock, second renderer or unsupervised photo/wallpaper replacement.
- **Studio implementation is part of 'done'.** Expose Enable plus adequate and meaningfully independent
  appearance/geometry/colour/material, placement/density, dynamics and music-response parameters
  in the mode's EXISTING Studio through canonical schema/adapter/property admission. Use appropriate
  typed shapes, directions, gradients, colour, quiet-to-peak ranges and intensity curves as supported.
  One toggle or a single overall strength slider is inadequate. Every setting must visibly affect
  the production picture within its admitted range (when enabled), round-trip through Studio preview,
  Save/Cancel, undo/redo, Custom, Settings, preset authoring and restart. No separate Studio renderer,
  bespoke settings source, raw frame-thread editing or inconsistent setting fallback. Give sufficient
  discoverable grouping and explanatory labels so an operator can art-direct the feature in detail.
- **Music response must be authored rather than generic noise**: reuse the existing mode's canonical
  production audio snapshot and sole logical clock. Distinguish sustained musical motion, transients,
  envelope/phrasing and silence recovery where useful, with independent mapping for each
  visually meaningful reaction. Avoid the assumption that all effects should follow bass, a
  lone shared scalar or identical peaks. Controls should provide quiet/peak response, modulation
  strength, sensitivity, attack/decay/recovery, speed or lag and event emphasis only as appropriate
  to that physical component; don't duplicate native DSP or mask the mode's existing musical output.
  Continuous motion should have inertia, no pops, strobe, clipping or reset on the next beat.
- **Visual fidelity bar:** no static substitute for a reactive element, geometry made of conspicuous
  camera-facing cards, identical repeated pattern, broken attachment/contact, depth/sort flicker,
  shimmery aliasing, disconnected reflection/shadow, foreground clipping, overly uniform noise,
  uncontrolled bloom or cheap fullscreen postprocessing passed off as 3D structure. Judge one
  quiet and one loud take, in the card and fullscreen, over one light and one dark wallpaper (close and distant
  views, orbit/pan).
  Preserve readable original composition; never blanket-mask a visualizer with the new feature.
- **Test proof uses NO PRESETS, EVER.** Synthetic test-owned parameter sets (including off/default,
  extremes and unusual combinations), deterministic source/seed/input, fixture-owned audio traces,
  feature-independent base-mode parity, each control's visible or measurable effect, physical
  continuity, life-cycle/retirement/device-loss and performance (CPU/GPU p50/p90 and tail, card
  and 4K, feature off/on) form the automated acceptance. DO NOT test preset format using real
  preset files either: fabricate ephemeral test-owned preset-shaped files if exercising persistence.
  Rendered WebPs, native live sessions and the new editable demonstration preset are **human review
  and artistic evidence only**, never automated image or value goldens. A Studio Save To Preset
  explicitly creates a *new* editable demonstration, preserving all existing authored files.
- **Portability:** a new optional feature that truly requires mesh shaders may be exposed on
  Vulkan only, with specific capability reason and disabled/inapplicable controls on OpenGL;
  the existing base mode retains its original OpenGL/Vulkan parity. Do not fabricate a
  lower-quality OpenGL twin just for the new feature; where shared cross-backend primitives
  already suffice, use them. Versioned lifetime, warm-up, quality tier and bounded populations
  follow the established native core. A primitive may land first with its harness; it counts
  as a *finished approved visual integration* only with the Studio and new preset.

- **Do not convert the above checkboxes into mere request fulfilment screenshots.**
- Their art targets are concrete quality bars for the live, editable, reactive Studio/production-renderer behaviour;
  the recorded demonstration preset is only one freely mutable example of what the canonical controls can do.
- For new, genuinely post-flip Vulkan-exclusive modes Melt Pool then Concrete Rain, N6.7's distinct no-OpenGL-twin
  policy continues to apply.
- This optional existing-mode work must not delay either the port/Studio/native flip or the designated new-mode order.

**Open work**

- [ ] **1. Extruded Bubble: Kelp Cathedral (N6.7 mesh shaders if valuable, N6.2 geometry, N4.h shadows,
  existing N4.k shafts).** Build a genuine small underwater kelp habitat in the same scene coordinate
  frame as the bubbles: individually rooted and tapered curved stalks with physically attached
  fronds, coherent variation in height, spacing, branching, shape, leaf size, curl, translucency,
  surface normals, light interception and real depth/occlusion. Spatial composition should
  leave clear routes for the bubbles instead of turning the entire view into a green curtain;
  near and distant kelp should separate naturally as the framed camera moves. Stalk bases
  resist displacement while tips sweep; fronds inherit host-stalk velocity and attachment,
  lag with their own bending/recoil and gradually settle. Water current varies continuously
  across the environment rather than all stalks performing an identical sine-wave dance.
  Reactivity: distinct mappings for slow background current, sustained phrase-driven bending
  and bounded phrase/onset flourishes in tip speed/leaf flutter; quiet scene remains alive,
  peaks have headroom and recovery retains inertia. Never detach leaves, tunnel stalks
  through bubbles without depth, billboard them to the camera, reset old stalks on a hit,
  or conflate their motion with newly spawned bubbles only. Studio: enable, habitat coverage,
  root zones, stalk count/spacing, height, thickness/taper, curvature/stiffness, frond
  density/size/curl, tint/material/transmission, optional shadow/shaft influence and
  orientation; current direction/base speed, sustained bend quiet-to-peak range, onset
  influence, leaf flutter/lag, response attack/relax, spatial coherence and turbulence
  limit. Segments, draw dispatch and shadow participation are bounded by quality.
  **Mesh-shader kelp is a genuine optional Vulkan-only feature if that fidelity warrants
  it; the existing accepted EB remains untouched on OpenGL.**

- [ ] **2. Waveform Ribbon: Smoke Signals (N6.3 advected smoke, N4.f2 reduced-res volumes).**
  Real volumetric smoke emerges from art-directable sources ON the moving ribbons
  (specified edges, points, ends or contact zones) and continues moving in world space
  after emission, inheriting ribbon velocity at birth. Long graceful wisps curl,
  stretch, roll, diffuse and dissipate; density, colour and soft light vary through
  3D depth; smoke properly occludes and mixes with the ribbons instead of behaving
  like flat scrolling texture or general fog. Avoid obvious sprite balls, repeated
  plumes, volume banding, hard depth intersections and a cloud that entirely obscures
  the original lattice. Reactivity: separate baseline ambient trail, sustained musical
  generation/turbulence/vertical drift and a bounded transient accent plume; lingering
  smoke retains history as a phrase ends, no instant reset/disappearance on silence.
  Studio: enable, emitter geometry/position, amount/rate, thickness, lifetime, colour
  gradient/opacity, buoyancy/direction, inherited motion, advection/curl/turbulence,
  diffusion, depth softness, occlusion and quality; independently controllable
  musical emission, curl force, ascent/spread, transient accents and decay/inertia
  mappings. A music-controlled recolour of existing fog **does not count**.

- [ ] **3. Neon Lake (`shockwave_grid`): Rainfall Echo (N6.1 surface field, N4.d wet/rough optics,
  N4.c bounded impacts where needed).** An optional physically coherent layer of
  droplets striking actual basin water coordinates, each creating locally
  propagating, perspective-correct wavelets. Different impacts interfere
  and decay in a bounded height/velocity field; displaced surface normals alter
  genuine nearby reflections with stable spatial correspondence. Near/far impact
  sizes, crests and light/shading must read as water rather than painted rings,
  glowing stickers or fullscreen distortion. Respect the original authored
  shoreline, heightfield brush, analytic baseline reflection and music response:
  no land-crossing rings, moving shoreline or replacement water renderer.
  Reactivity: map sustained musical energy to an evolving rain density/placement
  and wave texture; accents independently increase selected impact energy,
  ring/crown emphasis or local disturbance; preserve distinct quiet, sustained
  and busy looks without hitting a permanent high-water ceiling. Studio: enable,
  density, coverage/strike region, placement seed/distribution, drop scale,
  impulse energy, ring width/speed, damping/viscosity, interference strength,
  detail/crown/spray, wet reflectance/roughness and tint; quiet-to-peak mapping
  separately for strike rate, impact strength, surface propagation and reflection
  breakup, plus transient probability/weight, attack and relaxation. History
  continues across events, bounded for long takes; off is exactly original lake.

- [ ] **4. Waveform Ribbon: Shadow Theatre (N4.h shared directional shadow maps).**
  Moving 3D ribbons cast meaningful, physically attached world-space shadows
  onto the existing floor or a declared receiver. Shadows trace individual
  curved ribbon portions and overlapping silhouettes with convincing penumbrae,
  contact definition, changing distance falloff and plausible light direction.
  Stable across orbit, tilt, zoom, raster size and music-driven geometry:
  no projected grey blob, fake detached double-image, crawling texels,
  peter-panning, acne, or shadow remaining static when the ribbon moves.
  The floor's colour, lighting and existing reflections remain separately
  readable. Reactivity is primarily the *actual* music-driven ribbon
  deformation causing continuously evolving silhouettes; optional gently
  varied shadow intensity/penumbra can respond separately but must stay
  physically coherent with the caster and light. Studio: enable, caster/receiver
  participation and light selection/direction, shadow opacity/colour,
  filtering softness, contact falloff, projection reach, bias within safe
  limits, quality resolution and optional music-controlled shadow
  emphasis/softness with response curves/smoothing. Validate depth-sampling
  and backend bias via synthetic harness; never tie correctness to the
  demonstration preset's ribbon pose or camera.

- [ ] **5. Extruded Bubble: Abyssal Lanterns (N4.m shared soft-light array; optionally
  N4.c compacted populations).** Submerged bioluminescent organisms/clusters
  travel among the existing bubbles. They are real local light emitters:
  near bubbles show moving reflections, transmission/rim shading and
  sensible distance/angle falloff, distant bubbles show less. Light colour,
  size, spatial distribution, softness, grouping and travel speed vary
  enough to make recognisable colonies instead of a fixed array of bright
  dots. Brightness must be energy-bounded to avoid uniform exposure,
  neon fog or strobing; don't assign every particle a full shadow caster
  or duplicate the shared N4.m service. Reactivity: continuous drift
  carries light fields, sustained musical phrases make rolling
  illumination, distinct accents pulse selected clusters with delayed
  fade; genuine bubble lighting changes, not a glow overlay floating
  on top. Studio: enable, population size/cluster density/regions,
  emitter shape/size, colour/temperature/gradient, brightness,
  light radius/falloff/softness, affected geometry, motion direction,
  drift speed/coherence and quality cap; independently controllable
  quiet-to-peak brightness, pulse probability/strength, travel
  acceleration, phrase speed, transient accent and decay. Maintain
  stable identities across source updates and camera moves.

- [ ] **6. Waveform Ribbon: Rain-Slick Floor (N4.d wet masks, planar reflections and
  rough receivers).** Actual floor-space patches of damp and shallow pooled
  water, with irregular believable contours, roughness gradation,
  varied micro-normal relief and wet/dry transitions that retain
  visible floor material. Reflected ribbon silhouettes must originate
  from current world-space ribbon positions and respond to camera
  movement, floor normals and wetness: sharp in calmer deeper areas,
  blurred/broken over rough thin films. Light grazing across wet
  edges should show sensible specular variation, not solid black
  mirror plastic or random circles pasted over the frame.
  The *wet patch geography is fixed in the environment*, not a
  beat-synchronised flashing mask. Music: the moving source ribbon
  produces corresponding moving reflections; optional bounded
  micro-disturbance changes local ripples/roughness/reflection
  breakup with sustained phrasing and gentle transient emphasis
  while the wet coverage itself remains anchored. Studio: enable,
  coverage/seed/patch density/scale/irregularity, wet and dry
  tint/roughness, film-depth impression, micro-normal strength,
  glancing highlight and reflection strength/blur, distortion
  anisotropy and quality; separate response intensity, quiet/peak
  disturbance, transient detail, attack and smoothing/recovery.
  Reject spatially disconnected reflections, sliding/teleporting
  puddles, uniform polished mirror and postprocessing pretending
  to be surface physics.

- [ ] **7. Bubble: Ice Chunks.** Add a primitive with varied chunk shapes and slight
  translucency. Give the chunks an optional subtle chill glow and let them break
  into visible fragments that shed particles. Integrate these controls into Bubble
  Studio and prove the effect in the native renderer with a genuinely ice-like Bubble
  preset that shows the shape variation, translucency, fragmentation, glow and particles.

### Item 9. After the native core: QoL, then new visualizers

**Context**

- Existing-mode ports still obey every cross-backend parity/readiness rule.
- New post-flip Vulkan-only modes use the N6.7 Vulkan capability and shader-admission rule instead of a manufactured
  OpenGL twin.
- Operator, 27 Nov: from the next completely new mode on, no OpenGL version is made; on an OpenGL run (chosen or
  fallback) the mode is skipped in rotation and greyed in Settings and the Studio with its reason.
- The next mode (Reactive Liquid / Audio Melt Pool) is expected to generate its geometry, and texture effects where
  needed, with mesh shaders (N6.7).
- Still some way off.
- Expanded Visualizer continues meanwhile (item 3; plan 01, whose section 0 holds the phase ladder and the 4K budgets).

**Open work**

- [ ] Oscilloscope legibility (operator, 21 Nov; after the flip, with the other mode tweaks): a setting that slows
  the trace's apparent noise while it stays reactive and busy. Today every preset moves so fast the trace reads as
  static to the eye. Research first: which motion carries the speed (sample window, refresh of the trace, jitter
  from noise), and how to slow what the eye sees without lagging the reaction. For example, temporal smoothing of the
  displayed trace shape against the reaction envelope, or persistence. Judge it with the music-response traces and
  live rendered motion, never twitch.
- [ ] Side defect (the translator's audit, 12 Dec, pre-existing): the Studio drops an unavailable control where
  Settings shows it disabled with its reason, which breaks "fade, never vanish". Today these are Extruded
  Spectrum's three cast-shadow controls (`EXTRUDED_CAST_SHADOW_AVAILABLE = False`); `spec_properties`
  (`ui/studio/schema.py`) applies the same rule to every mode. Fix: `StudioProperty` gains an enabled state with its
  tooltip reason, the row renders dimmed, and `tests/test_studio_spec_translator.py` asserts presence and disabled,
  not absence.
- [ ] Studio camera saving has two buttons (operator, 28 Nov, later work): "I think there is duplication in save
  camera. The save camera button works well but there is a second button that claims to be involved with saving a
  camera (And tick mark glyph I think?) which is either useless or poorly explained." The second is the toolbar's
  tick, `keepViewButton` ("Keep View", `StudioShell.qml` near line 3046, `controller.keep_view`). It commits the
  previewed lens (FOV) as an undoable edit, and the orbit only when the store's camera policy allows; dolly and pan
  stay previews. Save Camera (`saveCameraButton`, `controller.saveCamera`) writes the preset's starting camera.
  Decide one model: either fold Keep View into Save Camera, or give it a name and tooltip that say what it keeps and
  how that differs. Then check every orbiting mode's round trip (`test_framed_camera_home_round_trip.py`).

#### The QoL round (operator, 23 Nov; placed before the new modes 29 Nov, section 1's Order step 11)

**Context**

- A substantial round of product QoL improvements from the remaining current-plan defects and operator priorities.
  M4 and Theme Studio follow it as section 1's step 14 (operator, 11 Dec).

**Checklist**

- [ ] **Overlay control glyphs (operator, 11 Dec; design `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`, decisions
      6-8).**
  - The glyphs: four borderless text glyphs top right, Minimize, Pause (Resume while paused), the Settings cog and
    Exit (X), each with a tooltip and acting through the one pause owner (step 13). Resume is `PauseOwner.manual_resume`
    (13.6, landed): user and auto reasons only, never the Settings pause (pause design decision 11).
  - The look: the thematic font, 60 % opacity, about 30 px at 4K scaled with resolution.
  - The fade: very gentle in as the cursor approaches the corner, very gentle out as it leaves, through a passive
    hover region with no timer.
  - Where: every state that draws the compositor. Reachable only where the cursor does not exit the saver
    (interaction or Ctrl mode, a Settings session).
  - The layer: hosted like the OSD (outside the Expanded cover), at z 260 above PAUSED and below the Context Menu.
  - Theme roles from the start: `overlay.control.glyph` and `overlay.control.button` in the Widget Theme spec,
    defaulting to today's look.
  - Background-aware colour last and optional (once per image on the decode path; omitted if it costs anything
    recurring).

- [ ] Extruded Bubble's existing presets as whole scenes (operator, 8 Dec: "Yes for the box but their default positions
  must not lose fidelity/activity/busyness"): each curated EB preset is checked from the default view, the four sides,
  above, below and a travelled position against `Extruded_Bubble/Target.md` section 8's whole-scene rule, and the ones
  whose lighting or bubble bands are hyper-focused on the default view get their gaps filled. The default view must
  not lose fidelity, activity or busyness: its stills and a 10 s WebP before and after, side by side at full resolution
  (density, motion, light and shafts at least as rich), judged by the lead; a preset whose gaps cannot be filled
  without that loss stays as it is, with the record. Authored through the spec's controls and
  `tools/visualizer_preset_author.py`, never a test on preset values.
#### QoL round, accepted suggestions (operator, 29 Nov; from `Docs/QoLSuggestions.md`):

**Context**

- Settings control alignment rule (landed 5 Dec): every combo box and spin box sits left-aligned in its row like the
  other controls, and each combo box is as wide as its longest item plus a small style padding, never clipped and
  never oversized. One rule in the shared styled controls, not per tab; check every tab and the Studio at 100 % and
  150 % DPI on full-resolution crops.
- Reference: `tools/settings_border_experiment.py --controls` reruns the Settings capture (evidence
  `.artifacts/evidence/settings/control_alignment/`); tests `tests/test_control_alignment.py`,
  `tests/test_spin_columns.py`, `tests/test_studio_control_alignment.py`.

- Dispatch gate (lead, 4 Dec): runs are the offscreen capture tool (seconds per page, stills only, no visible
  window) and the focused tests a grep of the changed shared-control names finds. Later use: the tool gains a
  page argument if it lacks one, so the same command is the before/after for any later control change. Cannot
  judge: the Studio (QML) from the QWidget dialog capture (its own offscreen recipe, or reported as not covered),
  and a popup's own width (a combo's list). Everyday check: the capture at 100 % and 150 %. Debt guard: one rule
  in the shared styled controls, no per-tab width constants, no minimum widths pinned in tests, no layout change
  to rows or labels. Pre-mortem: "width from the longest item" computed once at build time is wrong for combos
  filled later (fonts, monitors, presets), so the rule must follow the model, without a timer or a poll.

- Backdrop rule (operator, 5 Dec): "Varied backgrounds for tests should use one of my wallpapers or two for light and
  dark, this is the same request made about the visualizer recording tool". Captures use a dark and a bright
  PERSONALSET wallpaper (`Usu_Underwater_Lab_1440p.png`, `656207.jpg`; `--wallpapers` names others). Every later
  capture, probe and brief that needs a backdrop uses those wallpapers, never a generated pattern.
- Proof rule for material previews (operator, 5 Dec): "Material previews should always have a varied background to
  judge value properly." Before/after captures sit over a varied backdrop (several hues and light and dark regions
  behind the window), never a flat colour, on at least one light and one dark theme; text contrast on the cards and
  controls is measured before and after so legibility is shown, not asserted.
- Studio material density (operator, 5 Dec: "make the materialed areas about 30% less dense in material."): one
  source, `MATERIAL_DENSITY = 0.70` in `ui/studio/theme.py`, for cards, controls, toolbar and title bar; the window
  surface and opaque themes are untouched and the readable-alpha checks still run after it, so a theme whose text
  needs a denser card keeps it. The cards, controls and header zone stay the most legible surfaces of the window.
  Baseline: lowest text contrast 5.9 over white, black, red and blue backdrops on a light and a dark theme;
  `.artifacts/evidence/studio/material_density/`; `tools/studio_material_capture.py` reruns it offscreen.
- Studio test rules: a change to a Studio commit route runs the Studio drag, lifecycle and view files before merge,
  not only the new route's own tests. A run brief for the Studio test set must say the tests keep their own windows
  off screen and the environment is not to be changed (Qt's offscreen platform puts the native path on the software
  renderer and fails hundreds of tests that pass normally). The sphere test needs the compiled core, so it is checked
  in the main checkout, not a worktree. Baseline of 5 Dec: the whole Studio set, each of the 59 files in its own
  process, 1201 tests pass and every process exits.

**Open work**

- [ ] Left over: the shadow-spin rows keep a fixed 220 px (`_SHADOW_SPIN_CONTROL_WIDTH`,
  `ui/tabs/widgets_tab_defaults.py`), a per-tab constant the rule skips; a column is not re-measured when a
  spin box's range or suffix changes without a style pass; popup list widths and the onboarding pages were
  not judged; the Font combo follows the rule as written (as wide as its longest family name).

- [ ] Lead's look at the real Studio over both wallpapers with the next real-dialog check (decided 5 Dec under the
  operator's "gate/verify only when absolutely neccessery"): 0.70 stands, it is the about 30 percent the operator
  asked for; the lead moves the one number only if a card stops reading as material.

- [ ] Studio leftovers, unfixed or unchecked: in the light-theme capture the "Preparing the production scene" chip is
  dark text on a dark chip (seen offscreen only); the colour hex input (76 px), brush panel and some chips keep fixed
  widths; the visible-window path on a real exit was not checked (same shell code as the tested route).

- [ ] **Layout → Context Menu pill (operator, 4 Dec; QoL):** add a
  `Context Menu` pill to the existing Layout tab/pill registry, never a parallel navigation/state owner. It edits a
  canonical ordered set of stable context-menu row IDs with circular checkboxes so users can slim the menu down or
  bulk it back up; migration/defaults reproduce today's menu exactly. Separators collapse around hidden sections,
  no empty submenu remains, and disabling a row means no hidden action/hit target remains. The setting changes only
  menu composition, not the action owners, admission rules or display-generation routing.
  - [ ] Put a live preview beside the controls where the available width permits. Build the preview from the **same
    immutable `QuickContextMenuEntry` descriptors / production composition function** used by
    `QuickContextMenuModel`, with a preview action sink, rather than copying labels or inventing a mock menu model.
    It updates immediately as combinations change, demonstrates separator/submenu collapse and remains inert.
  - [ ] A **Pause** row (operator, 12 Dec): it toggles the `user` reason and reads Resume while a user or auto pause
    holds; resuming uses `PauseOwner.manual_resume` (13.6, landed), never clearing the Settings pause (pause design
    decision 11).
  - [ ] Add **Select Preset** and **Select Layout Slot** as new production dropdown/submenu rows and include them in
    the configurable list by default. `Select Preset` reads the current Visualizer/preset catalogue through its
    existing mutable preset owner and capability/current-mode guards; it never pins shipped preset names/counts in
    tests. `Select Layout Slot` routes through the existing layout/CUSTOM slot owner and profile/display guards; it
    never writes layout files directly. Both use the same retained-menu lazy publication, generation/admission,
    pointer/hover corridor, unavailable/disabled-state and action-dispatch protections as the existing Change
    Transition/Change Visualizer dropdowns. No second selector controller.
  - [ ] Inventory the present menu first (Images, transition/Visualizer choice, Settings, layout edit/save/cancel/
    reset, dimming, Interaction Mode, Exit) so configuration cannot create duplicates. **Optional candidates require
    a later operator choice before admission**: only propose functions that already have a canonical action owner,
    such as Pause/Resume slideshow, a fullscreen-Visualizer/Now-Playing visibility shortcut, or source selection if
    those authorities are cleanly reusable. The two rows above are the only new actions pre-approved here.
  - [ ] Proof: default composition is descriptor-for-descriptor today's menu plus the two approved new selectors; a
    handful of representative subsets plus all-off and all-on give stable ordering and separator collapse; preview
    descriptors equal production descriptors; hidden menus still rebuild lazily only on next open while an open menu
    updates immediately; profile/capability/generation guards refuse stale or unavailable selector actions; no-op
    Settings changes move no revision after step 7; repeated open/change/close creates no recurring model/timer work.
    Use synthetic test-owned presets/layout slots, never mutable operator content as a regression fixture.
- [ ] **Visualizer Capture Studio uses a real SRPSS wallpaper (operator, 4 Dec; QoL):** replace the stock/black
  background of `tools/visualizer_capture_studio.py` / `visualizer_capture_core.py` evidence with the repo-owned
  `Usu_Underwater_Lab_1440p.png` by default (the Backdrop rule above), never a runtime dependency on the `PERSONALSET`
  folder under the operator's Documents. Feed it through the product wallpaper fit/crop path where practical, keep an
  explicit caller override, and fail with an actionable message (or add one deliberate repo reference copy) if the asset
  is absent, never a silent black. It is evidence presentation, not a pixel golden.

- [ ] Bubble: outline thickness for the big and the small bubbles, each with a scaling control, in Bubble's Settings
  and Studio (today only Outline Colour exists; the 22 Nov +0.25 px tweak is fixed in code).
- [ ] Guided Setup: the Ready summary lists the Borderless choice beside the other choices.
- [ ] Guided Setup: the step label "Interaction" names both choices on its page (for example "Interaction and
  Borders").
- [ ] Release the published Widget theme catalogue after close if its remaining readers permit it. The Settings
  session compares effective active colours/material and no longer retains or compares the catalogue. Trace the
  selection/onboarding readers before changing the global lifetime; preserve the active theme and avoid rescans.
- [ ] Unproven: a reader of the published Settings theme catalogue after the dialog is destroyed
  (`ui/onboarding/selection_pages.py`, `rederive_active_themes` in `ui/settings_theme_selection.py`) sees only the
  built-in and the active theme. Confirm each such reader publishes its own catalogue first or cannot run then; a
  revert must never run after the dialog is destroyed.

## 1B. Operator defects and requests (11 Nov; backlog under section 1's Order, in this internal order)

- Order: the Edit/exit defects, the Studio work, the fullscreen overlay contract, window material and corners, presets
  last.
- Every fix reproduces its failure first; the lead judges visual items on rendered pixels and audits each branch
  against the pre-fix code before merging.
- **Nothing in this section waits on the operator** (operator, 11 Nov: checks are the lead's work; a remaining
  question without a simple test is a Watchlist item, never an open phase).
- What needs the real product on real hardware is proven by the lead's harnesses in 1B.14.

### 1B.1 Edit edits the display it was entered on (contract: plan 01 M3c)

- [ ] Side defect (unreproduced): in an ordinary global Edit, closing the Visualizer and then switching mode makes
  `activate_edit_visualizer_profile` return False (`rendering/quick/custom_layout_owner.py`, the `visible is None`
  branch), which looks like a forced runtime reload. Reproduce in a test or rule out.

### 1B.2 Cursor keeps its changed shape after exit until a click (R-183; proof in 1B.14)

- The harness reproduced the stuck shape only with Qt's pointer tracking cleared artificially: the real exit path is
  unproven. Proof in 1B.14 (R-183).

- [ ] Side defect: when a hovered QML item is destroyed or left, the saver window can keep the hand or arrow
  instead of the Halo until the Halo next re-applies it.

### 1B.5 Neon Lake: all visible land is brush-editable

- Contract: `Docs/Reference/Neon_Lake_Basin.md`.

- [ ] Distance-based mesh density was not built (the mesh does not know the eye, and a camera-dependent mesh
  would rebuild and pop): no render shows whether the smallest brush aliases on far land seen up close; render
  it once, and only then decide whether anything is owed.

### 1B.6 Neon Lake: smooth land reaction, Growth and Indents

- Contract and measurements: `Docs/Reference/Neon_Lake_Basin.md`. The lead decides when the reactivity is good enough
  (operator, 11 Nov).

- [ ] Side defect: `tools/visualizer_replay/waveform_music_response.py:63` silently skips recordings without PCM
  (heavy1, quiet_intro*, balanced*) and the report drops those songs without saying so: name them in the report.

### 1B.7 Fullscreen Now Playing: one geometry contract with the Media widget (plan 01 M3c)

- Contract: plan 01 M3c (what stays overlay-specific, with its reason); the old artwork-factor bridge is in
  `Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] The safe-area edge guides are no longer drawn in Fullscreen Edit (as in ordinary Edit); confirm that is
  wanted or restore them through the ordinary guide owner.
- [ ] Evidence gap: no side-by-side render of the Media widget's own Edit beside Fullscreen Edit (it needs an
  off-screen harness that drives ordinary Edit on a Media card); build it beside
  `tools/expanded_visualizer_evidence.py`.
- [ ] **Now Playing app-mixer volume child (operator, 18 Nov; new request supersedes only the old "no volume rail" HUD
  design, not the OSD):** add a separate, independently editable volume child inside fullscreen Now Playing using the
  Media widget's existing volume child presentation, application-mixer volume authority, semantic colours and material
  surface. **The Volume OSD controls system volume; this new rail controls application mixer volume.** Never
  substitute one value/endpoint for the other, add a second volume owner/poller, or display a fabricated app level
  when the existing Media model cannot provide one.
  - [ ] Default placement follows Now Playing's artwork side: just **left of the artwork** when artwork is on the
    left, and just **right of the artwork** when artwork is on the right; orientation changes and Now Playing
    movement/resize move the authored default together. The rail remains its own adjustable/movable child under the
    existing Fullscreen Edit child-geometry, containment, guides, Undo, Save/Cancel and profile persistence rules;
    respect explicit child offsets rather than re-snapping them on every layout change.
  - [ ] Inherit the working Media volume child's tint, opacity/material, border and shadow semantics; verify surface
    rendering on bright/dark fullscreen Visualizers without demanding continuous Visualizer captures. Keep system OSD
    priority and separate OSD geometry unchanged. Test both alignment sides, missing app-volume capability, edit round
    trips, multiple displays/DPR and ordinary Media parity. Detail belongs to plan 01 M3c's existing Now Playing child
    contract, not a second fullscreen editor or a new native-core workstream.

### 1B.8 Light themes are practically opaque in the saver (M3 waits behind the native core)

#### Material track

**Context**

- Material track (operator, 11 Nov: proper transparency on light themes, no inset while keeping the material on all
  themes, border materials). One agent, one shader, in this order, each its own reviewed checkpoint.
- Contract: `Docs/Architecture/Card_Surface_Materials.md` ("M1 dark-ink rule"; it also holds M1, M2, M2b and the 12
  Nov follow-ups with their evidence folders).

**Open work**

- [ ] **Fullscreen Now Playing vs Context Menu underlays (operator, 19 Nov):** the shared wallpaper/dimming material
  backdrop cannot represent the foreground of an active fullscreen Visualizer. The ordinary Media Control Bar's theme
  material is accepted and must not regress. **Now Playing is resolved independently:** its optional card and its
  shared transport bar use semantic **Normal** colour fills with alpha blending directly over the live Visualizer,
  never false material sampling. Visualizers → Fullscreen Mode → Now Playing has independent **Media Bar Fill
  Opacity** and **Card Fill Opacity** adjustments (-1..+1, zero = the currently resolved Normal widget-card alpha);
  those controls affect fills only, leaving outline, separators, glyphs, text, artwork, shadow and timing unchanged.
  Ordinary Media still uses its own independent material and opacity Style Overrides, including the
  volume-track-inspired treatment. Validate fullscreen card on/off by bright/dark once, with the original OSD priority
  unchanged; no extra shader/capture or new Media controller.
  - [ ] **Seekbar track and progress-fill surface investigation (do not dismiss):** inspect the ordinary Media seekbar
    and fullscreen Now Playing seekbar separately for their semantic RGBA fill, alpha/composition and existing
    material-source availability. Compare a subtle inherited material where the true underlay is available with
    semantic Normal translucency where it is not; preserve separate track/fill roles, progress legibility, scrubbing
    hit targets and controls. Decide by screenshots and GPU timing rather than dismissing thin geometry or requiring a
    new blur pass.

- [ ] Each step: `.qsb` regenerated, the SURFACE block kept identical across its three shader files, one focused
  GPU before/after, lead pixel review on the operator's two wallpapers.

#### M4 Unified Appearance Theme

- [ ] **M4 Unified Appearance Theme (operator, 16 and 23 Nov):** independent current-product QoL, after 1B.8 M3 / 1.7b
  material-border rendering and its proof. Consolidate the separately selected
  Settings and Widget themes into ONE typed, versioned Appearance Theme, one chosen ID and one global selector. Keep
  separate actual native Settings-HWND and Qt Quick rendering projections. Current linked pairs and mirror generation
  are transitional, not the desired permanent architecture.
  - [ ] Shared semantic roles with independently authored Settings / Widget scopes: surface
    colour/material, **surface transparency bias** (neutral 0), border-surface colour/material, **border transparency
    bias** (neutral 0), **border thickness** and **four-corner curvature** (correct concentric inner edge), plus
    typography/contrast. The skinning system does not own these global renderers. Neutral user Style Overrides inherit
    the authored theme value; nonzero user biases are relative adjustments applied once.
  - [ ] Retire roles left unused by the 22 Nov tile unification (System Stats' `metric_surface_color` and its theme
    role;
    tiles now take `tile_wash`) when the themes are regenerated here.
  - [ ] Borderless on the one unified theme page (operator, 28 Nov): today it sits on only one of the two theme pages;
    it belongs on both, so it lands here when the unification leaves a single page.
    Named by the operator on 4 Dec: the unified page carries two buttons, "Borderless Settings" and "Borderless
    Widgets", each a two-line label in one button (the treatment built with the Borderless Settings box in section 1).
  - [ ] **Bordered and borderless as theme semantics (operator, 11 Dec).**
    - A theme declares its preferred presentation, bordered or borderless, for Settings and for widgets.
    - Borderless Settings and Borderless Widgets stay as the user's overrides, each with three states: Theme,
      Bordered, Borderless.
    - The user's Borderless has the highest precedence, as today (`with_borderless` after family resolution,
      `rendering/quick/widgets/theme_projection.py:34-77`; `core/settings/surface_borders.py`).
    - Every built-in theme declares bordered, so the default look does not change, and an existing user's stored
      choice maps to its explicit state.
    - This replaces `Docs/Architecture/Settings_Theme_Architecture.md` line 71's rule that Settings borderless is
      separate from theme identity.
  - [ ] **Style Overrides move** from Widgets > General (`ui/tabs/widgets_tab_defaults.py:641-1046`) to the Themes
    page's second pill, beside the other overrides (operator, 11 Dec). `Spec.md` ("Style Overrides") and
    `Card_Surface_Materials.md` follow.
  - [ ] **Guided Setup's Borderless step gets a third choice, "Let My Theme Decide", with no preview** (operator, 11
    Dec). The two existing choices keep their stills (`ui/onboarding/basic_pages.py:439-514`,
    `Docs/Reference/Guided_Setup.md` lines 51-55). The Ready summary and step label boxes in the QoL list name three
    choices once this lands.
  - [ ] The overlay roles seeded in the QoL round (`overlay.control.*`, `overlay.paused`) move into the unified theme
    with the other roles; their defaults stay today's look.
  - [ ] **Semantic completeness alongside unification (operator, 18 Nov):** use the [static source
    inventory](Docs/Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md) to review fixed colours, alpha, tint and
    independent Settings/widget/fullscreen surfaces, then give missing eligible elements typed roles **where the
    element genuinely has an authored surface/ink purpose**, especially the Media Control Bar (distinct from the Media
    card), volume child, branded headers, seekbar track/fill and overlay controls. Seed every new role with the
    **effective visual value the element renders today**, including existing style overrides, so the default unified
    theme is visually unchanged unless the operator explicitly requests a change. Preserve fullscreen Now Playing’s
    two fill-opacity biases as neutral-zero adjustments on the resolved Normal semantic alpha, not new standalone
    colour authority or preset metadata. Preserve shared renderer/semantic ownership and per-element
    inheritance/Normal overrides; avoid indiscriminate material passes for decorative lines, tiny fills or
    already-correct surfaces. Prove baseline parity with before/after pixels before re-authoring aesthetics.
  - [ ] **Media application-volume child border thickness becomes semantic at M4 (operator, 19 Nov):** introduce an
    authored, typed `media.volume.outline.width` thickness role shared by both the vertical track and its filled-level
    outline, and use the current **2.5 logical px** as the unified-theme baseline. The Widgets → Media → Volume
    Control **Outline Width** setting, added before M4, must then become an explicit override of that role; an
    untouched/default value must inherit the theme instead of freezing all users at 2.5 px. Preserve non-default
    user-authored widths across migration, including zero (intentional no outline). Keep the material-border 20% alpha
    adjustment and the single-stroke clipping behavior independent of thickness. Confirm round-trip, theme
    switch/reset, DPI scaling, both alignment sides, Normal/material states and no new renderer or capture.
  - [ ] **Hierarchical sub-semantics (operator, 20 Nov), if architecture and cost allow.** Each role (for example
    border: colour, thickness, surface) has an overarching semantic, and each element (a widget's border, the volume
    child's outline) may carry an optional sub-semantic that takes authority for that element when provided.
    - [ ] Design check first: resolve the hierarchy once, at theme load and on change, into flat per-element values,
      so drawing reads one value with no per-frame lookup chain. Record the cost (zero recurring work) and the
      precedence: element sub-semantic, then role semantic, then theme default, then user Style Override where exposed.
    - [ ] Defaults: no sub-semantic is authored where today's look comes from the role. Where an element differs today,
      its sub-semantic reproduces that, so the regenerated themes render as now (pixel comparison per theme).
  - [ ] **Theme-authored legibility guard per eligible surface:** evaluate a typed semantic on/off (and inheritance
    precedence) for the guard/legibility panel, resolving theme default -> user Style Override if that component
    exposes one -> material child, with no duplicate shader or capture. Defaults mirror **current effective
    per-component states**: the ordinary Media card keeps its guard; the volume child and Media Control Bar do not
    have theirs restored by accident. Do not apply a global switch that disables guards on unrelated cards or
    sacrifices necessary contrast; prove light/dark/bright-scene ink accessibility and independently configurable
    card/child guards.
  - [ ] Regenerate curated themes semantically into the new format; preserving old bundled .srtheme/.srwtheme pairs
    byte-for-byte is not required. Retire the duplicate catalogues/mirror sync after accepted projection. Convert
    user-authored themes and Custom values in a bounded one-time importer where possible; otherwise back up the
    originals and report a safe fallback. No silent deletion of personal files. Author the colour fixes in the same pass
    (theme authoring, no solver change): the accents whose corrected text ink collapses toward the card text (Royal
    Orchard most, #3e4f2c to #97a08d with 48 % of its colour kept, and Smoke Quartz; Slate Lavender, Tungsten Blues,
    Lantern Grove and Riviera Dusk keep 61-70 %;
    `.artifacts/evidence/materials/20261111_m2b/ink_rule/accent_collapse_candidates_3x.png`), the accent as a graphic
    under 3:1 on eight dark themes (Royal Orchard 1.44, Tungsten Blues 2.27, Lantern Grove 2.32, Slate Lavender 2.35,
    Smoke Quartz 2.59, Riviera Dusk 2.67, Forest Rose 2.89, Nordic Signal 2.89), and the raw linked Widget Theme roles
    that fail `tools/theme_legibility.py` (especially widget.accent on widget.panel and header surfaces; its report
    keeps the failing roles, because runtime ink correction does not make a raw mirror export pass).
  - [ ] Prove dark/light/material themes, Settings, Context Menu, Media and ordinary widgets; neutral and non-neutral
    surface/border bias, border width/curves, flat/material fallback, DPR 100 and 150%, real bright/dark
    backgrounds, hot selection, legibility and no extra underlay capture. The M3 material-border pass and native
    corner constraints remain independent renderer contracts.

#### Theme Studio

- [ ] **Theme Studio (operator, 21 and 23 Nov):** independent current-product theme authoring,
  after the native core work, the flip (NF), its follow-ups and M4. One
  visual editor for the
  unified Appearance Theme at the quality of the Visualizer Studios: live rendered previews of real Settings, ordinary
  widgets, Media, the Context Menu and fullscreen overlays on light and dark backdrops at real DPR; edits of every
  semantic role and sub-semantic (colours, materials, face and border transparency bias, border thickness, curvature,
  typography, legibility guard) with an inheritance inspector, one-click revert, undo and redo, Save and Cancel, and
  export and import through the production theme loader. It renders through the production theme renderer (no second
  renderer, no per-frame theme parsing) and edits current-product appearance only.

#### Live settings (L0 to L7)

- Closed 7 Dec. Owners: target design `Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md`; as built,
  route inventory, evidence and every closed box `Docs/Future_Work/Live_Settings_L2_Readiness.md`; supported behaviour
  `Docs/Contracts.md`. Standing rulings: no second Settings store, lifecycle owner, fade manager or recurring observer;
  live edits update or retarget retained owners; escalate only after a demonstrated local failure, with a logged
  reason; the frozen-heap GC policy stays as built (thaw before the retirements, one collection, freeze after the exit
  reveal). Its native checks are in 1B.14's D1 session, its frozen-build check in section 5's release gate.

### 1B.9 Settings and Studio window corners bleed (continues 1.9)

**Context**

- Measurements, rejected alternatives and the residue no layered window can remove:
  `Docs/Architecture/Settings_Theme_Architecture.md` (native corners).

- [ ] Studio's outer corners to match the visible Settings improvement: UI-1 of
  `Docs/Future_Work/Studio_Corners_Card_Rim_and_Visualizer_Rotate_2026-11-09.md` (its live checklist).
  Do it with this section's corner work, as one owner.

- [ ] Side defect: the Studio window shows only blur (no title bar or content) in native captures by
  `tools/settings_native_corners.py --window studio`; find whether it is the capture setup or the Studio.
- [ ] The lead decides whether `tools/settings_native_corners.py --qt-scale-factor` (it sets Qt's `QT_SCALE_FACTOR`
  inside the tool process to emulate 100% and 200%) stands as a tool-only use under the no-environment-variables rule.
- [ ] Window border material: the border ring takes 1.7b's border-material treatment (one rule for cards and
  windows), inside the +2 px budget (unused: the border stays 4 px).

### 1B.10 Presets (low priority, when nothing more significant waits; the lead judges the pixels)

**Context**

- Every preset must read as unique and visually impressive; the agent may ask the lead for a feature or architecture a
  better look needs, if it is not wasteful.
- Order: Spectrum, then Extruded Bubble, then Neon Lake; the agent reports after each mode for the lead's pixel review.
- Presets are authored, mutable and exchangeable: this item describes looks, and nothing here or anywhere names, counts
  or pins them.
- The operator's taste for Spectrum (11 Nov, on five of round 1: "are all ghastly ugly"): wide glossy, chrome, capsule,
  grid-on-block and dark-fill looks fail; fine luminous gradients pass; fewer good presets beat a full slot count.
- The Spectrum features and the Bar Gap control are in `Docs/Reference/Visualizer_Reference.md`.
- Every 3D look (operator, 14 Nov): never a near-lens blob (a defocused shell or bubble in front of the camera); the
  lead rejects any still or showcase frame that shows one.

- [ ] Defect: growing a painted Neon Lake grid shifts the picture 0.055-0.11 of a level on average (allowance
  0.02); `tests/test_neon_terrain_growth.py` holds it as an expected failure. Cause not found (tile alignment,
  edge clipping and mound position ruled out). Root-cause it, with the far-land Water trench below if related.
- [ ] Defect: a river painted with the Water brush in Neon Lake's far land draws as a straight-walled trench, not
  along its path (reproduction: `render_neon_evidence.py stills --preset 1 --look
  .artifacts/evidence/visualizers/shockwave_grid/presets/20261114_round1/side_defect_far_water_trench/look_river.json`).
- [ ] Side defect: Rim Glow measures distance to the square edge (`spectrum.frag:783-785`), so it facets at
  rounded tops.

### 1B.10a Extruded Bubble stream and particle response (after the native port)

- [ ] **Investigate the remaining weak speed swing after N5.6** (operator, 23 Nov). Isolate the visible
  population first. Compare the global stream and shell transport with bead chains, wake fizz, snow
  and ambient specks on the same recorded passage. Measure each active layer's velocity through quiet and
  loud input against its own transport owner, then repair the layer that misses the intended swing.
  - [Log bundle](logs/evidence_chest/logs8acd9d88e9.zip) records the 22:46 Studio edits and preset save.
    Its Studio and timing logs establish the control path. The visible layer and achieved velocity remain
    unmeasured. [R-251](Docs/Historical_Bugs/R-251_Extruded_Bubble_Stream_Speed_Range_Was_Attenuated.md) covers
    the narrower global-stream endpoint repair.
- [ ] **Finish the Studio motion controls after N5.6.**
  - [ ] Replace Studio's separate Stream Speed (Quiet) and Stream Speed (Peak) controls with one range
    slider on the existing range setting. Keep authored values, with no endpoint pinning.
  - [ ] Add the Motion section for Stream Speed, Drift and, if it belongs there, Path through the
    existing settings spec owner.
  - [ ] Add separate Particle Reactivity and Microbubble Reactivity range sliders to Motion, with
    quiet-to-loud endpoints for each layer. Bind them to the existing settings spec and each
    layer's transport owner. These controls are a separate post-port deliverable from the
    speed-swing investigation.

### 1B.14 Lead verification runs (operator, 11 Nov: "why can you not make tests that exercise these?")

**Context**

- Tools: `--only-display <index>` (RUN only, fails closed) and `tools/d1_run.py` (the real saver on one display,
  bounded, frames read back from the saver's own window and from the desktop, crops, logs; refuses the primary display;
  `--help` holds the recipes); both in `Docs/Reference/Harness_Index.md`.
- Permissions (operator, 11 Nov): bounded runs on Display 1 are the lead's; Display 0 is rare (the lead only, through
  `--allow-primary`, never in a test, recipe or automated run; agents never take it); builds run only through GitHub's
  workflows.
- Agents build harnesses and prove them hidden; each visible run is short, bounded, fails closed and tears down.
- Every check in this plan that needs a visible native window, Display 1 or the real product is a box here; visible
  runs wait for the existing hold (section 0) to lift, and none holds a step open.

D1 session (the lead's: bounded, Display 1, recorded music, the operator's wallpapers):

- [ ] Cursor after exit (R-183) with `tools/cursor_exit_observer.py`: key, click, mouse-move, link click (browser launch
  stubbed), Settings and Dashboard exits, the pointer placed over the saver on D1 for the run and put back after; a
  verdict per path. Then R-183 is accepted, or the failing path is fixed at the retire owner and re-run.
- [ ] Held-right pan: real pointer capture on a foreground window (press, drag, release; a click still opens the menu on
  release; focus loss mid-pan releases the capture).
- [ ] Expanded Visualizer: expand, collapse, the fullscreen arrows offered for the real arrangement, the move toward D1
  from a hidden D0-side owner where that can be driven without showing anything on D0; the expanded card's inset
  (operator, 7 Nov: "Don't reach nearly close enough to the screen borders") and the ordinary widgets and their shadows
  fading out with it (operator: "Don't really hide/disable the widgets underneath"). What truly needs both displays
  visible is listed in the report, not assumed.
- [ ] Now Playing, drag and hover driven by messages: Show On Hover (`now_playing.hover_reveal`) and its parts as the
  block's children in Fullscreen Edit (`now_playing.child_geometry`): the child lock, a part drag and the hover
  re-fade.
- [ ] Settings and Studio windows: corner drag and resize from each corner by messages (the alpha-1 corner pixels keep
  input); the Studio's corners captured natively; the themed scrollbars (every Settings tab's scroll area, the theme
  and Sources lists, the Studio's QML bars; the Sources and Themes lists showed unthemed black native bars in
  off-screen renders) on a real Windows 11 hover; the theme filter's popup and autocomplete (theme them through
  `shared_styles` if they are native bars there); native popup composition (DWM shadow, material), the opaque
  no-material body, the Studio chrome cast over both wallpapers and the Revert confirmation over a running display.
- [ ] The paused saver's windows (R-279, the taskbar button): Settings and a Studio opened from the paused saver come
  over the displays and each shows a taskbar button with the SRPSS icon; the displays show none.
- [ ] Live Settings natively: the opening before the first reveal (lifetime, freeze); live Style Overrides and theme
  changes reach the Visualizer and Context Menu material in the current display generation
  (`_configure_quick_auxiliary`), the global opacity override included.
- [ ] Mode switches: on the engine worker no ghost of the outgoing mode after its fade-out (R-184: Sphere, Extruded
  Spectrum, Waveform Ribbon); inside Edit after the small card's arrow move, Extruded Spectrum (or Sphere) fades in on
  the card (R-280).
- [ ] Rotate: one mode per family (a bar mode, a ring or curve mode, a 3D mode) in ordinary and fullscreen Edit; the
  rectangle/quarter-turn glyph against Reset Camera as zoomed crops; the Studio's Rotate control per family, upright
  handle labels and the rotated brush/drag feel (the drag lands where the pointer is).
- [ ] Fullscreen overlays: Media Bar and Floating Glyphs styles, long metadata fitting, multiline Edit boxes and the
  optional album with Save/Cancel; the Reset Camera glyph's coloured edge fringes seen in off-screen crops (paint it as
  a path like the arrows if they show); R-221, Fullscreen Hide Borders with pixel shift stepping, and whether the
  operator's lavender edge colour came from the shift.
- [ ] Widgets: Achievement Pulse child placement with `--geo` after Settings/fullscreen return (replaying the saved
  payload on Edit entry must not change the canvas; disabled provider fields must not count as painted capsule rows);
  Gmail and Reddit column gestures by messages (top grips reorder; solid-span endpoints change start/width and
  truncation); the volume child's drop shadow with a copy of the operator's profile, a 4x crop of the volume bar
  (R-187); the RSS Pools marks with real stored health after a real fetch.
- [ ] Materials: the supplied widget material screenshots beside current cards on both wallpapers (the good
  Glass/Frosted volume surfaces, Glass inset/distortion, Studio panels/tabs/headers/wells), the inner rim, transport,
  mute and volume, dark and light palettes and the linked material choice; Settings Opacity Adjust and Widget Opacity
  Adjust in Style Overrides (-1..1, neutral 0); live Studio material switching, snap and resize.
- [ ] Studio, driven by messages: the shared semantic material on panels, workspace tabs, section headers, tools and
  instrument wells; native snap/resize/maximise; light-theme shadows; the drag feel with `tools/studio_drag_profile.py`
  (per move on the 0.07 ms scale of `Docs/Reference/Visualizer_Studio.md` "Drags are batched"); orbit, then drag
  sliders (the view stays); close by every path (one clean change to Settings, no swap); a slider drag holds through a
  vertical wobble on every mode; the no-automatic-Custom prompt's wording and buttons over a real Studio; the terrain
  brush (strokes posted by messages).
- [ ] First reveal on the worker, one heavy mode, without load: the time from activation to the first drawn frame.

Other lead runs:

- [ ] Frozen build: `tools/github_remote_build.py` on the pushed commit (the lead's standing permission).
  - [ ] From the artifact: the engine worker's import closure is QtCore only and the image worker's Qt
    dependencies are the expected ones (the oracle of `tests/test_visualizer_engine_import_weight.py`, run
    against the frozen manifest); icons unchanged.
  - [ ] The frozen product on D1 with diagnostic flags: worker memory flat across a Settings round trip; the
    first Neon Lake activation logs a cold link or a cache hit and never an activation-failure reload; the
    second run a cache hit.
  - [ ] In the same frozen run: saves work, and a Studio opens (the 6 Nov "QtQuick.Controls.Basic is not
    installed" fix; contract `Spec.md`, frozen QML package contract;
    `test_every_shipped_qml_import_survives_the_frozen_prune`).
- [ ] Real audio endpoints: a test that opens real WASAPI loopback in the engine worker and drives the product's own
  device-change path with one default-device change to the other endpoint (the notification delivered with its real id;
  no system setting changed) and capture resuming on it; it skips cleanly with a stated reason where the machine has no
  second endpoint.
- [ ] `tools/d1_run.py` hands `screen.grabWindow(0)`, a `QPixmap`, to its writer thread (`_write_frame`; 12 Nov night
  audit, low 1). It works only because Windows' platform reports threaded pixmaps: convert with `.toImage()` on the
  GUI thread (one frame's copy) so the tool does not depend on it.

### 1B.16 Tooling (Docs/Reference/Tooling.md)

**Context**

- Reference: `verify_compile.py` and `.github/tools/linux_smoke_dist.py` are retired (caller evidence: the 5 Dec
  workflow-pins audit, deleted 11 Dec). Both stay in git history.
- The medium and low Tooling.md rows stay unless a caller check proves them dead.
- Harness and tooling audit (operator asked, 6 Dec; static, nothing run): full table in
  `.artifacts/audits/tooling_audit_20261206.md`. Every delete or merge removes its Tooling.md row in the same commit
  (`tests/test_tooling_inventory.py`); `tests/test_artifact_paths_contract.py` lists several of these tools.
- [ ] Consolidate the four hidden display hosts onto `surface_material_capture.NativeHiddenScene` (built on
  `bootstrap.native_hidden_host`): `expanded_visualizer_evidence.HiddenDisplayHost` (5 test importers),
  `onboarding_preview_foundry._HiddenQuickScene` (2 smokes), `native_transition_capture`. Move the display-rect,
  share and overscan options in first. Highest value, highest risk (test importers).
- [ ] Merge the five shader bakers (`eb_`, `es_`, `neon_`, `sphere_native_shaders.py`, `waveform_shader_files.py`)
  into one `--mode X --check/--write` tool (Waveform writes files, not packs: its own branch).
- [ ] Fold the per-mode music-response scripts (Extruded Bubble, Waveform, Neon Lake) into one, and the eight
  reactivity audits behind `mode_audit.py` (tooling only; no reactivity change). Fold the EB one-question probes
  into `extruded_bubble_forensics.py`, the Bubble breathing pair into `bubble_response_comparison`, and the weather
  and SVG converters into `convert_svg_to_png.py`.
- [ ] Retire, after a caller check each: `media_key_matrix_harness.py` (broken: requires `DisplayWidget`/GL
  compositor log lines nothing emits; keep `media_key_reality_harness.py`, retire the other U-05 harnesses once U-05
  is confirmed closed), `flicker_test.py` + `winprobe_observer.py` (move `_apply_main_py_setup` into
  `tests/test_qtquick_bootstrap.py` first), `settings_borderless_capture.py` (no callers), the six real-window
  `qtquick_*_smoke.py` cards covered by `card_surface_capture`/`ordinary_widget_resize_capture`,
  `tests/_gl_test_utils.py`, `tests/_eb_drift_solver_fp64_baseline.py` (if D4 is accepted),
  `SRPSS_R80_ABC_Runner_GUI_v2.py`, `gc_gen2_attribution_harness.py`, `viz_logical_gil_contention_harness.py`,
  `native_schema_check.py`, `check_ui_parity.py`, the three `tools/labs/ribbon_*_probe.py`, the
  `settings_migration_audit.py` CLI (keep `resolvable_key_gaps`).
- [ ] Trim the dead record-mode branches of `backdrop_pyramid_check.py`, `transition_route_check.py` and
  `fullscreen_pass_check.py` (they import deleted modules); keep `transition_references.py` (the frozen oracle).

### 1B.15 Housekeeping the lead decided (engineering choices, not operator decisions)

- [ ] Extruded Bubble evidence of 20 Oct: the references now point to
  `.artifacts/evidence/visualizers/extruded_bubble/20261020/` (`RELOCATED` in `tools/artifact_migration.py`),
  but neither that folder nor the old `Docs/Reference/Extruded_Bubble/Evidence/2026-10-20/` exists on disk any
  more: the media `Investigation.md` cites is gone. Say so in `Investigation.md` (one line under its evidence
  list) so nobody hunts for it; the 22 and 23 Oct folders are still referenced and still ignored by git.

## 1C. Operator's diagnostic run (11 Nov, evening; ahead of everything in 1B that is not already in flight)

**Context**

- Rule for this section and from now on (operator, 11 Nov: "do not rely on me for future runs"): the plan holds every
  task in detail before it is dispatched; an agent's brief is its plan item, and its report is checked against the
  boxes, never taken on trust or kept only in the lead's memory.
- Each item below starts with a root-cause box: the cause is established on the real product path (an off-screen
  reproduction or a Display 1 run), with a negative control, before anything is changed.

### 1C.2 Display moves retarget the live Visualizer (R-194)

**Context**

- Operator: "we do not want teardowns and rebuilds unless absolutely needed. They are a last resort." A display move
  attaches the session to both scenes and commits in place (decision: plan 01 M3c; rule:
  `Docs/Guardrails/Presentation_Change_Preflight.md`, "Retarget before rebuild").
- Teardown remains only for a display arrangement change, a display added or removed, the owning display lost, Settings,
  and corrupted-object recovery.

- [ ] The 1.5 s preparation bound on a cold shader cache (34 units land at 1.22-1.28 s warm, close to the bound).

### 1C.8 Neon Lake: the water's edge and face lines can be hidden completely

**Context**

- Contract and evidence: `Docs/Reference/Neon_Lake_Basin.md` "Water Lines".

- [ ] Re-render the showcase WebP at Water Lines 0 with `tools/release_media.py` (Preset 3 at 0 on the heavy
  recording) and review it.

### 1C.10 Neon Lake round 3 (operator, 11 Nov evening; in this order)

**Context**

- One agent, one mode (`shockwave_grid`), four features and two repairs, each its own reviewed checkpoint.
- Every new control is a canonical spec entry in `core/settings/visualizer_mode_settings.py`, off or neutral by default,
  authored neutral into every Neon Lake preset by the repair fill, shown in Settings and the Studio through the spec,
  identical pixels and zero cost when off (a skipped branch, not a multiply by zero), Settings/Studio and engine-worker
  parity rerun, `Docs/Reference/Neon_Lake_Basin.md` and the Visualizer Reference updated.
- Everything ramps and fades; nothing pins at its ceiling on loud music and nothing mutes mid-song kicks in continuous
  play (judge on whole songs with `tools/visualizer_replay/neon_lake_music_response.py --continuous`).

#### a. Repairs first (they change what the rest is measured against)

- [ ] 1B.5's dormancy fault: an ungrown grid with React To Music off pays for the terrain-overlay path; skip it
  (identical pixels, the pre-1B.5 cost), re-measured alternated in one session; the five unattributed GL calls.
- [ ] 1B.6's paused Studio preview: a paused seek shows the reaction the fixture has at that time.

#### b. Water lines can be hidden: only 1C.8's box remains.

#### c. Spire glow on hits

**Context**

- Operator: "spires should glow an editible colour on hits. Completely optional in the Studio. If you want a test colour
  just pick one of the dominant colours."

- [ ] The hit part of the Growth drive exposed on its own (today it is mixed into the drive): a frame-field
  value and one uniform, memoryless on the fixed scale like the other drives; nothing per frame when off.
- [ ] Growth's share of a vertex's height passed to the fragment shader; emission added into the bloom target
  in proportion to that share and the hit value, so only what grew glows, tallest most; mounds glow less than
  spires by the same rule (Growth Shape decides), no separate switch.
- [ ] Two spec controls in the Studio's Reaction workspace beside Growth: "Spire Glow" (amount, 0 = off and
  identical to today) and "Spire Glow Colour" (an editable colour). No test colour is shipped in presets: the
  presets are authored at 0; for evidence use each preset's dominant accent (Preset 1 its magenta ridge colour,
  Preset 3 its gold).
- [ ] The glow rises with the hit and decays over a few hundred milliseconds (a ramp, never a flash that
  strobes); on sustained loud passages it settles below its ceiling so the next hit still reads.
- [ ] Evidence: a staged sheet (hit value 0, 0.5, 1 on Preset 1) and one driven WebP on `heavy1`; lead pixel review.

#### d. Vertex trace

**Context**

- Operator: "would a vertex trace reaction also be viable? When on and a colour is chosen vertexes react to music
  by changing colour to the chosen colour and you could select 'Random', 'Left to Right', 'Back To Front',
  'Front To Back' and 'Center Out' as their starting points. Their speed and colour deepness effected by
  intensity, making sure not to pin."
- Viable and cheap: the land's vertex points are already drawn by a vertex shader that knows each point's
  position, and the mode already carries a small ring of travelling wave fronts from the tick to the shader.

- [ ] Design note first (half a page in `Neon_Lake_Basin.md`, seen by the lead before code): each vertex gets an
  order key in 0..1 from its position by the chosen start: Left To Right (basin x), Back To Front and Front To
  Back (depth from the saved camera's forward axis, so it reads the same from the default view), Center Out
  (distance from the lake's centre), Random (a stable hash of the cell, so it never shimmers frame to frame). A
  trace is a front that travels along the key; a vertex's colour moves toward the chosen colour as the front
  passes and relaxes back behind it over a set tail length.
- [ ] Fronts are launched by the music in the tick (a hit above the passage's own level launches one), kept in
  a small fixed ring (as the wave ring is), advanced on the logical tick, sent as one uniform array; the vertex
  shader does a few operations per vertex per live front and nothing when the ring is empty.
- [ ] Intensity drives two things, both through soft knees so neither pins: the front's speed (faster on
  louder passages, bounded so a front is always seen to travel) and the colour's depth (how far a vertex moves
  toward the chosen colour; never fully replacing the land's own colour unless the control asks for it).
- [ ] Spec controls in the Reaction workspace: "Vertex Trace" (amount, 0 = off), "Trace Colour" (editable),
  "Trace Start" (Random, Left To Right, Back To Front, Front To Back, Center Out; Title Case as written here),
  "Trace Length" (the tail). Whether land vertices only or the water's vertices too: the agent renders both
  and the lead picks.
- [ ] It composes with Growth, Indents and Spire Glow without double-brightening (the trace recolours the
  vertex; glow adds emission; together they stay under the bloom ceiling on `heavy1`).
- [ ] Evidence: one WebP of two Trace Starts on Preset 1 with a test colour from its dominant accents, one
  continuous-play run over three songs (launch counts per third, no starvation after loud passages), cost per
  frame against the overhead baseline; lead pixel review.

#### e. Islands

**Context**

- Operator: "land can grow out of water but only in exceptional music circumstances"; optional, last because it touches
  the water's edge

- [ ] The standing rule changes for this one feature only, and the docs say so: the authored shoreline never
  moves; islands are extra land that may rise inside the lake while the feature is on.
- [ ] "Exceptional" defined on the music's own scale and proved on whole songs: an island rises only when the
  passage level has stayed in the top few percent of the session's own recent loudness for some seconds *and*
  a strong hit lands; a cooldown follows; a quiet or even song raises none. Calibrate by presence on the
  recorded songs (0 on `quiet_intro` until its loud end; 1 to 3 across `heavy1`), never by absolute levels.
- [ ] A few fixed island sites per preset (seeded from the terrain record, in open water away from the shore and
  the celestial reflection path), each a smooth mound; an island rises over seconds and sinks over seconds
  (fade, never vanish), and never breaches the camera floor's clearance.
- [ ] The island gets a real water's edge without recomputing the precomputed bank distance: its shoreline
  distance is analytic (distance to the island's current waterline circle), and the shore glow, wet fringe,
  wave taper and reflections read the smaller of the bank distance and the island distance. With no island up
  the term is skipped and the frame is identical to today.
- [ ] The camera floor's ripple allowance and the water reaction account for an island that is up; Growth,
  Indents, Spire Glow and Vertex Trace treat island land as land.
- [ ] One spec control, "Islands" (off by default), with at most one more for how rare; in the Studio the
  Peak fixture can force one for authoring.
- [ ] Evidence: a rise and sink WebP on Preset 1 with 4x crops of the island's waterline (glow and fringe wrap
  it, no hard ring), the whole-song launch table, GPU cost with an island up and with none, alternated in one
  session; lead pixel review. If the analytic edge cannot be made to look right, stop and report with the
  renders rather than shipping rocks without a shoreline.

## 1D. Operator requests (12 Nov, evening)

### 1D.10 Audit of 13 Nov: what is left after its merge (14 Nov)

- [ ] C++, with the next native build round: excuse `vulkan_context.cpp:205-207`'s two messages only when Qt6Gui
  is the caller; prune `surfaces.cpp`'s window registry (`:51-54`, `:295-305`). Then the lead runs host_check, which
  also proves the new `front_face_fixed_cw` control and the Qt-only cycle verdict on the GPU.

### 1D.9 Linux credential encryption (ported and merged; leftovers; Linux is best effort)

**Context**

- Reference: the port is merged. Linux credentials are protected by a per-user Secret Service key with
  purpose-bound authenticated data and no plaintext fallback; Windows DPAPI bytes, prefixes and legacy reads
  are unchanged.
- The IMAP save commits at one point (temp sibling, then `os.replace`); a `plain::` OAuth token file is refused
  before any unpickle on every platform and left untouched.
- Record: the 5 Dec credential audit corrections (deleted 11 Dec; fixes `d30b8371b`, `daacb896a`, `8ef89c3ee`,
  `dda1edad7`, gate 149 passed, evidence `.artifacts/evidence/tests/credentials/20261205_audit_fixes/`); contracts in
  `core/gmail/imap_credentials.py`, `core/windows/dpapi.py` and `Docs/Architecture/Persisted_Input_Compatibility.md`.

- [ ] Windows credential publication: Steam credentials and the direct OAuth token write still use a fixed
  `.tmp` path. Move both to the IMAP save's temp-sibling-and-replace commit point. Independent
  audit (persistence).
- [ ] `load_encrypted` in `core/windows/dpapi.py` still returns `plain::` bytes to its other callers. List the
  callers; refuse where no legacy reader needs them.
- [ ] Settings shows the login-failure popup after a cancelled IMAP save. No popup for a cancel.
- [ ] Sign Out that fails on a busy lock while a save is in flight: the save then publishes. Sign Out must win
  (retry inside the bounded wait, or mark the save revoked before taking the lock).
- [ ] A stray temp sibling left by a crash mid-write is swept at the next save.

## 1A. Fullscreen, Rotate, material and corner items (1.0 to 1.9)

### 1.1 Mode switch with no direct cause (Awaiting Logs)

- [ ] No direct mode-switch cause in the supplied archive. On recurrence, correlate the reported time, prior/result
  mode, selected preset and runtime generation with the existing mode-transition owner and frame trace.
- [ ] Distinguish explicit selection, enabled-mode normalization and Settings restoration first.

### 1.7a Studio legibility follow-up

- [ ] Resolve the intended density once (the panel guard raises broad light surfaces nearly opaque to carry
  accent/focus marks).
- [ ] Minimally correct runtime semantic ink against its actual composed locations; retain authored/scene colours.
- [ ] Prove controls/traces on final off-screen wallpaper renders.

### 1.7 Material density (separate reversible slice)

**Context**

- Contracts and evidence: `Docs/Architecture/Card_Surface_Materials.md`,
  `Docs/Architecture/Settings_Theme_Architecture.md`, `Docs/Reference/Visualizer_Studio.md`.
- Final native checks use both operator wallpapers under `C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET`; Studio
  renders have no DWM proof.

- [ ] The remaining unsampled control/delegate inks.

### 1.7b Material-aware widget border (near-term, independent material slice; 10 Nov)

**Context**

- Source implementation candidate (19 Nov, awaiting compiled shader and operator validation): the shared
  `OverlayCard`/`MaterialSurface` path now carries one separate material ring, a global Border Surface choice
  (Normal / Theme / Acrylic / Glass / Frosted / Mica / Smoked), and an independent Border Opacity slider
  (neutral 0).
- The ring uses the existing display backdrop, adds no QML layer/extra capture, and never applies a border
  legibility panel.
- Do not mark the feature complete on source checks alone: the committed `.qsb` is not regenerated by this
  handoff and must be rebuilt with the pinned Windows Qt toolchain before runtime testing.
- The unchecked items below are **mandatory acceptance gates**, not deleted work.
- Contract: `Docs/Architecture/Card_Surface_Materials.md` §3.2.1.

- [ ] Extend the existing shared card `MaterialSurface` shader's rounded SDF to shade the **border ring** using the
  same display-local blurred backdrop already sampled by the fill; never create a second capture/blur, extra
  material pass, timer or per-frame Python owner.
- [ ] A material-enabled card inherits its surface material for the border **by default**. In
  `Widgets -> General -> Style Overrides` add **Border Material:** Inherit Surface (default) / Flat / Acrylic /
  Glass / Frosted / Mica / Smoked (explicit overrides). An explicit different border material still samples the same
  shared backdrop and draws through the same card shader (ring-local parameters only; no independent material item).
- [ ] Add **Border Opacity Adjust** (-1..+1, persisted neutral 0), following the existing
  `core/settings/surface_opacity.py` adjustment semantics and save/flush path. Zero is exactly the authored
  material/theme baseline, not an always-on override; nonzero adjusts border density independently of `Widget
  Opacity Adjust` and the existing family border-opacity controls.
- [ ] **No fixed minimum border-width rule (operator, 19 Nov):** admit material borders at every positive authored
  visible stroke width, including 1–2 logical px. Use proper continuous rounded-SDF coverage and device-pixel AA,
  not a 3 px eligibility gate that silently switches thin borders to Flat. At subpixel physical widths preserve
  sensible coverage and shape without inventing a thicker border. Verify 1, 2 and 5 px at 100 and 150%,
  with normal/material switching and a small and a large corner radius; let measured appearance decide future tuning.
- [ ] Retain the authored theme border colour/contrast as the ring's tint/edge authority and border width/radius as
  its geometric authority.
- [ ] On Normal or Flat, retain today's Rectangle border **pixel-identically**; on active material, remove overdraw
  by that Rectangle only for the ring.
- [ ] Must remain clear against the fill, including on Glass and bright wallpapers; validate stroke AA, translucent
  corners, 100/150% DPR, normal/material switching, card opacity/theme inheritance and Style Overrides reset.
- [ ] **Measure incremental material-border overhead, not accepted card-material cost (operator, 19 Nov):** one run with
  the existing accepted card materials active, the border ring off against on, with a single and a crowded set of
  ordinary widgets plus material children/headers, over static wallpaper and during a wallpaper transition, on Vulkan
  and OpenGL where available. Record per-pass GPU median/p90, frame p90/p99, CPU, scene-graph node counts, GPU-memory
  delta and shared-backdrop dormancy. The ring is in the SAME material shader/sampler invocation: no duplicate backdrop
  blur, capture, full-scene pass or per-border worker. Reject or optimise only a measured regression; do not reopen the
  already accepted card-material rendering or divert the native core work for cosmetic materials.
- [ ] Include the framed and expanded Visualizer frame using its own authored width, radius and colour, not the
  ordinary `OverlayCard` geometry. **Separate foreground path awaiting measurement (19 Nov):** the live Visualizer
  paints above its existing card-face shader, so the border-only material shader has to paint above those pixels;
  it cannot share the ordinary card's single face/border quad without covering the live content. Check 4K/90 Hz
  GPU/CPU frame-time impact of this *extra border-only draw*, static backdrop sampling, 1–2 px strokes and
  Native/Vulkan/OpenGL parity. Normal/zero-width/missing-backdrop must not instantiate a border shader, and no
  extra backdrop capture or work per frame beyond the existing conditional draw is permitted. If its measured cost
  is unacceptable, optimise/defer that Visualizer-specific material path, never the already accepted card surfaces.
  Material children/Context Menu keep their independent border semantics.
- [ ] Preserve older themes and settings via neutral defaults.
- [ ] **Shader bake and binary admission (BLOCKING):** use the project's pinned `PySide6` toolchain to regenerate
  `surface_material.frag.qsb` from its changed GLSL source for the full shipped QRhi target matrix, and run
  `tools/regen_qrc.py --shaders --check`; test the generated pack on Windows Vulkan and OpenGL before shipping.
  Source-only shader changes paired with stale compiled `.qsb` files must not be treated as a working material-border
  release.
- [ ] **Disabled/compatibility proof:** Normal border and zero-width border must keep pixel-identical legacy
  outlines on both Normal and material card fills. Test Theme inheritance, explicit override while the parent
  card is Normal, older saved settings, switch on/off, opacity reset, backdrop first-frame fallback, missing
  backdrop and hot-switch failure modes; verify no leaks/scene-graph churn after multiple Settings edits.
- [ ] **Shader and visual proof:** confirm ring/face order and rounded-corner coverage at 1, 2 and 5 px at DPR 100 and
  150%, each of Glass/Acrylic/Frosted/Mica/Smoked once, one light and one dark theme, one bright and one dark wallpaper
  (3x edge zooms; on the three light themes the border stays clearly distinct from the face and there is no second line
  inside the card), and shared-backdrop updates and transitions. Confirm the border never inherits the card's legibility
  guard, and no flat outline overpaints active material borders.

### 1.9 Settings native corner clipping (next step is 1B.9: the operator's +2 px border allowance)

**Context**

- Reproducer: `tools/settings_native_corners.py`; evidence and the rejected candidates (Qt and post-Accent regions, an
  inset native-child blur): `Docs/Architecture/Settings_Theme_Architecture.md`.
- No candidate code ships.

- [ ] Find a composition treatment that actually clips Accent material at the rounded silhouette: a viable rounded
  composition host, with input, resize/DPI, activation and lifetime proof (material transparency alone cannot
  close it).
  - [ ] First candidate, if the operator still sees escape (from 1B.9): the Windows 11 DWM corner preference on a
    non-layered variant (Microsoft's guidance excludes layered windows and windows with a region from system
    rounding; cost check: shadow ownership, translucency, the layered-window repaint path of section 9's freeze
    fix), then a composition-host clip. Whichever clips needs input, resize, snap and maximise, DPI change,
    activation and Studio-over-Settings modality proven on the real `SettingsDialog` and Studio window.
- [ ] Keep it a separate reversible fix.
- [ ] Repeat the four-case corner/border/shadow gate before claiming improvement.

## 2. Awaiting the operator (decisions only; details stay at the item)

- Nothing awaits the operator. Decided 7 Dec (lead; current behaviour kept, nothing to build): the framed aperture on
  the saver card is left to Edit (Restore Size, wheel up, side drag); the expanded card's hover Edit lane stays
  withdrawn outside Edit; overlays do nothing on pause (Now Playing is event-only, Always Show stays up); the Audio
  Analysis group stays in the Spline Curve and Oscilloscope Studios; Studio clips keep their seamless loops. Waveform
  Preset 4's v7 trade-offs and the small-card fit are closed by the accepted reactivity references (1 Dec).

## 3. Lead and agents: active, paused and queued work

**Context**

- **Agents and slots:** `Docs/Guides/Orchestrator_Handbook.md` section 1 is the one source.
- The plan holds every task in detail before dispatch: a brief is its plan item, and a report is checked against the
  item's boxes (operator, 11 Nov evening).
- Closing before opening (operator, 12 Nov): a slot takes no new work while its last report is unreviewed or unmerged,
  and a dispatch is sized to finish inside a usage window.
- The native core's state and tracks are in item 8b ("Order").
- Landed slices live in `Docs/Reference/Architecture_Checklist.md` (AC-01 to AC-12, A-xx audit ids),
  (AC-17 to AC-23: its Tier S "Resolution"), `Docs/Reference/Benchmarks.md` ("Recorded sessions")
  and the Historical Bugs records.
- **Dispatch guard:** decomposition is part of the brief, not left for the implementer to infer. For a risky task,
  the lead records one owner/invariant set and one acceptance receipt per slice.
- This is intentionally lean: existing focused tests and contracts remain the proof, not a new bureaucracy layer.

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs;
  the historical lab mismatch has no demonstrated product effect and admits no reactivity work.
- [ ] **Vocal-band scorer into the music-response tool (8 Nov):** the PCM vocal-band (300-3400 Hz) series behind the
  mid-led routing evidence and guide §2C lives only in scratch (`lead_audit/vocal_band.py`); add it to
  `tools/visualizer_replay/waveform_music_response.py` as a lane so it survives scratch pruning.
- [ ] **Side findings of the Waveform second tick cut (7 Nov, not fixed there):**
  - [ ] `capture_visualizer_logical_frame` refreezes the common style (`freeze_render_fields(_common_style(widget))`,
    logical_frame_capture.py) on every tick of every mode, ~0.02-0.04 ms; the existing `FrozenFieldsMemo`
    (`render_state.py`, already used by the EB and Waveform frame runtimes) would remove it.
  - [ ] The logical-tick capture reads every Waveform control (~150 getattr) and compares the whole configuration
    dict every tick (~0.07 ms together); a settings-change token would make the no-change tick free.
  - [~] overhead_baseline counted gl 182 / py 7010 per Waveform preview frame against the 81959727 baseline's
    180 / 6987: the lead confirms the two extra GL calls are accounted for, then deletes this box.
  - [ ] The Studio's step-state copy refuses NumPy dtype objects ("uncopyable Float64DType"); a dtype-keyed cache in
    a logical owner fails every Waveform Studio (`tests/test_waveform_studio_evaluator.py`; key by `dtype.str`).
    Add a line to the Studio's step-state contract.

#### Active or paused

- [ ] Repair the shared Achievement Pulse mock field IDs (`build_mock_steam_view_model`): it emits rarity/session,
  while the card accepts total/latest/playtime/previous/source/selected. Existing fixtures can test impossible rows.
- [ ] **Settings dialog native heap per open and close (R-175; record `Docs/Historical_Bugs/R-175_*`):** the main cause
  is fixed. Re-measured 7 Dec: the real dialog's round trip leaves +0.02 MB of native heap offscreen, and the live
  renewal exit's growth is the default heap's kept free space with its allocated bytes flat (L6-r, R-275). The 7 Nov
  owner suspects are settled: the placeholder `QWidget` wrapper is fixed (R-270), and the barrier's partials were the
  census's own weakrefs (R-274). Left: the Studio's about 1-2 MB a session (not re-measured), and
  `QuickSceneFactory`'s docstring (it is per display generation, and its unparented `QQmlComponent`s outlive their
  engine).

#### Environmental test note

- [ ] Gate note: `tests/test_release_media.py::test_source_change_during_capture_discards_media` fails in any agent
  worktree (and in a fresh one on main) because the operator's Usu scene originals (`assets/usu/scenes/UsuScene*.png`)
  are untracked and exist only in the main checkout; environmental, not a product defect.

#### Side defects (Studio stall / clip selection)

- [ ] Bubble, Sphere and Extruded Bubble replay a Studio change in one GUI-thread evaluation (no frame budget): paused,
  an edit 6 s into Human costs about 1.5 s (Bubble), 0.3 s (Sphere) or 0.2 s (Extruded Bubble), measured 7 Nov without
  load. Decided 7 Dec: give them the frame budget (`ExactReplay`) as Waveform has. The 2 s analysis lead-in replay
  under the 8 ms budget (about 0.7 s on Waveform, 1 s on DevCurve, "Updating...") stays as it is.
- [ ] `tests/test_visualizer_control_hints.py::test_lazy_visualizer_root_retains_initial_hint_capability` still
  builds a `QuickDisplayWindow` (it is never shown), which the probe rule forbids. Move it to the render-control
  pattern.
- [ ] `tests/test_studio_exit_every_mode.py` still calls `shiboken6.delete(...)`. The plain-orbit file's two calls
  left Qt Quick's pointer state dangling, and the next Quick window's mouse event in the same process crashed (the
  control-hints access violation). Check whether this call is safe.

#### Expanded Visualizer: the lead's looks and one test

- [~] Lead review of a rendered expanded-card frame (hidden host, then D1 grab): the expanded card shows the theme's
  surface material (`visualizerCardSurfaceMaterial`).
- [~] Lead review on rendered stills (Glass over Extruded Bubble, then other modes): a Card on a material shows the
  blurred wallpaper, not the Visualizer, which the Visualizer hides everywhere else (surfaces over the Visualizer stay
  Normal: D7 point 7 was rejected, operator 29 Nov). Is it acceptable?
- [~] Lead review on rendered expanded-card frames: the right-hand corners sit further in than the left ones (they
  keep clear of the hover-revealed controls); revisit if the gap reads odd.
- [ ] `tests/test_visualizer_preset_glyphs.py` opens a real window (offscreen QPA hangs it), so its updated assertion
  (Edit's glyphs match the card's 26 px) could not be run. Port it to the hidden production host (QQuickRenderControl,
  as `tests/test_visualizer_glyph_row.py` does) and run it.

## 4. Runtime side requests (operator, 5 Nov; run alongside the order above)

#### Slow startup (operator, 6 Nov)

**Context**

- The held-lock rule is in `Docs/Guardrails/Performance_Optimization_Contract.md` section 5, the optional-worker start
  in its appendix.

- [ ] Side defect: a prefetch batch asked for before the optional image_prefetch child is ready fails as "not
  running" (a logged `[PREFETCH]` error); that batch is not retried.

#### Widget theme legibility (open)

- [ ] Theme the Weather detail asset icons: they remain white and become faint on pale cards.

#### Extruded Bubble: a deep red ocean preset that truly matches the mock (operator 6 Nov, not urgent)

**Context**

- The mock is `Docs/Reference/Extruded_Bubble/Targets/Originals/Preset7Goal.png`.
- One preset only; the shared controls (Ember Grain, Ember Band, Lit Glass, Stream Lanes, Wake Tint) are each dormant at
  0, so no other look changes.
- Details: `Docs/Reference/Extruded_Bubble/Investigation.md` sections 72-73.

- [~] Lead review of side-by-side sheets (mock | ours, full resolution plus crops) of Preset 9 against the mock.
- [ ] Shells are paler and smoother inside than the mock's copper, busy-interior glass, and too many crowd together.
- [ ] Embers are partly along-stream strokes rather than torn debris.
- [ ] The lower right is far too busy (the mock's band fades out there).
- [ ] The shaft corner lacks its bright glittering core.
- [ ] Faint surface ripples at the top.
- [ ] Side defect: the near (defocus) layer stair-steps the rim of a large near shell on some frames (seen with Lit
  Glass off as well).
- [ ] Side defect: `tools/release_media.py` cannot render Waveform Ribbon showcases: the replay raises "Raw musical
  replay requires current PCM reanalysis" because `replay_clip` never drives
  `tools/visualizer_replay/pcm_reanalysis.py`.

## 5. Watchlist (observe during normal use; reopen only on evidence)

**Context**

- **Debian diagnostic teardown SIGSEGV (3 Dec):** one source Vulkan take with a rejected per-frame queued
  background observer crashed in PySide queued signal delivery at shutdown. The retained synchronous observer
  passes the repeated take; the exact crash owner is unproved. Do not restore the rejected observer or generalize
  a Qt lifetime fix. Reopen only with a repeat and receiver/lifetime evidence. Receipts and boundaries are in
  `Docs/Future_Work/Linux_Native_Core_Investigation.md`, product-route proof admission correction.

- Every entry is an observation or a fix owed on evidence; delete an item when its evidence closes it. The frozen
  release gate is the only box here.

#### Test reds seen once, never reproduced

- Three failures in one long 21-file run (the 1B.8 material track; none in any order of its files); an access
  violation in `tests/test_visualizers_fullscreen_mode_pill.py` after overlay_settings, fullscreen_edit and overlays in
  one process; `test_waveform_studio_theme.py`'s Matte Graphite accent text at 2.12 against 4.5 (passes alone); the
  Oscilloscope reflow clip-smoke red (keep captures and the owner-resolved vertical geometry before judging the lit-row
  oracle; the protected QSG/clip implementation stays). A recurrence goes to a fixer with its run order.
- `test_bubble_reactivity.py::TestBubblePlateauGuardrails::test_sustained_hot_section_does_not_pin_big_bubbles_near_ceiling`:
  28 big bubbles near the ceiling against 24 in batch 30 of the 7 Dec chunked run (log 20261207_151121); it passes alone
  and in that batch's order.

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
- Reopen only on a concrete recurrence or failing automated control; do not request an operator run or bypass the
  existing live-run hold merely to close this completed slice.

#### Intermittent freeform cursor/Visualizer trapping (operator, 1–2 Dec; ES / Sphere)

**Context**

- The reproducible stale Alt-orbit handover defect is fixed and automated checks are complete.
- Proof and limits: `.artifacts/evidence/native_core/freeform_pointer/20261202_handover/slice_receipt.json`.
- The original intermittent physical confinement incident is not separately attributed; it is not an active validation
  blocker.
- Reopen only on a fresh recurrence or failing automated take, with native clip/grab facts at the first trapped edge and
  the orbit/adjust → Custom drag → save/close sequence.
- Original evidence: `logs/evidence_chest/logsb218595b28.zip`, 1 Dec 14:21:50–14:23:00.
- Do not infer a leaked clip from a missing cancel log or attribute onset to the later overlay-close guard.
- No operator validation is owed merely to close this slice.

#### Extruded Bubble response during sustained playback (operator, 23 Nov)

- Reopen if a failing take reproduces a persistent relative delay against a good take with the same profile.
  The supplied `logs/evidence_chest/logs077d6cc043.zip` has frame delivery but no independent audio-output clock.
  Matched recorded PCM, actual D1 worker snapshots, 4K shell pixels and the Realtek loopback comparison found no
  sustained fullscreen-start phase shift. The controls detected deliberate late PCM and late shell motion with fresh
  frame stamps. Keep the playback ramp and R-219 optics. Align independently timestamped audio output with callbacks,
  EB target and shell radii, and swaps before considering a change. Receipts are under
  `.artifacts/evidence/visualizers/extruded_bubble/fullscreen_start_latency/` and
  `.artifacts/evidence/visualizers/extruded_bubble/response_pixel_radius/20261123_live_d1_cold_124/REPORT.md`.

#### Engine worker and platform (reopen only on evidence; no simple test exists)

- Linux engine-worker verification from the admitted port is recorded in [`Linux_Plan.md`
  §2](Linux_Plan.md#2-completed-820-milestone-and-residual-follow-up): Debian WSL2 transport/worker, packaged identity
  and software-Vulkan product execution passed. Residual provider/distribution checks remain there; reopen the engine
  worker here only on new product evidence. `--viz-in-process` remains the diagnostic escape. No duplicate Watchlist
  dispatch.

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

- Next time it fails, read `logs/pytest_isolated/<file>.under_load.log` (the isolated runner now keeps the
  parallel-run failure) and fix the probe's timeout or synchronisation rather than rerunning.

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

- Asset hash `9b4a68b51c5f` (23 Oct MC run, `logs/run_matrix/2026-10-23_idle_hint_shaft/`) and earlier
  `4b349d51e996` / `3f5b734df3c5`: decide stale metadata vs genuinely missing CDN asset before changing lookup.

#### Monitor power/wake

- Exercise: display off, > 30 s off, rapid off/on, reordered return, both selected displays absent; widgets keep
  physical assignments and CUSTOM geometry.
- On recurrence record timestamps, remaining screen, flavour, Interaction Mode and wake/exit input (history:
  R-79).

#### Refresh contention

- Correlate FEEDS/Gmail/Reddit queue/claim/publish/retire with transition delays in a natural dual-display trace
  (fairness, no post-transition stampede, retained last-good content).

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
- Installing a remote-built product on an ordinary user account is the "Installed builds" entry below; the frozen run of
  1B.14 covers the artifact.

- The tab's Linux job runs beside the Windows runs on its own process owner (never holding their retrieval) and
  a stop cancels its run even before it was followed; tested with fakes only, so the next Remote run with Linux
  selected is its first real one: read its log and fix what it shows.

#### Bubble / Extruded Bubble "terrible performance" reports

**Context**

- Reference: on the quiet machine Bubble P1 ran 65.9 fps (tick 1.47 ms, GIL 0.13) and Extruded Bubble 45-69 fps; the 6
  Nov report was our own load (97-100% system CPU).
- Heavy load runs are the lead's only.

- On a new report, read the log's system CPU first: a load-driven reading is not a product defect; otherwise
  reproduce on the quiet machine against those numbers.

#### Displays off -> presentation pauses entirely, resumes clean (needs the machine's own screen timeout)

**Context**

- Contract: `Docs/Architecture/Compositor_Architecture.md` -> Display power.

- When a heavy preset (Waveform Ribbon (`waveform_ribbon`) Preset 1 or Neon Lake (`shockwave_grid`)) is left
  overnight and Windows' screen timeout turns both displays off (not the panels' own buttons: an HDMI panel that
  stays enumerated gives no signal and the TV rejects DDC/CI queries; operator decision 6 Nov: no Screens Off
  command, the burden stays off the user; they enabled the power plan's display timeout), notice the saver's CPU/GPU
  in Task Manager while dark, whether wake input reaches the saver, and the first seconds after wake (a stale frame,
  a jump or a hitch). Run with `--frame-trace --usage`; when something shows, read that trace and reopen here.

#### Installed builds as an ordinary Windows user (no such account or fresh install exists to test on)

**Context**

- Durable behaviour: `Docs/Reference/Visualizer_Studio.md`; evidence:
  `Docs/Historical_Bugs/R-182_Installed_Preset_Files_Lacked_User_Modify_Permission.md`.
- Source-level file/Qt checks do not establish installed ACLs; the frozen run of 1B.14 covers the artifact, not an
  installed ProgramData tree.

- On a freshly installed Screensaver or Dashboard build as an ordinary Windows user (when one is available): the
  installer grants Modify on the shared ProgramData Visualizer preset tree **and its existing files**; Save and Save
  Camera over a shipped preset work; Save As and reopen work; Save As New Preset's file dialog lands in the right
  folder in an installed build (ProgramData's shared preset tree). If one fails, fix the installer's ACL grant
  (R-182).

#### Frozen release gate (operator scheduled)

- [ ] Screensaver and Diagnostic from one compile.
- [ ] Dashboard and Reddit Helper installed startup/exit.
- [ ] Settings/widgets/cache/audio and installer behaviour.
- [ ] Installer logs and obsolete-file removal in both curated theme/preset trees. Both sources declare whole-tree
  replacement; verify Diagnostic now reads that installed theme tree too.
- [ ] The Studio and Settings taskbar icon (Windows' default box in frozen builds, 14 Nov; `ui/app_icon.py` now falls
  back to the executable's icon resource): the build's `[ICON]` startup line, no no-icon warning for a shown Studio,
  the SRPSS icon on the taskbar.
- [ ] `release/gitpack` and receipt replacement; the installers' v3 reset lines (downgrade to an older executable stays
  unsupported without the documented reverse tool; injected fault tests do not certify real power loss).
- [ ] L5-j: the promoted live-Settings profiles, once.
- Watch, not a task (operator, 11 Dec: "a watchlist for the next build we deem worthy of a build"): both Windows
  installers carry `third_party_notices/` (the Dashboard's onedir payload, the Screensaver installer's `{app}` line).
  Linux is proved; `Docs/Guides/Third_Party_Notices.md` owns the proof.

#### Conditional evidence only

- Original Bubble tiny-radius judder (R-105) needs a new reproduction.
- Dual-display reboot recovery (R-134–R-145) needs a new reproduction.
- The 90 Hz versus 60 Hz investigation stays off limits.

## 6. Shared 3D architecture: now inside section 1, item 8b

**Context**

- Kept as the target of the documents that cite "Current_Plan §6".
- The shared 3D primitives (S3D-1 to S3D-7) are stages N3, N4 and N6 of item 8b, where the old ids are mapped; there is
  nothing else here.

## 7. Visualizer modes (backlog; when admitted, one at a time in this order)

### 7.0 Method: production components first, Lab host first, then product admission

**Context**

- Extruded Bubble and Waveform proved the value of a Lab for discovering the visual target before product plumbing
  obscures it.
- Keep that advantage, but **do not repeat the old prototype-then-port pattern now that the native core exists**.
- For every newly authored post-flip mode, the mode is Lab-first while its reusable implementation is
  production-component-first: renderer/simulation/material/geometry pieces land in their final native owner, and the Lab
  is a thin offscreen host that composes those exact pieces.
- There must never be a disposable Python/OpenGL renderer, duplicate solver, second clock or giant later "now implement
  the Lab in production" rewrite.

- **Target first:** the mock/concept package and its low/high pair; write the mode's contract and hard gates (from
  its brief) into its focused doc before code.
- **Shared/native components first:** admit each independently useful primitive or mode-owned native component at
  its final owner with its own bounded harness/negative controls. A Lab may motivate the component and exercise it,
  but must not own a shadow implementation that production later ports.
- **Thin Lab host:** `tools/labs/<mode>_lab.py` composes the target scene offscreen from those exact native-core
  components, with explicit camera/logical time, fixture/replay inputs and temporary free knobs, but no
  Settings/preset plumbing. No new Python OpenGL scene code, renderer, physics implementation, DSP lane, scheduler,
  camera controller or persistence authority.
  - Reuse the host/context/target and ownership contract in `Docs/Guides/Visualizer_Labs.md`; from the native
    core onward use its hidden/harness host rather than rebuilding scene ownership in Python.
  - Iterate on rendered stills and recorded-input motion (**mock | Lab**) until the art/physics is close enough
    to decide the real control vocabulary and any optional higher-order geometry.
- **Promote the same composition into production:** register the mode and bind those already-proven components to
  typed Settings, mutable presets, the sole Visualizer logical clock, lifecycle/capability admission and the shared
  Studio. The Lab and product differ in host/input/control plumbing, not in renderer or solver implementation.
  - Convert only useful Lab knobs into durable controls; do not fossilise exploratory parameters into Settings
    before the Lab proves they are meaningful.
  - Diff Lab versus production effective inputs/key mappings, then judge **mock | Lab | ours** with the per-mode
    capture path on recorded real music and the measurements in `Docs/Guides/Visualizer_Visual_Tuning.md`.
- **The Lab is a waypoint and regression instrument, not a parallel product:** retain it because it is cheap and
  useful, but no feature is "finished in the Lab" while a separate production implementation still has to be written.
- **Same-scene low/high proof, measured cost, dormancy and retirement** before calling any stage done; the live-shape
  check under the calibrated game load (`tools/visualizer_live_check.py --load game60`, budgets in
  `Docs/Guides/Visualizer_Change_Checklist.md` 1C) runs once at mode acceptance, and the operator signs off only then.

### 7.1 Waveform Ribbon

**Context**

- This is the single live list of reported failures, proposed corrections and required evidence (Awaiting native
  validation/operator judgement).
- Tests establish mechanisms, not visual acceptance.
- Work first on body/audio/accents, then grounded camera/viewport and replacement atmosphere.
- Binding references: `Docs/Guides/Visualizer_Reactivity_Authoring.md` sections 13A-13C; control/design ownership
  `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` (recorded measurements: its section 8); motion targets and recorded
  bake-off `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` section 5.1.
- Keep C-primary elastic response and A's accumulated twisting.
- [ ] **Slow streams throw tall arcs past the frame's top (side defect, 12 Dec).** At a constant 0.8 (equal ends, the
  former code path) the ribbon reaches the frame's top row at 4K; at 1.6 it stays more than 600 px below it
  (`display/d1_run/20261212_wf_stream_eq08` against `20261212_wf_stream_eq16`, recorded music). Stream Speed's quiet end
  keeps the old 0.8 floor until this is fixed (the design's 0.4 waits on it). First find why a slower history throws
  taller arcs (denser knots under the same swell, or the framed camera's vertical fit), then fix it at that owner, with
  a negative control at 0.4 and 0.8 on recorded music.
- [ ] **Travel is never rebased (side defect, 12 Dec, found by the stream's audit).** `WaveformDynamics.travel` only
  grows, and the history ring refuses a position past `MAX_WORLD_MAGNITUDE` (1e6, `core/ribbon_geometry.py`): about
  173 h of continuous running at 1.6, 92 h at Stream Speed's 3.0 ceiling, and the refusal is not caught in `advance`.
  First find what resets the dynamics in a long session (mode switch, sleep, track change); if nothing bounds it,
  rebase travel and the ring's positions by whole spans at one owner, with a test that crosses the limit.

#### Operator-selected recovery baseline (3 Nov)

**Context**

- `Docs/Reference/Images/Waveform_Ribbon_Material_Baseline_20261103.png` and its `.capture.json` preserve the exact
  chosen image/settings/source; the baseline settings are applied to Preset 3.

- [ ] Use this material direction; do not darken the background or lower the floor's colour level. Retain this
  reference before further work.
- [ ] Floor brightness is provisionally approved, not the entire floor/atmosphere.
- [ ] Remaining lumps and reactive detail still need improvement.

#### Four-ribbon maximum and Preset 3 (Awaiting Validation)

**Context**

- The operator's maximum is four ribbons (it overrides the first board's decorative count label); Preset 3's paired
  target uses four.

- [~] Lead review on mock | ours sheets (full resolution plus crops): validate Preset 3 against
  `references/Preset3Goal1.png` and `references/Preset3ReactivityGoalExample.png`:
  - [ ] Teal/orange contrast.
  - [ ] Readable lattice/twist/strands/particles.
  - [ ] Continuous wet textured floor.
  - [ ] The large quiet-to-peak geometric change shown.
- [ ] Native low/high/recorded captures must reach that range without pinning or swapping scene/camera identity.
- [ ] The recorded draft still needs visual correction: white/rope-like overlaps, repeated continuation, weak/dark
  atmosphere and a poor floor/contact strip remain rejected.
- [ ] Do not equate source tests, particle/root counts or larger amplitude with reference fidelity.

#### Particles (candidate)

- [~] Lead review on rendered crops and a WebP: crest-weighted, distributed births in each ribbon's colour, visible
  >=1 px cores with soft halos, gentle fade; swells gather particles (Pulse Particles).
- [ ] Open: still sparser than the high-react reference (admission-limited).

#### Strands: rare, 3-5 seconds TOTAL life

**Context**

- The latest operator correction supersedes the proposed 30-second fade.

- [~] Lead review on a rendered strand WebP: preserve the approved non-flickering look and make appearances much
  rarer.
- [~] Same review: use most of a configurable 3-5 second lifetime for a gentle tip-first fade.
- [~] Same review: reactivation restores them smoothly, with glow and movement/growth (retain the approximate 20%
  repeat extension), without abrupt respawn or pulse reset.
- [ ] Prove quiet/peak lifetime handles, tip/root fade ordering, slow decay, partial-fade reactivation and
  direct/reflected appearance.
- [ ] Retain birth look during travel; finite history eviction must not cut off a visible unfinished fade.

#### Colour, floor and mist (candidates; awaiting the lead's review)

**Context**

- Evidence `studio_20261105/floor4/`; measurements in Migration Plan section 8.

- [~] Lead review on rendered sheets: lattice sheets (V3).
- [~] Lead review on rendered strips: wet concrete with stable soft coloured reflection mass (no horizon line, no
  flicker-prone streaks; operator prefers smeared colour to streaks).
- [~] Lead review on rendered sheets: one bounded night medium with a slight local ribbon tint (strong Local Light
  can no longer wash the frame).
- [ ] Wide sheets (P2) still graze the floor on ~60% of ticks: optional Floor Give (below) lets the wet floor dent
  under them instead.

#### Floor Give

**Context**

- Operator, 5 Nov: "the floor can deform inwards, allowing crests"; awaiting the lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/floor_deform/20261107_floor_deform/`; design in the
  Migration Plan's Floor bucket.

- [~] Lead review on rendered stills and a WebP: where a lower edge comes down onto the floor the wet floor yields in
  a soft dent, so troughs stay round and dip in instead of flattening: in the visible frame P2 reaches the floor
  only in the ragdoll loud end (about 49.5-52 s); P3 never does, so it is unchanged there.

#### Pulse Rim

**Context**

- Operator, 5 Nov: "where the pulse is that section of the ribbon's rim can be even brighter with falloff"; awaiting the
  lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/pulse_rim/20261107_pulse_rim/`; design in the Migration
  Plan's Reaction bucket.

- [~] Lead review on rendered strips: the rims (line and rim glow) brighten on the pulse with the field's own smooth
  falloff, in every Reaction Mode and both Travel Directions.

#### Travel Direction

**Context**

- Operator, 5 Nov: "Travel Direction ... chosen in the studio ... an important basic need"; awaiting the lead's review

- Evidence `.artifacts/evidence/visualizers/waveform_ribbon/travel_direction/20261107_travel_direction/`; design in the
  Migration Plan's Flow bucket.

- [~] Lead review on a rendered WebP of a live change: it fades out, swaps while hidden and fades back (0.6 s each
  way).
- [~] Lead review on rendered strips: Left To Right mirrors history, pulses, held swells, Tilt Shift, sparks,
  strands and floor give.

#### Idle and first-play blackout

- [ ] Keep subtle low-energy body motion and the same ready scene on first play; no blackout, re-priming or scene
  reset.
- [ ] Test cold playing-before-start, silence, pause/resume and source changes.
- [ ] Idle must not emit fake musical hits or particles.

#### Grounded camera, near-flat tilt and infinite view

**Context**

- Perspective is the only projection and retains its positive clip contract.
- Native geometry and persistence tests alone cannot establish feel or beauty across moving audio, view and viewport
  extremes.

- [ ] Stable eye height above the floor, approach/retreat and bounded left/right orbit, waveform always in view and no
  escape into ugly areas.
- [ ] Admit a genuinely near-flat tilt with visible floor.
- [ ] Keep eye/basis, navigation, editor markers and saved pose under the shared owner; preserve continuous/infinite
  body with no exposed ends and complete Edit scaffolding.
- [ ] Reproduce the new cut-to-black at one end and staggered entry at the opposite end against recorded wide/angled
  playback.
- [ ] Current visual route (operator delegates the choice): a restrained long-lens Perspective primary view,
  calibrated with a farther physical eye and narrow lens together; preserve stable height, bounded orbit and actual
  camera movement; no camera-dependent actor density or audio compensation.
- [ ] Judge colours, restrained reactive twisting, floor material and full-scene mist together against the references
  before acceptance.

#### Floor coverage, collision, reflection and viewport changes

- [~] Lead review on rendered frames (D1 run, 1B.14 harness, for native pixels): the floor now intersects the same
  physical camera's pixel rays with the infinite world plane, covering foreground/far ground while actor clipping
  remains unchanged. Finish the unified atmosphere before visual judgment.
- [ ] After the strand slice, draw ground all the way through the foreground and beyond the waveform into heavy dark
  mist that GENTLY thickens until no horizon line is visible. A strip of reflections over black is rejected.
- [ ] Keep actors and physical floor contact correct, with smooth waveform collision rather than clipping.
- [ ] Compare identical snapshots at canonical/wide/tall/large sizes in Perspective; inspect reflection
  normalization/filtering separately.
- [ ] Preserve live reflectivity/tint/brightness and the shared resize contract; no audio-gain compensation. Columns
  remain secondary.
- [ ] Additional explicit rejection: material outside the core reflection is practically invisible. Validate readable
  dim texture across the foreground with reflection and atmosphere both OFF, then under the unified night medium;
  increasing reflection alone cannot satisfy this. The current candidate restores filtered concrete/roughness and
  ambient light.

#### Unified atmosphere (candidate)

**Context**

- Replacement medium in place (old banks/fringe/floor haze removed); P3 density 0.06-0.09, P1/P2 0.055-0.075.

- [~] Lead review on rendered sheets: the darker bounded haze with capped local tint.
- [ ] Open: the retained moving-body wake needs measurement.

#### Live performance and truthful evidence

**Context**

- Offline GPU at the live card size: P2 7.2-7.6 ms with strands, 6.0-6.6 without (strands ~1.1 ms); logical tick budget
  2.5 ms (measured history: Migration Plan section 8).

- [ ] Preset 2 with persistent strands currently exceeds the render budget (~14 ms median under game60): reduce
  repeated submission/preparation and prove tails without weakening the approved strands.

#### Loaded render budget

**Context**

- The prior run labelled fog-OFF rendered fog because preset activation overwrote its CLI values; it is a failed fog-ON
  run, not an A/B.

- [ ] One post-optimisation run, after the Preset 2 strand work above and step 8's Waveform Preset 4 box: the corrected
  actual-config live check under game60 on Presets 2 and 4. Verify the applied configuration, audible input and rendered
  features first (curated activation can overwrite CLI values), then packet lease/GPU envelope/culling retirement and
  finite-consumer parity, the body/birth/floor cost with the rejected volume disabled (CPU reduction as a test oracle;
  no readback or duplicate live preparation), and the replacement atmosphere's own measured budget.

### 7.2 Reactive Liquid / Audio Melt Pool

**Context**

- A heavy viscous molten body in a real concrete chamber; must never read as Neon Lake (`shockwave_grid`) water.
- Brief and hard gates H01-H14: `Docs/Future_Work/Melt_Pool.md` (mock in
  `references/Reactive_Liquid_Audio_Melt_Pool_Concept_and_Architecture.zip`).
- Uses S3D-3 (chamber), S3D-4 (surface field), S3D-5 (reflections), S3D-2 (droplets).
- **First new post-flip Vulkan-native Visualizer and preferred first production N6.7 consumer.** Its H01-H14 art,
  behaviour, camera, audio and acceptance contracts remain binding, but the implementation need not reproduce a
  nonexistent OpenGL mode.
- Bring N6.7 online first with its focused native harness, then let Melt Pool be the first production scene to consume
  it where the mock genuinely benefits.
- Mesh shaders may produce chamber, well, lip, floor or higher-fidelity dynamic geometry; the liquid solver can remain
  bounded compute/heightfield where that best meets the mock.
- A mesh-shader requirement is capability-gated rather than automatically imposed on every pass.
- Kelp is an independent later/parallel artistic consumer, never a prerequisite for this mode.
- **Construction rule:** follow §7.0's production-components-first / Lab-host-first method.
- The Lab must compose the actual native chamber/surface/material/reflection/simulation components that production will
  use.
- First settle the scene, liquid model and useful control vocabulary with explicit Lab inputs; only then bind the same
  composition into mode registration, Settings/presets, the sole logical clock, capability admission and Studio.
- There is no second "port the Lab into production" implementation phase.

- [ ] Stages with stop points:
  - [ ] The thin Melt Pool Lab host, after N6.7's native component harnesses (owned by N6.7, item 8b).
  - [ ] Static chamber + framed camera in the Lab; stop unless the place/scale/orbit already reads convincingly.
  - [ ] Connected viscous surface using the production-owned solver/material components; stop unless low-react mass
        and recoil work before durable Settings are invented.
  - [ ] Musical pressure and peaks on recorded analysis inputs; decide here whether a deformable/mesh-generated peak
        path is actually needed rather than freezing the assumption into production schema.
  - [ ] Material/environment interplay and bounded droplets in the same Lab composition.
  - [ ] Production admission of the same components: registration, Settings/presets, logical runtime, Studio,
        lifecycle/capability gates, then full product acceptance.

### 7.3 Concrete Rain

**Context**

- Rain on a night street: music changes the pavement's water, never the street.
- Contract: `Docs/Future_Work/Concrete_Rain.md` (reference `references/Low and High Reactivity Concrete Rain
  Comparison.png`, left low / right high).
- Reuses S3D-3 (street), S3D-4 (ripples), S3D-5 (wet surface, reflections), S3D-2 (impacts, crowns, droplets).
- **Second new post-flip Vulkan-native Visualizer, after Melt Pool.** Target a small, coherent, procedurally authored
  wet street / crosswalk / intersection with real pavement slabs, curb and drainage geometry, asphalt relief and bounded
  mid-distance architecture; N6.7 mesh/task generation where worthwhile, normal/material/reflection and compute paths
  where they are better.
- The original comparison's camera and authored environment are identical between low/high reactivity captures, but
  separately prove modest orbit freedom (up to a believable 360-degree view of the bounded scene, not unrestricted
  street traversal), stable parallax and no missing geometry or reflections.
- Distant buildings may use controlled bokeh/impostor treatment where the orbit remains believable.
- No Blender asset requirement and no legacy OpenGL twin for Vulkan-only geometry; the existing visual/physics contracts
  still bind.

- [ ] Stages:
  - [ ] Wet surface and reflection.
  - [ ] Ripples and impact rings.
  - [ ] Splash crowns/droplets.
  - [ ] Music mapping (density, impact energy, ripple complexity, reflection disturbance).
  - [ ] Scene assembly and acceptance against the reference.

## 8. Accepted Bubble: open reviews and side defect

**Context**

- The operator accepted Bubble's drift, motion, ambient, direction and occlusion rules
  (`Docs/Guardrails/Bubble_Temporal_Fidelity.md` at efac1a046, section 23; retired 11 Dec 2026); do not reopen them.
- Bubble's performance work is the native "Bubble GPU optimisation" box in item 8b (section 1's Order, step 8).

- [ ] Side defect (21 Nov, under the operator's game plus agents' runs, 77-96 % CPU): the
  live check's engine worker timed out on its first configure and the saver fell back to in-process. In the same
  conditions an OpenGL control drew 12 fps. Reproduce under a measured CPU load, then find the worker's configure
  deadline and why the in-process fallback runs so slowly. A slow but loaded machine must degrade gracefully, never
  fall to 12 fps.

#### R-170 lead review

**Context**

- Evidence: `Docs/Historical_Bugs/R-170_Bubble_Shape_Dependent_Speed_And_Aspect_Modifiers.md`.

- [~] Lead review on rendered WebPs at each card size: Bubble on a tall card, a wide card and the TV card moves and
  sizes like the canonical card, and is denser on large cards.

#### Side defect (found during R-170, not fixed)

- [ ] `_apply_bubble_collision_response` smooth mode multiplies `max_disp *= 0.72` inside the per-bubble loop, so the
  in-view correction cap compounds down the list (order-dependent). Fixing it changes canonical Bubble output, so it
  needs an explicit operator decision on the stored Bubble references first.

#### Particle glow (awaiting the lead's review)

- [~] Lead review on the `before/` vs `after/` 4x crops and flicker strips of
  `.artifacts/evidence/visualizers/bubble/particle_glow/20261107_particle_glow/`: hot core, monotonic halo (no dark
  moat), no twinkle on drifting sub-pixel cores.

## 9. Studio for every visualizer (replaces the builders)

**Context**

- Operator (5 Nov): instead of a Bubble UX sweep, every visualizer (Sine retired 2026-11-05) gets a version of the
  reusable Studio (`ui/studio`, mode registry + adapters) that replaces its builder.
- The Waveform Studio is the first adapter and the framework bar; each mode contributes only an adapter (typed schema
  from the canonical registry, truthful evaluator on its production logical/render path, fixtures, scene objects,
  workspaces and instruments), never a copied shell.
- The former Bubble scalar-to-range idea is folded in: each adapter picks the right instrument per control under the
  design pack's control policy (quiet/peak A/B, real ranges only where a true interval exists), with unchanged
  serialized data unless a migration is justified.
- Accepted looks/behaviour (the stored references, presets, timings) must not change.

- [ ] Finish Waveform Studio acceptance first (remaining mock parity; real-window checks on hardware: visible window,
  native Settings hide/restore, exit timing via `[STUDIO] retire` logs, per-monitor DPI), then extract any remaining
  Waveform-shaped assumptions.
- [ ] **Waveform configuration (operator, 11 Dec; section 1 step 9).** The goal matters (operator): the
  waveform visibly travels in a chosen direction at a chosen speed, quickens with the music and eases off gently, and
  every control for that is findable and says what it does. Travel and pulse are different things and are never
  conflated: travel is the whole ribbon moving across the screen, the Waveform's stream (direction: Travel Direction
  `travel_direction`); a pulse is a swell running along the waveform (Pulse Speed `pulse_speed`, Pulse Direction
  `pulse_direction`). Whether History Speed (`flow_speed`, no tooltip, in Flow with unrelated controls) moves the whole
  ribbon at all is the stream box's first question.
  - [ ] **The Waveform's stream: speed and acceleration (operator, 11 Dec).** Travel is the whole ribbon moving across
    the screen, like the stream in Bubble and Extruded Bubble, a concept reused in almost every visualizer. The operator
    sees it always at one speed, unchanged by any option. First find out whether anything moves the whole ribbon today:
    measure the ribbon's screen-space travel on rendered frames at History Speed's default and extremes, and at other
    flow settings. If a buried setting does change it, that setting is the start (operator: "that is the right
    direction"). Measured (lead, 12 Dec, hidden 4K grabs half a second apart, `anything_mixed2`,
    `display/d1_run/20261212_wf_travel_s{08,16,24}`): History Speed (`flow_speed`) is the stream. The whole ribbon
    drifts at a constant, music-blind speed, linear in it, about 85 px a second per unit at 4K: 0.8 gives 60 px a second
    (64 s to cross the screen), the default 1.6 gives 136 (28 s), 2.4 gives 200 (19 s); the dynamics advance it as
    `travel += flow.speed * dt` (`core/waveform_ribbon_dynamics.py`). So History Speed is the start: it becomes the
    stream's speed, and its reactivity is new. `flow.speed` also sets the history's spatial wavelength
    (`GEOM_MAX_WAVELENGTH` against `flow.speed / slowest`) and the frozen and initial-fill paths, so a varying speed
    reaches every reader of it.
    The build (lead's design, 12 Dec):
    - `waveform_ribbon_flow_speed` becomes a Range, "Stream Speed:" (quiet to loud), with a tooltip, beside Travel
      Direction; the "History Speed" label is retired. Range admission takes a stored scalar x as (x, x), so every
      stored preset keeps its constant speed exactly, and equal ends are today's stream. Ends 0.4-6.0 (6.0 crosses
      a 4K screen in about 8 s; the lead confirms on WebPs).
    - Stream Attack and Stream Decay (seconds; defaults 0.5 and 3.0: the attack faster, the decay gentle).
    - In `WaveformDynamics`: a follower of the calibrated level `power` (0-1, the real-music scale) with those times;
      speed = low + (high - low) x follower; `travel += speed * dt`. Every reader of `flow.speed` takes the current
      speed (the lag placement, the frozen path, the initial fill) or the high end (the wavelength cap). The
      follower is in the snapshot and restore, so the Studio's replay and the worker stay exact.
    - The Studio: one entry in Waveform's bucket map (`ui/studio/schema.py`, `spec_properties`).
    - Proof: with equal ends, the packets are byte-identical to today's over a recorded clip (a digest test, with a
      negative control); `waveform_music_response.py` on recorded music shows the follower travelling the whole range
      and never pinned; 10 s WebPs over quiet and loud passages, judged by the lead. Then give the Waveform the shared
      stream controls, named and behaving like the other
    modes' (Bubble: Stream Constant Speed, Stream Reactivity, Stream Speed Cap; Extruded Bubble: the quiet-to-loud
    Stream Speed range):
    - a stream speed;
    - its music reactivity with acceleration, the attack faster than a gentle decay.
    Travel Direction (Right To Left, Left To Right) stays the stream's direction. Pulse Speed and Pulse Direction move
    swells along the ribbon and are not the stream. Item 8b's "Waveform travel-speed reactivity" box is folded in here:
    its range slider with attack and decay is the stream's reactivity. Defaults keep every preset's look exactly, so the
    stored references stay valid. The lead judges 10 s WebPs over quiet and loud passages: the ribbon visibly travels,
    faster with the music.
  - [ ] **Sensitivity** (operator, 11 Dec: Input Gain "does not qualify at all", and no retired setting comes back).
    Find the existing adjustment that does what a user expects of sensitivity: at high sensitivity quiet music moves
    the ribbon visibly, at low only loud music does, and peaks are not simply scaled. Candidates are the reaction
    stage's thresholds and the energy mapping behind the quiet-to-peak Range targets ("Source routing is set in the
    matrix"), Hit Impulse, Wave Swell and Height Swell. Measure each on recorded music with
    `waveform_music_response.py` and expose the one that behaves as sensitivity as "Sensitivity", with a tooltip,
    through the spec owner. If no single existing adjustment behaves so, record what each does and the lead decides
    the composition; never a second gain stage. Input Gain stays where it is, under its own name.
  - [ ] **Auto-Zoom** (operator, 11 Dec: both options, mutually exclusive, tooltipped). One Choice:
    - Off.
    - Follow Loudness: today's Dynamic Zoom, up to 20 % wider on a sustained-level follower
      (`core/waveform_ribbon_dynamics.py:44-49`, `:1508-1517`).
    - Follow Pulse: new; the view zooms toward the lit pulse section. In `_advance_zoom`, the target is swapped from
      the sustain to the pulse's position.
    A Zoom Amount slider (default today's 20 %) shows for both options, and Follow Pulse adds a Focus slider (how
    tightly it frames the lit section). The toggle `waveform_ribbon_dynamic_zoom` migrates (on becomes Follow
    Loudness). The default stays Off. The zoom is held while the camera is operated, as now. Today it is a toggle in
    the Camera bucket that never looks at the pulse and has no amount.
- [ ] Adapters in order of authoring pain (Extruded Bubble, Bubble, Spectrum/Rainbow Ghost, Extruded Spectrum and Neon
  Lake (`shockwave_grid`) built, Spline Curve (`devcurve`) and Oscilloscope built below):
  - [ ] Neon Lake awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/shockwave_grid/studio/20261107_studio/`, Presets 1 and 3): recorded engine
    answers like Spectrum, the shared framed camera, no wallpaper; its terrain is painted with the Studio's shared
    brush (evidence `.artifacts/evidence/studio/completion/20261106_completion/brush/`; the retired Settings editor's
    3/4 view Sun / Moon drag is now Position X / Y / Z only).
  - [ ] Extruded Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/extruded_spectrum/studio/20261107_studio/`); its cast-shadow rows stay out of the
    Studio while they are unavailable (`EXTRUDED_CAST_SHADOW_AVAILABLE`).
  - [ ] Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/spectrum/studio/20261105_studio/`).
  - [~] Lead review of the rendered Settings pages (the real SettingsDialog, off-screen), one sentence per mode:
    every mode's Settings body is now the preset row and the Studio launcher (operator 6 Nov: migrate fully once
    parity+ is proven; `tests/test_visualizer_studio_parity.py`).

#### Spline Curve Studio: awaiting the lead's acceptance review

**Context**

- `ui/studio/devcurve_adapter.py`, registered; Spline Curve's preset row shows Open Studio and no Edit Preset.
- Evidence `.artifacts/evidence/visualizers/devcurve/studio/20261107_studio/` (two presets, on Rag Doll and on Human:
  every workspace with the live traces, plus the node rows).

- [~] Lead review on the rendered Studio frames: the per-layer Body / Accent / Swell traces as the way to read the
  reworked reactivity.
- [~] Lead review on the rendered Studio frames: the Layers workspace (one panel per layer).

- The Audio Analysis group stays (decided 7 Dec): it is re-analysed from PCM through the production DSP and every
  offered control moves Spline Curve's frame; AGC Strength and Output Lift read nothing and are hidden
  (`Docs/Reference/Visualizer_Reference.md` -> Audio Analysis controls per mode).

#### Oscilloscope Studio: awaiting the lead's acceptance review

**Context**

- `ui/studio/oscilloscope_adapter.py`, registered.
- Evidence `.artifacts/evidence/oscilloscope/studio/` (two presets, on Human and on Rag Doll: every workspace with the
  live traces).
- Recorded engine answers with the capture history recorded by identity (binary sidecar;
  `Docs/Reference/Visualizer_Studio.md` section 3).

- [~] Lead review on the rendered Studio frames: Level / Afterglow / Ghosts / Flare / Drive / Tone as the way to
  read the beam.
- [~] Lead review on the rendered Studio frames: the three workspaces.

- The Audio Analysis group stays (decided 7 Dec): every offered control moves Flare and Drive, and Bar Count, Block Size
  and Input Gain also move Tone (the trace itself is the raw capture; `Docs/Reference/Visualizer_Reference.md` ->
  Audio Analysis controls per mode).

#### Open Studio and Save To (Edit Preset's replacement)

**Context**

- Contract: `Docs/Reference/Visualizer_Studio.md` section 4 (Open Studio and the confirmed Save To <Preset>).

- [~] Lead review on a render of the real SettingsDialog (off-screen): Open Studio's place in the preset row.
- [~] Lead review on a render of the real SettingsDialog with its popup patched: the Save To flow.

#### Operator side requests (6 Nov, "important eventually"; queue after the running work)

- [ ] **Waveform travel speed:** History Speed (`flow_speed`, 0.8-2.4, Flow bucket) and Pulse Speed exist but the
  operator did not find them, and there is no travel-speed reactivity (after the adaptive rework; same owner).
  Scheduled with "Waveform configuration (operator, 11 Dec)" above, in section 1's step 9; that box owns the rule that
  travel and pulse are separate.
  - [ ] Make them findable (name / workspace / tooltip).
  - [ ] Consider a quiet -> peak History Speed under the flow rule: music pushes history faster, smoothly; knot spacing
    and the anchored ends stay continuous.
- [ ] **Studio clips are seamless loops, awaiting the lead's review of the wrap.** The Studio plays no
  sound: the clips are the capture stream the analysis reads, so the check is the music-reactive picture across the
  wrap. Contract `Docs/Reference/Visualizer_Studio.md` section 3 "Studio clips"; evidence
  `.artifacts/evidence/studio/clip_loop/20261106_clip_loop/`. Lead:
  - [~] Review a rendered loop WebP of each of the three clips across the wrap (end of the 13 s timeline): the
    preview should not jump, empty, or re-start its motion.
  - [ ] Rag Doll has no steady beat, so its seam is the least certain: judge it first.

#### Neon Lake: drag the Sun/Moon in the Studio preview

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a
  drag). Give the Studio preview a direct drag for it: the same pick
  through the production camera as the terrain brush, one undoable commit on release.

## Backlog (parked; agents are not briefed on this section; the lead promotes an item back by plan box)

- Reactivity records on hold (operator, 6 Dec: reactivity is not changed unless the operator asks): Waveform Ribbon's
  former item 2 and section 7.1's reaction boxes, Neon Lake's 1B.6 verdict and Spline Curve's second cut, removed 7 Dec;
  their text is in git (`git show ba17f5d62:Current_Plan.md`). Reopen only on the operator's request.
- [ ] N5.6 audit lows: per-family bank sizes (about 41 MB per arena today; needs a new
  `native/core/src/geometry_arena.h` layout); release the arena on the worker path while EB isn't the active mode;
  fade the drift out on a failed compute key instead of holding it; name `core/threading/listener_threads.py` as a
  sanctioned ThreadManager exception in the threading guardrail, or fold it into ThreadManager.
- [ ] Dead `rendering/quick/scene3d` code that transitions no longer use (PhotoEnvironment, MotionTrails, the trails
  code; the visualizers still use them until their flip): check each use, then delete what nothing reads.
- [ ] Cold OpenGL driver shader cache (lead, 28 Nov): the driver's own first-use compile, once per machine or driver
  update, is not covered by the warmer; a warmer that draws once per pipeline with matching state would cover it.
  Proof needs a cleared driver cache.

### Bubble conditional optimisation gate (the N5.1 Bubble box keeps a pointer)

- [ ] **N5.1 Bubble conditional optimisation gate (operator, 16 Nov; AFTER accepted native OpenGL/Vulkan parity and the
  per-pass cost check; section 1's Order, step 8):** recorded music allows controlled, bounded performance-only
  optimisation without assuming that Bubble's calculations are the cause of any observed GPU utilisation. First name the
  measured Bubble-owned GPU pass, CPU/GIL, transfer or allocation problem and its baseline; if nothing significant is
  attributable to Bubble, record a no-change result and close the gate. Do NOT retune motion or response, or rewrite the
  110-body shader on theoretical complexity alone. The owner is the accepted native path, or the surviving Python
  logical simulation where that owner is independently shown to be costly.
  - [ ] **Baseline before editing:** one synthetic, fully resolved settings case owned by the test (never a curated
    preset), frozen with its SHA-256 and the commit provenance; never resolved from the mutable Studio state or
    regenerated from the candidate.
  - [ ] **Fidelity:** replay two of the existing 60-second operator takes (`human_heavy1`,
    `ragdoll_quiet_intro_loud_end1`, with PCM histories, typed events and onsets) through
    `tools/visualizer_replay/bubble_parity.py` and compare the complete canonical bytes at every frame: zero differing
    frames; a deliberately perturbed float and a late or missing one-shot event must fail the gate. If a change touches
    shaders or passes, also keep N5.1's approved pixel oracles.
  - [ ] **Speed:** paired measurement of the named CPU/GIL owner or native GPU pass at 4K (GPU median/p90, frame
    p95/p99, resource lifetime and dormancy); one bounded candidate at a time, then the lead accepts or reverts. The
    real-music byte-parity lock (`Native_Bubble_Diagnostics.md`, Optimisation gate) binds.

### Native core leftovers (N2.2 to N5.7c; item 8b keeps one verdict line each)

- [ ] N2.2 leftovers (proved; `native/core/python/host_check.py`; lifecycle facts J1 to J4 in
  `Native_Core_N06_N07_Qt_Facts.md`):
  - [ ] The hidden host's Qt Quick target keeps its contents between frames (defect B). A hidden host with
    transparent content must clear what Qt Quick does not cover; decide that when the first such host exists.
- [ ] N2.4 leftovers (proved; `native/core/python/composite_check.py`):
  - [ ] The Glass card material on the native composite; its contract read once Glass's own native path exists.
    When the card material moves to the core, its grain takes an integer hash exact on every backend (today 2 frosted
    pixels sit 12 levels apart on Vulkan where the float hash's `fract` wraps near 1.0; accepted 14 Nov).
- [ ] N2.5 leftovers (Spectrum):
  - [ ] The two-block split (port rule (g)'s preferred shape): a settings block packed on change and a frame block
    per frame, removing the 980 to 995 Python calls a frame on the OpenGL path; OpenGL bit-identical at the
    widened run set. With audit M3: `spectrum_settings_values` and `QuickSpectrumRenderer.render` share one
    settings owner (today the guard compares one frozen setup).
  - [ ] Audit lows: L6 the native pipeline joins the gradual warm-up (`renderer_prepared` is True at once on the
    native route, `item.py:316-323`); L8 the destruction barrier sees the native objects.
  - [ ] Side defect (R-214's sibling, low): the activation deadline's fading-out phase has no slow-but-alive
    extension (cancels the switch after 6 s; only reached at about 270 ms a frame). Same rule as R-214 when the
    owner is next touched.
  - Surface format: RGBA8 (RGBA16F gave rule (a) no gain at twice the memory; quad alignment fixed it).
    `surface_format` stays a harness-only switch.
- [ ] N2.9 leftovers (generic mode content: README "How a new mode is built", decision D12):
  - [ ] Samplers are a primitive (N4.a): Bubble's `u_ambient_texture` (binding 0, the water-decoration underlay)
    and `u_ambient_light` (binding 1, the particles' linear light), both from Bubble's offscreen ambient render.
- [ ] N2.8 leftovers (Spectrum rehearsal, rule (f)):
  - [ ] With no admitted mode renderable on the backend (before N2.5), the Visualizer card shows as a thin empty
    purple frame beside Spotify. Find its owner and decide: a card with nothing to draw fades out, never sits as an
    empty frame. OpenGL unchanged.
- [ ] N3.8 leftovers (the async job service, D9 "As built (N3.8)"; OpenGL stays in-frame by design):
  - [ ] D8 row 3's gate (the contention measurement under a heavy Visualizer frame, the one limit of N0.7's proof,
    D9 point 2): p99 frame time and late frames across image changes with a Visualizer running, async against
    in-frame (Vulkan only; OpenGL runs in-frame).
  - D9 point 2, consumer (b), the warm-up class: step 6's first-pipeline-creates box. Transition preparation
    (consumer (a)) is N5.2g's.
- [ ] N5.7b leftovers (the native backdrop pyramid, D7 "as built (N5.7b)"):
  - [ ] The slower-device fallback (D7 point 3's minimum build interval) is not built; Vulkan follows every layer frame.
- [ ] N5.2a leftovers (the seven transitions drawn on Vulkan from their own product fragments):
  - [ ] The first frame's pipeline build cost when a run switches program, and the 4K cost (not measured). The
    vehicle for a cold compile is the job thread's warm-up class (Native_Core_P3_Decisions.md D9, "As built: point
    2 (b)"; step 6's box, landed 7 Dec: a cold Neon Lake switch primed 12.1 s off the render thread).
  - [ ] Side defect (C++): the core refusing a still for "no card" draws black silently and `content_status`
    reports no failure, so the layer's fade-out on failure would not trigger; report it and fail closed.

### Test-failure triage (19 Nov)

**Context**

- Investigate on real Qt before changing anything; none is proof of a production defect or licence to retune visuals,
  relax thresholds or wake the dormant native worker.
- The runner now balances 32 historical-duration batches, two child processes, one GPU/Qt Quick lane; read the last
  `batch_NN.log` node name before blaming a test.
- A Windows timeout dump (`.dmp`) can hold process memory: inspect before sharing.
- GPU scheduling is not a cross-worktree lock.

- [ ] Migrate
  `tests/test_visualizer_viewport_scaling_contracts.py::RetainedPresentationCoherenceTests::test_geometry_mismatch_keeps_last_valid_visualizer_pixels`
  from retired `item.py` source-string assumptions to the actual `native_route.sync`/bridge behavior. It fails on the
  pre-existing native migration, not Bubble's outline projection. Evidence:
  `.artifacts/handover/reactivity_windows/bubble_border_tests.log`. Do not restore dead item code to satisfy it.

- [ ] **Combined Qt test cleanup/isolation** (2 Dec): the exit-pointer test saw 27 other test-created windows when
  combined with Visualizer fixtures (`.artifacts/handover/reactivity_windows/freeform_pointer_gate.log`). Attribute
  fixture retirement/global window-count assumptions before changing tests; this is not a product verdict. Its
  native-capture/visible fixtures remain excluded from hidden-only gates; do not rerun them without suitable scope.

- [ ] `tests/test_settings_input_foreground.py`: both
  `test_input_roles_follow_current_semantics_across_live_theme_changes`
  cases fail; an explicit `control.input.text` colour does not reach `QPalette.Text` (a Qt stylesheet precedence issue
  is
  plausible; one QLineEdit has its own background-only stylesheet). Prove the displayed colour for QLineEdit, QSpinBox
  and QComboBox before touching shared theme code.
- [ ] `tests/test_visualizer_card_clip_contract.py`: `glass` cases fail at 1.0x and 1.25x (Spline Curve, Neon Lake,
  Extruded Bubble); it also timed out at `extruded_bubble-glass-1.25`. Check stale QSB binaries first
  (`tools/regen_qrc.py --shaders --check`), then compare captured pixels and clip ancestry; no shader or bound change
  without that proof.
- [ ] `tests/test_neon_lake_studio.py` (timeout in
  `test_engine_owned_edits_change_the_engine_answers_negative_control`),
  `tests/test_studio_drag_io_churn.py` (the `shockwave_grid` case of
  `test_no_drag_instrument_writes_while_moving_and_each_release_commits_once`) and
  `tests/test_visualizer_owner_render_parity.py` (the `extruded_spectrum` worker-path case): 160 s isolated timeouts,
  not proven deadlocks; collect the last-test log, faulthandler output and a dump, isolate the parametrization, no
  broad worker rewrite, native worker stays dormant.

## Operator execution and evidence rules

Keep details and evidence at their focused owner, this checklist actionable, and `Index.md` / `Spec.md` navigation
current. No memory updates without an explicit request.

####################
ADDITION & SIDE QUEST BOX Never Remove This Box. Restore It If Removed. Only Remove Contents As you place them in the
active plan as real live checklist targets.
####################
Reactivity Issues:
General Issues:
###################
