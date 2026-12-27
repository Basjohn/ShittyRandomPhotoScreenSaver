#pragma once

#include <functional>
#include <memory>

#include "device.h"

namespace srpss_audio {

// The ways to a device that ask for no Consent. The module that tests, tools and scripts load has none of them. Each is one
// source file more, which one module of its own compiles in (CMakeLists.txt), and none ever uses a device alone.
struct Road {
    std::unique_ptr<Devices> devices;
    std::function<void()> press; // empty: nobody has to
    double volume = 0.0;         // where every start begins
};

// SRPSS_AUDIO_LISTENER: for somebody who sits in front of a player and listens. Their own press on Play is the consent, and
// before it no device is opened. It begins softly, however loud it was the last time.
Road listenersRoad(std::unique_ptr<Devices> devices);

// SRPSS_AUDIO_APP_SOUND: for the short sounds of an app, which it plays when it wants to, each at a volume it knows before.
// Whether this process may at all is the host's to decide, and it does so before it asks for such an engine
// (core/audio/admission.py).
Road appsRoad(std::unique_ptr<Devices> devices, double volume);

// Those that a module has.
struct Roads {
    decltype(&listenersRoad) listener = nullptr;
    decltype(&appsRoad) app = nullptr;
};

} // namespace srpss_audio
