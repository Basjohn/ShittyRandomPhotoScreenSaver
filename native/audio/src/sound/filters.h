#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

#include <emmintrin.h> // SSE2, which every x86-64 has: the same numbers on every machine

namespace srpss_audio {

// What the filters share.

constexpr double kPi = 3.14159265358979323846;

// The modified Bessel function of the first kind, of order 0.
inline double bessel(double x)
{
    double sum = 1.0, term = 1.0;
    for (int k = 1; term > sum * 1e-17; ++k) {
        term *= x * x / 4.0 / (double(k) * k);
        sum += term;
    }
    return sum;
}

// Kaiser's rule: so many numbers has a filter that falls by `down` dB within `fall`, a part of the rate. A multiple of four.
inline uint32_t tapsFor(double down, double fall) { return (uint32_t(std::ceil((down - 7.95) / (14.36 * fall))) + 3) / 4 * 4; }

// The numbers of a low pass that give a sound's value `behind` a frame, 0 to 1, from the `taps` frames around it: as many up
// to that frame as behind it. `middle` of its fall, 1 is half the rate. A sound that does not move stays exactly where it is.
inline void lowPass(double *weights, uint32_t taps, double middle, double behind, double down)
{
    const double half = taps / 2.0, beta = 0.1102 * (down - 8.7), whole = bessel(beta);
    double sum = 0.0;
    for (uint32_t i = 0; i < taps; ++i) {
        const double t = double(i) - half + 1.0 - behind, x = kPi * middle * t, edge = 1.0 - (t / half) * (t / half);
        const double sinc = std::abs(x) < 1e-9 ? 1.0 : std::sin(x) / x;
        weights[i] = edge > 0.0 ? middle * sinc * bessel(beta * std::sqrt(edge)) / whole : 0.0;
        sum += weights[i];
    }
    for (uint32_t i = 0; i < taps; ++i)
        weights[i] /= sum;
}

// `count` is a multiple of four.
inline double dot(const double *a, const double *b, size_t count)
{
    __m128d even = _mm_setzero_pd(), odd = _mm_setzero_pd();
    for (size_t i = 0; i < count; i += 4) {
        even = _mm_add_pd(even, _mm_mul_pd(_mm_loadu_pd(a + i), _mm_loadu_pd(b + i)));
        odd = _mm_add_pd(odd, _mm_mul_pd(_mm_loadu_pd(a + i + 2), _mm_loadu_pd(b + i + 2)));
    }
    even = _mm_add_pd(even, odd);
    return _mm_cvtsd_f64(_mm_add_sd(even, _mm_unpackhi_pd(even, even)));
}

// A filter that is given silence rings on ever more quietly, and the processor needs a hundred times as long for numbers
// below 1e-308. While this lives, those are nothing.
class NoneTooSmall {
public:
    NoneTooSmall() : before_(_mm_getcsr()) { _mm_setcsr(before_ | 0x8040u); }
    ~NoneTooSmall() { _mm_setcsr(before_); }
    NoneTooSmall(const NoneTooSmall &) = delete;
    NoneTooSmall &operator=(const NoneTooSmall &) = delete;

private:
    const unsigned int before_;
};

// The last numbers of a row in one piece, the newest behind the others.
class Past {
public:
    // Silence so far. From now on `kept` numbers lie before those that come.
    void begin(size_t kept, size_t most)
    {
        kept_ = kept;
        most_ = most;
        all_.assign(2 * (kept + most), 0.0);
        end_ = kept;
    }
    // Room for so many more, at most `most`.
    double *more(size_t count)
    {
        if (end_ + count > all_.size()) {
            std::copy(all_.begin() + ptrdiff_t(end_ - kept_), all_.begin() + ptrdiff_t(end_), all_.begin());
            end_ = kept_;
        }
        end_ += count;
        return all_.data() + end_ - count;
    }
    void add(double value) { *more(1) = value; }
    const double *end() const { return all_.data() + end_; } // behind the newest

private:
    std::vector<double> all_;
    size_t kept_ = 0, most_ = 0, end_ = 0;
};

} // namespace srpss_audio
