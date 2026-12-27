#include "listener.h"

#include <atomic>
#include <utility>

namespace srpss_audio {

namespace {

constexpr double kFirstVolume = 0.01; // -40 dB: soft, whatever comes

// The devices behind a door. While it is shut, only what the system has written down about them can be read.
class Door final : public Devices {
public:
    Door(std::unique_ptr<Devices> behind, std::shared_ptr<const std::atomic<bool>> pressed)
        : behind_(std::move(behind)), pressed_(std::move(pressed))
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
    Answer takes(const Setup &setup) override { return shut() || setup.alone ? Answer::Barred : behind_->takes(setup); }
    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        return shut() || setup.alone ? Answer::Barred : behind_->open(setup, stream);
    }

    void watch(Bell *bell) override { behind_->watch(bell); }
    uint32_t changes() const override { return behind_->changes(); }
    int64_t now() const override { return behind_->now(); }
    void enter() override { behind_->enter(); }
    void leave() override { behind_->leave(); }

private:
    bool shut() const { return !pressed_->load(); }

    const std::unique_ptr<Devices> behind_;
    const std::shared_ptr<const std::atomic<bool>> pressed_;
};

} // namespace

Road listenersRoad(std::unique_ptr<Devices> devices)
{
    const auto pressed = std::make_shared<std::atomic<bool>>(false);
    return { std::make_unique<Door>(std::move(devices), pressed), [pressed] { pressed->store(true); }, kFirstVolume };
}

} // namespace srpss_audio
