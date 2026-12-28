// Two rules of the core run against a clock of their own, without a graphics card: the checks read when each acts.
#pragma once

#include <QtCore/QJsonObject>
#include <QtCore/QtGlobal>

namespace srpss_core {

// The GPU timer's ring (gpu_timer.h gpuSlotUse, gpuSlotReadable) over `frames` edges whose results become available
// `lag` edges after their frame (lag < 0: never), abandoning or not (the safety net's negative control).
// `framesInFlight` > 0 is Vulkan's: no frame is later than its fence. Slots are read from `readEdges` edges on (0:
// gpuReadEdges' own; 1 beside Vulkan's fence is the control). The counts the tests read.
struct GpuRingSimulation
{
    int timed = 0;      // frames whose pass was bracketed
    int results = 0;    // results read
    int stale = 0;      // of them, the slot's round before taken for its frame
    int busy = 0;       // frames left untimed, their slot unread
    int abandoned = 0;  // slots given up on
};
GpuRingSimulation simulateGpuRing(int ringFrames, int frames, int lag, bool abandon, int framesInFlight = 0,
                                  int readEdges = 0);

// The content's latch (stream_source.h ContentLatch) over `seconds` of `recordsPerSecond` records with the same inputs,
// every try failing until `failsFor` seconds have gone (< 0: for good). When it tried and when the content stood (-1:
// never), in seconds, beside the rule's own numbers.
QJsonObject latchSimulationJson(int recordsPerSecond, int seconds, double failsFor);

} // namespace srpss_core
