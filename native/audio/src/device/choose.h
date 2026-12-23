#pragma once

#include <functional>
#include <string>
#include <vector>

#include "../base/reason.h"
#include "../engine/output.h"
#include "device.h"

namespace srpss_audio {

// Every decision about devices, as functions of what is known. They call nothing and remember nothing.

// The ways to give a track to a device that is ours alone, the best first. All of the track's speakers come first, then
// its rate, then room for every bit and for what the volume makes of it. Where the device refuses the track's rate, one
// that holds everything comes before one that does not. `shared` is what the system mixes for the device.
std::vector<Setup> offers(const std::string &device, const Format &track, const Format &shared);

// The first of them the device takes. Unfit: none. Any other answer than Done and Unfit ends the search.
Answer pick(const std::vector<Setup> &offered, const std::function<Answer(const Setup &)> &takes, Setup &picked);

// What is known when something has happened to the devices or to the stream.
struct Situation {
    Route route;          // what the user wants
    std::string used;     // the device of the stream
    bool alone = false;   // and how it was opened
    bool present = true;  // that device is still there
    std::string standard; // the one the system plays on now
    Answer trouble = Answer::Done; // what ended the stream; Done: it lives
    bool bared = false;            // only its wearer heard it, and now everybody does: headphones were pulled out of it
    bool remixed = false;          // the system mixes something else for it than what the stream was opened with
};
Output::Step decide(const Situation &now);

// In one sentence for the user. `alone`: the device was asked for ours alone.
Reason told(Answer answer, bool alone);

} // namespace srpss_audio
