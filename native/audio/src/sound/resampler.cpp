#include "resampler.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <numeric>

#include "filters.h"

namespace srpss_audio {

namespace {

constexpr double kDown = 180.0;             // dB; 24 bit ends at 144
constexpr double kFlat = 20000.0 / 22050.0; // of half the lower rate
constexpr uint32_t kFine = 256;             // rows of a table that several places share
constexpr uint64_t kMostNumbers = 1 << 20;  // of a table with a row for every place: 8 MB

uint32_t shared(uint32_t a, uint32_t b) { return std::max(std::gcd(a, b), 1u); }

double fall(uint32_t from, uint32_t to) { return std::min(from, to) / 2.0 * (1.0 - kFlat) / from; }

} // namespace

RateFilter::RateFilter(uint32_t fromRate, uint32_t toRate)
    : from(fromRate), to(toRate), up(toRate / shared(fromRate, toRate)), down(fromRate / shared(fromRate, toRate)),
      taps(tapsFor(kDown, fall(fromRate, toRate))), exact_(uint64_t(up) * taps <= kMostNumbers)
{
    const double middle = std::min(from, to) * (1.0 + kFlat) / 2.0 / from; // of the fall; 1 is half the old rate
    // Rows that are shared have one more before the first and two behind the last to be computed from.
    const uint32_t rows = exact_ ? up : kFine + 3;
    rows_.resize(size_t(rows) * taps);
    for (uint32_t r = 0; r < rows; ++r) {
        const double behind = exact_ ? double(r) / up : (double(r) - 1.0) / kFine;
        lowPass(rows_.data() + size_t(r) * taps, taps, middle, behind, kDown);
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
