// srpss_audio_tests --cross-out FILE TO: a file of HE-AAC v2 as one of v1, for the second judge (native/audio/judge.py). FFmpeg makes two
// sides of v2, and the core does not, so their samples cannot be compared. What makes them is a part behind the upper half of each
// packet, with a mark of two bits in front that says what it is. Here every mark becomes one that nobody knows. No length changes and
// nothing else of the sound, and FFmpeg plays one channel, too.
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <iterator>

#include "../src/codecs/aac/aac_channel.h"
#include "../src/codecs/aac/sbr_data.h"
#include "../src/containers/container.h"
#include "sbr_song.h"

using namespace srpss_audio;

namespace test {

namespace {

void turn(Bytes &bytes, uint64_t bit) { bytes[size_t(bit / 8)] ^= uint8_t(0x80 >> (bit % 8)); }

// Reads the packet's upper half, which begins at the bit `from`, and crosses out the mark in it. False: it has none, or no header came
// yet, and then nobody finds it.
bool crossOut(Bytes &packet, uint64_t from, uint64_t end, bool checked, SbrReader &reader)
{
    const auto read = [&](SbrReader &by, const Bytes &bytes) {
        Bits in(bytes.data(), bytes.size());
        in.skip(from);
        return by.read(in, end, checked);
    };
    const SbrReader before = reader;
    const bool there = read(reader, packet);
    CHECK(there || !reader.divided());
    if (!there || !reader.spatial())
        return false;
    // The part is the last thing in it. Seen from the end, the mark is the first 2 without which the reader finds no such part.
    for (uint64_t at = end - 2; at > from; --at) {
        Bits mark(packet.data(), packet.size());
        mark.skip(at);
        if (mark.read(2) != 2)
            continue;
        Bytes other = packet;
        turn(other, at), turn(other, at + 1);
        for (uint32_t i = 0, sum = checked ? checksum(other, from + 10, end) : 0; checked && i < 10; ++i)
            if (((sum >> (9 - i)) ^ (other[size_t((from + i) / 8)] >> (7 - (from + i) % 8))) & 1)
                turn(other, from + i);
        SbrReader again = before;
        if (read(again, other) && !again.spatial()) {
            std::copy(other.begin(), other.end(), packet.begin()); // whoever reads it goes on in the same place
            return true;
        }
    }
    fail("cross out", 0, "the mark is not found");
}

} // namespace

Bytes crossedOut(Bytes file, int &marks)
{
    MemoryReader reader(file);
    Contents contents;
    Reason reason;
    const auto container = openContainer(reader, 0, contents, reason);
    CHECK(container != nullptr);
    CHECK(contents.codec == CodecId::Aac);
    const auto codec = makeCodec(contents.codec);
    CHECK(!codec->open(contents).failed() && !container->measure(*codec, contents).failed());
    CHECK(contents.narrow || contents.format.channels == 1);
    const uint32_t rate = contents.format.rate * (contents.doubled ? 1 : 2);
    const AacBands bands { rate / 2 };
    const bool framed = contents.setup[0] == 1; // each packet has a header in front, with a checksum or without
    SbrReader upper { rate, 1 };
    auto place = file.begin();
    marks = 0;
    for (Packet packet; container->next(packet, reason) == Step::Packet;) {
        Bytes now = packet.data;
        Bits in(now.data(), now.size());
        in.skip(framed ? packet.data[1] & 1 ? 56 : 72 : 0);
        bool there = false;
        for (uint32_t kind; (kind = in.read(3)) != 7;) {
            CHECK(!in.past() && (kind == 0 || kind == 4 || kind == 6));
            if (kind == 0) {
                in.skip(4);
                AacChannel one;
                CHECK(one.read(in, bands, nullptr));
                continue;
            }
            in.skip(kind == 4 ? 4 : 0);
            const bool aligned = kind == 4 && in.read(1);
            uint32_t bytes = in.read(kind == 4 ? 8 : 4);
            bytes += kind == 4 ? bytes == 255 ? in.read(8) : 0 : bytes == 15 ? in.read(8) - 1 : 0;
            if (aligned)
                in.align();
            const uint64_t end = in.at() + uint64_t(bytes) * 8;
            const uint32_t what = kind == 6 && bytes > 0 ? in.peek(4) : 0;
            if (what == 13 || what == 14) {
                there = true;
                marks += crossOut(now, in.at() + 4, end, what == 14, upper);
            }
            in.skip(uint64_t(bytes) * 8);
        }
        if (!there)
            upper.miss();
        const auto found = std::search(place, file.end(), packet.data.begin(), packet.data.end());
        CHECK(found != file.end());
        place = std::copy(now.begin(), now.end(), found);
    }
    return file;
}

int crossOut(const std::string &from, const std::string &to)
{
    std::ifstream in(from, std::ios::binary);
    int marks = 0;
    const Bytes other = crossedOut({ std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() }, marks);
    std::ofstream out(to, std::ios::binary);
    out.write(reinterpret_cast<const char *>(other.data()), std::streamsize(other.size()));
    std::printf("{\"marks\": %d}\n", marks);
    return out.flush() ? 0 : 2;
}

} // namespace test
