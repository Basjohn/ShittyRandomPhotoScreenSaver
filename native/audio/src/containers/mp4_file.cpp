// MP4 and QuickTime files: boxes inside boxes. The sound lies in one of them, and tables in another say where each packet
// is and how long it lasts. The first sound track of a kind the core knows is played.
#include "container.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <string>
#include <utility>

#include "../base/bytes.h"
#include "tags.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kMostPackets = 1u << 23; // a day and a half of the shortest ones
constexpr uint64_t kMostTable = 128u << 20; // bytes of one table
constexpr uint64_t kMostSetup = 1u << 16;
// Bytes that a number of ALAC fills at most: its longest code of 9 and 32 bits, the lowest bits, and a run of zeros behind it,
// which may be none. Beside them a packet has some hundred bytes for each channel, and room for others' data.
constexpr uint64_t kMostAlacNumber = 9, kAlacBeside = 65536;
constexpr uint32_t kUtf8 = 1, kUtf16 = 2; // how the text of a tag is written, as it says itself
constexpr uint32_t kMostAacPacket = 8 * 6144 / 8; // bytes: the format gives each channel 6144 bits, and eight are the most we play

class Mp4File final : public Container {
public:
    Mp4File(Reader &reader, uint64_t start) : reader_(reader), window_(reader), start_(start) { }

    Reason open(Contents &contents, TagListener *also) override
    {
        const Box file { start_, reader_.size(), {} };
        Box movie;
        if (!find(file, "moov", movie))
            return reader_.failed() ? cannotRead() : endsEarly_ ? cutShort() : damaged("The file has no list of what is in it.");
        Reason reason = unsupported("This file holds no sound.");
        for (Box track, rest = movie; find(rest, "trak", track); rest.begin = track.end) {
            bool isSound = false;
            Reason now = readTrack(movie, track, contents, isSound);
            if (!isSound)
                continue;
            if (!now.failed() && !packets_.empty()) {
                LoudnessNotes notes;
                readNotes(movie, { &notes, also });
                for (const Box &around : { track, movie })
                    readLoudness(around, notes.said);
                contents.loudness = notes.found();
                // AAC's description does not say everything: the codec looks at the first packets, too.
                std::vector<uint8_t> packet;
                for (size_t i = 0; contents.codec == CodecId::Aac && i < std::min<size_t>(packets_.size(), 5); ++i)
                    if (load(packets_[i], packet))
                        addPacket(contents.setup, packet);
                return {};
            }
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
    // long as the first one. The last packet says itself how long it is, and the table that not all of it is sound.
    Reason measure(const Codec &codec, Contents &contents) override
    {
        runUp_ = codec.runUp();
        size_t there = packets_.size(); // packets the file has, but for single ones whose place is wrong
        while (there > 0 && !isThere(packets_[there - 1]))
            --there;
        if (there < packets_.size())
            contents.missing = cutShort();
        packets_.resize(there);
        packets_.shrink_to_fit();
        for (const Entry &entry : packets_)
            contents.packed += entry.size;
        if (there == 0)
            return cutShort();
        int64_t usual = -1; // the first one may be damaged
        for (size_t i = 0; usual < 0 && i < std::min<size_t>(there, 16); ++i)
            usual = spanOf(codec, i);
        if (usual < 0)
            return reader_.failed() ? cannotRead() : damaged("The beginning of the sound is damaged.");
        const uint32_t rate = contents.format.rate;
        const bool inLower = contents.doubled && uint64_t(units_) * 2 == rate; // everything counts the lower half's frames
        if (inLower) {
            units_ = rate;
            skipped_ *= 2, last_ *= 2, delay_ *= 2, frames_ *= 2;
            for (Entry &entry : packets_)
                entry.frame *= 2;
        }
        // iTunes' way leaves out by how much the upper half makes the sound late: at its beginning, and where the table ends it.
        if (noted_ || (inLower && skipped_ > 0))
            skipped_ += contents.late, delay_ += contents.late, last_ += last_ > 0 ? contents.late : 0;
        if (units_ != rate) {
            skipped_ = units_ ? int64_t(double(skipped_) * rate / units_ + 0.5) : 0;
            for (size_t i = 0; i < there; ++i)
                packets_[i].frame = int64_t(i) * usual;
        }
        int64_t last = spanOf(codec, there - 1);
        if (last < 0)
            last = usual; // it is damaged, and says so when its turn comes
        if (units_ == rate && !contents.missing.failed() && last_ > 0)
            last = std::min(last, last_);
        int64_t end = packets_.back().frame + last;
        if (kept_ > 0 && movieUnits_ > 0 && !noted_) {
            const int64_t cut = skipped_ + int64_t(double(kept_) * rate / movieUnits_ + 0.5);
            if (cut + (rate - 1) / movieUnits_ < end) // less than one unit: the edit only says less well what the table says
                end = cut;
        }
        contents.delay = std::min(noted_ ? delay_ : skipped_ ? skipped_ : contents.delay, end);
        contents.frames = end - contents.delay;
        if (noted_)
            contents.frames = std::min(contents.frames, frames_);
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
    Reason readTrack(const Box &movie, const Box &track, Contents &contents, bool &isSound)
    {
        Box media, info, tables, box;
        const uint8_t *p = nullptr;
        if (!find(track, "mdia", media) || !find(media, "hdlr", box) || box.size() < 12 || !(p = window_.at(box.begin, 12))
            || !isTag(p + 8, "soun"))
            return {};
        isSound = true;
        most_ = UINT32_MAX;
        const Reason broken = damaged("The file's list of its packets is damaged.");
        if (!find(media, "minf", info) || !find(info, "stbl", tables) || !find(media, "mdhd", box) || box.size() < 24
            || !(p = window_.at(box.begin, 24)))
            return broken;
        units_ = be32(p + (p[0] == 1 ? 20 : 12)); // version 1 has longer dates in front of it
        if (Reason reason = readKind(tables, contents); reason.failed())
            return reason;
        readEdits(movie, track);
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
        if (isTag(entry.kind, "drms") || isTag(entry.kind, "enca"))
            return unsupported("The file is locked by its shop and cannot be played.");
        const bool isAac = isTag(entry.kind, "mp4a");
        if (!isAac && !isTag(entry.kind, "alac"))
            return unsupported("This kind of sound is not supported.");
        entry.begin += std::min<uint64_t>(entry.size(), version == 1 ? 44 : version == 2 ? 64 : 28);
        if (Box wave; find(entry, "wave", wave))
            entry = wave;
        if (isAac)
            return readAac(entry, contents);
        // Four bytes of version and flags, then 24 of description.
        if (!find(entry, "alac", setup) || setup.size() < 28 || setup.size() > kMostSetup)
            return damaged("The description of the sound is damaged.");
        contents.codec = CodecId::Alac;
        contents.setup.resize(size_t(setup.size()) - 4);
        if (reader_.read(setup.begin + 4, contents.setup.data(), contents.setup.size()) != contents.setup.size())
            return damaged("The description of the sound is damaged.");
        const uint64_t numbers = uint64_t(be32(contents.setup.data())) * contents.setup[9]; // frames and channels
        most_ = uint32_t(std::min<uint64_t>(numbers * kMostAlacNumber + kAlacBeside, UINT32_MAX));
        return {};
    }

    // AAC's description lies in descriptors, one inside the other: a kind, a length of up to four bytes, what is in it.
    Reason readAac(const Box &entry, Contents &contents)
    {
        const Reason broken = damaged("The description of the sound is damaged.");
        Box box;
        if (!find(entry, "esds", box) || box.size() < 4 || box.size() > kMostSetup)
            return broken;
        std::vector<uint8_t> all(size_t(box.size()) - 4);
        if (reader_.read(box.begin + 4, all.data(), all.size()) != all.size())
            return broken;
        size_t at = 0, end = all.size();
        const auto enter = [&](uint8_t kind) {
            while (at + 2 <= end) {
                const uint8_t is = all[at++];
                size_t size = 0;
                for (int i = 0; i < 4 && at < end; ++i) {
                    size = (size << 7) | (all[at] & 0x7F);
                    if (!(all[at++] & 0x80))
                        break;
                }
                size = std::min(size, end - at);
                if (is == kind) {
                    end = at + size;
                    return true;
                }
                at += size;
            }
            return false;
        };
        if (!enter(3) || at + 3 > end)
            return broken;
        const uint8_t flags = all[at + 2];
        at += 3 + ((flags & 0x80) ? 2 : 0) + ((flags & 0x20) ? 2 : 0);
        if ((flags & 0x40) && at < end)
            at += 1 + all[at];
        if (!enter(4) || at + 13 > end)
            return broken;
        const uint8_t kind = all[at];
        if (kind != 0x40 && (kind < 0x66 || kind > 0x68)) // AAC as MPEG-4 and as MPEG-2 has it
            return unsupported("This kind of sound is not supported.");
        at += 13;
        if (!enter(5))
            return broken;
        contents.codec = CodecId::Aac;
        most_ = kMostAacPacket;
        contents.setup = { 0, uint8_t((end - at) >> 8), uint8_t(end - at) };
        contents.setup.insert(contents.setup.end(), all.begin() + ptrdiff_t(at), all.begin() + ptrdiff_t(end));
        return {};
    }

    // The tags: a list of items, each with one value or several. iTunes and what learned from it write some with names of their
    // own among them ("----"). One of those tells the encoder's delay and the sound's length in frames: hexadecimal numbers, of
    // which the second is the delay and the fourth the length. Others say how loud it is.
    void readNotes(const Box &movie, const TagListeners &who)
    {
        Box user, tags, list, note, name, data;
        if (!find(movie, "udta", user) || !find(user, "meta", tags))
            return;
        const uint8_t *p = window_.at(tags.begin, 8);
        if (p && !isTag(p + 4, "hdlr"))
            tags.begin += 4; // a version stands in front
        if (!find(tags, "ilst", list))
            return;
        who.begin(TagKind::Items);
        for (; readBox(list.begin, list, note); list.begin = note.end) {
            if (!isTag(note.kind, "----")) {
                readItem(note, who);
                continue;
            }
            if (!find(note, "name", name) || name.size() < 5 || name.size() > 68 || !(p = window_.at(name.begin, size_t(name.size()))))
                continue;
            const std::string called(reinterpret_cast<const char *>(p) + 4, size_t(name.size()) - 4);
            if (!find(note, "data", data) || data.size() < 9 || data.size() > 520 || !(p = window_.at(data.begin, size_t(data.size()))))
                continue;
            const auto *text = reinterpret_cast<const char *>(p) + 8;
            if (called != "iTunSMPB") {
                std::string all; // a list of names has a box for each
                for (Box rest = note; find(rest, "data", data); rest.begin = data.end) {
                    if (data.size() < 9 || data.size() > 520 || all.size() > 32768 || !(p = window_.at(data.begin, size_t(data.size()))))
                        break;
                    const std::string_view says(reinterpret_cast<const char *>(p) + 8, size_t(data.size()) - 8);
                    all += (all.empty() ? std::string() : std::string(1, '\0')) + std::string(be32(p) == kUtf8 ? mended(says) : says);
                }
                who.note(called, all);
                continue;
            }
            if (data.size() < 8 + 44)
                continue;
            uint64_t numbers[4] = {};
            const char *at = text;
            for (uint64_t &number : numbers) {
                while (at < text + 44 && *at == ' ')
                    ++at;
                at = std::from_chars(at, text + 44, number, 16).ptr;
            }
            // No packet has 65536 frames. Whoever tells more than the file's packets can hold is not believed about the delay either.
            noted_ = numbers[3] > 0 && numbers[3] < uint64_t(packets_.size()) * 65536 && numbers[1] < 65536;
            delay_ = noted_ ? int64_t(numbers[1]) : 0, frames_ = noted_ ? int64_t(numbers[3]) : 0;
        }
    }

    // Before every value stand its kind and its language. Pictures are values of "covr", the first of them the front cover. Which
    // song of how many it is stands there in numbers of 16 bits behind an empty one, and so does its genre, one too high.
    void readItem(const Box &item, const TagListeners &who)
    {
        const std::string name(reinterpret_cast<const char *>(item.kind), 4);
        const bool isPicture = name == "covr", isPlace = name == "trkn" || name == "disk";
        if (isPicture ? !who.wantsPictures() : !who.wants(name, item.size()))
            return;
        const Look look = [this](uint64_t where, size_t n) { return window_.at(where, n); };
        uint32_t shows = 3;
        const uint8_t *p = nullptr;
        for (Box data, rest = item; find(rest, "data", data); rest.begin = data.end) {
            const uint64_t from = data.begin + 8, size = data.end - std::min(from, data.end);
            if (isPicture) {
                if (size > 0)
                    who.picture({ look, from, size, std::exchange(shows, 8u) });
            } else if (size == 0 || !who.wants(name, size) || !(p = window_.at(data.begin, size_t(size) + 8))) {
                continue;
            } else if (isPlace || name == "gnre") {
                if (const size_t least = isPlace ? 6 : 2; size >= least && be16(p + 8 + least - (isPlace ? 4 : 2)) > 0) // 0: nobody says
                    who.note(name, isPlace ? std::to_string(be16(p + 10)) + "/" + std::to_string(be16(p + 12)) : std::to_string(be16(p + 8) - 1));
            } else if (name == "cpil") {
                who.note(name, p[8] ? "1" : "0"); // a number, not a letter
            } else if (size_t n = size_t(size); be32(p) == kUtf16) {
                bool big = true;
                who.note(name, narrowed(p + 8, n, big));
            } else {
                const std::string_view says(reinterpret_cast<const char *>(p) + 8, n);
                who.note(name, be32(p) == kUtf8 ? mended(says) : says);
            }
        }
    }

    // The loudness box (ISO 14496-12), one for the track and one for the album: the highest sample, then measurements of
    // several kinds. That of the whole sound counts, and if there is none, that of its speech.
    void readLoudness(const Box &around, Loudness &said)
    {
        Box user, all, box;
        if (!find(around, "udta", user) || !find(user, "ludt", all))
            return;
        for (const bool album : { false, true }) {
            const uint8_t *p = nullptr;
            const auto n = !(album ? find(all, "alou", box) : find(all, "tlou", box)) ? size_t(0) : size_t(std::min<uint64_t>(box.size(), 1024));
            if (n < 4 || !(p = window_.at(box.begin, n)))
                continue;
            const size_t from = p[0] ? 6 : 4; // its later version has a count and the number of an equalizer in front
            if (n < from + 7)
                continue;
            Loudness::Level &level = album ? said.album : said.track;
            double loudness = 0.0;
            for (size_t i = 0, at = from + 7; i < p[from + 6] && at + 3 <= n; ++i, at += 3)
                if (p[at] == 1 || (p[at] == 2 && loudness == 0.0))
                    loudness = p[at + 1] * 0.25 - 57.75;
            if (loudness != 0.0)
                level.note(Loudness::Source::Box, -18.0 - loudness);
            if (const uint32_t peak = (uint32_t(p[from + 2]) << 4) | (p[from + 3] >> 4); loudness != 0.0 && peak)
                level.notePeak(std::pow(10.0, (20.0 - peak / 32.0) / 20.0));
        }
    }

    // A list of edits may leave out the track's beginning and its end. Its lengths count in the whole file's units, often too
    // coarse to end on a frame; measure() knows what to make of that.
    void readEdits(const Box &movie, const Box &track)
    {
        Box edits, box;
        skipped_ = kept_ = 0;
        const uint8_t *p = nullptr;
        if (!find(track, "edts", edits) || !find(edits, "elst", box) || box.size() < 8 || !(p = window_.at(box.begin, 8)))
            return;
        const bool wide = p[0] == 1;
        const uint64_t each = wide ? 20 : 12;
        int pieces = 0;
        for (uint64_t at = box.begin + 8; at + each <= box.end && (p = window_.at(at, size_t(each))); at += each) {
            const int64_t begins = wide ? int64_t(be64(p + 8)) : int64_t(int32_t(be32(p + 4)));
            if (begins < 0)
                continue; // a pause before the sound
            if (++pieces > 1)
                break;
            const uint64_t lasts = wide ? be64(p) : be32(p); // 0: to the end
            skipped_ = begins < (int64_t(1) << 40) ? begins : 0;
            kept_ = lasts < (uint64_t(1) << 40) ? int64_t(lasts) : 0;
        }
        if (pieces > 1) // cut and joined: everything from the first piece on is played
            kept_ = 0;
        if (find(movie, "mvhd", box) && box.size() >= 24 && (p = window_.at(box.begin, 24)))
            movieUnits_ = be32(p + (p[0] == 1 ? 20 : 12));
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
        const uint32_t oneSize = be32(p + 4);
        uint32_t count = be32(p + 8);
        if (oneSize) // no list of sizes shows that they are there. One more than the file can have tells that it is cut off
            count = uint32_t(std::min<uint64_t>(count, reader_.size() / oneSize + 1));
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
                last_ = be32(times.data() + (time - 1) * 8 + 4);
                frame += last_;
            }
        }
        return packets_.size() == count;
    }

    bool isThere(const Entry &entry) const { return entry.size <= reader_.size() && entry.at <= reader_.size() - entry.size; }

    // False: it cannot be read, or it is larger than the format allows, which only damage is.
    bool load(const Entry &entry, std::vector<uint8_t> &bytes)
    {
        bytes.clear();
        if (entry.size > most_ || !isThere(entry))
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
    uint32_t movieUnits_ = 0; // of the whole file's time
    int64_t skipped_ = 0;    // of the track's beginning
    int64_t kept_ = 0;       // of the track behind that, in the whole file's units; 0: all
    int64_t last_ = 0;       // how long the last packet is, in the same units
    bool noted_ = false;     // iTunes' note is there:
    int64_t delay_ = 0, frames_ = 0;
    int64_t runUp_ = 0;
    uint32_t most_ = UINT32_MAX; // bytes of a packet
    std::vector<Entry> packets_;
    size_t next_ = 0;
};

} // namespace

std::unique_ptr<Container> makeMp4File(Reader &reader, uint64_t start) { return std::make_unique<Mp4File>(reader, start); }

} // namespace srpss_audio
