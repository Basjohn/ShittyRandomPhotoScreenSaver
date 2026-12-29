#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "../base/watch.h"

namespace srpss_audio {

// The system's side of one file. Whatever is asked of it takes as long as the system likes: on a network drive that is gone, half
// a minute and more. Whoever lets go of it closes the file, and that may take as long.
class SystemFile {
public:
    virtual ~SystemFile() = default;
    virtual bool open(const std::string &path) = 0;            // once
    virtual uint64_t size() const = 0;                         // as it was then
    virtual bool read(uint64_t at, uint8_t *to, size_t n) = 0; // false: not all of it could be read
    // Opens it once more: when a drive was away, the old way to its files leads nowhere, though it is there again. False:
    // another file has its place now. If none can be opened there, the old way stays.
    virtual bool renew(const std::string &path) = 0;
};

// Asks the system for one file on a thread of its own, so that nobody has to wait for an answer that he does not need any more.
// Windows ends what hangs in it when it is told to. Linux does so only for a program that ends, so what gives no answer
// shortly after `stop` is set is left behind, on both systems: the thread then keeps the file and all it was asked with, and
// it ends when the system has come back. A drive that stays away may keep it for good, so no more than kMostLeft of them are
// left before openFile() refuses every further file. What is open at that moment may still come on top.
class FileThread {
public:
    static constexpr int kMostLeft = 8;
    static bool areTooManyLeft(); // now, in the whole program

    FileThread(std::unique_ptr<SystemFile> file, const std::atomic<bool> &stop);
    ~FileThread();
    FileThread(const FileThread &) = delete;
    FileThread &operator=(const FileThread &) = delete;

    // Has `what` done, one at a time, and says whether it could be. It has to keep whatever it uses, for it may outlive whoever
    // asks. Once `stop` is set nothing is done any more.
    bool ask(std::function<bool(SystemFile &)> what);

private:
    struct Desk;
    static void work(std::shared_ptr<Desk> desk, std::unique_ptr<SystemFile> file);
    bool await(bool Desk::*moment, std::unique_lock<Mutex> &lock, bool leaves);

    const std::atomic<bool> &stop_;
    const std::shared_ptr<Desk> desk_; // both sides keep it
    bool isLeft_ = false;              // the thread has given no answer, and nobody waits for one
    std::thread thread_;
};

} // namespace srpss_audio
