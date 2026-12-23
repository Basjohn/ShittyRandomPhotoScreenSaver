#include "lows.h"

#include <cstring>

namespace srpss_audio {

namespace {
constexpr double kDown = 100.0;   // dB: what the slow rate folds back lies so far below
constexpr double kForgotten = 13; // the natural logarithm of 113 dB, where the slow filter ends
constexpr double kEnough = 24.0;  // the slow rate, in frequencies of the crossover
} // namespace

Lows::Lows(double frequency, uint32_t rate)
{
    while (rate / double(2 * down_) >= kEnough * frequency)
        down_ *= 2;
    gather_.resize(size_t(kPieces * down_));
    lowPass(gather_.data(), uint32_t(gather_.size()), 1.0 / double(down_), 0.0, kDown);
    spread_.resize(size_t(kPieces * down_));
    for (int64_t i = 0; i < down_; ++i)
        lowPass(spread_.data() + size_t(i * kPieces), uint32_t(kPieces), 1.0, double(i) / double(down_), kDown);

    // 1 / (1 + (f / frequency)^4) as a row in time: a wave that falls to both sides.
    const double turn = std::sqrt(2.0) * kPi * frequency * double(down_) / rate;
    reach_ = int64_t(kForgotten / turn) | 1;
    fall_.assign(size_t(2 * reach_ + 2), 0.0); // the first one is there only to make them a multiple of four
    double sum = 0.0;
    for (int64_t i = -reach_; i <= reach_; ++i) {
        const double at = turn * double(std::abs(i));
        sum += fall_[size_t(reach_ + 1 + i)] = std::exp(-at) * (std::cos(at) + std::sin(at));
    }
    for (double &value : fall_)
        value /= sum;
}

void Lows::begin(Trail &trail, size_t most) const
{
    trail.sound.begin(size_t(ahead()) + most, most);
    trail.slow.begin(fall_.size(), 1);
    trail.lows.begin(size_t(kPieces), 1);
    trail.silent = memory();
}

void Lows::pass(Trail &trail, const double *in, double *out, double *lows, int64_t count, int64_t place) const
{
    const bool nothing = std::all_of(in, in + count, [](double value) { return value == 0.0; });
    if (nothing && trail.silent >= memory()) { // everything it remembers is nothing, too
        std::fill_n(out, count, 0.0);
        std::fill_n(lows, count, 0.0);
        return;
    }
    trail.silent = nothing ? trail.silent + count : 0;
    std::memcpy(trail.sound.more(size_t(count)), in, size_t(count) * sizeof(double));
    const double *const first = trail.sound.end() - count, *const then = first - ahead();
    for (int64_t i = 0; i < count; ++i) {
        const int64_t part = (place + i) % down_;
        if (part == 0) {
            trail.slow.add(dot(first + i - gather_.size() + 1, gather_.data(), gather_.size()));
            trail.lows.add(dot(trail.slow.end() - fall_.size(), fall_.data(), fall_.size()));
        }
        lows[i] = dot(trail.lows.end() - kPieces, spread_.data() + part * kPieces, size_t(kPieces));
    }
    std::memcpy(out, then, size_t(count) * sizeof(double));
}

} // namespace srpss_audio
