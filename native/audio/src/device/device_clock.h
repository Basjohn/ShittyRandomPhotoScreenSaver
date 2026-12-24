#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "../engine/output.h"
#include "device.h"

namespace srpss_audio {

// Makes one even line of a device's reports about what is heard. The reports jitter by milliseconds, and no device's
// second is quite the computer's. A small control loop turns the line's pace a little, so that it never jumps, never runs
// backwards and still stays with the device for hours.
class DeviceClock {
public:
    void begin(uint32_t rate)
    {
        *this = DeviceClock();
        rate_ = rate;
    }

    // `now` is the present on the reports' clock.
    void report(const Heard &heard, int64_t now)
    {
        if (heard.frame <= 0)
            return; // it has not begun
        const double behind = (double(heard.frame) - at(heard.time)) / rate_; // seconds the line is behind the device
        if (!follows_ || std::abs(behind) > kJump) {
            follows_ = behind >= 0.0;
            if (follows_) {
                frame_ = double(heard.frame); // the beginning, or a jump ahead
                time_ = heard.time;
                pace_ = rate_ * (1.0 + drift_);
            } else {
                frame_ = at(now); // the device has stood: the line stands too until the device is there again
                time_ = now;
                pace_ = 0.0;
            }
        } else {
            const double passed = std::clamp(double(heard.time - last_) * 1e-9, 0.0, 0.1);
            drift_ = std::clamp(drift_ + behind * passed * kHabit, -kMostDrift, kMostDrift);
            frame_ = at(now);
            time_ = now;
            pace_ = rate_ * (1.0 + drift_ + std::clamp(behind * kPull, -kMostPull, kMostPull));
        }
        last_ = heard.time;
    }

    // Before the first report: frame -1, and it stands.
    Moment moment() const
    {
        const double whole = std::floor(frame_);
        const bool runs = pace_ > 0.0;
        return { int64_t(whole), runs ? time_ - std::llround((frame_ - whole) / pace_ * 1e9) : time_, pace_,
                 runs ? rate_ * (1.0 + drift_) : 0.0 };
    }

private:
    static constexpr double kJump = 0.03;      // seconds: more than jitter
    static constexpr double kPull = 1.0;       // of a difference is taken back in a second
    static constexpr double kHabit = 0.25;     // how fast a lasting difference becomes the device's own pace
    static constexpr double kMostPull = 0.01;  // nobody sees a picture that runs a hundredth faster
    static constexpr double kMostDrift = 0.002;

    double at(int64_t time) const { return frame_ + double(time - time_) * 1e-9 * pace_; }

    double rate_ = 0.0, frame_ = -1.0, pace_ = 0.0, drift_ = 0.0;
    int64_t time_ = 0, last_ = 0;
    bool follows_ = false;
};

} // namespace srpss_audio
