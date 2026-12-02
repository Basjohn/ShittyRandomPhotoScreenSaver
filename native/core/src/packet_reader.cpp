// The packet reader (N2.3): packet_reader.h has the contract.
#include "packet_reader.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonParseError>
#include <QtCore/QStringList>
#include <QtCore/QThread>

#include <cmath>
#include <cstddef>
#include <cstring>

#ifdef Q_OS_WIN
#include <intrin.h>

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

// MSVC also defines _M_X64 for ARM64EC, a weakly ordered target where a compiler barrier is not an acquire load: refused.
#if !defined(_M_X64) || defined(_M_ARM64EC)
#error "the packet reader's seqlock loads rely on x86-64 load ordering (the module's one target)"
#endif
#elif defined(Q_OS_LINUX)
#include <cerrno>
#include <fcntl.h>
#include <limits>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

// The Python writer's aligned publication stores share this x86-64 ordering contract.
#if !defined(__x86_64__) || defined(__ILP32__) || !(defined(__GNUC__) || defined(__clang__))
#error "the Linux packet reader's seqlock requires GCC/Clang on LP64 x86-64"
#endif
static_assert(__atomic_always_lock_free(sizeof(quint64), nullptr),
              "mapped frame sequences must be lock-free, without a libatomic fallback");
#else
#error "the packet reader supports Windows x64 and Linux amd64 only"
#endif

namespace srpss_core {

namespace fa = frame_abi;

namespace {

QAtomicInt g_readers { 0 };
QAtomicInt g_views { 0 };
QAtomicInteger<qint64> g_jsonBuildsOffGuiThread { 0 }; // stateJson off the GUI thread (L2)

static_assert(sizeof(SlotHead) == fa::kSlotPayloadOffset, "the slot head is the payload's offset long");
static_assert(offsetof(SlotHead, sequence) == fa::kSlotSequenceBegin, "slot head layout");
static_assert(offsetof(SlotHead, payloadBytes) == fa::kSlotPayloadBytes, "slot head layout");
static_assert(offsetof(SlotHead, payloadSchema) == fa::kSlotPayloadSchema, "slot head layout");
static_assert(offsetof(SlotHead, logicalTimestamp) == fa::kSlotLogicalTimestamp, "slot head layout");
static_assert(offsetof(SlotHead, sourceTimestamp) == fa::kSlotSourceTimestamp, "slot head layout");
static_assert(offsetof(SlotHead, flags) == fa::kSlotFlags, "slot head layout");
static_assert(offsetof(SlotHead, protectedEdgeMask) == fa::kSlotProtectedEdgeMask, "slot head layout");
static_assert(offsetof(SlotHead, runtimeGeneration) == fa::kSlotRuntimeGeneration, "slot head layout");
static_assert(offsetof(SlotHead, engineGeneration) == fa::kSlotEngineGeneration, "slot head layout");
static_assert(offsetof(SlotHead, activationId) == fa::kSlotActivationId, "slot head layout");
static_assert(offsetof(SlotHead, modeCode) == fa::kSlotModeCode, "slot head layout");
static_assert(offsetof(SlotHead, publishNs) == fa::kSlotPublishNs, "slot head layout");
static_assert(fa::kHeaderLatestSequence % alignof(quint64) == 0
                  && fa::kHeaderConsumedSequence % alignof(quint64) == 0
                  && fa::kSlotSequenceBegin % alignof(quint64) == 0,
              "mapped sequence words must be naturally aligned");

// A compiler barrier: no load or store is moved across it. On x86-64 the hardware never reorders a load with an earlier
// load, nor a store with an earlier store, so with it an aligned load is an acquire load and an aligned store a release
// store (packet_abi.py's ordering: "the P3 C reader acquire-loads latest_sequence and sequence_end, copies, then loads
// sequence_begin after a load fence"). Compiler primitives keep <atomic> and libatomic out of the module.
inline void barrier()
{
#ifdef Q_OS_WIN
    _ReadWriteBarrier();
#else
    __asm__ __volatile__("" ::: "memory");
#endif
}

inline quint64 loadAcquire64(const uchar *p)
{
#ifdef Q_OS_WIN
    const quint64 value = static_cast<quint64>(__iso_volatile_load64(reinterpret_cast<const volatile __int64 *>(p)));
    barrier();
    return value;
#else
    return __atomic_load_n(reinterpret_cast<const quint64 *>(p), __ATOMIC_ACQUIRE);
#endif
}

inline void storeRelease64(uchar *p, quint64 value)
{
#ifdef Q_OS_WIN
    barrier();
    __iso_volatile_store64(reinterpret_cast<volatile __int64 *>(p), static_cast<__int64>(value));
#else
    __atomic_store_n(reinterpret_cast<quint64 *>(p), value, __ATOMIC_RELEASE);
#endif
}

inline quint32 read32(const uchar *p)
{
    quint32 value;
    std::memcpy(&value, p, sizeof value);
    return value;
}

inline quint16 read16(const uchar *p)
{
    quint16 value;
    std::memcpy(&value, p, sizeof value);
    return value;
}

bool compiledMode(quint32 code)
{
    for (const fa::ModeCode &mode : fa::kModeCodes) {
        if (mode.code == code)
            return true;
    }
    return false;
}

// native_schema.parse_native_schema_id: (mode code, version) of a well-formed native id.
bool parseNative(quint32 schema, quint32 *mode, quint32 *version)
{
    if ((schema & ~0x00FF01FFu) || !(schema & fa::kNativeBase))
        return false;
    *mode = schema & 0xFFu;
    *version = (schema >> 16) & 0xFFu;
    return *mode != 0 && *version != 0;
}

QString hexText(quint32 value)
{
    return QStringLiteral("0x%1").arg(value, 0, 16);
}

} // namespace

const char *readResultName(ReadResult result)
{
    switch (result) {
    case ReadResult::Nothing: return "nothing";
    case ReadResult::Accepted: return "accepted";
    case ReadResult::Torn: return "torn";
    case ReadResult::Stale: return "stale";
    case ReadResult::Foreign: return "foreign";
    case ReadResult::Refused: return "refused";
    case ReadResult::Failed: return "failed";
    case ReadResult::Retiring: return "retiring";
    case ReadResult::Retired: return "retired";
    }
    return "unknown";
}

// ------------------------------------------------------------------------------------------------ the config

bool PacketReaderConfig::fromJson(const QByteArray &json, PacketReaderConfig *out, QString *error)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parse);
    if (!document.isObject()) {
        *error = QStringLiteral("the packet reader's configuration is a JSON object");
        return false;
    }
    const QJsonObject o = document.object();
    const QStringList known = { QStringLiteral("expect"), QStringLiteral("controls") };
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!known.contains(it.key())) {
            *error = QStringLiteral("unknown packet reader option '%1' (%2)").arg(it.key(),
                                                                                   known.join(QStringLiteral(", ")));
            return false;
        }
    }
    PacketReaderConfig c;
    const QJsonValue expect = o.value(QStringLiteral("expect"));
    if (!expect.isUndefined() && !expect.isNull()) {
        if (!expect.isObject()) {
            *error = QStringLiteral("'expect' is an object of runtime_generation, engine_generation, activation_id and "
                                    "mode_code (u32 as stored)");
            return false;
        }
        const QJsonObject e = expect.toObject();
        const char *names[] = { "runtime_generation", "engine_generation", "activation_id", "mode_code" };
        quint32 *targets[] = { &c.runtimeGeneration, &c.engineGeneration, &c.activationId, &c.modeCode };
        if (e.size() != 4) {
            *error = QStringLiteral("'expect' names exactly runtime_generation, engine_generation, activation_id and "
                                    "mode_code");
            return false;
        }
        for (int i = 0; i < 4; ++i) {
            const QJsonValue value = e.value(QLatin1String(names[i]));
            const double number = value.toDouble(-1.0);
            if (!value.isDouble() || number < 0.0 || number > 4294967295.0 || number != std::floor(number)) {
                *error = QStringLiteral("'expect'.%1 is a u32").arg(QLatin1String(names[i]));
                return false;
            }
            *targets[i] = quint32(number);
        }
        c.expectIdentity = true;
    }
    const QJsonValue controls = o.value(QStringLiteral("controls"));
    if (!controls.isUndefined() && !controls.isNull()) {
        if (!controls.isArray()) {
            *error = QStringLiteral("'controls' is a list of negative-control names");
            return false;
        }
        for (const QJsonValue &value : controls.toArray()) {
            const QString name = value.toString();
            if (name == QLatin1String("skip_head_check"))
                c.skipHeadCheck = true;
            else if (name == QLatin1String("skip_head_seqlock"))
                c.skipHeadSeqlock = true;
            else if (name == QLatin1String("skip_copy_reread"))
                c.skipCopyReread = true;
            else if (name == QLatin1String("copy_while_retiring"))
                c.copyWhileRetiring = true;
            else if (name == QLatin1String("accept_unordered"))
                c.acceptUnordered = true;
            else if (name == QLatin1String("acknowledge_refused"))
                c.acknowledgeRefused = true;
            else if (name == QLatin1String("head_resets_watermark"))
                c.headResetsWatermark = true;
            else if (name == QLatin1String("skip_identity"))
                c.skipIdentity = true;
            else if (name == QLatin1String("pause_in_copy"))
                c.pauseInCopy = true;
            else if (name == QLatin1String("accept_after_retire"))
                c.acceptAfterRetire = true;
            else {
                *error = QStringLiteral("unknown packet reader control '%1'").arg(name);
                return false;
            }
        }
    }
    *out = c;
    return true;
}

QJsonObject PacketReaderConfig::toJson() const
{
    QJsonObject o;
    if (expectIdentity) {
        QJsonObject e;
        e.insert(QStringLiteral("runtime_generation"), double(runtimeGeneration));
        e.insert(QStringLiteral("engine_generation"), double(engineGeneration));
        e.insert(QStringLiteral("activation_id"), double(activationId));
        e.insert(QStringLiteral("mode_code"), double(modeCode));
        o.insert(QStringLiteral("expect"), e);
    } else {
        o.insert(QStringLiteral("expect"), QJsonValue());
    }
    QJsonArray controls;
    if (skipHeadCheck)
        controls.append(QStringLiteral("skip_head_check"));
    if (skipHeadSeqlock)
        controls.append(QStringLiteral("skip_head_seqlock"));
    if (skipCopyReread)
        controls.append(QStringLiteral("skip_copy_reread"));
    if (copyWhileRetiring)
        controls.append(QStringLiteral("copy_while_retiring"));
    if (acceptUnordered)
        controls.append(QStringLiteral("accept_unordered"));
    if (acknowledgeRefused)
        controls.append(QStringLiteral("acknowledge_refused"));
    if (headResetsWatermark)
        controls.append(QStringLiteral("head_resets_watermark"));
    if (skipIdentity)
        controls.append(QStringLiteral("skip_identity"));
    if (pauseInCopy)
        controls.append(QStringLiteral("pause_in_copy"));
    if (acceptAfterRetire)
        controls.append(QStringLiteral("accept_after_retire"));
    o.insert(QStringLiteral("controls"), controls);
    o.insert(QStringLiteral("runtime_schema"),
             runtimeSchema ? QJsonValue(double(runtimeSchema->schema().schemaId)) : QJsonValue());
    return o;
}

// ------------------------------------------------------------------------------------------------ the reader

PacketReader::PacketReader(const QString &name, const PacketReaderConfig &config)
    : m_name(name), m_config(config)
{
    g_readers.ref();
}

PacketReader::~PacketReader()
{
    if (m_ownPin) {
        m_ownPin = false;
        unpin();
    }
    unmap(); // a read still in progress cannot exist here: the Python face destroys a reader only from its own thread
    g_readers.deref();
}

const fa::Schema *PacketReader::schema(quint32 schemaId)
{
    for (const fa::Schema &schema : fa::kSchemas) {
        if (schema.schemaId == schemaId)
            return &schema;
    }
    return nullptr;
}

const fa::Schema *PacketReader::admittedSchema(quint32 schemaId) const
{
    if (m_config.runtimeSchema && m_config.runtimeSchema->schema().schemaId == schemaId)
        return &m_config.runtimeSchema->schema();
    return schema(schemaId);
}

bool PacketReader::knownMode(quint32 code) const
{
    return compiledMode(code) || (m_config.runtimeSchema && m_config.runtimeSchema->schema().modeCode == code);
}

PacketReader *PacketReader::open(const QString &name, const PacketReaderConfig &config, QString *error)
{
    const QLatin1String prefix(fa::kMappingPrefix);
    if (!name.startsWith(prefix) || name.size() > 240) {
        *error = QStringLiteral("'%1' is not a frame mapping's name (they start with %2)").arg(name, prefix);
        return nullptr;
    }
    auto *reader = new PacketReader(name, config);
#ifdef Q_OS_WIN
    HANDLE mapping = OpenFileMappingW(FILE_MAP_READ | FILE_MAP_WRITE, FALSE, reinterpret_cast<LPCWSTR>(name.utf16()));
    if (!mapping) {
        // D1 rule 1: a name that no longer opens is a retired stream, never an error loop.
        const DWORD code = GetLastError();
        reader->m_openError = QStringLiteral("the mapping %1 does not open (Windows error %2): the stream is retired")
                                  .arg(name)
                                  .arg(qulonglong(code));
        reader->m_state.storeRelease(Retired);
        reader->m_unmapped.storeRelease(1);
        return reader;
    }
    void *view = MapViewOfFile(mapping, FILE_MAP_READ | FILE_MAP_WRITE, 0, 0, 0);
    const DWORD mapCode = view ? 0 : GetLastError();
    CloseHandle(mapping); // the view keeps the section alive (D1 rule 1)
    if (!view) {
        *error = QStringLiteral("the mapping %1 opened but could not be mapped (Windows error %2)")
                     .arg(name)
                     .arg(qulonglong(mapCode));
        reader->m_unmapped.storeRelease(1);
        delete reader;
        return nullptr;
    }
    MEMORY_BASIC_INFORMATION info;
    std::memset(&info, 0, sizeof info);
    VirtualQuery(view, &info, sizeof info);
    reader->m_base = static_cast<uchar *>(view);
    reader->m_viewBytes = quint64(info.RegionSize);
#else
    // Python exposes the public name without POSIX's leading slash. The reader owns only this RW view;
    // consumed_sequence is written through it, while the main process remains the sole unlink owner.
    const QByteArray path = QByteArrayLiteral("/") + name.toUtf8();
    const int fd = shm_open(path.constData(), O_RDWR | O_CLOEXEC, 0);
    if (fd < 0) {
        const int code = errno;
        if (code != ENOENT) {
            *error = QStringLiteral("the mapping %1 could not be opened (POSIX error %2)").arg(name).arg(code);
            reader->m_unmapped.storeRelease(1);
            delete reader;
            return nullptr;
        }
        reader->m_openError = QStringLiteral("the mapping %1 does not open (POSIX error %2): the stream is retired")
                                  .arg(name).arg(code);
        reader->m_state.storeRelease(Retired);
        reader->m_unmapped.storeRelease(1);
        return reader;
    }
    struct stat info = {};
    if (fstat(fd, &info) != 0) {
        const int code = errno;
        ::close(fd);
        *error = QStringLiteral("the mapping %1 opened but its size could not be read (POSIX error %2)")
                     .arg(name).arg(code);
        reader->m_unmapped.storeRelease(1);
        delete reader;
        return nullptr;
    }
    if (info.st_size <= 0 || quint64(info.st_size) > quint64(std::numeric_limits<size_t>::max())) {
        ::close(fd);
        *error = QStringLiteral("the mapping %1 opened but has an invalid size %2")
                     .arg(name).arg(qlonglong(info.st_size));
        reader->m_unmapped.storeRelease(1);
        delete reader;
        return nullptr;
    }
    void *view = mmap(nullptr, size_t(info.st_size), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    const int mapCode = view == MAP_FAILED ? errno : 0;
    ::close(fd); // the view survives fd close and the owner's unlink, until the last reader pin goes.
    if (view == MAP_FAILED) {
        *error = QStringLiteral("the mapping %1 opened but could not be mapped (POSIX error %2)")
                     .arg(name).arg(mapCode);
        reader->m_unmapped.storeRelease(1);
        delete reader;
        return nullptr;
    }
    reader->m_base = static_cast<uchar *>(view);
    reader->m_viewBytes = quint64(info.st_size);
#endif
    g_views.ref();
    reader->m_pins.storeRelease(1);
    reader->m_ownPin = true;
    QString problem;
    if (!reader->validate(&problem)) {
        *error = problem;
        delete reader;
        return nullptr;
    }
    reader->m_staging.reserve(qsizetype(reader->m_capacity));
    reader->m_frame.reserve(qsizetype(reader->m_capacity));
    return reader;
}

// packet_abi.py's _validate.
bool PacketReader::validate(QString *problem)
{
    if (m_viewBytes < fa::kHeaderBytes) {
        *problem = QStringLiteral("mapping is smaller than the frame header");
        return false;
    }
    if (std::memcmp(m_base + fa::kHeaderMagic, fa::kMagic, 4) != 0) {
        *problem = QStringLiteral("not a visualizer frame mapping");
        return false;
    }
    const quint16 version = read16(m_base + fa::kHeaderAbiVersion);
    const quint16 headerBytes = read16(m_base + fa::kHeaderHeaderBytes);
    const quint32 slotCount = read32(m_base + fa::kHeaderSlotCount);
    if (version != fa::kAbiVersion || headerBytes != fa::kHeaderBytes || slotCount != fa::kSlotCount) {
        *problem = QStringLiteral("frame ABI %1 (header %2, %3 slots) is not this build's %4")
                       .arg(version)
                       .arg(headerBytes)
                       .arg(slotCount)
                       .arg(fa::kAbiVersion);
        return false;
    }
    const quint32 slotBytes = read32(m_base + fa::kHeaderSlotBytes);
    if (slotBytes < fa::kSlotOverhead + 16 || slotBytes % 16) {
        *problem = QStringLiteral("slot_bytes must be a multiple of 16 with room for a payload");
        return false;
    }
    if (m_viewBytes < quint64(fa::kHeaderBytes) + quint64(fa::kSlotCount) * slotBytes) {
        *problem = QStringLiteral("mapping is smaller than its declared slots");
        return false;
    }
    m_slotBytes = slotBytes;
    m_capacity = slotBytes - fa::kSlotOverhead;
    for (int i = 0; i < 3; ++i)
        m_headerIdentity[i] = read32(m_base + fa::kHeaderRuntimeGeneration + 4 * i);
    m_headerIdentity[3] = read32(m_base + fa::kHeaderModeCode);
    return true;
}

bool PacketReader::pin()
{
    for (;;) {
        const int pins = m_pins.loadAcquire();
        if (pins <= 0)
            return false;
        if (m_pins.testAndSetAcquire(pins, pins + 1))
            return true;
    }
}

void PacketReader::unpin()
{
    if (!m_pins.deref()) // the last pin: nobody reads the view any more
        unmap();
}

void PacketReader::unmap()
{
    if (m_base && m_unmapped.testAndSetOrdered(0, 1)) {
#ifdef Q_OS_WIN
        UnmapViewOfFile(m_base);
#else
        munmap(m_base, size_t(m_viewBytes));
#endif
        g_views.deref();
    }
}

void PacketReader::retire()
{
    m_state.testAndSetOrdered(Open, Retiring);
}

void PacketReader::release()
{
    if (m_state.fetchAndStoreOrdered(Retired) == Retired)
        return;
    m_hasFrame = false;
    m_frameSchema = nullptr;
    m_staging = QByteArray();
    m_frame = QByteArray();
    if (m_ownPin) {
        m_ownPin = false;
        unpin();
    }
}

void PacketReader::dropRetainedFrame()
{
    m_dropRequested.storeRelease(1);
}

bool PacketReader::waitPaused(int timeoutMs)
{
    return m_paused.tryAcquire(1, timeoutMs);
}

void PacketReader::resume()
{
    m_resume.release();
}

void PacketReader::applyDrop()
{
    if (!m_dropRequested.fetchAndStoreAcquire(0))
        return;
    // The accepted watermark already covers the dropped frame (a retained frame is the last accepted one), so the drop
    // keeps no watermark of its own (audit 14 Nov, low 2): nothing at or below m_accepted is accepted again.
    m_hasFrame = false;
    m_frameSchema = nullptr;
    ++m_dropsApplied;
}

int PacketReader::wholeSlot(quint64 latest, SlotHead *head, bool *ambiguous, bool strict) const
{
    *ambiguous = false;
    int found = -1;
    for (quint32 slot = 0; slot < fa::kSlotCount; ++slot) {
        const uchar *base = m_base + fa::kHeaderBytes + quint64(slot) * m_slotBytes;
        if (loadAcquire64(base + fa::kSlotSequenceBegin) != latest)
            continue;
        if (found >= 0) {
            *ambiguous = true; // two slots claim one sequence: no correct writer does that
            return -1;
        }
        found = int(slot);
    }
    if (found < 0)
        return -1;
    const uchar *base = m_base + fa::kHeaderBytes + quint64(found) * m_slotBytes;
    // Seqlock read order: sequence_end (stored last) first, then the head, then sequence_begin (stored first) again.
    const quint64 end = loadAcquire64(base + m_slotBytes - 8);
    if (strict && end != latest)
        return -1;
    std::memcpy(head, base, sizeof(SlotHead));
    barrier();
    const quint64 begin = loadAcquire64(base + fa::kSlotSequenceBegin);
    if (strict && (head->sequence != latest || begin != latest))
        return -1;
    return found;
}

bool PacketReader::admit(const SlotHead &head, QString *cause, QString *reason) const
{
    // native_schema.admit_slot_head(accept="native"), check for check.
    const quint32 schemaId = head.payloadSchema;
    const quint32 mode = head.modeCode;
    if (mode && !knownMode(mode)) {
        *cause = QStringLiteral("mode");
        *reason = QStringLiteral("unknown mode code %1 in the slot head").arg(mode);
        return false;
    }
    if (schemaId == fa::kCodecSchema) {
        *cause = QStringLiteral("schema");
        *reason = QStringLiteral("a tagged-codec payload on a native stream");
        return false;
    }
    quint32 schemaMode = 0;
    quint32 version = 0;
    if (!parseNative(schemaId, &schemaMode, &version)) {
        *cause = QStringLiteral("schema");
        *reason = QStringLiteral("unknown payload schema %1").arg(hexText(schemaId));
        return false;
    }
    if (!knownMode(schemaMode)) {
        *cause = QStringLiteral("mode");
        *reason = QStringLiteral("schema %1 names unknown mode code %2").arg(hexText(schemaId)).arg(schemaMode);
        return false;
    }
    if (schemaMode != mode) {
        *cause = QStringLiteral("mode");
        *reason = QStringLiteral("schema %1 is for mode code %2, the slot's is %3").arg(hexText(schemaId)).arg(schemaMode).arg(mode);
        return false;
    }
    const fa::Schema *found = admittedSchema(schemaId);
    if (!found) {
        quint32 newest = 0;
        for (const fa::Schema &known : fa::kSchemas) {
            if (known.modeCode == schemaMode)
                newest = qMax(newest, known.version);
        }
        if (m_config.runtimeSchema && m_config.runtimeSchema->schema().modeCode == schemaMode)
            newest = qMax(newest, m_config.runtimeSchema->schema().version);
        if (!newest) {
            *cause = QStringLiteral("schema");
            *reason = QStringLiteral("mode code %1 has no native schema in this build").arg(schemaMode);
        } else {
            *cause = QStringLiteral("version");
            *reason = QStringLiteral("schema %1: version %2 is %3 this build's newest %4")
                          .arg(hexText(schemaId))
                          .arg(version)
                          .arg(version > newest ? QStringLiteral("newer than") : QStringLiteral("not one of"))
                          .arg(newest);
        }
        return false;
    }
    if (head.payloadBytes != found->recordBytes) {
        *cause = QStringLiteral("size");
        *reason = QStringLiteral("schema %1: a %2-byte payload disagrees with its %3-byte layout")
                      .arg(hexText(schemaId))
                      .arg(head.payloadBytes)
                      .arg(found->recordBytes);
        return false;
    }
    if (found->recordBytes > m_capacity) {
        *cause = QStringLiteral("size");
        *reason = QStringLiteral("schema %1: its %2-byte record does not fit the %3-byte slot")
                      .arg(hexText(schemaId))
                      .arg(found->recordBytes)
                      .arg(m_capacity);
        return false;
    }
    return true;
}

bool PacketReader::checkRecord(const fa::Schema *schema, const QByteArray &record, QString *cause,
                               QString *reason) const
{
    // spectrum_native_schema.decode: native_schema.validate_record_head, then the record's own range rules in order.
    if (quint32(record.size()) != schema->recordBytes) {
        *cause = QStringLiteral("size");
        *reason = QStringLiteral("a %1-byte payload is not the %2-byte record of schema %3")
                      .arg(record.size())
                      .arg(schema->recordBytes)
                      .arg(hexText(schema->schemaId));
        return false;
    }
    const uchar *data = reinterpret_cast<const uchar *>(record.constData());
    const quint32 head = read32(data);
    const quint32 size = read32(data + 4);
    if (head != schema->schemaId || size != schema->recordBytes) {
        *cause = QStringLiteral("schema");
        *reason = QStringLiteral("the record names schema %1 (%2 bytes), not %3 (%4 bytes)")
                      .arg(hexText(head))
                      .arg(size)
                      .arg(hexText(schema->schemaId))
                      .arg(schema->recordBytes);
        return false;
    }
    for (quint32 i = 0; i < schema->checkCount; ++i) {
        const fa::Field &field = schema->fields[schema->checkOrder[i]];
        const quint32 value = read32(data + field.offset);
        bool bad = false;
        switch (field.check) {
        case fa::FieldCheck::AtMost:
            bad = value > field.limit;
            break;
        case fa::FieldCheck::Boolean:
            bad = value > 1;
            break;
        case fa::FieldCheck::Enum:
            bad = value != fa::kEnumOutside && value >= field.limit;
            break;
        case fa::FieldCheck::None:
            break;
        }
        if (bad) {
            *cause = QStringLiteral("record");
            *reason = QStringLiteral("%1 is %2, outside its rule").arg(QLatin1String(field.name)).arg(value);
            return false;
        }
    }
    return true;
}

ReadResult PacketReader::refuse(quint64 sequence, const QString &cause, const QString &reason)
{
    ++m_refused;
    if (!m_failed) {
        m_failed = true;
        m_refusalCause = cause;
        m_refusalReason = reason;
        m_refusalSequence = sequence;
    }
    if (m_config.acknowledgeRefused) { // the negative control only: a refused slot is never acknowledged
        storeRelease64(m_base + fa::kHeaderConsumedSequence, sequence);
        ++m_acknowledged;
        m_acknowledgedSequence = sequence;
    }
    return ReadResult::Refused;
}

ReadResult PacketReader::read()
{
    ++m_reads;
    const int state = m_state.loadAcquire();
    if (state == Retired)
        return ReadResult::Retired;
    if (state == Retiring && !m_config.copyWhileRetiring) {
        ++m_readsWhileRetiring;
        return ReadResult::Retiring;
    }
    applyDrop();
    if (m_failed)
        return ReadResult::Failed;
    if (!pin())
        return ReadResult::Retired;
    struct Guard
    {
        PacketReader *self;
        ~Guard() { self->unpin(); }
    } guard { this };

    const quint64 latest = loadAcquire64(m_base + fa::kHeaderLatestSequence);
    if (m_config.acceptUnordered) {
        if (latest == m_accepted || latest == 0)
            return ReadResult::Nothing;
    } else if (latest <= m_accepted) { // the accepted watermark (a dropped frame is at or below it)
        if (latest < m_accepted) {
            if (latest != m_lastStale) {
                ++m_stale;
                m_lastStale = latest;
            }
            return ReadResult::Stale;
        }
        return ReadResult::Nothing;
    }
    const bool strict = !m_config.skipHeadSeqlock; // the head's seqlock: the odd latest, the end, the head's begin
    if (strict && (latest % 2)) {
        ++m_torn;
        return ReadResult::Torn;
    }
    SlotHead head;
    bool ambiguous = false;
    const int slot = wholeSlot(latest, &head, &ambiguous, strict);
    if (slot < 0) {
        if (ambiguous)
            ++m_ambiguous;
        ++m_torn;
        return ReadResult::Torn;
    }
    // Identity first (lead, 14 Nov): a slot of another stream is foreign whatever its schema says, so a stale slot never
    // fails this stream; only this stream's own slots are admitted by their head.
    if (m_config.expectIdentity && !m_config.skipIdentity
        && (head.runtimeGeneration != m_config.runtimeGeneration || head.engineGeneration != m_config.engineGeneration
            || head.activationId != m_config.activationId || head.modeCode != m_config.modeCode)) {
        if (latest != m_lastForeign) {
            ++m_foreign;
            m_lastForeign = latest;
        }
        return ReadResult::Foreign;
    }
    const fa::Schema *found = nullptr;
    QString cause;
    QString reason;
    if (!m_config.skipHeadCheck) {
        // The head alone, whole under its seqlock, decides admission before any payload byte is copied.
        if (!admit(head, &cause, &reason))
            return refuse(latest, cause, reason);
        found = admittedSchema(head.payloadSchema);
    }
    if (m_state.loadAcquire() != Open && !m_config.copyWhileRetiring) { // D1: no copy starts once the stream is retiring
        ++m_readsWhileRetiring;
        return ReadResult::Retiring;
    }
    const uchar *base = m_base + fa::kHeaderBytes + quint64(slot) * m_slotBytes;
    const quint32 size = qMin(head.payloadBytes, m_capacity);
    m_staging.resize(qsizetype(size));
    m_copiesStarted.ref();
    if (m_config.pauseInCopy) {
        // The D1 hook (harness only): paused inside the copy, its view pinned, until another thread resumes it (after
        // closing and unlinking the mapping, or retiring the stream).
        m_pauses.ref();
        m_paused.release();
        m_resume.acquire();
    }
    std::memcpy(m_staging.data(), base + fa::kSlotPayloadOffset, size);
    barrier();
    const quint64 begin = loadAcquire64(base + fa::kSlotSequenceBegin);
    m_copiesFinished.ref();
    // The re-read after the copy (its own control, skip_copy_reread: the guard the in-place race depends on).
    if ((!m_config.skipCopyReread && begin != latest) || (strict && head.payloadBytes > m_capacity)) {
        ++m_torn; // a write began during the copy: the previous frame stays
        return ReadResult::Torn;
    }
    if (m_state.loadAcquire() != Open && !m_config.acceptAfterRetire) {
        // D1: the stream began retiring during the copy; the copy completed against the pinned view, and nothing of it
        // is presented or acknowledged.
        ++m_readsWhileRetiring;
        ++m_copiesDiscarded;
        return ReadResult::Retiring;
    }
    if (found && !checkRecord(found, m_staging, &cause, &reason))
        return refuse(latest, cause, reason);

    // The accept edge (D2): the frame is retained with its protected-edge mask, then acknowledged.
    m_accepted = latest;
    m_staging.swap(m_frame);
    m_frameHead = head;
    m_frameSchema = found;
    m_hasFrame = true;
    ++m_acceptedCount;
    m_lastAccepted.storeRelease(latest);
    storeRelease64(m_base + fa::kHeaderConsumedSequence, latest);
    ++m_acknowledged;
    m_acknowledgedSequence = latest;
    return ReadResult::Accepted;
}

bool PacketReader::readHead(SlotHead *out)
{
    if (m_state.loadAcquire() == Retired || !pin())
        return false;
    struct Guard
    {
        PacketReader *self;
        ~Guard() { self->unpin(); }
    } guard { this };
    m_headReads.ref();
    if (m_config.headResetsWatermark) { // the negative control only (consumer state from the caller's thread)
        m_accepted = 0;
    }
    const quint64 latest = loadAcquire64(m_base + fa::kHeaderLatestSequence);
    if (latest == 0 || (latest % 2))
        return false;
    bool ambiguous = false;
    return wholeSlot(latest, out, &ambiguous, true) >= 0;
}

bool PacketReader::retained(SlotHead *head, const QByteArray **record) const
{
    if (!m_hasFrame)
        return false;
    *head = m_frameHead;
    *record = &m_frame;
    return true;
}

QJsonObject PacketReader::stateJson() const
{
    return stateJson(snapshot());
}

PacketReaderSnapshot PacketReader::snapshot() const
{
    PacketReaderSnapshot s;
    s.mapped = m_unmapped.loadAcquire() == 0 && m_base != nullptr;
    s.reads = m_reads;
    s.acceptedCount = m_acceptedCount;
    s.accepted = m_accepted;
    s.acknowledged = m_acknowledged;
    s.acknowledgedSequence = m_acknowledgedSequence;
    s.torn = m_torn;
    s.ambiguous = m_ambiguous;
    s.stale = m_stale;
    s.foreign = m_foreign;
    s.refused = m_refused;
    s.failed = m_failed;
    if (m_failed) {
        s.refusalCause = m_refusalCause;
        s.refusalReason = m_refusalReason;
        s.refusalSequence = m_refusalSequence;
    }
    s.retained = m_hasFrame;
    s.retainedSequence = m_hasFrame ? m_frameHead.sequence : 0;
    s.dropsApplied = m_dropsApplied;
    s.readsWhileRetiring = m_readsWhileRetiring;
    s.copiesDiscarded = m_copiesDiscarded;
    return s;
}

QJsonObject PacketReader::stateJson(const PacketReaderSnapshot &s) const
{
    QCoreApplication *app = QCoreApplication::instance();
    if (!app || QThread::currentThread() != app->thread())
        g_jsonBuildsOffGuiThread.fetchAndAddRelaxed(1);
    static const char *states[] = { "open", "retiring", "retired" };
    QJsonObject o;
    // Fixed at open (any thread may read them while the reader lives).
    o.insert(QStringLiteral("mapping"), m_name);
    o.insert(QStringLiteral("open_error"), m_openError.isEmpty() ? QJsonValue() : QJsonValue(m_openError));
    o.insert(QStringLiteral("config"), m_config.toJson());
    o.insert(QStringLiteral("slot_bytes"), double(m_slotBytes));
    o.insert(QStringLiteral("capacity"), double(m_capacity));
    QJsonArray identity;
    for (quint32 value : m_headerIdentity)
        identity.append(double(value));
    o.insert(QStringLiteral("header_identity"), identity);
    // Atomic.
    o.insert(QStringLiteral("state"), QLatin1String(states[qBound(0, m_state.loadAcquire(), 2)]));
    o.insert(QStringLiteral("head_reads"), double(m_headReads.loadAcquire()));
    // D1's per-stream liveness block.
    o.insert(QStringLiteral("copies_started"), double(m_copiesStarted.loadAcquire()));
    o.insert(QStringLiteral("copies_finished"), double(m_copiesFinished.loadAcquire()));
    o.insert(QStringLiteral("last_accepted_sequence"), double(m_lastAccepted.loadAcquire()));
    o.insert(QStringLiteral("pauses"), double(m_pauses.loadAcquire()));
    // The consumer's, from its snapshot.
    o.insert(QStringLiteral("mapped"), s.mapped);
    o.insert(QStringLiteral("reads"), double(s.reads));
    o.insert(QStringLiteral("accepted"), double(s.acceptedCount));
    o.insert(QStringLiteral("accepted_sequence"), double(s.accepted));
    o.insert(QStringLiteral("acknowledged"), double(s.acknowledged));
    o.insert(QStringLiteral("acknowledged_sequence"), double(s.acknowledgedSequence));
    o.insert(QStringLiteral("torn_reads"), double(s.torn));
    o.insert(QStringLiteral("ambiguous_slots"), double(s.ambiguous));
    o.insert(QStringLiteral("stale_reads"), double(s.stale));
    o.insert(QStringLiteral("foreign_reads"), double(s.foreign));
    o.insert(QStringLiteral("refused"), double(s.refused));
    o.insert(QStringLiteral("failed"), s.failed);
    if (s.failed) {
        QJsonObject refusal;
        refusal.insert(QStringLiteral("cause"), s.refusalCause);
        refusal.insert(QStringLiteral("reason"), s.refusalReason);
        refusal.insert(QStringLiteral("sequence"), double(s.refusalSequence));
        o.insert(QStringLiteral("refusal"), refusal);
    } else {
        o.insert(QStringLiteral("refusal"), QJsonValue());
    }
    o.insert(QStringLiteral("retained"), s.retained);
    o.insert(QStringLiteral("retained_sequence"), double(s.retainedSequence));
    o.insert(QStringLiteral("drops_applied"), double(s.dropsApplied));
    o.insert(QStringLiteral("reads_while_retiring"), double(s.readsWhileRetiring));
    o.insert(QStringLiteral("copies_discarded"), double(s.copiesDiscarded));
    return o;
}

qint64 PacketReader::jsonBuildsOffGuiThread()
{
    return g_jsonBuildsOffGuiThread.loadRelaxed();
}

QJsonObject PacketReader::liveJson()
{
    QJsonObject o;
    o.insert(QStringLiteral("readers"), g_readers.loadAcquire());
    o.insert(QStringLiteral("views"), g_views.loadAcquire());
    o.insert(QStringLiteral("state_json_off_gui_thread"), double(g_jsonBuildsOffGuiThread.loadRelaxed()));
    return o;
}

} // namespace srpss_core
