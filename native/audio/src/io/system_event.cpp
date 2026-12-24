#include "system_event.h"

#include <stdexcept>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <sys/eventfd.h>
#include <unistd.h>
#endif

namespace srpss_audio {

#ifdef _WIN32

SystemEvent::SystemEvent() : handle_(reinterpret_cast<intptr_t>(CreateEventW(nullptr, TRUE, FALSE, nullptr)))
{
    if (!handle_)
        throw std::runtime_error("the system has no event left");
}
SystemEvent::~SystemEvent() { CloseHandle(reinterpret_cast<HANDLE>(handle_)); }
void SystemEvent::set() { SetEvent(reinterpret_cast<HANDLE>(handle_)); }
void SystemEvent::clear() { ResetEvent(reinterpret_cast<HANDLE>(handle_)); }

#else

SystemEvent::SystemEvent() : handle_(eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK))
{
    if (handle_ < 0)
        throw std::runtime_error("the system has no event left");
}
SystemEvent::~SystemEvent() { close(int(handle_)); }
void SystemEvent::set() { eventfd_write(int(handle_), 1); }
void SystemEvent::clear()
{
    eventfd_t was = 0;
    eventfd_read(int(handle_), &was);
}

#endif

} // namespace srpss_audio
