#include "mixer.h"

#include <algorithm>
#include <cstring>

namespace srpss_audio {

namespace {

constexpr int64_t kAheadMs = 500; // how far the finished sound reaches
constexpr int64_t kFirstMs = 100; // of a track must be unpacked before it is started
constexpr int64_t kLeadMs = 30;   // from now to the start of a new take. Doubled each time that was too short
constexpr int64_t kMostLeadMs = 240;
constexpr int64_t kFadeMs = 30;   // from an old take to a new one
constexpr int64_t kEdgeMs = 10;   // the short fade at a cut in the sound. As much is held back to be able to fade it
constexpr int64_t kGuardMs = 30;  // a track that is not there this long before it is due is too late
constexpr int64_t kStep = 4096;

} // namespace

Mixer::Mixer(Render &render, Bell &bell, Bell &control)
    : render_(render), bell_(bell), control_(control), thread_([this] { run(); })
{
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
    }
    bell_.ring();
    return number;
}

std::vector<Segment> Mixer::segments()
{
    std::lock_guard lock(mutex_);
    return segments_;
}

void Mixer::run()
{
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        if (quit_.load())
            return;
        takePlan();
        settleFates();
        if (building_)
            build();
        if (Lane *lane = next_ ? next_ : live_)
            fill(*lane);
        if (next_ && live_ && live_ != next_)
            fill(*live_); // it is heard until the other one begins
    }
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
        if (newest.deck) {
            format_ = newest.deck->format();
            capacity_ = frames(kAheadMs);
            scratch_.assign(size_t(kStep) * format_.channels, 0.0);
        }
        std::lock_guard lock(mutex_);
        segments_.clear();
    }
    deck_ = std::move(newest.deck);
    lead_ = frames(kLeadMs);
    start_ = newest.frame;
    if (deck_) {
        go(start_, newest.seek);
    } else {
        building_ = false;
        ++turn_;
    }
    control_.ring(); // the deck of the plan before is not needed any more
}

// From here on the deck's frames are for a take that is still to be built.
void Mixer::go(int64_t frame, bool seek)
{
    ++turn_;
    if (seek)
        deck_->seek(frame);
    frame_ = frame;
    building_ = true;
}

void Mixer::settleFates()
{
    for (const auto &lane : lanes_)
        if (lane->take.fate.load() == Take::Fate::Playing)
            live_ = lane.get();
    if (next_ == live_)
        next_ = nullptr;
    if (next_ && next_->take.fate.load() == Take::Fate::Refused) {
        // Too late, or the player has come to stand since. The same plan once more, from the present.
        next_ = nullptr;
        refused_.fetch_add(1);
        ready_.store(0);
        if (!building_ && deck_) {
            lead_ = std::min(lead_ * 2, frames(kMostLeadMs));
            go(start_, true);
        }
    }
    std::erase_if(lanes_, [this](const auto &lane) {
        const Take::Fate fate = lane->take.fate.load();
        return lane.get() != live_ && lane.get() != next_ && (fate == Take::Fate::Refused || fate == Take::Fate::Over);
    });
}

void Mixer::build()
{
    bool all = false;
    if (deck_->waiting(all) < frames(kFirstMs) && !all)
        return;
    const bool alone = !live_ || render_.still(); // nothing is heard now, so there is nothing to fade over from
    const int64_t begins = render_.position() + (alone ? 0 : lead_), fade = alone ? 0 : frames(kFadeMs);
    const bool fresh = start_ == 0;
    auto lane = std::make_unique<Lane>(format_.channels, capacity_, begins, alone ? nullptr : &live_->take, taken_, fresh);

    for (int64_t i = 0; i < fade; ++i) {
        double *to = lane->take.at(begins + i);
        const double *from = begins + i < live_->mixed ? live_->take.at(begins + i) : nullptr;
        const double level = 1.0 - double(i) / double(fade);
        for (uint32_t c = 0; c < format_.channels; ++c)
            to[c] = from ? from[c] * level : 0.0;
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
            if (segment.sound < lane->mixed)
                lane->segments.push_back(segment);
    mark(*lane, deck_->id(), start_, true);
    lane->turn = turn_;

    fill(*lane);
    next_ = lane.get();
    lanes_.push_back(std::move(lane));
    if (Take *unseen = render_.offer(&next_->take))
        unseen->fate.store(Take::Fate::Refused);
    building_ = false;
    ready_.store(taken_);
    control_.ring();
}

// Brings a take up to half a second ahead, or as far as its track's frames go.
void Mixer::fill(Lane &lane)
{
    if (lane.done)
        return;
    const int64_t now = render_.position();
    const bool fed = lane.turn == turn_;
    bool all = false;
    int64_t waiting = fed ? deck_->waiting(all) : 0;

    if (lane.stalled && waiting > 0 && (all || waiting >= frames(kFirstMs))) {
        lane.stalled = false;
        lane.riseAt = lane.mixed;
        lane.riseFrames = frames(kEdgeMs);
        mark(lane, deck_->id(), frame_, true);
    }
    while (!lane.stalled && waiting > 0 && lane.mixed < now + capacity_) {
        const int64_t wanted = std::min({ now + capacity_ - lane.mixed, lane.take.run(lane.mixed), kStep });
        const int64_t got = deck_->mix(scratch_.data(), wanted);
        write(lane, got);
        frame_ += got;
        waiting = deck_->waiting(all);
    }
    if (fed && all && waiting == 0) {
        lane.done = true;
        lane.mixed = std::max(lane.mixed, lane.blendUntil); // the old sound still fades to its end
        lane.take.ends.store(lane.mixed);
        lane.take.released.store(lane.mixed);
        return;
    }

    const int64_t due = now + frames(kGuardMs) + frames(kEdgeMs);
    if (!lane.stalled && waiting == 0 && lane.mixed < due && !render_.still()) {
        fadeOut(lane);
        lane.stalled = true;
        stalls_.fetch_add(1);
        const Segment last = lane.segments.back();
        mark(lane, last.track, last.frame + (last.moving ? lane.mixed - last.sound : 0), false);
    }
    if (lane.stalled && lane.mixed < due)
        silence(lane, due);
    lane.take.released.store(std::max(lane.take.released.load(), lane.stalled ? lane.mixed : lane.mixed - frames(kEdgeMs)));
}

void Mixer::write(Lane &lane, int64_t count)
{
    const uint32_t channels = format_.channels;
    const double *from = scratch_.data();
    double *to = lane.take.at(lane.mixed);
    if (lane.mixed >= std::max(lane.blendUntil, lane.riseAt + lane.riseFrames)) {
        std::memcpy(to, from, size_t(count) * channels * sizeof(double));
    } else {
        for (int64_t frame = lane.mixed; frame < lane.mixed + count; ++frame) {
            const int64_t risen = frame - lane.riseAt;
            const double level = risen < lane.riseFrames ? double(risen) / double(lane.riseFrames) : 1.0;
            for (uint32_t c = 0; c < channels; ++c, ++to)
                *to = *from++ * level + (frame < lane.blendUntil ? *to : 0.0);
        }
    }
    lane.mixed += count;
}

void Mixer::silence(Lane &lane, int64_t until)
{
    stalled_.fetch_add(uint64_t(until - lane.mixed));
    for (; lane.mixed < until; ++lane.mixed)
        std::fill_n(lane.take.at(lane.mixed), format_.channels, 0.0);
}

// What was held back fades to nothing.
void Mixer::fadeOut(Lane &lane)
{
    const int64_t first = std::max(lane.take.released.load(), lane.mixed - frames(kEdgeMs)), length = lane.mixed - first;
    for (int64_t i = 0; i < length; ++i) {
        double *samples = lane.take.at(first + i);
        for (uint32_t c = 0; c < format_.channels; ++c)
            samples[c] *= 1.0 - double(i + 1) / double(length);
    }
}

// What is heard from the lane's next frame on.
void Mixer::mark(Lane &lane, uint64_t track, int64_t frame, bool moving)
{
    lane.segments.push_back({ lane.mixed, track, frame, moving });
    // Segments nobody can hear any more are dropped, two seconds late for outputs that are slow.
    const int64_t past = render_.position() - 2 * int64_t(format_.rate);
    while (lane.segments.size() > 1 && lane.segments[1].sound < past)
        lane.segments.erase(lane.segments.begin());
    if (next_ && &lane == live_)
        return; // the newer take has already said what comes
    std::lock_guard lock(mutex_);
    segments_ = lane.segments;
}

} // namespace srpss_audio
