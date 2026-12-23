#pragma once

#include <atomic>
#include <cstdint>
#include <vector>

namespace srpss_audio {

// All positions here count frames of the finished sound since its format was chosen. Silence while the player stands
// still is not part of it.
constexpr int64_t kNever = INT64_MAX;

// From frame `sound` on, frame `frame` of track `track` is heard.
struct Segment {
    int64_t sound = 0;
    uint64_t track = 0;
    int64_t frame = 0;
    bool moving = true; // false: the track waits there, its frames came too late
};

// The finished sound, mixed about half a second ahead. The mixer fills it, the render thread empties it. A change of plan
// becomes a second take, and the render thread goes over to it exactly at frame `begins`.
struct Take {
    enum class Fate : uint8_t {
        Open,    // offered, not yet heard
        Playing, // the render thread reads it
        Refused, // it came too late or no longer fits: the render thread does not know it any more
        Over     // it was heard and is done with
    };

    Take(uint32_t channelCount, int64_t frames, int64_t first, const Take *before, uint32_t plan, bool isFresh)
        : channels(channelCount), capacity(frames), begins(first), after(before), number(plan), fresh(isFresh),
          released(first), ring(size_t(frames) * channelCount)
    {
    }

    double *at(int64_t frame) { return ring.data() + size_t(frame % capacity) * channels; }
    int64_t run(int64_t frame) const { return capacity - frame % capacity; } // frames until the ring starts again

    const uint32_t channels;
    const int64_t capacity;
    const int64_t begins;
    const Take *const after; // its first frames fade over from this one; null: from silence
    const uint32_t number;   // the plan it was made for
    const bool fresh;        // it starts with a track's very first frame, which is never faded in
    std::atomic<int64_t> released;       // frames before this one are finished
    std::atomic<int64_t> ends { kNever };
    std::atomic<Fate> fate { Fate::Open };

private:
    std::vector<double> ring;
};

} // namespace srpss_audio
