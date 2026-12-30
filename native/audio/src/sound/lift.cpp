#include "lift.h"

#include <algorithm>
#include <cmath>

#include "speakers.h"
#include "surround.h"

namespace srpss_audio {

namespace {

constexpr double kHighest = 9000.0;  // Hz
constexpr int64_t kSide = 3;         // blocks to either side that a block's shares are taken from as well
constexpr double kShared = 0.7;      // of the lift, what goes to the sound that both sides share. The rest is each side's own
constexpr double kWide = 28.0;       // Hz: so far from an overtone six tenths of the lift are left
constexpr size_t kRow = 6;           // left, right and centre, each with its two parts

double risen(double at) { return 0.5 - 0.5 * std::cos(kPi * std::clamp(at, 0.0, 1.0)); }

} // namespace

Lift::Lift(const Format &stream_)
    : stream(stream_), channels_(stream.channels), hop_(Fourier::hopOf(stream.rate)), size_(size_t(2 * hop_)),
      lines_(std::min(size_t(kHighest / stream.rate * double(size_)), size_ / 2 - 1)), fourier_(size_), range_(lines_ + 1)
{
    const uint32_t all = arrangement(stream);
    int channel = 0;
    for (uint32_t bit = 1; bit && channel < int(channels_); bit <<= 1)
        if (all & bit) {
            if (bit & (FrontLeft | FrontRight | FrontCenter))
                at_[bit == FrontLeft ? 0 : bit == FrontRight ? 1 : 2] = channel;
            ++channel;
        }
    if (channels_ == 1)
        at_[0] = at_[1] = 0, at_[2] = -1;
    for (size_t k = 1; k <= lines_; ++k) {
        const double high = std::log2(double(k) * stream.rate / double(size_));
        range_[k] = risen((high - std::log2(120.0)) / std::log2(250.0 / 120.0)) * risen((std::log2(kHighest) - high) / std::log2(kHighest / 5000.0));
    }
}

// The frequencies of a block. It begins a hop before the part with its number, so every part lies in two blocks.
const Lift::Trail::Look &Lift::look(Trail &trail, int64_t block, const Sound &sound) const
{
    Trail::Look &is = trail.looks[size_t(block + 8) % 8];
    if (is.block == block && !is.spectra.empty())
        return is;
    is.block = block;
    is.spectra.assign(kRow * (lines_ + 1), 0.0);
    is.powers.assign(3 * (lines_ + 1), 0.0);
    if (block < 0)
        return is;
    trail.sound.resize(size_ * channels_);
    trail.work.resize(2 * size_);
    trail.room.resize(2 * size_);
    sound(trail.sound.data(), (block - 1) * hop_, int64_t(size_));
    const auto of = [&](size_t i, size_t which) { return at_[which] >= 0 ? trail.sound[i * channels_ + size_t(at_[which])] : 0.0; };
    for (size_t i = 0; i < size_; ++i)
        trail.work[2 * i] = of(i, 0) * fourier_.window[i], trail.work[2 * i + 1] = of(i, 1) * fourier_.window[i];
    fourier_.transform(trail.work, trail.room);
    for (size_t k = 1; k <= lines_; ++k) {
        const double *const up = trail.work.data() + 2 * k, *const down = trail.work.data() + 2 * (size_ - k);
        double *const to = is.spectra.data() + kRow * k, *const power = is.powers.data() + 3 * k;
        to[0] = (up[0] + down[0]) / 2.0, to[1] = (up[1] - down[1]) / 2.0;
        to[2] = (up[1] + down[1]) / 2.0, to[3] = (down[0] - up[0]) / 2.0;
        power[0] = to[0] * to[0] + to[1] * to[1], power[1] = to[2] * to[2] + to[3] * to[3], power[2] = to[0] * to[2] + to[1] * to[3];
    }
    if (at_[2] >= 0) {
        for (size_t i = 0; i < size_; ++i)
            trail.work[2 * i] = of(i, 2) * fourier_.window[i], trail.work[2 * i + 1] = 0.0;
        fourier_.transform(trail.work, trail.room);
        for (size_t k = 1; k <= lines_; ++k)
            is.spectra[kRow * k + 4] = trail.work[2 * k], is.spectra[kRow * k + 5] = trail.work[2 * k + 1];
    }
    return is;
}

// What a block adds, into trail.now: left, right and centre in turn.
bool Lift::make(Trail &trail, int64_t block, const Sound &sound, const Tones &tones) const
{
    const VoiceLine::Aim aim = tones(block * hop_); // its middle
    const double amount = aim.amount();
    if (amount <= 0.0)
        return false;
    const Trail::Look *around[2 * kSide + 1];
    double weights[2 * kSide + 1];
    for (int64_t i = 0; i < 2 * kSide + 1; ++i) {
        around[i] = &look(trail, block - kSide + i, sound);
        weights[i] = std::pow(std::sin(kPi * double(i + 1) / double(2 * kSide + 2)), 2.0);
    }
    trail.now.assign(kOut * size_, 0.0);
    std::vector<double> &work = trail.work;
    const double *const spectra = around[kSide]->spectra.data();
    const double step = double(stream.rate) / double(size_), scale = 1.0 / double(size_);
    const double more = std::pow(10.0, kMore / 20.0) - 1.0, steady = std::pow(10.0, kSteady / 20.0) - 1.0;
    // How much of a frequency is an overtone, and how surely.
    const auto shareOf = [&](size_t k, const VoiceLine::Tone &tone) {
        if (tone.sure <= 0.0)
            return 0.0;
        const double at = double(k) * step / tone.height, off = (at - std::round(at)) * tone.height / kWide;
        return at < 0.5 ? 0.0 : tone.sure * std::exp(-0.5 * off * off);
    };
    const auto shared = [&](size_t k) {
        return aim.over * shareOf(k, aim.now) + (aim.over < 1.0 ? (1.0 - aim.over) * shareOf(k, aim.was) : 0.0);
    };
    // Two sounds are one complex one, and going back is going forth with both parts changed over.
    const auto put = [&](size_t k, double re, double im, double re2, double im2) {
        work[2 * k] = im + re2, work[2 * k + 1] = re - im2;
        work[2 * (size_ - k)] = re2 - im, work[2 * (size_ - k) + 1] = re + im2;
    };
    const auto back = [&](size_t first, size_t second) {
        fourier_.transform(work, trail.room);
        for (size_t i = 0; i < size_; ++i) {
            trail.now[kOut * i + first] = work[2 * i + 1] * fourier_.window[i] * scale;
            if (second < kOut)
                trail.now[kOut * i + second] = work[2 * i] * fourier_.window[i] * scale;
        }
    };
    work.assign(2 * size_, 0.0);
    for (size_t k = 1; k <= lines_; ++k) {
        const double share = shared(k), whole = range_[k] * (kShared * more * share + steady * (amount - share));
        double left = 0.0, right = 0.0, both = 0.0;
        for (size_t i = 0; i < std::size(around); ++i) {
            const double *const power = around[i]->powers.data() + 3 * k;
            left += weights[i] * power[0], right += weights[i] * power[1], both += weights[i] * power[2];
        }
        both = std::max(both, 0.0);
        const double least = std::sqrt(std::min(left, right)), most = std::sqrt(std::max(left, right));
        const double middle = least > 0.0 ? whole * centreOf(std::min(both / (least * most), 1.0), left, right, both) : 0.0;
        const double *const is = spectra + kRow * k, own = (1.0 - kShared) * more * share * range_[k];
        const double re = middle * (is[0] + is[2]), im = middle * (is[1] + is[3]);
        put(k, re + own * is[0], im + own * is[1], re + own * is[2], im + own * is[3]);
    }
    back(0, 1);
    if (at_[2] >= 0) {
        work.assign(2 * size_, 0.0);
        for (size_t k = 1; k <= lines_; ++k) {
            const double share = shared(k), whole = range_[k] * (more * share + steady * (amount - share));
            put(k, whole * spectra[kRow * k + 4], whole * spectra[kRow * k + 5], 0.0, 0.0);
        }
        back(2, kOut);
    }
    return true;
}

bool Lift::raise(Trail &trail, double *to, int64_t part, const Sound &sound, const Tones &tones) const
{
    const size_t half = kOut * size_t(hop_);
    std::fill_n(to, size_t(hop_) * channels_, 0.0);
    if (at_[0] < 0 || at_[1] < 0)
        return false;
    if (trail.made != part) {
        trail.isMade = make(trail, part, sound, tones);
        if (trail.isMade)
            trail.half.assign(trail.now.begin() + ptrdiff_t(half), trail.now.end());
    }
    const bool isNext = make(trail, part + 1, sound, tones), was = trail.isMade;
    if (was || isNext)
        for (size_t i = 0; i < size_t(hop_); ++i)
            for (size_t which = 0; which < (channels_ == 1 ? 1 : kOut); ++which)
                if (at_[which] >= 0)
                    to[i * channels_ + size_t(at_[which])] = (was ? trail.half[kOut * i + which] : 0.0) + (isNext ? trail.now[kOut * i + which] : 0.0);
    if (isNext)
        trail.half.assign(trail.now.begin() + ptrdiff_t(half), trail.now.end());
    trail.made = part + 1;
    trail.isMade = isNext;
    return was || isNext;
}

} // namespace srpss_audio
