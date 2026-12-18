# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left. Landed: Neon Lake's Vertex Trace and sky drift following the voice, the terrain's Smooth brush, the
Waveform ribbon idling at half speed with its Studio gradient blocks moving both ways, Select Preset in the context
menu, Ctrl+\ saving the whole screen in script runs, the Waveform ribbon's sides drawn without the lens's warp, and
camera saves that rebuild no context menu. Left: Waveform's 4K display-wide floor cost behind the operator's stalls (VRS
first), the in-process test suite moves onto Vulkan with a review of the tests' waste and design, then a full project
build from GitHub. The boxes own the status.

## Index

- [Boxes](#boxes)

## Boxes

Left from the Kelp Habitat merge, done first:

- [ ] The Debian WSL2 check at ABI 65 (the lead's call; probe the displays first): import, hidden Vulkan drawing, and
  Extruded Bubble with Kelp on Linux.

The operator's items:

- [ ] **2.2 Stalls near the end of a Waveform run** (operator, 18 Dec: "seemed good except near the end I started
  getting a few stalls?"; "Overlap doesn't excuse it"). Their run (12:55-12:57, frame trace on) froze 1.8 s, 1.3 s and
  0.37 s, and 50-90 ms a few times. **Fixed:** the orbit save and the camera reset rebuilt the context menus (1.6-2.5 ms
  of a 5.4-5.7 ms gesture under game60), which read no camera value and rebuild when opened
  ([contract](../Architecture/Settings_Bucket_Persistence_Contract.md#scoped-camera-saves-and-notice-readers)).
  **Measured, not app work:** in every hitch over 40 ms the render thread sat in frame begin or in submit and present,
  and the GUI waited at Qt's sync behind it; the logical clock ran on (161 ticks went by in the 1.8 s). Ruled out: the
  orbit save (5 ms, before the stall), the media lane (longest task 49.7 ms), GC (35 ms), the usage sampler. Not
  reproduced alone, under game60 (nothing over 43 ms after startup) or beside each Vulkan test group alone (36 ms).
  **Open:** a GPU or driver block and a Python thread holding the GIL look the same in the trace, because the
  render-thread stamps are Python slots that need the GIL. Stamp those phases from C++ (the native frame driver already
  sits on `beforeRendering`), so the next stall names its kind. **Cause found (18 Dec, D1 TV and per-pass timing):** the
  operator ran Waveform display-wide on the 4K TV, which my card-sized runs never measured. Display-wide alone it runs
  clean (worst 168 ms at startup, 92 ms at the expand click), but at about 80 % of the GPU, so any other GPU work (the
  test batch then, a game) pushes it into waits. Per-frame GPU at 4K display-wide (`--gpu-units`, hidden, about 80 fps):
  frozen set 4.10 ms, Silk Bands 4.33 ms, Silk Bands at the operator's pose 4.32 ms, Silk Bands with Floor Give 0 4.03
  ms; 7-8 Dec it was 3.2-3.5 ms (`Performance.md`). The floor is the biggest unit (Silk Bands: `floor` 2.0 ms, 0.85 ms
  without Give; `floor_prepass`, the 1920x1080 reflection term, 0.66-0.90 ms). **Next: cut the floor's 4K cost.** VRS
  (operator, 18 Dec: "Would VRS help for this?", "a good idea either way"; rules and verdicts: [Vulkan performance
  research 6.2-6.4](../Future_Work/Native_Core_Vulkan_Performance_Research.md#62-vrs-architecture-rule)): **Landed 18
  Dec (888578b17; modules in `release/`):** the native core's per-draw shading rate (ABI 66: a pass's `shading_rate`,
  admitted where QRhi reports VariableRateShading and the rate at its sample count, logged once per build, 1x1 after the
  pass; modules built on GitHub at ad19ab2a, Windows and Linux); the floor's recipe 2x1 (`WAVEFORM_FLOOR_SHADING_RATE`:
  its ripples run along the rows); the 3D Quality toggle `scene3d.waveform_ribbon_vrs` (Auto, Off, On) as the first
  feature of the quality-feature registry (`core/settings/scene3d_quality_features.py`, membership on the mode
  descriptor, rows on the 3D Quality page and Waveform's page, a departing choice reads Custom), resolved at the
  activation into the frame's `scene3d_vrs` and Waveform's program variant; the A/B's `--vrs` flag deleted. **Measured
  (frozen, display-wide 4K, hidden):** 2x2 cut the floor's work 38 % and the frame's 11 % (ms x MHz; the driver dropped
  the clock 1410 -> 1260 MHz at the same 38 % utilisation, so raw ms barely moved) but coarsened the reflections'
  streaks at 3x (`20261218_vrs_stills_on/floor_vrs_off_on_3x.png`); 2x1 through the toggle (`20261218_vrs21_*`, the Off
  arm by `scene3d.waveform_ribbon_vrs` and the core logging no rate): the floor's work fell 29 % (1272 -> 900 ms x MHz),
  the frame's 8 % (5690 -> 5215), utilisation x clock 8 %, and the 3x sheet keeps the streaks
  (`20261218_vrs21_stills_on/floor_vrs_off_2x1_3x.png`): 2x1 is the recipe. **Then:** the operator measures with and
  without; I measure Silk Bands and the operator's display-wide TV run with and without; the next cuts sought are
  pixel-identical ones (Floor Give, the prepass at display-wide), DLSS and FSR (Scene3D_Quality_Architecture Q5) only if
  none remain. **Operator, 18 Dec:** "You won't need my approval for acceptance since it's a toggle, if I dislike it we
  can rework it and I can just turn it off in 3D Quality no? After it has landed I would measure with and without it and
  then look for other cut areas and consider FSR & DLSS but only if you cannot find pixel identical cuts after VRS is
  in." **Target (operator, 18 Dec):** Waveform at about 40 % GPU or less, fullscreen on the 4090, read with its clock;
  VRS On by default at every tier until then. **Pixel-identical cuts (18 Dec):** per pass at display-wide 4K (frozen,
  VRS Off, `20261218_vrs21_off`): floor 0.92 ms, prepass 0.91, OIT resolve 0.57, sky 0.46, ribbon body 0.25, beads 0.20.
  (1) The sky shaded the whole scene, its run then ended and the floor's run reloaded the 4K 2x attachments to overwrite
  everything below the horizon: the floor now draws first and the sky after it in the same run, at the far plane under
  `less_equal`, so early depth rejects it wherever the floor wrote (D32F keeps the floor's clamp below 1.0); its
  emission, always zero, is no longer added. Proof: native frames before and after hashed by
  `native_stream_player.py --against`: 1138 judged, none changed (the control, `less`, changed them from frame 7).
  Measured visible on D1, display-wide 4K, frozen, VRS on, back to back (`live_check/20261218_sky_vis_before`,
  `_after`): frame work 5606 -> 5143 ms x MHz (-8.3 %), utilisation x clock -7.1 %, sky and floor 1644 -> 1267 (-23 %),
  the pre-pass unchanged; the driver again took it as clock (1485 -> 1380 MHz at 38 %), about 0.31 ms a frame at a fixed
  1485 MHz. Landed with its guard (`test_native_waveform_route.py`). (2) Tried and reverted (18 Dec, 6cf746c7c): a
  stencil mark in a transparency owner's depth (D32FS8) so the per-sample resolve started only on samples a transparency
  draw reached. Frames identical (Waveform 1138, Extruded Bubble 775, `resolve_stencil/`), validation unchanged, but no
  saving on D1 (`live_check/20261218_stencil_wf_old`, `_new`: the resolve's unit 799 -> 825 ms x MHz; Extruded Bubble
  Kelp unchanged, its scene is captured, so its depth is read and it never took the mark): the unit is the whole run the
  resolve opens on the scene (the resolve, the ribbon light, strays, bursts, bead glow) with the 4K 2x scene's reload,
  and discarding empty samples was never its cost. Next candidates: the scene's reload around the transparency run (its
  own render pass borrows the scene's emission and depth), the Vulkan clear draw at the scene's first run (a whole 4K 2x
  draw where a pass clear would do), the pre-pass (0.9 ms), the floor's fog volume read twice. Evidence:
  `visualizers/waveform_ribbon/live_check/20261218_gpu_units_wide*`, `20261218_vrs_*`, `display/d1_run/20261218_tv_*`.
  Evidence: `.artifacts/evidence/display/d1_run/20261218_stall_*`,
  `.artifacts/evidence/visualizers/waveform_ribbon/live_check/20261218_stall_game60`.
- [ ] **2.3 Extruded Bubble and Neon Lake: the VRS toggle and two pixel-identical cuts** (operator, 18 Dec: "VRS can
      still be tried on EB, remember it is a toggle, I can turn it off myself easily if it is genuinely lossy, I've
      found you overfear the results from VRS extremely often." "Let's two more significant pixel identical cuts
      (including toggle VRS) on EB and Neon. Then Linux WSL2, then a full build and while the build goes you start on
      the test suite. Be sure to document any other potential cuts you eyeball as you work for later on possibilities
      and any useful measurements. You can go back to offscreen runs now if the results match."; "EB Kelp is very
      visually good though so we must be careful for pixel matches"). Order: this box, then WSL2, box 5's build, box 4
      during it. **VRS:** each mode joins the 3D Quality feature `vrs` (`core/settings/scene3d_quality_features.py`;
      Auto On at every tier, its own `scene3d.<mode>_vrs` value and row), its coarse passes chosen from its profile and
      judged at 3x; references and replay draw at full rate and the VRS-off variant stays today's exactly, so L never
      moves. **Profiles (D1, display-wide 4K, 18 Dec; ms a frame, `live_check/20261218_*`):** Extruded Bubble frozen
      6.83 ms at 2760 MHz, 66 % (18855 ms x MHz): the glass run (shells, clusters, beads, trails) 3.60, near defocus
      1.11, backdrop 0.80, shafts 0.77, probe prefilter 0.28, glass resolve 0.19; Kelp Cathedral (preset 9) 4.74 ms at
      2775 MHz, 45 % (13161): the kelp run (leaf, stem, rock, backdrop, specks) 1.87, shafts 0.95, the glass run 0.51,
      probe prefilter 0.28, kelp edges 0.25, kelp shade sweep 0.20, glass resolve 0.16; Neon Lake frozen 3.96 ms at 1080
      MHz, 35 % (4279): the scene run (sky background, basin pre-pass, mirror lines, basin surface, skyline, sky body,
      shaft source) 3.18, rays 0.18 and 0.15. Waveform for scale: 5143 ms x MHz after the sky cut.
  - [x] **EB VRS toggle, landed (18 Dec; Sonnet audit clean; the stored EB L is refused for stale recording provenance,
        so off is proven structurally: same 3-tuple variant, no new parameter, no rate).** `scene3d.extruded_bubble_vrs`
        (Auto On), `extruded_bubble_program.SHADING_RATES`: shafts 2x2, backdrop 2x1, kelp_rock 2x1; the glass at 2x1
        stepped its rims at 3x, so it stays at full rate. Off, the variant and the parameters are today's (presentation
        features default False; the key is carried only while on). Kelp Cathedral (preset 9), display-wide 4K on D1,
        hidden: off 4.659 ms at 2760 MHz (12860 ms x MHz, util 44 %); on 3.898 ms at 2512 MHz (9793, util 36 %): -24 %.
        Shafts unit 2620 -> 710, kelp run 5178 -> 3913. 3x sheets:
        `extruded_bubble/live_check/20261218_ebvrs2_kelp_stills_on/eb_vrs2_off_on_3x.png`. Neon Lake: no VRS (stars
        under 2x2, shader-drawn neon lines; the sky at 2x1 at most), pixel-identical cuts instead; its scene run (3.18
        ms) splits on Vulkan only by ablation, never on the OpenGL fallback (operator, 18 Dec). Eyeballed for later: the
        shafts already render at half size (their 0.95 ms is the light-grid march: fewer steps where the grid is empty);
        `kelp_edges` already discards smooth pixels.
  - [ ] **Neon Lake: the sky behind the basin (next candidate, 18 Dec).** As Waveform's sky after its floor (-8.3 %):
        `sky_background` shades the whole screen first, then the basin covers its lower part. Every scene pass blends
        "alpha" and the prepass's "occlusion" blend scales the sky by (1 - a) under the basin, so the sky may move after
        the opaque basin at the far plane (`less_equal`, no write) only where the prepass's alpha is exactly 1 and its
        depth marks every such pixel; read (18 Dec): the prepass writes depth wherever `distanceFade >= 0.001` with
        alpha = the fade (`neon_lake_basin_program.py` ~785), so the sky shows through the basin's fading horizon and a
        plain reorder is not identical; it needs the opaque core (fade 1) marked apart (a stencil bit or a second
        depth-only draw), without moving what the skyline and marks test against. Then prove with
        `native_stream_player --against` and measure the scene run unit (6) hidden on D1.
  - **Neon Lake's scene run split by ablation (Vulkan, hidden, D1 display-wide 4K, frozen; 18 Dec).** Neon is light: ~35
    % at ~1.1 GHz, frame 3.5-3.7 ms (~4000 ms x MHz), scene run (unit 6) ~3600. Without the basin surface 2480 (the
    surface is about a third); without mirror lines 3273 (~9 %); without the sky background no change within noise (so
    the sky reorder above is not worth its marking). At this load the clock ramps, so each arm reads ms x MHz, back to
    back. The surface (box 8.3 already took its depth write) is the one target left there: shader work. Evidence
    `shockwave_grid/live_check/20261218_neon_abl_*`.
  - [ ] **Next pixel-identical cut: skip the near layer when no bubble is near the lens (EB `near_defocus`, 1.11 ms of
        6.83 on frozen; 18 Dec).** `near_layer` is 1 whenever any shell exists (`extruded_bubble_values.py` ~438), so
        the near draws and `defocus_gather.frag` (64 + 32 taps, whole frame) run even when nothing draws there. A shell
        enters the near layer only when `aExtra.y < 0.5 && coc > 1.5` after `ebLens` (`extruded_bubble_glass_glsl.py`
        ~52-60; clusters likewise): mirror `ebLens` on the CPU, conservatively (a margin), and gate `near_layer` on it.
        Prove an empty near layer composites to the scene exactly (`native_stream_player --against`, EB frozen and Kelp)
        and first count how many frames have no near shell (the gain is those frames only). Ruled out: a coarse-mip
        early-out in the gather, since Vulkan's odd-size linear-blit levels (3840 x 2112 is odd at level 6) can drop
        texels, so an all-zero coarse level proves nothing. Ceiling (hidden, D1, frozen, 18 Dec): the unit is 1.12 ms of
        a 5.52 ms frame at 2760 MHz (~20 %); with `near_layer` forced 0 the frame is 4.67 ms against 5.52 and 5.61 for
        two baselines either side (12949 against 15221 and 15494 ms x MHz: -16 %; `20261218_eb_near_{base,off2,base2}`).
        Tried (18 Dec) and reverted: a CPU gate mirroring `ebLens` (circle over 1.25 px, near-plane crossings and
        clusters always near) was pixel-identical (3684 frames, `extruded_bubble/near_gate/20261218_*`) but never closed
        live: the defocus ran on 3645 of 3645 frames, since with focus 4.2 any bubble whose front is nearer than ~4.1
        units passes 1.5 px, and frozen always has one. The real cut is the gather's extent: scissor `near_defocus` to
        the near shells' projected bounds grown by the widest circle (computed on the CPU, carried to the DefocusStep;
        outside it the composite adds nothing, so identical). Core: an ABI field and a native build.
- [ ] **2.4 Native / DLSS / FSR, next session, with the other cuts spotted** (operator, 18 Dec: "add DLSS and FSR to the
      docs/plan if any modes can use it properly since 4K is the biggest cost increaser. It will be Native/DLSS/FSR. But
      only implemented next session with other cuts you spot. Again it is OPTIONAL and will be Native by default so
      "lossy is not a negative for it" but care has to be taken how we implement it for each mode. Ghosting or
      distortion are the things we wouldn't accept from it if noticeable."). The design is [Scene3D_Quality_Architecture
      section 5](../Future_Work/Scene3D_Quality_Architecture.md) (the Render Method row, Native by default, MSAA hidden
      while a reconstruction is active, each mode admitted on its own). Per mode before any code: a temporal upscaler
      (DLSS, FSR 2/3) needs depth and per-pixel motion vectors, which no mode writes today, plus reactive or
      transparency masks for what has no stable depth (Waveform's OIT ribbons and sparks, Extruded Bubble's glass,
      specks and shafts, Neon Lake's thin neon lines and rays): these are the ghosting and shimmer risks, judged in
      motion at 3x; a spatial upscaler (FSR 1) needs neither and cannot ghost, only soften, so it is the first candidate
      where a mode's motion vectors are not worth their cost. Integration is the native core's (Vulkan first; NVIDIA's
      SDK through Streamline or NGX, AMD's FidelityFX SDK; licences and their size in the release checked first), Linux
      at parity where the SDK allows. Measure each against Native at display-wide 4K on D1 (`live_check --gpu-units`, ms
      x MHz).
- [ ] **4. Run the in-process suite on Vulkan, the default**: [Hygiene's box](Hygiene.md). At the same time, examine the
  tests for waste, churn, excessive length and poor logic or design, and fix what is found or record it there. Replace
  brittleness with durability where it fits (operator, 18 Dec): a test proves a setting works and functions, never its
  exact value; exact values stay only in reactivity work and its hashes
  ([Test_Durability](../Guides/Test_Durability.md)).
  - [ ] **Tools still on OpenGL (survey, 18 Dec; read-only).** Must migrate to the Vulkan hidden host
        (`rendering/native/hosts.py::HiddenHost`, the core's readback as in `native/core/python/host_check.py` and
        `tools/visualizer_replay/native_stream_player.py`): the two GL hidden hosts everything else leans on,
        `tools/expanded_visualizer_evidence.py` (`HiddenDisplayHost`, QOpenGLContext; raises off OpenGL at :294; pin
        :773) and `tools/onboarding_preview_foundry.py` (same host, pin, pops `QSG_RHI_BACKEND`); their dependents
        `now_playing_edit_sheet.py`, `expanded_display_styles_evidence.py`, `card_surface_capture.py`,
        `qtquick_achievement_pulse_smoke.py`, `neon_lake_capture.py` (check whether its snapshot builder needs the GL
        host), `native_schema_check.py` and
        `visualizer_replay/{coverage_windows, engine_main_cost, engine_read_audit, live_engine_cost, live_engine_gate}.py`;
        the replay tools pinning `backend="opengl"`:
        `visualizer_replay/{owner_production_replay, owner_worker_gate, spectrum_filter_diagnostic, native_record_identity}.py`;
        defaults to flip to Vulkan: `owner_render_parity.py --api`, `bubble_particle_brightness_probe.py --backend`;
        check `overhead_baseline.py`'s pin and `native_stream_cost.py`'s branch guard. Legitimately OpenGL (they measure
        the fallback): `conventions_identity`, `compute_pass_identity`, `gl_object_ledger`, `gpu_load_generator`,
        `bench_stability`, the `labs/*` GL probes and the unhosted `qtquick_*_smoke` widget smokes (move them to the
        hidden host only if Vulkan coverage is wanted). Order: the two hosts first (one shared Vulkan evidence host),
        then their dependents, then the pins.
- [ ] **4.5 Reactivity captures name what they digest, then Extruded Bubble, Neon Lake and Waveform convert by
  adding only what is missing** (operator, 18 Dec: "Is it possible for us to update the hashes by running only the new
  and missing content and adding that? And doing it with the names you suggested for easier future reference? ...
  Captures cost no usage after all and should be relatively short ... and quick to prove"). Not possible today, so
  this box builds it first. The rule is [Fast_Reactivity_Baselines 11.2](../Guides/Fast_Reactivity_Baselines.md),
  but the tooling never got it:
  - the producer (`native_record_identity.py`, the digest class's `add` and `entry`) digests the record, settings,
    card and blocks as whole packed bytes and stores no `names`;
  - `reactivity_store.py` reads `names` (`not_judged`, `judged_columns`), but nothing writes it;
  - `store_run` replaces a whole run.

  A capture taken now would be one more unnamed set, stale again at the next feature. These three modes are the ones
  whose stored L judges least: Extruded Bubble's geometry only, while Neon Lake (`shockwave_grid`) and Waveform Ribbon
  judge nothing, because their record layouts gained members and they have no geometry arena.
  - [ ] **Named digests.** Each column is digested by name:
        - settings by key (key and value over the run's keys);
        - the card by key;
        - each block by its members' values (the passes' block layouts), not its packed bytes;
        - the record by its members' values (the schema's layout fields).

        The entry stores `names` (settings keys, card keys, each block's members, record members, the count of
        variant parts). A compare digests the run over the stored names only. A stored name the run lacks differs. A
        name the run adds is left out, held at its off value (its `Needs` off, else its canonical default), and a run
        that sets one otherwise is refused before replay. Geometry stays whole. Tools tests:
        - adding a block member, record member, setting or card key moves no column;
        - a removed or renamed one differs;
        - a newer setting that is not off is refused.
  - [ ] **`--store convert`** (one entry, or `--stored`), additive. It replays each stored entry once, L only, and
        requires every column the old capture judges to be identical at every input (Extruded Bubble: the geometry).
        It then writes the named columns into the same key, keeping its geometry, provenance and readable key (role,
        recording, window, run: `canonical`, `window:eb_shell_radius_excursion`, `branch:deep_light`, and so on). Any
        judged difference refuses the conversion and stops at the first differing input for the operator. The old file
        is kept beside the evidence. P is not re-captured.
  - [ ] **Neon Lake and Waveform prove by P first.** Their old L judges nothing, so their accepted behaviour is proven
        by their stored Vulkan P on the same material, newer features held off:
        - pixel identity (Waveform's accepted speckle rule applies) means the state the pixels came from is the
          accepted one, and L then converts;
        - a P difference stops their conversion and goes to the operator with its first differing frame.
  - [ ] **Run them**, in the background (captures cost no usage; operator's standing rule: short and quick to prove),
        one mode at a time, each a fresh `--store convert --stored --layers L`. Stored wall times: Extruded Bubble L 14
        min (13 entries; its stale variant-b sentinel is recaptured here, closing that SideDefects entry); Neon Lake P
        19 min, then L (195 entries); Waveform P 6 min, then L 3 min. Then a plain `--store compare --stored` per mode
        must say IDENTICAL on every column.
  - [ ] **New features after this** get their own named sentinel or window admitted (2.3, 4); older entries are never
        re-taken for them.

- [ ] **5. A full project build from GitHub** after the WSL2 check, box 4 starting while it runs (operator, 18 Dec:
  "Then Linux WSL2, then a full build and while the build goes you start on the test suite"): both products, Windows and
  Linux, through `tools/github_remote_build.py` from the pushed commit, run in the background and its artifacts checked.
