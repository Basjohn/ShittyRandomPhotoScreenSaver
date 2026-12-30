#include "alike.h"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace srpss_audio {

namespace {

constexpr size_t kParts = 12;               // of a beat
constexpr size_t kWhole = 3 * kParts;       // numbers that say how it gets louder within one
constexpr size_t kBeside = 4;               // beats to either side that have to lie alike as well
constexpr size_t kApart = 3;                // the next beats are no other place
constexpr size_t kFewest = 20;              // beats of a song in which something can come again

} // namespace

Alike::Alike(const Onsets &onsets, const BeatMap &map, const std::atomic<bool> &stop)
{
    const auto places = int64_t(onsets.jumps[0].size());
    if (map.beats.size() < kFewest + 1 || places == 0)
        return;
    for (const BeatMap::Beat &one : map.beats)
        beats_.push_back(one.second);
    const size_t count = beats_.size() - 1;
    // Of every twelfth part of a beat the greatest jump, each range by its own measure, without what a beat has all through.
    std::vector<std::array<float, kWhole>> is(count);
    for (size_t r = 0; r < 3; ++r) {
        const std::vector<float> &jumps = onsets.jumps[r];
        const double mean = std::accumulate(jumps.begin(), jumps.end(), 0.0) / double(places);
        double spread = 1e-18;
        for (const float one : jumps)
            spread += (one - mean) * (one - mean) / double(places);
        for (size_t i = 0; i < count; ++i)
            for (size_t part = 0; part < kParts; ++part) {
                const auto placeOf = [&](size_t of) {
                    const double second = beats_[i] + double(of) / double(kParts) * (beats_[i + 1] - beats_[i]);
                    return std::clamp<int64_t>(std::llround(second * Onsets::kPerSecond), 0, places - 1);
                };
                const int64_t from = placeOf(part), to = std::max(placeOf(part + 1), from + 1);
                is[i][r * kParts + part] = float(*std::max_element(jumps.begin() + from, jumps.begin() + to) / std::sqrt(spread));
            }
    }
    for (auto &one : is) {
        const float mean = std::accumulate(one.begin(), one.end(), 0.0f) / float(kWhole);
        for (float &part : one)
            part -= mean;
    }
    std::vector<double> power(count + 1, 0.0), both(count + 1, 0.0);
    for (size_t i = 0; i < count; ++i)
        power[i + 1] = power[i] + std::inner_product(is[i].begin(), is[i].end(), is[i].begin(), 0.0);
    // All pairs that lie so many beats apart at once.
    std::vector<std::array<float, kMost>> best(count);
    for (auto &one : best)
        one.fill(-2.0f);
    others_.resize(count);
    const auto enter = [&](size_t of, size_t other, float alike) {
        auto &scores = best[of];
        auto &names = others_[of];
        if (alike <= scores.back())
            return;
        size_t at = kMost - 1;
        for (; at > 0 && scores[at - 1] < alike; --at)
            scores[at] = scores[at - 1], names[at] = names[at - 1];
        scores[at] = alike, names[at] = uint32_t(other);
    };
    for (size_t apart = kApart; apart + kFewest / 2 < count && !stop.load(); ++apart) {
        const size_t pairs = count - apart;
        for (size_t i = 0; i < pairs; ++i)
            both[i + 1] = both[i] + std::inner_product(is[i].begin(), is[i].end(), is[i + apart].begin(), 0.0f);
        for (size_t i = 0; i < pairs; ++i) {
            const size_t from = i > kBeside ? i - kBeside : 0, to = std::min(i + kBeside + 1, pairs);
            const double one = power[to] - power[from], two = power[to + apart] - power[from + apart];
            const auto alike = float((both[to] - both[from]) / std::sqrt(std::max(one * two, 1e-18)));
            enter(i, i + apart, alike), enter(i + apart, i, alike);
        }
    }
    // The beats in the middle of a short song have the fewest others.
    if (stop.load() || std::any_of(best.begin(), best.end(), [](const auto &one) { return one[2] < -1.5f; }))
        beats_.clear(), others_.clear();
    for (size_t i = 0; i < others_.size(); ++i)
        for (size_t k = 0; k < kMost; ++k)
            others_[i][k] = best[i][k] < -1.5f ? uint32_t(count) : others_[i][k];
}

size_t Alike::of(double second, std::array<double, kMost> &where) const
{
    if (others_.empty() || second < beats_.front() || second >= beats_.back())
        return 0;
    const auto beat = size_t(std::upper_bound(beats_.begin(), beats_.end(), second) - beats_.begin()) - 1;
    const double part = (second - beats_[beat]) / (beats_[beat + 1] - beats_[beat]);
    size_t many = 0;
    for (const uint32_t other : others_[beat])
        if (other < others_.size())
            where[many++] = beats_[other] + part * (beats_[other + 1] - beats_[other]);
    return many;
}

} // namespace srpss_audio
