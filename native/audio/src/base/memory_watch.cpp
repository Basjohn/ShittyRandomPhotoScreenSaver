// The core's own way to take memory, so that the render thread cannot do it unseen (watch.h). Left out of builds with a
// memory checker, which brings its own.
#include <algorithm>
#include <cstdlib>
#include <new>

#include "watch.h"

void *operator new(std::size_t size)
{
    srpss_audio::watch::largest = std::max(srpss_audio::watch::largest, size);
    srpss_audio::watch::taken += size;
    srpss_audio::watch::note();
    if (void *memory = srpss_audio::watch::isShort() ? nullptr : std::malloc(size ? size : 1))
        return memory;
    throw std::bad_alloc();
}

void operator delete(void *memory) noexcept
{
    if (memory)
        srpss_audio::watch::note();
    std::free(memory);
}

void operator delete(void *memory, std::size_t) noexcept { operator delete(memory); }
