#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "../base/reason.h"

namespace srpss_audio {

// One band of an equalizer: an analog filter, which knows of no rate.
struct Band {
    enum class Kind : uint8_t { Bell, LowShelf, HighShelf };

    Kind kind = Kind::Bell;
    double frequency = 1000.0; // Hz: a bell's middle, or that of a shelf's slope, where half of the gain is reached
    double gain = 0.0;         // dB
    double width = 1.0;        // octaves: of a bell at half its gain. A shelf's slope overshoots below 1.9

    bool operator==(const Band &) const = default;
};

// What a band does: one c s^2 + b s + e over another one, where s is i at its frequency.
struct Shape {
    struct Half {
        double c = 0.0, b = 0.0, e = 1.0;
        double power(double x) const { return (e - c * x * x) * (e - c * x * x) + b * x * b * x; }
    };

    explicit Shape(const Band &band);
    // What it does to the power of a tone of so many Hz.
    double power(double at) const { return above.power(at / frequency) / below.power(at / frequency); }

    double frequency;
    Half above, below;
};

// What the user sets: sliders, bands of one's own, or both. Neither, or nothing but zeros: no equalizer.
struct Equalizing {
    std::vector<double> sliders {};   // dB. 10, 15 or 31 of them, evenly from low to high, or none
    std::vector<Band> bands {};
    std::optional<double> pregain {}; // dB. None: as much less as the curve's highest point is more

    bool operator==(const Equalizing &) const = default;
};

// The one curve that all of it makes together, the same at every rate. It goes through the values the sliders show: each is a
// bell that reaches its neighbours, and their gains are solved so that all of them together are right.
class Curve {
public:
    // Fails with what is wrong with the wish, and is flat then.
    Reason draw(const Equalizing &wish);

    bool flat() const { return bands_.empty() && pregain_ == 0.0; } // nothing is to be done
    const std::vector<Shape> &bands() const { return bands_; }
    double at(double frequency) const;          // dB, without the gain before it
    double highest() const { return highest_; } // dB, 0 or more
    double pregain() const { return pregain_; }

    static double slider(size_t which, size_t count); // its frequency

private:
    double farthest(double way) const;

    std::vector<Shape> bands_; // only those that do something
    double highest_ = 0.0, pregain_ = 0.0;
};

} // namespace srpss_audio
