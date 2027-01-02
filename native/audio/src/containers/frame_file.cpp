// MP3 files, and AAC in a file of its own: a chain of frames with no beginning, no end and no table. Tags may stand around
// the chain and, in files that were joined, inside it. In MP3 the first frame often holds no sound but the encoder's notes:
// how many frames there are and how many samples it put in front and behind.
#include "container.h"

#include <algorithm>
#include <cmath>
#include <string_view>

#include "frame_header.h"
#include "tags.h"

namespace srpss_audio {

namespace {

constexpr uint64_t kSearch = 64 * 1024;  // bytes that may stand before the first frame
constexpr int kChain = 4;                // frames in a row that make a file one of these
constexpr int kShortChain = 2;           // and where one is expected: right behind a tag or behind damage
constexpr int64_t kDecoderDelay = 529;   // samples every layer III decoder is late
constexpr uint64_t kSample = 64 * 1024;  // bytes of sound at the beginning from which the length of all of it is guessed
constexpr uint64_t kPiece = 32 * 1024;   // and at each further place, if that is not enough
constexpr size_t kWitnesses = 8;         // frames on either side that are asked whether a wrong checksum is damage

class FrameFile final : public Container {
public:
    FrameFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), next_(start) { }

    Reason open(Contents &contents, TagListener *) override
    {
        const uint64_t begin = next_;
        end_ = reader_.size();
        while (const uint64_t size = lastTag(window_, begin, end_))
            end_ -= size;
        if (!findFirst())
            return unknownFormat();
        const Notes notes = readNotes();
        // Without notes to believe, every frame is counted once, or the number is guessed where that will do.
        int64_t frames = notes.frames;
        if (const int64_t guessed = isTrue(notes) ? 0 : contents.mayGuess ? guess(notes) : 0) {
            frames = guessed;
            contents.guessed = true;
            if (!shape_.aac && doubles_ > 1)
                shape_.channels = 2;
        } else if (!isTrue(notes)) {
            settle();
            if (reader_.failed())
                return cannotRead();
            const auto found = int64_t(frames_.size());
            cut_ = cut_ || (found < frames && notes.bytes != end_ - first_);
            behind_ = found == frames ? notes.behind : 0;
            frames = found;
            if (!shape_.aac && doubles_ > 1)
                shape_.channels = 2; // some programs pack both sides as one channel where they are alike
        } else {
            behind_ = notes.behind;
            expected_ = frames;
        }
        if (reader_.failed())
            return cannotRead();
        if (frames == 0)
            return damaged("The file has no sound in it.");
        counted_ = frames;
        if (shape_.aac) {
            describeAac(contents);
        } else {
            contents.codec = CodecId::Mp3;
            contents.setup.assign(like_, like_ + 4);
            contents.setup.push_back(uint8_t(freeBytes_ >> 8));
            contents.setup.push_back(uint8_t(freeBytes_));
        }
        contents.format = { shape_.rate, shape_.channels, usualLayout(shape_.channels), SampleType::F32, 32, false };
        contents.delay = notes.delay;
        contents.loudness = notes.loudness;
        contents.frames = std::max<int64_t>(frames * shape_.samples - contents.delay - behind_, 0);
        if (!expected_ && tail_ > kMuch)
            contents.missing = damaged("The end of the file is damaged.");
        else if (cut_)
            contents.missing = cutShort();
        contents.next = others_;
        contents.packed = end_ - std::min(first_, end_);
        return {};
    }

    // Only the codec knows of AAC what one frame gives, and how far back it has to begin.
    Reason measure(const Codec &codec, Contents &contents) override
    {
        if (!shape_.aac)
            return {};
        runUp_ = codec.runUp();
        if (contents.doubled) {
            shape_.samples *= 2;
            contents.frames = std::max<int64_t>(counted_ * shape_.samples - contents.delay, 0);
        }
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        const size_t wanted = index_;
        while (reaches(index_) && frames_[index_] == kLost)
            ++index_;
        MpegFrame frame;
        const uint8_t *head = index_ < frames_.size() ? headAt(frames_[index_], frame) : nullptr;
        if (!head || !take(frames_[index_], frame.bytes, packet)) {
            if (!reader_.failed() && index_ == wanted)
                return Step::End;
            reason = reader_.failed() ? cannotRead() : damaged("The rest of the file is damaged.");
            return Step::Failed;
        }
        packet.frame = int64_t(index_) * shape_.samples;
        packet.frames = shape_.samples;
        packet.guessed = isBehindHole(index_);
        packet.fresh = packet.guessed || index_ != wanted;
        const bool isWrong = hasSum(packet.data.data(), frame) && !isSumRight(packet.data.data(), frame) && areSumsRightAround(index_);
        packet.spoiled = isWrong ? packedAt(index_, frame) : 0;
        ++index_;
        return Step::Packet;
    }

    bool skip(uint64_t) override { return reaches(index_); }

    void correct(Contents &contents) override
    {
        if (contents.next == others_)
            return;
        contents.next = others_;
        contents.frames = std::max<int64_t>(int64_t(frames_.size()) * shape_.samples - contents.delay, 0);
    }

    // Some frames before the wanted one bring the decoder into its state: in MP3 two. Those, too, may lean on packed sound in
    // frames before them, so it starts where all of that is there.
    Reason seek(int64_t frame) override
    {
        size_t target = size_t(frame / shape_.samples);
        reaches(target);
        index_ = target = std::min(target, frames_.size());
        const size_t back = shape_.aac ? size_t((runUp_ + shape_.samples - 1) / shape_.samples) : 2;
        for (size_t i = target - std::min(target, back); i <= target && i < frames_.size(); ++i) {
            size_t from = i;
            MpegFrame shape;
            const uint8_t *head = headAt(frames_[i], shape);
            for (int64_t missing = head ? shape.reachesBack(head) : 0; missing > 0 && from > 0;)
                if (headAt(frames_[--from], shape))
                    missing -= shape.bytes - packedAt(from, shape);
            index_ = std::min(index_, from);
        }
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    static constexpr uint64_t kLost = ~uint64_t(0); // the place of a frame that is not there any more
    static constexpr uint64_t kMuch = 16384;        // bytes behind the last frame that are more than somebody's note

    // A place that holds no frames where some may have been.
    struct Hole {
        size_t behind; // the frame that follows it
        uint64_t bytes;
        int64_t frames = 0; // that were there
        bool known = false; // as many as that and no others
    };
    struct Notes {
        int64_t frames = 0, delay = 0, behind = 0;
        uint64_t bytes = 0;
        Loudness loudness {};
        bool constant = false; // all frames are as long as each other
    };

    // The bytes of the smallest frame there is.
    uint64_t least() const { return shape_.aac ? 9 : 24; }

    // What the codec needs: the packets have ADTS headers, then the description a file with a list of its packets would
    // have, then the first five packets, because the description does not say everything.
    void describeAac(Contents &contents)
    {
        const uint32_t profile = like_[2] >> 6, rateCode = (like_[2] >> 2) & 15, channels = ((like_[2] & 1u) << 2) | (like_[3] >> 6);
        const uint32_t described = ((profile + 1) << 11) | (rateCode << 7) | (channels << 3);
        contents.codec = CodecId::Aac;
        contents.setup = { 1, 0, 2, uint8_t(described >> 8), uint8_t(described) };
        MpegFrame frame;
        Packet packet;
        uint64_t at = first_;
        for (int i = 0; i < 5 && headAt(at, frame) && take(at, frame.bytes, packet); ++i, at += frame.bytes)
            addPacket(contents.setup, packet.data);
    }

    // The header at `at` if it belongs to this stream, with the frame's length filled in.
    const uint8_t *headAt(uint64_t at, MpegFrame &frame)
    {
        const uint8_t *p = at < end_ ? window_.at(at, kMpegHeadBytes) : nullptr;
        if (!p || !readMpegFrame(p, frame) || !sameMpegStream(p, like_))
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

    static bool hasSum(const uint8_t *head, const MpegFrame &frame) { return !frame.aac && !(head[1] & 1) && frame.bytes >= frame.mainAt; }

    // Some encoders wrote wrong checksums throughout, and some programs change what frames say of their loudness and leave the old
    // ones in place, perhaps in a part of the song only. Such frames are whole. So a wrong one is damage only where it stands
    // among right ones: at least four of the frames nearby, before it and behind it, and three for each that is wrong, too.
    // The first and the last frame may be the work of a program that cut the song, so they play. That is asked of the
    // file alone, so a jump gives the same as playing on. Files with right checksums never come here.
    bool areSumsRightAround(size_t index)
    {
        reaches(index + kWitnesses); // frames that are not there yet
        size_t before = 0, behind = 0, wrong = 0;
        for (size_t i = index - std::min(index, kWitnesses); i <= index + kWitnesses && i < frames_.size(); ++i) {
            MpegFrame frame;
            const uint8_t *p = i == index || frames_[i] == kLost ? nullptr : headAt(frames_[i], frame);
            if (p && hasSum(p, frame) && (p = window_.at(frames_[i], frame.mainAt)))
                ++(!isSumRight(p, frame) ? wrong : i < index ? before : behind);
        }
        return before > 0 && behind > 0 && before + behind >= 4 && before + behind >= 3 * wrong;
    }

    // Where the packed sound of a frame begins. One with a wrong checksum may lie about its channels, on which that depends, so
    // the frame before it is asked.
    uint32_t packedAt(size_t index, const MpegFrame &frame)
    {
        const uint8_t *p = window_.at(frames_[index], frame.mainAt);
        MpegFrame before;
        if (!p || !hasSum(p, frame) || isSumRight(p, frame) || index == 0 || !headAt(frames_[index - 1], before))
            return frame.mainAt;
        return frame.sideAt + before.mainAt - before.sideAt;
    }

    // Whether several frames in a row stand at `at`, or as many as there are up to the file's end.
    bool chainAt(uint64_t at, int frames)
    {
        MpegFrame frame;
        for (int i = 0; i < frames; ++i, at += frame.bytes) {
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
        uint64_t expected = next_;
        for (uint64_t at = next_; at + kMpegHeadBytes <= limit;) {
            const uint8_t *p = window_.at(at, kMpegHeadBytes);
            if (!p)
                return false;
            if (!readMpegFrame(p, shape_)) {
                if (skipTag(at))
                    expected = at;
                else
                    ++at;
                continue;
            }
            std::copy_n(p, kMpegHeadBytes, like_);
            if ((!shape_.free || measureFree(at)) && (chainAt(at, at == expected ? kShortChain : kChain) || hasNotes(at))) {
                first_ = next_ = at;
                return true;
            }
            ++at;
        }
        return false;
    }

    // The encoder's notes are as good a sign as further frames.
    bool hasNotes(uint64_t at)
    {
        first_ = at;
        return readNotes().frames > 0;
    }

    // Free format says nowhere how long a frame is: it is as long as the way to the next header, and to the one after it.
    bool measureFree(uint64_t at)
    {
        for (uint32_t n = shape_.mainAt + 1; n <= kMostFreeBytes; ++n) {
            freeBytes_ = n;
            MpegFrame frame;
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
        MpegFrame frame;
        const uint8_t *p = headAt(first_, frame);
        const uint32_t size = frame.bytes;
        p = p && !frame.aac && first_ + size <= end_ ? window_.at(first_, size) : nullptr;
        if (!p)
            return notes;
        uint32_t at = 4 + frame.mainAt - frame.sideAt; // where the side information would end: a checksum is not counted
        if (at + 8 <= size && (isTag(p + at, "Xing") || isTag(p + at, "Info"))) {
            const uint32_t has = be32(p + at + 4);
            notes.constant = isTag(p + at, "Info");
            at += 8;
            if ((has & 1) && at + 4 <= size)
                notes.frames = be32(p + at), at += 4;
            if ((has & 2) && at + 4 <= size)
                notes.bytes = be32(p + at), at += 4;
            at += ((has & 4) ? 100 : 0) + ((has & 8) ? 4 : 0);
            if (at + 24 <= size && p[at]) {
                notes.delay = ((p[at + 21] << 4) | (p[at + 22] >> 4)) + kDecoderDelay;
                notes.behind = std::max<int64_t>((((p[at + 22] & 15) << 8) | p[at + 23]) - kDecoderDelay, 0);
                readLoudness(p + at, notes.loudness);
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

    // What LAME has measured: the highest sample, and the gain of the song and perhaps of the album in tenths of a dB.
    // From 3.95 on it counts as everybody does; before that from 83 dB. Its older peaks were kept in another way.
    static void readLoudness(const uint8_t *lame, Loudness &loudness)
    {
        if (std::memcmp(lame, "LAME", 4) != 0 || lame[4] < '3' || lame[4] > '9' || lame[5] != '.')
            return;
        int version = (lame[4] - '0') * 1000, digits = 0;
        for (int i = 6; i < 9 && lame[i] >= '0' && lame[i] <= '9'; ++i)
            digits = digits * 10 + (lame[i] - '0');
        version += digits;
        for (int i = 15; i < 19; i += 2) {
            const uint32_t field = be16(lame + i), kind = field >> 13;
            const double gain = ((field & 0x200) ? -0.1 : 0.1) * (field & 0x1FF) + (version < 3095 ? 6.0 : 0.0);
            if (kind == 1 || kind == 2) // 0: nothing was measured
                (kind == 1 ? loudness.track : loudness.album).note(Loudness::Source::Lame, gain);
        }
        if (version >= 3095)
            loudness.track.notePeak(double(be32(lame + 11)) / 8388608.0);
    }

    // Notes are believed when they know the file's exact length and it can hold what they say.
    bool isTrue(const Notes &notes) { return notes.bytes == end_ - first_ && isPossible(notes); }

    // Whether the file of which the notes speak can hold just that many frames: some programs count packets of several frames
    // as one.
    bool isPossible(const Notes &notes)
    {
        if (!notes.frames || notes.bytes <= next_ - first_)
            return false;
        const uint64_t bytes = notes.bytes - (next_ - first_), count = uint64_t(notes.frames);
        uint64_t fewest = least(), most = std::max<uint64_t>(uint64_t(shape_.samples) * 40000 / shape_.rate, freeBytes_) + 1;
        MpegFrame frame;
        if (notes.constant && headAt(next_, frame))
            fewest = frame.bytes - frame.padding, most = fewest + 1;
        return count * fewest <= bytes && bytes <= count * most;
    }

    // How many frames there are. Notes that only the end of the file does not agree with still know how long a frame is on the
    // average. Else the first 64 KB tell it, and the middle: if all frames are as long as each other there and here, the rate is
    // constant, and that is right to a frame or two. If not, a song that begins softly would look many times as long as it is, so
    // four more places are looked at. All of them are counted from the first frame on: another tag in front of the same sound
    // leads to the same number. 0: so small a file, and one in which the chain breaks so early, is better read through.
    int64_t guess(const Notes &notes)
    {
        const uint64_t from = next_;
        if (end_ - std::min(from, end_) <= kSample)
            return 0;
        if (isPossible(notes))
            return std::llround(double(notes.frames) * double(end_ - from) / double(notes.bytes - (from - first_)));
        while (next_ < from + kSample)
            if (!extend())
                return 0;
        if (!holes_.empty() || bytes_ == 0)
            return 0;
        const uint64_t rest = end_ - next_;
        double sum = 0.0; // of the frames for each byte
        int places = 0;
        for (const uint64_t tenth : { 5u, 1u, 3u, 7u, 9u }) {
            const double there = densityAt(std::max(next_ + rest / 10 * tenth, next_ + kPiece / 2) - kPiece / 2);
            sum += there;
            places += there > 0.0;
            if (tenth == 5 && there > 0.0 && longest_ - shortest_ <= 1)
                break;
        }
        if (places == 0 || longest_ - shortest_ <= 1)
            return std::llround(double(end_ - from) * double(count_) / double(bytes_));
        return std::llround(double(count_) + double(rest) * sum / places);
    }

    // How many frames there are for each byte behind `at`, by those that lie in one piece. Their lengths count among the known
    // ones. 0: no four of them stand there in a row.
    double densityAt(uint64_t at)
    {
        std::vector<uint8_t> piece(size_t(std::min(kPiece, end_ - std::min(at, end_))));
        piece.resize(reader_.read(at, piece.data(), piece.size()));
        for (size_t begin = 0; begin + kMpegHeadBytes <= piece.size(); ++begin) {
            size_t place = begin;
            uint32_t count = 0, shortest = shortest_, longest = longest_;
            for (MpegFrame frame; place + kMpegHeadBytes <= piece.size(); ++count) {
                const uint8_t *const head = piece.data() + place;
                if (!readMpegFrame(head, frame) || !sameMpegStream(head, like_))
                    break;
                const uint32_t bytes = frame.free ? freeBytes_ + frame.padding : frame.bytes;
                shortest = std::min(shortest, bytes), longest = std::max(longest, bytes);
                place += bytes;
            }
            if (count < uint32_t(kChain))
                continue;
            shortest_ = shortest, longest_ = longest;
            return double(count) / double(place - begin);
        }
        return 0.0;
    }

    // Whether there is a frame of this number, found or lost. The first hole in a file that has not been read through is the
    // time to do that.
    bool reaches(size_t index)
    {
        while (frames_.size() <= index && extend()) { }
        if (expected_ && !settled_ && (!holes_.empty() || tail_))
            settle();
        return index < frames_.size();
    }

    // Finds one more frame of the chain. What is no frame is stepped over.
    bool extend()
    {
        bool lost = false;
        uint64_t begins = 0;
        for (uint64_t at = next_; at < end_;) {
            MpegFrame frame;
            if (headAt(at, frame) && (lost ? chainAt(at, kShortChain) : !isOdd(at, frame))) {
                if (at + frame.bytes > end_) {
                    cut_ = true;
                    return false;
                }
                if (lost && at - begins >= least())
                    holes_.push_back({ frames_.size(), at - begins });
                shortest_ = std::min(shortest_, frame.bytes), longest_ = std::max(longest_, frame.bytes);
                bytes_ += frame.bytes, ++count_, doubles_ += frame.channels == 2;
                frames_.push_back(at);
                next_ = at + frame.bytes;
                tail_ = 0;
                return true;
            }
            if (skipTag(at))
                continue;
            if (isOther(at)) {
                others_ = end_ = at;
                break;
            }
            if (!lost && endsInHeader(at)) {
                cut_ = true;
                return false;
            }
            if (!lost)
                lost = true, begins = at;
            const uint8_t *p = window_.at(at, 1);
            if (!p)
                return false; // the file cannot be read any more, so the rest of it is not searched
            ++at;
            tail_ += *p != 0; // rows of zeros are nobody's sound
        }
        next_ = end_;
        return false;
    }

    // Whether frames of another kind begin here, of another rate for instance: several in a row, or as many as there are.
    bool isOther(uint64_t at)
    {
        uint8_t like[kMpegHeadBytes];
        MpegFrame frame;
        for (int i = 0; i < kChain; ++i, at += frame.bytes) {
            if (at == end_ && i > 1)
                return true;
            const uint8_t *p = at < end_ ? window_.at(at, kMpegHeadBytes) : nullptr;
            if (!p || !readMpegFrame(p, frame) || frame.free || sameMpegStream(p, i ? like : like_) != (i > 0))
                return false;
            std::copy_n(p, kMpegHeadBytes, like);
        }
        return true;
    }

    // Whether the file is over before the next frame's header is.
    bool endsInHeader(uint64_t at)
    {
        const auto left = size_t(std::min<uint64_t>(end_ - at, kMpegHeadBytes));
        const uint8_t *p = left < kMpegHeadBytes ? window_.at(at, left) : nullptr;
        return p && std::equal(p, p + std::min<size_t>(left, 2), like_);
    }

    // A constant rate makes all frames as long as each other, give or take one byte.
    bool isConstant() const { return count_ > 8 && longest_ - shortest_ <= 1; }

    // A header that has become another one: its frame would be of another length, and nothing follows where it would end.
    bool isOdd(uint64_t at, const MpegFrame &frame)
    {
        MpegFrame next;
        const bool usual = !isConstant() || (frame.bytes + 1 >= longest_ && frame.bytes <= shortest_ + 1);
        uint64_t behind = at + frame.bytes;
        return !usual && behind < end_ && !headAt(behind, next) && !skipTag(behind);
    }

    // Reads the whole chain and finds out how many frames each hole held, so that all others keep their places.
    void settle()
    {
        settled_ = true;
        while (extend()) { }
        if (expected_ && tail_)
            holes_.push_back({ frames_.size(), tail_ });
        const auto many = int64_t(holes_.size()), missing = expected_ - int64_t(frames_.size());
        uint64_t bytes = 0, passed = 0;
        int64_t found = 0, given = 0;
        bool all = true;
        // At a constant rate a hole's size says it.
        for (Hole &hole : holes_) {
            bytes += hole.bytes;
            if (isConstant()) {
                const double each = double(bytes_) / double(count_);
                const int64_t frames = std::llround(double(hole.bytes) / each);
                hole.known = std::abs(double(hole.bytes) - double(frames) * each) <= double(frames) + 1;
                hole.frames = hole.known ? frames : 0;
            }
            found += hole.frames;
            all = all && hole.known;
        }
        // The encoder's notes say how many are missing together. Where each of them was is certain only if there is one hole
        // or one frame for every hole; otherwise larger holes get more.
        if (expected_ && missing >= 0 && uint64_t(missing) * least() <= bytes + kMuch && !(all && found == missing))
            for (Hole &hole : holes_) {
                const int64_t each = missing >= many ? 1 : 0;
                passed += hole.bytes;
                const int64_t due = std::llround(double(missing - each * many) * double(passed) / double(bytes));
                hole.frames = each + due - given;
                hole.known = many == 1 || missing == many || missing == 0;
                given = due;
            }
        std::vector<uint64_t> frames;
        size_t from = 0;
        for (Hole &hole : holes_) {
            frames.insert(frames.end(), frames_.begin() + ptrdiff_t(from), frames_.begin() + ptrdiff_t(hole.behind));
            frames.insert(frames.end(), size_t(hole.frames), kLost);
            from = hole.behind;
            hole.behind = frames.size();
        }
        frames.insert(frames.end(), frames_.begin() + ptrdiff_t(from), frames_.end());
        frames_.swap(frames);
        std::erase_if(holes_, [](const Hole &hole) { return hole.known; });
    }

    // Whether it is only guessed how many frames are missing right before this one.
    bool isBehindHole(size_t index) const
    {
        const auto hole = std::lower_bound(holes_.begin(), holes_.end(), index,
                                           [](const Hole &one, size_t wanted) { return one.behind < wanted; });
        return hole != holes_.end() && hole->behind == index;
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

    Reader &reader_;
    Window window_;
    uint8_t like_[kMpegHeadBytes] = {}; // the first frame's header
    MpegFrame shape_;
    uint32_t freeBytes_ = 0;
    uint64_t first_ = 0, next_, end_ = 0;
    int64_t behind_ = 0;
    bool cut_ = false;
    int64_t counted_ = 0;          // frames there are, or are guessed to be, when it was opened
    int64_t expected_ = 0;         // frames, by the encoder's notes. 0: they do not know this file
    std::vector<uint64_t> frames_; // where each frame begins, as far as the chain has been followed
    std::vector<Hole> holes_;      // after settle(): those of which it is not known how many frames they held
    bool settled_ = false;
    uint64_t tail_ = 0;            // bytes behind the last frame that are none
    uint64_t bytes_ = 0, count_ = 0; // of the frames found
    uint32_t shortest_ = ~0u, longest_ = 0;
    uint64_t doubles_ = 0;         // those of them with two channels
    uint64_t others_ = 0;          // where frames of another kind begin. 0: nowhere, as far as the chain has been followed
    size_t index_ = 0;
    int64_t runUp_ = 0;            // that the codec asks for, in AAC
};

} // namespace

std::unique_ptr<Container> makeFrameFile(Reader &reader, uint64_t start) { return std::make_unique<FrameFile>(reader, start); }

} // namespace srpss_audio
