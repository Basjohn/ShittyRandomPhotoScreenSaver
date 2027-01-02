#pragma once

#include <atomic>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "../engine/output.h"
#include "device.h"
#include "device_clock.h"

namespace srpss_audio {

// What somebody has agreed to for one run on a real device. Without it no real device is opened, by anyone. With it nothing
// can become louder than `most`, every sound begins out of silence, and after `seconds` of sound it is over.
struct Consent {
    std::string what;        // what is to be heard
    double most = 0.0;       // full scale is 0 dB. At most -40
    uint32_t seconds = 0;    // at most half an hour
    bool alone = false;      // it may take a device for itself, which silences every other program
};
Reason refusal(const Consent &consent); // what is wrong with it; empty: nothing

// The output that plays on a device. It decides how the device is opened, notices when it is late, stops or goes, and
// knows what is heard when. The device itself is behind Devices.
class DeviceOutput final : public Output {
public:
    explicit DeviceOutput(std::unique_ptr<Devices> devices, std::optional<Consent> consent = {}, double first = 1.0,
                          bool alone = false); // the last: it may have a device for itself. A consent says that by itself
    ~DeviceOutput() override;

    Planned likely(const Format &track) override;
    bool alone() override { return stream_ ? setup_.alone : table_->of(aim_).alone; }
    Reason open(const Format &track, Planned &given) override;
    void start() override { } // the render thread starts the device as soon as it has filled it
    void stop() override;
    void close() override;
    uint32_t wait() override;
    void give(const void *frames, uint32_t count) override;
    Moment heard(int64_t) override;
    void wake() override;
    int64_t now() override { return devices_->now(); }
    uint32_t most() override { return stream_ ? stream_->block() : 0; }
    uint32_t held() override { return stream_ ? stream_->holds() : 0; }
    double loudest() override { return loudest_; }
    double firstVolume() override { return first_; }
    void enter() override { devices_->enter(); }
    void leave() override { devices_->leave(); }
    void listen(Bell *bell) override { devices_->watch(bell); }
    void look() override;
    Step next(Reason &why) override;
    Reason route(const std::string &device) override;
    void devices(std::shared_ptr<const DeviceTable> table) override;
    std::string device() override { return aim_; }
    OutputState state() override;

private:
    Reason barred(const std::string &device) const;
    std::string wanted();
    Reason nowhere();
    Answer mix(const std::string &device);
    Answer reach(const std::string &device, const Format &track, Setup &setup);
    Answer choose(const std::string &device, const Format &track, bool certain, Setup &setup);
    void listenIn(uint32_t room);
    void quiet(uint8_t *bytes, uint32_t count) const;

    const std::unique_ptr<Devices> devices_;
    const std::optional<Consent> consent_;
    const double loudest_, first_;
    const bool mayAlone_;

    // The control thread's.
    std::string chosen_;   // where the user wants the sound to go. Empty: wherever the system plays
    std::string aim_;      // the device of the stream, or of the next one, as of the last look() or likely()
    std::shared_ptr<const DeviceTable> table_ = std::make_shared<const DeviceTable>(); // what holds for each
    std::string used_;     // the device of the newest stream
    bool worn_ = false;    // and whether only its wearer hears it
    uint32_t seen_ = 0;    // Devices::changes() when everything was last as it should be
    bool wished_ = false;  // the user has said something else since then
    std::string refused_;  // the device that offered sound past the system's effects and then did not do it. Asked again when
                           // the user says so
    uint32_t looked_ = 0;  // and when state() was last brought up to date
    bool looks_ = true;
    bool none_ = false;    // there was no device at all then
    uint32_t breaks_ = 0;  // streams in a row that ended by themselves soon after they began
    int64_t opened_ = 0;
    std::vector<std::pair<Format, Setup>> known_; // what the device in question has said, as long as nothing changes
    std::string knownOf_;
    struct Mixed {
        std::string device;
        Format format;
        uint32_t changes = 0; // Devices::changes() before it was asked
        bool raw = false;     // past the system's effects: the user wants it and the device does it
    };
    Mixed mixed_; // what the system mixes for a device, as long as nothing changes and no stream is opened or closed

    // While a stream is fed, the render thread's.
    std::unique_ptr<Stream> stream_;
    Setup setup_;
    DeviceClock clock_;
    std::vector<uint8_t> bytes_;
    int64_t given_ = 0, begun_ = 0; // frames, and when the device was started
    int64_t fed_ = 0;               // when it last had room for sound
    int64_t left_ = 0;              // nanoseconds of sound until what was agreed is over, all streams together
    bool running_ = false, reports_ = false;

    std::atomic<Answer> trouble_ { Answer::Done }; // what ended the stream
    std::atomic<uint64_t> gaps_ { 0 };
    std::atomic<int64_t> delay_ { 0 };

    std::mutex mutex_; // guards what follows. Never taken by the render thread
    OutputState state_;
};

} // namespace srpss_audio
