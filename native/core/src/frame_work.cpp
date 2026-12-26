// What the core records in a frame, counted where it records it: frame_work.h has the contract.
#include "frame_work.h"

namespace srpss_core {

namespace {
thread_local FrameWork *t_frameWork = nullptr;
}

FrameWork *currentFrameWork()
{
    return t_frameWork;
}

FrameWorkScope::FrameWorkScope(FrameWork *work) : m_outer(t_frameWork)
{
    t_frameWork = work;
}

FrameWorkScope::~FrameWorkScope()
{
    t_frameWork = m_outer;
}

void FrameWorkTally::add(const FrameWork &frame)
{
    if (!frame.isWork())
        return;
    // One writer: what it reads back here is its own.
    const quint32 sequence = m_sequence.loadRelaxed();
    m_sequence.storeRelaxed(sequence + 1);
    m_frames.storeRelease(m_frames.loadRelaxed() + 1);
    for (int k = 0; k < FrameWork::Counts; ++k) {
        m_last[k].storeRelease(frame.n[k]);
        m_total[k].storeRelease(m_total[k].loadRelaxed() + frame.n[k]);
    }
    m_sequence.storeRelease(sequence + 2);
}

FrameWorkTally::Reading FrameWorkTally::read() const
{
    Reading out;
    for (;;) {
        const quint32 before = m_sequence.loadAcquire();
        if (before & 1u)
            continue; // a few stores long
        out.frames = m_frames.loadAcquire();
        for (int k = 0; k < FrameWork::Counts; ++k) {
            out.last.n[k] = m_last[k].loadAcquire();
            out.total.n[k] = m_total[k].loadAcquire();
        }
        if (m_sequence.loadRelaxed() == before)
            return out;
    }
}

} // namespace srpss_core
