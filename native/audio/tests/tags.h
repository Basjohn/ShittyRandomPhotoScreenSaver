#pragma once

#include <utility>

#include "support.h"

namespace test {

// Notes are written NAME=text everywhere here. The one called COVER is a picture, which every format keeps in its own way.
using Notes = std::vector<std::string>;
constexpr const char *kCover = "COVER";

inline std::pair<std::string, std::string> halves(const std::string &note)
{
    const size_t sign = note.find('=');
    return { note.substr(0, sign), note.substr(sign + 1) };
}

// A picture as FLAC has it: what it shows (3: the front), its kind, a word about it, its size, colours, itself.
inline Bytes pictureBlock(const std::string &picture, const std::string &kind = "image/jpeg")
{
    return Writer().be(3, 4).be(kind.size(), 4).text(kind).be(0, 4).be(8, 4).be(8, 4).be(24, 4).be(0, 4).be(picture.size(), 4).text(picture).data;
}

inline std::string inLetters(const Bytes &bytes) // base64
{
    static constexpr char kLetters[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    for (size_t i = 0; i < bytes.size(); i += 3) {
        const size_t n = std::min<size_t>(bytes.size() - i, 3);
        uint32_t three = 0;
        for (size_t k = 0; k < 3; ++k)
            three = (three << 8) | (k < n ? bytes[i + k] : 0u);
        for (size_t k = 0; k < 4; ++k)
            out += k <= n ? kLetters[(three >> (18 - 6 * k)) & 63] : '=';
    }
    return out;
}

// One of Vorbis' comments. A picture is written in letters here.
inline std::string vorbisComment(const std::string &note)
{
    const auto [name, text] = halves(note);
    return name == kCover ? "METADATA_BLOCK_PICTURE=" + inLetters(pictureBlock(text)) : note;
}

// All of them, as FLAC and Opus have them.
inline Bytes vorbisComments(const Notes &notes)
{
    Writer out;
    out.le(4, 4).text("test").le(notes.size(), 4);
    for (const std::string &note : notes) {
        const std::string whole = vorbisComment(note);
        out.le(whole.size(), 4).text(whole);
    }
    return out.data;
}

// An APE tag, for the end of a file.
inline Bytes apeTag(const Notes &notes)
{
    if (notes.empty())
        return {};
    Writer items;
    for (const std::string &note : notes) {
        const auto [name, text] = halves(note);
        if (name == kCover) // no text but bytes, with a file's name in front
            items.le(text.size() + 10, 4).le(2, 4).text("Cover Art (Front)").le(0, 1).text("cover.jpg").le(0, 1).text(text);
        else
            items.le(text.size(), 4).le(0, 4).text(name).le(0, 1).text(text);
    }
    const auto edge = [&](uint32_t flags) {
        Writer out;
        out.text("APETAGEX").le(2000, 4).le(items.data.size() + 32, 4).le(notes.size(), 4).le(0x80000000u | flags, 4).le(0, 8);
        return out.data;
    };
    return Writer().bytes(edge(0x20000000u)).bytes(items.data).bytes(edge(0)).data;
}

// One frame of an ID3 tag.
struct Id3Frame {
    std::string name;
    Bytes body;
    uint32_t flags = 0;
};

inline Bytes safe32(uint64_t value) // four times seven bits
{
    Bytes out;
    for (int i = 3; i >= 0; --i)
        out.push_back(uint8_t((value >> (7 * i)) & 0x7F));
    return out;
}

inline Id3Frame textFrame(const std::string &note, const std::string &name = "TXXX")
{
    const auto [called, text] = halves(note);
    if (called == kCover)
        return { "APIC", Writer().le(0, 1).text("image/jpeg").le(0, 1).le(3, 1).le(0, 1).text(text).data };
    return { name, Writer().le(0, 1).text(called).le(0, 1).text(text).data };
}

// Version 2, 3 or 4; `flags` are the whole tag's. `plainSizes`: version 4 with the sizes of version 3, as some write it.
inline Bytes id3Tag(int version, const std::vector<Id3Frame> &frames, uint32_t flags = 0, bool plainSizes = false)
{
    Writer inside;
    for (const Id3Frame &frame : frames) {
        inside.text(frame.name);
        if (version == 2)
            inside.be(frame.body.size(), 3);
        else if (version == 3 || plainSizes)
            inside.be(frame.body.size(), 4).be(frame.flags, 2);
        else
            inside.bytes(safe32(frame.body.size())).be(frame.flags, 2);
        inside.bytes(frame.body);
    }
    inside.be(0, 50); // room for more
    return Writer().text("ID3").le(uint64_t(version), 1).le(0, 1).le(flags, 1).bytes(safe32(inside.data.size())).bytes(inside.data).data;
}

} // namespace test
