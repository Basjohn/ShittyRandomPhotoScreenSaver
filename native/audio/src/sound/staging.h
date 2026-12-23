#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

#include "../base/format.h"
#include "../base/reason.h"
#include "lows.h"
#include "surround.h"

namespace srpss_audio {

// What the user says of the speakers of one device, and what they want from them.
struct Room {
    enum class Kind : uint8_t { AsTheDeviceSays, Headphones, Stereo, StereoAndBass, Four, Five, Seven };
    enum class Upmix : uint8_t { Off, Everywhere, Surround };

    // One speaker.
    struct Place {
        double level = 0.0;    // dB
        double distance = 0.0; // metres to the listener. 0: nobody has measured, it is as far away as the farthest one
        bool there = true;

        bool operator==(const Place &) const = default;
    };
    static constexpr size_t kPlaces = 11;

    Kind kind = Kind::AsTheDeviceSays;
    std::array<Place, kPlaces> places {}; // in the order of the speakers' bits
    double crossover = 0.0;   // Hz: what lies below goes to the bass speaker, or to the front pair if there is none. 0: nothing
    bool boosted = false;     // the amplifier makes its bass channel 10 dB louder, as those for films do
    Upmix upmix = Upmix::Off; // of songs that have nothing for other speakers than the front pair
    double balance = 0.0;     // -1: only the left side is heard, 1: only the right one
    double crossfeed = 0.0;   // how much of each side the other ear hears as well, 0 to 1. Only where there is but a front pair
    bool mono = false, swapped = false;

    bool operator==(const Room &) const = default;
};

Reason refusal(const Room &room); // what is wrong with it, if anything is
// The speakers there are, among those the stream has channels for. 0: nobody knows where any of them stands.
uint32_t speakersOf(const Room &room, const Format &stream);

// Everything that is done to the sound for the speakers of a room, worked out for one stream. It never changes: another wish
// is another one of these. Whatever it does to a song in stereo, no speaker gets more than full scale by it, because all of
// it is made quieter by as much as that needs.
class Staging {
public:
    static constexpr double kMostSeconds = 0.6; // of memory()

    Staging(const Room &room, const Format &stream);

    const Room room;
    const Format stream;

    bool nothing() const { return nothing_; } // the sound would come out as it goes in
    bool copies() const { return copies_; }   // every number stays what it is, but some are heard from more speakers or others
    double quieter() const { return quieter_; } // what every number is divided by
    int64_t ahead() const { return ahead_; }    // so many frames behind the one that comes out it must know
    int64_t memory() const { return memory_; }  // after so many frames it no longer matters what was before them, but for
    static constexpr size_t kRemembered = 2;    // so many numbers that whoever uses it keeps beside them. Zero: nothing came yet

private:
    friend class Stage;

    enum class Side : uint8_t { Left, Right, Middle, Bass };
    // One of the speakers that are there.
    struct Outlet {
        uint32_t channel = 0; // of the sound that is made for it
        uint32_t to = 0;      // and the one it goes out by
        Side side = Side::Middle;
        bool front = false;   // of the front pair
        bool around = false;  // beside the listener or behind
        bool parted = false;  // its lows are taken out
        bool relieved = false; // and are heard elsewhere
        double level = 1.0;
        int64_t late = 0;     // frames
        std::vector<double> between {}; // the filter for a part of a frame. Empty: whole frames
    };

    void place(uint32_t there);
    void delay();
    void measure();

    std::vector<Outlet> outlets_;
    size_t left_ = 0, right_ = 0;        // of them: the front pair
    std::optional<size_t> centre_, bass_;
    size_t around_ = 0;                  // pairs beside the front one
    std::optional<Lows> lows_;
    std::optional<Surround> surround_;
    bool everywhere_ = false, crossfeed_ = false;
    double toBass_ = 1.0;                // what the lows are multiplied by for the bass speaker
    double feed_ = 0.0, falls_ = 0.0;    // of the crossfeed: what comes in, and what is left after a frame
    double room_ = 0.0;                  // the part of the room that leaves the front
    int64_t latest_ = 0, taps_ = 0;      // the longest delay in whole frames, and the length of the filters for the rest
    bool nothing_ = false, copies_ = false;
    double quieter_ = 1.0;
    int64_t ahead_ = 0, memory_ = 0;
};

// The sound on its way through one of those.
class Stage {
public:
    static constexpr int64_t kMostFed = 4096; // frames at once

    explicit Stage(std::shared_ptr<const Staging> staging);

    // `count` frames go in, `place` is the first one's, and as many come out in their place: those that lie ahead() before
    // them. `own` says of each that goes in whether its song has sound for more than the front pair. The same numbers come
    // out however they are cut into pieces.
    void pass(double *remembered, double *frames, const uint8_t *own, int64_t count, int64_t place);

private:
    using Row = std::vector<double>;

    void sides(double *remembered, int64_t count);
    void part(int64_t count, int64_t place);
    void spread(int64_t count, int64_t place);
    void give(double *frames, int64_t count);

    const std::shared_ptr<const Staging> staging_;
    std::vector<Row> sounds_; // what every speaker is to play now
    Row gate_, lows_, left_, right_, shares_[3];
    // What is remembered of them.
    std::vector<Lows::Trail> trails_;
    std::vector<Past> parting_, spreading_, waiting_;
    Past gates_;
    Surround::Trail trail_;
};

} // namespace srpss_audio
