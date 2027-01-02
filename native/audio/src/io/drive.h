#pragma once

#include <atomic>
#include <memory>
#include <string>

namespace srpss_audio {

// What answers for a file, or does not: a disk, or a computer on the network. A drive that is gone may keep a thread for
// good, so each has a count of its own, and the files on all the others can still be opened.
struct FileDrive {
    static constexpr int kMostLeft = 8;
    std::atomic<int> left { 0 }; // threads that nobody waits for any more and that have not ended yet (FileThread)
    bool hasTooMany() const { return left.load() >= kMostLeft; }

    // The one a file lies on, for the whole program. It is told from the name alone: the drive itself is not asked, for one
    // that is gone would not answer that either. What leads to another drive by a link counts as where the link lies.
    static std::shared_ptr<FileDrive> of(const std::string &path);
};

// What files that fail together have in common in their names. Windows: the computer of a network path, else the letter.
std::string driveOnWindows(const std::string &path);
// Linux: where the disk is mounted, by the system's own table (/proc/self/mountinfo). The network folders that a desktop
// opens lie in one mount, each in a folder of its own.
std::string driveOnLinux(const std::string &path, const std::string &table);

} // namespace srpss_audio
