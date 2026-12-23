#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "curve.h"

namespace srpss_audio {

// A curve as filters for one rate. Every band has its poles and zeros where the analog filter has them, and one short filter
// behind all of them adds what the whole curve still lacks near half the rate. It is as long as that needs. So the sound
// gets the analog curve, up to 20 kHz within a hundredth of a dB at every usual rate, and 16 kHz at 44.1 kHz is no exception.
// It never changes: another curve is another one of these. What it remembers of the sound lies with whoever uses it.
class Equalizer {
public:
    static constexpr double kMostWarmSeconds = 1.0;

    Equalizer(const Curve &curve, uint32_t stream);

    const uint32_t rate;
    // After so many frames it no longer matters what was before them: it lies 150 dB below. No more than a second, which is
    // too short for a narrow band that is raised far, below 40 Hz: what is left of that fades on unheard.
    int64_t warmth() const { return warmth_; }
    size_t length() const { return rest_.size() / 2; } // of the short filter, in frames

    size_t remembers(uint32_t channels) const; // so many numbers. All zero: nothing came before
    // The next frames in place. The same numbers come out however they are cut into pieces.
    void pass(double *memory, double *frames, int64_t count, uint32_t channels) const;

private:
    // Two poles and two zeros.
    struct Section {
        double b0, b1, b2, a1, a2;
    };
    struct Step;

    void complete(const Curve &curve);

    std::vector<Section> sections_;
    std::vector<double> rest_; // the short filter's numbers from the last to the first, each twice
    int64_t warmth_ = 0;
};

} // namespace srpss_audio
