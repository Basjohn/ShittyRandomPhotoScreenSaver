#include "door.h"
#include "road.h"

namespace srpss_audio {

Road appsRoad(std::unique_ptr<Devices> devices, double volume)
{
    return { std::make_unique<Door>(std::move(devices), std::make_shared<const std::atomic<bool>>(true)), {}, volume };
}

} // namespace srpss_audio
