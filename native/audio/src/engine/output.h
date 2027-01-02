#pragma once

#include <condition_variable>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "../base/format.h"
#include "../base/reason.h"
#include "device_table.h"

namespace srpss_audio {

class Bell;

// Frame `frame` of a stream is heard at `time`, and from there on `pace` frames a second. The time is the computer's steady
// clock in nanoseconds. A pace of 0: nothing moves.
struct Moment {
    int64_t frame = 0;
    int64_t time = 0;
    double pace = 0.0;
    double lasting = 0.0; // the pace without what is just being caught up: for whoever computes from this for longer
};

struct Endpoint {
    std::string id;   // the system's own
    std::string name; // what the user calls it
    bool raw = false; // it offers sound past the system's effects

    bool operator==(const Endpoint &) const = default;
};

// A stream before it is opened, and what has become of it: on which device, and what it takes. Both are said together, so that
// nobody asks twice which device it is and plans for one what goes to another.
struct Planned {
    std::string device; // the system's name of it. Empty: there is none
    Format format;
};

// The output as the user sees it.
struct OutputState {
    std::string device, name; // the one in use, or the one that would be used
    bool alone = false;       // it is ours alone
    bool raw = false;         // its sound goes past the system's effects
    std::string effects;      // why it cannot. Empty: it can
    std::string naming;       // why the system does not show who plays there. Empty: it does, or nothing has played yet
    bool ready = false;       // it is there
    Reason trouble;           // why the last stream ended by itself or could not begin
    uint64_t gaps = 0;        // how often a device ran out of sound because the computer was too busy to bring more
    int64_t delay = 0;        // from the render thread to the ear, in nanoseconds
    std::vector<Endpoint> devices; // all that are there
};

// Where the finished sound goes. wait(), give(), heard(), enter() and leave() are the render thread's, wake(), now() and
// state() anyone's, and everything else is the control thread's.
class Output {
public:
    // What wait() says when this stream will never take sound again. next() knows more.
    static constexpr uint32_t kOver = UINT32_MAX;
    enum class Step : uint8_t {
        Stay,
        Again, // the stream is over, or the sound belongs somewhere else: open once more and go on where it was
        Pause  // the sound stops here until the user says otherwise
    };

    virtual ~Output() = default;
    // What a stream for sound like this would most likely be. Opens nothing: the last word is open()'s.
    virtual Planned likely(const Format &track) = 0;
    // Begins a new stream at frame 0. `given` is where it is and what it really takes, which may be another device than was planned
    // for: the system has changed its mind meanwhile.
    virtual Reason open(const Format &track, Planned &given) = 0;
    virtual void start() = 0;
    virtual void stop() = 0;
    virtual void close() = 0;
    // Waits until frames are wanted and says how many, at most most(). 0: only woken.
    virtual uint32_t wait() = 0;
    virtual void give(const void *frames, uint32_t count) = 0;
    // What is heard when. `given` is how many frames of this stream have been given.
    virtual Moment heard(int64_t given) = 0;
    virtual void wake() = 0;
    virtual int64_t now() = 0; // on the clock of Moment::time

    // What an output without a device need not think of.
    virtual uint32_t most() { return 4096; }  // the most frames wait() asks for
    virtual uint32_t held() { return 0; }     // the most frames that are given and not yet heard
    virtual double loudest() { return 1.0; }  // everything is made this much quieter
    virtual double firstVolume() { return 1.0; } // the player's, until its user says otherwise
    // The stream is ours alone; while none is open, the next one. open() gives a stream like that or none.
    virtual bool alone() { return false; }
    virtual void enter() { }                  // the render thread begins to feed a stream
    virtual void leave() { }
    virtual void listen(Bell *) { }           // is rung when the devices change
    virtual void look() { }                   // brings state() up to date then
    virtual Step next(Reason &) { return Step::Stay; }
    // Where the user wants the sound to go; empty: wherever the system plays.
    virtual Reason route(const std::string &device) = 0;
    // What holds for each device, in place of all that was said before. It opens nothing, and interrupts only what changes for the
    // device in use.
    virtual void devices(std::shared_ptr<const DeviceTable> table) = 0;
    virtual std::string device() = 0; // the one in use, or the one that would be used, as of the last look() or likely()
    virtual OutputState state() = 0;
};

// The output for everything but the finished player: it keeps what it is given and touches no device. Its clock stands
// still until the test moves it. It is one device that is always there, so whatever holds for a device can be tried on it.
class MemoryOutput final : public Output {
public:
    // With a format it is like a shared device, whose stream is the same for every track. Without one it takes them all.
    // `alone`: a device that has one format can be ours alone, too. One that takes all of them always is.
    // `mayAlone`: it may be wished for alone.
    explicit MemoryOutput(const Format &fixed = {}, bool alone = false, bool mayAlone = false)
        : fixed_(fixed), alone_(alone || !fixed.rate), mayAlone_(mayAlone) { }

    static constexpr const char *kDevice = "memory";

    Planned likely(const Format &wish) override { return { kDevice, fixed_.rate ? fixed_ : wish }; }
    Reason open(const Format &wish, Planned &given) override;
    void start() override;
    void stop() override;
    void close() override;
    uint32_t wait() override;
    void give(const void *frames, uint32_t count) override;
    Moment heard(int64_t given) override;
    void wake() override;
    int64_t now() override;
    bool alone() override;
    Reason route(const std::string &device) override;
    void devices(std::shared_ptr<const DeviceTable> table) override;
    std::string device() override { return kDevice; }
    OutputState state() override;

    // The test's side. Moves the clock on by `frames` and returns when the render thread has delivered them all; while
    // the output is stopped, time passes and nothing is wanted.
    void advance(uint32_t frames);
    // Everything given since the last call, in format().
    std::vector<uint8_t> taken();
    Format format();
    uint32_t period(); // frames asked for at once: 10 ms
    bool running();
    uint32_t opened(); // how many streams so far

private:
    int64_t time() const;

    const Format fixed_;
    const bool alone_, mayAlone_;
    std::mutex mutex_; // its own, not the core's counted one: waiting for the output is the render thread's one wait
    std::condition_variable wanted_, given_;
    std::vector<uint8_t> bytes_;
    Format format_;
    uint32_t due_ = 0, opened_ = 0;
    int64_t begun_ = 0, passed_ = 0; // the time this stream began, and the frames that have passed since
    bool running_ = false, woken_ = false;
    DeviceRow row_ {}; // what holds for it
};

} // namespace srpss_audio
