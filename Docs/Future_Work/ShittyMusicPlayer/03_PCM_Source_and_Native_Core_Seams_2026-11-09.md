<a id="smp--existing-p2-worker-and-future-p3-native-core-integration-seams"></a>

# 03 · MC native media core, M3 playback, analysis and the native renderer

## Summary

The deferred design chapter for SMP's native media core (built headless first), M3 playback, PCM analysis for the
Visualizer and the native renderer seams. It records what already exists and must stay independent, the core's
build-and-falsify steps, output and device handling, the plan's acceptance insertions and an audio quality target. It is
a design for later admission; no player dependency follows from it today.

## Index

- [Scope and status](#scope-and-status)
- [1. What already exists, and what must stay independent](#1-what-already-exists-and-what-must-stay-independent)
- [MC · Native media core, built first (operator, 13 Dec 2026)](#mc--native-media-core-built-first-operator-13-dec-2026)
  - [Build and falsify one slice at a time](#build-and-falsify-one-slice-at-a-time)
  - [Output-device hotplug](#output-device-hotplug)
- [2. PCM analysis source seam (admit and implement with SMP
  M3)](#2-pcm-analysis-source-seam-admit-and-implement-with-smp-m3)
- [3. Playback output is a separate responsibility](#3-playback-output-is-a-separate-responsibility)
  - [Plan 02 §4 · Playback after Library and Playlist
    acceptance](#plan-02-4--playback-after-library-and-playlist-acceptance)
  - [4.1 Service/queue contracts](#41-servicequeue-contracts)
- [4. Native core and compositor seam](#4-native-core-and-compositor-seam)
- [5. Milestone/acceptance insertion into plan 02](#5-milestoneacceptance-insertion-into-plan-02)
  - [Prove output without relying on listening](#prove-output-without-relying-on-listening)
- [13. Audio quality: on par with or beyond MusicBee](#13-audio-quality-on-par-with-or-beyond-musicbee)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Deferred

The filename and dates preserve earlier links. This is a deferred design: [MC](#mc-native-media-core) follows M0 and
precedes M1; M3 follows [M2](Workspace.md). The operator chose C++ audio from the first audible slice on 16 November
2026, and on 13 December placed the core first so nothing is ported later. Qt Multimedia period-size or metadata
experiments elsewhere are historical research. No player dependency follows from them.

## 1. What already exists, and what must stay independent

| Present code, inspected at `c974e06d8` | Limit of the evidence |
| --- | --- |
| `core/media/audio_shared_source.py::SharedCoreAudioSource` relays endpoint state, volume and mute through a shared session. | A volume event contains no decoded samples. It selects neither stream nor output clock. |
| `core/visualizer_engine/engine_worker.py::EngineSession` drives one worker lane through `widgets/spotify_visualizer/beat_engine.py` and `audio_worker.py`. Production capture uses `utils/audio_capture.py`. | Windows system loopback can include other applications. A selected external Media provider does not isolate that application's samples. |
| `recorded_capture.py::RecordedCaptureBackend` and `PacedPcmSource` exercise PCM in the worker. `SpotifyVisualizerAudioWorker.set_capture_backend_factory` refuses an active swap. | Replay establishes a test seam. Production source transactions, playback scheduling and audible timing still need implementation and proof. |
| `widgets/spotify_visualizer/bar_computation.py` maps bars to fixed FFT bins and transforms the newest 2048 samples, whatever the rate. Its gains are tuned to loopback peaks of 0.14 to 0.30, after volume (read 22 Dec). | A source with another sample rate or level changes every mode's reaction. Decoded music peaks near 1.0. MC's ring cannot be laid out before the tap's rate, level and place in the chain are decided ([audit F2](../../Audits/SMP_Plan_Audit_2026-12-22.md)). |
| `core/application_services.py` provides generation-fenced leases. `core/visualizer_engine/packet_mailbox.py` carries Visualizer frame publications to the native reader. | An empty service catalogue supplies no player. Reusing a frame mailbox as the audio output queue would couple playback to rendering. |

Recheck these paths at admission with [P2–P4](Reentry.md). Do not widen the frame ABI now. At M3 identify
the exact consumer for any extra source identity or timing field before changing a versioned protocol.

<a id="mc-native-media-core"></a>

## MC · Native media core, built first (operator, 13 Dec 2026)

Operator: a native C++ audio core "to avoid thread contention, relying on python and so on like we do for
Vulkan/OpenGL", placed first "so we don't waste time porting it". MC sits between M0 and M1 in [plan
02](02_ShittyMusicPlayer_Implementation_Plan.md). It is headless: harnesses prove it, and no UI, Settings or Visualizer
consumes it before its milestone. Every audio, probe and analysis primitive the library and player need is native from
its first line, so M2 and M3 integrate it rather than port to it.

**MC | Headless native media core**

- [ ] **Module.** `_srpss_audio_core`, an extension of its own with its own ABI version, built by the GitHub native
  route like `_srpss_native_core` and sharing its build, trace and teardown conventions (§4), never its threads, device
  or failure domain. It loads lazily, on first use by an activated SMP feature; a dormant profile never imports it
  ([§0A.5](Verification.md#0a5-dormancy-nothing-costs-anything-when-smp-is-off)).
- [ ] **Scope.**
  - Shared event-driven WASAPI output with underrun counters (slice 1 below).
  - FFmpeg decode (slice 2).
  - The media probe: tags, duration, embedded art and technical format. M2's scanner reads through it, and no Python
    tag parser exists ([Library §5.2](Library.md#52-artwork-and-metadata)).
  - An audio-packet hash: the content identity M2 and M4 use to follow a moved, renamed or retagged file.
  - EBU R128 loudness per track and album, from which §13's ReplayGain is computed for untagged files.
  - Seek-bar waveform peaks and artwork thumbnail decode, off every GUI thread.
  - The analysis tap's producer: a non-blocking shared-memory ring with one writer and several readers (every client's
    Visualizer worker reads the same music, [Reentry §2A](Reentry.md#2a-one-player-per-user-session)), proven at MC with
    test readers. M3 connects it to the existing Visualizer worker through §2's source transaction; MC changes no
    reactivity.
  - Linux: PipeWire shared output behind the same output seam. Exclusive mode is shown as unavailable on Linux.
- [ ] **Threads.** The render thread registers with MMCSS "Pro Audio". PCM moves through preallocated lock-free SPSC
  rings. State reaches Python through an OS event wrapped in `QWinEventNotifier` (Linux: `QSocketNotifier` on an
  eventfd); the latest value wins, and no `QTimer` polls.
- [ ] **Not admitted:** moving the saver's system loopback capture onto this core. Reactivity is closed; that would need
  byte-identical replay proof and the operator's yes.
- [ ] **Gate MC:** the [MC rows](Verification.md#11-automated-testverification-matrix-names-below-are-planned) pass
  headless: a stalled GUI never causes an underrun and a stalled decoder's are counted, probe and hash agree with
  references, R128 matches the EBU test signals, a stalled ring reader never blocks the render thread, and no Python
  runs on any audio thread.

**M3 | Independent PlaybackService + Queue + decoded-PCM Visualizer adapter**

- [ ] The MC core integrated as the player engine through measured M3 slices (gapless queue -> exclusive output -> DSP
      -> calibrated analysis tap, on MC's shared output and decoder); ordered queue,
      seek/device/repeat/shuffle, latest-source freshness and exactly-once retirement. Library/playlist actions now
      play/queue through one `PlaybackService`, with no Qt Multimedia player in any phase.
- [ ] Native callback isolation proven (no Python/GIL, Qt, QRhi or decoder dependency while servicing a hardware
      buffer); real-device underrun counters, source-format and exclusive-mode rejection/recovery evidence. No second
      visualizer DSP or SMP-specific rendering engine.
- [ ] Player continues through pane close, retained Settings and display teardown/recreation, EB mode switching and
      source/monitor routing. External WASAPI unaffected.
- [ ] **Gate M3:** real local codecs/seek and source timing measured; no double DSP, playback restart, orphan
      worker/device or stale callback.

### Build and falsify one slice at a time

1. **Shared output.** Feed known native WAV/PCM through the eventual scheduler to event-driven shared WASAPI.
   Test negotiated format, monotonic submitted frames and observable starvation. Stall decoder and GUI
   separately. A slow GUI must leave hardware delivery intact. Count underruns even if silence is submitted.
2. **Decoder.** Integrate pinned FFmpeg on the decode workers. Compare length, padding, seeks, truncated media
   and unsupported-format refusal to legal reference fixtures. Preserve the existing queue on failure.
3. **Queue.** Schedule two adjacent tracks with distinct markers. Check exact join, next-track cancellation,
   double command delivery, stale completion after seek, repeat/shuffle and independent playlist revisions.
4. **Exclusive device.** Test supported and refused rates, device removal during a pending seek, reopen and
   terminal close. Record requested versus actual format and never silently change output mode.
5. **DSP.** Use the §13 order and per-device state. Compare matched-format neutral output bit for bit.
   Exercise channel mapping, clipping and fades separately. In conversion cases compare to the expected
   converted signal. Explain every quantisation change before reporting transparency.
6. **Analysis.** Tap the resulting post-DSP stream once. Prove the source transaction below, calibration and
   [production response](../../Guides/Native_Parity_And_Timing_Proof.md). Killing or parking a consumer must
   drop analysis work without blocking delivery. No second FFT. Slices 1 and 2 belong to MC, 3 to 6 to M3.

### Output-device hotplug

- [ ] Remove the selected endpoint in shared and exclusive playback, including while paused and with the
  Visualizer parked. Fence late callbacks and device handles, preserve queue and intended position, and show
  the actual stopped or retry state. Check explicit reselect, same-device return and default-device change.
  Verify one active delivery path, no duplicate seek, remeasured latency and no unintended volume/mute write.
  A successful loopback capture reopen alone says nothing about recovery of an output device.

## 2. PCM analysis source seam (admit and implement with SMP M3)

- [ ] Define one `AudioAnalysisSource`/source descriptor at the existing capture/BeatEngine input boundary, with
      identity `(source_kind, source_generation, stream_identity)`, PCM format, timestamp domain, discontinuity/seek
      marker, playback/ramp state and monotonic sample position. Distinguish `external_system_loopback` from
      `internal_smp_decoded_pcm`; avoid metadata-only or arbitrary-payload selectors.
- [ ] One analysis source is selected at a time. SMP feeds its **already decoded** PCM directly to the Visualizer worker
      via a bounded newest-valid handoff; do not loop back SMP's speaker output and do not create a second
      FFT/BeatEngine/clock. External Media/Spotify remains independently selectable and can continue to use the existing
      loopback path.
- [ ] A change of source, player device, track or PCM generation is a **sequenced source transaction** at an engine
      boundary, not a new unsynchronised factory swap in an active audio capture lane. Stop/drain the old source, fence
      its callbacks and in-flight samples, reset the right floor/ramp/freshness state once and activate the new
      generation without stale frames crossing. Preserve modes/presets and authoring controls.
- [ ] The analysis worker and visual renderer must be able to park/retire independently of the player. Turning the
      Visualizer off cannot terminate a playing SMP track; opening Settings or moving/pop-out Visualizer cannot rewind
      or restart playback.
- [ ] Timestamp decoded PCM against **audible output**, not merely decode completion. Calibrate output latency and
      seek/discontinuity for visual accuracy. Maintain deterministic recorded-PCM parity with loopback where equivalent
      and a genuine audible-device check when an output backend exists.
- [ ] Maintain no per-frame Python GUI bridge, no second per-song FFT, no unbounded PCM buffering, no environment-flag
      selector and no duplicate app output capture. Cross-process message protocol must be CPython/OS-validated and not
      introduce descriptor leaks.

**Proposed transaction to test.** Separate reliable ordered control from lossy analysis data. Record
source generation, stream identity, command sequence and sample frame in the trace. Keep the output
device timeline independent of track-local position, especially across crossfade and seek.

- [ ] Exercise a change while old work is in flight. Fence the old generation at the handoff, settle
  old capture, reject late samples and completions, rebase once at the new device/sample boundary and
  publish readiness only after a fresh valid block. A failed open yields a visible failed or retryable
  state. Never silently combine capture and the internal tap.
- [ ] Compare identical test PCM via recorded and internal paths with matched timing. Inject stale blocks,
  missing discontinuity, delayed reader, overrun, pause, track change, seek and device reset. Check one
  current generation, bounded backlog, no DSP work twice and no descriptor leak across process retirement.
- [ ] At M3 select the analysis source explicitly. At [M5](Media.md) exercise every supported combination
  of Media target and analysis source. Label system loopback accurately. Do not claim per-app isolation
  or assume the internal service owns an external player's volume.

## 3. Playback output is a separate responsibility

The following sections retain plan 02's service and quality numbers. The audio engine owns output
even when the Visualizer is parked or absent. The renderer owns only presentation.

<a id="4-playback-phase-only-after-libraryplaylist-model-acceptance"></a>
### Plan 02 §4 · Playback after Library and Playlist acceptance

### 4.1 Service/queue contracts

**Native-first output decision:** SMP does not construct a `QMediaPlayer`, `QAudioOutput`, `QAudioSink` or
`QAudioBufferOutput` playback pipeline, even provisionally. The first audible slice (MC's slice 1) uses a native C++
engine and Windows WASAPI event-driven output, with buffer period, sample format and device latency negotiated and
measured on real hardware. Qt Quick/PySide6 remains the UI and application-service control layer, not the audio clock or
buffer delivery mechanism. See the [analysis transaction](#2-pcm-analysis-source-seam-admit-and-implement-with-smp-m3)
above.

Define small interfaces first (illustrative, not new business superclasses): `PlaybackService` (output, commands, state
and exactly-once retirement), `QueueController` (ordered track references, shuffle/repeat/history), `LibraryRepository`
(read-only queries/transactions), `AudioAnalysisSource` (timestamped decoded PCM adapter), `PlaybackStateSnapshot`
(immutable revision, track identity, provider, position, playing, audio generation). Clear player lifecycle is distinct
from window and display lifetime.

- [ ] Begin with local file play/pause/stop/seek/volume, one player-owned stream, one queue and one persisted player
      state (`PlaybackService`'s own record beside the library database, never a setting:
      [§0A.4](Reentry.md#0a4-ssot-owners)). If media missing/unsupported, fail action with visible reason while
      preserving queue and library.
- [ ] **One permanent native audio path, no throwaway Qt prototype:** MC brings up native WAV/PCM to event-driven WASAPI
      shared playback and directly linked FFmpeg decoding; M3 adds gapless queue scheduling, exclusive output, DSP and
      the Visualizer PCM tap as successive vertical slices. Every slice extends the same shipped-intent engine; probes
      verify that engine rather than creating a parallel player.
- [ ] **Decoding is delegated, not rewritten:** call pinned, audited FFmpeg libraries (`libavformat`/`libavcodec` and
      needed format conversion) directly from C++ decode workers. No Python `subprocess` player, Python-side PCM pump or
      Qt Multimedia decoder in the critical path. Put codec-specific padding, seek and stream format behind a small
      replaceable native decoder interface; do not implement our own MP3/FLAC/AAC decoders. Every product already ships
      FFmpeg, as Qt Multimedia's libraries for the app's own sounds (PySide6 6.12.1: FFmpeg 9.0.2, LGPL, read 22 Dec),
      and `tools/third_party_notices.py` refuses a GPL build and two versions in one product. Settle at M0 whether the
      player uses those libraries ([audit F5](../../Audits/SMP_Plan_Audit_2026-12-22.md)); a second set
      of another version fails the build.
- [ ] **Real-time boundary:** the native engine owns the audio device clock, sample-frame positions,
      bounded/preallocated PCM queues, prebuffered next-track data and native DSP scheduling. The WASAPI render service
      must never acquire the GIL, call Qt/Quick, wait for the decoder/Visualizer, perform file or network I/O,
      dynamically allocate in steady state or take a potentially blocking lock. Control/state messages are sparse,
      versioned/generation-fenced transactions; publish underruns and device timing as diagnostics.
- [ ] **Native output:** implement event-driven WASAPI shared and exclusive backends with format/device negotiation,
      output buffer accounting, hot-unplug/reopen recovery and an explicit bit-transparent bypass route. The player
      persists through all UI/display/QRhi lifecycle changes. The output seam stays narrow enough for MC's PipeWire
      backend, so Linux adds no second audio engine.
- [ ] **Actual codec evidence:** run `tools/music_backend_native_smoke.py` on legal MP3, FLAC, Ogg/Vorbis, Opus, WAV and
      AAC fixtures for decode, audible play, seek, rate, duration, repeat, gapless and device behaviour. Declare
      unsupported formats honestly. No production acceptance based solely on mock PCM or an isolated codec benchmark.
- [ ] Decoded PCM is captured **once** and timestamped at the media owner boundary, not by a second WASAPI loopback of
      SMP playback. Calibrate decoder buffer timestamps to audible output with device latency measurements; a PCM signal
      being emitted is not proof speaker sound played then.
- [ ] Feed the **existing** BeatEngine/analysis worker via a single selected source descriptor and its one-in-flight +
      newest-pending rule. Preserve floor/ramp, freshness, pauses, silence and all mode numerical reactivity. Avoid a
      new per-song FFT or visualizer-specific gain overlay.
- [ ] Stream/player device switching is an explicit, retryable service transaction. Preserve queue and intended playback
      position when possible, but do not promise sample-exact continuation if the backend cannot guarantee it.
- [ ] Define service lifetime above the Dashboard display graph, with an app-level owner and explicit shutdown path.
      Opening Dashboard Settings may retire all Quick display roots; player keeps playing if the operator has actually
      started it. Do not hold a retired QML model or generation-owned signal/worker as a surrogate player owner.
- [ ] Presentation adapters subscribe to latest revision; stale track/artwork/seek commands rejected by generation or
      item identity. The library/playlists UI may disappear/reappear without restarting audio or resending a duplicate
      command.
- [ ] Queue order is independent from library sort/filter and playlist order. A playback queue can be made from a
      playlist snapshot, then independently re-ordered without silently rewriting the saved playlist. Repeat one/all,
      shuffle with stable history, previous, seek and end-of-queue have exact tests.
- [ ] Manual user command and Windows media-key ingress share one command queue; command completion/error is observed,
      not assumed on worker submission. Replaying a click should not double-advance a track.
- [ ] **Playing Tracks is the Playlist widget, compact (full-player mock R10):** the queue view of the Playlist pane
  (§3.2) has a compact presentation for the full-player window's right column. It is the same widget and the same
  model as the pane, one widget entry; it never becomes a third top-level identity or a separate queue implementation.
- [ ] **Transport bar uses what exists (full-player mock R12 to R14):** the volume control is one of our existing
  sliders and the seek bar is the existing `MediaSeekBar.qml` (already one shared component), matched for length to
  the bar; no second slider or seek implementation is written for the player. Every control in the bar, both sliders
  included, sits on one horizontal alignment; correct alignment is a core requirement of the bar, checked by a
  geometry assertion in the native Quick test, not by eye.

## 4. Native core and compositor seam

Keep image presentation, transitions and background nodes with the existing display compositor.
The standalone host uses the rendering substrate without importing those features.

- [ ] SMP docked and pop-out Visualizers reuse the **one** native QRhi render core and packet ABI through the production
      route, with one active rendering host, shared mode catalogue and one logical worker. The core is a general SRPSS
      custom-renderer, not owned by the screensaver product entry point.
- [ ] The native SMP audio engine shares build/extension, trace, ownership and performance conventions with the QRhi
      Native Core, **not** its render thread, GPU device, event loop, lifetime or failure domain. GPU device loss,
      Settings teardown, hidden or destroyed Visualizer and display rehosting cannot interrupt audible playback.

- [ ] One Qt Quick backend per window; no raw-GL Visualizer in a Vulkan window. SMP is designed for Vulkan; OpenGL stays
      only as today's fallback and nothing new is made for it ([Vulkan
      first](../../Guardrails.md#non-negotiable-boundaries)). What a run cannot draw is greyed with its reason ([What
      this run can draw](../../Contracts.md#what-this-run-can-draw)). Keep full UI material/Qt Quick controls on their
      existing owners; they are not reimplemented as custom draw calls.
- [ ] Keep a clean render-admission lifecycle for independent SMP desktop host and SRPSS/Dashboard display windows:
      mapping quiescence before unmap, native reader ownership, no two frame acknowledgers, no second DSP clock. Closing
      the SMP pop-out must never retire application-owned playback.

## 5. Milestone/acceptance insertion into plan 02

[Dashboard takeover](Media.md) and [desktop rehosting](Hosts.md) reuse the same Visualizer.
At M8 test [Settings](Settings.md) park and resume. At M9 repeat with installed libraries and actual devices.

### Prove output without relying on listening

The 9 December operator direction requires measurement. The planned `tools/music_backend_native_smoke.py`
must report device, driver, negotiated route, sample counters, capture point and uncertainty for each take.

- [ ] For shared mode, compare a controlled WASAPI loopback recording to reference FFmpeg decode with
  expected DSP, conversion and delay accounted for. Scan clicks, unexpected zero runs, discontinuities
  and sample-exact gapless joins against underrun counters. Use a marker train to measure latency and drift.
- [ ] For exclusive mode compare decoder and engine render tap. That proves the submitted signal only.
  Ordinary shared loopback cannot validate exclusive output. Record independent digital capture where
  possible. A virtual cable or line loop needs the operator's agreement and evidence of which path it tests.
  Leave downstream timing or output unverified where the capture point cannot establish it.
- [ ] Calibrate the sample-to-presentation mapping per device/format and remeasure after seeks and reopen.
  Distinguish decoder availability, submission, measured output and first visible movement. Record residual
  error against [§0A.7](Verification.md) separately from visible latency. A frame age is insufficient.

<a id="13-audio-quality-on-par-with-or-beyond-musicbee-operator-box-item-live-target"></a>

## 13. Audio quality: on par with or beyond MusicBee

Operator: "aim for quality, compatible and adjustable audio as on par or beyond with apps like Music Bee as possible. Do
not shy away from custom work when it will improve quality/performance/ux." The bar is measured, not promised.
**Implementation choice is settled before M3:** build one native C++ SMP audio engine directly, first and headless at
[MC](#mc-native-media-core), not a Qt Multimedia test player followed by migration. FFmpeg's native libraries supply
decoding; SMP owns native PCM buffering, sample-clock/queue scheduling, DSP and event-driven WASAPI shared/exclusive
output. The existing `utils/audio_capture.py` handles *capture*, not audio output, and its device/format negotiation is
only reference evidence. Learn from SRPSS's QRhi Native Core: reuse proven C++ extension packaging, ownership,
telemetry, teardown and performance-testing patterns, but keep audio threads, clock, lifecycle and recovery independent
of GPU resources or GUI/display generations. Python owns library/queue policy, settings and commands; it never feeds
individual audio buffers or runs the real-time callback. No second DSP engine for the Visualizer: the bounded post-DSP
PCM analysis tap feeds its existing worker and is never allowed to backpressure playback. Native implementation is
incremental, but every increment is the final architecture.

- [ ] **Output modes:** WASAPI shared and **exclusive** (bit-perfect target in compatible bypass, event-driven),
  selectable output device with hot-unplug recovery, sample rate follows the source in exclusive mode (44.1 / 48 / 88.2
  / 96 / 176.4 / 192 kHz) and the device's mix format in shared mode; 16/24/32-bit and float; a measured latency readout
  per device. **Evidence:** compare native decoder PCM with the exact samples submitted to WASAPI in format-compatible,
  DSP-bypassed exclusive mode; require bit-exact internal PCM-path equality. Where hardware/driver permits, use a
  suitable digital-output capture to verify the external path. Ordinary WASAPI loopback captures shared-mode audio and
  cannot validate exclusive-mode output. Record supported and refused device formats. Linux output is PipeWire shared
  only; exclusive is shown as unavailable there, never silently substituted.
- [ ] **Gapless playback** across tracks of the same stream format (0 ms gap, measured on a recorded loopback of a
  known gapless album), with LAME/iTunes encoder delay and padding honoured for MP3/AAC; **crossfade** (0-12 s,
  equal-power, optional auto-only-between-albums) as an alternative; pre-buffered next track.
- [ ] **Formats measured, not promised:** FLAC, MP3, AAC/M4A/ALAC, Ogg Vorbis, Opus, WAV/AIFF, WavPack, APE
  (optional), DSD (optional, PCM conversion). Each format's load, seek accuracy (≤ 1 frame), duration, sample rate,
  bit depth and gapless behaviour recorded in a matrix from legally available fixtures; unverified ones are shown as
  unsupported in the UI.
- [ ] **DSP chain, in this order, each bypassable and bit-transparent at neutral:** ReplayGain (track/album, pre-amp,
  clip prevention; tags read, never written on play), a parametric / 10- or 31-band graphic EQ with presets, a
  user-ordered insert slot, volume with a dither stage at the output bit depth, optional high-quality resampler
  (SoXR-class, VHQ) only when the device cannot follow the source. **Evidence:** at neutral settings with matching
  formats the output is bit-identical to the decoder output; each stage's cost is ≤ 2% of a core at 192 kHz.
- [ ] **Upmixing and downmixing (operator, 11 Nov 2026: "everything from upmixing, downmixing to replay gain,
  device select and so on, audio crossfade too"):** explicit channel-layout handling as a stage of the DSP chain:
  stereo to multichannel and multichannel to stereo with stated coefficients, selectable per output device, and
  bit-transparent when the source and device layouts match. The equalizer above is a first-class feature with
  presets and per-device memory, not only a stage in a list.
- [ ] **Transport quality:** sample-accurate seek with a short fade to avoid clicks, play/pause fades (configurable
  0-500 ms), stop fades, no pops on device switch, resume-at-position after restart, A-B repeat optional.
- [ ] **Adjustability exposed in the SMP Settings tab (§14) Playback and Audio pills:** output device and mode,
  exclusive on/off, buffer size, sample-rate policy, bit depth, dither, resampler quality, ReplayGain mode, EQ, fades
  and crossfade, with tooltips carrying the explanations; every value a canonical default.
- [ ] **Beyond MusicBee where cheap:** per-device remembered settings; an audio-path readout ("FLAC 96 kHz 24-bit ->
  exclusive 96 kHz 24-bit, bit-perfect") in the Media card and the SMP transport; loudness-aware crossfade; a
  visualizer analysis tap after the DSP chain so the picture reacts to what is heard.
- [ ] **Gate:** M3 cannot close without the native PCM-path null test (plus real-device output checks), gapless
  measurement, real codec matrix, calibrated audible timing and proof that audio continues through GUI/render teardown.
  M9 cannot close without the 30-minute underrun soak at every supported output mode and sample rate.
