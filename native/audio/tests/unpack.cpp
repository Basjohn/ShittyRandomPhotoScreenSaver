// srpss_audio_tests --unpack FILE --to FILE [--jumps N]: one file for the second judge (native/audio/judge.py). The finished
// sound goes into the second file as the track gives it, and one line of JSON tells what the track says about it.
#include <cstdio>
#include <fstream>
#include <iterator>

#include "support.h"

using namespace srpss_audio;

namespace test {

int unpack(const std::string &from, const std::string &to, int jumps)
{
    std::ifstream in(from, std::ios::binary);
    const Bytes file { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
    Reason reason;
    const auto track = openTrack(file, reason);
    if (!track) {
        std::printf("{\"fault\": \"%s\", \"reason\": \"%s\"}\n", faultName(reason.fault), reason.text.c_str());
        return 0;
    }
    static constexpr const char *kTypes[] = { "s16", "s32", "f32", "f64" };
    const Format format = track->format();
    const int64_t told = track->frames(); // before anything is unpacked
    const Bytes sound = readOn(*track);
    if (jumps > 0)
        proveJumps(file, sound, jumps);
    std::ofstream out(to, std::ios::binary);
    out.write(reinterpret_cast<const char *>(sound.data()), std::streamsize(sound.size()));
    if (!out.flush())
        return 2;
    std::printf("{\"rate\": %u, \"channels\": %u, \"layout\": %u, \"type\": \"%s\", \"bits\": %u, \"told\": %lld, \"frames\": %lld, "
                "\"gaps\": %u, \"fault\": \"%s\", \"reason\": \"%s\"}\n",
                format.rate, format.channels, format.layout, kTypes[size_t(format.type)], format.bits, static_cast<long long>(told),
                static_cast<long long>(sound.size() / format.frameBytes()), unsigned(track->gaps().size()),
                faultName(track->ending().fault), track->ending().text.c_str());
    return 0;
}

} // namespace test
