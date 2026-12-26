// Meshes and buffers (N3.2, D15): mesh_buffers.h has the contract.
#include "mesh_buffers.h"

#include "frame_abi_generated.h"
#include "frame_work.h"
#include "mode_schema.h"
#include "rhi_owned.h"

#include <QtCore/QJsonDocument>
#include <QtCore/QJsonParseError>

#include <cstring>

namespace srpss_core {

namespace fa = frame_abi;

const char kBuiltinQuadMesh[] = "quad";
const char kBatchMember[] = "u_srpss_batch";

namespace {

QAtomicInteger<int> g_meshes { 0 };
QAtomicInteger<qint64> g_meshBytes { 0 };
QAtomicInteger<int> g_meshImages { 0 };
QAtomicInteger<qint64> g_meshImageBytes { 0 };
QAtomicInteger<qint64> g_meshUploads { 0 };
QAtomicInteger<int> g_streams { 0 };
QAtomicInteger<qint64> g_streamBytes { 0 };
QAtomicInteger<qint64> g_streamWrites { 0 };
QAtomicInteger<qint64> g_streamBytesWritten { 0 };
QAtomicInteger<int> g_arenas { 0 };
QAtomicInteger<qint64> g_arenaBytes { 0 };
QAtomicInteger<qint64> g_arenaWrites { 0 };
QAtomicInteger<qint64> g_buffersCreated { 0 };
QAtomicInteger<qint64> g_indirectDraws { 0 };
QAtomicInteger<qint64> g_batchedIndirect { 0 };
QAtomicInteger<qint64> g_batchedLoop { 0 };
QAtomicInteger<qint64> g_recordsTimed { 0 };
QAtomicInteger<qint64> g_recordNs { 0 };
QAtomicInteger<qint64> g_streamWriteNs { 0 };
QAtomicInteger<qint64> g_packNs { 0 };
QAtomicInteger<qint64> g_packValuesNs { 0 };
QAtomicInteger<quint64> g_meshGenerations { 0 };
QAtomicInteger<int> g_hideDrawParameters { 0 };
QAtomicInteger<int> g_hideDrawIndirect { 0 };     // ABI 41 (N5.2f, N4.c)
QAtomicInteger<quint32> g_directFirstInstance { 0 };
QAtomicInteger<int> g_recreateStreams { 0 };
QAtomicInteger<int> g_skipMeshRelease { 0 };
QAtomicInteger<int> g_instancesPastUsed { 0 };
QAtomicInteger<qint64> g_drawsRefused { 0 };
QAtomicInteger<qint64> g_entriesSkipped { 0 }; // ABI 42
QAtomicInteger<qint64> g_persistentKept { 0 }; // ABI 60
QAtomicInteger<qint64> g_emptyRuns { 0 }; // ABI 82
QAtomicInteger<qint64> g_persistentRedrawn { 0 };

// The item quad of the Python host (render_host.py _ensure_quad): (0,0), (1,0), (0,1), (1,1), a strip.
constexpr float kQuadVertices[8] = { 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f };

bool identifier(const QByteArray &name, bool upper)
{
    if (name.isEmpty() || name.size() > 64 || (name.at(0) >= '0' && name.at(0) <= '9'))
        return false;
    for (const char c : name) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || (upper && c >= 'A' && c <= 'Z');
        if (!ok)
            return false;
    }
    return true;
}

bool u32Of(const QJsonValue &value, quint32 *out)
{
    if (!value.isDouble())
        return false;
    const double number = value.toDouble();
    if (!(number >= 0.0 && number <= 4294967295.0) || number != double(qint64(number)))
        return false;
    *out = quint32(number);
    return true;
}

const char *const kBlendOps[] = { "add", "subtract", "reverse_subtract", "min", "max" };
const char *const kBlendFactors[] = { "zero", "one", "src_color", "one_minus_src_color", "dst_color",
                                      "one_minus_dst_color", "src_alpha", "one_minus_src_alpha", "dst_alpha",
                                      "one_minus_dst_alpha" };

QRhiGraphicsPipeline::BlendOp rhiOp(int i)
{
    switch (i) {
    case 1: return QRhiGraphicsPipeline::Subtract;
    case 2: return QRhiGraphicsPipeline::ReverseSubtract;
    case 3: return QRhiGraphicsPipeline::Min;
    case 4: return QRhiGraphicsPipeline::Max;
    default: return QRhiGraphicsPipeline::Add;
    }
}

int opIndex(QRhiGraphicsPipeline::BlendOp op)
{
    switch (op) {
    case QRhiGraphicsPipeline::Subtract: return 1;
    case QRhiGraphicsPipeline::ReverseSubtract: return 2;
    case QRhiGraphicsPipeline::Min: return 3;
    case QRhiGraphicsPipeline::Max: return 4;
    default: return 0;
    }
}

QRhiGraphicsPipeline::BlendFactor rhiFactor(int i)
{
    static const QRhiGraphicsPipeline::BlendFactor factors[] = {
        QRhiGraphicsPipeline::Zero, QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::SrcColor,
        QRhiGraphicsPipeline::OneMinusSrcColor, QRhiGraphicsPipeline::DstColor, QRhiGraphicsPipeline::OneMinusDstColor,
        QRhiGraphicsPipeline::SrcAlpha, QRhiGraphicsPipeline::OneMinusSrcAlpha, QRhiGraphicsPipeline::DstAlpha,
        QRhiGraphicsPipeline::OneMinusDstAlpha };
    return factors[qBound(0, i, 9)];
}

int factorIndex(QRhiGraphicsPipeline::BlendFactor factor)
{
    for (int i = 0; i < 10; ++i) {
        if (rhiFactor(i) == factor)
            return i;
    }
    return -1;
}

int indexOf(const QString &text, const char *const *names, int count)
{
    for (int i = 0; i < count; ++i) {
        if (text == QLatin1String(names[i]))
            return i;
    }
    return -1;
}

bool parseBlendTriple(const QJsonValue &value, QRhiGraphicsPipeline::BlendOp *op, QRhiGraphicsPipeline::BlendFactor *src,
                      QRhiGraphicsPipeline::BlendFactor *dst)
{
    const QJsonArray a = value.toArray();
    if (!value.isArray() || a.size() != 3)
        return false;
    const int o = indexOf(a.at(0).toString(), kBlendOps, 5);
    const int s = indexOf(a.at(1).toString(), kBlendFactors, 10);
    const int d = indexOf(a.at(2).toString(), kBlendFactors, 10);
    if (o < 0 || s < 0 || d < 0)
        return false;
    *op = rhiOp(o);
    *src = rhiFactor(s);
    *dst = rhiFactor(d);
    return true;
}

QJsonArray tripleJson(QRhiGraphicsPipeline::BlendOp op, QRhiGraphicsPipeline::BlendFactor src,
                      QRhiGraphicsPipeline::BlendFactor dst)
{
    const int s = factorIndex(src);
    const int d = factorIndex(dst);
    return QJsonArray { QLatin1String(kBlendOps[opIndex(op)]), s >= 0 ? QLatin1String(kBlendFactors[s]) : QLatin1String("?"),
                        d >= 0 ? QLatin1String(kBlendFactors[d]) : QLatin1String("?") };
}

void countBuffer(QAtomicInteger<int> &live, QAtomicInteger<qint64> &bytes, qint64 size, int sign)
{
    live.fetchAndAddRelaxed(sign);
    bytes.fetchAndAddRelaxed(sign * size);
}

} // namespace

// ------------------------------------------------------------------------------------------- declarations

const MeshAttribute *RecordLayout::attribute(const QByteArray &name) const
{
    for (const MeshAttribute &a : attributes) {
        if (a.name == name)
            return &a;
    }
    return nullptr;
}

QJsonObject RecordLayout::toJson() const
{
    QJsonArray list;
    for (const MeshAttribute &a : attributes) {
        list.append(QJsonObject { { QStringLiteral("name"), QString::fromLatin1(a.name) },
                                  { QStringLiteral("components"), a.components },
                                  { QStringLiteral("offset"), double(a.offset) } });
    }
    return QJsonObject { { QStringLiteral("stride"), double(stride) }, { QStringLiteral("attributes"), list } };
}

bool parseRecordLayout(const QJsonValue &value, RecordLayout *out, const QString &label, QString *error)
{
    const QJsonObject o = value.toObject();
    RecordLayout layout;
    const QJsonArray attributes = o.value(QStringLiteral("attributes")).toArray();
    const bool shaped = value.isObject() && o.size() == 2 && u32Of(o.value(QStringLiteral("stride")), &layout.stride)
        && layout.stride > 0 && layout.stride % 4 == 0 && layout.stride <= 256 && !attributes.isEmpty()
        && attributes.size() <= kMaxMeshAttributes;
    if (!shaped) {
        *error = QStringLiteral("%1: a layout is {\"stride\": bytes (a multiple of 4, at most 256), \"attributes\": 1 to "
                                "%2 {\"name\", \"components\": 1 to 4, \"offset\"}}").arg(label).arg(kMaxMeshAttributes);
        return false;
    }
    for (const QJsonValue &entry : attributes) {
        const QJsonObject a = entry.toObject();
        MeshAttribute attribute;
        attribute.name = a.value(QStringLiteral("name")).toString().toLatin1();
        quint32 components = 0;
        const bool ok = entry.isObject() && a.size() == 3 && identifier(attribute.name, true)
            && u32Of(a.value(QStringLiteral("components")), &components) && components >= 1 && components <= 4
            && u32Of(a.value(QStringLiteral("offset")), &attribute.offset) && attribute.offset % 4 == 0
            && attribute.offset + 4 * components <= layout.stride;
        if (!ok || layout.attribute(attribute.name)) {
            *error = QStringLiteral("%1: attribute '%2' is {\"name\": an identifier named once, \"components\": 1 to 4, "
                                    "\"offset\": a multiple of 4 inside the stride}")
                         .arg(label, QString::fromLatin1(attribute.name));
            return false;
        }
        attribute.components = int(components);
        layout.attributes.append(attribute);
    }
    *out = layout;
    return true;
}

QJsonValue DrawCount::toJson() const
{
    switch (kind) {
    case Kind::Named:
        return QString::fromLatin1(name);
    case Kind::Mesh:
        return QStringLiteral("mesh");
    case Kind::Number:
        break;
    }
    return double(number);
}

bool parseDrawCount(const QJsonValue &value, bool meshAllowed, DrawCount *out)
{
    DrawCount count;
    if (value.isDouble()) {
        if (!u32Of(value, &count.number))
            return false;
        *out = count;
        return true;
    }
    const QByteArray text = value.toString().toLatin1();
    if (text == "mesh") {
        if (!meshAllowed)
            return false;
        count.kind = DrawCount::Kind::Mesh;
        *out = count;
        return true;
    }
    if (!value.isString() || !identifier(text, false))
        return false;
    count.kind = DrawCount::Kind::Named;
    count.name = text;
    *out = count;
    return true;
}

QString streamKindName(StreamKind kind)
{
    return kind == StreamKind::Instance ? QStringLiteral("instance")
        : kind == StreamKind::Indirect ? QStringLiteral("indirect")
                                        : QStringLiteral("storage");
}

QJsonObject StreamDeclaration::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(name));
    o.insert(QStringLiteral("field"), QString::fromLatin1(field));
    o.insert(QStringLiteral("kind"), streamKindName(kind));
    if (kind == StreamKind::Instance)
        o.insert(QStringLiteral("layout"), layout.toJson());
    if (!used.isEmpty())
        o.insert(QStringLiteral("used"), QString::fromLatin1(used));
    o.insert(QStringLiteral("capacity"), double(capacity));
    return o;
}

bool parseStreamDeclaration(const QJsonValue &value, StreamDeclaration *out, QString *error)
{
    const QJsonObject o = value.toObject();
    StreamDeclaration s;
    s.name = o.value(QStringLiteral("name")).toString().toLatin1();
    s.field = o.value(QStringLiteral("field")).toString().toLatin1();
    const QString kind = o.value(QStringLiteral("kind")).toString();
    const bool instance = kind == QLatin1String("instance");
    s.kind = instance ? StreamKind::Instance
        : kind == QLatin1String("indirect") ? StreamKind::Indirect
                                            : StreamKind::Storage;
    const bool known = instance || kind == QLatin1String("storage") || kind == QLatin1String("indirect");
    const bool withUsed = o.contains(QStringLiteral("used"));
    s.used = o.value(QStringLiteral("used")).toString().toLatin1();
    if (!value.isObject() || !known || o.size() != (instance ? 4 : 3) + (withUsed ? 1 : 0) || !identifier(s.name, false)
        || !identifier(s.field, false) || (withUsed && !identifier(s.used, false)) || s.used == s.field) {
        *error = QStringLiteral("a stream is {\"name\", \"field\": the record's array field, \"kind\": instance, storage "
                                "or indirect, \"layout\": {...} (instance only), \"used\": the u32 field counting an f32 "
                                "field's used elements}");
        return false;
    }
    if (instance && !parseRecordLayout(o.value(QStringLiteral("layout")), &s.layout,
                                       QStringLiteral("stream '%1'").arg(QString::fromLatin1(s.name)), error))
        return false;
    *out = s;
    return true;
}

QString streamFieldFits(const StreamDeclaration &stream, const fa::Field &field)
{
    const QString label = QStringLiteral("stream '%1' (field '%2')")
                              .arg(QString::fromLatin1(stream.name), QLatin1String(field.name));
    const bool f32 = field.kind == fa::FieldKind::F32;
    const bool u32 = field.kind == fa::FieldKind::U32;
    if (stream.kind == StreamKind::Instance && !f32)
        return QStringLiteral("%1: an instance stream reads an f32 field").arg(label);
    if (stream.kind == StreamKind::Storage && !(f32 || (u32 && field.count > 1)))
        return QStringLiteral("%1: a storage stream reads an f32 field or a u32 array").arg(label);
    if (stream.kind == StreamKind::Indirect && !(u32 && field.count % 4 == 0))
        return QStringLiteral("%1: an indirect stream reads a u32 array of four-number commands").arg(label);
    const quint32 bytes = 4u * field.count;
    if (stream.kind == StreamKind::Instance && bytes % stream.layout.stride != 0)
        return QStringLiteral("%1: %2 bytes are not whole %3-byte records").arg(label).arg(bytes).arg(stream.layout.stride);
    return QString();
}

QString streamUsedFits(const StreamDeclaration &stream, const fa::Field &field, const fa::Field *used)
{
    const QString label = QStringLiteral("stream '%1' (field '%2')")
                              .arg(QString::fromLatin1(stream.name), QLatin1String(field.name));
    if (field.kind != fa::FieldKind::F32) {
        return stream.used.isEmpty() ? QString()
                                     : QStringLiteral("%1: a used length belongs to an f32 field").arg(label);
    }
    if (stream.used.isEmpty())
        return QStringLiteral("%1: an f32 stream names its used length (\"used\": a u32 field)").arg(label);
    if (!used) {
        return QStringLiteral("%1: the record has no used-length field '%2'")
            .arg(label, QString::fromLatin1(stream.used));
    }
    if (used->kind != fa::FieldKind::U32 || used->count != 1)
        return QStringLiteral("%1: the used length '%2' is a u32 scalar").arg(label, QString::fromLatin1(stream.used));
    if (used->check != fa::FieldCheck::AtMost || used->limit > field.count) {
        return QStringLiteral("%1: the used length '%2' takes an at_most rule within the field's %3 elements")
            .arg(label, QString::fromLatin1(stream.used)).arg(field.count);
    }
    return QString();
}

bool parseBlendObject(const QJsonValue &value, QRhiGraphicsPipeline::TargetBlend *out)
{
    const QJsonObject o = value.toObject();
    QRhiGraphicsPipeline::TargetBlend b;
    b.enable = true;
    if (!value.isObject() || o.size() != 2
        || !parseBlendTriple(o.value(QStringLiteral("color")), &b.opColor, &b.srcColor, &b.dstColor)
        || !parseBlendTriple(o.value(QStringLiteral("alpha")), &b.opAlpha, &b.srcAlpha, &b.dstAlpha))
        return false;
    *out = b;
    return true;
}

QJsonObject blendJson(const QRhiGraphicsPipeline::TargetBlend &b)
{
    return QJsonObject { { QStringLiteral("color"), tripleJson(b.opColor, b.srcColor, b.dstColor) },
                         { QStringLiteral("alpha"), tripleJson(b.opAlpha, b.srcAlpha, b.dstAlpha) } };
}

ArenaLayout arenaLayout(const QList<quint32> &sizes, int alignment)
{
    ArenaLayout layout;
    const quint32 align = quint32(qMax(1, alignment));
    quint32 offset = 0;
    for (const quint32 size : sizes) {
        offset = (offset + align - 1) / align * align;
        layout.offsets.append(offset);
        offset += size;
    }
    layout.size = (offset + align - 1) / align * align;
    return layout;
}

// ------------------------------------------------------------------------------------------- meshes (GUI thread)

MeshImage::MeshImage(const QByteArray &verticesIn, const QByteArray &instancesIn, const QByteArray &indicesIn)
    : vertices(verticesIn), instances(instancesIn), indices(indicesIn)
{
    g_meshImages.fetchAndAddRelaxed(1);
    g_meshImageBytes.fetchAndAddRelaxed(qint64(vertices.size()) + qint64(instances.size()) + qint64(indices.size()));
}

MeshImage::~MeshImage()
{
    g_meshImages.fetchAndAddRelaxed(-1);
    g_meshImageBytes.fetchAndAddRelaxed(-(qint64(vertices.size()) + qint64(instances.size())
                                          + qint64(indices.size())));
}

QJsonObject ModeMesh::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(name));
    o.insert(QStringLiteral("generation"), double(generation));
    o.insert(QStringLiteral("vertices"), vertexLayout.toJson());
    o.insert(QStringLiteral("vertex_count"), double(vertexCount));
    o.insert(QStringLiteral("instances"), instanceLayout.valid() ? QJsonValue(instanceLayout.toJson()) : QJsonValue());
    o.insert(QStringLiteral("instance_count"), double(instanceCount));
    o.insert(QStringLiteral("own_vertices"), double(ownVertices)); // ABI 82: 0 unless welded
    o.insert(QStringLiteral("storage"), storage);
    o.insert(QStringLiteral("image_held"), !image.isNull());
    return o;
}

void weldVertices(const QByteArray &vertices, quint32 stride, QByteArray *own, QByteArray *indices)
{
    const quint32 count = stride ? quint32(vertices.size() / stride) : 0u;
    // One place a slot, the last record met there: a mesh repeats a vertex within the triangles just past, or a row of
    // cells later, so a table that fits the processor's near cache finds nearly all of them. A record pushed out before
    // it comes again is kept twice and drawn just the same. Over every record of the mesh instead, Neon Lake's ground
    // (1.48 million vertices) took 34 ms on the GUI thread where this takes 6.5, for 8 % fewer kept (21 Dec 2026).
    constexpr int kSlotBits = 14;
    constexpr quint64 kMix = 0x9E3779B97F4A7C15ull;
    QList<quint32> table(qsizetype(1) << kSlotBits, 0u);
    quint32 *const slot = table.data();
    QByteArray kept(vertices.size(), Qt::Uninitialized);
    QByteArray places(qsizetype(count) * qsizetype(sizeof(quint32)), Qt::Uninitialized);
    char *const out = kept.data();
    char *const at = places.data();
    quint32 different = 0;
    for (quint32 v = 0; v < count; ++v) {
        const char *const record = vertices.constData() + quint64(v) * stride;
        quint64 mixed = 0;                           // over the record's floats (a layout's stride is in fours)
        for (quint32 b = 0; b + 4 <= stride; b += 4) {
            quint32 word;
            std::memcpy(&word, record + b, 4);
            mixed = (mixed ^ word) * kMix;
            mixed ^= mixed >> 32;
        }
        quint32 &held = slot[(mixed * kMix) >> (64 - kSlotBits)];
        quint32 place = held;
        bool same = place < different;               // nothing is kept yet at the very first record
        const char *const one = out + quint64(place) * stride;
        for (quint32 b = 0; same && b + 4 <= stride; b += 4) {
            quint32 word;
            quint32 other;
            std::memcpy(&word, record + b, 4);
            std::memcpy(&other, one + b, 4);
            same = word == other;
        }
        if (!same) {
            place = different++;
            std::memcpy(out + quint64(place) * stride, record, stride);
            held = place;
        }
        std::memcpy(at + quint64(v) * sizeof(quint32), &place, sizeof(quint32));
    }
    kept.resize(qsizetype(different) * qsizetype(stride));
    kept.squeeze();
    *own = kept;
    *indices = places;
}

// The core's own bytes of what a caller only lent for the call (``makeModeMesh``).
static QByteArray copyOf(const QByteArray &lent)
{
    return QByteArray(lent.constData(), lent.size());
}

bool makeModeMesh(const QByteArray &name, const QByteArray &declaration, const QByteArray &vertices,
                  const QByteArray &instances, ModeMesh *out, QString *error)
{
    const QString label = QStringLiteral("mesh '%1'").arg(QString::fromLatin1(name));
    if (!identifier(name, false) || name == kBuiltinQuadMesh) {
        *error = QStringLiteral("a mesh's name is an identifier (a-z, 0-9, _; at most 64), not the built-in 'quad'");
        return false;
    }
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(declaration, &parse);
    const QJsonObject o = document.object();
    const bool withInstances = o.contains(QStringLiteral("instances"));
    const bool withStorage = o.contains(QStringLiteral("storage")); // N3.3
    const bool withWeld = o.contains(QStringLiteral("weld")); // ABI 82
    const bool weld = o.value(QStringLiteral("weld")).toBool(false);
    if (parse.error != QJsonParseError::NoError || !document.isObject()
        || o.size() != 1 + (withInstances ? 1 : 0) + (withStorage ? 1 : 0) + (withWeld ? 1 : 0)
        || (withStorage && !o.value(QStringLiteral("storage")).isBool())
        || (withWeld && !o.value(QStringLiteral("weld")).isBool())
        || (weld && o.value(QStringLiteral("storage")).toBool(false))) {
        *error = QStringLiteral("%1: its declaration is {\"vertices\": a layout, \"instances\"?: a layout, \"storage\"?: "
                                "true or false, \"weld\"?: true or false (not with storage)}").arg(label);
        return false;
    }
    ModeMesh mesh;
    mesh.name = name;
    mesh.storage = o.value(QStringLiteral("storage")).toBool(false);
    if (!parseRecordLayout(o.value(QStringLiteral("vertices")), &mesh.vertexLayout, label + QStringLiteral(" vertices"),
                           error))
        return false;
    if (withInstances && !parseRecordLayout(o.value(QStringLiteral("instances")), &mesh.instanceLayout,
                                            label + QStringLiteral(" instances"), error))
        return false;
    if (vertices.isEmpty() || vertices.size() % mesh.vertexLayout.stride != 0
        || (withInstances && (instances.isEmpty() || instances.size() % mesh.instanceLayout.stride != 0))
        || (!withInstances && !instances.isEmpty())
        || qint64(vertices.size()) + qint64(instances.size()) > kMaxMeshBytes) {
        *error = QStringLiteral("%1: %2 vertex bytes and %3 instance bytes are not whole records of their strides, or "
                                "pass %4 bytes").arg(label).arg(vertices.size()).arg(instances.size()).arg(kMaxMeshBytes);
        return false;
    }
    mesh.vertexCount = quint32(vertices.size()) / mesh.vertexLayout.stride;
    mesh.instanceCount = withInstances ? quint32(instances.size()) / mesh.instanceLayout.stride : 0u;
    mesh.generation = g_meshGenerations.fetchAndAddRelaxed(1) + 1;
    if (weld) {
        QByteArray own;
        QByteArray indices;
        weldVertices(vertices, mesh.vertexLayout.stride, &own, &indices);
        mesh.ownVertices = quint32(own.size()) / mesh.vertexLayout.stride;
        mesh.image = QSharedPointer<MeshImage>::create(own, copyOf(instances), indices);
    } else {
        mesh.image = QSharedPointer<MeshImage>::create(copyOf(vertices), copyOf(instances));
    }
    *out = mesh;
    return true;
}

// ------------------------------------------------------------------------------------------- counts and controls

MeshBufferCounts meshBufferCounts()
{
    MeshBufferCounts c;
    c.meshes = g_meshes.loadRelaxed();
    c.meshBytes = g_meshBytes.loadRelaxed();
    c.meshImages = g_meshImages.loadRelaxed();
    c.meshImageBytes = g_meshImageBytes.loadRelaxed();
    c.meshUploads = g_meshUploads.loadRelaxed();
    c.streams = g_streams.loadRelaxed();
    c.streamBytes = g_streamBytes.loadRelaxed();
    c.streamWrites = g_streamWrites.loadRelaxed();
    c.streamBytesWritten = g_streamBytesWritten.loadRelaxed();
    c.arenas = g_arenas.loadRelaxed();
    c.arenaBytes = g_arenaBytes.loadRelaxed();
    c.arenaWrites = g_arenaWrites.loadRelaxed();
    c.buffersCreated = g_buffersCreated.loadRelaxed();
    c.indirectDraws = g_indirectDraws.loadRelaxed();
    c.batchedIndirect = g_batchedIndirect.loadRelaxed();
    c.batchedLoop = g_batchedLoop.loadRelaxed();
    c.recordsTimed = g_recordsTimed.loadRelaxed();
    c.recordNs = g_recordNs.loadRelaxed();
    c.streamWriteNs = g_streamWriteNs.loadRelaxed();
    c.packNs = g_packNs.loadRelaxed();
    c.packValuesNs = g_packValuesNs.loadRelaxed();
    c.drawsRefused = g_drawsRefused.loadRelaxed();
    c.entriesSkipped = g_entriesSkipped.loadRelaxed();
    c.persistentKept = g_persistentKept.loadRelaxed();
    c.emptyRuns = g_emptyRuns.loadRelaxed();
    c.persistentRedrawn = g_persistentRedrawn.loadRelaxed();
    return c;
}

void countRecordTime(qint64 recordNs, qint64 streamWriteNs)
{
    g_recordsTimed.fetchAndAddRelaxed(1);
    g_recordNs.fetchAndAddRelaxed(recordNs);
    g_streamWriteNs.fetchAndAddRelaxed(streamWriteNs);
}

void countPackTime(qint64 packNs, qint64 valuesNs)
{
    g_packNs.fetchAndAddRelaxed(packNs);
    g_packValuesNs.fetchAndAddRelaxed(valuesNs);
}

void countIndirectDraw() { g_indirectDraws.fetchAndAddRelaxed(1); }
void countDrawRefused() { g_drawsRefused.fetchAndAddRelaxed(1); }
void countEntrySkipped() { g_entriesSkipped.fetchAndAddRelaxed(1); }
void countEmptyRun() { g_emptyRuns.fetchAndAddRelaxed(1); }
void countPersistentRun(bool kept) { (kept ? g_persistentKept : g_persistentRedrawn).fetchAndAddRelaxed(1); }
void countBatched(bool indirect) { (indirect ? g_batchedIndirect : g_batchedLoop).fetchAndAddRelaxed(1); }
void meshesCountUpload() { g_meshUploads.fetchAndAddRelaxed(1); }

void setHideDrawParameters(bool hide) { g_hideDrawParameters.storeRelaxed(hide ? 1 : 0); }
bool hideDrawParameters() { return g_hideDrawParameters.loadRelaxed() != 0; }
void setDirectFirstInstance(quint32 first) { g_directFirstInstance.storeRelaxed(first); }
quint32 directFirstInstance() { return g_directFirstInstance.loadRelaxed(); }
void setRecreateStreams(bool recreate) { g_recreateStreams.storeRelaxed(recreate ? 1 : 0); }
bool recreateStreams() { return g_recreateStreams.loadRelaxed() != 0; }
void setSkipMeshRelease(bool skip) { g_skipMeshRelease.storeRelaxed(skip ? 1 : 0); }
bool skipMeshRelease() { return g_skipMeshRelease.loadRelaxed() != 0; }
void setInstancesPastUsed(bool past) { g_instancesPastUsed.storeRelaxed(past ? 1 : 0); }
bool instancesPastUsed() { return g_instancesPastUsed.loadRelaxed() != 0; }

void setHideDrawIndirect(bool hide) { g_hideDrawIndirect.storeRelaxed(hide ? 1 : 0); }
bool hideDrawIndirect() { return g_hideDrawIndirect.loadRelaxed() != 0; }

bool drawIndirectAvailable(QRhi *rhi)
{
    return rhi && !hideDrawIndirect() && rhi->isFeatureSupported(QRhi::DrawIndirect);
}

bool drawIndirectMultiAvailable(QRhi *rhi)
{
    return drawIndirectAvailable(rhi) && rhi->isFeatureSupported(QRhi::DrawIndirectMulti);
}

bool drawParametersAvailable(QRhi *rhi)
{
    return rhi && !hideDrawParameters() && drawIndirectMultiAvailable(rhi)
        && rhi->isFeatureSupported(QRhi::ShaderDrawParameters);
}

// ------------------------------------------------------------------------------------------- ModeMeshes

ModeMeshes::~ModeMeshes()
{
    release();
}

const ModeMeshes::Gpu *ModeMeshes::find(const QByteArray &name) const
{
    for (const Gpu &gpu : m_meshes) {
        if (!gpu.name.isEmpty() && gpu.name == name && gpu.vertices)
            return &gpu;
    }
    return nullptr;
}

int ModeMeshes::live() const
{
    int n = 0;
    for (const Gpu &gpu : m_meshes)
        n += (gpu.vertices ? 1 : 0) + (gpu.instances ? 1 : 0) + (gpu.indices ? 1 : 0);
    return n;
}

void ModeMeshes::releaseGpu(Gpu &gpu)
{
    if (gpu.vertices)
        countBuffer(g_meshes, g_meshBytes, gpu.bytes, -1);
    gpu.vertices.reset();                     // QRhi releases the native buffer after the frames that use it
    gpu.instances.reset();
    gpu.indices.reset();
    gpu.ownVertices = 0;
    gpu.name.clear();
    gpu.generation = 0;
    gpu.bytes = 0;
    ++m_objects;
}

void ModeMeshes::release()
{
    if (skipMeshRelease())
        return;                               // the retirement proof's control: the meshes left behind (counted)
    for (Gpu &gpu : m_meshes) {
        if (gpu.vertices || !gpu.name.isEmpty())
            releaseGpu(gpu);
    }
}

bool ModeMeshes::upload(QRhi *rhi, QRhiResourceUpdateBatch *updates, Gpu &gpu, const ModeMesh &mesh,
                        const QSharedPointer<MeshImage> &image, QStringList *lost)
{
    // N3.3: a mesh with storage usage is also a StorageBuffer (compute reads it, D3's geometry once per revision).
    const QRhiBuffer::UsageFlags usage = mesh.storage ? (QRhiBuffer::VertexBuffer | QRhiBuffer::StorageBuffer)
                                                      : QRhiBuffer::UsageFlags(QRhiBuffer::VertexBuffer);
    RhiOwned<QRhiBuffer> vertices(rhi->newBuffer(QRhiBuffer::Immutable, usage, quint32(image->vertices.size())));
    vertices->setName(QByteArrayLiteral("srpss core mesh ") + mesh.name);
    RhiOwned<QRhiBuffer> instances;
    bool ok = vertices->create();
    g_buffersCreated.fetchAndAddRelaxed(1);
    if (ok && !image->instances.isEmpty()) {
        instances.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer,
                                       quint32(image->instances.size())));
        instances->setName(QByteArrayLiteral("srpss core mesh instances ") + mesh.name);
        ok = instances->create();
        g_buffersCreated.fetchAndAddRelaxed(1);
    }
    RhiOwned<QRhiBuffer> indices;             // ABI 82: a welded mesh's
    if (ok && !image->indices.isEmpty()) {
        indices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::IndexBuffer, quint32(image->indices.size())));
        indices->setName(QByteArrayLiteral("srpss core mesh indices ") + mesh.name);
        ok = indices->create();
        g_buffersCreated.fetchAndAddRelaxed(1);
    }
    if (!ok) {
        // Audit 4 L5: the mesh is lost, so the buffer it would replace goes too (find() no longer returns it and
        // nothing draws the old vertices under the new declaration); it waits for the owner to send it again.
        if (gpu.vertices || !gpu.name.isEmpty())
            releaseGpu(gpu);
        lost->append(QStringLiteral("%1 could not be created").arg(QString::fromLatin1(mesh.name)));
        return false;
    }
    // The bytes are implicitly shared with the batch (the QByteArray overload): no copy; the core's copy goes with the
    // image once the batch is done.
    uploadStaticBufferCounted(updates, vertices.get(), image->vertices);
    if (instances)
        uploadStaticBufferCounted(updates, instances.get(), image->instances);
    if (indices)
        uploadStaticBufferCounted(updates, indices.get(), image->indices);
    if (gpu.vertices)
        releaseGpu(gpu);                      // the one it replaces (this record draws the new one)
    gpu.name = mesh.name;
    gpu.generation = mesh.generation;
    gpu.vertexLayout = mesh.vertexLayout;
    gpu.instanceLayout = mesh.instanceLayout;
    gpu.vertexCount = mesh.vertexCount;
    gpu.instanceCount = mesh.instanceCount;
    gpu.storage = mesh.storage;
    gpu.vertices = std::move(vertices);
    gpu.instances = std::move(instances);
    gpu.indices = std::move(indices);
    gpu.ownVertices = mesh.ownVertices;
    gpu.bytes = qint64(image->vertices.size()) + qint64(image->instances.size()) + qint64(image->indices.size());
    countBuffer(g_meshes, g_meshBytes, gpu.bytes, 1);
    meshesCountUpload();
    m_uploaded = true;
    ++m_objects;
    return true;
}

bool ModeMeshes::ensureQuad(QRhi *rhi, QRhiResourceUpdateBatch *updates)
{
    Gpu &quad = m_meshes[kMaxModeMeshes];
    if (quad.vertices)
        return true;
    quad.vertices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, sizeof(kQuadVertices)));
    quad.vertices->setName(QByteArrayLiteral("srpss core mesh quad"));
    g_buffersCreated.fetchAndAddRelaxed(1);
    if (!quad.vertices->create()) {
        quad.vertices.reset();
        return false;
    }
    uploadStaticBufferCounted(updates, quad.vertices.get(), kQuadVertices);
    quad.name = kBuiltinQuadMesh;
    quad.generation = 1;
    quad.vertexLayout.stride = 2 * sizeof(float);
    quad.vertexLayout.attributes = { MeshAttribute { QByteArrayLiteral("aPosition"), 2, 0 } };
    quad.vertexCount = 4;
    quad.bytes = sizeof(kQuadVertices);
    countBuffer(g_meshes, g_meshBytes, quad.bytes, 1);
    ++m_objects;
    return true;
}

QJsonArray ModeMeshes::stateJson() const
{
    QJsonArray list;
    for (const Gpu &gpu : m_meshes) {
        if (!gpu.vertices)
            continue;
        list.append(QJsonObject { { QStringLiteral("name"), QString::fromLatin1(gpu.name) },
                                  { QStringLiteral("generation"), double(gpu.generation) },
                                  { QStringLiteral("vertex_count"), double(gpu.vertexCount) },
                                  { QStringLiteral("instance_count"), double(gpu.instanceCount) },
                                  { QStringLiteral("own_vertices"), double(gpu.ownVertices) },
                                  { QStringLiteral("bytes"), double(gpu.bytes) } });
    }
    return list;
}

// ------------------------------------------------------------------------------------------- ModeStreams

ModeStreams::~ModeStreams()
{
    release();
}

void ModeStreams::release()
{
    for (Stream *s : m_streams) {
        if (s->buffer)
            countBuffer(g_streams, g_streamBytes, qint64(s->buffer->size()), -1);
        delete s;
    }
    m_streams.clear();
    if (m_arena)
        countBuffer(g_arenas, g_arenaBytes, qint64(m_arena->size()), -1);
    m_arena.reset();
    if (m_batchCommands)
        countBuffer(g_streams, g_streamBytes, qint64(m_batchCommands->size()), -1);
    m_batchCommands.reset();
    m_arenaBytes = 0;
    m_schema.reset();                         // after the streams whose fields pointed into it
}

bool ModeStreams::builtFor(const RuntimeSchema *schema) const
{
    const RuntimeSchema *built = m_schema.data();
    if (built == schema)
        return true;
    if (!built || !schema)
        return false;
    return built->fingerprint() == schema->fingerprint(); // the same layout: the fields' offsets and counts hold
}

int ModeStreams::live() const
{
    int n = m_arena ? 1 : 0;
    n += m_batchCommands ? 1 : 0;
    for (const Stream *s : m_streams)
        n += s->buffer ? 1 : 0;
    return n;
}

const ModeStreams::Stream *ModeStreams::find(const QByteArray &name) const
{
    for (const Stream *s : m_streams) {
        if (s->decl.name == name)
            return s;
    }
    return nullptr;
}

bool ModeStreams::build(QRhi *rhi, const QList<StreamDeclaration> &streams,
                        const QSharedPointer<const RuntimeSchema> &bound, quint32 arenaBytes, quint32 indirectBatchBytes,
                        QString *error)
{
    release();
    ++m_generation;
    // Audit 4 H1: the streams' fields point into this schema, so they hold it (a rebind may free the drawn one).
    m_schema = bound;
    const fa::Schema *schema = bound ? &bound->schema() : nullptr;
    for (const StreamDeclaration &decl : streams) {
        const fa::Field *field = nullptr;
        for (quint32 i = 0; schema && i < schema->fieldCount; ++i) {
            if (decl.field == schema->fields[i].name)
                field = &schema->fields[i];
        }
        if (!field) {
            *error = QStringLiteral("stream '%1': the record has no field '%2'")
                         .arg(QString::fromLatin1(decl.name), QString::fromLatin1(decl.field));
            release();
            return false;
        }
        const fa::Field *usedField = nullptr;
        for (quint32 i = 0; schema && !decl.used.isEmpty() && i < schema->fieldCount; ++i) {
            if (decl.used == schema->fields[i].name)
                usedField = &schema->fields[i];
        }
        const QString usedFits = streamUsedFits(decl, *field, usedField); // the program's check refused it already
        if (!usedFits.isEmpty()) {
            *error = usedFits;
            release();
            return false;
        }
        const quint32 bytes = 4u * field->count;
        std::unique_ptr<Stream> s(new Stream);
        s->decl = decl;
        s->decl.capacity = bytes;
        s->field = field;
        s->usedField = usedField;
        switch (decl.kind) {
        case StreamKind::Instance:
            s->buffer.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::VertexBuffer, bytes));
            break;
        case StreamKind::Storage:
            s->buffer.reset(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::StorageBuffer, bytes));
            s->staging.resize(qsizetype(bytes));
            break;
        case StreamKind::Indirect:
            s->buffer.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::IndirectBuffer, bytes));
            break;
        }
        s->buffer->setName(QByteArrayLiteral("srpss core stream ") + decl.name);
        g_buffersCreated.fetchAndAddRelaxed(1);
        if (!s->buffer->create()) {
            *error = QStringLiteral("stream '%1' (%2 bytes) could not be created")
                         .arg(QString::fromLatin1(decl.name)).arg(bytes);
            release();
            return false;
        }
        countBuffer(g_streams, g_streamBytes, qint64(bytes), 1);
        m_streams.append(s.release());
    }
    if (arenaBytes > 0) {
        m_arena.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, arenaBytes));
        m_arena->setName(QByteArrayLiteral("srpss core block arena"));
        g_buffersCreated.fetchAndAddRelaxed(1);
        if (!m_arena->create()) {
            *error = QStringLiteral("the block arena (%1 bytes) could not be created").arg(arenaBytes);
            release();
            return false;
        }
        countBuffer(g_arenas, g_arenaBytes, qint64(arenaBytes), 1);
        m_arenaBytes = arenaBytes;
    }
    if (indirectBatchBytes > 0) {
        m_batchCommands.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::IndirectBuffer, indirectBatchBytes));
        m_batchCommands->setName(QByteArrayLiteral("srpss core batched draw commands"));
        g_buffersCreated.fetchAndAddRelaxed(1);
        if (!m_batchCommands->create()) {
            *error = QStringLiteral("a batched draw's commands (%1 bytes) could not be created").arg(indirectBatchBytes);
            release();
            return false;
        }
        countBuffer(g_streams, g_streamBytes, qint64(indirectBatchBytes), 1);
    }
    return true;
}

void ModeStreams::write(QRhi *rhi, QRhiResourceUpdateBatch *updates, const QByteArray &record)
{
    for (Stream *s : m_streams) {
        s->used = 0;                          // a stream not written this record draws nothing (audit 4 H2)
        if (recreateStreams() && s->decl.kind != StreamKind::Storage) {
            // The no-allocation proof's control: a stream made again at every record (the counts grow). Not a storage
            // stream: the pass's bindings name it (an instance or indirect stream is given per draw).
            const QRhiBuffer::Type type = s->buffer->type();
            const QRhiBuffer::UsageFlags usage = s->buffer->usage();
            const quint32 size = s->buffer->size();
            s->buffer.reset(rhi->newBuffer(type, usage, size));
            g_buffersCreated.fetchAndAddRelaxed(1);
            if (!s->buffer->create())
                continue;
        }
        quint32 bytes = s->decl.capacity;
        if (s->usedField) {
            // D15 point 4: the used elements only (the reader admitted the record under the at_most rule; bounded here
            // all the same).
            quint32 used = 0;
            if (quint64(s->usedField->offset) + 4u <= quint64(record.size()))
                std::memcpy(&used, record.constData() + s->usedField->offset, sizeof(used));
            bytes = quint32(qMin(quint64(4u) * quint64(used), quint64(s->decl.capacity)));
        }
        if (quint64(s->field->offset) + bytes > quint64(record.size()))
            continue;                         // the record is the schema's (checked at its accept): never reached
        s->used = bytes;
        if (bytes == 0)
            continue;                         // nothing used: nothing written (the draw's count reads none)
        const char *data = record.constData() + s->field->offset;
        if (s->decl.kind == StreamKind::Storage) {
            // The QByteArray overload (D15 point 4) over bytes kept across records: a view of the used bytes, so the
            // batch holds no copy and nothing is allocated (the staging is written again only at the next record, after
            // the batch ran in this record's frame).
            std::memcpy(s->staging.data(), data, bytes);
            uploadStaticBufferCounted(updates, s->buffer.get(), 0,
                                      QByteArray::fromRawData(s->staging.constData(), qsizetype(bytes)));
        } else {
            char *p = beginBufferWriteCounted(s->buffer.get(), bytes);
            if (p) {
                std::memcpy(p, data, bytes);
                if (s->decl.kind == StreamKind::Indirect) {
                    // Audit 4 M1: D15's firstInstance is always 0, for the record's commands too (both backends move the
                    // instance index by it): each command's fourth number written as 0 in the copy.
                    const quint32 zero = 0;
                    for (quint32 at = 12; at + 4 <= bytes; at += kIndirectCommandBytes)
                        std::memcpy(p + at, &zero, sizeof(zero));
                }
            }
            s->buffer->endFullDynamicBufferUpdateForCurrentFrame();
        }
        g_streamWrites.fetchAndAddRelaxed(1);
        g_streamBytesWritten.fetchAndAddRelaxed(bytes);
    }
}

void ModeStreams::writeArena(const QByteArray &bytes)
{
    if (!m_arena)
        return;
    const quint32 size = qMin(quint32(bytes.size()), m_arenaBytes);
    char *p = beginBufferWriteCounted(m_arena.get(), size);
    if (p)
        std::memcpy(p, bytes.constData(), size_t(size));
    m_arena->endFullDynamicBufferUpdateForCurrentFrame();
    g_arenaWrites.fetchAndAddRelaxed(1);
}

void ModeStreams::writeBatchCommands(const char *bytes, quint32 size)
{
    if (!m_batchCommands)
        return;
    const quint32 written = qMin(size, m_batchCommands->size());
    char *p = beginBufferWriteCounted(m_batchCommands.get(), written);
    if (p)
        std::memcpy(p, bytes, size_t(written));
    m_batchCommands->endFullDynamicBufferUpdateForCurrentFrame();
}

QJsonObject ModeStreams::stateJson() const
{
    QJsonArray list;
    for (const Stream *s : m_streams)
        list.append(s->decl.toJson());
    QJsonObject o;
    o.insert(QStringLiteral("streams"), list);
    o.insert(QStringLiteral("arena_bytes"), double(m_arenaBytes));
    o.insert(QStringLiteral("batch_command_bytes"), m_batchCommands ? double(m_batchCommands->size()) : 0.0);
    o.insert(QStringLiteral("generation"), double(m_generation));
    return o;
}

} // namespace srpss_core
