#include "curve.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace srpss_audio {

namespace {

constexpr double kMostSlider = 15.0, kMostGain = 24.0; // dB
constexpr double kMostTogether = 60.0;
constexpr double kLeastWidth = 0.1, kMostWidth = 6.0;  // octaves
constexpr double kLeastFrequency = 10.0, kMostFrequency = 24000.0;
constexpr size_t kMostBands = 64;
constexpr double kReach = 1.3; // a slider's width, in distances to the next one. Wider ones pull at each other more, narrower
                               // ones leave deeper dents between them: with all of them at 12 dB, 1 dB
constexpr double kNothing = 1e-9; // dB

// How the sliders lie: that many, so many tenths of a decade apart, the first so many steps below 1000 Hz.
struct Row {
    size_t count;
    int tenths, below;
};
constexpr Row kRows[] = { { 10, 3, 5 }, { 15, 2, 8 }, { 31, 1, 17 } };

const Row *rowOf(size_t count)
{
    for (const Row &row : kRows)
        if (row.count == count)
            return &row;
    return nullptr;
}

double decibelsOf(double power) { return 10.0 * std::log10(power); }

// Solves the n equations whose numbers lie in `lines`, each with its right side as the last of n + 1.
std::vector<double> solve(std::vector<double> lines, size_t n)
{
    const auto line = [&](size_t i) { return lines.data() + i * (n + 1); };
    for (size_t k = 0; k < n; ++k) {
        size_t most = k;
        for (size_t i = k + 1; i < n; ++i)
            most = std::abs(line(i)[k]) > std::abs(line(most)[k]) ? i : most;
        std::swap_ranges(line(k), line(k) + n + 1, line(most));
        for (size_t i = 0; i < n; ++i) {
            const double times = i == k ? 0.0 : line(i)[k] / line(k)[k];
            for (size_t c = k; c <= n && times != 0.0; ++c)
                line(i)[c] -= times * line(k)[c];
        }
    }
    std::vector<double> found(n);
    for (size_t k = 0; k < n; ++k)
        found[k] = line(k)[n] / line(k)[k];
    return found;
}

// The bells that together go through what the sliders show. Newton's way: five or six rounds.
std::vector<Band> bellsFor(const std::vector<double> &shown, const Row &row)
{
    constexpr double kLittle = 1e-4;
    const size_t n = shown.size();
    std::vector<Band> bells(n);
    for (size_t i = 0; i < n; ++i)
        bells[i] = { Band::Kind::Bell, Curve::slider(i, n), 0.0, kReach * row.tenths / 10.0 / std::log10(2.0) };
    for (int round = 0; round < 40; ++round) {
        std::vector<double> lines(n * (n + 1)), off = shown;
        for (size_t i = 0; i < n; ++i) {
            Band more = bells[i];
            more.gain += kLittle;
            const Shape now(bells[i]), then(more);
            for (size_t place = 0; place < n; ++place) {
                const double is = decibelsOf(now.power(bells[place].frequency));
                lines[place * (n + 1) + i] = (decibelsOf(then.power(bells[place].frequency)) - is) / kLittle;
                off[place] -= is;
            }
        }
        double worst = 0.0;
        for (size_t place = 0; place < n; ++place) {
            lines[place * (n + 1) + n] = off[place];
            worst = std::max(worst, std::abs(off[place]));
        }
        if (worst < kNothing)
            break;
        const std::vector<double> steps = solve(std::move(lines), n);
        for (size_t i = 0; i < n; ++i)
            bells[i].gain += std::clamp(steps[i], -12.0, 12.0);
    }
    return bells;
}

} // namespace

Shape::Shape(const Band &band) : frequency(band.frequency)
{
    const double a = std::pow(10.0, band.gain / 40.0), root = std::sqrt(a);
    const double damped = 2.0 * std::sinh(std::log(2.0) / 2.0 * band.width); // one through Q
    switch (band.kind) {
    case Band::Kind::Bell:
        above = { 1.0, a * damped, 1.0 };
        below = { 1.0, damped / a, 1.0 };
        break;
    case Band::Kind::LowShelf:
        above = { a, a * root * damped, a * a };
        below = { a, root * damped, 1.0 };
        break;
    case Band::Kind::HighShelf:
        above = { a * a, a * root * damped, a };
        below = { 1.0, root * damped, a };
        break;
    }
}

double Curve::slider(size_t which, size_t count)
{
    const Row *row = rowOf(count);
    return row ? std::pow(10.0, 3.0 + (int(which) - row->below) * row->tenths / 10.0) : 0.0;
}

double Curve::at(double frequency) const
{
    double power = 1.0;
    for (const Shape &band : bands_)
        power *= band.power(frequency);
    return decibelsOf(power);
}

// The farthest the curve goes up (1) or down (-1) from 1 Hz to 24 kHz, in dB.
double Curve::farthest(double way) const
{
    constexpr double kStep = 1.03, kBetween = 6.0; // so many dB more may lie between two places that are looked at
    std::vector<double> places, levels;
    for (double place = 1.0; place < kMostFrequency; place *= kStep)
        places.push_back(place);
    places.push_back(kMostFrequency);
    for (const Shape &band : bands_)
        places.push_back(band.frequency);
    std::sort(places.begin(), places.end());
    for (const double place : places)
        levels.push_back(way * at(place));
    const double seen = *std::max_element(levels.begin(), levels.end());
    double most = seen;
    for (size_t i = 1; i + 1 < places.size(); ++i) {
        if (levels[i] < seen - kBetween || levels[i] < levels[i - 1] || levels[i] < levels[i + 1])
            continue;
        double low = places[i - 1], high = places[i + 1]; // a top lies in between
        for (int round = 0; round < 20; ++round) {
            const double left = low + (high - low) / 3.0, right = high - (high - low) / 3.0;
            const double onLeft = way * at(left), onRight = way * at(right);
            (onLeft < onRight ? low : high) = onLeft < onRight ? left : right;
            most = std::max({ most, onLeft, onRight });
        }
    }
    return most;
}

Reason Curve::draw(const Equalizing &wish)
{
    *this = {};
    const Row *row = rowOf(wish.sliders.size());
    if (!row && !wish.sliders.empty())
        return unsupported("An equalizer has 10, 15 or 31 sliders, or none.");
    const auto within = [](double value, double most) { return std::abs(value) <= most; }; // and is a number
    for (const double value : wish.sliders)
        if (!within(value, kMostSlider))
            return unsupported("A slider goes at most 15 dB up or down.");
    if (wish.bands.size() > kMostBands)
        return unsupported("An equalizer has at most 64 bands beside its sliders.");
    for (const Band &band : wish.bands)
        if (!(within(band.gain, kMostGain) && band.frequency >= kLeastFrequency && band.frequency <= kMostFrequency
              && band.width >= kLeastWidth && band.width <= kMostWidth))
            return unsupported("A band lies between 10 and 24000 Hz, is 0.1 to 6 octaves wide and goes at most 24 dB up or "
                               "down.");
    if (wish.pregain && !within(*wish.pregain, kMostGain))
        return unsupported("The gain before an equalizer is at most 24 dB.");

    std::vector<Band> all;
    if (std::any_of(wish.sliders.begin(), wish.sliders.end(), [](double value) { return value != 0.0; }))
        all = bellsFor(wish.sliders, *row);
    all.insert(all.end(), wish.bands.begin(), wish.bands.end());
    Curve drawn;
    for (const Band &band : all)
        if (std::abs(band.gain) >= kNothing)
            drawn.bands_.emplace_back(band);
    drawn.highest_ = std::max(drawn.farthest(1.0), 0.0);
    if (drawn.highest_ > kMostTogether || drawn.farthest(-1.0) > kMostTogether)
        return unsupported("Together the bands change one place of the sound by more than 60 dB.");
    drawn.pregain_ = wish.pregain.value_or(0.0 - drawn.highest_);
    *this = std::move(drawn);
    return {};
}

} // namespace srpss_audio
