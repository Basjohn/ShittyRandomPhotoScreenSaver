// The upper half of HE-AAC's sound, part by part (sbr_*.cpp), against the formulas (sbr_song.h). Real encoders' files are judged
// by FFmpeg (judge.py).
#include "mp4.h"
#include "sbr_song.h"

#include <fstream>

#include "../src/codecs/aac/sbr_upper.h"

using namespace srpss_audio;
using namespace test;

namespace {

double apart(const std::vector<double> &a, const std::vector<double> &b, size_t from = 0)
{
    CHECK_SAME(a.size(), b.size());
    double most = 0;
    for (size_t i = from; i < a.size(); ++i)
        most = larger(most, std::abs(a[i] - b[i]));
    return most;
}

// A fill element with the upper half in it, from which an SbrReader reads.
struct Told {
    Bits in;
    uint64_t end;
    bool checked;

    explicit Told(const Bytes &element) : in(element.data(), element.size())
    {
        CHECK_SAME(in.read(3), 6u);
        uint32_t bytes = in.read(4);
        bytes += bytes == 15 ? in.read(8) - 1 : 0;
        end = in.at() + uint64_t(bytes) * 8;
        const uint32_t kind = in.read(4);
        CHECK(kind == 13 || kind == 14);
        checked = kind == 14;
    }
};

bool near(double a, double b, double part = 1e-12) { return std::abs(a - b) <= part * std::max(std::abs(a), std::abs(b)); }

} // namespace

TEST(sbr_bands_are_the_formulas_sums)
{
    Random random(1);
    std::vector<double> sound(3 * 1024);
    for (double &value : sound)
        value = 2 * random.unit() - 1;
    const Slots must = analysed(sound);
    SbrAnalysis analysis;
    double furthest = 0;
    for (size_t packet = 0; packet < 3; ++packet) {
        Complex is[kSbrSteps][kSbrLowBands];
        analysis.run(sound.data() + packet * 1024, is);
        for (size_t step = 0; step < kSbrSteps; ++step)
            for (size_t k = 0; k < kSbrLowBands; ++k)
                furthest = larger(furthest, std::abs(Number(is[step][k].re, is[step][k].im) - must[packet * 32 + step][k]) / 32768);
    }
    note("furthest from the formula: " + std::to_string(furthest * 1e15) + "e-15 of full scale");
    CHECK(furthest < 1e-12);
}

TEST(sbr_sound_is_the_formulas_sum_of_bands)
{
    for (const bool halved : { false, true }) {
        const Case what(halved ? "at the same rate" : "at twice the rate");
        Random random(2);
        SbrSynthesis synthesis;
        Slots bands;
        std::vector<double> is;
        for (size_t packet = 0; packet < 3; ++packet) {
            Complex now[kSbrSteps][kSbrBands];
            for (auto &step : now) {
                bands.emplace_back();
                for (Complex &one : step) {
                    one = { (random.unit() - 0.5) * 32768, (random.unit() - 0.5) * 32768 };
                    bands.back().push_back({ one.re, one.im });
                }
            }
            is.resize(is.size() + (halved ? 1024 : 2048));
            synthesis.run(now, halved, is.data() + is.size() - (halved ? 1024 : 2048));
        }
        CHECK(apart(is, synthesised(bands, halved)) < 1e-13);
    }
}

// The window lets each band through a little louder or softer, and a little of its neighbours. By the window alone both
// together are 0.0019 and 0.0007 of a tone at most.
TEST(sbr_both_filterbanks_give_the_sound_back)
{
    for (const bool halved : { false, true })
        for (const double tone : { 0.004, 0.0501, 0.1234, 0.25, 0.31, 0.4, 0.47 }) { // turns in a sample
            const Case what((halved ? "at the same rate, tone " : "at twice the rate, tone ") + std::to_string(tone));
            const auto at = [&](double time) { return time < 0 ? 0 : 0.9 * std::sin(2 * kPi * tone * time); };
            SbrAnalysis analysis;
            SbrSynthesis synthesis;
            const uint32_t count = halved ? 1024 : 2048;
            std::vector<double> is, must;
            for (uint32_t packet = 0; packet < 4; ++packet) {
                double sound[1024];
                for (uint32_t n = 0; n < 1024; ++n)
                    sound[n] = at(packet * 1024 + n);
                Complex low[kSbrSteps][kSbrLowBands], all[kSbrSteps][kSbrBands] = {};
                analysis.run(sound, low);
                for (uint32_t step = 0; step < kSbrSteps; ++step)
                    std::copy_n(low[step], kSbrLowBands, all[step]);
                is.resize(is.size() + count);
                synthesis.run(all, halved, is.data() + is.size() - count);
            }
            for (uint32_t n = 0; n < is.size(); ++n)
                must.push_back(at((double(n) * (halved ? 2 : 1) - kSbrDelay) / 2));
            CHECK(apart(is, must, 1300) < 0.9 * 0.0026);
        }
}

constexpr int kRates[] = { 16000, 22050, 24000, 32000, 44100, 48000, 64000, 88200, 96000 };

TEST(sbr_a_header_divides_the_upper_half_as_the_formulas_do)
{
    int possible = 0;
    for (const int rate : kRates)
        for (int code = 0; code < 16 * 16 * 8 * 4 * 2; ++code) {
            DrawnHeader drawn;
            drawn.startFreq = code & 15, drawn.stopFreq = (code >> 4) & 15, drawn.xoverBand = (code >> 8) & 7;
            drawn.freqScale = (code >> 11) & 3, drawn.alterScale = code >> 13;
            drawn.noiseBands = code % 3, drawn.limiterBands = (code >> 2) % 4;
            SbrHeader header;
            header.start = uint8_t(drawn.startFreq), header.stop = uint8_t(drawn.stopFreq), header.skipped = uint8_t(drawn.xoverBand);
            header.scale = uint8_t(drawn.freqScale), header.wide = uint8_t(drawn.alterScale);
            header.noise = uint8_t(drawn.noiseBands), header.limits = uint8_t(drawn.limiterBands);
            const std::optional<Division> must = divide(drawn, rate);
            SbrBands is;
            const Case what("rate " + std::to_string(rate) + ", header " + std::to_string(code));
            CHECK_SAME(is.divide(header, uint32_t(rate)), must.has_value());
            if (!must)
                continue;
            ++possible;
            const auto alike = [](const uint8_t *edges, uint32_t count, const std::vector<int> &borders) {
                CHECK_SAME(size_t(count) + 1, borders.size());
                for (size_t i = 0; i < borders.size(); ++i)
                    CHECK_SAME(int(edges[i]), borders[i]);
            };
            CHECK_SAME(int(is.from), must->kx);
            CHECK_SAME(int(is.to), must->kx + must->M);
            alike(is.edges[0], is.levels[0], must->fLow);
            alike(is.edges[1], is.levels[1], must->fHigh);
            alike(is.noiseEdges, is.noises, must->fNoise);
            alike(is.limitEdges, is.limits, must->fLim);
            CHECK_SAME(must->fLim.back(), must->kx + must->M); // every band has a limit
            CHECK_SAME(size_t(is.copies), must->patchStart.size());
            for (size_t i = 0; i < is.copies; ++i) {
                CHECK_SAME(int(is.copied[i].from), must->patchStart[i]);
                CHECK_SAME(int(is.copied[i].size), must->patchSubbands[i]);
            }
        }
    note(std::to_string(possible) + " headers are possible");
}

TEST(sbr_what_a_packet_says_is_read_as_it_was_written)
{
    for (int song = 0; song < 24; ++song) {
        const size_t channels = size_t(1 + song % 2);
        const int rate = kRates[song % 9];
        UpperDrawer drawer { uint32_t(rate), channels, uint64_t(song), { .changing = true } };
        SbrReader reader { uint32_t(rate), uint32_t(channels) };
        for (int packet = 0; packet < 60; ++packet) {
            const Case what("song " + std::to_string(song) + ", packet " + std::to_string(packet));
            BitWriter element;
            const DrawnUpper must = drawer.draw(element);
            const Told told(element.bytes);
            CHECK(reader.read(told.in, told.end, told.checked));
            CHECK_SAME(reader.anew(), must.reset);
            CHECK_SAME(reader.spatial(), must.spatial);
            CHECK_SAME(int(reader.bands().from), must.division.kx);
            for (size_t c = 0; c < channels; ++c) {
                const SbrSide &is = reader.side(uint32_t(c));
                const DrawnSide &side = must.sides[c];
                CHECK(is.known);
                CHECK_SAME(size_t(is.parts), side.freqRes.size());
                CHECK_SAME(size_t(is.noiseParts) + 1, side.tQ.size());
                CHECK_SAME(is.hit, side.lA);
                for (size_t l = 0; l <= is.parts; ++l)
                    CHECK_SAME(int(is.edges[l]), side.tE[l]);
                for (size_t l = 0; l <= is.noiseParts; ++l)
                    CHECK_SAME(int(is.noiseEdges[l]), side.tQ[l]);
                for (size_t i = 0; i < side.invfMode.size(); ++i)
                    CHECK_SAME(int(is.flatten[i]), side.invfMode[i]);
                for (size_t i = 0; i < side.addHarmonic.size(); ++i)
                    CHECK_SAME(int(is.tones[i]), side.addHarmonic[i]);
                for (size_t l = 0; l < is.parts; ++l) {
                    CHECK_SAME(int(is.fine[l]), side.freqRes[l]);
                    for (size_t k = 0; k < side.E[l].size(); ++k)
                        CHECK(near(is.levels[l][k], side.EOrig[l][k]));
                }
                for (size_t l = 0; l < is.noiseParts; ++l)
                    for (size_t k = 0; k < side.Q[l].size(); ++k)
                        CHECK(near(is.noise[l][k], side.QOrig[l][k]));
            }
        }
    }
}

namespace {

// The whole of it: lower halves with every tool of AAC, and above them everything the format can say.
// `told`: a fill element, or nothing.
void read(SbrElement &element, const Bytes &told, int64_t packet)
{
    if (told.empty())
        return element.read(packet, nullptr, 0, false);
    const Told one(told);
    element.read(packet, &one.in, one.end, one.checked);
}

struct WholeSong {
    uint32_t rate;
    Song lower;
    std::vector<std::vector<double>> cores;      // of each channel
    std::vector<std::vector<Bytes>> elements;    // of each part and packet
    std::vector<std::vector<DrawnUpper>> uppers;
    const Arrangement &arrangement;

    WholeSong(uint32_t whole, const Arrangement &shape, uint32_t packets, uint64_t seed, const UpperTools &tools) : rate(whole), arrangement(shape)
    {
        std::vector<UpperDrawer> drawers;
        for (const Part &part : shape.parts)
            drawers.emplace_back(rate, part.channels.size(), seed * 16 + drawers.size(), tools);
        elements.resize(drawers.size()), uppers.resize(drawers.size());
        lower = makeSong(rate / 2, shape, packets, seed, { .level = 1e3, .usual = true }, false, [&](BitWriter &out, uint32_t, size_t part) {
            BitWriter element;
            uppers[part].push_back(drawers[part].draw(element));
            elements[part].push_back(element.bytes);
            for (size_t i = 0; i < element.count(); ++i)
                out.put((element.bytes[i / 8] >> (7 - i % 8)) & 1u, 1);
        });
        cores.resize(lower.channels);
        for (size_t i = 0; i < lower.sound.size(); ++i)
            cores[i % lower.channels].push_back(lower.sound[i]);
    }

    // The channels as the core unpacks them.
    std::vector<std::vector<double>> unpacked(bool halved) const
    {
        std::vector<std::vector<double>> all(lower.channels);
        for (size_t part = 0; part < elements.size(); ++part) {
            const std::vector<size_t> &channels = arrangement.parts[part].channels;
            SbrElement element { rate, uint32_t(channels.size()), halved };
            for (size_t packet = 0; packet < elements[part].size(); ++packet) {
                read(element, elements[part][packet], int64_t(packet));
                CHECK_SAME(element.there(), uppers[part][packet].there);
                for (size_t c = 0; c < channels.size(); ++c) {
                    double sound[2048];
                    element.run(uint32_t(c), cores[channels[c]].data() + packet * 1024, sound);
                    all[channels[c]].insert(all[channels[c]].end(), sound, sound + (halved ? 1024 : 2048));
                }
            }
        }
        return all;
    }
};

double loudest(const std::vector<double> &sound)
{
    double most = 0;
    for (const double value : sound)
        most = larger(most, std::abs(value));
    return most;
}

} // namespace

TEST(sbr_the_upper_half_is_what_the_formulas_give)
{
    double furthest = 0;
    for (int number = 0; number < 27; ++number) {
        const Case what("song " + std::to_string(number));
        const bool halved = number % 5 == 4;
        const WholeSong song(uint32_t(kRates[number % 9]), kArrangements[size_t(number % 2)], number % 3 == 2 ? 30 : 12, uint64_t(number), { .changing = number % 3 == 2, .gaps = number % 4 == 3 });
        const std::vector<std::vector<double>> is = song.unpacked(halved);
        for (size_t c = 0; c < is.size(); ++c) {
            const std::vector<double> must = raised(song.cores[c], song.uppers[0], c, halved);
            CHECK(loudest(must) > 0.001);
            furthest = larger(furthest, apart(is[c], must) / loudest(must));
        }
    }
    note("furthest from the formulas: " + std::to_string(furthest * 1e12) + "e-12 of the loudest");
    CHECK(furthest < 1e-9);
}

// How far the core's sound is from the formulas', beside the loudest of it, in any channel of the song's first element.
double fromFormulas(const WholeSong &song)
{
    const std::vector<std::vector<double>> is = song.unpacked(false);
    double most = 0;
    for (size_t c = 0; c < is.size(); ++c) {
        const std::vector<double> must = raised(song.cores[c], song.uppers[0], c, false);
        CHECK(loudest(must) > 0.001);
        most = larger(most, apart(is[c], must) / loudest(must));
    }
    return most;
}

// Also under a header that has fewer bands of noise, and where a coupled packet gives both sides the same modes. FFmpeg's second side
// takes the first one's memory over; Windows' decoder is ours (07_HE_AAC.md, "What steps 1 to 4 found").
TEST(sbr_each_side_of_a_pair_remembers_its_own_filter)
{
    int far = 0;
    for (int number = 0; number < 6; ++number)
        far += !(fromFormulas(WholeSong(uint32_t(kRates[number]), kArrangements[1], 60, uint64_t(500 + number), { .changing = true })) < 1e-9);
    note(std::to_string(far) + " of 6 songs are not the formulas'");
    CHECK(far == 0);
}

TEST(sbr_a_packet_that_begins_too_early_takes_nothing_from_the_one_before)
{
    int early = 0;
    for (int number = 0; number < 6; ++number) {
        const Case what("song " + std::to_string(number));
        const WholeSong song(uint32_t(kRates[number % 9]), kArrangements[size_t(number % 2)], 30, uint64_t(number), { .changing = number % 3 == 2, .early = true });
        CHECK(fromFormulas(song) < 1e-9);
        for (size_t packet = 1; packet < 30; ++packet)
            early += song.uppers[0][packet].sides[0].tE.front() < song.uppers[0][packet - 1].sides[0].tE.back() - 16;
    }
    CHECK(early > 20);
}

// The filter divides by how loud the lower half was one step before and two steps before.
TEST(sbr_a_lower_half_that_is_silent_or_begins_late_in_a_packet)
{
    for (const size_t begins : { 1000, 990, 960, 930, 500 }) { // behind the packet's last steps nothing was before the filter's last one
        const Case what("from sample " + std::to_string(begins) + " on");
        WholeSong song(48000, kArrangements[1], 8, 3, {});
        for (std::vector<double> &core : song.cores)
            std::fill_n(core.begin(), 4 * 1024 + begins, 0.0);
        CHECK(fromFormulas(song) < 1e-9);
    }
}

// Such numbers come out of a damaged file. Squared they are no numbers any more, or only the last digits of some.
TEST(sbr_a_lower_half_that_is_next_to_nothing_is_like_silence)
{
    for (int number = 0; number < 6; ++number) {
        WholeSong song(uint32_t(kRates[number]), kArrangements[size_t(number % 2)], 12, uint64_t(number), {});
        const std::vector<std::vector<double>> cores = song.cores;
        for (std::vector<double> &core : song.cores)
            std::fill(core.begin(), core.end(), 0.0);
        const std::vector<std::vector<double>> silent = song.unpacked(false);
        for (const double size : { 1e-80, 1e-86, 1e-87, 1e-88, 1e-160, 1e-166, 1e-167, 1e-300 }) {
            const Case what("song " + std::to_string(number) + ", decibels " + std::to_string(20 * std::log10(size)));
            for (size_t c = 0; c < cores.size(); ++c)
                for (size_t i = 0; i < cores[c].size(); ++i)
                    song.cores[c][i] = cores[c][i] * size;
            const std::vector<std::vector<double>> is = song.unpacked(false);
            for (size_t c = 0; c < is.size(); ++c)
                CHECK(apart(is[c], silent[c]) < 1e-9);
        }
    }
}

// After a jump the noise and the tones go on as if nothing had happened, wherever the header is known and the levels stand on
// their own. The filter that takes tones out has a memory of its own, which fades.
TEST(sbr_after_a_jump_the_upper_half_goes_on_as_before)
{
    double furthest = 0;
    for (int number = 0; number < 18; ++number) {
        const bool flattening = number % 2 != 0, late = number % 3 == 2;
        const WholeSong song(uint32_t(kRates[number % 9]), kArrangements[0], 40, uint64_t(number),
                             { .changing = number % 4 == 0, .flattening = flattening, .gaps = number % 4 == 3 });
        SbrElement element { song.rate, 1, false };
        std::vector<double> straight, again;
        const auto run = [&](int64_t packet, std::vector<double> &out) {
            read(element, song.elements[0][size_t(packet)], packet);
            double sound[2048];
            element.run(0, song.cores[0].data() + packet * 1024, sound);
            out.insert(out.end(), sound, sound + 2048);
        };
        for (int64_t packet = late ? 11 : 0; packet < 40; ++packet)
            run(packet, straight);
        if (late) // a song that was begun in its middle, and is heard from its beginning now
            element.reset(), straight.clear();
        for (int64_t packet = 0; late && packet < 40; ++packet)
            run(packet, straight);
        for (const int64_t first : { 21, 7, 15, 0 }) {
            const Case what("song " + std::to_string(number) + " from packet " + std::to_string(first));
            again.clear();
            element.reset();
            bool known = false;
            int64_t good = first; // the first packet from which on everything is known
            for (int64_t packet = first; packet < 40; ++packet) {
                run(packet, again);
                if (!known)
                    good = packet, known = element.there() && element.known(0);
            }
            CHECK(known && good < first + 8);
            good += first == 0 ? -good : flattening ? 12 : 2;
            const size_t from = size_t(good) * 2048;
            const std::vector<double> a(straight.begin() + ptrdiff_t(from), straight.end());
            const std::vector<double> b(again.begin() + ptrdiff_t(from - size_t(first) * 2048), again.end());
            const double off = apart(a, b) / loudest(straight);
            furthest = std::max(furthest, off);
            CHECK(off <= (flattening && first ? 1e-6 : 0));
        }
    }
    note("furthest from what it was, where the filter's memory fades: " + std::to_string(furthest * 1e9) + "e-9 of the loudest");
}

// A packet whose upper half makes no sense brings nothing, and the next good one is read as if it had not been there.
TEST(sbr_an_upper_half_that_makes_no_sense_is_left_out)
{
    const auto alike = [](const SbrReader &a, const SbrReader &b, uint32_t channels) {
        CHECK(std::memcmp(&a.bands(), &b.bands(), sizeof(SbrBands)) == 0);
        for (uint32_t c = 0; c < channels; ++c) {
            const SbrSide &one = a.side(c), &other = b.side(c);
            CHECK_SAME(one.parts, other.parts);
            CHECK_SAME(one.known, other.known);
            CHECK(std::equal(one.levels[0], one.levels[kSbrMostParts - 1] + kSbrMostLevels, other.levels[0]));
            CHECK(std::equal(one.noise[0], one.noise[1] + kSbrMostNoises, other.noise[0]));
        }
    };
    int refused = 0, taken = 0;
    for (int number = 0; number < 12; ++number) {
        const auto channels = uint32_t(1 + number % 2);
        UpperDrawer drawer { uint32_t(kRates[number % 9]), channels, uint64_t(100 + number), { .changing = true } };
        Random random(uint64_t(number) + 1);
        SbrReader reader { uint32_t(kRates[number % 9]), channels }, untouched = reader;
        for (int packet = 0; packet < 40; ++packet) {
            const Case what("song " + std::to_string(number) + ", packet " + std::to_string(packet));
            BitWriter element;
            const DrawnUpper must = drawer.draw(element);
            const Told good(element.bytes);
            if (SbrReader lost = reader; packet > 0) {
                lost.miss();
                CHECK(lost.read(good.in, good.end, good.checked));
                for (uint32_t c = 0; c < channels; ++c)
                    CHECK_SAME(lost.side(c).known, must.sides[c].alone);
            }
            for (const int rest : { 0, 0x80 }) { // nothing may stand behind it but zeros
                Bytes longer = element.bytes;
                longer.push_back(0), longer.push_back(uint8_t(rest));
                Told one(longer);
                SbrReader other = reader;
                CHECK_SAME(good.checked || other.read(one.in, one.end + 16, false), good.checked || rest == 0);
            }
            for (int round = 0; round < 40; ++round) {
                Bytes damaged = element.bytes;
                const uint64_t from = good.in.at(), bit = from + uint64_t(random.below(int64_t(good.end - from)));
                damaged[bit / 8] ^= uint8_t(0x80 >> (bit % 8));
                Told bad(damaged);
                if (good.checked) { // the sum tells of every single wrong bit, and nothing is taken
                    CHECK(!reader.read(bad.in, bad.end, true));
                    continue;
                }
                if (round % 4 == 0)
                    bad = good, bad.end -= 8 * uint64_t(1 + random.below(int64_t((good.end - from) / 8)));
                SbrReader other = reader;
                if (!other.read(bad.in, bad.end, false)) {
                    ++refused, alike(other, reader, channels);
                    continue;
                }
                ++taken; // it makes sense, though not the right one
                for (uint32_t c = 0; c < channels; ++c) {
                    const SbrSide &side = other.side(c);
                    CHECK(side.parts >= 1 && side.parts <= kSbrMostParts && side.edges[side.parts] <= 19);
                    for (uint32_t i = 0; i < side.parts; ++i)
                        CHECK(side.edges[i] < side.edges[i + 1]);
                    for (const double level : side.levels[0])
                        CHECK(level >= 0 && level <= 128 * std::exp2(63.5));
                }
            }
            alike(reader, untouched, channels);
            CHECK(reader.read(good.in, good.end, good.checked));
            CHECK(untouched.read(good.in, good.end, good.checked));
            alike(reader, untouched, channels);
        }
    }
    note(std::to_string(refused) + " damaged ones were refused, " + std::to_string(taken) + " made sense by chance");
    CHECK(refused > taken);

    // Without a header nothing can be read.
    UpperDrawer drawer { 44100, 1, 5, {} };
    SbrReader reader { 44100, 1 };
    int silent = 0;
    for (int packet = 0; packet < 20; ++packet) {
        BitWriter element;
        drawer.draw(element);
        const Told told(element.bytes);
        Bits in = told.in;
        in.skip(told.checked ? 10 : 0);
        if (in.read(1))
            continue;
        ++silent;
        CHECK(!reader.read(told.in, told.end, told.checked));
        CHECK(!reader.divided());
    }
    CHECK(silent > 5);
}

// Songs for FFmpeg to judge (judge_drawn.py), each packed as a file, and beside it what the core makes of its packets and, eight times
// over, how far the formulas are from themselves when they are rounded as FFmpeg rounds. Every fifth one says that its upper half does
// not double the rate. Beside the first one lie two sounds that the judge must refuse.
int test::draw(const std::string &folder, int count)
{
    const auto write = [&](const std::string &name, const void *data, size_t bytes) {
        std::ofstream(folder + "/" + name, std::ios::binary).write(static_cast<const char *>(data), std::streamsize(bytes));
    };
    const auto writeSound = [&](const std::string &name, const std::vector<std::vector<double>> &sound) {
        std::vector<float> raw;
        for (size_t i = 0; i < sound[0].size(); ++i)
            for (const std::vector<double> &channel : sound)
                raw.push_back(float(channel[i]));
        write(name + ".raw", raw.data(), raw.size() * sizeof(float));
    };
    std::string all;
    for (int number = 0; number < count; ++number) {
        const std::string name = "drawn_" + std::to_string(number);
        const auto rate = uint32_t(kRates[number % 9]);
        const bool halved = number % 5 == 4;
        WholeSong song(rate, kArrangements[size_t(number % 2)], 40, uint64_t(1000 + number), { .changing = number % 3 == 2, .usual = true });
        if (halved) {
            BitWriter description;
            const auto index = uint64_t(std::find_if(std::begin(kAacRates), std::end(kAacRates), [&](const AacRate &one) { return one.rate == rate / 2; }) - kAacRates);
            description.put(5, 5), description.put(index, 4), description.put(song.arrangement.number, 4), description.put(index, 4);
            description.put(2, 5), description.put(0, 3), description.align();
            song.lower.description = description.bytes;
        }
        const Bytes file = halved ? song.lower.mp4() : adts(song.lower);
        write(name + (halved ? ".m4a" : ".aac"), file.data(), file.size());
        writeSound(name, song.unpacked(halved));
        const auto formulas = [&](const std::vector<std::vector<double>> &cores, Random *rounding) {
            std::vector<std::vector<double>> sound(cores.size());
            for (size_t part = 0; part < song.uppers.size(); ++part)
                for (size_t c = 0; c < song.arrangement.parts[part].channels.size(); ++c) {
                    const size_t channel = song.arrangement.parts[part].channels[c];
                    sound[channel] = raised(cores[channel], song.uppers[part], c, halved, 0, rounding);
                }
            return sound;
        };
        const std::vector<std::vector<double>> exact = formulas(song.cores, nullptr);
        std::vector<std::vector<double>> apart(exact.size());
        Random random(uint64_t(2000 + number));
        for (int round = 0; round < 8; ++round) {
            const std::vector<std::vector<double>> rounded = formulas(roundedOff(song.cores, random), &random);
            for (size_t c = 0; c < exact.size(); ++c)
                for (size_t i = 0; i < exact[c].size(); ++i)
                    apart[c].push_back(rounded[c][i] - exact[c][i]);
        }
        writeSound(name + "_rounded", apart);
        if (number == 0) {
            writeSound("noise_one_later", { raised(song.cores[0], song.uppers[0], 0, false, 1) });
            for (DrawnUpper &one : song.uppers[0])
                one.sides[0].EOrig[0][0] *= one.sides[0].ampRes ? 2 : std::sqrt(2.0);
            writeSound("level_one_higher", { raised(song.cores[0], song.uppers[0], 0, false) });
        }
        all += (all.empty() ? "" : ", ") + ("\"" + name) + (halved ? ".m4a" : ".aac") + "\": {\"rate\": " + std::to_string(halved ? rate / 2 : rate)
            + ", \"channels\": " + std::to_string(song.cores.size()) + ", \"packet\": " + (halved ? "1024" : "2048")
            + (number == 0 ? ", \"spoiled\": [\"noise_one_later\", \"level_one_higher\"]}" : "}");
    }
    std::printf("{%s}\n", all.c_str());
    return 0;
}
