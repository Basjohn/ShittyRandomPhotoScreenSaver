#pragma once

#include <cmath>
#include <cstdint>
#include <vector>

#include "../base/format.h"

namespace srpss_audio {

// Hears about as an ear does, by ITU-R BS.1770: two filters, and a weight for each channel. It never changes. What the
// filters remember lies with whoever uses it, as numbers that are all zero before anything was heard.
//
// A sound in one channel counts as it is played, from both sides: 3 LU more than the channel alone.
class Weighing {
public:
    Weighing() = default;
    explicit Weighing(const Format &format);

    size_t remembers() const { return pairs() * 8; }
    size_t squares() const { return pairs() * 2; }

    // Adds the squares of what is heard of each channel to its number among squares().
    void pass(double *memory, double *sums, const double *frames, int64_t count) const;
    // How strong all channels are together, of so many frames.
    double power(const double *sums, int64_t frames) const;

    // Between that and LUFS.
    static double toPower(double loudness) { return std::pow(10.0, (loudness + kOffset) / 10.0); }
    static double toLoudness(double power) { return 10.0 * std::log10(power) - kOffset; }

private:
    static constexpr double kOffset = 0.691; // the filters raise 1 kHz by so many dB

    struct Section {
        double b0, b1, b2, a1, a2;

        Section at(uint32_t rate) const;
    };
    static const Section kShelf, kFloor; // at 48 kHz

    size_t pairs() const { return (weights_.size() + 1) / 2; }
    template <bool Both>
    void pass(double *memory, double *sums, size_t channel, const double *frames, int64_t count) const;

    Section shelf_ {}, floor_ {};
    std::vector<double> weights_; // of the channels
};

} // namespace srpss_audio
