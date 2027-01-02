#pragma once

#include <string>

#include "device.h"

namespace srpss_audio {

// Where a system takes down who plays. Each of the three says whether it was taken.
class Nameplate {
public:
    virtual ~Nameplate() = default;
    virtual bool name(const std::string &text) = 0;
    virtual bool icon(const std::string &text) = 0;
    virtual bool group(const std::string &text) = 0;
};

// Tells it all that the program says of itself. An empty text is not told, and a refusal keeps nothing behind it from being
// told. True: nothing was refused.
inline bool introduce(Nameplate &plate, const Program &program)
{
    const bool named = program.name.empty() || plate.name(program.name);
    const bool shown = program.icon.empty() || plate.icon(program.icon);
    const bool grouped = program.group.empty() || plate.group(program.group);
    return named && shown && grouped;
}

} // namespace srpss_audio
