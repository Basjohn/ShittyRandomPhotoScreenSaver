#include "finish.h"

#include <algorithm>

namespace srpss_audio {

namespace {
constexpr int64_t kStep = Limiter::kMostFed;
constexpr int64_t kNoted = kStep; // what is remembered is noted every so many frames
static_assert(kStep == Stage::kMostFed);

// The limiter, too, has to know for a while how loud a new treatment makes the sound.
int64_t leastWarmth(uint32_t rate) { return rate / 2; }
int64_t mostKept(uint32_t rate) { return int64_t((Equalizer::kMostWarmSeconds + 1.5 * Staging::kMostSeconds) * rate); }
} // namespace

Finish::Finish(const Format &stream, int64_t ahead)
    : stream_(stream), room_(mostKept(stream.rate) + kNoted + ahead + stream.rate / 5 + 2 * kStep),
      limiter_(stream.rate, stream.channels),
      kept_(size_t(room_) * stream.channels), seen_(kept_.size()), shares_(size_t(room_), 1.0), depths_(size_t(room_)),
      own_(size_t(room_)), levels_(size_t(room_)), work_(size_t(kStep) * stream.channels), changed_(size_t(kStep))
{
}

// So many frames must have been heard before a place, by everything but the limiter.
int64_t Finish::warmth() const
{
    return (treatment_.equalizer ? treatment_.equalizer->warmth() : 0) + (treatment_.staging ? treatment_.staging->memory() : 0);
}

void Finish::begin(std::vector<Cue> row, int64_t frame, Treatment treatment)
{
    treatment_ = std::move(treatment);
    reel_ = std::make_unique<Reel>(std::move(row), frame, stream_, warmth());
    held_ = 0;
    anew_ = false;
    place_ = reel_->begins();
    start(0);
}

// Everything behind the reel begins at this multiple of kNoted, with nothing before it.
void Finish::start(int64_t place)
{
    fed_ = place;
    ofEqualizer_ = treatment_.equalizer ? treatment_.equalizer->remembers(stream_.channels) : 0;
    memory_.assign(ofEqualizer_ + (treatment_.staging ? Staging::kRemembered : 0), 0.0);
    notes_.assign(memory_.size() * size_t(room_ / kNoted + 2), 0.0);
    stage_ = treatment_.staging ? std::make_unique<Stage>(treatment_.staging) : nullptr;
    limiter_.begin();
    cold_ = false;
}

double *Finish::noted(int64_t place)
{
    return notes_.data() + size_t(place / kNoted) * memory_.size() % notes_.size();
}

bool Finish::change(std::vector<Cue> row, Treatment treatment)
{
    cold_ = cold_ || treatment != treatment_;
    treatment_ = std::move(treatment);
    anew_ = reel_->change(std::move(row)) || anew_;
    return anew_ || cold_;
}

void Finish::warm(int64_t place)
{
    if (!cold_)
        return;
    const int64_t until = std::min(place, held_);
    const int64_t needed = std::max(warmth() + limiter_.ahead() + 1, leastWarmth(stream_.rate));
    start(std::max<int64_t>(until - needed, 0) / kNoted * kNoted);
    while (fed_ < until)
        feed(until - fed_, true);
}

void Finish::back(int64_t place)
{
    warm(place);
    if (anew_) {
        held_ = std::min(held_, place);
        reel_->back(held_);
        anew_ = false;
    }
    place_ = place;
    // What lies behind the limiter is known up to `from`, less what the stage before it looks ahead.
    const int64_t staged = treatment_.staging ? treatment_.staging->ahead() : 0, from = std::min({ place + staged, held_, fed_ });
    fed_ = std::max<int64_t>(from - limiter_.ahead() - 1, 0);
    if (treatment_.staging) {
        fed_ = std::max<int64_t>(fed_ - treatment_.staging->memory(), 0);
        stage_ = std::make_unique<Stage>(treatment_.staging);
    }
    if (!memory_.empty()) {
        fed_ = fed_ / kNoted * kNoted;
        std::copy_n(noted(fed_), memory_.size(), memory_.begin());
    }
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
        const Reel::Piece piece = reel_->mix(kept_.data() + size_t(at) * stream_.channels, shares_.data() + at,
                                             std::min({ until - held_, room_ - at, kStep }));
        if (piece.frames == 0)
            return;
        std::fill_n(depths_.data() + at, piece.frames, piece.depth);
        std::fill_n(own_.data() + at, piece.frames, uint8_t(piece.own));
        held_ += piece.frames;
    }
}

// The next frames go through everything, and work_ has those that come out. Behind the end of all there is silence.
int64_t Finish::feed(int64_t most, bool first)
{
    const int64_t at = fed_ % room_;
    int64_t count = std::min({ most, kStep, room_ - at });
    if (fed_ < held_) {
        count = std::min(count, held_ - fed_);
        std::copy_n(kept_.data() + size_t(at) * stream_.channels, size_t(count) * stream_.channels, work_.data());
    } else {
        std::fill_n(work_.data(), size_t(count) * stream_.channels, 0.0);
        std::fill_n(own_.data() + at, count, uint8_t(0));
    }
    if (!memory_.empty())
        count = std::min(count, kNoted - fed_ % kNoted);
    if (treatment_.equalizer)
        treatment_.equalizer->pass(memory_.data(), work_.data(), count, stream_.channels);
    // A frame that comes by here a second time brings the same numbers again.
    float *seen = seen_.data() + size_t(at) * stream_.channels;
    const double *from = work_.data();
    for (int64_t i = 0; i < count; ++i)
        for (uint32_t c = 0; c < stream_.channels; ++c)
            *seen++ = float(*from++ * shares_[size_t(at + i)]);
    if (stage_)
        stage_->pass(memory_.data() + ofEqualizer_, work_.data(), own_.data() + at, count, fed_);
    if (!memory_.empty() && (fed_ + count) % kNoted == 0)
        std::copy(memory_.begin(), memory_.end(), noted(fed_ + count));
    limiter_.pass(work_.data(), count, changed_.data(), first ? levels_.data() + at : nullptr);
    fed_ += count;
    return count;
}

Finish::Piece Finish::mix(double *to, uint8_t *depths, float *seen, int64_t wanted)
{
    const int64_t ahead = looks(), edge = limiter_.ahead();
    pull(place_ + wanted + ahead);
    // Before the end of all, nobody knows yet what comes behind the last frames.
    const int64_t there = std::min(wanted, (reel_->over() ? held_ : held_ - ahead) - place_);
    if (there <= 0)
        return {};
    Piece piece;
    piece.place = place_;
    piece.name = reel_->nameOf(place_);
    piece.frames = std::min(there, piece.name.until - place_);
    piece.quieter = treatment_.staging ? treatment_.staging->quieter() : 1.0;
    const bool rings = treatment_.equalizer || (treatment_.staging && !treatment_.staging->copies()), ends = rings && reel_->over();
    for (const int64_t until = place_ + piece.frames + ahead; fed_ < until;) {
        const int64_t count = feed(until - fed_, true);
        const int64_t early = std::clamp<int64_t>(place_ - (fed_ - count - ahead), 0, count); // not wanted any more
        const double *from = work_.data() + size_t(early) * stream_.channels;
        for (int64_t i = early; i < count; ++i, ++place_) {
            const bool changed = changed_[size_t(i)] != 0;
            const size_t at = size_t(place_ % room_);
            *depths++ = changed || rings ? kAltered : depths_[at];
            piece.limited += changed ? 1 : 0;
            // What rings on behind the last track of all would break off. In the frames before that it fades.
            const double level = ends ? std::min(double(held_ - place_) / double(edge), 1.0) : 1.0;
            const float *also = seen_.data() + at * stream_.channels;
            for (uint32_t c = 0; c < stream_.channels; ++c) {
                *to++ = *from++ * level;
                *seen++ = also[c] * float(level);
            }
        }
    }
    return piece;
}

bool Finish::enough(int64_t wanted)
{
    // What nobody else hears comes as it can: it may be more than a deck unpacks ahead.
    pull(place_);
    for (const int64_t until = std::min(place_, held_); fed_ < until;)
        feed(until - fed_, true);
    if (held_ < place_)
        return reel_->over();
    const int64_t missing = place_ + wanted + looks() - held_;
    return missing <= 0 || reel_->enough(missing);
}

} // namespace srpss_audio
