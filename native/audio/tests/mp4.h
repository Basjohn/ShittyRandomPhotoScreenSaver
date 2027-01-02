#pragma once

#include "tags.h"

namespace test {

// Sound that was packed for an MP4 file.
struct Packed {
    Bytes config; // what the codec needs to know
    std::vector<Bytes> packets;
    std::vector<uint32_t> frames; // of each packet
    std::string kind = "alac", setup = "alac"; // the names of the box that says how it is packed and of the one with `config`
};

inline Bytes box(const std::string &kind, const Bytes &inside)
{
    return Writer().be(inside.size() + 8, 4).text(kind).bytes(inside).data;
}

inline Bytes joined(std::initializer_list<Bytes> parts)
{
    Writer all;
    for (const Bytes &part : parts)
        all.bytes(part);
    return all.data;
}

struct Shape {
    bool tablesFirst = false, longPlaces = false, quickTime = false, otherTrack = false;
    uint32_t perChunk = 5;
    uint32_t units = 0;  // of the track's time in a second, 0: one for each frame
    int64_t skipped = 0; // frames an edit leaves out at the beginning
    int64_t kept = 0;    // frames behind them that it does not leave out, 0: all
    uint32_t clock = 1000; // the whole file's units in a second, in which it says that
    bool inPieces = false; // another edit follows
    std::string kind = {}; // instead of the packed sound's own
    std::string note = {}; // iTunes' note about the encoder's delay
    std::vector<std::string> notes = {}; // others of that kind, NAME=text
    Bytes loudness = {};   // the loudness box
};

// The file's list of its packets. They begin `base` bytes into the file.
inline Bytes makeMovie(const Packed &packed, const Sound &sound, const Shape &shape, uint64_t base)
{
    const uint32_t units = shape.units ? shape.units : sound.rate;
    const Bytes head(4, 0);
    // Durations as runs, chunks of `perChunk` packets and of one in turn.
    Writer times, runs, sizes, places;
    uint32_t timeRuns = 0, chunks = 0;
    for (size_t i = 0; i < packed.frames.size();) {
        size_t same = 1;
        while (i + same < packed.frames.size() && packed.frames[i + same] == packed.frames[i])
            ++same;
        times.be(same, 4).be(uint64_t(packed.frames[i]) * units / sound.rate, 4);
        ++timeRuns, i += same;
    }
    uint64_t place = base;
    for (size_t i = 0; i < packed.packets.size(); ++chunks) {
        const size_t many = chunks % 2 ? 1 : shape.perChunk;
        runs.be(chunks + 1, 4).be(many, 4).be(1, 4);
        places.be(place, shape.longPlaces ? 8 : 4);
        for (size_t k = 0; k < many && i < packed.packets.size(); ++k, ++i) {
            sizes.be(packed.packets[i].size(), 4);
            place += packed.packets[i].size();
        }
    }

    Writer entry;
    entry.be(0, 6).be(1, 2).be(shape.quickTime ? 1 : 0, 2).be(0, 6).be(sound.channels, 2).be(16, 2).be(0, 4).be(uint64_t(sound.rate) << 16, 4);
    const Bytes setup = box(packed.setup, joined({ head, packed.config }));
    const std::string &kind = shape.kind.empty() ? packed.kind : shape.kind;
    if (shape.quickTime)
        entry.be(4096, 4).be(0, 12).bytes(box("wave", joined({ box("frma", Writer().text(kind).data), setup, Bytes(8, 0) })));
    else
        entry.bytes(setup);
    const Bytes tables = box("stbl", joined({
        box("stsd", Writer().be(0, 4).be(1, 4).bytes(box(kind, entry.data)).data),
        box("stts", Writer().be(0, 4).be(timeRuns, 4).bytes(times.data).data),
        box("stsc", Writer().be(0, 4).be(chunks, 4).bytes(runs.data).data),
        box("stsz", Writer().be(0, 8).be(packed.packets.size(), 4).bytes(sizes.data).data),
        box(shape.longPlaces ? "co64" : "stco", Writer().be(0, 4).be(chunks, 4).bytes(places.data).data) }));
    const auto handler = [](const char *what) { return box("hdlr", Writer().be(0, 8).text(what).be(0, 13).data); };
    const Bytes media = box("mdia", joined({ box("mdhd", Writer().be(0, 12).be(units, 4).be(0, 8).data), handler("soun"),
                                             box("minf", joined({ box("smhd", Bytes(8, 0)), tables })) }));
    Bytes track = box("trak", media);
    if (shape.skipped || shape.kept) {
        // First a pause, which is not part of the sound, then the sound from its later beginning on.
        int64_t kept = shape.kept ? shape.kept : -shape.skipped;
        for (size_t i = 0; i < packed.frames.size() && !shape.kept; ++i)
            kept += packed.frames[i];
        Writer edits;
        edits.be(0, 4).be(shape.inPieces ? 3 : 2, 4).be(100, 4).be(0xFFFFFFFFu, 4).be(0x10000, 4)
            .be(uint64_t(kept) * shape.clock / sound.rate, 4).be(uint64_t(shape.skipped), 4).be(0x10000, 4);
        if (shape.inPieces)
            edits.be(10, 4).be(uint64_t(shape.skipped + kept), 4).be(0x10000, 4);
        track = box("trak", joined({ box("edts", box("elst", edits.data)), media }));
    }
    const Bytes other = shape.otherTrack ? box("trak", box("mdia", handler("text"))) : Bytes();
    const auto tag = [](const std::string &name, const std::string &value) {
        if (name == kCover)
            return box("covr", box("data", Writer().be(13, 4).be(0, 4).text(value).data)); // 13: a JPEG
        if (name == "trkn" || name == "disk") // "3/12", in numbers
            return box(name, box("data", Writer().be(0, 10).be(std::stoul(value), 2).be(std::stoul(value.substr(value.find('/') + 1)), 2).be(0, 2).data));
        if (name == "gnre")
            return box(name, box("data", Writer().be(0, 8).be(std::stoul(value), 2).data));
        if (name == "cpil")
            return box(name, box("data", Writer().be(21, 4).be(0, 4).be(std::stoul(value), 1).data));
        Writer values; // several, each in a box of its own
        for (size_t at = 0; at <= value.size();) {
            const size_t end = std::min(value.find('|', at), value.size());
            values.bytes(box("data", Writer().be(1, 4).be(0, 4).text(value.substr(at, end - at)).data));
            at = end + 1;
        }
        if (name[0] == '\xA9' || name == "aART" || name == "sonm" || name == "rate" || (name.size() == 4 && name.compare(0, 2, "so") == 0))
            return box(name, values.data);
        return box("----", joined({ box("mean", Writer().be(0, 4).text("com.apple.iTunes").data), box("name", Writer().be(0, 4).text(name).data),
                                    values.data }));
    };
    Writer list;
    if (!shape.note.empty())
        list.bytes(tag("iTunNORM", " 00000000 00000001")).bytes(tag("iTunSMPB", shape.note));
    for (const std::string &one : shape.notes)
        list.bytes(tag(one.substr(0, one.find('=')), one.substr(one.find('=') + 1)));
    Bytes user = shape.loudness;
    if (!list.data.empty())
        user = joined({ user, box("meta", joined({ Bytes(4, 0), handler("mdir"), box("ilst", list.data) })) });
    if (!user.empty())
        user = box("udta", user);
    return box("moov", joined({ box("mvhd", Writer().be(0, 12).be(shape.clock, 4).be(0, 84).data), other, track, user }));
}

inline Bytes makeMp4(const Packed &packed, const Sound &sound, const Shape &shape = {})
{
    const Bytes type = box("ftyp", Writer().text("M4A ").be(0, 4).data);
    Writer inside;
    for (const Bytes &packet : packed.packets)
        inside.bytes(packet);
    if (shape.tablesFirst) {
        const size_t before = type.size() + makeMovie(packed, sound, shape, 0).size();
        return joined({ type, makeMovie(packed, sound, shape, before + 8), box("mdat", inside.data) });
    }
    // The other way round, and with the long way to write a box's size.
    const Bytes media = Writer().be(1, 4).text("mdat").be(inside.data.size() + 16, 8).bytes(inside.data).data;
    return joined({ type, box("free", Bytes(33, 7)), media, makeMovie(packed, sound, shape, type.size() + 41 + 16) });
}

// Where the packets are in a file that ends with them.
inline std::vector<Mark> marksOf(const Packed &packed, const Bytes &file)
{
    std::vector<Mark> marks { { file.size(), 0 } };
    for (const Bytes &packet : packed.packets)
        marks[0].at -= packet.size();
    for (size_t i = 0; i < packed.packets.size(); ++i)
        marks.push_back({ marks.back().at + packed.packets[i].size(), marks.back().frame + packed.frames[i] });
    return marks;
}

// The most that is asked of a file at once tells what was loaded.
struct Asked final : MemoryReader {
    explicit Asked(const Bytes &file, size_t &highest) : MemoryReader(file), most(highest) { }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        most = std::max(most, n);
        return MemoryReader::read(at, to, n);
    }
    size_t &most;
};

} // namespace test
