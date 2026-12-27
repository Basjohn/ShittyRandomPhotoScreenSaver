#include "night.h"

#include <cmath>

#include "meter.h"

namespace srpss_audio {

namespace {

// In dB and against the whole song.
constexpr double kPart = 0.5;     // of the way to it
constexpr double kMost = 12.0;    // up or down
constexpr double kQuiet = -30.0;  // what is quieter is lifted less,
constexpr double kSilent = -42.0; // and this not at all
constexpr double kRoom = -1.0;    // of full scale: no section is lifted beyond it, as no song is (gainOf)

// A song is cut so that the loudness of its half seconds lies as near as it can to that of their sections, in the sum of the
// squares. Each section must bring that down by so much: about 3.5 dB between two of eight seconds, 1.8 between two of thirty.
constexpr double kPrice = 100.0;
constexpr size_t kLeast = 16;     // half seconds
constexpr size_t kLongest = 600;  // and a longer one is cut anyway, so that ten hours are planned as fast as they are long
constexpr double kAlike = 1.5;    // dB: two neighbours that would differ by less are one
constexpr double kWays = 0.5;     // of its length. A section that needs more for the ways to its level and from it is none
constexpr double kDies = 10.0;    // dB from the first half of the last section to its second one: the song dies away

constexpr double kJump = 50.0;    // dB a second: what is quicker is no way that somebody has planned
constexpr double kSwitch = 1.0;   // seconds

double levelOf(double gain) { return gain == 0.0 ? 1.0 : std::pow(10.0, gain / 20.0); }

// The gain of what is so many dB quieter than the whole and may be raised by `room`.
double gainFor(double quieter, double room)
{
    const double gain = std::clamp(kPart * quieter, -kMost, kMost);
    const double share = std::clamp((kSilent + quieter) / (kSilent - kQuiet), 0.0, 1.0);
    return gain > 0.0 ? std::min(gain * share, std::max(room, 0.0)) : gain;
}

// A loudness line in numbers.
class Halves {
public:
    explicit Halves(const std::vector<uint8_t> &line) : powers_(line.size() / 2), peaks_(line.size() / 2)
    {
        for (size_t i = 0; i < powers_.size(); ++i) {
            powers_[i] = line[2 * i] > 0 ? Weighing::toPower(Meter::ofLine(line[2 * i])) : 0.0;
            peaks_[i] = Meter::ofLine(line[2 * i + 1]);
        }
    }
    size_t count() const { return powers_.size(); }
    double strength(size_t i) const { return powers_[i]; }

    // How loud they are together. What is far quieter than the others does not count, as in the loudness of a song.
    std::optional<double> loudness(size_t from, size_t to) const
    {
        const auto mean = [&](double least) {
            double sum = 0.0, count = 0.0;
            for (size_t i = from; i < to; ++i)
                if (powers_[i] > least)
                    sum += powers_[i], count += 1.0;
            return count > 0.0 ? sum / count : 0.0;
        };
        const double all = mean(0.0);
        return all > 0.0 ? std::optional(Weighing::toLoudness(mean(all / 10.0))) : std::nullopt;
    }
    double peak(size_t from, size_t to) const
    {
        return *std::max_element(peaks_.begin() + ptrdiff_t(from), peaks_.begin() + ptrdiff_t(to));
    }
    bool dies(size_t from, size_t to) const
    {
        const size_t middle = (from + to) / 2;
        double first = 0.0, second = 0.0;
        for (size_t i = from; i < to; ++i)
            (i < middle ? first : second) += powers_[i];
        return first > second * std::pow(10.0, kDies / 10.0);
    }

private:
    std::vector<double> powers_, peaks_; // the second in dB
};

// Where the sections begin: of all ways to cut the song, the one that costs least.
std::vector<size_t> cutsOf(const Halves &halves, double whole)
{
    const size_t all = halves.count();
    std::vector<double> sums(all + 1), squares(all + 1), costs(all + 1, 1e300);
    std::vector<size_t> begins(all + 1);
    for (size_t i = 0; i < all; ++i) { // one silence is like the other
        const double loud = std::max(10.0 * std::log10(halves.strength(i) / Weighing::toPower(whole) + 1e-30), kQuiet);
        sums[i + 1] = sums[i] + loud;
        squares[i + 1] = squares[i] + loud * loud;
    }
    costs[0] = 0.0;
    for (size_t to = std::min(kLeast, all); to <= all; ++to)
        for (size_t from = to > kLongest ? to - kLongest : 0; from == 0 || from + kLeast <= to; ++from) {
            const double sum = sums[to] - sums[from];
            const double cost = costs[from] + kPrice + squares[to] - squares[from] - sum * sum / double(to - from);
            if (cost < costs[to])
                costs[to] = cost, begins[to] = from;
        }
    std::vector<size_t> cuts;
    for (size_t to = all; to > 0; to = begins[to])
        cuts.push_back(begins[to]);
    std::reverse(cuts.begin(), cuts.end());
    return cuts;
}

// The sections with their levels. `raised`: so many dB louder than in the file they come to the limiter.
std::vector<NightPlan::Section> sectionsOf(const Halves &halves, const std::vector<size_t> &cuts, double whole, double raised)
{
    struct Part {
        size_t from, to;
        double gain;
        bool isSilent;
    };
    const auto partOf = [&](size_t from, size_t to) {
        const double quieter = whole - halves.loudness(from, to).value_or(-1e3);
        return Part { from, to, gainFor(quieter, kRoom - raised - halves.peak(from, to)), quieter >= -kSilent };
    };
    std::vector<Part> parts;
    for (size_t i = 0; i < cuts.size(); ++i)
        parts.push_back(partOf(cuts[i], i + 1 < cuts.size() ? cuts[i + 1] : halves.count()));
    const auto join = [&](size_t i) { // with the next one
        parts[i] = partOf(parts[i].from, parts[i + 1].to);
        parts.erase(parts.begin() + ptrdiff_t(i) + 1);
    };
    for (size_t i = parts.size(); --i > 0 && parts[i].gain > parts[i - 1].gain && halves.dies(parts[i].from, parts[i].to);)
        join(i - 1);
    const auto apart = [&](size_t i) { // from the next one. What is silent is like nothing else: a way over is lost in it
        return i < parts.size() - 1 && parts[i].isSilent == parts[i + 1].isSilent ? std::abs(parts[i + 1].gain - parts[i].gain) : 1e9;
    };
    const auto isHeard = [&](size_t i) { return i < parts.size() && !parts[i].isSilent; };
    // How much of a section are the ways over, which lie in the quieter one of two.
    const auto moves = [&](size_t i) {
        const auto higher = [&](size_t other) { return isHeard(other) ? std::max(parts[i].gain - parts[other].gain, 0.0) : 0.0; };
        const double length = double(parts[i].to - parts[i].from) / 2.0;
        return isHeard(i) ? (higher(i - 1) + higher(i + 1)) / NightPlan::kPace / length : 0.0;
    };
    while (parts.size() > 1) {
        size_t least = 0, worst = 0;
        for (size_t i = 1; i + 1 < parts.size(); ++i)
            least = apart(i) < apart(least) ? i : least;
        for (size_t i = 1; i < parts.size(); ++i)
            worst = moves(i) > moves(worst) ? i : worst;
        if (apart(least) < kAlike)
            join(least);
        else if (moves(worst) > kWays) // it goes to the neighbour whose level is nearer
            join(apart(worst - 1) <= apart(worst) ? worst - 1 : worst);
        else
            break;
    }
    std::vector<NightPlan::Section> sections;
    for (const Part &part : parts)
        sections.push_back({ double(part.from) / 2.0, part.gain, part.isSilent });
    return sections;
}

} // namespace

NightPlan::NightPlan(const std::vector<Section> &sections)
{
    for (size_t i = 0; i < sections.size(); ++i) {
        const Section &is = sections[i];
        const bool isLast = i + 1 == sections.size();
        // The gain where two of them meet is the lower one, so that the way over lies in the quieter section.
        const auto between = [](const Section &one, const Section &other) {
            return one.isSilent ? other.gain : other.isSilent ? one.gain : std::min(one.gain, other.gain);
        };
        const double comes = i > 0 ? between(sections[i - 1], is) : is.gain;
        const double goes = isLast ? is.gain : between(is, sections[i + 1]);
        const double ends = isLast ? 1e9 : sections[i + 1].begins;
        knots_.push_back({ is.begins, comes });
        if (comes != is.gain)
            knots_.push_back({ is.begins + std::abs(is.gain - comes) / kPace, is.gain });
        if (goes != is.gain)
            knots_.push_back({ ends - std::abs(is.gain - goes) / kPace, is.gain });
    }
}

NightPlan::Level NightPlan::at(double second) const
{
    const auto next = std::upper_bound(knots_.begin(), knots_.end(), second,
                                       [](double is, const Knot &knot) { return is < knot.second; });
    const Knot &last = next == knots_.begin() ? knots_.front() : *(next - 1);
    if (next == knots_.end())
        return { last.gain };
    if (next->gain == last.gain)
        return { last.gain, next->second };
    return { last.gain + (next->gain - last.gain) * (second - last.second) / (next->second - last.second), second };
}

void NightSong::learn(std::vector<uint8_t> line)
{
    if (line == line_)
        return;
    line_ = std::move(line);
    cuts_.clear();
    made_.clear();
}

std::shared_ptr<const NightPlan> NightSong::plan(const Wish &wish)
{
    constexpr size_t kMade = 4;
    for (const Made &one : made_)
        if (one.wish == wish)
            return one.plan;
    const Halves halves(line_);
    const std::optional<double> own = halves.count() > 0 ? halves.loudness(0, halves.count()) : wish.own;
    std::vector<NightPlan::Section> sections { {} };
    if (own && halves.count() == 0) {
        sections[0].gain = gainFor(wish.album.value_or(*own) - *own, wish.peak ? kRoom - wish.raised - *wish.peak : 0.0);
    } else if (own) {
        if (cuts_.empty())
            cuts_ = cutsOf(halves, *own);
        sections = sectionsOf(halves, cuts_, wish.album.value_or(*own), wish.raised);
    }
    if (made_.size() == kMade)
        made_.erase(made_.begin());
    return made_.emplace_back(Made { wish, std::make_shared<const NightPlan>(sections) }).plan;
}

void NightLevels::begin(uint32_t rate, int64_t kept)
{
    rate_ = rate;
    levels_.assign(size_t(kept), 1.0);
    given_ = 0;
    turns_.clear();
    isChanged_ = isSwitched_ = false;
}

void NightLevels::change(bool switched)
{
    isChanged_ = true;
    isSwitched_ = isSwitched_ || switched;
}

void NightLevels::back(int64_t place)
{
    given_ = std::min(given_, place);
    while (!turns_.empty() && turns_.back().place > given_)
        turns_.pop_back();
}

// What becomes of a gain while the last turn is still under way.
double NightLevels::held(double gain) const
{
    if (turns_.empty())
        return gain;
    const Turn &turn = turns_.back();
    const double most = turn.pace * double(given_ - turn.place);
    return std::clamp(gain, turn.from - most, turn.from + most);
}

// Settles the gains of the next frames before `until`, as many as have the same one.
void NightLevels::give(int64_t until, const NightAim &aim)
{
    const auto all = int64_t(levels_.size());
    double level = given_ > 0 ? levels_[size_t((given_ - 1) % all)] : 1.0;
    if (aim.isHeard) {
        const bool begins = aim.begins == given_;
        if (given_ > 0 && (begins || isChanged_)) {
            const double was = 20.0 * std::log10(level), usual = begins ? aim.pace : NightPlan::kPace;
            const double pace = isSwitched_ ? std::abs(aim.gain - was) / kSwitch + NightPlan::kPace : usual;
            if (std::abs(held(aim.gain) - was) > kJump / rate_) {
                std::erase_if(turns_, [&](const Turn &turn) { return turn.place >= given_ || turn.place < given_ - all; });
                turns_.push_back({ given_, was, pace / rate_ });
            }
        }
        isChanged_ = isSwitched_ = false;
        const double gain = held(aim.gain);
        level = levelOf(gain);
        until = gain == aim.gain ? std::clamp(aim.until, given_ + 1, until) : given_ + 1;
    }
    for (; given_ < until; ++given_)
        levels_[size_t(given_ % all)] = level;
}

void NightLevels::multiply(double *frames, uint32_t channels, int64_t count, int64_t place) const
{
    for (int64_t i = std::max<int64_t>(-place, 0); i < count; ++i)
        if (const double level = levels_[size_t(place + i) % levels_.size()]; level != 1.0)
            for (size_t at = size_t(i) * channels, end = at + channels; at < end; ++at)
                frames[at] *= level;
}

} // namespace srpss_audio
