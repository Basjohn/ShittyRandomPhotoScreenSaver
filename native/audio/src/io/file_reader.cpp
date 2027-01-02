#include "file_name.h"
#include "file_thread.h"
#include "reader.h"

#include <algorithm>
#include <cstring>
#include <iterator>
#include <map>
#include <optional>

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

// A file is asked for in so many of these at once: one where somebody looks at a place, as many more as lie in front of it
// where he reads on, and the most at once for a song that plays. So a look at a file's tags and at its end costs little, and a
// song comes in long pieces.
constexpr size_t kUnit = 64 * 1024;
constexpr uint64_t kAtOnce = 4;
constexpr uint64_t kAhead = (32 * 1024 * 1024) / kUnit;
constexpr uint64_t kKept = (64 * 1024 * 1024) / kUnit;

// A file on a disk: opened for reading only, and in nobody's way.
class DiskFile final : public SystemFile {
public:
    ~DiskFile() override { close(); }

#ifdef _WIN32
    bool open(const std::string &path) override
    {
        const std::optional<std::u16string> said = wideName(path);
        if (!said)
            return false;
        const std::u16string whole = longName(*said, standsIn());
        const std::wstring wide(whole.begin(), whole.end());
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
    // The folder that a name counts from which says none.
    static std::u16string standsIn()
    {
        std::wstring folder(GetCurrentDirectoryW(0, nullptr), L'\0');
        const DWORD letters = GetCurrentDirectoryW(DWORD(folder.size()), folder.data());
        return letters < folder.size() ? std::u16string(folder.begin(), folder.begin() + ptrdiff_t(letters)) : std::u16string();
    }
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
            const uint8_t *unit = held(at / kUnit);
            if (!unit) {
                failed_ = true;
                return done;
            }
            const size_t from = size_t(at % kUnit), part = std::min(n - done, kUnit - from);
            std::memcpy(out + done, unit + from, part);
            done += part, at += part;
        }
        return n;
    }

    bool readAhead() override
    {
        if (failed_ || size() == 0)
            return false;
        const uint64_t last = std::min(place_ / kUnit + kAhead, lastUnit());
        for (uint64_t index = place_ / kUnit; index <= last;) {
            if (const Piece *piece = pieceOf(index)) {
                index = piece->first + piece->count;
                continue;
            }
            if (index != missed_ && fetched(index, kAtOnce))
                return true;
            missed_ = index; // what is in memory plays on, and this is tried again when it is wanted
            return false;
        }
        return false;
    }

    uint64_t taken() const override { return taken_; }

private:
    struct Piece {
        uint64_t first = 0, count = 0; // units
        std::unique_ptr<uint8_t[]> bytes {};
        uint64_t used = 0;
    };

    uint64_t lastUnit() const { return (size() - 1) / kUnit; }

    // The piece in memory that has this unit.
    Piece *pieceOf(uint64_t index)
    {
        auto after = pieces_.upper_bound(index);
        if (after == pieces_.begin())
            return nullptr;
        Piece &piece = std::prev(after)->second;
        return index < piece.first + piece.count ? &piece : nullptr;
    }

    // One unit from memory or the disk.
    const uint8_t *held(uint64_t index)
    {
        Piece *piece = pieceOf(index);
        if (!piece) {
            uint64_t before = 0;
            while (before < kAtOnce && before < index && pieceOf(index - before - 1))
                ++before;
            piece = fetched(index, std::max<uint64_t>(before, 1));
        }
        if (!piece)
            return nullptr;
        piece->used = ++uses_;
        return piece->bytes.get() + size_t(index - piece->first) * kUnit;
    }

    // A piece from the disk that begins with this unit, of so many at most. Those that were not used for the longest time make room.
    Piece *fetched(uint64_t index, uint64_t most)
    {
        if (failed_)
            return nullptr; // a disk that is gone may take its time to say so, every time
        uint64_t count = 1;
        while (count < most && index + count <= lastUnit() && !pieceOf(index + count))
            ++count;
        const uint64_t start = index * kUnit;
        const size_t n = size_t(std::min<uint64_t>(count * kUnit, size() - start));
        const auto room = std::make_shared<Piece>(Piece { index, count, std::make_unique_for_overwrite<uint8_t[]>(n) });
        if (!file_.ask([room, start, n](SystemFile &file) { return file.read(start, room->bytes.get(), n); }))
            return nullptr;
        tries_ = 0;
        taken_ += n;
        while (held_ + count > kKept) {
            const auto oldest = std::min_element(pieces_.begin(), pieces_.end(), [](const auto &one, const auto &other) {
                return one.second.used < other.second.used;
            });
            held_ -= oldest->second.count;
            pieces_.erase(oldest);
        }
        room->used = ++uses_;
        Piece *const piece = &pieces_.emplace(index, std::move(*room)).first->second;
        held_ += count;
        return piece;
    }

    const std::string path_;
    FileThread file_;
    uint64_t size_ = 0;
    std::map<uint64_t, Piece> pieces_; // by the unit each begins with
    uint64_t held_ = 0;  // units in them
    uint64_t taken_ = 0; // bytes
    uint64_t uses_ = 0, place_ = 0;
    uint64_t missed_ = ~uint64_t(0); // the unit that could not be read ahead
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
