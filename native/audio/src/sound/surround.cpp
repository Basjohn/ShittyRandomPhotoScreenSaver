#include "surround.h"

namespace srpss_audio {

namespace {

constexpr double kHighest = 20000.0; // Hz
constexpr int64_t kSide = 3;         // blocks to either side that a block's shares are taken from as well
constexpr int64_t kLooked = 2 * kSide + 1, kHeld = kSide + 1;

} // namespace

Surround::Surround(uint32_t rate)
    : hop_(Fourier::hopOf(rate)), size_(size_t(2 * hop_)), lines_(std::min(size_t(kHighest / rate * double(size_)), size_ / 2 - 1)),
      fourier_(size_)
{
}

void Surround::begin(Trail &trail) const
{
    trail.sound.assign(2 * size_, 0.0);
    trail.spectra.assign(size_t(kHeld) * 4 * (lines_ + 1), 0.0);
    trail.powers.assign(size_t(kLooked) * 3 * (lines_ + 1), 0.0);
    trail.shares.assign(2 * (lines_ + 1), 0.0);
    trail.work.assign(2 * size_, 0.0);
    trail.other.assign(2 * size_, 0.0);
    for (std::vector<double> *row : { &trail.centre, &trail.left, &trail.right })
        row->assign(size_, 0.0);
    trail.block = kLooked;
    trail.silent = memory();
}

// The newest block's frequencies, and how strong both channels are in each and how much they share.
void Surround::look(Trail &trail) const
{
    for (size_t i = 0; i < size_; ++i)
        _mm_storeu_pd(trail.work.data() + 2 * i, _mm_mul_pd(_mm_loadu_pd(trail.sound.data() + 2 * i), _mm_set1_pd(fourier_.window[i])));
    fourier_.transform(trail.work, trail.other);
    double *spectrum = trail.spectra.data() + size_t(trail.block % kHeld) * 4 * (lines_ + 1);
    double *power = trail.powers.data() + size_t(trail.block % kLooked) * 3 * (lines_ + 1);
    for (size_t k = 1; k <= lines_; ++k) {
        const double *const up = trail.work.data() + 2 * k, *const down = trail.work.data() + 2 * (size_ - k);
        const double lr = (up[0] + down[0]) / 2.0, li = (up[1] - down[1]) / 2.0;
        const double rr = (up[1] + down[1]) / 2.0, ri = (down[0] - up[0]) / 2.0;
        spectrum[4 * k] = lr, spectrum[4 * k + 1] = li, spectrum[4 * k + 2] = rr, spectrum[4 * k + 3] = ri;
        power[3 * k] = lr * lr + li * li;
        power[3 * k + 1] = rr * rr + ri * ri;
        power[3 * k + 2] = lr * rr + li * ri;
    }
}

// The block that has kSide newer ones behind it, taken apart.
void Surround::make(Trail &trail, bool centre, double room) const
{
    std::fill(trail.shares.begin(), trail.shares.end(), 0.0);
    double *const shares = trail.shares.data();
    std::vector<double> &sums = trail.other; // power left, power right and what they share, of all blocks around it
    std::fill_n(sums.begin(), 3 * (lines_ + 1), 0.0);
    for (int64_t i = 0; i < kLooked; ++i) {
        const double *const power = trail.powers.data() + size_t((trail.block - i) % kLooked) * 3 * (lines_ + 1);
        const double sine = std::sin(kPi * double(i + 1) / double(kLooked + 1)), weight = sine * sine;
        for (size_t k = 3; k < 3 * (lines_ + 1); ++k)
            sums[k] += weight * power[k];
    }
    for (size_t k = 1; k <= lines_; ++k) {
        const double left = sums[3 * k], right = sums[3 * k + 1], both = std::max(sums[3 * k + 2], 0.0);
        const double least = std::sqrt(std::min(left, right)), most = std::sqrt(std::max(left, right));
        if (!(least > 0.0))
            continue; // it lies on one side only, or there is nothing
        const double shared = std::min(both / (least * most), 1.0);
        shares[2 * k] = centre ? centreOf(shared, left, right, both) : 0.0;
        shares[2 * k + 1] = room * (1.0 - shared) * least / most;
    }

    // The two sides are one complex sound, and going back is going forth with both parts changed over.
    const double *const spectrum = trail.spectra.data() + size_t((trail.block - kSide) % kHeld) * 4 * (lines_ + 1);
    std::vector<double> &work = trail.work;
    const double scale = 1.0 / double(size_);
    const auto back = [&](std::vector<double> *real, std::vector<double> *imaginary) {
        fourier_.transform(work, trail.other);
        for (std::vector<double> *row : { real, imaginary }) {
            if (!row)
                continue;
            const double *const from = work.data() + (row == real ? 1 : 0);
            double *const to = row->data();
            for (size_t i = 0; i < size_t(hop_); ++i) {
                to[i] = to[i + size_t(hop_)] + from[2 * i] * fourier_.window[i] * scale;
                to[i + size_t(hop_)] = from[2 * i + size_] * fourier_.window[i + size_t(hop_)] * scale;
            }
        }
    };
    if (centre) {
        std::fill(work.begin(), work.end(), 0.0);
        for (size_t k = 1; k <= lines_; ++k) {
            const double *const of = spectrum + 4 * k;
            const double real = shares[2 * k] * (of[0] + of[2]), imaginary = shares[2 * k] * (of[1] + of[3]);
            work[2 * k] = imaginary, work[2 * k + 1] = real;
            work[2 * (size_ - k)] = -imaginary, work[2 * (size_ - k) + 1] = real;
        }
        back(&trail.centre, nullptr);
    }
    if (room > 0.0) {
        std::fill(work.begin(), work.end(), 0.0);
        for (size_t k = 1; k <= lines_; ++k) {
            const double *const of = spectrum + 4 * k, share = shares[2 * k + 1], c = shares[2 * k];
            const double lr = share * (of[0] - c * (of[0] + of[2])), li = share * (of[1] - c * (of[1] + of[3]));
            const double rr = share * (of[2] - c * (of[0] + of[2])), ri = share * (of[3] - c * (of[1] + of[3]));
            work[2 * k] = li + rr, work[2 * k + 1] = lr - ri;
            work[2 * (size_ - k)] = rr - li, work[2 * (size_ - k) + 1] = lr + ri;
        }
        back(&trail.left, &trail.right);
    }
}

void Surround::pass(Trail &trail, const double *left, const double *right, const Shares &to, int64_t count, int64_t place, bool centre,
                    double room) const
{
    for (int64_t done = 0; done < count;) {
        const int64_t part = (place + done) % hop_, n = std::min(hop_ - part, count - done);
        if (part == 0) { // a block is whole
            if (trail.silent < memory()) {
                look(trail);
                make(trail, centre, room);
                ++trail.block;
            }
            std::copy(trail.sound.begin() + ptrdiff_t(size_), trail.sound.end(), trail.sound.begin());
        }
        bool nothing = true;
        double *const sound = trail.sound.data() + size_ + 2 * part;
        for (int64_t i = 0; i < n; ++i) {
            sound[2 * i] = left[done + i];
            sound[2 * i + 1] = right[done + i];
            nothing = nothing && left[done + i] == 0.0 && right[done + i] == 0.0;
        }
        trail.silent = nothing ? trail.silent + n : 0;
        std::copy_n(trail.centre.begin() + ptrdiff_t(part), n, to.centre + done);
        std::copy_n(trail.left.begin() + ptrdiff_t(part), n, to.left + done);
        std::copy_n(trail.right.begin() + ptrdiff_t(part), n, to.right + done);
        done += n;
    }
}

} // namespace srpss_audio
