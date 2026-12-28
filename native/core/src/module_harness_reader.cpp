// The packet reader by itself, for the checks and tools that read a Visualizer's stream beside the core
// (rendering/native/packet_reader.py; module_harness.h). A drawn item reads its stream through stream_source.h.
#include "module_harness.h"
#include "module_shared.h"

#include "frame_abi_generated.h"

#include <QtCore/QMutex>

#include <cstring>

using namespace srpss_module;

namespace {

// A reader behind a handle is owned by its references: the handle's own and one per read in progress (a read with the
// pause_in_copy hook runs with the GIL released, so another Python thread may close the handle meanwhile). A close only
// retires the reader and drops the handle's reference; whoever drops the last one (the reading thread, when a read was
// in progress) releases and deletes it there, so a close never unmaps a view a read is copying (audit, 14 Nov:
// fix-soon 3; the render-thread retire job is the bound stream's form of the same rule, spectrum.h).
struct ReaderEntry
{
    srpss_core::PacketReader *reader = nullptr;
    qint64 handle = 0;
    QAtomicInt refs { 1 };
};

struct Readers
{
    qint64 next = 1;
    QHash<qint64, ReaderEntry *> live;     // the handles Python holds (the GIL guards them)
    QMutex closingMutex;                   // guards `closing` (the last reference may drop without the GIL)
    QHash<qint64, ReaderEntry *> closing;  // closed while a read held them: reachable only for the hook's resume
};

Readers &readers()
{
    static Readers &r = *new Readers;
    return r;
}

ReaderEntry *entryOf(long long handle)
{
    ReaderEntry *entry = readers().live.value(handle, nullptr);
    if (!entry)
        PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
    return entry;
}

srpss_core::PacketReader *readerOf(long long handle)
{
    ReaderEntry *entry = entryOf(handle);
    return entry ? entry->reader : nullptr;
}

// Drops one reference; the last one releases the reader on this thread (its consumer's) and deletes it.
void dropReference(ReaderEntry *entry)
{
    if (entry->refs.deref())
        return;
    {
        QMutexLocker lock(&readers().closingMutex);
        readers().closing.remove(entry->handle);
    }
    entry->reader->retire();
    entry->reader->release();
    delete entry->reader;
    delete entry;
}

double recordF64(const char *data, quint32 offset)
{
    double value;
    std::memcpy(&value, data + offset, sizeof value);
    return value;
}

quint32 recordU32(const char *data, quint32 offset)
{
    quint32 value;
    std::memcpy(&value, data + offset, sizeof value);
    return value;
}

// One element of a field (a u32, an f64, or an f64x4 as a 4-tuple), as the reference decoder's struct.unpack gives it.
PyObject *recordElement(const char *data, srpss_core::frame_abi::FieldKind kind, quint32 offset)
{
    using srpss_core::frame_abi::FieldKind;
    switch (kind) {
    case FieldKind::U32:
        return pyU32(recordU32(data, offset));
    case FieldKind::F64:
        return PyFloat_FromDouble(recordF64(data, offset));
    case FieldKind::F64x4: {
        PyObject *tuple = PyTuple_New(4);
        if (!tuple)
            return nullptr;
        for (Py_ssize_t i = 0; i < 4; ++i)
            PyTuple_SetItem(tuple, i, PyFloat_FromDouble(recordF64(data, offset + quint32(i) * 8))); // steals
        return tuple;
    }
    case FieldKind::F32: { // D15 choice B: one float of a stream's bytes
        float value = 0.0f;
        std::memcpy(&value, data + offset, sizeof(value));
        return PyFloat_FromDouble(static_cast<double>(value));
    }
    }
    Py_RETURN_NONE;
}

quint32 elementBytes(srpss_core::frame_abi::FieldKind kind)
{
    using srpss_core::frame_abi::FieldKind;
    return kind == FieldKind::U32 || kind == FieldKind::F32 ? 4u : kind == FieldKind::F64 ? 8u : 32u;
}

// The record's fields by name in the reference decoder's order (header words excluded): the C++ decode the parity
// harness compares bit for bit with spectrum_native_schema.decode.
PyObject *recordFields(const srpss_core::frame_abi::Schema &schema, const QByteArray &record)
{
    PyObject *d = PyDict_New();
    if (!d)
        return nullptr;
    const char *data = record.constData();
    for (quint32 i = 0; i < schema.fieldCount; ++i) {
        const srpss_core::frame_abi::Field &field = schema.fields[i];
        PyObject *value = nullptr;
        if (field.count == 1) {
            value = recordElement(data, field.kind, field.offset);
        } else {
            value = PyTuple_New(Py_ssize_t(field.count));
            for (quint32 j = 0; value && j < field.count; ++j)
                PyTuple_SetItem(value, Py_ssize_t(j),
                                recordElement(data, field.kind, field.offset + j * elementBytes(field.kind)));
        }
        if (!value) {
            Py_DECREF(d);
            return nullptr;
        }
        put(d, field.name, value);
    }
    return d;
}

PyObject *packet_reader_open(PyObject *, PyObject *args)
{
    const char *name = nullptr;
    const char *config = "";
    Py_ssize_t length = 0;
    const char *schemaJson = "";
    Py_ssize_t schemaLength = 0;
    if (!PyArg_ParseTuple(args, "s|s#s#", &name, &config, &length, &schemaJson, &schemaLength))
        return nullptr;
    srpss_core::PacketReaderConfig parsed;
    QString error;
    if (length && !srpss_core::PacketReaderConfig::fromJson(QByteArray(config, qsizetype(length)), &parsed, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    if (schemaLength) { // N2.9: a generic mode's schema, admitted beside the compiled table
        parsed.runtimeSchema = srpss_core::RuntimeSchema::fromJson(QByteArray(schemaJson, qsizetype(schemaLength)),
                                                                   &error);
        if (!parsed.runtimeSchema) {
            PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
            return nullptr;
        }
    }
    srpss_core::PacketReader *reader = srpss_core::PacketReader::open(QString::fromUtf8(name), parsed, &error);
    if (!reader) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return nullptr;
    }
    const qint64 handle = readers().next++;
    auto *entry = new ReaderEntry;
    entry->reader = reader;
    entry->handle = handle;
    readers().live.insert(handle, entry);
    return PyLong_FromLongLong(handle);
}

PyObject *packet_reader_read(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    ReaderEntry *entry = entryOf(handle);
    if (!entry)
        return nullptr;
    entry->refs.ref(); // the read's own reference: a close meanwhile leaves the release to this thread
    srpss_core::PacketReader *reader = entry->reader;
    srpss_core::ReadResult result = srpss_core::ReadResult::Nothing;
    if (reader->pausesInCopy()) {
        // The D1 hook holds the read until another Python thread resumes it (that thread never closes this handle).
        Py_BEGIN_ALLOW_THREADS
        result = reader->read();
        Py_END_ALLOW_THREADS
    } else {
        result = reader->read();
    }
    dropReference(entry);
    const char *name = srpss_core::readResultName(result);
    return PyUnicode_FromString(name);
}

PyObject *packet_reader_wait_paused(PyObject *, PyObject *args)
{
    long long handle = 0;
    int timeoutMs = 0;
    if (!PyArg_ParseTuple(args, "Li", &handle, &timeoutMs))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    bool paused = false;
    Py_BEGIN_ALLOW_THREADS
    paused = reader->waitPaused(timeoutMs);
    Py_END_ALLOW_THREADS
    return PyBool_FromLong(paused ? 1 : 0);
}

PyObject *packet_reader_resume(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    if (ReaderEntry *entry = readers().live.value(handle, nullptr)) {
        entry->reader->resume();
        Py_RETURN_NONE;
    }
    {
        // A handle closed while its read was paused: still resumable until that read lets go of it.
        QMutexLocker lock(&readers().closingMutex);
        if (ReaderEntry *entry = readers().closing.value(handle, nullptr)) {
            entry->reader->resume();
            Py_RETURN_NONE;
        }
    }
    PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
    return nullptr;
}

PyObject *packet_reader_head(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    srpss_core::SlotHead head;
    if (!reader->readHead(&head))
        Py_RETURN_NONE;
    return slotHeadDict(head);
}

PyObject *packet_reader_frame(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    srpss_core::SlotHead head;
    const QByteArray *record = nullptr;
    if (!reader->retained(&head, &record))
        Py_RETURN_NONE;
    PyObject *d = slotHeadDict(head);
    if (!d)
        return nullptr;
    put(d, "payload", PyBytes_FromStringAndSize(record->constData(), Py_ssize_t(record->size())));
    const srpss_core::frame_abi::Schema *schema = reader->retainedSchema();
    if (schema) {
        PyObject *fields = recordFields(*schema, *record);
        if (!fields) {
            Py_DECREF(d);
            return nullptr;
        }
        put(d, "fields", fields);
    } else {
        Py_INCREF(Py_None);
        put(d, "fields", Py_None);
    }
    return d;
}

PyObject *packet_reader_drop(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->dropRetainedFrame();
    Py_RETURN_NONE;
}

PyObject *packet_reader_retire(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->retire();
    Py_RETURN_NONE;
}

PyObject *packet_reader_release(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    reader->release();
    Py_RETURN_NONE;
}

PyObject *packet_reader_state(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    srpss_core::PacketReader *reader = readerOf(handle);
    if (!reader)
        return nullptr;
    return pyJson(reader->stateJson());
}

PyObject *packet_reader_close(PyObject *, PyObject *args)
{
    long long handle = 0;
    if (!PyArg_ParseTuple(args, "L", &handle))
        return nullptr;
    ReaderEntry *entry = readers().live.take(handle);
    if (!entry) {
        PyErr_Format(PyExc_KeyError, "no packet reader %lld (closed, or never created)", handle);
        return nullptr;
    }
    // Retiring at once (no copy starts after it); the release is the last reference's (a read in progress keeps it).
    entry->reader->retire();
    QJsonObject state = entry->reader->stateJson();
    bool readInProgress = false;
    {
        QMutexLocker lock(&readers().closingMutex);
        readInProgress = entry->refs.loadAcquire() > 1;
        if (readInProgress)
            readers().closing.insert(entry->handle, entry);
    }
    state.insert(QStringLiteral("released_by"), readInProgress ? QStringLiteral("the reading thread")
                                                               : QStringLiteral("the closing thread"));
    dropReference(entry);
    return pyJson(state);
}

PyObject *packet_reader_live(PyObject *, PyObject *)
{
    QJsonObject o = srpss_core::PacketReader::liveJson();
    o.insert(QStringLiteral("handles"), int(readers().live.size()));
    QMutexLocker lock(&readers().closingMutex);
    o.insert(QStringLiteral("closing"), int(readers().closing.size()));
    return pyJson(o);
}

} // namespace

PyMethodDef srpss_module::kHarnessReaderMethods[] = {
    { "packet_reader_open", packet_reader_open, METH_VARARGS,
      "(mapping_name, config_json='', schema_json='') -> int handle: the core's reader of a frame stream on its own view "
      "of the named mapping (D1); config: expect (the stream's identity), controls (negative controls); schema: a "
      "generic mode's table admitted beside the compiled ones (N2.9). A name that does not open gives a retired reader; "
      "a mapping that is not a frame buffer raises ValueError." },
    { "packet_reader_read", packet_reader_read, METH_VARARGS,
      "(handle) -> str: the consuming read at the frame edge (nothing, accepted, torn, stale, foreign, refused, failed, "
      "retiring, retired); an accepted frame is retained and acknowledged (D2)." },
    { "packet_reader_wait_paused", packet_reader_wait_paused, METH_VARARGS,
      "(handle, timeout_ms) -> bool: the pause_in_copy hook (D1's close during copy): a read is paused inside its "
      "copy." },
    { "packet_reader_resume", packet_reader_resume, METH_VARARGS,
      "(handle) -> None: the pause_in_copy hook: the paused read goes on." },
    { "packet_reader_head", packet_reader_head, METH_VARARGS,
      "(handle) -> dict | None: the newest whole slot's head; consumes nothing (D2's head read)." },
    { "packet_reader_frame", packet_reader_frame, METH_VARARGS,
      "(handle) -> dict | None: the retained frame: its head, its record bytes and its fields decoded by the C++ table." },
    { "packet_reader_drop", packet_reader_drop, METH_VARARGS,
      "(handle) -> None: the drop edge, applied by the next read (no frame at or below the watermark comes back)." },
    { "packet_reader_retire", packet_reader_retire, METH_VARARGS,
      "(handle) -> None: retiring, at once; no copy starts after it (D1)." },
    { "packet_reader_release", packet_reader_release, METH_VARARGS,
      "(handle) -> None: the retire job: the retained frame and the reader's pin on its view go; retired." },
    { "packet_reader_state", packet_reader_state, METH_VARARGS,
      "(handle) -> JSON str: state, counters, the refusal, the liveness block (copies started and finished)." },
    { "packet_reader_close", packet_reader_close, METH_VARARGS,
      "(handle) -> JSON str: retires, releases and forgets the reader; its last state." },
    { "packet_reader_live", packet_reader_live, METH_NOARGS,
      "() -> JSON str: packet readers alive, views mapped, handles (lifecycle proofs)." },
    { nullptr, nullptr, 0, nullptr }
};
