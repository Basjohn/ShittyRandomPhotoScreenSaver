#include "behind.h"

#include <atomic>
#include <exception>
#include <stdexcept>
#include <system_error>
#include <utility>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <pthread.h>
#include <sched.h>
#endif

namespace srpss_audio {

namespace {

bool standBack()
{
#ifdef _WIN32
    return SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_LOWEST) != 0;
#else
    const sched_param how {};
    return pthread_setschedparam(pthread_self(), SCHED_IDLE, &how) == 0;
#endif
}

} // namespace

const Aside kAside { [](std::function<void()> work) { return std::thread(std::move(work)); }, standBack };

bool behind(const std::function<void()> &work, const Aside &aside)
{
    std::exception_ptr error;
    std::thread thread;
    bool isBehind = false;
    try {
        thread = aside.begin([&] {
            isBehind = aside.standBack();
            try {
                work();
            } catch (...) {
                error = std::current_exception();
            }
        });
    } catch (const std::system_error &) {
        throw std::runtime_error("The system has no thread for it now.");
    }
    thread.join();
    if (error)
        std::rethrow_exception(error);
    return isBehind;
}

} // namespace srpss_audio
