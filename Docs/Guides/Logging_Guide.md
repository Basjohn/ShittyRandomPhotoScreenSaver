# Logging Guide

## Purpose

Keep logs readable, attributable and cheap enough that diagnostics do not become the
workload they are measuring.

The human console may be fancy. The diagnostic record must remain boringly trustworthy.

## Main Contract

`screensaver.log` contains:

- high-level runtime narrative useful to an operator;
- every ERROR and CRITICAL from every family;
- WARNING records that represent product degradation or operator action;
- only routine INFO that genuinely belongs in the general sequence.

The main file is human-readable and may use aligned columns or framed severity cards.
That presentation layer must preserve the record's timestamp, logger, message payload,
visible tags and `key=value` content.

When a dedicated family sidecar is enabled, routine family INFO/DEBUG belongs in that
sidecar and should not duplicate into main. Expected lifecycle cancellation and other
diagnostic-only WARNING records may explicitly carry `srpss_sidecar_only=True`; those
stay in an active declared-family sidecar and are omitted from main/console/verbose. If
the matching sidecar is disabled, the central stream keeps the record so evidence is
never silently discarded. Genuine WARNING degradation is not marked sidecar-only and
therefore remains central. Sidecars retain the compact canonical machine-oriented format.

`[PERF]` threshold notices are perf-mode diagnostics, not degradation: a slow GUI callback (`[PERF][UI_CALLBACK]`, 16 ms
or more), a slow feed delivery (`[PERF][FEED_GUI_DELIVERY]`), a timer gap (`[PERF] [TIMER] Large gap`) and the GC
slow-collection summary (`[PERF][GC_POLICY]`) carry `core.logging.tags.PERF_NOTICE_EXTRA` (the perf family,
sidecar-only), so they are in `screensaver_perf.log` and not in main or on the console (operator, 7 Dec: every run's
main log was these cards while everything worked). A callback that raised stays central. Pillow's own logger (`PIL`) is
INFO even in a debug run: its per-chunk PNG messages were 1,033 of the soak's 13,859 verbose lines (13 Dec). Handled
conditions are not ERROR (soak, 13 Dec): a display window losing its screen (`[QUICK_SCREEN_BINDING_LOST]`; the
generation rebuilds) and a prefetch batch whose runtime retired before it finished (`[PREFETCH] Worker batch dropped`)
are INFO. A prefetch transport or contract failure stays ERROR (`[PREFETCH] Worker batch aborted`). Worker missed
heartbeats and thread stalls stay central: they can precede a restart or a hang.

`screensaver_verbose.log` remains the broad debug fallback, not the place agents should
read first when a dedicated sidecar exists.

## Debug Console Contract

Script/debug console output is an operator view, not an evidence authority.

Current console formatting may:

- adapt once to terminal width;
- align fixed time/level/source/message columns;
- align structured `key = value` tables;
- promote long values to full-width rows;
- use heavier WARNING/ERROR/CRITICAL cards;
- apply ANSI colour when the terminal supports it.

It may not:

- mutate the underlying `LogRecord`;
- change family routing;
- remove fields to look cleaner;
- become the only copy of a record;
- delay persistent file handling for the current dequeued record.

Raw `print()`/stdout written outside Python logging is outside this formatter contract.

## Always-On Qt / QML Diagnostic Plane

Qt/QML messages do **not** originate in the ordinary Python logging pipeline. A clean `screensaver.log` is therefore not
sufficient Quick-runtime evidence.

`core/logging/qt_message_capture.py` installs one process-scoped Qt message handler before `QApplication` / `QQmlEngine`
creation and writes a direct, bounded `screensaver_qml.log`. The capture remains alive through final Qt teardown.

The sidecar is always on, even when no optional logging flags are enabled. A successful install eagerly creates the file
and writes `session_start`; final atexit writes `session_end` plus severity/category counts. This deliberately
distinguishes a clean Qt/QML run from a failed/missing capture.

The Qt/QML sidecar records milliseconds, severity, PID, thread, sequence, category, source file/line/function when
available, and message. It is synchronous/direct rather than routed through `SRPSSLogWriter`, because the channel exists
specifically to retain Qt/QML diagnostics that may occur during queue saturation/closing/native failure.

For source-mode/installed Quick acceptance, inspect `screensaver.log` and `screensaver_qml.log` together. Unexpected QML
binding/component/provider/signal/slot/scene warnings are first-class evidence.

Permanent capture tests: `tests/test_qt_message_capture_contract.py` (fake-handler contract) and
`tests/test_qt_message_capture_qml_runtime.py` (real QQmlEngine warning path; requires PySide runtime).

The capture is **not** a process-level stderr redirect. Raw non-Qt native fd-2 writes remain outside ordinary
release-file capture; Diagnostic `faulthandler` is a separate direct fatal plane. See
`Docs/Guides/Qt_QML_Observability.md` before adding an OS-level stderr tee.

## Dedicated Families

Existing sidecars remain the first destinations for their domains:

- `--perf` → `screensaver_perf.log`, `perf_widgets.log`
- `--usage` → `screensaver_usage.log`. Each 15 s `[USAGE] sample` line's GPU fields: `gpu_busy_pct` (the saver tree's
  busiest engine, process-scoped PDH `GPU Engine` counters, for the window), `gpu_engine_sum_pct`, `gpu_clock_mhz` (the
  NVIDIA graphics clock at the sample's time stamp, read in process through NVML), and `gpu_pdh_3d_system_pct` (the PDH
  3D share: the busiest 3D engine summed over every process for the window, one wildcard PDH counter in the same query,
  what Task Manager's 3D graph shows), `gpu_nvidia_pct` and `gpu_power_w` (the NVIDIA driver's own load and power for
  the whole GPU, NVML: the load to judge by, since both PDH figures read about double for a display-wide window on a
  display). Each is `na` without NVML or PDH respectively; the 3D share is also `na` on a query's warming sample (once
  per 300 s rebuild). The clock is the field to trust: read a % at its clock, since a low clock inflates it. Both PDH
  figures, the saver's and the system's, under-read OpenGL work by about half against `nvidia-smi` on the RTX 4090
  machine (30 Nov), so compare them only within one API; a `gpu_busy_pct` far under the PDH 3D share means another
  process shares the GPU (`Docs/Historical_Work/Native_Core_Vulkan_Audit.md`, G2). With the performance text on
  (`--perf` beside `--usage`), the means of what it showed since the last line follow after the VRAM: `gpu_mode_ms` (the
  shown mode's own GPU ms a frame, from the core's timer) and, for the whole card with other programs included,
  `gpu_load_pct` (the share of what the card can do, as on the System Stats card: it reads the same at every clock, so
  judge by it), `gpu_load_clock_mhz` and `gpu_load_power_w`. All `na` with the text off, when nothing of it is read or
  timed. Each `[PERF] [PERF_HUD]` row of the perf log ends with the same four.
- The main log's `[UPSCALER]` lines (always on): an upscaler's start once it settles (ready, or a WARNING with the
  reason, after which its modes draw Native), a card size it refused (a WARNING, once a size; other sizes keep it),
  and at the displays' end how many frames it drew and how many were enlarged plainly while it started or a card's size
  changed.
- `--handle-attribution` → `screensaver_usage.log` + `screensaver_handles.log` (Windows helper process; implies
  `--usage`)
- `--viz` → `screensaver_spotify_vis.log`, `screensaver_spotify_vol.log`
- `--geo` → `screensaver_geometry.log`
- `--set` → `screensaver_settings.log`
- `--life` → `screensaver_lifecycle.log` (engine/worker retirement plus Quick surface and bounded Media-native lifecycle
  breadcrumbs)
- `--cache` → `screensaver_cache.log`
- `--steam` → `screensaver_steam.log`
- `--feeds` → `screensaver_feeds.log`
- `--studio` → `screensaver_studio.log` (Visualizer Studio lifecycle: open, present, commits, close request and
  its path, retirement steps, Settings conceal/reveal; the INFO `[STUDIO]` lines stay in the main log too)

Do not create a new sidecar merely because one logger is noisy. Add a family only when a
distinct high-volume domain has a coherent correlation workflow.

### Bounded Dashboard source capture

For an ordinary Dashboard reproduction with normal provider updates, use the existing source
entry point and explicit CLI admissions:

```powershell
& '.\.venv\Scripts\python.exe' main_dashboard.py /s --debug --verbose --perf --usage --handle-attribution --viz --geo --set --life --cache --steam --feeds --frame-trace --gui-stall-stacks --viz-switch-telemetry --exit-after 40
```

`--no-overscan` (RUN only, also on the Foundry's RUN page) gives the display windows their monitor's exact rectangle,
without R-63's one-edge overscan, for that run only.

`--only-display <index>` (RUN only) puts the saver's windows on that one screen, numbered as the logs number them
(`screen 0`, `screen 1`); an index no screen has refuses RUN startup with exit code 2 (`Docs/Reference/Harness_Index.md`
→ Bounded self-terminating RUN sessions).

`--exit-after` arms normal terminal shutdown after RUN startup, including closure of an
active Settings dialog. It does not request Settings or drive an interaction sequence;
record any separate manual or disposable-driver stimulus with the capture. The source
Dashboard entry point enables interaction mode; it is not proof of the installed Dashboard binary.

For Dashboard visual/input reproduction, preserve the saved Display, Media and Visualizer routes. Do not force them
to `ALL`: that changes window count, retained overlap, focus and capture ownership. A disposable profile may
isolate explicit test settings while preserving those routes. Record actual Dashboard/profile identity, selected
physical display, effective test controls and synthetic stimuli separately. A synthetic Qt mouse sequence
that cancels native capture is not evidence that physical orbit works or fails. Use the real Dashboard entry point
and the existing diagnostic capture path for visual acceptance; an isolated render host is scoped shader proof.

Keep automatic updates enabled for ordinary reproductions: `--noupdates` suppresses
automatic Gmail/Reddit/Weather retrievals and changes the workload. Omit `--fresh` when
preserving prior evidence. `--abc-drive` alters the UI/workload and belongs
only in captures specifically testing that path. `--viz-switch-telemetry` admits
boundary telemetry without activating the A/B/C driver. `--gui-stall-stacks` requires
`--frame-trace`. Full diagnostic logging is evidence collection, not a performance baseline.

Three more opt-in admissions are parsed once at startup by `core/diagnostics/experiment_flags.py`, as `=` tokens that
never reach RUN/CONFIG mode detection: `--log-dir=<path>` redirects the log root (a harness scratch folder; it is bound
before `--fresh`, so a harness can never clear the operator's own logs), `--profile-cpu` wraps the CONFIG or RUN session
in `cProfile` and writes `screensaver_config.pstats` / `screensaver_run.pstats` beside the logs, and
`--dashboard-window-flags=splash` (hardware-ingress harnesses) gives the Dashboard window the splash role. None of the
retired `SRPSS_*` environment variables is read; frozen builds enable or relocate logging with the `<exe>.logging.cfg` /
`<exe>.logdir.cfg` sidecar files.

`--handle-attribution` implies `--usage` and captures Windows handle types, with an initial
sample followed by a 60-second cadence outside Diagnostic. It does **not** capture Python
strong reference edges. Failure-only `[LIFECYCLE_BARRIER][PYTHON_OWNER_REFS*]` capture is
gated by `is_diagnostic_build()` in `engine/runtime_destruction.py`; no existing Dashboard CLI
flag enables it. Preserve the requested entry point rather than silently changing flavour.

Archive main, Qt/QML, enabled family logs, binary trace and overlapping rotations after
normal exit. Without `--fresh`, scope findings to the current session/PID/time boundaries;
old failures retained in a rotation are not new failures.

`[VIS_ROUTING]` is a bounded main-sequence INFO record emitted once when a `DisplayManager`
generation attempts to admit the single Visualizer. It records the persisted Visualizer/Media route,
CUSTOM decision, canonical effective monitor, requested screen, participant/binding-loss
set, chosen unit and construction result/reject reason. It is not a per-frame stream. An absent
assigned display is rejected until return; no delayed failover runs. `[MONITOR_ROUTES]` records
initial physical binding migration. Topology reconciliation includes `binding_loss_screens`:
lost QScreen ownership requires replacement even if the replacement screen reports identical facts.

## Rotation and Retention

Rotating runtime logs use **2 MiB chunks**.

Current intended retention profile:

| Log family | Ordinary retention | Diagnostic retention |
|---|---:|---:|
| `screensaver.log` | active + 7 backups ≈ 16 MiB | active + 11 backups ≈ 24 MiB |
| `screensaver_qml.log` | active + 3 backups ≈ 8 MiB | same; always-on direct Qt/QML plane |
| most enabled sidecars | active + 5 backups ≈ 12 MiB | normally the same unless listed below |
| `screensaver_usage.log` | active + 5 backups + the run's first file ≈ 14 MiB | active + 11 backups + the run's first file ≈ 26 MiB |
| `screensaver_lifecycle.log` | active + 5 backups ≈ 12 MiB | active + 11 backups ≈ 24 MiB |
| `screensaver_verbose.log` | active + 3 backups ≈ 8 MiB | same chunk/backup shape |

The purpose of extra Diagnostic retention is long soak/frozen-runtime reconstruction,
not performance comparison.

A long run's start survives rotation in two places (soak, 13 Dec: a long run kept only its last 5.6 h of each). The
usage log starts each run in a fresh file (a previous run's lines roll into the backups as before), and the run's first
rotation moves that file to `screensaver_usage.first.log` instead of into the chain, so it holds the run's first 2 MiB;
a later run's first rotation replaces it. The `--frame-trace` binary keeps its first segment as
`screensaver_frame_trace.first.bin` (a hard link, so nothing is copied; a copy only where the file system refuses links,
and a failure costs only that file, never the chain). A traced run's start clears it with the numbered segments; the
clean-close receipt names it as `first_segment`, and `tools/frame_trace_report.py` validates that file against it.

If a future capture loses useful history, prefer increasing the affected family's backup
count over making every individual rotation huge.

`diagnostic_crash.log` is a separate bounded direct crash channel and is not part of the
ordinary queued retention table.

## Cache Routing

The GL program-cache producer declares structured `cache` ownership. Its visible
`[GL CACHE]` text remains for people and parsers, but no longer controls routing.

Routine `[GL CACHE]` INFO belongs in `screensaver_cache.log` and is absent from main when
that sidecar is active. Genuine `[GL CACHE]` WARNING+ remains visible in both unless a
producer deliberately classifies a warning as diagnostic-only with the sidecar-only marker.

Unmigrated cache producers retain compatible token/name fallback. Do not regress them by
lowering useful records to DEBUG or deleting evidence.

## Execution Architecture

Normal logging uses one bounded process-owned queue/writer:

```text
caller thread
   -> cheap detached LogRecord enqueue
   -> SRPSSLogWriter
      -> family routing
      -> persistent main/sidecar formatting + dedup + rotation/write
      -> optional human console formatting/output
```

Persistent file handlers are serviced **before** the console handler for each dequeued
record. A slow terminal therefore cannot postpone the main/sidecar write for that record.

Requirements:

- caller path is small and normally non-blocking;
- producer enqueue is a leaf operation: recursive logging from GC/finalizer/allocation callbacks is rejected before any
  queue/controller lock is touched;
- bounded queue with high-water/drop telemetry and explicit overload policy;
- original timestamp plus monotonic/correlation ordering metadata survives;
- one writer owns normal file rotation/writes;
- shutdown exposes a bounded flush/close contract;
- fatal/native crash breadcrumbs and faulthandler output remain direct and independent of the queue.

Current implementation details:

- the root logger exposes one producer-facing ingress; real handlers and filters are writer-owned;
- `SRPSSLogWriter` survives Settings/Edit runtime-generation retirement and is not a `ThreadManager` task;
- queue capacity is 4096 records;
- DEBUG/INFO may drop only on saturation/closing and are counted by level;
- WARNING+ saturation uses the serialized direct-main emergency path and is never silently dropped;
- producer-side recursive DEBUG/INFO is dropped; recursive WARNING+ gets only a fixed raw-stderr breadcrumb, with no
  message formatting, handler call, queue mutation or controller lock;
- GC callbacks collect in-memory counters only: no logging, I/O, Qt work, scheduling or locks. Slow-GC telemetry is
  reported after the callback is removed at RUN shutdown;
- shutdown replaces queue ingress with a warning-only closing sink while writer finalization completes;
- persistent handlers are attempted before optional console output;
- `flush_logging()` is the bounded visibility barrier used before the exit PERF parser;
- `flush_and_close_logging()` is the supported ordinary-logging shutdown/reconfiguration API and runs before diagnostic
  crash-capture close;
- direct `logging.shutdown()` is not a substitute for the controller-aware drain/close contract.

### Final queue telemetry

The final `[LOG_QUEUE]` record reports:

- enqueue/dequeue counts;
- drops by priority;
- high-water and capacity;
- caller enqueue average/max;
- writer queue-lag average/max;
- file-commit lag average/max;
- console emit average/max;
- emergency/writer-reentry fallback counts plus producer-reentry fuse activations;
- snapshot/writer errors;
- bounded flush duration.

Interpretation:

- `writer_lag_*` measures time waiting for the writer to start the record;
- `file_commit_lag_*` measures time from enqueue until persistent outputs have been serviced;
- `console_emit_*` isolates human-terminal presentation cost.

These are passive diagnostics, not scheduling inputs.

## Crash and Abrupt-Failure Safety

Asynchronous normal logging cannot guarantee persistence of records still waiting in the
queue when the process is killed instantly.

The safety contract is therefore layered:

1. caller path remains cheap and bounded;
2. WARNING+ saturation has a serialized direct-main emergency path;
3. once the writer dequeues a record, persistent sinks are serviced before console output;
4. shutdown uses the bounded controller-aware drain/close contract;
5. Qt/QML messages are captured directly in `screensaver_qml.log`, independent of the normal queue;
6. Diagnostic fatal/native crash breadcrumbs and faulthandler output are direct and independent of both normal logging
   and the Qt/QML sidecar.

Do not "solve" abrupt-crash uncertainty by moving normal file I/O back onto render/UI
callers.

## Structured Family Metadata

SRPSS records may carry `srpss_log_families`, an immutable tuple because one record can
intentionally belong to multiple destinations such as `("perf", "cache")`.

Canonical families live in `core/logging/tags.py`. Bind them with
`get_logger(name, families=(...))`.

Valid explicit metadata is authoritative over logger-name and visible-token heuristics.
Absent or wholly unknown metadata falls back to existing name/tag routing so third-party
and unmigrated records remain compatible.

Human-readable tags such as `[PERF]`, `[CACHE]` and `[GL CACHE]` remain useful for people
and existing parsers, but new or touched producers must not depend on them for delivery.

When touching a high-volume logging producer, prefer explicit family metadata and simplify routing so delivery does not
depend on visible-token quirks. Do not launch a tree-wide rewrite merely to erase older compatible heuristics.

## Evidence Parser Compatibility

The main log's human presentation is allowed to evolve, but evidence parsing must remain
backward compatible.

The canonical parser contract is:

- old canonical main-log lines remain readable;
- framed WARNING/ERROR/CRITICAL cards normalize back to one logical record;
- presentation-only borders/rules do not pollute unknown-line output;
- family sidecars keep their canonical compact format and remain the primary structured evidence;
- rotation order and exact source/time-range semantics are preserved;
- parser changes are read-only and must pass focused parser tests before official evidence use.

Do not change sidecar schemas merely to make the main log prettier.

## Diagnostic Runtime

Diagnostic remains an opt-in frozen-runtime attribution product. It enables all ordinary
diagnostic families automatically, including the out-of-process Windows handle-type attribution
sidecar (30-second cadence), and retains longer bounded usage/lifecycle/main history. Ordinary
`--usage` still does **not** imply handle attribution; outside Diagnostic the helper remains owned
only by explicit `--handle-attribution`.

It is not a performance baseline. Every Standard build also publishes it as `SRPSS_Screensaver_Diagnostic.scr` (the same
binary; its name selects the flavour), so it never needs a build of its own. It has no terminal unless started with
`--debug`, which reuses the terminal it was launched from or opens one; a direct launch runs the screensaver.

## Correlation Workflow

1. Read `screensaver.log` for the Python/runtime sequence and all ordinary WARNING+.
2. Read `screensaver_qml.log` over the same range for Qt/QML evidence.
3. Follow the owning family sidecar for routine domain detail.
4. Use shared timestamps/correlation ids to cross-reference perf/usage/lifecycle/cache/viz.
5. Use verbose only when the general + dedicated sidecars are insufficient.
6. For long captures, include the rotations that overlap the interval being claimed.

The main log is the spine. The sidecars are the detailed forensic payload. And the spine must stay sexy.

## Guardrails

- no per-frame routine INFO stream;
- a drawing failure that repeats is logged once with its reason, then counted, never once a frame;
- no logging-driven repaint/cadence/control flow;
- no UI-thread normal file/rotation work;
- only the explicit saturated WARNING+ emergency path may write synchronously;
- no hiding WARNING+ from main;
- no performance claim achieved by deleting evidence instead of routing it cheaply;
- no unbounded logging queue;
- no console formatting that becomes a persistence dependency;
- no Quick/QML physical acceptance based only on the Python log;
- no OS-level stderr tee without explicit crash/subprocess/console semantics.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Diagnostic screenshot and Edit glyph gate


- A diagnostic screenshot is a **single explicit operator key edge** (`\`) in Python source or the exact dedicated
  diagnostic executable only. The standard frozen executable must not register a screenshot action, hook render/frame
  callbacks, create a screenshot worker at idle or write captures. One-off QScreen grabs may return QPixmap at the Qt
  boundary; convert to an owned QImage immediately, then perform PNG encoding away from the GUI thread. `captures/` is
  ignored and excluded from distributed source payloads. Verify actual OpenGL scene pixels on Windows instead of
  assuming a successful PNG is correct.
- **Ctrl+\\** (operator, 18 Dec) saves the **whole display** the focused SRPSS window is on, uncropped, under the same
  gate (`capture_allowed`) and the same one-at-a-time lock and detached writer (`rendering/quick/diagnostic_capture.py`
  `capture_whole_screen`): from a saver display through its input controller, from Settings through a window shortcut
  (`attach_screen_capture_shortcut`, holding its dialog weakly) that a frozen release never installs, and from the
  Studio through its shell's key handler (`StudioBridge.captureScreen`, asked only where `screenCaptureAllowed`). Ctrl
  with Alt (AltGr layouts) stays the widget capture. `\` alone still crops to the hovered widget. Tests:
  `tests/test_r38_capture_native.py`.
- Glyph visibility is subject to **Interaction Mode or Ctrl-held admission**, never the ordinary exit-click path. Hover
  is event-driven and independent of Widget Glow on Hover/Jedi Mode. Every Edit-only glyph must eventually dispatch via
  the existing CustomLayoutSession and model, with one identity/generation, entry acknowledgment and fail-closed
  cancellation. Never duplicate Edit/session/geometry owner, use fake clicks, show the Edit Hide Controls wedge outside
  Edit, or install timers/polling. The initial R38 hover wiring covers the Camera Reset glyph only; do not infer full
  action parity until implemented and tested.
