// Compute passes (N3.3, D16): compute_passes.h has the contract.
#include "compute_passes.h"
#include "frame_work.h"
#include "gl_sampler_state.h"
#include "rhi_owned.h"

#include "core_shader_files.h" // shaders/storage_clear.comp and storage_copy.comp
#include "pipeline_door.h"
#include "vulkan_context.h" // audit 5 L3: the storage-image formats the core read at device creation

#include <rhi/qrhi_platform.h>
#include <rhi/qshaderdescription.h>

#include <QtCore/QJsonDocument>
#include <QtCore/QMutex>
#include <QtGui/QOpenGLContext>

#include <cmath>
#include <cstring>

namespace srpss_core {

const char kComputeMember[] = "u_srpss_compute";

namespace {

QAtomicInteger<int> g_buffers { 0 };
QAtomicInteger<qint64> g_bufferBytes { 0 };
QAtomicInteger<int> g_images { 0 };
QAtomicInteger<qint64> g_imageBytes { 0 };
QAtomicInteger<qint64> g_dispatches { 0 };
QAtomicInteger<qint64> g_computePasses { 0 };
QAtomicInteger<qint64> g_skipped { 0 };
QAtomicInteger<qint64> g_clears { 0 };
QAtomicInteger<qint64> g_copies { 0 };
QAtomicInteger<qint64> g_imageZeroUploads { 0 };
QAtomicInteger<qint64> g_objectsCreated { 0 };
QAtomicInteger<int> g_readbacksPending { 0 };
QAtomicInteger<qint64> g_statesLost { 0 };
QAtomicInteger<int> g_writeAsRead { 0 };
QAtomicInteger<int> g_singlePass { 0 };
QAtomicInteger<int> g_triggerEveryRecord { 0 };
QAtomicInteger<int> g_skipStorageRelease { 0 };
QAtomicInteger<int> g_noFloat32Linear { 0 };   // ABI 33: the faked device's control

const char *const kAccessNames[] = { "read", "write", "read_write" };
const char *const kResourceNames[] = { "buffer", "image", "stream", "mesh" };

struct FormatName
{
    const char *name;
    QRhiTexture::Format format;
    int texelBytes;
    int reflected;      // QShaderDescription::ImageFormat
};
const FormatName kFormats[] = {
    { "rgba8", QRhiTexture::RGBA8, 4, int(QShaderDescription::ImageFormatRgba8) },
    { "rgba16f", QRhiTexture::RGBA16F, 8, int(QShaderDescription::ImageFormatRgba16f) },
    { "rgba32f", QRhiTexture::RGBA32F, 16, int(QShaderDescription::ImageFormatRgba32f) },
    { "r16f", QRhiTexture::R16F, 2, int(QShaderDescription::ImageFormatR16f) },
    { "r32f", QRhiTexture::R32F, 4, int(QShaderDescription::ImageFormatR32f) },
};

bool identifier(const QByteArray &name)
{
    if (name.isEmpty() || name.size() > 64 || (name.at(0) >= '0' && name.at(0) <= '9'))
        return false;
    for (const char c : name) {
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_'))
            return false;
    }
    return true;
}

bool positiveInt(const QJsonValue &value, int *out)
{
    if (!value.isDouble())
        return false;
    const double number = value.toDouble();
    if (!(number >= 1.0 && number <= 1048576.0) || number != std::floor(number))
        return false;
    *out = int(number);
    return true;
}

void countLive(QAtomicInteger<int> &live, QAtomicInteger<qint64> &bytes, qint64 size, int sign)
{
    live.fetchAndAddRelaxed(sign);
    bytes.fetchAndAddRelaxed(sign * size);
}

// Audit 5 L3 (D16 point 6): whether this device loads and stores `image`, asked only when one is made. On a Vulkan device
// the core created, the facts it read once at creation decide (the format's STORAGE_IMAGE feature, and R16F's
// shaderStorageImageExtendedFormats); elsewhere (OpenGL, or a device of Qt's own) QRhi's answer.
bool storageImageUsable(QRhi *rhi, const StorageImageDeclaration &image)
{
    if (image.dimensions == 3 && !rhi->isFeatureSupported(QRhi::ThreeDimensionalTextures))
        return false;
    if (rhi->backend() == QRhi::Vulkan) {
        const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
        const QJsonObject facts = handles && handles->dev
            ? vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev))) : QJsonObject();
        const QJsonValue formats = facts.value(QStringLiteral("storage_image_formats"));
        if (formats.isObject()) {
            if (image.format == QRhiTexture::R16F
                && !facts.value(QStringLiteral("shader_storage_image_extended_formats")).toBool(false))
                return false;
            return formats.toObject().value(storageFormatName(image.format)).toBool(false);
        }
    }
    return rhi->isTextureFormatSupported(image.format, QRhiTexture::UsedWithLoadStore);
}

} // namespace

QString storageAccessName(StorageAccess access)
{
    return QLatin1String(kAccessNames[int(access)]);
}

bool parseStorageAccess(const QString &text, StorageAccess *out)
{
    for (int i = 0; i < 3; ++i) {
        if (text == QLatin1String(kAccessNames[i])) {
            *out = StorageAccess(i);
            return true;
        }
    }
    return false;
}

QString computeResourceName(ComputeResource kind)
{
    return QLatin1String(kResourceNames[int(kind)]);
}

QString storageFormatName(QRhiTexture::Format format)
{
    for (const FormatName &f : kFormats) {
        if (f.format == format)
            return QLatin1String(f.name);
    }
    return QStringLiteral("?");
}

bool parseStorageFormat(const QString &text, QRhiTexture::Format *out)
{
    for (const FormatName &f : kFormats) {
        if (text == QLatin1String(f.name)) {
            *out = f.format;
            return true;
        }
    }
    return false;
}

int storageTexelBytes(QRhiTexture::Format format)
{
    for (const FormatName &f : kFormats) {
        if (f.format == format)
            return f.texelBytes;
    }
    return 0;
}

int storageReflectedFormat(QRhiTexture::Format format)
{
    for (const FormatName &f : kFormats) {
        if (f.format == format)
            return f.reflected;
    }
    return int(QShaderDescription::ImageFormatUnknown);
}

// ------------------------------------------------------------------------------------------- declarations

bool StorageBufferDeclaration::sameShape(const StorageBufferDeclaration &o) const
{
    if (name != o.name || vertex != o.vertex || indirect != o.indirect || layout.stride != o.layout.stride
        || layout.attributes.size() != o.layout.attributes.size()
        || geometry != o.geometry || geometryFamily != o.geometryFamily || geometryKey != o.geometryKey) // ABI 42
        return false;
    for (qsizetype i = 0; i < layout.attributes.size(); ++i) {
        const MeshAttribute &a = layout.attributes.at(i);
        const MeshAttribute &b = o.layout.attributes.at(i);
        if (a.name != b.name || a.components != b.components || a.offset != b.offset)
            return false;
    }
    return true;
}

QJsonObject StorageBufferDeclaration::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(name));
    if (geometry) {
        o.insert(QStringLiteral("geometry"), QJsonObject { { QStringLiteral("family"), int(geometryFamily) },
                                                           { QStringLiteral("key"), QString::fromLatin1(geometryKey) } });
        return o;                             // ABI 42: its bytes are its key's bank's
    }
    o.insert(QStringLiteral("bytes"), bytes.toJson());
    QJsonArray usage;
    if (vertex)
        usage.append(QStringLiteral("vertex"));
    if (indirect)
        usage.append(QStringLiteral("indirect"));
    o.insert(QStringLiteral("usage"), usage);
    if (vertex)
        o.insert(QStringLiteral("layout"), layout.toJson());
    return o;
}

bool parseStorageBuffer(const QJsonValue &value, StorageBufferDeclaration *out, QString *error)
{
    const QJsonObject o = value.toObject();
    StorageBufferDeclaration b;
    b.name = o.value(QStringLiteral("name")).toString().toLatin1();
    if (o.contains(QStringLiteral("geometry"))) {
        // ABI 42 (D3): {"name", "geometry": {"family": 0..7, "key": a record u32 array field of 8 words}}: read only,
        // uploaded once per key from the geometry arena (geometry_arena.h); its bytes are the bank's.
        const QJsonObject g = o.value(QStringLiteral("geometry")).toObject();
        const double family = g.value(QStringLiteral("family")).toDouble(-1.0);
        b.geometryKey = g.value(QStringLiteral("key")).toString().toLatin1();
        if (!value.isObject() || o.size() != 2 || !identifier(b.name) || g.size() != 2 || family < 0.0
            || family >= double(kMaxGeometryFamilies) || family != std::floor(family) || !identifier(b.geometryKey)) {
            *error = QStringLiteral("a geometry buffer is {\"name\": an identifier, \"geometry\": {\"family\": 0 to %1, "
                                    "\"key\": the record's u32 array field of %2 words}}")
                         .arg(kMaxGeometryFamilies - 1).arg(kGeometryKeyWords);
            return false;
        }
        b.geometry = true;
        b.geometryFamily = quint32(family);
        *out = b;
        return true;
    }
    const bool withUsage = o.contains(QStringLiteral("usage"));
    const bool withLayout = o.contains(QStringLiteral("layout"));
    bool ok = value.isObject() && o.size() == 2 + (withUsage ? 1 : 0) + (withLayout ? 1 : 0) && identifier(b.name)
        && parseDrawCount(o.value(QStringLiteral("bytes")), false, &b.bytes)
        && (b.bytes.kind != DrawCount::Kind::Number
            || (b.bytes.number > 0 && b.bytes.number % 4 == 0 && qint64(b.bytes.number) <= kMaxStorageBufferBytes));
    if (ok && withUsage) {
        const QJsonValue usage = o.value(QStringLiteral("usage"));
        ok = usage.isArray();
        for (const QJsonValue &u : usage.toArray()) {
            const QString text = u.toString();
            if (text == QLatin1String("vertex") && !b.vertex)
                b.vertex = true;
            else if (text == QLatin1String("indirect") && !b.indirect)
                b.indirect = true;
            else
                ok = false;
        }
    }
    if (!ok || withLayout != b.vertex) {
        *error = QStringLiteral("a storage buffer is {\"name\": an identifier, \"bytes\": a multiple of 4 up to %1 or a "
                                "setting's name, \"usage\"?: [\"vertex\", \"indirect\"], \"layout\": a record layout "
                                "(with \"vertex\" only)}").arg(kMaxStorageBufferBytes);
        return false;
    }
    if (withLayout && !parseRecordLayout(o.value(QStringLiteral("layout")), &b.layout,
                                         QStringLiteral("storage buffer '%1'").arg(QString::fromLatin1(b.name)), error))
        return false;
    *out = b;
    return true;
}

bool StorageImageDeclaration::sameShape(const StorageImageDeclaration &o) const
{
    return name == o.name && dimensions == o.dimensions && format == o.format;
}

bool StorageImageDeclaration::sameSize(const StorageImageDeclaration &o) const
{
    return size[0] == o.size[0] && size[1] == o.size[1] && size[2] == o.size[2];
}

QJsonObject StorageImageDeclaration::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(name));
    o.insert(QStringLiteral("dimensions"), dimensions);
    o.insert(QStringLiteral("format"), storageFormatName(format));
    QJsonArray s { size[0], size[1] };
    if (dimensions == 3)
        s.append(size[2]);
    o.insert(QStringLiteral("size"), s);
    return o;
}

bool storageImageSizeFits(const StorageImageDeclaration &image, const int *size, QString *error)
{
    const int side = image.dimensions == 3 ? kMaxStorageImageSide3D : kMaxStorageImageSide2D;
    const int count = image.dimensions == 3 ? 3 : 2;
    for (int i = 0; i < count; ++i) {
        if (size[i] < 1 || size[i] > side) {
            *error = QStringLiteral("storage image '%1': each side is 1 to %2").arg(QString::fromLatin1(image.name))
                         .arg(side);
            return false;
        }
    }
    if (image.dimensions == 2 && size[2] != 1) {
        *error = QStringLiteral("storage image '%1' is 2D: no depth").arg(QString::fromLatin1(image.name));
        return false;
    }
    // Audit 5 L4: a byte bound as a buffer's (each side alone admits 16384 square RGBA32F, 4 GiB, and a slice of zeros
    // that size on the render thread at its edge).
    const qint64 bytes = qint64(size[0]) * size[1] * size[2] * storageTexelBytes(image.format);
    if (bytes > kMaxStorageImageBytes) {
        *error = QStringLiteral("storage image '%1': %2 bytes is past the %3 a storage image may hold")
                     .arg(QString::fromLatin1(image.name)).arg(bytes).arg(kMaxStorageImageBytes);
        return false;
    }
    return true;
}

bool parseStorageImage(const QJsonValue &value, StorageImageDeclaration *out, QString *error)
{
    const QJsonObject o = value.toObject();
    StorageImageDeclaration image;
    image.name = o.value(QStringLiteral("name")).toString().toLatin1();
    const QJsonValue dims = o.value(QStringLiteral("dimensions"));
    image.dimensions = dims.isDouble() ? int(dims.toDouble()) : 0;
    const QJsonArray size = o.value(QStringLiteral("size")).toArray();
    bool ok = value.isObject() && o.size() == 4 && identifier(image.name)
        && (image.dimensions == 2 || image.dimensions == 3)
        && parseStorageFormat(o.value(QStringLiteral("format")).toString(), &image.format)
        && size.size() == image.dimensions;
    for (int i = 0; ok && i < image.dimensions; ++i)
        ok = positiveInt(size.at(i), &image.size[i]);
    if (ok && image.dimensions == 2)
        image.size[2] = 1;
    if (!ok) {
        *error = QStringLiteral("a storage image is {\"name\": an identifier, \"dimensions\": 2 or 3, \"format\": rgba8, "
                                "rgba16f, rgba32f, r16f or r32f, \"size\": [w, h] or [w, h, d]}");
        return false;
    }
    if (!storageImageSizeFits(image, image.size, error))
        return false;
    *out = image;
    return true;
}

QJsonObject ComputeBinding::toJson() const
{
    return QJsonObject { { QStringLiteral("name"), QString::fromLatin1(name) },
                         { computeResourceName(kind), QString::fromLatin1(resource) },
                         { QStringLiteral("access"), storageAccessName(access) },
                         { QStringLiteral("binding"), binding } };
}

QJsonValue ComputeTrigger::toJson() const
{
    if (kind == Kind::Field)
        return QJsonObject { { QStringLiteral("field"), QString::fromLatin1(field) } };
    if (kind == Kind::Draw)
        return QStringLiteral("draw");        // ABI 37
    if (kind == Kind::Once)
        return QStringLiteral("once");        // ABI 42
    return QStringLiteral("frame");
}

bool parseComputeTrigger(const QJsonValue &value, ComputeTrigger *out)
{
    ComputeTrigger t;
    if (value.isString() && value.toString() == QLatin1String("frame")) {
        *out = t;
        return true;
    }
    if (value.isString() && value.toString() == QLatin1String("draw")) {
        t.kind = ComputeTrigger::Kind::Draw;  // ABI 37 (N4.i): every record that draws the program's passes
        *out = t;
        return true;
    }
    if (value.isString() && value.toString() == QLatin1String("once")) {
        t.kind = ComputeTrigger::Kind::Once;  // ABI 42 (N5.6): the entry's first record only (a check)
        *out = t;
        return true;
    }
    const QJsonObject o = value.toObject();
    t.field = o.value(QStringLiteral("field")).toString().toLatin1();
    if (!value.isObject() || o.size() != 1 || !identifier(t.field))
        return false;
    t.kind = ComputeTrigger::Kind::Field;
    *out = t;
    return true;
}

// ------------------------------------------------------------------------------------------- counts and controls

namespace {
// ABI 42 (D3): the geometry residencies (ModeStorage::syncGeometry).
QAtomicInteger<int> g_geometryResident { 0 };
QAtomicInteger<qint64> g_geometryUploads { 0 };
QAtomicInteger<qint64> g_geometryFailed { 0 };
QAtomicInteger<qint64> g_geometryReleased { 0 };
QAtomicInteger<qint64> g_geometryWaits { 0 };
QAtomicInteger<qint64> g_geometryHolds { 0 };          // ABI 46 (N5.6)
QAtomicInteger<qint64> g_checkReadbacks { 0 };      // ABI 42 (N5.6)
QAtomicInteger<qint64> g_checkReadbackBytes { 0 };
QAtomicInteger<qint64> g_checkReports { 0 };
} // namespace

ComputeCounts computeCounts()
{
    ComputeCounts c;
    c.geometryResident = g_geometryResident.loadRelaxed();
    c.geometryUploads = g_geometryUploads.loadRelaxed();
    c.geometryFailed = g_geometryFailed.loadRelaxed();
    c.geometryReleased = g_geometryReleased.loadRelaxed();
    c.geometryWaits = g_geometryWaits.loadRelaxed();
    c.geometryHolds = g_geometryHolds.loadRelaxed();
    c.checkReadbacks = g_checkReadbacks.loadRelaxed();
    c.checkReadbackBytes = g_checkReadbackBytes.loadRelaxed();
    c.checkReports = g_checkReports.loadRelaxed();
    c.buffers = g_buffers.loadRelaxed();
    c.bufferBytes = g_bufferBytes.loadRelaxed();
    c.images = g_images.loadRelaxed();
    c.imageBytes = g_imageBytes.loadRelaxed();
    c.dispatches = g_dispatches.loadRelaxed();
    c.computePasses = g_computePasses.loadRelaxed();
    c.skipped = g_skipped.loadRelaxed();
    c.clears = g_clears.loadRelaxed();
    c.copies = g_copies.loadRelaxed();
    c.imageZeroUploads = g_imageZeroUploads.loadRelaxed();
    c.objectsCreated = g_objectsCreated.loadRelaxed();
    c.readbacksPending = g_readbacksPending.loadRelaxed();
    c.statesLost = g_statesLost.loadRelaxed();
    return c;
}

void countDispatch() { g_dispatches.fetchAndAddRelaxed(1); }
void countComputePass() { g_computePasses.fetchAndAddRelaxed(1); }
void countSkipped() { g_skipped.fetchAndAddRelaxed(1); }
void countGeometryHold() { g_geometryHolds.fetchAndAddRelaxed(1); }
void countStateLost() { g_statesLost.fetchAndAddRelaxed(1); }
void countCheckReadback(quint32 bytes)
{
    g_checkReadbacks.fetchAndAddRelaxed(1);
    g_checkReadbackBytes.fetchAndAddRelaxed(bytes);
}
void countCheckReport() { g_checkReports.fetchAndAddRelaxed(1); }

void setComputeWriteAsRead(bool on) { g_writeAsRead.storeRelaxed(on ? 1 : 0); }
bool computeWriteAsRead() { return g_writeAsRead.loadRelaxed() != 0; }
void setComputeSinglePass(bool on) { g_singlePass.storeRelaxed(on ? 1 : 0); }
bool computeSinglePass() { return g_singlePass.loadRelaxed() != 0; }
void setComputeTriggerEveryRecord(bool on) { g_triggerEveryRecord.storeRelaxed(on ? 1 : 0); }
bool computeTriggerEveryRecord() { return g_triggerEveryRecord.loadRelaxed() != 0; }
void setSkipStorageRelease(bool on) { g_skipStorageRelease.storeRelaxed(on ? 1 : 0); }
bool skipStorageRelease() { return g_skipStorageRelease.loadRelaxed() != 0; }

void setComputeNoFloat32Linear(bool on) { g_noFloat32Linear.storeRelaxed(on ? 1 : 0); }
bool computeNoFloat32Linear() { return g_noFloat32Linear.loadRelaxed() != 0; }

bool depthLinearFilter(QRhi *rhi, QString *why)
{
    if (!rhi || rhi->backend() != QRhi::Vulkan)
        return true;
    const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
    const QJsonObject facts = handles && handles->dev
        ? vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev))) : QJsonObject();
    const QJsonValue linear = facts.value(QStringLiteral("d32f_linear_filter"));
    if (!linear.isBool())
        return true;                          // a device of Qt's own: no facts read (never the product's)
    const bool filtered = linear.toBool() && !computeNoFloat32Linear();
    if (!filtered && why)
        *why = QStringLiteral("this Vulkan device does not filter a D32F depth linearly "
                              "(VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT is not set)");
    return filtered;
}

bool storageImageLinearFilter(QRhi *rhi, QRhiTexture::Format format, QString *why)
{
    const bool float32 = format == QRhiTexture::RGBA32F || format == QRhiTexture::R32F;
    const QString name = storageFormatName(format);
    if (float32 && computeNoFloat32Linear()) {
        if (why)
            *why = QStringLiteral("this device does not filter %1 linearly (the harness's faked device without linear "
                                  "filtering of 32-bit float formats)").arg(name);
        return false;
    }
    if (!rhi)
        return true;
    if (rhi->backend() == QRhi::Vulkan) {
        const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
        const QJsonObject facts = handles && handles->dev
            ? vulkanDeviceFacts(quint64(reinterpret_cast<quintptr>(handles->dev))) : QJsonObject();
        const QJsonValue formats = facts.value(QStringLiteral("linear_filter_formats"));
        if (formats.isObject()) {
            const bool linear = formats.toObject().value(name).toBool(false);
            if (!linear && why)
                *why = QStringLiteral("this Vulkan device does not filter %1 linearly "
                                      "(VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT is not set)").arg(name);
            return linear;
        }
        return true;                          // a device of Qt's own: no facts read (never the product's)
    }
    if (rhi->backend() == QRhi::OpenGLES2 && float32) {
        // Desktop OpenGL filters every float format; OpenGL ES 3 filters 32-bit floats only with the extension.
        const QOpenGLContext *context = QOpenGLContext::currentContext();
        if (context && context->isOpenGLES() && !context->hasExtension(QByteArrayLiteral("GL_OES_texture_float_linear"))) {
            if (why)
                *why = QStringLiteral("this OpenGL ES context does not filter %1 linearly (no "
                                      "GL_OES_texture_float_linear)").arg(name);
            return false;
        }
    }
    return true;
}

QJsonObject computeDeviceFacts(QRhi *rhi)
{
    QJsonObject o;
    if (!rhi)
        return o;
    QJsonObject linear;                       // ABI 33 (N5.4)
    for (const FormatName &f : kFormats)
        linear.insert(QLatin1String(f.name), storageImageLinearFilter(rhi, f.format, nullptr));
    o.insert(QStringLiteral("linear_filter_formats"), linear);
    o.insert(QStringLiteral("float32_linear_control"), computeNoFloat32Linear());
    o.insert(QStringLiteral("compute"), rhi->isFeatureSupported(QRhi::Compute));
    o.insert(QStringLiteral("three_dimensional_textures"), rhi->isFeatureSupported(QRhi::ThreeDimensionalTextures));
    // ABI 41 (N5.2f, N4.c): the indirect draw's answers, as the core's admission reads them (the harness control
    // hides both), so a population chooses its indirect draw or its cull path and the port records each backend's.
    o.insert(QStringLiteral("draw_indirect"), drawIndirectAvailable(rhi));
    o.insert(QStringLiteral("draw_indirect_multi"), drawIndirectMultiAvailable(rhi));
    o.insert(QStringLiteral("max_thread_groups_per_dimension"),
             rhi->resourceLimit(QRhi::MaxThreadGroupsPerDimension));
    o.insert(QStringLiteral("max_threads_per_thread_group"), rhi->resourceLimit(QRhi::MaxThreadsPerThreadGroup));
    o.insert(QStringLiteral("max_thread_group_x"), rhi->resourceLimit(QRhi::MaxThreadGroupX));
    o.insert(QStringLiteral("max_thread_group_y"), rhi->resourceLimit(QRhi::MaxThreadGroupY));
    o.insert(QStringLiteral("max_thread_group_z"), rhi->resourceLimit(QRhi::MaxThreadGroupZ));
    QJsonObject formats;
    for (const FormatName &f : kFormats)
        formats.insert(QLatin1String(f.name), rhi->isTextureFormatSupported(f.format, QRhiTexture::UsedWithLoadStore));
    o.insert(QStringLiteral("load_store_formats"), formats);
    return o;
}

// ------------------------------------------------------------------------------------------- harness readback

QList<StoragePixels> StorageReadback::take() const
{
    QList<StoragePixels> out;
    for (qsizetype i = 0; i < items.size(); ++i) {
        StoragePixels p = items.at(i);
        for (int r = 0; r < resultCount.at(i); ++r)
            p.data.append(results[firstResult.at(i) + r].data);
        out.append(p);
    }
    return out;
}

std::shared_ptr<StorageReadback> ModeStorage::startReadback(QRhiResourceUpdateBatch *updates, bool buffersOnly) const
{
    auto set = std::make_shared<StorageReadback>();
    int total = 0;
    for (const Buffer *b : m_buffers)
        total += b->buffer ? 1 : 0;
    for (const Image *i : m_images)
        total += i->texture && !buffersOnly ? i->decl.size[2] : 0;
    set->count = total;
    if (total == 0)
        return set;
    set->results.reset(new QRhiReadbackResult[size_t(total)]);
    set->pending.storeRelease(total);
    g_readbacksPending.fetchAndAddRelaxed(1);
    StorageReadback *raw = set.get();
    const auto completed = [raw]() {
        if (raw->pending.fetchAndAddOrdered(-1) == 1)
            g_readbacksPending.fetchAndAddRelaxed(-1);
    };
    int r = 0;
    for (const Buffer *b : m_buffers) {
        if (!b->buffer)
            continue;
        StoragePixels p;
        p.name = QString::fromLatin1(b->decl.name);
        p.kind = QStringLiteral("buffer");
        p.format = QStringLiteral("bytes");
        p.size[0] = int(b->bytes);
        set->items.append(p);
        set->firstResult.append(r);
        set->resultCount.append(1);
        set->results[r].completed = completed;
        readBackBufferCounted(updates, b->buffer.get(), 0, b->bytes, &set->results[r]);
        ++r;
    }
    for (const Image *i : m_images) {
        if (!i->texture || buffersOnly)
            continue;
        StoragePixels p;
        p.name = QString::fromLatin1(i->decl.name);
        p.kind = QStringLiteral("image");
        p.format = storageFormatName(i->decl.format);
        for (int k = 0; k < 3; ++k)
            p.size[k] = i->decl.size[k];
        set->items.append(p);
        set->firstResult.append(r);
        set->resultCount.append(i->decl.size[2]);
        for (int slice = 0; slice < i->decl.size[2]; ++slice) {
            QRhiReadbackDescription rb(i->texture.get());
            rb.setLayer(slice);              // a 3D image's slice (the harness box settles QRhi's reading of it)
            set->results[r].completed = completed;
            readBackTextureCounted(updates, rb, &set->results[r]);
            ++r;
        }
    }
    // R-282 audit: a replaced or dropped one stays alive
    keepReadbackUntilDone(set, [](const void *p) {
        return static_cast<const StorageReadback *>(p)->done();
    });
    return set;
}

QList<QByteArray> ModeStorage::seed(QRhiResourceUpdateBatch *updates, const QList<StoragePixels> &items)
{
    QList<QByteArray> seeded;
    for (const StoragePixels &p : items) {
        if (p.kind != QLatin1String("buffer"))
            continue;
        const QByteArray name = p.name.toLatin1();
        for (Buffer *b : m_buffers) {
            if (b->decl.name != name || !b->buffer || qint64(p.data.size()) != qint64(b->bytes))
                continue;
            // The edge's own work on it goes (a new buffer's zeroing, a resize's prefix copy): the seed is its whole
            // content, and the edge's kernels run after the batch's uploads, so a clear left in would wipe it.
            int kept = 0;
            for (int k = 0; k < m_opCount; ++k) {
                if (m_ops[k].dst != b->buffer.get())
                    m_ops[kept++] = m_ops[k];
            }
            m_opCount = kept;
            uploadStaticBufferCounted(updates, b->buffer.get(), 0, b->bytes, p.data.constData());
            m_uploaded = true;                // the batch goes to the command buffer even with no kernel left
            seeded.append(name);
        }
    }
    return seeded;
}

// ------------------------------------------------------------------------------------------- ModeStorage

ModeStorage::~ModeStorage()
{
    release();
}

const ModeStorage::Buffer *ModeStorage::buffer(const QByteArray &name) const
{
    for (const Buffer *b : m_buffers) {
        if (b->decl.name == name && b->buffer)
            return b;
    }
    // ABI 42 (D3): a geometry buffer is its current key's residency; "<name>@previous" the key it replaces until a frame
    // using the new one was recorded (the drift's rebase record reads both), else the current one.
    const bool previous = name.endsWith("@previous");
    const QByteArray base = previous ? name.left(name.size() - 9) : name;
    for (const GeometrySlot *slot : m_geometry) {
        if (slot->name != base)
            continue;
        const Buffer *b = previous && slot->previous ? slot->previous : slot->current;
        if (!b)
            b = slot->empty;                  // N5.6: no key named and none resident (the family has no geometry yet)
        return b && b->buffer ? b : nullptr;
    }
    return nullptr;
}

void ModeStorage::releaseGeometryBuffer(Buffer *b)
{
    b->buffer.reset();                        // QRhi releases the native buffer after the frames that use it
    delete b;
    ++m_objects;                              // the bindings that named it are made again
}

int ModeStorage::geometryResidencies() const
{
    int n = 0;
    for (const GeometrySlot *slot : m_geometry)
        n += (slot->current ? 1 : 0) + (slot->previous ? 1 : 0);
    return n + int(m_geometryRetiring.size());
}

bool ModeStorage::geometryResident(const QByteArray &name, const GeometryKey &key) const
{
    for (const GeometrySlot *slot : m_geometry) {
        if (slot->name == name)
            return slot->current != nullptr && slot->currentKey == key;
    }
    return true;                              // not a geometry buffer: nothing to wait for
}

namespace {

// N5.6 (ABI 47): a geometry slot's binding while its record names no key and none is resident: 16 zero bytes (never a
// residency, so no residency count). Null when it cannot be made (the frame then waits, as before).
ModeStorage::Buffer *emptyGeometry(QRhi *rhi, QRhiResourceUpdateBatch *updates, const StorageBufferDeclaration &decl)
{
    RhiOwned<QRhiBuffer> made(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer, 16));
    made->setName(QByteArrayLiteral("srpss core geometry (none yet) ") + decl.name);
    g_objectsCreated.fetchAndAddRelaxed(1);
    if (!made->create())
        return nullptr;
    static const char zeros[16] = {};
    uploadStaticBufferCounted(updates, made.get(), 0, 16, zeros);
    ModeStorage::Buffer *b = new ModeStorage::Buffer;
    b->decl = decl;
    b->bytes = 16;
    b->buffer = std::move(made);
    return b;
}

} // namespace

bool ModeStorage::syncGeometry(QRhi *rhi, QRhiResourceUpdateBatch *updates, const GeometryArena *arena,
                               const QList<StorageBufferDeclaration> &declared,
                               const QHash<QByteArray, GeometryKey> &keys, bool *changed, bool *waiting, QString *)
{
    *changed = false;
    *waiting = false;
    // The residencies a recorded frame retired go now, a frame after the record that used them last.
    for (Buffer *b : m_geometryRetiring) {
        g_geometryResident.fetchAndAddRelaxed(-1);
        g_geometryReleased.fetchAndAddRelaxed(1);
        releaseGeometryBuffer(b);
        *changed = true;
    }
    m_geometryRetiring.clear();
    // Slots of geometry buffers no longer declared go with their residencies.
    for (qsizetype i = m_geometry.size() - 1; i >= 0; --i) {
        GeometrySlot *slot = m_geometry.at(i);
        bool kept = false;
        for (const StorageBufferDeclaration &decl : declared)
            kept = kept || (decl.geometry && decl.name == slot->name && decl.geometryFamily == slot->family);
        if (kept)
            continue;
        for (Buffer *b : { slot->current, slot->previous }) {
            if (!b)
                continue;
            g_geometryResident.fetchAndAddRelaxed(-1);
            g_geometryReleased.fetchAndAddRelaxed(1);
            releaseGeometryBuffer(b);
        }
        if (slot->empty)
            releaseGeometryBuffer(slot->empty); // never a residency: no count
        delete slot;
        m_geometry.removeAt(i);
        *changed = true;
    }
    for (const StorageBufferDeclaration &decl : declared) {
        if (!decl.geometry)
            continue;
        GeometrySlot *slot = nullptr;
        for (GeometrySlot *s : m_geometry) {
            if (s->name == decl.name)
                slot = s;
        }
        if (!slot) {
            slot = new GeometrySlot;
            slot->name = decl.name;
            slot->family = decl.geometryFamily;
            m_geometry.append(slot);
        }
        const auto wanted = keys.constFind(decl.name);
        if (wanted == keys.cend() || !wanted.value().valid()) {
            // N5.6 (ABI 47): the record names no key (its family has no geometry yet: Extruded Bubble's first frame,
            // before its first drift step, which Python draws with the family absent). Nothing is waited on: with no
            // residency the passes bind 16 zero bytes, made once per slot (never a residency), and an entry binding
            // the buffer holds (geometryResident: no current key). It waited before, so a first frame was missing.
            if (!slot->current && !slot->empty) {
                slot->empty = emptyGeometry(rhi, updates, decl);
                if (!slot->empty) {
                    *waiting = true;          // as before: the frame waits for a key
                    continue;
                }
                ++m_objects;                  // the bindings that name the buffer are made over it
                *changed = true;
            }
            continue;
        }
        const GeometryKey &key = wanted.value();
        if (slot->current && slot->currentKey == key)
            continue;                         // resident: nothing is read or uploaded again (once per key)
        if (slot->failed.contains(key)) {
            *waiting = *waiting || !slot->current;
            continue;                         // failed: never retried; the old key is still drawn
        }
        if (key.family != decl.geometryFamily) {
            slot->failed.append(key);         // another family's key: the worker's mapping is wrong (logged once)
            g_geometryFailed.fetchAndAddRelaxed(1);
            qWarning("srpss core: geometry buffer '%s' (family %u) was named key %s of another family",
                     decl.name.constData(), decl.geometryFamily, qPrintable(key.text()));
            *waiting = *waiting || !slot->current;
            continue;
        }
        // No arena yet (the owner names it with the activation; a name that did not open was logged once): the key waits
        // as one the arena does not hold.
        QByteArray bytes;
        QString readError;
        const GeometryArena::Read read = arena ? arena->read(key, &bytes, &readError) : GeometryArena::Read::Absent;
        if (read == GeometryArena::Read::Absent || read == GeometryArena::Read::Torn) {
            g_geometryWaits.fetchAndAddRelaxed(slot->current ? 0 : 1);
            *waiting = *waiting || !slot->current;
            continue;                         // requested: asked again at the next record
        }
        RhiOwned<QRhiBuffer> made;
        bool ok = read == GeometryArena::Read::Found && bytes.size() >= 4;
        if (ok) {
            made.reset(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer, quint32(bytes.size())));
            made->setName(QByteArrayLiteral("srpss core geometry ") + decl.name);
            g_objectsCreated.fetchAndAddRelaxed(1);
            ok = made->create();
        }
        if (!ok) {
            // D3 point 3: the new key fails (one logged error, no per-frame retry); the old key stays drawn and
            // nothing is deleted before a replacement exists.
            slot->failed.append(key);
            g_geometryFailed.fetchAndAddRelaxed(1);
            qWarning("srpss core: geometry buffer '%s' key %s failed: %s", decl.name.constData(),
                     qPrintable(key.text()),
                     qPrintable(read == GeometryArena::Read::Invalid ? readError
                                                                     : QStringLiteral("its buffer could not be created")));
            *waiting = *waiting || !slot->current;
            continue;
        }
        uploadStaticBufferCounted(updates, made.get(), 0, quint32(bytes.size()), bytes.constData());
        g_geometryUploads.fetchAndAddRelaxed(1);
        g_geometryResident.fetchAndAddRelaxed(1);
        Buffer *b = new Buffer;
        b->decl = decl;
        b->bytes = quint32(bytes.size());
        b->buffer = std::move(made);
        if (slot->previous)
            m_geometryRetiring.append(slot->previous); // a swap not yet recorded: the oldest goes a frame later
        slot->previous = slot->current;
        slot->previousKey = slot->currentKey;
        slot->current = b;
        slot->currentKey = key;
        if (slot->empty) {
            releaseGeometryBuffer(slot->empty); // N5.6: a first key resident; QRhi keeps it past the frames using it
            slot->empty = nullptr;
        }
        ++m_objects;
        *changed = true;
    }
    return true;
}

void ModeStorage::geometryRecorded()
{
    for (GeometrySlot *slot : m_geometry) {
        if (!slot->previous)
            continue;
        m_geometryRetiring.append(slot->previous);   // D3: the new key resident and one frame using it recorded
        slot->previous = nullptr;
        slot->previousKey = GeometryKey();
    }
}

void ModeStorage::releaseGeometry()
{
    for (Buffer *b : m_geometryRetiring) {
        g_geometryResident.fetchAndAddRelaxed(-1);
        g_geometryReleased.fetchAndAddRelaxed(1);
        releaseGeometryBuffer(b);
    }
    m_geometryRetiring.clear();
    for (GeometrySlot *slot : m_geometry) {
        for (Buffer *b : { slot->current, slot->previous }) {
            if (!b)
                continue;
            g_geometryResident.fetchAndAddRelaxed(-1);
            g_geometryReleased.fetchAndAddRelaxed(1);
            releaseGeometryBuffer(b);
        }
        if (slot->empty)
            releaseGeometryBuffer(slot->empty); // N5.6: never a residency, no count
        delete slot;
    }
    m_geometry.clear();
}

const ModeStorage::Image *ModeStorage::image(const QByteArray &name) const
{
    for (const Image *i : m_images) {
        if (i->decl.name == name && i->texture)
            return i;
    }
    return nullptr;
}

quint64 ModeStorage::freshOf(ComputeResource kind, const QByteArray &name) const
{
    if (kind == ComputeResource::Buffer) {
        const Buffer *b = buffer(name);
        return b ? b->fresh : 0u;
    }
    if (kind == ComputeResource::Image) {
        const Image *i = image(name);
        return i ? i->fresh : 0u;
    }
    return 0u;                                // a stream or a mesh is the record's or the owner's: no history here
}

bool ModeStorage::unchanged(const QList<StorageBufferDeclaration> &buffers, const QList<StorageImageDeclaration> &images,
                            const QHash<QByteArray, double> &settings) const
{
    if (!m_retiring.isEmpty() || m_opCount != 0 || buffers.size() != m_buffers.size()
        || images.size() != m_images.size())
        return false;
    if (!holds() && (m_clear || m_copy || m_opBlocks))
        return false;                         // kernels with nothing to serve: the full sync releases them
    for (const StorageBufferDeclaration &decl : buffers) {
        double bytes = decl.bytes.number;
        if (decl.bytes.kind == DrawCount::Kind::Named) {
            const auto it = settings.constFind(decl.bytes.name);
            if (it == settings.cend())
                return false;                 // the full sync names the missing setting
            bytes = it.value();
        }
        const Buffer *b = buffer(decl.name);
        if (!b || !b->decl.sameShape(decl) || double(b->bytes) != bytes || b->decl.bytes.kind != decl.bytes.kind
            || b->decl.bytes.number != decl.bytes.number || b->decl.bytes.name != decl.bytes.name)
            return false;
    }
    for (const StorageImageDeclaration &decl : images) {
        const Image *i = image(decl.name);
        if (!i || !i->decl.sameShape(decl) || !i->decl.sameSize(decl))
            return false;
    }
    return true;
}

int ModeStorage::live() const
{
    int n = 0;
    for (const Buffer *b : m_buffers)
        n += b->buffer ? 1 : 0;
    for (const Image *i : m_images)
        n += i->texture ? 1 : 0;
    n += m_clear ? 1 : 0;
    n += m_copy ? 1 : 0;
    n += m_opBlocks ? 1 : 0;
    n += m_dummy ? 1 : 0;
    n += geometryResidencies();               // ABI 42 (D3)
    return n;
}

void ModeStorage::releaseBuffer(Buffer *b)
{
    if (b->buffer)
        countLive(g_buffers, g_bufferBytes, qint64(b->bytes), -1);
    b->buffer.reset();                        // QRhi releases the native buffer after the frames that use it
    delete b;
    ++m_objects;
}

void ModeStorage::releaseImage(Image *i)
{
    if (i->texture)
        countLive(g_images, g_imageBytes, i->bytes, -1);
    i->texture.reset();
    delete i;
    ++m_objects;
}

void ModeStorage::releaseKernels()
{
    for (auto &bindings : m_opBindings)
        bindings.reset();
    m_clear.reset();
    m_copy.reset();
    m_clearLayout.reset();
    m_copyLayout.reset();
    m_opBlocks.reset();
    m_dummy.reset();
    m_kernelRhi = nullptr;
}

namespace {

// The skipped-release control's storage (the retirement proof's negative control): left behind and counted, released
// by the next storage sync on the same QRhi once the control is off, so the harness's device is torn down clean.
struct LeftBehind
{
    QRhi *rhi = nullptr;
    QList<ModeStorage::Buffer *> buffers;
    QList<ModeStorage::Image *> images;
};
QMutex &g_leftBehindMutex = *new QMutex;
QList<LeftBehind> &g_leftBehind = *new QList<LeftBehind>;
QAtomicInteger<int> g_leftBehindCount { 0 }; // audit 5 L1: a sync takes the mutex only while the control left any

void releaseLeftBehind(QRhi *rhi)
{
    if (g_leftBehindCount.loadAcquire() == 0)
        return;
    QList<LeftBehind> mine;
    {
        QMutexLocker lock(&g_leftBehindMutex);
        for (qsizetype i = g_leftBehind.size() - 1; i >= 0; --i) {
            if (g_leftBehind.at(i).rhi == rhi)
                mine.append(g_leftBehind.takeAt(i));
        }
        g_leftBehindCount.storeRelease(int(g_leftBehind.size()));
    }
    for (const LeftBehind &left : mine) {
        for (ModeStorage::Buffer *b : left.buffers) {
            if (b->buffer)
                countLive(g_buffers, g_bufferBytes, qint64(b->bytes), -1);
            delete b;
        }
        for (ModeStorage::Image *i : left.images) {
            if (i->texture)
                countLive(g_images, g_imageBytes, i->bytes, -1);
            delete i;
        }
    }
}

} // namespace

void ModeStorage::release()
{
    m_opCount = 0;
    releaseKernels();
    releaseGeometry();                        // ABI 42 (D3 point 3): every residency of the stream, on this thread
    if (skipStorageRelease()) {
        // The retirement proof's control: the storage left behind (counted) until a later sync on this QRhi.
        LeftBehind left;
        left.rhi = m_rhi;
        left.buffers = m_buffers + m_retiring;
        left.images = m_images;
        m_buffers.clear();
        m_retiring.clear();
        m_images.clear();
        QMutexLocker lock(&g_leftBehindMutex);
        g_leftBehind.append(left);
        g_leftBehindCount.storeRelease(int(g_leftBehind.size()));
        return;
    }
    for (Buffer *b : m_retiring)
        releaseBuffer(b);
    m_retiring.clear();
    for (Buffer *b : m_buffers)
        releaseBuffer(b);
    m_buffers.clear();
    for (Image *i : m_images)
        releaseImage(i);
    m_images.clear();
}

bool ModeStorage::sync(QRhi *rhi, QRhiResourceUpdateBatch *updates, const QList<StorageBufferDeclaration> &declared,
                       const QList<StorageImageDeclaration> &images, const QHash<QByteArray, double> &settings,
                       bool *fresh, QString *error)
{
    // ABI 42 (D3): the geometry buffers are syncGeometry's (uploaded once per key, never zeroed or sized here). The
    // others are taken once per declared list (implicitly shared: the same list costs no copy per record).
    if (declared.constData() != m_declaredSource.constData() || declared.size() != m_declaredSource.size()) {
        m_declaredSource = declared;
        m_plainBuffers.clear();
        for (const StorageBufferDeclaration &decl : declared) {
            if (!decl.geometry)
                m_plainBuffers.append(decl);
        }
    }
    const QList<StorageBufferDeclaration> &buffers = m_plainBuffers;
    *fresh = false;
    m_uploaded = false;
    m_rhi = rhi;
    if (!skipStorageRelease())
        releaseLeftBehind(rhi);
    if (unchanged(buffers, images, settings))
        return true;                          // the common record: everything kept, nothing allocated (audit 5 L1)
    // The buffers an earlier record replaced go now, a frame after the copy that read them was recorded: on OpenGL QRhi
    // runs the frame's commands at its end through the objects they name, and on Vulkan it records a pass's barriers
    // for its tracked buffers at the next pass, so neither may go inside the record that used it.
    for (Buffer *b : m_retiring)
        releaseBuffer(b);
    m_retiring.clear();
    // Phase 1: every size checked and every new object made; a failure changes nothing (the storage stays drawn).
    struct Made
    {
        qsizetype index = -1;                 // the declaration's
        Buffer *existing = nullptr;
        RhiOwned<QRhiBuffer> buffer;
        quint32 bytes = 0;
    };
    struct MadeImage
    {
        qsizetype index = -1;
        RhiOwned<QRhiTexture> texture;
    };
    QList<quint32> sizes;
    for (const StorageBufferDeclaration &decl : buffers) {
        double bytes = decl.bytes.number;
        if (decl.bytes.kind == DrawCount::Kind::Named) {
            if (!settings.contains(decl.bytes.name)) {
                *error = QStringLiteral("storage buffer '%1': no setting '%2' sizes it")
                             .arg(QString::fromLatin1(decl.name), QString::fromLatin1(decl.bytes.name));
                return false;
            }
            bytes = settings.value(decl.bytes.name);
        }
        if (!(bytes >= 4.0 && bytes <= double(kMaxStorageBufferBytes)) || bytes != std::floor(bytes)
            || qint64(bytes) % 4 != 0) {
            *error = QStringLiteral("storage buffer '%1': %2 bytes is not a multiple of 4 from 4 to %3")
                         .arg(QString::fromLatin1(decl.name)).arg(bytes).arg(kMaxStorageBufferBytes);
            return false;
        }
        sizes.append(quint32(bytes));
    }
    for (const StorageImageDeclaration &decl : images) {
        const Image *kept = image(decl.name);
        if (kept && kept->decl.sameShape(decl) && kept->decl.sameSize(decl))
            continue;                         // audit 5 L3: asked only of an image to be made
        if (!storageImageUsable(rhi, decl)) {
            *error = QStringLiteral("storage image '%1': this device cannot load and store %2 %3D images")
                         .arg(QString::fromLatin1(decl.name), storageFormatName(decl.format)).arg(decl.dimensions);
            return false;
        }
    }
    QList<Made *> made;                       // owned until phase 2 (Qt containers only)
    QList<MadeImage *> madeImages;
    const auto drop = [&made, &madeImages]() {
        for (Made *m : made)
            delete m;
        for (MadeImage *m : madeImages)
            delete m;
        made.clear();
        madeImages.clear();
    };
    for (qsizetype k = 0; k < buffers.size(); ++k) {
        const StorageBufferDeclaration &decl = buffers.at(k);
        Buffer *existing = nullptr;
        for (Buffer *b : m_buffers) {
            if (b->decl.name == decl.name)
                existing = b;
        }
        if (existing && existing->buffer && existing->decl.sameShape(decl) && existing->bytes == sizes.at(k))
            continue;                         // kept
        QRhiBuffer::UsageFlags usage = QRhiBuffer::StorageBuffer;
        if (decl.vertex)
            usage |= QRhiBuffer::VertexBuffer;
        if (decl.indirect)
            usage |= QRhiBuffer::IndirectBuffer;
        Made *m = new Made;
        m->index = k;
        m->existing = existing;
        m->bytes = sizes.at(k);
        m->buffer.reset(rhi->newBuffer(QRhiBuffer::Static, usage, m->bytes));
        m->buffer->setName(QByteArrayLiteral("srpss core storage buffer ") + decl.name);
        made.append(m);
        g_objectsCreated.fetchAndAddRelaxed(1);
        if (!m->buffer->create()) {
            *error = QStringLiteral("storage buffer '%1' (%2 bytes) could not be created")
                         .arg(QString::fromLatin1(decl.name)).arg(m->bytes);
            drop();
            return false;
        }
    }
    if (!made.isEmpty() && !ensureKernels(rhi, error)) {
        drop();
        return false;
    }
    for (qsizetype k = 0; k < images.size(); ++k) {
        const StorageImageDeclaration &decl = images.at(k);
        Image *existing = nullptr;
        for (Image *i : m_images) {
            if (i->decl.name == decl.name)
                existing = i;
        }
        if (existing && existing->texture && existing->decl.sameShape(decl) && existing->decl.sameSize(decl))
            continue;                         // kept
        // UsedAsTransferSource: the harness's readback copies from it (Vulkan validates the usage; no cost otherwise).
        const QRhiTexture::Flags flags = QRhiTexture::UsedWithLoadStore | QRhiTexture::UsedAsTransferSource
            | (decl.dimensions == 3 ? QRhiTexture::ThreeDimensional : QRhiTexture::Flags());
        MadeImage *m = new MadeImage;
        m->index = k;
        m->texture.reset(decl.dimensions == 3
            ? rhi->newTexture(decl.format, decl.size[0], decl.size[1], decl.size[2], 1, flags)
            : rhi->newTexture(decl.format, QSize(decl.size[0], decl.size[1]), 1, flags));
        m->texture->setName(QByteArrayLiteral("srpss core storage image ") + decl.name);
        madeImages.append(m);
        g_objectsCreated.fetchAndAddRelaxed(1);
        if (!m->texture->create()) {
            *error = QStringLiteral("storage image '%1' could not be created").arg(QString::fromLatin1(decl.name));
            drop();
            return false;
        }
    }
    // Phase 2: commit. A new buffer is zeroed by the clear kernel; one that replaces a buffer of the same shape (its size
    // changed) takes its prefix through the copy kernel (D16 choice C: the drift's history survives a capacity change);
    // the replaced one goes after the edge's copy is recorded.
    const auto edgeOp = [this](const Op &op) {
        if (m_opCount < kMaxStorageEdgeOps)
            m_ops[m_opCount++] = op;
    };
    QList<Buffer *> next;
    for (qsizetype k = 0; k < buffers.size(); ++k) {
        const StorageBufferDeclaration &decl = buffers.at(k);
        Made *m = nullptr;
        for (Made *candidate : made) {
            if (candidate->index == k)
                m = candidate;
        }
        if (!m) {
            for (Buffer *b : m_buffers) {
                if (b->decl.name == decl.name) {
                    b->decl = decl;           // kept (its size and shape hold)
                    next.append(b);
                }
            }
            continue;
        }
        Buffer *b = new Buffer;
        b->decl = decl;
        b->bytes = m->bytes;
        b->buffer = std::move(m->buffer);
        countLive(g_buffers, g_bufferBytes, qint64(b->bytes), 1);
        edgeOp(Op { false, b->buffer.get(), nullptr, 0u, 0u, b->bytes / 4u });
        if (m->existing && m->existing->buffer && m->existing->decl.sameShape(decl)) {
            edgeOp(Op { true, b->buffer.get(), m->existing->buffer.get(), 0u, 0u,
                        qMin(b->bytes, m->existing->bytes) / 4u });
            b->fresh = m->existing->fresh;    // its history copied: the entries over it are not fresh (audit 5 M2)
        } else {
            *fresh = true;
            b->fresh = ++m_freshSerial;
        }
        next.append(b);
        ++m_objects;
    }
    for (Buffer *b : m_buffers) {
        if (!next.contains(b))
            m_retiring.append(b);             // replaced or no longer declared: released after the edge
    }
    m_buffers = next;
    QList<Image *> nextImages;
    for (qsizetype k = 0; k < images.size(); ++k) {
        const StorageImageDeclaration &decl = images.at(k);
        MadeImage *m = nullptr;
        for (MadeImage *candidate : madeImages) {
            if (candidate->index == k)
                m = candidate;
        }
        if (!m) {
            for (Image *i : m_images) {
                if (i->decl.name == decl.name)
                    nextImages.append(i);
            }
            continue;
        }
        // Zeroed by one upload at this edge: a slice of zeros, shared by every slice (an image's content is its
        // dispatches' work: no prefix is kept).
        const qsizetype slice = qsizetype(decl.size[0]) * decl.size[1] * storageTexelBytes(decl.format);
        const QByteArray zeros(slice, '\0');
        QList<QRhiTextureUploadEntry> entries;
        for (int s = 0; s < decl.size[2]; ++s)
            entries.append(QRhiTextureUploadEntry(s, 0, QRhiTextureSubresourceUploadDescription(zeros)));
        QRhiTextureUploadDescription description;
        description.setEntries(entries.cbegin(), entries.cend());
        uploadTextureCounted(updates, m->texture.get(), description);
        m_uploaded = true;
        g_imageZeroUploads.fetchAndAddRelaxed(1);
        Image *i = new Image;
        i->decl = decl;
        i->texture = std::move(m->texture);
        i->bytes = qint64(slice) * decl.size[2];
        i->fresh = ++m_freshSerial;
        countLive(g_images, g_imageBytes, i->bytes, 1);
        nextImages.append(i);
        *fresh = true;
        ++m_objects;
    }
    for (Image *i : m_images) {
        if (!nextImages.contains(i))
            releaseImage(i);                  // its bindings are made again before any pass reads the new one
    }
    m_images = nextImages;
    drop();
    if (m_buffers.isEmpty() && m_images.isEmpty() && m_opCount == 0 && m_retiring.isEmpty())
        releaseKernels();
    return true;
}

bool ModeStorage::ensureKernels(QRhi *rhi, QString *error)
{
    if (m_kernelRhi == rhi && m_clear && m_copy)
        return true;
    releaseKernels();
    const QShader clear = shaderFrom(storage_clear_comp_qsb, storage_clear_comp_qsb_size);
    const QShader copy = shaderFrom(storage_copy_comp_qsb, storage_copy_comp_qsb_size);
    if (!clear.isValid() || !copy.isValid() || !rhi->isFeatureSupported(QRhi::Compute)) {
        *error = QStringLiteral("the storage kernels need QRhi::Compute and their shaders (storage_clear.comp, "
                                "storage_copy.comp)");
        return false;
    }
    m_opStride = quint32(rhi->ubufAligned(int(kKernelBlockBytes)));
    m_opBlocks.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, m_opStride * kMaxStorageEdgeOps));
    m_opBlocks->setName(QByteArrayLiteral("srpss core storage kernel blocks"));
    m_dummy.reset(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer, 16));
    m_dummy->setName(QByteArrayLiteral("srpss core storage kernel layout buffer"));
    g_objectsCreated.fetchAndAddRelaxed(2);
    bool ok = m_opBlocks->create() && m_dummy->create();
    const QRhiShaderResourceBinding::StageFlags cs = QRhiShaderResourceBinding::ComputeStage;
    m_clearLayout.reset(rhi->newShaderResourceBindings());
    m_clearLayout->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, cs, m_opBlocks.get(),
                                                                                           kKernelBlockBytes),
                                 QRhiShaderResourceBinding::bufferStore(1, cs, m_dummy.get()) });
    m_copyLayout.reset(rhi->newShaderResourceBindings());
    m_copyLayout->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, cs, m_opBlocks.get(),
                                                                                          kKernelBlockBytes),
                                QRhiShaderResourceBinding::bufferStore(1, cs, m_dummy.get()),
                                QRhiShaderResourceBinding::bufferLoad(2, cs, m_dummy.get()) });
    g_objectsCreated.fetchAndAddRelaxed(2);
    ok = ok && m_clearLayout->create() && m_copyLayout->create();
    m_clear.reset(doorComputePipeline(rhi));
    m_clear->setName(QByteArrayLiteral("srpss core storage clear"));
    m_clear->setShaderStage({ QRhiShaderStage::Compute, clear });
    m_clear->setShaderResourceBindings(m_clearLayout.get());
    m_copy.reset(doorComputePipeline(rhi));
    m_copy->setName(QByteArrayLiteral("srpss core storage copy"));
    m_copy->setShaderStage({ QRhiShaderStage::Compute, copy });
    m_copy->setShaderResourceBindings(m_copyLayout.get());
    g_objectsCreated.fetchAndAddRelaxed(2);
    ok = ok && createPipeline(m_clear.get()) && createPipeline(m_copy.get());
    if (!ok) {
        releaseKernels();
        *error = QStringLiteral("the storage kernels could not be created");
        return false;
    }
    m_kernelRhi = rhi;
    return true;
}

QRhiResourceUpdateBatch *ModeStorage::recordEdges(QRhi *rhi, QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *updates)
{
    if (m_opCount == 0)
        return updates;
    // Each operation's block at its offset, written whole once (the fast path; never a batch update): its range and the
    // dispatch's invocations, the stride each invocation steps by.
    const QRhiShaderResourceBinding::StageFlags cs = QRhiShaderResourceBinding::ComputeStage;
    const quint32 maxGroups = quint32(qMax(1, qMin(rhi->resourceLimit(QRhi::MaxThreadGroupsPerDimension), 65535)));
    const auto groupsOf = [maxGroups](quint32 words) {
        return qMin((words + kStorageKernelGroup - 1) / kStorageKernelGroup, maxGroups);
    };
    char *p = m_opBlocks ? beginBufferWriteCounted(m_opBlocks.get(), qint64(m_opCount) * m_opStride) : nullptr;
    if (p) {
        for (int k = 0; k < m_opCount; ++k) {
            const Op &op = m_ops[k];
            const quint32 block[8] = { op.dstWord, op.srcWord, op.words, 0u, groupsOf(op.words) * kStorageKernelGroup,
                                       0u, 0u, 0u };
            std::memcpy(p + quint64(k) * m_opStride, block, sizeof(block));
        }
    }
    if (m_opBlocks)
        m_opBlocks->endFullDynamicBufferUpdateForCurrentFrame();
    QRhiResourceUpdateBatch *pending = updates;
    for (int k = 0; k < m_opCount; ++k) {
        const Op &op = m_ops[k];
        if (!op.dst || op.words == 0 || (op.copy && !op.src))
            continue;
        RhiOwned<QRhiShaderResourceBindings> &bindings = m_opBindings[k];
        bindings.reset(rhi->newShaderResourceBindings());
        const QRhiShaderResourceBinding block = QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            0, cs, m_opBlocks.get(), kKernelBlockBytes);
        if (op.copy) {
            bindings->setBindings({ block, QRhiShaderResourceBinding::bufferStore(1, cs, op.dst),
                                    QRhiShaderResourceBinding::bufferLoad(2, cs, op.src) });
        } else {
            bindings->setBindings({ block, QRhiShaderResourceBinding::bufferStore(1, cs, op.dst) });
        }
        g_objectsCreated.fetchAndAddRelaxed(1);
        if (!bindings->create())
            continue;
        // One QRhi compute pass an operation (D16 choice A): the clear before the copy into the same buffer is a
        // write-after-write QRhi barriers at the boundary.
        beginComputePassCounted(cb, pending);
        pending = nullptr;
        setComputePipelineAdopting(cb, op.copy ? m_copy.get() : m_clear.get());
        const QRhiCommandBuffer::DynamicOffset offset { 0, quint32(k) * m_opStride };
        adoptMultisampleSamplerState(bindings.get());
        cb->setShaderResources(bindings.get(), 1, &offset);
        dispatchCounted(cb, int(groupsOf(op.words)), 1, 1);
        endComputePassCounted(cb);
        countComputePass();
        (op.copy ? g_copies : g_clears).fetchAndAddRelaxed(1);
    }
    m_opCount = 0;
    // The replaced buffers stay until the next record's sync (the copies just recorded read them).
    return pending;
}

QJsonObject ModeStorage::stateJson() const
{
    QJsonArray buffers;
    for (const Buffer *b : m_buffers) {
        QJsonObject o = b->decl.toJson();
        o.insert(QStringLiteral("allocated_bytes"), double(b->bytes));
        buffers.append(o);
    }
    QJsonArray images;
    for (const Image *i : m_images) {
        QJsonObject o = i->decl.toJson();
        o.insert(QStringLiteral("allocated_bytes"), double(i->bytes));
        images.append(o);
    }
    QJsonObject o;
    o.insert(QStringLiteral("buffers"), buffers);
    o.insert(QStringLiteral("images"), images);
    o.insert(QStringLiteral("objects"), double(m_objects));
    o.insert(QStringLiteral("kernels"), bool(m_clear));
    return o;
}

} // namespace srpss_core
