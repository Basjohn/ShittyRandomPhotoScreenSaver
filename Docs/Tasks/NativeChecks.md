# Verify remaining native and tooling findings

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of remaining native and tooling findings: Python-renderer deletion residuals, Waveform
follow-ups, transition warm-up side defects, the Vulkan path's CPU cost inside transition runs, an intermittent Studio
test failure to watch, and the resource packs Qt refused (a fix marked unaccepted). It also carries rules for evidence
folders and for how turned cards are judged.

## Index

- [Checks](#checks)

## Checks

Windows' GPU counters under-read OpenGL: compare the two APIs as section 5 of
`Docs/Guardrails/Performance_Optimization_Contract.md` says.
- [ ] Python-renderer deletion residuals: Mist/Floor `preview_hidden` native support; Bubble P frame 0 against a valid
  replacement store.
- Follow the native proof guide section 3. Turned cards
  (operator, 28 Nov): rotation is a minor side feature; turned cards get a visual look for gross defects (placement,
  rotation, missing content, broken geometry), not parity scrutiny.
- [ ] Waveform follow-ups:
  - [ ] One GL_INVALID_ENUM on the route's first 4x frame on OpenGL (none single-sampled; a debug context caught
    no message); not the Group Wave squares (numeric overflow, fixed). Attribute with the next OpenGL route work.
  - [ ] The quiet-GPU `stream_ring` recheck (`mesh_buffer_check.py --rounds stream_ring`, GPU state and clocks
    before and after, margins against 0.05 ms, the median margins and the D5.3 tail watch reviewed) with Waveform now
    drawing natively. Awaiting Validation before a Waveform consumer: the available-GPU proof validates the harness, not
    quiet-GPU performance admission.

- Background track: N5.2f's box keeps the D1 hitch rows (section 1 Order step 4) and the non-indirect fallback form.

- [ ] Transition warm-up side defects (N5.2h fix 7):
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
- [ ] Intermittent red (8 Dec evening suite, `logs/pytest_chunked/20261208_183227_dc8b8a42` batch 02; passed alone right
  after, then 0 of 20 under a parallel store capture):
  `test_studio_shape_instrument.py::test_a_strength_diamond_exactly_under_a_node_and_the_node_both_take_a_press`
  [shockwave_grid terrain shaper] (the press hit nothing, `(0.0, '')`, where a node was expected: geometry not
  yet laid out at the press?). Watch: if it recurs, find the ordering at its owner, never loosen the assertion.
- [~] Resource packs Qt refused (side defect, 8 Dec; 16 suite reds): `onboarding_assets.rcc` carried rcc's zstd flag,
  which the Windows wheels' Qt cannot read. Fixed [~]: `regen_qrc.py` passes `-compress-algo zlib` under provenance
  schema 3; `--qrc` alone targets the product manifest's own pack, any other manifest needs `--output`;
  `tests/conftest.py` builds a missing or older-schema pack at session start and a failed build warns (operator, 8 Dec:
  "worktrees often forget the rcc"; the packs stay generated and ignored).
- Evidence folders hold no runnable `.py`: `test_no_srpss_environment_reads` scans the whole tree, so a measurement
  script kept as evidence is stored `.py.txt` (8 Dec: the import trace's `sitecustomize.py`).
