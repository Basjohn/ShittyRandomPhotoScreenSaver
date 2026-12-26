#pragma once

#include "flac_frames.h"
#include "ogg.h"
#include "wavpack_blocks.h"

namespace test {

// FLAC inside Ogg: every packet that lies on one page is a frame of its own. Then the pages.
inline void mendFlacInPages(Bytes &file)
{
    for (size_t at = 0; at + 27 <= file.size(); ++at) {
        if (std::memcmp(file.data() + at, "OggS", 4) != 0)
            continue;
        const size_t segments = file[at + 26];
        for (size_t i = 0, from = at + 27 + segments, to = from; i < segments && at + 27 + i < file.size(); ++i) {
            const size_t n = file[at + 27 + i];
            to += n;
            if (n == 255)
                continue;
            if (to > file.size())
                break;
            Bytes packet(file.begin() + ptrdiff_t(from), file.begin() + ptrdiff_t(to));
            mendFlac(packet);
            std::copy(packet.begin(), packet.end(), file.begin() + ptrdiff_t(from));
            from = to;
        }
    }
    mendPages(file);
}

// Makes the checksums of any file right again, or takes them away, whatever kind it is by its own marks.
inline void mend(Bytes &file)
{
    const auto has = [&file](std::string_view mark) { return std::search(file.begin(), file.end(), mark.begin(), mark.end()) != file.end(); };
    if (has("OggS"))
        has("\x7F" "FLAC") ? mendFlacInPages(file) : mendPages(file);
    else if (has("wvpk"))
        withoutChecksums(file);
    else if (has("fLaC"))
        mendFlac(file);
}

} // namespace test
