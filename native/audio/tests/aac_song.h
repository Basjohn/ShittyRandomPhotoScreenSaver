#pragma once

// AAC. No encoder may be used here, and none uses every tool of the format. So packets are put together bit by bit from
// numbers drawn at random, with every tool in every mixture, and what must come out is computed from the standard's
// formulas as they stand there, however slow that is.
#include <functional>
#include <numbers>

#include "../src/base/bytes.h"
#include "../src/codecs/aac/aac_channel.h"
#include "mp4.h"

namespace test {

using namespace srpss_audio;

inline constexpr double kPi = std::numbers::pi;

class BitWriter {
public:
    Bytes bytes;

    void put(uint64_t value, uint32_t n)
    {
        for (uint32_t i = n; i-- > 0; ++count_) {
            if (count_ % 8 == 0)
                bytes.push_back(0);
            bytes.back() = uint8_t(bytes.back() | (((value >> i) & 1) << (7 - count_ % 8)));
        }
    }
    void put(const AacBook &book, uint32_t symbol)
    {
        uint32_t code = 0;
        const uint16_t *symbols = book.symbols;
        for (uint32_t n = 1; n <= 20; ++n) {
            code <<= 1;
            for (uint32_t i = 0; i < book.counts[n]; ++i)
                if (symbols[i] == symbol)
                    return put(code + i, n);
            code += book.counts[n], symbols += book.counts[n];
        }
        fail("a code book", 0, "has no " + std::to_string(symbol));
    }
    void align()
    {
        while (count_ % 8)
            put(0, 1);
    }
    size_t count() const { return count_; }

private:
    size_t count_ = 0;
};

// ---- The formulas ----

// The rising half of a window, over `size` samples.
inline std::vector<double> slopeOf(bool kbd, int size)
{
    std::vector<double> slope;
    double sum = 0;
    const auto kaiser = [&](int n) {
        const double away = (n - size / 2.0) / (size / 2.0);
        return std::cyl_bessel_i(0.0, kPi * (size == 1024 ? 4 : 6) * std::sqrt(std::max(1 - away * away, 0.0)));
    };
    for (int n = 0; n < size; ++n)
        slope.push_back(kbd ? sum += kaiser(n) : std::sin(kPi / (2 * size) * (n + 0.5)));
    for (double &value : slope)
        value = kbd ? std::sqrt(value / (sum + kaiser(size))) : value;
    return slope;
}

// 2 / N times the sum over the N / 2 numbers of a block, for each of its N samples.
inline std::vector<double> inverse(const double *numbers, int N)
{
    static const std::vector<double> cosines = [] {
        std::vector<double> all;
        for (int i = 0; i < 8192; ++i)
            all.push_back(std::cos(2 * kPi * i / 8192));
        return all;
    }();
    std::vector<double> out(static_cast<size_t>(N));
    for (int n = 0; n < N; ++n) {
        double sum = 0;
        const auto first = uint32_t((2 * n + N / 2 + 1) * (2048 / N)); // times 2 k + 1: the angle, 8192 being all around
        for (uint32_t k = 0, at = first; k < uint32_t(N / 2); ++k, at += 2 * first)
            sum += numbers[k] * cosines[at % 8192];
        out[size_t(n)] = 2.0 / N * sum;
    }
    return out;
}

// One channel's blocks, each overlapping the one before it by half.
class Formula {
public:
    std::vector<double> next(const double *spectrum, uint32_t sequence, bool kbd)
    {
        static const std::vector<double> kLong[2] = { slopeOf(false, 1024), slopeOf(true, 1024) };
        static const std::vector<double> kShort[2] = { slopeOf(false, 128), slopeOf(true, 128) };
        std::vector<double> all(2048), out(1024);
        if (sequence == 2) {
            for (int i = 0; i < 8; ++i) {
                const std::vector<double> block = inverse(spectrum + i * 128, 256);
                for (int n = 0; n < 256; ++n) {
                    const double window = n < 128 ? kShort[i ? kbd : before_][size_t(n)] : kShort[kbd][size_t(255 - n)];
                    all[size_t(448 + 128 * i + n)] += block[size_t(n)] * window;
                }
            }
        } else {
            const std::vector<double> block = inverse(spectrum, 2048);
            for (int n = 0; n < 2048; ++n) {
                double window = 0;
                if (n < 1024)
                    window = sequence != 3 ? kLong[before_][size_t(n)]
                        : n < 448 ? 0 : n < 576 ? kShort[before_][size_t(n - 448)] : 1;
                else
                    window = sequence != 1 ? kLong[kbd][size_t(2047 - n)]
                        : n < 1472 ? 1 : n < 1600 ? kShort[kbd][size_t(1599 - n)] : 0;
                all[size_t(n)] = block[size_t(n)] * window;
            }
        }
        for (size_t n = 0; n < 1024; ++n)
            out[n] = overlap_[n] + all[n], overlap_[n] = all[1024 + n];
        before_ = kbd;
        return out;
    }

private:
    std::vector<double> overlap_ = std::vector<double>(1024);
    bool before_ = false;
};

// ---- Packets out of random numbers ----

// One channel of one packet: what was written, and the spectrum that follows from it.
struct Drawn {
    uint32_t before = 0; // the last packet's sequence
    uint32_t sequence = 0, bands = 0, groups = 1;
    bool kbd = false;
    uint32_t length[8] = { 1 };
    uint32_t books[8][51] = {};
    int factors[8][51] = {};
    double spectrum[1024] = {};
    struct Filter {
        uint32_t block, from, to; // in bands
        bool down;
        std::vector<double> reflections;
    };
    std::vector<Filter> filters;

    bool isShort() const { return sequence == 2; }
};

// Which tools are drawn.
struct Tools {
    bool noise = false, onlyNoise = false;
    int alike = -1;      // whether the two channels of a pair are mixed: 1 in every band, 0 in none, -1 as it is drawn
    bool narrow = false; // only the lower bands have something in them, so that several packets fit into one frame of ADTS
    double level = 3e4;  // about the size of a number in the spectrum
    // Only what every decoder understands in the same way: the shapes of the windows follow each other as the standard says,
    // pulses lie in bands that are there, and no pair is mixed throughout that tells one channel by the other as well.
    bool usual = false;
};

class Drawer {
public:
    Drawer(uint32_t rate, uint64_t seed, const Tools &tools) : bands_(rate), random_(seed), tools_(tools) { }

    int64_t below(int64_t limit) { return random_.below(limit); }

    void single(BitWriter &out, Drawn &one)
    {
        channel(out, one, false, nullptr);
        shape(one);
    }

    void pair(BitWriter &out, Drawn &left, Drawn &right)
    {
        const auto alike = [&] { return left.before % 3 == right.before % 3 && (left.before % 3 == 0 || left.before == right.before); };
        const bool common = tools_.alike >= 0 || (random_.below(3) > 0 && (!tools_.usual || alike()));
        uint32_t mode = 0;
        bool mixed[8][51] = {};
        out.put(common, 1);
        if (common) {
            windows(out, left);
            right.sequence = left.sequence, right.kbd = left.kbd, right.bands = left.bands, right.groups = left.groups;
            std::copy_n(left.length, 8, right.length);
            mode = tools_.alike >= 0 ? uint32_t(2 * tools_.alike) : uint32_t(random_.below(tools_.usual ? 2 : 3));
            out.put(mode, 2);
            for (uint32_t g = 0; g < left.groups; ++g)
                for (uint32_t b = 0; b < left.bands; ++b) {
                    mixed[g][b] = mode == 2 || (mode == 1 && random_.below(2));
                    if (mode == 1)
                        out.put(mixed[g][b], 1);
                }
        }
        channel(out, left, common, nullptr);
        channel(out, right, common, &left);
        each(right, [&](uint32_t g, uint32_t b, uint32_t at) {
            const uint32_t book = right.books[g][b];
            double &l = left.spectrum[at], &r = right.spectrum[at];
            if (book == 14 || book == 15) {
                const double turned = mode == 1 && mixed[g][b] ? -1 : 1;
                r = l * (book == 15 ? 1 : -1) * turned * std::pow(0.5, 0.25 * right.factors[g][b]);
            } else if (mixed[g][b] && book < 13 && left.books[g][b] < 13) {
                const double middle = l, side = r;
                l = middle + side, r = middle - side;
            }
        });
        shape(left);
        shape(right);
    }

private:
    uint32_t edge(const Drawn &one, uint32_t band) const { return bands_.edges[one.isShort()][band]; }

    template <typename Visit>
    void each(const Drawn &one, Visit visit) const // every number of every band
    {
        for (uint32_t g = 0, block = 0; g < one.groups; block += one.length[g++])
            for (uint32_t b = 0; b < one.bands; ++b)
                for (uint32_t i = 0; i < one.length[g]; ++i)
                    for (uint32_t k = edge(one, b); k < edge(one, b + 1); ++k)
                        visit(g, b, (block + i) * 128 + k);
    }

    void windows(BitWriter &out, Drawn &one)
    {
        one.sequence = uint32_t(!tools_.usual ? random_.below(4) : one.before == 1 || one.before == 2 ? 2 + (one.before == 2 && random_.below(2)) : random_.below(2));
        one.kbd = random_.below(2) != 0;
        const uint32_t most = bands_.count[one.isShort()];
        one.bands = random_.below(4) ? most - uint32_t(random_.below(most / 3)) : uint32_t(random_.below(most + 1));
        if (tools_.onlyNoise)
            one.bands = most;
        if (tools_.narrow)
            one.bands = std::min(one.bands, most / 2);
        out.put(0, 1), out.put(one.sequence, 2), out.put(one.kbd, 1);
        if (one.isShort()) {
            const auto together = uint32_t(random_.below(128));
            out.put(one.bands, 4), out.put(together, 7);
            one.groups = 1, one.length[0] = 1;
            for (int i = 6; i >= 0; --i)
                if ((together >> i) & 1)
                    ++one.length[one.groups - 1];
                else
                    one.length[one.groups++] = 1;
        } else {
            out.put(one.bands, 6), out.put(0, 1);
        }
    }

    // `left`: this is the right one of a pair, and may be told as the left one somewhere else.
    void channel(BitWriter &out, Drawn &one, bool shared, const Drawn *left)
    {
        const int gain = 90 + int(random_.below(30));
        out.put(uint32_t(gain), 8);
        if (!shared)
            windows(out, one);
        const bool places = left && (shared || left->isShort() == one.isShort());
        const uint32_t lengthBits = one.isShort() ? 3 : 5, most = (1u << lengthBits) - 1;
        for (uint32_t g = 0; g < one.groups; ++g)
            for (uint32_t b = 0; b < one.bands;) {
                auto run = uint32_t(1 + random_.below(random_.below(3) ? 4 : 40));
                run = std::min(run, one.bands - b);
                uint32_t book = uint32_t(random_.below(12));
                if (places && random_.below(5) == 0)
                    book = 14 + uint32_t(random_.below(2));
                if (tools_.onlyNoise || (tools_.noise && random_.below(4) == 0))
                    book = 13;
                out.put(book, 4);
                for (uint32_t left_ = run;; left_ -= most) {
                    out.put(std::min(left_, most), lengthBits);
                    if (left_ < most)
                        break;
                }
                std::fill_n(one.books[g] + b, run, book);
                b += run;
            }

        // How large the numbers of each band get, and the scale factor that makes that about as loud everywhere.
        int largest[8][51] = {}, factor = gain, place = 0, noise = gain - 346;
        bool firstNoise = true;
        for (uint32_t g = 0; g < one.groups; ++g)
            for (uint32_t b = 0; b < one.bands; ++b) {
                static constexpr int kLargest[] = { 0, 1, 1, 2, 2, 4, 4, 7, 7, 12, 12 };
                static constexpr int kEscaped[] = { 16, 17, 40, 300, 5000, 8191 };
                const uint32_t book = one.books[g][b];
                int next = 0;
                if (book == 0)
                    continue;
                if (book == 13) {
                    next = 60 + int(random_.below(14));
                    if (firstNoise)
                        out.put(uint32_t(next - noise), 9);
                    else
                        out.put(kAacFactorBook, uint32_t(next - noise + 60));
                    noise = next, firstNoise = false;
                } else if (book > 13) {
                    next = int(random_.below(41)) - 20;
                    out.put(kAacFactorBook, uint32_t(next - place + 60));
                    place = next;
                } else {
                    largest[g][b] = book == 11 ? kEscaped[random_.below(6)] : kLargest[book];
                    next = 90 + int(std::lround(4 * std::log2(tools_.level / std::pow(largest[g][b], 4.0 / 3)))) + int(random_.below(21));
                    next = std::clamp(std::clamp(next, factor - 60, factor + 60), 0, 255);
                    out.put(kAacFactorBook, uint32_t(next - factor + 60));
                    factor = next;
                }
                one.factors[g][b] = next;
            }

        std::vector<std::pair<uint32_t, int>> pulses;
        if (!one.isShort() && one.bands > 0 && random_.below(3) == 0) {
            const auto count = uint32_t(1 + random_.below(4)), band = uint32_t(random_.below(one.bands));
            out.put(1, 1), out.put(count - 1, 2), out.put(band, 6);
            for (uint32_t i = 0, at = edge(one, band); i < count; ++i) {
                auto step = uint32_t(random_.below(32));
                step = at + step < (tools_.usual ? edge(one, one.bands) : 1024) ? step : 0;
                pulses.push_back({ at += step, int(random_.below(16)) });
                out.put(step, 5), out.put(uint32_t(pulses.back().second), 4);
            }
        } else {
            out.put(0, 1);
        }

        filters(out, one);
        out.put(0, 1);

        std::vector<int> numbers(1024);
        const auto put = [&](uint32_t book, const int *four) {
            static constexpr uint32_t kBase[] = { 0, 3, 3, 3, 3, 9, 9, 8, 8, 13, 13, 17 };
            const uint32_t count = book < 5 ? 4 : 2;
            const bool sign = book < 3 || book == 5 || book == 6;
            uint32_t symbol = 0;
            for (uint32_t i = 0; i < count; ++i)
                symbol = symbol * kBase[book] + uint32_t(sign ? four[i] + (book < 3 ? 1 : 4) : std::min(std::abs(four[i]), 16));
            out.put(kAacBooks[book], symbol);
            for (uint32_t i = 0; i < count && !sign; ++i)
                if (four[i])
                    out.put(four[i] < 0, 1);
            for (uint32_t i = 0; i < count && book == 11; ++i)
                if (const int size = std::abs(four[i]); size >= 16) {
                    uint32_t bits = 4;
                    while (size >> (bits + 1))
                        out.put(1, 1), ++bits;
                    out.put(0, 1), out.put(uint32_t(size) - (1u << bits), bits);
                }
        };
        for (uint32_t g = 0, block = 0; g < one.groups; block += one.length[g++])
            for (uint32_t b = 0; b < one.bands; ++b)
                for (uint32_t i = 0; i < one.length[g] && one.books[g][b] > 0 && one.books[g][b] < 12; ++i)
                    for (uint32_t k = edge(one, b); k < edge(one, b + 1);) {
                        const uint32_t count = one.books[g][b] < 5 ? 4 : 2;
                        int *four = numbers.data() + (block + i) * 128 + k;
                        for (uint32_t n = 0; n < count; ++n)
                            four[n] = int(random_.below(2 * largest[g][b] + 1)) - largest[g][b];
                        put(one.books[g][b], four);
                        k += count;
                    }
        for (const auto &[at, height] : pulses)
            numbers[at] += numbers[at] > 0 ? height : -height;
        each(one, [&](uint32_t g, uint32_t b, uint32_t at) {
            if (one.books[g][b] > 0 && one.books[g][b] < 12)
                one.spectrum[at] = (numbers[at] < 0 ? -1 : 1) * std::pow(std::abs(numbers[at]), 4.0 / 3)
                    * std::pow(2.0, 0.25 * (one.factors[g][b] - 100));
        });
    }

    void filters(BitWriter &out, Drawn &one)
    {
        const bool any = random_.below(2) != 0 && !tools_.onlyNoise;
        out.put(any, 1);
        for (uint32_t block = 0; any && block < (one.isShort() ? 8u : 1u); ++block) {
            const auto count = uint32_t(random_.below(one.isShort() ? 2 : 4));
            const bool fine = random_.below(2) != 0;
            out.put(count, one.isShort() ? 1 : 2);
            if (count)
                out.put(fine, 1);
            uint32_t top = bands_.count[one.isShort()];
            for (uint32_t i = 0; i < count; ++i) {
                const auto length = uint32_t(random_.below(one.isShort() ? 16 : random_.below(2) ? 64 : 20));
                const auto order = uint32_t(random_.below(one.isShort() ? 8 : 13));
                const uint32_t bottom = length > top ? 0 : top - length;
                out.put(length, one.isShort() ? 4 : 6), out.put(order, one.isShort() ? 3 : 5);
                if (order > 0) {
                    Drawn::Filter filter { block, bottom, top, random_.below(2) != 0, {} };
                    const bool compressed = random_.below(2) != 0;
                    const uint32_t bits = (fine ? 4 : 3) - (compressed ? 1 : 0);
                    out.put(filter.down, 1), out.put(compressed, 1);
                    for (uint32_t k = 0; k < order; ++k) {
                        const int coded = int(random_.below(4)) - 2; // near enough to 0 that no filter gets loud
                        const double half = fine ? 8 : 4;
                        out.put(uint32_t(coded) & ((1u << bits) - 1), bits);
                        filter.reflections.push_back(std::sin(coded / ((coded >= 0 ? half - 0.5 : half + 0.5) / (kPi / 2))));
                    }
                    one.filters.push_back(filter);
                }
                top = bottom;
            }
        }
    }

    // TNS as the standard writes it down.
    void shape(Drawn &one) const
    {
        for (const Drawn::Filter &filter : one.filters) {
            const auto order = filter.reflections.size();
            std::vector<double> a(order + 1), b(order + 1);
            a[0] = 1;
            for (size_t m = 1; m <= order; ++m) {
                for (size_t i = 1; i < m; ++i)
                    b[i] = a[i] + filter.reflections[m - 1] * a[m - i];
                for (size_t i = 1; i < m; ++i)
                    a[i] = b[i];
                a[m] = filter.reflections[m - 1];
            }
            const uint32_t reach = std::min<uint32_t>(bands_.shaped[one.isShort()], one.bands);
            const uint32_t from = edge(one, std::min(filter.from, reach)), to = edge(one, std::min(filter.to, reach));
            std::vector<double> y;
            for (uint32_t n = from; n < to; ++n) {
                double &x = one.spectrum[filter.block * 128 + (filter.down ? to - 1 - (n - from) : n)];
                for (size_t i = 1; i <= std::min(order, y.size()); ++i)
                    x -= a[i] * y[y.size() - i];
                y.push_back(x);
            }
        }
    }

    AacBands bands_;
    Random random_;
    Tools tools_;
};

// The order of the elements in each packet, and in which of our channels each one is heard.
struct Part {
    uint32_t kind; // 0 one channel, 1 a pair, 3 the subwoofer
    std::vector<size_t> channels;
    uint32_t tag = 0;
};
struct Arrangement {
    uint32_t number, layout;
    std::vector<Part> parts;
    Bytes program = {}; // written into the description, or into every packet
};
inline const std::vector<Arrangement> kArrangements {
    { 1, 0x4, { { 0, { 0 } } } },
    { 2, 0x3, { { 1, { 0, 1 } } } },
    { 3, 0x7, { { 0, { 2 } }, { 1, { 0, 1 } } } },
    { 4, 0x107, { { 0, { 2 } }, { 1, { 0, 1 } }, { 0, { 3 } } } },
    { 5, 0x37, { { 0, { 2 } }, { 1, { 0, 1 } }, { 1, { 3, 4 } } } },
    { 6, 0x3F, { { 0, { 2 } }, { 1, { 0, 1 } }, { 1, { 4, 5 } }, { 3, { 3 } } } },
    { 7, 0xFF, { { 0, { 2 } }, { 1, { 6, 7 } }, { 1, { 0, 1 } }, { 1, { 4, 5 } }, { 3, { 3 } } } },
    { 11, 0x70F, { { 0, { 2 } }, { 1, { 0, 1 } }, { 1, { 5, 6 } }, { 0, { 4 } }, { 3, { 3 } } } },
    { 12, 0x63F, { { 0, { 2 } }, { 1, { 0, 1 } }, { 1, { 6, 7 } }, { 1, { 4, 5 } }, { 3, { 3 } } } },
};

struct Song {
    uint32_t rate = 0, layout = 0;
    size_t channels = 0;
    Bytes description;
    std::vector<Bytes> packets;
    std::vector<double> sound; // of all packets, by the formulas

    // For mp4.h.
    Packed packed(uint32_t last = 1024) const
    {
        Packed all { {}, packets, std::vector<uint32_t>(packets.size(), 1024), "mp4a", "esds" };
        all.frames.back() = last;
        const auto descriptor = [](uint8_t kind, const Bytes &inside) { // the long way to write a length, as many do
            return Writer().be(kind, 1).be(0x808080u, 3).be(inside.size(), 1).bytes(inside).data;
        };
        const Bytes config = joined({ Writer().be(0x40, 1).be(0x15, 1).be(0, 11).data, descriptor(5, description) });
        all.config = descriptor(3, joined({ Bytes(3, 0), descriptor(4, config), descriptor(6, Bytes(1, 2)) }));
        return all;
    }
    Sound described() const { return { rate, uint32_t(channels), 16, {} }; }
    Bytes mp4(const Shape &shape = { .tablesFirst = true }) const { return makeMp4(packed(), described(), shape); }
};

inline void putProgram(BitWriter &out, const Bytes &program)
{
    for (const uint8_t bit : program)
        out.put(bit, 1);
}

// `behind` may put something behind an element: it is told the packet and which element it was.
using Behind = std::function<void(BitWriter &out, uint32_t packet, size_t part)>;

inline Song makeSong(uint32_t rate, const Arrangement &arrangement, uint32_t packets, uint64_t seed, const Tools &tools = {},
                     bool programInside = false, const Behind &behind = {})
{
    Song song { rate, arrangement.layout, 0, {}, {}, {} };
    for (const Part &part : arrangement.parts)
        song.channels += part.channels.size();
    BitWriter description;
    const auto *known = std::find_if(std::begin(kAacRates), std::end(kAacRates), [&](const AacRate &one) { return one.rate == rate; });
    description.put(2, 5), description.put(known == std::end(kAacRates) ? 15 : uint64_t(known - kAacRates), 4);
    if (known == std::end(kAacRates))
        description.put(rate, 24);
    description.put(arrangement.number, 4), description.put(0, 3);
    if (!programInside && !arrangement.program.empty()) {
        putProgram(description, arrangement.program);
        description.align();
        description.put(5, 8), description.put(0x68656C6C6Full, 40); // a comment
    }
    if (seed % 2)
        description.put(0x2B7, 11), description.put(5, 5), description.put(0, 1); // it says that it is not HE-AAC
    song.description = description.bytes;

    Drawer drawer(rate, seed, tools);
    std::vector<Formula> formulas(song.channels);
    std::vector<uint32_t> sequences(song.channels);
    for (uint32_t packet = 0; packet < packets; ++packet) {
        BitWriter out;
        song.sound.resize(song.sound.size() + 1024 * song.channels);
        double *const sound = song.sound.data() + size_t(packet) * 1024 * song.channels;
        if (programInside)
            out.put(5, 3), putProgram(out, arrangement.program), out.align(), out.put(0, 8);
        for (const Part &part : arrangement.parts) {
            // Something that is not sound may stand before every element.
            if (const int64_t kind = drawer.below(4); kind == 0) {
                const auto n = uint32_t(drawer.below(40));
                out.put(6, 3), out.put(std::min(n, 15u), 4);
                if (n >= 15)
                    out.put(n - 15 + 1, 8);
                for (uint32_t i = 0; i < n; ++i)
                    out.put(i ? uint32_t(drawer.below(256)) : behind ? 0 : 0xB0, 8); // the first says what it is: nothing, or rules for quiet rooms
            } else if (kind == 1) {
                const auto n = uint32_t(drawer.below(300));
                const bool aligned = drawer.below(2) != 0;
                out.put(4, 3), out.put(7, 4), out.put(aligned, 1), out.put(std::min(n, 255u), 8);
                if (n >= 255)
                    out.put(n - 255, 8);
                if (aligned)
                    out.align();
                for (uint32_t i = 0; i < n; ++i)
                    out.put(uint32_t(drawer.below(256)), 8);
            }
            out.put(part.kind, 3), out.put(part.tag, 4);
            Drawn drawn[2];
            for (size_t i = 0; i < part.channels.size(); ++i)
                drawn[i].before = sequences[part.channels[i]];
            if (part.kind == 1)
                drawer.pair(out, drawn[0], drawn[1]);
            else
                drawer.single(out, drawn[0]);
            for (size_t i = 0; i < part.channels.size(); ++i) {
                const size_t channel = part.channels[i];
                sequences[channel] = drawn[i].sequence;
                const std::vector<double> one = formulas[channel].next(drawn[i].spectrum, drawn[i].sequence, drawn[i].kbd);
                for (size_t n = 0; n < 1024; ++n)
                    sound[n * song.channels + channel] = one[n] / 32768;
            }
            if (behind)
                behind(out, packet, size_t(&part - arrangement.parts.data()));
        }
        out.put(7, 3), out.align();
        song.packets.push_back(out.bytes);
    }
    if (tools.level < 1e6)
        for (const double value : song.sound)
            if (std::abs(value) > 15) // that would count as damage
                fail("a song of this test", 0, "is too loud: " + std::to_string(value));
    return song;
}

// The same packets as a file of their own, `parts` of them in a frame. With a checksum it calls itself MPEG-2.
inline Bytes adts(const Song &song, bool checked = false, uint32_t parts = 1, uint32_t profile = 1)
{
    Writer file;
    const uint32_t described = be16(song.description.data());
    for (size_t i = 0; i + parts <= song.packets.size(); i += parts) {
        Writer inside;
        if (checked)
            inside.be(0x1234, int(2 * parts)); // where the other parts begin, and a checksum: nobody needs them
        for (size_t k = 0; k < parts; ++k) {
            inside.bytes(song.packets[i + k]);
            if (checked && parts > 1)
                inside.be(0x5678, 2);
        }
        BitWriter head;
        head.put(0xFFF, 12), head.put(checked, 1), head.put(0, 2), head.put(!checked, 1), head.put(profile, 2);
        head.put((described >> 7) & 15, 4), head.put(0, 1), head.put((described >> 3) & 15, 3), head.put(0, 4);
        CHECK(7 + inside.data.size() < 8192); // more a frame cannot say
        head.put(7 + inside.data.size(), 13), head.put(0x7FF, 11), head.put(parts - 1, 2);
        file.bytes(head.bytes).bytes(inside.data);
    }
    return file.data;
}

} // namespace test
