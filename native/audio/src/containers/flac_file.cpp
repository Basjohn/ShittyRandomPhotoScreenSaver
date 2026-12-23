// FLAC's own file: metadata blocks, then frames that carry no length. A frame ends where the next one begins, and that is
// only believed when the checksum over everything between is right.
#include "container.h"

#include <bit>
#include <cstdlib>

#include "flac_header.h"

namespace srpss_audio {

namespace {

class FlacFile final : public Container {
public:
    FlacFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), start_(start) { }

    Reason open(Contents &contents) override
    {
        end_ = reader_.size();
        if (const uint8_t *tag = end_ >= start_ + 128 ? window_.at(end_ - 128, 3) : nullptr;
            tag && std::memcmp(tag, "TAG", 3) == 0)
            end_ -= 128;
        uint64_t at = start_ + 4;
        std::vector<uint8_t> setup;
        uint32_t layout = 0;
        for (bool last = false; !last;) {
            const uint8_t *head = window_.at(at, 4);
            if (!head)
                return damaged("The beginning of the file is damaged.");
            last = (head[0] & 0x80) != 0;
            const uint32_t kind = head[0] & 0x7F, size = be24(head + 1);
            at += 4;
            if (setup.empty()) {
                const uint8_t *p = kind == 0 && size == kFlacInfoBytes ? window_.at(at, size) : nullptr;
                if (!p)
                    return damaged("The beginning of the file is damaged.");
                setup.assign(p, p + size);
                info_ = readFlacInfo(p);
            } else if (kind == 3) {
                readSeekTable(at, size);
            } else if (kind == 4) {
                layout = readLayout(at, size);
            }
            at += size;
        }
        if (!info_.usable())
            return damaged("The description of the sound is damaged.");
        firstFrame_ = at_ = at;
        mostBytes_ = size_t(info_.maxBlock) * info_.channels * ((info_.bits + 7) / 8 + 1) + 1024;
        FlacFrame first;
        const size_t n = size_t(std::min<uint64_t>(kFlacHeaderBytes, end_ > at ? end_ - at : 0));
        const uint8_t *p = window_.at(at, n);
        blockSamples_ = info_.minBlock != info_.maxBlock && p && readFlacFrame(p, n, info_, first) ? first.samples
                                                                                                   : info_.maxBlock;
        contents = { CodecId::Flac, std::move(setup), flacFormat(info_), 0, info_.frames ? info_.frames : -1, {} };
        if (layout && uint32_t(std::popcount(layout)) == info_.channels)
            contents.format.layout = layout;
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        if (lost_) {
            reason = damagedHere();
            return Step::Failed;
        }
        if (at_ >= end_)
            return Step::End;
        tried_ = at_;
        FlacFrame frame;
        const Extent extent = readFrame(at_, frame, packet.data);
        if (reader_.failed()) {
            reason = cannotRead();
            return Step::Failed;
        }
        if (extent == Extent::None) {
            if (end_ - at_ <= kFlacHeaderBytes)
                return Step::End; // too little for a frame: what is missing shows in the count
            reason = damagedHere();
            return Step::Failed;
        }
        packet.frame = position(frame);
        packet.frames = frame.samples;
        packet.fresh = packet.guessed = false;
        at_ += packet.data.size();
        lost_ = extent == Extent::Open;
        return Step::Packet;
    }

    // Every frame carries its number, so the next one says itself where it belongs. Whether it is whole, the codec will tell.
    bool skip(uint64_t reach) override
    {
        FlacFrame frame;
        lost_ = false;
        at_ = tried_ + 1;
        return findHead(at_, std::min(end_, at_ + reach), frame);
    }

    Reason seek(int64_t frame) override
    {
        uint64_t low = firstFrame_, high = end_;
        std::vector<uint8_t> bytes;
        FlacFrame found;
        // The file's own seek point shortens the search, but only if the frame it promises is really there.
        SeekPoint best { 0, 0 };
        for (const SeekPoint &point : points_)
            if (point.frame <= frame && point.frame > best.frame)
                best = point;
        if (const uint64_t at = low + best.offset; best.offset < high - low && best.offset
            && isWhole(readFrame(at, found, bytes)) && position(found) == best.frame)
            low = at;
        while (high - low > 4 * uint64_t(kStride)) {
            const uint64_t middle = low + (high - low) / 2;
            uint64_t at = middle;
            if (!findFrame(at, high, found, bytes) || position(found) > frame)
                high = middle;
            else
                low = at;
        }
        lost_ = false;
        for (at_ = low; readFrame(at_, found, bytes) == Extent::Whole && position(found) + int64_t(found.samples) <= frame;)
            at_ += bytes.size();
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    static constexpr size_t kStride = 16384;

    struct SeekPoint {
        int64_t frame;
        uint64_t offset;
    };
    enum class Extent : uint8_t {
        Whole,    // it ends where the next frame begins, and its checksum is right
        ToTheEnd, // it is the last one: its checksum is right, or the count says so and something else may follow
        Open,     // no next frame where one must be: the codec gets all it could be, and behind it the way is lost
        None      // no frame begins here
    };
    static bool isWhole(Extent extent) { return extent == Extent::Whole || extent == Extent::ToTheEnd; }

    int64_t position(const FlacFrame &frame) const
    {
        return int64_t(frame.variable ? frame.number : frame.number * blockSamples_);
    }

    // The frame at `at` with all its bytes.
    Extent readFrame(uint64_t at, FlacFrame &frame, std::vector<uint8_t> &bytes)
    {
        const size_t limit = size_t(std::min<uint64_t>(end_ - at, mostBytes_));
        bytes.clear();
        const auto more = [&] {
            const size_t had = bytes.size();
            bytes.resize(std::min(limit, had + kStride));
            bytes.resize(had + reader_.read(at + had, bytes.data() + had, bytes.size() - had));
            return bytes.size() > had;
        };
        more();
        if (!readFlacFrame(bytes.data(), bytes.size(), info_, frame))
            return Extent::None;
        uint16_t sum = 0;
        size_t summed = 0;
        for (size_t i = frame.bytes + 2;; ++i) {
            while (i + kFlacHeaderBytes > bytes.size() && bytes.size() < limit)
                if (!more())
                    return Extent::None;
            const void *hit = i < bytes.size() ? std::memchr(bytes.data() + i, 0xFF, bytes.size() - i) : nullptr;
            if (!hit) {
                if (bytes.size() >= limit) {
                    const bool isLast = info_.frames && position(frame) + int64_t(frame.samples) >= info_.frames;
                    return isLast || crc16(sum, bytes.data() + summed, bytes.size() - summed) == 0 ? Extent::ToTheEnd
                                                                                                   : Extent::Open;
                }
                i = bytes.size() - 1;
                continue;
            }
            i = size_t(static_cast<const uint8_t *>(hit) - bytes.data());
            if (i + kFlacHeaderBytes > bytes.size() && bytes.size() < limit) {
                --i;
                continue;
            }
            FlacFrame next;
            if (readFlacFrame(bytes.data() + i, bytes.size() - i, info_, next) && next.variable == frame.variable
                && next.number == frame.number + (frame.variable ? frame.samples : 1)) {
                sum = crc16(sum, bytes.data() + summed, i - summed);
                summed = i;
                if (sum == 0) {
                    bytes.resize(i);
                    return Extent::Whole;
                }
            }
        }
    }

    // The first header of a frame that begins in [at, limit).
    bool findHead(uint64_t &at, uint64_t limit, FlacFrame &frame)
    {
        for (; at < limit; ++at) {
            const uint8_t *p = window_.at(at, 1);
            if (!p)
                return false;
            if (*p != 0xFF)
                continue;
            const size_t n = size_t(std::min<uint64_t>(kFlacHeaderBytes, end_ - at));
            if ((p = window_.at(at, n)) && readFlacFrame(p, n, info_, frame))
                return true;
        }
        return false;
    }

    // The first intact frame that begins in [at, limit).
    bool findFrame(uint64_t &at, uint64_t limit, FlacFrame &frame, std::vector<uint8_t> &bytes)
    {
        for (; findHead(at, limit, frame); ++at)
            if (isWhole(readFrame(at, frame, bytes)))
                return true;
        return false;
    }

    void readSeekTable(uint64_t at, uint32_t size)
    {
        for (uint32_t i = 0; i + 18 <= size; i += 18) {
            const uint8_t *p = window_.at(at + i, 18);
            if (!p || be64(p) > 0xFFFFFFFFFull) // placeholders are all ones
                break;
            points_.push_back({ int64_t(be64(p)), be64(p + 8) });
        }
    }

    // The speakers of an unusual channel set stand in a comment.
    uint32_t readLayout(uint64_t at, uint32_t size)
    {
        static constexpr char kName[] = "WAVEFORMATEXTENSIBLE_CHANNEL_MASK=";
        const uint64_t end = at + size;
        const uint8_t *p = window_.at(at, 4);
        if (!p)
            return 0;
        at += 4 + uint64_t(le32(p)); // the writing program's name
        if (at + 4 > end || !(p = window_.at(at, 4)))
            return 0;
        uint32_t count = le32(p);
        for (at += 4; count && at + 4 <= end && (p = window_.at(at, 4)); --count) {
            const uint32_t length = le32(p);
            at += 4;
            if (length > end - at)
                break;
            if (length > sizeof kName && length < sizeof kName + 12 && (p = window_.at(at, length))
                && std::memcmp(p, kName, sizeof kName - 1) == 0)
                return uint32_t(std::strtoul(
                    std::string(reinterpret_cast<const char *>(p) + sizeof kName - 1, length - sizeof kName + 1).c_str(),
                    nullptr, 0));
            at += length;
        }
        return 0;
    }

    Reader &reader_;
    Window window_;
    uint64_t start_, end_ = 0, firstFrame_ = 0, at_ = 0;
    uint64_t tried_ = 0; // where the frame handed out last begins
    size_t mostBytes_ = 0;
    bool lost_ = false; // the last frame handed out had no visible end
    uint32_t blockSamples_ = 0; // of every frame but the last in a stream that numbers its frames
    FlacInfo info_;
    std::vector<SeekPoint> points_;
};

} // namespace

std::unique_ptr<Container> makeFlacFile(Reader &reader, uint64_t start) { return std::make_unique<FlacFile>(reader, start); }

} // namespace srpss_audio
