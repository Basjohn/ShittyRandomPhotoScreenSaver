#include "device_output.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "choose.h"

namespace srpss_audio {

namespace {

constexpr double kMostConsent = -40.0;          // dB
constexpr uint32_t kLongestConsent = 30 * 60;   // seconds
constexpr uint32_t kPatienceMs = 100;           // for one wait
constexpr int64_t kStalled = 1000000000;        // nanoseconds without room for sound: the device does not play any more
constexpr int64_t kSoon = 10000000000;          // a stream that ends by itself within this time has not really worked
constexpr uint32_t kMostBreaks = 3;             // of those in a row
constexpr int64_t kSilentReports = 500000000;   // a device that says nothing about its place for so long never will

template <typename Sample>
void hold(uint8_t *bytes, size_t samples, double level)
{
    const auto most = Sample(level), least = Sample(-most);
    for (size_t i = 0; i < samples; ++i, bytes += sizeof(Sample)) {
        Sample value;
        std::memcpy(&value, bytes, sizeof value);
        if (!(value <= most && value >= least)) {
            value = value > most ? most : value < least ? least : Sample(0); // the last: it is no number
            std::memcpy(bytes, &value, sizeof value);
        }
    }
}

// The device can be used, only not in this way.
bool refuses(Answer answer) { return answer == Answer::Unfit || answer == Answer::Failed; }

} // namespace

Reason refusal(const Consent &consent)
{
    if (consent.what.empty())
        return { Fault::Device, "A consent says what is to be heard." };
    if (!(consent.most <= kMostConsent))
        return { Fault::Device, "A consent is for -40 dB of full scale at most." };
    if (consent.seconds == 0 || consent.seconds > kLongestConsent)
        return { Fault::Device, "A consent is for half an hour at most." };
    return {};
}

DeviceOutput::DeviceOutput(std::unique_ptr<Devices> devices, std::optional<Consent> consent, double first, bool mayAlone)
    : devices_(std::move(devices)), consent_(std::move(consent)), loudest_(consent_ ? std::pow(10.0, consent_->most / 20.0) : 1.0),
      first_(first), mayAlone_(mayAlone), left_(consent_ ? int64_t(consent_->seconds) * 1000000000 : 0)
{
}

DeviceOutput::~DeviceOutput() = default;

// Why nothing may be opened. Asked before a device is touched in any way.
Reason DeviceOutput::barred(const std::string &device) const
{
    const bool isAlone = table_->of(device).alone;
    if (!devices_->needsConsent())
        return isAlone && !mayAlone_ ? noLeave() : Reason {};
    if (!consent_)
        return { Fault::Device, "No device is opened without somebody's consent to this run." };
    if (isAlone && !consent_->alone)
        return { Fault::Device, "The consent does not say that the device may be used alone." };
    return refusal(*consent_);
}

std::string DeviceOutput::wanted() { return chosen_.empty() ? devices_->standard() : chosen_; }

// Why there is nothing to play on.
Reason DeviceOutput::nowhere()
{
    std::vector<Endpoint> all;
    const Answer answer = devices_->list(all);
    return answer == Answer::Off ? told(answer, false) : Reason { Fault::Device, "There is no device to play on." };
}

// Brings mixed_ up to date: what the system mixes for a device, and whether past its effects. While a song plays this is
// asked with every step the engine takes, and the question is a dear one: Windows makes a whole new client for it.
Answer DeviceOutput::mix(const std::string &device)
{
    const uint32_t changes = devices_->changes();
    if (mixed_.device == device && mixed_.changes == changes)
        return Answer::Done;
    Mixed now { device, {}, changes, table_->of(device).raw && device != refused_ && devices_->bypasses(device) == Answer::Done };
    Answer answer = devices_->mix(device, now.raw, now.format);
    if (now.raw && refuses(answer)) {
        now.raw = false;
        answer = devices_->mix(device, false, now.format);
        if (answer == Answer::Done) {
            refused_ = device;
            known_.clear();
            looks_ = true;
        }
    }
    if (answer == Answer::Done)
        mixed_ = std::move(now);
    return answer;
}

// How a track goes to a device. What the device says about sound it would take alone is kept, because it says it reliably
// only while nothing plays on it. `certain`: that is now.
Answer DeviceOutput::choose(const std::string &device, const Format &track, bool certain, Setup &setup)
{
    if (const Answer answer = mix(device); answer != Answer::Done)
        return answer;
    if (!table_->of(device).alone) {
        setup = { device, mixed_.format, false, false, mixed_.raw };
        return Answer::Done;
    }
    if (knownOf_ != device)
        known_.clear();
    knownOf_ = device;
    for (const auto &[format, known] : known_)
        if (format == track) {
            setup = known;
            return Answer::Done;
        }
    std::vector<Setup> offered = offers(device, track, mixed_.format);
    for (Setup &one : offered)
        one.raw = mixed_.raw;
    if (!certain) {
        setup = offered.front(); // opened, it will say what it really takes
        return Answer::Done;
    }
    const Answer answer = pick(offered, [this](const Setup &one) { return devices_->takes(one); }, setup);
    if (answer == Answer::Done)
        known_.emplace_back(track, setup);
    return answer;
}

// Opens a device for a track.
Answer DeviceOutput::reach(const std::string &device, const Format &track, Setup &setup)
{
    Answer answer = Answer::Unfit;
    for (int turn = 0; turn < 2 && (answer == Answer::Unfit || answer == Answer::Changed); ++turn) {
        mixed_ = {};
        if (turn > 0)
            known_.clear(); // it has changed, or had not meant what it said
        answer = choose(device, track, true, setup);
        if (answer == Answer::Done)
            answer = devices_->open(setup, stream_);
    }
    return answer;
}

Planned DeviceOutput::likely(const Format &track)
{
    Setup setup;
    // While a stream is open it is about that one: whether the sound belongs elsewhere by now is for next() to say. Else the system
    // is asked now, and device() goes along, so that nobody hears of another one than was planned for.
    if (!stream_)
        aim_ = wanted();
    std::string device = stream_ ? used_ : aim_;
    if (device.empty() || barred(device).failed() || choose(device, track, !stream_, setup) != Answer::Done)
        return { std::move(device), track }; // open() will say why
    return { std::move(device), setup.format };
}

Reason DeviceOutput::open(const Format &track, Planned &given)
{
    stream_.reset();
    const Answer before = trouble_.exchange(Answer::Done);
    const bool asked = before == Answer::Changed && devices_->changes() != seen_; // somebody has changed the device
    const bool broke = before != Answer::Done && before != Answer::Gone && !asked && devices_->now() - opened_ < kSoon;
    breaks_ = broke ? breaks_ + 1 : 0;
    looks_ = true;
    wished_ = false;
    seen_ = devices_->changes(); // before anything is asked: what changes from now on is looked at again
    const auto failed = [this](Reason reason) {
        std::lock_guard lock(mutex_);
        state_.trouble = reason;
        return reason;
    };
    const std::string device = wanted(); // once: whatever follows is about this one
    const bool isAlone = table_->of(device).alone;
    if (Reason reason = barred(device); reason.failed())
        return failed(std::move(reason));
    if (consent_ && left_ <= 0)
        return failed(told(Answer::Over, isAlone));
    if (breaks_ >= kMostBreaks) {
        breaks_ = 0;
        if (!setup_.raw)
            return failed({ Fault::Device, "The device stops again and again." });
        refused_ = used_; // it took the way past the system's effects and does not manage it
        known_.clear();
    }
    if (device.empty())
        return failed(nowhere());
    if (!devices_->present(device))
        return failed(told(Answer::Gone, isAlone));

    Setup setup;
    Answer answer = reach(device, track, setup);
    if (mixed_.raw && refuses(answer)) { // then with the system's effects, as before
        refused_ = device;
        known_.clear();
        answer = reach(device, track, setup);
        if (answer != Answer::Done)
            refused_.clear(); // it takes nothing at all
    }
    if (answer != Answer::Done || !stream_) {
        stream_.reset();
        return failed(told(answer == Answer::Done ? Answer::Failed : answer, isAlone));
    }
    const uint32_t frame = setup.format.channels * (setup.packed ? 3 : sampleBytes(setup.format.type));
    bytes_.assign(size_t(stream_->block()) * std::max(frame, setup.format.frameBytes()), 0);
    setup_ = setup;
    used_ = aim_ = device;
    worn_ = devices_->worn(device);
    opened_ = fed_ = devices_->now();
    given_ = begun_ = 0;
    running_ = reports_ = false;
    clock_.begin(setup.format.rate);
    given = { device, setup.format };
    std::string naming = stream_->named() ? "" : "The system did not take the player's name or picture, so its list of volumes may show another.";
    std::lock_guard lock(mutex_);
    state_.trouble = {};
    state_.naming = std::move(naming);
    return {};
}

void DeviceOutput::stop()
{
    if (stream_)
        stream_->stop();
}

void DeviceOutput::close()
{
    stream_.reset();
    mixed_ = {};
    looks_ = true;
}

void DeviceOutput::wake()
{
    if (stream_)
        stream_->wake();
}

uint32_t DeviceOutput::wait()
{
    Answer answer = trouble_.load();
    while (answer == Answer::Done) {
        uint32_t room = 0;
        answer = stream_->room(room);
        const int64_t now = devices_->now();
        if (answer == Answer::Done && room > 0) {
            // Everything it held has been played: the computer was too busy to bring more in time.
            const int64_t lasts = int64_t(stream_->holds()) * 1000000000 / setup_.format.rate;
            if (running_ && now - fed_ > lasts)
                gaps_.fetch_add(1);
            fed_ = now;
            listenIn(room);
            return std::min(room, stream_->block());
        }
        if (answer == Answer::Done && !running_) {
            answer = stream_->start(); // it is full
            running_ = answer == Answer::Done;
            begun_ = fed_ = now;
        }
        if (answer == Answer::Done && now - fed_ > kStalled)
            answer = Answer::Late;
        if (answer == Answer::Done) {
            answer = stream_->wait(kPatienceMs);
            if (answer == Answer::Woken)
                return 0;
            if (answer == Answer::Late)
                answer = Answer::Done; // once is nothing
        }
    }
    trouble_.store(answer);
    return kOver;
}

// What the device says about the place it plays. One that never says it is believed to play what has left its buffer.
void DeviceOutput::listenIn(uint32_t room)
{
    if (!running_)
        return;
    const int64_t now = devices_->now();
    Heard heard;
    const bool says = stream_->heard(heard) == Answer::Done && heard.frame > 0;
    reports_ = reports_ || says;
    if (says)
        clock_.report(heard, now);
    else if (!reports_ && now - begun_ > kSilentReports)
        clock_.report({ given_ - (int64_t(stream_->holds()) - room), now }, now);
    if (const Moment moment = clock_.moment(); moment.pace > 0.0)
        delay_.store(moment.time + std::llround(double(given_ - moment.frame) / moment.pace * 1e9) - now);
}

Moment DeviceOutput::heard(int64_t)
{
    Moment moment = clock_.moment();
    if (trouble_.load() == Answer::Done || fed_ <= moment.time)
        return moment;
    // The stream is over. Its last sign of life was that it had room; what it said about its place may be older than that.
    moment.frame += int64_t(double(fed_ - moment.time) * 1e-9 * moment.pace);
    moment.time = fed_;
    return moment;
}

void DeviceOutput::give(const void *frames, uint32_t count)
{
    const Format &format = setup_.format;
    const size_t samples = size_t(count) * format.channels;
    const void *bytes = frames;
    if (consent_ || format.type == SampleType::F32 || format.type == SampleType::F64) { // whole numbers end at full scale
        std::memcpy(bytes_.data(), frames, size_t(count) * format.frameBytes());
        quiet(bytes_.data(), count);
        bytes = bytes_.data();
    }
    if (setup_.packed) {
        const auto *from = static_cast<const uint8_t *>(bytes); // the upper three of four bytes
        uint8_t *to = bytes_.data();
        for (size_t i = 0; i < samples; ++i, from += 4, to += 3)
            std::memmove(to, from + 1, 3);
        bytes = bytes_.data();
    }
    Answer answer = stream_->write(bytes, count);
    given_ += count;
    if (consent_ && (left_ -= int64_t(count) * 1000000000 / format.rate) <= 0)
        answer = Answer::Over;
    if (answer != Answer::Done)
        trouble_.store(answer);
}

// The last guard before a device that somebody hears: whatever may be wrong above, no sample is louder than was agreed,
// and where nothing was, none is louder than full scale.
void DeviceOutput::quiet(uint8_t *bytes, uint32_t count) const
{
    const size_t samples = size_t(count) * setup_.format.channels;
    switch (setup_.format.type) {
    case SampleType::S16: hold<int16_t>(bytes, samples, 32767.0 * loudest_); break;
    case SampleType::S32: hold<int32_t>(bytes, samples, std::floor(8388607.0 * loudest_) * 256.0); break; // also in 24 bits
    case SampleType::F32: hold<float>(bytes, samples, loudest_); break;
    case SampleType::F64: hold<double>(bytes, samples, loudest_); break;
    }
}

Output::Step DeviceOutput::next(Reason &why)
{
    const Answer trouble = trouble_.load();
    const uint32_t changes = devices_->changes();
    if (used_.empty() || (trouble == Answer::Done && changes == seen_ && !wished_))
        return Step::Stay;
    const DeviceRow &row = table_->of(used_);
    Situation now { { chosen_, row.alone }, used_, setup_.alone, devices_->present(used_), devices_->standard(), trouble, false, false };
    if (now.present) {
        const bool worn = devices_->worn(used_);
        now.bared = worn_ && !worn;
        now.remixed = trouble == Answer::Done && mix(used_) == Answer::Done
            && (mixed_.raw != setup_.raw || (!setup_.alone && mixed_.format != setup_.format));
        worn_ = worn_ || worn;
    }
    const Step step = decide(now);
    if (step == Step::Stay) {
        seen_ = changes;
        wished_ = false;
    }
    if (step == Step::Pause) {
        why = now.bared ? Reason { Fault::Device, "The headphones were unplugged." }
                        : told(now.present || trouble == Answer::Off ? trouble : Answer::Gone, setup_.alone);
        std::lock_guard lock(mutex_);
        state_.trouble = why;
    }
    return step;
}

Reason DeviceOutput::route(const std::string &device)
{
    if (device != chosen_) {
        chosen_ = device;
        known_.clear();
        mixed_ = {};
        refused_.clear();
        wished_ = true;
    }
    looks_ = true;
    return {};
}

void DeviceOutput::devices(std::shared_ptr<const DeviceTable> table)
{
    const auto differs = [&](const std::string &device) { // in how it is opened. Its volume and its speakers open nothing anew
        const DeviceRow &was = table_->of(device), &is = table->of(device);
        return was.alone != is.alone || was.raw != is.raw;
    };
    if (differs(used_) || differs(aim_)) {
        known_.clear();
        mixed_ = {};
        wished_ = looks_ = true;
    }
    if (!refused_.empty() && differs(refused_))
        refused_.clear(); // the user has moved the switch: it is asked again
    table_ = std::move(table);
}

void DeviceOutput::look()
{
    const uint32_t changes = devices_->changes();
    if (!looks_ && changes == looked_)
        return;
    if (changes != looked_)
        known_.clear();
    OutputState found;
    found.device = aim_ = stream_ ? used_ : wanted();
    devices_->list(found.devices);
    for (Endpoint &one : found.devices) {
        const Answer offered = devices_->bypasses(one.id);
        one.raw = offered == Answer::Done;
        if (one.id == found.device) {
            found.name = one.name;
            found.ready = true;
            found.effects = stays(offered, one.id == refused_);
            found.raw = table_->of(one.id).raw && found.effects.empty();
        }
    }
    found.alone = alone();
    found.raw = stream_ ? setup_.raw : found.raw;
    const bool none = found.devices.empty();
    const Reason why = none ? nowhere() : Reason {};
    std::lock_guard lock(mutex_);
    if (found.name.empty() && found.device == state_.device)
        found.name = state_.name; // one that is gone still has its name
    found.trouble = none || none_ ? why : state_.trouble;
    found.naming = state_.naming;
    state_ = std::move(found);
    none_ = none;
    looked_ = changes;
    looks_ = false; // the last thing: what there was no memory for is looked at again
}

OutputState DeviceOutput::state()
{
    std::lock_guard lock(mutex_);
    OutputState state = state_;
    state.gaps = gaps_.load();
    state.delay = delay_.load();
    return state;
}

} // namespace srpss_audio
