#pragma once

#include <functional>

namespace srpss_audio {

// Does the work on a thread of its own that runs only where nobody else wants the processor much: not the sound, not a
// picture and not another program. The caller waits for it, and gets what it throws. (A thread cannot stand back for a
// while only: Linux lets none return.)
void behind(const std::function<void()> &work);

} // namespace srpss_audio
