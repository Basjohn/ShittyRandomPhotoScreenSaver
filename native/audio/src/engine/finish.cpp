#include "finish.h"

#include <algorithm>
#include <functional>

namespace srpss_audio {

namespace {
constexpr int64_t kStep = Limiter::kMostFed;
constexpr int64_t kNoted = kStep; // what is remembered is noted every so many frames
static_assert(kStep == Stage::kMostFed);

// The limiter, too, has to know for a while how loud a new treatment makes the sound.
int64_t leastWarmth(uint32_t rate) { return rate / 2; }
int64_t mostKept(uint32_t rate) { return int64_t((Equalizer::kMostWarmSeconds + 1.5 * Staging::kMostSeconds + 2.0 * Lift::kMostSeconds) * rate); }
} // namespace

Finish::Finish(const Format &stream, int64_t ahead)
    : stream_(stream), room_(mostKept(stream.rate) + kNoted + ahead + stream.rate / 2 + 2 * kStep),
      limiter_(stream.rate, stream.channels),
      kept_(size_t(room_) * stream.channels), seen_(kept_.size()), shares_(size_t(room_), 1.0), depths_(size_t(room_)),
      own_(size_t(room_)), raised_(kept_.size()), lifts_(size_t(room_)), levels_(size_t(room_)), work_(size_t(kStep) * stream.channels),
      shown_(work_.size()), changed_(size_t(kStep)), exact_(size_t(kStep))
{
}

// So many frames must have been heard before a place, by everything but the limiter.
int64_t Finish::warmth() const
{
    return (treatment_.equalizer ? treatment_.equalizer->warmth() : 0) + (treatment_.staging ? treatment_.staging->memory() : 0)
        + (treatment_.lift ? treatment_.lift->memory() : 0);
}

void Finish::begin(std::vector<Cue> row, int64_t frame, Treatment treatment)
{
    treatment_ = std::move(treatment);
    isNight_ = row.front().night != nullptr;
    reel_ = std::make_unique<Reel>(std::move(row), frame, stream_, warmth());
    held_ = 0;
    anew_ = turns_ = false;
    place_ = reel_->begins();
    night_.begin(stream_.rate, room_);
    start(0);
}

// Everything behind the reel begins at this multiple of kNoted, with nothing before it.
void Finish::start(int64_t place)
{
    fed_ = raisedTo_ = place;
    lifting_ = {};
    std::fill(lifts_.begin(), lifts_.end(), uint8_t(0));
    ofEqualizer_ = treatment_.equalizer ? treatment_.equalizer->remembers(stream_.channels) : 0;
    memory_.assign(ofCurves() + (treatment_.staging ? Staging::kRemembered : 0), 0.0);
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
    const bool isNight = row.front().night != nullptr, isSwitched = isNight != isNight_;
    isNight_ = isNight;
    turns_ = turns_ || isSwitched;
    night_.change(isSwitched);
    cold_ = cold_ || treatment != treatment_;
    treatment_ = std::move(treatment);
    anew_ = reel_->change(std::move(row)) || anew_;
    return anew_ || cold_ || turns_;
}

void Finish::warm(int64_t place)
{
    if (!cold_)
        return;
    const int64_t until = std::min(place, known());
    const int64_t needed = std::max(warmth() + limiter_.remembers(), leastWarmth(stream_.rate));
    start(std::max<int64_t>(until - needed, 0) / kNoted * kNoted);
    while (fed_ < until)
        feed(until - fed_, true);
}

void Finish::back(int64_t place)
{
    warm(place);
    if (anew_) {
        held_ = std::min(held_, place);
        raisedTo_ = std::min(raisedTo_, held_);
        lifting_ = {};
        reel_->back(held_);
        anew_ = false;
    }
    night_.back(place);
    turns_ = false;
    place_ = place;
    // What lies behind the limiter is known up to `from`, less what the stage before it looks ahead.
    const int64_t from = std::min({ place + staged(), held_, fed_ });
    fed_ = std::max<int64_t>(from - limiter_.remembers(), 0);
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

// Frames of the reel's sound. Behind the end of all there is silence.
void Finish::copy(double *to, int64_t place, int64_t count) const
{
    for (int64_t left = count; left > 0;) {
        const int64_t at = place % room_, there = std::min({ left, room_ - at, std::max<int64_t>(held_ - place, 0) });
        if (there == 0) {
            std::fill_n(to, size_t(left) * stream_.channels, 0.0);
            return;
        }
        std::copy_n(kept_.data() + size_t(at) * stream_.channels, size_t(there) * stream_.channels, to);
        to += size_t(there) * stream_.channels;
        place += there;
        left -= there;
    }
}

// What the voice's lift adds to the frames up to `until`.
void Finish::raise(int64_t until)
{
    if (!treatment_.lift)
        return;
    const int64_t hop = treatment_.lift->hop();
    hop_.resize(size_t(hop) * stream_.channels);
    while (raisedTo_ < until) {
        const int64_t part = raisedTo_ / hop;
        const bool lifts = treatment_.lift->raise(
            lifting_, hop_.data(), part,
            [this](double *to, int64_t place, int64_t count) {
                const int64_t before = std::clamp<int64_t>(-place, 0, count); // in front of the first frame there is silence
                std::fill_n(to, size_t(before) * stream_.channels, 0.0);
                copy(to + size_t(before) * stream_.channels, place + before, count - before);
            },
            [this](int64_t place) { return reel_->voice(place); });
        for (const int64_t end = (part + 1) * hop; raisedTo_ < end; ++raisedTo_) {
            const size_t at = size_t(raisedTo_ % room_);
            std::copy_n(hop_.data() + size_t(raisedTo_ - part * hop) * stream_.channels, stream_.channels, raised_.data() + at * stream_.channels);
            lifts_[at] = lifts;
        }
    }
}

// The frames in work_ get the voice's lift and go through the equalizer, and shown_ gets them for the Visualizers. For them every frame is multiplied
// by its share, and behind the filters that is the same as in front of them, as long as the share stays. Where it changes,
// what they still remember of the last song would get the next one's. So from there on the frames of the Visualizers go
// through them by themselves, until that is forgotten, and so they do where the voice is raised, which is for the ear.
void Finish::curve(int64_t at, int64_t count)
{
    const double *const shares = shares_.data() + at, before = fed_ > 0 ? shares_[size_t((fed_ - 1) % room_)] : *shares;
    const auto shared = [&] {
        for (int64_t i = 0; i < count; ++i)
            for (size_t c = size_t(i) * stream_.channels, end = c + stream_.channels; c < end; ++c)
                shown_[c] = work_[c] * shares[i];
    };
    const bool lifts = std::any_of(lifts_.data() + at, lifts_.data() + at + count, [](uint8_t is) { return is != 0; });
    const auto raised = [&] {
        if (lifts)
            std::transform(work_.data(), work_.data() + size_t(count) * stream_.channels, raised_.data() + size_t(at) * stream_.channels,
                           work_.data(), std::plus<>());
    };
    if (ofEqualizer_ == 0) {
        shared();
        raised();
        return;
    }
    double *const ear = memory_.data(), *const eye = ear + ofEqualizer_, &left = eye[ofEqualizer_];
    const bool changes = lifts || std::any_of(shares, shares + count, [before](double share) { return share != before; });
    if (changes && left == 0.0)
        std::transform(ear, eye, eye, [before](double value) { return value * before; });
    const bool apart = changes || left > 0.0;
    if (apart) {
        shared();
        treatment_.equalizer->pass(eye, shown_.data(), count, stream_.channels);
        left = changes ? double(treatment_.equalizer->warmth()) : std::max(left - double(count), 0.0);
    }
    raised();
    treatment_.equalizer->pass(ear, work_.data(), count, stream_.channels);
    if (!apart)
        shared();
}

// The next frames go through everything, and work_ has those that come out. Behind the end of all there is silence.
int64_t Finish::feed(int64_t most, bool first)
{
    const int64_t at = fed_ % room_;
    int64_t count = std::min({ most, kStep, room_ - at });
    if (fed_ < held_) {
        count = std::min(count, held_ - fed_);
    } else {
        std::fill_n(own_.data() + at, count, uint8_t(0));
        std::fill_n(depths_.data() + at, count, kSilence);
        std::fill_n(shares_.data() + at, count, fed_ > 0 ? shares_[size_t((fed_ - 1) % room_)] : 1.0);
    }
    if (!memory_.empty())
        count = std::min(count, kNoted - fed_ % kNoted);
    raise(fed_ + count);
    copy(work_.data(), fed_, count);
    curve(at, count);
    // A frame that comes by here a second time brings the same numbers again.
    std::transform(shown_.data(), shown_.data() + size_t(count) * stream_.channels, seen_.data() + size_t(at) * stream_.channels,
                   [](double value) { return float(value); });
    if (stage_)
        stage_->pass(memory_.data() + ofCurves(), work_.data(), own_.data() + at, count, fed_);
    if (!memory_.empty() && (fed_ + count) % kNoted == 0)
        std::copy(memory_.begin(), memory_.end(), noted(fed_ + count));
    night_.pass(work_.data(), stream_.channels, count, fed_ - staged(),
                [this](int64_t place) { return place < held_ ? reel_->night(place) : NightAim { .isHeard = false }; });
    for (int64_t i = 0; i < count; ++i) // a stage that looks ahead changes every number: its frames lie so much further back
        exact_[size_t(i)] = treatment_.exact && !altered(fed_ + i - staged());
    limiter_.pass(work_.data(), count, exact_.data(), changed_.data(), first ? levels_.data() + at : nullptr);
    fed_ += count;
    return count;
}

Finish::Piece Finish::mix(double *to, uint8_t *depths, float *seen, int64_t wanted)
{
    const int64_t edge = limiter_.ahead(), under = edge + staged(), ahead = looks();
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
    const bool ends = rings() && reel_->over();
    for (const int64_t until = place_ + piece.frames + under; fed_ < until;) {
        const int64_t count = feed(until - fed_, true);
        const int64_t early = std::clamp<int64_t>(place_ - (fed_ - count - under), 0, count); // not wanted any more
        const double *from = work_.data() + size_t(early) * stream_.channels;
        for (int64_t i = early; i < count; ++i, ++place_) {
            const bool changed = changed_[size_t(i)] != 0;
            const size_t at = size_t(place_ % room_);
            *depths++ = changed || altered(place_) ? kAltered : depths_[at];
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
    pull(place_ + lifted());
    for (const int64_t until = std::min(place_, known()); fed_ < until;)
        feed(until - fed_, true);
    if (held_ < place_)
        return reel_->over();
    const int64_t missing = place_ + wanted + looks() - held_;
    return missing <= 0 || reel_->enough(missing);
}

} // namespace srpss_audio
