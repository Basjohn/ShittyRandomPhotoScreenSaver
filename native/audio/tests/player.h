#pragma once

#include <chrono>
#include <memory>
#include <thread>
#include <type_traits>
#include <utility>

#include "../src/engine/engine.h"
#include "support.h"

namespace test {

using Kind = srpss_audio::Command::Kind;

// What somebody has measured of a song: its loudness in LUFS, its highest value, and that of its mixture to two speakers.
inline srpss_audio::Loudness measuredAs(double loudness, double peak = 0.0, double mixture = 0.0)
{
    srpss_audio::Loudness is;
    is.track.note(srpss_audio::Loudness::Source::Measured, -18.0 - loudness);
    is.track.notePeak(peak);
    is.mixture = mixture;
    return is;
}

// A wish for the song and one for the speakers together. The second goes to the devices that have no row of their own.
struct Wishing : srpss_audio::Wishes {
    srpss_audio::Room room {};
};

// An engine with its output and everything a test tells it. `kPatience`: milliseconds its end waits for what is heard. None,
// where the time is the test's.
template <typename Out, int kPatience = 0>
struct PlayerOf {
    template <typename... Arguments>
    explicit PlayerOf(Arguments &&...arguments) : output(std::forward<Arguments>(arguments)...)
    {
    }
    PlayerOf(const PlayerOf &) = delete;
    PlayerOf &operator=(const PlayerOf &) = delete;

    Out output;
    srpss_audio::Engine engine { output, std::chrono::milliseconds(kPatience) };
    uint64_t number = 0;
    std::shared_ptr<Gate> gate;

    ~PlayerOf()
    {
        if (gate)
            gate->release(UINT64_MAX);
    }

    void send(Kind kind, int64_t frame = 0) { engine.command({ ++number, kind, 0, frame, nullptr, 1.0, false, {} }); }
    void volume(double level) { engine.command({ ++number, Kind::Volume, 0, 0, nullptr, level, false, {} }); }
    void mute(bool on) { engine.command({ ++number, Kind::Mute, 0, 0, nullptr, 1.0, on, {} }); }
    void track(const Bytes &file, uint64_t id, int64_t frame = 0, const srpss_audio::Loudness &measured = {}, const std::vector<uint8_t> &line = {})
    {
        engine.command({ ++number, Kind::Track, id, frame, reading(file), 1.0, false, {}, 0, {}, measured, line });
    }
    void measured(uint64_t id, const srpss_audio::Loudness &is, const std::vector<uint8_t> &line = {})
    {
        engine.command({ ++number, Kind::Measured, id, 0, nullptr, 1.0, false, {}, 0, {}, is, line });
    }
    static srpss_audio::Opener reading(const Bytes &file)
    {
        return [file](const std::atomic<bool> &, srpss_audio::Reason &) { return std::make_unique<MemoryReader>(file); };
    }
    // Another track behind the one with the number `after`. No opener: nothing follows it.
    void next(srpss_audio::Opener opener, uint64_t id, uint64_t after, bool together = false, const srpss_audio::Loudness &measured = {})
    {
        engine.command({ ++number, Kind::Next, id, 0, std::move(opener), 1.0, together, {}, after, {}, measured });
    }
    void next(const Bytes &file, uint64_t id, uint64_t after, bool together = false, const srpss_audio::Loudness &measured = {})
    {
        next(reading(file), id, after, together, measured);
    }
    void sound(const srpss_audio::Wishes &wishes) { engine.command({ ++number, Kind::Sound, 0, 0, nullptr, 1.0, false, {}, 0, wishes }); }
    // A template, so that a list in braces always means the song's wishes alone.
    template <typename Both>
        requires std::is_same_v<Both, Wishing>
    void sound(const Both &wishes)
    {
        sound(static_cast<const srpss_audio::Wishes &>(wishes));
        srpss_audio::DeviceTable table;
        table.other.speakers = wishes.room;
        devices(table);
    }
    void devices(const srpss_audio::DeviceTable &table)
    {
        engine.command({ ++number, Kind::Devices, 0, 0, nullptr, 1.0, false, {}, 0, {}, {}, {}, {},
                         std::make_shared<const srpss_audio::DeviceTable>(table) });
    }
    void volume(double level, const std::string &device) { engine.command({ ++number, Kind::Volume, 0, 0, nullptr, level, false, device }); }
    void ring(bool on) { engine.command({ ++number, Kind::Ring, 0, 0, nullptr, 1.0, on, {} }); }
    void jump(uint64_t id) { engine.command({ ++number, Kind::Track, id, 0, nullptr, 1.0, false, {} }); }
    // One that waits for a disk; gate->release() lets it go on.
    srpss_audio::Opener waiting(const Bytes &file, uint64_t open = 0)
    {
        gate = std::make_shared<Gate>();
        gate->open = open;
        return [file, held = gate](const std::atomic<bool> &, srpss_audio::Reason &) { return std::make_unique<GatedReader>(file, held); };
    }
    void gatedTrack(const Bytes &file, uint64_t id, uint64_t open)
    {
        engine.command({ ++number, Kind::Track, id, 0, waiting(file, open), 1.0, false, {} });
    }

    // Every thread has done what it can. One that waits for the gated disk cannot do more.
    bool still() { return engine.settled() || (gate && gate->blocked() && engine.settled(false)); }
    srpss_audio::State state() { return engine.state(); }
};

// An engine that plays into memory. With a format its output is like a shared device: the same for every track.
struct Player : PlayerOf<srpss_audio::MemoryOutput> {
    explicit Player(const srpss_audio::Format &fixed = {}, bool alone = false) : PlayerOf(fixed, alone) { }

    void settle()
    {
        while (!still())
            std::this_thread::yield();
    }
    // Moves the clock on and gives what was played meanwhile.
    Bytes run(int64_t frames)
    {
        while (frames > 0) {
            settle();
            const int64_t step = output.running() ? std::min<int64_t>(frames, output.period()) : frames;
            output.advance(uint32_t(step));
            frames -= step;
        }
        settle();
        return output.taken();
    }
    // The first one of this track.
    srpss_audio::Segment begins(uint64_t track)
    {
        for (const srpss_audio::Segment &segment : state().segments)
            if (segment.track == track && segment.rate > 0)
                return segment;
        fail("segments", 0, "none is of track " + std::to_string(track));
    }
    // The first segment that begins with this frame of this track.
    srpss_audio::Segment begins(uint64_t track, int64_t frame)
    {
        for (const srpss_audio::Segment &segment : state().segments)
            if (segment.track == track && segment.frame == frame && segment.rate > 0)
                return segment;
        fail("segments", 0, "none begins with frame " + std::to_string(frame) + " of track " + std::to_string(track));
    }
    void clean()
    {
        const srpss_audio::State now = state();
        CHECK_SAME(now.breaches, uint64_t(0));
        CHECK_SAME(now.late, uint64_t(0));
    }
};

// The tracks that have ended, in their order.
inline std::vector<uint64_t> ended(const srpss_audio::State &state)
{
    std::vector<uint64_t> all;
    for (const srpss_audio::Result &result : state.results)
        if (result.kind == srpss_audio::Result::Kind::TrackEnded)
            all.push_back(result.of);
    return all;
}

inline Bytes joined(Bytes first, const Bytes &second)
{
    first.insert(first.end(), second.begin(), second.end());
    return first;
}

} // namespace test
