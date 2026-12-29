// WavPack files: a row of blocks, each with its place in the sound. Files of more than two channels have several blocks for
// the same place; together they are one packet.
#include "way.h"

#include <algorithm>

#include "../base/bytes.h"

namespace srpss_audio {

namespace {

constexpr size_t kHeadBytes = 32;
constexpr uint64_t kMostBlock = 1u << 20;
constexpr uint32_t kMono = 4, kInitial = 0x800, kFinal = 0x1000, kDsd = 0x80000000u;
constexpr int64_t kFar = kMostLost * 192000; // frames that may be missing between two blocks

class WavPackFile final : public Container {
public:
    WavPackFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), first_(start), at_(start) { }

    Reason open(Contents &contents, TagListener *) override
    {
        end_ = reader_.size();
        Head head;
        bool good = readHead(first_, head);
        for (; good && !head.frames; good = readHead(first_, head))
            first_ += head.size; // it holds no sound
        if (good && (head.flags & kDsd))
            return unsupported("This file holds one bit sound (DSD), which is not supported yet.");
        contents.codec = CodecId::WavPack;
        contents.packed = end_ - std::min(first_, end_);
        Reason reason = damaged("The beginning of the file is damaged.");
        at_ = tried_ = first_;
        if (good) {
            origin_ = head.index;
            contents.frames = length_ = head.total >= 0 ? std::max<int64_t>(head.total - origin_, 0) : countFrames();
            contents.missing = missing_;
            Packet packet;
            good = next(packet, reason) == Step::Packet;
            contents.setup = std::move(packet.data);
            begin(contents.setup);
        }
        return good || another(contents) ? Reason {} : reason;
    }

    // The first packet is damaged, so what its head says of the whole file is not believed either.
    bool another(Contents &contents) override
    {
        Packet packet;
        Reason reason;
        Head head;
        origin_ = 0;
        length_ = -1;
        const bool found = tries_-- > 0 && skip(2 * kMostBlock) && readHead(at_, head) && next(packet, reason) == Step::Packet;
        if (!found)
            return false;
        contents.frames = length_ = head.total >= 0 ? head.total : countFrames();
        contents.missing = missing_;
        contents.setup = std::move(packet.data);
        begin(contents.setup);
        return true;
    }

    Step next(Packet &packet, Reason &reason) override
    {
        packet.data.clear();
        tried_ = at_;
        const auto broken = [&] {
            reason = reader_.failed() ? cannotRead() : damagedHere();
            return Step::Failed;
        };
        for (uint32_t blocks = 0; blocks < kMostChannels;) {
            if (at_ >= end_ || end_ - at_ < kHeadBytes || (length_ < 0 && isForeign(at_)))
                return Step::End;
            Head head;
            if (!readHead(at_, head))
                return broken();
            if (head.size > end_ - at_) { // the file is cut off here, or the size is wrong and more follows
                reason = cutShort();
                return Step::Failed;
            }
            const uint64_t from = at_;
            at_ += head.size;
            if (!head.frames)
                continue;
            if (blocks == 0)
                packet.frame = head.index - origin_, packet.frames = head.frames;
            if (((head.flags & kInitial) != 0) != (blocks == 0) || packet.frame != head.index - origin_
                || packet.frames != head.frames)
                return broken();
            const size_t had = packet.data.size();
            packet.data.resize(had + size_t(head.size));
            if (reader_.read(from, packet.data.data() + had, size_t(head.size)) != head.size)
                return broken();
            ++blocks;
            if (head.flags & kFinal) {
                // Nothing proves a head. One that leaps ahead, and nothing goes on there, may be wrong about its place, and then
                // nobody knows what is heard from there on.
                if (packet.frame > reached_ && !isFollowed(from, head))
                    way_.leave();
                way_.pass({ reached_, tried_ });
                reached_ = std::max(reached_, packet.frame + packet.frames);
                way_.hear(reached_);
                packet.fresh = packet.guessed = false;
                return Step::Packet;
            }
        }
        return broken();
    }

    // Every block says where it belongs. The search begins inside the last packet, because its size may be what is wrong.
    bool skip(uint64_t reach) override
    {
        Head head;
        at_ = tried_ + 1;
        return findHead(at_, std::min(end_, at_ + reach), head);
    }

    Reason seek(int64_t frame) override
    {
        Head head;
        const auto find = [&](Way::Place &place, uint64_t limit) {
            for (; findHead(place.at, limit, head); place.at += head.size)
                if (isFollowed(place.at, head)) {
                    place.reached = head.index - origin_;
                    return true;
                }
            return false;
        };
        const Way::Place from = way_.leads(frame) ? *way_.before(frame) : way_.ahead(frame, end_, most_, find);
        reached_ = from.reached, at_ = from.at;
        // A block after which nothing goes on is not passed: it is cut off, or its size is wrong.
        for (; readHead(at_, head) && isFollowed(at_, head); at_ += head.size) {
            const int64_t ends = head.index - origin_ + head.frames;
            if (head.frames && ends > frame)
                break;
            reached_ = std::max(reached_, head.frames ? ends : 0);
        }
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    struct Head {
        uint64_t size = 0; // of the whole block
        int64_t index = 0, total = -1; // -1: the writer did not know it yet
        uint32_t frames = 0, flags = 0;
    };

    // From the first packet on, which has just been read.
    void begin(const std::vector<uint8_t> &packet)
    {
        most_ = 0;
        for (size_t at = 0; at + kHeadBytes <= packet.size(); at += size_t(le32(packet.data() + at + 4)) + 8) {
            const uint32_t flags = le32(packet.data() + at + 24);
            most_ += (flags & kMono ? 1u : 2u) * ((flags & 3) + 2);
        }
        most_ = std::max<uint64_t>(most_, 1);
        at_ = first_;
        reached_ = 0;
        way_.begin();
        way_.pass({ 0, first_ });
    }

    bool readHead(uint64_t at, Head &head)
    {
        const uint8_t *p = at < end_ ? window_.at(at, kHeadBytes) : nullptr;
        if (!p || !isTag(p, "wvpk"))
            return false;
        const uint32_t size = le32(p + 4), version = le16(p + 8), total = le32(p + 12);
        head.size = uint64_t(size) + 8;
        head.index = int64_t(le32(p + 16)) + (int64_t(p[10]) << 32);
        head.total = total == 0xFFFFFFFFu ? -1 : int64_t(total) + (int64_t(p[11]) << 32) - p[11];
        head.frames = le32(p + 20);
        head.flags = le32(p + 24);
        return size >= kHeadBytes - 8 && size < kMostBlock && !(size & 1) && version >= 0x402 && version <= 0x410
            && head.frames < (3u << 16);
    }

    // Whether the block behind this one goes on where it ends: the head of a damaged one may say anything.
    bool isFollowed(uint64_t at, const Head &head)
    {
        Head next;
        return readHead(at + head.size, next)
            && (!head.frames || !next.frames || next.index == head.index + ((head.flags & kFinal) ? head.frames : 0));
    }

    // The next place in [at, limit) where a packet of this file begins.
    bool findHead(uint64_t &at, uint64_t limit, Head &head)
    {
        for (; at < limit; ++at) {
            const uint8_t *p = window_.at(at, 1);
            if (!p)
                return false;
            if (*p == 'w' && readHead(at, head) && head.frames && (head.flags & kInitial) && head.index >= origin_
                && (length_ < 0 || head.index - origin_ < length_))
                return true;
        }
        return false;
    }

    // A file whose length was not known when it was begun: its last packet tells it. -1: that one was not found. A block is
    // believed if it lies behind the one before it and not too far, or if the next one goes on where it ends.
    int64_t countFrames()
    {
        uint64_t at = end_ - first_ > 2 * kMostBlock ? end_ - 2 * kMostBlock : first_, tail = end_;
        int64_t behind = -1;
        bool cut = false;
        Head head;
        length_ = -1;
        for (; findHead(at, end_, head); at += cut ? 1 : head.size) { // a size too large may only be wrong
            cut = head.size > end_ - at;
            if (cut || (behind >= 0 && (head.index < behind || head.index - behind > kFar) && !isFollowed(at, head)))
                continue;
            behind = head.index + head.frames;
            tail = at + head.size;
        }
        while (readHead(tail, head) && (!head.frames || !(head.flags & kInitial)))
            tail += head.size; // the packet's other channels, and notes
        missing_ = {};
        if (cut || (tail < end_ && end_ - tail < kHeadBytes && !isForeign(tail)))
            missing_ = cutShort();
        else if (tail < end_ && !isForeign(tail))
            missing_ = damaged("The end of the file is damaged.");
        return behind < 0 ? -1 : behind - origin_;
    }

    // Tags stand behind the last block, and sometimes zeros.
    bool isForeign(uint64_t at)
    {
        const auto n = size_t(std::min<uint64_t>(end_ - at, 8));
        const uint8_t *p = window_.at(at, n);
        return p && (!p[0] || std::memcmp(p, "APETAGEX", n) == 0 || std::memcmp(p, "TAG", std::min<size_t>(n, 3)) == 0);
    }

    Reader &reader_;
    Window window_;
    uint64_t first_, at_, end_ = 0;
    uint64_t tried_ = 0; // where the packet handed out last begins
    int64_t origin_ = 0, length_ = -1;
    int64_t reached_ = 0; // how far the sound has come
    uint64_t most_ = 1;   // bytes that a frame can have: as it was before it was packed, and one more for each channel
    Way way_ { kReadThrough }; // a place is where a packet begins
    int tries_ = 8;      // to find a packet that is not damaged for the codec to begin with
    Reason missing_;     // at the end, which only the last blocks of the file can tell
};

} // namespace

std::unique_ptr<Container> makeWavPackFile(Reader &reader, uint64_t start)
{
    return std::make_unique<WavPackFile>(reader, start);
}

} // namespace srpss_audio
