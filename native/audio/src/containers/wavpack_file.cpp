// WavPack files: a row of blocks, each with its place in the sound. Files of more than two channels have several blocks for
// the same place; together they are one packet.
#include "container.h"

#include <algorithm>

#include "../base/bytes.h"

namespace srpss_audio {

namespace {

constexpr size_t kHeadBytes = 32;
constexpr uint64_t kMostBlock = 1u << 20;
constexpr uint32_t kInitial = 0x800, kFinal = 0x1000, kDsd = 0x80000000u;

class WavPackFile final : public Container {
public:
    WavPackFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), first_(start), at_(start) { }

    Reason open(Contents &contents) override
    {
        end_ = reader_.size();
        Head head;
        bool good = readHead(first_, head);
        for (; good && !head.frames; good = readHead(first_, head))
            first_ += head.size; // it holds no sound
        if (!good)
            return damaged("The beginning of the file is damaged.");
        if (head.flags & kDsd)
            return unsupported("This file holds one bit sound (DSD), which is not supported yet.");
        origin_ = head.index;
        length_ = head.total >= 0 ? std::max<int64_t>(head.total - origin_, 0) : countFrames();
        Packet packet;
        Reason reason;
        at_ = first_;
        const Step step = next(packet, reason);
        at_ = first_;
        if (step != Step::Packet)
            return reason.failed() ? reason : cutShort();
        contents.codec = CodecId::WavPack;
        contents.setup = std::move(packet.data);
        contents.frames = length_;
        if (partial_)
            contents.missing = cutShort();
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        packet.data.clear();
        const auto broken = [&] {
            reason = reader_.failed() ? cannotRead() : damaged("The file is damaged here.");
            return Step::Failed;
        };
        for (uint32_t blocks = 0; blocks < kMostChannels;) {
            if (at_ >= end_ || end_ - at_ < kHeadBytes || (length_ < 0 && isForeign()))
                return Step::End;
            Head head;
            if (!readHead(at_, head))
                return broken();
            if (head.size > end_ - at_)
                return Step::End; // what is missing shows in the count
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
                packet.runUp = packet.gap = false;
                return Step::Packet;
            }
        }
        return broken();
    }

    Reason seek(int64_t frame) override
    {
        const int64_t wanted = frame + origin_;
        uint64_t low = first_, high = end_;
        Head head;
        while (high - low > 65536) {
            const uint64_t middle = low + (high - low) / 2;
            uint64_t at = middle;
            if (findHead(at, high, head) && head.index <= wanted)
                low = at;
            else
                high = middle;
        }
        for (at_ = low; readHead(at_, head) && (!head.frames || head.index + head.frames <= wanted);)
            at_ += head.size;
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    struct Head {
        uint64_t size = 0; // of the whole block
        int64_t index = 0, total = -1; // -1: the writer did not know it yet
        uint32_t frames = 0, flags = 0;
    };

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

    // A file whose length was not known when it was begun: its last packet tells it. -1: that one was not found.
    int64_t countFrames()
    {
        uint64_t at = end_ - first_ > 2 * kMostBlock ? end_ - 2 * kMostBlock : first_;
        int64_t frames = -1;
        Head head;
        length_ = -1;
        for (; findHead(at, end_, head); at += head.size) {
            partial_ = head.size > end_ - at;
            if (!partial_)
                frames = head.index + head.frames - origin_;
        }
        return frames;
    }

    // Tags stand behind the last block.
    bool isForeign()
    {
        const uint8_t *p = window_.at(at_, 8);
        return p && (std::memcmp(p, "APETAGEX", 8) == 0 || std::memcmp(p, "TAG", 3) == 0);
    }

    Reader &reader_;
    Window window_;
    uint64_t first_, at_, end_ = 0;
    int64_t origin_ = 0, length_ = -1;
    bool partial_ = false; // the last block is cut off, and only it says so
};

} // namespace

std::unique_ptr<Container> makeWavPackFile(Reader &reader, uint64_t start)
{
    return std::make_unique<WavPackFile>(reader, start);
}

} // namespace srpss_audio
