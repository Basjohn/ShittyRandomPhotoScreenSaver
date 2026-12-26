#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <mutex>

namespace srpss_audio {

namespace watch {

enum class Role : uint8_t { Other, Control, Mixer, Render, Decoder };
inline thread_local Role role = Role::Other; // which of the engine's threads this one is

// What the render thread must never do, counted when it happens: taking a lock, reading a file, taking memory. The core's
// own lock, reader and memory functions report here. The count is part of the engine's state.
inline std::atomic<uint64_t> breaches { 0 };

inline void note()
{
    if (role == Role::Render)
        breaches.fetch_add(1, std::memory_order_relaxed);
}

// For the tests: the most memory this thread has asked for in one piece, and all that it has ever asked for.
inline thread_local size_t largest = 0, taken = 0;

// For the tests: from the time `begins` on that a thread of this kind asks for memory, up to the time `ends`, there is none.
struct Shortage {
    std::atomic<Role> of { Role::Other }; // Other: there is always enough
    std::atomic<uint64_t> asked { 0 }, begins { 0 }, ends { 0 };
};
inline Shortage shortage;

inline bool isShort()
{
    if (role == Role::Other || role != shortage.of.load(std::memory_order_relaxed))
        return false;
    const uint64_t now = shortage.asked.fetch_add(1);
    return now >= shortage.begins.load() && now < shortage.ends.load();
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
