// The filterbank of HE-AAC's upper half (ISO/IEC 14496-3, 4.6.18.4), complex and with all of its bands. By its definition band k
// is the sound times a window that was turned by k + 1/2 steps, every 32 samples anew, and back again the same way. Behind
// the window that is a sum over cosines and one over sines, each a DCT-IV of the sums and differences of mirrored places.
#include "sbr_filterbank.h"

#include <algorithm>
#include <numbers>

#include "sbr_tables.h"

namespace srpss_audio {

namespace {

constexpr double kPi = std::numbers::pi;

struct Tables {
    double window[640], half[320]; // of the synthesis, and every second number of it for the analysis
    Complex turns[kSbrLowBands];
    CosineTransform low { kSbrLowBands }, all { kSbrBands };

    Tables()
    {
        for (uint32_t n = 0; n < 640; ++n) {
            const double value = n <= 320 ? kSbrWindow[n] : kSbrWindow[640 - n];
            window[n] = n == 384 || n == 512 ? -value : value;
        }
        for (uint32_t n = 0; n < 320; ++n)
            half[n] = window[2 * n];
        for (uint32_t k = 0; k < kSbrLowBands; ++k)
            turns[k] = 2 * 32768.0 * turnedBy(-kPi * 3 / 128 * (k + 0.5));
    }
};

const Tables &tables()
{
    static const Tables all;
    return all;
}

} // namespace

void SbrAnalysis::run(const double *sound, Complex (*bands)[kSbrLowBands])
{
    const Tables &t = tables();
    constexpr uint32_t kBefore = 9 * kSbrLowBands, kSamples = kSbrSteps * kSbrLowBands;
    double joined[kBefore + kSamples];
    std::copy_n(past_, kBefore, joined);
    std::copy_n(sound, kSamples, joined + kBefore);
    for (uint32_t step = 0; step < kSbrSteps; ++step) {
        const double *const newest = joined + kBefore + (step + 1) * kSbrLowBands - 1;
        double folded[64], cosines[32], sines[32];
        for (int n = 0; n < 64; ++n) {
            folded[n] = 0;
            for (int i = n; i < 320; i += 64)
                folded[n] += newest[-i] * t.half[i];
        }
        for (uint32_t n = 0; n < 32; ++n)
            cosines[n] = folded[n] - folded[63 - n], sines[n] = folded[n] + folded[63 - n];
        t.low.run(cosines);
        t.low.runSine(sines);
        for (uint32_t k = 0; k < kSbrLowBands; ++k)
            bands[step][k] = Complex { cosines[k], sines[k] } * t.turns[k];
    }
    std::copy_n(joined + kSamples, kBefore, past_);
}

void SbrSynthesis::run(const Complex (*bands)[kSbrBands], bool halved, double *sound)
{
    const Tables &t = tables();
    const uint32_t count = halved ? kSbrLowBands : kSbrBands, stride = halved ? 2 : 1;
    for (const auto *const end = bands + kSbrSteps; bands != end; ++bands) {
        double cosines[64] = {}, sines[64] = {};
        for (uint32_t k = 0; k < count; ++k)
            cosines[k] = (*bands)[k].re, sines[k] = (*bands)[k].im;
        t.all.run(cosines);
        t.all.runSine(sines);
        newest_ = (newest_ + 9) % 10;
        double *const now = past_[newest_];
        for (uint32_t n = 0; n < 64; ++n)
            now[n] = sines[n] - cosines[n], now[127 - n] = sines[n] + cosines[n];
        double sums[64] = {};
        for (uint32_t i = 0; i < 10; ++i) {
            const double *const step = past_[(newest_ + i) % 10] + (i % 2) * 64; // of every second one its second half
            const double *const window = t.window + size_t(i) * 64;
            for (uint32_t n = 0; n < 64; ++n)
                sums[n] += step[n] * window[n];
        }
        for (uint32_t n = 0; n < 64; n += stride)
            *sound++ = sums[n] * (1.0 / (64 * 32768.0));
    }
}

} // namespace srpss_audio
