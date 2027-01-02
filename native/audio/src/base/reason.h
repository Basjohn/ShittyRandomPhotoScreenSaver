#pragma once

#include <cstdint>
#include <string>
#include <utility>

namespace srpss_audio {

// Why something cannot be done or ended early. One plain sentence for the user; no library's error leaves its folder.
// Stopped is no fault of the file: nobody needs the answer any more, and whoever gets it throws it away.
enum class Fault : uint8_t { None, NotThisFormat, Unsupported, Damaged, CutShort, CannotRead, Device, Stopped };

struct Reason {
    Fault fault = Fault::None;
    std::string text;

    bool failed() const { return fault != Fault::None; }
};

inline Reason unknownFormat() { return { Fault::NotThisFormat, "This is not a sound file the player knows." }; }
inline Reason unsupported(std::string text) { return { Fault::Unsupported, std::move(text) }; }
inline Reason damaged(std::string text) { return { Fault::Damaged, std::move(text) }; }
inline Reason damagedHere() { return damaged("The file is damaged here."); }
inline Reason cutShort() { return { Fault::CutShort, "The file ends before the sound does." }; }
inline Reason cannotRead() { return { Fault::CannotRead, "The file cannot be read." }; }
inline Reason noLeave() { return { Fault::Device, "This player was made without the leave to have a device for itself." }; }
inline Reason stopped() { return { Fault::Stopped, "It was stopped." }; }
// Fifteen characters have room in the string itself: there may be no memory for a text either.
inline Reason noMemory(Fault fault = Fault::CannotRead) noexcept { return { fault, "No memory left." }; }

constexpr const char *faultName(Fault fault)
{
    switch (fault) {
    case Fault::NotThisFormat: return "not_this_format";
    case Fault::Unsupported: return "unsupported";
    case Fault::Damaged: return "damaged";
    case Fault::CutShort: return "cut_short";
    case Fault::CannotRead: return "cannot_read";
    case Fault::Device: return "device";
    case Fault::Stopped: return "stopped";
    case Fault::None: break;
    }
    return "";
}

} // namespace srpss_audio
