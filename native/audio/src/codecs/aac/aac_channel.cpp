#include "aac_channel.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <numbers>

namespace srpss_audio {

namespace {

constexpr int32_t kMostBesides = 1000; // of a noise's loudness or a place between speakers, in either direction
constexpr uint32_t kLongest = 8;       // ones in front of a large number: with them it is below 8192

// How a book's symbols stand for two or four neighbours: as the digits of a number to the base `base`, from which `middle` is
// taken. Books without a middle leave out the signs, which then follow as bits.
struct Digits {
    uint8_t count, base, middle;
};
constexpr Digits kDigits[12] = { {}, { 4, 3, 1 }, { 4, 3, 1 }, { 4, 3, 0 }, { 4, 3, 0 }, { 2, 9, 4 }, { 2, 9, 4 }, { 2, 8, 0 },
                                 { 2, 8, 0 }, { 2, 13, 0 }, { 2, 13, 0 }, { 2, 17, 0 } };

// The next numbers of a band. False: damaged.
bool readNumbers(Bits &in, uint32_t book, int32_t *to)
{
    const Digits digits = kDigits[book];
    uint32_t symbol = kAacBooks[book].read(in);
    for (uint32_t i = digits.count; i-- > 0; symbol /= digits.base)
        to[i] = int32_t(symbol % digits.base) - digits.middle;
    if (digits.middle)
        return true;
    uint32_t negative = 0;
    for (uint32_t i = 0; i < digits.count; ++i)
        negative |= to[i] ? in.read(1) << i : 0;
    for (uint32_t i = 0; i < digits.count; ++i) {
        if (book == AacChannel::Escape && to[i] == 16) { // a larger number follows
            const auto ones = uint32_t(std::countl_one(in.peek(32)));
            if (ones > kLongest)
                return false;
            in.skip(ones + 1);
            to[i] = int32_t((1u << (ones + 4)) + in.read(ones + 4));
        }
        if ((negative >> i) & 1)
            to[i] = -to[i];
    }
    return true;
}

double powerOf43(int32_t number) { return number * std::cbrt(double(std::abs(number))); }

// Loudness counts in steps of 1.5 dB, a quarter of a doubling.
double levelOf(int32_t steps) { return std::exp2(0.25 * steps); }

} // namespace

AacBands::AacBands(uint32_t rate)
{
    // Rates without a table of their own use that of the nearest one.
    const AacRate *best = kAacRates;
    for (const AacRate &one : kAacRates)
        if (std::abs(std::log2(double(one.rate) / rate)) < std::abs(std::log2(double(best->rate) / rate)))
            best = &one;
    for (uint32_t kind = 0; kind < 2; ++kind) {
        shaped[kind] = best->shaped[kind];
        for (uint32_t edge = 0; edge < (kind ? kAacShortFrames : kAacFrames);)
            edges[kind][count[kind] + 1] = uint16_t(edge += best->widths[kind][count[kind]]), ++count[kind];
    }
}

bool AacWindows::read(Bits &in, const AacBands &all)
{
    in.skip(1);
    blocks = AacBlocks(in.read(2));
    kbd = in.read(1) != 0;
    groups = 1;
    length[0] = 1;
    if (isShort()) {
        bands = in.read(4);
        const uint32_t together = in.read(7);
        for (int i = 6; i >= 0; --i)
            if ((together >> i) & 1)
                ++length[groups - 1];
            else
                length[groups++] = 1;
    } else {
        bands = in.read(6);
        if (in.read(1)) // prediction from earlier packets: not in this profile
            return false;
    }
    return bands <= all.count[isShort()];
}

bool AacChannel::read(Bits &in, const AacBands &all, const AacWindows *shared)
{
    const auto first = int32_t(in.read(8));
    if (shared)
        windows = *shared;
    else if (!windows.read(in, all))
        return false;
    if (!readBooks(in) || !readFactors(in, first))
        return false;
    pulseCount_ = in.read(1) ? in.read(2) + 1 : 0;
    if (pulseCount_ > 0) {
        const uint32_t band = in.read(6);
        if (windows.isShort() || band >= all.count[0])
            return false;
        uint32_t at = all.edges[0][band];
        for (uint32_t i = 0; i < pulseCount_; ++i) {
            at += in.read(5);
            if (at >= kAacFrames)
                return false;
            pulses_[i] = { uint16_t(at), uint8_t(in.read(4)) };
        }
    }
    filters_.clear();
    if (in.read(1) && !readFilters(in, all))
        return false;
    if (in.read(1)) // gain control: not in this profile
        return false;
    return readSpectrum(in, all) && !in.past();
}

// Neighbouring bands share a book. Their number is a sum that goes on as long as its parts are as large as they can be.
bool AacChannel::readBooks(Bits &in)
{
    const uint32_t bits = windows.isShort() ? 3 : 5, most = (1u << bits) - 1;
    for (uint32_t group = 0; group < windows.groups; ++group)
        for (uint32_t band = 0; band < windows.bands;) {
            const auto book = uint8_t(in.read(4));
            uint32_t end = band, part = most;
            while (part == most && end <= windows.bands)
                end += part = in.read(bits);
            if (book == Reserved || end > windows.bands || in.past())
                return false;
            std::fill(books[group] + band, books[group] + end, book);
            band = end;
        }
    return true;
}

// Each is told as the step from the last one of its kind.
bool AacChannel::readFactors(Bits &in, int32_t first)
{
    int32_t factor = first, noise = first - 90 - 256, place = 0;
    bool isFirstNoise = true;
    const auto step = [&in] { return int32_t(kAacFactorBook.read(in)) - 60; };
    for (uint32_t group = 0; group < windows.groups; ++group)
        for (uint32_t band = 0; band < windows.bands; ++band) {
            int32_t value = 0;
            switch (books[group][band]) {
            case Empty: break;
            case Against:
            case With: value = place += step(); break;
            case Noise:
                value = noise += isFirstNoise ? int32_t(in.read(9)) : step();
                isFirstNoise = false;
                break;
            default:
                value = factor += step();
                if (factor < 0 || factor > 255)
                    return false;
            }
            if (std::abs(value) > kMostBesides)
                return false;
            factors[group][band] = int16_t(value);
        }
    return true;
}

bool AacChannel::readFilters(Bits &in, const AacBands &all)
{
    const bool isShort = windows.isShort();
    const uint16_t *edges = all.edges[isShort];
    const uint32_t reach = std::min<uint32_t>(windows.bands, all.shaped[isShort]);
    for (uint32_t block = 0; block < (isShort ? 8u : 1u); ++block) {
        const uint32_t count = in.read(isShort ? 1 : 2);
        const uint32_t fine = count ? in.read(1) : 0;
        uint32_t top = all.count[isShort];
        for (uint32_t i = 0; i < count; ++i) {
            const uint32_t length = in.read(isShort ? 4 : 6), order = in.read(isShort ? 3 : 5);
            const uint32_t bottom = top - std::min(top, length);
            if (order > (isShort ? 7u : 12u))
                return false;
            if (order > 0) {
                Filter filter = {};
                const uint32_t from = edges[std::min(bottom, reach)], to = edges[std::min(top, reach)];
                filter.from = uint16_t(block * kAacShortFrames + from), filter.size = uint16_t(to - from);
                filter.order = uint8_t(order);
                filter.down = in.read(1) != 0;
                const uint32_t bits = 3 + fine - in.read(1);
                for (uint32_t k = 0; k < order; ++k) {
                    // One more reflection turns the filter of order k into that of order k + 1.
                    const auto coded = int32_t(in.read(bits) << (32 - bits)) >> (32 - bits);
                    const double steps = (fine ? 8 : 4) + (coded >= 0 ? -0.5 : 0.5);
                    const double turn = std::sin(coded * std::numbers::pi / 2 / steps);
                    const auto last = std::to_array(filter.weights);
                    for (uint32_t m = 0; m < k; ++m)
                        filter.weights[m] += turn * last[k - 1 - m];
                    filter.weights[k] = turn;
                }
                if (filter.size > 0)
                    filters_.push_back(filter);
            }
            top = bottom;
        }
    }
    return true;
}

bool AacChannel::readSpectrum(Bits &in, const AacBands &all)
{
    int32_t numbers[kAacFrames] = {};
    bool good = true;
    eachBand(all, [&](uint32_t group, uint32_t band, uint32_t at, uint32_t end) {
        const uint8_t book = books[group][band];
        if (book > Empty && book <= Escape)
            for (; at < end && good; at += kDigits[book].count)
                good = readNumbers(in, book, numbers + at);
    });
    for (uint32_t i = 0; i < pulseCount_; ++i) {
        int32_t &number = numbers[pulses_[i].at];
        number += number > 0 ? pulses_[i].height : -int32_t(pulses_[i].height);
    }
    std::fill(std::begin(spectrum), std::end(spectrum), 0.0);
    eachBand(all, [&](uint32_t group, uint32_t band, uint32_t at, uint32_t end) {
        if (books[group][band] == Empty || books[group][band] > Escape)
            return;
        const double level = levelOf(factors[group][band] - 100);
        for (; at < end; ++at)
            if (numbers[at])
                spectrum[at] = level * powerOf43(numbers[at]);
    });
    return good;
}

void AacChannel::addNoise(const AacBands &all, uint64_t seed)
{
    eachBand(all, [&](uint32_t group, uint32_t band, uint32_t at, uint32_t end) {
        if (books[group][band] != Noise)
            return;
        double energy = 0;
        for (uint32_t i = at; i < end; ++i) {
            seed = seed * 6364136223846793005u + 1442695040888963407u;
            spectrum[i] = double(int32_t(uint32_t(seed >> 32)));
            energy += spectrum[i] * spectrum[i];
        }
        const double level = energy > 0 ? levelOf(factors[group][band]) / std::sqrt(energy) : 0;
        for (uint32_t i = at; i < end; ++i)
            spectrum[i] *= level;
    });
}

void AacChannel::shape()
{
    for (const Filter &filter : filters_) {
        const ptrdiff_t step = filter.down ? -1 : 1;
        double *at = spectrum + filter.from + (filter.down ? filter.size - 1 : 0);
        for (uint32_t i = 0; i < filter.size; ++i, at += step)
            for (uint32_t k = 1; k <= std::min<uint32_t>(i, filter.order); ++k)
                *at -= filter.weights[k - 1] * at[-step * ptrdiff_t(k)];
    }
}

} // namespace srpss_audio
