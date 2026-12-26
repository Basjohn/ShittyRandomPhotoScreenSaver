#pragma once

#include <cstring>

#include "../src/base/bytes.h"
#include "support.h"

namespace test {

// Takes the checksums of WavPack's blocks away, so that damage gets through to what lies behind them. A block says in its
// flags that it has one, and it is the last thing in it: two bytes of name and length, then four of sum. Nobody reads what
// is named 0.
inline void withoutChecksums(Bytes &file)
{
    for (size_t at = 0; at + 38 <= file.size(); ++at) {
        if (std::memcmp(file.data() + at, "wvpk", 4) != 0)
            continue;
        file[at + 27] = uint8_t(file[at + 27] & ~0x10);
        const size_t end = at + 8 + srpss_audio::le32(file.data() + at + 4);
        if (end >= at + 38 && end <= file.size() && file[end - 6] == 0x2F)
            file[end - 6] = 0;
    }
}

} // namespace test
