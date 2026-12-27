#pragma once

#include <cstdint>
#include <vector>

namespace srpss_audio {

struct Complex {
    double re = 0, im = 0;
};
constexpr Complex operator*(Complex a, Complex b) { return { a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re }; }
constexpr Complex operator*(double a, Complex b) { return { a * b.re, a * b.im }; }
constexpr Complex operator+(Complex a, Complex b) { return { a.re + b.re, a.im + b.im }; }
constexpr Complex operator-(Complex a, Complex b) { return { a.re - b.re, a.im - b.im }; }
constexpr Complex mirrored(Complex a) { return { a.re, -a.im }; }
constexpr double power(Complex a) { return a.re * a.re + a.im * a.im; }
Complex turnedBy(double angle);

// A DCT-IV: x[n] becomes the sum over k of x[k] cos(pi / size (n + 1/2) (k + 1/2)). It is a complex FFT of half as many numbers
// with a turn before and behind it.
class CosineTransform {
public:
    explicit CosineTransform(uint32_t size); // 4 to 1024, a power of 2
    void run(double *x) const;
    void runSine(double *x) const; // the same with sines

private:
    uint32_t half_;
    std::vector<Complex> turns_, roots_;
    std::vector<uint16_t> places_; // of the FFT's input: the index with its bits in reverse
};

} // namespace srpss_audio
