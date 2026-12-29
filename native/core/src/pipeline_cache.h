// The core's own pipeline cache file (N3.6, Current_Plan.md item 8b, the pipeline-cache box; research
// Docs/Future_Work/Native_Core_QRhi_Research_N3.md section 10).
//
// Pipelines the core builds on Qt Quick's QRhi go into that QRhi's one pipeline cache and Qt Quick saves them in its own
// file (<CacheLocation>/qtpipelinecache-<abi>/qqpc_<backend>), named explicitly for each window the core hosts
// (useQtQuickPipelineCacheFile below): Qt's automatic file is skipped for every SRPSS window, whose flags carry
// Qt::Dialog's bits (Qt::SplashScreen, Qt::Tool). The core keeps no copy of those pipelines. What Qt never saves is the job
// thread's QRhi (job_service.h: a second QRhi on the module's device) and any raw Vulkan pipeline; they get one file of
// the core's beside Qt's, <CacheLocation>/qtpipelinecache-<QSysInfo::buildAbi()>/srpss_core_<backend>:
// - a header with the same checks as Qt's own (the core's ABI, the backend, the driver version, the vendor, the device
//   and the pipeline cache UUID), then the payload's size and an MD5 of it (a torn or cut file is refused), then the
//   sections (a tag and its bytes: kPipelineCacheJobQrhi is the job QRhi's QRhi::pipelineCacheData(); a raw
//   VkPipelineCache gets its own tag when the first raw pipeline exists);
// - a file that does not pass is a silent recompile: refused with its reason in the reader's report, never logged, and
//   the QRhi starts empty (QRhi checks its own blob's header again and ignores a mismatch the same way);
// - loaded when the job QRhi is created, saved at its orderly teardown (never after a device loss, as Qt does), through
//   QSaveFile: written to a temporary file and renamed over the old one, so two windows or processes never leave a torn
//   file. Some writer wins, not necessarily the last (checkpoint audit 11 L3: on Windows a rename over a file another
//   reader holds open fails): such a commit keeps the earlier writer's whole file and is reported as a skip
//   (save_failed), never an error;
// - ABI 88: written only when something was compiled (JobBackend::save), and refused above kPipelineCacheMaxBytes, so a
//   file that grew with every changed shader (177 MB on the developer's machine, 23 Dec) starts again: the driver's own
//   store still answers the compiles.
// The job QRhi's pipelines are the field jobs' (ABI 43) and the warm-up class's twins (ABI 59, pipeline_prime.h: every
// warm unit a native build primes), so its blob holds them; a QRhi that built none writes nothing. Any thread; no
// state but the harness's directory.
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonObject>
#include <QtCore/QString>
#include <QtCore/QtEndian>

class QQuickGraphicsConfiguration;

namespace srpss_core {

// The device a cache was made on: the checks Qt's own header makes (VK qrhivulkan.cpp's QVkPipelineCacheDataHeader).
struct PipelineCacheIdentity
{
    QString backend;          // "vulkan"
    quint32 driverVersion = 0;
    quint32 vendorId = 0;
    quint32 deviceId = 0;
    QByteArray cacheUuid;     // VkPhysicalDeviceProperties::pipelineCacheUUID (VK_UUID_SIZE bytes)
};

constexpr quint32 kPipelineCacheJobQrhi = 1; // the section of the job thread's QRhi::pipelineCacheData()

using PipelineCacheSections = QHash<quint32, QByteArray>;

// The file's form: magic, format, abi, driver version, vendor, device (6 x 4), the UUID, the backend, the section count
// (4), the payload's size (8), its MD5 (16).
constexpr quint32 kPipelineCacheFormat = 1;
constexpr int kPipelineCacheUuidBytes = 16;    // VK_UUID_SIZE
constexpr int kPipelineCacheBackendBytes = 16; // the backend's name, zero padded
constexpr int kPipelineCacheUuidAt = 24;
constexpr int kPipelineCacheBackendAt = kPipelineCacheUuidAt + kPipelineCacheUuidBytes;
constexpr int kPipelineCacheCountAt = kPipelineCacheBackendAt + kPipelineCacheBackendBytes;
constexpr int kPipelineCacheHeaderBytes = kPipelineCacheCountAt + 4 + 8 + 16;
inline quint32 pipelineCacheU32At(const QByteArray &in, qsizetype at)
{
    return qFromLittleEndian<quint32>(in.constData() + at);
}

// The file's bytes for these sections (sorted by tag). `abi` is the core's (a harness passes another for the control).
QByteArray encodePipelineCache(const PipelineCacheIdentity &identity, const PipelineCacheSections &sections, quint32 abi);
// Empty: accepted, `sections` filled. Otherwise the reason it is refused ("short", "magic", "format", "abi", "backend",
// "driver_version", "vendor", "device", "cache_uuid", "size", "checksum", "sections"); `sections` is left empty.
QString decodePipelineCache(const QByteArray &file, const PipelineCacheIdentity &identity,
                            PipelineCacheSections *sections);

// The directory: the harness's (setPipelineCacheDirectory) or <CacheLocation>/qtpipelinecache-<buildAbi>, Qt's own.
QString pipelineCacheDirectory();
// Harness only: the directory of every device made afterwards (an empty string: Qt's default again).
void setPipelineCacheDirectory(const QString &directory);
// <directory>/srpss_core_<backend>.
QString pipelineCacheFile(const QString &directory, const QString &backend);

// ABI 88: a larger file is not read (either file, the core's and Qt Quick's: a user's hold a tenth to a third of it).
constexpr qint64 kPipelineCacheMaxBytes = 64ll * 1024 * 1024;
// The job service's own files (one for each of its QRhis, job_service.h), half that each.
constexpr qint64 kServicePipelineCacheMaxBytes = kPipelineCacheMaxBytes / 2;

// Reads and checks the file; `report`: file, result ("absent", "unreadable", "accepted", "rejected: <reason>"), bytes.
// Over `mostBytes` it is "rejected: over the size limit", unread; the next save replaces it.
PipelineCacheSections loadPipelineCache(const QString &file, const PipelineCacheIdentity &identity, QJsonObject *report,
                                        qint64 mostBytes = kPipelineCacheMaxBytes);
// Writes the file through QSaveFile (the directory made first); `report`: file, saved_bytes, or save_failed. True when
// committed.
bool savePipelineCache(const QString &file, const PipelineCacheIdentity &identity, const PipelineCacheSections &sections,
                       QJsonObject *report);

// N3.6 defect (lead, 22 Nov: no qqpc_vulkan was ever written). Qt Quick skips its AUTOMATIC pipeline cache for a window
// whose flags contain Qt::Dialog or Qt::Popup (Qt 6.12 qsgrhisupport.cpp:991-995; loading also for Qt::SplashScreen,
// :986-989). Every SRPSS window has them (rendering/quick/state.py QuickWindowPolicy: Qt::SplashScreen, or Qt::Tool), so
// its QRhi was made without QRhi::EnablePipelineCacheDataSave (:1137-1161), its pipelineCacheData() was empty
// (qrhivulkan.cpp:5757) and Qt's teardown removed the automatic file instead of writing it (:1064-1078). Explicit file
// names are not subject to the window's flags (:1009, :1054, :1137), so the core names Qt's own file for each window it
// hosts: <directory>/qqpc_<backend>, the name Qt's automatic cache uses (:977-984). Qt still does every check and the
// write: it loads the file when it creates the window's QRhi, and its QRhi refuses a blob made on another driver,
// vendor, device or pipeline cache UUID (qrhivulkan.cpp:5790-5843). It saves at the QRhi's orderly destruction, never
// after a device loss (:1306-1315), through QSaveFile: a temporary file renamed over the old one (:1083, :1107). The
// last writer wins, as with the automatic file.
// <directory>/qqpc_<backend> (the backend as Qt names it in lower case: "vulkan").
QString qtQuickPipelineCacheFile(const QString &directory, const QString &backend);
// Before the window's QRhi exists (GUI thread): `config` saves to that file, and loads from it. The directory is made
// first, and an absent file is created empty (never truncated: QIODevice::NewOnly). Qt reads nothing from an empty file
// and warns about a missing explicit load file, so this avoids that warning; a QRhi made again later in the run (a hidden
// window shown again, a device loss) loads what the last one saved. `config` is left alone when the directory cannot be
// made. A file over `mostBytes` is removed first (ABI 88): Qt starts it again. The report: file, save, load (the names
// set, empty when not), result ("named", or why not), removed_bytes when it was.
QJsonObject useQtQuickPipelineCacheFile(QQuickGraphicsConfiguration *config, const QString &directory,
                                        const QString &backend, qint64 mostBytes = kPipelineCacheMaxBytes);

} // namespace srpss_core
