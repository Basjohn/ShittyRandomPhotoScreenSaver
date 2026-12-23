#include "limiter.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace srpss_audio {

namespace {

constexpr int64_t kOne = int64_t(1) << 40;     // a level of 1
constexpr double kCeiling = 1.0 - 0x1p-13;     // where a sample goes that was too high: dither still fits above it
constexpr double kAheadSeconds = 0.005;
constexpr double kQuickSeconds = 0.04; // behind a single peak the level comes back so soon
constexpr double kSlowSeconds = 0.4;   // and so soon where the sound has been too loud for a while
constexpr double kChargeSeconds = 0.1; // that is what counts as a while
constexpr double kBeyond = 0.02;       // it aims a little beyond its goal, so it gets there

double share(double seconds, uint32_t rate) { return 1.0 - std::exp(-1.0 / (seconds * rate)); }

} // namespace

Limiter::Limiter(uint32_t rate, uint32_t channels)
    : channels_(channels), ahead_(int64_t(kAheadSeconds * rate)), quickShare_(share(kQuickSeconds, rate)),
      slowShare_(share(kSlowSeconds, rate)), chargeShare_(share(kChargeSeconds, rate)),
      line_(size_t(ahead_ + kMostFed) * channels), bounds_(size_t(ahead_) + 2)
{
    // Together they reach over ahead_ + 1 frames, as the least level does. So no mean lies above what a frame may have.
    means_[0].past.resize(size_t(ahead_ / 2) + 1);
    means_[1].past.resize(size_t(ahead_ - ahead_ / 2) + 1);
    begin();
}

void Limiter::begin()
{
    std::fill(line_.begin(), line_.end(), 0.0);
    first_ = last_ = 0;
    fed_ = 0;
    now_ = {};
    for (Mean &mean : means_) {
        std::fill(mean.past.begin(), mean.past.end(), kOne);
        mean.sum = int64_t(mean.past.size()) * kOne;
    }
    calm_ = ahead_ + 2;
}

int64_t Limiter::Mean::next(int64_t level)
{
    sum += level - past[at];
    past[at] = level;
    at = at + 1 == past.size() ? 0 : at + 1;
    return sum / int64_t(past.size());
}

// The least of the last ahead_ + 1 levels.
int64_t Limiter::least(int64_t level)
{
    while (last_ != first_ && bounds_[(last_ - 1) % bounds_.size()].level >= level)
        --last_;
    bounds_[last_++ % bounds_.size()] = { fed_, level };
    if (bounds_[first_ % bounds_.size()].frame < fed_ - ahead_)
        ++first_;
    ++fed_;
    return bounds_[first_ % bounds_.size()].level;
}

// The next frame that comes in has this highest sample. Gives the level of the one that comes out.
int64_t Limiter::levelOf(double highest)
{
    const int64_t bound = least(highest > 1.0 ? int64_t(kCeiling / highest * double(kOne)) : kOne);
    const double most = double(bound) / double(kOne);
    auto &[quick, slow] = now_;
    if (most < slow)
        slow -= (slow - most) * chargeShare_;
    slow = std::min(1.0, slow + (1.0 + kBeyond - slow) * slowShare_);
    quick = std::min({ most, slow, quick + (slow + kBeyond - quick) * quickShare_ });
    calm_ = quick == 1.0 ? calm_ + 1 : 0;
    int64_t level = int64_t(quick * double(kOne));
    for (Mean &mean : means_)
        level = mean.next(level);
    return level;
}

void Limiter::resume(const Levels &then)
{
    now_ = then;
    calm_ = 0;
}

void Limiter::pass(double *frames, int64_t count, uint8_t *changed, Levels *after)
{
    const size_t kept = size_t(ahead_) * channels_, come = size_t(count) * channels_;
    std::memcpy(line_.data() + kept, frames, come * sizeof(double));
    double most = 0.0;
    for (size_t i = 0; i < come; ++i)
        most = std::max(most, std::abs(frames[i]));
    if (most <= 1.0 && calm_ >= ahead_ + 2) { // nothing to do, and nothing left of what was done
        std::memcpy(frames, line_.data(), come * sizeof(double));
        std::fill_n(changed, count, uint8_t(0));
        if (after)
            std::fill_n(after, count, Levels {});
    } else {
        for (int64_t i = 0; i < count; ++i) {
            const double *in = line_.data() + kept + size_t(i) * channels_, *out = line_.data() + size_t(i) * channels_;
            double highest = 0.0;
            for (uint32_t c = 0; c < channels_; ++c)
                highest = std::max(highest, std::abs(in[c]));
            const int64_t now = levelOf(highest);
            changed[i] = now != kOne;
            if (after)
                after[i] = now_;
            for (uint32_t c = 0; c < channels_; ++c)
                *frames++ = now != kOne ? out[c] * (double(now) / double(kOne)) : out[c];
        }
    }
    std::memmove(line_.data(), line_.data() + come, kept * sizeof(double));
}

} // namespace srpss_audio
