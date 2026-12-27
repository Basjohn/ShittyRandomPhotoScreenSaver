#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <limits>
#include <utility>
#include <vector>

#include "container.h"

namespace srpss_audio {

// The way that playing on from the beginning has gone through a file. Where several pieces of it count to the same place, as
// in files put together or a piece that is there twice, the first one is heard, and what the file says of its places would
// lead a jump to any of them. So a jump into what was heard goes the same way once more, from a place that was kept here.
class Way {
public:
    struct Place {
        int64_t reached; // how far the sound had come there
        uint64_t at;     // in the file
    };

    // `apart`: so many bytes lie at least between two places that are kept.
    explicit Way(uint64_t apart) : apart_(apart) { }

    void begin() { places_.clear(), heard_ = 0, isOn_ = true; }
    void pass(const Place &place)
    {
        if (isOn_ && place.reached >= heard_ && (places_.empty() || place.at >= places_.back().at + apart_))
            places_.push_back(place);
    }
    void hear(int64_t until)
    {
        if (isOn_)
            heard_ = std::max(heard_, until);
    }
    // Whether what comes now belongs to it. Nothing is kept meanwhile. Both say how it was before.
    bool leave() { return std::exchange(isOn_, false); }
    void rejoin(bool wasOn) { isOn_ = wasOn; }

    // A jump. True: into what was heard or to its end, so it goes on from before(frame), and on this way.
    bool leads(int64_t frame) { return isOn_ = frame <= heard_; }
    // The last place that was passed before the sound had come farther than `frame`. Null: that is the beginning.
    const Place *before(int64_t frame) const
    {
        const auto behind = std::upper_bound(places_.begin(), places_.end(), frame, [](int64_t one, const Place &place) { return one < place.reached; });
        return behind == places_.begin() ? nullptr : &*std::prev(behind);
    }

    // Where to read on from to come to a frame farther on than that. The pieces' own numbers show the way there as long as
    // they rise from one end of the file to the other. Once two of them say that they do not, or that more bytes lie between
    // them than their sound can have, none is a guide, and it goes on along the known way.
    // `find(place, limit)` goes to the first whole piece that begins from place.at on and before `limit`, and says where it
    // belongs. False: there is none of this sound. `most`: the bytes that a frame can have. `hint`: a piece known to be there.
    template <typename Find>
    Place ahead(int64_t frame, uint64_t end, uint64_t most, const Find &find, const Place &hint = { 0, 0 })
    {
        const Place known = places_.back();
        Place low = known;
        int64_t above = std::numeric_limits<int64_t>::max(); // where the piece begins that was found at `high`
        const auto rises = [&](const Place &place) {
            return place.reached > low.reached && place.reached < above
                && (place.at - low.at) / most <= uint64_t(place.reached - low.reached);
        };
        if (hint.at > low.at && rises(hint))
            low = hint;
        for (uint64_t high = end; high > low.at + kReadThrough;) {
            const uint64_t middle = low.at + (high - low.at) / 2;
            Place found { 0, middle };
            if (!find(found, high))
                high = middle;
            else if (!rises(found))
                low = known, high = 0;
            else if (found.reached > frame)
                high = middle, above = found.reached;
            else
                low = found;
        }
        isOn_ = low.at == known.at;
        return low;
    }

private:
    const uint64_t apart_;
    std::vector<Place> places_;
    int64_t heard_ = 0; // how far the sound came on it
    bool isOn_ = false; // it goes on there now, and not behind a jump beyond it
};

} // namespace srpss_audio
