#pragma once

#include <memory>
#include <string>
#include <vector>

#include "../io/shared_memory.h"
#include "../ring_layout.h"
#include "render.h"
#include "take.h"

namespace srpss_audio {

// The sound for the Visualizers, in memory that other programs can read (ring_layout.h). One thread writes it, the mixer's,
// and waits for nobody. Its past and its future together are as long as the memory: the oldest is overwritten.
class Ring {
public:
    // Big enough for a stream like this one, and for every one with less data. Null: there is none, and why.
    static std::shared_ptr<Ring> make(const Format &stream, Reason &why);
    ~Ring(); // tells whoever still looks that nobody will write here any more

    const std::string &name() const { return memory_->name(); }
    bool holds(const Format &stream) const { return blockBytesFor(stream) <= lane_.blockBytes; }

    // The mixer's side.
    void begin(const Format &stream); // another stream, whose frames count from 0
    int64_t written() const { return lane_.written; } // the next frame that is wanted
    // From this frame on another sound will come than the one that is here.
    void back(int64_t place);
    // `count` frames from `place` on, and what is heard where, in the order of the sound. What lies between written() and
    // `place` is left out: nobody finds it there.
    void write(int64_t place, const float *sound, int64_t count, const std::vector<Segment> &segments);
    void tell(const Clock &clock, int64_t time); // at this time, with all that was written

private:
    explicit Ring(std::unique_ptr<SharedMemory> memory, uint32_t blockBytes);
    static uint32_t blockBytesFor(const Format &stream);
    ring::Block &headOf(int64_t number) const;
    void publish();

    const std::unique_ptr<SharedMemory> memory_;
    ring::Now now_ {};
    ring::Lane lane_ {};
    uint64_t turn_ = 0; // of the blocks
};

} // namespace srpss_audio
