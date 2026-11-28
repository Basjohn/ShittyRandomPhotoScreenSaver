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
