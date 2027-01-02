// srpss_audio_tests --unpack FILE --to FILE [--again FILE] [--jumps N] [--part PLACE]: one file for the second judge (native/audio/judge.py).
// The finished sound goes into the second file as the track gives it, and one line of JSON tells what the track says about
// it. Into the third goes the same sound with other noise, where the file has its decoder make some. A song of several parts
// is unpacked part by part: "next" is the place of the one that follows. With the first part comes what measure() finds out
// of the whole song. "not_played": what is there and is not played, as Python gets it. "needs": before how many packets the hungriest one of an HE-AAC song must be unpacked, to sound as it does without a jump.
// "turned": what the limiter does to it on a shared device, as if only its samples counted and as it is: percent of its frames,
// decibels at the deepest, milliseconds at the longest. On a device of our own it must come out as it is.
// srpss_audio_tests --tell FILE --to FILE: what the song says of itself, as one line of JSON, and its cover (judge_notes.py).
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iterator>

#include "../src/containers/container.h"
#include "../src/measure.h"
#include "../src/probe.h"
#include "alone.h"

using namespace srpss_audio;

namespace test {

namespace {

const char *notPlayed(bool narrow) { return narrow ? "width" : ""; }

bool write(const std::string &to, const Bytes &sound)
{
    std::ofstream out(to, std::ios::binary);
    out.write(reinterpret_cast<const char *>(sound.data()), std::streamsize(sound.size()));
    return bool(out.flush());
}

// A decoder draws its noise from the packet's place. Here every packet but the first is told another one.
Bytes otherNoise(const Bytes &file)
{
    MemoryReader reader(file);
    Contents contents;
    Reason reason;
    const auto container = openContainer(reader, 0, contents, reason);
    CHECK(container != nullptr);
    const auto codec = makeCodec(contents.codec);
    CHECK(!codec->open(contents).failed() && !container->measure(*codec, contents).failed());
    Bytes all;
    Packet packet;
    Block block;
    while (container->next(packet, reason) == Step::Packet) {
        packet.frame += packet.frame > 0 ? int64_t(1) << 32 : 0;
        CHECK(!codec->decode(packet, block).failed());
        all.insert(all.end(), block.bytes.begin(), block.bytes.begin() + ptrdiff_t(block.frames * contents.format.frameBytes()));
    }
    return slice(all, contents.format.frameBytes(), contents.delay, contents.frames);
}

// -1: where a jump goes back by one packet anyway.
int needs(const Bytes &file)
{
    MemoryReader reader(file);
    Contents contents;
    Reason reason;
    const auto container = openContainer(reader, 0, contents, reason);
    CHECK(container != nullptr);
    const auto codec = makeCodec(contents.codec);
    CHECK(!codec->open(contents).failed() && !container->measure(*codec, contents).failed());
    if (contents.codec != CodecId::Aac || codec->runUp() <= 2048)
        return -1;
    std::vector<Packet> packets;
    std::vector<Bytes> straight;
    Packet packet;
    Block block;
    while (container->next(packet, reason) == Step::Packet) {
        CHECK(!codec->decode(packet, block).failed());
        packets.push_back(packet);
        straight.push_back(block.bytes);
    }
    size_t most = 1;
    for (size_t wanted = 1; wanted < packets.size(); ++wanted)
        for (; most < wanted; ++most) {
            codec->reset();
            for (size_t i = wanted - most; i <= wanted; ++i)
                codec->decode(packets[i], block);
            if (block.frames && block.bytes == straight[wanted])
                break;
        }
    return int(most);
}

std::string measured(const Bytes &file)
{
    MemoryReader reader(file);
    const std::atomic<bool> goOn { false };
    const auto began = std::chrono::steady_clock::now();
    const auto found = measure(reader, 100, goOn);
    const std::chrono::duration<double> took = std::chrono::steady_clock::now() - began;
    char text[200];
    std::snprintf(text, sizeof text, "{\"loudness\": %s, \"peak\": %.9f, \"mixture\": %.9f, \"frames\": %lld, \"not_played\": \"%s\", \"seconds\": %.4f}",
                  found->loudness ? std::to_string(*found->loudness).c_str() : "null", found->peak, found->mixture,
                  static_cast<long long>(found->frames), notPlayed(found->narrow), took.count());
    return text;
}

} // namespace

int unpack(const std::string &from, const std::string &to, const std::string &again, int jumps, uint64_t part)
{
    std::ifstream in(from, std::ios::binary);
    const Bytes file { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
    Reason reason;
    const auto track = openTrack(file, reason, part);
    if (!track) {
        std::printf("{\"fault\": \"%s\", \"reason\": \"%s\"}\n", faultName(reason.fault), reason.text.c_str());
        return 0;
    }
    static constexpr const char *kTypes[] = { "s16", "s32", "f32", "f64" };
    const Format format = track->format();
    const int64_t told = track->frames(); // before anything is unpacked
    const Bytes sound = readOn(*track);
    if (jumps > 0 && part == 0 && track->next() == 0)
        proveJumps(file, sound, jumps);
    const bool good = !track->ending().failed() && track->gaps().empty();
    const int need = jumps > 0 && good && part == 0 ? needs(file) : -1;
    if (!write(to, sound) || (!again.empty() && good && !write(again, otherNoise(file))))
        return 2;
    std::string turned;
    if (good && part == 0 && track->next() == 0 && !sound.empty()) {
        proveOwn(file, sound, format);
        for (const bool samples : { true, false }) {
            const Turned is = turnedDown(sound, format, samples);
            turned += (samples ? "[" : ", [") + shown(is.share, 4) + ", " + shown(is.deepest, 3) + ", " + shown(is.longest) + "]";
        }
    }
    std::string gaps;
    for (const Gap &gap : track->gaps())
        gaps += (gaps.empty() ? "[" : ", [") + std::to_string(gap.frame) + ", " + std::to_string(gap.frames) + "]";
    std::printf("{\"rate\": %u, \"channels\": %u, \"layout\": %u, \"type\": \"%s\", \"bits\": %u, \"told\": %lld, \"frames\": %lld, "
                "\"gaps\": [%s], \"next\": %llu, \"not_played\": \"%s\", \"fault\": \"%s\", \"reason\": \"%s\", \"needs\": %d, \"turned\": [%s], \"measured\": %s}\n",
                format.rate, format.channels, format.layout, kTypes[size_t(format.type)], format.bits, static_cast<long long>(told),
                static_cast<long long>(sound.size() / format.frameBytes()), gaps.c_str(),
                static_cast<unsigned long long>(track->next()), notPlayed(track->narrow()), faultName(track->ending().fault), track->ending().text.c_str(), need, turned.c_str(),
                part ? "null" : measured(file).c_str());
    return 0;
}

int tell(const std::string &from, const std::string &cover)
{
    std::ifstream in(from, std::ios::binary);
    MemoryReader reader(Bytes { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() });
    const std::atomic<bool> stop { false };
    const std::optional<Probed> is = probe(reader, true, stop);
    CHECK(is.has_value());
    const auto list = [](const std::vector<std::string> &names) {
        std::string all;
        for (const std::string &name : names)
            all += (all.empty() ? "" : ", ") + inQuotes(name);
        return "[" + all + "]";
    };
    const SongTexts &say = is->texts;
    if (is->cover && !write(cover, is->cover->bytes))
        return 2;
    const double seconds = is->frames >= 0 && is->format.rate ? double(is->frames) / is->format.rate : -1.0;
    std::printf("{\"title\": %s, \"artists\": %s, \"album\": %s, \"album_artists\": %s, \"genres\": %s, \"composers\": %s, \"comment\": %s, "
                "\"date\": %s, \"year\": %d, \"track\": %d, \"tracks\": %d, \"disc\": %d, \"discs\": %d, \"cover\": %s, \"seconds\": %.6f, \"estimated\": %s, \"fault\": \"%s\", \"reason\": %s}\n",
                inQuotes(say.title).c_str(), list(say.artists).c_str(), inQuotes(say.album).c_str(), list(say.albumArtists).c_str(),
                list(say.genres).c_str(), list(say.composers).c_str(), inQuotes(say.comment).c_str(), inQuotes(say.date).c_str(), say.year, say.track, say.tracks,
                say.disc, say.discs, is->cover ? "true" : "false", seconds, is->guessed ? "true" : "false", faultName(is->trouble.fault), inQuotes(is->trouble.text).c_str());
    return 0;
}

} // namespace test
