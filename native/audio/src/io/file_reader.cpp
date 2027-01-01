#include "file_thread.h"
#include "reader.h"

#include <cstring>
#include <unordered_map>

#include "../base/watch.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <cerrno>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace srpss_audio {

namespace {

constexpr size_t kPiece = 256 * 1024;
constexpr uint64_t kAhead = (32 * 1024 * 1024) / kPiece; // pieces
constexpr size_t kKept = (64 * 1024 * 1024) / kPiece;

// A file on a disk: opened for reading only, and in nobody's way.
class DiskFile final : public SystemFile {
public:
    ~DiskFile() override { close(); }

#ifdef _WIN32
    bool open(const std::string &path) override
    {
        std::wstring wide(size_t(MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.data(), int(path.size()), nullptr, 0)),
                          L'\0');
        if (wide.empty())
            return false;
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path.data(), int(path.size()), wide.data(), int(wide.size()));
        // Paths of 260 characters and more need Windows' long form, which takes backslashes only.
        if (wide.size() >= 248 && wide.compare(0, 4, L"\\\\?\\") != 0) {
            std::replace(wide.begin(), wide.end(), L'/', L'\\');
            if (wide.compare(0, 2, L"\\\\") == 0)
                wide = L"\\\\?\\UNC\\" + wide.substr(2);
            else if (wide[1] == L':')
                wide = L"\\\\?\\" + wide;
        }
        handle_ = CreateFileW(wide.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
        LARGE_INTEGER size;
        FILETIME changed;
        if (handle_ == INVALID_HANDLE_VALUE || GetFileType(handle_) != FILE_TYPE_DISK || !GetFileSizeEx(handle_, &size)
            || !GetFileTime(handle_, nullptr, nullptr, &changed))
            return false;
        size_ = uint64_t(size.QuadPart);
        changed_ = int64_t((uint64_t(changed.dwHighDateTime) << 32) | changed.dwLowDateTime);
        return true;
    }
    bool read(uint64_t at, uint8_t *to, size_t n) override
    {
        while (n) {
            OVERLAPPED where = {};
            where.Offset = DWORD(at);
            where.OffsetHigh = DWORD(at >> 32);
            DWORD got = 0;
            if (!ReadFile(handle_, to, DWORD(n), &got, &where) || got == 0)
                return false;
            at += got, to += got, n -= got;
        }
        return true;
    }

private:
    void close()
    {
        if (handle_ != INVALID_HANDLE_VALUE)
            CloseHandle(handle_);
        handle_ = INVALID_HANDLE_VALUE;
    }

    HANDLE handle_ = INVALID_HANDLE_VALUE;
#else
    bool open(const std::string &path) override
    {
        // Not blocking, so that a pipe with a song's name cannot hold the thread before it is refused below.
        file_ = ::open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        struct stat info = {};
        if (file_ < 0 || fstat(file_, &info) != 0 || !S_ISREG(info.st_mode))
            return false;
        size_ = uint64_t(info.st_size);
        changed_ = int64_t(info.st_mtim.tv_sec) * 1'000'000'000 + info.st_mtim.tv_nsec;
        return true;
    }
    bool read(uint64_t at, uint8_t *to, size_t n) override
    {
        while (n) {
            const ssize_t got = pread(file_, to, n, off_t(at));
            if (got < 0 && errno == EINTR)
                continue;
            if (got <= 0)
                return false;
            at += uint64_t(got), to += got, n -= size_t(got);
        }
        return true;
    }

private:
    void close()
    {
        if (file_ >= 0)
            ::close(file_);
        file_ = -1;
    }

    int file_ = -1;
#endif

public:
    uint64_t size() const override { return size_; }

    bool renew(const std::string &path) override
    {
        DiskFile now;
        if (!now.open(path))
            return true;
        if (now.size_ != size_ || now.changed_ != changed_)
            return false;
#ifdef _WIN32
        std::swap(handle_, now.handle_);
#else
        std::swap(file_, now.file_);
#endif
        return true;
    }

private:
    uint64_t size_ = 0;
    int64_t changed_ = 0; // when somebody last wrote to it, as the system counts
};

class FileReader final : public Reader {
public:
    FileReader(std::unique_ptr<SystemFile> file, const std::string &path, std::shared_ptr<FileDrive> drive, const std::atomic<bool> &stop)
        : path_(path), file_(std::move(file), std::move(drive), stop)
    {
    }

    bool open()
    {
        const auto size = std::make_shared<uint64_t>(0); // nothing here may be used by a thread that is left behind
        const bool isOpen = file_.ask([path = path_, size](SystemFile &file) { return file.open(path) && (*size = file.size(), true); });
        size_ = isOpen ? *size : 0;
        return isOpen;
    }

    uint64_t size() const override { return size_; }
    bool failed() const override { return failed_; }
    bool canTry() const override { return tries_ < kTries; }

    bool again() override
    {
        if (!canTry())
            return false;
        ++tries_;
        if (!file_.ask([path = path_](SystemFile &file) { return file.renew(path); })) {
            tries_ = kTries;
            return false;
        }
        failed_ = false;
        return true;
    }

    size_t read(uint64_t at, void *to, size_t n) override
    {
        watch::note();
        if (at >= size())
            return 0;
        n = size_t(std::min<uint64_t>(n, size() - at));
        place_ = at;
        auto *out = static_cast<uint8_t *>(to);
        for (size_t done = 0; done < n;) {
            const uint8_t *piece = held(at / kPiece);
            if (!piece) {
                failed_ = true;
                return done;
            }
            const size_t from = size_t(at % kPiece), part = std::min(n - done, kPiece - from);
            std::memcpy(out + done, piece + from, part);
            done += part, at += part;
        }
        return n;
    }

    bool readAhead() override
    {
        if (failed_ || size() == 0)
            return false;
        const uint64_t first = place_ / kPiece, last = std::min(first + kAhead, (size() - 1) / kPiece);
        for (uint64_t index = first; index <= last; ++index)
            if (!pieces_.contains(index)) {
                if (index != missed_ && held(index))
                    return true;
                missed_ = index; // what is in memory plays on, and this is tried again when it is wanted
                return false;
            }
        return false;
    }

private:
    struct Piece {
        explicit Piece(std::unique_ptr<uint8_t[]> room) : bytes(std::move(room)) { }
        std::unique_ptr<uint8_t[]> bytes;
        uint64_t used = 0;
    };

    // One piece from memory or the disk. The longest unused one makes room.
    const uint8_t *held(uint64_t index)
    {
        auto found = pieces_.find(index);
        if (found == pieces_.end()) {
            if (failed_)
                return nullptr; // a disk that is gone may take its time to say so, every time
            const uint64_t start = index * kPiece;
            const size_t n = size_t(std::min<uint64_t>(kPiece, size() - start));
            const auto room = std::make_shared<Piece>(std::make_unique_for_overwrite<uint8_t[]>(kPiece));
            if (!file_.ask([room, start, n](SystemFile &file) { return file.read(start, room->bytes.get(), n); }))
                return nullptr;
            tries_ = 0;
            if (pieces_.size() >= kKept)
                pieces_.erase(std::min_element(pieces_.begin(), pieces_.end(), [](const auto &a, const auto &b) {
                    return a.second.used < b.second.used;
                }));
            found = pieces_.emplace(index, std::move(*room)).first;
        }
        found->second.used = ++uses_;
        return found->second.bytes.get();
    }

    const std::string path_;
    FileThread file_;
    uint64_t size_ = 0;
    std::unordered_map<uint64_t, Piece> pieces_;
    uint64_t uses_ = 0, place_ = 0;
    uint64_t missed_ = ~uint64_t(0); // the piece that could not be read ahead
    bool failed_ = false;
    int tries_ = 0; // since something could be read
};

} // namespace

std::unique_ptr<Reader> openFile(std::unique_ptr<SystemFile> file, const std::string &path, const std::atomic<bool> &stop, Reason &reason)
{
    const std::shared_ptr<FileDrive> drive = FileDrive::of(path);
    if (!stop.load() && drive->hasTooMany()) {
        reason = { Fault::CannotRead, "The file cannot be read now: its drive does not answer." };
        return nullptr;
    }
    if (!path.empty() && path.find('\0') == std::string::npos) {
        auto reader = std::make_unique<FileReader>(std::move(file), path, drive, stop);
        if (reader->open())
            return reader;
    }
    reason = stop.load() ? stopped() : Reason { Fault::CannotRead, "The file cannot be opened." };
    return nullptr;
}

std::unique_ptr<Reader> openFile(const std::string &path, const std::atomic<bool> &stop, Reason &reason)
{
    return openFile(std::make_unique<DiskFile>(), path, stop, reason);
}

} // namespace srpss_audio
