#pragma once

#include <algorithm>
#include <thread>
#include <vector>

#include "../base/format.h"
#include "bell.h"
#include "output.h"
#include "take.h"

namespace srpss_audio {

// The level of the sound around a play or pause: a straight line from one level to the other.
struct Fade {
    double from = 0, to = 0;
    int64_t begins = 0, frames = 0;

    double level(int64_t frame) const
    {
        if (frame >= begins + frames)
            return to;
        return frame <= begins ? from : from + (to - from) * double(frame - begins) / double(frames);
    }
};

// What everyone computes the present from: `frame` is heard at `heard`, from then on at `rate`, up to `until`, where the
// sound stands. Standing means silence. Written with every period.
struct Clock {
    uint32_t stream = 0; // which opening of the output
    uint32_t rate = 0;
    int64_t frame = 0;
    int64_t heard = 0;   // the output's time in nanoseconds
    int64_t until = 0;
    Fade fade;

    int64_t at(int64_t time) const
    {
        const int64_t passed = time - heard, whole = passed / 1000000000, rest = passed % 1000000000;
        const int64_t now = frame + whole * rate + (rest * int64_t(rate) + 500000000) / 1000000000;
        return now < until ? now : until;
    }
    double level(int64_t time) const
    {
        const int64_t now = at(time);
        return now >= until ? 0.0 : fade.level(now);
    }
};

enum class Want : uint8_t { Stand, Play, Halt };

// The thread that feeds the output. It takes finished frames, fades around play and pause, and writes the clock. It never
// takes memory or a lock, reads no file and waits for nothing but its output: everything it shares is an atomic.
class Render {
public:
    Render(Output &output, Bell &mixer, Bell &control);
    ~Render() { end(); }
    void end(); // the thread returns, wherever it is. After that nobody reads a take

    // The control thread's side. The first three are allowed only while the thread is parked: then it touches nothing.
    bool parked() const { return !streaming_.load(); }
    void clear(); // forgets every take and counts from 0 again
    void start(const Format &given, uint32_t stream);
    void want(Want wish); // Halt: fade out, then park
    bool idle() const { return idle_.load(); } // it has stood for three seconds
    uint32_t over() const { return over_.load(); } // the plan whose take was heard to its end

    // The mixer's side. A take that was offered before and not yet seen comes back.
    Take *offer(Take *take) { return offered_.exchange(take); }
    int64_t position() const { return position_.load(); } // the next frame to be given to the output
    bool still() const { return still_.load(); }

    Clock clock() const { return clock_.read(); }
    uint64_t late() const { return late_.load(); } // frames of silence because the mixer was too late

    bool quiet() const
    {
        if (parked())
            return bell_.quiet();
        return answered_.load() == asked_.load() && !(want_.load() == Want::Halt && still_.load()); // it parks at once
    }
    uint64_t wakes() const { return bell_.wakes() + periods_.load(); }
    uint32_t rings() const { return bell_.now() + asked_.load(); }

private:
    static constexpr uint32_t kMost = 4096; // frames in one go

    void run();
    void period();
    void claim(int64_t position);
    void refuse(Take *take);
    void begin(Take *take, int64_t position);
    void aim(double level, int64_t position);
    // Where the sound will stand as far as it is known: at the end of a fade to silence or at the end of the last track.
    int64_t silentFrom() const { return fade_.to == 0.0 ? fade_.begins + fade_.frames : kNever; }
    int64_t stop(const Take *take) const { return std::min(silentFrom(), take ? take->ends.load() : 0); }
    void convert(uint32_t frames);

    Output &output_;
    Bell &mixer_;
    Bell &control_;
    Bell bell_;

    // The render thread's own. While it is parked, the control thread's.
    Format format_;
    std::vector<double> work_;
    std::vector<uint8_t> bytes_;
    Take *playing_ = nullptr, *coming_ = nullptr;
    Fade fade_;
    uint32_t stream_ = 0;
    int64_t delivered_ = 0, stood_ = 0;
    bool standing_ = true;

    std::atomic<Take *> offered_ { nullptr };
    std::atomic<int64_t> position_ { 0 };
    std::atomic<Want> want_ { Want::Stand };
    std::atomic<uint32_t> asked_ { 0 }, answered_ { 0 }, over_ { 0 };
    std::atomic<uint64_t> late_ { 0 }, periods_ { 0 };
    std::atomic<bool> streaming_ { false }, still_ { true }, idle_ { false }, quit_ { false };
    Latest<Clock> clock_;

    std::thread thread_;
};

} // namespace srpss_audio
