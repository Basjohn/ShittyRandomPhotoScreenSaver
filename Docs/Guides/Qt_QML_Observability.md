# Qt / QML Observability Contract

Python logging is not enough evidence for a Qt Quick application: binding failures, component warnings, signal/slot
complaints and scene-graph diagnostics travel through Qt's own message handler (a real Clock retirement failure hid
there while the Python logs looked clean). The capture is permanent, always-on product infrastructure
(`core/logging/qt_message_capture.py`). Logging families and rotation: [Logging Guide](Logging_Guide.md).

## Bounded native visual probes

Use isolated CLI/sidecar settings and an external process-tree deadline. On Windows a `.venv` launcher can redirect
to a different interpreter PID; killing the launcher alone is not a bound on the probe. Reuse the existing
`tools.build_runner.BuildProcessOwner` Job Object ownership (suspended launch, assign, resume, cancel/retire/shutdown)
for the diagnostic process; never kill broad executable names or a potentially reused root PID.

Wait for production Quick retirement before application exit; direct window closure while a threaded render is active
can deadlock. A GUI timer cannot enforce a deadline once its event loop is blocked. On an unexplained startup stall,
retain stage breadcrumbs and bounded faulthandler evidence before one instrumented retry; a timed-out capture is not
visual validation. Confirm the owned process tree and windows are gone. Inspect the owned native window itself, since
a desktop capture of a covered window may contain another application.

## Frozen frame-trace admission and evidence

When a diagnostic run explicitly requests `--frame-trace`, a trace file/header and activation receipt should be
observable. Check the admitted arguments, writer-open result, bin rotation and output directory from evidence before
speculating about user launch flags. The Python argv and Windows native process command line can differ in frozen
launchers. Failed open/priority/writer paths must log a classified failure; absence of records is a diagnostic problem,
not proof the operator disabled tracing.

## Diagnostic planes

| Plane | Primary artifact | Scope |
| --- | --- | --- |
| Python/runtime | `screensaver.log` + enabled family sidecars | Python owners, runtime sequence, provider/service/perf/lifecycle telemetry |
| Qt/QML | `screensaver_qml.log` | Qt message handler, QML bindings/components, Qt signal/slot/scene diagnostics |
| Diagnostic fatal | `diagnostic_crash.log` | Diagnostic-build `faulthandler` + uncaught Python/fatal breadcrumbs |
| Raw non-Qt stderr | console / process stderr | Native/library writes that bypass both Python logging and Qt message handler |

Do not silently treat these as interchangeable.

## Always-on Qt/QML capture

The handler is installed **before `QApplication` or any `QQmlEngine` exists** (after the log path is resolved, before
Quick graphics are configured), stays through retirement of every Quick and QML object, and is closed at exit.

## Sidecar existence is itself evidence

A successful install creates `screensaver_qml.log` at once with a `session_start` marker, so:

```text
file exists + session_start + zero messages  => capture was alive and the Qt/QML plane was clean
file does not exist                          => setup, path or packaging problem; claim no Qt/QML evidence
file exists + messages                       => classify every runtime-relevant warning and error
```

## Record schema

Each Qt/QML message preserves, when available:

```text
timestamp with milliseconds
severity
process id
thread name + Python thread id
monotonic sidecar sequence
Qt category
source file + line + function
message payload
```

The sidecar also writes session markers and final counts by severity/category.

The exact human format may evolve. Do not remove those fields without replacing their diagnostic value.

**A refused precise timer is written once and then counted (R-311).** Windows gives a process 16 precise timers; Qt
makes every timer of 20 ms or less one of them and warns when the seventeenth is refused. The first warning of a burst
names the Python callers (`asked_by=`), the rest are counted, and `event=precise_timers_refused more=... intervals=...`
closes the burst (its end, a flush or the session's end). 80 equal lines once said nothing about who asked. Other
messages are written as ever.

## Persistence / failure behavior

The Qt/QML sidecar is deliberately direct and synchronous rather than routed through the ordinary queued logger.

Reasons:

- QML/Qt errors can occur while the ordinary logging queue is saturated or closing;
- Qt fatal/error evidence may be immediately followed by native termination;
- message-handler recursion must remain bounded and simple.

The file is rotated and size-bounded. It must not become a frame telemetry stream.

A Qt message callback may **never raise into Qt**.

## Console / previous-handler preservation

Installing SRPSS capture must not silently steal another Qt handler.

If a pre-existing Qt message handler exists, capture first and then delegate to it. If Qt had no custom handler,
preserve useful script/debug console behavior by echoing a compact equivalent to the original stderr route.

Uninstall must restore the prior handler rather than blindly installing `None`.

## Runtime gate rule

For any source-mode or installed physical claim involving Quick/QML:

1. read `screensaver.log` for the main runtime sequence;
2. read `screensaver_qml.log` for Qt/QML evidence over the same timestamp range;
3. follow owning family sidecars when needed;
4. do not call the gate GREEN while unexplained runtime-relevant Qt/QML warnings/errors remain.

This does **not** mean every third-party informational Qt line is automatically a product failure. It means the
diagnostic plane must be intentionally classified rather than ignored.

These messages may identify a functional/lifecycle seam even when Python owners report normal completion.

## Correlation

Use timestamp + source/category + main-log runtime generation/activity to correlate Qt/QML records.

Do not add per-frame generation queries inside the Qt message handler merely to decorate logs. The capture path must
remain passive and cheap.

If future investigations repeatedly need exact runtime-generation identity inside Qt/QML messages, add one
process-owned, read-only correlation provider with a focused performance/lifetime review rather than coupling the
handler to display owners.

## Raw stderr / `os.dup2` decision

Current production capture does **not** install an OS-level stderr tee.

That boundary is intentional. A true fd-2 tee is materially different from `qInstallMessageHandler`:

- native/C libraries can write to fd 2 without Qt;
- redirecting fd 2 changes subprocess/standard-handle inheritance;
- a background pipe-based tee can lose the final bytes if the process dies before the reader drains;
- direct fd-to-file redirection is more crash-resilient but sacrifices normal console parity unless another route
  mirrors it;
- frozen Windows behavior must be tested separately from script mode.

Therefore add permanent fd-2 capture only after a demonstrated non-Qt stderr gap and with an explicit design answering:

```text
console preservation?
subprocess inheritance?
rotation/bounds?
hard-crash persistence?
shutdown order?
frozen/script differences?
```

Do not use `os.dup2` merely because it sounds more comprehensive.

## Tests

`tests/test_qt_message_capture_contract.py` (fake handler: eager sidecar, markers, category and source, previous handler
kept and restored, no second callback on log-dir relocation, counts, no exception into Qt, independence from the logging
queue) and `tests/test_qt_message_capture_qml_runtime.py` (a real `QQmlEngine` warning; needs PySide6). Run them when
the capture path changes; a local probe cannot prove every scene-graph or driver path.

## Native presentation-mode diagnosis (PresentMon / ETW) — ephemeral only

Some defects live *below* the retained Quick scene: the scene, image identity,
scene-graph state and frame swaps stay healthy while the native/DWM presentation
misbehaves (e.g. R-63, the Display-1 black flash from fullscreen-flip PresentMode
transitions). `[QUICK_SURFACE]` telemetry proves the scene is exonerated but
cannot see the present path. Diagnose that with PresentMon **ephemerally, outside
the repository** — do not add a presentation-mode logger, tool, or env var to the
product.

PresentMon's path and command line are [Tooling](../Reference/Tooling.md) section 4.1. Run it for every present with
`--qpc_time` (unelevated it reports SwapChainAddress 0x0 and cannot split windows). Correlate:

```text
composed-desktop detector: dxcam (DXGI Desktop Duplication) captures one monitor's composed output; classify near-black
and stale frames and timestamp each with QueryPerformanceCounter (the clock of --qpc_time). For each, read PresentMode
within +/-250 ms.
drive interaction without ending the saver: SetForegroundWindow (with AttachThreadInput) changes activation with no
cursor motion; never automate real mouse moves.
read: run 3 or more launches per condition (present behaviour varies between launches). A flash at a PresentMode
transition: that promotion is the seam (keep the window in a stable mode, as R-63's 1 px overscan does). A flash while
PresentMode stays stable: look elsewhere.
```

Do not treat tearing as proof of presentation mode; prove it from the PresentMon
`PresentMode` column. Independent/hardware flip is an optimization, not a
correctness requirement — the product must stay correct under ordinary composition.

## Guardrails

- always-on does not mean high-volume;
- no per-frame QML debug chatter;
- no control flow driven by whether logging succeeded;
- no swallowing fatal/error evidence to keep a test green;
- no duplicated Quick owner just to expose diagnostics;
- no acceptance gate based solely on the console;
- no raw stderr redirection without an explicit subprocess/crash design.
