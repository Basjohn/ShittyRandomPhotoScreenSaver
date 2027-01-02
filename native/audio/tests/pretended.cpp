#include "pretended.h"

using namespace srpss_audio;

namespace test {

// Behaves as Windows' streams do. Shared, it holds four hundredths of a second and is fed whenever there is room; alone, it
// takes one block after the other and holds two.
class PretendedStream final : public Stream {
public:
    PretendedStream(std::shared_ptr<World> world, std::string id, const Setup &setup)
        : world_(std::move(world)), id_(std::move(id)), setup_(setup), period_(setup.format.rate / 100),
          frame_(setup.format.channels * (setup.packed ? 3 : sampleBytes(setup.format.type))), named_(world_->units.at(id_).named)
    {
        queue_.reserve(size_t(holds()) * frame_); // the render thread may not take memory
        world_->stream_ = this;
    }
    ~PretendedStream() override
    {
        std::lock_guard lock(world_->mutex_);
        world_->stream_ = nullptr;
    }

    bool named() const override { return named_; }
    uint32_t block() const override { return setup_.alone ? period_ : 4 * period_; }
    uint32_t holds() const override { return setup_.alone ? 2 * period_ : 4 * period_; }

    Answer room(uint32_t &frames) override
    {
        std::lock_guard lock(world_->mutex_);
        frames = free();
        return over_;
    }
    Answer write(const void *frames, uint32_t count) override
    {
        std::lock_guard lock(world_->mutex_);
        if (over_ != Answer::Done)
            return over_;
        if (count > free() || (setup_.alone && count != block()))
            world_->wrong_ = "wrote " + std::to_string(count) + " frames where " + std::to_string(free()) + " had room";
        else
            queue_.insert(queue_.end(), static_cast<const uint8_t *>(frames), static_cast<const uint8_t *>(frames) + count * frame_);
        return Answer::Done;
    }
    Answer start() override
    {
        std::lock_guard lock(world_->mutex_);
        if (free() != 0)
            world_->wrong_ = "started before it was full";
        running_ = true;
        return over_;
    }
    void stop() override
    {
        std::lock_guard lock(world_->mutex_);
        running_ = false;
    }
    Answer wait(uint32_t ms) override
    {
        std::unique_lock lock(world_->mutex_);
        if (world_->entered_ != 1)
            world_->wrong_ = "fed by a thread that has not said so";
        until_ = world_->time_ + int64_t(ms) * 1000000;
        waiting_ = true;
        world_->changed_.wait(lock, [this] { return pending(); });
        waiting_ = false;
        if (over_ != Answer::Done)
            return over_;
        if (woken_) {
            woken_ = false;
            return Answer::Woken;
        }
        if (rung_) {
            rung_ = false;
            return Answer::Done;
        }
        return Answer::Late;
    }
    void wake() override
    {
        std::lock_guard lock(world_->mutex_);
        woken_ = true;
        world_->changed_.notify_all();
    }
    Answer heard(Heard &last) override
    {
        std::lock_guard lock(world_->mutex_);
        const Unit &unit = world_->units.at(id_);
        if (unit.silent)
            return Answer::Failed;
        if (double(world_->time_ - said_) * 1e-9 < unit.rare)
            return Answer::Late;
        said_ = unit.place > 0 ? world_->time_ : 0;
        last = { unit.place + std::llround((2.0 * random_.unit() - 1.0) * unit.jitter * setup_.format.rate), world_->time_ };
        return over_;
    }

    // The test's side, under the world's lock.
    bool pending() const { return over_ != Answer::Done || woken_ || rung_ || world_->time_ >= until_; }
    bool calm() const { return waiting_ && !pending(); }
    const std::string &id() const { return id_; }
    const Bytes &queue() const { return queue_; }
    void end(Answer why = Answer::Changed) { over_ = why; }
    int64_t pass(Unit &unit) // the nanoseconds that go by
    {
        if (!running_ || unit.stalled)
            return 10000000;
        const size_t wanted = size_t(period_) * frame_, there = std::min(wanted, queue_.size());
        unit.played.insert(unit.played.end(), queue_.begin(), queue_.begin() + ptrdiff_t(there));
        unit.played.resize(unit.played.size() + wanted - there);
        queue_.erase(queue_.begin(), queue_.begin() + ptrdiff_t(there));
        unit.dry += int64_t((wanted - there) / frame_);
        taken_ += int64_t(there / frame_);
        unit.place = std::max<int64_t>(taken_ - unit.latency, 0);
        if (unit.asleep > 0)
            --unit.asleep;
        else
            rung_ = true;
        return std::llround(1e7 / (1.0 + unit.fast));
    }

private:
    uint32_t free() const
    {
        const auto held = uint32_t(queue_.size() / frame_);
        if (setup_.alone)
            return held <= holds() - block() ? block() : 0;
        return holds() - held;
    }

    const std::shared_ptr<World> world_;
    const std::string id_;
    const Setup setup_;
    const uint32_t period_;
    const size_t frame_;
    const bool named_;
    Bytes queue_;
    Random random_ { 77 };
    Answer over_ = Answer::Done;
    int64_t until_ = 0, taken_ = 0, said_ = 0;
    bool running_ = false, waiting_ = false, woken_ = false, rung_ = false;
};

class PretendedDevices final : public Devices {
public:
    explicit PretendedDevices(std::shared_ptr<World> world) : world_(std::move(world)) { }

    bool needsConsent() const override { return world_->real; }
    Answer list(std::vector<Endpoint> &all) override
    {
        ask();
        std::unique_lock lock(world_->mutex_);
        world_->asked_ = true;
        world_->changed_.wait(lock, [this] { return !world_->hesitates_; });
        world_->asked_ = false;
        all.clear();
        for (const auto &[id, unit] : world_->units)
            if (unit.there && !world_->off)
                all.push_back({ id, unit.name });
        return world_->off ? Answer::Off : Answer::Done;
    }
    std::string standard() override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        if (world_->late > 0) {
            --world_->late;
            return world_->before;
        }
        return world_->off ? std::string() : world_->standard;
    }
    bool present(const std::string &device) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        return there(device) != nullptr;
    }
    Answer bypasses(const std::string &device) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        const Unit *unit = there(device);
        return unit ? unit->offers : Answer::Unfit;
    }
    Answer mix(const std::string &device, bool raw, Format &format) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        Unit *unit = there(device);
        if (!unit)
            return Answer::Gone;
        ++unit->asked;
        checkRaw(*unit, raw);
        if (raw && unit->forthright && unit->raw != Answer::Done) {
            ++unit->refused;
            return unit->raw;
        }
        format = mixOf(*unit, raw);
        return Answer::Done;
    }
    bool worn(const std::string &device) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        const Unit *unit = there(device);
        return unit && unit->worn;
    }
    Answer takes(const Setup &setup) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        Unit *unit = there(setup.device);
        if (!unit)
            return Answer::Gone;
        ++unit->asked;
        checkRaw(*unit, setup.raw);
        if (world_->stream_)
            world_->wrong_ = "asked a device that is playing";
        return unit->takes(setup) ? Answer::Done : Answer::Unfit;
    }
    Answer open(const Setup &setup, std::unique_ptr<Stream> &stream) override
    {
        ask();
        std::lock_guard lock(world_->mutex_);
        Unit *unit = there(setup.device);
        if (!unit)
            return Answer::Gone;
        ++unit->asked;
        if (world_->stream_)
            world_->wrong_ = "opened a second stream";
        checkRaw(*unit, setup.raw);
        if (unit->opening)
            unit->opening(*unit);
        if (setup.alone && unit->alone != Answer::Done)
            return unit->alone;
        if (setup.raw && unit->raw != Answer::Done) {
            ++unit->refused;
            return unit->raw;
        }
        if (setup.alone ? !unit->takes(setup) : !(setup.format == mixOf(*unit, setup.raw)))
            return Answer::Unfit;
        unit->setup = setup;
        ++unit->opened;
        unit->played.clear();
        unit->place = unit->dry = 0;
        if (unit->heals)
            unit->stalled = false;
        stream = std::make_unique<PretendedStream>(world_, setup.device, setup);
        return Answer::Done;
    }
    void watch(Bell *bell) override
    {
        std::lock_guard lock(world_->mutex_);
        world_->bell_ = bell;
    }
    uint32_t changes() const override { return world_->changes_.load(); }
    int64_t now() const override
    {
        std::lock_guard lock(world_->mutex_);
        return world_->time_;
    }
    void enter() override
    {
        std::lock_guard lock(world_->mutex_);
        ++world_->entered_;
    }
    void leave() override
    {
        std::lock_guard lock(world_->mutex_);
        --world_->entered_;
    }

private:
    void ask() const
    {
        if (world_->asking)
            world_->asking();
    }
    Unit *there(const std::string &device)
    {
        const auto found = world_->units.find(device);
        return found != world_->units.end() && found->second.there && !world_->off ? &found->second : nullptr;
    }

    static Format mixOf(const Unit &unit, bool raw) { return raw && unit.rawMix ? *unit.rawMix : unit.mix; }
    void checkRaw(const Unit &unit, bool raw)
    {
        if (raw && unit.offers != Answer::Done)
            world_->wrong_ = "asked for a way past the system's effects that the device does not offer";
    }

    const std::shared_ptr<World> world_;
};

std::unique_ptr<Devices> pretended(std::shared_ptr<World> world) { return std::make_unique<PretendedDevices>(std::move(world)); }

void World::tick()
{
    std::lock_guard lock(mutex_);
    time_ += stream_ ? stream_->pass(units.at(stream_->id())) : 10000000;
    changed_.notify_all();
}

void World::shake()
{
    changes_.fetch_add(1);
    if (bell_)
        bell_->ring();
    changed_.notify_all();
}

void World::end(const std::string &id)
{
    if (stream_ && stream_->id() == id)
        stream_->end();
}

void World::plug(const std::string &id, bool there)
{
    std::lock_guard lock(mutex_);
    units.at(id).there = there;
    if (!there)
        end(id);
    shake();
}

void World::remix(const std::string &id, const Format &mix)
{
    std::lock_guard lock(mutex_);
    units.at(id).mix = mix;
    if (!units.at(id).converts)
        end(id);
    shake();
}

void World::offer(const std::string &id, Answer answer)
{
    std::lock_guard lock(mutex_);
    units.at(id).offers = answer;
    shake();
}

void World::pull(const std::string &id)
{
    std::lock_guard lock(mutex_);
    units.at(id).worn = false;
    shake();
}

void World::prefer(const std::string &id)
{
    std::lock_guard lock(mutex_);
    standard = id;
    shake();
}

void World::serve(bool on)
{
    std::lock_guard lock(mutex_);
    off = !on;
    if (off && stream_)
        stream_->end(Answer::Off);
    shake();
}

void World::hesitate(bool on)
{
    std::lock_guard lock(mutex_);
    hesitates_ = on;
    shake();
}

bool World::asked()
{
    std::lock_guard lock(mutex_);
    return asked_;
}

bool World::calm()
{
    std::lock_guard lock(mutex_);
    return !stream_ || stream_->calm();
}

bool World::streaming()
{
    std::lock_guard lock(mutex_);
    return stream_ != nullptr;
}

Bytes World::held()
{
    std::lock_guard lock(mutex_);
    return stream_ ? stream_->queue() : Bytes();
}

std::string World::wrong()
{
    std::lock_guard lock(mutex_);
    return wrong_;
}

std::vector<double> heardFrom(const Unit &unit)
{
    const Setup &setup = unit.setup;
    if (setup.packed) {
        std::vector<double> all(unit.played.size() / 3);
        for (size_t i = 0; i < all.size(); ++i) {
            const uint8_t *at = unit.played.data() + i * 3;
            all[i] = int32_t(uint32_t(at[0]) << 8 | uint32_t(at[1]) << 16 | uint32_t(at[2]) << 24) / 2147483648.0;
        }
        return all;
    }
    std::vector<double> all(unit.played.size() / sampleBytes(setup.format.type));
    for (size_t i = 0; i < all.size(); ++i)
        all[i] = valueAt(unit.played, setup.format.type, i);
    return all;
}

} // namespace test
