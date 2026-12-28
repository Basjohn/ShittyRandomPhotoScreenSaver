#pragma once

#include <bit>
#include <chrono>
#include <cmath>
#include <complex>
#include <sstream>

#include "../src/sound/resampler.h"
#include "support.h"

namespace test {

constexpr double kTurn = 6.283185307179586;
using Numbers = std::vector<double>;
using Filter = std::shared_ptr<const srpss_audio::RateFilter>;

// Without this the lowest and the highest of them say nothing.
inline bool allNumbers(const Numbers &sound)
{
    return std::all_of(sound.begin(), sound.end(), [](double value) { return std::isfinite(value); });
}

inline double decibels(double value) { return 20.0 * std::log10(std::max(value, 1e-30)); }

inline std::string shown(double value, int digits = 1)
{
    std::ostringstream out;
    out.setf(std::ios::fixed);
    out.precision(digits);
    out << value;
    return out.str();
}

inline Numbers tone(double frequency, uint32_t rate, int64_t frames)
{
    Numbers out(static_cast<size_t>(frames));
    for (int64_t i = 0; i < frames; ++i)
        out[size_t(i)] = std::sin(kTurn * frequency * double(i) / double(rate));
    return out;
}

// All of a sound at the other rate, fed and taken in pieces of changing size.
inline Numbers resampled(const Filter &filter, const Numbers &sound, uint32_t channels = 1, int64_t before = 0, uint64_t seed = 1)
{
    Random random(seed);
    srpss_audio::Resampler resampler(filter, channels);
    resampler.begin(before);
    const auto frames = int64_t(sound.size() / channels);
    Numbers out;
    for (int64_t fed = 0;;) {
        const int64_t wanted = 1 + random.below(700);
        const size_t had = out.size();
        out.resize(had + size_t(wanted) * channels);
        const int64_t made = resampler.make(out.data() + had, wanted);
        out.resize(had + size_t(made) * channels);
        if (made == wanted)
            continue;
        if (resampler.finished())
            return out;
        const int64_t piece = std::min(1 + random.below(srpss_audio::Resampler::kMostFed), frames - fed);
        const int64_t promised = resampler.ready(piece, piece == 0);
        if (piece > 0)
            resampler.feed(sound.data() + size_t(fed) * channels, piece);
        else
            resampler.finish();
        fed += piece;
        CHECK_SAME(resampler.ready(), promised); // the mixer relies on it
    }
}

inline void transform(std::vector<std::complex<double>> &values)
{
    const size_t n = values.size();
    if (n < 2)
        return;
    std::vector<std::complex<double>> even(n / 2), odd(n / 2);
    for (size_t i = 0; i < n / 2; ++i)
        even[i] = values[2 * i], odd[i] = values[2 * i + 1];
    transform(even);
    transform(odd);
    for (size_t i = 0; i < n / 2; ++i) {
        const std::complex<double> turned = std::polar(1.0, -kTurn * double(i) / double(n)) * odd[i];
        values[i] = even[i] + turned;
        values[i + n / 2] = even[i] - turned;
    }
}

// How strong everything is that lies farther than `apart` Hz from a tone, from the frame `first` on: in dB of the tone itself.
inline double addedToTone(const Numbers &sound, size_t first, double frequency, uint32_t rate, double apart)
{
    constexpr size_t n = 65536;
    CHECK(sound.size() >= first + n);
    std::vector<std::complex<double>> values(n);
    for (size_t i = 0; i < n; ++i) {
        const double t = double(i) / double(n), window = 0.42 - 0.5 * std::cos(kTurn * t) + 0.08 * std::cos(2.0 * kTurn * t);
        values[i] = sound[first + i] * window * window;
    }
    transform(values);
    double near_ = 0, far_ = 0;
    for (size_t i = 1; i < n / 2; ++i)
        (std::abs(double(i) * rate / double(n) - frequency) > apart ? far_ : near_) += std::norm(values[i]);
    return 10.0 * std::log10(std::max(far_, 1e-30) / near_);
}

// The share of one core that something takes which makes so many seconds of sound, in percent, the best of three.
template <typename Work>
double share(double seconds, Work work)
{
    double best = 1e9;
    for (int i = 0; i < 3; ++i) {
        const auto began = std::chrono::steady_clock::now();
        work();
        best = std::min(best, std::chrono::duration<double>(std::chrono::steady_clock::now() - began).count());
    }
    return 100.0 * best / seconds;
}

inline Bytes floatWav(uint32_t rate, uint32_t channels, const std::vector<float> &samples)
{
    Writer out;
    const size_t bytes = samples.size() * 4;
    out.text("RIFF").le(36 + bytes, 4).text("WAVEfmt ").le(16, 4).le(3, 2).le(channels, 2).le(rate, 4);
    out.le(uint64_t(rate) * channels * 4, 4).le(channels * 4, 2).le(32, 2).text("data").le(bytes, 4);
    for (const float sample : samples)
        out.le(std::bit_cast<uint32_t>(sample), 4);
    return out.data;
}

inline Numbers numbers(const Bytes &data, srpss_audio::SampleType type)
{
    Numbers out(data.size() / srpss_audio::sampleBytes(type));
    for (size_t i = 0; i < out.size(); ++i)
        out[i] = valueAt(data, type, i);
    return out;
}

inline srpss_audio::Format stream(srpss_audio::SampleType type, uint32_t channels = 2, uint32_t bits = 0)
{
    return { 48000, channels, srpss_audio::usualLayout(channels), type, bits ? bits : srpss_audio::sampleBytes(type) * 8, false };
}

} // namespace test
