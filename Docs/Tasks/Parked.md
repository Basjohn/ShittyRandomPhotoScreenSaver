# Reassess parked native and test findings only on admission

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The parked backlog, which agents are not briefed on and the lead promotes by plan box. It holds reactivity records on
hold until the operator asks, audit lows, the Bubble conditional optimisation gate, one-line leftovers of the native
core phases N2.2 to N5.7c, and a triage list of failing or timing-out tests to investigate on real Qt before changing
anything.

## Index

- [Backlog (parked; agents are not briefed on this section; the lead promotes an item
  back…](#backlog-parked-agents-are-not-briefed-on-this-section-the-lead-promotes-an-item-back-by-plan-box)
  - [Bubble conditional optimisation gate (the N5.1 Bubble box keeps a
    pointer)](#bubble-conditional-optimisation-gate-the-n51-bubble-box-keeps-a-pointer)
  - [Native core leftovers (N2.2 to N5.7c; item 8b keeps one verdict line
    each)](#native-core-leftovers-n22-to-n57c-item-8b-keeps-one-verdict-line-each)
  - [Test-failure triage (19 Nov)](#test-failure-triage-19-nov)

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
    2 (b)").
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
