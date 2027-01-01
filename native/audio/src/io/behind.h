#pragma once

#include <functional>
#include <thread>

namespace srpss_audio {

// What the work asks of the system. A test puts a system in its place that refuses.
struct Aside {
    std::thread (*begin)(std::function<void()> work);
    bool (*standBack)(); // for the thread that asks. False: it was not allowed, and stands beside the others
};
extern const Aside kAside;

// Does the work on a thread of its own that runs only where nobody else wants the processor much: not the sound, not a
// picture and not another program. The caller waits for it, and gets what it throws. (A thread cannot stand back for a
// while only: Linux lets none return.) False: it was done, but not behind the others, so whoever has more of it waits until
// nothing plays. If the system has no thread for it, it is not done at all and that is thrown: done by the caller, it
// would stand before the others when there is the least room for it.
bool behind(const std::function<void()> &work, const Aside &aside = kAside);

} // namespace srpss_audio
