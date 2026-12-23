#pragma once

#include <atomic>
#include <cstdint>
#include <cstring>
#include <type_traits>

namespace srpss_audio {

// How one thread of the engine sleeps and is woken. Ringing takes no lock, so the render thread may do it. There is no
// time limit: a thread nobody rings never wakes, and wakes() proves it.
//
//     for (uint32_t heard = bell.now();; heard = bell.wait(heard)) { do everything there is to do; }
class Bell {
public:
    uint32_t now() const { return rings_.load(std::memory_order_seq_cst); }

    void ring()
    {
        rings_.fetch_add(1, std::memory_order_seq_cst);
        rings_.notify_one();
    }

    // Returns as soon as there was a ring after `heard`, with the number of the newest.
    uint32_t wait(uint32_t heard)
    {
        asleepAt_.store(int64_t(heard), std::memory_order_seq_cst);
        while (now() == heard)
            rings_.wait(heard, std::memory_order_seq_cst);
        asleepAt_.store(-1, std::memory_order_seq_cst);
        wakes_.fetch_add(1, std::memory_order_relaxed);
        return now();
    }

    bool quiet() const { return asleepAt_.load(std::memory_order_seq_cst) == int64_t(now()); }
    uint64_t wakes() const { return wakes_.load(std::memory_order_relaxed); }

private:
    std::atomic<uint32_t> rings_ { 0 };
    std::atomic<int64_t> asleepAt_ { -1 };
    std::atomic<uint64_t> wakes_ { 0 };
};

// One record written by one thread and read whole by any other, without a lock. The writer never waits.
template <typename T>
class Latest {
    static_assert(std::is_trivially_copyable_v<T>);
    static constexpr size_t kWords = (sizeof(T) + 7) / 8;

public:
    void write(const T &value)
    {
        uint64_t words[kWords] = {};
        std::memcpy(words, &value, sizeof(T));
        const uint32_t turn = turn_.load(std::memory_order_relaxed);
        turn_.store(turn + 1, std::memory_order_relaxed);
        std::atomic_thread_fence(std::memory_order_release);
        for (size_t i = 0; i < kWords; ++i)
            words_[i].store(words[i], std::memory_order_relaxed);
        turn_.store(turn + 2, std::memory_order_release);
    }

    T read() const
    {
        for (;;) {
            const uint32_t before = turn_.load(std::memory_order_acquire);
            uint64_t words[kWords];
            for (size_t i = 0; i < kWords; ++i)
                words[i] = words_[i].load(std::memory_order_relaxed);
            std::atomic_thread_fence(std::memory_order_acquire);
            if ((before & 1) == 0 && turn_.load(std::memory_order_relaxed) == before) {
                T value;
                std::memcpy(&value, words, sizeof(T));
                return value;
            }
        }
    }

private:
    std::atomic<uint32_t> turn_ { 0 };
    std::atomic<uint64_t> words_[kWords] = {};
};

} // namespace srpss_audio
