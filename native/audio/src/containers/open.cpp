#include "container.h"

#include <algorithm>

#include "../base/bytes.h"
#include "tags.h"

namespace srpss_audio {

namespace {

// An MP4 or QuickTime file begins with a box: its length, then one of a few names.
bool isBox(const uint8_t *head)
{
    for (const auto &kind : { "ftyp", "moov", "mdat", "free", "skip", "wide", "pnot" })
        if (std::memcmp(head + 4, kind, 4) == 0)
            return true;
    return false;
}

} // namespace

std::unique_ptr<Container> openContainer(Reader &reader, uint64_t part, Contents &contents, Reason &reason, TagListener *also)
{
    Window window(reader);
    // ID3 tags may stand before any of these, more than one of them.
    uint64_t start = 0;
    LoudnessNotes notes;
    for (const uint8_t *tag; (tag = window.at(start, 10)) && std::memcmp(tag, "ID3", 3) == 0;) {
        const uint64_t size = id3Size(tag);
        readId3Tag(window, start, { &notes, also });
        start += size;
    }
    bool behind = false; // whether an APE tag may stand at the end

    static constexpr uint8_t kWma[8] = { 0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11 };
    std::unique_ptr<Container> container;
    reason = unknownFormat();
    if (const uint8_t *head = window.at(start, 12)) {
        if ((isTag(head, "RIFF") || isTag(head, "RF64") || isTag(head, "BW64")) && isTag(head + 8, "WAVE") && start == 0)
            container = makeWavFile(reader);
        else if (isTag(head, "FORM") && (isTag(head + 8, "AIFF") || isTag(head + 8, "AIFC")) && start == 0)
            container = makeAiffFile(reader);
        else if (isTag(head, "fLaC"))
            container = makeFlacFile(reader, start, part), behind = true;
        else if (isTag(head, "OggS"))
            container = makeOggFile(reader, part ? part : start);
        else if (isTag(head, "wvpk"))
            container = makeWavPackFile(reader, start), behind = true;
        else if (isTag(head, "MAC ") || isTag(head, "MACF")) // F: made from floats
            container = makeApeFile(reader, start), behind = true;
        else if (isBox(head))
            container = makeMp4File(reader, start);
        else if (std::memcmp(head, kWma, sizeof kWma) == 0)
            reason = unsupported("WMA files are not supported.");
        else
            container = makeFrameFile(reader, part ? part : start), behind = true; // MP3 and AAC have no mark of their own: it looks for frames
    }
    if (container)
        reason = container->open(contents, also);
    if (container && behind && reason.fault == Fault::NotThisFormat) { // nor has FLAC that was cut out of a stream
        container = makeFlacFile(reader, start, part);
        reason = container->open(contents, also);
    }
    if (container && !reason.failed()) {
        // What the file's own kind of note says counts first, then the APE tag: programs that change an MP3's loudness
        // correct that one.
        LoudnessNotes last;
        if (behind) {
            const uint64_t end = reader.size();
            const TagListeners who { &last, also };
            uint64_t size = readApeTag(window, end, who);
            if (!size && readId3Last(window, end, who))
                size = 128 + readApeTag(window, end - 128, who);
            if (contents.codec == CodecId::WavPack)
                contents.packed -= std::min(contents.packed, size); // it reads block after block, and does not ask for its end
        }
        contents.loudness.add(last.found());
        contents.loudness.add(notes.found());
    }
    if (reader.failed())
        reason = cannotRead();
    if (reason.failed())
        container.reset();
    return container;
}

} // namespace srpss_audio
