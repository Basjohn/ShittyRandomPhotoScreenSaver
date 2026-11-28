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
