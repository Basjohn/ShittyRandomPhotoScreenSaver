# N5.2h switch box, Fix 7 (replaces the core warm entry), agent a753cf2202b0e8cde
started 2026-11-28. Merged a37b0 (6b7e6fb02) and a528d (9c5e4b77c). Their journals are in git history of this file.
Order: 1 map OpenGL in transition import closures; 2 cut it; 3 Jigsaw geometry on the product path;
4 measure every warm unit (bytecode cached, <=8 ms); 5 fresh-process guard + control; commit.
Carried from a37b0: no C++ warm entry (pipeline build is not the stall). Jigsaw 94 ms on GUI thread in the probe.

Done (commits): 57408bd8c lazy PyOpenGL in the GL modules transitions import (fresh-process guard + control);
90cb72cd7 portable conversion ~4 ms/program; 8da337cf1 Jigsaw COMPUTE preparation guard + control;
a2394c0ef shared/own warm modules one per unit; 877f857ac six 3D transitions' programs as cached pieces
(motion texts via scene3d_motion_sources one unit ahead, cached_call pieces; texts byte-identical).
Result: max warm unit 2.3-6.1 ms over 28 transitions (before 100-122 ms), OpenGL never loaded.
Evidence: .artifacts/evidence/native_core/n5_2h/20261128_fix7_warm_units/ (before_after.md, probe JSONs).
Open, not this box: capillary_bloom run start builds 2 texts; membrane/page_curl run start ~11 ms, crumble ~9 ms.
Native capture tests unverified here (no .pyd in the worktree). No C++ changed. Nothing pushed.

Follow-up 1 (smoke off the primary): 6325396de: render-node smoke --screens; the default is every non-primary screen, never the primary.
The topology plan uses the first two non-primary screens. The tests skip without enough of them. The lead runs the subprocess tests and the inverted control on D1.
Follow-up 2 (GL first-frame stall): attributed by an invisible 2160p session on D1 (tools/preflip_pack.py).
It is cold GL compile+link of each run's own programs on the render thread at its first record (the native driver's
beforeRendering, the AFTER_SYNC->BEFORE_RENDERING gap). Qt's qtshadercache writes line up with the run starts. It is cache state, not order:
cold 112.9 (glass_shatter) / 162.1 (liquid_lens) / 65.8 (crumble) / 41.6 / 38.5 ms; with the cache warm 14.3 / 9.9 / 10.2 / 9.5 / 13.8.
One link (~150 ms) cannot be split into 8 ms render-thread units, so the fix is C++ and ready for build: 2c1acbbb1.
gl_warm.cpp: its own thread and QRhi on an offscreen surface (default format). It links each queued stage set, and Qt writes its binary.
The GUI side is one warm unit per transition after the resolve (gl_warm_sets reads its packs: max 4.1 ms, crumble). OpenGL only.
getattr fallback: the current ABI 45 .pyd warms nothing. Guard tests/test_native_gl_warm.py (96): every route variant's pipelines are warm sets.
Controls: a fragment-only enumerator; Vulkan and an earlier build queue nothing. Mutations seen failing: populations dropped 6 F, unit off 6 F.
Not verified: the warmer itself (no build), the after numbers on the built .pyd.
Side defect: OpenGL is loaded at saver startup (an owner that is not a transition).
Evidence: .artifacts/evidence/native_core/n5_2h/20261128_fix7_gl_first_frame/.

Follow-up 3 (lead's cold OpenGL session on 2d8ac594: rows 1,2,4,5,8 fail): every warm set's cache key equals the render's (same GLSL, variant A).
Two causes. 1) The core's own on-demand programs were in no program's packs: scene_clear1/2, composite_opaque(_glow), environment, bloom x3, mip_box_rgba8, storage_clear/copy.
They were linked cold at glass_shatter's (5) and exploding_tiles' (4) first frames. The old guard skipped core steps.
Fix, C++ and ready for build: bc1e6bfda. kBuiltIns (26 sets, exact core pairings) are queued at the warmer's first start; the state JSON gains built_ins and built_in_names.
The guard checks every shader in the on-demand sources against kBuiltIns. Control: the HEAD warmer failed it, and a one-entry drop gives exactly that entry.
2) Harness order: the session wrote the type at the seam, so the idle warm-up warmed the previous row. Rows 2-10 linked their own sets cold, and the units ran after.
Fix 961355fe1: the next name is written (early) when a run of the current one starts. Test + control (old driver failed).
Volumetric's 239 ms mid-run gap: no cache write mid-run. A warm rerun with logs had a max of 18.9 ms. Not reproduced, unattributed.
Not verified: the built-ins on a built .pyd; a cold rerun with the harness fix.
Evidence: .artifacts/evidence/native_core/n5_2h/20261128_fix7_gl_builtins/cache_attribution.txt; baselines n52h_switch_fix7_glwarm_cold_opengl (lead) and n52h_fix7_glwarm_volumetric_trace.
Follow-up 4 (cold rerun on the built 2c39bf62, Display 1, frame trace kept): it still fails 7 of 10.
glass_shatter 81.6, exploding_tiles 70.5, pixel_accretion 26.1 pass, volumetric 63.7, edge_bloom 50.9, liquid_lens 28.1 pass, jigsaw 39.5, disintegrate 46.1, crossfade 16.2 pass, crumble 48.8.
The warm order is fixed: rows 4-9 were warmed 2-11 s ahead, and all 26 built-ins were warmed at 13 s. Yet glass_shatter, volumetric, edge_bloom, jigsaw and disintegrate wrote no cache entry at their runs and still stall.
The stall is in AFTER_SYNC->BEFORE_RENDERING (the native first record), so it is not a link.
At the same load, the earlier warm-cache run (render-made binaries) gave 14.3 / 10.2 / 13.8. Unproven suspect: binaries made by the warmer's context are slow at first use (driver finishing them), or first-use resource creation.
Two rows still linked cold: exploding_tiles (after glass_shatter) and crumble (after crossfade); their warm unit did not run in the gap.
The Vulkan rows were not run (OpenGL did not pass). The cache was restored; the run's cache is kept as evidence (run_qtshadercache/, not committed).
Evidence: 20261128_fix7_gl_builtins/cold_rerun_2c39bf62.txt, phases.py, timeline.py; baseline n52h_fix7_builtins_cold_opengl.
Follow-up 5 (A/B on 2c39bf62, OpenGL 2160p, Display 1, logs kept).
A: the warmer-made cache (84). Load: enshrouded 126 %. First frames: glass 24.3, tiles 29.0, accretion 20.3, volumetric 22.1, edge 19.9, lens 17.0, jigsaw 20.2, disintegrate 18.4, crossfade 15.4, crumble 23.3. All pass.
B: the render-made cache (80). Load: enshrouded 140 %. First frames: 23.0, 28.2, 21.0, 22.2, 20.9, 18.7, 21.8, 21.0, 15.8, 34.5 (crumble, the only fail, 1.5 ms over).
Neither stalls, so the warmer's binaries are not the cause, and neither is resource creation (it would stall in both).
The cold-run stall (follow-up 4: 23-66 ms in the first record with no Qt cache write) happens only the first time a program is used on this machine. That is consistent with the driver's own shader cache (NVIDIA's on-disk GL cache), which Qt's cache does not cover and which a link-only warm does not fill. This is unproven: the driver cache was not cleared or inspected.
Fix (not written): draw once with each warmed pipeline on the warmer. That needs matching target formats and state, and its effect on the driver's cache can only be shown with a built module and a cleared driver cache.
The original cache was restored (80).
Baselines: n52h_fix7_ab_a_warmer_cache, n52h_fix7_ab_b_render_cache.
