# N5.6 Extruded Bubble native port - P, T and C, then register (successor 3, module 8bf270aa7, ABI 47)

started 2026-11-28. Newest first.

- 28 Nov (abb1, 2): the settings call's own cost (any real change: Settings edit, preset, mode start). Measured on
  the real core, hidden Vulkan host, EB placed from af548's deliveries (scratch/abb1/core_settings_cost.py):
  composite_mode_settings 9.03 ms changed, 0.44 ms unchanged, 0.32 ms parse; the brief's 32.7 ms is mode_blocks',
  which also parses the program and packs. Python: settings_json 1.6 ms, settings_values 1.6-2 ms. Cause: check(),
  packSettings and drawSettingNumbers asked declares()/drawNames() (a scan of all 38 passes) per name, the unfilled
  part scanned the 137 record fields and converted names to QString per member (1776), packSettings looked every
  name up in every pass. C++ (mode_content.cpp): one ProgramNames index per call (declared, drawn, triggers, each
  member's passes), record fields hashed once, settings' names as a set. READY FOR BUILD; re-time with
  core_settings_cost.py (target a few ms).

- 28 Nov (abb1, 1): Auto Rotate no longer touches the settings. The camera's pose (uViewToWorld, uEye, uSunBelow on
  every scene program; uWorldToView, uSunScreen on glass/trails; uWorldToView on specks: 42 members) moved from the
  settings to the record (schema version 2, mat3 fields), encoded from the drawn snapshot (NativeSchema.encode_drawn:
  the card's geometry for uSunScreen; the route and the identity reference use it). The settings compute the lens
  alone and are memoised on the parameters they actually read (43 names): floor_snapshot, turn, tilt no longer miss
  the cache. L IDENTICAL (studio_growing_pains 8 s, 586 frames, settings 895 names); settings computed once in 587
  syncs, sent to the core once; per frame settings fn 0.08 ms, pose 0.07 ms, scene memo 0.01 ms (was a scene_knobs
  miss every frame). Python-only, but ships with the C++ box: live T after the build.

- 28 Nov (af548, 7): native EB 7 fps attributed. --profile-cpu live run (live_check/20261128_t_native_vulkan_profile):
  40.5 of 65.7 s of the GUI thread in _srpss_native_core.composite_mode_settings, 863 calls, 47 ms each, GIL held.
  The operator's preset has Auto Rotate, so the camera settings change every frame (trace: sent_bits 2 on 1144 of
  1145 syncs) and every frame re-admits 937 settings. ModeProgram::check/packSettings look each name up in every pass
  by a linear member scan (38 passes, 1776 members): GPU-free mode_blocks (check + pack) times 80 ms a call offline
  (scratch/af548/blocks_cost.py over a native_record_identity run). The render thread's 66 ms is the GIL wait
  (its trace and afterRendering slots). Frame trace: GUI commit->present 73 ms; render before_rendering->render_pass
  67 ms. C++: BlockLayout name->index hash (member(), BlockValues::set), the check's field names hashed once,
  setSettings skips admit for unchanged settings. READY FOR BUILD. Python: member_name memoised (3.7 s of the 65 s).
  Native OpenGL T is not possible: the native route is Vulkan only (bootstrap.native_visualizer_route_wanted).

- 28 Nov (af548, 6): T on Display 1 (90 s, --load none, anything_mixed2, operator preset, live_check/20261128_t_*):
  Python route (OpenGL) 82.1 fps, swap 11.66/14.97 ms, render 10.14/12.81, late 0.2 %, usage collect 28.45/36.81.
  Native route (Vulkan) GROSS: 7.0 fps, swap 149.4/223.4, render 65.75/72.58, late 100 %, usage collect 230/235,
  compute_geometry_holds 9 (native_live.json, new live_check atexit hook). Waveform native Vulkan control 49.3 fps,
  render 2.83 ms: EB-specific, not attributed yet. Stream-speed trace (logical runtime, route-independent) p9 matches
  the 22 Nov archive; p1 corr lower (+0.73/+0.85/+0.71 vs +0.91/+0.93/+0.81), archive predates 76babf089 (authored
  speed range). Deadline test fixed: partner patched to a Python-only mode (EB became native); control = 549<549 seen.

- 28 Nov (af548, 5): C round (native_stream_cost.py, l_human_heavy1_base, 240 frames each, n5_6/20261128_cost):
  whole surface record median/p90 ms - card 630x420 GL 3.50/4.25, VK 2.32/2.65; 1440p (2560x1408) GL 9.54/10.38, VK
  9.22/10.26; 4K (3840x2112) GL 17.23/20.28, VK 18.43/20.45. Per-pass units are truncated: GpuTimer::kMaxScopes 32
  timed only drift, probe faces and shafts (over_capacity). C++: kMaxScopes -> 256 (gpu_timer.h), READY FOR BUILD;
  the tool now checks every_unit_timed (seen failing on 85f1baf9). turned3 eye check clean. Lens-shift odd run: bubble
  quads cut on vertical lines in Python and native alike (harness-only shift, product zero), not a port defect.

- 28 Nov (af548, 4): turned1 drew zoomed 1.5x: extruded_bubble_values.card_geometry took framed_aperture_scale of the
  physical viewport extent; the Python renderer uses the oriented frame's (logical extent). Fixed (Python, no C++),
  test over quarters 0-3 with a mutated-module control. turned1 106.9M px max 201 -> 6.08M px max 38 (speckle class),
  eye check clean. Lead scope change: turned cards are a look-over only, no parity chasing. odd 5.61M max 39, odd +
  lens shift 5.31M max 33 (speckle class). Harness committed (placements, --placement, native_stream_cost.py).

- 28 Nov (af548, 3): the turned rerun was still refused: a second drop, _ModeContent.shown_card in
  rendering/quick/visualizer/native_route.py also kept MODE_CARD_KEYS only. Fixed the same way (Python, no C++), route
  test in test_native_devcurve.py over quarters 0-3, negative control seen failing (1-3).

- 28 Nov (af548, 2): defocus cap on a 4K-sized near layer (3840x2112, 24 inputs, 85f1baf9): Vulkan level 5 and 9
  (cap) drawn, 10 refused; OpenGL 9 drawn, 10 refused; margin 5 levels at aperture 1 (level 4), 4 at ~0.5. Evidence
  n5_6/20261128_defocus_cap_4k. Turned-card run found a PRODUCT defect: rendering/native/mode.py _card serialised
  MODE_CARD_KEYS only, dropping scene_oriented/scene_from_window, so the core refused every turned frame of an
  oriented program (EB, Waveform) and the mode faded out. Fixed in Python (no C++) + test with negative control.
  Harness: owner_render_parity placements odd/turned1-3 (ODD_EXTENT 422x282, rotation map), refusal reasons printed;
  native_record_identity --placement; devcurve_check Scene.place recomputes the oriented frame for the player.

- 28 Nov (Opus Medium af548, "Open code" box, line 188): started. WIP cb5903959, merged aae4c e1370f4c5; module
  85f1baf9 + rcc copied from a5f08. Order: turned-card run -> odd/padded targets -> defocus cap on real 4K card ->
  C deliveries 1440p/4K + cost round LAST (lead on Display 1 ~30 min). Speckle accepted: not chased.

- 28 Nov (aae4c, 2): registering EB made test_every_native_mode_is_bound require EB's packs in the R-210 derivative
  guard, which found 14 late derivatives (each glass/backdrop/blur/trails pack): basinWater's fwidth(hit) after its
  abyss return, implicit-LOD texture(uBackground/uSource) after the glass's discards and returns, fwidth(u) in the
  wake's strand loop. Fixed in the shared Python texts + rebaked packs (no C++): footprint before the return (a lane
  below the horizon lends the horizon's hit), textureLod(..., 0.0) on the single-level linear samplers (same texel),
  the strands' coordinates and widths before the loop. Guard over EB's packs: 14 failing before, 0 after. Not
  pixel-verified: changes only where the derivative was undefined (horizon quads; Vulkan's discarded lanes, R-210's
  mechanism, a candidate for part of rule (b)'s and defect 3's draw-side residual). Refs made before this differ
  there: regenerate before P. Then the registration as its own tip commit (held out until T, playbook 18).

- 28 Nov (Opus Medium aae4c, close-out): merged a3617 (587dfde6d). Order: reconcile the box vs this journal ->
  side-defect rulings -> held-key fix -> registration (own tip commit, held out until T) -> report. Rulings by
  reading: rebase at min capacity ACCEPTED (differs only in rows Python's _allocate zeroes / past the drawn count);
  drift_out relayout edge ACCEPTED (every layout change carries a new step, so every family redispatches its drawn
  rows); probe cube without depth ACCEPTED (glints pass LESS vs the backdrop's 0.9999 within ~166.7 units at n .05 /
  f 200; the world's diagonal is ~53); near layer with no shells ACCEPTED (same gate both sides); held key a REAL
  DEFECT: a kept family named the old key but carried the new descriptor's capacity/carry/groups, so its compute read
  past the kept key's rows. Fixed in Python (no C++): the kept path carries the kept lineage's capacity (bounded by
  the new descriptor's, whose output region the draws read), carry and groups; test with control seen failing.

- 28 Nov (Opus Medium a3617, defect 3 bounded attempt): NO product fix. Both-renderer controls (hh1 8 s, OpenGL,
  live Python, module 85f1baf9; n5_6/20261128_glass_speckle_controls/controls_8s.txt): the glass speckle lives in the
  refracted background (nobehind: L>3 4,849 -> 713), fed by the specks (nospecks 440) and only by the drift
  material's per-mote displacement (nodrift 449, nodisp 534; progress alone is fine). Probe/mip chain ruled out
  (noprobe 2,887). The drift compute itself is NOT the cause: the drift_out buffers of both renderers read back at
  steps 61 and 137 are bit-identical for chains, snow and specks (drift_out_compare_step*.txt), and each frame draws
  the same step on both (frame_step_alignment.txt: frame i draws step i+1); a lag probe (displacement a fast
  function of the newest step) stays at the floor. So the difference is draw-side: identical per-mote displacements
  drawn into the speck/snow positions give different pixels (uniform offsets do not), cause not found inside the
  bound. Per the operator's bound this is the D12 residual; P is not closer (unchanged, no product code changed), L
  unchanged for the same reason. Side defects fixed (tools only): make_junction accepts the same junction another
  process made first (test with control seen failing); --windows reads a window's optional reasons. Next if ever
  reopened: the speck vertex path with real displacement (driftWallFade, scene inlet fade), native GLSL 460 vs
  Python text of eb_specks.vert.

- 28 Nov (8, successor 4): module 85f1baf9 (5396351bb). Defect 2 confirmed drawn
  (n5_6/20261128_defocus_level_drawn): real EB program, Vulkan, smoke first 60 inputs with u_defocus_level forced;
  near layer 640x448 (old cap 4, new 7). Old module 8bf270aa7 at level 5: every frame black (refused); new at level 5
  and 7: drawn. Not a real 4K card (player window 1920x1080@1.5). Defect 3 NOT started (context limit). Next for
  defect 3: Python's references draw the same BUBBLE_FRAGMENT, so the refs made before 7a089950b carry R-259's random
  snow depth: regenerate refs (refs_lane.py) on the fixed source, then rerun P hh1 60 s, then root-cause what remains
  (speck glints, highlight discs; near-layer 2-3 level ties). OpenGL speck-glint residual after that.

- 28 Nov (7, successor 4): R-259 entry + index row, commit c22cdaac2. OpenGL two-run re-measure on
  l_human_heavy1_base 400 inputs (n5_6/20261128_opengl_self_after_snow_fix): NOT 0. Fixed: 324/400 differ, p50 254
  px, mostly 1-7 levels (two at 30, 38), scattered speck/glint pixels; with the snow fix reverted: 342/400, up to 255
  levels (most 114-164). So the snow cause hit GL too; an OpenGL-only remainder is a separate cause (not chased).
  Defect 2 FIXED in C++, commit 5396351bb (NEEDS BUILD): defocusReadLevelCap = chain's last level less two (was the
  even-built levels less two), mirror post_stages.read_level_cap, decisions doc marks the 15 Nov line superseded (an own
  downsample would differ from Python's glGenerateTextureMipmap on GL too). 4K expanded card: cap 4 -> 9. Refusal now
  only below aperture ~1/60. Test test_the_defocus_read_level_cap_is_the_layers_chain_and_admits_every_level_python_
  reads (sweep FOV ends x cards x apertures down to 1/32; control: the even-built cap refuses 3840x2112 at 0.5;
  failed on the pre-change source). Evidence n5_6/20261128_defocus_cap_chain. Defect 3 not started (waits on build).

- 28 Nov (6, successor 4): defect 1 (Vulkan run-to-run) FIXED, commit 7a089950b, Python + packs only, no C++.
  Cause: BUBBLE_FRAGMENT writes gl_FragDepth, but its marine-snow exit (#ifndef NEAR_LAYER, vExtra.y) returned
  without writing it -> undefined depth (GLSL) -> the glass pass's "less" test against the scene depth rejected snow
  at random. Chain: snow-only still differed; fixed snow inputs still differed; forcing the test to pass (FragDepth 0,
  gl_FragCoord.z, beads depth "always") made runs 8/8 identical; sync validation clean (only Qt VUID-12478). Fix:
  snow writes sceneSphereDepth(front, uProjection). Test: test_every_exit_of_a_depth_writing_glass_fragment_writes
  _its_depth (negative control failed pre-fix: BUBBLE_FRAGMENT, eb_beads, eb_shells 1 unwritten exit each). Proof:
  two Vulkan runs on l_human_heavy1_base, 400 inputs, identical 400/400
  (n5_6/20261128_vulkan_self_identical). Not verified: GL 3 px floor re-measure, P vs ref after fix.

- 28 Nov (5): noise floor on fresh 30 s delivery (n5_6/20261128_rule_b_noise_floor_30s): GL floor p50 0 max 3 px
  1 level; Vulkan self 2576/2586 frames past 1 level (p50 68 px, max 149); rule (b) p50 4,310 px max 150: FAIL.
  Refs: lane 1 done (hh1 60 + 30 x5 + 4 alternates, ragdoll block sizes, ns dd 6,7), lane 2 done but ns dd 0,2,3
  (running). P hh1 60 s vs new ref (n5_6/20261128_p_human_heavy1_60s): 5,500/5,503 differ, 21.6M px, max 168 at
  input 4022, on bright speck glints/highlight discs (crops look identical by eye): FAIL. L set not run (module not
  final: rule (a)/(b) fail). No C++ changed by me.

- 28 Nov (4): 7 deliveries regenerated, all IDENTICAL at L (D:/Temp/Scratch/SRPSS/n56_deliveries/l_*; logs
  n5_6/20261128_deliv_*/run.log): 3 base 60 s, light_type0 x3, ragdoll b. Scene depth: native-only control SAME as
  the smoke (n5_6/20261128_scene_depth_control); without depth the core refuses ("transparency target 'glass': its
  owner 'scene' is a surface-sized scene target with depth"; 20261128_scene_depth_no_depth) -> DECIDED keep the scene
  depth in both (omitting needs a C++ contract change for no gain: nothing writes scene depth before the glass, the
  sorted packs already drop gl_FragDepth). Running: lens shift 0.07,-0.05 3 s both placements (20261128_lens_shift),
  noise floor on l_human_heavy1_light_type0 (scratch/n56b_noise/hh1_light_type0_30s). Next: refs lanes.
  Lens shift (0.07,-0.05; n5_6/20261128_lens_shift): display 4,795,577 px max 39, overscan 4,795,390 max 39, vs zero
  shift 5,019,698 max 55: no added difference (rule (a) still FAILS as at zero shift, so not a strict proof).
  Aperture vs defocusReadLevelCap (scratch/n56b/aperture_cap.py, real functions): at aperture 1 the 4K expanded card
  (3800x2100 -> 3840x2112, cap 4) reads level 4 = cap, no margin; a world zoomed in (aperture <= ~0.54 there; level 5
  at optical >= 3862 device px) goes past the cap -> native refuses + fades out, Python draws. DEFECT for the lead.
  Turned card: no rotation run in owner_render_parity/native_stream_player (harness feature needed). N3.9: native
  drift header zeroed on re-creation -> fresh restart from the published history (reading only, no proof).
  Refs lane 1 running (bxq2jtg4a): hh1 60; hh1 30 x5; hh1 alternates; ragdoll block sizes; nightsolong dd 6,7.
  Lane 2 to start when the noise floor ends: nightsolong 60; ragdoll 60; nightsolong 30 x5; ragdoll 30 x5; ns dd 0,2,3.

- 28 Nov (3): smoke done (n5_6/20261128_rule_a_input0): input 0 drawn on all 4 runs (a: 187 px at 1 level;
  b: 73 px at 3; was 252,112 at 211). Rule (a) still FAILS: 372/404 EB frames (a), 369 (b); 2-3 level ties not on
  edges + pixels up to 55 (a) / 31 (b), speckled inside near-layer bubbles + scattered. R-258/R-256 committed.
  Music response (n5_6/20261128_music_response, 4 traces, route-independent sim): correlations below 22 Nov on
  human p1 (newborn 0.91 -> 0.73, 5-15 s 0.93 -> 0.85, older 0.81 -> 0.71), others close. NEXT, in order (2 procs):
  scene-depth native-only experiment (scratch/n56b/no_depth_run.py ... --native --native-only --against
  20261128_rule_a_input0/native_render_parity.json) BEFORE refs (a Python depth change re-keys refs); lens-shift
  run; noise floor on a fresh delivery; refs via scratch/n56b/refs_lane.py (jobs listed in the final report).
  C needs deliveries at 1440p/4K card sizes + a cost round in the player: not built.
- 28 Nov (2): rule (b) noise floor on smoke_hh1_8s (old delivery, 586 drawn; evidence
  n5_6/20261128_rule_b_noise_floor/): OpenGL floor tiny (gl1 vs gl2: p50 0, max 4 px, 1 level). Vulkan NOT
  self-identical: vk1 vs vk2 differ on 585/586 frames, p50 33 px (max 186), up to 147 levels, isolated pixels on
  specks/snow (look_*.png) -> a Vulkan determinism defect (drift/specks?), not root-caused. Rule (b) vk vs gl:
  p50 2,707 px (grows 1,271 -> 3,922 by third), max 145 levels: FAILS the 2x-floor rule. Scripts
  .artifacts/scratch/n56b/noise_floor.py, vk_self_look.py. Smoke rerun: display/b/overscan now draw all 594 (no
  serial errors). Deliveries lane A running (scratch/n56b/deliveries_lane.py; logs in 20261128_deliv_*/run.log).
- 28 Nov (1): merged ac0cda3c8 + main; copied release/native_module (8bf270aa7, ABI 47) and scratch n56key.
  Order: rule (a) smoke -> R-258 + R-256 note -> rule (b) noise floor -> 7 deliveries -> 18 refs + 12 alternates
  -> rest of P/T/C -> side defects -> L set last.
  Done: 9f08b7df8 wake listener on new core/threading/listener_threads.py (policy test green; HEAD control failed);
  e01f125b9 DRIFT projector per stream (label namespace) + test, HEAD control failed;
  4b5025f64 owner replay opens the in-process arena per planned run (the overscan run failed every frame with
  "drift serial went backwards" on the display run's projector) + test with control.
  First smoke (display run, before the harness fix): 594 drawn, 5,019,698 px, max 55 (was 211). Rerunning both
  placements -> evidence n5_6/20261128_rule_a_input0, log .artifacts/scratch/n56b/smoke_rule_a.log.
- 28 Nov (measure agent): N5.6 defect-3 measurement started
