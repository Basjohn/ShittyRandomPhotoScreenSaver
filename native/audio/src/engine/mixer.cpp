#include "mixer.h"

#include <algorithm>
#include <cstring>
#include <exception>

namespace srpss_audio {

namespace {

constexpr int64_t kAheadMs = 500; // how far the finished sound reaches
constexpr int64_t kFirstMs = 100; // of a track must be there before it is started
constexpr int64_t kLeadMs = 30;   // from now to the start of a new take. Doubled each time that was too short
constexpr int64_t kMostLeadMs = 240;
constexpr int64_t kFadeMs = 30;   // from an old take to a new one
constexpr int64_t kEdgeMs = 10;   // the short fade at a cut in the sound. As much is held back to be able to fade it
constexpr int64_t kGuardMs = 30;  // a track that is not there this long before it is due is too late
constexpr int64_t kLowMs = 30000; // of sound left: time to open the next track
constexpr int64_t kStep = 4096;
constexpr size_t kSegments = 32; // there is room for so many from the beginning: a sound that has to end needs no memory

// What a song's own numbers have been multiplied by for the Visualizers.
float levelOf(const Reel::Name &name) { return float(name.seen.level / name.quieter); }

// Whether the lane's last segment says all of this already.
bool saysOf(const Segment &last, const Reel::Name &name)
{
    return name.deck == last.deck && levelOf(name) == last.level
        && (name.seen.loudness ? *name.seen.loudness == last.loudness : std::isnan(last.loudness));
}

} // namespace

Mixer::Mixer(Render &render, Bell &bell, Bell &control)
    : render_(render), bell_(bell), control_(control)
{
    segments_.reserve(kSegments);
    thread_ = std::thread([this] { run(); });
}

Mixer::~Mixer()
{
    quit_.store(true);
    bell_.ring();
    thread_.join();
}

uint32_t Mixer::plan(Plan newest)
{
    uint32_t number = 0;
    {
        std::lock_guard lock(mutex_);
        newest.renew |= plan_.renew; // of a plan nobody has taken yet
        plan_ = std::move(newest);
        number = ++planned_;
        changed_ = false;
        row_.clear();
        heard_.store(0);
        low_.store(false);
    }
    bell_.ring();
    return number;
}

void Mixer::change(std::vector<Cue> row, Treatment treatment)
{
    {
        std::lock_guard lock(mutex_);
        if (planned_ != taken_) {
            plan_.row = std::move(row);
            plan_.treatment = std::move(treatment);
        } else {
            row_ = std::move(row);
            coming_ = std::move(treatment);
            changed_ = true;
        }
        low_.store(false);
    }
    bell_.ring();
}

void Mixer::ring(std::shared_ptr<Ring> wanted)
{
    {
        std::lock_guard lock(mutex_);
        wantedRing_ = std::move(wanted);
        otherRing_ = true;
    }
    bell_.ring();
}

std::vector<Segment> Mixer::segments()
{
    std::lock_guard lock(mutex_);
    return segments_;
}

void Mixer::run()
{
    watch::role = watch::Role::Mixer;
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        if (quit_.load())
            return;
        try {
            pass();
        } catch (const std::exception &) {
            giveUp();
        }
    }
}

void Mixer::pass()
{
    takeRing();
    takePlan();
    settleFates();
    takeRow();
    if (building_)
        build();
    const int64_t until = render_.position() + capacity_;
    if (Lane *lane = next_ ? next_ : live_)
        fill(*lane, until);
    if (next_ && live_ && live_ != next_)
        fill(*live_, until); // it is heard until the other one begins
    show();
    tell();
}

// There was no memory for what the newest plan needs, and what was made for it may be half done. What is mixed is heard, ends
// as before a track that comes too late, and silence follows until the control thread has made another plan.
void Mixer::giveUp()
{
    building_ = false;
    finish_.reset();
    ++turn_;
    lacked_.store(taken_);
    bell_.ring(); // a newer plan may be there already
    control_.ring();
}

void Mixer::takeRing()
{
    std::shared_ptr<Ring> wanted;
    {
        std::lock_guard lock(mutex_);
        if (!otherRing_)
            return;
        wanted = std::move(wantedRing_);
        otherRing_ = false;
    }
    if (wanted == ring_)
        return;
    ring_ = std::move(wanted); // the one before ends with it
    if (ring_)
        ring_->begin(format_);
    shownLive_ = shownNext_ = {};
}

void Mixer::takePlan()
{
    Plan newest;
    {
        std::lock_guard lock(mutex_);
        if (planned_ == taken_)
            return;
        newest = std::move(plan_);
        plan_ = {};
        taken_ = planned_;
    }
    if (newest.renew) {
        render_.offer(nullptr);
        live_ = next_ = nullptr;
        lanes_.clear();
        finish_.reset();
        if (!newest.row.empty()) {
            format_ = newest.stream;
            capacity_ = frames(kAheadMs);
        }
        if (ring_)
            ring_->begin(format_);
        shownLive_ = shownNext_ = {};
        std::lock_guard lock(mutex_);
        segments_.clear();
    }
    cues_ = std::move(newest.row);
    treatment_ = std::move(newest.treatment);
    lead_ = frames(kLeadMs);
    start_ = newest.frame;
    if (!cues_.empty()) {
        go();
    } else {
        building_ = false;
        finish_.reset();
        ++turn_;
    }
    control_.ring(); // the decks of the plan before are not needed any more
}

void Mixer::takeRow()
{
    if (next_ && !render_.still())
        return; // it will be heard in a moment, or refused: either rings
    // The beginning of the plan, which nobody has heard yet, is taken back until it is known whether another one is needed.
    // Else the render thread could begin it while that one is made from the same place, and the song would begin twice.
    const bool isFirst = finish_ && next_ && next_->take.number == taken_ && !isHeard();
    {
        std::lock_guard lock(mutex_);
        if (!changed_ || (isFirst && !render_.offer(nullptr))) // the second: it is begun in this moment, and that rings
            return;
        cues_.swap(row_);
        row_.clear();
        treatment_ = std::move(coming_);
        changed_ = false;
    }
    if (!finish_)
        return;
    if (building_ && jump_) {
        go(); // nothing of it is mixed yet
    } else if (finish_->change(cues_, treatment_)) {
        if (isFirst) {
            next_->take.fate.store(Take::Fate::Refused);
            next_ = nullptr;
            ready_.store(0);
        }
        again();
    } else if (isFirst) {
        render_.offer(&next_->take);
    }
    control_.ring();
}

// The plan from its beginning. From here on the finish's frames are for a take that is still to be built.
void Mixer::go()
{
    ++turn_;
    if (!finish_) {
        scratch_.assign(size_t(kStep) * format_.channels, 0.0);
        depths_.assign(size_t(kStep), 0);
        seen_.assign(scratch_.size(), 0.0f);
        finish_ = std::make_unique<Finish>(format_, capacity_);
    }
    finish_->begin(cues_, start_, treatment_);
    building_ = jump_ = true;
}

// The same place of the song, a moment from now: the future has changed, or its take came too late.
void Mixer::again()
{
    if (!isHeard())
        return go();
    finish_->warm(placeAt(*live_, render_.position())); // before the place is chosen: it may take longer than the lead
    const int64_t target = render_.position() + (render_.still() ? 0 : lead_);
    if (live_->done && target >= live_->take.ends.load()) {
        building_ = false; // it is over before that. The control thread goes on behind it
        return;
    }
    ++turn_;
    target_ = target;
    place_ = placeAt(*live_, target);
    finish_->back(place_);
    building_ = true;
    jump_ = false;
}

int64_t Mixer::placeAt(const Lane &lane, int64_t sound)
{
    int64_t place = 0;
    for (const Segment &segment : lane.segments)
        if (segment.sound >= lane.first && segment.sound <= sound)
            place = segment.place + (segment.rate ? sound - segment.sound : 0);
    return place;
}

void Mixer::settleFates()
{
    for (const auto &lane : lanes_)
        if (lane->take.fate.load() == Take::Fate::Playing)
            live_ = lane.get();
    if (next_ == live_)
        next_ = nullptr;
    if (next_ && next_->take.fate.load() == Take::Fate::Refused) {
        // Too late, or the player has come to stand since. The same once more, from the present.
        next_ = nullptr;
        refused_.fetch_add(1);
        if (live_)
            publish(*live_);
        if (!isHeard())
            ready_.store(0);
        if (!building_ && finish_) {
            lead_ = std::min(lead_ * 2, frames(kMostLeadMs));
            again();
        }
    }
    std::erase_if(lanes_, [this](const auto &lane) {
        const Take::Fate fate = lane->take.fate.load();
        return lane.get() != live_ && lane.get() != next_ && (fate == Take::Fate::Refused || fate == Take::Fate::Over);
    });
}

void Mixer::build()
{
    if (!finish_->enough(frames(kFirstMs)))
        return;
    bool alone = !live_ || render_.still(); // nothing is heard now, so there is nothing to fade over from
    int64_t now = render_.position();
    if (!jump_ && (alone ? target_ != now : target_ <= now)) {
        lead_ = std::min(lead_ * 2, frames(kMostLeadMs)); // the track's frames took so long to come
        again();
        if (!building_ || !finish_->enough(frames(kFirstMs)))
            return;
        alone = !live_ || render_.still();
        now = render_.position();
    }
    const int64_t begins = !jump_ ? target_ : now + (alone ? 0 : lead_), fade = alone ? 0 : frames(kFadeMs);
    const bool fresh = start_ == 0 && cues_.front().deck->part() == 0 && (jump_ || (alone && place_ == 0));
    auto lane = std::make_unique<Lane>(++made_, format_.channels, capacity_, begins, alone ? nullptr : &live_->take, taken_, fresh);
    lane->segments.reserve(kSegments);

    for (int64_t i = 0; i < fade; ++i) {
        double *to = lane->take.at(begins + i);
        const double *from = begins + i < live_->mixed ? live_->take.at(begins + i) : nullptr;
        const double level = 1.0 - double(i) / double(fade);
        for (uint32_t c = 0; c < format_.channels; ++c) {
            to[c] = from ? from[c] * level : 0.0;
            lane->seenAt(begins + i)[c] = from ? live_->seenAt(begins + i)[c] * float(level) : 0.0f;
        }
        *lane->take.depth(begins + i) = from ? kAltered : kSilence;
        *lane->take.quieter(begins + i) = from ? *live_->take.quieter(begins + i) : 1.0f;
    }
    if (fresh) {
        lane->mixed = begins + fade; // the old sound first goes, then the track starts as it was made
    } else {
        lane->blendUntil = begins + fade;
        lane->riseAt = begins;
        lane->riseFrames = alone ? frames(kEdgeMs) : fade;
    }
    if (live_)
        for (const Segment &segment : live_->segments)
            if (segment.sound < lane->mixed || (!jump_ && segment.sound == lane->mixed))
                lane->segments.push_back(segment);
    lane->first = jump_ ? lane->mixed : std::min(live_->first, lane->mixed);
    if (jump_) {
        mark(*lane, finish_->first(), finish_->begins());
        begins_.store(lane->mixed);
    } else {
        publish(*lane);
    }
    lane->turn = turn_;

    fill(*lane, lane->mixed + frames(kFirstMs)); // the rest when it is on its way: it must not come too late
    lanes_.push_back(std::move(lane));
    next_ = lanes_.back().get();
    if (Take *unseen = render_.offer(&next_->take))
        unseen->fate.store(Take::Fate::Refused);
    building_ = false;
    ready_.store(taken_);
    control_.ring();
}

// Brings a take up to frame `until`, or as far as its track's frames go.
void Mixer::fill(Lane &lane, int64_t until)
{
    if (lane.done)
        return;
    const int64_t now = render_.position();
    const bool fed = lane.turn == turn_;
    if (lane.stalled && fed && finish_->enough(frames(kFirstMs))) {
        lane.stalled = false;
        lane.riseAt = lane.mixed;
        lane.riseFrames = frames(kEdgeMs);
    }
    while (fed && !lane.stalled && lane.mixed < until) {
        const int64_t wanted = std::min({ until - lane.mixed, lane.take.run(lane.mixed), kStep });
        const Finish::Piece piece = finish_->mix(scratch_.data(), depths_.data(), seen_.data(), wanted);
        if (piece.frames == 0)
            break;
        const Segment &last = lane.segments.back();
        if (!saysOf(last, piece.name) || last.rate == 0 || last.sound < lane.first)
            mark(lane, piece.name, piece.place);
        write(lane, piece.frames, piece.quieter);
        limited_.fetch_add(uint64_t(piece.limited));
    }
    if (fed && finish_->over()) {
        lane.done = true;
        lane.mixed = std::max(lane.mixed, lane.blendUntil); // the old sound still fades to its end
        lane.take.last.store(lane.segments.back().deck);
        lane.take.ends.store(lane.mixed);
        lane.take.released.store(lane.mixed);
        return;
    }

    const int64_t due = now + frames(kGuardMs) + frames(kEdgeMs);
    if (!lane.stalled && lane.mixed < due && !render_.still()) {
        fadeOut(lane);
        lane.stalled = true; // before anything that may need memory: it fades once
        stalls_.fetch_add(1);
        Segment waits = lane.segments.back();
        waits.frame = waits.at(lane.mixed, format_.rate);
        waits.place += lane.mixed - waits.sound;
        waits.rate = 0;
        mark(lane, waits);
    }
    if (lane.stalled && lane.mixed < due)
        silence(lane, due);
    lane.take.released.store(std::max(lane.take.released.load(), lane.stalled ? lane.mixed : lane.mixed - frames(kEdgeMs)));
}

void Mixer::write(Lane &lane, int64_t count, double quieter)
{
    const uint32_t channels = format_.channels;
    const double *from = scratch_.data();
    const float *also = seen_.data();
    double *to = lane.take.at(lane.mixed);
    float *seen = lane.seenAt(lane.mixed);
    uint8_t *depth = lane.take.depth(lane.mixed);
    float *taken = lane.take.quieter(lane.mixed);
    const int64_t faded = std::max(lane.blendUntil, lane.riseAt + lane.riseFrames);
    const int64_t altered = std::clamp<int64_t>(faded - lane.mixed, 0, count);
    for (int64_t frame = lane.mixed; frame < lane.mixed + altered; ++frame) {
        const int64_t risen = frame - lane.riseAt;
        const double level = risen < lane.riseFrames ? double(risen) / double(lane.riseFrames) : 1.0;
        for (uint32_t c = 0; c < channels; ++c, ++to, ++seen) {
            *to = *from++ * level + (frame < lane.blendUntil ? *to : 0.0);
            *seen = *also++ * float(level) + (frame < lane.blendUntil ? *seen : 0.0f);
        }
        // Where two sounds of the same song lie over each other, so much is missing of it.
        *taken = frame < lane.blendUntil ? float(1.0 / ((1.0 - level) / double(*taken) + level / quieter)) : float(quieter);
        ++taken;
    }
    std::memcpy(to, from, size_t(count - altered) * channels * sizeof(double));
    std::memcpy(seen, also, size_t(count - altered) * channels * sizeof(float));
    std::fill_n(depth, altered, kAltered);
    std::copy(depths_.begin() + ptrdiff_t(altered), depths_.begin() + ptrdiff_t(count), depth + altered);
    std::fill_n(taken, count - altered, float(quieter));
    lane.mixed += count;
}

void Mixer::silence(Lane &lane, int64_t until)
{
    stalled_.fetch_add(uint64_t(until - lane.mixed));
    for (; lane.mixed < until; ++lane.mixed) {
        std::fill_n(lane.take.at(lane.mixed), format_.channels, 0.0);
        std::fill_n(lane.seenAt(lane.mixed), format_.channels, 0.0f);
        *lane.take.depth(lane.mixed) = kSilence;
        *lane.take.quieter(lane.mixed) = 1.0f;
    }
}

// What was held back fades to nothing.
void Mixer::fadeOut(Lane &lane)
{
    const int64_t first = std::max(lane.take.released.load(), lane.mixed - frames(kEdgeMs)), length = lane.mixed - first;
    for (int64_t i = 0; i < length; ++i) {
        double *samples = lane.take.at(first + i);
        float *seen = lane.seenAt(first + i);
        const double level = 1.0 - double(i + 1) / double(length);
        for (uint32_t c = 0; c < format_.channels; ++c) {
            samples[c] *= level;
            seen[c] *= float(level);
        }
        *lane.take.depth(first + i) = kAltered;
    }
}

// What is heard from the lane's next frame on.
void Mixer::mark(Lane &lane, const Reel::Name &name, int64_t place)
{
    mark(lane, { 0, name.track, name.frame, name.rate, place, name.deck, levelOf(name),
                 name.seen.loudness.value_or(std::numeric_limits<float>::quiet_NaN()) });
}

void Mixer::mark(Lane &lane, Segment is)
{
    is.sound = lane.mixed;
    lane.segments.push_back(is);
    // Segments nobody can hear any more are dropped, two seconds late for outputs that are slow.
    const int64_t past = render_.position() - 2 * int64_t(format_.rate);
    while (lane.segments.size() > 1 && lane.segments[1].sound < past)
        lane.segments.erase(lane.segments.begin());
    if (!next_ || &lane != live_) // else the newer take has already said what comes
        publish(lane);
}

void Mixer::publish(const Lane &lane)
{
    {
        std::lock_guard lock(mutex_);
        segments_ = lane.segments;
    }
    control_.ring(); // a part of the state has changed
}

// Brings the ring up to what will be heard, as far as that is certain, and tells the time. A take that is offered counts as
// the future at once. When it was refused, or another one has come in its place, what it had said is taken back.
void Mixer::show()
{
    if (!ring_)
        return;
    const auto is = [](const Lane *lane) { return lane ? Shown { lane->serial, lane->take.begins } : Shown {}; };
    const Shown live = is(live_), next = is(next_), gone = shownNext_;
    for (const Shown &one : { live, next })
        if (one.serial && one.serial != shownLive_.serial && one.serial != gone.serial)
            ring_->back(one.begins);
    if (gone.serial && gone.serial != live.serial && gone.serial != next.serial)
        ring_->back(gone.begins);
    shownLive_ = live;
    shownNext_ = next;
    for (;;) {
        const int64_t wanted = ring_->written();
        Lane *lane = next_ && (!live_ || wanted >= next_->take.begins) ? next_ : live_;
        if (!lane)
            break;
        int64_t until = lane->take.released.load();
        if (next_ && lane != next_)
            until = std::min(until, next_->take.begins);
        const int64_t place = std::max({ wanted, lane->take.begins, lane->mixed - capacity_ });
        if (place >= until)
            break;
        ring_->write(place, lane->seenAt(place), std::min(until - place, lane->take.run(place)), lane->segments);
    }
    ring_->tell(render_.clock(), render_.now());
}

// What the control thread is waiting for: that the next track is heard, that it is time to open one, or that one is done
// with.
void Mixer::tell()
{
    uint64_t heard = 0;
    if (isHeard())
        for (const Segment &segment : live_->segments)
            if (segment.sound >= live_->first && segment.sound < render_.position())
                heard = segment.deck;
    const int64_t left = finish_ ? finish_->left() : -1;
    const size_t holds = finish_ ? finish_->holds() : 0;
    const bool isLow = left >= 0 && left < frames(kLowMs);
    bool news = holds < holds_; // a deck nobody needs any more
    holds_ = holds;
    {
        std::lock_guard lock(mutex_);
        if (planned_ == taken_ && !changed_) { // else it would be said of a row that is over
            news = news || heard_.load() != heard || low_.load() != isLow;
            heard_.store(heard);
            low_.store(isLow);
        }
    }
    if (news)
        control_.ring();
}

} // namespace srpss_audio
