#include "sbr_bands.h"

#include <algorithm>
#include <cmath>

#include "sbr_tables.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kTop = 64;

uint32_t rounded(double value) { return uint32_t(value + 0.5); }

const SbrRate &rateOf(uint32_t rate)
{
    const SbrRate *one = kSbrRates;
    while (rate >= one->below)
        ++one;
    return *one;
}

// The widths of `count` bands from `from` to `to`, each as many times wider than the one before it as whole numbers allow,
// from the narrowest to the widest.
void widthsOf(uint32_t from, uint32_t to, uint32_t count, int *widths)
{
    for (uint32_t i = 0, before = from; i < count; ++i) {
        const uint32_t edge = rounded(from * std::pow(double(to) / from, double(i + 1) / count));
        widths[i] = int(edge - before), before = edge;
    }
    std::sort(widths, widths + count);
}

uint32_t firstOf(const SbrRate &rate, uint32_t code) { return uint32_t(int(rounded(rate.lowest * 128.0 / rate.rate)) + rate.starts[code]); }

uint32_t lastOf(const SbrRate &rate, uint32_t code, uint32_t first)
{
    if (code >= 14)
        return std::min(kTop, (code - 12) * first);
    const uint32_t least = rounded(rate.lowest * 256.0 / rate.rate);
    int widths[13];
    widthsOf(least, kTop, 13, widths);
    uint32_t last = least;
    for (uint32_t i = 0; i < code; ++i)
        last += uint32_t(widths[i]);
    return std::min(kTop, last);
}

// All the bands there could be, from which a header then leaves out the first ones. The number of them, 0: impossible.
uint32_t allBands(const SbrHeader &header, uint32_t first, uint32_t last, uint8_t *edges)
{
    int widths[2 * kTop];
    uint32_t count = 0;
    if (header.scale == 0) { // equally wide, and what is left over goes to the ones at an end
        const uint32_t width = header.wide ? 2 : 1;
        count = 2 * rounded(header.wide ? (last - first) / 4.0 : (last - first) / 2);
        std::fill_n(widths, count, int(width));
        int missing = int(last) - int(first + count * width);
        for (uint32_t i = 0; count > 0 && missing != 0; ++i)
            if (missing < 0)
                --widths[i], ++missing;
            else
                ++widths[count - 1 - i], --missing;
    } else { // so many for each octave, and above the first one perhaps fewer
        const uint32_t perOctave = 14 - 2 * header.scale;
        const bool two = 10000 * last > 22449 * first;
        const uint32_t middle = two ? 2 * first : last;
        count = 2 * rounded(perOctave * std::log2(double(middle) / first) / 2);
        widthsOf(first, middle, count, widths);
        if (two && count > 0) {
            const uint32_t more = 2 * rounded(perOctave * std::log2(double(last) / middle) / (header.wide ? 2.6 : 2));
            int *const upper = widths + count, widest = widths[count - 1];
            if (more == 0)
                return 0;
            widthsOf(middle, last, more, upper);
            if (upper[0] < widest) { // none may be narrower than the ones below it
                const int change = std::min(widest - upper[0], (upper[more - 1] - upper[0]) / 2);
                upper[0] += change, upper[more - 1] -= change;
                std::sort(upper, upper + more);
            }
            count += more;
        }
    }
    if (count == 0 || count > kSbrMostLevels || std::any_of(widths, widths + count, [](int width) { return width <= 0; }))
        return 0;
    edges[0] = uint8_t(first);
    for (uint32_t i = 0; i < count; ++i)
        edges[i + 1] = uint8_t(edges[i] + widths[i]);
    return count;
}

} // namespace

bool SbrBands::divide(const SbrHeader &header, uint32_t rate)
{
    *this = {};
    const SbrRate &known = rateOf(rate);
    const uint32_t first = firstOf(known, header.start), last = lastOf(known, header.stop, first);
    if (last <= first || last - first > known.most)
        return false;
    uint8_t all[kSbrMostLevels + 1];
    const uint32_t count = allBands(header, first, last, all);
    if (count <= header.skipped)
        return false;
    levels[1] = count - header.skipped, levels[0] = (levels[1] + 1) / 2;
    std::copy_n(all + header.skipped, levels[1] + 1, edges[1]);
    from = edges[1][0], to = edges[1][levels[1]];
    if (from > kTop / 2)
        return false;
    edges[0][0] = edges[1][0];
    for (uint32_t i = 1; i <= levels[0]; ++i)
        edges[0][i] = edges[1][2 * i - levels[1] % 2];

    noises = std::max(1u, rounded(header.noise * std::log2(double(to) / from)));
    if (noises > kSbrMostNoises)
        return false;
    noiseEdges[0] = edges[0][0];
    for (uint32_t i = 1, at = 0; i <= noises; ++i)
        noiseEdges[i] = edges[0][at += (levels[0] - at) / (noises + 1 - i)];

    if (!copyFrom(all, count, first, rate))
        return false;
    limitTo(header.limits);
    return true;
}

// The upper half is copied from below in pieces that begin at a band's edge, keep odd bands odd and leave out the lowest one.
bool SbrBands::copyFrom(const uint8_t *all, uint32_t count, uint32_t first, uint32_t rate)
{
    const uint32_t goal = rounded(2048000.0 / rate); // the first piece ends about 16 kHz
    uint32_t next = 0, end = first, done = from;
    if (goal < to)
        while (all[next] < goal)
            ++next;
    else
        next = count;
    for (uint32_t edge = 0, tries = 0; edge != to; ++tries) {
        if (tries > 2 * kSbrMostLevels)
            return false;
        uint32_t odd = 0, i = next + 1;
        do {
            edge = all[--i];
            odd = (edge + first) % 2;
        } while (i > 0 && edge > first - 1 + end - odd);
        if (edge > done) {
            if (copies == kSbrMostCopies)
                return false;
            const uint32_t size = edge - done;
            copied[copies++] = { uint8_t(first - odd - size), uint8_t(size) };
            done = end = edge;
        } else {
            end = from;
        }
        if (all[next] < edge + 3)
            next = count;
    }
    if (copies > 1 && copied[copies - 1].size < 3)
        --copies;
    return copies > 0;
}

// The bands that share a limit are those of the coarse levels, divided where a piece ends and joined where they are narrow.
void SbrBands::limitTo(uint32_t code)
{
    if (code == 0) {
        limits = 1, limitEdges[0] = uint8_t(from), limitEdges[1] = uint8_t(to);
        return;
    }
    static constexpr double kPerOctave[] = { 1.2, 2, 3 };
    uint8_t ends[kSbrMostCopies + 1] = { uint8_t(from) }, table[kSbrMostLevels / 2 + kSbrMostCopies + 1] = {};
    uint32_t count = levels[0] + 1;
    std::copy_n(edges[0], count, table);
    for (uint32_t i = 1; i < copies; ++i)
        table[count++] = ends[i] = uint8_t(ends[i - 1] + copied[i - 1].size);
    ends[copies] = uint8_t(to); // also where the piece behind the last one was too narrow
    std::sort(table, table + count);
    const auto isEnd = [&](uint8_t edge) { return std::find(ends, ends + copies + 1, edge) != ends + copies + 1; };
    limitEdges[0] = table[0];
    uint32_t kept = 1;
    for (uint32_t i = 1; i < count; ++i) {
        uint8_t &before = limitEdges[kept - 1];
        const uint8_t edge = table[i];
        if (std::log2(double(edge) / before) * kPerOctave[code - 1] >= 0.49)
            limitEdges[kept++] = edge;
        else if (edge != before && isEnd(edge)) { // too near: the one that is no piece's end goes
            if (isEnd(before))
                limitEdges[kept++] = edge;
            else
                before = edge;
        }
    }
    limits = kept - 1;
}

} // namespace srpss_audio
