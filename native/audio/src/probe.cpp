#include "probe.h"

#include <exception>
#include <memory>

#include "engine/song.h"

namespace srpss_audio {

std::optional<Probed> probe(Reader &reader, bool wantsCover, const std::atomic<bool> &stop)
{
    Song song(0, [&reader](const std::atomic<bool> &, Reason &) { return std::make_unique<Shared>(reader); });
    SongNotes notes(wantsCover);
    Probed found;
    try {
        uint64_t part = 0;
        do {
            Reason reason;
            // What is said of the song stands in front of its first part, or behind everything.
            const std::unique_ptr<Track> track = song.open(part, { stop }, reason, part ? nullptr : &notes, true);
            if (stop.load())
                return std::nullopt; // whatever was found out since then may be wrong
            if (!track) {
                song.lose(part, std::move(reason));
                break;
            }
            song.learn(part, *track);
            found.guessed = found.guessed || track->guessed();
            if (!part)
                found.loudness = track->loudness();
            found.packed += track->packed();
            part = song.after(part);
        } while (part);
        found.texts = notes.found(song.codec());
        found.cover = std::move(notes.cover);
    } catch (const std::exception &) {
        song.note(noMemory());
    }
    found.frames = song.frames(), found.codec = song.codec(), found.narrow = song.narrow();
    found.format = song.format(), found.trouble = song.trouble();
    return found;
}

} // namespace srpss_audio
