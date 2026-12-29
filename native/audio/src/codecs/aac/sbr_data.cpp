// How the upper half of HE-AAC's sound is told (ISO/IEC 14496-3, 4.4.2.8 and 4.6.18.3): where in time its levels change, the
// levels as differences to the ones before them or below them, how much noise there is, and where a pure tone is.
#include "sbr_data.h"

#include <algorithm>
#include <cmath>

#include "sbr_tables.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kSlots = 16;
constexpr int kMostNoise = 30;

// Ten bits over everything behind them.
bool rightSum(Bits in, uint64_t end)
{
    const uint32_t told = in.read(10);
    uint32_t sum = 0;
    while (in.at() < end) {
        sum = (sum << 1) ^ (in.read(1) << 10);
        sum ^= sum & 0x400 ? 0x633 : 0;
    }
    return (sum & 0x3FF) == told;
}

// What is left is less than a byte, and behind it perhaps empty ones.
bool isFilled(Bits in, uint64_t end)
{
    if (in.at() > end)
        return false;
    in.skip((end - in.at()) % 8);
    while (in.at() < end)
        if (in.read(8))
            return false;
    return true;
}

} // namespace

void SbrReader::begin(const SbrHeader *header, const SbrPlacesHeader *places, bool first)
{
    now_ = {};
    now_.sides.begin(places, first);
    if (header)
        now_.header = *header, now_.divided = now_.bands.divide(*header, rate_);
}

void SbrReader::miss()
{
    for (Before &one : now_.before)
        one = {};
    now_.sides.miss();
}

bool SbrReader::read(Bits in, uint64_t end, bool checked)
{
    if (checked) {
        if (in.at() + 10 > end || !rightSum(in, end))
            return false;
        in.skip(10);
    }
    State next = now_;
    next.anew = next.spatial = false;
    if (in.read(1) && !readHeader(in, next, rate_))
        return false;
    if (!next.divided)
        return false;

    SbrSide sides[2];
    Told told[2];
    const bool pair = channels_ == 2;
    in.skip(in.read(1) * 4 * channels_); // reserved
    const bool coupled = pair && in.read(1); // the levels of both together, and how they share them
    const auto readFlattening = [&](SbrSide &side) {
        for (uint32_t i = 0; i < next.bands.noises; ++i)
            side.flatten[i] = uint8_t(in.read(2));
    };
    if (!readTimes(in, sides[0]) || (pair && !coupled && !readTimes(in, sides[1])))
        return false;
    if (coupled)
        sides[1] = sides[0];
    for (uint32_t c = 0; c < channels_; ++c)
        readWays(in, sides[c], told[c]);
    readFlattening(sides[0]);
    if (coupled)
        std::copy_n(sides[0].flatten, kSbrMostNoises, sides[1].flatten);
    else if (pair)
        readFlattening(sides[1]);
    for (uint32_t c = 0; c < channels_; ++c)
        if (!readLevels(in, next, coupled && c > 0, sides[c], next.before[c], told[c])
            || (coupled && !readNoise(in, next, c > 0, sides[c], next.before[c], told[c])))
            return false;
    for (uint32_t c = 0; c < channels_ && !coupled; ++c)
        if (!readNoise(in, next, false, sides[c], next.before[c], told[c]))
            return false;
    for (uint32_t c = 0; c < channels_; ++c)
        if (in.read(1))
            for (uint32_t i = 0; i < next.bands.levels[1]; ++i)
                sides[c].tones[i] = in.read(1) != 0;
    SbrPlaces places;
    if (in.read(1)) { // something that came later, each with a number
        uint32_t count = in.read(4);
        count += count == 15 ? in.read(8) : 0;
        next.spatial = !pair && count > 0 && in.peek(2) == 2;
        if (next.spatial) {
            Bits part = in;
            part.skip(2);
            next.sides.read(part, in.at() + uint64_t(count) * 8, places);
        }
        in.skip(uint64_t(count) * 8);
    }
    if (!isFilled(in, end))
        return false;

    if (coupled) {
        sides[0].known = sides[1].known = sides[0].known && sides[1].known;
        weighPair(next, told, sides);
    } else {
        for (uint32_t c = 0; c < channels_; ++c)
            weigh(next, told[c], sides[c]);
    }
    now_ = next;
    std::copy_n(sides, 2, sides_);
    places_ = places;
    return true;
}

bool SbrReader::readHeader(Bits &in, State &state, uint32_t rate)
{
    SbrHeader header;
    header.coarse = in.read(1) != 0;
    header.start = uint8_t(in.read(4)), header.stop = uint8_t(in.read(4)), header.skipped = uint8_t(in.read(3));
    in.skip(2);
    const bool divides = in.read(1) != 0, limits = in.read(1) != 0;
    if (divides)
        header.scale = uint8_t(in.read(2)), header.wide = uint8_t(in.read(1)), header.noise = uint8_t(in.read(2));
    if (limits) {
        header.limits = uint8_t(in.read(2)), header.limit = uint8_t(in.read(2));
        header.each = in.read(1) != 0, header.sharp = in.read(1) != 0;
    }
    state.anew = !state.divided || !state.header.likewise(header);
    if (state.anew)
        for (Before &one : state.before)
            one = {};
    if (state.anew || state.header.limits != header.limits)
        state.divided = state.bands.divide(header, rate);
    state.header = header;
    return state.divided;
}

bool SbrReader::readTimes(Bits &in, SbrSide &side)
{
    enum : uint32_t { Even, LateEnd, LateBegin, Late };
    const uint32_t kind = in.read(2);
    uint32_t pointer = 0;
    int edges[2 * 3 + 2] = {}; // more than are allowed can be told
    if (kind == Even) {
        side.parts = 1u << in.read(2);
        if (side.parts > kSbrMostParts)
            return false;
        side.whole = side.parts == 1;
        std::fill_n(side.fine, side.parts, in.read(1) != 0);
        for (uint32_t i = 0; i <= side.parts; ++i)
            edges[i] = int(i * kSlots / side.parts);
    } else {
        const auto begin = kind == LateEnd ? 0 : int(in.read(2));
        const auto end = int(kSlots) + (kind == LateBegin ? 0 : int(in.read(2)));
        const uint32_t behind = kind == LateEnd ? 0 : in.read(2), before = kind == LateBegin ? 0 : in.read(2);
        side.parts = behind + before + 1;
        edges[0] = begin, edges[side.parts] = end;
        for (uint32_t i = 1; i <= behind; ++i)
            edges[i] = edges[i - 1] + 2 * int(in.read(2)) + 2;
        for (uint32_t i = 1; i <= before; ++i)
            edges[side.parts - i] = edges[side.parts - i + 1] - 2 * int(in.read(2)) - 2;
        if (side.parts > kSbrMostParts)
            return false;
        pointer = in.read(side.parts > 3 ? 3 : side.parts > 1 ? 2 : 1);
        if (pointer > side.parts)
            return false;
        for (uint32_t i = 0; i < side.parts; ++i)
            side.fine[kind == LateEnd ? side.parts - 1 - i : i] = in.read(1) != 0;
        if (kind == LateBegin)
            side.hit = pointer > 1 ? int(pointer) - 1 : -1;
        else
            side.hit = pointer > 0 ? int(side.parts + 1 - pointer) : -1;
    }
    for (uint32_t i = 0; i < side.parts; ++i)
        if (edges[i] < 0 || edges[i] >= edges[i + 1])
            return false;
    std::transform(edges, edges + side.parts + 1, side.edges, [](int edge) { return uint8_t(edge); });
    // Of the noise there are two parts at most. They meet at the sudden sound, if there is one.
    side.noiseParts = side.parts > 1 ? 2 : 1;
    side.noiseEdges[0] = side.edges[0], side.noiseEdges[side.noiseParts] = side.edges[side.parts];
    if (side.parts > 1) {
        const uint32_t middle = kind == Even ? side.parts / 2
            : kind == LateBegin && pointer == 0 ? 1
            : pointer < 2 ? side.parts - 1 : uint32_t(side.hit);
        side.noiseEdges[1] = side.edges[middle];
    }
    return true;
}

void SbrReader::readWays(Bits &in, const SbrSide &side, Told &told)
{
    for (uint32_t i = 0; i < side.parts; ++i)
        told.inTime[i] = in.read(1) != 0;
    for (uint32_t i = 0; i < side.noiseParts; ++i)
        told.noiseInTime[i] = in.read(1) != 0;
}

// `balance`: how a pair shares its levels, told in double steps.
bool SbrReader::readLevels(Bits &in, const State &state, bool balance, SbrSide &side, Before &before, Told &told)
{
    // One set of levels for a whole packet is always told in small steps.
    told.coarse = state.header.coarse && !side.whole;
    const int unit = balance ? 2 : 1, most = told.coarse ? 63 : 127;
    const uint32_t bits = 7 - told.coarse - balance, fine = state.bands.levels[1];
    const int none = balance ? (told.coarse ? 12 : 24) : told.coarse ? 31 : 60;
    side.known = true;
    for (uint32_t part = 0; part < side.parts; ++part) {
        const uint32_t count = state.bands.levels[side.fine[part]];
        // Where a coarse level lies among the fine ones, of which it has two, or the first one only one.
        const auto place = [&](uint32_t i) { return side.fine[part] || i == 0 ? i : 2 * i - fine % 2; };
        const bool inTime = told.inTime[part];
        const AacBook &book = kSbrLevelBooks[balance][told.coarse][!inTime];
        int level = 0;
        for (uint32_t i = 0; i < count; ++i) {
            if (i == 0 && !inTime)
                level = unit * int(in.read(bits));
            else
                level = (inTime ? before.levels[place(i)] : level) + unit * (int(book.read(in)) - none);
            if (level < 0 || level > most) {
                if (!inTime || before.known)
                    return false;
                level = 0; // nobody knows what it is
            }
            told.levels[part][i] = int16_t(level);
        }
        for (uint32_t i = 0; i < count; ++i)
            std::fill(before.levels + place(i), before.levels + (i + 1 < count ? place(i + 1) : fine), told.levels[part][i]);
        before.known = before.known || !inTime;
        side.known = side.known && before.known;
    }
    return true;
}

bool SbrReader::readNoise(Bits &in, const State &state, bool balance, SbrSide &side, Before &before, Told &told)
{
    const int unit = balance ? 2 : 1, none = balance ? 12 : 31;
    for (uint32_t part = 0; part < side.noiseParts; ++part) {
        const bool inTime = told.noiseInTime[part];
        const AacBook &book = inTime ? kSbrNoiseBooks[balance] : kSbrLevelBooks[balance][1][1];
        int level = 0;
        for (uint32_t i = 0; i < state.bands.noises; ++i) {
            if (i == 0 && !inTime)
                level = unit * int(in.read(5));
            else
                level = (inTime ? before.noise[i] : level) + unit * (int(book.read(in)) - none);
            if (level < 0 || level > kMostNoise) {
                if (!inTime || before.noiseKnown)
                    return false;
                level = 0;
            }
            told.noise[part][i] = before.noise[i] = int16_t(level);
        }
        before.noiseKnown = before.noiseKnown || !inTime;
        side.known = side.known && before.noiseKnown;
    }
    return true;
}

// Steps become powers.
void SbrReader::weigh(const State &state, const Told &told, SbrSide &side)
{
    for (uint32_t part = 0; part < side.parts; ++part)
        for (uint32_t i = 0; i < state.bands.levels[side.fine[part]]; ++i)
            side.levels[part][i] = 64 * std::exp2(told.levels[part][i] * (told.coarse ? 1 : 0.5));
    for (uint32_t part = 0; part < side.noiseParts; ++part)
        for (uint32_t i = 0; i < state.bands.noises; ++i)
            side.noise[part][i] = std::exp2(6 - told.noise[part][i]);
}

void SbrReader::weighPair(const State &state, const Told *told, SbrSide *sides)
{
    const double step = told->coarse ? 1 : 0.5;
    const auto share = [&](double both, double right, double &toLeft, double &toRight) {
        toLeft = 2 * both / (1 + std::exp2(12 - right));
        toRight = 2 * both / (1 + std::exp2(right - 12));
    };
    for (uint32_t part = 0; part < sides->parts; ++part)
        for (uint32_t i = 0; i < state.bands.levels[sides->fine[part]]; ++i)
            share(64 * std::exp2(told[0].levels[part][i] * step), told[1].levels[part][i] * step, sides[0].levels[part][i],
                  sides[1].levels[part][i]);
    for (uint32_t part = 0; part < sides->noiseParts; ++part)
        for (uint32_t i = 0; i < state.bands.noises; ++i)
            share(std::exp2(6 - told[0].noise[part][i]), told[1].noise[part][i], sides[0].noise[part][i], sides[1].noise[part][i]);
}

} // namespace srpss_audio
