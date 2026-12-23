#include "voice.h"

#include <algorithm>

#include "take.h"

namespace srpss_audio {

namespace {

uint8_t depthOf(const Format &format)
{
    switch (format.type) {
    case SampleType::S16:
    case SampleType::S32: return uint8_t(format.bits);
    case SampleType::F32: return kSingle;
    case SampleType::F64: break;
    }
    return kDouble;
}

} // namespace

Voice::Voice(std::shared_ptr<Deck> deck, const Format &stream, std::shared_ptr<const RateFilter> filter)
    : deck_(std::move(deck)), map_(deck_->format(), stream), channels_(stream.channels),
      depth_(!filter && map_.moves() ? depthOf(deck_->format()) : kAltered)
{
    if (!map_.nothing())
        taken_.resize(size_t(Resampler::kMostFed) * deck_->format().channels);
    if (filter) {
        up_ = filter->up;
        down_ = filter->down;
        resampler_ = std::make_unique<Resampler>(std::move(filter), channels_);
        fed_.resize(size_t(Resampler::kMostFed) * channels_);
    }
}

void Voice::begin(int64_t frame, bool seek)
{
    const int64_t before = resampler_ ? std::min(resampler_->reach(), frame) : 0;
    if (seek)
        deck_->seek(frame - before);
    if (resampler_)
        resampler_->begin(before);
    begins_ = frame;
    made_ = 0;
}

int64_t Voice::waiting(bool &all)
{
    const int64_t held = deck_->waiting(all);
    return resampler_ ? resampler_->ready(held, all) : held;
}

int64_t Voice::mix(double *to, int64_t wanted)
{
    int64_t done = resampler_ ? 0 : take(to, wanted);
    while (resampler_ && done < wanted) {
        if (const int64_t made = resampler_->make(to + size_t(done) * channels_, wanted - done); made > 0) {
            done += made;
        } else if (resampler_->finished()) {
            break;
        } else if (const int64_t got = take(fed_.data(), Resampler::kMostFed); got > 0) {
            resampler_->feed(fed_.data(), got);
        } else {
            bool all = false;
            if (deck_->waiting(all) > 0 || !all)
                break; // more has come just now, or will
            resampler_->finish();
        }
    }
    made_ += done;
    return done;
}

// The deck's frames, for the stream's speakers.
int64_t Voice::take(double *to, int64_t wanted)
{
    if (map_.nothing())
        return deck_->mix(to, wanted);
    const int64_t got = deck_->mix(taken_.data(), std::min(wanted, Resampler::kMostFed));
    map_.apply(taken_.data(), to, got);
    return got;
}

int64_t Voice::place() const { return begins_ + made_ * down_ / up_; }

} // namespace srpss_audio
