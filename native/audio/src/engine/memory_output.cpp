#include "output.h"

#include <algorithm>

namespace srpss_audio {

Reason MemoryOutput::open(const Format &wish, Planned &given)
{
    std::lock_guard lock(mutex_);
    if (row_.alone && !mayAlone_)
        return noLeave();
    begun_ = time();
    passed_ = 0;
    given = likely(wish);
    format_ = given.format;
    ++opened_;
    return {};
}

void MemoryOutput::start()
{
    std::lock_guard lock(mutex_);
    begun_ = time(); // nothing was asked for between the opening and now
    passed_ = 0;
    running_ = true;
}

void MemoryOutput::stop()
{
    std::lock_guard lock(mutex_);
    running_ = false;
    due_ = 0;
    given_.notify_all();
}

void MemoryOutput::close() { }

bool MemoryOutput::alone()
{
    std::lock_guard lock(mutex_);
    return alone_ || (row_.alone && mayAlone_);
}

Reason MemoryOutput::route(const std::string &device)
{
    return device.empty() || device == kDevice ? Reason {} : Reason { Fault::Device, "The device is not there." };
}

void MemoryOutput::devices(std::shared_ptr<const DeviceTable> table)
{
    DeviceRow row = table->of(kDevice); // first: there may be no memory for it
    std::lock_guard lock(mutex_);
    row_ = std::move(row);
}

OutputState MemoryOutput::state()
{
    OutputState state;
    state.device = kDevice, state.name = "Memory", state.ready = true;
    state.devices.push_back({ kDevice, "Memory", true }); // no effect of any system stands behind it
    std::lock_guard lock(mutex_);
    state.raw = row_.raw, state.alone = row_.alone && mayAlone_;
    return state;
}

uint32_t MemoryOutput::wait()
{
    std::unique_lock lock(mutex_);
    wanted_.wait(lock, [this] { return woken_ || (running_ && due_ > 0); });
    woken_ = false;
    return running_ ? std::min(due_, std::max(format_.rate / 100, 1u)) : 0;
}

void MemoryOutput::give(const void *frames, uint32_t count)
{
    std::lock_guard lock(mutex_);
    const auto *from = static_cast<const uint8_t *>(frames);
    bytes_.insert(bytes_.end(), from, from + size_t(count) * format_.frameBytes()); // advance() has made room
    due_ -= std::min(due_, count);
    if (due_ == 0)
        given_.notify_all();
}

int64_t MemoryOutput::time() const
{
    return format_.rate ? begun_ + passed_ * 1000000000 / int64_t(format_.rate) : 0;
}

Moment MemoryOutput::heard(int64_t given)
{
    std::lock_guard lock(mutex_);
    const double pace = double(format_.rate);
    return { given, begun_ + given * 1000000000 / int64_t(format_.rate), pace, pace };
}

void MemoryOutput::wake()
{
    std::lock_guard lock(mutex_);
    woken_ = true;
    wanted_.notify_all();
}

void MemoryOutput::advance(uint32_t frames)
{
    std::unique_lock lock(mutex_);
    passed_ += frames;
    if (!running_)
        return;
    due_ += frames;
    if (const size_t needed = bytes_.size() + size_t(due_) * format_.frameBytes(); needed > bytes_.capacity())
        bytes_.reserve(std::max(needed, bytes_.capacity() * 2));
    wanted_.notify_all();
    given_.wait(lock, [this] { return due_ == 0; });
}

std::vector<uint8_t> MemoryOutput::taken()
{
    std::lock_guard lock(mutex_);
    std::vector<uint8_t> bytes = bytes_;
    bytes_.clear();
    return bytes;
}

int64_t MemoryOutput::now()
{
    std::lock_guard lock(mutex_);
    return time();
}

Format MemoryOutput::format()
{
    std::lock_guard lock(mutex_);
    return format_;
}

uint32_t MemoryOutput::period()
{
    std::lock_guard lock(mutex_);
    return std::max(format_.rate / 100, 1u);
}

bool MemoryOutput::running()
{
    std::lock_guard lock(mutex_);
    return running_;
}

uint32_t MemoryOutput::opened()
{
    std::lock_guard lock(mutex_);
    return opened_;
}

} // namespace srpss_audio
