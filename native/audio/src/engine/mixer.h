#pragma once

#include <memory>
#include <thread>
#include <vector>

#include "../base/watch.h"
#include "finish.h"
#include "render.h"
#include "ring.h"
#include "take.h"

namespace srpss_audio {

// What is to be heard from now on.
struct Plan {
    std::vector<Cue> row;  // the tracks one behind the other. None: nothing
    Treatment treatment;   // of all of them
    int64_t frame = 0;     // of the first one
    bool renew = false;    // another stream: the render thread is parked and has let go of every take
    Format stream;         // the one they are for
};

// The thread that keeps the finished sound half a second ahead of the ear. Every new plan becomes a new take that fades
// over from the old one a few hundredths of a second ahead. So does a change of what is coming, if some of that is mixed
// already: the new take then begins at the same place of the song. If a track's frames do not come in time, the sound fades
// out, waits, and goes on where it stopped: nothing is skipped, and the silence is counted. While somebody wants to see the
// sound, the same thread writes it into a ring for them, with the same joins and fades.
class Mixer {
public:
    Mixer(Render &render, Bell &bell, Bell &control);
    ~Mixer();

    // The newest plan wins. Gives its number. `control` is rung when its take is there.
    uint32_t plan(Plan newest);
    uint32_t ready() const { return ready_.load(); } // the plan whose take is there, 0: it has to be made again
    int64_t begins() const { return begins_.load(); } // the frame of the sound at which that plan is first heard
    // The plan that was given up because there was too little memory: nothing more comes of it. `control` is rung then too.
    uint32_t lacked() const { return lacked_.load(); }

    // What follows the track that is heard, how it is joined to it, how loud they are, or their treatment has changed. The row
    // begins with that track. However many changes come one after the other, each take is heard before the next one is
    // made: the sound follows a hand that moves, and never waits for it to rest.
    void change(std::vector<Cue> row, Treatment treatment);
    uint64_t heard() const { return heard_.load(); } // the deck of the newest plan that is given out now, 0: none yet
    bool low() const { return low_.load(); }         // less than half a minute of the newest row is left

    void ring(std::shared_ptr<Ring> wanted); // where the sound is to be seen from now on. Null: nowhere

    std::vector<Segment> segments(); // which track is heard where, in the order of the sound
    uint64_t stalled() const { return stalled_.load(); }  // frames of silence because a track's frames were too late
    uint64_t stalls() const { return stalls_.load(); }    // how often
    uint64_t refused() const { return refused_.load(); }  // takes the render thread did not accept; each was made again
    uint64_t limited() const { return limited_.load(); }  // frames that the limiter has made quieter

private:
    // A take in the making.
    struct Lane {
        Lane(uint64_t is, uint32_t channels, int64_t capacity, int64_t begins, const Take *after, uint32_t number, bool fresh)
            : serial(is), take(channels, capacity, begins, after, number, fresh), seen(size_t(capacity) * channels), mixed(begins)
        {
        }
        float *seenAt(int64_t frame) { return seen.data() + size_t(frame % take.capacity) * take.channels; }

        const uint64_t serial;  // no two have the same
        Take take;
        std::vector<float> seen; // the take's frames as the Visualizers see them
        int64_t mixed;          // frames before this one are there; the last hundredth of a second is not yet released
        int64_t first = 0;      // the plan's first frame, from which on the segments count the reel's frames
        uint32_t turn = 0;      // the finish's frames belong to this lane as long as no newer turn has begun
        int64_t blendUntil = 0; // up to here the old sound already lies in the take and the new one is added to it
        int64_t riseAt = 0, riseFrames = 0;
        bool stalled = false, done = false;
        std::vector<Segment> segments;
    };

    // Which take the ring has its sound from.
    struct Shown {
        uint64_t serial = 0; // 0: none
        int64_t begins = 0;
    };

    void run();
    void pass();
    void giveUp();
    void takeRing();
    void takePlan();
    void takeRow();
    void settleFates();
    void go();
    void again();
    void build();
    void fill(Lane &lane, int64_t until);
    void write(Lane &lane, int64_t count, double quieter);
    void silence(Lane &lane, int64_t until);
    void fadeOut(Lane &lane);
    void mark(Lane &lane, const Reel::Name &name, int64_t place);
    void mark(Lane &lane, Segment is);
    void publish(const Lane &lane);
    void show();
    void tell();
    static int64_t placeAt(const Lane &lane, int64_t sound);
    bool isHeard() const { return live_ && live_->take.number == taken_; } // something of the newest plan
    int64_t frames(int64_t ms) const { return ms * format_.rate / 1000; }

    Render &render_;
    Bell &bell_;
    Bell &control_;

    // The mixer thread's own.
    Format format_;
    int64_t capacity_ = 0;
    std::vector<Cue> cues_; // the newest row
    Treatment treatment_;
    std::unique_ptr<Finish> finish_; // for one stream
    std::vector<std::unique_ptr<Lane>> lanes_;
    Lane *live_ = nullptr, *next_ = nullptr; // what is heard, and what is offered
    std::vector<double> scratch_;
    std::vector<uint8_t> depths_;
    std::vector<float> seen_;
    std::shared_ptr<Ring> ring_;
    Shown shownLive_, shownNext_;
    uint64_t made_ = 0; // lanes
    int64_t start_ = 0; // where the plan begins in its first track
    int64_t lead_ = 0;
    int64_t target_ = 0, place_ = 0; // for a take from the present: its first frame, and the reel's that belongs there
    uint32_t turn_ = 0, taken_ = 0;
    size_t holds_ = 0; // tracks in the reel, when it was last asked
    bool building_ = false;
    bool jump_ = false; // the take in the making begins where the plan does, and not at the present

    Mutex mutex_; // guards what follows
    Plan plan_;
    uint32_t planned_ = 0;
    std::vector<Cue> row_; // a change nobody has taken yet, and its treatment
    Treatment coming_;
    bool changed_ = false;
    std::vector<Segment> segments_;
    std::shared_ptr<Ring> wantedRing_;
    bool otherRing_ = false;

    std::atomic<uint32_t> ready_ { 0 }, lacked_ { 0 };
    std::atomic<int64_t> begins_ { 0 };
    std::atomic<uint64_t> heard_ { 0 };
    std::atomic<bool> low_ { false };
    std::atomic<uint64_t> stalled_ { 0 }, stalls_ { 0 }, refused_ { 0 }, limited_ { 0 };
    std::atomic<bool> quit_ { false };
    std::thread thread_;
};

} // namespace srpss_audio
