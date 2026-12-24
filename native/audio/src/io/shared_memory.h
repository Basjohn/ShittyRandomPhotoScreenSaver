#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>

#include "../base/reason.h"

namespace srpss_audio {

// Memory with a name nobody can guess, full of zeros. Other programs of the same user can open it for reading, nobody for
// writing. Whoever has it open keeps it, but with this object its name is gone.
//
// Windows: OpenFileMapping with FILE_MAP_READ. Linux: a file of that name in /dev/shm.
class SharedMemory {
public:
    static std::unique_ptr<SharedMemory> make(size_t size, Reason &why); // null: there is none, and why
    ~SharedMemory();
    SharedMemory(const SharedMemory &) = delete;
    SharedMemory &operator=(const SharedMemory &) = delete;

    std::byte *data() const { return data_; }
    size_t bytes() const { return bytes_; }
    const std::string &name() const { return name_; }

private:
    SharedMemory() = default;

    std::string name_;
    std::byte *data_ = nullptr;
    size_t bytes_ = 0;
#ifdef _WIN32
    void *handle_ = nullptr;
#else
    int file_ = -1; // locked, so that whoever comes later can tell what a program that was killed has left behind
#endif
};

} // namespace srpss_audio
