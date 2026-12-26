#include "weighing.h"

#include <algorithm>

#include "filters.h"
#include "speakers.h"

namespace srpss_audio {

// The standard's own numbers.
const Weighing::Section Weighing::kShelf { 1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585 };
const Weighing::Section Weighing::kFloor { 1.0, -2.0, 1.0, -1.99004745483398, 0.99007225036621 };

// The same filter for another rate. It is taken back to the analogue one it was made from, by the bilinear transform, and
// made anew from that, so that the frequency in its middle stays where it is.
Weighing::Section Weighing::Section::at(uint32_t rate) const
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

Weighing::Weighing(const Format &format)
    : shelf_(kShelf.at(format.rate)), floor_(kFloor.at(format.rate)), weights_(format.channels, format.channels == 1 ? 2.0 : 1.0)
{
    // Those at the sides of the listener count more, and the bass channel not at all.
    const uint32_t speakers = arrangement(format), sides = speakers & (SideLeft | SideRight) ? SideLeft | SideRight : BackLeft | BackRight;
    size_t c = 0;
    for (uint32_t left = speakers; left; left &= left - 1, ++c) {
        const uint32_t speaker = left & (~left + 1);
        if (speaker & sides)
            weights_[c] = 1.41;
        else if (speaker == LowFrequency)
            weights_[c] = 0.0;
    }
}

template <bool Both>
void Weighing::pass(double *memory, double *sums, size_t channel, const double *frames, int64_t count) const
{
    const auto wide = [](double value) { return _mm_set1_pd(value); };
    const __m128d s0 = wide(shelf_.b0), s1 = wide(shelf_.b1), s2 = wide(shelf_.b2), s3 = wide(shelf_.a1), s4 = wide(shelf_.a2),
                  f0 = wide(floor_.b0), f1 = wide(floor_.b1), f2 = wide(floor_.b2), f3 = wide(floor_.a1), f4 = wide(floor_.a2);
    const size_t channels = weights_.size();
    __m128d one = _mm_loadu_pd(memory), two = _mm_loadu_pd(memory + 2), three = _mm_loadu_pd(memory + 4), four = _mm_loadu_pd(memory + 6),
            sum = _mm_loadu_pd(sums);
    for (const double *at = frames + channel, *end = at + size_t(count) * channels; at != end; at += channels) {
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
    _mm_storeu_pd(sums, sum);
}

void Weighing::pass(double *memory, double *sums, const double *frames, int64_t count) const
{
    const NoneTooSmall fast;
    for (size_t c = 0; c < weights_.size(); c += 2)
        c + 1 < weights_.size() ? pass<true>(memory + c * 4, sums + c, c, frames, count)
                                : pass<false>(memory + c * 4, sums + c, c, frames, count);
}

double Weighing::power(const double *sums, int64_t frames) const
{
    double all = 0.0;
    for (size_t c = 0; c < weights_.size(); ++c)
        all += weights_[c] * sums[c];
    return all / double(frames);
}

} // namespace srpss_audio
