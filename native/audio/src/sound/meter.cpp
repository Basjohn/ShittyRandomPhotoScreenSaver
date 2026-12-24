#include "meter.h"

#include <algorithm>
#include <cmath>

#include "filters.h"

namespace srpss_audio {

namespace {

constexpr double kOffset = 0.691;  // the filters raise 1 kHz by so many dB
constexpr double kQuietest = -70.0; // LUFS. What is no louder counts nowhere
constexpr double kStep = 0.1;      // LU

double toPower(double loudness) { return std::pow(10.0, (loudness + kOffset) / 10.0); }
double toLoudness(double power) { return 10.0 * std::log10(power) - kOffset; }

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
    return all > 0.0 ? std::optional(toLoudness(mean(all / 10.0))) : std::nullopt;
}

} // namespace

std::optional<double> loudnessOf(const LoudnessCounts &counts)
{
    std::array<double, std::tuple_size_v<LoudnessCounts>> powers;
    for (size_t i = 0; i < powers.size(); ++i)
        powers[i] = toPower(kQuietest + (double(i) + 0.5) * kStep);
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

void TruePeak::finish()
{
    const std::vector<double> silence(size_t(kTaps - 1) * channels_, 0.0);
    feed(silence.data(), kTaps - 1);
}

// The standard's own numbers.
const Meter::Section Meter::kShelf { 1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585 };
const Meter::Section Meter::kFloor { 1.0, -2.0, 1.0, -1.99004745483398, 0.99007225036621 };

// The same filter for another rate. It is taken back to the analogue one it was made from, by the bilinear transform, and
// made anew from that, so that the frequency in its middle stays where it is.
Meter::Section Meter::Section::at(uint32_t rate) const
{
    if (rate == 48000)
        return *this;
    const double here = std::sqrt((1.0 + a1 + a2) / (1.0 - a1 + a2)); // the tangent of half the angle its middle turns by
    const double there = std::tan(std::min(std::atan(here) * 48000.0 / rate, 0.49 * kPi)), share = here / there;
    const auto moved = [share](double p0, double p1, double p2, double (&to)[3]) {
        const double square = (p0 - p1 + p2) * share * share, single = 2.0 * (p0 - p2) * share, none = p0 + p1 + p2;
        to[0] = square + single + none, to[1] = 2.0 * (none - square), to[2] = square - single + none;
    };
    double b[3], a[3];
    moved(b0, b1, b2, b);
    moved(1.0, a1, a2, a);
    return { b[0] / a[0], b[1] / a[0], b[2] / a[0], a[1] / a[0], a[2] / a[0] };
}

void Meter::begin(const Format &format)
{
    if (format.rate == format_.rate && format.channels == format_.channels && arrangement(format) == arrangement(format_))
        return;
    finish();
    format_ = format;
    const uint32_t speakers = arrangement(format), channels = format.channels;
    map_.emplace(format, Format { format.rate, 2, FrontLeft | FrontRight, SampleType::F64, 64, false });
    if (map_->moves())
        map_.reset();
    mixed_.resize(map_ ? size_t(kMostFed) * 2 : 0);
    own_.begin(format.rate, channels);
    both_.begin(format.rate, map_ ? 2 : 0);

    shelf_ = kShelf.at(format.rate);
    floor_ = kFloor.at(format.rate);
    memory_.assign((size_t(channels) + 1) / 2 * 8, 0.0);
    sums_.assign((size_t(channels) + 1) / 2 * 2, 0.0);
    weights_.assign(channels, channels == 1 ? 2.0 : 1.0);
    // Those at the sides of the listener count more, and the bass channel not at all.
    const uint32_t sides = speakers & (SideLeft | SideRight) ? SideLeft | SideRight : BackLeft | BackRight;
    size_t c = 0;
    for (uint32_t left = speakers; left; left &= left - 1, ++c) {
        const uint32_t speaker = left & (~left + 1);
        if (speaker & sides)
            weights_[c] = 1.41;
        else if (speaker == LowFrequency)
            weights_[c] = 0.0;
    }
    frame_ = tenth_ = begins_ = 0;
    ends_ = (int64_t(format.rate) + 5) / 10;
}

template <bool Both>
void Meter::weigh(uint32_t channel, const double *frames, int64_t count)
{
    const auto wide = [](double value) { return _mm_set1_pd(value); };
    const __m128d s0 = wide(shelf_.b0), s1 = wide(shelf_.b1), s2 = wide(shelf_.b2), s3 = wide(shelf_.a1), s4 = wide(shelf_.a2),
                  f0 = wide(floor_.b0), f1 = wide(floor_.b1), f2 = wide(floor_.b2), f3 = wide(floor_.a1), f4 = wide(floor_.a2);
    double *const memory = memory_.data() + size_t(channel) * 4;
    __m128d one = _mm_loadu_pd(memory), two = _mm_loadu_pd(memory + 2), three = _mm_loadu_pd(memory + 4), four = _mm_loadu_pd(memory + 6),
            sum = _mm_loadu_pd(sums_.data() + channel);
    for (const double *at = frames + channel, *end = at + count * format_.channels; at != end; at += format_.channels) {
        const __m128d in = Both ? _mm_loadu_pd(at) : _mm_load_sd(at);
        const __m128d bright = _mm_add_pd(_mm_mul_pd(s0, in), one);
        one = _mm_add_pd(_mm_sub_pd(_mm_mul_pd(s1, in), _mm_mul_pd(s3, bright)), two);
        two = _mm_sub_pd(_mm_mul_pd(s2, in), _mm_mul_pd(s4, bright));
        const __m128d out = _mm_add_pd(_mm_mul_pd(f0, bright), three);
        three = _mm_add_pd(_mm_sub_pd(_mm_mul_pd(f1, bright), _mm_mul_pd(f3, out)), four);
        four = _mm_sub_pd(_mm_mul_pd(f2, bright), _mm_mul_pd(f4, out));
        sum = _mm_add_pd(sum, _mm_mul_pd(out, out));
    }
    _mm_storeu_pd(memory, one), _mm_storeu_pd(memory + 2, two), _mm_storeu_pd(memory + 4, three), _mm_storeu_pd(memory + 6, four);
    _mm_storeu_pd(sums_.data() + channel, sum);
}

void Meter::feed(const double *frames, int64_t count)
{
    own_.feed(frames, count);
    if (map_) {
        map_->apply(frames, mixed_.data(), count);
        both_.feed(mixed_.data(), count);
    }
    const NoneTooSmall fast;
    while (count > 0) {
        const int64_t part = std::min(count, ends_ - frame_);
        for (uint32_t c = 0; c < format_.channels; c += 2)
            c + 1 < format_.channels ? weigh<true>(c, frames, part) : weigh<false>(c, frames, part);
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
    double power = 0.0;
    for (size_t c = 0; c < weights_.size(); ++c)
        power += weights_[c] * sums_[c];
    std::fill(sums_.begin(), sums_.end(), 0.0);
    last_[closed_ % 4] = power / double(frames);
    if (const double all = (last_[0] + last_[1] + last_[2] + last_[3]) / 4.0; ++closed_ >= 4 && all > toPower(kQuietest))
        powers_.push_back(all);
    ++tenth_;
    begins_ = ends_;
    ends_ = ((tenth_ + 1) * format_.rate + 5) / 10;
}

void Meter::finish()
{
    if (!format_.usable())
        return;
    own_.finish();
    both_.finish();
    peak_ = std::max(peak_, own_.highest());
    mixture_ = std::max(mixture_, map_ ? both_.highest() * map_->quieter() : own_.highest());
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
        ++counts[size_t(std::clamp((toLoudness(power) - kQuietest) / kStep, 0.0, double(counts.size() - 1)))];
    return counts;
}

} // namespace srpss_audio
