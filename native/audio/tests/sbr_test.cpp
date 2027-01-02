// The upper half of HE-AAC's sound, part by part (sbr_*.cpp), against the formulas (sbr_song.h). Real encoders' files are judged
// by FFmpeg (judge.py).
#include "crossed.h"
#include "looked.h"
#include "mp4.h"
#include "player.h"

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
            const auto at = [&](double time) { return time < 0 ? 0 : 0.9 * std::sin(2 * test::kPi * tone * time); };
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

// Every form of the part that tells where two sides lie: bands, steps, moments, differences, the parts that are read past, and headers that
// come rarely. It must end exactly where it was written to: with one bit less it would make no sense.
TEST(sbr_where_two_sides_lie_is_read_as_it_was_written)
{
    static constexpr double kDecibels[2][16] = { { 0, 2, 4, 7, 10, 14, 18, 25 }, { 0, 2, 4, 6, 8, 10, 13, 16, 19, 22, 25, 30, 35, 40, 45, 50 } };
    int forms[3][2] = {}, still = 0, without = 0;
    for (int song = 0; song < 24; ++song) {
        const int rate = kRates[song % 9];
        UpperDrawer drawer { uint32_t(rate), 1, uint64_t(song), { .changing = true, .rare = song % 3 == 2, .second = 0 } };
        SbrReader reader { uint32_t(rate), 1 };
        SbrPlacesReader alone;
        for (int packet = 0; packet < 60; ++packet) {
            const Case what("song " + std::to_string(song) + ", packet " + std::to_string(packet));
            BitWriter element;
            const DrawnPlaces must = *drawer.draw(element).places;
            const Told told(element.bytes);
            CHECK(reader.read(told.in, told.end, told.checked));
            CHECK(reader.spatial());
            const Bits part(must.bytes.data(), must.bytes.size());
            SbrPlacesReader shorter = alone;
            SbrPlaces is;
            CHECK(!shorter.read(part, must.bits - 1, is));
            CHECK(is.moments == 1 && is.steps[0] == 32 && std::all_of(is.left[0], is.left[0] + 64, [](double left) { return left == 0.5; }));
            CHECK(alone.read(part, must.bits, is));
            CHECK_SAME(reader.places().moments, is.moments);
            CHECK_SAME(size_t(is.moments), must.borders.size());
            if (must.bands == 0) {
                ++without;
                CHECK(std::equal(must.borders.begin(), must.borders.end(), is.steps));
                CHECK(std::all_of(is.left[0], is.left[is.moments], [](double left) { return left == 0.5; }));
                continue;
            }
            ++forms[must.bands == 10 ? 0 : must.bands == 20 ? 1 : 2][must.most == 15], still += is.moments == 0;
            for (size_t e = 0; e < must.borders.size(); ++e) {
                CHECK_SAME(int(is.steps[e]), must.borders[e]);
                for (int k = 0; k < 64; ++k) {
                    double share = 0;
                    const std::vector<int> in = placesIn(k, must.bands);
                    for (const int b : in) {
                        const int step = must.iid[e][size_t(b)];
                        const double louder = std::pow(10, (step < 0 ? -1 : 1) * kDecibels[must.most == 15][std::abs(step)] / 10); // left beside right
                        share += louder / (1 + louder) / double(in.size());
                    }
                    CHECK(near(is.left[e][k], share));
                    CHECK(reader.places().left[e][k] == is.left[e][k]);
                }
            }
        }
    }
    for (const auto &form : forms)
        CHECK(form[0] > 50 && form[1] > 50);
    CHECK(still > 50 && without > 50);
}

// What the file says by leaving it out, and what stays of the last levels under another header, word by word. FFmpeg's, Windows' and libxaac's
// decoders were asked (07_HE_AAC.md, "What step 8 found"): the formulas above were written with the same idea of it as the core.
TEST(sbr_places_without_levels_and_levels_of_another_kind)
{
    struct Set {
        bool inTime;
        std::vector<int> off; // the differences
    };
    SbrPlacesReader reader;
    SbrPlaces is;
    int kind = -1;
    // `header`: -2 none, -1 one that says that there are no levels, else their kind. `code`: how many sets; `borders`: where they are told.
    const auto say = [&](int header, int code, const std::vector<int> &borders, const std::vector<Set> &sets) {
        BitWriter part;
        part.put(header != -2, 1);
        if (header != -2) {
            kind = header;
            part.put(header >= 0, 1);
            if (header >= 0)
                part.put(uint64_t(header), 3);
            part.put(0, 2);
        }
        part.put(!borders.empty(), 1), part.put(uint64_t(code), 2);
        for (const int border : borders)
            part.put(uint64_t(border - 1), 5);
        for (const Set &set : sets) {
            part.put(set.inTime, 1);
            for (const int off : set.off) {
                std::string way;
                CHECK(wayTo(kPlaceBooks[kind >= 3][set.inTime], 0, off + 2 * kPlaceMost[kind >= 3], way));
                for (const char bit : way)
                    part.put(bit == '1', 1);
            }
        }
        CHECK(reader.read({ part.bytes.data(), part.bytes.size() }, part.count(), is));
    };
    const auto alike = [](int bands, int off) { return std::vector<int>(size_t(bands), off); };
    const auto halves = [&](int bands, int step) { // so many steps to the left, and from the middle band on as many to the right
        std::vector<int> off = alike(bands, 0);
        off[0] = step, off[size_t(bands / 2)] = -2 * step;
        return std::vector<Set> { { false, off } };
    };
    const auto lies = [&](int band, double decibels) { return near(is.left[is.moments - 1][band], 1 / (1 + std::pow(10, -decibels / 10))); };
    const auto inTheMiddleFrom = [&](const std::vector<int> &steps) {
        return is.moments == steps.size() && std::equal(steps.begin(), steps.end(), is.steps)
            && std::all_of(is.left[0], is.left[is.moments], [](double left) { return left == 0.5; });
    };
    // The middle is reached with the first set, though it has nothing in it, and at the packet's end where there is none.
    say(1, 1, {}, halves(20, 3));
    CHECK(lies(0, 7) && lies(63, -7));
    say(-1, 2, {}, {});
    CHECK(inTheMiddleFrom({ 16, 32 }));
    say(1, 1, {}, halves(20, 3));
    say(-1, 1, { 4, 9 }, {});
    CHECK(inTheMiddleFrom({ 4, 9 }));
    say(-2, 0, {}, {});
    CHECK(inTheMiddleFrom({ 32 }));
    // From there a difference counts, also behind a lost packet, for all is known again.
    reader.miss();
    say(-2, 0, {}, {});
    CHECK(inTheMiddleFrom({ 32 }));
    say(1, 1, {}, { { true, alike(20, 2) } });
    CHECK(lies(0, 4) && lies(63, 4));

    // Of more or fewer bands the old steps go on. Ten are two of twenty each.
    say(0, 1, {}, halves(10, 3)), say(1, 1, {}, { { true, alike(20, 1) } });
    CHECK(lies(0, 10) && lies(3, 10) && lies(6, -4) && lies(63, -4));
    say(1, 1, {}, halves(20, 3)), say(0, 1, {}, { { true, alike(10, 1) } });
    CHECK(lies(0, 10) && lies(3, 10) && lies(6, -4) && lies(63, -4));
    // 34 are other bands, but their steps go on by their number; one behind the last of twenty lies in the middle.
    say(2, 1, {}, halves(34, 3)), say(1, 1, {}, { { true, alike(20, 0) } });
    CHECK(lies(0, 7) && lies(14, 7) && lies(18, -7) && lies(63, -7));
    say(2, 1, {}, { { true, alike(34, 0) } });
    CHECK(lies(5, 7) && lies(6, -7) && lies(8, -7) && lies(9, 0) && lies(63, 0));
    say(2, 1, {}, halves(34, 3)), say(0, 1, {}, { { true, alike(10, 0) } });
    CHECK(lies(0, 7) && lies(22, 7) && lies(23, -7) && lies(63, -7));
    // So do those of another size.
    say(4, 1, {}, halves(20, 3));
    CHECK(lies(0, 6) && lies(63, -6));
    say(1, 1, {}, { { true, alike(20, 1) } });
    CHECK(lies(0, 10) && lies(63, -4));
    // And where the other header says nothing new, the sound stays where it is.
    say(4, 0, {}, {});
    CHECK(is.moments == 0);
}

// Damage may say anything. Places stay places, moments stay in order, and the two sides have the one channel's power together at every
// step. Levels told as differences to lost ones are nobody's: all lies in the middle until some stand alone.
TEST(sbr_places_that_make_no_sense_are_the_middle)
{
    Random random(77);
    const auto isMiddle = [](const SbrPlaces &places) {
        return places.moments == 1 && places.steps[0] == 32 && std::all_of(places.left[0], places.left[0] + 64, [](double left) { return left == 0.5; });
    };
    const auto prove = [&](const SbrPlaces &places, SbrPlacer &placer) {
        CHECK(places.moments <= 4);
        for (uint32_t i = 0; i < places.moments; ++i) {
            CHECK(places.steps[i] >= (i ? places.steps[i - 1] : 1) && places.steps[i] <= 32);
            for (const double left : places.left[i])
                CHECK(left > 0 && left < 1);
        }
        Complex left[32][64], right[32][64];
        std::fill_n(left[0], 32 * 64, Complex { 0.6, -0.8 });
        placer.run(places, left, right);
        for (int step = 0; step < 32; ++step)
            for (int k = 0; k < 64; ++k)
                CHECK(near(power(left[step][k]) + power(right[step][k]), 2, 1e-12));
    };
    int refused = 0, taken = 0;
    for (int song = 0; song < 300; ++song) {
        UpperDrawer drawer { 44100, 1, uint64_t(900 + song), { .second = 0 } };
        SbrPlacesReader reader;
        SbrPlacer placer;
        for (int packet = 0; packet < 12; ++packet) {
            const Case what("song " + std::to_string(song) + ", packet " + std::to_string(packet));
            BitWriter element;
            DrawnPlaces told = *drawer.draw(element).places;
            for (int i = 0; packet % 3 == 2 && i < 1 + int(random.below(3)); ++i)
                told.bytes[size_t(random.below(int(told.bytes.size())))] ^= uint8_t(1u << random.below(8));
            const uint64_t end = packet % 4 == 3 ? uint64_t(random.below(int(told.bits))) : told.bits;
            SbrPlaces places;
            const bool sense = reader.read({ told.bytes.data(), size_t(packet % 4 == 3 ? end / 8 : told.bytes.size()) }, end, places);
            CHECK(sense || isMiddle(places));
            (sense ? taken : refused) += 1;
            prove(places, placer);
        }
    }
    CHECK(refused > 500 && taken > 1500);

    UpperDrawer drawer { 44100, 1, 5, { .rare = true, .second = 0 } };
    SbrPlacesReader reader;
    bool lost = false;
    int waited = 0;
    for (int packet = 0; packet < 400; ++packet) {
        BitWriter element;
        const DrawnPlaces told = *drawer.draw(element).places;
        if (packet % 20 == 19)
            reader.miss(), lost = true;
        SbrPlaces places;
        CHECK(reader.read({ told.bytes.data(), told.bytes.size() }, told.bits, places));
        for (uint32_t i = 0; lost && i < places.moments; ++i) {
            bool middle = std::all_of(places.left[i], places.left[i] + 64, [](double left) { return left == 0.5; });
            waited += middle, lost = middle;
        }
    }
    CHECK(waited > 5);
    // Ten levels at the last step there is, alone or behind others in time. One step further would be no level.
    for (const int inTime : { 0, 1 })
        for (const int further : { 0, 1 }) {
            BitWriter part;
            part.put(1, 1), part.put(1, 1), part.put(0, 3), part.put(0, 2); // the header: ten levels in the wide steps, and nothing else
            part.put(0, 1), part.put(inTime ? 2 : 1, 2);
            for (int moment = 0; moment < (inTime ? 2 : 1); ++moment) {
                part.put(moment, 1);
                for (int band = 0; band < 10; ++band) {
                    std::string way;
                    CHECK(wayTo(kPlaceBooks[0][moment], 0, 2 * kPlaceMost[0] + (moment + band == 0 ? kPlaceMost[0] : 0) + (moment == inTime && band == 4 ? further : 0), way));
                    for (const char bit : way)
                        part.put(bit == '1', 1);
                }
            }
            SbrPlaces is;
            CHECK_SAME(SbrPlacesReader().read({ part.bytes.data(), part.bytes.size() }, part.count(), is), further == 0);
            CHECK(isMiddle(is) == (further == 1));
        }
    // A packet that is lost to the whole reader is lost to the part in it, too.
    UpperDrawer other { 44100, 1, 6, { .rare = true, .second = 0 } };
    SbrReader whole { 44100, 1 };
    int leaning = 0;
    for (int packet = 0; packet < 1500; ++packet) {
        const Case what("packet " + std::to_string(packet));
        BitWriter element;
        const DrawnPlaces must = *other.draw(element).places;
        const Told told(element.bytes);
        if (packet % 5 == 4)
            whole.miss();
        if (!whole.read(told.in, told.end, told.checked) || packet % 5 != 4)
            continue;
        SbrPlacesReader anew;
        anew.begin(whole.placesHeader(), false);
        SbrPlaces is;
        CHECK(anew.read({ must.bytes.data(), must.bytes.size() }, must.bits, is));
        CHECK(is.moments == whole.places().moments && std::equal(is.left[0], is.left[is.moments], whole.places().left[0]));
        leaning += is.moments > 0 && std::all_of(is.left[0], is.left[0] + 64, [](double left) { return left == 0.5; });
    }
    CHECK(leaning > 5);
    // Before the first header nobody knows what is told.
    SbrPlaces places;
    const uint8_t none[8] = {};
    CHECK(!SbrPlacesReader().read({ none, 8 }, 64, places) && isMiddle(places));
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

enum class Change { None, Without, Spoiled }; // what becomes of a packet's upper half before it is packed

struct WholeSong {
    uint32_t rate;
    test::Song lower;
    std::vector<std::vector<double>> cores;      // of each channel
    std::vector<std::vector<Bytes>> elements;    // of each part and packet
    std::vector<std::vector<DrawnUpper>> uppers;
    const Arrangement &arrangement;
    bool changed;

    WholeSong(uint32_t whole, const Arrangement &shape, uint32_t packets, uint64_t seed, const UpperTools &tools,
              const std::function<Change(uint32_t)> &change = {}, double level = 1e3)
        : rate(whole), arrangement(shape), changed(bool(change))
    {
        std::vector<UpperDrawer> drawers;
        for (const Part &part : shape.parts)
            drawers.emplace_back(rate, part.channels.size(), seed * 16 + drawers.size(), tools);
        elements.resize(drawers.size()), uppers.resize(drawers.size());
        lower = makeSong(rate / 2, shape, packets, seed, { .level = level, .usual = true }, false, [&](BitWriter &out, uint32_t packet, size_t part) {
            BitWriter element;
            uppers[part].push_back(drawers[part].draw(element));
            if (const Change now = change ? change(packet) : Change::None; now != Change::None) {
                uppers[part].back() = {}, element = {};
                if (now == Change::Spoiled) // ten bytes, of which none makes sense
                    element.put(6, 3), element.put(10, 4), element.put(13, 4), element.put(~uint64_t(0) >> 24, 40), element.put(~uint64_t(0) >> 28, 36);
            }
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
                if (const bool there = uppers[part][packet].there; !changed || !there) // the header may have gone with another one
                    CHECK_SAME(element.there(), there);
                for (size_t c = 0; c < channels.size(); ++c) {
                    double sound[2048];
                    element.run(uint32_t(c), cores[channels[c]].data() + packet * 1024, sound);
                    all[channels[c]].insert(all[channels[c]].end(), sound, sound + (halved ? 1024 : 2048));
                }
            }
        }
        return all;
    }

    // The two sides of its only channel.
    std::vector<std::vector<double>> sides(bool halved) const
    {
        std::vector<std::vector<double>> both(2);
        SbrElement element { rate, 1, halved };
        for (size_t packet = 0; packet < elements[0].size(); ++packet) {
            read(element, elements[0][packet], int64_t(packet));
            double sound[2][2048];
            element.runPlaced(cores[0].data() + packet * 1024, sound[0], sound[1]);
            for (size_t side = 0; side < 2; ++side)
                both[side].insert(both[side].end(), sound[side], sound[side] + (halved ? 1024 : 2048));
        }
        return both;
    }
};

// How a file says that it is HE-AAC: not at all, behind what older players read, or in front of it.
enum class Tells { No, Behind, InFront };

WholeSong &described(WholeSong &song, Tells tells, bool halved = false)
{
    const auto indexOf = [](uint32_t rate) {
        return uint64_t(std::find_if(std::begin(kAacRates), std::end(kAacRates), [&](const AacRate &one) { return one.rate == rate; }) - kAacRates);
    };
    const uint64_t low = indexOf(song.lower.rate), whole = halved ? low : indexOf(song.rate);
    BitWriter out;
    if (tells == Tells::InFront)
        out.put(5, 5), out.put(low, 4), out.put(song.arrangement.number, 4), out.put(whole, 4), out.put(2, 5);
    else
        out.put(2, 5), out.put(low, 4), out.put(song.arrangement.number, 4);
    out.put(0, 3);
    if (tells == Tells::Behind)
        out.put(0x2B7, 11), out.put(5, 5), out.put(1, 1), out.put(whole, 4);
    out.align();
    song.lower.description = out.bytes;
    return song;
}

double furthestInFile = 0; // beside the loudest sample

// The whole sound of a file is the song's, from the frame `first` of its coded sound on. `must`: of each channel.
Bytes proveFile(const Bytes &file, const WholeSong &song, const std::vector<std::vector<double>> &must, uint32_t rate, int64_t first = 0,
                int64_t frames = -1)
{
    Reason reason;
    const auto track = openTrack(file, reason);
    if (!track)
        fail("open", 0, reason.text);
    CHECK_SAME(track->format().rate, rate);
    CHECK_SAME(track->format().layout, must.size() > song.lower.channels ? FrontLeft | FrontRight : song.lower.layout);
    if (frames < 0)
        frames = int64_t(must[0].size()) - first;
    CHECK_SAME(track->frames(), frames);
    const Bytes got = readOn(*track);
    CHECK(track->gaps().empty());
    CHECK_SAME(int64_t(got.size() / track->format().frameBytes()), frames);
    double most = 0;
    for (const std::vector<double> &channel : must)
        for (const double value : channel)
            most = std::max(most, std::abs(value));
    for (size_t i = 0; i < size_t(frames); ++i)
        for (size_t c = 0; c < must.size(); ++c) {
            const double is = valueAt(got, SampleType::F32, i * must.size() + c), was = must[c][size_t(first) + i], away = std::abs(is - was) / most;
            furthestInFile = std::max(furthestInFile, away);
            if (!(away <= 1e-5))
                fail("he-aac", 0, "sample " + std::to_string(i) + " of channel " + std::to_string(c) + " is " + std::to_string(is) + " instead of "
                         + std::to_string(was));
        }
    return got;
}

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

// The two sides out of one channel, against the formula. What a judge must notice is far from it.
TEST(sbr_two_sides_lie_where_the_formula_puts_them)
{
    double furthest = 0, nearest = 1;
    for (int number = 0; number < 18; ++number) {
        const Case what("song " + std::to_string(number));
        const bool halved = number % 5 == 4;
        const WholeSong song(uint32_t(kRates[number % 9]), kArrangements[0], 30, uint64_t(number), { .gaps = number % 3 == 1, .second = 0 });
        const std::vector<std::vector<double>> is = song.sides(halved);
        const Slots X = raisedBands(song.cores[0], song.uppers[0], 0);
        const auto away = [&](Misplaced fault) {
            const std::vector<std::vector<double>> must = placed(X, song.uppers[0], halved, fault);
            return larger(apart(is[0], must[0]), apart(is[1], must[1])) / larger(loudest(must[0]), loudest(must[1]));
        };
        furthest = larger(furthest, away(Misplaced::No));
        for (const Misplaced fault : { Misplaced::Swapped, Misplaced::Band, Misplaced::Step, Misplaced::Late })
            nearest = std::min(nearest, away(fault));
    }
    note("furthest from the formula: " + std::to_string(furthest * 1e12) + "e-12 of the loudest; misplaced, the nearest: " + std::to_string(nearest * 1e3) + "e-3");
    CHECK(furthest < 1e-9 && nearest > 1e-3);
}

// A jump leaves of what was read only the header. A packet behind it lies where it says itself, and in the middle if that leans on
// packets before it.
TEST(sbr_behind_a_jump_two_sides_lie_where_they_are_told_anew)
{
    int middle = 0, elsewhere = 0;
    for (const uint64_t number : { 1, 2, 3, 4 }) {
        const WholeSong song(44100, kArrangements[0], 60, number, { .usual = true, .rare = true, .second = 0 });
        SbrElement element { song.rate, 1, false };
        SbrPlacesHeader header;
        for (size_t packet = 0; packet < 60; ++packet) {
            const Case what("song " + std::to_string(number) + ", packet " + std::to_string(packet));
            const DrawnPlaces &told = *song.uppers[0][packet].places;
            SbrPlacesReader anew;
            anew.begin(packet > 0 ? &header : nullptr, packet == 0);
            SbrPlaces places;
            CHECK(anew.read({ told.bytes.data(), told.bytes.size() }, told.bits, places));
            header = *anew.header();
            element.reset();
            read(element, song.elements[0][packet], int64_t(packet));
            double left[2048], right[2048];
            element.runPlaced(song.cores[0].data() + packet * 1024, left, right);
            const bool alike = std::equal(left, left + 2048, right);
            if (!element.there() || std::all_of(places.left[0], places.left[places.moments], [](double one) { return one == 0.5; })) {
                CHECK(alike);
                middle += element.there() && told.bands > 0 && places.moments > 0;
            } else {
                elsewhere += !alike;
            }
        }
    }
    CHECK(middle > 5 && elsewhere > 5);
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

// A tone takes a quarter of a turn each step, through the whole song. A packet may begin up to three slots late, of two steps each, so
// under a new header that comes with an odd slot a turn that began again there would stand on its head.
TEST(sbr_tones_go_on_turning_under_a_new_header)
{
    int found = 0;
    for (int number = 0; number < 9; ++number) {
        const Case what("song " + std::to_string(number));
        const WholeSong song(uint32_t(kRates[number]), kArrangements[size_t(number % 2)], 60, uint64_t(700 + number), { .changing = true, .flattening = false });
        const auto sounds = [&](size_t packet, size_t side) {
            const std::vector<int> &tones = song.uppers[0][packet].sides[side].addHarmonic;
            return std::find(tones.begin(), tones.end(), 1) != tones.end();
        };
        for (size_t packet = 1; packet < song.uppers[0].size(); ++packet)
            for (size_t side = 0; side < song.uppers[0][packet].sides.size(); ++side)
                found += song.uppers[0][packet].reset && song.uppers[0][packet].sides[side].tE.front() % 2 != 0 && sounds(packet, side);
        CHECK(fromFormulas(song) < 1e-9);
    }
    note(std::to_string(found) + " new headers come with an odd slot while tones sound");
    CHECK(found >= 5);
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

constexpr UpperTools kPlain { .usual = true }; // nothing that would make it the second version
constexpr int64_t kLate = 962;                 // frames by which the upper half's filterbank is late

TEST(he_aac_a_file_gives_the_whole_song)
{
    int number = 0;
    for (const size_t arrangement : { size_t(0), size_t(1), size_t(5) })
        for (const Tells tells : { Tells::No, Tells::Behind, Tells::InFront })
            for (const bool halved : { false, true }) {
                if (halved && tells == Tells::No)
                    continue;
                const Case at("arrangement " + std::to_string(arrangement) + ", told in way " + std::to_string(int(tells)) + (halved ? ", halved" : ""));
                ++number;
                WholeSong song(uint32_t(kRates[number % 6]), kArrangements[arrangement], 24, uint64_t(300 + number), kPlain);
                described(song, tells, halved);
                const std::vector<std::vector<double>> must = song.unpacked(halved);
                const uint32_t rate = halved ? song.lower.rate : song.rate;
                proveFile(song.lower.mp4(), song, must, rate);
                proveFile(song.lower.mp4({ .tablesFirst = true, .units = rate }), song, must, rate);
                if (halved || arrangement == 5)
                    continue;
                proveFile(adts(song.lower), song, must, rate);
                proveFile(adts(song.lower, true, 2), song, must, rate);
            }
    note("furthest from the song: " + std::to_string(furthestInFile * 1e9) + "e-9 of the loudest");
}

// Some files count in frames of the finished sound, some in those of its lower half, and what iTunes and those who learned from
// it say of the encoder's delay does not hold the upper half's.
TEST(he_aac_the_delay_and_the_end_in_either_count)
{
    WholeSong song(44100, kArrangements[1], 30, 77, kPlain);
    described(song, Tells::Behind);
    const std::vector<std::vector<double>> must = song.unpacked(false);
    constexpr int64_t all = 30 * 2048;
    const auto noted = [](int64_t delay, int64_t frames) {
        char text[100];
        std::snprintf(text, sizeof text, " 00000000 %08X 00000000 %016llX 00000000 00000000", unsigned(delay), static_cast<unsigned long long>(frames));
        return std::string(text);
    };
    for (const uint32_t units : { 22050u, 44100u }) {
        const Case at("units of " + std::to_string(units));
        const int64_t each = 44100 / units; // frames in one of them
        const auto prove = [&](const test::Shape &shape, int64_t first, int64_t frames, uint32_t last = 1024) {
            test::Shape one = shape;
            one.tablesFirst = true, one.units = units;
            const Bytes file = makeMp4(song.lower.packed(last), song.lower.described(), one);
            proveJumps(file, proveFile(file, song, must, 44100, first, frames), 12);
        };
        prove({}, 0, all);
        prove({ .note = noted(2112 * 2 / each, 25001 * 2 / each) }, 4224 + kLate, 50002);
        prove({ .skipped = 100, .note = noted(1600 / each, 25001 * 2 / each) }, 1600 + kLate, 50002);
        prove({ .note = noted(2112 * 2 / each, 1 << 20) }, 4224 + kLate, all - 4224 - kLate); // more than there is
        prove({ .note = noted(2112 * 2 / each, (all - 4224 - 2048 + 600) / each) }, 4224 + kLate, all - 4224 - 2048 + 600, 300); // the table, too
        // A length that no file of so many packets can have: the note is none. The last one is twice as long as a number can be.
        for (const int64_t frames : { int64_t(30 * 65536), int64_t(1) << 39, INT64_MAX })
            prove({ .note = noted(2112 * 2 / each, frames) }, 0, all);
        // An edit in the lower half's frames is iTunes' way, too; one in whole frames is as its writer meant it.
        const int64_t skipped = 3000 / each, first = 3000 + (each == 2 ? kLate : 0), kept = (all - 3000) / 2;
        prove({ .skipped = skipped, .kept = kept }, first, all - first);
        // The table: of the last packet not all is sound. It ends in the count in which the edit begins.
        prove({ .skipped = skipped, .kept = kept }, first, all - 3000 - 2048 + 600, 300);
        prove({ .skipped = skipped, .kept = 22050, .clock = 22050 }, first, 44100);
    }
}

TEST(he_aac_a_look_at_a_file_of_its_own_counts_both_halves)
{
    WholeSong song(44100, kArrangements[1], 24, 5, kPlain);
    described(song, Tells::No);
    const Bytes once = adts(song.lower);
    Writer file;
    while (file.data.size() < 200000)
        file.bytes(once);
    CHECK_SAME(proveGuess(file.data, 0.1).format.rate, 44100u); // of which the lower half alone has one in two
}

TEST(he_aac_a_jump_begins_as_far_back_as_the_codec_asks)
{
    // The header stands in the first packet only, and the levels are told as differences for many packets.
    for (const size_t arrangement : { size_t(0), size_t(1) })
        for (const uint64_t seed : { uint64_t(5), uint64_t(6) }) {
            const Case at("arrangement " + std::to_string(arrangement) + ", seed " + std::to_string(seed));
            WholeSong song(44100, kArrangements[arrangement], 90, seed, { .usual = true, .rare = true });
            described(song, Tells::No);
            const std::vector<std::vector<double>> must = song.unpacked(false);
            for (const Bytes &file : { song.lower.mp4(), adts(song.lower), adts(song.lower, false, 2) })
                proveJumps(file, proveFile(file, song, must, 44100));
        }
    WholeSong second(44100, kArrangements[0], 90, 10, { .usual = true, .rare = true, .second = 0 });
    described(second, Tells::Behind);
    CHECK(second.sides(false)[0] != second.sides(false)[1]); // its header, which never comes again, has levels
    for (const Bytes &file : { second.lower.mp4(), adts(second.lower) })
        proveJumps(file, proveFile(file, second, second.sides(false), 44100));
    // Where the header changes, a song that was played before is the same behind a jump. (But for the filter's strength in bands
    // that not every header has.)
    WholeSong song(48000, kArrangements[1], 90, 9, { .changing = true, .flattening = false, .usual = true });
    described(song, Tells::InFront);
    for (const Bytes &file : { song.lower.mp4(), adts(song.lower) }) {
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        const Bytes whole = readOn(*track);
        const size_t frame = track->format().frameBytes();
        for (int64_t place = track->frames() - 1; place > 0; place -= 9973) {
            track->seek(place);
            const Bytes got = readOn(*track, 0, 5000);
            checkBytes(got, slice(whole, frame, place, 5000), frame, ("behind a jump to " + std::to_string(place)).c_str());
        }
    }
}

TEST(he_aac_who_doubles_the_rate)
{
    const auto make = [](uint32_t packets, const std::function<Change(uint32_t)> &change) {
        return WholeSong(44100, kArrangements[1], packets, 21, kPlain, change);
    };
    const auto lowerOnly = [](const WholeSong &song, const Bytes &file) { // it plays as what it says: AAC-LC
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->format().rate, song.lower.rate);
        const Bytes got = readOn(*track);
        CHECK_SAME(got.size() / 8, size_t(song.lower.packets.size() * 1024));
        for (size_t i = 0; i < got.size() / 4; ++i)
            CHECK(std::abs(valueAt(got, SampleType::F32, i) - song.lower.sound[i]) <= 1e-6);
        CHECK(track->gaps().empty());
        return track->ending();
    };
    const auto files = [](const WholeSong &song) { return std::vector<Bytes> { song.lower.mp4(), adts(song.lower) }; };

    // Two of the first five packets are enough, damaged or missing ones beside them do not matter; one is not.
    for (const uint32_t good : { 1u, 2u, 5u }) {
        const Case at(std::to_string(good) + " of the first five");
        for (const Change other : { Change::Without, Change::Spoiled }) {
            WholeSong song = make(20, [&](uint32_t packet) { return packet < 5 - good ? other : packet < 5 || good > 1 ? Change::None : Change::Without; });
            described(song, Tells::No);
            for (const Bytes &file : files(song))
                if (good > 1)
                    proveFile(file, song, song.unpacked(false), 44100);
                else // damaged ones are told as an upper half that is not played
                    CHECK_SAME(lowerOnly(song, file).failed(), other == Change::Spoiled);
        }
    }
    // A packet that breaks off behind its upper half counts for none, though one before it had one that made sense.
    WholeSong broken = make(20, [](uint32_t packet) { return packet == 1 || packet == 2 ? Change::None : Change::Without; });
    described(broken, Tells::No);
    broken.lower.packets[2].pop_back();
    for (const Bytes &file : files(broken)) {
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        CHECK_SAME(track->format().rate, broken.lower.rate);
        readOn(*track);
        CHECK_SAME(track->gaps().size(), size_t(1));
    }
    WholeSong single = make(1, {});
    described(single, Tells::No);
    for (const Bytes &file : files(single))
        proveFile(file, single, single.unpacked(false), 44100);

    // A description decides alone.
    WholeSong none = make(20, [](uint32_t) { return Change::Without; });
    for (const Tells tells : { Tells::Behind, Tells::InFront })
        proveFile(described(none, tells).lower.mp4(), none, none.unpacked(false), 44100);
    WholeSong denied = make(20, {});
    BitWriter out;
    out.put(2, 5), out.put(7, 4), out.put(2, 4), out.put(0, 3), out.put(0x2B7, 11), out.put(5, 5), out.put(0, 1);
    denied.lower.description = out.bytes;
    CHECK(!lowerOnly(denied, denied.lower.mp4()).failed());

    // Before the first header the upper half is empty, and the rate is the whole one all the same.
    WholeSong late(44100, kArrangements[1], 20, 22, { .usual = true, .rare = true }, [](uint32_t packet) { return packet ? Change::None : Change::Without; });
    for (DrawnUpper &one : late.uppers[0])
        one.there = false;
    described(late, Tells::No);
    for (const Bytes &file : files(late))
        proveFile(file, late, late.unpacked(false), 44100);

    // An upper half that comes later is not played, and that is told at the end. One packet with it is nothing.
    for (const uint32_t many : { 1u, 2u }) {
        WholeSong song = make(30, [&](uint32_t packet) { return packet >= 12 && packet < 12 + many ? Change::None : Change::Without; });
        described(song, Tells::No);
        for (const Bytes &file : files(song))
            CHECK_SAME(faultName(lowerOnly(song, file).fault), std::string(many > 1 ? "unsupported" : ""));
    }
}

// It has two channels wherever anybody asks, and says from the opening on that the width of its stereo is not played. That is no fault.
TEST(he_aac_its_second_version_has_two_sides_and_says_what_is_missing)
{
    struct Heard {
        bool narrow;
        Reason ending;
    };
    const auto heard = [](const Bytes &file) {
        Reason reason;
        const auto track = openTrack(file, reason);
        CHECK(track != nullptr);
        const bool atOnce = track->narrow();
        const Bytes got = readOn(*track);
        CHECK_SAME(track->narrow(), atOnce);
        MemoryReader reader(file);
        const std::atomic<bool> goOn { false };
        const auto found = measure(reader, 10, goOn);
        CHECK_SAME(found->narrow, atOnce);
        CHECK_SAME(found->trouble.text, track->ending().text);
        Player player;
        player.track(file, 3);
        player.settle();
        CHECK_SAME(player.state().narrow, atOnce);
        player.send(Kind::Play);
        CHECK(player.run(track->frames()) == got);
        CHECK_SAME(player.state().narrow, atOnce);
        return Heard { atOnce, track->ending() };
    };
    const auto isSecond = [&](const WholeSong &song, const Bytes &file) {
        proveFile(file, song, song.sides(false), 44100);
        const Heard is = heard(file);
        CHECK(is.narrow && !is.ending.failed());
    };
    const auto isPlain = [&](const Bytes &file) {
        const Heard is = heard(file);
        CHECK(!is.narrow && !is.ending.failed());
    };
    WholeSong second(44100, kArrangements[0], 20, 31, { .usual = true, .second = 0 }), plain(44100, kArrangements[0], 20, 31, kPlain);
    for (const Tells tells : { Tells::No, Tells::Behind, Tells::InFront }) // only the packets tell which version it is
        isSecond(second, described(second, tells).lower.mp4());
    isSecond(second, adts(second.lower));
    isPlain(described(plain, Tells::Behind).lower.mp4());
    // The description says it, and is believed: in the packets it may begin later.
    WholeSong pair(44100, kArrangements[1], 20, 31, kPlain);
    for (const uint32_t speakers : { 1u, 2u }) {
        BitWriter behind, front;
        behind.put(2, 5), behind.put(7, 4), behind.put(speakers, 4), behind.put(0, 3), behind.put(0x2B7, 11), behind.put(5, 5), behind.put(1, 1);
        behind.put(4, 4), behind.put(0x548, 11), behind.put(1, 1);
        front.put(29, 5), front.put(7, 4), front.put(speakers, 4), front.put(4, 4), front.put(2, 5), front.put(0, 3);
        for (const BitWriter &description : { behind, front }) {
            WholeSong &song = speakers == 1 ? plain : pair;
            song.lower.description = description.bytes;
            if (speakers == 1) {
                isSecond(song, song.lower.mp4());
                CHECK(song.sides(false) == std::vector<std::vector<double>>(2, song.unpacked(false)[0])); // no places: the middle
            }
            else // there are two sides already, and both are played
                isPlain(song.lower.mp4());
        }
    }
    // One packet that says so may be damaged. It is one that can be read alone, or it would say nothing at all.
    const Told single(second.elements[0][0]);
    SbrReader alone { 44100, 1 };
    CHECK(alone.read(single.in, single.end, single.checked) && alone.spatial());
    described(plain, Tells::No);
    plain.lower.packets[0] = second.lower.packets[0];
    isPlain(plain.lower.mp4());
    // What comes later is told at the end.
    WholeSong later(44100, kArrangements[0], 20, 31, { .usual = true, .second = 9 });
    described(later, Tells::No);
    proveFile(later.lower.mp4(), later, later.unpacked(false), 44100);
    const Heard is = heard(later.lower.mp4());
    CHECK(!is.narrow && is.ending.fault == Fault::Unsupported);
}

// The judge compares its samples with those of FFmpeg, which would make two sides of it.
TEST(he_aac_the_mark_of_two_sides_can_be_crossed_out)
{
    WholeSong song(44100, kArrangements[0], 30, 33, { .usual = true, .second = 0 });
    described(song, Tells::Behind);
    for (const Bytes &file : { song.lower.mp4(), adts(song.lower) }) {
        const Crossed other = crossedOut(file);
        CHECK(other.marks == 30 && other.ends == 30);
        CHECK(other.one.size() == file.size() && other.alike.size() == file.size());
        proveFile(file, song, song.sides(false), 44100);
        proveFile(other.one, song, song.unpacked(false), 44100);
        proveFile(other.alike, song, song.sides(false), 44100);
        // Of EVEN the one channel is the same, and of the words about its two sides only the levels in the lowest bands are others. There each band
        // of the filterbank has one, and the core plays them.
        const Crossed again = crossedOut(other.even);
        CHECK(other.even != other.alike && again.alike == other.even && again.even == other.even);
        proveFile(again.one, song, song.unpacked(false), 44100);
        for (size_t p = 0; p < again.places.size(); ++p) {
            const DrawnPlaces &was = *other.places[p], &now = *again.places[p];
            CHECK(!isCut(now) && was.bands == now.bands && was.most == now.most && was.borders == now.borders && was.iid.size() == now.iid.size());
            for (size_t e = 0; e < was.iid.size(); ++e)
                CHECK(std::equal(was.iid[e].begin() + groupEnds(was.bands).back(), was.iid[e].end(), now.iid[e].begin() + groupEnds(was.bands).back()));
        }
        const Placed is = placedSides(other.even);
        CHECK(is.ours.channels == 2 && is.ours.apart <= is.ours.loudest * 0x1p-24);
    }
    // Where the format cuts nothing, nothing is made even.
    for (const int sudden : { 1, 5 }) {
        WholeSong whole(44100, kArrangements[0], 24, 35, { .usual = true, .second = 0, .sudden = sudden });
        const Crossed other = crossedOut(described(whole, Tells::Behind).lower.mp4());
        CHECK(other.marks == 24 && other.even == other.alike);
    }
    // Some packets have room behind the part, which no encoder leaves: either it was not read as it was meant, or it is told.
    const WholeSong loose(44100, kArrangements[0], 30, 34, { .second = 0 });
    const Crossed some = crossedOut(adts(loose.lower));
    CHECK(some.marks == 30 && some.ends > 0 && some.ends < 30);
}

// What the judge has to know of the two sides of an encoder's file is computed from its packets alone, by the test's own reading of them.
TEST(he_aac_where_the_two_sides_of_a_file_lie_can_be_judged)
{
    for (const int sudden : { -1, 1, 5 }) { // -1: every form of it, else moments a slot long and one level in each lowest band
        const Case what("form " + std::to_string(sudden));
        WholeSong song(44100, kArrangements[0], 24, 35, { .usual = true, .second = 0, .sudden = sudden });
        const Placed is = placedSides(described(song, Tells::Behind).lower.mp4());
        CHECK(is.ours.channels == 2 && is.ours.apart <= is.ours.loudest * 0x1p-24);
        const auto most = [&](const char *name) {
            double all = 0;
            for (const float one : is.sounds.at(name))
                all = larger(all, std::abs(double(one)));
            return all / is.ours.loudest;
        };
        for (const char *misplaced : { "places_one_band_later", "places_one_step_to_the_left", "places_of_the_packet_before", "one_level_of_one_packet_a_step_off" })
            if (!(most(misplaced) > (std::string(misplaced).starts_with("one_level") ? 1e-4 : 1e-3))) // one step of one band may be small
                fail("placed", 0, std::string(misplaced) + " is only " + std::to_string(most(misplaced) * 1e6) + "e-6 of the loudest away");
        CHECK(sudden < 0 ? most("straight") > 1e-3 : most("straight") < 1e-9); // where a level is reached within a slot there is no way to it
    }
    // The format's way is known in the lowest band, too, unless that is cut into pieces.
    for (const bool cut : { false, true }) {
        Slots X(64, std::vector<Number>(64));
        for (size_t n = 0; n < X.size(); ++n)
            X[n][0] = std::polar(1.0, test::kPi / 2 * double(n)); // a tone in the middle of it
        std::vector<DrawnUpper> packets(2);
        for (const int level : { 0, 7 }) {
            DrawnUpper &packet = packets[size_t(level) / 7];
            packet.there = true, packet.places = DrawnPlaces { 20, 7, { 32 }, { std::vector<int>(20, level) }, {}, 0 };
            packet.places->iid[0][0] -= cut && level > 0;
        }
        const auto ours = placed(X, packets, false), its = placed(X, packets, false, Misplaced::No, true);
        double apart = 0, loudest = 0;
        for (size_t i = 0; i < ours[0].size(); ++i)
            apart = larger(apart, std::abs(ours[1][i] - its[1][i])), loudest = larger(loudest, std::abs(ours[1][i]));
        CHECK(cut ? apart == 0 : apart > 1e-2 * loudest);
    }
}

// A damaged upper half costs the upper half of its packet. A damaged packet costs itself and the two that lean on it, and the
// upper half behind them finds back once its levels stand alone.
TEST(he_aac_damage_costs_only_itself)
{
    WholeSong spoiled(44100, kArrangements[1], 40, 41, kPlain, [](uint32_t packet) { return packet % 9 == 7 ? Change::Spoiled : Change::None; });
    described(spoiled, Tells::Behind);
    for (const Bytes &file : { spoiled.lower.mp4(), adts(spoiled.lower) })
        proveFile(file, spoiled, spoiled.unpacked(false), 44100);

    WholeSong song(44100, kArrangements[1], 60, 42, kPlain);
    described(song, Tells::Behind);
    const Bytes file = song.lower.mp4();
    std::vector<Mark> marks = marksOf(song.lower.packed(), file);
    for (size_t i = 0; i < marks.size(); ++i)
        marks[i].frame *= 2, marks[i].lean = i + 3 < marks.size() ? 2 * 2048 : i + 2 < marks.size() ? 2048 : 0;
    const Bytes whole = proveFile(file, song, song.unpacked(false), 44100);
    proveGaps(file, whole, marks, { .gone = false, .first = false, .other = 8 }, 0, { .settle = 14 * 2048, .spare = 1e-6 }); // the header is in the first

    // Small ones, for the search that learns begins with them and tries each thousands of times.
    WholeSong pair(44100, kArrangements[1], 12, 43, { .changing = true, .usual = true }), one(48000, kArrangements[0], 16, 44, kPlain),
        two(44100, kArrangements[0], 12, 45, { .usual = true, .second = 0 });
    survive(described(pair, Tells::Behind).lower.mp4(), 12000);
    survive(adts(one.lower), 12000);
    survive(described(two, Tells::Behind).lower.mp4(), 12000);

    // One far too loud costs itself, the two that lean on it and one more, until the decoder is believed again: not all that a
    // jump goes back.
    const WholeSong loud(44100, kArrangements[1], 60, 42, kPlain, {}, 3e8);
    song.lower.packets[20] = loud.lower.packets[20];
    Reason reason;
    const auto track = openTrack(song.lower.mp4(), reason);
    CHECK(track != nullptr);
    readOn(*track);
    CHECK_SAME(track->gaps().size(), size_t(1));
    CHECK_SAME(track->gaps()[0].frame, int64_t(20 * 2048));
    CHECK_SAME(track->gaps()[0].frames, int64_t(4 * 2048));
}

// The second judge asks it where an encoder's file breaks a fixed limit (judge.py).
TEST(he_aac_a_rounding_is_felt_where_it_arises)
{
    for (const Arrangement *shape : { &kArrangements[0], &kArrangements[1], &kArrangements[5] }) {
        const Case what("with " + std::to_string(shape->parts.size()) + " elements");
        WholeSong song(44100, *shape, 12, 5 + shape->number, { .usual = true });
        const Rounding all = rounding(described(song, Tells::InFront).lower.mp4(), 1);
        CHECK(all.apart <= all.loudest * 0x1p-24); // what a sample is rounded by at the end
        double energy = 0;
        for (const float one : all.off)
            energy += double(one) * one;
        const double mean = std::sqrt(energy / double(all.off.size()));
        CHECK(mean > all.loudest * 0x1p-26 && mean < all.loudest * 0x1p-14); // a filter drawn at random raises it far
    }
    // Loud packets, and then some that are 100 dB softer.
    const auto part = [](uint32_t packets, double level) {
        return WholeSong(44100, kArrangements[0], packets, 5, { .usual = true }, [](uint32_t) { return Change::Without; }, level).lower;
    };
    test::Song song = part(6, 3e3);
    const test::Song soft = part(6, 0.03);
    song.packets.insert(song.packets.end(), soft.packets.begin(), soft.packets.end());
    BitWriter description;
    description.put(5, 5), description.put(7, 4), description.put(1, 4), description.put(4, 4), description.put(2, 5), description.put(0, 3);
    song.description = description.bytes;
    song.sound.insert(song.sound.end(), soft.sound.begin(), soft.sound.end());
    const Rounding found = rounding(song.mp4(), 4);
    const size_t round = found.off.size() / 4;
    const auto felt = [&](size_t from, size_t to) { // frames of the lower half
        double energy = 0;
        for (size_t r = 0; r < 4; ++r)
            for (size_t i = 2 * from + 962; i < 2 * to + 962; ++i)
                energy += double(found.off[r * round + i]) * found.off[r * round + i];
        return 10 * std::log10(energy / double(8 * (to - from)));
    };
    const double loud = felt(5 * 1024, 6 * 1024), behind = felt(6 * 1024 + 400, 6 * 1024 + 800), later = felt(8 * 1024, 11 * 1024);
    CHECK(behind < loud); // under the slope of the last loud block
    CHECK(behind > later + 40);
    CHECK(later < loud - 80);
}

// Songs for FFmpeg to judge (judge_drawn.py), each packed as a file, and beside it, eight times over, how far the formulas are from
// themselves when they are rounded as FFmpeg rounds. Every fifth one says that its upper half does not double the rate. Behind them come
// 18 of HE-AAC v2, in which nothing is told that we would play in another way than the format has it, and then once more the six of those
// that have 34 levels, now with a level of its own for each of the lowest bands. Beside the first song of each kind, and beside each of the last
// six, lie sounds that the judge must refuse.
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
    for (int at = 0; at < count + 24; ++at) {
        const bool lowest = at >= count + 18;
        const int number = lowest ? count + 2 + 3 * (at - count - 18) : at;
        const std::string name = "drawn_" + std::to_string(number) + (lowest ? "_lowest" : "");
        const int sudden = number < count ? -1 : (number - count) % 6;
        const auto rate = uint32_t(kRates[number % 9]);
        const bool halved = number % 5 == 4;
        WholeSong song(rate, kArrangements[sudden < 0 ? size_t(number % 2) : 0], 40, uint64_t(1000 + number),
                       { .changing = number % 3 == 2, .usual = true, .second = sudden < 0 ? INT_MAX : 0, .sudden = sudden, .lowest = lowest });
        if (halved)
            described(song, Tells::InFront, true);
        const Bytes file = halved ? song.lower.mp4() : adts(song.lower);
        write(name + (halved ? ".m4a" : ".aac"), file.data(), file.size());

        const auto formulas = [&](const std::vector<std::vector<double>> &cores, Random *rounding) {
            if (sudden >= 0)
                return placed(raisedBands(cores[0], song.uppers[0], 0, 0, rounding), song.uppers[0], halved);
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
        for (int round = 0; round < 8 && !lowest; ++round) {
            const std::vector<std::vector<double>> rounded = formulas(roundedOff(song.cores, random), &random);
            for (size_t c = 0; c < exact.size(); ++c)
                for (size_t i = 0; i < exact[c].size(); ++i)
                    apart[c].push_back(rounded[c][i] - exact[c][i]);
        }
        if (!lowest)
            writeSound(name + "_rounded", apart);
        if (number == 0) {
            writeSound("noise_one_later", { raised(song.cores[0], song.uppers[0], 0, false, 1) });
            for (DrawnUpper &one : song.uppers[0])
                one.sides[0].EOrig[0][0] *= one.sides[0].ampRes ? 2 : std::sqrt(2.0);
            writeSound("level_one_higher", { raised(song.cores[0], song.uppers[0], 0, false) });
        }
        std::string spoiled = number == 0 ? "\"noise_one_later\", \"level_one_higher\"" : "";
        if (lowest) {
            writeSound(name + "_grouped_otherwise", placed(raisedBands(song.cores[0], song.uppers[0], 0), song.uppers[0], halved, Misplaced::Grouped));
            spoiled = "\"" + name + "_grouped_otherwise\"";
        }
        for (const auto &[fault, what] : { std::pair { Misplaced::Swapped, "sides_swapped" }, { Misplaced::Band, "places_one_band_later" },
                                           { Misplaced::Step, "places_one_step_to_the_left" }, { Misplaced::Late, "places_of_the_packet_before" } })
            if (number == count) {
                writeSound(what, placed(raisedBands(song.cores[0], song.uppers[0], 0), song.uppers[0], halved, fault));
                spoiled += (spoiled.empty() ? "\"" : ", \"") + std::string(what) + "\"";
            }
        all += (all.empty() ? "" : ", ") + ("\"" + name) + (halved ? ".m4a" : ".aac") + "\": {\"rate\": " + std::to_string(halved ? rate / 2 : rate)
            + ", \"channels\": " + std::to_string(exact.size()) + ", \"packet\": " + (halved ? "1024" : "2048")
            + (sudden < 0 ? "" : ", \"not_played\": \"width\"") + (lowest ? ", \"judge\": \"lowest\"" : "")
            + (spoiled.empty() ? "}" : ", \"spoiled\": [" + spoiled + "]}");
    }
    std::printf("{%s}\n", all.c_str());
    return 0;
}
