#pragma once

#include <algorithm>
#include <functional>
#include <map>
#include <optional>

#include "../src/device/device_output.h"
#include "../src/device/road.h"
#include "../src/engine/bell.h"
#include "player.h"

namespace test {

using srpss_audio::Answer;
using srpss_audio::Setup;

// A sound device that is only pretended, and how it behaves. What it is changed to counts from the next tick on.
struct Unit {
    std::string name;
    srpss_audio::Format mix { 48000, 2, 3, srpss_audio::SampleType::F32, 32, false }; // of the system, for it
    std::function<bool(const Setup &)> takes = [](const Setup &) { return true; };    // when it is used alone
    Answer alone = Answer::Done; // what it says to somebody who wants it alone
    Answer offers = Answer::Unfit; // whether it says that sound can go past the system's effects
    Answer raw = Answer::Done;     // and what it says when that is asked of it
    bool forthright = false;       // it says so already when it is asked for its mix, and not only when it is opened
    std::optional<srpss_audio::Format> rawMix {}; // where the system mixes such sound in another way
    bool there = true;
    bool worn = false;           // only its wearer hears it
    bool converts = false;       // given another mix, the system goes on with the old stream and converts it
    bool silent = false;         // it never says what it is playing
    double rare = 0.0;           // it says so only once in so many seconds
    bool stalled = false;        // it takes no more sound and wakes nobody
    bool heals = false;          // the next opening ends that
    bool named = true;           // the system takes what it is told of who plays
    int asleep = 0;              // for so many ticks it plays on, but nobody is woken
    double fast = 0.0;           // its second is that much shorter than the computer's
    double jitter = 0.0;         // of what it says about its place, in seconds
    int64_t latency = 480;       // frames between its buffer and the ear
    std::function<void(Unit &)> opening; // what happens to it in the moment it is opened

    // What came of it.
    Setup setup;           // of the newest stream
    uint32_t opened = 0;
    Bytes played;          // everything since the newest opening, and silence where nothing was there
    int64_t place = 0;     // the stream's frame at the ear
    int64_t dry = 0;       // frames of silence because nothing was there
    int asked = 0;         // questions that touch the device
    int refused = 0;       // times that it was asked past the system's effects and did not do it
};

class PretendedStream;

// A computer with such devices. Its time stands still until the test moves it on.
class World {
public:
    std::map<std::string, Unit> units; // by their identity. Between two ticks, once all is settled, the test may read and change them
    std::string standard;
    std::string before; // that is still named for so many more questions, until somebody is told
    int late = 0;
    bool real = false;
    bool off = false; // the system's sound service is not running: nobody tells of any device
    std::function<void()> asking {}; // at the top of every question, in the thread that asks it. Set while all is settled

    // A hundredth of a second passes.
    void tick();
    // The device disappears, comes back, or gets another mix; every stream on it is over. And another becomes the standard.
    void plug(const std::string &id, bool there);
    void remix(const std::string &id, const srpss_audio::Format &mix);
    void offer(const std::string &id, Answer answer); // sound past the system's effects, from now on or no more
    void pull(const std::string &id); // the headphones out of it: it plays on, on its loudspeakers
    void prefer(const std::string &id);
    void serve(bool on); // the system's sound service stops, or runs again
    // It runs, but whoever asks which devices there are gets no answer as long as this is on, and is asked at once.
    void hesitate(bool on);
    bool asked(); // somebody waits for that answer
    // The thread that feeds the stream has done everything it can, or there is no stream.
    bool calm();
    bool streaming();
    Bytes held(); // what the stream has been given and not yet played
    std::string wrong(); // what no caller may do and one did

private:
    friend class PretendedStream;
    friend class PretendedDevices;

    void shake();
    void end(const std::string &id);

    std::mutex mutex_; // not the core's counted one: this belongs to the output
    std::condition_variable changed_;
    PretendedStream *stream_ = nullptr;
    srpss_audio::Bell *bell_ = nullptr;
    std::atomic<uint32_t> changes_ { 1 };
    int64_t time_ = 1000000000;
    int entered_ = 0;
    bool hesitates_ = false, asked_ = false;
    std::string wrong_;
};

std::unique_ptr<srpss_audio::Devices> pretended(std::shared_ptr<World> world);

// What a device played, as the mixer's numbers.
std::vector<double> heardFrom(const Unit &unit);

// An engine that plays on such devices.
struct DevicePlayer : PlayerOf<srpss_audio::DeviceOutput> {
    explicit DevicePlayer(std::shared_ptr<World> all, std::optional<srpss_audio::Consent> consent = {})
        : PlayerOf(pretended(all), std::move(consent), 1.0, true), world(std::move(all))
    {
        settle(); // the engine asks its first questions by itself: the test changes the devices after them, not beneath them
    }
    // One that somebody listens to: it is they who press Play.
    DevicePlayer(std::shared_ptr<World> all, srpss_audio::Road road)
        : PlayerOf(std::move(road.devices), std::nullopt, road.volume, road.alone), world(std::move(all)), press(std::move(road.press))
    {
        settle();
    }

    std::shared_ptr<World> world;
    std::function<void()> press;
    srpss_audio::DeviceTable table; // what to() has said of the devices

    std::map<std::string, std::pair<bool, bool>> wishes; // each device's alone and raw, and under "" what was said of all of them

    // Without a name every device there is gets a row: nobody can wish for one alone that has none.
    void to(const std::string &device, bool alone = false, bool raw = false)
    {
        if (auto &wish = wishes[device]; wish != std::pair(alone, raw)) {
            wish = { alone, raw };
            for (const auto &[id, unit] : world->units) {
                if (!device.empty() && id != device)
                    continue;
                if (!table.find(id)) {
                    table.rows.push_back({});
                    table.rows.back().device = id;
                }
                wishes[id] = { alone, raw };
                for (srpss_audio::DeviceRow &row : table.rows)
                    if (row.device == id)
                        row.alone = alone, row.raw = raw;
            }
            devices(table);
        }
        engine.command({ ++number, Kind::Output, 0, 0, nullptr, 1.0, false, device });
    }
    void settle()
    {
        while (!(world->calm() && still() && world->calm()))
            std::this_thread::yield();
    }
    void run(int ticks)
    {
        for (int i = 0; i < ticks; ++i) {
            settle();
            world->tick();
        }
        settle();
    }
    Unit &unit(const std::string &id) { return world->units.at(id); }
    // The track's frame that is said to be heard now.
    int64_t place()
    {
        const srpss_audio::State now = state();
        return now.where(now.clock.at(output.now())).frame;
    }
    void clean()
    {
        CHECK_SAME(world->wrong(), std::string());
        CHECK_SAME(state().breaches, uint64_t(0));
        CHECK_SAME(state().late, uint64_t(0));
    }
};

} // namespace test
