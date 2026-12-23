#pragma once

#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <vector>

#include "../base/format.h"
#include "../base/reason.h"

namespace srpss_audio {

// Where the finished sound goes. open(), start(), stop() and close() are the control thread's; wait(), give() and
// heardAt() the render thread's; wake() anyone's.
class Output {
public:
    virtual ~Output() = default;
    // Begins a new stream at frame 0. `given` is what the output really takes.
    virtual Reason open(const Format &wish, Format &given) = 0;
    virtual void start() = 0;
    virtual void stop() = 0;
    virtual void close() = 0;
    // Waits until frames are wanted and says how many. 0: only woken.
    virtual uint32_t wait() = 0;
    virtual void give(const void *frames, uint32_t count) = 0;
    // The moment frame `stream` of this stream reaches the ear, on the computer's steady clock in nanoseconds.
    virtual int64_t heardAt(int64_t stream) = 0;
    virtual void wake() = 0;
};

// The output for everything but the finished player: it keeps what it is given and touches no device. Its clock stands
// still until the test moves it.
class MemoryOutput final : public Output {
public:
    Reason open(const Format &wish, Format &given) override;
    void start() override;
    void stop() override;
    void close() override;
    uint32_t wait() override;
    void give(const void *frames, uint32_t count) override;
    int64_t heardAt(int64_t stream) override;
    void wake() override;

    // The test's side. Moves the clock on by `frames` and returns when the render thread has delivered them all; while
    // the output is stopped, time passes and nothing is wanted.
    void advance(uint32_t frames);
    // Everything given since the last call, in format().
    std::vector<uint8_t> taken();
    int64_t now(); // this output's time, in nanoseconds
    Format format();
    uint32_t period(); // frames asked for at once: 10 ms
    bool running();
    uint32_t opened(); // how many streams so far

private:
    int64_t time() const;

    std::mutex mutex_; // its own, not the core's counted one: waiting for the output is the render thread's one wait
    std::condition_variable wanted_, given_;
    std::vector<uint8_t> bytes_;
    Format format_;
    uint32_t due_ = 0, opened_ = 0;
    int64_t begun_ = 0, passed_ = 0; // the time this stream began, and the frames that have passed since
    bool running_ = false, woken_ = false;
};

} // namespace srpss_audio
