#pragma once

#include <optional>
#include <vector>

#include "sbr_song.h"

namespace test {

// A file of HE-AAC v2 for the second judge (crossed.cpp).
struct Crossed {
    Bytes one;   // nothing in it says any more that there are two sides, and every decoder plays one channel
    Bytes alike; // the levels of the two sides stand as they were, but it is not said how alike the sides are: they differ in loudness only
    Bytes even;  // nor that, and those of the file's bands that lie together in one of the filterbank have one level: the format cuts nothing into pieces
    std::vector<std::optional<DrawnPlaces>> places; // what each packet says of them, by the test's own reading
    int marks = 0, ends = 0; // packets that say something, and those in which it ends to the bit where it must
};
Crossed crossedOut(const Bytes &file);

// Its packets from the first one on that says something of two sides, as a file of frames.
Bytes fromItsSides(const Bytes &file);

} // namespace test
