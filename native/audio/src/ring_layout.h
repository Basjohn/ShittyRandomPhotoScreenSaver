#pragma once

#include <cstddef>
#include <cstdint>

// The shared memory through which the sound reaches the Visualizers, byte for byte: a header, a head for each block, and
// the sound. smp/audio/ring_layout.py says the same, and tests/test_smp_ring.py holds the two equal. Whoever changes
// anything here, or what it means, raises this number. All numbers are the computer's own, low byte first.
#define SRPSS_AUDIO_RING_ABI 2

// What every reader owes the listener (section 5 of the design page):
// - The frame that is heard now follows from Now and the time, and from nothing else.
// - A clock that stands, or that nobody has renewed for kDeadAfter, means silence. So do frames before `since`, from
//   `until` on and from Lane::written on. The others are to be multiplied by the fade.
// - Nobody waits for an even `turn`: a writer that was killed in the middle never comes to it. What was read before holds
//   until it is too old.
// - Of a block, `after` is read first, then its number and its sound, and `before` last. If the two are not the same, or the
//   number is another one than was looked for, the writer was there first: on from the present. In any other order a reader
//   can get the number of the old sound with the turns of the new one, and never knows.
namespace srpss_audio::ring {

constexpr char kMagic[8] = { 'S', 'R', 'P', 'S', 'S', 'R', 'N', 'G' };
constexpr uint64_t kNowAt = 64;       // where Now lies, and behind it the lanes
constexpr uint64_t kLanesAt = 192;
constexpr uint64_t kHeaderBytes = 4096;
constexpr uint32_t kBlocks = 2048;
constexpr uint32_t kBlockBytes = 4096; // of sound. A stream with much more data has blocks of a multiple of it
constexpr int64_t kDeadAfter = 250000000; // nanoseconds

// What begins in a block.
constexpr uint32_t kNewTrack = 1;
constexpr uint32_t kJump = 2; // the same track goes on somewhere else
constexpr uint32_t kGap = 4;  // it waits, because its frames came too late

// Of the whole memory. Only `turn` ever changes: it is odd while what follows up to the blocks is being written.
struct Head {
    char magic[8];
    uint32_t abi;
    uint32_t lanes;
    uint64_t bytes;
    uint64_t turn;
};

// The clock, as the render thread has written it (Clock in engine/render.h), and the state of the sound.
struct Now {
    uint32_t open;     // 0: nobody writes here any more. There may be another memory with another name
    uint32_t epoch;    // of the stream: with another one all frames count from 0 again
    uint32_t revision; // rises when sound that was already here, but not yet heard, has become another one
    uint32_t spare;
    int64_t renewed;   // when this was written: nanoseconds of the steady clock, Python's perf_counter_ns
    double pace;       // frames a second, as the device really runs. 0: it stands
    int64_t frame;     // this one is heard
    int64_t heard;     // at this time
    int64_t since;     // the sound began again with this one
    int64_t until;     // and will stand before this one
    double fadeFrom;   // the level around a play or pause, on a straight line
    double fadeTo;
    int64_t fadeBegins;
    int64_t fadeFrames;
};

// One sound. There is one: every channel of the stream at its own rate, as 32 bit floats, behind the equalizer and before
// everything that is done for the speakers, the limiter and the volume. Every song whose loudness is known is in it at
// -18 LUFS, whatever the listener's gain is, and any other one as the listener gets it: one number for a whole song, so it
// may pass full scale. Frame f lies in the block with the number f / frames, and that one at the place number % blocks.
struct Lane {
    uint64_t heads;      // where the blocks' heads begin
    uint64_t sound;      // and their sound
    uint32_t blocks;
    uint32_t blockBytes; // from the sound of one block to that of the next: frames * channels floats, and what is over
    uint32_t rate;       // 0: there was no stream yet
    uint32_t channels;
    uint32_t layout;     // the speakers' bits, 0: unknown
    uint32_t frames;     // in a block
    int64_t written;     // up to this frame the sound is there
};

struct Block {
    uint64_t before;  // the turn in which it is written: the first thing that changes
    int64_t number;
    uint64_t track;   // what is heard from its frame `from` on
    int64_t frame;    // which frame of that track
    uint32_t rate;    // and how many of them a second. 0: it waits
    uint32_t from;    // 0, or where in the block something else begins. Before that it is what the block before says
    uint32_t begins;  // what does: the bits above
    uint32_t heard;   // bits of the channels in which there is any sound
    float level;      // what the track's numbers are multiplied by here
    float loudness;   // of the track itself, in LUFS. No number: nobody knows
    uint64_t after;   // the same turn, once all of it is there
};

static_assert(sizeof(Head) == 32 && sizeof(Now) == 96 && sizeof(Lane) == 48 && sizeof(Block) == 64);
static_assert(kNowAt + sizeof(Now) <= kLanesAt && kLanesAt + sizeof(Lane) <= kHeaderBytes);

} // namespace srpss_audio::ring
