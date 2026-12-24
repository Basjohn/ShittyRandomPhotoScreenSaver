#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <vector>

#include "../base/format.h"
#include "speakers.h"

namespace srpss_audio {

// How many pieces of a song were how loud: 0.1 LU each, from -70 LUFS on, the quietest that count. Kept with the song, it
// gives the loudness of an album without its songs being unpacked again.
using LoudnessCounts = std::array<uint32_t, 1000>;

// The loudness of what was counted, of a song or of all songs of an album as if they were one, in LUFS. Nothing: none of it
// is loud enough to have one.
std::optional<double> loudnessOf(const LoudnessCounts &counts);

// The highest value of a sound between its samples too, by ITU-R BS.1770, annex 2: at four times 48 kHz, or as near to that
// as the rate goes.
class TruePeak {
public:
    static constexpr int64_t kMostFed = 4096; // frames at once

    void begin(uint32_t rate, uint32_t channels); // nothing but silence so far
    void feed(const double *frames, int64_t count);
    void finish(); // silence from here on
    double highest() const { return highest_; } // full scale is 1

private:
    static constexpr uint32_t kTaps = 24;

    uint32_t channels_ = 0;
    std::vector<float> weights_; // kTaps for every place between two samples
    std::vector<float> lines_;   // channel after channel: the last kTaps - 1 frames, and room for those that come
    float highest_ = 0.0f;
};

// Measures a whole song in one go: its loudness by ITU-R BS.1770 and EBU R 128, how high it goes, and how high its mixture
// goes when it has more channels than a pair of speakers. The numbers do not depend on how the sound is cut into pieces.
//
// A song in one channel counts as it is played, from both sides: 3 LU more than the channel alone.
class Meter {
public:
    static constexpr int64_t kMostFed = TruePeak::kMostFed; // frames at once

    // What comes now has this format. Where it is the one before, nothing begins anew.
    void begin(const Format &format);
    void feed(const double *frames, int64_t count);
    void finish(); // nothing comes any more. The numbers below are known now

    std::optional<double> loudness() const; // LUFS. Nothing: no part of the song is loud enough to have one
    LoudnessCounts counts() const;
    double peak() const { return peak_; }
    double mixture() const { return mixture_; } // on two speakers, with every channel at its full weight

private:
    // One of the two filters that hear about as an ear does.
    struct Section {
        double b0, b1, b2, a1, a2;

        Section at(uint32_t rate) const;
    };
    static const Section kShelf, kFloor; // at 48 kHz

    template <bool Both>
    void weigh(uint32_t channel, const double *frames, int64_t count);
    void closeTenth(int64_t frames);

    Format format_;
    std::optional<SpeakerMap> map_; // to two speakers, where that changes any numbers
    std::vector<double> mixed_;
    TruePeak own_, both_;
    double peak_ = 0.0, mixture_ = 0.0;

    Section shelf_ {}, floor_ {};
    std::vector<double> memory_;  // of the filters, eight numbers for each pair of channels
    std::vector<double> sums_;    // of each channel's squares in this tenth of a second
    std::vector<double> weights_; // of the channels
    int64_t frame_ = 0, tenth_ = 0; // since the format began
    int64_t begins_ = 0, ends_ = 0; // the frames of this tenth

    double last_[4] = {};        // the powers of the last tenths, in turn
    int64_t closed_ = 0;         // so many of them were there
    std::vector<double> powers_; // of the pieces of 0.4 seconds that are loud enough to count. One begins every 0.1 seconds
};

} // namespace srpss_audio
