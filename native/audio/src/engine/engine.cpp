#include "engine.h"

#include <algorithm>
#include <cmath>
#include <exception>
#include <new>
#include <tuple>
#include <utility>

namespace srpss_audio {

namespace {
constexpr size_t kResults = 64;
constexpr uint32_t kMostSurprises = 4; // openings in a row that gave another format than was said
constexpr size_t kFilters = 4;         // that are kept although nobody uses them now
constexpr double kMostMore = 24.0;     // dB
constexpr double kMostSeconds = 12.0;  // of a fade
constexpr uint32_t kMostTries = 10;    // of a step there is no memory for
constexpr std::chrono::seconds kForgotten { 2 }; // after so long without a shortage they are counted anew

// What a host shows of a state, beside its clock, its segments and its results. Left out is what only counts, and what a
// device says anew each moment.
auto shown(const State &state)
{
    const OutputState &output = state.output;
    return std::tie(state.phase, state.track, state.codec, state.narrow, state.format, state.frames, state.waiting, state.open, state.given,
                    output.device, output.name, output.alone, output.raw, output.effects, output.naming, output.ready, output.trouble.text,
                    output.devices, state.volume, state.known, state.later, state.muted, state.wishes, state.gain, state.equalized, state.highest, state.pregain, state.there,
                    state.staged, state.quieter, state.next, state.ring, state.pure, state.gaps);
}

// The lines somebody has measured of the song, for what is planned from them.
void learn(Song &song, Command &command)
{
    song.night.learn(std::move(command.line));
    song.voice = command.voice.empty() ? nullptr : std::make_shared<const VoiceLine>(std::move(command.voice));
}

std::shared_ptr<Song> songOf(Command &command)
{
    auto song = std::make_shared<Song>(command.track, std::move(command.opener));
    song->measured = song->heeded = command.measured;
    learn(*song, command);
    return song;
}

Loudness filled(Loudness said, const Loudness &measured)
{
    said.fill(measured);
    return said;
}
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

bool State::isNews(const State &before) const
{
    const auto last = [](const State &state) { return state.results.empty() ? 0 : state.results.back().serial; };
    const auto same = [](const Segment &one, const Segment &other) {
        return one.sound == other.sound && one.track == other.track && one.frame == other.frame && one.rate == other.rate;
    };
    return last(*this) != last(before) || before.clock.misleads(clock) || shown(*this) != shown(before)
        || !std::equal(segments.begin(), segments.end(), before.segments.begin(), before.segments.end(), same);
}

Engine::Engine(Output &output, std::chrono::milliseconds patience)
    : output_(output), patience_(patience), render_(output, mixerBell_, bell_), mixer_(render_, mixerBell_, bell_)
{
    state_.results.reserve(kResults + 1); // so that an answer needs no memory
    volume_ = output.firstVolume();
    render_.first(volume_);
    state_.output = output.state();
    state_.volume = state_.output.device.empty() ? 0.0 : volume_;
    thread_ = std::thread([this] { run(); });
}

Engine::~Engine()
{
    quit_.store(true);
    bell_.ring();
    thread_.join();
    for (const std::shared_ptr<Deck> &deck : decks_)
        deck->retire(); // all at once, so that nobody waits for one after the other
    if (open_ && patience_.count() > 0) { // what is heard ends as at a pause, and not in the middle of a wave
        render_.want(Want::Halt);
        const auto until = std::chrono::steady_clock::now() + patience_;
        while (!render_.parked() && std::chrono::steady_clock::now() < until)
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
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
        // Once somebody tells the devices apart, a volume that names none is for the one its speaker hears: the one the state
        // shows. Where nobody does there is one volume, wherever the sound goes, and no device gets a row by it.
        if (command.kind == Command::Kind::Devices || (command.kind == Command::Kind::Volume && !command.device.empty()))
            apart_ = true;
        else if (command.kind == Command::Kind::Volume && apart_)
            command.device = state_.output.device.empty() ? ears_ : state_.output.device;
        commands_.push_back(std::move(command));
        atOnce(commands_.back());
    }
    bell_.ring();
}

// What must not wait for whatever the control thread is at: a device that is asked something, or a file. The same command
// goes through the queue as well, and that is what brings the state and the answer.
void Engine::atOnce(const Command &command)
{
    if (command.number <= sent_)
        return; // carryOut() will refuse it
    sent_ = command.number;
    if (command.kind == Command::Kind::Volume) {
        if (!isVolume(command.level))
            return;
        // A hand that turns down the loudspeakers while the headphones are in use never changes those. But if the sound has just
        // gone to a device nobody knows, and nobody is told of that yet, whoever turns down the one before it means what is heard.
        const bool isHere = command.device.empty() || command.device == ears_;
        if (isHere || (isStranger_ && command.device == state_.output.device && command.level < render_.volume())) {
            render_.volume(command.level);
            spoken_ = command.number;
            isStranger_ = isStranger_ && !isHere;
        }
    } else if (command.kind == Command::Kind::Devices) {
        tableDue_ = command.number;
    } else if (command.kind == Command::Kind::Mute) {
        muteSaid_ = command.number;
        if (command.on || !tableDue_) // else the sound would come back at the level from before that table
            render_.mute(command.on);
    } else if (command.kind == Command::Kind::Pause || command.kind == Command::Kind::Play)
        render_.pause(command.kind == Command::Kind::Pause);
}

State Engine::state()
{
    std::lock_guard lock(toldMutex_);
    if (isSet_)
        event_.clear(); // first: what changes from here on sets it again
    isSet_ = false;
    try {
        told_ = newest();
        told_.news = news_;
        return told_;
    } catch (...) { // whoever has asked knows nothing new, and is to ask again
        isSet_ = true;
        event_.set();
        throw;
    }
}

// Whether whoever asks now would hear something new. Without the memory to find out they had better ask.
bool Engine::hasNews()
{
    try {
        return newest().isNews(told_);
    } catch (const std::exception &) {
        return true;
    }
}

// Sets the event if there is news.
void Engine::tell()
{
    std::lock_guard lock(toldMutex_);
    if (isSet_ || !hasNews())
        return;
    isSet_ = true;
    ++news_;
    event_.set();
}

State Engine::newest()
{
    State state;
    {
        std::lock_guard lock(mutex_);
        state = state_;
    }
    state.clock = render_.clock().kept();
    state.segments = mixer_.segments();
    state.stalls = mixer_.stalls();
    state.stalled = mixer_.stalled();
    state.late = render_.late();
    state.pure = render_.pure();
    state.refused = mixer_.refused();
    state.limited = mixer_.limited();
    state.breaches = watch::breaches.load();
    // What the output says is newer than the rest. Of another device it is told only together with that one's volume (publish).
    if (OutputState now = output_.state(); now.device == state.output.device)
        state.output = std::move(now);
    state.wakes = bell_.wakes() + mixerBell_.wakes() + render_.wakes();
    std::lock_guard lock(decksMutex_);
    for (const auto &deck : decks_) {
        state.wakes += deck->wakes();
        if (deck->song()->id() == state.track)
            state.gaps = deck->song()->gaps();
    }
    return state;
}

bool Engine::settled(bool decoders, bool control)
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
    if ((control && !bell_.quiet()) || !mixerBell_.quiet() || !render_.quiet())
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
    watch::role = watch::Role::Control;
    for (uint32_t heard = bell_.now();; heard = bell_.wait(heard)) {
        while (!quit_.load() && !pass())
            std::this_thread::sleep_for(std::chrono::milliseconds(1 << (tries_ - 1)));
        if (quit_.load())
            break;
    }
    output_.listen(nullptr);
}

// Does everything there is to do now. A step there is no memory for is given up where it is, and all of them are made so that
// the next one can begin there. False: it is to be tried once more after a moment.
bool Engine::pass()
{
    bool done = true, isSeen = false;
    const auto attempt = [&done](const auto &step) {
        try {
            step();
        } catch (const std::exception &) {
            done = false;
        }
    };
    attempt([this] { arrive(mixer_.heard()); }); // first, because the user speaks of the track that is heard
    obey();
    attempt([this, &isSeen] {
        if (!listens_) {
            output_.listen(&bell_);
            listens_ = true;
        }
        look();
        reconcile();
        look(); // it may have become another one just now
        if (deck_ && deck_->stage() == Deck::Stage::Open)
            gain_ = gainFor(*deck_, mapOf(*deck_));
        seen_ = output_.state();
        isSeen = true;
    });
    if (!done && !mayTry()) {
        lack();
        done = true;
    }
    reap();
    publish(isSeen);
    tell();
    return done;
}

// A shortage is mostly over in a moment. So there are ten tries, each after twice the wait of the last one: a second in all.
bool Engine::mayTry()
{
    const auto now = std::chrono::steady_clock::now();
    if (now - lacked_ > kForgotten)
        tries_ = 0;
    lacked_ = now;
    if (tries_ == kMostTries)
        return false;
    ++tries_;
    return true;
}

// There is no memory for the next step. What is heard goes on if it can do without it. If not, the music pauses and says why.
void Engine::lack()
{
    const bool goesOn = open_ && !planDue_ && !moving_ && render_.over() != plan_;
    if (!playing_ || !deck_ || atEnd_ || goesOn)
        return;
    playing_ = false;
    if (open_ && !hushing_)
        render_.want(Want::Stand);
    report(Result::Kind::OutputFailed, deck_->song()->id(), noMemory(Fault::Device));
}

// Every command gets its answer, once. One there was no memory for has changed nothing.
void Engine::obey()
{
    std::vector<Command> commands;
    {
        std::lock_guard lock(mutex_);
        commands.swap(commands_);
    }
    for (Command &command : commands) {
        Reason reason;
        try {
            reason = carryOut(command);
        } catch (const std::exception &) {
            reason = noMemory(Fault::Device);
        }
        if (command.kind == Command::Kind::Devices) {
            std::lock_guard lock(mutex_);
            if (tableDue_ == command.number)
                tableDue_ = 0;
        }
        report(reason.failed() ? Result::Kind::Refused : Result::Kind::Done, command.number, std::move(reason));
    }
}

// Gives why it is refused, if it is. What may need memory comes first and what cannot fail behind it.
Reason Engine::carryOut(Command &command)
{
    using Kind = Command::Kind;
    if (command.number <= last_)
        return unsupported("This command is older than one already carried out.");
    last_ = command.number;
    command.frame = std::clamp<int64_t>(command.frame, 0, kFarthest);
    if (command.kind == Kind::Volume || command.kind == Kind::Mute) {
        if (command.kind == Kind::Volume && !isVolume(command.level))
            return unsupported("A volume lies between 0 and 1.");
        if (command.kind == Kind::Mute) {
            muted_ = command.on;
            std::lock_guard lock(mutex_);
            if (muteSaid_ == command.number) // the sound follows it already, unless it waited for a table
                render_.mute(command.on);
            return {};
        }
        {
            // First, because the sound follows it already if it is for the device in use, and the state says what is heard even if
            // there is no memory for the row. Of several only the newest counts, and adopt() has counted one from before it.
            std::lock_guard lock(mutex_);
            if (spoken_ == command.number) {
                volume_ = command.level;
                isSaid_ = true;
            }
        }
        if (!command.device.empty()) {
            auto table = std::make_shared<DeviceTable>(*table_);
            table->turn(command.device, command.level, ears_);
            table_ = std::move(table);
        }
    } else if (command.kind == Kind::Output) {
        return output_.route(command.device);
    } else if (command.kind == Kind::Devices) {
        return admit(command);
    } else if (command.kind == Kind::Ring) {
        return share(command.on);
    } else if (command.kind == Kind::Sound) {
        const Wishes &wishes = command.wishes;
        if (!(std::abs(wishes.more) <= kMostMore && wishes.seconds >= 0.0 && wishes.seconds <= kMostSeconds))
            return unsupported("A gain is at most 24 dB, and a fade 12 seconds.");
        Curve drawn;
        const bool redraws = wishes.equalizer != wishes_.equalizer;
        if (Reason reason = redraws ? drawn.draw(wishes.equalizer) : Reason {}; reason.failed())
            return reason;
        Wishes told = wishes;
        if (redraws) {
            curve_ = std::move(drawn);
            equalizer_.reset();
        }
        wishes_ = std::move(command.wishes);
        std::lock_guard lock(mutex_);
        state_.wishes = std::move(told);
    } else if (command.kind == Kind::Track) {
        std::deque<Following> named;
        const bool isNew = bool(command.opener);
        if (isNew)
            named.push_back({ songOf(command) });
        std::deque<Following> &row = isNew ? named : following_;
        const auto wanted = std::find_if(row.begin(), row.end(), [&command](const Following &next) {
            return next.song->id() == command.track && next.part == 0;
        });
        if (wanted == row.end())
            return unsupported("There is no such track.");
        if (!wanted->deck)
            wanted->deck = load(wanted->song, wanted->part);
        row.erase(row.begin(), wanted);
        if (isNew)
            following_.swap(named);
        goOn();
        from_ = command.frame;
    } else if (!deck_ && command.kind != Kind::Pause) { // a pause holds for whatever comes next
        return unsupported("There is no track.");
    } else if (command.kind == Kind::Next) {
        return follows(command);
    } else if (command.kind == Kind::Seek) {
        if (command.track && command.track != deck_->song()->id())
            return unsupported("That track is not the one that is heard.");
        from_ = command.frame;
        planDue_ = true;
    } else if (command.kind == Kind::Measured) {
        std::shared_ptr<Song> song = deck_->song()->id() == command.track ? deck_->song() : nullptr;
        for (const Following &next : following_)
            if (next.song->id() == command.track)
                song = next.song;
        if (!song)
            return unsupported("There is no such track.");
        song->measured = command.measured;
        learn(*song, command);
        if (!song->begun)
            song->heeded = command.measured;
    } else if (command.kind == Kind::Stop) {
        deck_.reset();
        following_.clear();
        playing_ = planDue_ = false;
    } else {
        playing_ = command.kind == Kind::Play;
    }
    return {};
}

// The sound belongs to this device now: how loud it is there and how late. That stands before its stream's first frame. One that
// nobody has said anything of is never louder than what was heard before it, nor than the table allows such a one. Whatever was
// said up to this moment counts, carried out or not.
void Engine::adopt(const std::string &device)
{
    if (device.empty() || device == ears_)
        return;
    std::string name = device; // before anything is changed: there may be no memory for it
    const DeviceRow *const row = table_->find(device);
    std::lock_guard lock(mutex_);
    const double heard = render_.volume(), most = isTold_ ? table_->other.volume : heard;
    const bool isSaid = isSaid_ || spoken_ > last_;
    double level = row ? row->volume : isSaid ? std::min(heard, most) : most;
    isSaid_ = isSaid || row || isTold_;
    ears_.swap(name);
    spoken_ = 0; // that was for the device before
    isStranger_ = !row;
    uint64_t newest = last_; // one that does not rise above it will be refused
    for (const Command &one : commands_) {
        if (one.number <= newest)
            continue;
        newest = one.number;
        if (one.kind != Command::Kind::Volume || one.device != ears_ || !isVolume(one.level))
            continue;
        level = one.level;
        spoken_ = one.number;
        isSaid_ = true;
        isStranger_ = false;
    }
    volume_ = level;
    render_.volume(level);
    render_.later(int64_t(table_->of(ears_).later) * 1000000);
}

// What the output says of the devices, and how loud it is where the sound would go now: nobody is told of one device with the
// volume of another.
void Engine::look()
{
    output_.look();
    if (!open_)
        adopt(output_.device());
}

// A new table. The device in use takes from it what is another number than before, and nothing of what was said since.
Reason Engine::admit(Command &command)
{
    if (!command.table)
        return unsupported("There is no table of devices.");
    if (Reason reason = refusal(*command.table); reason.failed())
        return reason;
    output_.devices(command.table);
    const std::shared_ptr<const DeviceTable> before = std::exchange(table_, std::move(command.table));
    const bool isFirst = !std::exchange(isTold_, true);
    if (ears_.empty())
        return {};
    const DeviceRow *const was = before->find(ears_), *const is = table_->find(ears_);
    double level = volume_;
    if (is && (!was || was->volume != is->volume))
        level = is->volume;
    else if (!is && isFirst)
        level = isSaid_ ? std::min(volume_, table_->other.volume) : table_->other.volume;
    isSaid_ = true;
    std::lock_guard lock(mutex_);
    isStranger_ = isStranger_ && !is;
    if (level != volume_) {
        volume_ = level;
        if (spoken_ <= last_) // else the sound follows a newer word for this device already
            render_.volume(level);
    }
    render_.later(int64_t(table_->of(ears_).later) * 1000000);
    return {};
}

// Another track behind the one the command names, or none.
Reason Engine::follows(Command &command)
{
    size_t kept = 0; // of those that follow now
    bool isThere = command.after == deck_->song()->id();
    if (isThere && atEnd_)
        return unsupported("The track it follows is over.");
    for (size_t i = 0; i < following_.size(); ++i)
        if (following_[i].song->id() == command.after) // its further parts, too
            isThere = true, kept = i + 1;
    if (!isThere)
        return unsupported("The track it follows is not there any more.");
    if (command.opener) {
        bool taken = command.track == 0 || command.track == deck_->song()->id();
        for (size_t i = 0; i < kept; ++i)
            taken = taken || following_[i].song->id() == command.track;
        if (taken)
            return unsupported("A track that follows needs a number of its own.");
    }
    const size_t were = following_.size();
    if (command.opener)
        following_.push_back({ songOf(command), 0, command.on });
    following_.erase(following_.begin() + ptrdiff_t(kept), following_.begin() + ptrdiff_t(were));
    return {};
}

std::shared_ptr<Deck> Engine::load(const std::shared_ptr<Song> &song, uint64_t part)
{
    {
        std::lock_guard lock(decksMutex_);
        decks_.reserve(decks_.size() + 1); // first: a deck that had no place here would have to be waited for
    }
    auto deck = std::make_shared<Deck>(song, part, mixerBell_, bell_);
    std::lock_guard lock(decksMutex_);
    decks_.push_back(deck);
    return deck;
}

// Loads what follows, if anything does. Before anything is told or given up: there may be no memory for it.
void Engine::prepare()
{
    if (!following_.empty() && !following_.front().deck)
        following_.front().deck = load(following_.front().song, following_.front().part);
}

// Turns to the track or the part that follows, if there is one, and begins it anew.
void Engine::goOn()
{
    prepare();
    deck_.reset();
    gain_ = {};
    planDue_ = atEnd_ = false;
    from_ = 0;
    if (following_.empty())
        return;
    from_ = following_.front().song->toSong(following_.front().part, 0);
    deck_ = std::move(following_.front().deck);
    following_.pop_front();
    planDue_ = true;
}

// The wanted place may lie in another part of the song than the deck's. True: so it is, and the deck is that one's now.
bool Engine::turn()
{
    const std::shared_ptr<Song> song = deck_->song();
    const uint64_t part = song->partAt(from_);
    if (part == deck_->part())
        return false;
    while (!following_.empty() && following_.front().song == song && following_.front().part < part)
        following_.pop_front();
    std::shared_ptr<Deck> there;
    if (!following_.empty() && following_.front().song == song && following_.front().part == part) {
        there = std::move(following_.front().deck);
        following_.pop_front();
    }
    deck_ = there ? std::move(there) : load(song, part);
    return true;
}

// Puts the song's next part behind the deck that stands before place `at` of what follows, once it is known that there is
// one. Those that are no parts any more go.
void Engine::extend(size_t at, const Deck &before)
{
    const uint64_t part = before.song()->after(before.part());
    const auto here = [&] { return at < following_.size() && following_[at].song == before.song() ? following_[at].part : 0; };
    while (here() && (!part || here() < part))
        following_.erase(following_.begin() + ptrdiff_t(at));
    if (part && here() != part)
        following_.insert(following_.begin() + ptrdiff_t(at), Following { before.song(), part, true });
}

// The deck is over. That is the song's end unless a further part of it follows.
void Engine::end()
{
    if (!following_.empty() && following_.front().song == deck_->song()) {
        deck_->song()->note(deck_->ending());
        return;
    }
    Reason reason = deck_->song()->trouble();
    report(Result::Kind::TrackEnded, deck_->song()->id(), reason.failed() ? std::move(reason) : deck_->ending());
}

// The mixer has gone on by itself: from here on this deck is the one that is heard.
void Engine::arrive(uint64_t heard)
{
    const auto isIt = [heard](const Following &next) { return next.deck && next.deck->serial() == heard; };
    if (!deck_ || planDue_ || std::none_of(following_.begin(), following_.end(), isIt))
        return;
    for (bool there = false; !there; following_.pop_front()) {
        there = isIt(following_.front());
        if (!following_.front().deck)
            continue;
        end();
        deck_ = std::move(following_.front().deck);
        from_ = deck_->song()->toSong(deck_->part(), 0);
    }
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

// The song's frame that is heard next. What the output had been given and never played counts as not heard.
int64_t Engine::place()
{
    const Clock clock = render_.clock();
    const int64_t last = std::min(clock.until, render_.position()); // it still plays, or it stands
    if (mixer_.ready() != plan_ || last < mixer_.begins())
        return from_; // nothing of the newest plan has been heard yet
    State now;
    now.clock = clock;
    now.segments = mixer_.segments();
    const Segment heard = now.where(last);
    arrive(heard.deck);
    if (heard.track != deck_->song()->id())
        return 0; // the last moment of the track before it. That one is told to be over
    const int64_t frames = deck_->song()->frames();
    return frames < 0 ? heard.frame : std::min(heard.frame, frames);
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
    if (deck_ && !planDue_ && !atEnd_) {
        from_ = place();
        planDue_ = true;
    }
    // Asked once more: that a device is gone may have become known only while the sound faded.
    if (output_.next(why) == Output::Step::Pause) {
        playing_ = false;
        report(Result::Kind::OutputFailed, deck_ ? deck_->song()->id() : 0, std::move(why));
    }
    moving_ = false;
    return true;
}

// The Visualizers' memory: made when it is wanted, and made anew, with another name, for a stream it is too small for.
Reason Engine::share(bool on)
{
    Reason why;
    std::shared_ptr<Ring> wanted;
    if (on)
        wanted = ring_ && ring_->holds(format_) ? ring_ : Ring::make(format_, why);
    std::string name = wanted ? wanted->name() : std::string();
    ring_ = std::move(wanted);
    mixer_.ring(ring_);
    std::lock_guard lock(mutex_);
    state_.ring = std::move(name);
    return why;
}

SpeakerMap Engine::mapOf(const Deck &deck) const { return { deck.format(), format_, speakersOf(room(), format_) }; }

// What the ear gets of a track.
Gain Engine::gainFor(const Deck &deck, const SpeakerMap &map) const
{
    const Loudness said = filled(deck.loudness(), deck.song()->heeded);
    return gainOf(said, wishes_.leveling, wishes_.more, map.quieter(), map.toPair() ? said.mixture : 0.0);
}

// A track in the stream's rate, for its speakers and at the wished level.
Cue Engine::cue(const std::shared_ptr<Deck> &deck, bool together)
{
    const uint32_t rate = deck->format().rate;
    std::shared_ptr<const RateFilter> filter;
    if (rate != format_.rate) {
        for (const auto &known : filters_)
            if (known->from == rate && known->to == format_.rate)
                filter = known;
        if (!filter) {
            if (filters_.size() >= kFilters)
                std::erase_if(filters_, [](const auto &known) { return known.use_count() == 1; });
            filter = filters_.emplace_back(std::make_shared<const RateFilter>(rate, format_.rate));
        }
    }
    const SpeakerMap map = mapOf(*deck);
    Cue cue { deck, std::move(filter), map, gainFor(*deck, map).level, together ? Join {} : Join { wishes_.join, wishes_.seconds } };
    // The Visualizers get the whole song at -18 LUFS, and one that nobody knows as the ear does. Whatever the listener wishes
    // for, and however little room there is: their numbers may pass full scale. But a song that is nearly silent stays soft.
    cue.seen.level = cue.level;
    const Loudness said = filled(deck->loudness(), deck->song()->measured);
    if (said.own().source != Loudness::Source::None)
        cue.seen = { std::pow(10.0, std::min(said.own().gain, kMostRaised) / 20.0) * map.quieter(), float(-18.0 - said.own().gain) };
    cue.goesOn = together;
    const uint32_t ofSong = deck->song()->format().rate;
    cue.since = ofSong > 0 ? double(deck->song()->toSong(deck->part(), 0)) / ofSong : 0.0;
    cue.lifts = wishes_.voice;
    cue.softer = std::pow(10.0, -Lift::kQuieter / 20.0);
    cue.begun = deck->song()->begun;
    if (wishes_.voice) {
        cue.voice = deck->song()->voice;
    }
    if (wishes_.night)
        cue.night = nightFor(*deck, cue, said);
    return cue;
}

// Night Mode's plan for the song. It leaves the songs of an album as unlike as they are, unless every song is to be equally
// loud.
std::shared_ptr<const NightPlan> Engine::nightFor(const Deck &deck, const Cue &cue, const Loudness &said) const
{
    const auto known = [](const Loudness::Level &level) {
        return level.source != Loudness::Source::None ? std::optional(-18.0 - level.gain) : std::nullopt;
    };
    const auto decibels = [](double level) { return 20.0 * std::log10(level); };
    NightSong::Wish wish { known(said.own()), wishes_.leveling != Leveling::Track ? known(said.album) : std::nullopt };
    const double peak = said.own().peak;
    if (peak > 0.0)
        wish.peak = decibels(peak);
    // Channels that are mixed for fewer speakers come higher than each of them, at most as much as is taken from them before.
    const double most = cue.map.quieter();
    const bool isKnown = cue.map.toPair() && peak > 0.0 && said.mixture > 0.0;
    wish.raised = decibels(cue.gain() * (isKnown ? std::clamp(said.mixture / peak, 1.0, most) : most));
    return deck.song()->night.plan(wish);
}

// The curve's and the room's filters for the stream, and the voice's lift. None: the sound does not go through anything there.
Treatment Engine::treatment()
{
    if (curve_.flat())
        equalizer_.reset();
    else if (!equalizer_ || equalizer_->rate != format_.rate)
        equalizer_ = std::make_shared<const Equalizer>(curve_, format_.rate);
    if (!staging_ || staging_->room != room() || !fits(staging_->stream))
        staging_ = std::make_shared<const Staging>(room(), format_);
    if (!wishes_.voice)
        lift_.reset();
    else if (!lift_ || !fits(lift_->stream))
        lift_ = std::make_shared<const Lift>(format_);
    return { equalizer_, staging_->nothing() ? nullptr : staging_, exact(), lift_ };
}

// The track that is heard and those behind it that are there and can use the same stream. The next one is opened when it
// is time. A song stays in the stream it has begun with, whatever its parts are.
std::vector<Cue> Engine::row()
{
    std::vector<Cue> cues { cue(deck_, false) };
    for (size_t i = 0;;) {
        extend(i, *cues.back().deck);
        if (i == following_.size())
            break;
        Following &next = following_[i];
        if (!next.deck) {
            if (!mixer_.low() || cues != row_) // what is low is the row it knows
                break;
            next.deck = load(next.song, next.part);
        }
        if (next.deck->stage() == Deck::Stage::Failed) {
            if (next.part)
                next.song->lose(next.part, next.deck->ending());
            else
                report(Result::Kind::TrackFailed, next.song->id(), next.deck->ending());
            following_.erase(following_.begin() + ptrdiff_t(i));
            continue;
        }
        if (!next.deck->ready() || (next.part == 0 && output_.likely(next.deck->format()).format != format_))
            break;
        cues.push_back(cue(next.deck, next.together));
        ++i;
    }
    return cues;
}

void Engine::openOutput()
{
    try {
        Planned given;
        Reason reason = output_.open(deck_->format(), given);
        if (!reason.failed())
            given_ = given.format;
        if (!reason.failed() && (!fits(given_) || given.device != device_)) {
            // It had said something else before, or is another one by now. The sound is mixed once more, for what it says now and
            // for the speakers that stand there.
            output_.close();
            if (surprises_ + 1 < kMostSurprises) {
                from_ = place();
                planDue_ = true;
                ++surprises_;
                bell_.ring();
                return;
            }
            reason = { Fault::Device, "The device says something else each time about the sound it takes." };
        }
        surprises_ = 0;
        if (reason.failed()) {
            playing_ = false;
            report(Result::Kind::OutputFailed, deck_->song()->id(), std::move(reason));
            return;
        }
        adopt(given.device);
        render_.want(Want::Play);
        render_.start(given_, ++stream_);
    } catch (...) { // no stream stays open that nobody feeds
        output_.close();
        throw;
    }
    open_ = true;
    format_ = given_;
    output_.start();
}

// Whether a stream opened now would be another one than the sound is mixed for.
bool Engine::isElsewhere()
{
    const Planned now = output_.likely(deck_->format());
    return now.device != device_ || !fits(now.format);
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
    if (deck_ && sounding_ && !planDue_ && !atEnd_ && mixer_.lacked() == plan_) { // nothing more comes of this plan
        from_ = place();
        planDue_ = true;
        throw std::bad_alloc(); // the mixer's, and it counts as one of this thread's own
    }
    while (deck_) {
        const Deck::Stage stage = deck_->stage();
        if (stage == Deck::Stage::Open) {
            // The way to a place may be what shows that the song changes before it. The deck then stands at its own end.
            planDue_ = planDue_ || deck_->song()->partAt(from_) > deck_->part();
            if (!planDue_ || !turn())
                break;
        } else if (stage == Deck::Stage::Opening) {
            render_.want(wish());
            return;
        } else if (const std::shared_ptr<Song> song = deck_->song(); deck_->part()) { // so it ends before that
            song->lose(deck_->part(), deck_->ending());
            deck_ = load(song, song->partAt(from_));
            planDue_ = true;
        } else {
            prepare();
            report(Result::Kind::TrackFailed, song->id(), deck_->ending());
            goOn();
        }
    }
    if (!deck_) {
        if (sounding_ && hush()) {
            render_.clear();
            row_.clear();
            mixer_.plan({ {}, {}, 0, true, {} });
            sounding_ = false;
        }
        return;
    }
    // While it was let go, the output has become another one, or the sound is to go to another device. And what is mixed for a
    // device of our own is not for one that others use as well: a plan of its own, because a change would fade over from it where it
    // is heard already.
    if (!planDue_ && !open_ && !atEnd_ && (exact() != through_.exact || output_.device() != device_ || (playing_ && isElsewhere()))) {
        from_ = place();
        planDue_ = true;
        if (turn()) {
            bell_.ring();
            return;
        }
    }
    if (planDue_) {
        Planned stream = output_.likely(deck_->format());
        const bool renew = renews_ || !sounding_ || stream.format != format_;
        if (renew) {
            if (!hush())
                return;
            renews_ = true; // until the mixer has been told: format_ will not show it any more
            render_.clear();
            format_ = stream.format;
            if (ring_)
                share(true);
        }
        device_ = std::move(stream.device);
        const int64_t frames = deck_->frames();
        const int64_t from = std::clamp<int64_t>(deck_->song()->toPart(deck_->part(), from_), 0, frames < 0 ? kNever : frames);
        row_ = row();
        through_ = treatment();
        plan_ = mixer_.plan({ row_, through_, from, renew, format_ });
        sounding_ = true;
        planDue_ = atEnd_ = renews_ = false;
    } else if (!atEnd_ && render_.over() == plan_) {
        arrive(render_.last());
        extend(0, *deck_);
        prepare();
        end();
        if (!following_.empty()) { // it could not be joined: it was too late, or needs another stream
            goOn();
            bell_.ring();
            return;
        }
        atEnd_ = true;
    } else if (!atEnd_) {
        std::vector<Cue> now = row();
        Treatment through = treatment();
        if (now != row_ || through != through_) {
            mixer_.change(now, through); // first: else a change that is not told would not be seen again
            row_ = std::move(now);
            through_ = std::move(through);
        }
    }
    if (!open_) {
        if (playing_ && !atEnd_ && mixer_.ready() == plan_)
            openOutput();
    } else if ((!playing_ || atEnd_) && render_.idle()) {
        hush();
    } else {
        render_.want(wish());
    }
    if (open_ && playing_ && mixer_.ready() == plan_)
        deck_->song()->begun = true;
}

// Tracks nobody uses any more end their threads, then go. It needs no memory: it brings some.
void Engine::reap()
{
    for (size_t i = 0; i < decks_.size();) {
        if (decks_[i].use_count() == 1)
            decks_[i]->retire();
        if (decks_[i].use_count() > 1 || !decks_[i]->gone()) {
            ++i;
            continue;
        }
        std::shared_ptr<Deck> gone; // it ends when nobody waits for the lock
        std::lock_guard lock(decksMutex_);
        gone = std::move(decks_[i]);
        decks_.erase(decks_.begin() + ptrdiff_t(i));
    }
}

// Needs no memory, and neither does publish(): both also tell of a shortage.
void Engine::report(Result::Kind kind, uint64_t of, Reason reason)
{
    std::lock_guard lock(mutex_);
    state_.results.push_back({ ++serial_, kind, of, std::move(reason) });
    if (state_.results.size() > kResults)
        state_.results.erase(state_.results.begin());
}

// Nobody is told of one device with the volume of another, nor of a volume where there is no device. `isSeen`: what the output
// says was asked in this pass. If there was no memory for that, the device from before stays, with what was its own.
void Engine::publish(bool isSeen)
{
    State::Phase phase = State::Phase::Empty;
    CodecId codec = CodecId::Pcm;
    bool narrow = false;
    Format format;
    int64_t frames = -1;
    const bool isOpen = deck_ && deck_->stage() == Deck::Stage::Open;
    if (deck_) {
        format = deck_->song()->format();
        if (format.rate == 0) {
            phase = State::Phase::Opening;
        } else {
            phase = atEnd_ ? State::Phase::Ended : playing_ ? State::Phase::Playing : State::Phase::Paused;
            codec = deck_->song()->codec();
            narrow = deck_->song()->narrow();
            frames = deck_->song()->frames();
        }
    }
    const auto next = std::find_if(following_.begin(), following_.end(), [](const Following &one) { return one.part == 0; });
    std::lock_guard lock(mutex_);
    state_.phase = phase;
    state_.track = deck_ ? deck_->song()->id() : 0;
    state_.codec = codec;
    state_.narrow = narrow;
    state_.format = format;
    state_.frames = frames;
    state_.waiting = deck_ && deck_->tries();
    state_.open = open_;
    state_.given = given_;
    if (isSeen)
        std::swap(state_.output, seen_);
    if (const std::string &device = state_.output.device; device.empty()) {
        state_.volume = 0.0;
        state_.known = false;
        state_.later = 0;
    } else if (device == ears_) {
        state_.volume = volume_;
        state_.known = table_->find(ears_) != nullptr;
        state_.later = table_->of(ears_).later;
    }
    state_.muted = muted_;
    state_.equalized = !curve_.flat();
    state_.highest = curve_.highest();
    state_.pregain = curve_.pregain();
    state_.there = format_.rate ? speakersOf(room(), format_) : 0;
    state_.staged = through_.staging != nullptr;
    state_.quieter = through_.staging ? 20.0 * std::log10(through_.staging->quieter()) : 0.0;
    if (isOpen || phase == State::Phase::Empty || phase == State::Phase::Opening) // else the part that is heard is only on its way
        state_.gain = isOpen ? gain_ : Gain {};
    state_.next = next == following_.end() ? 0 : next->song->id();
}

} // namespace srpss_audio
