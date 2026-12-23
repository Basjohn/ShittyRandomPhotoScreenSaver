#include "container.h"

#include "../base/bytes.h"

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

std::unique_ptr<Container> openContainer(Reader &reader, Contents &contents, Reason &reason)
{
    Window window(reader);
    // ID3 tags may stand before any of these, more than one of them.
    uint64_t start = 0;
    for (const uint8_t *tag; (tag = window.at(start, 10)) && std::memcmp(tag, "ID3", 3) == 0;) {
        const uint32_t size = (uint32_t(tag[6] & 0x7F) << 21) | (uint32_t(tag[7] & 0x7F) << 14)
            | (uint32_t(tag[8] & 0x7F) << 7) | uint32_t(tag[9] & 0x7F);
        start += 10 + uint64_t(size) + ((tag[5] & 0x10) ? 10 : 0);
    }

    std::unique_ptr<Container> container;
    if (const uint8_t *head = window.at(start, 12)) {
        if ((isTag(head, "RIFF") || isTag(head, "RF64") || isTag(head, "BW64")) && isTag(head + 8, "WAVE") && start == 0)
            container = makeWavFile(reader);
        else if (isTag(head, "FORM") && (isTag(head + 8, "AIFF") || isTag(head + 8, "AIFC")) && start == 0)
            container = makeAiffFile(reader);
        else if (isTag(head, "fLaC"))
            container = makeFlacFile(reader, start);
        else if (isTag(head, "OggS"))
            container = makeOggFile(reader, start);
        else if (isTag(head, "wvpk"))
            container = makeWavPackFile(reader, start);
        else if (isBox(head))
            container = makeMp4File(reader, start);
        else
            container = makeMp3File(reader, start); // MP3 has no mark of its own: it looks for its frames
    }
    if (container)
        reason = container->open(contents);
    else
        reason = unknownFormat();
    if (reader.failed())
        reason = cannotRead();
    if (reason.failed())
        container.reset();
    return container;
}

} // namespace srpss_audio
