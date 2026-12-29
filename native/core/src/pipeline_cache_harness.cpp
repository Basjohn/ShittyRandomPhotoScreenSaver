// The pipeline cache file's self test: pipeline_cache_harness.h has the contract.
#include "pipeline_cache_harness.h"

#include "abi.h"
#include "pipeline_cache.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QSaveFile>
#include <QtCore/QStringList>
#include <QtCore/QThread>
#include <QtQuick/QQuickGraphicsConfiguration>

#include <cstring>

namespace srpss_core {

namespace {

// One writer of the self-test's concurrency case: `rounds` saves of its own sections.
class WriterThread final : public QThread
{
public:
    WriterThread(const QString &path, const PipelineCacheIdentity &identity, const PipelineCacheSections &sections,
                 int rounds)
        : m_path(path), m_identity(identity), m_sections(sections), m_rounds(rounds)
    {
    }

    QAtomicInteger<int> saved { 0 };
    QAtomicInteger<int> failed { 0 };

protected:
    void run() override
    {
        for (int i = 0; i < m_rounds; ++i) {
            QJsonObject report;
            if (savePipelineCache(m_path, m_identity, m_sections, &report))
                saved.fetchAndAddRelaxed(1);
            else
                failed.fetchAndAddRelaxed(1);
        }
    }

private:
    QString m_path;
    PipelineCacheIdentity m_identity;
    PipelineCacheSections m_sections;
    int m_rounds;
};

QByteArray withByte(const QByteArray &bytes, qsizetype at, char value)
{
    QByteArray out = bytes;
    out[at] = value;
    return out;
}

} // namespace

QByteArray pipelineCacheSelfTestJson(const QString &directory)
{
    QJsonObject o;
    PipelineCacheIdentity id;
    id.backend = QStringLiteral("vulkan");
    id.driverVersion = 0x12345678u;
    id.vendorId = 0x10deu;
    id.deviceId = 0x2684u;
    for (int i = 0; i < kPipelineCacheUuidBytes; ++i)
        id.cacheUuid.append(char(0x40 + i));
    PipelineCacheSections a;
    a.insert(kPipelineCacheJobQrhi, QByteArray(4096, 'a') + QByteArrayLiteral("end of a"));
    PipelineCacheSections b;
    b.insert(kPipelineCacheJobQrhi, QByteArray(9000, 'b') + QByteArrayLiteral("end of b"));
    b.insert(7, QByteArrayLiteral("a second section"));
    const QByteArray good = encodePipelineCache(id, a, quint32(SRPSS_NATIVE_CORE_ABI));

    PipelineCacheSections decoded;
    const QString accepted = decodePipelineCache(good, id, &decoded);
    o.insert(QStringLiteral("accepted"), accepted.isEmpty() && decoded == a);
    PipelineCacheSections decodedB;
    o.insert(QStringLiteral("two_sections_accepted"),
             decodePipelineCache(encodePipelineCache(id, b, quint32(SRPSS_NATIVE_CORE_ABI)), id, &decodedB).isEmpty()
                 && decodedB == b);
    o.insert(QStringLiteral("header_bytes"), kPipelineCacheHeaderBytes);

    // Every refusal: the case's file or identity differs from the good one in the one fact named.
    QJsonObject refusals;
    QJsonObject refusalsLeftSections;
    auto refuse = [&](const char *name, const QByteArray &file, const PipelineCacheIdentity &as) {
        PipelineCacheSections left;
        left.insert(99, QByteArrayLiteral("stale"));
        refusals.insert(QLatin1String(name), decodePipelineCache(file, as, &left));
        refusalsLeftSections.insert(QLatin1String(name), int(left.size()));
    };
    PipelineCacheIdentity other = id;
    other.driverVersion += 1;
    refuse("driver_version", good, other);
    other = id;
    other.vendorId += 1;
    refuse("vendor", good, other);
    other = id;
    other.deviceId += 1;
    refuse("device", good, other);
    other = id;
    other.cacheUuid[3] = char(other.cacheUuid.at(3) ^ 0x01);
    refuse("cache_uuid", good, other);
    other = id;
    other.backend = QStringLiteral("opengl");
    refuse("backend", good, other);
    refuse("abi", encodePipelineCache(id, a, quint32(SRPSS_NATIVE_CORE_ABI) + 1), id);
    refuse("short", good.left(kPipelineCacheHeaderBytes - 1), id);
    refuse("size", good.chopped(1), id);
    refuse("checksum", withByte(good, good.size() - 1, char(good.at(good.size() - 1) ^ 0x20)), id);
    refuse("magic", withByte(good, 0, 'X'), id);
    refuse("format", withByte(good, 4, char(kPipelineCacheFormat + 1)), id);
    refuse("sections",
           withByte(good, kPipelineCacheCountAt, char(pipelineCacheU32At(good, kPipelineCacheCountAt) + 1)), id);
    o.insert(QStringLiteral("refusals"), refusals);
    o.insert(QStringLiteral("refusals_left_sections"), refusalsLeftSections);

    // The file: absent, saved, loaded back, refused for another device (the silent recompile).
    const QString path = pipelineCacheFile(directory, id.backend);
    QFile::remove(path);
    QJsonObject absent;
    loadPipelineCache(path, id, &absent);
    o.insert(QStringLiteral("absent"), absent);
    QJsonObject saved;
    o.insert(QStringLiteral("save_committed"), savePipelineCache(path, id, a, &saved));
    o.insert(QStringLiteral("saved"), saved);
    QJsonObject loaded;
    o.insert(QStringLiteral("round_trip_equal"), loadPipelineCache(path, id, &loaded) == a);
    o.insert(QStringLiteral("loaded"), loaded);
    other = id;
    other.deviceId += 1;
    QJsonObject otherDevice;
    o.insert(QStringLiteral("other_device_sections"), int(loadPipelineCache(path, other, &otherDevice).size()));
    o.insert(QStringLiteral("other_device"), otherDevice);

    // ABI 88: over the limit it is not read, at the limit it is; saved again, it is a file as any other.
    const qint64 held = QFileInfo(path).size();
    QJsonObject over;
    o.insert(QStringLiteral("over_limit_sections"), int(loadPipelineCache(path, id, &over, held - 1).size()));
    o.insert(QStringLiteral("over_limit"), over);
    QJsonObject at;
    o.insert(QStringLiteral("at_limit_equal"), loadPipelineCache(path, id, &at, held) == a);

    // Two writers replacing the file while this thread reads it: every read is one writer's whole file or a read that
    // lost the race to open (never a torn file).
    constexpr int kRounds = 60;
    constexpr int kMinReads = 200;
    WriterThread writerA(path, id, a, kRounds);
    WriterThread writerB(path, id, b, kRounds);
    writerA.start();
    writerB.start();
    int reads = 0;
    int readA = 0;
    int readB = 0;
    int torn = 0;
    int unopened = 0;
    QJsonArray tornResults;
    while ((writerA.isRunning() || writerB.isRunning() || reads < kMinReads) && reads < 200000) {
        QJsonObject report;
        const PipelineCacheSections read = loadPipelineCache(path, id, &report);
        ++reads;
        const QString result = report.value(QStringLiteral("result")).toString();
        if (result == QLatin1String("accepted")) {
            if (read == a)
                ++readA;
            else if (read == b)
                ++readB;
            else
                ++torn;
        } else if (result == QLatin1String("unreadable") || result == QLatin1String("absent")) {
            ++unopened;
        } else {
            ++torn;
            if (tornResults.size() < 8)
                tornResults.append(result);
        }
    }
    writerA.wait();
    writerB.wait();
    QJsonObject concurrency;
    concurrency.insert(QStringLiteral("reads"), reads);
    concurrency.insert(QStringLiteral("read_a"), readA);
    concurrency.insert(QStringLiteral("read_b"), readB);
    concurrency.insert(QStringLiteral("torn"), torn);
    concurrency.insert(QStringLiteral("torn_results"), tornResults);
    concurrency.insert(QStringLiteral("unopened"), unopened);
    concurrency.insert(QStringLiteral("writer_a_saved"), writerA.saved.loadRelaxed());
    concurrency.insert(QStringLiteral("writer_a_failed"), writerA.failed.loadRelaxed());
    concurrency.insert(QStringLiteral("writer_b_saved"), writerB.saved.loadRelaxed());
    concurrency.insert(QStringLiteral("writer_b_failed"), writerB.failed.loadRelaxed());
    QJsonObject last;
    const PipelineCacheSections finalSections = loadPipelineCache(path, id, &last);
    concurrency.insert(QStringLiteral("final_is_one_writers"), finalSections == a || finalSections == b);
    concurrency.insert(QStringLiteral("final"), last);
    // Leftover temporary files of a writer (QSaveFile removes its own on every path).
    const QStringList left = QDir(directory).entryList(QDir::Files);
    concurrency.insert(QStringLiteral("files_left"), QJsonArray::fromStringList(left));
    o.insert(QStringLiteral("concurrency"), concurrency);
    QFile::remove(path);

    // Qt Quick's own file named on a window's configuration (useQtQuickPipelineCacheFile), in a directory of its own.
    // The control is a configuration as Qt makes it: no file named, so Qt's automatic cache, which an SRPSS window skips.
    {
        QJsonObject q;
        const QString dir = QDir(directory).filePath(QStringLiteral("qt_quick"));
        QDir(dir).removeRecursively();
        const QString file = qtQuickPipelineCacheFile(dir, QStringLiteral("Vulkan"));
        q.insert(QStringLiteral("file_name"), QFileInfo(file).fileName());
        const QQuickGraphicsConfiguration untouched;
        q.insert(QStringLiteral("control_save"), untouched.pipelineCacheSaveFile());
        q.insert(QStringLiteral("control_load"), untouched.pipelineCacheLoadFile());
        q.insert(QStringLiteral("control_automatic"), untouched.isAutomaticPipelineCacheEnabled());
        // Absent: the directory made and an empty file in it, both names set.
        QQuickGraphicsConfiguration absent;
        q.insert(QStringLiteral("absent"), useQtQuickPipelineCacheFile(&absent, dir, QStringLiteral("vulkan")));
        q.insert(QStringLiteral("absent_save_is_file"), absent.pipelineCacheSaveFile() == file);
        q.insert(QStringLiteral("absent_load_is_file"), absent.pipelineCacheLoadFile() == file);
        q.insert(QStringLiteral("absent_file_bytes"), QFileInfo(file).isFile() ? double(QFileInfo(file).size()) : -1.0);
        // Present: the blob an earlier teardown of Qt's wrote is loaded, never truncated.
        const QByteArray blob = QByteArrayLiteral("the blob Qt saved at an earlier teardown");
        {
            QSaveFile earlier(file);
            if (earlier.open(QIODevice::WriteOnly) && earlier.write(blob) == qint64(blob.size()))
                earlier.commit();
        }
        QQuickGraphicsConfiguration present;
        q.insert(QStringLiteral("present"), useQtQuickPipelineCacheFile(&present, dir, QStringLiteral("vulkan"), blob.size()));
        q.insert(QStringLiteral("present_save_is_file"), present.pipelineCacheSaveFile() == file);
        q.insert(QStringLiteral("present_load_is_file"), present.pipelineCacheLoadFile() == file);
        QFile kept(file);
        q.insert(QStringLiteral("present_blob_kept"), kept.open(QIODevice::ReadOnly) && kept.readAll() == blob);
        kept.close();
        // ABI 88: over the limit it is removed and an empty one named (the control: at the limit, above, it stays).
        QQuickGraphicsConfiguration large;
        q.insert(QStringLiteral("over_limit"),
                 useQtQuickPipelineCacheFile(&large, dir, QStringLiteral("vulkan"), blob.size() - 1));
        q.insert(QStringLiteral("over_limit_file_bytes"), double(QFileInfo(file).size()));
        q.insert(QStringLiteral("over_limit_named"), large.pipelineCacheSaveFile() == file
                                                         && large.pipelineCacheLoadFile() == file);
        // A configuration's other settings stay (the window's debug markers, a hidden host's timestamps).
        QQuickGraphicsConfiguration other;
        other.setDebugMarkers(true);
        other.setTimestamps(true);
        useQtQuickPipelineCacheFile(&other, dir, QStringLiteral("vulkan"));
        q.insert(QStringLiteral("other_settings_kept"), other.isDebugMarkersEnabled() && other.timestampsEnabled()
                                                            && other.pipelineCacheSaveFile() == file);
        // Unusable: the directory's place holds a file, so nothing is named (Qt's own behaviour is left as it was).
        const QString blocked = QDir(dir).filePath(QStringLiteral("blocked"));
        {
            QFile block(blocked);
            if (block.open(QIODevice::WriteOnly))
                block.write("x");
        }
        QQuickGraphicsConfiguration unusable;
        q.insert(QStringLiteral("unusable"), useQtQuickPipelineCacheFile(&unusable, blocked, QStringLiteral("vulkan")));
        q.insert(QStringLiteral("unusable_save"), unusable.pipelineCacheSaveFile());
        q.insert(QStringLiteral("unusable_load"), unusable.pipelineCacheLoadFile());
        QStringList left = QDir(dir).entryList(QDir::Files);
        left.sort();
        q.insert(QStringLiteral("files_left"), QJsonArray::fromStringList(left)); // no temporary file of a write
        QDir(dir).removeRecursively();
        o.insert(QStringLiteral("qt_quick"), q);
    }
    return QJsonDocument(o).toJson(QJsonDocument::Compact);
}

} // namespace srpss_core
