#pragma once

#include <functional>
#include <memory>

#include "device.h"

namespace srpss_audio {

// The way to a device for somebody who sits in front of a player and listens: their own press on Play opens it, and nothing
// else does. It asks for no Consent, because the press is one. So it is not in the module that tests, tools and scripts
// load: a player's own module has it alone (CMakeLists.txt, SRPSS_AUDIO_LISTENER).
struct Road {
    std::unique_ptr<Devices> devices; // before the press none of them is opened, and none is ever used alone
    std::function<void()> press;      // on Play, by the listener's hand
    double volume = 0.0;              // where every start begins, however loud it was the last time
};
using RoadMaker = Road (*)(std::unique_ptr<Devices> devices);

Road listenersRoad(std::unique_ptr<Devices> devices);

} // namespace srpss_audio
