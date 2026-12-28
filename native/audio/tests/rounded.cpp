// srpss_audio_tests --rounded FILE RAW: what roundings make of one encoder's HE-AAC file, for the second judge (native/audio/judge.py).
// Its packets are read by the core's readers, and everything behind them is computed by the format's plain formulas (sbr_song.h), once
// exactly and eight times as a decoder in 32 bit floats would do it. The eight differences go into the second file, one behind the
// other, and one line of JSON tells how far the core's own sound is from the exact one. Each rounding is put in where it arises, for a
// packet beside a much louder one gets what was the loud one's: Docs/Future_Work/ShittyMusicPlayer/07_HE_AAC.md, "How far two decoders
// may be apart".
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <iterator>

#include "../src/codecs/aac/aac_channel.h"
#include "../src/codecs/aac/aac_tables.h"
#include "../src/codecs/aac/filterbank.h"
#include "../src/codecs/aac/sbr_data.h"
#include "../src/containers/container.h"
#include "sbr_song.h"

using namespace srpss_audio;

namespace test {

namespace {

constexpr ptrdiff_t kFilterReach = 12;  // lines that TNS looks back
constexpr ptrdiff_t kBankReach = 320;   // samples of the lower half under the window of one step of the filterbank

// Every number is off by a part of the mean of those that lie around it, no further away than `reach`.
void roundOff(double *numbers, const double *loud, ptrdiff_t count, ptrdiff_t reach, Random &random)
{
    std::vector<double> before(size_t(count) + 1);
    for (ptrdiff_t i = 0; i < count; ++i)
        before[size_t(i) + 1] = before[size_t(i)] + loud[i] * loud[i];
    for (ptrdiff_t i = 0; i < count; ++i) {
        const ptrdiff_t from = std::max<ptrdiff_t>(i - reach, 0), to = std::min(i + reach + 1, count);
        const double energy = (before[size_t(to)] - before[size_t(from)]) / double(to - from);
        numbers[i] += kPathRounding * std::sqrt(std::max(energy, 0.0)) * normal(random);
    }
}

// Both sides of a pair out of what was read, as the standard's formulas have it.
void unmix(AacChannel &left, AacChannel &right, const AacBands &bands, const bool (*mixed)[kAacMostBands], bool all)
{
    right.eachBand(bands, [&](uint32_t group, uint32_t band, uint32_t first, uint32_t last) {
        const uint8_t book = right.books[group][band];
        const bool mix = mixed[group][band];
        for (uint32_t i = first; i < last; ++i) {
            const double l = left.spectrum[i], r = right.spectrum[i];
            if (book >= AacChannel::Against)
                right.spectrum[i] = ((book == AacChannel::With) == (mix && !all) ? -1 : 1) * std::pow(2, -0.25 * right.factors[group][band]) * l;
            else if (mix)
                left.spectrum[i] = l + r, right.spectrum[i] = l - r;
        }
    });
}

// What an element's upper half says, in the formulas' words.
DrawnUpper told(const SbrReader &reader, size_t sides)
{
    DrawnUpper now;
    now.there = true, now.reset = reader.anew(), now.spatial = reader.spatial();
    const SbrHeader &header = reader.header();
    const SbrBands &bands = reader.bands();
    now.header.limiterGains = header.limit, now.header.interpolFreq = header.each, now.header.smoothingMode = header.sharp;
    Division &to = now.division;
    to.kx = int(bands.from), to.M = int(bands.to - bands.from);
    to.fLow.assign(bands.edges[0], bands.edges[0] + bands.levels[0] + 1);
    to.fHigh.assign(bands.edges[1], bands.edges[1] + bands.levels[1] + 1);
    to.fNoise.assign(bands.noiseEdges, bands.noiseEdges + bands.noises + 1);
    to.fLim.assign(bands.limitEdges, bands.limitEdges + bands.limits + 1);
    for (uint32_t i = 0; i < bands.copies; ++i)
        to.patchStart.push_back(bands.copied[i].from), to.patchSubbands.push_back(bands.copied[i].size);
    for (size_t c = 0; c < sides; ++c) {
        const SbrSide &from = reader.side(uint32_t(c));
        CHECK(from.known);
        DrawnSide side;
        side.tE.assign(from.edges, from.edges + from.parts + 1), side.freqRes.assign(from.fine, from.fine + from.parts);
        side.tQ.assign(from.noiseEdges, from.noiseEdges + from.noiseParts + 1), side.lA = from.hit;
        side.invfMode.assign(from.flatten, from.flatten + bands.noises), side.addHarmonic.assign(from.tones, from.tones + bands.levels[1]);
        for (uint32_t l = 0; l < from.parts; ++l)
            side.EOrig.emplace_back(from.levels[l], from.levels[l] + bands.levels[from.fine[l]]);
        for (uint32_t l = 0; l < from.noiseParts; ++l)
            side.QOrig.emplace_back(from.noise[l], from.noise[l] + bands.noises);
        now.sides.push_back(side);
    }
    return now;
}

struct PackedFile { // a file's packets, and how they are packed
    std::vector<Bytes> packets;
    const Arrangement *arrangement = nullptr;
    uint32_t rate = 0; // of the finished sound
    bool halved = false;
};

// The whole coded sound of each channel. `random`: rounded, null: exactly.
std::vector<std::vector<double>> computed(const PackedFile &file, Random *random)
{
    const uint32_t low = file.halved ? file.rate : file.rate / 2;
    const AacBands bands { low };
    const std::vector<Part> &parts = file.arrangement->parts;
    size_t count = 0;
    for (const Part &part : parts)
        count += part.channels.size();
    std::vector<std::vector<double>> cores(count), sound(count);
    std::vector<AacFilterbank> banks(count);
    std::vector<std::vector<DrawnUpper>> uppers(parts.size());
    std::vector<SbrReader> readers;
    for (const Part &part : parts)
        readers.emplace_back(2 * low, uint32_t(part.channels.size()));

    const auto play = [&](AacChannel &one, size_t channel) {
        if (random) { // the filter's own roundings are a rounding of what goes into it, and count beside what comes out of it
            AacChannel shaped = one;
            shaped.shape();
            roundOff(one.spectrum, shaped.spectrum, 1024, kFilterReach, *random);
            for (AacChannel::Filter &filter : one.filters)
                for (double &weight : filter.weights)
                    weight += kPathRounding * weight * normal(*random);
        }
        one.shape();
        const ptrdiff_t block = one.windows.isShort() ? 128 : 1024;
        for (ptrdiff_t at = 0; random && at < 1024; at += block) { // the transform reaches over all lines of a block
            const std::vector<double> lines(one.spectrum + at, one.spectrum + at + block);
            roundOff(one.spectrum + at, lines.data(), block, block, *random);
        }
        double part[1024];
        banks[channel].run(one.spectrum, one.windows.blocks, one.windows.kbd, part);
        cores[channel].insert(cores[channel].end(), part, part + 1024);
    };
    const auto take = [&](Bits &in, AacChannel &one, const AacWindows *shared) {
        CHECK(one.read(in, bands, shared));
        for (const auto &group : one.books)
            CHECK(std::find(std::begin(group), std::end(group), uint8_t(AacChannel::Noise)) == std::end(group)); // every decoder draws its own
        for (double &line : one.spectrum)
            line += random ? kPathRounding * line * normal(*random) : 0;
    };
    for (const Bytes &packet : file.packets) {
        Bits in(packet.data(), packet.size());
        for (std::vector<DrawnUpper> &upper : uppers)
            upper.emplace_back();
        size_t next = 0; // element
        for (uint32_t kind; (kind = in.read(3)) != 7;) {
            CHECK(!in.past());
            if (kind == 6) { // a fill element
                uint32_t bytes = in.read(4);
                bytes += bytes == 15 ? in.read(8) - 1 : 0;
                const uint64_t end = in.at() + uint64_t(bytes) * 8;
                const uint32_t what = bytes > 0 ? in.peek(4) : 0;
                if (next > 0 && (what == 13 || what == 14)) {
                    Bits inside = in;
                    inside.skip(4);
                    CHECK(readers[next - 1].read(inside, end, what == 14));
                    uppers[next - 1].back() = told(readers[next - 1], parts[next - 1].channels.size());
                }
                in.skip(uint64_t(bytes) * 8);
                continue;
            }
            if (kind == 4) { // something that is not sound
                in.skip(4);
                const bool aligned = in.read(1);
                uint32_t bytes = in.read(8);
                bytes += bytes == 255 ? in.read(8) : 0;
                if (aligned)
                    in.align();
                in.skip(uint64_t(bytes) * 8);
                continue;
            }
            CHECK(next < parts.size() && kind == parts[next].kind);
            const std::vector<size_t> &channels = parts[next++].channels;
            in.skip(4);
            AacChannel left, right;
            if (kind == 1) {
                AacWindows windows;
                bool mixed[8][kAacMostBands] = {};
                const bool common = in.read(1);
                uint32_t mode = 0;
                if (common) {
                    CHECK(windows.read(in, bands));
                    mode = in.read(2);
                    for (uint32_t group = 0; group < windows.groups; ++group)
                        for (uint32_t band = 0; band < windows.bands; ++band)
                            mixed[group][band] = mode == 2 || (mode == 1 && in.read(1));
                }
                take(in, left, common ? &windows : nullptr), take(in, right, common ? &windows : nullptr);
                unmix(left, right, bands, mixed, mode == 2);
                play(right, channels[1]);
            } else {
                take(in, left, nullptr);
            }
            play(left, channels[0]);
        }
        CHECK(next == parts.size());
        for (size_t part = 0; part < parts.size(); ++part)
            if (!uppers[part].back().there)
                readers[part].miss();
    }
    for (std::vector<double> &core : cores)
        if (random) {
            const std::vector<double> loud = core;
            roundOff(core.data(), loud.data(), ptrdiff_t(core.size()), kBankReach, *random);
        }
    for (size_t part = 0; part < parts.size(); ++part)
        for (size_t c = 0; c < parts[part].channels.size(); ++c)
            sound[parts[part].channels[c]] = raised(cores[parts[part].channels[c]], uppers[part], c, file.halved, 0, random);
    return sound;
}

} // namespace

Rounding rounding(const Bytes &file, int rounds)
{
    MemoryReader reader(file);
    Contents contents;
    Reason reason;
    const auto container = openContainer(reader, 0, contents, reason);
    CHECK(container != nullptr);
    CHECK(contents.codec == CodecId::Aac);
    const auto codec = makeCodec(contents.codec);
    CHECK(!codec->open(contents).failed() && !container->measure(*codec, contents).failed());
    CHECK(codec->runUp() > 2048); // it has an upper half
    PackedFile packed { {}, nullptr, contents.format.rate, !contents.doubled };
    for (const Arrangement &one : kArrangements)
        if (one.layout == contents.format.layout)
            packed.arrangement = &one;
    CHECK(packed.arrangement != nullptr);
    const bool framed = contents.setup[0] == 1; // each packet has a header in front, with a checksum or without
    Packet packet;
    while (container->next(packet, reason) == Step::Packet)
        packed.packets.emplace_back(packet.data.begin() + (framed ? packet.data[1] & 1 ? 7 : 9 : 0), packet.data.end());

    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    const Bytes ours = readOn(*track);
    const size_t channels = contents.format.channels, count = ours.size() / contents.format.frameBytes(), first = size_t(contents.delay);
    const std::vector<std::vector<double>> exact = computed(packed, nullptr);
    CHECK(first + count <= exact[0].size());
    Rounding found { channels, {}, 0, 0 };
    for (size_t i = 0; i < count * channels; ++i) {
        const double must = exact[i % channels][first + i / channels];
        found.apart = larger(found.apart, std::abs(double(reinterpret_cast<const float *>(ours.data())[i]) - must));
        found.loudest = std::max(found.loudest, std::abs(must));
    }
    Random random(seedOf("rounded"));
    for (int round = 0; round < rounds; ++round) {
        const std::vector<std::vector<double>> other = computed(packed, &random);
        for (size_t i = first; i < first + count; ++i)
            for (size_t c = 0; c < channels; ++c)
                found.off.push_back(float(other[c][i] - exact[c][i]));
    }
    return found;
}

int rounded(const std::string &from, const std::string &to)
{
    std::ifstream in(from, std::ios::binary);
    const Rounding found = rounding({ std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() }, 8);
    std::ofstream out(to, std::ios::binary);
    out.write(reinterpret_cast<const char *>(found.off.data()), std::streamsize(found.off.size() * sizeof(float)));
    std::printf("{\"from the formulas\": %.9g, \"loudest\": %.9g}\n", found.apart, found.loudest);
    return out.flush() ? 0 : 2;
}

} // namespace test
