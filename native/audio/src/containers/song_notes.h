#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "../codecs/codec.h"
#include "picture.h"
#include "tags.h"

namespace srpss_audio {

// What a file says of itself in words, all of it as UTF-8. Nothing said: an empty text, an empty list, a number below 0.
struct SongTexts {
    std::string title, album, comment;
    std::string artist, albumArtist;                           // as they are credited, in one text: "One feat. Two"
    std::string date;                                          // as it is written: a year, a day or more
    std::string originalDate;                                  // when the song came out first
    std::string titleSort, artistSort, albumSort, albumArtistSort, composerSort; // as they stand in a list: "Beatles, The"
    std::vector<std::string> artists, albumArtists, genres, composers; // the single names
    std::vector<std::string> moods;
    // The numbers that MusicBrainz has given the recording, its place on the release, the release and all its editions
    // together; then its artists and the release's.
    std::string recordingId, releaseTrackId, releaseId, releaseGroupId;
    std::vector<std::string> artistIds, albumArtistIds;
    bool isCompilation = false;
    bool hasLyrics = false;
    int rating = -1; // 1 to 100
    int year = -1, track = -1, tracks = -1, disc = -1, discs = -1;
};

struct Cover {
    PictureHead head;
    uint64_t size = 0;          // in bytes
    bool isFront = false;       // the file calls it the front cover
    std::vector<uint8_t> bytes; // only if they were asked for
};

// Gathers what the tags of one file say of the song. The kind of tag that belongs to the format counts first, and the others
// fill what it leaves open: note by note, so that two tags never mix within one.
class SongNotes final : public TagListener {
public:
    explicit SongNotes(bool wantsBytes) : wantsBytes_(wantsBytes) { }

    void begin(TagKind kind) override;
    bool wants(std::string_view name, uint64_t letters) const override;
    void note(std::string_view name, std::string_view text) override;
    bool wantsPictures() const override { return true; }
    void picture(const TagPicture &picture) override;

    SongTexts found(CodecId codec) const;
    std::optional<Cover> cover; // the best one: the front, else one that says nothing of what it shows, else any

    enum Field : uint8_t { Title, Artist, AlbumArtist, Album, Track, Tracks, Disc, Discs, Date, DayAndMonth, Genre, Composer, Comment,
                           Artists, AlbumArtists, TitleSort, ArtistSort, AlbumSort, AlbumArtistSort, ComposerSort, Original, Compilation,
                           Mood, Rating, Lyrics, RecordingId, ReleaseTrackId, ReleaseId, ReleaseGroupId, ArtistIds, AlbumArtistIds, kFields };

private:
    struct Said {
        int order = 0; // of the name that said it: a better one takes its place. 0: nothing is said
        std::vector<std::string> texts;
    };
    struct Tag {
        TagKind kind;
        std::array<Said, kFields> said;
    };

    const bool wantsBytes_;
    std::vector<Tag> tags_;
    TagKind kind_ = TagKind::Comments;
    bool isNew_ = true;      // the next note is the first one of its tag
    size_t room_ = 1u << 20; // bytes of text that are still taken
    int rank_ = -1;          // of the cover
};

// Text of a tag that names no coding, or Latin-1, made UTF-8 without a fault: what is none is read as Windows-1252, which older
// programs wrote there. Without marks that nobody sees, and without spaces around it.
std::string readable(std::string_view text);

} // namespace srpss_audio
