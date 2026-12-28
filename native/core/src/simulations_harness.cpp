// Two rules of the core run against a clock of their own: simulations_harness.h has the contract.
#include "simulations_harness.h"

#include "gpu_timer.h"
#include "stream_source.h"

#include <QtCore/QJsonArray>

namespace srpss_core {

GpuRingSimulation simulateGpuRing(int ringFrames, int frames, int lag, bool abandon, int framesInFlight, int readEdges)
{
    GpuRingSimulation out;
    const int ring = qBound(1, ringFrames, 64);
    const bool fenced = framesInFlight > 0;
    const int from = readEdges > 0 ? readEdges : gpuReadEdges(framesInFlight);
    const int late = fenced && (lag < 0 || lag > framesInFlight) ? framesInFlight : lag;
    qint64 slotEdge[64] = {};
    bool pending[64] = {};
    int rounds[64] = {};
    for (qint64 edge = 0; edge < frames; ++edge) {
        // beginFrame's read: every pending slot that may be read. Until the GPU has reached a frame, a fenced query
        // answers with its round before, if it had one.
        for (int i = 0; i < ring; ++i) {
            if (!pending[i] || !gpuSlotReadable(slotEdge[i], edge, from))
                continue;
            const bool arrived = late >= 0 && edge >= slotEdge[i] + late;
            if (!arrived && !(fenced && rounds[i] > 1))
                continue;                     // not ready: read again at a later edge
            pending[i] = false;
            ++out.results;
            out.stale += arrived ? 0 : 1;
        }
        const int index = int(edge % ring);
        GpuSlotUse use = gpuSlotUse(pending[index], pending[index] ? slotEdge[index] : -1, edge, ring);
        if (use == GpuSlotUse::Abandon && !abandon)
            use = GpuSlotUse::Busy;           // the negative control: the rule before R-223
        if (use == GpuSlotUse::Busy) {
            ++out.busy;
            continue;
        }
        if (use == GpuSlotUse::Abandon)
            ++out.abandoned;
        slotEdge[index] = edge;
        pending[index] = true;
        ++rounds[index];
        ++out.timed;
    }
    return out;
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
