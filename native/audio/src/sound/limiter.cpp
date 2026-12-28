#include "limiter.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace srpss_audio {

namespace {

constexpr int64_t kOne = int64_t(1) << 40;     // a level of 1
constexpr double kCeiling = 1.0 - 0x1p-13;     // where a value goes that was too high: dither still fits above it
// So high, at a frequency of 0.43 of the rate, its filter reads a tone that is at full scale (0.065 dB, computed from its
// weights). Up to here it is not believed: a song that stays within full scale is not touched.
constexpr double kReadsHigh = 1.0076;
constexpr double kAheadSeconds = 0.005;
constexpr double kQuickSeconds = 0.04; // behind a single peak the level comes back so soon
constexpr double kSlowSeconds = 0.4;   // and so soon where the sound has been too loud for a while
constexpr double kChargeSeconds = 0.1; // that is what counts as a while
constexpr double kBeyond = 0.02;       // it aims a little beyond its goal, so it gets there

double share(double seconds, uint32_t rate) { return 1.0 - std::exp(-1.0 / (seconds * rate)); }

TruePeak begun(uint32_t rate, uint32_t channels)
{
    TruePeak peak;
    peak.begin(rate, channels);
    return peak;
}

} // namespace

Limiter::Limiter(uint32_t rate, uint32_t channels)
    : rate_(rate), channels_(channels), between_(begun(rate, channels)), late_(between_.ahead()),
      ahead_(std::max(int64_t(kAheadSeconds * rate), 2 * late_)),
      quickShare_(share(kQuickSeconds, rate)),
      slowShare_(share(kSlowSeconds, rate)), chargeShare_(share(kChargeSeconds, rate)),
      line_(size_t(ahead_ + kMostFed) * channels), tops_(size_t(late_ + kMostFed)), exact_(tops_.size()),
      gaps_(size_t(kMostFed)), bounds_(size_t(ahead_ - late_) + 2)
{
    // Together they reach over as many frames as the least level does. So no mean lies above what a frame may have.
    const int64_t turn = ahead_ - late_;
    means_[0].past.resize(size_t(turn / 2) + 1);
    means_[1].past.resize(size_t(turn - turn / 2) + 1);
    begin();
}

void Limiter::begin()
{
    std::fill(line_.begin(), line_.end(), 0.0);
    std::fill(tops_.begin(), tops_.end(), 0.0);
    std::fill(exact_.begin(), exact_.end(), uint8_t(0));
    between_.begin(rate_, channels_);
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

// The least of the last levels: of all the time there is to turn down.
int64_t Limiter::least(int64_t level)
{
    while (last_ != first_ && bounds_[(last_ - 1) % bounds_.size()].level >= level)
        --last_;
    bounds_[last_++ % bounds_.size()] = { fed_, level };
    if (bounds_[first_ % bounds_.size()].frame < fed_ - (ahead_ - late_))
        ++first_;
    ++fed_;
    return bounds_[first_ % bounds_.size()].level;
}

// The next frame of tops_ goes so high, with what lies behind it. Gives the level of the one that comes out.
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

void Limiter::pass(double *frames, int64_t count, const uint8_t *exact, uint8_t *changed, Levels *after)
{
    const size_t kept = size_t(ahead_) * channels_, come = size_t(count) * channels_;
    std::memcpy(line_.data() + kept, frames, come * sizeof(double));
    const auto late = size_t(late_);
    for (size_t i = 0; i < size_t(count); ++i) {
        double highest = 0.0;
        for (uint32_t c = 0; c < channels_; ++c)
            highest = std::max(highest, std::abs(frames[i * channels_ + c]));
        tops_[late + i] = highest;
        exact_[late + i] = exact && exact[i];
    }
    between_.feed(frames, count, gaps_.data(), kReadsHigh);
    double most = 0.0; // of those frames whose turn it is, and of what lies behind each
    for (size_t i = 0; i < size_t(count); ++i) {
        if (gaps_[i] > kReadsHigh && !exact_[i] && !exact_[i + 1])
            tops_[i] = std::max(tops_[i], double(gaps_[i]));
        most = std::max(most, tops_[i]);
    }
    if (most <= 1.0 && calm_ >= ahead_ + 2) { // nothing to do, and nothing left of what was done
        std::memcpy(frames, line_.data(), come * sizeof(double));
        std::fill_n(changed, count, uint8_t(0));
        if (after)
            std::fill_n(after, count, Levels {});
    } else {
        for (int64_t i = 0; i < count; ++i) {
            const double *out = line_.data() + size_t(i) * channels_;
            const int64_t now = levelOf(tops_[size_t(i)]);
            changed[i] = now != kOne;
            if (after)
                after[i] = now_;
            for (uint32_t c = 0; c < channels_; ++c)
                *frames++ = now != kOne ? out[c] * (double(now) / double(kOne)) : out[c];
        }
    }
    std::memmove(line_.data(), line_.data() + come, kept * sizeof(double));
    std::copy_n(tops_.begin() + count, late, tops_.begin());
    std::copy_n(exact_.begin() + count, late, exact_.begin());
}

} // namespace srpss_audio
