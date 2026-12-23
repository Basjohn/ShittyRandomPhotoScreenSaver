#include "surround.h"

#include <cstring>

namespace srpss_audio {

namespace {

constexpr double kHighest = 20000.0; // Hz
constexpr int64_t kSide = 3;         // blocks to either side that a block's shares are taken from as well
constexpr int64_t kLooked = 2 * kSide + 1, kHeld = kSide + 1;

int64_t hopOf(uint32_t rate) { return int64_t(1) << std::clamp(int(std::lround(std::log2(rate / 46050.0))) + 10, 5, 20); }

// Two complex numbers multiplied, each as its real and its imaginary part.
__m128d times(__m128d a, __m128d b)
{
    const __m128d real = _mm_unpacklo_pd(b, b), imaginary = _mm_xor_pd(_mm_unpackhi_pd(b, b), _mm_set_pd(0.0, -0.0));
    return _mm_add_pd(_mm_mul_pd(a, real), _mm_mul_pd(_mm_shuffle_pd(a, a, 1), imaginary));
}

} // namespace

Surround::Surround(uint32_t rate)
    : hop_(hopOf(rate)), size_(size_t(2 * hop_)), lines_(std::min(size_t(kHighest / rate * double(size_)), size_ / 2 - 1)),
      window_(size_), turns_(size_ * 2)
{
    for (size_t i = 0; i < size_; ++i) {
        window_[i] = std::sin(kPi * (double(i) + 0.5) / double(size_)); // both halves of its square add up to one
        turns_[2 * i] = std::cos(2.0 * kPi * double(i) / double(size_));
        turns_[2 * i + 1] = -std::sin(2.0 * kPi * double(i) / double(size_));
    }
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

// From time to frequency, unscaled, four parts at once. `room` is as long as the values.
void Surround::transform(std::vector<double> &values, std::vector<double> &room) const
{
    const double *from = values.data();
    double *to = room.data();
    size_t length = size_, step = 1;
    for (; length > 2; length /= 4, step *= 4) {
        const size_t part = length / 4;
        for (size_t p = 0; p < part; ++p) {
            const __m128d once = _mm_loadu_pd(turns_.data() + 2 * p * step), twice = _mm_loadu_pd(turns_.data() + 4 * p * step),
                          thrice = _mm_loadu_pd(turns_.data() + 6 * p * step);
            for (size_t q = 0; q < step; ++q) {
                const double *const at = from + 2 * (q + step * p);
                const __m128d a = _mm_loadu_pd(at), b = _mm_loadu_pd(at + 2 * step * part), c = _mm_loadu_pd(at + 4 * step * part),
                              d = _mm_loadu_pd(at + 6 * step * part);
                const __m128d sum = _mm_add_pd(a, c), less = _mm_sub_pd(a, c), other = _mm_add_pd(b, d), apart = _mm_sub_pd(b, d);
                const __m128d turned = _mm_xor_pd(_mm_shuffle_pd(apart, apart, 1), _mm_set_pd(0.0, -0.0)); // by i
                double *const out = to + 2 * (q + 4 * step * p);
                _mm_storeu_pd(out, _mm_add_pd(sum, other));
                _mm_storeu_pd(out + 2 * step, times(_mm_sub_pd(less, turned), once));
                _mm_storeu_pd(out + 4 * step, times(_mm_sub_pd(sum, other), twice));
                _mm_storeu_pd(out + 6 * step, times(_mm_add_pd(less, turned), thrice));
            }
        }
        from = to;
        to = to == room.data() ? values.data() : room.data();
    }
    if (length == 2) {
        for (size_t q = 0; q < step; ++q) {
            const __m128d a = _mm_loadu_pd(from + 2 * q), b = _mm_loadu_pd(from + 2 * (q + step));
            _mm_storeu_pd(to + 2 * q, _mm_add_pd(a, b));
            _mm_storeu_pd(to + 2 * (q + step), _mm_sub_pd(a, b));
        }
        from = to;
    }
    if (from != values.data())
        values.swap(room);
}

// The newest block's frequencies, and how strong both channels are in each and how much they share.
void Surround::look(Trail &trail) const
{
    for (size_t i = 0; i < size_; ++i)
        _mm_storeu_pd(trail.work.data() + 2 * i, _mm_mul_pd(_mm_loadu_pd(trail.sound.data() + 2 * i), _mm_set1_pd(window_[i])));
    transform(trail.work, trail.other);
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
        shares[2 * k] = centre ? shared * least * (least + most) / (left + right + 2.0 * both) : 0.0;
        shares[2 * k + 1] = room * (1.0 - shared) * least / most;
    }

    // The two sides are one complex sound, and going back is going forth with both parts changed over.
    const double *const spectrum = trail.spectra.data() + size_t((trail.block - kSide) % kHeld) * 4 * (lines_ + 1);
    std::vector<double> &work = trail.work;
    const double scale = 1.0 / double(size_);
    const auto back = [&](std::vector<double> *real, std::vector<double> *imaginary) {
        transform(work, trail.other);
        for (std::vector<double> *row : { real, imaginary }) {
            if (!row)
                continue;
            const double *const from = work.data() + (row == real ? 1 : 0);
            double *const to = row->data();
            for (size_t i = 0; i < size_t(hop_); ++i) {
                to[i] = to[i + size_t(hop_)] + from[2 * i] * window_[i] * scale;
                to[i + size_t(hop_)] = from[2 * i + size_] * window_[i + size_t(hop_)] * scale;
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
