#pragma once

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "../base/reason.h"

namespace srpss_audio {

class SystemFile;

// Where a track's bytes come from. Used by one thread at a time.
class Reader {
public:
    virtual ~Reader() = default;
    virtual uint64_t size() const = 0;
    // Copies n bytes from `at`. Fewer come back only at the end of the file or after a failure.
    virtual size_t read(uint64_t at, void *to, size_t n) = 0;
    virtual bool failed() const { return false; } // something that was wanted could not be read, and so it stays
    virtual Reason trouble() const { return cannotRead(); } // why, once it has failed
    // Whether it may be otherwise after a while, and again(): whatever stands in its way is forgotten, and the next read tries
    // it once more. False: that would lead nowhere. It is allowed kTries times, until something can be read again.
    virtual bool canTry() const { return false; }
    virtual bool again() { return false; }
    // Something was found: what is looked for from here on is another search (Stoppable).
    virtual void anew() { }
    // Work for a quiet moment: fetches one more piece behind the place read last. False: nothing left to fetch.
    virtual bool readAhead() { return false; }
    // How many bytes the disk has given for it so far. What is asked for twice and lies in memory counts once.
    virtual uint64_t taken() const { return 0; }
};

// A file on a disk, read in pieces of 64 to 256 KB and kept in memory up to 64 MB, half of it ahead of the place in use. The
// path is the system's own name as Python's os.fsencode gives it (file_name.h). Other programs may write, rename and delete the file meanwhile. What cannot be read ahead is left until it
// is wanted. If it cannot be read then, the disk is asked for nothing more before again(), and what is in memory is all
// there is. Once `stop` is set, which has to be there as long as the reader, nobody waits for the system any more, not even
// for a dead network drive (FileThread).
std::unique_ptr<Reader> openFile(const std::string &path, const std::atomic<bool> &stop, Reason &reason);
// The same, where somebody else than the disk answers.
std::unique_ptr<Reader> openFile(std::unique_ptr<SystemFile> file, const std::string &path, const std::atomic<bool> &stop, Reason &reason);

constexpr int kTries = 3; // of what cannot be read, after the first time

// How somebody reads a file.
struct Reading {
    const std::atomic<bool> &stop;      // once it is set nothing more of the file can be read
    std::function<void(bool)> waits {}; // hears that a drive that gives nothing is waited for, and that this is over
};

// Whatever reads a song reads through this, so that nothing can take for ever, in one place for every format. Everything
// that looks for something in a file ends where the file cannot be read, within the few KB that lie in a Window, and none
// of it has to ask by itself. From that place on nothing can be read
// - once `stop` is set: nobody needs it any more. Whoever has set it uses nothing that was found out since;
// - when one search was given far more bytes than any whole file needs, for some made or broken files can be searched nearly
//   without an end. It is counted in bytes, so that a slow drive makes no good file bad;
// - when the drive gives nothing even after some more tries within a few seconds.
class Stoppable final : public Reader {
public:
    Stoppable(std::unique_ptr<Reader> inner, Reading reading);
    uint64_t size() const override { return inner_->size(); }
    size_t read(uint64_t at, void *to, size_t n) override;
    bool failed() const override { return reading_.stop.load() || isSpent() || inner_->failed(); }
    Reason trouble() const override
    {
        if (reading_.stop.load())
            return stopped();
        return isSpent() ? damaged("Too much of the file is damaged.") : inner_->trouble();
    }
    void anew() override { given_ = 0; }
    bool readAhead() override { return !reading_.stop.load() && inner_->readAhead(); }
    uint64_t taken() const override { return inner_->taken(); }

private:
    bool isSpent() const { return given_ > most_; }

    const std::unique_ptr<Reader> inner_;
    const Reading reading_;
    const uint64_t most_; // bytes for one search
    uint64_t given_ = 0;  // for this one
};

// Every part of a song is a track with a reader of its own. Whoever goes through all of them one after the other lets these
// all read through the one that is there, which still has what lies around the place where one part ends and the next begins.
class Shared final : public Reader {
public:
    explicit Shared(Reader &reader) : reader_(reader) { }
    uint64_t size() const override { return reader_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override { return reader_.read(at, to, n); }
    bool failed() const override { return reader_.failed(); }
    Reason trouble() const override { return reader_.trouble(); }
    bool canTry() const override { return reader_.canTry(); }
    bool again() override { return reader_.again(); }
    uint64_t taken() const override { return reader_.taken(); }

private:
    Reader &reader_;
};

// A small view of a reader for looking at headers without caring where pieces end.
class Window {
public:
    explicit Window(Reader &reader) : reader_(reader) { }

    const Reader &reader() const { return reader_; }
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
