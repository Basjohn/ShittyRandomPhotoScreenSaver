#include "reel.h"

#include <algorithm>
#include <cmath>

namespace srpss_audio {

namespace {

constexpr double kQuarterTurn = 1.57079632679489661923;
constexpr int64_t kMost = Resampler::kMostFed;
constexpr int64_t kRampMs = 30;     // from one song's level to the next one's
constexpr int64_t kThereMs = 100;   // of a track must be there before it comes in over another one
constexpr int64_t kKeptSeconds = 1; // of what has come out: back() may go there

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

int64_t floorOf(int64_t a, int64_t b) { return a / b - (a % b < 0 ? 1 : 0); }

// From one level to another one on a straight line, `left` of `all` frames before it is there.
double between(double level, double behind, int64_t left, int64_t all)
{
    return left >= all ? level : behind + (level - behind) * double(std::max<int64_t>(left, 0)) / double(all);
}

} // namespace

double Reel::Strand::level(int64_t place) const
{
    double is = 1.0;
    if (place < riseAt + rise)
        is = std::sin(kQuarterTurn * double(place - riseAt) / double(rise));
    if (fall > 0 && place >= fallAt)
        is *= place < fallAt + fall ? std::cos(kQuarterTurn * double(place - fallAt) / double(fall)) : 0.0;
    return is;
}

size_t Reel::Strand::heard(int64_t place) const
{
    size_t i = 0;
    while (i + 1 < parts.size() && parts[i + 1].named <= place)
        ++i;
    return i;
}

Reel::Reel(std::vector<Cue> row, int64_t frame, const Format &stream, int64_t before)
    : channels_(stream.channels), rate_(stream.rate), row_(std::move(row)), next_(row_.begin() + 1, row_.end()),
      fed_(size_t(kMost) * channels_), other_(size_t(kMost) * channels_)
{
    Strand first;
    first.filter = row_.front().filter;
    const int64_t steps = frame * first.up();
    begins_ = std::min(before, steps / first.down());
    first.shift = (steps - begins_ * first.down()) % first.up();
    first.parts.push_back({ row_.front(), 0, (steps - begins_ * first.down()) / first.up(), 0 });
    strands_.push_back(std::move(first));
    settle(strands_.back());
}

size_t Reel::rowOf(const Part &part) const
{
    return size_t(std::find_if(row_.begin(), row_.end(), [&part](const Cue &cue) { return cue.deck == part.cue.deck; }) - row_.begin());
}

// The next track goes through the same filter, or through none, as the last one.
bool Reel::chains() const
{
    return !next_.empty() && next_.front().join.kind == Join::Kind::Gapless
        && next_.front().deck->format().rate == strands_.back().parts.back().cue.deck->format().rate;
}

// The strand's frame at which its last track ends, as far as that is known. -1: it is not.
int64_t Reel::endOf(const Strand &strand) const
{
    if (strand.ends >= 0)
        return strand.ends;
    const Part &last = strand.parts.back();
    bool all = false;
    const int64_t held = last.cue.deck->waiting(all), frames = all ? last.cue.deck->place() + held : last.cue.deck->frames();
    return frames < 0 ? -1 : last.first + std::max<int64_t>(frames - last.from, 0);
}

// The reel's first frame at or behind the strand's frame `frame`.
int64_t Reel::placeOf(const Strand &strand, int64_t frame) const
{
    return strand.begins - floorOf(strand.shift - frame * strand.up(), strand.down());
}

Reel::Meeting Reel::meeting()
{
    Meeting found;
    const Strand &last = strands_.back();
    const int64_t end = next_.empty() ? -1 : endOf(last);
    if (end < 0)
        return found;
    const Cue &next = next_.front();
    const int64_t up = last.up(), down = last.down();
    found.end = placeOf(last, end);
    found.nearest = last.begins + floorOf(2 * (end * up - last.shift) + down, 2 * down);
    // A filter is fed ahead of what has come out of it.
    const int64_t fed = last.resampler ? (kMost + last.resampler->reach()) * up / down + 1 : 0;
    if (chains()) {
        found.due = found.end - fed - (next.level != last.parts.back().cue.level ? rate_ * kRampMs / 1000 + 1 : 0);
    } else if (next.join.kind == Join::Kind::Gapless) {
        found.due = found.end - fed - rate_ / 20; // its own filter begins before its first frame
    } else {
        double seconds = next.join.seconds;
        for (Deck *deck : { last.parts.back().cue.deck.get(), next.deck.get() })
            if (const int64_t frames = deck->frames(); frames >= 0)
                seconds = std::min(seconds, double(frames) / deck->format().rate / 2.0);
        found.due = found.end - int64_t(seconds * rate_);
    }
    return found;
}

// Begins the strands whose time has come. What goes on in the last strand is goOn()'s.
void Reel::meet()
{
    until_ = kNever;
    while (!next_.empty() && !chains()) {
        const Meeting now = meeting();
        if (now.due > place_) {
            until_ = now.due;
            return;
        }
        const Cue &next = next_.front();
        const Strand &last = strands_.back();
        if (next.join.kind == Join::Kind::Crossfade && last.closes > place_ && !last.empty()) {
            bool all = false;
            if (next.deck->waiting(all) < next.deck->format().rate * kThereMs / 1000 && !all)
                return; // it comes in later, and the fade is so much shorter
        }
        start(now);
    }
}

void Reel::start(const Meeting &now)
{
    Cue next = std::move(next_.front());
    next_.erase(next_.begin());
    Strand &last = strands_.back(), coming;
    int64_t silent = 0, named = now.nearest;
    const int64_t fade = std::max<int64_t>(now.end - place_, 0);
    coming.filter = next.filter;
    if (next.join.kind != Join::Kind::Gapless)
        last.fallAt = place_, last.fall = fade;
    if (next.join.kind == Join::Kind::Crossfade) {
        coming.begins = coming.riseAt = place_;
        coming.rise = fade;
        named = place_ + fade / 2;
    } else {
        // On a frame of the reel, so that a track of its rate keeps its numbers.
        coming.begins = named;
        if (coming.filter) { // what it says about the time before the first frame belongs to it, too
            const int64_t steps = int64_t(coming.filter->taps) / 2 / coming.down() + 1;
            coming.begins -= steps * coming.up();
            silent = steps * coming.down();
        }
    }
    coming.parts.push_back({ std::move(next), silent, 0, named });
    strands_.push_back(std::move(coming));
    settle(strands_.back());
}

// Brings a strand to where the reel is, as if it had always played.
void Reel::settle(Strand &strand)
{
    const int64_t steps = strand.steps(place_), at = steps / strand.up();
    int64_t before = 0;
    if (strand.filter) {
        if (!strand.resampler)
            strand.resampler = std::make_unique<Resampler>(strand.filter, channels_);
        before = std::clamp<int64_t>(at - strand.lowest(), 0, strand.resampler->reach());
        strand.resampler->begin(before, uint32_t(steps % strand.up()));
    }
    strand.read = at - before;
    strand.ends = -1;
    strand.rings = 0;
    strand.closes = kNever;
    strand.part = 0;
    while (strand.part + 1 < strand.parts.size() && strand.parts[strand.part + 1].first <= strand.read)
        ++strand.part;
    for (size_t i = strand.part; i < strand.parts.size(); ++i)
        strand.parts[i].cue.deck->seek(std::max<int64_t>(strand.parts[i].from + strand.read - strand.parts[i].first, 0));
}

// The track that is read has given everything. False: nothing follows it in this strand.
bool Reel::goOn(Strand &strand)
{
    if (strand.part + 1 == strand.parts.size()) {
        if (&strand != &strands_.back() || !chains())
            return false;
        Part part { std::move(next_.front()), strand.read, 0, placeOf(strand, strand.read) };
        next_.erase(next_.begin());
        part.cue.deck->seek(0);
        strand.parts.push_back(std::move(part));
    }
    ++strand.part;
    return true;
}

// The level of what follows the track that is read.
double Reel::levelBehind(const Strand &strand) const
{
    if (strand.part + 1 < strand.parts.size())
        return strand.parts[strand.part + 1].cue.level;
    return &strand == &strands_.back() && chains() ? next_.front().level : strand.parts[strand.part].cue.level;
}

// The frames at the end of the track that is read in which its level goes over to the next one's.
int64_t Reel::ramp(const Strand &strand) const
{
    const Cue &now = strand.parts[strand.part].cue;
    return levelBehind(strand) != now.level ? int64_t(now.deck->format().rate) * kRampMs / 1000 : 0;
}

// The strand's next frames at the track's rate, for the stream's speakers and at their level.
int64_t Reel::take(Strand &strand, double *to, int64_t wanted)
{
    const auto silence = [&](int64_t frames) {
        frames = std::min(frames, wanted);
        std::fill_n(to, size_t(frames) * channels_, 0.0);
        strand.read += frames;
        return frames;
    };
    if (strand.read < strand.lowest())
        return silence(strand.lowest() - strand.read);
    bool all = false;
    int64_t held = 0;
    while (strand.ends < 0) {
        held = strand.parts[strand.part].cue.deck->waiting(all);
        if (held > 0)
            break;
        if (!all)
            return 0;
        if (!goOn(strand)) {
            strand.ends = strand.read;
            strand.rings = strand.filter && (&strand != &strands_.back() || !next_.empty()) ? strand.filter->taps / 2 : 0;
        }
    }
    if (strand.ends >= 0)
        return silence(strand.ends + strand.rings - strand.read);

    const Cue &cue = strand.parts[strand.part].cue;
    const double level = cue.level, behind = levelBehind(strand);
    const int64_t moves = all ? ramp(strand) : 0;
    int64_t got = 0;
    if (cue.map.nothing()) {
        got = cue.deck->mix(to, wanted);
    } else {
        taken_.resize(std::max(taken_.size(), size_t(kMost) * cue.deck->format().channels));
        got = cue.deck->mix(taken_.data(), std::min(wanted, kMost));
        cue.map.apply(taken_.data(), to, got);
    }
    if (level != 1.0 || moves > 0)
        for (int64_t i = 0; i < got; ++i) {
            const double now = between(level, behind, held - i, moves);
            for (uint32_t c = 0; c < channels_; ++c)
                to[size_t(i) * channels_ + c] *= now;
        }
    strand.read += got;
    return got;
}

// How many of the wanted frames can come out of the strand now. 0: nothing has come yet, or it is empty().
int64_t Reel::ready(Strand &strand, int64_t wanted)
{
    while (!strand.resampler) {
        bool all = false;
        const int64_t held = strand.parts[strand.part].cue.deck->waiting(all);
        if (held > 0) {
            // What lies in front of a change of level is untouched, and comes out by itself.
            const int64_t moves = all ? ramp(strand) : 0;
            return std::min(wanted, held > moves ? held - moves : held);
        }
        if (strand.ends >= 0 || !all)
            return 0;
        if (!goOn(strand))
            strand.ends = strand.read;
    }
    while (strand.resampler->ready() == 0 && !strand.resampler->finished()) {
        if (const int64_t got = take(strand, fed_.data(), kMost); got > 0)
            strand.resampler->feed(fed_.data(), got);
        else if (strand.ends >= 0)
            strand.resampler->finish();
        else
            return 0;
    }
    return std::min(wanted, strand.resampler->ready());
}

// As many frames as ready() has said.
void Reel::give(Strand &strand, double *to, int64_t count)
{
    while (count > 0) {
        const int64_t got = strand.resampler ? strand.resampler->make(to, count) : take(strand, to, count);
        if (got <= 0) {
            std::fill_n(to, size_t(count) * channels_, 0.0);
            return;
        }
        to += size_t(got) * channels_;
        count -= got;
    }
}

// A part's level for the Visualizers.
double Reel::seenAt(const Part &part, int64_t place) const
{
    const int64_t moves = int64_t(rate_) * kRampMs / 1000, left = part.turns + moves - place;
    return left <= 0 ? part.cue.seen.level : between(part.was.level, part.cue.seen.level, left, moves);
}

// Its number has become known, or is another one: from the next frame on it goes over to it.
void Reel::turn(Part &part, const Cue &cue)
{
    if (part.cue.seen == cue.seen)
        return;
    part.was = { seenAt(part, place_), part.cue.seen.loudness };
    part.turns = place_;
    part.cue.seen = cue.seen;
}

// What the next frames have to be multiplied by for the Visualizers. Of one song that is its level for them against the
// ear's, which both go over to the next song's in the same frames. Where songs lie over each other, their balance is the
// ear's: they get the one number that makes both together as strong as if each had its own level.
void Reel::share(double *to, int64_t count) const
{
    const int64_t moves = int64_t(rate_) * kRampMs / 1000;
    struct Voice {
        const Strand *strand;
        const Part *part;
        const Cue *behind; // what it goes over to, and where. Null: nothing
        int64_t end;
    };
    Voice voices[8];
    size_t all = 0;
    bool moving = false;
    for (const Strand &strand : strands_) {
        if (strand.closes <= place_ || strand.begins > place_ || all == std::size(voices))
            continue;
        const size_t which = strand.heard(place_);
        Voice voice { &strand, &strand.parts[which], nullptr, 0 };
        if (which + 1 < strand.parts.size())
            voice.behind = &strand.parts[which + 1].cue, voice.end = strand.parts[which + 1].named;
        else if (const int64_t end = &strand == &strands_.back() && chains() ? endOf(strand) : -1; end >= 0)
            voice.behind = &next_.front(), voice.end = placeOf(strand, end);
        moving = moving || voice.part->turns + moves > place_ || (voice.behind && voice.end - place_ - count < moves);
        voices[all++] = voice;
    }
    const auto at = [&](int64_t place) {
        double wanted = 0.0, is = 0.0;
        for (size_t i = 0; i < all; ++i) {
            const auto &[strand, part, behind, end] = voices[i];
            double heard = part->cue.level, seen = seenAt(*part, place);
            if (behind) {
                heard = between(heard, behind->level, end - place, moves);
                seen = between(seen, behind->seen.level, end - place, moves);
            }
            if (all == 1)
                return seen / heard;
            const double weight = strand->level(place), share = weight * heard / seen;
            wanted += weight * weight, is += share * share;
        }
        return is > 0.0 ? std::sqrt(wanted / is) : 1.0;
    };
    if (all > 1 || moving)
        for (int64_t i = 0; i < count; ++i)
            to[i] = at(place_ + i);
    else
        std::fill_n(to, count, at(place_));
}

Reel::Piece Reel::mix(double *to, double *shares, int64_t wanted)
{
    for (;;) {
        meet();
        int64_t count = std::min(wanted, until_ - place_);
        size_t sounding = 0;
        bool closed = false;
        Strand *later = nullptr;
        for (Strand &strand : strands_) {
            if (strand.closes <= place_)
                continue;
            if (strand.begins > place_) {
                count = std::min(count, strand.begins - place_);
                later = later ? later : &strand;
                continue;
            }
            const bool faded = strand.fall > 0 && place_ >= strand.fallAt + strand.fall;
            if (strand.fall > 0 && !faded)
                count = std::min(count, strand.fallAt + strand.fall - place_);
            const int64_t there = faded ? 0 : ready(strand, count);
            if (there == 0) {
                if (!faded && !strand.empty())
                    return {};
                strand.closes = place_;
                closed = true;
                break; // what follows it may be due now
            }
            count = there;
            if (const size_t next = strand.heard(place_) + 1; next < strand.parts.size())
                count = std::min(count, strand.parts[next].named - place_); // it may be for other speakers
            ++sounding;
        }
        if (closed)
            continue;
        if (sounding == 0) {
            if (!later)
                return {};
            // The track before has ended sooner than its file said. Nobody waits for the place where it should have.
            later->parts.front().named -= later->begins - place_;
            later->begins = place_;
            settle(*later);
            continue;
        }
        if (sounding > 1)
            count = std::min(count, kMost);

        share(shares, count);
        Piece piece;
        bool first = true;
        for (Strand &strand : strands_) {
            if (strand.closes <= place_ || strand.begins > place_)
                continue;
            const bool fades = strand.fall > 0 || place_ < strand.riseAt + strand.rise;
            if (const Cue &cue = strand.parts[strand.part].cue; sounding == 1 && !fades && !strand.resampler && cue.level == 1.0) {
                bool all = false;
                const int64_t held = cue.deck->waiting(all);
                if (cue.map.moves() && !(all && held <= ramp(strand)))
                    piece.depth = depthOf(cue.deck->format());
            }
            piece.own = piece.own || strand.parts[strand.heard(place_)].cue.map.own();
            double *const into = first ? to : other_.data();
            give(strand, into, count);
            for (int64_t i = 0; (fades || !first) && i < count; ++i) {
                const double level = fades ? strand.level(place_ + i) : 1.0;
                for (size_t at = size_t(i) * channels_, end = at + channels_; at < end; ++at)
                    to[at] = into[at] * level + (first ? 0.0 : to[at]);
            }
            first = false;
        }
        piece.frames = count;
        place_ += count;
        prune();
        return piece;
    }
}

Reel::Name Reel::nameOf(int64_t place) const
{
    Name name;
    const Part *is = nullptr;
    for (const Strand &strand : strands_)
        for (const Part &part : strand.parts) {
            if (part.named > place) {
                name.until = std::min(name.until, part.named);
                continue;
            }
            is = &part;
            name.frame = std::max<int64_t>(strand.steps(place) / strand.up() - part.first + part.from, 0);
        }
    if (is) {
        const Deck &deck = *is->cue.deck;
        name.track = deck.song()->id();
        name.deck = deck.serial();
        name.rate = deck.song()->format().rate;
        name.frame = deck.song()->toSong(deck.part(), name.frame);
        name.seen = place < is->turns ? is->was : is->cue.seen;
        name.quieter = is->cue.map.quieter();
        if (place < is->turns)
            name.until = std::min(name.until, is->turns);
    }
    return name;
}

bool Reel::enough(int64_t wanted)
{
    for (;;) {
        meet();
        bool none = true, later = false;
        for (Strand &strand : strands_) {
            if (strand.closes <= place_)
                continue;
            if (strand.begins > place_) {
                later = true;
                continue;
            }
            if (ready(strand, 1) == 0) {
                if (strand.empty())
                    continue;
                return false;
            }
            none = false;
            bool all = false;
            const int64_t held = strand.parts[strand.part].cue.deck->waiting(all);
            if (!all && (strand.resampler ? strand.resampler->ready(held) : held) < wanted)
                return false;
        }
        const size_t follow = next_.size();
        if (!none || later || follow == 0)
            return true;
        meet(); // the last one had nothing at all: the next one's turn
        if (next_.size() == follow)
            return false;
    }
}

bool Reel::over() const
{
    return next_.empty()
        && std::all_of(strands_.begin(), strands_.end(), [this](const Strand &strand) { return strand.closes <= place_; });
}

int64_t Reel::left()
{
    const Strand &last = strands_.back();
    const int64_t end = endOf(last);
    if (end < 0)
        return -1;
    double seconds = double(std::max<int64_t>(end - last.read, 0)) / last.parts.back().cue.deck->format().rate;
    for (const Cue &cue : next_) {
        const int64_t frames = cue.deck->frames();
        if (frames < 0)
            return -1;
        seconds += double(frames) / cue.deck->format().rate;
    }
    return int64_t(seconds * rate_);
}

size_t Reel::holds() const
{
    size_t count = 0;
    for (const Strand &strand : strands_)
        count += strand.parts.size();
    return count;
}

bool Reel::change(std::vector<Cue> row)
{
    const int64_t before = meeting().due;
    row_ = std::move(row);
    const size_t last = rowOf(strands_.back().parts.back());
    if (last == row_.size())
        return true;
    for (const Strand &strand : strands_)
        for (const Part &part : strand.parts)
            if (const size_t i = rowOf(part); i < row_.size()) {
                // How the first one of a row has come in is over.
                if (i == 0 ? row_[i].level != part.cue.level || row_[i].map != part.cue.map : !row_[i].soundsAs(part.cue))
                    return true;
            }
    for (Strand &strand : strands_)
        for (Part &part : strand.parts)
            if (const size_t i = rowOf(part); i < row_.size())
                turn(part, row_[i]);
    std::vector<Cue> then(row_.begin() + ptrdiff_t(last) + 1, row_.end());
    next_.swap(then);
    if (std::equal(then.begin(), then.end(), next_.begin(), next_.end(), [](const Cue &a, const Cue &b) { return a.soundsAs(b); }))
        return false;
    return strands_.back().ends >= 0 || std::min(before, meeting().due) <= place_;
}

void Reel::back(int64_t place)
{
    place_ = place;
    // What has not been heard yet is decided once more. A fade that is heard already keeps its goal.
    const auto isComing = [&] {
        const Strand &last = strands_.back(), &other = strands_[strands_.size() - 2];
        return last.begins >= place && !(other.fall > 0 && other.fallAt < place);
    };
    while (strands_.size() > 1 && isComing())
        strands_.pop_back();
    for (;;) {
        Strand &last = strands_.back();
        const int64_t at = last.steps(place) / last.up();
        const bool unknown = rowOf(last.parts.back()) == row_.size();
        if (last.parts.size() > 1 && (unknown || last.parts.back().first > at))
            last.parts.pop_back();
        else if (strands_.size() > 1 && unknown)
            strands_.pop_back();
        else
            break;
    }
    const size_t now = std::min(rowOf(strands_.back().parts.back()) + 1, row_.size());
    next_.assign(row_.begin() + ptrdiff_t(now), row_.end());
    for (Strand &strand : strands_)
        for (Part &part : strand.parts)
            if (const size_t i = rowOf(part); i < row_.size()) {
                part.cue.map = row_[i].map;
                part.cue.level = row_[i].level;
                part.cue.join = row_[i].join;
                turn(part, row_[i]);
            }
    strands_.back().fall = 0;
    for (Strand &strand : strands_)
        if (strand.closes > place || &strand == &strands_.back()) // the last one may go on with another track
            settle(strand);
}

// Lets go of the tracks nobody can come back to.
void Reel::prune()
{
    const int64_t kept = place_ - kKeptSeconds * rate_;
    while (strands_.size() > 1 && strands_.front().closes <= kept)
        strands_.erase(strands_.begin());
    for (Strand &strand : strands_)
        while (strand.part > 0 && strand.parts[1].named <= kept) {
            strand.parts.erase(strand.parts.begin());
            --strand.part;
        }
}

} // namespace srpss_audio
