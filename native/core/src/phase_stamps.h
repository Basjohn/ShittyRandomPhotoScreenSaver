// The render thread's frame phases stamped in C++ (ABI 81; Small_Changes 2.2): a frame trace's Python slots on Qt
// Quick's frame signals need the GIL, so a GPU or driver block and a Python thread holding the GIL looked the same in a
// trace. While stamping is on (a frame trace asks for it; nothing is connected otherwise), the frame driver's direct
// connections stamp each phase here, on the render thread, before any Python slot on the same signal runs (they are
// connected at the host's attach, before the scene's own). The stamps are read on the GUI thread, oldest first.
//
// The clock is the one Python's time.perf_counter_ns reads (QueryPerformanceCounter scaled as CPython scales it on
// Windows, CLOCK_MONOTONIC on Linux), so a stamp and a Python timestamp compare directly.
#pragma once

#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QtGlobal>

namespace srpss_core {

// The phases, in a frame's order. The numbers are part of the ABI (rendering/native/frame_phases.py mirrors them).
enum class FramePhase : int
{
    BeforeFrameBegin = 0,
    BeforeSynchronizing = 1,
    AfterSynchronizing = 2,
    BeforeRendering = 3,
    BeforeRenderPassRecording = 4,
    AfterRenderPassRecording = 5,
    AfterRendering = 6,
    FrameSwapped = 7,
};

struct PhaseStamp
{
    int phase = 0;
    qint64 cycle = 0; // the frame: counted at each BeforeFrameBegin since stamping was switched on
    qint64 ns = 0;    // monotonicNs()
};

// The clock time.perf_counter_ns reads, in nanoseconds.
qint64 monotonicNs();

class PhaseStampRing
{
public:
    // Render thread: one stamp now (a BeforeFrameBegin starts the next cycle). The oldest stamp goes when full.
    void stamp(FramePhase phase);
    // GUI thread: the stamps since the last call, oldest first; how many were dropped since then.
    QList<PhaseStamp> take(qint64 *dropped);
    void reset();

private:
    static constexpr qsizetype kCapacity = 1 << 16;
    QMutex m_mutex;
    QList<PhaseStamp> m_stamps;
    qint64 m_cycle = 0;
    qint64 m_dropped = 0;
};

} // namespace srpss_core
