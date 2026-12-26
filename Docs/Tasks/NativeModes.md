# Close N5 mode, background and NF defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the native mode, background and post-flip defects: mode residuals for Oscilloscope, Bubble,
Extruded Bubble, Neon Lake, and Extruded Spectrum and Sphere, then the background track (a pre-flip comparison pack,
hitch rows and particle gaps), then the residuals of the Studio, release media and capture path after the flip. Bubble's
parity is accepted and its late-frame tail is a post-port optimisation item. The boxes own the status.

## Index

- [N5, modes track (one High slot; each box is one port under the port
  rule)](#n5-modes-track-one-high-slot-each-box-is-one-port-under-the-port-rule)
- [N5, background track (one High slot; transitions grouped by what they share; needs are
  in…](#n5-background-track-one-high-slot-transitions-grouped-by-what-they-share-needs-are-in-the-matrix-section-2)
- [NF residuals (the flip is done, operator 29 Nov; these are needed fixes, section 1's
  step…](#nf-residuals-the-flip-is-done-operator-29-nov-these-are-needed-fixes-section-1s-step-6-slot)

#### N5, modes track (one High slot; each box is one port under the port rule)

**Context**

- A difference that is not byte for byte goes back to the lead to judge.
- An audit reruns the port's negative controls and one take per backend from the cited evidence; it never repeats the
  full parity sweep.

- Rule for every port here (Qt 6.12): where a mode's small instanced batches (bars, specks, snow, sprite families) are
  measured above a handful per frame, one pipeline and one indirect call with `QRhi::ShaderDrawParameters`
  (`gl_DrawID`, `gl_BaseInstance`, `gl_BaseVertex`) replaces a draw per batch; the port records which backends report
  the feature (D3D11 is not stated).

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
  - [ ] Layer T on Vulkan (lead, Display 1): median and p90 and tick-to-publish matched the Python OpenGL control of
    that day (deleted since; its figures stand); the tail is heavier (frames over 16.7 ms 27, 39, 27 against 11, 16,
    18), all of it after rendering ends, not sync or recording. Evidence
    `.artifacts/evidence/visualizers/{bubble,spectrum}/live_check/20261120_*`,
    `.../bubble/live_check/20261121_layer_t_root_cause/figures.txt`. Lead, 28 Nov: a post-port optimisation item, not a
    parity gate; it waits behind the ports with the rest of this box's timing and cost rows.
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
<a id="n5-6-extruded-bubble"></a>

- [ ] **N5.6 Extruded Bubble residuals** (the port is merged; the mode is native and registered on Vulkan). The [native
  port playbook](../Guides/Native_Port_Playbook.md) owns its shader and pass contracts; evidence under
  `.artifacts/evidence/native_core/n5_6/`; its references are the small stored set
  (`tools/baselines/reactivity/extruded_bubble_*`).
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
  - [ ] Orbit-save residuals, recorded and not chased (feeds step 8): the store writer's
    `json.dumps` holds the GIL about 6 ms after any settings write; while a Settings dialog is open a view write
    reaches its handler once per changed key (up to 6, about 2 ms each). Evidence
    `extruded_spectrum/orbit_save/20261129_after_*`.
- [ ] N5.3 Extruded Spectrum and Sphere (meshes, lighting, N4.j's backdrop environment, N4.l's silhouette
  shadows; neither uses bloom; no compute). Both are native; the Python renderers are deleted.
  - **Strictness (operator, 28 Nov):** lower for this port; see the proof guide's section 5, "Lower strictness for the
    last three ports". Match within reason, then improve fidelity and reactivity freely or keep a good baseline; never
    incomplete or broken. Extruded Spectrum's reactivity follows Spectrum's and keeps full weight.
  - **Proof economy:** the proof guide's section 5, "Proof economy for a mode port".
  - N4.l as written (one primitive for both modes) is needed by neither: Extruded Spectrum's cast shadow is one pass of
    strips on its floor (22 Dec, `Visualizer_Reference.md` 16A) and Sphere's silhouette is ordinary passes of one
    program with the depth clears. N4.j for both is the two-slot `Reflection` on two mode textures.
  - [ ] The glow and shafts composite paths at `fade="none"` have never been drawn on hardware; prove them at their
    first consumer.
  - [ ] <a id="sphere-proof"></a>**Sphere gets its stored proof (operator, 25 Dec: some night, in the background, by the
    same rules as the others).** This lifts the deferral of 1 December.
    1. The [gloss in lines and the single blocks](VisualImprovements.md) (box 14) are in main since 26 Dec; once the
       operator has judged them, the material is frozen.
    2. By day, about as long as another Tier 2 mode took: a frozen fixture `sphere_tier2_fixture.json`; the windows and
       sentinels chosen once from Sphere's own responses (its zones, the voice's places, the hits' lights, the
       fragments), as the [guide](../Guides/Fast_Reactivity_Baselines.md) says in 4 to 9 and shows for the others in
       18.6 to 18.12. The inventory has a proposal already: `reactivity_plan --mode sphere`.
    3. At night, in the background, silent and with no window: capture, then compare, High and Vulkan only. The
       set is a few hundred KB (`sphere_L.json.xz`); no pixels are stored (operator, 26 Dec).
    4. Done when the compare is identical, a deliberately wrong control fails, `sphere` leaves the deferred list in
       `reactivity_store.py`, and the guide's table (1.1), section 8 and `Performance.md` say it is protected.
  - [ ] Sphere's three outtake overlay draws run every frame with every fragment discarded unless the record u32
    that skips an entry (Extruded Bubble's box) is used: cost only; if the lead drops that box, record Sphere's cost.

#### N5, background track (one High slot; transitions grouped by what they share; needs are in the matrix, section 2)

**Context**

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
    memory, first-2-seconds frames. Since 26 Dec each row also holds the core's work a frame (passes, draws,
    dispatches, bytes: `Host.work_counts()`), so two tables can say whether the same was drawn.
  - [ ] Step 8 reruns only the rows of the mode being optimised, on Vulkan, as its optimisations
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
  fallback; pre-row profiles moved to Vulkan once). Saver runs (`d1_run`, the live check; the frozen settings set since
  12 Dec) run Vulkan with no flag; pass `--app-arg=--graphics-backend=opengl` for an OpenGL run (`preflip_pack` pins
  OpenGL where a row names none). A frozen build and live run only when the operator calls one.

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
