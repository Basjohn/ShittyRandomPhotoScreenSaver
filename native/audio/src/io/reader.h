#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "../base/reason.h"

namespace srpss_audio {

// Where a track's bytes come from. Used by one thread at a time.
class Reader {
public:
    virtual ~Reader() = default;
    virtual uint64_t size() const = 0;
    // Copies n bytes from `at`. Fewer come back only at the end of the file or after a failure.
    virtual size_t read(uint64_t at, void *to, size_t n) = 0;
    virtual bool failed() const { return false; } // something that was wanted could not be read, and so it stays
    // Work for a quiet moment: fetches one more piece behind the place read last. False: nothing left to fetch.
    virtual bool readAhead() { return false; }
};

// A file on a disk, read in pieces of 256 KB and kept in memory up to 64 MB, half of it ahead of the place in use. The
// path is UTF-8. Other programs may write, rename and delete the file meanwhile. What cannot be read ahead is tried once
// more when it is wanted. If it cannot be read then, the disk is asked for nothing more, and what is in memory is all
// there is.
std::unique_ptr<Reader> openFile(const std::string &path, Reason &reason);

// A reader that nobody needs any more once `stop` is set: from then on nothing of the file can be read. Everything that
// looks for something in a file ends where the file cannot be read, so this ends the longest search within the few KB
// that lie in a Window, and none of them has to ask by itself. Whoever has set it uses nothing that was found out since.
class Stoppable final : public Reader {
public:
    Stoppable(std::unique_ptr<Reader> inner, const std::atomic<bool> &stop) : inner_(std::move(inner)), stop_(stop) { }
    uint64_t size() const override { return inner_->size(); }
    size_t read(uint64_t at, void *to, size_t n) override { return stop_.load() ? 0 : inner_->read(at, to, n); }
    bool failed() const override { return stop_.load() || inner_->failed(); }
    bool readAhead() override { return !stop_.load() && inner_->readAhead(); }

private:
    const std::unique_ptr<Reader> inner_;
    const std::atomic<bool> &stop_;
};

// A small view of a reader for looking at headers without caring where pieces end.
class Window {
public:
    explicit Window(Reader &reader) : reader_(reader) { }

    // n bytes at `where`, valid until the next call. Null: the file does not have them, or cannot be read.
    const uint8_t *at(uint64_t where, size_t n)
    {
        if (where < start_ || where - start_ > held_ || n > held_ - size_t(where - start_)) {
            const uint64_t size = reader_.size();
            if (where > size || n > size - where)
                return nullptr;
            bytes_.resize(std::max<size_t>(n, 32768));
            start_ = where;
            held_ = reader_.read(where, bytes_.data(), bytes_.size());
            if (held_ < n) {
                held_ = 0;
                return nullptr;
            }
        }
        return bytes_.data() + size_t(where - start_);
    }

private:
    Reader &reader_;
    std::vector<uint8_t> bytes_;
    uint64_t start_ = 0;
    size_t held_ = 0;
};

} // namespace srpss_audio
