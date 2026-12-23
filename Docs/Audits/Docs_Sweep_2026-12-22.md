# Sweep of the documents, 22 December 2026

This report lists what was wrong in the living documents, what was corrected, and what needs a decision. The sweep
covered `Index.md`, `Spec.md`, `Current_Plan.md`, `Future_Work.md`, `Linux_Plan.md`, `README.md`, `Docs/` without its
`Historical_*` folders, and `.claude/rules`. It ran against the source tree at `99a3e04fc`. The SMP plan has a report of
its own: [the SMP audit](SMP_Plan_Audit_2026-12-22.md).

A sentence was called stale only after the code, the git history or a stored result had shown it. Corrections are small
and keep the reasons and the operator's quoted decisions. No code was changed. This is evidence, not authority: every
corrected rule lives in the document named beside it.

Contents:

- [The short version](#the-short-version)
- [Would have misled someone's work](#would-have-misled-someones-work)
- [Wrong facts](#wrong-facts)
- [Dead names, numbers and pointers](#dead-names-numbers-and-pointers)
- [Decisions needed](#decisions-needed)
- [Second sweep, 23 December](#second-sweep-23-december)
- [Found in the tools and the code](#found-in-the-tools-and-the-code)
- [Found in documents left alone](#found-in-documents-left-alone)
- [What was read, and what was not](#what-was-read-and-what-was-not)

## The short version

Most of what was wrong has one cause. On 28 November, and in the weeks after it, the native core took over all drawing
and the Python renderers were deleted. Many documents still told their reader to protect, measure or restore parts of
that old path. The second cause is work that was finished while its document kept calling it planned: 3D Quality, the
pause controls, the Settings session, the framed camera of Waveform Ribbon and Concrete Rain, mesh shaders.

The correction that matters most is about proof. The rule "additions must not tax what does not use them" told people to
compare per-frame call counts with `tools/overhead_baseline.py`. That tool no longer counts calls, no longer measures
any Visualizer mode, and crashes when it is given a stored baseline. The documents now say what can be measured today.
What should replace the count is the first decision below.

## Would have misled someone's work

| What the documents said | What is true | Where it was corrected |
|---|---|---|
| Prove that an addition costs other modes nothing by comparing call counts with `overhead_baseline.py`; an unchanged count needs no timing. | The counts went with the Python renderers. The tool times native transitions only. A mode's GPU time comes from `tools/visualizer_replay/native_stream_cost.py`. | `Performance_Optimization_Contract.md`, `Benchmarks.md`, `Harness_Index.md`, `Tooling.md`, `TestSuite.md`, `Visualizer_Visual_Tuning.md`, `Native_Bubble_Diagnostics.md`, `Hygiene.md`, SMP `Verification.md` |
| The display windows share one OpenGL share group, so buffers and textures are valid in every window when something live moves. | True only on the OpenGL fallback. On Vulkan, the default, every window has its own device and nothing on the GPU crosses. The core captures the history and seeds the target with it. | `Presentation_Change_Preflight.md` |
| The Visualizer is clipped to its card by a stencil host inside a Python render node, which must restore OpenGL state. | The native core clips in its composite, against the card's clip path. The failed `QSGClipNode` attempt stays recorded, with its reason. | `Visualizer_Presentation.md`, `Visualizer_Reference.md`, `Compositor_Architecture.md` |
| Every transition implementation restores the OpenGL state it touched; keep those tests current. | A transition's Python supplies values only. The core draws, warms and releases. | `Transition_Change_Checklist.md`, `Harness_Index.md` |
| A fresh agent worktree needs two resource files copied by hand. | Run `tools/worktree_prepare.py`. It also brings the recordings and the native module, and never makes a junction. | `Agent_Worktree_Rules.md` |
| The lead selects `native_spike` for a harness build; work is proved on both backends and re-proved at the flip. | That selection is retired, Vulkan is the default and new work is Vulkan only (operator, 17 Dec). | `Orchestrator_Handbook.md`, `GitHub_Remote_Build.md`, `Visualizer_Change_Checklist.md` |
| The real-music recordings are four named takes. | Those four were lost on 30 November. Nine others replaced them, and a protected copy lies outside every checkout. | `TestSuite.md`, `Harness_Index.md`, `Tooling.md` |
| Two tests are "currently" wrong and must be replaced. | Both were removed. The reason not to write their like again is kept. | `TestSuite.md` |
| Linux ships a Screensaver and a Dashboard. | The Dashboard only (operator, 20 Dec). | `Linux_Plan.md`, `GitHub_Remote_Build.md` |

## Wrong facts

**What is built**

- Mesh shaders were "readiness only". The core draws them where the device has them, and Waveform's floor stones are the
  first use (`Spec.md`, `Index.md`).
- 3D Quality was described as still to come. The registry, its page and Variable Rate Shading are built. MSAA is open
  (`Spec.md`, `Contracts.md`, `Tasks/Performance.md`, `Scene3D_Quality_Architecture.md`).
- Variable Rate Shading was "Auto, Off or On". It is one switch per mode, on by default at every tier (operator, 18
  Dec).
- The pause owner, PAUSED's resource work and AUTO-PAUSE were "promoted". They are built (`Future_Work.md`, `Index.md`,
  `Pause_Controls_and_Hidden_Work.md`).
- The kept Settings session was limited to the confirmed user desktop. It runs on every desktop since R-291
  (`Contracts.md`, `Live_Settings_Transactional_Runtime`).
- The Linux Visualizer worker was "unverified". It has run in Debian under WSL2. A physical desktop and PipeWire are
  what stays unproved (`Spec.md`, `Contracts.md`).

**Cameras and modes**

- The flight keys were described for Extruded Bubble alone, with Neon Lake "pending". They belong to every mode with the
  framed camera: Neon Lake, Extruded Bubble, Waveform Ribbon and Concrete Rain (`Spec.md`, `Contracts.md`,
  `Visualizer_Reference.md`, `README.md`, `Visualizer_Change_Checklist.md`).
- Voxel Sphere was listed as enabled on a fresh profile. It starts disabled, like Spline Curve, Concrete Rain, Extruded
  Spectrum and Neon Lake (`Defaults_Guide.md`).
- Prepared reveal was said to cover two modes. Every 3D mode and the Oscilloscope declare it
  (`Visualizer_Reference.md`).

**Themes and materials**

- Settings and widgets were described with separate selected themes. There is one Appearance Theme with two halves
  (`Contracts.md`).
- Each Windows backdrop material had its own described mechanism. Every enabled one is the same untinted accent state
  (`Contracts.md`, `Settings_Theme_Architecture.md`).

**Tests and traces**

- The batched test run uses three processes at a time, not two (`TestSuite.md`, `Harness_Index.md`).
- Eight frame-trace events are documented as the way to see first-use costs. Nothing has written them since 28 November;
  the report still decodes older traces (`Spec.md`).
- The dual-display regression was "physically rejected". It recovered after a reboot, cause unknown (`Spec.md`).
- Three tools had no row in the catalogue, so `tests/test_tooling_inventory.py` failed: `mesh_shader_bake.py`,
  `mesh_shader_check.py` and `surface_field_check.py`. They have rows now, and the test passes. **It fails on main until
  this branch is merged** (`Tooling.md`).

## Dead names, numbers and pointers

- Pointers to plan entries that no longer exist now name the document that holds the work: Waveform's gates, the
  Watchlist, the native core's remainders, the third-party notices, the dated-reports review, Usu Moonscape's old
  section number (`Spec.md`, `Future_Work.md`, `Third_Party_Notices.md`, `Hygiene.md`, `Usu_Moonscape.md`,
  `Python314_Cutover.md`, `Orchestrator_Handbook.md`).
- `Index.md` sent the Python 3.14 test failures to `Contracts.md`, which says nothing of them, and Concrete Rain to the
  wrong section.
- References named renderer classes, functions and tests that were deleted (`Primitives.md`, `Bubble_Gradient.md`,
  `Neon_Lake_Basin.md`, `Architecture_Checklist.md`, `Visualizer_Studio.md`, `Transitions.md`, `Tooling.md`,
  `NewModes.md`, `TestSuite.md`).
- `Documentation_Maintenance.md` did not say what `Docs/Audits`, `Docs/Historical_Work` and `Docs/Future_Work` are for.
  It does now.
- Every link and anchor in the living documents resolves. Thirteen point at files git ignores (`references/`,
  `.artifacts/`); all of them exist in the main checkout.

## Decisions needed

Each line gives a recommendation. None of these was changed.

1. **What proves that an addition does not tax other modes?** Nothing counts the native core's work any more. I
   recommend that the core count its own passes, draws, dispatches and uploaded bytes for a frame, and that the check
   compare those numbers. They do not depend on the machine's load.
2. **The 24 stored overhead baselines.** Archive them. They describe renderers that are gone, and the tool cannot
   compare against 18 of them.
3. **Runs in WSL2.** `Linux_Compatibility.md` lets the lead run the Linux tests without asking (operator, 18 December:
   "You don't need my permission to run the WSL2 tests when you choose to") and says this replaces the rule of the 7th.
   The hook that writes agents' rules (`.claude/hooks/srpss_helpers.py:235`) still states the older rule, "only on the
   operator's yes". I recommend correcting the hook, or having it say that this holds for agents and not for the lead.
4. **Long commands of agents.** `Agent_Worktree_Rules.md` says foreground only. The hook and the global instructions say
   in the background, then wait for the notice. I recommend the background form everywhere and one changed line in
   `Agent_Worktree_Rules.md`: agents already work that way, and a foreground command ends at ten minutes.
5. **Who compiles the installers.** The Handbook keeps the local installer step for the operator.
   `GitHub_Remote_Build.md` calls it the lead's. I recommend the Handbook's reading, since the step runs on the
   operator's machine, unless you have been given it.
6. **The project's rules file** says to use the repository's `.venv` for frozen builds. `Guardrails.md` allows no local
   frozen build. Strike "and frozen builds".
7. **The compaction size for Opus** is set for `claude-opus-5-5`, while the roster in the Handbook runs 5.6. The setting
   may no longer apply. The Handbook and the global instructions repeat the old name. I recommend checking whether the
   setting still takes effect, then naming the current model in all three places.
8. **Boxes that look finished:** 8.10a, 8.10b and 8.10d in `Tasks/Performance.md`, the page box in
   `Scene3D_Quality_Architecture.md`, AC-16, and `Tasks/Appearance.md:68` (System Stats' own surface colour is already
   gone). Tick them if you agree. I corrected the text of the first two and left every box as it was.
9. **Boxes about deleted code:** N1 in `Tasks/NativeCore.md` still lists Python OpenGL sources the product no longer
   draws. Drop them, as the document's own first line says.
10. **`Current_Plan.md`, "Where it stands (21 Dec)"** is older than step 10's text of the 22nd. Bring it to that date
    with your next edit there.
11. **`Codex_Delegation.md`** describes a bridge whose folder is not on this machine. Retire it unless the bridge is
    coming back; git keeps the text.

## Second sweep, 23 December

Asked for by the operator, done by the lead at `491ebdec6`, after the Theme Studio, Concrete Rain, Crescent Gap and the
audio core had come in. All 231 living documents went through the link and file check (no dead link); the plan, the
index, the handbook, the guardrails, the SMP chapters and everything changed since the first sweep were read.

**The eleven decisions above:**

| | Settled as |
|---|---|
| 1 | Open: the core counts its own passes, draws, dispatches and bytes. Taken by the full code audit (step 14b) |
| 2 | Kept as history, seven documents cite them. The tool now names their cases as not comparable, refuses a mode's name in `--match` and has a test |
| 3, 4 | WSL2 is the lead's call and few; every run of an agent goes through `tools/run_turn.py` in the background. Hook and rules say the same |
| 5 | The Build Runner compiles the two installers here, as the last step of a product run the operator asked for |
| 6, 7 | The operator's own files, reported to them: "and frozen builds" in the project rules; the compaction entry that names Opus 5.5 |
| 8 | 8.10b, 8.10d and AC-16 closed; 8.10a keeps its inventory; the built parts of Appearance carry `[~]` |
| 9 | Dropped; what the old Python stage still earns is one question for step 14b |
| 10, 11 | "Where it stands" is of the 23rd; `Codex_Delegation.md` is gone |

**What else was wrong:**
- Eighteen passages still called the music player deferred. It is step 15 of the live plan since 23 December.
- The player's theme page planned a third half of the theme, skins inside the first milestones and a style system of its
  own. It now says what was decided: card families of the one theme, skins after the release.
- The handbook listed a helper slot, a doc keeper, a merge order and a process limit that no longer exist.
- `Spec.md` described Waveform Ribbon by the gates of its lab plan. It now states what the product promises.
- `Index.md` called a measurement of September the current golden, and pointed at a folder that does not exist.
- `Scene3D_Resources.md` opened as if Python's OpenGL stage still drew the product.
- Fifteen closed defects stood among the open ones.

**Not read line by line:** `Fast_Reactivity_Baselines.md`, `Native_Core_P3_Decisions.md`, the Extruded Bubble
investigations and the older accepted plans, which record their own time.

## Found in the tools and the code

Reported only; no code was changed.

- **`tools/overhead_baseline.py`, `compare()`** raises `KeyError: 'gpu_median'` with every stored baseline that holds a
  transition. It reads a figure the new records do not have. Fix: say "not comparable" when only one side is native. Its
  `--match` with a mode's name writes an empty baseline without a word; it should refuse.
- **`tools/preflip_pack.py`, `control_from_baseline`** (near line 505) reads the load figures that tool no longer
  writes. The control is therefore always missing, and the table owed after the flip (`NativeModes.md`) would print
  "control None -> None".
- **`tools/frame_trace_report.py`** (near line 1244) prints "WARNING: Qt Quick frame cycles exist but zero background
  render events" for every real trace, because nothing writes that event. `frame_trace_cadence.py`,
  `live_check_transition_session.py` and `tests/test_first_use_frame_trace_contract.py` still rest on the same events.
- **Nothing uses any more:** `editor_references_hook` (`core/settings/framed_camera.py`, `neon_lake_camera.py`) and
  `rendering/quick/render_failure_log.py`, which only its own test imports (`rendering/gl_error_policy.py` still names
  it in a comment).
- **`tests/chunk_duration_baseline.json`** lists deleted tests.
- **`tests/test_naming_reference.py`** fails in a worktree without the native module, although
  `tools/naming_reference.py --check` passes there. Without the module the process falls back to OpenGL, where
  Concrete Rain has no Studio, so the freshly generated table differs. The document is right.
- **Comments that describe the old path:** `core/windows/dwm_blur.py`, `ui/settings_theme_spec.py`,
  `core/expanded_visualizer_takeover.py`, `engine/settings_session.py`, `engine/settings_live_apply.py`,
  `engine/pause_owner.py`, `rendering/runtime_input.py`, `rendering/quick/bootstrap.py`,
  `rendering/quick/surface_backdrop_owner.py`, `rendering/quick/visualizer/native_route.py`,
  `rendering/native/composite.py` ("nothing in the product places a composite yet"),
  `rendering/native/sphere_values.py`, `tools/sphere_native_shaders.py`, `tools/d1_run.py`,
  `.github/workflows/native-module.yml`, `native/core/README.md:3`, and the mode registry's citations of old plan items.

## Found in documents left alone

These belong to someone else at the moment, or are generated.

- **`Docs/Reference/Scene3D_Resources.md`** opens with "OpenGL 4.6 required" and calls the retained hosts render owners.
  Its list of framed-camera modes lacks Concrete Rain. I found no generator for it in `tools/` or `tests/`; if it is
  written by hand, it needs the same corrections as the others.
- **`Docs/Tasks/Validation.md`**, 1B.16, lists `settings_borderless_capture.py` for removal as unused, while the Theme
  Studio's branch has just updated it.
- **Older accepted plans** still cite call counts (`Expanded_Visualizer/01`, `Native_Core_P2_Engine_Design.md`,
  `Extruded_Bubble/Target.md`, the tables in `Card_Surface_Materials.md`). They record what was measured then and stay.
- **Cited line numbers** past the end of their file occur in about 25 places, nearly all in dated design records. Line
  numbers rot; a function's name does not.

## What was read, and what was not

- A script checked every link, anchor, cited file and code name in all the living documents, and each miss was judged by
  hand.
- `Spec.md`, `Contracts.md`, the guardrails, the plans' live parts and the guides an agent is sent to were read against
  the code.
- Read in part only: the Extruded Bubble investigations, `Native_Core_P3_Decisions.md`, the QRhi research, the second
  half of `Fast_Reactivity_Baselines.md`, `Visualizer_Reactivity_Authoring.md` and the `Custom_*` guides. Their cited
  names were checked, not every sentence.
- The Theme Studio changes `Settings_Theme_Architecture.md`, `Contracts.md`, `Guardrails.md`, `Spec.md` and four other
  documents on its own branch. Those parts should be read again after its merge.
