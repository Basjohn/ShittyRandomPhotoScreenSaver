# Harness Index

Compact routing for recurring regression, attribution and installed-acceptance commands.

`Docs/TestSuite.md` is the canonical live test inventory/retirement ledger. This file routes useful
commands and runtime harnesses; it is not an exhaustive manifest and does not decide whether a legacy
test still has architectural authority.

Harness success is evidence, not automatic final visual/timing/lifecycle sign-off. Run each harness in
the environment appropriate to the claim it makes; physical cadence, GPU utilization, subjective
motion feel and real multi-monitor topology require corresponding Windows/Qt/Vulkan/hardware evidence.

SRPSS does not use hosted repository CI as the normal local acceptance path unless the operator
explicitly requests it.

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

**Native Bubble diagnostics:** [Native Bubble Diagnostics](../Guides/Native_Bubble_Diagnostics.md) names Bubble's own
tool for each proof layer and its Display 1 timing control.

## 1. Targeted tests first

**Original Bubble settings parity:**
`python -m tools.visualizer_replay.bubble_parity --output .artifacts/scratch/<owner>/bubble_before --gpu` captures full
native-clip logical/presentation/physics records, source/settings provenance and GPU stills using frozen test settings.
Run again with a new `--output` and `--compare .artifacts/scratch/<owner>/bubble_before` after migration (published
unchanged; PNGs stay PNG). It fails on full-frame, resolved-settings or GPU drift; it does not establish live cadence or
audible timing.

**Neon Lake GPU comparison:** `& ".\.venv\Scripts\python.exe" tools/neon_lake_capture.py --suite` (default output
`.artifacts/evidence/visualizers/shockwave_grid/capture/`) captures current Preset 1 through the production render host,
including admitted camera, size, embedded-card and DPR views. `--set KEY=JSON` overrides memory only; `--size`, `--dpr`
and `--window` select logical card, physical mapping and whole-window viewport. PNG/JSON pairs record actual GL pixels
and effective settings/target dimensions. `--clip PATH --start SECONDS --duration SECONDS --fps FPS --gif` replays
native PCM through the existing music source into one retained production host. `--resize` with `--resize-smooth`
exercises continuous card resize; metadata records scene/resource identity and upload counts. GIFs are silent; they do
not establish audible timing or physical-window acceptance. Captures are comparison artifacts, never artistic goldens.
Use `--all-frames` for lossless RGB PNGs and `--rgb-roi x0,y0,x1,y1` for normalized region measurements before GIF
palette quantization; GIF colour bands are not material evidence.

For retained ordinary Edit changes, the shared native painter test (`tests/test_qtquick_child_mapped_geometry.py`)
covers clipped/applied transforms and repeated family-owned normalization values. Combine it with the specific family
scene tests (Clock, System Stats, Friend Pulse, Weather, Achievement Pulse or Abandonment Issues) and the import-free
lifetime/paint source contracts. Stable role identity and real painted bounds must both pass; a green source scan cannot
certify native gesture responsiveness.

Ordinary widget pixels and resize geometry: `python -m tools.ordinary_widget_resize_capture
--output .artifacts/scratch/<owner>/resize_before`. The retained long-term harness,
comparison command and evidence boundaries are documented in
[Ordinary_Widget_Resize_Capture.md](../Guides/Ordinary_Widget_Resize_Capture.md).

Offline Visualizer reactivity evidence is test/fixture-owned: `python -m pytest tests/test_visualizer_replay.py -q`
exercises deterministic replay assertions against retained fixtures/goldens. The **old physical-host** Visualizer replay
executable is retired; do not recreate its deleted physical host merely for convenience. This does **not** retire the
active deterministic post-DSP `tools.visualizer_replay` module/CLI or `tests/test_visualizer_replay.py`; those consume
independent frozen test settings and reviewed replay floors (see `Docs/TestSuite.md` §7). Use live PERF/installed
evidence for scheduler/delivery/presentation questions. Real-scale input is recorded, not synthesised:
`python -m tools.visualizer_replay.record NAME --seconds 60` (play music first) captures live loopback through a
private, Settings-configured BeatEngine with no window and writes a schema 2 clip (`RealScaleLanes` plus full native
`capture_history`) to `logs/visualizer_recordings/` (local: it is the operator's music) plus a summary of the real
ranges; `replay_clip(clip, "sphere", preset=N)` replays it. Purpose: the S19 Sphere golden and ramp retune. On those
clips, `python -m tools.visualizer_replay.sphere_ramp` measures Sphere's reaction rate and size per passage-intensity
band, `python -m tools.visualizer_replay.sphere_zones --clip PATH` its places on the surface (area and places per
reaction, onset lag, how the voice's places follow the PCM voice, time near a ceiling, smoothness, the swell of its
lights and the tracer's way; production DSP on the recording's PCM),
`python -m tools.visualizer_replay.light_flicker --mode MODE --preset N --out DIR` the flashes a second of any mode's
drawn light against the epilepsy limits (WCAG 2.3.1, ITU-R BT.1702-3),
`python tools/visualizer_replay/pixel_keys.py check [MODE ..]` whether the modes still draw the pictures they drew (a
few stored sums for each feature; all in 45 s; [when, and what to do when a look changes on
purpose](../Guides/Fast_Reactivity_Baselines.md#9-pixels-a-few-keyed-sums-and-before-against-after)),
`python -m tools.visualizer_replay.mode_load --modes MODE ... --details High Performance` what a mode asks of card and
processor at each 3D Quality, preset and size (through `tools/run_turn.py --alone`), and
`python -m tools.visualizer_replay.mode_audit` audits the modes in its `MODES` (Spectrum, Oscilloscope, DevCurve,
Shockwave Grid and Bubble; Sine Wave is retired) for the reactivity guide's warning signs (level, motion, ceiling/zero
occupancy). New recordings replay the native history and its newest 256 samples without resampling. Older clips retain
their reduced 64-sample waveform preview; their interpolation cannot validate full Oscilloscope fidelity (replay logs
this limitation). On schema 2 clips the continuous lane is derived from raw bars through the replayed mode's own
smoothing. A recording's bars are the recorder's own (it is configured as Sphere, and since R160 only the Spectrum
family shapes bars, so full-history takes record zeros); for a Spectrum-family mode a clip with the capture history
therefore replays its bars from the audio: the newest capture block (the mode's block size, or 10 ms when unspecified)
through that mode's configured DSP, as production analyzes a tick. Older clips without the history keep their recorded
bars. Schema 1 fixtures carry no musical level, so an audible v1 frame reads as ordinary music in a full passage
(`SCHEMA_1_MUSIC`). DevCurve's level is constant by design (its reaction is a zero-mean undulation around the authored
contour); judge it by swing from the resting contour per layer. `python -m tools.visualizer_replay.sphere_golden` is the
S19 Sphere promotion golden (behavioural replay of the curated goldens on a deterministic clip, visual captures through
the production render host; `--visual` review sheets; `--write`/`--write-visual` only for intended changes);
`replay_clip(..., overrides=..., snapshots_at=...)` serves Settings-model overrides and published snapshots for such
captures.

**Music recorder UI:** choose **GODZIP Foundry → FOUNDRIES → Music Clip Recorder**,
or run `.venv\Scripts\python.exe tools\music_recorder.py`. Enter a friendly clip name,
play music, then choose **Record 60-second clip**. This records system loopback, not the microphone. Qt logical
coordinates, vector painting and a scrollable layout support fractional/per-monitor DPR without an image scale cache.
The UI shows signal, remaining time, frame/event counts, existing clips and an Open folder action. It owns no active
capture or refresh timer while idle. The CLI above shares `RecorderSession` with the UI.

A full 60 seconds begins after the first valid native callback and waveform history publication. Silent PCM is valid;
failed startup, lost capture, cancellation and failed retirement publish no completed clip. Names normalize to safe
snake_case filenames; existing names and archived `_vN` / `_noevents` names are refused. JSONL streams to a temporary
file, then publishes atomically without overwrite after capture/analysis ownership drains. Partial files are removed
on handled failure/cancel. There is no accumulating minute-long in-memory PCM queue.

`FeatureFrame.capture_history` is optional for existing schema 2 data and mandatory for newly recorded frames:
`encoding="float32-le-base64"`, `samples` (base64 little-endian float32), `sample_rate` (actual native rate), and
`capture_serial` (source-publication identity, not an absolute sample position). It preserves every available sample
of the engine's current 4,096-sample mono history (85.33 ms at 48 kHz; fewer during startup), unclipped and unresampled.
Held ticks preserve the serial and replay object identity. The existing energy lanes, raw bars, spectrum, musical
level, typed events and musical onsets remain in the same frame. Full-buffer history contributes about 118 MB per
minute at 90 Hz before other lanes. This is visualizer-input capture, not a continuous stereo audio-file recorder.
The current Oscilloscope timebase requires 48 kHz: replay rejects different captured rates explicitly. Existing
fixtures and local clips are retained unchanged; re-record music to obtain detail that their 64-sample preview lost.

**Canonical local real-music corpus.** The operator-authored current set is the nine takes admitted on 30 Nov, after the
first corpus (`balanced`, `heavy1`, `quiet_intro`, `quiet_intro2`) was lost:
`tools/baselines/reactivity/recordings.json` names each with its hash, and [Fast Reactivity
Baselines](../Guides/Fast_Reactivity_Baselines.md#2-the-real-music-corpus-is-local-copyrighted-input-never-repository-content)
owns the rules. They lie under `logs/visualizer_recordings/`. They are intentionally not normal GODZIP payload and must
not be replaced by synthetic clips when a plan/guardrail asks for real recorded music. `recorded_clips()` is the
selection authority: suffixed archived/derived takes such as `*_v1`, later `*_vN`, and `*_noevents` stay on disk for
comparison/history but are excluded from the current corpus automatically. Keep committed fixtures/goldens and these
local recordings conceptually separate: fixtures/goldens provide deterministic regression contracts; the recordings
provide real-scale musical dynamics for reaction/judder/ramp measurement.

Bubble radius evidence uses production-object identity rather than nearest-position matching. The accepted
render-release envelope has an instant-release negative control:

```powershell
python -m tools.visualizer_replay.bubble_judder --compare-release --px-per-unit 300 --min-px 0.5 --report .artifacts/evidence/visualizers/bubble/judder/<YYYYMMDD>_release/release_recordings.json
python -m pytest tests/test_bubble_render_judder.py tests/test_bubble_fidelity_report.py -q
```

Add `--fixtures --frozen --clip broadband_noise` for committed fixture evidence. Reports retain input/settings/source
fingerprints, all/tiny-radius alternation, dot/outline crossings, paired frame-aligned extrema/excursion and bounded
input-window examples. `--px-per-unit` supplies a radius projection; the tool does not measure a display. First radius
movement during already moving music is not a causal audio-latency oracle. Physical delivery and isolated response bars
remain separate.

Prefer the smallest test set that can falsify the current slice:

```powershell
pytest path\to\test_file.py -q --tb=short
```

Use `Docs/TestSuite.md` to identify current/permanent, environment-gated, obsolete and rehome test ownership.

A test run opens nothing on the user's desktop: it moves itself to the shared desktop `SRPSS_Tests` (`Docs/TestSuite.md`
§3.0). `tools/window_watch.py <command>` names the windows any run shows, and where:

```powershell
python tools/window_watch.py python -m pytest tests/test_control_alignment.py -q
```

For current destination-authority work, use the maintained profile owned by `Docs/TestSuite.md`:

```powershell
python tests/run_chunked.py --profile destination --chunks 4 --timeout-seconds 900 --log
```

Maintained profiles isolate selected targets in fresh pytest subprocesses so queued Qt/QQuick teardown from one target
cannot poison an unrelated result. `--chunks` groups/logs those isolated targets; it is not four giant shared Qt
processes.

For diagnosis only, every file in its own process and failures rerun alone (`Docs/TestSuite.md` §3.3; it can take
hours); `--changed` runs only the files a change can affect (`tools/impacted_tests.py`):

```powershell
python tests/run_chunked.py --isolated
python tests/run_chunked.py --isolated --changed
```

The whole suite runs in balanced batches (`Docs/TestSuite.md` §3.2), the lead's, at a milestone: a broad
**reconciliation/regression diagnostic**, not the primary product gate:

```powershell
python tests/run_chunked.py --chunks 32 --jobs 3 --log
```

Do not treat a red whole-tree run as proof the active slice failed until the relevant failure/log and owner
classification are inspected. A completed pytest summary followed by a process that never exits strongly suggests
shutdown/lifecycle ownership and should be isolated rather than hidden with a longer timeout.

### GODZIP Foundry operator commands

The **FOUNDRIES** page holds one card for each tool the operator starts by hand (`LAUNCHERS` in
`tools/godzip_foundry.py`), three groups: build, defaults and themes; visualizers, pictures and music; checks. A click
starts the tool with the repository's own `.venv` Python and working directory; **Copy** gives the same command as a
PowerShell line. A tool with a window opens as a process of its own without a console, a check runs on the CMD page
where its answer is read, and **Song Look** only fills CMD's editor in, since its command has something to choose.
Nothing starts a recording, a repair or a build by itself. A new tool for the operator gets its line there; the page
imports no tool and polls nothing.

The window opens on the page it was closed on (RUN at first). The path in its header opens the folder, the CLEAN / DIRTY
chip opens PUSH, and branch, commit and chip are read from Git again whenever the window comes to the front.

Launch `python tools\godzip_foundry.py` from the current repo environment. Normal CREATE hard-excludes root `assets/`,
`ui/assets/`, `themes/` and `references/`, even when manually selected. Manifest v2 is a closed byte inventory of the
ordinary repository payload actually shipped: each shipped ordinary file has exactly one path/hash/size record,
undeclared ordinary ZIP members are invalid, and `.godzip/` remains metadata. Omission never means deletion; only an
explicit `debris` record authorizes the delete-like move into `.deleteme`. The DIFF tab provides **LOCAL vs GIT HEAD**
(complete staged + unstaged + untracked + deleted non-ignored worktree bytes) and **GODZIP vs LOCAL**. Agents can call
the same read-only engine directly (`generate_local_diff` / `generate_godzip_diff` in `tools/godzip_foundry_core.py`);
the former `--diff-local` / `--diff-godzip` / `--diff-output` command-line flags no longer exist (`godzip_foundry.py`
accepts only `--repo` and `--open`). The CMD tab's **RUN CHUNKED SUITE** button enters and runs
`python tests\run_chunked.py --chunks 32 --jobs 3 --log` in captured PowerShell. It is a broad whole-tree reconciliation
run, **not** the isolated `destination` product gate above. RUN SCRIPT accepts a deliberate pasted command, while CLEAR
& PASTE only replaces the editor text. Captured mode provides Stop Run, a bounded transcript and results export;
external-terminal mode does not capture results or report completion. The APPLY tab refreshes discovered ZIP locations
on entry without re-inspecting the currently selected archive. These buttons do not change test authority or allow
output to stand in for physical validation.

Runtime product builds leave their package evidence as direct loose files under `logs/`:
`<build-stem>_report_<stamp>.xml` from Nuitka plus `<build-stem>_footprint_<stamp>.json` with current artifact/published
bytes, largest files/top-level buckets and QRC source-reference sizes. Those files are deliberately picked up by
ordinary LOGZIP. Use them to answer what the **current** build actually contains before changing Nuitka
inclusion/exclusion policy.

## 1A. Qt/QML sidecar evidence

For any runtime-shaped or physical Quick/QML claim, collect and inspect both:

```text
logs/screensaver.log
logs/screensaver_qml.log
```

A successful capture eagerly creates `screensaver_qml.log` with a session marker even when Qt emits zero messages.
Missing sidecar therefore means the Qt/QML evidence plane is unavailable and the run cannot prove “no QML errors.”

Focused capture validation:
`pytest tests/test_qt_message_capture_contract.py tests/test_qt_message_capture_qml_runtime.py -q --tb=short`. The
second test requires real PySide6/QQmlEngine.

Relevant Qt/QML warning/error lines must be correlated to the same timestamp window before calling a runtime/physical
claim GREEN. Use `Docs/Guides/Qt_QML_Observability.md` for capture semantics and the raw-stderr boundary.

For FEEDS source/artwork identity investigations, add `--feeds`. This opts into the bounded `screensaver_feeds.log`
sidecar; FEEDS diagnostic INFO/DEBUG does not belong in the ordinary main/verbose logs. Expected source/artwork
retirement is scheduler cancellation, not a task failure, and its diagnostic WARNING is sidecar-only while the FEEDS
sidecar is active. Genuine FEEDS failures remain ERROR evidence in both central logging and the FEEDS sidecar. The
sidecar is event-emitted by admitted FEEDS work only and creates no diagnostic polling cadence. Contract coverage lives
in `tests/test_feed_diagnostics_sidecar.py`; current Custom reflow and cross-family clickable-affordance guards live in
`tests/test_feed_custom_reflow_contract.py` and `tests/test_external_link_hover_affordance.py`.

## 1B. Tooling authority

For Linux media service seams, `tools/linux_media_service_proof.py --mode mpris|pulse --output DIR`
uses a private synthetic bus/player or silent null sink. It is not real Spotify, operator audio,
or desktop integration evidence; see Linux_Guide.md §8 for its runtime requirements.

Use `Docs/Reference/Harness_Index.md` plus `Docs/TestSuite.md` before preserving an old script; absent retired tooling
belongs to source history, not a recreated audit file. Production code must never import operator analysis tools
(`R-72`). Built-in PERF/usage/QML telemetry is the primary application-health evidence; retain external parsers only for
a narrow demonstrated cross-event question.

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

```powershell
python tools\image_worker_shm_lifecycle_harness.py --cycles 50 --width 3840 --height 2160
```

For the speculative Qt source-batch isolation probe, run the same harness with `--parent-baseline` and then
`--prefetch`, each with `--cycles 50 --warmup-cycles 10` and distinct `--output-dir` paths. Both modes use the same
source at twice target size. The baseline measures the retired parent Qt work; prefetch exercises the production
supervisor callback, returns two display derivatives from one child decode, checks byte parity/retirement and reports
parent handoff plus child scale durations. It creates no QGuiApplication or per-request thread.

For a bounded selected-quality replay, use `--prefetch --resample-filter lanczos --sharpen --cycles 2 --warmup-cycles 1
--source "C:\path\photo.png" --output-dir
.artifacts/evidence/performance/image_worker_shm/<YYYYMMDD>_<label>`. Hamming and Smooth use the same
`--resample-filter` selector. Source files are read-only; omitting `--source` generates a temporary fixture. The report
records filter/sharpen identity, byte parity and mapping retirement. The parent-baseline lane remains Smooth without
sharpening, so its Qt timing label cannot silently describe another filter.

Use available two-display `--perf --frame-trace` logs for live P0 evidence; no minimum transition count is required.
Keep diagnostic flags with the evidence so sampler cost can be interpreted.
`python tools\frame_trace_report.py logs\screensaver_frame_trace.bin` reports handoff median/p95 and
`late_overlapping_handoff` for both Visualizer render and draw intervals; absent handoff evidence is unavailable, not a
zero-overlap pass. Preserve PERF/QML/trace sidecars from the same run and count completions with
`python tools\image_change_perf_parser.py logs\screensaver_perf.log`. `Current_Plan.md` owns the acceptance status.
`python tools\frame_trace_cadence.py logs\screensaver_frame_trace.bin [--seconds]` reports Visualizer presentation
cadence from the same trace: per-second publications/draws by transition state, and publication/swap gap frequency and
periodicity with the logical dt, and classifies each presentation stall (Current_Plan N1). Native raw events carry Qt
cycles; explicit tracing adds actual admitted/drawn logical companions when provenance resolves. Resolved native
repeat/age values describe observed samples only. Both readers validate finalized `.health.json` receipts against their
exact retained segment bytes; absent receipts stay unknown and pruning is explicit. Clean sink health does not prove
source event emission or native freshness acceptance. Missing or ambiguous joins refuse revision metrics.
`Fast_Reactivity_Baselines.md` section 12 owns the identity contract and validation status. Plain `--frame-trace`
remains the low-observer binary trace. Add `--gui-stall-stacks` only when all-thread Python stacks are needed for a
steady-state GUI-wake stall; that companion is separately admitted and disarms during lifecycle windows. Its wakes are
the Visualizer's, which a Settings session parks, so with the same admission each Settings session runs a GUI-thread
heartbeat (50 ms) feeding a sampler of its own: `gui_stall_stacks_settings_session.log`, the GUI thread's stack at 150
ms of silence and again every 100 ms while the stall lasts, then its length (`start_gui_heartbeat`; `Current_Plan.md`
13.2t). It never warns or counts outside that log, and ends with its session. Its dedicated observer thread is
created/retired through the central affinity-lane threading infrastructure so the sampler remains independent of product
work queues without owning a raw ad-hoc thread or a second product cadence.

### Display 1 run harness (`tools/d1_run.py`, the lead's; 1B.14)

The real saver from source on one named display, bounded, with frames, logs and the frame trace brought back. Lead-run
for visible runs (operator, 11 Nov: bounded runs on Display 1 are permitted; 12 Nov: Display 0 only rarely, for a
specific check nothing else can make, with `--allow-primary`, never in tests or automated runs); agents run it only with
`--hidden`. A `--hidden` run whose display is absent (Display 1 switched off) runs on Display 0 instead, every window
still invisible under the hidden guard, and prints a NOTE (operator, 12 Dec); a visible run still refuses.
`--private-desktop` (below) is for anyone. `--help` prints the ready recipes (the first: Spline Curve's bar border at
the card edge).

```powershell
.venv\Scripts\python.exe tools\d1_run.py --list-displays
.venv\Scripts\python.exe tools\d1_run.py --display 1 --profile <copy of %APPDATA%> --mode devcurve --seconds 30 `
    --step 12:grab:steady_a --crop left-mid --crop bottom-left --zoom 4 --label devcurve_card_edge
```

- **Launch:** `main_dashboard.py` (default), `main.py` or `main_diagnostic.py` (`--entry`) with
  `--only-display <index> --exit-after <seconds> --frame-trace --noupdates` (`--updates` lets it fetch), `--diag
  NAME` flags (`run_matrix`'s safe set), `--app-arg` experiment tokens, an optional recorded-music `--clip`, from a copy
  of `--profile` (a folder holding `SRPSS` and `SRPSS_Dashboard`; default the frozen set, as the live check; `%APPDATA%`
  only to reproduce the operator's own setup): `--mode`/`--preset`/`--viz-set` edit the copy's Visualizer
  (`visualizer_live_check._prepare_profile`), `--setting DOTTED.KEY=JSON` goes through the copy's real `SettingsManager`
  and is read back. The runner reuses `visualizer_live_check.isolate_profile_paths` / `install_recorded_music` /
  `install_invisible_windows`.
- **Three things a run does not say aloud** (26 Dec): the Visualizer is left out when its media card belongs to a
  display that is not there (`visualizer suppressed` in the log; `--setting widgets.media.monitor=1` brings it to the
  first one); a transition that is switched off in the profile is replaced by one that is on; and a picture asked for
  while a transition runs is refused (`transition_work_pending`). What really ran is in `screensaver_perf.log`,
  `stage=transition_resolved`.
- **Steps** `AT:KIND:ARG`, AT seconds after the first reveal: `grab:LABEL` (the next frame the window renders, read back
  from its swap chain through QRhi on its render thread inside `afterRendering`, at the window's device pixels, on
  OpenGL and Vulkan; the image is made and encoded on a writer thread, and the step records `render_thread_ms`;
  never `QQuickWindow.grabWindow`: it blocks the GUI thread, holding the GIL, until the render thread renders, and
  hung the saver while Python still drew there), `screen:LABEL` (the composited desktop
  of that display; refused with `--hidden`), `key:NAME`, `move|click|rclick|dblclick:X,Y` (device-pixel client
  coordinates) or `:@objectName` (that item's centre), all posted with `PostMessageW` to the saver's own window on that
  display; the system cursor never moves. `drag:X,Y` or `drag:@objectName` holds the left button there, moves it (300,
  90) device pixels in 24 moves over 0.6 s and releases (a held-left orbit of the card). An event filter on the window
  counts what arrived (`d1_state.json` `received`); posted input that never arrived fails a visible run. `--crop` points
  (`left-mid`, `bottom-left`, ...) of `--item` (default `visualizerCardFrame`) are cut `--crop-size` device pixels
  square and zoomed `--zoom` times nearest-neighbour.
- **Fail closed:** refused (exit 2) off Windows, with fewer than two displays, for a missing index, for the primary
  (Qt's or Windows') without `--allow-primary`, for an unmatched Windows monitor, a step less than 3 s before the
  self-exit, an unknown setting. A guard (4 Hz) kills the tree when a visible saver window lies on another monitor (exit
  5; `--hidden`: when one could show a pixel at all); a watchdog kills it `--startup-grace` + `--teardown-grace` after
  the deadline (exit 4); a missing reveal, a failed step, no `--exit-after` stop, a non-zero exit, a native fault line
  or no frame trace is exit 3. The profile copy is deleted on every path (its settings kept beside the results).
- **Output:** owner scratch, published to `.artifacts/evidence/display/d1_run/<YYYYMMDD>_<label>/` on success (a failed
  run's scratch is kept and printed): `frames/<label>.png`, `frames/<label>__<crop>_x<zoom>.png`, `d1_state.json` (each
  step, the window's client size, DPR, screen, the item's logical and device rectangle, the Visualizer's mode and
  display-wide state), `summary.json`, `plan.json`, `runner.txt`, `logs/` (the frame trace included).
- **Two displays, one always invisible** (`--with-hidden-display N`, 1C.2): display N joins the run with its window
  presented but invisible (empty region; the guard kills the run if that window could show a pixel,
  `window_could_show`), the runner narrows the manager's selection to exactly the two displays (`install_display_pair`),
  and steps reach it as `KIND@N` with `grab`, `hover` or `press` (in process: `QCoreApplication.postEvent` to its
  window, since posted Win32 pointers are dropped by its empty region). The second recipe in `--help` drives a
  Visualizer move toward Display 1. Refused with fewer than two displays present.
- **Where a secure saver runs** (`--private-desktop`, operator, 16 Dec; `tools/private_desktop.py`): the same run on a
  desktop that is not the user's, so a bug that only a locked or secure saver shows is found here first. The windows
  are ordinary and no display shows them (`SwitchDesktop` is never called; the guard kills the run if that desktop
  became the active one), so posted input and `grab` work, any display may be named and two may join without
  `--allow-primary`; `screen` is refused. Run the Diagnostic build with `--entry diagnostic`. It cannot reproduce the
  lock and unlock, Windows ending a secure saver at the unlock, a SYSTEM token or real input, and its windows are not
  composited, so it is never evidence of cadence or frame pacing. A link clicked in such a run really reaches the
  helper's queue: leave links alone. Tests: `tests/test_private_desktop.py`.
- **The product's Settings** (16 Dec): `settings:open` makes the request the display's input makes; `settings:close`
  closes the dialog as its close button does and records whether it was a live session and what still paused the saver.
  A `grab` while it is open fails if the displays were destroyed.
- **Live settings** (1D.2): `set:DOTTED.KEY=JSON` writes one setting through the running saver's own `SettingsManager`
  (as a Settings write would, so the product's live settings route reacts) and reads it back; `--setting` and `set`
  both take a member of a mapping-valued setting as a dotted key (`widgets.spotify_visualizer.fullscreen_overlays.
  display_style`), merged into the stored record. The third recipe in `--help` runs each Fullscreen Visualizer display
  style and a style switch while expanded.
- **Cold native pipelines** (`--salt [NUMBER]`): every shader the native core gives the driver carries one number for
  the run (default a random one, drawn in the parent; `1..0xFFFFFFFF` repeats one), so no cache has seen its pipelines;
  a second use in the run is warm, as it would be. The core puts it in after the recipe and its key were taken
  (`pipeline_door.h`), as the module's generator word and one `OpSourceExtension`, so keys and pictures stay, and its
  own built-in shaders carry it too. Not salted: Qt Quick's own pipelines (QML's ShaderEffect packs, the composite's
  material) and OpenGL. The number is in `plan.json`; `pipelines.json` is the door's account at the end: for each who
  asked (`window`, `job`, `twin`, `list`) how many, how long together, the longest, and how many took over 100 ms. A
  `long` one of the window's is a frame that waited. Test: `tests/test_d1_run.py`.

- **Many scenes in one run** (`--showcase-session FILE`, `tools/showcase_session.py`; set by `tools/showcase_core.py`
  only): the runner changes theme, preset, arrangement and wallpaper between slides through the product's own owners and
  reads each finished scene from the window (`_FrameGrab`, `frame_image`; `_shown_box` crops it to the display). A
  driver can wait for each coordinated reveal through `D1Driver.reveal_hooks`. Its stand-ins, installed before the app:
  no network (`NoNetwork` refuses and counts every host but this machine), no media player, no Steam key, a calm example
  computer for System Stats. Each slide brings its own music and texts; its picture is the frame at the chosen second of
  that music (`_note_when_the_music_begins`, `next_moment`). What it is
  for: [Release Media](Release_Media.md), "The showcase that makes itself".

### Studio harness (`tools/studio_harness.py`; plan step 7)

Settings and a Studio through the product's real path, in one `d1_run.py` run of the saver on one display
(`--studio-session`): `--settings-at` seconds after the first reveal the saver's own Settings entry (the context menu's
Settings action on that display's window; the saver has no Settings key), then the Visualizers page and the mode's
OPEN STUDIO button (a press and release queued to the button, d1_run's in-process route), a mode switch through the
shell picker's `modeSwitchRequested`, the shell's Close (`requestCloseFrom("close button")`) and the dialog's own close.
Each stage (`settings_open`, `studio_open`, `studio_swap`, `studio_exit`, `settings_close`) is grabbed every 50 ms until
its edge plus `--dwell`, and written as one animated WebP; `studio_harness.json` holds the timeline, every `[STUDIO]`
line (the `live` lines listed apart) and each stage's time to full visibility (Settings: shown at opacity 1; the Studio:
its controller's `presented`; the exit: the Studio window destroyed with Settings back; the close: Settings hidden).

```powershell
.venv\Scripts\python.exe tools\studio_harness.py --hidden --mode spectrum --switch-to sphere --label before
```

- **The Theme Studio (22 Dec):** `--theme-studio` presses the Themes page's OPEN STUDIO instead. `--commit KEY=JSON`
  then edits a part of the draft (`ui/studio/appearance/draft.py`'s keys, e.g.
  `'widgets.colors.card.background=[10,90,40,200]'`), `--save` is Save As New Theme with its question answered, and the
  report's `theme` names the theme the profile chose and the one the saver drew with. `--step AT:KIND:ARG` is passed to
  `d1_run`, e.g. `--step 5:grab:before --step 50:grab:after` for the saver's own pictures before Settings opens and
  after it closed.
- **The edit-and-save path (plan 13.1, 11 Dec):** `--commit PROPERTY_ID=JSON` (repeatable) commits Studio edits through
  the bridge's `commitValue`, one per dwell, once the first mode is fully visible; `--save` then runs Save, and is
  refused unless the mode's selected slot is Custom (a curated preset's file is never written); `--switch-to none`
  exits from the opened mode without a swap; `--setting DOTTED.KEY=JSON` (repeatable) is passed to `d1_run`;
  `--workspace ID` switches the Studio's workspace and `--apply-preset 'GROUP=PRESET_ID'` applies a card's starting
  point (e.g. `'Sheet=satin'`), both in command-line order with the commits. Every 50 ms tick records a
  `native_in_flight` event in `studio_harness.json` whenever the core's in-flight counts change (the kinds a
  destruction barrier waits for, `job_images_retiring` among them), so the timeline shows which step leaves native work
  in flight. `--gui-stall-stacks` passes the saver's stall sampler through (`--diag gui-stall-stacks`), Settings
  session heartbeat included, for attributing a GUI stall in Settings or the Studio by stack (plan 13.2t). The
  operator's 9 Dec path (R-282), with Waveform fullscreen on the display and its Custom slot selected:

```powershell
.venv\Scripts\python.exe tools\studio_harness.py --hidden --mode waveform_ribbon --switch-to none --workspace material --commit waveform_ribbon_pulse_speed=12 --apply-preset 'Sheet=satin' --apply-preset 'Sheet=crystal' --apply-preset 'Sheet=satin' --dwell 2.5 --setting widgets.spotify_visualizer.expanded_display_requested=true --setting widgets.spotify_visualizer.preset_waveform_ribbon=7 --label operator_path
```

- **Play first to time an edit while playing.** A Studio opens paused, where an edit shows at once and is then replayed
  exactly (about 1 s for Waveform at 4K). `--play` before `--commit` presses Play: there an edit plays on
  (`Visualizer_Studio.md`, "An edit while playing plays on"). The 12 Dec receipts timed paused edits.
- **Hidden (agents):** every window is presented with an empty window region before its first show (the saver's through
  `install_invisible_windows`, Settings and the Studio window here), tooltips and `StyledPopup`s are never shown, and
  the displays never rejoin the topmost band at the Settings session's close (an invisible window is never topmost);
  `d1_run`'s guard kills the run if any window could show a pixel. Frames are composed in process: Settings rendered by
  Qt at its window opacity, each Studio window (the held old one too) read back from its swap chain with alpha
  (`d1_run._FrameGrab`), at their places over a grey backdrop. It proves the plumbing and the times, not the composed
  desktop. Each grab costs the GUI thread (`frame_grab_ms`: mean about 8 ms, longest about 40 ms).
- **Visible (the lead, Display 1 only):** the same run without `--hidden`; each frame is the display's own picture.
- **Output:** layout `studio/harness` (`.artifacts/evidence/studio/harness/<YYYYMMDD>_<label>/`): the five WebPs,
  `studio_harness.json`, and d1_run's own files (`summary.json`, `d1_state.json`, `logs/`). A stage that misses its
  edge in 25 s fails the session, which then closes the Studio and Settings.

### Fullscreen Visualizer display styles, offscreen (`tools/expanded_display_styles_evidence.py`; 1D.2)

Each display style (Default, Borders To Edge, Hide Borders) of a 2D and a 3D framed mode on the hidden production host
(`HiddenDisplayHost`, nothing shown), on a real photo wallpaper with the preset toast on its card: one PNG per mode and
style, one sheet per mode (the styles side by side and 4x crops of the card's corner and right edge) and `report.json`,
under `.artifacts/evidence/visualizers/shared/expanded_display_styles/<YYYYMMDD>_<label>/`. The photo is set through
`HiddenDisplayHost.set_photo` (it waits for its fade) and each style is read only once settled on a condition
(`settle_style`: the preset toast fully revealed, no overlay slot part way, the native item's fade over), since those
fades run on the wall clock. Not physical acceptance (no window, overscan or Qt Quick stretch): that is the D1 recipe
above.
- **Hidden proof only:** a `--hidden` run proves launch, `--only-display`, the reveal, the steps, the readback (the
  invisible window still renders: its frames are real), crops, logs, the self-exit and teardown. It cannot prove what
  the panel shows through DWM, nor posted pointer delivery (Qt drops a posted pointer whose position lies over another
  window, and the hidden window has an empty region). Tests: `tests/test_d1_run.py`, `tests/test_only_display_cli.py`.

### Built product run (`tools/built_product_run.py`)

`d1_run.py` patches the engine inside a source process; a compiled product cannot be driven so. This tool runs the
product a build made and drives it from outside: posted window messages, the control names Settings and the Studios tell
UI Automation, and the product's own logs. It serves `Docs/Tasks/Watchlist.md` "Frozen release gate".

```powershell
.venv\Scripts\python.exe tools\built_product_run.py release\diagnostic --scene probe
.venv\Scripts\python.exe tools\built_product_run.py release\diagnostic --scene all
.venv\Scripts\python.exe tools\built_product_run.py release\diagnostic --scene mode --mode concrete_rain --preset 2
```

- **What each scene proves.** `probe`: the native core loads from inside the build, its ABI, what the unpacked product
  lacks of what the source needs, and that it holds none of the music player's parts, codec test files or private files
  (`UNWANTED`). `saver`: first frame, a wallpaper change, the Context Menu (proved by its Settings row opening
  Settings), the self-exit. `slots`: the layout slots' preview: the first press loads nothing, the second does, a
  picture of an earlier session is found, a slot without one gets it, the product can read what it wrote (with a damaged
  picture as the control), Esc closes the preview and then the saver. `mode`: one frozen mode, or one of its presets
  (`--preset N`), is admitted and draws, a slot is loaded on it, and it leaves by Esc. `settings`: every page.
  `guided`: Guided Setup. `visualizer_studio`, `theme_studio`: OPEN STUDIO, its first frame, its control names, its
  close. Every scene: exit code, warnings, errors and native faults in the logs, the `[ICON]` line, the backend, and
  that no process is left.
- **The sandbox.** `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `PROGRAMDATA`, `TEMP` and `TMP` move to
  `D:/Temp/Scratch/SRPSS/built_product_run/<product>/`. `USERPROFILE` must be among them: the onefile extraction and
  Qt's caches follow the profile folder, not `LOCALAPPDATA`. The frozen profile is copied in, and themes, presets and
  sounds are laid out as an installer lays them out, from the product's own packed copy.
- **Never read the screen.** On a private desktop `BitBlt`, `PrintWindow(0)` and `QScreen.grabWindow(0)` return the
  user's REAL screen (23 Dec: the prototype saved pictures of the operator's browser; they were deleted). The tool reads
  with `PrintWindow(PW_RENDERFULLCONTENT)` alone, checks that read on a window of its own before each run, and keeps a
  picture of a display only when it shows the sandbox's own wallpaper. The product's `\` capture uses
  `QScreen.grabWindow(0)`, so it is never pressed.
- **Pictures of the saver come from the product.** Its window and the Studios' read back blank on Vulkan and on OpenGL.
  But a layout slot's picture is a quarter-size JPEG the product makes of its own window's frame
  (`rendering/quick/scene_picture.py`, never a screen): `mode` and `slots` load a slot and keep that picture as
  `<product>_<scene>_<mode>.png`. The media card in it shows what plays on this machine. The Studios' proof is the log.
- **The installed Reddit helper.** An ordinary Screensaver runs the installed scheduled task at its start. A healthy
  heartbeat in the sandbox makes it reuse "the running helper"; without one the tool refuses, and it reads the helper
  log afterwards.
- **NVIDIA's updater.** The driver starts four or five `nvngx_update.exe`, each with a console host, inside every start
  that asks for DLSS, Settings alone too; they end by themselves and can outlive a short run by ten seconds. The tool
  names what is left and answers only for the product's own processes (`left_behind`).
- **`0x8001010d` in a crash log** is this tool's UI Automation question reaching Qt inside a sent message, reported as
  `automation_noise`. It does not occur in a scene that asks nothing (`guided`, `mode`).
- **Time a mode needs.** `first_draw_s` in the report is the time from the mode's first second on screen to its first
  draw. On empty caches the old Dashboard's Shockwave Grid needed 12 s (23 Dec, GPU shared). A mode's run waits up to 90
  s for that draw and leaves by Esc when it is done; `--seconds` is only the most it may take.
- **Where the output goes.** Pictures, reports and every run's logs go to
  `evidence/build/built_product_run/<date>_<product>_<scene>_<time>/` (one folder for a whole `all`), published only
  when the run is sound; a failed one stays in `scratch/built_product_run/` and its path is printed. The product's
  sandbox is separate and is reused by the next run.
- **It cannot prove** an installer, the taskbar, a real lock or unlock, sound, or cadence. Tests:
  `tests/test_built_product_run.py`.


`tests/run_chunked.py` is the maintained test-runner entrypoint. Do not add a secondary test-runner facade or bypass the
runner's profile-isolation policy.

### Retained Visualizer causal/lifecycle diagnostics — no active investigation

The post-switch performance investigation is closed, but two explicitly admitted diagnostics remain useful if future
normal use/logs expose a persistent or traceable Visualizer issue:

```powershell
python tools\visualizer_switch_abc_harness.py auto --condition A --layout-slot 1 --workers 4 --log logs\screensaver_perf.log --out .artifacts\evidence\performance\visualizer_switch_abc\<YYYYMMDD>_a\abc_A.auto.json --rep-out .artifacts\evidence\performance\visualizer_switch_abc\<YYYYMMDD>_a\abc_A.json --run-cmd "python main_dashboard.py --usage --viz --perf --life"
```

`visualizer_switch_abc_harness.py` uses the R-80 window-local event-loop oracle and fails old rolling-only causal logs
closed. `--abc-drive` and `--viz-switch-telemetry` are explicit diagnostic admissions; the retained render-host
ownership telemetry is boundary-only and allocates only when admitted. The closed P4 per-frame/per-draw
presentation/fence timing hooks were removed and must not be restored without a new reproduced defect and a concrete
missing fact.

These harnesses are **not scheduled work** and rapid-switch startup hitching alone is not a defect. Reopen only from
future evidence that persists/grows after the triggering activity. R-80 is the permanent historical oracle/failure
record.

## 2. Quick transition regression harnesses

For the expanded effects, render deterministic textured progressions through the production GL host:

```powershell
./.venv/Scripts/python.exe tools/transition_contact_sheet.py --effect glass_shatter --direction center_out --output-dir <output-directory>
./.venv/Scripts/python.exe tools/transition_contact_sheet.py --effect pixel_accretion --width 3840 --height 2160 --output-dir <output-directory>
./.venv/Scripts/python.exe tools/transition_contact_sheet.py --effect melt_drip --source <source-photo> --destination <destination-photo> --animate --output-dir <output-directory>
```

The tool accepts optional `--source` / `--destination` photos. `--animate` writes a 60-frame, two-second WebP
progression. The frames are the native core's (`tools/native_transition_capture.py`, N5.2h), no window. Effect IDs and
ownership are in `Docs/Reference/Transitions.md`. Offscreen timing and captures do not close operator
heavy-load/freshness acceptance.

These commands are retained regression/acceptance harnesses for the current Quick transition implementations; they are
not an implementation checklist.

**GL object ledger.** `tools/gl_object_ledger.py` wraps the `OpenGL.GL` create/delete pairs the renderers use and keeps
live object names per kind (textures, buffers, vertex arrays, framebuffers, renderbuffers, queries, programs, shaders,
syncs): a deterministic, load-independent leak and first-frame-allocation detector.

**Headless cost baselines on a busy machine** (how to run them, read them and what to expect:
`Docs/Reference/Benchmarks.md`). `tools/overhead_baseline.py` measures every showcase transition on the native core,
offscreen (no window): the frame's wall time relative to a native Crossfade control measured in the same pass,
round-robin over rotating orders, so a busy machine moves case and control alike. Since 28 Nov (N5.2h) it measures no
Visualizer mode, no GPU query and no call counts, and the stored baselines in `tools/baselines/overhead/` are older than
that and cannot be compared with a new run. A Visualizer mode's GPU time per pass is
`tools/visualizer_replay/native_stream_cost.py`.

## 3. Transition discriminator expectations

The transition tests on the native core's hidden host (`NativeTransitionCapture`, `tools/native_transition_capture.py`,
N5.2h; the real-GL smokes that judged the deleted Python node are gone) protect parameter-sensitive transition behavior.
Do not create a separate strengthening project merely because this section is detailed.

For parameter-sensitive cases hold constant, as applicable:

```text
source image
destination image
seed
logical/framebuffer size
progress
effect time
```

and vary only the parameter being tested.

Effect-specific midpoint/contrast oracles supplement exact endpoints:

- Ripple: count1/count3/count8 produce distinct radial/ring structure;
- Crumble: release weighting changes deterministic closed-prism departure, rough broken sides and parent-bound chip
  debris;
- Particle: direction/mode changes centroid/angular/radial structure;
- Burn: front/core/glow/char progression is distinct from a wipe; smoke/ash toggles prove their own
  regions but do not replace core-burn proof.

Do not restore retired mosaic assumptions: Crumble owns weighted parent release and polygon-seam debris, not a mosaic
mode.

## 4. Transition request and parameter tests

Direct parameter -> value wiring is an ordinary focused pytest regression. It supplements the core's hidden-host
transition tests (`NativeTransitionCapture`). (The common GL-state fence went with the Python render host at N5.2h.)

See `Docs/TestSuite.md` and `Docs/Guides/Transition_Change_Checklist.md`.

## 5. Visualizer authored-fidelity evidence

The old Visualizer replay executable is retired because it imported the deleted replay physical owner. **Do not restore
that host.**

Preserve authored evidence through current temporal/viewport tests plus `tests/fixtures/visualizer_replay/`,
`tests/goldens/visualizer_replay/` and `tests/goldens/visualizer_temporal/`. The former replay-fixture generator is no
longer in the current tree; fixture/golden data remains evidence and must not be regenerated through a resurrected
replay presenter.

Do not regenerate goldens merely because implementation ownership changed. For Bubble, the stored references and proof
layers are `Docs/Guides/Fast_Reactivity_Baselines.md`.

## 6. Visualizer logical-runtime permanent gates

### Extruded Bubble forensic tools

Use bounded, explicit sidecars for the open EB investigation; production never imports these tools. They write only
requested evidence directories, preserve Settings/presets, and restore process-local observation patches. Native
NVIDIA/offscreen frames are pixel evidence, not physical/display/listening acceptance. The full findings, measurement
definitions and known tool limits are in the Extruded Bubble historical ledger §6–18. EB is accepted; these tools are
reused only when a concrete regression is reopened. Prefer `anything_mixed2.jsonl`'s opening seconds and accepted 2D
Bubble as a positive response comparator, then quiet→loud/heavy/soft recordings.

```powershell
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_forensics --clip logs/visualizer_recordings/anything_mixed2.jsonl --output .artifacts/evidence/visualizers/extruded_bubble/forensics/<YYYYMMDD>_eb --duration 12 --preset 1 --size 1672x941 --capture --fps 12 --gif
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_forensics --clip logs/visualizer_recordings/anything_mixed2.jsonl --output .artifacts/evidence/visualizers/extruded_bubble/forensics/<YYYYMMDD>_controls --duration 8 --probe-controls
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_log_inventory --directory F:/Programming/Apps --output .artifacts/evidence/visualizers/extruded_bubble/log_inventory/<YYYYMMDD>_archive/archive_inventory.json
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_held_bands --output .artifacts/evidence/visualizers/extruded_bubble/held_bands/<YYYYMMDD>_run/held_bands.json
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_coverage_probe --output .artifacts/evidence/visualizers/extruded_bubble/coverage/<YYYYMMDD>_run
.\.venv\Scripts\python.exe -m tools.visualizer_replay.extruded_bubble_world_probe --clip logs/visualizer_recordings/anything_mixed2.jsonl --output .artifacts/evidence/visualizers/extruded_bubble/world_probe/<YYYYMMDD>_p7 --preset 7 --at 4 --size 1672x941
.\.venv\Scripts\python.exe -m tools.visualizer_replay.bubble_response_comparison --clip logs/visualizer_recordings/anything_mixed2.jsonl --output .artifacts/evidence/visualizers/extruded_bubble/paired_body/<YYYYMMDD>_run --duration 12
# Parity+ against 2D with Dynamic Floor ON, each mode's bands recomputed from PCM with its own floor:
.\.venv\Scripts\python.exe -m tools.visualizer_replay.bubble_response_comparison --clip logs/visualizer_recordings/anything_mixed2.jsonl --output <new dir> --duration 60 --window 0,60 --reanalyze-pcm --set bubble.bubble_dynamic_floor=true
.\.venv\Scripts\python.exe -m tools.visualizer_replay.bubble_breathing_continuity <dir> --report <dir>/continuity.json
.\.venv\Scripts\python.exe -m tools.visualizer_replay.bubble_breathing_overlay <dir> --window 10,20 --output <dir>/overlay.png
```

`pcm_reanalysis.reanalyzed_bubble_bands()` is the one PCM-reanalysis seam for these tools and the recorded-reactivity
tests: it recomputes body DSP from each frame's native PCM with the replay worker's configured floor/Sensitivity and
routes both Bubble's and EB's production getters. `bubble_breathing_continuity` reports per-segment range, swings/s,
reversals (incl. at maximum) and flat share; `bubble_breathing_overlay` plots per-ID curves with each mode's actual
body input (PIL only). Method and pitfalls: `Docs/Guides/Visualizer_Reactivity_Authoring.md` §13A.

Capture directories must be new. Without `--capture`, the EB tool records the full logical/instance custody trace
without GL. Stable IDs, alpha/cluster/pop exclusions and body followers distinguish actual response from population
churn. Native paired zero-swell frames show whether radius reaches pixels; they do not segment a particular
silhouette. Projected radius/centre fields are first-order estimates only for spheres fully in front of the near
plane; eye-inside/near/behind cases retain world instances with an explicit regime flag and no radius estimate.
Mature projection aggregates also require conservative frustum candidacy; this still does not segment a visible
silhouette. Do not accept the old world-response capture's unqualified near-plane extrema as huge musical growth.
`--passes` serializes draw timing and must not
be compared to independent total-frame timing as if it were an ordinary frame budget.

`source_receipt.json` records relevant source hashes and a tracked-diff digest before replay; a changed source
hash rejects the run. The EB observer also retains exact bounded producer files under each case's `source/`,
including the shared defocus owner, so rejected uncommitted attempts remain reproducible after further edits.
Radius `swell` is a **signed offset from nominal radius**: `1+swell` may be below 1.
The zero-swell intervention therefore removes both contraction and expansion. Compare per-ID minima as well as
excursion/peaks; use `--fps 30` or `60` for temporal inspection, alongside logical timestamps. These are sampled
recorded logical states, not interpolated display frames. GIFs are silent. PCM histories may have ambiguous
overlaps; do not claim a reconstructed soundtrack is verified merely because each individual history is lossless.

The ray probe holds one production snapshot fixed and varies only Ray Softness (0/1) and the simulation ray
driver (0/.5/1), saving native PNGs, a labelled grid and mapped consumer values. Other layers stay unchanged;
its central RGB mean is a fixed-region brightness observation, not segmented shaft luminance or musical fidelity.

The held-band comparison selects an actual hot vocal frame but clears further discrete events/transient lanes;
it tests steady support rather than repeatedly firing that frame's snare. It is not continuous music. Optional
`--simulation-ref <commit>` loads only that simulation module from Git into the tool process, with its compiled
hash recorded; other source stays current. It never changes checkout state. It rejects pre-world-metric simulation
overrides; reproduce old normalized-metric receipts with their archived tool rather than mix coordinate systems.
Its current projected estimates require fully-forward ordinary frustum candidates, while the separate logical
ratio summary includes mature ordinary identities of each authored class regardless of view.
The coverage probe instead draws
one frozen primitive through unmodified ordinary/cluster shaders, with coverage diagnostic/OIT readback and
center/edge placement. It isolates silhouette conventions, not the identity of a bubble in an operator screenshot.

The world probe freezes one real snapshot, then renders twelve yaw views plus tilt/zoom/pan interventions through the
production host. It retains the exact world bubble/wake/cluster records, settings, clip/source hashes and native
PNGs/contact sheet. Per-view estimates use the production physical eye, authored lens/pan/offset/light-mode bound and
sphere/side-plane margins; metadata records the resolved eye and lens tangents. Global count and conservative
ordinary-frustum candidates are distinct; those estimates do not count visible pixels, fused surfaces or procedural
populations. No simulation advances between views, so this does not validate Auto Rotate, temporal continuity or musical
timing. Cold compilation and camera changes also make its GPU query values unsuitable as a controlled product benchmark.
Use fresh output directories.

The paired body tool replays the identical source samples/cadence through both production simulations and
records actual 2D clean pulse input, EB band input, resolved presets, per-ID radius/nominal and exclusion state.
It reports actual input mismatches, preserving data rather than silently repairing them. Window summaries require
an identity to be mature for at least 80% of the selected samples; 2D promoted and EB fused/popping/leaving bodies
are excluded. Each identity's own extrema are aggregated by authored class; their times need not coincide.
Empty classes indicate a coverage gap, not zero reaction. These logical-ratio distributions are not synchronized
pixel parity, onset latency or listening acceptance. Repeat `--window start,stop` for explicit source sections.

`--set KEY=JSON` is an in-memory override. Ordinary replay serves recorded post-DSP bands, so technical overrides
cannot demonstrate live Sensitivity/Floor behavior. Optional `--reanalyze-pcm` explicitly recomputes production
body-band DSP on requested-size native PCM tails while retaining recorded onsets/loudness/sampled cadence. It is
a **hybrid diagnostic**, not exact native-callback/live reproduction; Auto's negotiated block and skipped native
callbacks are not recoverable. Do not infer that its flat bands were present in an operator run or change accepted
shared DSP from that evidence alone. Settings receipts from ZIPs prove authoring, not eventual shader consumption;
retained rotations overlap and are not independent runs. The inventory evaluates only selected literal settings,
never arbitrary logged code or complete user widget payloads.

### Waveform Ribbon and Studio tools

Sidecars only; production never imports them. Recorded PCM is reanalysed through the production worker and never
shifted to hide latency. Pixels are evidence, not visual or listening acceptance (`Docs/Tasks/Waveform.md` 7.1).

```powershell
# Realised body motion against a same-clip paused control (no renderer)
.\.venv\Scripts\python.exe tools\visualizer_replay\waveform_ribbon_motion_audit.py --clip logs\visualizer_recordings\anything_mixed2.jsonl --preset 3 --output <new dir>
# Native-PCM floor A/B and pooled raw/music statistics; --mode-output also hashes every body/birth publication
.\.venv\Scripts\python.exe tools\visualizer_replay\waveform_ribbon_signal_audit.py --clips <clip.jsonl> [...] --output <new dir> --mode-output
# DevCurve: drive distributions (fraction of Range, time above .9), realised displacement vs a lockstep no-energy
# twin, quiet/loud 2 s windows, slope-limiter/clamp occupancy, per-band accel/jerk and a space-time map PNG
.\.venv\Scripts\python.exe -m tools.visualizer_replay.devcurve_reactivity_audit --clip logs\visualizer_recordings\human_heavy1.jsonl --preset 1 --output <new dir>
# DevCurve kicks in continuous play (recordings back to back, never reset; the same clip twice pairs identical kicks):
# drive / visible-reaction jump within 150 ms vs the 300 ms before, by time in play and passage; `locked_*` are the
# kick-locked synchronous averages (mean trace first: the per-kick max-minus-mean is biased upward on any noisy
# trace), and `geometry` gives per recording the time at the limiter/clamp cap, near-floor and soft-cap shares and
# the drive reach (all ticks / loud ticks)
.\.venv\Scripts\python.exe -m tools.visualizer_replay.devcurve_continuous_kicks --preset 1 --output <new dir> --clip logs\visualizer_recordings\human_heavy1.jsonl --clip logs\visualizer_recordings\human_heavy1.jsonl
# Side-by-side time strip from capture MP4s (motion review aid)
.\.venv\Scripts\python.exe tools\visualizer_replay\capture_time_strip.py --ffmpeg <ffmpeg.exe> --output .artifacts/evidence/visualizers/<mode>/time_strip/<YYYYMMDD>_<label>/strip.png --start 5 --step .125 --count 8 <run dir> [<run dir> ...]
# Hidden Studio capture (no window, in-memory store): one PNG per workspace plus timings; --mode picks any registered Studio,
# --clip a shipped clip (analysed by the mode's own worker), --set KEY=JSON overrides one value (nothing is saved)
.\.venv\Scripts\python.exe tools\waveform_studio_capture.py --output <new dir> [--mode extruded_bubble] [--preset 1] [--framing fill]
.\.venv\Scripts\python.exe tools\waveform_studio_capture.py --mode spectrum --preset 3 --clip rag_doll --time 7 --set spectrum_rainbow_ghost=true --output <new dir>
.\.venv\Scripts\python.exe tools\waveform_studio_capture.py --mode extruded_spectrum --preset 0 --clip rag_doll --time 7 [--framing card --set extruded_spectrum_turn=0.6] --output <new dir>
# One inspector group per capture: --expand <group title> opens it, --scroll-to-group <title> scrolls it to the top
# of its panel; the JSON records every open group's on-screen rectangle under "groups" (for crops and sheets)
.\.venv\Scripts\python.exe tools\waveform_studio_capture.py --mode extruded_bubble --workspaces bubbles --expand Motion --scroll-to-group Motion --transparent --output <new dir>
.\.venv\Scripts\python.exe tools\spectrum_studio_replay_budget.py --budget 0.008 --out <new dir>\after.json
# Hidden capture of a Studio's shape instrument in its states (real mouse events, no window, nothing saved): the
# instrument and its 2x per state, the whole Studio at rest and mid-drag; --theme a shipped theme's name or any .srappearance, --dpr the pixel ratio
.\.venv\Scripts\python.exe tools\studio_shape_capture.py --mode spectrum [--theme "Pearl Blush"] [--dpr 1.5] [--states rest,drag] --output <new dir>
# Hidden Studio slider drag (real mouse events, no window): per-move and per-frame cost, previews applied, values-map
# rebuilds, evaluations and analyses started during the drag and after release (nothing is saved)
.\.venv\Scripts\python.exe tools\studio_drag_profile.py --mode waveform_ribbon [--key <property id>] [--json <new dir>\drag.json]
# GUI-thread cost of a paused edit 6 s into a shipped clip (Human), Bubble / Sphere / Extruded Bubble, hidden; --budget 0 is the former one-evaluation route
.\.venv\Scripts\python.exe tools\studio_paused_edit_replay.py --mode bubble|sphere|extruded_bubble [--budget 0.008] [--clip Human] --out <evidence dir>\x.json
# The program variant an identity run records for Extruded Bubble variant b under --backend vulkan|opengl (hidden, 8 s)
.\.venv\Scripts\python.exe tools\visualizer_replay\identity_variant_probe.py --backend vulkan|opengl [--seconds 8] --out <evidence dir>
```

Lab tools live under `tools/labs/` (`waveform_ribbon_lab.py`, `waveform_ribbon_targets.py`,
`waveform_ribbon_music_bakeoff.py`, `waveform_ribbon_reactivity.py`, `waveform_ribbon_recorded_input.py`,
`ribbon_lighting.py`); their gates are in `Docs/Reference/Waveform_Ribbon_Lab_Plan.md`.
`tools/qml_import_contract.py` exposes the frozen build's QML import allowlist (owned by `tools/build_layout.ps1`) so
tests fail on an unreviewed QML import before a release build does.

### Logical-runtime contract checks

Search current tests by contract rather than stale test names when needed:

```powershell
rg -n "VisualizerLogicalRuntime|generation 0|mode switch|Spectrum|Pause|single clock|thread affinity" tests
```

Required properties include:

- sole authored mode-general logical clock;
- every authored logical step integrated before presentation coalescing;
- latest-state semantics, no FIFO/catch-up;
- no paint acknowledgement;
- no producer/display divisor;
- no source/event decimation;
- no display-refresh logical cap;
- worker cannot mutate GUI/Quick/GPU;
- generation zero valid;
- protected renderer-visible Bubble consequences survive coalescing;
- source freshness separate from presentation;
- worker joins cleanly;
- local SDF/stencil clip composes/restores valid inherited framebuffer state;
- 1.5 default aspect / wide/tall compatibility without anisotropic distortion.

These are permanent/future-integration gates, not instructions to rerun closed architecture-selection work.

### Native frame schemas (N2.3)

```powershell
# Spectrum's fixed-layout native record on real frames: the shipped clip replayed through the production owner, every
# frame published through a native PacketMailbox loopback (payload_schema stamp, slot-head check, reference decoder)
# and compared bit for bit with the tagged codec's decode; writes the layout table (the C++ reader's reference)
python tools/native_schema_check.py [--seconds 1.5] [--clip growing_pains] [--label check]
```

Tests: `tests/test_visualizer_engine_native_schema.py` (round trip, layout pin, namespaces, every slot-head refusal
with its unchecked-reader control, the owner's failure edge).

### Native core packet reader (N2.3)

```powershell
# The C++ packet reader (D1's own view and retire, D2's accept-edge acknowledgement, head read and one consumer, the drop
# edge, the transport rule's refusal) against the Python reference, GPU-free: the shipped clip through the production
# owner and the worker's native writer, read by the C++ reader and compared bit for bit with the reference decoder and
# the tagged codec; the adversarial table (tools/packet_reader_adversary.py) with each case's negative controls; an
# in-place writer process racing the reader's copy; D1 and D2 rounds. --rounds reference runs the Python half alone
# (no module). Exit 0 only on "N23 VERDICT PASS".
python native/core/python/packet_reader_check.py --module-dir release/native_module
    [--rounds parity table stress d1 d2 reference] [--seconds 1.5] [--clip growing_pains] [--label n23_reader]
```

The C++ reader reads the layout and every record's fields and range rules from `native/core/src/frame_abi_generated.h`,
generated from `packet_abi.py` and `native_schema.py`: `python tools/native_frame_abi_header.py` rewrites it,
`--check` fails while it is stale. Tests: `tests/test_native_packet_reader_sources.py` (no build: the header's
freshness, the source rules, the table on the Python reference with its naive control, the in-place race),
`tests/test_native_core_packet_reader.py` (the built module; skipped without a build).

### Native core hosts and frame driver (N2.2)

```powershell
# The built module (release/native_module, GitHub only) through rendering.native, one child process per graphics API:
# the hidden host (frame edge on the core's render thread, zero Python thread states, the probe pass against N0.3's
# conventions with its negative controls, detach/re-attach/close), the window host on a real window kept off screen
# (probe on Qt's render thread, detach, re-attach, destroyed mid-frame) and lifecycle cycles, each kind of ours right
# after its per-API control doing the same with Qt alone (what drivers and Qt keep per cycle themselves:
# Native_Core_N06_N07_Qt_Facts.md section J); `kept`: two windows and a hidden host one after
# another on the device the first left, ABI 88; Vulkan on the module's own instance and devices, every validation message
# attributed (only Qt 6.12.0's recorded defects excused)
python native/core/python/host_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan d3d11 d3d12] [--rounds hidden window kept lifecycle] [--cycles 16] [--label n22_hosts]
```

**A build's first frames (ABI 59, step 6 rung 2):** on Vulkan a mode content's pipelines are primed on the job thread
before the render thread creates them, so the frame that applies a program or settings change draws nothing, and the
prime's end asks for the next record through a queued update on the GUI thread. A harness that reads the change right
after its frame calls `host_check.settle_build(app, host, composite)`, which delivers the GUI's events and renders
frames while the build warms (at most `SETTLE_S`, 10 s), then renders the drawing frame. A frame with no build behind
it renders nothing extra. `generic_mode_check.py` uses it (its draw, uv and mat3 rounds), as does `field_check.py`'s
settle. When the applying frame's own record made the build's last unit, that record drew nothing (or kept the old
frame) with nothing left pending; it notes the warming reason (kept records too, since 8 Dec), so `settle_build` also
renders while the content's `last_reason` is the warming one (`warm_tail`, at most `WARM_TAIL_FRAMES`, 4).
`transition_route_check.py`'s `_drawn_frame` watches the kept-record counters (`warming_kept`, `waiting_kept`) per held
clock value instead, which also covers a content waiting for its textures (8 Dec: the route check's run starts and ends
read kept frames, 2-3 extra frames each).

Tests: `tests/test_native_core_host.py` (no build: shaders bake with the include, the build lists every source, no STL
DLL types, the probe analysis and validation rule with their controls, the Python face),
`tests/test_native_core_module.py` (the built module: the window host entry and the hidden round on OpenGL; skipped
without a build).

N0.6's remaining desktop proof uses the core, never a rebuilt P1 module. **Lead only:** run either `host_check.py` or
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

### Native core composite (N2.4)

```powershell
# The composite as a scene-graph texture node carrying the card's coverage, one child process per graphics API on one
# hidden host at 100, 125 and 150 %: texels one to one (pixel shift, CUSTOM scales, quarter turns, a frameless shell),
# plan 1C.4's clip contract on the native item (tools/card_clip_contract.py, the reading the Python node's test makes)
# in every display style, a renderer's overflow held to the display rect outside Default, a real window kept off
# screen (recorded once on Qt's render thread, nothing at rest, released when destroyed mid-frame); each with its
# negative controls; Vulkan validated, only Qt 6.12.0's recorded defects excused
python native/core/python/composite_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan d3d11 d3d12] [--rounds texels contract overflow window] [--label n24_composite]
```

Tests: `tests/test_native_core_composite.py` (no build: the geometry from the record in every style, the analysis and
its controls, the coverage inside the contract's inner edge, the material's block names, the Python face, the
verdict), `tests/test_native_core_module.py` (the hidden rounds on OpenGL; skipped without a build).

### Native core GPU timer (N2.6)

```powershell
# The per-pass GPU timer (D8 plus 2), one child process per graphics API: off is free (no timer, no query object, no
# edge touched, by the module's counts; the kept-when-off control fails them); a known-cost pass of N draws scales with
# N and its empty bracket does not; QRhi's whole-frame figure (the only one on D3D11 and D3D12) scales and agrees with
# the pass's; in a real window kept off screen, GPU-bound, results arrive latched and no read waits (the waiting read is
# the control); the figures written into a frame trace and read back by tools/frame_trace_report.py; the Vulkan and
# OpenGL forms against each other; Vulkan validated, only Qt 6.12.0's recorded defects excused
python native/core/python/timer_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan d3d11 d3d12] [--rounds off scaling window trace] [--label n26_timer]
```

Tests: `tests/test_native_core_timer.py` (no build: the judgements and their controls, every recorded pass bracketed,
no waiting read outside the control, the trace and its report, the Python face).

### Native Spectrum (N2.5)

For the reported curved bar-stroke gap, use the selected pixel diagnostic rather than a mode sweep:
`python tools/spectrum_corner_probe.py --module-dir <accepted module directory> --shader <old-or-candidate.frag> --output .artifacts/evidence/visualizers/spectrum/corners/YYYYMMDD_<take> --api vulkan --expect defect|fixed`.
Run each source in a separate process/fresh output directory. It bakes a scratch runtime QSB with the canonical baker
and uses the existing Spectrum native stream/scene seam; no C++ rebuild, baseline update or audio occurs. Record
style/flags and settings are authored consistently. Sample positions use the actual reflected native block (including
the native level gain); retained bind settings and draw state distinguish fixture failure from shader evidence. Radius-2
fractional-height, radius-4 and all four segmented corner samples must differ from the old rectangular stroke
classification; radius-zero and straight-border/fill/exterior controls remain intact. The report and PNGs establish only
those controlled pixels, not full reactivity, ghost-junction parity or visual acceptance.

```powershell
# The native Spectrum item, an OpenGL child then a Vulkan child, on the product route's own records (delivered_records:
# Spectrum's span of the parity script on the shipped clip, GPU-free, the deliveries native_record_identity.py writes;
# the OpenGL child takes them, the Vulkan child reuses them): item (frames accepted at the sync on the render thread,
# nothing recorded at rest, the head read consumes nothing, the drop edge, an unbind released on the render thread, D1's
# close during copy with its accept_after_retire control, a refused NaN frame keeping the card with a no-bars frame
# clearing it as control), seam (R-197's full-height bars at every count from 8 to 64 at each placement, R-217),
# program (a Settings-only uniform with no build, the compiled-in copy drawing the pack's pixels exactly, the content
# failure recorded once and re-armed once by a changed card); Vulkan validated, only Qt 6.12.0's recorded defects
# excused. The block, the drawn pixels and Vulkan against OpenGL are the stored baselines' (reactivity_store layers L
# and P) and native_stream_player.py's: the Python renderer those rounds compared with is gone, and the rounds with it.
python native/core/python/spectrum_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds item seam program] [--label n25_spectrum]

# Rule (a): the production owner in the hidden production scene drawn by the Python renderer, then through the product's
# native route (NativeVisualizerRoute on the Visualizer item), frame for frame at dpr 1.5; per input rows split at the
# mode switch (steady, fade), each card's window map checked against the Python renderer's own float32 rows, and every
# pixel more than a level off classified (card-edge column, peak row, cap arc, fade frame, other); worst-frame crops
# --against <accepted native_render_parity.json>: after a build round, each run against the accepted one (the native
# frames' hashes decide, "same"; where either run lacks them only the difference rows and totals compare, reported as
# "difference_identical", never "same": N29 round 2 L8); exit 0 only when every run is "same"
# --unprimed: the window is not rendered before the owner exists and the route is not prepared at attach (the product's
# unprimed path, its first frame waiting on the window's afterSynchronizing: N29 round 2 M3); a reported case, not a gate
python tools/visualizer_replay/owner_render_parity.py --native --module-dir release/native_module --offers --out <dir>
    [--runs spectrum spectrum:b ...] [--against <accepted json>] [--unprimed]
```

The work folder beside its summary holds the deliveries and the kept records; delete it once the lead approves the step.
Tests: `tests/test_native_core_spectrum.py` (no build: the card's target map at every quarter turn, the Python face, the
shader baked from the product's file, the port's constants and block members).

### Native Spline Curve (N5.1)

```powershell
# Spline Curve (devcurve) on the generic mode content, an OpenGL child then a Vulkan child, on the product route's own
# records (delivered_records, as Spectrum's above, each with its program variant and sizes): item (one record per
# accepted frame, nothing at rest, the drop edge, a refused NaN frame keeping the card, an unbind keeping the frame, a
# Settings and a record change shown on the same program, no Python thread state on the render thread with the
# GUI-thread host as control, nothing left); Vulkan validated. The generic modes' shared harness: bubble_check.py,
# oscilloscope_check.py, waveform_check.py and eb_stream_check.py load a copy and replace its pieces (use_mode), and
# native_stream_player.py plays a take through their Scene, Stream and program_item. The block, pixel and
# Vulkan-against-OpenGL rounds went with the Python renderer (the stored baselines and native_stream_player.py's rule
# (b), VULKAN_RULE_B under reference_mask / peer_frame_mask, judge those).
python native/core/python/devcurve_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds item] [--label n51_devcurve] [--control skipped_release]

# Rule (a) through the product's route for any native mode (Spectrum's run above with --mode spectrum, the default);
# each run draws its Python reference a second time over a magenta backdrop (content_backdrop) for the translucency mask
python tools/visualizer_replay/owner_render_parity.py --native --mode devcurve --module-dir release/native_module --offers --out <dir>
```

Tests: `tests/test_native_devcurve.py` (the record's fields and layout, one source per member with a control, the
settings following Settings and the card only, the module's block equal to the Python renderer's at dpr 1 and 1.5 with
controls, the admission of a self-animating mode's frames with Spectrum as control, the route's generic item, a refused
program latched until an input changes).

### The shared pixel tolerance (checkpoint audits 3 M1 and 4 M2)

`tools/pixel_tolerance.py` judges every native parity harness's frames pixel by pixel (D12, "The pixel tolerance"):
exact, except one level on a mask the harness derives from its reference (translucent or blended pixels), scatter
capped per frame, ties capped in count and level (2; 3 for the composite's edge class) and isolated or on an edge, and
flips only where a decision names them. Used by `owner_render_parity.py` (rule (a)), `devcurve_check.py` (the
`VULKAN_RULE_B` `native_stream_player.py` judges by),
`transition_route_check.py`, `mesh_buffer_check.py` and `scene_target_check.py`; each states its `Tolerance` beside its
measured worst. Tests: `tests/test_pixel_tolerance.py` (the audits' probes fail every harness's tolerance; each
harness's predicate on its own saved frame format).

### Generic mode content (N2.9)

```powershell
# The harness-only mode Probe Rings (native/core/python/probe_rings: a Python simulation, two passes, a spec; never
# registered; its passes in the product 2D shaders' shape), an OpenGL child then a Vulkan child: blocks (GPU-free: each
# pass's one block from the core's conventions, the settings and the record against an independent packer at the
# reflected offsets; every refusal: unknown, unfilled, two owners, L7's range rule, the runtime schema's, a sampler, a
# block at binding 17, two blocks; the product's Oscilloscope and Spline Curve packs admitted, Bubble refused for its
# samplers and admitted without them), reader (the core's reader admits the mode's slots by the schema handed over;
# controls: no schema, a broken range rule), draw (rings at the record's radii at dpr 1 and 1.5, the glow pass by v_uv,
# a card change, nothing at rest, a refused NaN frame keeping the card and a run of them counted past the route's bound,
# a shader, spec, shader+spec and simulation change shown with no module rebuild, refusals on the live item, an unbind
# keeping the frame and a new stream clearing it, the fade out and back in through intermediate frames, the content
# latch and its re-arm, the surface's clear of a target never written, a program whose build fails keeping the frame
# with the status' failure edge moved, no reader state JSON per frame on the render thread, the surface's GPU time for
# 2 and 3 passes; Vulkan against native OpenGL within 1 level), framebuffer (a 2560x1440 host at 150 %: the window's
# framebuffer from Qt's own target, nothing before the item's own sync, stale after a resize until its next), uv (N29
# round 2 M6: the core's v_uv through an asymmetric probe at an odd card origin, dpr 1.5, four rotations, against the
# card's own item_from_window rows), attached (the Visualizer item with its native route attached and prepared, no
# activation: zero syncs, draws, records and surface GPU samples over steady frames; controls: an update is seen, a
# drawn surface is timed); Vulkan validated
python native/core/python/generic_mode_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds blocks reader draw framebuffer uv attached] [--label n29_generic_mode]
```

Tests: `tests/test_native_mode_content.py` (no build: the runtime schema's row shape and fingerprint, appended mode
codes, the two schema registries with a control, the registered entries, the core's conventions table against the face's
and against what the Python 2D renderers take from the card, the product 2D shaders' shape, Probe Rings never registered
and filling each member from one source, its shaders and the refusal shaders baked, the harness's own measures with
controls) and `tests/test_native_core_mode.py` (the built module: packing by name from the three sources, the refusals,
the product packs' admission, M3, the program-block edges of audit 14 Nov L2).

### The fullscreen pass and image sampling (N4.a)

```powershell
# The product's fullscreen fragments on N2.9's generic pass (never registered), between two real photos (PERSONALSET)
# the item holds as its textures, an OpenGL child then a Vulkan child: shape (GPU-free: the seven fullscreen
# transitions admitted with uOldTex and uNewTex bound and refused unbound; Bubble's pack admitted bound; an unknown,
# doubly bound, binding-17 or block-binding sampler refused; the harness's settings, record and core members fill every
# block member once and agree with FullscreenPassRenderer.block_values), draw (Crossfade and Burn, defaults and every
# option on, at nine progress values at dpr 1 and 1.5: OpenGL equal to the production GL host's frame, rule (a), with
# its control; the same frame hash-identical; a value and a shader change with no rebuild, rule (g); no upload per frame),
# textures (once per image, nothing at rest, same-size replace in place, another size with mips, a mip sampler over no
# mips refused, a removed texture released and waited for, a rebuilt node's textures lost and re-sent, nothing left
# after destroy with uploaded or pending images), timing (the pass's GPU time at 2560x1440, nothing at rest); Vulkan
# against native OpenGL within 1 level, rule (b); Vulkan validated
python native/core/python/fullscreen_pass_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds shape draw textures timing] [--photos A.png B.png] [--label n4a_fullscreen_pass]
```

Tests: `tests/test_native_fullscreen_pass.py` (no build: the seven transitions' shape and no core-member clash, the
core's uv names against the Python quads' vertex sources, the harness's split of the renderer's own values, its record
never registered, the face's sampler declaration, the harness's measures with controls, every harness shader baked) and
`tests/test_native_core_mode.py` (the built module: the transitions' and Bubble's packs bound and unbound, the sampler
refusals). Since N3.8 its `Scene.settle()` waits for a texture's upload jobs (a harness's wait) before the frame it
reads.

```powershell
# N3.8, D9's job service: real 3840x2160 photos (PERSONALSET) swapped into a Crossfade item while it draws in a hidden
# host, an OpenGL child (in-frame only) then a Vulkan child (the job route, and the in_frame control): swap (each photo
# drawn exactly; job frames equal in-frame frames; the hand-over keeps the previous photo while frames go on; the render
# thread's record time per image change both ways; a superseded image cancelled; nothing at rest; the lost edge; the job
# thread's probe and its QRhi on the device's job queue; job latencies), lifetime (host closed with upload jobs in
# flight: nothing left), one_queue (by name; Vulkan: the card shown as one with a single graphics queue: its pipelines
# compile on another family's queues, its uploads stay in the frame); Vulkan validated
python native/core/python/job_service_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds swap lifetime | one_queue] [--photos A.jpg B.jpg ...] [--label n38_job_service]
# ABI 92, what the core gives of its pipelines (Design/Shader_Preparation.md), each new to the driver by the salt: a mesh
# pass's pipeline made ahead of the frame and told under its label (ahead), the salted picture and keys (salt), a list on
# a running window's compile threads (list), the same in a process with nothing but a device, and on a card with one
# graphics queue, looked for by a program started after it (prepare: one that runs already never sees what another process
# stored), a card without mesh shaders (absent), the shipped shaders' capabilities (capabilities). The lists hold the mesh
# pass as it comes and with its depth drawn alone first (ABI 95);
# Vulkan validated. Needs shaderc (tools/mesh_shader_bake.py)
python native/core/python/pipeline_door_check.py --module-dir release/native_module --require-validation
    --layer-path <layer dir> [--rounds ahead salt list prepare absent capabilities] [--label pipeline_door]
# N3.6, the device-loss rebuild: the hidden host's harness-only forced loss (HiddenHost.force_device_loss, no env flag)
# on the Crossfade item at progress 0.5, twice in a row: rebuild (nothing published, the textures' lost edge sent again
# by the owner, the frame after equal to the one before; Vulkan: a new device given from sceneGraphInvalidated on the
# render thread, Qt's new QRhi on it, the lost device destroyed after its QRhi, one device and one job service live, the
# resend through the new device's jobs), control (Vulkan, swap_device=False: Qt's new QRhi re-adopts the old device),
# release (the release-timing box: a detach released inside the next frame waits for nothing, the timer's raw pool to the
# device's deferred queue, destroyed at a later edge or at the close's idle; QRhi::finish() where no frame follows);
# Vulkan validated. Tests: tests/test_native_core_device_loss.py, tests/test_native_core_release_timing.py (no build)
python native/core/python/device_loss_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds rebuild control release] [--photos A.png B.png] [--label n36_device_loss]
# Focused Vulkan replacement/retry gate: --apis vulkan --rounds lost retry window_lost window_retry.
# Hidden fixtures complete explicitly reported bounded pipeline warming before judging the drawn baseline/recovery;
# no extra input is published. Both frames must be nonblack and exactly equal; warm observations remain in facts.
# N5.7a (D7 point 1): the display's background layer on the native core, through the product's route
# (rendering/quick/render/native_background.py), hidden hosts only: draw (PERSONALSET photos processed by the worker's
# own FILL/FIT at dpr 1 and 1.5 under the overscan placement; OpenGL native equal to the Python presenter's frames, rule
# (a); Vulkan within 1 level of OpenGL native, rule (b); the route via BackgroundRenderItem on Vulkan), change (4K
# photos through the job service: the hand-over keeps the previous photo and records no pass, the commit draws the new
# one), rest (nothing at rest; the replaced output released with the retire list's own frame requests, audit N38 M2),
# edges (audit M1), cost (QRhi frame GPU time at rest against the Python presenter's protected path), lifetime (the
# lost edge, teardown in flight); Vulkan validated
python native/core/python/background_layer_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds draw change rest edges cost lifetime] [--label n57a_background_layer]
# N5.7b (D7 points 2 to 6): the card-material backdrop pyramid on the native core, hidden hosts only: levels (every
# level read back against the Python pyramid's on OpenGL, rule (a) within 1 level; Vulkan against OpenGL native, rule
# (b); a dark and a bright PERSONALSET photo at dpr 1 and 1.5 under the overscan placement and the product's R-63
# placement; a dimmed case as a fact), cards (each material's MaterialSurface.qml card over both photos: today's Python
# pyramid, the native one on OpenGL and on Vulkan; sheets for the look review), cost (the build's GPU time, timer kind 4,
# at 2560x1440 and 3840x2160 against 0.3 / 0.6 ms), rest (nothing at rest; one build per photo commit and per dimming
# change; Normal before the first photo; parked: no QRhi object, no build), route (SurfaceBackdropOwner: native on
# Vulkan, Python on OpenGL), lifetime (destroy, host closed with a pyramid alive); Vulkan validated
python native/core/python/backdrop_pyramid_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds levels cards cost rest route lifetime] [--label n57b_backdrop_pyramid]
# N5.2a: the seven fullscreen transitions on the background layer (NativeBackgroundLayer.transition), hidden hosts only:
# every variant of fullscreen_pass_check.VARIANTS from a dark to a bright PERSONALSET photo at nine progress values, dpr
# 1 and 1.5, under the overscan placement; rule (a) OpenGL native equal to the Python renderer (recorded references from the proof cache; the Python host is deleted);
# rule (b) Vulkan within 1 level; each run's end draws the destination with no upload and nothing at rest; the route
# through BackgroundRenderItem.set_transition_run on Vulkan; Vulkan validated. N5.2b widened it to the five item-quad
# programs (N52B_VARIANTS: Chromatic Shear, Liquid Lens, Melt Drip, Surface Tension, VHS; --topic n5_2b), the reference
# drawing the product's frame at the run's dpr (product_capture), the route on the first of ROUTE_VARIANTS drawn
python native/core/python/transition_route_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--variants burn burn_options ...] [--topic n5_2a] [--label n52a_transition_route]
# N3.1 (D14): the scene targets on the harness scene native/core/python/scene_targets (a still item: a surface-sized
# RGBA16F colour + emission + D32F depth target with a capture split, an explicit-size RGBA8 + RGBA16F target, a
# surface pass sampling both), hidden hosts only: parity (every readable texture read back; analytic depth, the depth
# loaded across the capture, the HDR colour, masked attachments, the light's clear; rule (a) against SceneTarget and the
# ambient owner's states driving the same fragments, rule (b) Vulkan against OpenGL), msaa (2x/4x/8x, the count created,
# resolves equal to single-sampled without partial coverage, D14 point 10's nearest resolve against the analytic depth
# with gl_SampleMask bands, means (a) and (b), its sample-0 negative control, the clamp's control), rest, resize
# (800 -> 1000 -> 800 px in 1px steps against D14's rule), retire (partial allocation between steps and actual
# render-thread scene-graph invalidation, resources measured before host close; skipped edges rejected), cost
# (2560x1440 and 4K, 1x and 4x, timed until 30 GPU times
# arrive; the light attachment's clear; on Vulkan the gate's synchronisation proof, failed without the layer); parity
# also holds audit 2's previous_frame control (M4) and a bucket-aligned scene beside the unaligned DPR cases;
# Vulkan validated. Alone: --rounds placement_control --apis opengl (content at the image top, rejected by independent
# Python-oracle edge reads); --rounds resize_control (actual native 1px buckets, including 2px shrink hysteresis);
# --rounds prime_control (--apis vulkan; rule
# C for depth's negative control, 1x and 4x, and the resolves' prime's over 40 consecutive 4x records, audit 2 H1),
# cost_parts (where the 4K four-sample time goes), python_cost (the Python SceneTarget's 4x minus 1x on the same load)
# Alone: scissor and scissor_control (natural/enlarged/restored viewport, actual 1x/4x, colour/depth slack and
# exact restoration; missing UsesScissor rejected); readback_metadata (176 mip/attachment entries, subsequent
# bounded readback and normalized level-relative odd-extent content metadata).
# --rounds partial_retire_control / --rounds invalidation_control (separate runs: skip each real edge and require
# the normal zero-resource predicate to fail on actual held resources, before cleanup).
python native/core/python/scene_target_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds parity msaa rest resize retire cost] [--label n31_scene_targets]
# N5.4 (ABI 33, Waveform's five C++ boxes) on native/core/python/waveform_primitives, the same harness, evidence under
# native_core/n5_4/: wave_floor (an exact, mipped, drawable reflection at odd sizes, its chain the core's box kernel
# shaders/mip_box.comp = rendering/gl_programs/mip_chain.py on both sides, the light shaders as their one-output variant
# and their two-output file refused, target reads oriented by the conventions block, the exact pre-pass, an RGBA16F item
# texture's GPU levels, the floor's anisotropic taps from rendering/gl_programs/anisotropic.py; rule (a) per texture
# against the Python reference child, the filtered reads in 8-bit levels, every reflection level against the box chain
# with Python's shipping driver chain reported apart, the controls 1x read / bucketed reflection / RGBA8 slope leaving
# the bound, wave_sheet_<api>.png),
# wave_limits (Waveform's 28 passes, 9 storage images, 4 targets admitted, one past each refused), wave_filter (the
# linear_filter_formats facts, the faked device without linear 32-bit float filtering refusing an RGBA32F read).
# ABI 35: wave_chain (the item textures' box chains, RGBA8 and RGBA16F at 313 x 187, every level probed: rule (a)
# against the Python renderer's box chain, rule (b) Vulkan against native OpenGL, the job route equal to the in-frame
# one, one chain per upload and none at rest; control: Python's former glGenerateTextureMipmap chain leaves rule (a)).
python native/core/python/scene_target_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    --rounds wave_floor wave_limits wave_filter wave_chain [--apis opengl vulkan]
# N3.2 (D15): meshes and buffers on the harness scenes native/core/python/mesh_buffers (passes with their own vertex
# stage into a surface-sized RGBA8 scene target), hidden hosts only: parity (box over storage records with depth and the
# per-record front face, static instance stream, sprites as instanced quads, a strip with blend MAX, 900 streaks over
# the built-in quad, dpr 1 and 1.5; rule (a) against the Python owners' GL calls and rule (b), both within the tie
# budget; sprites against gl_PointSize; cull, wrong front face, y-up sprite and out-of-step stream controls), forms (the
# batched draw's multi-draw and per-batch forms, one direct draw and sixteen passes equal; the first-offset control;
# drawIndirect against direct; firstInstance 3's control; the device facts; the draw-parameter bake facts), rest,
# steady (a minute of records: nothing created, counts flat, private memory sampled; the remade-streams control),
# retire (replace, remove, a program without geometry, destroy, destroyed before a first draw; the skipped-release
# control), cost (each scene at 2560x1440 and 4K, timed until 30 GPU times arrive); Vulkan validated.
# retarget (audit 4 L2; mesh_retarget_check.py is its non-CLI round): one mesh buffer per same-layout replacement,
# fresh geometry and retained storage tails, static-instance/layout/removal/re-add and actual scene-graph/device
# reconstruction controls; cached compute SRBs retarget, refuse lost/nonstorage meshes and recover, and update a
# simultaneous 2x2-to-4x4 sampled-texture object edge. The existing child owns packs, validation and retirement.
# uniform_vectors (optional, not a default round): all uvec2/3/4 components from full-range u32 records,
# exact R32F low/high16-bit readback, last-component mutations and restoration, refusal/retirement guards.
# Run it explicitly with --rounds uniform_vectors; uniform_vector_check.py defines no separate CLI/owner.
# stream_ring (D15 point 7): payloads of 4 KiB to 288 KiB as instance and storage streams against the pair's floor (CPU: the
# native record plus one memory copy; GPU: the same pass over a resident mesh stream), bracketing each route with
# resident floors. Raw ms, ratios and floor-median drift sensitivity retain the 0.05 ms median admission signal;
# p10/p90 tails remain descriptive/watchlisted. Floor drift crossing the median margin or invalid
# measurements fail the proof and require a repeat (D15 point 7). No wall-time substitute for native counters.
# Run under stated GPU conditions (nvidia-smi is recorded before and after); no automatic native-pair admission.
python native/core/python/mesh_buffer_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
# N6.2 retained scene proof. This isolated round bakes only its own shaders. Add --require-validation when
# the Vulkan validation layer is installed. Inspect native_core/n3_2/<run>/summary.json and static_scene_*.png.
python native/core/python/mesh_buffer_check.py --module-dir release/native_module --apis opengl vulkan --rounds static_scene --label n62_corner
    [--apis opengl vulkan] [--rounds parity forms used retarget rest steady retire cost stream_ring] [--label n32_mesh_buffers]
# N3.3 (D16): compute passes on the harness scenes native/core/python/compute_passes (field: Waveform's body field, the
# knots as a storage stream into a 2D RGBA32F image a pass samples; chain: the floor give field, store then an imageLoad
# blur; volume: the fog, 3D RGBA16F and R16F images integrated along z and sampled through sampler3D; state: the drift's
# shape, a read-write state buffer under a record trigger, two entries writing halves of one output, resized by a
# setting with its prefix kept; population/population_direct: the product's count, scan and scatter ending in a
# compute-written indirect command, and the direct draw; war: read X write Y, then write X; refusal: access and format
# refusals), every input dyadic so both rules are exact, hidden hosts only, results read back in the harness only: facts (qsb's
# readonly/writeonly reflection, the device's compute facts, every admission refusal), parity (rule (a) against the
# Python seam's GL compute through PyOpenGL and rule (b) between the backends, exact on every resource, 3D read back per
# slice), trigger (frame and field triggers; a fade, settings or card re-record dispatches nothing; fresh after a
# content made again; the trigger_every_record control), war, copy (the clear and prefix-copy kernels at a resize), rest,
# steady, retire (destroyed, a program without storage, destroyed mid-resize; the skip_storage_release control and its
# release after), barriers (consecutive records with no readback between them under synchronisation validation with the
# layer's shader-access checks on, vulkan_instance(shader_accesses=True); the write_as_read control must report
# READ-AFTER-WRITE and single_pass WRITE-AFTER-READ), cost (each scene's whole record at 2560x1440 and 4K against the
# reference; record nvidia-smi and the display state)
python native/core/python/compute_pass_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds facts parity trigger war copy rest steady retire barriers cost] [--label n33_compute]
# N5.6: Extruded Bubble's core proofs. The compute_bindings round admits the real drift packs together, checks program
# storage declarations and per-entry bindings independently, and checks clear/copy counts and quiescence on resize.
# geometry_projection uses the drift projector and authored geometry bytes with the existing D3 arena fixture to
# check initial residency, repeats, capacity growth, rebase and activation replacement on the native reader.
# persistent (ABI 60, 8.W): a persistent target's run kept whole at one key (its pixels over records and across a
# settings change), redrawn whole at a new key and at a resize; control: undeclared, its run clears it.
python native/core/python/eb_core_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds limits skip readback geometry probe compute_bindings geometry_projection persistent] [--label n56_core]
# N3.9: a display move's GPU-held history (a mode's storage buffers, Extruded Bubble's drift) carried inside the core.
# A recorded delivery stream (native_record_identity.py --deliveries) played with native_stream_player's pieces on two
# hidden hosts of one size: reference (one host throughout), carry (capture asked at --capture, the move at --hop, the
# target given the source's capture after its program and bind, as the route does), and the control without the carry
# run before and after it. Judged: every storage buffer at the end byte-equal to the reference's, the frames from the hop
# equal (OpenGL multisampled: within a second reference's floor or one level), the control's drift and frames differ;
# the capture's wait and source frame, the target's first frames with and without the seed.
python native/core/python/storage_carry_check.py --deliveries <delivery folder> [--capture 200 --hop 220]
    --require-validation --layer-path <layer dir> [--apis opengl vulkan] [--label n39_carry]
# N3.4 (D17): the shared stages on the harness scenes native/core/python/post_stages/ (eb: Extruded Bubble's shape with
# transparency, defocus, bloom and the HDR composite; osc: the Oscilloscope's MAX blends and glow; tiles: an opaque scene
# with glow; solo: a one-attachment owner for the sorted fallback), hidden hosts only: parity (rule (a) against the Python
# stages under tools/pixel_tolerance.py, the bloom source sampled LINEAR/CLAMP as designed, Python's shipping NEAREST/
# REPEAT reported apart; rule (b) with the defocus mips at every level, levels made from odd sizes reported apart; the
# analytic checks), gate (the fallbacks by control, actual device sample clamp changing on the same item/program,
# the defocus read level's cap), accounting (27 cold/resize/rebind/partial-retirement faults, exact owned objects
# and bytes, recovery to successful allocation and zero), rest, steady (a minute of records,
# the record's render-thread time), retire, barriers (Vulkan: synchronisation validation with shader accesses; controls
# depth prime, bloom same texture, read chain and no independent blend must report their finding, the bloom prime's is
# reported only), cost (each stage at 2560x1440 and 4K, 1x and 4x). Alone: defocus_cost (the defocus step split by
# variants at 4K), defocus_draws (latched draw queries), defocus_boundaries (bracketed off/boundary/query phases with
# exact pixels and counter checks, each of the three individual boundary sites, declaration-only and tracking-disabled
# phases; tracking-disabled requires no compute anywhere in the proof program), showcase (the WebP), python_cost
# and python_defocus_cost (the reference child).
# Timing rounds normally use a quiet GPU; operator-authorised ambient diagnostics retain recorded conditions and
# compare within-run controls (nvidia-smi is recorded in the summary).
python native/core/python/post_stage_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis opengl vulkan] [--rounds parity gate accounting rest steady retire barriers cost defocus_cost defocus_draws defocus_boundaries showcase python_cost python_defocus_cost] [--label n34_post_stages]
# The waste audit (ABI 82): each thing the core no longer does against the same scene with it done, every image byte for
# byte: tiles (the near blur's gather over its lit tiles; stage_control defocus_gather_whole), clears (a target cleared as
# its pass begins against its clearing draw, whatever its first pass leaves unwritten; scene_clear_draw), rates (a pass
# shaded in blocks writes every pixel of a scene of odd size), runs (a run that draws
# nothing is not opened), capture (its depth copied only while a pass reads it), levels (a reflection cube's levels to
# the deepest read), resolves (a run resolves only what is read before the target's next run; resolve_every_run), weld (a
# mesh's shared corners once), numbers (ABI 94: a mode's numbers put straight into their places against the same numbers
# sent whole; which change builds again and which does not; a refused number leaves everything as it was). Half a
# minute, both APIs side by side.
python native/core/python/spared_work_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis vulkan opengl] [--rounds tiles clears rates runs capture levels resolves weld numbers] [--label spared_work]
# The count of a frame's work (ABI 94): known (a cube of six faces, its filtered levels and the surface: every pass, draw
# and copy is the number worked out by hand, and at rest no frame is counted), alone (one item's share alone, beside a
# heavier item, alone again: the same; one more pass is another number) and kept (a record that keeps its picture is no
# frame and in no total, alone and beside an item that draws). A few seconds, both APIs side by side.
python native/core/python/frame_work_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis vulkan opengl] [--rounds known alone kept] [--label frame_work]
# Devices made and ended while NVIDIA's NGX starts on another one (ABI 94; an RTX card, Vulkan): apart (at every point of
# NGX's starts, in processes of their own under a watchdog: one that stands still is ended and named), second (how long a
# start takes until its second window has its device: held against another module's figure by hand) and running (DLSS,
# then Native, draws on while another thread makes devices: no frame is lifted, and how long frames take beside a making,
# beside an ending and apart from both is told). Two minutes.
python native/core/python/device_start_check.py [--rounds apart second running] [--label device_start]
# The Render Methods under the validation layer (an RTX card, Vulkan): Concrete Rain's corner and Extruded Bubble's ice by the
# product's route, under Native, DLSS, DLSS with the transformer and FSR, a process each. A minute or two.
python native/core/python/upscale_layer_check.py --layer-path <layer dir> [--methods native dlss transformer fsr]
    [--module-dir release/native_module] [--label upscale_layer]
# Shadow maps (N4.h, ABI 83; Vulkan, and OpenGL's refusals): compare (the four comparisons a texel), runs (a depth-only
# target cleared a frame and kept between two runs), persistent, bias, refusals (each by its reason), solid (a depth map
# against rays cast at the same shapes: no speckle, no light at a contact, still as the bounds breathe) and through (a
# light map under see-through sheets), each map laid by the light's view (rendering/native/light_fit.py). Pictures beside
# the summary. Half a minute.
python native/core/python/shadow_map_check.py --module-dir release/native_module --require-validation --layer-path <layer dir>
    [--apis vulkan opengl] [--rounds compare runs persistent bias refusals solid through refused] [--label shadow_maps]
# All three take their run (a child an API, side by side, the verdict) from round_harness.py: a new harness of named rounds
# writes its shaders and rounds alone.
```

Tests: `tests/test_native_core_jobs.py` (the built module, GPU-free: the job service's latch, cancellation while
queued, while running and after publishing, a failed job keeping its pixels, a service failing closed, stop abandoning
and joining, no wake-up at rest; no build: the face's in_frame control and lost listener, the barrier's reading) and
`tests/test_runtime_destruction_native_work.py` (the destruction barrier waits for the core's jobs and textures).

Every window round of the three native-core harnesses starts with an environment control (an off-screen window with
Qt alone must present at least 10 frames in 1 s on that API); D3D11 and D3D12 windows present nothing while the display
is off (facts J5), and the verdict then says so first. To rerun only the window rounds on D3D once the display is on:

```powershell
python native/core/python/host_check.py --module-dir release/native_module --apis d3d11 d3d12 --rounds window lifecycle --label n22_d3d_windows
python native/core/python/composite_check.py --module-dir release/native_module --apis d3d11 d3d12 --rounds window --label n24_d3d_windows
python native/core/python/timer_check.py --module-dir release/native_module --apis d3d11 d3d12 --rounds scaling window --label n26_d3d_windows
```
(timer_check's `scaling` round only sizes the window's load from the measured per-draw cost; without it the window
round uses a fixed draw count.)

## 7. Qt Quick runtime checks

The Qt Quick presenter is accepted architecture. Use focused runtime evidence for the seam being changed rather than
rerunning old architecture-selection experiments.

Focused Quick harnesses prove as relevant:

- standalone `QQuickWindow`;
- threaded scene graph;
- current-generation state delivery;
- first intentional frame;
- immutable render-boundary state;
- Settings/recreate;
- topology/binding loss;
- resource cleanup;
- exact transition/visualizer/widget contract being changed.

## 8. Capability/runtime ownership regression routing

### 8.1 Capability/ownership foundation

Focused tests already guard:

- widget family catalog and environment gating;
- canonical activation settings/helpers;
- Visualizers capability dependency on Media while retaining special runtime ownership;
- effective transition Random pool filtering and final activation/hardware admission;
- Widgets/Transitions `SETUP`, live lazy navigation and hidden-page save safety;
- runtime widget factory creation filtered by family activation;
- physical widget assignment and strict single-owner Visualizer admission across monitor loss/return.

When touching that foundation, route through current test ownership in `Docs/TestSuite.md`; common files
include:

```text
tests/test_widget_family_catalog.py
tests/test_capability_activation.py
tests/test_transition_distribution.py
tests/test_widget_monitor_bindings.py
tests/test_qtquick_visualizer_admission.py
tests/test_visualizer_owner_retirement.py
```

This list is routing, not a frozen manifest. Resolve exact test functions and current existence from
`tests/run_chunked.py` and the source tree before running a command.

### 8.2 Shared runtime/service ownership

Permanent owner tests cover:

- family-exclusive providers/models;
- timers/polls/refresh callbacks;
- processes/workers;
- shared-service references;
- generation/model registration;
- clean deactivation retirement/reactivation;
- fresh-process deactivated import/construction dormancy.

Treat this as current capability/dormancy architecture and do not infer full provider/process dormancy from
factory-creation gating alone.

### 8.3 Settings capability UI regression

Preserve focused Settings/runtime cases for:

- Widgets/Transitions `SETUP` opening without heavy deactivated module imports;
- pills appearing/disappearing live with activation;
- selected deactivated page returning to `SETUP` immediately;
- Settings save/recreate retaining inactive detailed configuration;
- lazy hidden pages not overwriting stored values;
- transition renderer dormancy;
- Random effective-pool correctness;
- explicit zero-activated-transition state repair.

Provider/model/resource retirement assertions stay at the actual neutral owner; do not move them back into presentation
tests.

**Settings transient-window probe:**
`& ".\.venv\Scripts\python.exe" tools/settings_window_probe.py --out <report.json> --self-test [--opens N] [--tabs] [--tab KEY --open-bucket]`
opens the real `SettingsDialog` against an isolated copy of the saved profile and records every top-level window this
process creates/shows through an out-of-context WinEvent hook (catches single-frame flashes that polling misses;
`--self-test` proves detection first). `--launch [--launch-script run.py --profile-folder SRPSS_Dashboard]` hooks a real
`main.py /c` or Dashboard run-script process tree from outside, backing up and restoring the profile file; pass
`--exit-wait-s` with a self-exiting (`--exit-after`) run script so it is never force-closed mid-run. The dialog is
visible on screen. 2026-10-24 receipts: `logs/run_matrix/2026-10-24_settings_transient_windows/`.

### 8.4 Current broad routing

The related implementation/physical acceptance is closed. Use the current focused gates in this index and
`Docs/TestSuite.md`, not old command bundles.

The maintained `destination` profile is the ordinary broad architecture regression route:

```powershell
python tests/run_chunked.py --profile destination --chunks 4 --timeout-seconds 900 --log
```

Use smaller focused files/nodeids first for the slice being changed. The destination profile covers
deterministic/runtime-shaped Quick display/unit/family/CUSTOM/input/transition/visualizer ownership, including the
stronger technical-config + real retained-item visualizer boundary. It intentionally does **not** turn
operator-hardware-dependent QScreen/topology cells into an ordinary automated gate.

Real two-display identity/topology, A -> B -> A physical ingress, mixed refresh/DPR, off/wake and final installed
multi-display acceptance remain physical evidence. Run those cells separately/isolated when the claim requires the
operator's actual hardware.

### 8.5 Friend Pulse / System Stats retained-card evidence

Use the focused source/runtime/QML suites before the shared architecture gate. The smoke tool instantiates the
production Quick host/components and writes standard, busy and shared-40%-floor captures for Friend Pulse
Grid/Rows/Strict plus System Stats. It also captures the six-friend responsive three-column Grid. The harness uses inert
fixture services and never contacts Steam or starts the product sampler.

```powershell
python -m pytest tests/test_steam_friend_pulse.py tests/test_friend_pulse_runtime.py tests/test_qtquick_friend_pulse_presentation.py tests/test_friend_pulse_stack_predictor.py tests/test_system_stats_source.py tests/test_system_stats_runtime.py tests/test_qtquick_system_stats_presentation.py tests/test_system_stats_settings.py -q
python -m pytest tests/test_steam_links.py tests/test_secure_url_launcher.py tests/test_card_link_routes.py -q
python tools/qtquick_friend_system_stats_smoke.py --output-dir <capture-directory>
python tools/check_defaults_authority.py
```

The preserved bounded System Stats source admission harness remains:

```powershell
python tools/system_stats_s0_probe.py --condition cpu-ram --samples 3 --interval-seconds 10
python tools/system_stats_s0_probe.py --condition cpu-ram --samples 3 --interval-seconds 10 --contention-workers 2
```

See `Docs/Reference/System_Stats_Widget.md` for the current product contract plus the preserved CPU/RAM admission and
rejected GPU/VRAM evidence.


## 9. Physical evidence

When internal callbacks are insufficient, capture OS/display-boundary evidence and correlate it to
intentional active-motion windows.

Do not interpret startup/capture rows before intentional presentation as active-animation cadence holes.
Do not infer continuous displayed FPS from sparse/non-occupancy GDI `DisplayedTime` rows.
Use p95/p99/tails/severe gaps plus phase correlation when cadence evidence is actually needed.

Current display-topology/Visualizer admission must be assessed against its active Quick coordinator and
`Docs/Guardrails/Visualizer_Presentation.md`, not the retired pre-Quick R-26 grace implementation. If a real
off/asleep/late-return symptom recurs, collect hardware evidence instead of assuming source inspection proves physical
acceptance.

## 10. Runtime diagnostics

Use only relevant existing diagnostic flag families such as:

```text
--perf
--usage
--viz
--geo
--set
--life
--cache
--steam
--feeds
```

Keep observer overhead named. Do not invent another probe family when existing evidence can answer the
question.

Memory evidence comes from the existing `--usage` (plus `--life` for generation edges) logs:
`python tools/memory_slope_report.py <log dir> --warmup-minutes 20` reports, per process and generation, warm-plateau
slopes of private commit, USS, RSS, handles, image-cache bytes and VRAM, and each replacement's settled step. A step
that repeats on equivalent rebuilds is retention; one bounded step is first use. Growth in private commit that USS does
not share is committed memory that is no longer resident (R-97). `--handle-attribution` adds the Windows handle-type
sidecar in ordinary runs. The dedicated Diagnostic product admits the same existing helper automatically at 30-second
cadence so bounded frozen-runtime runs can resolve per-event handle growth without another long soak.

Which kind of memory grows is answered from outside the process: `python tools/win_memory_map.py capture --wait
--at 20 60 --trace 5` waits for the saver, takes a VMMap-style map at each minute mark (image, mapped, heap with
its owner heap, large heap blocks, thread stacks by start module, CPython arenas, other `VirtualAlloc`; commit and
resident per category) and prints the diff; `--trace` adds private commit and working set every N seconds to a
CSV. It only reads the target (no remote thread, no suspension), so it costs the saver nothing. `snapshot --pid`
and `diff a.json b.json` work on single maps. Compare maps at the same display count and warm-up.

Linux development only: `python tools/linux_xvfb_hotplug_churn.py --cycles N` runs the unmodified app on
Xvfb/Mesa with RandR monitors, adds and removes the second monitor, and reports each generation's reveal latency
and memory. A hang gets a `py-spy` dump. `--covered-display` keeps a display that is never exposed, which
exercises the stalled-sibling reveal on real Quick windows. It is not Windows evidence (R-96).

## 11. Lifecycle

Check as relevant:

- logical runtime stop/join;
- stale-state fencing;
- generation zero;
- Quick scene/window retirement;
- render-resource retirement;
- deactivated capability retirement at the current owning runtime;
- no retired callback publication;
- no background thread/process preventing test/product shutdown.

A pytest summary followed by a process that never exits should be diagnosed as ownership/lifecycle
failure rather than hidden by larger timeout values.

## 12. Historical / retired harnesses

Historical harnesses may describe QOpenGLWidget/QRhiWidget/GLCompositor paths. They remain evidence, not current
architecture instructions. A surviving harness that asserts a retired physical presenter is obsolete unless
`Docs/TestSuite.md` identifies a still-valid neutral behavior that must first be rehomed to the current owner.

Do not copy a historical presentation mechanism back into Qt Quick merely because its old harness is detailed.
- `tools/labs/extruded_bubble_lab.py` - Extruded Bubble composition lab: the §4A primitives composed per operator mock,
  rendered offscreen beside the mocks for side-by-side judgement (`Docs/Reference/Extruded_Bubble/Target.md`).

- `tools/eb_logical_cost_probe.py`: Extruded Bubble's logical tick CPU cost by phase (Settings read, simulation,
  collisions, free drift per family, wakes, frame validation, mailbox, Quick sync), from the production tick replayed
  over a real recording (`--clip`, `--preset N`, `--set KEY=JSON`, `--duration`). `--alloc` reports peak allocation per
  tick and `--profile N` gives a cProfile top N. One thread, no render thread, so it shows no GL cost or GIL contention.
  Record machine CPU load with the figures: they move with it.
- `tools/gpu_load_generator.py`: **lead only, rarely, after the operator's yes, at most 10 minutes: the end-of-chain
  worst-case proof, never a baseline; agents never run it.** game-like competing load in its own processes, shaped like
  the operator's reference game (Borderlands 4: GPU 60-68%, ~57% of 24 logical cores across 168 threads, 8.4 GB).
  `--profile game60` (the reference case) or `game85` (diagnosis only). Each GPU frame (`--passes` draws over two
  targets plus a 4 MB streamed upload, two frames in flight) is sized by timer query to `--gpu` percent of the frame
  period; frame-synced CPU workers (compute plus ~1 GB/s of memory streaming each) are steered to `--cpu` percent of all
  cores by their own measured CPU time. Measured alone: system CPU ~59%, GPU ~55-60%, 90 fps. `--compute-per-copy` sets
  worker memory intensity; `game60` uses 8000, calibrated so EB's single-thread tick slows exactly as under the
  operator's game at its menu (3.56 ms), and a live check then matches the game within ~2% on frame rate, publish to
  swap, render and tick (2026-10-31). Prints `ready` once calibrated; hard `--seconds` deadline; `--priority` for
  experiments. Check for stray instances before any idle measurement.
- `tools/eb_live_phases.py`: the real Dashboard saver (`-- <main_dashboard args>`) with tool-only timers on Extruded
  Bubble's render stages, state reads and logical publish; writes medians/p90/p99 per frame plus drift-solver restarts
  to `--out` at exit. Pass `--log-dir=<scratch folder>` among the main_dashboard arguments so the operator's logs stay
  untouched (a product CLI argument, never an environment variable). This is the only harness that sees Qt's scene, the
  swap chain, the real driver queue and the other displays under real load. It runs `main.py`'s startup preamble first
  (before 2026-10-31 it left PyOpenGL's per-call error checking on, inflating render timings).
- `tools/live_check_settings_session.py`
  (`visualizer_live_check.py --settings-session cycles=N,dwell=,settle=,browse=,first=,reopen=,negative=,expect=`):
  **Settings open/close cycles on the real path, nothing patched out** (the round-trip driver above replaces `exec`;
  this one does not). Invisible only: the dialog's native window gets an empty window region before its show, is never
  topmost and never takes focus; a popup is answered "dismissed" and fails the run. Per cycle it records, before the
  request, with the dialog open and after the engine is idle: every display window (object, HWND, native
  visible/enabled/topmost), unit, runtime, scene controller, `BackgroundRenderItem`, Visualizer owner/controller/worker
  link, the shared beat engine and capture owner, the engine-worker process and retirements, the SettingsManager change
  marker, engine and display-manager generations, the round-trip census (`--roundtrip-memory census`), RSS/private, the
  ThreadManager's per-generation work, the GC record (tracked/frozen, slow collections by phase, freeze/thaw/collect
  edges with "session open"), and from the frame trace the Visualizer's publish/consume/render/swap counts while open,
  the first consumed revision after each close (current or stale) and settled publish-to-swap p50/p90/p99 before the
  cycles and after them. `expect=preserved` is L1's gate (A1 and A9's no-change half); `expect=full-stop` reads the same
  record as today's destroy path and fails if the identities do NOT change (the negative control for A1 on legacy code).
  `negative=rebuild|freeze|collect|retain` injects a fake failure and the run fails if no gate catches it. Use
  `--process-samples` for the GPU-% figures and a `--seconds` that outlasts the cycles by 12 s (the pacing window).
  Evidence: `settings_session.json`, `settings_session_summary.json`. Analyzer tests:
  `tests/test_live_check_settings_session.py`. `--settings-session mix=1` selects eight fixed recipes in this driver:
  warmed no-change, look edit, Clocks capability off/on, admitted mode switch, runtime Edit canceled by Settings entry,
  unknown-key rebuild, final no-change. Each recipe keeps its existing close/identity/park gate; the run shares one
  warmed resource baseline. Missing total GPU memory and Beat/Capture instance counts are explicitly unproved; owner IDs
  do not stand in for counts. Synthetic lifecycle runs supply `visualizer_live_check.py --profile-source APPDATA_ROOT`,
  an explicit test-owned profile root. Missing input fails without falling back to the operator profile. The source root
  must contain the shared `SRPSS` directory and Dashboard settings; preparation and teardown operate on the disposable
  run copy. L1 additions: `negative=unpark` (the Visualizer park is lifted mid-session; the A1 park gate must fail); a
  harness-side store observer records the exact keys written per phase (open, session), so a plain open and close
  (`browse=0`) must write nothing and a runtime-key write fails the run; per-cycle photo-background health as the
  display windows' frameSwapped counts (open vs the same span before; recorded, not failed), the dialog z-order and
  foreground record (owner is a display window, never topmost, foreground never moves onto a display), and the close
  collection gated per close (67 ms limit; 16 ms or more is recorded as close_collection_16ms_or_more). `summary.json`
  is written next to `settings_session.json`. `--setting=timing.interval=2` makes the photo rotate during the open
  dwell; `--setting=KEY=JSON` sets synthetic sources. The Visualizer-while-open counts use the native logical draw/swap
  kinds 86/87 (84/85 carry the window cycle, not the logical revision).
- `tools/agent_handover.py`: **lead only** (workflow: `Docs/Guides/Orchestrator_Handbook.md`; also lists unmerged agent
  branches with no worktree). State of every agent worktree (branch, commits ahead of `main`, uncommitted files, the
  agent's progress journal `.artifacts/handover/JOURNAL.md`, processes still running from it) and, with `--commit`, a
  "WIP (handover)" commit of an interrupted agent's uncommitted work; prints what a successor's brief needs.
  `--retire <worktree...>` (after the merge) refuses a branch not merged into `main`, a worktree with uncommitted work
  and a worktree with a running process; otherwise it copies the worktree's whole `.artifacts/evidence` and
  `.artifacts/webp` trees into this checkout (a file that already exists here is never overwritten, a differing one is
  reported), then removes the worktree and deletes the branch (the handbook's merge steps use it instead of a bare
  `git worktree remove --force`, which loses untracked evidence). Never pushes, merges or stops anything; deletes only
  through `--retire`. Rules: `Docs/Guardrails/Agent_Worktree_Rules.md`.
- `tools/visualizer_live_check.py`: **the live-shape check for any Visualizer mode** (`--mode`, `--preset`, `--set`,
  `--seconds`, `--load none|game60`, default `none` since 12 Nov; `game60` is the lead's, no question card (operator, 12
  Dec), `--clip`). A run whose swap gaps sit on 15.6 ms ticks (about 64 a second at most, a quarter ~31 ms) lost its
  timer resolution: before 12 Dec Windows could withdraw the saver's 1 ms request partway through a hidden run (Qt
  Quick's 5 ms update timer then fires on those ticks); `main.py` now opts the process out of that throttling, so such a
  run is a regression. Runs the real Dashboard saver on the one frozen settings set, never the operator's profile
  (operator, 12 Dec: "The live checks should use frozen settings like our reactivity proofs do but just one set"): a
  copy of `tests/fixtures/saver_frozen_profile` (`SRPSS_Dashboard` + `SRPSS`: the canonical defaults frozen 12 Dec by
  `tools/freeze_saver_profile.py`, the Usu wallpaper folder the only source, no RSS, no pools; a missing folder refuses
  the run) with the mode's Visualizer from the reactivity proofs' frozen set
  (`tests/fixtures/visualizer_frozen_settings`) as its Custom snapshot and `--set` on top
  (`tests/test_saver_frozen_profile.py`). `--preset N` takes that curated preset instead (mutable: name it beside the
  figure); `--profile-source APPDATA_ROOT` runs another root, `%APPDATA%` only to reproduce the operator's own setup.
  Figures before 12 Dec followed the operator's profile (a Custom Waveform drew 70 a second where the same code on
  preset 1 drew 87), so compare like with like. The saver's display windows are given an empty window region (no pixel,
  no click, but presented as an ordinary window), never topmost (a guard kills the run if any window of the process
  could show; `--visible` opts out), plays a recorded real-music clip as the loopback, and reports the age chain
  (logical tick and its GIL share, consumed revision's age at sync, revisions waiting, publish to swap, render mode,
  pacing, first 2 s after startup, HUD age) with `FLAG` lines for known traps. Runs with `--usage`, as the operator
  always does, and reports the usage sampler's cost and tree (`usage`), steady hitches over 50 ms per minute
  (`hitches_per_min`) and a mid-run `process_tree` (name, threads, command). Writes `summary.json` to
  `.artifacts/evidence/visualizers/<mode>/live_check/<YYYYMMDD>_<label>/` (`--label`, or `--out` inside the layout). The
  saver profile copy lives only while the run needs it: at the end of every run, failures included, its settings are
  kept beside the results as `run_settings_v3.json`, `run_settings_v3.visualizer.json` and
  `run_settings_v3.terrain.json` (`SRPSS`; `run_settings_v3_dashboard...` for `SRPSS_Dashboard`) and `profile/` (Steam
  image cache, backups, encrypted credentials: 9.8 GB over 36 runs before) is deleted; the run's `logs/`, summaries and
  traces are kept (`tests/test_visualizer_live_check.py`). It refuses to start while Windows reports the displays off or
  dimmed (exit 5: the saver would park the Visualizer) and holds them on until it ends (`displays_off_reason`, which
  `tools/d1_run.py` uses too). Required before accepting a new or reworked mode
  (`Docs/Guides/Visualizer_Change_Checklist.md` 1C). `--display-off AT:FOR[,AT:FOR]` sends the console display OFF/ON
  through the saver's own `WM_POWERBROADCAST` window procedure at those seconds (panels and power settings are never
  touched) and adds `display_power`: per pair, the saver tree's CPU (% of one core) and per-process GPU engine %,
  swaps/s and publishes/s for the windows before/while/after off (3 s settle each), plus the 2 s after ON (first
  swap/publish latency, swap and publish gaps). Its steady-state figures end at the first OFF edge. On code without the
  display-power authority the edges are recorded with `listener=false`, which is the before-measurement.
  `--settings-roundtrip AT[,AT]` is legacy-route only and refuses admitted live sessions before patching/requesting
  Settings (use `--settings-session`; no automatic Diagnostic activation). It drives the engine's real legacy Settings
  path at those seconds (`tools/live_check_settings_roundtrip.py`): the stop with reason settings, the display barrier,
  the real `SettingsDialog` (its `exec` and `StyledPopup.exec` are patched in the runner so it closes after a 1.5 s
  dwell, never shown) with its own barrier, and the replacement up to its reveal. A time due before the current
  generation has revealed waits for that reveal. Per round trip it reports the stop and barrier times, generations, RSS
  and private bytes before the request and at the replacement's reveal, the thaw and re-freeze, and the `[GC_POLICY]`
  lines (`settings_roundtrip_summary.json`); a barrier timeout, a reveal without a re-freeze, an unfinished round trip,
  a shown dialog or popup, or a process exit before the `--exit-after` stop exits 3
  (`tests/test_live_check_settings_roundtrip.py`). Its steady figures cover the time before the first round trip.
  `--roundtrip-memory census[,collect][,tracemalloc][,map]` (with `--settings-roundtrip`, runner only, off by default)
  classifies what each round trip leaves behind at every reveal, before its freeze (`settings_roundtrip_memory.json`):
  the tracked Python heap by type, QObject wrappers by class and validity, native QObject trees, GL accounting,
  threads/handles/GDI/USER, and which objects of retired display and dialog generations are still alive (weakrefs and
  `destroyed` edges); `collect` adds one classified `gc.collect()` and the RSS/private it returns, `tracemalloc` the top
  allocation-site diffs (started at the runner's start; ~25 s a snapshot), `map` the native memory map by category
  (`tools/win_memory_map.py`). A run with it classifies; it does not time (R-175). A run without `--settings-roundtrip`
  is the time-only control for a round-trip slope (the invisible Waveform check grows a few MB a minute on its own).
  `--mode-switch AT[,AT]` makes the production mode-cycle gesture (`DisplayManager._cycle_quick_visualizer_mode`: the
  double-click / context-menu cycle to the next enabled mode) at those seconds, one at a time (a switch due while one is
  in flight, or before the reveal, waits for it), and records each completion where production persists it
  (`tools/live_check_mode_switch.py`; `mode_switch.json`, `mode_switch_summary.json`); a switch that never completes (20
  s) or completes on another mode exits 3. With `--mode-switch` and no round trips, `--roundtrip-memory` classifies at
  every completed switch instead (same probe and file). `--app-arg=TOKEN` adds one experiment-flag token to the saver's
  argv (only `core.diagnostics.experiment_flags` tokens; `--log-dir=` is refused). The saver's Visualizer runs on the
  engine worker by default (Windows, since 8 Nov) and
`--app-arg=--viz-in-process` is the in-process control (`engine_worker_path` reads the path as the saver resolves it);
on the worker with a clip, the engine worker plays the clip's first 20 s, looped, on its own audio clock (the link's
recorded-capture control, as its gates use it) and never opens the device. `--resource-readings` (with `--settle S`,
default 5) reads the saver's tree from this parent, never from inside the saver (`tools/live_check_resources.py`:
psutil, `ProcessHandleInformation`, `VirtualQueryEx`, `NtQueryDirectoryObject`): every second each process's handles,
threads, RSS and private bytes and the session's named `srpss_viz_` mappings (`resource_samples.jsonl`), and S seconds
after every reveal and completed mode switch the same plus each process's handles by object type and its pagefile-backed
section views, frame-mapping-sized ones counted (`resource_readings.json`). `resource_summary.json` holds the per-cycle
table (the supervisor's workers by role from its own `Started <role> worker` lines; other spawn children, such as the
FEEDS parser pool, are listed and never judged; the app's own `--usage` sample within 5 s), each metric's slope per
cycle and a growth verdict (a fitted rise beyond the metric's floor and twice the first five readings' spread, with the
later half's median above the earlier half's; process, worker, engine-worker and mapping counts must be exactly flat);
growth exits 4 (`tests/test_live_check_resources.py`). Native core P2 gate 4 is measured with them
(`Docs/Future_Work/Native_Core_P2_Engine_Design.md`, "Gate 4 record").
- `tools/visualizer_replay/live_audio.py`: `recorded_pcm` stitches a recording's native capture histories back into the
  exact PCM stream (verified: all 4,147 histories of 60 s reappear exactly, in order); `RecordedLoopback` plays it into
  the worker's capture callback in real time as identical stereo channels.
- `tools/visualizer_preset_author.py`: writes a curated Visualizer preset from Settings values alone (`--mode`,
  `--values` scenes JSON, `--scene`, `--index`, `--title`, `--description`): each value must be admitted unchanged by
  its Settings control, the payload passes the Settings save's normalisers, the view pose becomes `starting_view`, and
  the file is read back through the activation path.
- `tools/visualizer_replay/eb_chain_population_probe.py`: Extruded Bubble free-chain population per logical tick on a
  real recording (clip, preset, seconds, trace path): each chain's population opacity through the renderer's own fill
  helpers, the shortest whole fades and any chain that leaves and returns within 2 s (the 2026-10-31 blink). Offscreen,
  no GL.
- `tools/visualizer_replay/extruded_bubble_layer_speed.py`: Extruded Bubble's per-layer speed (1B.10a). `measure`: the
  stream, particle and microbubble velocities per tick over recorded songs back to back through one runtime (no reset),
  with the music's RMS and bass envelope, at the defaults and at each layer's Reactivity ends (`--configs`); quiet /
  loud ticks are the defaults' playing RMS at or under the 20th / at or over the 80th percentile; writes per-config
  CSVs, plots and `summary.json` to `--out`. `digest`: one SHA-256 over every tick's published engine output (state
  values, drift steps projected to the base field names, families, snapshot), `--root <checkout>` imports another
  checkout's product (a base for byte identity), `--set KEY=JSON` overrides a value. Recordings are read only.
- `tools/visualizer_replay/extruded_bubble_traces.py`: Extruded Bubble's reactive signals (breath, stream speed, drift,
  emission, sustain, mid pulse, population) on real recordings through the BeatEngine replay seam, as a PNG of traces
  plus the largest stream-speed step; for quick-attack/slow-decay, sustained passages and stutter checks.

## 13. Additional maintained tools (one line each)

Tools that earlier revisions left unrouted. Each is real and import-resolves; none is product code. Read the module
docstring before running one. Anything that opens a window is operator-only (probes never show visible windows).

**Build, evidence and static checks**
- `tools/build_evidence.py`: a portable operator-build evidence bundle; never invokes a compiler.
- `tools/check_qml_source_contract.py`: headless build preflight for duplicate direct QML property assignments.
- `tools/check_ui_parity.py`: static parity checks for Settings UI widgets.
- `tools/pytest_qt_noenv.py`: opt-in `QApplication` fixture (`-p tools.pytest_qt_noenv`) for focused GL tests that own
  their storage.
- `tools/freeze_visualizer_settings.py`: freezes resolved Visualizer settings as test fixtures (`[mode ...]`).
- `tools/qsg_render_timing_report.py`: summarises Qt Quick native scenegraph timing from `screensaver_qml.log`.
- `tools/vulkan_shader_readiness.py`: discovers every shader source the product renders with (shader files, module-level
  and program-class sources, and runtime compositions evaluated at their call sites with the product's own arguments),
  bakes each with `qsb` for every shipped target, and reports pass or fail, the first error, every error line and the
  causes each source holds (N1.3's census); `tests/test_vulkan_shader_readiness.py` holds the ratchet of today's
  failures in N5's order.
- `tools/conventions_identity.py`: N1.4's bit-identity proof for the conventions include.
  `record --out <evidence folder> [--part transitions|modes|all]` draws every showcase transition (plus a Motion
  Blur/Trails variant where the page has one) and every Visualizer mode through their production renderers,
  single-sampled, offscreen, and records each frame's hash and whether the conventions block's
  binding held; `compare <before> <after>` checks them; `pairs --ref <revision> --out <evidence folder>` draws each
  changed fragment source at the revision and in the working tree over the same generated inputs (multisampled ones
  included) and compares bit for bit, with the conventions flip as the sensitivity control.
- `tools/now_playing_edit_sheet.py`: the Expanded Visualizer's Now Playing in Fullscreen Edit beside the Media card's
  own Edit (plan 1C.3), off-screen in the hidden host: one sheet of the resize gestures (natural, width given/taken,
  height given/taken, corner) per owner, one of Now Playing moved to each side of the display, and `geometry.json`
  (artwork, block, text group).
  `.\.venv\Scripts\python.exe tools/now_playing_edit_sheet.py --output .artifacts/evidence/visualizers/shared/expanded_now_playing/<YYYYMMDD>_<label> --label <label>`.

**Hitch and contention attribution**
- `tools/gc_gen2_attribution_harness.py`: headless GC attribution for the P0 lead-B Gen2 hitch.
- `tools/viz_logical_gil_contention_harness.py`: headless GIL-contention attribution for the P0 Visualizer hitch.
- `tools/SRPSS_R80_ABC_Runner_GUI_v2.py`: the corrected R-80 ABC oracle runner (see Retained Visualizer causal/lifecycle
  diagnostics).

**Hardware and media-key evidence (operator-only; real windows)**
- `tools/hardware_ingress_validator.py`: hardware ingress validation for U-05 (`--dashboard-window-flags splash` passes
  the `--dashboard-window-flags=splash` CLI admission to the child).
- `tools/media_key_matrix_compare.py`: runs the media-key matrix harness across focus policies and summarises the
  results.
- `tools/gsm_tc_spotify_video_probe.py`: standalone Spotify GSMTC live-thumbnail cadence probe.
- `tools/steam_followed_g0_probe.py`: operator-initiated, read-only Steam followed-games G0 feasibility probe (never a
  live-network test).

**Retained Quick widget captures (each opens one real Quick window; operator-only)**
- `tools/qtquick_abandonment_issues_smoke.py`, `qtquick_achievement_pulse_smoke.py`, `qtquick_clock_smoke.py`,
  `qtquick_gmail_smoke.py`, `qtquick_media_smoke.py`, `qtquick_reddit_smoke.py`, `qtquick_weather_smoke.py`: render that
  widget's retained states for visual evidence.
- `tools/ordinary_widget_stack_capture.py`: real-Quick fixed-snapshot packing review; reuse the maintained resize
  harness (`Docs/Guides/Ordinary_Widget_Resize_Capture.md`).

**Foundries and generators**
- `tools/ship_theme.py`: takes a theme the Theme Studio exported into `themes/`, as one of SRPSS's own; refuses one that
  does not read or breaks a rule of the shipped pack. Guard: `tests/test_ship_theme.py`.
- `tools/defaults_foundry_core.py`: safety/transaction helpers for the Defaults Foundry.
- `tools/foundry_chrome.py`, `tools/godzip_foundry_theme.py`: shared frameless chrome / appearance picker and the
  Settings-theme bridge for the standalone Foundry tools.
- `tools/godzip_script_runner.py`: repo-local, opt-in script-run helpers for the GODZIP Foundry CMD tab.
- `tools/convert_svg_to_png.py`, `tools/convert_weather_svgs.py`, `tools/download_weather_icons.py`: SVG-to-PNG (Qt,
  transparent) conversion and the one-off weather-icon fetch/convert helpers.

**Visualizer replay (`python -m tools.visualizer_replay[.module]`, recorded music only)**
- `tools/visualizer_replay/__main__.py`: the replay entry (`--candidate NEW.json`, `--report NEW.html`); `metrics.py`
  holds its presenter-independent metric definitions.
- `mode_audit.py`: reactivity audit of the replayable modes; `cadence_parity.py`: behaviour at other logical cadences;
  `sphere_ramp.py`: Sphere reaction ramp; `pcm_reanalysis.py`: explicit hybrid replay that recomputes body-band DSP from
  recorded PCM tails.
- Bubble: `bubble_judder.py`, `bubble_parity.py` (save/compare full replay outputs), `bubble_response_comparison.py`
  (paired same-window 2D/EB custody), `bubble_breathing_continuity.py` and `bubble_breathing_overlay.py` (per-identity
  breathing from that comparison).
- Extruded Bubble: `eb_screen_stats.py` (on-screen composition by size against the lab),
  `extruded_bubble_coverage_probe.py`, `extruded_bubble_forensics.py`, `extruded_bubble_held_bands.py`,
  `extruded_bubble_log_inventory.py` (reads log ZIPs without extracting), `extruded_bubble_world_probe.py`;
  `tools/labs/extruded_bubble_references.py` resolves the current EB target paths from their sole asset registry.
- Engine worker against in process (native core P2; real owner on an unshown runtime, recorded inputs, never a window or
  a device): `owner_worker_gate.py` (logical frames, phases and fades of the production owner on both paths: `OwnerRig`,
  `identity_run`), `live_engine_gate.py` (the session itself, input- and worker-paced), and `owner_render_parity.py`
  (**drawn pixels** of both paths at settings moved off every default: each presentation mirrored into the production
  `DisplayScene.qml`, drawn by the native route into a hidden texture and compared per frame; `--sampling single` is
  exact and judged, with a same-path repeat and a nudged-settings control; `--sampling product` reports the paths beside
  the repeat because a multisampled target is not reproducible draw to draw; contact sheets and
  `owner_render_parity.json` under `--out`).
  `.\.venv\Scripts\python.exe -m tools.visualizer_replay.owner_render_parity --out .artifacts/evidence/native_core/<YYYYMMDD>_<label> [--modes ...] [--variants a b] [--sampling single product]`.
  The hidden host (`tools/expanded_visualizer_evidence.py: HiddenDisplayHost`) is the native core's kept hidden host on
  the API the process chose (`configure_quick_graphics` before the application, Vulkan by default); it starts the
  backend itself when no core is loaded.

**Native core: harnesses and helpers without a routed command above (inventory rows in [Tooling.md](Tooling.md) sections
3, 4, 5 and 8)**
- `native/core/python/bubble_check.py`: Bubble on the native core as generic mode content (N5.1): `devcurve_check.py`'s
  item round on the delivered records with Bubble's own pieces (its record and program controls are
  `native_stream_player.py --control`'s; its `_native_cost` and `STAGE_VARIANTS` are `bubble_cost_matrix.py`'s);
  `python native/core/python/bubble_check.py --module-dir release/native_module --require-validation --layer-path <layer dir> [--apis opengl vulkan] [--rounds item] [--label n51_bubble]`;
  evidence `native_core/n5_1_bubble`.
- `native/core/python/bubble_cost_matrix.py`: Bubble's GPU cost matrix (item 8b, layer C): the native surface's GPU time
  on OpenGL and Vulkan for decoration off, on and dense with glow at the canonical card, wide, tall and expanded 4K
  sizes, each ambient pass and each stage of the `bubble` pass (wake, ghost, heroes) by difference, `--candidate` edits
  timed before they land; `python native/core/python/bubble_cost_matrix.py --label <label> [--apis opengl vulkan]`;
  evidence `native_core/bubble_gpu_optimisation`.
- `tools/visualizer_replay/upscale_resize_cost.py`: every frame of a scripted drag and wheel of an upscaled scene,
  timed on the hidden Vulkan host with each Render Method in turn (and DLSS lifted, the best a resize can cost); first
  checks that each method shows a moving picture. Plan and figures: `Docs/Tasks/NativeCoreOneBuild.md`, step 0.
- `tools/visualizer_replay/reactivity_plan.py`: read-only `--mode M` inventory and coverage blockers, or explicit
  material selection with a capture/compare cost preview. No audio reads, Qt/native startup, replay or writes.
  Unknown costs remain unknown; corpus/store/runtime provenance is checked only by execution. Fast guide 18.1
  owns the scoped recipes; `tests/test_reactivity_plan.py` guards selection and the no-replay boundary.
- `tools/visualizer_replay/spectrum_filter_diagnostic.py`: one explicit verified recording prefix, two sequential
  CPU/offscreen production owners, separate target/display/native bars and rise/fall reversal metrics. No GPU/native
  module or acceptance references. Explicit `--start-input N --end-input END` warms original inputs from zero, measures
  only the selected at-most-10 s window and retains pre-hysteresis bars separately. The warm prefix is at most 60 s.
  `--settings-file FIXTURE` reapplies a frozen snapshot through canonical Custom activation; verify effective controls
  and raw targets, allowing the selector metadata to differ from the original preset activation.
  `Docs/Diagnostics/Spectrum_Filter_Reproduction.md` owns recipes, the measured viewport mismatch and limits; Spectrum's
  use of the Bubble/EB sustained passage is investigative, with no physical-latency acceptance.
- `tools/visualizer_replay/native_record_identity.py` (L, no draw; a run that packs blocks starts the Vulkan backend
  through the owner on `--module-dir` so Vulkan-only controls are drawn at their stored values, `--backend opengl` is
  the old route that draws them off; `--no-blocks`, `--delivery-only` and `--response-only` start nothing and need no
  module. Every capture records `drawn_on` (the process's API) in the store, and a compare or capture under the other
  API is refused (`BackendMismatch`); a store without the field is OpenGL-made, so the existing L stores compare only
  under `--backend opengl` until re-captured. A capture of the mode's whole material (every material key, not a count)
  under the other API replaces such a store only with `--replace-backend`: the old file is kept in `--out` as
  `*.before.json.xz` and the report and the console name `replaced_drawn_on`; without the flag it is refused, and a
  scoped capture into it always is. A standalone `native_stream_player --store capture` without `--drawn-on` warns that
  the store will read as OpenGL-made) and `native_stream_player.py` (hidden GPU P):
  `Docs/Guides/Fast_Reactivity_Baselines.md` owns the current Vulkan baseline method and implementation status;
  `Native_Parity_And_Timing_Proof.md` owns the L/P/T/C separation and explicit backend/port diagnostics. Both use
  `--out` in the evidence layout. Select one mode/material/layer; `--stored` is the explicit complete one-mode set (when
  each run happens: fast guide 1.1; re-baselining: its 9.2). The player defaults to Vulkan; OpenGL diagnostics require
  explicit selection. Expanded P uses its verified presentation descriptor with `--scale card`; `--scale 4k` alone is
  only target-allocation diagnostics. `--readback-start-input N --readback-end-input END` selects warm windows: every
  prefix frame renders, only the fixed range reads back. It rejects missing prefix/changed target identity, checks
  Vulkan capture determinism, stops at the first mismatch and saves its frame. Old `--windows` draw selection is not a
  warm acceptance window. See Tooling for arguments and the fast guide for remaining integration. L store selection uses
  manifest material (`--recording TAKE [--window NAME --role ROLE --run KEY]`, or `--stored`), verifies
  corpus/fixture/module provenance before replay and stages selected L/P captures until every run passes. P first probes
  the selected Vulkan device/driver/Qt identity with zero material frames, then requires it to match the stored
  identity. Interrupted publication or changed references refuse explicitly. The fast guide owns remaining
  adapter/resource coverage and acceptance status; direct player controls remain diagnostic evidence. Format 3's
  `native_stream_resources.py` transports actual mesh/texture/remove calls and program epochs;
  `native_stream_adapters.py` shares production program/schema mappings with the stream-cost consumer, keeping
  Spectrum's dedicated item API. See Fast guide 18.1–18.5 for scoped recipes, resource validation and unsupported-policy
  refusals.
  `native_record_identity --delivery-only --presentation expanded --display-pixels W H --dpr R --display-style STYLE` is
  a separate CPU diagnostic: one actual expanded owner from before seed/input zero, complete ordered deliveries, no L
  packing or digests. Require one real recording and a delivery folder; it does not admit acceptance P.
  `virtual_display.py` is its explicit identity/scene/host/route metrics source, independent of the operator's monitor.
  L capture also stores `response_view.py`'s whitelisted aggregate view in the same transaction. Passing compares
  collect nothing; failed L gets one scoped `--response-only` ordinary replay with no L packing/digests. Missing or
  malformed views are reported explicitly; Bubble pools active radii without coordinates and Waveform's count-only
  limitation remains visible (Fast guide 18.5).
- `native/core/python/select_msvc_toolset.py` (build.cmd's MSVC toolset choice), `vk_validation.py` (the
  validation-message rule every harness shares), `composite_analysis.py`, `probe_analysis.py`, `timer_analysis.py` (pure
  judgements their harnesses and tests import): libraries, no command.
- `tools/qt_garbage_census.py`: which Qt objects only Python's collector would end, with type, count, where each was
  made and what holds it (R-318). A pytest plugin: `-p tools.qt_garbage_census` with `--qt-garbage-out FILE.json`, on
  named test files; it slows a test two to ten times. `--qt-garbage-provoke` really collects on a worker instead. Tests
  that forbid `gc.collect()` fail under it.
- `tools/preflip_pack.py`: the pre/after-flip matrix over the invisible live check (`--list` prints rows and time,
  starts nothing; `--name`, `--rows`, `--compare BASELINE`, `--compare-only OLD NEW`); lead only; baselines in
  `tools/baselines/preflip/`.
