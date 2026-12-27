#pragma once

#include <cstdint>

#include "cosine.h"

namespace srpss_audio {

constexpr uint32_t kSbrSteps = 32;    // of a packet: in each, every band gets one number
constexpr uint32_t kSbrLowBands = 32; // of the lower half of the sound
constexpr uint32_t kSbrBands = 64;    // of the whole
constexpr uint32_t kSbrDelay = 578;   // of the sound, in samples at twice the rate, after it went into bands and back

// Divides the lower half of a channel's sound into its bands.
class SbrAnalysis {
public:
    void run(const double *sound, Complex (*bands)[kSbrLowBands]); // the next packet of 1024 samples, 1 being full scale
    void reset() { *this = {}; }

private:
    double past_[9 * kSbrLowBands] = {}; // the samples before this packet that its window still reaches
};

// Makes sound at twice the rate of 64 bands. Behind the analysis it gives that one's sound back, late by
// kSbrDelay. A number in a band is as large as if full scale were 32768, because the levels in a file are meant so.
class SbrSynthesis {
public:
    // The next packet of 2048 samples. `halved`: at the lower half's own rate, 1024 of them, from its 32 bands only.
    void run(const Complex (*bands)[kSbrBands], bool halved, double *sound);
    void reset() { *this = {}; }

private:
    double past_[10][2 * kSbrBands] = {}; // the last ten steps, each before its window
    uint32_t newest_ = 0;
};

} // namespace srpss_audio
