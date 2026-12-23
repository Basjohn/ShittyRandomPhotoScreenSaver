#pragma once

#include "tags.h"

// Monkey's Audio files. Its own SDK makes the sound of today's version (ape_sdk.cpp). What it cannot make is put together
// here (ape_pack.cpp): files with short packets, and those of older versions, from an encoder of the tests' own.
namespace test {

// A sound as a WAV file has it behind its head.
struct ApeSource {
    uint32_t rate = 0, channels = 0, bits = 0;
    Bytes raw;
    bool isFloat = false;

    uint32_t frameBytes() const { return channels * bits / 8; }
    int64_t frames() const { return int64_t(raw.size() / frameBytes()); }
};
ApeSource sourceOf(const Sound &sound);

// The head of its WAV file, with the speakers in it when they are named.
Bytes wavHead(const ApeSource &source, uint32_t speakers = 0);

// The SDK's encoder, and its decoder for a second opinion: false when it finds something wrong. `head` and `tail` are what
// the WAV file has before and behind the sound.
Bytes sdkPack(const ApeSource &source, int level, const Bytes &head = {}, const Bytes &tail = {});
bool sdkUnpack(const Bytes &file, Bytes &raw);

// Where a file's packets are, from its own table.
std::vector<Mark> apeMarks(const Bytes &file);

// How a file is put together.
struct ApeShape {
    uint32_t version = 3990, level = 2000;
    int64_t perPacket = 0;
    Bytes head {};
    size_t between = 0;      // bytes that belong to nobody behind each packet
    size_t spare = 0;        // places in the table that nothing uses
    bool peak = false;       // before 3.98: the loudest sample is told
    bool counted = true;     // before 3.98: how many places the table has
    bool wide = false;       // computed as the versions of 2019 to 2022 did with 24 bit sound
};
Bytes makeApe(const ApeSource &source, const ApeShape &shape, const std::vector<Bytes> &packets);
// Its packets, each from an SDK's file of its own, or from the tests' encoder.
std::vector<Bytes> sdkPackets(const ApeSource &source, const ApeShape &shape);
std::vector<Bytes> ownPackets(const ApeSource &source, const ApeShape &shape);

// srpss_audio_tests --pack FILE.wav --to FILE.ape --level N: a file for the second judge (judge_files.py).
int pack(int argc, char **argv);

} // namespace test
