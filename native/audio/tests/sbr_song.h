#pragma once

// The upper half of HE-AAC's sound (ISO/IEC 14496-3, 4.6.18). As for AAC's lower half (aac_song.h), what a packet says is
// drawn at random and written bit by bit, and what must come out is computed from the standard's formulas as they stand
// there. The names are the standard's, too.
#include <climits>
#include <complex>
#include <optional>

#include "../src/codecs/aac/sbr_places_tables.h"
#include "../src/codecs/aac/sbr_tables.h"
#include "aac_song.h"

namespace test {

using Number = std::complex<double>;
using Slots = std::vector<std::vector<Number>>; // slot after slot of the filterbank, a number for each band

inline int nint(double value) { return int(std::floor(value + 0.5)); }

// ---- The filterbank ----

inline double sbrWindow(int n) // c[n] of the standard's table
{
    return n <= 320 ? kSbrWindow[n] : (n == 384 || n == 512 ? -1 : 1) * kSbrWindow[640 - n];
}

// Every 32 samples the last 320 of them, under the window, are added up over each band's turns.
inline Slots analysed(const std::vector<double> &sound)
{
    static const std::vector<Number> turns = [] {
        std::vector<Number> all;
        for (int k = 0; k < 32; ++k)
            for (int n = 0; n < 64; ++n)
                all.push_back(2.0 * std::polar(1.0, kPi / 64 * (k + 0.5) * (2 * n - 0.5)));
        return all;
    }();
    Slots all;
    for (size_t end = 32; end <= sound.size(); end += 32) {
        double u[64] = {};
        for (int n = 0; n < 320; ++n)
            u[n % 64] += (end > size_t(n) ? sound[end - 1 - size_t(n)] * 32768 : 0) * sbrWindow(2 * n);
        std::vector<Number> now(32);
        for (size_t k = 0; k < 32; ++k)
            for (size_t n = 0; n < 64; ++n)
                now[k] += u[n] * turns[k * 64 + n];
        all.push_back(now);
    }
    return all;
}

// 64 samples for each slot, or 32 from the lower 32 bands only.
inline std::vector<double> synthesised(const Slots &bands, bool halved)
{
    const int count = halved ? 32 : 64;
    std::vector<Number> turns;
    for (int k = 0; k < count; ++k)
        for (int n = 0; n < 2 * count; ++n)
            turns.push_back(std::polar(1.0 / 64, kPi / (2 * count) * (k + 0.5) * (2 * n - (halved ? 127.5 : 255))));
    std::vector<double> v(size_t(20 * count)), sound;
    for (const std::vector<Number> &now : bands) {
        std::copy_backward(v.begin(), v.end() - 2 * count, v.end());
        for (int n = 0; n < 2 * count; ++n) {
            double sum = 0;
            for (int k = 0; k < count; ++k)
                sum += (now[size_t(k)] * turns[size_t(k * 2 * count + n)]).real();
            v[size_t(n)] = sum;
        }
        for (int k = 0; k < count; ++k) {
            double sum = 0;
            for (int n = 0; n < 5; ++n) {
                sum += v[size_t(4 * count * n + k)] * sbrWindow((halved ? 2 : 1) * (2 * count * n + k));
                sum += v[size_t(4 * count * n + 3 * count + k)] * sbrWindow((halved ? 2 : 1) * (2 * count * n + count + k));
            }
            sound.push_back(sum / 32768);
        }
    }
    return sound;
}

// ---- The bands ----

struct DrawnHeader {
    int ampRes = 0, startFreq = 0, stopFreq = 0, xoverBand = 0;
    int freqScale = 2, alterScale = 1, noiseBands = 2;
    int limiterBands = 2, limiterGains = 2, interpolFreq = 1, smoothingMode = 1;
};

struct Division {
    int kx = 0, M = 0;
    std::vector<int> fHigh, fLow, fNoise, fLim;
    std::vector<int> patchStart, patchSubbands;
    bool usual = true; // FFmpeg limits the same bands together (07_HE_AAC.md, "What steps 1 to 4 found")
};

// The widths of `count` bands between two borders, in rising order.
inline std::vector<int> spread(int from, int to, int count)
{
    std::vector<int> widths;
    for (int k = 1; k <= count; ++k)
        widths.push_back(nint(from * std::pow(double(to) / from, double(k) / count)) - nint(from * std::pow(double(to) / from, double(k - 1) / count)));
    std::sort(widths.begin(), widths.end());
    return widths;
}

// Nothing if the format does not allow such a header.
inline std::optional<Division> divide(const DrawnHeader &header, int fs)
{
    const SbrRate &rate = *std::find_if(std::begin(kSbrRates), std::end(kSbrRates), [&](const SbrRate &one) { return int(one.rate) == fs; });
    const int startMin = nint((fs < 32000 ? 3000 : fs < 64000 ? 4000 : 5000) * 128.0 / fs);
    const int stopMin = nint((fs < 32000 ? 6000 : fs < 64000 ? 8000 : 10000) * 128.0 / fs);
    const int k0 = startMin + rate.starts[header.startFreq];
    int k2 = stopMin;
    if (header.stopFreq < 14) {
        const std::vector<int> widths = spread(stopMin, 64, 13);
        for (int i = 0; i < header.stopFreq; ++i)
            k2 += widths[size_t(i)];
    } else {
        k2 = (header.stopFreq - 12) * k0;
    }
    k2 = std::min(k2, 64);
    if (k2 <= k0 || k2 - k0 > (fs <= 32000 ? 48 : fs <= 44100 ? 35 : 32))
        return {};

    std::vector<int> widths;
    if (header.freqScale == 0) {
        const int dk = header.alterScale ? 2 : 1;
        const int count = header.alterScale ? 2 * nint((k2 - k0) / 4.0) : 2 * ((k2 - k0) / 2);
        if (count == 0)
            return {};
        widths.assign(size_t(count), dk);
        int left = k2 - (k0 + count * dk);
        for (size_t k = 0; left < 0; ++k)
            --widths[k], ++left;
        for (size_t k = widths.size() - 1; left > 0; --k)
            ++widths[k], --left;
    } else {
        const int bands = 14 - 2 * header.freqScale;
        const bool two = double(k2) / k0 > 2.2449;
        const int k1 = two ? 2 * k0 : k2;
        widths = spread(k0, k1, 2 * nint(bands * std::log2(double(k1) / k0) / 2));
        if (two) {
            const int count = 2 * nint(bands * std::log2(double(k2) / k1) / (2 * (header.alterScale ? 1.3 : 1.0)));
            if (count == 0 || widths.empty())
                return {};
            std::vector<int> upper = spread(k1, k2, count);
            if (upper.front() < widths.back()) {
                const int change = std::min(widths.back() - upper.front(), (upper.back() - upper.front()) / 2);
                upper.front() += change, upper.back() -= change;
                std::sort(upper.begin(), upper.end());
            }
            widths.insert(widths.end(), upper.begin(), upper.end());
        }
    }
    std::vector<int> fMaster { k0 };
    for (const int width : widths) {
        if (width < 1)
            return {};
        fMaster.push_back(fMaster.back() + width);
    }
    const int nMaster = int(fMaster.size()) - 1, nHigh = nMaster - header.xoverBand;
    if (nHigh < 1)
        return {};

    Division all;
    all.fHigh.assign(fMaster.begin() + header.xoverBand, fMaster.end());
    all.kx = all.fHigh.front(), all.M = all.fHigh.back() - all.kx;
    if (all.kx > 32)
        return {};
    const int nLow = (nHigh + 1) / 2;
    all.fLow = { all.kx };
    for (int k = 1; k <= nLow; ++k)
        all.fLow.push_back(all.fHigh[size_t(2 * k - nHigh % 2)]);
    const int nQ = std::max(1, nint(header.noiseBands * std::log2(double(all.kx + all.M) / all.kx)));
    if (nQ > 5)
        return {};
    all.fNoise = { all.kx };
    for (int k = 1, i = 0; k <= nQ; ++k)
        all.fNoise.push_back(all.fLow[size_t(i += (nLow - i) / (nQ + 1 - k))]);

    // The patches, as the standard's flow chart has it.
    int msb = k0, usb = all.kx, k = nMaster, sb = 0;
    const int goalSb = nint(2.048e6 / fs);
    if (goalSb < all.kx + all.M)
        for (int i = k = 0; fMaster[size_t(i)] < goalSb; ++i)
            k = i + 1;
    for (int tries = 0; sb != all.kx + all.M; ++tries) {
        int j = k + 1, odd = 0;
        do
            sb = fMaster[size_t(--j)], odd = (sb - 2 + k0) % 2;
        while (sb > k0 - 1 + msb - odd);
        const int subbands = std::max(sb - usb, 0);
        if (subbands > 0) {
            all.patchSubbands.push_back(subbands), all.patchStart.push_back(k0 - odd - subbands);
            usb = msb = sb;
        } else {
            msb = all.kx;
        }
        if (fMaster[size_t(k)] - sb < 3)
            k = nMaster;
        if (tries > 100 || all.patchStart.size() > 5)
            return {};
    }
    if (all.patchStart.size() > 1 && all.patchSubbands.back() < 3)
        all.patchSubbands.pop_back(), all.patchStart.pop_back();

    if (header.limiterBands == 0) {
        all.fLim = { all.kx, all.kx + all.M };
    } else {
        std::vector<int> borders { all.kx };
        for (const int subbands : all.patchSubbands)
            borders.push_back(borders.back() + subbands);
        const auto joined = [&] {
            const auto isBorder = [&](int one) { return std::find(borders.begin(), borders.end(), one) != borders.end(); };
            std::vector<int> fLim = all.fLow;
            fLim.insert(fLim.end(), borders.begin() + 1, borders.end() - 1);
            std::sort(fLim.begin(), fLim.end());
            const double limBands = header.limiterBands == 1 ? 1.2 : header.limiterBands;
            for (size_t i = 1; i < fLim.size();) {
                const int here = fLim[i], before = fLim[i - 1];
                if (std::log2(double(here) / before) * limBands >= 0.49)
                    ++i;
                else if (here == before || !isBorder(here))
                    fLim.erase(fLim.begin() + ptrdiff_t(i));
                else if (!isBorder(before))
                    fLim.erase(fLim.begin() + ptrdiff_t(i) - 1);
                else
                    ++i;
            }
            return fLim;
        };
        const std::vector<int> below = joined(); // as FFmpeg has them, if the last patch fell away above
        borders.back() = all.kx + all.M;
        all.fLim = joined();
        all.usual = all.fLim == below;
    }
    return all;
}

// ---- What a packet says ----

struct DrawnSide {
    std::vector<int> tE, freqRes, tQ; // borders and resolutions of the envelopes, borders of the noise floors
    int lA = -1;
    int ampRes = 0;
    bool alone = true; // its levels need no packet before it
    std::vector<int> invfMode, addHarmonic;
    std::vector<std::vector<int>> E, Q; // as whole steps
    std::vector<std::vector<double>> EOrig, QOrig;
};
struct DrawnPlaces { // where one channel lies between two sides, the standard's ps_data()
    int bands = 0, most = 0;           // how many have a level, 0: none, and all is in the middle; and how many steps there are on each side of it
    std::vector<int> borders;          // up to which slot each envelope goes. Of a packet without levels and envelopes: its end
    std::vector<std::vector<int>> iid; // the levels of each, as steps
    std::vector<uint8_t> bytes;        // as it was written
    size_t bits = 0;
};
struct DrawnUpper { // of one element in one packet
    bool there = false, reset = false;
    bool spatial = false; // it can make two channels of one
    std::optional<DrawnPlaces> places; // and says where they are
    DrawnHeader header;
    Division division;
    std::vector<DrawnSide> sides;
};

// Of an upper half, by its bits [from, to): the remainder of a division by x^10 + x^9 + x^5 + x^4 + x + 1.
inline uint32_t checksum(const std::vector<uint8_t> &bytes, uint64_t from, uint64_t to)
{
    uint32_t sum = 0;
    for (uint64_t i = from; i < to; ++i) {
        const uint32_t out = ((sum >> 9) ^ (bytes[size_t(i / 8)] >> (7 - i % 8))) & 1;
        sum = ((sum << 1) & 0x3FF) ^ (out ? 0x233 : 0);
    }
    return sum;
}

// The levels that a difference in time is told to. They stay, as steps, under a header with more or fewer bands or finer steps: ten bands are two of
// twenty each, and one that was not told before lies in the middle.
struct LastLevels {
    std::vector<int> steps = std::vector<int>(34);

    std::vector<int> of(int bands) const
    {
        std::vector<int> all;
        for (int b = 0; b < bands; ++b)
            all.push_back(steps[size_t(bands == 10 ? 2 * b : b)]);
        return all;
    }
    void tell(const std::vector<int> &levels) // none: the middle
    {
        const size_t wide = levels.size() == 10 ? 2 : 1;
        for (size_t b = 0; b < steps.size(); ++b)
            steps[b] = b / wide < levels.size() ? levels[b / wide] : 0;
    }
};

// Which of the file's bands lie in band k of the filterbank, by the standard's tables for 20 and 34 of them.
inline std::vector<int> placesIn(int k, int bands)
{
    if (bands == 10) {
        std::vector<int> halves;
        for (const int b : placesIn(k, 20))
            halves.push_back(b / 2);
        return halves;
    }
    static const std::vector<std::vector<int>> kLow20 { { 0, 1, 2, 3 }, { 4, 5 }, { 6, 7 } },
        kLow34 { { 0, 1, 2, 3, 4, 5 }, { 6, 7, 8, 9 }, { 10, 11 }, { 12, 13 }, { 14, 15 } };
    static const std::vector<int> kWide20 { 1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 12, 29 }, kWide34 { 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 23 };
    const auto &low = bands == 34 ? kLow34 : kLow20;
    if (size_t(k) < low.size())
        return low[size_t(k)];
    int b = low.back().back() + 1, end = int(low.size());
    for (const int wide : bands == 34 ? kWide34 : kWide20) {
        if (k < (end += wide))
            break;
        ++b;
    }
    return { b };
}

struct UpperTools {
    bool changing = false; // another header now and then
    int smoothingMode = -1, interpolFreq = -1, coupling = -1; // -1: as it is drawn
    bool flattening = true, tones = true;
    bool gaps = false;  // some packets say nothing of the upper half, some nothing of the two sides
    bool early = false; // some begin before the last one's end, which no encoder may write
    // Only what FFmpeg understands as we do: no header whose limits depend on a last patch that fell away, no tone that would
    // have to be known again under a new header, and no coupled pair while its sides remember other modes of the filter for
    // bands of noise that the header does not have.
    bool usual = false;
    bool rare = false;    // the header comes with the first packet and never again
    int second = INT_MAX; // from this packet on each one can make two channels of one: HE-AAC v2
    // Two sides as every decoder must play them, or -1: they differ in nothing but how loud they are, a level that changes does so from
    // one slot to the next, and the file's bands inside one of the filterbank have one level; if there are 34, all inside its lowest six,
    // because the format cuts the lowest five into pieces that reach over into the next one. The number is that of the bands' division. Now and then
    // a header says that there are no levels.
    int sudden = -1;
};

// The way to a symbol's end in a book.
inline bool wayTo(const SbrFork *book, int at, int symbol, std::string &way)
{
    for (const int bit : { 0, 1 }) {
        const int next = book[at].next[bit];
        way += bit ? '1' : '0';
        if (next > 0 ? wayTo(book, next, symbol, way) : -next == symbol)
            return true;
        way.pop_back();
    }
    return false;
}

class UpperDrawer {
public:
    UpperDrawer(uint32_t fs, size_t channels, uint64_t seed, const UpperTools &tools) : fs_(int(fs)), channels_(channels), random_(seed), tools_(tools) { }

    // The next packet's upper half, as a fill element.
    DrawnUpper draw(BitWriter &out)
    {
        DrawnUpper now = drawOne(out);
        ++packet_;
        return now;
    }

private:
    DrawnUpper drawOne(BitWriter &out)
    {
        DrawnUpper now;
        if (tools_.gaps && !division_.fHigh.empty() && random_.below(6) == 0) { // the next levels cannot be told as differences to these
            before_[0] = before_[1] = {}, late_[0] = late_[1] = 0;
            iidLost_ = true;
            return now;
        }
        now.there = true;
        const UpperDrawer before = *this;
        BitWriter inside;
        const bool first = division_.fHigh.empty();
        const bool other = first || (tools_.changing && random_.below(6) == 0);
        if (other)
            now.reset = drawHeader() || first;
        const bool told = other || (!tools_.rare && random_.below(5) == 0);
        inside.put(told, 1);
        if (told)
            putHeader(inside);
        now.header = header_, now.division = division_;
        now.sides.resize(channels_);
        if (now.reset)
            before_[0] = before_[1] = {};
        putSides(inside, now.sides, now.reset);
        const bool second = packet_ >= tools_.second;
        if (second && channels_ == 1) {
            now.spatial = !tools_.gaps || below(6) > 0;
            inside.put(now.spatial, 1);
            if (now.spatial) {
                now.places = drawPlaces();
                const auto bytes = uint32_t((2 + now.places->bits + 7) / 8 + (tools_.usual ? 0 : random_.below(3)));
                if (bytes > 270) { // more cannot be told: another one
                    const test::Random random = random_;
                    *this = before, random_ = random;
                    return drawOne(out);
                }
                inside.put(std::min(bytes, 15u), 4);
                if (bytes >= 15)
                    inside.put(bytes - 15, 8);
                inside.put(2, 2);
                for (size_t i = 0; i < bytes * 8 - 2; ++i)
                    inside.put(i < now.places->bits && ((now.places->bytes[i / 8] >> (7 - i % 8)) & 1u), 1);
            }
        } else if (second || random_.below(4) == 0) { // something we do not know
            const auto bytes = uint32_t(1 + random_.below(20));
            inside.put(1, 1), inside.put(std::min(bytes, 15u), 4);
            if (bytes >= 15)
                inside.put(bytes - 15, 8);
            const auto kind = second ? uint64_t(2) : uint64_t(random_.below(tools_.usual ? 2 : 3));
            now.spatial = channels_ == 1 && kind == 2;
            inside.put(kind, 2), inside.put(0, 6);
            for (uint32_t i = 1; i < bytes; ++i)
                inside.put(uint64_t(random_.below(256)), 8);
        } else {
            inside.put(0, 1);
        }
        const bool checked = random_.below(3) == 0;
        const size_t bits = 4 + (checked ? 10 : 0) + inside.count(), bytes = (bits + 7) / 8;
        if (bytes > 269) { // more a fill element cannot hold: another one
            const test::Random random = random_;
            *this = before, random_ = random;
            return drawOne(out);
        }
        while (inside.count() < bytes * 8 - 4 - (checked ? 10 : 0))
            inside.put(uint64_t(random_.below(2)), 1);
        out.put(6, 3), out.put(std::min<size_t>(bytes, 15), 4);
        if (bytes >= 15)
            out.put(bytes - 14, 8);
        out.put(checked ? 14 : 13, 4);
        const auto bitOf = [&](size_t i) { return (inside.bytes[i / 8] >> (7 - i % 8)) & 1u; };
        if (checked)
            out.put(checksum(inside.bytes, 0, inside.count()), 10);
        for (size_t i = 0; i < inside.count(); ++i)
            out.put(bitOf(i), 1);
        return now;
    }

    struct Before {
        std::vector<int> E, Q; // in high resolution
        int ampRes = 0;
    };

    int below(int limit) { return int(random_.below(limit)); }

    // Every form that it can have, though no encoder uses them all.
    DrawnPlaces drawPlaces()
    {
        static constexpr int kBands[] = { 10, 20, 34 };
        DrawnPlaces now;
        BitWriter out;
        const bool told = !placesTold_ || (!tools_.rare && below(tools_.sudden >= 0 && iidMode_ < 0 ? 2 : 5) == 0);
        out.put(told, 1);
        bool other = false; // levels of another kind than before, or the first ones
        if (told) {
            const bool none = tools_.sudden >= 0 ? placesTold_ && below(3) == 0 : below(8) == 0;
            const int iid = none ? -1 : tools_.sudden >= 0 ? tools_.sudden : below(6), icc = tools_.sudden >= 0 ? tools_.sudden : below(4) ? below(6) : -1;
            other = iid != iidMode_;
            if (icc != iccMode_)
                iccBefore_.clear();
            iidMode_ = iid, iccMode_ = icc, placesMore_ = tools_.sudden < 0 && below(3) == 0, placesTold_ = true;
            for (const int mode : { iid, icc }) {
                out.put(mode >= 0, 1);
                if (mode >= 0)
                    out.put(uint64_t(mode), 3);
            }
            out.put(placesMore_, 1);
        }
        bool free = below(2) != 0;
        int code = below(4);
        std::vector<std::vector<int>> wanted; // the levels, where they are not drawn one by one
        if (tools_.sudden >= 0) {
            const auto drawn = [&] {
                const int bands = kBands[iidMode_ % 3], most = kPlaceMost[iidMode_ >= 3];
                std::vector<int> levels;
                levels.resize(size_t(bands));
                for (int k = 0; k < 64; ++k) {
                    const int level = below(2 * most + 1) - most;
                    for (const int b : placesIn(k, bands))
                        levels[size_t(b)] = bands == 34 && k > 0 && k < 6 ? levels[0] : level;
                }
                return levels;
            };
            if (iidMode_ < 0) { // the way to the middle has one slot, and from then on it does not matter
                free = free || other;
                if (other)
                    code = below(4), now.borders = { 1 };
            } else if (other) {
                free = true, code = 0, now.borders = { 1 }, wanted = { drawn() };
            } else if (free) {
                code = code < 2 ? 1 : 3;
                const int first = 1 + below(28), second = first + 2 + below(30 - first);
                const std::vector<int> levels = drawn();
                now.borders = { first, first + 1 }, wanted = { iidLast_.of(int(levels.size())), levels };
                if (code == 3)
                    now.borders.insert(now.borders.end(), { second, second + 1 }), wanted.insert(wanted.end(), { levels, drawn() });
            } else {
                wanted.assign(4, iidLast_.of(kBands[iidMode_ % 3]));
            }
        }
        const int envelopes = free ? code + 1 : (1 << code) / 2;
        out.put(free, 1), out.put(uint64_t(code), 2);
        while (int(now.borders.size()) < envelopes) {
            const int border = free ? 1 + below(32) : 32 * (int(now.borders.size()) + 1) / envelopes;
            if (std::find(now.borders.begin(), now.borders.end(), border) == now.borders.end())
                now.borders.push_back(border);
        }
        std::sort(now.borders.begin(), now.borders.end());
        for (size_t e = 0; free && e < now.borders.size(); ++e)
            out.put(uint64_t(now.borders[e] - 1), 5);
        const auto put = [&](std::vector<int> &before, int bands, int least, int most, const std::vector<int> &is, const SbrFork *const (&books)[2]) {
            const bool inTime = !before.empty() && below(2);
            out.put(inTime, 1);
            std::vector<int> values;
            for (int b = 0; b < bands; ++b) {
                const int beside = b ? values.back() : 0;
                values.push_back(!is.empty() ? is[size_t(b)] : below(3) ? std::clamp(beside + below(5) - 2, least, most) : least + below(most - least + 1));
                std::string way;
                wayTo(books[inTime], 0, values.back() - (inTime ? before[size_t(b)] : beside) + (least ? 2 * most : most), way);
                for (const char bit : way)
                    out.put(bit == '1', 1);
            }
            before = values;
        };
        if (iidMode_ >= 0) {
            now.bands = kBands[iidMode_ % 3], now.most = kPlaceMost[iidMode_ >= 3];
            for (int e = 0; e < envelopes; ++e) {
                std::vector<int> levels = iidLost_ ? std::vector<int>() : iidLast_.of(now.bands);
                if (std::any_of(levels.begin(), levels.end(), [&](int one) { return std::abs(one) > now.most; }))
                    levels.clear(); // finer steps went further than these, and the book does not reach back from there
                put(levels, now.bands, -now.most, now.most, wanted.empty() ? std::vector<int>() : wanted[size_t(e)], kPlaceBooks[iidMode_ >= 3]);
                now.iid.push_back(levels), iidLast_.tell(levels), iidLost_ = false;
            }
        } else {
            if (envelopes == 0)
                now.borders = { 32 };
            iidLast_.tell({}), iidLost_ = false;
        }
        for (int e = 0; iccMode_ >= 0 && e < envelopes; ++e)
            put(iccBefore_, kBands[iccMode_ % 3], 0, 7, std::vector<int>(tools_.sudden < 0 ? 0 : 34), kLikenessBooks);
        if (placesMore_) {
            const int bytes = below(24);
            out.put(uint64_t(std::min(bytes, 15)), 4);
            if (bytes >= 15)
                out.put(uint64_t(bytes - 15), 8);
            for (int i = 0; i < bytes; ++i)
                out.put(uint64_t(below(256)), 8);
        }
        now.bytes = out.bytes, now.bits = out.count();
        return now;
    }

    // True if the upper half is now divided in another way.
    bool drawHeader()
    {
        const DrawnHeader old = header_;
        for (;;) {
            DrawnHeader &h = header_ = {};
            h.ampRes = below(2), h.startFreq = below(16), h.stopFreq = below(16), h.xoverBand = below(3) ? 0 : below(8);
            divides_ = below(2) != 0, limits_ = below(4) != 0;
            if (divides_)
                h.freqScale = below(4), h.alterScale = below(2), h.noiseBands = below(4);
            if (limits_)
                h.limiterBands = below(4), h.limiterGains = below(4), h.interpolFreq = below(2), h.smoothingMode = below(2);
            if (tools_.smoothingMode >= 0 || tools_.interpolFreq >= 0) {
                limits_ = true;
                h.smoothingMode = tools_.smoothingMode >= 0 ? tools_.smoothingMode : h.smoothingMode;
                h.interpolFreq = tools_.interpolFreq >= 0 ? tools_.interpolFreq : h.interpolFreq;
            }
            const std::optional<Division> made = divide(h, fs_);
            if (made && (made->usual || !tools_.usual)) {
                division_ = *made;
                return old.startFreq != h.startFreq || old.stopFreq != h.stopFreq || old.xoverBand != h.xoverBand
                    || old.freqScale != h.freqScale || old.alterScale != h.alterScale || old.noiseBands != h.noiseBands;
            }
        }
    }

    void putHeader(BitWriter &out) const
    {
        const DrawnHeader &h = header_;
        out.put(uint64_t(h.ampRes), 1), out.put(uint64_t(h.startFreq), 4), out.put(uint64_t(h.stopFreq), 4);
        out.put(uint64_t(h.xoverBand), 3), out.put(0, 2), out.put(divides_, 1), out.put(limits_, 1);
        if (divides_)
            out.put(uint64_t(h.freqScale), 2), out.put(uint64_t(h.alterScale), 1), out.put(uint64_t(h.noiseBands), 2);
        if (limits_) {
            out.put(uint64_t(h.limiterBands), 2), out.put(uint64_t(h.limiterGains), 2);
            out.put(uint64_t(h.interpolFreq), 1), out.put(uint64_t(h.smoothingMode), 1);
        }
    }

    void putSides(BitWriter &out, std::vector<DrawnSide> &sides, bool anew)
    {
        const bool pair = channels_ == 2;
        const bool reserved = below(4) == 0;
        out.put(reserved, 1);
        if (reserved)
            out.put(uint64_t(below(pair ? 256 : 16)), pair ? 8 : 4);
        const size_t here = division_.fNoise.size() - 1;
        const bool unlike = tools_.usual && !std::equal(modes_[0] + here, std::end(modes_[0]), modes_[1] + here);
        const bool coupled = pair && (tools_.coupling < 0 ? late_[0] == late_[1] && below(2) && !unlike : tools_.coupling != 0);
        if (pair)
            out.put(coupled, 1);
        if (coupled != coupled_) // levels and shares are no numbers of a kind
            before_[0] = before_[1] = {};
        coupled_ = coupled;
        putGrid(out, sides[0], late_[0]);
        if (coupled)
            sides[1] = sides[0], late_[1] = late_[0];
        else if (pair)
            putGrid(out, sides[1], late_[1]);
        std::vector<bool> inTime[2], noiseInTime[2];
        for (size_t c = 0; c < channels_; ++c) {
            const auto ways = [&](size_t count, bool known, std::vector<bool> &ways_) {
                for (size_t i = 0; i < count; ++i) {
                    ways_.push_back((known || i > 0) && below(2));
                    out.put(ways_.back(), 1);
                }
            };
            // The shares of steps of another size may be further apart than the code book reaches.
            const bool far = coupled && c > 0 && before_[c].ampRes != sides[c].ampRes;
            ways(sides[c].freqRes.size(), !before_[c].E.empty() && !far, inTime[c]);
            before_[c].ampRes = sides[c].ampRes;
            ways(sides[c].tQ.size() - 1, !before_[c].Q.empty(), noiseInTime[c]);
            sides[c].alone = !inTime[c][0] && !noiseInTime[c][0];
        }
        if (coupled)
            sides[0].alone = sides[1].alone = sides[0].alone && sides[1].alone;
        for (size_t c = 0; c < (coupled ? 1 : channels_); ++c)
            for (size_t i = 0; i + 1 < division_.fNoise.size(); ++i) {
                sides[c].invfMode.push_back(tools_.flattening ? below(4) : 0);
                out.put(uint64_t(sides[c].invfMode.back()), 2);
            }
        if (coupled)
            sides[1].invfMode = sides[0].invfMode;
        for (size_t c = 0; c < channels_; ++c)
            std::copy(sides[c].invfMode.begin(), sides[c].invfMode.end(), modes_[c]);
        if (coupled) {
            for (size_t c = 0; c < 2; ++c)
                putLevels(out, sides[c], c > 0, before_[c], inTime[c]), putNoise(out, sides[c], c > 0, before_[c], noiseInTime[c]);
            unCouple(sides);
        } else {
            for (size_t c = 0; c < channels_; ++c)
                putLevels(out, sides[c], false, before_[c], inTime[c]);
            for (size_t c = 0; c < channels_; ++c)
                putNoise(out, sides[c], false, before_[c], noiseInTime[c]);
        }
        for (size_t c = 0; c < channels_; ++c) {
            const bool any = tools_.tones && below(3) == 0 && !(tools_.usual && anew && sides[c].lA > 0);
            out.put(any, 1);
            for (size_t i = 0; i + 1 < division_.fHigh.size(); ++i) {
                sides[c].addHarmonic.push_back(any && below(4) == 0);
                if (any)
                    out.put(uint64_t(sides[c].addHarmonic.back()), 1);
            }
        }
    }

    void putGrid(BitWriter &out, DrawnSide &side, int &late)
    {
        enum { FixFix, FixVar, VarFix, VarVar };
        static constexpr int kPointerBits[] = { 0, 1, 2, 2, 3, 3 };
        side.ampRes = header_.ampRes;
        for (;;) {
            const int kind = late && !tools_.early ? (below(2) ? VarFix : VarVar) : below(4);
            side.tE.clear(), side.freqRes.clear(), side.lA = -1;
            if (kind == FixFix) {
                const int bits = below(3), envelopes = 1 << bits, fine = below(2);
                for (int l = 0; l <= envelopes; ++l)
                    side.tE.push_back(16 / envelopes * l);
                side.freqRes.assign(size_t(envelopes), fine);
                if (envelopes == 1)
                    side.ampRes = 0;
                out.put(kind, 2), out.put(uint64_t(bits), 2), out.put(uint64_t(fine), 1);
                side.tQ = envelopes == 1 ? side.tE : std::vector<int> { 0, side.tE[size_t(envelopes / 2)], 16 };
                late = 0;
                return;
            }
            const int begin = kind == FixVar ? 0 : tools_.early ? below(late + 1) : late, end = 16 + (kind == VarFix ? 0 : below(4));
            std::vector<int> lead(size_t(kind == FixVar ? 0 : below(4))), trail(size_t(kind == VarFix ? 0 : below(4)));
            const int envelopes = int(lead.size() + trail.size()) + 1;
            side.tE = { begin };
            for (int &one : lead)
                side.tE.push_back(side.tE.back() + 2 * (one = below(4)) + 2);
            std::vector<int> back { end };
            for (int &one : trail)
                back.push_back(back.back() - 2 * (one = below(4)) - 2);
            side.tE.insert(side.tE.end(), back.rbegin(), back.rend());
            if (envelopes > 5 || std::adjacent_find(side.tE.begin(), side.tE.end(), std::greater_equal<int>()) != side.tE.end())
                continue;
            const int pointer = below(envelopes + 1);
            for (int l = 0; l < envelopes; ++l)
                side.freqRes.push_back(below(2));
            out.put(uint64_t(kind), 2);
            if (kind != FixVar)
                out.put(uint64_t(begin), 2);
            if (kind != VarFix)
                out.put(uint64_t(end - 16), 2);
            if (kind != FixVar)
                out.put(lead.size(), 2);
            if (kind != VarFix)
                out.put(trail.size(), 2);
            for (const int one : lead)
                out.put(uint64_t(one), 2);
            for (const int one : trail)
                out.put(uint64_t(one), 2);
            out.put(uint64_t(pointer), uint32_t(kPointerBits[envelopes]));
            for (int l = 0; l < envelopes; ++l)
                out.put(uint64_t(side.freqRes[size_t(kind == FixVar ? envelopes - 1 - l : l)]), 1);
            if (kind == VarFix)
                side.lA = pointer > 1 ? pointer - 1 : -1;
            else
                side.lA = pointer > 0 ? envelopes + 1 - pointer : -1;
            const int middle = kind == VarFix ? (pointer == 0 ? 1 : pointer == 1 ? envelopes - 1 : pointer - 1)
                                              : (pointer <= 1 ? envelopes - 1 : envelopes + 1 - pointer);
            side.tQ = { begin, end };
            if (envelopes > 1)
                side.tQ.insert(side.tQ.begin() + 1, side.tE[size_t(middle)]);
            late = end - 16;
            return;
        }
    }

    void putLevels(BitWriter &out, DrawnSide &side, bool balance, Before &before, const std::vector<bool> &inTime)
    {
        const std::vector<int> &high = division_.fHigh, &low = division_.fLow;
        const int unit = balance ? 2 : 1;
        for (size_t l = 0; l < side.freqRes.size(); ++l) {
            const std::vector<int> &borders = side.freqRes[l] ? high : low;
            std::vector<int> E;
            for (size_t k = 0; k + 1 < borders.size(); ++k) {
                int value = 0;
                if (balance)
                    value = side.ampRes ? 12 + 2 * (below(9) - 4) : 24 + 2 * (below(9) - 4);
                else
                    value = side.ampRes ? 8 + below(11) : 16 + below(21);
                E.push_back(value);
                if (k == 0 && !inTime[l]) {
                    out.put(uint64_t(value / unit), uint32_t(7 - side.ampRes - balance));
                    continue;
                }
                int from = 0;
                if (inTime[l]) // the band of the envelope before in which this one begins
                    from = before.E[size_t(std::upper_bound(high.begin(), high.end(), borders[k]) - high.begin() - 1)];
                else
                    from = E[k - 1];
                const int none = balance ? (side.ampRes ? 12 : 24) : side.ampRes ? 31 : 60;
                out.put(kSbrLevelBooks[balance][side.ampRes][!inTime[l]], uint32_t((value - from) / unit + none));
            }
            before.E.assign(high.size() - 1, 0);
            for (size_t k = 0; k + 1 < high.size(); ++k)
                before.E[k] = E[size_t(std::upper_bound(borders.begin(), borders.end(), high[k]) - borders.begin() - 1)];
            side.E.push_back(E);
            side.EOrig.emplace_back();
            for (const int value : E)
                side.EOrig.back().push_back(64 * std::pow(2.0, value / (side.ampRes ? 1.0 : 2.0)));
        }
    }

    void putNoise(BitWriter &out, DrawnSide &side, bool balance, Before &before, const std::vector<bool> &inTime)
    {
        for (size_t l = 0; l + 1 < side.tQ.size(); ++l) {
            std::vector<int> Q;
            for (size_t k = 0; k + 1 < division_.fNoise.size(); ++k) {
                const int value = balance ? 12 + 2 * (below(9) - 4) : 2 + below(16), unit = balance ? 2 : 1;
                Q.push_back(value);
                if (k == 0 && !inTime[l])
                    out.put(uint64_t(value / unit), 5);
                else
                    out.put(inTime[l] ? kSbrNoiseBooks[balance] : kSbrLevelBooks[balance][1][1],
                            uint32_t((value - (inTime[l] ? before.Q[k] : Q[k - 1])) / unit + (balance ? 12 : 31)));
            }
            before.Q = Q;
            side.Q.push_back(Q);
            side.QOrig.emplace_back();
            for (const int value : Q)
                side.QOrig.back().push_back(std::pow(2.0, 6 - value));
        }
    }

    static void unCouple(std::vector<DrawnSide> &sides)
    {
        const int a = sides[0].ampRes ? 1 : 2, pan = sides[0].ampRes ? 12 : 24;
        for (size_t l = 0; l < sides[0].E.size(); ++l)
            for (size_t k = 0; k < sides[0].E[l].size(); ++k) {
                const double both = 64 * std::pow(2.0, sides[0].E[l][k] / double(a) + 1);
                sides[0].EOrig[l][k] = both / (1 + std::pow(2.0, (pan - sides[1].E[l][k]) / double(a)));
                sides[1].EOrig[l][k] = both / (1 + std::pow(2.0, (sides[1].E[l][k] - pan) / double(a)));
            }
        for (size_t l = 0; l < sides[0].Q.size(); ++l)
            for (size_t k = 0; k < sides[0].Q[l].size(); ++k) {
                const double both = std::pow(2.0, 6 - sides[0].Q[l][k] + 1);
                sides[0].QOrig[l][k] = both / (1 + std::pow(2.0, 12 - sides[1].Q[l][k]));
                sides[1].QOrig[l][k] = both / (1 + std::pow(2.0, sides[1].Q[l][k] - 12));
            }
    }

    int fs_;
    size_t channels_;
    Random random_;
    UpperTools tools_;
    DrawnHeader header_;
    Division division_;
    bool divides_ = false, limits_ = false, coupled_ = false;
    int late_[2] = {};
    int packet_ = 0;
    int modes_[2][5] = {}; // of the filter, the last one of each band of noise, of which there are five at most
    Before before_[2];
    int iidMode_ = -1, iccMode_ = -1; // of the two sides
    bool placesTold_ = false, placesMore_ = false, iidLost_ = false;
    LastLevels iidLast_;
    std::vector<int> iccBefore_;
};

// ---- What rounding does ----

// A decoder that computes in 32 bit floats. One rounding is off by 2^-24 / sqrt(3) of a number in the mean, sixty behind each other
// by sqrt(60) times that, and a sum that grows over 38 steps by sqrt(38 / 3) times. Where the figures come from:
// Docs/Future_Work/ShittyMusicPlayer/07_HE_AAC.md, "How far two decoders may be apart".
constexpr double kPathRounding = 2.7e-7, kSumRounding = 1.2e-7;

inline double normal(Random &random)
{
    const double size = std::sqrt(-2 * std::log(1 - random.unit()));
    return size * std::cos(2 * kPi * random.unit());
}

// The lower halves of all channels as such a decoder has them: off by a part of the loudest sample of any channel in the packet
// and in its neighbours, because the transforms reach that far.
inline std::vector<std::vector<double>> roundedOff(std::vector<std::vector<double>> cores, Random &random)
{
    std::vector<double> loudest(cores[0].size() / 1024 + 2);
    for (const std::vector<double> &core : cores)
        for (size_t i = 0; i < core.size(); ++i)
            loudest[i / 1024 + 1] = std::max(loudest[i / 1024 + 1], std::abs(core[i]));
    for (std::vector<double> &core : cores)
        for (size_t i = 0; i < core.size(); ++i) {
            const auto around = loudest.begin() + ptrdiff_t(i / 1024);
            core[i] += kPathRounding * *std::max_element(around, around + 3) * normal(random);
        }
    return cores;
}

// ---- The upper half ----

// The bands of one channel's whole sound out of its lower half's sound and of what the packets said about it. `noiseFrom` is 0; another number is
// a fault that a judge must notice. `rounding`: each sum over a band's steps is off as if it had been added up in 32 bit floats.
inline Slots raisedBands(const std::vector<double> &core, const std::vector<DrawnUpper> &packets, size_t channel, int noiseFrom = 0,
                         Random *rounding = nullptr)
{
    const Slots W = analysed(core);
    const int count = int(packets.size());
    Slots Y(size_t(32 * count + 8), std::vector<Number>(64)), X(size_t(32 * count), std::vector<Number>(64));
    const auto kxOf = [&](int p) { return p < 0 || !packets[size_t(p)].there ? 32 : packets[size_t(p)].division.kx; };
    std::vector<double> bwArray(5);
    std::vector<int> invfBefore(5);
    std::vector<int> tonesBefore(64); // sIndexMapped of the last envelope, by the filterbank's bands
    std::vector<std::vector<double>> GTemp, QTemp; // of every slot since the last reset
    bool hitBefore = false, begun = false;
    int lTemp = 0, indexNoise = 0, indexSine = 0, bands = 0;

    for (int p = 0; p < count; ++p) {
        const DrawnUpper &packet = packets[size_t(p)];
        const int kx = kxOf(p), kxBefore = kxOf(p - 1), base = 32 * p;
        const auto XLow = [&](int k, int l) { // l counts from 8 slots before the packet
            const int slot = base + l - 8;
            return slot >= 0 && k < (l < 8 ? kxBefore : kx) ? W[size_t(slot)][size_t(k)] : Number(0);
        };
        const int late = lTemp;
        lTemp = 0;
        if (packet.there) {
            const Division &division = packet.division;
            const DrawnSide &side = packet.sides[channel];
            const DrawnHeader &header = packet.header;
            const int M = division.M, LE = int(side.freqRes.size());
            const int first = 2 * side.tE.front(), last = 2 * side.tE.back();
            const size_t NQ = division.fNoise.size() - 1;
            if (packet.reset)
                begun = false, indexNoise = 0;
            else
                indexNoise = (indexNoise + 512 - (late - first) * M) % 512;
            indexSine = (indexSine + 8 - (late - first)) % 4; // what the last packet has told already is not told again
            bands = M;

            for (size_t i = 0; i < NQ; ++i) {
                const int now = side.invfMode[i];
                static constexpr double kNewBw[4][4] = { { 0, 0.6, 0.9, 0.98 }, { 0.6, 0.75, 0.9, 0.98 }, { 0, 0.75, 0.9, 0.98 }, { 0, 0.75, 0.9, 0.98 } };
                const double newBw = kNewBw[invfBefore[i]][now];
                const double temp = newBw < bwArray[i] ? 0.75 * newBw + 0.25 * bwArray[i] : 0.90625 * newBw + 0.09375 * bwArray[i];
                bwArray[i] = temp < 0.015625 ? 0 : temp;
                invfBefore[i] = now;
            }

            Slots XHigh(size_t(last), std::vector<Number>(64)); // [l][k] is the standard's XHigh(k, l + tHFAdj)
            for (size_t i = 0, k = size_t(kx); i < division.patchStart.size(); ++i)
                for (int x = 0; x < division.patchSubbands[i]; ++x, ++k) {
                    const int low = division.patchStart[i] + x;
                    const auto phi = [&](int a, int b) {
                        Number sum = 0;
                        for (int n = 0; n < 32 + 6; ++n)
                            sum += XLow(low, n - a + 2) * std::conj(XLow(low, n - b + 2));
                        return sum;
                    };
                    Number phi01 = phi(0, 1), phi02 = phi(0, 2), phi11 = phi(1, 1), phi12 = phi(1, 2), phi22 = phi(2, 2);
                    if (rounding) {
                        const double a = kSumRounding * std::sqrt(phi(0, 0).real()), b = std::sqrt(phi11.real()), c = std::sqrt(phi22.real());
                        const auto off = [&](double size) { return size * Number(normal(*rounding), normal(*rounding)); };
                        phi01 += off(a * b), phi02 += off(a * c), phi12 += off(kSumRounding * b * c);
                        phi11 += off(kSumRounding * b * b).real(), phi22 += off(kSumRounding * c * c).real();
                    }
                    const double d = (phi22 * phi11).real() - std::norm(phi12) / (1 + 1e-6);
                    Number alpha1 = d == 0 ? 0 : (phi01 * phi12 - phi02 * phi11) / d;
                    Number alpha0 = phi11 == 0.0 ? 0 : -(phi01 + alpha1 * std::conj(phi12)) / phi11;
                    if (std::abs(alpha0) >= 4 || std::abs(alpha1) >= 4)
                        alpha0 = alpha1 = 0;
                    size_t g = 0;
                    while (int(k) >= division.fNoise[g + 1])
                        ++g;
                    for (int l = first; l < last; ++l)
                        XHigh[size_t(l)][k] = XLow(low, l + 2) + bwArray[g] * alpha0 * XLow(low, l + 1) + bwArray[g] * bwArray[g] * alpha1 * XLow(low, l);
                }

            std::vector<std::vector<double>> G, QM, SM;
            std::vector<int> tones(64);
            const auto isHit = [&](int l) { return l == side.lA || (l == 0 && hitBefore); };
            for (int l = 0; l < LE; ++l) {
                const std::vector<int> &F = side.freqRes[size_t(l)] ? division.fHigh : division.fLow;
                const int from = 2 * side.tE[size_t(l)], to = 2 * side.tE[size_t(l) + 1];
                const size_t floor = side.tQ.size() > 2 && side.tE[size_t(l)] >= side.tQ[1];
                std::fill(tones.begin(), tones.end(), 0);
                for (size_t i = 0; i + 1 < division.fHigh.size(); ++i) {
                    const int middle = (division.fHigh[i] + division.fHigh[i + 1]) / 2;
                    tones[size_t(middle)] = side.addHarmonic[i] && (l >= side.lA || tonesBefore[size_t(middle)]);
                }
                std::vector<double> EOrig, QOrig, ECurr, SMapped;
                for (size_t i = 0; i + 1 < F.size(); ++i) {
                    double mean = 0;
                    for (int k = F[i]; k < F[i + 1]; ++k)
                        for (int n = from; n < to; ++n)
                            mean += std::norm(XHigh[size_t(n)][size_t(k)]);
                    const bool any = std::any_of(tones.begin() + F[i], tones.begin() + F[i + 1], [](int one) { return one != 0; });
                    for (int k = F[i]; k < F[i + 1]; ++k) {
                        double sum = 0;
                        for (int n = from; n < to; ++n)
                            sum += std::norm(XHigh[size_t(n)][size_t(k)]);
                        ECurr.push_back(header.interpolFreq ? sum / (to - from) : mean / ((to - from) * (F[i + 1] - F[i])));
                        EOrig.push_back(side.EOrig[size_t(l)][i]);
                        SMapped.push_back(any);
                        size_t g = 0;
                        while (k >= division.fNoise[g + 1])
                            ++g;
                        QOrig.push_back(side.QOrig[floor][g]);
                    }
                }
                const double delta = isHit(l) ? 0 : 1;
                std::vector<double> gain, noise, sine;
                for (size_t m = 0; m < size_t(M); ++m) {
                    noise.push_back(std::sqrt(EOrig[m] * QOrig[m] / (1 + QOrig[m])));
                    sine.push_back(tones[size_t(kx) + m] ? std::sqrt(EOrig[m] / (1 + QOrig[m])) : 0);
                    gain.push_back(std::sqrt(SMapped[m] != 0 ? EOrig[m] / (1 + ECurr[m]) * QOrig[m] / (1 + QOrig[m])
                                                             : EOrig[m] / ((1 + ECurr[m]) * (1 + delta * QOrig[m]))));
                }
                for (size_t i = 0; i + 1 < division.fLim.size(); ++i) {
                    static constexpr double kLimGain[] = { 0.70795, 1.0, 1.41254, 1e10 };
                    const auto from_ = size_t(division.fLim[i] - kx), to_ = size_t(division.fLim[i + 1] - kx);
                    double sumOrig = 1e-12, sumCurr = 1e-12;
                    for (size_t m = from_; m < to_; ++m)
                        sumOrig += EOrig[m], sumCurr += ECurr[m];
                    const double gMax = std::min(1e5, std::sqrt(sumOrig / sumCurr) * kLimGain[header.limiterGains]);
                    double sum = 1e-12;
                    for (size_t m = from_; m < to_; ++m) {
                        noise[m] = std::min(noise[m], noise[m] * gMax / gain[m]);
                        gain[m] = std::min(gain[m], gMax);
                        sum += ECurr[m] * gain[m] * gain[m] + sine[m] * sine[m] + (sine[m] == 0 ? delta : 0) * noise[m] * noise[m];
                    }
                    const double boost = std::min(1.584893192, std::sqrt(sumOrig / sum));
                    for (size_t m = from_; m < to_; ++m)
                        gain[m] *= boost, noise[m] *= boost, sine[m] *= boost;
                }
                G.push_back(gain), QM.push_back(noise), SM.push_back(sine);
            }
            tonesBefore = tones;

            if (!begun) {
                GTemp.assign(4, G[0]), QTemp.assign(4, QM[0]);
                begun = true;
            }
            for (int l = 0; l < LE; ++l)
                for (int i = 2 * side.tE[size_t(l)]; i < 2 * side.tE[size_t(l) + 1]; ++i) {
                    GTemp.push_back(G[size_t(l)]), QTemp.push_back(QM[size_t(l)]);
                    static constexpr double kSmooth[] = { 0.33333333333333, 0.30150283239582, 0.21816949906249, 0.11516383427084, 0.03183050093751 };
                    const bool smooth = header.smoothingMode == 0 && !isHit(l);
                    for (int m = 0; m < M; ++m) {
                        double GFilt = GTemp.back()[size_t(m)], QFilt = QTemp.back()[size_t(m)];
                        if (smooth) {
                            GFilt = QFilt = 0;
                            for (size_t n = 0; n < 5; ++n)
                                GFilt += GTemp[GTemp.size() - 1 - n][size_t(m)] * kSmooth[n], QFilt += QTemp[QTemp.size() - 1 - n][size_t(m)] * kSmooth[n];
                        }
                        Number y = GFilt * XHigh[size_t(i)][size_t(kx + m)];
                        const double S = SM[size_t(l)][size_t(m)];
                        if (S == 0 && !isHit(l)) {
                            const double *V = kSbrNoise[(noiseFrom + indexNoise + m + 1) % 512];
                            y += QFilt * Number(V[0], V[1]);
                        }
                        static constexpr int kRe[] = { 1, 0, -1, 0 }, kIm[] = { 0, 1, 0, -1 };
                        y += S * Number(kRe[indexSine], kIm[indexSine] * ((m + kx) % 2 ? -1 : 1));
                        if (i >= late)
                            Y[size_t(base + i)][size_t(kx + m)] = y;
                    }
                    indexNoise = (indexNoise + M) % 512, indexSine = (indexSine + 1) % 4;
                }
            hitBefore = side.lA == LE;
            lTemp = last - 32;
        } else {
            begun = hitBefore = false;
            std::fill(tonesBefore.begin(), tonesBefore.end(), 0);
            indexNoise = (indexNoise + (32 - late) * bands) % 512, indexSine = (indexSine + 32 - late) % 4; // the time goes on
        }
        for (int l = 0; l < 32; ++l)
            for (int k = 0; k < 64; ++k) {
                const int border = l < late ? kxBefore : kx;
                X[size_t(base + l)][size_t(k)] = k < border ? XLow(k, l + 2) : Y[size_t(base + l)][size_t(k)];
            }
    }
    return X;
}

inline std::vector<double> raised(const std::vector<double> &core, const std::vector<DrawnUpper> &packets, size_t channel, bool halved,
                                  int noiseFrom = 0, Random *rounding = nullptr)
{
    return synthesised(raisedBands(core, packets, channel, noiseFrom, rounding), halved);
}

// ---- Two sides ----

// What a judge must notice: the sides changed for each other, every band's place in the next one, the levels a step further to the left,
// those of the packet before, and a single level of a single packet a step off.
enum class Misplaced { No, Swapped, Band, Step, Late, One };

// The left side's share of the power. The file tells a level as c = 10^(steps' dB / 20), and it is c^2 / (1 + c^2).
inline double shareOf(const DrawnPlaces &places, int step)
{
    static constexpr double kDecibels[] = { 0, 2, 4, 7, 10, 14, 18, 25 };
    static constexpr double kFineDecibels[] = { 0, 2, 4, 6, 8, 10, 13, 16, 19, 22, 25, 30, 35, 40, 45, 50 };
    const double c = std::pow(10, (step < 0 ? -1 : 1) * (places.most == 15 ? kFineDecibels : kDecibels)[std::abs(step)] / 20);
    return c * c / (1 + c * c);
}

// Both sides out of the one channel's bands. With the left one's share as the square of an angle's cosine, the sides are sqrt(2) times its
// cosine and its sine of the channel, and from the end of one envelope to the end of the next the angle grows by the same amount each
// slot. `straight`: the format's way instead, for it is the sides that grow by the same amounts, but only in the bands it does not cut finer.
inline std::vector<std::vector<double>> placed(const Slots &X, const std::vector<DrawnUpper> &packets, bool halved, Misplaced fault = Misplaced::No,
                                               bool straight = false)
{
    Slots sides[2] = { X, X };
    std::vector<double> before; // each band's angle at the end of the last envelope
    size_t cut = 0, one = packets.size() / 2; // the single packet: from the middle on the first that tells levels
    while (one < packets.size() && !(packets[one].places && !packets[one].places->iid.empty()))
        ++one;
    for (size_t p = 0; p < packets.size(); ++p) {
        const DrawnUpper &packet = packets[fault == Misplaced::Late && p > 0 ? p - 1 : p];
        std::vector<int> borders;
        std::vector<std::vector<double>> angles;
        const std::vector<double> middle(64, kPi / 4);
        if (!packet.there) {
            borders = { 32 }, angles = { middle };
        } else if (packet.places && packet.places->bands == 0) {
            borders = packet.places->borders, angles.assign(borders.size(), middle);
        } else if (packet.places) {
            const DrawnPlaces &places = *packet.places;
            borders = places.borders, cut = places.bands == 34 ? 5 : 3;
            for (const std::vector<int> &iid : places.iid) {
                angles.emplace_back();
                for (int k = 0; k < 64; ++k) {
                    double share = 0;
                    const std::vector<int> in = placesIn(fault == Misplaced::Band ? std::max(k - 1, 0) : k, places.bands);
                    for (const int b : in) {
                        const bool other = fault == Misplaced::Step || (fault == Misplaced::One && p == one && b == places.bands / 2);
                        const int step = iid[size_t(b)];
                        share += shareOf(places, !other ? step : step < places.most ? step + 1 : step - (fault == Misplaced::One)) / double(in.size());
                    }
                    angles.back().push_back(std::acos(std::sqrt(share)));
                }
            }
        }
        int from = 0;
        for (size_t e = 0; e <= borders.size(); ++e) {
            const int to = e < borders.size() ? borders[e] : 32;
            const std::vector<double> now = e < borders.size() ? angles[e] : before.empty() ? middle : before;
            const std::vector<double> old = before.empty() ? now : before;
            for (int n = from; n < to; ++n)
                for (size_t k = 0; k < 64; ++k) {
                    const double part = double(n - from + 1) / (to - from), angle = old[k] + (now[k] - old[k]) * part;
                    const bool grows = straight && k >= cut;
                    sides[0][p * 32 + size_t(n)][k] *= std::sqrt(2) * (grows ? std::lerp(std::cos(old[k]), std::cos(now[k]), part) : std::cos(angle));
                    sides[1][p * 32 + size_t(n)][k] *= std::sqrt(2) * (grows ? std::lerp(std::sin(old[k]), std::sin(now[k]), part) : std::sin(angle));
                }
            if (e < borders.size())
                before = now;
            from = to;
        }
    }
    if (fault == Misplaced::Swapped)
        std::swap(sides[0], sides[1]);
    return { synthesised(sides[0], halved), synthesised(sides[1], halved) };
}

// How far the format's sides can be from ours in the lowest bands. It cuts each of them into pieces with a level of their own, where ours
// has the mean of the shares; with 34 of them a piece may have a level of the next band. What comes out is the band times the largest
// difference of any piece's gain from ours, a bound and no sound: the pieces add up to the band. Each is made by a filter that looks six
// slots back and six ahead.
inline std::vector<std::vector<double>> inPieces(const Slots &X, const std::vector<DrawnUpper> &packets, bool halved)
{
    const size_t slots = packets.size() * 32;
    Slots sides[2] = { Slots(slots, std::vector<Number>(64)), Slots(slots, std::vector<Number>(64)) };
    std::vector<std::vector<double>> most[2] = { std::vector<std::vector<double>>(slots, std::vector<double>(5)), {} };
    most[1] = most[0];
    std::vector<double> before; // each level's share at the end of the last envelope
    for (size_t p = 0; p < packets.size(); ++p) {
        if (!packets[p].places) // without a level nothing changes, and before the first one all is in the middle
            continue;
        DrawnPlaces places = *packets[p].places;
        if (places.bands == 0) // no levels are told, and all goes to the middle
            places.bands = before.empty() ? 20 : int(before.size()), places.iid.assign(places.borders.size(), std::vector<int>(size_t(places.bands)));
        if (!before.empty() && before.size() != size_t(places.bands)) { // from other bands: each has what lay in the same one of the filterbank
            std::vector<double> other(size_t(places.bands));
            for (int k = 0; k < 64; ++k)
                for (const int b : placesIn(k, places.bands)) {
                    const std::vector<int> in = placesIn(k, int(before.size()));
                    other[size_t(b)] = 0;
                    for (const int old : in)
                        other[size_t(b)] += before[size_t(old)] / double(in.size());
                }
            before = other;
        }
        int from = 0;
        for (size_t e = 0; e <= places.borders.size(); ++e) {
            const bool last = e == places.borders.size();
            const int to = last ? 32 : places.borders[e];
            std::vector<double> now = before;
            if (!last)
                now.clear(), std::transform(places.iid[e].begin(), places.iid[e].end(), std::back_inserter(now), [&](int step) { return shareOf(places, step); });
            const std::vector<double> old = before.empty() ? now : before;
            for (int k = 0; k < (places.bands == 34 ? 5 : 3) && !now.empty(); ++k) {
                const std::vector<int> in = placesIn(k, places.bands);
                std::vector<int> pieces = in;
                for (const int beside : { k - 1, k + 1 })
                    if (places.bands == 34 && beside >= 0)
                        for (const int b : placesIn(beside, 34))
                            pieces.push_back(b);
                const auto angle = [&](const std::vector<double> &shares) {
                    double sum = 0;
                    for (const int b : in)
                        sum += shares[size_t(b)] / double(in.size());
                    return std::acos(std::sqrt(sum));
                };
                for (int n = from; n < to; ++n) {
                    const double part = double(n - from + 1) / (to - from), ours = std::lerp(angle(old), angle(now), part);
                    for (const int b : pieces)
                        for (const int side : { 0, 1 }) {
                            const auto gain = [&](double share) { return std::sqrt(side ? 1 - share : share); };
                            const double off = std::lerp(gain(old[size_t(b)]), gain(now[size_t(b)]), part) - (side ? std::sin(ours) : std::cos(ours));
                            double &here = most[side][p * 32 + size_t(n)][size_t(k)];
                            here = std::max(here, std::sqrt(2) * std::abs(off));
                        }
                }
            }
            before = now, from = to;
        }
    }
    for (int side = 0; side < 2; ++side)
        for (size_t n = 0; n < slots; ++n)
            for (size_t k = 0; k < 5; ++k) {
                double off = 0;
                for (size_t at = n < 6 ? 0 : n - 6; at < std::min(n + 7, slots); ++at)
                    off = std::max(off, most[side][at][k]);
                sides[side][n][k] = off * X[n][k];
            }
    return { synthesised(sides[0], halved), synthesised(sides[1], halved) };
}

} // namespace test
