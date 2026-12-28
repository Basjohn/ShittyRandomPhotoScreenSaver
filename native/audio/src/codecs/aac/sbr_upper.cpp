// The upper half of HE-AAC's sound (ISO/IEC 14496-3, 4.6.18.6 to 4.6.18.8). Pieces of the lower half's bands are copied upwards.
// Where the file says so, a filter takes out what is a tone in them. Each band is then brought to its level, and noise and
// pure tones are added.
#include "sbr_upper.h"

#include <algorithm>
#include <cmath>

#include "sbr_tables.h"

namespace srpss_audio {

namespace {

constexpr uint32_t kBack = 2; // steps the filter looks back

double square(double value) { return value * value; }

// Two weights for the last two steps of a band, from which they foretell the next one best.
struct Foretelling {
    Complex one, two;

    explicit Foretelling(const Complex (*low)[kSbrLowBands], uint32_t band)
    {
        const auto at = [&](uint32_t step) { return low[step][band]; };
        Complex near, nearer, far; // sums over a step and the one before it, the same a step earlier, and two steps apart
        double last = 0, first = 0;
        for (uint32_t i = kBack; i < kSbrSteps + 8; ++i) {
            nearer = nearer + at(i) * mirrored(at(i - 1));
            near = near + at(i - 1) * mirrored(at(i - 2));
            far = far + at(i) * mirrored(at(i - 2));
            last += power(at(i - 1)), first += power(at(i - 2));
        }
        const double free = first * last - power(near) / (1 + 1e-6);
        if (free != 0)
            two = (1 / free) * (nearer * near - last * far);
        if (last != 0)
            one = (-1 / last) * (nearer + two * mirrored(near));
        if (!(power(one) < 16 && power(two) < 16)) // or no number, where the lower half is next to nothing
            one = two = {};
    }
};

} // namespace

void SbrUpper::run(const double *low, const SbrReader &reader, const SbrSide *side, uint32_t since, uint32_t tone, Complex (*all)[kSbrBands])
{
    const SbrBands &bands = reader.bands();
    const uint32_t from = side ? bands.from : kSbrLowBands, count = side ? bands.to - from : 0;
    std::copy_n(low_[kSbrSteps], kEarly * kSbrLowBands, low_[0]);
    analysis_.run(low, low_ + kEarly);
    for (uint32_t step = kEarly; step < kEarly + kSbrSteps; ++step)
        std::fill(low_[step] + from, low_[step] + kSbrLowBands, Complex {});

    std::fill_n(all[0], kSbrSteps * kSbrBands, Complex {});
    for (uint32_t step = 0; step < kSbrSteps; ++step) {
        std::copy_n(low_[step + kBack], step < lateSteps_ ? from_ : from, all[step]);
        if (step < lateSteps_)
            std::copy(late_[step] + from_, late_[step] + kSbrBands, all[step] + from_);
    }
    const uint32_t lateBefore = lateSteps_;
    lateSteps_ = 0;
    if (side) {
        flatten(bands, *side);
        if (reader.anew())
            going_ = false;
        Gains gains[kSbrMostParts];
        if (side->known) {
            Complex high[kMost][kSbrSteps + kLate] = {};
            copyUp(bands, *side, high);
            for (uint32_t part = 0; part < side->parts; ++part)
                weigh(reader, *side, part, high, gains[part]);
            const uint32_t begin = 2 * side->edges[0], end = 2 * side->edges[side->parts];
            // The gains of each step, and of the four before the first one.
            const double *copies[kSmooth + kSbrSteps + kLate], *noises[kSmooth + kSbrSteps + kLate];
            for (uint32_t i = 0; i < kSmooth; ++i)
                copies[i] = going_ ? copy_[i] : gains[0].copy, noises[i] = going_ ? noise_[i] : gains[0].noise;
            lateSteps_ = end - kSbrSteps;
            std::fill_n(late_[0], kLate * kSbrBands, Complex {});
            for (uint32_t part = 0, step = begin; part < side->parts; ++part) {
                const Gains &now = gains[part];
                for (; step < 2u * side->edges[part + 1]; ++step) {
                    const uint32_t at = kSmooth + step - begin;
                    copies[at] = now.copy, noises[at] = now.noise;
                    Complex *const to = step < kSbrSteps ? all[step] : late_[step - kSbrSteps];
                    if (step < lateBefore)
                        continue; // the packet before has said what is here
                    const uint32_t turned = tone + step;
                    for (uint32_t m = 0; m < count; ++m) {
                        double copy = now.copy[m], noise = now.calm ? now.noise[m] : 0;
                        if (now.calm && !reader.header().sharp) {
                            static constexpr double kWeights[] = { 0.33333333333333, 0.30150283239582, 0.21816949906249, 0.11516383427084,
                                                                   0.03183050093751 };
                            copy = noise = 0;
                            for (uint32_t i = 0; i <= kSmooth; ++i)
                                copy += kWeights[i] * copies[at - i][m], noise += kWeights[i] * noises[at - i][m];
                        }
                        Complex value = copy * high[m][step];
                        if (const double loud = now.tone[m]; loud > 0) { // a quarter of a turn each step
                            const double sign = turned & 2 ? -loud : loud;
                            if (turned & 1)
                                value.im += (from + m) & 1 ? -sign : sign;
                            else
                                value.re += sign;
                        } else {
                            const double *const chance = kSbrNoise[((since + step) * count + m + 1) % 512];
                            value = value + noise * Complex { chance[0], chance[1] };
                        }
                        to[from + m] = value;
                    }
                }
            }
            for (uint32_t i = 0; i < kSmooth; ++i) {
                double copy[kMost], noise[kMost];
                std::copy_n(copies[end - begin + i], kMost, copy), std::copy_n(noises[end - begin + i], kMost, noise);
                std::copy_n(copy, kMost, copy_[i]), std::copy_n(noise, kMost, noise_[i]);
            }
        }
        keepTones(bands, *side);
        going_ = side->known;
        hitLate_ = side->hit == int(side->parts);
    } else {
        going_ = hitLate_ = false;
        std::fill_n(tones_, kSbrBands, false);
    }
    from_ = from;
}

// How much of the lower half's own tones goes. It changes slowly: faster when it grows.
void SbrUpper::flatten(const SbrBands &bands, const SbrSide &side)
{
    static constexpr double kStrengths[] = { 0, 0.75, 0.9, 0.98 };
    for (uint32_t i = 0; i < bands.noises; ++i) { // the others wait until a header has so many again
        const uint8_t now = side.flatten[i];
        const double wanted = now + flattened_[i] == 1 ? 0.6 : kStrengths[now];
        const double part = wanted < strength_[i] ? 0.25 : 0.09375;
        const double next = (1 - part) * wanted + part * strength_[i];
        strength_[i] = next < 0.015625 ? 0 : next;
        flattened_[i] = now;
    }
}

void SbrUpper::copyUp(const SbrBands &bands, const SbrSide &side, Complex (*high)[kSbrSteps + kLate]) const
{
    const uint32_t begin = 2 * side.edges[0], end = 2 * side.edges[side.parts];
    for (uint32_t i = 0, m = 0, noise = 0; i < bands.copies; ++i)
        for (uint32_t k = 0; k < bands.copied[i].size; ++k, ++m) {
            while (bands.from + m >= bands.noiseEdges[noise + 1])
                ++noise;
            const uint32_t source = bands.copied[i].from + k;
            const double strength = strength_[noise];
            if (strength == 0) {
                for (uint32_t step = begin; step < end; ++step)
                    high[m][step] = low_[step + kBack][source];
                continue;
            }
            const Foretelling weights(low_, source);
            const Complex one = strength * weights.one, two = strength * strength * weights.two;
            for (uint32_t step = begin; step < end; ++step)
                high[m][step] = low_[step + kBack][source] + one * low_[step + kBack - 1][source] + two * low_[step][source];
        }
}

void SbrUpper::keepTones(const SbrBands &bands, const SbrSide &side)
{
    bool now[kSbrBands] = {};
    for (uint32_t i = 0; i < bands.levels[1]; ++i) {
        const uint32_t middle = (bands.edges[1][i] + bands.edges[1][i + 1]) / 2u;
        now[middle] = side.tones[i] && (int(side.parts) > side.hit || tones_[middle]);
    }
    std::copy_n(now, kSbrBands, tones_);
}

// Everything here is a power until the end.
void SbrUpper::weigh(const SbrReader &reader, const SbrSide &side, uint32_t part, const Complex (*high)[kSbrSteps + kLate], Gains &gains) const
{
    const SbrBands &bands = reader.bands();
    const uint32_t from = bands.from, count = bands.to - from, begin = 2 * side.edges[part], end = 2 * side.edges[part + 1];
    gains = {};
    gains.calm = int(part) != side.hit && !(part == 0 && hitLate_);

    bool tones[kMost] = {};
    for (uint32_t i = 0; i < bands.levels[1]; ++i) {
        const uint32_t middle = (bands.edges[1][i] + bands.edges[1][i + 1]) / 2u;
        tones[middle - from] = side.tones[i] && (int(part) >= side.hit || tones_[middle]);
    }

    double is[kMost], must[kMost]; // the copy's power, and the level it is to have
    for (uint32_t m = 0; m < count; ++m) {
        is[m] = 0;
        for (uint32_t step = begin; step < end; ++step)
            is[m] += power(high[m][step]);
        is[m] /= end - begin;
    }
    const uint8_t *const edges = bands.edges[side.fine[part]];
    const double *const noises = side.noise[side.noiseParts > 1 && side.edges[part] >= side.noiseEdges[1]];
    for (uint32_t i = 0, noise = 0; i < bands.levels[side.fine[part]]; ++i) {
        const uint32_t first = edges[i] - from, last = edges[i + 1] - from;
        if (!reader.header().each) {
            double sum = 0;
            for (uint32_t m = first; m < last; ++m)
                sum += is[m];
            std::fill(is + first, is + last, sum / (last - first));
        }
        const bool hasTone = std::any_of(tones + first, tones + last, [](bool one) { return one; });
        for (uint32_t m = first; m < last; ++m) {
            while (from + m >= bands.noiseEdges[noise + 1])
                ++noise;
            const double level = must[m] = side.levels[part][i], beside = noises[noise];
            gains.noise[m] = level * beside / (1 + beside);
            gains.tone[m] = tones[m] ? level / (1 + beside) : 0;
            gains.copy[m] = level / (1 + is[m]) * (hasTone ? beside / (1 + beside) : gains.calm ? 1 / (1 + beside) : 1);
        }
    }

    // No band is raised much more than its neighbours, and what that loses is made up for together.
    static constexpr double kLimits[] = { 0.70795, 1, 1.41254, 1e10 };
    for (uint32_t i = 0; i < bands.limits; ++i) {
        const uint32_t first = bands.limitEdges[i] - from, last = bands.limitEdges[i + 1] - from;
        double level = 1e-12, sum = 1e-12;
        for (uint32_t m = first; m < last; ++m)
            level += must[m], sum += is[m];
        const double most = std::min(1e10, level / sum * square(kLimits[reader.header().limit]));
        sum = 1e-12;
        for (uint32_t m = first; m < last; ++m) {
            if (gains.copy[m] > most)
                gains.noise[m] *= most / gains.copy[m], gains.copy[m] = most;
            sum += is[m] * gains.copy[m] + (gains.tone[m] > 0 ? gains.tone[m] : gains.calm ? gains.noise[m] : 0);
        }
        const double raise = std::min(square(1.584893192), level / sum);
        for (uint32_t m = first; m < last; ++m)
            gains.copy[m] *= raise, gains.noise[m] *= raise, gains.tone[m] *= raise;
    }
    for (uint32_t m = 0; m < count; ++m)
        gains.copy[m] = std::sqrt(gains.copy[m]), gains.noise[m] = std::sqrt(gains.noise[m]), gains.tone[m] = std::sqrt(gains.tone[m]);
}

void SbrElement::read(int64_t packet, const Bits *in, uint64_t end, bool checked)
{
    if (jumped_) {
        const auto known = after(headers_, packet - 1); // not its own, which would not divide anything anew
        const auto places = after(placesHeaders_, packet - 1);
        reader_.begin(known != headers_.begin() ? &known[-1].header : nullptr,
                      places != placesHeaders_.begin() ? &places[-1].header : nullptr, packet == 0);
        jumped_ = false;
    }
    there_ = in && reader_.read(*in, end, checked);
    if (!there_)
        return reader_.miss();
    auto here = after(headers_, packet);
    const bool kept = here != headers_.begin() && here[-1].packet == packet;
    if (reader_.anew()) {
        Header now { packet, reader_.header() };
        here -= kept;
        for (uint32_t c = 0; c < uppers_.size(); ++c) {
            now.begin[c] = 2 * reader_.side(c).edges[0];
            if (here != headers_.begin())
                now.tone[c] = here[-1].tone[c] + since(here[-1], packet, c) + now.begin[c];
        }
        if (kept)
            *here = now;
        else
            headers_.insert(here, now);
    } else if (kept && here - headers_.begin() > 1) {
        headers_.erase(here - 1); // it was kept when the packets before it were not known
    }
    for (uint32_t c = 0; c < uppers_.size(); ++c) {
        const Header &header = after(headers_, packet)[-1];
        since_[c] = since(header, packet, c);
        tone_[c] = header.tone[c] + since_[c];
    }
    if (const SbrPlacesHeader *const header = reader_.placesHeader()) {
        const auto next = after(placesHeaders_, packet);
        if (next == placesHeaders_.begin() || next[-1].header != *header)
            placesHeaders_.insert(next, { packet, *header });
    }
}

template <typename T>
typename std::vector<T>::iterator SbrElement::after(std::vector<T> &headers, int64_t packet)
{
    return std::upper_bound(headers.begin(), headers.end(), packet, [](int64_t at, const T &one) { return at < one.packet; });
}

void SbrElement::run(uint32_t channel, const double *low, double *sound)
{
    Complex all[kSbrSteps][kSbrBands];
    uppers_[channel].run(low, reader_, there_ ? &reader_.side(channel) : nullptr, since_[channel], tone_[channel], all);
    syntheses_[channel].run(all, halved_, sound);
}

void SbrElement::runPlaced(const double *low, double *left, double *right)
{
    Complex sides[2][kSbrSteps][kSbrBands];
    uppers_[0].run(low, reader_, there_ ? &reader_.side(0) : nullptr, since_[0], tone_[0], sides[0]);
    placer_.run(there_ ? reader_.places() : SbrPlaces::middle(), sides[0], sides[1]);
    syntheses_[0].run(sides[0], halved_, left);
    syntheses_[1].run(sides[1], halved_, right);
}

void SbrElement::reset()
{
    jumped_ = true;
    for (SbrUpper &upper : uppers_)
        upper.reset();
    placer_.reset();
    for (SbrSynthesis &synthesis : syntheses_)
        synthesis.reset();
}

} // namespace srpss_audio
