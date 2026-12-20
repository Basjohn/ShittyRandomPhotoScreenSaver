#include "phase_stamps.h"

#include <QtCore/QMutexLocker>

#if defined(Q_OS_WIN)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <time.h>
#endif

namespace srpss_core {

qint64 monotonicNs()
{
#if defined(Q_OS_WIN)
    // CPython's perf_counter_ns on Windows: QueryPerformanceCounter's ticks scaled by _PyTime_MulDiv(ticks, 1e9, freq),
    // (ticks / freq) * 1e9 + (ticks % freq) * 1e9 / freq, which never overflows.
    static const qint64 frequency = [] {
        LARGE_INTEGER f;
        QueryPerformanceFrequency(&f);
        return qint64(f.QuadPart);
    }();
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    const qint64 ticks = qint64(now.QuadPart);
    constexpr qint64 kSecond = 1000000000LL;
    return (ticks / frequency) * kSecond + ((ticks % frequency) * kSecond) / frequency;
#else
    timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return qint64(ts.tv_sec) * 1000000000LL + qint64(ts.tv_nsec);
#endif
}

void PhaseStampRing::stamp(FramePhase phase)
{
    const qint64 ns = monotonicNs();
    QMutexLocker lock(&m_mutex);
    if (phase == FramePhase::BeforeFrameBegin)
        ++m_cycle;
    if (m_stamps.size() >= kCapacity) {
        m_stamps.removeFirst();
        ++m_dropped;
    }
    m_stamps.append(PhaseStamp { int(phase), m_cycle, ns });
}

QList<PhaseStamp> PhaseStampRing::take(qint64 *dropped)
{
    QMutexLocker lock(&m_mutex);
    QList<PhaseStamp> out;
    out.swap(m_stamps);
    if (dropped)
        *dropped = m_dropped;
    m_dropped = 0;
    return out;
}

void PhaseStampRing::reset()
{
    QMutexLocker lock(&m_mutex);
    m_stamps.clear();
    m_cycle = 0;
    m_dropped = 0;
}

} // namespace srpss_core
