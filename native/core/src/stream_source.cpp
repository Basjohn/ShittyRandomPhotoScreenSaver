// What every mode item shares (N2.9 round 2): stream_source.h has the contract.
#include "stream_source.h"

#include "pipeline_prime.h" // ABI 59: PrimeProgress

#include <QtCore/QJsonArray>

#include <cstring>

namespace srpss_core {

namespace fa = frame_abi;

StreamSource::StreamSource() : m_primeProgress(std::make_shared<PrimeProgress>()) {}

StreamSource::~StreamSource()
{
    // The last owner: the node on the render thread, the item when no node ever read, or a harness wait's holder (no
    // read can be in progress on any of them).
    for (PacketReader *reader : m_retiring) {
        reader->release();
        delete reader;
    }
    m_retiring.clear();
    if (m_current) {
        m_current->retire();
        m_current->release();
        delete m_current;
        m_current = nullptr;
    }
}

bool StreamSource::acceptStream(const PacketReaderConfig &config, QString *error)
{
    Q_UNUSED(config);
    Q_UNUSED(error);
    return true;
}

bool StreamSource::bind(const QString &mappingName, const PacketReaderConfig &config, QString *error)
{
    PacketReader *reader = PacketReader::open(mappingName, config, error);
    if (!reader)
        return false;
    QMutexLocker lock(&m_mutex);
    if (!acceptStream(config, error)) {
        reader->retire(); // never read: no copy can be in progress on it
        reader->release();
        delete reader;
        return false;
    }
    if (m_current) {
        m_current->retire(); // D1: Retiring at once; the render thread releases it at its next sync
        m_retiring.append(m_current);
        ++m_retired;
    }
    {
        // Its counters at open, copied before the render thread can read it (nothing else touches it yet).
        const PacketReaderSnapshot opened = reader->snapshot();
        QMutexLocker report(&m_reportMutex);
        m_readerSnapshot = opened;
        m_snapshotOf = reader;
    }
    m_current = reader;
    m_mapping = mappingName;
    ++m_binds;
    return true;
}

void StreamSource::unbind()
{
    QMutexLocker lock(&m_mutex);
    if (!m_current)
        return;
    m_current->retire();
    m_retiring.append(m_current);
    m_current = nullptr;
    m_mapping.clear();
    ++m_retired;
    streamUnbound();
}

void StreamSource::retireCurrent()
{
    QMutexLocker lock(&m_mutex);
    if (m_current)
        m_current->retire();
}

void StreamSource::dropRetainedFrame()
{
    QMutexLocker lock(&m_mutex);
    if (m_current)
        m_current->dropRetainedFrame();
}

bool StreamSource::readHead(SlotHead *out)
{
    QMutexLocker lock(&m_mutex); // the current reader is never released while it is current
    return m_current && m_current->readHead(out);
}

bool StreamSource::waitPaused(int timeoutMs)
{
    // The harness's pause_in_copy hook. The reader is waited on without the lock; while any wait is in progress the
    // retire job keeps every retired reader alive (audit 14 Nov, L9), and the caller's shared owner keeps the source.
    PacketReader *reader = nullptr;
    {
        QMutexLocker lock(&m_mutex);
        reader = m_current;
        if (!reader)
            return false;
        ++m_waiters;
    }
    const bool paused = reader->waitPaused(timeoutMs);
    QMutexLocker lock(&m_mutex);
    --m_waiters;
    return paused;
}

void StreamSource::resume()
{
    QMutexLocker lock(&m_mutex);
    if (m_current)
        m_current->resume();
    for (PacketReader *reader : m_retiring)
        reader->resume();
}

void StreamSource::releaseRetired()
{
    QList<PacketReader *> retiring;
    {
        QMutexLocker lock(&m_mutex);
        if (m_waiters > 0)
            return; // a harness wait holds a reader: released at the first sync after it returns
        retiring.swap(m_retiring);
    }
    for (PacketReader *reader : retiring) {
        reader->release(); // the consumer's thread: its retained frame and its pin go; the last pin unmaps
        const QJsonObject state = reader->stateJson();
        delete reader;
        QMutexLocker lock(&m_mutex);
        ++m_released;
        m_lastReader = state;
    }
}

void StreamSource::setLabel(const QByteArray &label)
{
    QMutexLocker lock(&m_mutex);
    m_label = label;
}

bool StreamSource::syncStream()
{
    m_syncProbe.hit(); // D5.4: the read's thread, and whether it held a Python thread state
    releaseRetired();  // the render-thread retire job
    PacketReader *current = nullptr;
    qint64 bind = 0;
    {
        QMutexLocker lock(&m_mutex);
        current = m_current;
        bind = m_binds;
        m_drawnLabel = m_label;
    }
    bool accepted = false;
    bool rejected = false;
    bool changed = false;
    const char *result = "unbound";
    PacketReaderSnapshot readerSnapshot;
    bool snapshot = false;
    m_streamBound = current != nullptr;
    if (current) {
        if (m_hasFrame && m_frameBind != bind) {
            // Another stream bound (ABI 27; N5.1 owner rule (a), the Oscilloscope's switch to Bubble): nothing of the old
            // one is drawn under it, whatever the new one's first read is. Before, only a new stream holding nothing
            // cleared it, so a first frame the admission rejected left the old mode's record in place: the next record
            // packed it under the new schema, was refused, and the target showed the old mode's last frame.
            m_hasFrame = false;
            m_frameTracePolicy = 0;
            changed = true;
        }
        const ReadResult read = current->read(); // the accept edge (D2), on the render thread
        result = readResultName(read);
        SlotHead head;
        const QByteArray *retained = nullptr;
        const bool holds = current->retained(&head, &retained);
        // render_contract.snapshot_is_render_admissible for a mode whose first visible reactive output must come from
        // its tracked source (mode_capabilities.requires_authoritative_first_source): a frame that is not a present
        // frame, or a playing one whose reactive source is not its own activation's, is not drawn and the last admitted
        // frame stays (the Python node's rule). The bits are the slot head's (packet_abi FLAG_*).
        const bool admissible = holds && (head.flags & fa::kFlagPresentFrame)
            && (!(head.flags & fa::kFlagPlaying) || (head.flags & fa::kFlagSourceCurrent));
        if (read == ReadResult::Accepted && holds && !admissible) {
            rejected = true;
        } else if (read == ReadResult::Accepted && holds) {
            if (m_record.size() != retained->size())
                m_record.resize(retained->size());
            std::memcpy(m_record.data(), retained->constData(), size_t(retained->size()));
            ++m_frameSerial;    // N3.3: a compute entry's frame trigger
            m_framePlaying = (head.flags & fa::kFlagPlaying) != 0; // ABI 53 (H1): a playing frame's stream goes on
            m_hasFrame = true;
            m_frameBind = bind;
            const quint64 tracePolicy = m_traceIdentityPolicy.loadAcquire();
            if (tracePolicy & 1u) {
                m_frameTraceHead = head;
                m_frameTracePolicy = tracePolicy;
            }
            accepted = true;
            changed = true;
        } else if (m_hasFrame && !holds) {
            m_hasFrame = false; // dropped (R-184's edge), or another stream bound: nothing of the old one is drawn
            m_frameTracePolicy = 0;
            changed = true;
        }
        // The reader's counters, copied on its own thread when the read did something (audit L9), never per idle
        // sync; a plain copy, no JSON (round 2, L2).
        if (read != ReadResult::Nothing) {
            readerSnapshot = current->snapshot();
            snapshot = true;
        }
    }
    // No stream: the last admitted frame stays (round 2, L3), so the card's fade-out after an unbind fades a frame, not
    // a cleared target. A new stream's first sync clears it above (it holds nothing yet).
    QMutexLocker lock(&m_reportMutex);
    ++m_syncs;
    if (accepted)
        ++m_accepted;
    if (rejected)
        ++m_admissionRejected;
    m_lastResult = result;
    m_reportedFrame = m_hasFrame;
    if (snapshot) {
        m_readerSnapshot = readerSnapshot;
        m_snapshotOf = current;
    } else if (!current) {
        m_snapshotOf = nullptr;
    }
    return changed;
}

void StreamSource::noteRecorded(bool drawn, const QString &reason)
{
    ++m_records;
    m_failing = false;      // the content built and recorded (M4)
    if (drawn) {
        ++m_draws;
        m_refusing = false; // a run of refusals ends with a drawn frame
        m_refusedRun = 0;
        if (m_hasFrame)
            m_drawnBind = m_frameBind; // ABI 53: the drawn edge (this render thread wrote both at the accept)
        const quint64 tracePolicy = m_traceIdentityPolicy.loadAcquire();
        if (tracePolicy & 1u) {
            m_traceIdentity.draws = m_draws;
            m_traceIdentity.bind = m_frameBind;
            m_traceIdentity.valid = m_hasFrame && m_streamBound && m_frameTracePolicy == tracePolicy;
            if (m_traceIdentity.valid)
                m_traceIdentity.head = m_frameTraceHead;
        }
    }
    m_lastReason = reason;
}

void StreamSource::noteRefused(const QString &reason)
{
    QMutexLocker lock(&m_reportMutex);
    ++m_refusedFrames;
    ++m_refusedRun;
    if (!m_refusing) {
        m_refusing = true;
        m_lastRefusal = reason; // once per run of refusals
    }
}

void StreamSource::noteFailure(const QString &reason, qint64 failures)
{
    QMutexLocker lock(&m_reportMutex);
    ++m_records;
    m_failing = true;
    m_contentFailures = failures;
    m_contentFailure = reason;
    m_lastReason = QStringLiteral("the content failed: %1").arg(reason);
}

void StreamSource::noteWarm(const WarmCounts &counts)
{
    QMutexLocker lock(&m_reportMutex);
    m_warm = counts;
}

ContentStatus StreamSource::status() const
{
    ContentStatus s;
    {
        QMutexLocker lock(&m_mutex);        // stateJson's order: the stream's lock, then the report's
        s.binds = m_binds;
    }
    QMutexLocker lock(&m_reportMutex);
    s.draws = m_draws;
    s.failures = m_contentFailures;
    s.refusedRun = m_refusedRun;
    s.failing = m_failing;
    s.drawnBind = m_drawnBind;              // ABI 53
    s.warmDone = m_warm.done;
    s.warmPending = m_warm.pending;
    s.pipelinesCreated = m_warm.created;
    s.createNs = m_warm.createNs;
    s.maxCreateNs = m_warm.maxCreateNs;
    s.fastCreates = m_warm.fast;
    s.warmBuilds = m_warm.builds;           // ABI 53 (M2)
    s.buildUnits = m_warm.buildUnits;
    s.warmRecords = m_warm.records;
    s.totalCreated = m_warm.totalCreated;
    s.totalCreateNs = m_warm.totalCreateNs;
    s.primed = m_warm.primed;               // ABI 59
    s.primeNs = m_warm.primeNs;
    s.primeWaits = m_warm.primeWaits;
    s.primeFallbacks = m_warm.primeFallbacks;
    s.primeSkipped = m_warm.primeSkipped;
    s.primeEdges = m_primeProgress->edges.loadAcquire();
    s.primeUnfinished = m_primeProgress->unfinished.loadAcquire();
    return s;
}

void StreamSource::setTraceIdentityEnabled(bool enabled)
{
    // Serialize GUI configuration with the report getter/draw latch. No current packet is reconstructed: tracking
    // starts with the next actual admission, and disabling/re-enabling invalidates the previous policy epoch.
    QMutexLocker lock(&m_mutex);
    QMutexLocker report(&m_reportMutex);
    const quint64 policy = m_traceIdentityPolicy.loadRelaxed();
    if (((policy & 1u) != 0) == enabled)
        return;
    m_traceIdentity = ContentTraceIdentity();
    m_traceIdentityPolicy.storeRelease(policy + 1u);
}

bool StreamSource::traceIdentity(ContentTraceIdentity *out) const
{
    QMutexLocker lock(&m_reportMutex);
    if (!(m_traceIdentityPolicy.loadAcquire() & 1u))
        return false;
    *out = m_traceIdentity;
    out->draws = m_draws; // one coherent counter + last-draw stamp; enabled before any draw reports valid=false
    return true;
}

QJsonObject StreamSource::stateJson() const
{
    QJsonObject o;
    {
        QMutexLocker lock(&m_mutex); // the current reader lives while it is current
        {
            // The reader's state from the render thread's copy, built here (L2); only while it is of the current one.
            PacketReaderSnapshot snapshot;
            bool ofCurrent = false;
            {
                QMutexLocker report(&m_reportMutex);
                ofCurrent = m_current && m_snapshotOf == m_current;
                if (ofCurrent)
                    snapshot = m_readerSnapshot;
            }
            o.insert(QStringLiteral("reader"), ofCurrent ? QJsonValue(m_current->stateJson(snapshot)) : QJsonValue());
        }
        o.insert(QStringLiteral("mapping"), m_mapping);
        o.insert(QStringLiteral("label"), QString::fromUtf8(m_label));
        o.insert(QStringLiteral("binds"), double(m_binds));
        o.insert(QStringLiteral("retired"), double(m_retired));
        o.insert(QStringLiteral("released"), double(m_released));
        o.insert(QStringLiteral("retiring"), int(m_retiring.size()));
        o.insert(QStringLiteral("bound"), m_current != nullptr);
        o.insert(QStringLiteral("last_released_reader"), m_lastReader.isEmpty() ? QJsonValue() : QJsonValue(m_lastReader));
        stateInto(o);
    }
    QMutexLocker lock(&m_reportMutex);
    o.insert(QStringLiteral("syncs"), double(m_syncs));
    o.insert(QStringLiteral("accepted"), double(m_accepted));
    o.insert(QStringLiteral("admission_rejected"), double(m_admissionRejected));
    o.insert(QStringLiteral("syncs_probed"), double(m_syncProbe.calls.loadRelaxed()));
    o.insert(QStringLiteral("syncs_on_gui_thread"), double(m_syncProbe.callsOnGuiThread.loadRelaxed()));
    o.insert(QStringLiteral("syncs_with_python_thread_state"),
             double(m_syncProbe.callsWithPythonThreadState.loadRelaxed()));
    o.insert(QStringLiteral("has_frame"), m_reportedFrame);
    o.insert(QStringLiteral("last_read"), QString::fromLatin1(m_lastResult));
    o.insert(QStringLiteral("records"), double(m_records));
    o.insert(QStringLiteral("draws"), double(m_draws));
    o.insert(QStringLiteral("drawn_bind"), double(m_drawnBind)); // ABI 53: the drawn edge
    QJsonObject warm;                       // ABI 53: the build's warm-up units and pipeline creates
    warm.insert(QStringLiteral("units_done"), double(m_warm.done)); // lifetime (the reveal's progress)
    warm.insert(QStringLiteral("units_pending"), double(m_warm.pending));
    // M2: the current build's own reading (its ordinal, units, records spent warming, creates), never cumulative.
    warm.insert(QStringLiteral("build"), double(m_warm.builds));
    warm.insert(QStringLiteral("build_units"), double(m_warm.buildUnits));
    warm.insert(QStringLiteral("records_warming"), double(m_warm.records));
    warm.insert(QStringLiteral("pipelines_created"), double(m_warm.created));
    warm.insert(QStringLiteral("create_ms"), double(m_warm.createNs) / 1e6);
    warm.insert(QStringLiteral("max_create_ms"), double(m_warm.maxCreateNs) / 1e6);
    warm.insert(QStringLiteral("fast_creates"), double(m_warm.fast));
    warm.insert(QStringLiteral("fast_create_ms"), double(kFastPipelineCreateNs) / 1e6);
    warm.insert(QStringLiteral("total_pipelines_created"), double(m_warm.totalCreated)); // lifetime
    warm.insert(QStringLiteral("total_create_ms"), double(m_warm.totalCreateNs) / 1e6);
    o.insert(QStringLiteral("warm"), warm);
    o.insert(QStringLiteral("refused_frames"), double(m_refusedFrames));
    o.insert(QStringLiteral("last_refusal"), m_lastRefusal);
    o.insert(QStringLiteral("content_failures"), double(m_contentFailures));
    o.insert(QStringLiteral("content_failure"), m_contentFailure);
    o.insert(QStringLiteral("content_failing"), m_failing);
    o.insert(QStringLiteral("refused_run"), double(m_refusedRun));
    o.insert(QStringLiteral("last_reason"), m_lastReason);
    // A failed build is the last word until a record is noted again.
    o.insert(QStringLiteral("last_facts"),
             m_failing ? QJsonObject { { QStringLiteral("content_failed"), true },
                                       { QStringLiteral("content_failures"), double(m_contentFailures) } }
                       : recordedFacts());
    return o;
}

// ------------------------------------------------------------------------------------------------ the latch

bool ContentLatch::admit(const LatchKey &key, qint64 nowNs)
{
    if (!m_latched || key != m_key || m_retryGranted)
        return true;
    if (++m_held == 1)
        m_heldSinceNs = nowNs;
    if (m_retries < kRetries ? m_held < kRetryEvery : nowNs - m_heldSinceNs < kSlowRetryNs)
        return false;
    m_held = 0;
    ++m_retries;
    m_retryGranted = true; // this record builds once more; its result latches again or clears the latch
    return true;
}

qint64 ContentLatch::failed(const LatchKey &key, const QString &error)
{
    if (!m_latched || key != m_key)
        m_retries = 0;         // a new key starts its own retries
    m_latched = true;
    m_retryGranted = false;
    m_key = key;
    m_held = 0;
    m_error = error;
    return ++m_failures;
}

QJsonObject latchSimulationJson(int recordsPerSecond, int seconds, double failsFor)
{
    const int rate = qBound(1, recordsPerSecond, 1000);
    const qint64 records = qint64(rate) * qBound(0, seconds, 3600);
    const LatchKey key = {};
    ContentLatch latch;
    QJsonArray tries;
    double stands = -1.0;
    for (qint64 record = 0; record < records && stands < 0.0; ++record) {
        const double at = double(record) / double(rate);
        if (latch.latched() && !latch.admit(key, qint64(at * 1e9)))
            continue;
        tries.append(at);
        if (failsFor >= 0.0 && at >= failsFor) {
            latch.succeeded();
            stands = at;
        } else {
            latch.failed(key, QString());
        }
    }
    return QJsonObject { { QStringLiteral("tries"), tries },
                         { QStringLiteral("stands_at"), stands },
                         { QStringLiteral("retry_every"), ContentLatch::kRetryEvery },
                         { QStringLiteral("retries"), ContentLatch::kRetries },
                         { QStringLiteral("slow_retry_s"), double(ContentLatch::kSlowRetryNs) / 1e9 } };
}

} // namespace srpss_core
