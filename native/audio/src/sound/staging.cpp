#include "staging.h"

#include <bit>

#include "speakers.h"

namespace srpss_audio {

namespace {

constexpr double kHalf = 0.70710678118654752440; // of the power: what the speaker map gives of a speaker that is not there
constexpr double kMostLevel = 24.0;     // dB
constexpr double kMostDistance = 10.0;  // metres
constexpr double kLeastCrossover = 40.0, kMostCrossover = 200.0; // Hz
constexpr double kSoundTravels = 343.0; // metres a second
constexpr double kBoost = 3.16227766016837933; // 10 dB
constexpr double kEar = 700.0;          // Hz: above it the head keeps ever more of one side's sound from the other ear
constexpr double kForgotten = 36.0;     // the natural logarithm of 313 dB: what is left of the crossfeed's memory is nothing
constexpr double kDown = 100.0;         // dB: what a filter for a part of a frame may lack
constexpr double kGateSeconds = 0.03;   // from a song that is spread to one that has speakers of its own

// How far a song in stereo that reaches full scale goes at most behind a part of the stage: measured on ten recordings and
// on the same pressed until they are nearly square waves. The filters could do more, but no music is made for them.
constexpr double kReachLows = 1.1, kReachHighs = 1.4, kReachCrossfeed = 0.7, kReachFront = 1.45, kReachCentre = 2.0;

constexpr uint32_t kFront = FrontLeft | FrontRight, kBack = BackLeft | BackRight, kSides = SideLeft | SideRight;
constexpr uint32_t kLefts = FrontLeft | BackLeft | SideLeft | FrontLeftOfCenter;
constexpr uint32_t kRights = FrontRight | BackRight | SideRight | FrontRightOfCenter;

uint32_t mirrored(uint32_t speaker)
{
    constexpr uint32_t pairs[] = { kFront, kBack, kSides, FrontLeftOfCenter | FrontRightOfCenter };
    for (const uint32_t pair : pairs)
        if (speaker & pair)
            return pair & ~speaker;
    return speaker;
}

double level(double decibels) { return std::pow(10.0, decibels / 20.0); }

// The row once more, `ahead` frames later.
void wait(Past &past, std::vector<double> &row, int64_t count, int64_t ahead)
{
    std::copy_n(row.begin(), count, past.more(size_t(count)));
    std::copy_n(past.end() - count - ahead, count, row.begin());
}

} // namespace

Reason refusal(const Room &room)
{
    const auto within = [](double value, double least, double most) { return value >= least && value <= most; }; // and is a number
    for (size_t i = 0; i < Room::kPlaces; ++i) {
        const Room::Place &place = room.places[i];
        if (!within(place.level, -kMostLevel, kMostLevel))
            return unsupported("A speaker is made at most 24 dB louder or quieter.");
        if (!within(place.distance, 0.0, kMostDistance))
            return unsupported("A speaker stands at most 10 metres away.");
        if (!place.there && ((kFront >> i) & 1))
            return unsupported("The two speakers in front are always there.");
    }
    if (room.crossover != 0.0 && !within(room.crossover, kLeastCrossover, kMostCrossover))
        return unsupported("Bass is what lies below a frequency between 40 and 200 Hz.");
    if (!within(room.balance, -1.0, 1.0))
        return unsupported("A balance lies between -1, all to the left, and 1.");
    if (!within(room.crossfeed, 0.0, 1.0))
        return unsupported("A crossfeed lies between 0 and 1.");
    return {};
}

uint32_t speakersOf(const Room &room, const Format &stream)
{
    const uint32_t device = arrangement(stream);
    uint32_t there = device;
    // Where a device has two pairs behind the front one and the listener one, it is the back one's.
    const uint32_t pair = device & kBack ? kBack : kSides;
    switch (room.kind) {
    case Room::Kind::AsTheDeviceSays: break;
    case Room::Kind::Headphones:
    case Room::Kind::Stereo: there &= kFront; break;
    case Room::Kind::StereoAndBass: there &= kFront | LowFrequency; break;
    case Room::Kind::Four: there &= kFront | pair; break;
    case Room::Kind::Five: there &= kFront | FrontCenter | LowFrequency | pair; break;
    case Room::Kind::Seven: there &= kFront | FrontCenter | LowFrequency | kBack | kSides; break;
    }
    for (size_t i = 0; i < Room::kPlaces; ++i)
        if (!room.places[i].there)
            there &= ~(1u << i);
    return (there & kFront) == kFront ? there : device; // a device without a front pair is what it says
}

Staging::Staging(const Room &wish, const Format &format) : room(wish), stream(format)
{
    const uint32_t there = speakersOf(room, stream);
    if ((there & kFront) != kFront) { // nobody knows what stands where
        nothing_ = copies_ = true;
        return;
    }
    place(there);
    delay();
    measure();
}

// What every speaker has to do.
void Staging::place(uint32_t there)
{
    const uint32_t device = arrangement(stream);
    const auto channelOf = [device](uint32_t speaker) { return uint32_t(std::popcount(device & (speaker - 1))); };
    for (uint32_t left = there; left; left &= left - 1) {
        const uint32_t speaker = left & (~left + 1);
        Outlet outlet;
        outlet.channel = channelOf(speaker);
        outlet.to = channelOf(room.swapped && (there & mirrored(speaker)) ? mirrored(speaker) : speaker);
        outlet.side = speaker == LowFrequency ? Side::Bass : speaker & kLefts ? Side::Left : speaker & kRights ? Side::Right : Side::Middle;
        outlet.front = speaker & kFront;
        outlet.around = speaker & (kBack | kSides) && (there & mirrored(speaker));
        if (const auto bit = size_t(std::countr_zero(speaker)); bit < Room::kPlaces)
            outlet.level = level(room.places[bit].level);
        if (speaker == FrontLeft)
            left_ = outlets_.size();
        if (speaker == FrontRight)
            right_ = outlets_.size();
        if (speaker == FrontCenter)
            centre_ = outlets_.size();
        if (speaker == LowFrequency)
            bass_ = outlets_.size();
        if (outlet.around && outlet.side == Side::Left)
            ++around_;
        outlets_.push_back(outlet);
    }
    everywhere_ = room.upmix == Room::Upmix::Everywhere && around_ > 0;
    if (room.upmix == Room::Upmix::Surround && (centre_ || around_ > 0))
        surround_.emplace(stream.rate);
    const double pairs = double(around_) * kHalf;
    room_ = pairs / (1.0 + pairs); // so it is as loud behind the listener as in front
    crossfeed_ = room.crossfeed > 0.0 && outlets_.size() == 2;
    falls_ = std::exp(-2.0 * kPi * kEar / stream.rate);
    feed_ = room.crossfeed / 2.0 * (1.0 - falls_);

    toBass_ = room.boosted ? 1.0 / kBoost : 1.0;
    for (Outlet &outlet : outlets_) {
        outlet.relieved = room.crossover > 0.0 && outlet.side != Side::Bass && (bass_ || !outlet.front);
        if (outlet.relieved && !lows_)
            lows_.emplace(room.crossover, stream.rate);
    }
    // What is spread to small speakers has no lows, also where the front keeps its own.
    for (Outlet &outlet : outlets_)
        outlet.parted = outlet.relieved || (lows_ && outlet.front && (everywhere_ || surround_));
}

// The nearer speakers wait for the farthest one. A part of a frame counts: at 44.1 kHz half of one is 4 millimetres, and
// two speakers that are off by so much lose 2.4 dB at 20 kHz where both are heard.
void Staging::delay()
{
    const auto distanceOf = [this](size_t i) {
        const uint32_t device = arrangement(stream);
        uint32_t left = device;
        for (uint32_t channel = outlets_[i].channel; channel > 0; --channel)
            left &= left - 1;
        const auto bit = size_t(std::countr_zero(left));
        return bit < Room::kPlaces ? room.places[bit].distance : 0.0;
    };
    double farthest = 0.0;
    for (size_t i = 0; i < outlets_.size(); ++i)
        farthest = std::max(farthest, distanceOf(i));
    const double edge = std::min(20000.0, 0.907 * stream.rate / 2.0); // up to here a filter for a part of a frame is true
    const uint32_t taps = tapsFor(kDown, 1.0 - 2.0 * edge / stream.rate);
    for (size_t i = 0; i < outlets_.size(); ++i) {
        if (distanceOf(i) == 0.0)
            continue;
        const double late = (farthest - distanceOf(i)) / kSoundTravels * stream.rate, whole = std::ceil(late - 1e-6);
        outlets_[i].late = int64_t(whole);
        latest_ = std::max(latest_, outlets_[i].late);
        if (const double rest = whole - late; rest > 1e-6) {
            taps_ = taps;
            outlets_[i].between.resize(taps);
            lowPass(outlets_[i].between.data(), taps, 1.0, rest, kDown);
        }
    }
}

// How much quieter all of it has to be, how far it looks ahead, and whether it does anything at all.
void Staging::measure()
{
    double most = 1.0;
    bool even = true;
    for (Outlet &outlet : outlets_) {
        double reach = 1.0; // a song that only has a channel for this speaker goes as far
        if (outlet.side == Side::Bass && lows_)
            reach = std::max(reach, 2.0 * kReachLows * toBass_);
        else if (outlet.relieved && (outlet.front || (everywhere_ && outlet.around)))
            reach = kReachHighs;
        if (outlet.front && surround_)
            reach = kReachFront;
        if (outlet.front && crossfeed_)
            reach = 1.0 + kReachCrossfeed * room.crossfeed;
        if (surround_ && centre_ && &outlet == &outlets_[*centre_])
            reach = kReachCentre;
        most = std::max(most, reach * outlet.level);
        even = even && outlet.level == 1.0 && outlet.late == 0 && outlet.between.empty();
    }
    quieter_ = most;
    for (Outlet &outlet : outlets_)
        outlet.level /= most;
    copies_ = even && most == 1.0 && !room.mono && room.balance == 0.0 && !crossfeed_ && !lows_ && !surround_;
    nothing_ = copies_ && !room.swapped && !everywhere_;
    ahead_ = (lows_ ? lows_->ahead() : 0) + (surround_ ? surround_->ahead() : 0) + taps_ / 2;
    memory_ = (lows_ ? lows_->memory() : 0) + (surround_ ? surround_->memory() : 0) + latest_ + taps_
        + (crossfeed_ ? int64_t(kForgotten / (2.0 * kPi * kEar) * stream.rate) : 0);
}

Stage::Stage(std::shared_ptr<const Staging> staging)
    : staging_(std::move(staging)), sounds_(staging_->outlets_.size(), Row(size_t(kMostFed)))
{
    constexpr auto kMost = size_t(kMostFed);
    const Staging &is = *staging_;
    const size_t count = sounds_.size();
    for (Row *row : { &gate_, &lows_, &left_, &right_, &shares_[0], &shares_[1], &shares_[2] })
        row->assign(kMost, 0.0);
    if (is.lows_) {
        trails_.resize(count);
        parting_.resize(count);
        for (size_t i = 0; i < count; ++i)
            if (is.outlets_[i].parted)
                is.lows_->begin(trails_[i], kMost);
            else
                parting_[i].begin(size_t(is.lows_->ahead()) + kMost, kMost);
        gates_.begin(size_t(is.lows_->ahead()) + kMost, kMost);
    }
    if (is.surround_) {
        is.surround_->begin(trail_);
        spreading_.resize(count);
        for (Past &past : spreading_)
            past.begin(size_t(is.surround_->ahead()) + kMost, kMost);
    }
    if (is.latest_ > 0 || is.taps_ > 0) {
        waiting_.resize(count);
        for (Past &past : waiting_)
            past.begin(size_t(is.latest_ + is.taps_) + kMost, kMost);
    }
}

void Stage::pass(double *remembered, double *frames, const uint8_t *own, int64_t count, int64_t place)
{
    const NoneTooSmall guard;
    const Staging &is = *staging_;
    const size_t channels = is.stream.channels;
    for (size_t i = 0; i < sounds_.size(); ++i)
        for (int64_t k = 0; k < count; ++k)
            sounds_[i][size_t(k)] = frames[size_t(k) * channels + is.outlets_[i].channel];
    if (is.everywhere_ || is.surround_) {
        const double step = 1.0 / (kGateSeconds * is.stream.rate);
        double &gate = remembered[1]; // 1: closed, 2: open. 0: nothing has come yet
        for (int64_t k = 0; k < count; ++k) {
            gate = gate == 0.0 ? (own[k] ? 1.0 : 2.0) : own[k] ? std::max(gate - step, 1.0) : std::min(gate + step, 2.0);
            gate_[size_t(k)] = gate - 1.0;
        }
    }
    sides(remembered, count);
    if (is.lows_)
        part(count, place);
    if (is.everywhere_ || is.surround_)
        spread(count, place);
    give(frames, count);
}

// Both sides alike, one of them quieter, and a little of each for the other ear.
void Stage::sides(double *remembered, int64_t count)
{
    const Staging &is = *staging_;
    const auto n = size_t(count);
    const double toLeft = 1.0 - std::max(is.room.balance, 0.0), toRight = 1.0 - std::max(-is.room.balance, 0.0);
    for (size_t i = 0; is.room.mono && i + 1 < sounds_.size(); ++i) // the two of a pair lie side by side
        if (is.outlets_[i].side == Staging::Side::Left && is.outlets_[i + 1].side == Staging::Side::Right)
            for (size_t k = 0; k < n; ++k)
                sounds_[i][k] = sounds_[i + 1][k] = (sounds_[i][k] + sounds_[i + 1][k]) / 2.0;
    for (size_t i = 0; is.room.balance != 0.0 && i < sounds_.size(); ++i)
        if (const auto side = is.outlets_[i].side; side == Staging::Side::Left || side == Staging::Side::Right)
            for (size_t k = 0; k < n; ++k)
                sounds_[i][k] *= side == Staging::Side::Left ? toLeft : toRight;
    if (!is.crossfeed_)
        return;
    // Only what the sides do not share is changed, so what sits in the middle keeps its tone to the last bit.
    double &over = remembered[0];
    for (size_t k = 0; k < n; ++k) {
        over = is.falls_ * over + is.feed_ * (sounds_[is.left_][k] - sounds_[is.right_][k]);
        sounds_[is.left_][k] -= over;
        sounds_[is.right_][k] += over;
    }
}

// The lows go where they can be heard. What is taken from one speaker is given to another, so all of it together is the sound.
void Stage::part(int64_t count, int64_t place)
{
    const Staging &is = *staging_;
    const auto n = size_t(count);
    std::vector<double> *const front[] = { &sounds_[is.left_], &sounds_[is.right_] };
    for (size_t i = 0; i < sounds_.size(); ++i)
        if (!is.outlets_[i].parted)
            wait(parting_[i], sounds_[i], count, is.lows_->ahead());
    wait(gates_, gate_, count, is.lows_->ahead());
    for (size_t i = 0; i < sounds_.size(); ++i) {
        const Staging::Outlet &outlet = is.outlets_[i];
        Row &sound = sounds_[i];
        if (!outlet.parted)
            continue;
        is.lows_->pass(trails_[i], sound.data(), sound.data(), lows_.data(), count, place);
        Row &highs = i == is.right_ ? right_ : left_;
        if (outlet.front)
            for (size_t k = 0; k < n; ++k)
                highs[k] = sound[k] - lows_[k];
        if (!outlet.relieved)
            continue;
        for (size_t k = 0; k < n; ++k)
            sound[k] -= lows_[k];
        if (is.bass_) {
            for (size_t k = 0; k < n; ++k)
                sounds_[*is.bass_][k] += lows_[k] * is.toBass_;
        } else if (outlet.side == Staging::Side::Middle) {
            for (Row *row : front)
                for (size_t k = 0; k < n; ++k)
                    (*row)[k] += lows_[k] / 2.0;
        } else {
            Row &to = *front[outlet.side == Staging::Side::Right];
            for (size_t k = 0; k < n; ++k)
                to[k] += lows_[k];
        }
    }
}

// The front pair for the speakers that a song in stereo knows nothing of.
void Stage::spread(int64_t count, int64_t place)
{
    const Staging &is = *staging_;
    const auto n = size_t(count);
    if (!is.lows_) {
        std::copy_n(sounds_[is.left_].begin(), n, left_.begin());
        std::copy_n(sounds_[is.right_].begin(), n, right_.begin());
    }
    for (size_t k = 0; k < n; ++k)
        left_[k] *= gate_[k], right_[k] *= gate_[k];
    const auto around = [&](const Row &left, const Row &right, double share) {
        for (size_t i = 0; i < sounds_.size(); ++i)
            if (is.outlets_[i].around) {
                const Row &from = is.outlets_[i].side == Staging::Side::Left ? left : right;
                for (size_t k = 0; k < n; ++k)
                    sounds_[i][k] += from[k] * share;
            }
    };
    if (is.everywhere_)
        return around(left_, right_, 1.0);

    is.surround_->pass(trail_, left_.data(), right_.data(), { shares_[0].data(), shares_[1].data(), shares_[2].data() }, count, place,
                       is.centre_.has_value(), is.room_);
    for (size_t i = 0; i < sounds_.size(); ++i)
        wait(spreading_[i], sounds_[i], count, is.surround_->ahead());
    // The front gives away what the others get, by the weights that it would come back with: in two speakers it is the song.
    for (size_t k = 0; k < n; ++k) {
        sounds_[is.left_][k] -= shares_[0][k] + shares_[1][k];
        sounds_[is.right_][k] -= shares_[0][k] + shares_[2][k];
    }
    if (is.centre_)
        for (size_t k = 0; k < n; ++k)
            sounds_[*is.centre_][k] += shares_[0][k] / kHalf;
    if (is.around_ > 0)
        around(shares_[1], shares_[2], 1.0 / (double(is.around_) * kHalf));
}

// Every speaker at its level and in its time.
void Stage::give(double *frames, int64_t count)
{
    const Staging &is = *staging_;
    const size_t channels = is.stream.channels;
    std::fill_n(frames, size_t(count) * channels, 0.0);
    for (size_t i = 0; i < sounds_.size(); ++i) {
        const Staging::Outlet &outlet = is.outlets_[i];
        Row &sound = sounds_[i];
        if (!waiting_.empty()) {
            std::copy_n(sound.begin(), count, waiting_[i].more(size_t(count)));
            const double *const now = waiting_[i].end() - count - is.taps_ / 2 - outlet.late;
            const auto taps = ptrdiff_t(outlet.between.size());
            if (taps == 0)
                std::copy_n(now, count, sound.begin());
            else if (std::all_of(now - taps / 2 + 1, now + count + taps / 2, [](double value) { return value == 0.0; }))
                std::fill_n(sound.begin(), count, 0.0);
            else
                for (int64_t k = 0; k < count; ++k)
                    sound[size_t(k)] = dot(now + k - taps / 2 + 1, outlet.between.data(), size_t(taps));
        }
        for (int64_t k = 0; k < count; ++k)
            frames[size_t(k) * channels + outlet.to] = sound[size_t(k)] * outlet.level;
    }
}

} // namespace srpss_audio
