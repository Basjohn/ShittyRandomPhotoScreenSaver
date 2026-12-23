#pragma once

#include <memory>
#include <thread>
#include <utility>

#include "../src/engine/engine.h"
#include "support.h"

namespace test {

using Kind = srpss_audio::Command::Kind;

// An engine with its output and everything a test tells it.
template <typename Out>
struct PlayerOf {
    template <typename... Arguments>
    explicit PlayerOf(Arguments &&...arguments) : output(std::forward<Arguments>(arguments)...)
    {
    }
    PlayerOf(const PlayerOf &) = delete;
    PlayerOf &operator=(const PlayerOf &) = delete;

    Out output;
    srpss_audio::Engine engine { output };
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
    void track(const Bytes &file, uint64_t id, int64_t frame = 0)
    {
        engine.command({ ++number, Kind::Track, id, frame,
                         [file](srpss_audio::Reason &) { return std::make_unique<MemoryReader>(file); }, 1.0, false, {} });
    }
    void gatedTrack(const Bytes &file, uint64_t id, uint64_t open)
    {
        gate = std::make_shared<Gate>();
        gate->open = open;
        engine.command({ ++number, Kind::Track, id, 0,
                         [file, held = gate](srpss_audio::Reason &) { return std::make_unique<GatedReader>(file, held); },
                         1.0, false, {} });
    }

    // Every thread has done what it can. One that waits for the gated disk cannot do more.
    bool still() { return engine.settled() || (gate && gate->blocked() && engine.settled(false)); }
    srpss_audio::State state() { return engine.state(); }
};

// An engine that plays into memory. With a format its output is like a shared device: the same for every track.
struct Player : PlayerOf<srpss_audio::MemoryOutput> {
    explicit Player(const srpss_audio::Format &fixed = {}) : PlayerOf(fixed) { }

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

inline Bytes joined(Bytes first, const Bytes &second)
{
    first.insert(first.end(), second.begin(), second.end());
    return first;
}

} // namespace test
