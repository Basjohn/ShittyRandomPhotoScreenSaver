#pragma once

#include <cmath>
#include <cstdint>

namespace srpss_audio {

// The player's volume. It follows the user's hand within a few hundredths of a second, frame by frame and without a
// corner: three times a gentle slowing down of 5 ms, so moving it adds nothing anyone could hear. At rest it is exactly
// what was asked for.
class Volume {
public:
    void rate(uint32_t frames) { share_ = 1.0 - std::exp(-1.0 / (0.005 * frames)); }
    void jump(double level) { first_ = second_ = third_ = level; } // where nothing is heard
    bool rests(double wanted) const { return first_ == wanted && second_ == wanted && third_ == wanted; }

    double next(double wanted) // the level of the next frame
    {
        first_ += share_ * (wanted - first_);
        second_ += share_ * (first_ - second_);
        third_ += share_ * (second_ - third_);
        const auto there = [wanted](double level) { return std::abs(level - wanted) < 1e-9; }; // -180 dB
        if (there(third_) && there(second_) && there(first_))
            jump(wanted);
        return third_;
    }

private:
    double first_ = 1.0, second_ = 1.0, third_ = 1.0, share_ = 1.0;
};

} // namespace srpss_audio
