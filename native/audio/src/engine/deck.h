#pragma once

#include <functional>
#include <memory>
#include <thread>
#include <vector>

#include "../base/watch.h"
#include "../track.h"
#include "bell.h"

namespace srpss_audio {

// Opens the bytes of a track. Called on the deck's own thread, so a sleeping disk keeps nobody else waiting.
using Opener = std::function<std::unique_ptr<Reader>(Reason &)>;

// One track and about four seconds of it, unpacked ahead by a thread of its own in the file's own numbers. The mixer
// takes from it; a slow disk or decoder is felt here first and nowhere else. Two more seconds that were taken already
// stay, so that the mixer can mix them once more.
class Deck {
public:
    enum class Stage : uint8_t { Opening, Open, Failed };

    // `control` is rung when the track is open, ready(), has failed or the thread is gone; `mixer` when frames have arrived
    // or the track has ended.
    Deck(Opener opener, uint64_t id, Bell &mixer, Bell &control);
    ~Deck();

    uint64_t id() const { return id_; }
    Stage stage(Reason &reason);
    CodecId codec() const { return codec_; } // these three once it is open
    const Format &format() const { return format_; }
    const Loudness &loudness() const { return loudness_; }
    int64_t frames();                                // -1: unknown until the end
    bool ready();                                    // its first tenth of a second is unpacked, so it can be joined to another
    Reason ending();                                 // how the track ended, once all of it is unpacked
    std::vector<Gap> gaps();                         // Track::gaps(), as far as it is unpacked

    // The mixer's side. seek() throws away what is unpacked, unless the frame is there. place() is the frame that comes
    // next. waiting() says how many frames are there and whether that is all that will come. mix() turns up to n of them
    // into the mixer's numbers (full scale is 1.0).
    void seek(int64_t frame);
    int64_t place();
    int64_t waiting(bool &all);
    int64_t mix(double *to, int64_t n);

    // Lets the thread end; gone() once it has. A thread that waits for a dead network drive takes its time.
    void retire();
    bool gone() const { return gone_.load(); }

    bool quiet() const { return gone() || bell_.quiet(); }
    uint64_t wakes() const { return bell_.wakes(); }
    uint32_t rings() const { return bell_.now(); }

private:
    void run(const Opener &opener);
    void unpack();

    const uint64_t id_;
    Bell &mixer_;
    Bell &control_;
    Bell bell_;
    std::unique_ptr<Track> track_; // the decoder thread's
    CodecId codec_ = CodecId::Pcm;
    Format format_;
    Loudness loudness_;
    size_t capacity_ = 0, ahead_ = 0; // frames of room, and how many of them are unpacked ahead

    Mutex mutex_; // guards what follows
    Stage stage_ = Stage::Opening;
    int64_t frames_ = -1;
    std::vector<Gap> gaps_;
    std::vector<uint8_t> ring_; // the bytes between read_ and write_ belong to the mixer, the others to the decoder
    size_t read_ = 0, held_ = 0, behind_ = 0; // behind_: frames before read_ that are still there
    int64_t next_ = 0; // the track's frame at read_
    int64_t place_ = -1; // a seek not yet carried out
    uint32_t turn_ = 0;  // counts seeks: what was unpacked for an older one is not wanted
    bool ended_ = false, ready_ = false, quit_ = false;
    Reason ending_;

    std::atomic<bool> gone_ { false };
    std::thread thread_;
};

} // namespace srpss_audio
