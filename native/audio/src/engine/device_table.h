#pragma once

#include <algorithm>
#include <cstdlib>
#include <string>
#include <vector>

#include "../base/reason.h"
#include "../sound/staging.h"

namespace srpss_audio {

// What holds for one device alone, and is there again whenever the sound goes to it.
struct DeviceRow {
    std::string device;   // the system's name of it
    double volume = 1.0;  // what every number is multiplied by
    bool raw = false;     // past the system's effects, where the device offers that: shared as before
    bool alone = false;   // for us only, past the system's mixer. Never chosen by anyone but the user
    Room speakers {};     // that stand there
    int later = 0;        // milliseconds by which it is heard later than the device says

    bool operator==(const DeviceRow &) const = default;
};

// All devices somebody has said something of. It comes and goes as a whole.
struct DeviceTable {
    static constexpr size_t kMost = 64;
    static constexpr int kLatest = 500; // milliseconds, either way

    std::vector<DeviceRow> rows; // the one that was changed last stands last
    DeviceRow other {};          // for a device in none of them. Its volume is the most that one begins with, and `alone` is never said there

    const DeviceRow *find(const std::string &device) const
    {
        const auto at = std::find_if(rows.begin(), rows.end(), [&device](const DeviceRow &row) { return row.device == device; });
        return at == rows.end() ? nullptr : &*at;
    }
    const DeviceRow &of(const std::string &device) const
    {
        const DeviceRow *const row = find(device);
        return row ? *row : other;
    }
    // Somebody has set this device's volume. Where there is no more room, the row that was not touched for the longest time
    // goes, but never that of the device in `use`.
    void turn(const std::string &device, double volume, const std::string &use)
    {
        auto at = std::find_if(rows.begin(), rows.end(), [&device](const DeviceRow &row) { return row.device == device; });
        DeviceRow one = at == rows.end() ? other : *at;
        one.device = device, one.volume = volume;
        if (at == rows.end() && rows.size() >= kMost)
            at = std::find_if(rows.begin(), rows.end(), [&use](const DeviceRow &row) { return row.device != use; });
        if (at != rows.end())
            rows.erase(at);
        rows.push_back(std::move(one));
    }
};

inline bool isVolume(double level) { return level >= 0.0 && level <= 1.0; }

// What is wrong with it, if anything is. Then none of it holds.
inline Reason refusal(const DeviceTable &table)
{
    const auto wrong = [](const DeviceRow &row) -> Reason {
        if (!isVolume(row.volume))
            return unsupported("A volume lies between 0 and 1.");
        if (row.later < -DeviceTable::kLatest || row.later > DeviceTable::kLatest)
            return unsupported("A device's correction is at most half a second.");
        return refusal(row.speakers);
    };
    if (table.rows.size() > DeviceTable::kMost)
        return unsupported("At most 64 devices have a row of their own.");
    for (const DeviceRow &row : table.rows) {
        if (row.device.empty() || table.find(row.device) != &row)
            return unsupported("Every row names a device, and each device has one.");
        if (Reason reason = wrong(row); reason.failed())
            return reason;
    }
    if (table.other.alone)
        return unsupported("Only a device with a row of its own can be wished for alone: this would take every other one as well.");
    return wrong(table.other);
}

} // namespace srpss_audio
