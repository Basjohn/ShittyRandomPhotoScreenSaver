#include "meter.h"

#include <algorithm>
#include <cmath>

namespace srpss_audio {

namespace {

constexpr double kQuietest = -70.0; // LUFS. What is no louder counts nowhere
constexpr double kStep = 0.1;      // LU

// Of pieces that count, those less than 10 LU below the mean of all of them make the loudness. `power(i)` and `count(i)`
// say how loud the pieces are and how many there are of that loudness.
template <typename Power, typename Count>
std::optional<double> gated(size_t pieces, const Power &power, const Count &count)
{
    const auto mean = [&](double least) {
        double sum = 0.0, all = 0.0;
        for (size_t i = 0; i < pieces; ++i)
            if (power(i) > least)
                sum += power(i) * count(i), all += count(i);
        return all > 0.0 ? sum / all : 0.0;
    };
    const double all = mean(0.0);
    return all > 0.0 ? std::optional(Weighing::toLoudness(mean(all / 10.0))) : std::nullopt;
}

} // namespace

std::optional<double> loudnessOf(const LoudnessCounts &counts)
{
    std::array<double, std::tuple_size_v<LoudnessCounts>> powers;
    for (size_t i = 0; i < powers.size(); ++i)
        powers[i] = Weighing::toPower(kQuietest + (double(i) + 0.5) * kStep);
    return gated(counts.size(), [&](size_t i) { return powers[i]; }, [&](size_t i) { return double(counts[i]); });
}

void Meter::begin(const Format &format)
{
    if (format.rate == format_.rate && format.channels == format_.channels && arrangement(format) == arrangement(format_))
        return;
    finish();
    format_ = format;
    map_.emplace(format, Format { format.rate, 2, FrontLeft | FrontRight, SampleType::F64, 64, false });
    if (map_->moves())
        map_.reset();
    mixed_.resize(map_ ? size_t(kMostFed) * 2 : 0);
    own_.begin(format.rate, format.channels);
    both_.begin(format.rate, map_ ? 2 : 0);

    ear_ = Weighing(format);
    memory_.assign(ear_.remembers(), 0.0);
    sums_.assign(ear_.squares(), 0.0);
    frame_ = tenth_ = begins_ = 0;
    high_ = 0.0;
    ends_ = (int64_t(format.rate) + 5) / 10;
}

void Meter::feed(const double *frames, int64_t count)
{
    if (map_) {
        map_->apply(frames, mixed_.data(), count);
        both_.feed(mixed_.data(), count);
    }
    while (count > 0) {
        const int64_t part = std::min(count, ends_ - frame_);
        own_.feed(frames, part);
        ear_.pass(memory_.data(), sums_.data(), frames, part);
        frames += part * format_.channels;
        count -= part;
        frame_ += part;
        if (frame_ == ends_)
            closeTenth(ends_ - begins_);
    }
}

// A tenth of a second is over, and with it a piece of the last four.
void Meter::closeTenth(int64_t frames)
{
    last_[closed_ % 4] = ear_.power(sums_.data(), frames);
    noteHalf(last_[closed_ % 4], frames);
    std::fill(sums_.begin(), sums_.end(), 0.0);
    if (const double all = (last_[0] + last_[1] + last_[2] + last_[3]) / 4.0; ++closed_ >= 4 && all > Weighing::toPower(kQuietest))
        powers_.push_back(all);
    ++tenth_;
    begins_ = ends_;
    ends_ = ((tenth_ + 1) * format_.rate + 5) / 10;
}

// Of a tenth of a second, or of what there is of the last one.
void Meter::noteHalf(double power, int64_t frames)
{
    const double seconds = double(frames) / format_.rate;
    const auto which = size_t((before_ + (double(begins_) + 0.5 * double(frames)) / format_.rate) * 2.0);
    if (which >= halves_.size())
        halves_.resize(which + 1);
    Half &half = halves_[which];
    half.power += power * seconds;
    half.seconds += seconds;
    noteHigh(half);
}

void Meter::noteHigh(Half &half)
{
    const double high = own_.highest();
    half.peak = std::max(half.peak, high);
    high_ = std::max(high_, high);
}

void Meter::finish()
{
    if (!format_.usable())
        return;
    own_.finish();
    if (const int64_t left = frame_ - begins_; left > 0)
        noteHalf(ear_.power(sums_.data(), left), left);
    else if (!halves_.empty())
        noteHigh(halves_.back());
    before_ += double(frame_) / format_.rate;
    both_.finish();
    peak_ = std::max(peak_, high_);
    mixture_ = std::max(mixture_, map_ ? both_.highest() * map_->quieter() : high_);
    format_ = {};
}

std::optional<double> Meter::loudness() const
{
    return gated(powers_.size(), [this](size_t i) { return powers_[i]; }, [](size_t) { return 1.0; });
}

LoudnessCounts Meter::counts() const
{
    LoudnessCounts counts {};
    for (const double power : powers_)
        ++counts[size_t(std::clamp((Weighing::toLoudness(power) - kQuietest) / kStep, 0.0, double(counts.size() - 1)))];
    return counts;
}

std::vector<uint8_t> Meter::line() const
{
    const auto number = [](double steps) { return uint8_t(std::clamp(steps, 0.0, 255.0)); };
    const double least = ofLine(0), step = ofLine(1) - least;
    std::vector<uint8_t> all;
    for (const Half &half : halves_) {
        const double loud = half.power > 0.0 ? Weighing::toLoudness(half.power / half.seconds) : least;
        all.push_back(number(std::round((loud - least) / step)));
        all.push_back(number(std::ceil((20.0 * std::log10(half.peak + 1e-30) - least) / step)));
    }
    return all;
}

} // namespace srpss_audio
