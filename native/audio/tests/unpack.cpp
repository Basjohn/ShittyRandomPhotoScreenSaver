// srpss_audio_tests --unpack FILE --to FILE [--again FILE] [--jumps N] [--part PLACE]: one file for the second judge (native/audio/judge.py).
// The finished sound goes into the second file as the track gives it, and one line of JSON tells what the track says about
// it. Into the third goes the same sound with other noise, where the file has its decoder make some. A song of several parts
// is unpacked part by part: "next" is the place of the one that follows.
#include <cstdio>
#include <fstream>
#include <iterator>

#include "../src/containers/container.h"
#include "support.h"

using namespace srpss_audio;

namespace test {

namespace {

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
    if (!write(to, sound) || (!again.empty() && good && !write(again, otherNoise(file))))
        return 2;
    std::string gaps;
    for (const Gap &gap : track->gaps())
        gaps += (gaps.empty() ? "[" : ", [") + std::to_string(gap.frame) + ", " + std::to_string(gap.frames) + "]";
    std::printf("{\"rate\": %u, \"channels\": %u, \"layout\": %u, \"type\": \"%s\", \"bits\": %u, \"told\": %lld, \"frames\": %lld, "
                "\"gaps\": [%s], \"next\": %llu, \"fault\": \"%s\", \"reason\": \"%s\"}\n",
                format.rate, format.channels, format.layout, kTypes[size_t(format.type)], format.bits, static_cast<long long>(told),
                static_cast<long long>(sound.size() / format.frameBytes()), gaps.c_str(),
                static_cast<unsigned long long>(track->next()), faultName(track->ending().fault), track->ending().text.c_str());
    return 0;
}

} // namespace test
