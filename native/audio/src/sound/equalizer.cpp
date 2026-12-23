#include "equalizer.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <utility>

#include <emmintrin.h> // SSE2, which every x86-64 has: the same numbers on every machine

namespace srpss_audio {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kForgotten = 17.269388197455342; // the natural logarithm of 150 dB
constexpr double kHighest = 0.95;  // of half the rate: poles and zeros above it are left to the short filter
constexpr double kTrue = 0.908;    // of half the rate, 20 kHz of 44.1 kHz: up to here the curve is the analog one
constexpr double kMissing = 0.001; // of the level: the short filter may lack so much, less than a hundredth of a dB
constexpr size_t kLongest = 128;   // of it
constexpr size_t kPlaces = 512;    // at which the curve is looked at, evenly up to half the rate
constexpr int64_t kBlock = 256;    // frames at once: they stay in the fastest memory

// A filter that is given silence rings on ever more quietly, and the processor needs a hundred times as long for numbers
// below 1e-308. While this lives, those are nothing.
class NoneTooSmall {
public:
    NoneTooSmall() : before_(_mm_getcsr()) { _mm_setcsr(before_ | 0x8040u); }
    ~NoneTooSmall() { _mm_setcsr(before_); }
    NoneTooSmall(const NoneTooSmall &) = delete;
    NoneTooSmall &operator=(const NoneTooSmall &) = delete;

private:
    const unsigned int before_;
};

// One half of an analog band taken over: 1 + c1 / z + c2 / z^2.
struct Turned {
    bool there = false;
    double c1 = 0.0, c2 = 0.0;
    double start = 1.0; // its value at 0 Hz, exact where the sum would not be

    double end() const { return 1.0 - c1 + c2; } // and at half the rate
    // Its power where `part` is the square of the sine of half the angle.
    double power(double part) const
    {
        return start * start * (1.0 - part) + end() * end() * part - 16.0 * c2 * part * (1.0 - part);
    }
    double slowest() const // of what it would remember as poles: the part that is left after one frame
    {
        const double apart = c1 * c1 / 4.0 - c2;
        return apart > 0.0 ? std::abs(c1) / 2.0 + std::sqrt(apart) : std::sqrt(c2);
    }
};

// Its two places, by z = e^s with s in frames. `angle` is the band's frequency.
Turned turned(const Shape::Half &half, double angle)
{
    const double place = angle * std::sqrt(half.e / half.c), damped = half.b / (2.0 * std::sqrt(half.e * half.c));
    if (place > kHighest * kPi)
        return {};
    const double falls = damped * place, left = std::exp(-falls);
    Turned is;
    is.there = true;
    is.c2 = left * left;
    if (damped < 1.0) {
        const double turns = std::sqrt(1.0 - damped * damped) * place, sine = std::sin(turns / 2.0);
        is.c1 = -2.0 * left * std::cos(turns);
        is.start = std::expm1(-falls) * std::expm1(-falls) + 4.0 * left * sine * sine;
    } else {
        const double apart = std::sqrt(damped * damped - 1.0) * place;
        is.c1 = -std::exp(apart - falls) - std::exp(-apart - falls);
        is.start = std::expm1(apart - falls) * std::expm1(-apart - falls);
    }
    return is;
}

// The angle at which the analog curve is looked at for one of ours. Near half the rate it goes on ever more slowly and stops
// there: a digital filter's curve has no corner at that place.
double bent(double angle)
{
    const double edge = kTrue * kPi, over = std::max(angle - edge, 0.0);
    return angle - over * over / (2.0 * (kPi - edge));
}

// The numbers of the shortest filter that has these levels (their natural logarithms) at kPlaces places, and that answers at
// once: its phase is that of an analog filter.
std::vector<double> shortest(const std::vector<double> &levels)
{
    constexpr size_t kLooked = kLongest * 3 / 2, kCircle = 4 * kPlaces;
    std::vector<double> circle(kCircle), parts(kLooked), numbers(kLooked);
    for (size_t i = 0; i < kCircle; ++i)
        circle[i] = std::cos(2.0 * kPi * double(i) / double(kCircle));
    for (size_t k = 0; k < kLooked; ++k) {
        for (size_t place = 0; place < kPlaces; ++place)
            parts[k] += levels[place] * circle[k * (2 * place + 1) % kCircle];
        parts[k] *= (k ? 2.0 : 1.0) / double(kPlaces);
    }
    numbers[0] = std::exp(parts[0]);
    for (size_t i = 1; i < kLooked; ++i) { // the exponential of a series
        for (size_t k = 1; k <= i; ++k)
            numbers[i] += double(k) * parts[k] * numbers[i - k];
        numbers[i] /= double(i);
    }
    const double most = kMissing * std::exp(*std::min_element(levels.begin(), levels.end()));
    size_t needed = kLooked;
    for (double left = 0.0; needed > 4 && left + std::abs(numbers[needed - 1]) <= most; --needed)
        left += std::abs(numbers[needed - 1]);
    numbers.resize(std::min((needed + 3) / 4 * 4, kLongest));
    return numbers;
}

} // namespace

// A section on its way through two channels at once.
struct Equalizer::Step {
    __m128d b0, b1, b2, a1, a2, first, second;

    Step(const Section &section, const double *memory)
        : b0(_mm_set1_pd(section.b0)), b1(_mm_set1_pd(section.b1)), b2(_mm_set1_pd(section.b2)), a1(_mm_set1_pd(section.a1)),
          a2(_mm_set1_pd(section.a2)), first(_mm_loadu_pd(memory)), second(_mm_loadu_pd(memory + 2))
    {
    }
    __m128d next(__m128d in)
    {
        const __m128d out = _mm_add_pd(_mm_mul_pd(b0, in), first);
        first = _mm_add_pd(_mm_sub_pd(_mm_mul_pd(b1, in), _mm_mul_pd(a1, out)), second);
        second = _mm_sub_pd(_mm_mul_pd(b2, in), _mm_mul_pd(a2, out));
        return out;
    }
    void keep(double *memory) const
    {
        _mm_storeu_pd(memory, first);
        _mm_storeu_pd(memory + 2, second);
    }
};

Equalizer::Equalizer(const Curve &curve, uint32_t stream) : rate(stream)
{
    complete(curve);
    double slowest = 0.0;
    for (const Section &section : sections_)
        slowest = std::max(slowest, Turned { true, section.a1, section.a2 }.slowest());
    const double most = kMostWarmSeconds * rate, needed = slowest > 0.0 ? kForgotten / -std::log(slowest) : 0.0;
    warmth_ = int64_t(std::min(most, needed + double(length())));
}

// The sections, and what they lack.
void Equalizer::complete(const Curve &curve)
{
    std::vector<double> levels(kPlaces);
    std::vector<std::pair<Turned, Turned>> bands;
    for (const Shape &band : curve.bands()) {
        const double angle = 2.0 * kPi * band.frequency / rate;
        const Turned zeros = turned(band.above, angle), poles = turned(band.below, angle);
        if (!zeros.there && !poles.there)
            continue;
        const double level = band.above.e / band.below.e * poles.start / zeros.start; // at 0 Hz it is the band's own
        sections_.push_back({ level, level * zeros.c1, level * zeros.c2, poles.c1, poles.c2 });
        bands.push_back({ zeros, poles });
    }
    for (size_t place = 0; place < kPlaces; ++place) {
        const double angle = (double(place) + 0.5) / double(kPlaces) * kPi, frequency = bent(angle) * rate / (2.0 * kPi);
        const double part = std::sin(angle / 2.0) * std::sin(angle / 2.0);
        double wanted = 1.0, is = 1.0;
        for (const Shape &band : curve.bands())
            wanted *= band.power(frequency);
        for (size_t i = 0; i < bands.size(); ++i)
            is *= sections_[i].b0 * sections_[i].b0 * bands[i].first.power(part) / bands[i].second.power(part);
        levels[place] = std::log(wanted / is) / 2.0;
    }
    const std::vector<double> numbers = shortest(levels);
    const double before = std::pow(10.0, curve.pregain() / 20.0);
    for (size_t i = numbers.size(); i-- > 0;)
        rest_.insert(rest_.end(), 2, numbers[i] * before);
}

size_t Equalizer::remembers(uint32_t channels) const
{
    return size_t((channels + 1) / 2) * (sections_.size() * 4 + (length() - 1) * 2);
}

void Equalizer::pass(double *memory, double *frames, int64_t count, uint32_t channels) const
{
    const NoneTooSmall guard;
    const size_t taps = length(), kept = (taps - 1) * 2, ofSections = sections_.size() * 4;
    alignas(16) double pairs[2 * (kLongest + size_t(kBlock))]; // two channels: what the short filter remembers, and the new
    for (uint32_t c = 0; c < channels; c += 2, memory += ofSections + kept) {
        const bool both = c + 1 < channels; // the last one of an odd number goes with silence
        for (int64_t done = 0; done < count; done += kBlock) {
            const auto n = size_t(std::min(kBlock, count - done));
            double *const own = frames + size_t(done) * channels + c, *const fresh = pairs + kept;
            std::memcpy(pairs, memory + ofSections, kept * sizeof(double));
            for (size_t i = 0; i < n; ++i) {
                fresh[2 * i] = own[i * channels];
                fresh[2 * i + 1] = both ? own[i * channels + 1] : 0.0;
            }
            size_t at = 0;
            for (; at + 4 <= sections_.size(); at += 4) { // together they fill the processor better than one by one
                double *const four = memory + at * 4;
                Step one(sections_[at], four), two(sections_[at + 1], four + 4), three(sections_[at + 2], four + 8);
                Step last(sections_[at + 3], four + 12);
                for (size_t i = 0; i < n; ++i)
                    _mm_storeu_pd(fresh + 2 * i, last.next(three.next(two.next(one.next(_mm_loadu_pd(fresh + 2 * i))))));
                one.keep(four), two.keep(four + 4), three.keep(four + 8), last.keep(four + 12);
            }
            for (; at < sections_.size(); ++at) {
                Step one(sections_[at], memory + at * 4);
                for (size_t i = 0; i < n; ++i)
                    _mm_storeu_pd(fresh + 2 * i, one.next(_mm_loadu_pd(fresh + 2 * i)));
                one.keep(memory + at * 4);
            }
            for (size_t i = 0; i < n; ++i) {
                const double *from = pairs + 2 * i;
                __m128d even = _mm_setzero_pd(), odd = _mm_setzero_pd();
                for (size_t k = 0; k < 2 * taps; k += 4) {
                    even = _mm_add_pd(even, _mm_mul_pd(_mm_loadu_pd(from + k), _mm_loadu_pd(rest_.data() + k)));
                    odd = _mm_add_pd(odd, _mm_mul_pd(_mm_loadu_pd(from + k + 2), _mm_loadu_pd(rest_.data() + k + 2)));
                }
                const __m128d sum = _mm_add_pd(even, odd);
                _mm_storel_pd(own + i * channels, sum);
                if (both)
                    _mm_storeh_pd(own + i * channels + 1, sum);
            }
            std::memcpy(memory + ofSections, pairs + 2 * n, kept * sizeof(double));
        }
    }
}

} // namespace srpss_audio
