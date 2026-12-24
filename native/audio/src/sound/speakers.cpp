#include "speakers.h"

#include <algorithm>
#include <bit>

namespace srpss_audio {

namespace {

constexpr double kHalf = 0.70710678118654752440; // of the power
constexpr uint32_t kFront = FrontLeft | FrontRight;

// Where a speaker's sound goes instead: the first of these whose speakers are there.
struct Instead {
    uint32_t speaker;
    uint32_t others;
    double weight;
};
constexpr Instead kInstead[] = {
    { FrontLeft, FrontCenter, kHalf },
    { FrontRight, FrontCenter, kHalf },
    { FrontCenter, kFront, kHalf },
    { FrontLeftOfCenter, FrontLeft, 1.0 },
    { FrontLeftOfCenter, FrontCenter, kHalf },
    { FrontRightOfCenter, FrontRight, 1.0 },
    { FrontRightOfCenter, FrontCenter, kHalf },
    { BackLeft, SideLeft, 1.0 },
    { BackLeft, BackCenter, kHalf },
    { BackLeft, FrontLeft, kHalf },
    { BackLeft, FrontCenter, 0.5 },
    { BackRight, SideRight, 1.0 },
    { BackRight, BackCenter, kHalf },
    { BackRight, FrontRight, kHalf },
    { BackRight, FrontCenter, 0.5 },
    { SideLeft, BackLeft, 1.0 },
    { SideLeft, BackCenter, kHalf },
    { SideLeft, FrontLeft, kHalf },
    { SideLeft, FrontCenter, 0.5 },
    { SideRight, BackRight, 1.0 },
    { SideRight, BackCenter, kHalf },
    { SideRight, FrontRight, kHalf },
    { SideRight, FrontCenter, 0.5 },
    { BackCenter, BackLeft | BackRight, kHalf },
    { BackCenter, SideLeft | SideRight, kHalf },
    { BackCenter, kFront, 0.5 },
    { BackCenter, FrontCenter, 0.5 },
};

} // namespace

uint32_t arrangement(const Format &format)
{
    return uint32_t(std::popcount(format.layout)) == format.channels ? format.layout : usualLayout(format.channels);
}

SpeakerMap::SpeakerMap(const Format &from, const Format &to, uint32_t there)
    : from_(from.channels), to_(to.channels), weights_(size_t(from.channels) * to.channels)
{
    const uint32_t theirs = arrangement(from), all = arrangement(to), ours = all & there;
    nothing_ = from_ == to_ && ((theirs == all && ours == all) || !theirs || !all);
    own_ = theirs ? theirs != FrontCenter && (theirs & ~(kFront | LowFrequency)) : from_ > 2;
    toPair_ = ours == kFront;
    if (nothing_ || !theirs || !all) {
        for (uint32_t c = 0; c < std::min(from_, to_); ++c)
            weight(c, c) = 1.0;
        moves_ = from_ <= to_;
        return;
    }
    if (from_ == 1 && (ours & kFront) == kFront) {
        weight(0, 0) = weight(1, 0) = 1.0; // one channel is what a stereo song has twice when it sits in the middle
        return;
    }
    uint32_t channel = 0;
    for (uint32_t left = theirs; left; left &= left - 1)
        place(channel++, left & (~left + 1), theirs, all, ours);

    double most = 1.0;
    for (uint32_t t = 0; t < to_; ++t) {
        double sum = 0.0;
        for (uint32_t f = 0; f < from_; ++f) {
            const double is = weight(t, f);
            moves_ = moves_ && (is == 0.0 || (is == 1.0 && sum == 0.0));
            sum += is;
        }
        most = std::max(most, sum);
    }
    for (uint32_t f = 0; f < from_; ++f) {
        double sum = 0.0;
        for (uint32_t t = 0; t < to_; ++t)
            sum += weight(t, f);
        moves_ = moves_ && sum > 0.0;
    }
    quieter_ = most;
    for (double &value : weights_)
        value /= most;
}

// The sound of `channel`, made for `speaker`, onto our speakers.
void SpeakerMap::place(uint32_t channel, uint32_t speaker, uint32_t theirs, uint32_t all, uint32_t ours)
{
    const auto put = [this, channel, all](uint32_t speakers, double share) {
        for (uint32_t left = speakers; left; left &= left - 1)
            weight(uint32_t(std::popcount(all & ((left & (~left + 1)) - 1))), channel) += share;
    };
    if (ours & speaker)
        return put(speaker, 1.0);
    if (speaker == LowFrequency)
        return;
    for (const Instead &way : kInstead)
        if (way.speaker == speaker && (ours & way.others) == way.others) {
            // Two pairs that become one share its power.
            const bool shared = way.weight == 1.0 && (theirs & way.others);
            return put(way.others, shared ? kHalf : way.weight);
        }
    // A speaker above the listener, or an arrangement without a front.
    put((ours & kFront) == kFront ? kFront : ours & (~ours + 1), 0.5);
}

void SpeakerMap::apply(const double *from, double *to, int64_t frames) const
{
    for (int64_t i = 0; i < frames; ++i, from += from_) {
        const double *weight = weights_.data();
        for (uint32_t t = 0; t < to_; ++t) {
            double sum = 0.0;
            for (uint32_t f = 0; f < from_; ++f)
                sum += from[f] * *weight++;
            *to++ = sum;
        }
    }
}

} // namespace srpss_audio
