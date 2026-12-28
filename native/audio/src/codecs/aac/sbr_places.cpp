// How HE-AAC's second version (ISO/IEC 14496-3, 8.6.4) becomes stereo here. The file says for bands of the one channel how much louder
// one side is than the other, and by that each band is shared out, in the filterbank that made the upper half. That gives the places
// of the sounds. What the file says of their width is read past: how alike the sides are, and how their phases lie.
#include "sbr_places.h"

#include <algorithm>
#include <cmath>
#include <iterator>

#include "sbr_places_tables.h"

namespace srpss_audio {

namespace {

// The left side's share of the power, by the steps from the most to the right to the most to the left.
struct Shares {
    double of[2][2 * 15 + 1] = {};

    Shares()
    {
        for (uint32_t fine = 0; fine < 2; ++fine)
            for (int step = -kPlaceMost[fine]; step <= kPlaceMost[fine]; ++step) {
                const double decibels = kPlaceDecibels[fine][std::abs(step)];
                of[fine][step + kPlaceMost[fine]] = 1 / (1 + std::pow(10, (step > 0 ? -decibels : decibels) / 10));
            }
    }
};

// Each band of the filterbank gets the place of the file's band it lies in, and the mean where several lie in it.
void spread(const SbrPlacesHeader &header, const int8_t *levels, double (&left)[kSbrBands])
{
    static const Shares shares;
    const SbrPlaceBands &bands = kPlaceBands[header.levels == 34];
    const auto share = [&] { return shares.of[header.fine][*levels++ + kPlaceMost[header.fine]]; };
    for (uint32_t band = 0; band < bands.shared; ++band) {
        double sum = 0;
        for (uint32_t i = 0; i < bands.inside[band]; ++i)
            sum += share();
        left[band] = sum / bands.inside[band];
    }
    for (const uint8_t *edge = bands.edges; *edge < kSbrBands; ++edge)
        std::fill(left + edge[0], left + edge[1], share());
}

} // namespace

SbrPlaces SbrPlaces::middle()
{
    SbrPlaces places;
    places.moments = 1, places.steps[0] = kSbrSteps;
    std::fill_n(places.left[0], kSbrBands, 0.5);
    return places;
}

void SbrPlacesReader::begin(const SbrPlacesHeader *header, bool first)
{
    *this = {};
    known_ = first;
    if (header)
        header_ = *header, told_ = true;
}

bool SbrPlacesReader::read(Bits in, uint64_t end, SbrPlaces &places)
{
    SbrPlacesReader next = *this;
    places = {};
    if (next.take(in, end, places)) {
        *this = next;
        return true;
    }
    miss();
    places = SbrPlaces::middle();
    return false;
}

bool SbrPlacesReader::take(Bits &in, uint64_t end, SbrPlaces &places)
{
    if (in.read(1)) {
        static constexpr uint8_t kCounts[] = { 10, 20, 34 };
        SbrPlacesHeader header;
        const auto readCount = [&](uint8_t &count, bool &second) { // six of eight numbers mean something
            const uint32_t mode = in.read(3);
            count = kCounts[mode % 3], second = mode >= 3;
            return mode < 6;
        };
        bool other = false;
        if ((in.read(1) && !readCount(header.levels, header.fine)) || (in.read(1) && !readCount(header.likenesses, other)))
            return false;
        header.more = in.read(1) != 0;
        header_ = header, told_ = true;
    }
    if (!told_)
        return false;

    const bool free = in.read(1) != 0; // the moments are told one by one
    const uint32_t code = in.read(2);
    places.moments = free ? code + 1 : (1u << code) / 2;
    for (uint32_t i = 0; i < places.moments; ++i) {
        places.steps[i] = uint8_t(free ? in.read(5) + 1 : kSbrSteps * (i + 1) / places.moments);
        if (i > 0 && places.steps[i] < places.steps[i - 1])
            return false;
    }
    if (header_.levels == 0) { // then all lies in the middle, from the first of these moments on
        std::fill_n(places.left[0], places.moments * kSbrBands, 0.5);
        std::fill(std::begin(before_), std::end(before_), int8_t(0)), known_ = true;
    }
    const int most = kPlaceMost[header_.fine];
    const uint32_t wide = header_.levels == 10 ? 2 : 1;
    for (uint32_t i = 0; i < places.moments && header_.levels > 0; ++i) {
        const bool inTime = in.read(1) != 0;
        const SbrFork *const book = kPlaceBooks[header_.fine][inTime];
        int8_t now[std::size(before_)] = {};
        int level = 0;
        for (uint32_t band = 0; band < header_.levels; ++band) {
            level = (inTime ? before_[band * wide] : level) + int(readTree(book, in)) - 2 * most;
            if (level < -most || level > most) {
                if (!inTime || known_)
                    return false;
                level = 0; // nobody knows what it is
            }
            std::fill_n(now + band * wide, wide, int8_t(level));
        }
        std::copy_n(now, std::size(before_), before_);
        known_ = known_ || !inTime;
        if (known_)
            spread(header_, before_, places.left[i]);
        else
            std::fill_n(places.left[i], kSbrBands, 0.5);
    }
    for (uint32_t i = 0; i < places.moments && header_.likenesses > 0; ++i) {
        const SbrFork *const book = kLikenessBooks[in.read(1)];
        for (uint32_t band = 0; band < header_.likenesses; ++band)
            readTree(book, in);
    }
    if (header_.more) {
        uint32_t bytes = in.read(4);
        bytes += bytes == 15 ? in.read(8) : 0;
        in.skip(uint64_t(bytes) * 8);
    }
    if (header_.levels == 0 && places.moments == 0)
        places = SbrPlaces::middle();
    return in.at() <= end;
}

// The gains of the two sides are the two legs of an arrow of one length, and from one place to the next the arrow turns evenly. So the
// sides have the same power together at every step.
void SbrPlacer::run(const SbrPlaces &places, Complex (*left)[kSbrBands], Complex (*right)[kSbrBands])
{
    const auto arrow = [](double share) { return Complex { std::sqrt(2 * share), std::sqrt(2 - 2 * share) }; };
    if (!begun_ && places.moments > 0)
        std::copy_n(places.left[0], kSbrBands, left_), begun_ = true;
    if (!begun_)
        std::fill_n(left_, kSbrBands, 0.5);
    uint32_t begin = 0;
    for (uint32_t moment = 0; moment <= places.moments; ++moment) {
        const bool last = moment == places.moments; // behind the last one nothing moves
        const uint32_t end = last ? kSbrSteps : places.steps[moment];
        const double *const to = last ? left_ : places.left[moment];
        for (uint32_t band = 0, next = 0; band < kSbrBands && begin < end; band = next) { // those that go the same way together
            for (next = band + 1; next < kSbrBands && left_[next] == left_[band] && to[next] == to[band]; ++next) { }
            const Complex there = arrow(to[band]);
            Complex gain = arrow(left_[band]), turn { 1, 0 };
            if (to[band] != left_[band]) {
                const Complex between = there * mirrored(gain);
                turn = turnedBy(std::atan2(between.im, between.re) / (end - begin));
            }
            for (uint32_t step = begin; step < end; ++step) {
                gain = step + 1 < end ? gain * turn : there;
                for (uint32_t k = band; k < next; ++k)
                    right[step][k] = gain.im * left[step][k], left[step][k] = gain.re * left[step][k];
            }
        }
        if (!last)
            std::copy_n(to, kSbrBands, left_);
        begin = end;
    }
}

} // namespace srpss_audio
