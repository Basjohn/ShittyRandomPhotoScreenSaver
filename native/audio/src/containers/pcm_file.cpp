// WAV (with RF64 and BW64 for files over 4 GB) and AIFF (with AIFF-C): chunks around unpacked samples.
#include "container.h"

#include <cmath>

#include "../base/bytes.h"
#include "../codecs/pcm/pcm.h"
#include "tags.h"

namespace srpss_audio {

namespace {

constexpr int64_t kPacketFrames = 4096;
constexpr uint64_t kMostFrames = uint64_t(1) << 40; // weeks: a length beyond it is no length
constexpr int kMostBehind = 64;                     // chunks behind the sound that are looked at

class PcmFile : public Container {
public:
    explicit PcmFile(Reader &reader) : reader_(reader), window_(reader) { }

    Step next(Packet &packet, Reason &reason) override
    {
        const int64_t wanted = std::min(kPacketFrames, frames_ - frame_);
        if (wanted <= 0)
            return Step::End;
        packet = { std::move(packet.data), frame_ };
        packet.data.resize(size_t(wanted) * frameBytes_);
        const size_t got = reader_.read(dataAt_ + uint64_t(frame_) * frameBytes_, packet.data.data(), packet.data.size());
        if (reader_.failed()) {
            reason = cannotRead();
            return Step::Failed;
        }
        packet.frames = int64_t(got / frameBytes_);
        packet.data.resize(size_t(packet.frames) * frameBytes_);
        frame_ += packet.frames;
        return packet.frames ? Step::Packet : Step::End;
    }

    Reason seek(int64_t frame) override
    {
        frame_ = frame;
        return {};
    }

protected:
    Reason describe(Contents &contents, const PcmLayout &layout, Format format, uint64_t dataAt, uint64_t dataBytes)
    {
        format.type = layout.type();
        if (!format.usable() || !layout.usable())
            return unsupported("This kind of unpacked sound is not supported.");
        frameBytes_ = uint32_t(layout.bytes) * format.channels;
        dataAt_ = dataAt;
        // The head of a file that was cut off, or never finished, may claim more than there is. A byte that belongs to no
        // whole frame is no sound, and nobody misses it.
        const uint64_t there = reader_.size() - std::min(dataAt, reader_.size());
        frames_ = int64_t(std::min(std::min(dataBytes, there) / frameBytes_, kMostFrames));
        contents = { CodecId::Pcm, layout.setup(), format, 0, frames_, uint64_t(frames_) * frameBytes_,
                     dataBytes / frameBytes_ > there / frameBytes_ ? cutShort() : Reason {} };
        contents.loudness = notes_.found();
        return {};
    }

    Reader &reader_;
    Window window_;
    LoudnessNotes notes_;

private:
    uint64_t dataAt_ = 0;
    uint32_t frameBytes_ = 1;
    int64_t frames_ = 0, frame_ = 0;
};

class WavFile final : public PcmFile {
public:
    using PcmFile::PcmFile;

    Reason open(Contents &contents, TagListener *also) override
    {
        const TagListeners who { &notes_, also };
        PcmLayout layout;
        Format format;
        Reason reason;
        bool described = false, found = false;
        uint64_t dataAt = 0, dataBytes = 0, longData = 0;
        int behind = 0;
        for (uint64_t at = 12; !(described && found) || ++behind <= kMostBehind;) {
            const uint8_t *head = window_.at(at, 8);
            if (!head)
                break;
            const uint64_t body = at + 8;
            uint64_t size = le32(head + 4);
            if (isTag(head, "ds64") && size >= 16) {
                if (const uint8_t *p = window_.at(body, 16))
                    longData = le64(p + 8);
            } else if (isTag(head, "fmt ") && !described) {
                reason = readFormat(body, size, layout, format);
                if (reason.failed())
                    return reason;
                described = true;
            } else if (isTag(head, "data") && !found) {
                // A program that could not go back to fill in the length leaves all ones or none: the sound goes to the
                // end. It has none only if the file's own length, in front of everything, says that it goes on behind that.
                const uint8_t *file = size == 0 ? window_.at(0, 8) : nullptr;
                if (size == 0xFFFFFFFFu || (file && uint64_t(le32(file + 4)) + 8 <= body))
                    size = longData ? longData : reader_.size() - body;
                found = true, dataAt = body, dataBytes = size;
            } else if (isTag(head, "id3 ") || isTag(head, "ID3 ")) {
                readId3Tag(window_, body, who);
            } else if (isTag(head, "LIST")) {
                readInfo(window_, body, body + std::min(size, reader_.size() - body), who);
            } else if (isTag(head, "bext")) {
                readBroadcast(body, size);
            }
            if (size > reader_.size() - body)
                break;
            at = body + size + (size & 1);
        }
        if (!described || !found)
            return damaged("The file has no sound in it, or its description is missing.");
        if (wider_ > 0) {
            const Below below = lookBelow(dataAt, dataBytes, wider_, uint32_t(wider_ - layout.bytes));
            if (below == Below::Used && surely_)
                return saysTwoThings();
            if (below == Below::Empty || (below == Below::Unknown && surely_))
                layout.bytes = wider_;
        }
        return describe(contents, layout, format, dataAt, dataBytes);
    }

private:
    static Reason saysTwoThings() { return unsupported("This WAV file says two things about how its sound is stored."); }

    // Whole numbers that lie in more bytes than they need leave the lower ones empty. Floats under the same description, as
    // some old programs are said to have written them, do not, and neither do numbers that lie closely after all.
    enum class Below : uint8_t { Unknown, Empty, Used }; // Unknown: only silence was found
    Below lookBelow(uint64_t at, uint64_t size, uint32_t bytes, uint32_t lower)
    {
        constexpr uint64_t kPlaces = 16; // all over the sound: quiet floats may look like whole numbers
        std::vector<uint8_t> part(size_t(4096) * bytes);
        const uint64_t samples = std::min(size, reader_.size() - at) / bytes;
        Below found = Below::Unknown;
        for (uint64_t i = 0; i < kPlaces; ++i) {
            const uint64_t first = samples * i / kPlaces;
            const size_t wanted = size_t(std::min<uint64_t>(part.size(), (samples - first) * bytes));
            const size_t got = reader_.read(at + first * bytes, part.data(), wanted);
            for (size_t k = 0; k < got; ++k)
                if (part[k] != 0) {
                    if (k % bytes < lower)
                        return Below::Used;
                    found = Below::Empty;
                }
        }
        return found;
    }

    // A broadcaster's description (EBU Tech 3285): from its second version on with the loudness in LUFS and the highest
    // level between the samples in dB, both a hundredfold.
    void readBroadcast(uint64_t at, uint64_t size)
    {
        const uint8_t *p = size >= 418 ? window_.at(at, 418) : nullptr;
        if (!p || le16(p + 346) < 2)
            return;
        const int loudness = int16_t(le16(p + 412)), peak = int16_t(le16(p + 416));
        if (loudness < 0 && loudness > -7000)
            notes_.said.track.note(Loudness::Source::Broadcast, -18.0 - loudness / 100.0);
        if (loudness < 0 && peak > -7000 && peak < 7000)
            notes_.said.track.notePeak(std::pow(10.0, peak / 2000.0));
    }

    Reason readFormat(uint64_t at, uint64_t size, PcmLayout &layout, Format &format)
    {
        const uint8_t *p = size >= 16 ? window_.at(at, 16) : nullptr;
        if (!p)
            return damaged("The description of the sound is damaged.");
        uint32_t kind = le16(p);
        const uint32_t bits = le16(p + 14);
        format.channels = le16(p + 2);
        format.rate = le32(p + 4);
        format.bits = bits;
        format.layout = usualLayout(format.channels);
        if (kind == 0xFFFE) {
            static constexpr uint8_t kFamily[14]
                = { 0, 0, 0, 0, 0x10, 0, 0x80, 0, 0, 0xAA, 0, 0x38, 0x9B, 0x71 };
            p = size >= 40 ? window_.at(at, 40) : nullptr;
            if (!p)
                return damaged("The description of the sound is damaged.");
            if (std::memcmp(p + 26, kFamily, sizeof kFamily) != 0)
                return unsupported("This kind of unpacked sound is not supported.");
            kind = le16(p + 24);
            if (const uint32_t valid = le16(p + 18); valid > 0 && valid <= bits)
                format.bits = valid;
            format.layout = le32(p + 20);
        }
        layout = { PcmKind::Signed, uint8_t(std::min((bits + 7) / 8, 255u)), false };
        // How far one frame lies from the next is said twice more. Where that is further than the bits need, whole numbers
        // lie in the upper ones of more bytes, or a field is wrong. Read the wrong way the file is nothing but loud noise,
        // so the samples are asked, once it is known where they are.
        const uint32_t block = le16(p + 12), closely = layout.bytes * format.channels;
        if ((kind == 1 || kind == 3) && block > 0 && block != closely) {
            wider_ = layout.bytes;
            while (kind == 1 && wider_ > 1 && wider_ < 4 && wider_ * format.channels != block)
                ++wider_;
            if (wider_ * format.channels != block)
                wider_ = 0;
            surely_ = le32(p + 8) != uint64_t(format.rate) * closely;
            if (surely_ && wider_ == 0)
                return saysTwoThings();
        }
        switch (kind) {
        case 1: layout.kind = layout.bytes == 1 ? PcmKind::Unsigned : PcmKind::Signed; break;
        case 3: layout.kind = PcmKind::Float; break;
        case 6: layout.kind = PcmKind::ALaw, format.bits = 16; break;
        case 7: layout.kind = PcmKind::MuLaw, format.bits = 16; break;
        default: return unsupported("This WAV file holds a packed kind of sound that is not supported.");
        }
        return {};
    }

    uint8_t wider_ = 0;   // the bytes of a sample by the size of a frame, if the bits need fewer. 0: nothing else is said
    bool surely_ = false; // and the bytes a second do not speak for the bits either
};

class AiffFile final : public PcmFile {
public:
    using PcmFile::PcmFile;

    Reason open(Contents &contents, TagListener *also) override
    {
        const TagListeners who { &notes_, also };
        const uint8_t *form = window_.at(0, 12);
        const bool packed = form && isTag(form + 8, "AIFC");
        PcmLayout layout;
        Format format;
        bool described = false, found = false;
        bool isTold = false; // the chunk before this one belongs to the same tag, which is all of them
        uint64_t dataAt = 0, dataBytes = 0, frames = 0;
        int behind = 0;
        for (uint64_t at = 12; !(described && found) || ++behind <= kMostBehind;) {
            const uint8_t *head = window_.at(at, 8);
            if (!head)
                break;
            const bool common = isTag(head, "COMM") && !described, sound = isTag(head, "SSND") && !found;
            const bool tag = isTag(head, "ID3 ") || isTag(head, "id3 ");
            const std::string name(reinterpret_cast<const char *>(head), 4);
            const uint64_t body = at + 8;
            uint64_t size = be32(head + 4);
            if (common) {
                const uint32_t needed = packed ? 22 : 18;
                const uint8_t *p = size >= needed ? window_.at(body, needed) : nullptr;
                if (!p)
                    return damaged("The description of the sound is damaged.");
                format.channels = be16(p);
                frames = be32(p + 2);
                format.bits = be16(p + 6);
                format.rate = readRate(p + 8);
                format.layout = format.channels <= 2 ? usualLayout(format.channels) : 0;
                layout = { PcmKind::Signed, uint8_t(std::min((format.bits + 7) / 8, 255u)), true };
                if (packed && !readPacking(p + 18, layout, format))
                    return unsupported("This AIFF file holds a packed kind of sound that is not supported.");
                described = true;
            } else if (sound) {
                // As in a WAV file: a program that could not go back to fill in the lengths leaves all ones or none, and the
                // sound goes to the end. It has none only if the file's own length says that it goes on behind that.
                const uint8_t *file = size <= 8 ? window_.at(0, 8) : nullptr;
                if (size == 0xFFFFFFFFu || (file && be32(file + 4) <= body))
                    size = reader_.size() - body;
                const uint8_t *p = size >= 8 ? window_.at(body, 8) : nullptr;
                if (!p)
                    return damaged("The file has no sound in it.");
                const uint64_t skipped = 8 + uint64_t(be32(p));
                if (skipped > size)
                    return damaged("The description of the sound is damaged.");
                found = true, dataAt = body + skipped, dataBytes = size - skipped;
            } else if (tag) {
                readId3Tag(window_, body, who);
                isTold = false;
            } else if (name != "COMM") {
                if (!std::exchange(isTold, true))
                    who.begin(TagKind::Chunks);
                if (const uint8_t *p = who.wants(name, size) ? window_.at(body, size_t(size)) : nullptr)
                    who.note(name, { reinterpret_cast<const char *>(p), size_t(size) });
            }
            if (size > reader_.size() - body)
                break;
            at = body + size + (size & 1);
        }
        if (!described || (!found && frames > 0))
            return damaged("The file has no sound in it, or its description is missing.");
        // The frame count and the chunk's size each say how much there is; the smaller one is there. A count of none beside
        // sound was never filled in.
        const uint64_t most = frames ? frames * layout.bytes * format.channels : dataBytes;
        return describe(contents, layout, format, dataAt, std::min(dataBytes, most));
    }

private:
    // An 80 bit float, the way AIFF has written rates since 1988.
    static uint32_t readRate(const uint8_t *p)
    {
        const int exponent = int(be16(p) & 0x7FFF) - 16383 - 63;
        const double rate = (p[0] & 0x80) ? 0.0 : std::ldexp(double(be64(p + 2)), std::clamp(exponent, -200, 200));
        return rate >= 1.0 && rate <= double(kMostRate) ? uint32_t(std::lround(rate)) : 0;
    }

    static bool readPacking(const uint8_t *kind, PcmLayout &layout, Format &format)
    {
        const auto is = [kind](const char (&a)[5], const char (&b)[5]) { return isTag(kind, a) || isTag(kind, b); };
        if (is("NONE", "twos"))
            return true;
        if (isTag(kind, "sowt"))
            layout.bigEndian = false;
        else if (isTag(kind, "raw "))
            layout.kind = PcmKind::Unsigned;
        else if (isTag(kind, "in24"))
            layout.bytes = 3, format.bits = 24;
        else if (isTag(kind, "in32"))
            layout.bytes = 4, format.bits = 32;
        else if (is("fl32", "FL32"))
            layout = { PcmKind::Float, 4, true }, format.bits = 32;
        else if (is("fl64", "FL64"))
            layout = { PcmKind::Float, 8, true }, format.bits = 64;
        else if (is("alaw", "ALAW"))
            layout = { PcmKind::ALaw, 1, true }, format.bits = 16;
        else if (is("ulaw", "ULAW"))
            layout = { PcmKind::MuLaw, 1, true }, format.bits = 16;
        else
            return false;
        return true;
    }
};

} // namespace

std::unique_ptr<Container> makeWavFile(Reader &reader) { return std::make_unique<WavFile>(reader); }
std::unique_ptr<Container> makeAiffFile(Reader &reader) { return std::make_unique<AiffFile>(reader); }

} // namespace srpss_audio
