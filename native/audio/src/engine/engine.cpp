#include "engine.h"

#include <algorithm>

namespace srpss_audio {

namespace {
constexpr size_t kResults = 64;
constexpr uint32_t kMostSurprises = 4; // openings in a row that gave another format than was said
} // namespace

Segment State::where(int64_t sound) const
{
    Segment found { sound, track, 0, 0 };
    for (const Segment &segment : segments) {
        if (segment.sound > sound)
            break;
        found = segment;
    }
    found.frame = found.at(sound, clock.rate);
    found.sound = sound;
    if (found.track == track && frames >= 0)
        found.frame = std::min(found.frame, frames); // at another rate the last frame lasts a little longer
    return found;
}

Engine::Engine(Output &output)
    : output_(output), render_(output, mixerBell_, bell_), mixer_(render_, mixerBell_, bell_), thread_([this] { run(); })
{
}

Engine::~Engine()
{
    quit_.store(true);
    bell_.ring();
    thread_.join();
    render_.end(); // before the mixer, whose takes it reads
    if (open_) {
        output_.stop();
        output_.close();
    }
}

void Engine::command(Command command)
{
    {
        std::lock_guard lock(mutex_);
        commands_.push_back(std::move(command));
    }
    bell_.ring();
}

State Engine::state()
{
    State state;
    {
        std::lock_guard lock(mutex_);
        state = state_;
    }
    state.clock = render_.clock();
    state.segments = mixer_.segments();
    state.stalls = mixer_.stalls();
    state.stalled = mixer_.stalled();
    state.late = render_.late();
    state.pure = render_.pure();
    state.refused = mixer_.refused();
    state.breaches = watch::breaches.load();
    state.output = output_.state();
    state.wakes = bell_.wakes() + mixerBell_.wakes() + render_.wakes();
    std::lock_guard lock(decksMutex_);
    for (const auto &deck : decks_) {
        state.wakes += deck->wakes();
        if (deck->id() == state.track)
            state.gaps = deck->gaps();
    }
    return state;
}

bool Engine::settled(bool decoders)
{
    std::lock_guard lock(decksMutex_);
    const auto rings = [this] {
        uint32_t sum = bell_.now() + mixerBell_.now() + render_.rings();
        for (const auto &deck : decks_)
            sum += deck->rings();
        return sum;
    };
    // A sleeping thread only starts again when it is rung. If all sleep and nobody rang meanwhile, nothing is under way.
    const uint32_t before = rings();
    if (!bell_.quiet() || !mixerBell_.quiet() || !render_.quiet())
        return false;
    if (decoders)
        for (const auto &deck : decks_)
            if (!deck->quiet())
                return false;
    return rings() == before;
}

void Engine::settle(bool decoders)
{
    while (!settled(decoders))
        std::this_thread::yield();
}

void Engine::run()
{
    output_.listen(&bell_);
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        if (quit_.load())
            break;
        std::vector<Command> commands;
        {
            std::lock_guard lock(mutex_);
            commands.swap(commands_);
        }
        for (Command &command : commands)
            carryOut(command);
        output_.look();
        reconcile();
        output_.look(); // it may have become another one just now
        reap();
        publish();
    }
    output_.listen(nullptr);
}

void Engine::carryOut(Command &command)
{
    using Kind = Command::Kind;
    if (command.number <= last_) {
        report(Result::Kind::Refused, command.number, unsupported("This command is older than one already carried out."));
        return;
    }
    last_ = command.number;
    if (command.kind == Kind::Volume || command.kind == Kind::Mute) {
        if (command.kind == Kind::Volume && !(command.level >= 0.0 && command.level <= 1.0)) {
            report(Result::Kind::Refused, command.number, unsupported("A volume lies between 0 and 1."));
            return;
        }
        if (command.kind == Kind::Mute)
            muted_ = command.on;
        else
            volume_ = command.level;
        render_.volume(muted_ ? 0.0 : volume_);
    } else if (command.kind == Kind::Output) {
        if (Reason reason = output_.route(command.route); reason.failed()) {
            report(Result::Kind::Refused, command.number, std::move(reason));
            return;
        }
    } else if (command.kind == Kind::Track && command.opener) {
        deck_ = std::make_shared<Deck>(std::move(command.opener), command.track, mixerBell_, bell_);
        from_ = command.frame;
        planDue_ = true;
        begun_ = atEnd_ = false;
        std::lock_guard lock(decksMutex_);
        decks_.push_back(deck_);
    } else if (!deck_ || command.kind == Kind::Track) {
        report(Result::Kind::Refused, command.number, unsupported("There is no track."));
        return;
    } else if (command.kind == Kind::Seek) {
        from_ = command.frame;
        planDue_ = true;
    } else if (command.kind == Kind::Stop) {
        deck_.reset();
        playing_ = planDue_ = false;
    } else {
        playing_ = command.kind == Kind::Play;
    }
    report(Result::Kind::Done, command.number);
}

// Lets the output go once the sound has faded. False: not yet, the render thread will ring.
bool Engine::hush()
{
    if (open_ && !render_.parked()) {
        hushing_ = true;
        render_.want(Want::Halt);
        return false;
    }
    if (open_) {
        Reason why;
        if (!moving_ && output_.next(why) != Output::Step::Stay) {
            moving_ = true; // it was lost just now. follow() has to see to that before anything opens it again
            bell_.ring();
        }
        output_.stop();
        output_.close();
    }
    open_ = hushing_ = false;
    return true;
}

// Whether the sound can be mixed for this stream as it is mixed now. How the numbers are stored is the render thread's.
bool Engine::fits(const Format &stream) const
{
    return stream.rate == format_.rate && stream.channels == format_.channels && stream.layout == format_.layout;
}

// The track's frame that is heard next. What the output had been given and never played counts as not heard.
int64_t Engine::place()
{
    const Clock clock = render_.clock();
    if (mixer_.ready() != plan_ || clock.until < mixer_.begins())
        return from_; // nothing of the newest plan has been heard yet
    State now;
    now.track = deck_->id();
    now.frames = deck_->frames();
    now.clock = clock;
    now.segments = mixer_.segments();
    return now.where(clock.until).frame;
}

// Goes along when the stream is over or the sound belongs to another device. False: what is heard has to fade first.
bool Engine::follow()
{
    Reason why;
    if (open_ && !moving_) {
        if (output_.next(why) == Output::Step::Stay)
            return true;
        moving_ = true;
    }
    if (!moving_)
        return true;
    if (!hush())
        return false;
    moving_ = false;
    if (deck_ && !planDue_ && !atEnd_) {
        from_ = place();
        planDue_ = true;
    }
    // Asked once more: that a device is gone may have become known only while the sound faded.
    if (output_.next(why) == Output::Step::Pause) {
        playing_ = false;
        report(Result::Kind::OutputFailed, deck_ ? deck_->id() : 0, std::move(why));
    }
    return true;
}

// The track in the stream's rate and for its speakers.
std::unique_ptr<Voice> Engine::voice()
{
    const uint32_t rate = deck_->format().rate;
    if (rate != format_.rate && !(filter_ && filter_->from == rate && filter_->to == format_.rate))
        filter_ = std::make_shared<const RateFilter>(rate, format_.rate);
    return std::make_unique<Voice>(deck_, format_, rate != format_.rate ? filter_ : nullptr);
}

void Engine::openOutput()
{
    Reason reason = output_.open(deck_->format(), given_);
    if (!reason.failed() && !fits(given_)) {
        // It had said something else before. The sound is mixed once more, for what it says now.
        output_.close();
        if (++surprises_ < kMostSurprises) {
            from_ = place();
            planDue_ = true;
            bell_.ring();
            return;
        }
        reason = { Fault::Device, "The device says something else each time about the sound it takes." };
    }
    surprises_ = 0;
    if (reason.failed()) {
        playing_ = false;
        report(Result::Kind::OutputFailed, deck_->id(), std::move(reason));
        return;
    }
    open_ = true;
    format_ = given_;
    render_.want(Want::Play);
    render_.start(given_, ++stream_);
    output_.start();
}

// What the render thread is to do. While a new track or place is on its way, what is heard goes on; what stands does not
// start again for that while.
Want Engine::wish() const
{
    const bool coming = planDue_ || mixer_.ready() != plan_;
    return playing_ && !(coming && render_.still()) ? Want::Play : Want::Stand;
}

// Compares what is wanted with what is, and takes the next step. Whatever it must wait for rings the bell again.
void Engine::reconcile()
{
    if (hushing_ && !hush())
        return;
    if (!follow())
        return;
    Reason reason;
    if (deck_) {
        const Deck::Stage stage = deck_->stage(reason);
        if (stage == Deck::Stage::Opening) {
            render_.want(wish());
            return;
        }
        if (stage == Deck::Stage::Failed) {
            report(Result::Kind::TrackFailed, deck_->id(), std::move(reason));
            deck_.reset();
            planDue_ = false;
        }
    }
    if (!deck_) {
        if (sounding_ && hush()) {
            render_.clear();
            mixer_.plan({ nullptr, 0, false, true, {} });
            sounding_ = false;
        }
        return;
    }
    if (!planDue_ && !open_ && playing_ && !atEnd_ && !fits(output_.likely(deck_->format()))) {
        from_ = place(); // while it was let go, the output has become another one
        planDue_ = true;
    }
    if (planDue_) {
        const Format stream = output_.likely(deck_->format());
        const bool renew = !sounding_ || stream != format_;
        if (renew) {
            if (!hush())
                return;
            render_.clear();
            format_ = stream;
        }
        const int64_t frames = deck_->frames();
        const int64_t from = std::clamp<int64_t>(from_, 0, frames < 0 ? kNever : frames);
        plan_ = mixer_.plan({ voice(), from, begun_ || from != 0, renew, format_ });
        sounding_ = begun_ = true;
        planDue_ = atEnd_ = false;
    }
    if (!atEnd_ && render_.over() == plan_) {
        atEnd_ = true;
        report(Result::Kind::TrackEnded, deck_->id(), deck_->ending());
    }
    if (!open_) {
        if (playing_ && !atEnd_ && mixer_.ready() == plan_)
            openOutput();
    } else if ((!playing_ || atEnd_) && render_.idle()) {
        hush();
    } else {
        render_.want(wish());
    }
}

// Tracks nobody uses any more end their threads, then go.
void Engine::reap()
{
    std::vector<std::shared_ptr<Deck>> gone;
    std::lock_guard lock(decksMutex_);
    for (std::shared_ptr<Deck> &deck : decks_) {
        if (deck.use_count() > 1)
            continue;
        deck->retire();
        if (deck->gone())
            gone.push_back(std::move(deck));
    }
    std::erase(decks_, nullptr);
}

void Engine::report(Result::Kind kind, uint64_t of, Reason reason)
{
    std::lock_guard lock(mutex_);
    state_.results.push_back({ ++serial_, kind, of, std::move(reason) });
    if (state_.results.size() > kResults)
        state_.results.pop_front();
}

void Engine::publish()
{
    State::Phase phase = State::Phase::Empty;
    Format format;
    int64_t frames = -1;
    Reason reason;
    if (deck_) {
        if (deck_->stage(reason) != Deck::Stage::Open) {
            phase = State::Phase::Opening;
        } else {
            phase = atEnd_ ? State::Phase::Ended : playing_ ? State::Phase::Playing : State::Phase::Paused;
            format = deck_->format();
            frames = deck_->frames();
        }
    }
    std::lock_guard lock(mutex_);
    state_.phase = phase;
    state_.track = deck_ ? deck_->id() : 0;
    state_.format = format;
    state_.frames = frames;
    state_.open = open_;
    state_.given = given_;
    state_.volume = volume_;
    state_.muted = muted_;
}

} // namespace srpss_audio
