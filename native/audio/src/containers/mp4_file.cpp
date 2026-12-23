// MP4 and QuickTime files: boxes inside boxes. The sound lies in one of them, and tables in another say where each packet
// is and how long it lasts. The first sound track of a kind the core knows is played.
#include "container.h"

#include <algorithm>

#include "../base/bytes.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kMostPackets = 1u << 23; // a day and a half of the shortest ones
constexpr uint64_t kMostTable = 128u << 20; // bytes of one table
constexpr uint64_t kMostSetup = 1u << 16;

class Mp4File final : public Container {
public:
    Mp4File(Reader &reader, uint64_t start) : reader_(reader), window_(reader), start_(start) { }

    Reason open(Contents &contents) override
    {
        const Box file { start_, reader_.size(), {} };
        Box movie;
        if (!find(file, "moov", movie))
            return reader_.failed() ? cannotRead() : endsEarly_ ? cutShort() : damaged("The file has no list of what is in it.");
        Reason reason = unsupported("This file holds no sound.");
        for (Box track, rest = movie; find(rest, "trak", track); rest.begin = track.end) {
            bool isSound = false;
            Reason now = readTrack(track, contents, isSound);
            if (!isSound)
                continue;
            if (!now.failed() && !packets_.empty())
                return {};
            reason = std::move(now);
            if (reason.fault == Fault::Damaged)
                break;
        }
        if (reader_.failed())
            return cannotRead();
        if (reason.failed())
            return reason;
        Box pieces;
        return find(movie, "mvex", pieces) ? unsupported("This file is made of pieces for streaming, which is not supported yet.")
                                           : damaged("The file has no sound in it.");
    }

    // The tables count in units of their own. Where one unit is one frame, they are believed; elsewhere every packet is as
    // long as the first one. The last packet says itself how long it is.
    Reason measure(const Codec &codec, Contents &contents) override
    {
        runUp_ = codec.runUp();
        size_t there = packets_.size(); // packets the file has, but for single ones whose place is wrong
        while (there > 0 && !isThere(packets_[there - 1]))
            --there;
        if (there < packets_.size())
            contents.missing = cutShort();
        packets_.resize(there);
        if (there == 0)
            return cutShort();
        int64_t usual = -1; // the first one may be damaged
        for (size_t i = 0; usual < 0 && i < std::min<size_t>(there, 16); ++i)
            usual = spanOf(codec, i);
        if (usual < 0)
            return reader_.failed() ? cannotRead() : damaged("The beginning of the sound is damaged.");
        const uint32_t rate = contents.format.rate;
        if (units_ != rate) {
            skipped_ = units_ ? int64_t(double(skipped_) * rate / units_ + 0.5) : 0;
            for (size_t i = 0; i < there; ++i)
                packets_[i].frame = int64_t(i) * usual;
        }
        const int64_t last = spanOf(codec, there - 1); // below 0: it is damaged, and says so when its turn comes
        const int64_t end = packets_.back().frame + (last < 0 ? usual : last);
        contents.delay = std::min(skipped_, end);
        contents.frames = end - contents.delay;
        return {};
    }

    Step next(Packet &packet, Reason &reason) override
    {
        if (next_ >= packets_.size())
            return Step::End;
        const Entry &entry = packets_[next_++];
        if (!load(entry, packet.data)) {
            reason = reader_.failed() ? cannotRead() : damagedHere();
            return Step::Failed;
        }
        packet.frame = entry.frame;
        packet.frames = 0;
        packet.fresh = packet.guessed = false;
        return Step::Packet;
    }

    Reason seek(int64_t frame) override
    {
        const auto behind = std::upper_bound(packets_.begin(), packets_.end(), frame - runUp_,
                                             [](int64_t wanted, const Entry &entry) { return wanted < entry.frame; });
        next_ = behind == packets_.begin() ? 0 : size_t(behind - packets_.begin()) - 1;
        return {};
    }

private:
    struct Box {
        uint64_t begin = 0, end = 0; // of what is in it
        uint8_t kind[4] = {};
        uint64_t size() const { return end - begin; }
    };
    struct Entry {
        uint64_t at;
        int64_t frame;
        uint32_t size;
    };

    // The box that begins at `at` inside `in`.
    bool readBox(uint64_t at, const Box &in, Box &box)
    {
        const uint64_t left = in.end - std::min(at, in.end);
        const uint8_t *p = left >= 8 ? window_.at(at, 8) : nullptr;
        if (!p)
            return false;
        std::copy_n(p + 4, 4, box.kind);
        uint64_t size = be32(p), head = 8;
        if (size == 1) {
            p = left >= 16 ? window_.at(at + 8, 8) : nullptr;
            if (!p)
                return false;
            size = be64(p), head = 16;
        } else if (size == 0) {
            size = left; // up to the end
        }
        if (size < head)
            return false;
        endsEarly_ = endsEarly_ || size > left;
        box.begin = at + head;
        box.end = at + std::min(size, left);
        return true;
    }

    // The first box of a kind in what is left of another.
    bool find(const Box &in, const char (&kind)[5], Box &found)
    {
        for (uint64_t at = in.begin; readBox(at, in, found); at = found.end)
            if (isTag(found.kind, kind))
                return true;
        return false;
    }

    // A table: its entries after `head` bytes, `width` bytes each, as many as the count in front of them says.
    bool readTable(const Box &in, const char (&kind)[5], uint32_t head, uint32_t width, std::vector<uint8_t> &table)
    {
        Box box;
        table.clear();
        if (!find(in, kind, box) || box.size() < head)
            return false;
        const uint8_t *p = window_.at(box.begin + head - 4, 4);
        const uint64_t bytes = p ? uint64_t(be32(p)) * width : 0;
        if (!p || bytes > box.size() - head || bytes > kMostTable)
            return false;
        table.resize(size_t(bytes));
        return reader_.read(box.begin + head, table.data(), table.size()) == table.size();
    }

    // Success with no packets: a sound track that has its packets elsewhere.
    Reason readTrack(const Box &track, Contents &contents, bool &isSound)
    {
        Box media, info, tables, box;
        const uint8_t *p = nullptr;
        if (!find(track, "mdia", media) || !find(media, "hdlr", box) || box.size() < 12 || !(p = window_.at(box.begin, 12))
            || !isTag(p + 8, "soun"))
            return {};
        isSound = true;
        const Reason broken = damaged("The file's list of its packets is damaged.");
        if (!find(media, "minf", info) || !find(info, "stbl", tables) || !find(media, "mdhd", box) || box.size() < 24
            || !(p = window_.at(box.begin, 24)))
            return broken;
        units_ = be32(p + (p[0] == 1 ? 20 : 12)); // version 1 has longer dates in front of it
        if (Reason reason = readKind(tables, contents); reason.failed())
            return reason;
        readEdits(track);
        return readPackets(tables) ? Reason {} : broken;
    }

    // What the track is packed with, and what its codec needs to know.
    Reason readKind(const Box &tables, Contents &contents)
    {
        Box list, entry, setup;
        if (!find(tables, "stsd", list) || list.size() < 8)
            return damaged("The description of the sound is damaged.");
        list.begin += 8;
        const uint8_t *p = readBox(list.begin, list, entry) && entry.size() >= 28 ? window_.at(entry.begin, 28) : nullptr;
        if (!p)
            return damaged("The description of the sound is damaged.");
        const uint32_t version = be16(p + 8); // QuickTime's later ones have more in front of the boxes
        if (isTag(entry.kind, "mp4a"))
            return unsupported("AAC is not supported yet.");
        if (isTag(entry.kind, "drms") || isTag(entry.kind, "enca"))
            return unsupported("The file is locked by its shop and cannot be played.");
        if (!isTag(entry.kind, "alac"))
            return unsupported("This kind of sound is not supported.");
        entry.begin += std::min<uint64_t>(entry.size(), version == 1 ? 44 : version == 2 ? 64 : 28);
        if (Box wave; find(entry, "wave", wave))
            entry = wave;
        // Four bytes of version and flags, then 24 of description.
        if (!find(entry, "alac", setup) || setup.size() < 28 || setup.size() > kMostSetup)
            return damaged("The description of the sound is damaged.");
        contents.codec = CodecId::Alac;
        contents.setup.resize(size_t(setup.size()) - 4);
        if (reader_.read(setup.begin + 4, contents.setup.data(), contents.setup.size()) != contents.setup.size())
            return damaged("The description of the sound is damaged.");
        return {};
    }

    // A list of edits may leave out the track's beginning. Its lengths count in units too coarse to end on a frame, so only
    // the beginning is taken from it.
    void readEdits(const Box &track)
    {
        Box edits, box;
        skipped_ = 0;
        const uint8_t *p = nullptr;
        if (!find(track, "edts", edits) || !find(edits, "elst", box) || box.size() < 8 || !(p = window_.at(box.begin, 8)))
            return;
        const bool wide = p[0] == 1;
        const uint64_t each = wide ? 20 : 12;
        for (uint64_t at = box.begin + 8; at + each <= box.end && (p = window_.at(at, size_t(each))); at += each) {
            const int64_t begins = wide ? int64_t(be64(p + 8)) : int64_t(int32_t(be32(p + 4)));
            if (begins < 0)
                continue; // a pause before the sound
            skipped_ = begins < (int64_t(1) << 40) ? begins : 0;
            return;
        }
    }

    // The four tables together: how long the packets last, how large they are, how many lie in each chunk and where the
    // chunks begin.
    bool readPackets(const Box &tables)
    {
        std::vector<uint8_t> times, sizes, runs, chunks;
        Box box;
        const uint8_t *p = nullptr;
        if (!find(tables, "stsz", box) || box.size() < 12 || !(p = window_.at(box.begin, 12)))
            return false;
        const uint32_t oneSize = be32(p + 4), count = be32(p + 8);
        packets_.clear();
        if (count == 0)
            return true;
        const bool wide = find(tables, "co64", box);
        if (count > kMostPackets || !readTable(tables, "stts", 8, 8, times) || !readTable(tables, "stsc", 8, 12, runs)
            || (!oneSize && !readTable(tables, "stsz", 12, 4, sizes))
            || !(wide ? readTable(tables, "co64", 8, 8, chunks) : readTable(tables, "stco", 8, 4, chunks)) || runs.empty())
            return false;

        packets_.reserve(count);
        const size_t chunkCount = chunks.size() / (wide ? 8 : 4);
        size_t run = 0, time = 0;
        uint32_t left = 0;
        int64_t frame = 0;
        for (size_t chunk = 0; chunk < chunkCount && packets_.size() < count; ++chunk) {
            while ((run + 2) * 12 <= runs.size() && be32(runs.data() + (run + 1) * 12) <= chunk + 1)
                ++run;
            uint64_t at = wide ? be64(chunks.data() + chunk * 8) : be32(chunks.data() + chunk * 4);
            for (uint32_t i = be32(runs.data() + run * 12 + 4); i && packets_.size() < count; --i) {
                while (left == 0 && time * 8 < times.size())
                    left = be32(times.data() + time++ * 8);
                if (left == 0)
                    return false;
                --left;
                const uint32_t size = oneSize ? oneSize : be32(sizes.data() + packets_.size() * 4);
                packets_.push_back({ at, frame, size });
                at += size;
                frame += be32(times.data() + (time - 1) * 8 + 4);
            }
        }
        return packets_.size() == count;
    }

    bool isThere(const Entry &entry) const { return entry.size <= reader_.size() && entry.at <= reader_.size() - entry.size; }

    bool load(const Entry &entry, std::vector<uint8_t> &bytes)
    {
        bytes.clear();
        if (!isThere(entry))
            return false;
        bytes.resize(entry.size);
        return reader_.read(entry.at, bytes.data(), bytes.size()) == bytes.size();
    }

    int64_t spanOf(const Codec &codec, size_t index)
    {
        std::vector<uint8_t> bytes;
        int64_t memory = 0;
        return load(packets_[index], bytes) ? codec.span(bytes.data(), bytes.size(), memory) : -1;
    }

    Reader &reader_;
    Window window_;
    uint64_t start_;
    bool endsEarly_ = false; // a box is larger than what the file has of it
    uint32_t units_ = 0;     // of the track's time, in a second
    int64_t skipped_ = 0;    // of the track's beginning
    int64_t runUp_ = 0;
    std::vector<Entry> packets_;
    size_t next_ = 0;
};

} // namespace

std::unique_ptr<Container> makeMp4File(Reader &reader, uint64_t start) { return std::make_unique<Mp4File>(reader, start); }

} // namespace srpss_audio
