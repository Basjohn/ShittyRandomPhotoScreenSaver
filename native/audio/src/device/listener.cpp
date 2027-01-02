#include "door.h"
#include "road.h"

namespace srpss_audio {

namespace {

constexpr double kFirstVolume = 0.01; // -40 dB: soft, whatever comes

} // namespace

Road listenersRoad(std::unique_ptr<Devices> devices, bool alone)
{
    const auto pressed = std::make_shared<std::atomic<bool>>(false);
    return { std::make_unique<Door>(std::move(devices), pressed, alone), [pressed] { pressed->store(true); }, kFirstVolume, alone };
}

} // namespace srpss_audio
