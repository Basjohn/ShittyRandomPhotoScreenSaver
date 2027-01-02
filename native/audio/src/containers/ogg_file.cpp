// Ogg: pages with a checksum each, holding the packets of one or more streams. The first stream of a kind the core knows
// is played: Opus, Vorbis or FLAC. A page tells where the sound stands at its end (its granule), never where a packet
// begins, so lengths come from the packets themselves, counted by their codec.
#include "way.h"

#include <algorithm>
#include <utility>

#include "../base/bytes.h"
#include "flac_header.h"
#include "tags.h"

namespace srpss_audio {

namespace {

constexpr uint64_t kMostPage = 27 + 255 + 255 * 255;
constexpr int64_t kMostGranule = int64_t(1) << 48; // no recording is that long: such a page counts nothing

class OggFile final : public Container {
public:
    OggFile(Reader &reader, uint64_t start) : reader_(reader), window_(reader), at_(start) { }

    Reason open(Contents &contents, TagListener *also) override
    {
        end_ = reader_.size();
        // Every stream begins with a page of its own, all of them before anything else.
        Page page;
        bool any = false, found = false;
        for (uint64_t at = at_; readPage(at, page) && (page.flags & kFirst); at += page.size()) {
            any = true;
            const uint8_t *packet = page.body();
            const size_t n = page.bytes.size() - page.bodyAt;
            if (n >= 19 && std::memcmp(packet, "OpusHead", 8) == 0)
                contents.codec = CodecId::Opus;
            else if (n >= 30 && std::memcmp(packet, "\x01vorbis", 7) == 0)
                contents.codec = CodecId::Vorbis;
            else if (n >= 17 + kFlacInfoBytes && std::memcmp(packet, "\x7F" "FLAC", 5) == 0)
                contents.codec = CodecId::Flac;
            else
                continue;
            serial_ = page.serial;
            trims_ = contents.codec != CodecId::Flac;
            at_ = at;
            found = true;
            break;
        }
        if (!found)
            return any ? unsupported("This Ogg file holds no sound of a kind that is supported.")
                       : damaged("The beginning of the file is damaged.");
        return readHeaders(contents, also);
    }

    Reason measure(const Codec &codec, Contents &contents) override
    {
        codec_ = &codec;
        // The first page with sound says where the count begins: usually at 0, later in a recording cut out of a stream,
        // and before 0 when the beginning is to be dropped.
        firstPage_ = at_;
        int64_t begins = 0;
        bool last = false;
        if (placeOf(firstPage_, begins, last)) {
            if (!last)
                origin_ = begins;
        } else if (skip(16 * kMostPage) && position_ > kMostLost * int64_t(contents.format.rate)) {
            // The first page is broken, and with it the count's beginning. That is nought, unless the next good page is far
            // from it.
            origin_ = position_;
            contents.missing = damaged("The beginning of the sound is damaged.");
        }
        if (reader_.failed())
            return cannotRead();
        Page page;
        if (!findLast(page, contents))
            return damaged("The file has no sound in it.");
        // A page may only add to the front of what the codec's own delay takes away.
        contents.delay += std::max<int64_t>(-origin_, 0);
        contents.frames = std::max<int64_t>(page.granule - origin_ - contents.delay, 0);
        contents.packed = end_ - firstPage_;
        start(firstPage_, 0);
        way_.begin();
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        for (;;) {
            const Step step = assemble(packet.data, reason);
            lost_ = step == Step::Failed;
            if (step != Step::Packet)
                return step;
            if (packet.data.empty())
                continue;
            const int64_t span = codec_->span(packet.data.data(), packet.data.size(), memory_);
            if (span < 0) {
                lost_ = true;
                reason = damagedHere();
                return Step::Failed;
            }
            packet.frame = position_;
            packet.frames = span;
            packet.fresh = false;
            packet.guessed = std::exchange(guessed_, false);
            position_ += span;
            remember();
            return Step::Packet;
        }
    }

    // Where a longer recording with the same number stands behind this one, the file's end is that one's, and only the page
    // that says it is the last shows where this one has ended.
    void correct(Contents &contents) override
    {
        Page page;
        if (at_ >= end_ || !(page_.flags & kLast) || !readPage(at_, page) || !(page.flags & kFirst))
            return;
        contents.next = end_ = at_;
        contents.frames = std::max<int64_t>(position_ - contents.delay, 0);
    }

    bool skip(uint64_t reach) override
    {
        if (!lost_)
            return true; // only the last packet was no good
        const int64_t before = position_;
        const bool wasOnWay = way_.leave(); // what is only looked at is not heard
        const uint64_t limit = std::min(end_, at_ + reach);
        Page page;
        for (uint64_t at = at_; searchPage(at, limit, page); at = page.at + page.size()) {
            int64_t begins = 0;
            bool last = false;
            if (page.serial != serial_ || !placeOf(page.at, begins, last))
                continue;
            start(page.at, begins - origin_);
            way_.rejoin(wasOnWay);
            if (last && trims_) { // it may hold more than it counts, and then its sound begins later than that
                position_ = std::max(position_, before);
                guessed_ = true;
            }
            return true;
        }
        return false;
    }

    // The last page that ends early enough. Its last packet comes first: what follows it then begins exactly where the page
    // ends. Playing on counts the packets, whatever a page says of its place, so where the song was heard a page that was
    // passed then is taken, and its end as it was counted. Elsewhere it is found by halving the file.
    Reason seek(int64_t frame) override
    {
        const int64_t target = frame - codec_->runUp();
        const bool isKnown = way_.leads(frame);
        for (int64_t before = target;;) {
            Page page;
            int64_t end = 0;
            if (!(isKnown ? findPassed(before, page, end) : findPage(before, page, end))) {
                start(firstPage_, 0);
                way_.rejoin(true); // it begins there
                break;
            }
            size_t from = 0;
            if (lastPacket(page, from)) {
                start(page.at, end);
                if (page_.size() == 0)
                    break; // it was there a moment ago, but nothing can be read any more
                segment_ = from;
                for (size_t i = 0; i < from; ++i)
                    offset_ += page_.lacing()[i];
                skipping_ = false;
                // Its own length counts from the packet before it, which is not there: seen alone it gives what the codec
                // gives for it now.
                const size_t length = packetLength(page_, from);
                int64_t memory = 0;
                position_ = end - std::max<int64_t>(codec_->span(page_.bytes.data() + offset_, length, memory), 0);
                break;
            }
            before = end - 1; // that packet began on an earlier page: take one further back
        }
        return reader_.failed() ? cannotRead() : Reason {};
    }

private:
    static constexpr uint8_t kContinued = 1, kFirst = 2, kLast = 4;
    static constexpr uint64_t kApart = 1024; // bytes between two pages that are remembered

    struct Page {
        std::vector<uint8_t> bytes; // the whole page
        uint64_t at = 0;
        size_t bodyAt = 0;
        int64_t granule = -1; // -1: no packet ends on it
        uint32_t serial = 0, sequence = 0;
        uint8_t flags = 0;

        uint64_t size() const { return bytes.size(); }
        size_t segments() const { return bytes.empty() ? 0 : bytes[26]; }
        const uint8_t *lacing() const { return bytes.data() + 27; }
        const uint8_t *body() const { return bytes.data() + bodyAt; }
    };

    // The page at `at`, whole and with the right checksum.
    bool readPage(uint64_t at, Page &page)
    {
        const uint8_t *p = at < end_ ? window_.at(at, 27) : nullptr;
        if (!p || !isTag(p, "OggS") || p[4] != 0)
            return false;
        const size_t segments = p[26];
        p = window_.at(at, 27 + segments);
        if (!p)
            return false;
        size_t size = 27 + segments;
        for (size_t i = 0; i < segments; ++i)
            size += p[27 + i];
        page.bytes.resize(size);
        if (size > end_ - at || reader_.read(at, page.bytes.data(), size) != size)
            return false;
        const uint32_t sum = le32(page.bytes.data() + 22);
        std::fill_n(page.bytes.begin() + 22, 4, uint8_t(0));
        if (crc32(0, page.bytes.data(), size) != sum)
            return false;
        page.at = at;
        page.bodyAt = 27 + segments;
        page.flags = page.bytes[5];
        page.granule = int64_t(le64(page.bytes.data() + 6));
        if (page.granule > kMostGranule)
            page.granule = -1;
        page.serial = le32(page.bytes.data() + 14);
        page.sequence = le32(page.bytes.data() + 18);
        return true;
    }

    // The next page of any stream that begins in [at, limit).
    bool searchPage(uint64_t at, uint64_t limit, Page &page)
    {
        for (; at < limit; ++at) {
            const uint8_t *p = window_.at(at, 1);
            if (!p)
                return false;
            if (*p == 'O' && readPage(at, page))
                return true;
        }
        return false;
    }

    // Reads on from a page on: the next packet that begins there comes next, and it begins at `position`.
    void start(uint64_t at, int64_t position)
    {
        at_ = at;
        position_ = position;
        memory_ = 0;
        partial_.clear();
        page_ = {};
        segment_ = whole_ = offset_ = 0;
        skipping_ = lost_ = guessed_ = false;
        fresh_ = true;
        turnPage();
    }

    // Where the first packet that begins on this page or behind it lies in the stream's count: a page says where the sound
    // stands at its end, and the packets up to there how long they are. False: the way to such a page is broken.
    bool placeOf(uint64_t at, int64_t &begins, bool &last)
    {
        Packet packet;
        Reason reason;
        int64_t length = 0;
        start(at, 0);
        while (next(packet, reason) == Step::Packet) {
            length += packet.frames;
            if (segment_ == whole_ && page_.granule >= 0) {
                begins = page_.granule - length;
                last = (page_.flags & kLast) != 0;
                return true;
            }
        }
        return false;
    }

    enum class Turn : uint8_t { Turned, End, Broken };

    // Goes on to the stream's next page.
    Turn turnPage()
    {
        if (!fresh_ && (page_.flags & kLast))
            return Turn::End;
        for (Page page; at_ < end_;) {
            if (!readPage(at_, page))
                return Turn::Broken;
            at_ += page.size();
            if (page.serial != serial_)
                continue;
            const bool continued = (page.flags & kContinued) != 0;
            if (!fresh_ && (page.sequence != page_.sequence + 1 || continued != !partial_.empty())) {
                at_ = page.at; // this one is good: what should stand before it is missing
                return Turn::Broken;
            }
            skipping_ = fresh_ && continued;
            fresh_ = false;
            page_ = std::move(page);
            segment_ = 0;
            offset_ = page_.bodyAt;
            whole_ = page_.segments();
            while (whole_ > 0 && page_.lacing()[whole_ - 1] == 255)
                --whole_; // behind it begins a packet that ends on a later page
            return Turn::Turned;
        }
        return Turn::End;
    }

    // The stream's next packet, put together from as many pages as it lies on.
    Step assemble(std::vector<uint8_t> &packet, Reason &reason)
    {
        for (;;) {
            while (segment_ < page_.segments()) {
                const uint8_t n = page_.lacing()[segment_++];
                if (!skipping_)
                    partial_.insert(partial_.end(), page_.bytes.begin() + ptrdiff_t(offset_),
                                    page_.bytes.begin() + ptrdiff_t(offset_ + n));
                offset_ += n;
                if (n == 255)
                    continue;
                if (skipping_) {
                    skipping_ = false;
                    continue;
                }
                packet.swap(partial_);
                partial_.clear();
                return Step::Packet;
            }
            const Turn turn = turnPage();
            if (turn == Turn::Turned)
                continue;
            if (turn == Turn::End)
                return Step::End;
            reason = reader_.failed() ? cannotRead() : damagedHere();
            return Step::Failed;
        }
    }

    Reason readHeaders(Contents &contents, TagListener *also)
    {
        start(at_, 0);
        std::vector<uint8_t> packet;
        Reason reason;
        const auto more = [&] { return assemble(packet, reason) == Step::Packet && !packet.empty(); };
        const Reason broken = damaged("The beginning of the file is damaged.");
        if (!more())
            return broken;
        contents.setup = packet;
        if (contents.codec == CodecId::Flac) {
            if (packet.size() < 17 + kFlacInfoBytes)
                return broken;
            const std::vector<uint8_t> info(packet.begin() + 17, packet.begin() + 17 + ptrdiff_t(kFlacInfoBytes));
            contents.setup = info;
            const FlacInfo flac = readFlacInfo(info.data());
            if (!flac.usable())
                return damaged("The description of the sound is damaged.");
            contents.format = flacFormat(flac);
            // Its other blocks each fill a packet; the last one says that it is the last.
            for (bool last = (packet[13] & 0x80) != 0; !last;) {
                const bool isLong = findLong(contents.codec);
                if (!isLong && !more())
                    return broken;
                const Look look = isLong ? lookAcross() : lookInto(packet, reader_);
                const uint64_t size = isLong ? long_.size : packet.size();
                const uint8_t *const head = look(0, 1);
                if (!head)
                    return broken;
                const int kind = *head & 0x7F;
                last = (*head & 0x80) != 0;
                if (kind == 4)
                    readTags(look, 4, size, contents, also);
                else if (kind == 6)
                    readPictureBlock(look, 4, size, { also });
                if (isLong && !passLong())
                    return broken;
            }
        } else {
            // Opus: the comments. Vorbis: the comments, then the tables everything is packed with. The comments may be long,
            // with pictures in them, and nobody needs them here: damage in them is passed over.
            const uint64_t from = contents.codec == CodecId::Opus ? 8 : 7; // behind the packet's name
            const bool isLong = findLong(contents.codec), whole = isLong || assemble(packet, reason) == Step::Packet;
            if (isLong)
                readTags(lookAcross(), from, long_.size, contents, also);
            else if (whole)
                readTags(lookInto(packet, reader_), from, packet.size(), contents, also);
            if (isLong ? !passLong() : !whole && !passDamage())
                return broken;
            if (contents.codec == CodecId::Vorbis) {
                if (!more())
                    return broken;
                contents.setup.insert(contents.setup.end(), packet.begin(), packet.end());
            } else if (!whole && segment_ == 0) {
                at_ = page_.at; // this is the first page with sound already
                return {};
            }
        }
        // The headers end their last page, so the sound begins with the next one.
        while (segment_ < page_.segments())
            if (page_.lacing()[segment_++] != 0)
                return broken;
        return {};
    }

    static void readTags(const Look &look, uint64_t from, uint64_t size, Contents &contents, TagListener *also)
    {
        LoudnessNotes notes;
        readComments(look, from, size, { &notes, also });
        contents.loudness = notes.found();
    }

    // A packet with a picture in it may have 20 MB, and is not read for a look at the words beside it. Every program gives all
    // pages that lie in the middle of a packet one size, so where each of them stands can be computed, and a page is read only
    // when somebody looks at what is on it. It is believed with its checksum, our stream's number and the right place in the row.
    struct LongPacket {
        uint64_t size = 0;     // of the whole packet
        uint64_t second = 0;   // where its second page lies
        uint64_t step = 0;     // from there from page to page
        uint64_t first = 0, body = 0; // its bytes on its first page, and on each further one
        uint32_t sequence = 0; // the second page's
        uint64_t last = 0;     // the page on which it ends. The second one is 0, as for `here`
        Page page;             // the one read last, and which one it is
        uint64_t here = 0;
        std::vector<uint8_t> across; // what lies on more than one
    };

    // How many pieces of a page belong to the packet that goes on from the page before. All of them: it goes on behind it, too.
    static size_t goesOn(const Page &page)
    {
        size_t pieces = 0;
        while (pieces < page.segments() && page.lacing()[pieces] == 255)
            ++pieces;
        return pieces;
    }

    bool turnTo(uint64_t number)
    {
        if (long_.page.size() > 0 && long_.here == number)
            return true;
        const uint64_t at = long_.second + number * long_.step;
        if (at < end_ && readPage(at, long_.page) && long_.page.serial == serial_ && (long_.page.flags & kContinued)
            && long_.page.sequence == long_.sequence + uint32_t(number)) {
            long_.here = number;
            return true;
        }
        long_.page = {};
        return false;
    }

    // n bytes of it, as a Look.
    const uint8_t *across(uint64_t where, size_t n)
    {
        if (reader_.failed() || where > long_.size || n > long_.size - where)
            return nullptr;
        for (size_t done = 0;;) {
            const uint64_t place = where + done, behind = place - std::min(place, long_.first); // behind its first page
            const uint8_t *from = page_.bytes.data() + offset_ + size_t(std::min(place, long_.first));
            uint64_t there = long_.first - std::min(place, long_.first);
            if (there == 0) {
                if (!turnTo(behind / long_.body))
                    return nullptr;
                const uint64_t inside = behind % long_.body, all = long_.page.size() - long_.page.bodyAt;
                there = all - std::min(inside, all);
                from = long_.page.body() + size_t(all - there);
            }
            if (done == 0 && there >= n)
                return from;
            if (there == 0)
                return nullptr;
            if (done == 0)
                long_.across.resize(n);
            const auto some = size_t(std::min<uint64_t>(there, n - done));
            std::copy_n(from, some, long_.across.begin() + ptrdiff_t(done));
            if ((done += some) == n)
                return long_.across.data();
        }
    }
    Look lookAcross()
    {
        return [this](uint64_t where, size_t n) { return across(where, n); };
    }

    // Whether the packet that comes next goes on behind its second page, and its pages are as they should be: then long_ knows it.
    // Else it is put together as every other one, and nothing of it has been passed.
    bool findLong(CodecId codec)
    {
        long_ = {};
        if (segment_ == page_.segments() && turnPage() != Turn::Turned)
            return false;
        Page page;
        if (segment_ < whole_ || segment_ == page_.segments() || !readPage(at_, page) || page.serial != serial_
            || page.sequence != page_.sequence + 1 || !(page.flags & kContinued) || goesOn(page) < page.segments() || page.segments() == 0)
            return false;
        long_.size = end_; // it is no longer than the file
        long_.second = at_;
        long_.step = page.size();
        long_.first = page_.size() - offset_;
        long_.body = page.size() - page.bodyAt;
        long_.sequence = page.sequence;
        long_.page = std::move(page);
        // Its words say how long it is; behind them it may have room.
        uint64_t ends = 0;
        if (codec != CodecId::Flac)
            ends = endOfComments(lookAcross(), codec == CodecId::Opus ? 8 : 7, end_);
        else if (const uint8_t *const head = across(0, 4))
            ends = 4 + uint64_t(be24(head + 1));
        if (ends <= long_.first)
            return false;
        for (long_.last = (ends - 1 - long_.first) / long_.body; turnTo(long_.last); ++long_.last) {
            const size_t pieces = goesOn(long_.page);
            if (pieces < long_.page.segments()) {
                long_.size = long_.first + long_.last * long_.body + pieces * 255 + long_.page.lacing()[pieces];
                return long_.size >= ends;
            }
            if (long_.page.size() != long_.step)
                return false;
        }
        return false;
    }

    // Goes on behind it.
    bool passLong()
    {
        start(long_.second + long_.last * long_.step, 0);
        long_ = {};
        return passRest();
    }

    // Steps over what a page still holds of a packet that began before it. False: that goes on behind it.
    bool passRest()
    {
        while (skipping_ && segment_ < page_.segments()) {
            const uint8_t n = page_.lacing()[segment_++];
            offset_ += n;
            skipping_ = n == 255;
        }
        return !skipping_;
    }

    // Goes on where the packet that is damaged has ended: to the first packet that begins behind it, or in front of the page
    // that begins with it.
    bool passDamage()
    {
        Page page;
        for (uint64_t at = at_; searchPage(at, end_, page); at = page.at + page.size()) {
            if (page.serial != serial_)
                continue;
            start(page.at, 0);
            if (passRest())
                return true;
        }
        return false;
    }

    // The stream's last page on which a packet ends, and what the file does not have or how it goes on.
    bool findLast(Page &last, Contents &contents)
    {
        const uint64_t tail = end_ - firstPage_ > 2 * kMostPage ? end_ - 2 * kMostPage : firstPage_;
        bool found = follow(tail, last);
        Page page;
        if (!found) {
            // The end of the file belongs to somebody else: another recording was put behind this one.
            uint64_t low = firstPage_, high = end_;
            while (high - low > kReadThrough) {
                const uint64_t middle = low + (high - low) / 2;
                if (searchPage(middle, high, page) && page.serial == serial_)
                    low = page.at + page.size();
                else
                    high = middle;
            }
            found = follow(low > 2 * kMostPage + firstPage_ ? low - 2 * kMostPage : firstPage_, last);
        }
        const bool follows = found && readPage(last.at + last.size(), page);
        if (follows && (page.flags & kFirst))
            contents.next = page.at; // another recording in a row
        else if (found && (!(last.flags & kLast) || (follows && page.serial == serial_)))
            contents.missing = isBroken(last.at + last.size()) ? damaged("The end of the file is damaged.") : cutShort();
        if (found)
            end_ = last.at + last.size(); // what follows is not this recording
        return found;
    }

    // Whether something stands behind the pages from `at` on that is none, and not the beginning of one that goes on behind
    // the file's end.
    bool isBroken(uint64_t at)
    {
        for (Page page; readPage(at, page);)
            at += page.size();
        const uint8_t *p = at < end_ ? window_.at(at, 27) : nullptr;
        if (!p || !isTag(p, "OggS"))
            return p != nullptr;
        const size_t segments = p[26];
        uint64_t size = 27 + segments;
        p = window_.at(at, 27 + segments);
        for (size_t i = 0; p && i < segments; ++i)
            size += p[27 + i];
        return p && size <= end_ - at;
    }

    // From `at` on, page by page: the last one of the stream on which a packet ends. Behind the page that says so, or in front
    // of one that begins, lies another recording. It may even have the same number.
    bool follow(uint64_t at, Page &last)
    {
        bool found = false;
        Page page;
        for (; searchPage(at, end_, page); at = page.at + page.size()) {
            if (found && ((last.flags & kLast) || (page.flags & kFirst)))
                break;
            if (page.serial == serial_ && page.granule >= 0 && !(page.flags & kFirst))
                last = page, found = true;
        }
        return found;
    }

    // A packet was handed out. A page is kept with where the sound stood at its end.
    void remember()
    {
        size_t from = 0;
        if (segment_ >= whole_ && lastPacket(page_, from))
            way_.pass({ position_, page_.at });
        way_.hear(position_);
    }

    // The last one of the pages that playing on has passed and that ended at or before `frame`.
    bool findPassed(int64_t frame, Page &best, int64_t &end)
    {
        const Way::Place *const place = way_.before(frame);
        end = place ? place->reached : 0;
        return place && readPage(place->at, best);
    }

    // The last page on which a packet ends at or before `frame`.
    bool findPage(int64_t frame, Page &best, int64_t &end)
    {
        const auto ours = [this](const Page &page) { return page.serial == serial_ && page.granule >= 0; };
        bool found = false;
        uint64_t low = firstPage_, high = end_;
        Page page;
        while (high - low > kReadThrough) {
            const uint64_t middle = low + (high - low) / 2;
            uint64_t at = middle;
            bool there = false;
            while (searchPage(at, high, page) && !(there = ours(page)))
                at = page.at + page.size();
            if (there && page.granule - origin_ <= frame)
                low = page.at + page.size(), std::swap(best, page), found = true;
            else
                high = middle;
        }
        for (uint64_t at = low; searchPage(at, end_, page); at = page.at + page.size()) {
            if (!ours(page))
                continue;
            if (page.granule - origin_ > frame)
                break;
            best = page, found = true;
        }
        end = best.granule - origin_;
        return found;
    }

    // The segment at which the last packet that ends on this page begins. False: it began on an earlier page.
    static bool lastPacket(const Page &page, size_t &from)
    {
        size_t end = page.segments();
        while (end > 0 && page.lacing()[end - 1] == 255)
            --end;
        if (end == 0)
            return false;
        from = end - 1;
        while (from > 0 && page.lacing()[from - 1] == 255)
            --from;
        return from > 0 || !(page.flags & kContinued);
    }

    static size_t packetLength(const Page &page, size_t from)
    {
        size_t length = 0;
        while (from < page.segments()) {
            const uint8_t n = page.lacing()[from++];
            length += n;
            if (n != 255)
                break;
        }
        return length;
    }

    Reader &reader_;
    Window window_;
    const Codec *codec_ = nullptr;
    uint64_t at_, end_ = 0, firstPage_ = 0; // the next page, the file's end, the first page with sound
    uint32_t serial_ = 0;
    int64_t origin_ = 0; // the granule at which the coded sound begins
    bool trims_ = false; // the last page may count less than it holds

    Page page_;
    size_t segment_ = 0, whole_ = 0, offset_ = 0; // the next piece of the page, and the pieces up to its last packet's end
    std::vector<uint8_t> partial_;
    LongPacket long_;
    bool skipping_ = false, fresh_ = true;
    bool lost_ = false;    // the way to the next packet is not known
    bool guessed_ = false; // nor is the exact place of the one it goes on with
    int64_t position_ = 0, memory_ = 0;
    Way way_ { kApart };
};

} // namespace

std::unique_ptr<Container> makeOggFile(Reader &reader, uint64_t start) { return std::make_unique<OggFile>(reader, start); }

} // namespace srpss_audio
