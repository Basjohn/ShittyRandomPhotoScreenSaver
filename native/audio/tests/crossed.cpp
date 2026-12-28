// srpss_audio_tests --cross-out FILE ONE ALIKE [LATER]: copies of a file of HE-AAC v2 for the second judge (native/audio/judge.py). FFmpeg makes its
// two sides out of three things: how loud each is, how alike they are, and a late copy of the sound that keeps them apart. The core takes
// the first alone, so their samples cannot be compared. In the copy ONE each packet's mark, two bits that say what the part with all that
// is, becomes one that nobody knows, and FFmpeg plays one channel. In the copy ALIKE the part is written anew without the second thing:
// then there is no use for the third, and FFmpeg's sides differ in their loudness only. No length changes, and nothing else of the sound.
// LATER is no copy but the packets from the first one on that says something of two sides, for songs in which that comes late.
#include "crossed.h"

#include <algorithm>
#include <cstdio>
#include <fstream>
#include <iterator>

#include "../src/codecs/aac/aac_channel.h"
#include "../src/codecs/aac/aac_tables.h"
#include "../src/codecs/aac/sbr_data.h"
#include "../src/containers/container.h"

using namespace srpss_audio;

namespace test {

namespace {

void turn(Bytes &bytes, uint64_t bit) { bytes[size_t(bit / 8)] ^= uint8_t(0x80 >> (bit % 8)); }
bool bitAt(const Bytes &bytes, uint64_t bit) { return (bytes[size_t(bit / 8)] >> (7 - bit % 8)) & 1; }

// The upper half of a packet's only channel, by its bits.
struct Upper {
    uint64_t from, end;
    bool checked; // it begins with ten bits that are its checksum

    Bits in(const Bytes &packet) const
    {
        Bits bits(packet.data(), packet.size());
        bits.skip(from);
        return bits;
    }
    void mend(Bytes &packet) const
    {
        const uint32_t sum = checked ? checksum(packet, from + 10, end) : 0;
        for (uint32_t i = 0; checked && i < 10; ++i)
            if (((sum >> (9 - i)) & 1) != bitAt(packet, from + i))
                turn(packet, from + i);
    }
};

// Reads the part that UpperDrawer::drawPlaces() writes, and writes it anew.
class PlacesTaker {
public:
    struct Taken {
        DrawnPlaces places; // `bits`: so many it has
        BitWriter alike;
    };

    Taken take(Bits in)
    {
        static constexpr int kBands[] = { 10, 20, 34 };
        Taken now;
        const uint64_t from = in.at();
        const bool told = in.read(1);
        now.alike.put(told, 1);
        if (told) {
            const int levels = in.read(1) ? int(in.read(3)) : -1;
            likenesses_ = in.read(1) ? int(in.read(3)) : -1, more_ = in.read(1);
            CHECK(levels < 6 && likenesses_ < 6);
            if (levels != levels_)
                before_.assign(34, 0); // what a difference in time is told to where there was nothing
            levels_ = levels, told_ = true;
            now.alike.put(levels >= 0, 1);
            if (levels >= 0)
                now.alike.put(uint64_t(levels), 3);
            now.alike.put(0, 2);
        }
        CHECK(told_);
        Bits again = in;
        const bool free = in.read(1);
        const uint32_t code = in.read(2);
        const int envelopes = free ? int(code) + 1 : (1 << code) / 2;
        for (int e = 0; e < envelopes; ++e)
            now.places.borders.push_back(free ? int(in.read(5)) + 1 : 32 * (e + 1) / envelopes);
        if (levels_ >= 0) {
            now.places.bands = kBands[levels_ % 3], now.places.most = kPlaceMost[levels_ >= 3];
            for (int e = 0; e < envelopes; ++e) {
                const bool inTime = in.read(1);
                for (int b = 0; b < now.places.bands; ++b) {
                    const int beside = inTime ? before_[size_t(b)] : b ? before_[size_t(b) - 1] : 0;
                    before_[size_t(b)] = beside + int(readTree(kPlaceBooks[levels_ >= 3][inTime], in)) - 2 * now.places.most;
                    CHECK(std::abs(before_[size_t(b)]) <= now.places.most);
                }
                now.places.iid.emplace_back(before_.begin(), before_.begin() + now.places.bands);
            }
        }
        while (again.at() < in.at())
            now.alike.put(again.read(1), 1);
        for (int e = 0; likenesses_ >= 0 && e < envelopes; ++e) {
            const SbrFork *const book = kLikenessBooks[in.read(1)];
            for (int b = 0; b < kBands[likenesses_ % 3]; ++b)
                readTree(book, in);
        }
        if (more_) {
            const uint32_t bytes = in.read(4);
            in.skip(uint64_t(bytes + (bytes == 15 ? in.read(8) : 0)) * 8);
        }
        now.places.bits = size_t(in.at() - from);
        return now;
    }

private:
    int levels_ = -1, likenesses_ = -1;
    bool more_ = false, told_ = false;
    std::vector<int> before_; // the last levels
};

class Crosser {
public:
    explicit Crosser(uint32_t rate) : upper_(rate, 1), other_(rate, 1) { }

    // The next packet, which has an upper half. Nothing: there is no mark in it, or no header came yet, and then nobody finds it.
    std::optional<DrawnPlaces> cross(const Bytes &packet, const Upper &where, Bytes &one, Bytes &alike, bool &ends)
    {
        const SbrReader before = upper_;
        const bool there = upper_.read(where.in(packet), where.end, where.checked);
        CHECK(there || !upper_.divided());
        if (!there || !upper_.spatial())
            return {};
        // The part is the last thing in it. Seen from the end, the mark is the first 2 without which the reader finds no such part.
        for (uint64_t at = where.end - 2; at > where.from; --at) {
            if (!bitAt(packet, at) || bitAt(packet, at + 1))
                continue;
            turn(one, at), turn(one, at + 1);
            where.mend(one);
            SbrReader again = before;
            if (again.read(where.in(one), where.end, where.checked) && !again.spatial())
                return write(packet, where, at, alike, ends);
            one = packet;
        }
        fail("cross out", 0, "the mark is not found");
    }
    void miss() { upper_.miss(), other_.miss(), alone_.miss(); }

private:
    // `at`: where the mark is. In front of it stands how many bytes there are from it on, and in front of that number one bit.
    DrawnPlaces write(const Bytes &packet, const Upper &where, uint64_t at, Bytes &alike, bool &ends)
    {
        Bits part(packet.data(), packet.size());
        part.skip(at + 2);
        PlacesTaker::Taken taken = taker_.take(part);
        uint64_t end = 0;
        for (const uint32_t wide : { 4u, 12u }) {
            Bits count(packet.data(), packet.size());
            count.skip(at - wide - 1);
            const bool some = count.read(1);
            uint32_t bytes = count.read(4);
            if (some && (bytes == 15) == (wide == 12)) {
                bytes += wide == 12 ? count.read(8) : 0;
                if (const uint64_t behind = at + uint64_t(bytes) * 8; behind <= where.end && behind + 8 > where.end)
                    end = behind;
            }
        }
        // It ends in the last of these bytes, behind it there is nothing, and with one bit less the core's reader finds no sense in it.
        const uint64_t last = at + 2 + taken.places.bits;
        SbrPlaces is;
        SbrPlacesReader shorter = alone_;
        ends = end > 0 && last <= end && last + 8 > end && !shorter.read(part, last - 1, is) && alone_.read(part, last, is);
        for (uint64_t i = last; i < end; ++i)
            ends = ends && !bitAt(packet, i);

        CHECK(taken.alike.count() <= taken.places.bits);
        for (uint64_t i = 0; i < taken.places.bits; ++i)
            if (bitAt(alike, at + 2 + i) != (i < taken.alike.count() && bitAt(taken.alike.bytes, i)))
                turn(alike, at + 2 + i);
        where.mend(alike);
        CHECK(other_.read(where.in(alike), where.end, where.checked) && other_.spatial());
        const SbrPlaces &was = upper_.places(), &now = other_.places();
        CHECK(was.moments == now.moments && std::equal(was.left[0], was.left[was.moments], now.left[0]));
        return taken.places;
    }

    SbrReader upper_, other_; // of the file, and of ALIKE
    SbrPlacesReader alone_;
    PlacesTaker taker_;
};

// The description of the sound may say it, too: by its kind, or by a mark behind what older players read.
void crossOutDescription(Bytes &file, const std::vector<uint8_t> &setup)
{
    const size_t size = be16(setup.data() + 1);
    Bytes text { uint8_t(size) };
    text.insert(text.end(), setup.begin() + 3, setup.begin() + 3 + ptrdiff_t(size));
    const auto found = std::search(file.begin(), file.end(), text.begin(), text.end());
    CHECK(found != file.end() && std::search(found + 1, file.end(), text.begin(), text.end()) == file.end());
    const auto from = uint64_t(found - file.begin() + 1) * 8;
    Bits in(file.data(), file.size());
    in.skip(from);
    if (in.peek(5) == 29)
        turn(file, from), turn(file, from + 1); // 5, which is version 1
    for (; in.at() + 11 < from + size * 8; in.skip(1)) {
        Bits behind = in;
        if (behind.read(11) == 0x2B7 && behind.read(5) == 5 && behind.read(1)) {
            behind.skip(behind.peek(4) == 15 ? 28 : 4);
            if (behind.read(11) == 0x548 && behind.peek(1))
                return turn(file, behind.at());
        }
    }
}

struct Opened { // a file with one channel in it and an upper half
    MemoryReader reader;
    Contents contents;
    std::unique_ptr<Container> container;
    bool framed; // each packet has a header in front, with a checksum or without

    explicit Opened(const Bytes &file) : reader(file)
    {
        Reason reason;
        container = openContainer(reader, 0, contents, reason);
        CHECK(container != nullptr);
        CHECK(contents.codec == CodecId::Aac);
        const auto codec = makeCodec(contents.codec);
        CHECK(!codec->open(contents).failed() && !container->measure(*codec, contents).failed());
        CHECK(contents.narrow || contents.format.channels == 1);
        framed = contents.setup[0] == 1;
    }
    uint32_t rate() const { return contents.format.rate * (contents.doubled ? 1 : 2); } // that an upper half counts by
    uint32_t head(const Bytes &packet) const { return framed ? packet[1] & 1 ? 7 : 9 : 0; }
};

} // namespace

Crossed crossedOut(const Bytes &file)
{
    Opened from(file);
    const AacBands bands { from.rate() / 2 };
    Crossed all { file, file, {} };
    if (!from.framed)
        crossOutDescription(all.one, from.contents.setup);
    Crosser crosser { from.rate() };
    Reason reason;
    auto place = file.begin();
    for (Packet packet; from.container->next(packet, reason) == Step::Packet;) {
        Bytes one = packet.data, alike = packet.data;
        Bits in(packet.data.data(), packet.data.size());
        in.skip(from.head(packet.data) * 8);
        std::optional<Upper> upper;
        for (uint32_t kind; (kind = in.read(3)) != 7;) {
            CHECK(!in.past() && (kind == 0 || kind == 4 || kind == 6));
            if (kind == 0) {
                in.skip(4);
                AacChannel channel;
                CHECK(channel.read(in, bands, nullptr));
                continue;
            }
            in.skip(kind == 4 ? 4 : 0);
            const bool aligned = kind == 4 && in.read(1);
            uint32_t bytes = in.read(kind == 4 ? 8 : 4);
            bytes += kind == 4 ? bytes == 255 ? in.read(8) : 0 : bytes == 15 ? in.read(8) - 1 : 0;
            if (aligned)
                in.align();
            const uint32_t what = kind == 6 && bytes > 0 ? in.peek(4) : 0;
            if (what == 13 || what == 14)
                upper = Upper { in.at() + 4, in.at() + uint64_t(bytes) * 8, what == 14 };
            in.skip(uint64_t(bytes) * 8);
        }
        bool ends = false;
        all.places.push_back(upper ? crosser.cross(packet.data, *upper, one, alike, ends) : std::optional<DrawnPlaces>());
        if (!upper)
            crosser.miss();
        all.marks += all.places.back().has_value(), all.ends += ends;
        const auto found = std::search(place, file.end(), packet.data.begin(), packet.data.end()); // whoever reads it goes on in the same place
        CHECK(found != file.end());
        std::copy(one.begin(), one.end(), all.one.begin() + (found - file.begin()));
        std::copy(alike.begin(), alike.end(), all.alike.begin() + (found - file.begin()));
        place = found + ptrdiff_t(packet.data.size());
    }
    return all;
}

Bytes fromItsSides(const Bytes &file)
{
    const Crossed all = crossedOut(file);
    const auto first = size_t(std::find_if(all.places.begin(), all.places.end(), [](const auto &one) { return one.has_value(); }) - all.places.begin());
    Opened from(file);
    CHECK(!from.framed);
    BitWriter description; // of one channel, for a header of a frame has no room for a list of speakers
    const auto rate = std::find_if(std::begin(kAacRates), std::end(kAacRates), [&](const AacRate &one) { return one.rate * 2 == from.rate(); });
    CHECK(rate != std::end(kAacRates));
    description.put(2, 5), description.put(uint64_t(rate - kAacRates), 4), description.put(1, 4), description.put(0, 3);
    Song song;
    song.description = description.bytes;
    Reason reason;
    size_t number = 0;
    for (Packet packet; from.container->next(packet, reason) == Step::Packet; ++number)
        if (number >= first)
            song.packets.push_back(packet.data);
    return adts(song);
}

int crossOut(const std::string &from, const std::string &one, const std::string &alike, const std::string &later)
{
    const auto write = [](const std::string &to, const Bytes &bytes) {
        std::ofstream out(to, std::ios::binary);
        out.write(reinterpret_cast<const char *>(bytes.data()), std::streamsize(bytes.size()));
        return bool(out.flush());
    };
    std::ifstream in(from, std::ios::binary);
    const Bytes file { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
    const Crossed all = crossedOut(file);
    const auto first = std::find_if(all.places.begin(), all.places.end(), [](const auto &one) { return one.has_value(); }) - all.places.begin();
    std::printf("{\"packets\": %zu, \"marks\": %d, \"ends\": %d, \"first\": %d}\n", all.places.size(), all.marks, all.ends, int(first));
    return write(one, all.one) && write(alike, all.alike) && (later.empty() || write(later, fromItsSides(file))) ? 0 : 2;
}

} // namespace test
