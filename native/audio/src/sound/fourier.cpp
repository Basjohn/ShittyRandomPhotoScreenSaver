#include "fourier.h"

#include <algorithm>
#include <cmath>

#include "filters.h"

namespace srpss_audio {

namespace {

// Two complex numbers multiplied, each as its real and its imaginary part.
__m128d times(__m128d a, __m128d b)
{
    const __m128d real = _mm_unpacklo_pd(b, b), imaginary = _mm_xor_pd(_mm_unpackhi_pd(b, b), _mm_set_pd(0.0, -0.0));
    return _mm_add_pd(_mm_mul_pd(a, real), _mm_mul_pd(_mm_shuffle_pd(a, a, 1), imaginary));
}

std::vector<double> halfSine(size_t size)
{
    std::vector<double> all(size);
    for (size_t i = 0; i < size; ++i)
        all[i] = std::sin(kPi * (double(i) + 0.5) / double(size));
    return all;
}

std::vector<double> turnsOf(size_t size)
{
    std::vector<double> all(2 * size);
    for (size_t i = 0; i < size; ++i) {
        all[2 * i] = std::cos(2.0 * kPi * double(i) / double(size));
        all[2 * i + 1] = -std::sin(2.0 * kPi * double(i) / double(size));
    }
    return all;
}

} // namespace

int64_t Fourier::hopOf(uint32_t rate) { return int64_t(1) << std::clamp(int(std::lround(std::log2(rate / 46050.0))) + 10, 5, 20); }

Fourier::Fourier(size_t size_) : size(size_), window(halfSine(size_)), turns_(turnsOf(size_)) { }

// Four parts at once.
void Fourier::transform(std::vector<double> &values, std::vector<double> &room) const
{
    const double *from = values.data();
    double *to = room.data();
    size_t length = size, step = 1;
    for (; length > 2; length /= 4, step *= 4) {
        const size_t part = length / 4;
        for (size_t p = 0; p < part; ++p) {
            const __m128d once = _mm_loadu_pd(turns_.data() + 2 * p * step), twice = _mm_loadu_pd(turns_.data() + 4 * p * step),
                          thrice = _mm_loadu_pd(turns_.data() + 6 * p * step);
            for (size_t q = 0; q < step; ++q) {
                const double *const at = from + 2 * (q + step * p);
                const __m128d a = _mm_loadu_pd(at), b = _mm_loadu_pd(at + 2 * step * part), c = _mm_loadu_pd(at + 4 * step * part),
                              d = _mm_loadu_pd(at + 6 * step * part);
                const __m128d sum = _mm_add_pd(a, c), less = _mm_sub_pd(a, c), other = _mm_add_pd(b, d), apart = _mm_sub_pd(b, d);
                const __m128d turned = _mm_xor_pd(_mm_shuffle_pd(apart, apart, 1), _mm_set_pd(0.0, -0.0)); // by i
                double *const out = to + 2 * (q + 4 * step * p);
                _mm_storeu_pd(out, _mm_add_pd(sum, other));
                _mm_storeu_pd(out + 2 * step, times(_mm_sub_pd(less, turned), once));
                _mm_storeu_pd(out + 4 * step, times(_mm_sub_pd(sum, other), twice));
                _mm_storeu_pd(out + 6 * step, times(_mm_add_pd(less, turned), thrice));
            }
        }
        from = to;
        to = to == room.data() ? values.data() : room.data();
    }
    if (length == 2) {
        for (size_t q = 0; q < step; ++q) {
            const __m128d a = _mm_loadu_pd(from + 2 * q), b = _mm_loadu_pd(from + 2 * (q + step));
            _mm_storeu_pd(to + 2 * q, _mm_add_pd(a, b));
            _mm_storeu_pd(to + 2 * (q + step), _mm_sub_pd(a, b));
        }
        from = to;
    }
    if (from != values.data())
        values.swap(room);
}

} // namespace srpss_audio
