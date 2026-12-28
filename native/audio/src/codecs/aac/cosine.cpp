#include "cosine.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <numbers>

namespace srpss_audio {

namespace {

constexpr double kPi = std::numbers::pi;
constexpr uint32_t kMostHalf = 512;

} // namespace

Complex turnedBy(double angle) { return { std::cos(angle), std::sin(angle) }; }

CosineTransform::CosineTransform(uint32_t size) : half_(size / 2), turns_(half_), roots_(half_ / 2), places_(half_)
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

void CosineTransform::run(double *x) const
{
    Complex z[kMostHalf];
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

// Taken from the other end, a sine is a cosine, and every second one has the other sign.
void CosineTransform::runSine(double *x) const
{
    std::reverse(x, x + 2 * half_);
    run(x);
    for (uint32_t n = 1; n < 2 * half_; n += 2)
        x[n] = -x[n];
}

} // namespace srpss_audio
