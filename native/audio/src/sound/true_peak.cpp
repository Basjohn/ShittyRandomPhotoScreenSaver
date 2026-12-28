#include "true_peak.h"

#include <algorithm>
#include <cmath>
#include <utility>

#include "filters.h"

namespace srpss_audio {

void TruePeak::begin(uint32_t rate, uint32_t channels)
{
    channels_ = channels;
    const uint32_t times = rate < 80000 ? 4 : rate < 160000 ? 2 : 1;
    weights_.resize(size_t(times - 1) * kTaps);
    most_ = 0.0;
    for (uint32_t place = 1; place < times; ++place) {
        double row[kTaps], sizes = 0.0;
        lowPass(row, kTaps, 1.0, double(place) / times, 50.0);
        for (uint32_t k = 0; k < kTaps; ++k) {
            weights_[(place - 1) * kTaps + k] = float(row[k]);
            sizes += std::abs(row[k]);
        }
        most_ = std::max(most_, sizes * 1.0001); // the sums are rounded
    }
    lines_.assign(channels * (kTaps - 1 + size_t(kMostFed)), 0.0f);
    places_.resize(size_t(kMostFed));
    highest_ = 0.0f;
}

void TruePeak::feed(const double *frames, int64_t count, float *between, double least)
{
    const NoneTooSmall fast;
    const __m128 size = _mm_castsi128_ps(_mm_set1_epi32(0x7FFFFFFF)); // without the sign
    between = between ? between : places_.data();
    std::fill_n(between, count, 0.0f);
    for (uint32_t c = 0; c < channels_; ++c) {
        float *const line = lines_.data() + c * (kTaps - 1 + size_t(kMostFed)), *const fresh = line + kTaps - 1;
        float high = 0.0f;
        for (int64_t i = 0; i < count; ++i) {
            fresh[i] = float(frames[i * channels_ + c]);
            high = std::max(high, std::abs(fresh[i]));
        }
        highest_ = std::max(highest_, high);
        for (uint32_t i = 0; i < kTaps - 1; ++i)
            high = std::max(high, std::abs(line[i]));
        const bool rests = double(high) * most_ <= least;
        for (const float *weights = weights_.data(), *end = weights + weights_.size(); weights != end && !rests; weights += kTaps) {
            int64_t i = 0;
            for (; i + 4 <= count; i += 4) {
                __m128 sum = _mm_setzero_ps();
                for (uint32_t k = 0; k < kTaps; ++k)
                    sum = _mm_add_ps(sum, _mm_mul_ps(_mm_set1_ps(weights[k]), _mm_loadu_ps(line + i + k)));
                _mm_storeu_ps(between + i, _mm_max_ps(_mm_loadu_ps(between + i), _mm_and_ps(sum, size)));
            }
            for (; i < count; ++i) { // the same sums, so that nothing depends on where a piece ends
                float sum = 0.0f;
                for (uint32_t k = 0; k < kTaps; ++k)
                    sum += weights[k] * line[i + k];
                between[i] = std::max(between[i], std::abs(sum));
            }
        }
        std::copy_n(line + count, kTaps - 1, line);
    }
    for (int64_t i = 0; i < count; ++i)
        highest_ = std::max(highest_, between[i]);
}

double TruePeak::highest() { return std::exchange(highest_, 0.0f); }

void TruePeak::finish()
{
    const std::vector<double> silence(size_t(kTaps - 1) * channels_, 0.0);
    feed(silence.data(), kTaps - 1);
}

} // namespace srpss_audio
