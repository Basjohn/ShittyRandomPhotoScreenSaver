#pragma once

#include <cstdint>

namespace srpss_audio {

// An event that the system knows, so that a program in any language can sleep until it is set. It stays set until it is
// cleared, however many are waiting. Not for the render thread: each of these is a call into the system.
//
// Windows: the handle of an event for WaitForSingleObject. Linux: an eventfd, which is set while it can be read.
class SystemEvent {
public:
    SystemEvent(); // throws when the system has none left
    ~SystemEvent();
    SystemEvent(const SystemEvent &) = delete;
    SystemEvent &operator=(const SystemEvent &) = delete;

    void set();
    void clear();
    intptr_t handle() const { return handle_; }

private:
    intptr_t handle_ = 0;
};

} // namespace srpss_audio
