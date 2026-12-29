#pragma once

#include <cstdint>
#include <memory>
#include <vector>

#include "filters.h"
#include "fourier.h"

namespace srpss_audio {

// How much of left and right together belongs in the middle between them, in one frequency: `shared` says how alike they are,
// from 0 to 1, `both` how much they have in common, and the first two how strong each of them is.
inline double centreOf(double shared, double left, double right, double both)
{
    const double least = std::sqrt(std::min(left, right)), most = std::sqrt(std::max(left, right));
    return shared * least * (least + most) / (left + right + 2.0 * both);
}

// What of a stereo sound belongs to other speakers. It looks at both channels in blocks of about 43 ms, frequency by
// frequency: what they share is for the centre, and what neither shares nor lies on one side only is the room. Only shares
// of the sound are taken out, never anything added, so whoever subtracts them from the front gets the sound back when all
// of it comes together again. The shares follow how the two channels are related, never how loud they are.
class Surround {
public:
    explicit Surround(uint32_t rate);

    int64_t ahead() const { return 5 * hop_; }
    int64_t memory() const { return 10 * hop_; }

    struct Trail {
        std::vector<double> sound;           // the newest block, left and right in turn
        std::vector<double> spectra, powers; // of the last blocks
        std::vector<double> centre, left, right; // what comes out until the next block, and the half that is still to come
        std::vector<double> work, other, shares; // room to compute in
        int64_t block = 0;  // counts them
        int64_t silent = 0; // the last so many frames were nothing
    };
    void begin(Trail &trail) const;
    // `count` frames go in, `place` is the first one's. What comes out belongs to the frames that lie ahead() before them:
    // what goes to the centre, and `room` of the room to either side of the listener.
    struct Shares {
        double *centre, *left, *right;
    };
    void pass(Trail &trail, const double *left, const double *right, const Shares &to, int64_t count, int64_t place, bool centre,
              double room) const;

private:
    void look(Trail &trail) const;
    void make(Trail &trail, bool centre, double room) const;

    const int64_t hop_;  // frames from block to block: half of one
    const size_t size_;  // frames of a block
    const size_t lines_; // frequencies that are looked at, from the lowest on. Above 20 kHz all stays in front
    const Fourier fourier_;
};

} // namespace srpss_audio
