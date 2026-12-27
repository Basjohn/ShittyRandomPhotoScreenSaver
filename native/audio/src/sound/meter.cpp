#include "meter.h"

#include <algorithm>
#include <cmath>
#include <utility>

#include "filters.h"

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

void TruePeak::begin(uint32_t rate, uint32_t channels)
{
    channels_ = channels;
    const uint32_t times = rate < 80000 ? 4 : rate < 160000 ? 2 : 1;
    weights_.resize(size_t(times - 1) * kTaps);
    for (uint32_t place = 1; place < times; ++place) {
        double row[kTaps];
        lowPass(row, kTaps, 1.0, double(place) / times, 50.0);
        std::transform(row, row + kTaps, weights_.begin() + ptrdiff_t((place - 1) * kTaps), [](double weight) { return float(weight); });
    }
    lines_.assign(channels * (kTaps - 1 + size_t(kMostFed)), 0.0f);
    highest_ = 0.0f;
}

void TruePeak::feed(const double *frames, int64_t count)
{
    const NoneTooSmall fast;
    const __m128 size = _mm_castsi128_ps(_mm_set1_epi32(0x7FFFFFFF)); // without the sign
    for (uint32_t c = 0; c < channels_; ++c) {
        float *const line = lines_.data() + c * (kTaps - 1 + size_t(kMostFed)), *const fresh = line + kTaps - 1;
        for (int64_t i = 0; i < count; ++i) {
            fresh[i] = float(frames[i * channels_ + c]);
            highest_ = std::max(highest_, std::abs(fresh[i]));
        }
        for (const float *weights = weights_.data(), *end = weights + weights_.size(); weights != end; weights += kTaps) {
            __m128 highest = _mm_setzero_ps();
            int64_t i = 0;
            for (; i + 4 <= count; i += 4) {
                __m128 sum = _mm_setzero_ps();
                for (uint32_t k = 0; k < kTaps; ++k)
                    sum = _mm_add_ps(sum, _mm_mul_ps(_mm_set1_ps(weights[k]), _mm_loadu_ps(line + i + k)));
                highest = _mm_max_ps(highest, _mm_and_ps(sum, size));
            }
            float four[4];
            _mm_storeu_ps(four, highest);
            highest_ = std::max(highest_, *std::max_element(four, four + 4));
            for (; i < count; ++i) { // the same sums, so that nothing depends on where a piece ends
                float sum = 0.0f;
                for (uint32_t k = 0; k < kTaps; ++k)
                    sum += weights[k] * line[i + k];
                highest_ = std::max(highest_, std::abs(sum));
            }
        }
        std::copy_n(line + count, kTaps - 1, line);
    }
}

double TruePeak::highest() { return std::exchange(highest_, 0.0f); }

void TruePeak::finish()
{
    const std::vector<double> silence(size_t(kTaps - 1) * channels_, 0.0);
    feed(silence.data(), kTaps - 1);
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
