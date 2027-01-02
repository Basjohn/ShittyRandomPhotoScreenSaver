#pragma once

#include <atomic>
#include <memory>
#include <utility>

#include "device.h"

namespace srpss_audio {

// The devices behind a door. While it is shut, only what the system has written down about them can be read. `alone`: whoever
// stands in front of it may have one of them for himself.
class Door final : public Devices {
public:
    Door(std::unique_ptr<Devices> behind, std::shared_ptr<const std::atomic<bool>> open, bool alone = false)
        : behind_(std::move(behind)), open_(std::move(open)), alone_(alone)
    {
    }

    bool needsConsent() const override { return shut(); } // the press is the consent
    Answer list(std::vector<Endpoint> &all) override { return behind_->list(all); }
    std::string standard() override { return behind_->standard(); }
    bool present(const std::string &device) override { return behind_->present(device); }
    bool worn(const std::string &device) override { return behind_->worn(device); }
    Answer bypasses(const std::string &device) override { return behind_->bypasses(device); }

    Answer mix(const std::string &device, bool raw, Format &format) override
    {
        return shut() ? Answer::Barred : behind_->mix(device, raw, format);
    }
    Answer takes(const Setup &setup) override { return shut() || (setup.alone && !alone_) ? Answer::Barred : behind_->takes(setup); }
    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        return shut() || (setup.alone && !alone_) ? Answer::Barred : behind_->open(setup, stream);
    }

    void watch(Bell *bell) override { behind_->watch(bell); }
    uint32_t changes() const override { return behind_->changes(); }
    int64_t now() const override { return behind_->now(); }
    void enter() override { behind_->enter(); }
    void leave() override { behind_->leave(); }

private:
    bool shut() const { return !open_->load(); }

    const std::unique_ptr<Devices> behind_;
    const std::shared_ptr<const std::atomic<bool>> open_;
    const bool alone_;
};

} // namespace srpss_audio
