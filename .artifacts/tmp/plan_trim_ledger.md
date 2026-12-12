# Current_Plan.md trim ledger (12 Dec)

One row per removed, shortened or moved passage. Start anchor (quoted), reason (landed / changelog / duplicate / owned elsewhere / stale), where its facts now live. "History only" means git holds it.

| Start anchor | Reason | Facts now live |
|---|---|---|
| `- Step 7 (Settings foundations and live Settings) closed 7 Dec` | landed (step 7 closed) | history only |
| `- The Vulkan-native core and the flip are done` | landed | history only |
| `- The admitted native-core/WSL2 port slice is complete` | landed | history only; `Linux_Plan.md` owns the residual |
| `- `Docs/Reference/Architecture_Checklist.md` (the 6 Nov audit` | landed (AC-01 to AC-12) | history only |
| `#### State (29 Nov)` | landed (native state of 29 Nov) | history only |
| `7. **Window motion for Settings and the Studio**` | landed (step 7 closed 8 Dec) | Spec.md Window Motion; `Docs/Reference/Visualizer_Studio.md` section 4 |
| `   - Operator, 7 Dec: "EB and Bubble no longer use that many resources` | changelog (superseded 29 Nov figures) | history only |
| `- [ ] 13.2s Side defect (13.2's sweep, 11 Dec)` | changelog (attribution history, landed-with notes) shortened; open fixes kept | history only |
| `- [~] Side defect (the pause audit, 12 Dec)` | changelog (R-285 fix record, merged-box history) | history only |
| `- Survey evidence: `.artifacts/evidence/native_core/gpu_4k_survey/2026` | stale (superseded 29 Nov per-mode figures) | the attribution below and each box's own figures |
| `  Step 6's pipeline warm-up (ABI 59) changed neither mode's per-frame ` | landed note | history only |
| `- **Accepted Bubble GPU baseline:**` | landed | `Native_Core_Vulkan_Audit.md` H7 |
| `- [ ] 8.W Waveform on Vulkan, first (operator, 7 Dec).` | changelog (floor-cache build history, audits M1/M2, attribution, GL-split inventory, per-item built/audited records); open parts and binding limits kept | history only; ABI 60 rule in `Native_Port_Playbook.md`; limit in `floor_cache_key`'s docstring |
| `- [ ] 8.C The Expanded Visualizer covering a display.` | changelog (retake narrative condensed to the baseline) | history only |
| `    - [~] 2x against 4x, looked at (8 Dec` | changelog (2x-vs-4x study folded into its decision; per-store paths condensed) | history only |
| `- [ ] 8.4 Extruded Bubble: its GPU load is no longer a concern` | changelog (cause analysis and build/audit record condensed) | history only |
| `- Resume at section 1's run order (operator, 11 Dec)` | landed (13.5, 13.6) | history only |
| `- In flight (12 Dec, afternoon;` | stale (empty in-flight record) | history only |
| `- Checkpoint 8 Dec, late evening` | stale checkpoint (its next items are 8.W (b)'s pending run and the boxes already listed) | history only |
| `- [ ] Python-renderer deletion residuals:` | landed (deletion) | history only |
| `- Working rules (operator, 21 Nov;` | duplicate (rules the handbook owns) | `Docs/Guides/Orchestrator_Handbook.md` 3-4, 7a |
| `- Reference for the N5.4 box: step 4 (29 Nov` | stale (29 Nov figures, superseded by step 8's 7 Dec attribution) | history only |
| `- [ ] Intermittent red (8 Dec evening suite at 3f40e9853` | changelog (the fixed sibling red) | history only |
| `- Waveform's Vulkan frame at input 1406 (8 Dec)` | landed (accepted speckle) | `Docs/Guides/Fast_Reactivity_Baselines.md` section 9 |
| `- [~] Resource packs Qt refused (side defect, 8 Dec` | changelog (provenance story and audit) | history only |
| `- [~] Defect (operator, 8 Dec, a dual-display run): "The floor of wave` | changelog (cause story, display-return fix) | history only |
| `#### Full chunked run of 7 Dec (the first since 29 Nov): reds left` | landed (its one line says every other red is fixed) | history only |
| `- Status: the Vulkan-native core and the flip to Vulkan as the default` | landed | history only |
| `- Bubble's tile optimisation and operator-profile 4K baseline are done` | landed (Bubble tile work; EB's cost is 8.4) | `Native_Core_Vulkan_Audit.md` H7 |
| `- [ ] N5.3 Extruded Spectrum and Sphere (meshes, lighting` | stale (Sphere's earlier draw-rate gap, gone on D1) | history only |
| `- The background family (presenter, backdrop, all 28 transitions, N5.2` | landed | history only |
| `- Settings control alignment rule (landed 5 Dec)` | changelog / duplicate (dispatch gate and pre-mortem, merged with the rule) | history only |
| `- Studio material density (operator, 5 Dec:` | changelog (condensed) | history only |
| `- Studio test rules: a change to a Studio commit route` | changelog (5 Dec baseline count) | history only |
| `- [ ] Bubble: outline thickness for the big and the small bubbles` | changelog (fixed tweak note) | history only |
| `- Reference: `verify_compile.py` and `.github/tools/linux_smoke_dist.p` | landed (retirements) | history only |
| `- Reference: the port is merged. Linux credentials are protected` | landed / changelog (5 Dec audit record with commit hashes) | history only |
| `- Nothing awaits the operator. Decided 7 Dec` | landed (7 Dec decisions record; current behaviour kept, nothing to build) | history only |
| `- **Dispatch guard:** decomposition is part of the brief` | duplicate (the handbook owns dispatch practice) | `Docs/Guides/Orchestrator_Handbook.md` |
| `- [ ] **Settings dialog native heap per open and close (R-175;` | changelog (settled suspects) | history only |
| `  - [ ] The first frame's pipeline build cost when a run switches prog` | landed note | history only |

## Facts moved to owner docs

None. Every rule, decision and figure open work needs stayed in the plan, condensed (8.W's floor-cache gate and key limit, 8.10c's 2x MSAA decisions, 8.4's formation fix, 13.2t's attribution). The floor cache's ABI 60 rule is owned by `Docs/Guides/Native_Port_Playbook.md` (cited by the original text); the key limit is also in `floor_cache_key`'s docstring.

## Left in place, doubted (not edited)

- 8.W (b) `[~]` entry run and the PyOpenGL split's pending D1 import trace: both may already be satisfied by the 8 Dec D1 all-modes runs; only the lead can accept them.
- Removed "Dispatch guard" (section 3) is assumed to be covered by `Docs/Guides/Orchestrator_Handbook.md`; not verified there.
- Removed "Waveform's Vulkan frame at input 1406" relies on `Fast_Reactivity_Baselines.md` section 9 owning the accepted-speckle rule (the removed text cited it); not reread.
- The plan is 3,639 -> 3,369 lines: most of what remains is open work (specs of open boxes, side defects, Watchlist), which the brief says to keep.

## Pass 2 (design moved to owner docs, boxes condensed)

| Start anchor | Reason | Facts now live |
|---|---|---|
| `#### N4 / N6 approved primitive demonstration integrations` (context, common admission contract, boxes 1-7 art direction) | design detail | moved to `Docs/Reference/Primitives.md` section 5, "Approved demonstrations: admission contract and art direction"; the plan keeps seven one-line boxes |
| `- Operator, 29 Nov: "The flip is done and a live compiled run` | superseded / duplicate (Order context condensed) | history only |
| `8. **The optimisations (8.W and 8.V first, step 6 beside them)**` | duplicate (step 8's gates restated in the Order) | step 8 Context below |
| `10. **The other new primitives and the approved integrations**` | owned elsewhere (the N6.8 box holds the Parity+ words) | N6.8 box in item 8b and `Docs/Reference/Primitives.md` |
| `- Survey evidence (29 Nov): `.artifacts/evidence/native_core/gpu_4k_su` | duplicate / stale (29 Nov survey figures, 7 Dec attribution paragraph, reactivity-reference rules the guide owns) | `Docs/Guides/Fast_Reactivity_Baselines.md`; 8.W and 8.3 carry the figures |
| `- [ ] 8.0 The broad per-frame fault (operator, 29 Nov:` | changelog (reproduction narrative condensed) | history only |
| `- [ ] **8.10 3D Quality architecture + granular user controls**` | owned elsewhere (design in the quality architecture doc) | `Docs/Future_Work/Scene3D_Quality_Architecture.md` sections 6 and following |
| `  - [ ] **8.10d VRS becomes user-controllable only after renderer admi` | owned elsewhere | `Docs/Future_Work/Scene3D_Quality_Architecture.md` |
| `- [ ] N6.8 Frost and ice (operator, 20 Nov).` and `- [ ] N6.7 Dense procedural geometry route` (full design text) | design detail | moved to `Docs/Reference/Primitives.md`, "N6.8 Frost and ice and N6.7 dense procedural geometry: design and operator wording"; the plan keeps one condensed box each |
| `#### Standing rules of this item (not boxes)` (port-done rule (a)-(g), no-new-3D-primitive paragraph, preset ban, D5.3 twin rule, old ids) | owned elsewhere | `Docs/Reference/Primitives.md` section 1 rules 3 and 6 (fuller text moved in), rules 1-8; port checklist in `Docs/Guides/Native_Port_Playbook.md`; the plan keeps the protected-commits rule, the GitHub-build rule and the shared-3D pointer |
| `- [ ] N0.6 D6's proof (the record is D6's` | owned elsewhere (excused-defect list; its owner is vk_validation.py and the Qt facts doc) | `Native_Core_N06_N07_Qt_Facts.md` section I |
| `- [ ] D5.3's formats service, its one listed use:` | design detail | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md`, Lead rulings moved from Current_Plan.md |
| `- [ ] N4.c Compacted populations (sprites and streaks` | changelog / duplicate (three sub-boxes folded into the box) | history only |
| `- [ ] N4.d Planar reflections and rough receivers (Waveform's floor)` | owned elsewhere | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md` N4.d |
| `- [ ] N4.e Heightfields and refined terrain meshes` | owned elsewhere | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md` N4.e and rulings section |
| `- [ ] N4.h Shared shadows (one fitted directional depth map` | owned elsewhere | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md` (shadows section) |
| `- [ ] N4.k Light shafts: the shared owner` | owned elsewhere | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md` N4.k and rulings section |
| `  - The worker process's steady 18-19 % of a core` | changelog (the by-function sampler breakdown kept to its conclusion) | history only |
| `- Source implementation candidate (19 Nov, awaiting compiled shader` | changelog / condensed (15 boxes folded into 8 deliverables; contract in Card_Surface_Materials.md section 3.2.1) | `Docs/Architecture/Card_Surface_Materials.md` §3.2.1 |
| `### 7.0 Method: production components first` | owned elsewhere (Lab method) | `Docs/Guides/Visualizer_Labs.md`; `Docs/Guides/Visualizer_Visual_Tuning.md` |
| `- [ ] D5.3's formats service` (velocity ruling), `Lead's ruling` blocks of N4.d, N4.e, N4.h, N4.k | design detail | `Docs/Future_Work/Native_Core_QRhi_Research_N3.md`: its existing N4.d, N4.e and N4.k sections, plus the new "Lead rulings moved from `Current_Plan.md`" section (velocity, light-shaft volumes, heightfield sampling) |
| `- [ ] N4.c Compacted populations` three sub-boxes | duplicate | folded into the one N4.c box (same text, condensed) |
| `- [ ] N0.6 D6's proof` excused-defect list | owned elsewhere | `Native_Core_N06_N07_Qt_Facts.md` section I; `native/core/python/vk_validation.py` |
| `### 7.0 Method: production components first` | owned elsewhere | `Docs/Guides/Visualizer_Labs.md`; `Docs/Guides/Visualizer_Visual_Tuning.md` |
| `- Source implementation candidate (19 Nov` (1.7b, 15 boxes) | design detail / condensed | contract in `Docs/Architecture/Card_Surface_Materials.md` §3.2.1; eight deliverable boxes kept in the plan |
| `  - The worker process's steady 18-19 %` (8.C by-function breakdown) | changelog | conclusion kept; sampler evidence paths `20261212_8c_worker_stacks*` history only |
| `- [ ] The context menu's Pause row and the Pause glyph take `PauseOwne` | duplicate (pointer; the Pause row box is in the QoL Context Menu pill, the glyph in the overlay glyph box) | QoL round boxes |
| `  - [ ] Locate the capture step's 4x cost on Vulkan at 4K on a quiet G` | changelog (condensed) | history only |
| `  - [ ] A real loss injection cannot reach:` | changelog (condensed; audit 11 detail stays in Checkpoint_Audits_Nov21.md) | `Docs/Future_Work/Checkpoint_Audits_Nov21.md` |
| `  - [ ] **Semantic completeness alongside unification` .. `Regenerate curated themes` (M4 design sub-boxes) | design detail | `Docs/Architecture/Settings_Theme_Architecture.md`, "M4 Unified Appearance Theme: planned design detail"; five condensed boxes kept in the plan |
| `- [ ] State that leaks between tests in one process` (seven cases) | design detail / owned elsewhere | `Docs/TestSuite.md`, "State that leaks between tests in one process"; one condensed box kept |
| `- [ ] The context menu's Pause row and the Pause glyph take` | duplicate | the QoL Context Menu pill's Pause row box and the overlay glyph box |
