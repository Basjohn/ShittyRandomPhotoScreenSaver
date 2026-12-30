#include "behind.h"

#include <exception>
#include <system_error>
#include <thread>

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

void standBack()
{
#ifdef _WIN32
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_LOWEST);
#else
    const sched_param how {};
    pthread_setschedparam(pthread_self(), SCHED_IDLE, &how);
#endif
}

} // namespace

void behind(const std::function<void()> &work)
{
    std::exception_ptr error;
    std::thread thread;
    try {
        thread = std::thread([&] {
            standBack();
            try {
                work();
            } catch (...) {
                error = std::current_exception();
            }
        });
    } catch (const std::system_error &) { // there are too many threads
        work();
        return;
    }
    thread.join();
    if (error)
        std::rethrow_exception(error);
}

} // namespace srpss_audio
