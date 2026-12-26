#include "night.h"

#include <algorithm>
#include <bit>
#include <cmath>

namespace srpss_audio {

namespace {

constexpr int64_t kNoted = 4096; // what is remembered is noted every so many frames

// In dB and against the whole song.
constexpr double kPart = 0.5;     // of the way to it
constexpr double kMostUp = 12.0;
constexpr double kQuiet = -30.0;  // what is quieter is lifted less,
constexpr double kSilent = -42.0; // and this not at all
constexpr double kSudden = 4.0;   // a place that is louder than the last seconds by more is loud at once, but for so much

// Seconds.
constexpr double kStep = 0.025;  // at most
constexpr double kSlow = 2.0;    // the loudness of a place: one that is over falls by 2.2 dB in a second, the gain by half
constexpr double kQuick = 0.15;  // and of a moment
constexpr double kPause = 0.15;  // so much of it is silence and no gap between two notes
constexpr double kRest = 0.3;    // silence for so long, and what was before says little about what comes
constexpr double kTire = 2.0;    // in silence the lift goes
constexpr double kWake = 0.3;    // and with the sound it comes back
constexpr double kGlide = 0.23;  // before a loud place it takes so long to go down
constexpr double kTurn = 1.0;    // Night Mode comes or goes

double decibels(double power) { return 10.0 * std::log10(power + 1e-30); }

int64_t stepOf(uint32_t rate) { return std::clamp(int64_t(std::bit_floor(uint64_t(kStep * rate))), int64_t(1), kNoted); }

} // namespace

Night::Night(const Format &format)
    : stream(format), step_(stepOf(format.rate)), ear_(format), slow_(std::exp(-double(step_) / (kSlow * format.rate))),
      quick_(std::exp(-double(step_) / (kQuick * format.rate))), rests_(std::exp(-double(step_) / (kRest * format.rate))),
      tires_(std::exp(-double(step_) / (kTire * format.rate))), wakes_(double(step_) / (kWake * format.rate)),
      turns_(double(step_) / (kTurn * format.rate)), most_(2.0 * kMostUp * double(step_) / (kGlide * format.rate)),
      glides_(std::max<int64_t>(std::llround(kGlide * format.rate / double(step_)), 1)),
      pause_(std::max<int64_t>(std::llround(kPause * format.rate / double(step_)), 1))
{
}

double Night::hear(double *remembered, const double *frames, double whole) const
{
    double *const squares = remembered + ear_.remembers();
    double &slow = squares[ear_.squares()], &weight = (&slow)[1], &quick = (&slow)[2], &tired = (&slow)[3], &still = (&slow)[4];
    std::fill(squares, squares + ear_.squares(), 0.0);
    ear_.pass(remembered, squares, frames, step_);
    const double strong = ear_.power(squares, step_) / Weighing::toPower(whole);
    quick = quick * quick_ + strong * (1.0 - quick_);
    still = decibels(strong) > kSilent ? 0.0 : still + 1.0; // steps of silence, one after the other
    if (still < double(pause_)) {
        slow = slow * slow_ + strong * (1.0 - slow_);
        weight = weight * slow_ + 1.0 - slow_;
        tired = std::max(tired - wakes_, 0.0);
    } else { // it says nothing about how loud the song is, and its own loudness stays what it was
        slow *= rests_;
        weight *= rests_;
        tired = 1.0 - (1.0 - tired) * tires_;
    }
    if (weight < 1e-30)
        return 0.0;
    const double loud = std::max(decibels(slow / weight), decibels(quick) - kSudden), gain = -kPart * loud;
    return gain <= 0.0 ? gain : std::min(gain, kMostUp) * std::clamp((loud - kSilent) / (kQuiet - kSilent), 0.0, 1.0) * (1.0 - tired);
}

void NightLevels::begin(std::shared_ptr<const Night> night, int64_t kept)
{
    night_ = std::move(night);
    kept_ = kept;
    isWanted_ = isAwake_ = night_ != nullptr;
    given_ = -1;
    prepare();
}

// Nothing was heard yet, and nothing given.
void NightLevels::prepare()
{
    heard_ = 0;
    if (!night_)
        return;
    const size_t steps = size_t(kept_ / night_->step() + night_->steps()) + 4;
    asked_.assign(steps, 0.0);
    knots_.assign(steps, {});
    memory_.assign(night_->remembers(), 0.0);
    notes_.assign(memory_.size() * size_t(kept_ / kNoted + 2), 0.0);
}

double *NightLevels::noted(int64_t place) { return notes_.data() + size_t(place / kNoted) * memory_.size() % notes_.size(); }

void NightLevels::back(const std::shared_ptr<const Night> &night, int64_t place, int64_t held)
{
    isWanted_ = night != nullptr;
    if (night && !night_) {
        night_ = night;
        prepare();
    }
    if (!night_)
        return;
    const int64_t last = place / night_->step() + 1; // what has come out before that frame was on its way to this gain
    if (isAwake_) {
        given_ = std::min(given_, last);
    } else {
        for (int64_t i = std::max(given_, last - int64_t(knots_.size())) + 1; i <= last; ++i)
            knot(i) = {};
        given_ = last;
    }
    isAwake_ = isWanted_ || knot(given_).share > 0.0;
    if (!isAwake_)
        return;
    if (const int64_t from = place / kNoted * kNoted; heard_ < from) {
        heard_ = from; // it has slept
        std::fill(memory_.begin(), memory_.end(), 0.0);
        std::copy(memory_.begin(), memory_.end(), noted(heard_));
    } else if (heard_ > held) {
        heard_ = held / kNoted * kNoted;
        std::copy_n(noted(heard_), memory_.size(), memory_.begin());
    }
    give();
}

void NightLevels::hear(const double *frames, double whole)
{
    asked_[size_t(heard_ / night_->step()) % asked_.size()] = night_->hear(memory_.data(), frames, whole);
    heard_ += night_->step();
    if (heard_ % kNoted == 0)
        std::copy(memory_.begin(), memory_.end(), noted(heard_));
    give();
}

// Settles every gain that nothing can change any more which is still to be heard.
void NightLevels::give()
{
    while (isAwake_ && (given_ + 1 + night_->steps()) * night_->step() <= heard_) {
        const int64_t first = given_ + 1;
        double sum = 0.0;
        for (int64_t i = first; i < first + night_->glides_; ++i)
            sum += asked_[size_t(i) % asked_.size()];
        Knot next { sum / double(night_->glides_), isWanted_ ? 1.0 : 0.0 };
        if (given_ >= 0) {
            const Knot &before = knot(given_);
            if (before.share > 0.0)
                next.gain = std::clamp(next.gain, before.gain - night_->most_, before.gain + night_->most_);
            next.share = isWanted_ ? std::min(before.share + night_->turns_, 1.0) : std::max(before.share - night_->turns_, 0.0);
        }
        next.level = std::pow(10.0, next.share * next.gain / 20.0);
        knot(first) = next;
        given_ = first;
        isAwake_ = isWanted_ || next.share > 0.0;
    }
}

bool NightLevels::changes(int64_t place) const
{
    return night_ && (level(place / night_->step()) != 1.0 || level(place / night_->step() + 1) != 1.0);
}

void NightLevels::pass(double *frames, uint32_t channels, int64_t count, int64_t place) const
{
    for (int64_t i = std::max<int64_t>(-place, 0); night_ && i < count;) {
        const int64_t length = night_->step(), which = (place + i) / length, since = place - which * length;
        const int64_t until = std::min(count, length - since);
        const double from = level(which), to = level(which + 1);
        if (from == 1.0 && to == 1.0) {
            i = until;
            continue;
        }
        for (; i < until; ++i) {
            const double now = from + (to - from) * (double(since + i) / double(length));
            for (size_t at = size_t(i) * channels, end = at + channels; at < end; ++at)
                frames[at] *= now;
        }
    }
}

} // namespace srpss_audio
