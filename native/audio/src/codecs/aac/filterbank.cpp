// AAC's filterbank (ISO/IEC 14496-3, 4.6.11). The formula sums 1024 cosines for each of 2048 samples. That sum is a DCT-IV of
// 1024 numbers, unfolded, and a DCT-IV is a complex FFT of half as many numbers with a turn before and behind it.
#include "filterbank.h"

#include <bit>
#include <cmath>
#include <numbers>
#include <vector>

namespace srpss_audio {

namespace {

constexpr double kPi = std::numbers::pi;

struct Complex {
    double re = 0, im = 0;
};
Complex operator*(Complex a, Complex b) { return { a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re }; }
Complex operator+(Complex a, Complex b) { return { a.re + b.re, a.im + b.im }; }
Complex operator-(Complex a, Complex b) { return { a.re - b.re, a.im - b.im }; }
Complex turnedBy(double angle) { return { std::cos(angle), std::sin(angle) }; }

// x[n] becomes the sum over k of x[k] cos(pi / size (n + 1/2) (k + 1/2)).
class CosineTransform {
public:
    explicit CosineTransform(uint32_t size) : half_(size / 2), turns_(half_), roots_(half_ / 2), places_(half_)
    {
        const int bits = std::countr_zero(half_);
        for (uint32_t k = 0; k < half_; ++k) {
            turns_[k] = turnedBy(-kPi * (k + 0.125) / size);
            for (int bit = 0; bit < bits; ++bit)
                places_[k] = uint16_t(places_[k] | (((k >> bit) & 1) << (bits - 1 - bit)));
        }
        for (uint32_t k = 0; k < half_ / 2; ++k)
            roots_[k] = turnedBy(-2 * kPi * k / half_);
    }

    void run(double *x) const
    {
        Complex z[kAacFrames / 2];
        const uint32_t last = 2 * half_ - 1;
        for (uint32_t k = 0; k < half_; ++k)
            z[places_[k]] = Complex { x[2 * k], x[last - 2 * k] } * turns_[k];
        for (uint32_t part = 1; part < half_; part *= 2)
            for (uint32_t begin = 0; begin < half_; begin += 2 * part)
                for (uint32_t k = 0; k < part; ++k) {
                    Complex &a = z[begin + k], &b = z[begin + k + part];
                    const Complex turned = b * roots_[k * (half_ / 2 / part)];
                    b = a - turned;
                    a = a + turned;
                }
        for (uint32_t n = 0; n < half_; ++n) {
            const Complex value = z[n] * turns_[n];
            x[2 * n] = value.re;
            x[last - 2 * n] = -value.im;
        }
    }

private:
    uint32_t half_;
    std::vector<Complex> turns_, roots_;
    std::vector<uint16_t> places_; // of the FFT's input: the index with its bits in reverse
};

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
