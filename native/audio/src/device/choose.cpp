#include "choose.h"

#include <algorithm>
#include <bit>

namespace srpss_audio {

namespace {

constexpr uint32_t kRates[] = { 32000, 44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000, 705600, 768000 };
constexpr uint32_t kBacks = BackLeft | BackRight, kSides = SideLeft | SideRight;

// The track's own rate, its multiples, every other that holds more, and then the ones that hold less, the highest first.
std::vector<uint32_t> rates(uint32_t own)
{
    std::vector<uint32_t> all { own };
    for (const uint32_t rate : kRates)
        if (rate > own && rate % own == 0)
            all.push_back(rate);
    for (const uint32_t rate : kRates)
        if (rate > own && rate % own != 0)
            all.push_back(rate);
    for (size_t i = std::size(kRates); i-- > 0;)
        if (kRates[i] < own)
            all.push_back(kRates[i]);
    return all;
}

struct Speakers {
    uint32_t channels = 0, layout = 0;

    bool operator==(const Speakers &) const = default;
};

// Two speakers behind the listener are called back by some devices and side by others.
uint32_t renamed(uint32_t layout)
{
    if ((layout & kBacks) == kBacks && !(layout & kSides))
        return (layout & ~kBacks) | kSides;
    if ((layout & kSides) == kSides && !(layout & kBacks))
        return (layout & ~kSides) | kBacks;
    return layout;
}

std::vector<Speakers> speakers(const Format &track, const Format &shared)
{
    std::vector<Speakers> all;
    const auto add = [&all](uint32_t channels, uint32_t layout) {
        if (const Speakers one { channels, layout }; channels > 0 && std::find(all.begin(), all.end(), one) == all.end())
            all.push_back(one);
    };
    const uint32_t layout = uint32_t(std::popcount(track.layout)) == track.channels ? track.layout : usualLayout(track.channels);
    if (track.channels == 1)
        add(2, usualLayout(2)); // the same numbers twice, and every device has two
    add(track.channels, layout);
    add(track.channels, renamed(layout));
    add(shared.channels, shared.layout);
    add(2, usualLayout(2));
    return all;
}

struct Store {
    SampleType type;
    uint32_t bits;
    bool packed;
};

// The deepest that lose nothing first: in 24 bits a song of 16 bits stays what it is, and the volume has room below it.
// Songs of both depths then also share one stream. More than 24 bits only where the track has more.
std::vector<Store> stores(const Format &track)
{
    const Store most { SampleType::S32, 32, false }, usual { SampleType::S32, 24, false }, packed { SampleType::S32, 24, true },
        single { SampleType::F32, 32, false }, least { SampleType::S16, 16, false };
    if (track.type == SampleType::F32 || track.type == SampleType::F64)
        return { single, most, usual, packed, least };
    if (track.bits > 24)
        return { most, usual, packed, single, least };
    return { usual, packed, most, single, least };
}

} // namespace

std::vector<Setup> offers(const std::string &device, const Format &track, const Format &shared)
{
    std::vector<Setup> all;
    for (const Speakers &one : speakers(track, shared))
        for (const uint32_t rate : rates(track.rate))
            for (const Store &store : stores(track))
                all.push_back({ device, { rate, one.channels, one.layout, store.type, store.bits, false }, store.packed, true });
    return all;
}

Answer pick(const std::vector<Setup> &offered, const std::function<Answer(const Setup &)> &takes, Setup &picked)
{
    for (const Setup &one : offered)
        if (const Answer answer = takes(one); answer != Answer::Unfit) {
            picked = one;
            return answer;
        }
    return Answer::Unfit;
}

Output::Step decide(const Situation &now)
{
    using Step = Output::Step;
    if (now.trouble == Answer::Over)
        return Step::Pause;
    const bool named = !now.route.device.empty();
    if ((named && now.route.device != now.used) || now.route.alone != now.alone)
        return Step::Again; // the user has just said so
    // First the device itself, then who is the standard now: when one is unplugged the system names another, in any order,
    // and nobody wants the loudspeakers to take over from the headphones.
    if (!now.present || now.trouble == Answer::Gone || now.bared)
        return Step::Pause;
    switch (now.trouble) {
    case Answer::Done: break;
    case Answer::Changed:
    case Answer::Late:
    case Answer::Failed: return Step::Again;
    default: return Step::Pause;
    }
    const bool elsewhere = !named && !now.standard.empty() && now.standard != now.used;
    return elsewhere || now.remixed ? Step::Again : Step::Stay;
}

Reason told(Answer answer, bool alone)
{
    const auto because = [](const char *text) { return Reason { Fault::Device, text }; };
    switch (answer) {
    case Answer::Done:
    case Answer::Woken: break;
    case Answer::Busy: return because("Another program has this device for itself.");
    case Answer::Barred: return because("The system does not let a program have this device for itself.");
    case Answer::Unfit:
        return because(alone ? "This device takes this sound in no form when it is used alone."
                             : "This device does not take the sound the system says it takes.");
    case Answer::Gone: return because("The device is not there.");
    case Answer::Late: return because("The device has stopped taking sound.");
    case Answer::Over: return because("What was agreed for this run has been played.");
    case Answer::Off: return because("The system's sound service is not running.");
    case Answer::Changed:
    case Answer::Failed: return because("The device has failed.");
    }
    return {};
}

std::string stays(Answer offered, bool refused)
{
    if (refused)
        return "This device refused to play without the system's sound effects, so it plays with them.";
    switch (offered) {
    case Answer::Done: return {};
    case Answer::Barred:
        return "This system cannot leave its sound effects out. They are devices of their own here: choose the device behind them.";
    default: return "This device does not offer to leave the system's sound effects out.";
    }
}

} // namespace srpss_audio
