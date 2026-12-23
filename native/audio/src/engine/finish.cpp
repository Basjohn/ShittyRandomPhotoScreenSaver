#include "finish.h"

#include <algorithm>

namespace srpss_audio {

namespace {
constexpr int64_t kStep = Limiter::kMostFed;
} // namespace

Finish::Finish(const Format &stream, int64_t ahead)
    : stream_(stream), room_(ahead + stream.rate / 5 + 2 * kStep), limiter_(stream.rate, stream.channels),
      kept_(size_t(room_) * stream.channels), depths_(size_t(room_)), levels_(size_t(room_)),
      work_(size_t(kStep) * stream.channels), changed_(size_t(kStep))
{
}

void Finish::begin(std::vector<Cue> row, int64_t frame)
{
    reel_ = std::make_unique<Reel>(std::move(row), frame, stream_);
    held_ = fed_ = place_ = 0;
    anew_ = false;
    limiter_.begin();
}

bool Finish::change(std::vector<Cue> row)
{
    anew_ = reel_->change(std::move(row)) || anew_;
    return anew_;
}

void Finish::back(int64_t place)
{
    if (anew_) {
        held_ = std::min(held_, place);
        reel_->back(held_);
        anew_ = false;
    }
    place_ = place;
    const int64_t from = std::min({ place, held_, fed_ });
    fed_ = std::max<int64_t>(from - limiter_.ahead() - 1, 0);
    limiter_.begin();
    while (fed_ < from)
        feed(from - fed_, false);
    if (from > 0)
        limiter_.resume(levels_[size_t((from - 1) % room_)]);
}

// Brings the reel's sound up to the frame `until`, or as far as it goes.
void Finish::pull(int64_t until)
{
    while (held_ < until) {
        const int64_t at = held_ % room_;
        const Reel::Piece piece = reel_->mix(kept_.data() + size_t(at) * stream_.channels, std::min({ until - held_, room_ - at, kStep }));
        if (piece.frames == 0)
            return;
        std::fill_n(depths_.data() + at, piece.frames, piece.depth);
        held_ += piece.frames;
    }
}

// The next frames go into the limiter, and work_ has those that come out. Behind the end of all there is silence.
int64_t Finish::feed(int64_t most, bool first)
{
    const int64_t at = fed_ % room_;
    int64_t count = std::min({ most, kStep, room_ - at });
    if (fed_ < held_) {
        count = std::min(count, held_ - fed_);
        std::copy_n(kept_.data() + size_t(at) * stream_.channels, size_t(count) * stream_.channels, work_.data());
    } else {
        std::fill_n(work_.data(), size_t(count) * stream_.channels, 0.0);
    }
    limiter_.pass(work_.data(), count, changed_.data(), first ? levels_.data() + at : nullptr);
    fed_ += count;
    return count;
}

Finish::Piece Finish::mix(double *to, uint8_t *depths, int64_t wanted)
{
    const int64_t ahead = limiter_.ahead();
    pull(place_ + wanted + ahead);
    // Before the end of all, nobody knows yet what comes behind the last frames.
    const int64_t there = std::min(wanted, (reel_->over() ? held_ : held_ - ahead) - place_);
    if (there <= 0)
        return {};
    Piece piece;
    piece.place = place_;
    piece.name = reel_->nameOf(place_);
    piece.frames = std::min(there, piece.name.until - place_);
    for (const int64_t until = place_ + piece.frames + ahead; fed_ < until;) {
        const int64_t count = feed(until - fed_, true);
        const int64_t early = std::clamp<int64_t>(place_ - (fed_ - count - ahead), 0, count); // not wanted any more
        to = std::copy_n(work_.data() + size_t(early) * stream_.channels, size_t(count - early) * stream_.channels, to);
        for (int64_t i = early; i < count; ++i, ++place_) {
            const bool changed = changed_[size_t(i)] != 0;
            *depths++ = changed ? kAltered : depths_[size_t(place_ % room_)];
            piece.limited += changed ? 1 : 0;
        }
    }
    return piece;
}

bool Finish::enough(int64_t wanted)
{
    const int64_t missing = place_ + wanted + limiter_.ahead() - held_;
    return missing <= 0 || reel_->enough(missing);
}

} // namespace srpss_audio
