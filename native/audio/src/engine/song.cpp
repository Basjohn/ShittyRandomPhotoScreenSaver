#include "song.h"

#include <algorithm>
#include <exception>

namespace srpss_audio {

namespace {

constexpr size_t kMostParts = 1000;

// As many frames of another rate, to the nearest one.
int64_t convert(int64_t frames, uint32_t from, uint32_t to)
{
    if (from == to || from == 0)
        return frames;
    return (std::clamp<int64_t>(frames, 0, kFarthest) * to + from / 2) / from;
}

} // namespace

Song::Song(uint64_t id, Opener opener) : id_(id), opener_(std::move(opener)), parts_(1) { count(); }

std::unique_ptr<Track> Song::open(uint64_t part, const Reading &reading, Reason &reason, TagListener *also, bool mayGuess) const
{
    std::unique_ptr<Reader> reader = opener_(reading.stop, reason);
    return reader ? Track::open(std::make_unique<Stoppable>(std::move(reader), reading), reason, part, also, mayGuess) : nullptr;
}

size_t Song::indexOf(uint64_t part) const
{
    return size_t(std::lower_bound(parts_.begin(), parts_.end(), part, [](const Part &one, uint64_t place) { return one.place < place; })
                  - parts_.begin());
}

// Where each part begins in the song.
void Song::count()
{
    int64_t begins = 0;
    for (Part &part : parts_) {
        part.begins = begins;
        if (begins >= 0)
            begins = part.frames < 0 ? -1 : begins + convert(part.frames, part.format.rate, parts_.front().format.rate);
    }
    frames_ = begins;
}

bool Song::learn(uint64_t part, const Track &track)
{
    std::lock_guard lock(mutex_);
    const size_t i = indexOf(part);
    if (i == parts_.size() || parts_[i].place != part)
        return false; // it was lost meanwhile
    bool isNews = parts_[i].format.rate == 0;
    parts_[i].format = track.format();
    if (i == 0)
        codec_ = track.codec();
    narrow_ = narrow_ || track.narrow();
    if (parts_[i].gaps != track.gaps()) {
        parts_[i].gaps = track.gaps();
        isNews = true;
    }
    const uint64_t next = track.next() > part && track.next() < limit_ ? track.next() : 0;
    if (const size_t behind = i + 1; next && (behind == parts_.size() || parts_[behind].place > next)) {
        if (parts_.size() >= kMostParts) {
            limit_ = next;
            if (!trouble_.failed())
                trouble_ = unsupported("The sound of the file changes its kind too often.");
        } else {
            parts_.insert(parts_.begin() + ptrdiff_t(behind), Part { next });
        }
        isNews = true;
    }
    // A part that was opened once more does not know yet what the way through it had shown.
    const uint64_t known = i + 1 < parts_.size() ? parts_[i + 1].place : 0;
    if (track.frames() >= 0 && track.frames() != parts_[i].frames && (next == known || next >= limit_)) {
        parts_[i].frames = track.frames();
        isNews = true;
    }
    if (isNews)
        count();
    return isNews;
}

void Song::lose(uint64_t part, Reason reason)
{
    std::lock_guard lock(mutex_);
    limit_ = std::min(limit_, part);
    parts_.erase(parts_.begin() + ptrdiff_t(std::max<size_t>(indexOf(part), 1)), parts_.end());
    if (!trouble_.failed())
        trouble_ = std::move(reason);
    count();
}

void Song::note(Reason reason)
{
    std::lock_guard lock(mutex_);
    if (!trouble_.failed())
        trouble_ = std::move(reason);
}

bool Song::explore(const std::atomic<bool> &stop)
{
    uint64_t part = 0;
    {
        std::lock_guard lock(mutex_);
        const auto unknown = std::find_if(parts_.begin(), parts_.end(), [](const Part &one) { return one.format.rate == 0; });
        if (unknown == parts_.end() || exploring_)
            return false;
        exploring_ = true;
        part = unknown->place;
    }
    Reason reason;
    std::unique_ptr<Track> track;
    try {
        track = open(part, { stop }, reason);
        if (track && !stop.load())
            learn(part, *track);
    } catch (const std::exception &) { // that says nothing about the part
        std::lock_guard lock(mutex_);
        exploring_ = false;
        throw;
    }
    if (!track && !stop.load())
        lose(part, std::move(reason));
    std::lock_guard lock(mutex_);
    exploring_ = false;
    return true;
}

CodecId Song::codec()
{
    std::lock_guard lock(mutex_);
    return codec_;
}

bool Song::narrow()
{
    std::lock_guard lock(mutex_);
    return narrow_;
}

Format Song::format()
{
    std::lock_guard lock(mutex_);
    return parts_.front().format;
}

int64_t Song::frames()
{
    std::lock_guard lock(mutex_);
    return frames_;
}

Reason Song::trouble()
{
    std::lock_guard lock(mutex_);
    return trouble_;
}

std::vector<Gap> Song::gaps()
{
    std::lock_guard lock(mutex_);
    std::vector<Gap> all;
    for (const Part &part : parts_)
        for (const Gap &gap : part.gaps)
            if (part.begins >= 0) {
                const uint32_t from = part.format.rate, to = parts_.front().format.rate;
                all.push_back({ part.begins + convert(gap.frame, from, to), convert(gap.frames, from, to), gap.exact });
            }
    return all;
}

uint64_t Song::after(uint64_t part)
{
    std::lock_guard lock(mutex_);
    const size_t behind = indexOf(part + 1);
    return behind < parts_.size() ? parts_[behind].place : 0;
}

uint64_t Song::partAt(int64_t frame)
{
    std::lock_guard lock(mutex_);
    uint64_t found = 0;
    for (const Part &part : parts_)
        if (part.begins >= 0 && part.begins <= frame)
            found = part.place;
    return found;
}

int64_t Song::toSong(uint64_t part, int64_t frame)
{
    std::lock_guard lock(mutex_);
    const size_t i = indexOf(part);
    if (i == parts_.size())
        return std::max<int64_t>(frames_, 0); // the song ends before it now
    return std::max<int64_t>(parts_[i].begins, 0) + convert(frame, parts_[i].format.rate, parts_.front().format.rate);
}

int64_t Song::toPart(uint64_t part, int64_t frame)
{
    std::lock_guard lock(mutex_);
    const size_t i = indexOf(part);
    if (i == parts_.size())
        return 0;
    return convert(std::max<int64_t>(frame - std::max<int64_t>(parts_[i].begins, 0), 0), parts_.front().format.rate, parts_[i].format.rate);
}

} // namespace srpss_audio
