#include "process_counters.h"

#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#ifdef Q_OS_WIN
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <psapi.h>
#include <tlhelp32.h>
#elif defined(Q_OS_LINUX)
#include <QtCore/QFile>
#include <QtCore/QHash>
#include <QtCore/QList>
#include <cerrno>
#include <cstring>
#include <dirent.h>
#include <limits>
#endif

namespace srpss_core {

namespace {

#ifdef Q_OS_WIN
int processThreadCount()
{
    const DWORD pid = GetCurrentProcessId();
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snapshot == INVALID_HANDLE_VALUE)
        return -1;
    int count = 0;
    THREADENTRY32 entry = {};
    entry.dwSize = sizeof(entry);
    if (Thread32First(snapshot, &entry)) {
        do {
            if (entry.th32OwnerProcessID == pid)
                ++count;
            entry.dwSize = sizeof(entry);
        } while (Thread32Next(snapshot, &entry));
    }
    CloseHandle(snapshot);
    return count;
}
#else
QJsonObject metric(const char *state, const QJsonValue &value, const char *unit, const char *source,
                   const QString &reason = {})
{
    QJsonObject result {{QStringLiteral("state"), QString::fromLatin1(state)}, {QStringLiteral("value"), value},
                        {QStringLiteral("unit"), QString::fromLatin1(unit)},
                        {QStringLiteral("source"), QString::fromLatin1(source)}};
    if (!reason.isEmpty())
        result.insert(QStringLiteral("reason"), reason);
    return result;
}

QJsonObject unavailable(const char *source, const char *unit, const QString &reason)
{
    qWarning("[PLATFORM] native process counter %s: %s", source, qPrintable(reason));
    return metric("error", QJsonValue(), unit, source, reason);
}

bool procFields(const char *path, const QList<QByteArray> &wanted, const QByteArray &unit,
                QHash<QByteArray, quint64> *values, QString *error)
{
    QFile file{QString::fromLatin1(path)};
    if (!file.open(QIODevice::ReadOnly)) {
        *error = file.errorString();
        return false;
    }
    const QByteArray data = file.readAll();
    if (file.error() != QFileDevice::NoError) {
        *error = file.errorString();
        return false;
    }
    for (const QByteArray &line : data.split('\n')) {
        const qsizetype colon = line.indexOf(':');
        if (colon < 0)
            continue;
        const QByteArray key = line.left(colon);
        if (!wanted.contains(key))
            continue;
        const auto parts = line.mid(colon + 1).simplified().split(' ');
        bool ok = false;
        const quint64 value = parts.first().toULongLong(&ok);
        if (!ok || parts.first().startsWith('-') || parts.size() != (unit.isEmpty() ? 1 : 2)
            || (!unit.isEmpty() && parts.last() != unit) || values->contains(key)) {
            *error = QStringLiteral("malformed or duplicate field %1").arg(QString::fromLatin1(key));
            return false;
        }
        values->insert(key, value);
    }
    if (values->size() != wanted.size()) {
        *error = QStringLiteral("required procfs fields are missing");
        return false;
    }
    return true;
}

QJsonObject fileDescriptors()
{
    const char *source = "/proc/self/fd";
    DIR *directory = opendir(source);
    if (!directory)
        return unavailable(source, "count", QString::fromLocal8Bit(std::strerror(errno)));
    const int own = dirfd(directory);
    qint64 count = 0;
    int failure = 0;
    for (;;) {
        errno = 0;
        const dirent *entry = readdir(directory);
        if (!entry) {
            failure = errno;
            break;
        }
        bool ok = false;
        const int fd = QByteArray(entry->d_name).toInt(&ok);
        if (ok && fd >= 0 && fd != own)
            ++count;
    }
    if (closedir(directory) != 0 && !failure)
        failure = errno;
    if (failure || own < 0)
        return unavailable(source, "count", failure ? QString::fromLocal8Bit(std::strerror(failure))
                                                    : QStringLiteral("the observer directory has no fd"));
    return metric("available", count, "count", source);
}

QJsonObject linuxCounters()
{
    QJsonObject metrics;
    metrics.insert(QStringLiteral("fds"), fileDescriptors());
    QHash<QByteArray, quint64> fields;
    QString error;
    const char *threadSource = "/proc/self/status:Threads";
    if (procFields("/proc/self/status", {QByteArrayLiteral("Threads")}, {}, &fields, &error))
        metrics.insert(QStringLiteral("threads"), metric("available", double(fields.value("Threads")), "count", threadSource));
    else
        metrics.insert(QStringLiteral("threads"), unavailable(threadSource, "count", error));
    fields.clear();
    const char *rssSource = "/proc/self/smaps_rollup:Rss";
    const char *privateSource = "/proc/self/smaps_rollup:Private_Clean+Private_Dirty+Private_Hugetlb";
    const QList<QByteArray> names = {"Rss", "Private_Clean", "Private_Dirty", "Private_Hugetlb"};
    bool valid = procFields("/proc/self/smaps_rollup", names, "kB", &fields, &error);
    quint64 privateKiB = 0;
    if (valid) {
        for (const char *key : {"Private_Clean", "Private_Dirty", "Private_Hugetlb"}) {
            const quint64 value = fields.value(key);
            if (value > std::numeric_limits<quint64>::max() - privateKiB) {
                valid = false;
                error = QStringLiteral("private resident sum overflows");
                break;
            }
            privateKiB += value;
        }
    }
    if (valid) {
        metrics.insert(QStringLiteral("rss_mib"), metric("available", double(fields.value("Rss")) / 1024., "MiB", rssSource));
        metrics.insert(QStringLiteral("private_resident_mib"), metric("available", double(privateKiB) / 1024., "MiB", privateSource));
    } else {
        metrics.insert(QStringLiteral("rss_mib"), unavailable(rssSource, "MiB", error));
        metrics.insert(QStringLiteral("private_resident_mib"), unavailable(privateSource, "MiB", error));
    }
    const char *unsupported[] = {"handles", "gdi_objects", "user_objects", "private_mib", "working_set_mib"};
    for (const char *name : unsupported)
        metrics.insert(QString::fromLatin1(name), metric("unsupported", QJsonValue(), "", "",
                       QStringLiteral("Windows counter semantics: %1").arg(QString::fromLatin1(name))));
    return {{QStringLiteral("platform"), QStringLiteral("linux")}, {QStringLiteral("metrics"), metrics}};
}
#endif

} // namespace

QByteArray processCountersJson()
{
#ifdef Q_OS_WIN
    QJsonObject o;
    HANDLE process = GetCurrentProcess();
    DWORD handles = 0;
    GetProcessHandleCount(process, &handles);
    o.insert(QStringLiteral("handles"), qint64(handles));
    o.insert(QStringLiteral("gdi_objects"), qint64(GetGuiResources(process, GR_GDIOBJECTS)));
    o.insert(QStringLiteral("user_objects"), qint64(GetGuiResources(process, GR_USEROBJECTS)));
    o.insert(QStringLiteral("threads"), processThreadCount());
    PROCESS_MEMORY_COUNTERS_EX memory = {};
    memory.cb = sizeof(memory);
    if (K32GetProcessMemoryInfo(process, reinterpret_cast<PROCESS_MEMORY_COUNTERS *>(&memory), sizeof(memory))) {
        o.insert(QStringLiteral("private_mib"), double(memory.PrivateUsage) / (1024.0 * 1024.0));
        o.insert(QStringLiteral("working_set_mib"), double(memory.WorkingSetSize) / (1024.0 * 1024.0));
    }
    return QJsonDocument(o).toJson(QJsonDocument::Compact);
#else
    return QJsonDocument(linuxCounters()).toJson(QJsonDocument::Compact);
#endif
}

} // namespace srpss_core
