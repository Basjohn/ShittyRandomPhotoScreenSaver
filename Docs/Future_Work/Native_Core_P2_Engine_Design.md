# Native core P2: the out-of-process visualizer engine

## Summary

The Visualizer's capture, DSP and logical tick run in one worker process per runtime generation; the main process only
reads frames, so the tick no longer competes with the GUI and render threads for the GIL. It is the default on every
platform; `--viz-in-process` picks the in-process path (it wins over `--viz-engine-worker`). This page holds the packet
ABI, capacity, control, lifetime, gate and diagnostic rules.

## Index

- [The cut](#the-cut)
- [The frame packet ABI (shared memory; portable headers for
  P3)](#the-frame-packet-abi-shared-memory-portable-headers-for-p3)
  - [Extruded Bubble's drift descriptor boundary](#extruded-bubbles-drift-descriptor-boundary)
  - [Activation-time frame capacity](#activation-time-frame-capacity)
- [Control: main -> worker (rare, latest wins, sequenced)](#control-main---worker-rare-latest-wins-sequenced)
- [Lifecycle](#lifecycle)
- [Gates and their records](#gates-and-their-records)
- [Work order](#work-order)
- [Risks](#risks)
  - [H2 diagnostic and STOP-report boundary](#h2-diagnostic-and-stop-report-boundary)

## The cut

One `WorkerType.VISUALIZER` process per generation owns loopback capture, the triple buffer, the beat engine's DSP, the
logical runtime and the mode frame runtimes (`core/visualizer_engine/engine_worker.py`). The main process keeps the
Visualizer owner, the activation state machine, the bridge, presentation and drawing. Capture and DSP moved with the
tick (P2b, decided by measurement: `tools/visualizer_replay/engine_main_cost.py`, the record: for the cheap modes,
forwarding inputs from the main process cost more than the tick it stopped running).

## The frame packet ABI (shared memory; portable headers for P3)

The seqlock headers are C-readable and the native core reads them (`native/core/src/packet_reader.cpp`). The payload is
either the tagged Python codec (the main process decodes it) or a mode's fixed native schema, which the core reads
without Python (`core/visualizer_engine/native_schema.py`; [D2](Native_Core_P3_Decisions.md)).

One named mapping per generation, created and owned by the main process (the image worker's ownership rule: the parent
creates, holds and unlinks; Windows drops a mapping with its last handle), opened by the worker by name.

```
header (64 bytes, little-endian, fixed):
  u32 magic 'SRVZ'   u16 abi_version   u16 header_bytes
  u32 runtime_generation   u32 engine_generation   u32 activation_id
  u32 slot_count (3)   u32 slot_bytes   u32 mode_code
  u64 latest_sequence (writer)   u64 consumed_sequence (reader-owned acknowledgement)
  u64 rejected_payload_bytes (writer, terminal capacity violation; 0 = none)   pad to 64
slot[i] (slot_bytes each):
  u64 sequence_begin   (seqlock: odd while the writer fills the slot)
  u32 payload_bytes    u32 payload_schema (per mode, versioned)
  f64 logical_timestamp   f64 source_timestamp (NaN = none)
  u32 flags (changed, present_frame, mode_reveal_ready, playing)
  u32 protected_edge_mask   (coalesced edge kinds since the last sync consume)
  u32 runtime_generation   u32 engine_generation   u32 activation_id   u32 mode_code   (ABI 2: the slot's identity)
  u64 publish_ns   (at 56, appended to ABI 2: the writer's perf_counter_ns at publish; 0 = not stamped)
  payload ...  (at 64: fixed-width fields, then float32/u8 blocks at 16-byte alignment)
  u64 sequence_end     (equal to sequence_begin when the slot is whole)
```

**Slot identity (ABI 2):** an in-place mode switch changes engine generation, activation
and mode while the mapping stays, and the header is not under any seqlock, so each slot carries its frame's identity
in its head (covered by the slot's seqlock; payload moved from 48 to 64) and a native reader validates every slot it
accepts without Python. The header's identity fields are the configure-time identity (written once by the session
before any frame) and never decide a slot. `mode_code` is `packet_abi.MODE_CODES` (append-only, 0 = none). The
writer fills `flags` and `source_timestamp` from the publication on every publish.

**Publish time:** slot bytes 56-63, the zero padding before the payload until then, carry
`publish_ns`, the writer's `time.perf_counter_ns()` at publish, under the slot's seqlock. An append into reserved
bytes: no field moved, the payload stays at 64, 0 (what `initialise` leaves) means "not stamped", so the version stays
2. `perf_counter` is QueryPerformanceCounter on Windows, system-wide with no per-process origin, so the worker's stamp
is on the main process's own trace clock. The worker stamps only while the main process's `--frame-trace` is admitted
(the configure's `publish_stamps`); the main side then records the trace's `LOGICAL_PUBLISH` for each frame it takes,
at the worker's publish time (`PacketMailbox`). Nothing is stamped or recorded at rest.

**Capacity failure:** header bytes 48-55, formerly reserved zero padding, carry one aligned
little-endian u64 `rejected_payload_bytes` (0: no violation). An oversized writer stores the actual encoded payload
length before closing its existing wake pipe; it changes no slot or sequence. The owner reads the single word after
EOF and gets capacity from the already-validated `slot_bytes` header. This uses the ABI's existing x86 store order;
there is no multiword diagnostic snapshot to tear. The append is zero-neutral, moves no field and changes no shape,
so ABI 2 readers that ignore the reserved bytes remain valid. It is a terminal admission-contract failure, logged
once with actual/capacity bytes, with no worker recovery, in-process retry or reconstruction loop.

- **Writer (worker):** writes the slot after the newest one (`(latest + 1) % SLOT_COUNT`, `packet_abi.py`: it avoids
  only the newest slot and cannot know which slot a reader is copying; a reader overtaken mid-copy sees the seqlock
  change and keeps its previous frame), bumps `sequence_begin` to odd, writes, sets `sequence_end`, publishes
  `latest_sequence`. Never blocks on the reader.
- **Reader (main, at sync):** reads `latest_sequence`, copies the slot, accepts it only if `sequence_begin ==
  sequence_end ==` an even value at or after the last accepted one; otherwise keeps the previous frame (newest-state
  semantics, the bridge's own: never a queue, never catch-up replay).
- **Protected edges** (`VisualizerProtectedEdge`) must survive a skipped frame: the writer ORs edge kinds into the
  next slot until the reader acknowledges a sequence through a small reader-owned field (`u64 consumed_sequence`).
- **Per-mode payload codecs** live next to each canonical mode frame in `render_state.py`: `encode(frame) -> bytes`
  and `decode(bytes) -> frame`, with `decode(encode(f)) == f` exactly (floats stored at the width the frame holds;
  Waveform's `RibbonPacket` is already bytes). The main process decodes back to today's dataclasses, so presentation
  and drawing do not change in P2; P3's native core reads the same bytes without Python.
- `abi_version` bumps on any layout change; reader and writer refuse a mismatch (fail closed, logged once).

### Extruded Bubble's drift descriptor boundary

The canonical captured frame carries only each family's renderer inputs: identity/rebase/first step, capacity,
packed geometry and carry, plus the unchanged step log. `DriftFamily.source` is CPU-oracle data retained on simulation
snapshots; capture projects to a memoized source-free descriptor before both in-process presentation and worker
encoding. The projection shares geometry bytes and does not copy arrays per tick. CPU-reference tools/tests consume
the simulation snapshot explicitly. Geometry transport must distinguish capacity growth within a revision, because
the stable seeded prefix grows without changing `revision`; revision alone is not a sufficient cache key.

### Activation-time frame capacity

`frame_capacity.required_slot_bytes` is the single capacity authority. It reads the activation's resolved logical
controls before the parent creates the mapping: 1 MiB for every mode, plus the canonical maximum drift geometry of
Extruded Bubble's families. No authorable value is duplicated into the rule. Proofs:
`tests/test_visualizer_engine_frame_capacity.py` and `..._high_water.py`.

A hidden `VIS_SET_MODE` activation that needs more capacity stages one parent-owned mapping. Its `capacity_change`
names the previous and replacement mappings. After `commit_logical_activation` stops and joins the producer, the
same mailbox attaches its writer to the replacement and writes the committed header identity before restarting the
cadence. The reply echoes the attached mapping; only a matching reply swaps the parent reader under its existing
decode lock and releases the old mapping. The same mailbox/wake pipe/listener/lease/session stay in place. Retirement
addresses either candidate of an unanswered remap and releases both parent mappings. Smaller activations keep the
allocation until retirement; no resize or allocation runs on a tick.

## Control: main -> worker (rare, latest wins, sequenced)

A duplex pipe (the supervisor's message queue) carries only edges, never per-frame data: versioned Settings snapshots
(the canonical spec systems' resolved values, `visualizer_mode_settings` / mode parameters), mode/preset activation
(with `activation_id`), playing state (Media's playback gate), display power park/unpark, the framed view inputs the
tick reads (Waveform's `view_span`/`view_top`, expanded display, edit orbit), and stop. Each message carries the
generation and a sequence; the worker applies the newest of each kind at its next tick boundary. A tick that today reads
a GUI-thread attribute directly reads the last applied control value instead: the replay identity tests already feed
those values per tick, so they define the equivalence.

## Lifecycle

- The worker starts with its runtime generation (the owner's `start`) and is joined at `retire`; parking stops its
  cadence, as `VisualizerLogicalRuntime` parks (no wake cadence while parked).
- One Visualizer at a time: a mode switch is a control message inside the same worker, never a new process.
- A worker crash is fail-closed: the bridge closes admission, the Visualizer fades (never vanishes), the supervisor
  restarts it once with the current Settings snapshot and activation; repeated crashes leave the Visualizer faded and
  logged, never a black or frozen display.
- Dormancy (binding): with the Visualizer disabled no worker exists; `tools/overhead_baseline.py` stays identical.
- Frozen builds: the image worker already runs under Nuitka through `ProcessSupervisor`; the engine worker uses the same
  spawn path (its imports must not pull QtGui/QtQuick: QtCore only, or none).

## Gates and their records

1. **Identity:** byte-identical packets, worker against in-process, on all recordings and modes; each canonical frame
   type round-trips through the codec.
2. **No visual change:** the production owner's drawn pixels on the two paths were exact for all nine modes of the day,
   with scene targets single-sampled and settings off their defaults (`tools/visualizer_replay/owner_render_parity.py`;
   it found R-184 first). At the product's sampling the paths differ no more than one path from its own repeat.
3. **Gain (Gate 3 record, 8 Nov):** one game60 pair: the main process's per-frame Visualizer GIL share (wall time per
   tick times rate, not a profile) 0.85 -> 0.08, frames/s 28 -> 47, frame age to the screen lower. The pair's GPU
   conditions are not established equal. Evidence:
   `.artifacts/evidence/visualizers/waveform_ribbon/live_check/20261108_gate3_game60_worker_on/`.
4. **Gate 4 record (8 Nov): passed.** With the Visualizer off no worker exists and the overhead baseline is identical;
   no process, mapping or handle growth over 20 Settings open and close and 20 mode switches; it found R-178 first.

The operator, on gates 3 and 4: "I see no reason for it to not be the default it is clearly superior".

## Work order

Built in this order; code and tests cite the numbers.

1. The ABI module (`packet_abi.py`) with torn-write, newest-state, edge-survival and version-refusal tests.
2. **Per-mode codecs** (`frame_codec.py`): one exact tagged codec for the whole canonical frame tree, numpy arrays and
   read-only mappings included, a stable versioned type table, decode without re-validation;
   `decode(encode(f)) == f` and the re-encoding is byte-identical (`tests/test_visualizer_engine_frame_codec.py`).
   Payloads ran from about 3 KiB to 600 KiB, at most about 0.4 ms to decode.
3. In-process loopback through the ABI (`packet_mailbox.py`, a drop-in for the logical mailbox).
4. The worker behind the control channel.
5. Audio out to the worker, the activation edges, capacity and diagnostics.
6. Measurement and the default. **Frozen check (8 Nov):** the frozen worker path loads no Qt GUI module; it found
   R-176 (the compiler injects QtGui and QtWidgets imports: `tools/nuitka_worker_qt_plugin.py` removes them and the
   frozen audit refuses a build that has them), R-179 (a codec reference cycle a frame) and R-180 (a cold program link
   holding the GUI thread).

**A6-L5 record:** `tools/visualizer_replay/owner_production_replay.py` replays a clip through the product's own
construction path; it gave identical digests for all nine modes of the day across the configure refactor.

## Risks

- **Import weight in the worker:** it imports QtCore at most, never QtGui, QtQml or QtQuick
  (`tests/test_visualizer_engine_import_weight.py`). A frozen build adds what the compiler injects (R-176; above).
- **Presentation config:** the logical capture reads some presentation values (Spectrum's decoration fades and colours,
  the Oscilloscope and Bubble spec parameters, the 3D views), so the worker configures its own Qt-free copy, kept
  current by `VIS_SET_VIEW` (latest wins), with the wallpaper completed on the main side.
- **Labels across worker generations:** Extruded Bubble's drift families are numbered from a label the renderer uses as
  a geometry cache identity; every `EngineSession` takes a fresh `label_namespace` (`engine_worker_link`).
- **The GUI wake** cannot be derived from the reader's acknowledgement across processes: the writer sends one byte per
  publish down a pipe and the reader's thread coalesces (`wake_channel.py`; POSIX uses a named pipe the session opens).
  Never a poll.
- **Hidden reads inside the tick:** everything the tick reads from the owner or widget is a control input; an engine
  read that is missing fails with `SnapshotContractError`. A retained frame needs a drop edge
  (`VisualizerRenderItem.drop_retained_frame`, R-184).
- **One owner per state:** the main process keeps no stale tick-side copy.
- **Liveness:** the heartbeat checks that the cadence still steps, not only that the process answers
  (`EngineSession.watch_cadence_liveness`); supervision judges exit status as well as the handle (R-185).
- **Cost:** a second Python (about 60-130 MB RSS by mode, measured 8 Nov), at most one tick of control latency and one
  copy per frame read.

### H2 diagnostic and STOP-report boundary

The engine-worker factory carries the parent's admitted logging profile and resolved directory explicitly across
spawn. The child sets its diagnostic gates before readiness and uses the existing bounded logging controller for
a separate rotating `worker_visualizer.log`. The parent's files are never opened by the child; disabled logging is
preserved. Existing `crash_capture` owns an admitted native-fault stream in `worker_visualizer/` beneath the resolved
log directory, keeping its stable descriptor separate from the rotating Python log. Startup records in the main log
point to those paths. Other process roles retain their current bootstrap.

The owner consumes `VIS_STOP` asynchronously through a detached, mapping/correlation-scoped logging callback; closing
the GUI link does not abandon it. Only that callback is retained through the supervisor's listener-to-drain shutdown
handoff. There is at most one unanswered retained STOP callback per role: a newer STOP cancels the prior one with an
unavailable warning, so reload holds cannot accumulate callbacks when replies are lost. The existing graceful deadline
bounds collection at worker retirement; final cleanup cancels any remaining completion once. A delivered report records
revision, `failed` and final capture/device state without calling back into a retired owner or extending mapping/lease
lifetime. Its actual mapping must match the captured capacity remap's old/new candidate tuple; a mismatch is logged and
never applied to a replacement session. Ordinary callbacks still cancel when the listener stops; image-response disposal
is unchanged. Detached STOP correlations use the shared reserved namespace from `core.process.types`; an unclaimed late
reply is disposed immediately, without entering ordinary response buffering or retaining a per-reply tombstone history.
The child-path announcement and final report use a chronological process logger that remains in the main file even with
`--viz`/`--life` enabled. No new response clock/thread, transport, recovery rule or default admission is added. Admitted
logging does start the canonical process-owned log writer in the child (one thread, 4096 queued records); normal
producers only enqueue, and formatting/rotation remain writer-owned. Diagnostic gates stay off when absent. No frame
payload, capacity, compute cadence or steady-state response traffic changes.
