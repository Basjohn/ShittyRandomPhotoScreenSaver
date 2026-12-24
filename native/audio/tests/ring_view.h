#pragma once

#include <atomic>
#include <cmath>
#include <cstring>
#include <ctime>
#include <string>
#include <vector>

#include "../src/ring_layout.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace test {

// A look at the sound as another program has it: it knows the memory's name and ring_layout.h, and it may only read.
class View {
public:
    struct Header {
        srpss_audio::ring::Now now;
        srpss_audio::ring::Lane lane;

        // The frame that is heard at this time, or would be if the clock did not stand.
        int64_t place(int64_t time) const
        {
            return now.frame + int64_t(std::floor(double(time - now.heard) * now.pace * 1e-9 + 0.5));
        }
        bool stands(int64_t time) const
        {
            return !now.open || now.pace == 0.0 || time - now.renewed > srpss_audio::ring::kDeadAfter;
        }
        double level(int64_t frame) const
        {
            if (frame < now.since || frame >= now.until || frame >= lane.written)
                return 0.0;
            if (frame >= now.fadeBegins + now.fadeFrames)
                return now.fadeTo;
            return frame <= now.fadeBegins ? now.fadeFrom
                                           : now.fadeFrom + (now.fadeTo - now.fadeFrom) * double(frame - now.fadeBegins) / double(now.fadeFrames);
        }
    };

    // The computer's own counter in nanoseconds: what a reader in another program calls now.
    static int64_t clock()
    {
#ifdef _WIN32
        LARGE_INTEGER ticks = {}, second = {};
        QueryPerformanceFrequency(&second);
        QueryPerformanceCounter(&ticks);
        return ticks.QuadPart / second.QuadPart * 1000000000 + ticks.QuadPart % second.QuadPart * 1000000000 / second.QuadPart;
#else
        timespec is = {};
        clock_gettime(CLOCK_MONOTONIC, &is);
        return int64_t(is.tv_sec) * 1000000000 + is.tv_nsec;
#endif
    }

    explicit View(const std::string &name)
    {
#ifdef _WIN32
        if (HANDLE handle = OpenFileMappingA(FILE_MAP_READ, FALSE, ("Local\\" + name).c_str())) {
            data_ = static_cast<const std::byte *>(MapViewOfFile(handle, FILE_MAP_READ, 0, 0, 0));
            CloseHandle(handle);
        }
#else
        const int file = shm_open(("/" + name).c_str(), O_RDONLY, 0);
        struct stat info = {};
        if (file >= 0 && fstat(file, &info) == 0) {
            bytes_ = size_t(info.st_size);
            void *const mapped = mmap(nullptr, bytes_, PROT_READ, MAP_SHARED, file, 0);
            data_ = mapped == MAP_FAILED ? nullptr : static_cast<const std::byte *>(mapped);
        }
        if (file >= 0)
            ::close(file);
#endif
    }
    ~View()
    {
#ifdef _WIN32
        if (data_)
            UnmapViewOfFile(data_);
#else
        if (data_)
            munmap(const_cast<std::byte *>(data_), bytes_);
#endif
    }
    View(const View &) = delete;
    View &operator=(const View &) = delete;

    bool there() const { return data_ != nullptr; }
    // Whether a program of this user may change what lies there.
    static bool writable(const std::string &name)
    {
#ifdef _WIN32
        HANDLE handle = OpenFileMappingA(FILE_MAP_WRITE, FALSE, ("Local\\" + name).c_str());
        if (handle)
            CloseHandle(handle);
        return handle != nullptr;
#else
        const int file = shm_open(("/" + name).c_str(), O_RDWR, 0);
        if (file >= 0)
            ::close(file);
        return file >= 0;
#endif
    }

    srpss_audio::ring::Head head() const { return record<srpss_audio::ring::Head>(0); }
    Header header() const
    {
        for (;;) {
            const uint64_t before = head().turn;
            std::atomic_thread_fence(std::memory_order_acquire);
            const Header got { record<srpss_audio::ring::Now>(srpss_audio::ring::kNowAt),
                               record<srpss_audio::ring::Lane>(srpss_audio::ring::kLanesAt) };
            std::atomic_thread_fence(std::memory_order_acquire);
            if (before % 2 == 0 && head().turn == before)
                return got;
        }
    }
    // The head of the block in which this frame would lie. Only for a writer that is not at work.
    srpss_audio::ring::Block block(const Header &header, int64_t frame) const
    {
        return record<srpss_audio::ring::Block>(headAt(header.lane, frame / header.lane.frames));
    }

    // The frames from `first` on as they lie there. False: some of them are not there, or not any more.
    bool copy(const Header &header, int64_t first, int64_t count, float *to) const
    {
        const srpss_audio::ring::Lane &lane = header.lane;
        while (count > 0) {
            const int64_t number = first / lane.frames, at = first % lane.frames, now = std::min(count, lane.frames - at);
            const auto *head_ = reinterpret_cast<const srpss_audio::ring::Block *>(data_ + headAt(lane, number));
            const uint64_t after = taken(head_->after);
            std::atomic_thread_fence(std::memory_order_acquire);
            const int64_t is = taken(head_->number);
            const auto *from = reinterpret_cast<const float *>(data_ + lane.sound + uint64_t(number % lane.blocks) * lane.blockBytes)
                + size_t(at) * lane.channels;
            for (size_t i = 0; i < size_t(now) * lane.channels; ++i)
                *to++ = taken(from[i]);
            std::atomic_thread_fence(std::memory_order_acquire);
            if (is != number || taken(head_->before) != after)
                return false;
            first += now;
            count -= now;
        }
        return true;
    }

    // The `count` frames that have been heard last at this time.
    std::vector<float> heard(int64_t time, int64_t count) const
    {
        const Header header_ = header();
        std::vector<float> all(size_t(count) * header_.lane.channels, 0.0f);
        const int64_t end = header_.place(time), begin = end - count;
        const int64_t from = std::max(begin, header_.now.since), until = std::min({ end, header_.now.until, header_.lane.written });
        if (header_.stands(time) || from >= until)
            return all;
        if (!copy(header_, from, until - from, all.data() + size_t(from - begin) * header_.lane.channels))
            return {};
        for (int64_t i = 0; i < count; ++i)
            for (uint32_t c = 0; c < header_.lane.channels; ++c)
                all[size_t(i) * header_.lane.channels + c] *= float(header_.level(begin + i));
        return all;
    }

private:
    static uint64_t headAt(const srpss_audio::ring::Lane &lane, int64_t number)
    {
        return lane.heads + uint64_t(number % lane.blocks) * sizeof(srpss_audio::ring::Block);
    }
    template <typename T>
    static T taken(const T &value)
    {
        return std::atomic_ref<T>(const_cast<T &>(value)).load(std::memory_order_relaxed);
    }
    template <typename Record>
    Record record(uint64_t at) const
    {
        uint64_t words[sizeof(Record) / sizeof(uint64_t)];
        for (size_t i = 0; i < std::size(words); ++i)
            words[i] = taken(reinterpret_cast<const uint64_t *>(data_ + at)[i]);
        Record got;
        std::memcpy(&got, words, sizeof got);
        return got;
    }

    const std::byte *data_ = nullptr;
#ifndef _WIN32
    size_t bytes_ = 0;
#endif
};

} // namespace test
