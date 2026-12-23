// MP3 files: a chain of frames with no beginning, no end and no table. Tags may stand around the chain and, in files that
// were joined, inside it. The first frame often holds no sound but the encoder's notes: how many frames there are and how
// many samples it put in front and behind.
#include "container.h"

#include <algorithm>

#include "mp3_header.h"

namespace srpss_audio {

namespace {

constexpr uint64_t kSearch = 64 * 1024;  // bytes that may stand before the first frame
constexpr int kChain = 4;                // frames in a row that make a file an MP3 file
constexpr int64_t kDecoderDelay = 529;   // samples every layer III decoder is late

class Mp3File final : public Container {
public:
    Mp3File(Reader &reader, uint64_t start) : reader_(reader), window_(reader), next_(start) { }

    Reason open(Contents &contents) override
    {
        const uint64_t begin = next_;
        end_ = reader_.size();
        while (dropLastTag(begin)) { }
        if (!findFirst())
            return unknownFormat();
        const Notes notes = readNotes();
        // The notes are believed when they know the file's exact length. Otherwise every frame is counted once.
        int64_t frames = notes.frames;
        if (!frames || notes.bytes != end_ - first_) {
            while (extend()) { }
            if (reader_.failed())
                return cannotRead();
            const auto found = int64_t(frames_.size());
            cut_ = cut_ || found < frames;
            behind_ = found == frames ? notes.behind : 0;
            frames = found;
        } else {
            behind_ = notes.behind;
        }
        if (frames == 0)
            return damaged("The file has no sound in it.");
        contents.codec = CodecId::Mp3;
        contents.setup.assign(like_, like_ + 4);
        contents.setup.push_back(uint8_t(freeBytes_ >> 8));
        contents.setup.push_back(uint8_t(freeBytes_));
        contents.format = { shape_.rate, shape_.channels, usualLayout(shape_.channels), SampleType::F32, 32, false };
        contents.delay = notes.delay;
        contents.frames = std::max<int64_t>(frames * shape_.samples - contents.delay - behind_, 0);
        if (cut_)
            contents.missing = cutShort();
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        Mp3Frame frame;
        const uint8_t *head = index_ < frames_.size() || extend() ? headAt(frames_[index_], frame) : nullptr;
        if (!head || !take(frames_[index_], frame.bytes, packet)) {
            if (!reader_.failed())
                return Step::End;
            reason = cannotRead();
            return Step::Failed;
        }
        packet.frame = int64_t(index_) * shape_.samples;
        packet.frames = shape_.samples;
        packet.runUp = index_ < target_;
        packet.gap = std::binary_search(gaps_.begin(), gaps_.end(), index_);
        ++index_;
        return Step::Packet;
    }

    // Two frames before the wanted one bring the decoder's filters into their state. Those, too, may lean on packed sound
    // in frames before them, so it starts where all of that is there.
    Reason seek(int64_t frame) override
    {
        target_ = size_t(frame / shape_.samples);
        while (frames_.size() <= target_ && extend()) { }
        index_ = target_ = std::min(target_, frames_.size());
        for (size_t i = target_ > 2 ? target_ - 2 : 0; i <= target_ && i < frames_.size(); ++i) {
            size_t from = i;
            Mp3Frame shape;
            const uint8_t *head = headAt(frames_[i], shape);
            for (int64_t missing = head ? shape.reachesBack(head) : 0; missing > 0 && from > 0;)
                if (headAt(frames_[--from], shape))
                    missing -= shape.bytes - shape.mainAt;
            index_ = std::min(index_, from);
        }
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    struct Notes {
        int64_t frames = 0, delay = 0, behind = 0;
        uint64_t bytes = 0;
    };

    // The header at `at` if it belongs to this stream, with the frame's length filled in.
    const uint8_t *headAt(uint64_t at, Mp3Frame &frame)
    {
        const uint8_t *p = at < end_ ? window_.at(at, kMp3HeadBytes) : nullptr;
        if (!p || !readMp3Frame(p, frame) || !sameMp3Stream(p, like_))
            return nullptr;
        if (frame.free)
            frame.bytes = freeBytes_ + frame.padding;
        return p;
    }

    bool take(uint64_t at, uint32_t bytes, Packet &packet)
    {
        packet.data.resize(bytes);
        return reader_.read(at, packet.data.data(), bytes) == bytes;
    }

    // Whether several frames in a row stand at `at`, or as many as there are up to the file's end.
    bool chainAt(uint64_t at)
    {
        Mp3Frame frame;
        for (int i = 0; i < kChain; ++i, at += frame.bytes) {
            if (at == end_ && i > 0)
                return true;
            if (!headAt(at, frame))
                return false;
            if (at + frame.bytes > end_)
                return i > 0;
        }
        return true;
    }

    bool findFirst()
    {
        const uint64_t limit = std::min(end_, next_ + kSearch);
        for (uint64_t at = next_; at + kMp3HeadBytes <= limit;) {
            const uint8_t *p = window_.at(at, kMp3HeadBytes);
            if (!p)
                return false;
            if (!readMp3Frame(p, shape_)) {
                if (!skipTag(at))
                    ++at;
                continue;
            }
            std::copy(p, p + 4, like_);
            if ((!shape_.free || measureFree(at)) && chainAt(at)) {
                first_ = next_ = at;
                return true;
            }
            ++at;
        }
        return false;
    }

    // Free format says nowhere how long a frame is: it is as long as the way to the next header, and to the one after it.
    bool measureFree(uint64_t at)
    {
        for (uint32_t n = shape_.mainAt + 1; n <= kMostFreeBytes; ++n) {
            freeBytes_ = n;
            Mp3Frame frame;
            const uint64_t second = at + n + shape_.padding;
            if (!headAt(second, frame))
                continue;
            const uint64_t third = second + n + frame.padding;
            if (third == end_ || headAt(third, frame))
                return true;
        }
        return false;
    }

    // What the encoder wrote into the first frame, if it is one of those; the sound then begins with the second.
    Notes readNotes()
    {
        Notes notes;
        Mp3Frame frame;
        const uint8_t *p = headAt(first_, frame);
        const uint32_t size = frame.bytes;
        p = p && first_ + size <= end_ ? window_.at(first_, size) : nullptr;
        if (!p)
            return notes;
        uint32_t at = 4 + frame.mainAt - frame.sideAt; // where the side information would end: a checksum is not counted
        if (at + 8 <= size && (isTag(p + at, "Xing") || isTag(p + at, "Info"))) {
            const uint32_t has = be32(p + at + 4);
            at += 8;
            if ((has & 1) && at + 4 <= size)
                notes.frames = be32(p + at), at += 4;
            if ((has & 2) && at + 4 <= size)
                notes.bytes = be32(p + at), at += 4;
            at += ((has & 4) ? 100 : 0) + ((has & 8) ? 4 : 0);
            if (at + 24 <= size && p[at]) {
                notes.delay = ((p[at + 21] << 4) | (p[at + 22] >> 4)) + kDecoderDelay;
                notes.behind = std::max<int64_t>((((p[at + 22] & 15) << 8) | p[at + 23]) - kDecoderDelay, 0);
            }
        } else if (size >= 36 + 18 && isTag(p + 36, "VBRI")) {
            notes.bytes = be32(p + 36 + 10);
            notes.frames = be32(p + 36 + 14);
        } else {
            return notes;
        }
        next_ = first_ + size;
        return notes;
    }

    // Finds one more frame of the chain. What is not sound is stepped over; if frames go on behind it, that is a gap.
    bool extend()
    {
        bool lost = false;
        for (uint64_t at = next_; at < end_;) {
            Mp3Frame frame;
            const uint8_t *p = headAt(at, frame);
            if (p && (!lost || chainAt(at))) {
                if (at + frame.bytes > end_) {
                    cut_ = true;
                    return false;
                }
                if (lost)
                    gaps_.push_back(frames_.size());
                frames_.push_back(at);
                next_ = at + frame.bytes;
                return true;
            }
            if (skipTag(at))
                continue;
            lost = true;
            ++at;
        }
        next_ = end_;
        return false;
    }

    // Steps over a tag that begins at `at`.
    bool skipTag(uint64_t &at)
    {
        const uint8_t *p = window_.at(at, 32);
        if (!p)
            return false;
        if (std::memcmp(p, "ID3", 3) == 0 && p[3] < 0xFF && !((p[6] | p[7] | p[8] | p[9]) & 0x80)) {
            const uint32_t size = (uint32_t(p[6]) << 21) | (uint32_t(p[7]) << 14) | (uint32_t(p[8]) << 7) | p[9];
            at += 10 + uint64_t(size) + ((p[5] & 0x10) ? 10 : 0);
        } else if (std::memcmp(p, "APETAGEX", 8) == 0) {
            at += 32 + ((le32(p + 20) & 0x20000000u) ? uint64_t(le32(p + 12)) : 0); // a header, or a footer alone
        } else if (std::memcmp(p, "TAG", 3) == 0) {
            at += 128;
        } else {
            return false;
        }
        return true;
    }

    // Takes one tag off the end of the file.
    bool dropLastTag(uint64_t begin)
    {
        const uint64_t left = end_ - std::min(end_, begin);
        uint64_t size = 0;
        const uint8_t *p = left >= 128 ? window_.at(end_ - 128, 3) : nullptr;
        if (p && std::memcmp(p, "TAG", 3) == 0) {
            size = 128;
        } else if ((p = left >= 32 ? window_.at(end_ - 32, 32) : nullptr) && std::memcmp(p, "APETAGEX", 8) == 0) {
            size = uint64_t(le32(p + 12)) + ((le32(p + 20) & 0x80000000u) ? 32 : 0);
        } else if (p && std::memcmp(p + 23, "LYRICS200", 9) == 0) {
            for (int i = 17; i < 23; ++i)
                size = size * 10 + uint64_t(std::clamp(p[i] - '0', 0, 9));
            size += 15;
        }
        if (size == 0 || size > left)
            return false;
        end_ -= size;
        return true;
    }

    Reader &reader_;
    Window window_;
    uint8_t like_[4] = {}; // the first frame's header
    Mp3Frame shape_;
    uint32_t freeBytes_ = 0;
    uint64_t first_ = 0, next_, end_ = 0;
    int64_t behind_ = 0;
    bool cut_ = false;
    std::vector<uint64_t> frames_; // where each frame begins, as far as the chain has been followed
    std::vector<size_t> gaps_;     // the frames before which something was missing
    size_t index_ = 0, target_ = 0;
};

} // namespace

std::unique_ptr<Container> makeMp3File(Reader &reader, uint64_t start) { return std::make_unique<Mp3File>(reader, start); }

} // namespace srpss_audio
