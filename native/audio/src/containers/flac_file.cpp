// FLAC's own file: metadata blocks, then frames that carry no length. A frame ends where the next one begins, and that is
// only believed when the checksum over everything between is right.
#include "container.h"

#include <bit>
#include <cstdlib>
#include <limits>
#include <string>

#include "flac_header.h"
#include "tags.h"

namespace srpss_audio {

namespace {

class FlacFile final : public Container {
public:
    FlacFile(Reader &reader, uint64_t start, uint64_t part) : reader_(reader), window_(reader), start_(start), part_(part) { }

    Reason open(Contents &contents) override
    {
        end_ = reader_.size();
        while (const uint64_t size = lastTag(window_, start_ + 4, end_))
            end_ -= size;
        std::vector<uint8_t> setup, bytes;
        uint32_t layout = 0;
        LoudnessNotes notes;
        if (part_ && isMark(part_))
            start_ = part_; // a whole file behind the first one, with a description of its own
        const bool inside = part_ && start_ != part_;
        const bool bare = !isMark(start_); // cut out of a stream: its frames say what they are
        firstFrame_ = start_;
        if (bare) {
            if (!findFrame(firstFrame_, std::min(end_, start_ + kSearch), first_, bytes))
                return unknownFormat();
            setup = describeFlac(first_);
            info_ = readFlacInfo(setup.data());
        } else if (Reason reason = readBlocks(setup, layout, notes); reason.failed()) {
            return reason;
        }
        if (inside)
            firstFrame_ = part_;
        at_ = firstFrame_;
        way_ = { { 0, firstFrame_ } };
        // What the frames say counts, not what the description says.
        if (uint64_t at = firstFrame_; !readHead(at, first_) && !findFrame(at, std::min(end_, at + kMostTail), first_, bytes)) {
            if (!info_.usable())
                return damaged("The description of the sound is damaged.");
            first_ = { 0, info_.maxBlock, info_.rate, info_.channels, info_.bits, false, 0 };
        }
        if (first_.samples > kMostSamples)
            return unsupported("The file's blocks are longer than FLAC allows.");
        width_ = first_.bits;
        told_ = info_.frames && !inside ? info_.frames : -1;
        // Sound that was cut out of a longer stream goes on counting where that was.
        if (const int64_t begins = position(first_); inside || bare || begins > kMostLost * int64_t(first_.rate)) {
            origin_ = first_.number;
            told_ = told_ > begins ? told_ - begins : -1;
        }
        findEnd();
        contents = { CodecId::Flac, std::move(setup),
                     flacFormat({ 0, 0, first_.rate, first_.channels, width_, 0 }), 0, frames_, {} };
        if (layout && uint32_t(std::popcount(layout)) == first_.channels)
            contents.format.layout = layout;
        contents.loudness = notes.found();
        contents.next = next_;
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        settle();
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
        if (isWhole(extent) && isOther(frame) && !next_) { // where this sound's end is known, the way there has been seen
            frames_ = endBefore(position(frame), reached_);
            next_ = end_ = at_;
            return Step::End;
        }
        if (extent == Extent::None || isOther(frame)) {
            if (end_ - at_ <= kFlacHeaderBytes)
                return Step::End; // too little for a frame: what is missing shows in the count
            reason = damagedHere();
            return Step::Failed;
        }
        if (isOnWay_ && at_ >= way_.back().at + kReadThrough)
            way_.push_back({ reached_, at_ });
        packet.frame = position(frame);
        packet.frames = frame.samples;
        packet.fresh = packet.guessed = false;
        given_ = packet.frame + packet.frames;
        at_ += packet.data.size();
        lost_ = extent == Extent::Open;
        return Step::Packet;
    }

    void correct(Contents &contents) override
    {
        settle();
        if (!next_ && at_ < end_ && reached_ >= frames_ && isMark(at_)) // as long as this one, or it would have been seen before
            next_ = end_ = at_;
        if (next_)
            contents.frames = frames_, contents.next = next_;
    }

    // Every frame carries its number, so the next one says itself where it belongs. Whether it is whole, the codec will tell;
    // one of another kind has to prove it here.
    bool skip(uint64_t reach) override
    {
        FlacFrame frame;
        std::vector<uint8_t> bytes;
        lost_ = false;
        given_ = 0; // the codec could make nothing of it
        at_ = tried_ + 1;
        for (const uint64_t limit = std::min(end_, at_ + reach); findHead(at_, limit, frame); ++at_)
            if (!isOther(frame) || isWhole(readFrame(at_, frame, bytes)))
                return true;
        return false;
    }

    // Where several frames count to the same place, as in files put together or a piece that is there twice, the first one in
    // the file is heard. A jump keeps to that: where playing on has been, it goes the same way once more.
    Reason seek(int64_t frame) override
    {
        settle();
        lost_ = false;
        given_ = 0;
        isOnWay_ = frame < heard_;
        const Place from = isOnWay_ ? *std::prev(std::upper_bound(way_.begin(), way_.end(), frame, isBefore)) : ahead(frame);
        reached_ = from.reached, at_ = from.at;
        std::vector<uint8_t> bytes;
        for (FlacFrame found; !isOnWay_ && readFrame(at_, found, bytes) == Extent::Whole && !isOther(found);) {
            const int64_t ends = position(found) + int64_t(found.samples);
            if (ends > frame)
                break;
            reader_.anew();
            at_ += bytes.size();
            reached_ = std::max(reached_, ends);
        }
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    static constexpr char kMark[] = "fLaC"; // a file begins with it
    static constexpr size_t kStride = 16384;
    static constexpr uint64_t kSearch = 64 * 1024;       // bytes that may stand before the first frame
    static constexpr uint64_t kMostTail = 4 * 1024 * 1024; // and those in which the last one is looked for
    static constexpr uint32_t kMostSamples = 65535;      // of a frame, by the format's rules

    struct SeekPoint {
        int64_t frame;
        uint64_t offset;
    };
    struct Place {
        int64_t reached; // how far the sound has come, by all that lies in front of `at`
        uint64_t at;
    };
    static bool isBefore(int64_t frame, const Place &place) { return frame < place.reached; }
    enum class Extent : uint8_t {
        Whole,    // it ends where the next frame begins, and its checksum is right
        ToTheEnd, // it is the last one: its checksum is right, or the count says so and something else may follow
        Open,     // no next frame where one must be: the codec gets all it could be, and behind it the way is lost
        None      // no frame begins here
    };
    static bool isWhole(Extent extent) { return extent == Extent::Whole || extent == Extent::ToTheEnd; }

    int64_t position(const FlacFrame &frame) const
    {
        const auto number = int64_t(frame.number - origin_);
        return frame.variable ? number : number * int64_t(first_.samples);
    }

    // Whether this frame's sound is of another kind than the first one's, or wider than any that was seen. It then begins a
    // further part of the song.
    bool isOther(const FlacFrame &frame) const
    {
        return frame.rate != first_.rate || frame.channels != first_.channels || frame.bits > width_;
    }

    // Where this sound ends if another one begins at `begins`: there. But if that one counts anew, it ends where it had come
    // to, or where the description says, for then something is missing.
    int64_t endBefore(int64_t begins, int64_t reached) const { return begins < reached ? std::max(reached, told_) : begins; }

    // What was handed out last is heard, or skip() would have said otherwise.
    void settle()
    {
        reached_ = std::max(reached_, given_);
        if (isOnWay_)
            heard_ = std::max(heard_, reached_);
    }

    // Where to read on from to come to a frame that playing on has not come to yet. The frames' numbers show the way there as
    // long as they rise from one end of the file to the other. Once two of them say that they do not, or that more bytes lie
    // between them than their sound can have, none is a guide: everything behind the known way is gone through.
    Place ahead(int64_t frame)
    {
        const Place known = way_.back();
        Place low = known;
        uint64_t high = end_;
        int64_t above = std::numeric_limits<int64_t>::max(); // where the frame begins that was found at `high`
        std::vector<uint8_t> bytes;
        FlacFrame found;
        const auto rises = [&](uint64_t at) {
            const int64_t more = position(found) - low.reached;
            return more > 0 && position(found) < above
                && (at - low.at) / (uint64_t(first_.channels) * ((width_ + 7) / 8 + 1)) <= uint64_t(more);
        };
        // The file's own seek point shortens the search, but only if the frame it promises is really there.
        SeekPoint best { known.reached, 0 };
        for (const SeekPoint &point : points_)
            if (point.frame <= frame && point.frame > best.frame)
                best = point;
        if (const uint64_t at = firstFrame_ + best.offset; best.offset < high - firstFrame_ && at > low.at
            && isWhole(readFrame(at, found, bytes)) && !isOther(found) && position(found) == best.frame && rises(at))
            low = { best.frame, at };
        while (high - low.at > kReadThrough) {
            const uint64_t middle = low.at + (high - low.at) / 2;
            uint64_t at = middle;
            // Sound of another kind lies behind all of this one, wherever its own count has come to.
            if (!findFrame(at, high, found, bytes) || isOther(found))
                high = middle;
            else if (!rises(at))
                return known;
            else if (position(found) > frame)
                high = middle, above = position(found);
            else
                low = { position(found), at };
        }
        return low;
    }

    bool isMark(uint64_t at)
    {
        const uint8_t *p = window_.at(at, 4);
        return p && std::memcmp(p, kMark, 4) == 0;
    }

    bool readHead(uint64_t at, FlacFrame &frame)
    {
        const auto n = size_t(std::min<uint64_t>(kFlacHeaderBytes, end_ - std::min(at, end_)));
        const uint8_t *p = window_.at(at, n);
        return p && readFlacFrame(p, n, info_, frame);
    }

    // The frame at `at` with all its bytes.
    Extent readFrame(uint64_t at, FlacFrame &frame, std::vector<uint8_t> &bytes)
    {
        size_t limit = size_t(std::min<uint64_t>(end_ - at, kStride));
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
        limit = size_t(std::min<uint64_t>(end_ - at, frame.most()));
        bytes.resize(std::min(bytes.size(), limit));
        uint16_t sum = 0;
        size_t summed = 0;
        for (size_t i = frame.bytes + 2;; ++i) {
            while (i + kFlacHeaderBytes > bytes.size() && bytes.size() < limit)
                if (!more())
                    return Extent::None;
            const void *hit = i < bytes.size() ? std::memchr(bytes.data() + i, 0xFF, bytes.size() - i) : nullptr;
            if (!hit) {
                if (bytes.size() >= limit) {
                    // Behind the last frame another file may begin.
                    const auto mark = std::search(bytes.begin() + frame.bytes, bytes.end(), kMark, kMark + 4);
                    if (const auto n = size_t(mark - bytes.begin()); mark != bytes.end() && crc16(0, bytes.data(), n) == 0) {
                        bytes.resize(n);
                        return Extent::Whole;
                    }
                    const bool isLast = frames_ > 0 && !isOther(frame) && position(frame) + int64_t(frame.samples) >= frames_;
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
            if (readFlacFrame(bytes.data() + i, bytes.size() - i, info_, next)
                && ((next.variable == frame.variable && next.number == frame.number + (frame.variable ? frame.samples : 1))
                    || next.number == 0)) { // or somebody has put another stream behind this one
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
            if (readHead(at, frame))
                return true;
        }
        return false;
    }

    // The first intact frame that begins in [at, limit). A frame of silence has 14 bytes, and looking at it takes 16 KB:
    // each one that is found counts, or a long silence would pass for a search that leads nowhere.
    bool findFrame(uint64_t &at, uint64_t limit, FlacFrame &frame, std::vector<uint8_t> &bytes)
    {
        for (; findHead(at, limit, frame); ++at)
            if (isWhole(readFrame(at, frame, bytes))) {
                reader_.anew();
                return true;
            }
        return false;
    }

    // The blocks in front of the sound. By the rules the description is the first of them, but not in every file.
    Reason readBlocks(std::vector<uint8_t> &setup, uint32_t &layout, LoudnessNotes &notes)
    {
        uint64_t at = start_ + 4, behind = at;
        bool lost = false;
        for (bool last = false; !last && !lost;) {
            const uint8_t *head = window_.at(at, 4);
            if (!head) {
                lost = true;
                break;
            }
            last = (head[0] & 0x80) != 0;
            const uint32_t kind = head[0] & 0x7F, size = be24(head + 1);
            at += 4;
            lost = kind == 127 || at + size > end_;
            if (kind == 0 && size == kFlacInfoBytes && setup.empty()) {
                if (const uint8_t *p = window_.at(at, size)) {
                    setup.assign(p, p + size);
                    info_ = readFlacInfo(p);
                    behind = at + size;
                }
            } else if (kind == 3 && !lost) {
                readSeekTable(at, size);
            } else if (kind == 4 && !lost) {
                layout = readNotes(at, size, notes);
            }
            at += size;
        }
        if (setup.empty())
            return damaged("The description of the sound is missing.");
        // A block that is wrong about its length leads somewhere else. The sound then begins with the first whole frame behind
        // the description.
        FlacFrame frame;
        if (std::vector<uint8_t> bytes; lost || !readHead(at, frame)) {
            uint64_t found = behind;
            if (findFrame(found, lost ? end_ : std::min(at, end_), frame, bytes))
                at = found;
        }
        firstFrame_ = at;
        return {};
    }

    // How long the sound is and what follows it. The last whole frame says it, whatever the description says.
    void findEnd()
    {
        FlacFrame last;
        uint64_t behind = end_;
        if (!findLast(last, behind)) {
            frames_ = told_;
            return;
        }
        const int64_t ends = position(last) + int64_t(last.samples);
        const bool isClean = behind == end_, isAlike = last.rate == first_.rate && last.channels == first_.channels;
        if (isAlike)
            width_ = std::max(width_, last.bits);
        // Where the file is cut off or damaged at its end, only the description may know how much is missing there. A frame
        // that counts to before the first one is not of this sound.
        const int64_t known = isClean && ends > 0 ? ends : told_ >= ends ? told_ : -1;
        const bool isOdd = part_ || !isAlike || position(last) < 0 || (isClean && told_ >= 0 && told_ != ends);
        frames_ = isOdd ? readThrough(known) : known;
    }

    // The last frame that is whole, and where the file goes on behind it.
    bool findLast(FlacFrame &last, uint64_t &behind)
    {
        FlacFrame frame;
        std::vector<uint8_t> bytes;
        for (uint64_t reach = 4 * kStride; firstFrame_ < end_; reach *= 4) {
            uint64_t at = end_ - firstFrame_ > reach ? end_ - reach : firstFrame_;
            const bool isAll = at == firstFrame_;
            bool found = false;
            for (; findFrame(at, end_, frame, bytes); at += bytes.size()) {
                last = frame, found = true;
                behind = at + bytes.size();
            }
            if (found || isAll || reach >= kMostTail)
                return found;
        }
        return false;
    }

    // An odd file is read once from its beginning: only its frames can say where this sound ends and another one begins.
    // Gives this one's frames, `known` if there is no other one.
    int64_t readThrough(int64_t known)
    {
        FlacFrame frame;
        std::vector<uint8_t> bytes;
        int64_t reached = 0;
        uint64_t behind = firstFrame_; // the last whole frame
        for (uint64_t at = firstFrame_; findFrame(at, end_, frame, bytes); at += bytes.size(), behind = at) {
            const int64_t begins = position(frame);
            if (frame.rate != first_.rate || frame.channels != first_.channels || begins < reached) {
                // Another kind of sound, or a count that starts again: somebody has put two files together.
                const bool isFile = isMark(behind);
                next_ = end_ = isFile ? behind : at;
                return isFile ? reached : endBefore(begins, reached);
            }
            width_ = std::max(width_, frame.bits);
            reached = begins + int64_t(frame.samples);
        }
        return known;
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

    // The comments: how loud the song is, and the speakers of an unusual channel set.
    uint32_t readNotes(uint64_t at, uint32_t size, LoudnessNotes &notes)
    {
        static constexpr std::string_view kName = "WAVEFORMATEXTENSIBLE_CHANNEL_MASK=";
        const Look look = [this](uint64_t where, size_t n) { return window_.at(where, n); };
        uint32_t layout = 0;
        eachComment(look, at, at + size, [&layout](std::string_view comment) {
            if (!layout && comment.size() > kName.size() && comment.substr(0, kName.size()) == kName)
                layout = uint32_t(std::strtoul(std::string(comment.substr(kName.size())).c_str(), nullptr, 0));
        });
        readComments(look, at, at + size, notes);
        return layout;
    }

    Reader &reader_;
    Window window_;
    uint64_t start_, part_; // where the file begins, and the part of it that is wanted. 0: the first
    uint64_t end_ = 0, firstFrame_ = 0, at_ = 0;
    uint64_t next_ = 0;  // where the song goes on with sound of another kind. 0: nowhere, as far as that is known
    int64_t reached_ = 0; // how far the sound has come
    int64_t given_ = 0;   // the end of what was handed out last, as long as nobody knows what became of it
    uint64_t tried_ = 0; // where the frame handed out last begins
    std::vector<Place> way_; // the places that playing on from the beginning has come to, one for so many bytes
    int64_t heard_ = 0;      // how far it was heard there
    bool isOnWay_ = true;    // and whether it goes on from there now, and not behind a jump beyond it
    bool lost_ = false; // the last frame handed out had no visible end
    FlacInfo info_;
    FlacFrame first_;    // in a stream that numbers its frames, all but the last are as long as this one
    uint64_t origin_ = 0; // the number the count begins with
    uint32_t width_ = 0; // bits of the widest frame that was seen
    int64_t told_ = -1, frames_ = -1; // how long this sound is, by the description and by its frames. -1: not known
    std::vector<SeekPoint> points_;
};

} // namespace

std::unique_ptr<Container> makeFlacFile(Reader &reader, uint64_t start, uint64_t part)
{
    return std::make_unique<FlacFile>(reader, start, part);
}

} // namespace srpss_audio
