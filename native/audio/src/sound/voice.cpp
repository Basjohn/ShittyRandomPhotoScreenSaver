#include "voice.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <numeric>

#include "alike.h"
#include "speakers.h"
#include "surround.h"

namespace srpss_audio {

namespace {

constexpr double kHighest = 10000.0; // Hz: what is looked at
constexpr int64_t kSide = 3;         // blocks to either side that a block's shares are taken from as well
constexpr size_t kLooked = size_t(2 * kSide + 1);
constexpr int kOvertones = 12;       // with the voice's own height, each with
constexpr double kFainter = 0.8;     // so much of the weight of the one below it
constexpr float kBetween = 0.3f;     // what stands between two overtones counts so much against the lower one, on each side
constexpr float kPressed = 0.65f;    // the power that what stands out is taken to, or the loudest instrument would be the voice
constexpr double kBeside = 0.1;      // what a side alone counts against what both share: a voice may be spread wide
constexpr double kLeap = 0.3;        // what a quarter tone from place to place costs,
constexpr double kMostLeap = 6.0;    // and one that is no step of a voice: between two phrases it begins anywhere
constexpr int kNear = 6;             // quarter tones that are a step
constexpr double kUsual = 36.7;      // quarter tones above the lowest height, 260 Hz: round it most singers' ranges lie
constexpr double kAway = 0.15;       // an octave away from there costs so much of a usual place's best points, two four times
constexpr double kOwnAway = 0.2;     // and an octave away from this singer's own middle
constexpr int kOwn = 2;              // so often that is looked for anew
constexpr double kSurest = 0.6;      // by what is surer than this part of the places
constexpr double kTaken = 1.3;       // so much of what places alike have in common is taken out,
constexpr float kLeft = 0.1f;        // and so much stays of every frequency
constexpr size_t kOpen = 12 * 60 * size_t(VoiceLine::kPerSecond); // places that are decided at once
constexpr int kSteps = 3;            // of the line's numbers in a quarter tone
constexpr double kFloor = 0.8;       // the part of the frequencies that is quieter than what counts as the ground
constexpr double kSure = 0.6;        // as sure as in this part of the song's places it is all there,
constexpr float kNobody = 0.3f;      // and at this part of that nobody sings
constexpr int64_t kPhrase = 50;      // places to either side over which that is held
constexpr double kHeld = 0.8;        // as sure as in this part of them
constexpr size_t kHeights = 76;      // quarter tones, from VoiceLine::kLowest up to 785 Hz
constexpr int kMostHeight = 1 + int(kHeights - 1) * kSteps + kSteps / 2;

using Scores = std::array<float, kHeights>;

double hundredth(std::vector<float> all, double part)
{
    const auto at = all.begin() + ptrdiff_t(double(all.size() - 1) * part);
    std::nth_element(all.begin(), at, all.end());
    return *at;
}

constexpr float kSilent = -1e9f;
bool sounds(const Scores &scores)
{
    return std::any_of(scores.begin(), scores.end(), [](float is) { return is != 0.0f; });
}

struct Way {
    std::vector<uint8_t> heights;
    std::vector<float> points;
};

// The best way through all places, from each height to one nearby or, at the price of a leap, to any. What lies away from
// `middle` costs `away` for an octave.
Way wayThrough(const std::vector<Scores> &scores, double middle, double away, const std::atomic<bool> &stop)
{
    Scores price;
    for (size_t i = 0; i < kHeights; ++i)
        price[i] = float(away * std::pow((double(i) - middle) / 24.0, 2.0));
    std::array<double, kHeights> best {};
    std::vector<std::array<uint8_t, kHeights>> before(scores.size());
    for (size_t place = 0; place < scores.size() && !stop.load(); ++place) {
        const size_t top = size_t(std::max_element(best.begin(), best.end()) - best.begin());
        const double most = best[top];
        const float counts = sounds(scores[place]) ? 1.0f : 0.0f; // in silence no height is better than another
        std::array<double, kHeights> now;
        for (int i = 0; i < int(kHeights); ++i) {
            double is = most - kMostLeap;
            size_t from = top;
            for (int k = std::max(i - kNear, 0); k <= std::min(i + kNear, int(kHeights) - 1); ++k)
                if (const double way = best[size_t(k)] - kLeap * std::abs(i - k); way > is)
                    is = way, from = size_t(k);
            now[size_t(i)] = is - most + scores[place][size_t(i)] - counts * price[size_t(i)];
            before[place][size_t(i)] = uint8_t(from);
        }
        best = now;
    }
    Way way { std::vector<uint8_t>(scores.size()), std::vector<float>(scores.size()) };
    size_t at = size_t(std::max_element(best.begin(), best.end()) - best.begin());
    for (size_t place = scores.size(); place-- > 0; at = before[place][at])
        way.heights[place] = uint8_t(at), way.points[place] = sounds(scores[place]) ? scores[place][at] - price[at] : kSilent;
    return way;
}

// The height that half of what is surely sung lies under.
double middleOf(const Way &way)
{
    std::vector<float> points;
    std::copy_if(way.points.begin(), way.points.end(), std::back_inserter(points), [](float is) { return is > kSilent; });
    if (points.empty())
        return kUsual;
    const double ground = hundredth(std::move(points), kSurest);
    std::array<double, kHeights> all {};
    for (size_t i = 0; i < way.heights.size(); ++i)
        if (way.points[i] >= ground)
            all[way.heights[i]] += double(way.points[i]) - ground + 1e-6; // where all are as sure as each other, all count alike
    double sum = std::accumulate(all.begin(), all.end(), 0.0) / 2.0;
    size_t at = 0;
    while (at + 1 < kHeights && sum > all[at])
        sum -= all[at++];
    return double(at);
}

} // namespace

double VoiceLine::heightOf(double number) { return kLowest * std::exp2((number - 1.0) / (24.0 * kSteps)); }

VoiceLine::Tone VoiceLine::at(double second) const
{
    const auto all = int64_t(line_.size() / 2);
    const double at = std::clamp(second * kPerSecond, -2.0, double(all) + 1.0), before = std::floor(at), part = at - before;
    const auto number = [&](int64_t i, int which) { return i >= 0 && i < all ? double(line_[size_t(2 * i + which)]) : 0.0; };
    const auto i = int64_t(before);
    const double one = number(i, 0), two = number(i + 1, 0);
    if (all == 0)
        return {};
    const double sure = ((1.0 - part) * number(i, 1) + part * number(i + 1, 1)) / 255.0;
    if (one > 0.0 && two > 0.0 && std::abs(one - two) <= 2 * kSteps)
        return { heightOf(one + part * (two - one)), sure, true };
    const double height = part < 0.5 ? one : two;
    return height > 0.0 ? Tone { heightOf(height), sure, true } : Tone { .known = true };
}

// What it takes to look at one rate.
class VoiceFinder::Ear {
public:
    explicit Ear(uint32_t rate_)
        : rate(rate_), size(size_t(2 * Fourier::hopOf(rate_))), fourier(size),
          lines(std::min(size_t(kHighest / rate_ * double(size)), size / 2 - 1)), powers(kLooked * kRow * (lines + 1)),
          work(2 * size), room(2 * size), level(lines + 1), sorted(lines + 1)
    {
        const double step = double(rate) / double(size);
        for (size_t i = 0; i < kHeights; ++i) {
            const double height = VoiceLine::heightOf(1.0 + kSteps * double(i));
            double weight = 1.0;
            for (int h = 1; h <= kOvertones; ++h, weight *= kFainter) {
                const double at = height * h / step, half = height / step / 2.0;
                if (at + half >= double(lines))
                    break;
                const auto low = size_t(at);
                teeth.push_back({ uint32_t(i), uint32_t(low), uint32_t(at - half), uint32_t(at + half), float(weight), float(at - double(low)) });
            }
        }
    }

    // The sound of one block, left, right and centre in turn, as the newest place's powers. None: silence.
    void look(int64_t of, const double *sound)
    {
        double *const power = powers.data() + slot(of) * kRow * (lines + 1);
        std::fill_n(power, kRow * (lines + 1), 0.0);
        if (!sound)
            return;
        for (size_t i = 0; i < size; ++i) {
            work[2 * i] = sound[3 * i] * fourier.window[i];
            work[2 * i + 1] = sound[3 * i + 1] * fourier.window[i];
        }
        fourier.transform(work, room);
        for (size_t k = 1; k <= lines; ++k) {
            const double *const up = work.data() + 2 * k, *const down = work.data() + 2 * (size - k);
            const double lr = (up[0] + down[0]) / 2.0, li = (up[1] - down[1]) / 2.0;
            const double rr = (up[1] + down[1]) / 2.0, ri = (down[0] - up[0]) / 2.0;
            double *const to = power + kRow * k;
            to[0] = lr * lr + li * li, to[1] = rr * rr + ri * ri, to[2] = lr * rr + li * ri;
        }
    }
    void addCentre(int64_t of, const double *sound)
    {
        for (size_t i = 0; i < size; ++i)
            work[2 * i] = sound[3 * i + 2] * fourier.window[i], work[2 * i + 1] = 0.0;
        fourier.transform(work, room);
        double *const power = powers.data() + slot(of) * kRow * (lines + 1);
        for (size_t k = 1; k <= lines; ++k)
            power[kRow * k + 3] = work[2 * k] * work[2 * k] + work[2 * k + 1] * work[2 * k + 1];
    }

    // How strong every frequency is that may be the voice's, in the place that has kSide newer ones behind it.
    void hear(int64_t of, float *to) const
    {
        double weights[kLooked];
        for (size_t i = 0; i < kLooked; ++i)
            weights[i] = std::pow(std::sin(kPi * double(i + 1) / double(kLooked + 1)), 2.0);
        const double *const here = powers.data() + slot(of) * kRow * (lines + 1);
        for (size_t k = 1; k <= lines; ++k) {
            double left = 0.0, right = 0.0, both = 0.0;
            for (size_t i = 0; i < kLooked; ++i) {
                const double *const power = powers.data() + slot(of - kSide + int64_t(i)) * kRow * (lines + 1) + kRow * k;
                left += weights[i] * power[0], right += weights[i] * power[1], both += weights[i] * power[2];
            }
            both = std::max(both, 0.0);
            const double least = std::sqrt(std::min(left, right)), most = std::sqrt(std::max(left, right));
            const double middle = least > 0.0 ? centreOf(std::min(both / (least * most), 1.0), left, right, both) : 0.0;
            const double *const is = here + kRow * k;
            // The more alike the sides are, the more it counts, and once more: what is only half in the middle is no lead.
            to[k] = float(2.0 * middle * middle * std::sqrt(std::max(is[0] + is[1] + 2.0 * is[2], 0.0)) + kBeside * (std::sqrt(is[0]) + std::sqrt(is[1]))
                             + std::sqrt(is[3]));
        }
        to[0] = *std::max_element(to + 1, to + lines + 1) < 1e-5f * float(size) ? 0.0f : 1.0f; // nobody hears that
    }

    // How far the overtones of every height stand out in a place, and out of what the ones like it have in common.
    // And what part of all that sounds lies on them: by that a voice is told from what leads where nobody sings.
    void score(const float *is, const std::vector<const float *> &alike, Scores &scores, Scores &parts)
    {
        scores.fill(0.0f), parts.fill(0.0f);
        if (is[0] == 0.0f)
            return;
        std::copy(is, is + lines + 1, level.begin());
        if (alike.size() > 2) {
            const float *const common = middle(alike);
            for (size_t k = 1; k <= lines; ++k)
                level[k] = std::max(level[k] - float(kTaken) * common[k], kLeft * level[k]);
        }
        const float whole = std::sqrt(std::inner_product(is + 1, is + lines + 1, is + 1, 0.0f)) + 1e-9f;
        for (const Tooth &one : teeth)
            parts[one.height] += one.weight * ((1.0f - one.part) * level[one.low] + one.part * level[one.low + 1]) / whole;
        std::copy(level.begin() + 1, level.end(), sorted.begin());
        const auto ground = sorted.begin() + ptrdiff_t(double(lines) * kFloor);
        std::nth_element(sorted.begin(), ground, sorted.begin() + ptrdiff_t(lines));
        const float under = *ground + 1e-6f;
        for (size_t k = 1; k <= lines; ++k)
            level[k] = std::pow(std::log1p(level[k] / under), kPressed);
        for (const Tooth &one : teeth)
            scores[one.height] += one.weight
                * ((1.0f - one.part) * level[one.low] + one.part * level[one.low + 1] - kBetween * (level[one.under] + level[one.over]));
    }

    const uint32_t rate;
    const size_t size;
    const Fourier fourier;
    const size_t lines;

private:
    static constexpr size_t kRow = 4; // left, right, what they share, and the centre

    // Where an overtone lies, and the two places between it and its neighbours.
    struct Tooth {
        uint32_t height, low, under, over;
        float weight, part;
    };
    // Of each frequency the one in the middle of all, by putting whole rows in order two by two.
    const float *middle(const std::vector<const float *> &all)
    {
        const size_t row = lines + 1, many = all.size();
        rows.resize(many * row);
        for (size_t i = 0; i < many; ++i)
            std::copy(all[i], all[i] + row, rows.begin() + ptrdiff_t(i * row));
        for (size_t pass = 0; pass < many; ++pass)
            for (size_t i = pass % 2; i + 1 < many; i += 2) {
                float *const low = rows.data() + i * row, *const high = low + row;
                for (size_t k = 0; k < row; ++k) {
                    const float a = low[k], b = high[k];
                    low[k] = a < b ? a : b, high[k] = a < b ? b : a;
                }
            }
        return rows.data() + many / 2 * row;
    }
    static size_t slot(int64_t of) { return size_t((of + int64_t(kLooked)) % int64_t(kLooked)); }

    std::vector<double> powers, work, room;
    std::vector<float> level, sorted, rows;
    std::vector<Tooth> teeth;
};

VoiceFinder::VoiceFinder(const std::atomic<bool> &stop) : stop_(stop) { }
VoiceFinder::~VoiceFinder() = default;

void VoiceFinder::begin(const Format &format, double second)
{
    end();
    if (!ear_ || ear_->rate != format.rate) {
        if (ear_)
            decide(nullptr);
        ear_ = std::make_unique<Ear>(format.rate);
    }
    format_ = format;
    const uint32_t all = arrangement(format);
    left_ = right_ = centre_ = -1;
    int channel = 0;
    for (uint32_t bit = 1; bit && channel < int(format.channels); bit <<= 1)
        if (all & bit) {
            left_ = bit == FrontLeft ? channel : left_;
            right_ = bit == FrontRight ? channel : right_;
            centre_ = bit == FrontCenter ? channel : centre_;
            ++channel;
        }
    if (format.channels == 1)
        left_ = right_ = 0, centre_ = -1;
    begins_ = second;
    fed_ = 0;
    from_ = -int64_t(ear_->size);
    sound_.assign(3 * ear_->size, 0.0);
    place(int64_t(std::ceil(second * VoiceLine::kPerSecond - 1e-9)));
}

// From here on the places are looked at anew. Those that nothing was fed for have no voice.
void VoiceFinder::place(int64_t next)
{
    if (scored_ < next) {
        levels_.resize(levels_.size() + size_t(next - scored_) * (ear_->lines + 1), 0.0f);
        scored_ = next;
    }
    next_ = scored_;
    for (int64_t i = 1; i <= kSide; ++i)
        ear_->look(next_ - i, nullptr);
}

void VoiceFinder::feed(const double *frames, int64_t count)
{
    const size_t had = sound_.size();
    sound_.resize(had + 3 * size_t(count), 0.0);
    double *to = sound_.data() + had;
    for (int64_t i = 0; i < count; ++i, to += 3, frames += format_.channels) {
        to[0] = left_ >= 0 ? frames[left_] : 0.0;
        to[1] = right_ >= 0 ? frames[right_] : 0.0;
        to[2] = centre_ >= 0 ? frames[centre_] : 0.0;
    }
    fed_ += count;
    look();
}

// Every block that is there.
void VoiceFinder::look()
{
    const auto size = int64_t(ear_->size);
    for (;;) {
        const int64_t starts = std::llround((double(next_) / VoiceLine::kPerSecond - begins_) * ear_->rate) - size / 2;
        if (starts + size > from_ + int64_t(sound_.size() / 3)) {
            // What no block wants any more goes, now and then.
            if (const int64_t gone = starts - from_; gone > 8 * size) {
                sound_.erase(sound_.begin(), sound_.begin() + ptrdiff_t(3 * gone));
                from_ = starts;
            }
            return;
        }
        const double *const sound = sound_.data() + 3 * size_t(starts - from_);
        ear_->look(next_, sound);
        if (centre_ >= 0)
            ear_->addCentre(next_, sound);
        hear(next_++ - kSide);
    }
}

void VoiceFinder::hear(int64_t of)
{
    if (of < scored_)
        return;
    const size_t had = levels_.size(), row = ear_->lines + 1;
    levels_.resize(had + row);
    ear_->hear(of, levels_.data() + had);
    ++scored_;
    if (levels_.size() >= kOpen * row)
        decide(nullptr);
}

// Nothing more comes in this format. Behind its last frame there is silence.
void VoiceFinder::end()
{
    if (fed_ == 0)
        return;
    const auto last = int64_t(std::ceil((begins_ + double(fed_) / ear_->rate) * VoiceLine::kPerSecond - 1e-9));
    sound_.resize(sound_.size() + 3 * ear_->size, 0.0);
    look();
    while (scored_ < last) {
        ear_->look(next_, nullptr);
        hear(next_++ - kSide);
    }
    fed_ = 0;
}

// All places that are open get their height. There may be twelve minutes of them, half a second's work, so it asks on its way.
void VoiceFinder::decide(const Alike *alike)
{
    const size_t row = ear_->lines + 1, count = levels_.size() / row, had = heights_.size();
    if (count == 0)
        return;
    std::vector<Scores> scores(count), parts(count);
    std::vector<const float *> others;
    std::array<double, Alike::kMost> where;
    double usual = 0.0, heard = 0.0;
    for (size_t i = 0; i < count && !stop_.load(); ++i) {
        others.clear();
        for (size_t k = 0, many = alike ? alike->of(double(had + i) / VoiceLine::kPerSecond, where) : 0; k < many; ++k)
            if (const int64_t at = std::llround(where[k] * VoiceLine::kPerSecond) - int64_t(had); at >= 0 && at < int64_t(count))
                others.push_back(levels_.data() + size_t(at) * row);
        ear_->score(levels_.data() + i * row, others, scores[i], parts[i]);
        if (levels_[i * row] > 0.0f)
            usual += *std::max_element(scores[i].begin(), scores[i].end()), heard += 1.0;
    }
    usual /= std::max(heard, 1.0);
    Way way = wayThrough(scores, kUsual, kAway * usual, stop_);
    for (int i = 0; i < kOwn && !stop_.load(); ++i)
        way = wayThrough(scores, middleOf(way), kOwnAway * usual, stop_);
    if (stop_.load()) {
        levels_.clear();
        return;
    }
    for (size_t i = 0; i < count; ++i) {
        const size_t at = way.heights[i];
        const float is = scores[i][at], under = scores[i][at > 0 ? at - 1 : at], over = scores[i][std::min(at + 1, kHeights - 1)];
        const float bend = under - 2.0f * is + over, beside = bend < 0.0f ? std::clamp(0.5f * (under - over) / bend, -0.5f, 0.5f) : 0.0f;
        heights_.push_back(uint8_t(std::clamp(1 + int(std::lround(double(kSteps) * (double(at) + beside))), 1, kMostHeight)));
        sure_.push_back(parts[i][at]);
    }
    levels_.clear();
}

void VoiceFinder::finish(const Onsets &onsets, const BeatMap &beats)
{
    if (!ear_)
        return;
    end();
    const Alike alike(onsets, beats, stop_);
    decide(heights_.empty() ? &alike : nullptr);
    levels_ = {};
}

std::vector<uint8_t> VoiceFinder::line() const
{
    std::vector<float> some;
    std::copy_if(sure_.begin(), sure_.end(), std::back_inserter(some), [](float is) { return is > 0.0f; });
    std::vector<uint8_t> line(2 * sure_.size());
    if (some.empty())
        return line;
    const auto all = some.begin() + ptrdiff_t(double(some.size() - 1) * kSure);
    std::nth_element(some.begin(), all, some.end());
    const float most = *all;
    std::vector<float> sure(sure_.size());
    std::transform(sure_.begin(), sure_.end(), sure.begin(), [most](float is) { return is > 0.0f ? std::clamp((is / most - kNobody) / (1.0f - kNobody), 1e-6f, 1.0f) : 0.0f; });
    // Twice over the places around each, without those where there is nothing: as sure as most of them are, then their mean.
    const auto held = [](const std::vector<float> &from, const auto &of) {
        std::vector<float> to(from.size()), around;
        for (int64_t i = 0; i < int64_t(from.size()); ++i) {
            if (from[size_t(i)] <= 0.0f)
                continue;
            around.clear();
            for (int64_t k = std::max<int64_t>(i - kPhrase, 0); k <= std::min(i + kPhrase, int64_t(from.size()) - 1); ++k)
                if (from[size_t(k)] > 0.0f)
                    around.push_back(from[size_t(k)]);
            to[size_t(i)] = of(around);
        }
        return to;
    };
    sure = held(sure, [](std::vector<float> &around) {
        const auto is = around.begin() + ptrdiff_t(double(around.size() - 1) * kHeld);
        std::nth_element(around.begin(), is, around.end());
        return *is;
    });
    sure = held(sure, [](const std::vector<float> &around) { return std::accumulate(around.begin(), around.end(), 0.0f) / float(around.size()); });
    for (size_t i = 0; i < sure.size(); ++i)
        if (const long is = std::lround(255.0f * sure[i]); is > 0)
            line[2 * i] = heights_[i], line[2 * i + 1] = uint8_t(is);
    return line;
}

} // namespace srpss_audio
