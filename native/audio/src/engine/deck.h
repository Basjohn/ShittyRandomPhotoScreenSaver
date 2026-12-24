#pragma once

#include <atomic>
#include <memory>
#include <thread>
#include <vector>

#include "../base/watch.h"
#include "../track.h"
#include "bell.h"
#include "song.h"

namespace srpss_audio {

// One track, which is a song or a part of one, and about four seconds of it, unpacked ahead by a thread of its own in the
// file's own numbers. The mixer takes from it; a slow disk or decoder is felt here first and nowhere else. Two more seconds
// that were taken already stay, so that the mixer can mix them once more.
class Deck {
public:
    enum class Stage : uint8_t { Opening, Open, Failed };

    // `mixer` is rung when frames have arrived or the track has ended; `control` when the track is open, ready() or has
    // failed, when more has become known about the song, and when the thread is gone.
    Deck(std::shared_ptr<Song> song, uint64_t part, Bell &mixer, Bell &control);
    ~Deck();

    const std::shared_ptr<Song> &song() const { return song_; }
    uint64_t part() const { return part_; }
    uint64_t serial() const { return serial_; } // no two decks have the same
    Stage stage();
    CodecId codec() const { return codec_; } // these three once it is open
    const Format &format() const { return format_; }
    const Loudness &loudness() const { return loudness_; }
    int64_t frames();                                // of this part, -1: unknown until its end
    bool ready();                                    // its first tenth of a second is unpacked, so it can be joined to another
    bool tries() const { return tries_.load(); }     // its drive gives nothing and is waited for. `control` is rung then too
    Reason ending();                                 // how the track ended, once all of it is unpacked, or why it has failed

    // The mixer's side. seek() throws away what is unpacked, unless the frame is there. place() is the frame that comes
    // next. waiting() says how many frames are there and whether that is all that will come. mix() turns up to n of them
    // into the mixer's numbers (full scale is 1.0).
    void seek(int64_t frame);
    int64_t place();
    int64_t waiting(bool &all);
    int64_t mix(double *to, int64_t n);

    // Lets the thread end, whatever it is reading or looking for; gone() once it has. Nothing is told any more. Only a
    // system that is just being asked for a piece of the file, such as one with a dead network drive, takes its time.
    void retire();
    bool gone() const { return gone_.load(); }

    bool quiet() const { return gone() || bell_.quiet(); }
    uint64_t wakes() const { return bell_.wakes(); }
    uint32_t rings() const { return bell_.now(); }

private:
    void run();
    bool lookAhead();
    void unpack();

    const std::shared_ptr<Song> song_;
    const uint64_t part_, serial_;
    Bell &mixer_;
    Bell &control_;
    Bell bell_;
    std::atomic<bool> quit_ { false }; // from then on nothing of the file is read
    std::unique_ptr<Track> track_; // the decoder thread's
    CodecId codec_ = CodecId::Pcm;
    Format format_;
    Loudness loudness_;
    size_t capacity_ = 0, ahead_ = 0; // frames of room, and how many of them are unpacked ahead
    bool explores_ = true; // it looks at the song's further parts

    Mutex mutex_; // guards what follows
    Stage stage_ = Stage::Opening;
    int64_t frames_ = -1;
    std::vector<uint8_t> ring_; // the bytes between read_ and write_ belong to the mixer, the others to the decoder
    size_t read_ = 0, held_ = 0, behind_ = 0; // behind_: frames before read_ that are still there
    int64_t next_ = 0; // the track's frame at read_
    int64_t place_ = -1; // a seek not yet carried out
    uint32_t turn_ = 0;  // counts seeks: what was unpacked for an older one is not wanted
    bool ended_ = false, ready_ = false;
    Reason ending_;

    std::atomic<bool> leave_ { false }; // the thread is wanted for the sound: set under the lock, read by what it does else
    std::atomic<bool> tries_ { false }, gone_ { false };
    std::thread thread_;
};

} // namespace srpss_audio
