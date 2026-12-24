#include "ring.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <type_traits>

namespace srpss_audio {

namespace {

constexpr double kLeastSeconds = 1.3; // of sound in the memory: the half second that is still to come, and what was

// Readers see every number whole, whatever they see of the others.
template <typename T>
void put(T &to, T value)
{
    std::atomic_ref<T>(to).store(value, std::memory_order_relaxed);
}

template <typename Record>
void putAll(std::byte *to, const Record &record)
{
    static_assert(std::is_trivially_copyable_v<Record> && sizeof(Record) % sizeof(uint64_t) == 0);
    uint64_t words[sizeof(Record) / sizeof(uint64_t)];
    std::memcpy(words, &record, sizeof(Record));
    for (size_t i = 0; i < std::size(words); ++i)
        put(reinterpret_cast<uint64_t *>(to)[i], words[i]);
}

// What it is when `now` follows `before`.
uint32_t beginning(const Segment *before, const Segment &now, uint32_t stream)
{
    if (!before || before->track != now.track)
        return ring::kNewTrack;
    if (now.rate == 0)
        return ring::kGap;
    return std::abs(now.frame - before->at(now.sound, stream)) > 2 ? ring::kJump : 0; // frames of unlike rates are rounded
}

} // namespace

uint32_t Ring::blockBytesFor(const Format &stream)
{
    uint32_t bytes = ring::kBlockBytes;
    while (double(bytes / (std::max(stream.channels, 1u) * sizeof(float))) * ring::kBlocks < kLeastSeconds * stream.rate)
        bytes *= 2;
    return bytes;
}

std::shared_ptr<Ring> Ring::make(const Format &stream, Reason &why)
{
    const uint32_t blockBytes = blockBytesFor(stream);
    auto memory = SharedMemory::make(ring::kHeaderBytes + ring::kBlocks * (sizeof(ring::Block) + size_t(blockBytes)), why);
    if (!memory)
        return nullptr;
    std::shared_ptr<Ring> made(new Ring(std::move(memory), blockBytes));
    made->begin(stream);
    return made;
}

Ring::Ring(std::unique_ptr<SharedMemory> memory, uint32_t blockBytes) : memory_(std::move(memory))
{
    ring::Head head {};
    std::copy(std::begin(ring::kMagic), std::end(ring::kMagic), head.magic);
    head.abi = SRPSS_AUDIO_RING_ABI;
    head.lanes = 1;
    head.bytes = memory_->bytes();
    putAll(memory_->data(), head);
    lane_.heads = ring::kHeaderBytes;
    lane_.sound = lane_.heads + ring::kBlocks * sizeof(ring::Block);
    lane_.blocks = ring::kBlocks;
    lane_.blockBytes = blockBytes;
    now_.open = 1;
}

Ring::~Ring()
{
    now_.open = 0;
    publish();
}

ring::Block &Ring::headOf(int64_t number) const
{
    return reinterpret_cast<ring::Block *>(memory_->data() + lane_.heads)[size_t(number % lane_.blocks)];
}

void Ring::publish()
{
    std::atomic_ref<uint64_t> turn(reinterpret_cast<ring::Head *>(memory_->data())->turn);
    const uint64_t before = turn.load(std::memory_order_relaxed);
    turn.store(before + 1, std::memory_order_relaxed);
    std::atomic_thread_fence(std::memory_order_release);
    putAll(memory_->data() + ring::kNowAt, now_);
    putAll(memory_->data() + ring::kLanesAt, lane_);
    turn.store(before + 2, std::memory_order_release);
}

void Ring::begin(const Format &stream)
{
    ++now_.epoch;
    lane_.rate = stream.rate;
    lane_.channels = stream.channels;
    lane_.layout = stream.layout;
    lane_.frames = stream.channels ? uint32_t(lane_.blockBytes / (stream.channels * sizeof(float))) : 0;
    lane_.written = 0;
    publish();
    ++turn_;
    for (uint32_t i = 0; i < lane_.blocks; ++i) {
        ring::Block &head = headOf(i);
        put(head.before, turn_);
        std::atomic_thread_fence(std::memory_order_release);
        put(head.number, int64_t(-1));
        std::atomic_ref<uint64_t>(head.after).store(turn_, std::memory_order_release);
    }
}

void Ring::back(int64_t place)
{
    if (place >= lane_.written)
        return;
    lane_.written = place;
    ++now_.revision;
    publish(); // before it is changed
}

void Ring::write(int64_t place, const float *sound, int64_t count, const std::vector<Segment> &segments)
{
    const uint32_t channels = lane_.channels;
    for (const int64_t frames = lane_.frames; count > 0;) {
        const int64_t number = place / frames, first = number * frames, at = place - first, now = std::min(count, frames - at);
        size_t which = segments.size() - 1;
        while (which > 0 && segments[which].sound >= place + now)
            --which;
        const Segment &is = segments[which];
        const int64_t from = std::max<int64_t>(is.sound - first, 0);

        ring::Block &head = headOf(number);
        auto *to = reinterpret_cast<float *>(memory_->data() + lane_.sound + size_t(number % lane_.blocks) * lane_.blockBytes);
        const bool goesOn = at > 0 && place == lane_.written && head.number == number;
        uint32_t heard = goesOn ? head.heard : 0;
        put(head.before, ++turn_);
        std::atomic_thread_fence(std::memory_order_release);
        for (size_t i = 0; !goesOn && i < size_t(at) * channels; ++i)
            put(to[i], 0.0f);
        to += size_t(at) * channels;
        for (int64_t i = 0; i < now; ++i)
            for (uint32_t c = 0; c < channels; ++c, ++to, ++sound) {
                put(*to, *sound);
                heard |= uint32_t(*sound != 0.0f) << c;
            }
        put(head.number, number);
        put(head.track, is.track);
        put(head.frame, from > 0 ? is.frame : is.at(first, lane_.rate));
        put(head.rate, is.rate);
        put(head.from, uint32_t(from));
        put(head.begins, is.sound >= first ? beginning(which > 0 ? &segments[which - 1] : nullptr, is, lane_.rate) : 0u);
        put(head.heard, heard);
        put(head.level, is.level);
        put(head.loudness, is.loudness);
        std::atomic_ref<uint64_t>(head.after).store(turn_, std::memory_order_release);
        place += now;
        count -= now;
        lane_.written = place;
    }
}

void Ring::tell(const Clock &clock, int64_t time)
{
    now_.renewed = time;
    now_.pace = clock.pace;
    now_.frame = clock.frame;
    now_.heard = clock.heard;
    now_.since = clock.since;
    now_.until = clock.until;
    now_.fadeFrom = clock.fade.from;
    now_.fadeTo = clock.fade.to;
    now_.fadeBegins = clock.fade.begins;
    now_.fadeFrames = clock.fade.frames;
    publish();
}

} // namespace srpss_audio
