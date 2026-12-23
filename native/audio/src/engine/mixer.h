#pragma once

#include <memory>
#include <thread>
#include <vector>

#include "../base/watch.h"
#include "render.h"
#include "take.h"
#include "voice.h"

namespace srpss_audio {

// What is to be heard from now on.
struct Plan {
    std::unique_ptr<Voice> voice; // null: nothing
    int64_t frame = 0;            // of its track
    bool seek = false;            // its deck is somewhere else and has to go there first
    bool renew = false;           // another stream: the render thread is parked and has let go of every take
    Format stream;                // the one the voice is for
};

// The thread that keeps the finished sound half a second ahead of the ear. Every new plan becomes a new take that fades
// over from the old one a few hundredths of a second ahead. If a track's frames do not come in time, the sound fades out,
// waits, and goes on where it stopped: nothing is skipped, and the silence is counted.
class Mixer {
public:
    Mixer(Render &render, Bell &bell, Bell &control);
    ~Mixer();

    // The newest plan wins. Gives its number. `control` is rung when its take is there.
    uint32_t plan(Plan newest);
    uint32_t ready() const { return ready_.load(); } // the plan whose take is there, 0: it has to be made again
    int64_t begins() const { return begins_.load(); } // the frame of the sound at which that plan is first heard

    std::vector<Segment> segments(); // which track is heard where, in the order of the sound
    uint64_t stalled() const { return stalled_.load(); }  // frames of silence because a track's frames were too late
    uint64_t stalls() const { return stalls_.load(); }    // how often
    uint64_t refused() const { return refused_.load(); }  // takes the render thread did not accept; each was made again

private:
    // A take in the making.
    struct Lane {
        Lane(uint32_t channels, int64_t capacity, int64_t begins, const Take *after, uint32_t number, bool fresh)
            : take(channels, capacity, begins, after, number, fresh), mixed(begins)
        {
        }

        Take take;
        int64_t mixed;          // frames before this one are there; the last hundredth of a second is not yet released
        uint32_t turn = 0;      // the voice's frames belong to this lane as long as no newer turn has begun
        int64_t blendUntil = 0; // up to here the old sound already lies in the take and the new one is added to it
        int64_t riseAt = 0, riseFrames = 0;
        bool stalled = false, done = false;
        std::vector<Segment> segments;
    };

    void run();
    void takePlan();
    void settleFates();
    void go(int64_t frame, bool seek);
    void build();
    void fill(Lane &lane, int64_t until);
    void write(Lane &lane, int64_t count);
    void silence(Lane &lane, int64_t until);
    void fadeOut(Lane &lane);
    void mark(Lane &lane, uint64_t track, int64_t frame, uint32_t rate);
    int64_t frames(int64_t ms) const { return ms * format_.rate / 1000; }

    Render &render_;
    Bell &bell_;
    Bell &control_;

    // The mixer thread's own.
    Format format_;
    int64_t capacity_ = 0;
    std::unique_ptr<Voice> voice_;
    std::vector<std::unique_ptr<Lane>> lanes_;
    Lane *live_ = nullptr, *next_ = nullptr; // what is heard, and what is offered
    std::vector<double> scratch_;
    int64_t start_ = 0; // where the plan begins in the track
    int64_t lead_ = 0;
    uint32_t turn_ = 0, taken_ = 0;
    bool building_ = false;

    Mutex mutex_; // guards what follows
    Plan plan_;
    uint32_t planned_ = 0;
    std::vector<Segment> segments_;

    std::atomic<uint32_t> ready_ { 0 };
    std::atomic<int64_t> begins_ { 0 };
    std::atomic<uint64_t> stalled_ { 0 }, stalls_ { 0 }, refused_ { 0 };
    std::atomic<bool> quit_ { false };
    std::thread thread_;
};

} // namespace srpss_audio
