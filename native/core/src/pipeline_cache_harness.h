// The core's pipeline cache file proved without a graphics card (tests/test_native_core_pipeline_cache.py).
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>

namespace srpss_core {

// The format's accept and every refusal, the file's round trip, and two writer threads replacing the file while a reader
// reads it (never a torn read), in `directory`; then Qt Quick's file named on a fresh QQuickGraphicsConfiguration
// ("qt_quick": absent, then present, then an unusable directory, each against a configuration left as Qt makes it). One
// JSON object.
QByteArray pipelineCacheSelfTestJson(const QString &directory);

} // namespace srpss_core
