#include "reel.h"

#include <algorithm>
#include <cmath>

namespace srpss_audio {

namespace {

constexpr double kQuarterTurn = 1.57079632679489661923;
constexpr int64_t kMost = Resampler::kMostFed;
constexpr int64_t kFallMs = 30;     // from a song's level down to the next one's, and to another one on the way
constexpr int64_t kRiseMs = 5;      // up from the last one's: nothing clicks, and an attack at once loses half a dB
constexpr int64_t kThereMs = 100;   // of a track must be there before it comes in over another one
constexpr int64_t kKeptSeconds = 1; // of what has come out: back() may go there
constexpr double kGlide = 4.0;      // seconds from a song's line to another one of it, or from none
constexpr double kApart = 400.0;    // dB a second: Night Mode's way from a song to one that does not belong to it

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
double between(double level, double behind, double left, int64_t all)
{
    return left >= double(all) ? level : behind + (level - behind) * std::max(left, 0.0) / double(all);
}

} // namespace

double Reel::Yield::at(double since, double left) const
{
    double is = 1.0;
    if (before < 1.0 && since < double(rise)) // without a corner at either end
        is = before + (1.0 - before) * (0.5 - 0.5 * std::cos(2.0 * kQuarterTurn * std::max(since, 0.0) / double(rise)));
    return behind < 1.0 ? std::min(is, between(1.0, behind, left, fall)) : is;
}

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

int64_t Reel::glideOf(const Part &part) { return int64_t(kGlide * part.cue.deck->format().rate); }

Reel::Lines Reel::linesAt(const Part &part, double frame)
{
    const VoiceLine *goal = part.cue.voice.get();
    for (size_t i = part.lines.size(); i-- > 0; goal = part.lines[i].was.get())
        if (const double since = frame - double(part.lines[i].from), all = double(glideOf(part)); since >= 0.0)
            return { part.lines[i].was.get(), goal, since < all ? 0.5 - 0.5 * std::cos(2.0 * kQuarterTurn * since / all) : 1.0 };
    return { nullptr, goal, 1.0 };
}

// What the numbers of a part are multiplied by at a frame of its strand. As much of the lift as there is, so much softer it is.
double Reel::levelAt(const Part &part, double frame)
{
    const Lines is = linesAt(part, frame);
    return part.cue.level * std::pow(part.cue.softer, (is.was ? 1.0 - is.over : 0.0) + (is.now ? is.over : 0.0));
}

// Whether that is another one somewhere between two of them.
bool Reel::glides(const Part &part, double from, double to)
{
    return std::any_of(part.lines.begin(), part.lines.end(), [&](const Turn &turn) {
        return double(turn.from) < to && double(turn.from + glideOf(part)) > from;
    });
}

// Its line is another one because somebody has measured it, and not because of a wish. A song that nobody has heard yet
// simply has the new one. One that comes in over another one may be heard, though the other is still the one that counts.
bool Reel::isGentle(const Strand &strand, const Part &part, const Cue &cue)
{
    return part.cue.lifts && cue.lifts && (cue.begun || strand.rise > 0);
}

bool Reel::switches(const Strand &strand, const Part &part, const Cue &cue)
{
    return !isGentle(strand, part, cue) && (cue.voice != part.cue.voice || (cue.lifts != part.cue.lifts && !part.lines.empty()));
}

// It gets its cue's line: from this frame of the strand on, or as if it had always had it.
void Reel::learn(const Strand &strand, Part &part, const Cue &cue, int64_t frame)
{
    if (switches(strand, part, cue)) {
        part.lines.clear();
    } else if (cue.voice != part.cue.voice && (part.lines.empty() || part.lines.back().from <= frame)) {
        // One after the other. What lies further back than anybody goes is forgotten.
        const int64_t from = part.lines.empty() ? frame : std::max(frame, part.lines.back().from + glideOf(part));
        while (part.lines.size() > 1 && part.lines[1].from < frame - 2 * kKeptSeconds * part.cue.deck->format().rate)
            part.lines.erase(part.lines.begin());
        part.lines.push_back({ from, part.cue.voice });
    }
    part.cue.voice = cue.voice;
    part.cue.softer = cue.softer;
    part.cue.lifts = cue.lifts;
}

// The next part of one song goes on with what the one before it, which ends at a frame of its strand, was about.
void Reel::inherit(const Part &before, int64_t end, Part &part)
{
    if (before.cue.deck->song() != part.cue.deck->song() || before.cue.voice != part.cue.voice)
        return;
    part.lines = before.lines;
    const int64_t rate = part.cue.deck->format().rate, other = before.cue.deck->format().rate;
    for (Turn &turn : part.lines)
        turn.from = part.first + (turn.from - end) * rate / other;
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

// And the one that is nearest to it.
int64_t Reel::nearestOf(const Strand &strand, int64_t frame) const
{
    return strand.begins + floorOf(2 * (frame * strand.up() - strand.shift) + strand.down(), 2 * strand.down());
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
    found.nearest = nearestOf(last, end);
    // A filter is fed ahead of what has come out of it.
    const int64_t fed = last.resampler ? (kMost + last.resampler->reach()) * up / down + 1 : 0;
    if (chains()) {
        found.due = found.end - fed - (next.gain() < last.parts.back().cue.level / last.parts.back().cue.map.quieter() ? rate_ * kFallMs / 1000 + 1 : 0);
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
        coming.joined = next.join.kind == Join::Kind::Gapless;
        // On a frame of the reel, so that a track of its rate keeps its numbers.
        coming.begins = named;
        if (coming.filter) { // what it says about the time before the first frame belongs to it, too
            const int64_t steps = int64_t(coming.filter->taps) / 2 / coming.down() + 1;
            coming.begins -= steps * coming.up();
            silent = steps * coming.down();
        }
    }
    coming.parts.push_back({ std::move(next), silent, 0, named });
    if (const int64_t end = endOf(last); end >= 0)
        inherit(last.parts.back(), end, coming.parts.back());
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
        inherit(strand.parts.back(), strand.read, part);
        strand.parts.push_back(std::move(part));
    }
    ++strand.part;
    return true;
}

Reel::Neighbours Reel::neighbours(const Strand &strand, size_t part) const
{
    Neighbours found;
    if (part > 0)
        found.before = &strand.parts[part - 1];
    else if (strand.joined && &strand != &strands_.front())
        found.before = &(&strand - 1)->parts.back();
    if (part + 1 < strand.parts.size())
        found.next = &strand.parts[part + 1];
    else if (&strand != &strands_.back())
        found.next = (&strand + 1)->joined ? &(&strand + 1)->parts.front() : nullptr;
    else if (chains()) // one of another rate has its strand before this one gives way
        found.behind = &next_.front();
    if (found.next)
        found.behind = &found.next->cue;
    return found;
}

Reel::Yield Reel::yields(const Part &part, double before, double behind)
{
    const int64_t rate = part.cue.deck->format().rate;
    return { before, behind, rate * kRiseMs / 1000, rate * kFallMs / 1000 };
}

// How a track does for the ear that ends at this frame of its strand. Every song counts as it is at the join itself.
Reel::Yield Reel::yields(const Strand &strand, size_t which, int64_t end) const
{
    const Part &part = strand.parts[which];
    const auto &[before, next, behind] = neighbours(strand, which);
    const auto gain = [](const Part &of, int64_t frame) { return levelAt(of, double(frame)) / of.cue.map.quieter(); };
    double rises = 1.0, falls = 1.0;
    if (before)
        rises = gain(*before, which > 0 ? part.first : endOf(*(&strand - 1))) / gain(part, part.first);
    if (next) {
        falls = gain(*next, next->first) / gain(part, end);
    } else if (behind && part.lines.empty()) {
        falls = behind->gain() / part.cue.gain();
    } else if (behind) { // it may go on with what this one is about
        Part coming { *behind };
        inherit(part, end, coming);
        falls = gain(coming, 0) / gain(part, end);
    }
    return yields(part, rises, falls);
}

// So many of the frames that are there of the track that is read either all have its `own` level, or none has.
int64_t Reel::alike(const Strand &strand, int64_t held, bool all, bool &own) const
{
    const Part &part = strand.parts[strand.part];
    const Yield beside = yields(strand, strand.part, strand.read + held);
    int64_t alone = kNever; // until its line begins or ends to be another one
    for (const Turn &turn : part.lines)
        for (const int64_t edge : { turn.from, turn.from + glideOf(part) })
            if (edge > strand.read)
                alone = std::min(alone, edge - strand.read);
    const int64_t rises = beside.before < 1.0 ? beside.rise - (strand.read - part.first + part.from) : 0;
    const int64_t falls = all && beside.behind < 1.0 ? beside.fall : 0;
    own = rises <= 0 && held > falls;
    return std::min(alone, own ? held - falls : rises > 0 ? std::min(held, rises) : held);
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
        // The filter is fed from before the wanted place, and the sound may have ended even there: nothing lies between.
        if (strand.read < 0)
            return silence(-strand.read);
        if (!goOn(strand)) {
            strand.ends = strand.read;
            strand.rings = strand.filter && (&strand != &strands_.back() || !next_.empty()) ? strand.filter->taps / 2 : 0;
        }
    }
    if (strand.ends >= 0)
        return silence(strand.ends + strand.rings - strand.read);

    const Part &part = strand.parts[strand.part];
    const Cue &cue = part.cue;
    const Yield beside = yields(strand, strand.part, strand.read + held);
    const int64_t since = strand.read - part.first + part.from;
    int64_t got = 0;
    if (cue.map.nothing()) {
        got = cue.deck->mix(to, wanted);
    } else {
        taken_.resize(std::max(taken_.size(), size_t(kMost) * cue.deck->format().channels));
        got = cue.deck->mix(taken_.data(), std::min(wanted, kMost));
        cue.map.apply(taken_.data(), to, got);
    }
    const bool moves = glides(part, double(strand.read), double(strand.read + got));
    const double level = levelAt(part, double(strand.read));
    if (moves || level != 1.0 || beside.before < 1.0 || beside.behind < 1.0)
        for (int64_t i = 0; i < got; ++i) {
            const double now = (moves ? levelAt(part, double(strand.read + i)) : level) * beside.at(double(since + i), double(all ? held - i : beside.fall));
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
        if (held > 0) { // what has its own level may be untouched, and comes out by itself
            bool own = false;
            return std::min(wanted, alike(strand, held, all, own));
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
    const int64_t moves = int64_t(rate_) * kFallMs / 1000, left = part.turns + moves - place;
    return left <= 0 ? part.cue.seen.level : between(part.was.level, part.cue.seen.level, double(left), moves);
}

// Its number has become known, or is another one: from the next frame on it goes over to it.
void Reel::turn(Part &part, const Cue &cue)
{
    part.cue.night = cue.night;
    part.cue.since = cue.since;
    part.cue.goesOn = cue.goesOn;
    if (part.cue.seen == cue.seen)
        return;
    part.was = { seenAt(part, place_), part.cue.seen.loudness };
    part.turns = place_;
    part.cue.seen = cue.seen;
}

// The strands that are heard at a place. At a join without a gap that is only one of the two: the other's filter rings before
// it or behind it, and goes with that one.
size_t Reel::voices(int64_t place, const Strand *(&found)[kVoices]) const
{
    size_t all = 0;
    for (size_t i = 0; i < strands_.size() && all < kVoices; ++i) {
        const Strand &strand = strands_[i], *const next = i + 1 < strands_.size() ? &strands_[i + 1] : nullptr;
        if (strand.closes <= place || strand.begins > place || (all > 0 && strand.joined && strand.parts.front().named > place)
            || (next && next->joined && next->closes > place && next->parts.front().named <= place))
            continue;
        found[all++] = &strand;
    }
    return all;
}

// A song's own plan says it. Where music goes on from one song to the next, the way over between the two plans lies in the
// quieter one, as inside a plan. While songs lie over each other there is one gain for all of them, with which they are
// together as loud as if each had its own: a plan halves how unlike the places are, so its gain tells how loud one is.
NightAim Reel::night(int64_t place) const
{
    const Strand *found[kVoices];
    const size_t all = voices(place, found);
    NightAim aim;
    aim.isHeard = all > 0;
    double wanted = 0.0, is = 0.0;
    for (size_t i = 0; i < all; ++i) {
        const Strand &strand = *found[i];
        const size_t which = strand.heard(place);
        const Part &part = strand.parts[which];
        const double rate = part.cue.deck->format().rate;
        const double second = part.cue.since + (strand.frame(place) - double(part.first - part.from)) / rate;
        const NightPlan::Level level = part.cue.night ? part.cue.night->at(second) : NightPlan::Level {};
        if (all > 1) {
            const double weight = strand.level(place), soft = std::pow(10.0, -level.gain / 10.0);
            wanted += weight * weight * soft, is += weight * weight * soft * soft;
            continue;
        }
        const auto after = [&](double seconds) { return place + int64_t(std::min(seconds * rate_, double(kNever / 2))); };
        aim = { level.gain, after(level.until - second) - 1, part.cue.join.kind == Join::Kind::Crossfade ? -1 : part.named,
                part.cue.goesOn ? NightPlan::kPace : kApart };
        const Cue *next = nullptr;
        int64_t comes = kNever;
        if (which + 1 < strand.parts.size()) {
            next = &strand.parts[which + 1].cue, comes = strand.parts[which + 1].named;
        } else if (&strand != &strands_.back()) {
            const Strand &other = (&strand)[1];
            next = &other.parts.front().cue, comes = other.joined ? other.parts.front().named : other.begins;
        } else if (const int64_t end = next_.empty() ? -1 : endOf(strand); end >= 0) {
            next = &next_.front(), comes = chains() ? placeOf(strand, end) : nearestOf(strand, end);
        }
        aim.until = std::min(aim.until, comes);
        if (next && next->night && next->join.kind != Join::Kind::Crossfade) {
            const double pace = next->goesOn ? NightPlan::kPace : kApart, then = next->night->at(next->since).gain;
            const double most = then + pace * double(comes - place) / rate_;
            aim.until = most < aim.gain ? place : std::min(aim.until, after((most - aim.gain) / pace) - 1);
            aim.gain = std::min(aim.gain, most);
        }
    }
    if (all > 1)
        aim.gain = 10.0 * std::log10(wanted / is), aim.until = place;
    return aim;
}

// What the next frames have to be multiplied by for the Visualizers. Of one song that is its level for them against the
// ear's, and at its joins both give way, each to the neighbour's of its own kind. Where songs lie over each other, their
// balance is the ear's: they get the one number that makes both together as strong as if each had its own level.
void Reel::share(double *to, int64_t count) const
{
    struct Voice {
        const Strand *strand;
        const Part *part;
        Neighbours beside;
        double begins, ends; // in the strand's frames
        Yield heard;
    };
    const Strand *found[kVoices];
    Voice sounds[kVoices];
    const size_t all = voices(place_, found);
    bool moving = false;
    for (size_t i = 0; i < all; ++i) {
        const Strand &strand = *found[i];
        const size_t which = strand.heard(place_);
        const Part &part = strand.parts[which];
        Voice voice { &strand, &part, neighbours(strand, which), double(part.first - part.from), 0.0, {} };
        const auto &[before, follows, behind] = voice.beside;
        const int64_t end = which + 1 < strand.parts.size() ? follows->first : behind ? endOf(strand) : -1;
        voice.ends = end < 0 ? double(kNever) : double(end);
        voice.heard = yields(strand, which, std::max<int64_t>(end, 0));
        moving = moving || glides(part, strand.frame(place_), strand.frame(place_ + count)) || part.turns + rate_ * kFallMs / 1000 > place_
            || (before && strand.frame(place_) - voice.begins < double(voice.heard.rise))
            || (behind && voice.ends - strand.frame(place_ + count) < double(voice.heard.fall));
        sounds[i] = voice;
    }
    const auto at = [&](int64_t place) {
        double wanted = 0.0, is = 0.0;
        for (size_t i = 0; i < all; ++i) {
            const auto &[strand, part, beside, begins, ends, yielding] = sounds[i];
            const double since = strand->frame(place) - begins, left = ends - strand->frame(place);
            const double own = seenAt(*part, place), gain = own / part->cue.map.quieter();
            const auto against = [&](const Part &other) { return seenAt(other, place) / other.cue.map.quieter() / gain; };
            const double before = beside.before ? against(*beside.before) : 1.0;
            const double behind = beside.next ? against(*beside.next)
                : beside.behind ? beside.behind->seen.level / beside.behind->map.quieter() / gain : 1.0;
            const double heard = levelAt(*part, strand->frame(place)) * yielding.at(since, left), seen = own * yields(*part, before, behind).at(since, left);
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
            if (strand.joined && strand.parts.front().named > place_)
                count = std::min(count, strand.parts.front().named - place_);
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
            const Part &part = strand.parts[strand.part];
            const Cue &cue = part.cue;
            if (sounding == 1 && !fades && !strand.resampler && levelAt(part, double(strand.read)) == 1.0
                && !glides(part, double(strand.read), double(strand.read + 1))) {
                bool all = false, own = false;
                const int64_t held = cue.deck->waiting(all);
                if (alike(strand, held, all, own); cue.map.moves() && own)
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

VoiceLine::Aim Reel::voice(int64_t place) const
{
    VoiceLine::Aim aim;
    for (const Strand &strand : strands_)
        for (const Part &part : strand.parts)
            if (part.named <= place) {
                const double frame = strand.frame(place);
                const double second = part.cue.since + (frame - double(part.first - part.from)) / part.cue.deck->format().rate;
                const auto toneOf = [second](const VoiceLine *line) { return line ? line->at(second) : VoiceLine::Tone {}; };
                const Lines is = linesAt(part, frame);
                aim = { toneOf(is.was), toneOf(is.now), is.over };
            }
    return aim;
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
                if (switches(strand, part, row_[i])
                    || (i == 0 ? row_[i].level != part.cue.level || row_[i].map != part.cue.map : !row_[i].liesAs(part.cue)))
                    return true;
            }
    for (Strand &strand : strands_)
        for (Part &part : strand.parts)
            if (const size_t i = rowOf(part); i < row_.size()) {
                learn(strand, part, row_[i], strand.read);
                turn(part, row_[i]);
            }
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
                learn(strand, part, row_[i], strand.steps(place) / strand.up());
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
