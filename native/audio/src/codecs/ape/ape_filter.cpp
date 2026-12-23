#include "ape_filter.h"

#include <emmintrin.h>

#include <algorithm>

namespace srpss_audio {

namespace {

constexpr size_t kRoom = 4096; // results that are written behind each other before the last ones move to the front

__m128i load(const void *from) { return _mm_loadu_si128(static_cast<const __m128i *>(from)); }

template <int Side>
__m128i moved16(__m128i weights, const int16_t *steps)
{
    return Side > 0 ? _mm_add_epi16(weights, load(steps)) : _mm_sub_epi16(weights, load(steps));
}
template <int Side>
__m128i moved32(__m128i weights, const int32_t *steps)
{
    return Side > 0 ? _mm_add_epi32(weights, load(steps)) : _mm_sub_epi32(weights, load(steps));
}

// The sum of the past, each number times its weight. Then every weight moves by its step: up, down or, for Side 0, not.
// This one wraps at 32 bits.
template <int Side>
int64_t pass(const int16_t *past, [[maybe_unused]] const int16_t *steps, int16_t *weights, size_t taps)
{
    __m128i sum = _mm_setzero_si128(), other = sum;
    for (size_t i = 0; i < taps; i += 16) {
        const __m128i low = load(weights + i), high = load(weights + i + 8);
        sum = _mm_add_epi32(sum, _mm_madd_epi16(low, load(past + i)));
        other = _mm_add_epi32(other, _mm_madd_epi16(high, load(past + i + 8)));
        if constexpr (Side != 0) {
            _mm_storeu_si128(reinterpret_cast<__m128i *>(weights + i), moved16<Side>(low, steps + i));
            _mm_storeu_si128(reinterpret_cast<__m128i *>(weights + i + 8), moved16<Side>(high, steps + i + 8));
        }
    }
    sum = _mm_add_epi32(sum, other);
    sum = _mm_add_epi32(sum, _mm_shuffle_epi32(sum, 0x4E));
    return _mm_cvtsi128_si32(_mm_add_epi32(sum, _mm_shuffle_epi32(sum, 0xB1)));
}

// The same for 32 bit sound: every product wraps at 32 bits, their sum has 64. SSE2 widens no number with a sign, so each
// product is made positive by adding 2^31, and all of that comes off again at the end.
template <int Side>
int64_t pass(const int32_t *past, [[maybe_unused]] const int32_t *steps, int32_t *weights, size_t taps)
{
    const __m128i lift = _mm_set1_epi64x(0x80000000ll), low32 = _mm_set1_epi64x(0xFFFFFFFFll);
    __m128i sum = _mm_setzero_si128();
    for (size_t i = 0; i < taps; i += 4) {
        const __m128i weight = load(weights + i), number = load(past + i);
        const __m128i even = _mm_mul_epu32(weight, number);
        const __m128i odd = _mm_mul_epu32(_mm_srli_epi64(weight, 32), _mm_srli_epi64(number, 32));
        sum = _mm_add_epi64(sum, _mm_and_si128(_mm_add_epi64(even, lift), low32));
        sum = _mm_add_epi64(sum, _mm_and_si128(_mm_add_epi64(odd, lift), low32));
        if constexpr (Side != 0)
            _mm_storeu_si128(reinterpret_cast<__m128i *>(weights + i), moved32<Side>(weight, steps + i));
    }
    sum = _mm_add_epi64(sum, _mm_unpackhi_epi64(sum, sum));
    return _mm_cvtsi128_si64(sum) - int64_t(taps) * 0x80000000ll;
}

} // namespace

template <typename T>
ApeFilter<T>::ApeFilter(uint32_t taps, uint32_t shift)
    : taps_(taps), shift_(shift), at_(taps), weights_(taps), past_(taps + kRoom), steps_(taps + kRoom)
{
}

template <typename T>
void ApeFilter<T>::start()
{
    mean_ = 0;
    at_ = taps_;
    std::fill(weights_.begin(), weights_.end(), Small(0));
    std::fill_n(past_.begin(), taps_, Small(0));
    std::fill_n(steps_.begin(), taps_, Small(0));
}

template <typename T>
void ApeFilter<T>::run(T *sound, size_t count, ApeRules rules)
{
    using U = std::make_unsigned_t<T>;
    const int64_t half = int64_t(1) << (shift_ - 1);
    for (size_t i = 0; i < count; ++i, ++at_) {
        if (at_ == past_.size()) {
            std::copy(past_.end() - ptrdiff_t(taps_), past_.end(), past_.begin());
            std::copy(steps_.end() - ptrdiff_t(taps_), steps_.end(), steps_.begin());
            at_ = taps_;
        }
        const T error = sound[i];
        const Small *past = past_.data() + at_ - taps_, *steps = steps_.data() + at_ - taps_;
        const int64_t sum = error < 0 ? pass<1>(past, steps, weights_.data(), taps_)
            : error > 0               ? pass<-1>(past, steps, weights_.data(), taps_)
                                      : pass<0>(past, steps, weights_.data(), taps_);
        const int64_t rounded = rules.wide ? sum + half : int64_t(T(U(sum) + U(half)));
        const T result = T(U(error) + U(rounded >> shift_));
        sound[i] = result;

        // What its place will be worth when the weights learn from the next errors: more where it is loud for its time.
        past_[at_] = Small(std::clamp<T>(result, -32768, 32767));
        Small *step = steps_.data() + at_;
        if (rules.early) {
            step[0] = Small(result ? ((result >> 28) & 8) - 4 : 0);
            step[-4] = Small(step[-4] >> 1);
        } else {
            const T size = result < 0 ? T(U(0) - U(result)) : result;
            step[0] = Small(size > T(U(mean_) * 3)      ? ((result >> 25) & 64) - 32
                            : size > T(U(mean_) * 4) / 3 ? ((result >> 26) & 32) - 16
                            : size > 0                   ? ((result >> 27) & 16) - 8
                                                         : 0);
            mean_ = T(U(mean_) + U(T(U(size) - U(mean_)) / 16));
            step[-1] = Small(step[-1] >> 1);
            step[-2] = Small(step[-2] >> 1);
        }
        step[-8] = Small(step[-8] >> 1);
    }
}

template class ApeFilter<int32_t>;
template class ApeFilter<int64_t>;

} // namespace srpss_audio