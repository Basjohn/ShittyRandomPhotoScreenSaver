#pragma once

#include <algorithm>
#include <cmath>
#include <thread>
#include <vector>

#include "../base/format.h"
#include "../sound/dither.h"
#include "../sound/volume.h"
#include "bell.h"
#include "output.h"
#include "take.h"

namespace srpss_audio {

// The level of the sound around a play or pause: a straight line from one level to the other.
struct Fade {
    double from = 0, to = 0;
    int64_t begins = 0, frames = 0;

    bool operator==(const Fade &) const = default;
    double level(int64_t frame) const
    {
        if (frame >= begins + frames)
            return to;
        return frame <= begins ? from : from + (to - from) * double(frame - begins) / double(frames);
    }
};

// What everyone computes the present from: `frame` is heard at `heard`, before and after it as many frames a second as
// `pace` says, from `since` on, where the sound began again, up to `until`, where it stands. Standing means silence.
// Written with every period.
struct Clock {
    uint32_t stream = 0; // which opening of the output
    uint32_t rate = 0;   // of the stream, as it is called
    double pace = 0.0;   // and as the device really runs, measured
    int64_t frame = 0;
    int64_t heard = 0;   // the output's time in nanoseconds
    int64_t since = 0;
    int64_t until = 0;
    Fade fade;
    double lasting = 0.0; // the pace in the long run. The other one also takes back what the clock was wrong by

    // The same for whoever computes from it for minutes, and not only until the next period.
    Clock kept() const
    {
        Clock one = *this;
        one.pace = lasting;
        return one;
    }
    int64_t at(int64_t time) const { return std::min(std::max(line(time), since), until); }
    double level(int64_t time) const
    {
        const int64_t now = line(time);
        return now < since || now >= until ? 0.0 : fade.level(now);
    }
    // Whether somebody who still computes from this one is wrong now that there is a newer: the sound begins, ends or fades
    // somewhere else, or its place is another one by more than 10 ms.
    bool misleads(const Clock &newer) const
    {
        if (stream != newer.stream || rate != newer.rate || since != newer.since || until != newer.until || fade != newer.fade
            || (pace > 0.0) != (newer.pace > 0.0))
            return true;
        return std::abs(line(newer.heard) - newer.frame) * 100 > int64_t(rate);
    }

private:
    int64_t line(int64_t time) const { return frame + int64_t(std::floor(double(time - heard) * pace * 1e-9 + 0.5)); }
};

enum class Want : uint8_t { Stand, Play, Halt };

// The thread that feeds the output. It takes finished frames, fades around play and pause, follows the volume, brings the
// numbers to the output's depth and writes the clock. It never takes memory or a lock, reads no file and waits for nothing
// but its output: everything it shares is an atomic.
class Render {
public:
    Render(Output &output, Bell &mixer, Bell &control);
    ~Render() { end(); }
    void end(); // the thread returns, wherever it is. After that nobody reads a take

    // The control thread's side. The first three are allowed only while the thread is parked: then it touches nothing. It
    // also parks by itself when its output takes no more; the clock then stands where the sound broke off.
    bool parked() const { return !streaming_.load(); }
    void clear(); // forgets every take and counts from 0 again
    void start(const Format &given, uint32_t stream);
    void want(Want wish); // Halt: fade out, let it be heard to its end, then park
    void first(double level); // the volume before anybody has asked for one. Before the first start
    bool idle() const { return idle_.load(); } // it has stood for three seconds
    uint32_t over() const { return over_.load(); } // the plan whose take the output has whole, if not yet the ear
    uint64_t last() const { return last_.load(); } // and the deck it ended with

    // Anyone's. The next period begins to follow them.
    void volume(double level); // 1 is full. Upwards it takes its time (Volume)
    double volume() const { return volume_.load(); }
    bool full() const { return volume_.load() * output_.loudest() == 1.0; } // the volume changes nothing
    // What is given is heard so many nanoseconds later than the output says. Only the clock goes by it, and no sound does.
    void later(int64_t by) { later_.store(by); }
    void mute(bool on) { muted_.store(on); }
    void pause(bool on) { paused_.store(on); } // on: it fades out and stands, even if Play is wanted

    // The mixer's side. A take that was offered before and not yet seen comes back.
    Take *offer(Take *take) { return offered_.exchange(take); }
    int64_t position() const { return position_.load(); } // the next frame to be given to the output
    bool still() const { return still_.load(); }

    Clock clock() const { return clock_.read(); }
    int64_t now() const { return output_.now(); } // the clock's time
    uint64_t late() const { return late_.load(); } // frames of silence because the mixer was too late
    bool pure() const { return pure_.load(); } // every number of the last sound was the file's own

    bool quiet() const
    {
        if (parked())
            return bell_.quiet();
        return answered_.load() == asked_.load() && !(want_.load() == Want::Halt && drained_.load()); // it parks at once
    }
    uint64_t wakes() const { return bell_.wakes() + periods_.load(); }
    uint32_t rings() const { return bell_.now() + asked_.load(); }

private:
    void run();
    void period();
    void park(uint32_t asked);
    void breakOff();
    void claim(int64_t position);
    void refuse(Take *take);
    void begin(Take *take, int64_t position);
    void aim(double level, int64_t position);
    // Where the sound will stand as far as it is known: at the end of a fade to silence or at the end of the last track.
    int64_t silentFrom() const { return fade_.to == 0.0 ? fade_.begins + fade_.frames : kNever; }
    int64_t stop(const Take *take) const { return std::min(silentFrom(), take ? take->ends.load() : 0); }
    void convert(uint32_t frames);
    bool holds(uint8_t depth) const;

    Output &output_;
    Bell &mixer_;
    Bell &control_;
    Bell bell_;

    // The render thread's own. While it is parked, the control thread's.
    Format format_;
    std::vector<double> work_;
    std::vector<uint8_t> dithered_; // for every frame in it: its numbers lie between two of the output's
    std::vector<uint8_t> bytes_;
    Volume level_;
    Dither dither_;
    Take *playing_ = nullptr, *coming_ = nullptr;
    Fade fade_;
    Clock told_;         // what the clock says, and which frame of the stream its `frame` was
    int64_t toldAt_ = 0;
    Clock known_;        // and what a host computes from since the control thread was rung for it last
    int64_t alike_ = 0;  // for so many frames pure() has not changed
    uint32_t stream_ = 0, most_ = 0;
    int64_t delivered_ = 0, stood_ = 0;
    int64_t parkedAt_ = 0;         // the output's time
    int64_t held_ = 0, owed_ = 0;  // frames the output holds back, and how many must follow until the last sound is heard
    bool standing_ = true;
    bool resumes_ = true;          // silence was given last

    std::atomic<Take *> offered_ { nullptr };
    std::atomic<int64_t> position_ { 0 };
    std::atomic<Want> want_ { Want::Stand };
    std::atomic<double> volume_ { 1.0 };
    std::atomic<int64_t> later_ { 0 };
    std::atomic<int64_t> raised_ { 0 }; // when somebody last asked for more, in the output's time
    std::atomic<uint32_t> asked_ { 0 }, answered_ { 0 }, over_ { 0 };
    std::atomic<uint64_t> late_ { 0 }, periods_ { 0 }, last_ { 0 };
    std::atomic<bool> streaming_ { false }, still_ { true }, drained_ { true }, idle_ { false }, pure_ { false }, muted_ { false },
        paused_ { false }, quit_ { false };
    Latest<Clock> clock_;

    std::thread thread_;
};

} // namespace srpss_audio
