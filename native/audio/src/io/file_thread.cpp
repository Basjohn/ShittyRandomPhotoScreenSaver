#include "file_thread.h"

#include <chrono>
#include <condition_variable>
#include <exception>
#include <utility>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace srpss_audio {

namespace {

constexpr std::chrono::milliseconds kStep { 10 };   // so soon whoever waits hears that he is stopped
constexpr std::chrono::milliseconds kGrace { 100 }; // in which the system may still end what it is at

} // namespace

struct FileThread::Desk {
    explicit Desk(std::shared_ptr<FileDrive> where) : drive(std::move(where)) { }

    const std::shared_ptr<FileDrive> drive; // here too, for the thread may be the last one that knows of it
    Mutex mutex; // guards what follows
    std::condition_variable_any changed;
    std::function<bool(SystemFile &)> question;
    bool isAnswered = false, answer = false;
    bool isOver = false; // no more questions
    bool isGone = false; // the file is closed
    bool isLeft = false; // and nobody has waited for it
};

FileThread::FileThread(std::unique_ptr<SystemFile> file, std::shared_ptr<FileDrive> drive, const std::atomic<bool> &stop)
    : stop_(stop), desk_(std::make_shared<Desk>(std::move(drive))), thread_(work, desk_, std::move(file))
{
}

FileThread::~FileThread()
{
    {
        std::unique_lock lock(desk_->mutex);
        desk_->isOver = true;
        desk_->changed.notify_all();
        isLeft_ = isLeft_ || !await(&Desk::isGone, lock, true);
        desk_->isLeft = isLeft_;
        desk_->drive->left += isLeft_;
    }
    if (isLeft_)
        thread_.detach();
    else
        thread_.join();
}

bool FileThread::ask(std::function<bool(SystemFile &)> what)
{
    if (isLeft_ || stop_.load())
        return false;
    std::unique_lock lock(desk_->mutex);
    desk_->question = std::move(what);
    desk_->isAnswered = false;
    desk_->changed.notify_all();
    isLeft_ = !await(&Desk::isAnswered, lock, false);
    return !isLeft_ && desk_->answer;
}

// Waits for that moment, but only for a short while longer once `stop` is set, or if whoever waits is about to leave anyway.
// Until then the system is told again and again to end what it is at: it may have been only on the way into it.
bool FileThread::await(bool Desk::*moment, std::unique_lock<Mutex> &lock, bool leaves)
{
    std::chrono::steady_clock::time_point until {};
    for (;;) {
        desk_->changed.wait_for(lock, kStep);
        if (desk_.get()->*moment)
            return true;
        if (!leaves && !stop_.load())
            continue;
        const auto now = std::chrono::steady_clock::now();
        if (until == std::chrono::steady_clock::time_point {})
            until = now + kGrace;
        if (now >= until)
            return false;
#ifdef _WIN32
        CancelSynchronousIo(thread_.native_handle());
#endif
    }
}

void FileThread::work(std::shared_ptr<Desk> desk, std::unique_ptr<SystemFile> file)
{
    std::unique_lock lock(desk->mutex);
    for (;;) {
        desk->changed.wait(lock, [&desk] { return desk->question || desk->isOver; });
        if (desk->isOver)
            break;
        std::function<bool(SystemFile &)> question = std::exchange(desk->question, nullptr);
        lock.unlock();
        bool answer = false;
        try {
            answer = question(*file);
        } catch (const std::exception &) { // no memory for the question itself
        }
        question = nullptr; // with all it has kept, before anybody hears of it
        lock.lock();
        desk->answer = answer, desk->isAnswered = true;
        desk->changed.notify_all();
    }
    lock.unlock();
    file.reset();
    lock.lock();
    desk->isGone = true;
    desk->changed.notify_all();
    desk->drive->left -= desk->isLeft;
}

} // namespace srpss_audio
