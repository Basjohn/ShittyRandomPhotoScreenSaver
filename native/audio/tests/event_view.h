#pragma once

#include <cstdint>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <poll.h>
#endif

namespace test {

// The engine's event as another language's program has it: a number the system knows. Whether it is set.
inline bool isSet(intptr_t event)
{
#ifdef _WIN32
    return WaitForSingleObject(reinterpret_cast<HANDLE>(event), 0) == WAIT_OBJECT_0;
#else
    pollfd one { int(event), POLLIN, 0 };
    return poll(&one, 1, 0) == 1;
#endif
}

} // namespace test
