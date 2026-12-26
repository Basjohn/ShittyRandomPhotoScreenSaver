#pragma once

#include <atomic>
#include <cmath>
#include <ctime>
#include <string>

#include "../../src/measure.h"
#include "../support.h"

namespace test {

// Somebody who does not want a song any more, and when that was. The time is this program's own on the processor, so that
// nothing else on the machine counts.
struct Stop {
    std::atomic<bool> is { false };
    std::atomic<std::clock_t> at { 0 };

    void now()
    {
        if (!is.load())
            at.store(std::clock()), is.store(true);
    }
};

// A file that is stopped at its n-th reading.
class StoppingReader final : public srpss_audio::Reader {
public:
    StoppingReader(srpss_audio::Reader &inner, uint32_t reads, Stop &stop) : inner_(inner), left_(reads), stop_(stop) { }
    uint64_t size() const override { return inner_.size(); }
    size_t read(uint64_t at, void *to, size_t n) override
    {
        if (left_ > 0 && --left_ == 0)
            stop_.now();
        return inner_.read(at, to, n);
    }

private:
    srpss_audio::Reader &inner_;
    uint32_t left_;
    Stop &stop_;
};

// Measures a song that is stopped at one of its readings, or by whoever else holds `stop`. In words what was wrong: it went
// on for more than `most` seconds after that, or what came of it is no number.
inline std::string stopped(srpss_audio::Reader &file, uint32_t reads, Stop &stop, double most)
{
    StoppingReader reader(file, reads, stop);
    const auto found = srpss_audio::measure(reader, 50, stop.is);
    const double late = stop.is.load() ? double(std::clock() - stop.at.load()) / CLOCKS_PER_SEC : 0.0;
    if (late > most)
        return "it went on for " + std::to_string(late) + " s after it was stopped";
    if (!found)
        return stop.is.load() ? "" : "nothing came of it, though nobody has stopped it";
    if (!std::isfinite(found->loudness.value_or(0.0)) || !std::isfinite(found->peak) || !std::isfinite(found->mixture))
        return "what was measured is no number";
    return found->frames < 0 ? "it has a length below nothing" : "";
}

} // namespace test
