// AAC's filterbank (ISO/IEC 14496-3, 4.6.11). The formula sums 1024 cosines for each of 2048 samples. That sum is a DCT-IV of
// 1024 numbers, unfolded.
#include "filterbank.h"

#include <cmath>
#include <numbers>
#include <vector>

#include "cosine.h"

namespace srpss_audio {

namespace {

constexpr double kPi = std::numbers::pi;

// The rising half of a block's window. The falling half is its mirror image.
std::vector<double> sineSlope(uint32_t size)
{
    std::vector<double> slope(size);
    for (uint32_t n = 0; n < size; ++n)
        slope[n] = std::sin(kPi / 2 * (n + 0.5) / size);
    return slope;
}

// Kaiser, Bessel, derived: the running sum of a Kaiser window.
std::vector<double> kbdSlope(uint32_t size, double alpha)
{
    std::vector<double> slope(size);
    double sum = 0;
    const auto kaiser = [&](uint32_t n) {
        const double away = 2.0 * n / size - 1, x = kPi * alpha * std::sqrt(1 - away * away);
        double value = 1, term = 1; // the Bessel function of order 0
        for (int k = 1; term > value * 1e-18; ++k)
            term *= x * x / (4.0 * k * k), value += term;
        return value;
    };
    for (uint32_t n = 0; n < size; ++n)
        slope[n] = sum += kaiser(n);
    sum += kaiser(size);
    for (double &value : slope)
        value = std::sqrt(value / sum);
    return slope;
}

struct Tables {
    CosineTransform whole { kAacFrames }, part { kAacShortFrames };
    // Of long and of short blocks, each as a sine and as KBD.
    std::vector<double> slopes[2][2] = { { sineSlope(kAacFrames), kbdSlope(kAacFrames, 4) },
                                         { sineSlope(kAacShortFrames), kbdSlope(kAacShortFrames, 6) } };
};

const Tables &tables()
{
    static const Tables all;
    return all;
}

// Adds a block of 2 x `half` samples to `to`. `u` is its transform, `rise` and `fall` are its slopes: they may be shorter than
// half a block, and then lie in its middle, with nothing outside and the whole sound inside.
void add(const double *u, uint32_t half, const std::vector<double> &rise, const std::vector<double> &fall, double *to)
{
    const auto under = [half](const std::vector<double> &slope, uint32_t n) {
        const auto size = uint32_t(slope.size()), flat = (half - size) / 2;
        return n < flat ? 0.0 : n < flat + size ? slope[n - flat] : 1.0;
    };
    const uint32_t quarter = half / 2;
    const double scale = 1.0 / (32768.0 * half);
    for (uint32_t n = 0; n < quarter; ++n) {
        to[n] += scale * under(rise, n) * u[quarter + n];
        to[quarter + n] -= scale * under(rise, quarter + n) * u[half - 1 - n];
        to[half + n] -= scale * under(fall, half - 1 - n) * u[quarter - 1 - n];
        to[half + quarter + n] -= scale * under(fall, quarter - 1 - n) * u[n];
    }
}

} // namespace

void AacFilterbank::run(double *spectrum, AacBlocks blocks, bool kbd, double *sound)
{
    const Tables &t = tables();
    double joined[2 * kAacFrames] = {};
    if (blocks == AacBlocks::Short) {
        // Eight blocks in the middle, each overlapping the next.
        for (uint32_t i = 0; i < 8; ++i) {
            double *part = spectrum + i * kAacShortFrames;
            t.part.run(part);
            add(part, kAacShortFrames, t.slopes[1][i ? kbd : kbd_], t.slopes[1][kbd],
                joined + (kAacFrames - kAacShortFrames) / 2 + i * kAacShortFrames);
        }
    } else {
        t.whole.run(spectrum);
        add(spectrum, kAacFrames, t.slopes[blocks == AacBlocks::Stop][kbd_], t.slopes[blocks == AacBlocks::Start][kbd], joined);
    }
    for (uint32_t n = 0; n < kAacFrames; ++n) {
        sound[n] = tail_[n] + joined[n];
        tail_[n] = joined[kAacFrames + n];
    }
    kbd_ = kbd;
}

} // namespace srpss_audio
