// The job service run without a graphics card, for the tests (tests/test_native_core_jobs.py).
#pragma once

#include <QtCore/QByteArray>

namespace srpss_core {

// GPU-free: the service's thread, latch, cancellation and teardown under a scripted backend. `scriptJson` is a list of
// steps run in order on the calling (GUI) thread (tests/test_native_core_jobs.py documents them); the result is one JSON
// object with each step's observations. Never registered under a device.
QByteArray jobServiceSelfTestJson(const QByteArray &scriptJson);

} // namespace srpss_core
