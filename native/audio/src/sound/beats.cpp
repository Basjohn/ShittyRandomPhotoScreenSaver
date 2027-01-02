#include "beats.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <numeric>

#include "filters.h"
#include "fourier.h"

namespace srpss_audio {

namespace {

using Numbers = std::vector<double>;

constexpr double kPlaces = Onsets::kPerSecond;
constexpr double kMinute = 60.0 * kPlaces;     // places
constexpr double kSlowest = 45.0;              // beats a minute,
constexpr size_t kTempi = 141, kOctave = 60;   // and so many tempi above it, so many to an octave
constexpr size_t kFewest = 12;                 // beats, or it is no song
constexpr int kAside = 4;                      // beats that lie a quarter, a half or three quarters aside go by the same clock
constexpr double kMeets = 0.8;                 // so much of what stands out has to lie on the beats of a clock,
constexpr double kHeld = 0.5;                  // and so much of how clear the beats were has to stay
constexpr size_t kStretch = 8;
constexpr double kUsual = 105.0;               // beats a minute: of two speeds that fit alike the nearer to it is right
constexpr double kPlayer = 0.16;               // so far may a player leave the tempo

double tempoOf(size_t i) { return kSlowest * std::exp2(double(i) / double(kOctave)); }

double meanOf(const Numbers &all) { return all.empty() ? 0.0 : std::accumulate(all.begin(), all.end(), 0.0) / double(all.size()); }

double spreadOf(const Numbers &all)
{
    const double mean = meanOf(all);
    double sum = 0.0;
    for (const double is : all)
        sum += (is - mean) * (is - mean);
    return all.empty() ? 0.0 : std::sqrt(sum / double(all.size()));
}

// The value under which so many hundredths of them lie.
double hundredth(Numbers all, double part)
{
    if (all.empty())
        return 0.0;
    const double at = double(all.size() - 1) * part / 100.0;
    const auto low = all.begin() + ptrdiff_t(at);
    std::nth_element(all.begin(), low, all.end());
    const double one = *low, two = low + 1 < all.end() ? *std::min_element(low + 1, all.end()) : one;
    return one + (at - std::floor(at)) * (two - one);
}
double middleOf(Numbers all) { return hundredth(std::move(all), 50.0); }

Numbers stepsOf(const Numbers &beats)
{
    Numbers all;
    for (size_t i = 1; i < beats.size(); ++i)
        all.push_back(beats[i] - beats[i - 1]);
    return all;
}
double tempoOf(const Numbers &beats) { return kMinute / std::max(middleOf(stepsOf(beats)), 1.0); }

// The mean over the places around each. Beyond the ends there is nothing.
Numbers smoothed(const Numbers &all, int64_t beside)
{
    Numbers out(all.size());
    double sum = 0.0;
    const auto count = int64_t(all.size());
    for (int64_t i = 0; i < std::min(beside, count); ++i)
        sum += all[size_t(i)];
    for (int64_t i = 0; i < count; ++i) {
        sum += i + beside < count ? all[size_t(i + beside)] : 0.0;
        sum -= i > beside ? all[size_t(i - beside - 1)] : 0.0;
        out[size_t(i)] = sum / double(2 * beside + 1);
    }
    return out;
}

// The same with weights, an odd number of them.
Numbers blurred(const Numbers &all, std::initializer_list<double> weights)
{
    Numbers out(all.size(), 0.0);
    const auto half = int64_t(weights.size() / 2), count = int64_t(all.size());
    for (int64_t i = 0; i < count; ++i)
        for (int64_t k = -half; k <= half; ++k)
            if (i + k >= 0 && i + k < count)
                out[size_t(i)] += weights.begin()[k + half] * all[size_t(i + k)];
    return out;
}

double between(const Numbers &all, double at)
{
    if (at <= 0.0)
        return all.front();
    const auto low = size_t(at);
    return low + 1 < all.size() ? all[low] + (at - double(low)) * (all[low + 1] - all[low]) : all.back();
}

// Of all ways through a table, a row for each time, the best one. `from` is the best way to each state of the next row.
using Came = std::vector<uint16_t>;
std::vector<size_t> back(const std::vector<Came> &before, const Numbers &best)
{
    std::vector<size_t> way(before.size() + 1);
    way.back() = size_t(std::max_element(best.begin(), best.end()) - best.begin());
    for (size_t i = before.size(); i-- > 0;)
        way[i] = before[i][way[i + 1]];
    return way;
}

struct Rival {
    double odds = 0.0, tempo = 0.0;
    bool clock = false;
    Numbers beats;
    double stands = 0.0, every = 0.0, turns = 0.0; // how clear; how even every two are; whether kick and snare take turns
    // Its bars.
    int bar = 4;
    double gap = 0.0;
    std::vector<int> places;
};

// Their tempi are the same, or one is a half or a double of the other.
bool kin(const Rival &one, const Rival &two)
{
    const double octaves = std::log2(one.tempo / two.tempo);
    return std::abs(octaves - std::round(octaves)) < 0.03;
}

// Judges beats by other signs than the search that found them: by blows, which are where one range gets louder at once, as it
// is and not lifted, and which are known before any beat is. In every song they fall into a pattern within the beat. Where the
// map has left the beat, or the song has left the map, the same pattern lies later or earlier. The best way through all beats
// from place to place says where that is, and every change of place has its price.
class Witness {
public:
    static constexpr int kCells = 24; // places in a beat

    Witness(const Onsets &onsets, const std::atomic<bool> &stop);

    struct Stretch {
        size_t from = 0, to = 0; // beats
        int later = 0;           // so many places the pattern lies behind where the map has it
        enum class Kind { Edit, Beside, Unknown } kind = Kind::Unknown;
    };
    struct Word {
        // Of each beat, how far the best way that is on the beat there is before every other one, in changes of place: 2 in a
        // silence that lies between two parts on the same clock, 1 in one before or behind them, and less where something speaks
        // for another place.
        Numbers firm;
        Numbers here;                // the same for the sound around it alone: under 0 that speaks for another place
        std::vector<Stretch> aside;  // where the song leaves a map whose tempo is steady
        double half = 1.0, quarter = 1.0; // how hard it is struck half a beat behind the beats, and a quarter to either side, against on them
    };
    Word hear(const Numbers &beats);
    static constexpr double kFirm = 0.5;    // from here on a beat is borne out: half a change more against it, and it would not be

private:
    static constexpr int kOn = 2;           // so many places aside it is still on the beat: a twelfth of it, 40 ms at 120 a minute
    static constexpr int64_t kBeside = 2;   // beats to either side that are heard with each
    static constexpr double kLeft = 0.125;  // of a pattern that is still on its old places so much is no chance,
    static constexpr double kTells = 1.0 / 3.0; // if it explains so much of what the moved one leaves open
    using Cells = std::array<double, 3 * kCells>;
    struct Blow {
        double at = 0.0, height = 0.0;
    };

    void look(const Numbers &beats);
    void learn(const std::vector<int> &later);
    double alike(const Cells &one, const Cells &pattern, int later) const;
    static double driftOf(const Numbers &beats);
    void walk(const std::vector<std::array<double, kCells>> &signs, const Numbers &beats, double drift, Numbers &firm, std::vector<int> &later) const;
    Stretch::Kind kindOf(const Stretch &one, const std::vector<int> &later) const;

    const std::atomic<bool> &stop_;
    std::array<std::vector<Blow>, 3> blows_;
    std::vector<Cells> around_; // of each beat, what is struck in which place around it
    std::vector<bool> silent_;  // whether nothing is, from it to the next
    Cells pattern_ {};
};

Witness::Witness(const Onsets &onsets, const std::atomic<bool> &stop) : stop_(stop)
{
    constexpr int64_t kRise = 4, kApart = 8; // places
    constexpr double kLouder = 1.41;         // 3 dB
    for (size_t r = 0; r < blows_.size() && !stop_.load(); ++r) {
        const std::vector<float> &loud = onsets.loud[r];
        const auto count = int64_t(loud.size());
        const double least = 1e-3 * std::sqrt(std::inner_product(loud.begin(), loud.end(), loud.begin(), 0.0) / double(std::max<int64_t>(count, 1))) + 1e-12;
        Numbers rise(loud.size(), 0.0);
        for (int64_t i = 1; i < count; ++i)
            if (const double is = loud[size_t(i)], was = loud[size_t(std::max<int64_t>(i - kRise, 0))]; is + least >= kLouder * (was + least))
                rise[size_t(i)] = is - was;
        for (int64_t i = 1; i < count; ++i) {
            const double is = rise[size_t(i)];
            const auto from = rise.begin() + std::max<int64_t>(i - kApart, 0), here = rise.begin() + i, to = rise.begin() + std::min(i + kApart + 1, count);
            if (is > 0.0 && std::all_of(from, here, [is](double one) { return one < is; }) && std::all_of(here, to, [is](double one) { return one <= is; }))
                blows_[r].push_back({ double(i) - double(kRise) / 2.0, is });
        }
    }
}

// What is struck around each beat, every range by how much of it there is in the song, and a thin stretch for less than a full one.
void Witness::look(const Numbers &beats)
{
    const size_t count = beats.size();
    std::vector<Cells> own(count);
    for (size_t r = 0; r < blows_.size(); ++r) {
        double all = 1e-12;
        size_t i = 0;
        for (const Blow &blow : blows_[r]) {
            while (i + 1 < count && beats[i + 1] <= blow.at)
                ++i;
            if (blow.at < beats[i] || i + 1 >= count)
                continue;
            const auto cell = int(std::lround((blow.at - beats[i]) / std::max(beats[i + 1] - beats[i], 1.0) * kCells));
            own[i + size_t(cell / kCells)][r * kCells + size_t(cell % kCells)] += blow.height;
            all += blow.height;
        }
        for (Cells &one : own)
            for (size_t c = r * kCells; c < (r + 1) * kCells; ++c)
                one[c] *= double(count) / all;
    }
    around_.assign(count, {});
    Numbers strength(count), struck(count);
    for (size_t i = 0; i < count; ++i) {
        Cells &sum = around_[i];
        for (int64_t k = -kBeside; k <= kBeside; ++k) {
            const int64_t at = int64_t(i) + k;
            const double weight = 0.5 + 0.5 * std::cos(kPi * double(k) / double(kBeside + 1));
            for (size_t c = 0; at >= 0 && at < int64_t(count) && c < sum.size(); ++c) {
                const size_t first = c - c % kCells;
                sum[c] += weight * (own[size_t(at)][c] + own[size_t(at)][first + (c + 1) % kCells] + own[size_t(at)][first + (c + kCells - 1) % kCells]);
            }
        }
        for (auto range = sum.begin(); range != sum.end(); range += kCells) {
            const double mean = std::accumulate(range, range + kCells, 0.0) / kCells;
            std::for_each(range, range + kCells, [mean](double &one) { one -= mean; });
        }
        strength[i] = std::sqrt(std::inner_product(sum.begin(), sum.end(), sum.begin(), 0.0));
        struck[i] = std::accumulate(own[i].begin(), own[i].end(), 0.0);
    }
    const double least = 0.1 * middleOf(struck);
    silent_.clear();
    for (const double one : struck)
        silent_.push_back(one <= least);
    const double full = 0.5 * middleOf(strength) + 1e-12;
    for (size_t i = 0; i < count; ++i)
        for (double &one : around_[i])
            one /= std::max(strength[i], full);
}

double Witness::alike(const Cells &one, const Cells &pattern, int later) const
{
    double sum = 0.0;
    for (int first = 0; first < int(one.size()); first += kCells)
        for (int c = 0; c < kCells; ++c)
            sum += one[size_t(first + c)] * pattern[size_t(first + (c - later + kCells) % kCells)];
    return sum;
}

// The song's pattern, when around each beat it lies so many places later.
void Witness::learn(const std::vector<int> &later)
{
    pattern_ = {};
    for (size_t i = 0; i < around_.size(); ++i)
        for (size_t c = 0; c < pattern_.size(); ++c)
            pattern_[c] += around_[i][c - c % kCells + (c + size_t(later[i])) % kCells];
    const double length = std::sqrt(std::inner_product(pattern_.begin(), pattern_.end(), pattern_.begin(), 0.0)) + 1e-12;
    for (double &one : pattern_)
        one /= length;
}

// What it costs to go to the next place within the beat, which a player may from beat to beat. One whose tempo changes by a
// hundredth within four bars is an eighth of a beat aside when nobody has heard him for twelve beats, and can be anywhere for
// half a change. The steadier the tempo is the more it costs; a clock never moves, unless it is cut.
double Witness::driftOf(const Numbers &beats)
{
    constexpr double kFree = 0.01, kLeast = kFirm / double(2 * (kOn + 1));
    const size_t many = std::min((beats.size() - 1) / 2, size_t(16));
    Numbers off;
    for (size_t i = 0; i + 2 * many < beats.size(); ++i)
        off.push_back(std::abs((beats[i + 2 * many] - beats[i + many]) / (beats[i + many] - beats[i]) - 1.0));
    return kLeast * std::max(1.0, kFree / (middleOf(off) + 1e-9));
}

// The best way through the places in which the pattern may lie, and how far it is before all others that are not on the beat there.
void Witness::walk(const std::vector<std::array<double, kCells>> &signs, const Numbers &beats, double drift, Numbers &firm, std::vector<int> &later) const
{
    using Row = std::array<double, kCells>;
    const auto count = int64_t(beats.size());
    // Any change of place costs 1. Where a single step of the map, or those of a silence together, are longer or shorter than the
    // ones around them by a twelfth of a beat, the map has an edit or a stop there. To believe it costs as much; and that the
    // song goes on as it did, past that place, costs nothing. So in a silence nobody can say at which beat it was.
    const Numbers steps = stepsOf(beats);
    std::vector<int> jump(beats.size(), 0); // so many places the map goes on later
    Numbers stays(beats.size(), 0.0);
    for (int64_t i = 1, to = 1; i < count; i = to + 1) {
        for (to = i; to + 1 < count && silent_[size_t(to)]; ++to) { }
        if (silent_[size_t(to)])
            break; // to the end: it has no other side
        Numbers beside;
        for (int64_t k = 0; k < 4; ++k) {
            if (i - 2 - k >= 0)
                beside.push_back(steps[size_t(i - 2 - k)]);
            if (to + k < int64_t(steps.size()))
                beside.push_back(steps[size_t(to + k)]);
        }
        const double off = kCells * ((beats[size_t(to)] - beats[size_t(i - 1)]) / std::max(middleOf(beside), 1.0) - double(to - i + 1));
        jump[size_t(to)] = (int(std::lround(off)) % kCells + kCells) % kCells;
        stays[size_t(to)] = std::clamp(std::abs(off) - 1.0, 0.0, 1.0);
    }
    const auto on = [&](const Row &from, const Row &sign, int goesOn, double stay) {
        const double top = *std::max_element(from.begin(), from.end()) - 1.0;
        Row to;
        for (size_t c = 0; c < to.size(); ++c) {
            const size_t was = (c + size_t(goesOn)) % kCells;
            to[c] = sign[c] + std::max({ top, from[c] - stay, from[was], from[(was + 1) % kCells] - drift, from[(was + kCells - 1) % kCells] - drift });
        }
        return to;
    };
    std::vector<Row> before(beats.size()), behind(beats.size());
    before.front() = signs.front(), behind.back() = signs.back();
    for (size_t i = 1; i < beats.size(); ++i)
        before[i] = on(before[i - 1], signs[i], jump[i], stays[i]);
    for (size_t i = beats.size() - 1; i-- > 0;)
        behind[i] = on(behind[i + 1], signs[i], (kCells - jump[i + 1]) % kCells, stays[i + 1]);
    for (size_t i = 0; i < beats.size(); ++i) {
        double here = -1e300, other = -1e300, top = -1e300;
        for (int c = 0; c < kCells; ++c) {
            const double is = before[i][size_t(c)] + behind[i][size_t(c)] - signs[i][size_t(c)];
            (std::min(c, kCells - c) <= kOn ? here : other) = std::max(std::min(c, kCells - c) <= kOn ? here : other, is);
            if (is > top)
                top = is, later[i] = c;
        }
        firm[i] = here - other;
    }
}

// What has happened where the pattern lies aside. After an edit all of it does, nothing is left where it was, and it does not
// come back. A rhythm that is put beside a beat which goes on leaves something of the pattern there, or at least comes
// back to the very same clock. Then nobody can say where the beat was meanwhile, unless it was still heard.
// Nor can anybody where a first or last part lies on a division of the beat: people play there, before the band comes in on
// the beat, and the clock goes on without a break, as it does across a cut that happens to take out just so much. Only who cuts
// meets a place between the divisions, and with it breaks the clock.
Witness::Stretch::Kind Witness::kindOf(const Stretch &one, const std::vector<int> &later) const
{
    if (one.to - one.from < kStretch)
        return Stretch::Kind::Unknown;
    Cells all {};
    for (size_t i = one.from + size_t(kBeside); i + size_t(kBeside) < one.to; ++i)
        for (size_t c = 0; c < all.size(); ++c)
            all[c] += around_[i][c];
    // So much of the pattern on its old places and so much on the new ones come nearest to what is heard.
    Cells there;
    for (size_t c = 0; c < there.size(); ++c)
        there[c] = pattern_[c - c % kCells + (c % kCells + size_t(kCells - one.later)) % kCells];
    const double both = alike(there, pattern_, 0), length = alike(all, all, 0) + 1e-12;
    const double old = alike(all, pattern_, 0), fresh = alike(all, pattern_, one.later);
    const double left = std::max(old - both * fresh, 0.0), moved = std::max(fresh - both * old, 0.0);
    const double open = 1.0 - fresh * fresh / length, explained = (left * old + moved * fresh) / (1.0 - both * both + 1e-12) / length - (1.0 - open);
    const bool goesOn = left >= kLeft * (left + moved) && explained >= kTells * open;
    const auto apart = [](int a, int b) { const int is = std::abs(a - b); return std::min(is, kCells - is); };
    if (one.from > 0 && one.to < later.size() && apart(later[one.from - 1], later[one.to]) <= kOn)
        return goesOn ? Stretch::Kind::Beside : Stretch::Kind::Unknown;
    const auto liesOn = [&one](int parts) { // or next to it
        const int each = kCells / parts, off = one.later % each;
        return std::min(off, each - off) <= 1;
    };
    const auto struck = [this](int cell) { return pattern_[size_t(cell)] + pattern_[size_t(kCells + cell)] + pattern_[size_t(2 * kCells + cell)]; };
    // The song itself swings: between its beats it is struck hardest at a third, not at a half or a quarter.
    const bool thirds = std::max(struck(kCells / 3), struck(2 * kCells / 3)) >= std::max({ struck(kCells / 4), struck(kCells / 2), struck(3 * kCells / 4) });
    return goesOn || liesOn(4) || (thirds && liesOn(3)) ? Stretch::Kind::Unknown : Stretch::Kind::Edit;
}

Witness::Word Witness::hear(const Numbers &beats)
{
    const size_t count = beats.size();
    Word word;
    word.firm.assign(count, 0.0), word.here.assign(count, 0.0);
    look(beats);
    const double drift = driftOf(beats);
    std::vector<int> later(count, 0);
    std::vector<std::array<double, kCells>> signs(count);
    for (int again = 0; again < 3; ++again) {
        learn(later);
        for (size_t i = 0; i < count; ++i) {
            if (stop_.load())
                return word;
            for (int c = 0; c < kCells; ++c)
                signs[i][size_t(c)] = alike(around_[i], pattern_, c) / double(kBeside + 1); // beats that lie within what is heard with each
        }
        walk(signs, beats, drift, word.firm, later);
    }
    for (size_t i = 0; i < count; ++i) {
        double here = -1e300, other = -1e300;
        for (int c = 0; c < kCells; ++c)
            (std::min(c, kCells - c) <= kOn ? here : other) = std::max(std::min(c, kCells - c) <= kOn ? here : other, signs[i][size_t(c)]);
        word.here[i] = (here - other) * double(kBeside + 1);
    }
    for (size_t i = 0; drift >= 1.0 && i < count;) {
        Stretch one { i, i + 1, later[i] };
        while (one.to < count && later[one.to] == later[i])
            ++one.to;
        if (std::min(one.later, kCells - one.later) > kOn)
            one.kind = kindOf(one, later), word.aside.push_back(one);
        i = one.to;
    }
    std::array<double, kCells> struck {};
    for (auto range = pattern_.begin(); range != pattern_.end(); range += kCells) {
        const double least = *std::min_element(range, range + kCells);
        for (size_t c = 0; c < struck.size(); ++c)
            struck[c] += range[ptrdiff_t(c)] - least;
    }
    word.half = struck[kCells / 2] / (struck[0] + 1e-12);
    word.quarter = std::max(struck[kCells / 4], struck[3 * kCells / 4]) / (struck[0] + 1e-12);
    return word;
}

// One song.
class Search {
public:
    Search(const Onsets &onsets, const std::atomic<bool> &stop) : onsets_(onsets), stop_(stop), count_(onsets.jumps[0].size())
    {
        // Each range against its own last seconds, so that a quiet part says as much as a loud one.
        for (size_t r = 0; r < jumps_.size(); ++r) {
            const Numbers all(onsets.jumps[r].begin(), onsets.jumps[r].end()), usual = smoothed(all, 20);
            Numbers &is = jumps_[r], power(count_);
            is.resize(count_);
            for (size_t i = 0; i < count_; ++i)
                is[i] = std::max(all[i] - usual[i], 0.0), power[i] = is[i] * is[i];
            power = smoothed(power, 600);
            const double least = 0.1 * spreadOf(is) + 1e-6;
            for (size_t i = 0; i < count_; ++i)
                is[i] = std::min(is[i] / (std::sqrt(std::max(power[i], 0.0)) + least), 6.0);
        }
        Numbers all(count_);
        for (size_t i = 0; i < count_; ++i)
            all[i] = (1.3 * jumps_[0][i] + jumps_[1][i] + 0.8 * jumps_[2][i]) / 3.0;
        hits_ = blurred(all, { 0.25, 0.6, 1.0, 0.6, 0.25 });
        spread_ = spreadOf(hits_);
    }

    BeatMap find();

private:
    // Asked at every place, it looks at every 4,096th: twenty seconds of the song.
    bool isStopped(size_t at) const { return at % 4096 == 0 && stop_.load(); }
    double hit(double at) const { return hits_[size_t(std::clamp<int64_t>(std::llround(at), 0, int64_t(count_) - 1))]; }
    double near(size_t range, double at) const;
    double loudest(double at) const { return near(0, at) + near(1, at) + near(2, at); }
    Numbers clear(const Numbers &beats) const;

    std::vector<double> tempi(Numbers &all, Numbers &heard) const;
    Numbers even(double tempo) const;
    Numbers loose(const std::vector<double> &tempi, double times) const;
    Numbers walk(double tempo) const;
    Numbers filled(Numbers beats) const;
    void outside(Numbers &beats) const;
    Numbers shifted(const Numbers &beats, double free) const;
    static Numbers straight(const Numbers &beats, const Numbers &weights, double reach);
    Numbers follow(Numbers beats, double reach) const;
    Numbers polished(Numbers beats) const;
    enum class Fit { Straight, PhaseSlip };
    bool clockwork(Numbers &beats, Fit fit) const;
    double meets(const Numbers &grid, double step) const;
    bool slipped(const Numbers &beats, const Numbers &weights, double &step, double &b) const;
    void weigh(Rival &rival) const;
    void bars(Rival &rival) const;
    bool patch(Rival &best, const std::vector<Rival> &all) const;
    bool edited(Rival &best, const std::vector<Witness::Stretch> &aside) const;
    bool leads(const Rival &best, int every) const;

    const Onsets &onsets_;
    const std::atomic<bool> &stop_;
    const size_t count_;
    std::array<Numbers, 3> jumps_;
    Numbers hits_, heard_; // where something is hit; and how much there is to go by
    double spread_ = 0.0;
};

double Search::near(size_t range, double at) const
{
    const auto here = int64_t(std::llround(at)), last = int64_t(count_) - 1;
    double most = 0.0;
    for (int64_t i = std::clamp<int64_t>(here - 5, 0, last); i <= std::clamp<int64_t>(here + 5, 0, last); ++i)
        most = std::max(most, jumps_[range][size_t(i)]);
    return most;
}

// How far the sound on each beat and the eight to either side of it stands out from that between them.
Numbers Search::clear(const Numbers &beats) const
{
    constexpr int kBeside = 8, kParts = 24;
    const auto count = int64_t(beats.size());
    Numbers on(beats.size()), all(beats.size()), out(beats.size());
    for (int64_t i = 0; i < count; ++i) {
        const double step = (beats[size_t(std::min(i + 1, count - 1))] - beats[size_t(std::max<int64_t>(i - 1, 0))]) / (i > 0 && i + 1 < count ? 2.0 : 1.0);
        on[size_t(i)] = hit(beats[size_t(i)]);
        for (int part = 0; part < kParts; ++part)
            all[size_t(i)] += hit(beats[size_t(i)] + step * part / kParts) / kParts;
    }
    std::array<double, 2 * kBeside + 1> weights;
    double sum = 0.0, squares = 0.0;
    for (size_t i = 0; i < weights.size(); ++i)
        sum += weights[i] = 0.5 - 0.5 * std::cos(2.0 * kPi * double(i + 1) / double(weights.size() + 1));
    for (double &weight : weights)
        weight /= sum, squares += weight * weight;
    for (int64_t i = 0; i < count; ++i) {
        for (int64_t k = -kBeside; k <= kBeside; ++k) {
            const auto at = size_t(std::clamp<int64_t>(i + k, 0, count - 1));
            out[size_t(i)] += weights[size_t(k + kBeside)] * (on[at] - all[at]);
        }
        out[size_t(i)] /= std::sqrt(squares) * spread_ + 1e-9;
    }
    return out;
}

// How well each tempo repeats around every second: the tempo's way through the song, how likely each is in all of it, and
// how much is heard.
std::vector<double> Search::tempi(Numbers &all, Numbers &heard) const
{
    constexpr int64_t kWindow = int64_t(12 * kPlaces), kEach = int64_t(kPlaces);
    const Fourier fourier(8192);
    Numbers sound(count_);
    for (size_t i = 0; i < count_; ++i)
        sound[i] = (jumps_[0][i] + jumps_[1][i] + jumps_[2][i]) / 3.0;
    sound = blurred(sound, { 0.146447, 0.5, 0.853553, 1.0, 0.853553, 0.5, 0.146447 });
    const double mean = meanOf(sound);
    const size_t seconds = std::max(count_ / size_t(kEach), size_t(1));
    std::vector<Numbers> table(seconds, Numbers(kTempi));
    Numbers work(2 * fourier.size), room(2 * fourier.size), alike(size_t(kWindow) + 1), how(seconds);
    all.assign(kTempi, 0.0);
    for (size_t s = 0; s < seconds && !stop_.load(); ++s) {
        std::fill(work.begin(), work.end(), 0.0);
        for (int64_t i = 0; i < kWindow; ++i)
            if (const int64_t at = int64_t(s) * kEach + i - kWindow / 2; at >= 0 && at < int64_t(count_))
                work[size_t(2 * i)] = (sound[size_t(at)] - mean) * (0.5 - 0.5 * std::cos(2.0 * kPi * double(i) / double(kWindow - 1)));
        fourier.transform(work, room);
        for (size_t k = 0; k < fourier.size; ++k)
            work[2 * k] = work[2 * k] * work[2 * k] + work[2 * k + 1] * work[2 * k + 1], work[2 * k + 1] = 0.0;
        fourier.transform(work, room);
        for (size_t i = 0; i < size_t(kWindow); ++i)
            alike[i] = work[2 * i] / (work[0] + 1e-9);
        alike[size_t(kWindow)] = 0.0;
        for (size_t t = 0; t < kTempi; ++t) {
            const double lag = kMinute / tempoOf(t);
            constexpr double kWeights[] = { 1.0, 0.8, 0.5, 0.8 };
            for (int m = 0; m < 4; ++m)
                table[s][t] += lag * (m + 1) < double(kWindow - 1) ? kWeights[m] * between(alike, lag * (m + 1)) / 3.1 : 0.0;
            all[t] += table[s][t] / double(seconds);
        }
        how[s] = std::max(*std::max_element(table[s].begin(), table[s].end()), 0.0);
    }
    Numbers best(kTempi);
    std::vector<Came> before;
    for (size_t s = 0; s < seconds && !stop_.load(); ++s) {
        Numbers now(kTempi);
        Came from(kTempi, 0);
        for (size_t t = 0; t < kTempi; ++t) {
            const double away = std::log2(tempoOf(t) / 115.0) / 0.9;
            double most = s ? -1e300 : 0.0;
            for (size_t k = 0; s && k < kTempi; ++k)
                if (const double way = best[k] - std::min(0.8 * std::abs(double(k) - double(t)), 8.0); way > most)
                    most = way, from[t] = uint16_t(k);
            now[t] = most + 10.0 * table[s][t] - 0.5 * away * away * std::min(3.0 * how[s], 0.8);
        }
        best = std::move(now);
        if (s)
            before.push_back(std::move(from));
    }
    std::vector<double> out;
    for (const size_t t : back(before, best))
        out.push_back(tempoOf(t));
    const double most = std::max(hundredth(how, 90.0), 0.02);
    heard.resize(count_);
    for (size_t i = 0; i < count_; ++i)
        heard[i] = std::clamp(between(how, double(i) / double(kEach)) / most, 0.03, 1.0);
    return out;
}

// Beats of one tempo.
Numbers Search::even(double tempo) const
{
    Numbers out;
    for (double at = 0.0; at < double(count_); at += kMinute / tempo)
        out.push_back(at);
    return out;
}

// Beats that go from hit to hit, near the tempo of each second.
Numbers Search::loose(const std::vector<double> &tempi, double times) const
{
    constexpr double kStiff = 400.0;
    Numbers score = hits_, costs;
    std::vector<int32_t> from(count_, -1);
    double step = 0.0;
    int64_t least = 0, most = 0;
    for (int64_t t = 0; t < int64_t(count_); ++t) {
        if (isStopped(size_t(t)))
            return {};
        if (const double is = kMinute / (tempi[std::min(size_t(double(t) / kPlaces), tempi.size() - 1)] * times); is != step) {
            step = is, least = int64_t(std::ceil(0.7 * step)), most = int64_t(1.35 * step);
            costs.assign(size_t(most) + 1, 0.0);
            for (int64_t k = least; k <= most; ++k)
                costs[size_t(k)] = kStiff * std::pow(std::log(double(k) / step), 2.0);
        }
        double best = -1e300;
        for (int64_t k = std::min(most, t); k >= least; --k)
            if (const double way = score[size_t(t - k)] - costs[size_t(k)]; way > best)
                best = way, from[size_t(t)] = int32_t(t - k);
        if (from[size_t(t)] >= 0)
            score[size_t(t)] += best;
    }
    const auto last = ptrdiff_t(std::min(size_t(1.2 * step), count_));
    Numbers out;
    for (auto t = int32_t(std::max_element(score.end() - last, score.end()) - score.begin()); t >= 0; t = from[size_t(t)])
        out.push_back(double(t));
    std::reverse(out.begin(), out.end());
    return out;
}

// The same as a player does it: every place may be a beat, and the tempo itself goes a little way from beat to beat.
Numbers Search::walk(double tempo) const
{
    constexpr double kStiff = 2000.0;
    constexpr int kFar = 12; // places that a beat may be longer or shorter than the last
    const double middle = kMinute / tempo;
    const auto shortest = int(middle * (1.0 - kPlayer)), states = int(middle * (1.0 + kPlayer)) + 2 - shortest, longest = shortest + states - 1;
    if (int64_t(count_) <= 2 * longest)
        return {};
    const size_t ring = size_t(longest) + 1;
    std::vector<float> score(ring * size_t(states)), costs(size_t(states) * size_t(2 * kFar + 1));
    std::vector<uint8_t> from(count_ * size_t(states));
    for (int k = 0; k < states; ++k)
        for (int d = -kFar; d <= kFar; ++d)
            if (k + d >= 0 && k + d < states)
                costs[size_t(k * (2 * kFar + 1) + d + kFar)] = float(kStiff * std::pow(std::log(double(shortest + k) / double(shortest + k + d)), 2.0));
    std::vector<float> before(size_t(states), 0.0f);
    for (size_t t = 0; t < count_; ++t) {
        if (isStopped(t))
            return {};
        float *const now = score.data() + t % ring * size_t(states);
        const auto hit = float(hits_[t]);
        if (t < size_t(longest)) {
            std::fill_n(now, states, hit);
            continue;
        }
        for (int k = 0; k < states; ++k)
            before[size_t(k)] = score[(t - size_t(shortest + k)) % ring * size_t(states) + size_t(k)];
        for (int k = 0; k < states; ++k) {
            const float *const cost = costs.data() + k * (2 * kFar + 1) + kFar;
            float best = -1e30f;
            int which = k;
            for (int i = std::max(k - kFar, 0); i <= std::min(k + kFar, states - 1); ++i)
                if (const float way = before[size_t(i)] - cost[i - k]; way > best)
                    best = way, which = i;
            now[k] = hit + best;
            from[t * size_t(states) + size_t(k)] = uint8_t(which);
        }
    }
    size_t at = count_ - 1, state = 0;
    float best = -1e30f;
    for (size_t t = count_ - size_t(longest); t < count_; ++t)
        for (size_t k = 0; k < size_t(states); ++k)
            if (const float is = score[t % ring * size_t(states) + k]; is > best)
                best = is, at = t, state = k;
    Numbers out { double(at) };
    while (at >= size_t(longest)) {
        // The beat before lies a step of the state that this one came from behind it.
        const size_t came = from[at * size_t(states) + state];
        at -= size_t(shortest) + came;
        state = came;
        out.push_back(double(at));
    }
    std::reverse(out.begin(), out.end());
    return out;
}

// Beats up to both ends.
// None before the song begins and none behind its end, where a beat that is moved to its sound may come to lie.
void Search::outside(Numbers &beats) const
{
    std::erase_if(beats, [this](double at) { return at < 0.0 || at >= double(count_); });
}

Numbers Search::filled(Numbers beats) const
{
    Numbers some;
    for (size_t i = 0; i < beats.size(); ++i)
        if (i == 0 || beats[i] - beats[i - 1] > 10.0)
            some.push_back(beats[i]);
    if (some.size() > 6) {
        const double first = middleOf(stepsOf({ some.begin(), some.begin() + 6 })), last = middleOf(stepsOf({ some.end() - 6, some.end() }));
        Numbers before;
        for (double at = some.front() - first; at > 0.0; at -= first)
            before.push_back(at);
        some.insert(some.begin(), before.rbegin(), before.rend());
        for (double at = some.back() + last; at < double(count_); at += last)
            some.push_back(at);
    }
    outside(some);
    return some;
}

// The beats moved to the sound. Each may lie anywhere around where it was, and one that goes another way than the last pays.
Numbers Search::shifted(const Numbers &beats, double free) const
{
    constexpr double kLeap = 14.0;
    const size_t count = beats.size();
    Numbers steps = stepsOf(beats);
    steps.push_back(steps.back());
    const auto states = size_t(std::max(middleOf(steps), 2.0));
    const auto half = double(states / 2);
    Numbers best(states), came(states);
    std::vector<uint16_t> which(states);
    std::vector<Came> before;
    const auto sound = [&](size_t i, size_t s) {
        const double weight = heard_[size_t(std::clamp(beats[i], 0.0, double(count_ - 1)))];
        return weight * hit(beats[i] + (double(s) - half) * steps[i] / double(states));
    };
    for (size_t s = 0; s < states; ++s)
        best[s] = sound(0, s);
    for (size_t i = 1; i < count; ++i) {
        const auto top = size_t(std::max_element(best.begin(), best.end()) - best.begin());
        came = best;
        std::iota(which.begin(), which.end(), uint16_t(0));
        // The states lie in a circle. Twice around, there and back, every one has heard of every other.
        for (size_t k = 1; k < 2 * states; ++k)
            if (const size_t s = k % states, one = (k - 1) % states; came[one] - free > came[s])
                came[s] = came[one] - free, which[s] = which[one];
        for (size_t k = 2 * states - 1; k-- > 0;)
            if (const size_t s = k % states, one = (k + 1) % states; came[one] - free > came[s])
                came[s] = came[one] - free, which[s] = which[one];
        for (size_t s = 0; s < states; ++s) {
            if (best[top] - kLeap > came[s])
                came[s] = best[top] - kLeap, which[s] = uint16_t(top);
            came[s] += sound(i, s);
        }
        best.swap(came);
        before.push_back(which);
    }
    Numbers out(count);
    double turns = 0.0, last = 0.0;
    const std::vector<size_t> way = back(before, best);
    for (size_t i = 0; i < count; ++i) {
        const double is = (double(way[i]) - half) / double(states); // of a step. It goes on from where the last one was
        turns -= i ? std::round(is + turns - last) : 0.0;
        last = is + turns;
        out[i] = beats[i] + last * steps[i];
    }
    return out;
}

// Each beat on a line through its neighbours, where those count that are heard: so a quiet part goes on as the nearest
// loud one does.
Numbers Search::straight(const Numbers &beats, const Numbers &weights, double reach)
{
    const auto count = int64_t(beats.size()), far = int64_t(15.0 * reach);
    Numbers fade(size_t(far) + 1), out(beats.size());
    for (size_t i = 0; i < fade.size(); ++i)
        fade[i] = std::exp(-double(i) / reach);
    for (int64_t i = 0; i < count; ++i) {
        double all = 0.0, k1 = 0.0, b1 = 0.0, k2 = 0.0, kb = 0.0;
        for (int64_t k = std::max<int64_t>(i - far, 0); k <= std::min(i + far, count - 1); ++k) {
            const double weight = fade[size_t(std::abs(k - i))] * weights[size_t(k)], x = double(k - i), y = beats[size_t(k)] - beats[size_t(i)];
            all += weight, k1 += weight * x, b1 += weight * y, k2 += weight * x * x, kb += weight * x * y;
        }
        k1 /= all, b1 /= all;
        out[size_t(i)] = beats[size_t(i)] + b1 - (kb - all * k1 * b1) / (k2 - all * k1 * k1 + 1e-9) * k1;
    }
    return out;
}

Numbers Search::follow(Numbers beats, double reach) const
{
    for (const double free : { 0.35, 0.6, 1.0 }) {
        if (beats.size() < kFewest || stop_.load())
            return {};
        Numbers weights;
        for (const double at : beats)
            weights.push_back(heard_[size_t(at)]);
        beats = shifted(beats, free);
        const Numbers is = clear(beats);
        const double most = std::max(hundredth(is, 90.0), 2.0);
        for (size_t i = 0; i < beats.size(); ++i)
            weights[i] = std::pow(std::clamp(is[i] / most, 0.02, 1.0) * weights[i], 2.0) + 1e-6;
        beats = filled(straight(beats, weights, reach));
    }
    return beats;
}

// A song that is played by hand, or one that changes: each beat goes to its own sound, and its nearest neighbours with it.
Numbers Search::polished(Numbers beats) const
{
    for (const double reach : { 3.0, 1.6 }) {
        Numbers top(beats.size()), weights(beats.size());
        for (size_t i = 0; i < beats.size(); ++i) {
            top[i] = -1e300;
            int to = 0;
            for (int d = -8; d <= 8; ++d)
                if (const double is = hit(std::nearbyint(beats[i]) + d) - 0.04 * std::abs(d); is > top[i])
                    top[i] = is, to = d;
            beats[i] += to;
        }
        const double most = hundredth(top, 80.0) + 1e-9;
        for (size_t i = 0; i < beats.size(); ++i)
            weights[i] = std::pow(std::clamp(top[i] / most, 0.02, 1.0), 2.0);
        beats = straight(beats, weights, reach);
        outside(beats);
    }
    return beats;
}

// How much of what stands out around the beats of a clock lies on them, stretch by stretch. A song that is played by hand
// leaves them for a while; one that goes by a clock does not, however loud it is beside them.
double Search::meets(const Numbers &grid, double step) const
{
    const int reach = int(step / 5.0);
    double on = 0.0, all = 1e-9;
    for (size_t i = 0; i + kStretch <= grid.size(); i += kStretch / 2) {
        double top = -1.0, mean = 0.0;
        int at = 0;
        for (int d = -reach; d <= reach; ++d) {
            double sum = 0.0;
            for (size_t n = i; n < i + kStretch; ++n)
                sum += hit(grid[n] + d);
            mean += sum / (2 * reach + 1);
            if (sum > top)
                top = sum, at = d;
        }
        all += top - mean, on += std::abs(at) <= 4 ? top - mean : 0.0;
    }
    return on / all;
}

// A run of beats locked to a different subdivision can bend a line through the whole song.
// Accept a shared period only with a sustained displacement and independent support on the main phase.
bool Search::slipped(const Numbers &beats, const Numbers &weights, double &step, double &b) const
{
    const size_t count = beats.size();
    if (count < 2 * kStretch)
        return false;
    const double usual = middleOf(stepsOf(beats));
    if (!(usual > 10.0))
        return false;
    // The clock on which most beats lie, or a quarter, a half or three quarters aside of it. Those would bend a line
    // through all of them.
    double top = -1.0;
    // Keep the period resolution over the full duration, but bound the work per trial even for hour-long sets.
    // One representative per equal interval for the search. All beats vote on phase and validate the result.
    const size_t samples = std::min(count, size_t(256));
    for (size_t trial = 0; trial <= count; ++trial) {
        if (stop_.load())
            return false;
        const double each = usual * (0.99 + 0.02 * double(trial) / double(count));
        double re = 0.0, im = 0.0;
        for (size_t j = 0; j < samples; ++j) {
            const size_t i = j * (count - 1) / (samples - 1);
            const double turn = 2.0 * kPi * kAside * beats[i] / each;
            re += weights[i] * std::cos(turn), im += weights[i] * std::sin(turn);
        }
        if (const double sum = re * re + im * im; sum > top)
            top = sum, step = each, b = std::atan2(im, re) / (2.0 * kPi * kAside) * each;
    }
    std::array<double, kAside> parts {};
    for (size_t i = 0; i < count; ++i) {
        const double part = (beats[i] - b) / step;
        parts[size_t(std::lround((part - std::floor(part)) * kAside)) % kAside] += weights[i];
    }
    b += step * double(std::max_element(parts.begin(), parts.end()) - parts.begin()) / kAside;
    size_t on = 0, aligned = 0, run = 0, longest = 0;
    int previous = 0;
    for (const double at : beats) {
        const double phase = (at - b) * kAside / step;
        const int nearest = int(std::lround(phase));
        const int part = std::abs(phase - nearest) <= 0.2 ? (nearest % kAside + kAside) % kAside : -1;
        aligned += part >= 0;
        on += part == 0;
        run = part > 0 ? (part == previous ? run + 1 : 1) : 0;
        longest = std::max(longest, run);
        previous = part;
    }
    return longest >= kStretch && on * 2 >= count && double(aligned) >= 0.85 * double(count);
}

// Whether all that is clearly heard goes by one clock. Then all of the song does.
bool Search::clockwork(Numbers &beats, Fit fit) const
{
    const Numbers is = clear(beats);
    const double most = std::max(hundredth(is, 90.0), 2.0);
    const size_t count = beats.size();
    Numbers weights(count);
    for (size_t i = 0; i < count; ++i)
        weights[i] = std::pow(std::clamp(is[i] / most, 0.0, 1.0), 3.0);
    double k = 0.0, b = 0.0, step = 0.0;
    const bool shifted = fit == Fit::PhaseSlip;
    if (shifted && !slipped(beats, weights, step, b))
        return false;
    for (int again = 0; !shifted && again < 4; ++again) {
        double all = 1e-9, kk = 0.0, kb = 0.0, off = 0.0;
        k = b = 0.0;
        for (size_t i = 0; i < count; ++i)
            all += weights[i], k += weights[i] * double(i), b += weights[i] * beats[i];
        k /= all, b /= all;
        for (size_t i = 0; i < count; ++i)
            kk += weights[i] * (double(i) - k) * (double(i) - k), kb += weights[i] * (double(i) - k) * (beats[i] - b);
        step = kb / (kk + 1e-9 * all);
        const auto offOf = [&](size_t i) { return beats[i] - b - step * (double(i) - k); };
        for (size_t i = 0; i < count; ++i)
            off += weights[i] * offOf(i) * offOf(i);
        const double far = std::max(3.0 * std::sqrt(off / all), 3.0);
        for (size_t i = 0; i < count; ++i)
            weights[i] *= std::abs(offOf(i)) < far ? 1.0 : 0.0;
    }
    if (!(step > 10.0))
        return false;
    // So finely that the last beat is met too.
    double best = -1e300, first = 0.0, each = step;
    for (int i = -6; i <= 6; ++i) {
        const double is_ = step * (1.0 + 1.5 * i / double(count_)), from = std::fmod(std::fmod(b - is_ * k, is_) + is_, is_);
        const auto many = int((double(count_) - 6.0 - from) / is_);
        for (int d = -8; d <= 8; ++d) {
            double sum = 0.0;
            for (int n = 0; n < many; ++n)
                sum += between(hits_, from + 0.5 * d + n * is_);
            if (many > 0 && sum / many > best)
                best = sum / many, first = from + 0.5 * d, each = is_;
        }
    }
    Numbers grid;
    for (int n = 0; first + n * each <= double(count_) - 1.0; ++n)
        if (first + n * each >= 0.0)
            grid.push_back(first + n * each);
    if (grid.size() < kFewest)
        return false;
    const auto strong = [this](const Numbers &all) {
        Numbers some = clear(all);
        const size_t top = std::min(std::max(some.size() / 3, size_t(8)), some.size());
        std::partial_sort(some.begin(), some.begin() + ptrdiff_t(top), some.end(), std::greater<>());
        return std::accumulate(some.begin(), some.begin() + ptrdiff_t(top), 0.0) / double(top);
    };
    if (strong(grid) <= 0.93 * strong(beats) && !(shifted && meets(grid, each) >= kMeets && middleOf(clear(grid)) >= kHeld * middleOf(is)))
        return false;
    beats = std::move(grid);
    return true;
}

// How likely these beats are the song's.
void Search::weigh(Rival &rival) const
{
    const Numbers &beats = rival.beats, is = clear(beats);
    const size_t count = beats.size();
    std::array<Numbers, 3> on;
    Numbers all(count);
    for (size_t i = 0; i < count; ++i)
        for (size_t r = 0; r < 3; ++r)
            on[r].push_back(near(r, beats[i])), all[i] += on[r].back();
    const double most = meanOf(all) + 1e-9;
    // Between two beats, that part of the way on.
    const auto beside = [&](double part, auto &&sound) {
        double sum = 0.0;
        for (size_t i = 0; i + 1 < count; ++i)
            sum += sound(beats[i] + part * (beats[i + 1] - beats[i]));
        return sum / double(count - 1);
    };
    const auto loud = [this](double at) { return loudest(at); };
    const auto everyOf = [](const Numbers &from, size_t first, size_t step) {
        double sum = 0.0, many = 0.0;
        for (size_t i = first; i < from.size(); i += step)
            sum += from[i], many += 1.0;
        return sum / std::max(many, 1.0);
    };
    const auto evenness = [&](size_t step) {
        double least = 1e300, top = 1e-9;
        for (size_t r = 0; r < step; ++r)
            least = std::min(least, everyOf(all, r, step)), top = std::max(top, everyOf(all, r, step));
        return least / top;
    };
    // At the right speed the kick and the snare take turns.
    const auto turnsOf = [&] {
        const auto side = [&](const Numbers &from) {
            const double one = everyOf(from, 0, 2), two = everyOf(from, 1, 2);
            return (one - two) / (one + two + 1e-9);
        };
        const double both = side(on[0]) * side(on[1]);
        return both < 0.0 ? std::sqrt(-both) : 0.0;
    };
    const double middle = middleOf(is);
    double low = 0.0;
    for (const double one : is)
        low += std::min(one, middle) / double(count);
    rival.stands = std::max({ (middle + low) / 2.0, 0.8 * hundredth(is, 75.0), 0.01 });
    rival.tempo = tempoOf(beats);
    rival.every = evenness(2);
    const double third = evenness(3), thirds = std::min(beside(1.0 / 3.0, loud), beside(2.0 / 3.0, loud)) / most;
    // The bass has the last word over what is loud between the beats.
    const double under = std::min(beside(0.5, loud) / most, 0.35 + beside(0.5, [this](double at) { return near(0, at); }) / (meanOf(on[0]) + 1e-9));
    rival.turns = turnsOf();
    const double away = std::log2(rival.tempo / kUsual) / (rival.tempo < kUsual ? 0.6 : 0.85);
    rival.odds = rival.stands * (1.0 + 4.0 * std::min(rival.turns, 0.3)) * (std::exp(-0.5 * away * away) + 0.03)
        * std::clamp((rival.every - 0.2) / 0.3, 0.12, 1.0)                                                       // no empty every other beat,
        * std::clamp((third - 0.35) / 0.3, 0.15, 1.0)                                                            // nor every third,
        * std::clamp((1.1 - under) / 0.25, 0.2, 1.0)                                                             // not as much between them
        * std::clamp(1.0 - 1.8 * std::max(thirds - std::max(under, 0.4), 0.0), 0.15, 1.0);                       // nor at their thirds
}

// Which beats begin a bar: there the notes and the bass change.
void Search::bars(Rival &rival) const
{
    const Numbers &beats = rival.beats;
    const auto count = int64_t(beats.size()), places = int64_t(onsets_.chords.size());
    std::vector<int64_t> at;
    for (const double beat : beats)
        at.push_back(std::llround(beat / Onsets::kPerNotes));
    at.push_back(std::min(at.back() + int64_t(std::llround(middleOf(stepsOf(beats)) / Onsets::kPerNotes)), places));
    Numbers sum(beats.size());
    const auto add = [&](const Numbers &is, double weight) {
        const double mean = meanOf(is), spread = spreadOf(is) + 1e-9;
        for (size_t i = 0; i < is.size(); ++i)
            sum[i] += weight * std::min((is[i] - mean) / spread, 3.0);
    };
    using Notes = std::array<double, 12>;
    const auto lengthOf = [](const Notes &is) { return std::sqrt(std::inner_product(is.begin(), is.end(), is.begin(), 0.0)); };
    for (const std::vector<Onsets::Notes> *from : { &onsets_.chords, &onsets_.bass }) {
        std::vector<Notes> notes(beats.size());
        double loudest = 0.0;
        for (int64_t i = 0; i < count; ++i) {
            const int64_t first = at[size_t(i)] + 2, last = std::min(std::max(at[size_t(i + 1)], at[size_t(i)] + 3), places);
            for (int64_t k = first; k < last; ++k)
                for (size_t n = 0; n < 12; ++n)
                    notes[size_t(i)][n] += (*from)[size_t(k)][n] / double(last - first);
            loudest = std::max(loudest, lengthOf(notes[size_t(i)]));
        }
        for (Notes &one : notes) {
            const double length = lengthOf(one) + 1e-3 * loudest + 1e-9;
            for (double &note : one)
                note /= length;
        }
        for (const auto &[many, weight] : { std::pair { 1, 1.0 }, { 2, 1.2 }, { 4, 1.2 }, { 8, 1.0 } }) {
            Numbers is(beats.size());
            for (int64_t i = many; i <= count - many; ++i) {
                Notes before {}, behind {};
                for (int64_t k = 0; k < many; ++k)
                    for (size_t n = 0; n < 12; ++n)
                        before[n] += notes[size_t(i - 1 - k)][n], behind[n] += notes[size_t(i + k)][n];
                is[size_t(i)] = 1.0 - std::inner_product(before.begin(), before.end(), behind.begin(), 0.0) / (lengthOf(before) * lengthOf(behind) + 1e-9);
            }
            add(is, weight);
        }
    }
    Numbers low;
    for (const double beat : beats)
        low.push_back(near(0, beat));
    add(low, 0.8);

    double best = -1e300;
    for (const int bar : { 4, 3 }) {
        Numbers each(size_t(bar), 0.0);
        for (int r = 0; r < bar; ++r) {
            double many = 0.0;
            for (size_t i = size_t(r); i < sum.size(); i += size_t(bar))
                each[size_t(r)] += sum[i], many += 1.0;
            each[size_t(r)] /= many;
        }
        std::sort(each.begin(), each.end(), std::greater<>());
        const double sure = std::sqrt(double(count) / bar);
        if (const double is = each[0] * sure * (bar == 4 ? 1.0 : 0.8); is > best)
            best = is, rival.bar = bar, rival.gap = (each[0] - each[1]) * sure / (spreadOf(sum) + 1e-9);
    }
    // Where in the bar each beat is. The count may slip, at a price: some players add a beat.
    const auto bar = size_t(rival.bar);
    const double slip = rival.clock ? 90.0 : 30.0;
    Numbers way(bar, 0.0);
    way[0] = sum[0];
    std::vector<Came> before;
    for (size_t i = 1; i < sum.size(); ++i) {
        const auto top = size_t(std::max_element(way.begin(), way.end()) - way.begin());
        Numbers now(bar);
        Came from(bar);
        for (size_t s = 0; s < bar; ++s) {
            const size_t one = (s + bar - 1) % bar;
            const bool slips = way[one] < way[top] - slip;
            now[s] = slips ? way[top] - slip : way[one], from[s] = uint16_t(slips ? top : one);
        }
        now[0] += sum[i];
        way = std::move(now);
        before.push_back(std::move(from));
    }
    rival.places.clear();
    for (const size_t place : back(before, way))
        rival.places.push_back(int(place));
}

// Another tempo for a part of the song, where that is heard and the best one is not.
bool Search::patch(Rival &best, const std::vector<Rival> &all) const
{
    const size_t seconds = count_ / size_t(kPlaces);
    if (best.beats.size() < 40 || seconds < 2)
        return false;
    constexpr double kPrice = 24.0;
    std::vector<Numbers> table;
    size_t own = 0;
    double alone = 0.0;
    for (const Rival &one : all) {
        const Numbers is = clear(one.beats);
        const double part = one.odds / best.odds * best.stands / one.stands;
        const bool other = kin(one, best) && std::abs(one.tempo / best.tempo - 1.0) > 0.3; // the same beats at another speed
        Numbers row;
        for (size_t s = 0, i = 0; s < seconds; ++s) {
            const double at = double(s) * kPlaces;
            while (i + 1 < one.beats.size() && one.beats[i + 1] <= at)
                ++i;
            const double here = std::clamp(is[i], 0.0, 12.0), next = std::clamp(is[std::min(i + 1, is.size() - 1)], 0.0, 12.0);
            const double way = i + 1 < one.beats.size() ? std::clamp((at - one.beats[i]) / (one.beats[i + 1] - one.beats[i]), 0.0, 1.0) : 0.0;
            row.push_back((here + way * (next - here)) * (other ? 0.0 : part > 0.6 ? 1.0 : part));
        }
        if (one.odds == best.odds && one.beats == best.beats)
            own = table.size(), alone = std::accumulate(row.begin(), row.end(), 0.0);
        table.push_back(std::move(row));
    }
    Numbers now(table.size());
    for (size_t i = 0; i < table.size(); ++i)
        now[i] = table[i][0] - (i == own ? 0.0 : kPrice / 2.0);
    std::vector<Came> before;
    for (size_t s = 1; s < seconds; ++s) {
        const auto top = size_t(std::max_element(now.begin(), now.end()) - now.begin());
        const double most = now[top] - kPrice;
        Came from(table.size());
        for (size_t i = 0; i < table.size(); ++i)
            from[i] = uint16_t(now[i] < most ? top : i), now[i] = std::max(now[i], most) + table[i][s];
        before.push_back(std::move(from));
    }
    const double most = *std::max_element(now.begin(), now.end());
    const std::vector<size_t> way = back(before, now);
    if (most < alone * (best.clock ? 1.12 : 1.02) || std::all_of(way.begin(), way.end(), [&](size_t i) { return i == way[0]; }))
        return false;
    Numbers beats;
    for (size_t s = 0; s < seconds;) {
        size_t end = s;
        while (end < seconds && way[end] == way[s])
            ++end;
        const Numbers &from = all[way[s]].beats;
        const double least = beats.empty() ? -1.0 : beats.back() + 0.6 * middleOf(stepsOf(from));
        for (const double at : from)
            if (at >= double(s) * kPlaces && at > least && (end == seconds || at < double(end) * kPlaces))
                beats.push_back(at);
        s = end;
    }
    best.beats = std::move(beats);
    best.clock = false;
    return true;
}

// The beats moved to where the song goes on behind an edit, or came from before it.
bool Search::edited(Rival &best, const std::vector<Witness::Stretch> &aside) const
{
    const double step = middleOf(stepsOf(best.beats));
    Numbers beats = best.beats;
    bool any = false;
    for (const Witness::Stretch &one : aside) {
        if (one.kind != Witness::Stretch::Kind::Edit)
            continue;
        // Where two parts meet a step is longer, never shorter.
        const double by = step * double(one.from > 0 ? one.later : one.later - Witness::kCells) / Witness::kCells;
        double most = -1e300, finer = 0.0;
        for (int d = -12; d <= 12; ++d) {
            double sum = -1e-6 * std::abs(d);
            for (size_t i = one.from; i < one.to; ++i)
                sum += between(hits_, std::clamp(beats[i] + by + 0.5 * d, 0.0, double(count_ - 1)));
            if (sum > most)
                most = sum, finer = 0.5 * d;
        }
        for (size_t i = one.from; i < one.to; ++i)
            beats[i] += by + finer;
        any = true;
    }
    if (!any)
        return false;
    Numbers kept;
    for (const double at : beats)
        if (kept.empty() || at - kept.back() > 0.6 * step)
            kept.push_back(at);
    Rival after;
    after.beats = filled(std::move(kept));
    weigh(after), bars(after); // a bar may begin anew where two parts meet
    after.clock = best.clock;
    best = std::move(after);
    return true;
}

// Whether the beats that begin every so many are struck harder than the others, in the bass or in the middle. Else as much speaks
// for a pulse on those.
bool Search::leads(const Rival &best, int every) const
{
    constexpr double kLeads = 1.15;
    for (const size_t range : { size_t(0), size_t(1) }) {
        std::array<double, 3> sum {}, many {};
        for (size_t i = 0; i < best.beats.size(); ++i) {
            const auto set = size_t(best.places[i] % every);
            sum[set] += near(range, best.beats[i]), many[set] += 1.0;
        }
        const auto struck = [&](size_t set) { return sum[set] / std::max(many[set], 1.0); };
        if (struck(0) > kLeads * std::max(struck(1), struck(2)))
            return true;
    }
    return false;
}

BeatMap Search::find()
{
    Numbers likely;
    const std::vector<double> song = tempi(likely, heard_);
    // The likeliest tempi and what may be mistaken for them.
    std::vector<size_t> peaks;
    for (size_t t = 1; t + 1 < kTempi; ++t)
        if (likely[t] >= likely[t - 1] && likely[t] >= likely[t + 1])
            peaks.push_back(t);
    std::stable_sort(peaks.begin(), peaks.end(), [&](size_t one, size_t two) { return likely[one] > likely[two]; });
    peaks.resize(std::min(peaks.size(), size_t(5)));
    constexpr double kLeast = 46.0, kMost = 224.0;
    std::vector<double> tried;
    for (const size_t peak : peaks)
        for (const double times : { 1.0, 0.5, 2.0, 1.5, 3.0 }) {
            const double tempo = tempoOf(peak) * times;
            if (tempo > kLeast && tempo < kMost && std::none_of(tried.begin(), tried.end(), [&](double one) { return std::abs(std::log2(tempo / one)) <= 0.02; }))
                tried.push_back(tempo);
        }
    std::vector<Rival> all;
    const auto enter = [&](Numbers beats) {
        if (beats.size() < kFewest || stop_.load())
            return;
        Rival one;
        one.clock = clockwork(beats, Fit::Straight);
        one.beats = one.clock ? std::move(beats) : polished(std::move(beats));
        if (one.beats.size() < kFewest)
            return;
        weigh(one);
        one.odds *= one.clock ? 1.05 : 1.0;
        if (!one.clock || std::none_of(all.begin(), all.end(), [&](const Rival &other) { return other.clock && std::abs(std::log2(one.tempo / other.tempo)) < 0.01; }))
            all.push_back(std::move(one));
    };
    for (const double tempo : tried)
        enter(follow(even(tempo), 10.0));
    for (const double times : { 0.5, 1.0, 2.0 }) // and as the tempo goes, for a song that changes it
        if (const double tempo = middleOf(song) * times; tempo > kLeast && tempo < kMost) {
            const Numbers beats = filled(loose(song, times));
            enter(follow(beats, 10.0));
            enter(follow(beats, 4.0));
        }
    if (all.empty() || stop_.load())
        return {};
    std::stable_sort(all.begin(), all.end(), [](const Rival &one, const Rival &two) { return one.odds > two.odds; });
    all.resize(std::min(all.size(), size_t(8)));
    for (Rival &one : all)
        bars(one);

    // Of a tempo and its halves and doubles the likeliest, and of two that are as likely the one whose bars are clearer.
    // Another family of tempi only if the chords speak for it.
    const auto whole = [](const Rival &one) { return one.odds * (1.0 + one.gap / (one.gap + 6.0)) * (one.bar == 3 && one.every <= 0.8 ? 0.65 : 1.0); };
    const auto close = [](const Rival &one) { return one.odds * (1.0 + 0.3 * one.gap / (one.gap + 6.0)); };
    size_t chosen = 0;
    for (size_t i = 1; i < all.size(); ++i)
        chosen = !kin(all[i], all[chosen]) && whole(all[i]) > whole(all[chosen]) ? i : chosen;
    for (size_t i = 0; i < all.size(); ++i)
        chosen = kin(all[i], all[chosen]) && close(all[i]) > close(all[chosen]) ? i : chosen;
    // Kick and snare take turns only at twice the speed: that is the speed.
    for (size_t i = 0; i < all.size(); ++i)
        if (const Rival &one = all[i], &is = all[chosen];
            std::abs(one.tempo / is.tempo - 2.0) < 0.04 && one.turns > 0.1 && is.turns < 0.04 && one.every > 0.6 && one.odds > 0.3 * is.odds) {
            chosen = i;
            break;
        }
    Rival best = all[chosen];
    double next = 0.0;
    for (const Rival &one : all)
        for (const double times : { 2.0, 0.5, 3.0, 1.0 / 3.0 })
            next = std::abs(one.tempo / best.tempo / times - 1.0) < 0.04 ? std::max(next, one.odds / best.odds) : next;
    if (patch(best, all)) {
        const double odds = best.odds;
        weigh(best), bars(best);
        best.odds = odds;
    }
    if (!best.clock) {
        Rival one;
        one.beats = filled(walk(best.tempo));
        if (one.beats.size() >= kFewest)
            one.beats = polished(std::move(one.beats));
        if (one.beats.size() >= kFewest) {
            weigh(one);
            if (meanOf(clear(one.beats)) > 0.95 * meanOf(clear(best.beats)) && one.odds > 0.7 * best.odds) {
                bars(one);
                best = std::move(one);
            }
        }
    }

    // A slip can only repair the chosen sequence. Feeding a repaired grid into patch can displace a
    // better hand-played stretch with beats from another tempo. Recompute bar positions on the new grid.
    if (!best.clock && !stop_.load() && clockwork(best.beats, Fit::PhaseSlip)) {
        Rival repaired;
        repaired.clock = true;
        repaired.beats = std::move(best.beats);
        weigh(repaired);
        bars(repaired);
        best = std::move(repaired);
    }

    Witness witness(onsets_, stop_);
    Witness::Word word = witness.hear(best.beats);
    if (!stop_.load() && edited(best, word.aside))
        word = witness.hear(best.beats);
    Numbers is = clear(best.beats);
    const double middle = middleOf(is);
    BeatMap map;
    if (stop_.load() || middle < 3.0) // nothing that anybody would tap to
        return map;
    const size_t count = is.size();
    const auto partOf = [count](const auto &all, auto &&what) { return double(std::count_if(all.begin(), all.end(), what)) / double(count); };
    const double heard = partOf(is, [](double one) { return one >= BeatMap::kClear; });
    std::vector<bool> borne(count);
    for (size_t i = 0; i < count; ++i) {
        borne[i] = word.firm[i] > Witness::kFirm;
        // No beat is sure where another place has as much for it.
        if (!borne[i] || word.here[i] <= 0.0)
            is[i] = std::min(is[i], BeatMap::kClear * std::clamp(1.0 + std::min(word.here[i], word.firm[i] - 1.0), 0.0, 0.99));
    }
    for (const Witness::Stretch &one : word.aside)
        if (one.kind == Witness::Stretch::Kind::Beside)
            std::fill(borne.begin() + ptrdiff_t(one.from), borne.begin() + ptrdiff_t(one.to), true);
    map.bar = best.bar;
    const double tempo = BeatMap::pulseTempo(tempoOf(best.beats), best.clock ? (best.beats.back() - best.beats.front()) / kPlaces : 0.0);
    // Every so many beats one pulse; 0: two for each.
    const auto everyOf = [&](double tempo) { return tempo < BeatMap::kCalmest ? 0 : tempo < 2.0 * BeatMap::kCalmest ? 1 : map.bar == 3 ? 3 : 2; };
    // Most of it has to be borne out, and no other place in the beat may be struck harder than the beats are. Where the pulse goes
    // twice as fast as they do, half a beat behind them is one of its own. Where it leaves beats out they must not claim to be it.
    const double other = tempo < BeatMap::kCalmest ? word.quarter : std::max(word.quarter, word.half);
    map.sure = middle >= 5.5 && (best.clock || heard >= 0.75) && other <= 1.0 && partOf(borne, [](bool one) { return one; }) >= 0.5
        && (everyOf(tempo) < 2 || leads(best, everyOf(tempo)));
    map.speed = std::clamp(1.0 - next, 0.0, 1.0);
    for (size_t i = 0; i < count; ++i)
        map.beats.push_back({ best.beats[i] / kPlaces + 0.004, is[i], best.places[i] }); // a hit is seen 4 ms before it is heard

    const double slowest = tempo < BeatMap::kCalmest ? 0.0 : tempo < 2.0 * BeatMap::kCalmest ? BeatMap::kCalmest : 2.0 * BeatMap::kCalmest;
    const double fastest = tempo < BeatMap::kCalmest ? BeatMap::kCalmest : tempo < 2.0 * BeatMap::kCalmest ? 2.0 * BeatMap::kCalmest : 1e300;
    for (size_t i = 0; i < count; ++i) {
        // The song's, and a part's own only where that part is a tenth beyond it: no player's freedom changes it.
        const auto from = best.beats.begin() + ptrdiff_t(i > 8 ? i - 8 : 0), to = best.beats.begin() + ptrdiff_t(std::min(i + 9, count));
        const double here = tempoOf(Numbers(from, to));
        const int every = here * 1.1 < slowest || here > 1.1 * fastest ? everyOf(here) : everyOf(tempo);
        if (borne[i] && (every == 0 || map.beats[i].place % every == 0))
            map.pulse.push_back(map.beats[i].second);
        if (every == 0 && i + 1 < count && borne[i] && borne[i + 1])
            map.pulse.push_back((map.beats[i].second + map.beats[i + 1].second) / 2.0);
    }
    return map;
}

} // namespace

double BeatMap::pulseTempo(double bpm, double clockSeconds)
{
    if (clockSeconds > 0.0)
        for (const double boundary : { kCalmest, 2.0 * kCalmest })
            if (std::abs(bpm / boundary - 1.0) * clockSeconds <= 1.0 / Onsets::kPerSecond)
                return boundary;
    return bpm;
}

BeatMap findBeats(const Onsets &onsets, const std::atomic<bool> &stop)
{
    if (onsets.jumps[0].size() < size_t(8 * kPlaces) || stop.load())
        return {};
    return Search(onsets, stop).find();
}

} // namespace srpss_audio
