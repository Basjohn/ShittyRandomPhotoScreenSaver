#pragma once

#include <chrono>
#include <deque>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "../base/watch.h"
#include "../io/system_event.h"
#include "../sound/equalizer.h"
#include "../sound/gain.h"
#include "deck.h"
#include "mixer.h"
#include "output.h"
#include "render.h"

namespace srpss_audio {

// How the user wants the sound to be treated.
struct Wishes {
    Leveling leveling = Leveling::Off; // whose loudness brings them to one level
    double more = 0.0;                 // dB on top of that
    Join::Kind join = Join::Kind::Gapless;
    double seconds = 0.0;              // of a fade
    Equalizing equalizer {};
    bool night = false;                // loud places are turned down and quiet ones up
    bool voice = false;                // the leading voice stands further forward

    bool operator==(const Wishes &) const = default;
};

// One wish of the user. The number only rises: a late or repeated command is recognised and refused.
struct Command {
    enum class Kind : uint8_t { Track, Play, Pause, Seek, Stop, Volume, Mute, Output, Next, Sound, Ring, Measured, Devices };

    uint64_t number = 0;
    Kind kind = Kind::Play;
    uint64_t track = 0; // Track, Next: the number the host gave this playing of the file. Seek: the track that is meant, 0: any.
                        // Measured: the one it was
    int64_t frame = 0;  // Track, Seek: where in it, as State counts
    Opener opener;      // Track; none: one that was named by Next. Next; none: nothing follows
    double level = 1.0; // Volume: what every number is multiplied by, 0 to 1
    bool on = false;    // Mute, Ring. Next: the music goes on from the one before, so they are joined without a gap
    std::string device {}; // Output: where the sound goes from now on; empty: wherever the system plays. Volume: the device it is
                        // meant for, and if that is not in use only its row changes. Empty: the one the state shows, or, if nobody
                        // has named a device so far, every one
    uint64_t after = 0; // Next: the track it follows. Whatever followed that before is forgotten
    Wishes wishes {};   // Sound
    // Track, Next: what somebody has measured of the song (measure.h), as far as it is known already. It counts where a tag
    // would, if the file has none. Measured: the same, known only now. A song of which something was heard keeps its gain
    // until it is played anew, and only the Visualizers go over to the number.
    Loudness measured {};
    std::vector<uint8_t> line {}; // beside it, the song's loudness line (Meter::line). Empty: nobody has it
    std::vector<uint8_t> voice {}; // and where its leading voice lies (VoiceLine), the same
    std::shared_ptr<const DeviceTable> table {}; // Devices: what holds for each from now on, in place of all that held before
};

// What must not be lost: every command's answer and every track's end. `serial` rises by one from result to result.
struct Result {
    enum class Kind : uint8_t { Done, Refused, TrackEnded, TrackFailed, OutputFailed };

    uint64_t serial = 0;
    Kind kind = Kind::Done;
    uint64_t of = 0; // the command's or the track's number
    Reason reason;   // TrackEnded: failed() if the file ended or broke before the sound was over
};

// Everything about an engine at one moment. The place in the track is where(clock.at(time)).
struct State {
    enum class Phase : uint8_t { Empty, Opening, Playing, Paused, Ended };

    Phase phase = Phase::Empty;
    uint64_t track = 0;
    CodecId codec = CodecId::Pcm; // of the track, as long as its format is known
    bool narrow = false; // how wide the track's sounds are is not played. That is no fault
    Format format;       // of the track as it begins. Its frames are counted at this rate, whatever it may change to
    int64_t frames = -1; // its length, -1: unknown until its end
    bool waiting = false; // the drive gives nothing just now and is tried again. What is unpacked already plays on
    bool open = false;   // the output is in use
    Format given;        // the output's format, or the last one it had. Where it is not the track's, the sound is converted
    OutputState output;
    double volume = 1.0; // the device's that is in use, 0 where there is none. These five outlive every track
    bool known = false;  // that device has a row of its own. Else its volume is nobody's choice yet
    int later = 0;       // milliseconds by which it is heard later than it says: the clock has them in it
    bool muted = false;
    Wishes wishes;
    Gain gain;           // what is done to the track's level, and why
    bool equalized = false; // the equalizer's curve is not flat: the sound goes through it
    double highest = 0.0, pregain = 0.0; // dB: the highest point of that curve, and the gain before it
    uint32_t there = 0;     // the output's speakers that are used, as bits. 0: nobody knows where any of them stands
    bool staged = false;    // something is done to the sound for them
    double quieter = 0.0;   // dB: so much of the level that takes, and the volume gives back as far as it has room
    uint64_t next = 0;   // the track that follows, 0: none
    std::string ring;    // the name of the memory in which the sound can be seen (ring_layout.h). Empty: it is not there
    bool pure = false;   // every number of the last sound was the file's own: nothing was added, changed or left out
    Clock clock;         // as Clock::kept(): the place can be computed from it until there is news
    std::vector<Segment> segments;
    std::vector<Result> results; // the last 64

    uint64_t stalls = 0, stalled = 0; // how often a track came too late, and the frames of silence it cost
    std::vector<Gap> gaps;            // damaged places in the track that were bridged, about four seconds ahead of the ear
    uint64_t late = 0;                // frames of silence because the mixer was too late for the output
    uint64_t refused = 0;             // takes that were made twice
    uint64_t limited = 0;             // frames made quieter because they would have passed full scale, half a second ahead
    uint64_t breaches = 0;            // what the render thread did and must not do
    uint64_t wakes = 0;               // of all the engine's threads together
    uint64_t news = 0;                // how often event() was set

    // The track and the frame heard at frame `sound` of the finished sound.
    Segment where(int64_t sound) const;
    // Whether somebody who knows only `before`, and computes the place from it, has to be told this one. What only counts is
    // no news, and neither is a clock that says the same as before.
    bool isNews(const State &before) const;
};

// The player's engine: commands in, sound out, one state. Several may live side by side. It knows files, samples and
// time, no settings, no playlist and no Qt. No shortage of memory ends it: what could not be done is told.
class Engine {
public:
    // The output must outlive it. `patience`: how long its end waits at most until what is heard has faded. 0 for an output
    // whose time somebody else moves on.
    Engine(Output &output, std::chrono::milliseconds patience);
    ~Engine();

    void command(Command command);
    State state();
    // One of the system's own (SystemEvent::handle), set while state() has news it has not told yet: whoever sleeps until
    // then, and calls state(), never has to ask without reason. It is for one such host, and goes with the engine.
    intptr_t event() const { return event_.handle(); }

    // For outputs with a clock of their own making: true once every thread has done all it can do for now. Without
    // `decoders`, those may still be busy or waiting for a disk; without `control`, that thread may wait for the system.
    bool settled(bool decoders = true, bool control = true);
    void settle(bool decoders = true);

private:
    // A track that follows, or a further part of the one before it. Its deck is there from half a minute before it is due.
    struct Following {
        std::shared_ptr<Song> song {};
        uint64_t part = 0;
        bool together = false;
        std::shared_ptr<Deck> deck {};
    };

    void run();
    bool pass();
    bool mayTry();
    void lack();
    void atOnce(const Command &command);
    void obey();
    Reason carryOut(Command &command);
    Reason follows(Command &command);
    void reconcile();
    bool hush();
    Want wish() const;
    bool follow();
    bool fits(const Format &stream) const;
    bool isElsewhere();
    const Room &room() const { return table_->of(device_).speakers; }
    Reason admit(Command &command);
    void adopt(const std::string &device);
    void look();
    bool exact() { return output_.alone() && render_.full(); } // as Treatment says
    int64_t place();
    void openOutput();
    Reason share(bool on);
    std::shared_ptr<Deck> load(const std::shared_ptr<Song> &song, uint64_t part);
    void prepare();
    void goOn();
    bool turn();
    void arrive(uint64_t heard);
    void end();
    void extend(size_t at, const Deck &before);
    std::vector<Cue> row();
    Cue cue(const std::shared_ptr<Deck> &deck, bool together);
    SpeakerMap mapOf(const Deck &deck) const;
    Gain gainFor(const Deck &deck, const SpeakerMap &map) const;
    std::shared_ptr<const NightPlan> nightFor(const Deck &deck, const Cue &cue, const Loudness &said) const;
    Treatment treatment();
    void reap();
    void report(Result::Kind kind, uint64_t of, Reason reason = {});
    void publish(bool isSeen);
    State newest();
    bool hasNews();
    void tell();

    SystemEvent event_;
    Mutex toldMutex_; // guards what follows
    State told_;      // what state() has given last
    uint64_t news_ = 0;
    bool isSet_ = false;

    Output &output_;
    const std::chrono::milliseconds patience_;
    Bell bell_, mixerBell_;
    Render render_;
    Mixer mixer_;

    // The control thread's own.
    std::shared_ptr<Deck> deck_;
    std::deque<Following> following_;
    std::vector<Cue> row_; // what the mixer was given last, and how that is treated
    Treatment through_;
    std::shared_ptr<const Equalizer> equalizer_; // the newest curve's, for the stream it was last asked for
    std::shared_ptr<const Staging> staging_;     // and so for the room
    std::shared_ptr<const Lift> lift_;           // and for the voice. Null: nobody wishes for that
    Curve curve_;
    std::vector<std::shared_ptr<const RateFilter>> filters_; // the last ones that were needed
    std::shared_ptr<Ring> ring_; // null: nobody wants to see the sound
    Wishes wishes_;
    Format format_, given_; // the stream the sound is mixed for, and what the output said when it was opened
    std::string device_;    // the device of that stream
    std::shared_ptr<const DeviceTable> table_ = std::make_shared<const DeviceTable>();
    bool isTold_ = false;   // somebody has sent one
    bool isSaid_ = false;   // somebody has said how loud it is to be, if only by the row of a device
    Gain gain_;             // of the track that is heard, once it is open
    int64_t from_ = 0;
    uint64_t last_ = 0;
    uint32_t plan_ = 0, stream_ = 0, surprises_ = 0;
    double volume_ = 1.0;
    bool muted_ = false;
    bool playing_ = false;   // the user's wish
    bool planDue_ = false;   // a new place has to go to the mixer
    bool atEnd_ = false;
    bool open_ = false, hushing_ = false, sounding_ = false;
    bool moving_ = false; // the stream ends for the output's own reasons, not for the user's
    bool renews_ = false; // the next plan is for another stream
    bool listens_ = false; // to the output's devices
    OutputState seen_;     // what the output said of itself last, for publish()
    uint32_t tries_ = 0;  // of what there was no memory for, and when that was last
    std::chrono::steady_clock::time_point lacked_ {};

    Mutex decksMutex_;
    std::vector<std::shared_ptr<Deck>> decks_; // changed only by the control thread

    Mutex mutex_; // guards what follows
    std::vector<Command> commands_;
    uint64_t sent_ = 0; // the newest one's number
    std::string ears_;  // the device whose volume the sound has. Changed only by the control thread. Empty: none so far
    bool isStranger_ = false; // it has no row, and nobody has said how loud it is to be
    bool apart_ = false; // somebody tells the devices apart: has sent a table, or a volume with a name
    uint64_t spoken_ = 0; // the last volume that this device's sound follows although it may not have been carried out yet
    uint64_t tableDue_ = 0; // the newest table that waits to be carried out. 0: none
    uint64_t muteSaid_ = 0; // the newest command that mutes, or takes that back
    State state_;
    uint64_t serial_ = 0;

    std::atomic<bool> quit_ { false };
    std::thread thread_;
};

} // namespace srpss_audio
