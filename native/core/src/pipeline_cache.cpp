// The core's own pipeline cache file (N3.6): pipeline_cache.h has the contract.
#include "pipeline_cache.h"

#include "abi.h"

#include <QtCore/QCryptographicHash>
#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QSaveFile>
#include <QtCore/QStandardPaths>
#include <QtCore/QSysInfo>
#include <QtCore/QtEndian>
#include <QtQuick/QQuickGraphicsConfiguration>

#include <algorithm>
#include <cstring>

namespace srpss_core {

namespace {

const char kMagic[4] = { 'S', 'R', 'P', 'C' };
constexpr int kSizeAt = kPipelineCacheCountAt + 4;
constexpr int kHashAt = kSizeAt + 8;
static_assert(kPipelineCacheHeaderBytes == kHashAt + 16);

QMutex &directoryMutex()
{
    static QMutex &mutex = *new QMutex;
    return mutex;
}

QString &directoryOverride()
{
    static QString &directory = *new QString;
    return directory;
}

void putU32(QByteArray *out, quint32 value)
{
    char bytes[4];
    qToLittleEndian(value, bytes);
    out->append(bytes, 4);
}

void putU64(QByteArray *out, quint64 value)
{
    char bytes[8];
    qToLittleEndian(value, bytes);
    out->append(bytes, 8);
}

quint64 u64At(const QByteArray &in, qsizetype at)
{
    return qFromLittleEndian<quint64>(in.constData() + at);
}

QByteArray fixedBytes(const QByteArray &bytes, int size)
{
    QByteArray out = bytes.left(size);
    if (out.size() < size)
        out.append(QByteArray(size - out.size(), '\0'));
    return out;
}

} // namespace

QByteArray encodePipelineCache(const PipelineCacheIdentity &identity, const PipelineCacheSections &sections, quint32 abi)
{
    QList<quint32> tags = sections.keys();
    std::sort(tags.begin(), tags.end());
    QByteArray payload;
    for (const quint32 tag : tags) {
        const QByteArray bytes = sections.value(tag);
        putU32(&payload, tag);
        putU64(&payload, quint64(bytes.size()));
        payload.append(bytes);
    }
    QByteArray out;
    out.reserve(kPipelineCacheHeaderBytes + payload.size());
    out.append(kMagic, 4);
    putU32(&out, kPipelineCacheFormat);
    putU32(&out, abi);
    putU32(&out, identity.driverVersion);
    putU32(&out, identity.vendorId);
    putU32(&out, identity.deviceId);
    out.append(fixedBytes(identity.cacheUuid, kPipelineCacheUuidBytes));
    out.append(fixedBytes(identity.backend.toLatin1(), kPipelineCacheBackendBytes));
    putU32(&out, quint32(tags.size()));
    putU64(&out, quint64(payload.size()));
    out.append(QCryptographicHash::hash(payload, QCryptographicHash::Md5));
    out.append(payload);
    return out;
}

QString decodePipelineCache(const QByteArray &file, const PipelineCacheIdentity &identity,
                            PipelineCacheSections *sections)
{
    sections->clear();
    if (file.size() < kPipelineCacheHeaderBytes)
        return QStringLiteral("short");
    if (std::memcmp(file.constData(), kMagic, 4) != 0)
        return QStringLiteral("magic");
    if (pipelineCacheU32At(file, 4) != kPipelineCacheFormat)
        return QStringLiteral("format");
    if (pipelineCacheU32At(file, 8) != quint32(SRPSS_NATIVE_CORE_ABI))
        return QStringLiteral("abi");
    if (file.mid(kPipelineCacheBackendAt, kPipelineCacheBackendBytes)
        != fixedBytes(identity.backend.toLatin1(), kPipelineCacheBackendBytes))
        return QStringLiteral("backend");
    if (pipelineCacheU32At(file, 12) != identity.driverVersion)
        return QStringLiteral("driver_version");
    if (pipelineCacheU32At(file, 16) != identity.vendorId)
        return QStringLiteral("vendor");
    if (pipelineCacheU32At(file, 20) != identity.deviceId)
        return QStringLiteral("device");
    if (file.mid(kPipelineCacheUuidAt, kPipelineCacheUuidBytes)
        != fixedBytes(identity.cacheUuid, kPipelineCacheUuidBytes))
        return QStringLiteral("cache_uuid");
    const quint32 count = pipelineCacheU32At(file, kPipelineCacheCountAt);
    const quint64 size = u64At(file, kSizeAt);
    if (size != quint64(file.size() - kPipelineCacheHeaderBytes))
        return QStringLiteral("size");
    const QByteArray payload = file.mid(kPipelineCacheHeaderBytes);
    if (QCryptographicHash::hash(payload, QCryptographicHash::Md5) != file.mid(kHashAt, 16))
        return QStringLiteral("checksum");
    PipelineCacheSections parsed;
    qsizetype at = 0;
    for (quint32 i = 0; i < count; ++i) {
        if (payload.size() - at < 12)
            return QStringLiteral("sections");
        const quint32 tag = pipelineCacheU32At(payload, at);
        const quint64 bytes = u64At(payload, at + 4);
        at += 12;
        if (bytes > quint64(payload.size() - at) || parsed.contains(tag))
            return QStringLiteral("sections");
        parsed.insert(tag, payload.mid(at, qsizetype(bytes)));
        at += qsizetype(bytes);
    }
    if (at != payload.size())
        return QStringLiteral("sections");
    *sections = parsed;
    return QString();
}

QString pipelineCacheDirectory()
{
    {
        QMutexLocker lock(&directoryMutex());
        if (!directoryOverride().isEmpty())
            return directoryOverride();
    }
    // Qt Quick's own directory (qsgrhisupport.cpp: <CacheLocation>/qtpipelinecache-<buildAbi>), so both files sit together.
    return QDir(QStandardPaths::writableLocation(QStandardPaths::CacheLocation))
        .filePath(QStringLiteral("qtpipelinecache-") + QSysInfo::buildAbi());
}

void setPipelineCacheDirectory(const QString &directory)
{
    QMutexLocker lock(&directoryMutex());
    directoryOverride() = directory;
}

QString pipelineCacheFile(const QString &directory, const QString &backend)
{
    return QDir(directory).filePath(QStringLiteral("srpss_core_") + backend);
}

PipelineCacheSections loadPipelineCache(const QString &path, const PipelineCacheIdentity &identity, QJsonObject *report,
                                        qint64 mostBytes)
{
    report->insert(QStringLiteral("file"), path);
    QFile file(path);
    if (!file.exists()) {
        report->insert(QStringLiteral("result"), QStringLiteral("absent"));
        return {};
    }
    if (!file.open(QIODevice::ReadOnly)) {
        report->insert(QStringLiteral("result"), QStringLiteral("unreadable"));
        return {};
    }
    if (file.size() > mostBytes) {
        report->insert(QStringLiteral("bytes"), double(file.size()));
        report->insert(QStringLiteral("result"), QStringLiteral("rejected: over the size limit"));
        return {};
    }
    const QByteArray bytes = file.readAll();
    file.close();
    report->insert(QStringLiteral("bytes"), double(bytes.size()));
    PipelineCacheSections sections;
    const QString reason = decodePipelineCache(bytes, identity, &sections);
    report->insert(QStringLiteral("result"), reason.isEmpty() ? QStringLiteral("accepted")
                                                              : QStringLiteral("rejected: ") + reason);
    return sections;
}

bool savePipelineCache(const QString &path, const PipelineCacheIdentity &identity, const PipelineCacheSections &sections,
                       QJsonObject *report)
{
    report->insert(QStringLiteral("file"), path);
    if (!QDir().mkpath(QFileInfo(path).absolutePath())) {
        report->insert(QStringLiteral("save_failed"), QStringLiteral("the directory could not be made"));
        return false;
    }
    const QByteArray bytes = encodePipelineCache(identity, sections, quint32(SRPSS_NATIVE_CORE_ABI));
    QSaveFile file(path); // a temporary file beside it, renamed over it at commit
    if (!file.open(QIODevice::WriteOnly)) {
        report->insert(QStringLiteral("save_failed"), file.errorString());
        return false;
    }
    if (file.write(bytes) != qint64(bytes.size())) {
        report->insert(QStringLiteral("save_failed"), file.errorString());
        file.cancelWriting();
        return false;
    }
    if (!file.commit()) {
        report->insert(QStringLiteral("save_failed"), file.errorString());
        return false;
    }
    report->insert(QStringLiteral("saved_bytes"), double(bytes.size()));
    return true;
}

QString qtQuickPipelineCacheFile(const QString &directory, const QString &backend)
{
    // Qt Quick's automatic name (qsgrhisupport.cpp automaticPipelineCacheFileName: "qqpc_" + the backend in lower case).
    return QDir(directory).filePath(QStringLiteral("qqpc_") + backend.toLower());
}

QJsonObject useQtQuickPipelineCacheFile(QQuickGraphicsConfiguration *config, const QString &directory,
                                        const QString &backend, qint64 mostBytes)
{
    QJsonObject report;
    const QString path = qtQuickPipelineCacheFile(directory, backend);
    report.insert(QStringLiteral("file"), path);
    report.insert(QStringLiteral("save"), QString());
    report.insert(QStringLiteral("load"), QString());
    if (directory.isEmpty() || !QDir().mkpath(directory) || !QFileInfo(directory).isDir()) {
        report.insert(QStringLiteral("result"), QStringLiteral("the directory could not be made"));
        return report;
    }
    // Qt's save goes through QSaveFile, which makes no directory: the one made above.
    config->setPipelineCacheSaveFile(path);
    report.insert(QStringLiteral("save"), path);
    const qint64 held = QFileInfo(path).size();
    if (held > mostBytes && QFile::remove(path))
        report.insert(QStringLiteral("removed_bytes"), double(held));
    QFile file(path);
    if (file.open(QIODevice::WriteOnly | QIODevice::NewOnly)) // fails, and touches nothing, when the file exists
        file.close();
    if (QFileInfo(path).isFile()) {
        config->setPipelineCacheLoadFile(path);
        report.insert(QStringLiteral("load"), path);
        report.insert(QStringLiteral("result"), QStringLiteral("named"));
    } else {
        report.insert(QStringLiteral("result"), QStringLiteral("named for saving only: the file could not be made"));
    }
    return report;
}

} // namespace srpss_core
