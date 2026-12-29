// Monkey's Audio files: a description, a table of where each frame begins, the head of the WAV file it was made from, and
// the frames. Frames lie behind each other without a mark between them, so without the table nobody finds one.
//
// The sound is written in words of four bytes, each of them back to front, counted from the first frame on, and a frame may
// begin inside a word. Here they are turned round, so that the codec gets a frame's bytes in the order they were made in.
#include "container.h"

#include <algorithm>
#include <initializer_list>
#include <limits>

#include "../base/bytes.h"
#include "../base/md5.h"
#include "tags.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kOldest = 3930, kNewest = 3990; // every version since 3.99 writes 3990
constexpr uint32_t kMostFrames = 10'000'000;       // in one packet, for the format's own programs too
constexpr uint64_t kMostHeader = 8u << 20;         // of the stored WAV file, looked at for its speakers
constexpr uint64_t kTurn = uint64_t(1) << 32;      // the table's places have 32 bits
constexpr uint64_t kNowhere = std::numeric_limits<uint64_t>::max();
constexpr uint32_t kIs8 = 1, kPeak = 4, kIs24 = 8, kCounted = 16, kNoHeader = 32, kFloat = 4096;
constexpr uint32_t kWhole = 1, kFloating = 3; // numbers, in a WAV file's head

class ApeFile final : public Container {
public:
    ApeFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), table_(reader), start_(start) { }

    Reason open(Contents &contents, TagListener *) override
    {
        const uint8_t *p = window_.at(start_, 6);
        const uint32_t version = p ? le16(p + 4) : 0;
        if (p && version < kOldest)
            return unsupported("This file was made by a Monkey's Audio before version 3.93, which is not supported.");
        if (p && version > kNewest)
            return unsupported("This file was made by a newer Monkey's Audio than the player knows.");
        Head head;
        if (!p || !(version >= 3980 ? readHead(head) : readEarlyHead(version, head)))
            return damaged("The beginning of the file is damaged.");
        if (head.count == 0)
            return damaged("The file was never finished, so nothing in it says what it holds.");
        Format &format = contents.format;
        format = { head.rate, head.channels, 0, head.bits <= 16 ? SampleType::S16 : head.isFloat ? SampleType::F32 : SampleType::S32,
                   head.bits, false };
        if (!format.usable())
            return unsupported("The file's rate or number of channels is not supported.");
        if (head.perPacket == 0 || head.perPacket > kMostFrames || head.last > head.perPacket)
            return damaged("The description of the sound is damaged.");
        const WavHead wav = readWavHead(head.headerAt, head.headerBytes, head.channels);
        format.layout = wav.layout;
        // A packet's checksum knows its numbers and not what they mean. Taken for the other kind they are loud noise.
        if (head.bits == 32 && wav.kind == (head.isFloat ? kWhole : kFloating))
            return saysTwoThings();
        isUnsure_ = head.bits == 32 && wav.kind != (head.isFloat ? kFloating : kWhole);
        head_ = head;

        perPacket_ = head.perPacket, count_ = head.count;
        frames_ = (count_ - 1) * perPacket_ + head.last;
        frameBytes_ = head.channels * (head.bits / 8);
        findSound(head);
        contents.codec = CodecId::Ape;
        contents.setup = { uint8_t(version), uint8_t(version >> 8), uint8_t(head.level), uint8_t(head.level >> 8) };
        contents.frames = frames_;
        contents.longest = std::min(perPacket_, frames_);
        contents.packed = end_ - std::min(first_, end_);
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        packet.data.clear();
        packet.frame = number_ * perPacket_;
        packet.frames = std::min(perPacket_, frames_ - packet.frame);
        packet.fresh = packet.guessed = packet.cut = false;
        if (number_ >= count_ || packet.frames <= 0)
            return Step::End;
        const uint64_t from = placeOf(number_);
        const uint64_t to = isInOrder(number_, from) && isPacket(from) ? endOf(number_, from, packet.frames) : from;
        ++number_;
        if (from < to && fetch(from, to, packet.data)) {
            packet.cut = isCut_ && to == end_;
            return Step::Packet;
        }
        reason = reader_.failed() ? cannotRead() : isCut_ && endsBefore(from) ? cutShort() : damagedHere();
        packet.data.clear();
        return Step::Failed;
    }

    // Without a WAV file's head only one bit says whether numbers of 32 bits are floats. If it is wrong, the file's sum is right with the
    // other one, and with nothing else. It goes over what stands behind the table, and then over the description and the table.
    Reason examine() override
    {
        if (!isUnsure_)
            return {};
        Md5 believed, other;
        if (!addTo({ &believed }, head_.headerAt, head_.headerBytes) || !addTo({ &believed }, head_.soundAt, head_.soundBytes)
            || !addTo({ &believed }, head_.soundAt + head_.soundBytes, head_.tailBytes))
            return {};
        other = believed;
        const uint8_t *p = window_.at(head_.describedAt, 4);
        if (!p)
            return {};
        const uint8_t begins[4] = { p[0], p[1], p[2], p[3] }, turned[4] = { p[0], p[1], p[2], uint8_t(p[3] ^ (kFloat >> 8)) };
        believed.add(begins, 4);
        other.add(turned, 4);
        if (!addTo({ &believed, &other }, head_.describedAt + 4, head_.headerAt - head_.describedAt - 4))
            return {};
        return believed.finish() != head_.sum && other.finish() == head_.sum ? saysTwoThings() : Reason {};
    }

    Reason seek(int64_t frame) override
    {
        number_ = frame / perPacket_;
        return {};
    }

private:
    struct Head {
        uint32_t level = 0, bits = 0, channels = 0, rate = 0;
        uint32_t perPacket = 0, last = 0, count = 0; // frames in a packet and in the last one, and packets
        bool isFloat = false;
        uint64_t headerAt = 0, headerBytes = 0;      // of the WAV file
        uint64_t tableAt = 0, places = 0;
        uint64_t soundAt = 0, soundBytes = 0;        // 0: it does not say
        uint64_t describedAt = 0, tailBytes = 0;     // where this description begins, and what the WAV file has behind its sound
        Md5::Value sum {};                           // of the whole file
    };

    static Reason saysTwoThings() { return unsupported("This file says two things about how its sound is stored."); }

    // Adds so many bytes of the file. False: they are not there, or cannot be read.
    bool addTo(std::initializer_list<Md5 *> sums, uint64_t at, uint64_t bytes)
    {
        if (at > reader_.size() || bytes > reader_.size() - at)
            return false;
        std::vector<uint8_t> piece(size_t(std::min<uint64_t>(bytes, 65536)));
        for (uint64_t done = 0; done < bytes;) {
            const size_t part = size_t(std::min<uint64_t>(bytes - done, piece.size()));
            if (reader_.read(at + done, piece.data(), part) != part)
                return false;
            for (Md5 *const sum : sums)
                sum->add(piece.data(), part);
            done += part;
        }
        return true;
    }

    // What the stored head of a WAV file says of the sound.
    struct WavHead {
        uint32_t layout = 0; // the usual one if it names no speakers
        uint32_t kind = 0;   // of number, as WAV files count them. 0: there is no such head
    };

    // Since 3.98: a list of how long every part is, then what the sound is like.
    bool readHead(Head &head)
    {
        const uint8_t *p = window_.at(start_, 52);
        if (!p)
            return false;
        const uint64_t listBytes = le32(p + 8), headBytes = le32(p + 12), tableBytes = le32(p + 16);
        head.headerBytes = le32(p + 20);
        head.soundBytes = le64(p + 24);
        head.tailBytes = le32(p + 32);
        std::copy_n(p + 36, head.sum.size(), head.sum.begin());
        head.describedAt = start_ + listBytes;
        p = listBytes >= 52 && headBytes >= 24 ? window_.at(start_ + listBytes, 24) : nullptr;
        if (!p)
            return false;
        head.level = le16(p);
        head.perPacket = le32(p + 4), head.last = le32(p + 8), head.count = le32(p + 12);
        head.bits = le16(p + 16), head.channels = le16(p + 18), head.rate = le32(p + 20);
        head.isFloat = head.bits == 32 && (le16(p + 2) & kFloat);
        head.tableAt = start_ + listBytes + headBytes;
        head.places = tableBytes / 4;
        head.headerAt = head.tableAt + tableBytes;
        head.soundAt = head.headerAt + head.headerBytes;
        return head.bits == 8 || head.bits == 16 || head.bits == 24 || head.bits == 32;
    }

    bool readEarlyHead(uint32_t version, Head &head)
    {
        const uint8_t *p = window_.at(start_, 40);
        if (!p)
            return false;
        const uint32_t flags = le16(p + 8);
        head.level = le16(p + 6);
        head.channels = le16(p + 10), head.rate = le32(p + 12);
        head.headerBytes = flags & kNoHeader ? 0 : le32(p + 16);
        head.count = le32(p + 24), head.last = le32(p + 28);
        head.perPacket = version >= 3950 ? 4 * 73728 : 73728;
        head.bits = flags & kIs8 ? 8 : flags & kIs24 ? 24 : 16;
        uint32_t at = 32;
        at += flags & kPeak ? 4 : 0; // the loudest sample
        head.places = head.count;
        if (flags & kCounted)
            head.places = le32(p + at), at += 4;
        head.headerAt = start_ + at;
        head.tableAt = head.headerAt + head.headerBytes;
        head.soundAt = head.tableAt + head.places * 4;
        return true;
    }

    WavHead readWavHead(uint64_t at, uint64_t bytes, uint32_t channels)
    {
        WavHead wav { usualLayout(channels) };
        const uint64_t end = at + std::min(bytes, kMostHeader);
        const uint8_t *p = bytes >= 12 ? window_.at(at, 12) : nullptr;
        if (p && (isTag(p, "RIFF") || isTag(p, "RF64") || isTag(p, "BW64")) && isTag(p + 8, "WAVE"))
            for (at += 12; at + 8 <= end && (p = window_.at(at, 8)) != nullptr;) {
                const uint64_t size = le32(p + 4);
                if (isTag(p, "fmt ")) {
                    p = size >= 16 ? window_.at(at + 8, size >= 40 ? 40 : 16) : nullptr;
                    wav.kind = p ? le16(p) : 0;
                    if (size >= 40 && wav.kind == 0xFFFE)
                        wav = { le32(p + 20), le16(p + 24) };
                    break;
                }
                at += 8 + size + (size & 1);
            }
        return wav;
    }

    // Where the sound begins and ends. What stands behind it but is no tag is left with the last packet, which the codec
    // does not mind: it needs no length to find its end.
    void findSound(const Head &head)
    {
        end_ = reader_.size();
        if (const uint8_t *tag = end_ >= 128 ? window_.at(end_ - 128, 3) : nullptr; tag && std::memcmp(tag, "TAG", 3) == 0)
            end_ -= 128;
        end_ -= std::min(readApeTag(window_, end_, {}), end_);
        tableAt_ = head.tableAt, places_ = head.places;
        first_ = head.soundAt;
        if (!isPacket(first_)) { // by the list of lengths. The table says it too
            const uint8_t *p = places_ ? table_.at(tableAt_, 4) : nullptr;
            const uint64_t listed = first_;
            first_ = p ? start_ + le32(p) : listed;
            if (first_ <= tableAt_ || !isPacket(first_))
                first_ = listed;
        }
        // Behind 4 GB the table begins again from 0. A damaged place is never that much smaller than the one before it.
        if (end_ > start_ + kTurn) {
            uint32_t last = 0;
            for (uint64_t i = 0; i < std::min<uint64_t>(places_, uint64_t(count_)); ++i) {
                const uint8_t *p = table_.at(tableAt_ + 4 * i, 4);
                if (!p)
                    break;
                if (const uint32_t place = le32(p); place != 0 || i == 0) {
                    if (place < last && last - place > kTurn / 2)
                        turns_.push_back(int64_t(i));
                    last = place;
                }
            }
        }
        const uint64_t last = placeOf(count_ - 1);
        const uint64_t most = mostBytes(frames_ - (count_ - 1) * perPacket_);
        if (head.soundBytes) // unless even this is damaged
            isCut_ = head.soundBytes > end_ - std::min(first_, end_) && (last == kNowhere || head.soundBytes - (last - first_) <= most);
        else
            isCut_ = last != kNowhere && endsBefore(last);
    }

    // Where packet number n begins. kNowhere: the table does not say.
    uint64_t placeOf(int64_t n)
    {
        if (n == 0)
            return first_;
        const uint8_t *p = uint64_t(n) < places_ ? table_.at(tableAt_ + 4 * uint64_t(n), 4) : nullptr;
        if (!p)
            return kNowhere;
        const auto turns = uint64_t(std::upper_bound(turns_.begin(), turns_.end(), n) - turns_.begin());
        const uint64_t place = start_ + le32(p) + turns * kTurn;
        return place > first_ ? place : kNowhere;
    }

    // Whether its place stands between its neighbours'. If not, it is another packet's place or none, and would be heard as
    // that packet's sound. Where the neighbours contradict each other, one of them is wrong and not this one.
    bool isInOrder(int64_t n, uint64_t place)
    {
        const uint64_t before = n > 0 ? placeOf(n - 1) : 0, after = n + 1 < count_ ? placeOf(n + 1) : end_;
        return before >= after || (before < place && place < after);
    }

    // Where it ends: at the next one. If that one's place or its first bytes are wrong, at the one after it, so that a
    // damaged packet or a wrong place in the table never costs its neighbour.
    uint64_t endOf(int64_t n, uint64_t from, int64_t frames)
    {
        const uint64_t limit = std::min(end_, from + mostBytes(frames));
        for (int64_t next = n + 1; next <= n + 2 && next < count_; ++next)
            if (const uint64_t place = placeOf(next); place > from && place <= limit && isPacket(place))
                return place;
        return limit;
    }

    // No encoder needs even twice as much as the unpacked sound.
    uint64_t mostBytes(int64_t frames) const { return uint64_t(frames) * frameBytes_ * 4 + 1024; }

    // Whether the sound ends before a packet that begins there, or inside the bytes by which one is known. The sound is
    // filled up to whole words, so a file that breaks off at a packet may still have a few bytes behind its place.
    bool endsBefore(uint64_t place) const { return place >= end_ || end_ - (place - ((place - first_) & 3)) < 12; }

    // Whether a packet can begin here: behind its checksum, and behind the word that may follow, stands a byte that is
    // always 0.
    bool isPacket(uint64_t place)
    {
        if (place < first_ || place >= end_)
            return false;
        const uint64_t skipped = (place - first_) & 3, begin = place - skipped;
        const uint8_t *p = window_.at(begin, 12);
        if (!p)
            return false;
        uint8_t bytes[9] = {};
        for (size_t i = 0; i < sizeof bytes; ++i)
            bytes[i] = p[(size_t(skipped) + i) ^ 3];
        return bytes[0] & 0x80 ? be32(bytes + 4) - 1 < 7 && bytes[8] == 0 : bytes[4] == 0;
    }

    // The bytes [from, to) in the order they were made in; fewer if the file ends before.
    bool fetch(uint64_t from, uint64_t to, std::vector<uint8_t> &out)
    {
        const uint64_t skipped = (from - first_) & 3, begin = from - skipped;
        const uint64_t words = std::min((to - begin + 3) / 4, (reader_.size() - begin) / 4);
        out.resize(size_t(words * 4));
        const size_t got = reader_.read(begin, out.data(), out.size()) / 4 * 4;
        if (got <= skipped || reader_.failed())
            return false;
        for (size_t i = 0; i < got; i += 4) {
            std::swap(out[i], out[i + 3]);
            std::swap(out[i + 1], out[i + 2]);
        }
        out.resize(size_t(std::min<uint64_t>(got, to - begin)));
        out.erase(out.begin(), out.begin() + ptrdiff_t(skipped));
        return true;
    }

    Reader &reader_;
    Window window_, table_;
    uint64_t start_, first_ = 0, end_ = 0; // of the file, and of the sound in it
    uint64_t tableAt_ = 0, places_ = 0;
    std::vector<int64_t> turns_; // the packets that begin behind another 4 GB
    int64_t perPacket_ = 1, count_ = 0, frames_ = 0;
    uint32_t frameBytes_ = 0;    // of the unpacked sound
    bool isCut_ = false;         // the end of the sound is not in the file
    int64_t number_ = 0;         // of the next packet
    Head head_;
    bool isUnsure_ = false;      // nothing but one bit says of what kind its numbers are
};

} // namespace

std::unique_ptr<Container> makeApeFile(Reader &reader, uint64_t start)
{
    return std::make_unique<ApeFile>(reader, start);
}

} // namespace srpss_audio