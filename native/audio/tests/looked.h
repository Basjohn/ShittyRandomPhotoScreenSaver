#pragma once

#include "../src/measure.h"
#include "../src/probe.h"
#include "support.h"

namespace test {

inline srpss_audio::Probed looked(const Bytes &file)
{
    MemoryReader reader(file);
    return *srpss_audio::probe(reader, false, kNoStop);
}

// A file that says nowhere how long it is, is looked at: its length is right up to this share of it and called a guess. Whoever
// plays it or measures it has the exact one, from the beginning on.
inline srpss_audio::Probed proveGuess(const Bytes &file, double share)
{
    const srpss_audio::Probed is = looked(file);
    CHECK(is.guessed && !is.trouble.failed());
    srpss_audio::Reason reason;
    const auto track = openTrack(file, reason);
    CHECK(track != nullptr);
    CHECK(!track->guessed());
    const int64_t told = track->frames(), all = int64_t(readOn(*track).size() / track->format().frameBytes());
    CHECK_SAME(told, all);
    MemoryReader reader(file);
    CHECK_SAME(srpss_audio::measure(reader, 10, kNoStop)->frames, all);
    note("a guess of " + std::to_string(is.frames) + " frames, and there are " + std::to_string(all));
    CHECK(std::abs(double(is.frames - all)) <= share * double(all));
    CHECK(is.format == track->format());
    CHECK_SAME(is.packed, track->packed());
    return is;
}

} // namespace test
