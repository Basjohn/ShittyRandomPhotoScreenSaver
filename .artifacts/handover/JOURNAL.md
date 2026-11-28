# N5.2h switch fix 7 audit fixes (GL warmer), agent a9c58 — 2026-11-28
Merged origin/worktree-agent-a753cf2202b0e8cde; its module 2c39bf62 copied to release/native_module (ignored).
Done (all committed, ready for build, nothing built or pushed):
- 9d6003ecd pairing via core fragmentUv (control: HEAD warmer fails the guard)
- c1b7ddbf3 unshared context imported via QRhiGles2NativeHandles (binary cache is per process: qrhigles2.cpp Q_GLOBAL_STATIC)
- dd0ea7de1 child tests/native_gl_warm_child.py + module tests (pass on 2c39bf62; 3 new-build tests skip until build)
- d484e3510 bare offscreen surface (newFallbackSurface made a GUI-thread temp context: 19-250 ms)
- 2e337629c lows: bounded stop, GUI-thread stop, post routine + m_free join, device-loss rebuild x2
- 9b6be7803 session driver writes next name at set_transition_run(None) (control: HEAD driver writes at start)
- 87e97eb5c smoke primary fail-closed + per-generation check (control: HEAD selects [0,1,2], gen1 opens on primary)
After build: `timeout 600 <venv python> tests/native_gl_warm_child.py release/native_module main` -> first_submit_ms, stop_ms
(before, 2c39bf62: 102 ms warm driver, 330 ms cold; stop 17-24 ms). Unverified: compile, device loss, stop timeout.
Gap dig (D1 sessions on f15eb25c): both OpenGL gaps are GUI-thread silences (native run ticks stop 75 ms / 321 ms,
render thread idle waiting); no GC, prefetch, usage sample, slow UI callback or settings write in them. Vulkan
Disintegrate alone under the same load: 4 runs clean. e396092d3 lets a session capture GUI stall stacks.
Feed commit hunt: the 251 ms OpenGL gap was the GUI building feed delegates in `replace_rows`, called from
`commitPendingContent` at the body fade's opacity zero. It was not OpenGL-specific; the Vulkan session simply had
no commit in a run. Every story built full content in both the List and Grid Repeaters.
- Fix: content Loaders admit only rows inside the active view's capacity, with a negative-control test
  (R-261). The sampler is no longer signalled per wake while watching, and the session rests it at a run's end,
  which removed the 12 false run-end ~45 ms stalls.
- After-session: `tools/baselines/preflip/n52h_feedcommit_after_opengl.md`, untracked. Max run gap 37.4 ms,
  164 fps with the hook on, 1 stall of 49.8 ms. A game (enshrouded) and another agent's pytest were running.
(The previous agent's journal is in git history of this file.)
