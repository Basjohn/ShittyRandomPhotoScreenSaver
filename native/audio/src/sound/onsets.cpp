#include "onsets.h"

#include <algorithm>
#include <cmath>
#include <utility>

#include "filters.h"
#include "fourier.h"
#include "speakers.h"

namespace srpss_audio {

namespace {

constexpr std::array<std::pair<double, double>, 3> kRanges { { { 30.0, 160.0 }, { 300.0, 3000.0 }, { 5000.0, 16000.0 } } };
constexpr double kStretched = 20.0; // how far quiet frequencies are lifted against loud ones
constexpr double kQuiet = 1e-4;     // nothing under this becomes louder than it is
constexpr double kNotesFrom = 38.0, kBassTo = 150.0, kNotesTo = 2000.0; // Hz
constexpr double kNotesPerSecond = Onsets::kPerSecond / Onsets::kPerNotes;
constexpr double kSlow = 5500.0;    // Hz: the least rate for the notes
constexpr double kNoteBlock = 0.17; // seconds

} // namespace

// What it takes to look at one rate.
class OnsetFinder::Ear {
public:
    explicit Ear(uint32_t rate_)
        : rate(rate_), size(size_t(Fourier::hopOf(rate_))), down(downOf(rate_)), taps(down > 1 ? tapsFor(50.0, 0.3 / double(down)) : 4),
          slowSize(size_t(1) << std::lround(std::log2(kNoteBlock * rate_ / double(down)))), block_(size), notes_(slowSize), weights_(taps),
          bands_(size / 2, -1), pitches_(slowSize / 2, -1), work_(2 * std::max(size, slowSize)), room_(work_.size()),
          hann_(windowOf(size)), slowHann_(windowOf(slowSize))
    {
        int first = 0;
        for (size_t r = 0; r < kRanges.size(); ++r) {
            const auto [from, to] = kRanges[r];
            for (size_t k = 1; k < size / 2; ++k)
                if (const double at = double(k) * rate / double(size); at >= from && at < to)
                    bands_[k] = first + int((at - from) / (to - from) * double(kBands[r]));
            first += int(kBands[r]);
        }
        for (const int band : bands_)
            if (band >= 0)
                many_[size_t(band)] += 1.0;
        for (size_t k = 1; k < slowSize / 2; ++k)
            if (const double at = double(k) * rate / double(down) / double(slowSize); at > kNotesFrom && at < kNotesTo)
                pitches_[k] = (int(std::lround(12.0 * std::log2(at / 440.0))) % 12 + 12) % 12 + (at > kBassTo ? 12 : 0);
        if (down > 1)
            lowPass(weights_.data(), uint32_t(taps), 1.0 / double(down), 0.0, 50.0);
    }

    // Two blocks at once. Of each, how strong every band is, and the power of all.
    void look(const double *one, const double *two, Block &first, Block &second, double &loud, double &louder)
    {
        loud = louder = 0.0;
        for (size_t i = 0; i < size; ++i) {
            work_[2 * i] = one[i] * hann_[i], work_[2 * i + 1] = two[i] * hann_[i];
            loud += one[i] * one[i], louder += two[i] * two[i];
        }
        loud /= double(size), louder /= double(size);
        block_.transform(work_, room_);
        std::array<double, kAll> all {}, others {};
        for (size_t k = 1; k < size / 2; ++k)
            if (const int band = bands_[k]; band >= 0) {
                const auto [a, b] = powersOf(k, size);
                all[size_t(band)] += a, others[size_t(band)] += b;
            }
        for (size_t i = 0; i < kAll; ++i) {
            first[i] = many_[i] > 0.0 ? float(std::sqrt(all[i] / many_[i]) / double(size)) : 0.0f;
            second[i] = many_[i] > 0.0 ? float(std::sqrt(others[i] / many_[i]) / double(size)) : 0.0f;
        }
    }

    // The same for the notes, in the slow sound.
    void look(const double *one, const double *two, std::array<std::array<float, 24>, 2> &notes)
    {
        for (size_t i = 0; i < slowSize; ++i)
            work_[2 * i] = one[i] * slowHann_[i], work_[2 * i + 1] = two[i] * slowHann_[i];
        notes_.transform(work_, room_);
        std::array<std::array<double, 24>, 2> all {};
        for (size_t k = 1; k < slowSize / 2; ++k)
            if (const int pitch = pitches_[k]; pitch >= 0) {
                const auto [a, b] = powersOf(k, slowSize);
                all[0][size_t(pitch)] += a, all[1][size_t(pitch)] += b;
            }
        for (size_t which = 0; which < 2; ++which)
            for (size_t i = 0; i < 24; ++i)
                notes[which][i] = float(std::sqrt(all[which][i]) / double(slowSize));
    }

    // One value of the slow sound: the one at `at`, which has reach() frames to either side.
    double slowed(const double *at) const { return down > 1 ? dot(at - taps / 2 + 1, weights_.data(), taps) : *at; }
    int64_t reach() const { return int64_t(taps) / 2 + 1; }

    const uint32_t rate;
    const size_t size, down, taps, slowSize;

private:
    static size_t downOf(uint32_t rate)
    {
        size_t down = 1;
        while (double(rate) / double(2 * down) >= kSlow)
            down *= 2;
        return down;
    }
    static std::vector<double> windowOf(size_t size)
    {
        std::vector<double> all(size);
        for (size_t i = 0; i < size; ++i)
            all[i] = 0.5 - 0.5 * std::cos(2.0 * kPi * double(i) / double(size - 1));
        return all;
    }
    // Two real sounds went through as one complex one.
    std::pair<double, double> powersOf(size_t k, size_t of) const
    {
        const double *const up = work_.data() + 2 * k, *const under = work_.data() + 2 * (of - k);
        const double ar = up[0] + under[0], ai = up[1] - under[1], br = up[1] + under[1], bi = under[0] - up[0];
        return { (ar * ar + ai * ai) / 4.0, (br * br + bi * bi) / 4.0 };
    }

    const Fourier block_, notes_;
    std::vector<double> weights_;
    std::vector<int> bands_, pitches_;
    std::vector<double> work_, room_;
    const std::vector<double> hann_, slowHann_;
    std::array<double, kAll> many_ {}; // frequencies in each band
};

OnsetFinder::OnsetFinder() = default;
OnsetFinder::~OnsetFinder() = default;

void OnsetFinder::begin(const Format &format, double second)
{
    end();
    if (!ear_ || ear_->rate != format.rate)
        ear_ = std::make_unique<Ear>(format.rate);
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
    // Before its first frame there is silence, as much of it as any block wants.
    const auto before = int64_t(ear_->size) + ear_->reach();
    from_ = -before, lowFrom_ = -int64_t(ear_->slowSize);
    sound_.assign(size_t(before), 0.0);
    low_.assign(ear_->slowSize, 0.0);
    while (next_ < int64_t(std::ceil(second * Onsets::kPerSecond - 1e-9)))
        add({}, 0.0);
    const auto notes = size_t(std::ceil(second * kNotesPerSecond - 1e-9));
    out_.bass.resize(std::max(out_.bass.size(), notes));
    out_.chords.resize(out_.bass.size());
    nextNotes_ = int64_t(out_.bass.size());
}

void OnsetFinder::feed(const double *frames, int64_t count)
{
    fed_ += count;
    long_ = long_ || begins_ + double(fed_) / format_.rate > kLongest;
    if (long_)
        return;
    const size_t had = sound_.size();
    sound_.resize(had + size_t(count));
    for (size_t i = had; i < sound_.size(); ++i, frames += format_.channels)
        sound_[i] = 0.5 * ((left_ >= 0 ? frames[left_] : 0.0) + (right_ >= 0 ? frames[right_] : 0.0)) + (centre_ >= 0 ? 0.7 * frames[centre_] : 0.0);
    look();
}

// Every two blocks that are there.
void OnsetFinder::look()
{
    const int64_t there = from_ + int64_t(sound_.size());
    const auto startOf = [&](int64_t place) { return int64_t(std::llround((double(place) / Onsets::kPerSecond - begins_) * ear_->rate)) - int64_t(ear_->size) / 2; };
    for (; startOf(next_ + 1) + int64_t(ear_->size) <= there;) {
        Block one, two;
        double loud = 0.0, louder = 0.0;
        ear_->look(sound_.data() + (startOf(next_) - from_), sound_.data() + (startOf(next_ + 1) - from_), one, two, loud, louder);
        add(one, loud), add(two, louder);
    }
    const auto down = int64_t(ear_->down);
    for (int64_t at = (lowFrom_ + int64_t(low_.size())) * down; at + ear_->reach() < there; at += down)
        low_.push_back(ear_->slowed(sound_.data() + (at - from_)));
    const int64_t slow = lowFrom_ + int64_t(low_.size());
    const auto slowOf = [&](int64_t place) {
        return int64_t(std::llround((double(place) / kNotesPerSecond - begins_) * ear_->rate / double(down))) - int64_t(ear_->slowSize) / 2;
    };
    for (; slowOf(nextNotes_ + 1) + int64_t(ear_->slowSize) <= slow; nextNotes_ += 2) {
        std::array<std::array<float, 24>, 2> notes;
        ear_->look(low_.data() + (slowOf(nextNotes_) - lowFrom_), low_.data() + (slowOf(nextNotes_ + 1) - lowFrom_), notes);
        for (const auto &one : notes) {
            std::copy_n(one.begin(), 12, out_.bass.emplace_back().begin());
            std::copy_n(one.begin() + 12, 12, out_.chords.emplace_back().begin());
        }
    }
    // What no block wants any more goes, now and then.
    if (const int64_t gone = std::min(startOf(next_), slow * down - ear_->reach()) - from_; gone > 1 << 16) {
        sound_.erase(sound_.begin(), sound_.begin() + ptrdiff_t(gone));
        from_ += gone;
    }
    if (const int64_t gone = slowOf(nextNotes_) - lowFrom_; gone > 1 << 14) {
        low_.erase(low_.begin(), low_.begin() + ptrdiff_t(gone));
        lowFrom_ += gone;
    }
}

// Nothing more comes in this format. Behind its last frame there is silence.
void OnsetFinder::end()
{
    if (fed_ == 0 || long_)
        return;
    const double ends = begins_ + double(fed_) / ear_->rate;
    const auto last = int64_t(std::ceil(ends * Onsets::kPerSecond - 1e-9));
    sound_.resize(sound_.size() + 2 * ear_->size + (ear_->slowSize + 2) * ear_->down + size_t(2 * ear_->reach()) + ear_->rate / 20, 0.0);
    look();
    // The blocks went on into the silence.
    const auto keep = size_t(std::max<int64_t>(last - first_, 0));
    if (keep < blocks_.size() && first_ + int64_t(keep) > jumped_) {
        blocks_.resize(keep), powers_.resize(keep);
        next_ = last;
    }
    out_.bass.resize(std::min(out_.bass.size(), size_t(std::ceil(ends * kNotesPerSecond - 1e-9))));
    out_.chords.resize(out_.bass.size());
    fed_ = 0;
}

void OnsetFinder::add(const Block &block, double power)
{
    blocks_.push_back(block);
    powers_.push_back(power);
    ++next_;
    // A few seconds more than are wanted, because a part's last blocks may be taken back.
    while (jumped_ + kAround + 2 * int64_t(Onsets::kPerSecond) < next_)
        jump(jumped_++);
}

// How loud each band is in this place, against how loud the sound is around it, and how much louder that is than before.
void OnsetFinder::jump(int64_t of)
{
    const auto at = [&](int64_t place) { return powers_[size_t(place - first_)]; };
    if (of == 0) {
        for (counted_ = 0; counted_ <= kAround && counted_ < next_; ++counted_)
            around_ += at(counted_);
    } else {
        if (of + kAround < next_)
            around_ += at(of + kAround), ++counted_;
        if (of > kAround)
            around_ -= at(of - kAround - 1), --counted_;
    }
    const auto near = float(kStretched / (std::sqrt(std::max(around_, 0.0) / double(counted_)) + kQuiet));
    const Block &block = blocks_[size_t(of - first_)];
    Block &level = levels_[size_t(of % 3)];
    for (size_t i = 0; i < kAll; ++i)
        level[i] = std::log1p(near * block[i]);
    for (size_t r = 0, i = 0; r < kBands.size(); ++r) {
        float sum = 0.0f;
        for (const size_t to = i + kBands[r]; i < to; ++i)
            sum += block[i] * block[i];
        out_.loud[r].push_back(std::sqrt(sum / float(kBands[r])));
    }
    if (of >= 2) {
        const Block &before = levels_[size_t((of - 2) % 3)];
        for (size_t r = 0, i = 0; r < kBands.size(); ++r) {
            float sum = 0.0f;
            for (const size_t to = i + kBands[r]; i < to; ++i)
                sum += std::max(level[i] - before[i], 0.0f);
            out_.jumps[r].push_back(sum / float(kBands[r]));
        }
    } else if (of == 0) {
        for (std::vector<float> &one : out_.jumps)
            one.push_back(0.0f);
    }
    if (const int64_t gone = of - kAround - 1 - first_; gone > 4 * kAround) {
        blocks_.erase(blocks_.begin(), blocks_.begin() + ptrdiff_t(gone));
        powers_.erase(powers_.begin(), powers_.begin() + ptrdiff_t(gone));
        first_ += gone;
    }
}

Onsets OnsetFinder::finish()
{
    end();
    if (long_)
        return {};
    while (jumped_ < next_)
        jump(jumped_++);
    if (next_ > 1)
        for (std::vector<float> &one : out_.jumps)
            one.push_back(0.0f);
    return std::move(out_);
}

} // namespace srpss_audio
