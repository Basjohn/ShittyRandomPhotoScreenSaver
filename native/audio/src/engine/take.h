#pragma once

#include <atomic>
#include <cstdint>
#include <limits>
#include <vector>

namespace srpss_audio {

// All positions here count frames of the finished sound since its format was chosen. Silence while the player stands
// still is not part of it.
constexpr int64_t kNever = INT64_MAX;

// From frame `sound` on, track `track` is heard from its frame `frame` on.
struct Segment {
    int64_t sound = 0;
    uint64_t track = 0;
    int64_t frame = 0;
    uint32_t rate = 0; // the track's frames for each second. 0: it waits there, its frames came too late
    int64_t place = 0; // the mixer's own count of the same frame, in which it does not wait
    uint64_t deck = 0; // Deck::serial() of the one it comes from: a track may have several, one behind the other
    // For the Visualizers: what the track's numbers are multiplied by for them, without the equalizer, and the loudness of
    // the track itself, in LUFS, if anybody knows it.
    float level = 1.0f;
    float loudness = std::numeric_limits<float>::quiet_NaN();

    // The track's frame at frame `now` of a sound with `stream` frames for each second.
    int64_t at(int64_t now, uint32_t stream) const
    {
        return stream ? frame + (now - sound) * int64_t(rate) / int64_t(stream) : frame;
    }
};

// What a stream must be able to hold to keep a frame's numbers as they are: that many bits, or one of these.
constexpr uint8_t kSilence = 1;
constexpr uint8_t kSingle = 64;  // a 32 bit float
constexpr uint8_t kDouble = 65;  // a 64 bit float
constexpr uint8_t kAltered = 255; // they are not the file's any more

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
          released(first), ring(size_t(frames) * channelCount), depths(size_t(frames), kAltered), taken(size_t(frames), 1.0f)
    {
    }

    double *at(int64_t frame) { return ring.data() + size_t(frame % capacity) * channels; }
    uint8_t *depth(int64_t frame) { return depths.data() + size_t(frame % capacity); } // one of the above for each frame
    // What the frame was divided by to make room for the speakers' wishes. The volume gives it back as far as it can.
    float *quieter(int64_t frame) { return taken.data() + size_t(frame % capacity); }
    int64_t run(int64_t frame) const { return capacity - frame % capacity; } // frames until the ring starts again

    const uint32_t channels;
    const int64_t capacity;
    const int64_t begins;
    const Take *const after; // its first frames fade over from this one; null: from silence
    const uint32_t number;   // the plan it was made for
    const bool fresh;        // it starts with a track's very first frame, which is never faded in
    std::atomic<int64_t> released;       // frames before this one are finished
    std::atomic<int64_t> ends { kNever };
    std::atomic<uint64_t> last { 0 };    // the deck it ends with, once it does
    std::atomic<Fate> fate { Fate::Open };

private:
    std::vector<double> ring;
    std::vector<uint8_t> depths;
    std::vector<float> taken;
};

} // namespace srpss_audio
