#pragma once

#include <atomic>
#include <cstdint>
#include <mutex>

namespace srpss_audio {

// What the render thread must never do, counted when it happens: taking a lock, reading a file, taking memory. The core's
// own lock, reader and memory functions report here. The count is part of the engine's state.
namespace watch {

inline std::atomic<uint64_t> breaches { 0 };
inline thread_local bool onRenderThread = false;

inline void note()
{
    if (onRenderThread)
        breaches.fetch_add(1, std::memory_order_relaxed);
}

} // namespace watch

// The core's lock. Every lock but an output's own is this one.
class Mutex {
public:
    void lock()
    {
        watch::note();
        mutex_.lock();
    }
    void unlock() { mutex_.unlock(); }

private:
    std::mutex mutex_;
};

} // namespace srpss_audio
