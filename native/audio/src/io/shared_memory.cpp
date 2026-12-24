#include "shared_memory.h"

#include <random>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <sddl.h>
#else
#include <climits>
#include <cstdio>
#include <cstring>

#include <dirent.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace srpss_audio {

namespace {

constexpr char kPrefix[] = "srpss_audio_";

std::string newName()
{
    std::random_device random;
    std::string name = kPrefix;
    for (int i = 0; i < 32; ++i)
        name += "0123456789abcdef"[random() & 15];
    return name;
}

Reason noShare() { return { Fault::CannotRead, "The system gives no memory that other programs can see." }; }

#ifdef _WIN32

// Rights for this user alone, and only to read. The program that makes the memory has its own handle to it.
PSECURITY_DESCRIPTOR readable()
{
    HANDLE token = nullptr;
    alignas(TOKEN_USER) unsigned char user[sizeof(TOKEN_USER) + SECURITY_MAX_SID_SIZE];
    DWORD size = sizeof user;
    LPSTR sid = nullptr;
    PSECURITY_DESCRIPTOR descriptor = nullptr;
    if (OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token)) {
        if (GetTokenInformation(token, TokenUser, user, size, &size)
            && ConvertSidToStringSidA(reinterpret_cast<const TOKEN_USER *>(user)->User.Sid, &sid)) {
            const std::string rights = "D:P(A;;0x20005;;;" + std::string(sid) + ")"; // look at it, map it, ask who may
            ConvertStringSecurityDescriptorToSecurityDescriptorA(rights.c_str(), SDDL_REVISION_1, &descriptor, nullptr);
            LocalFree(sid);
        }
        CloseHandle(token);
    }
    return descriptor;
}

#else

// As the system wants to have a name. It takes no memory, for it is needed where nothing may fail.
struct Path {
    explicit Path(const char *name) { std::snprintf(text, sizeof text, "/%s", name); }
    char text[NAME_MAX + 2];
};

// A program that was killed leaves its memory behind, and nothing but a restart of the computer would free it. Whoever still
// lives holds a lock on its own; one that is only just made has no size yet. (The library's own way through a folder ends the
// program when there is no memory for a name.)
void sweep()
{
    DIR *const folder = opendir("/dev/shm");
    if (!folder)
        return;
    while (const dirent *const entry = readdir(folder)) {
        struct stat info = {};
        if (std::strncmp(entry->d_name, kPrefix, sizeof kPrefix - 1) != 0)
            continue;
        const Path path(entry->d_name);
        const int file = shm_open(path.text, O_RDONLY, 0);
        if (file < 0)
            continue;
        if (fstat(file, &info) == 0 && info.st_size > 0 && flock(file, LOCK_EX | LOCK_NB) == 0)
            shm_unlink(path.text);
        ::close(file);
    }
    closedir(folder);
}

#endif

} // namespace

std::unique_ptr<SharedMemory> SharedMemory::make(size_t size, Reason &why)
{
    std::unique_ptr<SharedMemory> memory(new SharedMemory());
    memory->name_ = newName();
#ifdef _WIN32
    if (PSECURITY_DESCRIPTOR descriptor = readable()) {
        SECURITY_ATTRIBUTES rights { sizeof rights, descriptor, FALSE };
        memory->handle_ = CreateFileMappingA(INVALID_HANDLE_VALUE, &rights, PAGE_READWRITE, DWORD(uint64_t(size) >> 32), DWORD(size),
                                             ("Local\\" + memory->name_).c_str());
        LocalFree(descriptor);
        if (memory->handle_)
            memory->data_ = static_cast<std::byte *>(MapViewOfFile(memory->handle_, FILE_MAP_WRITE, 0, 0, size));
    }
#else
    sweep();
    memory->file_ = shm_open(Path(memory->name_.c_str()).text, O_CREAT | O_EXCL | O_RDWR, S_IRUSR);
    // The memory is taken now: if there is too little, the first number written there would end the program.
    if (memory->file_ >= 0 && flock(memory->file_, LOCK_EX | LOCK_NB) == 0 && posix_fallocate(memory->file_, 0, off_t(size)) == 0) {
        void *const mapped = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, memory->file_, 0);
        memory->data_ = mapped == MAP_FAILED ? nullptr : static_cast<std::byte *>(mapped);
    }
#endif
    if (!memory->data_) {
        why = noShare();
        return nullptr;
    }
    memory->bytes_ = size;
    return memory;
}

SharedMemory::~SharedMemory()
{
#ifdef _WIN32
    if (data_)
        UnmapViewOfFile(data_);
    if (handle_)
        CloseHandle(handle_);
#else
    if (data_)
        munmap(data_, bytes_);
    if (file_ >= 0) {
        shm_unlink(Path(name_.c_str()).text);
        ::close(file_);
    }
#endif
}

} // namespace srpss_audio
