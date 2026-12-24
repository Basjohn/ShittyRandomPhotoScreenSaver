#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace srpss_audio {

// The player's volume. It follows the user's hand within a few hundredths of a second, frame by frame and without a
// corner: three times a gentle slowing down of 5 ms, so moving it adds nothing anyone could hear. At rest it is exactly
// what was asked for. Upwards it takes its time, whoever asks for it and however fast: it grows by 20 dB a second at most,
// and out of silence from -60 dB on. While nothing is heard that time passes as well. Muting is something else: what was
// muted comes back at once, as loud as it would be by then.
class Volume {
public:
    void rate(uint32_t frames)
    {
        share_ = 1.0 - std::exp(-1.0 / (0.005 * frames));
        rise_ = rising(1.0 / frames);
    }
    void first(double level) { risen_ = level; } // it need not rise to this one
    // So many seconds in which nothing is heard. `silent`: what follows begins out of silence.
    void rest(double wanted, double seconds, bool silent)
    {
        rise(wanted, rising(seconds));
        settle(silent ? 0.0 : risen_);
    }
    bool rests(double wanted) const
    {
        return risen_ == wanted && first_ == wanted && second_ == wanted && third_ == wanted;
    }

    double next(double wanted, bool muted) // the level of the next frame
    {
        rise(wanted, rise_);
        const double to = muted ? 0.0 : risen_;
        first_ += share_ * (to - first_);
        second_ += share_ * (first_ - second_);
        third_ += share_ * (second_ - third_);
        const auto there = [to](double level) { return std::abs(level - to) < 1e-9; }; // -180 dB
        if (there(third_) && there(second_) && there(first_))
            settle(to);
        return third_;
    }

private:
    static constexpr double kRise = 20.0;   // dB a second
    static constexpr double kLeast = 0.001; // -60 dB

    static double rising(double seconds) { return std::pow(10.0, kRise / 20.0 * seconds); }
    void rise(double wanted, double by) { risen_ = std::min(wanted, std::max(risen_, kLeast) * by); }
    void settle(double level) { first_ = second_ = third_ = level; }

    double risen_ = 1.0; // how loud it may be by now
    double first_ = 1.0, second_ = 1.0, third_ = 1.0, share_ = 1.0, rise_ = 1.0;
};

} // namespace srpss_audio
