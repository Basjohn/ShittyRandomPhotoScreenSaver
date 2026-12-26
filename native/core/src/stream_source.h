// What every mode item of the core shares (N2.9 round 2, audit 14 Nov N29 M2): the frame stream an item draws from
// (StreamSource) and its content's failure latch (ContentLatch). The Spectrum item (spectrum.h) and the generic mode
// item (mode_content.h) are built on them, so a fix to the stream's lifetime, its admission or the latch lands once.
//
// StreamSource, the stream (Spectrum's rules since N2.5, now the one implementation):
// - bound by mapping name on the GUI thread; the packet reader is opened there and read only at the item's sync on the
//   render thread (the accept edge, D2);
// - retiring a stream (a rebind, an unbind, the item's destruction) stores Retiring at once and never waits (D1); the
//   render-thread retire job releases it at the next sync, or when Qt deletes the item's node (the render thread, the
//   QRhi alive); a source whose node never existed releases on its own last owner's thread (no read can be in progress);
// - the admission (the Python node's render_contract.snapshot_is_render_admissible): a frame is drawn only when its slot
//   is a present frame and, while playing, its reactive source is its own activation's; otherwise the last admitted frame
//   stays;
// - the drop edge (R-184) is the reader's own (dropRetainedFrame, applied by the next read);
// - an unbind keeps the last admitted frame (audit N29 round 2, L3): the card fades out over it, never over a cleared
//   target; a new stream's first sync clears it (nothing of the old stream is drawn under the new one), whatever that
//   first read is (ABI 27: an admission-rejected first frame cleared nothing before, and the old mode's frame showed);
// - the report: the render thread copies the reader's counters into it when a read changed something (audit L9: the GUI
//   thread never reads the reader's consumer-thread state; round 2 L2: a plain copy, the JSON is built on the GUI thread
//   when the state is asked for), with the content's records, draws, refusals and failures;
// - the status (round 2, M4 and M5): the content's health as four numbers the route reads at its sync without JSON:
//   draws, failures, whether the content is failing now (a build failed and nothing has recorded since) and the run of
//   refused frames since the last drawn one.
//
// ContentLatch, the content's failure latch (N2.5 audit M2, N2.9 audit M2 and L10): a content whose QRhi objects cannot
// be built records the failure once and builds nothing again for the same key: the QRhi, the target (its generation,
// never its address: round 2 L4), the program and the settings. The card is not in the key (no pipeline depends on it,
// so a fade's every step does not retry a build). Any of them changing re-arms it. A latch held for the same key retries
// once per kRetryEvery held records, kRetries times, and from then on once per kSlowRetryNs by the clock (26 Dec),
// whatever failed: a build, a pipeline the driver refuses, the targets, a storage. So what passes (a lack of memory)
// heals with no changed input, however late, and what lasts costs one try a minute and nothing per frame. A try is a
// record's: a content at rest, which asks for none, is not woken for it. While latched the surface keeps what it holds
// (cleared once when it holds nothing of the content's, round 2 M4) and reports no error per frame; the state and the
// status say why.
//
// A refused frame (audit N29 M4): a frame the content cannot pack (a NaN in a record, a value with no defined
// conversion) never clears the card. The target keeps the last drawn frame, the refusal is counted and its reason
// reported once per run of refusals, and the next good frame draws.
#pragma once

#include "packet_reader.h"
#include "thread_probe.h"

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QString>

#include <memory>

class QRhi;

namespace srpss_core {

// The content's health for the route (round 2, M4 and M5): read at the route's sync, no JSON.
struct ContentStatus
{
    qint64 draws = 0;       // records that drew a frame
    qint64 failures = 0;    // build failures
    qint64 refusedRun = 0;  // frames refused since the last drawn one
    bool failing = false;   // a build failed and nothing has recorded since
    // ABI 53 (step 6, N3.6 Lifetime and the 3D swap fade): the drawn edge, as two numbers. `binds` counts the streams
    // bound so far (bind), `drawnBind` is the bind whose frame the last drawn record drew (0: none yet): the current
    // stream's first frame is drawn when they are equal, the completion edge the route's prepared reveal waits for
    // (its card's fade starts on the first drawn frame, never at the swap).
    qint64 binds = 0;
    qint64 drawnBind = 0;
    // ABI 53: the build's warm-up (WarmUnit, post_stages.h): the content's units run so far (its progress, lifetime)
    // and those the current build still holds; then the CURRENT build's pipeline creates on the render thread (audit
    // M2: per build, never cumulative, so one build's reading is its own and a Stale rebuild starts again): count,
    // total, the longest, and how many took under kFastPipelineCreateNs (the cache-hit proxy: Qt's pipeline cache,
    // saved with the window, or the driver's own).
    qint64 warmDone = 0;
    qint64 warmPending = 0;
    qint64 pipelinesCreated = 0;
    qint64 createNs = 0;
    qint64 maxCreateNs = 0;
    qint64 fastCreates = 0;
    // ABI 53 (M2): the builds that queued units (the current one's ordinal), the units it queued, the records it spent
    // warming (each ran one unit or more and drew nothing), and the content's lifetime creates and their total.
    qint64 warmBuilds = 0;
    qint64 buildUnits = 0;
    qint64 warmRecords = 0;
    qint64 totalCreated = 0;
    qint64 totalCreateNs = 0;
    // ABI 59 (Current_Plan.md step 6, "First pipeline creates off the render thread"; pipeline_prime.h): the CURRENT
    // build's units primed on the job thread before the render thread's create, the job thread's compile time for them,
    // the units the render thread waited on, those it created in-frame after kPrimeWaitNs of no compile, and those no twin could be
    // made for (skipped, failed or abandoned: created in-frame as before). Then the source's lifetime prime edges (each
    // take and each end of a unit) and its units not ended yet (queued or priming): the activation's liveness counts
    // them as preparation in progress.
    qint64 primed = 0;
    qint64 primeNs = 0;
    qint64 primeWaits = 0;
    qint64 primeFallbacks = 0;
    qint64 primeSkipped = 0;
    qint64 primeEdges = 0;
    qint64 primeUnfinished = 0;
};

// Explicit frame trace only. This snapshot is latched with the successful content draw, never a reader watermark.
struct ContentTraceIdentity
{
    qint64 draws = 0;
    qint64 bind = 0;
    bool valid = false;
    SlotHead head;
};

// ABI 53: a pipeline create under this is counted as served from a cache (a cold compile of this program set takes
// tens to hundreds of milliseconds; a cache's hit well under one).
constexpr qint64 kFastPipelineCreateNs = 2000000;

// ABI 53: the warm-up's counters a content notes on its source (render thread) when a unit ran or a build queued some.
// done, totalCreated and totalCreateNs are the content's lifetime; the rest are the current build's (audit M2).
struct WarmCounts
{
    qint64 done = 0;
    qint64 pending = 0;
    qint64 created = 0;
    qint64 createNs = 0;
    qint64 maxCreateNs = 0;
    qint64 fast = 0;
    qint64 builds = 0;
    qint64 buildUnits = 0;
    qint64 records = 0;
    qint64 totalCreated = 0;
    qint64 totalCreateNs = 0;
    qint64 primed = 0;          // ABI 59: the current build's (ContentStatus)
    qint64 primeNs = 0;
    qint64 primeWaits = 0;
    qint64 primeFallbacks = 0;
    qint64 primeSkipped = 0;
};

struct PrimeProgress; // pipeline_prime.h (ABI 59)

class StreamSource
{
public:
    StreamSource();
    virtual ~StreamSource();
    StreamSource(const StreamSource &) = delete;
    StreamSource &operator=(const StreamSource &) = delete;

    // GUI thread. A new stream (the previous one retires); false with `error` when the mapping is not a frame buffer
    // this build reads (a name that does not open gives a retired reader, D1 rule 1) or acceptStream refuses it.
    bool bind(const QString &mappingName, const PacketReaderConfig &config, QString *error);
    void unbind();                                    // the current stream retires (never waits)
    void retireCurrent();                             // any thread: Retiring at once (D1); unbind releases it
    void dropRetainedFrame();                         // R-184's edge, applied by the next read
    // ABI 92: what the app calls whatever it hands over from here on (a mode, a preset, a transition; empty: nothing).
    // The pipelines the item draws with are told under it (pipeline_door.h). Its own call and not a program's, because a
    // preset may draw with the program that stands, and a transition's fields go before its program.
    void setLabel(const QByteArray &label);
    bool readHead(SlotHead *out);                     // D2's head read of the current stream (consumes nothing)
    // The D1 hook (the pause_in_copy control only): wait until the current reader is paused inside a copy; resume it.
    // The caller holds a shared owner of the source for the wait (audit L8).
    bool waitPaused(int timeoutMs);
    void resume();

    // Render thread: every retired reader released (the retire job; also the node's destruction).
    void releaseRetired();

    // Render thread, while recording. `label`: setLabel's at the last sync. `streamBound`: the last sync had a stream (an
    // unbound source keeps its last frame for the card's fade, L3).
    const QByteArray &label() const { return m_drawnLabel; }
    bool hasFrame() const { return m_hasFrame; }
    bool streamBound() const { return m_streamBound; }
    const QByteArray &frameRecord() const { return m_record; }
    // N3.3 (D16 point 7): the accepted frames so far (render thread): a compute entry's frame trigger. A re-record of
    // the same frame (the card, the settings, a texture) keeps it.
    quint64 frameSerial() const { return m_frameSerial; }
    // ABI 53 (audit H1): whether the accepted frame is a playing one (its slot's kFlagPlaying): a playing stream
    // publishes its next frame; a paused one's publication is its last until something changes.
    bool framePlaying() const { return m_framePlaying; }
    // The bind (bind's count) whose stream the accepted frame came from (render thread; 0: no frame yet): what a kept
    // target's frame is matched against, so a frame of a stream that went is never kept for the next one's.
    qint64 frameBind() const { return m_frameBind; }

    // The content's report (render thread writes, any thread reads): a record is noted through the subclass, which keeps
    // what it drew from beside it. `refused`: a frame the content could not pack (the target kept); its reason is
    // reported once per run of refusals.
    void noteRefused(const QString &reason);
    void noteFailure(const QString &reason, qint64 failures);
    void noteWarm(const WarmCounts &counts); // ABI 53: only when a unit ran or a build queued units, never at rest
    // ABI 59: the source's prime progress, shared with its content's batches (the job thread writes it).
    const std::shared_ptr<PrimeProgress> &primeProgress() const { return m_primeProgress; }

    QJsonObject stateJson() const;
    ContentStatus status() const;           // any thread
    void setTraceIdentityEnabled(bool enabled); // GUI thread; no frame request or generation change
    bool traceIdentity(ContentTraceIdentity *out) const; // any thread; false while tracking is disabled

protected:
    // GUI thread, under m_mutex: a subclass's refusal of a stream (the generic mode's schema against its program).
    virtual bool acceptStream(const PacketReaderConfig &config, QString *error);
    // GUI thread, under m_mutex: the current stream was unbound (the generic mode forgets its schema, so a program
    // given before the next bind is not checked against the stream that went: N4.a).
    virtual void streamUnbound() {}
    // Render thread, at the item's sync after the subclass took its inputs: the retired readers released, the current
    // stream read at its accept edge and admitted. True when the drawn frame changed (accepted, dropped, unbound).
    bool syncStream();
    // Under m_mutex: the subclass's part of the state.
    virtual void stateInto(QJsonObject &o) const = 0;
    // Render thread, under m_reportMutex: a record of the content; the subclass writes its facts under the same lock.
    void noteRecorded(bool drawn, const QString &reason);
    // Under m_reportMutex: what the last noted record drew from (the state's "last_facts"; empty when it drew nothing).
    virtual QJsonObject recordedFacts() const = 0;

    mutable QMutex m_mutex;                 // guards the stream members and the subclass's GUI-side inputs
    PacketReader *m_current = nullptr;      // read only on the render thread; replaced on the GUI thread
    QList<PacketReader *> m_retiring;       // retired, waiting for the render thread's release
    int m_waiters = 0;                      // waitPaused calls in progress: no retired reader is deleted under them
    QString m_mapping;
    QByteArray m_label;
    qint64 m_binds = 0;
    qint64 m_retired = 0;
    qint64 m_released = 0;
    QJsonObject m_lastReader;               // the last released reader's state

    ThreadProbe m_syncProbe;                // D5.4 at the accept edge: the threads the syncs (the reads) ran on

    mutable QMutex m_reportMutex;           // guards the report and the subclass's facts

private:
    // Render thread.
    QByteArray m_drawnLabel;
    QByteArray m_record;
    quint64 m_frameSerial = 0;              // N3.3
    bool m_framePlaying = false;            // ABI 53 (H1): the accepted frame's playing bit
    bool m_hasFrame = false;
    qint64 m_frameBind = 0;                 // ABI 27: the bind (m_binds) whose stream the frame came from
    bool m_streamBound = false;
    // Trace policy epochs alternate disabled (even) / enabled (odd). A record admitted while disabled cannot acquire
    // a synthetic identity on enable. At rest there is no policy load; only accepted/drawn edges check it.
    QAtomicInteger<quint64> m_traceIdentityPolicy { 0 };
    quint64 m_frameTracePolicy = 0;         // render thread, with the admitted record
    SlotHead m_frameTraceHead;

    // The report, under m_reportMutex.
    qint64 m_syncs = 0;
    qint64 m_accepted = 0;
    qint64 m_admissionRejected = 0;         // accepted frames the node's admission rule does not draw
    bool m_reportedFrame = false;
    qint64 m_records = 0;
    qint64 m_draws = 0;
    qint64 m_drawnBind = 0;                 // ABI 53: the bind whose frame the last drawn record drew
    ContentTraceIdentity m_traceIdentity;   // under m_reportMutex, only written while tracing or at policy edges
    WarmCounts m_warm;                      // ABI 53
    const std::shared_ptr<PrimeProgress> m_primeProgress; // ABI 59 (made with the source, atomics only)
    qint64 m_refusedFrames = 0;
    bool m_refusing = false;
    qint64 m_refusedRun = 0;                // refused since the last drawn frame (M5)
    bool m_failing = false;                 // a build failed and nothing has recorded since (M4)
    QString m_lastRefusal;
    qint64 m_contentFailures = 0;
    QString m_contentFailure;
    QString m_lastReason;
    const char *m_lastResult = "";          // the last sync's read (readResultName; "unbound" without a stream)
    PacketReaderSnapshot m_readerSnapshot;  // the render thread's copy of the current reader's counters (L9, L2)
    const PacketReader *m_snapshotOf = nullptr; // the reader it is of (compared only, never dereferenced)
};

// A latch key (L4): the target by its generation, never its address.
struct LatchKey
{
    const QRhi *rhi = nullptr;
    quint64 target = 0;     // ColorTarget::generation
    quint64 program = 0;
    quint64 settings = 0;
    bool operator==(const LatchKey &o) const
    {
        return rhi == o.rhi && target == o.target && program == o.program && settings == o.settings;
    }
    bool operator!=(const LatchKey &o) const { return !(*this == o); }
};

class ContentLatch
{
public:
    static constexpr int kRetryEvery = 240; // held records between the first retries of one key (4 s at 60 frames)
    static constexpr int kRetries = 3;      // of them; from then on the clock decides
    static constexpr qint64 kSlowRetryNs = qint64(60) * 1000 * 1000 * 1000;

    // keepsTarget's question, once per record: whether the content may build now (`nowNs`: jobClockNs). Counts a held
    // record; true for a due retry, which then holds until the result.
    bool admit(const LatchKey &key, qint64 nowNs);
    // ensure's question (no count): the same answer admit gave this record.
    bool mayBuild(const LatchKey &key) const { return !m_latched || key != m_key || m_retryGranted; }
    // A failed build at this key: latched until it changes. Returns the failure count.
    qint64 failed(const LatchKey &key, const QString &error);
    void succeeded()
    {
        m_latched = false;
        m_retryGranted = false;
        m_retries = 0;
    }
    bool latched() const { return m_latched; }
    const QString &error() const { return m_error; }
    qint64 failures() const { return m_failures; }
    int retries() const { return m_retries; }

private:
    bool m_latched = false;
    bool m_retryGranted = false;
    LatchKey m_key;
    int m_held = 0;
    qint64 m_heldSinceNs = 0;               // the first record held since the failure
    int m_retries = 0;
    QString m_error;
    qint64 m_failures = 0;
};

// GPU-free: the latch over `seconds` of `recordsPerSecond` records with the same inputs, every try failing until
// `failsFor` seconds have gone (< 0: for good). When it tried and when the content stood (-1: never), in seconds, beside
// the rule's own numbers.
QJsonObject latchSimulationJson(int recordsPerSecond, int seconds, double failsFor);

} // namespace srpss_core
