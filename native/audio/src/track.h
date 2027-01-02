#pragma once

#include <limits>
#include <memory>
#include <vector>

#include "base/digest.h"
#include "codecs/codec.h"
#include "containers/container.h"
#include "io/reader.h"

namespace srpss_audio {

// A place where the file is damaged and the song goes on behind it.
struct Gap {
    int64_t frame = 0;  // where in the track
    int64_t frames = 0; // of silence there
    bool exact = true;  // as many as were lost. false: the file does not say how many that were

    bool operator==(const Gap &) const = default;
};

// One opened track: frames of its finished sound, counted from 0. This is the only place that counts frames: it drops
// what an encoder put in front and behind and what a jump unpacks only as a run-up, so read() always continues exactly
// and seek() gives exactly the frame it was asked for. Used by one thread at a time.
//
// Sound that is lost becomes silence of the same length, so everything behind it stays in its place. The sound fades out
// before a gap and where a file breaks off, and in after a gap, which is why the last 10 ms are held back until it is known
// what follows.
class Track {
public:
    // `part`: where in the file it begins, as next() of the part before it says. 0: the file from its beginning.
    // `also` hears, while the file is opened, what its tags say beside the loudness. `mayGuess`: as in Contents. Such a track
    // is for looking at and not for playing.
    static std::unique_ptr<Track> open(std::unique_ptr<Reader> reader, Reason &reason, uint64_t part = 0, TagListener *also = nullptr,
                                       bool mayGuess = false);

    const Format &format() const { return contents_.format; }
    CodecId codec() const { return contents_.codec; }
    int64_t frames() const { return contents_.frames; } // -1: unknown until the end
    bool guessed() const { return contents_.guessed; }  // that is only about its length
    // Where in the file the song goes on as a track of its own, because its rate or its channels change there or another
    // recording begins. 0: nowhere. Most files say it at once, some only when that place is reached.
    uint64_t next() const { return contents_.next; }
    bool narrow() const { return contents_.narrow; } // how wide its sounds are is not played
    const Loudness &loudness() const { return contents_.loudness; }
    uint64_t packed() const { return contents_.packed; } // bytes that its sound takes in the file
    int64_t position() const { return position_; }

    // Up to `wanted` frames in format(). Fewer: the track has ended, ending() says how.
    size_t read(void *to, size_t wanted);
    void seek(int64_t frame);

    bool ended() const { return over_ && ready_ == 0; }
    const Reason &ending() const { return ending_; } // once it has ended. Not failed(): it was played to its end
    const std::vector<Gap> &gaps() const { return gaps_; } // in the order of the track, as far as it has been read; the first 1000

    // Some formats have packets of up to half a minute, and none of it can be heard before all of it is unpacked. This does
    // a small part of it, for whoever wants to be able to stop in between. False: read() has nothing to wait for before it
    // has given `wanted` frames.
    bool prepare(size_t wanted);
    // Work for a quiet moment: reads one more piece of the file into memory, or begins with the next long packet. False:
    // enough is there.
    bool readAhead();

    // For whoever reads all of a track, before its first frame: whether all of the file together says that it is not what it seemed to
    // be. A file that has nothing to say about it, or cannot be read, is played as it is.
    Reason examine() { return container_->examine(); }
    // For whoever reads all of a track and wants to know its packets again: each goes into `digest` as it comes from the
    // file. Once the track has ended, skim() takes one more that gives no sound any more. False: there is none.
    void digest(Digest *digest) { digest_ = digest; }
    bool skim();

private:
    static constexpr int64_t kNowhere = std::numeric_limits<int64_t>::min();

    explicit Track(std::unique_ptr<Reader> reader) : reader_(std::move(reader)) { }
    int64_t mostLost() const;
    void bound();
    void take();
    void advance();
    Reason weigh();
    void append();
    void fadeOut();
    void finish(Reason reason);
    Reason why(Reason made) const;
    void remember(Gap gap);
    bool silentToTheEnd(int64_t wanted, int64_t end);

    std::unique_ptr<Reader> reader_;
    std::unique_ptr<Container> container_;
    std::unique_ptr<Codec> codec_;
    Contents contents_;
    Packet packet_;
    bool taken_ = false; // the packet was taken from the container early, with this step and this reason
    Step step_ = Step::End;
    Reason failure_;
    Block block_;
    uint32_t blockAt_ = 0, blockEnd_ = 0; // the part of the block that is wanted
    int64_t position_ = 0;
    int64_t reached_ = -1; // where the sound unpacked last ends

    std::vector<uint8_t> sound_;     // what comes next: `ready_` frames, from frame `at_` of it on
    size_t at_ = 0, ready_ = 0;
    size_t clean_ = 0;               // from this frame of it on nothing is faded, so a jump may go back to there
    bool closed_ = false;            // what follows them is `silence_` and then the block, or, when it is over_, nothing
    int64_t silence_ = 0;
    size_t edge_ = 0;                // the length of a fade
    size_t rising_ = 0;              // frames of the fade behind a gap that are still to come
    bool over_ = false;
    Reason ending_;

    // Since the last good sound.
    Reason trouble_;
    bool missed_ = false, guessed_ = false;
    uint64_t spent_ = 0; // bytes that gave no sound
    int64_t rightFrom_ = kNowhere; // in the coded sound: what comes before it leans on a packet that gave none, and is silent too
    int64_t wary_ = 0;   // so many frames have to hold the bound behind a packet that was far too loud before any is heard
    std::vector<Gap> gaps_;
    Digest *digest_ = nullptr;
};

} // namespace srpss_audio
