#pragma once

#include <memory>
#include <string>

#include "device.h"

namespace srpss_audio {

// The devices of a PulseAudio server; systemDevices(program) asks for the user's own, which has no name. Null: there is no
// client library. Nothing in the product names a server.
std::unique_ptr<Devices> pulseDevices(const std::string &server, const Program &program);

} // namespace srpss_audio
