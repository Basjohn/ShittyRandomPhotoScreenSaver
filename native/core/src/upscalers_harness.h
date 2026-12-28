// The upscalers asked and timed by themselves, for tools/upscaler_facts.py: what each library says of a device, and a
// bench of every quality mode on made-up pictures. The product asks upscaleAvailability (upscalers.h) instead.
#pragma once

#include <QtCore/QJsonObject>
#include <QtCore/QString>

namespace srpss_core {

// {"dlss": {...}, "fsr": {...}}: each one built in or not, and on this device its availability and why not. DLSS: NGX
// initialised on the device for the query and shut down again; FSR: its loader loaded from `moduleDir`, the Vulkan
// upscaler's versions queried, the loader released. GUI thread, between frames (no command buffer is used).
QJsonObject upscalerFacts(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                          void *getDeviceProcAddr, const QString &moduleDir);

// The GPU bench (19 Dec; Docs/Guides/Upscalers_DLSS_FSR.md): each built-in upscaler at each quality
// mode, upscaling synthetic inputs (colour RGBA16F, depth R32F, motion RG16F at the method's render size) to an
// RGBA16F output of outWidth x outHeight; per mode the render size, the creation's CPU time and the evaluate's GPU
// time over `frames` evaluations, one at a time (median, p90, min after a warm-up). Its own command pool, fence and
// timestamps on (family, queueIndex) of the device: the caller keeps that queue idle meanwhile (a hidden host that
// draws nothing). DLSS's NGX is initialised for the run and shut down after it.
QJsonObject upscalerBenchmark(quint64 instance, quint64 physicalDevice, quint64 device, void *getInstanceProcAddr,
                              void *getDeviceProcAddr, quint32 family, quint32 queueIndex, int outWidth,
                              int outHeight, int frames, int dlssModel = 0); // ABI 97: the model of DLSS's runs

} // namespace srpss_core
