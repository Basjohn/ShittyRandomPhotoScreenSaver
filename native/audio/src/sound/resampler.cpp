#include "resampler.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <numeric>

#include <emmintrin.h> // SSE2, which every x86-64 has: the same numbers on every machine

namespace srpss_audio {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kDown = 180.0;             // dB; 24 bit ends at 144
constexpr double kFlat = 20000.0 / 22050.0; // of half the lower rate
constexpr uint32_t kFine = 256;             // rows of a table that several places share
constexpr uint64_t kMostNumbers = 1 << 20;  // of a table with a row for every place: 8 MB

uint32_t shared(uint32_t a, uint32_t b) { return std::max(std::gcd(a, b), 1u); }

// Kaiser's rule for the length of a filter that falls by kDown between the two edges.
uint32_t tapsFor(uint32_t from, uint32_t to)
{
    const double fall = std::min(from, to) / 2.0 * (1.0 - kFlat) / from;
    return (uint32_t(std::ceil((kDown - 7.95) / (14.36 * fall))) + 3) / 4 * 4;
}

// The modified Bessel function of the first kind, of order 0.
double bessel(double x)
{
    double sum = 1.0, term = 1.0;
    for (int k = 1; term > sum * 1e-17; ++k) {
        term *= x * x / 4.0 / (double(k) * k);
        sum += term;
    }
    return sum;
}

double dot(const double *a, const double *b, uint32_t count)
{
    __m128d even = _mm_setzero_pd(), odd = _mm_setzero_pd();
    for (uint32_t i = 0; i < count; i += 4) {
        even = _mm_add_pd(even, _mm_mul_pd(_mm_loadu_pd(a + i), _mm_loadu_pd(b + i)));
        odd = _mm_add_pd(odd, _mm_mul_pd(_mm_loadu_pd(a + i + 2), _mm_loadu_pd(b + i + 2)));
    }
    even = _mm_add_pd(even, odd);
    return _mm_cvtsd_f64(_mm_add_sd(even, _mm_unpackhi_pd(even, even)));
}

} // namespace

RateFilter::RateFilter(uint32_t fromRate, uint32_t toRate)
    : from(fromRate), to(toRate), up(toRate / shared(fromRate, toRate)), down(fromRate / shared(fromRate, toRate)),
      taps(tapsFor(fromRate, toRate)), exact_(uint64_t(up) * taps <= kMostNumbers)
{
    const double half = taps / 2.0, beta = 0.1102 * (kDown - 8.7), whole = bessel(beta);
    const double middle = std::min(from, to) * (1.0 + kFlat) / 2.0 / from; // of the fall; 1 is half the old rate
    // Rows that are shared have one more before the first and two behind the last to be computed from.
    const uint32_t rows = exact_ ? up : kFine + 3;
    rows_.resize(size_t(rows) * taps);
    for (uint32_t r = 0; r < rows; ++r) {
        const double behind = exact_ ? double(r) / up : (double(r) - 1.0) / kFine;
        double *weights = rows_.data() + size_t(r) * taps, sum = 0.0;
        for (uint32_t i = 0; i < taps; ++i) {
            const double t = double(i) - half + 1.0 - behind, x = kPi * middle * t, edge = 1.0 - (t / half) * (t / half);
            const double sinc = std::abs(x) < 1e-9 ? 1.0 : std::sin(x) / x;
            weights[i] = edge > 0.0 ? middle * sinc * bessel(beta * std::sqrt(edge)) / whole : 0.0;
            sum += weights[i];
        }
        for (uint32_t i = 0; i < taps; ++i)
            weights[i] /= sum; // a sound that does not move stays exactly where it is
    }
}

const double *RateFilter::row(uint32_t phase, double *room) const
{
    if (exact_)
        return rows_.data() + size_t(phase) * taps;
    // Between four neighbours a cubic is within -185 dB of the true curve.
    const double place = double(phase) * kFine / up;
    const auto before = uint32_t(place);
    const double x = place - before;
    const double weights[] = { -x * (x - 1.0) * (x - 2.0) / 6.0, (x + 1.0) * (x - 1.0) * (x - 2.0) / 2.0,
                               -(x + 1.0) * x * (x - 2.0) / 2.0, (x + 1.0) * x * (x - 1.0) / 6.0 };
    const double *rows = rows_.data() + size_t(before) * taps;
    for (uint32_t i = 0; i < taps; ++i)
        room[i] = rows[i] * weights[0] + rows[i + taps] * weights[1] + rows[i + 2 * taps] * weights[2]
            + rows[i + 3 * taps] * weights[3];
    return room;
}

Resampler::Resampler(std::shared_ptr<const RateFilter> filter, uint32_t channels)
    : filter_(std::move(filter)), channels_(channels), room_(int64_t(filter_->taps) * 2 + kMostFed),
      past_(size_t(room_) * channels), row_(filter_->taps)
{
    begin(0);
}

void Resampler::begin(int64_t before, uint32_t phase)
{
    held_ = at_ = 0;
    end_ = -1;
    phase_ = phase;
    append(nullptr, reach() - std::min(before, reach()));
}

// Null: silence.
void Resampler::append(const double *frames, int64_t count)
{
    if (held_ + count > room_) {
        // What no frame to come needs any more makes room. Between far apart rates the next one may lie behind all of it.
        const int64_t gone = std::min(at_, held_);
        for (uint32_t c = 0; c < channels_; ++c) {
            double *samples = past_.data() + size_t(room_) * c;
            std::memmove(samples, samples + gone, size_t(held_ - gone) * sizeof(double));
        }
        held_ -= gone;
        at_ -= gone;
    }
    for (uint32_t c = 0; c < channels_; ++c) {
        double *to = past_.data() + size_t(room_) * c + held_;
        for (int64_t i = 0; i < count; ++i)
            to[i] = frames ? frames[size_t(i) * channels_ + c] : 0.0;
    }
    held_ += count;
}

void Resampler::feed(const double *frames, int64_t count) { append(frames, count); }

void Resampler::finish()
{
    append(nullptr, filter_->taps / 2);
    end_ = held_ - filter_->taps / 2; // only now: making room moves everything
}

int64_t Resampler::ready(int64_t more, bool last) const
{
    // Old frames behind which a new one may lie: those before the sound's end, or those whose followers are all there.
    const int64_t behind = at_ + reach();
    const int64_t places = finished() ? end_ - behind : last ? held_ + more - behind : held_ + more - at_ - filter_->taps + 1;
    return places <= 0 ? 0 : (places * filter_->up - phase_ + filter_->down - 1) / filter_->down;
}

int64_t Resampler::make(double *to, int64_t wanted)
{
    const int64_t count = std::min(wanted, ready());
    for (int64_t i = 0; i < count; ++i) {
        const double *weights = filter_->row(phase_, row_.data());
        for (uint32_t c = 0; c < channels_; ++c)
            *to++ = dot(past_.data() + size_t(room_) * c + at_, weights, filter_->taps);
        const uint64_t next = uint64_t(phase_) + filter_->down;
        at_ += int64_t(next / filter_->up);
        phase_ = uint32_t(next % filter_->up);
    }
    return count;
}

} // namespace srpss_audio
