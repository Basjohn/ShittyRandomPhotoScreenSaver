#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "../base/format.h"
#include "../engine/output.h"

namespace srpss_audio {

// The one place where the core meets a system's sound devices. Behind it lies one thin file per system (wasapi.cpp,
// pulse.cpp) that decides nothing; everything that can be thought out lies in front of it and is proven with a device that
// is only pretended.
enum class Answer : uint8_t {
    Done,
    Woken,   // wait(): somebody wants the thread
    Late,    // wait(): the time was up. Of a whole stream: the device has stopped asking for sound
    Busy,    // another program has it for itself
    Barred,  // the system's settings do not let a program have it for itself
    Unfit,   // not in this format
    Changed, // the stream is over because something about its device was changed. Another one may be opened
    Gone,    // there is no such device, or not any more
    Over,    // what was agreed for this run has been played (Consent)
    Off,     // the system's sound service is not running
    Failed   // anything else
};

// How a device is to be opened.
struct Setup {
    std::string device;
    Format format;       // integers left-justified, as everywhere in the core
    bool packed = false; // 24 bits in three bytes instead of four
    bool alone = false;  // for us only, past the system's mixer
    bool raw = false;    // past the system's effects. Those of the device itself always stay

    bool operator==(const Setup &) const = default;
};

// The frame of a stream that is heard at `time`: how many the device has played by then.
struct Heard {
    int64_t frame = 0;
    int64_t time = 0; // the computer's steady clock, in nanoseconds
};

// One open stream. The render thread's, except wake(), stop() and the end of it, which are the control thread's.
class Stream {
public:
    virtual ~Stream() = default;
    virtual uint32_t block() const = 0; // the most frames it wants at once
    virtual uint32_t holds() const = 0; // the most that lie between write() and the device
    // How many frames can be written now. A stream that wants whole blocks says 0 or block().
    virtual Answer room(uint32_t &frames) = 0;
    virtual Answer write(const void *frames, uint32_t count) = 0;
    virtual Answer start() = 0;
    virtual void stop() = 0;
    virtual Answer wait(uint32_t ms) = 0; // until there may be room again
    virtual void wake() = 0;
    virtual Answer heard(Heard &last) = 0;
    virtual bool named() const { return true; } // the system has taken what Program says of who plays
};

// What a system has. The control thread's; watch() rings from any thread.
class Devices {
public:
    virtual ~Devices() = default;
    virtual bool needsConsent() const = 0; // somebody may hear it, and nobody has agreed to that yet
    // Those that are there now. Reads what the system has written down about them and touches none. Not Done: it could not
    // be read, and `all` is empty.
    virtual Answer list(std::vector<Endpoint> &all) = 0;
    virtual std::string standard() = 0;       // the one the system plays on; empty: none
    virtual bool present(const std::string &device) = 0;
    // Whether sound for it may be asked for past the system's effects: Done, Unfit (not for this device) or Barred (never on
    // this system). It is written down, as the list is. open() has the last word here too.
    virtual Answer bypasses(const std::string &device) = 0;
    // What the system mixes for it. Sound past its effects has a mix of its own.
    virtual Answer mix(const std::string &device, bool raw, Format &format) = 0;
    virtual bool worn(const std::string &device) = 0; // only its wearer hears it, as far as the system knows
    // Whether it would take that alone: Done, Unfit, or why it takes nothing at all. It may be wrong: open() has the last word.
    virtual Answer takes(const Setup &setup) = 0;
    virtual Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) = 0;
    // Rings the bell and counts whenever a device comes, goes or is changed, or another becomes the standard.
    virtual void watch(Bell *bell) = 0;
    virtual uint32_t changes() const = 0;
    virtual int64_t now() const = 0; // the clock of Heard::time
    // Around the time the calling thread feeds a stream: the system is told that it must not be late.
    virtual void enter() = 0;
    virtual void leave() = 0;
};

// What a system is told of whoever plays, for every stream alike, so that its list of volumes shows one entry with a name and
// not the process behind it. An empty text is not told.
struct Program {
    std::string name = "ShittyMusicPlayer";
    bool music = true; // else it is told of no kind
    std::string icon {};  // Windows: a file, perhaps with a comma and the number of the picture in it. Linux: a name from the icon theme
    std::string group {}; // streams that say the same one are one entry. Windows: a GUID in braces. Linux: the program's identity
};

// This computer's. Null: the system gives no way to its sound.
std::unique_ptr<Devices> systemDevices(const Program &program);

} // namespace srpss_audio
