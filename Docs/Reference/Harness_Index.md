# Harness Index

This page owns **which command proves which claim**, and how the longer harnesses are run. Which tests hold a subject is
[TestSuite](../TestSuite.md); one row per tool (where it may run, what it writes) is [Tooling](Tooling.md). A tool's
`--help` and first lines own its flags and behaviour. How a Visualizer change is proved:
[Visualizer_Proofs](../Guides/Visualizer_Proofs.md).

A harness result is evidence, not visual, timing or lifecycle sign-off: run it where its claim holds (physical cadence,
GPU use, motion feel and real monitor topology need the real hardware). Every run goes through `tools/run_turn.py`
(owner [Agent Worktree Rules](../Guardrails/Agent_Worktree_Rules.md)). Hosted CI is not the acceptance path unless the
operator asks for it.

## 0. Where tool output goes (`tools/artifact_paths.py`)

Every tool writes evidence and scratch through one owner, `tools/artifact_paths.py`:

```
.artifacts/
  webp/<area>/<topic>/<YYYYMMDD>_<label>.webp   animated WebPs of kept frame sequences (24 fps, < 10 MB)
  evidence/<area>/<topic>/<YYYYMMDD>_<label>/   data and stills: summaries, json/csv, traces, logs, PNGs
  scratch/<owner>/                              temporary; the owner deletes it; safe to wipe when no agent runs
```

- `<area>` is the declared vocabulary in the owner (`visualizers/<mode id>`, `transitions/<name>`, `settings`,
  `widgets`, `studio`, `display`, `performance`, `memory`, `lifecycle`, `media`, `input`, `network`, `build`,
  `onboarding`, `themes`, `tests`, `architecture`, `native_core`, `materials`); an unknown area raises. Visualizer
  folders use mode ids; the product name (or the Studio title) is accepted and resolves to the id: `spectrum`
  (Spectrum), `oscilloscope` (Oscilloscope), `bubble` (Bubble), `devcurve` (Spline Curve), `sphere` (Voxel Sphere),
  `extruded_spectrum` (Extruded Spectrum), `shockwave_grid` (Neon Lake; also `neon_lake`), `extruded_bubble` (Extruded
  Bubble), `waveform_ribbon` (Waveform Ribbon), `concrete_rain` (Concrete Rain), plus `shared` and the retired
  `blob`/`sine_wave`. `python tools/artifact_paths.py areas` prints the current list. The layout resolves to the
  `.artifacts` of the checkout the tool runs from, a linked worktree's own included (no redirect); a worktree agent
  lists its evidence paths and the lead copies them into the main checkout when merging. On first use a linked
  worktree's missing `.artifacts/{webp,evidence,scratch}` become junctions to
  `D:\Temp\Scratch\SRPSS\worktrees\<worktree>\<folder>` (heavy output never lands on F:); an existing real folder is
  never moved, a junction target outside `D:\Temp\Scratch\SRPSS` is refused, and `agent_handover --retire` copies the
  keep group through them, then deletes that worktree's D: targets (links inside are never entered). A tree whose branch
  holds nothing main lacks (the lead's wide-gate tree, or a stopped helper whose work is already in main) retires with
  `--retire --nothing-to-merge <name>`, refused if its branch holds a commit main lacks; a helper that has just started
  has the same shape, so the flag is passed by name, never by default.
- A tool's output argument defaults to the layout. An explicit one must lie inside it: anything else
  (elsewhere in the repository, `logs/`, `%TEMP%`, a Claude session scratchpad, another drive) is refused
  with a usage error. Programmatic APIs that tests call still take `tmp_path`.
- **PNGs are not barred** (operator, 7 Nov: "only single frames when used to show full motion instead of a
  webp"). A tool that renders writes into owner scratch; on success `tools/evidence_media.py` publishes every
  file UNCHANGED to the evidence folder (stills, frames and data; compare steps read PNG) and deletes the
  scratch. On failure the scratch is kept and its path printed. Keeping a frame sequence as evidence is a
  deliberate step: encode it with `evidence_media.animated_webp` (24 fps, under 10 MB, reduced size) into
  `webp/<area>/<topic>/` and delete the frames once it is verified.
- `python tools/artifact_paths.py prune-scratch [--apply] [--max-age-h 24]` lists every `scratch/<owner>/<run>` with
  size and age and, with `--apply`, deletes runs older than the age whose process has exited. It only reports (never
  deletes) PNG frame sequences (12 or more numbered frames in one folder), WebPs over 10 MB and `profile/` folders under
  `evidence/` or `webp/`. The lead runs it at milestones; nothing schedules it. Nothing deletes `logs/`. **Protected,
  never deleted by any cleanup:** `D:\Temp\Scratch\SRPSS\fast_proof\transition_references` (the transition pictures four
  checks read) and every accepted `native_render_parity.json` (`artifact_paths.is_protected`; `prune-scratch` refuses to
  delete either).
- **What must outlive every cleanup** lies outside `.artifacts`, in `D:\SRPSS_Keep` (`artifact_paths.KEEP_ROOT`): copies
  of the operator's profiles, approved pictures, collected songs, audio test sets. No cleanup looks there; a run copies
  a profile out first and never writes into it.
- **Relocation.** `.artifacts/evidence`, `.artifacts/webp` and `.artifacts/scratch` may each be a Windows
  directory junction to another drive (the archive on the HDD, e.g. `D:\Temp\Scratch\SRPSS\evidence`, scratch
  on a fast NVMe). The owner resolves both the layout roots and every candidate path, so paths written through
  a junction still count as inside the layout; moving data never needs a code change, a config value or an
  environment variable. References in documents always stay repo-relative `.artifacts/...` paths.
- Not evidence, so not routed: product assets (`tools/release_media.py` showcase WebPs in `assets/webp/`,
  `convert_svg_to_png.py`, `convert_weather_svgs.py`, `regen_qrc.py`, `onboarding_preview_foundry.py`,
  `onboarding_sheet_previews.py`, `download_weather_icons.py`, `build_studio_clips.py`, the foundries and preset
  authoring tools), builds (`build_runner.py`, `linux_build.py`, `frozen_build_audit.py`), committed fixtures
  and baselines (`freeze_visualizer_settings.py`, `visualizer_replay/sphere_golden.py --write-visual` into
  `tests/goldens`, `overhead_baseline.py` into `tools/baselines/overhead`), GODZIP packaging of loose logs,
  and the operator's recordings (`visualizer_replay/record.py` into `logs/visualizer_recordings`). The static
  guard `tests/test_artifact_paths_contract.py` lists each with its reason.
- `tools/artifact_migration.py` is the one-off move of the pre-layout flat folders (`plan` / `refs` dry runs,
  `apply` copies, verifies size and count, then deletes; resumable).

**Native Bubble diagnostics:** [the proof guide](../Guides/Visualizer_Proofs.md#13-special-tools) names Bubble's own
tool for each proof layer and its Display 1 timing control.

## 1. Targeted tests first

The smallest set that can falsify the change, then the maintained profile (`tests/run_chunked.py --profile
destination`), the whole suite only for the lead at a milestone. Commands, the isolated and split forms, and why a run
opens nothing on the user's desktop (`tools/window_watch.py <command>` shows any run's windows): TestSuite section 3. A
red whole-tree run is no proof the active change failed until its log is read; a pytest summary followed by a process
that never exits is a shutdown ownership fault, not a reason for a longer timeout.

### GODZIP Foundry operator commands

The operator's buttons over the runners and tools; their rows are in [Tooling](Tooling.md). Not a harness, and no agent
needs them.

## 1A. Qt/QML sidecar evidence

A Quick or QML claim reads both `logs/screensaver.log` and `logs/screensaver_qml.log`; without the sidecar it cannot
show "no QML errors". Capture semantics, its tests and the FEEDS sidecar (`--feeds`):
[Qt/QML observability](../Guides/Qt_QML_Observability.md) and [Logging Guide](../Guides/Logging_Guide.md).

## 1B. Tooling authority

Production code never imports an operator analysis tool (R-72). PERF, usage and QML telemetry are the primary evidence
of application health; keep an external parser only for a narrow, demonstrated cross-event question. A retired tool
lives in source history, not in a recreated audit file. Linux media service seams:
`tools/linux_media_service_proof.py --mode mpris|pulse --output DIR` (a private synthetic bus or silent sink, not real
desktop evidence; Linux_Guide section 8).

### Bounded self-terminating RUN sessions

For repeated startup, soak or teardown acceptance, prefer the RUN-only `--exit-after` CLI over an external process kill
or window-close script:

```powershell
python main_dashboard.py --exit-after 15 /s
python main_dashboard.py --exit-after=60 /s
```

The value is seconds. The countdown is armed only after `ScreensaverEngine.start()` succeeds and immediately before the
RUN Qt event loop begins. It owns one single shot, which a rebuild of the displays leaves alone, and no recurring
cadence or worker. It is the application kernel's (`ApplicationKernel.run`) and requests the existing terminal authority
with `engine.stop(reason="cli_exit_after")`; Quick retirement, worker/service shutdown, persistence durability and
`QApplication.quit()` therefore follow the normal product path. Without `--exit-after`, no timer/callback is created.
The switch is ignored outside RUN mode. Invalid, non-finite or non-positive values fail RUN startup with exit code 2
rather than leaving an unattended test running forever.

**One display: `--only-display <index>`** (RUN only, composes with `--exit-after`): the saver's display windows go on
exactly that screen, numbered as the logs number them (`screen 0`, `screen 1`; 0 is the first screen Qt lists, normally
the primary; Display 1 is the second monitor). It replaces the profile's physical selection for that run only (nothing
is persisted); `DisplayManager._get_allowed_screen_indices` is its one consumer. A malformed value or an index no
screen has refuses RUN startup with exit code 2 and a message on stderr and in `screensaver.log`; a display that goes
away mid-run leaves the selection empty, never another display. Admission: `core/diagnostics/experiment_flags.py`.

```powershell
python main_dashboard.py --only-display 1 --exit-after 30 /s
```

`tools/d1_run.py` (below, "Display 1 run harness") is the lead's bounded, fail-closed wrapper around it.

**The app's own sounds: `--app-sounds=on|off`** (a new mail, Jedi Mode). A product has them unless it is told `off`,
which every tool of ours does that starts one. A run from source has none unless a person types `on`; no tool, script or
test does (`tests/test_smp_no_sound_here.py`). A worker, and an app on one of our own hidden desktops (`SRPSS_…`), has
none whatever is typed. The log says it once: `[APP_SOUNDS] on`, or `off` with the reason.

For declarative sequential matrices over the same product-owned terminal path, use `tools/run_matrix.py`:

```powershell
python tools/run_matrix.py --matrix <matrix.json> --output-dir <new-evidence-directory>
```

The version-1 JSON document contains 1–100 `cases`. Each case has a unique `name`, an optional canonical `entrypoint`
(`main_dashboard.py` by default, or explicit `main.py`), an `argv` list containing `/s` exactly once plus admitted
diagnostic flags, and a positive `exit_after_seconds` value (maximum 3600). The harness appends `--exit-after` itself.
Example:

```json
{
  "schema_version": 1,
  "cases": [
    {"name": "ordinary-run", "argv": ["/s"], "exit_after_seconds": 15},
    {"name": "diagnostic-run", "entrypoint": "main_dashboard.py", "argv": ["/s", "--debug", "--life", "--fresh"], "exit_after_seconds": 15}
  ]
}
```

Admitted optional flags are `--debug`/`-d`, `--verbose`/`-v`, `--perf`, `--usage`, `--handle-attribution`, `--viz`,
`--geo`, `--life`, `--cache`, `--steam`, `--feeds`, `--noupdates`, `--set`, `--fresh`, `--frame-trace` and
`--gui-stall-stacks`; the last requires `--frame-trace`. `--set` enables settings diagnostics. `--fresh` explicitly
clears product log files at startup; completed snapshots in evidence subdirectories remain preserved. Arbitrary values
and caller-supplied `--exit-after` are rejected.

The Dashboard runs with Interaction Mode on whatever is stored (`core/product.py`), so its ordinary RUN route is
less disruptive; explicit `main.py` exercises the ordinary screensaver entrypoint. The
coordinator itself never writes settings or supplies an environment override. `main_diagnostic.py` is excluded because
it resolves a different per-user diagnostic log root. Choose a new dedicated evidence directory inside the evidence
layout (`--output-dir` takes `artifact_paths.evidence_arg`, so a path outside it is refused), for example
`.artifacts/evidence/lifecycle/run_matrix/<YYYYMMDD>_<label>`; existing directories are refused. After each child exits,
the harness snapshots canonical logs and retained rotations, including settings diagnostics and binary frame-trace
segments, before launching the next child. `run_matrix.json` and one-line JSON on stdout record source path/hash, Git
revision/status, local source-tree digest (including JSON settings/presets), exact argv, exit code, matched fault lines
and artifact paths. Attribution failures are explicit. Stdout/stderr are preserved beside each snapshot.

Cases continue sequentially after failed or unavailable cases. A nonzero child exit or current-run native-fault match
marks a case failed. Passing also requires new main RUN and AUTO_EXIT armed/deadline markers plus matching QML session
start/end. Missing markers, unreadable evidence or a run boundary lost to truncation/retention produce `unavailable`,
not a pass. Fault scanning follows the pre-run byte boundary across rotations so retained old faults do not fail a new
run. The matrix exits nonzero for failed or unavailable evidence.

Full Dashboard runs need write access to their canonical per-user settings and cache directories as well as the
repository log directory. Use the tool's normal approval boundary when a restricted shell denies those writes. A child
stalled before RUN never reaches the product-owned countdown; preserve a deliberately interrupted investigation as
failed/aborted evidence, rather than treating it as a shutdown acceptance case. R-107 records the denied-write startup
mechanism.

This coordinates the current saved RUN configuration and diagnostic CLI flags; it does not select persisted display,
Visualizer or transition settings. Physical display, mode/effect and visual acceptance still requires the relevant
operator configuration and evidence. The harness has no external timeout or kill path: `--exit-after` remains the sole
bounded shutdown mechanism.

Ten-run startup/terminal-retirement acceptance can therefore stay deliberately simple:

```powershell
$FaultPattern = "Windows fatal exception|access violation|BufferError|memoryview has 1 exported buffer"

1..10 | ForEach-Object {
    Write-Host "`n========== RUN $_ / 10 =========="
    python main_dashboard.py --debug --frame-trace --fresh --exit-after 15 /s

    $Code = $LASTEXITCODE
    $Fault = ((Test-Path ".\logs\native_faults.log") -and
              (Select-String ".\logs\native_faults.log" -Pattern $FaultPattern -Quiet)) -or
             ((Test-Path ".\logs\screensaver.log") -and
              (Select-String ".\logs\screensaver.log" -Pattern $FaultPattern -Quiet))

    if ($Code -ne 0 -or $Fault) {
        Write-Host "FAILED ON RUN $_ : EXIT=$Code FAULT=$Fault"
        break
    }
    Write-Host "PASS $_ / 10"
}
```

This is intentionally blocking: each child owns its own normal terminal shutdown and PowerShell advances only after that
process has fully exited. Do not replace it with `Stop-Process`, parent-Python termination or broadcast `WM_CLOSE`;
those bypass the runtime-destruction authority and can also terminate the GODZIP Foundry host that launched the script.

Current independent resource observation:

```powershell
python tools\perf_measure.py --pid <PID> --duration 30
```

Current ImageWorker shared-memory lifecycle proof:

Ten-run startup and retirement acceptance is this blocking loop: run `main_dashboard.py --debug --frame-trace --fresh
--exit-after 15 /s` ten times, and stop at the first non-zero exit code or a fault line (`Windows fatal exception`,
`access violation`, `BufferError`) in `logs/native_faults.log` or `logs/screensaver.log`. Never replace the product's
own exit with `Stop-Process`, a parent kill or a broadcast `WM_CLOSE`: they bypass runtime destruction and can end the
Foundry host that launched the script.

### Resource, image, cadence and memory probes

| Claim | Command |
| --- | --- |
| Independent process resource use | `tools/perf_measure.py --pid <PID> --duration 30` |
| ImageWorker shared memory is retired over many cycles | `tools/image_worker_shm_lifecycle_harness.py --cycles 50 --width 3840 --height 2160` |
| The source-batch path: one child decode, two derivatives, byte parity, parent handoff cost | the same with `--parent-baseline` then `--prefetch` (`--resample-filter`, `--sharpen`, `--source` select; the baseline lane is Smooth without sharpening) |
| Visualizer render and draw intervals late behind a handoff (two displays, `--perf --frame-trace`; absent evidence is unavailable, not a pass) | `tools/frame_trace_report.py logs\screensaver_frame_trace.bin` |
| Completions counted from a run | `tools/image_change_perf_parser.py logs\screensaver_perf.log` |
| Presentation cadence, publication gaps and their periodicity, classified stalls | `tools/frame_trace_cadence.py logs\screensaver_frame_trace.bin [--seconds]` |
| All-thread Python stacks at a steady-state GUI stall | add `--gui-stall-stacks` to `--frame-trace` (a Settings session logs its GUI thread to `gui_stall_stacks_settings_session.log`) |
| Memory retention: warm-plateau slopes and replacement steps (a step that repeats is retention) | `tools/memory_slope_report.py <log dir> --warmup-minutes 20` on `--usage --life` logs (`--handle-attribution` adds handle types) |
| Which kind of memory grows, from outside the process | `tools/win_memory_map.py capture --wait --at 20 60 --trace 5`; `snapshot`, `diff` (compare at the same display count and warm-up) |
| Linux only: monitor hotplug, reveal latency, memory, stalled sibling | `tools/linux_xvfb_hotplug_churn.py --cycles N [--covered-display]` (not Windows evidence, R-96) |
| Every top-level window the Settings dialog shows, flashes included | `tools/settings_window_probe.py --out <report.json> --self-test [--opens N] [--tabs]` (the dialog is visible; `--launch` needs a self-exiting `--exit-after` script) |
| GL objects created and never deleted | `tools/gl_object_ledger.py` |

Frame-trace readers validate the `.health.json` receipts against the retained bytes; an absent receipt stays unknown, a
missing or ambiguous join refuses revision metrics, and clean sink health does not prove source events or native
freshness (identity contract: Visualizer_Proofs section 10).

### Display 1 run harness (`tools/d1_run.py`, the lead's; 1B.14)

The real saver from source on one named display, bounded, from a copy of a profile, with grabbed frames, logs and the
frame trace brought back. Its first lines own guards, steps, outputs and exit codes; `--help` holds ready recipes.

- **Who runs it visible:** the lead only, on Display 1 (operator, 11 and 12 Nov). Display 0 is rare: the lead, with
  `--allow-primary`, for a check nothing else can make, never in a test or automated run. Agents run `--hidden` or
  `--private-desktop` only. A hidden run whose display is off runs invisibly on Display 0 and says so.
- **What it proves:** `--hidden` proves launch, `--only-display`, the reveal, the steps, the readback, logs, self-exit
  and teardown; not what the panel shows through DWM, nor posted pointer delivery. `--private-desktop` runs where a
  secure saver runs, with ordinary windows no display shows.
- **Three things a run does not say aloud:** the Visualizer is left out when its media card belongs to a display that is
  not there (`visualizer suppressed` in the log; `--setting widgets.media.monitor=1`); a transition switched off in the
  profile is replaced by one that is on; a picture asked for while a transition runs is refused
  (`transition_work_pending`). What really ran is `stage=transition_resolved` in `screensaver_perf.log`.

```powershell
.venv\Scripts\python.exe tools\d1_run.py --list-displays
.venv\Scripts\python.exe tools\d1_run.py --hidden --display 1 --mode devcurve --seconds 30 --step 12:grab:steady_a --label devcurve
```

### Studio harness (`tools/studio_harness.py`; plan step 7)

Settings and a Studio through the product's real path in one `d1_run.py` run (`--studio-session`), each stage as an
animated WebP with the `[STUDIO] live` times: opening, mode swap, edits (`--commit`, `--apply-preset`, `--play`), exit,
and the Theme Studio (`--theme-studio`). Hidden for agents, visible for the lead on Display 1 only. Output
`studio/harness`.

### Fullscreen Visualizer display styles, offscreen (`tools/expanded_display_styles_evidence.py`; 1D.2)

The three display styles of a 2D and a 3D framed mode on the hidden production host; nothing is shown.

### Built product run (`tools/built_product_run.py`)

`release/screensaver`, `release/diagnostic` or `release/dashboard` driven from outside (private desktop, a home of its
own on D:). It proves that the built product starts and draws (`--scene probe|saver|slots|mode|settings|guided|
visualizer_studio|theme_studio|all`); it cannot prove an installer, the taskbar, a real lock, sound or cadence. **Never
read the screen:** on a private desktop `BitBlt`, `PrintWindow(0)` and `QScreen.grabWindow(0)` return the user's REAL
screen, so the product's `\` capture is never pressed. Its first lines and `tests/test_built_product_run.py` hold the
rest.

`tests/run_chunked.py` is the maintained test runner: no second runner facade, no bypass of its profile isolation.

## 2. Quick transition regression harnesses

- Textured progressions of an effect, the frames drawn by the native core with no window:
  `tools/transition_contact_sheet.py --effect <id> [--direction] [--width] [--height] [--source] [--destination]
  [--animate] --output-dir <dir>` (effect ids: `Reference/Transitions.md`). Offscreen captures do not show heavy-load
  freshness.
- A transition's frame cost, as a ratio to a native Crossfade measured in the same pass so a busy machine moves both:
  `tools/overhead_baseline.py`. A Visualizer mode's GPU time per pass: `tools/visualizer_replay/native_stream_cost.py`.
  Reading them: [Benchmarks](Benchmarks.md). Stored baselines older than 28 Nov 2026 cannot be compared with a new run.

## 3. Transition discriminator expectations

The transition tests run on the native core's hidden host (`tools/native_transition_capture.py`). Hold source image,
destination image, seed, size, progress and effect time, and vary only the parameter tested. Midpoint oracles
supplement exact endpoints: Ripple count 1/3/8 give distinct ring structure; Crumble's release weighting changes the
deterministic departure with rough broken sides and chip debris (not a mosaic mode); Particle direction and mode move
the centroid, angular and radial structure; Burn's front, core, glow and char differ from a wipe, and smoke and ash
toggles prove their own regions only.

## 4. Transition request and parameter tests

Parameter-to-value wiring is an ordinary pytest regression beside the hidden-host tests
(`Guides/Transition_Change_Checklist.md`).

## 5. Visualizer authored-fidelity evidence

The old replay executable and its host are retired; do not restore them. Authored behaviour is kept by the committed
fixtures and goldens (`tests/fixtures/visualizer_replay/`, `tests/goldens/visualizer_replay/`,
`tests/goldens/visualizer_temporal/`), which are never regenerated through a revived presenter; Bubble's stored
references are Visualizer_Proofs.

## 6. Visualizer proofs on recorded music and logical-runtime gates

Run with `.venv\Scripts\python.exe`, through `run_turn.py`; tools write into new evidence folders. Recordings and the
rules for them: TestSuite 6.4 and Visualizer_Proofs section 10. `tools/music_recorder.py` records a
60 s clip; `recorded_clips()` is the selection authority.

| Claim | Command |
| --- | --- |
| Original Bubble settings parity over native clips | `-m tools.visualizer_replay.bubble_parity --output <scratch dir> --gpu` |
| Neon Lake pictures and GPU time against its previous self | `tools/neon_lake_capture.py --suite` |
| Ordinary widget pixels and resize geometry | `-m tools.ordinary_widget_resize_capture --output <scratch dir>` |
| Deterministic replay floors | `-m pytest tests/test_visualizer_replay.py`; `-m tools.visualizer_replay` |
| Reactivity on real recordings, per mode | `-m tools.visualizer_replay.mode_audit`, `sphere_ramp`, `sphere_zones`, `light_flicker`, `mode_load` |
| Two trees draw the same pictures of a preset from any view | `tools/visualizer_replay/same_pictures.py` (with `pixel_keys.py`) |
| Voxel Sphere golden visuals | `-m tools.visualizer_replay.sphere_golden` |
| Bubble radius judder, by production-object identity (negative control: instant release) | `-m tools.visualizer_replay.bubble_judder --compare-release --px-per-unit 300 --min-px 0.5 --report <path>` (`--fixtures --frozen` for committed evidence) |
| DevCurve drive, displacement, kicks in continuous play | `-m tools.visualizer_replay.devcurve_reactivity_audit`, `devcurve_continuous_kicks` |
| Waveform motion, floor A/B, side-by-side strips | `tools/visualizer_replay/waveform_ribbon_motion_audit.py`, `waveform_ribbon_signal_audit.py`, `capture_time_strip.py` (each `--help`) |
| A Studio's picture, groups, shape instrument, drag cost, paused-edit cost, program variant | `tools/waveform_studio_capture.py`, `tools/studio_drag_profile.py`, `tools/spectrum_studio_replay_budget.py` (hidden, nothing saved) |
| The frozen build's QML import allowlist is unchanged | `tools/qml_import_contract.py` |

Lab tools are under `tools/labs/` (Waveform's gates: `Docs/Historical_Work/Waveform_Ribbon_Lab_Plan.md`).

### Extruded Bubble forensic tools

Bounded sidecars that production never imports: they write only to the evidence folder they are given, keep Settings and
presets, and restore their process-local patches. Offscreen frames are pixel evidence, not display or listening
acceptance. Findings, measurement definitions and limits are the Extruded Bubble investigation page's sections 6 to 18.
Extruded Bubble is accepted: use these only for a concrete regression, with `anything_mixed2.jsonl`'s opening seconds
and accepted 2D Bubble as the positive comparator.

| Claim | `-m tools.visualizer_replay.<tool>` |
| --- | --- |
| Replay observation and paired GPU interventions | `extruded_bubble_forensics` (`--clip --output [--preset --size --capture --probe-controls]`) |
| What archived logs hold | `extruded_bubble_log_inventory` |
| Steady support of held bands (not rapid hits) | `extruded_bubble_held_bands` |
| Coverage, and a frozen world from twelve yaws with camera interventions | `extruded_bubble_coverage_probe`, `extruded_bubble_world_probe` |
| 2D and extruded response to identical source samples | `bubble_response_comparison` |

Replay serves recorded post-DSP bands, so `--set` overrides cannot show live Settings effects; a changed source hash
(`source_receipt.json`) rejects a run.

### Logical-runtime contract checks

Search tests by contract (`rg -n "VisualizerLogicalRuntime|mode switch|thread affinity" tests`). Required: one authored
mode-general logical clock; every logical step integrated before presentation coalescing; latest state, no FIFO or
catch-up; no paint acknowledgement; no producer/display divisor, source decimation or display-refresh cap; the worker
never touches GUI, Quick or GPU; generation zero valid; Bubble's renderer-visible consequences survive coalescing;
freshness separate from presentation; workers join; local SDF/stencil clips restore the inherited framebuffer state;
default aspect 1.5 with wide and tall compatibility without anisotropic distortion.

## 7. Qt Quick runtime checks

Test the seam being changed, as relevant: standalone `QQuickWindow`, threaded scene graph, current-generation delivery,
first intentional frame, immutable render-boundary state, Settings recreate, topology and binding loss, cleanup, the
changed contract itself.

## 8. Capability and runtime ownership regression routing

### 8.1 Capability and ownership foundation

Widget family catalog and environment gating, activation settings, the Visualizer's dependency on Media, random
transition pool filtering and hardware admission, `SETUP` and lazy navigation, the runtime factory, one Visualizer owner
across monitor loss and return. Files (routing, not a manifest): `test_widget_family_catalog.py`,
`test_capability_activation.py`, `test_transition_distribution.py`, `test_widget_monitor_bindings.py`,
`test_qtquick_visualizer_admission.py`, `test_visualizer_owner_retirement.py`.

### 8.2 Shared runtime and service ownership

Family-exclusive providers and models, timers, processes, shared-service references, generation registration, clean
deactivation and reactivation, dormant import and construction in a fresh process. Dormancy is not proved by factory
gating alone.

### 8.3 Settings capability UI

Widgets and Transitions `SETUP` open without heavy deactivated imports; pills follow activation; a selected deactivated
page returns to `SETUP`; save and recreate keep inactive configuration; hidden pages overwrite nothing; renderer
dormancy, random pool and zero-activated repair hold. Retirement assertions stay at the neutral owner. Windows of the
dialog: the probe in the table above.

### 8.4 Broad routing

Focused files first, then the `destination` profile. It does not cover real screens: two-display identity and topology,
A to B to A moves, mixed refresh or DPR, off and wake are physical evidence on the operator's hardware.

### 8.5 Friend Pulse and System Stats

```powershell
python -m pytest tests/test_steam_friend_pulse.py tests/test_friend_pulse_runtime.py tests/test_qtquick_friend_pulse_presentation.py tests/test_friend_pulse_stack_predictor.py tests/test_system_stats_source.py tests/test_system_stats_runtime.py tests/test_qtquick_system_stats_presentation.py tests/test_system_stats_settings.py -q
python -m pytest tests/test_steam_links.py tests/test_secure_url_launcher.py tests/test_card_link_routes.py -q
python tools/qtquick_friend_system_stats_smoke.py --output-dir <capture-directory>   # inert fixtures, no Steam, no sampler
python tools/check_defaults_authority.py
python tools/system_stats_s0_probe.py --condition cpu-ram --samples 3 --interval-seconds 10 [--contention-workers 2]
```

Product contract and rejected GPU/VRAM evidence: `System_Stats_Widget.md`.

## 9. Physical evidence

When internal callbacks are not enough, capture OS or display-boundary evidence and correlate it with intentional motion
windows. Startup rows before intentional presentation are not cadence holes; sparse GDI `DisplayedTime` rows are not
continuous FPS; use p95, p99, tails and severe gaps with phase correlation. A display off, asleep or late-return symptom
is judged against the current Quick coordinator and `Guardrails/Visualizer_Presentation.md`, with hardware evidence.

## 10. Runtime diagnostics

Use the existing flags that answer the question (`--perf --usage --viz --geo --set --life --cache --steam --feeds`),
name the observer's overhead, and invent no probe family when one exists.

## 11. Lifecycle

Check as relevant: logical runtime stop and join, stale-state fencing, generation zero, Quick scene and window
retirement, render resources, deactivated capabilities retired at their owner, no retired callback publishes, no
background thread or process holds up shutdown.

## 12. Historical harnesses

Harnesses for QOpenGLWidget, QRhiWidget or GLCompositor paths are evidence, not architecture: one asserting a retired
presenter is obsolete unless a neutral behaviour of it is first rehomed to the current owner. Do not copy a historical
presentation mechanism back into Qt Quick.

## 13. Native core checks

Each runs the built module (`release/native_module`, built on GitHub only) through `rendering.native`; flags, rounds and
controls are in the script's first lines and `--help`, and the no-build tests are `test_native_core_*.py` and
`test_native_*.py`.

| Claim | Script |
| --- | --- |
| Spectrum's native frame schema on real frames | `tools/native_schema_check.py` |
| The C++ packet reader equals the Python reference reader (GPU-free), adversarial streams included | `native/core/python/packet_reader_check.py (tools/packet_reader_adversary.py; fields from tools/native_frame_abi_header.py)` |
| The core loads into the venv's PySide6 (GPU-free) | `native/core/python/import_check.py` |
| Host interface and frame driver, per API | `native/core/python/host_check.py` |
| Composite as a texture node with the card's coverage and clip contract | `native/core/python/composite_check.py (tools/card_clip_contract.py)` |
| Per-pass GPU timer: off is free, scaling, latched reads | `native/core/python/timer_check.py` |
| Every native parity harness's pixel judgement | `tools/pixel_tolerance.py` |
| Spectrum, Spline Curve, Oscilloscope, Bubble, Waveform on the native core | `native/core/python/{spectrum,devcurve,oscilloscope,bubble,waveform}_check.py` |
| Spectrum's curved bar-stroke corner pixels | `tools/spectrum_corner_probe.py` |
| Extruded Bubble's core boxes and item placement | `native/core/python/eb_core_check.py, eb_stream_check.py` |
| Production owner's pixels through the native route (rule a) | `tools/visualizer_replay/owner_render_parity.py [--mode <id>]` |
| Generic mode content (Probe Rings, never registered) | `native/core/python/generic_mode_check.py` |
| Fullscreen pass and image sampling; the seven transitions on the background layer | `native/core/python/fullscreen_pass_check.py, transition_route_check.py` |
| Scene targets; meshes and buffers; compute passes; shared post stages; light shafts | `native/core/python/scene_target_check.py, mesh_buffer_check.py, compute_pass_check.py, post_stage_check.py, shafts_composite_check.py` |
| Mesh shaders draw what the vertex form draws | `native/core/python/mesh_shader_check.py (tools/mesh_shader_bake.py)` |
| Field recipes, float textures, unsigned uniforms, static scene, struck water | `native/core/python/{field,float_texture,uniform_vector,static_scene,surface_field}_check.py` |
| Shadow maps and the light's view | `native/core/python/shadow_map_check.py` |
| Job service: photo uploads off the frame | `native/core/python/job_service_check.py` |
| Background layer and the card-material backdrop pyramid | `native/core/python/background_layer_check.py, backdrop_pyramid_check.py` |
| Pipelines a real driver gives; device loss and release timing; device start beside NGX | `native/core/python/pipeline_door_check.py, device_loss_check.py, device_start_check.py` |
| Storage carried over a display move | `native/core/python/storage_carry_check.py` |
| Spared work changes no byte; recorded frame work as counted by hand | `native/core/python/spared_work_check.py, frame_work_check.py` |
| Render Methods clean under the Vulkan validation layer | `native/core/python/upscale_layer_check.py` |

- Window rounds of `host_check`, `composite_check` and `timer_check` begin with an environment control (a plain Qt
  window must present 10 frames in 1 s on that API). D3D11 and D3D12 windows present nothing while the display is off,
  and the verdict says so; rerun their window rounds with the display on (`--apis d3d11 d3d12 --rounds window`).
- **Lead only:** run either `host_check.py` or
`composite_check.py` with `--apis vulkan --rounds translucent --display <exact Qt screen name> --visible-seconds 15
--backdrop none|system|glass --require-validation --layer-path <layer dir>` (one backdrop per run). The display must be
connected, secondary under both Qt and Windows, and uniquely named; duration is at most 60 seconds. The parent watchdog
bounds a stalled child too. Composite adds a half-opacity native surface. The round automatically resizes down/restores
on that screen and requires frames across both; the JSON separates these checks from the lead's desktop see-through and
resize-appearance review. DPI and sleep/wake are recorded as unexercised. For those separate lead checks use
`--visible-seconds 60`, change the named display's scale during one run, then sleep/wake during another; review sampled
size/DPR/exposure/frame progress and actual recovery before closing the corresponding plan steps. Default rounds remain
invisible; a hidden alpha read cannot close this gate. Neither core round calls Vulkan `grabWindow`. Required validation
refuses a missing layer before any window; `VK_ADD_LAYER_PATH` is allowed only when `--layer-path` was supplied for that
invocation.
